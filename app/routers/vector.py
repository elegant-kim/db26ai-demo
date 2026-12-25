"""AI Vector Search 라우터 — /api/vector/* (계획서 5-6 에서 routes.py 에서 분리, 2026-09-05).

경로·응답 불변. 검색·업로드·테이블·임베딩 설정·ONNX 관리 25개. 본체는 app/vector_search.py.
업로드(/upload)만 SSE(text/event-stream) — event: step | progress | done | error.
"""
import asyncio
import logging
import os
import re
import tempfile
import time

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import sse, vector_cards, vector_eval
from app.database import get_pool
from app.redact import redact
from app.sqlsafe import ident
from app.vector_search import (
    DeleteBlocked,
    cited_numbers,
    compare_search,
    create_hybrid_index,
    create_vector_tables_explicit,
    delete_unlinked_document,
    drop_onnx_model,
    drop_vector_tables,
    generate_rag_answer,
    get_embedding_info,
    get_hybrid_index_internals,
    get_hybrid_index_status,
    get_index_info,
    get_onnx_model_detail,
    get_onnx_models,
    get_vector_visualization,
    hybrid_index_search,
    hybrid_search,
    keyword_search,
    list_documents,
    load_onnx_model,
    load_onnx_model_cloud,
    merge_ranked,
    query_explain_plan,
    query_recent_sql,
    query_table_data,
    query_table_definition,
    query_table_indexes,
    rerank_candidates,
    rerank_chunks,
    rewrite_query,
    test_onnx_model,
    upload_document,
    vector_search,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/vector", tags=["vector"])

MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10MB
TABLE_DATA_MAX = 500

# 외부 임베딩 API 의 모델 이름 — 공백 · 따옴표 · 괄호가 없는 글만(이 값도 SQL 표시 · DDL 에 끼워진다)
_EXTERNAL_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}$")
DEFAULT_EXTERNAL_MODEL = "text-embedding-3-small"


def _model_name(name: object, source: str = "database") -> str:
    """요청에서 온 임베딩 모델 이름 검사. database = DB 안 ONNX 모델(SQL 식별자), external = 외부 API 모델. 틀리면 ValueError."""
    if source == "external":
        text = str(name or "").strip()
        if not _EXTERNAL_MODEL.match(text) or "--" in text:
            raise ValueError(f"모델 이름 형식이 올바르지 않습니다: {text[:60]!r}")
        return text
    return ident(name, "모델 이름")


