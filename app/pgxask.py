"""③ Graph › Property Graph 의 예제 세트에 묻기 — 자연어 → Select AI 가 SQL/PGQ 를 만든다 (2026-12-25). 라우터 `app/routers/pgx.py`.

OCI 환경의 질문(`app/envask.py`)과 같은 방식이고 응답의 모양도 같다(OCI 에만 있는 출처 · 가림은 없다):

  프로필   세트마다 하나 `GX_<코드>_PGQ`(통합 테스트는 `PYTEST_GX_…`) — object_list 는 그 세트의 그래프 하나, 모델 · 크리덴셜은
          OCI 의 질문이 쓰는 기준 프로필(`envask.BASE_PREFER`)에서 복사, max_tokens 8192. 그래프 프로필에는 enforce_object_list 를
          걸지 않는다(걸면 그래프 질문을 전부 거부한다 — envask 머리말)
  안내문   `hint` — 정점 · 간선 · 속성 · 값의 줄은 세트의 정의(`app/pgx.py` 의 레지스트리와 시드)에서 조립하고, 세트마다 손으로 적은
          줄(`Ask.notes` — 여러 단계와 고리의 예)과 공통 줄(`_RULES`)을 붙인다. 이 DB 에서 실행해 확인한 꼴만 가르친다
  거름     `check_sql` — envask 의 토큰 검사 클래스에 허용 목록만 바꿔 준다: 그 세트의 테이블과 그래프
  실행     읽기 전용 트랜잭션 · 풀 밖 접속 · 60초 · 200건(envask 의 `_execute`)
  이력     AI_QUERY_LOG 의 source = 'PGX'(정확도 측정 `app/pgx_eval.py` 의 호출은 'EVAL') — 질문만, 안내문은 빼고. 프로필은 NL2SQL 의 프로필 목록에 뜨지 않는다(`select_ai.list_profiles`)

예시 질문(`Ask.examples`)은 안내문을 붙여 재서 5회 중 4회 이상 맞은 것만 둔다 — 정답의 건수는 시드에서 계산한 값이다.
2026-12-25 측정(gpt-oss-120b): 지금 안내문으로 SNS 115회 중 107회 · 금융 110회 중 102회 정답, 안내문 없이는 50회 중 36회 · 55회 중 28회.
남는 실패는 거의 한 꼴이다 — GRAPH_TABLE 을 FROM (SELECT …) 로 한 번 더 감싸고 그 바깥에서 그래프 변수를 쓴 문장(Select AI 가 스스로 거른다).
안내문을 고치면 예시 질문을 다시 잰다(같은 안내문에서도 5회 묶음이 5/5 와 1/5 로 갈린 질문이 있었다 — 예시는 10회로 쟀다).
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import re

from app import envask as ea
from app import envgraph as eg
from app import pgx, select_ai, sqlsafe
from app.redact import redact

logger = logging.getLogger(__name__)

SOURCE = "PGX"                    # AI_QUERY_LOG.source (VARCHAR2(16), 값의 제약 없음) — OCI 의 질문은 'ENV'
_PROFILE = re.compile(r"^(PYTEST_)?GX_[A-Z]{2,6}_PGQ$")
_FEW = 8                          # 값의 가짓수가 이 아래면 안내문에 값을 늘어놓는다

# 세트와 무관한 줄 — SQL/PGQ 로 적는 법. 안 되는 꼴(+ · * · SHORTEST — ORA-40985 · ORA-40987)은 쓰지 말라고 적는다
_RULES = (
    "변수 이름은 a, b, m, e 처럼 짧게 — 라벨 이름이나 예약어(USER · LEVEL · DATE · START · END · COMMENT)를 변수로 쓰지 않는다",
    "COUNT · SUM 같은 집계와 GROUP BY · DISTINCT · ORDER BY · FETCH FIRST 는 GRAPH_TABLE 밖에서 한다 — "
    "수량자 {n,m} 이 붙은 간선의 변수 e 만 COLUMNS 와 패턴의 WHERE 안에서 COUNT · SUM · MIN · MAX 로 쓴다",
    "여러 단계는 수량자 {1,3} 꼴로만 적는다 — + · * · SHORTEST · ANY · ALL 은 쓰지 않는다. "
    "단계 수는 COLUMNS 안의 COUNT(e.간선의 키), 가장 짧은 단계는 밖에서 MIN",
    "'누구' · '어느 것' 을 묻는 질문은 같은 줄이 되풀이되지 않게 SELECT DISTINCT 로 답한다",
)


# ── 이름 ────────────────────────────────────────────────────────────────────
def ask_set(set_id: str) -> pgx.GraphSet:
    gs = pgx.get_set(set_id)
    if gs.ask is None:
        raise pgx.PgxError(f"질문이 없는 예제입니다: {gs.id}")
    return gs


def profile_name(gs: pgx.GraphSet, test: bool = False) -> str:
    name = sqlsafe.ident(f"{'PYTEST_' if test else ''}GX_{gs.code}_PGQ", "프로필 이름")
    if not _PROFILE.match(name):
        raise pgx.PgxError(f"질문용 프로필 이름이 아닙니다: {name}")
    return name


def allowed(gs: pgx.GraphSet, test: bool = False) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(읽어도 되는 테이블, 그래프) — 그 세트의 것만."""
    return tuple(pgx.table_name(gs, t.name, test) for t in gs.tables), (pgx.graph_name(gs, test),)


