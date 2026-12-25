"""
합성 데이터 — `DBMS_CLOUD_AI.GENERATE_SYNTHETIC_DATA` 로 빈 테이블에 LLM 이 행을 채운다 (① NL2SQL › 합성 데이터, 2026-12-25).

- 대상은 **앱이 실행마다 만들고 지우는 데모 테이블 둘**(부모 · 자식, FK · CHECK · COMMENT). 요청에서 테이블 이름을 받지 않는다.
- 단계마다 `emit(step)` 으로 알린다(app/sse.py). 단계 = productivity 와 같은 모양 + kind.
- 호출마다 Oracle 이 `USER_LOAD_OPERATIONS` 한 줄과 `SYNTHETIC_DATA$<id>_STATUS` 테이블을 남긴다. 정리는 **이 실행이 만든 것만**
  (실행 전 목록에 없고, 상태 테이블이 데모 테이블을 가리키는 것) `DBMS_CLOUD.DELETE_OPERATION` 으로 삭제한다 —
  그 호출이 상태 테이블까지 삭제한다(2026-12-25 실측).
- 접속은 풀 밖 단독 접속 둘(생성 호출이 수십 초 걸릴 수 있다). 화면이 끊겨도 정리까지 돈다(라우터가 cancel_on_disconnect=False).
"""

import asyncio
import json
import logging
import re
import time

from app.database import connect_standalone
from app.redact import redact
from app.sqlsafe import literal

logger = logging.getLogger(__name__)

PREFIX = "DEMO_SYN_"
TEST_PREFIX = "PYTEST_SYN_"       # 통합 테스트 전용 한 벌
MAX_PARENT_ROWS = 20
MAX_CHILD_ROWS = 50
MAX_PROMPT = 300
DEFAULT_PROMPT = "모든 글자 값은 한국어로 만든다. 금액은 원 단위 정수로 만든다."
CALL_TIMEOUT_MS = 180000
BUSY_MESSAGE = "다른 합성 데이터 생성이 실행 중입니다. 끝난 뒤 다시 실행하세요."
REGIONS = ("서울", "부산", "대구", "광주", "대전")

_LOCK = asyncio.Lock()            # 테이블 이름이 고정이라 한 번에 하나
_STATUS_TABLE = re.compile(r"^SYNTHETIC_DATA\$\d+_STATUS$")


def busy() -> bool:
    return _LOCK.locked()


def table_names(prefix: str = PREFIX) -> tuple[str, str]:
    """(부모, 자식) 테이블 이름."""
    return f"{prefix}STORE", f"{prefix}VISIT"


def ddl_statements(prefix: str = PREFIX) -> list[str]:
    """CREATE TABLE 둘 + COMMENT — 화면에 보이는 문장이 실행하는 문장이다."""
    store, visit = table_names(prefix)
    regions = ", ".join(f"'{r}'" for r in REGIONS)
    comments = [
        (f"TABLE {store}", "커피 전문점 지점"),
        (f"COLUMN {store}.store_id", "지점 번호"),
        (f"COLUMN {store}.store_name", "지점 이름 (한국어, 예: 강남역점)"),
        (f"COLUMN {store}.region", "지점이 있는 도시"),
        (f"TABLE {visit}", "커피 전문점의 고객 방문 · 결제 기록"),
        (f"COLUMN {visit}.visit_id", "방문 번호"),
        (f"COLUMN {visit}.store_id", "방문한 지점 번호"),
        (f"COLUMN {visit}.visit_date", "방문일 (2026년)"),
        (f"COLUMN {visit}.amount", "결제 금액 (원, 3000 ~ 50000 의 정수)"),
        (f"COLUMN {visit}.memo", "방문 메모 (한국어 한 문장)"),
    ]
    return [
        f"""CREATE TABLE {store} (
    store_id   NUMBER(6) CONSTRAINT {store}_PK PRIMARY KEY,
    store_name VARCHAR2(40 CHAR) NOT NULL,
    region     VARCHAR2(10 CHAR) NOT NULL CONSTRAINT {store}_CK CHECK (region IN ({regions}))
)""",
        f"""CREATE TABLE {visit} (
    visit_id   NUMBER(6) CONSTRAINT {visit}_PK PRIMARY KEY,
    store_id   NUMBER(6) NOT NULL CONSTRAINT {visit}_FK REFERENCES {store} (store_id),
    visit_date DATE NOT NULL,
    amount     NUMBER(9) NOT NULL CONSTRAINT {visit}_CK CHECK (amount > 0),
    memo       VARCHAR2(100 CHAR)
)""",
        *[f"COMMENT ON {target} IS '{literal(text)}'" for target, text in comments],
    ]


