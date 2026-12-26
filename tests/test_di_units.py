"""문서 변경 영향도 분석 — DB 없이 도는 단위 테스트(어휘 · 사실 적기 · 표본 · 경로 풀기 · 범위 · 질의 글 · 그래프 이름).

설계 `docs/design/10` 의 결정 가운데 코드만으로 지킬 수 있는 것을 여기서 지킨다. DB 에서의 결과는 `test_di_graph.py`(통합).
"""
from __future__ import annotations

import asyncio
import re

import pytest

from app import di_graph as G
from app import di_onto as O
from app import di_paths as P
from app import di_queries as Q
from app import di_sample
from app.di_facts import Facts
from app.di_scope import Scopes

RDF_TYPE = f"<{O.RDF_NS}type>"
VERIFIED_IN_DB = "abf3c30cfbfe"          # 통합 테스트(tests/test_di_graph.py)가 DB 에서 통과한 판의 지문 — TestSample 이 지킨다


def _local(iri: str) -> str:
    return iri.strip("<>").rsplit("#", 1)[-1]


# ── 어휘 ─────────────────────────────────────────────────────────────────────
class TestOntology:
    def test_tbox_has_no_duplicates_and_ends_with_version(self):
        t = O.tbox()
        assert len(t) == len(set(t))
        assert t[-1] == (f"<{O.VOCAB_IRI}>", f"<{O.OWL_NS}versionInfo>", f'"{O.tbox_version()}"')
        assert re.fullmatch(r"[0-9a-f]{12}", O.tbox_version())

    def test_version_follows_the_axioms(self):
        base = O._axioms()
        assert O._version(base) == O._version(list(reversed(base)))        # 차례와 무관
        assert O._version(base) != O._version(base[:-1])

    def test_counts(self):
        """어휘를 고치면 이 숫자와 설계서 4.11 을 함께 고친다."""
        kinds: dict[str, int] = {}
        for _, p, _ in O.tbox():
            kinds[_local(p)] = kinds.get(_local(p), 0) + 1
        assert kinds == {"subClassOf": 18, "subPropertyOf": 23, "type": 5, "inverseOf": 2, "propertyChainAxiom": 11,
                         "first": 23, "rest": 23, "label": 134, "versionInfo": 1}
        assert len(O.tbox()) == 240

    def test_parents_and_chains_use_known_properties(self):
        for p in O.PROPS:
            assert p.parent is None or p.parent in O.PROP, p.name
            assert p.layer in (*O.LAYERS, "INF"), p.name
        for prop, steps, _ in O.CHAINS:
            assert prop in O.PROP and all(s in O.PROP for s in steps)
        assert len({tag for _, _, tag in O.CHAINS}) == len(O.CHAINS)
        for a, b in O.INVERSE:
            assert a in O.PROP and b in O.PROP
        assert set(O.TRANSITIVE) | set(O.SYMMETRIC) <= set(O.PROP)

    def test_chain_lists_are_well_formed(self):
        t = O.tbox()
        first = {s: o for s, p, o in t if p == f"<{O.RDF_NS}first>"}
        rest = {s: o for s, p, o in t if p == f"<{O.RDF_NS}rest>"}
        heads = [(s, o) for s, p, o in t if p == f"<{O.OWL_NS}propertyChainAxiom>"]
        assert len(heads) == len(O.CHAINS)
        for (prop, steps, _), (s, node) in zip(O.CHAINS, heads, strict=True):
            assert s == O.v(prop)
            got = []
            while node != f"<{O.RDF_NS}nil>":
                got.append(_local(first[node]))
                node = rest[node]
            assert tuple(got) == steps

    def test_leaf_relations_lift_to_one_name(self):
        """가장 잔 관계 열둘(스스로 기대는 것 아홉 + 물려받은 것 셋)은 모두 `directlyDependsOn` 으로 올라간다 — 경로 질의가 한 이름으로 따라간다."""
        def ancestors(name):
            out = []
            while O.PROP[name].parent:
                name = O.PROP[name].parent
                out.append(name)
            return out
        assert len(O.LEAF_RELS) == 9 and len(O.EDGE_RELS) == 12 and len(set(O.EDGE_RELS)) == 12
        for r in O.EDGE_RELS:
            assert ancestors(r)[-1] == "directlyDependsOn", r
        for r in O.CONTENT_RELS:
            assert ancestors(r)[:2] == ["ownContentDependsOn", "contentDependsOn"], r        # 스스로 맺은 내용 관계 — 아랫단위가 물려받는 재료
        # 묶음 셋 — 등급 「반영」 은 내용과 정의 묶음만, 「확인」 은 인용 묶음을 거친 것
        groups = {r: ancestors(r)[-2] if len(ancestors(r)) > 1 else r for r in O.EDGE_RELS}
        assert set(groups.values()) == {"contentDependsOn", "definitionDependsOn", "citeDependsOn"}
        assert {r for r, g in groups.items() if g != "citeDependsOn"} == set(O.GRADE_CONTENT_RELS)
        assert {r for r, g in groups.items() if g == "citeDependsOn"} == {"cites", "inheritsCite"}
        assert O.PROP["citesDocument"].parent is None                                 # 문서 인용은 퍼뜨리지 않는다
        assert set(O.INFERRED_LEAF_RELS) == {r for r in O.LEAF_RELS if O.PROP[r].layer == "INF"}
        assert set(O.CITED_RELS) == {r for r in O.LEAF_RELS if O.PROP[r].layer == "REL"}

    def test_units_inherit_what_their_ancestors_depend_on(self):
        """윗단위가 **스스로** 기대는 것에는 아랫단위도 기댄다 — 묶음마다 사슬 하나(`within ∘ 스스로 맺은 관계 ⊑ inherits…`).

        재료에 물려받은 관계를 넣지 않는다(되먹임 없음): 손자 단위는 `within` 이 윗단위 전부를 주어 한 번에 물려받는다.
        물려받은 것을 다시 물려주게 하면(`partOf ∘ 묶음`) 나무의 깊이만큼 추론이 되풀이되어 규모에서 18분이 걸렸다(설계 3.4).
        """
        chains = {head: steps for head, steps, _ in O.CHAINS}
        own = {"inheritsContent": "ownContentDependsOn", "inheritsDefinition": "dependsOnDefinition", "inheritsCite": "cites"}
        group = {"inheritsContent": "contentDependsOn", "inheritsDefinition": "definitionDependsOn", "inheritsCite": "citeDependsOn"}
        for rel in O.INHERITED_RELS:
            assert chains[rel] == ("within", own[rel])
            assert O.PROP[rel].parent == group[rel] and O.PROP[rel].layer == "INF"   # 경로 질의는 물려받은 것도 그 묶음의 이름으로 따라간다
            assert O.PROP[own[rel]].parent == group[rel]                               # 스스로 맺은 것과 물려받은 것이 한 묶음의 두 갈래다
        assert set(O.INHERITED_RELS) == set(own)
        made = {h for h, _, _ in O.CHAINS}
        for _, steps, _ in O.CHAINS:                                                   # 물려받은 관계는 어느 사슬의 재료도 아니다
            assert not set(steps) & set(O.INHERITED_RELS)
            assert not {"contentDependsOn", "definitionDependsOn", "citeDependsOn", "directlyDependsOn"} & set(steps)
        assert set(O.INHERITED_RELS) <= made
        assert O.PROP["partOf"].parent == "within" and O.PROP["within"].layer == "INF" and O.PROP["within"].parent is None

    def test_scope_is_not_inherited_by_inference(self):
        """따르는 범위(가까운 것이 이긴다)는 추론하지 않는다 — `app/di_scope.py` 가 정한다."""
        assert "appliesTo" not in {head for head, _, _ in O.CHAINS}
        assert O.PROP["appliesTo"].layer == "REL" and O.PROP["appliesTo"].parent is None

    def test_provision_level_relations_are_not_transitive(self):
        """조문끼리 기대는 관계를 전이로 두면 이 DB 에서 추론이 끝나지 않았다(설계 3.2).

        전이는 끝이 정해진 것뿐이다 — 용어 · 범위 · 주제의 작은 계층과, 부분-전체의 닫힘 `within`(깊이가 네댓 단인 나무).
        """
        assert set(O.TRANSITIVE) == {"within", "termDependsOn", "withinScope", "withinTopic"}
        heavy = {"directlyDependsOn", "contentDependsOn", "ownContentDependsOn", "definitionDependsOn", "citeDependsOn", "partOf", "inDocument",
                 *O.EDGE_RELS}
        assert not heavy & set(O.TRANSITIVE)
        assert not any(inv in heavy for pair in O.INVERSE for inv in pair)             # 역관계도 추론하지 않는다

    def test_inferred_only_properties_have_a_source(self):
        """적지 않는 관계(layer INF)는 모두 추론이 만들 길이 있다 — 하위 관계 · 사슬 · 역 · 제한."""
        made = {p.parent for p in O.PROPS if p.parent} | {c[0] for c in O.CHAINS} | {a for a, _ in O.INVERSE} | {"approvalBody"}
        for p in O.PROPS:
            if p.layer == "INF":
                assert p.name in made, p.name

    def test_everything_has_a_korean_label(self):
        labels = {s for s, p, o in O.tbox() if p == O.LABEL and o.endswith("@ko")}
        names = [n for n, _, _ in O.NORM_CLASSES] + [n for n, _ in (*O.PROVISION_CLASSES, *O.OTHER_CLASSES)] + [p.name for p in O.PROPS]
        names += [n for vals in O.ENUMS.values() for n, _ in vals]
        assert len(names) == len(set(names))                # 종류 · 관계 · 값의 이름이 서로 겹치지 않는다
        for n in names:
            assert O.v(n) in labels, n
            assert O.label_of(n) != n

    def test_change_vocabulary_matches_the_design(self):
        assert [n for n, _ in O.ENUMS["changeType"]] == ["Added", "Amended", "Repealed", "Renumbered"]
        assert {"TermRenamed", "DutyStrengthened", "ExceptionRemoved"} <= {n for n, _ in O.ENUMS["aspect"]}
        assert "SubSubItem" in O.PROVISION_KINDS

    def test_approval_axioms(self):
        ns = O.data_ns("x")
        t = O.approval_axioms(ns, {"InternalRegulation": "BoardOfDirectors"})
        node = f"<{ns}_RstInternalRegulation>"
        assert t == [(O.v("InternalRegulation"), f"<{O.RDFS_NS}subClassOf>", node), (node, RDF_TYPE, f"<{O.OWL_NS}Restriction>"),
                     (node, f"<{O.OWL_NS}onProperty>", O.v("approvalBody")), (node, f"<{O.OWL_NS}hasValue>", O.v("BoardOfDirectors"))]
        with pytest.raises(ValueError):
            O.approval_axioms(ns, {"Norm": "BoardOfDirectors"})
        with pytest.raises(ValueError):
            O.approval_axioms(ns, {"InternalForm": "Someone"})

    def test_literals_and_short_names(self):
        assert O.ko('그는 "예"라고\n했다') == '"그는 \'예\'라고 했다"@ko'
        assert O.num(7) == f'"7"^^<{O.XSD_NS}decimal>' and O.date("2027-01-04").startswith('"2027-01-04"^^')
        ns = O.data_ns("demo")
        assert ns == "https://db26ai.example/norm/demo/"
        assert O.short(ns + "R01_a31", ns) == "d:R01_a31" and O.short(O.VOCAB_NS + "basedOn", ns) == ":basedOn"
        assert O.short(O.RDFS_NS + "label") == "rdfs:label" and O.short("글") == "글" and O.short(None) == ""
        assert "PREFIX d: <https://db26ai.example/norm/demo/>" in O.prefixes(ns)


