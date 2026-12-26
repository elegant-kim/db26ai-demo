"""문서 변경 영향도 분석 — 개정 검토 의견(`app/di_advice.py`), 신·구조문대비표(`di_report.comparison`), 기준과의 비교(`di_impact_score.score_advice`). DB 도 LLM 도 없이 2초.

LLM 은 정해 둔 답을 돌려주는 가짜(`Pen`)다 — 여기서 지키는 것은 「LLM 이 잘 쓰는가」 가 아니라 **답을 어떻게 받아 쓰는가**이다:
① 셈으로 정해지는 글(번호, 값, 용어의 이름)은 LLM 없이 규칙이 고친다 ② 답에서 사람이 한눈에 지울 것을 걷고, 그대로 두어야 하는 현행의 말을 되돌린다 ③ 검사 하나하나 —
무엇에 걸리고 무엇에는 걸리지 않는가 ④ 세 벌 가운데 고르기, 걸린 까닭을 적어 다시 쓰게 하기, 끝까지 남은 것과 받지 못한 답을 숨기지 않기 ⑤ 근거가 바뀌었을 뿐인 조는
고칠 것이 있는지부터 묻기 ⑥ 쓰는 차례(상위 내규를 기다린다)와 파급(개정안대로 고치면 새로 어긋나는 내규).
글이 얼마나 좋은지는 `scripts/di_impact.py --advice --advice-truth` 가 잰다(실제 LLM 을 부른다).
"""
from __future__ import annotations

import asyncio
import copy
import dataclasses
import json
import re
from dataclasses import replace
from functools import cache

import di_trip
import pytest
from test_di_impact import result, sample

from app import di_advice as V
from app import di_extract as X
from app import di_impact as E
from app import di_impact_score as SC
from app import di_prompts as W
from app import di_report as R
from app.di_book import Book
from app.di_diff import plain
from app.di_manuscript import Corpus


@cache
def material(which: str) -> tuple[E.Result, E.Answers, Book, list]:
    if which == "trip":
        a, b, docs = di_trip.material()
        return E.analyze(a, b), a, b, docs
    from test_di_impact import SEED
    a, b = sample()
    return result(), a, b, X.xdocs_of(Corpus.load(str(SEED)))


@cache
def desk(which: str) -> V.Desk:
    _, _, b, docs = material(which)
    return V.Desk(docs, b)


def brief(node: str, which: str = "trip") -> V.Brief:
    r, _, b, _ = material(which)
    return V.Brief(next(i for i in r.items if i.node == f"d:{node}"), r, b, desk(which), {}, {})


def answer(*rows: tuple[str, str], head: str = "고친 것", check: tuple[str, ...] = ()) -> dict:
    return {"head": head, "rows": [{"at": at, "new": new} for at, new in rows], "check": list(check)}


def draft(b: V.Brief, *rows: tuple[str, str], **more) -> V.Draft:
    d = V.read(b, json.dumps(answer(*rows, **more), ensure_ascii=False))
    d.issues += V.check(b, d) if not d.issues else []
    return d


def codes(d: V.Draft) -> list[str]:
    return sorted({x["code"] for x in d.issues})


# 출장 세트에서 LLM 이 써야 하는 조와, 그대로 받아도 되는 답
G3 = "「협회 출장기준(예시)」 제5조제1항 단서에 따라 당일 출장은 다녀온 뒤에 총무팀에 보고할 수 있다."
G3_MORE = "다만 「협회 출장기준(예시)」 제5조제2항에 따라 국외로 가는 당일 출장은 부서장이 미리 승인한다."
GOOD = {
    "출장 규정 제4조": answer(("N1", "총무팀장은 출장의 결과를 확인하는 절차를 정하여 운영하여야 하며, 그 절차에는 출장의 결과가 승인한 내용과 같은지를 출장이 끝난 뒤 지체 없이 확인하는 것과 "
                                 "출장에서 얻은 자료의 공유에 관한 사항을 포함한다."), head="출장 결과의 확인 절차에 확인 시기와 자료의 공유 추가"),
    "출장 관리 지침 제2조": answer(("N2", '"후원사"란 임직원을 초청하여 출장비의 전부나 일부를 내는 곳을 말한다.')),
    "출장 관리 지침 제3조": answer(("N2", f"{G3} {G3_MORE}")),
    "출장 관리 지침 제6조": answer(("N2", "총무팀은 출장 보고서와 영수증을 문서함에 보관한다.")),
    "출장 관리 지침 제7조": answer(("N1", "총무팀은 임직원이 돌아온 날부터 지체 없이 출장의 결과가 승인한 내용과 같은지 확인한다.")),
}
WRITTEN = {"d:R_a4", "d:G_a2", "d:G_a3", "d:G_a6", "d:G_a7"}


class Pen:
    """정해 둔 답을 쓰는 LLM. 답 = 조(「출장 관리 지침 제3조」) → 답 하나, 또는 **부를 때마다의 답 목록**(한 번에 세 벌을 묻는다)."""

    def __init__(self, write=None, clash=None, proof=None, parts=None, linked=None, applies=True):
        self.exception = {"applies": applies, "why": "회사의 거래에 생긴 예외다" if not applies else "같은 일이다"}
        self.write, self.clash, self.proof, self.parts, self.linked = write or {}, clash, proof, parts, linked or {}      # linked = 연동 확인 조항 → 상위 내규의 개정안과 견준 답
        self.asked: list[tuple[str, str]] = []                       # (종류, 조 또는 글)
        self.prompts: dict[tuple[str, str], list[str]] = {}
        self.turn: dict[str, int] = {}

    async def __call__(self, prompts: list[str], effort: str) -> list:
        await asyncio.sleep(0)
        return [self.one(p, effort) for p in prompts]

    def one(self, p: str, effort: str):
        kind, spot, got = self.look(p)
        self.asked.append((kind, spot))
        self.prompts.setdefault((kind, spot), []).append(p)
        assert effort == ("medium" if kind in ("write", "again", "clash", "linked") else "low")
        if isinstance(got, list):
            n = self.turn[spot] = self.turn.get(spot, -1) + 1
            got = got[min(n, len(got) - 1)]
        return got if isinstance(got, (str, Exception)) else json.dumps(got, ensure_ascii=False)

    def look(self, p: str) -> tuple[str, str, object]:
        if p.startswith(W.EXCEPTION):
            return "clash", re.search(r"\[내규\] 「(.+?)」", p).group(1), self.exception
        if p.startswith(W.CLASH_LINKED):
            spot = " ".join(re.search(r"\[내규\] 「(.+?)」 .*\n\[N1\] (.+?):", p).groups())
            return "linked", spot, self.linked.get(spot, {"clash": False, "spots": [], "why": "그대로 두어도 된다"})
        if p.startswith((W.ADVICE, W.ADVICE_LINKED)):
            spot = " ".join(re.search(r"\[고칠 조\] 「(.+?)」 (\S+?)\(", p).groups())
            return "again" if W.ADVICE_AGAIN in p else "write", spot, self.write.get(spot, answer())
        if p.startswith(W.CLASH):
            spot = re.search(r"\[내규\] 「(.+?)」\n(\S+?):", p)
            return "clash", " ".join(spot.groups()), self.clash or {"clash": False, "words": "", "why": ""}
        if p.startswith(W.PROOF):
            text = p.split("[개정안] ")[-1]
            return "proof", text, self.proof(text) if self.proof else {"broken": []}
        assert p.startswith(W.DUTY_PARTS)
        return "parts", re.search(r"\[내규\] 「(.+?)」", p).group(1), self.parts or {"parts": []}

    def count(self, kind: str, spot: str = "") -> int:
        return sum(k == kind and spot in s for k, s in self.asked)


def write(ask, which: str = "trip", **kw) -> V.Advices:
    r, a, b, docs = material(which)
    return asyncio.run(V.write(r, a, b, docs, ask, **kw))


def texts(a: V.Advice) -> dict[str, str]:
    return {r.label: r.new for r in a.rows}


