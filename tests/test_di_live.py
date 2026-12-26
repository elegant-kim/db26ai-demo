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
import time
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
from app import di_prompts as P
from app import di_queries as Q
from app import di_report as W
from app import di_scenario as J
from app import di_tables as TB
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
GOOD = "SELECT c.CLAUSE_ID, d.TITLE FROM \"DEMO26AI\".\"DIA_CLAUSE\" c JOIN DIA_DOC d ON d.DOC_ID = c.DOC_ID WHERE d.INTERNAL = 1 AND UPPER(c.BODY) LIKE UPPER('%영업일%')"


class TestGeneratedSql:
    @pytest.mark.parametrize("text", [f"```sql\n{GOOD};\n```", f"  {GOOD} ; ", GOOD])
    def test_only_the_statement_is_taken(self, text):
        assert N.tidy(text) == GOOD

    @pytest.mark.parametrize("sql", [
        GOOD, "WITH hit AS (SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE DBMS_LOB.INSTR(BODY, '심사') > 0) SELECT CLAUSE_ID FROM hit",
        "SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE BODY LIKE '%DROP; DELETE%' OR TITLE LIKE '%O''Reilly%'",
        "SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE DOC_ID IN (SELECT DOC_ID FROM DIA_DOC WHERE SPACE_KEY = 'own')",
        "SELECT EXTRACT(YEAR FROM SYSDATE) AS Y, CLAUSE_ID FROM DIA_CLAUSE", "SELECT TRIM(LEADING '0' FROM TITLE) AS Y, CLAUSE_ID FROM DIA_CLAUSE",
        "SELECT CLAUSE_ID FROM DEMO26AI.DIA_CLAUSE c, demo26ai.dia_doc d WHERE c.DOC_ID = d.DOC_ID (+) ORDER BY c.SEQ OFFSET 5 ROWS FETCH NEXT 10 ROWS ONLY",
        "WITH a (n) AS (SELECT CLAUSE_ID FROM DIA_CLAUSE), b AS (SELECT n FROM a) SELECT n AS CLAUSE_ID FROM b JOIN a USING (n)",
        "SELECT CLAUSE_ID, COUNT(*) OVER (PARTITION BY DOC_ID) FROM (DIA_CLAUSE INNER JOIN DIA_DOC USING (DOC_ID)) WHERE TITLE IS NOT DISTINCT FROM '가'",
        "SELECT c.CLAUSE_ID AS \"조항 번호\", d.TITLE AS \"문서's\" FROM DIA_CLAUSE c JOIN DIA_DOC d ON d.DOC_ID = c.DOC_ID -- 내규만",
        "SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE TITLE = '가' EXCEPT SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE TITLE = '나'"])
    def test_reading_the_two_tables_is_allowed(self, sql):
        assert N.check(sql, OWNER) == ""

    @pytest.mark.parametrize("sql, why", [
        ("", "SELECT 문이 아닙니다"), ("죄송합니다. 만들 수 없습니다", "SELECT 문이 아닙니다"), ("DELETE FROM DIA_CLAUSE", "SELECT 문이 아닙니다"), (f"{GOOD}; DROP TABLE DIA_DOC", "문장이 둘 이상"),
        ("SELECT CLAUSE_ID FROM DIA_CLAUSE FOR UPDATE", "허용하지 않는 구문"), ("WITH FUNCTION f RETURN NUMBER IS BEGIN RETURN 1; END; SELECT f FROM DIA_DOC", "문장이 둘 이상"),
        ("SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE (TITLE = '가'", "괄호가 맞지 않습니다"), ("SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE TITLE LIKE '%가", "허용하지 않는 구문입니다: '"),
        # 다른 테이블 — FROM 절을 어떻게 적든
        ("SELECT * FROM USER_TABLES", "허용하지 않는 테이블입니다: USER_TABLES"), ("SELECT CLAUSE_ID FROM V$SQL", "V$SQL"), ("SELECT CLAUSE_ID FROM/**/USER_TABLES", "USER_TABLES"),
        ("SELECT CLAUSE_ID FROM DIA_CLAUSE JOIN SYS.USER$ u ON 1 = 1", "SYS.USER$"), ("SELECT CLAUSE_ID FROM OTHER.DIA_CLAUSE", "OTHER.DIA_CLAUSE"),
        ("SELECT c.CLAUSE_ID, u.TEXT FROM DIA_CLAUSE c, USER_SOURCE u", "허용하지 않는 테이블입니다: USER_SOURCE"), ("SELECT 1 FROM DIA_DOC d JOIN DIA_CLAUSE c ON c.DOC_ID = d.DOC_ID, ALL_USERS u", "ALL_USERS"),
        ("SELECT 1 FROM DIA_CLAUSE JOIN DIA_DOC USING (DOC_ID), ALL_USERS u", "ALL_USERS"), ("SELECT CLAUSE_ID FROM DIA_CLAUSE c CROSS JOIN /* 주석 */ \"SH\" . \"SALES\" s", "SH.SALES"),
        ("SELECT CLAUSE_ID FROM (SELECT 1 AS CLAUSE_ID FROM DIA_DOC, USER_OBJECTS)", "USER_OBJECTS"), ("SELECT 1 FROM (DIA_CLAUSE c CROSS JOIN ALL_USERS u)", "ALL_USERS"), ("SELECT 1 FROM (ALL_USERS) u", "ALL_USERS"),
        ("SELECT 1 FROM ((DIA_CLAUSE c JOIN DIA_DOC d ON d.DOC_ID = c.DOC_ID) JOIN ALL_USERS u ON 1 = 1)", "ALL_USERS"), ("SELECT 1 FROM DIA_CLAUSE c, LATERAL (SELECT USERNAME FROM ALL_USERS) x", "ALL_USERS"),
        ("SELECT CLAUSE_ID FROM DIA_CLAUSE UNION ALL SELECT USER_ID FROM ALL_USERS", "ALL_USERS"), ("SELECT 1 FROM DIA_CLAUSE PARTITION BY (X) RIGHT OUTER JOIN ALL_USERS ON 1 = 1", "ALL_USERS"),
        ("SELECT TRIM(SELECT MAX(USERNAME) FROM ALL_USERS) FROM DIA_CLAUSE", "ALL_USERS"), ("SELECT 1 FROM DIA_CLAUSE WHERE TITLE IS DISTINCT FROM (SELECT MAX(USERNAME) FROM ALL_USERS)", "ALL_USERS"),
        # 이름과 글로 감춘 것
        ("SELECT \"WHERE\".CLAUSE_ID FROM DIA_CLAUSE \"WHERE\", ALL_USERS u", "ALL_USERS"), ("SELECT 1 FROM DIA_CLAUSE MODEL, ALL_USERS u", "MODEL"), ("SELECT 1 FROM DIA_CLAUSE FETCH, ALL_USERS u", "FETCH"),
        ("SELECT 1 FROM DIA_CLAUSE OFFSET, ALL_USERS u", "OFFSET"), ("SELECT 1 FROM DIA_CLAUSE EXCEPT, ALL_USERS u", "EXCEPT"),
        ("SELECT TITLE AS \"a'\", (SELECT MAX(USERNAME) FROM ALL_USERS) AS \"b'\" FROM DIA_CLAUSE", "ALL_USERS"), ("SELECT TITLE AS \"/*\", (SELECT 1 FROM ALL_USERS) AS \"*/\" FROM DIA_CLAUSE", "ALL_USERS"),
        ("SELECT q'X'X' AS a, (SELECT 1 FROM ALL_USERS) AS b, 'z' FROM DIA_CLAUSE", "Q 따옴표"), ("SELECT CLAUSE_ID FROM DIA_CLAUSE WHERE BODY LIKE q'[it's]' OR 1 = 1", "Q 따옴표"),
        ("WITH sales AS (SELECT * FROM sh.sales) SELECT 1 FROM sales", "SH.SALES"), ("SELECT (SELECT 1 FROM ALL_USERS) FROM DIA_CLAUSE WHERE EXISTS (WITH ALL_USERS AS (SELECT 1 n FROM DUAL) SELECT n FROM ALL_USERS)", "ALL_USERS"),
        ("SELECT CLAUSE_ID FROM DIA_CLAUSE@OTHER_DB", "허용하지 않는 구문입니다: @"),
        # 함수 — 허용 목록에 없는 것은 모두
        ("SELECT DBMS_CLOUD_AI.GENERATE('x') FROM DIA_CLAUSE", "허용하지 않는 함수입니다: DBMS_CLOUD_AI.GENERATE"), ("SELECT HTTPURITYPE('http://x').getclob() FROM DIA_CLAUSE", "HTTPURITYPE"),
        ("SELECT APEX_WEB_SERVICE.MAKE_REST_REQUEST('http://x') FROM DIA_CLAUSE", "APEX_WEB_SERVICE"), ("SELECT MY_FUNC(BODY) FROM DIA_CLAUSE", "MY_FUNC"), ("SELECT CLAUSE_ID, SOME_PKG.SOME_FUNC AS x FROM DIA_CLAUSE", "허용하지 않는 이름입니다: SOME_PKG"),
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
        assert self._run(sql="DELETE FROM DIA_DOC")[1] == []                                          # 검사에 걸린 문장은 접속도 빌리지 않는다


# ── ② 질의 분석 ──────────────────────────────────────────────────────────────
class TestAsk:
    NAMES = {"R1": "XB_a2-1", "R2": "XB_a2-8b2", "R3": "XB_a2-10", "R4": "XS_a30"}
    RULES = {"G03": "투자광고 심의 지침", "M02": "마케팅 업무 매뉴얼", "R01": "내부통제기준", "R07": "외화자산 내부통제기준"}
    WHOLE = ["XB_a2-1", "XB_a2-8b2", "XB_a2-10", "XS_a30"]

    def _settle(self, question, kind, articles, titles=()):
        got = K.settle(question, kind, articles, {k: card(n) for k, n in self.NAMES.items()}, titles)
        return got[0], [n[2:] for n in got[1]]

    @pytest.mark.parametrize("question, kind, articles, want", [
        ("심사 기한이 늘었다는데 어디를 고쳐야 해?", "fix", ["R3"], ("fix", ["XB_a2-10"])),
        ("새 의무가 우리 내규에 있나?", "gap", ["[r2]"], ("gap", ["XB_a2-8b2"])),
        ("새 의무가 다 반영돼 있나?", "gap", ["all"], ("gap", ["XB_a2-8b2", "XS_a30"])),                       # 새로 생긴 것이 있는 조항만
        ("점검이 의무가 됐는데 어디를 고쳐야 하나?", "gap", ["R2"], ("fix", ["XB_a2-8b2"])),                    # 있는지를 묻지 않았다
        ("심사 기한이 우리 지침에 반영돼 있나?", "gap", ["R3"], ("fix", ["XB_a2-10"])),                        # 값만 바뀐 조항이다
        ("번호가 밀려 잘못 인용한 곳은?", "number", [], ("number", ["XS_a30"])),                                # 번호가 바뀐 조항은 규칙이 안다
        ("이사회에 올릴 것은?", "order", ["R1"], ("order", WHOLE)), ("누가 승인하나?", "order", ["R1"], ("order", WHOLE)),
        ("노트북 반출은 누구 승인을 받나?", "order", [], ("none", [])),                                          # 개정과 관계없는 업무의 승인이다
        ("내부 승인만 받던 광고는 어떻게 되나?", "order", ["R1"], ("fix", ["XB_a2-1"])),
        ("우리 규정끼리 값이 다른 곳은?", "conflict", ["R3"], ("conflict", WHOLE)), ("심사 기한은?", "conflict", ["R3"], ("fix", ["XB_a2-10"])),
        ("휴가 규정도 바꿔야 하나?", "fix", [], ("none", [])), ("뭐라도", "모르는 종류", ["R9", "R1"], ("fix", ["XB_a2-1"])),
        # 번호로 적은 조항은 규칙이 안다
        ("제2-10조만 보면?", "fix", ["R1"], ("fix", ["XB_a2-10"])), ("2-8조의2 때문에 고칠 곳은?", "fix", ["all"], ("fix", ["XB_a2-8b2"])),
        ("제30조를 인용한 곳은 괜찮나?", "number", [], ("number", ["XS_a30"])), ("제2-10조 개정 내용은?", "number", [], ("fix", ["XB_a2-10"])),
        # 외부 규정의 이름만 말하면 그 규정의 조항
        ("협회 표준기준(예시) 개정으로 무엇이 바뀌나?", "fix", ["all"], ("fix", ["XS_a30"])), ("이번 개정으로 무엇이 바뀌나?", "fix", ["ALL"], ("fix", WHOLE))])
    def test_what_is_asked_about(self, question, kind, articles, want):
        assert self._settle(question, kind, articles) == want

    def test_a_question_that_names_only_a_rule_is_about_the_whole_revision(self):
        assert self._settle("투자광고 심의 지침은 어디를 고치나?", "fix", [], ["투자광고 심의 지침"]) == ("fix", self.WHOLE)
        assert self._settle("투자광고 심의 지침의 신청 기한은?", "fix", ["R3"], ["투자광고 심의 지침"]) == ("fix", ["XB_a2-10"])
        assert self._settle("마케팅 업무 매뉴얼 제2-10조는?", "fix", ["R1"], ["마케팅 업무 매뉴얼"]) == ("fix", ["XB_a2-1"])        # 내규의 이름 뒤의 번호는 그 내규의 것이다

    @pytest.mark.parametrize("question, said, want", [
        ("투자광고 심의 지침에서 고칠 곳은?", [], ["G03"]), ("투자 광고심의지침 은요?", [], ["G03"]), ("마케팅 업무 메뉴얼 담당입니다", [], ["M02"]),
        ("외화자산 내부통제기준은 괜찮나?", ["R01"], ["R07"]), ("내부통제기준 개정안이 필요한가?", [], ["R01"]), ("협회 표준내부통제기준이 바뀌었다", [], []),
        ("심의 지침은 어디를 고치나?", ["G03"], ["G03"]), ("우리 지침은 어디를 고치나?", ["G03"], []), ("심의 업무는 어떻게 바뀌나?", ["G03"], []),       # LLM 이 골랐어도 이름의 말이 질문에 있을 때만
        ("투자광고 심의 지침하고 마케팅 업무 매뉴얼 둘 다", [], ["G03", "M02"]), ("지침", ["G03"], [])])
    def test_the_named_rules(self, question, said, want):
        assert K.spoken(question, self.RULES, said) == want

    def test_the_numbers_of_the_revised_provisions(self):
        cards = [card(n) for n in self.NAMES.values()]
        assert K.pointed("제2-1조와 제2-8조의 2, 2-10조", cards) == ["d:XB_a2-1", "d:XB_a2-8b2", "d:XB_a2-10"]
        assert K.pointed("30조 원 규모의 펀드, 제2-8조", cards) == []                                          # 금액이고, 「제2-8조」 는 「제2-8조의2」 가 아니다

    def test_a_number_belongs_to_the_regulation_named_before_it(self):
        """문서가 늘면 「제3조」 가 여러 규정에 있다. 조가 없는 가이드라인의 「1.」 은 이름과 함께 적은 것만 읽는다."""
        of = lambda node, doc, label, short="": dataclasses.replace(card("XB_a2-1"), node=node, doc=doc, label=label, short=short)      # noqa: E731
        cards = [of("d:A3", "대체투자펀드 위험관리 모범규준(예시)", "제3조"), of("d:A9", "대체투자펀드 위험관리 모범규준(예시)", "제9조"), of("d:O3", "업무위탁 위험 가이드라인(예시)", "제3조", "업무위탁 가이드라인"),
                 of("d:N1", "시가 없는 자산의 평가 가이드라인(예시)", "1.", "시가 없는 자산 평가 가이드라인"), of("d:N3", "시가 없는 자산의 평가 가이드라인(예시)", "3.", "시가 없는 자산 평가 가이드라인")]
        cards = [dataclasses.replace(c, doc=c.doc.replace("(예시)", "")) for c in cards]
        assert C.numbered("제3조", cards) == ["d:A3", "d:O3"]
        assert C.numbered("「업무위탁 가이드라인」 제3조", cards) == ["d:O3"] and C.numbered("대체투자 모범규준 제3조와 제9조", cards) == ["d:A3", "d:A9"]
        assert C.numbered("업무위탁 가이드라인 제9조", cards) == [] and C.numbered("평가를 1. 먼저 한다", cards) == []
        assert C.numbered("「시가 없는 자산 평가 가이드라인」 3. 기타", cards) == ["d:N3"] and C._about("시가 없는 자산 평가 가이드라인 개정", cards) == ["d:N1", "d:N3"]
        names = {f"R{901 + i}": c for i, c in enumerate(cards)}
        assert K.settle("대체투자 모범규준 때문에 고칠 곳은?", "fix", ["ALL"], names) == ("fix", ["d:A3", "d:A9"])
        assert K.settle("업무위탁 가이드라인의 적용 범위가 바뀌었나?", "fix", ["R901", "R903"], names) == ("fix", ["d:O3"])      # 이름을 든 규정의 것만
        assert K.settle("업무위탁 가이드라인처럼 위험관리 조직도 바뀌었나?", "fix", ["R901"], names) == ("fix", ["d:A3"])          # 그 규정의 것을 고르지 않았으면 그대로

    def test_a_moved_provision_is_asked_about_by_its_old_number(self):
        """「제11조에 따른 이행점검」 이라고 적어 둔 인용을 묻는다 — 그 조항은 이제 제12조이고, 제11조는 새로 생긴 다른 조항이다."""
        row = lambda types, old, new: {**card("XS_a30").rows[0], "types": types, "old_label": old, "new_label": new}      # noqa: E731
        moved = dataclasses.replace(card("XS_a30"), node="d:X_a11", label="제12조", rows=[row(["Renumbered"], "제11조", "제12조")])
        added = dataclasses.replace(card("XS_a30"), node="d:X_a11v2", label="제11조", rows=[row(["Added"], "", "제11조")])
        other = dataclasses.replace(card("XS_a30"), node="d:X_a30", label="제30조", rows=[row(["Renumbered"], "제30조제4호", "제30조제5호")])
        names = {"R901": moved, "R902": added, "R903": other}
        assert K.settle("내규에 「제11조에 따른 이행점검」 이라고 적은 것은 고쳐야 하나?", "number", ["R902"], names) == ("number", ["d:X_a11"])
        assert K.settle("제11조가 새로 생겼다는데 어디를 고치나?", "fix", ["R902"], names) == ("fix", ["d:X_a11v2"])
        assert K.settle("번호가 밀려 잘못 인용한 곳은?", "number", ["ALL"], names) == ("number", ["d:X_a11", "d:X_a30"])
        assert K.settle("언론 정보제공 쪽에서 번호가 밀린 것은?", "number", ["R903"], names) == ("number", ["d:X_a30"])      # 업무를 말했으면 그 조항만

    def test_words_that_only_look_like_the_kind(self):
        """「이해상충」 은 내규끼리 상충한다는 말이 아니고, 「우리한테 있어」 는 내규에 있느냐는 말이다."""
        assert self._settle("고객 비용으로 이득을 보는 것은 이해상충 판단에 어떻게 반영하나?", "conflict", ["R3"]) == ("fix", ["XB_a2-10"])
        assert self._settle("평가팀이 자료를 달라고 하면 줘야 한다는 것, 우리한테 있어?", "gap", ["R2"]) == ("gap", ["XB_a2-8b2"])

    def test_the_numbers_given_to_the_model_are_not_article_numbers(self):
        """2026-12-26: 개정 조항이 28개가 되자 LLM 이 제75조를 「R75」 라고, 제9조를 「R9」(다른 조항의 번호)라고 답했다."""
        asked, cards = [], [card(n) for n in self.NAMES.values()]
        asyncio.run(K.understand("심사 기한은?", cards, self._answers(asked)))
        assert all(f"[R{901 + i}] 「" in asked[0][1][1] for i in range(len(cards))) and "[R1]" not in asked[0][1][1]

    def test_the_majority_of_the_answers(self):
        for answers, want in (([["R1"], ["R1", "R2"], ["R2", "R1"]], ["R1", "R2"]), ([[], [], ["R1"]], []), ([["R1"], ["R2"], ["R3"]], ["R1"]), ([[], ["R2"], ["R1"]], ["R2"]), ([["R1"]], ["R1"]),
                              ([["R1", "R1"], ["R2"], ["R2"]], ["R2"])):
            assert K._majority(answers) == want

    @staticmethod
    def _answers(asked, kind="fix", articles='{"articles": ["R903"]}', rules='{"rules": []}'):
        async def ask(prompts, effort):
            asked.append((effort, list(prompts)))
            return [f'{{"kind": "{kind}"}}' if P.ASK_KIND in p else rules if P.ASK_RULES in p else f"```json\n{articles}\n```" for p in prompts]
        return ask

    def test_the_questions_are_asked_apart(self):
        asked, cards = [], [dataclasses.replace(card(n), gist="요지: 심사 기한" if n == "XB_a2-10" else "") for n in self.NAMES.values()]
        got = asyncio.run(K.understand("심의 지침의 심사 기한은?", cards, self._answers(asked, rules='{"rules": ["D1"]}'), self.RULES))
        assert (got.kind, got.cards, got.docs, got.error) == ("fix", ["d:XB_a2-10"], ["G03"], "") and got.view()["kind_label"] == "개정 대상"
        assert got.view()["calls"] == len(asked[0][1]) == 2 + K.VOTES
        [(effort, prompts)] = asked
        kind, articles, rules = prompts[0], prompts[1], prompts[-1]
        assert effort == "low" and len(prompts) == 2 + K.VOTES and set(prompts[1:-1]) == {articles}                 # 개정 조항은 여러 번 물어 과반을 쓴다
        assert cards[0].text not in kind and all(c.full.split("\n")[1] in articles for c in cards) and articles.count("  요지: 심사 기한") == 1 and "투자광고 심의 지침" in articles
        assert "[D1] 투자광고 심의 지침" in rules and cards[0].text not in rules
        asked.clear()
        assert asyncio.run(K.understand("심사 기한이 늘었나?", cards, self._answers(asked), self.RULES)).docs == [] and len(asked[0][1]) == 1 + K.VOTES       # 내규의 이름에 쓰는 말이 없다

    def test_no_answer_is_an_error(self):
        async def ask(prompts, effort):
            return [RuntimeError("DPY-4024: 시간"), *['{"articles": ["R901"]}'] * (len(prompts) - 1)]
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask))
        assert got.error.startswith("DPY-4024") and not got.cards

    @pytest.mark.parametrize("bad", ["", "잘 모르겠습니다", '["R1"]', "{}", '{"articles": "R1"}', '{"articles": null}', '{"articles": ["R7", "제2-1조"]}'])
    def test_an_answer_that_cannot_be_read_is_not_none(self, bad):
        """2026-12-24: 모양이 틀린 답을 「관련 개정 없음」 으로 읽고 있었다. 한 번 더 묻고, 그래도 읽지 못하면 오류다."""
        turns = []

        def ask_with(first, *second):
            async def ask(prompts, effort):
                turns.append(len(prompts))
                return first if len(turns) == 1 else list(second)
            return ask
        good, votes = '{"articles": ["R901"]}', K.VOTES
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask_with(['{"kind": "fix"}', *[bad] * votes], good)))
        assert (got.kind, got.cards, got.error, turns) == ("fix", ["d:XB_a2-1"], "", [1 + votes, 1]) and got.calls == 2 + votes      # 읽은 것은 다시 묻지 않는다. 다시 물은 것도 센다
        turns.clear()
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask_with(['{"kind": "fix"}', good, *[bad] * (votes - 1)])))
        assert (got.cards, got.error, turns) == (["d:XB_a2-1"], "", [1 + votes])                          # 하나라도 읽었으면 그것으로
        turns.clear()
        got = asyncio.run(K.understand("무엇?", [card("XB_a2-1")], ask_with(['{"kind": "fix"}', *[bad] * votes], bad)))
        assert "해석하지 못했습니다" in got.error and got.kind != "none" and turns == [1 + votes, 1]

    def test_the_gist_of_each_revised_provision(self):
        """바뀐 글만으로는 무엇에 관한 조항인지 모르는 일이 있다 — 바뀌지 않은 앞머리를 함께 주고, 업무와 장면을 미리 풀어 둔다."""
        cards, turns = [card("XB_a2-1"), card("XB_a2-10")], []

        async def ask(prompts, effort):
            turns.append((effort, len(prompts)))
            assert all(c.full in p for c, p in zip(cards if len(turns) == 1 else cards[1:], prompts, strict=True))
            return ['{"work": "용어의 뜻", "before": "", "after": "넓어졌다", "scenes": ["블로그 글 올리기", " ", 3]}', "모르겠습니다"][-len(prompts):]
        got = asyncio.run(K.gists(cards, ask))
        assert got == {"d:XB_a2-1": "요지: 용어의 뜻. 개정 전 — 정한 것 없음. 개정 후 — 넓어졌다. 실무 장면 — 블로그 글 올리기, 3"} and turns == [("medium", 2), ("medium", 1)]

    def test_a_revised_provision_with_the_text_it_hangs_on(self):
        c, whole = card("XB_a2-1"), card("XB_a2-10")
        assert dataclasses.replace(c, gist="요지: 뜻").brief == f"{c.full}\n- 요지: 뜻" and c.brief == c.full
        assert "- 유지 제2-1조\n  글: 이 규정에서 사용하는 용어의 뜻은" in c.full and "유지" not in c.text and c.full.endswith(c.lead[-1][1].split("\n")[-1])
        assert f"(약칭 {c.short})" in c.full.split("\n")[0] and not whole.lead and "유지" not in whole.full
        assert all(top not in {r["new"] for r in x.rows} for w in ("sample", "trip") for x in material(w)[3] for _, top in x.lead)      # 바뀐 글을 두 번 싣지 않는다


