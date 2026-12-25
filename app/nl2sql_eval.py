"""NL2SQL 정확도 측정 — 질문과 정답 SQL 의 세트를 Select AI 가 여러 번 풀게 하고, 프로필마다 몇 번 맞혔는지 센다.

차례: ① 정답 SQL 을 한 번씩 실행해 정답 행을 얻는다 ② 회차 × 질문 × 프로필마다 showsql → 문장 거름 → 읽기 전용 실행 → 정답 행과 비교.
LLM 이 낀 결과는 한 번 잰 값으로 말할 수 없어 반복해서 세고, 건수가 아니라 리턴 결과를 정답과 맞댄다. 서버는 결과를 남기지 않는다
(Select AI 호출은 다른 호출처럼 AI_QUERY_LOG 에 source=EVAL 로 남는다).

비교 규칙(`compare_rows`): 행의 차례와 열 이름은 보지 않는다. 열의 차례가 달라도 열끼리 짝이 지어지면 같다.
"""
from __future__ import annotations

import asyncio
import logging
import re
import statistics
import time
from collections.abc import Callable
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Context, Decimal

from app.database import connect_standalone
from app.di_nlsql import _TOKEN, tidy
from app.redact import redact
from app.select_ai import run_select_ai
from app.sqlsafe import ident

logger = logging.getLogger(__name__)

MAX_QUESTIONS = 50
MAX_REPEATS = 5
MAX_PROFILES = 3
MAX_CALLS = 300
MAX_ROWS = 5000
MAX_SQL_CHARS = 20000
WORKERS = 3
GEN_TIMEOUT_MS = 120000
RUN_TIMEOUT_MS = 60000

CORRECT = ("match", "match_subset_cols")

EVAL_LOCK = asyncio.Lock()
BUSY_MESSAGE = "정확도 측정이 이미 실행 중입니다."

# 중지한 측정에서 이미 나간 호출을 마저 받고 접속을 닫는 태스크 — 참조를 쥐고 있어야 도중에 수거되지 않는다
_closing: set[asyncio.Task] = set()

# 측정용 프로필(scripts/seed_eval_profiles.py 가 만든다). ANNO 를 기준으로 SEM 과 속성 셋은 하나씩만 다르다
EVAL_PREFIX = "EVAL_SH_"
EVAL_MODELS = {"GPT": "OCI_SH_GPTOSS", "LLAMA": "OCI_SH_PROFILE"}          # 이름 조각 → 속성을 복사할 기준 프로필
EVAL_MODEL_NAMES = {"GPT": "openai.gpt-oss-120b", "LLAMA": "meta.llama-3.3-70b-instruct"}   # 기준 프로필의 모델이 바뀌어도 그대로 둔다

# Select AI Semantic Context — custom source(PL/SQL 함수)가 업무 용어집을 돌려준다
SEM_SOURCE = "EVAL_SH_GLOSSARY_SRC"
SEM_FUNCTION = "EVAL_SH_GLOSSARY"
GLOSSARY = [
    {"term": "매출액", "definition": "매출액과 구매 금액은 sales.amount_sold 의 합계다. 판매 수량은 sales.quantity_sold 의 합계, 판매 건수는 sales 의 행 수다."},
    {"term": "프로모션 적용 판매", "definition": "promotions.promo_category 가 'NO PROMOTION' 인 행은 프로모션 없음을 뜻한다. 프로모션 적용 매출 · 판매는 'NO PROMOTION' 을 제외한다."},
    {"term": "직접 · 간접 채널", "definition": "판매 채널의 구분은 channels.channel_class 다. 직접 채널은 'Direct', 간접 채널은 'Indirect', 그 밖은 'Others' 다."},
    {"term": "유효 고객", "definition": "customers.cust_valid 는 고객의 유효 상태 코드다. 'A' 는 유효, 'I' 는 비유효다."},
    {"term": "성별", "definition": "customers.cust_gender 는 'M' 남성, 'F' 여성이다."},
    {"term": "분기", "definition": "times.calendar_quarter_desc 는 'YYYY-0Q' 형식의 글이다(1~4분기 = 01~04)."},
    {"term": "회계연도", "definition": "회계연도는 times.fiscal_year, 회계 분기는 times.fiscal_quarter_desc 다. 회계라고 하지 않은 연도는 times.calendar_year 다."},
]