def _fail(status: int, error: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": error, **extra})


def _server_error(label: str, e: Exception, **extra) -> JSONResponse:
    logger.warning("[%s] 실패: %s", label, (redact(str(e)).splitlines() or ["?"])[0][:200])
    return _fail(500, str(e), **extra)


def _reply(result: dict, status: int = 500):
    """본체가 {"error": …} 를 담아 돌려주면 실패 응답으로 — success:true 에 error 를 같이 싣지 않는다. SQL 등 나머지 값은 남긴다."""
    error = result.get("error")
    if not error and result.get("success", True):
        return {**result, "success": True}
    return JSONResponse(status_code=status, content={**result, "success": False, "error": error or "요청을 처리하지 못했습니다."})


class VectorSearchRequest(BaseModel):
    query: str
    mode: str = "vector"  # "vector", "keyword", "hybrid"(수동 가중합), "hvi"(Hybrid Vector Index), "compare"
    top_k: int = 5
    profile_name: str = ""
    provider: str = ""
    rewrite: bool = False          # 질의 재작성 — LLM 이 질문을 문서 말투로 바꾼 뒤 찾는다
    rerank: bool = False           # 재정렬 — 후보(10~20개)를 LLM 이 top_k 개로 다시 고른다. compare 에서는 쓰지 않는다
    doc_id: int | None = None      # 문서 고르기 — 그 문서의 조각만


class DemoCardRequest(BaseModel):
    title: str                      # 무엇을 보여 주나
    question: str
    note: str = ""                  # 볼 곳 한 줄
    mode: str = "vector"
    rewrite: bool = False
    rerank: bool = False
    doc_pattern: str = ""           # 문서 파일 이름 LIKE 패턴. 비우면 어느 문서든
    pin_doc: bool = False           # 켜면 패턴에 맞는 문서 하나로 좁혀 찾는다(문서 고르기)
    sort_order: int = 100


class EmbeddingInfoRequest(BaseModel):
    text: str



@router.post("/upload")
async def vector_upload(file: UploadFile = File(...), chunker: str = Form("python")):
    """PDF 파일 업로드 -> SSE 스트리밍으로 실시간 진행 상황 전달. chunker = python(기본, 앱이 자른다) · db(UTL_TO_CHUNKS) · clause(조항 단위 — 규정 문서)"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    content = await file.read()
    if len(content) > MAX_UPLOAD_SIZE:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "파일 크기가 10MB를 초과합니다."},
        )

    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "PDF 파일만 업로드 가능합니다."},
        )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            tmp_path = tmp.name
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})

    fname = file.filename
    tmp = tmp_path

    async def run(emit):
        async def on_progress(event_type, data):
            # done 과 error 는 sse.stream 이 낸다(반환값 · 예외)
            if event_type in ("step", "progress"):
                await emit(data, event_type)

        try:
            return await upload_document(pool, tmp, fname, progress_callback=on_progress, chunker=chunker)
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)

    # 화면이 끊기면 작업을 취소한다(지금까지의 동작) — 문서는 upload_document 가 error 상태로 남긴다
    return sse.stream(run, label="upload", cancel_on_disconnect=True)


@router.post("/search")
async def vector_search_endpoint(req: VectorSearchRequest):
    """의미 · 키워드 · 수동 하이브리드 · 하이브리드 인덱스 · 비교 검색 + RAG 답변(답이 적은 근거 번호 cited). 선택: 질의 재작성(rewrite) · 재정렬(rerank) · 문서 고르기(doc_id)"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    start = time.time()
    top_k = max(1, min(20, req.top_k))
    provider = req.provider or None
    timing = {}
    try:
        # 1) 질의 재작성 — 실패하면 원래 질문으로 찾는다(사유는 응답에)
        query_used = req.query
        rewrite_info = None
        if req.rewrite:
            rewrite_info = await rewrite_query(req.query, provider=provider)
            timing["rewrite_ms"] = rewrite_info["elapsed_ms"]
            if rewrite_info.get("rewritten"):
                query_used = rewrite_info["rewritten"]

        t_search = time.time()
        merge = query_used != req.query      # 다듬은 질문이 있으면 원래 질문으로도 찾아 순위를 합친다
        if req.mode == "compare":
            if merge:
                orig, result = await asyncio.gather(compare_search(pool, req.query, top_k, req.doc_id),
                                                    compare_search(pool, query_used, top_k, req.doc_id))
                for side in ("keyword_results", "vector_results"):
                    result[side]["chunks"] = merge_ranked(orig[side]["chunks"], result[side]["chunks"], top_k)
                    result[side]["match_count"] = len(result[side]["chunks"])
                rewrite_info["merged"] = True
            else:
                result = await compare_search(pool, query_used, top_k, req.doc_id)
            elapsed_ms = int((time.time() - start) * 1000)
            out = {
                "success": True,
                "mode": "compare",
                "keyword_results": result["keyword_results"],
                "vector_results": result["vector_results"],
                "elapsed_ms": elapsed_ms,
                "query_used": query_used,
                "doc_id": req.doc_id,
            }
            if rewrite_info:
                out["rewrite"] = rewrite_info
            return out

        # 2) 검색 — 재정렬을 켜면 후보를 넉넉히 가져온다
        use_rerank = req.rerank
        n_fetch = rerank_candidates(top_k) if use_rerank else top_k

        async def run_search(q: str) -> dict:
            if req.mode == "hybrid":
                return await hybrid_search(pool, q, n_fetch, doc_id=req.doc_id)
            if req.mode == "hvi":
                return await hybrid_index_search(pool, q, n_fetch, doc_id=req.doc_id)
            if req.mode == "keyword":
                return await keyword_search(pool, q, n_fetch, req.doc_id)
            return await vector_search(pool, q, n_fetch, req.doc_id)

        if merge:
            # 다듬은 질문만 쓰면 원래 질문이 찾던 것을 잃는 일이 있다 — 둘로 찾아 순위를 합친다(RRF)
            orig_result, search_result = await asyncio.gather(run_search(req.query), run_search(query_used))
            search_result["chunks"] = merge_ranked(orig_result["chunks"], search_result["chunks"], n_fetch)
            search_result["sql_executed"] = (
                "-- 질의 재작성: 원래 질문과 재작성한 질문으로 한 번씩 검색해 순위 융합(앱 · RRF). 아래는 재작성한 질문의 SQL\n"
                + (search_result.get("sql_executed") or ""))
            rewrite_info["merged"] = True
        else:
            search_result = await run_search(query_used)
        timing["search_ms"] = int((time.time() - t_search) * 1000)
        chunks = search_result["chunks"]

        # 3) 재정렬 — 사용자가 물은 말(원래 질문)로 고른다. 실패하면 검색 순서 그대로
        rerank_info = None
        if use_rerank and chunks:
            rerank_info = await rerank_chunks(req.query, chunks, keep=top_k, provider=provider)
            chunks = rerank_info.pop("chunks")
            timing["rerank_ms"] = rerank_info["elapsed_ms"]

        # 4) RAG 답변 생성 — 원래 질문에 답한다
        answer = ""
        if chunks:
            t_answer = time.time()
            answer = await generate_rag_answer(req.query, chunks, provider=provider)
            timing["answer_ms"] = int((time.time() - t_answer) * 1000)

        elapsed_ms = int((time.time() - start) * 1000)

        result_data = {
            "success": True,
            "mode": req.mode,
            "answer": answer,
            "chunks": chunks,
            "match_count": len(chunks),
            "sql_executed": search_result["sql_executed"],
            "elapsed_ms": elapsed_ms,
            "query_used": query_used,
            "doc_id": req.doc_id,
            "timing": timing,
            "cited": cited_numbers(answer, len(chunks)),   # 답이 근거로 적은 조각 번호(1부터, chunks 순서)
        }
        if rewrite_info:
            result_data["rewrite"] = rewrite_info
        if rerank_info:
            result_data["rerank"] = rerank_info
        if req.mode == "hvi":
            result_data["fusion"] = search_result.get("fusion")
            result_data["scorer"] = search_result.get("scorer")
            result_data["contains_query"] = search_result.get("contains_query")
        # 하이브리드 검색 추가 정보
        if req.mode == "hybrid":
            result_data["vector_weight"] = search_result.get("vector_weight", 0.7)
            result_data["keyword_weight"] = search_result.get("keyword_weight", 0.3)
            if search_result.get("hybrid_fallback"):
                result_data["hybrid_fallback"] = True
                result_data["hybrid_note"] = search_result.get("hybrid_note", "")
        return result_data

    except Exception as e:
        elapsed_ms = int((time.time() - start) * 1000)
        logger.warning("[search] 실패(mode=%s): %s", req.mode, (redact(str(e)).splitlines() or ["?"])[0][:200])
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e), "elapsed_ms": elapsed_ms},
        )


