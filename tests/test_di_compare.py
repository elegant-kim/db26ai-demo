"""문서 변경 영향도 분석 — 세 방식 비교(`app/di_compare.py`), 벡터 검색과의 연결(`app/di_vector.py`), 정답표와의 비교(`app/di_compare_score.py`). DB 도 LLM 도 없이.

지키는 것: ① 벡터와 온톨로지는 개정 조항마다 돌고 Select AI 에는 질문 원문만 간다 ② 앞의 두 방식에는 쿼리가 가져온 조항의 글만 들어간다(Select AI = 만들어진 SQL 의
결과, AI Vector Search = 유사도 상위) ③ SQL 이 실패했거나 LLM 이 답하지 못한 것은 「없다」 가 아니라 오류다 ④ 온톨로지의 답은 영향 분석의 결과 그대로이고, 벡터 검색이 더 고른
것은 섞이지 않는다 ⑤ 방식마다의 과정(단계, 쿼리, 리턴 결과)이 남는다 ⑥ 조항 단위로 자른 청크가 빠짐없이 제 조로 돌아온다 ⑦ 정답표로 세는 법.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import asdict, replace
from functools import cache
from pathlib import Path

import di_infer as I
import pytest

from app import di_advice as V
from app import di_book as B
from app import di_compare as C
from app import di_compare_score as SC
from app import di_impact as E
from app import di_nlsql as N
from app import di_prompts as P
from app import di_vector as Z
from app.di_manuscript import Corpus
from app.di_pdftext import from_text
from app.di_split import split
from app.vector_search import chunk_text_python

SEED = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"


@cache
def corpus() -> Corpus:
    return Corpus.load(str(SEED))


@cache
def book() -> B.Book:
    return I.book(corpus())


@cache
def result() -> E.Result:
    return E.analyze(I.Graph(corpus().facts("sample")).answers(E.NEEDS), book())


@cache
def card(node: str = "XB_a2-10") -> C.Card:
    return next(c for c in C.cards(result().changes, book()) if c.node == f"d:{node}")


def number(prompt: str, name: str) -> str:
    """질문에서 그 조에 붙은 번호."""
    return re.search(rf"^\[(A\d+)\] [^\n]*{re.escape(name)}$", prompt, re.M).group(1)


class LLM:
    """정해 둔 답을 주는 LLM — 질문의 글을 받아 답을 만드는 함수. 받은 질문을 모아 둔다."""

    def __init__(self, choose, rewrite="협회 심사결과를 통보받는 기한"):
        self.choose, self.rewrite, self.asked = choose, rewrite, []

    async def ask(self, prompts, effort):
        return [self.one(p) for p in prompts]

    def one(self, prompt):
        self.asked.append(prompt)
        got = self.rewrite if prompt.startswith(P.COMPARE_REWRITE) else self.choose(prompt)
        return got if isinstance(got, (str, Exception)) else json.dumps(got, ensure_ascii=False)


def finder(*rankings, then=None):
    """정해 둔 순위를 돌려주는 검색. 문장이 순위보다 많으면 마지막 순위를 되풀이한다. then = 두 번째 부를 때부터의 순위."""
    asked = []

    async def find(queries):
        asked.append(list(queries))
        now = then if then is not None and len(asked) > 1 else rankings
        rows = [now[min(i, len(now) - 1)] for i in range(len(queries))]
        return [[Z.Hit(f"d:{n}", round(0.9 - 0.01 * i, 4), i, 1, "") for i, n in enumerate(r)] for r in rows]

    find.asked = asked
    return find


SQL = "SELECT c.CLAUSE_ID, d.TITLE, c.MARKER, c.BODY FROM DIA_CLAUSE c JOIN DIA_DOC d ON d.DOC_ID = c.DOC_ID WHERE c.BODY LIKE '%영업일%' OR c.TITLE LIKE '%긴급%'"


class Sql:
    """정해 둔 조항을 돌려주는 Select AI 도구. then = 연관 조항을 찾는 SQL 이 돌려줄 조항(없으면 같은 것), failed = 실행이 차례로 낼 오류(다 쓰면 성공한다), made = 만들 때 낼 오류."""

    def __init__(self, *nodes, then=None, failed=(), made=None):
        self.nodes, self.then, self.failed, self.made, self.asked, self.ran = nodes, nodes if then is None else then, list(failed), made, [], []

    async def context(self, question):
        return {"profile": "DIA_S_PROFILE", "model": "m", "tables": ["DIA_DOC", "DIA_CLAUSE"], "comments": 3, "annotations": 2, "instructions": "", "source": "DIA_S_GLOSSARY",
                "terms": [{"term": "우리 내규", "definition": "INTERNAL = 1"}], "prompt": "[SYSTEM]\n조립한 글"}

    def call(self, question):
        return f"GENERATE('{question}')"

    def where(self, node):
        return f"ADDR = '{node}'"

    async def make(self, prompt):
        self.asked.append(prompt)
        if self.made:
            raise N.SqlError(self.made)
        return SQL

    async def run(self, sql):
        self.ran.append(sql)
        if self.failed and (e := self.failed.pop(0)):
            raise N.SqlError(e)
        rows = [f"d:{n}" if n else "" for n in (self.then if self.asked[-1].startswith(P.COMPARE_CITING) else self.nodes)]
        return N.Rows(["CLAUSE_ID", "TITLE", "MARKER", "BODY"], [(i, "", "", "") for i, _ in enumerate(rows)], rows)


def nlp(llm, sql, *, question="심사 신청은 며칠 전까지 해야 하나?", cards=None, tell=None) -> list[C.Answer]:
    return asyncio.run(C.nlp(question, cards or [card()], book(), llm.ask, sql, tell=tell))


# ── ① 묻는 단위 ──────────────────────────────────────────────────────────────
class TestCards:
    def test_one_question_for_each_revised_external_article(self):
        cs = C.cards(result().changes, book())
        assert [c.node[2:] for c in cs] == ["XB_a2-1", "XB_a2-8b2", "XB_a2-10", "XS_a2", "XS_a12", "XS_a20", "XS_a20b2", "XS_a30"]
        inside = {k for c in cs for k in c.changes}
        rest = [c for c in result().changes if c.key not in inside]
        assert all(book().unit(book().line(c.unit)[-1]).kind == "Addendum" for c in rest)      # 빠진 것은 부칙뿐이다

    def test_the_text_before_and_after_is_in_the_question(self):
        text = card().text
        assert text.startswith("「협회 업무규정(예시)」 제2-10조(투자광고의 심사)")
        assert "개정 전: 협회는 회사가 심사를 신청한 날부터 3영업일 이내에" in text and "개정 후: 협회는 회사가 심사를 신청한 날부터 7영업일 이내에" in text

    def test_a_moved_number_shows_both_numbers_and_a_deleted_item_only_the_old(self):
        moved, gone = card("XS_a30").text, card("XS_a20").text
        assert "- 번호 변경 제30조제4호 → 제30조제5호" in moved and "- 신설 제30조제4호" in moved
        assert "- 삭제 제20조제2항제1호\n" in gone


# ── ② Select AI ──────────────────────────────────────────────────────────
class TestNlp:
    ABOUT = "제2-10조제1항 개정"

    def test_select_ai_gets_only_the_question(self):
        """질문을 고쳐 쓰거나 개정 내용을 덧붙이지 않는다 — 테이블의 뜻과 업무 용어는 프로필에 등록되어 있다."""
        sql = Sql("G03_a7_p1")
        [got] = nlp(LLM(lambda p: {"revisions": [self.ABOUT], "items": []}), sql)
        assert sql.asked == ["심사 신청은 며칠 전까지 해야 하나?"] and got.steps[1]["call"] == "GENERATE('심사 신청은 며칠 전까지 해야 하나?')"
        first = got.steps[0]
        assert first["key"] == "context" and first["result"]["terms"][0]["term"] == "우리 내규" and first["prompt"].startswith("[SYSTEM]") and "prompt" not in first["result"]
        assert "gist" not in json.dumps(got.steps)

    def test_only_what_the_sql_returned_is_read(self):
        def choose(p):
            a, b = number(p, "제7조(심사 신청)"), number(p, "제11조(긴급 광고의 특례)")
            return {"revisions": [self.ABOUT], "items": [{"id": b, "action": "check", "why": "특례"}, {"id": f"[{a}]", "action": "fix", "why": "기한", "change": "7영업일로"}, {"id": a, "action": "check"},
                                                         {"id": "A9999", "action": "fix"}, {"id": "여비 규정 제3조", "action": "fix"}, {"id": b, "action": "keep"}], "answer": f"{a}의 신청 기한을 고친다."}
        llm = LLM(choose)
        [got] = nlp(llm, Sql("G03_a11", "G03_a7_p1", "G03_a7", "R01_ad1", then=()))
        assert got.card == card().node and [(p.node, p.action, p.change) for p in got.picks] == [("d:G03_a7", "fix", "7영업일로"), ("d:G03_a11", "check", "")]      # 고칠 것부터, 모르는 조항과 모르는 조치는 버린다
        [prompt] = llm.asked
        head, body = prompt.split("[회사의 내규 조항]")
        assert len(re.findall(r"^\[A\d+\]", body, re.M)) == 2 and "5영업일" not in body and "3영업일 전까지" in body                      # 리턴된 조의 글만, 전부
        assert "심사 신청은 며칠 전까지 해야 하나?" in head and card().full in head and "7영업일 이내에" in head                              # 판정에는 개정 전후의 글을 준다
        assert [(f.node, f.rows, f.rank, f.given) for f in got.found] == [("d:G03_a7", 2, 0, True), ("d:G03_a11", 1, 0, True)]           # 조 단위로 모은다 — 부칙은 빼고, 순위는 없다
        assert "영업일" in got.found[0].terms and "긴급" in got.found[1].terms
        assert (got.calls, got.error, got.text) == (3, "", "「투자광고 심의 지침」 제7조의 신청 기한을 고친다.")

    def test_many_articles_are_judged_in_groups(self, monkeypatch):
        """한꺼번에 물으면 빠뜨린다 — `CHUNK` 개 조씩 나눠 묻고 합친다. 일부 묶음의 답을 받지 못하면 받은 것은 남기고 알린다."""
        monkeypatch.setattr(C, "CHUNK", 12)
        nodes = [u.node[2:] for u in Z.tops_of(book())][:20]

        def choose(p):
            if p.startswith(P.COMPARE_NEXT):
                return {"items": []}
            code = re.search(r"^\[(A\d+)\]", p.split("[회사의 내규 조항]")[1], re.M).group(1)
            return {"revisions": [self.ABOUT], "items": [{"id": code, "action": "fix", "why": "기한"}], "answer": "답"}
        llm = LLM(choose)
        [got] = nlp(llm, Sql(*nodes, then=()))
        asked = [re.findall(r"^\[(A\d+)\]", p.split("[회사의 내규 조항]")[1], re.M) for p in llm.asked]
        assert [len(x) for x in asked] == [10, 10] and len({c for x in asked for c in x}) == 20 and len(got.picks) == 2 and not got.error
        broken = LLM(lambda p: choose(p) if len(broken.asked) % 2 else RuntimeError("ORA-20429: 할당량"))
        [got] = nlp(broken, Sql(*nodes, then=()))
        assert len(got.picks) == 1 and "2개 가운데 1개를 판정하지 못했습니다" in got.error

    def test_the_answer_is_divided_among_the_revisions_it_names(self):
        """질문 하나가 개정 조항 둘에 걸리면 사유에 적힌 조항으로 나눈다. 적지 않은 것은 둘 다에, 과정과 시간은 첫 답에만."""
        two = [card(), card("XS_a30")]

        def choose(p):
            if p.startswith(P.COMPARE_NEXT):
                return {"items": [{"id": number(p, "12. 광고 일정 수립"), "why": "제7조를 따른다"}]}
            return {"revisions": ["제2-10조 개정", "제30조제4호 신설"], "answer": "답",
                    "items": [{"id": number(p, "제7조(심사 신청)"), "action": "fix", "why": "제2-10조의 기한이 바뀌었다"}, {"id": number(p, "제11조(긴급 광고의 특례)"), "action": "check", "why": "특례"}]}
        got = nlp(LLM(choose), Sql("G03_a7", "G03_a11", then=("M02_n12",)), cards=two)
        assert [(a.card, [p.node for p in a.picks]) for a in got] == [(two[0].node, ["d:G03_a7", "d:G03_a11", "d:M02_n12"]), (two[1].node, ["d:G03_a11"])]
        assert [bool(a.steps) for a in got] == [True, False] and [a.calls for a in got] == [got[0].calls, 0] and got[1].text == ""

    def test_a_question_about_no_revision_has_no_card(self):
        [got] = nlp(LLM(lambda p: {"revisions": [], "items": [], "answer": "관련된 개정이 없습니다."}), Sql("G03_a7"), question="휴가 규정은?", cards=[card(), card("XS_a30")])
        assert (got.card, got.picks, got.text, got.error) == ("", [], "관련된 개정이 없습니다.", "")
        v = C.view(got, None, book())
        assert (v["card"], v["card_name"], v["picks"]) == ("", "", [])

    @staticmethod
    def _follow(answer):
        """제7조를 고친다고 고른 뒤, 연관 조항의 판정에는 answer 를 준다."""
        def choose(p):
            if p.startswith(P.COMPARE_NEXT):
                return answer(p) if callable(answer) else answer
            return {"revisions": ["제2-10조"], "items": [{"id": number(p, "제7조(심사 신청)"), "action": "fix", "why": "기한", "change": "9영업일 전까지"}, {"id": number(p, "제11조(긴급 광고의 특례)"), "action": "check"}]}
        return LLM(choose)

    def test_what_cites_the_article_to_fix_is_asked_with_one_more_question(self):
        """개정된 글의 낱말이 없는 조항은 첫 SQL 에 걸리지 않는다 — 개정 대상을 인용한 조항을 같은 프로필로 한 번 더 묻는다."""
        llm = self._follow(lambda p: {"items": [{"id": number(p, "12. 광고 일정 수립"), "why": "제7조의 기한을 따른다"}, {"id": number(p, "제11조(긴급 광고의 특례)"), "why": "특례"}]})
        sql, told = Sql("G03_a7_p1", "G03_a11", then=("G03_a7", "G03_a11", "M02_n12-1", "M02_n15")), []
        [got] = nlp(llm, sql, tell=told.append)
        assert [(p.node, p.action, p.via) for p in got.picks] == [("d:G03_a7", "fix", ""), ("d:G03_a11", "check", ""), ("d:M02_n12", "check", "d:G03_a7")]      # 이미 고른 것은 그대로
        [_, follow] = sql.asked
        assert follow == f"{P.COMPARE_CITING}\n- 「투자광고 심의 지침」 제7조 (ADDR = 'd:G03_a7')"
        [_, prompt] = llm.asked
        listed = prompt.split("[다른 내규 조항]")[1]
        assert "제7조(심사 신청)" not in listed and "12. 광고 일정 수립" in listed and "제11조(긴급 광고의 특례)" in listed      # 고칠 조항 자신은 다시 묻지 않는다
        assert [(s["key"], s["label"]) for s in got.steps[4:]] == [("next_make", "연관 조항 SQL 생성"), ("next_run", "연관 조항 조회"), ("next_pick", "연관 조항 판정")] and all(s["how"] and s["fn"] for s in got.steps)
        assert got.steps[-1]["detail"] == "3개 조 입력, 연동 확인 1건 추가" and got.steps[-2]["result"]["count"] == 4
        assert (got.calls, got.error) == (4, "") and [f.node for f in got.found] == ["d:G03_a7", "d:G03_a11", "d:M02_n12", "d:M02_n15"]
        assert [(t["key"], t["status"]) for t in told] == [(s["key"], st) for s in got.steps for st in ("running", "done")]
        assert [(p["name"], p["action"]) for p in told[7]["picks"]] == [("「투자광고 심의 지침」 제7조", "fix"), ("「투자광고 심의 지침」 제11조", "check")]      # 첫 판정은 끝나는 대로 알린다

    def test_what_was_chosen_stays_when_the_second_sql_fails(self):
        [got] = nlp(self._follow({"items": []}), Sql("G03_a7", "G03_a11", failed=[None, *["ORA-00904: 없는 열"] * C.TRIES]))
        assert [p.node for p in got.picks] == ["d:G03_a7", "d:G03_a11"] and "ORA-00904" in got.error
        [got] = nlp(self._follow(RuntimeError("ORA-20429: 할당량")), Sql("G03_a7", "G03_a11"))
        assert [p.node for p in got.picks] == ["d:G03_a7", "d:G03_a11"] and "개정 대상 1개 조 가운데 1개" in got.error

    def test_the_process_is_kept(self):
        [got] = nlp(LLM(lambda p: {"revisions": ["제2-10조"], "items": []}), Sql("G03_a7_p1"))
        assert [(s["key"], s["label"]) for s in got.steps] == [("context", "프로필 조회"), ("make", "SQL 생성"), ("run", "SQL 실행"), ("pick", "조항 판정")]
        assert got.steps[1]["query"] == {"lang": "sql", "text": SQL} and got.steps[1]["terms"] == ["영업일", "긴급"] and got.steps[1]["detail"] == "DIA_DOC, DIA_CLAUSE, 검색어 2개"
        [row] = got.steps[2]["result"]["rows"]
        assert (row["node"], row["terms"]) == ("d:G03_a7_p1", ["영업일"]) and got.steps[2]["result"]["count"] == 1

    def test_a_statement_that_fails_is_made_once_more_with_the_error(self):
        sql, llm = Sql("G03_a7", failed=["ORA-00904: 없는 열"]), LLM(lambda p: {"revisions": ["제2-10조"], "items": []})
        [got] = nlp(llm, sql)
        assert not got.error and got.calls == 3 and sql.asked[1].startswith(sql.asked[0]) and "ORA-00904: 없는 열" in sql.asked[1] and "ORA-00904" in got.steps[2]["detail"]
        for broken in (Sql("G03_a7", failed=["ORA-00904: 없는 열"] * C.TRIES), Sql(made="HTTP 429")):
            [got] = nlp(llm, broken)
            assert "SQL 실행 실패" in got.error and not got.picks and got.calls == C.TRIES
            assert [s["key"] for s in got.steps if s.get("failed")] == ["run"] * C.TRIES + ["stop"]      # 화면이 완료 표시를 붙이지 않는다

    def test_nothing_returned_is_said_without_asking_the_llm(self):
        llm = LLM(lambda p: {"items": []})
        [got] = nlp(llm, Sql("", "R01_ad1"))
        assert (got.text, got.error, llm.asked) == ("조회된 내규 조항이 없습니다.", "", [])

    def test_a_profile_that_is_not_registered_is_an_error(self):
        class NotThere(Sql):
            async def context(self, question):
                raise N.SqlError("Select AI 프로필이 등록되어 있지 않습니다: DIA_S_PROFILE")
        [got] = nlp(LLM(lambda p: {"items": []}), NotThere("G03_a7"))
        assert "등록되어 있지 않습니다" in got.error and got.steps[-1]["failed"] and not got.calls

    def test_what_the_llm_wrote_is_made_readable(self):
        """질문에서 붙인 번호와 이상한 줄표가 글에 섞여 온다 — 조항의 이름과 보통 글자로 바꾸고, 뒤의 조사는 이름의 받침에 맞춘다."""
        def choose(p):
            a, b, m = number(p, "제7조(심사 신청)"), number(p, "제11조(긴급 광고의 특례)"), number(p, "12. 광고 일정 수립")
            return {"items": [{"id": a, "action": "fix", "why": f"{b}이 {a}을 따른다. A4 용지에 적는다", "change": f"{m}\u201112.1 과 [{m}] 의 7\u202f영업일, 제2\u201110조. A9999 는 그대로"},
                              {"id": m, "action": "check", "why": f"{m} 12.1 은 {a}①과 같다", "change": f"{m} 12. 광고 일정 수립의 글과 {b} 제11조(긴급 광고의 특례)"}],
                    "answer": f"{m}은 고치고 {a}은 그대로 둔다"}
        [out] = nlp(LLM(choose), Sql("G03_a7", "G03_a11", "M02_n12", then=()))
        got = {p.node: p for p in out.picks}
        assert got["d:G03_a7"].why == "제11조가 제7조를 따른다. A4 용지에 적는다"      # 종이 크기는 번호가 아니다
        assert got["d:G03_a7"].change == "「마케팅 업무 매뉴얼」 12.1 과 「마케팅 업무 매뉴얼」 「12. 광고 일정 수립」 의 7 영업일, 제2-10조. A9999 는 그대로"
        assert got["d:M02_n12"].why == "12.1 은 「투자광고 심의 지침」 제7조제1항과 같다"
        assert got["d:M02_n12"].change == "12. 광고 일정 수립의 글과 제11조(긴급 광고의 특례)"             # 이름이 바로 뒤에 또 적혀 있으면 번호만 걷는다
        assert out.text == "「마케팅 업무 매뉴얼」 「12. 광고 일정 수립」은 고치고 「투자광고 심의 지침」 제7조는 그대로 둔다"

    @pytest.mark.parametrize("said, want", [
        ("{a}(투자광고 심의 지침 제7조)를 고친다", "제7조를 고친다"), ("{a}(투자광고 심의 지침 제7조(심사 신청))을 고친다", "제7조를 고친다"), ("{a}(심사 신청) 조항의 기한", "제7조(심사 신청) 조항의 기한"),
        ("{a}(심사 신청)을 고친다", "제7조(심사 신청)를 고친다"), ("‘투자광고 심의 지침 제7조’({a})를 따른다", "‘투자광고 심의 지침 제7조’를 따른다"), ("심사 신청({a})을 따른다", "심사 신청을 따른다"),
        ("{a}-②는 남긴다", "제7조제2항은 남긴다"), ("{a}(신청 기한이 짧다)를 본다", "제7조(신청 기한이 짧다)를 본다"), ("{m}(마케팅 업무 매뉴얼 12. 광고 일정 수립)을 본다", "「마케팅 업무 매뉴얼」 「12. 광고 일정 수립」을 본다"),
        ("{m}(광고 일정 수립)을 본다", "「마케팅 업무 매뉴얼」 「12. 광고 일정 수립」을 본다"), ("{m} 12.1을 고친다", "「마케팅 업무 매뉴얼」 12.1을 고친다"), ("{a} 투자광고 심의 지침 제7조(심사 신청)를 고친다", "투자광고 심의 지침 제7조(심사 신청)를 고친다")])
    def test_a_name_beside_the_number_is_said_once(self, said, want):
        names = C.Names(book())
        assert names.read(said.format(a=names.code["d:G03_a7"], m=names.code["d:M02_n12"]), "d:G03_a11") == want

    def test_our_number_written_as_an_article_number_is_undone(self):
        """회귀 가드(2026-12-24): [A24] 를 붙였더니 「제24조(광고물의 점검)」 로 옮겨 적은 답이 왔다 — 그 조는 제17조다. 번호를 어느 글에도 없는 큰 수로 붙이고, 그렇게 적은 것을 되돌린다."""
        names = C.Names(book())
        n = names.code["d:G03_a7"][1:]
        assert int(n) > 900 and not any(f"제{n}조" in x.text for x in book().units.values())
        assert names.read(f"제{n}조(심사 신청)을 고친다", "d:G03_a11") == "제7조(심사 신청)를 고친다"
        assert names.read("제2-44조와 제11조는 그대로 둔다") == "제2-44조와 제11조는 그대로 둔다"
        assert names.find(f"투자광고 심의 지침 제{n}조(심사 신청)") == "d:G03_a7"

    def test_the_numbers_stay_clear_of_what_the_texts_cite(self):
        b = I.book(corpus())
        k = next(iter(b.units))
        b.units[k] = replace(b.units[k], text="상법 제905조와 제1002조에 따른다")
        assert min(C.Names(b).back) == 1101

    @pytest.mark.parametrize("word, j, want", [("제7조", "을", "를"), ("제2항", "를", "을"), ("20.1", "가", "이"), ("5.2", "은", "는"), ("5.7", "으로", "로"), ("제3항", "로", "으로"), ("「12. 일정」", "는", "은"), ("ABC", "을", "을")])
    def test_the_particle_follows_the_name(self, word, j, want):
        assert C._josa(word, j) == want

    @pytest.mark.parametrize("said", ["투자광고 심의 지침 제7조(심사 신청)", "「투자광고 심의 지침」 제7조(심사 신청)", "제7조(심사 신청)", "[투자광고 심의 지침 제7조 (심사 신청)]", "투자광고 심의 지침 제7조",
                                      "투자광고 심의 지침 제7조제1항", "투자광고 심의 지침 제7조(심사 신청) 제2항", "투자광고 심의 지침 제24조(심사 신청)", "지침 제7조(심사 신청)"])
    def test_a_name_written_a_little_differently_is_the_same_article(self, said):
        """회귀 가드(2026-12-24): 이름을 조금 다르게 적은 줄을 말없이 버려서, 답변 글에는 조항 셋이 있는데 목록은 비어 있었다."""
        assert C.Names(book()).find(said) == "d:G03_a7"

    def test_every_name_leads_back_to_its_article(self):
        names = C.Names(book())
        assert {n: names.find(C.article(book(), n).split("\n")[0]) for n in names.at} == {n: n for n in names.at}
        assert {x.node: names.find(book().name(x.node)) for n in names.at for x in book().body(n)} == {x.node: n for n in names.at for x in book().body(n)}      # 항과 호의 이름은 그 조로
        assert [names.find(x) for x in ("", None, "제7조", "목적", "여비 규정 제3조", "제1조(목적)")] == [None] * 6                                              # 하나로 정해지지 않으면 모른다

    def test_a_name_that_fits_no_article_is_not_an_empty_answer(self):
        """답은 왔는데 조항을 하나도 식별하지 못했다 — 한 번 더 묻고, 그래도 그러면 「없다」 가 아니라 오류다."""
        lost = {"items": [{"id": "여비 규정 제3조", "action": "fix"}, {"id": "제1조", "action": "fix"}]}
        [out] = nlp(LLM(lambda p: lost), Sql("G03_a7", "G03_a11"))
        assert "식별하지 못했습니다" in out.error and not out.picks and out.calls == 3
        turns = iter([lost, {"items": [{"id": "투자광고 심의 지침 제7조(심사 신청)", "action": "check"}]}])
        [out] = nlp(LLM(lambda p: next(turns)), Sql("G03_a7", "G03_a11"))
        assert [p.node for p in out.picks] == ["d:G03_a7"] and (out.calls, out.error) == (3, "")

    @pytest.mark.parametrize("answer", [RuntimeError("ORA-20429: 할당량"), "답할 수 없습니다"])
    def test_no_answer_is_an_error_not_an_empty_list(self, answer):
        [got] = nlp(LLM(lambda p: answer), Sql("G03_a7"))
        assert got.error and not got.picks and got.steps[-1]["key"] == "stop" and got.steps[-1]["failed"]


# ── ③ AI Vector Search ─────────────────────────────────────────────────────────
class TestVector:
    def test_only_the_found_articles_are_read(self):
        find = finder(["M02_n12", "G03_a7"], ["G03_a7", "G03_a11", "M02_n12"])
        llm = LLM(lambda p: {"items": [{"id": number(p, "제7조(심사 신청)"), "action": "check", "why": "기한"}]})
        asked = replace(card(), gist="요지: 심사 결과를 기다리는 기한")
        got = asyncio.run(C.vector(asked, book(), llm.ask, find, shown=2))
        assert all(asked.brief in p for p in llm.asked[:2]) and got.steps[0]["gist"] == asked.gist and "요지" not in " ".join(find.asked[0])      # 요지는 LLM 에게만 — 검색은 개정된 글과 재작성한 질의로
        rewritten, own = find.asked[0]
        assert rewritten == "협회 심사결과를 통보받는 기한" and "7영업일 이내에" in own                    # 다듬은 문장이 먼저, 바뀐 글 그대로도 함께
        assert got.seen == ["d:M02_n12", "d:G03_a7"]                                              # 다듬은 문장의 순위에 무게를 둘 준다
        body = llm.asked[-1].split("[회사의 내규 조항]")[1]
        assert "제7조(심사 신청)" in body and "제11조(긴급 광고의 특례)" not in body
        assert "5영업일" in body                                                                  # 찾은 조항은 글까지 보인다
        assert [(p.node, p.similarity) for p in got.picks] == [("d:G03_a7", 0.9)] and got.calls == 2 and [s["label"] for s in got.steps] == ["질의 재작성", "벡터 검색", "조항 판정"]
        assert len(find.asked) == 1                                                               # 고칠 조항이 없으면 한 번 더 찾지 않는다
        assert [(f.node, f.rank, f.given) for f in got.found] == [("d:M02_n12", 1, True), ("d:G03_a7", 2, True), ("d:G03_a11", 3, False)]      # 찾았지만 보이지 않은 것도 남는다
        done = got.steps[1]
        assert done["query"]["lang"] == "sql" and "VECTOR_DISTANCE" in done["query"]["text"] and done["query"]["binds"]["q"] == find.asked[0]
        assert [r["rank"] for r in done["result"]["rows"]] == [1, 2, 3] and all(r["name"] and "similarity" in r for r in done["result"]["rows"])

    def test_every_change_gets_its_own_query(self):
        """개정 사항마다 쓴 문장으로 하나씩 찾는다 — 한 문장이면 나머지 개정에 걸리는 조항이 상위에서 빠진다. 줄 머리의 번호와 글머리표는 뺀다."""
        find = finder(["M02_n12"], ["G03_a11"], ["G03_a7"])
        got = asyncio.run(C.vector(card(), book(), LLM(lambda p: {"items": []}, rewrite="1. 협회에 자료를 내는 절차\n\n- 「긴급 광고의 승인」\n").ask, find, shown=2))
        assert find.asked[0][:2] == ["협회에 자료를 내는 절차", "긴급 광고의 승인"] and len(find.asked[0]) == 3
        assert got.steps[0]["detail"] == "협회에 자료를 내는 절차\n긴급 광고의 승인" and got.steps[1]["detail"].startswith("질의 3개")
        assert sorted(got.seen) == ["d:G03_a11", "d:M02_n12"] and got.calls == 2                      # 문장마다 무게가 둘 — 개정된 글만으로 찾은 것보다 앞선다

    @staticmethod
    def _follow(answer):
        """첫 질문에는 고칠 조항 제7조, 고칠 조항마다의 질문에는 answer."""
        def choose(p):
            if p.startswith(P.COMPARE_NEXT):
                return answer(p) if callable(answer) else answer
            return {"items": [{"id": number(p, "제7조(심사 신청)"), "action": "fix", "why": "기한", "change": "7영업일로"}]}
        return LLM(choose)

    def test_each_article_to_fix_is_searched_once_more(self):
        find = finder(["G03_a7"], then=[["G03_a7", "G03_a11", "M02_n15"]])
        llm = self._follow(lambda p: {"items": [{"id": number(p, "제11조(긴급 광고의 특례)"), "why": "제7조를 줄인다"}, {"id": number(p, "제11조(긴급 광고의 특례)")}, "제7조", {"id": "여비 규정 제3조"}]})
        got = asyncio.run(C.vector(card(), book(), llm.ask, find, shown=1))
        assert [t.split("\n")[0] for t in find.asked[1]] == ["투자광고 심의 지침 제7조(심사 신청)"] and "3영업일 전까지" in find.asked[1][0]      # 고칠 조항의 글로 찾는다
        said = llm.asked[-1]
        assert "[고칠 내용] 7영업일로" in said and "15. 디지털 채널" in said and len(re.findall(r"\[A\d+\] 투자광고 심의 지침 제7조", said)) == 0      # 고칠 조항 자신은 고를 것에 넣지 않는다
        assert [(p.node, p.action, p.via) for p in got.picks] == [("d:G03_a7", "fix", ""), ("d:G03_a11", "check", "d:G03_a7")]
        assert got.calls == 3 and got.seen == ["d:G03_a7", "d:G03_a11", "d:M02_n15"] and not got.error
        [looked] = got.steps[-1]["result"]["rows"]
        assert got.steps[-1]["key"] == "next" and looked["node"] == "d:G03_a7" and [r["node"] for r in looked["rows"]] == ["d:G03_a11", "d:M02_n15"]

    def test_a_name_is_not_a_reason(self):
        """사유 자리에 조항 이름만 적은 것은 비운다. 이름이 든 문장은 그대로다."""
        why = {"names": "투자광고 심의 지침 제11조(긴급 광고의 특례)", "says": "투자광고 심의 지침 제11조(긴급 광고의 특례)의 기한이 따라 바뀐다"}
        for key, want in (("names", ""), ("says", "투자광고 심의 지침 제11조(긴급 광고의 특례)의 기한이 따라 바뀐다")):
            llm = self._follow(lambda p, key=key: {"items": [{"id": number(p, "제11조(긴급 광고의 특례)"), "why": why[key]}]})
            got = asyncio.run(C.vector(card(), book(), llm.ask, finder(["G03_a7"], then=[["G03_a7", "G03_a11"]]), shown=1))
            assert [(p.node, p.why, p.via) for p in got.picks][1:] == [("d:G03_a11", want, "d:G03_a7")], key

    def test_a_lost_follow_up_question_is_said(self):
        got = asyncio.run(C.vector(card(), book(), self._follow(RuntimeError("DPY-4024: 시간")).ask, finder(["G03_a7", "G03_a11"])))
        assert [p.node for p in got.picks] == ["d:G03_a7"] and "개정 대상 1개 조 가운데 1개는 연동 확인 조항을 판정하지 못했습니다" in got.error      # 고른 것은 남긴다

    def test_without_a_rewritten_sentence_the_revised_text_is_used(self):
        find = finder(["G03_a7"])
        got = asyncio.run(C.vector(card(), book(), LLM(lambda p: {"items": []}, rewrite=RuntimeError("답이 없다")).ask, find))
        assert len(find.asked[0]) == 1 and got.seen == ["d:G03_a7"] and not got.error and "답이 없다" in got.steps[0]["detail"]

    def test_nothing_uploaded_is_an_error(self):
        got = asyncio.run(C.vector(card(), book(), LLM(lambda p: {"items": []}).ask, finder([])))
        assert "Vector Search에 등록된 내규가 없습니다" in got.error

    def test_a_failed_search_is_an_error(self):
        async def find(queries):
            raise RuntimeError("ORA-51932: 차원이 다르다")
        got = asyncio.run(C.vector(card(), book(), LLM(lambda p: {"items": []}).ask, find))
        assert got.error.startswith("ORA-51932")


# ── ④ RDF Graph 추론 ──────────────────────────────────────────────────────────
class TestOntology:
    def test_the_answer_is_the_analysis_itself(self):
        got = C.ontology(card(), result(), book())
        assert [(p.node[2:], p.action) for p in got.picks] == [("G03_a7", "fix"), ("M02_n12", "fix"), ("F04_xf1", "check"), ("G03_a11", "check"), ("M02_n15", "check")]
        assert got.calls == 0 and all(p.why and p.path for p in got.picks) and got.shared_ms == 0
        assert all(step["basis"] in ("text", "ai", "inferred", "structure") for p in got.picks for step in p.path)

    def test_an_article_is_judged_for_this_revision_only(self):
        """마케팅 매뉴얼 15 는 다른 개정 때문에 고칠 조이지만, 이 개정에서는 함께 확인할 조다."""
        assert next(i for i in result().items if i.node == "d:M02_n15").action == E.REVISE
        mine = {p.node: p.action for p in C.ontology(card(), result(), book()).picks}
        assert mine["d:M02_n15"] == C.CHECK
        assert {p.node: p.action for p in C.ontology(card("XB_a2-1"), result(), book()).picks}["d:M02_n15"] == C.FIX

    def test_what_only_touches_or_already_holds_is_not_an_answer(self):
        for c in C.cards(result().changes, book()):
            for p in C.ontology(c, result(), book()).picks:
                assert next(i for i in result().items if i.node == p.node).action not in (E.KEEP, E.REFER)

    def test_the_draft_says_what_to_change(self):
        rows = [V.Row("d:G03_a7_p1", "제7조제1항", "3영업일 전까지", "9영업일 전까지"), V.Row("d:G03_a7_p2", "제7조제2항", "옛 글", "", gone=True)]
        advices = V.Advices({"d:G03_a7": V.Advice("d:G03_a7", head="신청 기한을 9영업일 전으로 고친다", rows=rows), "d:G03_a11": V.Advice("d:G03_a11", head="쓰면 안 된다", rows=rows)})
        got = {p.node: p for p in C.ontology(card(), result(), book(), advices).picks}
        assert got["d:G03_a7"].change == "신청 기한을 9영업일 전으로 고친다" and got["d:G03_a7"].draft == "제7조제1항 9영업일 전까지\n제7조제2항 삭제"
        assert got["d:G03_a11"].change == got["d:G03_a11"].draft == ""                             # 함께 확인할 조항에는 고칠 내용이 없다

    def test_what_only_the_search_found_stays_apart(self):
        found = C.Answer(C.VECTOR, card().node, picks=[C.Pick("d:G03_a7", C.FIX), C.Pick("d:M01_n20", C.FIX), C.Pick("d:M02_n15", C.CHECK)])
        got = C.ontology(card(), result(), book(), near=found)
        assert [p.node for p in got.near] == ["d:M01_n20"]                                        # 그래프가 이미 답한 것은 다시 적지 않는다
        assert "d:M01_n20" not in {p.node for p in got.picks}

    def test_every_method_answers_in_the_same_shape(self):
        llm = LLM(lambda p: {"items": [{"id": number(p, "제7조(심사 신청)"), "action": "fix"}]})
        found = asyncio.run(C.vector(card(), book(), llm.ask, finder(["G03_a7"])))
        got = {C.NLP: nlp(llm, Sql("G03_a7", then=()))[0], C.VECTOR: found, C.ONTOLOGY: C.ontology(card(), result(), book(), near=found)}
        assert list(got) == list(C.METHODS) and all(a.method == m and a.card == card().node and not a.error for m, a in got.items())
        for a in got.values():                                                                    # 화면에 준 것을 저장하고 되읽는다
            v = C.view(a, card(), book())
            assert json.loads(json.dumps(v, ensure_ascii=False)) == v and all(p["name"] and p["action_label"] in C.PICKS.values() for p in v["picks"])
            assert C.load(json.loads(json.dumps(asdict(a), ensure_ascii=False))) == a

    def test_every_reached_article_is_counted(self):
        got = C.ontology(card(), result(), book())
        assert {p.node for p in got.picks} <= {f.node for f in got.found} and not any(f.given for f in got.found)      # LLM 에게 보인 것은 없다


# ── ⑤ 조항 단위 청킹 ─────────────────────────────────────────────────────────
RULE = """제1조(목적) 이 지침은 출장에 필요한 사항을 정한다.
제2조(신청) ① 직원은 출장 3일 전까지 신청한다.
② 신청서에는 다음 각 호를 적는다.
1. 가는 곳
2. 기간
제3조(정의) 이 지침에서 쓰는 말은 다음과 같다.
1. "출장"이란 근무지 밖에서 하는 업무를 말한다.
제4조 삭 제
부칙
이 지침은 2026년 1월 2일부터 시행한다."""


def doc(text: str, title: str = "출장 지침"):
    return split(from_text(text), code="T", title=title, pages=1)


class TestClauseChunks:
    def test_one_chunk_for_each_paragraph_under_its_article(self):
        got = [c["text"] for c in Z.clause_chunks(doc(RULE))]
        assert got == ["출장 지침 제1조(목적)\n이 지침은 출장에 필요한 사항을 정한다.",
                       "출장 지침 제2조(신청)\n① 직원은 출장 3일 전까지 신청한다.",
                       "출장 지침 제2조(신청)\n② 신청서에는 다음 각 호를 적는다.\n1. 가는 곳\n2. 기간",
                       "출장 지침 제3조(정의)\n이 지침에서 쓰는 말은 다음과 같다.",
                       '출장 지침 제3조(정의)\n1. "출장"이란 근무지 밖에서 하는 업무를 말한다.',
                       "출장 지침 부칙\n이 지침은 2026년 1월 2일부터 시행한다."]                       # 삭제된 조는 만들지 않는다

    def test_a_long_paragraph_is_cut_between_its_items(self):
        items = "\n".join(f"{i}. {'가나다라 ' * 12}{i}번째 사항" for i in range(1, 31))
        got = [c["text"] for c in Z.clause_chunks(doc(f"제1조(목록) ① 다음 각 호의 사항을 적는다.\n{items}"))]
        assert len(got) > 2 and all(len(t) <= Z.CLAUSE_MAX for t in got)
        assert all(t.startswith("출장 지침 제1조(목록)\n① 다음 각 호의 사항을 적는다.\n") for t in got)      # 나눈 조각마다 어디의 무엇인지가 남는다
        assert sum(len(re.findall(r"번째 사항", t)) for t in got) == 30

    def test_a_long_sentence_is_cut_at_sentence_ends(self):
        body = " ".join(f"{i}번째 문장은 출장을 가는 사람이 알아야 할 것을 조금 길게 적은 것이다." for i in range(1, 60))
        got = [c["text"] for c in Z.clause_chunks(doc(f"제1조(안내) {body}"))]
        assert len(got) > 2 and all(len(t) <= Z.CLAUSE_MAX and t.endswith("것이다.") for t in got)
        assert " ".join(t.split("\n", 1)[1] for t in got) == body

    def test_the_sentences_to_search_again_look_like_the_chunks(self):
        """고칠 조항으로 한 번 더 찾을 때의 문장은 올려 둔 조각과 같은 글이다 — 조 스스로의 글과 항마다 하나."""
        where, stored = Z.Locator(book()), {}
        for code, versions in corpus().series.items():
            if versions[0].kind.startswith("Internal"):
                x = split(from_text(corpus().text(versions[0])), code=code, title=versions[0].title, pages=1)
                for c in Z.clause_chunks(x):
                    for n in where.find(code, c["text"]):
                        stored.setdefault(n, []).append(" ".join(c["text"].split()))
        assert {u.node: [" ".join(t.split()) for t in C._parts(book(), u.node)] for u in Z.tops_of(book())} == stored

    def test_every_chunk_finds_its_way_back(self):
        where, tops = Z.Locator(book()), {u.node for u in Z.tops_of(book())}
        for code, versions in corpus().series.items():
            d = versions[0]
            if not d.kind.startswith("Internal"):
                continue
            x = split(from_text(corpus().text(d)), code=code, title=d.title, pages=1)
            found = [where.find(code, c["text"]) for c in Z.clause_chunks(x)]
            assert all(len(f) == 1 for f in found if f)
            assert {n for f in found for n in f} == {n for n in tops if n.startswith(f"d:{code}_")}

    def test_chunks_cut_by_length_are_located_by_their_text(self):
        """500자로 자른 조각에는 조가 여럿 들어 있을 수 있다 — 든 것을 모두 돌려준다."""
        where = Z.Locator(book())
        text = corpus().text(corpus().series["G03"][0])
        found = [where.find("G03", c) for c in chunk_text_python(text)]
        assert {n for f in found for n in f} == {u.node for u in Z.tops_of(book()) if u.doc == "G03"} and max(map(len, found)) > 1

    def test_the_title_comes_from_the_file_name(self):
        assert [Z.title_of(n) for n in ("출장 지침 (2026-03-01).pdf", "출장_지침_20260301.pdf", "출장 지침.pdf")] == ["출장 지침", "출장_지침", "출장 지침"]


def test_rankings_are_merged_by_place():
    assert Z.fuse([(["a", "b", "c"], 2.0), (["c", "b"], 1.0)]) == ["b", "c", "a"] or Z.fuse([(["a", "b"], 1.0), (["b"], 1.0)]) == ["b", "a"]
    assert Z.fuse([(["a", "b"], 1.0), (["b", "a"], 1.0)]) == ["a", "b"]                            # 같으면 이름의 차례 — 돌릴 때마다 달라지지 않는다


# ── ⑥ 정답표로 세기 ──────────────────────────────────────────────────────────
TRUTH = {"group": [{"node": "XB_a2-10",
                    "fix": {"G03_a7": {"how": "mean", "fact": r"9\s?영업일"}, "M02_n12": {"how": "cite", "fact": r"9\s?영업일"}},
                    "check": {"G03_a11": {"how": "via"}}, "ok": {"nodes": ["G03_a9"]}}]}


def answer(*picks, near=(), error=""):
    return C.Answer(C.VECTOR, "d:XB_a2-10", [C.Pick(f"d:{n}", a, w, c) for n, a, w, c in picks], [C.Pick(f"d:{n}", C.FIX) for n in near], calls=2, elapsed_ms=1500, error=error)


class TestScore:
    def test_what_counts(self):
        g = SC.grade(answer(("G03_a7", "check", "", "9 영업일 전으로"), ("M02_n12", "fix", "7영업일", "7영업일로"), ("G03_a11", "fix", "", ""), ("G03_a9", "fix", "", ""), ("R01_a52", "fix", "", ""),
                            near=("M01_n20", "G03_a9")), SC.groups(TRUTH)["d:XB_a2-10"])
        assert (g.fix, g.right, g.check) == ({"d:G03_a7", "d:M02_n12"}, {"d:G03_a7"}, {"d:G03_a11"})      # 구분을 바꿔 적어도 찾은 것이다. 내용은 정답의 낱말로 본다
        assert (g.allowed, g.wrong, dict(g.near)) == ({"d:G03_a9"}, {"d:R01_a52"}, {"그 밖": 1, "허용": 1})

    def test_an_answer_without_a_content_check_is_right_once_found(self):
        """고칠 내용의 낱말을 적지 않은 정답(없어질 서식 …)은 찾으면 맞은 것이다 — 정답표를 DB 에 넣으면 빈 칸이 빠진다."""
        group = {"node": "XB_a2-10", "fix": {"F04_xf1": {"how": "via"}, "G03_a7": {"how": "mean", "fact": ""}}}
        g = SC.grade(answer(("F04_xf1", "fix", "", ""), ("G03_a7", "check", "", "")), group)
        assert g.fix == g.right == {"d:F04_xf1", "d:G03_a7"} and not g.wrong

    def test_runs_are_counted_one_by_one(self):
        runs = [[answer(("G03_a7", "fix", "", "9영업일"), ("R01_a52", "fix", "", ""))], [answer(("G03_a7", "fix", "", ""), ("G03_a11", "check", "", ""))]]
        t = SC.tally(C.VECTOR, runs, TRUTH)
        assert [(r["fix"], r["right"], r["check"], r["wrong"]) for r in t.runs] == [(1, 1, 0, 1), (1, 0, 1, 0)] and (t.steady, t.ever) == (1, 2)
        assert SC.wanted(TRUTH) == {"fix": 2, "check": 1, "mean": 1, "cite": 1, "via": 1}
        text = SC.report([t], TRUTH)
        assert "고칠 조항 1/2, 고칠 내용까지 맞은 것 0~1/2, 함께 확인할 조항 0~1/1, 잘못 고른 것 0~1" in text and "모든 번에서 찾은 것 1, 한 번이라도 찾은 것 2" in text

    def test_the_time_of_one_analysis_is_added_once(self):
        a, b = answer(), answer()
        a.shared_ms = b.shared_ms = 2000
        b.card = "d:XB_a2-1"
        two = {"group": [*TRUTH["group"], {"node": "XB_a2-1", "fix": {}}]}
        assert SC.tally(C.ONTOLOGY, [[a, b]], two).runs[0]["ms"] == 1500 + 1500 + 2000

    def test_an_unanswered_question_is_said(self):
        assert "답을 받지 못한 것 1" in SC.report([SC.tally(C.VECTOR, [[answer(error="ORA-20429")]], TRUTH)], TRUTH)
