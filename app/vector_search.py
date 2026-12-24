import asyncio
import json
import logging
import re
import time

import oracledb

from app.config import settings
from app.database import longer
from app.redact import redact
from app.select_ai import _lob_to_str
from app.sqlsafe import ident
from app.vector_cards import is_missing_table

logger = logging.getLogger(__name__)


def _vec_to_str(vec: list) -> str:
    """Python list를 Oracle VECTOR 리터럴 문자열로 변환한다."""
    return "[" + ",".join(str(v) for v in vec) + "]"


# === Table Initialization ===

async def init_vector_tables(pool):
    """Vector Search 관련 테이블이 없으면 생성한다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            # documents 테이블
            await cursor.execute("""
                DECLARE
                    v_cnt NUMBER;
                BEGIN
                    SELECT COUNT(*) INTO v_cnt
                    FROM user_tables WHERE table_name = 'DOCUMENTS';
                    IF v_cnt = 0 THEN
                        EXECUTE IMMEDIATE '
                            CREATE TABLE documents (
                                doc_id      NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                filename    VARCHAR2(500),
                                upload_date TIMESTAMP DEFAULT SYSTIMESTAMP,
                                status      VARCHAR2(20) DEFAULT ''processing'',
                                chunks_count NUMBER DEFAULT 0
                            )
                        ';
                    END IF;
                END;
            """)

            # doc_chunks 테이블
            await cursor.execute("""
                DECLARE
                    v_cnt NUMBER;
                BEGIN
                    SELECT COUNT(*) INTO v_cnt
                    FROM user_tables WHERE table_name = 'DOC_CHUNKS';
                    IF v_cnt = 0 THEN
                        EXECUTE IMMEDIATE '
                            CREATE TABLE doc_chunks (
                                chunk_id    NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                                doc_id      NUMBER NOT NULL,
                                chunk_text  CLOB,
                                source_file VARCHAR2(500),
                                page_num    NUMBER,
                                embedding   VECTOR
                            )
                        ';
                    END IF;
                END;
            """)

            # HNSW 벡터 인덱스 생성 시도
            await cursor.execute("""
                DECLARE
                    v_cnt NUMBER;
                BEGIN
                    SELECT COUNT(*) INTO v_cnt
                    FROM user_indexes WHERE index_name = 'DOC_CHUNKS_HNSW_IDX';
                    IF v_cnt = 0 THEN
                        BEGIN
                            EXECUTE IMMEDIATE '
                                CREATE VECTOR INDEX doc_chunks_hnsw_idx
                                ON doc_chunks(embedding)
                                ORGANIZATION INMEMORY NEIGHBOR GRAPH
                                DISTANCE COSINE
                                WITH TARGET ACCURACY 95
                            ';
                        EXCEPTION
                            WHEN OTHERS THEN
                                NULL;
                        END;
                    END IF;
                END;
            """)

            # Hybrid Vector Index — 청크가 없을 때만 기동 시 만든다(즉시). 청크가 있으면 수십 초라 Vector Store 탭 버튼에 맡긴다.
            # 같은 컬럼에 옛 CONTEXT 인덱스가 있으면 만들지 않는다(ORA-29880) — 버튼이 대체 절차를 밟는다.
            try:
                await cursor.execute("SELECT (SELECT COUNT(*) FROM doc_chunks), (SELECT COUNT(*) FROM user_indexes WHERE index_name IN (:a, :b)) FROM dual",
                                     {"a": HYBRID_INDEX, "b": LEGACY_TEXT_INDEX})
                n_chunks, n_idx = await cursor.fetchone()
                if n_chunks == 0 and n_idx == 0:
                    await cursor.execute(f"BEGIN BEGIN CTX_DDL.CREATE_PREFERENCE('{HYBRID_LEXER_PREF}', 'WORLD_LEXER'); EXCEPTION WHEN OTHERS THEN IF SQLCODE <> -20000 THEN RAISE; END IF; END; END;")
                    await cursor.execute(_hybrid_create_sql())
                    logger.info("[init] Hybrid Vector Index %s 생성(빈 테이블)", HYBRID_INDEX)
            except Exception as e:
                logger.warning("[init] Hybrid Vector Index 자동 생성 건너뜀: %s", str(e).splitlines()[0][:160])
            await conn.commit()


# === PDF Processing ===

# 쪽 번호만 있는 줄 — `12` · `- 12 -` · `12 / 79`
_PAGE_NO_LINE = re.compile(r'^\s*(?:[-–—]\s*)?\d{1,4}(?:\s*/\s*\d{1,4})?(?:\s*[-–—])?\s*$')


def strip_page_number_lines(text: str) -> str:
    """쪽의 첫 줄 · 끝 줄이 쪽 번호뿐이면 뺀다.

    2026-12-09: 투자설명서 79쪽 전부가 숫자뿐인 줄로 끝났고, 그 줄이 조각의 끝에 붙거나 그것만으로 된 조각이 됐다.
    가운데 줄은 건드리지 않는다 — 표 안의 숫자 줄일 수 있다.
    """
    lines = text.split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    if lines and _PAGE_NO_LINE.match(lines[-1]):
        lines.pop()
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and _PAGE_NO_LINE.match(lines[0]):
        lines.pop(0)
    return "\n".join(lines)


def extract_text_from_pdf(file_path: str) -> list:
    """PDF 파일에서 페이지별 텍스트를 추출한다. 쪽 번호만 있는 첫 줄 · 끝 줄은 뺀다."""
    try:
        import pdfplumber
        pages = []
        with pdfplumber.open(file_path) as pdf:
            for i, page in enumerate(pdf.pages):
                text = strip_page_number_lines(page.extract_text() or "")
                if text.strip():
                    pages.append({"page_num": i + 1, "text": text})
        return pages
    except ImportError:
        # pdfplumber가 없으면 기본 텍스트 반환
        return [{"page_num": 1, "text": "PDF 텍스트 추출 라이브러리(pdfplumber)가 설치되지 않았습니다."}]


CHUNK_SIZE = 500      # 조각의 최대 글자 수
CHUNK_OVERLAP = 50    # 앞 조각과 겹치는 글자 수


def chunk_text_python(text: str, max_chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list:
    """글을 max_chunk_size 자 안팎으로 자른다 — 문장 · 줄 · 낱말 경계를 차례로 찾고, 앞 조각의 끝 overlap 자를 겹친다.

    2026-12-09 고침(끝 중복): 글의 끝까지 담은 뒤에도 `시작 = 끝 − 겹침` 이 한 번 더 돌아, 쪽의 마지막 조각이
    450자를 넘으면 **끝 50자만으로 된 조각**이 하나 더 생겼다(50자 이하 조각 26개 중 23개가 앞 조각의 끝과 글자까지 같았다).
    끝에 닿으면 멈추고, 남은 글이 겹침보다 짧으면 지금 조각에 붙인다.
    """
    if len(text) <= max_chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = start + max_chunk_size
        # 문장 경계에서 분할 시도
        if end < len(text):
            for sep in ['. ', '.\n', '\n\n', '\n', ' ']:
                last_sep = text[start:end].rfind(sep)
                if last_sep > max_chunk_size // 2:
                    end = start + last_sep + len(sep)
                    break
            if len(text) - end <= overlap:      # 남은 꼬리가 겹침보다 짧다 — 따로 떼면 거의 겹친 글뿐인 조각이 된다
                end = len(text)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = end - overlap
    return chunks


# DB 청킹 — DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS.
# 2026-12-09 실측: 2026-04 부터 보내던 `{"max_chunk_size": 500, "overlap": 50}` 은 없는 이름이라 오류 없이 무시됐고(기본값 = 단어 100개),
# 돌려주는 것은 문자열이 아니라 SYS.VECTOR_ARRAY_T 라 앱이 읽지 못하고 버렸다 — DB 청킹은 한 번도 돈 적이 없었다.
# 올바른 이름은 by · max · overlap(max 의 5~20%) · split · language · normalize, 읽기는 TABLE(…) 의 COLUMN_VALUE(줄마다 JSON).
DB_CHUNK_PARAMS = {"by": "characters", "max": str(CHUNK_SIZE), "overlap": str(CHUNK_OVERLAP),
                   "split": "recursively", "language": "korean", "normalize": "none"}
DB_CHUNK_SQL = "SELECT COLUMN_VALUE FROM TABLE(DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS(:page_text, JSON(:params)))"


def db_chunk_sql_display() -> str:
    return ("-- 쪽마다 한 번 (쪽 번호를 조각에 남기려고 쪽 단위로 넘긴다)\n"
            "SELECT COLUMN_VALUE   -- 줄마다 JSON: chunk_id · chunk_offset · chunk_length · chunk_data\n"
            "FROM   TABLE(DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS(:page_text,\n"
            f"         JSON('{json.dumps(DB_CHUNK_PARAMS, ensure_ascii=False)}')))")


async def db_chunk_text(conn, cursor, text: str) -> list:
    """글 하나를 DB 가 자른다. 실패는 호출한 쪽이 잡아 로그에 남긴다(조용히 None 을 돌려주던 옛 함수가 까닭을 8개월 숨겼다)."""
    # 문자열 바인드는 32KB 에서 막힌다(한글 약 1만 자) — 긴 쪽은 CLOB 로
    data = text if len(text) < 8000 else await conn.createlob(oracledb.DB_TYPE_CLOB, text)
    await cursor.execute(DB_CHUNK_SQL, {"page_text": data, "params": json.dumps(DB_CHUNK_PARAMS)})
    out = []
    for (val,) in await cursor.fetchall():
        raw = await _lob_to_str(val) if hasattr(val, "read") else val
        piece = (json.loads(raw).get("chunk_data") or "").strip()
        if piece:
            out.append(piece)
    return out


async def get_embedding_from_db(pool, text: str, model_name: str) -> list:
    """DB 내 ONNX 모델을 사용하여 임베딩을 생성한다."""
    # VECTOR_EMBEDDING의 모델명은 SQL identifier이므로 bind variable이 아닌 리터럴로 삽입
    safe_model = model_name.replace("'", "").replace('"', '').replace(';', '')
    sql = f"""
        SELECT VECTOR_EMBEDDING({safe_model} USING :text_data AS data)
        FROM dual
    """
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(sql, {"text_data": text})
            row = await cursor.fetchone()
            if row:
                return row[0]
            return None


async def get_embedding_external(text: str) -> list:
    """외부 API를 사용하여 임베딩을 생성한다."""
    import urllib.error
    import urllib.request

    api_url = settings.EMBEDDING_API_URL
    api_key = settings.EMBEDDING_API_KEY
    model = settings.EMBEDDING_MODEL

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    body = {
        "input": text,
        "model": model,
        "dimensions": settings.EMBEDDING_DIM,
    }
    payload = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(api_url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["data"][0]["embedding"]
    except Exception as e:
        raise RuntimeError(f"외부 임베딩 API 호출 실패: {e}") from e


async def get_embedding(pool, text: str) -> list:
    """설정에 따라 DB 내부 또는 외부 API로 임베딩을 생성한다."""
    if settings.EMBEDDING_SOURCE == "database":
        return await get_embedding_from_db(pool, text, settings.EMBEDDING_MODEL)
    else:
        return await get_embedding_external(text)


# === Oracle Text 질의 변환 ===

# Oracle Text 예약 연산자. 자연어 문장을 그대로 CONTAINS 에 넣으면 '?' 등이
# 연산자로 해석되어 ORA-29902 로 터진다(2026-09-04 실측).
_CTX_RESERVED = re.compile(r'[,&|~;><%_$!{}()\[\]*?"\\+=:@#^\'`/\-]')

# 질문 어투 등 검색에 기여하지 않는 어절
_CTX_STOPWORDS = {
    "어떻게", "무엇", "무엇을", "왜", "어디", "언제", "하나요", "되나요", "합니까",
    "인가요", "입니까", "그리고", "그러나", "또는", "대해", "대한", "위해", "위한",
    "이란", "라는", "있나요", "알려줘", "알려주세요", "설명해줘",
}

# 의문사로 시작하는 어절은 활용형이 무한하다("무엇인가요"·"어떤가요"·"어떻습니까"…).
# 목록으로는 다 못 막아서 접두사로 거른다.
_CTX_INTERROGATIVE = ("무엇", "무슨", "어떻", "어떤", "어느", "얼마", "언제", "어디", "누가", "누구", "왜")

# 한글 조사·흔한 용언 어미 (긴 것부터). WORLD_LEXER 는 어절을 통째로 토큰화하므로
# "인덱스"(11건)와 "인덱스를"(2건)이 서로 다른 토큰이 된다 → 어간만 남기고 우측 절단한다.
_CTX_SUFFIXES = [
    "하려면", "으로써", "으로서", "에서는", "에게서", "적으로", "해야", "하는", "하고",
    "되는", "려면", "으로", "에서", "에게", "한테", "부터", "까지", "처럼", "보다",
    "라도", "이나", "을", "를", "이", "가", "은", "는", "에", "의", "와", "과",
    "도", "만", "로", "야", "여", "적",
]

_HANGUL = re.compile(r'[가-힣]')


def _ctx_stem(token: str) -> str:
    """어절에서 한글 조사·어미를 떼어 어간을 남긴다."""
    m = re.match(r'^([A-Za-z0-9._]+)[가-힣]+$', token)   # "SQL을" → "SQL"
    if m:
        return m.group(1)
    if not _HANGUL.search(token):
        return token
    for suf in _CTX_SUFFIXES:
        if token.endswith(suf) and len(token) - len(suf) >= 2:
            return token[: len(token) - len(suf)]
    return token


def to_contains_query(query: str) -> str | None:
    """자연어 질의를 Oracle Text CONTAINS 구문(ACCUM)으로 변환한다.

    2026-09-04 신설. 그전에는 사용자 문장을 CONTAINS 에 그대로 넣어,
    "인덱스를 효율적으로 사용하려면 … 하나요?" 같은 자연어 질문이 ORA-29902 로
    터지고 LIKE 로 폴백되어 **하이브리드가 조용히 벡터 전용으로 퇴화**했다.
    화면에서 실제로 질문해 보고서야 드러난 결함이다.

    변환 예: "인덱스를 효율적으로 사용하려면 어떻게 SQL을 작성해야 하나요?"
          → "인덱스%, 효율적%, 사용%, SQL, 작성%"   (쉼표 = ACCUM, 누적 점수)

    쉼표(ACCUM)를 쓰는 이유: AND 로 묶으면 한 단어만 없어도 0건이 된다. 하이브리드의
    키워드 성분은 필터가 아니라 **점수**여야 하므로 누적 점수가 맞다.
    반환값이 None 이면 쓸 만한 토큰이 없다는 뜻이니 호출부는 LIKE 로 폴백한다.
    """
    if not query:
        return None
    tokens = [t for t in _CTX_RESERVED.sub(' ', query).split()
              if len(t) >= 2
              and t not in _CTX_STOPWORDS
              and not t.startswith(_CTX_INTERROGATIVE)]
    terms, seen = [], set()
    for tok in tokens:
        stem = _ctx_stem(tok)
        # 어간으로 줄인 뒤에도 불용어일 수 있다 ("하나요" → "하나")
        if len(stem) < 2 or stem in seen or stem in _CTX_STOPWORDS:
            continue
        seen.add(stem)
        # 한글 어간은 우측 절단으로 남은 활용형을 흡수한다. 영문·숫자는 그대로.
        terms.append(stem + "%" if _HANGUL.search(stem) else stem)
    return ", ".join(terms) if terms else None


async def warm_embedding_pool(pool) -> dict:
    """풀의 모든 커넥션에 ONNX 임베딩 모델을 미리 로드한다(커넥션 풀 워밍).

    배경(2026-09-04 실측): DB 내장 ONNX 임베딩은 **커넥션마다** 모델을 최초 1회
    로드하며 그 비용이 크다 — MULTILINGUAL_E5_BASE 5.2초, E5_SMALL 1.1초.
    같은 커넥션의 두 번째 호출부터는 20~40ms 다. 풀이 min=1/max=5 라 데모 도중
    새 커넥션이 배정될 때마다 5초짜리 멈춤이 산발적으로 나타났다.

    커넥션을 **동시에** 잡아야 각각이 예열된다. 순차로 acquire/release 하면 같은
    커넥션이 재사용되어 하나만 달궈진다.

    외부 API 임베딩 모드에서는 할 일이 없으므로 건너뛴다.
    """
    if settings.EMBEDDING_SOURCE != "database":
        return {"warmed": 0, "skipped": "외부 API 임베딩 모드 — 워밍 불필요"}

    safe_model = settings.EMBEDDING_MODEL.replace("'", "").replace('"', '').replace(';', '')
    sql = f"SELECT VECTOR_EMBEDDING({safe_model} USING :t AS data) FROM dual"
    target = getattr(pool, "max", 5) or 5

    conns, errors, warmed = [], [], 0
    started = time.time()
    try:
        for _ in range(target):
            try:
                conns.append(await pool.acquire())
            except Exception as e:
                errors.append(str(e).splitlines()[0][:120])
                break

        async def _warm(conn):
            with longer(conn, WARMUP_TIMEOUT_MS):
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, {"t": "warmup"})
                    await cursor.fetchone()

        for r in await asyncio.gather(*(_warm(c) for c in conns), return_exceptions=True):
            if isinstance(r, BaseException):
                errors.append(str(r).splitlines()[0][:120])
            else:
                warmed += 1
    finally:
        for c in conns:
            try:
                await pool.release(c)
            except Exception:
                pass

    result = {
        "warmed": warmed,
        "target": target,
        "model": settings.EMBEDDING_MODEL,
        "elapsed_ms": int((time.time() - started) * 1000),
    }
    if errors:
        result["errors"] = errors[:3]
        logger.warning("[warmup] 커넥션 %d/%d 예열 실패: %s", target - warmed, target, errors[0])
    return result


# === Document Upload Pipeline ===

async def upload_document(pool, file_path: str, filename: str, progress_callback=None, chunker: str = "python") -> dict:
    """PDF 파일을 처리하여 청킹 -> 임베딩 -> DB 저장 파이프라인을 실행한다.

    progress_callback이 주어지면 각 단계마다 호출하여 실시간 진행 상황을 전달한다.
    callback(event_type, data_dict) 형태.
    chunker: "python"(기본 — 앱이 자른다) · "db"(DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS — 실패한 쪽은 앱이 자르고 그 수와 까닭을 적는다) ·
             "clause"(조항 단위 — 규정 문서. 조항 번호가 없는 문서면 앱의 기본 방법으로 자르고 까닭을 적는다).
    """
    chunker = chunker if chunker in ("db", "clause") else "python"
    pipeline = []
    start_total = time.time()

    async def emit(event, data):
        if progress_callback:
            await progress_callback(event, data)

    # Step 1: 문서 레코드 생성
    await emit("step", {"step": 1, "label": "문서 등록", "status": "running"})
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            doc_id_var = cursor.var(int)
            await cursor.execute("""
                INSERT INTO documents (filename, status)
                VALUES (:filename, 'processing')
                RETURNING doc_id INTO :doc_id
            """, {"filename": filename, "doc_id": doc_id_var})
            doc_id = doc_id_var.getvalue()[0]
            await conn.commit()
    await emit("step", {"step": 1, "label": "문서 등록", "status": "done",
                         "detail": f"doc_id={doc_id}",
                         "duration_ms": int((time.time() - start_total) * 1000)})

    try:
        # Step 2: PDF 텍스트 추출
        step_start = time.time()
        await emit("step", {"step": 2, "label": "텍스트 추출 (앱 · pdfplumber)", "status": "running"})
        # pdfplumber 는 동기 코드다 — 2026-09-05 실측: 195쪽 PDF 추출 84초 동안 이벤트 루프가 통째로 막혀
        # SSE 는 "1단계 진행 중"에 멈춰 보였고 /api/health 도 응답하지 않았다. 스레드로 보낸다.
        pages = await asyncio.to_thread(extract_text_from_pdf, file_path)
        step_ms = int((time.time() - step_start) * 1000)
        # 추출만 앱(pdfplumber)에서 한다 — 쪽 번호를 청크에 남기기 위해서다(DBMS_VECTOR_CHAIN.UTL_TO_TEXT 는 문서 전체를 한 덩어리로 돌려준다).
        pipeline.append({"step": "텍스트 추출 (앱 · pdfplumber)", "sql": "-- 앱: pdfplumber 로 쪽별 추출 (쪽 번호 보존을 위해 DB 밖에서)", "duration_ms": step_ms})

        if not pages:
            raise ValueError("PDF에서 텍스트를 추출할 수 없습니다.")

        total_chars = sum(len(p["text"]) for p in pages)
        await emit("step", {"step": 2, "label": "텍스트 추출 (앱 · pdfplumber)", "status": "done",
                             "detail": f"{len(pages)}페이지 / {total_chars:,}자",
                             "sql": "-- 앱: pdfplumber 로 쪽별 추출 (쪽 번호 보존을 위해 DB 밖에서)",
                             "duration_ms": step_ms})

        # Step 3: 청킹 — 쪽마다 자른다(조각은 쪽을 넘지 않는다). 기본은 앱, 고르면 DB.
        step_start = time.time()
        await emit("step", {"step": 3, "label": "청크 분할", "status": "running"})
        all_chunks = []
        db_chunked_pages = 0       # DB 청킹이 실제로 된 쪽 수 — 앱이 대신 자른 쪽과 구분해 화면에 보인다
        db_chunk_error = None      # DB 청킹의 첫 오류(그 쪽은 앱이 자른다)
        clause_error = None        # 조항 단위로 자르지 못한 까닭(앱의 기본 방법으로 자른다)
        if chunker == "clause":
            from app.di_vector import CLAUSE_MAX, read_clauses
            try:
                all_chunks = await asyncio.to_thread(read_clauses, file_path, filename)
            except ValueError as e:
                clause_error, chunker = str(e), "python"
                logger.warning("[upload] 조항 단위로 자르지 못해 앱의 기본 방법으로 자른다: %s — %s", filename, clause_error)
        if chunker == "db":
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    for page in pages:
                        pieces = None
                        try:
                            pieces = await db_chunk_text(conn, cursor, page["text"])
                        except Exception as e:
                            if db_chunk_error is None:
                                db_chunk_error = redact(str(e)).splitlines()[0][:200]
                                logger.warning("[upload] DB 청킹 실패 → 그 쪽은 앱이 자른다(이후 같은 오류는 생략): p.%s %s", page["page_num"], db_chunk_error)
                        if pieces:
                            db_chunked_pages += 1
                        else:
                            pieces = chunk_text_python(page["text"])
                        all_chunks.extend({"text": c, "page_num": page["page_num"]} for c in pieces)
        elif chunker == "python":
            for page in pages:
                all_chunks.extend({"text": c, "page_num": page["page_num"]} for c in chunk_text_python(page["text"]))

        step_ms = int((time.time() - step_start) * 1000)
        if chunker == "db":
            chunking_sql = db_chunk_sql_display()
            chunk_detail = f"{len(all_chunks)}개 청크 · DB(UTL_TO_CHUNKS) {db_chunked_pages}/{len(pages)}쪽"
            if db_chunked_pages < len(pages):
                chunk_detail += f" · 앱이 대신 자른 쪽 {len(pages) - db_chunked_pages}"
                if db_chunk_error:
                    chunk_detail += f" — {db_chunk_error}"
        elif chunker == "clause":
            chunking_sql = ("-- 앱이 자른다: 조의 항마다 조각 하나(매뉴얼은 5.3 같은 번호마다, 항이 없는 조는 호마다). 겹침 없음 (di_vector.clause_chunks)\n"
                            "-- 조각의 첫 줄에 문서 이름과 조의 번호와 제목을 단다 — 항만 떼어 놓아도 어디의 무엇인지 알게")
            chunk_detail = f"{len(all_chunks)}개 청크 · 조항 단위"
        else:
            chunking_sql = (f"-- 앱이 자른다: 쪽마다 {CHUNK_SIZE}자 · 겹침 {CHUNK_OVERLAP}자, 문장 · 줄 · 낱말 경계에서 (chunk_text_python)\n"
                            "-- DB 가 자르게 하려면 「청킹」 을 DB 로 고른다 — DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS")
            chunk_detail = f"{len(all_chunks)}개 청크 · 앱(Python) {len(pages)}쪽" + (f" — 조항 단위로 자르지 못했다: {clause_error}" if clause_error else "")
        # 화면이 "무엇이 어떻게 잘렸나"를 보여줄 표본 — 앞 3청크만, 본문은 160자로
        chunk_sample = {
            "chunker": chunker,
            "params": {"max_chunk_size": CLAUSE_MAX, "overlap": 0} if chunker == "clause" else {"max_chunk_size": CHUNK_SIZE, "overlap": CHUNK_OVERLAP},
            "db_chunked_pages": db_chunked_pages, "pages": len(pages), "db_error": db_chunk_error,
            "chunks": [{"page_num": c["page_num"], "chars": len(c["text"]), "text": c["text"][:160]} for c in all_chunks[:3]],
        }
        pipeline.append({"step": "청크 분할", "sql": chunking_sql, "duration_ms": step_ms, "sample": chunk_sample})
        await emit("step", {"step": 3, "label": "청크 분할", "status": "done",
                             "detail": chunk_detail, "sql": chunking_sql, "sample": chunk_sample,
                             "duration_ms": step_ms})

        # Step 4: 임베딩 & 저장
        #   DB 내장(ONNX) 소스: 청크 본문을 먼저 전부 INSERT 하고, 임베딩은 DB 안에서
        #   `UPDATE … SET embedding = VECTOR_EMBEDDING(model USING chunk_text)` 한 문장으로 만든다(20청크씩 잘라 진행률 유지).
        #   2026-09-08 실측(180청크, 워밍 후): UPDATE 한 문장 ~200ms/행 · UTL_TO_EMBEDDINGS 197ms/행 · 파이썬 루프 340ms/행.
        #   DB 안 UPDATE 가 가장 빠르고 "임베딩이 DB 안에서 돈다"를 SQL 한 줄로 보여준다.
        #   (위 수치는 옛 DB 의 것. 지금 ADB 는 글 길이에 비례한다 — 약 1ms/자, 500자 조각 0.5초 안팎. 2026-12-09 실측)
        #   외부 API 소스: 청크마다 API 를 불러야 하므로 옛 루프를 그대로 쓴다.
        step_start_embed = time.time()
        total_chunks = len(all_chunks)
        # embed_count = 임베딩이 실제로 저장된 청크 수. 2026-09-04 이전에는 실패해도
        # 무조건 +1 해서, 임베딩이 전부 NULL 인데도 "79개 완료"로 보고했다
        # (원인은 ORA-51932 — HNSW 인덱스 차원 불일치였는데 except 가 삼켰다).
        embed_count = 0
        no_embed_count = 0
        first_embed_error = None
        await emit("step", {"step": 4, "label": "임베딩 & 저장", "status": "running",
                             "detail": f"0/{total_chunks}", "progress": 0})

        if settings.EMBEDDING_SOURCE == "database":
            BATCH = 20
            embed_sql = (f"UPDATE doc_chunks\n"
                         f"SET    embedding = VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} USING DBMS_LOB.SUBSTR(chunk_text, 4000, 1) AS data)\n"
                         f"WHERE  doc_id = :doc_id AND chunk_id IN (:ids…)   -- {BATCH}개씩")
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    # 4-1. 본문 일괄 INSERT (임베딩 없이) — 키워드 검색은 이 순간부터 가능하다
                    id_var = cursor.var(int, arraysize=total_chunks)
                    ids: list[int] = []
                    for ci in all_chunks:
                        await cursor.execute("""
                            INSERT INTO doc_chunks (doc_id, chunk_text, source_file, page_num)
                            VALUES (:doc_id, :chunk_text, :source_file, :page_num)
                            RETURNING chunk_id INTO :cid
                        """, {"doc_id": doc_id, "chunk_text": ci["text"], "source_file": filename,
                              "page_num": ci["page_num"], "cid": id_var})
                        ids.append(id_var.getvalue()[0])
                    await conn.commit()
                    # 4-2. DB 안에서 임베딩 — 배치마다 UPDATE 한 문장
                    #   진행 이벤트에 된 것 · 안 된 것을 따로 싣는다 — 2026-12-09 까지는 배치가 실패해도 숫자가 올라가
                    #   임베딩이 0건이어도 진행률은 끝까지 갔다(끝난 뒤의 건수만 맞았다).
                    ok_so_far = failed_so_far = 0
                    for b in range(0, total_chunks, BATCH):
                        batch_ids = ids[b:b + BATCH]
                        placeholders = ", ".join(f":i{k}" for k in range(len(batch_ids)))
                        binds = {"doc_id": doc_id, **{f"i{k}": v for k, v in enumerate(batch_ids)}}
                        try:
                            await cursor.execute(
                                f"UPDATE doc_chunks SET embedding = VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} "
                                f"USING DBMS_LOB.SUBSTR(chunk_text, 4000, 1) AS data) "
                                f"WHERE doc_id = :doc_id AND chunk_id IN ({placeholders})", binds)
                            await conn.commit()
                            ok_so_far += len(batch_ids)
                        except Exception as e:
                            # 이 배치는 임베딩 없이 남는다(본문은 이미 있다). 실패를 조용히 넘기지 않는다 — 첫 예외를 로그와 응답에.
                            if first_embed_error is None:
                                first_embed_error = str(e).splitlines()[0][:200]
                                logger.warning("[upload] 배치 임베딩 실패(이후 동일 오류는 생략): %s", first_embed_error)
                            await conn.rollback()
                            failed_so_far += len(batch_ids)
                        done = min(b + BATCH, total_chunks)
                        await emit("progress", {"step": 4, "current": done, "total": total_chunks,
                                                "percent": int(done / total_chunks * 100),
                                                "embedded": ok_so_far, "failed": failed_so_far})
                    # 4-3. 성공 카운트는 실제 저장분만 센다
                    await cursor.execute("SELECT COUNT(CASE WHEN embedding IS NOT NULL THEN 1 END) FROM doc_chunks WHERE doc_id = :d", {"d": doc_id})
                    embed_count = (await cursor.fetchone())[0]
                    no_embed_count = total_chunks - embed_count
        else:
            embed_sql = f"-- 외부 API ({settings.EMBEDDING_MODEL}) 사용 — 청크마다 API 호출 후 TO_VECTOR 로 저장"
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    for idx, chunk_info in enumerate(all_chunks):
                        stored_with_embedding = False
                        try:
                            embedding = await get_embedding(pool, chunk_info["text"])
                            if embedding is not None:
                                await cursor.execute("""
                                    INSERT INTO doc_chunks (doc_id, chunk_text, source_file, page_num, embedding)
                                    VALUES (:doc_id, :chunk_text, :source_file, :page_num, TO_VECTOR(:embedding))
                                """, {"doc_id": doc_id, "chunk_text": chunk_info["text"], "source_file": filename,
                                      "page_num": chunk_info["page_num"], "embedding": _vec_to_str(embedding)})
                                stored_with_embedding = True
                            else:
                                if first_embed_error is None:
                                    first_embed_error = "임베딩 생성이 None을 반환했습니다."
                                    logger.warning("[upload] %s", first_embed_error)
                                await cursor.execute("""
                                    INSERT INTO doc_chunks (doc_id, chunk_text, source_file, page_num)
                                    VALUES (:doc_id, :chunk_text, :source_file, :page_num)
                                """, {"doc_id": doc_id, "chunk_text": chunk_info["text"], "source_file": filename, "page_num": chunk_info["page_num"]})
                        except Exception as e:
                            if first_embed_error is None:
                                first_embed_error = str(e).splitlines()[0][:200]
                                logger.warning("[upload] 임베딩 저장 실패(이후 동일 오류는 생략): %s", first_embed_error)
                            await cursor.execute("""
                                INSERT INTO doc_chunks (doc_id, chunk_text, source_file, page_num)
                                VALUES (:doc_id, :chunk_text, :source_file, :page_num)
                            """, {"doc_id": doc_id, "chunk_text": chunk_info["text"], "source_file": filename, "page_num": chunk_info["page_num"]})
                        if stored_with_embedding:
                            embed_count += 1
                        else:
                            no_embed_count += 1
                        if total_chunks <= 20 or (idx + 1) % max(1, total_chunks // 20) == 0 or idx == total_chunks - 1:
                            await emit("progress", {"step": 4, "current": idx + 1, "total": total_chunks,
                                                    "percent": int((idx + 1) / total_chunks * 100),
                                                    "embedded": embed_count, "failed": no_embed_count})
                    await conn.commit()

        step_ms_embed = int((time.time() - step_start_embed) * 1000)
        # 표본: 방금 임베딩된 청크 하나 — "텍스트가 숫자 768개가 됐다"를 눈으로 보이게
        embed_sample = None
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute("""
                        SELECT chunk_id, page_num, VECTOR_DIMS(embedding), DBMS_LOB.SUBSTR(chunk_text, 120, 1), embedding
                        FROM doc_chunks WHERE doc_id = :d AND embedding IS NOT NULL
                        ORDER BY chunk_id FETCH FIRST 1 ROWS ONLY""", {"d": doc_id})
                    r = await cursor.fetchone()
                    if r:
                        vec = list(r[4]) if r[4] is not None else []
                        embed_sample = {"chunk_id": r[0], "page_num": r[1], "dims": r[2], "text": r[3],
                                        "preview": [round(float(x), 4) for x in vec[:8]],
                                        "sample_sql": "SELECT VECTOR_DIMS(embedding), embedding FROM doc_chunks WHERE chunk_id = " + str(r[0])}
        except Exception as e:
            logger.warning("[upload] 임베딩 표본 조회 실패: %s", e)
        pipeline.append({"step": "임베딩 & 저장", "sql": embed_sql, "duration_ms": step_ms_embed, "sample": embed_sample})
        embed_detail = f"{embed_count}개 완료"
        if settings.EMBEDDING_SOURCE == "database" and total_chunks:
            embed_detail += f" · DB 안 UPDATE {(total_chunks + 19) // 20}문장 ({step_ms_embed // total_chunks}ms/청크)"
        if no_embed_count:
            embed_detail += f" / 임베딩 실패 {no_embed_count}개 — {first_embed_error}"
        await emit("step", {"step": 4, "label": "임베딩 & 저장", "status": "done",
                             "detail": embed_detail, "sql": embed_sql, "sample": embed_sample,
                             "embedded": embed_count, "not_embedded": no_embed_count,
                             "error": first_embed_error,
                             "duration_ms": step_ms_embed})

        # Step 5: 인덱싱 — HNSW 는 DML 과 함께 유지되고, Hybrid Vector Index(있을 때)는 CTX_DDL.SYNC_INDEX 로 새 청크를 반영한다.
        #   동기화가 새 청크를 인덱스 안에서 다시 임베딩하므로 청크 수 × ~200ms 가 여기서 보인다 — 숨기지 않고 단계로 드러낸다.
        step_start_idx = time.time()
        await emit("step", {"step": 5, "label": "인덱싱", "status": "running"})
        idx_detail = "HNSW 인덱스 자동 반영"
        idx_sql = "-- HNSW 벡터 인덱스는 INSERT 와 함께 유지된다"
        idx_sample = None
        try:
            hv = await get_hybrid_index_status(pool)
            if hv.get("exists"):
                before_pieces = hv.get("indexed_chunks")
                sync = await sync_hybrid_index(pool)
                after = await get_hybrid_index_status(pool)
                idx_detail += f" · Hybrid Vector Index 동기화 {sync['elapsed_ms']:,}ms"
                idx_sql = sync["sql"]
                idx_sample = {"hybrid_index": HYBRID_INDEX, "pieces_before": before_pieces, "pieces_after": after.get("indexed_chunks"), "sync_ms": sync["elapsed_ms"]}
        except Exception as e:
            logger.warning("[upload] 하이브리드 인덱스 동기화 실패: %s", e)
            idx_detail += f" · Hybrid Vector Index 동기화 실패: {str(e).splitlines()[0][:120]}"
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    UPDATE documents
                    SET status = 'indexed', chunks_count = :cnt
                    WHERE doc_id = :doc_id
                """, {"cnt": embed_count + no_embed_count, "doc_id": doc_id})
                await conn.commit()

        step_ms_idx = int((time.time() - step_start_idx) * 1000)
        pipeline.append({"step": "인덱싱", "sql": idx_sql, "duration_ms": step_ms_idx, "sample": idx_sample})
        await emit("step", {"step": 5, "label": "인덱싱", "status": "done", "detail": idx_detail, "sql": idx_sql, "sample": idx_sample, "duration_ms": step_ms_idx})

        total_ms = int((time.time() - start_total) * 1000)
        result = {
            "success": True,
            "filename": filename,
            "doc_id": doc_id,
            "chunks_count": embed_count + no_embed_count,
            "embedded_count": embed_count,
            "not_embedded_count": no_embed_count,
            "pages_count": len(pages),
            "pipeline": pipeline,
            "total_ms": total_ms,
        }
        if no_embed_count:
            result["warning"] = (
                f"{no_embed_count}개 청크가 임베딩 없이 저장되어 의미 검색에서 제외됩니다. "
                f"첫 오류: {first_embed_error}"
            )
        await emit("done", result)
        return result

    except asyncio.CancelledError:
        # 화면이 끊겨 작업이 취소된 것 — Exception 이 아니라서 따로 잡는다. 안 잡으면 문서가 processing 으로 남는다
        logger.warning("[upload] 연결이 끊겨 중단: doc_id=%s %s", doc_id, filename)
        await _mark_document_error(pool, doc_id)
        raise
    except Exception as e:
        logger.warning("[upload] 실패: doc_id=%s %s", doc_id, (redact(str(e)).splitlines() or ["?"])[0][:200])
        await _mark_document_error(pool, doc_id)
        await emit("error", {"message": str(e)})
        raise e


