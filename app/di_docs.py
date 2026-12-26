"""문서 변경 영향도 분석 — 「문서」 화면(문서 목록, 조항 상세, 온톨로지 모델)과 Graph › RDF 의 「문서 온톨로지」 가 읽는 자료. 설계 `docs/design/10` 11.3.

  documents   문서와 버전마다의 건수(조항, 관계, 용어, 요건, 청크)
  document    문서 하나의 조 목록 — 참조 · 피참조 관계와 이번 개정의 변경
  clause      조항 하나 — 글(개정 전후), 관계와 그 근거, 요건, 용어. 세 화면의 상세 창이 함께 쓴다
  model       온톨로지 모델 — 클래스, 프로퍼티, 추론 규칙과 지금 그래프에 든 건수
  graph       RDF 그래프의 상태와 생성 문장       triples · sparql   트리플 조회와 SPARQL 실행(읽기만)
  infer       추론 전후 비교 — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께
글과 관계는 테이블에서, 건수와 트리플은 그래프에서 읽는다. 여기서 쓰는 이름은 어휘의 이름표(`di_onto`) 그대로다.
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence

from app import di_graph as G
from app import di_impact as E
from app import di_onto as O
from app import di_queries as Q
from app import di_report as W
from app import di_store as T
from app import di_sync as Y
from app import rdf
from app.di_book import Book, Unit, kind_label
from app.di_diff import plain

ROW_LIMIT = 200
TOO_LONG = "실행 제한 시간을 초과하여 중단되었습니다"
_KIND_ORDER = {n: i for i, (n, _, _) in enumerate(O.NORM_CLASSES)}


_COUNTED = (                     # 버전마다 세는 것 — 조, 조항 전부, 추출한 관계(무엇으로 추출했는지는 가르지 않는다), 용어, 요건
    ("dia_clause", " AND x.tomb = 0 AND x.parent_id IS NULL AND x.kind <> 'Addendum'"), ("dia_clause", " AND x.tomb = 0"),
    ("dia_link", " AND x.active = 1 AND x.status = 'ok' AND x.rel_type <> 'partial'"), ("dia_term", ""), ("dia_req", " AND x.active = 1"),
)


# ── 문서 ─────────────────────────────────────────────────────────────────────
async def documents(conn, key: str) -> list[dict]:
    """문서(계열)마다 한 줄 — 버전들은 그 안에."""
    counted = ", ".join(f"(SELECT COUNT(*) FROM {table} x WHERE x.doc_id = d.doc_id{more})" for table, more in _COUNTED)
    rows = await T._rows(
        conn, f"SELECT d.doc_code, d.version_label, d.title, d.kind, d.internal, o.label, d.partial, d.pages, d.graph_role, d.vec_doc_id, {counted}, "
              "(SELECT COUNT(*) FROM vec_chunk k WHERE k.doc_id = d.vec_doc_id) "
              "FROM dia_doc d LEFT JOIN dia_org o ON o.space_key = d.space_key AND o.org_key = d.owner_org WHERE d.space_key = :s ORDER BY d.doc_code, d.version_label", s=key)
    out: dict[str, dict] = {}
    for code, version, title, kind, internal, owner, partial, pages, role, vec, tops, clauses, links, terms, reqs, chunks in rows:
        doc = out.setdefault(code, {"code": code, "title": title, "kind": kind, "kind_label": O.label_of(kind), "internal": bool(internal), "owner": owner or "", "partial": bool(partial), "versions": []})
        doc["versions"].append({"version": version, "role": role or "", "pages": pages, "articles": tops, "clauses": clauses, "links": links, "terms": terms, "reqs": reqs,
                                "vec_doc_id": vec, "chunks": chunks})
    return sorted(out.values(), key=lambda d: (d["internal"], _KIND_ORDER.get(d["kind"], 99), d["code"]))


def _relations(book: Book, edges: Sequence[E.Edge]) -> tuple[dict[str, list], dict[str, list]]:
    """조항이 스스로 맺은 1단계 관계 — (나가는 것, 들어오는 것). 물려받은 것은 뺀다."""
    out, into = defaultdict(list), defaultdict(list)
    for e in edges:
        if e.rel in O.LEAF_RELS and e.src in book.units and e.dst in book.units:
            out[e.src].append(e)
            into[e.dst].append(e)
    return out, into


def document(book: Book, edges: Sequence[E.Edge], changes: Sequence[E.Change], code: str) -> dict | None:
    doc = book.docs.get(code)
    if doc is None:
        return None
    out, into = _relations(book, edges)
    touched: dict[str, list[str]] = defaultdict(list)
    for c in changes:
        touched[book.line(c.unit)[-1]].append(W.CHANGE_TYPES[c.type])
    tops = sorted((u for u in book.units.values() if u.doc == code and u.parent is None and u.kind != "Addendum"), key=lambda u: (u.seq, u.node))
    rows = []
    for u in tops:
        inside = [u.node, *(x.node for x in book.units.values() if x.doc == code and x.node != u.node and u.node in book.line(x.node))]
        refs = [e for n in inside for e in out.get(n, ()) if book.line(e.dst)[-1] != u.node]
        back = [e for n in inside for e in into.get(n, ()) if book.line(e.src)[-1] != u.node]
        rows.append({"node": u.node, "label": u.new_label or u.label, "title": u.title, "added": u.added, "units": len(inside), "out": len({(e.rel, e.dst) for e in refs}), "in": len({(e.rel, e.src) for e in back}),
                     "changes": [f"{k} {n}" for k, n in Counter(touched.get(u.node, ())).items()]})
    return {"code": code, "title": doc.title, "kind": doc.kind, "kind_label": kind_label(doc), "internal": doc.internal, "owner": book.names.get(doc.owner or "", ""), "version": doc.version, "revised": doc.revised,
            "articles": rows}


# ── 조항 상세 ────────────────────────────────────────────────────────────────
def clause(book: Book, edges: Sequence[E.Edge], changes: Sequence[E.Change], node: str) -> dict | None:
    """조항 하나의 상세 — 그 조 전체를 보이고 node 를 짚는다."""
    if node not in book.units:
        return None
    top, doc = book.line(node)[-1], book.doc_of(node)
    out, into = _relations(book, edges)
    by_unit: dict[str, list[E.Change]] = defaultdict(list)
    for c in changes:
        by_unit[c.unit].append(c)

    def line(u: Unit) -> dict:
        cs = by_unit.get(u.node, [])
        text = next((book.changes[c.key] for c in cs if c.key in book.changes and (book.changes[c.key].old_text or book.changes[c.key].new_text)), None)
        new = plain(text.new_text) if text and text.new_text and not u.added else ""
        return {"node": u.node, "depth": len(book.line(u.node)) - 1, "label": u.label, "new_label": u.new_label, "marker": u.marker, "text": plain(u.text), "new_text": new if new != plain(u.text) else "",
                "added": u.added, "changes": [W.CHANGE_TYPES[c.type] for c in cs]}

    units = sorted((u for u in book.units.values() if u.doc == doc.code and top in book.line(u.node)), key=lambda u: (_path(book, u.node), u.added))
    inside = {u.node for u in units}
    rel = lambda e, there: {"rel": e.rel, "rel_name": W.REL_NAMES.get(e.rel, e.rel), "from": e.src, "from_name": book.name(e.src), "to": e.dst, "to_name": book.name(e.dst),      # noqa: E731
                            "other": there, "other_name": book.name(there, title=True), **W.evidence(book, e.src, E.Step(e.rel, e.dst, e.via_llm))}
    order = lambda n: (book.unit(n).doc, book.unit(n).seq)      # noqa: E731
    reqs = [{"node": q.node, "label": q.label or q.text, "text": q.text, "kind": O.label_of(q.kind), "unit_name": book.name(q.unit), "amount": E.amount(q.value, q.unit_of) if q.value is not None and q.unit_of else "",
             "direction": O.label_of(q.direction) if q.direction and q.value is not None else "", "layer": q.layer,
             "follows": [{"label": o.label or o.text, "name": book.name(o.unit), "node": o.unit, "amount": E.amount(o.value, o.unit_of) if o.value is not None and o.unit_of else "", "ai": p.layer == "LLM"}
                         for (a, b), p in book.req_links.items() if a == q.node and (o := book.reqs.get(b))]}
            for q in sorted(book.reqs.values(), key=lambda q: (order(q.unit), q.node)) if q.unit in inside]
    term = lambda n: {"label": book.terms[n].label, "node": book.terms[n].unit, "name": book.name(book.terms[n].unit)}      # noqa: E731
    used: dict[str, dict] = {}
    for x, t in book.uses:
        if x in inside and t in book.terms:
            used.setdefault(t, term(t))
    pairs = [(a, b) for a, b in book.term_rels if b in book.terms]
    defined = [{"label": t.label, "matches": [term(b) for a, b in pairs if a == t.node and (a, b) in book.adopts], "uses": [term(b) for a, b in pairs if a == t.node and (a, b) not in book.adopts]}
               for t in book.terms.values() if t.unit in inside]
    return {"node": top, "focus": node, "name": book.name(top, new=True), "title": book.unit(top).title, "doc": doc.code, "doc_title": doc.title, "kind_label": kind_label(doc), "internal": doc.internal,
            "owner": book.names.get(doc.owner or "", ""), "version": doc.version, "revised": doc.revised, "units": [line(u) for u in units],
            "out": [rel(e, e.dst) for n in sorted(inside, key=order) for e in out.get(n, ()) if e.dst not in inside], "in": [rel(e, e.src) for n in sorted(inside, key=order) for e in into.get(n, ()) if e.src not in inside],
            "requirements": reqs, "terms": sorted(used.values(), key=lambda t: t["label"]), "defines": defined}


def _path(book: Book, node: str) -> tuple:
    """글의 차례 — 신설 조항은 같은 윗조항 아래의 제 번호 자리에(개정된 버전의 차례를 따로 갖고 있다)."""
    return tuple((book.unit(n).seq, book.unit(n).added) for n in reversed(book.line(node)))


# ── 이름 ─────────────────────────────────────────────────────────────────────
def names(book: Book, changes: Sequence[E.Change], nodes: Iterable[str]) -> dict[str, str]:
    """내부 이름(`d:G03_a8_p1`)과 어휘의 코드(`:AtLeast`) → 화면에 함께 보일 이름(「투자광고 심의 지침」 제8조제1항, 이상). 값과 모르는 것은 뺀다."""
    events = {c.key: c for c in changes}

    def one(n: str) -> str:
        if n.startswith(":"):
            return "" if (label := O.label_of(n[1:])) == n[1:] else label
        if n in book.units:
            return book.name(n, new=book.unit(n).added)
        if q := book.reqs.get(n):
            return f"{book.name(q.unit, new=book.unit(q.unit).added)} — 요건 「{q.label or q.text}」"
        if t := book.terms.get(n):
            return f"용어 「{t.label}」"
        if c := events.get(n):
            return f"{book.name(c.unit, new=True)} {W.CHANGE_TYPES[c.type]}"
        if n in book.revisions:
            return book.revisions[n].label
        if d := book.docs.get(n.removeprefix("d:")):
            return d.title
        return book.names.get(n, "")

    return {n: got for n in sorted(set(nodes)) if n.startswith(("d:", ":")) and (got := one(n))}


# ── 온톨로지 모델 ────────────────────────────────────────────────────────────
# 프로퍼티의 주어와 목적어 클래스(값이면 자료형) — 화면의 도식과 목록이 쓴다. 정의역 · 치역(rdfs:domain · range)으로 선언하지는 않는다: 추론이 종류를 더 붙인다
_P, _T, _R, _S = "Provision", "Term", "Requirement", "Scope"


def _under(name: str | None, top: str) -> bool:
    """name 이 top 이거나 그 하위 프로퍼티인가."""
    return name is not None and (name == top or _under(O.PROP[name].parent, top))


ENDS: dict[str, tuple[str, str]] = {
    **{p.name: (_P, _P) for p in O.PROPS if p.name in ("partOf", "within") or _under(p.name, "directlyDependsOn")},
    "inDocument": (_P, "Norm"), "citesDocument": (_P, "Norm"), "usesTerm": (_P, _T), "definedBy": (_T, _P), "termDependsOn": (_T, _T), "adoptsTerm": (_T, _T), "definedUsing": (_T, _T),
    "statedIn": (_R, _P), "states": (_P, _R), "implementsRequirement": (_R, _R), "defersTo": (_R, _R), "paramKind": (_R, "코드"), "direction": (_R, "코드"), "paramUnit": (_R, "코드"), "paramValue": (_R, "숫자"),
    "withinScope": (_S, _S), "broaderScope": (_S, _S), "hasNarrower": (_S, _S), "disjointScope": (_S, _S), "appliesTo": (_P, _S),
    "coversScope": ("Company", _S), "holdsLicense": ("Company", _S), "underScope": ("Company", _S),
    "responsibleRole": (_P, "Role"), "memberOf": ("Role", "OrgUnit"), "responsibleUnit": (_P, "OrgUnit"), "ownedBy": ("Norm", "OrgUnit"), "ownerUnit": (_P, "OrgUnit"), "approvalBody": ("Norm", "코드"),
    "withinTopic": ("Topic", "Topic"), "broaderTopic": ("Topic", "Topic"), "hasTopic": (_P, "Topic"),
    "changes": ("Change", _P), "changeType": ("Change", "코드"), "aspect": ("Change", "코드"), "inRevision": ("Change", "Revision"), "revisionOf": ("Revision", "Norm"),
    "effectiveDate": ("Revision", "날짜"), "effectiveFor": ("Change", _S), "affectsRequirement": ("Change", _R), "affectsTerm": ("Change", _T), "newlyRefersTo": ("Change", _P),
    "oldValue": ("Change", "숫자"), "newValue": ("Change", "숫자"), "oldLabel": ("Change", "문자열"), "newLabel": ("Change", "문자열"), "inChapter": (_P, "문자열"), "number": (_P, "문자열"),
}


async def model(conn, sp: G.Space) -> dict:
    """클래스와 프로퍼티, 추론 규칙 — 그리고 지금 그래프에 든 건수. 그래프가 없으면 건수만 비운다."""
    ex = await G._existing(conn, sp)
    have = [k for k in O.LAYERS if sp.graph(k) in ex["graphs"]]
    asserted: dict[str, Counter] = {}
    members: Counter = Counter()
    ns = f"{O.VOCAB_NS}%"
    for k in have:
        view = G._view("RDFM", sp.graph(k))
        asserted[k] = Counter({p[len(O.VOCAB_NS):]: int(n) for p, n in await G._bulk(
            conn, f"SELECT p.value_name, COUNT(*) FROM {view} l JOIN {rdf.VALUES} p ON p.value_id = l.p_value_id WHERE p.value_name LIKE :ns GROUP BY p.value_name", {"ns": ns})})
        members.update({o[len(O.VOCAB_NS):]: int(n) for o, n in await G._bulk(
            conn, f"SELECT o.value_name, COUNT(*) FROM {view} l JOIN {rdf.VALUES} p ON p.value_id = l.p_value_id JOIN {rdf.VALUES} o ON o.value_id = l.canon_end_node_id "
                  "WHERE p.value_name = :t AND o.value_name LIKE :ns GROUP BY o.value_name", {"t": O.RDF_NS + "type", "ns": ns})})
    inferred: Counter = Counter()
    if ex["inferred"]:
        inferred = Counter({p[len(O.VOCAB_NS):]: int(n) for p, n in await G._bulk(
            conn, f"SELECT p.value_name, COUNT(*) FROM {G._view('RDFI', sp.inf)} l JOIN {rdf.VALUES} p ON p.value_id = l.p_value_id JOIN {rdf.VALUES} s ON s.value_id = l.start_node_id "
                  "WHERE p.value_name LIKE :ns AND s.value_name LIKE :d GROUP BY p.value_name", {"ns": ns, "d": f"{sp.ns}%"})})
    parents = {**{n: p for n, p, _ in O.NORM_CLASSES}, **{n: "Provision" for n, _ in O.PROVISION_CLASSES}}
    own = {n: members.get(n, 0) for n in (*parents, *(n for n, _ in O.OTHER_CLASSES))}
    total = lambda n: own.get(n, 0) + sum(total(c) for c, p in parents.items() if p == n)      # noqa: E731
    labels = {n: lab for n, _, lab in O.NORM_CLASSES} | dict(O.PROVISION_CLASSES) | dict(O.OTHER_CLASSES)
    return {
        "version": O.tbox_version(), "rulebase": G.RULEBASE, "ready": bool(have) and ex["inferred"] == "VALID",
        "classes": [{"name": n, "label": lab, "parent": parents.get(n, ""), "count": total(n)} for n, lab in labels.items()],
        "relations": [{"name": p.name, "label": p.label, "parent": p.parent or "", "subject": ENDS[p.name][0], "object": ENDS[p.name][1], "layer": "REL" if p.layer == "LLM" else p.layer, "layer_label": "관계" if p.layer in ("REL", "LLM") else O.LAYER_LABELS[p.layer], "note": p.note, "asserted": sum(c.get(p.name, 0) for c in asserted.values()),
                       "inferred": inferred.get(p.name, 0)} for p in O.PROPS],
        "chains": [{"result": prop, "result_label": O.PROP[prop].label, "steps": [{"name": s, "label": O.PROP[s].label} for s in steps], "inferred": inferred.get(prop, 0)} for prop, steps, _ in O.CHAINS],
        "axioms": [{"type": "TransitiveProperty", "label": "추이적", "of": [{"name": n, "label": O.PROP[n].label} for n in O.TRANSITIVE]},
                   {"type": "SymmetricProperty", "label": "대칭", "of": [{"name": n, "label": O.PROP[n].label} for n in O.SYMMETRIC]},
                   {"type": "inverseOf", "label": "역관계", "of": [{"name": f"{a} ↔ {b}", "label": f"{O.PROP[a].label} ↔ {O.PROP[b].label}"} for a, b in O.INVERSE]}],
        "totals": {"asserted": sum(sum(c.values()) for c in asserted.values()), "inferred": sum(inferred.values())},
    }


# ── RDF 그래프 ───────────────────────────────────────────────────────────────
_STATEMENTS = (("graph", "RDF 그래프 생성"), ("insert", "트리플 적재"), ("infer", "추론 그래프 생성"), ("collection", "그래프 컬렉션 생성"), ("stats", "옵티마이저 통계 수집"))
_EXAMPLES = ("value_impact", "gap", "renumbered_cited", "term_adopters", "approvals", "value_check", "leaf_edges")


async def graph(conn, key: str) -> dict:
    row = await T.graph_row(conn, key)
    sp = Y.space_of(row)
    owner = await G._owner(conn)
    stmts = G.statements(sp, owner)
    return {**await Y.graph_state(conn, key), "running": await G.inference_running(conn, sp) if row.status == "BUILDING" else False, "edges": len(await T.read_edges(conn, key)),
            "statements": [{"key": k, "label": lab, "sql": stmts[k].format(graph=sp.graph("REL")) if k in ("graph", "insert") else stmts[k]} for k, lab in _STATEMENTS],
            "layers": [{"key": k, "label": O.LAYER_LABELS[k]} for k in (*O.LAYERS, "ONTO", "INF")],
            "examples": [{"title": Q.QUERIES[k].title, "sparql": Q.pretty(Q.QUERIES[k].sparql)} for k in _EXAMPLES], "row_limit": ROW_LIMIT}


async def triples(conn, sp: G.Space, layer: str, q: str = "", pred: str = "", page: int = 1, size: int = 50) -> dict:
    """층 하나(또는 추론 그래프 INF)의 트리플 — SQL 로 읽는다. 추론 그래프는 자료에 대한 줄만(어휘 낱말 자체에 대한 줄은 뺀다)."""
    if layer not in (*G.GRAPH_LAYERS, "INF"):
        raise G.DiError(f"지원하지 않는 그래프입니다: {layer}")
    ex = await G._existing(conn, sp)
    if not (ex["inferred"] if layer == "INF" else sp.graph(layer) in ex["graphs"]):
        raise G.DiError("RDF 그래프가 없습니다 — 그래프 동기화 후 조회하세요")
    page, size = max(1, page), min(max(1, size), 200)
    view = G._view("RDFI", sp.inf) if layer == "INF" else G._view("RDFM", sp.graph(layer))
    where, binds = [], {}
    if layer == "INF":
        where.append("s LIKE :ns")
        binds["ns"] = f"{sp.ns}%"
    if pred:
        where.append("p = :pred")
        binds["pred"] = O.full(pred if ":" in pred else f":{pred}", sp.ns)
    if q.strip():
        where.append("(LOWER(s) LIKE :q OR LOWER(o) LIKE :q)")
        binds["q"] = f"%{O.full(q.strip(), sp.ns).lower()}%"
    body = f"FROM ({rdf.triple_sql(view)})" + (f"\nWHERE {' AND '.join(where)}" if where else "")
    t = time.time()
    total = (await G._bulk(conn, f"SELECT COUNT(*) {body}", binds))[0][0]
    sql = f"SELECT s, p, o, o_type {body}\nORDER BY s, p, o\nOFFSET {(page - 1) * size} ROWS FETCH NEXT {size} ROWS ONLY"
    rows = await G._bulk(conn, sql, binds)
    preds = await G._bulk(conn, f"SELECT p, COUNT(*) {body}\nGROUP BY p ORDER BY 2 DESC", binds) if not pred else []
    name = lambda v: O.short(v, sp.ns)      # noqa: E731
    return {"total": int(total), "page": page, "size": size, "sql": sql, "elapsed_ms": int((time.time() - t) * 1000),
            "rows": [{"s": name(s), "p": name(p), "p_label": O.label_of(name(p).lstrip(":")) if name(p).startswith(":") else "", "o": name(o) if kind == "UR" else o, "literal": kind != "UR"} for s, p, o, kind in rows],
            "predicates": [{"p": name(p).lstrip(":"), "label": O.label_of(name(p).lstrip(":")), "count": int(n)} for p, n in preds]}


def _shown(line: Sequence[dict]) -> list[dict]:
    return [{"t": c["short"] or "", "literal": c["kind"] == "literal"} for c in line]


async def sparql(conn, sp: G.Space, query: str, depth: int | None = None) -> dict:
    """화면에서 적은 SPARQL — SELECT · ASK 만, 이름 공간(`:` · `d:`)은 앞에 붙인다. 문장이 틀린 것은 오류가 아니라 결과의 하나다(ok: false).

    depth = 경로를 따라갈 걸음 수. 라이브 데모가 깊이를 정해 실행한 경로 질의를 넘겨받았을 때만 온다(한도 없이는 60초 제한을 넘긴다).
    """
    text = rdf.check_sparql(query)
    try:
        got = await G.select(conn, sp, text, limit=ROW_LIMIT, depth=depth)
    except G.DiError as e:
        return {"ok": False, "error": TOO_LONG if "DPY-4024" in str(e) else str(e)}
    return {"ok": True, "columns": got["columns"], "rows": [_shown(r) for r in got["rows"]], "count": got["count"], "sql": got["sql"],
            "elapsed_ms": got["elapsed_ms"], "limited": got["count"] >= ROW_LIMIT, "depth": depth}


# ── 추론 전후 비교 ───────────────────────────────────────────────────────────
ASSERTED = ("ONTO", *O.LAYERS)                                     # 추론 그래프를 뺀 그래프 전부
_LINKED = "|".join(f":{r}" for r in (*O.CITED_RELS, "implements"))      # 문서에서 추출한 조항 간 관계 — 추론 없이도 답이 나오는 갈래
_DEPENDS = f"(:directlyDependsOn|{_LINKED})"


def most_cited(changes: Iterable[E.Change], edges: Iterable[E.Edge]) -> str:
    """추론 전후를 볼 개정 조항 — 있던 조항의 변경 가운데 직접 의존하는 조항이 가장 많은 것. 기준 수치가 바뀐 것이 있으면 그 가운데서 고른다:
    「목적」 조처럼 모두가 가리키는 조항은 많이 나와도 무엇이 달라지는지 보이지 않는다. 없으면 빈 글."""
    changes = [c for c in changes if c.type != "Added"]
    valued, by = {c.unit for c in changes if "ValueChanged" in c.aspects}, defaultdict(set)
    for e in edges:
        by[e.dst].add(e.src)
    return min((c.unit for c in changes if c.unit in by), key=lambda n: (n not in valued, -len(by[n]), n), default="")


def infer_examples(target: str, name: str) -> list[dict]:
    """같은 SPARQL 을 추론 없이, 추론과 함께 실행할 질의. target = 개정 조항(`d:…`), name = 그 조항의 이름 — 없으면 그 질의는 뺀다."""
    out = [("조항 간 직접 의존 관계", "하위 프로퍼티, 프로퍼티 체인", f"SELECT DISTINCT ?clause ?upper WHERE {{ ?clause {_DEPENDS} ?upper }}"),
           ("내규에 속하는 문서", "하위 클래스", "SELECT ?doc WHERE { ?doc rdf:type :InternalNorm }"),
           ("조항의 책임 부서", "프로퍼티 체인", "SELECT ?clause ?dept WHERE { ?clause :responsibleUnit ?dept }")]
    if target:
        out.insert(0, (f"{name} 개정의 영향 조항", "프로퍼티 체인", f"SELECT DISTINCT ?clause WHERE {{ ?clause {_DEPENDS}+ {target} }}"))
    return [{"index": i, "title": title, "rule": rule, "sparql": Q.pretty(text)} for i, (title, rule, text) in enumerate(out)]


async def infer(conn, sp: G.Space, example: dict) -> dict:
    """질의 하나를 두 번 — 추론 그래프 없이, 추론 그래프와 함께. 추론 쪽은 겹치는 행을 먼저 두고(양쪽의 같은 행이 마주 본다) 추론으로 더 나온 행에 new 를 붙인다."""
    sides: dict[str, dict] = {}
    seen: set[tuple] = set()
    for side, layers in (("plain", ASSERTED), ("inferred", None)):
        try:
            got = await G.select(conn, sp, example["sparql"], layers=layers)
        except G.DiError as e:
            sides[side] = {"ok": False, "error": TOO_LONG if "DPY-4024" in str(e) else str(e)}
            continue
        rows = sorted((_shown(r) for r in got["rows"]), key=lambda r: [c["t"] for c in r])
        keys = [tuple(c["t"] for c in r) for r in rows]
        new = [side == "inferred" and sides["plain"]["ok"] and k not in seen for k in keys]
        if side == "plain":
            seen = set(keys)
        order = sorted(range(len(rows)), key=lambda i: new[i])
        sides[side] = {"ok": True, "columns": got["columns"], "rows": [rows[i] for i in order[:ROW_LIMIT]], "new": [new[i] for i in order[:ROW_LIMIT]], "count": len(rows), "added": sum(new),
                       "sql": got["sql"], "elapsed_ms": got["elapsed_ms"], "limited": len(rows) > ROW_LIMIT}
    return {**example, **sides, "rulebase": G.RULEBASE}
