import json
import logging
import re
import time

import oracledb

from app.redact import redact
from app.sqlsafe import ident, literal

logger = logging.getLogger(__name__)


async def _lob_to_str(value):
    """LOB 객체이면 문자열로 읽어서 반환하고, 아니면 그대로 반환한다."""
    if isinstance(value, oracledb.AsyncLOB):
        return await value.read()
    return value


_DEFAULT_PROFILE_CACHE: str | None = None
DEFAULT_PROFILE_PREFER = ("OCI_SH_GPTOSS",)   # 2026-12-25 기본 모델 = openai.gpt-oss-120b (OCI Generative AI, 오사카)


async def resolve_profile(pool, profile_name: str) -> str:
    """빈 profile_name 을 실제 프로필 이름으로 해석한다.

    2026-09-04 신설. `DBMS_CLOUD_AI.GENERATE` 에 빈 profile_name 을 넘기면 Oracle 이
    **세션 프로필**로 폴백하는데, `SET_PROFILE` 은 세션 단위이고 커넥션 풀은 요청마다
    다른 세션을 줄 수 있다. 그래서 `/api/set-profile` 을 호출해 둬도 다른 커넥션이
    배정되면 `ORA-20046: AI profile is not enabled in the session` 이 났다.
    로그에 남아 있던 간헐적 500 의 정체이며, 커넥션 풀 워밍으로 커넥션이 5개가 되면서
    발생 확률이 오히려 올라갔다.

    해석 순서: 인자 → `.env` 의 SELECT_AI_PROFILE → DB 의 첫 ENABLED 프로필(캐시).
    이렇게 항상 이름을 명시하면 세션 상태에 의존하지 않는다.
    """
    global _DEFAULT_PROFILE_CACHE

    if profile_name:
        return profile_name

    from app.config import settings
    if settings.SELECT_AI_PROFILE:
        return settings.SELECT_AI_PROFILE

    if _DEFAULT_PROFILE_CACHE:
        return _DEFAULT_PROFILE_CACHE

    profiles = await list_profiles(pool)
    enabled = [p["profile_name"] for p in profiles if (p.get("status") or "").upper() in ("", "ENABLED")]
    # 화면(stores/nl2sql.ts PREFER)과 같은 우선순위 — 알파벳 첫 프로필이 기본이 되면 비교용 모델(OCI_SH_COHERE)이 잡힌다
    for name in (DEFAULT_PROFILE_PREFER + tuple(enabled)):
        if name in enabled:
            _DEFAULT_PROFILE_CACHE = name
            return name
    return ""


async def ask_select_ai(pool, prompt: str, action: str, profile_name: str) -> str:
    """(하위 호환) 단발 GENERATE — 새 코드는 run_select_ai 를 쓴다. 이 함수도 로그를 남긴다."""
    r = await run_select_ai(pool, prompt, action, profile_name)
    if r.get("error"):
        raise RuntimeError(r["error"])
    return r["result"]


_PROFILE_MODEL_CACHE: dict[str, str] = {}


async def profile_model(pool, profile_name: str) -> str:
    """프로필의 model 속성(이력에 남길 모델명). 프로필당 한 번 읽고 캐시한다 — 프로필 속성은 시연 중 바뀌지 않는다."""
    if not profile_name:
        return ""
    if profile_name in _PROFILE_MODEL_CACHE:
        return _PROFILE_MODEL_CACHE[profile_name]
    model = ""
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT attribute_value FROM user_cloud_ai_profile_attributes "
                    "WHERE profile_name = :p AND attribute_name = 'model'", {"p": profile_name})
                row = await cur.fetchone()
                if row:
                    model = str(await _lob_to_str(row[0]) or "")
    except Exception as e:
        logger.warning("[select_ai] 프로필 model 조회 실패 (%s): %s", profile_name, e)
    _PROFILE_MODEL_CACHE[profile_name] = model
    return model


async def create_conversation(pool, title: str = "", retention_days: int = 7) -> str:
    """DBMS_CLOUD_AI.CREATE_CONVERSATION — 멀티턴 대화 객체(36자 GUID). 대화는 DB 에 남고 앱은 ID 만 들고 다닌다.

    2026-09-29 실측: 같은 conversation_id 를 `GENERATE(params => '{"conversation_id": …}')` 로 넘기면 **다른 풀 커넥션에서도**
    앞 질문을 이어받는다("그중 1위 제품만 월별로" → 앞 답의 제품명으로 WHERE 절). 세션 고정(SET_CONVERSATION_ID)이 필요 없다.
    """
    attrs = json.dumps({"title": title or "db26ai-demo", "retention_days": retention_days}, ensure_ascii=False)
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            out = cur.var(str)
            await cur.execute("BEGIN :cid := DBMS_CLOUD_AI.CREATE_CONVERSATION(attributes => :a); END;", {"cid": out, "a": attrs})
            return str(out.getvalue())


