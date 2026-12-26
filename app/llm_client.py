"""
공통 LLM 클라이언트 (AWR 분석, RAG 답변 생성 등)
- 기본 oci: OCI Generative AI — DB 의 Select AI chat 프로필(settings.OCI_CHAT_PROFILE, provider=oci · 리소스 주체 ·
  ap-osaka-1)을 `DBMS_CLOUD_AI.GENERATE(action => 'chat')` 로 부른다. 앱에 LLM API 키가 없다(Mac·VM 같은 길).
  2026-11-28 Gemini 를 대체 — 선불 크레딧 소진(HTTP 402) + 오류문 키 누출. 실측: gpt-oss-120b, 34k자 프롬프트 → JSON 3.2초.
- 선택: OpenAI · Anthropic · xAI (키가 .env 에 있을 때만). Groq 는 2026-10-11 제거
"""

import asyncio
import json
import logging
import re

import httpx
import oracledb

from app.config import settings
from app.database import connect_standalone
from app.redact import redact

logger = logging.getLogger(__name__)

# 제공자별 설정 — oci 는 DB 경유, 나머지는 OpenAI 호환 chat/completions(Anthropic 만 자체 포맷)
LLM_CONFIGS = {
    "oci": {
        "display_name": "OCI Generative AI",
        "via_db": True,              # HTTP 가 아니라 DB 의 Select AI chat 프로필 — max_tokens·temperature 는 프로필 속성
        "max_input_chars": 80000,    # gpt-oss-120b 컨텍스트 128k 토큰
    },
    "openai": {
        "url": "https://api.openai.com/v1/chat/completions",
        "api_key_attr": "OPENAI_API_KEY",
        "model_attr": "OPENAI_MODEL",
        "display_name": "OpenAI",
        "max_tokens": 16000,
        "max_input_chars": 50000,
    },
    "anthropic": {
        "url": "https://api.anthropic.com/v1/messages",
        "api_key_attr": "ANTHROPIC_API_KEY",
        "model_attr": "ANTHROPIC_MODEL",
        "display_name": "Anthropic (Claude Sonnet 4)",
        "max_tokens": 16000,
        "max_input_chars": 80000,
        "custom_format": True,  # Anthropic은 OpenAI 호환이 아닌 자체 포맷
    },
    "xai": {
        "url": "https://api.x.ai/v1/chat/completions",
        "api_key_attr": "XAI_API_KEY",
        "model_attr": "XAI_MODEL",
        "display_name": "xAI (Grok-3)",
        "max_tokens": 16000,
        "max_input_chars": 50000,
    },
}


def effective_provider(provider: str = None) -> str:
    """요청·.env 의 제공자가 이 표에 없으면(옛 .env 의 google 등) oci 로 — VM 의 .env 를 안 고쳐도 배포만으로 바뀐다."""
    p = provider or settings.LLM_PROVIDER
    return p if p in LLM_CONFIGS else "oci"


_OCI_MODEL: str | None = None


async def _oci_chat_model(pool) -> str:
    """헤더 칩용 — chat 프로필의 model 속성. 한 번 읽고 캐시(프로필 모델을 바꾸면 재기동)."""
    global _OCI_MODEL
    if _OCI_MODEL is None and pool is not None:
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT attribute_value FROM user_cloud_ai_profile_attributes WHERE profile_name = :p AND attribute_name = 'model'",
                                      {"p": settings.OCI_CHAT_PROFILE})
                    row = await cur.fetchone()
                    v = row[0] if row else None
                    _OCI_MODEL = str((await v.read()) if hasattr(v, "read") else (v or ""))
        except Exception as e:
            logger.warning("[llm] OCI chat 프로필 model 조회 실패 (%s): %s", settings.OCI_CHAT_PROFILE, e)
            return ""
    return _OCI_MODEL or ""


async def get_available_providers(pool=None) -> list:
    """쓸 수 있는 LLM 제공자 — oci 는 늘(DB 경유), 나머지는 .env 에 키가 있을 때만."""
    providers = []
    for key, config in LLM_CONFIGS.items():
        if config.get("via_db"):
            providers.append({"id": key, "name": config["display_name"], "model": await _oci_chat_model(pool)})
            continue
        api_key = getattr(settings, config["api_key_attr"], "")
        if api_key:
            providers.append({
                "id": key,
                "name": config["display_name"],
                "model": getattr(settings, config["model_attr"], ""),
            })
    return providers


