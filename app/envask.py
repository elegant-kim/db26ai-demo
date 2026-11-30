"""
④ Property Graph · 질문 — OCI 환경을 자연어로 묻는다 (2026-11-30, 요청서 화면 5).

Select AI 프로필을 출처 × 방식마다 하나씩 둔다. 이름이 `ENV_` 로 시작한다 — NL2SQL 탭 셀렉트에서는 뺀다(그쪽은 결과를 가리지 않는다).
  ENV_SAMPLE_PGQ · ENV_REAL_PGQ — object_list = 그래프 ENV_GRAPH 하나 → Select AI 가 **SQL/PGQ** 를 만든다
  ENV_SAMPLE_SQL · ENV_REAL_SQL — object_list = 표 6개 → SQL
그래프와 표는 한 프로필에 섞을 수 없다(ORA-20000: Property graph objects cannot be specified along with other object types).
모델·크리덴셜·리전은 기준 프로필(OCI_SH_GPTOSS)에서 복사한다 — 코드에 OCID 를 적지 않는다.

2026-11-30 실측(샘플 6문항, showsql → 실행):
  그래프·안내문 없음 — Llama 3.3 1/6 · gpt-oss-120b 1~2/6 · Cohere Command A 0/6 이 의미상 정답.
    "VM" 이 RESOURCE_TYPE='Instance' 인 줄 모르고, 리소스 이름을 프로젝트 이름으로 찾고, REL_TYPE 을 거르지 않고,
    RESOURCE·LEVEL 같은 예약어를 그래프 변수로 써서 ORA-40957(missing variable name) 이 났다.
  그래프·안내문 붙임 — gpt-oss-120b 6/6 실행, 5/6 정답(Llama 4/6 실행).  표 — gpt-oss-120b 6/6 실행, 5/6 정답.
  → 그래프에는 주석 같은 설명이 붙지 않는다. 안내문(GRAPH_HINT)을 질문 뒤에 붙여 보내고, 화면에 그대로 보여 준다.
    AI_QUERY_LOG 에는 질문만 남긴다(source='ENV').

실행: showsql 로 문장만 받고 앱이 실행한다 — 결과를 가리려면(시연 모드) 앱이 행을 받아야 한다.
SELECT·WITH 한 문장, ENV_* 를 읽는 것만, 200행까지. 거름망은 check_sql — 표 프로필에는 enforce_object_list 도 건다.
그래프 프로필에 enforce_object_list=true 를 걸면 Select AI 가 모든 질문을 거부한다("…with the restriction of enforcing
the use of object list", 2026-11-30 실측 10/10) — 그래프 이름을 목록과 대조하지 못하는 듯하다. 그래서 그래프 쪽은 걸지 않는다.
"""
from __future__ import annotations

import json
import logging
import re
import time

from app import envgraph as eg
from app import select_ai
from app.redact import redact

logger = logging.getLogger(__name__)

MODES = ("pgq", "sql")
TABLES = ("ENV_RUN", "ENV_PROJECT", "ENV_RESOURCE", "ENV_RELATION", "ENV_CHANGE", "ENV_FINDING")
BASE_PREFER = ("OCI_SH_GPTOSS", "OCI_SH_PROFILE")
_COPY = ("provider", "credential_name", "region", "oci_compartment_id", "oci_endpoint_id", "oci_apiformat", "provider_endpoint", "model")
MAX_ROWS = 200
MAX_TOKENS = 8192
MAX_QUESTION = 400

