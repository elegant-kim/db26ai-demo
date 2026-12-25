"""문서 변경 영향도 분석 › 컨버지드 질의 — 같은 문서 세트를 관계형 · JSON · 그래프 · 벡터로 한 번씩, 그리고 넷을 한 SELECT 문장으로 조회한다. LLM 은 쓰지 않는다.

부분 다섯은 **풀 접속 하나**에서 차례로 돈다 — 임베딩 모델이 접속마다 PGA 에 올라가 여럿이면 ORA-04036 이 난다(2026-12-23 · 12-25 실측).
한 부분이 실패해도 나머지는 돈다(그 부분에 오류를 싣는다). 문장에 스키마 · 그래프 · 이름 공간을 손으로 적지 않는다(`di_graph.match_sql` 과 `Space` 에서 얻는다).

함정(2026-12-25 실측):
  · Duality View 에 `IS JSON` 제약이 있는 열(DIA_DOC.aliases)을 넣으면 ORA-44975
  · 조항의 조는 `parent_id` 를 따라 올라가 찾는다 — 접두어(addr)로 찾으면 매뉴얼에서 일부가 오류 없이 빠진다
  · 조각과 조는 조각의 첫 줄(`di_vector.chunk_head`)로 잇는다
  · `VECTOR_EMBEDDING` 은 스칼라 서브쿼리로 감싼다(행마다 다시 계산된다)
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Awaitable, Callable

import oracledb

from app import di_graph as G
from app import di_onto as O
from app import di_store as T
from app import di_sync as Y
from app import di_vector as Z
from app.config import settings
from app.redact import redact
from app.sqlsafe import ident

logger = logging.getLogger(__name__)

QUESTION_MAX = 300
TOP_K = 5

PARTS = (
    {"key": "relational", "title": "관계형", "how": "DIA_DOC · DIA_CLAUSE 조인 — 내규 문서별 조 수"},
    {"key": "json", "title": "JSON Relational Duality", "how": "Duality View DIA_DOC_DV — 문서 한 건을 JSON 문서로 조회"},
    {"key": "graph", "title": "그래프", "how": "SEM_MATCH(SPARQL) — 개정 조항에 직접 의존하는 내규 조항"},
    {"key": "vector", "title": "벡터", "how": "VECTOR_DISTANCE — 질문과 가까운 내규 청크 상위 5건"},
    {"key": "one", "title": "한 문장", "how": "관계형 조인 · SEM_MATCH · VECTOR_DISTANCE · JSON_OBJECT를 SELECT 한 문장으로 실행"},
)

# 뷰의 정의는 여기 한 곳 — sql/setup/67_doc_impact_dv.sql 은 같은 문장이다(tests/test_di_converged.py 가 지킨다)
VIEW_NAME = "DIA_DOC_DV"
VIEW_DDL = """CREATE JSON RELATIONAL DUALITY VIEW DIA_DOC_DV AS
SELECT JSON {'_id': d.doc_id, 'spaceKey': d.space_key, 'docCode': d.doc_code, 'version': d.version_label, 'title': d.title, 'internal': d.internal,
  'clauses': [ SELECT JSON {'clauseId': c.clause_id, 'addr': c.addr, 'seq': c.seq, 'parentId': c.parent_id, 'kind': c.kind, 'label': c.num_label, 'title': c.title, 'body': c.body,
                 'prov': (SELECT JSON {'provId': p.prov_id, 'provKey': p.prov_key} FROM dia_prov p WITH NOINSERT NOUPDATE NODELETE WHERE p.prov_id = c.prov_id)}
               FROM dia_clause c WITH NOINSERT NOUPDATE NODELETE WHERE c.doc_id = d.doc_id ]}
