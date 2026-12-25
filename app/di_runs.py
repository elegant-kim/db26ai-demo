"""문서 변경 영향도 분석 — 화면에서 실행한 것의 결과를 저장하고 읽는다(DIA_RUN, `sql/setup/65_doc_impact_runs.sql`). 설계 `docs/design/10` 11절.

  IMPACT   영향 분석의 결과(`di_report.view`)          ADVICE   개정 검토 의견(`di_advice.Advices.dump`)
  COMPARE  세 방식 비교에서 방식 하나를 실행한 결과(`di_live` 가 화면에 준 것 그대로)

저장할 때 같은 종류와 방식의 오래된 결과를 지운다(`KEEP` 건만 남긴다, pinned 는 남긴다). 커밋은 부르는 쪽이 한다.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass

import oracledb

from app import di_store as T

IMPACT, ADVICE, COMPARE = "IMPACT", "ADVICE", "COMPARE"
KEEP = 30
_COLS = ("run_id, run_kind, method, question, subject, status, elapsed_ms, graph_built_at, pinned, note, TO_CHAR(created_at, 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')")


@dataclass(frozen=True)
class Run:
    run_id: int
    kind: str
    method: str
    question: str
    subject: list[str]
    status: str
    elapsed_ms: int
    graph_built_at: str
    pinned: bool
    note: str
    created_at: str
    payload: dict | None = None

    def head(self) -> dict:
        """payload 없이 — 실행 이력의 한 줄."""
        return {"run_id": self.run_id, "kind": self.kind, "method": self.method, "question": self.question, "subject": self.subject, "status": self.status,
                "elapsed_ms": self.elapsed_ms, "graph_built_at": self.graph_built_at, "pinned": self.pinned, "note": self.note, "created_at": self.created_at}


def _run_of(r: tuple, payload=None) -> Run:
    return Run(int(r[0]), r[1], r[2] or "", r[3] or "", [x for x in (r[4] or "").split(",") if x], r[5], int(r[6] or 0), r[7] or "", bool(r[8]), r[9] or "", r[10], payload)


async def save(conn, space: str, kind: str, payload: dict, *, method: str = "", question: str = "", subject: Iterable[str] = (), status: str = "OK", elapsed_ms: int = 0,
               graph_built_at: str = "", pinned: bool = False, note: str = "") -> int:
    with conn.cursor() as cur:
        out = cur.var(oracledb.DB_TYPE_NUMBER)
        cur.setinputsizes(payload=oracledb.DB_TYPE_CLOB)            # 32KB 를 넘는 글
        await cur.execute(
            "INSERT INTO dia_run (space_key, run_kind, method, question, subject, status, payload, elapsed_ms, graph_built_at, pinned, note) "
            "VALUES (:space, :kind, :method, :question, :subject, :status, :payload, :ms, :built, :pinned, :note) RETURNING run_id INTO :id",
            {"space": space, "kind": kind, "method": method or None, "question": question[:1000] or None, "subject": ",".join(subject)[:1000] or None, "status": status,
             "payload": json.dumps(payload, ensure_ascii=False), "ms": elapsed_ms, "built": graph_built_at or None, "pinned": int(pinned), "note": note[:400] or None, "id": out})
        run_id = int(out.getvalue()[0])
        await cur.execute(
            "DELETE FROM dia_run WHERE space_key = :space AND run_kind = :kind AND NVL(method, '-') = :method AND pinned = 0 AND run_id NOT IN "
            "(SELECT run_id FROM dia_run WHERE space_key = :space AND run_kind = :kind AND NVL(method, '-') = :method AND pinned = 0 ORDER BY run_id DESC FETCH FIRST :keep ROWS ONLY)",
            {"space": space, "kind": kind, "method": method or "-", "keep": KEEP})
    return run_id


async def read(conn, space: str, run_id: int) -> Run | None:
    rows = await T._rows(conn, f"SELECT {_COLS}, payload FROM dia_run WHERE space_key = :s AND run_id = :r", s=space, r=run_id)
    return _run_of(rows[0], T._unjson(rows[0][11], {})) if rows else None


async def latest(conn, space: str, kind: str, method: str = "") -> Run | None:
    rows = await T._rows(conn, f"SELECT {_COLS}, payload FROM dia_run WHERE space_key = :s AND run_kind = :k AND NVL(method, '-') = :m ORDER BY run_id DESC FETCH FIRST 1 ROWS ONLY",
                         s=space, k=kind, m=method or "-")
    return _run_of(rows[0], T._unjson(rows[0][11], {})) if rows else None


async def listing(conn, space: str, kind: str, *, limit: int = 60) -> list[Run]:
    """실행 이력 — 새것부터, payload 없이."""
    return [_run_of(r) for r in await T._rows(conn, f"SELECT {_COLS} FROM dia_run WHERE space_key = :s AND run_kind = :k ORDER BY run_id DESC FETCH FIRST :n ROWS ONLY",
                                              s=space, k=kind, n=limit)]


async def pin(conn, space: str, run_id: int, on: bool) -> bool:
    return await T._run(conn, "UPDATE dia_run SET pinned = :p WHERE space_key = :s AND run_id = :r", p=int(on), s=space, r=run_id) > 0


async def remove(conn, space: str, run_id: int) -> bool:
    return await T._run(conn, "DELETE FROM dia_run WHERE space_key = :s AND run_id = :r", s=space, r=run_id) > 0