GRAPH_HINT = """

[그래프 안내 — SQL/PGQ(GRAPH_TABLE … MATCH)로 답한다]
- 정점 OCI_RESOURCE: OCID, RESOURCE_TYPE, DISPLAY_NAME(리소스 이름), COMPARTMENT, LIFECYCLE_STATE, PROJECT_KEY, MANAGED_BY, IS_RUNNING(BOOLEAN)
- 정점 PROJECT: PROJECT_KEY(예: 'ai-lab'), NAME(한글 표시 이름). 간선 BELONGS_TO: 리소스 → 프로젝트
- 간선 RELATES: 리소스 → 리소스. REL_TYPE 마다 화살표 방향이 정해져 있다
  USES 쓰는 쪽 → 쓰이는 쪽 / ACL_ALLOWS 접속을 허용하는 DB → 허용받는 리소스 / GRANTS_ACCESS 정책 → 대상 / MANAGED_BY 리소스 → 관리하는 스택
  IN_SUBNET·IN_VCN·IN_VAULT 들어 있는 것 → 담은 것 / PROTECTED_BY 보호받는 것 → 보안 목록·NSG / ATTACHED_TO 붙은 것 → 본체 / IN_COMPARTMENT 리소스 → 컴파트먼트
- 관계를 물을 때는 IN_COMPARTMENT 를 뺀다(모든 리소스가 컴파트먼트로 이어져 답이 흐려진다)
- VM 은 RESOURCE_TYPE = 'Instance', DB 는 'AutonomousDatabase', 서브넷 'Subnet', VCN 'Vcn'
- 프로젝트는 PROJECT_KEY 로, 리소스는 DISPLAY_NAME 으로 찾는다
- "A 가 기대는 것" = A 에서 나가는 RELATES, "A 에 기대는 것·A 를 지우면 영향받는 것" = A 로 들어오는 RELATES 를 거슬러 간다
- 여러 단계 예 — "X 를 지우면 3단계 안에서 영향받는 것": MATCH (b IS OCI_RESOURCE) -[e IS RELATES WHERE e.REL_TYPE <> 'IN_COMPARTMENT']->{1,3} (a IS OCI_RESOURCE) WHERE a.DISPLAY_NAME = 'X' 의 b (DISTINCT)
- 변수 이름은 a, b, e 처럼 짧게 — RESOURCE·LEVEL·PROJECT 같은 예약어를 변수로 쓰지 않는다. 그래프 이름은 "스키마"."ENV_GRAPH" 처럼 따로 감싼다
- COUNT 같은 집계는 GRAPH_TABLE 밖에서 한다"""

TABLE_HINT = """

[표 안내 — Oracle SQL 로 답한다]
- 리소스 ENV_RESOURCE(DISPLAY_NAME 이 이름), 관계 ENV_RELATION(SRC_OCID → DST_OCID, REL_TYPE), 프로젝트 ENV_PROJECT(PROJECT_KEY 로 찾는다)
- VM 은 RESOURCE_TYPE = 'Instance', DB 는 'AutonomousDatabase'. 코드 밖(수작업) 리소스는 MANAGED_BY = 'manual'
- 점검 결과는 ENV_FINDING.RULE_KEY: EXPIRED(기한 지남), NO_PURPOSE(Purpose 없음), UNMANAGED(코드 밖), CROSS_PROJECT(다른 프로젝트 설정), RUNNING_COST(가동 비용), DRIFT(코드와 다름) — 기한·용도는 태그를 직접 읽지 말고 이 표를 쓴다
- 변경 이력은 ENV_CHANGE(RUN_ID 가 클수록 최근, CHANGE_TYPE = CREATED·UPDATED·DELETED) — 지워진 리소스는 ENV_RESOURCE 에 없으니 ENV_CHANGE 를 기준으로 LEFT JOIN 한다"""

HINTS = {"pgq": GRAPH_HINT, "sql": TABLE_HINT}


# ── 이름·안내 ────────────────────────────────────────────────────

def profile_name(source: str, mode: str) -> str:
    if source not in ("sample", "real") or mode not in MODES:
        raise eg.EnvError(f"잘못된 출처·방식: {source}/{mode}")
    return f"ENV_{source.upper()}_{mode.upper()}"


_DIGIT_BATCHIM = set("013678")      # 영·일·삼·육·칠·팔


def _has_batchim(word: str) -> bool:
    ch = (word or "").rstrip()[-1:] or "a"
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return ch in _DIGIT_BATCHIM
    return ch.lower() not in "aeiouy"      # 영문은 자음으로 끝나면 받침처럼 읽는다(main → 메인, web → 웹)


def josa(word: str, with_batchim: str, without: str) -> str:
    """예시 질문의 조사 — 리소스 이름이 데이터에서 오므로 을/를·이/가 를 골라 붙인다."""
    return with_batchim if _has_batchim(word) else without


# ── 생성된 문장 거르기 ───────────────────────────────────────────