# ── 안내문 ──────────────────────────────────────────────────────────────────
def _column(gs: pgx.GraphSet, table: str, col: str, label: str | None) -> str:
    """속성 한 칸 — 이름(보일 이름, 형). 값의 가짓수가 적은 글 열은 값을 적는다(시드에서 읽는다)."""
    t = gs.table(table)
    values = [r[t.columns.index(col)] for r in t.rows()]
    notes = [label] if label else []
    first = values[0] if values else None
    if isinstance(first, dt.datetime):
        notes.append("TIMESTAMP")
    elif isinstance(first, dt.date):
        notes.append("DATE")
    elif isinstance(first, str):
        kinds = sorted(set(values))
        if len(kinds) <= _FEW:
            notes.append("값 " + " · ".join(f"'{v}'" for v in kinds))
    elif label is None:
        notes.append("키")
    return f"{col.upper()}({', '.join(notes)})" if notes else col.upper()


def _columns(gs: pgx.GraphSet, table: str, key: str, props: tuple[tuple[str, str], ...]) -> str:
    cols = [(key, None), *((c, label) for c, label in props if c != key)]
    return ", ".join(_column(gs, table, c, label) for c, label in cols)


def hint(gs: pgx.GraphSet, test: bool = False) -> str:
    """질문 뒤에 붙이는 안내문. 그래프에는 테이블의 COMMENT 같은 설명이 붙지 않는다 — 이것이 값의 뜻 · 화살표의 방향 · 문장의 꼴을 알린다.

    차례: 문장의 꼴(변수는 GRAPH_TABLE 안에서만 보인다 — 재 보니 가장 흔한 오류가 바깥에서 a.NAME 을 쓰는 것이었다) → 정점 · 간선 · 속성 →
    세트마다 손으로 적은 줄(`{G}` = 그래프 이름) → 공통 줄.
    """
    if gs.ask is None:
        raise pgx.PgxError(f"질문이 없는 예제입니다: {gs.id}")
    graph = pgx.graph_name(gs, test)
    e0 = gs.edges[0]
    src, dst = gs.vertex(e0.src[0]), gs.vertex(e0.dst[0])
    lines = [
        f"문장의 꼴 — SELECT 별칭 … FROM GRAPH_TABLE ({graph} MATCH … WHERE … COLUMNS (a.속성 AS 별칭, …)) WHERE … GROUP BY …. "
        f"그래프 이름은 따옴표 글('…')로 적지 않는다. 스키마를 붙일 때는 \"스키마\".\"{graph}\" 처럼 따로 감싼다",
        "변수(a, e)는 GRAPH_TABLE 안에서만 보인다 — 바깥의 SELECT · WHERE · GROUP BY · ORDER BY 에는 COLUMNS 에서 붙인 별칭만 쓴다(바깥에 a.속성 을 쓰면 오류다)",
        f"예 — SELECT name, COUNT(*) AS n FROM GRAPH_TABLE ({graph} MATCH (a IS {src.kind.upper()}) -[e IS {e0.kind.upper()}]-> (b IS {dst.kind.upper()}) "
        f"COLUMNS (b.{dst.name.upper()} AS name)) GROUP BY name",
    ]
    for v in gs.vertices:
        lines.append(f"정점 {v.kind.upper()}({v.label}): {_columns(gs, v.table, v.key, v.props)}")
    for e in gs.edges:
        way = f" — {e.way}" if e.way else ""
        lines.append(f"간선 {e.kind.upper()}({e.label}): {e.src[0].upper()} → {e.dst[0].upper()}{way}. 속성 {_columns(gs, e.table, e.key, e.props)}")
    names = ", ".join(f"{v.kind.upper()} → {v.name.upper()}" for v in gs.vertices)
    keys = " · ".join(v.key.upper() for v in gs.vertices)
    lines.append(f"찾을 때도 답에 보일 때도 이름 속성을 쓴다: {names}. VERTEX_ID · EDGE_ID 는 쓰지 않는다 — 키가 필요하면 키 속성({keys})")
    lines += [n.replace("{G}", graph) for n in gs.ask.notes]
    lines += _RULES
    return "\n\n[그래프 안내 — SQL/PGQ(GRAPH_TABLE … MATCH)로 답한다]\n" + "\n".join(f"- {ln}" for ln in lines)


