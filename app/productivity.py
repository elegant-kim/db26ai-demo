"""
개발생산성 향상 — Lock-Free Reservations · Priority Transactions 시뮬레이션 (2026-12-25 다시 씀).

두 시뮬레이션 모두 **세션 여러 개를 실제로 열어 실제 문장을 실행한다**. 단계가 끝날 때마다 `emit(step)` 으로 알리고
(라우터가 SSE 로 내보낸다), 끝나면 요약을 돌려준다. 단계 = {no, session, description, sql, binds, success, state,
elapsed_ms, result{columns, rows}, error}.

- 세션은 풀 밖 단독 접속이다 — 미커밋 트랜잭션 · `ALTER SESSION SET TXN_PRIORITY` 가 풀의 접속에 남지 않게.
- 데모 테이블(`DEMO_LOCKFREE_ACCOUNT` · `DEMO_LOCKFREE_PLAIN` · `DEMO_PRIORITY_ORDERS`)은 실행마다 만들고 지운다.
  이름이 고정이라 한 번에 하나만 돈다(`busy()`).
- 2026-12-25 이전의 Priority Transactions 는 6단계 중 5단계가 실행 없이 적어 둔 문구였다. 지금은 전부 실행한 결과다 —
  자동 롤백은 DB 파라미터 `PRIORITY_TXNS_HIGH_WAIT_TARGET` 이 설정돼 있을 때만 일어나므로, 미설정이면 「대기 지속」 을 그대로 보인다.
"""

import asyncio
import logging
import time

from app.database import connect_standalone
from app.redact import redact
from app.select_ai import _lob_to_str

logger = logging.getLogger(__name__)

_LOCK = asyncio.Lock()          # 데모 테이블 이름이 고정이라 시뮬레이션은 한 번에 하나
UNSET_WAIT_TARGET = 2147483647  # PRIORITY_TXNS_*_WAIT_TARGET 의 기본값 = 미설정
MAX_DEMO_WAIT_S = 20            # 자동 롤백을 기다려 주는 한도(초) — 대기 목표가 이보다 길면 미설정처럼 다룬다


def busy() -> bool:
    """시뮬레이션이 돌고 있나 — 라우터가 409 로 거절할 때 본다."""
    return _LOCK.locked()


def _first_line(e: Exception) -> str:
    return (str(e).splitlines() or ["?"])[0]


async def _exec(conn, sql: str, **binds) -> int:
    """문장 하나를 실행하고 소요 시간(ms)을 돌려준다."""
    start = time.perf_counter()
    async with conn.cursor() as cursor:
        await cursor.execute(sql, binds)
    return int((time.perf_counter() - start) * 1000)


async def _rows(conn, sql: str, **binds) -> dict:
    """조회 결과를 {columns, rows[{열: 값}]} 로 — 화면의 결과 표가 그대로 받는다."""
    async with conn.cursor() as cursor:
        await cursor.execute(sql, binds)
        columns = [d[0] for d in cursor.description]
        out = []
        for row in await cursor.fetchall():
            item = {}
            for col, val in zip(columns, row, strict=True):
                if hasattr(val, "read"):
                    val = await _lob_to_str(val)
                elif isinstance(val, bytes):
                    val = val.hex().upper()
                elif col == "SID" and val is not None:
                    val = str(val)   # 식별자다 — 화면이 숫자로 보고 천 단위 쉼표를 넣지 않게
                item[col] = val
            out.append(item)
    return {"columns": columns, "rows": out}


async def _try_rows(conn, sql: str, **binds) -> dict:
    """곁들여 보여 주는 조회(V$ 뷰 등) — 실패해도 시뮬레이션은 계속하고 오류는 결과 자리에 싣는다."""
    try:
        return await _rows(conn, sql, **binds)
    except Exception as e:
        logger.warning("시뮬레이션의 보조 조회 실패: %s", redact(_first_line(e)))
        return {"columns": [], "rows": [], "error": _first_line(e)}