def object_list(schema: str, rows_parent: int, rows_child: int, user_prompt: str, prefix: str = PREFIX) -> list[dict]:
    """GENERATE_SYNTHETIC_DATA 의 object_list — 지시문은 테이블마다 넣는다(비었으면 뺀다)."""
    out = []
    for name, count in zip(table_names(prefix), (rows_parent, rows_child), strict=True):
        item = {"owner": schema, "name": name, "record_count": count}
        if user_prompt.strip():
            item["user_prompt"] = user_prompt.strip()
        out.append(item)
    return out


_GENERATE_SQL = """BEGIN
  DBMS_CLOUD_AI.GENERATE_SYNTHETIC_DATA(
    profile_name => :profile_name,
    object_list  => :object_list,
    params       => :params);
END;"""


def display_call(profile_name: str, objects: list[dict], params: str) -> str:
    """화면에 보이는 문장 — 실행은 같은 문장에 bind 로 한다."""
    body = ",\n".join("      " + json.dumps(o, ensure_ascii=False) for o in objects)
    return (_GENERATE_SQL.replace(":profile_name", f"'{literal(profile_name)}'")
            .replace(":object_list", f"'[\n{literal(body)}\n    ]'")
            .replace(":params", f"'{literal(params)}'"))


def object_of(name: str) -> str:
    """상태 테이블의 NAME('"스키마"."테이블"')에서 테이블 이름."""
    return str(name or "").split(".")[-1].strip().strip('"').upper()


def owned_operations(before_ids: set, operations: list[dict], targets: dict[str, list[str]], ours: tuple, sid: int) -> list[dict]:
    """정리할 load operation 고르기 — 이 실행이 만든 것만.

    실행 전에 없던 SYNTHETIC_DATA 작업 가운데, 상태 테이블이 가리키는 테이블이 전부 데모 테이블인 것.
    상태 테이블에 줄이 없으면 생성을 부른 세션(SID)의 것만. targets = {상태 테이블: [NAME, …]}
    """
    out = []
    for op in operations:
        if op.get("ID") in before_ids or op.get("TYPE") != "SYNTHETIC_DATA":
            continue
        names = {object_of(n) for n in targets.get(op.get("STATUS_TABLE") or "", []) if n}
        if names:
            if names <= set(ours):
                out.append(op)
        elif op.get("SID") == sid:
            out.append(op)
    return out


def _first_line(e: Exception) -> str:
    return (str(e).splitlines() or ["?"])[0]


async def _exec(conn, sql: str, binds: dict | None = None) -> int:
    start = time.perf_counter()
    with conn.cursor() as cursor:
        await cursor.execute(sql, binds or {})
    return int((time.perf_counter() - start) * 1000)


async def _rows(conn, sql: str, binds: dict | None = None) -> dict:
    """{columns, rows[{열: 값}]}"""
    with conn.cursor() as cursor:
        await cursor.execute(sql, binds or {})
        columns = [d[0] for d in cursor.description]
        rows = []
        for row in await cursor.fetchall():
            item = {}
            for col, val in zip(columns, row, strict=True):
                if hasattr(val, "read"):
                    val = await val.read()
                item[col] = val
            rows.append(item)
    return {"columns": columns, "rows": rows}


async def _operations(conn) -> list[dict]:
    return (await _rows(conn, 'SELECT id, type, sid, status, status_table FROM user_load_operations ORDER BY id'))["rows"]


async def _targets(conn, operations: list[dict]) -> dict[str, list[str]]:
    """상태 테이블마다 가리키는 객체 이름. 이름 모양이 아닌 것 · 읽지 못한 것은 뺀다."""
    out: dict[str, list[str]] = {}
    for op in operations:
        table = op.get("STATUS_TABLE") or ""
        if not _STATUS_TABLE.match(table):
            continue
        try:
            out[table] = [r["NAME"] for r in (await _rows(conn, f'SELECT name FROM "{table}"'))["rows"]]
        except Exception as e:
            logger.warning("합성 데이터 상태 테이블 조회 실패(%s): %s", table, redact(_first_line(e)))
    return out