def prompt(gs: pgx.GraphSet, question: str, use_hint: bool = True, test: bool = False) -> str:
    """Select AI 에 보내는 글 — 질문 + 안내문."""
    return question + (hint(gs, test) if use_hint else "")


def examples(gs: pgx.GraphSet) -> list[dict]:
    return [{"mode": "pgq", "key": x.key, "q": x.q, "expect": x.expect} for x in (gs.ask.examples if gs.ask else ())]


# ── 생성된 문장 거르기 ──────────────────────────────────────────────────────
class _PgxStatement(ea._EnvStatement):
    """envask 의 문장 검사 — 허용 목록만 그 세트의 테이블 · 그래프로."""

    def __init__(self, sql: str, owner: str | None, tables: tuple[str, ...], graphs: tuple[str, ...]):
        super().__init__(sql, owner)
        self.allowed_tables, self.allowed_graphs = tables, graphs


def check_sql(sql: str, gs: pgx.GraphSet, owner: str | None = None, test: bool = False) -> str | None:
    """앱이 실행해도 되는 문장인지 — 안 되면 그 사유. FROM 절의 객체가 그 세트의 테이블 · 그래프뿐인지, 함수가 허용 목록의 것인지 본다."""
    tables, graphs = allowed(gs, test)
    return ea.check_statement(sql, lambda s: _PgxStatement(s, owner, tables, graphs),
                              f"예제의 그래프({graphs[0]})를 읽지 않는 문장은 실행하지 않습니다.")


# ── 프로필 ──────────────────────────────────────────────────────────────────
async def _existing(pool, name: str) -> str | None:
    """그 프로필의 상태 — 없으면 None."""
    _, rows, _ = await eg._fetch(pool, "SELECT status FROM user_cloud_ai_profiles WHERE profile_name = :p", {"p": name})
    return (rows[0]["STATUS"] or "") if rows else None


async def _graph_exists(pool, gs: pgx.GraphSet, test: bool) -> bool:
    _, rows, _ = await eg._fetch(pool, "SELECT COUNT(*) AS n FROM user_property_graphs WHERE graph_name = :g", {"g": pgx.graph_name(gs, test)})
    return bool(rows and rows[0]["N"])


