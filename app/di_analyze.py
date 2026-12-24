"""문서 변경 영향도 분석 — 분석 한 번을 실행한다. 설계 `docs/design/10` 5.3 · 5.7.

  gather   RDF 그래프에 질의하고(`di_impact.NEEDS` — 추론까지 끝난 묶음), 한 단계 관계와 조항의 글을 테이블에서 읽는다
  run      gather 한 것으로 엔진(`di_impact.analyze`)을 돌린다

조항 사이의 여러 단계는 여기서 묻지 않는다 — 한 단계 관계(DI_EDGE, 추론이 만든 것을 그래프에 반영할 때 저장해 둔 것)를 앱이 푼다. 같은 답을 DB 의 경로 질의로 물으면
용어까지 섞인 전체 경로가 7~11초다(6.3). 질의는 스물 몇 개라 접속 몇 개로 나눠 묻는다(풀 밖 접속 — 풀은 다른 화면이 쓴다).
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app import di_graph as G
from app import di_impact as E
from app import di_onto as O
from app import di_queries as Q
from app import di_store as T
from app.database import connect_standalone
from app.di_book import Book, read_book
from app.di_sync import space_of

logger = logging.getLogger(__name__)

WORKERS = 4                       # 질의를 나눠 묻는 접속의 수
CALL_TIMEOUT_MS = 60_000


class AnalyzeError(Exception):
    """화면에 그대로 보여 줄 오류."""


@dataclass
class Material:
    """분석의 재료와 그것을 모은 기록."""
    graph: T.GraphRow
    answers: E.Answers
    book: Book
    queries: list[dict] = field(default_factory=list)         # 실행한 질의 — 키 · 제목 · 처리 방식 · SPARQL · 실행한 SQL · 줄 수 · 걸린 시간
    cautions: list[dict] = field(default_factory=list)        # 그래프의 상태에서 나온 알릴 것
    elapsed_ms: int = 0


async def gather(key: str, *, workers: int = WORKERS, extra: Sequence[Q.Query] = ()) -> Material:
    """그래프와 테이블에서 재료를 모은다. 그래프가 없거나 만드는 중이면 AnalyzeError. extra = 함께 물을 질의(엔진은 쓰지 않는다 — 과정을 보일 때, `di_evidence.extra`)."""
    t0 = time.time()
    conns = await asyncio.gather(*(connect_standalone(call_timeout_ms=CALL_TIMEOUT_MS) for _ in range(max(1, workers))), return_exceptions=True)
    open_ = [c for c in conns if not isinstance(c, BaseException)]
    try:
        if not open_:
            raise next(c for c in conns if isinstance(c, BaseException))
        try:
            row = await T.graph_row(open_[0], key)
        except T.StoreError as e:
            raise AnalyzeError(str(e)) from e
        _usable(row)
        sp, rows, ran = space_of(row), {}, []
        asked = [*extra, *(Q.QUERIES[k] for k in E.NEEDS)]
        todo = asyncio.Queue()
        for q in asked:
            todo.put_nowait(q)

        async def ask(conn) -> None:
            while not todo.empty():
                q = todo.get_nowait()
                got = await G.select(conn, sp, q.sparql, layers=q.layers, depth=q.depth)
                rows[q.key] = G.tuples(got)
                ran.append({"key": q.key, "answer": q.answer, "title": q.title, "how": q.how, "sparql": q.sparql, "sql": got["sql"], "count": got["count"], "elapsed_ms": got["elapsed_ms"]})

        async def tables(conn) -> tuple[Book, list[E.Edge]]:
            book = await read_book(conn, key)
            edges = [E.Edge(*r) for r in await T.read_edges(conn, key)]
            await ask(conn)                                        # 다 읽었으면 남은 질의를 거든다
            return book, edges

        try:
            (book, edges), *_ = await asyncio.gather(tables(open_[0]), *(ask(c) for c in open_[1:]))
        except (G.DiError, T.StoreError) as e:
            raise AnalyzeError(str(e)) from e
    finally:
        await asyncio.gather(*(G._close(c) for c in open_))
    order = [q.key for q in asked]
    ran.sort(key=lambda r: order.index(r["key"]))
    return Material(row, E.Answers(rows, edges), book, ran, _cautions(row), int((time.time() - t0) * 1000))


def _usable(row: T.GraphRow) -> None:
    if row.status == "NONE":
        raise AnalyzeError(f"RDF 그래프가 없습니다 — {row.label}. 그래프 동기화 후 실행하세요.")
    if row.status == "BUILDING":
        raise AnalyzeError(f"RDF 그래프 동기화가 진행 중입니다({row.running_for or 0}초 경과) — {row.label}. 완료 후 다시 실행하세요.")
    if row.status == "FAILED":
        raise AnalyzeError(f"RDF 그래프 동기화에 실패한 상태입니다 — {row.label}: {row.note}")


def _cautions(row: T.GraphRow) -> list[dict]:
    out = []
    if row.status == "STALE":
        out.append({"code": "stale", "text": "문서 변경 사항이 RDF 그래프에 반영되지 않음 — 이전 그래프 기준의 분석 결과"})
    if row.onto_version != O.tbox_version():
        out.append({"code": "vocabulary", "text": "온톨로지 버전 불일치 — RDF 그래프 동기화 필요"})
    if not row.llm:
        out.append({"code": "rules_only", "text": "규칙으로 추출한 관계만 포함된 그래프 — 영향 조항 누락 가능, 미반영 의무와 수치 판정은 참고용"})
    return out


async def run(key: str, revisions: Iterable[str] | None = None, *, material: Material | None = None) -> tuple[E.Result, Material]:
    """분석 한 번. revisions = 볼 개정(`d:rev_…`, 없으면 그래프의 변경 층에 든 것 전부). material 을 주면 다시 읽지 않는다."""
    m = material or await gather(key)
    if revisions is not None:
        revisions = list(revisions)
        unknown = [r for r in revisions if r not in m.book.revisions]
        if unknown:
            raise AnalyzeError(f"RDF 그래프에 없는 개정입니다: {', '.join(unknown)}")
    result = E.analyze(m.answers, m.book, revisions)
    result.cautions[:0] = m.cautions
    return result, m
