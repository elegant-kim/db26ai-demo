"""③ Graph › RDF › 그래프 탐색 — 트리플을 노드 · 간선으로 바꾸는 순수 함수(DB · 서버 없이)."""
from app.rdf import NS, OWL_NS, RDF_NS, RDFS_NS, SAMPLE_TRIPLES, XSD_NS, build_graph, expand, vocab_filter

TYPE, SUB, SPO, DOM, LABEL = RDF_NS + "type", RDFS_NS + "subClassOf", RDFS_NS + "subPropertyOf", RDFS_NS + "domain", RDFS_NS + "label"


def x(name):
    return NS + name


def uri(s, p, o):
    return (s, p, o, "URI", None)


def lit(s, p, v, lang="ko"):
    return (s, p, v, "PL@", lang)


def by_id(g):
    return {n["id"]: n for n in g["nodes"]}


def test_literal_becomes_attribute_not_node():
    g = build_graph([uri(x("a"), x("rel"), x("b")), lit(x("a"), LABEL, "가"), lit(x("a"), x("note"), "메모", None)], [])
    n = by_id(g)
    assert set(n) == {x("a"), x("b")}
    assert n[x("a")]["label"] == "가" and n[x("b")]["label"] == ":b"
    assert [(a["p"], a["v"]) for a in n[x("a")]["literals"]] == [("rdfs:label", "가"), (":note", "메모")]
    assert len(g["edges"]) == 1 and g["edges"][0]["p_short"] == ":rel"


def test_korean_label_preferred():
    g = build_graph([lit(x("a"), LABEL, "A", "en"), lit(x("a"), LABEL, "가", "ko")], [])
    assert g["nodes"][0]["label"] == "가"


def test_inferred_edges_marked_and_duplicates_dropped():
    base = [uri(x("a"), x("rel"), x("b"))]
    g = build_graph(base, [*base, uri(x("a"), x("rel"), x("c"))], "OWLPRIME")
    assert g["counts"] == {"asserted": 1, "inferred": 1}
    assert [(e["o"], e["inferred"], e["rulebase"]) for e in g["edges"]] == [(x("b"), False, ""), (x("c"), True, "OWLPRIME")]


def test_kind_class_property_resource():
    g = build_graph([
        uri(x("doc"), TYPE, x("Kind")),
        uri(x("Kind"), SUB, x("Top")),
        uri(x("p1"), SPO, x("p2")),
        uri(x("p3"), DOM, x("Dom")),
        uri(x("p2"), TYPE, OWL_NS + "TransitiveProperty"),
        uri(x("doc"), x("rel"), x("other")),
        uri(x("p4"), OWL_NS + "inverseOf", x("p5")),
    ], [])
    kinds = {n["short"]: n["kind"] for n in g["nodes"]}
    assert kinds == {":doc": "resource", ":other": "resource", ":Kind": "class", ":Top": "class", ":Dom": "class",
                     "owl:TransitiveProperty": "class", ":p1": "property", ":p2": "property", ":p3": "property",
                     ":p4": "property", ":p5": "property"}
    assert by_id(g)[x("doc")]["types"] == [x("Kind")]


def test_edge_limit():
    rows = [uri(x(f"s{i}"), x("rel"), x("o")) for i in range(7)]
    g = build_graph(rows, [], limit=5)
    assert g["truncated"] and len(g["edges"]) == 5
    assert {e["s"] for e in g["edges"]} == {x(f"s{i}") for i in range(5)}
    assert x("s6") not in by_id(g)
    assert not build_graph(rows, [], limit=7)["truncated"]


def test_vocab_filter_keeps_own_namespace_only():
    where, binds = vocab_filter()
    assert where[0] == "s LIKE :ns" and binds["ns"] == NS + "%"
    assert {binds["res"], binds["cls"], binds["prop"]} == {RDFS_NS + "Resource", RDFS_NS + "Class", RDF_NS + "Property"}


def test_expand_short_name():
    assert expand(":intB_c12") == x("intB_c12")
    assert expand("rdfs:label") == LABEL
    for text in ("intB", "정보 교류", "표준: 내용", "http://a/b", ":"):
        assert expand(text) == text


def test_sample_family_graph():
    rows = []
    for s_, p_, o_ in SAMPLE_TRIPLES:
        if o_.startswith("<"):
            rows.append(uri(s_[1:-1], p_[1:-1], o_[1:-1]))
        else:
            rows.append((s_[1:-1], p_[1:-1], o_.split('"')[1], "TL" if XSD_NS in o_ else "PL@", None if XSD_NS in o_ else "ko"))
    g = build_graph(rows, [])
    assert len(g["edges"]) + sum(len(n["literals"]) for n in g["nodes"]) == len(SAMPLE_TRIPLES) == 85
    people = [n for n in g["nodes"] if n["kind"] == "resource" and n["types"]]
    assert sum(any(a["p"] == ":birthYear" for a in n["literals"]) for n in people) == 14