# 설정 — annotations · Few-shot · ANNO 에서 더하거나 바꾸는 속성
EVAL_VARIANTS = {
    "BASE": {"annotations": False},
    "ANNO": {"annotations": True},
    "FEW": {"annotations": True, "fewshot": True},
    "SEM": {"annotations": True, "attrs": {"semantic_source": [SEM_SOURCE]}},
    "CASE": {"annotations": True, "attrs": {"case_sensitive_values": "true"}, "models": ("GPT",)},
    "NOCONS": {"annotations": True, "attrs": {"constraints": "false"}, "models": ("GPT",)},
    "AUTO": {"annotations": True, "attrs": {"object_list_mode": "automated"}, "models": ("GPT",)},
}
SETTING_ATTRS = ("model", "annotations", "comments", "semantic_source", "case_sensitive_values", "constraints",
                 "enforce_object_list", "object_list_mode")

# 표본 세트 — SH 스키마. 2026-12-25 이 DB 에서 실행해 확인했다(정답 행 수 1 · 4 · 4 · 5 · 19 · 3 · 4 · 1 · 3 · 1 · 1 · 1 · 1).
# 열은 질문이 달라고 한 것만 둔다: 정답에 열이 많을수록 맞는 답이 「열이 모자라다」 로 틀린다.
SAMPLE_SET = [
    {"question": "전체 고객 수를 알려줘", "sql": "SELECT COUNT(*) AS customers FROM customers"},
    {"question": "채널별 판매 건수를 알려줘. 채널 이름과 건수를 보여줘",
     "sql": "SELECT ch.channel_desc, COUNT(*) AS sales_count FROM sales s JOIN channels ch ON ch.channel_id = s.channel_id GROUP BY ch.channel_desc"},
    {"question": "연도별 총 매출액을 알려줘",
     "sql": "SELECT t.calendar_year, SUM(s.amount_sold) AS amount FROM sales s JOIN times t ON t.time_id = s.time_id GROUP BY t.calendar_year"},
    {"question": "매출액 상위 5개 제품의 이름과 매출액을 알려줘",
     "sql": "SELECT p.prod_name, SUM(s.amount_sold) AS amount FROM sales s JOIN products p ON p.prod_id = s.prod_id "
            "GROUP BY p.prod_name ORDER BY amount DESC FETCH FIRST 5 ROWS ONLY"},
    {"question": "국가별 고객 수를 알려줘. 국가 이름과 고객 수를 보여줘",
     "sql": "SELECT co.country_name, COUNT(*) AS customers FROM customers c JOIN countries co ON co.country_id = c.country_id GROUP BY co.country_name"},
    {"question": "2000년 인터넷 채널(Internet)에서 매출액이 가장 큰 제품 카테고리 상위 3개와 매출액을 알려줘",
     "sql": "SELECT p.prod_category, SUM(s.amount_sold) AS amount FROM sales s JOIN products p ON p.prod_id = s.prod_id "
            "JOIN channels ch ON ch.channel_id = s.channel_id JOIN times t ON t.time_id = s.time_id "
            "WHERE ch.channel_desc = 'Internet' AND t.calendar_year = 2000 GROUP BY p.prod_category ORDER BY amount DESC FETCH FIRST 3 ROWS ONLY"},
    {"question": "2001년 분기별 매출액을 알려줘. 분기(YYYY-QQ)와 매출액을 보여줘",
     "sql": "SELECT t.calendar_quarter_desc, SUM(s.amount_sold) AS amount FROM sales s JOIN times t ON t.time_id = s.time_id "
            "WHERE t.calendar_year = 2001 GROUP BY t.calendar_quarter_desc"},
    {"question": "간접 판매 채널에서 나온 매출액 합계를 알려줘",
     "sql": "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN channels ch ON ch.channel_id = s.channel_id WHERE ch.channel_class = 'Indirect'"},
    {"question": "프로모션이 적용된 판매만 놓고 프로모션 대분류별 매출액을 알려줘",
     "sql": "SELECT p.promo_category, SUM(s.amount_sold) AS amount FROM sales s JOIN promotions p ON p.promo_id = s.promo_id "
            "WHERE p.promo_category <> 'NO PROMOTION' GROUP BY p.promo_category"},
    {"question": "여성 고객이 구매한 금액은 모두 얼마야?",
     "sql": "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN customers c ON c.cust_id = s.cust_id WHERE c.cust_gender = 'F'"},
    {"question": "지금 유효 상태인 고객은 몇 명이야?",
     "sql": "SELECT COUNT(*) AS customers FROM customers WHERE cust_valid = 'A'"},
    {"question": "2000년 4분기에 팔린 수량은 모두 몇 개야?",
     "sql": "SELECT SUM(s.quantity_sold) AS quantity FROM sales s JOIN times t ON t.time_id = s.time_id WHERE t.calendar_quarter_desc = '2000-04'"},
    {"question": "2000 회계연도 매출액을 알려줘",
     "sql": "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN times t ON t.time_id = s.time_id WHERE t.fiscal_year = 2000"},
]

