"""③ Graph › RDF — `/api/rdf/*` (2026-12-17). 정본 `app/rdf.py`.

기본 예제 만들기는 수십 초(네트워크가 없으면 20초쯤 더) — SSE 로 단계마다 알린다. 나머지는 JSON.
"""
from __future__ import annotations

import asyncio
import json
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app import rdf
from app.database import get_pool
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/rdf", tags=["rdf"])


class SetRequest(BaseModel):
    set: str = "sample"


class CompareRequest(BaseModel):
    set: str = "sample"
    index: int = 0


class SparqlRequest(BaseModel):
    set: str = "sample"
    query: str = ""
    rulebase: str = ""          # "" · RDFS · OWLPRIME
    translate: bool = False


async def _run(fn, *args, **kwargs):
    """공통 처리 — DB 없음 503, 화면에 보여 줄 오류 400, 그 밖은 500(로그에는 가려서 남긴다)."""
    pool = await get_pool()
    if pool is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})
    try:
        return {"success": True, **await fn(pool, *args, **kwargs)}
    except rdf.RdfError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:
        logger.warning("rdf API 실패(%s): %s", getattr(fn, "__name__", "?"), (redact(str(e)).splitlines() or ["?"])[0])
        return JSONResponse(status_code=500, content={"success": False, "error": str(e), "hint": rdf.java_hint(str(e))})


@router.get("/meta")
async def rdf_meta(set: str = "sample"):
    """RDF 네트워크 · 그래프 · 추론 그래프(RDFS, OWLPRIME)의 상태와 건수, 만드는 문장, DB 의 Java 상태(sparql_ready)"""
    return await _run(rdf.meta, set)


@router.get("/examples")
async def rdf_examples():
    """추론 전후 비교의 예시(infer[]) · SPARQL 예시(sparql[]) · 기본 이름 공간 선언 · 규칙 이름 · 줄 한도"""
    return {"success": True, **rdf.examples()}


@router.get("/triples")
async def rdf_triples(set: str = "sample", source: str = "asserted", q: str = "", pred: str = "", vocab: bool = False, page: int = 1, size: int = 50):
    """트리플 표(SQL 로 읽는다) — source: asserted(원본) 또는 RDFS, OWLPRIME(그 추론으로 생긴 것). q 찾는 말, pred 술어, vocab 어휘 줄 포함. 응답에 술어별 건수와 실행한 SQL · bind 값"""
    return await _run(rdf.triples, set, source, q, pred, vocab, page, size)


@router.get("/graph")
async def rdf_graph(set: str = "sample", rulebase: str = ""):
    """그래프 탐색의 노드와 간선 — rulebase 를 주면(RDFS, OWLPRIME) 추론으로 생긴 간선을 inferred 로 더한다. 간선 500건까지, 실행한 SQL 을 같이. 그래프가 없으면 400"""
    return await _run(rdf.graph, set, rulebase)


@router.get("/recent-queries")
async def rdf_recent():
    """V$SQL 최근 실행 쿼리 — SEM_MATCH 와 RDF 네트워크를 읽은 문장 10건"""
    return await _run(rdf.recent_sql)


@router.post("/infer/compare")
async def rdf_infer_compare(req: CompareRequest):
    """추론 전후 비교 — 같은 SPARQL 을 규칙 없이(plain)와 규칙과 함께(inferred) 실행, 더 나온 줄에 new 표시. 실행한 SQL(SEM_MATCH)을 같이"""
    return await _run(rdf.infer_compare, req.set, req.index)


@router.post("/sparql")
async def rdf_sparql(req: SparqlRequest):
    """SPARQL SELECT, ASK 실행(SEM_MATCH, 200건까지, 제한 시간 60초). rulebase 로 추론을 붙이고 translate 면 바뀐 SQL(SPARQL_TO_SQL)도. 고치는 문장은 400"""
    return await _run(rdf.sparql, req.set, req.query, req.rulebase, req.translate)


@router.post("/sample/create")
async def rdf_sample_create(req: SetRequest):
    """기본 예제 만들기 — SSE(event: step, done, error). 네트워크(없으면) → 그래프 → 트리플 → 추론 RDFS → OWLPRIME. 있으면 지우고 다시"""
    try:
        gs = rdf.get_set(req.set)
    except rdf.RdfError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    if await get_pool() is None:
        return JSONResponse(status_code=503, content={"success": False, "error": "데이터베이스에 연결되지 않았습니다."})

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def on_step(d: dict):
            await queue.put(("step", d))

        async def run():
            try:
                await queue.put(("done", await rdf.create_set(gs.key, rdf.SAMPLE_TRIPLES, on_step)))
            except rdf.RdfError as e:
                await queue.put(("error", {"message": str(e)}))
            except Exception as e:
                logger.warning("rdf 표본 만들기 실패: %s", (redact(str(e)).splitlines() or ["?"])[0])
                await queue.put(("error", {"message": str(e), "hint": rdf.java_hint(str(e))}))
            finally:
                await queue.put(None)

        task = asyncio.create_task(run())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"event: {item[0]}\ndata: {json.dumps(item[1], ensure_ascii=False, default=str)}\n\n"
        finally:
            if not task.done():
                task.cancel()

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/sample/drop")
async def rdf_sample_drop(req: SetRequest):
    """기본 예제 지우기 — 추론 그래프 둘과 그래프. 네트워크는 남긴다"""
    try:
        return {"success": True, **await rdf.drop_set(req.set)}
    except rdf.RdfError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:
        logger.warning("rdf 표본 지우기 실패: %s", (redact(str(e)).splitlines() or ["?"])[0])
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})