# ── 글 바꾸기 ────────────────────────────────────────────────────────────────
class TestSwap:
    @pytest.mark.parametrize("text, pairs, want, hit", [
        ("제2항과 제3항에 따른다.", [("제2항", "제3항", ""), ("제3항", "제4항", "")], "제3항과 제4항에 따른다.", [True, True]),      # 한 번에 — 차례로 하면 두 번 밀린다
        ("기준 제30조 제4호에 따라", [("제30조제4호", "제30조제5호", "")], "기준 제30조제5호에 따라", [True]),
        ("기준 제30조제4호의2에 따라", [("제30조제4호", "제30조제5호", "")], "기준 제30조제4호의2에 따라", [False]),                 # 제4호의2 는 다른 호다
        ("같은 조 제2항에 따라", [("제12조제2항", "제12조제3항", "같은 조 제2항")], "같은 조 제3항에 따라", [True]),                 # 온전한 번호가 없으면 인용 문구에서 달라진 조각만
        ("같은 조 제2항에 따라", [("제12조제2항", "제13조제1항", "같은 조 제2항")], "같은 조 제2항에 따라", [False]),                 # 조까지 달라졌으면 규칙이 고칠 수 없다
    ])
    def test_numbers(self, text, pairs, want, hit):
        assert V.swap_numbers(text, pairs) == (want, hit)

    @pytest.mark.parametrize("text, old, new, want", [
        ("투자광고를 하려면 투자광고가 투자광고와 투자광고로", "투자광고", "투자광고등", "투자광고등을 하려면 투자광고등이 투자광고등과 투자광고등으로"),
        ("대상 증권은 대상 증권이", "대상 증권", "대상 주", "대상 주는 대상 주가"), ("서류로 낸다", "서류", "서울", "서울로 낸다"),
        ("투자광고물을 게시하고 투자광고의 심의를", "투자광고", "투자광고등", "투자광고물을 게시하고 투자광고등의 심의를"),                 # 광고물은 다른 말이다
    ])
    def test_a_term_and_the_particle_after_it(self, text, old, new, want):
        assert V.swap_word(text, old, new) == want

    def test_a_value_only_where_it_is_that_value(self):
        assert V.swap_amount("게시 예정일 5영업일 전까지 신청한다.", "5영업일 전까지", 5, 9) == "게시 예정일 9영업일 전까지 신청한다."
        assert V.swap_amount("반기마다 1회 점검한다.", "반기마다 1회", 2, 4) is None                  # 글에는 2 가 없다 — 숫자만 바꿔서는 안 된다
        assert V.swap_amount("5일 이내에, 다시 5일 이내에", "5일 이내", 5, 7) is None                 # 어느 것인지 모른다

    @pytest.mark.parametrize("label, want", [("제15조제4항", "제15조제5항"), ("5.5", "5.6"), ("제71조제2항제4호", "제71조제2항제5호"), ("제2조제1항제1호가목", "제2조제1항제1호나목"),
                                             ("제2조제1항제1호하목", "제2조제1항제1호가가목")])
    def test_the_number_after_the_last(self, label, want):
        assert V._after(label) == want


# ── 규칙이 쓰는 것 ───────────────────────────────────────────────────────────
@cache
def ruled() -> V.Advices:
    return write(None)


class TestWithoutLlm:
    def test_values_and_numbers_need_no_llm(self):
        got = ruled().by_node
        assert texts(got["d:G_a4"]) == {"제4조제1항": "협회의 지원을 받으려는 부서는 출장 예정일 9영업일 전까지 총무팀에 신청한다."}
        assert texts(got["d:M_n3"]) == {"3.1": "지원 신청서는 출장 예정일 9영업일 전까지 총무팀에 낸다.", "3.2": "협회의 심사 결과는 신청한 날부터 7영업일 이내에 온다."}
        assert texts(got["d:G_a5"]) == {"제5조": "출장비는 「협회 출장기준(예시)」 제7조제3호에 따라 지급한다."}
        assert all(a.by == "rule" and not a.failed and not a.issues for n, a in got.items() if n not in WRITTEN)

    def test_the_reason_shows_the_arithmetic(self):
        """5영업일 = 협회의 3영업일 + 내부 검토 2영업일이었다 — 협회가 7영업일로 늘리면 9영업일이다."""
        a = ruled().by_node["d:G_a4"]
        assert [r["text"] for r in a.reasons] == [
            "「출장기준(예시)」 제6조제1항(2027. 1. 4. 시행) 지원금의 심사 기한: 3영업일 → 7영업일.",
            "현행 5영업일 = 개정 전 기한 3영업일 + 동일 조의 기한(제4조제2항 2영업일). 개정 후 7영업일 + 2영업일 = 9영업일."]
        assert any("동일 조의 다른 기한(제4조제2항 2영업일) 단축 시" in x["text"] for x in a.check)

    def test_without_the_other_deadline_the_margin_is_left_to_a_person(self):
        """어디에서 온 여유인지 모르면 새 기준에만 맞추고, 같은 여유를 두려면 얼마인지를 알린다."""
        r, a, b, docs = material("trip")
        less = replace(b, reqs={k: q for k, q in b.reqs.items() if q.unit != "d:G_a4_p2"})
        got = asyncio.run(V.write(r, a, less, docs, None, nodes=["d:G_a4"])).by_node["d:G_a4"]
        assert "7영업일 전까지" in texts(got)["제4조제1항"]
        assert any("2영업일 여유 포함. 동일한 여유 적용 시 9영업일" in x["text"] for x in got.check)

    def test_a_stricter_upper_provision_wins_over_the_outside(self):
        """매뉴얼의 보관 기간은 외부 기준(7년)이 아니라 상위 지침(10년)에 맞춘다 — 지침은 이번에 고치지 않는다."""
        a = write(None, "sample").by_node["d:M02_n20"]
        assert "10년" in texts(a)["20.1"] and a.reasons[0]["text"] == "상위 내규 기준 적용 — 「투자광고 심의 지침」 제9조제1항 10년."

    def test_what_the_proposal_makes_short(self):
        """매뉴얼 4.1(7영업일)은 협회 기준에 맞지만 지침을 9영업일로 고치면 모자란다."""
        got = ruled()
        assert [(r["lower_unit"], r["mine"], r["upper_unit"], r["theirs"]) for r in got.ripples] == [("d:M_n4-1", 7, "d:G_a4_p1", 9.0)]
        a = got.by_node["d:M_n4"]
        assert a.ripple and "9영업일 전까지" in texts(a)["4.1"] and a.reasons[0]["text"].startswith("상위 내규 개정안 기준 적용 — 「출장 관리 지침」 제4조제1항 9영업일")

    def test_terms_follow_the_new_name_and_moved_numbers_say_what_took_the_place(self):
        got = write(None, "sample").by_node
        assert "투자광고등" in texts(got["d:M02_n15"])["15."] and got["d:M02_n15"].head == "용어 명칭 정비 — 「투자광고등」"
        assert "제30조제5호" in texts(got["d:R01_a52"])["제52조제2호"]
        assert "현행 유지 시 신설 조항(「제20조제2항에 따라 보고된 매매명세가" in got["d:R01_a52"].reasons[0]["text"]

    def test_what_needs_writing_is_said_to_be_unwritten(self):
        got = ruled().by_node
        assert {n for n, a in got.items() if a.failed} == WRITTEN and {a.failed for a in got.values() if a.failed} == {"LLM 미호출"}
        assert all(got[n].reasons for n in WRITTEN)                    # 글은 없어도 사유는 규칙이 적는다


# ── LLM 에게 주는 것 ─────────────────────────────────────────────────────────
class TestBrief:
    def test_only_general_duties_for_a_regulation(self):
        """규정에는 원칙만 적는다 — 하위 내규가 정하는 목은 보이지 않고, 없는 목록을 가리키는 말도 뗀다."""
        b = brief("R_a4")
        assert [o["node"] for o in b.outer] == ["d:T_a8_p2", "d:T_a8_p2_i1", "d:T_a8_p2_i2"]
        assert b.outer[2]["new"] == "출장에서 얻은 자료의 공유에 관한" and "세부는 하위 내규가 정한다 — 「출장 관리 지침」 제7조제1항, 제7조제2항." in b.facts
        assert [o["node"] for o in V._duties(b)] == ["d:T_a8_p2_i1", "d:T_a8_p2_i2"]                 # 목록의 머리는 일이 아니다

    def test_facts_and_orders_are_apart(self):
        b = brief("G_a7")
        assert b.facts[0] == "N1 — E1 의 의무를 이미 정해 두었다. 다만 이행 시기가 다르다: E1 의 「지체 없이」, N1 의 「3영업일 이내」."
        assert "이 까닭으로는 고칠 것이 없다" in b.facts[1] and b.todos == ["N1 의 이행 시기를 「지체 없이」 에 맞춘다."]
        assert "[사실]" in (p := b.prompt()) and p.index("[사실]") < p.index("[할 일]") and p.startswith(W.ADVICE)

    def test_the_same_job_is_not_given_twice(self):
        """새 의무가 곧 그 조가 기대던 단서의 예외다 — 예외를 적으면 새 의무도 정해진다."""
        b = brief("G_a3")
        assert [f.kind for f in b.rest] == ["restricted"] and b.unmet and "이 예외를 정한 내규 조항은 아직 없다" in b.facts[0]

    def test_outside_numbers_are_asked_for_only_where_the_article_uses_them(self):
        assert brief("G_a3").must_cite("T") and not brief("G_a6").must_cite("T") and not brief("R_a4").desk.cites_doc("R", "T")
        assert "이 내규가 번호로 인용하지 않는 규정이다" in brief("R_a4").prompt()

    def test_a_term_defined_by_the_outside_name_follows_by_itself(self):
        b = brief("R01_a40", "sample")
        assert b.to_look() and any(b.by_name(f) for f in b.rest) and not brief("G_a2").to_look()

    def test_a_term_only_a_lower_document_has_is_not_shown(self):
        r, _, bk, _ = material("trip")
        b = brief("R_a4")
        b.outer.append({"tag": "E9", "node": "d:T_a2_i1", "name": "", "new": "초청 기관이 정한다"})
        (t,) = b._terms()
        assert not t["same"] and "후원사" not in t["text"]