# ── 사실 적기 ────────────────────────────────────────────────────────────────
class TestFacts:
    def test_layers(self):
        f = Facts("t")
        f.doc("R01", "InternalRegulation", "규정", owner="U1", scope="sc_A")
        f.unit("R01_a1", "Article", "R01", None, "제1조")
        f.unit("R01_a1_p1", "Paragraph", "R01", "R01_a1", "제1조 제1항")
        f.rel("R01_a1_p1", "basedOn", "X_a1")                       # 규칙이 뽑는 관계
        f.rel("R01_a1_p1", "implements", "X_a2")                    # 읽어 내야 하는 관계
        f.rel("R01_a1_p1", "implements", "X_a3", layer="REL")       # 사실마다 얻은 방법으로 층을 정한다
        f.req("r1", "R01_a1_p1", "Retention", "AtLeast", "Year", 5, "보존 기간")
        got = f.layers()
        d, v = f.d, O.v
        assert (d("R01_a1_p1"), v("partOf"), d("R01_a1")) in got["STR"] and (d("R01_a1"), v("inDocument"), d("R01")) in got["STR"]
        assert (d("R01"), v("ownedBy"), d("U1")) in got["REL"] and (d("R01"), v("appliesTo"), d("sc_A")) in got["REL"]
        assert (d("R01_a1_p1"), v("basedOn"), d("X_a1")) in got["REL"] and (d("R01_a1_p1"), v("implements"), d("X_a3")) in got["REL"]
        assert got["LLM"] == [(d("R01_a1_p1"), v("implements"), d("X_a2"))]
        assert (d("r1"), v("statedIn"), d("R01_a1_p1")) in got["REL"] and (d("r1"), v("paramValue"), O.num(5)) in got["ATT"]
        assert all(p == O.LABEL or p == v("paramValue") for _, p, _ in got["ATT"])       # 속성 층에는 이름표와 값뿐
        assert got["CHG"] == []

    def test_new_units_and_requirements_go_to_the_change_layer(self):
        f = Facts("t")
        f.unit("X_a1_p4", "Paragraph", "X", "X_a1", "제1조 제4항(신설)", layer="CHG")
        f.req("er", "X_a1_p4", "Frequency", "AtLeast", "PerYear", 1, "점검 주기", layer="CHG")
        f.revision("rev", "X", "2027-01-04")
        f.change("c1", "X_a1_p4", "Added", "rev", ("DutyAdded",), requirement="er")
        got = f.layers()
        assert got["STR"] == got["REL"] == got["LLM"] == got["ATT"] == []
        assert (f.d("X_a1_p4"), O.v("partOf"), f.d("X_a1")) in got["CHG"] and (f.d("er"), O.v("paramValue"), O.num(1)) in got["CHG"]
        assert (f.d("c1"), O.v("changes"), f.d("X_a1_p4")) in got["CHG"] and (f.d("c1"), O.v("aspect"), O.v("DutyAdded")) in got["CHG"]

    def test_refusals(self):
        f = Facts("t")
        for prop in ("directlyDependsOn", "fulfills", "dependsOnDefinition", "approvalBody", "ownerUnit"):
            with pytest.raises(ValueError):
                f.rel("a", prop, "b")                    # 추론이 만드는 관계는 적지 않는다
        with pytest.raises(ValueError):
            f.rel("a", "nothing", "b")
        with pytest.raises(ValueError):
            f.d("제1조")                                  # IRI 에 한글을 넣지 않는다
        with pytest.raises(ValueError):
            f.unit("u", "Chapter", "X", None, "장")
        with pytest.raises(ValueError):
            f.unit("u", "Article", "X", None, "조", layer="REL")
        with pytest.raises(ValueError):
            f.change("c", "u", "Moved", "rev")
        with pytest.raises(ValueError):
            f.change("c", "u", "Amended", "rev", ("Typo",))
        with pytest.raises(ValueError):
            f.req("r", "u", "Retention", "AtLeast", "Fortnight", 2)
        assert f.d("XB_a2-8b2_p2") == f"<{O.data_ns('t')}XB_a2-8b2_p2>"       # 하이픈 번호 · 가지번호

    def test_same_fact_is_kept_once(self):
        f = Facts("t")
        f.rel("a", "cites", "b")
        f.rel("a", "cites", "b")
        assert f.counts()["REL"] == 1


# ── 표본 묶음 ────────────────────────────────────────────────────────────────
class TestSample:
    def test_shape(self):
        f = di_sample.build("pytest")
        assert f.counts() == {"STR": 168, "REL": 161, "LLM": 15, "ATT": 116, "CHG": 141}
        assert G.overlaps(f.layers()) == []

    def test_this_version_was_checked_in_the_database(self):
        """어휘 · 질의 · 추론 설정 · 표본이 DB 에서 확인한 그 판인가.

        떨어지면: `DI_GRAPH_TEST=1 ./venv/bin/python -m pytest tests/test_di_graph.py -q` 를 돌려 DB 의 답이 정답표와 같은지 본 뒤(4분쯤),
        통과하면 아래 값을 `di_sample.fingerprint()` 의 새 값으로 고친다. 확인하지 않고 값만 고치지 않는다.
        """
        assert di_sample.fingerprint() == VERIFIED_IN_DB

    def test_every_name_is_declared(self):
        """관계의 양 끝이 모두 있는 것이다 — 이름을 잘못 적은 관계는 조용히 아무것도 잇지 않는다."""
        f = di_sample.build("pytest")
        layers = f.layers()
        everything = [t for ts in layers.values() for t in ts]
        declared = {s for s, p, _ in everything if p == RDF_TYPE}
        ns = f.ns
        for layer, ts in layers.items():
            for s, p, o in ts:
                for term in (s, o):
                    if term.startswith(f"<{ns}") and not term.startswith(f"<{ns}_Rst"):
                        assert term in declared, f"{layer}: {O.short(term.strip('<>'), ns)} 가 선언되지 않았다 ({_local(p)})"
                assert p.startswith((f"<{O.VOCAB_NS}", f"<{O.RDF_NS}", f"<{O.RDFS_NS}", f"<{O.OWL_NS}")), p
                if p.startswith(f"<{O.VOCAB_NS}"):
                    assert _local(p) in O.PROP, p

    def test_units_have_a_document_and_inference_layers_have_no_literals(self):
        f = di_sample.build("pytest")
        layers = f.layers()
        units = {s for layer in ("STR", "CHG") for s, p, o in layers[layer] if p == RDF_TYPE and _local(o) in O.PROVISION_KINDS}
        in_doc = {s for layer in ("STR", "CHG") for s, p, _ in layers[layer] if p == O.v("inDocument")}
        assert units and units == in_doc
        for layer in O.INFER_LAYERS:                         # 이름표 · 값은 추론에 넣지 않는다
            assert not [t for t in layers[layer] if t[2].startswith('"')], layer

    def test_changes_only_touch_the_change_layer(self):
        """개정판을 올릴 때 바뀌는 것은 변경 층뿐이다 — 추론을 다시 하지 않는다는 설계가 여기에 달렸다."""
        base = Facts("pytest")
        f = di_sample.build("pytest")
        only = Facts("pytest")
        di_sample.changes(only)
        assert only.counts()["CHG"] == f.counts()["CHG"] and base.counts()["CHG"] == 0
        assert {k: n for k, n in only.counts().items() if k != "CHG"} == {"STR": 0, "REL": 0, "LLM": 0, "ATT": 0}


