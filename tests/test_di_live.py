"""문서 변경 영향도 분석 — 화면이 부르는 것들: 생성된 SQL 의 검사와 실행(`di_nlsql`), 질의 분석과 온톨로지 방식의 답(`di_ask`), 실행한 쿼리의 기록(`di_evidence`),
문서와 조항의 상세(`di_docs`), 정답 대조(`di_scenario`), 화면에 보일 SPARQL(`di_queries.pretty`). DB 도 LLM 도 없이.

지키는 것: ① LLM 이 만든 SQL 은 두 테이블을 읽는 SELECT 한 문장만, 읽기 전용으로 실행한다 ② 질문의 종류와 개정 조항을 가리는 규칙 ③ 온톨로지 방식의 답은 분석 결과의
값 그대로다 ④ 화면에 보이는 쿼리는 고른 개정 조항의 판정에 쓰인 것이고 리턴 결과는 그 조항의 행이다 ⑤ 개정 후 기준 수치의 질의와 개정안의 셈이 같다 ⑥ 화면의 글에
내부 이름(d:…)이 새지 않는다 ⑦ 개정안과 보고서는 화면에 있는 분석의 개정과 그래프를 따른다.
"""
from __future__ import annotations

import ast
import asyncio
import contextlib
import dataclasses
import json
import re
from functools import cache
from pathlib import Path
from types import SimpleNamespace

import di_infer as I
import di_trip
import pytest

from app import di_advice as V
from app import di_ask as K
from app import di_compare as C
from app import di_docs as X
from app import di_evidence as D
from app import di_extract as XT
from app import di_impact as E
from app import di_live as L
from app import di_nlsql as N
from app import di_onto as O
from app import di_queries as Q
from app import di_report as W
from app import di_scenario as J
from app.di_book import Proof, Req
from app.di_manuscript import Corpus

ROOT = Path(__file__).resolve().parent.parent
IRI = lambda name: f"<{O.DATA_NS_BASE}x/{name}>"      # noqa: E731


@cache
def material(which: str = "sample"):
    """(분석 결과, 질의의 답 — 화면에 보일 둘까지, 조항, 개정 조항들, 질의의 기록)."""
    c = Corpus.load(str(ROOT / "sql" / "seed" / "doc_impact_sample")) if which == "sample" else di_trip.corpus()
    g, b = I.Graph(c.facts(which)), I.book(c) if which == "sample" else di_trip.material()[1]
    a = g.answers(E.NEEDS)
    a.rows[D.SCOPE], a.rows[D.AFTER] = g.rows("impact"), g.rows("value_after")
    r = E.analyze(a, b)
    asked = [Q.Query(D.SCOPE, "", "영향 범위", Q.QUERIES["impact"].sparql, how="…"), Q.value_after(IRI("c1"), key=D.AFTER), *(Q.QUERIES[k] for k in E.NEEDS)]
    ran = [{"key": q.key, "answer": q.answer, "title": q.title, "how": q.how, "sparql": q.sparql, "sql": "SELECT …", "count": len(a.rows[q.key]), "elapsed_ms": 7} for q in asked]
    return r, a, b, C.cards(r.changes, b), ran


@cache
def EXTRACTED():      # noqa: N802
    c = Corpus.load(str(ROOT / "sql" / "seed" / "doc_impact_sample"))
    return list(XT.extract_space(XT.xdocs_of(c), roles=XT.names_of(c.roles), scopes=XT.names_of(c.scopes))[0].values())


def card(node: str, which: str = "sample") -> C.Card:
    return next(c for c in material(which)[3] if c.node == f"d:{node}")


def leaks(text: str) -> list[str]:
    return re.findall(r"d:[A-Z]\w+", text)


# ── ① 생성된 SQL ─────────────────────────────────────────────────────────────
OWNER = "DEMO26AI"
GOOD = "SELECT c.CLAUSE_ID, d.TITLE FROM \"DEMO26AI\".\"DI_CLAUSE\" c JOIN DI_DOC d ON d.DOC_ID = c.DOC_ID WHERE d.INTERNAL = 1 AND UPPER(c.BODY) LIKE UPPER('%영업일%')"