# ── 답 읽기 ──────────────────────────────────────────────────────────────────
class TestReading:
    @pytest.mark.parametrize("raw, want", [
        ("제6조제2항: 총무팀은 보관한다.", "총무팀은 보관한다."), ("② 총무팀은 보관한다.", "총무팀은 보관한다."), ("총무팀은(E1) 보관한다.", "총무팀은 보관한다."),
        ("총무팀은 확인해야 한다.", "총무팀은 확인하여야 한다."),                                          # 이 내규는 「…하여야 한다」 로 쓴다
        ("총무팀은 보관한다. 다만, 급하면 뒤에 한다.", "총무팀은 보관한다. 다만 급하면 뒤에 한다."),
        ("돌아온 날부터 지체 없이 확인한다.", "돌아온 후 지체 없이 확인한다."), ("다음 날부터 즉시 센다.", "다음 날부터 즉시 센다."),
        ('기록하는 자(이하 "기록원")가 한다.', '기록하는 자(이하 "기록원"이라 한다)가 한다.'), ("E2 「출장 규정」에 따른다.", "「출장 규정」에 따른다."),
    ])
    def test_what_a_person_would_strike_out(self, raw, want):
        assert V.tidy(brief("G_a6"), raw) == want

    def test_where_a_new_item_goes(self):
        b = brief("G_a6")
        d = V.read(b, json.dumps(answer(("새 항목", "제6조제3항 총무팀은 영수증을 보관한다."), ("새 항목 N2", "총무팀은 영수증을 모은다."))))
        assert [(r.label, r.added, r.new) for r in d.rows] == [("제6조제3항", True, "총무팀은 영수증을 보관한다."), ("제6조제4항", True, "총무팀은 영수증을 모은다.")]

    def test_a_deletion_is_a_deletion(self):
        """「N1 → 삭제」 가 새 항목으로 읽혀 「제5조제3호 (신설): 삭제」 가 된 적이 있다."""
        b = brief("G02_a5", "sample")
        for word in ("삭제", "<삭제>", "[삭 제]"):
            d = draft(b, ("N1", word))
            assert [(r.unit, r.gone, r.new) for r in d.rows] == [("d:G02_a5", True, "")] and d.issues == []
        assert codes(draft(brief("G_a6"), ("N1", "삭제"))) == ["lost", "thin"]                          # 근거가 삭제된 항목이 아니다

    def test_an_answer_that_cannot_be_read(self):
        b = brief("G_a6")
        assert codes(V.read(b, "고칠 것이 없습니다.")) == codes(V.read(b, '{"rows": "없음"}')) == ["shape"]
        assert codes(V.read(b, json.dumps(answer(("제6조", "총무팀은 보관한다."))))) == ["shape"]
        assert codes(V.read(brief("G_a5"), json.dumps(answer(("새 항목", "총무팀은 보관한다."))))) == ["shape"]      # 항이 없는 조에는 항목을 더할 수 없다

    def test_words_that_should_stay_are_put_back(self):
        b = brief("G_a6")
        (r,) = draft(b, ("N2", "총무팀은 출장 보고서를 서류함에 보관한다. 영수증도 함께 둔다.")).rows
        assert r.new == "총무팀은 출장 보고서를 문서함에 보관한다. 영수증도 함께 둔다."                   # 한 낱말만 비슷한 말로 바꿔 적어 왔다
        assert codes(draft(b, ("N2", "총무팀은 출장 보고서와 영수증을 서류함에 보관한다."))) == ["lost"]     # 곁에 더한 말이 있어 어느 말인지 가릴 수 없으면 다시 쓰게 한다
        (r,) = draft(brief("G_a2"), ("N2", "후원사란 임직원을 초청하여 출장비의 전부나 일부를 내는 곳을 말한다.")).rows
        assert r.new.startswith('"후원사"란')                                                           # 뜻을 정하는 용어의 따옴표
        (r,) = draft(brief("G_a7"), ("N1", "총무팀은 임직원이 돌아온 후 지체 없이 출장 결과가 승인한 내용과 같은지 확인한다.")).rows
        assert "출장의 결과가" in r.new

    def test_spacing_and_quotes_are_not_changes(self):
        old = "총무팀은 심사자료와 '승인 내역'을 보관한다."
        assert V.respace(old, '총무팀은 심사 자료와 "승인 내역"을 보관한다.') == old
        assert draft(brief("G_a6"), ("N2", "총무팀은 출장보고서를 문서함에 보관한다.")).rows == []

    def test_labels_instead_of_tags_in_the_title_and_the_notes(self):
        d = V.read(brief("G_a6"), json.dumps(answer(("N2", "총무팀은 보관한다."), head="제6조제2항의 영수증 보관 추가", check=("N2 를 E1 과 비교한다(E1)",)), ensure_ascii=False))
        assert d.head == "영수증 보관 추가" and d.check[0]["text"] == "제6조제2항을 「출장기준(예시)」 제7조제2호와 비교한다"
        assert V._named(brief("G_a6"), "N2(제6조제2항) 의 글 — E1 의 조건 가운데 빠진 것이 있다") == "제6조제2항의 글 — 「출장기준(예시)」 제7조제2호의 조건 가운데 빠진 것이 있다"
        assert V._named(brief("G_a6"), "E1은 N1~N2와 겹친다") == "「출장기준(예시)」 제7조제2호는 제6조제1항~제6조제2항과 겹친다"      # 붙여 쓴 조사도 받침에 맞춘다


