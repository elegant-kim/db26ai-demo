"""⑦ 라이브 데모 — `/api/live/*`. 데모 목록(`app/live.py`)과 「문서 변경 영향도 분석」 화면(`app/di_live.py` · `app/di_docs.py`). 설계 `docs/design/10` 11절.

문서 세트마다의 주소는 `/api/live/spaces/<세트의 키>/…` 이다 — 세트의 키는 `LIVE_DEMO.space_key`. 오래 걸리는 일(비교 실행, 개정안 생성, 그래프 동기화)은 SSE 로 단계마다 알린다.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from urllib.parse import quote

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app import di_converged, di_docs, di_live, di_tables, live, rdf, sse
from app import di_graph as G
from app import di_runs as R
from app import di_store as T
from app import di_sync as Y
from app.database import get_pool
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/live", tags=["live"])

SHOWN = (di_live.LiveError, di_converged.ConvergedError, T.StoreError, G.DiError, Y.SyncError, rdf.RdfError)       # 화면에 그대로 보여 줄 오류(400)
NO_DB = "데이터베이스에 연결되지 않았습니다."


@router.get("/demos")
async def live_demos():
    """라이브 데모 목록 — {demos[{key, label, kind: docimpact 또는 agent, space, note, sort_order, graph(문서 세트의 RDF 그래프 상태)}], ready, reason?}. 표가 없거나 DB 에 닿지 않으면 기본 목록(ready: false)"""
    try:
        pool = await get_pool()
    except Exception as e:                                  # DB 에 닿지 않는 곳에서도 메뉴는 돈다
        logger.warning("[live] 풀을 얻지 못했다: %s", _first(e))
        pool = None
    if pool is None:
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "데이터베이스에 연결되지 않아 기본 목록을 표시합니다."}
    try:
        demos = await live.list_demos(pool)
    except Exception as e:
        if live.is_missing_table(e):
            return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False,
                    "reason": "LIVE_DEMO 테이블이 없어 기본 목록을 표시합니다 — sql/setup/62_live_demo.sql"}
        logger.warning("[live] 목록을 읽지 못했다: %s", _first(e))
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "데모 목록을 읽지 못해 기본 목록을 표시합니다."}
    if not demos:
        return {"success": True, "demos": live.DEFAULT_DEMOS, "ready": False, "reason": "LIVE_DEMO 테이블이 비어 기본 목록을 표시합니다."}
    return {"success": True, "demos": demos, "ready": True}


# ── 공통 ─────────────────────────────────────────────────────────────────────
class LiveAskRequest(BaseModel):
    question: str = ""


class LiveAskedInfo(BaseModel):
    ms: int = 0
    calls: int = 0                       # 질의 분석의 LLM 호출 수
    cards: list[str] = []                # 질의 분석이 고른 개정 조항 — 사용자가 바꾼 것과 가른다


class LiveCompareRequest(BaseModel):
    question: str = ""
    method: str = "nlp"                  # nlp · vector · ontology
    cards: list[str] = []                # 개정된 외부 조항(그래프의 이름). Select AI(nlp)는 질문만 받는다 — 아래 넷도 벡터와 RDF 방식에만
    kind: str = "fix"                    # 질의 분석이 정한 질문의 종류
    docs: list[str] = []                 # 대상 내규(문서 코드) — 비우면 내규 전체
    near_run: int | None = None          # RDF Graph 추론 — 검토 후보를 가져올 벡터 방식의 실행 번호
    asked: LiveAskedInfo | None = None   # 앞서 한 질의 분석 — 결과와 함께 저장한다


class LiveImpactRequest(BaseModel):
    revisions: list[str] = []            # 비우면 그래프에 반영된 개정 전부


class AdviceRequest(BaseModel):
    nodes: list[str] = []                # 비우면 정비 대상 전부


class PinRequest(BaseModel):
    on: bool = True


class LiveSparqlRequest(BaseModel):
    query: str = ""
    depth: int | None = Field(None, ge=1, le=60)      # 경로 깊이 — 라이브 데모가 깊이를 정해 실행한 질의를 넘겨받았을 때만


class LiveInferRequest(BaseModel):
    index: int = 0                       # `GET …/graph/infer` 가 준 질의의 번호


class SyncRequest(BaseModel):
    rebuild: bool = False


class LiveConvergedRequest(BaseModel):
    question: str = ""


def _first(e: Exception) -> str:
    return (redact(str(e)).splitlines() or [type(e).__name__])[0][:300]


def _fail(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "error": message})


async def _run(fn: Callable[..., Awaitable[dict]], *args, **kwargs):
    """공통 처리 — DB 없음 503, 화면에 보여 줄 오류 400, 그 밖은 500(로그에는 가려서 남긴다)."""
    pool = await get_pool()
    if pool is None:
        return _fail(503, NO_DB)
    try:
        return {"success": True, **await fn(pool, *args, **kwargs)}
    except SHOWN as e:
        return _fail(400, str(e))
    except Exception as e:
        logger.warning("[live] %s 실패: %s", getattr(fn, "__name__", "?"), _first(e), exc_info=True)
        return _fail(500, _first(e))


async def _conn(pool, fn: Callable[..., Awaitable], *args, **kwargs):
    """풀 접속 하나로 fn(conn, …) 을 부른다."""
    async with pool.acquire() as conn:
        return await fn(conn, *args, **kwargs)


async def _in_space(pool, space: str, fn: Callable[..., Awaitable], *args, **kwargs):
    """문서 세트가 있을 때만 — 없는 세트에 빈 목록으로 답하지 않는다."""
    await di_live.row(pool, space)
    return await _conn(pool, fn, space, *args, **kwargs)


_running: set[asyncio.Task] = set()      # 화면이 떠나도 끝까지 도는 일 — 참조를 쥐고 있어야 도중에 사라지지 않는다


def _stream(work: Callable[[Callable[[dict], None]], Awaitable[dict]], *, keep: bool = False) -> StreamingResponse:
    """work(tell) 을 SSE 로 — 단계마다 event: step, 끝나면 done, 실패하면 error. keep 이면 화면이 끊겨도 멈추지 않는다."""
    async def events():
        queue: asyncio.Queue = asyncio.Queue()

        async def run():
            try:
                queue.put_nowait(("done", await work(lambda d: queue.put_nowait(("step", d)))))
            except SHOWN as e:
                queue.put_nowait(("error", {"message": str(e)}))
            except Exception as e:
                logger.warning("[live] 실행 실패: %s", _first(e), exc_info=True)
                queue.put_nowait(("error", {"message": _first(e)}))
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(run())
        _running.add(task)
        task.add_done_callback(_running.discard)
        try:
            while (item := await queue.get()) is not None:
                yield f"event: {item[0]}\ndata: {json.dumps(item[1], ensure_ascii=False, default=str)}\n\n"
        finally:
            if not task.done() and not keep:
                task.cancel()

    return StreamingResponse(events(), media_type="text/event-stream")


# ── 문서 세트 · 세 방식 비교 ─────────────────────────────────────────────────
@router.get("/spaces/{space}")
async def live_space(space: str):
    """문서 세트의 상태 — {space, graph, ready, reason, revisions[], cards[개정 조항], questions[예시 질문], methods, runs(마지막 영향 분석과 개정안)}"""
    return await _run(di_live.space, space)


@router.post("/spaces/{space}/ask")
async def live_ask(space: str, req: LiveAskRequest):
    """질의 분석 — 자연어 질문이 어느 개정 조항의 무엇을 묻는지, 어느 내규의 이름을 들었는지 LLM 이 식별. {kind, kind_label, cards[], docs[{code, title}], ms, error}"""
    return await _run(di_live.ask, space, req.question)


@router.post("/spaces/{space}/compare")
async def live_compare(space: str, req: LiveCompareRequest):
    """질문을 방식 하나로 실행 — SSE(event: step, done, error). done = {answers[개정 조항마다 답, 조회 조항, 단계별 쿼리와 리턴 결과], text, table, run_id, elapsed_ms}"""
    pool = await get_pool()
    if pool is None:
        return _fail(503, NO_DB)
    return _stream(lambda tell: di_live.compare(pool, space, method=req.method, question=req.question, cards=req.cards, kind=req.kind, docs=req.docs, near_run=req.near_run, asked=req.asked.model_dump() if req.asked else None, tell=tell))


@router.get("/spaces/{space}/runs")
async def live_runs(space: str, kind: str = R.COMPARE):
    """실행 이력 — kind: COMPARE, IMPACT, ADVICE. 새것부터, 결과 본문은 빼고"""
    async def runs(pool):
        return {"runs": [r.head() for r in await _in_space(pool, space, R.listing, kind.upper())]}
    return await _run(runs)


@router.get("/spaces/{space}/runs/{run_id}")
async def live_run(space: str, run_id: int):
    """저장된 실행 결과 하나 — {run, result}. 없으면 400"""
    async def one(pool):
        run = await _in_space(pool, space, R.read, run_id)
        if run is None:
            raise di_live.LiveError("실행 이력이 없습니다")
        return {"run": run.head(), "result": {**run.payload, "run_id": run.run_id, "status": run.status} if run.kind == R.COMPARE else run.payload}
    return await _run(one)


@router.put("/spaces/{space}/runs/{run_id}/pin")
async def live_run_pin(space: str, run_id: int, req: PinRequest):
    """실행 결과 고정 — 고정한 결과는 보관 건수를 넘겨도 지우지 않는다"""
    async def pin(pool):
        async with pool.acquire() as conn:
            done = await R.pin(conn, space, run_id, req.on)
            await conn.commit()
        if not done:
            raise di_live.LiveError("실행 이력이 없습니다")
        return {"run_id": run_id, "pinned": req.on}
    return await _run(pin)


# ── 영향 분석 ────────────────────────────────────────────────────────────────
@router.get("/spaces/{space}/impact")
async def live_impact_last(space: str):
    """마지막 영향 분석의 결과와 개정안 — {run, view, outdated, advice, advice_run}. 실행한 적이 없으면 run 이 null"""
    return await _run(di_live.last_impact, space)


@router.post("/spaces/{space}/impact")
async def live_impact(space: str, req: LiveImpactRequest):
    """영향 분석 실행 — RDF 그래프에 질의해 내규 정비 목록, 미반영 의무, 정비 순서, 내규 간 불일치를 산출하고 저장. LLM 호출 없음"""
    return await _run(di_live.impact, space, req.revisions)


@router.post("/spaces/{space}/advice")
async def live_advice(space: str, req: AdviceRequest):
    """개정안 생성 — SSE(event: step, done, error). 정비 대상 조마다 신·구조문대비표, 사유, 확인 사항. nodes 를 주면 그 조만 다시"""
    pool = await get_pool()
    if pool is None:
        return _fail(503, NO_DB)
    return _stream(lambda tell: di_live.advice(pool, space, req.nodes, tell))


@router.get("/spaces/{space}/report")
async def live_report(space: str):
    """영향 분석 보고서(Markdown 파일) — 마지막 분석 결과와 개정안으로"""
    pool = await get_pool()
    if pool is None:
        return _fail(503, NO_DB)
    try:
        text = await di_live.report(pool, space)
    except SHOWN as e:
        return _fail(400, str(e))
    return Response(text, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote('내규_영향분석_보고서.md')}"})


# ── 문서 · 온톨로지 · RDF 그래프 ─────────────────────────────────────────────
@router.get("/spaces/{space}/docs")
async def live_docs(space: str):
    """문서 목록 — 문서마다 종류, 소관, 버전별 조항, 용어, 요건, 청크, 추출 관계 수"""
    async def docs(pool):
        return {"docs": await _in_space(pool, space, di_docs.documents)}
    return await _run(docs)


@router.get("/spaces/{space}/tables")
async def live_tables(space: str):
    """테이블 모델 — 주요 테이블의 컬럼, 타입, 키, 설명과 이 문서 세트의 행 수, 쓰는 기능. {tables[], groups{}, uses{}, total}"""
    async def tables(pool):
        return await _in_space(pool, space, di_tables.model)
    return await _run(tables)


@router.get("/spaces/{space}/docs/{code}")
async def live_doc(space: str, code: str):
    """문서 하나의 조 목록 — 조마다 참조, 피참조 관계 수와 이번 개정의 변경"""
    async def doc(pool):
        c = await di_live.context(pool, space)
        if (got := di_docs.document(c.book, c.material.answers.edges, c.result.changes, code)) is None:
            raise di_live.LiveError("문서를 찾을 수 없습니다")
        return {"doc": got}
    return await _run(doc)


@router.get("/spaces/{space}/clause/{node}")
async def live_clause(space: str, node: str):
    """조항 상세 — 전문(개정 전후), 나가고 들어오는 관계와 근거, 요건, 용어"""
    async def clause(pool):
        c = await di_live.context(pool, space)
        if (got := di_docs.clause(c.book, c.material.answers.edges, c.result.changes, f"d:{node.removeprefix('d:')}")) is None:
            raise di_live.LiveError("조항을 찾을 수 없습니다")
        return {"clause": got}
    return await _run(clause)


async def _space(pool, space: str) -> G.Space:
    return Y.space_of(await di_live.row(pool, space))


@router.get("/spaces/{space}/ontology")
async def live_ontology(space: str):
    """온톨로지 모델 — 클래스, 프로퍼티(정의, 적재와 추론 건수), 프로퍼티 체인, 공리"""
    async def model(pool):
        return await _conn(pool, di_docs.model, await _space(pool, space))
    return await _run(model)


@router.get("/spaces/{space}/graph")
async def live_graph(space: str):
    """RDF 그래프의 상태 — 그래프별 트리플 수, 추론 상태, 생성 문장, SPARQL 예시"""
    async def graph(pool):
        return await _in_space(pool, space, di_docs.graph)
    return await _run(graph)


@router.get("/spaces/{space}/graph/triples")
async def live_triples(space: str, layer: str = "REL", q: str = "", pred: str = "", page: int = 1, size: int = 50):
    """트리플 조회 — layer: ONTO, STR, REL, LLM, ATT, CHG 또는 INF(추론). q 검색어, pred 술어. 술어별 건수, 실행한 SQL, names(내부 이름의 조항 이름)"""
    async def triples(pool):
        got = await _conn(pool, di_docs.triples, await _space(pool, space), layer, q, pred, page, size)
        return {**got, "names": await di_live.names(pool, space, (x for r in got["rows"] for x in (r["s"], r["o"])))}
    return await _run(triples)


@router.post("/spaces/{space}/graph/sparql")
async def live_sparql(space: str, req: LiveSparqlRequest):
    """SPARQL SELECT, ASK 실행(SEM_MATCH, 200건, 60초까지) — 결과와 names(내부 이름의 조항 이름). depth(경로 깊이, 1~60)를 주면 그 걸음 수까지만 따라간다(지금 그래프에서 잰 깊이보다 얕으면 올린다). 문장 오류와 시간 초과는 200 에 ok: false"""
    async def sparql(pool):
        sp = await _space(pool, space)
        depth = await di_live.path_depth(pool, space, req.depth)
        async with di_live.limited() as conn:
            got = await di_docs.sparql(conn, sp, req.query, depth)
        return {**got, "names": await di_live.names(pool, space, (c["t"] for r in got.get("rows", ()) for c in r))}
    return await _run(sparql)


@router.get("/spaces/{space}/graph/infer")
async def live_infer_examples(space: str):
    """추론 전후 비교의 질의 — {examples[{index, title, rule, sparql}]}"""
    async def examples(pool):
        return {"examples": await di_live.infer_examples(pool, space)}
    return await _run(examples)


@router.post("/spaces/{space}/graph/infer")
async def live_infer(space: str, req: LiveInferRequest):
    """추론 전후 비교 — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께 실행. {plain, inferred(행마다 new, added), rulebase, names}. 한쪽의 오류는 200 에 ok: false"""
    async def infer(pool):
        return await di_live.infer(pool, space, req.index)
    return await _run(infer)


@router.post("/spaces/{space}/graph/sync")
async def live_graph_sync(space: str, req: SyncRequest):
    """RDF 그래프 동기화 — SSE(event: step, done, error). 테이블과 비교해 달라진 만큼만 반영, rebuild 면 전체 재생성. 연결이 끊겨도 계속 실행"""
    if await get_pool() is None:
        return _fail(503, NO_DB)

    async def sync(tell):
        async def on_step(d: dict):
            tell(d)
        return await Y.sync_space(space, rebuild=req.rebuild, on_step=on_step)
    return _stream(sync, keep=True)


# ── 컨버지드 질의 ────────────────────────────────────────────────────────────
@router.get("/spaces/{space}/converged")
async def live_converged_state(space: str):
    """컨버지드 질의의 준비 상태 — {ready, reason, view{name, exists}, model, parts[{key, title, how}]}. 그래프가 READY 이고 AI Vector Search 에 연결된 내규가 있어야 ready"""
    async def state(pool):
        return await _in_space(pool, space, di_converged.state)
    return await _run(state)


@router.post("/spaces/{space}/converged")
async def live_converged(space: str, req: LiveConvergedRequest):
    """컨버지드 질의 — SSE(event: step = 부분 하나, done, error). 관계형, JSON Duality, 그래프, 벡터, 넷을 합친 SELECT 한 문장을 접속 하나에서 차례로 실행. LLM 호출 없음. 질문 300자까지"""
    pool = await get_pool()
    if pool is None:
        return _fail(503, NO_DB)
    try:
        question = di_converged.clean_question(req.question)
        state = await _in_space(pool, space, di_converged.state)
        if not state["ready"]:
            raise di_converged.ConvergedError(state["reason"])
    except SHOWN as e:
        return _fail(400, str(e))
    except Exception as e:
        logger.warning("[live] 컨버지드 질의 준비 실패: %s", _first(e), exc_info=True)
        return _fail(500, _first(e))

    async def work(emit):
        async with pool.acquire() as conn:
            return await di_converged.run(conn, space, question, emit)
    # 화면이 끊겨도 끝까지 — 도는 호출을 취소하면 풀의 접속이 망가진다
    return sse.stream(work, label="converged", cancel_on_disconnect=False)
