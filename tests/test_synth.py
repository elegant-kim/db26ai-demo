"""① NL2SQL › 합성 데이터 — 순수 함수(DB 없이)와 통합(전용 테이블 PYTEST_SYN_*).

실제 생성(LLM)은 `SYNTH_LIVE=1` 일 때만 돈다.
"""
import json
import os

import pytest

from app import synth

SCHEMA = "APP"


def test_table_names_use_prefix():
    assert synth.table_names() == ("DEMO_SYN_STORE", "DEMO_SYN_VISIT")
    assert synth.table_names(synth.TEST_PREFIX) == ("PYTEST_SYN_STORE", "PYTEST_SYN_VISIT")


def test_ddl_has_keys_check_and_comments():
    ddl = synth.ddl_statements(synth.TEST_PREFIX)
    assert ddl[0].startswith("CREATE TABLE PYTEST_SYN_STORE")
    assert "REFERENCES PYTEST_SYN_STORE (store_id)" in ddl[1]
    assert "CHECK (amount > 0)" in ddl[1]
    assert sum(s.startswith("COMMENT ON") for s in ddl) == 10
    assert "DEMO_SYN_" not in "\n".join(ddl)


def test_object_list_carries_counts_and_prompt():
    objects = synth.object_list(SCHEMA, 3, 7, "  한국어  ")
    assert [(o["name"], o["record_count"], o["user_prompt"]) for o in objects] == [
        ("DEMO_SYN_STORE", 3, "한국어"), ("DEMO_SYN_VISIT", 7, "한국어")]
    assert "user_prompt" not in synth.object_list(SCHEMA, 1, 1, "   ")[0]


def test_display_call_quotes_literals():
    objects = synth.object_list(SCHEMA, 1, 2, "it's")
    text = synth.display_call("P'X", objects, json.dumps({"comments": True}))
    assert "profile_name => 'P''X'" in text
    assert "it''s" in text
    assert ":object_list" not in text and ":params" not in text


def _op(op_id, table, sid=1, kind="SYNTHETIC_DATA"):
    return {"ID": op_id, "TYPE": kind, "SID": sid, "STATUS_TABLE": table}


def test_owned_operations_picks_only_this_run():
    ours = synth.table_names()
    ops = [
        _op(1, "SYNTHETIC_DATA$1_STATUS"),            # 실행 전부터 있던 것
        _op(2, "SYNTHETIC_DATA$2_STATUS"),            # 이 실행
        _op(3, "SYNTHETIC_DATA$3_STATUS"),            # 같은 때 남의 테이블
        _op(4, "SYNTHETIC_DATA$4_STATUS", sid=9),     # 줄이 없고 다른 세션
        _op(5, "SYNTHETIC_DATA$5_STATUS", sid=7),     # 줄이 없고 생성 세션
        _op(6, None, sid=7, kind="COPY"),             # 다른 종류
    ]
    targets = {
        "SYNTHETIC_DATA$1_STATUS": ['"APP"."DEMO_SYN_STORE"'],
        "SYNTHETIC_DATA$2_STATUS": ['"APP"."DEMO_SYN_STORE"', '"APP"."DEMO_SYN_VISIT"'],
        "SYNTHETIC_DATA$3_STATUS": ['"APP"."DEMO_SYN_STORE"', '"APP"."ORDERS"'],
    }
    assert [o["ID"] for o in synth.owned_operations({1}, ops, targets, ours, sid=7)] == [2, 5]


# ── 통합 ──────────────────────────────────────────────────────

def _events(text: str) -> list[tuple[str, dict]]:
    out = []
    for block in text.split("\n\n"):
        lines = block.split("\n")
        if len(lines) >= 2 and lines[0].startswith("event: "):
            out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


@pytest.mark.integration
class TestSynthApi:
    def test_meta(self, client):
        body = client.get("/api/nl2sql/synth/meta").json()
        assert body["success"] and body["limits"]["rows"] == {"parent": 20, "child": 50}
        assert body["ddl"][0].startswith("CREATE TABLE DEMO_SYN_STORE")

    @pytest.mark.parametrize("patch", [{"rows_parent": 0}, {"rows_parent": 21}, {"rows_child": 51}, {"user_prompt": "가" * 301}])
    def test_out_of_range_is_422(self, client, patch):
        r = client.post("/api/nl2sql/synth/run", json={"profile_name": "OCI_SH_GPTOSS", "test": True, **patch})
        assert r.status_code == 422 and r.json()["success"] is False

    def test_unknown_profile_is_400(self, client):
        r = client.post("/api/nl2sql/synth/run", json={"profile_name": "NO_SUCH_PROFILE", "test": True})
        assert r.status_code == 400 and r.json()["success"] is False

    @pytest.mark.skipif(os.getenv("SYNTH_LIVE") != "1", reason="SYNTH_LIVE=1 일 때만 (LLM 호출)")
    def test_live_run_cleans_up(self, client):
        r = client.post("/api/nl2sql/synth/run", json={"profile_name": os.getenv("SYNTH_PROFILE", "OCI_SH_GPTOSS"),
                                                       "rows_parent": 3, "rows_child": 6, "test": True})
        events = _events(r.text)
        name, done = events[-1]
        assert name == "done", events[-1]
        summary = done["summary"]
        assert summary["generated"] and summary["parent_rows"] > 0 and summary["child_rows"] > 0
        assert summary["orphans"] == 0 and summary["violations"] == 0
        assert done["steps"][-1]["kind"] == "cleanup" and done["steps"][-1]["success"]
        sql = ("SELECT object_name FROM user_objects WHERE object_name LIKE 'PYTEST\\_SYN%' ESCAPE '\\' "
               "OR object_name LIKE 'SYNTHETIC%'")
        left = client.post("/api/execute-sql", json={"sql": sql}).json()
        assert left["success"] and left["data"] == [], left
