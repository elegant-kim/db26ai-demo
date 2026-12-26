"""① NL2SQL › Trusted Answer Search — /api/nl2sql/tas/*. 정본은 app/tas.py(검색 공간의 정의 · 검색 · 실행).

같은 질문을 TAS(등록된 SQL 을 찾는다)와 Select AI(SQL 을 만든다)로 동시에 풀어 SSE 로 하나씩 알린다.
"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import tas
from app.database import get_pool
from app.nl2sql_eval import GEN_TIMEOUT_MS, DbWorker, classify_sql, compare_rows
from app.redact import redact
from app.select_ai import list_profiles, run_select_ai
from app.sse import stream

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/nl2sql/tas", tags=["nl2sql-tas"])

LOG_SOURCE = "TAS"          # APP_AI_LOG.source — 이 열에는 값 제약이 없다(16자)


class NlTasAskRequest(BaseModel):
    question: str
    profile_name: str = ""


class _Worker(DbWorker):
    """Select AI 쪽 — 풀 밖 접속 하나로 문장을 만들고 실행한다(run_select_ai 에는 풀 대신 이 객체를 넘긴다)."""

    @asynccontextmanager
    async def acquire(self):
        yield await self.connection(GEN_TIMEOUT_MS)


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": message})


@router.get("/meta")
async def tas_meta():
    """검색 공간의 상태와 등록된 대상 · 값 집합 · 예시 질문(정의는 DB 없이도 보인다)."""
    pool = await get_pool()
    state = await tas.status(pool) if pool is not None else {"ready": False, "reason": "DB에 연결되어 있지 않습니다"}
    return {"success": True, **state, **tas.definitions()}


async def select_ai_side(question: str, profile: str, worker=None) -> dict:
    """showsql → 문장 거름 → 읽기 전용 실행. 실패는 error 에 담는다. 반환의 `all_rows` 는 비교용(응답에서 뺀다)."""
    res = {"sql": None, "columns": [], "rows": [], "truncated": False, "profile": profile, "model": None,
           "elapsed_ms": {"generate": None, "run": None}, "all_rows": None}
    worker = worker or _Worker()
    try:
        made = await run_select_ai(worker, question, "showsql", profile, source=LOG_SOURCE)
        res["model"] = made.get("model")
        res["elapsed_ms"]["generate"] = made.get("elapsed_ms")
        if made.get("error"):
            res["error"] = redact(made["error"])
            return res
        sql = (made.get("result") or "").strip().rstrip(";").strip()
        res["sql"] = sql
        kind, why = classify_sql(sql)
        if kind != "ok":
            res["error"] = why
            return res
        t0 = time.perf_counter()
        columns, rows, more = await worker.execute(sql)
        res["elapsed_ms"]["run"] = int((time.perf_counter() - t0) * 1000)
        res["columns"] = columns
        res["rows"] = [list(r) for r in rows[:tas.MAX_ROWS]]
        res["truncated"] = more or len(rows) > tas.MAX_ROWS
        res["all_rows"] = None if more else rows
    except Exception as e:
        logger.warning("[tas] Select AI 쪽 실패: %s", (redact(str(e)).splitlines() or ["?"])[0])
        res["error"] = redact(str(e))
    finally:
        await worker.close()
    return res


def verdict(left: dict, right: dict) -> dict | None:
    """두 쪽에 행이 있을 때만 비교한다(열을 짝지어 — app/nl2sql_eval.compare_rows)."""
    rows = right.get("all_rows")
    if left.get("error") or right.get("error") or left.get("truncated") or not left.get("rows") or not rows:
        return None
    return {"verdict": compare_rows((left["columns"], left["rows"]), (right["columns"], rows))}


@router.post("/ask")
async def tas_ask(req: NlTasAskRequest):
    """같은 질문을 TAS 와 Select AI 로 — SSE(event: step(part=tas · selectai) · done · error)."""
    question = req.question.strip()
    if not question:
        return _error(400, "질문을 입력하세요.")
    if len(question) > tas.MAX_QUESTION:
        return _error(400, f"질문은 {tas.MAX_QUESTION:,}자까지입니다.")
    pool = await get_pool()
    if pool is None:
        return _error(503, "DB 연결이 없습니다.")
    try:
        known = {p["profile_name"] for p in await list_profiles(pool)}
    except Exception as e:
        return _error(500, redact(str(e)))
    if req.profile_name not in known:
        return _error(400, f"없는 프로필입니다: {req.profile_name or '(없음)'}")
    state = await tas.status(pool)
    if not state["ready"]:
        return _error(400, state["reason"])

    async def run(emit):
        t0 = time.perf_counter()
        first = asyncio.create_task(tas.answer(question))
        second = asyncio.create_task(select_ai_side(question, req.profile_name))
        left = await first
        await emit({"part": "tas", **left})
        right = await second
        shown = {k: v for k, v in right.items() if k != "all_rows"}
        await emit({"part": "selectai", **shown})
        return {"question": question, "tas": left, "selectai": shown, "compare": verdict(left, right),
                "elapsed_ms": int((time.perf_counter() - t0) * 1000)}

    # 화면이 끊겨도 끝까지 — 도는 DB 호출을 취소하면 접속이 망가진다
    return stream(run, label="nl2sql-tas", cancel_on_disconnect=False)