# ── 검사 ─────────────────────────────────────────────────────────────────────
class TestChecks:
    @pytest.mark.parametrize("text, want", [
        (f"{G3} {G3_MORE}", []),
        (f"{G3} 다만 「협회 출장기준(예시)」 제5조제2항에 따라 국외로 가는 당일 출장은 미리 승인을 받아야 한다.", []),
        (f"{G3_MORE} {G3}", ["order"]),                                                                # 예외를 앞에 두었다
        (G3.replace("당일 출장은", "다만 「협회 출장기준(예시)」 제5조제2항에 따라 국외로 가는 출장은 제외하고, 당일 출장은"), ["lost", "style"]),      # 문장을 가르고 끼웠다
        (f"{G3} 다만 국외로 가는 당일 출장은 부서장이 미리 승인한다.", ["source"]),                     # 어느 조항에 따른 것인지 없다
        (f"{G3} 다만 「협회 출장기준(예시)」 제5조제9항에 따라 국외로 가는 당일 출장은 부서장이 미리 승인한다.", ["cite", "source"]),
        (f"{G3} 다만 「협회 출장기준(예시)」 제6조제1항에 따라 국외로 가는 당일 출장은 부서장이 미리 승인한다.", ["cite", "source"]),      # 있는 조항이지만 적어 준 적이 없다
        (f"{G3} 다만 「협회 출장기준(예시)」 제5조제2항에 따라 국외로 가는 당일 출장은 3일 전에 부서장이 미리 승인한다.", ["number"]),
        (f"{G3} 다만 「협회 출장기준(예시)」 제5조제2항에 따라다. 국외로 가는 당일 출장은 부서장이 미리 승인한다.", ["broken"]),
        (f"{G3} 다만 E1에 따라 「협회 출장기준(예시)」 제5조제2항의 국외로 가는 당일 출장은 부서장이 미리 승인한다.", ["tag"]),
        (f"{G3} {G3_MORE} 다만 급하면 뒤에 승인한다.", ["style"]),                                       # 단서가 둘이다
        (f"{G3} 다만 「협회 출장기준(예시)」 제5조제2항에 따라 국외로 가는 당일 출장은 부서장이 미리 승인합니다.", ["style"]),
    ])
    def test_an_exception_added_to_a_provision(self, text, want):
        assert codes(draft(brief("G_a3"), ("N2", text))) == want

    @pytest.mark.parametrize("rows, want", [
        ([("N2", "총무팀은 출장 보고서와 영수증을 문서함에 보관한다.")], []),
        ([("새 항목", "총무팀은 영수증을 빠짐없이 문서함에 보관한다.")], []),
        ([("새 항목", "영수증을 빠짐없이 문서함에 보관한다.")], ["shape"]),                               # 누가 하는지가 없다
        ([("새 항목", "영수증의 보관")], ["shape"]),                                                     # 다른 항은 온전한 문장이다
        ([("N2", "총무팀은 출장 보고서를 잘 정리하여 문서함에 보관한다.")], ["thin"]),                     # 정작 영수증이 없다
        ([("N2", "총무팀은 출장 보고서와 영수증을 다음 각 호와 같이 문서함에 보관한다.")], ["style"]),       # 아래 목록이 없다
        ([("N2", "총무팀은 (1) 출장 보고서와 (2) 영수증을 문서함에 보관한다.")], ["style"]),
        ([("N1", "임직원은 출장에서 돌아온 뒤 출장 보고서와 영수증을 총무팀에 낸다."), ("N2", "총무팀은 출장 보고서와 영수증을 문서함에 보관한다.")], []),
        ([("N2", "총무팀은 출장 보고서와 영수증을 문서함에 보관한다. 「여비 지급 지침」 제3조에 따른다.")], ["cite"]),
        ([], ["empty"]),
    ])
    def test_a_new_duty(self, rows, want):
        assert codes(draft(brief("G_a6"), *rows)) == want

    def test_details_do_not_go_into_the_regulation_by_number(self):
        ok = GOOD["출장 규정 제4조"]["rows"][0]["new"]
        assert codes(draft(brief("R_a4"), ("N1", ok))) == []
        assert codes(draft(brief("R_a4"), ("N1", ok.replace("그 절차에는", "「협회 출장기준(예시)」 제8조제2항에 따라 그 절차에는")))) == ["habit"]       # 번호로 인용하지 않는 내규다
        fixed = draft(brief("R_a4"), ("N1", ok.replace("확인하는 것과", "확인하고,")))                                                              # 「포함한다」 에 섞인 문장 조각은 코드가 명사로
        assert fixed.issues == [] and fixed.rows[0].new == ok

    def test_the_time_to_do_it_must_be_changed(self):
        b = brief("G_a7")
        assert codes(draft(b, ("N1", "총무팀은 임직원이 돌아온 후 지체 없이 출장의 결과가 승인한 내용과 같은지 확인한다."))) == []
        assert codes(draft(b, ("N1", "총무팀은 임직원이 돌아온 날부터 2영업일 이내에 출장의 결과가 승인한 내용과 같은지 확인한다."))) == ["number", "timing"]
        assert codes(draft(b, ("N1", "총무팀은 돌아온 후 지체 없이 확인한다."))) == ["lost"]

    def test_values_that_are_not_part_of_this_revision(self):
        """근거의 예외 하나가 없어졌을 뿐인데 기한까지 바꿔 적어 온 적이 있다."""
        b = brief("G02_a8", "sample")
        old = b.lines[0].text
        assert "5영업일 이내" in old and codes(draft(b, ("N1", old.replace("5영업일", "7영업일")))) == ["number"]
        b.clash(["없는 말", old[:12]])
        assert b.wrong == {b.lines[0].unit.node: old[:12]} and "이 말을 고치고 나머지는 글자 그대로 둔다" in b.todos[0]
        assert "untouched" in codes(draft(b, ("N1", old + " 그 내용을 함께 적는다.")))                     # 어긋난다고 한 말이 그대로다

    def test_company_words(self):
        b = brief("G03_a5", "sample")
        old = b.lines[0].text
        assert "term" in codes(draft(b, ("N1", old + " 회사는 온라인 매체에 게시한 광고물을 연 1회 이상 점검한다.")))      # 이 지침의 말은 「디지털 채널」 이다
        assert codes(draft(b, ("N1", old + " 회사는 디지털 채널에 게시한 광고물을 연 1회 이상 점검한다."))) == []

    @pytest.mark.parametrize("text, want", [
        ("그 절차에는 서류를 검사하고, 보관에 관한 사항을 포함한다.", "그 절차에는 서류를 검사하는 것과 보관에 관한 사항을 포함한다."),
        ("그 절차에는 서류를 접수하고, 내용을 검사하며, 보관에 관한 사항을 포함한다.", "그 절차에는 서류를 접수하는 것, 내용을 검사하는 것과 보관에 관한 사항을 포함한다."),
        ("출장에는 신청서를 내고 승인을 받으며, 그 절차에는 보관에 관한 사항을 포함한다.", None), ("출장에 관한 기준을 정하고, 그 기준에는 보관에 관한 사항을 포함한다.", None)])
    def test_a_list_that_mixes_clauses_and_nouns(self, text, want):
        assert V.nominal(text) == (want or text) and V.nominal(want or text) == (want or text)

    @pytest.mark.parametrize("old, new, want", [
        ("부서장은 기준을 정하여 운영하여야 한다.", "부서장은 기준을 정하여 운영하며, 그 기준에는 보관에 관한 사항을 포함한다.", "여야 한다"),
        ("부서장은 기준을 정하여 운영하여야 한다.", "부서장은 기준을 정하여 운영하여야 하며, 그 기준에는 보관에 관한 사항을 포함한다.", ""),
        ("부서장은 기준을 정하여 운영하여야 한다.", "부서장은 기준을 정하여 운영하여야 한다. 그 기준에는 보관에 관한 사항을 포함한다.", ""),
        ("임직원은 영수증을 고쳐서는 아니 된다.", "임직원은 영수증을 고치지 않는다.", "아니 된다"),
        ("총무팀은 서류를 보관한다.", "총무팀은 서류와 영수증을 보관하여야 한다.", "")])
    def test_an_obligation_that_became_weaker(self, old, new, want):
        assert V.softened(old, new) == want

    def test_a_sentence_put_before_what_it_would_change(self):
        a = "회사는 서류를 보관한다. 이 경우 담당자를 정한다."
        assert V.moved_cue(a, "회사는 서류를 보관한다. 감사팀은 해마다 점검한다. 이 경우 담당자를 정한다.") == "이 경우 담당자를 정한다."
        assert V.moved_cue(a, "회사는 서류와 영수증을 보관한다. 이 경우 담당자를 정한다. 감사팀은 해마다 점검한다.") == ""

    def test_what_is_gone_from_the_current_text(self):
        old = "총무팀은 서류를 검토하여 부서장에게 알린다. 부서장은 결과를 기록한다."
        assert V.lost(old, "총무팀은 서류를 검토하여 부서장에게 알린다. 부서장은 결과와 까닭을 기록한다.") == []
        assert [s for s, _ in V.lost(old, "부서장은 결과를 기록한다.")] == ["총무팀은 서류를 검토하여 부서장에게 알린다."]
        assert V.reworded(old, "총무팀은 서류를 심사하여 부서장에게 알린다. 부서장은 결과를 기록한다.") == ["검토하여"]
        assert V.reworded("기한은 3영업일 이내로 한다.", "기한은 지체 없이로 한다.", "3영업일 이내") == []          # 바꾸는 것이 일인 말
        assert V.reworded("기준을 정하여 운영하여야 한다.", "기준을 제정·운영하여야 한다.") == ["정하여"]                 # 「제정」 의 「정」 에 맞는 것으로 보지 않는다
        assert V.reworded("기준을 정하여 운영하여야 한다.", "기준을 정하고 운영하여야 한다.") == []
        assert V.cut_into(old, "총무팀은 서류를, 급하면 뒤에, 검토하여 부서장에게 알린다. 부서장은 결과를 기록한다.") == ["총무팀은 서류를 검토하여 부서장에게 알린다."]


