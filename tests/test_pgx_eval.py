"""③ Graph › Property Graph 「질문」 의 정확도 측정 (app/pgx_eval.py).

앞부분은 DB · LLM 없이 돈다. 뒤의 `TestPgxEvalServer` 는 서버가 있을 때만 — 정답 문장을 실제로 실행해(읽기만, LLM 없음)
건수와 값이 시드에서 계산한 답(tests/test_balance_pgx.py 의 ASK_ANSWERS)과 같은지 본다.
"""
import asyncio
import os

import httpx
import pytest

from app import pgx, pgx_eval, pgxask

ASK_SETS = [gs for gs in pgx.SETS.values() if gs.ask]


def _examples():
    return [(gs, x) for gs in ASK_SETS for x in gs.ask.examples]


class TestSample:
    def test_예시_질문마다_정답_문장이_하나(self):
        assert set(pgx_eval.TRUTH) == {(gs.id, x.key) for gs, x in _examples()}
        for gs in ASK_SETS:
            rows = pgx_eval.sample(gs)
            assert [(r["question"], r["expect"]) for r in rows] == [(x.q, x.expect) for x in gs.ask.examples]
            assert not pgx_eval.check_request(rows, "both", 2)

    @pytest.mark.parametrize("test", [False, True])
    def test_정답_문장은_그_세트의_거름을_통과한다(self, test):
        for gs in ASK_SETS:
            for row in pgx_eval.sample(gs, test):
                assert "{" not in row["sql"]
                assert pgxask.check_sql(row["sql"], gs, "APP", test) is None, row["key"]

    def test_다른_세트의_테이블은_거른다(self):
        social, bank = pgx.get_set("social"), pgx.get_set("bank")
        assert pgxask.check_sql(pgx_eval.sample(bank)[0]["sql"], social, "APP")


class TestLimits:
    ITEM = {"question": "질문", "sql": "SELECT 1 FROM gx_sns_person"}

    def test_한도(self):
        ok = [self.ITEM] * 15
        assert pgx_eval.check_request(ok, "both", 5) == ""                       # 150
        assert "호출 수" in pgx_eval.check_request([self.ITEM] * 16, "both", 5)     # 160
        assert pgx_eval.check_request([self.ITEM] * 30, "on", 5) == ""
        assert "30개" in pgx_eval.check_request([self.ITEM] * 31, "on", 1)
        assert pgx_eval.check_request(ok, "none", 1)
        assert pgx_eval.check_request(ok, "on", 0) and pgx_eval.check_request(ok, "on", 6)
        assert pgx_eval.check_request([], "on", 1)
        assert pgx_eval.check_request([{"question": "q", "sql": ""}], "on", 1)


class _Cursor:
    description = [("NAME",)]
    arraysize = 1

    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    async def execute(self, sql, *a):
        self.log.append(sql)
        if "name_kill" in sql.lower():
            raise RuntimeError("DPY-4011: the database or network closed the connection")

    async def fetchmany(self, n):
        return [("가",)]


class _Conn:
    def __init__(self, log):
        self.log, self.closed, self.call_timeout = log, False, 0

    def is_healthy(self):
        return not self.closed

    def cursor(self):
        return _Cursor(self.log)

    async def rollback(self):
        pass

    async def close(self):
        self.closed = True


