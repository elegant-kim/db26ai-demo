"""시연 전 점검 `/api/selfcheck` (2026-12-25) — 점검 항목과 판정은 `app/selfcheck.py`."""
from fastapi import APIRouter

from app import selfcheck

router = APIRouter(prefix="/api/selfcheck", tags=["selfcheck"])


@router.get("")
async def run_selfcheck(deep: bool = False):
    """시연 전 점검(읽기 전용) — checked_at · elapsed_ms · summary(ok · warn · fail · skip) · groups[items] · deep=1 이면 LLM · 임베딩 호출 포함."""
    return await selfcheck.run(deep)
