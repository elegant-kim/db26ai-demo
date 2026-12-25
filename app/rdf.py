"""③ Graph › RDF — RDF 네트워크 · 표본 그래프 · 트리플 읽기 · 추론 전후 비교 · SPARQL (2026-12-17, 설계 `docs/design/09` 5 · 6절).

RDF 접근은 이 모듈 한 곳에 모은다(⑦ 문서 영향분석도 여기를 쓴다).
  · 네트워크 하나(`NET`, 앱 스키마 소유) 안에 **그래프 묶음**(`GraphSet`)마다 원본 그래프 1 + 추론 그래프 2(RDFS · OWLPRIME).
  · 읽는 길 둘 — SPARQL(`SEM_MATCH`, 화면에 보이는 질의)과 SQL(네트워크의 뷰 `…#RDFM_<그래프>` · `…#RDFI_<추론>` 을 `…#RDF_VALUE$` 와 조인 — 트리플 표 · 건수).
  · SPARQL 은 DB 의 Java 가 있어야 돈다(없으면 ORA-29538 — 화면에 까닭을 싣는다). 이 ADB 는 2026-12-17 에 켰다.
  · `SEM_MATCH` 의 SPARQL 문장은 bind 로 못 넘긴다(ORA-20000) — 리터럴로 조립한다. 화면에서 받은 글은 작은따옴표를 이스케이프해 문자열 안에만 넣고,
    그래프 · 네트워크 이름은 이 파일의 상수만 쓴다(화면이 넘기지 못한다).
  · 네트워크 · 추론 만들기는 수십 초가 걸린다 — 풀 밖 단독 커넥션으로 돌리고 단계마다 알린다(SSE).
스키마 이름은 적지 않는다 — `SYS_CONTEXT('USERENV','CURRENT_SCHEMA')`.
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass

from app.database import connect_standalone
from app.redact import redact

logger = logging.getLogger(__name__)

NET = "DEMO_RDF"                       # RDF 네트워크 — 부속 오브젝트가 `DEMO_RDF#…` 이름으로 생긴다
TABLESPACE = "DATA"
NS = "https://db26ai.example/reg#"     # 표본 · 문서 온톨로지의 이름 공간
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"
PREFIXES = ((":", NS), ("rdf:", RDF_NS), ("rdfs:", RDFS_NS), ("owl:", OWL_NS), ("xsd:", XSD_NS))
SPARQL_PREFIX = f"PREFIX : <{NS}>\nPREFIX rdf: <{RDF_NS}>\nPREFIX rdfs: <{RDFS_NS}>\nPREFIX owl: <{OWL_NS}>\n"
RULEBASES = ("RDFS", "OWLPRIME")
ROW_LIMIT = 200
SPARQL_TIMEOUT_MS = 60_000             # 화면에서 적은 SPARQL 의 실행 제한 시간
SPARQL_MAX = 4000
GRAPH_EDGE_LIMIT = 500                 # 그래프 탐색이 한 번에 그리는 간선 수


class RdfError(Exception):
    """화면에 그대로 보여 줄 오류(400)."""


@dataclass(frozen=True)
class GraphSet:
    key: str
    label: str
    graph: str
    desc: str
    test: bool = False

    def inferred(self, rulebase: str) -> str:
        return f"{self.graph}_{'OWL' if rulebase == 'OWLPRIME' else 'RDFS'}"


SETS = {
    "sample": GraphSet("sample", "기본 예제", "RDF_SAMPLE", "지어낸 규범 문서 몇 건 — 문서 종류의 계층 · 조항 · 근거 관계. 문서 없이 RDF 를 소개할 때 쓴다"),
    # 통합 테스트 전용 — 테스트는 이것만 만들고 지운다(Mac 과 운영이 같은 DB 라 표본 그래프를 건드리지 않는다)
    "pytest": GraphSet("pytest", "테스트", "PYTEST_RDF", "통합 테스트 전용", test=True),
}


def get_set(key: str) -> GraphSet:
    if key not in SETS:
        raise RdfError(f"모르는 그래프 묶음입니다: {key}")
    return SETS[key]


# ── 기본 예제(표본 그래프) — 전부 지어낸 것이다 ─────────────────────────────────────────
def _i(name: str) -> str:
    return f"<{NS}{name}>"


_SUB, _SPO, _TYPE, _LABEL = f"<{RDFS_NS}subClassOf>", f"<{RDFS_NS}subPropertyOf>", f"<{RDF_NS}type>", f"<{RDFS_NS}label>"
_DOM, _RNG = f"<{RDFS_NS}domain>", f"<{RDFS_NS}range>"


def _ko(text: str) -> str:
    return '"' + text.replace('"', "'") + '"@ko'


SAMPLE_TRIPLES: list[tuple[str, str, str]] = [
    # 문서 종류의 계층
    (_i("ExternalNorm"), _SUB, _i("Norm")), (_i("InternalNorm"), _SUB, _i("Norm")),
    (_i("Law"), _SUB, _i("ExternalNorm")), (_i("SupervisoryRegulation"), _SUB, _i("ExternalNorm")), (_i("AssociationStandard"), _SUB, _i("ExternalNorm")),
    (_i("InternalRegulation"), _SUB, _i("InternalNorm")), (_i("InternalGuideline"), _SUB, _i("InternalNorm")), (_i("InternalManual"), _SUB, _i("InternalNorm")),
    (_i("Norm"), _LABEL, _ko("규범")), (_i("ExternalNorm"), _LABEL, _ko("외부 규범")), (_i("InternalNorm"), _LABEL, _ko("내부 규범")),
    (_i("AssociationStandard"), _LABEL, _ko("협회 표준기준")), (_i("InternalRegulation"), _LABEL, _ko("내부 규정")),
    (_i("InternalGuideline"), _LABEL, _ko("내부 지침")), (_i("InternalManual"), _LABEL, _ko("업무 매뉴얼")),
    # 관계의 계층과 규칙
    (_i("delegatedBy"), _SPO, _i("basedOn")), (_i("cites"), _SPO, _i("basedOn")),
    (_i("basedOn"), _TYPE, f"<{OWL_NS}TransitiveProperty>"),
    (_i("basedOn"), _LABEL, _ko("근거한다")), (_i("delegatedBy"), _LABEL, _ko("위임받았다")), (_i("cites"), _LABEL, _ko("인용한다")),
    (_i("partOf"), _DOM, _i("Clause")), (_i("partOf"), _RNG, _i("Norm")), (_i("Clause"), _LABEL, _ko("조항")),
    # 주제의 계층
    (_i("TopicInfoBarrier"), _i("broader"), _i("TopicConflict")), (_i("TopicConflict"), _i("broader"), _i("TopicInternalControl")),
    (_i("TopicInfoBarrier"), _LABEL, _ko("정보교류차단")), (_i("TopicConflict"), _LABEL, _ko("이해상충 관리")), (_i("TopicInternalControl"), _LABEL, _ko("내부통제")),
    # 문서 다섯 건
    (_i("docExtA"), _TYPE, _i("AssociationStandard")), (_i("docExtA"), _LABEL, _ko("표준기준(예시)")),
    (_i("docIntB"), _TYPE, _i("InternalRegulation")), (_i("docIntB"), _LABEL, _ko("내부통제규정(예시)")),
    (_i("docIntC"), _TYPE, _i("InternalGuideline")), (_i("docIntC"), _LABEL, _ko("정보교류차단 지침(예시)")),
    (_i("docIntD"), _TYPE, _i("InternalManual")), (_i("docIntD"), _LABEL, _ko("운용부서 업무 매뉴얼(예시)")),
    (_i("docIntX"), _TYPE, _i("InternalGuideline")), (_i("docIntX"), _LABEL, _ko("임직원 매매 지침(예시)")),
    # 조항과 근거 관계 — 외부 조항 ← 규정 ← 지침 ← 매뉴얼 로 한 줄, 그리고 주제만 같은 조항 하나
    (_i("extA_c45"), _i("partOf"), _i("docExtA")), (_i("extA_c45"), _i("hasTopic"), _i("TopicInfoBarrier")), (_i("extA_c45"), _LABEL, _ko("표준기준 제45조(정보교류의 차단)")),
    (_i("intB_c12"), _i("partOf"), _i("docIntB")), (_i("intB_c12"), _i("basedOn"), _i("extA_c45")), (_i("intB_c12"), _LABEL, _ko("내부통제규정 제12조(정보교류 차단)")),
    (_i("intC_c5"), _i("partOf"), _i("docIntC")), (_i("intC_c5"), _i("delegatedBy"), _i("intB_c12")), (_i("intC_c5"), _LABEL, _ko("정보교류차단 지침 제5조(차단 대상 정보)")),
    (_i("intD_c3"), _i("partOf"), _i("docIntD")), (_i("intD_c3"), _i("cites"), _i("intC_c5")), (_i("intD_c3"), _LABEL, _ko("업무 매뉴얼 3.2(정보 요청 절차)")),
    (_i("intX_c1"), _i("partOf"), _i("docIntX")), (_i("intX_c1"), _i("hasTopic"), _i("TopicConflict")), (_i("intX_c1"), _LABEL, _ko("임직원 매매 지침 제1조(목적)")),
]

# 추론 전후 비교 — 같은 SPARQL 을 규칙 없이 · 규칙과 함께. 건수는 표본 그래프의 것(테스트가 지킨다)
INFER_QUERIES = [
    {"title": "내부 규범에 속하는 문서는?", "rule": "상위 종류 (rdfs:subClassOf)", "rulebase": "RDFS",
     "what": "문서에는 「내부 지침」 · 「업무 매뉴얼」 같은 종류만 적혀 있다. 「내부 지침은 내부 규범의 하위 종류」 라는 규칙이 있어, 추론을 켜면 「내부 규범」 으로 물어도 나온다.",
     "sparql": "SELECT ?doc ?label WHERE { ?doc rdf:type :InternalNorm . ?doc rdfs:label ?label }", "plain": 0, "inferred": 4},
    {"title": "어느 조항이 무엇에 근거하나?", "rule": "상위 관계 (rdfs:subPropertyOf)", "rulebase": "RDFS",
     "what": "관계는 「근거한다」 · 「위임받았다」 · 「인용한다」 셋으로 적혀 있다. 뒤의 둘이 「근거한다」 의 하위 관계라서, 추론을 켜면 한 관계로 묻는다.",
     "sparql": "SELECT ?clause ?base WHERE { ?clause :basedOn ?base }", "plain": 1, "inferred": 3},
    {"title": "표준기준 제45조가 바뀌면 영향 받는 조항은?", "rule": "전이 (owl:TransitiveProperty)", "rulebase": "OWLPRIME",
     "what": "지침은 규정에, 매뉴얼은 지침에 근거한다 — 외부 조항을 직접 인용한 것은 규정 하나뿐이다. 「근거한다」 가 전이 관계라서, 추론을 켜면 몇 단계 아래의 조항까지 한 번에 나온다.",
     "sparql": "SELECT ?clause ?label WHERE { ?clause :basedOn :extA_c45 . ?clause rdfs:label ?label }", "plain": 1, "inferred": 3},
    {"title": "조항은 무엇인가?", "rule": "정의역 (rdfs:domain)", "rulebase": "RDFS",
     "what": "어느 것도 「조항」 이라고 적지 않았다. 「~의 일부(partOf)를 가진 것은 조항」 이라는 규칙에서, 추론이 종류를 만들어 낸다.",
     "sparql": "SELECT ?c WHERE { ?c rdf:type :Clause }", "plain": 0, "inferred": 5},
]

# SPARQL 화면의 예시
SPARQL_EXAMPLES = [
    {"title": "전부 보기 (20건)", "rulebase": "", "sparql": "SELECT ?s ?p ?o WHERE { ?s ?p ?o } LIMIT 20"},
    {"title": "문서와 그 종류의 이름", "rulebase": "", "sparql": "SELECT ?doc ?kind WHERE { ?d rdf:type ?k . ?d rdfs:label ?doc . ?k rdfs:label ?kind }"},
    {"title": "여러 단계를 경로로 묻기 (:basedOn+)", "rulebase": "RDFS",
     "sparql": "SELECT ?clause WHERE { ?clause :basedOn+ :extA_c45 }"},
    {"title": "「정보」 가 든 이름 찾기 (FILTER)", "rulebase": "",
     "sparql": 'SELECT ?x ?label WHERE { ?x rdfs:label ?label FILTER(CONTAINS(STR(?label), "정보")) }'},
    {"title": "주제의 위쪽까지 — 이해상충 관리에 속한 조항", "rulebase": "",
     "sparql": "SELECT ?clause ?topic WHERE { ?clause :hasTopic ?t . ?t :broader* :TopicConflict . ?t rdfs:label ?topic }"},
]


# ── 작은 도구 ───────────────────────────────────────────────────────────────
def short(value: str | None) -> str:
    """IRI 를 짧은 이름으로(`:intB_c12`, `rdfs:label`). 모르는 이름 공간은 그대로."""
    if not value:
        return ""
    for pre, ns in PREFIXES:
        if value.startswith(ns):
            return pre + value[len(ns):]
    return value


def expand(text: str) -> str:
    """화면에 보이는 짧은 이름(`:intB_c12`, `rdfs:label`)을 온 IRI 로 — 트리플 표의 검색어. 그 밖의 글은 그대로."""
    for pre, ns in PREFIXES:
        if text.startswith(pre) and re.fullmatch(r"[\w.-]+", text[len(pre):]):
            return ns + text[len(pre):]
    return text


def sql_literal(text: str) -> str:
    """SQL 문자열 리터럴 안에 넣을 글 — 작은따옴표를 겹친다."""
    return text.replace("'", "''")


_UPDATE_WORDS = re.compile(r"\b(INSERT|DELETE|LOAD|CLEAR|DROP|CREATE|ADD|MOVE|COPY|WITH)\b", re.I)
_PREFIX_DECL = re.compile(r"^\s*(?:(?:PREFIX\s+[A-Za-z0-9_-]*:\s*<[^>]*>|BASE\s*<[^>]*>)\s*)*", re.I)


def check_sparql(query: str) -> str:
    """SELECT · ASK 만 받는다. 돌려주는 것은 다듬은 문장. 틀리면 RdfError."""
    q = (query or "").strip().rstrip(";").strip()
    if not q:
        raise RdfError("SPARQL 문장이 비었습니다.")
    if len(q) > SPARQL_MAX:
        raise RdfError(f"SPARQL 문장은 {SPARQL_MAX}자까지입니다.")
    body = q[_PREFIX_DECL.match(q).end():]
    if not re.match(r"(SELECT|ASK)\b", body, re.I):
        raise RdfError("SELECT 또는 ASK 로 시작하는 질의만 실행합니다.")
    outside = re.sub(r'"(?:[^"\\]|\\.)*"|<[^>]*>|[?$]\w+', " ", body)   # 문자열 · IRI · 변수 이름 안의 낱말은 보지 않는다
    bad = _UPDATE_WORDS.search(outside)
    if bad:
        raise RdfError(f"고치는 문장은 실행하지 않습니다: {bad.group(1).upper()}")
    return q


def with_prefix(query: str) -> str:
    """화면의 문장에 이름 공간 선언이 없으면 기본 선언을 붙인다."""
    return query if re.match(r"\s*(PREFIX|BASE)\b", query, re.I) else SPARQL_PREFIX + query


def match_sql(sparql: str, graph: str, rulebase: str, owner: str, limit: int | None = ROW_LIMIT) -> str:
    """SEM_MATCH 를 부르는 SQL — 문장은 리터럴로 들어간다."""
    rb = f"SEM_RULEBASES('{rulebase}')" if rulebase else "NULL"
    sql = (f"SELECT * FROM TABLE(SEM_MATCH(\n'{sql_literal(sparql)}',\n  SEM_MODELS('{graph}'), {rb}, NULL, NULL, NULL, NULL, NULL, NULL,\n"
           f"  '{owner}', '{NET}'))")
    return sql + (f"\nFETCH FIRST {int(limit)} ROWS ONLY" if limit else "")


def java_hint(err: str) -> str | None:
    if "ORA-29538" in err:
        return "이 DB 는 Java 가 꺼져 있어 SPARQL 이 돌지 않습니다 — 관리자가 Java(OJVM)를 켜야 합니다(트리플 표와 추론 만들기는 Java 없이 됩니다)."
    if "ORA-29548" in err or "ORA-29540" in err:
        return "DB 의 Java 가 지금 준비되지 않았습니다(설치 · 패치 중일 수 있습니다) — 잠시 뒤에 다시 해 보세요."
    return None


def _first(err: Exception) -> str:
    return (redact(str(err)).splitlines() or ["?"])[0][:300]


async def _owner(conn) -> str:
    async with conn.cursor() as cur:
        await cur.execute("SELECT SYS_CONTEXT('USERENV','CURRENT_SCHEMA') FROM dual")
        return (await cur.fetchone())[0]


async def _rows(conn, sql: str, binds: dict | None = None) -> tuple[list[str], list[tuple]]:
    async with conn.cursor() as cur:
        await cur.execute(sql, binds or {})
        return [d[0] for d in cur.description], await cur.fetchall()


async def _text(v) -> str | None:
    return (await v.read()) if hasattr(v, "read") else v


def _view(kind: str, name: str) -> str:
    return f'"{NET}#{kind}_{name}"'


VALUES = f'"{NET}#RDF_VALUE$"'


def triple_sql(view: str) -> str:
    """뷰의 트리플을 값(이름 · 종류 · 언어)과 함께 — 원본(RDFM) · 추론(RDFI) 둘 다 같은 모양."""
    return f"""SELECT s.value_name AS s, p.value_name AS p,
       NVL(o.value_name, TO_CHAR(SUBSTR(o.long_value, 1, 2000))) AS o, o.value_type AS o_type, o.language_type AS o_lang
