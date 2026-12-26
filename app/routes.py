import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.database import check_connection, get_pool
from app.feature_registry import grouped as grouped_features
from app.guide_docs import list_docs as list_guide_docs
from app.guide_docs import read_doc as read_guide_doc
from app.llm_client import effective_provider, get_available_providers
from app.select_ai import (
    get_current_schema,
    list_profiles,
)
from app.slides import catalog as slides_catalog

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api")


@router.get("/health")
async def health():
    """DB 연결·스키마·버전·프로필 수·문서/청크/임베딩 수·ONNX 모델·벡터 인덱스 상태를 한 번에 반환한다."""
    connected = await check_connection()
    schema = None
    db_version = None
    profile_count = 0
    doc_count = 0
    chunk_count = 0
    embedded_count = 0
    onnx_models = []
    vector_index_status = None

    pool = await get_pool() if connected else None
    connected = pool is not None
    if connected:
        try:
            schema = await get_current_schema(pool)
        except Exception as e:
            logger.warning("[health] 스키마 조회 실패: %s", e)

        # DB 버전
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT banner_full FROM v$version WHERE ROWNUM = 1")
                    row = await cur.fetchone()
                    if row:
                        db_version = row[0]
        except Exception as e:
            logger.warning("[health] DB 버전 조회 실패: %s", e)

        # 프로필 수
        try:
            result = await list_profiles(pool)
            profile_count = len(result)
        except Exception as e:
            logger.warning("[health] AI 프로필 조회 실패: %s", e)

        # 문서/청크/임베딩 수
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT COUNT(*) FROM vec_doc WHERE status = 'indexed'")
                    row = await cur.fetchone()
                    doc_count = row[0] if row else 0

                    await cur.execute("SELECT COUNT(*), SUM(CASE WHEN embedding IS NOT NULL THEN 1 ELSE 0 END) FROM vec_chunk")
                    row = await cur.fetchone()
                    chunk_count = row[0] if row else 0
                    embedded_count = row[1] if row and row[1] else 0
        except Exception as e:
            logger.warning("[health] 문서/청크 수 조회 실패: %s", e)

        # ONNX 모델 목록
        # get_onnx_models()는 dict가 아니라 list를 반환한다(vector_search.py:801).
        # 2026-09-04 이전에는 .get("models")를 호출해 AttributeError가 났고, 아래 except가
        # 조용히 삼켜서 /health가 5개월간 onnx_models=[] 로 거짓 보고했다(실제로는 2개 존재).
        # 예외를 삼키더라도 로그는 남긴다 — 발화하지 않는 실패는 없는 실패와 같다.
        try:
            from app.vector_search import get_onnx_models
            onnx_models = await get_onnx_models(pool)
        except Exception as e:
            logger.warning("[health] ONNX 모델 목록 조회 실패: %s", e)

        # 벡터 인덱스 상태
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("""
                        SELECT index_name, status FROM user_indexes
                        WHERE index_name LIKE '%HNSW%' OR index_name LIKE '%VECTOR%'
                    """)
                    rows = await cur.fetchall()
                    if rows:
                        vector_index_status = [{"name": r[0], "status": r[1]} for r in rows]
        except Exception as e:
            logger.warning("[health] 벡터 인덱스 상태 조회 실패: %s", e)

    from app.config import settings
    return {
        "status": "ok" if connected else "error",
        "database_connected": connected,
        "schema": schema,
        "db_version": db_version,
        "profile_count": profile_count,
        "doc_count": doc_count,
        "chunk_count": chunk_count,
        "embedded_count": embedded_count,
        "onnx_models": onnx_models,
        "vector_index_status": vector_index_status,
        "embedding_source": settings.EMBEDDING_SOURCE,
        "embedding_model": settings.EMBEDDING_MODEL,
        "llm_provider": effective_provider(),
    }


# === 공통 ===



@router.get("/llm/providers")
async def llm_providers():
    """사용 가능한 LLM 제공자 목록 반환 (기본 제공자 포함) — oci 의 model 은 DB chat 프로필에서 읽는다.
    DB 에 닿지 않으면 model 을 비워 바로 답한다 — 30초마다 불리는 자리라 접속을 기다리면 요청이 쌓인다(check_connection)."""
    pool = await get_pool() if await check_connection() else None
    return {"success": True, "providers": await get_available_providers(pool), "default": effective_provider()}


# === 인앱 매뉴얼 (「매뉴얼」 탭) ===
#
# docs/ 의 마크다운을 앱 화면에서 바로 읽게 한다(계획서 3-1·3-2).
# 소스 폴더를 뒤지지 않아도 되게 하는 것이 목적이며, 특히 몇 달 뒤에 다시 열었을 때
# "이 앱이 지금 어떤 상태인가"를 화면에서 확인할 수 있어야 한다.
#
# 화이트리스트에 없는 key 는 절대 열지 않는다. 새 가이드를 만들면 여기 한 줄 추가해야
# 화면에 뜬다 — docs/README.md 에도 같이 적을 것.