async def _sid(conn) -> int:
    r = await _rows(conn, "SELECT TO_NUMBER(SYS_CONTEXT('USERENV', 'SID')) AS sid FROM dual")
    return int(r["rows"][0]["SID"])


async def _drop(conn, table: str) -> None:
    """데모 테이블을 지운다 — 없으면 그냥 지나간다(ORA-00942)."""
    try:
        await _exec(conn, f"DROP TABLE {table} PURGE")
    except Exception as e:
        if "ORA-00942" not in str(e):
            logger.warning("데모 테이블 %s 삭제 실패: %s", table, redact(_first_line(e)))


async def _close(conns) -> None:
    for conn in conns:
        try:
            await conn.rollback()
        except Exception as e:
            logger.warning("시뮬레이션 접속 롤백 실패: %s", redact(_first_line(e)))
        try:
            await conn.close()
        except Exception as e:
            logger.warning("시뮬레이션 접속 닫기 실패: %s", redact(_first_line(e)))


class _Run:
    """단계를 모으고, 생길 때마다 알린다."""

    def __init__(self, emit):
        self.emit = emit
        self.steps: list[dict] = []

    async def step(self, description: str, *, session: str = "", sql: str | None = None, binds: dict | None = None,
                   ok: bool = True, state: str | None = None, elapsed_ms: int | None = None,
                   result: dict | None = None, error: str | None = None) -> None:
        s = {
            "no": len(self.steps) + 1,
            "session": session,
            "description": description,
            "sql": sql,
            "binds": binds or None,
            "success": ok,
            "state": state or ("ok" if ok else "fail"),   # ok · fail · wait(막혀서 기다리는 중)
            "elapsed_ms": elapsed_ms,
            "result": result,
            "error": error,
        }
        self.steps.append(s)
        await self.emit(s)


# === Lock-Free Reservations ===

LOCKFREE_DDL = """CREATE TABLE demo_lockfree_account (
    account_id NUMBER PRIMARY KEY,
    owner      VARCHAR2(50),
    balance    NUMBER RESERVABLE CONSTRAINT demo_lockfree_min CHECK (balance >= 0)
)"""

PLAIN_DDL = """CREATE TABLE demo_lockfree_plain (
    account_id NUMBER PRIMARY KEY,
    owner      VARCHAR2(50),
    balance    NUMBER CONSTRAINT demo_lockfree_plain_min CHECK (balance >= 0)
)"""

_LF_UPDATE = "UPDATE demo_lockfree_account SET balance = balance - :amt WHERE account_id = 1"
_LF_BALANCE = "SELECT balance FROM demo_lockfree_account WHERE account_id = 1"
_PL_UPDATE = "UPDATE demo_lockfree_plain SET balance = balance - :amt WHERE account_id = 1"
_COLS_SQL = """SELECT column_name, data_type, reservable_column
FROM user_tab_cols
WHERE table_name = 'DEMO_LOCKFREE_ACCOUNT' AND hidden_column = 'NO'
ORDER BY column_id"""
_JOURNAL_SQL = """SELECT t.table_name
FROM user_objects o JOIN user_tables t ON t.table_name = 'SYS_RESERVJRNL_' || o.object_id
WHERE o.object_name = 'DEMO_LOCKFREE_ACCOUNT' AND o.object_type = 'TABLE'"""
_WAIT_SQL = """SELECT sid, event, state, seconds_in_wait
FROM v$session
WHERE sid = :sid"""


