import oracledb

from app.config import settings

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
        **_connect_params(),
    )
    # DB call timeout: 120초 (밀리초 단위)
    pool.call_timeout = 120000


async def close_pool():
    """연결 풀을 종료한다."""
    global pool
    if pool is not None:
        await pool.close()
        pool = None


async def get_pool():
    """현재 연결 풀을 반환한다."""
    return pool


async def connect_standalone(call_timeout_ms: int = 300000):
    """풀 밖 단독 커넥션 — LLM 호출처럼 수십 초 걸리는 일이 풀(max 5)을 붙잡지 않게(개발노하우 3.3). 쓴 쪽이 close() 한다."""
    conn = await oracledb.connect_async(user=settings.ORACLE_USER, password=settings.ORACLE_PASSWORD, dsn=settings.ORACLE_DSN, **_connect_params())
    conn.call_timeout = call_timeout_ms
    return conn


async def check_connection() -> bool:
    """DB 연결 상태를 확인한다."""
    try:
        if pool is None:
            return False
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("SELECT 1 FROM dual")
                await cursor.fetchone()
        return True
    except Exception:
        return False