_SQL_START = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
# 사전 뷰는 이름까지 맞춰 막는다 — `(?:DBA|ALL|USER)_\w+` 로 넓게 막았더니 LLM 이 지은 그래프 변수 `user_res` 가 걸렸다(2026-11-30, 20회 중 1회).
# 이 거름망은 읽기 전용과 주제(ENV_*)를 지키는 것이다 — 같은 계정의 NL2SQL 「SQL 직접 실행」 도 SELECT 는 다 받으니, 마지막 방어선은 결과 가림이다.
_FORBIDDEN = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|GRANT|REVOKE|TRUNCATE|BEGIN|DECLARE|EXECUTE|CALL)\b"
    r"|\bFOR\s+UPDATE\b|\bG?V\$|\bSYS\.|\bUTL_|\bDBMS_"
    r"|\b(?:DBA|CDB|ALL|USER)_(?:USERS|TABLES|TAB_\w+|OBJECTS|SOURCE|VIEWS|CREDENTIALS|CLOUD_\w+|ROLE_PRIVS|SYS_PRIVS|DB_LINKS|SCHEDULER_\w+|ERRORS|SEGMENTS)\b",
    re.IGNORECASE)


def extract_sql(text: str | None) -> str | None:
    """showsql 결과 → 실행할 문장. 실패하면 Select AI 가 'Sorry, unfortunately…' 로 시작하는 설명을 준다(그때는 None)."""
    t = (text or "").strip()
    return t.rstrip(";").strip() if _SQL_START.match(t) else None


def check_sql(sql: str) -> str | None:
    """앱이 실행해도 되는 문장인지 — 안 되면 그 이유. 'UPDATED'·'CREATED' 같은 값은 단어 경계로 걸리지 않는다."""
    s = (sql or "").strip().rstrip(";").strip()
    if not _SQL_START.match(s):
        return "SELECT·WITH 로 시작하는 문장만 실행합니다."
    if ";" in s:
        return "한 문장만 실행합니다."
    if "ENV_" not in s.upper():
        return "환경 표·그래프(ENV_*)를 읽지 않는 문장은 실행하지 않습니다."
    m = _FORBIDDEN.search(s)
    if m:
        return f"허용하지 않는 구문이 있어 실행하지 않았습니다: {m.group(0)}"
    return None


# ── 프로필 ──────────────────────────────────────────────────────

async def _existing(pool) -> dict[str, str]:
    _, rows, _ = await eg._fetch(pool, "SELECT profile_name, status FROM user_cloud_ai_profiles WHERE profile_name LIKE 'ENV\\_%' ESCAPE '\\'")
    return {r["PROFILE_NAME"]: r["STATUS"] for r in rows}


async def _base_profile(pool) -> str | None:
    _, rows, _ = await eg._fetch(pool, "SELECT profile_name FROM user_cloud_ai_profiles WHERE UPPER(status) = 'ENABLED'")
    names = {r["PROFILE_NAME"] for r in rows}
    return next((n for n in BASE_PREFER if n in names), None)


async def _owner(pool, source: str) -> str:
    if source == "sample":
        return (await select_ai.get_current_schema(pool)).upper()
    s = eg.real_schema()
    if not s:
        raise eg.EnvError("실제 환경이 꺼져 있습니다 — 설정 ENV_SCHEMA 가 비어 있습니다.")
    return s.upper()


async def _pick(pool, sql: str) -> str | None:
    """예시 질문에 넣을 이름 — 가림을 거쳐도 그대로인 것만(이름에 OCID·IP 가 든 리소스가 있다)."""
    try:
        _, rows, _ = await eg._fetch(pool, sql)
    except Exception as e:
        logger.warning("env ask 예시 고르기 실패: %s", redact(str(e)).splitlines()[0])
        return None
    for r in rows:
        v = r.get("N")
        if v and eg.mask_text(v) == v:
            return v
    return None


async def examples(pool, source: str) -> list[dict]:
    """예시 질문 — 리소스 이름은 데이터에서 고른다(이름을 코드에 적으면 수집이 바뀔 때 틀린 예시가 된다)."""
    t = eg.prefix(source)
    out = [{"mode": "pgq", "q": "지금 켜져 있는 VM 은?"}]
    used = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.dst_ocid
WHERE e.rel_type = 'USES' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if used:
        out.append({"mode": "pgq", "q": f"{used} {josa(used, '을', '를')} 쓰는 리소스는?"})
    acl = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.src_ocid