# ── 경로 풀기 ────────────────────────────────────────────────────────────────
def _e(src, rel, dst, llm=False):
    return G.Edge(src, rel, dst, "LLM" if llm else "REL", llm)


class TestPaths:
    #   외부: A(조) ⊃ A1, A2(항) · A2 ⊃ A2i(호)        내부: R(조) ⊃ R1, R2 · G(조) ⊃ G1 · M · F
    PARTS = [("A1", "A"), ("A2", "A"), ("A2i", "A2"), ("R1", "R"), ("R2", "R"), ("G1", "G")]
    EDGES = [_e("R1", "basedOn", "A"), _e("R2", "basedOn", "A2"), _e("G1", "delegatedBy", "R1"), _e("M", "implements", "G1", llm=True),
             _e("F", "formFor", "M"), _e("C", "cites", "R2"), _e("K", "basedOn", "A2i")]

    def test_whole_article_dependents_see_a_new_paragraph_but_siblings_do_not(self):
        hits = P.reach(["A1"], self.EDGES, self.PARTS)
        assert set(hits) == {"A", "R1", "R", "G1", "G", "M", "F"}            # R2(제2항만 근거) · C · K 는 아니다
        assert (hits["R1"].hops, hits["R"].hops, hits["G1"].hops, hits["M"].hops, hits["F"].hops) == (1, 1, 2, 3, 4)
        assert hits["A"].hops == 0                                           # 윗단위는 0칸
        assert [(s.rel, s.to) for s in hits["G1"].path] == [("delegatedBy", "R1"), ("basedOn", "A"), (P.DOWN, "A1")]

    def test_parent_of_an_affected_unit_is_affected(self):
        hits = P.reach(["A2"], self.EDGES, self.PARTS)
        assert {"R2", "R", "C", "R1", "G1"} <= set(hits) and "K" not in hits   # K 는 아랫단위(호)에만 기댄다
        r = hits["R"]                                                          # 윗단위는 아랫단위를 거쳐 닿는다 — 걸음 수는 그대로
        assert r.hops == 1 and r.path[0].rel == P.DOWN and r.path[0].to in ("R1", "R2") and r.path[-1].to == "A2"

    def test_relation_and_llm_filters(self):
        content = P.reach(["A2"], self.EDGES, self.PARTS, rels=P.CONTENT_RELS)
        assert "C" not in content and "R2" in content                         # 인용을 거쳐야만 닿는 것은 빠진다
        written = P.reach(["A1"], self.EDGES, self.PARTS, allow_llm=False)
        assert "M" not in written and "F" not in written and "G1" in written  # LLM 이 뽑은 관계 뒤는 끊긴다

    def test_classify(self):
        imp = P.classify("A2", self.EDGES, self.PARTS)
        assert imp["R2"].grade == P.GRADE_CONTENT and imp["C"].grade == P.GRADE_CITED
        assert imp["M"].grade == P.GRADE_CONTENT and imp["M"].needs_llm and imp["M"].written_grade is None
        assert imp["G1"].written_grade == P.GRADE_CONTENT and not imp["G1"].needs_llm
        assert "K" not in imp
        below = P.classify("A2", self.EDGES, self.PARTS, include_below=True)
        assert below["K"].below and not below["R2"].below and set(below) == set(imp) | {"K"}

    def test_a_changed_unit_is_not_its_own_impact(self):
        """경로 질의는 바뀐 단위를 품은 윗단위도(내려가는 걸음만으로 닿는다), 아랫단위까지 물을 때는 바뀐 단위 자신도 돌려준다.

        바뀐 단위가 외부 문서의 것이면 내부 것만 남길 때 함께 빠진다. 내부 문서의 단위가 바뀐 경우에는 앞의 것은 단계 수 0(`container`)으로,
        뒤의 것은 `below_rows` 로 가른다 — 바뀐 조문 자신을 영향 받는 조문으로 세지 않는다.
        """
        imp = P.classify("R1", self.EDGES, self.PARTS)
        assert {n for n, i in imp.items() if i.container} == {"R"} and imp["R"].hops == 0 and not imp["G1"].container
        # `impact_below` 가 주는 줄 — 변경 c 의 바뀐 단위 A2: A2 자신(제 호 A2i 로 내려간다) · 윗단위 A · A2i 에 기대는 K · A2 에 기대는 R2
        rows = [("c", "A2"), ("c", "A"), ("c", "K"), ("c", "R2"), ("c2", "A2")]
        assert P.below_rows(rows, {"c": "A2", "c2": "G"}, self.PARTS) == [("c", "A"), ("c", "K"), ("c", "R2"), ("c2", "A2")]
        assert P.below_rows([("c", "A2i"), ("c", "A2"), ("x", "A2")], {"c": "A"}, self.PARTS) == [("x", "A2")]     # 모르는 변경의 줄은 그대로 둔다
        below = P.classify("A2", self.EDGES, self.PARTS, include_below=True)
        assert "A2" not in below and "A2i" not in below and below["A"].container and below["K"].below

    def test_inherited_edges_are_ordinary_steps(self):
        """물려받은 관계는 추론이 만들어 둔 한 단계 관계다 — 경로 풀기는 다른 관계와 똑같이 따라가고, 물려받아 닿았다는 것만 표시한다."""
        edges = [_e("Y", "basedOn", "T"), _e("Yi", "inheritsContent", "T"), _e("Z", "basedOn", "Yi"), _e("Yc", "inheritsCite", "T")]
        parts = [("Yi", "Y"), ("Yc", "Y")]
        imp = P.classify("T", edges, parts)
        assert imp["Yi"].inherited and not imp["Y"].inherited and not imp["Z"].inherited
        assert imp["Z"].hops == 2 and imp["Z"].grade == P.GRADE_CONTENT                # 호를 가리킨 조문도 본문의 근거를 따라 닿는다
        assert imp["Yc"].grade == P.GRADE_CITED and imp["Yc"].inherited

    def test_shortest_by_dependency_steps(self):
        edges = [_e("X", "basedOn", "B"), _e("B", "basedOn", "T"), _e("X", "cites", "Tp")]
        parts = [("T", "Tp")]
        hits = P.reach(["T"], edges, parts)
        assert hits["X"].hops == 1 and [(s.rel, s.to) for s in hits["X"].path] == [("cites", "Tp"), (P.DOWN, "T")]
        imp = P.classify("T", edges, parts)["X"]
        assert imp.grade == P.GRADE_CONTENT and imp.hops == 2                 # 등급을 정한 길(내용 관계만)의 단계 수

    def test_path_depth_is_the_longest_of_the_shortest_walks(self):
        """경로 질의에 줄 깊이 — 가장 먼 두 노드 사이의 걸음 수(「기대는」 걸음과 「내려가는」 걸음을 모두 센다).

        이 값을 주면 한도 없이 묻는 것과 답이 같고 하나 적으면 가장 먼 노드가 빠진다(통합 테스트가 DB 에서 지킨다).
        """
        assert P.path_depth(self.EDGES, self.PARTS) == 6                      # F → M → G1 → R1 → A ⊃ A2 ⊃ A2i
        assert P.path_depth([], self.PARTS) == 2 and P.path_depth([], []) == 1   # 나무의 높이 · 아무것도 없어도 1
        assert P.path_depth([_e("X", "basedOn", "Y"), _e("Y", "basedOn", "X"), _e("Y", "cites", "T")], []) == 2      # 순환이 있어도 끝난다
        # 관계를 줄이면 가장 짧은 길이 더 길어질 수 있다 — 「반영」 의 경로는 내용 · 정의 관계만으로 따로 잰다
        edges = [_e("X", "cites", "T"), _e("X", "basedOn", "B"), _e("B", "basedOn", "T")]
        assert P.path_depth(edges, []) == 1 and P.path_depth(edges, [], rels=P.CONTENT_RELS) == 2
        for target in ("A", "A1", "A2", "A2i", "R1"):                         # 어느 단위에서 묻든 닿는 노드는 그 깊이 안에 있다
            walk = P.reach([target], self.EDGES, self.PARTS)
            assert all(len(h.path) <= P.path_depth(self.EDGES, self.PARTS) for h in walk.values())

    def test_same_topic_climbs_from_the_new_unit(self):
        """둘 자리 후보(주제) — 주제는 조에 적히고 새 단위는 그 아래 항 · 호라서 윗단위로 올라가며 맞춘다."""
        topics = [("A", "t1"), ("R", "t1"), ("G", "t1"), ("M", "t2"), ("A2", "t2"), ("F", "t3")]
        got = P.same_topic([("c", "A1", "rev"), ("c2", "A2i", "rev")], self.PARTS, topics)
        assert got == [("c", "A1", "A"), ("c", "A1", "G"), ("c", "A1", "R"),
                       ("c2", "A2i", "A"), ("c2", "A2i", "A2"), ("c2", "A2i", "G"), ("c2", "A2i", "M"), ("c2", "A2i", "R")]
        assert P.same_topic([("c", "K", "rev")], self.PARTS, topics) == [] and P.same_topic([], self.PARTS, topics) == []
        assert P.same_topic([("c", "A1")], self.PARTS, topics)[0] == ("c", "A1", "A")      # 줄에 개정이 없어도 된다

    def test_same_article_candidates(self):
        """둘 자리 후보(같은 조) — 신설 단위와 같은 조의 어느 부분에든 스스로 기대던 단위. 물려받은 관계는 세지 않는다."""
        parts = [*self.PARTS, ("N", "A")]                                      # 조 A 아래에 새 항 N
        leaf = [("R1", ":basedOn", "A"), ("R2", ":basedOn", "A2"), ("G1", ":delegatedBy", "R1"), ("K", ":cites", "A2i"),
                ("R1i", ":inheritsContent", "A"),                              # 물려받은 것 — 스스로 기대는 것이 아니다
                ("N", ":basedOn", "A2"), ("Z", ":cites", "B")]                 # 새 항 자신이 같은 조의 항을 가리켰다 · 다른 조에 기댄 것
        got = P.same_article([("c", "N", "rev")], parts, leaf)
        assert got == [("c", "N", "K", "A2i"), ("c", "N", "N", "A2"), ("c", "N", "R1", "A"), ("c", "N", "R2", "A2")]
        assert P.same_article([("c", "B", "rev")], parts, leaf) == []          # 새 조에는 「같은 조의 다른 부분」 이 없다
        assert P.same_article([("c", "A2i")], parts, leaf) == [("c", "A2i", "K", "A2i"), ("c", "A2i", "N", "A2"), ("c", "A2i", "R1", "A"),
                                                               ("c", "A2i", "R2", "A2")]     # 호가 새로 생겨도 그 조 전체를 본다
        assert P.same_article([], parts, leaf) == [] and P.same_article([("c", "N")], parts, []) == []

    def test_the_changed_unit_on_a_cycle_is_not_its_own_impact(self):
        """서로 인용하는 고리 — 서식이 매뉴얼의 절을 근거로 삼고 그 절의 아랫단위가 서식을 가리킨다. DB 의 경로 질의는 고리 위의 단위 자신도 돌려준다."""
        parts = [("M1", "M")]
        edges = [_e("F", "formFor", "M"), _e("M1", "cites", "F"), _e("X", "basedOn", "F")]
        assert set(P.classify("F", edges, parts)) == {"M", "M1", "X"}           # F 자신은 없다(F → M ⊃ M1 → F 로 돌아오지만)
        assert set(P.classify("M", edges, parts)) == {"F", "M1", "X"}           # M 도 고리 위에 있다. M1 은 아랫단위라서가 아니라 F 를 거쳐 M 에 기댄다
        # DB 가 주는 줄 — 닿는 단위 넷 모두(표적 자신까지). 변경마다 제 표적만 뺀다
        rows = [(c, x) for c in ("c1", "c2") for x in ("F", "M", "M1", "X")]
        assert P.without_self(rows, {"c1": "F", "c2": "M"}) == [("c1", "M"), ("c1", "M1"), ("c1", "X"), ("c2", "F"), ("c2", "M1"), ("c2", "X")]
        assert P.without_self(rows, {}) == rows and P.path_depth(edges, parts) == 3      # 고리가 있어도 깊이는 끝난다: X → F → M ⊃ M1

    def test_what_a_new_unit_rests_on(self):
        """개정으로 새로 적힌 관계가 가리킨, 이미 있던 단위 — 신설 단위는 같은 개정에서 생긴 윗단위의 것을 물려받고, 있던 단위에 새로 적힌 것은 그대로."""
        #   조 A(있던 것) 아래 새 항 N, 그 아래 새 호 Ni · 새 조 B 와 그 항 B1(같은 개정 r1) · 다음 개정 r2 에서 N 아래에 생긴 호 O1
        parts = [*self.PARTS, ("N", "A"), ("Ni", "N"), ("B1", "B"), ("O1", "N")]
        added = [("c1", "N", "r1"), ("c2", "Ni", "r1"), ("c3", "B", "r1"), ("c4", "B1", "r1"), ("c5", "O1", "r2")]
        basis = [("c1", "N", ":basedOn", "A2", "r1"), ("c2", "Ni", ":cites", "A1", "r1"), ("c3", "B", ":exceptionTo", "A", "r1"),
                 ("c4", "B1", ":cites", "N", "r1"), ("c5", "O1", ":cites", "A1", "r2"),
                 ("c6", "A1", ":exceptionTo", "A2", "r1"),          # 있던 항 A1 을 고치며 「A2 에도 불구하고」 를 새로 적었다
                 ("c6", "A1", ":cites", "B", "r1"),                 # 같은 개정에서 생긴 조를 가리켰다 — 그것에 기대던 조문은 없다
                 ("c7", "A1", ":cites", "N", "r2")]                 # 다음 개정에서는 N 이 이미 있던 단위다
        assert P.added_bases(added, basis, parts) == [
            ("c1", "N", ":basedOn", "A2"),
            ("c2", "N", ":basedOn", "A2"), ("c2", "Ni", ":cites", "A1"),      # 새 호는 새 항이 적은 근거를 물려받는다
            ("c3", "B", ":exceptionTo", "A"),
            ("c4", "B", ":exceptionTo", "A"),                                 # 같은 개정의 새 단위(N)를 가리킨 인용은 뺀다 — 그것에 기대던 조문은 없다
            ("c5", "O1", ":cites", "A1"),                                     # 다음 개정의 호 — 그 개정에서는 N 이 이미 있던 단위라 물려받지 않는다
            ("c6", "A1", ":exceptionTo", "A2"),                               # 있던 단위에 새로 적힌 관계 — 신설 단위의 것과 같은 길로 나온다
            ("c7", "A1", ":cites", "N")]
        assert P.added_bases(added, [], parts) == []
        assert P.added_bases([], basis[5:6], parts) == [("c6", "A1", ":exceptionTo", "A2")]      # 신설 단위가 하나도 없는 개정에서도
        # 그 단위에 기대던 조문은 경로 풀기가 잇는다 — 새 항 N 과 형제인 A2 에만 기대던 R2 가 나온다(N 의 경로 영향에는 없다)
        via_new = set(P.classify("N", self.EDGES, parts)) - {"A"}
        via_basis = set(P.classify("A2", self.EDGES, parts, include_below=True)) - {"A"}
        assert via_new == {"R1", "R", "G1", "G", "M", "F"} and {"R2", "C", "K"} <= via_basis - via_new

    def test_what_a_new_relation_does_to_its_target(self):
        """새로 적힌 관계가 대상에 하는 일 — 「제한」 과 「보충」 은 대상에 기대던 조문을 봐야 하고, 「가리킴」 은 함께 볼 것일 뿐이다."""
        assert P.basis_kind("exceptionTo", True) == P.basis_kind(":exceptionTo", False) == P.BASIS_LIMITS
        assert P.basis_kind(":basedOn", True) == P.basis_kind("delegatedBy", True) == P.basis_kind("formFor", True) == P.BASIS_SUPPLEMENTS
        assert P.basis_kind(":basedOn", False) == P.BASIS_MENTIONS             # 다른 문서의 단위를 근거로 삼은 것은 그 단위를 따르는 것이다
        for rel in ("cites", "appliesMutatis", "implements"):
            assert P.basis_kind(rel, True) == P.basis_kind(rel, False) == P.BASIS_MENTIONS
        assert P.basis_kind("cites", True, same_article=True) == P.BASIS_SUPPLEMENTS       # 있던 조에 넣은 새 항이 그 조의 다른 항을 가리켰다
        assert P.basis_kind("cites", False, same_article=True) == P.basis_kind("implements", True, same_article=True) == P.BASIS_MENTIONS
        assert {r for r in Q.ADDED_RELS if P.basis_kind(r, True) != P.BASIS_MENTIONS} == {"exceptionTo", "basedOn", "delegatedBy", "formFor"}
        assert {r for r in Q.ADDED_RELS if P.basis_kind(r, False) != P.BASIS_MENTIONS} == {"exceptionTo"}

    def test_tree_helpers(self):
        assert P.descendants("A", self.PARTS) == ["A1", "A2", "A2i"] and P.descendants("A1", self.PARTS) == []
        assert P.top_of("A2i", self.PARTS) == "A" and P.top_of("M", self.PARTS) == "M"

    def test_cycles_end(self):
        edges = [_e("X", "basedOn", "Y"), _e("Y", "basedOn", "X"), _e("Y", "cites", "T")]
        assert set(P.reach(["T"], edges, [])) == {"X", "Y"}

    def test_internal_rows(self):
        """경로 질의는 닿은 단위를 모두 준다 — 내부 문서의 것만 남기기는 앱이 한다."""
        rows = [("c1", "R1"), ("c1", "A1"), ("c2", "G1"), ("c2", "A2i")]
        assert P.internal_rows(rows, {"R1", "G1"}) == [("c1", "R1"), ("c2", "G1")]
        assert P.internal_rows([("R1", "x"), ("A", "y")], ["R1"], at=0) == [("R1", "x")]
        assert P.internal_rows(rows, set()) == []
        assert P.external_rows(rows, {"R1", "G1"}) == [("c1", "A1"), ("c2", "A2i")]          # 나머지 — 외부 문서에 적힌 것만 고를 때
        assert P.external_rows([("ir", "3", "R1"), ("ir", "5", "A2")], ["R1"], at=2) == [("ir", "5", "A2")]

    def test_shared_basis_counts_own_relations_to_external_units(self):
        """한 외부 단위에 스스로 기대는 내부 단위의 수 — 내부끼리의 관계, 외부가 기대는 것, 윗단위에서 물려받은 것은 세지 않는다."""
        internal = {"R", "R1", "R2", "G", "G1", "M", "F", "C"}
        edges = [*self.EDGES, _e("R1", "cites", "A2"), _e("R1", "basedOn", "A2"), _e("G1", "inheritsContent", "A"), _e("A1", "cites", "A2")]
        assert P.shared_basis(edges, internal) == {"A": 1, "A2": 2}        # A ← R1 · A2 ← R2, R1(두 관계여도 한 번) · K 는 내부가 아니다
        assert P.shared_basis([], internal) == {} and P.shared_basis(edges, []) == {}

    def test_count_by_owner_counts_top_units(self):
        """답 6 — 항 하나만 닿아도 세는 것은 그 조다. 같은 조의 두 부분은 한 번, 소관이나 승인 주체를 모르는 것(외부 문서)은 세지 않는다."""
        owner = {"R": "법무", "R1": "법무", "R2": "법무", "G": "준법", "G1": "준법", "M": "준법", "F": "영업"}
        doc = {"R": "DR", "R1": "DR", "R2": "DR", "G": "DG", "G1": "DG", "M": "DM", "F": "DF", "A": "DA", "A1": "DA"}
        approval = {"DR": "이사회", "DG": "대표이사", "DM": "부서장", "DF": "부서장"}
        got = P.count_by_owner(["R1", "R2", "G1", "M", "F", "A1"], self.PARTS, owner, doc, approval)
        assert got == {("법무", "이사회"): 1, ("준법", "대표이사"): 1, ("준법", "부서장"): 1, ("영업", "부서장"): 1}
        assert P.count_by_owner([], self.PARTS, owner, doc, approval) == {}
        assert P.count_by_owner(["R1"], self.PARTS, owner, doc, {}) == {}                # 승인 주체를 모른다