class TestGeneratedSql:
    @pytest.mark.parametrize("text", [f"```sql\n{GOOD};\n```", f"  {GOOD} ; ", GOOD])
    def test_only_the_statement_is_taken(self, text):
        assert N.tidy(text) == GOOD

    @pytest.mark.parametrize("sql", [
        GOOD, "WITH hit AS (SELECT CLAUSE_ID FROM DI_CLAUSE WHERE DBMS_LOB.INSTR(BODY, '심사') > 0) SELECT CLAUSE_ID FROM hit",
        "SELECT CLAUSE_ID FROM DI_CLAUSE WHERE BODY LIKE '%DROP; DELETE%' OR TITLE LIKE '%O''Reilly%'",
        "SELECT CLAUSE_ID FROM DI_CLAUSE WHERE DOC_ID IN (SELECT DOC_ID FROM DI_DOC WHERE SPACE_KEY = 'own')",
        "SELECT EXTRACT(YEAR FROM SYSDATE) AS Y, CLAUSE_ID FROM DI_CLAUSE", "SELECT TRIM(LEADING '0' FROM TITLE) AS Y, CLAUSE_ID FROM DI_CLAUSE",
        "SELECT CLAUSE_ID FROM DEMO26AI.DI_CLAUSE c, demo26ai.di_doc d WHERE c.DOC_ID = d.DOC_ID (+) ORDER BY c.SEQ OFFSET 5 ROWS FETCH NEXT 10 ROWS ONLY",
        "WITH a (n) AS (SELECT CLAUSE_ID FROM DI_CLAUSE), b AS (SELECT n FROM a) SELECT n AS CLAUSE_ID FROM b JOIN a USING (n)",
        "SELECT CLAUSE_ID, COUNT(*) OVER (PARTITION BY DOC_ID) FROM (DI_CLAUSE INNER JOIN DI_DOC USING (DOC_ID)) WHERE TITLE IS NOT DISTINCT FROM '가'",
        "SELECT c.CLAUSE_ID AS \"조항 번호\", d.TITLE AS \"문서's\" FROM DI_CLAUSE c JOIN DI_DOC d ON d.DOC_ID = c.DOC_ID -- 내규만",
        "SELECT CLAUSE_ID FROM DI_CLAUSE WHERE TITLE = '가' EXCEPT SELECT CLAUSE_ID FROM DI_CLAUSE WHERE TITLE = '나'"])
    def test_reading_the_two_tables_is_allowed(self, sql):
        assert N.check(sql, OWNER) == ""

    @pytest.mark.parametrize("sql, why", [
        ("", "SELECT 문이 아닙니다"), ("죄송합니다. 만들 수 없습니다", "SELECT 문이 아닙니다"), ("DELETE FROM DI_CLAUSE", "SELECT 문이 아닙니다"), (f"{GOOD}; DROP TABLE DI_DOC", "문장이 둘 이상"),
        ("SELECT CLAUSE_ID FROM DI_CLAUSE FOR UPDATE", "허용하지 않는 구문"), ("WITH FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; SELECT f FROM DI_DOC", "문장이 둘 이상"),
        ("SELECT CLAUSE_ID FROM DI_CLAUSE WHERE (TITLE = '가'", "괄호가 맞지 않습니다"), ("SELECT CLAUSE_ID FROM DI_CLAUSE WHERE TITLE LIKE '%가", "허용하지 않는 구문입니다: '"),
        # 다른 테이블 — FROM 절을 어떻게 적든
        ("SELECT * FROM USER_TABLES", "허용하지 않는 테이블입니다: USER_TABLES"), ("SELECT CLAUSE_ID FROM V$SQL", "V$SQL"), ("SELECT CLAUSE_ID FROM/**/USER_TABLES", "USER_TABLES"),
        ("SELECT CLAUSE_ID FROM DI_CLAUSE JOIN SYS.USER$ u ON 1 = 1", "SYS.USER$"), ("SELECT CLAUSE_ID FROM OTHER.DI_CLAUSE", "OTHER.DI_CLAUSE"),
        ("SELECT c.CLAUSE_ID, u.TEXT FROM DI_CLAUSE c, USER_SOURCE u", "허용하지 않는 테이블입니다: USER_SOURCE"), ("SELECT 1 FROM DI_DOC d JOIN DI_CLAUSE c ON c.DOC_ID = d.DOC_ID, ALL_USERS u", "ALL_USERS"),
        ("SELECT 1 FROM DI_CLAUSE JOIN DI_DOC USING (DOC_ID), ALL_USERS u", "ALL_USERS"), ("SELECT CLAUSE_ID FROM DI_CLAUSE c CROSS JOIN /* 주석 */ \"SH\" . \"SALES\" s", "SH.SALES"),
        ("SELECT CLAUSE_ID FROM (SELECT 1 AS CLAUSE_ID FROM DI_DOC, USER_OBJECTS)", "USER_OBJECTS"), ("SELECT 1 FROM (DI_CLAUSE c CROSS JOIN ALL_USERS u)", "ALL_USERS"), ("SELECT 1 FROM (ALL_USERS) u", "ALL_USERS"),
        ("SELECT 1 FROM ((DI_CLAUSE c JOIN DI_DOC d ON d.DOC_ID = c.DOC_ID) JOIN ALL_USERS u ON 1 = 1)", "ALL_USERS"), ("SELECT 1 FROM DI_CLAUSE c, LATERAL (SELECT USERNAME FROM ALL_USERS) x", "ALL_USERS"),
        ("SELECT CLAUSE_ID FROM DI_CLAUSE UNION ALL SELECT USER_ID FROM ALL_USERS", "ALL_USERS"), ("SELECT 1 FROM DI_CLAUSE PARTITION BY (X) RIGHT OUTER JOIN ALL_USERS ON 1 = 1", "ALL_USERS"),
        ("SELECT TRIM(SELECT MAX(USERNAME) FROM ALL_USERS) FROM DI_CLAUSE", "ALL_USERS"), ("SELECT 1 FROM DI_CLAUSE WHERE TITLE IS DISTINCT FROM (SELECT MAX(USERNAME) FROM ALL_USERS)", "ALL_USERS"),
        # 이름과 글로 감춘 것
        ("SELECT \"WHERE\".CLAUSE_ID FROM DI_CLAUSE \"WHERE\", ALL_USERS u", "ALL_USERS"), ("SELECT 1 FROM DI_CLAUSE MODEL, ALL_USERS u", "MODEL"), ("SELECT 1 FROM DI_CLAUSE FETCH, ALL_USERS u", "FETCH"),
        ("SELECT 1 FROM DI_CLAUSE OFFSET, ALL_USERS u", "OFFSET"), ("SELECT 1 FROM DI_CLAUSE EXCEPT, ALL_USERS u", "EXCEPT"),
        ("SELECT TITLE AS \"a'\", (SELECT MAX(USERNAME) FROM ALL_USERS) AS \"b'\" FROM DI_CLAUSE", "ALL_USERS"), ("SELECT TITLE AS \"/*\", (SELECT 1 FROM ALL_USERS) AS \"*/\" FROM DI_CLAUSE", "ALL_USERS"),
        ("SELECT q'X'X' AS a, (SELECT 1 FROM ALL_USERS) AS b, 'z' FROM DI_CLAUSE", "Q 따옴표"), ("SELECT CLAUSE_ID FROM DI_CLAUSE WHERE BODY LIKE q'[it's]' OR 1 = 1", "Q 따옴표"),
        ("WITH sales AS (SELECT * FROM sh.sales) SELECT 1 FROM sales", "SH.SALES"), ("SELECT (SELECT 1 FROM ALL_USERS) FROM DI_CLAUSE WHERE EXISTS (WITH ALL_USERS AS (SELECT 1 n FROM DUAL) SELECT n FROM ALL_USERS)", "ALL_USERS"),
        ("SELECT CLAUSE_ID FROM DI_CLAUSE@OTHER_DB", "허용하지 않는 구문입니다: @"),
        # 함수 — 허용 목록에 없는 것은 모두
        ("SELECT DBMS_CLOUD_AI.GENERATE('x') FROM DI_CLAUSE", "허용하지 않는 함수입니다: DBMS_CLOUD_AI.GENERATE"), ("SELECT HTTPURITYPE('http://x').getclob() FROM DI_CLAUSE", "HTTPURITYPE"),
        ("SELECT APEX_WEB_SERVICE.MAKE_REST_REQUEST('http://x') FROM DI_CLAUSE", "APEX_WEB_SERVICE"), ("SELECT MY_FUNC(BODY) FROM DI_CLAUSE", "MY_FUNC"), ("SELECT CLAUSE_ID, SOME_PKG.SOME_FUNC AS x FROM DI_CLAUSE", "허용하지 않는 이름입니다: SOME_PKG"),
        ("SELECT CLAUSE_ID FROM TABLE(F())", "허용하지 않는"), ("SELECT 1 FROM GRAPH_TABLE(g MATCH (a) COLUMNS (a.name AS n))", "GRAPH_TABLE"), ("SELECT XMLTYPE(BFILENAME('D', 'a.xml'), 873) FROM DUAL", "XMLTYPE")])
    def test_anything_else_is_refused(self, sql, why):
        assert why in N.check(sql, OWNER)

    def test_search_words_and_what_they_matched(self):
        words = N.terms("… WHERE BODY LIKE '%3영업일%' OR TITLE LIKE '%심사%신청%' OR UPPER(BODY) LIKE UPPER('%SNS%') OR BODY LIKE '%3영업일%' OR BODY LIKE '%O''R%'")
        assert words == ["3영업일", "심사%신청", "SNS", "O'R"]
        assert N.matched("협회에 심사를 신청한다. sns 광고", words) == ["심사%신청", "SNS"]

    @staticmethod
    def _run(sql=GOOD, columns=("CLAUSE_ID", "TITLE"), rows=((1, "가"), (2, "나"), (None, "다")), error=None):
        said = []

        class Cursor:
            description = [(c,) for c in columns]

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

            async def execute(self, text, binds=None, **kw):
                said.append(text)
                if error and text == sql:
                    raise error

            async def fetchmany(self, n):
                return list(rows)[:n]

            def __getattr__(self, name):
                return None

        class Conn:
            def cursor(self):
                return Cursor()

            async def rollback(self):
                said.append("ROLLBACK")

        @contextlib.asynccontextmanager
        async def borrow():
            yield Conn()

        tool = N.NlSql("own", "DEMO26AI", None, borrow, {1: "d:G_a1"})
        try:
            return asyncio.run(tool.run(sql)), said
        except N.SqlError as e:
            return str(e), said

    def test_it_runs_read_only_and_every_row_finds_its_provision(self):
        got, said = self._run()
        assert said[0] == "SET TRANSACTION READ ONLY" and said[-1] == "ROLLBACK" and said[1] == GOOD
        assert got.nodes == ["d:G_a1", "", ""] and got.columns == ["CLAUSE_ID", "TITLE"] and not got.more      # 모르는 번호는 빈칸
        many, _ = self._run(rows=[(1, "가")] * (N.FETCH + 5))
        assert len(many.rows) == N.FETCH and many.more

    def test_what_cannot_be_used_is_an_error(self):
        assert "CLAUSE_ID 컬럼이 없습니다" in self._run(columns=("TITLE", "BODY"))[0]
        said, ran = self._run(error=RuntimeError("ORA-00904: \"X\": invalid identifier\n자세한 것"))
        assert said == 'ORA-00904: "X": invalid identifier' and ran[-1] == "ROLLBACK"
        assert self._run(sql="DELETE FROM DI_DOC")[1] == []                                          # 검사에 걸린 문장은 접속도 빌리지 않는다


