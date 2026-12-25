"""③ Graph › Property Graph 의 예제 세트 라우터 — /api/pgx/* (2026-12-25).

세트(`social` SNS · `bank` 계좌 이체 · `course` 대학 수강)의 정의 · 시드 · 대표 질의는 전부 app/pgx.py 의 레지스트리에 있다.
OCI 환경 그래프(/api/env/*)와는 따로다. `test: true` 는 통합 테스트 전용 한 벌(`PYTEST_GX_*`) — 테스트는 그것만 만들고 지운다.
"""
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import pgx, sse
from app.database import get_pool
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/pgx", tags=["pgx"])


class PgxSetRequest(BaseModel):
    set: str = "social"
    test: bool = False


class PgxNodeRequest(BaseModel):
    set: str = "social"
    id: str
    test: bool = False


class PgxRunRequest(BaseModel):
    set: str = "social"
    index: int = 0
    test: bool = False


class PgxCompareRequest(BaseModel):
    set: str = "social"
    query_index: int = 0
    test: bool = False


def _fail(status: int, error: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": error})


async def _run(fn, *args, **kwargs):
    """공통 처리 — DB 없음 503, 화면에 보여 줄 오류(모르는 세트 · 없는 예제 · 잘못된 id) 400, 그 밖은 500(로그는 가려서)."""
    pool = await get_pool()
    if pool is None:
        return _fail(503, "DB 연결 없음")
    try:
        return {"success": True, **await fn(pool, *args, **kwargs)}
    except (pgx.PgxError, ValueError) as e:
        return _fail(400, str(e))
    except Exception as e:
        logger.warning("pgx API 실패(%s): %s", getattr(fn, "__name__", "?"), (redact(str(e)).splitlines() or ["?"])[0])
        return _fail(500, str(e))


async def _not_ready(set_id: str) -> JSONResponse | None:
    """만들기 · 삭제를 시작할 수 없는 까닭 — DB 연결 없음(503) · 모르는 세트(400) · 다른 만들기 실행 중(409)."""
    if await get_pool() is None:
        return _fail(503, "DB 연결 없음")
    try:
        pgx.get_set(set_id)
    except pgx.PgxError as e:
        return _fail(400, str(e))
    if pgx.busy():
        return _fail(409, "다른 예제를 생성 · 삭제하는 중입니다. 끝난 뒤 다시 실행하세요.")
    return None


@router.get("/meta")
async def pgx_meta(test: bool = False):
    """예제 세트 전부의 상태 — sets[{id, label, desc, hidden, graph_name, exists, reason, counts{nodes, edges, by_label}, seed, tables[], kinds{nodes[], edges[]}, queries(수), ddl, statements[{key, label, note, sql}]}] · busy"""
    return await _run(pgx.meta, test)


@router.post("/setup")
async def pgx_setup(req: PgxSetRequest):
    """예제 세트 생성 — SSE(step · done · error). 있으면 삭제하고 테이블 → 데이터 → 그래프 정의. 화면이 끊겨도 끝까지 돈다. 실행 중이면 409, 모르는 세트는 400"""
    blocked = await _not_ready(req.set)
    if blocked:
        return blocked
    return sse.stream(lambda emit: pgx.setup(emit, req.set, req.test), label=f"pgx-setup:{req.set}", cancel_on_disconnect=False)


@router.post("/drop")
async def pgx_drop(req: PgxSetRequest):
    """예제 세트 삭제 — 그 세트의 그래프와 테이블만(GX_ 또는 PYTEST_GX_ 로 시작하는 것). 응답 {set, dropped[], message}"""
    blocked = await _not_ready(req.set)
    if blocked:
        return blocked
    return await _run(pgx.drop, req.set, req.test)


@router.get("/graph")
async def pgx_graph(set: str = "social", test: bool = False):
    """세트 전체 — nodes[{id, label, kind, props}] · edges[{id, s, t, kind, props}] · kinds · sql(읽는 데 쓴 SQL/PGQ) · elapsed_ms · truncated. 예제가 없으면 400"""
    return await _run(pgx.graph, set, test)


@router.post("/expand")
async def pgx_expand(req: PgxNodeRequest):
    """노드 하나의 이웃 한 단계 — node · nodes[] · edges[] · neighbors[{direction, edge, edge_kind, edge_label, id, label, kind}] · sql_executed · binds · elapsed_ms"""
    return await _run(pgx.expand, req.set, req.id, req.test)


@router.get("/queries")
async def pgx_queries(set: str = "social", test: bool = False):
    """대표 질의 목록 — queries[{index, key, title, question, what, expect, hops, pgq, sql}]. 예제가 없어도 문장은 준다"""
    try:
        return {"success": True, **pgx.queries(set, test)}
    except (pgx.PgxError, ValueError) as e:
        return _fail(400, str(e))


@router.get("/recent-queries")
async def pgx_recent(set: str = "social", test: bool = False):
    """V$SQL 최근 10건 — 그 세트의 그래프를 읽은 문장. {columns, data, row_count, sql_executed}"""
    return await _run(pgx.recent, set, test)


@router.post("/run")
async def pgx_run(req: PgxRunRequest):
    """대표 질의 하나를 SQL/PGQ 로 실행 — columns · rows[{열: 값}] · row_count · expect · elapsed_ms · sql_executed · highlight{nodes[id], edges[id]}. 예제가 없으면 400"""
    return await _run(pgx.run, req.set, req.index, req.test)


@router.post("/compare")
async def pgx_compare(req: PgxCompareRequest):
    """같은 질문을 JOIN 과 SQL/PGQ 로 — 응답은 /api/env/pgq/compare 와 같은 평면 모양(sql_* · pgq_* + 양쪽 실행계획). 예제가 없으면 400"""
    return await _run(pgx.compare, req.set, req.query_index, req.test)