async def meta(pool, set_id: str, test: bool = False) -> dict:
    gs = ask_set(set_id)
    name = profile_name(gs, test)
    status = await _existing(pool, name)
    exists = status is not None
    return {
        "set": gs.id, "test": test,
        "profiles": [{"mode": "pgq", "name": name, "exists": exists, "status": status}], "ready": exists,
        "graph": {"name": pgx.graph_name(gs, test), "exists": await _graph_exists(pool, gs, test)},
        "base_profile": await ea._base_profile(pool), "model": await select_ai.profile_model(pool, name) if exists else None,
        "hints": {"pgq": hint(gs, test).strip()}, "examples": examples(gs), "max_rows": ea.MAX_ROWS,
    }


async def setup(pool, set_id: str, recreate: bool = False, test: bool = False) -> dict:
    """질문용 프로필 하나를 만든다. 모델 · 크리덴셜 · 리전은 기준 프로필에서 복사한다(OCI 의 질문과 같은 기준)."""
    gs = ask_set(set_id)
    name, graph = profile_name(gs, test), pgx.graph_name(gs, test)
    if not await _graph_exists(pool, gs, test):
        raise pgx.PgxError(f"예제가 없습니다 — 먼저 예제를 생성하세요: {gs.label}")
    base = await ea._base_profile(pool)
    if not base:
        raise pgx.PgxError(f"기준 프로필({' · '.join(ea.BASE_PREFER)})이 없습니다 — NL2SQL 탭의 프로필이 먼저입니다.")
    had = await _existing(pool, name) is not None
    if had and not recreate:
        return {"created": [], "message": "질문용 프로필이 이미 있습니다.", "base_profile": base, "sql_executed": None}
    _, rows, _ = await eg._fetch(pool, """SELECT attribute_name, DBMS_LOB.SUBSTR(attribute_value, 4000, 1) AS v
FROM user_cloud_ai_profile_attributes WHERE profile_name = :p""", {"p": base})
    copied = {r["ATTRIBUTE_NAME"]: r["V"] for r in rows if r["ATTRIBUTE_NAME"] in ea._COPY and r["V"]}
    owner = (await select_ai.get_current_schema(pool)).upper()
    attrs = {**copied, "object_list": [{"owner": owner, "name": graph}], "comments": "true", "max_tokens": ea.MAX_TOKENS}
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            if had:
                await cur.execute("BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", {"p": name})
            await cur.execute("BEGIN DBMS_CLOUD_AI.CREATE_PROFILE(profile_name => :p, attributes => :a); END;", {"p": name, "a": json.dumps(attrs)})
    select_ai._PROFILE_MODEL_CACHE.pop(name, None)      # 다시 만들면 모델이 바뀌었을 수 있다
    shown = (f"BEGIN\n  DBMS_CLOUD_AI.CREATE_PROFILE(\n    profile_name => '{name}',\n"
             f"    attributes   => '{json.dumps(attrs, ensure_ascii=False, indent=2)}');\nEND;")
    # 화면에 보일 PL/SQL — 컴파트먼트 OCID 는 가린다(실행한 것은 가리지 않은 값)
    return {"created": [name], "message": f"질문용 프로필 생성 — {name} (기준 프로필 {base} 의 모델)", "base_profile": base,
            "sql_executed": eg.mask_text(shown)}


async def drop_profile(pool, set_id: str, test: bool = False) -> str | None:
    """그 세트의 질문용 프로필 삭제 — 예제를 삭제할 때 함께. 삭제한 이름(없었으면 None). 질문이 없는 세트는 아무 일도 하지 않는다."""
    gs = pgx.get_set(set_id)
    if gs.ask is None:
        return None
    name = profile_name(gs, test)
    if await _existing(pool, name) is None:
        return None
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", {"p": name})
    select_ai._PROFILE_MODEL_CACHE.pop(name, None)
    return name


