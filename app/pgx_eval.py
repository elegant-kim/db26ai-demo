"""③ Graph › Property Graph 「질문」 의 정확도 측정 — 질문과 정답 문장의 세트를 Select AI 가 안내문 없이 · 함께 여러 번 풀게 하고 센다.

차례 · 판정 · 비교 · 중지는 NL2SQL 의 측정(`app/nl2sql_eval.run_eval`)을 그대로 쓴다. 거기서의 「프로필」 자리에 안내문 설정(`plain` · `hint`)이
들어가고, 바꾸는 것은 접속 하나(작업자)의 두 동작뿐이다:

  생성  화면의 질문과 같은 길(`pgxask.generate` — showsql, 못 만들면 한 번 더). 이력은 AI_QUERY_LOG source=EVAL, 안내문은 빼고 질문만
  실행  화면의 질문과 같은 거름(`pgxask.check_sql` — 그 세트의 테이블 · 그래프만) 뒤 읽기 전용 · 풀 밖 접속 · 60초. 정답 문장도 같은 거름을 거친다

LLM 이 만든 문장이 DB 세션을 끊은 전례가 있다(DPY-4011) — 그 회차만 실행 오류로 세고 접속을 버린 뒤 이어 간다. 서버는 결과를 남기지 않는다.
"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager

from app import envask as ea
from app import pgx, pgxask, select_ai
from app.nl2sql_eval import GEN_TIMEOUT_MS, MAX_ROWS, MAX_SQL_CHARS, DbWorker, run_eval

logger = logging.getLogger(__name__)

SOURCE = "EVAL"                   # AI_QUERY_LOG.source — 화면의 질문(PGX)과 가른다
MAX_QUESTIONS = 30
MAX_REPEATS = 5
MAX_CALLS = 150
SETTINGS = {"off": ("plain",), "on": ("hint",), "both": ("plain", "hint")}       # 안내문 없이 · 함께 · 둘 다

EVAL_LOCK = asyncio.Lock()
BUSY_MESSAGE = "정확도 측정이 이미 실행 중입니다."


# ── 표본 세트의 정답 문장 — 예시 질문(`pgx.Ask.examples`)마다 하나. 열은 질문이 달라고 한 것만 ──
def _wrap(set_id: str, key: str, columns: str) -> str:
    """대표 질의의 JOIN 문장에서 질문이 묻는 열만."""
    query = next(q for q in pgx.get_set(set_id).queries if q.key == key)
    return f"SELECT DISTINCT {columns}\nFROM (\n{query.sql}\n)"


_ME = f"(SELECT person_id FROM {{T}}person WHERE name = '{pgx.SNS_ME}')"

TRUTH: dict[tuple[str, str], str] = {
    ("social", "s_out"): f"""SELECT p.name FROM {{T}}follow f JOIN {{T}}person p ON p.person_id = f.dst_id
WHERE f.src_id = {_ME}""",
    ("social", "s_mutual"): """SELECT a.name AS person_a, b.name AS person_b
FROM {T}follow f1
JOIN {T}follow f2 ON f2.src_id = f1.dst_id AND f2.dst_id = f1.src_id
JOIN {T}person a ON a.person_id = f1.src_id
JOIN {T}person b ON b.person_id = f1.dst_id
WHERE a.person_id < b.person_id""",
    ("social", "s_recommend2"): f"""SELECT DISTINCT c.name
FROM {{T}}follow f1
JOIN {{T}}follow f2 ON f2.src_id = f1.dst_id
JOIN {{T}}person c ON c.person_id = f2.dst_id
WHERE f1.src_id = {_ME} AND c.person_id <> {_ME}
  AND c.person_id NOT IN (SELECT dst_id FROM {{T}}follow WHERE src_id = {_ME})""",
    ("social", "s_top"): """SELECT p.name, COUNT(*) AS followers
