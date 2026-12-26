"""문서 변경 영향도 분석 — 영향 분석 엔진(`app/di_impact.py`)과 그 결과를 화면의 모양으로 바꾸는 것(`app/di_report.py`). DB 도 LLM 도 없이 1초.

질의의 답은 `di_infer` 가 어휘의 추론을 파이썬으로 옮겨 낸다. 그 답이 DB 의 답과 같다는 것, 엔진의 결과까지 같다는 것은 `tests/test_di_graph.py` 가 지킨다.

지키는 것: ① 표본 문서 세트와 지어낸 출장 세트의 정비 목록 — 조마다의 조치와 까닭 전부(`SAMPLE`·`TRIP` 이 정답표다. 글을 읽고 정했다) ② 관계의 종류와 변경의 성격에서
조치가 정해지는 규칙(작은 그래프로 하나씩) ③ 연동은 고칠 조항에서만 퍼진다 ④ 수치 판정과 단위 ⑤ 적용 범위 · 당사 해당 없음 · 정비 순서 ⑥ 화면에 실리는 글에 그래프의
이름이 새지 않고, 길의 칸마다 근거가 붙는다.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from functools import cache
from pathlib import Path

import di_infer as I
import di_trip
import pytest

from app import di_book as B
from app import di_impact as E
from app import di_impact_score as SC
from app import di_manuscript as M
from app import di_onto as O
from app import di_report as W
from app.di_manuscript import Corpus

SEED = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"


@cache
def sample() -> tuple[E.Answers, B.Book]:
    c = Corpus.load(str(SEED))
    return I.Graph(c.facts("sample")).answers(E.NEEDS), I.book(c)


@cache
def result(which: str = "sample") -> E.Result:
    a, b, *_ = sample() if which == "sample" else di_trip.material()
    return E.analyze(a, b)


def _items(r: E.Result) -> dict[str, E.Item]:
    return {i.node[2:]: i for i in r.items}


def _whys(r: E.Result, *actions: str) -> dict[str, set[tuple[str, str, str]]]:
    """조 → {(닿은 조항, 까닭의 종류, 바뀐 외부 조항)} — 그 조치의 까닭만."""
    unit = {c.key: c.unit for c in r.changes}
    return {n: got for n, i in _items(r).items()
            if (got := {(u[2:], f.kind, unit[c][2:]) for f in i.findings if f.action in actions for u in f.units for c in f.changes})}


# ── 정답표 ───────────────────────────────────────────────────────────────────
# 표본: 조마다의 조치. 까닭은 아래 `SAMPLE_TODO` 가 적는다
SAMPLE = {
    E.REVISE: {"R01_a52", "G02_a5", "G03_a5", "G03_a7", "M01_n20", "M02_n12", "M02_n15", "M02_n20"},
    E.REVIEW: {"R01_a31", "R01_a40", "G02_a8"},
    E.FOLLOW: {"G02_a4", "G02_a6", "G03_a11", "M01_n22", "F04_xf1"},
    E.KEEP: {"G03_a9"},
}
# 손을 대거나 정해야 하는 까닭 전부 — (닿은 조항, 종류, 바뀐 외부 조항)
SAMPLE_TODO = {
    "R01_a52": {("R01_a52_i2", "number", "XS_a30_i4")},                                 # 제4호 → 제5호로 밀렸다
    "M01_n20": {("M01_n20", "number", "XS_a30_i4")},
    "G02_a5": {("G02_a5", "basis", "XS_a20_p2_i1"), ("G02_a5", "content", "XS_a20_p2")},      # 예외를 정한 호가 없어졌다. 그 호를 거느린 항의 본문도 바뀌었다
    "G03_a5": {("G03_a5", "term_name", "XB_a2-1_i3"), ("G03_a5", "gap", "XB_a2-8b2_p2"), ("G03_a5", "term", "XS_a2_i7")},
    "M02_n15": {("M02_n15", "term_name", "XB_a2-1_i3")},
    "G03_a7": {("G03_a7_p1", "value", "XB_a2-10_p1")},                                   # 신청 기한과 옮겨 적은 통보 기한 — 까닭 둘(아래 테스트)
    "M02_n12": {("M02_n12-1", "value", "XB_a2-10_p1")},
    "M02_n20": {("M02_n20-1", "value", "XS_a12_p3")},
    "R01_a31": {("R01_a31_p2", "content", "XS_a12_p2"), ("R01_a31_p1", "content", "XS_a12_p2")},      # 제1항은 제12조 전체를 근거로 삼았다
    "R01_a40": {("R01_a40_p1", "content", "XS_a20_p1"), ("R01_a40_p1", "term", "XS_a20_p1")},
    "G02_a8": {("G02_a8_p1", "content", "XS_a20_p2"), ("G02_a8_p1", "content", "XS_a20_p2_i1")},
}
TRIP = {
    E.REVISE: {"G_a4", "G_a5", "M_n3"},
    E.ADD: {"G_a3", "G_a6"},
    E.REVIEW: {"R_a4", "G_a2", "G_a7"},
    E.FOLLOW: {"M_n4"},
}
TRIP_TODO = {
    "G_a4": {("G_a4_p1", "value", "T_a6_p1")},
    "G_a5": {("G_a5", "number", "T_a7_i2")},
    "M_n3": {("M_n3-1", "value", "T_a6_p1"), ("M_n3-2", "value", "T_a6_p1")},
    "G_a3": {("G_a3_p2", "gap", "T_a5_p2"), ("G_a3_p2", "restricted", "T_a5_p2")},
    "G_a6": {("G_a6_p2", "gap", "T_a7_i2v2")},
    "G_a2": {("G_a2_i1", "term", "T_a2_i1")},
    "R_a4": {("R_a4", "duty", x) for x in ("T_a8_p2", "T_a8_p2_i1", "T_a8_p2_i2", "T_a8_p2_i2_s1")},      # 이행하는 조에 의무가 생겼다
    "G_a7": {("G_a7_p1", "covered", "T_a8_p2_i1")},                                                       # 이미 정해 두었지만 새 의무는 「지체 없이」 다
}


class TestWorklist:
    @pytest.mark.parametrize("which, want, todo", [("sample", SAMPLE, SAMPLE_TODO), ("trip", TRIP, TRIP_TODO)])
    def test_what_to_do_with_each_provision(self, which, want, todo):
        r = result(which)
        got = {a: {n for n, i in _items(r).items() if i.action == a} for a in E.ACTIONS}
        assert {a: ns for a, ns in got.items() if ns} == want
        assert _whys(r, *E.TO_DO) == todo

    def test_one_provision_may_hold_two_values_to_change(self):
        """제7조제1항에 신청 기한과 협회의 통보 기한이 함께 적혀 있다 — 하나는 기준에 못 미치고 하나는 옮겨 적은 값이다."""
        fs = [f for f in _items(result())["G03_a7"].findings if f.kind == "value"]
        assert sorted((f.facts["verdict"], f.facts["mine"], f.facts["theirs"], f.facts["was"]) for f in fs) == [("short", "3", "7", "3"), ("stale", "3", "7", "3")]

    def test_stricter_or_deferred_values_stay(self):
        r = result()
        assert _whys(r, E.KEEP) == {"G03_a9": {("G03_a9_p1", "value", "XS_a12_p3")}, "R01_a31": {("R01_a31_p2", "deferred", "XS_a12_p3")},
                                    "G03_a5": {("G03_a5", "covered", "XS_a12_p4")}}
        assert _items(r)["G03_a9"].findings[0].facts["verdict"] == "stricter"

    def test_a_value_that_is_enough_for_the_outside_but_not_for_its_upper_provision(self):
        """매뉴얼 4.1(7영업일)은 협회 기준(7)에 맞지만 지침 제4조를 고쳐야 한다 — 그 지침을 고치면 다시 본다."""
        f = next(f for f in _items(result("trip"))["M_n4"].findings if f.kind == "value")
        assert (f.action, f.facts["verdict"], f.upstream) == (E.FOLLOW, "meets", "d:G_a4_p1") and "상위 조항 개정 시 재검토" in f.why

    @pytest.mark.parametrize("text, hit", [("지체 없이 알린다", True), ("즉시 멈춘다", True), ("곧바로 알린다", True), ("바로 알린다", True), ("잘못을 바로잡는다", False), ("바로 앞의 항", False)])
    def test_words_for_at_once(self, text, hit):
        assert bool(E._AT_ONCE.search(text)) is hit

    def test_a_duty_already_met_but_at_another_time(self):
        """제7조제1항은 새 의무를 이미 정해 두었지만 「3영업일 이내」 이고, 제2항은 그대로 두면 된다."""
        kept, timed = sorted(((f.unit, f.action, f.facts.get("at_once"), f.facts.get("mine_text")) for f in _items(result("trip"))["G_a7"].findings), key=lambda x: x[1])
        assert kept == ("d:G_a7_p2", E.KEEP, None, None) and timed == ("d:G_a7_p1", E.REVIEW, "지체 없이", "3영업일 이내")

    def test_most_direct_provision_speaks_for_the_article(self):
        """제31조는 제2항이 이행하는 외부 조항이 바뀌었고 제1항은 그 조를 인용할 뿐이다 — 목록에는 제2항으로 나온다."""
        assert _items(result())["R01_a31"].findings[0].unit == "d:R01_a31_p2"

    def test_new_duties_and_where_to_put_them(self):
        def places(r):
            return {g.unit[2:]: [(p.node[2:], [x["code"].split(":")[0] for x in p.reasons]) for p in g.places] for g in r.gaps}

        assert places(result()) == {"XB_a2-8b2_p2": [("G03_a5", ["topic"]), ("G09_a14", ["topic"]), ("R01_a31", ["topic"])]}      # 점수가 같으면 지침이 먼저다
        trip = result("trip")
        assert places(trip) == {"T_a5_p2": [("G_a3", ["restricted", "same_article", "topic"])], "T_a7_i2v2": [("G_a6", ["partial", "topic"]), ("G_a5", ["same_article"])]}
        shown = W.view(trip, di_trip.material()[1])["gaps"][0]["places"][0]["reasons"]
        assert [x["code"] for x in shown] == ["restricted", "topic"]                                       # 예외가 생긴 조항에 기댄다고 말했으면 같은 조라는 말은 뺀다
        assert trip.gaps[1].partial == [{"unit": "d:G_a6_p2", "missing": "영수증의 보관", "share": 1.0}]

    def test_already_apart_before_this_revision(self):
        assert [(c.lower["unit"][2:], c.lower["value"], c.upper["unit"][2:], c.upper["value"], c.verdict, c.in_worklist) for c in result().conflicts] == [
            ("M02_n20-1", "3", "G03_a9_p1", "10", "short", True), ("M02_n20-1", "3", "XS_a12_p3", "5", "short", True)]
        assert result("trip").conflicts == []

    def test_order_of_work(self):
        r = result()
        assert [(p["phase"], p["approval"], [n[2:] for n in p["items"]]) for p in r.phases] == [
            (1, "BoardOfDirectors", ["R01_a31", "R01_a40", "R01_a52"]), (2, "ChiefExecutive", ["G02_a5", "G02_a8", "G03_a5", "G03_a7"]),
            (3, "DepartmentHead", ["M01_n20", "M02_n12", "M02_n15", "M02_n20"])]
        assert [f["node"][2:] for f in _items(result("trip"))["G_a4"].followers] == ["M_n3", "M_n4"]      # 지침을 고치면 매뉴얼 둘을 함께 본다

    def test_what_goes_first_goes_in_front(self):
        assert E._in_order(["a", "b", "c"], {"c": {"a"}}) == ["b", "c", "a"]
        assert E._in_order(["a", "b"], {"a": {"b"}, "b": {"a"}}) == ["a", "b"]                            # 서로 기대면 문서의 차례 그대로


class TestScopeAndReach:
    def test_another_kind_of_fund_is_left_out_with_the_reason(self):
        (x,) = result().excluded
        assert (x["unit"], x["target"], x["scope"], x["target_scope"]) == ("d:G09_a14", "d:XS_a12_p4", "사모펀드", "공모펀드")
        assert "G09_a14" not in _items(result())

    def test_a_duty_for_a_business_the_company_does_not_run(self):
        r = result()
        (c,) = [c for c in r.changes if c.not_applicable]
        assert c.unit == "d:XS_a20b2" and "투자중개업" in c.not_applicable and r.reach[c.key] == {}
        assert [x["code"] for x in r.cautions] == ["not_applicable"] and not any(c.key in g.change for g in r.gaps)

    def test_reach_does_not_depend_on_what_to_do(self):
        """닿은 범위는 조치와 관계없이 설계 5.1 의 뜻 그대로다 — 유지로 끝난 조항도, 조의 아랫단위도 들어 있다."""
        reach = {c.unit[2:]: {n[2:] for n in result().reach[c.key]} for c in result().changes}
        assert reach["XB_a2-10_p1"] == {"G03_a7", "G03_a7_p1", "G03_a11", "G03_a5", "M02_n12", "M02_n12-1", "M02_n15", "F04_xf1", "R01_a31", "R01_a31_p1"}
        assert {"G03_a9", "G03_a9_p1"} <= reach["XS_a12_p3"] and reach["XS_a30_i4"] == {"R01_a52_i2", "M01_n20"}

    def test_only_the_revisions_asked_for(self):
        a, b = sample()
        r = E.analyze(a, b, ["d:rev_xb_1"])
        assert {c.revision for c in r.changes} == {"d:rev_xb_1"} and len(r.changes) == 3
        got = {n: i.action for n, i in _items(r).items()}
        assert got["G03_a7"] == got["M02_n12"] == E.REVISE and "R01_a52" not in got and "G02_a5" not in got
        assert not any("rev_xs" in c for i in r.items for f in i.findings for c in f.changes)
        assert E.analyze(a, b, []).items == []


# ── 규칙 하나씩 ──────────────────────────────────────────────────────────────
def small(kind: str, target: str, edges: list[tuple[str, str, str]], aspects: tuple[str, ...] = (), basis: tuple[tuple[str, str], ...] = (), cited: str = "") -> dict[str, tuple[str, str]]:
    """외부 문서 X(제1조 ⊃ 제1항 ⊃ 제1호, 제2항)와 내규 G 의 조항들로 된 작은 그래프 → {내규 조항: (조치, 종류)}. basis = 새 조항이 적은 관계들."""
    parts = [("d:X_a1_p1", "d:X_a1"), ("d:X_a1_p1_i1", "d:X_a1_p1"), ("d:X_a1_p2", "d:X_a1")]
    mine = sorted({n for a, _, b in edges for n in (a, b) if n.startswith("G")})
    units = [f"d:{n}" for n in mine] + ["d:X_a1", *(a for a, _ in parts)]
    rows = {"changes": [("d:c1", f"d:{target}", f":{kind}")], "aspects": [("d:c1", f":{a}") for a in aspects], "internal_units": [(f"d:{n}",) for n in mine], "parts": parts,
            "units": [(u, u[:3]) for u in units], "added": [("d:c1", f"d:{target}", "d:rev")] if kind == "Added" else [],
            "added_basis": [("d:c1", f"d:{target}", f":{rel}", f"d:{to}", "d:rev") for rel, to in basis]}
    book = B.Book(links={(f"d:{a}", rel, f"d:{b}"): B.Proof(sentence=cited, cited_as="제1조제1항" if cited else "") for a, rel, b in edges}
                  | {(f"d:{target}", rel, f"d:{to}"): B.Proof(sentence=cited, cited_as="제1조제1항" if cited else "") for rel, to in basis})
    r = E.analyze(E.Answers(rows, [E.Edge(f"d:{a}", rel, f"d:{b}") for a, rel, b in edges]), book)
    return {i.node[2:]: (i.action, i.findings[0].kind) for i in r.items}


class TestRules:
    @pytest.mark.parametrize("kind, target, aspects, rel, to, want", [
        # 새 항이 생겼다 — 그 조를 이행하는 쪽에만 옮겨 적을 거리가 있다
        ("Added", "X_a1_p2", ("DutyAdded",), "implements", "X_a1", (E.REVIEW, "duty")),
        ("Added", "X_a1_p2", (), "appliesMutatis", "X_a1", (E.REVIEW, "duty")),                      # 성격을 모르면 의무로 본다(놓치지 않는 쪽)
        ("Added", "X_a1_p2", ("DutyAdded",), "basedOn", "X_a1", (E.REFER, "added")),
        ("Added", "X_a1_p2", ("TermAdded",), "implements", "X_a1", (E.REFER, "added")),
        # 없어졌다 — 바로 기대면 근거가 사라진 것, 윗단위에 기댔으면 그 일부가 바뀐 것
        ("Repealed", "X_a1_p1", (), "basedOn", "X_a1_p1", (E.REVISE, "basis")),
        ("Repealed", "X_a1_p1", (), "cites", "X_a1_p1", (E.REVISE, "basis")),
        ("Repealed", "X_a1_p1", (), "basedOn", "X_a1_p1_i1", (E.REVISE, "basis")),
        ("Repealed", "X_a1_p1", (), "dependsOnDefinition", "X_a1_p1", (E.REVIEW, "basis")),
        ("Repealed", "X_a1_p1", (), "basedOn", "X_a1", (E.REVIEW, "content")),
        ("Repealed", "X_a1_p1", (), "cites", "X_a1", (E.REFER, "cited")),
        # 고쳐졌다 — 성격에 따라
        ("Amended", "X_a1_p1", ("WordingOnly",), "basedOn", "X_a1_p1", (E.REFER, "wording")),
        ("Amended", "X_a1_p1", ("ValueChanged",), "basedOn", "X_a1_p1", (E.REFER, "near")),           # 그 값을 정해 두지 않은 조항이다
        ("Amended", "X_a1_p1", ("ValueChanged", "DutyStrengthened"), "basedOn", "X_a1_p1", (E.REVIEW, "content")),
        ("Amended", "X_a1_p1", (), "basedOn", "X_a1_p1", (E.REVIEW, "content")),
        ("Amended", "X_a1_p1", (), "cites", "X_a1_p1", (E.REFER, "cited")),
        ("Amended", "X_a1_p1", ("TermChanged",), "dependsOnDefinition", "X_a1_p1", (E.REVIEW, "term_use")),
        ("Amended", "X_a1_p1", ("DutyStrengthened",), "dependsOnDefinition", "X_a1_p1", (E.REFER, "term_use")),
    ])
    def test_relation_and_nature_of_the_change_decide(self, kind, target, aspects, rel, to, want):
        assert small(kind, target, [("G_a1", rel, to)], aspects) == {"G_a1": want}

    def test_a_new_provision_that_limits_or_supplements_an_old_one(self):
        """새 제2항이 제1항에 예외를 두면 제1항에 기대던 내규를 본다. 단서를 겨냥했으면 그 단서에 기댄 조항만 고칠 거리다."""
        lean = [("G_a1", "basedOn", "X_a1_p1")]
        assert small("Added", "X_a1_p2", lean, ("DutyAdded",), (("exceptionTo", "X_a1_p1"),)) == {"G_a1": (E.REVIEW, "restricted")}
        assert small("Added", "X_a1_p2", [("G_a1", "cites", "X_a1_p1")], ("DutyAdded",), (("exceptionTo", "X_a1_p1"),)) == {"G_a1": (E.REFER, "restricted")}
        assert small("Added", "X_a1_p2", lean, ("DutyAdded",), (("exceptionTo", "X_a1_p1"),), cited="제1조제1항 단서에 따라 할 수 있다.") == {"G_a1": (E.REVIEW, "restricted")}
        assert small("Added", "X_a1_p2", lean, ("DutyAdded",), (("basedOn", "X_a1_p1"),)) == {"G_a1": (E.REFER, "supplemented")}
        assert small("Added", "X_a1_p2", [("G_a1", "implements", "X_a1_p1")], ("DutyAdded",), (("basedOn", "X_a1_p1"),)) == {"G_a1": (E.REVIEW, "supplemented")}
        # 같은 조의 다른 항을 가리킨 새 항(「제1항의 상품에 대한 해제일은 …」)은 그 항이 정한 것에 보태는 것이다 — 준용한 것은 아니다
        assert small("Added", "X_a1_p2", lean, ("DutyAdded",), (("cites", "X_a1_p1"),)) == {"G_a1": (E.REFER, "supplemented")}
        assert small("Added", "X_a1_p2", [("G_a1", "implements", "X_a1_p1")], (), (("cites", "X_a1_p1"),)) == {"G_a1": (E.REVIEW, "supplemented")}
        assert small("Added", "X_a1_p2", lean, ("DutyAdded",), (("appliesMutatis", "X_a1_p1"),)) == {"G_a1": (E.REFER, "mentioned")}

    @pytest.mark.parametrize("sentence, cited, want", [
        ("제5조제1항 단서에 따라 보고할 수 있다.", "제5조제1항", True), ("제5조 제1항단서에도 불구하고", "제5조제1항", True),
        ("제5조제1항에 따라 승인한다. 단서는 따로 정한다.", "제5조제1항", False), ("제1항 단서에 따라", "", False)])
    def test_was_it_the_proviso_that_was_cited(self, sentence, cited, want):
        assert E._proviso(B.Proof(sentence=sentence, cited_as=cited)) is want
        assert E._proviso(None) is False

    def test_only_what_must_change_passes_the_work_on(self):
        chain = [("G_a1", "basedOn", "X_a1_p1"), ("G_a2", "appliesMutatis", "G_a1"), ("G_a3", "cites", "G_a1"), ("G_a4", "cites", "G_a2"), ("G_a5", "basedOn", "G_a2")]
        assert small("Amended", "X_a1_p1", chain, ("DutyStrengthened",)) == {
            "G_a1": (E.REVIEW, "content"), "G_a2": (E.FOLLOW, "chain"), "G_a3": (E.FOLLOW, "chain"),      # 고칠 조항을 인용하면 함께 본다
            "G_a4": (E.REFER, "cited"), "G_a5": (E.FOLLOW, "chain")}                                      # 연동인 조항을 인용한 것은 참고, 근거로 삼은 것은 연동
        # 앞이 고칠 것이 아니면 뒤도 아니다
        assert {a for a, _ in small("Amended", "X_a1_p1", chain, ("WordingOnly",)).values()} == {E.REFER}

    def test_a_moved_number_reaches_only_those_who_wrote_the_number(self):
        r = result()
        moved = next(c for c in r.changes if c.type == "Renumbered")
        assert {n[2:]: v["hops"] for n, v in r.reach[moved.key].items()} == {"R01_a52_i2": 1, "M01_n20": 1}
        f = next(f for f in _items(r)["R01_a52"].findings if f.kind == "number")
        assert (f.facts["old"], f.facts["new"]) == ("제30조제4호", "제30조제5호") and f.facts["cited_as"]


class TestNewProvisions:
    """새로 생긴 조항이 내규에 닿는 두 길 — 이미 정해 둔 값이 모자란 조항과, 새 의무를 적을 조항. 둘 다 거기에 기대는 조항까지 함께 본다."""

    HEAD = '+++\ncode = "{code}"\ntitle = "{title}"\nkind = "{kind}"\n{owner}version = "{version}"\npartial = true\n{revision}+++\n'

    @classmethod
    def material(cls) -> tuple[E.Answers, B.Book]:
        def doc(name: str, code: str, title: str, kind: str, version: str, body: str, revision: str = "") -> M.Manuscript:
            rev = f'[revision]\nkey = "{revision}"\nlabel = "{revision}"\neffective = "{version}"\n' if revision else ""
            owner = 'owner = "U_gen"\n' if kind.startswith("Internal") else ""
            return M.parse(cls.HEAD.format(code=code, title=title, kind=kind, owner=owner, version=version, revision=rev) + body, name)

        first = "제3조(기록) 회사는 다음 각 호의 사항을 지켜야 한다.\n1. {{req er_book Duty label \"장부의 작성\"|장부를 작성할 것}}\n"
        second = (first + "2. {{req er_copy Duty label \"사본의 작성\"|사본을 따로 둘 것}}\n@aspect DutyAdded\n"
                  "제4조(보존) 회사는 {{req er_keep Retention AtLeast 5 Year covered ir_keep label \"기록의 보존 기간\"|기록을 5년 이상 보존}}하여야 한다.\n@aspect DutyAdded\n")
        tail = "제5조(통지) 회사는 {{req er_tell Deadline AtMost %d BusinessDay label \"통지 기한\"|%d영업일 이내}}에 알려야 한다.\n%s"
        docs = [doc("x1", "X", "협회 기록기준(예시)", "SROStandard", "2026-01-01", first + tail % (5, 5, "")),
                doc("x2", "X", "협회 기록기준(예시)", "SROStandard", "2027-01-01", second + tail % (5, 5, ""), "rev_x_1"),
                doc("x3", "X", "협회 기록기준(예시)", "SROStandard", "2028-01-01", second.replace("@aspect DutyAdded\n", "") + tail % (3, 3, "@aspect ValueChanged\n"), "rev_x_2"),
                doc("g", "G", "기록 관리 지침", "InternalGuideline", "2026-02-01",
                    "제2조(보존) 총무팀은 기록을 {{req ir_keep Retention AtLeast 3 Year label \"기록의 보존 기간(지침)\"|3년 이상 보존}}한다.\n"
                    "제4조(장부) {{req ir_book Duty implements er_book label \"장부의 작성(지침)\"|총무팀은 장부를 적는다}}.\n"
                    "제6조(통지) 총무팀은 {{req ir_tell Deadline AtMost 5 BusinessDay implements er_tell label \"통지 기한(지침)\"|5영업일 이내}}에 알린다.\n"),
                doc("m", "M", "총무 매뉴얼", "InternalManual", "2026-03-01",
                    "제1조(보존) 담당자는 「기록 관리 지침」 {{cite G.a2 → basedOn}}에 따라 문서함을 정리한다.\n"
                    "제2조(장부) 담당자는 「기록 관리 지침」 {{cite G.a4 → basedOn}}에 따라 장부를 적는다.\n")]
        c = M.Corpus({**di_trip.SPACE}, docs)
        return I.Graph(c.facts("rec", at={"X": "2026-01-01"})).answers(E.NEEDS), I.book(c)

    def test_who_leans_on_a_provision_that_falls_short_or_takes_the_new_duty(self):
        a, b = self.material()
        r = E.analyze(a, b, ["d:rev_x_1"])
        assert {n: (i.action, i.findings[0].kind) for n, i in _items(r).items()} == {
            "G_a2": (E.REVISE, "value"), "M_a1": (E.FOLLOW, "chain"),        # 새 조항은 5년, 지침은 3년 — 지침을 따르는 매뉴얼도 함께 본다
            "G_a4": (E.ADD, "gap"), "M_a2": (E.FOLLOW, "chain")}             # 새 의무를 적을 조와, 그 조에 기대는 매뉴얼
        assert _items(r)["M_a2"].findings[0].upstream == "d:G_a4"
        # 새 의무를 적을 조에서 끝나는 길에는 그 의무를 정한 외부 조항을 붙인다 — 화면의 영향 경로는 외부 조항에서 시작한다
        way = next(i for i in W.view(r, b)["items"] if i["node"] == "d:M_a2")["findings"][0]["path"]
        assert [(x["from"], x["basis"], x["to"]) for x in way] == [("d:M_a2", "text", "d:G_a4"), ("d:G_a4", "place", "d:X_a3_i2")]
        assert W.path(b, _items(r)["M_a2"].findings[0])[-1]["to"] == "d:G_a4"

    def test_a_new_duty_is_written_in_a_guideline_before_a_manual(self):
        """매뉴얼이 그 일의 일부를 정해 두었어도 새 의무는 지침에 적는다 — 매뉴얼은 그것을 따른다. 주제가 같다는 것은 이미 이어진 조보다 약하다(내규가 많아져도)."""
        a, b = self.material()
        part = replace(b, partial={"d:X_a3_i2": [("d:M_a2", B.Proof("LLM", share=1.0))]})
        g = E.analyze(a, part, ["d:rev_x_1"]).gaps[0]
        assert [(p.node[2:], p.score) for p in g.places] == [("G_a4", E.SIBLING), ("M_a2", E.PARTIAL)]
        assert E.TOPIC < E.RESTRICTED == E.PARTIAL and E.SIBLING < E.TOPIC

    def test_adding_a_duty_does_not_touch_those_who_use_a_word_defined_there(self):
        """의무를 적을 조에 용어의 정의가 있어도, 그 용어를 쓰는 조항까지 함께 볼 것은 없다 — 글을 더할 뿐 뜻은 그대로다."""
        a, b = self.material()
        word, leans = (E.Edge("d:G_a6", rel, "d:G_a4") for rel in ("dependsOnDefinition", "basedOn"))
        reached = lambda e: "G_a6" in _items(E.analyze(replace(a, edges=[*a.edges, e]), b, ["d:rev_x_1"]))      # noqa: E731
        assert not reached(word) and reached(leans)

    def test_a_provision_already_holding_a_sister_duty_is_where_the_new_one_goes(self):
        a, b = self.material()
        (g,) = E.analyze(a, b, ["d:rev_x_1"]).gaps
        assert g.requirement[2:] == "er_copy" and [(p.node[2:], [x["code"] for x in p.reasons]) for p in g.places] == [("G_a4", ["same_article", "sibling"])]
        assert g.places[0].score == E.SIBLING                                # 같은 조라는 까닭과 겹쳐 세지 않는다

    def test_a_revision_not_asked_for_is_not_an_old_disagreement(self):
        """다음 개정이 줄일 기한과의 차이를 「전부터 어긋나 있던 것」 이라고 하지 않는다 — 두 개정을 함께 보면 고칠 값이다."""
        a, b = self.material()
        assert [(c.lower["unit"], c.upper["unit"]) for c in E.analyze(a, b, ["d:rev_x_1"]).conflicts] == [("d:G_a2", "d:X_a4")]
        both = _items(E.analyze(a, b))
        assert (both["G_a6"].action, both["G_a6"].findings[0].kind) == (E.REVISE, "value")


class TestValues:
    @pytest.mark.parametrize("way, mine, unit, theirs, their_unit, want", [
        ("AtLeast", 5, "BusinessDay", 7, "BusinessDay", "short"), ("AtLeast", 9, "BusinessDay", 7, "BusinessDay", "stricter"), ("AtLeast", 7, "BusinessDay", 7, "BusinessDay", "meets"),
        ("AtMost", 5, "BusinessDay", 3, "BusinessDay", "short"), ("AtMost", 2, "BusinessDay", 3, "BusinessDay", "stricter"),
        ("Exactly", 3, "BusinessDay", 7, "BusinessDay", "stale"), ("Exactly", 7, "BusinessDay", 7, "BusinessDay", "meets"),
        ("AtLeast", 1, "PerQuarter", 2, "PerYear", "stricter"), ("AtLeast", 1, "PerYear", 1, "PerQuarter", "short"), ("AtLeast", 1, "PerQuarter", 4, "PerYear", "meets"),
        ("AtLeast", 36, "Month", 3, "Year", "meets"), ("AtLeast", 24, "Month", 3, "Year", "short"),
        ("AtLeast", 5, "Day", 5, "BusinessDay", "unit"), ("AtMost", 1, "Month", 30, "Day", "unit"),        # 영업일과 일은 바꿔 셀 수 없다
    ])
    def test_verdict(self, way, mine, unit, theirs, their_unit, want):
        assert E.compare(way, mine, unit, theirs, their_unit) == want

    def test_how_a_value_is_written(self):
        assert [E.amount(v, u) for v, u in (("5", "BusinessDay"), (7.0, ":BusinessDay"), ("2", "PerYear"), ("1", "PerQuarter"), ("3", "Year"))] == [
            "5영업일", "7영업일", "연 2회", "분기 1회", "3년"]


# ── 화면의 모양 ──────────────────────────────────────────────────────────────
_NODE = re.compile(r"d:[\w-]+")


def _strings(x) -> list[str]:
    return [x] if isinstance(x, str) else [s for v in (x.values() if isinstance(x, dict) else x if isinstance(x, (list, tuple)) else ()) for s in _strings(v)]


class TestView:
    @pytest.mark.parametrize("which", ["sample", "trip"])
    def test_plain_json_without_graph_names_in_the_text(self, which):
        a, b, *_ = sample() if which == "sample" else di_trip.material()
        v = W.view(E.analyze(a, b), b)
        assert json.loads(json.dumps(v, ensure_ascii=False)) == v
        assert [s for s in _strings(v) if "d:" in s and not _NODE.fullmatch(s)] == []      # 이름은 이름의 자리에만 — 글에는 「지침」 제8조제1항 으로 나온다
        assert "d:" not in W.markdown(v)
        assert v["summary"]["todo"] == sum(i["action"] in E.TO_DO for i in v["items"]) == sum(len(p["items"]) for p in v["phases"])

    def test_every_step_says_where_it_comes_from(self):
        a, b = sample()
        v = W.view(result(), b)
        steps = {(s["from"][2:], s["rel"], s["to"][2:]): s for i in v["items"] for f in i["findings"] for s in f["path"]}
        assert {s["basis"] for s in steps.values()} == set(W.BASIS_NAMES) - {"place"}      # 반영 위치로 끝나는 길은 `TestNewProvisions` 가 본다
        cited = steps[("R01_a52_i2", "cites", "XS_a30_i4")]
        assert cited["basis"] == "text" and cited["cited_as"] and "".join(cited["cited_as"].split()) in "".join(cited["sentence"].split())
        req = steps[("M02_n12-1", "fulfills", "G03_a7_p1")]
        assert (req["basis"], req["rule"]) == ("inferred", "요건 이행 관계의 프로퍼티 체인") and req["requirements"][0]["mine"]["text"] == "5영업일 이상" and req["requirements"][0]["ai"]
        up = steps[("G02_a5_i2", "inheritsContent", "XS_a20_p2_i1")]
        assert (up["upper"], up["upper_rel"], up["of"]["basis"]) == ("d:G02_a5", "근거", "text")      # 제2호는 조의 첫머리가 적은 근거를 물려받는다
        assert steps[("XS_a12", "⊃", "XS_a12_p1")]["basis"] == "structure"
        term = steps[("G02_a4", "⊃", "G02_a4_p1")] and steps[("G02_a4_p1", "dependsOnDefinition", "XS_a20_p1")]
        assert term["terms"] == [{"used": "매매제한 대상 증권", "defined": "지분증권등"}]

    def test_the_last_step_runs_backwards_when_a_new_provision_limits_the_basis(self):
        a, b, _ = di_trip.material()
        f = next(f for i in W.view(result("trip"), b)["items"] for f in i["findings"] if f["kind"] == "restricted")
        assert [(s["rel_name"], s["to_name"], s.get("reversed", False)) for s in f["path"]] == [("근거", "「출장기준(예시)」 제5조제1항", False), ("예외", "「출장기준(예시)」 제5조제2항", True)]

    def test_changes_carry_both_texts_and_both_numbers(self):
        v = W.view(result(), sample()[1])
        moved = next(c for c in v["changes"] if c["type"] == "Renumbered")
        assert (moved["old_name"], moved["name"], moved["type_label"]) == ("「표준기준(예시)」 제30조제4호", "「표준기준(예시)」 제30조제5호", "번호 변경")
        new = next(c for c in v["changes"] if c["unit"] == "d:XB_a2-8b2_p2")
        assert new["old_name"] == new["old_text"] == "" and new["new_text"].startswith("회사는 온라인 매체에") and new["aspects"] == ["의무 신설"]

    def test_report_is_a_table_a_person_can_edit(self):
        b = sample()[1]
        md = W.markdown(W.view(result(), b))
        assert md.startswith("# 외부 규정 개정에 따른 내규 영향도 분석") and "정비 대상 11개 조 — 개정 필요 8, 개정 검토 3" in md
        rows = [ln for ln in md.splitlines() if ln.startswith("| ")]
        assert len(rows) == 1 + 16 and all(ln.count("|") == 7 for ln in rows)                      # 머리줄과, 손댈 것 11 · 연동 5
        for head in ("## 미반영 의무와 반영 위치", "## 정비 순서", "## 내규 간 불일치(개정 무관)", "## 적용 범위 상이로 제외한 내규"):
            assert head in md
        assert "당사 해당 없음" in md


class TestScore:
    def test_differences_are_named(self):
        r = result("trip")
        truth = {"actions": {a: sorted(ns) for a, ns in TRIP.items()}, "findings": {"must": [["T_a6_p1", "G_a4_p1", "revise", "value"]]},
                 "gaps": {"T_a5_p2": ["G_a3"], "T_a7_i2v2": ["G_a6", "G_a5"]}, "order": {"BoardOfDirectors": 1, "ChiefExecutive": 6, "DepartmentHead": 1}}
        assert all(x.ok for x in SC.score(r, truth))
        wrong = {"actions": {"revise": ["G_a4", "G_a9"], "review": ["G_a5", "G_a2", "R_a4", "G_a7"], "add": ["G_a3"], "follow": ["M_n4"]}, "maybe": {"add": ["G_a6"]},
                 "findings": {"must": [["T_a6_p1", "G_a4_p1", "review", "value"]]}, "gaps": {"T_a5_p2": ["G_a4"]}, "conflicts": {"pairs": [["M_n3-1", "G_a4_p1"]]},
                 "order": {"ChiefExecutive": 4}}
        acts, must, gaps, pairs, order = SC.score(r, wrong)
        assert (acts.hit, acts.want) == (6, 8) and [n.split(" — ")[0] for n in acts.notes] == ["다름 G_a5", "빠짐 G_a9", "더 나옴 M_n3"]
        assert must.notes == ["빠짐 T_a6_p1 G_a4_p1 review value"] and pairs.notes == ["빠짐 M_n3-1 < G_a4_p1"]
        assert gaps.hit == 0 and len(gaps.notes) == 3 and order.hit == 0
        assert SC.report([acts]).startswith("✗ 조마다의 조치 6/8\n    ")


class TestNames:
    def test_numbers_as_they_are_cited(self):
        assert B.number_of([("a7", "Article", "제7조"), ("p2", "Paragraph", "제2항"), ("i1", "Item", "제1호")]) == "제7조제2항제1호"
        assert B.number_of([("n8", "Section", "8."), ("n8-2", "Section", "8.2")]) == "8.2"
        assert B.number_of([("xf1", "Form", "서식 1"), ("i3", "Item", "제3호")]) == "서식 1 제3호"
        assert B.number_of([("ad1", "Addendum", "부칙"), ("a2", "Article", "제2조")]) == "부칙 제2조"

    def test_where_a_label_came_from_is_not_part_of_the_label(self):
        assert [B.bare_label(x) for x in ("심사결과 통보 기한(개정)", "보관 기간 (매뉴얼)", "통보 기한(옮겨 적음)", "신청 기한(온라인)", None)] == [
            "심사결과 통보 기한", "보관 기간", "통보 기한", "신청 기한(온라인)", ""]

    def test_numbers_used_in_the_question_do_not_reach_the_reader(self):
        assert B._say("C1 은 N2-1 의 요건을 그대로 옮겼다") == "요건을 그대로 옮겼다"

    def test_an_unknown_name_still_has_a_name(self):
        """그래프가 테이블보다 낡았으면 이름을 모르는 조항이 있을 수 있다 — 멈추지 않는다."""
        b = B.Book()
        assert b.name("d:G_a1") == "G_a1" and b.line("d:G_a1") == ["d:G_a1"] and b.doc_of("d:G_a1") is None

    def test_labels_of_relations_are_complete(self):
        assert set(O.EDGE_RELS) <= set(W.REL_NAMES)
        assert {f.kind for w in ("sample", "trip") for i in result(w).items for f in i.findings} <= set(E.KINDS)