# ── ② 질의 분석 ──────────────────────────────────────────────────────────────
class TestAsk:
    NAMES = {"R1": "XB_a2-1", "R2": "XB_a2-8b2", "R3": "XB_a2-10", "R4": "XS_a30"}

    def _settle(self, question, kind, articles):
        got = K.settle(question, kind, articles, {k: card(n) for k, n in self.NAMES.items()})
        return got[0], [n[2:] for n in got[1]]

    @pytest.mark.parametrize("question, kind, articles, want", [
        ("심사 기한이 늘었다는데 어디를 고쳐야 해?", "fix", ["R3"], ("fix", ["XB_a2-10"])),
        ("새 의무가 우리 내규에 있나?", "gap", ["[r2]"], ("gap", ["XB_a2-8b2"])),
        ("새 의무가 다 반영돼 있나?", "gap", ["all"], ("gap", ["XB_a2-1", "XB_a2-8b2", "XB_a2-10", "XS_a30"])),
        ("번호가 밀려 잘못 인용한 곳은?", "number", [], ("number", ["XS_a30"])),                                # 번호가 바뀐 조항은 규칙이 안다
        ("이사회에 올릴 것은?", "order", ["R1"], ("order", ["XB_a2-1", "XB_a2-8b2", "XB_a2-10", "XS_a30"])),
        ("내부 승인만 받던 광고는 어떻게 되나?", "order", ["R1"], ("fix", ["XB_a2-1"])),                       # 업무의 승인을 물은 것이다
        ("우리 규정끼리 값이 다른 곳은?", "conflict", ["R3"], ("conflict", ["XB_a2-1", "XB_a2-8b2", "XB_a2-10", "XS_a30"])),
        ("휴가 규정도 바꿔야 하나?", "fix", [], ("none", [])), ("뭐라도", "모르는 종류", ["R9", "R1"], ("fix", ["XB_a2-1"]))])
    def test_what_is_asked_about(self, question, kind, articles, want):
        assert self._settle(question, kind, articles) == want

    def test_two_questions_are_asked_apart(self):
        asked = []

        async def ask(prompts, effort):
            asked.extend(prompts)
            return ['{"kind": "fix"}', '```json\n{"articles": ["R3"]}\n```']
        cards = [card(n) for n in self.NAMES.values()]
        got = asyncio.run(K.understand("심사 기한이 늘었나?", cards, ask))
        assert (got.kind, got.cards, got.error) == ("fix", ["d:XB_a2-10"], "") and got.view()["kind_label"] == "개정 대상"
        assert len(asked) == 2 and cards[0].text not in asked[0] and cards[0].text in asked[1]        # 종류를 물을 때는 외부 조항을 보이지 않는다

    def test_no_answer_is_an_error(self):
        async def ask(prompts, effort):
            return [RuntimeError("DPY-4024: 시간"), '{"articles": ["R1"]}']
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask))
        assert got.error.startswith("DPY-4024") and not got.cards

    @pytest.mark.parametrize("bad", ["", "잘 모르겠습니다", '["R1"]', "{}", '{"articles": "R1"}', '{"articles": null}'])
    def test_an_answer_that_cannot_be_read_is_not_none(self, bad):
        """2026-12-24: 모양이 틀린 답을 「관련 개정 없음」 으로 읽고 있었다. 한 번 더 묻고, 그래도 읽지 못하면 오류다."""
        turns = []

        def ask_with(*second):
            async def ask(prompts, effort):
                turns.append(len(prompts))
                return ['{"kind": "fix"}', bad] if len(turns) == 1 else list(second)
            return ask
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask_with('{"articles": ["R1"]}')))
        assert (got.kind, got.cards, got.error, turns) == ("fix", ["d:XB_a2-1"], "", [2, 1])              # 읽은 것은 다시 묻지 않는다
        turns.clear()
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask_with(bad)))
        assert "해석하지 못했습니다" in got.error and got.kind != "none" and turns == [2, 1]


