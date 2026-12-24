"""
JSON Relational Duality View 관리 모듈
- 데모 테이블(주문 · 명세)과 Duality View 생성/삭제/초기화
- 뷰 구조(딕셔너리) · 관계형 vs JSON 비교
- JSON 문서 CRUD 와 테이블에 반영된 변경분
- ETag 동시성 제어 시뮬레이션(SSE)

뷰 셋 — ORDERS_DV(주문 → 고객 · 명세 → 상품, 4테이블), CUSTOMERS_DV · PRODUCTS_DV(테이블 하나).
CUSTOMERS · PRODUCTS 는 SH 샘플의 원본이라 그 위의 뷰는 UPDATE 만 연다. 문서 추가 · 삭제는 ORDERS_DV 만.
"""

import asyncio
import json
import logging
import time
from datetime import date, datetime
from decimal import Decimal

from app.database import connect_standalone
from app.redact import redact
from app.select_ai import _lob_to_str

logger = logging.getLogger(__name__)


class DualityNotFound(Exception):
    """뷰 · 문서가 없다 — 라우터가 404."""


class DualityConflict(Exception):
    """지금 상태에서는 할 수 없다(데모 테이블 없음 · 시뮬레이션 실행 중) — 라우터가 409."""


class DualityDbError(Exception):
    """문서 쓰기를 DB 가 거부했다 — 오류 원문과 실행한 SQL 을 같이 돌려준다."""

    def __init__(self, message: str, sql: str):
        super().__init__(message)
        self.sql = sql


def _json_serializer(obj):
    """JSON 직렬화 시 bytes, Decimal, 날짜 등 특수 타입 처리"""
    if isinstance(obj, bytes):
        return obj.hex().upper()
    if isinstance(obj, Decimal):
        return int(obj) if obj == int(obj) else float(obj)
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return str(obj)


def _sanitize_duality_doc(doc):
    """Duality View에서 반환된 dict를 JSON 직렬화 가능하게 변환"""
    return json.loads(json.dumps(doc, default=_json_serializer))


def _cell(value):
    """조회 결과의 값 하나를 JSON 으로 내보낼 수 있게."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return _json_serializer(value)


def _first_line(e: Exception) -> str:
    return (str(e).splitlines() or ["?"])[0]


# === Duality View · 데모 테이블 정의 ===

# 테이블은 스키마 접두어 없이 쓴다 — 접속 계정(CURRENT_SCHEMA)의 테이블을 본다. 2026-10-11 ADMIN → DEMO26AI 이관 때 `admin.` 하드코딩이 전부 깨졌다.
ORDER_VIEW = "ORDERS_DV"

DUALITY_VIEW_DDLS = {
    ORDER_VIEW: """CREATE OR REPLACE JSON RELATIONAL DUALITY VIEW orders_dv AS
demo_dv_orders @insert @update @delete
{
    _id       : order_id
    orderDate : order_date
    status    : status
    customer  : customers
    {
        customerId : cust_id
        firstName  : cust_first_name
        lastName   : cust_last_name
        city       : cust_city
    }
    items : demo_dv_order_items @insert @update @delete
    [ {
        itemId    : item_id
        lineNo    : line_no
        quantity  : quantity
        unitPrice : unit_price
        product   : products
        {
            productId : prod_id
            name      : prod_name
            category  : prod_category
        }
    } ]
}""",
    "CUSTOMERS_DV": """CREATE OR REPLACE JSON RELATIONAL DUALITY VIEW customers_dv AS
customers @insert @update @delete
{
    _id        : cust_id
    firstName  : cust_first_name
    lastName   : cust_last_name
    gender     : cust_gender
    yearOfBirth: cust_year_of_birth
    city       : cust_city
    incomeLevel: cust_income_level
    creditLimit: cust_credit_limit
    email      : cust_email
}""",
    "PRODUCTS_DV": """CREATE OR REPLACE JSON RELATIONAL DUALITY VIEW products_dv AS
