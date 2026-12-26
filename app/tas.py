"""① NL2SQL › Trusted Answer Search — 미리 등록한 검증된 SQL 을 찾아 실행한다. 같은 질문의 Select AI 와 나란히 보인다. 라우터 `app/routers/tas.py`.

검색 공간 `sh_demo` 의 내용(값 집합 · 대상 · 예시 질문)의 정본이 이 파일이다. 게시 · 대조는 `scripts/tas_sh_demo.py`.

- **실행하는 SQL 은 TAS 가 돌려준 글이 아니라 여기의 문장**이다. 1위 대상의 제목으로 찾고(대상 ID 는 버전마다 바뀐다), 값은 값 집합에 있는
  것만 bind 하고, 읽기 전용 트랜잭션 · 200건 · 60초.
- TAS 는 값을 못 뽑으면 말없이 기본값을 넣고, 점수(순위 융합 값)는 확신도가 아니다 — 화면은 적용한 값과 「기본값」 여부를 보이고
  1위를 「검증된 답」 이라 부르지 않는다.
- 임베딩 모델이 접속마다 PGA 에 올라가므로 **풀 밖 접속 하나**를 쥐고 한 번에 하나만 부른다(PGA 한도 3GB).
- 앱 계정에는 검색 공간을 만들 권한이 없다 — `sh_demo` 를 삭제하는 호출을 넣지 않는다.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

import oracledb

from app.database import connect_standalone
from app.redact import redact

logger = logging.getLogger(__name__)

SPACE = "sh_demo"
MAX_QUESTION = 2000
MAX_ROWS = 200
TIMEOUT_MS = 60000
PACKAGE = "trusted_search.dbms_trusted_search."


# ── 값 집합 ──

_PARTICLES = ["", "에", "의", "은", "는", "에는", "에도"]
# 동의어는 글자 그대로 맞춘다 — 조사가 붙은 꼴마다 등록한다
_JOSA = ["", "에", "의", "은", "는", "을", "를", "에는", "에도", "에서", "부터", "까지", "로", "으로"]


def _with(particles: list[str], *words: str) -> list[str]:
    return [w + x for w in words for x in particles if w + x]


def _value_set(name: str, description: str, default: str, values: list[tuple[str, list[str]]]) -> dict:
    return {"name": name, "description": description, "default_value": default, "use_user_as_default": False,
            "use_matched_synonym_in_result": False, "use_stemming_for_matching": True, "use_llm": False,
            "values": [{"value": v, "synonyms": list(dict.fromkeys(s))} for v, s in values]}


def _channel(particle_words: tuple[str, ...], *extra: str) -> list[str]:
    return [*extra, *_with(_JOSA, *particle_words)]


VALUE_SETS = [
    _value_set("SH_YEAR", "SH 판매 데이터의 연도 (calendar year)", "2000", [
        (y, _with(_PARTICLES, f"{y}년", f"{y}년도") + [y] + _with(_JOSA, f"{y}년", f"{y}년도") + [f"{y} 회계연도", f"{y} 회계"])
        for y in ("1998", "1999", "2000", "2001")]),
    _value_set("SH_CHANNEL", "SH 판매 채널 이름", "Internet", [
        ("Internet", _with(["", "에서", " 채널", "의"], "인터넷", "온라인") + ["internet", "online"] + _with(_JOSA, "인터넷", "온라인")),
        ("Direct Sales", _channel(("직접 판매", "직판"), "직접 판매", "직판", "direct sales")),
        ("Partners", _channel(("파트너", "협력사"), "파트너", "파트너 채널", "협력사", "partners")),
        ("Catalog", _channel(("카탈로그",), "카탈로그", "카탈로그 채널", "catalog")),
        ("Tele Sales", _channel(("텔레세일즈", "전화 판매"), "텔레세일즈", "전화 판매", "tele sales"))]),
    _value_set("SH_TOPN", "상위 몇 개를 보일지", "5",
               [(n, [f"상위 {n}개", f"{n}개", f"top {n}", f"TOP{n}", n]) for n in ("3", "5", "10", "20")]),
    _value_set("SH_CHANNEL_CLASS", "판매 채널 구분 (channels.channel_class)", "Indirect", [
        ("Direct", _with(["", " 판매", " 채널"], "직접") + ["direct"]),
        ("Indirect", _with(["", " 판매", " 채널"], "간접") + ["indirect"])]),
    _value_set("SH_QUARTER", "분기 번호", "Q4",
               [(f"Q{n}", _with(_JOSA, f"{n}분기") + [f"{n}사분기", f"q{n}"]) for n in (1, 2, 3, 4)]),
]


# ── 대상 ──

_SALES_TIMES = " FROM sales s JOIN times t ON t.time_id = s.time_id"


def _input(name: str, value_set: str, default: str) -> dict:
    return {"name": name, "resolved_default": default, "target_value_set": value_set}


def _target(title: str, description: str, sql: str, queries: list[str], tags: list[str], inputs: tuple = ()) -> dict:
    return {"title": title, "descriptions": [description], "target_action": {"sql": sql, "target_inputs": list(inputs)},
            "sample_queries": queries, "tags": tags}


TARGETS = [
    _target("전체 고객 수", "등록된 고객이 모두 몇 명인지 센 값",
            "SELECT COUNT(*) AS customers FROM customers",
            ["전체 고객 수를 알려줘", "우리 고객은 모두 몇 명이야?", "How many customers are there?"], ["고객"]),
    _target("채널별 판매 건수", "판매 채널 이름마다의 판매 건수",
            "SELECT ch.channel_desc, COUNT(*) AS sales_count FROM sales s JOIN channels ch ON ch.channel_id = s.channel_id "
            "GROUP BY ch.channel_desc ORDER BY sales_count DESC",
            ["채널별 판매 건수를 알려줘", "어느 채널에서 거래가 가장 많아?", "Sales count by channel"], ["판매", "채널"]),
    _target("연도별 총 매출액", "연도마다의 총 매출액 추이",
            "SELECT t.calendar_year, SUM(s.amount_sold) AS amount" + _SALES_TIMES + " GROUP BY t.calendar_year ORDER BY t.calendar_year",
            ["연도별 총 매출액을 알려줘", "해마다 매출이 어떻게 변했어?", "Total revenue by year"], ["매출"]),
    _target("매출액 상위 제품", "매출액이 큰 제품의 이름과 매출액 순위",
            "SELECT p.prod_name, SUM(s.amount_sold) AS amount FROM sales s JOIN products p ON p.prod_id = s.prod_id "
            "GROUP BY p.prod_name ORDER BY amount DESC FETCH FIRST :TOP_N ROWS ONLY",
            ["매출액 상위 5개 제품의 이름과 매출액을 알려줘", "가장 많이 팔린 제품을 매출 순으로 보여줘", "Top 10 products by revenue"], ["제품", "매출"],
            (_input("TOP_N", "SH_TOPN", "5"),)),
    _target("국가별 고객 수", "고객이 사는 국가마다의 고객 수",
            "SELECT co.country_name, COUNT(*) AS customers FROM customers c JOIN countries co ON co.country_id = c.country_id "
            "GROUP BY co.country_name ORDER BY customers DESC",
            ["국가별 고객 수를 알려줘", "어느 나라에 고객이 많아?", "Customers by country"], ["고객", "국가"]),
    _target("채널과 연도의 상위 제품 카테고리", "한 채널의 한 연도에서 매출액이 가장 큰 제품 카테고리 3개",
            "SELECT p.prod_category, SUM(s.amount_sold) AS amount FROM sales s JOIN products p ON p.prod_id = s.prod_id "
            "JOIN channels ch ON ch.channel_id = s.channel_id JOIN times t ON t.time_id = s.time_id "
            "WHERE ch.channel_desc = :CHANNEL AND t.calendar_year = :SALES_YEAR GROUP BY p.prod_category ORDER BY amount DESC "
            "FETCH FIRST 3 ROWS ONLY",
            ["2000년 인터넷 채널에서 매출액이 가장 큰 제품 카테고리 상위 3개를 알려줘", "1999년 직접 판매에서 잘 팔린 제품 분류는?",
             "Top product categories on the Internet channel in 2001"], ["제품", "채널"],
            (_input("CHANNEL", "SH_CHANNEL", "Internet"), _input("SALES_YEAR", "SH_YEAR", "2000"))),
    _target("분기별 매출액", "한 연도의 분기마다의 매출액",
            "SELECT t.calendar_quarter_desc, SUM(s.amount_sold) AS amount" + _SALES_TIMES + " WHERE t.calendar_year = :SALES_YEAR "
            "GROUP BY t.calendar_quarter_desc ORDER BY t.calendar_quarter_desc",
            ["2001년 분기별 매출액을 알려줘", "1999년 매출을 분기로 나눠 보여줘", "Quarterly revenue in 2000"], ["매출", "분기"],
            (_input("SALES_YEAR", "SH_YEAR", "2000"),)),
    _target("직접·간접 채널 매출 합계", "직접 판매 또는 간접 판매 채널에서 나온 매출액의 합",
            "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN channels ch ON ch.channel_id = s.channel_id "
            "WHERE ch.channel_class = :CHANNEL_CLASS",
            ["간접 판매 채널에서 나온 매출액 합계를 알려줘", "직접 판매 채널의 매출은 얼마야?", "Revenue from indirect channels"], ["매출", "채널"],
            (_input("CHANNEL_CLASS", "SH_CHANNEL_CLASS", "Indirect"),)),
    _target("프로모션 대분류별 매출액", "프로모션이 적용된 판매만 놓고 프로모션 대분류마다의 매출액",
            "SELECT p.promo_category, SUM(s.amount_sold) AS amount FROM sales s JOIN promotions p ON p.promo_id = s.promo_id "
            "WHERE p.promo_category <> 'NO PROMOTION' GROUP BY p.promo_category ORDER BY amount DESC",
            ["프로모션 대분류별 매출액을 알려줘", "어떤 판촉 방식이 매출에 기여했어?", "Revenue by promotion category", "할인 행사 유형별 판매 금액"],
            ["프로모션"]),
    _target("여성 고객 구매액", "여성 고객이 구매한 금액의 합",
            "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN customers c ON c.cust_id = s.cust_id WHERE c.cust_gender = 'F'",
            ["여성 고객이 구매한 금액은 모두 얼마야?", "여성 고객 매출 합계", "Total purchases by female customers"], ["고객", "매출"]),
    _target("유효 상태 고객 수", "지금 유효 상태인 고객의 수",
            "SELECT COUNT(*) AS customers FROM customers WHERE cust_valid = 'A'",
            ["지금 유효 상태인 고객은 몇 명이야?", "활성 고객 수를 알려줘", "How many active customers?"], ["고객"]),
    _target("분기 판매 수량", "한 연도 한 분기에 팔린 수량의 합",
            "SELECT SUM(s.quantity_sold) AS quantity" + _SALES_TIMES + " WHERE t.calendar_quarter_desc = :SALES_YEAR || '-0' || SUBSTR(:QTR, 2)",
            ["2000년 4분기에 팔린 수량은 모두 몇 개야?", "1999년 1분기 판매 수량", "Units sold in Q2 2001"], ["수량", "분기"],
            (_input("SALES_YEAR", "SH_YEAR", "2000"), _input("QTR", "SH_QUARTER", "Q4"))),
    _target("회계연도 매출액", "회계연도(fiscal year) 기준의 매출액 합",
            "SELECT SUM(s.amount_sold) AS amount" + _SALES_TIMES + " WHERE t.fiscal_year = :SALES_YEAR",
            ["2000 회계연도 매출액을 알려줘", "1999 회계연도 매출은?", "Fiscal year 2001 revenue", "회계 기준으로 집계한 2001년 매출"], ["매출", "회계"],
            (_input("SALES_YEAR", "SH_YEAR", "2000"),)),
]

BY_TITLE = {t["title"]: t for t in TARGETS}
ALLOWED_VALUES = {v["name"]: {x["value"] for x in v["values"]} for v in VALUE_SETS}
SYNONYMS = {v["name"]: {x["value"]: x["synonyms"] for x in v["values"]} for v in VALUE_SETS}

# 화면의 예시 질문 — 「등록된 질문」 은 대상의 예시 질문 그대로(tests/test_tas.py 가 지킨다)
EXAMPLES = [
    {"group": "등록된 질문", "text": "전체 고객 수를 알려줘"},
    {"group": "등록된 질문", "text": "연도별 총 매출액을 알려줘"},
    {"group": "등록된 질문", "text": "매출액 상위 5개 제품의 이름과 매출액을 알려줘"},
    {"group": "등록된 질문", "text": "2000년 인터넷 채널에서 매출액이 가장 큰 제품 카테고리 상위 3개를 알려줘"},
    {"group": "등록된 질문", "text": "2001년 분기별 매출액을 알려줘"},
    {"group": "등록된 질문", "text": "1999년 1분기 판매 수량"},
    {"group": "등록되지 않은 질문", "text": "이익이 가장 큰 제품이 뭐야?"},
    {"group": "등록되지 않은 질문", "text": "2005년 분기별 매출액을 알려줘"},
    {"group": "등록되지 않은 질문", "text": "김치찌개 맛있게 끓이는 법"},
]


def definitions() -> dict:
    """화면에 보일 모양 — 대상 · 값 집합 · 예시 질문 · 한도."""
    return {
        "space": SPACE,
        "targets": [{"title": t["title"], "description": t["descriptions"][0], "sql": t["target_action"]["sql"],
                     "inputs": [{"name": i["name"], "value_set": i["target_value_set"], "default": i["resolved_default"]}
                                for i in t["target_action"]["target_inputs"]],
                     "sample_queries": t["sample_queries"]} for t in TARGETS],
        "value_sets": [{"name": v["name"], "values": v["values"]} for v in VALUE_SETS],
        "examples": EXAMPLES,
        "limits": {"question": MAX_QUESTION, "rows": MAX_ROWS},
    }


# ── 검색 공간의 상태 ──

def _first(e) -> str:
    return (redact(str(e)).splitlines() or [type(e).__name__])[0][:300]


def reason_of(error: Exception) -> str:
    """검색 공간을 읽지 못한 까닭 한 줄."""
    text = str(error)
    if "ORA-20006" in text:
        return f"검색 공간이 없습니다 — {SPACE}"
    if "PLS-00201" in text or "ORA-06550" in text:
        return "DBMS_TRUSTED_SEARCH를 실행할 수 없습니다 — TAS 미설치 또는 EXECUTE 권한 없음"
    return f"검색 공간 확인 실패 — {_first(error)}"


async def status(pool) -> dict:
    """{ready, reason} — 검색 공간이 있고 패키지를 실행할 수 있는가(읽기만)."""
    try:
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                out = cur.var(str, 4000)
                await cur.execute(f"BEGIN :o := {PACKAGE}get_search_space_id(:n); END;", {"o": out, "n": SPACE})
                found = out.getvalue()
    except Exception as e:
        logger.warning("[tas] 검색 공간 확인 실패: %s", _first(e))
        return {"ready": False, "reason": reason_of(e)}
    return {"ready": bool(found), "reason": "" if found else f"검색 공간이 없습니다 — {SPACE}"}


# ── 전용 접속 ──

_conn = None
_lock = asyncio.Lock()


async def _connection():
    global _conn
    if _conn is not None and not _conn.is_healthy():
        await _drop()
    if _conn is None:
        _conn = await connect_standalone(TIMEOUT_MS)
    return _conn


async def _drop() -> None:
    global _conn
    conn, _conn = _conn, None
    if conn is None:
        return
    try:
        await conn.close()
    except Exception as e:          # 끊긴 접속의 close 는 RuntimeError 를 낼 때가 있다
        logger.warning("[tas] 접속 닫기 실패: %s", _first(e))


async def close() -> None:
    """서버 종료 때 — 도는 호출이 있으면 끝난 뒤에 닫는다."""
    async with _lock:
        await _drop()


async def _search(conn, question: str) -> dict:
    """preview_search — TAS 의 대시보드에 기록을 남기지 않는다. LLM 없음."""
    cur = conn.cursor()
    try:
        out = cur.var(oracledb.DB_TYPE_JSON)
        await cur.execute(f"BEGIN {PACKAGE}preview_search(p_user_query => :q, p_search_space => :s, p_search_record => :o); END;",
                          {"q": question, "s": SPACE, "o": out})
        record = out.getvalue()
    finally:
        cur.close()
    await conn.rollback()
    return record or {}


async def _search_retrying(question: str) -> tuple:
    conn = await _connection()
    try:
        return conn, await _search(conn, question)
    except Exception as e:
        if conn.is_healthy():
            raise
        logger.warning("[tas] 접속이 끊겨 다시 접속합니다: %s", _first(e))
        await _drop()
        conn = await _connection()
        return conn, await _search(conn, question)


# ── 답 ──

def candidates(record: dict) -> list[dict]:
    """검색 결과 → 순위대로의 후보. TAS 의 sql · resolved_target_action · rewritten_* 은 담지 않는다."""
    out = [{"rank": int(m["rank"]), "title": m["search_target_title"], "score": float(m["score"]),
            "registered_question": m.get("original_candidate"), "match_type": m.get("match_candidate_type"),
            "values": m.get("target_input_matches") or {}} for m in record.get("search_matches") or []]
    return sorted(out, key=lambda c: c["rank"])


def mentioned(question: str, terms: list[str]) -> bool:
    """질문에 그 값(또는 동의어)이 적혀 있는가. 숫자만으로 된 말은 다른 숫자의 일부가 아닐 때만(「2005」 속의 「5」 는 아니다)."""
    q = question.lower()
    for term in terms:
        t = str(term).strip().lower()
        if not t:
            continue
        if t.isdigit():
            if re.search(rf"(?<!\d){re.escape(t)}(?!\d)", q):
                return True
        elif t in q:
            return True
    return False


def bind_values(target: dict, extracted: dict, question: str = "") -> tuple[dict, list[dict]]:
    """대상의 파라미터마다 bind 값 — 뽑힌 값이 값 집합에 있을 때만 쓰고, 아니면 기본값.

    TAS 는 값을 뽑았는지 기본값을 넣었는지 알려 주지 않는다. `is_default` = 적용된 값이 기본값과 같다,
    `in_question` = 그 값이나 동의어가 질문에 적혀 있다(앱이 글자 그대로 찾는다 — TAS 의 동의어 맞추기도 글자 그대로다).
    화면은 기본값과 같고 질문에 없을 때만 「기본값」 이라고 표시한다.
    """
    binds, applied = {}, []
    for item in target["target_action"]["target_inputs"]:
        name, default = item["name"], item["resolved_default"]
        got = str(extracted.get(name, default))
        binds[name] = got if got in ALLOWED_VALUES[item["target_value_set"]] else default
        applied.append({"name": name, "value": binds[name], "is_default": binds[name] == default,
                        "in_question": mentioned(question, [binds[name]] + SYNONYMS[item["target_value_set"]].get(binds[name], []))})
    return binds, applied


async def _execute(conn, sql: str, binds: dict) -> tuple[list[str], list[list], bool]:
    """(열 이름, 행, 한도를 넘었나). 읽기 전용 트랜잭션."""
    await conn.rollback()
    cur = conn.cursor()
    try:
        await cur.execute("SET TRANSACTION READ ONLY")
        await cur.execute(sql, binds)
        columns = [d[0] for d in cur.description]
        rows = await cur.fetchmany(MAX_ROWS + 1)
    finally:
        cur.close()
        try:
            await conn.rollback()
        except Exception as e:
            logger.warning("[tas] 롤백 실패: %s", _first(e))
    return columns, [list(r) for r in rows[:MAX_ROWS]], len(rows) > MAX_ROWS


def _empty() -> dict:
    return {"matched": False, "top": None, "values": [], "sql": None, "binds": {}, "columns": [], "rows": [], "truncated": False, "others": [],
            "elapsed_ms": {"search": None, "run": None}}


async def answer(question: str) -> dict:
    """질문 → 가장 가까운 등록 질문의 대상 → 앱의 정의에 있는 문장을 실행. 실패는 `error` 에 담고 예외를 내지 않는다."""
    res = _empty()
    t0 = time.perf_counter()
    async with _lock:
        try:
            conn, record = await _search_retrying(question)
        except Exception as e:
            logger.warning("[tas] 검색 실패: %s", _first(e))
            res["error"] = redact(str(e))
            return res
        res["elapsed_ms"]["search"] = int((time.perf_counter() - t0) * 1000)
        found = candidates(record)
        if not found:                       # 등록된 것이 없거나 TAS 가 걸러 냈다
            return res
        top = found[0]
        res["matched"] = True
        res["top"] = {k: top[k] for k in ("title", "registered_question", "match_type", "score")}
        res["others"] = [{k: c[k] for k in ("title", "registered_question", "match_type", "score")} for c in found[1:3]]
        target = BY_TITLE.get(top["title"])
        if target is None:
            res["error"] = "앱의 정의에 없는 대상 — 실행하지 않음"
            return res
        res["sql"] = target["target_action"]["sql"]
        res["binds"], res["values"] = bind_values(target, top["values"], question)
        t1 = time.perf_counter()
        try:
            res["columns"], res["rows"], res["truncated"] = await _execute(conn, res["sql"], res["binds"])
        except Exception as e:
            logger.warning("[tas] 등록된 SQL 실행 실패: %s", _first(e))
            res["error"] = redact(str(e))
        res["elapsed_ms"]["run"] = int((time.perf_counter() - t1) * 1000)
    return res