# ── ③ 온톨로지 방식의 답 ─────────────────────────────────────────────────────
class TestAnswer:
    @staticmethod
    def _say(kind, nodes, which="sample"):
        r, a, b, cards, _ = material(which)
        mine = [c for c in cards if c.node[2:] in nodes] if nodes else cards
        return K.compose(kind, mine, [C.ontology(c, r, b) for c in mine], r, b, a.rows[D.AFTER])

    def test_the_new_deadline_is_calculated_from_the_facts(self):
        """5영업일 = 협회 3 + 내부 검토 2 였다 — 협회가 7이 되면 9. 개정안의 셈(`di_advice`)과 같은 값이어야 한다."""
        said, table = self._say("fix", ["T_a6"], "trip")
        assert "「출장 관리 지침」 제4조제1항" in said and "현행 5영업일 → 개정 후 9영업일(외부 기준 7영업일 + 동일 조의 기한 2영업일)" in said and not leaks(said)
        got = {r[0]["n"]: (r[2]["t"], r[3]["t"]) for r in table["rows"]}
        r, a, b, _, _ = material("trip")
        drafted = {x.unit: x.new for v in asyncio.run(V.write(r, a, b, di_trip.material()[2], None)).by_node.values() for x in v.rows}
        assert got["d:G_a4_p1"] == ("5영업일", "9영업일") and got["d:M_n3-2"] == ("3영업일", "7영업일")
        assert all(new in drafted[unit] for unit, (_, new) in got.items() if unit in drafted) and {"d:G_a4_p1", "d:M_n3-1", "d:M_n3-2"} <= set(drafted) & set(got)

    def test_each_kind_of_question(self):
        r, *_ = material()
        said, table = self._say("order", [])
        assert len(table["rows"]) == len(r.phases) and "이사회 승인" in said and table["columns"][1] == "승인권자"
        said, table = self._say("conflict", [])
        assert len(table["rows"]) == len(r.conflicts) == 2 and "조항은 1건" in said and table["rows"][0][4]["t"] == "기준 미달"      # 한 조항이 상위 조항 둘과 다르다
        said, table = self._say("number", ["XS_a30"])
        assert {x[0]["n"][2:] for x in table["rows"]} == {"M01_n20", "R01_a52_i2"} and all(x[1]["t"] != x[2]["t"] for x in table["rows"])
        said, table = self._say("gap", ["XB_a2-8b2"])
        assert "미반영" in said and [x[1]["t"] for x in table["rows"]].count("미반영") == sum(g.unit.startswith("d:XB_a2-8b2") for g in r.gaps)
        for kind in ("order", "conflict", "number", "gap", "fix"):
            said, table = self._say(kind, [])
            assert said and not leaks(said) and not leaks(json.dumps([[c["t"] for c in x] for x in table["rows"]], ensure_ascii=False))
            assert all(len(x) == len(table["columns"]) for x in table["rows"])

    def test_duties_are_counted_not_the_clauses_that_carry_them(self):
        """2026-12-24: 의무 하나를 내규 두 조가 정해 둔 것을 「5건 중 3건 반영」 이라고 세고 있었다(의무는 4건, 반영은 2건)."""
        duty = lambda of, ok, at: (of, ok, [{"t": f"의무 {of}", "n": ""}, {"t": "반영" if ok else "미반영"}, {"t": at, "n": ""}, {"t": ""}])      # noqa: E731
        kept, gone = [duty("가", True, "제16조"), duty("가", True, "제17조"), duty("나", True, "제15조")], [duty("다", False, "제15조"), duty("라", False, "제18조")]
        assert K._said_duties([*kept, *gone]) == "신설 의무 4건 중 2건은 내규에 반영되어 있고 2건(의무 다, 의무 라)은 미반영입니다. 반영 위치 1순위는 제15조, 제18조입니다."
        assert K._said_duties(kept) == "신설 의무 2건(의무 가, 의무 나)은 내규에 모두 반영되어 있습니다."
        assert K._said_duties(gone[:1]) == "신설 의무 1건(의무 다)은 미반영입니다. 반영 위치 1순위는 제15조입니다."
        assert "(" not in K._said_duties([duty(x, False, "") for x in "가나다라"])

    def test_without_numbers_the_answer_says_which_duty_is_new(self):
        """숫자가 없는 개정을 물으면 건수만 말하고 있었다."""
        r, a, b, cards, _ = material()
        gaps = {g.change for g in r.gaps}
        c = next(c for c in cards if gaps & set(c.changes) and not any(x[0] in c.changes for x in a.rows[D.AFTER]))
        said, table = self._say("fix", [c.node[2:]])
        assert "개정 대상은" in said and "미반영입니다" in said and table["columns"][0] == "신설 의무"
        assert self._say("gap", [c.node[2:]])[0].startswith("신설 의무")

    def test_the_stricter_value_wins_where_two_paths_meet(self):
        """한 조항에 두 길로 닿으면 엄격한 값 하나 — 「이하」 인 요건은 작은 쪽이 엄격하다."""
        reqs = {q.node: q for q in (Req("d:A_q1", "d:A", value=30, direction="AtLeast"), Req("d:B_q1", "d:B", value=30, direction="AtMost"))}
        after = [("c", unit, "30", "", "", "", value, "Percent") for unit in ("d:A", "d:B") for value in ("20", "25")]
        assert [(r[1], r[6]) for r in K._outermost([*after, ("x", "d:A", "30", "", "", "", "99", "Percent")], {"c"}, SimpleNamespace(reqs=reqs))] == [("d:A", "25"), ("d:B", "20")]

    def test_nothing_to_change_is_said(self):
        r, _, b, _, _ = material()
        assert K.compose("fix", [], [], r, b) == ("이 개정에 따라 개정하거나 확인할 내규 조항이 없습니다.", None)