async def run_lock_free(emit, balance: int = 500, a: int = 200, b: int = 100, c: int = 300, hold_ms: int = 2000) -> dict:
    """세 세션이 같은 행의 RESERVABLE 컬럼을 차감하고, 같은 일을 일반 컬럼으로 되풀이해 세션 B 의 대기를 비교한다."""
    async with _LOCK:
        run = _Run(emit)
        conns = await asyncio.gather(*[connect_standalone(call_timeout_ms=30000) for _ in range(4)])
        sa, sb, sc, mon = conns
        summary: dict = {"balance": balance, "a": a, "b": b, "c": c}
        try:
            await _drop(mon, "demo_lockfree_account")
            await _drop(mon, "demo_lockfree_plain")

            # 1. 테이블 — RESERVABLE 컬럼이면 DB 가 예약 저널 테이블을 같이 만든다
            ms = await _exec(mon, LOCKFREE_DDL)
            await _exec(mon, "INSERT INTO demo_lockfree_account VALUES (1, 'Demo Account', :bal)", bal=balance)
            await mon.commit()
            jr = await _try_rows(mon, _JOURNAL_SQL)
            journal = jr["rows"][0]["TABLE_NAME"] if jr["rows"] else None
            summary["journal"] = journal
            await run.step(f"테이블 생성 · 잔액 {balance:,} · 예약 저널 {journal or '확인 안 됨'}", sql=LOCKFREE_DDL,
                           elapsed_ms=ms, result=await _try_rows(mon, _COLS_SQL))

            # 2. 세션 A — 차감, 커밋하지 않는다
            ms = await _exec(sa, _LF_UPDATE, amt=a)
            await run.step(f"잔액 − {a:,} · 미커밋", session="A", sql=_LF_UPDATE, binds={"amt": a}, elapsed_ms=ms)

            # 3. 예약 저널 — 증감만 적힌다. 자기 트랜잭션의 줄만 보인다
            if journal:
                jsql = f'SELECT ora_status$, ora_stmt_type$, account_id, balance_op, balance_reserved\nFROM "{journal}"'
                await run.step("예약 저널 — 증감(BALANCE_OP · BALANCE_RESERVED)만 기록", session="A", sql=jsql,
                               result=await _try_rows(sa, jsql))

            # 4. 다른 세션이 본 잔액 — 예약은 커밋 때 반영된다
            seen = await _rows(mon, _LF_BALANCE)
            await run.step(f"다른 세션의 조회 · 잔액 {seen['rows'][0]['BALANCE']:,} · 예약은 COMMIT 시점에 반영", session="조회 세션",
                           sql=_LF_BALANCE, result=seen)

            # 5. 세션 B — A 가 커밋하지 않았는데도 기다리지 않는다
            ms_b = await _exec(sb, _LF_UPDATE, amt=b)
            summary["reservable_b_ms"] = ms_b
            await run.step(f"잔액 − {b:,} · 대기 없음", session="B", sql=_LF_UPDATE, binds={"amt": b}, elapsed_ms=ms_b)

            # 6. 세션 C — 예약분까지 합쳐 CHECK 를 넘으면 그 자리에서 거부된다
            left = balance - a - b - c
            c_ok = True
            try:
                ms = await _exec(sc, _LF_UPDATE, amt=c)
                await run.step(f"잔액 − {c:,} · 예약 합산 {left:,} ≥ 0", session="C", sql=_LF_UPDATE, binds={"amt": c}, elapsed_ms=ms)
            except Exception as e:
                c_ok = False
                await run.step(f"잔액 − {c:,} · 예약 합산 {left:,} < 0 · CHECK 제약으로 거부", session="C", sql=_LF_UPDATE,
                               binds={"amt": c}, ok=False, error=_first_line(e))
            summary["c_rejected"] = not c_ok

            # 7. 커밋 — 예약이 잔액에 합산된다
            for name, conn in (("A", sa), ("B", sb), ("C", sc)):
                if name == "C" and not c_ok:
                    await sc.rollback()
                    continue
                ms = await _exec(conn, "COMMIT")
                seen = await _rows(mon, _LF_BALANCE)
                await run.step(f"COMMIT · 잔액 {seen['rows'][0]['BALANCE']:,}", session=name, sql="COMMIT", elapsed_ms=ms, result=seen)
            summary["final_balance"] = seen["rows"][0]["BALANCE"]

            # 8. 대조 — 같은 구조의 일반 컬럼. 세션 B 는 A 가 커밋할 때까지 기다린다
            ms = await _exec(mon, PLAIN_DDL)
            await _exec(mon, "INSERT INTO demo_lockfree_plain VALUES (1, 'Demo Account', :bal)", bal=balance)
            await mon.commit()
            await run.step("대조용 테이블 생성 · 같은 구조 · RESERVABLE 없음", sql=PLAIN_DDL, elapsed_ms=ms)

            ms = await _exec(sa, _PL_UPDATE, amt=a)
            await run.step(f"잔액 − {a:,} · 미커밋 · 행 잠금", session="A", sql=_PL_UPDATE, binds={"amt": a}, elapsed_ms=ms)

            sid_b = await _sid(sb)
            task = asyncio.create_task(_exec(sb, _PL_UPDATE, amt=b))
            await asyncio.sleep(hold_ms / 2000)
            watch = await _try_rows(mon, _WAIT_SQL, sid=sid_b)
            event = watch["rows"][0]["EVENT"] if watch["rows"] else "확인 안 됨"
            await run.step(f"잔액 − {b:,} 요청 · 대기 중 · {event}", session="B", sql=_WAIT_SQL, binds={"sid": sid_b},
                           state="wait", result=watch)
            await asyncio.sleep(hold_ms / 2000)

            ms = await _exec(sa, "COMMIT")
            await run.step("COMMIT · 행 잠금 해제", session="A", sql="COMMIT", elapsed_ms=ms)
            ms_plain = await task
            await _exec(sb, "COMMIT")
            summary["plain_b_ms"] = ms_plain
            await run.step(f"잔액 − {b:,} · A 의 COMMIT 까지 대기", session="B", sql=_PL_UPDATE, binds={"amt": b}, elapsed_ms=ms_plain)
        finally:
            await _close([sa, sb, sc])
            await _drop(mon, "demo_lockfree_account")
            await _drop(mon, "demo_lockfree_plain")
            await _close([mon])
        return {"steps": run.steps, "summary": summary}


