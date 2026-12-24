"""풀 접속의 호출 제한 — 설정 읽기와 `database.longer`. DB 없이(가짜 접속)."""
import asyncio
import importlib

import oracledb
import pytest

import app.config
from app import database


class FakeConn:
    def __init__(self, timeout: int):
        self.call_timeout = timeout


class DeadConn:
    """끊긴 접속 — 제한을 되돌리려 하면 오류가 난다."""
    def __init__(self):
        self._value, self.dead = 120_000, False

    @property
    def call_timeout(self):
        return self._value

    @call_timeout.setter
    def call_timeout(self, value):
        if self.dead:
            raise oracledb.InterfaceError("DPY-1001: not connected to database")
        self._value = value


def _reload(monkeypatch, value: str | None) -> int:
    if value is None:
        monkeypatch.delenv("DB_CALL_TIMEOUT_MS", raising=False)
    else:
        monkeypatch.setenv("DB_CALL_TIMEOUT_MS", value)
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)
    saved = app.config.settings, app.config.Settings
    try:
        return importlib.reload(app.config).Settings.DB_CALL_TIMEOUT_MS
    finally:
        app.config.settings, app.config.Settings = saved      # 다른 모듈이 쥔 설정 객체를 그대로 둔다


@pytest.mark.parametrize("value, expected", [(None, 120_000), ("", 120_000), ("5000", 5000), ("0", 0), ("-1", 0)])
def test_setting(monkeypatch, value, expected):
    assert _reload(monkeypatch, value) == expected


def test_session_callback_sets_timeout():
    conn = FakeConn(0)
    assert asyncio.iscoroutinefunction(database._prepare_session)     # thin async 는 콜백 결과를 await 한다
    asyncio.run(database._prepare_session(conn, None))
    assert conn.call_timeout == database.settings.DB_CALL_TIMEOUT_MS


@pytest.mark.parametrize("before, ms, inside", [
    (120_000, 600_000, 600_000),
    (300_000, 200_000, 300_000),    # 줄이지 않는다
    (0, 600_000, 0),                # 제한 없음은 그대로
    (120_000, 0, 0),
])
def test_longer(before, ms, inside):
    conn = FakeConn(before)
    with database.longer(conn, ms):
        assert conn.call_timeout == inside
    assert conn.call_timeout == before


def test_longer_restores_on_error():
    conn = FakeConn(120_000)
    with pytest.raises(RuntimeError), database.longer(conn, 600_000):
        raise RuntimeError("DPY-4024")
    assert conn.call_timeout == 120_000


def test_longer_keeps_original_error_on_dead_connection():
    conn = DeadConn()
    with pytest.raises(RuntimeError, match="끊김"), database.longer(conn, 600_000):
        conn.dead = True
        raise RuntimeError("끊김")