# ── ④ 실행한 쿼리 ────────────────────────────────────────────────────────────
class TestEvidence:
    def test_the_queries_that_decided_this_article(self):
        r, a, b, cards, ran = material()
        for c in cards:
            mine = set(c.changes)
            kinds = {f.kind for i in r.items for f in i.findings if mine & set(f.changes)}
            got = D.queries(ran, a.rows, r, mine, b)
            keys = [q["key"] for q in got]
            assert keys[0] == D.SCOPE and {D._BY_KIND[k] for k in kinds if k in D._BY_KIND} <= set(keys)
            for q in got:
                assert q["title"] and q["how"] and q["sparql"] and all(len(row) == len(q["columns"]) for row in q["rows"])
                assert bool(q["filter"]) == (len(q["rows"]) != q["count"])        # 「리턴 결과 44건」 아래에 5건만 보이면 까닭을 적는다
                assert not leaks(json.dumps([[x["t"] for x in row] for row in q["rows"]], ensure_ascii=False))
        value = next(q for q in D.queries(ran, a.rows, r, set(card("XB_a2-10").changes), b) if q["key"] == "value_impact")
        assert {row[0]["n"] for row in value["rows"]} == {"d:G03_a7_p1", "d:M02_n12-1"} and {row[-1]["t"] for row in value["rows"]} <= set(E.VERDICTS.values())

    def test_the_scope_query_and_the_analysis_reach_the_same_provisions(self):
        r, a, b, cards, ran = material()
        for c in cards:
            got = next(q for q in D.queries(ran, a.rows, r, set(c.changes), b) if q["key"] == D.SCOPE)
            moved = {x.key for x in r.changes if x.type == "Renumbered"}
            assert {row[0]["n"] for row in got["rows"]} >= {n for k in set(c.changes) - moved for n in r.reach.get(k, {})}

    def test_questions_about_the_whole_revision_add_their_query(self):
        r, a, b, cards, ran = material()
        assert "approvals" in [q["key"] for q in D.queries(ran, a.rows, r, set(cards[0].changes), b, "order")]
        [q] = [q for q in D.queries(ran, a.rows, r, set(cards[0].changes), b, "conflict") if q["key"] == "value_check"]
        assert len(q["rows"]) == len(r.conflicts) and q["count"] > len(q["rows"])

    def test_the_steps(self):
        r, a, b, _, ran = material()
        got = D.steps(ran, a.rows, r, set(card("XB_a2-10").changes), b, gather_ms=2500, analyze_ms=30, workers=4)
        assert [(s["key"], s["label"], s["ms"]) for s in got] == [("graph", "SPARQL 실행", 2500), ("path", "영향 경로 탐색", 30), ("judge", "조치 판정", 0)] and all(s["how"] and s["detail"] for s in got)
        assert len(got[0]["all"]) == len(ran) and "개정 필요 2건" in got[2]["detail"]

    def test_only_what_spreads_is_asked_with_a_path(self):
        r, *_ = material()
        for c in material()[3]:
            mine = [x for x in r.changes if x.key in set(c.changes)]
            got = {q.key: q for q in D.extra(mine, IRI, 9)}
            spread = [x.key for x in mine if x.type != "Renumbered"]
            assert (D.SCOPE in got) == bool(spread) and (D.AFTER in got) == any("ValueChanged" in x.aspects for x in mine)
            if spread:
                assert got[D.SCOPE].depth == 9 and all(IRI(k[2:]) in got[D.SCOPE].sparql for k in spread)

    def test_every_shown_query_has_its_columns(self):
        assert set(D._ORDER) == set(D._COLUMNS) and set(D._BY_KIND.values()) <= set(E.NEEDS) and set(D._BY_KIND) <= set(E.KINDS)
        assert all(q.title and q.how for q in Q.QUERIES.values() if q.answer)


# ── ⑤ 화면에 보일 SPARQL ─────────────────────────────────────────────────────
class TestPretty:
    @pytest.mark.parametrize("sparql", [q.sparql for q in Q.QUERIES.values()] + [Q.value_after(f"{IRI('rev_1_c1')} {IRI('rev_1_c2')}").sparql])
    def test_only_blanks_and_prefixes_change(self, sparql):
        got = Q.pretty(sparql)
        bare = lambda s: "".join(s.split())      # noqa: E731
        assert bare(got) == bare(re.sub(rf"<{re.escape(O.DATA_NS_BASE)}[^/]+/([\w.\-]+)>", r"d:\1", sparql))
        assert max(map(len, got.splitlines())) <= 190