products @insert @update @delete
{
    _id           : prod_id
    prodName      : prod_name
    prodDesc      : prod_desc
    prodCategory  : prod_category
    prodListPrice : prod_list_price
    prodMinPrice  : prod_min_price
}""",
}

ORDERS_TABLE = "DEMO_DV_ORDERS"
ITEMS_TABLE = "DEMO_DV_ORDER_ITEMS"

TABLE_DDLS = {
    ORDERS_TABLE: """CREATE TABLE demo_dv_orders (
    order_id   NUMBER PRIMARY KEY,
    cust_id    NUMBER NOT NULL REFERENCES customers(cust_id),
    order_date DATE,
    status     VARCHAR2(20)
)""",
    ITEMS_TABLE: """CREATE TABLE demo_dv_order_items (
    item_id    NUMBER PRIMARY KEY,
    order_id   NUMBER NOT NULL REFERENCES demo_dv_orders(order_id),
    line_no    NUMBER,
    prod_id    NUMBER NOT NULL REFERENCES products(prod_id),
    quantity   NUMBER,
    unit_price NUMBER
)""",
}

# SH 의 SALES 를 (고객, 날짜)로 묶어 상품 2~4종인 것 30건 — 정해진 순서라 몇 번을 다시 넣어도 같다
SEED_ORDERS_SQL = """INSERT INTO demo_dv_orders (order_id, cust_id, order_date, status)
SELECT ROW_NUMBER() OVER (ORDER BY cust_id, time_id), cust_id, time_id, 'SHIPPED'
FROM (SELECT cust_id, time_id FROM sales WHERE cust_id <= 200
      GROUP BY cust_id, time_id
      HAVING COUNT(DISTINCT prod_id) BETWEEN 2 AND 4
      ORDER BY cust_id, time_id
      FETCH FIRST 30 ROWS ONLY)"""

SEED_ITEMS_SQL = """INSERT INTO demo_dv_order_items (item_id, order_id, line_no, prod_id, quantity, unit_price)
SELECT ROW_NUMBER() OVER (ORDER BY o.order_id, s.prod_id), o.order_id,
       ROW_NUMBER() OVER (PARTITION BY o.order_id ORDER BY s.prod_id), s.prod_id, SUM(s.quantity_sold),
       ROUND(SUM(s.amount_sold) / NULLIF(SUM(s.quantity_sold), 0), 2)
FROM demo_dv_orders o JOIN sales s ON s.cust_id = o.cust_id AND s.time_id = o.order_date
GROUP BY o.order_id, s.prod_id"""

_NO_PARALLEL = ("ALTER SESSION DISABLE PARALLEL DML", "ALTER SESSION DISABLE PARALLEL QUERY")
_TIMEOUT_MS = 180_000


async def _existing(cursor, sql: str) -> set[str]:
    await cursor.execute(sql)
    return {r[0] for r in await cursor.fetchall()}


async def _demo_tables(cursor) -> set[str]:
    return await _existing(cursor, "SELECT table_name FROM user_tables WHERE table_name IN ('DEMO_DV_ORDERS', 'DEMO_DV_ORDER_ITEMS')")


async def _count(cursor, table: str) -> int:
    await cursor.execute(f"SELECT COUNT(*) FROM {table}")     # table 은 이 모듈의 상수
    return int((await cursor.fetchone())[0])


async def _seed(cursor) -> list[str]:
    """빈 데모 테이블에 시드를 넣는다(커밋은 부르는 쪽)."""
    for sql in (SEED_ORDERS_SQL, SEED_ITEMS_SQL):
        await cursor.execute(sql)
    return [SEED_ORDERS_SQL, SEED_ITEMS_SQL]


async def create_duality_views(pool) -> dict:
    """데모 테이블(없으면 생성 · 비었으면 시드)과 뷰 셋을 만든다. 여러 번 불러도 같다."""
    results, tables, sql_list = [], [], []
    conn = await connect_standalone(call_timeout_ms=_TIMEOUT_MS)
    try:
        async with conn.cursor() as cursor:
            for sql in _NO_PARALLEL:                      # ADB 의 병렬 INSERT … SELECT 를 끈다(풀의 접속은 건드리지 않는다)
                await cursor.execute(sql)
            have = await _demo_tables(cursor)
            for name, ddl in TABLE_DDLS.items():
                if name not in have:
                    await cursor.execute(ddl)
                    sql_list.append(ddl)
            if await _count(cursor, ORDERS_TABLE) == 0:
                sql_list += list(_NO_PARALLEL) + await _seed(cursor)
                await conn.commit()
                seeded = True
            else:
                seeded = False
            for name in (ORDERS_TABLE, ITEMS_TABLE):
                status = "생성 · 시드" if seeded else "유지"
                tables.append({"name": name, "status": status, "rows": await _count(cursor, name)})
            for view_name, ddl in DUALITY_VIEW_DDLS.items():
                await cursor.execute(ddl)
                sql_list.append(ddl)
                results.append({"name": view_name, "status": "생성 완료"})
    finally:
        await conn.close()

    return {
        "views": results,
        "tables": tables,
        "sql_executed": ";\n\n".join(s.strip() for s in sql_list) + ";",
        "message": f"Duality View {len(results)}개 생성 · 주문 {tables[0]['rows']}건 · 명세 {tables[1]['rows']}건",
    }


async def drop_duality_views(pool) -> dict:
    """뷰 셋과 데모 테이블 둘을 지운다(SH 원본 테이블은 그대로)."""
    results, sql_list = [], []
    statements = [(v, f"DROP VIEW {v}") for v in DUALITY_VIEW_DDLS]
    statements += [(t, f"DROP TABLE {t} PURGE") for t in (ITEMS_TABLE, ORDERS_TABLE)]

    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            for name, sql in statements:
                try:
                    await cursor.execute(sql)
                    results.append({"name": name, "status": "삭제 완료"})
                    sql_list.append(sql)
                except Exception as e:
                    if "ORA-00942" not in str(e) and "ORA-04043" not in str(e):
                        raise
                    results.append({"name": name, "status": "존재하지 않음"})
    return {
        "views": results,
        "sql_executed": ";\n".join(sql_list) + (";" if sql_list else ""),
        "message": f"삭제 {len(sql_list)}건",
    }


async def reseed_demo_data(pool) -> dict:
    """데모 테이블 둘만 비우고 다시 시드한다(한 트랜잭션)."""
    conn = await connect_standalone(call_timeout_ms=_TIMEOUT_MS)
    try:
        async with conn.cursor() as cursor:
            for sql in _NO_PARALLEL:
                await cursor.execute(sql)
            if len(await _demo_tables(cursor)) < 2:
                raise DualityConflict("데모 테이블이 없습니다. 「Duality View 생성」을 먼저 실행하세요.")
            deletes = [f"DELETE FROM {ITEMS_TABLE.lower()}", f"DELETE FROM {ORDERS_TABLE.lower()}"]
            for sql in deletes:
                await cursor.execute(sql)
            seeds = await _seed(cursor)
            await conn.commit()
            orders, items = await _count(cursor, ORDERS_TABLE), await _count(cursor, ITEMS_TABLE)
    except Exception:
        await conn.rollback()
        raise
    finally:
        await conn.close()
    return {
        "sql_executed": ";\n\n".join([*_NO_PARALLEL, *deletes, *seeds]) + ";",
        "message": f"주문 데이터 초기화 — 주문 {orders}건 · 명세 {items}건",
    }


async def list_duality_views(pool) -> dict:
    """현재 존재하는 Duality View 목록(이 앱의 뷰만)."""
    sql = """SELECT view_name
