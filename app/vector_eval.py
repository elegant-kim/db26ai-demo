"""AI Vector Search 정확도 측정 — 질문마다 정답 조각이 검색 방식별로 몇 위에 나오는지 센다. RAG 답변은 만들지 않는다.

세트의 행 = {question, doc(문서 파일 이름의 일부), page(선택, `12` 또는 `12-14`), expect(선택, 조각에 있어야 하는 표현 — `|` 는 그중 하나)}.
검색은 화면의 `/api/vector/search` 가 쓰는 함수를 같은 차례로 부른다(화면의 top_k 10 과 같은 결과). 검색은 한 번에 하나씩 —
임베딩 모델이 접속마다 PGA 에 올라간다. 서버는 결과를 남기지 않는다.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import re
import time
import unicodedata

from app import vector_cards
from app.redact import redact
from app.vector_search import (
    hybrid_index_search,
    hybrid_search,
    keyword_search,
    list_documents,
    merge_ranked,
    rerank_candidates,
    rerank_chunks,
    rewrite_query,
    vector_search,
)

logger = logging.getLogger(__name__)

MODES = ("vector", "keyword", "hybrid", "hvi")
TOP_K = 10
MAX_QUESTIONS = 50
MAX_REPEATS = 3
MAX_SEARCHES = 400
MAX_FILE_BYTES = 1024 * 1024
SNIPPET = 120

EVAL_LOCK = asyncio.Lock()
BUSY_MESSAGE = "정확도 측정이 이미 실행 중입니다."

_Q_KEYS = ("question", "질문")
_D_KEYS = ("doc", "document", "문서", "file", "filename", "파일")
_P_KEYS = ("page", "쪽", "페이지")
_E_KEYS = ("expect", "expected", "표현", "정답 표현", "정답표현")
_PAGE = re.compile(r"^\s*(\d+)\s*(?:[-~]\s*(\d+)\s*)?$")


def limits() -> dict:
    return {"questions": MAX_QUESTIONS, "repeats": MAX_REPEATS, "searches": MAX_SEARCHES, "modes": len(MODES), "top_k": TOP_K}


def _first(e) -> str:
    lines = [x.strip() for x in redact(str(e)).splitlines() if x.strip()] or [type(e).__name__]
    # `ORA-20000: Oracle Text error:` 처럼 사유가 다음 줄에 오는 오류는 두 줄
    return " ".join(lines[:2] if lines[0].endswith(":") else lines[:1])[:300]


# ── 판정(순수 함수) ──

def _fold(text) -> str:
    """비교용 글 — NFC(macOS 파일 이름은 NFD), 소문자, 공백 · 줄바꿈은 한 칸."""
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def page_range(page) -> tuple[int, int] | None:
    """쪽 조건 → (처음, 끝). 비었으면 None, 형식이 틀리면 ValueError."""
    text = "" if page is None else str(page).strip()
    if not text:
        return None
    m = _PAGE.match(text)
    if not m:
        raise ValueError(f"page 형식이 올바르지 않습니다: {text[:20]}")
    lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
    if hi < lo:
        raise ValueError(f"page 범위가 거꾸로입니다: {text[:20]}")
    return lo, hi


def expect_terms(expect) -> list[str]:
    return [t for t in (_fold(x) for x in str(expect or "").split("|")) if t]


def is_hit(item: dict, chunk: dict) -> bool:
    """조각이 doc 에 맞고, page 가 있으면 쪽이 맞고, expect 가 있으면 그 표현이 들어 있다."""
    if _fold(item.get("doc")) not in _fold(chunk.get("source_file")):
        return False
    pages = page_range(item.get("page"))
    if pages:
        num = chunk.get("page_num")
        if num is None or not pages[0] <= int(num) <= pages[1]:
            return False
    terms = expect_terms(item.get("expect"))
    if terms:
        text = _fold(chunk.get("chunk_text"))
        return any(t in text for t in terms)
    return True


def first_rank(item: dict, chunks: list) -> int | None:
    """첫 정답 조각의 순위(1부터). 상위 TOP_K 안에 없으면 None."""
    return next((i for i, c in enumerate(chunks[:TOP_K], 1) if is_hit(item, c)), None)


def metrics(ranks: list) -> dict:
    """순위 목록(None = 없음) → 1 · 3 · 10위 안 건수와 MRR."""
    n = len(ranks)
    return {"total": n, **{f"hit{k}": sum(r is not None and r <= k for r in ranks) for k in (1, 3, 10)},
            "mrr": round(sum(1 / r for r in ranks if r) / n, 3) if n else None}


# ── 세트 ──

def _pick(row: dict, keys: tuple) -> str:
    low = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
    for k in keys:
        v = low.get(k)
        if v is not None and str(v).strip():
            if isinstance(v, float) and v.is_integer():
                v = int(v)          # 엑셀의 숫자 칸
            return str(v).strip()
    return ""


def item_error(item: dict) -> str:
    """행 하나의 잘못 — 없으면 빈 글."""
    q, d = str(item.get("question") or "").strip(), str(item.get("doc") or "").strip()
    if not q or not d:
        return "question 또는 doc 값이 비었습니다"
    if len(q) > 1000 or len(d) > 500 or len(str(item.get("expect") or "")) > 500:
        return "값이 너무 깁니다"
    try:
        page_range(item.get("page"))
    except ValueError as e:
        return str(e)
    return ""


def parse_file(filename: str, content: bytes) -> list[dict]:
    """CSV(BOM 허용) · JSON(배열 또는 {rows}) · XLSX(첫 시트, 첫 행 = 머리줄) → 행마다 {row, question, doc, page, expect, error}."""
    name = (filename or "").lower()
    if name.endswith(".json"):
        data = json.loads(content.decode("utf-8-sig"))
        records = data.get("rows") if isinstance(data, dict) else data
        if not isinstance(records, list):
            raise ValueError('JSON 은 객체 배열이거나 {"rows": [...]} 여야 합니다')
        records = [r for r in records if isinstance(r, dict)]
    elif name.endswith(".xlsx"):
        import openpyxl  # noqa: PLC0415 — 선택 의존성, 이 경로에서만
        ws = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True).worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        headers = [str(h).strip() if h is not None else f"col{i}" for i, h in enumerate(rows[0], start=1)] if rows else []
        records = [dict(zip(headers, r, strict=False)) for r in rows[1:] if any(v not in (None, "") for v in r)]
    elif name.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig", errors="replace")))
        records = [r for r in reader if any((v or "").strip() for v in r.values() if isinstance(v, str))]
    else:
        raise ValueError("CSV · JSON · XLSX 파일만 읽습니다")
    out = []
    for i, r in enumerate(records, start=1):
        item = {"row": i, "question": _pick(r, _Q_KEYS), "doc": _pick(r, _D_KEYS), "page": _pick(r, _P_KEYS), "expect": _pick(r, _E_KEYS)}
        out.append({**item, "error": item_error(item) or None})
    return out


def sample_from_cards(cards: list[dict]) -> list[dict]:
    """지금 쓸 수 있고 문서가 정해진 시연 카드 → {question, doc}. 같은 짝은 한 번."""
    seen: dict = {}
    for c in cards:
        if c.get("available") and c.get("doc_name") and c.get("question"):
            seen.setdefault((c["question"], c["doc_name"]), {"question": c["question"], "doc": c["doc_name"], "page": "", "expect": ""})
    return list(seen.values())[:MAX_QUESTIONS]


async def sample_set(pool) -> list[dict]:
    try:
        return sample_from_cards(await vector_cards.list_cards(pool))
    except Exception as e:
        if not vector_cards.is_missing_table(e):
            logger.warning("[vector eval] 시연 카드 조회 실패: %s", _first(e))
        return []


def check_request(items: list[dict], modes: list[str], rewrite: bool, rerank: bool, repeats: int) -> str:
    """한도 검사 — 걸리면 사유, 아니면 빈 글."""
    if not items:
        return "질문 세트가 비었습니다."
    if len(items) > MAX_QUESTIONS:
        return f"질문은 {MAX_QUESTIONS}개까지입니다: {len(items)}"
    for i, it in enumerate(items, start=1):
        why = item_error(it)
        if why:
            return f"{i}번: {why}"
    if not modes:
        return "검색 방식을 고르세요."
    unknown = [m for m in modes if m not in MODES]
    if unknown:
        return f"모르는 검색 방식입니다: {unknown[0]}"
    if not 1 <= repeats <= MAX_REPEATS:
        return f"반복 횟수는 1~{MAX_REPEATS}입니다."
    if repeats > 1 and not (rewrite or rerank):
        return "질의 재작성 · 재정렬을 끄면 반복 횟수는 1입니다."
    searches = len(items) * len(modes) * repeats
    if searches > MAX_SEARCHES:
        return f"검색 수가 한도를 넘습니다: {searches} / {MAX_SEARCHES}"
    return ""


# ── 실행 ──

async def _run_search(pool, mode: str, query: str, n: int) -> list:
    if mode == "hybrid":
        result = await hybrid_search(pool, query, n)
    elif mode == "hvi":
        result = await hybrid_index_search(pool, query, n)
    elif mode == "keyword":
        result = await keyword_search(pool, query, n)
    else:
        result = await vector_search(pool, query, n)
    return result["chunks"]


async def retrieve(pool, question: str, query_used: str, mode: str, rerank: bool, stopped=lambda: False) -> tuple[list, str | None]:
    """답변 없는 검색 — `/api/vector/search` 와 같은 차례(검색 → 재작성이 있으면 순위 융합 → 재정렬). (조각, 재정렬 실패 사유)."""
    n = rerank_candidates(TOP_K) if rerank else TOP_K
    if query_used != question:
        original = await _run_search(pool, mode, question, n)
        chunks = merge_ranked(original, await _run_search(pool, mode, query_used, n), n)
    else:
        chunks = await _run_search(pool, mode, query_used, n)
    error = None
    if rerank and chunks and not stopped():
        info = await rerank_chunks(question, chunks, keep=TOP_K)
        chunks, error = info["chunks"], info.get("error")
    return chunks[:TOP_K], error


def _rows(item: dict, chunks: list) -> list[dict]:
    return [{"rank": i, "file": c.get("source_file"), "page": c.get("page_num"),
             "text": " ".join(str(c.get("chunk_text") or "").split())[:SNIPPET], "hit": is_hit(item, c)}
            for i, c in enumerate(chunks, 1)]


async def run_eval(pool, items: list[dict], modes: list[str], rewrite: bool, rerank: bool, repeats: int, emit) -> dict:
    """측정 한 번. emit(data, name) 으로 start · step 을 알리고 요약을 돌려준다.

    취소되면(화면이 끊김) 새 호출을 하지 않는다. 도는 검색은 취소하지 않고(python-oracledb 접속이 망가진다)
    끝난 뒤에 잠금을 푼다.
    """
    if EVAL_LOCK.locked():
        raise RuntimeError(BUSY_MESSAGE)
    await EVAL_LOCK.acquire()
    stopped = False
    current: asyncio.Task | None = None

    async def shielded(coro):
        nonlocal current
        current = asyncio.ensure_future(coro)
        return await asyncio.shield(current)

    try:
        t0 = time.time()
        files = [_fold(d.get("filename")) for d in await shielded(list_documents(pool))]
        questions = [{"index": i, "docs": sum(_fold(it["doc"]) in f for f in files)} for i, it in enumerate(items)]
        for q in questions:
            if not q["docs"]:
                q["error"] = "doc 값에 맞는 문서 없음"
        active = [i for i, q in enumerate(questions) if q["docs"]]
        await emit({"total": len(active) * len(modes) * repeats, "modes": modes, "repeats": repeats, "questions": questions}, "start")

        done: list[dict] = []
        for n in range(1, repeats + 1):
            for i in active:
                item = items[i]
                question = str(item["question"]).strip()
                query_used, rewrite_error = question, None
                if rewrite:          # 회차 · 질문마다 한 번 — 검색 방식끼리 같은 문장으로 비교한다
                    info = await shielded(rewrite_query(question))
                    query_used, rewrite_error = info.get("rewritten") or question, info.get("error")
                for mode in modes:
                    step: dict = {"index": i, "mode": mode, "run": n, "rank": None, "chunks": []}
                    if query_used != question:
                        step["rewritten"] = query_used
                    if rewrite_error:
                        step["rewrite_error"] = rewrite_error
                    t1 = time.time()
                    try:
                        chunks, rerank_error = await shielded(retrieve(pool, question, query_used, mode, rerank, lambda: stopped))
                        step.update(rank=first_rank(item, chunks), chunks=_rows(item, chunks))
                        if rerank_error:
                            step["rerank_error"] = rerank_error
                    except Exception as e:
                        logger.warning("[vector eval] 검색 실패(mode=%s): %s", mode, _first(e))
                        step["error"] = _first(e)
                    step["ms"] = int((time.time() - t1) * 1000)
                    await emit(step, "step")
                    done.append(step)
        summary = [{"mode": m, **metrics([s["rank"] for s in done if s["mode"] == m and "error" not in s]),
                    "errors": sum(s["mode"] == m and "error" in s for s in done)} for m in modes]
        return {"summary": summary, "searches": len(done), "elapsed_ms": int((time.time() - t0) * 1000)}
    finally:
        stopped = True
        if current is not None and not current.done():
            def release(task: asyncio.Task) -> None:
                if not task.cancelled() and task.exception() is not None:
                    logger.warning("[vector eval] 중지 뒤 검색 실패: %s", _first(task.exception()))
                EVAL_LOCK.release()

            current.add_done_callback(release)
        else:
            EVAL_LOCK.release()