async def _mark_document_error(pool, doc_id: int) -> None:
    """업로드가 끝나지 못한 문서를 error 상태로."""
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("UPDATE documents SET status = 'error' WHERE doc_id = :doc_id", {"doc_id": doc_id})
                await conn.commit()
    except Exception as e:
        logger.warning("[upload] 실패 상태를 남기지 못함: doc_id=%s %s", doc_id, (redact(str(e)).splitlines() or ["?"])[0][:200])


HNSW_DDL = """CREATE VECTOR INDEX doc_chunks_hnsw_idx ON doc_chunks(embedding)
ORGANIZATION INMEMORY NEIGHBOR GRAPH
DISTANCE COSINE
WITH TARGET ACCURACY 95"""

# === Hybrid Vector Index (Oracle 26ai) ===
# 텍스트 컬럼 하나에 인덱스 하나 — 청킹·임베딩·텍스트 인덱스·벡터 인덱스를 DB 가 스스로 만든다.
# 2026-09-08 실측(이 ADB): CREATE 180청크 ~50초(모델로 재임베딩), DBMS_HYBRID_VECTOR.SEARCH 0.6초, CTX_DDL.SYNC_INDEX 0.3초.
# 같은 컬럼에 CONTEXT 인덱스가 있으면 ORA-29880 → 하이브리드 인덱스가 CONTAINS 도 서빙하므로(CONTEXT_V2) 기존 인덱스를 대체한다.
# 토큰은 공백 단위(기존 인덱스와 동일)라 텍스트 조건은 to_contains_query() 의 ACCUM/우측절단을 그대로 쓴다.