# === Priority Transactions ===

PRIORITY_DDL = """CREATE TABLE demo_priority_orders (
    order_id NUMBER PRIMARY KEY,
    status   VARCHAR2(20),
    amount   NUMBER
)"""

_PARAM_SQL = """SELECT name, value, isses_modifiable AS session_modifiable, issys_modifiable AS system_modifiable
FROM v$parameter
WHERE name LIKE 'priority\\_txns%' ESCAPE '\\' OR name = 'txn_priority'
ORDER BY name"""
_STAT_SQL = """SELECT name, value
FROM v$sysstat
WHERE name LIKE 'txns rollback priority%'
ORDER BY name"""
_TXN_SQL = """SELECT s.sid, t.txn_priority, t.priority_txns_wait_target, t.status
FROM v$transaction t JOIN v$session s ON s.taddr = t.addr
WHERE s.sid = :sid"""
_PAIR_SQL = """SELECT s.sid, s.event, s.state, s.seconds_in_wait, t.txn_priority
FROM v$session s LEFT JOIN v$transaction t ON t.addr = s.taddr
WHERE s.sid IN (:sid_a, :sid_b)
ORDER BY s.sid"""
_PR_LOW = "UPDATE demo_priority_orders SET status = 'processing' WHERE order_id = 1"
_PR_HIGH = "UPDATE demo_priority_orders SET status = 'paid' WHERE order_id = 1"
_PR_ROW = "SELECT order_id, status, amount FROM demo_priority_orders WHERE order_id = 1"


def wait_target(params: dict) -> int | None:
    """V$PARAMETER 의 줄에서 HIGH 의 대기 목표(초)를 읽는다 — 미설정(기본값)이면 None."""
    for row in params.get("rows", []):
        if str(row.get("NAME", "")).lower() == "priority_txns_high_wait_target":
            try:
                value = int(row.get("VALUE"))
            except (TypeError, ValueError):
                return None
            return None if value >= UNSET_WAIT_TARGET or value <= 0 else value
    return None