@router.get("/hybrid-index")
async def hybrid_index_status():
    """Hybrid Vector Index(26ai) 상태 — 있는가, 내부에 몇 청크가 임베딩돼 있는가, 옛 CONTEXT 인덱스가 남았는가."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        return {"success": True, **(await get_hybrid_index_status(pool))}
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


class HybridIndexRequest(BaseModel):
    force: bool = False


@router.get("/hybrid-index/internals")
async def hybrid_index_internals():
    """Hybrid Vector Index 안 들여다보기 — 내부 테이블 목록·행 수, 상위 토큰 15($I), 조각 표본 5($VR). 없으면 exists=false."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        return {"success": True, **(await get_hybrid_index_internals(pool))}
    except Exception as e:
        logger.warning("[hvi-internals] 실패: %s", e)
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@router.post("/hybrid-index/create")
async def hybrid_index_create(req: HybridIndexRequest):
    """Hybrid Vector Index 생성(옛 Oracle Text 인덱스 대체). 청크 수 × ~200ms — 180청크 약 50초."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        return await create_hybrid_index(pool, force=req.force)
    except Exception as e:
        logger.warning("[hvi] 생성 실패: %s", e)
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@router.get("/documents")
async def vector_documents():
    """업로드된 문서 목록 조회 — 문서마다 linked{rules[], card_ids[]} (라이브 데모가 연결한 내규 · 파일 이름 패턴이 맞는 시연 카드)"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        docs = await list_documents(pool)
        links = await vector_cards.document_links(pool)
        return {"success": True, "documents": vector_cards.attach_links(docs, links)}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.delete("/documents/{doc_id}")