class TestRun:
    """접속과 LLM 을 가짜로 — 안내문 설정 · 거름 · 끊긴 세션 · 다시 묻기 · 이력 source."""

    GOOD = "SELECT name FROM gx_sns_person"

    def _patch(self, monkeypatch, answer):
        from app import nl2sql_eval, select_ai
        calls, log, conns = [], [], []

        async def fake_select_ai(pool, prompt, action, profile, source="GENERATE", log_question=None, **kw):
            calls.append({"question": log_question, "hint": prompt != log_question, "source": source, "profile": profile})
            async with pool.acquire():
                pass
            return {"elapsed_ms": 10, "model": "m", **answer(log_question, prompt != log_question)}

        async def fake_connect(timeout_ms, *a):
            conns.append(_Conn(log))
            return conns[-1]

        async def fake_schema(pool):
            return "APP"

        monkeypatch.setattr(select_ai, "run_select_ai", fake_select_ai)
        monkeypatch.setattr(select_ai, "get_current_schema", fake_schema)
        monkeypatch.setattr(nl2sql_eval, "connect_standalone", fake_connect)
        return calls, conns

    async def _run(self, items, hints="both", repeats=1):
        events = []

        async def emit(data, name="step"):
            events.append((name, data))

        return await pgx_eval.run(None, "social", items, hints, repeats, emit), events

    async def test_안내문_설정마다_세고_이력은_EVAL(self, monkeypatch):
        calls, _ = self._patch(monkeypatch, lambda q, hint: {"result": self.GOOD if hint else "SELECT name FROM user_tables"})
        out, events = await self._run([{"question": "누구", "sql": self.GOOD}], repeats=2)
        by = {p["name"]: p for p in out["profiles"]}
        assert by["hint"]["correct"] == 2 and by["plain"]["exec_error"] == 2
        assert {c["source"] for c in calls} == {"EVAL"} and {c["profile"] for c in calls} == {"GX_SNS_PGQ"}
        assert sum(c["hint"] for c in calls) == 2 and len(calls) == 4 == out["llm_calls"]
        assert events[0][0] == "start" and events[0][1]["total"] == 4

    async def test_세션이_끊긴_회차만_실행_오류(self, monkeypatch):
        kill = "SELECT name AS name_kill FROM gx_sns_person"
        _, conns = self._patch(monkeypatch, lambda q, hint: {"result": kill if q == "죽임" else self.GOOD})
        out, events = await self._run([{"question": "죽임", "sql": self.GOOD}, {"question": "정상", "sql": self.GOOD}], hints="on", repeats=2)
        steps = [d for n, d in events if n == "step"]
        assert sorted((s["index"], s["verdict"]) for s in steps) == [(0, "exec_error"), (0, "exec_error"), (1, "match"), (1, "match")]
        assert all("DPY-4011" in s["error"] for s in steps if s["index"] == 0)
        assert any(c.closed for c in conns) and out["profiles"][0]["total"] == 4

    async def test_거름에_걸리는_정답_문장은_재지_않는다(self, monkeypatch):
        calls, _ = self._patch(monkeypatch, lambda q, hint: {"result": self.GOOD})
        out, _ = await self._run([{"question": "누구", "sql": "SELECT * FROM user_tables"}])
        assert out["questions"][0]["truth_error"] and not calls

    async def test_문장이_아니면_한_번_더_묻고_생성_실패(self, monkeypatch):
        calls, _ = self._patch(monkeypatch, lambda q, hint: {"result": "Sorry, unfortunately a query could not be generated."})
        out, _ = await self._run([{"question": "누구", "sql": self.GOOD}], hints="off")
        assert out["profiles"][0]["gen_error"] == 1 and len(calls) == 2 == out["llm_calls"] and out["retried"] == 1

    async def test_중지하면_새로_묻지_않는다(self, monkeypatch):
        from app import select_ai
        calls, _ = self._patch(monkeypatch, lambda q, hint: {"result": self.GOOD})
        gate, first = asyncio.Event(), asyncio.Event()

        async def slow(pool, prompt, action, profile, **kw):
            calls.append(1)
            first.set()
            await gate.wait()
            return {"result": "만들 수 없습니다", "elapsed_ms": 1, "model": "m"}

        monkeypatch.setattr(select_ai, "run_select_ai", slow)
        task = asyncio.create_task(self._run([{"question": "누구", "sql": self.GOOD}], repeats=5))
        await first.wait()
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        started = len(calls)
        gate.set()
        await asyncio.sleep(0.05)
        assert len(calls) == started <= 3


class TestRouter:
    """실행 엔드포인트의 거절 — DB · LLM 없이."""

    async def test_409_503_400(self, monkeypatch):
        from app.routers import pgx as router

        async def pool():
            return object()

        async def none():
            return None

        async def exists(pool_, name):
            return "ENABLED"

        req = router.PgxEvalRequest(set="social", items=[TestLimits.ITEM], hints="on")
        monkeypatch.setattr(router, "get_pool", none)
        assert (await router.pgx_eval_run(req)).status_code == 503
        monkeypatch.setattr(router, "get_pool", pool)
        monkeypatch.setattr(pgxask, "_existing", exists)
        async with pgx_eval.EVAL_LOCK:
            assert (await router.pgx_eval_run(req)).status_code == 409
        assert (await router.pgx_eval_run(router.PgxEvalRequest(set="course", items=[TestLimits.ITEM]))).status_code == 400


BASE = os.environ.get("DB26AI_TEST_URL", "http://localhost:8247")


def _server() -> bool:
    try:
        return bool(httpx.get(f"{BASE}/api/health", timeout=15).json().get("database_connected"))
    except (httpx.HTTPError, ValueError):
        return False


class TestPgxEvalServer:
    @pytest.fixture(scope="class")
    def api(self):
        if not _server():
            pytest.skip("서버 또는 DB 연결 없음")
        with httpx.Client(base_url=BASE, timeout=60) as client:
            yield client

    def test_meta_와_오류_응답(self, api):
        d = api.get("/api/pgx/eval/meta", params={"set": "bank"}).json()
        assert d["success"] and d["limits"]["calls"] == 150 and len(d["sample"]) == 6
        assert api.get("/api/pgx/eval/meta", params={"set": "course"}).status_code == 400
        assert api.get("/api/pgx/eval/meta", params={"set": "nope"}).status_code == 400
        item = [{"question": "q", "sql": "SELECT 1 FROM gx_sns_person"}]
        for body in ({"set": "course", "items": item}, {"set": "social", "items": []}, {"set": "social", "items": item, "repeats": 9}):
            r = api.post("/api/pgx/eval/run", json=body)
            assert r.status_code == 400 and r.json()["success"] is False

    @pytest.mark.parametrize("set_id", [gs.id for gs in ASK_SETS])
    def test_정답_문장의_건수와_값(self, api, set_id):
        from tests.test_balance_pgx import ASK_ANSWERS
        rows = api.get("/api/pgx/eval/meta", params={"set": set_id}).json()["sample"]
        for row in rows:
            d = api.post("/api/execute-sql", json={"sql": row["sql"]}).json()
            assert d.get("success"), (row["key"], d.get("error"))
            data = [list(r.values()) for r in d["data"]]
            assert len(data) == row["expect"], row["key"]
            key, want = row["key"], ASK_ANSWERS[(set_id, row["key"])]()
            if key in ("s_mutual", "s_colike"):
                got = {frozenset(r) for r in data}
            elif key in ("s_top", "b_recv", "b_cycle"):
                got = {(r[0], int(r[1])) for r in data}
            else:
                got = {r[0] for r in data}
            assert got == want, key