FROM dia_doc d WITH NOINSERT NOUPDATE NODELETE"""

SPARQL = "SELECT ?c ?t ?ctype ?x WHERE { ?c :changes ?t ; :changeType ?ctype . ?x :directlyDependsOn ?t }"

RELATIONAL_SQL = """SELECT d.doc_code, d.title, d.version_label, COUNT(*) AS articles
FROM   dia_doc d
JOIN   dia_clause c ON c.doc_id = d.doc_id AND c.parent_id IS NULL AND c.tomb = 0 AND c.kind <> 'Addendum'
WHERE  d.space_key = :space AND d.internal = 1 AND d.graph_role = 'BASE'
GROUP  BY d.doc_code, d.title, d.version_label
ORDER  BY d.doc_code"""

FIRST_DOC_SQL = "SELECT MIN(doc_id) KEEP (DENSE_RANK FIRST ORDER BY doc_code) FROM dia_doc WHERE space_key = :space AND internal = 1 AND graph_role = 'BASE'"

JSON_SQL = f'SELECT JSON_SERIALIZE(v.data RETURNING CLOB)\nFROM   {VIEW_NAME} v\nWHERE  v.data."_id" = :id'

# 조는 parent_id 를 따라 올라가 찾는다. path = 조에서 그 단위까지의 번호(`>` 로 구분)
_TOPS = """(SELECT CONNECT_BY_ROOT clause_id AS top_id, clause_id, SYS_CONNECT_BY_PATH(NVL(num_label, '-'), '>') AS path FROM dia_clause
         START WITH parent_id IS NULL CONNECT BY PRIOR clause_id = parent_id)"""

# 조항(그래프의 이름) → 화면에 보일 이름과 조. 내규 · 외부 규정의 기준 버전 전부
ARTICLE_SQL = f"""SELECT :ns || p.doc_code || '_' || p.prov_key AS iri, d.internal, d.doc_code, NVL(d.short_title, d.title) AS doc_name, top.num_label, top.title, t.path
FROM   dia_prov p
JOIN   dia_clause c ON c.prov_id = p.prov_id
JOIN   dia_doc d ON d.doc_id = c.doc_id AND d.graph_role = 'BASE'
JOIN   {_TOPS} t ON t.clause_id = c.clause_id
JOIN   dia_clause top ON top.clause_id = t.top_id
WHERE  p.space_key = :space"""


class ConvergedError(Exception):
    """화면에 그대로 보여 줄 오류(400)."""


def clean_question(text: str) -> str:
    text = " ".join((text or "").split())
    if not text:
        raise ConvergedError("질문을 입력하세요")
    if len(text) > QUESTION_MAX:
        raise ConvergedError(f"질문은 {QUESTION_MAX}자까지 입력할 수 있습니다")
    return text


def unit_path(path: str) -> str:
    """`>제8조>-` 꼴의 경로를 `제8조` 로 — 번호 없는 단위(-)는 뺀다."""
    out: list[str] = []
    for x in (path or "").split(">"):
        if not x or x == "-":
            continue
        if out and out[-1].endswith(".") and x.startswith(out[-1]):      # 매뉴얼의 `12.` 아래 `12.1` — 아래 번호만 남긴다
            out.pop()
        out.append(x)
    return " ".join(out)


def model_name() -> str:
    return ident(settings.EMBEDDING_MODEL, "임베딩 모델")


def one_sql(sp: G.Space, owner: str, model: str) -> str:
    """넷을 한 SELECT 로 — bind 는 :q(질문) · :space(세트) · :ns(자료의 이름 공간)."""
    model = ident(model, "임베딩 모델")
    dist = f"VECTOR_DISTANCE(k.embedding, (SELECT VECTOR_EMBEDDING({model} USING :q AS data) FROM dual), COSINE)"
    return f"""SELECT JSON_OBJECT(
         'question' VALUE :q,
         'articles' VALUE JSON_ARRAYAGG(JSON_OBJECT(
             'doc' VALUE z.doc_code, 'article' VALUE z.art_label, 'distance' VALUE ROUND(z.dist, 4),
             'chunkId' VALUE z.chunk_id, 'changes' VALUE z.changes FORMAT JSON) ORDER BY z.dist RETURNING CLOB)
         RETURNING CLOB) AS result,
       COUNT(*) AS articles, SUM(z.n_changes) AS change_links
