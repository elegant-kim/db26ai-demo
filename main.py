import asyncio
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import table_catalog, tas
from app.config import settings
from app.database import close_pool, get_pool, init_pool, set_warming
from app.redact import RedactSecretsMiddleware
from app.routers import agent as agent_router
from app.routers import awr as awr_router
from app.routers import duality as duality_router
from app.routers import envgraph as envgraph_router
from app.routers import live as live_router
from app.routers import nl2sql as nl2sql_router
from app.routers import perf as perf_router
from app.routers import pgx as pgx_router
from app.routers import productivity as productivity_router
from app.routers import rdf as rdf_router
from app.routers import selfcheck as selfcheck_router
from app.routers import tas as tas_router
from app.routers import vector as vector_router
from app.routes import router as api_router
from app.scheduler import init_scheduler, shutdown_scheduler
from app.vector_search import init_vector_tables, warm_embedding_pool

app = FastAPI(title="Oracle AI Database 26ai 데모")
# 오류문에 실린 API 키(provider=google 의 `?key=`)를 응답에서 가린다 — 2026-11-28 실측 누출, app/redact.py
app.add_middleware(RedactSecretsMiddleware)


@app.exception_handler(RequestValidationError)
async def _validation_error(request, exc: RequestValidationError):
    """요청 모델 검사 실패(422)도 앱의 오류 모양 `{success: false, error}` 로 답한다 — 화면이 한 가지 모양만 읽게.

    FastAPI 기본은 `{detail: [...]}` 뿐이라 화면에 배열이 그대로 보였다. `detail` 은 그대로 두어 옛 읽기도 깨지지 않는다.
    """
    parts = []
    for err in exc.errors():
        where = ".".join(str(x) for x in err.get("loc", []) if x != "body")
        parts.append(f"{where}: {err.get('msg', '')}" if where else str(err.get("msg", "")))
    detail = jsonable_encoder(exc.errors(), custom_encoder={bytes: lambda b: b.decode("utf-8", "replace")})
    for item in detail:
        item.pop("ctx", None)   # ctx 에는 직렬화되지 않는 예외 객체가 들어오기도 한다
    return JSONResponse(status_code=422, content={"success": False, "error": "입력값이 올바르지 않습니다 — " + " · ".join(parts), "detail": detail})

# ── 프론트 서빙 (Phase 6-1, 2026-09-05 — 레거시 3파일 삭제, SPA 단일 서빙) ──
#   /api/*   → 라우터 (아래 include_router — 가장 먼저 매칭)
#   /assets  → SPA 빌드 산출물 (web/dist/assets)
#   /{path}  → web/dist 안의 실제 파일이면 그 파일, 아니면 index.html (history 라우팅)
#   dist 가 없으면 503 JSON — `cd web && npm run build` 후 재기동
BASE_DIR = Path(__file__).resolve().parent
DIST = BASE_DIR / "web" / "dist"

if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="spa-assets")

# 장표(PPT/PDF) — docs/slides/{src,out} 을 그대로 서빙 (P5, 2026-09-29). web/ 빌드와 무관하니 장표를 바꿔도 재빌드가 없다.
# 폴더는 gitignore 라 clone 직후엔 없을 수 있다 → check_dir=False (없으면 404 만 난다). 규칙: docs/slides/README.md
SLIDES = BASE_DIR / "docs" / "slides"
app.mount("/slides", StaticFiles(directory=str(SLIDES), check_dir=False), name="slides")

# 사용 설명서의 그림 — docs/guides/img 를 그대로(2026-12-06). 문서는 GitHub 에서도 읽히게 `img/…` 상대 경로로 쓰고,
# 매뉴얼 화면(web/src/lib/guideDoc.ts)이 그 주소를 /guide-img/… 로 바꾼다. 폴더가 없으면 404 만 난다.
app.mount("/guide-img", StaticFiles(directory=str(BASE_DIR / "docs" / "guides" / "img"), check_dir=False), name="guide-img")

app.include_router(api_router)
app.include_router(envgraph_router.router)   # ④ Property Graph = OCI 환경 그래프 (2026-11-28, 옛 /api/graph 대체)
app.include_router(rdf_router.router)     # ④ Graph › RDF — 표본 그래프 · 트리플 · 추론 비교 · SPARQL (2026-12-17)
app.include_router(pgx_router.router)     # ③ Graph › Property Graph 의 예제 세트 — SNS · 계좌 이체 · 대학 수강 (2026-12-25)
app.include_router(productivity_router.router)
app.include_router(duality_router.router)
app.include_router(awr_router.router)
app.include_router(perf_router.router)      # ⑥ DB성능관리 › 시스템 분석 — AWR 수집 결과(csv.zip) (1단계, 2026-12-03)
app.include_router(nl2sql_router.router)
app.include_router(vector_router.router)
app.include_router(tas_router.router)   # ① NL2SQL › Trusted Answer Search (2026-12-26)
app.include_router(agent_router.router)   # ⑦ Select AI Agent (Phase 4, 2026-09-30)
app.include_router(live_router.router)    # ⑦ 라이브 데모 — 데모 목록 (2026-12-17)
app.include_router(selfcheck_router.router)   # 시연 전 점검 /api/selfcheck (2026-12-25)


_background: set[asyncio.Task] = set()   # 실행 중인 백그라운드 태스크 — 참조를 쥐고 있어야 도중에 수거되지 않는다


