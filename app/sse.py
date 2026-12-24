"""SSE(text/event-stream) 응답 도우미 — 단계가 끝날 때마다 화면에 알리는 엔드포인트가 같이 쓴다 (2026-12-25).

이벤트 모양은 앱 전체가 같다: `event: <이름>\\ndata: <JSON>\\n\\n`. 이름은 step(단계 하나) · done(끝, 결과 전체) · error.
프론트는 `web/src/composables/useSse.ts` 의 `postSse` 로 읽는다.
"""
import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from fastapi.responses import StreamingResponse

from app.redact import redact

logger = logging.getLogger(__name__)

Emit = Callable[..., Awaitable[None]]

# 화면이 연결을 끊어도 끝까지 돌려야 하는 작업의 태스크 — 참조를 쥐고 있어야 도중에 수거되지 않는다
_detached: set[asyncio.Task] = set()


def event(name: str, data) -> str:
    """이벤트 하나를 글로."""
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def stream(run: Callable[[Emit], Awaitable[dict | None]], *, label: str = "", cancel_on_disconnect: bool = True) -> StreamingResponse:
    """`run(emit)` 을 돌리며 emit(data) 을 step 이벤트로, 돌려준 값을 done 으로, 예외를 error 로 내보낸다.

    emit(data, name="step") — 다른 이름의 이벤트(progress 등)도 보낼 수 있다.
    cancel_on_disconnect=False: 화면이 끊겨도 작업은 끝까지 돈다 — DB 에 임시 객체를 만들고 지우는 작업에 쓴다
    (도는 호출을 취소하면 python-oracledb 의 접속이 망가지고 정리 단계가 빠진다).
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(data, name: str = "step") -> None:
        await queue.put((name, data))

    async def work() -> None:
        try:
            result = await run(emit)
            await queue.put(("done", result if result is not None else {}))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            first = (redact(str(e)).splitlines() or ["?"])[0]
            logger.warning("SSE 작업 실패(%s): %s", label or "?", first)
            await queue.put(("error", {"message": str(e)}))
        finally:
            await queue.put(None)

    async def events():
        task = asyncio.create_task(work())
        if not cancel_on_disconnect:
            _detached.add(task)
            task.add_done_callback(_detached.discard)
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield event(item[0], item[1])
        finally:
            if cancel_on_disconnect and not task.done():
                task.cancel()

    return StreamingResponse(events(), media_type="text/event-stream")
