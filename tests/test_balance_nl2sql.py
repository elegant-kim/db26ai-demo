"""① NL2SQL 보완(2026-12-25)의 순수 함수 테스트 — DB · 서버 없이."""
import asyncio

import pytest

from app import accuracy, feedback, select_ai
from app.ai_log import mark_deleted_profiles
from app.feedback import feedback_call_text


class TestAnnotationNames:
    def test_정상_세트를_항목으로_푼다(self):
        items = select_ai.annotation_items({"channels": {"_table": "판매 채널", "channel_id": "채널 번호", "_owner": "app", "empty": ""}})
        assert items == [("APP", "CHANNELS", None, "판매 채널"), ("APP", "CHANNELS", "CHANNEL_ID", "채널 번호")]

    @pytest.mark.parametrize("bad", [
        {"CHANNELS; DROP TABLE x": {"A": "x"}},
        {"CHANNELS": {"A) ANNOTATIONS (ADD Display 'z'": "x"}},
        {"CHANNELS": {"_owner": "a.b", "A": "x"}},
        {"CHANNELS": {"A": 1}},
        {"CHANNELS": "x"},
        ["CHANNELS"],
    ])
    def test_이름이나_모양이_틀리면_ValueError(self, bad):
        with pytest.raises(ValueError):
            select_ai.annotation_items(bad)

    def test_설명의_따옴표는_겹친다(self):
        sql = select_ai.annotation_ddl("APP.T", "C", "O'Brien'); DROP")
        assert sql == "ALTER TABLE APP.T MODIFY (C ANNOTATIONS (ADD Display 'O''Brien''); DROP'))"
        assert select_ai.annotation_ddl("APP.T", None, None) == "ALTER TABLE APP.T ANNOTATIONS (DROP Display)"

    def test_제거는_이름이_틀리면_접속_전에_거부한다(self):
        with pytest.raises(ValueError):
            asyncio.run(select_ai.remove_annotations(None, ["x y"]))
        with pytest.raises(ValueError):
            asyncio.run(select_ai.remove_annotations(None, "CHANNELS"))


class TestScenarioLockAndRestore:
    def test_실행_중이면_ScenarioBusy(self):
        async def go():
            async with accuracy.SCENARIO_LOCK:
                with pytest.raises(accuracy.ScenarioBusy):
                    await accuracy.run_scenario(None, "P", "q")
        asyncio.run(go())

    def test_오류가_나도_원래_속성으로_복원하고_잠금을_푼다(self, monkeypatch):
        attrs = {"annotations": "true", "comments": None}
        calls = []

        async def get_attr(pool, profile, name):
            return attrs[name]

        async def set_attr(pool, profile, name, value):
            calls.append((name, value))

        async def solve(*a, **k):
            raise RuntimeError("LLM 실패")

        monkeypatch.setattr(accuracy, "_get_attr", get_attr)
        monkeypatch.setattr(accuracy, "_set_attr", set_attr)
        monkeypatch.setattr(accuracy, "_solve", solve)
        with pytest.raises(RuntimeError):
            asyncio.run(accuracy.run_scenario(None, "P", "q"))
        assert calls[-2:] == [("annotations", "true"), ("comments", "true")]   # 없던 comments 는 전부터 적던 true
        assert not accuracy.SCENARIO_LOCK.locked()


def test_삭제된_프로필을_표시한다():
    rows = [{"PROFILE_NAME": "OCI_SH_PROFILE"}, {"PROFILE_NAME": "NO_SUCH_PROFILE_XYZ"}, {"PROFILE_NAME": None}]
    mark_deleted_profiles(rows, ["oci_sh_profile"])
    assert [r["DELETED"] for r in rows] == [False, True, False]


def test_FEEDBACK_호출문():
    text = feedback_call_text("P", "SELECT AI showsql o'k", "positive", "SELECT 1 FROM dual")
    assert "sql_text         => 'SELECT AI showsql o''k'" in text
    assert "response         => 'SELECT 1 FROM dual'" in text
    assert "feedback_content" not in text and text.endswith("END;")


def test_최근_SQL_은_select_ai_문장만_고른다():
    assert "parsing_schema_name" in select_ai.RECENT_SQL
    assert r"'%ENV\_%' ESCAPE '\'" in select_ai.RECENT_SQL


def test_SSE_어댑터는_done_을_한_번만_실패해도_error_앞에_보낸다():
    from app.routers.nl2sql import _progress_stream

    async def read(job):
        return "".join([chunk async for chunk in _progress_stream(job, label="t").body_iterator])

    async def ok(on_progress):
        await on_progress("row", {"row": 1})
        await on_progress("done", {"total": 1})

    async def fail(on_progress):
        await on_progress("done", {"restored": True})
        raise RuntimeError("x")

    text = asyncio.run(read(ok))
    assert text.count("event: done") == 1 and "event: row" in text and '"total": 1' in text
    text = asyncio.run(read(fail))
    assert text.count("event: done") == 1 and text.index("event: done") < text.index("event: error")


class _FeedbackCursor:
    """FEEDBACK 호출을 받아 두고, 벡터 표에는 `keeps` 로 바꾼 SQL 을 저장한 것처럼 답한다."""

    def __init__(self, keeps=lambda sql: sql):
        self.keeps, self.calls, self.rows = keeps, [], []

    async def execute(self, sql, binds=None):
        self.calls.append((sql, binds or {}))
        if "operation => 'add'" in sql:
            self.rows = [({"sql_text": binds["t"], "response": self.keeps(binds["resp"])},)]

    async def fetchall(self):
        return self.rows


def test_정답_SQL_은_negative_로_넣는다():
    assert feedback.oracle_type("positive", "SELECT 1 FROM dual") == "negative"
    assert feedback.oracle_type("positive", "") == "positive"
    assert feedback.clean_sql("  SELECT 1 FROM dual ;\n") == "SELECT 1 FROM dual"
    cur = _FeedbackCursor()
    asyncio.run(feedback.add_feedback(cur, "P", "SELECT AI showsql q", "positive", "SELECT 1 FROM dual"))
    assert cur.calls[0][1]["ft"] == "negative" and cur.calls[0][1]["resp"] == "SELECT 1 FROM dual"


def test_저장된_문장이_다르면_삭제하고_실패():
    cur = _FeedbackCursor(keeps=lambda _sql: "SELECT 2 FROM dual")
    with pytest.raises(feedback.FeedbackNotStored):
        asyncio.run(feedback.add_feedback(cur, "P", "SELECT AI showsql q", "negative", "SELECT 1 FROM dual"))
    assert "operation => 'delete'" in cur.calls[-1][0]
