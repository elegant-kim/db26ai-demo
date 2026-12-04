"""⑥ DB성능관리 라우터 — /api/perf/* (1단계 2026-12-03, AWR HTML 여러 장 2026-12-04).

「1.분석」 에 넣은 자료를 읽어 화면 정의를 돌려준다. 자료 종류는 서버가 알아본다(app/perf_intake.py) —
AWR 수집 결과(csv.zip)는 app/perf_bundle.py, AWR HTML 리포트 여러 장은 app/perf_awrset.py 가 읽는다.
서버는 올린 파일을 남기지 않는다 — 응답 한 번에 화면 전체가 실리고, 브라우저가 들고 있다.

고객 자료 올리기는 `PERF_UPLOAD=on` 인 서버(로컬)에서만 된다. 꺼진 서버는 합성 표본만 보여 준다.
"""
import asyncio
import logging
import time

from fastapi import APIRouter, File, Request, UploadFile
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
from app.perf_kms import entry as kms_entry
from app.perf_kms import index as kms_index
from app.perf_kms import kms_dir, load_library, sample_library
from app.perf_kms import search as kms_search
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


# ── 참고-KMS — 지식 라이브러리. 콘텐츠는 저장소 밖 폴더(KMS_DIR)에 있고 이 컴퓨터의 브라우저에만 준다 ──────────

def _local(request: Request) -> bool:
    """이 컴퓨터에서 온 요청인가. 프록시를 거쳐 온 요청(X-Forwarded-For)은 주소가 loopback 이어도 아니다."""
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost") and not request.headers.get("x-forwarded-for")


async def _kms_lib(request: Request, sample: bool):
    """(라이브러리 또는 None, 연결되지 않은 까닭). 표본은 어느 서버에서나 열린다."""
    if sample:
        return sample_library(), ""
    root = kms_dir()
    if root is None:
        return None, "이 서버에는 지식 라이브러리 폴더가 연결되어 있지 않습니다. 라이브러리는 Mac 에서 띄운 앱에서 열립니다."
    if not _local(request):
        return None, "지식 라이브러리는 이 앱이 떠 있는 컴퓨터의 브라우저에서만 열립니다."
    return await asyncio.to_thread(load_library, root), ""


@router.get("/kms")
async def perf_kms(request: Request, sample: bool = False):
    """지식 라이브러리 색인 — 주제 트리(건수) · 종류별 건수 · 항목 머리말 · 용어. `sample=1` 이면 표본."""
    try:
        lib, reason = await _kms_lib(request, sample)
    except ValueError as e:
        return JSONResponse(status_code=500, content={"success": False, "connected": True, "error": str(e)})
    if lib is None:
        return {"success": True, "connected": False, "sample": False, "reason": reason}
    return {"success": True, **kms_index(lib)}


@router.get("/kms/search")
async def perf_kms_search(request: Request, q: str = "", sample: bool = False):
    """본문까지 찾기 — 낱말을 띄어 쓰면 모두 들어 있는 항목만. 용어도 같이 찾는다."""
    try:
        lib, reason = await _kms_lib(request, sample)
    except ValueError as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})
    if lib is None:
        return {"success": True, "connected": False, "q": q, "entries": [], "terms": [], "reason": reason}
    return {"success": True, "connected": True, **kms_search(lib, q[:200])}


@router.get("/kms/entry/{code}")
async def perf_kms_entry(code: str, request: Request, sample: bool = False):
    """항목 한 건 — 본문(Markdown) + 같이 볼 항목 + 이 글에 나오는 용어. 없는 코드는 404."""
    try:
        lib, reason = await _kms_lib(request, sample)
    except ValueError as e:
        return JSONResponse(status_code=500, content={"success": False, "error": str(e)})
    doc = kms_entry(lib, code) if lib else None
    if doc is None:
        return JSONResponse(status_code=404, content={"success": False, "error": reason or "항목을 찾을 수 없습니다."})
    return {"success": True, **doc}