FROM {T}follow f JOIN {T}person p ON p.person_id = f.dst_id
GROUP BY p.person_id, p.name
ORDER BY followers DESC
FETCH FIRST 3 ROWS ONLY""",
    ("social", "s_hops"): f"""SELECT p.name
FROM {{T}}person p
WHERE p.person_id IN (
    SELECT f1.dst_id FROM {{T}}follow f1 WHERE f1.src_id = {_ME}
    UNION
    SELECT f2.dst_id FROM {{T}}follow f1 JOIN {{T}}follow f2 ON f2.src_id = f1.dst_id WHERE f1.src_id = {_ME}
    UNION
    SELECT f3.dst_id FROM {{T}}follow f1 JOIN {{T}}follow f2 ON f2.src_id = f1.dst_id JOIN {{T}}follow f3 ON f3.src_id = f2.dst_id
    WHERE f1.src_id = {_ME}
)
AND p.city <> (SELECT city FROM {{T}}person WHERE name = '{pgx.SNS_ME}')""",
    ("social", "s_colike"): """SELECT a.name AS person_a, b.name AS person_b
FROM {T}like l1
JOIN {T}like l2 ON l2.post_id = l1.post_id AND l1.person_id < l2.person_id
JOIN {T}person a ON a.person_id = l1.person_id
JOIN {T}person b ON b.person_id = l2.person_id
GROUP BY a.person_id, a.name, b.person_id, b.name
HAVING COUNT(*) >= 2""",
    ("bank", "b_out"): f"""SELECT DISTINCT b.holder
FROM {{T}}transfer t
JOIN {{T}}account a ON a.acct_id = t.src_acct
JOIN {{T}}account b ON b.acct_id = t.dst_acct
WHERE a.holder = '{pgx.BANK_SUSPECT}'""",
    ("bank", "b_cycle"): _wrap("bank", "cycle", "start_holder, hops"),
    ("bank", "b_trace"): _wrap("bank", "trace", "reached"),
    ("bank", "b_pass"): _wrap("bank", "passthrough", "via"),
    ("bank", "b_recv"): """SELECT a.holder, SUM(t.amount) AS total_amount
