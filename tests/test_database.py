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