# ── ③ 온톨로지 방식의 답 ─────────────────────────────────────────────────────
class TestAnswer:
    @staticmethod
    def _say(kind, nodes, which="sample", docs=()):
        r, a, b, cards, _ = material(which)
        mine = [c for c in cards if c.node[2:] in nodes] if nodes else cards
        return K.compose(kind, mine, [L._focus(C.ontology(c, r, b), set(docs), b) for c in mine], r, b, a.rows[D.AFTER], docs)

    def test_the_new_deadline_is_calculated_from_the_facts(self):
        """5영업일 = 협회 3 + 내부 검토 2 였다 — 협회가 7이 되면 9. 개정안의 셈(`di_advice`)과 같은 값이어야 한다."""
        said, table = self._say("fix", ["T_a6"], "trip")
        assert "「출장 관리 지침」 제4조제1항" in said and "현행 5영업일 → 개정 후 9영업일(외부 기준 7영업일 + 내부 기한 2영업일)" in said and not leaks(said)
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
        assert "미반영" in said and "개정 대상은" in said and [x[1]["t"] for x in table["rows"]].count("미반영") == sum(g.unit.startswith("d:XB_a2-8b2") for g in r.gaps)
        for kind in ("order", "conflict", "number", "gap", "fix"):
            said, table = self._say(kind, [])
            assert said and not leaks(said) and not leaks(json.dumps([[c["t"] for c in x] for x in table["rows"]], ensure_ascii=False))
            assert all(len(x) == len(table["columns"]) for x in table["rows"])

    def test_the_answer_for_one_rule(self):
        """질문이 내규의 이름을 들면 그 내규의 조항만 답한다 — 없으면 없다고 말한다."""
        r, _, b, _, _ = material()
        of = lambda table, k=0: {b.unit(x[k]["n"]).doc for x in table["rows"]}      # noqa: E731
        said, table = self._say("fix", ["XB_a2-10"], docs=["G03"])
        assert said.startswith("「투자광고 심의 지침」의 개정 대상은 1개 조") and [x[0]["n"] for x in table["rows"]] == ["d:G03_a7_p1"]
        said, table = self._say("number", ["XS_a30"], docs=["R01"])
        assert said.startswith("「내부통제기준」의 조항 가운데") and "1건" in said and of(table) == {"R01"}
        said, table = self._say("order", [], docs=["G03", "R01"])
        assert said.startswith("「투자광고 심의 지침」, 「내부통제기준」의 정비 대상은 이사회 승인") and sum(int(x[2]["t"][:-3]) for x in table["rows"]) == sum(b.unit(n).doc in ("G03", "R01") for p in r.phases for n in p["items"])
        for side in (r.conflicts[0].lower, r.conflicts[0].upper):                                    # 이름을 든 내규가 상위 조항 쪽일 수도 있다
            said, table = self._say("conflict", [], docs=[b.unit(side["unit"]).doc])
            assert said.startswith(f"「{b.docs[b.unit(side['unit']).doc].title}」 관련 기준 수치 불일치는 내규 조항 1건") and table
        assert self._say("gap", ["XB_a2-8b2"], docs=["G09"])[0].endswith("「사모펀드 운용 지침」에는 이 개정에 따라 개정하거나 확인할 조항이 없습니다.")      # 새 의무가 있는지는 내규 전체에서 본다
        for kind, want in (("fix", "이 개정에 따라 개정하거나 확인할 조항이 없습니다."), ("order", "정비 대상 조항이 없습니다."), ("conflict", "상위 조항과 일치하지 않는 기준 수치가 없습니다."), ("number", "개정 전 번호로 인용한 조항이 없습니다.")):
            assert self._say(kind, ["XS_a30"], docs=["G09"]) == (f"「사모펀드 운용 지침」에는 {want}", None)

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