FROM user_json_duality_views
ORDER BY view_name"""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            names = await _existing(cursor, sql)
    return {"views": [{"name": n, "status": "활성"} for n in sorted(names) if n in DUALITY_VIEW_DDLS], "sql_executed": sql}


# === 뷰 구조 (딕셔너리) ===

_TABS_SQL = """SELECT table_name, table_number, parent_table_number, root_table, relationship,
       allow_insert, allow_update, allow_delete, read_only
FROM user_json_duality_view_tabs
WHERE view_name = :v
ORDER BY table_number"""

_LINKS_SQL = """SELECT parent_table_name, child_table_name, from_column, to_column, join_type, key_name
FROM user_json_duality_view_links
WHERE view_name = :v"""

_COLS_SQL = """SELECT table_name, table_number, column_name, data_type, json_key_name,
       allow_insert, allow_update, allow_delete, read_only, primary_key_pos, etag_pos
FROM user_json_duality_view_tab_cols
WHERE view_name = :v
ORDER BY table_number"""

_SCHEMA_SQL = "SELECT JSON_SERIALIZE(DBMS_JSON_SCHEMA.DESCRIBE(:v) RETURNING CLOB PRETTY) AS s FROM dual"

_FLAGS = ("ROOT_TABLE", "ALLOW_INSERT", "ALLOW_UPDATE", "ALLOW_DELETE", "READ_ONLY")


def flag(value) -> bool:
    """딕셔너리 뷰의 참 · 거짓(BOOLEAN 또는 'YES'/'NO' 글)."""
    return value is True or str(value or "").strip().upper() in ("YES", "TRUE", "Y", "1")


def _lower_row(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        out[k.lower()] = flag(v) if k in _FLAGS else _cell(v)
    return out


async def _dict_rows(cursor, sql: str, **binds) -> list[dict]:
    await cursor.execute(sql, binds)
    columns = [d[0] for d in cursor.description]
    out = []
    for row in await cursor.fetchall():
        item = {}
        for col, val in zip(columns, row, strict=True):
            if hasattr(val, "read"):
                val = await _lob_to_str(val)
            item[col] = val
        out.append(item)
    return out


async def view_structure(pool, view_name: str) -> dict:
    """뷰가 걸친 테이블 · 링크 · JSON 키↔컬럼 · JSON 스키마 · 생성 DDL."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            tables = [_lower_row(r) for r in await _dict_rows(cursor, _TABS_SQL, v=view_name)]
            if not tables:
                raise DualityNotFound(f"{view_name} 뷰가 없습니다.")
            links = [_lower_row(r) for r in await _dict_rows(cursor, _LINKS_SQL, v=view_name)]
            columns = []
            for r in await _dict_rows(cursor, _COLS_SQL, v=view_name):
                item = _lower_row(r)
                item["primary_key"] = item.pop("primary_key_pos") is not None
                item["etag"] = item.pop("etag_pos") is not None
                columns.append(item)
            schema, schema_error = None, None
            try:
                rows = await _dict_rows(cursor, _SCHEMA_SQL, v=view_name)
                schema = rows[0]["S"] if rows else None
            except Exception as e:
                schema_error = _first_line(e)
                logger.warning("JSON 스키마 조회 실패(%s): %s", view_name, redact(schema_error))
    return {
        "view_name": view_name,
        "tables": tables,
        "links": links,
        "columns": columns,
        "json_schema": schema,
        "json_schema_error": schema_error,
        "ddl": DUALITY_VIEW_DDLS[view_name],
        "sql_executed": ";\n\n".join([_TABS_SQL, _LINKS_SQL, _COLS_SQL, _SCHEMA_SQL]) + ";",
    }