async def vector_delete_document(doc_id: int):
    """특정 문서 및 관련 청크 삭제 — 라이브 데모 내규와 연결된 문서(또는 연결 확인 실패)는 409 {success:false, error, linked}"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        await delete_unlinked_document(pool, doc_id)
        return {"success": True, "message": "문서가 삭제되었습니다."}
    except DeleteBlocked as e:
        return _fail(409, str(e), linked=e.linked)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.get("/index-info")
async def vector_index_info():
    """벡터 인덱스 메타데이터 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        info = await get_index_info(pool)
        return {"success": True, **info}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/embedding-info")
async def vector_embedding_info(req: EmbeddingInfoRequest):
    """질문 텍스트의 임베딩 과정 정보 반환"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        info = await get_embedding_info(pool, req.text)
        return _reply(info)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# === Vector Store Table Management Endpoints ===

def _table_error(result: dict) -> dict:
    """테이블 · 인덱스 하나라도 status=error 면 응답 전체의 error 로 올린다."""
    failed = [f"{t['table']}: {t.get('message', '')}" for t in result.get("tables", []) if t.get("status") == "error"]
    return {**result, "error": " / ".join(failed)} if failed else result


@router.post("/drop-tables")
async def vector_drop_tables():
    """Vector Store 테이블 삭제 — 라이브 데모 내규와 연결된 문서가 있으면(또는 확인 실패) 409 {success:false, error, linked}"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        result = await drop_vector_tables(pool)
        return _reply(_table_error(result))
    except DeleteBlocked as e:
        return _fail(409, str(e), linked=e.linked)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/create-tables")
async def vector_create_tables():
    """Vector Store 테이블 생성/연결"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        result = await create_vector_tables_explicit(pool)
        return _reply(_table_error(result))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


class TableQueryRequest(BaseModel):
    table_name: str = "DOC_CHUNKS"
    limit: int = 50


@router.post("/table-definition")
async def vector_table_definition(req: TableQueryRequest):
    """테이블 컬럼 정의 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        return _reply(await query_table_definition(pool, req.table_name))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/table-data")
async def vector_table_data(req: TableQueryRequest):
    """테이블 데이터 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        if req.table_name.upper() not in ("DOC_CHUNKS", "DOCUMENTS"):
            return _fail(400, "조회 대상은 DOC_CHUNKS · DOCUMENTS 입니다.")
        return _reply(await query_table_data(pool, req.table_name, max(1, min(TABLE_DATA_MAX, req.limit))))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/table-indexes")
async def vector_table_indexes(req: TableQueryRequest):
    """테이블 인덱스 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        return _reply(await query_table_indexes(pool, req.table_name))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.get("/recent-queries")
async def vector_recent_queries():
    """V$SQL에서 최근 벡터 관련 쿼리 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        return _reply(await query_recent_sql(pool))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/explain-plan")
async def vector_explain_plan():
    """벡터 검색 SQL의 실행 계획 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        return _reply(await query_explain_plan(pool))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


class VectorVisRequest(BaseModel):
    query: str
    matched_chunk_ids: list = []


