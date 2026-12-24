"""JSON Relational Duality 라우터 — /api/duality/* (계획서 5-3 에서 routes.py 에서 분리, 2026-09-05).

본체와 뷰 정의 정본은 app/duality.py. view_name 은 모두 DUALITY_VIEW_DDLS 의 목록으로 거른다(SQL 에 끼우기 때문).
ETag 시뮬레이션은 SSE 다(2026-12-25).
"""
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import duality, sse
from app.database import get_pool
from app.redact import redact
from app.sqlsafe import one_of

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/duality", tags=["duality"])


class DualityCompareRequest(BaseModel):
    view_name: str = duality.ORDER_VIEW
    limit: int = Field(5, ge=1, le=50)


class DualityCrudRequest(BaseModel):
    view_name: str
    doc_id: str = ""
    doc_json: dict = {}


class DualityEtagRequest(BaseModel):
    view_name: str = duality.ORDER_VIEW


def _view(name: str) -> str:
    return one_of(name, duality.DUALITY_VIEW_DDLS, "view_name")


def _error(status: int, message: str, **extra) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": message, **extra})


def _fail(e: Exception) -> JSONResponse:
    message = str(e)
    extra = {}
    if isinstance(e, duality.DualityDbError):
        extra["sql_executed"] = e.sql
        status = 409 if ("ORA-42699" in message or "ORA-00001" in message) else 400 if "ORA-" in message else 500
    elif isinstance(e, ValueError):
        status = 400
    elif isinstance(e, duality.DualityNotFound):
        status = 404
    elif isinstance(e, duality.DualityConflict):
        status = 409
    else:
        status = 500
    if status == 500:
        logger.warning("Duality 요청 실패: %s", redact((message.splitlines() or ["?"])[0]))
    return _error(status, message, **extra)


async def _run(job):
    """DB 연결을 확인하고 job(pool) 을 돌려 {success, …} 로."""
    pool = await get_pool()
    if pool is None:
        return _error(503, "DB 연결 없음")
    try:
        return {"success": True, **await job(pool)}
    except Exception as e:
        return _fail(e)


@router.post("/create-views")
async def duality_create():
    """데모 테이블 DEMO_DV_ORDERS · DEMO_DV_ORDER_ITEMS(없으면 생성 · 시드)와 Duality View 셋을 만든다. 여러 번 불러도 같다."""
    return await _run(duality.create_duality_views)


@router.post("/drop-views")
async def duality_drop():
    """Duality View 셋과 데모 테이블 둘을 지운다. CUSTOMERS · PRODUCTS 는 그대로."""
    return await _run(duality.drop_duality_views)


@router.post("/reseed")
async def duality_reseed():
    """주문 데이터 초기화 — 데모 테이블 둘만 비우고 SALES 에서 다시 시드한다. 테이블이 없으면 409."""
    return await _run(duality.reseed_demo_data)


@router.get("/views")
async def duality_list():
    """현재 존재하는 Duality View 목록을 조회한다."""
    return await _run(duality.list_duality_views)


@router.get("/structure")
async def duality_structure(view_name: str = duality.ORDER_VIEW):
    """뷰 구조 — tables · links · columns(JSON 키와 컬럼) · json_schema · ddl · sql_executed. 없는 이름 400, 뷰 없음 404."""
    return await _run(lambda pool: duality.view_structure(pool, _view(view_name)))


@router.post("/compare")
async def duality_compare(req: DualityCompareRequest):
    """관계형 SQL(JOIN)과 Duality View 문서를 각각 조회 — relational_tables · relational_rows · document_count, 한쪽 실패는 relational_error 또는 json_error."""
    return await _run(lambda pool: duality.compare_relational_vs_json(pool, _view(req.view_name), req.limit))


@router.post("/docs")
async def duality_list_docs(req: DualityCrudRequest):
    """Duality View 문서 목록 (ID + 요약) 조회"""
    return await _run(lambda pool: duality.list_duality_docs(pool, _view(req.view_name)))


@router.post("/doc")
async def duality_fetch_doc(req: DualityCrudRequest):
    """Duality View 의 단일 JSON 문서를 조회한다 (ETag 포함). 없으면 404."""
    return await _run(lambda pool: duality.fetch_duality_doc(pool, _view(req.view_name), req.doc_id))


@router.post("/doc/update")
async def duality_update_doc(req: DualityCrudRequest):
    """문서 UPDATE — 응답 changes(테이블에 반영된 차이) · new_etag · document. 옛 ETag 409(ORA-42699), 읽기 전용 수정 400(ORA-40940)."""
    return await _run(lambda pool: duality.update_duality_doc(pool, _view(req.view_name), req.doc_json))


@router.post("/doc/insert")
async def duality_insert_doc(req: DualityCrudRequest):
    """문서 INSERT(ORDERS_DV 만) — 주문과 명세가 함께 생긴다. 응답 changes."""
    return await _run(lambda pool: duality.insert_duality_doc(pool, _view(req.view_name), req.doc_json))


@router.post("/doc/delete")
async def duality_delete_doc(req: DualityCrudRequest):
    """문서 DELETE(ORDERS_DV 만) — 주문과 명세가 함께 지워진다. 응답 changes."""
    return await _run(lambda pool: duality.delete_duality_doc(pool, _view(req.view_name), req.doc_id))


@router.post("/etag-simulation")
async def duality_etag(req: DualityEtagRequest | None = None):
    """ETag 시뮬레이션 — SSE(step · done · error). 세션 A · B 가 같은 문서를 읽고 B 의 옛 ETag UPDATE 가 ORA-42699 로 거부된 뒤 원복. 실행 중이면 409."""
    pool = await get_pool()
    if pool is None:
        return _error(503, "DB 연결 없음")
    try:
        view = _view((req or DualityEtagRequest()).view_name)
    except ValueError as e:
        return _fail(e)
    if duality.etag_busy():
        return _error(409, "다른 ETag 시뮬레이션이 실행 중입니다. 끝난 뒤 다시 실행하세요.")
    return sse.stream(lambda emit: duality.simulate_etag_conflict(emit, view), label="duality-etag", cancel_on_disconnect=False)


@router.get("/recent-queries")
async def duality_recent_sql():
    """V$SQL 에서 Duality View 관련 최근 실행 쿼리를 조회한다."""
    return await _run(duality.query_duality_recent_sql)