# === 관계형 vs JSON 비교 ===

def relational_query(view_name: str, limit: int) -> tuple[str, int]:
    """뷰와 같은 데이터를 읽는 관계형 SQL 과 그 SQL 이 읽는 테이블 수. 양쪽 모두 PK 오름차순이라 같은 건이 마주 본다."""
    n = max(1, min(int(limit), 50))
    if view_name == ORDER_VIEW:
        return f"""SELECT o.order_id, o.order_date, o.status,
       c.cust_id, c.cust_first_name, c.cust_last_name, c.cust_city,
       i.line_no, p.prod_id, p.prod_name, i.quantity, i.unit_price
FROM (SELECT order_id, cust_id, order_date, status
      FROM demo_dv_orders ORDER BY order_id FETCH FIRST {n} ROWS ONLY) o
JOIN customers c ON c.cust_id = o.cust_id
LEFT JOIN demo_dv_order_items i ON i.order_id = o.order_id
LEFT JOIN products p ON p.prod_id = i.prod_id
ORDER BY o.order_id, i.line_no""", 4
    if view_name == "CUSTOMERS_DV":
        return f"""SELECT c.cust_id, c.cust_first_name, c.cust_last_name,
       c.cust_city, c.cust_income_level, c.cust_credit_limit
FROM customers c
ORDER BY c.cust_id
FETCH FIRST {n} ROWS ONLY""", 1
    return f"""SELECT p.prod_id, p.prod_name, p.prod_category,
       p.prod_list_price, p.prod_min_price
FROM products p
ORDER BY p.prod_id
FETCH FIRST {n} ROWS ONLY""", 1


def _json_query(view_name: str, limit: int) -> str:
    n = max(1, min(int(limit), 50))
    return f"""SELECT data FROM {view_name}
ORDER BY JSON_VALUE(data, '$._id' RETURNING NUMBER)
FETCH FIRST {n} ROWS ONLY"""


async def _as_doc(value):
    """JSON 컬럼 값(dict · LOB · 글)을 직렬화 가능한 문서로."""
    if isinstance(value, dict):
        return _sanitize_duality_doc(value)
    if hasattr(value, "read"):
        value = await _lob_to_str(value)
    return json.loads(value)