async def drop_conversation(pool, conversation_id: str) -> None:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("BEGIN DBMS_CLOUD_AI.DROP_CONVERSATION(conversation_id => :c, force => TRUE); END;", {"c": conversation_id})


_LOG_COLS = ("source", "profile_name", "action", "question", "generated_sql", "response_text", "status",
             "error_msg", "elapsed_ms", "conversation_id", "row_count", "model", "sql_id", "exec_id")


async def _insert_query_log(conn, **f) -> int | None:
    """AI_QUERY_LOG 한 행. 로그 실패가 본 호출을 깨면 안 되므로 예외는 삼키되 warning 은 남긴다(개발노하우 3.1)."""
    try:
        async with conn.cursor() as cur:
            out = cur.var(int)
            cols = ", ".join(_LOG_COLS)
            binds = ", ".join(f":{c}" for c in _LOG_COLS)
            vals = {c: f.get(c) for c in _LOG_COLS}
            for k in ("response_text", "error_msg"):
                if vals[k] is not None:
                    vals[k] = redact(str(vals[k]))[:4000]   # provider=google 오류문의 `?key=` (app/redact.py)
            await cur.execute(f"INSERT INTO ai_query_log ({cols}) VALUES ({binds}) RETURNING id INTO :out", {**vals, "out": out})
            await conn.commit()
            v = out.getvalue()
            return int(v[0] if isinstance(v, list) else v)
    except Exception as e:
        logger.warning("[select_ai] AI_QUERY_LOG 기록 실패: %s", e)
        return None


def _summarize_result(action: str, result: str | None) -> tuple[str | None, str | None, int | None]:
    """(generated_sql, response_text, row_count) — 이력 표에 보일 만큼만."""
    if result is None:
        return None, None, None
    text = str(result)
    if action in ("showsql",):
        return text, None, None
    if action == "runsql":
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return None, text[:4000], len(data)
        except (json.JSONDecodeError, TypeError):
            pass
    return None, text[:4000], None


async def run_select_ai(pool, prompt: str, action: str, profile_name: str, conversation_id: str = "",
                        source: str = "GENERATE", log_question: str | None = None) -> dict:
    """**모든 Select AI 호출이 거치는 한 곳** (PoC 확장 공통 원칙 5) — 프로필 해석 → GENERATE(대화 포함) → 이력 기록 → 결과.

    conversation_id 가 있으면 GENERATE 오버로드 1 의 `params` 로 넘긴다(세션 상태 없음, 풀 커넥션 무관).
    반환: result · elapsed_ms · log_id · conversation_id · model · profile_name, 실패 시 error(+ 같은 메타).
    log_question: 이력에 남길 질문(프롬프트에 안내문을 덧붙여 보낼 때 — ③ 질문 탭. 없으면 prompt 그대로).
    """
    profile = await resolve_profile(pool, profile_name)
    model = await profile_model(pool, profile)
    t0 = time.time()
    params = json.dumps({"conversation_id": conversation_id}) if conversation_id else None
    async with pool.acquire() as conn:
        try:
            async with conn.cursor() as cursor:
                if params:
                    await cursor.execute(
                        "SELECT DBMS_CLOUD_AI.GENERATE(prompt => :prompt, profile_name => :profile, action => :action, "
                        "attributes => NULL, params => :params) FROM dual",
                        {"prompt": prompt, "profile": profile, "action": action, "params": params})
                else:
                    await cursor.execute(
                        "SELECT DBMS_CLOUD_AI.GENERATE(prompt => :prompt, profile_name => :profile, action => :action) FROM dual",
                        {"prompt": prompt, "profile": profile, "action": action})
                row = await cursor.fetchone()
                result = await _lob_to_str(row[0]) if row else None
            elapsed_ms = int((time.time() - t0) * 1000)
            gen_sql, resp, rows = _summarize_result(action, result)
            log_id = await _insert_query_log(conn, source=source, profile_name=profile, action=action, question=log_question or prompt,
                                             generated_sql=gen_sql, response_text=resp, status="SUCCEEDED", elapsed_ms=elapsed_ms,
                                             conversation_id=conversation_id or None, row_count=rows, model=model)
            return {"result": result, "elapsed_ms": elapsed_ms, "log_id": log_id, "conversation_id": conversation_id,
                    "model": model, "profile_name": profile}
        except Exception as e:
            elapsed_ms = int((time.time() - t0) * 1000)
            log_id = await _insert_query_log(conn, source=source, profile_name=profile, action=action, question=log_question or prompt,
                                             status="FAILED", error_msg=str(e), elapsed_ms=elapsed_ms,
                                             conversation_id=conversation_id or None, model=model)
            return {"error": str(e), "elapsed_ms": elapsed_ms, "log_id": log_id, "conversation_id": conversation_id,
                    "model": model, "profile_name": profile}


