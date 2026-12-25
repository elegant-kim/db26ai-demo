"""문서 변경 영향도 분석 — 테이블(`DIA_*`)의 문서 세트를 RDF 그래프에 반영한다. 설계 `docs/design/10` 6.3.

  sync_space    테이블을 읽어(`di_store.read_snapshot`) 층별 트리플로 바꾸고(`di_mapping.to_facts`) 그래프를 거기에 맞춘 뒤(`di_graph.sync`), 추론까지 끝난
                그래프에서 한 단계 관계를 읽어 테이블(DIA_EDGE)에 둔다. 개정판을 올린 뒤에도, LLM 이 관계를 더한 뒤에도 부르는 것은 이것 하나다 —
                무엇이 달라졌는지는 그래프와 비교해서 안다
  drop_graph    그래프를 지운다(테이블은 그대로)
  graph_state   테이블이 아는 상태와 그래프의 실제 상태를 함께 읽는다

상태(DIA_SPACE.graph_status): NONE → BUILDING → READY. 테이블을 고치면 STALE(그래프가 옛 것이다), 만들다 실패하면 FAILED 와 까닭.
  · 한 문서 세트를 동시에 둘이 만들지 않는다 — 시작할 때 BUILDING 을 적고, 이미 BUILDING 이면 거부한다. 만들던 프로세스가 죽으면 BUILDING 이 남는데,
    `STALE_AFTER_S` 가 지났거나 force 를 주면 이어받는다. 이어받아도 되는 까닭: 동기화는 그래프에 지금 든 것과 비교해서 남은 일만 한다.
  · 끝낼 때 테이블을 다시 읽어 시작할 때와 같은지 본다. 만드는 사이에 바뀌었으면 READY 가 아니라 STALE 이다.
"""
from __future__ import annotations

import logging
import time

from app import di_graph as G
from app import di_mapping as M
from app import di_onto as O
from app import di_store as T
from app.database import connect_standalone
from app.rdf import _first

logger = logging.getLogger(__name__)

STALE_AFTER_S = G.BUILD_TIMEOUT_MS // 1000 + 600        # 만들기의 제한 시간보다 길게 — 이보다 오래된 BUILDING 은 끊긴 것이다
CALL_TIMEOUT_MS = 120_000


class SyncError(Exception):
    """화면에 그대로 보여 줄 오류."""


def space_of(row: T.GraphRow) -> G.Space:
    return G.Space(row.key, row.prefix, row.label, test=row.prefix.startswith("PYTEST_"))


async def sync_space(key: str, *, base: dict[str, str] | None = None, upto: dict[str, str] | None = None, rebuild: bool = False, force: bool = False,
                     on_step=None) -> dict:
    """문서 세트를 그래프에 반영한다. 단계마다 on_step(dict).

    base · upto = 문서 → 기준 버전 · 변경으로 볼 마지막 버전(안 주면 `di_mapping.choose_versions` 가 정한다 — 한 번 만든 뒤에는 그 기준을 지킨다).
    rebuild = 비교하지 않고 처음부터 만든다. force = 다른 쪽이 만드는 중이라고 적혀 있어도 이어받는다.
    """
    t0 = time.time()
    conn = await connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS)
    try:
        row = await T.claim_graph(conn, key, STALE_AFTER_S, force)
    except T.StoreError as e:
        raise SyncError(str(e)) from e
    finally:
        await G._close(conn)
    try:
        conn = await connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS)
        try:
            snap = await T.read_snapshot(conn, key)
        finally:
            await G._close(conn)
        mapped = M.to_facts(snap, base, upto)
        sp = space_of(row)
        out = await G.sync(sp, mapped.facts.layers(), on_step, rebuild)
        conn = await connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS)
        try:
            edges, parts = await G.edges(conn, sp)
            notes = mapped.notes + [f"적재 제외 — {k} {n}건" for k, n in mapped.skipped.items()]
            status = await T.save_graph(conn, key, snap, mapped, edges, O.tbox_version(), " / ".join(notes), same=out["how"] == "none" and row.status == "READY")
            await conn.commit()
        finally:
            await G._close(conn)
    except BaseException as e:
        await _failed(key, e)
        if isinstance(e, T.StoreError | M.MappingError | G.DiError):
            raise SyncError(str(e)) from e
        raise
    return {**out, "graph_status": status, "base": mapped.base, "upto": mapped.upto, "revisions": mapped.revisions, "notes": mapped.notes, "skipped": mapped.skipped,
            "facts": mapped.facts.counts(), "edges": len(edges), "edges_llm": sum(e.via_llm for e in edges), "parts": len(parts),
            "elapsed_ms": int((time.time() - t0) * 1000)}


async def _failed(key: str, e: BaseException) -> None:
    """실패를 적는다. 적지도 못하면(접속이 끊겼다) 로그만 — BUILDING 이 남고, 다음에 이어받는다."""
    why = _first(e) if isinstance(e, Exception) else f"중단({type(e).__name__})"
    logger.warning("[di] %s 그래프 반영이 실패했다: %s", key, why)
    try:
        conn = await connect_standalone(call_timeout_ms=30_000)
        try:
            await T.fail_graph(conn, key, why)
        finally:
            await G._close(conn)
    except Exception as again:
        logger.warning("[di] %s 의 실패를 적지 못했다: %s", key, _first(again))


async def drop_graph(key: str, force: bool = False, on_step=None) -> dict:
    """그래프를 지우고 상태를 NONE 으로. 문서와 추출한 사실은 그대로다."""
    conn = await connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS)
    try:
        row = await T.claim_graph(conn, key, STALE_AFTER_S, force)
        out = await G.drop(space_of(row), on_step)
        await T.clear_graph(conn, key)
        await conn.commit()
        return out
    except (T.StoreError, G.DiError) as e:
        if isinstance(e, G.DiError):
            await _failed(key, e)
        raise SyncError(str(e)) from e
    finally:
        await G._close(conn)


async def graph_state(conn, key: str) -> dict:
    """테이블이 아는 상태(`graph_status` · 만든 때 · 메모)와 그래프의 실제 상태(`di_graph.status`)."""
    row = await T.graph_row(conn, key)
    return {"graph_status": row.status, "note": row.note, "built_at": row.built_at, "running_for": row.running_for, **await G.status(conn, space_of(row))}