# ── 쓰기 ─────────────────────────────────────────────────────────────────────
class TestWriting:
    def test_one_round_when_nothing_is_wrong(self):
        pen = Pen(GOOD)
        got = write(pen)
        assert list(got.by_node) == [*(i.node for i in material("trip")[0].items if i.action in E.TO_DO), "d:M_n4"]      # 정비 목록의 차례, 그 뒤에 파급
        for n in WRITTEN:
            a = got.by_node[n]
            assert (a.by, a.rounds, a.issues, a.failed) == ("llm", 1, [], ""), n
        assert pen.count("write") == V.SAMPLES * len(WRITTEN) and pen.count("again") == pen.count("clash") == 0
        assert pen.count("parts") == 3                                                                # 새 의무를 적은 세 조(규정 · 제3조 · 제6조)
        assert pen.count("proof") == len({t for k, t in pen.asked if k == "proof"}) == len(WRITTEN)     # 같은 글은 한 번만 묻는다
        assert texts(got.by_node["d:G_a7"])["제7조제1항"] == "총무팀은 임직원이 돌아온 후 지체 없이 출장의 결과가 승인한 내용과 같은지 확인한다."
        assert got.by_node["d:R_a4"].head == "출장 결과의 확인 절차에 확인 시기와 자료의 공유 추가"
        assert got.by_node["d:G_a7"].head == "이행 시기 조정 — 3영업일 이내 → 지체 없이"                # 무엇이 무엇으로 바뀌는지 규칙이 안다

    def test_what_the_rules_fixed_stays_when_the_llm_adds_to_it(self):
        """용어의 이름은 규칙이 고치고, 새 의무는 그 글에 이어 LLM 이 쓴다 — 제목에도 둘 다 적는다."""
        b = brief("G03_a5", "sample")
        pen = Pen({"투자광고 심의 지침 제5조": answer(("N1", b.lines[0].text + " 회사는 디지털 채널에 게시한 광고물을 연 1회 이상 점검한다."), head="디지털 채널 광고물의 연 1회 점검 의무 추가")})
        a = write(pen, "sample", nodes=["d:G03_a5"]).by_node["d:G03_a5"]
        assert a.head == "디지털 채널 광고물의 연 1회 점검 의무 추가; 용어 명칭 정비 — 「투자광고등」" and a.issues == []
        assert "투자광고등은 이 지침에서" in texts(a)["제5조"] and "이미 고쳐 둔 것이다: N1 의 용어" in pen.prompts[("write", "투자광고 심의 지침 제5조")][0]

    def test_what_was_wrong_is_told_and_written_again(self):
        bad = answer(("N2", f"{G3} 다만 국외로 가는 당일 출장은 부서장이 미리 승인한다."))
        pen = Pen({**GOOD, "출장 관리 지침 제3조": [bad, bad, bad, GOOD["출장 관리 지침 제3조"]]})
        a = write(pen, nodes=["d:G_a3"]).by_node["d:G_a3"]
        assert (a.rounds, a.issues, [x["code"] for x in a.fixed]) == (2, [], ["source"])
        again = pen.prompts[("again", "출장 관리 지침 제3조")][0]
        assert "새로 생긴 외부 조항의 번호를 인용하지 않았다" in again and "국외로 가는 당일 출장은 부서장이 미리 승인한다." in again.split("[앞의 답]")[1]

    def test_what_is_still_wrong_is_not_hidden(self):
        bad = answer(("N2", f"{G3} 다만 국외로 가는 당일 출장은 부서장이 미리 승인한다."))
        a = write(Pen({"출장 관리 지침 제3조": bad}), nodes=["d:G_a3"]).by_node["d:G_a3"]
        assert a.rounds == V.ROUNDS and [x["code"] for x in a.issues] == ["source"] and a.fixed == [] and texts(a)["제3조제2항"].endswith("미리 승인한다.")
        assert not V._TAG.search(a.issues[0]["text"]) and "「출장기준(예시)」 제5조제2항" in a.issues[0]["text"]      # 사람이 읽는 말이다 — 번호(E1)가 아니라 이름으로

    def test_the_least_wrong_of_three_and_among_equals_the_most_typical(self):
        good, odd = GOOD["출장 관리 지침 제6조"], answer(("N2", "총무팀은 출장 보고서와 영수증을 빠짐없이 모아 문서함에 차례대로 정리하여 보관한다."))
        bad = answer(("N2", "총무팀은 출장 보고서를 잘 정리하여 문서함에 보관한다."))
        a = write(Pen({"출장 관리 지침 제6조": [bad, odd, good]}), nodes=["d:G_a6"]).by_node["d:G_a6"]
        assert a.rounds == 1 and texts(a) == {"제6조제2항": good["rows"][0]["new"]}
        one, two = (V.Draft(rows=[V.Row("d:x", "제1조", "", t)]) for t in ("총무팀은 보관한다.", "총무팀은 이를 보관한다."))
        assert V.pick([V.Draft(rows=[V.Row("d:x", "제1조", "", "감사팀은 폐기한다.")]), one, two]) in (one, two)
        assert V.pick([replace(one, issues=[{}]), replace(two, strange=1), two]) is two

    def test_no_answer_is_not_an_opinion(self):
        a = write(Pen({"출장 관리 지침 제6조": TimeoutError("답이 없다\n자세한 것")}), nodes=["d:G_a6"]).by_node["d:G_a6"]
        assert (a.rows, a.failed, a.rounds) == ([], "답이 없다", 1) and a.reasons
        half = write(Pen({"출장 관리 지침 제6조": [TimeoutError("답이 없다"), GOOD["출장 관리 지침 제6조"]]}), nodes=["d:G_a6"]).by_node["d:G_a6"]
        assert half.failed == "" and half.rows                                                        # 셋 가운데 하나라도 받았으면 그것으로

    def test_an_error_in_one_article_does_not_stop_the_rest(self, monkeypatch, caplog):
        real = V.Writer._write

        async def broken(self, b, **kw):
            if b.item.node == "d:G_a3":
                raise KeyError("없는 것")
            await real(self, b, **kw)
        monkeypatch.setattr(V.Writer, "_write", broken)
        got = write(Pen(GOOD)).by_node
        assert got["d:G_a3"].failed == "처리 중 오류(KeyError)" and "d:G_a3" in caplog.text
        assert not any(a.failed for n, a in got.items() if n != "d:G_a3") and "9영업일" in texts(got["d:M_n3"])["3.1"]

    def test_a_broken_sentence_goes_back(self):
        """고치면서 깨진 문장 — 현행에 있던 말이나 외부 조항의 말 그대로를 짚은 것은 깨진 것이 아니다."""
        text = GOOD["출장 관리 지침 제6조"]["rows"][0]["new"]
        spot = {"출장 관리 지침 제6조": GOOD["출장 관리 지침 제6조"]}
        a = write(Pen(spot, proof=lambda t: {"broken": [{"quote": "영수증을 문서함에", "why": "꼴이 맞지 않는다"}]}), nodes=["d:G_a6"]).by_node["d:G_a6"]
        assert [x["code"] for x in a.issues] == ["broken"] and a.rounds == V.ROUNDS
        for quote in ("문서함에 보관한다", "출장 보고서와 영수증", "글에 없는 말", ""):                          # 현행의 말 · 외부 조항의 말 · 글에 없는 말
            a = write(Pen(spot, proof=lambda t, q=quote: {"broken": [{"quote": q, "why": "어색하다"}]}), nodes=["d:G_a6"]).by_node["d:G_a6"]
            assert a.issues == [] and a.rounds == 1 and texts(a)["제6조제2항"] == text
        a = write(Pen(spot, proof=lambda t: "모르겠다"), nodes=["d:G_a6"]).by_node["d:G_a6"]              # 확인하지 못한 것은 깨졌다는 말이 아니다
        assert a.issues == []

    def test_every_part_of_a_new_duty(self):
        parts = {"parts": [{"what": "제7조제2호에서 요구하는 출장 보고서의 보관", "quote": "제6조제2항: 출장 보고서와 영수증을 문서함에 보관"}, {"what": "영수증의 보관", "quote": "출장 보고서와 영수증을 문서함에 보관"},
                           {"what": "영수증의 폐기", "quote": "영수증을 폐기한다"}]}
        a = write(Pen(GOOD, parts=parts), nodes=["d:G_a6"]).by_node["d:G_a6"]
        assert [(p["what"], p["label"], p["new"]) for p in a.parts] == [("출장 보고서의 보관", "제6조제2항", False), ("영수증의 보관", "제6조제2항", True), ("영수증의 폐기", "", False)]
        assert [x["text"] for x in a.issues] == ["새 의무 가운데 빠진 것이 있다 — 「영수증의 폐기」"]