class TestTableModel:
    """문서 및 테이블 정보 › 테이블 모델 — 도식의 테이블과 컬럼이 설명의 정본(`di_tables`)에 있는 것인가. 실제 키와 맞는지는 API 테스트가 본다."""

    def test_the_diagram_is_drawn_from_the_tables(self):
        source = (ROOT / "web" / "src" / "pages" / "live" / "docimpact" / "TableDiagram.vue").read_text(encoding="utf-8")
        nodes = re.findall(r"\{ id: '(\w+)'", source)
        edges = re.findall(r"from: '(\w+)', to: '(\w+)', col: '(\w+)'(.*)", source)
        assert sorted(nodes) == sorted(TB.TABLES) and len(edges) == 19
        for a, b, col, rest in edges:
            assert a in nodes and b in nodes and col in TB.TABLES[a].columns, (a, b, col)
            assert ("soft: true" in rest) == (b in TB.TABLES[a].refs.get(col, "")), (a, b, col)

    def test_every_table_is_described(self):
        for name, t in TB.TABLES.items():
            assert t.label and t.desc and t.group in TB.GROUPS and set(t.uses) <= set(TB.USES) and all(t.columns.values()), name
            assert set(t.refs) <= set(t.columns), name


class TestBeforeAndAfterInference:
    """Graph › RDF › 추론 — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께."""

    def test_the_provision_is_the_changed_one_most_provisions_depend_on(self):
        """기준 수치가 바뀐 조항이 있으면 그 가운데서, 없으면 바뀐 조항 전부에서."""
        r, a, _, _, _ = material()
        by = {c.unit: len({e.src for e in a.edges if e.dst == c.unit}) for c in r.changes if c.type != "Added"}
        valued = {c.unit for c in r.changes if "ValueChanged" in c.aspects}
        assert by[X.most_cited(r.changes, a.edges)] == max(by[u] for u in valued) > 0
        others = [c for c in r.changes if c.unit not in valued]
        assert by[X.most_cited(others, a.edges)] == max(by[c.unit] for c in others if c.unit in by) > max(by[u] for u in valued)
        assert X.most_cited([c for c in r.changes if c.type == "Added"], a.edges) == "" == X.most_cited([], a.edges)

    def test_sparql_passes_the_depth_on(self, monkeypatch):
        """넘겨받은 경로 깊이는 질의에 그대로 가고 응답에 실린다 — 없으면 한도 없음."""
        asked = []

        async def select(conn, sp, text, *, limit=None, depth=None, **_):
            asked.append(depth)
            return {"columns": ["x"], "rows": [], "count": 0, "sql": "SELECT …", "elapsed_ms": 1}
        monkeypatch.setattr(X.G, "select", select)
        q = "SELECT ?x WHERE { ?x (:directlyDependsOn|^:partOf)+ ?t }"
        assert asyncio.run(X.sparql(None, None, q, 9))["depth"] == 9
        assert asyncio.run(X.sparql(None, None, q))["depth"] is None and asked == [9, None]

    def test_the_depth_is_never_shallower_than_the_graph(self, monkeypatch):
        """화면이 넘긴 깊이가 지금 그래프에서 잰 것보다 얕으면 올린다(모자라면 가장 먼 조항이 말없이 빠진다). 그래프를 못 읽으면 받은 값."""
        from types import SimpleNamespace

        from app import di_live as L

        async def context(pool, key):
            return SimpleNamespace(depth=12)
        monkeypatch.setattr(L, "context", context)
        assert [asyncio.run(L.path_depth(None, "own", d)) for d in (None, 9, 12, 20)] == [None, 12, 12, 20]

        async def broken(pool, key):
            raise L.LiveError("그래프 없음")
        monkeypatch.setattr(L, "context", broken)
        assert asyncio.run(L.path_depth(None, "own", 9)) == 9

    def test_the_same_query_is_asked_twice(self, monkeypatch):
        """양쪽에 같은 문장을 보내고, 추론 쪽은 겹치는 행을 먼저 둔다 — 더 나온 행에만 표시가 붙는다."""
        asked = []

        async def select(conn, sp, text, *, layers=None, **_):
            asked.append((text, layers))
            cell = lambda s: [{"short": s, "kind": "uri"}]      # noqa: E731
            return {"columns": ["clause"], "rows": [cell(s) for s in (["d:B"] if layers else ["d:C", "d:A", "d:B"])], "sql": "SELECT …", "elapsed_ms": 3}
        monkeypatch.setattr(X.G, "select", select)
        example = X.infer_examples("d:XB_a2-10_p1", "「예시」 제2-10조제1항")[0]
        got = asyncio.run(X.infer(None, None, example))
        assert asked == [(example["sparql"], X.ASSERTED), (example["sparql"], None)] and "INF" not in X.ASSERTED
        assert [r[0]["t"] for r in got["plain"]["rows"]] == ["d:B"] and not any(got["plain"]["new"])
        assert [(r[0]["t"], n) for r, n in zip(got["inferred"]["rows"], got["inferred"]["new"], strict=True)] == [("d:B", False), ("d:A", True), ("d:C", True)]
        assert (got["plain"]["count"], got["inferred"]["count"], got["inferred"]["added"]) == (1, 3, 2)

    def test_a_failed_side_is_not_an_empty_answer(self, monkeypatch):
        async def select(conn, sp, text, *, layers=None, **_):
            if layers:
                raise X.G.DiError("SPARQL 실행 오류: DPY-4024: call timeout")
            return {"columns": ["doc"], "rows": [[{"short": "d:A", "kind": "uri"}]], "sql": "", "elapsed_ms": 1}
        monkeypatch.setattr(X.G, "select", select)
        got = asyncio.run(X.infer(None, None, X.infer_examples("", "")[0]))
        assert got["plain"] == {"ok": False, "error": X.TOO_LONG} and got["inferred"]["new"] == [False] and got["inferred"]["added"] == 0

    def test_the_queries_are_reads_and_use_the_vocabulary(self):
        got = X.infer_examples("d:XB_a2-10_p1", "「예시」 제2-10조제1항")
        assert [x["index"] for x in got] == list(range(4)) and "제2-10조제1항" in got[0]["title"] and "d:XB_a2-10_p1" in got[0]["sparql"]
        assert len(X.infer_examples("", "")) == 3
        for x in got:
            X.rdf.check_sparql(x["sparql"])
            assert {w for w in re.findall(r"(?<![\w?]):(\w+)", x["sparql"])} <= {p.name for p in O.PROPS} | {n for n, _, _ in O.NORM_CLASSES} and not leaks(x["title"])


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


