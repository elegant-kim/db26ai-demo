"""③ Property Graph 라우터 — /api/env/* (2026-11-28, 옛 /api/graph/* 를 대체).

OCI 환경(표 6개 + 그래프 ENV_GRAPH)을 읽는다. 출처는 `source=sample|real`, 가림은 `mask`. 정본은 app/envgraph.py,
자연어 질문(/ask*)은 app/envask.py.
"""
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import envask as ea
from app import envgraph as eg
from app.database import get_pool
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/env", tags=["env"])


class NodeRequest(BaseModel):
    source: str = "sample"
    id: str
    mask: bool | None = None
    include_system: bool = False
    include_compartment: bool = False


class ImpactRequest(BaseModel):
    source: str = "sample"
    id: str
    mask: bool | None = None
    hops: int = 2
    direction: str = "in"
    include_system: bool = False


class EnvCustomSql(BaseModel):
    sql: str = ""              # 관계형 SQL
    pgq: str = ""              # SQL/PGQ


class EnvCompareRequest(BaseModel):
    source: str = "sample"
    query_index: int = 0
    custom: EnvCustomSql | None = None      # 있으면 query_index 대신 직접 쓴 문장을 실행
    mask: bool | None = None


class AskSetupRequest(BaseModel):
    source: str = "sample"
    recreate: bool = False


class AskRequest(BaseModel):
    source: str = "sample"
    mode: str = "pgq"          # pgq = 그래프(SQL/PGQ) · sql = 표(SQL)
    question: str = ""
    mask: bool | None = None
    use_hint: bool = True


async def _run(fn, *args, **kwargs):
    """공통 처리 — DB 없음 503, 화면에 보여 줄 오류 400, 그 밖은 500(로그에는 가려서 남긴다)."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "DB 연결 없음"})
    try:
        return {"success": True, **await fn(pool, *args, **kwargs)}
    except eg.EnvError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:
        logger.warning("env API 실패(%s): %s", getattr(fn, "__name__", "?"), redact(str(e)).splitlines()[0])
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})


async def _run_checked(fn, *args):
    """결과에 error 가 실려 오는 함수(그래프 생성·삭제, 최근 쿼리) — 실패는 success:false · 500. 실행한 SQL 은 그대로 싣는다."""
    out = await _run(fn, *args)
    if isinstance(out, dict) and out.get("error"):
        return JSONResponse(status_code=500, content={**out, "success": False})
    return out


@router.get("/meta")
async def env_meta():
    """출처(샘플/실제) 사용 가능 여부와 가림 설정."""
    return await _run(eg.meta)


@router.get("/overview")
async def env_overview(source: str = "sample", mask: bool | None = None):
    """현황 — 마지막 수집, 프로젝트별 리소스 수, 켜져 있는 것, 코드 밖 리소스, 점검 결과, 지난 수집 대비 변경."""
    return await _run(eg.overview, source, eg.effective_mask(source, mask))


@router.get("/resources")
async def env_resources(source: str = "sample", mask: bool | None = None):
    """리소스 전체 목록 — 태그 4종·누락·점검 규칙 포함. 필터는 화면에서."""
    return await _run(eg.resources, source, eg.effective_mask(source, mask))


@router.get("/changes")
async def env_changes(source: str = "sample", mask: bool | None = None):
    """변경 이력 — 수집 회차별 생김·바뀜·지워짐과 바뀐 항목의 전·후."""
    return await _run(eg.changes, source, eg.effective_mask(source, mask))


@router.get("/ask/meta")
async def env_ask_meta(source: str = "sample"):
    """질문 — 질문용 프로필(그래프·표) 유무, 모델, 덧붙이는 안내문, 예시 질문(이름은 데이터에서 고른다)."""
    return await _run(ea.meta, source)


@router.post("/ask/setup")
async def env_ask_setup(req: AskSetupRequest):
    """질문용 Select AI 프로필 ENV_<출처>_PGQ · ENV_<출처>_SQL 을 만든다(recreate 면 지우고 다시)."""
    return await _run(ea.setup, req.source, req.recreate)


@router.post("/ask")
async def env_ask(req: AskRequest):
    """자연어 질문 → Select AI showsql(그래프면 SQL/PGQ) → 앱이 실행(200행까지)·가림. 이력은 AI_QUERY_LOG(source=ENV)."""
    return await _run(ea.ask, req.source, req.mode, req.question, eg.effective_mask(req.source, req.mask), req.use_hint)


@router.get("/graph/seed")
async def env_graph_seed(source: str = "sample"):
    """그래프 시작 화면 — 프로젝트 노드."""
    return await _run(eg.graph_seed, source)


@router.post("/graph/expand")
async def env_graph_expand(req: NodeRequest):
    """노드 하나를 펼친다(이웃 + 실행한 SQL/PGQ)."""
    return await _run(eg.graph_expand, req.source, req.id, eg.effective_mask(req.source, req.mask), req.include_system, req.include_compartment)


@router.post("/graph/impact")
async def env_graph_impact(req: ImpactRequest):
    """영향 범위 — 고른 노드에 기대는(in)/고른 노드가 기대는(out) 리소스를 hops 단계까지."""
    return await _run(eg.graph_impact, req.source, req.id, eg.effective_mask(req.source, req.mask), req.hops, req.direction, req.include_system)


@router.get("/graph/full")
async def env_graph_full(source: str = "sample", mask: bool | None = None, include_system: bool = False, include_compartment: bool = False):
    """전체 펼치기."""
    return await _run(eg.graph_full, source, eg.effective_mask(source, mask), include_system, include_compartment)


@router.get("/pgq/queries")
async def env_pgq_queries():
    """JOIN vs SQL/PGQ 비교 질문 목록 (정본은 envgraph.COMPARE_QUERIES)."""
    return {"success": True, "compare": eg.compare_queries()}


@router.post("/pgq/compare")
async def env_pgq_compare(req: EnvCompareRequest):
    """JOIN 과 SQL/PGQ 를 각각 실행해 결과·소요 시간·실행계획을 비교한다 — 예시 번호(query_index) 또는 직접 쓴 문장(custom, 검사 통과분만). 거부·없는 번호는 400."""
    mask = eg.effective_mask(req.source, req.mask)
    if req.custom is not None:
        return await _run(ea.compare_custom, req.source, req.custom.sql, req.custom.pgq, mask)
    return await _run(eg.compare, req.source, req.query_index, mask)


@router.get("/pgq/graph")
async def env_pgq_graph(source: str = "sample"):
    """그래프 정의(DDL)와 존재 여부."""
    return await _run(eg.graph_definition, source)


@router.post("/pgq/graph/create")
async def env_pgq_graph_create():
    """샘플 그래프 생성 — 앱 스키마의 것만."""
    return await _run_checked(eg.sample_graph, "create")


@router.post("/pgq/graph/drop")
async def env_pgq_graph_drop():
    """샘플 그래프 삭제 — 정의만 지운다(표·데이터는 그대로)."""
    return await _run_checked(eg.sample_graph, "drop")


@router.get("/recent-queries")
async def env_recent(scope: str = "graph"):
    """V$SQL 최근 실행 쿼리 — scope=graph(ENV_GRAPH, 기본) · all(ENV_ 표·그래프 전부, 생산성 › OCI 환경 모니터링)."""
    return await _run_checked(eg.recent_sql, "all" if scope == "all" else "graph")