class TestLookFirst:
    """근거가 된 조항이 바뀌었을 뿐인 조 — 곧바로 쓰게 하면 고칠 것이 없는 글도 고친다."""

    def test_as_it_is(self):
        pen = Pen(clash=[{"clash": False, "words": "", "why": "기한은 그대로다"}] * 3 + [{"clash": True, "words": "10일", "why": "다르다"}] * 2)
        a = write(pen, "sample", nodes=["d:G02_a8"]).by_node["d:G02_a8"]
        assert (a.rows, a.rounds, a.failed, a.issues) == ([], 0, "", []) and a.head.startswith("개정 불필요") and V.kinds_of(a) == "LLM 검토"
        assert pen.count("clash") == V.LOOKS and pen.count("write") == 0 and "기한은 그대로다" in a.check[0]["text"]

    def test_the_words_that_clash(self):
        old = brief("R01_a31", "sample").by_node["d:R01_a31_p2"].text
        words = "광고의 내용을 확인할 수 있으며"
        new = old.replace(words, "광고의 내용을 확인하여야 하며")
        assert words in old
        pen = Pen({"내부통제기준 제31조": answer(("N2", new))}, clash={"clash": True, "words": f"제31조제2항: \"{words}\"", "why": "할 수 있던 일이 해야 하는 일로 바뀌었다"})
        a = write(pen, "sample", nodes=["d:R01_a31"]).by_node["d:R01_a31"]
        assert texts(a) == {"제31조제2항": new} and a.issues == [] and a.rounds == 1
        assert f"N2 의 「{words}」 — 바뀐 외부 조항과 어긋난다." in pen.prompts[("write", "내부통제기준 제31조")][0]

    def test_not_knowing_is_not_a_reason_to_leave_it(self):
        new = "임직원은 분기별 매매명세를 자동으로 이루어진 매매까지 넣어 분기가 끝난 뒤 5영업일 이내에 준법감시팀에 제출한다."
        pen = Pen({"임직원 금융투자상품 매매 지침 제8조": answer(("N1", new))}, clash=TimeoutError("답이 없다"))
        a = write(pen, "sample", nodes=["d:G02_a8"]).by_node["d:G02_a8"]
        assert pen.count("clash") == V.LOOKS and pen.count("write") == V.SAMPLES and list(texts(a).values()) == [new] and a.head == "고친 것"

    def test_a_job_with_something_to_write_is_not_asked(self):
        pen = Pen(GOOD)
        write(pen)
        assert pen.count("clash") == 0


class TestNewKindsOfRevision:
    """2026-12-26: 문서를 늘리자 처음 보인 모양들 — 긴 조항, 여러 조가 이행하는 외부 조항, 다른 사람의 일에 생긴 예외, 외부 규정이 부르는 직책."""

    def test_long_provisions_say_what_changed(self):
        old = "회사는 임직원이 상장 증권을 매매하려는 경우 준법감시인의 승인을 받게 하여야 하며, 이 경우 승인의 유효기간은 승인일을 포함하여 2영업일 이내에서 회사가 정하는 바에 따른다. 회사는 승인한 기록을 남긴다."
        new = old.replace("상장 증권을", "상장 증권이나 상장지수펀드의 집합투자증권을")
        assert V.changed_words(old, new) == "「증권을」 → 「증권이나 상장지수펀드의 집합투자증권을」"
        o = {"tag": "E1", "name": "표준", "old": old, "new": new}
        assert "달라진 말: 「증권을」 →" in V._outer_text(o) and "나머지는 그대로다" in V._outer_text(o) and "달라진 말" not in V._outer_text({**o, "old": "가나다", "new": "가나라"})
        assert V.changed_words("제64조 제2항에 따른다.", "제64조제2항에 따른다.") == ""                    # 띄어쓰기는 달라진 말이 아니다

    def test_a_number_that_did_not_change_is_not_a_clash(self):
        """외부의 「2영업일 이내」 는 그대로인데 내규의 「1영업일」 을 어긋난다고 짚었다 — 더 엄격하게 둔 것이다."""
        b = brief("G_a4")
        b.outer = [{"old": "승인은 2영업일 이내에 쓴다. 주식을 말한다.", "new": "승인은 2영업일 이내에 쓴다. 주식과 채권을 말한다."}]
        assert not b.about_change({"words": "1영업일 이내의 주문"}) and b.about_change({"words": "주식만"}) and not b.about_change({"spots": [{"at": "N1", "words": "1영업일"}]})
        b.outer[0]["new"] = "승인은 3영업일 이내에 쓴다."
        assert b.about_change({"words": "1영업일 이내의 주문"})

    def test_one_duty_is_written_once_on_the_same_level(self):
        """같은 단계의 다른 조가 새 의무를 받는 자리면, 같은 외부 조를 이행하는 나머지 조에는 적지 않는다."""
        r, a, b, docs = material("trip")
        r = copy.deepcopy(r)
        top = next(i for i in r.items if i.node == "d:R_a4")
        duties = [c for f in top.findings if f.kind == "duty" for c in f.changes]
        other = E.Item("d:G_a5", E.ADD, [E.Finding("d:G_a5", E.ADD, "gap", duties, "d:T_a8")])
        r.items = [i for i in r.items if i.node != "d:G_a5"] + [other]
        assert V.Brief(top, r, b, desk("trip"), {}, {}).rest                                     # 하위 내규가 받는 의무는 규정에 원칙을 적는다
        level = V.Brief._level
        try:
            V.Brief._level = lambda self, n: 1
            x = V.Brief(top, r, b, desk("trip"), {}, {})
        finally:
            V.Brief._level = level
        assert x.rest == [] and x.as_is and "제5조에 반영" in x.looked

    def test_an_exception_for_someone_elses_business(self):
        b = brief("G_a3")
        assert not b.only_exception()                                                              # 새 의무를 둘 자리다 — 묻지 않고 쓴다
        b.unmet = False
        assert b.only_exception() and b.to_look() and V.clash_prompt(b).startswith(W.EXCEPTION) and "[새 예외]" in V.clash_prompt(b)
        w = V.Writer(*material("trip"), Pen(applies=False))
        asyncio.run(w._write(b))
        assert w.out.by_node["d:G_a3"].rows == [] and "회사의 거래에 생긴 예외다" in w.out.by_node["d:G_a3"].check[0]["text"]

    def test_the_office_the_outside_names(self):
        b = brief("G_a4")
        b.book = copy.copy(b.book)
        b.book.units = {**b.book.units, "d:R_a4_p1": dataclasses.replace(b.book.unit("d:R_a4_p1"), text="총무팀장은 출장 담당 임원으로서 출장의 결과를 확인한다.")}
        assert b._offices("출장 담당 임원은 결과를 회사에 알린다. 심사 담당자는 접수한다.") == [("출장 담당 임원", "총무팀장", "d:R_a4_p1")]

    def test_a_number_copied_from_inside_the_outside_provision(self):
        """외부 조항의 「제3항의 상품」 을 그대로 옮기면 이 내규의 제3항을 가리키게 된다."""
        b = brief("G_a6")
        b.outer[0]["new"] += " 제1항의 기록을 말한다."
        assert any("외부 조항 안에서 쓰는 번호" in x["text"] for x in draft(b, ("N2", "총무팀은 출장 보고서와 제1항의 영수증을 문서함에 보관한다.")).issues)