# ── 범위 ─────────────────────────────────────────────────────────────────────
class TestScope:
    #   금융투자업(Fin) ⊃ 집합투자업(CIS) ⊃ 공모(Pub) · 사모(Priv),  금융투자업 ⊃ 투자중개업(Brk).  CIS ⟂ Brk,  Pub ⟂ Priv (아래로 퍼진 것까지 — 추론이 준다)
    PAIRS = [("Pub", ":withinScope", "CIS"), ("Priv", ":withinScope", "CIS"), ("CIS", ":withinScope", "Fin"), ("Brk", ":withinScope", "Fin"),
             ("Pub", ":withinScope", "Fin"), ("Priv", ":withinScope", "Fin"),
             ("Pub", ":disjointScope", "Priv"), ("CIS", ":disjointScope", "Brk"), ("Pub", ":disjointScope", "Brk"), ("Priv", ":disjointScope", "Brk")]
    COMPANY = [("co", ":coversScope", "CIS"), ("co", ":coversScope", "Pub"), ("co", ":coversScope", "Priv"), ("co", ":underScope", "Fin")]
    PARTS = [("M_n18_1", "M_n18"), ("G_a2_p1", "G_a2"), ("X_a1_p4", "X_a1")]
    UNITS = [(u, u.split("_")[0]) for u in ("M_n12", "M_n18", "M_n18_1", "M_n25", "G_a1", "G_a2", "G_a2_p1", "R_a1", "X_a1", "X_a1_p4", "X_a9", "Z_a1")]
    STATED = [("M", "CIS"), ("M_n18", "Priv"), ("M_n25", "Pub"), ("M_n25", "Priv"), ("G", "Priv"), ("G_a2", "Pub"), ("X", "Fin"),
              ("X_a1_p4", "Pub"), ("X_a9", "Brk"), ("Z", "CIS"), ("Z", "Pub")]

    def scopes(self, company=None):
        return Scopes(self.STATED, self.PAIRS, self.COMPANY if company is None else company, self.PARTS, self.UNITS)

    def test_the_nearest_statement_wins(self):
        sc = self.scopes()
        assert sc.resolve("M_n12") == (frozenset({"CIS"}), "M")                 # 스스로 적은 것이 없으면 문서의 것
        assert sc.resolve("M_n18") == (frozenset({"Priv"}), "M_n18")            # 스스로 좁혔다 — 문서의 넓은 범위와 섞이지 않는다
        assert sc.resolve("M_n18_1") == (frozenset({"Priv"}), "M_n18")          # 윗단위의 것
        assert sc.resolve("G_a2_p1") == (frozenset({"Pub"}), "G_a2")            # 사모 지침의 한 조가 공모에 적용된다고 적었다 — 조가 이긴다
        assert sc.of("M_n25") == {"Pub", "Priv"} and sc.of("G_a1") == {"Priv"}
        assert sc.resolve("R_a1") == (frozenset(), None)                        # 어디에도 없다 = 모른다
        assert sc.of("Z_a1") == {"Pub"}                                         # 한자리에 넓은 것과 좁은 것이 함께면 좁은 것

    def test_excluded_only_when_every_pair_is_disjoint(self):
        sc = self.scopes()
        units = ("M_n12", "M_n18", "M_n18_1", "M_n25", "G_a1", "G_a2_p1", "R_a1")
        assert [u for u in units if sc.excluded(u, "X_a1_p4")] == ["M_n18", "M_n18_1", "G_a1"]       # 공모에만 적용되는 변경
        assert [u for u in units if sc.excluded(u, "X_a9")] == ["M_n12", "M_n18", "M_n18_1", "M_n25", "G_a1", "G_a2_p1"]    # 투자중개업
        assert not [u for u in units if sc.excluded(u, "X_a1")]                 # 금융투자업 전체 — 아무것도 빠지지 않는다
        assert not sc.excluded("M_n18", "R_a1")                                 # 바뀐 쪽의 범위를 모르면 빼지 않는다
        assert sc.is_disjoint("Priv", "Pub") and sc.is_disjoint("Brk", "CIS") and not sc.is_disjoint("CIS", "Pub")

    def test_not_applicable(self):
        sc = self.scopes()
        assert sc.not_applicable("X_a9")                                        # 회사가 하지 않는 업무에만
        assert not sc.not_applicable("X_a1_p4") and not sc.not_applicable("X_a1")       # 하는 업무 · 그것을 품는 넓은 범위
        assert not sc.not_applicable("R_a1")                                    # 범위를 모르면 해당한다고 본다
        assert not self.scopes(company=[]).not_applicable("X_a9")               # 회사의 업무가 적혀 있지 않으면 판정하지 않는다
        both = Scopes([*self.STATED, ("X_a9", "CIS")], self.PAIRS, self.COMPANY, self.PARTS, self.UNITS)
        assert not both.not_applicable("X_a9")                                  # 하는 업무가 하나라도 들어 있으면 해당한다

    def test_a_loop_in_the_structure_ends(self):
        sc = Scopes([], self.PAIRS, self.COMPANY, [("a", "b"), ("b", "a")], [])
        assert sc.resolve("a") == (frozenset(), None)