# FEW 프로필에 등록하는 Few-shot 예시 — 측정 세트에 없는 질문으로, 같은 종류의 표기 · 조인을 보인다(행 모양은 app/fewshot 의 register_rows)
FEWSHOT_EXAMPLES = [
    {"question": "직접 판매 채널에서 팔린 수량 합계를 알려줘",
     "sql": "SELECT SUM(s.quantity_sold) AS quantity FROM sales s JOIN channels ch ON ch.channel_id = s.channel_id WHERE ch.channel_class = 'Direct'",
     "note": "직접 · 간접 구분은 channels.channel_class (Direct, Indirect, Others)"},
    {"question": "TV 프로모션이 적용된 판매의 매출액을 알려줘",
     "sql": "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN promotions p ON p.promo_id = s.promo_id WHERE p.promo_category = 'TV'",
     "note": "프로모션 대분류는 promotions.promo_category, 프로모션이 없는 판매는 'NO PROMOTION'"},
    {"question": "남성 고객은 몇 명이야?",
     "sql": "SELECT COUNT(*) AS customers FROM customers WHERE cust_gender = 'M'",
     "note": "성별 코드 cust_gender: M, F"},
    {"question": "유효하지 않은 상태의 고객 중 남성은 몇 명이야?",
     "sql": "SELECT COUNT(*) AS customers FROM customers WHERE cust_valid = 'I' AND cust_gender = 'M'",
     "note": "고객 유효 상태 cust_valid: A = 유효, I = 비유효"},
    {"question": "소득이 30,000 미만인 고객 수를 알려줘",
     "sql": "SELECT COUNT(*) AS customers FROM customers WHERE cust_income_level = 'A: Below 30,000'",
     "note": "cust_income_level 의 값은 구간 글자와 범위를 함께 쓴다"},
    {"question": "1999년 2분기 매출액을 알려줘",
     "sql": "SELECT SUM(s.amount_sold) AS amount FROM sales s JOIN times t ON t.time_id = s.time_id WHERE t.calendar_quarter_desc = '1999-02'",
     "note": "분기 표기 calendar_quarter_desc: YYYY-0Q"},
    {"question": "1999 회계연도의 회계 분기별 판매 수량을 알려줘",
     "sql": "SELECT t.fiscal_quarter_desc, SUM(s.quantity_sold) AS quantity FROM sales s JOIN times t ON t.time_id = s.time_id "
            "WHERE t.fiscal_year = 1999 GROUP BY t.fiscal_quarter_desc",
     "note": "회계 기간은 times.fiscal_year · fiscal_quarter_desc (달력 연도와 다르다)"},
    {"question": "1998년 국가 지역별 매출액을 알려줘",
     "sql": "SELECT co.country_region, SUM(s.amount_sold) AS amount FROM sales s JOIN customers c ON c.cust_id = s.cust_id "
            "JOIN countries co ON co.country_id = c.country_id JOIN times t ON t.time_id = s.time_id WHERE t.calendar_year = 1998 GROUP BY co.country_region",
     "note": "판매의 국가는 sales → customers → countries"},
]


