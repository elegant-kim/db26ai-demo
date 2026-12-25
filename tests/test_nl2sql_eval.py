"""NL2SQL 정확도 측정 — DB · LLM 없이(가짜 작업자)."""
import asyncio
from datetime import datetime
from decimal import Decimal

import pytest

from app import nl2sql_eval as ev


def rows(cols, *data):
    return [f"c{i}" for i in range(cols)], list(data)


class TestCompare:
    def test_행의_차례와_열의_차례는_보지_않는다(self):
        t = rows(2, ("A", 1), ("B", 2))
        assert ev.compare_rows(t, rows(2, (2, "B"), (1, "A"))) == "match"

    def test_정수와_소수_표기와_NULL_과_공백(self):
        assert ev.compare_rows(rows(2, (1, None)), rows(2, (1.0, ""))) == "match"
        assert ev.compare_rows(rows(1, ("A  ",)), rows(1, ("A",))) == "match"
        assert ev.compare_rows(rows(1, (datetime(2001, 1, 2),)), rows(1, ("2001-01-02",))) == "match"

    def test_반올림만_다른_답은_같다(self):
        t = rows(2, ("A", 28136461.98), ("B", 12.3456789))
        assert ev.compare_rows(t, rows(2, ("A", 28136462), ("B", 12.35))) == "match"
        assert ev.compare_rows(rows(1, (Decimal("0.1234567"),)), rows(1, (0.1234567000001,))) == "match"

    def test_다른_값은_다르다(self):
        assert ev.compare_rows(rows(1, (55500,)), rows(1, (55501,))) == "mismatch"
        assert ev.compare_rows(rows(1, (1234567,)), rows(1, (1234568,))) == "mismatch"      # 정수는 6자리로 줄이지 않는다
        assert ev.compare_rows(rows(1, (12.3456,)), rows(1, (12,))) == "mismatch"
        assert ev.compare_rows(rows(1, (12.3456,)), rows(1, (12.4,))) == "mismatch"

    def test_중복_행의_수까지_같아야_한다(self):
        assert ev.compare_rows(rows(1, ("A",), ("A",), ("B",)), rows(1, ("A",), ("B",), ("B",))) == "mismatch"

    def test_줄_수만_같은_오답_과_짝이_엇갈린_오답(self):
        t = rows(2, ("A", 1), ("B", 2))
        assert ev.compare_rows(t, rows(2, ("A", 2), ("B", 1))) == "mismatch"
        assert ev.compare_rows(t, rows(2, ("C", 1), ("D", 2))) == "mismatch"

    def test_열이_더_있는_답과_모자란_답(self):
        t = rows(2, ("A", 10), ("B", 20))
        assert ev.compare_rows(t, rows(3, (1, "A", 10), (2, "B", 20))) == "match_subset_cols"
        assert ev.compare_rows(t, rows(1, ("A",), ("B",))) == "mismatch"

    def test_빈_결과끼리(self):
        assert ev.compare_rows(rows(2), rows(2)) == "match"
        assert ev.compare_rows(rows(1), rows(1, (0,))) == "mismatch"


class TestCheck:
    def test_한도(self):
        item = [{"question": "q", "sql": "select 1 from dual"}]
        assert ev.check_request(item, ["P"], 3) == ""
        assert ev.check_request([], ["P"], 3)
        assert ev.check_request(item * 51, ["P"], 1)
        assert ev.check_request(item, ["A", "B", "C", "D"], 1)
        assert ev.check_request(item, ["P"], 6) and ev.check_request(item, ["P"], 0)
        assert ev.check_request(item * 50, ["A", "B"], 4)           # 400회
        assert ev.check_request([{"question": "q", "sql": " "}], ["P"], 1)

    def test_문장_거름(self):
        kind = lambda s: ev.classify_sql(s)[0]                       # noqa: E731
        assert kind("SELECT 1 FROM dual") == "ok"
        assert kind("with a as (select 1 x from dual) select * from a") == "ok"
        assert kind('(SELECT "a;b" FROM t) UNION SELECT \'delete;\' FROM dual') == "ok"
        for sql in ("DELETE FROM t", "DROP TABLE t", "SELECT 1 FROM dual; DELETE FROM t", "SELECT * FROM t FOR UPDATE",
                    "SELECT UTL_HTTP.REQUEST('x') FROM dual", "SELECT * FROM t@remote"):
            assert kind(sql) == "blocked", sql
        assert kind("Sorry, unfortunately a valid SELECT statement could not be generated") == "none"
        assert kind("") == "none"


class Fake:
    """질문마다 정해 둔 문장을 돌려주고, 실행은 문장별 결과를 준다."""
    ran: list = []

    def __init__(self):
        self.n = 0

    async def generate(self, profile, question):
        if question == "생성실패":
            return {"error": "ORA-20000: no", "elapsed_ms": 5}
        sql = {"맞음": "SELECT ok FROM t", "틀림": "SELECT bad FROM t", "지움": "DELETE FROM t", "말": "Sorry"}[question]
        return {"sql": sql, "elapsed_ms": 10 if profile == "A" else 30, "model": "m-" + profile}

    async def execute(self, sql):
        Fake.ran.append(sql)
        if "boom" in sql:
            raise RuntimeError("ORA-00942: table or view does not exist\nhelp")
        return ["X"], [(2,)] if "bad" in sql else [(1,)], False

    async def close(self):
        pass


