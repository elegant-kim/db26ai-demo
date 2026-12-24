"""개발생산성 향상 라우터 — /api/productivity/* (계획서 5-2 에서 routes.py 에서 분리, 2026-09-05).

시뮬레이션 둘은 SSE 다(2026-12-25) — 세션 여러 개를 실제로 돌리며 단계가 끝날 때마다 알린다. 본체는 app/productivity.py.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import productivity, sse
from app.database import get_pool

router = APIRouter(prefix="/api/productivity", tags=["productivity"])


class LockFreeRequest(BaseModel):
    balance: int = Field(500, ge=1, le=1_000_000_000)
    a: int = Field(200, ge=1, le=1_000_000_000)
    b: int = Field(100, ge=1, le=1_000_000_000)
    c: int = Field(300, ge=1, le=1_000_000_000)


class PriorityTxRequest(BaseModel):
    hold_s: int = Field(3, ge=2, le=10)


async def _not_ready() -> JSONResponse | None:
    """시뮬레이션을 시작할 수 없는 까닭 — DB 연결 없음(503) · 다른 시뮬레이션 실행 중(409)."""
    if await get_pool() is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "DB 연결 없음"})
    if productivity.busy():
        return JSONResponse(status_code=409, content={"success": False, "error": "다른 시뮬레이션이 실행 중입니다. 끝난 뒤 다시 실행하세요."})
    return None


@router.post("/lockfree")
async def prod_lockfree(req: LockFreeRequest | None = None):
    """Lock-Free Reservations 시뮬레이션 — SSE(step · done · error). 세 세션이 RESERVABLE 컬럼을 차감하고(예약 저널 · CHECK 거부), 같은 일을 일반 컬럼으로 되풀이해 대기 시간을 비교한다. 실행 중이면 409"""
    blocked = await _not_ready()
    if blocked:
        return blocked
    args = (req or LockFreeRequest()).model_dump()
    return sse.stream(lambda emit: productivity.run_lock_free(emit, **args), label="lockfree", cancel_on_disconnect=False)


@router.post("/priority-tx")
async def prod_priority(req: PriorityTxRequest | None = None):
    """Priority Transactions 시뮬레이션 — SSE(step · done · error). LOW 트랜잭션이 잠근 행을 HIGH 트랜잭션이 요청한다. 자동 롤백은 DB 의 PRIORITY_TXNS_HIGH_WAIT_TARGET 이 설정돼 있을 때만 일어나고, 아니면 대기를 그대로 보인다. 실행 중이면 409"""
    blocked = await _not_ready()
    if blocked:
        return blocked
    args = (req or PriorityTxRequest()).model_dump()
    return sse.stream(lambda emit: productivity.run_priority_tx(emit, **args), label="priority-tx", cancel_on_disconnect=False)


@router.get("/recent-queries")
async def prod_recent():
    """V$SQL 에서 개발생산성 시뮬레이션 관련 최근 실행 쿼리를 조회한다."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "DB 연결 없음"})
    try:
        result = await productivity.query_prod_recent_sql(pool)
        return {"success": True, **result}
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})