async def compare_relational_vs_json(pool, view_name: str, limit: int = 5) -> dict:
    """관계형 SQL(JOIN)과 Duality View JSON 을 나란히 읽는다."""
    relational_sql, table_count = relational_query(view_name, limit)
    json_sql = _json_query(view_name, limit)
    result = {"relational_sql": relational_sql, "relational_tables": table_count, "json_sql": json_sql}

    try:
        start = time.time()
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(relational_sql)
                columns = [col[0] for col in cursor.description]
                data = []
                for row in await cursor.fetchall():
                    data.append({c: _cell(v) for c, v in zip(columns, row, strict=True)})
        result["relational_columns"] = columns
        result["relational_data"] = data
        result["relational_rows"] = len(data)
        result["relational_elapsed"] = int((time.time() - start) * 1000)
    except Exception as e:
        logger.warning("관계형 비교 조회 실패: %s", redact(_first_line(e)))
        result["relational_error"] = str(e)

    try:
        start = time.time()
        async with pool.acquire() as conn:
            async with conn.cursor() as cursor:
                await cursor.execute(json_sql)
                docs = [await _as_doc(row[0]) for row in await cursor.fetchall()]
        result["json_data"] = docs
        result["document_count"] = len(docs)
        result["json_elapsed"] = int((time.time() - start) * 1000)
    except Exception as e:
        logger.warning("Duality View 비교 조회 실패: %s", redact(_first_line(e)))
        result["json_error"] = str(e)

    return result


# === 문서가 걸친 테이블의 행 — 수정 전후의 차이 ===

# 뷰마다 (테이블, PK 컬럼, 문서 _id 에 해당하는 컬럼, 읽을 컬럼)
SNAPSHOT_SPECS = {
    ORDER_VIEW: [
        ("DEMO_DV_ORDERS", "ORDER_ID", "order_id", "order_id, cust_id, order_date, status"),
        ("DEMO_DV_ORDER_ITEMS", "ITEM_ID", "order_id", "item_id, order_id, line_no, prod_id, quantity, unit_price"),
    ],
    "CUSTOMERS_DV": [("CUSTOMERS", "CUST_ID", "cust_id",
                      "cust_id, cust_first_name, cust_last_name, cust_gender, cust_year_of_birth, cust_city, cust_income_level, cust_credit_limit, cust_email")],
    "PRODUCTS_DV": [("PRODUCTS", "PROD_ID", "prod_id", "prod_id, prod_name, prod_desc, prod_category, prod_list_price, prod_min_price")],
}


def snapshot_queries(view_name: str) -> list[tuple[str, str, str]]:
    """(테이블, PK 컬럼, 조회 SQL) 목록."""
    return [(t, pk, f"SELECT {cols} FROM {t.lower()} WHERE {key} = :id ORDER BY {pk.lower()}")
            for t, pk, key, cols in SNAPSHOT_SPECS[view_name]]


async def _snapshot(cursor, view_name: str, doc_id: int) -> dict:
    out = {}
    for table, pk, sql in snapshot_queries(view_name):
        rows = await _dict_rows(cursor, sql, id=doc_id)
        out[table] = {"pk": pk, "rows": [{k: _cell(v) for k, v in r.items()} for r in rows]}
    return out


def _row_text(row: dict, skip: str) -> str:
    return ", ".join(f"{k.lower()}={'NULL' if v is None else v}" for k, v in row.items() if k != skip)


def diff_snapshots(before: dict, after: dict) -> list[dict]:
    """수정 전후 테이블 행의 차이. 항목 = {table, pk, kind: updated|inserted|deleted, column, before, after}."""
    changes = []
    for table in {**before, **after}:
        spec = after.get(table) or before.get(table)
        pk = spec["pk"]
        old = {r[pk]: r for r in (before.get(table) or {}).get("rows", [])}
        new = {r[pk]: r for r in (after.get(table) or {}).get("rows", [])}
        for key in sorted({*old, *new}):
            if key not in old:
                changes.append({"table": table, "pk": key, "kind": "inserted", "column": None, "before": None, "after": _row_text(new[key], pk)})
            elif key not in new:
                changes.append({"table": table, "pk": key, "kind": "deleted", "column": None, "before": _row_text(old[key], pk), "after": None})
            else:
                for col, value in new[key].items():
                    if old[key].get(col) != value:
                        changes.append({"table": table, "pk": key, "kind": "updated", "column": col, "before": old[key].get(col), "after": value})
    return changes


# === JSON 문서 CRUD ===

# 목록의 한 줄 요약
_SUMMARY = {
    ORDER_VIEW: "JSON_VALUE(data, '$.customer.firstName') || ' ' || JSON_VALUE(data, '$.customer.lastName') || ' · ' || "
                "JSON_VALUE(data, '$.status') || ' · 품목 ' || JSON_VALUE(data, '$.items.size()' RETURNING NUMBER) || '건'",
    "CUSTOMERS_DV": "JSON_VALUE(data, '$.firstName') || ' ' || JSON_VALUE(data, '$.lastName')",
    "PRODUCTS_DV": "JSON_VALUE(data, '$.prodName')",
}