FROM {view} l
JOIN {VALUES} s ON s.value_id = l.start_node_id
JOIN {VALUES} p ON p.value_id = l.p_value_id
JOIN {VALUES} o ON o.value_id = l.canon_end_node_id"""


# ── 상태 ───────────────────────────────────────────────────────────────────
async def _status(conn, gs: GraphSet) -> dict:
    cols, rows = await _rows(conn, "SELECT COUNT(*) FROM user_tables WHERE table_name = :t", {"t": f"{NET}#RDF_VALUE$"})
    network = rows[0][0] > 0
    out = {"network": network, "graph": False, "triples": 0, "inferred": []}
    if not network:
        return out
    _, rows = await _rows(conn, "SELECT COUNT(*) FROM user_views WHERE view_name = :v", {"v": f"{NET}#RDFM_{gs.graph}"})
    out["graph"] = rows[0][0] > 0
    if not out["graph"]:
        return out
    _, rows = await _rows(conn, f"SELECT COUNT(*) FROM {_view('RDFM', gs.graph)}")
    out["triples"] = int(rows[0][0])
    _, rows = await _rows(conn, f'SELECT index_name, status FROM "{NET}#RDF_RULES_INDEX_INFO" WHERE index_name IN (:a, :b)',
                          {"a": gs.inferred("RDFS"), "b": gs.inferred("OWLPRIME")})
    state = {r[0]: r[1] for r in rows}
    for rb in RULEBASES:
        name = gs.inferred(rb)
        item = {"rulebase": rb, "name": name, "exists": name in state, "status": state.get(name), "triples": 0}
        if item["exists"]:
            _, r2 = await _rows(conn, f"SELECT COUNT(*) FROM {_view('RDFI', name)}")
            item["triples"] = int(r2[0][0])
        out["inferred"].append(item)
    return out


def define_statements(gs: GraphSet, owner: str = "<스키마>") -> list[dict]:
    """「정의」 화면에 보이는 만드는 문장 — create_set 이 실제로 실행하는 것과 같은 글."""
    a = f"network_owner => '{owner}', network_name => '{NET}'"
    return [
        {"key": "network", "label": "RDF 네트워크", "note": "트리플과 값(이름 · 글)을 담는 저장소. 스키마에 한 번만 만든다",
         "sql": f"BEGIN SEM_APIS.CREATE_RDF_NETWORK('{TABLESPACE}', {a}); END;"},
        {"key": "graph", "label": "RDF 그래프", "note": "트리플을 넣을 그래프 하나",
         "sql": f"BEGIN SEM_APIS.CREATE_RDF_GRAPH('{gs.graph}', NULL, NULL, {a}); END;"},
        {"key": "insert", "label": "트리플 넣기", "note": "주어 · 술어 · 목적어 한 줄씩. 그래프마다 생기는 뷰에 INSERT 한다",
         "sql": f"INSERT INTO \"{NET}#RDFT_{gs.graph}\" (triple)\nVALUES (SDO_RDF_TRIPLE_S('{gs.graph}', :s, :p, :o, '{owner}', '{NET}'))"},
        {"key": "rdfs", "label": "추론 그래프 — RDFS", "note": "상위 종류 · 상위 관계 · 정의역 · 치역 규칙을 미리 풀어 둔다",
         "sql": f"BEGIN SEM_APIS.CREATE_INFERRED_GRAPH('{gs.inferred('RDFS')}',\n  SEM_MODELS('{gs.graph}'), SEM_RULEBASES('RDFS'), {a}); END;"},
        {"key": "owl", "label": "추론 그래프 — OWLPRIME", "note": "RDFS 에 더해 전이 · 대칭 · 역관계 같은 OWL 규칙",
         "sql": f"BEGIN SEM_APIS.CREATE_INFERRED_GRAPH('{gs.inferred('OWLPRIME')}',\n  SEM_MODELS('{gs.graph}'), SEM_RULEBASES('OWLPRIME'), {a}); END;"},
    ]


async def meta(pool, set_key: str = "sample") -> dict:
    """네트워크 · 그래프 · 추론 그래프의 상태와 만드는 문장, DB 의 Java 상태."""
    gs = get_set(set_key)
    async with pool.acquire() as conn:
        owner = await _owner(conn)
        st = await _status(conn, gs)
        java = None
        try:
            _, rows = await _rows(conn, "SELECT status FROM dba_registry WHERE comp_id = 'JAVAVM'")
            java = rows[0][0] if rows else "OFF"
        except Exception as e:                                   # 딕셔너리를 못 읽는 계정이면 모름으로 둔다
            logger.warning("[rdf] Java 상태를 읽지 못했다: %s", _first(e))
    return {"set": gs.key, "label": gs.label, "desc": gs.desc, "network_name": NET, "graph_name": gs.graph, "namespace": NS,
            "sets": [{"key": s.key, "label": s.label, "desc": s.desc} for s in SETS.values() if not s.test],
            "java": java, "sparql_ready": java == "VALID", **st, "ready": st["graph"] and st["triples"] > 0,
            "statements": define_statements(gs, owner), "sample_triples": len(SAMPLE_TRIPLES)}


# ── 만들기 · 지우기 ─────────────────────────────────────────────────────────
async def create_set(set_key: str, triples: list[tuple[str, str, str]], on_step=None) -> dict:
    """네트워크(없으면) → 그래프 → 트리플 → 추론 둘. 이미 있는 그래프는 지우고 다시 만든다. 단계마다 on_step(dict)."""
    gs = get_set(set_key)
    conn = await connect_standalone(call_timeout_ms=280000)
    steps = []

    async def emit(d: dict):
        steps.append(d)
        if on_step:
            await on_step(d)

    async def run(key: str, label: str, sql: str, many: list[dict] | None = None) -> None:
        await emit({"key": key, "label": label, "status": "running", "sql": sql})
        t = time.time()
        try:
            async with conn.cursor() as cur:
                if many is not None:
                    await cur.executemany(sql, many)
                else:
                    await cur.execute(sql)
            await conn.commit()
        except Exception as e:
            await emit({"key": key, "label": label, "status": "failed", "sql": sql, "elapsed_ms": int((time.time() - t) * 1000), "error": _first(e)})
            raise RdfError(f"{label} 에서 멈췄습니다: {_first(e)}") from e
        await emit({"key": key, "label": label, "status": "done", "sql": sql, "elapsed_ms": int((time.time() - t) * 1000),
                    "rows": len(many) if many is not None else None})

    t0 = time.time()
    try:
        owner = await _owner(conn)
        st = await _status(conn, gs)
        stmts = {s["key"]: s for s in define_statements(gs, owner)}
        a = f"network_owner => '{owner}', network_name => '{NET}'"
        if not st["network"]:
            await run("network", stmts["network"]["label"], stmts["network"]["sql"])
        else:
            await emit({"key": "network", "label": stmts["network"]["label"], "status": "skipped", "sql": stmts["network"]["sql"], "note": "이미 있습니다"})
        if st["graph"]:
            for item in st["inferred"]:
                if item["exists"]:
                    await run("drop", f"옛 추론 그래프 삭제 — {item['rulebase']}", f"BEGIN SEM_APIS.DROP_INFERRED_GRAPH('{item['name']}', {a}); END;")
            await run("drop", "옛 그래프 삭제", f"BEGIN SEM_APIS.DROP_RDF_GRAPH('{gs.graph}', {a}); END;")
        await run("graph", stmts["graph"]["label"], stmts["graph"]["sql"])
        await run("insert", f"{stmts['insert']['label']} ({len(triples)}건)", stmts["insert"]["sql"], many=[{"s": s, "p": p, "o": o} for s, p, o in triples])
        await run("rdfs", stmts["rdfs"]["label"], stmts["rdfs"]["sql"])
        await run("owl", stmts["owl"]["label"], stmts["owl"]["sql"])
        return {"set": gs.key, "steps": [s for s in steps if s["status"] != "running"], "elapsed_ms": int((time.time() - t0) * 1000), **await _status(conn, gs)}
    finally:
        await conn.close()


async def drop_set(set_key: str) -> dict:
    """그래프 묶음을 지운다(추론 둘 → 그래프). 네트워크는 남긴다 — 다른 묶음이 같이 쓴다."""
    gs = get_set(set_key)
    conn = await connect_standalone(call_timeout_ms=120000)
    done = []
    try:
        owner = await _owner(conn)
        st = await _status(conn, gs)
        a = f"network_owner => '{owner}', network_name => '{NET}'"
        if not st["graph"]:
            return {"set": gs.key, "dropped": [], "message": f"{gs.label}({gs.graph})가 없습니다."}
        stmts = [f"BEGIN SEM_APIS.DROP_INFERRED_GRAPH('{i['name']}', {a}); END;" for i in st["inferred"] if i["exists"]]
        stmts.append(f"BEGIN SEM_APIS.DROP_RDF_GRAPH('{gs.graph}', {a}); END;")
        for sql in stmts:
            async with conn.cursor() as cur:
                await cur.execute(sql)
            await conn.commit()
            done.append(sql)
        return {"set": gs.key, "dropped": done, "message": f"삭제 완료 — {gs.label}({gs.graph}) · 네트워크는 유지"}
    finally:
        await conn.close()


# ── 트리플 표 (SQL 로 읽는다) ───────────────────────────────────────────────
def vocab_filter() -> tuple[list[str], dict]:
    """어휘 자체에 대한 줄을 빼는 조건 — 추론은 그런 사실(rdf:type rdfs:Resource …)을 많이 만든다. 우리 이름 공간의 주어만(트리플 표 · 그래프 탐색 공통)."""
    where = ["s LIKE :ns", "o NOT IN (:res, :cls, :prop)"]
    return where, {"ns": NS + "%", "res": RDFS_NS + "Resource", "cls": RDFS_NS + "Class", "prop": RDF_NS + "Property"}


def _missing(gs: GraphSet, source: str) -> RdfError:
    return RdfError(f"{gs.label}의 {'그래프' if source == 'asserted' else source + ' 추론 그래프'}가 없습니다 — 「정의」 에서 먼저 만드세요.")


def _term(value: str | None, vtype: str | None = None, lang: str | None = None) -> dict:
    kind = "uri" if (vtype or "").startswith("UR") else ("bnode" if (vtype or "").startswith("B") else "literal")
    return {"v": value, "short": short(value) if kind == "uri" else value, "kind": kind, "lang": lang}


async def triples(pool, set_key: str, source: str = "asserted", q: str = "", pred: str = "", vocab: bool = False,
                  page: int = 1, size: int = 50) -> dict:
    """트리플 표 — source: asserted(원본) · RDFS · OWLPRIME(그 추론으로 생긴 것). q = 찾는 말, pred = 술어 하나, vocab = 어휘(rdf · rdfs · owl) 줄도."""
    gs = get_set(set_key)
    if source not in ("asserted", *RULEBASES):
        raise RdfError(f"모르는 출처입니다: {source}")
    view = _view("RDFM", gs.graph) if source == "asserted" else _view("RDFI", gs.inferred(source))
    size = max(1, min(int(size), 200))
    page = max(1, int(page))
    where, binds = ([], {}) if vocab else vocab_filter()
    if pred:
        where.append("p = :pred")
        binds["pred"] = pred
    if q.strip():
        where.append("(INSTR(UPPER(s), UPPER(:q)) > 0 OR INSTR(UPPER(p), UPPER(:q)) > 0 OR INSTR(UPPER(o), UPPER(:q)) > 0)")
        binds["q"] = expand(q.strip())
    base = triple_sql(view)
    cond = (" WHERE " + " AND ".join(where)) if where else ""
    sql = f"SELECT s, p, o, o_type, o_lang FROM (\n{base}\n){cond}\nORDER BY p, s, o OFFSET :off ROWS FETCH NEXT :n ROWS ONLY"
    t = time.time()
    async with pool.acquire() as conn:
        try:
            _, total = await _rows(conn, f"SELECT COUNT(*) FROM ({base}){cond}", binds)
            _, rows = await _rows(conn, sql, {**binds, "off": (page - 1) * size, "n": size})
            vb = {k: v for k, v in binds.items() if k in ("ns", "res", "cls", "prop")}
            vcond = (" WHERE " + " AND ".join(where[:2])) if not vocab else ""
            _, preds = await _rows(conn, f"SELECT p, COUNT(*) FROM ({base}){vcond} GROUP BY p ORDER BY 2 DESC, 1", vb)
        except Exception as e:
            if "ORA-00942" in str(e):
                raise _missing(gs, source) from e
            raise
    return {"set": gs.key, "source": source, "total": int(total[0][0]), "page": page, "size": size, "elapsed_ms": int((time.time() - t) * 1000),
            "rows": [{"s": _term(r[0], "UR"), "p": _term(r[1], "UR"), "o": _term(r[2], r[3], r[4])} for r in rows],
            "predicates": [{"p": r[0], "short": short(r[0]), "n": int(r[1])} for r in preds],
            "sql": sql, "binds": {**binds, "off": (page - 1) * size, "n": size}}


# ── 그래프 탐색 (노드 · 간선) ────────────────────────────────────────────────
def build_graph(asserted: list[tuple], inferred: list[tuple], rulebase: str = "", limit: int = GRAPH_EDGE_LIMIT) -> dict:
    """트리플 줄 (s, p, o, o_type, o_lang) → 그릴 노드 · 간선. 순수 함수.

    IRI(빈 노드 포함) 하나가 노드 하나, 글자 값은 그 주어의 속성. 원본을 먼저 담고 추론은 원본에 없는 것만. 간선이 `limit` 을 넘으면 뒤를 버린다.
    """
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    seen: set[tuple] = set()
    classes: set[str] = set()
    properties: set[str] = set()
    predicates: set[str] = set()
    truncated = False
    rdf_type, sub_class, sub_prop = RDF_NS + "type", RDFS_NS + "subClassOf", RDFS_NS + "subPropertyOf"
    domain, rng, label = RDFS_NS + "domain", RDFS_NS + "range", RDFS_NS + "label"

    def node(iri: str) -> dict:
        if iri not in nodes:
            nodes[iri] = {"id": iri, "short": short(iri), "label": short(iri), "kind": "resource", "types": [], "literals": []}
        return nodes[iri]

    for is_inferred, rows in ((False, asserted), (True, inferred)):
        for s, p, o, o_type, o_lang in rows:
            if (s, p, o, o_lang) in seen:
                continue
            seen.add((s, p, o, o_lang))
            term = _term(o, o_type, o_lang)
            if term["kind"] == "literal":
                node(s)["literals"].append({"p": short(p), "v": o, "lang": o_lang, "inferred": is_inferred, "label": p == label})
                predicates.add(p)
                continue
            if len(edges) >= limit:
                truncated = True
                continue
            predicates.add(p)
            subject = node(s)
            node(o)
            edges.append({"s": s, "p": p, "o": o, "p_short": short(p), "inferred": is_inferred, "rulebase": rulebase if is_inferred else ""})
            if p == rdf_type:
                classes.add(o)
                if o not in subject["types"]:
                    subject["types"].append(o)
                if o.endswith("Property"):
                    properties.add(s)
            elif p == sub_class:
                classes.update((s, o))
            elif p == sub_prop:
                properties.update((s, o))
            elif p in (domain, rng):
                properties.add(s)
                classes.add(o)

    for iri, n in nodes.items():
        # 종류(class)로 쓰였으면 class, 아니면 술어로 쓰였거나 술어에 대한 줄이 있으면 property
        n["kind"] = "class" if iri in classes else ("property" if iri in properties or iri in predicates else "resource")
        names = [x for x in n["literals"] if x.pop("label")]
        if names:
            n["label"] = next((x["v"] for x in names if x["lang"] == "ko"), names[0]["v"])
    return {"nodes": list(nodes.values()), "edges": edges, "truncated": truncated, "edge_limit": limit,
            "counts": {"asserted": sum(1 for e in edges if not e["inferred"]), "inferred": sum(1 for e in edges if e["inferred"])}}


async def graph(pool, set_key: str = "sample", rulebase: str = "") -> dict:
    """그래프 탐색의 재료 — 원본(RDFM), 규칙을 주면 그 추론 그래프(RDFI)까지. 트리플 표와 같은 SQL · 같은 어휘 줄 제외."""
    gs = get_set(set_key)
    if rulebase not in ("", *RULEBASES):
        raise RdfError(f"모르는 규칙입니다: {rulebase}")
    where, binds = vocab_filter()
    sources = [("asserted", _view("RDFM", gs.graph))] + ([(rulebase, _view("RDFI", gs.inferred(rulebase)))] if rulebase else [])
    rows: dict[str, list[tuple]] = {}
    sqls = []
    t = time.time()
    async with pool.acquire() as conn:
        for source, view in sources:
            sql = f"SELECT s, p, o, o_type, o_lang FROM (\n{triple_sql(view)}\n) WHERE {' AND '.join(where)}\nORDER BY p, s, o"
            sqls.append(sql)
            try:
                _, rows[source] = await _rows(conn, sql, binds)
            except Exception as e:
                if "ORA-00942" in str(e):
                    raise _missing(gs, source) from e
                raise
    out = build_graph(rows["asserted"], rows.get(rulebase, []) if rulebase else [], rulebase)
    sql = sqls[0] if len(sqls) == 1 else f"-- 원본\n{sqls[0]};\n\n-- 추론 {rulebase}\n{sqls[1]}"
    return {"set": gs.key, "rulebase": rulebase, **out, "sql": sql, "binds": binds, "elapsed_ms": int((time.time() - t) * 1000)}


# ── SPARQL (SEM_MATCH) ─────────────────────────────────────────────────────
def _match_result(cols: list[str], rows: list[tuple]) -> tuple[list[str], list[list[dict]]]:
    """SEM_MATCH 의 줄 — 변수마다 값과 `변수$RDFVTYP`(URI · LIT · BLN) · `변수$RDFLANG` 가 온다."""
    names = [c for c in cols if "$" not in c]
    at = {c: i for i, c in enumerate(cols)}
    out = []
    for r in rows:
        line = []
        for n in names:
            vt = r[at[f"{n}$RDFVTYP"]] if f"{n}$RDFVTYP" in at else None
            lang = r[at[f"{n}$RDFLANG"]] if f"{n}$RDFLANG" in at else None
            kind = "uri" if vt == "URI" else ("bnode" if vt == "BLN" else "literal")
            v = r[at[n]]
            line.append({"v": v, "short": short(v) if kind == "uri" else v, "kind": kind if v is not None else "none", "lang": lang})
        out.append(line)
    return [n.lower() for n in names], out


async def _match(conn, gs: GraphSet, sparql: str, rulebase: str, owner: str) -> dict:
    sql = match_sql(with_prefix(sparql), gs.graph, rulebase, owner)
    t = time.time()
    try:
        cols, rows = await _rows(conn, sql)
    except Exception as e:
        err = _first(e)
        return {"ok": False, "sql": sql, "error": err, "hint": java_hint(str(e)), "elapsed_ms": int((time.time() - t) * 1000), "columns": [], "rows": [], "count": 0}
    names, lines = _match_result(cols, rows)
    return {"ok": True, "sql": sql, "elapsed_ms": int((time.time() - t) * 1000), "columns": names, "rows": lines, "count": len(lines),
            "truncated": len(lines) >= ROW_LIMIT}


async def sparql(pool, set_key: str, query: str, rulebase: str = "", translate: bool = False) -> dict:
    """SPARQL SELECT · ASK 를 실행한다. translate 면 그 SPARQL 이 바뀐 SQL(SPARQL_TO_SQL)도.

    화면에서 적은 문장이라 제한 시간(60초)이 있는 풀 밖 접속으로 돌린다 — 풀 접속에는 제한이 없다. pool 은 쓰지 않는다(부르는 쪽 모양 유지).
    """
    gs = get_set(set_key)
    if rulebase not in ("", *RULEBASES):
        raise RdfError(f"모르는 규칙입니다: {rulebase}")
    q = check_sparql(query)
    conn = await connect_standalone(call_timeout_ms=SPARQL_TIMEOUT_MS)
    try:
        owner = await _owner(conn)
        res = await _match(conn, gs, q, rulebase, owner)
        if not res["ok"] and "DPY-4024" in res["error"]:
            res["error"] = f"실행 제한 시간 초과({SPARQL_TIMEOUT_MS // 1000}초)"
        out = {"set": gs.key, "rulebase": rulebase, "sparql": q, **res}
        if translate and res["ok"]:
            rb = f"SEM_RULEBASES('{rulebase}')" if rulebase else "NULL"
            try:
                _, rows = await _rows(conn, f"SELECT SEM_APIS.SPARQL_TO_SQL('{sql_literal(with_prefix(q))}', SEM_MODELS('{gs.graph}'), {rb}, NULL, NULL, "
                                            f"network_owner => '{owner}', network_name => '{NET}') FROM dual")
                out["translated_sql"] = await _text(rows[0][0])
            except Exception as e:
                out["translate_error"] = _first(e)
    finally:
        try:
            await conn.close()
        except Exception as e:                  # 시간 초과로 끊긴 접속 — 닫기 오류가 결과를 덮지 않게
            logger.warning("[rdf] 접속 닫기 실패: %s", _first(e))
    return out


async def infer_compare(pool, set_key: str, index: int) -> dict:
    """같은 SPARQL 을 규칙 없이 · 규칙과 함께 — 추론으로 더 나온 줄을 가린다."""
    gs = get_set(set_key)
    if not 0 <= index < len(INFER_QUERIES):
        raise RdfError("없는 예시입니다.")
    item = INFER_QUERIES[index]
    async with pool.acquire() as conn:
        owner = await _owner(conn)
        plain = await _match(conn, gs, item["sparql"], "", owner)
        inferred = await _match(conn, gs, item["sparql"], item["rulebase"], owner)
    seen = {tuple(c["v"] for c in line) for line in plain["rows"]}
    for line in inferred["rows"]:
        new = tuple(c["v"] for c in line) not in seen
        for c in line:
            c["new"] = new
    return {"set": gs.key, "index": index, **{k: item[k] for k in ("title", "rule", "rulebase", "what", "sparql")},
            "plain": plain, "inferred": inferred, "added": sum(1 for line in inferred["rows"] if line and line[0].get("new"))}


async def recent_sql(pool) -> dict:
    """V$SQL 최근 쿼리 — SEM_MATCH · RDF 네트워크(DEMO_RDF)를 읽은 문장."""
    sql = f"""SELECT sql_id, SUBSTR(sql_text, 1, 200) AS sql_text,
       executions, elapsed_time/1000 AS elapsed_ms,
       TO_CHAR(last_active_time, 'HH24:MI:SS') AS last_active
FROM v$sql
WHERE (UPPER(sql_text) LIKE '%SEM\\_MATCH%' ESCAPE '\\' OR UPPER(sql_text) LIKE '%{NET.replace("_", chr(92) + "_")}%' ESCAPE '\\')
  AND sql_text NOT LIKE '%v$sql%'
ORDER BY last_active_time DESC NULLS LAST
FETCH FIRST 10 ROWS ONLY"""
    async with pool.acquire() as conn:
        cols, rows = await _rows(conn, sql)
    data = [dict(zip(cols, r, strict=True)) for r in rows]
    return {"columns": cols, "data": data, "row_count": len(data), "sql_executed": sql}


def examples() -> dict:
    return {"infer": [{"index": i, **{k: q[k] for k in ("title", "rule", "rulebase", "what", "sparql")}} for i, q in enumerate(INFER_QUERIES)],
            "sparql": SPARQL_EXAMPLES, "prefix": SPARQL_PREFIX.strip(), "rulebases": list(RULEBASES), "row_limit": ROW_LIMIT}
