import asyncio
import logging
import time
from contextlib import contextmanager

import oracledb

from app.config import settings

logger = logging.getLogger(__name__)

pool = None


def _connect_params() -> dict:
    """지갑(mTLS) 접속 인자 — 풀과 단독 커넥션이 같은 것을 쓴다."""
    params = {}
    if settings.ORACLE_WALLET_DIR:
        params["config_dir"] = settings.ORACLE_WALLET_DIR
        params["wallet_location"] = settings.ORACLE_WALLET_DIR
        if settings.ORACLE_WALLET_PASSWORD:
            params["wallet_password"] = settings.ORACLE_WALLET_PASSWORD
    return params


async def _prepare_session(conn, requested_tag) -> None:
    """풀이 새 접속을 처음 내줄 때 부른다 — 호출(DB 왕복) 하나의 제한 시간을 접속에 건다.

    풀에는 call_timeout 속성이 없어 `pool.call_timeout = …` 은 아무 일도 하지 않는다. **async def 여야 한다** — thin async 는
    콜백의 결과를 await 해서, 동기 함수를 주면 꺼내기가 전부 실패한다. 값은 반납해도 접속에 남는다: 바꿔 쓰는 곳은 `longer` 로 되돌린다.
    """
    conn.call_timeout = settings.DB_CALL_TIMEOUT_MS


@contextmanager
def longer(conn, ms: int):
    """이 블록 안에서만 접속의 호출 제한을 ms 까지 늘리고, 예외가 나도 원래 값으로 되돌린다.

    줄이지는 않는다. 제한 없음(0)인 접속은 그대로 두고, ms=0 이면 블록 안에서 제한을 없앤다.
    """
    before = conn.call_timeout
    conn.call_timeout = 0 if before == 0 or ms == 0 else max(before, ms)
    try:
        yield conn
    finally:
        try:
            conn.call_timeout = before
        except oracledb.Error as e:      # 접속이 이미 끊겼으면 풀이 버린다 — 원래 오류를 덮지 않는다
            logger.warning("호출 제한을 되돌리지 못했습니다: %s", str(e).splitlines()[0])


async def init_pool():
    """비동기 연결 풀을 초기화한다."""
    global pool

    pool = oracledb.create_pool_async(
        user=settings.ORACLE_USER,
        password=settings.ORACLE_PASSWORD,
        dsn=settings.ORACLE_DSN,
        min=1,
        max=5,
        increment=1,
        session_callback=_prepare_session,
        **_connect_params(),
    )


async def close_pool():
    """연결 풀을 종료한다."""
    global pool
    if pool is not None:
        await pool.close()
        pool = None


async def get_pool():
    """현재 연결 풀. **DB 에 닿지 않는 것이 확실하면 None** — 부르는 쪽의 「풀 없음 → 503」 이 바로 답한다(unreachable).

    2026-12-25 실측: 허용 목록 밖의 망에서 `pool.acquire()` 는 접속 재시도(100초 넘게)가 끝날 때까지 매달려, DB 를 쓰는 화면이
    오류 없이 「조회 중」 에 머물렀다. None 을 준 김에 확인이 돌고 있지 않으면 하나 시작해 둔다(기다리지 않는다) — 망이 돌아오면
    그 확인이 성공하면서 다시 풀을 준다.
    """
    if pool is not None and unreachable():
        _start_ping()
        return None
    return pool


async def connect_standalone(call_timeout_ms: int = 300000, keepalive_min: int = 0):
    """풀 밖 단독 커넥션 — LLM 호출처럼 수십 초 걸리는 일이 풀(max 5)을 붙잡지 않게(개발노하우 3.3). 쓴 쪽이 close() 한다.

    keepalive_min > 0 이면 그 분마다 TCP keepalive 를 보낸다 — 호출 하나가 몇 분씩 도는 일(RDF 추론)에서 오가는 것이 없는 접속을
    중간 장비가 끊지 않게 한다.
    """
    extra = {"expire_time": int(keepalive_min)} if keepalive_min > 0 else {}
    conn = await oracledb.connect_async(user=settings.ORACLE_USER, password=settings.ORACLE_PASSWORD, dsn=settings.ORACLE_DSN,
                                        **_connect_params(), **extra)
    conn.call_timeout = call_timeout_ms
    return conn


