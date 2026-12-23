"""문서 변경 영향도 분석 — 테이블의 행을 층별 트리플로 바꾸는 매핑(`app/di_mapping.py`)과 그래프를 맞추는 방법 고르기(`di_graph.plan_sync`). DB 없이 1초.

지키는 것: ① 표본 원고에서 추출하고 비교한 것을 매핑하면 원고의 정답 그래프와 같다 — 구조와 변경 이벤트는 전부, 관계는 LLM 이 읽어야 하는 것만 빼고
(무엇이 비는지를 `WAITING` 이 적어 둔다). LLM 이 다 맞게 읽었다면 그 자리가 채워진다(`LEFT` 가 그래도 비는 것) ② 층은 그 사실을 얻은 방법으로 정한다(규칙 · 사람 → 관계(규칙), LLM → 관계(LLM), 겹치면 규칙,
변경 층에만 있는 것에 걸린 관계는 변경 층) ③ 어느 버전을 기준으로 하고 어디까지를 변경으로 볼지 ④ 넣지 않는 것과 알리는 것
⑤ 그래프를 맞출 때 가장 싼 길을 고른다.
테이블에서 읽은 재료가 추출한 것에서 바로 만든 재료와 같다는 것은 `tests/test_di_store.py` 가, 실제 그래프에서 맞추는 것은 `tests/test_di_graph.py` 가 본다.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest
from di_fake_llm import sample_reader

from app import di_diff as D
from app import di_extract as X
from app import di_graph as G
from app import di_llm as L
from app import di_mapping as M
from app import di_onto as O
from app import di_split as S
from app.di_facts import Facts
from app.di_manuscript import Corpus
from app.di_pdftext import from_text

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"
KEY = "t"

# 규칙만으로는 비는 것 — (층, 관계) → 정답에는 있는데 매핑한 것에 없는 줄 수. 뜻으로 잇는 이행 · 주제 · 책임 역할 · 적용 범위 · 값이 없는 의무는 LLM 이나 사람의 몫이다
WAITING = {("관계", ":appliesTo"): 4, ("관계", ":basedOn"): 1, ("관계", ":cites"): 1, ("관계", ":defersTo"): 1, ("관계", ":direction"): 2, ("관계", ":hasTopic"): 6,
           ("관계", ":implements"): 2, ("관계", ":implementsRequirement"): 6, ("관계", ":paramKind"): 2, ("관계", ":paramUnit"): 1, ("관계", ":responsibleRole"): 2,
           ("관계", ":statedIn"): 2, ("관계", ":usesTerm"): 2, ("관계", "rdf:type"): 2, ("속성", "rdfs:label"): 13,
           ("변경", ":adoptsTerm"): 1, ("변경", ":affectsRequirement"): 1, ("변경", ":appliesTo"): 1, ("변경", ":effectiveDate"): 1, ("변경", ":effectiveFor"): 1,
           ("변경", ":implementsRequirement"): 1, ("변경", ":paramKind"): 1, ("변경", ":statedIn"): 1, ("변경", "rdf:type"): 1, ("변경", "rdfs:label"): 2}

# LLM 이 다 맞게 읽어도 비는 것: 외부 문서의 주제(신설 조문의 것만 읽는다) · 조에 적힌 역할을 항에서 읽은 것 · 규칙이 다르게 정한 인용의 종류와 문서 이름으로만 가리킨 용어 ·
# 값이 같은 두 숫자 가운데 규칙이 고른 것 · 대상마다 다른 시행일(원고에만 있고 글에는 없다) · 이름(정답은 사람이 지은 것)
LEFT = {("관계", ":basedOn"): 1, ("관계", ":cites"): 1, ("관계", ":hasTopic"): 2, ("관계", ":implementsRequirement"): 1, ("관계", ":responsibleRole"): 1,
        ("관계", ":usesTerm"): 2, ("속성", "rdfs:label"): 13, ("변경", ":effectiveDate"): 1, ("변경", ":effectiveFor"): 1, ("변경", "rdfs:label"): 1}


@cache
def sample(llm: bool = False) -> tuple[Corpus, M.Snapshot]:
    corpus = Corpus.load(str(SAMPLE))
    got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
    diffs = D.diff_space(got, lib)
    reading = asyncio.run(L.read_space(corpus.space, got, lib, diffs, sample_reader().ask, votes=1)) if llm else None
    metas = {}
    for code, vs in corpus.series.items():
        for d in vs:
            metas[(code, d.version)] = (d.owner, tuple(d.scopes))
            if d.revision:
                diffs[(code, d.version)].given(d.revision.get("label"), str(d.revision.get("effective") or "") or None)
    return corpus, M.from_extraction(KEY, corpus.space, got, lib, diffs, metas, reading)


@cache
def mapped(llm: bool = False) -> M.Mapped:
    return M.to_facts(sample(llm)[1])


# ── 지어낸 짧은 문서로 ───────────────────────────────────────────────────────
OUT = """제1조(목적) 이 기준은 회사가 지켜야 할 사항을 정한다.
제2조(정의) 이 기준에서 "광고물"이란 회사가 고객에게 보이는 글과 그림을 말한다.
제3조(보존) ① 회사는 광고물을 5년 이상 보존하여야 한다.
② 회사는 다음 각 호의 기록을 보존한다. 다만, 제1호의 경우에는 줄일 수 있다.
1. 심의 기록
2. 게시 기록
"""
IN = """제1조(목적) 이 지침은 기준 제1조에 따라 필요한 사항을 정한다.
제2조(보관) 마케팅부는 기준 제3조제1항에 따라 광고물을 5년간 보관한다.
"""


def doc(text: str, version: str, code: str = "K", title: str = "기준", kind: str = "SROStandard") -> S.XDoc:
    return S.split(from_text(f"{title}\n{text.strip()}\n"), code=code, title=title, short="", kind=kind, version=version, pages=0)


def snap(*docs: S.XDoc, cfg: dict | None = None, metas: dict | None = None) -> M.Snapshot:
    got, lib = X.extract_space(list(docs))
    return M.from_extraction(KEY, cfg or {}, got, lib, D.diff_space(got, lib), metas)


def pair(new: str = "", cfg: dict | None = None) -> M.Snapshot:
    """외부 기준(버전 하나 또는 둘)과 그것을 가리키는 내부 지침."""
    return snap(doc(OUT, "2026-01-01"), *([doc(new, "2026-06-01")] if new else []), doc(IN, "2026-02-01", "G", "지침", "InternalGuideline"), cfg=cfg)


def facts_of(m: M.Mapped) -> dict[str, set[tuple[str, str, str]]]:
    return {k: set(v) for k, v in M._named(m.facts).items()}


def add_ref(s: M.Snapshot, code: str, unit: str, ref: M.Ref, version: int = 0) -> M.Snapshot:
    s.series[code][version].units[unit].refs.append(ref)
    return s


class TestAgainstTheManuscript:
    def test_versions_are_chosen_just_before_the_latest_revision(self):
        m = mapped()
        assert {c: v for c, v in m.base.items() if m.upto[c] != v} == {"XB": "2025-01-01", "XS": "2026-07-01"}
        assert m.upto["XB"] == m.upto["XS"] == "2027-01-04"
        assert m.revisions == ["rev_XB_20270104", "rev_XS_20270104"]
        assert not m.notes

    def test_structure_and_labels_are_the_same(self):
        corpus, _ = sample()
        truth, mine = corpus.facts(KEY, at=mapped().base).layers(), mapped().facts.layers()
        assert set(mine["STR"]) == set(truth["STR"])
        nodes = {s for s, _, _ in truth["STR"]}
        labels = lambda rows: {(s, o) for s, p, o in rows if p == O.LABEL and s in nodes}      # noqa: E731 — 조문과 문서의 이름표
        assert labels(mine["ATT"]) == labels(truth["ATT"]) and len(labels(mine["ATT"])) == len(nodes)

    def test_only_what_needs_reading_is_left_for_the_llm(self):
        corpus, _ = sample()
        rows = M.compare(corpus.facts(KEY, at=mapped().base), mapped().facts)
        assert {(r.group, r.rel): r.truth - r.found for r in rows if r.truth != r.found} == WAITING
        whole = {r.rel: r.truth for r in rows if r.group == "변경" and r.truth == r.found}
        assert whole[":changes"] == whole[":changeType"] == whole[":inRevision"] == 12 and whole[":aspect"] == 11
        assert whole[":newlyRefersTo"] == 2 and whole[":oldValue"] == 2 and whole[":newValue"] == 3 and whole[":oldLabel"] == whole[":newLabel"] == 2

    def test_rules_alone_put_nothing_in_the_llm_layer(self):
        assert mapped().facts.counts()["LLM"] == 0


class TestWhatTheLlmRead:
    """LLM 이 읽은 것(`di_llm.Reading`)이 그래프의 제자리로 가는가 — 정답대로 답하는 가짜 LLM 으로."""

    def test_a_perfect_reader_fills_what_the_rules_left(self):
        corpus, _ = sample(True)
        m = mapped(True)
        assert not m.notes and not G.overlaps(m.facts.layers())
        rows = M.compare(corpus.facts(KEY, at=m.base), m.facts)
        assert {(r.group, r.rel): r.truth - r.found for r in rows if r.truth != r.found} == LEFT

    def test_only_the_requirement_whose_meaning_was_corrected_leaves_the_rule_layer(self):
        """남이 지킬 값을 옮겨 적은 숫자(방향 Exactly)만 LLM 층으로 옮겨 간다 — 규칙이 추출한 그 밖의 것과 구조는 그대로다."""
        assert mapped().facts.layers()["STR"] == mapped(True).facts.layers()["STR"]
        a, b = facts_of(mapped()), facts_of(mapped(True))
        assert {s for s, _, _ in a["REL"] - b["REL"]} == {"d:G03_a7_p1_q2"} and not b["REL"] - a["REL"]

    def test_where_each_kind_of_fact_goes(self):
        got = facts_of(mapped(True))
        assert {("d:M01_n20-2", ":implements", "d:G02_a4_p1"), ("d:M02_n12-1_q1", ":implementsRequirement", "d:G03_a7_p1_q1"), ("d:R01_a31_p2_d1", ":defersTo", "d:XS_a12_p3_q1"),
                ("d:M02_n12", ":responsibleRole", "d:MKT_mgr"), ("d:M02_n18", ":appliesTo", "d:sc_PrivateFund"), ("d:G03_a5", ":hasTopic", "d:t_ad"),
                ("d:G03_a7_p1_q2", ":direction", ":Exactly")} <= got["LLM"]
        # 신설된 것에 걸린 것은 누가 읽었든 변경 층이다 — 개정을 갈아 끼울 때 추론에 든 그래프를 건드리지 않게
        assert {("d:G03_a5_d1", ":implementsRequirement", "d:XS_a12_p4_d1"), ("d:rev_XS_20270104_a12_p4_add", ":affectsRequirement", "d:XS_a12_p4_d1"),
                ("d:XS_a12_p4", ":appliesTo", "d:sc_PublicFund"), ("d:G03_a5_w1", ":adoptsTerm", "d:XS_a2_i7_w1")} <= got["CHG"]
        assert ("d:G03_a5_d1", ":statedIn", "d:G03_a5") in got["LLM"]

    def test_the_kind_of_a_citation_can_be_corrected(self):
        """규칙이 「인용」 이라고 한 것을 LLM 이 「근거」 라고 고치면 고친 것만 남는다."""
        got, lib = X.extract_space([doc(OUT, "2026-01-01"), doc(IN, "2026-02-01", "G", "지침", "InternalGuideline")])
        was = next(c for c in got[("G", "2026-02-01")].cites if c.src == "a2")
        to = "cites" if was.rel == "basedOn" else "basedOn"
        fix = L.Reading(links=[L.Link("G", "2026-02-01", "a2", "K", "2026-01-01", was.dst, to, "그 일을 이어받았다", was.cited_as)])
        facts = facts_of(M.to_facts(M.from_extraction(KEY, {}, got, lib, D.diff_space(got, lib), llm=fix)))
        assert ("d:G_a2", f":{to}", f"d:K_{was.dst}") in facts["LLM"] and not [t for t in facts["REL"] if t[0] == "d:G_a2" and t[2] == f"d:K_{was.dst}"]

    def test_holding_only_a_part_of_a_new_duty_stays_out_of_the_graph(self):
        got, lib = X.extract_space([doc(OUT, "2026-01-01"), doc(IN, "2026-02-01", "G", "지침", "InternalGuideline")])
        part = L.Reading(links=[L.Link("G", "2026-02-01", "a1", "K", "2026-01-01", "a3_p1", "partial", "빠진 것: 기간")])
        assert not M.to_facts(M.from_extraction(KEY, {}, got, lib, D.diff_space(got, lib), llm=part)).facts.counts()["LLM"]


class TestLayers:
    def test_layer_follows_how_the_fact_was_found(self):
        s = pair()
        add_ref(s, "G", "a1", M.Ref("implements", "K", "a3", "LLM"))
        add_ref(s, "G", "a2", M.Ref("implements", "K", "a3_p1", "HUMAN"))
        got = facts_of(M.to_facts(s))
        assert ("d:G_a1", ":implements", "d:K_a3") in got["LLM"]
        assert ("d:G_a2", ":implements", "d:K_a3_p1") in got["REL"]
        assert ("d:G_a2", ":basedOn", "d:K_a3_p1") in got["REL"]              # 규칙이 추출한 인용

    def test_the_rule_wins_when_both_found_it(self):
        m = M.to_facts(add_ref(pair(), "G", "a2", M.Ref("basedOn", "K", "a3_p1", "LLM")))
        assert not m.facts.counts()["LLM"] and m.skipped["규칙이 이미 추출한 것을 LLM 도 읽은 관계"] == 1
        assert not G.overlaps(m.facts.layers())

    def test_a_duty_read_by_the_llm_keeps_its_skeleton_in_the_llm_layer(self):
        s = pair()
        s.series["G"][0].reqs["a1_x1"] = M.Requirement("a1_x1", "a1", "Duty", None, None, None, "지침의 제정", "LLM", [M.Ref("implementsRequirement", "K", "a3_p1_q1", "LLM")])
        got = facts_of(M.to_facts(s))
        assert {("d:G_a1_x1", ":statedIn", "d:G_a1"), ("d:G_a1_x1", ":implementsRequirement", "d:K_a3_p1_q1")} <= got["LLM"]
        assert ("d:G_a1_x1", "rdfs:label", '"지침의 제정"@ko') in got["ATT"]

    def test_only_confirmed_tags_and_dictionary_names_go_in(self):
        cfg = {"role": {"R_a": {"label": "준법감시인"}}, "topic": {"t_a": {"label": "광고"}}}
        s = pair(cfg=cfg)
        add_ref(s, "G", "a1", M.Ref("responsibleRole", "", "R_a", "LLM"))
        add_ref(s, "G", "a1", M.Ref("hasTopic", "", "t_없다", "LLM"))
        m = M.to_facts(s)
        assert ("d:G_a1", ":responsibleRole", "d:R_a") in facts_of(m)["LLM"]
        assert len(m.notes) == 1 and "사전에 없는" in m.notes[0]

    def test_owner_and_scope_of_a_document(self):
        cfg = {"org": {"U_a": {"label": "준법감시실"}}, "scope": {"sc_a": {"label": "펀드"}, "sc_b": {"label": "일임"}}}
        got = facts_of(M.to_facts(snap(doc(IN, "2026-02-01", "G", "지침", "InternalGuideline"), cfg=cfg, metas={("G", "2026-02-01"): ("U_a", ("sc_a", "sc_b"))})))
        assert {("d:G", ":ownedBy", "d:U_a"), ("d:G", ":appliesTo", "d:sc_a"), ("d:G", ":appliesTo", "d:sc_b")} <= got["REL"]


class TestDifferences:
    """저장한 것과 다시 읽은 것의 비교 — 어디가 다른지 말한다."""

    def test_the_place_in_the_graph_is_not_a_difference(self):
        a, b = pair(), pair()
        b.series["K"][0].role = M.BASE                                         # 그래프를 만든 쪽이 테이블에 적는 값
        assert a != b and M.differences(a, b) == []

    def test_it_says_where(self):
        a, b, c = pair(), pair(), pair()
        unit = next(iter(b.series["G"][0].units))
        b.series["G"][0].units[unit].refs.append(M.Ref("hasTopic", "", "t_a", "LLM"))
        (line,) = M.differences(a, b)
        assert line.startswith(f"G@2026-02-01 units: 1곳 {unit} — ") and "t_a" in line
        c.series["G"][0].owner = "U_other"
        del c.series["K"]
        assert [x.split(" ")[0] for x in M.differences(a, c)] == ["문서", "G@2026-02-01"]


class TestVersions:
    def test_a_single_version_is_the_base(self):
        assert M.choose_versions(pair()) == ({"G": "2026-02-01", "K": "2026-01-01"},) * 2

    def test_first_time_the_base_is_just_before_the_latest_revision(self):
        # 외부 기준은 6월에 개정됐고, 내부 지침은 3월에 이미 한 번 고쳤다 — 지금의 지침은 고친 것이다
        s = snap(doc(OUT, "2026-01-01"), doc(OUT.replace("5년", "7년"), "2026-06-01"),
                 doc(IN, "2025-02-01", "G", "지침", "InternalGuideline"), doc(IN.replace("5년간", "6년간"), "2026-03-01", "G", "지침", "InternalGuideline"))
        base, upto = M.choose_versions(s)
        assert base == {"G": "2026-03-01", "K": "2026-01-01"} and upto == {"G": "2026-03-01", "K": "2026-06-01"}
        assert M.to_facts(s).revisions == ["rev_K_20260601"]

    def test_the_base_stays_where_it_is_when_another_version_comes(self):
        s = snap(doc(OUT, "2026-01-01"), doc(OUT.replace("5년", "7년"), "2026-06-01"), doc(OUT.replace("5년", "9년"), "2026-09-01"))
        assert M.choose_versions(s)[0] == {"K": "2026-06-01"}                 # 처음 만들 때
        s.series["K"][0].role = M.BASE
        assert M.choose_versions(s)[0] == {"K": "2026-01-01"}                 # 이미 그 앞을 기준으로 만들었다
        m = M.to_facts(s)
        assert m.revisions == ["rev_K_20260601", "rev_K_20260901"]            # 개정 둘이 한 층에 들어간다
        assert m.roles(s) == {("K", "2026-01-01"): "BASE", ("K", "2026-06-01"): "CHANGE", ("K", "2026-09-01"): "CHANGE"}

    def test_the_base_was_removed_and_loaded_again(self):
        s = snap(doc(OUT, "2026-01-01"), doc(OUT.replace("5년", "7년"), "2026-06-01"), doc(OUT.replace("5년", "9년"), "2026-09-01"))
        s.series["K"][1].role = M.CHANGE
        assert M.choose_versions(s)[0] == {"K": "2026-01-01"}

    def test_given_versions(self):
        s = snap(doc(OUT, "2026-01-01"), doc(OUT.replace("5년", "7년"), "2026-06-01"), doc(OUT.replace("5년", "9년"), "2026-09-01"))
        assert M.to_facts(s, base={"K": "2026-01-01"}, upto={"K": "2026-06-01"}).revisions == ["rev_K_20260601"]
        assert M.to_facts(s, base={"K": "2026-01-01"}, upto={"K": "2026-06-01"}).roles(s)[("K", "2026-09-01")] is None
        for bad in ({"base": {"K": "2024-01-01"}}, {"base": {"없다": "2026-01-01"}}, {"base": {"K": "2026-09-01"}, "upto": {"K": "2026-01-01"}}):
            with pytest.raises(M.MappingError):
                M.to_facts(s, **bad)


class TestRevisions:
    def test_a_new_article_brings_its_structure_and_relations_into_the_change_layer(self):
        got = facts_of(M.to_facts(pair(OUT + "제4조(점검) 회사는 제3조제1항에 따라 보존한 광고물을 분기마다 점검하여야 한다.\n")))
        assert {("d:K_a4", "rdf:type", ":Article"), ("d:K_a4", ":inDocument", "d:K"), ("d:K_a4", ":cites", "d:K_a3_p1"),
                ("d:rev_K_20260601_a4_add", ":newlyRefersTo", "d:K_a3_p1")} <= got["CHG"]
        assert ("d:K_a4", "rdfs:label", '"기준 제4조(점검)(신설)"@ko') in got["CHG"]
        assert ("d:K_a4_q1", ":statedIn", "d:K_a4") in got["CHG"] and ("d:K_a4", ":usesTerm", "d:K_a2_w1") in got["CHG"]
        assert not any("K_a4" in s for lay in ("STR", "REL", "LLM", "ATT") for s, _, _ in got[lay])

    def test_a_body_that_became_the_first_paragraph_is_not_new(self):
        new = OUT.replace("제1조(목적) 이 기준은 회사가 지켜야 할 사항을 정한다.",
                          "제1조(목적) ① 이 기준은 회사가 지켜야 할 사항을 정한다.\n② 회사는 필요한 기준을 따로 둘 수 있다.")
        got = facts_of(M.to_facts(pair(new)))["CHG"]
        label = {s: o for s, p, o in got if p == "rdfs:label"}
        assert label["d:K_a1_p2"].startswith('"기준 제1조 제2항(신설)') and label["d:K_a1_p1"] == '"기준 제1조 제1항"@ko'

    def test_what_the_base_article_already_said_is_not_said_again(self):
        out = OUT.replace("제1조(목적) 이 기준은", "제1조(목적) 이 기준은 제2조에 따른 광고물에 관하여")
        new = out.replace("제1조(목적) 이 기준은", "제1조(목적) ① 이 기준은") + "② 회사는 필요한 기준을 따로 둘 수 있다.\n"
        new = new.replace("② 회사는 필요한 기준을 따로 둘 수 있다.\n", "").replace("정한다.\n제2조", "정한다.\n② 회사는 필요한 기준을 따로 둘 수 있다.\n제2조")
        s = snap(doc(out, "2026-01-01"), doc(new, "2026-06-01"))
        assert any(r.key == "a2" for r in s.series["K"][1].units["a1_p1"].refs)      # 새 버전의 제1항이 제2조를 가리킨다
        got = facts_of(M.to_facts(s))["CHG"]
        assert not [t for t in got if t[0] == "d:K_a1_p1" and t[1] in (":basedOn", ":cites")]      # 본문이 이미 적던 관계다

    def test_a_link_from_the_llm_to_something_new_goes_to_the_change_layer(self):
        s = pair(OUT + "제4조(점검) 회사는 광고물을 분기마다 점검하여야 한다.\n")
        s.series["G"][0].reqs["a2_q1"].refs.append(M.Ref("implementsRequirement", "K", "a4_q1", "LLM"))
        got = facts_of(M.to_facts(s))
        assert ("d:G_a2_q1", ":implementsRequirement", "d:K_a4_q1") in got["CHG"] and not got["LLM"]

    def test_a_citation_written_after_the_revision_is_reported(self):
        # 지침의 버전 날짜가 개정보다 뒤라 새 번호로 풀렸다 — 기준 버전에는 그 조가 없다
        s = snap(doc(OUT, "2026-01-01"), doc(OUT + "제4조(점검) 회사는 광고물을 점검하여야 한다.\n", "2026-06-01"),
                 doc("제1조(점검) 마케팅부는 기준 제4조에 따라 점검한다.\n", "2026-07-01", "G", "지침", "InternalGuideline"))
        m = M.to_facts(s)
        assert len(m.notes) == 1 and "G_a1 → K_a4" in m.notes[0] and "뒤에 생긴" in m.notes[0]

    def test_no_comparison_stored(self):
        s = pair(OUT.replace("5년", "7년"))
        s.series["K"][1].revision = None
        with pytest.raises(M.MappingError, match="비교한 결과가 없습니다"):
            M.to_facts(s)


class TestWhatStaysOut:
    def test_a_paragraph_pointing_at_its_own_items(self):
        s = pair()
        assert any(r.key == "a3_p2_i1" for r in s.series["K"][0].units["a3_p2"].refs)
        m = M.to_facts(s)
        assert m.skipped == {"자기 윗단위나 아랫단위를 가리킨 인용": 1}
        assert not [t for t in facts_of(m)["REL"] if t[0] == "d:K_a3_p2" and t[2] == "d:K_a3_p2_i1"]

    def test_numbers_in_the_addendum(self):
        s = snap(doc(OUT + "부칙 <2026. 1. 1.>\n제1조(시행일) 이 기준은 공포 후 3개월 이내에 시행한다.\n", "2026-01-01"))
        assert [q for q in s.series["K"][0].reqs.values() if q.unit.startswith("ad")]
        m = M.to_facts(s)
        assert m.skipped["부칙의 숫자"] == 1 and not [t for t in facts_of(m)["REL"] if t[0].startswith("d:K_ad") and t[1] == ":statedIn"]

    def test_a_date_that_is_not_a_date(self):
        s = pair(OUT.replace("5년", "7년"))
        s.series["K"][1].revision.effective = "공포한 날"
        m = M.to_facts(s)
        assert len(m.notes) == 1 and "시행일" in m.notes[0]

    def test_values_outside_the_vocabulary_are_refused(self):
        s = pair()
        s.series["G"][0].reqs["a2_q1"] = replace(s.series["G"][0].reqs["a2_q1"], kind="Weekly")
        with pytest.raises(M.MappingError, match="어휘에 없는"):
            M.to_facts(s)
        with pytest.raises(M.MappingError, match="문서 코드"):
            M.to_facts(snap(doc(OUT, "2026-01-01", "k-1")))
        with pytest.raises(M.MappingError):
            M.to_facts(M.Snapshot(KEY, {}))

    def test_a_place_that_appears_twice_gets_a_legal_name(self):
        s = snap(doc(OUT + "부칙 <2026. 1. 1.>\n이 기준은 2026년 1월 1일부터 시행한다.\n부칙 <2026. 1. 1.>\n이 기준은 다시 시행한다.\n", "2026-01-01"))
        assert [k for k in s.series["K"][0].units if "#" in k] == ["ad20260101#2"] and M.local("K", "ad20260101#2") == "K_ad20260101-r2"
        assert ("d:K_ad20260101-r2", "rdf:type", ":Addendum") in facts_of(M.to_facts(s))["STR"]


class TestCompare:
    def test_generated_names_are_matched_by_where_they_are_written(self):
        a, b = Facts(KEY), Facts(KEY)
        for f, term, req in ((a, "tm_ad", "er_keep"), (b, "K_a2_w1", "K_a3_q1")):
            f.doc("K", "InternalGuideline", "기준")
            f.unit("K_a2", "Article", "K", None, "제2조")
            f.unit("K_a3", "Article", "K", None, "제3조")
            f.term(term, "광고물", "K_a2")
            f.req(req, "K_a3", "Retention", "AtLeast", "Year", 5)
            f.rel("K_a3", "usesTerm", term)
        rows = M.compare(a, b)
        assert all(r.truth == r.found and not r.extra for r in rows)
        b.req("K_a3_q2", "K_a3", "Duty")
        a.rel("K_a3", "basedOn", "K_a2")
        rows = {(r.group, r.rel): r for r in M.compare(a, b)}
        assert rows[("관계", ":basedOn")].missed == [("d:K_a3", ":basedOn", "d:K_a2")] and rows[("관계", ":statedIn")].extra == 1
        assert "basedOn" in M.report(list(rows.values()))


class TestPlan:
    """지금 그래프와 원하는 사실 → 무엇을 할 것인가."""

    def state(self, *, missing: bool = False, onto: bool = True, inferred: str | None = "VALID", collection: bool = True) -> dict:
        return {"graphs": [{"exists": not missing or k != "CHG"} for k in G.GRAPH_LAYERS], "onto_current": onto, "onto_version": "옛것", "inferred": {"status": inferred},
                "collection": {"exists": collection}}

    def layers(self, **more: list) -> dict[str, list[O.Triple]]:
        base = {"STR": [("a", "p", "b")], "REL": [("a", "q", "b")], "LLM": [], "ATT": [("a", "l", '"가"@ko')], "CHG": []}
        return {k: v + more.get(k, []) for k, v in base.items()}

    def test_nothing_to_do(self):
        assert G.plan_sync(self.state(), self.layers(), self.layers()).how == "none"

    def test_only_layers_outside_the_inference(self):
        p = G.plan_sync(self.state(), self.layers(), self.layers(CHG=[("c", "p", "a")]))
        assert (p.how, p.replace, p.add) == ("replace", ("CHG",), {})
        p = G.plan_sync(self.state(), self.layers(ATT=[("x", "l", "y")], CHG=[("c", "p", "a")]), self.layers())      # 지우기만 있어도 추론은 그대로다
        assert (p.how, p.replace) == ("replace", ("ATT", "CHG"))

    def test_added_facts_are_inferred_incrementally(self):
        p = G.plan_sync(self.state(), self.layers(), self.layers(LLM=[("a", "i", "b")], CHG=[("c", "p", "a")]))
        assert (p.how, p.add, p.replace) == ("extend", {"LLM": [("a", "i", "b")]}, ("CHG",))
        assert G.plan_sync(self.state(inferred="INCOMPLETE"), self.layers(), self.layers()).how == "extend"      # 더해 놓고 추론을 못 했다

    def test_a_removed_or_moved_fact_means_building_again(self):
        p = G.plan_sync(self.state(), self.layers(REL=[("x", "q", "y")]), self.layers())
        assert (p.how, p.removed) == ("build", 1)
        assert G.plan_sync(self.state(), self.layers(LLM=[("x", "q", "y")]), self.layers(REL=[("x", "q", "y")])).how == "build"      # LLM 이 읽은 것을 규칙도 추출하게 됐다

    def test_broken_or_old_graphs(self):
        same = self.layers()
        assert G.plan_sync(self.state(missing=True), {}, same).how == "build"
        assert G.plan_sync(self.state(onto=False), same, same).how == "build"
        assert G.plan_sync(self.state(inferred=None), same, same).how == "build"
        assert G.plan_sync(self.state(inferred="FAILED"), same, same).how == "build"
        assert G.plan_sync(self.state(inferred="INVALID"), same, same).how == "build"
        assert G.plan_sync(self.state(collection=False), same, same).how == "finish"