@router.post("/visualize")
async def vector_visualize(req: VectorVisRequest):
    """청크 임베딩을 2D PCA로 축소하여 시각화 데이터 반환"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        result = await get_vector_visualization(pool, req.query, req.matched_chunk_ids)
        # "임베딩된 청크가 없다" 는 서버 오류가 아니라 지금 상태와의 충돌
        return _reply(result, status=409)
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# === 임베딩 설정 · ONNX 모델 ===

class EmbeddingConfigRequest(BaseModel):
    source: str = ""  # "database" or "external"
    model: str = ""
    reset_model: bool = False  # True이면 소스에 맞는 기본 모델로 자동 설정


@router.get("/embedding-config")
async def get_embedding_config():
    """현재 임베딩 설정 반환"""
    from app.config import settings
    return {
        "success": True,
        "source": settings.EMBEDDING_SOURCE,
        "model": settings.EMBEDDING_MODEL,
        "external_api_url": settings.EMBEDDING_API_URL or "(미설정)",
        "external_api_key_set": bool(settings.EMBEDDING_API_KEY),
    }


@router.post("/embedding-config")
async def update_embedding_config(req: EmbeddingConfigRequest):
    """임베딩 설정 런타임 변경 (서버 재시작 시 .env 값으로 복원)"""
    from app.config import settings
    if req.source and req.source not in ("database", "external"):
        return _fail(400, "source 는 database 또는 external 입니다.")
    source = req.source or settings.EMBEDDING_SOURCE
    # 검사를 먼저 끝낸 뒤에 설정을 바꾼다 — 틀린 이름이 반쯤 적용되지 않게
    try:
        model = _model_name(req.model, source) if req.model else ""
    except ValueError as e:
        return _fail(400, str(e))

    changed = []
    if req.source:
        settings.EMBEDDING_SOURCE = req.source
        changed.append(f"source → {req.source}")

        # 외부 API 로 바꾸면서 모델을 안 주면 .env 의 모델, 없으면 OpenAI 호환 기본값.
        # database 는 ONNX 모델 목록에서 고른다(모델을 그대로 둔다)
        if req.reset_model and not model and req.source == "external":
            default_model = os.getenv("EMBEDDING_MODEL") or DEFAULT_EXTERNAL_MODEL
            settings.EMBEDDING_MODEL = default_model
            changed.append(f"model → {default_model}")

    if model:
        settings.EMBEDDING_MODEL = model
        changed.append(f"model → {model}")

    if not changed:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "변경할 설정이 없습니다."},
        )

    return {
        "success": True,
        "message": f"임베딩 설정 변경: {', '.join(changed)}",
        "source": settings.EMBEDDING_SOURCE,
        "model": settings.EMBEDDING_MODEL,
    }


@router.get("/onnx-models")
async def vector_onnx_models():
    """DB에 로드된 ONNX 임베딩 모델 목록 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        models = await get_onnx_models(pool)
        return {"success": True, "models": models}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


MAX_ONNX_SIZE = 3 * 1024 * 1024 * 1024  # 3GB


@router.post("/onnx-models/upload")
async def vector_onnx_upload(
    file: UploadFile = File(...),
    model_name: str = Form(...),
):
    """ONNX 파일 업로드 → DB 모델 적재"""
    if not file.filename.lower().endswith(".onnx"):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": ".onnx 파일만 업로드 가능합니다."},
        )

    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    # 모델명 정규화 (대문자, 특수문자 제거)
    clean_name = model_name.strip().upper().replace("-", "_").replace(" ", "_")
    if not clean_name:
        return _fail(400, "모델명을 입력해 주세요.")
    try:
        clean_name = _model_name(clean_name)
    except ValueError as e:
        return _fail(400, str(e))

    start = time.time()
    try:
        onnx_data = await file.read()
        if len(onnx_data) > MAX_ONNX_SIZE:
            return JSONResponse(
                status_code=400,
                content={"success": False, "error": "파일 크기가 3GB를 초과합니다."},
            )

        result = await load_onnx_model(pool, clean_name, onnx_data)
        elapsed_ms = int((time.time() - start) * 1000)
        return {
            "success": True,
            "model_name": result["model_name"],
            "size_mb": round(result["size_bytes"] / (1024 * 1024), 1),
            "elapsed_ms": elapsed_ms,
            "message": f"모델 적재 — {clean_name}",
        }
    except Exception as e:
        elapsed_ms = int((time.time() - start) * 1000)
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e), "elapsed_ms": elapsed_ms},
        )