async def generate(pool, gs: pgx.GraphSet, name: str, question: str, use_hint: bool = True, test: bool = False,
                   source: str = SOURCE, again=lambda: True) -> dict:
    """showsql 로 문장 생성 — 화면의 질문과 정확도 측정(`app/pgx_eval.py`)이 같이 쓴다. {sql(없으면 None), text, result, gen_ms, attempts}.

    문장을 만들지 못하면 한 번 더 묻는다 — 2026-12-25 측정: 채택한 예시도 열 번에 한 번쯤 생성에서 끝났다(같은 질문을 다시 물으면 된다).
    거름에 걸린 문장 · 실행 오류는 다시 묻지 않는다(틀린 문장을 숨기지 않는다). again() 이 False 면(측정 중지) 다시 묻지 않는다.
    """
    gen_ms, sql, r, text = 0, None, {}, ""
    for attempt in (1, 2):
        r = await select_ai.run_select_ai(pool, prompt(gs, question, use_hint, test), "showsql", name, source=source, log_question=question)
        gen_ms += r.get("elapsed_ms") or 0
        text = "" if r.get("error") else (r.get("result") or "").strip()
        sql = ea.extract_sql(text) if text else None
        if sql:
            break
        logger.warning("pgx ask 생성 실패(%s, %d번째): %s", name, attempt, redact(str(r.get("error") or text or "빈 답"))[:200])
        if not again():
            break
    return {"sql": sql, "text": text, "result": r, "gen_ms": gen_ms, "attempts": attempt}


# ── 묻기 ────────────────────────────────────────────────────────────────────
async def ask(pool, set_id: str, question: str, use_hint: bool = True, test: bool = False) -> dict:
    """질문 → showsql → 거름 → 실행. 단계(stage)는 generate · check · run · done — 앞의 셋은 거기서 멈춘 것이고 error 가 있다."""
    q = (question or "").strip()
    if not q:
        raise pgx.PgxError("질문을 입력하세요.")
    if len(q) > ea.MAX_QUESTION:
        raise pgx.PgxError(f"질문은 {ea.MAX_QUESTION}자까지입니다.")
    gs = ask_set(set_id)
    name = profile_name(gs, test)
    if await _existing(pool, name) is None:
        raise pgx.PgxError(f"질문용 프로필이 없습니다 — 먼저 생성하세요: {name}")
    g = await generate(pool, gs, name, q, use_hint, test)
    r, text, sql, gen_ms, attempt = g["result"], g["text"], g["sql"], g["gen_ms"], g["attempts"]
    out = {"set": gs.id, "mode": "pgq", "question": q, "profile": name, "model": r.get("model"), "hint_used": bool(use_hint),
           "gen_ms": gen_ms, "attempts": attempt, "log_id": r.get("log_id")}
    if not sql:
        if r.get("error"):
            return {**out, "stage": "generate", "error": redact(str(r["error"]))}
        return {**out, "stage": "generate", "error": text or "Select AI 가 문장을 만들지 못했습니다."}
    out["sql"] = sql
    why = check_sql(sql, gs, (await select_ai.get_current_schema(pool)).upper(), test)
    if why:
        return {**out, "stage": "check", "error": why}
    try:
        cols, rows, truncated, run_ms = await ea._execute(sql)
    except Exception as e:
        msg = ea._run_error(e)
        if "DPY-4011" in msg:      # 문장이 세션을 죽인 경우 — 2026-12-25 실측: GROUP BY LEAST(VERTEX_ID(a), VERTEX_ID(b)). 풀 밖 접속이라 다른 요청은 그대로다
            msg = f"DB 가 이 문장을 실행하는 도중 접속을 끊었습니다 — {msg}"
        logger.warning("pgx ask 실행 실패(%s): %s", name, msg)
        return {**out, "stage": "run", "error": msg}
    rows = [{c: pgx._cell(v) for c, v in row.items()} for row in rows]
    return {**out, "stage": "done", "columns": cols, "data": rows, "row_count": len(rows), "truncated": truncated, "run_ms": run_ms}