class TestCardHeadlines:
    """왼쪽 열 「개정된 외부 규정」 — 변경마다의 한 줄과, 개정 조항이 어느 개정의 것인지."""

    @staticmethod
    def row(node: str, unit: str, which: str = "sample") -> dict:
        r, _, b, _, _ = material(which)
        return next(x for x in L._card(card(node, which), b, r.changes)["rows"] if x["unit"] == f"d:{unit}")

    @pytest.mark.parametrize("node, unit, type_, text", [
        ("XB_a2-8b2", "XB_a2-8b2_p2", "신설", "온라인 투자광고 점검 주기(연 1회 이상)"),          # 요건의 이름과 원문의 값
        ("XS_a2", "XS_a2_i7", "신설", "용어 「온라인 매체」"), ("XS_a12", "XS_a12_p4", "신설", "온라인 채널 운영자의 확인"),
        ("XB_a2-1", "XB_a2-1_i3", "개정", "용어 정의, 용어 명칭 — 「광고를」 → 「광고와 그 밖의 홍보물을」 외 1곳"),
        ("XS_a12", "XS_a12_p2", "개정", "의무 강화 — 「받을 수 있다」 → 「받아야 한다」"),                            # 이름이 없으면 변경의 성격과 바뀐 문구
        ("XS_a30", "XS_a30_i4", "번호 변경", "제4호 → 제5호")])
    def test_one_line_per_change(self, node, unit, type_, text):
        assert self.row(node, unit)["heads"] == [{"type": type_, "text": text}]

    def test_the_first_words_stand_in_when_nothing_has_a_name(self):
        r, _, b, cards, _ = material()
        for c in cards:
            for x in L._card(c, b, r.changes)["rows"]:
                assert x["heads"] and all(h["text"] and h["type"] in W.CHANGE_TYPES.values() for h in x["heads"]), x["name"]
                assert len(x["heads"]) == len(x["types"])
                assert all(len(h["text"]) <= 90 and not leaks(h["text"]) for h in x["heads"])
        long = next(h["text"] for x in L._card(card("XS_a20b2"), b, r.changes)["rows"] for h in x["heads"])
        assert long.endswith("…") and b.unit("d:XS_a20b2").text.replace("\n", " ").find(long[:12]) >= 0

    @pytest.mark.parametrize("old, new, text", [
        ("검토 결과를 이사회에 보고한다.", "검토 결과를 연 1회 이상 이사회에 보고한다.", "「연 1회 이상」 추가"),
        ("검토 결과를 서면으로 이사회에 보고한다.", "검토 결과를 이사회에 보고한다.", "「서면으로」 삭제"),
        ("제7조제4항에 따른 기간을 말한다.", "제7조제5항에 따른 기간을 말한다.", "「제7조제4항에」 → 「제7조제5항에」"),       # 숫자만 바뀌면 붙어 있는 말까지
        ("주식의 매매와 주식의 보유를 신고한다.", "증권의 매매와 증권의 보유를 신고한다.", "「주식의」 → 「증권의」 외 1곳"),
        ("검토 결과를 보고한다.", "검토 결과를 보고한다.", ""),
        ("회사는 매년 계획을 세운다.", "담당 부서가 정한 절차에 따라 위원회는 필요한 때 점검을 실시하고 기록을 남긴다.", "")])        # 거의 새로 쓴 글은 한 곳으로 말할 수 없다
    def test_the_words_that_changed_most(self, old, new, text):
        assert W.changed_words(old, new) == text

    def test_an_article_with_only_a_title_is_named_by_it(self):
        r, _, b, _, _ = material()
        c = next(c for c in r.changes if c.type == "Added")
        bare = dataclasses.replace(b, units={**b.units, c.unit: dataclasses.replace(b.unit(c.unit), title="성과보상체계")}, reqs={}, terms={},
                                   changes={**b.changes, c.key: dataclasses.replace(b.changes[c.key], new_text="", old_text="")})
        assert W.headlines(bare, c.unit, [c]) == [{"type": "신설", "text": "성과보상체계"}]

    @pytest.mark.parametrize("note, text", [
        ("값: 5영업일 이내 → 7영업일 이내", "{} 5영업일 이내 → 7영업일 이내"), ("값: 5영업일 → 7영업일 · 의무: 「통보하여야 한다」", "{} 5영업일 → 7영업일"),
        ("새로 정한 값: 7영업일", "신규 기준 7영업일"), ("", "기준 수치 — 「3영업일」 → 「7영업일」")])
    def test_a_changed_value_is_shown_before_and_after(self, note, text):
        r, _, b, _, _ = material()
        c = next(c for c in r.changes if c.unit == "d:XB_a2-10_p1")
        label = next(q.label for q in b.reqs.values() if q.unit == c.unit and q.value is not None)
        noted = dataclasses.replace(b, changes={**b.changes, c.key: dataclasses.replace(b.changes[c.key], note=note)})
        assert W.headlines(noted, c.unit, [c]) == [{"type": "개정", "text": text.format(label)}]

    def test_a_card_knows_its_revisions_and_the_nature_of_its_changes(self):
        r, _, b, cards, _ = material()
        got = {c.node: L._card(c, b, r.changes) for c in cards}
        assert got["d:XB_a2-10"]["aspects"] == ["기준 수치"] and got["d:XB_a2-10"]["revisions"] == ["d:rev_xb_1"]
        assert got["d:XS_a20"]["revisions"] == ["d:rev_xs_1", "d:rev_xs_2"]      # 두 개정에 걸쳐 바뀐 조
        assert {k for c in got.values() for k in c["revisions"]} == {c.revision for c in r.changes}