_GUIDE_WHITELIST = {
    "user-guide":      ("01", "사용자 가이드", "7탭 전 기능의 사용법과 취지"),
    # ⑥ DB성능관리 사용 설명서(2026-12-06) — 일의 순서대로. 그림은 docs/guides/img/perf (main.py 의 /guide-img).
    # ⑥ 화면의 「사용 설명서」 단추가 서브탭마다 이 key 와 제목 앵커로 온다(web/src/lib/perf.ts 의 help)
    "perf-start":      ("05", "DB성능관리 ① 처음 시작", "표본으로 10분 따라 하기"),
    "perf-hc":         ("06", "DB성능관리 ② 정기 점검", "자료 요청 → 넣기 → 진단결과 → 결과서"),
    "perf-urgent":     ("07", "DB성능관리 ③ 급한 AWR 분석", "정상 구간과 문제 구간 견주기"),
    "perf-kms":        ("08", "DB성능관리 ④ 참고-KMS · 판정 기준", "찾아 쓰고, 고쳐 쓰기"),
    "perf-faq":        ("09", "DB성능관리 ⑤ 이럴 땐 · 말 풀이", "막혔을 때 · 낯선 말"),
    # ⑦ 라이브 데모 「문서 변경 영향도 분석」 사용 설명서(2026-12-26). 그림은 docs/guides/img/live, 화면의 단추는 web/src/lib/live.ts 의 LIVE_HELP
    "live-start":      ("12", "라이브 데모 ① 따라 하기", "문서 변경 영향도 분석 — 화면 순서대로"),
    "live-onto":       ("13", "라이브 데모 ② 온톨로지", "구조와 동작 원리, 시연에서 설명하는 차례"),
    "ops-guide":       ("02", "운영 가이드", "기동·배포·백업·DB 접속"),
    "troubleshooting": ("03", "트러블슈팅", "증상 → 원인 → 조치"),
    "demo-guide":      ("04", "데모 시연 가이드", "발표용 시연 시나리오와 준비 체크리스트"),
    "workshop":        ("10", "워크숍 대본", "링크를 차례로 누르며 진행 — 의사결정자 · 개발자 교육"),
    "tables":          ("11", "테이블 설계서", "스키마의 테이블마다 메뉴와 용도, Select AI 에 등록된 것"),
}

# docs/ 최상위에 있는 문서(가이드가 아니라 현황·계획 문서)
_ROOT_DOC_WHITELIST = {
    "handoff":  ("SESSION_HANDOFF", "현재 상태", "환경 실측 스냅샷 · 직전 세션 · 열린 과제"),
    "features": ("FEATURES", "옛 기능 설명서", "2026-04 작성(6탭 시절) — 지금은 사용 설명서가 정본"),
    "roadmap":  ("ROADMAP", "업데이트 계획서", "Phase 0~6 · 작업별 권고 모델·공수"),
}


@router.get("/guide/docs")
async def guide_doc_list():
    """앱에서 열람 가능한 문서 목록을 반환한다 (가이드 + 현황 문서). 항목마다 file = 파일 번호(문서 속 05_….md 링크를 key 로)."""
    return {
        "success": True,
        "guides": list_guide_docs(_GUIDE_WHITELIST, "guides"),
        "docs": list_guide_docs(_ROOT_DOC_WHITELIST, ""),
    }


@router.get("/guide/docs/{key}")
async def guide_doc(key: str):
    """단일 문서의 마크다운 원문을 반환한다 (화이트리스트 key 만). images = 문서가 쓰는 그림(img/…)마다 [너비, 높이]."""
    d = read_guide_doc(_GUIDE_WHITELIST, key, "guides")
    if d is None:
        d = read_guide_doc(_ROOT_DOC_WHITELIST, key, "")
    if d is None:
        return JSONResponse(
            status_code=404,
            content={"success": False, "error": f"문서를 찾을 수 없습니다: {key}"},
        )
    return {"success": True, **d}


@router.get("/guide/features")
async def guide_features():
    """기능 지도 — 7탭 전 기능 카탈로그 (정본: app/feature_registry.py)."""
    groups = grouped_features()
    return {
        "success": True,
        "groups": groups,
        "total": sum(len(g["items"]) for g in groups),
    }


@router.get("/guide/slides")
async def guide_slides():
    """장표 카탈로그 — 덱 목록(이미지/PDF 모드 · 꼬리표→쪽) + 기능 레지스트리 `slides` 앵커를 (deck, page) 로 푼 것. 정본: docs/slides/ · app/slides.py."""
    return {"success": True, **slides_catalog()}