async def list_profiles(pool, include_eval: bool = False) -> list:
    """이 스키마의 AI 프로필 — NL2SQL 셀렉트·기본 프로필 해석·헬스 건수.

    2026-11-28: DBA_CLOUD_AI_PROFILES 를 owner 없이 읽어 같은 DB 의 다른 스키마(PAF 실습 SAILAB_*) 프로필까지 셀렉트에 떴다 —
    고르면 그 프로필이 이 스키마에 없어 실패한다. 앱 스키마가 프로필의 주인이므로 USER_ 뷰만 본다.
    앱 chat 전용 프로필(settings.OCI_CHAT_PROFILE — object_list 없음, RAG·AWR 용)은 NL2SQL 에 쓰면 안 되니 뺀다.
    ③ 질문 탭 전용 프로필(ENV_*, app/envask.py)도 뺀다 — 실제 OCI 환경 표를 읽는데 NL2SQL 탭은 결과를 가리지 않는다(2026-11-30).
    Property Graph 예제의 질문용 프로필(GX_* · PYTEST_GX_*, app/pgxask.py)도 뺀다 — object_list 가 그래프라 NL2SQL 의 질문에는 맞지 않는다.
    정확도 측정용 프로필(EVAL_*, scripts/seed_eval_profiles.py)은 측정 화면(include_eval)에만 나온다.
    """
    from app.config import settings
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT profile_name, status FROM user_cloud_ai_profiles "
                                 "WHERE profile_name <> :chat AND profile_name NOT LIKE 'ENV\\_%' ESCAPE '\\' "
                                 "AND profile_name NOT LIKE 'GX\\_%' ESCAPE '\\' AND profile_name NOT LIKE 'PYTEST\\_GX\\_%' ESCAPE '\\' ORDER BY profile_name",
                                 {"chat": settings.OCI_CHAT_PROFILE})
            return [{"profile_name": row[0], "status": row[1]} for row in await cursor.fetchall()
                    if include_eval or not str(row[0]).startswith("EVAL_")]


async def set_profile(pool, profile_name: str) -> dict:
    """DBMS_CLOUD_AI.SET_PROFILE을 실행하여 세션 프로필을 설정한다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            try:
                await cursor.execute("""
                    BEGIN
                        DBMS_CLOUD_AI.SET_PROFILE(:profile_name);
                    END;
                """, {"profile_name": profile_name})
                return {"success": True, "profile_name": profile_name}
            except Exception as e:
                return {"success": False, "error": str(e)}


async def get_profile_attributes(pool, profile_name: str) -> dict:
    """프로필의 상세 속성을 DBA_CLOUD_AI_PROFILE_ATTRIBUTES에서 조회한다."""
    sql = """SELECT profile_name, attribute_name, attribute_value
FROM DBA_CLOUD_AI_PROFILE_ATTRIBUTES
WHERE profile_name = :profile_name"""
    sql_display = sql.replace(":profile_name", f"'{profile_name}'")

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    await cursor.execute(sql, {"profile_name": profile_name})
                except Exception:
                    # DBA 뷰 권한 없으면 user 뷰로 폴백
                    sql = """SELECT profile_name, attribute_name, attribute_value
FROM USER_CLOUD_AI_PROFILE_ATTRIBUTES
WHERE profile_name = :profile_name"""
                    sql_display = sql.replace(":profile_name", f"'{profile_name}'")
                    await cursor.execute(sql, {"profile_name": profile_name})

                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = []
                for row in rows:
                    row_dict = {}
                    for i, val in enumerate(row):
                        if hasattr(val, 'read'):
                            val = await _lob_to_str(val)
                        row_dict[columns[i]] = val
                    data.append(row_dict)
                return {
                    "sql_executed": sql_display,
                    "columns": columns,
                    "data": data,
                    "row_count": len(data),
                }
    except Exception as e:
        return {
            "sql_executed": sql_display,
            "columns": [],
            "data": [],
            "row_count": 0,
            "error": str(e),
        }


# 「환경 확인」 — Select AI 가 돌려면 세 가지가 맞아야 한다:
#   프로필(무엇을 보는가) · 네트워크 ACL(밖으로 나갈 수 있는가) · 크리덴셜(키가 있는가)
# 화면의 버튼 3개가 이 정의를 그대로 쓴다. 새 항목은 여기만 추가한다(정본).
ENV_QUERIES: dict[str, dict] = {
    "acl": {
        "label": "네트워크 ACL",
        # 없으면 GENERATE 가 ORA-24247 로 죽는다. 아웃바운드에 필요한 권한은 CONNECT·RESOLVE.
        # 실제 호스트명을 먼저 보여준다 — host='*' 인 DB 내부 계정 ACE 가 위로 올라오면
        # 정작 봐야 할 LLM 엔드포인트가 아래로 밀린다.
        "sql": """SELECT host, principal, privilege, grant_type, lower_port, upper_port