# ── ⑨ 개정안과 보고서는 화면에 있는 분석의 것이다 ─────────────────────────────
class TestService:
    """`di_live` 의 흐름 — DB 대신 메모리에 저장하고, 개정안은 규칙이 쓰는 것만 만든다."""
    BUILT = "2026-12-24T01:02:03Z"

    @pytest.fixture
    def live(self, monkeypatch):
        r, a, b, cards, _ = material()
        row = L.T.GraphRow("s", "DI_S", "세트", "READY", "", "", self.BUILT, None, True, 7)
        c = L.Context(row, r, SimpleNamespace(book=b, answers=a, graph=row), cards, "O", {}, {}, None, 9)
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

        async def listing(conn, key, kind, **kw):
            return [dataclasses.replace(x, payload=None) for x in reversed(saved) if x.kind == kind]

        async def save(conn, key, kind, payload, *, subject=(), status="OK", elapsed_ms=0, graph_built_at="", **kw):
            saved.append(L.R.Run(len(saved) + 1, kind, "", "", list(subject), status, elapsed_ms, graph_built_at, False, "", f"2026-12-24T02:00:{len(saved):02d}Z", json.loads(json.dumps(payload, ensure_ascii=False))))
            return len(saved)

        async def docs(conn, key):
            await asyncio.sleep(0)                                    # 여기서 다른 실행이 끼어들 수 있다
            return [e.doc for e in EXTRACTED()]
        for where, name, fn in ((L, "context", context), (L, "row", graph), (L.A, "run", run), (L.R, "latest", latest), (L.R, "read", read), (L.R, "listing", listing), (L.R, "save", save), (L.T, "read_docs", docs), (L, "ChatPool", Chat)):
            monkeypatch.setattr(where, name, fn)
        return SimpleNamespace(pool=Pool(), saved=saved, row=row, book=b)

    def test_only_the_analysed_revision_is_drafted(self, live):
        """2026-12-24: 개정 하나만 분석해도 개정안은 개정 전부로 만들고 있었다."""
        one = asyncio.run(L.impact(live.pool, "s", ["d:rev_xs_1"]))
        todo = {i["node"] for i in one["view"]["items"] if i["action"] in E.TO_DO}
        got = asyncio.run(L.advice(live.pool, "s"))
        assert todo and set(got["advice"]["items"]) == todo and not got["advice_run"]["outdated"] and live.saved[-1].payload["revisions"] == ["d:rev_xs_1"]
        everything = asyncio.run(L.impact(live.pool, "s", list(live.book.revisions)))
        want = {i["node"] for i in everything["view"]["items"] if i["action"] in E.TO_DO}
        assert live.saved[-1].subject == [] and set(everything["advice"]["items"]) == todo < want and not everything["advice_run"]["outdated"]      # 전부 고른 것 = 고르지 않은 것. 나머지는 아직 없다
        with pytest.raises(L.LiveError, match="정비 목록에 없는"):
            asyncio.run(L.advice(live.pool, "s", ["d:없음_a1"]))

    def test_the_methods_that_take_a_card_are_narrowed_to_the_named_rule_alike(self, live, monkeypatch):
        """질문이 내규의 이름을 들면 벡터와 온톨로지의 답과 정답 대조를 같은 내규로 좁힌다 — 온톨로지 방식만 좁히면 비교가 아니다."""
        r, a, b, cards, ran = material()
        [c] = [c for c in cards if c.node == "d:XB_a2-10"]
        picks = lambda: [C.Pick(n, k) for n, k in (("d:G03_a7", C.FIX), ("d:M02_n12", C.FIX), ("d:R01_a4", C.CHECK))]      # noqa: E731

        async def gather(key, extra=()):
            return SimpleNamespace(queries=ran, answers=a, book=b, elapsed_ms=5, graph=live.row)

        async def truth(conn, key):
            return {"group": [TestScore.GROUP]}

        async def guess(x, book, ask, tool, *, question="", tell=None):
            step = {"key": "pick", "label": "조항 판정", "picks": [{"node": p.node, "action": p.action} for p in picks()]}
            tell({**step, "status": "done"})
            return C.Answer(C.VECTOR, x.node, picks(), [C.Pick("d:M01_n20", C.CHECK)], text="답", steps=[step])
        for where, name, fn in ((L.A, "gather", gather), (L.J, "truth", truth), (L.Y, "space_of", lambda row: SimpleNamespace(iri=IRI)), (L.C, "vector", guess)):
            monkeypatch.setattr(where, name, fn)
        for method in (C.VECTOR, C.ONTOLOGY):
            told: list = []

            def run(tell=told.append, method=method, **kw):
                return asyncio.run(L.compare(live.pool, "s", method=method, question="심사 기한은?", cards=[c.node], tell=tell, **kw))["answers"][0], live.saved[-1].payload
            whole, saved = run()
            assert {"d:G03_a7", "d:M02_n12"} <= {p["node"] for p in whole["picks"]} and whole["score"]["want_fix"] == 2 and saved["docs"] == [] and "focus" not in [s["key"] for s in whole["steps"]]
            assert "asked" not in saved and run(asked={"ms": 1600, "calls": 5, "cards": [c.node, "d:없는_조항"]})[1]["asked"] == {"ms": 1600, "calls": 5, "cards": [c.node]}
            told.clear()
            one, saved = run(docs=["G03", "XB", "없는 문서"])                                           # 외부 규정과 모르는 코드는 대상 내규가 아니다
            assert saved["docs"] == [{"code": "G03", "title": "투자광고 심의 지침"}] and {b.unit(p["node"]).doc for p in one["picks"] + one["near"]} == {"G03"}
            assert (one["score"]["want_fix"], one["score"]["missed_fix"], one["score"]["wrong"]) == (1, [], []) and one["score"]["want_check"] == 1
            assert one["steps"][-1]["key"] == "focus" and one["steps"][-1]["detail"] == f"선정 조항 {len(whole['picks'])}건 중 {len(one['picks'])}건"
            assert {b.unit(p["node"]).doc for d in told for p in d.get("picks", [])} <= {"G03"} and all(d["card"] in ("", c.node) for d in told)      # 실행하는 동안에도

    def test_select_ai_takes_only_the_question(self, live, monkeypatch):
        """질의 분석이 고른 것(개정 조항, 종류, 대상 내규)을 함께 보내도 쓰지 않는다. 답은 개정 조항마다 나뉘어 오고, 다른 조항의 정답을 골랐다고 틀린 것으로 세지 않는다."""
        seen, told = [], []
        other = {"node": "XS_a30", "fix": {"M02_n12": {"how": "cite", "fact": "x", "why": ""}}, "check": {}}

        async def truth(conn, key):
            return {"group": [{**TestScore.GROUP, "fix": {k: v for k, v in TestScore.GROUP["fix"].items() if k != "M02_n12"}}, other]}

        async def guess(question, cards, book, ask, tool, *, tell=None):
            seen.append((question, len(cards), tool.profile))
            tell({"key": "pick", "label": "조항 판정", "status": "done"})
            picks = [C.Pick("d:G03_a7", C.FIX), C.Pick("d:M02_n12", C.FIX)]
            return [C.Answer(C.NLP, "d:XB_a2-10", picks, text="답", calls=4, steps=[{"key": "pick"}]), C.Answer(C.NLP, "d:XS_a30", picks)]
        for where, name, fn in ((L.J, "truth", truth), (L.C, "nlp", guess)):
            monkeypatch.setattr(where, name, fn)
        got = asyncio.run(L.compare(live.pool, "s", method=C.NLP, question="심사 기한은?", cards=["d:XB_a2-1"], kind="order", docs=["R01"], asked={"ms": 1, "calls": 5, "cards": []}, tell=told.append))
        assert seen == [("심사 기한은?", 8, "DIA_S_PROFILE")] and told == [{"card": "", "key": "pick", "label": "조항 판정", "status": "done"}]
        assert got["cards"] == ["d:XB_a2-10", "d:XS_a30"] and (got["text"], got["calls"], got["kind"], got["kind_label"], got["docs"]) == ("답", 4, "", "", []) and "asked" not in got
        a, b = (x["score"] for x in got["answers"])
        assert a["fix"] == ["d:G03_a7"] and b["fix"] == ["d:M02_n12"] and a["wrong"] == b["wrong"] == [] and "d:M02_n12" in a["allowed"]

        async def none(question, cards, book, ask, tool, *, tell=None):
            return [C.Answer(C.NLP, "", text="관련된 개정이 없습니다.")]
        monkeypatch.setattr(L.C, "nlp", none)
        got = asyncio.run(L.compare(live.pool, "s", method=C.NLP, question="휴가 규정은?", cards=[]))
        assert (got["cards"], got["status"], got["text"], got["answers"][0]["score"]) == ([], "OK", "관련된 개정이 없습니다.", None)

    def test_the_gists_are_made_once(self, live, monkeypatch):
        """요지는 그래프마다 한 번만 만들어 질의 분석과 벡터 방식이 함께 쓴다. 만들지 못했으면 다음에 다시 만들고, 요지 없이도 돌아간다."""
        made, seen = [], []

        async def gists(cards, ask):
            made.append(len(cards))
            if len(made) == 1:
                raise RuntimeError("DPY-6005: 접속")
            return {cards[0].node: "요지: 하나"}

        async def understand(question, cards, ask, rules):
            seen.append((dict(rules), [c.gist for c in cards if c.gist]))
            return K.Asked(question, "fix", [cards[0].node], ["G03"])

        async def vector(x, book, ask, find, *, question="", tell=None):
            seen.append(({}, [x.gist] if x.gist else []))
            return C.Answer(C.VECTOR, x.node)

        async def truth(conn, key):
            return None
        for where, name, fn in ((L.K, "gists", gists), (L.K, "understand", understand), (L.C, "vector", vector), (L.J, "truth", truth)):
            monkeypatch.setattr(where, name, fn)

        async def three():
            got = [await L.ask(live.pool, "s", "심의 지침은?") for _ in range(2)]
            await L.compare(live.pool, "s", method=C.VECTOR, question="심의 지침은?", cards=got[0]["cards"])
            return got
        got = asyncio.run(three())
        assert made == [8, 8] and [g for _, g in seen] == [[], ["요지: 하나"], ["요지: 하나"]]
        assert got[0]["docs"] == [{"code": "G03", "title": "투자광고 심의 지침"}] and got[0]["kind_label"] == "개정 대상"
        assert seen[0][0]["R01"] == "내부통제기준" and not any(d.startswith("X") for d in seen[0][0])                # 내규의 이름만 준다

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
        listed = {i["node"] for i in one["view"]["items"] if i["action"] in E.TO_DO}
        assert said.count("## 개정 검토 의견") == len(listed & set(drafts)) < len(drafts) and "재생성 필요" not in said and "개정안 미생성" not in said
        live.saved[1].payload["by_node"].pop("d:M02_n12")
        asyncio.run(L.impact(live.pool, "s"))
        assert "개정안 미생성 1건" in asyncio.run(L.report(live.pool, "s"))
        live.saved[-1] = dataclasses.replace(live.saved[-1], graph_built_at="2026-12-23T00:00:00Z")
        assert "영향도 분석 재실행 필요" in asyncio.run(L.report(live.pool, "s"))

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

    def test_a_narrower_analysis_keeps_the_drafts(self, live):
        """2026-12-24: 개정 하나만 골라 분석하고 한 조를 재생성하면 앞서 만든 나머지 개정안이 사라지고, 그 조는 상위 내규의 개정안을 못 봐 외부의 값을 그대로 적었다."""
        asyncio.run(L.impact(live.pool, "s"))
        whole = asyncio.run(L.advice(live.pool, "s"))["advice"]["items"]
        one = asyncio.run(L.impact(live.pool, "s", ["d:rev_xb_1"]))
        kept, first = one["advice"]["items"], live.saved[1].payload["by_node"]["d:G03_a7"]["made_at"]
        assert {i["node"] for i in one["view"]["items"] if i["action"] in E.TO_DO} == {"d:G03_a5", "d:G03_a7", "d:M02_n12", "d:M02_n15"} and not one["advice_run"]["outdated"]
        assert set(kept) == {"d:G03_a7", "d:M02_n12"} and all(kept[n] == whole[n] for n in kept)               # G03 제5조는 다른 개정의 사유도 있었다. M02 15 는 그 조의 개정안을 보고 쓴 것이다
        time.sleep(1.1)
        again = asyncio.run(L.advice(live.pool, "s", ["d:M02_n12"]))["advice"]["items"]
        assert set(again) == set(kept) and again["d:G03_a7"] == kept["d:G03_a7"] and again["d:M02_n12"]["table"] == kept["d:M02_n12"]["table"]
        assert again["d:M02_n12"]["made_at"] > first == again["d:G03_a7"]["made_at"]                            # 새로 쓴 것만 때가 바뀐다
        told: list = []
        more = asyncio.run(L.advice(live.pool, "s", ["d:M02_n15"], told.append))["advice"]["items"]
        assert set(more) == {*kept, "d:G03_a5", "d:M02_n15"} and [x["node"] for x in told[0]["todo"]] == ["d:G03_a5", "d:M02_n15"]      # 먼저 써야 하는 상위 조부터
        back = asyncio.run(L.impact(live.pool, "s"))["advice"]["items"]
        assert set(back) == set(whole) and back["d:M02_n12"]["made_at"] == again["d:M02_n12"]["made_at"]        # 전부로 돌아와도 나머지 조의 것이 남아 있다

    def test_a_draft_that_missed_its_upper_rule_is_passed_over(self, live):
        """상위 조의 개정안 없이 저장된 것(고치기 전에 만들어진 것)은 건너뛰고 앞의 온전한 것을 쓴다."""
        asyncio.run(L.impact(live.pool, "s"))
        whole = asyncio.run(L.advice(live.pool, "s"))["advice"]["items"]
        full = live.saved[-1]
        wrong = {**full.payload["by_node"]["d:M02_n12"], "head": "상위 내규를 못 본 값"}
        live.saved.append(dataclasses.replace(full, run_id=len(live.saved) + 1, payload={**full.payload, "by_node": {"d:M02_n12": wrong}, "ripples": [], "revisions": ["d:rev_xb_1"]}))
        got = asyncio.run(L.last_impact(live.pool, "s"))
        assert got["advice"]["items"] == whole and got["advice_run"]["run_id"] == full.run_id

    def test_drafts_of_an_older_graph_are_marked(self, live):
        asyncio.run(L.impact(live.pool, "s"))
        asyncio.run(L.advice(live.pool, "s"))
        live.saved[-1] = dataclasses.replace(live.saved[-1], graph_built_at="2026-12-23T00:00:00Z")
        got = asyncio.run(L.last_impact(live.pool, "s"))
        assert got["advice"]["items"] and got["advice_run"]["outdated"]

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
