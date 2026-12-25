"""문서 변경 영향도 분석 — 추출한 것과 개정판 비교의 결과를 테이블(`DIA_*`)에 저장하고 다시 읽는다. 설계 `docs/design/10` 6.2, 테이블의 정의는
`sql/setup/63_doc_impact_tables.sql`.

테이블이 정본이다: 올린 문서의 조문과 추출한 사실은 여기 있고, RDF 그래프는 여기서 만든다(`app/di_graph.py`).

  save_space   문서 세트와 사전(범위 · 부서와 역할 · 주제)을 넣는다 — 있으면 고친다
  put_doc      문서 한 버전과 그 조문을 넣는다(`di_split` 의 트리)
  put_facts    문서 세트 전체의 규칙 층을 바꿔 넣는다(`di_extract.extract_space` 의 결과) — LLM 과 사람이 넣은 것은 그대로 둔다
  put_diffs    조문 ID 와 변경 이벤트를 저장한다(`di_diff.diff_space` 의 결과). 여기까지 해야 그래프에 넣을 수 있다(DIA_DOC.aligned = 1)
  put_llm      LLM 이 읽은 것(`di_llm.read_space` 의 결과)으로 LLM 층을 바꿔 넣는다 — 앞의 LLM 층을 걷어 내고 규칙 층을 되살린 다음 얹는다
  read_space · read_diffs   테이블에서 읽어 추출 · 비교한 것과 같은 모양으로 돌려준다 — `differences` · `diff_differences` 가 둘을 비교한다
  read_snapshot   모든 층(규칙 · LLM · 사람)을 그래프로 바꿀 재료(`di_mapping.Snapshot`)로 읽는다. 규칙 층만 있으면 추출한 것에서 바로 만든 것과 같다
  claim_graph · save_graph · fail_graph · clear_graph   그래프의 상태와, 그래프에서 읽은 한 단계 관계(DIA_EDGE)를 적는다 — 부르는 쪽은 `di_sync`
  drop_space   문서 세트를 지운다

규칙:
  · **커밋은 부르는 쪽이 한다** — 문서 여럿을 넣고, 추출한 사실과 비교 결과까지 넣는 것이 한 트랜잭션이다(반만 들어간 문서 세트가 남지 않게).
  · 인용 · 따르는 용어 · 요건 잇기는 다른 문서의 버전을 가리키므로, 문서를 하나라도 넣거나 바꾸면 **문서 세트 전체를 다시 추출해** `put_facts` 하고,
    다시 비교해 `put_diffs` 한다. 조문 ID 는 첫 버전부터 이어 정하는 것이라 일부만 고쳐 넣지 않는다.
  · 다시 추출하거나 비교해도 남는 것: LLM · 사람이 넣은 줄(layer), 사람이 뺀 줄(active = 0 — 같은 것을 다시 넣지 않는다), 확정한 역할 · 범위 ·
    주제(confirmed = 1), 사람이 넣은 개정의 이름과 시행일, LLM · 사람이 고친 변경 이벤트(이름이 같은 규칙 이벤트를 넣지 않는다).
    용어와 요건은 자리와 글이 같으면 같은 줄로 보고 번호(term_id · req_id)를 지킨다 — 거기 달린 LLM 층의 줄이 함께 지워지지 않게.
  · 넣고 고치는 함수는 문서 세트의 줄(DIA_SPACE)을 먼저 잠근다(`touch`) — 그래프를 만드는 쪽이 끝낼 때 같은 줄을 잠그고 테이블을 다시 읽으므로,
    만드는 사이에 테이블이 바뀌었으면 「최신」 이라고 적히지 않는다.
  · 문서 버전을 지우면 그 조문에 달린 것과 그 버전의 개정이 모두 지워진다(LLM · 사람이 넣은 것까지). 같은 버전을 다시 올리는 것(`replace=True`)도 그렇다.
    그 뒤 버전의 개정은 남고(이름 · 시행일 · 시나리오), 변경 이벤트는 다시 비교할 때 새로 만든다.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace

import oracledb

from app import di_mapping as M
from app.di_cite import Cite, Library
from app.di_diff import Change, VersionDiff
from app.di_extract import Extraction
from app.di_llm import Reading, ReqAt, req_name
from app.di_reqs import Req
from app.di_split import XDoc, XUnit
from app.di_terms import Mention, TermDef, TermUse

RELS = ("dia_link", "dia_term", "dia_term_rel", "dia_term_use", "dia_req", "dia_req_link", "dia_clause_tag")
NOTE_MAX = 1000              # DIA_CHANGE.note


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
    """글의 해시 — 빈칸은 뺀다(PDF 에서 추출한 글은 줄이 넘어간 자리의 빈칸이 다를 수 있다)."""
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


# ── 문서 세트와 사전 ──────────────────────────────────────────────────────────────
async def touch(conn, key: str) -> None:
    """문서 세트의 줄을 잠그고, 그래프가 최신이었으면 낡았다고 적는다. 테이블을 고치는 쪽은 고치기 전에 부른다."""
    if not await _run(conn, "UPDATE dia_space SET graph_status = DECODE(graph_status, 'READY', 'STALE', graph_status) WHERE space_key = :s", s=key):
        raise StoreError(f"문서 세트를 찾을 수 없습니다: {key}")


async def save_space(conn, key: str, prefix: str, label: str, cfg: dict, note: str | None = None) -> None:
    """문서 세트를 넣거나 고친다. `cfg` = 문서 세트의 설정(`space.toml` 의 모양 — company · scope · disjoint · org · role · topic · approval)."""
    company = cfg.get("company", {})
    row = {"key": key, "prefix": prefix, "label": label, "ck": company.get("key"), "cl": company.get("label"),
           "lic": _json(company.get("licenses")), "appr": _json(cfg.get("approval")), "note": note}
    if not await _run(conn, "UPDATE dia_space SET graph_prefix = :prefix, label = :label, company_key = :ck, company_label = :cl, licenses = :lic, "
                            "approvals = :appr, note = :note, graph_status = DECODE(graph_status, 'READY', 'STALE', graph_status) WHERE space_key = :key", **row):
        await _run(conn, "INSERT INTO dia_space (space_key, graph_prefix, label, company_key, company_label, licenses, approvals, note) "
                         "VALUES (:key, :prefix, :label, :ck, :cl, :lic, :appr, :note)", **row)
    for table in ("dia_scope", "dia_scope_disjoint", "dia_org", "dia_topic"):
        await _run(conn, f"DELETE FROM {table} WHERE space_key = :key", key=key)
    await _many(conn, "INSERT INTO dia_scope (space_key, scope_key, label, aliases, broader_key) VALUES (:s, :k, :label, :al, :b)",
                [{"s": key, "k": k, "label": r["label"], "al": _json(r.get("aliases")), "b": r.get("broader")} for k, r in cfg.get("scope", {}).items()])
    await _many(conn, "INSERT INTO dia_scope_disjoint (space_key, scope_a, scope_b) VALUES (:s, :a, :b)",
                [{"s": key, "a": a, "b": b} for a, b in cfg.get("disjoint", [])])
    await _many(conn, "INSERT INTO dia_org (space_key, org_key, org_kind, label, aliases, member_of) VALUES (:s, :k, :kind, :label, :al, :m)",
                [{"s": key, "k": k, "kind": kind, "label": r["label"], "al": _json(r.get("aliases")), "m": r.get("member_of")}
                 for kind, table in (("ORG", "org"), ("ROLE", "role")) for k, r in cfg.get(table, {}).items()])
    await _many(conn, "INSERT INTO dia_topic (space_key, topic_key, label, broader_key) VALUES (:s, :k, :label, :b)",
                [{"s": key, "k": k, "label": r["label"], "b": r.get("broader")} for k, r in cfg.get("topic", {}).items()])


async def read_cfg(conn, key: str) -> dict:
    """테이블의 사전 → 문서 세트의 설정(`space.toml` 의 모양)."""
    space = await _rows(conn, "SELECT company_key, company_label, licenses, approvals FROM dia_space WHERE space_key = :k", k=key)
    if not space:
        raise StoreError(f"문서 세트를 찾을 수 없습니다: {key}")
    ck, cl, lic, appr = space[0]

    async def table(sql: str, second: str | None = None) -> dict[str, dict]:
        return {k: {"label": label} | ({second: up} if second and up else {}) | ({"aliases": _unjson(al, [])} if al else {})
                for k, label, up, al in await _rows(conn, sql, k=key)}

    return {"company": {k: v for k, v in (("key", ck), ("label", cl), ("licenses", _unjson(lic, []))) if v},
            "scope": await table("SELECT scope_key, label, broader_key, aliases FROM dia_scope WHERE space_key = :k ORDER BY scope_key", "broader"),
            "disjoint": [list(r) for r in await _rows(conn, "SELECT scope_a, scope_b FROM dia_scope_disjoint WHERE space_key = :k ORDER BY 1, 2", k=key)],
            "org": await table("SELECT org_key, label, member_of, aliases FROM dia_org WHERE space_key = :k AND org_kind = 'ORG' ORDER BY org_key"),
            "role": await table("SELECT org_key, label, member_of, aliases FROM dia_org WHERE space_key = :k AND org_kind = 'ROLE' ORDER BY org_key", "member_of"),
            "topic": await table("SELECT topic_key, label, broader_key, NULL FROM dia_topic WHERE space_key = :k ORDER BY topic_key", "broader"),
            "approval": _unjson(appr, {})}


async def read_names(conn, key: str) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
    """테이블의 사전 → (역할, 범위)의 열쇠 → 글에서 찾을 이름들. `extract_space` 에 그대로 준다."""
    def names(rows):
        return {k: [label, *_unjson(al, [])] for k, label, al in rows}

    roles = await _rows(conn, "SELECT org_key, label, aliases FROM dia_org WHERE space_key = :k AND org_kind = 'ROLE' ORDER BY org_key", k=key)
    scopes = await _rows(conn, "SELECT scope_key, label, aliases FROM dia_scope WHERE space_key = :k ORDER BY scope_key", k=key)
    return names(roles), names(scopes)


async def drop_space(conn, key: str) -> bool:
    """문서 세트를 딸린 것까지 모두 지운다 — 문서 · 조문 · 추출한 사실, 예시 질문과 정답표, 실행 이력(그래프는 `di_graph.drop`). 있었으면 True."""
    # 딸린 줄이 많은 쪽부터 지운다 — 문서 세트 한 줄을 지워 연쇄로 지우면 조문 ID 와 조문이 서로를 붙든다
    await _run(conn, "DELETE FROM dia_scenario WHERE space_key = :k", k=key)
    await _drop_docs(conn, key)
    return bool(await _run(conn, "DELETE FROM dia_space WHERE space_key = :k", k=key))


async def clear_docs(conn, key: str) -> dict[tuple[str, str], int]:
    """문서를 통째로 다시 넣기 전에 — 문서 · 조문 · 추출한 사실만 지운다 → 버전마다 연결돼 있던 ② Vector Search 의 문서(다시 넣은 뒤 `di_vector.link` 로 잇는다).

    문서 세트의 줄은 남긴다: 지우면 예시 질문, 정답표, 실행 이력(고정한 것까지)이 함께 사라진다."""
    await touch(conn, key)
    links = {(c, v): int(i) for c, v, i in await _rows(conn, "SELECT doc_code, version_label, vec_doc_id FROM dia_doc WHERE space_key = :k AND vec_doc_id IS NOT NULL", k=key)}
    await _drop_docs(conn, key)
    await _run(conn, "UPDATE dia_space SET llm_extract = 0 WHERE space_key = :k", k=key)
    return links


async def _drop_docs(conn, key: str) -> None:
    for table in ("dia_revision", "dia_doc", "dia_prov"):
        await _run(conn, f"DELETE FROM {table} WHERE space_key = :k", k=key)


# ── 문서와 조문 ──────────────────────────────────────────────────────────────
async def put_doc(conn, key: str, x: XDoc, meta: DocMeta | None = None, *, replace: bool = False) -> int:
    """문서 한 버전과 그 조문을 넣는다 → doc_id. 같은 버전이 있으면 `replace=True` 일 때만 지우고 다시 넣는다(② Vector Search 의 문서와의 연결은 이어 간다). 조문 ID 는 `put_diffs` 가 정한다."""
    meta = meta or DocMeta()
    if not x.all_units:
        raise StoreError(f"{x.title or x.code} ({x.version}) 에서 조문을 하나도 읽지 못했습니다.")
    await touch(conn, key)
    vec_doc_id = None
    if was := await _rows(conn, "SELECT doc_id, vec_doc_id FROM dia_doc WHERE space_key = :s AND doc_code = :c AND version_label = :v", s=key, c=x.code, v=x.version):
        if not replace:
            raise StoreError(f"이미 올라와 있는 버전입니다: {x.title or x.code} ({x.version})")
        vec_doc_id = was[0][1]                                    # 끊으면 ② 에 주인 없는 문서가 남는다. 글이 바뀌었으면 scripts/di_vector.py --replace 로 다시 올린다
        await _run(conn, "DELETE FROM dia_doc WHERE space_key = :s AND doc_code = :c AND version_label = :v", s=key, c=x.code, v=x.version)
    units = x.all_units
    hashes = {u.addr: text_hash(u.text) for u in units}
    with conn.cursor() as cur:
        out = cur.var(int)
        await cur.execute(
            "INSERT INTO dia_doc (space_key, doc_code, version_label, title, short_title, aliases, kind, internal, numbering, partial, owner_org, scopes, "
            "filename, pages, text_hash, notes, vec_doc_id) VALUES (:s, :c, :v, :title, :short, :al, :kind, :internal, :numbering, :partial, :owner, :scopes, "
            ":filename, :pages, :hash, :notes, :vec) RETURNING doc_id INTO :out",
            {"s": key, "c": x.code, "v": x.version, "title": x.title, "short": x.short, "al": _json(meta.aliases), "kind": x.kind, "internal": int(x.internal),
             "numbering": x.numbering, "partial": int(meta.partial), "owner": meta.owner, "scopes": _json(meta.scopes), "filename": meta.filename or None,
             "pages": x.pages, "hash": hashlib.sha256("".join(hashes.values()).encode()).hexdigest(), "notes": _json(x.notes), "vec": vec_doc_id, "out": out})
        doc_id = out.getvalue()[0]
    await _many(conn,
                "INSERT INTO dia_clause (doc_id, addr, seq, kind, num_label, marker, title, part, chapter, section, subsection, body, page_from, text_hash, tomb) "
                "VALUES (:d, :addr, :seq, :kind, :num, :marker, :title, :part, :chapter, :section, :subsection, :body, :page, :hash, :tomb)",
                [{"d": doc_id, "addr": u.addr, "seq": i, "kind": u.kind, "num": u.num, "marker": u.marker, "title": u.title, "part": u.part,
                  "chapter": u.chapter, "section": u.section, "subsection": u.subsection, "body": u.text, "page": u.page,
                  "hash": hashes[u.addr], "tomb": int(u.tomb)} for i, u in enumerate(units)])
    await _run(conn, "MERGE INTO dia_clause c USING (SELECT clause_id, addr FROM dia_clause WHERE doc_id = :d) p "
                     "ON (c.doc_id = :d AND INSTR(c.addr, '_') > 0 AND p.addr = SUBSTR(c.addr, 1, INSTR(c.addr, '_', -1) - 1)) "
                     "WHEN MATCHED THEN UPDATE SET c.parent_id = p.clause_id", d=doc_id)
    orphans = [u.addr for u in units if u.parent is not None and u.addr.rsplit("_", 1)[0] != u.parent.addr]
    if orphans:                                                  # 자리의 이름으로 윗단위를 찾지 못하는 것(같은 자리가 두 번 나와 「#2」 가 붙은 것의 아래)
        ids = dict(await _rows(conn, "SELECT addr, clause_id FROM dia_clause WHERE doc_id = :d", d=doc_id))
        await _many(conn, "UPDATE dia_clause SET parent_id = :p WHERE clause_id = :c",
                    [{"p": ids[x.by_addr[a].parent.addr], "c": ids[a]} for a in orphans])
    return doc_id


# ── 추출한 사실 ────────────────────────────────────────────────────────────────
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
    """문서 세트 전체의 규칙 층을 바꿔 넣는다 → 테이블마다 넣은 줄 수. `got` 은 거기 올라와 있는 문서 버전 전부여야 한다."""
    await touch(conn, key)
    docs = {(c, v): d for d, c, v in await _rows(conn, "SELECT doc_id, doc_code, version_label FROM dia_doc WHERE space_key = :s", s=key)}
    if set(docs) != set(got):
        raise StoreError(f"추출한 문서와 올라와 있는 문서가 다릅니다 — 테이블에만 있는 것 {sorted(set(docs) - set(got))}, 추출한 것에만 있는 것 {sorted(set(got) - set(docs))}")
    clause = {(d, a): i for i, d, a in await _rows(
        conn, "SELECT c.clause_id, c.doc_id, c.addr FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s", s=key)}
    in_space = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"
    of_clause = f"clause_id IN (SELECT clause_id FROM dia_clause WHERE {in_space})"
    n = dict.fromkeys(RELS, 0)

    def seen_from(code: str, version: str) -> int:
        """그 문서의, 글을 쓴 때의 버전."""
        return docs[(code, lib.as_of(code, version).version)]

    # 인용
    await _run(conn, f"DELETE FROM dia_link WHERE layer = 'RULE' AND active = 1 AND {in_space}", s=key)
    off = set(await _rows(conn, f"SELECT src_clause_id, rel_type, NVL(dst_clause_id, 0), NVL(dst_doc_code, '-'), cited_as FROM dia_link "
                                f"WHERE layer = 'RULE' AND active = 0 AND {in_space}", s=key))
    rows = []
    for (code, version), ex in got.items():
        d = docs[(code, version)]
        for c in ex.cites:
            dst = clause[(docs[(c.doc, c.version or lib.as_of(c.doc, version).version)], c.dst)] if c.status == "ok" and c.dst is not None else None
            src = clause[(d, c.src)]
            if (src, c.rel, dst or 0, c.doc or "-", c.cited_as) in off:
                continue                                         # 사람이 뺀 것 — 다시 추출해도 되살리지 않는다
            rows.append({"d": d, "src": src, "rel": c.rel, "st": c.status, "dc": c.doc, "dn": c.doc_name, "dst": dst, "ca": c.cited_as, "dv": c.version,
                         "a": c.start, "b": c.end, "why": c.why, "ev": sentence_of(ex.doc.by_addr[c.src].text, c.start, c.end)})
    n["dia_link"] = await _many(
        conn, "INSERT INTO dia_link (doc_id, src_clause_id, rel_type, status, dst_doc_code, dst_doc_name, dst_clause_id, cited_as, dst_version, "
              "span_start, span_end, why, evidence) VALUES (:d, :src, :rel, :st, :dc, :dn, :dst, :ca, :dv, :a, :b, :why, :ev)", rows)

    # 용어 — 정의한 자리와 이름이 같으면 같은 줄이다
    await _run(conn, f"DELETE FROM dia_term_use WHERE layer = 'RULE' AND {of_clause}", s=key)
    await _run(conn, f"DELETE FROM dia_term_rel WHERE layer = 'RULE' AND term_id IN (SELECT term_id FROM dia_term WHERE {in_space})", s=key)
    old = {(d, c, label): (i, k) for i, d, c, label, k in
           await _rows(conn, f"SELECT term_id, doc_id, def_clause_id, label, term_key FROM dia_term WHERE {in_space}", s=key)}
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
    await _many(conn, "DELETE FROM dia_term WHERE term_id = :i AND layer = 'RULE'", [{"i": i} for sig, (i, _) in old.items() if sig not in keep])
    await _many(conn, "UPDATE dia_term SET valid_scope = :scope, how = :how, span_start = :a, span_end = :b WHERE term_id = :i AND layer = 'RULE'", changed)
    await _many(conn, "INSERT INTO dia_term (doc_id, term_key, label, def_clause_id, valid_scope, how, span_start, span_end) "
                      "VALUES (:d, :key, :label, :c, :scope, :how, :a, :b)", fresh)
    n["dia_term"] = len(fresh) + len(changed)
    addr_of = {i: a for (_, a), i in clause.items()}
    term = {(d, addr_of[c], label): i for i, d, c, label in
            await _rows(conn, f"SELECT term_id, doc_id, def_clause_id, label FROM dia_term WHERE {in_space}", s=key)}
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
    have = set(await _rows(conn, f"SELECT term_id, rel_type, to_term_id FROM dia_term_rel WHERE term_id IN (SELECT term_id FROM dia_term WHERE {in_space})", s=key))
    n["dia_term_rel"] = await _many(conn, "INSERT INTO dia_term_rel (term_id, rel_type, to_term_id) VALUES (:a, :r, :b)",
                                   [{"a": a, "r": r, "b": b} for a, r, b in rel if (a, r, b) not in have])
    have = set(await _rows(conn, f"SELECT clause_id, term_id FROM dia_term_use WHERE {of_clause}", s=key))
    n["dia_term_use"] = await _many(conn, "INSERT INTO dia_term_use (clause_id, term_id, span_start, span_end, named) VALUES (:c, :t, :a, :b, :n)",
                                   [{"c": c, "t": t, "a": a, "b": b, "n": nm} for (c, t), (a, b, nm) in use.items() if (c, t) not in have])

    # 요건 — 적은 자리와 원문 표현이 같으면 같은 줄이다
    await _run(conn, f"DELETE FROM dia_req_link WHERE layer = 'RULE' AND active = 1 AND req_id IN (SELECT req_id FROM dia_req WHERE {in_space})", s=key)
    old = {(c, a, text): (i, d, k) for i, d, c, a, text, k in
           await _rows(conn, f"SELECT req_id, doc_id, clause_id, span_start, text, req_key FROM dia_req WHERE span_start IS NOT NULL AND {in_space}", s=key)}
    used = set(await _rows(conn, f"SELECT doc_id, req_key FROM dia_req WHERE {in_space}", s=key))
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
    await _many(conn, "DELETE FROM dia_req WHERE req_id = :i AND layer = 'RULE' AND active = 1", [{"i": v[0]} for sig, v in old.items() if sig not in keep])
    await _many(conn, "UPDATE dia_req SET kind = :kind, direction = :dir, value = :v, unit_of = :u, span_end = :b, implicit = :im "
                      "WHERE req_id = :i AND layer = 'RULE'", changed)
    await _many(conn, "INSERT INTO dia_req (doc_id, clause_id, req_key, kind, direction, value, unit_of, text, span_start, span_end, implicit) "
                      "VALUES (:d, :c, :key, :kind, :dir, :v, :u, :text, :a, :b, :im)", fresh)
    n["dia_req"] = len(fresh) + len(changed)
    req = {(d, addr_of[c], a): i for i, d, c, a in
           await _rows(conn, f"SELECT req_id, doc_id, clause_id, span_start FROM dia_req WHERE span_start IS NOT NULL AND {in_space}", s=key)}
    have = set(await _rows(conn, f"SELECT req_id, to_req_id FROM dia_req_link WHERE rel_type = 'implements' AND req_id IN (SELECT req_id FROM dia_req WHERE {in_space})", s=key))
    pairs = {(req[(docs[(code, version)], q.unit, q.start)], req[(seen_from(tc, version), ta, ts)])
             for (code, version), ex in got.items() for q in ex.reqs for tc, ta, ts in q.implements}
    n["dia_req_link"] = await _many(conn, "INSERT INTO dia_req_link (req_id, to_req_id, why) VALUES (:a, :b, :why)",
                                   [{"a": a, "b": b, "why": "인용한 조문의 같은 종류 · 단위의 요건"} for a, b in sorted(pairs - have)])

    # 역할 · 범위의 후보
    await _run(conn, f"DELETE FROM dia_clause_tag WHERE layer = 'RULE' AND confirmed = 0 AND {of_clause}", s=key)
    have = set(await _rows(conn, f"SELECT clause_id, tag_kind, tag_key FROM dia_clause_tag WHERE {of_clause}", s=key))
    rows = [{"c": clause[(docs[k], m.unit)], "k": m.kind.upper(), "key": m.key, "t": m.text, "a": m.start, "b": m.end, "sub": int(m.subject)}
            for k, ex in got.items() for m in ex.mentions]
    n["dia_clause_tag"] = await _many(
        conn, "INSERT INTO dia_clause_tag (clause_id, tag_kind, tag_key, text, span_start, span_end, is_subject) VALUES (:c, :k, :key, :t, :a, :b, :sub)",
        [r for r in rows if (r["c"], r["k"], r["key"]) not in have])
    await _run(conn, "UPDATE dia_doc SET status = 'EXTRACTED', aligned = 0 WHERE space_key = :s", s=key)       # 용어와 요건의 ID 는 다시 비교해야 정해진다
    return n


def _free(used: set[tuple[int, str]], doc_id: int, head: str) -> str:
    """그 문서에서 아직 안 쓴 임시 이름 — `<자리>_w1`, `<자리>_w2` …"""
    i = 1
    while (doc_id, f"{head}{i}") in used:
        i += 1
    used.add((doc_id, f"{head}{i}"))
    return f"{head}{i}"


# ── 조문 ID 와 변경 이벤트 ───────────────────────────────────────────────────
async def put_diffs(conn, key: str, diffs: dict[tuple[str, str], VersionDiff]) -> dict[str, int]:
    """개정판 비교(`di_diff.diff_space`)의 결과를 저장한다 → 테이블마다 줄 수. `diffs` 는 문서 세트의 버전 전부여야 한다.

    조문 ID(DIA_PROV · DIA_CLAUSE.prov_id), 용어와 요건의 ID(term_key · req_key), 개정(DIA_REVISION)과 변경 이벤트(DIA_CHANGE)의 규칙 층을 바꿔 넣는다.
    사람이 넣은 개정의 이름과 시행일이 테이블에 있으면 그것이 글에서 읽은 것보다 앞선다(`VersionDiff.given` — 받은 `diffs` 에도 반영한다).
    앞 버전이 달라졌으면(사이에 다른 버전을 올렸다) 그 개정의 이벤트는 LLM · 사람이 고친 것까지 지운다 — 다른 버전과 비교한 것이기 때문이다.
    """
    await touch(conn, key)
    docs = {(c, v): d for d, c, v in await _rows(conn, "SELECT doc_id, doc_code, version_label FROM dia_doc WHERE space_key = :s", s=key)}
    if set(docs) != set(diffs):
        raise StoreError(f"비교한 문서와 올라와 있는 문서가 다릅니다 — 테이블에만 있는 것 {sorted(set(docs) - set(diffs))}, 비교한 것에만 있는 것 {sorted(set(diffs) - set(docs))}")
    ver_of = {d: k for k, d in docs.items()}
    in_space = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"

    # 조문 ID — 처음 나온 버전과 함께
    await _run(conn, "DELETE FROM dia_change WHERE layer = 'RULE' AND revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :s)", s=key)
    first: dict[tuple[str, str], str] = {}
    for (code, version), vd in sorted(diffs.items()):
        for name in vd.keys.values():
            first.setdefault((code, name), version)
    have = {(c, k): (i, v) for i, c, k, v in await _rows(conn, "SELECT prov_id, doc_code, prov_key, first_version FROM dia_prov WHERE space_key = :s", s=key)}
    await _many(conn, "DELETE FROM dia_prov p WHERE prov_id = :i AND NOT EXISTS (SELECT 1 FROM dia_change x WHERE x.prov_id = p.prov_id)",
                [{"i": i} for k, (i, _) in have.items() if k not in first])          # LLM · 사람이 고친 이벤트가 가리키는 것은 남긴다
    await _many(conn, "UPDATE dia_prov SET first_version = :v WHERE prov_id = :i", [{"i": have[k][0], "v": v} for k, v in first.items() if k in have and have[k][1] != v])
    await _many(conn, "INSERT INTO dia_prov (space_key, doc_code, prov_key, first_version) VALUES (:s, :c, :k, :v)",
                [{"s": key, "c": c, "k": k, "v": v} for (c, k), v in first.items() if (c, k) not in have])
    prov = {(c, k): i for i, c, k in await _rows(conn, "SELECT prov_id, doc_code, prov_key FROM dia_prov WHERE space_key = :s", s=key)}
    clause, todo = {}, []
    for i, d, addr, now in await _rows(conn, f"SELECT clause_id, doc_id, addr, prov_id FROM dia_clause WHERE {in_space}", s=key):
        clause[(d, addr)] = i
        want = prov[(ver_of[d][0], diffs[ver_of[d]].keys[addr])]
        if now != want:
            todo.append({"p": want, "c": i})
    await _many(conn, "UPDATE dia_clause SET prov_id = :p WHERE clause_id = :c", todo)

    # 용어와 요건의 ID
    for table, id_col, col, sql, names in (
            ("dia_term", "term_id", "term_key", "SELECT t.term_id, t.doc_id, c.addr, t.label, t.term_key, t.layer FROM dia_term t "
             "JOIN dia_clause c ON c.clause_id = t.def_clause_id JOIN dia_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :s", lambda vd: vd.terms),
            ("dia_req", "req_id", "req_key", "SELECT q.req_id, q.doc_id, c.addr, q.span_start, q.req_key, q.layer FROM dia_req q "
             "JOIN dia_clause c ON c.clause_id = q.clause_id JOIN dia_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :s", lambda vd: vd.reqs)):
        todo, taken = [], {}
        for i, d, addr, what, now, layer in await _rows(conn, sql, s=key):
            # 같은 자리의 같은 것이면 LLM 이나 사람이 고친 줄도 ID 를 받는다. 규칙이 추출하지 않은 것은 제 이름을 지킨다(사람이 뺀 뒤 사라진 규칙의 것만 비켜 놓는다)
            want = names(diffs[ver_of[d]]).get((addr, what)) or (now if layer != "RULE" else f"~{i}")
            if taken.setdefault((d, want), i) != i:              # 규칙의 이름은 `_w<n>` · `_q<n>` 이다 — LLM 과 사람이 더하는 것은 다른 꼬리를 쓴다
                raise StoreError(f"규칙이 정한 ID 를 LLM 이나 사람이 더한 줄이 쓰고 있습니다({table}): {want}")
            if want != now:
                todo.append({"i": i, "k": want})
        await _many(conn, f"UPDATE {table} SET {col} = '~' || {id_col} WHERE {id_col} = :i", [{"i": r["i"]} for r in todo])      # 서로 이름을 맞바꾸는 줄이 있어 두 번에 나눠 고친다
        await _many(conn, f"UPDATE {table} SET {col} = :k WHERE {id_col} = :i", todo)

    # 개정과 변경 이벤트
    was = {r: (i, f, label, day, layer) for r, i, f, label, day, layer in await _rows(
        conn, "SELECT rev_key, revision_id, from_doc_id, label, effective, layer FROM dia_revision WHERE space_key = :s", s=key)}
    revised = {vd.rev_key: vd for vd in diffs.values() if vd.prev is not None}
    await _many(conn, "DELETE FROM dia_revision WHERE revision_id = :i", [{"i": v[0]} for r, v in was.items() if r not in revised])
    rows = []
    for name, vd in sorted(revised.items()):
        before, after = docs[(vd.code, vd.prev)], docs[(vd.code, vd.version)]
        rid, from_doc, label, day, layer = was.get(name, (None,) * 5)
        if layer == "HUMAN" and not vd.by_person:
            vd.given(label, day)
        row = {"f": before, "t": after, "label": vd.label, "day": vd.effective, "layer": "HUMAN" if vd.by_person else "RULE", "notes": _json(vd.notes)}
        if rid is None:
            with conn.cursor() as cur:
                out = cur.var(int)
                await cur.execute("INSERT INTO dia_revision (space_key, rev_key, doc_code, from_doc_id, to_doc_id, label, effective, layer, notes) "
                                  "VALUES (:s, :r, :c, :f, :t, :label, :day, :layer, :notes) RETURNING revision_id INTO :out",
                                  row | {"s": key, "r": name, "c": vd.code, "out": out})
                rid = out.getvalue()[0]
        else:
            if from_doc != before:
                await _run(conn, "DELETE FROM dia_change WHERE revision_id = :i", i=rid)
            await _run(conn, "UPDATE dia_revision SET from_doc_id = :f, to_doc_id = :t, label = :label, effective = :day, layer = :layer, notes = :notes "
                             "WHERE revision_id = :i", **row, i=rid)
        mended = {k for (k,) in await _rows(conn, "SELECT change_key FROM dia_change WHERE revision_id = :i", i=rid)}      # LLM · 사람이 고친 것
        rows += [{"r": rid, "k": c.key, "p": prov[(vd.code, c.unit)], "o": clause[(before, c.old)] if c.old else None, "n": clause[(after, c.new)] if c.new else None,
                  "t": c.change_type, "a": _json(c.aspects), "rq": c.req, "tm": c.term, "ov": c.old_value, "nv": c.new_value, "ol": c.old_label, "nl": c.new_label,
                  "day": c.effective, "whom": c.effective_for, "refs": _json(c.refers), "note": c.note[:NOTE_MAX] or None} for c in vd.changes if c.key not in mended]
    await _many(conn, "INSERT INTO dia_change (revision_id, change_key, prov_id, old_clause_id, new_clause_id, change_type, aspects, req_key, term_key, old_value, new_value, "
                      "old_label, new_label, effective, effective_for, refers, note) "
                      "VALUES (:r, :k, :p, :o, :n, :t, :a, :rq, :tm, :ov, :nv, :ol, :nl, :day, :whom, :refs, :note)", rows)
    await _run(conn, "UPDATE dia_doc SET aligned = 1 WHERE space_key = :s", s=key)
    return {"dia_prov": len(prov), "dia_revision": len(revised), "dia_change": len(rows)}


# ── LLM 이 읽은 것 ────────────────────────────────────────────────────────────
async def put_llm(conn, key: str, reading: Reading, got: dict[tuple[str, str], Extraction], lib: Library, diffs: dict[tuple[str, str], VersionDiff]) -> dict[str, int]:
    """LLM 층을 통째로 바꿔 넣는다 → 테이블마다 줄 수.

    LLM 은 새 줄을 넣기도 하고 규칙의 줄을 고치기도 한다(역할의 확정, 요건의 방향, 변경 이벤트의 요건). 그래서 다시 읽을 때는 앞의 LLM 층을 걷어 내고
    규칙 층을 저장된 글에서 되살린 다음에 얹는다 — `got` · `lib` · `diffs` 는 `reading` 을 읽을 때 재료로 쓴 바로 그것이다.
    사람이 넣거나 고친 줄(HUMAN)은 건드리지 않고, 사람이 뺀 줄(active = 0)은 같은 것을 다시 읽어도 뺀 채로 둔다. 다만 LLM 이 더한 요건에 사람이 이어 둔 관계는
    그 요건과 함께 사라진다 — 지키려면 그 요건도 HUMAN 으로 바꾼다.
    """
    await _clear_llm(conn, key)
    await put_facts(conn, key, got, lib)
    await put_diffs(conn, key, diffs)
    docs = {(c, v): d for d, c, v in await _rows(conn, "SELECT doc_id, doc_code, version_label FROM dia_doc WHERE space_key = :s", s=key)}
    in_space = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"
    clause = {(d, a): i for i, d, a in await _rows(conn, f"SELECT clause_id, doc_id, addr FROM dia_clause WHERE {in_space}", s=key)}

    def at(code: str, version: str, unit: str) -> int:
        return clause[(docs[(code, version)], unit)]

    n: dict[str, int] = {}
    off = set(await _rows(conn, f"SELECT src_clause_id, rel_type, dst_clause_id FROM dia_link WHERE active = 0 AND layer = 'LLM' AND {in_space}", s=key))      # 사람이 뺀 것
    n["dia_link"] = await _many(
        conn, "INSERT INTO dia_link (doc_id, src_clause_id, rel_type, dst_doc_code, dst_clause_id, dst_version, layer, why, evidence, confidence) "
              "VALUES (:d, :a, :r, :dc, :b, :dv, 'LLM', :why, :ev, :cf)",
        [{"d": docs[(x.code, x.version)], "a": at(x.code, x.version, x.src), "r": x.rel, "dc": x.to, "b": at(x.to, x.to_version, x.dst), "dv": x.to_version,
          "why": x.why[:200] or None, "ev": x.quote or None, "cf": x.share} for x in reading.links
         if (at(x.code, x.version, x.src), x.rel, at(x.to, x.to_version, x.dst)) not in off])

    # 주제는 새 줄, 역할은 규칙이 찾은 후보를 확정한다
    tags = [{"c": at(t.code, t.version, t.unit), "k": t.kind, "g": t.key, "t": t.quote[:200] or None} for t in reading.tags]
    n["dia_clause_tag"] = await _many(
        conn, "MERGE INTO dia_clause_tag g USING (SELECT :c clause_id, :k tag_kind, :g tag_key, :t text FROM dual) x "
              "ON (g.clause_id = x.clause_id AND g.tag_kind = x.tag_kind AND g.tag_key = x.tag_key) "
              "WHEN MATCHED THEN UPDATE SET g.confirmed = 1, g.layer = 'LLM', g.text = NVL(x.text, g.text) WHERE g.layer <> 'HUMAN' "
              "WHEN NOT MATCHED THEN INSERT (clause_id, tag_kind, tag_key, text, confirmed, layer) VALUES (x.clause_id, x.tag_kind, x.tag_key, x.text, 1, 'LLM')", tags)

    # 요건 — 새로 만든 것, 규칙이 추출한 것에 붙인 이름과 방향, 요건끼리의 관계
    names = f"SELECT req_id, doc_id, req_key FROM dia_req WHERE {in_space}"
    req = {(d, k): i for i, d, k in await _rows(conn, names, s=key)}
    n["dia_req"] = await _many(
        conn, "INSERT INTO dia_req (doc_id, clause_id, req_key, kind, direction, unit_of, label, text, layer) VALUES (:d, :c, :k, :kind, :dir, :u, :label, :t, 'LLM')",
        [{"d": docs[q.at[:2]], "c": at(*q.at[:3]), "k": req_name(diffs, q.at), "kind": q.kind, "dir": q.direction, "u": q.unit_of, "label": q.label[:200],
          "t": q.quote[:400] or None} for q in reading.reqs if (docs[q.at[:2]], req_name(diffs, q.at)) not in req])
    req = {(d, k): i for i, d, k in await _rows(conn, names, s=key)}

    def req_id(where: ReqAt) -> int:
        return req[(docs[where[:2]], req_name(diffs, where))]

    await _many(conn, "UPDATE dia_req SET label = NVL(:label, label), direction = NVL(:dir, direction), layer = NVL2(:dir, 'LLM', layer) WHERE req_id = :i AND layer <> 'HUMAN'",
                [{"i": req_id(m.at), "label": m.label[:200] if m.label else None, "dir": m.direction} for m in reading.marks])
    have = set(await _rows(conn, f"SELECT req_id, rel_type, to_req_id FROM dia_req_link WHERE req_id IN (SELECT req_id FROM dia_req WHERE {in_space})", s=key))
    links = {(req_id(r.at), r.rel, req_id(r.to)): r.why for r in reading.req_links}
    n["dia_req_link"] = await _many(conn, "INSERT INTO dia_req_link (req_id, rel_type, to_req_id, layer, why) VALUES (:a, :r, :b, 'LLM', :why)",
                                   [{"a": a, "r": r, "b": b, "why": why[:200] or None} for (a, r, b), why in links.items() if (a, r, b) not in have])

    # 용어 — 이름이 다른 같은 것
    term = {(d, k): i for i, d, k in await _rows(conn, f"SELECT term_id, doc_id, term_key FROM dia_term WHERE {in_space}", s=key)}
    have = set(await _rows(conn, f"SELECT term_id, to_term_id FROM dia_term_rel WHERE rel_type = 'adoptsTerm' AND term_id IN (SELECT term_id FROM dia_term WHERE {in_space})", s=key))
    pairs = {(term[(docs[(t.code, t.version)], diffs[(t.code, t.version)].terms[(t.unit, t.label)])],
              term[(docs[(t.to, t.to_version)], diffs[(t.to, t.to_version)].terms[(t.to_unit, t.to_label)])]) for t in reading.terms}
    n["dia_term_rel"] = await _many(conn, "INSERT INTO dia_term_rel (term_id, rel_type, to_term_id, layer) VALUES (:a, 'adoptsTerm', :b, 'LLM')",
                                   [{"a": a, "b": b} for a, b in sorted(pairs - have)])

    # 변경 이벤트 — 규칙이 만든 줄에 새 의무를 채운다
    n["dia_change"] = await _many(
        conn, "UPDATE dia_change SET req_key = :rq, layer = 'LLM' WHERE change_key = :k AND layer <> 'HUMAN' AND revision_id = (SELECT revision_id FROM dia_revision WHERE to_doc_id = :d)",
        [{"rq": req_name(diffs, e.req), "k": e.key, "d": docs[(e.code, e.version)]} for e in reading.events])
    await _run(conn, "UPDATE dia_space SET llm_extract = 1 WHERE space_key = :s", s=key)
    return n


async def _clear_llm(conn, key: str) -> None:
    """LLM 층을 걷어 낸다. LLM 이 고친 규칙의 줄은 규칙 층을 다시 넣을 때(`put_facts` → `put_diffs`) 제 모습으로 돌아온다. 사람이 뺀 줄(active = 0)은 남긴다."""
    await touch(conn, key)
    in_space = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"
    of_req, of_term = f"req_id IN (SELECT req_id FROM dia_req WHERE {in_space})", f"term_id IN (SELECT term_id FROM dia_term WHERE {in_space})"
    for sql in (f"DELETE FROM dia_link WHERE layer = 'LLM' AND active = 1 AND {in_space}",
                f"DELETE FROM dia_req_link WHERE layer = 'LLM' AND active = 1 AND {of_req}",
                f"DELETE FROM dia_term_rel WHERE layer = 'LLM' AND {of_term}",
                f"DELETE FROM dia_req WHERE layer = 'LLM' AND active = 1 AND span_start IS NULL AND {in_space}",      # LLM 이 더한 것 — 규칙이 추출한 요건에는 글 안의 자리가 있다
                f"UPDATE dia_req SET label = NULL, layer = 'RULE' WHERE layer <> 'HUMAN' AND span_start IS NOT NULL AND {in_space}",
                f"DELETE FROM dia_clause_tag WHERE layer = 'LLM' AND clause_id IN (SELECT clause_id FROM dia_clause WHERE {in_space})",
                "DELETE FROM dia_change WHERE layer = 'LLM' AND revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :s)",
                "UPDATE dia_space SET llm_extract = 0 WHERE space_key = :s"):
        await _run(conn, sql, s=key)


# ── 읽기 ─────────────────────────────────────────────────────────────────────
async def read_docs(conn, key: str) -> list[XDoc]:
    """테이블의 문서와 조문 → `di_split` 이 내는 것과 같은 트리(버전마다)."""
    docs: dict[int, XDoc] = {}
    for d, code, version, title, short, kind, numbering, pages, notes in await _rows(
            conn, "SELECT doc_id, doc_code, version_label, title, short_title, kind, numbering, pages, notes FROM dia_doc "
                  "WHERE space_key = :s ORDER BY doc_code, version_label", s=key):
        docs[d] = XDoc(code=code, title=title, short=short or "", kind=kind, version=version, numbering=numbering, pages=pages or 0,
                       notes=_unjson(notes, []))
    units: dict[int, XUnit] = {}
    for d, i, parent, addr, kind, num, marker, title, part, chapter, section, subsection, body, page, tomb in await _rows(
            conn, "SELECT c.doc_id, c.clause_id, c.parent_id, c.addr, c.kind, c.num_label, c.marker, c.title, c.part, c.chapter, c.section, c.subsection, "
                  "c.body, c.page_from, c.tomb FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s ORDER BY c.doc_id, c.seq", s=key):
        up = units[parent] if parent is not None else None      # 윗단위가 늘 먼저 온다(문서의 차례)
        u = XUnit(seg=addr[len(up.addr) + 1:] if up is not None and addr.startswith(up.addr + "_") else addr, addr=addr, kind=kind, num=num or "",
                  marker=marker or "", title=title or "", parent=up, page=page or 0, text=body or "", part=part or "", chapter=chapter or "",
                  section=section or "", subsection=subsection or "", tomb=bool(tomb))
        units[i] = u
        (up.children if up is not None else docs[d].tops).append(u)
        docs[d].by_addr[addr] = u
    return list(docs.values())


async def read_space(conn, key: str) -> dict[tuple[str, str], Extraction]:
    """테이블의 규칙 층(사람이 뺀 것은 빼고) → 추출한 것과 같은 모양."""
    out = {(x.code, x.version): Extraction(x) for x in await read_docs(conn, key)}
    sel = "JOIN dia_doc d ON d.doc_id = c.doc_id AND d.space_key = :s"
    for code, version, src, dc, dn, dst, rel, ca, a, b, st, why, dv in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, l.dst_doc_code, l.dst_doc_name, t.addr, l.rel_type, l.cited_as, l.span_start, l.span_end, "
                  f"l.status, l.why, l.dst_version FROM dia_link l JOIN dia_clause c ON c.clause_id = l.src_clause_id {sel} "
                  "LEFT JOIN dia_clause t ON t.clause_id = l.dst_clause_id WHERE l.layer = 'RULE' AND l.active = 1 ORDER BY l.link_id", s=key):
        out[(code, version)].cites.append(Cite(src, dc, dn or "", dst, rel, ca, a, b, st, why or "", dv or ""))
    rels: dict[int, dict[str, list]] = {}
    for i, rel, code, label, home in await _rows(
            conn, "SELECT r.term_id, r.rel_type, d.doc_code, t.label, c.addr FROM dia_term_rel r JOIN dia_term t ON t.term_id = r.to_term_id "
                  f"JOIN dia_clause c ON c.clause_id = t.def_clause_id {sel} WHERE r.layer = 'RULE' ORDER BY r.term_id, t.term_id", s=key):
        rels.setdefault(i, {}).setdefault(rel, []).append(((code, label), home))
    for i, code, version, label, unit, scope, how, a, b in await _rows(
            conn, "SELECT t.term_id, d.doc_code, d.version_label, t.label, c.addr, t.valid_scope, t.how, t.span_start, t.span_end "
                  f"FROM dia_term t JOIN dia_clause c ON c.clause_id = t.def_clause_id {sel} WHERE t.layer = 'RULE' ORDER BY t.term_id", s=key):
        r = rels.get(i, {})
        out[(code, version)].defs.append(TermDef(
            code, label, unit, scope, how, a, b, tuple(x for x, _ in r.get("adoptsTerm", [])), tuple(h for _, h in r.get("adoptsTerm", [])),
            tuple(x[1] for x, _ in r.get("definedUsing", []))))
    for code, version, unit, tdoc, label, a, b, named, home in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, td.doc_code, t.label, u.span_start, u.span_end, u.named, tc.addr "
                  f"FROM dia_term_use u JOIN dia_clause c ON c.clause_id = u.clause_id {sel} JOIN dia_term t ON t.term_id = u.term_id "
                  "JOIN dia_doc td ON td.doc_id = t.doc_id JOIN dia_clause tc ON tc.clause_id = t.def_clause_id WHERE u.layer = 'RULE' "
                  "ORDER BY c.doc_id, c.seq, u.span_start", s=key):
        out[(code, version)].uses.append(TermUse(unit, tdoc, label, a, b, bool(named), home))
    impl: dict[int, list[tuple[str, str, int]]] = {}
    for i, code, unit, a in await _rows(
            conn, "SELECT r.req_id, d.doc_code, c.addr, q.span_start FROM dia_req_link r JOIN dia_req q ON q.req_id = r.to_req_id "
                  f"JOIN dia_clause c ON c.clause_id = q.clause_id {sel} WHERE r.layer = 'RULE' AND r.active = 1 ORDER BY r.req_id, q.req_id", s=key):
        impl.setdefault(i, []).append((code, unit, a))
    for i, code, version, unit, kind, direction, value, unit_of, text, a, b, im in await _rows(
            conn, "SELECT q.req_id, d.doc_code, d.version_label, c.addr, q.kind, q.direction, q.value, q.unit_of, q.text, q.span_start, q.span_end, q.implicit "
                  f"FROM dia_req q JOIN dia_clause c ON c.clause_id = q.clause_id {sel} WHERE q.layer = 'RULE' AND q.active = 1 ORDER BY c.doc_id, c.seq, q.span_start", s=key):
        out[(code, version)].reqs.append(Req(code, unit, kind, direction, value, unit_of, text, a, b, bool(im), tuple(impl.get(i, []))))
    for code, version, unit, kind, k, text, a, b, sub in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, g.tag_kind, g.tag_key, g.text, g.span_start, g.span_end, g.is_subject "
                  f"FROM dia_clause_tag g JOIN dia_clause c ON c.clause_id = g.clause_id {sel} WHERE g.layer = 'RULE' ORDER BY c.doc_id, c.seq, g.span_start", s=key):
        out[(code, version)].mentions.append(Mention(unit, kind.lower(), k, text, a, b, bool(sub)))
    return out


async def read_diffs(conn, key: str) -> dict[tuple[str, str], VersionDiff]:
    """저장한 비교 결과(용어 · 요건 · 변경 이벤트는 규칙 층) → `di_diff.diff_space` 와 같은 모양. 짝지은 방법(`matching`)은 저장하지 않는다."""
    out: dict[tuple[str, str], VersionDiff] = {}
    last: dict[str, str] = {}
    by_doc = "JOIN dia_doc d ON d.doc_id = {} AND d.space_key = :s"
    for code, version in await _rows(conn, "SELECT doc_code, version_label FROM dia_doc WHERE space_key = :s ORDER BY doc_code, version_label", s=key):
        out[(code, version)] = VersionDiff(code, version, last.get(code), {})
        last[code] = version
    for code, version, addr, name in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, c.addr, p.prov_key FROM dia_clause c {by_doc.format('c.doc_id')} JOIN dia_prov p ON p.prov_id = c.prov_id", s=key):
        out[(code, version)].keys[addr] = name
    for code, version, addr, label, name in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, t.label, t.term_key FROM dia_term t JOIN dia_clause c ON c.clause_id = t.def_clause_id "
                  f"{by_doc.format('t.doc_id')} WHERE t.layer = 'RULE'", s=key):
        out[(code, version)].terms[(addr, label)] = name
    for code, version, addr, start, name in await _rows(
            conn, "SELECT d.doc_code, d.version_label, c.addr, q.span_start, q.req_key FROM dia_req q JOIN dia_clause c ON c.clause_id = q.clause_id "
                  f"{by_doc.format('q.doc_id')} WHERE q.layer = 'RULE' AND q.active = 1", s=key):
        out[(code, version)].reqs[(addr, start)] = name
    revs: dict[int, VersionDiff] = {}
    for i, code, version, label, day, layer, notes in await _rows(
            conn, f"SELECT r.revision_id, d.doc_code, d.version_label, r.label, r.effective, r.layer, r.notes FROM dia_revision r {by_doc.format('r.to_doc_id')}", s=key):
        vd = revs[i] = out[(code, version)]
        vd.label, vd.effective, vd.by_person, vd.notes = label, day, layer == "HUMAN", _unjson(notes, [])
    for i, name, unit, kind, old, new, aspects, rq, tm, ov, nv, ol, nl, day, whom, refs, note in await _rows(
            conn, "SELECT x.revision_id, x.change_key, p.prov_key, x.change_type, a.addr, b.addr, x.aspects, x.req_key, x.term_key, x.old_value, x.new_value, "
                  "x.old_label, x.new_label, x.effective, x.effective_for, x.refers, x.note FROM dia_change x JOIN dia_revision r ON r.revision_id = x.revision_id "
                  "JOIN dia_prov p ON p.prov_id = x.prov_id LEFT JOIN dia_clause a ON a.clause_id = x.old_clause_id LEFT JOIN dia_clause b ON b.clause_id = x.new_clause_id "
                  "WHERE r.space_key = :s AND x.layer = 'RULE' ORDER BY x.change_id", s=key):
        revs[i].changes.append(Change(unit, kind, old, new, tuple(_unjson(aspects, [])), rq, tm, ov, nv, ol, nl, day, whom, tuple(_unjson(refs, [])), note or "", name))
    return out


async def read_metas(conn, key: str) -> dict[tuple[str, str], tuple[str | None, tuple[str, ...]]]:
    """문서 버전마다 (소관 부서, 문서 전체의 적용 범위) — 올릴 때 사람이 넣은 값이라 글에서는 나오지 않는다(`di_mapping.from_extraction` 의 metas)."""
    return {(c, v): (owner, tuple(_unjson(scopes, []))) for c, v, owner, scopes in await _rows(
        conn, "SELECT doc_code, version_label, owner_org, scopes FROM dia_doc WHERE space_key = :s", s=key)}


async def by_hand(conn, key: str) -> int:
    """사람이 넣거나 고친 줄 수 — 있으면 테이블의 것이 추출한 것과 같을 수 없다."""
    in_space, n = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)", 0
    for table, where in (("dia_link", in_space), ("dia_req", in_space), ("dia_req_link", f"req_id IN (SELECT req_id FROM dia_req WHERE {in_space})"),
                         ("dia_term", in_space), ("dia_term_rel", f"term_id IN (SELECT term_id FROM dia_term WHERE {in_space})"),
                         ("dia_clause_tag", f"clause_id IN (SELECT clause_id FROM dia_clause WHERE {in_space})"),
                         ("dia_change", "revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :s)")):
        n += (await _rows(conn, f"SELECT COUNT(*) FROM {table} WHERE layer = 'HUMAN' AND {where}", s=key))[0][0]
    for table in ("dia_link", "dia_req", "dia_req_link"):                 # 사람이 뺀 줄도 — 규칙 층이지만 active = 0 이다
        where = f"req_id IN (SELECT req_id FROM dia_req WHERE {in_space})" if table == "dia_req_link" else in_space
        n += (await _rows(conn, f"SELECT COUNT(*) FROM {table} WHERE active = 0 AND layer <> 'HUMAN' AND {where}", s=key))[0][0]
    return n


async def read_snapshot(conn, key: str) -> M.Snapshot:
    """문서 세트의 지금 상태를 모든 층으로 읽는다 — 그래프로 바꿀 재료(`di_mapping.to_facts`).

    넣는 것만 읽는다: 살아 있는 줄(active = 1), 대상을 찾은 인용(status = 'ok'), 확정한 역할 · 범위 · 주제(confirmed = 1). 새 의무의 일부만 정해 둔
    조문(rel_type = 'partial')은 공백의 답에 곁들이는 것이라 그래프에 넣지 않는다. 조문 ID 가 정해지지 않은
    버전(aligned = 0)이 있으면 거부한다 — 임시 이름으로 그래프를 만들면 다음 비교에서 이름이 모두 달라진다.
    """
    b = M.Builder(key, await read_cfg(conn, key))
    loose = await _rows(conn, "SELECT doc_code, version_label FROM dia_doc WHERE space_key = :s AND aligned = 0 ORDER BY 1, 2", s=key)
    if loose:
        raise StoreError(f"버전 비교가 완료되지 않은 문서가 있습니다 — {', '.join(f'{c} {v}' for c, v in loose)}")
    by_doc = "JOIN dia_doc d ON d.doc_id = {} AND d.space_key = :s"
    ids: dict[tuple[str, str], dict[str, str]] = {}
    for code, version, addr, name in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, c.addr, p.prov_key FROM dia_clause c {by_doc.format('c.doc_id')} JOIN dia_prov p ON p.prov_id = c.prov_id", s=key):
        ids.setdefault((code, version), {})[addr] = name
    meta = {(c, v): (owner, _unjson(scopes, []), role) for c, v, owner, scopes, role in await _rows(
        conn, "SELECT doc_code, version_label, owner_org, scopes, graph_role FROM dia_doc WHERE space_key = :s", s=key)}
    for x in await read_docs(conn, key):
        owner, scopes, role = meta[(x.code, x.version)]
        b.version(x, ids[(x.code, x.version)], owner=owner, scopes=scopes, role=role)

    src = "JOIN dia_clause c ON c.clause_id = {} JOIN dia_prov p ON p.prov_id = c.prov_id JOIN dia_doc d ON d.doc_id = c.doc_id AND d.space_key = :s"
    for code, version, unit, rel, tdoc, target, layer in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, p.prov_key, l.rel_type, NVL(td.doc_code, l.dst_doc_code), tp.prov_key, l.layer FROM dia_link l {src.format('l.src_clause_id')} "
                  "LEFT JOIN dia_clause t ON t.clause_id = l.dst_clause_id LEFT JOIN dia_prov tp ON tp.prov_id = t.prov_id LEFT JOIN dia_doc td ON td.doc_id = t.doc_id "
                  "WHERE l.active = 1 AND l.status = 'ok' AND l.rel_type <> 'partial' AND (l.dst_clause_id IS NOT NULL OR l.rel_type = 'citesDocument')", s=key):
        b.unit_ref(code, version, unit, M.Ref(rel, tdoc, target, layer))
    for code, version, name, label, unit, layer in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, t.term_key, t.label, p.prov_key, t.layer FROM dia_term t {src.format('t.def_clause_id')}", s=key):
        b.term(code, version, M.Term(name, label, unit, layer))
    for code, version, name, rel, tdoc, target, layer in await _rows(
            conn, "SELECT d.doc_code, d.version_label, t.term_key, r.rel_type, td.doc_code, o.term_key, r.layer FROM dia_term_rel r JOIN dia_term t ON t.term_id = r.term_id "
                  f"{by_doc.format('t.doc_id')} JOIN dia_term o ON o.term_id = r.to_term_id JOIN dia_doc td ON td.doc_id = o.doc_id", s=key):
        b.term_ref(code, version, name, M.Ref(rel, tdoc, target, layer))
    for code, version, unit, tdoc, target, layer in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, p.prov_key, td.doc_code, t.term_key, u.layer FROM dia_term_use u {src.format('u.clause_id')} "
                  "JOIN dia_term t ON t.term_id = u.term_id JOIN dia_doc td ON td.doc_id = t.doc_id", s=key):
        b.unit_ref(code, version, unit, M.Ref("usesTerm", tdoc, target, layer))
    for code, version, name, unit, kind, direction, unit_of, value, label, layer in await _rows(
            conn, "SELECT d.doc_code, d.version_label, q.req_key, p.prov_key, q.kind, q.direction, q.unit_of, q.value, NVL(q.label, q.text), q.layer "
                  f"FROM dia_req q {src.format('q.clause_id')} WHERE q.active = 1", s=key):
        b.req(code, version, M.Requirement(name, unit, kind, direction, unit_of, M.plain_number(value), label, layer))
    for code, version, name, rel, tdoc, target, layer in await _rows(
            conn, "SELECT d.doc_code, d.version_label, q.req_key, r.rel_type, td.doc_code, o.req_key, r.layer FROM dia_req_link r JOIN dia_req q ON q.req_id = r.req_id AND q.active = 1 "
                  f"{by_doc.format('q.doc_id')} JOIN dia_req o ON o.req_id = r.to_req_id AND o.active = 1 JOIN dia_doc td ON td.doc_id = o.doc_id WHERE r.active = 1", s=key):
        b.req_ref(code, version, name, M.Ref(M.REQ_REL[rel], tdoc, target, layer))
    for code, version, unit, kind, k, layer in await _rows(
            conn, f"SELECT d.doc_code, d.version_label, p.prov_key, g.tag_kind, g.tag_key, g.layer FROM dia_clause_tag g {src.format('g.clause_id')} WHERE g.confirmed = 1", s=key):
        b.unit_ref(code, version, unit, M.Ref(M.TAG_REL[kind], "", k, layer))
    home: dict[int, tuple[str, str]] = {}
    for i, code, version, name, label, day in await _rows(
            conn, f"SELECT r.revision_id, d.doc_code, d.version_label, r.rev_key, r.label, r.effective FROM dia_revision r {by_doc.format('r.to_doc_id')}", s=key):
        home[i] = (code, version)
        b.revision(code, version, M.Revision(name, label, day))
    for i, name, unit, kind, aspects, old, new, rq, tm, ov, nv, ol, nl, day, whom, refs in await _rows(
            conn, "SELECT x.revision_id, x.change_key, p.prov_key, x.change_type, x.aspects, op.prov_key, np.prov_key, x.req_key, x.term_key, x.old_value, x.new_value, "
                  "x.old_label, x.new_label, x.effective, x.effective_for, x.refers FROM dia_change x JOIN dia_revision r ON r.revision_id = x.revision_id AND r.space_key = :s "
                  "JOIN dia_prov p ON p.prov_id = x.prov_id LEFT JOIN dia_clause oc ON oc.clause_id = x.old_clause_id LEFT JOIN dia_prov op ON op.prov_id = oc.prov_id "
                  "LEFT JOIN dia_clause nc ON nc.clause_id = x.new_clause_id LEFT JOIN dia_prov np ON np.prov_id = nc.prov_id", s=key):
        b.event(*home[i], M.Event(name, unit, kind, tuple(_unjson(aspects, [])), old, new, rq, tm, M.plain_number(ov), M.plain_number(nv), ol, nl, day, whom,
                                  tuple(_unjson(refs, []))))
    return b.done()


# ── 그래프의 상태 ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class GraphRow:
    """DIA_SPACE 의 그래프 쪽 열."""
    key: str
    prefix: str
    label: str
    status: str                  # NONE | BUILDING | READY | STALE | FAILED
    note: str
    onto_version: str
    built_at: str                # UTC, ISO 8601
    running_for: int | None      # BUILDING 이면 시작한 뒤 흐른 시간(초)
    llm: bool = False            # LLM 으로 추출한 것이 들어 있다
    scn: int = 0                 # 이 줄이 마지막으로 바뀐 때(SCN) — 테이블을 고치는 쪽은 이 줄부터 고친다(`touch`). 같으면 테이블도 그대로다


async def graph_row(conn, key: str) -> GraphRow:
    rows = await _rows(conn, "SELECT space_key, graph_prefix, label, graph_status, graph_note, onto_version, TO_CHAR(graph_built_at, 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'), "
                             "ROUND((CAST(SYS_EXTRACT_UTC(SYSTIMESTAMP) AS DATE) - CAST(graph_started_at AS DATE)) * 86400), llm_extract, ORA_ROWSCN FROM dia_space WHERE space_key = :k", k=key)
    if not rows:
        raise StoreError(f"문서 세트를 찾을 수 없습니다: {key}")
    k, prefix, label, status, note, onto, built, secs, llm, scn = rows[0]
    return GraphRow(k, prefix, label, status, note or "", onto or "", built or "", int(secs) if status == "BUILDING" and secs is not None else None, bool(llm), int(scn or 0))


async def claim_graph(conn, key: str, stale_after_s: int, force: bool = False) -> GraphRow:
    """그래프를 만들기 시작한다고 적는다(BUILDING). 이미 만드는 중이면 거부한다 — 끊긴 것으로 볼 만큼 오래됐거나 force 면 이어받는다. 커밋한다."""
    row = await graph_row(conn, key)
    if not await _run(conn, "UPDATE dia_space SET graph_status = 'BUILDING', graph_note = NULL, graph_started_at = SYS_EXTRACT_UTC(SYSTIMESTAMP) WHERE space_key = :k "
                            "AND (graph_status <> 'BUILDING' OR :f = 1 OR graph_started_at IS NULL OR graph_started_at < SYS_EXTRACT_UTC(SYSTIMESTAMP) - NUMTODSINTERVAL(:n, 'SECOND'))",
                      k=key, f=int(force), n=stale_after_s):
        await conn.rollback()
        raise StoreError(f"RDF 그래프 동기화가 이미 진행 중입니다({row.running_for or 0}초 경과) — {row.label}")
    await conn.commit()
    return row


async def save_graph(conn, key: str, snap: M.Snapshot, mapped: M.Mapped, edges: list, onto_version: str, note: str, *, same: bool = False) -> str:
    """그래프를 다 만든 뒤의 기록 — 한 단계 관계, 버전마다의 자리(graph_role), 상태. → READY 또는 STALE. 커밋은 부르는 쪽이 한다.

    문서 세트의 줄을 잠그고 테이블을 다시 읽는다: 만드는 사이에 바뀌었으면(다른 문서를 올렸다) 그래프는 이미 낡은 것이다.
    same = 그래프에서 바뀐 것이 없다. 만든 때를 그대로 둔다 — 저장해 둔 분석과 개정안이 이 그래프의 것인지를 그 때로 가린다.
    """
    await _rows(conn, "SELECT space_key FROM dia_space WHERE space_key = :k FOR UPDATE", k=key)
    try:
        status = "READY" if await read_snapshot(conn, key) == snap else "STALE"
    except StoreError:                                            # 다시 추출하고 비교를 아직 저장하지 않았다
        status = "STALE"
    await _run(conn, "DELETE FROM dia_edge WHERE space_key = :k", k=key)
    await _many(conn, "INSERT INTO dia_edge (space_key, src, rel, dst, origin, via_llm, rule) VALUES (:k, :s, :r, :d, :o, :v, :u)",
                [{"k": key, "s": e.src, "r": e.rel, "d": e.dst, "o": e.origin, "v": int(e.via_llm), "u": e.rule or None} for e in edges])
    await _many(conn, "UPDATE dia_doc SET graph_role = :r WHERE space_key = :k AND doc_code = :c AND version_label = :v",
                [{"k": key, "c": c, "v": v, "r": role} for (c, v), role in mapped.roles(snap).items()])
    await _run(conn, "UPDATE dia_space SET graph_status = :st, onto_version = :ov, graph_built_at = CASE WHEN :same = 1 AND graph_built_at IS NOT NULL THEN graph_built_at ELSE SYS_EXTRACT_UTC(SYSTIMESTAMP) END, "
                     "graph_started_at = NULL, graph_note = :note WHERE space_key = :k", st=status, ov=onto_version, same=int(same), note=note[:NOTE_MAX] or None, k=key)
    return status


async def fail_graph(conn, key: str, why: str) -> None:
    """만들다 실패했다고 적는다. 커밋한다."""
    await conn.rollback()
    await _run(conn, "UPDATE dia_space SET graph_status = 'FAILED', graph_started_at = NULL, graph_note = :w WHERE space_key = :k", w=why[:NOTE_MAX], k=key)
    await conn.commit()


async def clear_graph(conn, key: str) -> None:
    """그래프를 지운 뒤의 기록. 기준 버전도 잊는다. 커밋은 부르는 쪽이 한다."""
    await _run(conn, "DELETE FROM dia_edge WHERE space_key = :k", k=key)
    await _run(conn, "UPDATE dia_doc SET graph_role = NULL WHERE space_key = :k", k=key)
    await _run(conn, "UPDATE dia_space SET graph_status = 'NONE', onto_version = NULL, graph_built_at = NULL, graph_started_at = NULL, graph_note = NULL WHERE space_key = :k", k=key)


async def read_graph_roles(conn, key: str) -> dict[tuple[str, str], str]:
    """그래프에 든 버전 → 자리(BASE · CHANGE). 그래프를 만든 적이 없으면 비어 있다."""
    return {(c, v): r for c, v, r in await _rows(
        conn, "SELECT doc_code, version_label, graph_role FROM dia_doc WHERE space_key = :k AND graph_role IS NOT NULL", k=key)}


async def keep_graph_roles(conn, key: str, roles: dict[tuple[str, str], str]) -> None:
    """문서 세트를 통째로 지우고 다시 넣은 뒤 그래프의 자리를 되살린다. 그래프는 이제 낡은 것이다(STALE)."""
    await _many(conn, "UPDATE dia_doc SET graph_role = :r WHERE space_key = :k AND doc_code = :c AND version_label = :v",
                [{"k": key, "c": c, "v": v, "r": r} for (c, v), r in roles.items()])
    await _run(conn, "UPDATE dia_space SET graph_status = 'STALE' WHERE space_key = :k", k=key)


async def read_edges(conn, key: str) -> list[tuple[str, str, str, str, bool, str]]:
    """저장한 한 단계 관계 — (기대는 쪽, 관계, 받는 쪽, 온 곳, LLM 에 기대는가, 규칙)."""
    return [(s, r, d, o, bool(v), u or "") for s, r, d, o, v, u in
            await _rows(conn, "SELECT src, rel, dst, origin, via_llm, rule FROM dia_edge WHERE space_key = :k ORDER BY src, rel, dst", k=key)]


async def counts(conn, key: str) -> dict[str, int]:
    """문서 세트에 든 줄 수 — 테이블마다."""
    by_clause = "clause_id IN (SELECT c.clause_id FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :s)"
    by_doc = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"
    where = {"dia_doc": "space_key = :s", "dia_prov": "space_key = :s", "dia_clause": by_doc, "dia_link": by_doc, "dia_term": by_doc,
             "dia_term_rel": f"term_id IN (SELECT term_id FROM dia_term WHERE {by_doc})", "dia_term_use": by_clause, "dia_req": by_doc,
             "dia_req_link": f"req_id IN (SELECT req_id FROM dia_req WHERE {by_doc})", "dia_clause_tag": by_clause, "dia_revision": "space_key = :s",
             "dia_change": "revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :s)"}
    return {t: (await _rows(conn, f"SELECT COUNT(*) FROM {t} WHERE {w}", s=key))[0][0] for t, w in where.items()}


# ── 비교 ───────────────────────────────────────────────────────────────────
def differences(a: dict[tuple[str, str], Extraction], b: dict[tuple[str, str], Extraction]) -> list[str]:
    """추출한 것 둘이 다른 곳(없으면 빈 목록) — 넣은 것과 테이블에서 다시 읽은 것을 비교할 때 쓴다. 줄의 차례는 보지 않는다."""
    out: list[str] = []
    if set(a) != set(b):
        out.append(f"문서 버전이 다르다: {sorted(set(a) ^ set(b))}")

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


def diff_differences(a: dict[tuple[str, str], VersionDiff], b: dict[tuple[str, str], VersionDiff]) -> list[str]:
    """비교 결과 둘이 다른 곳(없으면 빈 목록) — 저장한 것과 테이블에서 다시 읽은 것을 비교할 때 쓴다."""
    out = [f"문서 버전이 다르다: {sorted(set(a) ^ set(b))}"] if set(a) != set(b) else []
    views = {"개정": lambda v: [(v.prev, v.label, v.effective, v.by_person, tuple(v.notes))], "조문 ID": lambda v: list(v.keys.items()),
             "용어 ID": lambda v: list(v.terms.items()), "요건 ID": lambda v: list(v.reqs.items()),
             "변경 이벤트": lambda v: [replace(c, note=c.note[:NOTE_MAX]) for c in v.changes]}
    for k in sorted(set(a) & set(b)):
        for name, view in views.items():
            p, q = sorted(view(a[k]), key=repr), sorted(view(b[k]), key=repr)
            if p != q:
                first = next((f"{i} ≠ {j}" for i, j in zip(p, q, strict=False) if i != j), "")
                out.append(f"{k[0]}@{k[1]} {name}: {len(p)}줄 대 {len(q)}줄 {first}"[:600])
    return out