FROM   dba_host_aces
ORDER  BY CASE WHEN host = '*' THEN 2 ELSE 1 END, host, principal, privilege""",
        "fallback": """SELECT host, privilege, status, lower_port, upper_port
FROM   user_network_acl_privileges
ORDER  BY host, privilege""",
    },
    "credential": {
        "label": "LLM 크리덴셜",
        # API 키(password)는 어떤 뷰에도 노출되지 않는다 — 이름·사용자·활성 여부만 보인다.
        # ENABLED='TRUE' 는 "키가 유효하다"는 뜻이 아니다. 만료된 키도 TRUE 로 보인다
        # (2026-09-07 실측: 당시 GROQ_CRED 가 TRUE 인데 호출은 ORA-20404 로 실패 — Groq 는 2026-10-11 제거).
        # OCI$RESOURCE_PRINCIPAL 은 ADMIN 소유라 user_credentials 에 없다 — 부여받았으면 all_credentials 에 보인다(2026-11-28, OCI GenAI 전환)
        "sql": """SELECT credential_name, username, enabled, comments
FROM   user_credentials
UNION ALL
SELECT credential_name, username, enabled, 'Resource Principal — ' || owner || ' 소유, 이 스키마에 부여됨'
FROM   all_credentials
WHERE  credential_name = 'OCI$RESOURCE_PRINCIPAL'
ORDER  BY 1""",
        "fallback": None,
    },
}


async def _run_display_query(pool, sql: str, fallback: str | None = None) -> dict:
    """조회 SQL 을 실행해 화면 표준 형태(sql_executed/columns/data/row_count)로 돌려준다.

    권한 때문에 DBA_ 뷰가 막히면 fallback(USER_ 뷰)으로 한 번 더 시도한다.
    """
    sql_used = sql
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                try:
                    await cursor.execute(sql)
                except Exception as e:
                    if not fallback:
                        raise
                    logger.warning("환경 확인 조회 폴백: %s", e)
                    sql_used = fallback
                    await cursor.execute(fallback)

                columns = [col[0] for col in cursor.description]
                data = []
                for row in await cursor.fetchall():
                    row_dict = {}
                    for i, val in enumerate(row):
                        if hasattr(val, "read"):
                            val = await _lob_to_str(val)
                        row_dict[columns[i]] = val
                    data.append(row_dict)
                return {
                    "sql_executed": sql_used,
                    "columns": columns,
                    "data": data,
                    "row_count": len(data),
                }
    except Exception as e:
        return {
            "sql_executed": sql_used,
            "columns": [],
            "data": [],
            "row_count": 0,
            "error": str(e),
        }


async def get_env_info(pool, kind: str, profile_name: str = "") -> dict:
    """Select AI 환경 3종(profile · acl · credential) 중 하나를 조회한다."""
    if kind == "profile":
        return await get_profile_attributes(pool, profile_name)
    spec = ENV_QUERIES.get(kind)
    if not spec:
        return {
            "sql_executed": "",
            "columns": [],
            "data": [],
            "row_count": 0,
            "error": f"알 수 없는 확인 항목입니다: {kind}",
        }
    return await _run_display_query(pool, spec["sql"], spec.get("fallback"))


async def get_explain_plan(pool, sql: str) -> dict:
    """SQL 텍스트에 대한 EXPLAIN PLAN을 조회한다."""
    stripped = sql.strip().rstrip(';').strip()
    if not stripped.upper().startswith("SELECT"):
        return {"error": "SELECT 문만 실행계획을 조회할 수 있습니다."}

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                stmt_id = "CLAUDE_PLAN"
                # 기존 plan 삭제
                await cursor.execute(
                    "DELETE FROM plan_table WHERE statement_id = :sid",
                    {"sid": stmt_id}
                )
                # EXPLAIN PLAN 실행
                await cursor.execute(
                    f"EXPLAIN PLAN SET STATEMENT_ID = '{stmt_id}' FOR {stripped}"
                )
                # DBMS_XPLAN으로 결과 조회
                await cursor.execute("""
                    SELECT plan_table_output
                    FROM TABLE(DBMS_XPLAN.DISPLAY('PLAN_TABLE', :sid, 'TYPICAL'))
                """, {"sid": stmt_id})
                rows = await cursor.fetchall()
                plan_text = "\n".join(r[0] for r in rows if r[0] is not None)
                # 정리
                await cursor.execute(
                    "DELETE FROM plan_table WHERE statement_id = :sid",
                    {"sid": stmt_id}
                )
                await conn.commit()
                return {"plan": plan_text, "sql_used": stripped}
    except Exception as e:
        return {"error": str(e), "sql_used": stripped}


# Select AI 액션 7종 — 라우터의 VALID_ACTIONS 가 이것을 그대로 쓴다(정본 한 곳).
SELECT_AI_ACTIONS = ("runsql", "showsql", "narrate", "explainsql", "showprompt", "summarize", "chat")
_SELECT_AI_RE = re.compile(r"^SELECT\s+AI\b", re.IGNORECASE)
# `SELECT AI [액션] 질문` — 액션을 생략하면 runsql. 화면이 결과를 액션에 맞게 그리려고 둘을 분리해 돌려준다.
_SELECT_AI_PARTS_RE = re.compile(
    r"^SELECT\s+AI\s+(?:(" + "|".join(SELECT_AI_ACTIONS) + r")\b\s*)?(.*)$", re.IGNORECASE | re.DOTALL
)


async def execute_raw_sql(pool, sql: str, profile_name: str = "") -> dict:
    """사용자가 입력한 SQL을 실행하고 결과를 반환한다. SELECT 문만 허용.

    `SELECT AI <액션> <질문>` 축약구문은 DB 가 번역하지만 **그 세션에 프로필이 설정돼 있어야** 한다.
    풀 커넥션에는 없으므로 같은 커넥션에서 SET_PROFILE 을 먼저 부른다 — 안 그러면 일반 SELECT 로
    파싱돼 ORA-00923 (FROM keyword not found) 이 난다 (2026-09-07 실측, 화면의 「SQL 직접 실행」).
    """
    stripped = sql.strip().rstrip(';').strip()
    upper = stripped.upper()

    # SELECT 또는 SELECT AI만 허용
    if not upper.startswith("SELECT"):
        return {"error": "SELECT 문만 실행할 수 있습니다."}

    is_select_ai = bool(_SELECT_AI_RE.match(stripped))
    ai_action, ai_prompt = "", ""
    if is_select_ai:
        m = _SELECT_AI_PARTS_RE.match(stripped)
        ai_action = (m.group(1) or "runsql").lower() if m else "runsql"
        ai_prompt = (m.group(2) or "").strip() if m else ""
    if is_select_ai and not profile_name:
        return {"sql_executed": stripped, "error": "SELECT AI 구문은 AI 프로필이 필요합니다 — 페이지 우상단에서 프로필을 고르세요."}

    t0 = time.time()
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                if is_select_ai:
                    await cursor.execute("BEGIN DBMS_CLOUD_AI.SET_PROFILE(:p); END;", {"p": profile_name})
                await cursor.execute(stripped)
                columns = [col[0] for col in cursor.description]
                rows = await cursor.fetchall()
                data = []
                for row in rows:
                    row_dict = {}
                    for i, val in enumerate(row):
                        if hasattr(val, 'read'):
                            val = await _lob_to_str(val)
                        if hasattr(val, 'isoformat'):
                            val = val.isoformat()
                        row_dict[columns[i]] = val
                    data.append(row_dict)
                if is_select_ai:
                    resp = json.dumps(data, ensure_ascii=False, default=str) if ai_action == "runsql" else str((data[0] or {}).get(columns[0]) if data else "")
                    await _insert_query_log(conn, source="RAWSQL", profile_name=profile_name, action=ai_action, question=ai_prompt,
                                            response_text=resp, status="SUCCEEDED", elapsed_ms=int((time.time() - t0) * 1000),
                                            row_count=len(data) if ai_action == "runsql" else None,
                                            model=await profile_model(pool, profile_name))
                return {
                    "sql_executed": stripped,
                    "columns": columns,
                    "data": data,
                    "row_count": len(data),
                    "select_ai": is_select_ai,
                    "profile_name": profile_name if is_select_ai else "",
                    "select_ai_action": ai_action,
                    "select_ai_prompt": ai_prompt,
                }
    except Exception as e:
        if is_select_ai:
            try:
                async with pool.acquire() as conn:
                    await _insert_query_log(conn, source="RAWSQL", profile_name=profile_name, action=ai_action, question=ai_prompt,
                                            status="FAILED", error_msg=str(e), elapsed_ms=int((time.time() - t0) * 1000),
                                            model=await profile_model(pool, profile_name))
            except Exception as le:
                logger.warning("[select_ai] SELECT AI 실패 이력 기록 실패: %s", le)
        return {
            "sql_executed": stripped,
            "columns": [],
            "data": [],
            "row_count": 0,
            "error": str(e),
        }


async def get_current_schema(pool) -> str:
    """현재 접속 스키마를 반환한다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual")
            row = await cursor.fetchone()
            return row[0] if row else "UNKNOWN"


