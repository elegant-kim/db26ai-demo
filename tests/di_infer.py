"""DB 없이 답을 낸다 — 어휘의 추론과 `di_queries` 의 질의를 파이썬으로 옮긴 것. 문서 변경 영향도 분석의 테스트들이 함께 쓴다.

  Graph(사실).answers()   질의의 키 → 줄(`di_graph.tuples` 가 주는 모양 그대로)과 한 단계 관계 — 영향 분석 엔진(`di_impact`)의 재료
  book(원고)              조항의 이름과 글과 근거 — `di_book.read_book` 이 테이블에서 읽어 주는 모양

추론은 어휘(`di_onto`)에 적힌 공리를 그대로 읽어 돌린다: 하위 관계 · 하위 종류 · 전이 · 대칭 · 역 · 속성 사슬 · 문서 종류의 제한. DB 의 답과 같은지는 통합 테스트
(`test_di_graph.py` — 질의 전부)가 지킨다. LLM 이 읽은 관계에 기대는지는 「그 층을 빼고 추론하면 나오지 않는가」 로 정한다(DB 는 근거 나무로 정한다).
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from app import di_book as B
from app import di_onto as O
from app import di_queries as Q
from app.di_facts import Facts
from app.di_impact import Answers, Edge

Pairs = set[tuple[str, str]]


def _plain(x: str, ns: str) -> str:
    """`<IRI>` → 짧은 이름, `"7"^^<…>` · `"글"@ko` → 값."""
    return O.short(x[1:-1], ns) if x.startswith("<") else x[1:x.rindex('"')]


def join(a: Pairs, b: Pairs) -> Pairs:
    by = defaultdict(set)
    for x, y in b:
        by[x].add(y)
    return {(x, z) for x, y in a for z in by.get(y, ())}


def closure(pairs: Iterable[tuple[str, str]]) -> Pairs:
    out: dict[str, set[str]] = defaultdict(set)
    for a, b in pairs:
        out[a].add(b)
    done: Pairs = set()
    for start in list(out):
        seen, todo = set(), list(out[start])
        while todo:
            n = todo.pop()
            if n not in seen:
                seen.add(n)
                todo += out.get(n, ())
        done |= {(start, n) for n in seen}
    return done


def _relations(triples: Iterable[tuple[str, str, str]]) -> dict[str, Pairs]:
    out: dict[str, Pairs] = defaultdict(set)
    for s, p, o in triples:
        out[p.lstrip(":")].add((s, o))
    return out


def infer(triples: Iterable[tuple[str, str, str]]) -> dict[str, Pairs]:
    """적힌 사실 → 적힌 것과 추론한 것(관계 이름 → 짝). 공리는 어휘에서 읽는다 — 더 늘지 않을 때까지 되풀이한다."""
    r = _relations(triples)
    above = {f":{n}": f":{p}" for n, p, _ in O.NORM_CLASSES} | {f":{n}": ":Provision" for n, _ in O.PROVISION_CLASSES}
    size = -1
    while size != (now := sum(map(len, r.values()))):
        size = now
        for p in O.PROPS:
            if p.parent:
                r[p.parent] |= r[p.name]
        for name in O.TRANSITIVE:
            r[name] = closure(r[name])
        for name in O.SYMMETRIC:
            r[name] |= {(b, a) for a, b in r[name]}
        for a, b in O.INVERSE:
            r[a] |= {(y, x) for x, y in r[b]}
            r[b] |= {(y, x) for x, y in r[a]}
        for made, steps, _ in O.CHAINS:
            got = r[steps[0]]
            for step in steps[1:]:
                got = join(got, r[step])
            r[made] |= got
        r["rdf:type"] |= {(x, above[c]) for x, c in r["rdf:type"] if c in above}
        limits = join(r["rdfs:subClassOf"], r["owl:hasValue"])                       # 문서 종류 → 승인 주체(제한의 노드를 거친다)
        r["approvalBody"] |= join(r["rdf:type"], limits)
    return r


class Graph:
    """그래프 묶음 하나 — 여섯 층과 추론."""

    def __init__(self, facts: Facts):
        self.layers = {k: [tuple(_plain(x, facts.ns) for x in t) for t in rows] for k, rows in facts.layers().items()}
        full = infer(t for k in O.INFER_LAYERS for t in self.layers[k])
        rule = infer(t for k in ("STR", "REL") for t in self.layers[k])
        self.edges = [Edge(a, r, b, via_llm=(a, b) not in rule[r]) for r in O.EDGE_RELS for a, b in sorted(full[r])]
        self.all: dict[str, Pairs] = defaultdict(set)                                 # 묶음 — 추론까지
        for part in (full, _relations(t for k in ("ATT", "CHG") for t in self.layers[k])):
            for name, pairs in part.items():
                self.all[name] |= pairs
        self.written = _relations(t for k in Q.WRITTEN if k != "ONTO" for t in self.layers[k])
        self.chg = _relations(self.layers["CHG"])

    def answers(self, keys: Iterable[str] | None = None) -> Answers:
        return Answers({k: self.rows(k) for k in (keys if keys is not None else Q.QUERIES)}, self.edges)

    def rows(self, key: str) -> list[tuple[str, ...]]:
        """질의 하나의 답(정렬, 겹치는 줄 없이)."""
        return sorted(set(getattr(self, f"_{key}")()))

    # ── 도움 ──
    def _of(self, rel: str) -> dict[str, str]:
        return dict(self.all[rel])

    def _each(self, rels: Iterable[str]) -> list[tuple[str, str, str]]:
        return [(a, f":{r}", b) for r in rels for a, b in self.all[r]]

    def _path(self, up: Iterable[str], below: bool = False) -> list[tuple[str, str]]:
        """`?x (:관계…|^:partOf)+ ?t` — (변경, 닿는 단위). below = 바뀐 단위의 아랫단위에서."""
        back = defaultdict(set)
        for r in up:
            for a, b in self.all[r]:
                back[b].add(a)
        for a, b in self.all["partOf"]:
            back[a].add(b)
        inside = defaultdict(set)
        for a, b in closure(self.all["partOf"]):
            inside[b].add(a)
        out = []
        for c, t in self.all["changes"]:
            for start in inside[t] if below else (t,):
                seen, todo = set(), list(back[start])
                while todo:
                    n = todo.pop()
                    if n not in seen:
                        seen.add(n)
                        todo += back.get(n, ())
                out += [(c, x) for x in seen]
        return out

    def _received(self) -> Pairs:
        """`?ir :implementsRequirement+ ?er`."""
        return closure(self.all["implementsRequirement"])

    @staticmethod
    def _verdict(iv: str, iu: str, ev: str, eu: str, way: str) -> str:
        if iu != eu:
            return "단위 상이"
        a, b = float(iv), float(ev)
        if way == ":Exactly" and a != b:
            return "현행화 필요"
        if way == ":AtLeast" and a < b or way == ":AtMost" and a > b:
            return "기준 미달"
        return "기준 충족" if a == b else "강화 기준"

    # ── 질의 ── (이름은 `di_queries.QUERIES` 의 키 앞에 밑줄)
    def _impact(self):
        return self._path(("directlyDependsOn",))

    def _impact_content(self):
        return self._path(("contentDependsOn", "definitionDependsOn"))

    def _impact_below(self):
        return self._path(("directlyDependsOn",), below=True)

    def _added_basis(self):
        g = self.chg
        rev, to = dict(g["inRevision"]), g["newlyRefersTo"]
        return [(c, t, f":{r}", y, rev[c]) for c, t in g["changes"] for c2, y in to if c2 == c for r in Q.ADDED_RELS if (t, y) in g[r]]

    def _direct(self):
        up = closure(self.all["partOf"])
        return [(c, x, u) for c, t in self.all["changes"] for u in {t, *(b for a, b in up if a == t)} for r in O.LEAF_RELS for x, y in self.all[r] if y == u]

    def _terms(self, star: bool) -> list[tuple[str, str, str]]:
        """(변경, 내부 용어, 바뀐 용어) — 적힌 관계만."""
        dep = closure(self.written["adoptsTerm"] | self.written["definedUsing"])
        return [(c, own, term) for c, term in self.written["affectsTerm"] for own in {*(a for a, b in dep if b == term), *([term] if star else [])}]

    def _term_users(self):
        return [(c, x, own, term) for c, own, term in self._terms(True) for x, y in self.written["usesTerm"] if y == own]

    def _term_adopters(self):
        return [(c, x, own, term) for c, own, term in self._terms(False) for y, x in self.written["definedBy"] if y == own]

    def _term_renamed(self):
        w = self.written
        old, new, named = dict(w["oldLabel"]), dict(w["newLabel"]), {c for c, a in w["aspect"] if a == ":TermRenamed"}
        return [(c, x, old[c], new[c]) for c, term in w["affectsTerm"] if c in named and c in old and c in new for x, y in w["usesTerm"] if y == term]

    def _value_check(self):
        val, unit, way = self._of("paramValue"), self._of("paramUnit"), self._of("direction")
        return [(ir, val[ir], unit[ir], er, val[er], unit[er], way[ir], self._verdict(val[ir], unit[ir], val[er], unit[er], way[ir]), at)
                for ir, er in self._received() if ir in val and ir in unit and ir in way and er in val and er in unit for e, at in self.all["statedIn"] if e == er]

    def _value_impact(self):
        val, unit, way = self._of("paramValue"), self._of("paramUnit"), self._of("direction")
        new, got = self._of("newValue"), self._received()
        return [(c, ir, x, val[ir], unit[ir], er, new[c], unit[er], way[ir], self._verdict(val[ir], unit[ir], new[c], unit[er], way[ir]))
                for c, er in self.all["affectsRequirement"] if c in new and er in unit for ir, e in got if e == er and ir in val and ir in unit and ir in way
                for i, x in self.all["statedIn"] if i == ir]

    def _value_after(self):
        """`di_queries.value_after` — 외부의 기한 + 같은 조의 다른 기한으로 잡아 둔 값은 같은 셈으로 다시 계산한다."""
        a = self.all
        val, unit, at, kind = self._of("paramValue"), self._of("paramUnit"), self._of("statedIn"), self._of("paramKind")
        old, new, up, got = self._of("oldValue"), self._of("newValue"), self._of("partOf"), self._received()
        out = []
        for c, er in a["affectsRequirement"]:
            if c not in new or c not in old:
                continue
            for base in {b for b, e in a["implementsRequirement"] if e == er and unit.get(b) == unit[er] and b in val}:
                more = [val[q] for q, x in at.items() if up.get(x) and up.get(x) == up.get(at[base]) and kind.get(q) == ":Deadline" and unit.get(q) == unit[er]
                        and float(val[base]) == float(old[c]) + float(val[q]) and (q, er) not in a["implementsRequirement"]]
                for ir in {base, *(x for x, y in got if y == base)}:
                    if unit.get(ir) == unit[er] and ir in val:
                        out += [(c, at[ir], val[ir], old[c], new[c], r, f"{float(new[c]) + float(r or 0):g}", unit[er]) for r in (more or [""])]
        return out

    def _deferred(self):
        return [(c, ir, x, er) for c, er in self.all["affectsRequirement"] for ir, e in self.all["defersTo"] if e == er for i, x in self.all["statedIn"] if i == ir]

    def _gap(self):
        got = {b for _, b in self.all["implementsRequirement"] | self.all["defersTo"]}
        return [(c, er, t) for c, er in self.all["affectsRequirement"] if er not in got for c2, t in self.all["changes"] if c2 == c]

    def _covered(self):
        return [(c, ir, x, er) for c, er in self.all["affectsRequirement"] for ir, e in self._received() if e == er for i, x in self.all["statedIn"] if i == ir]

    def _scope_stated(self):
        return self.written["appliesTo"]

    def _scope_pairs(self):
        return self._each(("withinScope", "disjointScope"))

    def _owners(self):
        return self.all["ownerUnit"]

    def _approvals(self):
        return self.all["approvalBody"]

    def _responsible(self):
        return [(x, role, unit) for x, role in self.all["responsibleRole"] for y, unit in self.all["responsibleUnit"] if x == y]

    def _renumbered_cited(self):
        a = self.all
        old, new, moved = self._of("oldLabel"), self._of("newLabel"), {c for c, k in a["changeType"] if k == ":Renumbered"}
        return [(c, x, f":{r}", t, old[c], new[c]) for c, t in a["changes"] if c in moved for r in O.CITED_RELS for x, y in a[r] if y == t]

    def _inconsistent(self):
        val, unit, kind, at = self._of("paramValue"), self._of("paramUnit"), self._of("paramKind"), self._of("statedIn")
        by = defaultdict(list)
        for ir, er in self._received():
            if ir in val and ir in unit and ir in kind:
                by[er].append(ir)
        return [(er, a, val[a], b, val[b], at[er]) for er, irs in by.items() if er in at for a in irs for b in irs
                if (unit[a], kind[a]) == (unit[b], kind[b]) and float(val[a]) < float(val[b])]

    def _effective(self):
        rev, day, whom = self._of("inRevision"), self._of("effectiveDate"), self._of("effectiveFor")
        return [(c, t, day.get(rev[c], ""), day.get(c, ""), whom.get(c, "")) for c, t in self.all["changes"]]

    def _special(self):
        return self._each(("appliesMutatis", "exceptionTo"))

    def _company_scopes(self):
        return self._each(("coversScope", "underScope"))

    def _changes(self):
        kind = self._of("changeType")
        return [(c, t, kind[c]) for c, t in self.all["changes"]]

    def _added(self):
        kind, rev = self._of("changeType"), self._of("inRevision")
        return [(c, t, rev[c]) for c, t in self.all["changes"] if kind[c] == ":Added"]

    def _aspects(self):
        return self.all["aspect"]

    def _internal_units(self):
        inside = {d for d, c in self.all["rdf:type"] if c == ":InternalNorm"}
        return [(x,) for x, d in self.all["inDocument"] if d in inside]

    def _units(self):
        return self.all["inDocument"]

    def _labels(self):
        """사실의 이름표와 어휘의 이름표(추론은 어휘를 사실로 두지 않지만 그래프 묶음에는 함께 있다)."""
        return self.all["rdfs:label"] | {(O.short(s[1:-1]), o[1:o.rindex('"')]) for s, p, o in O.tbox() if p == O.LABEL}

    def _leaf_edges(self):
        return self._each(O.EDGE_RELS)

    def _parts(self):
        return self.all["partOf"]

    def _topics(self):
        return self.all["hasTopic"]


# ── 원고에서 조항의 이름과 글과 근거 ─────────────────────────────────────────
def book(corpus, at: dict[str, str] | None = None) -> B.Book:
    """원고(`di_manuscript.Corpus`)의 조항과 근거. at = 문서마다의 기준 버전(없으면 첫 버전) — `Corpus.facts` 에 준 것과 같게."""
    b, cfg = B.Book(), corpus.space
    for table in ("org", "role", "topic", "scope"):
        b.names.update({f"d:{k}": row["label"] for k, row in cfg.get(table, {}).items()})
    if cfg.get("company"):
        b.names[f"d:{cfg['company'].get('key', 'Company')}"] = cfg["company"].get("label", "")
    for code, versions in corpus.series.items():
        base = corpus.doc(code, (at or {}).get(code))
        later = versions[versions.index(base) + 1:]
        b.docs[code] = B.Doc(code, base.title, base.kind, base.short, f"d:{base.owner}" if base.owner else None, base.version, later[-1].version if later else "")
        for k, d in enumerate((base, *later)):
            _doc(b, d, first=k == 0)
        for prev, d in zip((base, *later), later, strict=False):
            rev = f"d:{d.revision['key']}"
            b.revisions[rev] = B.Revision(rev, code, d.revision.get("label", ""), d.revision.get("effective"))
            for c in corpus.changes(code, d.version):
                key = c.unit.removeprefix(f"{code}_")
                old, new = prev.by_key.get(key), d.by_key.get(key)
                b.changes[f"d:{c.key}"] = B.ChangeText(old.text if old else "", new.text if new else "", revision=rev)
    return b


def _doc(b: B.Book, d, *, first: bool) -> None:
    many = sum(t.kind == "Addendum" for t in d.tops) > 1
    for seq, u in enumerate(d.units, 1):
        node, line = f"d:{d.code}_{u.key}", [u, *u.ancestors()][::-1]
        number = B.number_of([(x.seg, x.kind, x.marker if x.kind == "Addendum" and many else x.num) for x in line])
        old = b.units.get(node)
        if old is None:
            b.units[node] = B.Unit(node, d.code, number, line[0].title, u.kind, seq, u.text, added=not first, marker=u.marker,
                                   parent=f"d:{d.code}_{u.parent.key}" if u.parent else None, addr=u.addr)
        elif number != old.label:
            b.units[node] = B.Unit(**{**vars(old), "new_label": number})
        for m in u.marks:
            if m.kind == "cite":
                proof = B.Proof("LLM" if (m.layer or O.PROP[m.rel].layer) == "LLM" else "RULE", u.text, "" if m.hidden else m.shown)
                for code, key in m.targets:
                    if key:
                        b.links.setdefault((node, m.rel, f"d:{code}_{key}"), proof)
            elif m.kind == "req":
                me = f"d:{m.name}"
                b.reqs[me] = B.Req(me, node, B.bare_label(m.label), "" if m.hidden else m.shown, m.pkind, "RULE", float(m.value) if m.value is not None else None,
                                   m.punit or "", m.direction or "")
                for x in m.implements:
                    b.req_links[(me, f"d:{x}")] = B.Proof("RULE" if "rule" in m.flags else "LLM")
                for x in m.defers:
                    b.req_links[(me, f"d:{x}")] = B.Proof("LLM")
                for x in m.covered:
                    b.req_links[(f"d:{x}", me)] = B.Proof("LLM")
            elif m.kind == "def":
                b.terms.setdefault(f"d:{m.name}", B.Term(f"d:{m.name}", m.shown, node))
                for x in (*m.adopts, *m.using):
                    b.term_rels[(f"d:{m.name}", f"d:{x}")] = B.Proof()
                b.adopts.update((f"d:{m.name}", f"d:{x}") for x in m.adopts)
                for x in m.covered:
                    b.term_rels[(f"d:{x}", f"d:{m.name}")] = B.Proof("LLM")
                    b.adopts.add((f"d:{x}", f"d:{m.name}"))
            elif m.kind == "term":
                b.uses[(node, f"d:{m.name}")] = B.Proof()