HYBRID_INDEX = "DOC_CHUNKS_HVI"

# 풀 접속의 기본 호출 제한(120초)을 넘을 수 있는 일 — 그 자리에서만 늘린다(database.longer)
INDEX_TIMEOUT_MS = 1_800_000       # 하이브리드 인덱스 생성 · 동기화: 조각 수에 비례한다(조각당 0.3초 안팎)
MODEL_LOAD_TIMEOUT_MS = 900_000    # ONNX 모델 내려받기 · 적재 (화면의 제한은 600초)
WARMUP_TIMEOUT_MS = 300_000        # 커넥션 여럿이 동시에 모델을 올린다(전체 40~80초 실측)
HYBRID_LEXER_PREF = "HVI_WORLD_LEXER"
LEGACY_TEXT_INDEX = "DOC_CHUNKS_TEXT_IDX"


def _hybrid_create_sql() -> str:
    return (f"CREATE HYBRID VECTOR INDEX {HYBRID_INDEX} ON doc_chunks(chunk_text)\n"
            f"PARAMETERS ('MODEL {settings.EMBEDDING_MODEL} LEXER {HYBRID_LEXER_PREF}')")


async def get_hybrid_index_status(pool) -> dict:
    """하이브리드 인덱스가 있는가, 상태는, 내부에 몇 청크가 임베딩돼 있는가, 옛 CONTEXT 인덱스가 아직 있는가."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT index_name, status, parameters FROM user_indexes WHERE index_name IN (:a, :b)",
                                 {"a": HYBRID_INDEX, "b": LEGACY_TEXT_INDEX})
            found = {r[0]: {"status": r[1], "parameters": r[2]} for r in await cursor.fetchall()}
            hv = found.get(HYBRID_INDEX)
            info = {"exists": hv is not None, "index_name": HYBRID_INDEX, "status": hv["status"] if hv else None,
                    "parameters": hv["parameters"] if hv else None, "legacy_text_index": LEGACY_TEXT_INDEX in found,
                    "model": settings.EMBEDDING_MODEL, "create_sql": _hybrid_create_sql(), "indexed_chunks": None, "ctx_status": None}
            if hv:
                try:
                    await cursor.execute(f"SELECT COUNT(*) FROM DR${HYBRID_INDEX}$VR")
                    info["indexed_chunks"] = (await cursor.fetchone())[0]
                    await cursor.execute("SELECT idx_status FROM ctx_user_indexes WHERE idx_name = :n", {"n": HYBRID_INDEX})
                    row = await cursor.fetchone()
                    info["ctx_status"] = row[0] if row else None
                except Exception as e:
                    logger.warning("[hvi] 상태 조회 일부 실패: %s", e)
            return info


async def create_hybrid_index(pool, force: bool = False) -> dict:
    """하이브리드 인덱스를 만든다. 같은 컬럼의 옛 CONTEXT 인덱스는 지운다(ORA-29880). 청크 수 × ~200ms 걸린다."""
    start = time.time()
    steps = []
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT index_name FROM user_indexes WHERE index_name IN (:a, :b)", {"a": HYBRID_INDEX, "b": LEGACY_TEXT_INDEX})
            have = {r[0] for r in await cursor.fetchall()}
            if HYBRID_INDEX in have and not force:
                return {"success": True, "skipped": True, "message": "이미 있습니다.", "steps": steps, "elapsed_ms": 0}
            if LEGACY_TEXT_INDEX in have:
                await cursor.execute(f"DROP INDEX {LEGACY_TEXT_INDEX}")
                steps.append({"sql": f"DROP INDEX {LEGACY_TEXT_INDEX}", "note": "같은 컬럼에 도메인 인덱스는 하나 — 하이브리드 인덱스가 CONTAINS 도 서빙한다"})
            if HYBRID_INDEX in have:
                await cursor.execute(f"DROP INDEX {HYBRID_INDEX}")
                steps.append({"sql": f"DROP INDEX {HYBRID_INDEX}", "note": "재생성"})
            await cursor.execute(f"""
                BEGIN
                    BEGIN CTX_DDL.CREATE_PREFERENCE('{HYBRID_LEXER_PREF}', 'WORLD_LEXER');
                    EXCEPTION WHEN OTHERS THEN IF SQLCODE <> -20000 THEN RAISE; END IF; END;
                END;""")
            steps.append({"sql": f"CTX_DDL.CREATE_PREFERENCE('{HYBRID_LEXER_PREF}', 'WORLD_LEXER')", "note": "한글·영문 혼재 문서용 렉서 (기존 인덱스와 동일)"})
            t = time.time()
            with longer(conn, INDEX_TIMEOUT_MS):
                await cursor.execute(_hybrid_create_sql())
            steps.append({"sql": _hybrid_create_sql(), "note": "DB 가 청킹 → 임베딩 → 텍스트 인덱스 → 벡터 인덱스를 한 번에", "duration_ms": int((time.time() - t) * 1000)})
            await conn.commit()
    status = await get_hybrid_index_status(pool)
    return {"success": True, "steps": steps, "elapsed_ms": int((time.time() - start) * 1000), "status": status}


async def sync_hybrid_index(pool) -> dict:
    """새로 들어온 청크를 인덱스에 반영한다 — CTX_DDL.SYNC_INDEX (텍스트 + 벡터 둘 다)."""
    t = time.time()
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            with longer(conn, INDEX_TIMEOUT_MS):
                await cursor.execute("BEGIN CTX_DDL.SYNC_INDEX(:n); END;", {"n": HYBRID_INDEX})
            await conn.commit()
    return {"sql": f"BEGIN CTX_DDL.SYNC_INDEX('{HYBRID_INDEX}'); END;", "elapsed_ms": int((time.time() - t) * 1000)}


# 하이브리드 인덱스 내부 테이블의 역할 — 확실한 것만 적는다. 모르는 것은 "보조"라고 부른다.
_HVI_TABLE_ROLES = {
    "$I": "텍스트 토큰 — 단어 하나가 어느 조각에 몇 번 나오나 (CONTAINS 가 여기서 찾는다)",
    "$VR": "조각 + 임베딩 — 인덱스가 스스로 잘라 벡터로 바꾼 것 (벡터 검색이 여기서 찾는다)",
    "$K": "DOCID ↔ ROWID 매핑 — 인덱스 내부 번호를 원본 행으로",
    "$N": "삭제 대기 목록 — 삭제한 행을 다음 동기화 때 정리",
}


def _hvi_role(table_name: str) -> str:
    if "IVF_FLAT_CENTROIDS" in table_name:
        return "벡터 인덱스(IVF) 중심점 — 조각들을 묶은 대표 벡터"
    if "IVF_FLAT_CENTROID_PARTITIONS" in table_name:
        return "벡터 인덱스(IVF) 배정 — 조각이 어느 중심점에 속하나"
    suffix = table_name.rsplit("$", 1)[-1]
    return _HVI_TABLE_ROLES.get("$" + suffix, "인덱스 보조 테이블")


async def get_hybrid_index_internals(pool) -> dict:
    """하이브리드 인덱스 하나가 실제로는 테이블 여러 개다 — 무엇을 만들어 놓았고 안에 무엇이 들었나 (「내부」 탭, 2026-09-09 P4).

    표본만 보여준다: 내부 테이블 목록 + 행 수, 가장 자주 나온 토큰 15개($I), 조각 5개($VR, 본문 100자 + 차원).
    토큰이 '카드사는'·'회원이' 처럼 조사가 붙은 꼴로 저장되는 것이 그대로 보인다 — 앱이 '카드%' 로 묻는 이유.
    """
    t_i, t_vr = f"DR${HYBRID_INDEX}$I", f"DR${HYBRID_INDEX}$VR"
    sql_tables = f"""SELECT table_name FROM user_tables