def eval_profile_name(model_key: str, variant: str) -> str:
    return f"{EVAL_PREFIX}{model_key}_{variant}"


def eval_profiles() -> list[tuple[str, str, str]]:
    """만드는 측정용 프로필 — (이름, 모델 조각, 설정 조각)."""
    return [(eval_profile_name(m, v), m, v) for m in EVAL_MODELS for v, cfg in EVAL_VARIANTS.items() if m in cfg.get("models", EVAL_MODELS)]


def _flag(value) -> bool:
    return str(value or "").strip().lower() == "true"


def _sources(value) -> str:
    """semantic_source 속성(JSON 배열 글)의 이름들."""
    return ", ".join(re.findall(r"[A-Za-z0-9_$#]+", str(value or "")))


def extra_settings(name: str, attrs: dict) -> list[str]:
    """모델 · Annotation · Few-shot 말고 그 프로필에서 다른 것. constraints 끔은 측정용에만 적는다(기준이 켬)."""
    out = []
    if _sources(attrs.get("semantic_source")):
        out.append(f"Semantic Context {_sources(attrs.get('semantic_source'))}")
    if _flag(attrs.get("case_sensitive_values")):
        out.append("case_sensitive_values true")
    if name.startswith("EVAL_") and attrs and not _flag(attrs.get("constraints")):
        out.append("constraints false")
    if _flag(attrs.get("enforce_object_list")):
        out.append("enforce_object_list true")
    if str(attrs.get("object_list_mode") or "").strip().lower() == "automated":
        out.append("object_list_mode automated")
    return out


def describe_profile(name: str, attrs: dict, fewshot: int | None) -> dict:
    """화면에 보일 프로필의 설정 값."""
    return {"name": name, "model": str(attrs.get("model") or ""), "annotations": _flag(attrs.get("annotations")),
            "comments": _flag(attrs.get("comments")), "fewshot": fewshot, "extra": extra_settings(name, attrs),
            "eval": name.startswith("EVAL_")}


async def profile_settings(pool, names: list[str]) -> list[dict]:
    """프로필마다 모델 · annotations · comments · 다른 속성 · Few-shot 건수. 건수는 그 프로필의 피드백 벡터 인덱스에서 센다(못 읽으면 None)."""
    attrs: dict[str, dict] = {n: {} for n in names}
    counts: dict[str, int | None] = {}
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT profile_name, attribute_name, DBMS_LOB.SUBSTR(attribute_value, 1000, 1) FROM user_cloud_ai_profile_attributes "
                              "WHERE attribute_name IN (" + ", ".join(f"'{a}'" for a in SETTING_ATTRS) + ")")
            for profile, key, value in await cur.fetchall():
                if profile in attrs:
                    attrs[profile][key] = value
            try:
                await cur.execute("SELECT index_name FROM user_cloud_vector_indexes")
                indexes = {r[0] for r in await cur.fetchall()}
            except Exception as e:
                logger.warning("[eval] 벡터 인덱스 목록 조회 실패: %s", _first(e))
                indexes = None
            for n in names:
                index = f"{n.upper()}_FEEDBACK_VECINDEX"
                if indexes is None:
                    counts[n] = None
                elif index not in indexes:
                    counts[n] = 0
                else:
                    try:
                        await cur.execute(f'SELECT COUNT(*) FROM "{ident(index)}$VECTAB"')
                        counts[n] = int((await cur.fetchone())[0])
                    except Exception as e:
                        logger.warning("[eval] Few-shot 건수 조회 실패 %s: %s", n, _first(e))
                        counts[n] = None
    return [describe_profile(n, attrs[n], counts.get(n)) for n in names]


def limits() -> dict:
    return {"questions": MAX_QUESTIONS, "repeats": MAX_REPEATS, "profiles": MAX_PROFILES, "calls": MAX_CALLS, "rows": MAX_ROWS}