def parse_doc_id(value) -> int:
    """문서 ID(_id)는 정수다. 아니면 ValueError."""
    text = str(value if value is not None else "").strip()
    if not (text.isdigit() and len(text) <= 18):
        raise ValueError(f"문서 ID 는 숫자여야 합니다: {text[:40]!r}")
    return int(text)


async def list_duality_docs(pool, view_name: str, limit: int = 10) -> dict:
    """문서 목록(ID + 요약)."""
    n = max(1, min(int(limit), 50))
    sql = f"""SELECT JSON_VALUE(data, '$._id') AS doc_id,
       {_SUMMARY[view_name]} AS summary
FROM {view_name}
ORDER BY JSON_VALUE(data, '$._id' RETURNING NUMBER)
FETCH FIRST {n} ROWS ONLY"""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(sql)
            docs = [{"id": str(row[0]), "summary": row[1] or ""} for row in await cursor.fetchall()]
    return {"docs": docs, "sql_executed": sql}


async def _fetch_doc(cursor, view_name: str, doc_id: int) -> dict | None:
    await cursor.execute(f'SELECT data FROM {view_name} d WHERE d.data."_id" = :id', id=doc_id)
    row = await cursor.fetchone()
    return None if row is None else await _as_doc(row[0])


async def fetch_duality_doc(pool, view_name: str, doc_id) -> dict:
    """문서 하나(ETag 포함). ID 가 비면 첫 문서."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            if str(doc_id or "").strip():
                key = parse_doc_id(doc_id)
                sql = f'SELECT data FROM {view_name} d WHERE d.data."_id" = {key}'
                doc = await _fetch_doc(cursor, view_name, key)
            else:
                sql = f"SELECT data FROM {view_name} WHERE ROWNUM = 1"
                await cursor.execute(sql)
                row = await cursor.fetchone()
                doc = None if row is None else await _as_doc(row[0])
    if doc is None:
        raise DualityNotFound(f"ID '{doc_id}' 문서가 없습니다.")
    return {
        "document": doc,
        "document_text": json.dumps(doc, indent=2, ensure_ascii=False),
        "etag": (doc.get("_metadata") or {}).get("etag"),
        "sql_executed": sql,
    }


async def _write(pool, view_name: str, doc_id: int, sql: str, binds: dict, *, missing: str | None) -> dict:
    """뷰에 쓰는 문장 하나 — 같은 트랜잭션에서 전후의 테이블 행을 읽어 차이를 돌려준다."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            try:
                before = await _snapshot(cursor, view_name, doc_id)
                try:
                    await cursor.execute(sql, binds)
                except Exception as e:
                    raise DualityDbError(str(e), sql) from e
                if missing and cursor.rowcount == 0:
                    raise DualityNotFound(missing)
                after = await _snapshot(cursor, view_name, doc_id)
                doc = await _fetch_doc(cursor, view_name, doc_id)
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise
    return {"changes": diff_snapshots(before, after), "sql_executed": sql, "document": doc,
            "new_etag": ((doc or {}).get("_metadata") or {}).get("etag")}


async def update_duality_doc(pool, view_name: str, doc_json: dict) -> dict:
    """문서를 통째로 UPDATE — `_metadata.etag` 가 실려 있으면 DB 가 검사한다(다르면 ORA-42699)."""
    doc_id = parse_doc_id(doc_json.get("_id"))
    sql = f'UPDATE {view_name} d SET d.data = :doc WHERE d.data."_id" = :id'
    result = await _write(pool, view_name, doc_id, sql, {"doc": json.dumps(doc_json, ensure_ascii=False), "id": doc_id},
                          missing=f"ID '{doc_id}' 문서가 없습니다.")
    result["message"] = f"UPDATE 완료 — 변경 {len(result['changes'])}건"
    return result


async def insert_duality_doc(pool, view_name: str, doc_json: dict) -> dict:
    """문서 INSERT(ORDERS_DV) — 주문과 명세가 함께 생긴다."""
    if view_name != ORDER_VIEW:
        raise ValueError("문서 추가 · 삭제는 ORDERS_DV 에서만 됩니다.")
    doc = {k: v for k, v in doc_json.items() if k != "_metadata"}
    doc_id = parse_doc_id(doc.get("_id"))
    sql = f"INSERT INTO {view_name} (data) VALUES (:doc)"
    result = await _write(pool, view_name, doc_id, sql, {"doc": json.dumps(doc, ensure_ascii=False)}, missing=None)
    result["message"] = f"INSERT 완료 — 변경 {len(result['changes'])}건"
    return result


