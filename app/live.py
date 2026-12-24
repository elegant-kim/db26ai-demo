"""⑦ 라이브 데모 — 메뉴에서 고르는 데모 목록(LIVE_DEMO) (2026-12-17, 설계 `docs/design/09` 3절).

상단 「라이브 데모」 를 누르면 이 목록이 펼쳐지고, 고른 항목의 `kind` 가 어느 화면을 열지 정한다:
`docimpact` = 문서 변경 영향도 분석(영향도 분석 · 처리방식 비교 · 문서), `agent` = Select AI Agent(정의 · 실행 · Agent History).
`docimpact` 는 문서 세트(`space_key` → `DI_SPACE`)마다 한 줄이다 — 같은 화면을 다른 문서로 연다.

**목록의 이름은 DB 에 둔다** — 저장소가 공개라 시연 대상의 이름을 코드 · 화면 문구 · 주소에 적지 않는다.
시드(`sql/setup/62_live_demo.sql`)에는 중립 이름만 있고, 주소에는 `demo_key`(중립 키)만 실린다.
표가 없거나 DB 에 닿지 않아도 메뉴는 돌아야 하므로 그때는 아래 기본 목록을 준다.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

KINDS = ("docimpact", "agent")

# 표가 없는 DB · DB 에 닿지 않는 곳에서 쓰는 기본 목록. 시드(62번)와 같은 세 줄이다
DEFAULT_DEMOS = [
    {"key": "docimpact", "label": "문서 변경 영향도 분석", "kind": "docimpact", "space": "default",
     "note": "외부 규정 개정에 따른 내규 영향도 분석", "sort_order": 10},
    {"key": "docimpact_own", "label": "샘플 자산운용사", "kind": "docimpact", "space": "own",
     "note": "외부 규정 개정에 따른 내규 영향도 분석 — 가상 내규", "sort_order": 20},
    {"key": "agent", "label": "AI Agent", "kind": "agent", "space": None,
     "note": "Select AI Agent — 툴 · 에이전트 · 팀 · RUN_TEAM", "sort_order": 90},
]

LIST_SQL = """SELECT demo_key, label, kind, space_key, note, sort_order
FROM live_demo WHERE hidden = 0 ORDER BY sort_order, demo_key"""


GRAPH_SQL = "SELECT space_key, graph_status FROM di_space WHERE graph_status <> 'NONE'"


def is_missing_table(e: Exception) -> bool:
    return "ORA-00942" in str(e)


def to_demo(row: tuple) -> dict:
    key, label, kind, space, note, so = row
    return {"key": key, "label": label, "kind": kind, "space": space, "note": note, "sort_order": int(so or 0)}


async def list_demos(pool) -> list[dict]:
    """숨기지 않은 데모 — 모르는 kind 는 뺀다(화면이 그릴 수 없다). graph = 그 문서 세트의 RDF 그래프 상태(없으면 빈 글 — Graph › RDF 의 데이터 목록이 쓴다)."""
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(LIST_SQL)
            rows = [to_demo(r) for r in await cur.fetchall()]
            try:
                await cur.execute(GRAPH_SQL)
                graphs = dict(await cur.fetchall())
            except Exception as e:                          # 문서 세트의 테이블이 없는 DB 에서도 목록은 돈다
                if not is_missing_table(e):
                    raise
                graphs = {}
    unknown = [d["key"] for d in rows if d["kind"] not in KINDS]
    if unknown:
        logger.warning("[live] 모르는 kind 의 데모를 뺐다: %s", ", ".join(unknown))
    return [{**d, "graph": graphs.get(d["space"], "")} for d in rows if d["kind"] in KINDS]