SCHEMA_COLUMNS_SQL = """SELECT column_name, data_type, nullable, data_length, data_precision, data_scale
  FROM all_tab_columns
 WHERE owner = :owner AND table_name = :tname
 ORDER BY column_id"""

SCHEMA_ANNOTATIONS_SQL = """SELECT column_name, annotation_value
  FROM all_annotations_usage
 WHERE object_name = :tname AND annotation_name = 'DISPLAY'"""


async def get_schema_info(pool, profile_name: str) -> dict:
    """프로필의 object_list에 등록된 테이블들의 컬럼 정보를 조회한다."""
    # 1) 프로필 속성에서 object_list 추출
    attrs = await get_profile_attributes(pool, profile_name)
    if attrs.get("error"):
        raise RuntimeError(attrs["error"])
    object_list = []
    for row in attrs.get("data", []):
        attr_name = row.get("ATTRIBUTE_NAME", "")
        attr_value = row.get("ATTRIBUTE_VALUE", "")
        if attr_name.lower() == "object_list" and attr_value:
            try:
                parsed = json.loads(attr_value) if isinstance(attr_value, str) else attr_value
                if isinstance(parsed, list):
                    object_list = parsed
                elif isinstance(parsed, dict) and ("owner" in parsed or "name" in parsed):
                    object_list.append(parsed)
            except (json.JSONDecodeError, TypeError):
                pass
        # 개별 object_list 항목 (object_list[0], object_list[1] 등)
        elif attr_name.lower().startswith("object_list[") and attr_value:
            try:
                parsed = json.loads(attr_value) if isinstance(attr_value, str) else attr_value
                if isinstance(parsed, dict):
                    object_list.append(parsed)
            except (json.JSONDecodeError, TypeError):
                pass

    if not object_list:
        return {"tables": [], "error": "프로필에 object_list가 없습니다."}

    # 2) 각 테이블의 컬럼 정보 조회
    tables = []
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            for obj in object_list:
                owner = obj.get("owner", "").upper()
                name = obj.get("name", "").upper()
                if not owner or not name:
                    continue
                try:
                    await cursor.execute(SCHEMA_COLUMNS_SQL, {"owner": owner, "tname": name})
                    cols = []
                    for r in await cursor.fetchall():
                        col_type = r[1]
                        if r[4] is not None:  # data_precision
                            col_type += f"({r[4]}" + (f",{r[5]}" if r[5] else "") + ")"
                        elif r[3] and r[1] in ("VARCHAR2", "CHAR", "RAW"):
                            col_type += f"({r[3]})"
                        cols.append({
                            "column_name": r[0],
                            "data_type": col_type,
                            "nullable": r[2],
                        })

                    # 행 수 조회
                    await cursor.execute("""
                        SELECT num_rows FROM all_tables
                        WHERE owner = :owner AND table_name = :tname
                    """, {"owner": owner, "tname": name})
                    row_count_row = await cursor.fetchone()
                    num_rows = row_count_row[0] if row_count_row else None

                    # Annotation 조회
                    table_annotation = None
                    col_annotations = {}
                    annotation_error = None
                    try:
                        await cursor.execute(SCHEMA_ANNOTATIONS_SQL, {"tname": name})
                        for arow in await cursor.fetchall():
                            aval = arow[1]
                            if hasattr(aval, 'read'):
                                aval = await _lob_to_str(aval)
                            if arow[0] is None:
                                table_annotation = aval
                            else:
                                col_annotations[arow[0]] = aval
                    except Exception as e:
                        logger.warning("annotation 조회 실패 %s.%s: %s", owner, name, redact(str(e).splitlines()[0]))
                        annotation_error = str(e)

                    # 컬럼에 annotation 추가
                    for col in cols:
                        col["annotation"] = col_annotations.get(col["column_name"])

                    tables.append({
                        "owner": owner,
                        "table_name": name,
                        "columns": cols,
                        "column_count": len(cols),
                        "num_rows": num_rows,
                        "annotation": table_annotation,
                        **({"annotation_error": annotation_error} if annotation_error else {}),
                    })
                except Exception as e:
                    tables.append({
                        "owner": owner,
                        "table_name": name,
                        "columns": [],
                        "column_count": 0,
                        "num_rows": None,
                        "error": str(e),
                    })

    return {"tables": tables, "queries": [SCHEMA_COLUMNS_SQL, SCHEMA_ANNOTATIONS_SQL]}