def get_max_input_chars(provider: str = None) -> int:
    """제공자별 최대 입력 글자 수 반환"""
    return LLM_CONFIGS[effective_provider(provider)].get("max_input_chars", 12000)


async def _call_oci_chat(prompt: str, system_prompt: str = None) -> str:
    """OCI GenAI — `DBMS_CLOUD_AI.GENERATE(action => 'chat')`. chat 에는 system 자리가 없어 앞에 붙인다.
    프롬프트는 CLOB 로 넘긴다(문자열 바인드는 32KB 에서 막힌다 — AWR 표는 수만 자). 풀 밖 단독 커넥션이라 분석이 길어도 풀을 안 붙잡는다."""
    text = f"{system_prompt.strip()}\n\n{prompt}" if system_prompt else prompt
    conn = await connect_standalone()
    try:
        return await _generate(conn, text)
    finally:
        await conn.close()


def mended(text: str) -> str:
    """LLM 의 답에 드물게 섞여 오는 깨진 글자(U+FFFD)를 되돌린다. 2026-12-24 실측(gpt-oss-120b, 답 500개 남짓)에서 셋이었고 모두 「바뀌면」 · 「바뀌어」 의 「뀌」 자리였다 — 그 자리만 고친다."""
    if "\ufffd" not in text:
        return text
    text = text.replace("바\ufffd", "바뀌")
    if "\ufffd" in text:
        i = text.index("\ufffd")
        logger.warning("LLM 의 답에 깨진 글자가 있다: …%s…", redact(text[max(0, i - 12):i + 12]))
    return text


_KANA = re.compile(r"[ぁ-ゖァ-ヺ]{2,}")


def strayed(prompt: str, answer: str) -> bool:
    """한국어로 물었는데 일본어가 섞여 온 답 — 2026-12-26 실측(gpt-oss-120b, 조항을 판정하는 질문 수백 개)에서 둘이었다. 문장 가운데서 일본어로 넘어간다(「3영업일이라고 명시하고いるが …」)."""
    return bool(_KANA.search(answer)) and not _KANA.search(prompt)


async def _generate(conn, text: str, attributes: dict | None = None, action: str = "chat", profile: str = "") -> str:
    """GENERATE 한 번. `attributes` 는 이번 호출에만 쓰는 프로필 속성이다(temperature · max_tokens · model · object_list) — 프로필은 그대로 둔다.
    action = chat(기본) 또는 showsql(자연어 → SQL 문장 — object_list 의 테이블로). profile 을 주면 앱의 chat 프로필 대신 그 프로필로 묻는다."""
    if action not in ("chat", "showsql"):
        raise ValueError(f"모르는 action 입니다: {action}")
    async with conn.cursor() as cur:
        lob = await conn.createlob(oracledb.DB_TYPE_CLOB, text)
        out = cur.var(oracledb.DB_TYPE_CLOB)
        await cur.execute(f"BEGIN :r := DBMS_CLOUD_AI.GENERATE(prompt => :p, profile_name => :n, action => '{action}', attributes => :a); END;",
                          {"r": out, "p": lob, "n": profile or settings.OCI_CHAT_PROFILE, "a": json.dumps(attributes) if attributes else None})
        v = out.getvalue()
        return mended(str((await v.read()) if hasattr(v, "read") else (v or "")))