WHERE  table_name LIKE 'DR${HYBRID_INDEX}$%' OR table_name LIKE 'VECTOR$DR${HYBRID_INDEX}%'
ORDER  BY table_name"""
    sql_tokens = f"""SELECT token_text, token_count
FROM   {t_i}
ORDER  BY token_count DESC
FETCH FIRST 15 ROWS ONLY"""
    sql_pieces = f"""SELECT doc_chunk_id, doc_chunk_length, doc_chunk_text, VECTOR_DIMS(doc_embedding)
FROM   {t_vr}
ORDER  BY doc_docid, doc_chunk_id
FETCH FIRST 5 ROWS ONLY"""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT COUNT(*) FROM user_indexes WHERE index_name = :n", {"n": HYBRID_INDEX})
            if (await cursor.fetchone())[0] == 0:
                return {"exists": False, "index_name": HYBRID_INDEX}
            await cursor.execute(sql_tables)
            names = [r[0] for r in await cursor.fetchall()]
            tables = []
            for n in names:
                try:
                    await cursor.execute(f'SELECT COUNT(*) FROM "{n}"')
                    cnt = (await cursor.fetchone())[0]
                except Exception as e:
                    logger.warning("[hvi-internals] %s 행 수 조회 실패: %s", n, e)
                    cnt = None
                tables.append({"name": n, "rows": cnt, "role": _hvi_role(n)})
            await cursor.execute(f"SELECT COUNT(*) FROM {t_i}")
            token_total = (await cursor.fetchone())[0]
            await cursor.execute(sql_tokens)
            tokens = [{"text": r[0], "count": r[1]} for r in await cursor.fetchall()]
            await cursor.execute(sql_pieces)
            pieces = [{"chunk_id": r[0], "length": r[1], "text": (r[2] or "")[:100], "dims": r[3]} for r in await cursor.fetchall()]
    return {
        "exists": True, "index_name": HYBRID_INDEX, "tables": tables,
        "token_total": token_total, "tokens": tokens, "pieces": pieces,
        "sql": {"tables": sql_tables, "tokens": sql_tokens, "pieces": sql_pieces},
    }


HVI_FILTER_FETCH = 200   # 문서를 고르면 이만큼 받아 앱이 거른다(인덱스에 문서 조건을 줄 수 없다)


async def hybrid_index_search(pool, query: str, top_k: int = 5, fusion: str = "UNION", scorer: str = "rrf", doc_id: int | None = None) -> dict:
    """DBMS_HYBRID_VECTOR.SEARCH — JSON 한 덩어리로 텍스트+벡터 융합 검색. 반환 점수: score(융합)·vector_score·text_score (0~100).

    채점은 RRF(순위 융합). 2026-12-09 까지는 RSF 였는데, 같은 질문 · 같은 인덱스에서 요청 개수(topN)에 따라 위쪽 순위가 바뀌었다
    (19문항 3위 안 적중이 5 · 10 · 20개 요청에 10 · 8 · 9. RRF 는 11 · 12 · 12).
    문서를 고르면(doc_id) 넉넉히 받아 앱이 거른다 — 이 인덱스에는 문서 조건을 줄 자리가 없다.
    """
    start = time.time()
    ctx = to_contains_query(query) or query
    top_n = top_k if doc_id is None else max(HVI_FILTER_FETCH, top_k)
    spec = {
        "hybrid_index_name": HYBRID_INDEX,
        "search_scorer": scorer,
        "search_fusion": fusion,
        "vector": {"search_text": query, "search_mode": "DOCUMENT", "aggregator": "MAX", "score_weight": 1},
        "text": {"contains": ctx, "score_weight": 1},
        "return": {"values": ["rowid", "score", "vector_score", "text_score"], "topN": top_n},
    }
    spec_json = json.dumps(spec, ensure_ascii=False)
    filter_note = (f"\n-- 문서 고르기: 인덱스에 문서 조건을 줄 수 없어 {top_n}개를 받아 doc_id = {doc_id} 인 것만 남긴다(앱)" if doc_id is not None else "")
    sql_executed = f"""-- Hybrid Vector Index (Oracle 26ai): 인덱스 하나가 텍스트 + 벡터를 함께 서빙, 융합은 DB 가
-- search_fusion={fusion} · search_scorer={scorer} · 텍스트 조건(ACCUM 변환): '{ctx}'{filter_note}
SELECT DBMS_HYBRID_VECTOR.SEARCH(JSON('{spec_json}')) FROM dual"""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT DBMS_HYBRID_VECTOR.SEARCH(JSON(:j)) FROM dual", {"j": spec_json})
            raw = (await cursor.fetchone())[0]
            raw = await _lob_to_str(raw) if hasattr(raw, "read") else raw
            hits = json.loads(raw) if raw else []
            chunks = []
            by_rid = {}
            rids = [h["rowid"] for h in hits]
            for i in range(0, len(rids), 100):      # IN 목록은 100개씩
                part = rids[i:i + 100]
                ph = ", ".join(f":r{k}" for k in range(len(part)))
                await cursor.execute(f"SELECT ROWIDTOCHAR(ROWID), chunk_id, chunk_text, source_file, page_num, doc_id FROM doc_chunks WHERE ROWID IN ({ph})",
                                     {f"r{k}": r for k, r in enumerate(part)})
                for r in await cursor.fetchall():
                    if doc_id is not None and r[5] != doc_id:
                        continue
                    by_rid[r[0]] = {"chunk_id": r[1], "chunk_text": await _lob_to_str(r[2]) if hasattr(r[2], "read") else r[2], "source_file": r[3], "page_num": r[4]}
            for h in hits:
                c = by_rid.get(h["rowid"])
                if not c:
                    continue
                chunks.append({**c, "similarity": round((h.get("vector_score") or 0) / 100, 4),
                               "keyword_score": round(h.get("text_score") or 0, 1),
                               "hybrid_score": round((h.get("score") or 0) / 100, 4)})
                if len(chunks) >= top_k:
                    break
    return {"chunks": chunks, "match_count": len(chunks), "sql_executed": sql_executed, "elapsed_ms": int((time.time() - start) * 1000),
            "fusion": fusion, "scorer": scorer, "contains_query": ctx}


# === Search Functions ===

async def vector_search(pool, query: str, top_k: int = 5, doc_id: int | None = None) -> dict:
    """벡터 유사도 검색 — 근사(approximate) 검색으로 HNSW 인덱스를 탄다.

    2026-09-08 실측(설계서 05 §6.6 보완 ①): 그전까지 `WHERE embedding IS NOT NULL … FETCH FIRST` 였다.
    이 둘이 각각 인덱스를 막았다 — (1) 정확 검색(FETCH FIRST)은 정의상 전체를 훑고,
    (2) `embedding IS NOT NULL` 술어가 붙으면 `FETCH APPROX FIRST` 여도 옵티마이저가 TABLE ACCESS FULL 을 고른다.
    술어를 걷어내면 계획이 VECTOR INDEX HNSW SCAN 으로 바뀐다(180청크 100ms → 71ms; 수치보다 계획이 증거다).
    이 ADB 에서는 술어만 없으면 FETCH FIRST 도 HNSW 를 탔다 — APPROX 는 의도를 SQL 에 적는 것이고, 인덱스를 죽인 건 술어였다.
    NULL 임베딩 행은 인덱스에 없으므로 근사 검색에서 자연히 빠진다.

    문서를 고르면(doc_id) `WHERE doc_id = :doc_id` 가 붙는다. 2026-12-09 실측(조각 620개): 이때 계획은 HNSW 가 아니라
    TABLE ACCESS FULL + filter — 그 문서의 조각만 놓고 정확 검색한다. 벡터 컬럼의 술어와 달리 이것은 뜻한 대로다(결과가 정확하다).
    """
    start = time.time()
    where = "WHERE doc_id = :doc_id" if doc_id is not None else ""
    where_disp = f"WHERE doc_id = {doc_id}" if doc_id is not None else ""
    head_disp = ("-- 문서 고르기: 그 문서의 조각만 놓고 정확 검색한다(이 크기에서는 HNSW 대신 전체 읽기 + 거르기)"
                 if doc_id is not None else
                 "-- 근사 검색(FETCH APPROX FIRST): HNSW 인덱스 doc_chunks_hnsw_idx 를 탄다 (「내부」 서브탭의 실행계획 참조)")
    extra = {"doc_id": doc_id} if doc_id is not None else {}

    if settings.EMBEDDING_SOURCE == "database":
        # VECTOR_EMBEDDING 은 반드시 스칼라 서브쿼리 (SELECT ... FROM dual) 로 감싼다.
        # 인라인으로 두면 행마다 재평가되어 79청크에 5.4초가 걸렸다(2026-09-04 실측).
        sql = f"""
            SELECT chunk_id, chunk_text, source_file, page_num,
                   VECTOR_DISTANCE(embedding,
                       (SELECT VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} USING :query AS data)
                        FROM dual),
                       COSINE) AS distance
            FROM doc_chunks
            {where}
            ORDER BY distance
            FETCH APPROX FIRST :top_k ROWS ONLY
        """
        sql_executed = f"""{head_disp}
SELECT chunk_id, chunk_text, source_file, page_num,
       VECTOR_DISTANCE(embedding,
           (SELECT VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} USING '{query}' AS data)
            FROM dual),
           COSINE) AS distance
FROM doc_chunks{chr(10) + where_disp if where_disp else ""}
ORDER BY distance
FETCH APPROX FIRST {top_k} ROWS ONLY"""

        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, {"query": query, "top_k": top_k, **extra})
                rows = await cursor.fetchall()
    else:
        # 외부 임베딩 사용
        query_vector = await get_embedding_external(query)
        query_vec_str = _vec_to_str(query_vector)
        sql = f"""
            SELECT chunk_id, chunk_text, source_file, page_num,
                   VECTOR_DISTANCE(embedding, TO_VECTOR(:query_vector), COSINE) AS distance
            FROM doc_chunks
            {where}
            ORDER BY distance
            FETCH APPROX FIRST :top_k ROWS ONLY
        """
        sql_executed = f"""-- 외부 임베딩 API ({settings.EMBEDDING_MODEL}) 사용 · 근사 검색(FETCH APPROX FIRST)
