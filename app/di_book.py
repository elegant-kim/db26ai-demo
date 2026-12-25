"""문서 변경 영향도 분석 — 조항의 이름과 글, 관계의 근거 문장을 테이블(`DIA_*`)에서 읽는다. 설계 `docs/design/10` 5.7.

그래프에는 조항의 글이 없다(이름과 관계만 있다). 영향 분석의 결과(`di_impact`)에 붙일 것을 여기서 읽는다:
  조항의 번호 · 제목 · 글(기준 버전과 개정된 버전), 관계마다의 근거 문장과 인용 문구, 요건과 용어의 이름, 변경의 앞뒤 글, 새 의무의 일부만 정해 둔 조항,
  부서 · 역할 · 주제 · 범위의 이름.
이름은 그래프의 짧은 이름 그대로다(`d:G03_a8_p1`) — 질의의 답과 바로 이어진다. 그래프에 든 버전(`DIA_DOC.graph_role`)만 읽는다.
그래프가 테이블보다 낡았으면(STALE) 이름이 없는 조항이 있을 수 있다 — `Book.unit` 이 이름만 있는 것을 돌려준다.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from app import di_mapping as M
from app import di_onto as O
from app import di_store as T


@dataclass(frozen=True)
class Doc:
    code: str
    title: str
    kind: str                     # 어휘의 문서 종류(`InternalGuideline` …)
    short: str = ""               # 줄인 이름
    owner: str | None = None      # 소관 부서(`d:U_…`)
    version: str = ""             # 그래프의 기준 버전
    revised: str = ""             # 변경으로 본 마지막 버전(개정이 없으면 빈칸)

    @property
    def internal(self) -> bool:
        return self.kind.startswith("Internal")


@dataclass(frozen=True)
class Unit:
    node: str
    doc: str = ""                 # 문서 코드
    label: str = ""               # 기준 버전의 번호 — 제8조제1항 · 5.3 · 서식 1 제3호. 개정으로 생긴 조항은 개정된 버전의 번호
    title: str = ""               # 든 조의 제목
    kind: str = ""                # Article · Paragraph …
    seq: int = 0                  # 문서 안의 차례
    text: str = ""                # 그 단위 스스로의 글(아랫단위의 글은 뺀다). 개정으로 생긴 조항은 새 글
    new_label: str = ""           # 개정된 버전에서의 번호 — 기준 버전과 다를 때만
    added: bool = False           # 개정으로 생겼다(기준 버전에 없다)
    marker: str = ""              # 글에 적힌 머리 그대로 — 제8조(…) · ① · 1.
    parent: str | None = None     # 바로 윗단위
    addr: str = ""                # 그 버전의 문서에서의 자리(a8_p1) — 조항 ID 와 다를 수 있다


@dataclass(frozen=True)
class Proof:
    """관계 하나의 근거 — 어느 글에서, 무엇이(규칙 · LLM · 사람) 그렇게 봤는가."""
    layer: str = "RULE"
    sentence: str = ""            # 근거 문장
    cited_as: str = ""            # 인용 문구 그대로
    why: str = ""                 # 관계의 종류를 정한 까닭
    share: float | None = None    # LLM 이 여러 번 읽어 그렇게 답한 비율


@dataclass(frozen=True)
class Req:
    node: str
    unit: str                     # 적힌 조항
    label: str = ""               # 무엇에 대한 요건인가
    text: str = ""                # 원문 표현(「5영업일 전까지」)
    kind: str = ""
    layer: str = "RULE"
    value: float | None = None    # 값이 없는 의무 · 외부 규정에 맡긴 값이면 비었다
    unit_of: str = ""
    direction: str = ""


@dataclass(frozen=True)
class Term:
    node: str
    label: str
    unit: str                     # 정의한 조항


@dataclass(frozen=True)
class ChangeText:
    """변경 하나의 앞뒤 글과 메모."""
    old_text: str = ""
    new_text: str = ""
    note: str = ""
    layer: str = "RULE"
    revision: str = ""            # 그 변경이 든 개정(`d:rev_…`)


@dataclass(frozen=True)
class Revision:
    node: str
    doc: str
    label: str = ""
    effective: str | None = None
    notes: tuple[str, ...] = ()


@dataclass
class Book:
    docs: dict[str, Doc] = field(default_factory=dict)
    units: dict[str, Unit] = field(default_factory=dict)
    reqs: dict[str, Req] = field(default_factory=dict)
    terms: dict[str, Term] = field(default_factory=dict)
    links: dict[tuple[str, str, str], Proof] = field(default_factory=dict)          # (조항, 관계, 대상) — 관계는 `basedOn` 꼴
    req_links: dict[tuple[str, str], Proof] = field(default_factory=dict)           # (요건, 받는 요건)
    uses: dict[tuple[str, str], Proof] = field(default_factory=dict)                # (조항, 쓰는 용어)
    term_rels: dict[tuple[str, str], Proof] = field(default_factory=dict)           # (용어, 따르거나 정의에 쓴 용어)
    adopts: set[tuple[str, str]] = field(default_factory=set)                       # 그 가운데 같은 것을 가리키는 짝(adoptsTerm) — 나머지는 정의에 쓴 용어다
    partial: dict[str, list[tuple[str, Proof]]] = field(default_factory=dict)       # 새 의무가 적힌 조항 → 일부만 정해 둔 내부 조항
    changes: dict[str, ChangeText] = field(default_factory=dict)
    revisions: dict[str, Revision] = field(default_factory=dict)
    names: dict[str, str] = field(default_factory=dict)                             # 부서 · 역할 · 주제 · 범위의 이름

    def unit(self, node: str) -> Unit:
        return self.units.get(node) or Unit(node, label=node.removeprefix("d:"))

    def line(self, node: str) -> list[str]:
        """그 조항부터 가장 윗단위(조 · 매뉴얼의 큰 번호 · 서식)까지."""
        out = [node]
        while (up := self.unit(out[-1]).parent) and up not in out:
            out.append(up)
        return out

    def body(self, node: str, *, limit: int | None = None) -> list[Unit]:
        """그 조항과 아랫단위 전부(글의 차례) — 기준 버전의 것. 개정으로 생긴 조항이면 함께 생긴 아랫단위까지."""
        me = self.unit(node)
        rows = [u for u in self.units.values() if u.doc == me.doc and node in self.line(u.node) and (u.added <= me.added)]
        return sorted(rows, key=lambda u: u.seq)[:limit]

    def doc_of(self, node: str) -> Doc | None:
        u = self.units.get(node)
        return self.docs.get(u.doc) if u else None

    def name(self, node: str, *, new: bool = False, title: bool = False) -> str:
        """「여비 지급 지침」 제8조제1항 — 외부 규정은 약칭으로. new 면 개정된 버전의 번호로, title 이면 조의 제목까지."""
        u, d = self.unit(node), self.doc_of(node)
        num = u.new_label if new and u.new_label else u.label
        head = f" {u.title}" if num.endswith(".") else f"({u.title})"              # 매뉴얼의 큰 번호는 「8. 대외 정보 제공의 사전 검토」
        return (f"「{d.title if d.internal or not d.short else d.short}」 " if d else "") + num + (head if title and u.title else "")

    def used_terms(self, unit: str, defined_at: str) -> list[tuple[str, str, Proof]]:
        """그 조항이 쓰는 용어 가운데, 따라가면 `defined_at` 에서 정의한 용어에 닿는 것 — (쓰는 용어, 닿는 용어, 쓰임의 근거)."""
        up: dict[str, list[str]] = {}
        for a, b in self.term_rels:
            up.setdefault(a, []).append(b)
        out = []
        for (x, term), proof in self.uses.items():
            if x != unit:
                continue
            seen, todo = {term}, [term]
            while todo:
                n = todo.pop()
                if n in self.terms and self.terms[n].unit == defined_at:
                    out.append((term, n, proof))
                    break
                for m in up.get(n, ()):
                    if m not in seen:
                        seen.add(m)
                        todo.append(m)
        return sorted(out, key=lambda r: (r[0], r[1]))


def number_of(chain: Iterable[tuple[str, str, str]], *, dated: bool = False) -> str:
    """윗단위부터의 (자리의 이름, 종류, 번호) → 인용할 때 쓰는 번호: `제7조제2항제1호` · `8.2` · `서식 1 제3호` · `부칙 제2조`.

    매뉴얼의 번호(`n8-2` = 8.2)는 그 자체로 온전하다 — 윗단위의 번호를 앞에 붙이지 않는다. dated = 부칙이 여럿이라 날짜까지 적는다(번호 자리에 이미 들어 있다).
    """
    out, joined = "", False
    for seg, kind, num in chain:
        if seg.startswith("n"):
            out, joined = num, False
            continue
        if out.endswith(".") and not joined:
            out = out.rstrip(".")
        out = f"{out}{'' if joined or not out else ' '}{num}"
        joined = kind in ("Article", "Paragraph", "Item", "SubItem", "SubSubItem")
    return out


def _node(code: str, key: str) -> str:
    return "d:" + M.local(code, key)


def bare_label(label: str | None) -> str:
    """요건의 이름에서 어디의 것인지를 가리는 꼬리를 뗀다 — 「심사결과 통보 기한(개정)」 · 「보관 기간(매뉴얼)」. 어느 버전, 어느 문서의 것인지는 화면이 따로 말한다."""
    return re.sub(r"\s*\((?:개정|신설|현행|종전|옮겨 적음|규정|지침|매뉴얼|서식)\)$", "", label or "").strip()


def _say(why: str | None) -> str:
    """LLM 이 적은 까닭에서 질문에 붙였던 번호(C1 · N2-1)를 걷는다 — 읽는 사람은 그 번호를 모른다."""
    return re.sub(r"\[?\b[A-Z]\d+(?:-\d+)?\b\]?\s*(?:은|는|이|가|을|를|의|에서)?\s+", "", why or "").strip()


async def read_book(conn, key: str) -> Book:
    """문서 세트의 그래프에 든 버전에서 — 조항의 이름과 글, 근거 문장, 요건과 용어, 변경의 앞뒤 글."""
    rows, b = T._rows, Book()
    in_graph = "JOIN dia_doc d ON d.doc_id = {} AND d.space_key = :s AND d.graph_role IS NOT NULL"
    for code, version, title, short, kind, owner, role in await rows(
            conn, "SELECT doc_code, version_label, title, short_title, kind, owner_org, graph_role FROM dia_doc WHERE space_key = :s AND graph_role IS NOT NULL "
                  "ORDER BY doc_code, version_label", s=key):
        old = b.docs.get(code)
        base = version if role == M.BASE or old is None else old.version
        b.docs[code] = Doc(code, title, kind, short or "", f"d:{owner}" if owner else (old.owner if old else None), base, version if role == M.CHANGE else "")
    cfg = await T.read_cfg(conn, key)
    for table in ("org", "role", "topic", "scope"):
        b.names.update({f"d:{k}": row["label"] for k, row in cfg.get(table, {}).items()})
    if cfg.get("company"):
        b.names[f"d:{cfg['company'].get('key', 'Company')}"] = cfg["company"].get("label", "")

    await _units(conn, key, b, in_graph)
    src = f"JOIN dia_clause c ON c.clause_id = {{}} JOIN dia_prov p ON p.prov_id = c.prov_id {in_graph.format('c.doc_id')}"
    for code, unit, rel, tdoc, target, layer, sentence, cited, why, share in await rows(
            conn, f"SELECT d.doc_code, p.prov_key, l.rel_type, td.doc_code, tp.prov_key, l.layer, l.evidence, l.cited_as, l.why, l.confidence FROM dia_link l {src.format('l.src_clause_id')} "
                  "JOIN dia_clause t ON t.clause_id = l.dst_clause_id JOIN dia_prov tp ON tp.prov_id = t.prov_id JOIN dia_doc td ON td.doc_id = t.doc_id "
                  "WHERE l.active = 1 AND l.status = 'ok' ORDER BY d.version_label, l.link_id", s=key):
        me, to = _node(code, unit), _node(tdoc, target)
        proof = Proof(layer, sentence or "", cited or "", _say(why), float(share) if share is not None else None)
        if rel == "partial":
            b.partial.setdefault(to, []).append((me, proof))
        elif (me, rel, to) not in b.links or b.links[(me, rel, to)].layer == "LLM":
            b.links[(me, rel, to)] = proof                         # 같은 관계를 규칙도 LLM 도 적었으면 규칙의 문장(먼저 적힌 버전의 것)
    for code, name, unit, label, text, kind, layer, value, unit_of, direction in await rows(
            conn, "SELECT d.doc_code, q.req_key, p.prov_key, q.label, q.text, q.kind, q.layer, q.value, q.unit_of, q.direction "
                  f"FROM dia_req q {src.format('q.clause_id')} WHERE q.active = 1 ORDER BY d.version_label", s=key):
        b.reqs[_node(code, name)] = Req(_node(code, name), _node(code, unit), bare_label(label), text or "", kind, layer,
                                        float(value) if value is not None else None, unit_of or "", direction or "")
    for code, name, tdoc, target, layer, why in await rows(
            conn, "SELECT d.doc_code, q.req_key, td.doc_code, o.req_key, r.layer, r.why FROM dia_req_link r JOIN dia_req q ON q.req_id = r.req_id AND q.active = 1 "
                  f"{in_graph.format('q.doc_id')} JOIN dia_req o ON o.req_id = r.to_req_id JOIN dia_doc td ON td.doc_id = o.doc_id WHERE r.active = 1", s=key):
        b.req_links[(_node(code, name), _node(tdoc, target))] = Proof(layer, why=_say(why))
    for code, name, label, unit in await rows(
            conn, f"SELECT d.doc_code, t.term_key, t.label, p.prov_key FROM dia_term t {src.format('t.def_clause_id')} ORDER BY d.version_label", s=key):
        b.terms.setdefault(_node(code, name), Term(_node(code, name), label, _node(code, unit)))
    for code, name, tdoc, target, layer, rel in await rows(
            conn, "SELECT d.doc_code, t.term_key, td.doc_code, o.term_key, r.layer, r.rel_type FROM dia_term_rel r JOIN dia_term t ON t.term_id = r.term_id "
                  f"{in_graph.format('t.doc_id')} JOIN dia_term o ON o.term_id = r.to_term_id JOIN dia_doc td ON td.doc_id = o.doc_id", s=key):
        pair = (_node(code, name), _node(tdoc, target))
        b.term_rels[pair] = Proof(layer)
        if rel == "adoptsTerm":
            b.adopts.add(pair)
    for code, unit, tdoc, target, layer in await rows(
            conn, f"SELECT d.doc_code, p.prov_key, td.doc_code, t.term_key, u.layer FROM dia_term_use u {src.format('u.clause_id')} "
                  "JOIN dia_term t ON t.term_id = u.term_id JOIN dia_doc td ON td.doc_id = t.doc_id", s=key):
        b.uses[(_node(code, unit), _node(tdoc, target))] = Proof(layer)
    for name, code, label, day, notes in await rows(
            conn, f"SELECT r.rev_key, d.doc_code, r.label, r.effective, r.notes FROM dia_revision r {in_graph.format('r.to_doc_id')}", s=key):
        b.revisions[f"d:{name}"] = Revision(f"d:{name}", code, label or "", day, tuple(T._unjson(notes, [])))
    for rev, name, note, layer, old, new in await rows(
            conn, "SELECT r.rev_key, x.change_key, x.note, x.layer, o.body, n.body FROM dia_change x JOIN dia_revision r ON r.revision_id = x.revision_id "
                  f"{in_graph.format('r.to_doc_id')} LEFT JOIN dia_clause o ON o.clause_id = x.old_clause_id LEFT JOIN dia_clause n ON n.clause_id = x.new_clause_id", s=key):
        b.changes["d:" + M.local(rev, name)] = ChangeText(old or "", new or "", note or "", layer, f"d:{rev}")
    return b


async def _units(conn, key: str, b: Book, in_graph: str) -> None:
    """조항의 번호와 글. 기준 버전을 먼저 읽고, 개정된 버전에서는 새로 생긴 것과 번호가 달라진 것만 더한다."""
    by_id: dict[int, tuple] = {}
    many: dict[tuple[str, str], int] = {}
    data = await T._rows(
        conn, "SELECT d.doc_code, d.version_label, d.graph_role, c.clause_id, c.parent_id, c.addr, c.seq, c.kind, c.num_label, c.marker, c.title, c.body, p.prov_key "
              f"FROM dia_clause c JOIN dia_prov p ON p.prov_id = c.prov_id {in_graph.format('c.doc_id')} WHERE c.tomb = 0 ORDER BY d.graph_role, d.version_label, c.seq", s=key)
    for r in data:
        by_id[r[3]] = r
        if r[7] == "Addendum":
            many[r[:2]] = many.get(r[:2], 0) + 1

    def chain(r: tuple) -> list[tuple]:
        out = [r]
        while out[0][4] is not None and out[0][4] in by_id:
            out.insert(0, by_id[out[0][4]])
        return out

    for r in data:                                                # graph_role 의 차례: BASE → CHANGE
        code, version, role, _, _, addr, seq, kind, _, marker, _, body, name = r
        line, node = chain(r), _node(code, name)
        dated = many.get((code, version), 0) > 1
        number = number_of([(x[5].rsplit("_", 1)[-1], x[7], (x[9] if x[7] == "Addendum" and dated else x[8]) or "") for x in line])
        old = b.units.get(node)
        if old is None:
            up = _node(code, line[-2][12]) if len(line) > 1 else None
            b.units[node] = Unit(node, code, number, line[0][10] or "", kind, seq, body or "", added=role == M.CHANGE, marker=marker or "", parent=up, addr=addr)
        elif role == M.CHANGE and number != old.label:
            b.units[node] = Unit(**{**vars(old), "new_label": number})


def kind_label(doc: Doc | None) -> str:
    """문서 종류의 한글 — 규정 · 지침 · 매뉴얼 · 서식 · 협회 규정 …"""
    return O.label_of(doc.kind) if doc else ""