async def _generation_status(conn, before_ids: set, ours: tuple, sid: int) -> dict | None:
    """이 실행의 상태 테이블 내용(테이블 · 상태 · 적재 건수 · 오류) — 화면의 생성 단계에 싣는다."""
    try:
        operations = await _operations(conn)
        mine = owned_operations(before_ids, operations, await _targets(conn, operations), ours, sid)
        rows: list[dict] = []
        columns = ["NAME", "STATUS", "ROWS_LOADED", "ERROR_MESSAGE"]
        for op in mine:
            table = op.get("STATUS_TABLE") or ""
            if _STATUS_TABLE.match(table):
                got = await _rows(conn, f'SELECT name, status, rows_loaded, error_message FROM "{table}" ORDER BY id')
                rows += [{**r, "NAME": object_of(r["NAME"])} for r in got["rows"]]
        return {"columns": columns, "rows": rows} if rows else None
    except Exception as e:
        logger.warning("합성 데이터 생성 상태 조회 실패: %s", redact(_first_line(e)))
        return None


async def _drop_tables(conn, prefix: str) -> list[str]:
    """데모 테이블 둘을 삭제한다(자식 먼저). 실패한 것의 오류를 돌려준다."""
    errors = []
    for table in reversed(table_names(prefix)):
        try:
            await _exec(conn, f"DROP TABLE {table} PURGE")
        except Exception as e:
            if "ORA-00942" not in str(e):
                logger.warning("데모 테이블 %s 삭제 실패: %s", table, redact(_first_line(e)))
                errors.append(f"{table}: {_first_line(e)}")
    return errors


async def _cleanup(conn, before_ids: set | None, prefix: str, sid: int) -> tuple[list[str], list[str]]:
    """데모 테이블과 이 실행의 load operation · 상태 테이블 삭제 → (삭제한 것, 오류)."""
    done: list[str] = []
    errors = await _drop_tables(conn, prefix)
    if not errors:
        done += list(table_names(prefix))
    if before_ids is None:
        return done, errors       # 생성 호출 전에 끝났다
    try:
        operations = await _operations(conn)
        for op in owned_operations(before_ids, operations, await _targets(conn, operations), table_names(prefix), sid):
            await _exec(conn, "BEGIN DBMS_CLOUD.DELETE_OPERATION(:id); END;", {"id": op["ID"]})
            done.append(op.get("STATUS_TABLE") or f"load operation {op['ID']}")
    except Exception as e:
        logger.warning("합성 데이터 상태 테이블 삭제 실패: %s", redact(_first_line(e)))
        errors.append(_first_line(e))
    return done, errors


async def _close(conn) -> None:
    try:
        await conn.rollback()
        await conn.close()
    except Exception as e:
        logger.warning("합성 데이터 접속 닫기 실패: %s", redact(_first_line(e)))


class _Steps:
    def __init__(self, emit):
        self.emit = emit
        self.steps: list[dict] = []

    async def add(self, kind: str, description: str, *, sql: str | None = None, ok: bool = True, elapsed_ms: int | None = None,
                  result: dict | None = None, error: str | None = None) -> None:
        step = {"no": len(self.steps) + 1, "kind": kind, "description": description, "sql": sql, "success": ok,
                "state": "ok" if ok else "fail", "elapsed_ms": elapsed_ms, "result": result, "error": error}
        self.steps.append(step)
        await self.emit(step)