class TestRun:
    def test_집계와_정답_SQL_오류와_DML_차단(self):
        Fake.ran = []
        items = [{"question": q, "sql": "SELECT truth FROM t"} for q in ("맞음", "틀림", "지움", "말", "생성실패")]
        items.append({"question": "맞음", "sql": "SELECT boom FROM t"})
        events = []

        async def emit(data, name="step"):
            events.append((name, data))

        done = asyncio.run(ev.run_eval(items, ["A", "B"], 2, emit, Fake))
        assert done["calls"] == 5 * 2 * 2 == sum(1 for n, _ in events if n == "step")
        assert events[0][0] == "start" and events[0][1]["total"] == 20
        a = done["profiles"][0]
        assert (a["correct"], a["total"], a["mismatch"], a["exec_error"], a["gen_error"]) == (2, 10, 2, 2, 4)
        assert a["model"] == "m-A" and a["gen_ms_median"] == 10
        assert len(done["questions"]) == 6 and "ORA-00942" in done["questions"][5]["truth_error"]
        cell = done["questions"][1]["by_profile"]["B"]
        assert cell["verdicts"] == ["mismatch", "mismatch"] and cell["sqls"][0]["count"] == 2
        assert cell["first_wrong"]["got_sample"]["rows"] == [[2]] and cell["first_wrong"]["truth_sample"]["rows"] == [[1]]
        assert not any("DELETE" in s for s in Fake.ran)

    def test_취소하면_남은_호출을_하지_않는다(self):
        calls = []

        class Slow(Fake):
            async def generate(self, profile, question):
                calls.append(1)
                await asyncio.sleep(0.05)
                return await super().generate(profile, question)

        async def emit(data, name="step"):
            pass

        async def main():
            task = asyncio.create_task(ev.run_eval([{"question": "맞음", "sql": "SELECT truth FROM t"}] * 10, ["A"], 3, emit, Slow))
            await asyncio.sleep(0.07)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            n = len(calls)
            await asyncio.sleep(0.2)
            return n

        n = asyncio.run(main())
        assert n == len(calls) <= 6


class TestProfiles:
    def test_측정용_프로필은_ANNO_에서_하나씩만_다르다(self):
        names = [n for n, _, _ in ev.eval_profiles()]
        assert len(names) == len(set(names)) == 11 and all(n.startswith("EVAL_SH_") for n in names)
        assert {v for _, m, v in ev.eval_profiles() if m == "LLAMA"} == {"BASE", "ANNO", "FEW", "SEM"}
        for v in ("SEM", "CASE", "NOCONS", "AUTO"):
            cfg = ev.EVAL_VARIANTS[v]
            assert cfg["annotations"] and not cfg.get("fewshot") and len(cfg["attrs"]) == 1

    def test_설정_값(self):
        d = ev.describe_profile("EVAL_SH_GPT_FEW", {"model": "m", "annotations": "true", "constraints": "true"}, 8)
        assert d == {"name": "EVAL_SH_GPT_FEW", "model": "m", "annotations": True, "comments": False, "fewshot": 8, "extra": [], "eval": True}
        d = ev.describe_profile("OCI_SH_PROFILE", {}, None)
        assert d["annotations"] is False and d["fewshot"] is None and d["eval"] is False and d["extra"] == []

    def test_다른_속성은_값으로_적는다(self):
        attrs = {"constraints": "true", "semantic_source": '["EVAL_SH_GLOSSARY_SRC"]'}
        assert ev.extra_settings("EVAL_SH_GPT_SEM", attrs) == ["Semantic Context EVAL_SH_GLOSSARY_SRC"]
        assert ev.extra_settings("EVAL_SH_GPT_NOCONS", {"constraints": "false"}) == ["constraints false"]
        assert ev.extra_settings("EVAL_SH_GPT_CASE", {"constraints": "true", "case_sensitive_values": "true"}) == ["case_sensitive_values true"]
        assert ev.extra_settings("EVAL_SH_GPT_AUTO", {"constraints": "true", "object_list_mode": "automated"}) == ["object_list_mode automated"]

    def test_용어집에_세트의_질문과_정답_SQL_이_그대로_들어_있지_않다(self):
        text = " ".join(g["term"] + " " + g["definition"] for g in ev.GLOSSARY)
        assert not [x for x in ev.SAMPLE_SET if x["question"] in text or x["sql"] in text]

    def test_Few_shot_예시와_측정_세트는_겹치지_않는다(self):
        def key(s):
            return "".join(s.split()).rstrip("?.")

        asked = {key(x["question"]) for x in ev.SAMPLE_SET}
        given = [key(x["question"]) for x in ev.FEWSHOT_EXAMPLES]
        assert not asked & set(given) and len(set(given)) == len(given) and 6 <= len(given) <= 10
        assert not {key(x["sql"]) for x in ev.SAMPLE_SET} & {key(x["sql"]) for x in ev.FEWSHOT_EXAMPLES}

    def test_세트의_문장은_실행을_허용하는_SELECT(self):
        assert 12 <= len(ev.SAMPLE_SET) <= 14
        assert all(ev.classify_sql(x["sql"])[0] == "ok" for x in ev.SAMPLE_SET + ev.FEWSHOT_EXAMPLES)


@pytest.mark.integration
def test_표본의_정답_SQL_과_예시_SQL_이_실행된다(client):
    for x in ev.SAMPLE_SET + ev.FEWSHOT_EXAMPLES:
        d = client.post("/api/execute-sql", json={"sql": x["sql"]}).json()
        assert d.get("success"), (x["question"], d.get("error"))


@pytest.mark.integration
def test_meta_의_프로필_설정과_머리의_목록(client):
    meta = client.get("/api/nl2sql/eval/meta").json()
    listed = [p["profile_name"] for p in client.get("/api/profiles").json()["profiles"]]
    assert not [n for n in listed if n.startswith("EVAL_")]
    assert all({"name", "model", "annotations", "comments", "fewshot", "extra", "eval"} == set(p) for p in meta["profiles"])