async def run_priority_tx(emit, hold_s: int = 3) -> dict:
    """LOW 트랜잭션이 잠근 행을 HIGH 트랜잭션이 요청한다 — 자동 롤백이 설정돼 있으면 그것을, 아니면 대기를 그대로 보인다."""
    async with _LOCK:
        run = _Run(emit)
        conns = await asyncio.gather(*[connect_standalone(call_timeout_ms=60000) for _ in range(3)])
        sa, sb, mon = conns
        summary: dict = {"hold_s": hold_s}
        task = None
        try:
            await _drop(mon, "demo_priority_orders")

            # 1. 이 DB 의 설정 — 자동 롤백은 대기 목표가 설정돼 있어야 일어난다
            params = await _try_rows(mon, _PARAM_SQL)
            target = wait_target(params)
            armed = target is not None and target <= MAX_DEMO_WAIT_S
            summary.update(target_s=target, armed=armed)
            shown = "미설정" if target is None else f"{target}초"
            await run.step(f"DB 설정 · PRIORITY_TXNS_HIGH_WAIT_TARGET {shown}", sql=_PARAM_SQL, result=params)
            before = await _try_rows(mon, _STAT_SQL)

            # 2. 테이블
            ms = await _exec(mon, PRIORITY_DDL)
            await _exec(mon, "INSERT INTO demo_priority_orders VALUES (1, 'pending', 1000)")
            await mon.commit()
            await run.step("테이블 생성 · 주문 1건 · status pending", sql=PRIORITY_DDL, elapsed_ms=ms)

            # 3. 세션 A — LOW 로 행을 잠근다
            sid_a, sid_b = await _sid(sa), await _sid(sb)
            await _exec(sa, "ALTER SESSION SET TXN_PRIORITY = LOW")
            ms = await _exec(sa, _PR_LOW)
            await run.step("TXN_PRIORITY LOW · UPDATE 미커밋 · 행 잠금", session="A",
                           sql=f"ALTER SESSION SET TXN_PRIORITY = LOW;\n{_PR_LOW};\n\n-- 트랜잭션 상태\n{_TXN_SQL}",
                           binds={"sid": sid_a}, elapsed_ms=ms, result=await _try_rows(mon, _TXN_SQL, sid=sid_a))

            # 4. 세션 B — HIGH 로 같은 행을 요청한다
            await _exec(sb, "ALTER SESSION SET TXN_PRIORITY = HIGH")
            task = asyncio.create_task(_exec(sb, _PR_HIGH))
            await asyncio.sleep(1.0)
            watch = await _try_rows(mon, _PAIR_SQL, sid_a=sid_a, sid_b=sid_b)
            await run.step("TXN_PRIORITY HIGH · 같은 행 UPDATE 요청 · 대기 중", session="B",
                           sql=f"ALTER SESSION SET TXN_PRIORITY = HIGH;\n{_PR_HIGH};\n\n-- 두 세션의 상태\n{_PAIR_SQL}",
                           binds={"sid_a": sid_a, "sid_b": sid_b}, state="wait", result=watch)

            # 5. 결과 — 자동 롤백(설정된 DB) 또는 대기 지속(미설정)
            rolled_back = False
            if armed:
                done, _ = await asyncio.wait({task}, timeout=target + 8)
                if done:
                    waited = task.result()
                    summary["high_waited_ms"] = waited
                    await run.step(f"UPDATE 완료 · 대기 목표 {target}초 경과 후 진행", session="B", sql=_PR_HIGH, elapsed_ms=waited)
                    try:
                        await _exec(sa, "COMMIT")
                        await run.step("COMMIT · 오류 없음(자동 롤백이 확인되지 않음)", session="A", sql="COMMIT", state="wait")
                    except Exception as e:
                        rolled_back = True
                        await run.step("COMMIT 시도 · DB 가 이 트랜잭션을 롤백함", session="A", sql="COMMIT", ok=False, error=_first_line(e))
            if not armed or not task.done():
                await asyncio.sleep(max(0.0, hold_s - 1.0))
                if not task.done():
                    await run.step(f"{hold_s}초 경과 · 대기 지속 · 자동 롤백 없음", session="B", sql=_PAIR_SQL,
                                   binds={"sid_a": sid_a, "sid_b": sid_b}, state="wait",
                                   result=await _try_rows(mon, _PAIR_SQL, sid_a=sid_a, sid_b=sid_b))
                ms = await _exec(sa, "ROLLBACK")
                await run.step("ROLLBACK(수동) · 행 잠금 해제", session="A", sql="ROLLBACK", elapsed_ms=ms)
                waited = await task
                summary["high_waited_ms"] = waited
                await run.step("UPDATE 완료 · A 의 ROLLBACK 까지 대기", session="B", sql=_PR_HIGH, elapsed_ms=waited)
            summary["auto_rollback"] = rolled_back

            # 6. 커밋과 통계
            await _exec(sb, "COMMIT")
            row = await _rows(mon, _PR_ROW)
            after = await _try_rows(mon, _STAT_SQL)
            stats = {"columns": ["NAME", "BEFORE", "AFTER"], "rows": [
                {"NAME": r["NAME"], "BEFORE": next((x["VALUE"] for x in before["rows"] if x["NAME"] == r["NAME"]), None), "AFTER": r["VALUE"]}
                for r in after["rows"]]}
            if after.get("error"):
                stats["error"] = after["error"]
            await run.step(f"COMMIT · status {row['rows'][0]['STATUS']}", session="B", sql=f"COMMIT;\n{_PR_ROW}", result=row)
            await run.step("자동 롤백 통계 · 실행 전후", session="조회 세션", sql=_STAT_SQL, result=stats)
        finally:
            if task is not None and not task.done():
                # HIGH 의 UPDATE 가 아직 기다리는 중이면 A 를 풀어 끝나게 한다 — 도는 호출을 취소하지 않는다
                try:
                    await sa.rollback()
                    await asyncio.wait({task}, timeout=10)
                except Exception as e:
                    logger.warning("우선순위 시뮬레이션 정리 실패: %s", redact(_first_line(e)))
            await _close([sa, sb])
            await _drop(mon, "demo_priority_orders")
            await _close([mon])
        return {"steps": run.steps, "summary": summary}