@router.post("/onnx-models/load-cloud")
async def vector_onnx_load_cloud(req: Request):
    """OCI Object Storage에서 ONNX 모델을 가져와 DB에 적재"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    body = await req.json()
    location_uri = body.get("location_uri", "").strip()
    onnx_file_name = body.get("onnx_file_name", "").strip()
    model_name = body.get("model_name", "").strip()

    if not location_uri or not onnx_file_name:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Location URI와 ONNX 파일명을 입력해 주세요."},
        )

    # 모델명이 없으면 파일명에서 추출
    if not model_name:
        model_name = onnx_file_name.replace(".onnx", "").replace(".", "_").upper()
    try:
        model_name = _model_name(model_name.replace("-", "_").replace(" ", "_"))
    except ValueError as e:
        return _fail(400, str(e))

    try:
        result = await load_onnx_model_cloud(pool, model_name, location_uri, onnx_file_name)
        return {
            "success": True,
            **result,
            "message": f"Object Storage 모델 적재 — {result['model_name']}",
        }
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.delete("/onnx-models/{model_name}")
async def vector_onnx_delete(model_name: str):
    """DB에서 ONNX 모델 삭제"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        model_name = _model_name(model_name)
    except ValueError as e:
        return _fail(400, str(e))

    try:
        result = await drop_onnx_model(pool, model_name)
        return {"success": True, **result, "message": f"모델 삭제 — {model_name}"}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.post("/onnx-models/test")
async def vector_onnx_test(req: Request):
    """ONNX 모델 테스트 (샘플 임베딩 생성)"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    body = await req.json()
    model_name = body.get("model_name", "")
    sample_text = body.get("sample_text", "한국어 임베딩 테스트 문장입니다.")

    if not model_name:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "모델명을 지정해 주세요."},
        )

    try:
        model_name = _model_name(model_name)
    except ValueError as e:
        return _fail(400, str(e))

    try:
        return _reply(await test_onnx_model(pool, model_name, str(sample_text)))
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


@router.get("/onnx-models/{model_name}/detail")
async def vector_onnx_detail(model_name: str):
    """ONNX 모델 상세 정보 조회"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."},
        )

    try:
        model_name = _model_name(model_name)
    except ValueError as e:
        return _fail(400, str(e))

    try:
        detail = await get_onnx_model_detail(pool, model_name)
        return {"success": True, **detail}
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )


# === 정확도 측정 — 정본 app/vector_eval.py ===

class VectorEvalRequest(BaseModel):
    items: list[dict]               # {question, doc, page?, expect?}
    modes: list[str]                # vector · keyword · hybrid · hvi
    rewrite: bool = False
    rerank: bool = False
    repeats: int = 1                # 질의 재작성 · 재정렬을 켰을 때만 2 이상


@router.get("/eval/meta")
async def vector_eval_meta():
    """정확도 측정의 한도 · 표본 세트(지금 쓸 수 있는 시연 카드의 질문과 문서 이름)"""
    pool = await get_pool()
    if pool is None:
        return _fail(503, "데이터베이스에 연결되지 않았습니다.")
    return {"success": True, "limits": vector_eval.limits(), "sample": await vector_eval.sample_set(pool)}


