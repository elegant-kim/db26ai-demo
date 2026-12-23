"""문서 변경 영향도 분석 — 뽑은 것을 표(`DI_*`)에 넣고 다시 읽는다. 설계 `docs/design/10` 6.2, 표의 정의는 `sql/setup/63_doc_impact_tables.sql`.

테이블이 정본이다: 올린 문서의 조문과 뽑은 사실은 여기 있고, RDF 그래프는 여기서 만든다(`app/di_graph.py`).

  save_space   묶음과 사전(범위 · 부서와 역할 · 주제)을 넣는다 — 있으면 고친다
  put_doc      문서 한 판과 그 조문을 넣는다(`di_split` 의 나무)
  put_facts    묶음 전체의 규칙 층을 바꿔 넣는다(`di_extract.extract_space` 의 결과) — LLM 과 사람이 넣은 것은 그대로 둔다
  read_space   표에서 읽어 뽑은 것과 같은 모양으로 돌려준다 · `differences` 가 둘을 견준다
  drop_space   묶음을 지운다

규칙:
  · **커밋은 부르는 쪽이 한다** — 문서 여럿을 넣고 뽑은 사실까지 넣는 것이 한 트랜잭션이다(반만 들어간 묶음이 남지 않게).
  · 인용 · 따르는 용어 · 요건 잇기는 다른 문서의 판을 가리키므로, 문서를 하나라도 넣거나 바꾸면 **묶음 전체를 다시 뽑아** `put_facts` 한다.
  · 다시 뽑아도 남는 것: LLM · 사람이 넣은 줄(layer), 사람이 뺀 줄(active = 0 — 같은 것을 다시 넣지 않는다), 확정한 역할 · 범위 · 주제(confirmed = 1).
    용어와 요건은 자리와 글이 같으면 같은 줄로 보고 번호(term_id · req_id)를 지킨다 — 거기 달린 LLM 층의 줄이 함께 지워지지 않게.
  · 문서 판을 지우면 그 조문에 달린 것이 모두 지워진다(LLM · 사람이 넣은 것까지). 같은 판을 다시 올리는 것(`replace=True`)도 그렇다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

import oracledb

from app.di_cite import Cite, Library
from app.di_extract import Extraction
from app.di_reqs import Req
from app.di_split import XDoc, XUnit
from app.di_terms import Mention, TermDef, TermUse

RELS = ("di_link", "di_term", "di_term_rel", "di_term_use", "di_req", "di_req_link", "di_clause_tag")


class StoreError(Exception):
    """화면에 그대로 보여 줄 오류."""


@dataclass
class DocMeta:
    """글에 없는 문서의 속성 — 올릴 때 사람이 정한다(원고에서는 머리말)."""
    filename: str = ""
    aliases: list[str] = field(default_factory=list)
    owner: str | None = None
    scopes: list[str] = field(default_factory=list)
    partial: bool = False


def text_hash(text: str) -> str:
    """글의 해시 — 빈칸은 뺀다(PDF 에서 뽑은 글은 줄이 넘어간 자리의 빈칸이 다를 수 있다)."""
    return hashlib.sha256("".join((text or "").split()).encode("utf-8")).hexdigest()


def _json(v) -> str | None:
    return json.dumps(v, ensure_ascii=False) if v else None


def _unjson(v, default):
    """`IS JSON` 제약이 걸린 열은 드라이버가 이미 푼 값(list · dict)으로 준다 — 글로 온 것(CLOB 을 LONG 으로 읽은 것)만 푼다."""
    if v is None:
        return default
    return json.loads(v) if isinstance(v, str) else v


def _cursor(conn):
    """CLOB 을 글자로 바로 읽는 커서 — 조문마다 LOB 을 따로 읽으러 가지 않는다."""
    cur = conn.cursor()
    cur.arraysize = 2000

    def handler(cursor, meta):
        if meta.type_code is oracledb.DB_TYPE_CLOB:
            return cursor.var(oracledb.DB_TYPE_LONG, arraysize=cursor.arraysize)
        return None

    cur.outputtypehandler = handler
    return cur


async def _rows(conn, sql: str, **binds) -> list[tuple]:
    with _cursor(conn) as cur:
        await cur.execute(sql, binds)
        return await cur.fetchall()


async def _many(conn, sql: str, rows: list[dict]) -> int:
    if not rows:
        return 0
    with conn.cursor() as cur:
        await cur.executemany(sql, rows)
        return cur.rowcount


async def _run(conn, sql: str, **binds) -> int:
    with conn.cursor() as cur:
        await cur.execute(sql, binds)
        return cur.rowcount


# ── 묶음과 사전 ──────────────────────────────────────────────────────────────
async def save_space(conn, key: str, prefix: str, label: str, cfg: dict, note: str | None = None) -> None:
    """묶음을 넣거나 고친다. `cfg` = 묶음 설정(`space.toml` 의 모양 — company · scope · disjoint · org · role · topic · approval)."""
    company = cfg.get("company", {})
    row = {"key": key, "prefix": prefix, "label": label, "ck": company.get("key"), "cl": company.get("label"),
           "lic": _json(company.get("licenses")), "appr": _json(cfg.get("approval")), "note": note}
    if not await _run(conn, "UPDATE di_space SET graph_prefix = :prefix, label = :label, company_key = :ck, company_label = :cl, "
                            "licenses = :lic, approvals = :appr, note = :note WHERE space_key = :key", **row):
        await _run(conn, "INSERT INTO di_space (space_key, graph_prefix, label, company_key, company_label, licenses, approvals, note) "
                         "VALUES (:key, :prefix, :label, :ck, :cl, :lic, :appr, :note)", **row)
    for table in ("di_scope", "di_scope_disjoint", "di_org", "di_topic"):
        await _run(conn, f"DELETE FROM {table} WHERE space_key = :key", key=key)
    await _many(conn, "INSERT INTO di_scope (space_key, scope_key, label, aliases, broader_key) VALUES (:s, :k, :label, :al, :b)",
                [{"s": key, "k": k, "label": r["label"], "al": _json(r.get("aliases")), "b": r.get("broader")} for k, r in cfg.get("scope", {}).items()])
    await _many(conn, "INSERT INTO di_scope_disjoint (space_key, scope_a, scope_b) VALUES (:s, :a, :b)",
                [{"s": key, "a": a, "b": b} for a, b in cfg.get("disjoint", [])])
    await _many(conn, "INSERT INTO di_org (space_key, org_key, org_kind, label, aliases, member_of) VALUES (:s, :k, :kind, :label, :al, :m)",
                [{"s": key, "k": k, "kind": kind, "label": r["label"], "al": _json(r.get("aliases")), "m": r.get("member_of")}
                 for kind, table in (("ORG", "org"), ("ROLE", "role")) for k, r in cfg.get(table, {}).items()])
    await _many(conn, "INSERT INTO di_topic (space_key, topic_key, label, broader_key) VALUES (:s, :k, :label, :b)",
                [{"s": key, "k": k, "label": r["label"], "b": r.get("broader")} for k, r in cfg.get("topic", {}).items()])


async def read_names(conn, key: str) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """표의 사전 → (역할, 범위)의 열쇠 → 글에서 찾을 이름들. `extract_space` 에 그대로 준다."""
    def names(rows):
        return {k: [label, *_unjson(al, [])] for k, label, al in rows}

    roles = await _rows(conn, "SELECT org_key, label, aliases FROM di_org WHERE space_key = :k AND org_kind = 'ROLE' ORDER BY org_key", k=key)
    scopes = await _rows(conn, "SELECT scope_key, label, aliases FROM di_scope WHERE space_key = :k ORDER BY scope_key", k=key)
    return names(roles), names(scopes)


async def drop_space(conn, key: str) -> bool:
    """묶음과 그 안의 문서 · 조문 · 뽑은 사실을 모두 지운다(그래프는 `di_graph.drop`). 있었으면 True."""
    # 딸린 줄이 많은 쪽부터 지운다 — 묶음 한 줄을 지워 연쇄로 지우면 조문의 정체성과 조문이 서로를 붙든다
    await _run(conn, "DELETE FROM di_scenario WHERE space_key = :k", k=key)
    await _run(conn, "DELETE FROM di_revision WHERE space_key = :k", k=key)
    await _run(conn, "DELETE FROM di_doc WHERE space_key = :k", k=key)
    await _run(conn, "DELETE FROM di_prov WHERE space_key = :k", k=key)
    return bool(await _run(conn, "DELETE FROM di_space WHERE space_key = :k", k=key))


# ── 문서와 조문 ──────────────────────────────────────────────────────────────
async def put_doc(conn, key: str, x: XDoc, meta: DocMeta | None = None, *, replace: bool = False) -> int:
    """문서 한 판과 그 조문을 넣는다 → doc_id. 같은 판이 있으면 `replace=True` 일 때만 지우고 다시 넣는다."""
    meta = meta or DocMeta()
    if not x.all_units:
        raise StoreError(f"{x.title or x.code} ({x.version}) 에서 조문을 하나도 읽지 못했습니다.")
    same = await _rows(conn, "SELECT version_label, title FROM di_doc WHERE space_key = :s AND doc_code = :c", s=key, c=x.code)
    if any(v == x.version for v, _ in same):
        if not replace:
            raise StoreError(f"이미 올라와 있는 판입니다: {x.title or x.code} ({x.version})")
        await _run(conn, "DELETE FROM di_doc WHERE space_key = :s AND doc_code = :c AND version_label = :v", s=key, c=x.code, v=x.version)
    first = not any(v != x.version for v, _ in same)            # 계열에 다른 판이 없다 — 자리가 곧 정체성이다
    units = x.all_units
    hashes = {u.addr: text_hash(u.text) for u in units}
    with conn.cursor() as cur:
        out = cur.var(int)
        await cur.execute(
            "INSERT INTO di_doc (space_key, doc_code, version_label, title, short_title, aliases, kind, internal, numbering, partial, owner_org, scopes, "
            "filename, pages, text_hash, aligned, notes) VALUES (:s, :c, :v, :title, :short, :al, :kind, :internal, :numbering, :partial, :owner, :scopes, "
            ":filename, :pages, :hash, :aligned, :notes) RETURNING doc_id INTO :out",
            {"s": key, "c": x.code, "v": x.version, "title": x.title, "short": x.short, "al": _json(meta.aliases), "kind": x.kind, "internal": int(x.internal),
             "numbering": x.numbering, "partial": int(meta.partial), "owner": meta.owner, "scopes": _json(meta.scopes), "filename": meta.filename or None,
             "pages": x.pages, "hash": hashlib.sha256("".join(hashes.values()).encode()).hexdigest(), "aligned": int(first), "notes": _json(x.notes), "out": out})
        doc_id = out.getvalue()[0]
    if first:
        have = {k for (k,) in await _rows(conn, "SELECT prov_key FROM di_prov WHERE space_key = :s AND doc_code = :c", s=key, c=x.code)}
        await _many(conn, "INSERT INTO di_prov (space_key, doc_code, prov_key, first_version) VALUES (:s, :c, :k, :v)",
                    [{"s": key, "c": x.code, "k": u.addr, "v": x.version} for u in units if u.addr not in have])
    await _many(conn,
                "INSERT INTO di_clause (doc_id, addr, seq, kind, num_label, marker, title, part, chapter, section, subsection, body, page_from, text_hash, tomb) "
                "VALUES (:d, :addr, :seq, :kind, :num, :marker, :title, :part, :chapter, :section, :subsection, :body, :page, :hash, :tomb)",
                [{"d": doc_id, "addr": u.addr, "seq": i, "kind": u.kind, "num": u.num, "marker": u.marker, "title": u.title, "part": u.part,
                  "chapter": u.chapter, "section": u.section, "subsection": u.subsection, "body": u.text, "page": u.page,
                  "hash": hashes[u.addr], "tomb": int(u.tomb)} for i, u in enumerate(units)])
    await _run(conn, "MERGE INTO di_clause c USING (SELECT clause_id, addr FROM di_clause WHERE doc_id = :d) p "
                     "ON (c.doc_id = :d AND INSTR(c.addr, '_') > 0 AND p.addr = SUBSTR(c.addr, 1, INSTR(c.addr, '_', -1) - 1)) "
                     "WHEN MATCHED THEN UPDATE SET c.parent_id = p.clause_id", d=doc_id)
    orphans = [u.addr for u in units if u.parent is not None and u.addr.rsplit("_", 1)[0] != u.parent.addr]
    if orphans:                                                  # 자리의 이름으로 윗단위를 찾지 못하는 것(같은 자리가 두 번 나와 「#2」 가 붙은 것의 아래)
        ids = dict(await _rows(conn, "SELECT addr, clause_id FROM di_clause WHERE doc_id = :d", d=doc_id))
        await _many(conn, "UPDATE di_clause SET parent_id = :p WHERE clause_id = :c",
                    [{"p": ids[x.by_addr[a].parent.addr], "c": ids[a]} for a in orphans])
    if first:
        await _run(conn, "UPDATE di_clause c SET prov_id = (SELECT p.prov_id FROM di_prov p WHERE p.space_key = :s AND p.doc_code = :c AND p.prov_key = c.addr) "
                         "WHERE doc_id = :d", s=key, c=x.code, d=doc_id)
    return doc_id


# ── 뽑은 사실 ────────────────────────────────────────────────────────────────
def sentence_of(text: str, start: int, end: int, limit: int = 1000) -> str:
    """인용이 든 문장 — 「다. 」 로 끊는다. 너무 길면 인용의 둘레만."""
    a = text.rfind("다. ", 0, start)
    a = 0 if a < 0 else a + 3
    b = text.find("다. ", end)
    b = len(text) if b < 0 else b + 2
    if b - a > limit:
        a = max(a, start - limit // 2)
        b = min(b, a + limit)
    return text[a:b].strip()


async def put_facts(conn, key: str, got: dict[tuple[str, str], Extraction], lib: Library) -> dict[str, int]:
    """묶음 전체의 규칙 층을 바꿔 넣는다 → 표마다 넣은 줄 수. `got` 은 그 묶음에 올라와 있는 문서 판 전부여야 한다."""
    docs = {(c, v): d for d, c, v in await _rows(conn, "SELECT doc_id, doc_code, version_label FROM di_doc WHERE space_key = :s", s=key)}
    if set(docs) != set(got):
        raise StoreError(f"뽑은 문서와 올라와 있는 문서가 다릅니다 — 표에만 있는 것 {sorted(set(docs) - set(got))}, 뽑은 것에만 있는 것 {sorted(set(got) - set(docs))}")
    ver_of = {d: k for k, d in docs.items()}
    clause = {(d, a): i for i, d, a in await _rows(
        conn, "SELECT c.clause_id, c.doc_id, c.addr FROM di_clause c JOIN di_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s", s=key)}
    in_space = "doc_id IN (SELECT doc_id FROM di_doc WHERE space_key = :s)"
    of_clause = f"clause_id IN (SELECT clause_id FROM di_clause WHERE {in_space})"
    n = dict.fromkeys(RELS, 0)

    def seen_from(code: str, version: str) -> int:
        """그 문서의, 글을 쓴 때의 판."""
        return docs[(code, lib.as_of(code, version).version)]

    # 인용
    await _run(conn, f"DELETE FROM di_link WHERE layer = 'RULE' AND active = 1 AND {in_space}", s=key)
    off = set(await _rows(conn, f"SELECT src_clause_id, rel_type, NVL(dst_clause_id, 0), NVL(dst_doc_code, '-'), cited_as FROM di_link "
                                f"WHERE layer = 'RULE' AND active = 0 AND {in_space}", s=key))
    rows = []
    for (code, version), ex in got.items():
        d = docs[(code, version)]
        for c in ex.cites:
            dst = clause[(docs[(c.doc, c.version or lib.as_of(c.doc, version).version)], c.dst)] if c.status == "ok" and c.dst is not None else None
            src = clause[(d, c.src)]
            if (src, c.rel, dst or 0, c.doc or "-", c.cited_as) in off:
                continue                                         # 사람이 뺀 것 — 다시 뽑아도 되살리지 않는다
            rows.append({"d": d, "src": src, "rel": c.rel, "st": c.status, "dc": c.doc, "dn": c.doc_name, "dst": dst, "ca": c.cited_as, "dv": c.version,
                         "a": c.start, "b": c.end, "why": c.why, "ev": sentence_of(ex.doc.by_addr[c.src].text, c.start, c.end)})
    n["di_link"] = await _many(
        conn, "INSERT INTO di_link (doc_id, src_clause_id, rel_type, status, dst_doc_code, dst_doc_name, dst_clause_id, cited_as, dst_version, "
              "span_start, span_end, why, evidence) VALUES (:d, :src, :rel, :st, :dc, :dn, :dst, :ca, :dv, :a, :b, :why, :ev)", rows)

    # 용어 — 정의한 자리와 이름이 같으면 같은 줄이다
    await _run(conn, f"DELETE FROM di_term_use WHERE layer = 'RULE' AND {of_clause}", s=key)
    await _run(conn, f"DELETE FROM di_term_rel WHERE layer = 'RULE' AND term_id IN (SELECT term_id FROM di_term WHERE {in_space})", s=key)
    old = {(d, c, label): (i, k) for i, d, c, label, k in
           await _rows(conn, f"SELECT term_id, doc_id, def_clause_id, label, term_key FROM di_term WHERE {in_space}", s=key)}
    used = {(d, k) for (d, _, _), (_, k) in old.items()}
    fresh, changed, keep = [], [], set()
    for k, ex in got.items():
        d = docs[k]
        for t in ex.defs:
            sig = (d, clause[(d, t.unit)], t.label)
            row = {"scope": t.scope, "how": t.how, "a": t.start, "b": t.end}
            if sig in old:
                keep.add(sig)
                changed.append(row | {"i": old[sig][0]})
            else:
                fresh.append(row | {"d": d, "key": _free(used, d, f"{t.unit}_w"), "label": t.label, "c": sig[1]})
    await _many(conn, "DELETE FROM di_term WHERE term_id = :i AND layer = 'RULE'", [{"i": i} for sig, (i, _) in old.items() if sig not in keep])
    await _many(conn, "UPDATE di_term SET valid_scope = :scope, how = :how, span_start = :a, span_end = :b WHERE term_id = :i AND layer = 'RULE'", changed)
    await _many(conn, "INSERT INTO di_term (doc_id, term_key, label, def_clause_id, valid_scope, how, span_start, span_end) "
                      "VALUES (:d, :key, :label, :c, :scope, :how, :a, :b)", fresh)
    n["di_term"] = len(fresh) + len(changed)
    addr_of = {i: a for (_, a), i in clause.items()}
    term = {(d, addr_of[c], label): i for i, d, c, label in
            await _rows(conn, f"SELECT term_id, doc_id, def_clause_id, label FROM di_term WHERE {in_space}", s=key)}
    rel, use = {}, {}
    for (code, version), ex in got.items():
        d = docs[(code, version)]
        here: dict[str, int] = {}
        for t in ex.defs:
            here.setdefault(t.label, term[(d, t.unit, t.label)])
        for t in ex.defs:
            me = term[(d, t.unit, t.label)]
            for (tc, label), home in zip(t.adopts, t.adopts_at, strict=True):
                rel[(me, "adoptsTerm", term[(seen_from(tc, version), home, label)])] = 1
            for label in t.using:
                rel[(me, "definedUsing", here[label])] = 1
        for x in ex.uses:
            td = d if x.doc == code else seen_from(x.doc, version)
            use[(clause[(d, x.unit)], term[(td, x.home, x.label)])] = (x.start, x.end, int(x.named))
    have = set(await _rows(conn, f"SELECT term_id, rel_type, to_term_id FROM di_term_rel WHERE term_id IN (SELECT term_id FROM di_term WHERE {in_space})", s=key))
    n["di_term_rel"] = await _many(conn, "INSERT INTO di_term_rel (term_id, rel_type, to_term_id) VALUES (:a, :r, :b)",
                                   [{"a": a, "r": r, "b": b} for a, r, b in rel if (a, r, b) not in have])
    have = set(await _rows(conn, f"SELECT clause_id, term_id FROM di_term_use WHERE {of_clause}", s=key))
    n["di_term_use"] = await _many(conn, "INSERT INTO di_term_use (clause_id, term_id, span_start, span_end, named) VALUES (:c, :t, :a, :b, :n)",
                                   [{"c": c, "t": t, "a": a, "b": b, "n": nm} for (c, t), (a, b, nm) in use.items() if (c, t) not in have])

    # 요건 — 적은 자리와 원문 표현이 같으면 같은 줄이다
    await _run(conn, f"DELETE FROM di_req_link WHERE layer = 'RULE' AND active = 1 AND req_id IN (SELECT req_id FROM di_req WHERE {in_space})", s=key)
    old = {(c, a, text): (i, d, k) for i, d, c, a, text, k in
           await _rows(conn, f"SELECT req_id, doc_id, clause_id, span_start, text, req_key FROM di_req WHERE span_start IS NOT NULL AND {in_space}", s=key)}
    used = set(await _rows(conn, f"SELECT doc_id, req_key FROM di_req WHERE {in_space}", s=key))
    fresh, changed, keep = [], [], set()
    for k, ex in got.items():
        d = docs[k]
        for q in ex.reqs:
            sig = (clause[(d, q.unit)], q.start, q.text)
            row = {"kind": q.kind, "dir": q.direction, "v": q.value, "u": q.unit_of, "b": q.end, "im": int(q.implicit)}
            if sig in old:
                keep.add(sig)
                changed.append(row | {"i": old[sig][0]})
            else:
                fresh.append(row | {"d": d, "c": sig[0], "key": _free(used, d, f"{q.unit}_q"), "text": q.text, "a": q.start})
    await _many(conn, "DELETE FROM di_req WHERE req_id = :i AND layer = 'RULE' AND active = 1", [{"i": v[0]} for sig, v in old.items() if sig not in keep])
    await _many(conn, "UPDATE di_req SET kind = :kind, direction = :dir, value = :v, unit_of = :u, span_end = :b, implicit = :im "
                      "WHERE req_id = :i AND layer = 'RULE'", changed)
    await _many(conn, "INSERT INTO di_req (doc_id, clause_id, req_key, kind, direction, value, unit_of, text, span_start, span_end, implicit) "
                      "VALUES (:d, :c, :key, :kind, :dir, :v, :u, :text, :a, :b, :im)", fresh)
    n["di_req"] = len(fresh) + len(changed)
    req = {(d, addr_of[c], a): i for i, d, c, a in
           await _rows(conn, f"SELECT req_id, doc_id, clause_id, span_start FROM di_req WHERE span_start IS NOT NULL AND {in_space}", s=key)}
    have = set(await _rows(conn, f"SELECT req_id, to_req_id FROM di_req_link WHERE rel_type = 'implements' AND req_id IN (SELECT req_id FROM di_req WHERE {in_space})", s=key))
    pairs = {(req[(docs[(code, version)], q.unit, q.start)], req[(seen_from(tc, version), ta, ts)])
             for (code, version), ex in got.items() for q in ex.reqs for tc, ta, ts in q.implements}
    n["di_req_link"] = await _many(conn, "INSERT INTO di_req_link (req_id, to_req_id, why) VALUES (:a, :b, :why)",
                                   [{"a": a, "b": b, "why": "인용한 조문의 같은 종류 · 단위의 요건"} for a, b in sorted(pairs - have)])

    # 역할 · 범위의 후보
    await _run(conn, f"DELETE FROM di_clause_tag WHERE layer = 'RULE' AND confirmed = 0 AND {of_clause}", s=key)
    have = set(await _rows(conn, f"SELECT clause_id, tag_kind, tag_key FROM di_clause_tag WHERE {of_clause}", s=key))
    rows = [{"c": clause[(docs[k], m.unit)], "k": m.kind.upper(), "key": m.key, "t": m.text, "a": m.start, "b": m.end, "sub": int(m.subject)}
            for k, ex in got.items() for m in ex.mentions]
    n["di_clause_tag"] = await _many(
        conn, "INSERT INTO di_clause_tag (clause_id, tag_kind, tag_key, text, span_start, span_end, is_subject) VALUES (:c, :k, :key, :t, :a, :b, :sub)",
        [r for r in rows if (r["c"], r["k"], r["key"]) not in have])
    await _many(conn, "UPDATE di_doc SET status = 'EXTRACTED' WHERE doc_id = :d", [{"d": d} for d in ver_of])
    await _run(conn, "UPDATE di_space SET graph_status = 'STALE' WHERE space_key = :s AND graph_status = 'READY'", s=key)
    return n


def _free(used: set[tuple[int, str]], doc_id: int, head: str) -> str:
    """그 문서에서 아직 안 쓴 임시 이름 — `<자리>_w1`, `<자리>_w2` …"""
    i = 1
    while (doc_id, f"{head}{i}") in used:
        i += 1
    used.add((doc_id, f"{head}{i}"))
    return f"{head}{i}"


# ── 읽기 ─────────────────────────────────────────────────────────────────────
async def read_docs(conn, key: str) -> list[XDoc]:
    """표의 문서와 조문 → `di_split` 이 내는 것과 같은 나무(판마다)."""
    docs: dict[int, XDoc] = {}
    for d, code, version, title, short, kind, numbering, pages, notes in await _rows(
            conn, "SELECT doc_id, doc_code, version_label, title, short_title, kind, numbering, pages, notes FROM di_doc "
                  "WHERE space_key = :s ORDER BY doc_code, version_label", s=key):
        docs[d] = XDoc(code=code, title=title, short=short or "", kind=kind, version=version, numbering=numbering, pages=pages or 0,
                       notes=_unjson(notes, []))
    units: dict[int, XUnit] = {}
    for d, i, parent, addr, kind, num, marker, title, part, chapter, section, subsection, body, page, tomb in await _rows(
            conn, "SELECT c.doc_id, c.clause_id, c.parent_id, c.addr, c.kind, c.num_label, c.marker, c.title, c.part, c.chapter, c.section, c.subsection, "
                  "c.body, c.page_from, c.tomb FROM di_clause c JOIN di_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s ORDER BY c.doc_id, c.seq", s=key):
        up = units[parent] if parent is not None else None      # 윗단위가 늘 먼저 온다(문서의 차례)
        u = XUnit(seg=addr[len(up.addr) + 1:] if up is not None and addr.startswith(up.addr + "_") else addr, addr=addr, kind=kind, num=num or "",
                  marker=marker or "", title=title or "", parent=up, page=page or 0, text=body or "", part=part or "", chapter=chapter or "",
                  section=section or "", subsection=subsection or "", tomb=bool(tomb))
        units[i] = u
        (up.children if up is not None else docs[d].tops).append(u)
        docs[d].by_addr[addr] = u
    return list(docs.values())


async def read_space(conn, key: str) -> dict[tuple[str, str], Extraction]:
    """표의 규칙 층(사람이 뺀 것은 빼고) → 뽑은 것과 같은 모양."""
    out = {(x.code, x.version): Extraction(x) for x in await read_docs(conn, key)}
    sel = "JOIN di_doc d ON d.doc_id = c.doc_id AND d.space_key = :s"
    for code, version, src, dc, dn, dst, rel, ca, a, b, st, why, dv in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, l.dst_doc_code, l.dst_doc_name, t.addr, l.rel_type, l.cited_as, l.span_start, l.span_end, "
                  f"l.status, l.why, l.dst_version FROM di_link l JOIN di_clause c ON c.clause_id = l.src_clause_id {sel} "
                  "LEFT JOIN di_clause t ON t.clause_id = l.dst_clause_id WHERE l.layer = 'RULE' AND l.active = 1 ORDER BY l.link_id", s=key):
        out[(code, version)].cites.append(Cite(src, dc, dn or "", dst, rel, ca, a, b, st, why or "", dv or ""))
    rels: dict[int, dict[str, list]] = {}
    for i, rel, code, label, home in await _rows(
            conn, "SELECT r.term_id, r.rel_type, d.doc_code, t.label, c.addr FROM di_term_rel r JOIN di_term t ON t.term_id = r.to_term_id "
                  f"JOIN di_clause c ON c.clause_id = t.def_clause_id {sel} WHERE r.layer = 'RULE' ORDER BY r.term_id, t.term_id", s=key):
        rels.setdefault(i, {}).setdefault(rel, []).append(((code, label), home))
    for i, code, version, label, unit, scope, how, a, b in await _rows(
            conn, "SELECT t.term_id, d.doc_code, d.version_label, t.label, c.addr, t.valid_scope, t.how, t.span_start, t.span_end "
                  f"FROM di_term t JOIN di_clause c ON c.clause_id = t.def_clause_id {sel} WHERE t.layer = 'RULE' ORDER BY t.term_id", s=key):
        r = rels.get(i, {})
        out[(code, version)].defs.append(TermDef(
            code, label, unit, scope, how, a, b, tuple(x for x, _ in r.get("adoptsTerm", [])), tuple(h for _, h in r.get("adoptsTerm", [])),
            tuple(x[1] for x, _ in r.get("definedUsing", []))))
    for code, version, unit, tdoc, label, a, b, named, home in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, td.doc_code, t.label, u.span_start, u.span_end, u.named, tc.addr "
                  f"FROM di_term_use u JOIN di_clause c ON c.clause_id = u.clause_id {sel} JOIN di_term t ON t.term_id = u.term_id "
                  "JOIN di_doc td ON td.doc_id = t.doc_id JOIN di_clause tc ON tc.clause_id = t.def_clause_id WHERE u.layer = 'RULE' "
                  "ORDER BY c.doc_id, c.seq, u.span_start", s=key):
        out[(code, version)].uses.append(TermUse(unit, tdoc, label, a, b, bool(named), home))
    impl: dict[int, list[tuple[str, str, int]]] = {}
    for i, code, unit, a in await _rows(
            conn, "SELECT r.req_id, d.doc_code, c.addr, q.span_start FROM di_req_link r JOIN di_req q ON q.req_id = r.to_req_id "
                  f"JOIN di_clause c ON c.clause_id = q.clause_id {sel} WHERE r.layer = 'RULE' AND r.active = 1 ORDER BY r.req_id, q.req_id", s=key):
        impl.setdefault(i, []).append((code, unit, a))
    for i, code, version, unit, kind, direction, value, unit_of, text, a, b, im in await _rows(
            conn, "SELECT q.req_id, d.doc_code, d.version_label, c.addr, q.kind, q.direction, q.value, q.unit_of, q.text, q.span_start, q.span_end, q.implicit "
                  f"FROM di_req q JOIN di_clause c ON c.clause_id = q.clause_id {sel} WHERE q.layer = 'RULE' AND q.active = 1 ORDER BY c.doc_id, c.seq, q.span_start", s=key):
        out[(code, version)].reqs.append(Req(code, unit, kind, direction, value, unit_of, text, a, b, bool(im), tuple(impl.get(i, []))))
    for code, version, unit, kind, k, text, a, b, sub in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, g.tag_kind, g.tag_key, g.text, g.span_start, g.span_end, g.is_subject "
                  f"FROM di_clause_tag g JOIN di_clause c ON c.clause_id = g.clause_id {sel} WHERE g.layer = 'RULE' ORDER BY c.doc_id, c.seq, g.span_start", s=key):
        out[(code, version)].mentions.append(Mention(unit, kind.lower(), k, text, a, b, bool(sub)))
    return out


async def counts(conn, key: str) -> dict[str, int]:
    """묶음에 든 줄 수 — 표마다."""
    by_clause = "clause_id IN (SELECT c.clause_id FROM di_clause c JOIN di_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s)"
    by_doc = "doc_id IN (SELECT doc_id FROM di_doc WHERE space_key = :s)"
    where = {"di_doc": "space_key = :s", "di_prov": "space_key = :s", "di_clause": by_doc, "di_link": by_doc, "di_term": by_doc,
             "di_term_rel": f"term_id IN (SELECT term_id FROM di_term WHERE {by_doc})", "di_term_use": by_clause, "di_req": by_doc,
             "di_req_link": f"req_id IN (SELECT req_id FROM di_req WHERE {by_doc})", "di_clause_tag": by_clause}
    return {t: (await _rows(conn, f"SELECT COUNT(*) FROM {t} WHERE {w}", s=key))[0][0] for t, w in where.items()}


# ── 견주기 ───────────────────────────────────────────────────────────────────
def differences(a: dict[tuple[str, str], Extraction], b: dict[tuple[str, str], Extraction]) -> list[str]:
    """뽑은 것 둘이 다른 곳(없으면 빈 목록) — 넣은 것과 표에서 다시 읽은 것을 견줄 때 쓴다. 줄의 차례는 보지 않는다."""
    out: list[str] = []
    if set(a) != set(b):
        out.append(f"문서 판이 다르다: {sorted(set(a) ^ set(b))}")

    def unit(u: XUnit) -> tuple:
        return (u.addr, u.seg, u.kind, u.num, u.marker, u.title, u.page, u.text, u.part, u.chapter, u.section, u.subsection, u.tomb,
                u.parent.addr if u.parent else None, tuple(c.addr for c in u.children))

    def plain(d: TermDef) -> tuple:
        return (d.doc, d.label, d.unit, d.scope, d.how, d.start, d.end, tuple(sorted(zip(d.adopts, d.adopts_at, strict=True))), tuple(sorted(d.using)))

    for k in sorted(set(a) & set(b)):
        x, y = a[k], b[k]
        views = {"문서": lambda e: [(e.doc.title, e.doc.short, e.doc.kind, e.doc.numbering, e.doc.pages, tuple(e.doc.notes))],
                 "조문": lambda e: [unit(u) for u in e.doc.all_units], "인용": lambda e: e.cites, "용어": lambda e: [plain(d) for d in e.defs],
                 "쓰임": lambda e: e.uses, "요건": lambda e: e.reqs, "역할과 범위": lambda e: e.mentions}
        for name, view in views.items():
            p, q = sorted(view(x), key=repr), sorted(view(y), key=repr)
            if p != q:
                first = next((f"{i} ≠ {j}" for i, j in zip(p, q, strict=False) if i != j), "")
                out.append(f"{k[0]}@{k[1]} {name}: {len(p)}줄 대 {len(q)}줄 {first}"[:600])
    return out