FROM (
  SELECT d.doc_code, top.num_label AS art_label,
         MIN({dist}) AS dist,
         MIN(k.chunk_id) KEEP (DENSE_RANK FIRST ORDER BY {dist}) AS chunk_id,
         COUNT(DISTINCT g.c) AS n_changes,
         '[' || LISTAGG(DISTINCT '"' || REGEXP_SUBSTR(g.ctype, '[^#]+$') || '"', ',') || ']' AS changes
  FROM  ({G.match_sql(sp, SPARQL, owner)}) g
  JOIN  dia_prov   p   ON :ns || p.doc_code || '_' || p.prov_key = g.x AND p.space_key = :space
  JOIN  dia_clause c   ON c.prov_id = p.prov_id
  JOIN  dia_doc    d   ON d.doc_id = c.doc_id AND d.internal = 1 AND d.graph_role = 'BASE'
  JOIN  {_TOPS} t ON t.clause_id = c.clause_id
  JOIN  dia_clause top ON top.clause_id = t.top_id
  JOIN  vec_chunk k  ON k.doc_id = d.vec_doc_id
        AND REGEXP_REPLACE(REGEXP_SUBSTR(DBMS_LOB.SUBSTR(k.chunk_text, 1000, 1), '^[^' || CHR(10) || ']*'), '\\s', '')
          = REGEXP_REPLACE(d.title || ' ' || top.num_label || CASE WHEN top.title IS NULL THEN '' WHEN top.num_label LIKE '%.' THEN ' ' || top.title ELSE '(' || top.title || ')' END, '\\s', '')
  GROUP BY d.doc_code, top.num_label
) z"""


def check(articles_one: int | None, articles_graph: int | None) -> dict:
    """한 문장의 조 수와 그래프 단계의 조 수 — 한쪽이 없으면 same 도 없다."""
    same = None if articles_one is None or articles_graph is None else articles_one == articles_graph
    return {"articles_one": articles_one, "articles_graph": articles_graph, "same": same}


# ── 준비 상태 ────────────────────────────────────────────────────────────────
async def view_exists(conn) -> bool:
    return bool((await T._rows(conn, "SELECT COUNT(*) FROM user_json_duality_views WHERE view_name = :v", v=VIEW_NAME))[0][0])


async def state(conn, key: str) -> dict:
    """{ready, reason, view{name, exists}, model, parts[]} — 그래프가 READY 이고 ② Vector 에 연결된 내규가 있어야 ready."""
    row = await T.graph_row(conn, key)
    linked = sum(r["vec_doc_id"] is not None and r["chunks"] > 0 for r in await Z.linked(conn, key))
    reason = ""
    if row.status != "READY":
        reason = "RDF 그래프 동기화 필요"
    elif settings.EMBEDDING_SOURCE != "database":
        reason = "DB 내장 임베딩 모델 필요 — 현재 임베딩 소스는 외부 API"
    elif not linked:
        reason = "AI Vector Search에 연결된 내규 문서 없음"
    return {"ready": not reason, "reason": reason, "view": {"name": VIEW_NAME, "exists": await view_exists(conn)},
            "model": model_name(), "parts": [dict(p) for p in PARTS]}


# ── 부분 다섯 ────────────────────────────────────────────────────────────────
async def _relational(conn, sp: G.Space, question: str) -> dict:
    rows = await T._rows(conn, RELATIONAL_SQL, space=sp.key)
    cols = ["문서", "문서명", "버전", "조"]
    return {"sql": RELATIONAL_SQL, "binds": {"space": sp.key}, "columns": cols, "rows": [dict(zip(cols, r, strict=True)) for r in rows], "count": len(rows),
            "summary": [{"label": "문서", "value": len(rows)}, {"label": "조", "value": sum(r[3] for r in rows)}]}


async def _ensure_view(conn) -> str:
    """뷰가 없으면 만든다 — 만든 DDL 을 돌려주고, 이미 있으면 빈 글."""
    if await view_exists(conn):
        return ""
    try:
        with conn.cursor() as cur:
            await cur.execute(VIEW_DDL)
    except oracledb.DatabaseError as e:
        if "ORA-00955" not in str(e):
            raise
        logger.warning("[converged] %s 뷰가 이미 있습니다(동시 생성)", VIEW_NAME)
        return ""
    logger.warning("[converged] Duality View 를 만들었습니다:\n%s", VIEW_DDL)      # 앱에 로그 설정이 없어 info 는 남지 않는다
    return VIEW_DDL


async def _json(conn, sp: G.Space, question: str) -> dict:
    ddl = await _ensure_view(conn)
    doc_id = (await T._rows(conn, FIRST_DOC_SQL, space=sp.key))[0][0]
    rows = await T._rows(conn, JSON_SQL, id=doc_id)
    got = json.loads(rows[0][0]) if rows else None
    out = {"sql": JSON_SQL, "binds": {"id": doc_id}, "json": got, "count": len(rows)}
    if got:
        out["summary"] = [{"label": "JSON 문서", "value": len(rows)}, {"label": "clauses 요소", "value": len(got.get("clauses") or [])}]
    if ddl:
        out["ddl"] = ddl
    return out


async def _graph(conn, sp: G.Space, question: str) -> dict:
    sql = G.match_sql(sp, SPARQL, await G._owner(conn))
    found = await G.select(conn, sp, SPARQL)
    articles = {r[0]: r[1:] for r in await T._rows(conn, ARTICLE_SQL, ns=sp.ns, space=sp.key)}
    cols = ["개정 조항", "변경 유형", "문서", "조", "직접 의존 조항"]
    rows, seen = [], set()
    for _change, t, ctype, x in found["rows"]:
        at = articles.get(x["v"])
        if at is None or not at[0]:                      # 외부 조항 — 내규만 남긴다
            continue
        _, code, doc, label, name, path = at
        seen.add((code, label))
        kind = str(ctype["v"] or "").rsplit("#", 1)[-1]
        target = articles.get(t["v"])
        changed = f"{target[2]} {unit_path(target[5])}" if target else t["short"]
        rows.append(dict(zip(cols, (changed, O.label_of(kind), doc, f"{label}({name})" if name else label, unit_path(path)), strict=True)))
    rows.sort(key=lambda r: (r["문서"], r["조"], r["개정 조항"]))
    return {"sql": sql, "binds": {}, "columns": cols, "rows": rows, "count": len(rows), "articles": len(seen),
            "summary": [{"label": "내규 조항 간선", "value": len(rows)}, {"label": "조", "value": len(seen)}]}


async def _vector(conn, sp: G.Space, question: str) -> dict:
    sql = Z.search_sql()
    titles = {r[0]: r[1] for r in await T._rows(conn, "SELECT doc_code, title FROM dia_doc WHERE space_key = :space AND internal = 1", space=sp.key)}
    found = await T._rows(conn, sql, q=question, space=sp.key, k=TOP_K)
    cols = ["순위", "문서", "청크 ID", "쪽", "청크 첫 줄", "거리"]
    rows = [dict(zip(cols, (i, titles.get(code, code), chunk, page, str(text or "").split("\n", 1)[0], round(float(distance), 4)), strict=True))
            for i, (chunk, code, page, text, distance) in enumerate(found, 1)]
    return {"sql": sql, "binds": {"q": question, "space": sp.key, "k": TOP_K}, "columns": cols, "rows": rows, "count": len(rows)}


async def _one(conn, sp: G.Space, question: str) -> dict:
    sql = one_sql(sp, await G._owner(conn), model_name())
    result, articles, links = (await T._rows(conn, sql, q=question, space=sp.key, ns=sp.ns))[0]
    got = json.loads(result) if result else None
    return {"sql": sql, "binds": {"q": question, "space": sp.key, "ns": sp.ns}, "json": got, "count": int(articles), "articles": int(articles),
            "summary": [{"label": "조", "value": int(articles)}, {"label": "변경-조 연결", "value": int(links or 0)}]}


_RUNNERS: dict[str, Callable[..., Awaitable[dict]]] = {"relational": _relational, "json": _json, "graph": _graph, "vector": _vector, "one": _one}


async def run(conn, key: str, question: str, emit: Callable[[dict], Awaitable[None]]) -> dict:
    """부분 다섯을 접속 하나에서 차례로 — 부분이 끝날 때마다 emit. 돌려주는 값 = {question, parts[], check{}, elapsed_ms}."""
    t0 = time.time()
    sp = Y.space_of(await T.graph_row(conn, key))
    parts = []
    for spec in PARTS:
        t = time.time()
        part = {**spec, "sql": "", "binds": {}, "columns": [], "rows": [], "count": None}
        try:
            part.update(await _RUNNERS[spec["key"]](conn, sp, question))
        except Exception as e:                               # 한 부분의 실패가 나머지를 멈추지 않는다
            message = redact(str(e))
            logger.warning("[converged] %s 실패: %s", spec["key"], (message.splitlines() or [type(e).__name__])[0][:300])
            part["error"] = message
            part["sql"] = await _sql_of(conn, sp, spec["key"])
        part["elapsed_ms"] = int((time.time() - t) * 1000)
        parts.append(part)
        await emit(part)
    by = {p["key"]: p for p in parts}
    return {"question": question, "parts": parts, "check": check(by["one"].get("articles"), by["graph"].get("articles")), "elapsed_ms": int((time.time() - t0) * 1000)}


async def _sql_of(conn, sp: G.Space, key: str) -> str:
    """실패한 부분에도 실행하려던 문장을 싣는다."""
    try:
        if key == "relational":
            return RELATIONAL_SQL
        if key == "json":
            return JSON_SQL
        if key == "vector":
            return Z.search_sql()
        owner = await G._owner(conn)
        return G.match_sql(sp, SPARQL, owner) if key == "graph" else one_sql(sp, owner, model_name())
    except Exception as e:
        logger.warning("[converged] %s 문장을 만들지 못했습니다: %s", key, redact(str(e))[:300])
        return ""