WHERE e.rel_type = 'ACL_ALLOWS' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if acl:
        out.append({"mode": "pgq", "q": f"{acl} {josa(acl, '이', '가')} 접속을 허용한 리소스는?"})
    vcn = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.dst_ocid
WHERE r.resource_type = 'Vcn' AND e.rel_type <> 'IN_COMPARTMENT' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if vcn:
        out.append({"mode": "pgq", "q": f"{vcn} {josa(vcn, '을', '를')} 지우면 3단계 안에서 영향받는 리소스는?"})
    proj = await _pick(pool, f"""SELECT a.project_key AS n FROM {t}env_relation e
JOIN {t}env_resource a ON a.ocid = e.src_ocid JOIN {t}env_resource b ON b.ocid = e.dst_ocid
WHERE e.rel_type IN ('USES', 'ACL_ALLOWS', 'GRANTS_ACCESS', 'MANAGED_BY', 'IN_SUBNET', 'IN_VAULT') AND a.project_key <> b.project_key
  AND a.project_key NOT IN ('system', 'unclassified') AND b.project_key NOT IN ('system', 'unclassified')
GROUP BY a.project_key ORDER BY COUNT(*) DESC, a.project_key FETCH FIRST 5 ROWS ONLY""")
    if proj:
        out.append({"mode": "pgq", "q": f"{proj} 프로젝트 리소스가 기대는 다른 프로젝트의 리소스는?"})
    out += [
        {"mode": "sql", "q": "프로젝트별 리소스 수와 켜져 있는 수는?"},
        {"mode": "sql", "q": "기한이 지난 리소스와 그 프로젝트는?"},
        {"mode": "sql", "q": "코드 밖(수작업) 리소스를 프로젝트별로 세어 줘"},
        {"mode": "sql", "q": "가장 최근 수집에서 생기거나 바뀌거나 지워진 리소스는?"},
    ]
    return out


async def meta(pool, source: str) -> dict:
    eg.prefix(source)
    have = await _existing(pool)
    profiles = [{"mode": m, "name": profile_name(source, m), "exists": profile_name(source, m) in have,
                 "status": have.get(profile_name(source, m))} for m in MODES]
    model = None
    if profiles[0]["exists"]:
        model = await select_ai.profile_model(pool, profiles[0]["name"])
    return {
        "source": source, "profiles": profiles, "ready": all(p["exists"] for p in profiles),
        "base_profile": await _base_profile(pool), "model": model,
        "hints": {m: HINTS[m].strip() for m in MODES}, "examples": await examples(pool, source),
        "max_rows": MAX_ROWS,
    }


async def setup(pool, source: str, recreate: bool = False) -> dict:
    """질문용 프로필 두 개(그래프·표)를 만든다. 모델·크리덴셜·리전은 기준 프로필에서 복사한다."""
    owner = await _owner(pool, source)
    base = await _base_profile(pool)
    if not base:
        raise eg.EnvError(f"기준 프로필({' · '.join(BASE_PREFER)})이 없습니다 — NL2SQL 탭의 프로필이 먼저입니다.")
    _, rows, _ = await eg._fetch(pool, """SELECT attribute_name, DBMS_LOB.SUBSTR(attribute_value, 4000, 1) AS v
FROM user_cloud_ai_profile_attributes WHERE profile_name = :p""", {"p": base})
    copied = {r["ATTRIBUTE_NAME"]: r["V"] for r in rows if r["ATTRIBUTE_NAME"] in _COPY and r["V"]}
    have = await _existing(pool)
    created, shown = [], []
    for mode in MODES:
        name = profile_name(source, mode)
        if name in have and not recreate:
            continue
        objects = [{"owner": owner, "name": "ENV_GRAPH"}] if mode == "pgq" else [{"owner": owner, "name": t} for t in TABLES]
        # max_tokens: gpt-oss-120b 는 추론에 토큰을 쓴다 — 기본 2048 이면 여러 단계 질문에서 "output token limit being reached"(2026-11-30 실측 2/4)
        attrs = {**copied, "object_list": objects, "comments": "true", "max_tokens": MAX_TOKENS}
        if mode == "sql":
            attrs["enforce_object_list"] = "true"      # 그래프 쪽에 걸면 전부 거부된다(위 설명)
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                if name in have:
                    await cur.execute("BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", {"p": name})
                await cur.execute("BEGIN DBMS_CLOUD_AI.CREATE_PROFILE(profile_name => :p, attributes => :a); END;",
                                  {"p": name, "a": json.dumps(attrs)})
        created.append(name)
        shown.append(f"BEGIN\n  DBMS_CLOUD_AI.CREATE_PROFILE(\n    profile_name => '{name}',\n"
                     f"    attributes   => '{json.dumps(attrs, ensure_ascii=False, indent=2)}');\nEND;")
    for mode in MODES:      # 다시 만들면 모델이 바뀌었을 수 있다
        select_ai._PROFILE_MODEL_CACHE.pop(profile_name(source, mode), None)
    msg = f"{' · '.join(created)} 를 만들었습니다 (기준 프로필 {base} 의 모델)" if created else "질문용 프로필이 이미 있습니다."
    # 화면에 보여 줄 PL/SQL — 크리덴셜·컴파트먼트 OCID 는 가린다(실행한 것은 가리지 않은 값)
    return {"created": created, "message": msg, "base_profile": base, "sql_executed": eg.mask_text("\n\n".join(shown)) or None}