class TestOrder:
    def test_the_upper_document_first(self):
        r, a, b, docs = material("trip")
        on = V.order(r, b, [i.node for i in r.items if i.action in E.TO_DO])
        assert on["d:M_n3"] == {"d:G_a4"} and on["d:G_a7"] == {"d:R_a4"} and on["d:G_a4"] == on["d:R_a4"] == set()

    def test_the_lower_one_reads_the_proposal_of_the_upper_one(self):
        """규정의 개정안이 나온 뒤에 지침을 쓴다 — 지침의 질문에 그 글이 실린다."""
        pen = Pen(GOOD)
        write(pen)
        seen = [s for k, s in pen.asked if k == "write"]
        assert seen.index("출장 규정 제4조") < seen.index("출장 관리 지침 제7조")
        assert "[U1] 「출장 규정」 제4조제1항의 개정안: 총무팀장은" in pen.prompts[("write", "출장 관리 지침 제7조")][0]

    def test_writing_one_again_keeps_the_others(self):
        first = write(Pen(GOOD))
        again = write(None, nodes=["d:M_n3"], prior=V.load(json.loads(json.dumps(first.dump(), ensure_ascii=False))))
        assert texts(again.by_node["d:M_n3"])["3.1"] == texts(first.by_node["d:M_n3"])["3.1"]              # 지침의 개정안(9영업일)을 앞의 의견에서 읽는다
        assert set(again.by_node) == set(first.by_node) and again.by_node["d:G_a3"] == first.by_node["d:G_a3"]

    def test_what_must_be_written_before(self):
        """한 조만 쓰면 상위 내규의 개정안을 못 봐 외부의 값을 그대로 적는다 — 먼저 써야 하는 조를 함께 쓴다."""
        r, _, b, _ = material("trip")
        assert V.before(r, b, ["d:M_n3"]) == V.before(r, b, ["d:M_n4"]) == {"d:G_a4"} and V.before(r, b, ["d:G_a4"]) == set()
        assert "7영업일" in write(None, nodes=["d:M_n3"]).by_node["d:M_n3"].head.split(";")[0]
        assert "9영업일" in write(None, nodes=["d:G_a4", "d:M_n3"]).by_node["d:M_n3"].head.split(";")[0]

    def test_a_follow_up_is_found_again_from_the_upper_one(self):
        """연동 개정은 스스로 고칠 까닭이 없다 — 그 조를 다시 쓰든 상위 조를 다시 쓰든 상위 조의 개정안에서 다시 찾는다."""
        _, _, b, _ = material("trip")
        first = write(None)
        assert first.by_node["d:M_n4"].ripple
        for nodes, wanted in ((["d:M_n4"], []), (["d:G_a4"], ["d:G_a4"])):
            prior = V.without(first, nodes, b)
            assert "d:M_n4" not in prior.by_node and prior.ripples == [] and "d:G_a5" in prior.by_node
            again = write(None, nodes=wanted, prior=prior)
            assert set(again.by_node) == set(first.by_node) and again.by_node["d:M_n4"].rows == first.by_node["d:M_n4"].rows and again.ripples == first.ripples
        kept = write(None, nodes=["d:G_a5"], prior=V.without(first, ["d:G_a5"], b))
        assert kept.ripples == first.ripples                                                                    # 다른 조를 다시 써도 연동 개정의 까닭이 남는다

    def test_only_what_still_fits_is_carried_over(self):
        r, a, b, _ = material("trip")
        first = write(None)
        same = V.usable(first, r, E.analyze(a, b), b)
        assert set(same.by_node) == set(first.by_node) and same.ripples == first.ripples
        alone = V.usable(V.Advices({"d:M_n3": first.by_node["d:M_n3"], "d:G_a5": first.by_node["d:G_a5"]}, first.ripples), r, r, b)
        assert set(alone.by_node) == {"d:G_a5"} and alone.ripples == []                                         # 상위 조의 의견이 없으면 그 아래 것과 연동 개정을 쓰지 않는다
        other = E.analyze(a, b)
        next(i for i in other.items if i.node == "d:G_a4").findings[0].changes = ["d:rev_other_c1"]
        assert not {"d:G_a4", "d:M_n3", "d:M_n4"} & set(V.usable(first, other, r, b).by_node)                   # 고칠 까닭이 달랐다

    def test_a_proposal_that_misses_its_upper_provision_is_told(self):
        """이미 고친 조가 상위 내규의 개정안에 못 미치면 되풀이해 고치지 않고 알린다."""
        r, a, b, docs = material("trip")
        w = V.Writer(r, a, b, docs, None)
        w.values = {q: 9.0 for q, x in b.reqs.items() if x.unit == "d:G_a4_p1"}
        w.out.by_node.update({n: V.Advice(n) for n in ("d:M_n3", "d:M_n4")})
        assert w._ripple() == [] and w.out.by_node["d:M_n4"].issues[0]["text"] == "「총무 업무 매뉴얼」 4.1 — 상위 내규 개정안(「출장 관리 지침」 제4조제1항)의 기준에 미달"


class TestLinked:
    """연동 확인 조항을 상위 내규의 개정안과 견준다 — 외부 조항이 아니라 고치게 된 내규와 어긋나는 조."""
    M22 = "컴플라이언스 업무 매뉴얼 22."

    @staticmethod
    def pen(**linked) -> Pen:
        """지침 제5조제2호를 없애기로 한 개정안과, 그 호에 기대는 매뉴얼 22."""
        gone = {"임직원 금융투자상품 매매 지침 제5조": answer(("N3", "삭제"), head="예외 사유의 삭제")}
        return Pen({**gone, **linked.pop("write", {})}, **linked)

    def manual(self) -> tuple[str, str]:
        b = material("sample")[2]
        return b.docs["M01"].title, b.unit("d:M01_n22").label

    def test_what_leans_on_the_proposal_is_compared_with_it(self):
        spot = " ".join(self.manual())
        pen = self.pen(linked={spot: {"clash": True, "spots": [{"at": "N1", "words": "제5조제2호에 해당하는 매매는"}], "why": "없어진 예외를 확인하는 절차다"}}, write={spot: answer(("N1", "삭제"), head="없어진 예외의 확인 절차 삭제")})
        got = write(pen, "sample")
        a = got.by_node["d:M01_n22"]
        assert got.linked["d:M01_n22"] == ["d:G02_a5"] and a.ripple and a.rows[0].gone and not a.issues and a.head == "상위 내규의 개정에 따른 조항 삭제"
        [asked] = set(pen.prompts[("linked", spot)])
        assert "삭제" in asked.split("[고치는 조항]")[-1] and "협회" not in asked.split("[고치는 조항]")[-1]             # 외부 조항이 아니라 지침의 개정안을 보인다
        assert pen.count("linked", spot) == V.LOOKS and "[고치는 상위 조항]" in pen.prompts[("write", spot)][0] and "[외부 규정을 적는 법]" not in pen.prompts[("write", spot)][0]
        assert [x["text"] for x in a.reasons] == ["상위 내규 개정안에 따른 연동 — 「임직원 금융투자상품 매매 지침」 제5조."] and a.sources["d:G02_a5_i2"]["text"] == "삭제"

    def test_one_that_may_stay_says_so(self):
        got = write(self.pen(), "sample")
        a = got.by_node["d:M01_n22"]
        assert a.rows == [] and a.head == "개정 불필요 — 상위 내규의 개정안과 대조" and a.check[0]["text"].startswith("상위 내규를 개정안대로 고쳐도 현행 유지 가능")
        v, b = R.advice_view(got, material("sample")[2]), material("sample")[2]
        assert {"node": "d:M01_n22", "name": b.name("d:M01_n22"), "revised": False, "uppers": [{"node": "d:G02_a5", "name": b.name("d:G02_a5")}]} in v["linked"]
        md = R.markdown(R.view(material("sample")[0], b), v)
        assert f"- {b.name('d:M01_n22')} — {b.name('d:G02_a5')}" in md.split("## 상위 내규 개정안과 대조한 결과 현행 유지 가능")[1] and f"## 개정 검토 의견 — {b.name('d:M01_n22')}" not in md

    def test_not_compared_stays_as_it_was(self):
        """답을 받지 못했으면 「연동 확인」 그대로 둔다 — 볼 것이 없다고 하지 않는다. LLM 없이 쓸 때도 견주지 않는다."""
        got = write(self.pen(linked={" ".join(self.manual()): RuntimeError("DPY-4024")}), "sample")
        assert "d:M01_n22" not in got.by_node and "d:M01_n22" not in got.linked
        assert write(None, "sample").linked == {}

    def test_from_the_guideline_down_to_the_form(self):
        """지침을 고치면 지침에 기대는 지침 · 매뉴얼을, 매뉴얼을 고치면 그것에 기대는 서식을 본다. 다른 항만 고쳤으면 묻지 않는다."""
        pen = self.pen()
        got = write(pen, "sample")
        order = [s for k, s in pen.asked if k == "linked"]
        kinds = [material("sample")[2].doc_of(n).kind for n in got.linked]
        assert got.linked["d:F04_xf1"] == ["d:M02_n12"] and got.linked["d:G03_a11"] == ["d:G03_a7"] and kinds == sorted(kinds, key=lambda k: E._LEVEL[k]) and len(order) == V.LOOKS * len(got.linked)
        w = V.Writer(*material("sample"), None)
        w.out.by_node["d:G02_a5"] = V.Advice("d:G02_a5", rows=[V.Row("d:G02_a5_i1", "제5조제1호", "가", "나")])
        assert w._changed("d:G02_a5_i2") == [] and len(w._changed("d:G02_a5")) == 1

    def test_a_changed_definition_reaches_what_leans_on_the_provision_using_the_word(self):
        """기댄 조항(제4조)의 글은 그대로여도 그 조항이 쓰는 용어의 뜻을 고쳤으면 견준다 — 보이는 것은 고친 정의뿐이다."""
        w = V.Writer(*material("sample"), lambda *a: None)
        assert "d:G02_a6" not in {b.item.node for b in w._linked()}
        w = V.Writer(*material("sample"), lambda *a: None)
        w.out.by_node["d:R01_a40"] = V.Advice("d:R01_a40", rows=[V.Row("d:R01_a40_p1", "제40조제1항", "가", "나")])
        [one] = [b for b in w._linked() if b.item.node == "d:G02_a6"]
        assert w.out.linked["d:G02_a6"] == ["d:R01_a40"] and one.rest[0].upstream == "d:R01_a40_p1" and [(x.rel, x.to) for x in one.rest[0].path] == [("appliesMutatis", "d:G02_a4"), ("dependsOnDefinition", "d:R01_a40_p1")]

    def test_carried_over_only_with_what_it_was_compared_to(self):
        r, a, b, _ = material("sample")
        first = write(self.pen(), "sample")
        assert V.usable(first, r, r, b).linked == first.linked == V.load(json.loads(json.dumps(first.dump()))).linked
        left = V.without(first, ["d:G02_a5"], b)
        assert "d:M01_n22" not in left.by_node and "d:M01_n22" not in left.linked and "d:F04_xf1" in left.linked
        assert set(write(self.pen(), "sample", nodes=["d:G02_a5"], prior=left).linked) == set(first.linked)              # 상위 조를 다시 쓰면 다시 견준다