def check_request(items: list[dict], profiles: list[str], repeats: int) -> str:
    """한도 검사 — 걸리면 까닭, 아니면 빈 글."""
    if not items:
        return "질문 세트가 비었습니다."
    if len(items) > MAX_QUESTIONS:
        return f"질문은 {MAX_QUESTIONS}개까지입니다: {len(items)}"
    for i, it in enumerate(items, start=1):
        q, s = str(it.get("question") or "").strip(), str(it.get("sql") or "").strip()
        if not q or not s:
            return f"질문 또는 정답 SQL 이 비었습니다: {i}번"
        if len(s) > MAX_SQL_CHARS or len(q) > 4000:
            return f"질문 또는 정답 SQL 이 너무 깁니다: {i}번"
    if not profiles:
        return "프로필을 고르세요."
    if len(profiles) > MAX_PROFILES:
        return f"프로필은 {MAX_PROFILES}개까지입니다."
    if not 1 <= repeats <= MAX_REPEATS:
        return f"반복 횟수는 1~{MAX_REPEATS}입니다."
    calls = len(items) * len(profiles) * repeats
    if calls > MAX_CALLS:
        return f"호출 수가 한도를 넘습니다: {calls} / {MAX_CALLS}"
    return ""


# ── 문장 거름 ──

_WRITE = frozenset("INSERT UPDATE DELETE MERGE DROP ALTER CREATE GRANT REVOKE TRUNCATE BEGIN DECLARE EXECUTE CALL PRAGMA LOCK FUNCTION PROCEDURE".split())
_OUTSIDE = ("UTL_", "APEX_", "DBMS_")          # 밖으로 나가거나 다른 것을 실행할 수 있는 패키지 — 읽기 전용 트랜잭션이 막지 못한다


def classify_sql(sql: str) -> tuple[str, str]:
    """(종류, 까닭). 종류: ok = 실행한다 · blocked = 실행하지 않는다(실행 오류) · none = SQL 이 아니다(생성 실패)."""
    toks: list[tuple[str, str]] = []
    for m in _TOKEN.finditer(sql or ""):
        if m.lastgroup != "space":
            toks.append((m.lastgroup, m.group().upper() if m.lastgroup == "word" else m.group()))
    head = next((t for t in toks if t != ("sign", "(")), None)
    if head is None:
        return "none", "빈 응답"
    if head[0] != "word" or head[1] not in ("SELECT", "WITH"):
        if head[0] == "word" and head[1] in _WRITE:
            return "blocked", f"SELECT · WITH 문만 실행합니다: {head[1]}"
        return "none", "SQL 이 아닌 응답"
    for i, (kind, v) in enumerate(toks):
        if kind == "sign" and v == ";":
            return "blocked", "문장이 둘 이상입니다"
        if kind == "sign" and v in "@'\"":
            return "blocked", f"허용하지 않는 구문입니다: {v}"
        if kind == "word" and v in _WRITE:
            return "blocked", f"허용하지 않는 구문입니다: {v}"
        if kind == "word" and (v.startswith(_OUTSIDE) or v == "HTTPURITYPE") and v != "DBMS_LOB" and i + 1 < len(toks) and toks[i + 1] == ("sign", "."):
            return "blocked", f"허용하지 않는 패키지입니다: {v}"
        if kind == "word" and v == "HTTPURITYPE":
            return "blocked", f"허용하지 않는 패키지입니다: {v}"
    return "ok", ""


# ── 결과 비교(순수 함수) ──

_SIX = Context(prec=6, rounding=ROUND_HALF_EVEN)
_TOL = Decimal("0.000005")          # 유효 6자리


def norm(value):
    """비교용 값 — 숫자는 Decimal, 날짜 · 시각은 ISO 글, 글은 앞뒤 공백 제거, NULL 은 None."""
    if value is None:
        return None
    if isinstance(value, bool):
        return Decimal(int(value))
    if isinstance(value, (int, Decimal)):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(repr(value))
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() and value.tzinfo is None else value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip() or None          # Oracle 에서 빈 글은 NULL 이다


