"""⑥ DB성능관리 라우터 — /api/perf/* (1단계, 2026-12-03).

시스템 분석의 주 입력인 AWR 수집 결과(csv.zip)를 읽어 화면 정의를 돌려준다. 읽기 본체는 app/perf_bundle.py.
서버는 올린 파일을 남기지 않는다 — 응답 한 번에 화면 전체가 실리고, 브라우저가 들고 있다.

고객 자료 올리기는 `PERF_UPLOAD=on` 인 서버(로컬)에서만 된다. 꺼진 서버는 합성 표본만 보여 준다.
"""
import asyncio
import logging
import time

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from app.config import settings
from app.perf_bundle import MAX_ZIP_BYTES, PARSER_BASIS, VERIFIED_NOTE, BundleError, parse_bundle
from app.perf_sample import build_sample_zip

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/perf", tags=["perf"])


def upload_enabled() -> bool:
    return settings.PERF_UPLOAD.strip().lower() == "on"


@router.get("/meta")
async def perf_meta():
    """자료 올리기가 켜져 있는지 · 파서가 기준으로 삼은 수집 스크립트 버전."""
    return {"upload_enabled": upload_enabled(), "max_mb": MAX_ZIP_BYTES // 1024 // 1024,
            "parser_basis": PARSER_BASIS, "verified_note": VERIFIED_NOTE}


@router.get("/bundle/sample")
async def perf_bundle_sample():
    """합성 표본 묶음 — 지어낸 숫자다. 자료 올리기가 꺼진 서버에서도 화면을 볼 수 있게."""
    start = time.time()
    view = await asyncio.to_thread(lambda: parse_bundle(build_sample_zip()))
    return {"success": True, "filename": "표본(합성 데이터)", "sample": True, "elapsed_ms": round((time.time() - start) * 1000), "view": view}


@router.post("/bundle")
async def perf_bundle(file: UploadFile = File(...)):
    """AWR 수집 결과(csv.zip) → 화면 정의(개요 · 부하 · 대기 · Top SQL · 메모리 · ASH)."""
    if not upload_enabled():
        return JSONResponse(status_code=403, content={"success": False, "error": "이 서버에서는 자료 올리기가 꺼져 있습니다. 고객 자료는 로컬에서만 다룹니다."})
    if not (file.filename or "").lower().endswith(".zip"):
        return JSONResponse(status_code=400, content={"success": False, "error": "zip 파일만 올릴 수 있습니다."})
    data = await file.read(MAX_ZIP_BYTES + 1)
    start = time.time()
    try:
        view = await asyncio.to_thread(parse_bundle, data)      # 압축 풀기 · 파싱은 동기 CPU 작업 — 이벤트 루프를 막지 않는다
    except BundleError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:      # 처음 보는 모양의 묶음 — 원인을 로그에 남기고 사용자에게는 종류만
        logger.exception("csv.zip 을 읽다 실패: %s", file.filename)
        return JSONResponse(status_code=500, content={"success": False, "error": f"묶음을 읽다 실패했습니다: {type(e).__name__}: {e}"})
    return {"success": True, "filename": file.filename, "sample": False, "elapsed_ms": round((time.time() - start) * 1000), "view": view}