# ── 묻기 ────────────────────────────────────────────────────────

def _cell(v):
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    return v


async def _execute(pool, sql: str) -> tuple[list[str], list[dict], bool, int]:
    """생성된 문장 실행 — 200행까지. 같은 이름의 열이 둘이면 뒤에 _2 를 붙인다(dict 로 바꾸면서 열이 사라지지 않게)."""
    t0 = time.time()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql)
            cols: list[str] = []
            for c in cur.description:
                name, i = c[0], 2
                while name in cols:
                    name, i = f"{c[0]}_{i}", i + 1
                cols.append(name)
            raw = await cur.fetchmany(MAX_ROWS + 1)
            rows = []
            for r in raw[:MAX_ROWS]:
                vals = [await v.read() if hasattr(v, "read") else v for v in r]
                rows.append({c: _cell(v) for c, v in zip(cols, vals, strict=True)})
    return cols, rows, len(raw) > MAX_ROWS, int((time.time() - t0) * 1000)


async def ask(pool, source: str, mode: str, question: str, mask: bool, use_hint: bool = True) -> dict:
    q = (question or "").strip()
    if not q:
        raise eg.EnvError("질문을 입력하세요.")
    if len(q) > MAX_QUESTION:
        raise eg.EnvError(f"질문은 {MAX_QUESTION}자까지입니다.")
    eg.prefix(source)
    name = profile_name(source, mode)
    if name not in await _existing(pool):
        raise eg.EnvError(f"질문용 프로필 {name} 이 없습니다 — [질문용 프로필 만들기] 를 먼저 누르세요.")
    hint = HINTS[mode] if use_hint else ""
    r = await select_ai.run_select_ai(pool, q + hint, "showsql", name, source="ENV", log_question=q)
    m = eg.mask_text if mask else (lambda x: x)
    out = {"source": source, "mode": mode, "question": q, "profile": name, "model": r.get("model"), "hint_used": bool(hint),
           "gen_ms": r.get("elapsed_ms"), "log_id": r.get("log_id"), "masked": mask}
    if r.get("error"):
        return {**out, "stage": "generate", "error": m(redact(str(r["error"])))}
    text = (r.get("result") or "").strip()
    sql = extract_sql(text)
    if not sql:
        return {**out, "stage": "generate", "error": m(text) or "Select AI 가 문장을 만들지 못했습니다."}
    out["sql"] = m(sql)      # 화면용 — 질문에 OCID 를 넣으면 문장에도 실린다. 실행은 가리지 않은 문장으로
    why = check_sql(sql)
    if why:
        return {**out, "stage": "check", "error": why}
    try:
        cols, rows, truncated, run_ms = await _execute(pool, sql)
    except Exception as e:
        msg = redact(str(e)).splitlines()[0]
        logger.warning("env ask 실행 실패(%s): %s", name, msg)
        return {**out, "stage": "run", "error": m(msg)}
    if mask:
        rows = [eg.mask_any(row) for row in rows]
    return {**out, "stage": "done", "columns": cols, "data": rows, "row_count": len(rows), "truncated": truncated, "run_ms": run_ms}