SELECT chunk_id, chunk_text, source_file, page_num,
       VECTOR_DISTANCE(embedding, TO_VECTOR('<{len(query_vector)}차원 벡터>'), COSINE) AS distance
FROM doc_chunks{chr(10) + where_disp if where_disp else ""}
ORDER BY distance
FETCH APPROX FIRST {top_k} ROWS ONLY"""

        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, {"query_vector": query_vec_str, "top_k": top_k, **extra})
                rows = await cursor.fetchall()

    chunks = []
    for row in rows:
        chunk_text = await _lob_to_str(row[1]) if hasattr(row[1], 'read') else row[1]
        similarity = 1 - (row[4] if row[4] else 0)  # cosine distance -> similarity
        chunks.append({
            "chunk_id": row[0],
            "chunk_text": chunk_text,
            "source_file": row[2],
            "page_num": row[3],
            "similarity": round(similarity, 4),
        })

    elapsed = int((time.time() - start) * 1000)

    return {
        "chunks": chunks,
        "match_count": len(chunks),
        "sql_executed": sql_executed,
        "elapsed_ms": elapsed,
    }


async def keyword_search(pool, query: str, top_k: int = 5, doc_id: int | None = None) -> dict:
    """전통적 키워드 검색을 수행한다. 문서를 고르면(doc_id) 그 문서의 조각만."""
    start = time.time()

    # CONTAINS 사용 시도, 실패하면 LIKE로 대체
    keyword = f"%{query}%"
    # 자연어 문장을 그대로 넣으면 ORA-29902 로 터진다 → ACCUM 구문으로 변환
    ctx_query = to_contains_query(query)
    doc_cond = " AND doc_id = :doc_id" if doc_id is not None else ""
    doc_disp = f"\n  AND doc_id = {doc_id}" if doc_id is not None else ""
    extra = {"doc_id": doc_id} if doc_id is not None else {}

    try:
        if ctx_query is None:
            raise ValueError("CONTAINS 로 변환할 토큰이 없습니다.")
        # Oracle Text CONTAINS 시도
        sql_contains = f"""
            SELECT chunk_text, source_file, page_num, SCORE(1) AS relevance, chunk_id
            FROM doc_chunks
            WHERE CONTAINS(chunk_text, :query, 1) > 0{doc_cond}
            ORDER BY relevance DESC
            FETCH FIRST :top_k ROWS ONLY
        """
        sql_executed = f"""-- 질의 변환(ACCUM): '{query}'
--            → '{ctx_query}'
SELECT chunk_text, source_file, page_num, SCORE(1) AS relevance
FROM doc_chunks
WHERE CONTAINS(chunk_text, '{ctx_query}', 1) > 0{doc_disp}
ORDER BY relevance DESC
FETCH FIRST {top_k} ROWS ONLY"""

        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql_contains, {"query": ctx_query, "top_k": top_k, **extra})
                rows = await cursor.fetchall()

    except Exception as e:
        logger.warning("[keyword] CONTAINS 실패 → LIKE 폴백: %s", str(e).splitlines()[0][:150])
        # CONTAINS 실패 시 LIKE로 대체
        sql_like = f"""
            SELECT chunk_text, source_file, page_num, 0 AS relevance, chunk_id
            FROM doc_chunks
            WHERE LOWER(chunk_text) LIKE LOWER(:keyword){doc_cond}
            FETCH FIRST :top_k ROWS ONLY
        """
        sql_executed = f"""SELECT chunk_text, source_file, page_num
FROM doc_chunks
WHERE LOWER(chunk_text) LIKE LOWER('%{query}%'){doc_disp}
FETCH FIRST {top_k} ROWS ONLY"""

        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql_like, {"keyword": keyword, "top_k": top_k, **extra})
                rows = await cursor.fetchall()

    chunks = []
    for row in rows:
        chunk_text = await _lob_to_str(row[0]) if hasattr(row[0], 'read') else row[0]
        chunks.append({
            "chunk_id": row[4],
            "chunk_text": chunk_text,
            "source_file": row[1],
            "page_num": row[2],
            "similarity": None,
            "keyword_score": round(row[3] or 0, 1),
        })

    elapsed = int((time.time() - start) * 1000)

    return {
        "chunks": chunks,
        "match_count": len(chunks),
        "sql_executed": sql_executed,
        "elapsed_ms": elapsed,
    }


async def compare_search(pool, query: str, top_k: int = 5, doc_id: int | None = None) -> dict:
    """키워드 검색과 벡터 검색을 동시에 수행하여 비교한다."""
    keyword_results = await keyword_search(pool, query, top_k, doc_id)
    vector_results = await vector_search(pool, query, top_k, doc_id)

    return {
        "keyword_results": keyword_results,
        "vector_results": vector_results,
    }


async def hybrid_search(pool, query: str, top_k: int = 5, vector_weight: float = 0.7, doc_id: int | None = None) -> dict:
    """하이브리드 검색: 키워드 점수 + 벡터 유사도를 단일 SQL에서 결합한다 (Oracle 26ai).

    hybrid_score = vector_weight × vector_similarity + (1 - vector_weight) × keyword_score/100

    키워드 점수는 Oracle Text 의 CONTAINS/SCORE 를 우선 사용하고, Text 인덱스가 없거나
    질의 구문이 맞지 않으면 LIKE 로 폴백한다(2026-09-04 신설 — 그전에는 CONTAINS 를
    아예 시도하지 않고 LIKE 만 썼다. CLAUDE.md 기술과 코드가 갈라져 있었다).

    SCORE(n) 은 같은 문장의 WHERE 에 CONTAINS(..., n) 이 있어야 쓸 수 있는데, WHERE 에
    두면 키워드 미매칭 청크가 걸러져 "벡터 후보 전체를 키워드로 가점"이라는 하이브리드
    의미가 깨진다. 그래서 CONTAINS 는 LEFT JOIN 서브쿼리로 분리하고 NVL 로 0 을 채운다.
    """
    start = time.time()
    keyword_weight = round(1 - vector_weight, 2)
    # 자연어 문장을 그대로 CONTAINS 에 넣으면 ORA-29902 → ACCUM 구문으로 변환.
    # None 이면 쓸 만한 토큰이 없다는 뜻이니 곧바로 LIKE 로 간다.
    ctx_query = to_contains_query(query)
    doc_cond = " AND c.doc_id = :doc_id" if doc_id is not None else ""
    doc_disp = f" AND c.doc_id = {doc_id}" if doc_id is not None else ""
    doc_binds = {"doc_id": doc_id} if doc_id is not None else {}

    # ── 임베딩 소스별 "질의 벡터" 표현식과 바인드 준비 ──
    if settings.EMBEDDING_SOURCE == "database":
        # VECTOR_EMBEDDING 을 스칼라 서브쿼리로 감싸는 것이 핵심이다(2026-09-04 실측).
        # 인라인으로 두면 하이브리드의 복합 ORDER BY 때문에 행마다 재평가되어
        # 79청크에 11.3초가 걸렸다. (SELECT ... FROM dual) 로 감싸면 Oracle 이
        # 스칼라 서브쿼리 캐싱으로 1회만 평가한다 → 0.11초. 약 100배.
        qvec_sql = f"(SELECT VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} USING :qtext AS data) FROM dual)"
        qvec_display = f"(SELECT VECTOR_EMBEDDING({settings.EMBEDDING_MODEL} USING '{query}' AS data) FROM dual)"
        qvec_binds = {"qtext": query}
    else:
        query_vector = await get_embedding_external(query)
        qvec_sql = "TO_VECTOR(:qvec)"
        qvec_display = "TO_VECTOR(<query_vector>)"
        qvec_binds = {"qvec": _vec_to_str(query_vector)}

    def build(keyword_mode: str):
        """keyword_mode: 'contains' | 'like' → (sql, binds, display)"""
        if keyword_mode == "contains":
            kw_join = (
                "LEFT JOIN (SELECT chunk_id, SCORE(1) AS kw_score FROM doc_chunks\n"
                "           WHERE CONTAINS(chunk_text, :kw, 1) > 0) k ON k.chunk_id = c.chunk_id"
            )
            kw_expr = "NVL(k.kw_score, 0)"
            kw_binds = {"kw": ctx_query}
            note = (f"-- 키워드: Oracle Text CONTAINS + SCORE (doc_chunks_text_idx)\n"
                    f"-- 질의 변환(ACCUM): '{query}' → '{ctx_query}'")
        else:
            kw_join = ""
            kw_expr = "CASE WHEN LOWER(c.chunk_text) LIKE LOWER(:kw) THEN 100 ELSE 0 END"
            kw_binds = {"kw": f"%{query}%"}
            note = "-- 키워드: LIKE 폴백 (Oracle Text 인덱스 없음/질의 부적합)"

        sql = f"""
            SELECT c.chunk_id, c.chunk_text, c.source_file, c.page_num,
                   VECTOR_DISTANCE(c.embedding, {qvec_sql}, COSINE) AS vec_distance,
                   {kw_expr} AS keyword_score
            FROM doc_chunks c
            {kw_join}
            WHERE c.embedding IS NOT NULL{doc_cond}
            ORDER BY ({vector_weight} * (1 - VECTOR_DISTANCE(c.embedding, {qvec_sql}, COSINE))
                    + {keyword_weight} * {kw_expr} / 100) DESC
            FETCH FIRST :top_k ROWS ONLY
        """
        binds = {**qvec_binds, **kw_binds, **doc_binds, "top_k": top_k}
        display = f"""-- 수동 하이브리드(가중합): 단일 SQL 에서 키워드 + 벡터 결합
-- hybrid_score = {vector_weight} × vector_similarity + {keyword_weight} × keyword_score/100
-- ORDER BY 가 가중합 식이라 근사 검색(APPROX)이 걸리지 않는다 → 정확 검색(전체 스캔). 26ai 의 Hybrid Vector Index 는 「하이브리드 인덱스」 모드.
{note}
SELECT c.chunk_id, c.chunk_text, c.source_file, c.page_num,
       VECTOR_DISTANCE(c.embedding, {qvec_display}, COSINE) AS vec_distance,
       {kw_expr.replace(':kw', repr(query))} AS keyword_score