async def delete_duality_doc(pool, view_name: str, doc_id) -> dict:
    """문서 DELETE(ORDERS_DV) — 주문과 명세가 함께 지워진다."""
    if view_name != ORDER_VIEW:
        raise ValueError("문서 추가 · 삭제는 ORDERS_DV 에서만 됩니다.")
    key = parse_doc_id(doc_id)
    sql = f'DELETE FROM {view_name} d WHERE d.data."_id" = :id'
    result = await _write(pool, view_name, key, sql, {"id": key}, missing=f"ID '{key}' 문서가 없습니다.")
    result["message"] = f"DELETE 완료 — 변경 {len(result['changes'])}건"
    return result


# === ETag 시뮬레이션 ===

_LOCK = asyncio.Lock()      # 같은 문서를 두 실행이 겹쳐 고치지 않게 한 번에 하나


def etag_busy() -> bool:
    return _LOCK.locked()


def etag_plan(view_name: str, doc: dict) -> tuple[str, object, object]:
    """시뮬레이션이 고칠 필드와 A · B 가 쓸 값."""
    if view_name == ORDER_VIEW:
        old = doc.get("status")
        return "status", "SHIPPED" if old == "PACKING" else "PACKING", "CANCELLED"
    field = "creditLimit" if view_name == "CUSTOMERS_DV" else "prodListPrice"
    old = doc.get(field) or 0
    return field, old + 1, old + 999


def _short(etag) -> str | None:
    return f"{etag[:16]}…" if etag else None