# ── ⑥ 문서와 조항의 상세 ─────────────────────────────────────────────────────
class TestDetails:
    def test_a_document_lists_its_articles(self):
        r, a, b, _, _ = material()
        got = X.document(b, a.edges, r.changes, "XB")
        rows = {x["node"][2:]: x for x in got["articles"]}
        assert got["internal"] is False and rows["XB_a2-10"]["changes"] == ["개정 1"] and rows["XB_a2-10"]["in"] >= 1 and all(x["label"] for x in rows.values())
        assert X.document(b, a.edges, r.changes, "없는 문서") is None

    def test_a_clause_shows_both_texts_and_where_each_relation_comes_from(self):
        r, a, b, _, _ = material()
        got = X.clause(b, a.edges, r.changes, "d:XB_a2-10_p1")
        assert (got["node"], got["focus"]) == ("d:XB_a2-10", "d:XB_a2-10_p1")
        me = next(u for u in got["units"] if u["node"] == "d:XB_a2-10_p1")
        assert "3영업일" in me["text"] and "7영업일" in me["new_text"] and me["changes"] == ["개정"]
        assert got["in"] and all(x["from_name"] and x["basis"] in W.BASIS_NAMES for x in got["in"]) and not any(x["from"] in {u["node"] for u in got["units"]} for x in got["in"])
        mine = X.clause(b, a.edges, r.changes, "d:G03_a7")
        assert mine["owner"] and any(q["follows"] for q in mine["requirements"]) and json.loads(json.dumps(mine, ensure_ascii=False)) == mine
        assert X.clause(b, a.edges, r.changes, "d:G03_a999") is None

    def test_a_matching_term_is_not_a_term_used_in_the_definition(self):
        """대응 용어(같은 것을 가리킨다)와 정의에 사용한 용어를 나눠 보인다 — 둘 다 용어 사이의 관계다."""
        r, a, b, _, _ = material()
        own, other = "d:T_digital", next(t for t in b.terms if t not in ("d:T_digital", "d:T_online"))
        b = dataclasses.replace(b, term_rels={**b.term_rels, (own, other): Proof()})
        got = next(t for t in X.clause(b, a.edges, r.changes, b.terms[own].unit)["defines"] if t["label"] == b.terms[own].label)
        assert [t["label"] for t in got["matches"]] == [b.terms["d:T_online"].label] and [t["label"] for t in got["uses"]] == [b.terms[other].label]

    def test_a_new_item_stands_in_its_place(self):
        r, a, b, _, _ = material()
        got = X.clause(b, a.edges, r.changes, "d:XS_a30")
        order = [u["node"][2:] for u in got["units"]]
        assert next(u for u in got["units"] if u["added"])["changes"] == ["신설"] and order[0] == "XS_a30" and len(order) == len(set(order))


    def test_names_shown_beside_triples(self):
        r, a, b, _, _ = material()
        q, t = next(iter(b.reqs.values())), next(iter(b.terms.values()))
        change = next(c for c in r.changes if c.unit == "d:XB_a2-10_p1")
        got = X.names(b, r.changes, ["d:G03_a7", q.node, t.node, change.key, change.revision, "d:G03", ":AtLeast", ":Unknown", "7", "d:없는_것", *b.names])
        assert got["d:G03_a7"] == b.name("d:G03_a7") and got["d:G03"] == b.docs["G03"].title and got[t.node] == f"용어 「{t.label}」"
        assert got[q.node].startswith(b.name(q.unit)) and got[change.key].endswith("제2-10조제1항 개정") and got[change.revision] and set(b.names) <= set(got)
        assert got[":AtLeast"] == "이상" and not {":Unknown", "7", "d:없는_것"} & set(got) and not any(leaks(x) for x in got.values())


# ── ⑦ 온톨로지 모델 ──────────────────────────────────────────────────────────
class TestModel:
    CLASSES = {n for n, _, _ in O.NORM_CLASSES} | {n for n, _ in (*O.PROVISION_CLASSES, *O.OTHER_CLASSES)}

    @pytest.mark.parametrize("which", ["sample", "trip"])
    def test_every_property_joins_the_classes_it_says(self, which):
        """화면에 적는 「주어 → 목적어」 가 추론까지 끝난 사실과 맞는가."""
        assert set(X.ENDS) == {p.name for p in O.PROPS}
        assert {c for ends in X.ENDS.values() for c in ends} - self.CLASSES == {"코드", "숫자", "날짜", "문자열"}
        g = I.Graph(Corpus.load(str(ROOT / "sql" / "seed" / "doc_impact_sample")).facts("sample") if which == "sample" else di_trip.corpus().facts("trip"))
        above = {n: p for n, p, _ in O.NORM_CLASSES} | {n: "Provision" for n, _ in O.PROVISION_CLASSES}
        up = lambda c: {c} | (up(above[c]) if c in above else set())      # noqa: E731  신설 조항(변경 층)은 추론에 들지 않아 상위 클래스가 붙지 않는다
        kinds: dict[str, set[str]] = {}
        for x, c in g.all["rdf:type"]:
            kinds.setdefault(x, set()).update(up(c.lstrip(":")))
        checked = 0
        for name, (subject, thing) in X.ENDS.items():
            for a, b in g.all.get(name, ()):
                if a.startswith("d:"):                                      # 어휘 자신에 대한 줄은 빼고
                    assert subject in kinds[a] or (name in ("appliesTo", "effectiveDate") and kinds[a] & {"Norm", "Change"}), (name, a, kinds[a])
                    assert thing in kinds.get(b, ()) if thing in self.CLASSES else not b.startswith("d:"), (name, b)
                    checked += 1
        assert checked > 200                                        # 작은 세트(trip)도 이만큼은 있다

    def test_the_diagram_is_drawn_from_the_vocabulary(self):
        """도식(화면)의 선 — 어휘에 있는 프로퍼티이고, 이은 두 클래스가 그 프로퍼티의 주어와 목적어다."""
        source = (ROOT / "web" / "src" / "pages" / "live" / "docimpact" / "OntologyDiagram.vue").read_text(encoding="utf-8")
        nodes = set(re.findall(r"\{ id: '(\w+)'", source))
        edges = re.findall(r"rel: '(\w+)', from: '(\w+)', to: '(\w+)'", source)
        assert len(nodes) == 11 and nodes <= self.CLASSES and len(edges) == 20
        assert [e for e in edges if X.ENDS[e[0]] != e[1:] or not {*e[1:]} <= nodes] == []