FROM doc_chunks c
{kw_join.replace(':kw', repr(query))}
WHERE c.embedding IS NOT NULL{doc_disp}
ORDER BY ({vector_weight} * (1 - vec_distance) + {keyword_weight} * keyword_score/100) DESC
FETCH FIRST {top_k} ROWS ONLY"""
        return sql, binds, display

    async def run(sql, binds):
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, binds)
                return await cursor.fetchall()

    keyword_mode = "contains" if ctx_query else "like"
    sql, binds, sql_display = build(keyword_mode)
    try:
        rows = await run(sql, binds)
    except Exception as e:
        if keyword_mode == "like":
            raise
        logger.warning("[hybrid] CONTAINS 실패 → LIKE 폴백: %s", str(e).splitlines()[0][:160])
        keyword_mode = "like"
        sql, binds, sql_display = build(keyword_mode)
        rows = await run(sql, binds)

    chunks = []
    for row in rows:
        chunk_text = await _lob_to_str(row[1]) if hasattr(row[1], 'read') else row[1]
        vec_distance = row[4] if row[4] else 0
        keyword_score_raw = row[5] if row[5] else 0
        vec_similarity = 1 - vec_distance
        hybrid_score = vector_weight * vec_similarity + keyword_weight * (keyword_score_raw / 100)
        chunks.append({
            "chunk_id": row[0],
            "chunk_text": chunk_text,
            "source_file": row[2],
            "page_num": row[3],
            "similarity": round(vec_similarity, 4),
            "keyword_score": round(keyword_score_raw, 1),
            "hybrid_score": round(hybrid_score, 4),
        })

    return {
        "chunks": chunks,
        "match_count": len(chunks),
        "sql_executed": sql_display,
        "elapsed_ms": int((time.time() - start) * 1000),
        "vector_weight": vector_weight,
        "keyword_weight": keyword_weight,
        "keyword_mode": keyword_mode,
    }


# === 질문 다듬기 · 재정렬 (2026-12-09) ===
# 문서의 낱말과 다른 말로 묻는 질문(「벌금」 ↔ 「환매수수료」)을 줄이는 두 단계. 둘 다 앱의 LLM(기본 = DB 의 chat 프로필)을 한 번씩 부른다.
# 19문항 측정(3위 안 적중, 지금 조각 그대로): 의미 검색 12 → 다듬기 15 · 재정렬 15 · 둘 다 16. 근거와 한계는 docs/design/08.
# 실패하면 원래 질문 · 원래 순서로 넘어가고 까닭을 응답에 싣는다 — 검색 자체는 멈추지 않는다.

_SEARCH_LLM_SYSTEM = "너는 문서 검색을 돕는다. 지시한 것만 출력한다."
REWRITE_PROMPT = ("아래 질문으로 회사의 규정 · 약관 · 설명서 같은 공식 문서를 찾으려 한다. 그런 문서에 실제로 쓰였을 법한 "
                  "공식 용어로 질문을 한 문장으로 바꿔 써라. 질문에 없는 사실은 보태지 말고, 바꾼 문장 한 줄만 출력하라.\n\n질문: ")
RERANK_MIN_CANDIDATES = 10    # 재정렬에 넘기는 후보 수 — 측정한 값
RERANK_MAX_CANDIDATES = 20
RERANK_CHARS = 700            # 후보 조각마다 LLM 에 보여 주는 글자 수


def clean_rewritten(raw: str) -> str | None:
    """LLM 이 돌려준 글에서 바꾼 질문 한 줄을 고른다. 쓸 것이 없으면 None."""
    for line in (raw or "").splitlines():
        t = re.sub(r"^(바꾼\s*(문장|질문)|질문|답변?)\s*[:：]\s*", "", line.strip())
        t = t.strip("\"'`「」“”‘’ ")
        if len(t) >= 2:
            return t[:300]
    return None


async def rewrite_query(query: str, provider: str = None) -> dict:
    """질문을 문서 말투로 한 번 바꿔 쓴다 → {original, rewritten(없으면 None), elapsed_ms, error?}."""
    from app.llm_client import call_llm

    start = time.time()
    out = {"original": query, "rewritten": None}
    try:
        raw = await call_llm(REWRITE_PROMPT + query, provider=provider, system_prompt=_SEARCH_LLM_SYSTEM)
        out["rewritten"] = clean_rewritten(raw)
        if not out["rewritten"]:
            out["error"] = "LLM 이 바꾼 문장을 돌려주지 않았습니다."
    except Exception as e:
        out["error"] = (redact(str(e)).splitlines() or ["알 수 없는 오류"])[0][:200]
    if out.get("error"):
        logger.warning("[search] 질문 다듬기 실패 → 원래 질문으로 찾는다: %s", out["error"])
    out["elapsed_ms"] = int((time.time() - start) * 1000)
    return out


MERGE_RRF_K = 60


def merge_ranked(original: list, rewritten: list, keep: int) -> list:
    """원래 질문의 결과와 다듬은 질문의 결과를 순위 융합(RRF, 1 ÷ (60 + 순위)의 합)으로 합친다.

    다듬은 질문만으로 찾으면 LLM 이 문장을 어떻게 바꾸느냐에 따라 원래 질문이 찾던 것을 잃는다
    (2026-12-09 실측, 19문항 3위 안: 같은 프롬프트의 두 답으로 12 · 15 — 합치면 15 · 14).
    조각마다 found_by(both · original · rewritten)를 남긴다. 점수가 같으면 원래 질문의 순위가 앞선 것 먼저.
    """
    def key(c):
        return c.get("chunk_id") if c.get("chunk_id") is not None else (c.get("source_file"), c.get("page_num"), (c.get("chunk_text") or "")[:80])

    score, first_rank, by, found = {}, {}, {}, {}
    for name, chunks in (("original", original), ("rewritten", rewritten)):
        for rank, c in enumerate(chunks or [], 1):
            k = key(c)
            score[k] = score.get(k, 0.0) + 1.0 / (MERGE_RRF_K + rank)
            first_rank.setdefault(k, (0 if name == "original" else 1, rank))
            by.setdefault(k, c)
            found[k] = "both" if k in found and found[k] != name else name
    order = sorted(score, key=lambda k: (-score[k], first_rank[k]))[:keep]
    return [{**by[k], "found_by": found[k]} for k in order]


def rerank_candidates(top_k: int) -> int:
    """재정렬을 켰을 때 검색이 가져올 후보 수 — 보여 줄 개수의 두 배, 10~20."""
    return min(RERANK_MAX_CANDIDATES, max(RERANK_MIN_CANDIDATES, top_k * 2))


def parse_rerank(raw: str, n_candidates: int, keep: int) -> list | None:
    """LLM 답에서 번호 목록을 읽는다 — 범위 밖 · 되풀이된 번호는 버린다. 읽을 것이 없으면 None."""
    m = re.search(r"\[[\d,\s]+\]", raw or "")
    if not m:
        return None
    picks = []
    for x in re.findall(r"\d+", m.group(0)):
        n = int(x)
        if 1 <= n <= n_candidates and n not in picks:
            picks.append(n)
    return picks[:keep] or None


async def rerank_chunks(query: str, chunks: list, keep: int, provider: str = None) -> dict:
    """검색이 가져온 후보를 LLM 이 keep 개로 다시 고른다 → {chunks, candidates, picked, filled, elapsed_ms, error?}.

    조각마다 `rank_before`(검색이 매긴 순위)를 단다 — 화면이 「7위 → 1위」 를 보여 준다.
    LLM 이 덜 골랐으면 남은 자리는 검색 순서로 채우고(filled), 번호를 못 읽었거나 호출이 실패하면 검색 순서 그대로 돌려준다.
    """
    from app.llm_client import call_llm

    start = time.time()
    for i, c in enumerate(chunks, 1):
        c["rank_before"] = i
    out = {"candidates": len(chunks), "picked": [], "filled": 0}
    kept = chunks[:keep]
    if len(chunks) > 1:
        body = "\n\n".join(f"[{c['rank_before']}] {(c.get('chunk_text') or '')[:RERANK_CHARS]}" for c in chunks)
        n = min(keep, len(chunks))
        prompt = (f"질문에 답하는 데 가장 쓸모 있는 조각 {n}개를 쓸모 있는 순서로 골라 번호만 JSON 배열로 출력하라(예: [4,1,7]).\n\n"
                  f"질문: {query}\n\n{body}")
        try:
            raw = await call_llm(prompt, provider=provider, system_prompt=_SEARCH_LLM_SYSTEM)
            picks = parse_rerank(raw, len(chunks), keep)
            if picks is None:
                out["error"] = "LLM 답에서 번호 목록을 읽지 못했습니다."
            else:
                out["picked"] = picks
                kept = [chunks[n - 1] for n in picks]
                for c in chunks:                      # 덜 골랐으면 검색 순서로 채운다
                    if len(kept) >= min(keep, len(chunks)):
                        break
                    if c["rank_before"] not in picks:
                        kept.append(c)
                        out["filled"] += 1
        except Exception as e:
            out["error"] = (redact(str(e)).splitlines() or ["알 수 없는 오류"])[0][:200]
        if out.get("error"):
            logger.warning("[search] 재정렬 실패 → 검색 순서 그대로: %s", out["error"])
    out["chunks"] = kept
    out["elapsed_ms"] = int((time.time() - start) * 1000)
    return out


# === RAG Answer Generation ===

def rag_context(chunks: list) -> str:
    """답변 프롬프트의 참고 문서 — 조각마다 번호와 출처(문서 이름 · 쪽)를 머리에 단다.

    번호는 응답의 `chunks` 순서(1부터)와 같다 — 글이 빈 조각은 건너뛰지만 번호는 그대로 둔다.
    답이 문장 끝에 그 번호를 적으면([1]) 화면이 그 조각으로 이어 준다(2026-12-10, 근거 따라가기).
    2026-12-09 까지는 조각 글만 이어 붙여, 답이 어느 문서 몇 쪽에서 왔는지 LLM 이 알 길이 없었다.
    """
    parts = []
    for i, c in enumerate(chunks, 1):
        text = c.get("chunk_text")
        if text:
            parts.append(f"[{i}] {c.get('source_file') or '문서'} p.{c.get('page_num') or '?'}\n{text}")
    return "\n\n".join(parts)


# [1] · [1, 3] 과 【1】 · 【1†L3-L5】 — gpt-oss-120b 는 [1] 처럼 적으라고 해도 【1】 로 적는다(2026-12-10 실측). 둘 다 읽는다
_CITE_RE = re.compile(r"[\[【](\d{1,2}(?:\s*[,·]\s*\d{1,2})*)(?:†[^\]】]*)?[\]】]")


def cited_numbers(answer: str, n_chunks: int) -> list[int]:
    """답이 근거로 적은 조각 번호 — 나온 순서대로, 겹치지 않게. 조각 수를 넘는 번호는 버린다([2024] 같은 것)."""
    out: list[int] = []
    for m in _CITE_RE.finditer(answer or ""):
        for part in re.split(r"[,·]", m.group(1)):
            k = int(part)
            if 1 <= k <= n_chunks and k not in out:
                out.append(k)
    return out


async def generate_rag_answer(query: str, chunks: list, provider: str = None) -> str:
    """검색된 청크를 컨텍스트로 외부 LLM API를 통해 답변을 생성한다."""
    from app.llm_client import call_llm

    context = rag_context(chunks)

    system_prompt = (
        "당신은 문서 기반 질의응답 AI 어시스턴트입니다. "
        "제공된 참고 문서 내용만을 근거로 한국어로 답변하세요. "
        "문서에 없는 내용은 답변하지 마세요."
    )

    prompt = f"""다음 문서 내용을 참고하여 질문에 한국어로 답변하세요.
참고 문서는 조각마다 [번호] 문서 이름 p.쪽 으로 시작합니다.

[참고 문서]
{context}

[질문]
{query}

반드시 참고 문서에 있는 내용만을 근거로 답변하세요.
답의 근거로 쓴 조각의 번호를 해당 문장 끝에 [1] 처럼 적으세요(여럿이면 [1][3]). 문서 이름이나 쪽은 적지 않아도 됩니다.
참고 문서에서 답을 찾을 수 없으면 「참고 문서에서 답을 찾지 못했습니다.」 라고만 답하고 번호는 적지 마세요."""

    try:
        return await call_llm(prompt, provider=provider, system_prompt=system_prompt)
    except Exception as e:
        logger.warning("[rag] 답변 생성 실패: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
        return f"LLM 답변 생성 중 오류: {str(e)}"


# === Document Management ===

async def list_documents(pool) -> list:
    """업로드된 문서 목록을 조회한다. 각 문서의 임베딩 차원 수도 포함."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("""
                SELECT d.doc_id, d.filename, d.upload_date, d.status, d.chunks_count,
                       (SELECT VECTOR_DIMENSION_COUNT(c.embedding)
                        FROM doc_chunks c
                        WHERE c.doc_id = d.doc_id AND c.embedding IS NOT NULL
                        AND ROWNUM = 1) AS embed_dim
                FROM documents d
                ORDER BY d.upload_date DESC
            """)
            rows = await cursor.fetchall()
            return [
                {
                    "doc_id": row[0],
                    "filename": row[1],
                    "upload_date": row[2].isoformat() if row[2] else None,
                    "status": row[3],
                    "chunks_count": row[4],
                    "embed_dim": row[5],
                }
                for row in rows
            ]


async def _delete_rows(cursor, doc_id: int) -> None:
    await cursor.execute("DELETE FROM doc_chunks WHERE doc_id = :doc_id", {"doc_id": doc_id})
    await cursor.execute("DELETE FROM documents WHERE doc_id = :doc_id", {"doc_id": doc_id})


async def delete_document(pool, doc_id: int) -> bool:
    """문서 및 관련 청크를 삭제한다. 연결을 보지 않는다 — 연결을 스스로 관리하는 scripts/di_vector.py 용. API 는 delete_unlinked_document."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await _delete_rows(cursor, doc_id)
            await conn.commit()
            return True


# === 삭제 보호 — 라이브 데모의 내규(DI_DOC.vec_doc_id)와 연결된 문서 · 테이블은 삭제하지 않는다 ===

class DeleteBlocked(Exception):
    """연결이 있거나 확인하지 못해 삭제를 거부한다. linked = read_rule_links 의 결과."""

    def __init__(self, reason: str, linked: dict | None):
        super().__init__(reason)
        self.linked = linked


