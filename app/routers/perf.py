"""⑥ DB성능관리 라우터 — /api/perf/* (1단계 2026-12-03, AWR HTML 여러 장 2026-12-04).

「2.분석」 에 넣은 자료를 읽어 화면 정의를 돌려준다. 자료 종류는 서버가 알아본다(app/perf_intake.py) —
AWR 수집 결과(csv.zip)는 app/perf_bundle.py, AWR HTML 리포트 여러 장은 app/perf_awrset.py 가 읽는다.
서버는 올린 파일을 남기지 않는다 — 응답 한 번에 화면 전체가 실리고, 브라우저가 들고 있다.

고객 자료 올리기는 `PERF_UPLOAD=on` 인 서버(로컬)에서만 된다. 꺼진 서버는 합성 표본만 보여 준다.
"""
import asyncio
import logging
import time

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from app.config import settings
from app.perf_awr_sample import build_sample_reports
from app.perf_awrset import AWR_BASIS, AWR_VERIFIED_NOTE, MAX_REPORTS, parse_awr_files
from app.perf_bundle import (
    MAX_FILE_BYTES,
    MAX_ZIP_BYTES,
    PARSER_BASIS,
    VERIFIED_NOTE,
    BundleError,
    parse_bundle,
)
from app.perf_intake import analyze_upload
from app.perf_sample import build_sample_zip

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/perf", tags=["perf"])

MAX_UPLOAD_FILES = 1000      # 한 요청의 파일 수 — 프레임워크(multipart)의 한도. 더 많으면 zip 으로 묶는다


def upload_enabled() -> bool:
    return settings.PERF_UPLOAD.strip().lower() == "on"


@router.get("/meta")
async def perf_meta():
    """자료 올리기가 켜져 있는지 · 한도 · 읽기가 기준으로 삼은 버전과 검증 상태(자료 종류별)."""
    return {"upload_enabled": upload_enabled(), "max_mb": MAX_ZIP_BYTES // 1024 // 1024, "max_files": MAX_UPLOAD_FILES, "max_reports": MAX_REPORTS,
            "parser_basis": PARSER_BASIS, "verified_note": VERIFIED_NOTE, "awr_basis": AWR_BASIS, "awr_verified_note": AWR_VERIFIED_NOTE}


@router.get("/bundle/sample")
async def perf_bundle_sample(kind: str = "csv"):
    """합성 표본 — 지어낸 숫자다. 자료 올리기가 꺼진 서버에서도 화면을 볼 수 있게. `kind`: csv(AWR 수집 결과, 기본) · awr(AWR HTML 여러 장)."""
    start = time.time()
    if kind == "awr":
        view = await asyncio.to_thread(lambda: parse_awr_files(build_sample_reports()))
        name = "표본 — AWR HTML 47장(합성 데이터)"
    else:
        view = await asyncio.to_thread(lambda: parse_bundle(build_sample_zip()))
        name = "표본 — AWR 수집 결과(합성 데이터)"
    return {"success": True, "filename": name, "sample": True, "elapsed_ms": round((time.time() - start) * 1000), "view": view}


@router.post("/bundle")
async def perf_bundle(file: UploadFile | None = File(None), files: list[UploadFile] | None = File(None)):
    """받은 자료 → 화면 정의. 종류는 서버가 알아본다(app/perf_intake.py): AWR 수집 결과(csv.zip) · AWR HTML 리포트 여러 장(.html 들 또는 그 zip).

    `file` 하나 또는 `files` 여러 개(multipart). 서버는 파일을 남기지 않는다.
    """
    if not upload_enabled():
        return JSONResponse(status_code=403, content={"success": False, "error": "이 서버에서는 자료 올리기가 꺼져 있습니다. 고객 자료는 로컬에서만 다룹니다."})
    uploads = ([file] if file else []) + list(files or [])
    if not uploads:
        return JSONResponse(status_code=400, content={"success": False, "error": "파일이 없습니다."})
    bad = [u.filename for u in uploads if not (u.filename or "").lower().endswith((".zip", ".html", ".htm", ".log", ".txt", ".json", ".csv"))]
    if bad:
        return JSONResponse(status_code=400, content={"success": False, "error": f"올릴 수 없는 파일입니다: {bad[0]} — zip 또는 AWR HTML 리포트(.html)를 올려 주세요."})

    def items():      # 디스크에 받아 둔 파일을 하나씩 꺼낸다 — 수백 MB 를 한꺼번에 메모리에 올리지 않는다
        for u in uploads:
            cap = MAX_ZIP_BYTES if (u.filename or "").lower().endswith(".zip") else MAX_FILE_BYTES
            u.file.seek(0)
            yield u.filename or "", u.file.read(cap + 1)

    label = uploads[0].filename if len(uploads) == 1 else f"{uploads[0].filename} 외 {len(uploads) - 1}개"
    start = time.time()
    try:
        view = await asyncio.to_thread(analyze_upload, items())      # 압축 풀기 · 파싱은 동기 CPU 작업 — 이벤트 루프를 막지 않는다
    except BundleError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:      # 처음 보는 모양의 자료 — 원인을 로그에 남기고 사용자에게는 종류만
        logger.exception("올린 자료를 읽다 실패: %s", label)
        return JSONResponse(status_code=500, content={"success": False, "error": f"자료를 읽다 실패했습니다: {type(e).__name__}: {e}"})
    return {"success": True, "filename": label, "sample": False, "elapsed_ms": round((time.time() - start) * 1000), "view": view}