async def run_synth(emit, profile_name: str, rows_parent: int, rows_child: int, user_prompt: str, prefix: str = PREFIX) -> dict:
    """테이블 생성 → 생성 호출 → 부모 · 자식 조회 → 제약 확인 → 삭제. 돌려주는 값 = {steps, summary}."""
    if _LOCK.locked():
        raise RuntimeError(BUSY_MESSAGE)
    async with _LOCK:
        run = _Steps(emit)
        store, visit = table_names(prefix)
        summary = {"parent_rows": 0, "child_rows": 0, "orphans": None, "violations": None, "gen_ms": None, "generated": False}
        mon = await connect_standalone(call_timeout_ms=60000)
        gen = None
        before_ids: set | None = None
        sid = -1
        try:
            gen = await connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS, keepalive_min=1)
            who = (await _rows(gen, "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') AS owner, "
                                    "TO_NUMBER(SYS_CONTEXT('USERENV', 'SID')) AS sid FROM dual"))["rows"][0]
            sid = int(who["SID"])

            await _drop_tables(mon, prefix)      # 앞선 실행이 남긴 것
            statements = ddl_statements(prefix)
            start = time.perf_counter()
            for statement in statements:
                await _exec(mon, statement)
            await run.add("create", "테이블 생성 — 부모 · 자식 · COMMENT", sql=";\n\n".join(statements) + ";",
                          elapsed_ms=int((time.perf_counter() - start) * 1000))

            objects = object_list(who["OWNER"], rows_parent, rows_child, user_prompt, prefix)
            params = json.dumps({"comments": True})
            before_ids = {op["ID"] for op in await _operations(mon)}
            call = display_call(profile_name, objects, params)
            start = time.perf_counter()
            error = None
            try:
                await _exec(gen, _GENERATE_SQL, {"profile_name": profile_name,
                                                 "object_list": json.dumps(objects, ensure_ascii=False), "params": params})
                await gen.commit()
            except Exception as e:
                error = redact(str(e))
                logger.warning("합성 데이터 생성 실패: %s", redact(_first_line(e)))
            summary["gen_ms"] = int((time.perf_counter() - start) * 1000)
            summary["generated"] = error is None
            await run.add("generate", f"생성 호출 — {profile_name}", sql=call, ok=error is None, elapsed_ms=summary["gen_ms"],
                          error=error, result=await _generation_status(mon, before_ids, (store, visit), sid))

            # 생성이 실패해도 들어간 행이 있을 수 있어 조회와 확인은 한다
            for kind, table, key, label in (("parent", store, "store_id", "parent_rows"), ("child", visit, "visit_id", "child_rows")):
                sql = f"SELECT * FROM {table} ORDER BY {key}"
                start = time.perf_counter()
                result = await _rows(mon, sql)
                summary[label] = len(result["rows"])
                await run.add(kind, f"{table} 조회 — {len(result['rows'])}건", sql=sql, result=result,
                              elapsed_ms=int((time.perf_counter() - start) * 1000))

            regions = ", ".join(f"'{r}'" for r in REGIONS)
            check_sql = f"""SELECT
  (SELECT COUNT(*) FROM {visit} v
    WHERE NOT EXISTS (SELECT 1 FROM {store} s WHERE s.store_id = v.store_id)) AS orphans,
  (SELECT COUNT(*) FROM {store} WHERE region NOT IN ({regions}))
  + (SELECT COUNT(*) FROM {visit} WHERE amount <= 0) AS violations
FROM dual"""
            start = time.perf_counter()
            check = await _rows(mon, check_sql)
            summary["orphans"] = check["rows"][0]["ORPHANS"]
            summary["violations"] = check["rows"][0]["VIOLATIONS"]
            await run.add("check", "제약 확인 — FK 가 끊긴 행 · CHECK 위반", sql=check_sql, result=check,
                          ok=not (summary["orphans"] or summary["violations"]),
                          elapsed_ms=int((time.perf_counter() - start) * 1000))
        finally:
            start = time.perf_counter()
            try:
                removed, errors = await _cleanup(mon, before_ids, prefix, sid)
                await run.add("cleanup", f"삭제 — {', '.join(removed) or '없음'}", ok=not errors, error="\n".join(errors) or None,
                              sql="\n".join([f"DROP TABLE {visit} PURGE;", f"DROP TABLE {store} PURGE;",
                                             "BEGIN DBMS_CLOUD.DELETE_OPERATION(:id); END;  -- 이 실행의 상태 테이블"]),
                              elapsed_ms=int((time.perf_counter() - start) * 1000))
            finally:
                if gen is not None:
                    await _close(gen)
                await _close(mon)
        return {"steps": run.steps, "summary": summary}