def _integral(d: Decimal) -> bool:
    return d == d.to_integral_value()


def same_value(a, b) -> bool:
    """정규화한 값 둘. 정수끼리는 정확히, 소수가 끼면 유효 6자리 또는 소수 둘째 자리 이상의 반올림까지 같다고 본다."""
    if a == b:
        return True
    if not (isinstance(a, Decimal) and isinstance(b, Decimal)) or not (a.is_finite() and b.is_finite()):
        return False
    if _integral(a) and _integral(b):
        return False
    if _SIX.plus(a) == _SIX.plus(b) or abs(a - b) <= _TOL * max(abs(a), abs(b)):
        return True
    places = [max(0, -x.normalize().as_tuple().exponent) for x in (a, b)]
    short, long = (a, b) if places[0] <= places[1] else (b, a)
    d = min(places)
    return d >= 2 and long.quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP) == short


def _order(v) -> tuple:
    if v is None:
        return (0, "")
    if isinstance(v, Decimal):
        return (1, v)
    return (2, v)


def _same_rows(a: list[tuple], b: list[tuple]) -> bool:
    """행의 다중집합이 같은가. 글과 NULL 로 먼저, 숫자로 다음에 늘어놓고 짝지어 견준다(차례의 오차가 글을 섞지 않게)."""
    if len(a) != len(b):
        return False

    def key(row):
        return (tuple(_order(v) if not isinstance(v, Decimal) else (1, "") for v in row), tuple(v for v in row if isinstance(v, Decimal)))

    return all(all(same_value(x, y) for x, y in zip(r, s, strict=True)) for r, s in zip(sorted(a, key=key), sorted(b, key=key), strict=True))


def _column_match(truth: list[tuple], got: list[tuple], n_truth: int, n_got: int) -> bool:
    """정답의 열마다 답의 열을 하나씩 짝지어(겹치지 않게) 그 열만 본 행들이 정답과 같은 짝이 있는가."""
    def column(rows, i):
        return [(r[i],) for r in rows]

    candidates = []
    for i in range(n_truth):
        want = column(truth, i)
        found = [j for j in range(n_got) if _same_rows(want, column(got, j))]
        if not found:
            return False
        found.sort(key=lambda j: j != i)          # 같은 자리의 열부터
        candidates.append(found)
    tries = 0

    def search(i: int, used: list[int]) -> bool:
        nonlocal tries
        if i == n_truth:
            tries += 1
            return _same_rows(truth, [tuple(r[j] for j in used) for r in got])
        return any(search(i + 1, [*used, j]) for j in candidates[i] if j not in used and tries < 200)

    return search(0, [])


def compare_rows(truth: tuple[list, list], got: tuple[list, list]) -> str:
    """(열 이름, 행) 둘을 견준다 → match · match_subset_cols(답에 열이 더 있다) · mismatch."""
    n_truth, n_got = len(truth[0]), len(got[0])
    if len(truth[1]) != len(got[1]) or n_got < n_truth:
        return "mismatch"
    t = [tuple(norm(v) for v in r) for r in truth[1]]
    g = [tuple(norm(v) for v in r) for r in got[1]]
    if not _column_match(t, g, n_truth, n_got):
        return "mismatch"
    return "match" if n_got == n_truth else "match_subset_cols"


# ── 실행 ──

def _first(e) -> str:
    return (redact(str(e)).splitlines() or [type(e).__name__])[0][:300]


class _Pool:
    """run_select_ai 에 넘기는 풀 모양 — 작업자의 접속 하나를 빌려준다(LLM 호출이 앱의 풀을 붙잡지 않게)."""

    def __init__(self, worker):
        self.worker = worker

    @asynccontextmanager
    async def acquire(self):
        yield await self.worker.connection(GEN_TIMEOUT_MS)