async def read_rule_links(cursor, doc_id: int | None = None) -> dict | None:
    """{"rules": [내규 제목], "spaces": [문서 세트]} — doc_id 가 없으면 연결 전부.

    DI_DOC 테이블이 없으면(ORA-00942) 연결 없음, 그 밖의 조회 실패는 None(확인하지 못함).
    """
    one = "" if doc_id is None else " AND vec_doc_id = :doc_id"
    try:
        await cursor.execute(f"SELECT space_key, title FROM di_doc WHERE vec_doc_id IS NOT NULL{one} ORDER BY space_key, doc_code, version_label",
                             {} if doc_id is None else {"doc_id": doc_id})
        rows = await cursor.fetchall()
    except Exception as e:
        if not is_missing_table(e):
            logger.warning("[vector links] 삭제 전 연결 조회 실패: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
            return None
        rows = []
    return {"rules": [title for _, title in rows], "spaces": sorted({space for space, _ in rows})}


def delete_blocked(linked: dict | None) -> str | None:
    """삭제를 거부할 사유. None = 삭제해도 된다. 시연 카드만 걸린 것(card_ids)은 막지 않는다."""
    if linked is None or linked.get("rules") is None:
        return "삭제할 수 없습니다 — 라이브 데모 내규와의 연결을 확인하지 못했습니다(DI_DOC 조회 실패)."
    rules = linked["rules"]
    if not rules:
        return None
    names = " · ".join(rules[:5]) + (f" 외 {len(rules) - 5}건" if len(rules) > 5 else "")
    spaces = linked.get("spaces") or []
    how = " / ".join(f"./venv/bin/python scripts/di_vector.py {s} --drop" for s in spaces) or "./venv/bin/python scripts/di_vector.py <문서 세트> --drop"
    where = f" (문서 세트: {', '.join(spaces)})" if spaces else ""
    return (f"삭제할 수 없습니다 — 라이브 데모 내규와의 연결 {len(rules)}건{where}: {names}. "
            f"연결 해제: {how} (그 문서 세트가 연결한 문서를 삭제하고 연결을 해제)")


async def _refuse_linked(cursor, doc_id: int | None = None) -> None:
    linked = await read_rule_links(cursor, doc_id)
    reason = delete_blocked(linked)
    if reason:
        raise DeleteBlocked(reason, linked)


async def delete_unlinked_document(pool, doc_id: int) -> None:
    """연결이 없는 것을 확인한 다음 같은 접속에서 삭제한다. 아니면 DeleteBlocked."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await _refuse_linked(cursor, doc_id)
            await _delete_rows(cursor, doc_id)
            await conn.commit()


async def get_index_info(pool) -> dict:
    """벡터 인덱스 메타데이터를 조회한다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            # 총 청크 수
            await cursor.execute("SELECT COUNT(*) FROM doc_chunks")
            total_chunks = (await cursor.fetchone())[0]

            # 임베딩이 있는 청크 수
            await cursor.execute("SELECT COUNT(*) FROM doc_chunks WHERE embedding IS NOT NULL")
            embedded_chunks = (await cursor.fetchone())[0]

            # 총 문서 수
            await cursor.execute("SELECT COUNT(*) FROM documents")
            total_docs = (await cursor.fetchone())[0]

            # 벡터 인덱스 정보
            index_info = None
            index_error = None
            try:
                await cursor.execute("""
                    SELECT index_name, index_type, status
                    FROM user_indexes
                    WHERE table_name = 'DOC_CHUNKS'
                    AND index_type LIKE '%VECTOR%'
                """)
                idx_row = await cursor.fetchone()
                if idx_row:
                    index_info = {
                        "index_name": idx_row[0],
                        "index_type": idx_row[1],
                        "status": idx_row[2],
                    }
            except Exception as e:
                index_error = (redact(str(e)).splitlines() or ["?"])[0][:200]
                logger.warning("[index-info] 벡터 인덱스 조회 실패: %s", index_error)

            # 차원은 설정값(EMBEDDING_DIM)이 아니라 실제 저장된 벡터에서 잰다 — 모델을 바꿔도 화면이 거짓말하지 않게 (2026-09-09, 보완 ⑤)
            actual_dims = None
            try:
                await cursor.execute("SELECT VECTOR_DIMS(embedding) FROM doc_chunks WHERE embedding IS NOT NULL FETCH FIRST 1 ROWS ONLY")
                r = await cursor.fetchone()
                actual_dims = r[0] if r else None
            except Exception as e:
                logger.warning("[index-info] VECTOR_DIMS 실측 실패: %s", e)

            return {
                "total_chunks": total_chunks,
                "embedded_chunks": embedded_chunks,
                "total_documents": total_docs,
                "embedding_model": settings.EMBEDDING_MODEL,
                "embedding_source": settings.EMBEDDING_SOURCE,
                "vector_dimensions": actual_dims if actual_dims is not None else settings.EMBEDDING_DIM,
                "dimensions_measured": actual_dims is not None,
                "distance_metric": "COSINE",
                "index": index_info,
                "index_error": index_error,   # 조회 자체가 실패하면 사유("인덱스 없음" 과 가른다)
                "hnsw_ddl": HNSW_DDL,
            }


async def get_embedding_info(pool, text: str) -> dict:
    """텍스트의 임베딩 과정 정보를 반환한다."""
    start = time.time()

    result = {
        "input_text": text[:200] + ("..." if len(text) > 200 else ""),
        "model": settings.EMBEDDING_MODEL,
        "source": settings.EMBEDDING_SOURCE,
        "dimensions": 768,
    }

    try:
        embedding = await get_embedding(pool, text)
        elapsed = int((time.time() - start) * 1000)
        result["processing_ms"] = elapsed
        result["success"] = True
        if embedding:
            result["vector_preview"] = str(embedding[:5]) + "..." if len(embedding) > 5 else str(embedding)
            result["dimensions"] = len(embedding)
    except Exception as e:
        elapsed = int((time.time() - start) * 1000)
        result["processing_ms"] = elapsed
        result["success"] = False
        result["error"] = str(e)

    return result


# === ONNX Model Info ===

async def get_onnx_models(pool) -> list:
    """DB에 로드된 ONNX 임베딩 모델 목록을 조회한다 (USER_MINING_MODELS)."""
    models = []
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    SELECT model_name, mining_function, algorithm, creation_date
                    FROM user_mining_models
                    WHERE algorithm = 'ONNX'
                    ORDER BY creation_date DESC
                """)
                rows = await cursor.fetchall()
                for row in rows:
                    models.append({
                        "model_name": row[0],
                        "mining_function": row[1],
                        "algorithm": row[2],
                        "creation_date": str(row[3]) if row[3] else None,
                    })
    except Exception as e:
        # USER_MINING_MODELS 뷰가 없거나 권한 부족 — 빈 목록(/api/health 도 이 함수를 쓴다)
        logger.warning("[onnx] 모델 목록 조회 실패: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
    return models


async def load_onnx_model(pool, model_name: str, onnx_data: bytes, metadata: dict = None) -> dict:
    """ONNX 파일(바이트)을 DB에 임베딩 모델로 적재한다.

    DBMS_VECTOR.LOAD_ONNX_MODEL(model_name, model_source(BLOB), metadata(JSON))
    """
    if metadata is None:
        metadata = {
            "function": "embedding",
            "embeddingOutput": "embedding",
            "input": {"input": ["DATA"]},
        }

    model_name = ident(model_name, "모델 이름")   # 라우터가 거르지만 본체에서도 — 이름이 PL/SQL 에 닿는다
    metadata_json = json.dumps(metadata).replace("'", "''")

    async with pool.acquire() as conn:
        with longer(conn, MODEL_LOAD_TIMEOUT_MS):
            async with conn.cursor() as cursor:
                # 임시 BLOB 생성 후 데이터 기록
                temp_blob = await conn.createlob(oracledb.DB_TYPE_BLOB)
                await temp_blob.write(onnx_data)

                # Step 1: 임시 테이블에 BLOB 저장
                await cursor.execute("""
                    DECLARE
                        v_cnt NUMBER;
                    BEGIN
                        SELECT COUNT(*) INTO v_cnt FROM user_tables WHERE table_name = 'ONNX_TEMP';
                        IF v_cnt = 0 THEN
                            EXECUTE IMMEDIATE 'CREATE TABLE onnx_temp (name VARCHAR2(200), data BLOB)';
                        END IF;
                    END;
                """)

                # 기존 데이터 삭제 후 삽입
                await cursor.execute("DELETE FROM onnx_temp WHERE name = :n", {"n": model_name})
                await cursor.execute(
                    "INSERT INTO onnx_temp (name, data) VALUES (:n, :d)",
                    {"n": model_name, "d": temp_blob},
                )
                await conn.commit()

                # Step 2: PL/SQL 내에서 BLOB을 읽어서 LOAD_ONNX_MODEL 호출
                plsql = f"""
                    DECLARE
                        v_blob BLOB;
                    BEGIN
                        SELECT data INTO v_blob FROM onnx_temp WHERE name = :model_name;
                        DBMS_VECTOR.LOAD_ONNX_MODEL(:model_name, v_blob, JSON('{metadata_json}'));
                        DELETE FROM onnx_temp WHERE name = :model_name;
                        COMMIT;
                    END;
                """
                await cursor.execute(plsql, {"model_name": model_name})
                await conn.commit()

    return {
        "model_name": model_name,
        "metadata": metadata,
        "size_bytes": len(onnx_data),
    }


async def load_onnx_model_cloud(pool, model_name: str, location_uri: str, onnx_file_name: str) -> dict:
    """OCI Object Storage에서 ONNX 파일을 가져와 DB에 적재한다.

    PL/SQL 흐름:
      1. DBMS_DATA_MINING.DROP_MODEL (기존 모델 제거)
      2. DBMS_CLOUD.GET_OBJECT → DATA_PUMP_DIR 로 복사
      3. DBMS_VECTOR.LOAD_ONNX_MODEL → DB 적재
    """
    start = time.time()
    clean_name = ident(model_name.strip().replace("-", "_").replace(" ", "_"), "모델 이름")
    object_uri = location_uri.rstrip("/") + "/" + onnx_file_name

    plsql = """
        DECLARE
            v_model_name VARCHAR2(200) := :model_name;
            v_file_name  VARCHAR2(200) := :file_name;
            v_uri        VARCHAR2(500) := :object_uri;
        BEGIN
            -- 기존 모델 삭제 (없으면 무시)
            BEGIN
                DBMS_DATA_MINING.DROP_MODEL(model_name => v_model_name);
            EXCEPTION WHEN OTHERS THEN NULL;
            END;

            -- Object Storage → DATA_PUMP_DIR
            DBMS_CLOUD.GET_OBJECT(
                credential_name => NULL,
                directory_name  => 'DATA_PUMP_DIR',
                object_uri      => v_uri
            );

            -- ONNX 모델 DB 적재
            DBMS_VECTOR.LOAD_ONNX_MODEL(
                directory  => 'DATA_PUMP_DIR',
                file_name  => v_file_name,
                model_name => v_model_name
            );
        END;
    """

    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            with longer(conn, MODEL_LOAD_TIMEOUT_MS):
                await cursor.execute(plsql, {"model_name": clean_name, "file_name": onnx_file_name, "object_uri": object_uri})
            await conn.commit()

    elapsed_ms = int((time.time() - start) * 1000)
    return {
        "model_name": clean_name,
        "onnx_file": onnx_file_name,
        "object_uri": object_uri,
        "elapsed_ms": elapsed_ms,
    }


async def drop_onnx_model(pool, model_name: str) -> dict:
    """DB에서 ONNX 모델을 삭제한다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("""
                BEGIN
                    DBMS_DATA_MINING.DROP_MODEL(:model_name);
                END;
            """, {"model_name": model_name})
            await conn.commit()

    return {"model_name": model_name, "status": "dropped"}


async def test_onnx_model(pool, model_name: str, sample_text: str = "테스트 문장입니다") -> dict:
    """ONNX 모델로 샘플 텍스트의 임베딩을 생성하여 정상 작동을 확인한다."""
    model_name = ident(model_name, "모델 이름")
    start = time.time()
    result = {
        "model_name": model_name,
        "sample_text": sample_text[:200],
        "sql_executed": f"SELECT VECTOR_EMBEDDING({model_name} USING '{sample_text[:50]}...' AS data) FROM dual",
    }

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(f"""
                    SELECT VECTOR_EMBEDDING({model_name} USING :text AS data) FROM dual
                """, {"text": sample_text})
                row = await cursor.fetchone()

                if row and row[0]:
                    vec = row[0]
                    dimensions = len(vec) if hasattr(vec, '__len__') else 0
                    result["success"] = True
                    result["dimensions"] = dimensions
                    result["vector_preview"] = str(vec[:5]) + "..." if dimensions > 5 else str(vec)
                    result["processing_ms"] = int((time.time() - start) * 1000)
                else:
                    result["success"] = False
                    result["error"] = "임베딩 결과가 없습니다."
    except Exception as e:
        result["success"] = False
        result["error"] = str(e)
        result["processing_ms"] = int((time.time() - start) * 1000)

    return result


async def get_onnx_model_detail(pool, model_name: str) -> dict:
    """ONNX 모델의 상세 정보를 조회한다."""
    detail = {"model_name": model_name}

    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            # 기본 정보
            try:
                await cursor.execute("""
                    SELECT model_name, mining_function, algorithm,
                           build_duration, model_size, creation_date
                    FROM user_mining_models
                    WHERE model_name = :mn
                """, {"mn": model_name})
                row = await cursor.fetchone()
                if row:
                    detail["mining_function"] = row[1]
                    detail["algorithm"] = row[2]
                    detail["build_duration"] = row[3]
                    detail["model_size"] = row[4]
                    detail["creation_date"] = str(row[5]) if row[5] else None
            except Exception:
                pass

            # 모델 속성 (DM$VA 뷰)
            try:
                await cursor.execute("""
                    SELECT attribute_name, attribute_value
                    FROM user_mining_model_attributes
                    WHERE model_name = :mn
                    ORDER BY attribute_name
                """, {"mn": model_name})
                rows = await cursor.fetchall()
                detail["attributes"] = {row[0]: row[1] for row in rows}
            except Exception:
                detail["attributes"] = {}

    return detail


# === Vector Store Table Management ===

async def _drop_tables(cursor) -> list[dict]:
    results = []
    # doc_chunks 먼저 삭제 (외래키 의존성)
    for tbl in ["DOC_CHUNKS", "DOCUMENTS"]:
        try:
            await cursor.execute(f"""
                DECLARE v_cnt NUMBER;
                BEGIN
                    SELECT COUNT(*) INTO v_cnt FROM user_tables WHERE table_name = '{tbl}';
                    IF v_cnt > 0 THEN
                        EXECUTE IMMEDIATE 'DROP TABLE {tbl.lower()} CASCADE CONSTRAINTS PURGE';
                    END IF;
                END;
            """)
            results.append({"table": tbl, "status": "dropped"})
        except Exception as e:
            results.append({"table": tbl, "status": "error", "message": str(e)})
    return results


async def drop_vector_tables(pool) -> dict:
    """Vector Store 테이블(doc_chunks, documents)을 삭제한다. 연결된 문서가 있거나 확인하지 못하면 DeleteBlocked."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await _refuse_linked(cursor)
            results = await _drop_tables(cursor)
            await conn.commit()
    return {
        "tables": results,
        "sql_executed": "DROP TABLE doc_chunks CASCADE CONSTRAINTS PURGE;\nDROP TABLE documents CASCADE CONSTRAINTS PURGE;",
    }


async def create_vector_tables_explicit(pool) -> dict:
    """Vector Store 테이블을 생성(또는 기존 테이블 연결)한다. HNSW 인덱스 포함."""
    results = []
    created = []
    existing = []

    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            # documents 테이블
            await cursor.execute("SELECT COUNT(*) FROM user_tables WHERE table_name = 'DOCUMENTS'")
            cnt = (await cursor.fetchone())[0]
            if cnt == 0:
                await cursor.execute("""
                    CREATE TABLE documents (
                        doc_id      NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                        filename    VARCHAR2(500),
                        upload_date TIMESTAMP DEFAULT SYSTIMESTAMP,
                        status      VARCHAR2(20) DEFAULT 'processing',
                        chunks_count NUMBER DEFAULT 0
                    )
                """)
                created.append("DOCUMENTS")
                results.append({"table": "DOCUMENTS", "status": "created"})
            else:
                existing.append("DOCUMENTS")
                results.append({"table": "DOCUMENTS", "status": "existing"})

            # doc_chunks 테이블
            await cursor.execute("SELECT COUNT(*) FROM user_tables WHERE table_name = 'DOC_CHUNKS'")
            cnt = (await cursor.fetchone())[0]
            if cnt == 0:
                await cursor.execute("""
                    CREATE TABLE doc_chunks (
                        chunk_id    NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                        doc_id      NUMBER NOT NULL,
                        chunk_text  CLOB,
                        source_file VARCHAR2(500),
                        page_num    NUMBER,
                        embedding   VECTOR
                    )
                """)
                created.append("DOC_CHUNKS")
                results.append({"table": "DOC_CHUNKS", "status": "created"})
            else:
                existing.append("DOC_CHUNKS")
                results.append({"table": "DOC_CHUNKS", "status": "existing"})

            # HNSW 벡터 인덱스
            await cursor.execute("SELECT COUNT(*) FROM user_indexes WHERE index_name = 'DOC_CHUNKS_HNSW_IDX'")
            idx_cnt = (await cursor.fetchone())[0]
            if idx_cnt == 0:
                try:
                    await cursor.execute("""
                        CREATE VECTOR INDEX doc_chunks_hnsw_idx
                        ON doc_chunks(embedding)
                        ORGANIZATION INMEMORY NEIGHBOR GRAPH
                        DISTANCE COSINE
                        WITH TARGET ACCURACY 95
                    """)
                    results.append({"table": "DOC_CHUNKS_HNSW_IDX", "status": "created"})
                except Exception as e:
                    results.append({"table": "DOC_CHUNKS_HNSW_IDX", "status": "error", "message": str(e)})
            else:
                results.append({"table": "DOC_CHUNKS_HNSW_IDX", "status": "existing"})

            await conn.commit()

    sql_list = []
    if "DOC_CHUNKS" in created:
        sql_list.append("""CREATE TABLE doc_chunks (
    chunk_id    NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doc_id      NUMBER NOT NULL,
    chunk_text  CLOB,
    source_file VARCHAR2(500),
    page_num    NUMBER,
    embedding   VECTOR
)""")
    sql_list.append("""CREATE VECTOR INDEX doc_chunks_hnsw_idx
ON doc_chunks(embedding)
ORGANIZATION INMEMORY NEIGHBOR GRAPH
DISTANCE COSINE
WITH TARGET ACCURACY 95""")

    return {
        "tables": results,
        "created": created,
        "existing": existing,
        "sql_executed": ";\n\n".join(sql_list) if sql_list else "-- 모든 테이블이 이미 존재합니다.",
    }


# === Table Inspection Queries ===

async def query_table_definition(pool, table_name: str = "DOC_CHUNKS") -> dict:
    """테이블 컬럼 정의를 USER_TAB_COLUMNS에서 조회한다."""
    sql = """SELECT COLUMN_ID, COLUMN_NAME, DATA_TYPE, DATA_LENGTH, NULLABLE
FROM USER_TAB_COLUMNS
WHERE TABLE_NAME = :table_name
ORDER BY COLUMN_ID"""
    sql_display = sql.replace(":table_name", f"'{table_name}'")

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, {"table_name": table_name.upper()})
                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = [dict(zip(columns, row, strict=True)) for row in rows]
        return {"sql_executed": sql_display, "columns": columns, "data": data, "row_count": len(data)}
    except Exception as e:
        return {"sql_executed": sql_display, "columns": [], "data": [], "row_count": 0, "error": str(e)}


async def query_table_data(pool, table_name: str = "DOC_CHUNKS", limit: int = 50) -> dict:
    """테이블 데이터를 조회한다. 임베딩은 축약 표시."""
    if table_name.upper() == "DOC_CHUNKS":
        sql = """SELECT chunk_id, doc_id,
       DBMS_LOB.SUBSTR(chunk_text, 80) AS chunk_text,
       source_file, page_num,
       CASE WHEN embedding IS NOT NULL THEN 'VECTOR' ELSE NULL END AS embedding
FROM doc_chunks
FETCH FIRST :lmt ROWS ONLY"""
        sql_display = sql.replace(":lmt", str(limit))
    elif table_name.upper() == "DOCUMENTS":
        sql = """SELECT doc_id, filename, upload_date, status, chunks_count
FROM documents
ORDER BY upload_date DESC
FETCH FIRST :lmt ROWS ONLY"""
        sql_display = sql.replace(":lmt", str(limit))
    else:
        return {"sql_executed": "", "columns": [], "data": [], "row_count": 0, "error": "Unknown table"}

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, {"lmt": limit})
                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = []
                for row in rows:
                    row_dict = {}
                    for i, val in enumerate(row):
                        if hasattr(val, 'read'):
                            val = await _lob_to_str(val)
                        if hasattr(val, 'isoformat'):
                            val = val.isoformat()
                        row_dict[columns[i]] = val
                    data.append(row_dict)
        return {"sql_executed": sql_display, "columns": columns, "data": data, "row_count": len(data)}
    except Exception as e:
        return {"sql_executed": sql_display, "columns": [], "data": [], "row_count": 0, "error": str(e)}


async def query_table_indexes(pool, table_name: str = "DOC_CHUNKS") -> dict:
    """테이블 인덱스 정보를 조회한다."""
    sql = """SELECT i.INDEX_NAME, i.INDEX_TYPE, i.UNIQUENESS, i.STATUS,
       c.COLUMN_POSITION, c.COLUMN_NAME
FROM USER_INDEXES i
LEFT JOIN USER_IND_COLUMNS c ON i.INDEX_NAME = c.INDEX_NAME
WHERE i.TABLE_NAME = :table_name
ORDER BY i.INDEX_NAME, c.COLUMN_POSITION"""
    sql_display = sql.replace(":table_name", f"'{table_name}'")

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql, {"table_name": table_name.upper()})
                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = [dict(zip(columns, row, strict=True)) for row in rows]
        return {"sql_executed": sql_display, "columns": columns, "data": data, "row_count": len(data)}
    except Exception as e:
        return {"sql_executed": sql_display, "columns": [], "data": [], "row_count": 0, "error": str(e)}


# === V$SQL & Explain Plan ===

async def query_recent_sql(pool) -> dict:
    """V$SQL에서 최근 실행된 벡터 관련 쿼리를 조회한다."""
    sql = """SELECT SQL_ID, PARSING_SCHEMA_NAME,
       SUBSTR(SQL_TEXT, 1, 200) AS SQL_TEXT,
       LAST_ACTIVE_TIME, EXECUTIONS, ELAPSED_TIME
FROM V$SQL
WHERE (LOWER(SQL_TEXT) LIKE '%doc_chunks%' OR LOWER(SQL_TEXT) LIKE '%vector_distance%')
  AND SQL_TEXT NOT LIKE '%V$SQL%'
ORDER BY LAST_ACTIVE_TIME DESC
FETCH FIRST 10 ROWS ONLY"""

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql)
                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = []
                for row in rows:
                    row_dict = {}
                    for i, val in enumerate(row):
                        if hasattr(val, 'read'):
                            val = await _lob_to_str(val)
                        if hasattr(val, 'isoformat'):
                            val = val.isoformat()
                        row_dict[columns[i]] = val
                    data.append(row_dict)
        return {"sql_executed": sql, "columns": columns, "data": data, "row_count": len(data)}
    except Exception as e:
        return {"sql_executed": sql, "columns": [], "data": [], "row_count": 0, "error": str(e)}


_PLAN_TEMPLATE = """SELECT chunk_text, source_file, page_num,
       VECTOR_DISTANCE(embedding,
           (SELECT VECTOR_EMBEDDING({model} USING '보험금 청구 절차' AS data) FROM dual),
           COSINE) AS distance
FROM doc_chunks{where}
ORDER BY distance
FETCH {approx}FIRST 5 ROWS ONLY"""


async def _explain(cursor, target_sql: str) -> dict:
    await cursor.execute("DELETE FROM plan_table")
    await cursor.execute(f"EXPLAIN PLAN FOR {target_sql}")
    await cursor.execute("SELECT * FROM TABLE(DBMS_XPLAN.DISPLAY(NULL, NULL, 'BASIC'))")
    lines = [str(r[0]) for r in await cursor.fetchall()]
    ops = [ln.split("|")[2].strip() for ln in lines if ln.count("|") >= 3 and "Operation" not in ln]
    uses_index = any("VECTOR INDEX" in o for o in ops)
    access = next((o for o in ops if "VECTOR INDEX" in o), None) or next((o for o in ops if "TABLE ACCESS FULL" in o), None) or next((o for o in ops if "TABLE ACCESS" in o), "")
    # 술어가 붙은 계획은 두 모양이 있다 — 전체 읽기(TABLE ACCESS FULL), 또는 전체를 읽어 거른 뒤 인덱스(HNSW SCAN PRE-FILTER)
    prefilter = any("PRE-FILTER" in o for o in ops)
    full_scan = any("TABLE ACCESS" in o and "FULL" in o for o in ops)
    return {"target_sql": target_sql, "plan_text": "\n".join(lines), "plan_lines": lines, "access": access, "uses_index": uses_index,
            "prefilter": prefilter, "full_scan": full_scan}


async def query_explain_plan(pool) -> dict:
    """같은 벡터 검색을 두 가지로 EXPLAIN 해 나란히 돌려준다 — 2026-09-08 까지 앱이 돌리던 SQL(before) 과 지금 SQL(after).

    실측(이 ADB 23.26, 180청크): `WHERE embedding IS NOT NULL` 이 붙으면 FETCH APPROX FIRST 여도 TABLE ACCESS FULL 이고,
    술어를 빼면 FETCH FIRST 든 APPROX 든 VECTOR INDEX HNSW SCAN 이다. 즉 이 앱에서 인덱스를 죽인 것은 정확/근사 선택이 아니라
    **술어 하나**였다. 그래서 카드는 "정확 vs 근사"가 아니라 "술어 있음 vs 없음"을 보여준다. 검색은 의도를 명시하려고 APPROX 를 쓴다.

    2026-12-09 다시 실측(HNSW 인덱스를 다시 만들고 조각이 620개가 된 뒤): 같은 술어의 계획이 `VECTOR INDEX HNSW SCAN PRE-FILTER`
    (표 전체를 읽어 거른 뒤 인덱스)로 바뀌었다 — 인덱스를 타긴 하지만 전체 읽기가 여전히 계획 안에 있다. `WHERE doc_id = :id` 는 TABLE ACCESS FULL.
    어느 모양이 될지는 옵티마이저가 그때의 통계로 정한다(바뀐 까닭은 확인하지 못했다). 응답의 `prefilter` · `full_scan` 이 그 둘을 가른다.
    """
    model_name = settings.EMBEDDING_MODEL
    before_sql = _PLAN_TEMPLATE.format(model=model_name, where="\nWHERE embedding IS NOT NULL", approx="")
    after_sql = _PLAN_TEMPLATE.format(model=model_name, where="", approx="APPROX ")
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                before = await _explain(cursor, before_sql)
                after = await _explain(cursor, after_sql)
        return {
            "before": before,
            "after": after,
            # 옛 필드 — 이식 전 화면과의 호환. 정본은 before/after.
            "target_sql": after_sql,
            "explain_sql": f"EXPLAIN PLAN FOR {after_sql}",
            "plan_text": after["plan_text"],
            "plan_lines": after["plan_lines"],
        }
    except Exception as e:
        logger.warning("[explain-plan] 실패: %s", e)
        return {"target_sql": after_sql, "explain_sql": f"EXPLAIN PLAN FOR {after_sql}", "plan_text": "", "plan_lines": [], "error": str(e)}


# === Vector 2D Visualization (Simple PCA) ===

def _query_centric_2d(vectors, query_idx):
    """쿼리 벡터를 중심으로 한 2D 투영.
    X축 = 쿼리와의 코사인 유사도 (가까울수록 오른쪽)
    Y축 = 잔차 벡터의 1차 주성분 (의미적 다양성)
    """
    import math

    n = len(vectors)
    if n == 0 or query_idx is None or query_idx >= n:
        return []

    dim = len(vectors[0])
    qvec = vectors[query_idx]
    q_norm = math.sqrt(sum(x * x for x in qvec)) or 1e-10

    # 1단계: 코사인 유사도(X축) + 잔차 벡터 계산
    cos_sims = []
    residuals = []
    for i in range(n):
        v = vectors[i]
        v_norm = math.sqrt(sum(x * x for x in v)) or 1e-10
        dot = sum(qvec[j] * v[j] for j in range(dim))
        cos_sim = dot / (q_norm * v_norm)
        cos_sims.append(cos_sim)

        # 쿼리 방향 성분 제거 → 잔차
        proj_scale = dot / (q_norm * q_norm)
        residual = [v[j] - proj_scale * qvec[j] for j in range(dim)]
        residuals.append(residual)

    # 2단계: 잔차 벡터들의 1차 주성분 (power iteration)
    import random
    random.seed(42)
    pc = [random.gauss(0, 1) for _ in range(dim)]
    norm = math.sqrt(sum(x * x for x in pc)) or 1e-10
    pc = [x / norm for x in pc]

    for _ in range(20):
        new_pc = [0.0] * dim
        for res in residuals:
            dot = sum(res[j] * pc[j] for j in range(dim))
            for j in range(dim):
                new_pc[j] += dot * res[j]
        norm = math.sqrt(sum(x * x for x in new_pc)) or 1e-10
        pc = [x / norm for x in new_pc]

    # 3단계: 잔차를 주성분에 투영 → Y값
    y_vals = []
    for res in residuals:
        y = sum(res[j] * pc[j] for j in range(dim))
        y_vals.append(y)

    # 4단계: 결과 조립
    result = []
    for i in range(n):
        result.append([round(cos_sims[i], 4), round(y_vals[i], 4)])

    return result


async def get_vector_visualization(pool, query: str, matched_chunk_ids: list = None, max_points: int = 200) -> dict:
    """청크 임베딩을 2D로 축소하여 시각화 데이터를 반환한다."""
    # 1. 모든 청크의 임베딩을 조회 (최대 max_points개)
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("""
                SELECT chunk_id, source_file, page_num, embedding
                FROM doc_chunks
                WHERE embedding IS NOT NULL
                FETCH FIRST :max_points ROWS ONLY
            """, {"max_points": max_points})
            rows = await cursor.fetchall()

    if not rows:
        return {"error": "임베딩된 청크가 없습니다.", "points": []}

    chunk_ids = []
    source_files = []
    page_nums = []
    vectors = []

    for row in rows:
        chunk_ids.append(row[0])
        source_files.append(row[1])
        page_nums.append(row[2])
        # oracledb VECTOR → list
        vec = row[3]
        if isinstance(vec, (list, tuple)):
            vectors.append(list(vec))
        elif hasattr(vec, '__iter__'):
            vectors.append([float(x) for x in vec])
        else:
            continue

    # 2. 쿼리 임베딩 생성
    query_vec = await get_embedding(pool, query)
    if query_vec is not None:
        if isinstance(query_vec, (list, tuple)):
            query_vec_list = list(query_vec)
        elif hasattr(query_vec, '__iter__'):
            query_vec_list = [float(x) for x in query_vec]
        else:
            query_vec_list = None
    else:
        query_vec_list = None

    # 3. 쿼리 벡터를 포함하여 PCA
    all_vectors = vectors[:]
    query_idx = None
    if query_vec_list and len(query_vec_list) == len(vectors[0]):
        query_idx = len(all_vectors)
        all_vectors.append(query_vec_list)

    if query_idx is None:
        return {"error": "쿼리 임베딩을 생성할 수 없습니다.", "points": []}

    coords_2d = _query_centric_2d(all_vectors, query_idx)

    # 4. 결과 조립
    points = []
    for i in range(len(vectors)):
        is_matched = bool(matched_chunk_ids) and chunk_ids[i] in matched_chunk_ids
        points.append({
            "chunk_id": chunk_ids[i],
            "source_file": source_files[i],
            "page_num": page_nums[i],
            "x": coords_2d[i][0],
            "y": coords_2d[i][1],
            "matched": is_matched,
        })

    query_point = {
        "x": coords_2d[query_idx][0],  # 코사인 유사도 1.0 (자기 자신)
        "y": coords_2d[query_idx][1],   # 잔차 0
        "label": query,
    }

    return {
        "points": points,
        "query_point": query_point,
        "total_chunks": len(points),
    }