def test_notes_of_a_change_use_the_words_of_the_screen():
    assert W.note_text("윗단위가 의무로 늘어놓은 것") == "상위 항에 규정된 의무 항목"
    assert W.note_text("값: 3영업일 이내 → 7영업일 이내") == "기준 3영업일 이내 → 7영업일 이내"
    assert W.note_text("새 용어 「가」 · 새로 정한 값: 연 1회") == "신규 용어 「가」, 신규 기준 연 1회"
    for said, want in [("용어 이름: 가 → 나 · 용어 「나」 의 뜻 · 통하는 범위", "용어 명칭 가 → 나, 용어 「나」 정의, 적용 범위 변경"), ("용어 「나」 의 뜻", "용어 「나」 정의 변경"), ("용어 「나」 의 정의가 없어짐", "용어 「나」 정의 삭제"),
                       ("글이 제3조제1항 에 합쳐짐", "제3조제1항에 통합"), ("제3조 의 글이 합쳐짐 · 글의 일부가 다른 조문으로 나뉨: 제5조", "제3조 통합, 일부 문구 이동 제5조"), ("앞 버전 제3조 의 글이 나뉜 것", "앞 버전 제3조에서 분리"),
                       ("의무가 느슨해짐: 「가」 → 「나」 · 없어진 숫자: 3일", "의무 완화 「가」 → 「나」, 삭제된 기준 수치 3일"), ("단서 삭제: 「다만」", "단서 삭제 「다만」"), ("적용 범위: 없음 → 가", "적용 범위 없음 → 가"),
                       ("앞 버전의 조문 9개 가운데 2개만 이어졌습니다 — 같은 문서의 개정판이 맞는지 확인하세요", "앞 버전의 조항 9개 가운데 2개만 매칭되었습니다 — 같은 문서의 개정판이 맞는지 확인하세요")]:
        assert W.note_text(said) == want


def test_every_note_the_diff_can_write_is_said_in_screen_words():
    """버전 비교(`di_diff`)가 새 메모를 만들면 여기서 걸린다 — 옛말이 화면에 그대로 나가지 않게."""
    tree = ast.parse((Path(__file__).parent.parent / "app" / "di_diff.py").read_text(encoding="utf-8"))
    skip = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)} | {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}      # 독스트링과 f 문자열의 토막
    whole = ["".join(v.value if isinstance(v, ast.Constant) else "3" for v in n.values) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr)]
    whole += [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip]
    old = re.compile("바뀜|없어짐|덧붙|늘어놓|느슨|나뉨|나뉜|합쳐|옮겨|짝지|이어졌|새로 (?:씀|붙음|정한)|조문")
    notes = [n for n in whole if old.search(n) and not re.search(r"[\\|]", n) and n not in ("조문 ID", "  번호·글이 바뀐 조문", "변경 조문과 유형")]      # 정규식과 채점표의 이름은 뺀다
    assert len(notes) > 15
    assert not [W.note_text(n) for n in notes if old.search(W.note_text(n))]


# ── ⑧ 정답 대조 ──────────────────────────────────────────────────────────────
class TestScore:
    GROUP = {"node": "XB_a2-10", "fix": {"G03_a7": {"fact": "7영업일"}, "M02_n12": {"fact": "7영업일"}}, "check": {"G03_a11": {}}, "ok": {"nodes": ["M01_n20"]}}

    def test_found_missed_and_wrong(self):
        a = C.Answer(C.NLP, "d:XB_a2-10", [C.Pick("d:G03_a7", C.FIX, change="7영업일로"), C.Pick("d:M01_n20", C.FIX), C.Pick("d:R01_a4", C.CHECK)])
        got = J.score(a, self.GROUP)
        assert (got["fix"], got["right"], got["missed_fix"], got["missed_check"], got["wrong"]) == (["d:G03_a7"], ["d:G03_a7"], ["d:M02_n12"], ["d:G03_a11"], ["d:R01_a4"])
        assert (got["want_fix"], got["want_check"]) == (2, 1) and J.score(a, None) is None