# === 최근 쿼리 조회 ===

async def query_prod_recent_sql(pool) -> dict:
    """V$SQL에서 개발생산성 관련 최근 쿼리를 조회한다."""
    sql = """SELECT sql_id, SUBSTR(sql_text, 1, 200) AS sql_text,
       executions, elapsed_time/1000 AS elapsed_ms,
       TO_CHAR(last_active_time, 'HH24:MI:SS') AS last_active
FROM v$sql
WHERE (UPPER(sql_text) LIKE '%DEMO\\_LOCKFREE%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%DEMO\\_PRIORITY%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%TXN\\_PRIORITY%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%RESERVABLE%')
  AND sql_text NOT LIKE '%v$sql%'
ORDER BY last_active_time DESC NULLS LAST
FETCH FIRST 10 ROWS ONLY"""

    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(sql)
                rows = await cursor.fetchall()
                columns = [col[0] for col in cursor.description]
                data = []
                for row in rows:
                    row_dict = {}
                    for i, col in enumerate(columns):
                        val = row[i]
                        if hasattr(val, 'read'):
                            val = await _lob_to_str(val)
                        row_dict[col] = val
                    data.append(row_dict)
        return {"columns": columns, "data": data, "row_count": len(data), "sql_executed": sql}
    except Exception as e:
        return {"error": str(e), "sql_executed": sql}