# ── 신·구조문대비표와 보고서 ─────────────────────────────────────────────────
class TestComparison:
    def test_unchanged_items_are_shortened_and_new_words_marked(self):
        got = write(Pen({**GOOD, "출장 관리 지침 제6조": answer(("새 항목", "총무팀은 영수증을 빠짐없이 문서함에 보관한다."))}))
        b = material("trip")[2]
        rows = R.comparison(b, got.by_node["d:G_a4"])
        assert [(r["kind"], r["label"]) for r in rows] == [("head", "제4조"), ("changed", "제4조제1항"), ("same", "제4조제2항")]
        assert [t for k, t in rows[1]["old"] if k == "del"] == ["5"] and [t for k, t in rows[1]["new"] if k == "ins"] == ["9"]
        assert rows[2]["old"] == [["same", "② (생략)"]] and rows[2]["new"] == [["same", "② (현행과 같음)"]]
        rows = R.comparison(b, got.by_node["d:G_a6"])
        assert rows[1]["old"] == [["same", "①·② (생략)"]] and rows[2] == {"kind": "added", "label": "제6조제3항", "old": [["same", "〈신설〉"]], "new": [["ins", "③ 총무팀은 영수증을 빠짐없이 문서함에 보관한다."]]}

    def test_a_deleted_article_shows_what_is_gone(self):
        got = write(Pen({"임직원 금융투자상품 매매 지침 제5조": answer(("N1", "삭제"))}), "sample", nodes=["d:G02_a5"])
        a, b = got.by_node["d:G02_a5"], material("sample")[2]
        rows = R.comparison(b, a)
        assert [r["kind"] for r in rows] == ["head", *["gone"] * (len(rows) - 1)] and rows[1]["new"] == [["ins", "〈삭제〉"]]
        assert [r["label"] for r in rows[2:]] == [u.label for u in b.body("d:G02_a5")[1:]] and all(r["new"] == [] for r in rows[2:])
        assert a.head == "근거 조항 삭제에 따른 조항 삭제"
        assert any(x["text"].startswith("삭제 대상 조항(제5조)을 인용한 내규의 연동 개정 필요 — 「컴플라이언스 업무 매뉴얼」 22.") for x in a.check)

    @pytest.mark.parametrize("label, want", [("제15조제5항", "⑤"), ("제71조제2항제5호", "5."), ("제2조제1항제1호나목", "나."), ("5.6", "5.6"), ("제3조제21항", "(21)")])
    def test_the_head_of_a_new_item(self, label, want):
        assert R._marker(label) == want

    @pytest.mark.parametrize("code, text, want", [
        ("part", "새 의무 가운데 빠진 것이 있다 — 「심사자료의 관리」", "「심사자료의 관리」"),
        ("broken", "제2조제2호 의 문장이 깨졌다: 「만들거나 싣는 혹은 게시하는」 — 나열의 모양이 맞지 않는다", "제2조제2호, 「만들거나 싣는 혹은 게시하는」"),
        ("lost", "18.1 의 현행 문장이 달라졌다(「영업규정 제2-42조에 따라 정한다」) — 그 문장은 글자 그대로 두고, 그 뒤에 「다만 …」 을 새 문장으로 더한다", "18.1, 「영업규정 제2-42조에 따라 정한다」"),
        ("cite", "제5조제3항 의 「제99조」 — 그런 조항이 없다", "제5조제3항, 「제99조」"),
        ("style", "제5조제3항 의 말투가 내규와 다르다 — 「…한다」 로 쓴다", "제5조제3항"),
        ("number", "새 항목 제5조제4항 — 이번 개정으로 달라지지 않은 값을 바꾸었다: 「3년」. 그대로 둔다", "새 항목 제5조제4항, 「3년」"),
        ("shape", "답이 정해 준 모양의 JSON 이 아니다", ""),
        ("mismatch", "「업무 매뉴얼」 4.1 — 상위 내규 개정안(「지침」 제4조제1항)의 기준에 미달", "「업무 매뉴얼」 4.1 — 상위 내규 개정안(「지침」 제4조제1항)의 기준에 미달"),
    ])
    def test_failed_checks_are_shown_as_places_not_instructions(self, code, text, want):
        """검사가 적은 글은 LLM 에 돌려보내는 지시문이다 — 화면과 보고서에는 조항과 문제가 된 문구만."""
        assert R._issue({"code": code, "text": text}) == {"code": code, "label": R.ISSUE_NAMES[code], "text": want}

    @pytest.mark.parametrize("which, pen", [("trip", Pen(GOOD)), ("sample", None)])
    def test_view_and_report(self, which, pen):
        r, _, b, _ = material(which)
        got = write(pen, which)
        v = R.advice_view(got, b)
        assert json.loads(json.dumps(v, ensure_ascii=False)) == v
        md = R.markdown(R.view(r, b), v)
        assert md.index("이하 개정안은 초안이다") < md.index("## 개정 검토 의견")
        assert "d:" not in md and md.count("## 개정 검토 의견 — ") == len(got.by_node)
        for a in v["items"].values():
            assert a["by_label"] and all(s["name"] for x in a["reasons"] for s in x["sources"])
        assert not [ln for ln in md.splitlines() if re.search(r"[」)\d조항호목] (?:의|을|를|이|가|은|는) ", ln) and ln.startswith("- ")]      # 이름 뒤에 띄어 쓴 조사
        if which == "trip":
            assert "- 「총무 업무 매뉴얼」 4.1 7영업일 — 「출장 관리 지침」 제4조제1항 개정안 9영업일" in md and "총무팀은 출장 **보고서와 영수증을** 문서함에" in md

    def test_old_and_new_text_are_never_mixed_up(self):
        for which, pen in (("trip", Pen(GOOD)), ("sample", None)):
            b = material(which)[2]
            for a in write(pen, which).by_node.values():
                for r in a.rows:
                    assert r.old == ("" if r.added else plain(b.unit(r.unit).text)) and r.new != r.old


class TestScore:
    TRUTH = {"all": {"never": [r"\bN\d"]}, "ripple": {"pairs": [["M_n4-1", "G_a4_p1"]]}, "items": {
        "G_a4": {"at": "G_a4_p1", "must": ["9영업일"], "never": ["5영업일"], "keep": ["총무팀에 신청한다"], "still": ["G_a4_p2"]}, "G_a3": {"at": "G_a3_p2", "must": ["국외"]}}}

    def test_criteria(self):
        got = write(Pen(GOOD))
        assert all(x.ok for x in SC.score_advice(got, self.TRUTH))
        wrong = {"items": {"G_a4": {"at": "G_a4_p2", "must": ["9"]}, "G_a3": {"must": ["국내"], "never": ["미리"], "keep": ["없던 말"]}, "G_a6": {"none": True}, "G_a9": {}}}
        line, ripple = SC.score_advice(got, wrong)
        assert line.hit == 0 and [n.split(" — ")[0] for n in line.notes] == ["G_a4", "G_a3", "G_a3", "G_a3", "G_a6", "G_a9"]
        assert ripple.notes == ["더 나옴 M_n4-1 < G_a4_p1"]
