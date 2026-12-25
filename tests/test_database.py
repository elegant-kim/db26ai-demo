"""DB 연결 확인(check_connection) 단위 테스트 — DB 없이 돈다.

응답 없는 망(패킷을 버리는 방화벽)에서 접속이 끝나지 않아도 제때 False 를 돌려주고, 확인은 한 번에 하나만 도는지 본다.
"""
import asyncio

from app import database


class _Hanging:
    """접속이 끝나지 않는 풀 — acquire 를 몇 번 불렀는지 센다."""

    def __init__(self):
        self.calls = 0

    def acquire(self):
        self.calls += 1
        return self

    async def __aenter__(self):
        await asyncio.sleep(3600)

    async def __aexit__(self, *exc):
        return False


class _Ok:
    """바로 답하는 풀 — acquire · cursor 가 같은 객체."""

    def acquire(self):
        return self

    def cursor(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, sql):
        return None

    async def fetchone(self):
        return (1,)


async def test_접속이_매달리면_제때_False_이고_확인은_하나만_돈다(monkeypatch):
    fake = _Hanging()
    monkeypatch.setattr(database, "pool", fake)
    monkeypatch.setattr(database, "_ping_task", None)
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    assert await database.check_connection(timeout=0.05) is False
    assert await database.check_connection(timeout=0.05) is False
    assert loop.time() - t0 < 1
    assert fake.calls == 1          # 두 번째 호출은 돌고 있는 확인을 기다렸다 — 접속을 새로 시작하지 않는다
    database._ping_task.cancel()


async def test_닿으면_True_풀이_없으면_False(monkeypatch):
    monkeypatch.setattr(database, "_ping_task", None)
    monkeypatch.setattr(database, "pool", _Ok())
    assert await database.check_connection() is True
    monkeypatch.setattr(database, "pool", None)
    assert await database.check_connection() is False


async def test_워밍_중에는_커넥션을_기다리지_않고_닿는_것으로_본다(monkeypatch):
    # 워밍이 커넥션을 다 쥐고 있으면 확인이 기다릴 커넥션이 없다 — 운영 VM 에서 재기동 뒤 68초 동안 "연결 안 됨" 이 떴다
    fake = _Hanging()
    monkeypatch.setattr(database, "pool", fake)
    monkeypatch.setattr(database, "_ping_task", None)
    database.set_warming(True)
    try:
        assert await database.check_connection(timeout=0.05) is True and fake.calls == 0
    finally:
        database.set_warming(False)
    assert await database.check_connection(timeout=0.05) is False      # 워밍이 끝나면 다시 실제로 확인한다
    database._ping_task.cancel()


class _Refusing:
    """접속을 바로 거부하는 풀 — 허용 목록 밖의 망에서 재시도가 끝난 뒤의 모양."""

    busy, max = 0, 5

    def __init__(self):
        self.calls = 0

    def acquire(self):
        self.calls += 1
        raise ConnectionError("DPY-6005: cannot connect to database")


def _reset(monkeypatch, pool):
    monkeypatch.setattr(database, "pool", pool)
    monkeypatch.setattr(database, "_ping_task", None)
    monkeypatch.setattr(database, "_ping_failed", False)
    monkeypatch.setattr(database, "_ping_started", 0.0)


async def test_아무도_확인하지_않았으면_풀을_그대로_준다(monkeypatch):
    fake = _Hanging()
    _reset(monkeypatch, fake)
    assert database.unreachable() is False
    assert await database.get_pool() is fake and fake.calls == 0     # get_pool 이 스스로 확인을 시작하지 않는다


async def test_확인이_오류로_끝나면_풀을_주지_않고_돌아오면_다시_준다(monkeypatch):
    bad = _Refusing()
    _reset(monkeypatch, bad)
    assert await database.check_connection() is False
    assert database.unreachable() is True
    assert await database.get_pool() is None          # 부르는 쪽의 「풀 없음 → 503」 이 바로 답한다
    await asyncio.sleep(0)
    assert bad.calls == 2                              # None 을 주면서 확인을 하나 더 시작했다(기다리지 않고)
    await database._ping_task
    good = _Ok()
    monkeypatch.setattr(database, "pool", good)        # 망이 돌아왔다
    assert await database.get_pool() is None           # 아직 성공한 확인이 없다 — 이 호출이 확인을 시작한다
    await database._ping_task
    assert database.unreachable() is False
    assert await database.get_pool() is good


async def test_확인이_오래_답이_없으면_닿지_않는_것으로_본다_커넥션이_다_쓰이는_중이면_아니다(monkeypatch):
    fake = _Hanging()
    fake.busy, fake.max = 0, 5
    _reset(monkeypatch, fake)
    monkeypatch.setattr(database, "SLOW_PING_S", 0.05)
    assert await database.check_connection(timeout=0.01) is False
    assert database.unreachable() is False             # 아직 기다릴 만한 시간이다
    await asyncio.sleep(0.08)
    assert database.unreachable() is True
    assert await database.get_pool() is None and fake.calls == 1     # 도는 확인이 있으면 새로 시작하지 않는다
    loop = asyncio.get_running_loop()
    t0 = loop.time()
    assert await database.check_connection() is False  # 닿지 않는 것을 아는 동안에는 8초를 다 기다리지 않는다
    assert loop.time() - t0 < 3
    fake.busy = 5                                      # 커넥션이 전부 쓰이는 중 — 확인이 차례를 기다릴 뿐이다
    assert database.unreachable() is False
    assert await database.get_pool() is fake
    fake.busy = 0
    database.set_warming(True)                         # 워밍 중에도 아니다
    try:
        assert database.unreachable() is False
    finally:
        database.set_warming(False)
    database._ping_task.cancel()
