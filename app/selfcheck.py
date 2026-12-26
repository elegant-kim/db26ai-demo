"""시연 전 점검 — 지금 이 DB 와 이 서버에서 각 메뉴가 돌 준비가 되어 있나 (2026-12-25). 라우터 `app/routers/selfcheck.py`.

**읽기만 한다** — 딕셔너리 뷰 · 건수 · 기존 모듈의 상태 읽기. 객체를 만들거나 지우지 않고 DML 도 없다. LLM 은 `deep` 일 때만.

- 점검 항목은 `CHECKS` 한 곳(메뉴 차례). 판정은 `judge_*` — 읽은 값을 받아 상태를 돌려주는 순수 함수.
- 항목마다 독립이다: 예외 · 제한 시간 초과는 그 항목만 「문제」.
- 도는 항목은 동시에 `SLOTS` 개까지(풀 max 5 — 화면의 다른 요청을 남긴다). 제한 시간을 넘긴 읽기는 취소하지 않는다
  (python-oracledb 의 접속이 망가진다) — 끝날 때까지 자리를 쥐고, 자리를 못 얻은 항목은 건너뛴다.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from app import (
    agent,
    database,
    di_scenario,
    di_select_ai,
    di_sync,
    duality,
    envgraph,
    live,
    llm_client,
    perf_kms,
    pgx,
    productivity,
    rdf,
    select_ai,
    sqlsafe,
    tas,
    vector_cards,
)
from app import vector_search as vs
from app.config import settings
from app.redact import redact

logger = logging.getLogger(__name__)

WEB_INDEX = Path(__file__).resolve().parent.parent / "web" / "dist" / "index.html"

OK, WARN, FAIL, SKIP = "ok", "warn", "fail", "skip"
STATUSES = (OK, WARN, FAIL, SKIP)
TIMEOUT_S = 8.0
DEEP_TIMEOUT_S = 30.0
SLOTS = 3                        # 동시에 도는 항목 수 = 풀 접속 상한
QUEUE_S = 30.0                   # 자리를 이만큼 못 얻으면 건너뛴다
FAIL_RATIO_WARN = 0.3            # 최근 24시간 Select AI 호출의 실패 비율
RECENT_CALLS = 10                # 마지막 n건이 모두 실패면 「문제」
PRIORITY_MAX_S = 20              # 시뮬레이션이 자동 롤백을 기다리는 상한(app/productivity.py 의 화면 동작)

# 라벨은 web/src/lib/menu.ts 의 메뉴 이름과 같다
GROUPS = (("common", "공통"), ("nl2sql", "NL2SQL"), ("vector", "Vector Search"), ("graph", "Graph"),
          ("duality", "Duality"), ("productivity", "생산성"), ("perf", "DB성능관리"), ("live", "라이브 데모"))


@dataclass(frozen=True)
class Result:
    status: str
    value: str
    detail: str = ""
    link: str | None = None          # None 이면 항목의 링크


@dataclass(frozen=True)
class Check:
    id: str                          # 「그룹.이름」
    label: str
    run: Callable[..., Awaitable]    # async (pool) -> Result 또는 [(id 뒷말, label, Result), …]
    link: str = ""
    db: bool = True                  # DB 가 있어야 한다
    timeout: float = TIMEOUT_S
    deep: bool = False               # LLM · 임베딩을 실제로 부른다

    @property
    def group(self) -> str:
        return self.id.split(".", 1)[0]


def _first(e: BaseException) -> str:
    text = redact(str(e)).strip()
    return text.splitlines()[0][:300] if text else type(e).__name__


def _names(names: list[str], limit: int = 5) -> str:
    more = len(names) - limit
    return ", ".join(names[:limit]) + (f" 외 {more}건" if more > 0 else "")


async def _rows(pool, sql: str, binds: dict | None = None) -> list[tuple]:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, binds or {})
            return await cur.fetchall()


async def _one(pool, sql: str, binds: dict | None = None):
    rows = await _rows(pool, sql, binds)
    return rows[0][0] if rows else None


# ── 판정(순수 함수) ─────────────────────────────────────────────────────────
def judge_invalid(names: list[str]) -> Result:
    return Result(WARN, f"{len(names)}건", _names(names)) if names else Result(OK, "0건")


def judge_leftovers(names: list[str]) -> Result:
    return Result(WARN, f"{len(names)}건", _names(names, 8)) if names else Result(OK, "0건")


def judge_sim_tables(names: list[str], running: bool) -> Result:
    if running:
        return Result(OK, "시뮬레이션 실행 중")
    return Result(WARN, f"{len(names)}건", _names(names)) if names else Result(OK, "0건")


def judge_build(mtime: float | None) -> Result:
    if mtime is None:
        return Result(FAIL, "없음", "web/dist/index.html 이 없습니다 — cd web && npm run build")
    return Result(OK, dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M 생성"))


def resolve_default(configured: str, profiles: list[tuple[str, str]]) -> str:
    """NL2SQL 의 기본 프로필 — `select_ai.resolve_profile` 과 같은 차례(.env → 선호 목록 → 켜진 첫 프로필)."""
    if configured:
        return configured
    enabled = [n for n, s in profiles if (s or "").upper() in ("", "ENABLED")]
    return next((n for n in (*select_ai.DEFAULT_PROFILE_PREFER, *enabled) if n in enabled), "")


def judge_profiles(profiles: list[tuple[str, str]], default: str) -> Result:
    if not profiles:
        return Result(FAIL, "프로필 0건", "이 스키마에 AI 프로필이 없습니다.")
    value = f"프로필 {len(profiles)}건 · 기본 {default or '없음'}"
    status = dict(profiles).get(default)
    if not default or default not in dict(profiles):
        return Result(FAIL, value, "기본 프로필이 없습니다.")
    if (status or "ENABLED").upper() != "ENABLED":
        return Result(FAIL, value, f"기본 프로필의 상태 — {status}")
    return Result(OK, value)


def judge_objects(total: int, missing: list[str]) -> Result:
    if not total:
        return Result(WARN, "0건", "기본 프로필의 object_list 가 비었습니다.")
    if missing:
        return Result(FAIL, f"{total - len(missing)}/{total}건", f"없는 객체 — {_names(missing)}")
    return Result(OK, f"{total}건")


def judge_chat_profile(name: str, status: str | None) -> Result:
    if status is None:
        return Result(FAIL, f"{name} 없음", "RAG · AWR 분석 · 라이브 데모의 LLM 호출이 쓰는 프로필입니다.")
    if (status or "ENABLED").upper() != "ENABLED":
        return Result(FAIL, f"{name} · {status}")
    return Result(OK, name)


def judge_app_tables(missing: list[str], presets: int | None) -> Result:
    if missing:
        return Result(FAIL, f"테이블 {3 - len(missing)}/3건", f"없는 테이블 — {', '.join(missing)}")
    value = f"테이블 3/3건 · 프리셋 {presets}건"
    return Result(OK, value) if presets else Result(WARN, value, "예시 질문 프리셋이 없습니다.")


def judge_calls(statuses: list[str]) -> Result:
    """statuses = 최근 24시간의 호출 상태(새것부터)."""
    total = len(statuses)
    if not total:
        return Result(SKIP, "호출 0건")
    failed = sum(1 for s in statuses if s != "SUCCEEDED")
    value = f"{total}건 · 실패 {failed}건"
    last = statuses[:RECENT_CALLS]
    if len(last) == RECENT_CALLS and all(s != "SUCCEEDED" for s in last):
        return Result(FAIL, value, f"마지막 {RECENT_CALLS}건이 모두 실패했습니다.")
    if failed / total >= FAIL_RATIO_WARN:
        return Result(WARN, value, f"실패 비율 {failed / total:.0%}")
    return Result(OK, value)


def judge_tas(ready: bool, reason: str, targets: int) -> Result:
    if ready:
        return Result(OK, f"{tas.SPACE} · 대상 {targets}개")
    return Result(WARN, "사용할 수 없음", f"{reason} — TAS 설치 · EXECUTE ON DBMS_TRUSTED_SEARCH · 검색 공간 권한 확인")


def judge_docs(docs: int, chunks: int) -> Result:
    value = f"문서 {docs}건 · 조각 {chunks}건"
    if not docs or not chunks:
        return Result(FAIL, value, "검색할 문서가 없습니다.")
    return Result(OK, value)


def judge_doc_status(processing: list[str], errors: list[str]) -> Result:
    value = f"processing {len(processing)}건 · error {len(errors)}건"
    if processing or errors:
        return Result(WARN, value, _names(errors + processing))
    return Result(OK, value)


def judge_embedding(total: int, missing: int) -> Result:
    if not total:
        return Result(SKIP, "조각 0건")
    value = f"조각 {total}건 · 임베딩 없음 {missing}건"
    if missing >= total:
        return Result(FAIL, value, "임베딩이 하나도 없습니다.")
    return Result(WARN, value, "임베딩이 없는 조각은 의미 검색에 나오지 않습니다.") if missing else Result(OK, value)


def judge_hnsw(status: str | None) -> Result:
    if status is None:
        return Result(FAIL, "없음", "VEC_CHUNK_HNSW 가 없습니다.")
    return Result(OK, status) if status == "VALID" else Result(FAIL, status, "VEC_CHUNK_HNSW 를 다시 만들어야 합니다.")


def judge_hybrid(status: str | None, pending: int) -> Result:
    if status is None:
        return Result(WARN, "없음", "Hybrid Vector Index 가 없습니다 — 하이브리드 인덱스 방식이 동작하지 않습니다.")
    value = f"{status} · 동기화 대기 {pending}건"
    if status != "VALID":
        return Result(FAIL, value)
    return Result(WARN, value, "CTX_DDL.SYNC_INDEX 가 필요합니다.") if pending else Result(OK, value)


def judge_model(source: str, model: str, loaded: list[str]) -> Result:
    if source != "database":
        return Result(SKIP, f"외부 API · {model}")
    if model.upper() in {m.upper() for m in loaded}:
        return Result(OK, model)
    return Result(FAIL, f"{model} 없음", f"DB 의 ONNX 모델 — {', '.join(loaded) or '없음'}")


def judge_dims(dims: list[int]) -> Result:
    if not dims:
        return Result(SKIP, "벡터 0건")
    if len(dims) > 1:
        return Result(FAIL, " · ".join(f"{d}차원" for d in sorted(dims)), "차원이 섞여 있습니다 — 검색이 실패합니다(ORA-51932).")
    return Result(OK, f"{dims[0]}차원")


def judge_cards(total: int, unavailable: list[str]) -> Result:
    value = f"카드 {total}건 · 문서 없음 {len(unavailable)}건"
    if not total:
        return Result(WARN, value, "시연 카드가 없습니다.")
    return Result(WARN, value, _names(unavailable, 3)) if unavailable else Result(OK, value)


def judge_pgx(exists: bool, stale: bool, nodes: int, edges: int, reason: str | None) -> Result:
    if not exists:
        return Result(FAIL, "예제 없음", reason or "")
    value = f"노드 {nodes}건 · 간선 {edges}건"
    return Result(WARN, value, reason or "코드의 시드와 건수가 다릅니다.") if stale else Result(OK, value)


def judge_ask_profiles(profiles: list[tuple[str, str | None]]) -> Result:
    """[(프로필 이름, 상태 또는 None)]"""
    if not profiles:
        return Result(SKIP, "질문이 있는 예제 0건")
    bad = [n for n, s in profiles if s is None or (s or "ENABLED").upper() != "ENABLED"]
    value = f"{len(profiles) - len(bad)}/{len(profiles)}건"
    return Result(WARN, value, f"없거나 꺼진 프로필 — {', '.join(bad)}") if bad else Result(OK, value)


def judge_env_graph(exists: bool, reason: str | None) -> Result:
    return Result(OK, "ENV_GRAPH 있음") if exists else Result(FAIL, "ENV_GRAPH 없음", reason or "")


def judge_triples(network: bool, graph: bool, triples: int, expected: int) -> Result:
    if not network:
        return Result(FAIL, "네트워크 없음")
    if not graph:
        return Result(FAIL, "기본 예제 없음")
    value = f"{triples}건"
    return Result(OK, value) if triples == expected else Result(WARN, value, f"코드의 기본 예제는 {expected}건입니다.")


def judge_inferred(items: list[dict]) -> Result:
    if not items:
        return Result(FAIL, "추론 그래프 없음")
    value = " · ".join(f"{i['rulebase']} {i['status'] or '없음'}" for i in items)
    return Result(OK, value) if all(i["exists"] and i["status"] == "VALID" for i in items) else Result(FAIL, value)


def judge_java(java: str | None) -> Result:
    if java is None:
        return Result(SKIP, "상태 확인 불가")
    return Result(OK, "Java VALID") if java == "VALID" else Result(FAIL, f"Java {java}", "SPARQL 이 실행되지 않습니다.")


def judge_views(expected: list[str], found: list[str], invalid: list[str] | None = None) -> Result:
    missing = [v for v in expected if v not in found]
    value = f"{len(expected) - len(missing)}/{len(expected)}건"
    if missing:
        return Result(FAIL, value, f"없는 뷰 — {', '.join(missing)}")
    if invalid:
        return Result(WARN, f"{value} · INVALID {len(invalid)}건", f"다음 조회 때 다시 컴파일됩니다 — {', '.join(invalid)}")
    return Result(OK, value)


def judge_demo_rows(rows: dict[str, int | None]) -> Result:
    """{테이블: 행 수 또는 None(테이블 없음)}"""
    value = " · ".join(f"{t} {'없음' if n is None else f'{n}건'}" for t, n in rows.items())
    if any(n is None for n in rows.values()):
        return Result(FAIL, value)
    return Result(WARN, value, "데모 데이터가 비었습니다.") if any(n == 0 for n in rows.values()) else Result(OK, value)


def judge_priority(target: int | None) -> Result:
    if target is None:
        return Result(WARN, "미설정", "자동 롤백이 일어나지 않습니다.")
    value = f"{target}초"
    return Result(OK, value) if target <= PRIORITY_MAX_S else Result(WARN, value, f"{PRIORITY_MAX_S}초보다 길어 자동 롤백을 기다리지 않습니다.")


def judge_env_real(configured: bool, available: bool, note: str, collected: str | None) -> Result:
    if not configured:
        return Result(SKIP, "꺼짐(ENV_SCHEMA 미설정)")
    if not available:
        return Result(FAIL, "사용 불가", note)
    if not collected:
        return Result(WARN, "수집 0회")
    return Result(OK, f"마지막 수집 {collected}")


def judge_kms(configured: bool, connected: bool) -> Result:
    if not configured:
        return Result(OK, "미설정")
    return Result(OK, "연결") if connected else Result(WARN, "연결 안 됨", "KMS_DIR 아래에 library/library.json 이 없습니다.")


def judge_graph_state(state: dict) -> Result:
    """`di_sync.graph_state` 의 결과."""
    status, note = state["graph_status"], state.get("note") or ""
    if status == "READY":
        if not state.get("ready"):
            return Result(FAIL, "READY · 그래프 불완전", "그래프 · 추론 · 묶음 가운데 없는 것이 있습니다.")
        if not state.get("onto_current"):
            return Result(WARN, "READY · 어휘 버전 다름", "코드의 온톨로지와 버전이 다릅니다.")
        return Result(OK, "READY")
    if status == "FAILED":
        return Result(FAIL, status, note)
    detail = {"STALE": "테이블이 그래프를 만든 뒤에 바뀌었습니다.", "NONE": "그래프를 만들지 않았습니다.",
              "BUILDING": "만드는 중입니다."}.get(status, note)
    return Result(WARN, status, detail)


def judge_linked(docs: int, linked: int) -> Result:
    """docs = 문서 세트의 문서(코드 기준) 수, linked = ② 의 문서와 연결된 수."""
    value = f"{linked}/{docs}건"
    if not docs:
        return Result(WARN, value, "문서 세트에 내규가 없습니다.")
    return Result(OK, value) if linked else Result(WARN, value, "벡터 방식 비교에 쓸 문서가 연결되지 않았습니다.")


def judge_rule_profile(name: str, got: dict | None, terms: int) -> Result:
    """규정 문서용 Select AI 프로필 — 없으면 (자연어)질의의 Select AI 가 실행되지 않는다."""
    if got is None:
        return Result(WARN, "없음", f"{name} — scripts/di_select_ai.py 로 등록합니다.")
    value = f"테이블 {len(got['tables'])}개 · 업무 용어 {terms}건"
    if not got["source"] or not terms:
        return Result(WARN, value, "업무 용어(Semantic Context)가 등록되어 있지 않습니다.")
    return Result(OK, value)


def judge_scenario(questions: int, truth: bool) -> Result:
    value = f"예시 질문 {questions}건 · 정답표 {'있음' if truth else '없음'}"
    return Result(OK, value) if questions and truth else Result(WARN, value)


def judge_team(teams: list[str], name: str) -> Result:
    return Result(OK, name) if name in teams else Result(WARN, f"{name} 없음", "샘플 팀을 생성해야 실행할 수 있습니다.")


# ── 읽기 ────────────────────────────────────────────────────────────────────
# 빼는 것 둘 — Oracle 이 내부에서 만든 TYPE(ST0…=), 가리키는 객체가 있는 동의어(쓰는 순간 다시 컴파일된다)
INVALID_SQL = """SELECT o.object_type || ' ' || o.object_name FROM user_objects o
WHERE o.status = 'INVALID'
  AND NOT (o.object_type = 'TYPE' AND o.object_name LIKE 'ST0%=')
  AND NOT (o.object_type = 'SYNONYM' AND EXISTS (SELECT 1 FROM user_synonyms s JOIN all_objects t ON t.owner = s.table_owner AND t.object_name = s.table_name
                                                 WHERE s.synonym_name = o.object_name))