async def get_annotations(pool, owner: str, table_name: str) -> list:
    """테이블/컬럼의 annotation을 조회한다."""
    annotations = []
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute("""
                    SELECT column_name, annotation_name, annotation_value
                    FROM all_annotations_usage
                    WHERE object_name = :tname AND object_type = 'TABLE'
                    ORDER BY column_name NULLS FIRST, annotation_name
                """, {"tname": table_name.upper()})
                for row in await cursor.fetchall():
                    val = row[2]
                    if hasattr(val, 'read'):
                        val = await _lob_to_str(val)
                    annotations.append({
                        "column_name": row[0],  # None이면 테이블 레벨
                        "annotation_name": row[1],
                        "annotation_value": val,
                    })
    except Exception:
        pass
    return annotations


# 「실행 쿼리 확인」 — 앱 스키마가 파싱한 Select AI 문장만. 문장에는 bind 자리만 있고 값은 없다.
RECENT_SQL = """SELECT sql_text, TO_CHAR(last_active_time, 'HH24:MI:SS') AS exec_time,
       executions, ROUND(elapsed_time / 1000, 1) AS total_ms
  FROM v$sql
 WHERE parsing_schema_name = SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA')
   AND (UPPER(sql_text) LIKE '%DBMS_CLOUD_AI.%' OR UPPER(sql_text) LIKE 'SELECT AI %')
   AND UPPER(sql_text) NOT LIKE '%V$SQL%'
   AND UPPER(sql_text) NOT LIKE '%ENV\\_%' ESCAPE '\\'
 ORDER BY last_active_time DESC
 FETCH FIRST 10 ROWS ONLY"""