class DbWorker:
    """풀 밖 접속 하나로 문장을 만들고 실행한다."""

    def __init__(self):
        self.conn = None

    async def connection(self, timeout_ms: int):
        if self.conn is not None and not self.conn.is_healthy():
            await self.close()
        if self.conn is None:
            self.conn = await connect_standalone(timeout_ms)
        self.conn.call_timeout = timeout_ms
        return self.conn

    async def generate(self, profile: str, question: str) -> dict:
        r = await run_select_ai(_Pool(self), question, "showsql", profile, source="EVAL")
        return {"sql": r.get("result"), "error": r.get("error"), "elapsed_ms": r.get("elapsed_ms"), "model": r.get("model")}

    async def execute(self, sql: str) -> tuple[list[str], list[tuple], bool]:
        """(열 이름, 행, 한도를 넘었나). 읽기 전용 트랜잭션."""
        conn = await self.connection(RUN_TIMEOUT_MS)
        try:
            await conn.rollback()
            with conn.cursor() as cur:
                await cur.execute("SET TRANSACTION READ ONLY")
            with conn.cursor() as cur:
                cur.arraysize = 1000
                await cur.execute(sql)
                columns = [d[0] for d in cur.description]
                rows = []
                for r in await cur.fetchmany(MAX_ROWS + 1):
                    rows.append(tuple([await v.read() if hasattr(v, "read") else v for v in r]))
            return columns, rows[:MAX_ROWS], len(rows) > MAX_ROWS
        finally:
            try:
                await conn.rollback()
            except Exception as e:
                logger.warning("[eval] 롤백 실패: %s", _first(e))

    async def close(self) -> None:
        conn, self.conn = self.conn, None
        if conn is None:
            return
        try:
            await conn.close()
        except Exception as e:          # 끊긴 접속의 close 는 RuntimeError 를 낼 때가 있다
            logger.warning("[eval] 접속 닫기 실패: %s", _first(e))


def _sample(columns: list, rows: list) -> dict:
    return {"columns": columns, "rows": [list(r) for r in rows[:5]]}


async def run_eval(items: list[dict], profiles: list[str], repeats: int, emit, new_worker: Callable = DbWorker) -> dict:
    """측정 한 번. emit(data, name) 으로 start · step 을 알리고 요약을 돌려준다.

    취소되면(화면이 끊김) 새 호출을 하지 않는다. 이미 나간 호출은 취소하지 않고 끝나는 대로 접속을 닫는다 —
    도는 호출을 취소하면 python-oracledb 의 접속이 망가진다.
    """
    t0 = time.time()
    workers = [new_worker() for _ in range(WORKERS)]
    tasks: list[asyncio.Task] = []
    stopped = False

    async def close_all() -> None:
        await asyncio.gather(*tasks, return_exceptions=True)
        for w in workers:
            await w.close()

    try:
        truths: list[dict] = []
        for it in items:
            sql = tidy(it["sql"])
            kind, why = classify_sql(sql)
            truth: dict = {"sql": sql}
            if kind != "ok":
                truth["error"] = why
            else:
                try:
                    cols, rows, more = await workers[0].execute(sql)
                    if more:
                        truth["error"] = f"정답 결과가 {MAX_ROWS:,}행을 넘습니다"
                    else:
                        truth.update(columns=cols, rows=rows)
                except Exception as e:
                    truth["error"] = _first(e)
            truths.append(truth)

        jobs = [(p, i, n) for n in range(1, repeats + 1) for i, t in enumerate(truths) if "error" not in t for p in profiles]
        await emit({"total": len(jobs), "profiles": profiles, "repeats": repeats,
                    "truth": [{"index": i, "rows": len(t["rows"]) if "rows" in t else None, "error": t.get("error")} for i, t in enumerate(truths)]}, "start")

        done: list[dict] = []
        models: dict[str, str] = {}
        queue = iter(jobs)

        async def work(worker) -> None:
            for profile, index, n in queue:
                if stopped:
                    return
                truth = truths[index]
                res: dict = {"profile": profile, "index": index, "run": n, "verdict": "gen_error", "gen_ms": None, "run_ms": None, "rows": None, "sql": ""}
                got = None
                try:
                    g = await worker.generate(profile, str(items[index]["question"]).strip())
                except Exception as e:
                    logger.warning("[eval] 생성 실패 %s: %s", profile, _first(e))
                    g = {"error": str(e)}
                if stopped:
                    return
                res["gen_ms"] = g.get("elapsed_ms")
                models[profile] = g.get("model") or models.get(profile, "")
                if g.get("error"):
                    res["error"] = _first(g["error"])
                else:
                    sql = tidy(g.get("sql"))
                    res["sql"] = sql
                    kind, why = classify_sql(sql)
                    if kind != "ok":
                        res["verdict"] = "gen_error" if kind == "none" else "exec_error"
                        res["error"] = why
                    else:
                        t1 = time.time()
                        try:
                            cols, rows, more = await worker.execute(sql)
                            res["run_ms"] = int((time.time() - t1) * 1000)
                            res["rows"] = len(rows)
                            if more:
                                res.update(verdict="truncated", error=f"리턴 결과가 {MAX_ROWS:,}행을 넘습니다")
                            else:
                                res["verdict"] = await asyncio.to_thread(compare_rows, (truth["columns"], truth["rows"]), (cols, rows))
                                got = _sample(cols, rows)
                        except Exception as e:
                            res.update(verdict="exec_error", error=_first(e), run_ms=int((time.time() - t1) * 1000))
                await emit(dict(res), "step")
                done.append({**res, "got": got})

        tasks.extend(asyncio.create_task(work(w)) for w in workers)
        # gather 는 취소를 자식에게 넘긴다 — wait 는 넘기지 않는다
        finished, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
        for task in finished:
            task.result()
        return summarize(items, profiles, truths, done, models, int((time.time() - t0) * 1000))
    finally:
        stopped = True
        if all(t.done() for t in tasks):
            await close_all()
        else:
            closer = asyncio.create_task(close_all())
            _closing.add(closer)
            closer.add_done_callback(_closing.discard)