_ping_task: asyncio.Task | None = None   # 지금 돌고 있는 연결 확인 — 한 번에 하나만
_ping_started = 0.0                       # 그 확인을 시작한 때(time.monotonic)
_ping_failed = False                      # 마지막으로 끝난 확인이 오류로 끝났다 — 다음 확인이 성공할 때까지 「닿지 않음」
_warming = False                          # 커넥션 풀 워밍 중(기동 직후) — set_warming
SLOW_PING_S = 8.0                         # 확인이 이만큼 답이 없으면 닿지 않는 것으로 본다(check_connection 의 기본 제한과 같다)


def set_warming(on: bool) -> None:
    """워밍이 커넥션을 전부 쥐고 있는 동안이라고 알린다 — main.py 가 벡터 테이블 준비(= 방금 DB 를 만났다) 뒤에만 켠다."""
    global _warming
    _warming = on


def is_warming() -> bool:
    return _warming


async def _ping() -> bool:
    global _ping_failed
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT 1 FROM dual")
                await cursor.fetchone()
        ok = True
    except Exception as e:
        if not _ping_failed:             # 상태가 바뀔 때만 적는다 — 닿지 않는 동안 확인은 되풀이된다
            logger.warning("DB 연결 확인 실패: %s", str(e).splitlines()[0] if str(e) else type(e).__name__)
        ok = False
    if ok and _ping_failed:
        logger.info("DB 연결 확인 성공 — 다시 닿는다")
    _ping_failed = not ok
    return ok


def _start_ping() -> asyncio.Task:
    """연결 확인을 하나 시작한다 — 이미 돌고 있으면 그것을 돌려준다."""
    global _ping_task, _ping_started
    if _ping_task is None or _ping_task.done():
        _ping_started = time.monotonic()
        _ping_task = asyncio.ensure_future(_ping())
    return _ping_task


def unreachable() -> bool:
    """DB 에 닿지 않는 것이 확실한가 — 마지막 확인이 오류로 끝났거나, 도는 확인이 SLOW_PING_S 넘게 답이 없다.

    확인은 /api/health(화면이 30초마다 부른다)와 get_pool(닿지 않는 동안)이 시작한다 — 아무도 확인하지 않았으면 False 다.
    커넥션이 전부 쓰이는 중이라 확인이 차례를 기다리는 것(busy = max)과 워밍 중은 「닿지 않음」 으로 보지 않는다 — DB 는 멀쩡하다.
    """
    if pool is None or _warming:
        return False
    if _ping_failed:
        return True
    t = _ping_task
    if t is None or t.done() or time.monotonic() - _ping_started < SLOW_PING_S:
        return False
    busy, most = getattr(pool, "busy", 0), getattr(pool, "max", 0)
    return not (most and busy >= most)


async def check_connection(timeout: float = 8.0) -> bool:
    """DB 연결 상태. timeout 초 안에 답이 없으면 False 를 돌려준다 — 확인 자체는 취소하지 않고 끝까지 가며, 그동안 오는 호출은 같은 확인을 기다린다.

    응답 없는 망(패킷을 버리는 방화벽)에서는 접속 재시도(retry_count · retry_delay)가 몇 분 걸린다. 그동안 30초마다 오는 /api/health 가
    끝나지 않고 쌓이면 브라우저의 서버당 연결(6개)을 다 차지해 DB 를 안 쓰는 화면(참고-KMS)까지 밀린다(2026-12-04 실측: 60초 넘게 무응답).
    """
    if pool is None:
        return False
    if _warming:
        # 워밍은 커넥션을 max 개 다 쥐고 ONNX 모델을 올린다 — 그동안 확인이 기다릴 커넥션이 없어 8초를 넘기고, DB 가 멀쩡한데
        # "연결 안 됨" 이 떴다(2026-12-04 운영 VM: 재기동 뒤 워밍 68초 동안). 워밍은 DB 를 만난 뒤에만 켜지므로 닿는 것으로 본다.
        return True
    if unreachable():
        # 이미 닿지 않는 것을 안다 — 매번 timeout 을 다 기다리지 않는다(상태 칩과 화면의 오류가 그만큼 늦게 떴다).
        # 망이 돌아왔으면 확인은 1초 안에 성공하므로 그만큼만 기다려 본다.
        timeout = min(timeout, 1.5)
    try:
        return await asyncio.wait_for(asyncio.shield(_start_ping()), timeout)
    except TimeoutError:
        return False