async def query_nl2sql_recent_sql(pool) -> dict:
    """V$SQL 에서 Select AI 호출(DBMS_CLOUD_AI · SELECT AI)의 최근 문장. 실패는 error 로."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            try:
                await cur.execute(RECENT_SQL)
                columns = [d[0] for d in cur.description]
                data = [{c: (await _lob_to_str(v) if hasattr(v, "read") else v) for c, v in zip(columns, row, strict=True)}
                        for row in await cur.fetchall()]
                return {"columns": columns, "data": data, "row_count": len(data), "sql_executed": RECENT_SQL}
            except Exception as e:
                logger.warning("V$SQL 조회 실패(nl2sql): %s", redact(str(e).splitlines()[0]))
                return {"error": str(e), "sql_executed": RECENT_SQL}


# 대화(멀티턴) 객체에 DB 가 쌓아 둔 프롬프트 — 열 이름은 ALL_TAB_COLUMNS 로 확인 (2026-12-25)
CONVERSATION_PROMPTS_SQL = """SELECT prompt_action, profile_name,
       DBMS_LOB.SUBSTR(prompt, 500, 1) AS prompt,
       DBMS_LOB.SUBSTR(prompt_response, 300, 1) AS response,
       TO_CHAR(SYS_EXTRACT_UTC(created), 'YYYY-MM-DD"T"HH24:MI:SS"Z"') AS created
  FROM user_cloud_ai_conversation_prompts
 WHERE conversation_id = :cid
 ORDER BY created"""


async def get_conversation_prompts(pool, conversation_id: str) -> dict:
    """지금 대화에 쌓인 프롬프트 목록 (USER_CLOUD_AI_CONVERSATION_PROMPTS, 최대 50건 — 최근 것부터 남긴다)."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(CONVERSATION_PROMPTS_SQL, {"cid": conversation_id})
            cols = [d[0] for d in cur.description]
            rows = [{c: (await _lob_to_str(v) if hasattr(v, "read") else v) for c, v in zip(cols, row, strict=True)}
                    for row in await cur.fetchall()]
    return {"count": len(rows), "prompts": rows[-50:], "sql_executed": CONVERSATION_PROMPTS_SQL}


def annotation_items(annotation_set) -> list[tuple[str | None, str, str | None, str]]:
    """annotation 세트를 (owner, 테이블, 컬럼 또는 None, 설명) 목록으로. 이름이 틀리면 ValueError.

    ALTER TABLE 은 이름을 bind 로 받지 않는다 — DDL 을 한 줄이라도 실행하기 전에 전부 거른다.
    """
    if not isinstance(annotation_set, dict):
        raise ValueError("annotation_set 은 {테이블: {컬럼: 설명}} 모양이어야 합니다.")
    items: list[tuple[str | None, str, str | None, str]] = []
    for table_name, columns in annotation_set.items():
        table = ident(table_name, "테이블 이름")
        if not isinstance(columns, dict):
            raise ValueError(f"테이블의 설명은 {{컬럼: 설명}} 모양이어야 합니다 — {table}")
        owner = ident(columns["_owner"], "소유자 이름") if columns.get("_owner") else None
        for col_name, desc in columns.items():
            if col_name.startswith("_") and col_name != "_table":
                continue
            column = None if col_name == "_table" else ident(col_name, "컬럼 이름")
            if not desc:
                continue
            if not isinstance(desc, str):
                raise ValueError(f"설명은 글이어야 합니다 — {table}.{column or '(table)'}")
            items.append((owner, table, column, desc))
    return items