@router.post("/eval/parse")
async def vector_eval_parse(file: UploadFile = File(...)):
    """정확도 측정의 세트 파일(CSV · JSON · XLSX) → 행마다 question · doc · page · expect · error"""
    content = await file.read()
    if len(content) > vector_eval.MAX_FILE_BYTES:
        return _fail(400, "파일 크기가 1MB를 초과합니다.")
    try:
        rows = await asyncio.to_thread(vector_eval.parse_file, file.filename, content)
    except Exception as e:
        logger.warning("[vector eval] 파일 읽기 실패: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
        return _fail(400, f"파일을 읽지 못했습니다: {e}")
    return {"success": True, "filename": file.filename, "rows": rows}


@router.post("/eval/run")
async def vector_eval_run(req: VectorEvalRequest):
    """정확도 측정 — SSE(event: start · step · done · error). 검색만(답변 없음), 한 번에 하나(실행 중 409), 화면이 끊기면 새 호출을 하지 않는다"""
    modes = list(dict.fromkeys(req.modes))
    why = vector_eval.check_request(req.items, modes, req.rewrite, req.rerank, req.repeats)
    if why:
        return _fail(400, why)
    pool = await get_pool()
    if pool is None:
        return _fail(503, "데이터베이스에 연결되지 않았습니다.")
    if vector_eval.EVAL_LOCK.locked():
        return _fail(409, vector_eval.BUSY_MESSAGE)

    async def run(emit):
        return await vector_eval.run_eval(pool, req.items, modes, req.rewrite, req.rerank, req.repeats, emit)

    return sse.stream(run, label="vector-eval")


# === 시연 카드 (2026-12-10) — 검색 · RAG 의 예시 질문을 문서에 딸린 카드로 ===

def _cards_error(e: Exception, write: bool = False):
    """테이블이 없는 DB(막 만든 환경): 조회는 빈 목록(화면은 카드 없이도 돈다), 저장 · 삭제는 409. 그 밖의 오류는 그대로 알린다."""
    if vector_cards.is_missing_table(e):
        reason = "시연 카드 테이블(VEC_DEMO_CARD) 없음 — sql/setup/61_vector_demo_cards.sql"
        if write:
            return _fail(409, reason)
        return {"success": True, "cards": [], "ready": False, "reason": reason}
    logger.warning("[vector cards] %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
    return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


@router.get("/cards")
async def vector_cards_list():
    """시연 카드 목록 — 카드마다 질문 · 보여 줄 것 · 설정(방식 · 질의 재작성 · 재정렬 · 문서 고정) · 맞는 문서(doc_id · doc_name) · available"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        return {"success": True, "cards": await vector_cards.list_cards(pool), "ready": True}
    except Exception as e:
        return _cards_error(e)


@router.post("/cards")
async def vector_cards_create(req: DemoCardRequest):
    """시연 카드 더하기 — 틀린 것은 400 {errors[]} 로 한 번에"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    card = req.model_dump()
    errors = vector_cards.validate(card)
    if errors:
        return JSONResponse(status_code=400, content={"success": False, "error": errors[0], "errors": errors})
    try:
        return {"success": True, "id": await vector_cards.create_card(pool, card)}
    except Exception as e:
        return _cards_error(e, write=True)


@router.put("/cards/{card_id}")
async def vector_cards_update(card_id: int, req: DemoCardRequest):
    """시연 카드 고치기 — 없는 카드는 404"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    card = req.model_dump()
    errors = vector_cards.validate(card)
    if errors:
        return JSONResponse(status_code=400, content={"success": False, "error": errors[0], "errors": errors})
    try:
        if not await vector_cards.update_card(pool, card_id, card):
            return JSONResponse(status_code=404, content={"success": False, "error": "그 카드가 없습니다."})
        return {"success": True, "id": card_id}
    except Exception as e:
        return _cards_error(e, write=True)


@router.delete("/cards/{card_id}")
async def vector_cards_delete(card_id: int):
    """시연 카드 삭제 — 없는 카드는 404"""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        if not await vector_cards.delete_card(pool, card_id):
            return JSONResponse(status_code=404, content={"success": False, "error": "그 카드가 없습니다."})
        return {"success": True, "id": card_id}
    except Exception as e:
        return _cards_error(e, write=True)