# ── ⑨ 개정안과 보고서는 화면에 있는 분석의 것이다 ─────────────────────────────
class TestService:
    """`di_live` 의 흐름 — DB 대신 메모리에 저장하고, 개정안은 규칙이 쓰는 것만 만든다."""
    BUILT = "2026-12-24T01:02:03Z"

    @pytest.fixture
    def live(self, monkeypatch):
        r, a, b, cards, _ = material()
        row = L.T.GraphRow("s", "DI_S", "세트", "READY", "", "", self.BUILT, None, True, 7)
        c = L.Context(row, r, SimpleNamespace(book=b, answers=a, graph=row), cards, "O", {}, None, 9)
        saved: list = []

        class Pool:
            @contextlib.asynccontextmanager
            async def acquire(self):
                yield SimpleNamespace(commit=self.commit)

            async def commit(self):
                pass

        class Chat:
            def __init__(self, *a, **kw):
                self.ask = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *_):
                return False

        async def context(pool, key):
            return c

        async def graph(pool, key):
            return row

        async def run(key, revisions=None, **kw):
            return E.analyze(a, b, revisions), SimpleNamespace(book=b, answers=a, queries=[], graph=row)

        async def latest(conn, key, kind, method=""):
            return next((x for x in reversed(saved) if x.kind == kind), None)

        async def read(conn, key, run_id):
            return saved[run_id - 1]

        async def save(conn, key, kind, payload, *, subject=(), status="OK", elapsed_ms=0, graph_built_at="", **kw):
            saved.append(L.R.Run(len(saved) + 1, kind, "", "", list(subject), status, elapsed_ms, graph_built_at, False, "", "", json.loads(json.dumps(payload, ensure_ascii=False))))
            return len(saved)

        async def docs(conn, key):
            await asyncio.sleep(0)                                    # 여기서 다른 실행이 끼어들 수 있다
            return [e.doc for e in EXTRACTED()]
        for where, name, fn in ((L, "context", context), (L, "row", graph), (L.A, "run", run), (L.R, "latest", latest), (L.R, "read", read), (L.R, "save", save), (L.T, "read_docs", docs), (L, "ChatPool", Chat)):
            monkeypatch.setattr(where, name, fn)
        return SimpleNamespace(pool=Pool(), saved=saved, row=row, book=b)

    def test_only_the_analysed_revision_is_drafted(self, live):
        """2026-12-24: 개정 하나만 분석해도 개정안은 개정 전부로 만들고 있었다."""
        one = asyncio.run(L.impact(live.pool, "s", ["d:rev_xs_1"]))
        todo = {i["node"] for i in one["view"]["items"] if i["action"] in E.TO_DO}
        got = asyncio.run(L.advice(live.pool, "s"))
        assert todo and set(got["advice"]["items"]) == todo and not got["advice_run"]["outdated"] and live.saved[-1].payload["revisions"] == ["d:rev_xs_1"]
        everything = asyncio.run(L.impact(live.pool, "s", list(live.book.revisions)))
        assert live.saved[-1].subject == [] and everything["advice_run"]["outdated"]                       # 전부 고른 것 = 고르지 않은 것. 하나만 보고 만든 개정안은 낡았다
        with pytest.raises(L.LiveError, match="정비 목록에 없는"):
            asyncio.run(L.advice(live.pool, "s", ["d:없음_a1"]))

    def test_the_report_says_what_is_old_and_lists_only_its_items(self, live):
        with pytest.raises(L.LiveError, match="먼저 실행"):
            asyncio.run(L.report(live.pool, "s"))
        asyncio.run(L.impact(live.pool, "s"))
        asyncio.run(L.advice(live.pool, "s"))
        whole = asyncio.run(L.report(live.pool, "s"))
        drafts = live.saved[-1].payload["by_node"]
        assert whole.count("## 개정 검토 의견") == len(drafts) == sum(i.action in E.TO_DO for i in material()[0].items) and "재실행 필요" not in whole and "재생성 필요" not in whole
        one = asyncio.run(L.impact(live.pool, "s", ["d:rev_xs_1"]))
        said = asyncio.run(L.report(live.pool, "s"))
        listed = {i["node"] for i in one["view"]["items"]}
        assert "개정안 재생성 필요" in said and said.count("## 개정 검토 의견") == sum(n in listed for n in drafts) < len(drafts)
        live.saved[-1] = dataclasses.replace(live.saved[-1], graph_built_at="2026-12-23T00:00:00Z")
        assert "영향 분석 재실행 필요" in asyncio.run(L.report(live.pool, "s"))

    def test_a_follow_up_draft_goes_with_the_one_that_caused_it(self):
        """개정안대로 고치면 새로 어긋나는 조는 정비 목록에 없을 수 있다 — 그 까닭인 상위 조가 보고서에 있을 때만 함께 싣는다."""
        r, a, b, *_ = material("trip")
        view, drafts = W.view(r, b), W.advice_view(asyncio.run(V.write(r, a, b, di_trip.material()[2], None)), b)
        [ripple] = drafts["ripples"]
        without = lambda *nodes: W.markdown({**view, "items": [i for i in view["items"] if i["node"] not in nodes]}, drafts)      # noqa: E731
        heads = lambda text: [x for x in text.split("\n") if x.startswith("## 개정")]      # noqa: E731
        both = [f"## 개정 검토 의견 — {drafts['items'][ripple['node']]['full_name']}", "## 개정안 반영에 따른 연동 개정"]
        assert heads(without(ripple["node"]))[-2:] == both and not set(both) & set(heads(without(ripple["node"], ripple["upper_node"])))

    def test_two_drafts_at_once_keep_both(self, live):
        """2026-12-24: 두 조를 거의 함께 만들면 나중에 끝난 것이 앞의 것을 지웠다."""
        asyncio.run(L.impact(live.pool, "s"))
        nodes = [i.node for i in material()[0].items if i.action in E.TO_DO][:3]

        async def both():
            await asyncio.gather(*(L.advice(live.pool, "s", [n]) for n in nodes))
        asyncio.run(both())
        assert set(live.saved[-1].payload["by_node"]) >= set(nodes)

    def test_the_cache_follows_the_tables(self, live):
        """그래프가 이미 낡은 상태에서 테이블을 또 고치면 상태도 만든 때도 그대로다 — 줄의 SCN 으로 안다."""
        assert L._tag(live.row) != L._tag(dataclasses.replace(live.row, scn=8))


# ── ⑩ 화면의 꼬리표 ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("value, unit, want", [("5", "BusinessDay", "5영업일"), (5.0, "BusinessDay", "5영업일"), ("1000000", "KRW", "1,000,000원"), (30000000000, "KRW", "30,000,000,000원"), (2.5, "Percent", "2.5퍼센트")])
def test_large_amounts_are_written_out(value, unit, want):
    """`:g` 는 100만부터 지수로 적는다(1e+06원)."""
    assert E.amount(value, unit) == want


def test_short_names_become_iris_again():
    ns = f"{O.DATA_NS_BASE}own/"
    for name in ("d:G03_a7", ":basedOn", "rdf:type", "rdfs:subClassOf", "owl:sameAs"):
        assert O.full(name, ns).startswith("http") and O.short(O.full(name, ns), ns) == name
    assert O.full("영업일", ns) == "영업일"


def test_every_issue_of_a_draft_has_a_label():
    """개정안의 검사가 낼 수 있는 것마다 화면의 꼬리표가 있다 — 모르는 것이면 화면에 뜻 모를 이름이 뜬다."""
    source = Path(V.__file__).read_text(encoding="utf-8")
    codes = set(re.findall(r"_bad\(\"(\w+)\"", source)) | set(re.findall(r"\"code\": \"(\w+)\"", source))
    assert codes and codes <= set(W.ISSUE_NAMES)