def summarize(items, profiles, truths, done, models, elapsed_ms) -> dict:
    done = sorted(done, key=lambda r: (r["index"], r["run"]))
    by_profile = []
    for p in profiles:
        mine = [r for r in done if r["profile"] == p]
        times = [r["gen_ms"] for r in mine if r["gen_ms"] is not None and r["verdict"] != "gen_error"]
        by_profile.append({"name": p, "model": models.get(p, ""), "total": len(mine),
                           "correct": sum(r["verdict"] in CORRECT for r in mine),
                           **{v: sum(r["verdict"] == v for r in mine) for v in ("match_subset_cols", "mismatch", "exec_error", "gen_error", "truncated")},
                           "gen_ms_median": int(statistics.median(times)) if times else None})
    questions = []
    for i, (it, truth) in enumerate(zip(items, truths, strict=True)):
        q = {"index": i, "question": it["question"], "truth_sql": truth["sql"],
             "truth_rows": len(truth["rows"]) if "rows" in truth else None, "by_profile": {}}
        if "error" in truth:
            q["truth_error"] = truth["error"]
        else:
            for p in profiles:
                mine = [r for r in done if r["profile"] == p and r["index"] == i]
                sqls: dict[str, dict] = {}
                for r in mine:
                    if r["sql"]:
                        s = sqls.setdefault(" ".join(r["sql"].split()), {"sql": r["sql"], "count": 0, "verdicts": []})
                        s["count"] += 1
                        s["verdicts"].append(r["verdict"])
                cell = {"correct": sum(r["verdict"] in CORRECT for r in mine), "total": len(mine),
                        "verdicts": [r["verdict"] for r in mine], "sqls": list(sqls.values())}
                wrong = next((r for r in mine if r["verdict"] not in CORRECT), None)
                if wrong:
                    cell["first_wrong"] = {"run": wrong["run"], "verdict": wrong["verdict"], "sql": wrong["sql"], "error": wrong.get("error"),
                                           "got_sample": wrong["got"], "truth_sample": _sample(truth["columns"], truth["rows"])}
                q["by_profile"][p] = cell
        questions.append(q)
    return {"profiles": by_profile, "questions": questions, "elapsed_ms": elapsed_ms, "calls": len(done)}