@app.on_event("startup")
async def startup():
    try:
        await init_pool()   # 풀 객체만 만든다 — 접속은 기다리지 않는다
        print("✓ 데이터베이스 연결 풀이 초기화되었습니다.")

        # DB 를 기다리는 일은 전부 백그라운드로: 벡터 테이블 준비 → 커넥션 풀 워밍(ONNX 모델은 커넥션마다 최초 1회 로드에
        # 수 초가 걸린다 — warm_embedding_pool docstring). 기동이 DB 접속을 기다리면 DB 에 닿지 않는 곳에서 서버가 아무 응답도
        # 못 한다 — 2026-12-04 실측: 패킷을 버리는 망(응답 없는 호스트)에서 120초 넘게 무응답이라 DB 없이 도는 참고-KMS 까지 막혔다.
        # 이름을 못 찾는 망(DNS 실패)에서는 1.1초 만에 열렸다.
        pool = await get_pool()
        if pool is not None:
            async def _prepare_db():
                met = False   # DB 를 만났나 — 워밍 동안의 상태 확인(set_warming)은 만난 뒤에만 "닿음" 으로 답한다
                try:
                    await init_vector_tables(pool)
                    async with pool.acquire() as conn:      # 앱이 다시 만든 테이블은 주석이 없다 — 용도를 다시 적는다
                        if n := await table_catalog.comment(conn):
                            print(f"✓ 테이블 주석 {n}건을 등록했습니다.")
                    met = True
                    print("✓ Vector Search 테이블이 초기화되었습니다.")
                except Exception as e:
                    print(f"⚠ Vector Search 테이블 초기화 실패 (무시됨): {e}")
                if os.getenv("WARM_POOL", "on").lower() == "off":
                    # 확인용으로 따로 띄운 서버는 예열을 끈다 — 같은 DB 에 서버가 둘이면 커넥션마다 임베딩 모델을 올리다
                    # PGA 한도(ORA-04036)에 걸린다(개발노하우 3.4). 끄면 그 서버의 첫 벡터 질의가 접속마다 수 초 느리다.
                    print("· 커넥션 풀 워밍 생략: WARM_POOL=off")
                    return
                set_warming(met)
                try:
                    r = await warm_embedding_pool(pool)
                    if r.get("skipped"):
                        print(f"· 커넥션 풀 워밍 생략: {r['skipped']}")
                    else:
                        print(f"✓ 커넥션 풀 워밍 완료: {r['warmed']}/{r['target']}개 "
                              f"({r['model']}, {r['elapsed_ms']}ms)")
                except Exception as e:
                    print(f"⚠ 커넥션 풀 워밍 실패 (무시됨): {e}")
                finally:
                    set_warming(False)

            task = asyncio.create_task(_prepare_db())
            _background.add(task)
            task.add_done_callback(_background.discard)

        # ADB Keepalive 스케줄러 시작 (주 1회 SELECT 1 핑)
        try:
            init_scheduler()
            print("✓ ADB Keepalive 스케줄러가 시작되었습니다 (매주 월 09:00).")
        except Exception as e:
            print(f"⚠ Keepalive 스케줄러 시작 실패 (무시됨): {e}")
    except Exception as e:
        print(f"✗ 데이터베이스 연결 실패: {e}")


@app.on_event("shutdown")
async def shutdown():
    try:
        shutdown_scheduler()
    except Exception:
        pass
    await tas.close()   # TAS 전용 접속(풀 밖) — 실패는 안에서 로그만 남긴다
    await close_pool()
    print("✓ 데이터베이스 연결 풀이 종료되었습니다.")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str):
    """SPA 엔트리. dist 안의 실제 파일(favicon 등)은 그대로, 그 외 경로는 index.html (history 라우팅)."""
    # 알 수 없는 /api/* 는 SPA 셸이 아니라 JSON 404 — API 클라이언트가 HTML 을 받으면 안 된다
    if path.startswith("api/") or path == "api":
        return JSONResponse(status_code=404, content={"success": False, "error": f"알 수 없는 API 경로: /{path}"})
    index = DIST / "index.html"
    if not index.is_file():
        return JSONResponse(status_code=503, content={"success": False, "error": "web/dist 가 없습니다 — `cd web && npm run build` 후 재기동하세요."})
    if path:
        cand = (DIST / path).resolve()
        if cand.is_file() and str(cand).startswith(str(DIST.resolve()) + "/"):
            return FileResponse(cand)
    # 셸(index.html)은 매번 서버에 확인하게 한다 — Cache-Control 이 없으면 브라우저가 Last-Modified 로 어림잡아 캐시해서
    # 배포 직후에도 옛 index(옛 해시의 번들)를 쓴다(2026-11-28 실측: 새로 빌드했는데 화면은 옛 번들). 해시 붙은 /assets 는 그대로 캐시된다.
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    # 작업 폴더 안의 `.claude/`(다른 세션의 워크트리)는 이 서버가 돌리는 코드가 아니다. 빼지 않으면 워크트리에서 .py 를
    # 저장할 때마다 서버가 다시 뜬다(2026-12-25 실측: 로그의 리로드 670건 중 28건이 워크트리 경로).
    # 절대 경로로 준다 — uvicorn 0.54 의 필터는 상대 경로 `.claude` 를 받아도 걸러 내지 못했다.
    # **그 폴더가 있을 때만 준다** — 없는 절대 경로를 주면 uvicorn 이 작업 폴더에서 glob 하려다
    # `NotImplementedError: Non-relative patterns are unsupported` 로 기동하지 못한다(2026-12-25, 운영 VM 이 그렇게 내려갔다).
    _claude_dir = Path(__file__).resolve().parent / ".claude"
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=True,
        reload_excludes=[str(_claude_dir)] if _claude_dir.is_dir() else None,
    )
