"""⑦ 라이브 데모 — `/api/live/*` (2026-12-17). 지금은 데모 목록 하나. 정본 `app/live.py`."""
from __future__ import annotations

import logging

from fastapi import APIRouter

from app import live
from app.database import get_pool
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/live", tags=["live"])


@router.get("/demos")
async def live_demos():
    """라이브 데모 목록 — {demos[{key, label, kind: docimpact 또는 agent, space, note, sort_order}], ready, reason?}. 표가 없거나 DB 에 닿지 않으면 기본 목록(ready: false)"""
    try:
        pool = await get_pool()
    except Exception as e:                                  # DB 에 닿지 않는 곳에서도 메뉴는 돈다
        logger.warning("[live] 풀을 얻지 못했다: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
        pool = None
    if pool is None:
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "데이터베이스에 연결되지 않아 기본 목록을 보입니다."}
    try:
        demos = await live.list_demos(pool)
    except Exception as e:
        if live.is_missing_table(e):
            return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False,
                    "reason": "데모 목록 표(LIVE_DEMO)가 없어 기본 목록을 보입니다 — sql/setup/62_live_demo.sql 을 실행하세요."}
        logger.warning("[live] 목록을 읽지 못했다: %s", (redact(str(e)).splitlines() or ["?"])[0][:200])
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "데모 목록을 읽지 못해 기본 목록을 보입니다."}
    if not demos:
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "데모 목록 표(LIVE_DEMO)가 비어 기본 목록을 보입니다."}
    return {"success": True, "demos": demos, "ready": True}