ORDER BY 1"""


async def _invalid(pool) -> Result:
    rows = await _rows(pool, INVALID_SQL)
    return judge_invalid([r[0] for r in rows])


LEFTOVER_SQL = """SELECT '테이블 ' || table_name FROM user_tables WHERE table_name LIKE 'PYTEST%'
UNION ALL SELECT '그래프 ' || graph_name FROM user_property_graphs WHERE graph_name LIKE 'PYTEST%'
UNION ALL SELECT '프로필 ' || profile_name FROM user_cloud_ai_profiles WHERE profile_name LIKE 'PYTEST%'"""


async def _leftovers(pool) -> Result:
    return judge_leftovers([r[0] for r in await _rows(pool, LEFTOVER_SQL)])


async def _sim_tables(pool) -> Result:
    rows = await _rows(pool, "SELECT table_name FROM user_tables WHERE table_name LIKE 'DEMO\\_LOCKFREE\\_%' ESCAPE '\\' "
                             "OR table_name LIKE 'DEMO\\_PRIORITY\\_%' ESCAPE '\\' ORDER BY 1")
    return judge_sim_tables([r[0] for r in rows], productivity.busy())


async def _build(pool) -> Result:
    return judge_build(WEB_INDEX.stat().st_mtime if WEB_INDEX.is_file() else None)


async def _profile_list(pool) -> tuple[list[tuple[str, str]], str]:
    profiles = [(p["profile_name"], p["status"]) for p in await select_ai.list_profiles(pool)]
    return profiles, resolve_default(settings.SELECT_AI_PROFILE, profiles)


async def _profiles(pool) -> Result:
    return judge_profiles(*await _profile_list(pool))


def parse_object_list(value: str | None) -> list[tuple[str, str]]:
    """프로필 속성 object_list → [(owner, name)] — 이름 없이 스키마만 적은 항목은 뺀다."""
    try:
        items = json.loads(value or "[]")
    except ValueError:
        return []
    items = [items] if isinstance(items, dict) else items
    return [(str(o.get("owner", "")).strip('"').upper(), str(o["name"]).strip('"').upper())
            for o in items if isinstance(o, dict) and o.get("name")]


async def _objects(pool) -> Result:
    _, default = await _profile_list(pool)
    if not default:
        return Result(SKIP, "기본 프로필 없음")
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT attribute_value FROM user_cloud_ai_profile_attributes WHERE profile_name = :p AND attribute_name = 'object_list'",
                              {"p": default})
            row = await cur.fetchone()
            objects = parse_object_list(await select_ai._lob_to_str(row[0]) if row else None)
            missing = []
            for owner, name in objects:
                await cur.execute("SELECT COUNT(*) FROM all_objects WHERE object_name = :n AND owner = NVL(:o, SYS_CONTEXT('USERENV','CURRENT_SCHEMA')) "
                                  "AND object_type IN ('TABLE','VIEW','MATERIALIZED VIEW','SYNONYM','PROPERTY GRAPH')", {"n": name, "o": owner or None})
                if not (await cur.fetchone())[0]:
                    missing.append(f"{owner}.{name}" if owner else name)
    return judge_objects(len(objects), missing)


async def _profile_status(pool, name: str) -> str | None:
    rows = await _rows(pool, "SELECT NVL(status, 'ENABLED') FROM user_cloud_ai_profiles WHERE profile_name = :p", {"p": name})
    return rows[0][0] if rows else None


async def _chat_profile(pool) -> Result:
    return judge_chat_profile(settings.OCI_CHAT_PROFILE, await _profile_status(pool, settings.OCI_CHAT_PROFILE))


APP_TABLES = ("APP_AI_LOG", "APP_AI_FEEDBACK", "APP_AI_PRESET")


async def _app_tables(pool) -> Result:
    have = {r[0] for r in await _rows(pool, "SELECT table_name FROM user_tables WHERE table_name IN (:a, :b, :c)",
                                      dict(zip("abc", APP_TABLES, strict=True)))}
    presets = await _one(pool, "SELECT COUNT(*) FROM app_ai_preset") if "APP_AI_PRESET" in have else None
    return judge_app_tables([t for t in APP_TABLES if t not in have], presets)


async def _calls(pool) -> Result:
    rows = await _rows(pool, "SELECT status FROM app_ai_log WHERE started_at >= SYS_EXTRACT_UTC(SYSTIMESTAMP) - INTERVAL '1' DAY ORDER BY id DESC")
    return judge_calls([r[0] for r in rows])


async def _tas(pool) -> Result:
    state = await tas.status(pool)
    return judge_tas(state["ready"], state["reason"], len(tas.TARGETS))


async def _docs(pool) -> Result:
    [(docs, chunks)] = await _rows(pool, "SELECT (SELECT COUNT(*) FROM vec_doc), (SELECT COUNT(*) FROM vec_chunk) FROM dual")
    return judge_docs(docs, chunks)


async def _doc_status(pool) -> Result:
    rows = await _rows(pool, "SELECT status, filename FROM vec_doc WHERE status IN ('processing', 'error') ORDER BY doc_id")
    return judge_doc_status([f for s, f in rows if s == "processing"], [f for s, f in rows if s == "error"])


async def _embedding(pool) -> Result:
    [(total, done)] = await _rows(pool, "SELECT COUNT(*), COUNT(CASE WHEN embedding IS NOT NULL THEN 1 END) FROM vec_chunk")
    return judge_embedding(total, total - done)


async def _index_status(pool, name: str) -> str | None:
    rows = await _rows(pool, "SELECT status FROM user_indexes WHERE index_name = :n", {"n": name})
    return rows[0][0] if rows else None


async def _hnsw(pool) -> Result:
    return judge_hnsw(await _index_status(pool, "VEC_CHUNK_HNSW"))


async def _hybrid(pool) -> Result:
    status = await _index_status(pool, vs.HYBRID_INDEX)
    pending = await _one(pool, "SELECT COUNT(*) FROM ctx_user_pending WHERE pnd_index_name = :n", {"n": vs.HYBRID_INDEX}) if status else 0
    return judge_hybrid(status, pending or 0)


async def _model(pool) -> Result:
    loaded = [r[0] for r in await _rows(pool, "SELECT model_name FROM user_mining_models WHERE algorithm = 'ONNX' ORDER BY 1")]
    return judge_model(settings.EMBEDDING_SOURCE, settings.EMBEDDING_MODEL, loaded)


async def _dims(pool) -> Result:
    rows = await _rows(pool, "SELECT DISTINCT VECTOR_DIMS(embedding) FROM vec_chunk WHERE embedding IS NOT NULL")
    return judge_dims([int(r[0]) for r in rows])


async def _cards(pool) -> Result:
    try:
        cards = await vector_cards.list_cards(pool)
    except Exception as e:
        if not vector_cards.is_missing_table(e):
            raise
        return Result(WARN, "테이블 없음", "VEC_DEMO_CARD — sql/setup/61_vector_demo_cards.sql")
    return judge_cards(len(cards), [c["title"] for c in cards if not c["available"]])


async def _pgx(pool) -> list:
    sets = (await pgx.meta(pool))["sets"]
    return [(s["id"], f"Property Graph 예제 — {s['label']}",
             Result(**{**vars(judge_pgx(s["exists"], s["stale"], s["counts"]["nodes"], s["counts"]["edges"], s["reason"])),
                       # 숨긴 세트(대학 수강)는 Graph › 공통 전용이라 Property Graph 의 고르기에 없다
                       "link": "/graph?sub=common&part=why" if s["hidden"] else f"/graph?sub=pg&data={s['id']}&part=define"}))
            for s in sets]


async def _pgx_ask(pool) -> Result:
    try:
        from app import pgxask
    except Exception as e:                                       # 모듈을 읽지 못해도 나머지 점검은 돈다
        logger.warning("[selfcheck] pgxask 를 읽지 못했다: %s", _first(e))
        return Result(SKIP, "확인 불가", _first(e))
    found = []
    for gs in pgx.SETS.values():
        if gs.ask is None:
            continue
        for p in (await pgxask.meta(pool, gs.id))["profiles"]:
            found.append((p["name"], p["status"] if p["exists"] else None))
    return judge_ask_profiles(found)


async def _env_graph(pool) -> Result:
    d = await envgraph.graph_definition(pool, "sample")
    return judge_env_graph(d["exists"], d["reason"])


async def _rdf(pool) -> list:
    m = await rdf.meta(pool, "sample")
    return [("triples", "RDF 기본 예제 트리플", judge_triples(m["network"], m["graph"], m["triples"], m["sample_triples"])),
            ("inferred", "RDF 추론 그래프", judge_inferred(m["inferred"])),
            ("java", "SPARQL 실행(Java)", judge_java(m["java"]))]


async def _views(pool) -> Result:
    found = [v["name"] for v in (await duality.list_duality_views(pool))["views"]]
    invalid = [r[0] for r in await _rows(pool, "SELECT object_name FROM user_objects WHERE object_type = 'VIEW' AND status = 'INVALID' ORDER BY 1")]
    return judge_views(list(duality.DUALITY_VIEW_DDLS), found, [v for v in invalid if v in duality.DUALITY_VIEW_DDLS])


async def _demo_rows(pool) -> Result:
    names = (duality.ORDERS_TABLE, duality.ITEMS_TABLE)
    have = {r[0] for r in await _rows(pool, "SELECT table_name FROM user_tables WHERE table_name IN (:a, :b)", dict(zip("ab", names, strict=True)))}
    rows = {n: (await _one(pool, f"SELECT COUNT(*) FROM {sqlsafe.ident(n)}") if n in have else None) for n in names}
    return judge_demo_rows(rows)


async def _priority(pool) -> Result:
    rows = await _rows(pool, productivity._PARAM_SQL)
    return judge_priority(productivity.wait_target({"rows": [{"NAME": r[0], "VALUE": r[1]} for r in rows]}))


async def _env_real(pool) -> Result:
    real = next(s for s in (await envgraph.meta(pool))["sources"] if s["id"] == "real")
    collected = None
    if real["configured"] and real["available"]:
        at = await _one(pool, f"SELECT TO_CHAR(MAX(collected_at) AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD HH24:MI') FROM {envgraph.prefix('real')}env_run")
        collected = f"{at} KST" if at else None
    return judge_env_real(real["configured"], real["available"], real["note"], collected)


async def _kms(pool) -> Result:
    return judge_kms(bool(settings.KMS_DIR.strip()), bool(settings.KMS_DIR.strip()) and perf_kms.kms_dir() is not None)


async def _upload(pool) -> Result:
    return Result(OK, "on" if settings.PERF_UPLOAD.strip().lower() == "on" else "off")


async def _demos(pool) -> Result:
    try:
        demos = await live.list_demos(pool)
    except Exception as e:
        if not live.is_missing_table(e):
            raise
        return Result(WARN, "기본 목록", "APP_DEMO 테이블이 없습니다.")
    if not demos:
        return Result(WARN, "0건", "메뉴는 기본 목록을 보입니다.")
    return Result(OK, f"{len(demos)}건")


async def _impact_demos(pool) -> list[dict]:
    try:
        demos = await live.list_demos(pool)
    except Exception as e:
        if not live.is_missing_table(e):
            raise
        demos = live.DEFAULT_DEMOS
    return [d for d in demos if d["kind"] == "docimpact" and d["space"]]


async def _per_demo(pool, read, sub: str, missing: str = SKIP) -> list:
    """문서 변경 영향도 분석 데모마다 read(conn, 문서 세트) 를 돌린다 — 하나가 실패해도 나머지는 남는다."""
    out = []
    demos = await _impact_demos(pool)
    async with pool.acquire() as conn:
        for d in demos:
            try:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT COUNT(*) FROM dia_space WHERE space_key = :s", {"s": d["space"]})
                    found = (await cur.fetchone())[0]
                result = await read(conn, d["space"]) if found else Result(missing, "문서 세트 없음", f"문서를 넣지 않은 데모입니다 — 문서 세트 {d['space']}")
            except Exception as e:
                logger.warning("[selfcheck] 데모 %s 확인 실패: %s", d["key"], _first(e))
                result = Result(WARN, "확인 실패", _first(e))
            out.append((d["key"], d["label"], Result(result.status, result.value, result.detail, f"/live?demo={d['key']}&sub={sub}")))
    return out


async def _demo_graphs(pool) -> list:
    async def read(conn, space):
        return judge_graph_state(await di_sync.graph_state(conn, space))
    return [(k, f"그래프 — {label}", r) for k, label, r in await _per_demo(pool, read, "docs", WARN)]


async def _demo_linked(pool) -> list:
    async def read(conn, space):
        async with conn.cursor() as cur:
            await cur.execute("SELECT COUNT(DISTINCT doc_code), COUNT(DISTINCT CASE WHEN vec_doc_id IS NOT NULL THEN doc_code END) "
                              "FROM dia_doc d WHERE space_key = :s AND EXISTS (SELECT 1 FROM dia_space p WHERE p.space_key = d.space_key)", {"s": space})
            docs, linked = await cur.fetchone()
        return judge_linked(docs, linked)
    return [(k, f"② 연결 내규 — {label}", r) for k, label, r in await _per_demo(pool, read, "compare")]


async def _demo_scenario(pool) -> list:
    async def read(conn, space):
        return judge_scenario(len(await di_scenario.questions(conn, space)), await di_scenario.truth(conn, space) is not None)
    return [(k, f"예시 질문 · 정답표 — {label}", r) for k, label, r in await _per_demo(pool, read, "compare")]


async def _demo_select_ai(pool) -> list:
    async def read(conn, space):
        got = await di_select_ai.registered(conn, space)
        return judge_rule_profile(di_select_ai.profile_name(space), got, len(await di_select_ai.terms(conn, space, "점검")) if got else 0)
    return [(k, f"Select AI 프로필 — {label}", r) for k, label, r in await _per_demo(pool, read, "compare")]


async def _team(pool) -> Result:
    teams = [t["name"] for t in (await agent.list_definitions(pool))["teams"]]
    return judge_team(teams, agent.DEMO["team"])


# ── LLM · 임베딩 호출(deep) — 접속은 풀 밖. APP_AI_LOG 에 남기지 않는다 ────
async def _generate(profile: str, prompt: str, action: str) -> str:
    conn = await database.connect_standalone(call_timeout_ms=int((DEEP_TIMEOUT_S - 2) * 1000))
    try:
        async with conn.cursor() as cur:
            await cur.execute("SELECT DBMS_CLOUD_AI.GENERATE(prompt => :p, profile_name => :n, action => :a) FROM dual",
                              {"p": prompt, "n": profile, "a": action})
            row = await cur.fetchone()
            return str(await select_ai._lob_to_str(row[0]) or "") if row else ""
    finally:
        await conn.close()


def _answer(text: str, name: str) -> Result:
    text = " ".join(llm_client.mended(text).split())
    return Result(OK, f"{name} · 응답 {len(text)}자") if text else Result(FAIL, f"{name} · 빈 응답")


async def _llm_chat(pool) -> Result:
    return _answer(await _generate(settings.OCI_CHAT_PROFILE, "1+1 의 값을 숫자 하나로만 답하시오.", "chat"), settings.OCI_CHAT_PROFILE)


async def _llm_showsql(pool) -> Result:
    _, default = await _profile_list(pool)
    if not default:
        return Result(SKIP, "기본 프로필 없음")
    text = await _generate(default, "How many rows are in the first table?", "showsql")
    result = _answer(text, default)
    if result.status == OK and "SELECT" not in text.upper():
        return Result(WARN, result.value, f"SQL 이 아닌 응답 — {' '.join(text.split())[:200]}")
    return result


async def _embed_once(pool) -> Result:
    if settings.EMBEDDING_SOURCE != "database":
        dims = len(await vs.get_embedding(pool, "점검"))
    else:
        model = sqlsafe.ident(settings.EMBEDDING_MODEL, "모델 이름")
        dims = await _one(pool, f"SELECT VECTOR_DIMS(VECTOR_EMBEDDING({model} USING :q AS data)) FROM dual", {"q": "점검"})
    return Result(OK, f"{dims}차원") if dims else Result(FAIL, "벡터 없음")


async def _connection(pool) -> Result:
    [(banner, schema)] = await _rows(pool, "SELECT (SELECT banner_full FROM v$version WHERE ROWNUM = 1), SYS_CONTEXT('USERENV','CURRENT_SCHEMA') FROM dual")
    version = str(banner or "").splitlines()
    return Result(OK, f"{version[-1].replace('Version ', '') if version else '버전 미확인'} · 스키마 {schema}")


async def _warming(pool) -> Result:
    if database.is_warming():
        return Result(WARN, "예열 중", "DB 항목은 예열이 끝난 뒤 다시 점검합니다.")
    return Result(OK, "예열 중 아님")


CHECKS: tuple[Check, ...] = (
    Check("common.db", "DB 연결", _connection),
    Check("common.warm", "커넥션 풀 예열", _warming, db=False),
    Check("common.build", "프론트 빌드", _build, db=False),
    Check("common.invalid", "INVALID 객체", _invalid),
    Check("common.pytest", "테스트가 남긴 객체", _leftovers),
    Check("common.simtables", "시뮬레이션이 남긴 테이블", _sim_tables, "/productivity?sub=lockfree"),
    Check("common.llm", "LLM 호출 — chat", _llm_chat, "/manual?sub=check", timeout=DEEP_TIMEOUT_S, deep=True),
    Check("nl2sql.profiles", "AI 프로필", _profiles, "/nl2sql?sub=env"),
    Check("nl2sql.objects", "기본 프로필의 테이블", _objects, "/nl2sql?sub=schema"),
    Check("nl2sql.chat", "chat 프로필", _chat_profile, "/nl2sql?sub=env"),
    Check("nl2sql.tables", "이력 · 피드백 · 프리셋 테이블", _app_tables, "/nl2sql?sub=ask"),
    Check("nl2sql.calls", "최근 24시간 호출", _calls, "/nl2sql?sub=history"),
    Check("nl2sql.tas", "Trusted Answer Search", _tas, "/nl2sql?sub=tas"),
    Check("nl2sql.llm", "LLM 호출 — showsql", _llm_showsql, "/nl2sql?sub=ask", timeout=DEEP_TIMEOUT_S, deep=True),
    Check("vector.docs", "문서 · 조각", _docs, "/vector?sub=load"),
    Check("vector.status", "문서 상태", _doc_status, "/vector?sub=load"),
    Check("vector.embedding", "조각의 임베딩", _embedding, "/vector?sub=load"),
    Check("vector.hnsw", "HNSW 인덱스", _hnsw, "/vector?sub=internals"),
    Check("vector.hybrid", "Hybrid Vector Index", _hybrid, "/vector?sub=env"),
    Check("vector.model", "임베딩 모델", _model, "/vector?sub=internals"),
    Check("vector.dims", "벡터 차원", _dims, "/vector?sub=internals"),
    Check("vector.cards", "시연 카드", _cards, "/vector?sub=search"),
    Check("vector.llm", "임베딩 호출", _embed_once, "/vector?sub=internals", timeout=DEEP_TIMEOUT_S, deep=True),
    Check("graph.pgx", "Property Graph 예제", _pgx, "/graph?sub=pg&data=social&part=define"),
    Check("graph.ask", "예제의 질문용 프로필", _pgx_ask, "/graph?sub=pg&data=social&part=ask"),
    Check("graph.env", "OCI 환경 샘플 그래프", _env_graph, "/graph?sub=pg&data=oci&part=define"),
    Check("graph.rdf", "RDF", _rdf, "/graph?sub=rdf&part=define"),
    Check("duality.views", "Duality View", _views, "/duality?sub=views"),
    Check("duality.rows", "데모 테이블", _demo_rows, "/duality?sub=views"),
    Check("productivity.priority", "PRIORITY_TXNS_HIGH_WAIT_TARGET", _priority, "/productivity?sub=priority"),
    Check("productivity.env", "OCI 실제 환경", _env_real, "/productivity?sub=oci&part=status"),
    Check("perf.kms", "참고-KMS 폴더", _kms, "/perf?sub=kms", db=False),
    Check("perf.upload", "자료 올리기(PERF_UPLOAD)", _upload, "/perf?sub=analyze", db=False),
    Check("live.demos", "데모 목록", _demos, "/live"),
    Check("live.graph", "문서 세트의 그래프", _demo_graphs, "/live"),
    Check("live.linked", "② 연결 내규", _demo_linked, "/live"),
    Check("live.scenario", "예시 질문 · 정답표", _demo_scenario, "/live"),
    Check("live.select_ai", "Select AI 프로필", _demo_select_ai, "/live"),
    Check("live.team", "AI Agent 샘플 팀", _team, "/live?demo=agent&sub=define"),
)


# ── 실행 ────────────────────────────────────────────────────────────────────
def _item(check: Check, result: Result, ms: int, sub: str = "", label: str = "") -> dict:
    return {"id": f"{check.id}.{sub}" if sub else check.id, "label": label or check.label, "status": result.status, "value": result.value,
            "detail": result.detail, "link": check.link if result.link is None else result.link, "elapsed_ms": ms}


_pending: set[asyncio.Task] = set()          # 제한 시간을 넘긴 읽기 — 끝날 때까지 붙들어 둔다


async def run_check(check: Check, pool, slots: asyncio.Semaphore, queue_s: float = QUEUE_S) -> list[dict]:
    """항목 하나 — 예외 · 제한 시간 초과는 이 항목의 결과가 된다."""
    try:
        await asyncio.wait_for(slots.acquire(), queue_s)
    except TimeoutError:
        return [_item(check, Result(SKIP, "실행 안 함", "앞 항목이 끝나지 않았습니다."), 0)]
    t0 = time.perf_counter()

    def done(t: asyncio.Task) -> None:
        slots.release()
        _pending.discard(t)
        if not t.cancelled() and t.exception():
            logger.warning("[selfcheck] %s 확인 실패: %s", check.id, _first(t.exception()))

    task = asyncio.ensure_future(check.run(pool))
    _pending.add(task)
    task.add_done_callback(done)
    finished, _ = await asyncio.wait({task}, timeout=check.timeout)
    ms = int((time.perf_counter() - t0) * 1000)
    if not finished:
        logger.warning("[selfcheck] %s 제한 시간 초과(%s초)", check.id, check.timeout)
        return [_item(check, Result(FAIL, "제한 시간 초과", f"{check.timeout:g}초 안에 답이 없습니다."), ms)]
    if task.exception():
        return [_item(check, Result(FAIL, "확인 실패", _first(task.exception())), ms)]
    out = task.result()
    if isinstance(out, Result):
        return [_item(check, out, ms)]
    return [_item(check, r, ms, sub, label) for sub, label, r in out]


def assemble(items: list[dict]) -> tuple[list[dict], dict]:
    groups = [{"id": gid, "label": label, "items": [i for i in items if i["id"].split(".", 1)[0] == gid]} for gid, label in GROUPS]
    return groups, {s: sum(1 for i in items if i["status"] == s) for s in STATUSES}


async def _run(deep: bool, checks: tuple[Check, ...]) -> dict:
    t0 = time.perf_counter()
    connected = await database.check_connection()
    pool = await database.get_pool() if connected else None
    warming = database.is_warming()
    slots = asyncio.Semaphore(SLOTS)

    async def one(check: Check) -> list[dict]:
        if check.db and pool is None:
            if check.id == "common.db":
                return [_item(check, Result(FAIL, "연결 안 됨", "DB 확인이 실패했거나 답이 없습니다 — db26ai.log"), int((time.perf_counter() - t0) * 1000))]
            return [_item(check, Result(SKIP, "DB 연결 안 됨"), 0)]
        if check.db and warming and check.id != "common.db":
            return [_item(check, Result(SKIP, "커넥션 풀 예열 중"), 0)]
        if check.id == "common.db" and warming:           # 예열이 커넥션을 다 쥐고 있다 — 조회 없이 연결로 본다
            return [_item(check, Result(OK, "연결 · 커넥션 풀 예열 중"), 0)]
        return await run_check(check, pool, slots)

    results = await asyncio.gather(*[one(c) for c in checks if deep or not c.deep])
    groups, summary = assemble([i for r in results for i in r])
    return {"success": True, "deep": deep, "checked_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "elapsed_ms": int((time.perf_counter() - t0) * 1000), "summary": summary, "groups": groups}


_running: dict[bool, asyncio.Task] = {}


async def run(deep: bool = False) -> dict:
    """점검 한 번. 같은 점검이 도는 중이면 그 결과를 함께 받는다."""
    task = _running.get(deep)
    if task is None or task.done():
        task = _running[deep] = asyncio.ensure_future(_run(deep, CHECKS))
    return await asyncio.shield(task)