# ── 질의 글 ──────────────────────────────────────────────────────────────────
ORACLE_RESERVED = set("""ACCESS ADD ALL ALTER AND ANY AS ASC AUDIT BETWEEN BY CHAR CHECK CLUSTER COLUMN COMMENT COMPRESS CONNECT CREATE CURRENT DATE
DECIMAL DEFAULT DELETE DESC DISTINCT DROP ELSE EXCLUSIVE EXISTS FILE FLOAT FOR FROM GRANT GROUP HAVING IDENTIFIED IMMEDIATE IN INCREMENT INDEX INITIAL
INSERT INTEGER INTERSECT INTO IS LEVEL LIKE LOCK LONG MAXEXTENTS MINUS MLSLABEL MODE MODIFY NOAUDIT NOCOMPRESS NOT NOWAIT NULL NUMBER OF OFFLINE ON
ONLINE OPTION OR ORDER PCTFREE PRIOR PUBLIC RAW RENAME RESOURCE REVOKE ROW ROWID ROWNUM ROWS SELECT SESSION SET SHARE SIZE SMALLINT START SUCCESSFUL
SYNONYM SYSDATE TABLE THEN TO TRIGGER UID UNION UNIQUE UPDATE USER VALIDATE VALUES VARCHAR VARCHAR2 VIEW WHENEVER WHERE WITH""".split())