def annotation_ddl(fqn: str, column: str | None, desc: str | None) -> str:
    """Display annotation 한 건의 DDL. desc 가 None 이면 DROP, 아니면 ADD."""
    clause = "DROP Display" if desc is None else f"ADD Display '{literal(desc)}'"
    if column is None:
        return f"ALTER TABLE {fqn} ANNOTATIONS ({clause})"
    return f"ALTER TABLE {fqn} MODIFY ({column} ANNOTATIONS ({clause}))"


async def _current_schema(cursor) -> str:
    await cursor.execute("SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual")
    return (await cursor.fetchone())[0]


async def apply_annotations(pool, annotation_set: dict) -> dict:
    """annotation 세트를 DB에 일괄 적용한다. 이름이 틀리면 아무것도 실행하지 않고 ValueError."""
    items = annotation_items(annotation_set)
    applied = []
    errors = []
    statements = []   # 실행에 성공한 DDL — 화면이 그대로 보인다
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            current_schema = await _current_schema(cursor)
            for owner, table, column, desc in items:
                fqn = f"{owner or current_schema}.{table}"
                label = f"{fqn}.{column}" if column else f"{fqn} (table)"
                # ADD 는 덮어쓰지 않고 한 행을 더 만든다 — 먼저 DROP. 붙어 있지 않으면 DROP 이 실패하는 것이 정상이다
                drop = annotation_ddl(fqn, column, None)
                try:
                    await cursor.execute(drop)
                    statements.append(drop)
                except Exception as e:
                    msg = str(e).splitlines()[0]
                    if "ORA-11553" not in msg:
                        logger.warning("annotation DROP 실패 %s: %s", label, redact(msg))
                add = annotation_ddl(fqn, column, desc)
                try:
                    await cursor.execute(add)
                    statements.append(add)
                    applied.append(label)
                except Exception as e:
                    logger.warning("annotation 적용 실패 %s: %s", label, redact(str(e).splitlines()[0]))
                    errors.append(f"{label}: {e}")
            await conn.commit()

    return {"success": bool(applied) or not errors, "applied_count": len(applied), "error_count": len(errors),
            "errors": errors[:10], "statements": statements}


async def remove_annotations(pool, table_names: list, owner: str = None) -> dict:
    """지정된 테이블들의 annotation을 일괄 제거한다. 이름이 틀리면 아무것도 실행하지 않고 ValueError."""
    if not isinstance(table_names, list):
        raise ValueError("table_names 는 목록이어야 합니다.")
    tables = [ident(t, "테이블 이름") for t in table_names]
    owner = ident(owner, "소유자 이름") if owner else None
    removed = 0
    errors = []
    statements = []
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            if not owner:
                owner = await _current_schema(cursor)

            for table in tables:
                fqn = f"{owner}.{table}"
                # 테이블 레벨. 실패를 삼키지 않는다 — 2026-10-11: 옛 번들이 owner='ADMIN' 을 보내 ORA-00942 가 났는데
                # 여기서 pass 하고 응답은 success=true, removed_count=0 이라 화면이 "제거 완료 (0건)" 이라고 했다.
                drop = annotation_ddl(fqn, None, None)
                try:
                    await cursor.execute(drop)
                    statements.append(drop)
                    removed += 1
                except Exception as e:
                    msg = str(e).splitlines()[0]
                    if "ORA-11553" in msg:   # 테이블에 DISPLAY 가 없다 — 지울 게 없는 것이지 실패가 아니다
                        pass
                    else:
                        logger.warning("annotation 제거 실패 %s (table): %s", fqn, redact(msg))
                        errors.append(f"{fqn} (table): {msg}")

                # 컬럼 레벨: 먼저 Display annotation이 있는 컬럼 조회
                try:
                    await cursor.execute("""
                        SELECT DISTINCT column_name FROM all_annotations_usage
                        WHERE object_name = :tname AND column_name IS NOT NULL
                        AND annotation_name = 'DISPLAY'
                    """, {"tname": table})
                    cols = await cursor.fetchall()
                    for (col_name,) in cols:
                        try:
                            drop = annotation_ddl(fqn, ident(col_name, "컬럼 이름"), None)
                            await cursor.execute(drop)
                            statements.append(drop)
                            removed += 1
                        except Exception as e:
                            logger.warning("annotation 제거 실패 %s.%s: %s", fqn, col_name, redact(str(e).splitlines()[0]))
                            errors.append(f"{fqn}.{col_name}: {e}")
                except Exception as e:
                    logger.warning("annotation 조회 실패 %s: %s", fqn, redact(str(e).splitlines()[0]))
                    errors.append(f"{table}: {e}")

            await conn.commit()

    # 하나도 못 지웠는데 오류가 있으면 실패다 — 성공 카운트는 실제 성공분만 센다(개발노하우 3.1)
    return {"success": removed > 0 or not errors, "removed_count": removed, "error_count": len(errors),
            "errors": errors[:5], "statements": statements}