FROM {T}transfer t JOIN {T}account a ON a.acct_id = t.dst_acct
GROUP BY a.acct_id, a.holder
ORDER BY total_amount DESC
FETCH FIRST 3 ROWS ONLY""",
    ("bank", "b_channel"): """SELECT channel, COUNT(*) AS transfers FROM {T}transfer GROUP BY channel""",
}


def sample(gs: pgx.GraphSet, test: bool = False) -> list[dict]:
    """세트의 예시 질문 + 정답 문장 — [{key, question, sql, expect}]."""
    return [{"key": x.key, "question": x.q, "sql": pgx.fill(TRUTH[(gs.id, x.key)], gs, test), "expect": x.expect}
            for x in (gs.ask.examples if gs.ask else ()) if (gs.id, x.key) in TRUTH]


def limits() -> dict:
    return {"questions": MAX_QUESTIONS, "repeats": MAX_REPEATS, "calls": MAX_CALLS, "rows": MAX_ROWS}


def check_request(items: list[dict], hints: str, repeats: int) -> str:
    """한도 검사 — 걸리면 사유, 아니면 빈 글."""
    if hints not in SETTINGS:
        return "안내문 설정은 off · on · both 중 하나입니다."
    if not items:
        return "질문 세트가 비었습니다."
    if len(items) > MAX_QUESTIONS:
        return f"질문은 {MAX_QUESTIONS}개까지입니다: {len(items)}"
    for i, it in enumerate(items, start=1):
        q, s = str(it.get("question") or "").strip(), str(it.get("sql") or "").strip()
        if not q or not s:
            return f"질문 또는 정답 문장이 비었습니다: {i}번"
        if len(q) > ea.MAX_QUESTION or len(s) > MAX_SQL_CHARS:
            return f"질문 또는 정답 문장이 너무 깁니다: {i}번"
    if not 1 <= repeats <= MAX_REPEATS:
        return f"반복 횟수는 1~{MAX_REPEATS}입니다."
    calls = len(items) * len(SETTINGS[hints]) * repeats
    if calls > MAX_CALLS:
        return f"호출 수가 한도를 넘습니다: {calls} / {MAX_CALLS}"
    return ""


class _Run:
    """측정 한 번의 공유 상태 — 중지 여부와 실제 LLM 호출 수."""

    def __init__(self):
        self.stopped = False
        self.llm_calls = 0
        self.retried = 0


class PgxWorker(DbWorker):
    """풀 밖 접속 하나로 SQL/PGQ 를 만들고 실행한다 — 생성과 거름은 화면의 질문과 같은 것."""

    def __init__(self, gs: pgx.GraphSet, owner: str, test: bool, run: _Run):
        super().__init__()
        self.gs, self.owner, self.test, self.run = gs, owner, test, run

    @asynccontextmanager
    async def acquire(self):
        """run_select_ai 에 넘기는 풀 모양 — 이 작업자의 접속(LLM 호출이 앱의 풀을 붙잡지 않게)."""
        yield await self.connection(GEN_TIMEOUT_MS)

    async def generate(self, setting: str, question: str) -> dict:
        g = await pgxask.generate(self, self.gs, pgxask.profile_name(self.gs, self.test), question, setting == "hint", self.test,
                                  source=SOURCE, again=lambda: not self.run.stopped)
        self.run.llm_calls += g["attempts"]
        self.run.retried += g["attempts"] > 1
        r = g["result"]
        # 문장이 아니면 받은 글을 그대로 넘긴다 — run_eval 이 「생성 실패」 로 센다
        return {"sql": g["sql"] or g["text"], "error": None if g["sql"] else r.get("error"), "elapsed_ms": g["gen_ms"], "model": r.get("model")}

    async def execute(self, sql: str):
        why = pgxask.check_sql(sql, self.gs, self.owner, self.test)
        if why:
            raise pgx.PgxError(why)
        try:
            columns, rows, more = await super().execute(sql)
        except Exception as e:
            msg = ea._run_error(e)
            if "DPY-4011" in msg:
                await self.close()
                msg = f"DB 가 이 문장을 실행하는 도중 접속을 끊었습니다 — {msg}"
            raise RuntimeError(msg) from e
        # VERTEX_ID · EDGE_ID 는 객체(dict)로 온다(2026-12-25 — 안내문 없이 만든 문장에서) — 화면의 표에 보이게 글로 바꾼다
        rows = [tuple(json.dumps(v, ensure_ascii=False, default=str) if isinstance(v, (dict, list)) else v for v in r) for r in rows]
        return columns, rows, more


async def meta(pool, set_id: str, test: bool = False) -> dict:
    gs = pgxask.ask_set(set_id)
    name = pgxask.profile_name(gs, test)
    return {"set": gs.id, "limits": limits(), "sample": sample(gs, test), "profile": name,
            "ready": await pgxask._existing(pool, name) is not None}


async def run(pool, set_id: str, items: list[dict], hints: str, repeats: int, emit, test: bool = False) -> dict:
    """측정 한 번 — emit 으로 start · step 을 알리고 요약을 돌려준다. profiles[].name 은 plain · hint."""
    gs = pgxask.ask_set(set_id)
    owner = (await select_ai.get_current_schema(pool)).upper()
    state = _Run()
    try:
        out = await run_eval(items, list(SETTINGS[hints]), repeats, emit, new_worker=lambda: PgxWorker(gs, owner, test, state))
    finally:
        state.stopped = True          # 중지(취소)되면 이미 나간 호출이 실패해도 다시 묻지 않는다
    return {**out, "set": gs.id, "llm_calls": state.llm_calls, "retried": state.retried}