class TestQueries:
    def test_answers_are_covered(self):
        assert len(Q.QUERIES) == len(Q._Q)
        answers = {q.answer for q in Q.QUERIES.values() if q.answer}
        assert answers == {str(n) for n in range(1, 13)} - {"9"}              # 9번(고치는 순서)은 경로에서 만든다

    def test_variable_names_are_not_sql_reserved_words(self):
        """`SEM_MATCH` 는 변수 이름이 SQL 예약어면 거부한다(`?date` · `?insert` 에서 겪었다)."""
        for q in Q.QUERIES.values():
            for var in re.findall(r"\?([A-Za-z_][A-Za-z0-9_]*)", q.sparql):
                assert var.upper() not in ORACLE_RESERVED, f"{q.key}: ?{var}"

    def test_only_known_vocabulary(self):
        known = set(O.PROP) | {n for n, _, _ in O.NORM_CLASSES} | {n for n, _ in (*O.PROVISION_CLASSES, *O.OTHER_CLASSES)}
        known |= {n for vals in O.ENUMS.values() for n, _ in vals}
        for q in Q.QUERIES.values():
            for name in re.findall(r"(?<![A-Za-z0-9?])\^?:([A-Za-z][A-Za-z0-9]*)", q.sparql):
                assert name in known, f"{q.key}: :{name}"

    def test_written_only_queries_do_not_use_inferred_names(self):
        """추론 없이 묻는 질의가 추론이 만드는 이름을 쓰면 언제나 0건이다."""
        inferred = {p.name for p in O.PROPS if p.layer == "INF"}
        for q in Q.QUERIES.values():
            if q.layers:
                assert q.layers in (Q.WRITTEN, Q.CHANGE_ONLY)                # 적힌 사실 전부(값이 든 속성 층은 빼고) 또는 변경 층만
                used = set(re.findall(r":([A-Za-z][A-Za-z0-9]*)", q.sparql))
                assert not (used & inferred), f"{q.key}: {used & inferred}"
                assert "Norm" not in q.sparql                                # 문서의 윗종류는 추론이 붙인다 — 적힌 사실만으로는 못 묻는다

    def test_own_relations_and_inherited_ones_are_asked_apart(self):
        """「바로 기대는 것」 · 「둘 자리」 · 「번호 이동」 은 단위가 스스로 기대는 관계만 본다 — 물려받은 것까지 세면 호마다 한 줄씩 늘어난다."""
        for key in ("direct", "renumbered_cited"):
            assert "inherits" not in Q.QUERIES[key].sparql and "DependsOn " not in Q.QUERIES[key].sparql, key
        assert Q._OWN in Q.QUERIES["direct"].sparql and all(f":{r}" in Q._OWN for r in O.LEAF_RELS)
        assert all(f":{r} " in Q.QUERIES["leaf_edges"].sparql for r in O.EDGE_RELS)
        assert ":directlyDependsOn" in Q.PATH_ALL and ":definitionDependsOn" in Q.PATH_CONTENT

    PROVISION_PATHS = (Q.PATH_ALL, Q.PATH_CONTENT, ":partOf+", ":partOf*")

    def test_provision_path_queries_carry_no_other_joins(self):
        """조문 사이의 경로가 든 질의에는 「내부 문서의 단위」 조건도 속성 조인도 붙이지 않는다 — 앱이 거르고 묶는다.

        조건 둘을 이은 조인은 옵티마이저가 한 줄로 어림한다. 그것을 먼저 풀고 경로를 줄마다 다시 푸는 계획이 고르면
        규모(트리플 2만 7천 건)에서 20ms 짜리 질의가 10초가 됐다(설계 3.4). 요건 · 용어끼리의 경로는 그래프가 작아 그대로 둔다.
        """
        with_path = [q for q in Q.QUERIES.values() if any(p in q.sparql for p in self.PROVISION_PATHS)]
        assert {q.key for q in with_path} == {"impact", "impact_content", "impact_below", "direct"}
        for q in with_path:                                                    # 경로는 질의 하나에 둘까지, 그리고 부분-전체의 경로끼리 잇지 않는다
            assert sum(q.sparql.count(p) for p in (":partOf+", ":partOf*")) <= 1, q.key
        assert "place_same_article" not in Q.QUERIES                           # 부분-전체의 경로 둘을 이은 질의는 0.3초와 17초를 오갔다 — 앱이 맞춘다
        for q in with_path:
            for banned in (":inDocument", "rdf:type", ":ownerUnit", ":approvalBody", "FILTER", "OPTIONAL", "GROUP BY"):
                assert banned not in q.sparql, f"{q.key}: {banned}"
        assert all(p not in Q.impact_of("<t>") for p in (":inDocument", "rdf:type"))
        for key in ("internal_units", "units", "owners", "approvals", "parts"):          # 앱이 거르고 묶는 데 쓰는 것은 따로 읽는다
            assert key in Q.QUERIES and "+" not in Q.QUERIES[key].sparql and "*" not in Q.QUERIES[key].sparql

    def test_document_kind_is_asked_in_one_place(self):
        """문서의 종류로 거르는 조건은 `internal_units` 한 곳에서만 묻는다 — 다른 질의는 닿은 것을 모두 주고 앱이 거르고 센다.

        그런 조건이 둘 든 집계 질의(같은 외부 단위에 기대는 내부 단위의 수)는 규모에서 어림이 모두 한 줄이 되어 카티션 조인으로 풀렸고
        2분 제한에 걸렸다(설계 3.4). 지금은 질의가 아니라 앱이 한 단계 관계에서 센다(`di_paths.shared_basis`).
        """
        assert Q.QUERIES["internal_units"].sparql == f"SELECT ?x WHERE {{ {Q.INT} }}"
        for q in Q.QUERIES.values():
            if q.key != "internal_units":
                assert "rdf:type" not in q.sparql and "Norm" not in q.sparql, q.key
                assert ":inDocument" not in q.sparql or q.key == "units", q.key
        assert "shared_basis" not in Q.QUERIES and not hasattr(Q, "INT_WRITTEN")
        for key in ("value_check", "inconsistent"):                                      # 외부 것만 남기려면 요건이 적힌 단위가 답에 있어야 한다
            head = Q.QUERIES[key].sparql.split(" WHERE ")[0]
            assert head.endswith(" ?stated") and "?er :statedIn ?stated" in Q.QUERIES[key].sparql, key

    def test_provision_path_queries_say_which_depth_they_need(self):
        """조문 사이의 경로가 든 질의는 깊이를 재서 묻는다 — 어느 관계로 잰 깊이인지 질의가 적어 둔다(`path`).

        한도 없이 물으면 서로 인용이 촘촘한 묶음에서 영향 질의 하나가 21초였고, 잰 깊이를 주면 같은 답이 0.1초에 나왔다(설계 3.4).
        """
        assert {q.key: q.path for q in Q.QUERIES.values() if q.path} == {"impact": "all", "impact_content": "content", "impact_below": "all"}
        for q in Q.QUERIES.values():
            assert (Q.PATH_ALL in q.sparql) == (q.path == "all") and (Q.PATH_CONTENT in q.sparql) == (q.path == "content"), q.key
        assert Q.below_of("<t>") == f"SELECT DISTINCT ?x WHERE {{ ?u :partOf+ <t> . ?x {Q.PATH_ALL} ?u }}"
        assert Q.PATH_ALL not in Q.PATH_CONTENT

    def test_topic_candidates_are_matched_by_the_app(self):
        """「주제가 같은 단위」 를 한 문장으로 물으면(경로에 주제 조인 둘) 같은 문장이 실행마다 0.04초와 3.4초를 오갔다 — 재료만 묻고 앱이 맞춘다."""
        assert "place_same_topic" not in Q.QUERIES
        assert Q.QUERIES["topics"].sparql == "SELECT ?x ?tp WHERE { ?x :hasTopic ?tp }" and not Q.QUERIES["topics"].answer
        assert Q.QUERIES["added"].sparql == "SELECT ?c ?t ?r WHERE { ?c :changes ?t ; :changeType :Added ; :inRevision ?r }"
        for q in Q.QUERIES.values():
            assert q.sparql.count(":hasTopic") <= 1, q.key

    def test_new_unit_relations_are_asked_by_their_written_names(self):
        """개정으로 새로 적힌 관계는 변경 층에 있다 — 추론이 `directlyDependsOn` 으로 올리지 않으므로 글에 적는 관계의 이름으로, 변경 층에만 묻는다.

        신설 단위가 적은 것도, 있던 단위에 개정으로 새로 적힌 것도 거기에 있다. 어느 변경이 적었는지는 변경 이벤트가 가리킨다 — 단위에 붙은
        사실만으로 물으면, 한 층에 개정이 여럿일 때 앞 개정이 적은 관계가 뒤 개정의 변경에도 실린다.
        """
        q = Q.QUERIES["added_basis"]
        assert set(Q.ADDED_RELS) == {*O.CITED_RELS, "implements"} and all(f"?t :{r} ?y" in q.sparql for r in Q.ADDED_RELS)
        assert not set(Q.ADDED_RELS) & {p.name for p in O.PROPS if p.layer == "INF"}
        assert q.layers == Q.CHANGE_ONLY == ("CHG",) and [k for k, x in Q.QUERIES.items() if x.layers == Q.CHANGE_ONLY] == ["added_basis"]
        assert O.PROP["newlyRefersTo"].layer == "CHG" and ":changeType" not in q.sparql and "DependsOn" not in q.sparql
        assert q.sparql.startswith("SELECT ?c ?t ?p ?y ?r WHERE { ?c :changes ?t ; :inRevision ?r ; :newlyRefersTo ?y . { { ?t :")

    def test_requirement_and_term_queries(self):
        inc = Q.QUERIES["inconsistent"].sparql
        assert "?k1 = ?k2" in inc and inc.count(":paramKind") == 2            # 같은 종류끼리만 — 통보 기한과 신청 기간은 견줄 값이 아니다
        assert Q.QUERIES["covered"].sparql.startswith("SELECT ?c ?ir ?x ?er WHERE") and ":implementsRequirement+ ?er" in Q.QUERIES["covered"].sparql
        assert ":newValue ?nv" in Q.QUERIES["value_impact"].sparql and ":oldValue" not in Q.QUERIES["value_impact"].sparql    # 새로 생긴 요건도 온다
        users, adopters = Q.QUERIES["term_users"], Q.QUERIES["term_adopters"]
        assert "(:adoptsTerm|:definedUsing)* ?term" in users.sparql and "(:adoptsTerm|:definedUsing)+ ?term" in adopters.sparql
        assert ":definedBy ?x" in adopters.sparql and users.layers == adopters.layers == Q.WRITTEN
        assert adopters.sparql.split(" WHERE ")[0] == users.sparql.split(" WHERE ")[0]      # 줄의 모양이 같다 — 앱이 같이 다룬다

    def test_no_join_order_hints(self):
        """`HINT0={…}` 를 주면(옵션이든 글 안의 주석이든) 경로의 깊이 옵션이 꺼져 열 걸음에서 말없이 잘린다 — 쓰지 않는다(설계 3.4)."""
        assert G.MATCH_OPTIONS.split() == ["ALL_MAX_PP_DEPTH(0)"]
        for q in Q.QUERIES.values():
            assert "HINT" not in q.sparql.upper() and "#" not in q.sparql, q.key

    def test_no_variable_predicates(self):
        """술어를 변수로 두지 않는다 — 규모에서 `VALUES ?p { … } ?x ?p ?u` 꼴의 조인이 끝나지 않았다(설계 3.4). 이름은 갈래마다 `BIND` 로 붙인다."""
        for q in Q.QUERIES.values():
            body = q.sparql.split("WHERE", 1)[1]
            assert "VALUES" not in body, q.key
            assert not re.search(r"\?\w+\s+\?\w+\s+\?\w+\s*[.}]", body), q.key          # 변수 셋이 잇달아 오는 무늬(주어 술어 목적어)
            if "?p" in q.sparql.split("WHERE", 1)[0]:
                assert body.count("AS ?p)") == body.count("UNION") + 1, q.key          # 갈래마다 이름을 붙였다
        assert Q._any(("a", "b")) == "(:a|:b)"
        assert Q._each(("a", "b"), "?x", "?y") == "{ { ?x :a ?y BIND(:a AS ?p) } UNION { ?x :b ?y BIND(:b AS ?p) } }"

    def test_for_change_and_impact_of(self):
        iri = "<https://db26ai.example/norm/x/c5>"
        s = Q.for_change(Q.QUERIES["impact"], iri)
        assert s.startswith(f"SELECT DISTINCT ?c ?x WHERE {{ VALUES ?c {{ {iri} }} ?c :changes ?t")
        with pytest.raises(ValueError):
            Q.for_change(Q.QUERIES["labels"], iri)
        assert Q.impact_of("<t>") == f"SELECT DISTINCT ?x WHERE {{ ?x {Q.PATH_ALL} <t> }}"
        assert "cites" not in Q.PATH_CONTENT and "directlyDependsOn" not in Q.PATH_CONTENT