async def simulate_etag_conflict(emit, view_name: str) -> dict:
    """세션 A · B 가 같은 문서를 읽고 A 가 먼저 고친 뒤 B 가 옛 ETag 로 쓴다(DB 가 ORA-42699). 끝나면 원래대로."""
    async with _LOCK:
        steps: list[dict] = []

        async def step(description: str, *, session: str = "", sql: str | None = None, ok: bool = True,
                       elapsed_ms: int | None = None, etag: str | None = None, error: str | None = None) -> None:
            s = {"no": len(steps) + 1, "session": session, "description": description, "sql": sql, "success": ok,
                 "state": "ok" if ok else "fail", "elapsed_ms": elapsed_ms, "etag": etag, "error": error}
            steps.append(s)
            await emit(s)

        async def timed(conn, sql: str, **binds) -> tuple[int, int]:
            start = time.perf_counter()
            async with conn.cursor() as cursor:
                await cursor.execute(sql, binds)
                count = cursor.rowcount
            return int((time.perf_counter() - start) * 1000), count

        async def read(conn, sql: str, **binds) -> tuple[dict | None, int]:
            start = time.perf_counter()
            async with conn.cursor() as cursor:
                await cursor.execute(sql, binds)
                row = await cursor.fetchone()
            doc = None if row is None else await _as_doc(row[0])
            return doc, int((time.perf_counter() - start) * 1000)

        conns = await asyncio.gather(connect_standalone(call_timeout_ms=30_000), connect_standalone(call_timeout_ms=30_000))
        sa, sb = conns
        original: dict | None = None
        doc_id, written, restored = None, False, False
        try:
            first_sql = f"SELECT data FROM {view_name} ORDER BY JSON_VALUE(data, '$._id' RETURNING NUMBER) FETCH FIRST 1 ROWS ONLY"
            original, ms = await read(sa, first_sql)
            if original is None:
                raise DualityNotFound(f"{view_name} 에 문서가 없습니다.")
            doc_id = original["_id"]
            one_sql = f'SELECT data FROM {view_name} d WHERE d.data."_id" = :id'
            update_sql = f'UPDATE {view_name} d SET d.data = :doc WHERE d.data."_id" = :id'
            field, value_a, value_b = etag_plan(view_name, original)
            etag_1 = original["_metadata"]["etag"]
            await step(f"문서 조회 · _id {doc_id} · {field} = {original.get(field)}", session="A", sql=first_sql, elapsed_ms=ms, etag=_short(etag_1))

            doc_b, ms = await read(sb, one_sql, id=doc_id)
            await step(f"같은 문서 조회 · _id {doc_id}", session="B", sql=one_sql, elapsed_ms=ms, etag=_short(doc_b["_metadata"]["etag"]))

            ms, _ = await timed(sa, update_sql, doc=json.dumps({**original, field: value_a}, ensure_ascii=False), id=doc_id)
            await sa.commit()
            written = True
            doc_a, _ = await read(sa, one_sql, id=doc_id)
            await step(f"UPDATE · COMMIT · 새 ETag 발급 · {field} → {value_a}", session="A", sql=update_sql, elapsed_ms=ms,
                       etag=_short(doc_a["_metadata"]["etag"]))

            start = time.perf_counter()
            error, rows = None, 0
            try:
                _, rows = await timed(sb, update_sql, doc=json.dumps({**doc_b, field: value_b}, ensure_ascii=False), id=doc_id)
            except Exception as e:      # ORA-42699 가 기대하는 결과
                error = _first_line(e)
            ms = int((time.perf_counter() - start) * 1000)
            await sb.rollback()
            if error and "ORA-42699" in error:
                text = f"옛 ETag 문서로 UPDATE · DB 거부 (ORA-42699) · {field} → {value_b}"
            elif error:
                text = f"옛 ETag 문서로 UPDATE · 다른 오류 · {field} → {value_b}"
            else:
                text = f"옛 ETag 의 UPDATE 가 통과({rows}건) · ETag 검사가 동작하지 않음 · ROLLBACK"
            await step(text, session="B", sql=update_sql, ok=False, elapsed_ms=ms, etag=_short(etag_1), error=error)

            # 원복 — _metadata 를 뺀 문서는 ETag 검사를 하지 않는다
            ms, _ = await timed(sa, update_sql, doc=json.dumps({k: v for k, v in original.items() if k != "_metadata"}, ensure_ascii=False), id=doc_id)
            await sa.commit()
            restored = True
            after, _ = await read(sa, one_sql, id=doc_id)
            await step(f"원복 — _metadata 없는 문서로 UPDATE · {field} = {after.get(field)}", session="A", sql=update_sql, elapsed_ms=ms,
                       ok=after.get(field) == original.get(field))
        finally:
            if written and not restored:
                try:
                    await sa.rollback()
                    await timed(sa, f'UPDATE {view_name} d SET d.data = :doc WHERE d.data."_id" = :id',
                                doc=json.dumps({k: v for k, v in original.items() if k != "_metadata"}, ensure_ascii=False), id=doc_id)
                    await sa.commit()
                    restored = True
                except Exception as e:
                    logger.warning("ETag 시뮬레이션 원복 실패(문서가 고쳐진 채 남았을 수 있다, %s _id=%s): %s", view_name, doc_id, redact(_first_line(e)))
            for conn in conns:
                try:
                    await conn.rollback()
                    await conn.close()
                except Exception as e:
                    logger.warning("시뮬레이션 접속 닫기 실패: %s", redact(_first_line(e)))
        return {"view_name": view_name, "doc_id": doc_id, "restored": restored}


# === 최근 쿼리 조회 ===

async def query_duality_recent_sql(pool) -> dict:
    """V$SQL에서 Duality View 관련 최근 쿼리를 조회한다."""
    sql = """SELECT sql_id, SUBSTR(sql_text, 1, 200) AS sql_text,
       executions, elapsed_time/1000 AS elapsed_ms,
       TO_CHAR(last_active_time, 'HH24:MI:SS') AS last_active
FROM v$sql
WHERE (UPPER(sql_text) LIKE '%CUSTOMERS\\_DV%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%PRODUCTS\\_DV%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%ORDERS\\_DV%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%DEMO\\_DV\\_%' ESCAPE '\\'
    OR UPPER(sql_text) LIKE '%DUALITY%')
  AND LOWER(sql_text) NOT LIKE '%v$sql%'
  AND parsing_schema_name = SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA')
  AND sql_text NOT LIKE '%OPT_DYN_SAMP%'
  AND UPPER(sql_text) NOT LIKE '% /*+ ALL_ROWS */%'
  AND sql_text NOT LIKE '%DRDUAL%'
  AND sql_text NOT LIKE 'delete from "%'
  AND sql_text NOT LIKE 'insert into "%'
  AND sql_text NOT LIKE 'update "%'
ORDER BY last_active_time DESC NULLS LAST
FETCH FIRST 10 ROWS ONLY"""

    async with pool.acquire() as conn:
        async with conn.cursor() as cursor:
            data = [{k: _cell(v) for k, v in r.items()} for r in await _dict_rows(cursor, sql)]
            columns = [d[0] for d in cursor.description]
    return {"columns": columns, "data": data, "row_count": len(data), "sql_executed": sql}