class ChatPool:
    """LLM 에게 여러 질문을 동시에 보내는 통로 — 풀 밖 단독 커넥션 `parallel` 개를 열어 돌려쓴다(질문 하나에 2~10초, 대부분 기다리는 시간이다).

        async with ChatPool(6, {"temperature": 0}) as chat:
            answers = await chat.ask(["…", "…"], "low")

    답은 질문의 차례대로 온다. 다시 물어도 실패한 자리에는 예외를 그대로 돌려준다 — 부르는 쪽이 몇 개가 왜 실패했는지 말할 수 있게.
    effort = 추론 강도(low · medium · high, 비우면 모델의 기본). 2026-12-23 실측(gpt-oss-120b, 조문 몇 개가 든 질문): low 가 medium 보다 세 배쯤 빠르다.
    커넥션은 처음 쓸 때 열고, 실패한 커넥션은 닫고 새로 연다(끊긴 접속으로 되풀이하지 않는다).
    second_after = (낮은 강도, 그 밖) 초. 그때까지 답이 없으면 같은 질문을 남는 커넥션으로 하나 더 보내고 먼저 온 답을 쓴다 — 화면에서 부르는 자리에만 준다.
      2026-12-24 실측: 보통 5~20초인 질문이 500번에 한 번쯤 60초 제한까지 답이 없었다(다시 물으면 바로 온다). 늦은 쪽은 끊지 않고 저절로 끝나게 두며, 통로가 닫힌 뒤에 끝나면 제 커넥션을 닫는다.
    """
    _late: set[asyncio.Task] = set()                    # 버린 질문 — 끝날 때까지 붙들어 둔다(참조가 없으면 도는 중에 사라질 수 있다)

    def __init__(self, parallel: int = 6, attributes: dict | None = None, *, retries: int = 2, call_timeout_ms: int = 180_000, second_after: tuple[float, float] | None = None):
        self.attributes, self.retries, self.call_timeout_ms, self.second_after = attributes, retries, call_timeout_ms, second_after
        self._idle: asyncio.LifoQueue = asyncio.LifoQueue()
        self._parallel, self._closed = max(1, parallel), False

    async def __aenter__(self) -> "ChatPool":
        for _ in range(self._parallel):
            self._idle.put_nowait(None)
        return self

    async def __aexit__(self, *exc) -> None:
        self._closed = True
        while not self._idle.empty():
            await self._close(self._idle.get_nowait())

    @staticmethod
    async def _close(conn) -> None:
        if conn is not None:
            try:
                await conn.close()
            except Exception as e:      # 제한 시간에 끊긴 접속은 드라이버가 RuntimeError 도 낸다 — 닫다가 난 오류가 다른 질문의 답까지 버리게 두지 않는다
                logger.warning("LLM 커넥션을 닫지 못했다: %s", redact(str(e)))

    async def ask(self, prompts: list[str], effort: str | None = None, *, action: str = "chat", attributes: dict | None = None, profile: str = "") -> list[str | Exception]:
        """attributes 를 주면 이 통로의 것 대신 쓴다. profile 을 주면 그 프로필에 등록된 속성 그대로 묻는다(attributes 를 함께 준 것만 바꾼다)."""
        attributes = attributes if attributes is not None or profile else self.attributes
        if effort:
            attributes = {**(attributes or {}), "reasoning_effort": effort}
        if self.second_after is None:
            return list(await asyncio.gather(*(self._one(p, attributes, action, profile) for p in prompts)))
        return list(await asyncio.gather(*(self._first_of_two(p, attributes, action, profile, self.second_after[effort != "low"]) for p in prompts)))

    @classmethod
    def _drop(cls, task: asyncio.Task) -> None:
        cls._late.discard(task)
        if not task.cancelled() and (e := task.exception()):
            logger.warning("버린 LLM 질문이 오류로 끝났다: %s", redact(str(e))[:200])

    async def _first_of_two(self, prompt: str, attributes: dict | None, action: str, profile: str, after: float) -> str | Exception:
        """after 초까지 답이 없으면 하나 더 보낸다. 남는 커넥션이 없으면 보내지 않는다 — 다른 질문의 자리를 빼앗지 않는다."""
        began: dict[asyncio.Task, asyncio.Event] = {}
        got: str | Exception = RuntimeError("묻지 못했습니다")

        def send() -> asyncio.Task:
            on = asyncio.Event()
            task = asyncio.create_task(self._one(prompt, attributes, action, profile, on))
            began[task] = on
            return task

        try:
            first = send()
            await began[first].wait()                   # 커넥션을 기다린 시간은 세지 않는다
            done, waiting = await asyncio.wait({first}, timeout=after)
            if not done and not self._idle.empty():
                logger.warning("LLM 의 답이 %g초 동안 없다 — 같은 질문을 하나 더 보낸다", after)
                waiting = {first, send()}
            while True:
                for t in done:
                    got = t.result()
                    if not isinstance(got, Exception):
                        return got
                if not waiting:
                    return got
                done, waiting = await asyncio.wait(waiting, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t, on in began.items():
                if not t.done():
                    if on.is_set():                     # 도는 질문은 끊지 않는다(커넥션이 망가진다) — 저절로 끝나게 둔다
                        self._late.add(t)
                        t.add_done_callback(self._drop)
                    else:
                        t.cancel()

    async def _one(self, prompt: str, attributes: dict | None, action: str = "chat", profile: str = "", began: asyncio.Event | None = None) -> str | Exception:
        conn = await self._idle.get()
        if began:
            began.set()
        last: Exception = RuntimeError("묻지 못했습니다")
        try:
            for attempt in range(self.retries + 1):
                try:
                    if conn is None:
                        conn = await connect_standalone(self.call_timeout_ms)
                    said = await _generate(conn, prompt, attributes, action, profile)
                    if action != "chat" or attempt or not self.retries or not strayed(prompt, said):
                        return said
                    logger.warning("LLM 의 답에 일본어가 섞였다 — 다시 묻는다: %s", redact(said)[:120])
                    prompt = f"{prompt}\n\n한국어로만 답한다."
                except (oracledb.Error, OSError) as e:
                    last = e
                    logger.warning("LLM 질문 실패(%d번째): %s", attempt + 1, redact(str(e))[:400])
                    await self._close(conn)
                    conn = None
                    if self._closed:                    # 기다리는 사람이 없다 — 다시 묻지 않는다
                        break
                    if attempt < self.retries:
                        await asyncio.sleep(2 * (attempt + 1))
            return last
        finally:
            if self._closed:                            # 버린 질문이 통로가 닫힌 뒤에 끝났다
                await self._close(conn)
            else:
                self._idle.put_nowait(conn)


async def call_llm(prompt: str, provider: str = None, system_prompt: str = None) -> str:
    """
    LLM 채팅 API 호출
    Args:
        prompt: 사용자 프롬프트
        provider: "oci", "openai", "anthropic", "xai" (None 이거나 표에 없으면 oci)
        system_prompt: 시스템 프롬프트 (선택)
    Returns:
        LLM 응답 텍스트
    """
    provider = effective_provider(provider)
    config = LLM_CONFIGS[provider]
    if config.get("via_db"):
        return await _call_oci_chat(prompt, system_prompt)
    api_key = getattr(settings, config["api_key_attr"], "")
    model = getattr(settings, config["model_attr"], "")

    if not api_key:
        raise ValueError(f"{provider} API 키가 설정되지 않았습니다. .env 파일을 확인하세요.")

    # Anthropic은 자체 Messages API 포맷 사용
    if config.get("custom_format") and provider == "anthropic":
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "max_tokens": config.get("max_tokens", 8000),
            "messages": [{"role": "user", "content": prompt}],
        }
        if system_prompt:
            payload["system"] = system_prompt

        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(config["url"], json=payload, headers=headers)
            response.raise_for_status()
            data = response.json()
        return data["content"][0]["text"]

    # OpenAI 호환 포맷 (openai, xai)
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": config.get("max_tokens", 8000),
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(config["url"], json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

    return data["choices"][0]["message"]["content"]


async def call_llm_json(prompt: str, provider: str = None, system_prompt: str = None) -> dict:
    """
    LLM 호출 후 응답에서 JSON을 추출
    Returns:
        파싱된 JSON dict
    """
    raw = await call_llm(prompt, provider, system_prompt)
    return extract_json_from_response(raw)


def extract_json_from_response(raw: str) -> dict:
    """LLM 응답에서 JSON을 추출.

    strict=False — 문자열 값 안의 날 줄바꿈·탭을 받아들인다. 2026-11-28 실측: gpt-oss-120b 의 AWR 분석(9,792자)이
    완결된 JSON 인데 값 안에 줄바꿈이 그대로 있어 "Invalid control character" 로 통째로 실패했다(Gemini 는 이스케이프했다).
    """
    # 1) ```json ... ``` 블록
    match = re.search(r"```json\s*(.*?)\s*```", raw, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1), strict=False)
        except json.JSONDecodeError:
            pass

    # 2) ``` ... ``` 블록 (json 태그 없는 코드블록)
    match = re.search(r"```\s*(.*?)\s*```", raw, re.DOTALL)
    if match:
        text = match.group(1).strip()
        if text.startswith("{"):
            try:
                return json.loads(text, strict=False)
            except json.JSONDecodeError:
                pass

    # 3) 가장 바깥쪽 { ... } 쌍 찾기 (중첩 브레이스 대응)
    start_idx = raw.find("{")
    if start_idx != -1:
        depth = 0
        end_idx = start_idx
        in_string = False
        escape_next = False
        for i in range(start_idx, len(raw)):
            c = raw[i]
            if escape_next:
                escape_next = False
                continue
            if c == '\\' and in_string:
                escape_next = True
                continue
            if c == '"' and not escape_next:
                in_string = not in_string
                continue
            if in_string:
                continue
            if c == '{':
                depth += 1
            elif c == '}':
                depth -= 1
                if depth == 0:
                    end_idx = i
                    break
        if depth == 0:
            try:
                return json.loads(raw[start_idx:end_idx + 1], strict=False)
            except json.JSONDecodeError:
                pass

    # 4) 파싱 실패
    return {"raw_response": raw, "parse_error": "JSON 파싱에 실패했습니다."}