# ── 그래프 이름과 문장 ───────────────────────────────────────────────────────
class TestGraphNames:
    def test_space_names(self):
        sp = G.make_space("own", "own", "가상 문서 묶음")
        assert sp.all_graphs == ["DI_OWN_ONTO", "DI_OWN_STR", "DI_OWN_REL", "DI_OWN_LLM", "DI_OWN_ATT", "DI_OWN_CHG"]
        assert sp.infer_graphs == ["DI_OWN_ONTO", "DI_OWN_STR", "DI_OWN_REL", "DI_OWN_LLM"]        # 속성 · 변경은 추론 밖
        assert (sp.inf, sp.coll, sp.ns) == ("DI_OWN_INF", "DI_OWN_ALL", "https://db26ai.example/norm/own/")
        assert sp.iri("R01_a31") == "<https://db26ai.example/norm/own/R01_a31>"
        t = G.TEST_SPACE
        assert t.test and all(n.startswith("PYTEST_DI_") for n in (*t.all_graphs, t.inf, t.coll))

    def test_space_refuses_unsafe_names(self):
        for key, prefix, test in (("Own", "DI_OWN", False), ("own", "RDF_SAMPLE", False), ("own", "DI_OWN'; DROP", False),
                                  ("own", "PYTEST_DI", False), ("own", "DI_OWN", True), ("o w", "DI_OWN", False), ("own", "DI_", False)):
            with pytest.raises(G.DiError):
                G.Space(key, prefix, "x", test=test)
        with pytest.raises(G.DiError):
            G.TEST_SPACE.graph("INF")

    def test_statements(self):
        st = G.statements(G.TEST_SPACE, "OWNER")
        assert "SEM_RULEBASES('OWL2RL')" in st["infer"] and "options => 'INC=T,PROOF=T'" in st["infer"]
        assert "PYTEST_DI_ATT" not in st["infer"] and "PYTEST_DI_CHG" not in st["infer"]
        assert "PYTEST_DI_ATT" in st["collection"] and "SEM_ENTAILMENTS('PYTEST_DI_INF')" in st["collection"]
        assert st["graph"].format(graph="PYTEST_DI_STR").startswith("BEGIN SEM_APIS.CREATE_RDF_GRAPH('PYTEST_DI_STR'")
        assert st["clear"].format(graph="PYTEST_DI_CHG") == 'DELETE FROM "DEMO_RDF#RDFT_PYTEST_DI_CHG"'        # 층을 바꿀 때 — DDL 이 아니라 DML
        assert "TRUNCATE" not in " ".join(st.values())
        assert st["stats"].count("SEM_APIS.ANALYZE_RDF_GRAPH(") == 6 and st["stats"].count("SEM_APIS.ANALYZE_INFERRED_GRAPH('PYTEST_DI_INF'") == 1
        assert st["stats_graph"].format(graph="PYTEST_DI_CHG").startswith("BEGIN SEM_APIS.ANALYZE_RDF_GRAPH('PYTEST_DI_CHG', network_owner")

    def test_stats_are_regathered_only_when_far_off(self):
        """층을 바꿀 때마다 통계를 다시 모으지는 않는다 — 줄이 있는데 모은 적이 없거나, 0줄로 모았거나, 열 배 넘게 어긋났을 때만."""
        assert G.stats_off(None, 130) and G.stats_off(0, 130)                  # 빈 층으로 만든 묶음에 처음 넣는다
        assert G.stats_off(130, 11) and G.stats_off(11, 130)                   # 열 배 넘게 줄었다 · 늘었다
        assert not G.stats_off(130, 130) and not G.stats_off(130, 60) and not G.stats_off(130, 1300)
        assert not G.stats_off(130, 0) and not G.stats_off(None, 0) and not G.stats_off(0, 0)      # 비운 층은 다시 모으지 않는다

    def test_connection_lost(self):
        """접속이 끊겨서 난 오류만 가린다 — 그때는 DB 의 추론이 끝까지 돌 수 있어 다시 붙어 기다린다."""
        lost = G.DiError("추론 에서 멈췄습니다: DPY-4011: the database or network closed the connection")
        assert G.connection_lost(lost)
        wrapped = G.DiError("추론 에서 멈췄습니다")
        wrapped.__cause__ = OSError("ORA-03113: end-of-file on communication channel")
        assert G.connection_lost(wrapped)
        assert not G.connection_lost(G.DiError("추론 에서 멈췄습니다: ORA-55330: rules index is busy"))
        assert not G.connection_lost(G.DiError("추론 에서 멈췄습니다: DPY-4024: call timeout of 1500000 ms exceeded")) and not G.connection_lost(None)

    def _infer(self, monkeypatch, error: str | None, settled: str | None):
        """추론 호출 한 번을 가짜 러너로 돌린다 — 첫 호출이 error 로 실패하고, 다시 붙어 본 추론의 상태가 settled 다."""
        calls: list[tuple[str, str]] = []

        class Runner:
            conn = "old"

            async def run(self, key, label, sql, many=None, commit=True):
                calls.append((self.conn, label))
                if error and len([c for c in calls if c[1] != "settle" and c[1] != "close"]) == 1:
                    raise G.DiError(f"{label} 에서 멈췄습니다: {error}")

        async def reconnect(deadline):
            return "new"

        async def settle(conn, r, sp, stmts, deadline):
            calls.append((conn, "settle"))
            return {"inferred": settled, "collection": False}

        async def close(conn):
            calls.append((conn, "close"))

        monkeypatch.setattr(G, "_reconnect", reconnect)
        monkeypatch.setattr(G, "_settle_inference", settle)
        monkeypatch.setattr(G, "_close", close)
        r = Runner()
        resumed = asyncio.run(G._infer(r, G.TEST_SPACE, {"infer": "BEGIN NULL; END;"}, "infer", "추론"))
        return resumed, r.conn, calls

    def test_inference_goes_on_after_a_lost_connection(self, monkeypatch):
        """추론을 부른 접속이 끊기면 다시 붙어 DB 의 추론이 끝나기를 기다린다 — 끝났으면 또 부르지 않고, 끝나지 못했으면 새 접속으로 다시 부른다."""
        assert self._infer(monkeypatch, None, None) == (False, "old", [("old", "추론")])
        lost = "DPY-4011: the database or network closed the connection"
        assert self._infer(monkeypatch, lost, "VALID") == (True, "new", [("old", "추론"), ("old", "close"), ("new", "settle")])
        for left in (None, "INCOMPLETE"):          # 지웠다(끝나지 못한 채 남아 있었다) · 덜 됐다
            assert self._infer(monkeypatch, lost, left) == (True, "new", [("old", "추론"), ("old", "close"), ("new", "settle"), ("new", "추론 — 재실행")])
        with pytest.raises(G.DiError, match="ORA-55330"):                       # 접속이 끊긴 것이 아니면 그대로 올린다
            self._infer(monkeypatch, "ORA-55330: rules index is busy", "VALID")

    def test_match_sql(self):
        sql = G.match_sql(G.TEST_SPACE, "SELECT ?x WHERE { ?x rdfs:label \"it's\" }", "OWNER")
        assert "SEM_MODELS('PYTEST_DI_ALL'), NULL, NULL, NULL, NULL, ' ALL_MAX_PP_DEPTH(0) '" in sql        # 0 = 한도 없음. 안 주면 열 걸음에서 잘린다
        assert "it''s" in sql and "'OWNER', 'DEMO_RDF'" in sql                # 문장은 리터럴로 — 작은따옴표는 겹친다
        assert "PREFIX d: <https://db26ai.example/norm/pytest/>" in sql
        written = G.match_sql(G.TEST_SPACE, "SELECT ?x WHERE { ?x ?p ?o }", "OWNER", layers=("ONTO", "REL"), limit=5)
        assert "SEM_MODELS('PYTEST_DI_ONTO', 'PYTEST_DI_REL'), NULL" in written and written.endswith("FETCH FIRST 5 ROWS ONLY")
        assert ", 'INVALID', '" in G.match_sql(G.TEST_SPACE, "SELECT ?x WHERE { ?x ?p ?o }", "OWNER", index_status="INVALID")
        with pytest.raises(G.DiError):
            G.match_sql(G.TEST_SPACE, "SELECT ?x WHERE { ?x ?p ?o }", "OWNER", index_status="VALID' OR '1'='1")

    def test_match_depth(self):
        """경로의 깊이 — 안 주면 한도 없음(틀리지 않는 쪽), 그래프에서 잰 값을 주면 그 걸음 수까지. 너무 깊으면 한도 없음으로 돌아간다."""
        assert G.match_options() == G.MATCH_OPTIONS == " ALL_MAX_PP_DEPTH(0) "
        assert G.match_options(12) == " ALL_MAX_PP_DEPTH(12) " and G.match_options(G.MAX_DEPTH) == f" ALL_MAX_PP_DEPTH({G.MAX_DEPTH}) "
        assert G.match_options(G.MAX_DEPTH + 1) == G.MATCH_OPTIONS
        for bad in (0, -3, 1.5, "12", True):
            with pytest.raises(G.DiError):
                G.match_options(bad)
        sql = G.match_sql(G.TEST_SPACE, "SELECT ?x WHERE { ?x :partOf+ ?y }", "OWNER", depth=7)
        assert ", ' ALL_MAX_PP_DEPTH(7) ', NULL" in sql and "ALL_MAX_PP_DEPTH(0)" not in sql

    def test_stale_status(self):
        assert G.stale_status({"inferred": {"status": "VALID"}}) is None and G.stale_status({"inferred": {"status": None}}) is None
        assert G.stale_status({"inferred": {"status": "INCOMPLETE"}}) == "INCOMPLETE" and G.stale_status({"inferred": {"status": "INVALID"}}) == "INVALID"
        assert G.stale_status({"inferred": {"status": "FAILED"}}) is None        # 만들다 실패한 추론은 낡은 것이 아니라 없는 것이다

    def test_overlaps(self):
        t = ("<a>", "<p>", "<b>")
        assert G.overlaps({"REL": [t], "LLM": [t], "ATT": [t]}) == [(t, ["REL", "LLM"])]
        assert G.overlaps({"REL": [t], "CHG": [t]}) == []

    def test_proofs_follow_inferred_premises_to_the_leaves(self):
        """근거의 잎이 어느 층인지 — 추론이 만든 사실을 거쳐 내려간다."""
        layer_of = {1: "ONTO", 2: "REL", 3: "LLM", 9: "INF"}
        rows = {(10, 20, 30): ("CHAIN", [(9, (10, 21, 40)), (2, (40, 22, 30))]),        # 추론 사실 + 규칙 층의 사실
                (10, 21, 40): ("SPO", [(3, (10, 23, 40)), (1, (23, 24, 21))]),          # 그 추론 사실은 LLM 층의 사실에서
                (50, 20, 60): ("CHAIN", [(2, (50, 21, 70)), (2, (70, 22, 60))])}
        names = {10: "https://db26ai.example/norm/t/x", 20: O.VOCAB_NS + "fulfills", 30: "https://db26ai.example/norm/t/y"}
        pr = G.Proofs(layer_of, rows, names, O.data_ns("t"))
        assert pr.leaf_layers((10, 20, 30)) == {"REL", "LLM", "ONTO"}
        assert pr.leaf_layers((50, 20, 60)) == {"REL"} and pr.leaf_layers((1, 2, 3)) == frozenset()
        tree = pr.tree((10, 20, 30))
        assert (tree["s"], tree["p"], tree["o"], tree["rule"]) == ("d:x", ":fulfills", "d:y", "CHAIN")
        assert [n["layer"] for n in tree["premises"]] == ["INF", "REL"] and tree["premises"][0]["premises"][0]["layer"] == "LLM"
        assert pr.key(names[10], names[20], names[30]) == (10, 20, 30) and pr.key("없는 것", names[20], names[30]) is None
        assert pr.rules() == {"CHAIN": 2, "SPO": 1}

    def test_a_proof_that_comes_back_to_itself_does_not_hide_a_leaf(self):
        """근거가 지나온 사실로 되돌아오면 거기서 끊는다. 끊긴 길에서 얻은 것을 그 사실의 답으로 적어 두면, 뒤에 그 사실을 직접 물을 때
        되돌아간 쪽의 잎(여기서는 LLM 층)이 빠진다 — 「LLM 에 기대지 않는다」 가 틀린다."""
        layer_of = {2: "REL", 3: "LLM", 9: "INF"}
        a, b = (1, 5, 2), (2, 5, 1)
        rows = {a: ("SYMM", [(9, b), (3, (1, 6, 2))]),       # a 는 b 와 LLM 층의 사실에서
                b: ("SYMM", [(9, a), (2, (2, 7, 1))])}       # b 는 a 와 규칙 층의 사실에서 — 서로를 근거로 든다
        pr = G.Proofs(layer_of, rows, {}, O.data_ns("t"))
        assert pr.leaf_layers(a) == {"REL", "LLM"}
        assert pr.leaf_layers(b) == {"REL", "LLM"}           # a 를 풀다가 들른 b 의 반쪽 답({REL})을 적어 두지 않았다
        assert pr.loops() == 1                               # 되돌아온 자리 하나(a → b → a)
        pr = G.Proofs(layer_of, rows, {}, O.data_ns("t"))
        assert pr.leaf_layers(b) == {"REL", "LLM"} and pr.leaf_layers(a) == {"REL", "LLM"}      # 묻는 차례를 바꿔도 같다
        assert pr.tree(a)["premises"][0]["premises"][0] == {"s": "#1", "p": "#5", "o": "#2", "layer": "INF"}      # 나무는 되돌아온 자리에서 멈춘다
        straight = G.Proofs(layer_of, {a: ("SPO", [(2, (1, 6, 2))])}, {}, O.data_ns("t"))
        assert straight.loops() == 0

    def test_proofs_do_not_trust_the_graph_number_of_a_written_fact(self):
        """더한 만큼만 한 추론(INC)은 새로 넣은 사실을 근거에 **추론 그래프의 번호**로 적는다(DB 에서 본 것) — 번호만 믿으면 그 잎의 층을 잃고,
        LLM 이 읽어 낸 사실에 기대는 관계가 「기대지 않는다」 로 바뀐다. 추론이 만든 줄이 아니면 층 그래프에서 찾은 층으로 정한다."""
        layer_of = {1: "ONTO", 2: "REL", 3: "LLM", 9: "INF"}
        rows = {(10, 20, 30): ("CHAIN", [(9, (10, 21, 40)), (2, (40, 22, 30))]),
                (10, 21, 40): ("SPO", [(9, (10, 23, 40)), (1, (23, 24, 21))]),          # LLM 층에 적힌 사실인데 번호는 추론 그래프의 것
                (50, 20, 60): ("SPO", [(9, (50, 25, 60)), (1, (25, 24, 20))])}          # 어디에도 없는 사실
        written = {(10, 23, 40): "LLM", (40, 22, 30): "REL", (23, 24, 21): "ONTO", (25, 24, 20): "ONTO"}
        pr = G.Proofs(layer_of, rows, {}, O.data_ns("t"), written)
        assert pr.layer(9, (10, 21, 40)) == "INF" and pr.layer(9, (10, 23, 40)) == "LLM" and pr.layer(2, (40, 22, 30)) == "REL"
        assert pr.leaf_layers((10, 20, 30)) == {"REL", "LLM", "ONTO"}
        assert pr.tree((10, 20, 30))["premises"][0]["premises"][0]["layer"] == "LLM"
        assert pr.leaf_layers((50, 20, 60)) == {"?", "ONTO"} and pr.unresolved() == [(50, 25, 60)]      # 풀지 못한 것은 숨기지 않는다
        assert G.Proofs(layer_of, rows, {}, O.data_ns("t")).leaf_layers((10, 20, 30)) == {"?", "REL", "ONTO"}     # 층 그래프를 읽지 않았으면 모른다고 한다
