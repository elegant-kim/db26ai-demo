"""시크릿 가리기 — Oracle·LLM 오류문에 실린 API 키를 화면·DB·로그로 내보내기 전에 가린다 (2026-11-28).

provider=google(네이티브) 프로필은 DBMS_CLOUD_AI 가 `…/models/<모델>:generateContent?key=<API 키>` 를 부르고,
실패하면 그 URL 을 오류문에 그대로 싣는다. 2026-11-28 실측: Gemini 선불 크레딧 소진(HTTP 402)으로 RUN_TEAM 이 실패하자
키가 AI_QUERY_LOG.error_msg · Agent 태스크 히스토리 · /api/agent/run 응답에 평문으로 나왔다.
`str(e)` 를 응답에 싣는 자리가 수십 곳이라 응답 단(미들웨어)에서 한 번에 막고, DB 이력은 `_insert_query_log` 에서 가린다.
Oracle 이 직접 쓰는 Agent 히스토리는 앱이 못 고친다 — 화면에는 미들웨어가 가려 보내고, 지우려면 DROP_TEAM(force).
"""
import re

_PATTERNS = (
    (re.compile(r"([?&](?:key|api_key|apikey|access_token)=)[^&\s\"'<>\\]+", re.IGNORECASE), r"\1***"),  # URL 쿼리의 키
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "***"),                                                     # Google API 키 모양
)
# 오류문이 실리는 응답만 — 정적 파일(HTML·JS·CSS·이미지·PDF)은 손대지 않는다
_TEXT_TYPES = (b"application/json", b"text/event-stream", b"text/plain")


def redact(text):
    """문자열 안의 API 키를 *** 로. 문자열이 아니면 그대로 돌려준다."""
    if not isinstance(text, str) or not text:
        return text
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text


class RedactSecretsMiddleware:
    """JSON·SSE·텍스트 응답 본문의 API 키를 가린다(순수 ASGI — SSE 스트림도 조각마다 통과한다)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = {"start": None, "text": False}

        async def _send(message):
            if message["type"] == "http.response.start":
                ctype = next((v for k, v in message.get("headers", []) if k.lower() == b"content-type"), b"")
                state["text"] = ctype.split(b";")[0].strip() in _TEXT_TYPES
                if state["text"]:
                    state["start"] = message   # 가리면 길이가 바뀐다 — 첫 본문을 본 뒤 content-length 를 고쳐 보낸다
                    return
            elif message["type"] == "http.response.body" and state["text"]:
                body = message.get("body", b"")
                masked = redact(body.decode("utf-8", "surrogateescape")).encode("utf-8", "surrogateescape") if body else body
                if masked != body:
                    message = {**message, "body": masked}
                start, state["start"] = state["start"], None
                if start is not None:
                    if masked != body:
                        headers = [(k, v) for k, v in start.get("headers", []) if k.lower() != b"content-length"]
                        if not message.get("more_body"):
                            headers.append((b"content-length", str(len(masked)).encode()))
                        start = {**start, "headers": headers}
                    await send(start)
            await send(message)

        await self.app(scope, receive, _send)
