"""⑥ DB성능관리 라우터 — /api/perf/* (1단계 2026-12-03, AWR HTML 여러 장 · sar · EXAchk 2026-12-04).

「1.분석」 에 넣은 자료를 읽어 화면 정의를 돌려준다. 자료 종류는 서버가 알아본다(app/perf_intake.py) —
AWR 수집 결과(csv.zip)는 app/perf_bundle.py, AWR HTML 리포트 여러 장은 app/perf_awrset.py, 서버 자원 로그(sar.sh)는 app/perf_sar.py,
EXAchk 결과는 app/perf_exachk.py 가 읽는다. 정기 점검의 세 자료(AWR · sar · EXAchk)를 같이 넣으면 한 화면 정의로 모인다(2026-12-04).
서버는 올린 파일을 남기지 않는다 — 응답 한 번에 화면 전체가 실리고, 브라우저가 들고 있다. AWR 리포트의 「두 구간 비교」 는 구간을 바꿀 때
브라우저가 비교 재료(화면 정의의 `compare_input`)를 되돌려 보내 다시 계산한다(`POST /compare`, 2026-12-05 — app/perf_awrcmp.py).

자료 올리기는 `PERF_UPLOAD=on` 인 서버에서만 된다(Mac · 운영 VM). 꺼진 서버는 합성 표본만 보여 준다.

2.진단결과의 판정 기준(2026-12-06, 5단계): 지식 라이브러리를 볼 수 있는 요청(`_can_read_kms`)이면 참고-KMS 의 판정 기준(`library/판정기준.json`)을 코드의 기준에
덮어써 판정한다(app/perf_criteria.py) — 표본 · 자료 넣기 · 두 구간 비교 · 보고서가 모두 같은 `_criteria(request)` 를 탄다. 그 밖의 요청은 코드의 기준.
"""
import asyncio
import json
import logging
import re
import time
from functools import lru_cache
from itertools import chain
from urllib.parse import quote, urlsplit

import oracledb
from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.config import settings
from app.database import check_connection, get_pool, is_warming
from app.perf_awr_sample import build_sample_reports, build_urgent_reports
from app.perf_awrcmp import screen_compare
from app.perf_awrexa import EXA_VERIFIED_NOTE
from app.perf_awrset import AWR_BASIS, AWR_VERIFIED_NOTE, MAX_REPORTS, parse_awr_files
from app.perf_bundle import (
    MAX_ZIP_BYTES,
    PARSER_BASIS,
    VERIFIED_NOTE,
    BundleError,
    parse_bundle,
)
from app.perf_criteria import MAX_REFS, criteria_view, load_criteria, save_refs, save_rule
from app.perf_exachk import EXACHK_BASIS, EXACHK_VERIFIED_NOTE
from app.perf_exachk_sample import RUN as EXACHK_SAMPLE_RUN
from app.perf_exachk_sample import build_sample_exachk_zip
from app.perf_intake import MAX_UPLOAD_ZIP_BYTES, analyze_upload
from app.perf_kms import (
    MAX_ENTRY_BYTES,
    KmsWriteError,
    create_entry,
    create_term,
    delete_entry,
    delete_term,
    kms_dir,
    load_library,
    sample_library,
    sql_blocks,
    update_entry,
    update_term,
)
from app.perf_kms import entry as kms_entry
from app.perf_kms import index as kms_index
from app.perf_kms import search as kms_search
from app.perf_report import build_report, report_zip
from app.perf_rules import CODE, Criteria, narrow, use_criteria
from app.perf_sample import build_sample_zip
from app.perf_sar import SAR_BASIS, SAR_VERIFIED_NOTE
from app.perf_sar_sample import build_sample_sar_logs
from app.redact import redact

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/perf", tags=["perf"])

MAX_UPLOAD_FILES = 1000      # 한 요청의 파일 수 — 프레임워크(multipart)의 한도. 더 많으면 zip 으로 묶는다
UPLOAD_EXT = (".zip", ".html", ".htm", ".log", ".txt", ".json", ".csv")
MB = 1024 * 1024
MAX_COMPARE_BYTES = 64 * MB      # 두 구간 비교의 재료(리포트 3,000장이면 수 MB) — 이보다 크면 받지 않는다
MAX_REPORT_BYTES = 64 * MB       # 보고서 — 화면 정의(보고서가 쓰는 패널만) + 사람이 정한 것


def upload_enabled() -> bool:
    return settings.PERF_UPLOAD.strip().lower() == "on"


@router.get("/meta")
async def perf_meta():
    """자료 올리기가 켜져 있는지 · 한도 · 읽기가 기준으로 삼은 버전과 검증 상태(자료 종류별)."""
    return {"upload_enabled": upload_enabled(), "max_mb": MAX_ZIP_BYTES // MB, "max_upload_mb": MAX_UPLOAD_ZIP_BYTES // MB,
            "max_files": MAX_UPLOAD_FILES, "max_reports": MAX_REPORTS,
            "parser_basis": PARSER_BASIS, "verified_note": VERIFIED_NOTE, "awr_basis": AWR_BASIS, "awr_verified_note": AWR_VERIFIED_NOTE,
            "exa_verified_note": EXA_VERIFIED_NOTE,
            "sar_basis": SAR_BASIS, "sar_verified_note": SAR_VERIFIED_NOTE, "exachk_basis": EXACHK_BASIS, "exachk_verified_note": EXACHK_VERIFIED_NOTE}


def _hc_sample_files():
    """정기 점검 한 벌의 표본 — AWR 리포트 47장 · sar.sh 로그 3일 · EXAchk 결과 zip. 실제로 받는 모양 그대로(파일 여러 개 + zip)."""
    return chain(((n, h.encode()) for n, h in build_sample_reports()), build_sample_sar_logs(), [(f"{EXACHK_SAMPLE_RUN}.zip", build_sample_exachk_zip())])


SAMPLES = {      # kind → (이름, 화면 정의 만들기)
    "csv": ("표본 — AWR 수집 결과(합성 데이터)", lambda: parse_bundle(build_sample_zip())),
    "awr": ("표본 — AWR HTML 47장(합성 데이터)", lambda: parse_awr_files(build_sample_reports())),
    "hc": ("표본 — 정기 점검 한 벌: AWR 47장 · sar.sh 3일 · EXAchk(합성 데이터)", lambda: analyze_upload(_hc_sample_files())),
    "sar": ("표본 — sar.sh 로그 3일(합성 데이터)", lambda: analyze_upload(build_sample_sar_logs())),
    "exachk": ("표본 — EXAchk 결과(합성 데이터)", lambda: analyze_upload([(f"{EXACHK_SAMPLE_RUN}.zip", build_sample_exachk_zip())])),
    "urgent": ("표본 — 급한 AWR 분석: 정상 구간 · 문제 구간 리포트 8장(합성 데이터)",
               lambda: analyze_upload((n, h.encode()) for n, h in build_urgent_reports())),
}


@lru_cache(maxsize=len(SAMPLES) * 2)
def _sample_built(kind: str, cur: Criteria) -> tuple[str, dict, int]:
    start = time.time()
    name, build = SAMPLES[kind]
    with use_criteria(cur):
        view = build()
    return name, view, round((time.time() - start) * 1000)


def _sample(kind: str, cur: Criteria = CODE) -> tuple[str, dict, int]:
    """표본은 언제나 같은 것이 나온다(seed 고정) — 한 번 만들어 둔다. (이름, 화면 정의, 만드는 데 든 ms)
    판정(findings)은 기준 한 벌에 따라 다르다 — (종류, 기준)마다 만들어 둔다. 기준은 판(rev)이 바뀌면 다른 것이 된다."""
    return _sample_built(kind, cur)


async def _criteria(request: Request) -> Criteria:
    """이 요청의 판정에 쓸 기준 한 벌 — 지식 라이브러리를 볼 수 있는 요청이면 참고-KMS 의 판정 기준을 덮어쓴 것, 아니면 코드의 기준.
    판정 기준 파일이 깨졌어도 판정은 멈추지 않는다(그 규칙만 코드의 기준 — 참고-KMS › 판정 기준이 까닭을 보여 준다)."""
    root = kms_dir()
    if root is None or not _can_read_kms(request):
        return CODE
    try:
        cur, _ = await asyncio.to_thread(load_criteria, root)
    except (OSError, ValueError) as e:
        logger.warning("판정 기준을 읽지 못해 코드의 기준으로 판정한다: %s", e)
        return CODE
    return cur


def _judged(cur: Criteria, fn, *args):
    """fn(*args) 를 기준 한 벌로 — asyncio.to_thread 안에서 부른다(그 스레드의 문맥에만 건다)."""
    with use_criteria(cur):
        return fn(*args)


@router.get("/bundle/sample")
async def perf_bundle_sample(request: Request, kind: str = "csv"):
    """합성 표본(지어낸 숫자) — `kind`: csv(AWR 수집 결과, 기본) · awr(AWR HTML 47장) · hc(정기 점검 한 벌 — AWR · sar.sh · EXAchk) · sar · exachk ·
    urgent(급한 AWR 분석 — 정상 구간 · 문제 구간을 폴더 둘로). 모르는 값은 400.
    자료 올리기가 꺼진 서버에서도 화면을 볼 수 있게. 한 번 만들어 둔다."""
    if kind not in SAMPLES:
        return JSONResponse(status_code=400, content={"success": False, "error": f"모르는 표본입니다: {kind} — {' · '.join(SAMPLES)} 중 하나"})
    name, view, ms = await asyncio.to_thread(_sample, kind, await _criteria(request))
    return {"success": True, "filename": name, "sample": True, "elapsed_ms": ms, "view": view}


@router.post("/bundle")
async def perf_bundle(request: Request, file: UploadFile | None = File(None), files: list[UploadFile] | None = File(None),
                      ignored: list[str] | None = Form(None)):
    """받은 자료 → 화면 정의. 종류는 서버가 알아본다(app/perf_intake.py) — AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과는 섞어 넣으면 한 화면(정기 점검 한 벌), AWR 수집 결과(csv.zip)는 그것 하나만. 화면 정의에 `findings`(2.진단결과 — `{rules[], narrow, exachk[], suggest, note}`, 정본 app/perf_rules.py, csv.zip 에는 없다)가 실린다.

    `file` 하나 또는 `files` 여러 개(multipart), `ignored` = 브라우저가 읽지 않는 종류라 보내지 않은 파일 이름(「걸러 낸 것」 에 적는다).
    폴더째 넣으면 파일 이름에 그 안의 경로가 붙어 온다(`정상/awrrpt_1_…html`) — AWR 리포트를 폴더 둘로 나눠 넣었으면 두 구간 비교가 그 폴더로 구간을 가른다.
    서버는 파일을 남기지 않는다.
    """
    if not upload_enabled():
        return JSONResponse(status_code=403, content={"success": False, "error": "이 서버에서는 자료 올리기가 꺼져 있습니다. 표본만 볼 수 있습니다."})
    uploads = ([file] if file else []) + list(files or [])
    if not uploads:
        return JSONResponse(status_code=400, content={"success": False, "error": "파일이 없습니다."})
    bad = [u.filename for u in uploads if not (u.filename or "").lower().endswith(UPLOAD_EXT)]
    if bad:
        return JSONResponse(status_code=400, content={"success": False, "error": f"올릴 수 없는 파일입니다: {bad[0]} — AWR 리포트(.html) · sar.sh 로그(.log · .txt) · "
                                                                                 "EXAchk 결과(.zip · .json) · AWR 수집 결과(csv.zip)를 넣어 주세요."})

    def items():      # 디스크에 받아 둔 파일을 파일 객체 그대로 — 종류마다 필요한 만큼만 읽는다(수 GB 를 한꺼번에 메모리에 올리지 않는다)
        for u in uploads:
            u.file.seek(0)
            yield u.filename or "", u.file

    first = (uploads[0].filename or "").replace("\\", "/").rsplit("/", 1)[-1]      # 폴더째 넣으면 이름에 경로가 붙어 온다 — 이름표에는 파일 이름만
    label = first if len(uploads) == 1 else f"{first} 외 {len(uploads) - 1}개"
    start = time.time()
    try:
        view = await asyncio.to_thread(_judged, await _criteria(request), analyze_upload, items(), ignored or [])      # 압축 풀기 · 파싱은 동기 CPU 작업 — 이벤트 루프를 막지 않는다
    except BundleError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except Exception as e:      # 처음 보는 모양의 자료 — 원인을 로그에 남기고 사용자에게는 종류만
        logger.exception("올린 자료를 읽다 실패: %s", label)
        return JSONResponse(status_code=500, content={"success": False, "error": f"자료를 읽다 실패했습니다: {type(e).__name__}: {e}"})
    return {"success": True, "filename": label, "sample": False, "elapsed_ms": round((time.time() - start) * 1000), "view": view}


async def _read_capped(request: Request, limit: int) -> bytes | None:
    """요청 본문을 한도까지만 읽는다 — 넘으면 None(길이 머리줄이 없는 chunked 요청도)."""
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > limit:
        return None
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return bytes(body)


@router.post("/compare")
async def perf_compare(request: Request):
    """「두 구간 비교」 다시 계산 — 본문 {sample: 표본 종류} 또는 {input: 비교 재료}, a · b = [첫 자리, 끝 자리](정상 구간 · 문제 구간). 응답 `{success, screen, narrow}` — narrow = 같은 구간의 2.진단결과 두 구간 좁히기.
    서버는 올린 자료를 남기지 않는다 — 재료(화면 정의의 `compare_input`)는 브라우저가 들고 있다가 보낸다. 그래서 재료를 받는 것은
    자료 올리기가 켜진 서버에서만이고, 꺼진 서버는 표본만 비교한다(서버가 만들어 둔 것).
    응답 {success, screen, narrow} — narrow = 같은 두 구간을 2.진단결과의 「두 구간 좁히기」 로(app/perf_rules.py)."""
    raw = await _read_capped(request, MAX_COMPARE_BYTES)
    if raw is None:
        return JSONResponse(status_code=413, content={"success": False, "error": f"비교 재료가 너무 큽니다({MAX_COMPARE_BYTES // MB}MB 넘음)."})
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return JSONResponse(status_code=400, content={"success": False, "error": "본문이 JSON 이 아닙니다."})
    if not isinstance(data, dict):
        return JSONResponse(status_code=400, content={"success": False, "error": "본문은 {sample 또는 input, a, b} 입니다."})
    kind, inp = data.get("sample"), data.get("input")
    cur = await _criteria(request)
    if kind:
        if kind not in SAMPLES:
            return JSONResponse(status_code=400, content={"success": False, "error": f"모르는 표본입니다: {kind}"})
        _, view, _ = await asyncio.to_thread(_sample, kind, cur)
        inp = view.get("compare_input")
        if not inp:
            return JSONResponse(status_code=400, content={"success": False, "error": "이 표본에는 두 구간 비교가 없습니다 — AWR 리포트가 든 표본(awr · hc · urgent)만."})
    elif inp is not None:
        if not upload_enabled():
            return JSONResponse(status_code=403, content={"success": False, "error": "이 서버에서는 자료 올리기가 꺼져 있습니다 — 표본만 비교합니다."})
    else:
        return JSONResponse(status_code=400, content={"success": False, "error": "비교할 것이 없습니다 — sample 또는 input."})
    def both():
        sc = screen_compare(inp, data.get("a"), data.get("b"))
        with use_criteria(cur):
            return sc, narrow(inp, sc["compare"]["a"], sc["compare"]["b"])

    try:
        screen, nr = await asyncio.to_thread(both)
    except BundleError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, ZeroDivisionError) as e:      # 손댄 재료 · 다른 판의 재료
        logger.warning("두 구간 비교 재료가 맞지 않음: %s: %s", type(e).__name__, e)
        return JSONResponse(status_code=400, content={"success": False, "error": "비교 재료가 맞지 않습니다 — 자료를 다시 넣어 주세요."})
    return {"success": True, "screen": screen, "narrow": nr}


@router.post("/report")
async def perf_report(request: Request, format: str = ""):
    """3.보고서 — 본문 {sample: 표본 종류} 또는 {view: 화면 정의} + a? · b? · decisions · manual · exachk · options → 보고서 초안(Markdown · HTML · 차트 SVG, `?format=zip` 이면 묶어서). 넣은 자료(view)는 올리기가 켜진 서버에서만.
    view(넣은 자료)는 자료 올리기가 켜진 서버에서만 받고, 표본은 어디서나(서버가 만들어 둔 것 — a · b 를 주면 그 두 구간으로 다시 계산).
    decisions = {진단결과 id: adopt|reject}(좁히기는 그 구간의 결정만 브라우저가 골라 보낸다), manual = 직접 추가, exachk = {id: {pick, sev, online}},
    options = {type: hc|urgent, include: adopted|pending, alias, aliases{이름: 별칭}, extra[[말, 바꿀 말]], sql_text, title, memo, date}.
    응답 {success, title, type, md, html, charts[{file, title}], names, leftover, counts, elapsed_ms} — `?format=zip` 이면 보고서.md · 보고서.html ·
    charts/*.svg 를 묶은 zip. 서버는 만든 보고서를 남기지 않는다. 정본 app/perf_report.py."""
    t0 = time.perf_counter()
    raw = await _read_capped(request, MAX_REPORT_BYTES)
    if raw is None:
        return JSONResponse(status_code=413, content={"success": False, "error": f"보낸 자료가 너무 큽니다({MAX_REPORT_BYTES // MB}MB 넘음)."})
    try:
        data = json.loads(raw or b"{}")
    except ValueError:
        return JSONResponse(status_code=400, content={"success": False, "error": "본문이 JSON 이 아닙니다."})
    if not isinstance(data, dict):
        return JSONResponse(status_code=400, content={"success": False, "error": "본문은 {sample 또는 view, decisions, manual, exachk, options} 입니다."})
    kind, view = data.get("sample"), data.get("view")
    cur = await _criteria(request)
    if kind:
        if kind not in SAMPLES:
            return JSONResponse(status_code=400, content={"success": False, "error": f"모르는 표본입니다: {kind}"})
        _, view, _ = await asyncio.to_thread(_sample, kind, cur)
    elif view is not None:
        if not upload_enabled():
            return JSONResponse(status_code=403, content={"success": False, "error": "이 서버에서는 자료 올리기가 꺼져 있습니다 — 표본으로만 보고서를 만듭니다."})
        if not isinstance(view, dict):
            return JSONResponse(status_code=400, content={"success": False, "error": "화면 정의의 모양이 아닙니다."})
    else:
        return JSONResponse(status_code=400, content={"success": False, "error": "보고서를 만들 자료가 없습니다 — sample 또는 view."})
    a, b = data.get("a"), data.get("b")

    def work():
        v = view
        inp = v.get("compare_input")
        if inp and (a is not None or b is not None):        # 고른 두 구간으로 — 만들어 둔 표본은 고치지 않는다(얕은 복사)
            sc = screen_compare(inp, a, b)
            v = dict(v, screens=[sc if isinstance(x, dict) and x.get("id") == "compare" else x for x in v.get("screens") or []])
            if isinstance(v.get("findings"), dict):
                with use_criteria(cur):
                    v["findings"] = dict(v["findings"], narrow=narrow(inp, sc["compare"]["a"], sc["compare"]["b"]))
        rep = build_report(v, decisions=data.get("decisions"), manual=data.get("manual"), exachk=data.get("exachk"), options=data.get("options"))
        return rep, (report_zip(rep) if format == "zip" else None)

    try:
        rep, packed = await asyncio.to_thread(work)
    except BundleError as e:
        return JSONResponse(status_code=400, content={"success": False, "error": str(e)})
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, ZeroDivisionError) as e:      # 손댄 화면 정의 · 다른 판의 것
        logger.warning("보고서를 만들 수 없는 화면 정의: %s: %s", type(e).__name__, e)
        return JSONResponse(status_code=400, content={"success": False, "error": "화면 정의가 맞지 않습니다 — 자료를 다시 넣어 주세요."})
    if packed is not None:
        name = re.sub(r'[\\/:*?"<>|\s]+', "_", rep["title"]).strip("_")[:80] or "report"
        return Response(content=packed, media_type="application/zip",
                        headers={"Content-Disposition": f"attachment; filename=\"report.zip\"; filename*=UTF-8''{quote(name + '.zip')}"})
    return {"success": True, **{k: rep[k] for k in ("title", "type", "date", "md", "html", "names", "leftover", "counts")},
            "charts": [{"file": c["file"], "title": c["title"]} for c in rep["charts"]], "elapsed_ms": round((time.perf_counter() - t0) * 1000)}


# ── 참고-KMS — 지식 라이브러리. 콘텐츠는 저장소 밖 폴더(KMS_DIR)에 있다. 이 컴퓨터의 브라우저에만 주고, KMS_SHARE=on 인 서버(로그인 뒤의 운영 VM)는 누구에게나 읽기만 ──

def _local(request: Request) -> bool:
    """이 컴퓨터에서 온 요청인가. 프록시를 거쳐 온 요청(X-Forwarded-For)은 주소가 loopback 이어도 아니다."""
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost") and not request.headers.get("x-forwarded-for")


def _kms_shared() -> bool:
    """이 서버의 지식 라이브러리가 다른 컴퓨터에도 보이는 복사본인가 — 그러면 읽기만 된다(고치는 곳은 Mac 하나)."""
    return settings.KMS_SHARE.strip().lower() == "on"


def _can_read_kms(request: Request) -> bool:
    return _kms_shared() or _local(request)


def _can_edit_kms(request: Request) -> bool:
    return not _kms_shared() and _local(request) and _local_page(request)


async def _kms_lib(request: Request, sample: bool):
    """(라이브러리 또는 None, 연결되지 않은 까닭). 표본은 어느 서버에서나 열린다."""
    if sample:
        return sample_library(), ""
    root = kms_dir()
    if root is None:
        return None, "이 서버에는 지식 라이브러리 폴더가 연결되어 있지 않습니다. 라이브러리는 Mac 에서 띄운 앱에서 열립니다."
    if not _can_read_kms(request):
        return None, "지식 라이브러리는 이 앱이 떠 있는 컴퓨터의 브라우저에서만 열립니다."
    return await asyncio.to_thread(load_library, root), ""


@router.get("/kms")
async def perf_kms(request: Request, sample: bool = False):
    """지식 라이브러리 색인 — 주제 트리(건수) · 종류별 건수 · 항목 머리말 · 용어. `sample=1` 이면 표본, `shared` = 다른 컴퓨터에도 보이는 복사본인 서버(읽기만)."""
    try:
        lib, reason = await _kms_lib(request, sample)
    except ValueError as e:
        return JSONResponse(status_code=500, content={"success": False, "connected": True, "error": str(e)})
    if lib is None:
        return {"success": True, "connected": False, "sample": False, "shared": _kms_shared(), "reason": reason}
    # 고치기는 실제 라이브러리를 이 컴퓨터의 주소로 열었을 때만 — 쓰기 API 가 같은 것을 다시 본다(_write_guard)
    return {"success": True, **kms_index(lib), "shared": _kms_shared(), "editable": not lib["sample"] and _can_edit_kms(request)}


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


# ── 참고-KMS 쓰기 — 앱에서 항목 · 용어를 쓰고 고친다(2026-12-04). 이 Mac 의 브라우저에서만 ──────────────
_LOCAL_NAMES = ("localhost", "127.0.0.1", "::1")
SQL_CHECK_TIMEOUT = 30


def _local_page(request: Request) -> bool:
    """페이지가 이 컴퓨터의 주소로 열렸나 — Host 와 Origin(있으면)의 이름이 localhost · 127.0.0.1 · ::1.
    다른 사이트가 이 Mac 의 브라우저를 시켜 보내는 요청과, 제 이름을 127.0.0.1 로 풀어 같은 출처인 척하는 요청(DNS 재바인딩)을 막는다."""
    host = urlsplit("//" + request.headers.get("host", "")).hostname or ""
    origin = request.headers.get("origin")
    return host in _LOCAL_NAMES and (origin is None or (urlsplit(origin).hostname or "") in _LOCAL_NAMES)


def _write_guard(request: Request) -> JSONResponse | None:
    def deny(msg: str) -> JSONResponse:
        return JSONResponse(status_code=403, content={"success": False, "error": msg})
    if kms_dir() is None:
        return deny("이 서버에는 지식 라이브러리 폴더가 연결되어 있지 않습니다 — 고치기는 Mac 에서 띄운 앱에서 합니다.")
    if _kms_shared():
        return deny("이 서버의 지식 라이브러리는 복사본이라 읽기만 됩니다 — 고치기는 Mac 에서 띄운 앱에서 합니다.")
    if not _local(request):
        return deny("지식 라이브러리는 이 앱이 떠 있는 컴퓨터의 브라우저에서만 고칠 수 있습니다.")
    if not _local_page(request):
        return deny("다른 사이트에서 온 요청은 받지 않습니다.")
    return None


async def _kms_write(request: Request, fn, *args):
    if (denied := _write_guard(request)) is not None:
        return denied
    try:
        result = await asyncio.to_thread(fn, kms_dir(), *args)
    except KmsWriteError as e:
        return JSONResponse(status_code=e.status, content={"success": False, "error": str(e), **e.extra})
    except (OSError, ValueError) as e:     # 디스크 · 권한 · 깨진 library.json
        logger.warning("지식 라이브러리에 쓰지 못했다(%s): %s", getattr(fn, "__name__", "?"), e)
        return JSONResponse(status_code=500, content={"success": False, "error": f"파일을 쓰지 못했습니다 — {e}"})
    return {"success": True, **result}


class KmsEntryBody(BaseModel):
    title: str = Field("", max_length=400)
    kind: str = Field("", max_length=20)
    topic: str = Field("", max_length=80)
    summary: str = Field("", max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=80)
    basis: str = Field("", max_length=200)
    needs: str = Field("", max_length=200)
    related: list[str] = Field(default_factory=list, max_length=80)
    body: str = Field("", max_length=MAX_ENTRY_BYTES)
    draft: bool = False
    base: str = Field("", max_length=40)      # 편집기가 연 판(rev). 새 항목에는 없다
    force: bool = False                        # 그사이 바뀌었어도 쓴다 — 바뀐 글은 _지난판 에 남는다


class KmsTermBody(BaseModel):
    model_config = ConfigDict(populate_by_name=True)
    term: str = Field("", max_length=200)
    aliases: list[str] = Field(default_factory=list, max_length=40)
    definition: str = Field("", alias="def", max_length=2000)
    topic: str = Field("", max_length=80)
    see: list[str] = Field(default_factory=list, max_length=40)
    original: str = Field("", max_length=200)  # 고칠 때 — 고치기 전의 용어 이름
    base: str = Field("", max_length=40)
    force: bool = False

    def row(self) -> dict:
        return {"term": self.term, "aliases": self.aliases, "def": self.definition, "topic": self.topic, "see": self.see}


class KmsSqlBody(BaseModel):
    body: str = Field("", max_length=MAX_ENTRY_BYTES)


@router.post("/kms/entry")
async def perf_kms_entry_create(request: Request, data: KmsEntryBody):
    """새 항목 — 코드는 서버가 정한다(주제 코드 대문자 + 다음 번호). 초안(draft)이면 요약 · 기준 버전 · 본문이 비어도 된다."""
    return await _kms_write(request, create_entry, data.model_dump())


@router.put("/kms/entry/{code}")
async def perf_kms_entry_update(code: str, request: Request, data: KmsEntryBody):
    """항목 고치기 — base(편집기가 연 판)가 지금 파일과 다르면 409(conflict). 고치기 전 글은 _지난판 에 남는다."""
    return await _kms_write(request, update_entry, code, data.model_dump(), data.base, data.force)


@router.delete("/kms/entry/{code}")
async def perf_kms_entry_delete(code: str, request: Request, base: str = "", force: bool = False):
    """항목 지우기 — 글은 _지난판 에 남기고 이 항목을 가리키던 연결(항목의 related · 용어의 see)도 걷는다."""
    return await _kms_write(request, delete_entry, code, base, force)


@router.post("/kms/term")
async def perf_kms_term_create(request: Request, data: KmsTermBody):
    """새 용어 — 같은 주제의 용어가 가장 많은 파일 끝에(없으면 terms/추가.json)."""
    return await _kms_write(request, create_term, data.row())


@router.put("/kms/term")
async def perf_kms_term_update(request: Request, data: KmsTermBody):
    """용어 고치기 — original(고치기 전 이름)의 줄을 바꾼다. base 가 지금과 다르면 409."""
    return await _kms_write(request, update_term, data.original or data.term, data.row(), data.base, data.force)


@router.delete("/kms/term")
async def perf_kms_term_delete(request: Request, term: str, base: str = "", force: bool = False):
    """용어 지우기 — 그 용어 파일의 지우기 전 모습은 _지난판/_용어 에 남는다. base 가 지금과 다르면 409."""
    return await _kms_write(request, delete_term, term, base, force)


async def _parse_all(pool, blocks: list[dict]) -> None:
    async with pool.acquire() as conn:
        for b in blocks:
            try:
                async with conn.cursor() as cur:
                    await cur.parse(b["sql"])
                b["status"] = "ok"
            except oracledb.DatabaseError as e:   # 구문 오류가 곧 결과다
                b["status"], b["error"] = "fail", redact(str(e).split("\n")[0][:200])


@router.post("/kms/check-sql")
async def perf_kms_check_sql(request: Request, data: KmsSqlBody):
    """본문의 ```sql 블록을 DB 에서 구문 검사한다 — SELECT · WITH 만 parse 하고 실행하지 않는다.
    DB 에 닿지 않으면(현장 · 기동 직후) checked=false 와 까닭. 검사하지 못해도 저장은 된다."""
    if (denied := _write_guard(request)) is not None:
        return denied
    blocks = sql_blocks(data.body)
    todo = [b for b in blocks if b["check"]]
    reason = ""
    if todo:
        pool = await get_pool()
        if pool is None:
            reason = "DB 에 닿지 않아 검사하지 못했습니다 — 네트워크가 없는 곳에서는 검사 없이 저장합니다."
        elif is_warming():      # 워밍이 커넥션을 다 쥐고 있다 — 기다리면 1분쯤
            reason = "DB 연결을 준비하는 중입니다(서버를 띄우고 1분쯤) — 잠시 뒤 다시 눌러 주세요."
        elif not await check_connection():
            reason = "DB 에 닿지 않아 검사하지 못했습니다 — 네트워크가 없는 곳에서는 검사 없이 저장합니다."
        else:
            try:
                await asyncio.wait_for(_parse_all(pool, todo), SQL_CHECK_TIMEOUT)
            except (TimeoutError, oracledb.Error) as e:
                logger.warning("지식 라이브러리 SQL 검사 중단: %s", redact(str(e)) or type(e).__name__)
                reason = f"검사를 끝내지 못했습니다 — {redact(str(e)) or f'{SQL_CHECK_TIMEOUT}초 안에 끝나지 않았다'}"
    for b in blocks:
        b.pop("sql", None)
        b.setdefault("status", "unchecked")
    count = {s: sum(1 for b in blocks if b["status"] == s) for s in ("ok", "fail", "skip", "unchecked")}
    return {"success": True, "checked": not reason and not count["unchecked"], "reason": reason, "blocks": blocks, **count}


# ── 참고-KMS › 판정 기준(2026-12-06, 5단계) — 2.진단결과의 규칙이 코드의 기본 대신 쓰는 선. 고치기는 항목 쓰기와 같은 문을 지난다 ──────

@router.get("/criteria")
async def perf_criteria(request: Request):
    """판정 기준 — 규칙마다 코드의 기본 · 참고-KMS 에서 바꾼 것 · 지금 쓰는 기준 · 같이 볼 항목 · 권고(앱 · 보고서)와 적용하지 않은 기준, 판(rev). 라이브러리가 없거나 볼 수 없는 요청이면 코드의 기준만(connected=false)."""
    root, reason = kms_dir(), ""
    if root is None:
        reason = "이 서버에는 지식 라이브러리 폴더가 연결되어 있지 않습니다 — 코드의 기본 기준만 보입니다. 기준을 고치는 것은 Mac 에서 띄운 앱에서 합니다."
    elif not _can_read_kms(request):
        root, reason = None, "참고-KMS 의 판정 기준은 이 앱이 떠 있는 컴퓨터의 브라우저에서만 열립니다 — 코드의 기본 기준만 보입니다."
    try:
        return await asyncio.to_thread(criteria_view, root, editable=_can_edit_kms(request), reason=reason)
    except (OSError, ValueError) as e:      # 깨진 library.json 은 load_criteria 가 받아 둔다 — 여기는 디스크 · 권한
        logger.warning("판정 기준을 읽지 못했다: %s", e)
        return JSONResponse(status_code=500, content={"success": False, "error": f"판정 기준을 읽지 못했습니다 — {e}"})


class CriteriaRuleBody(BaseModel):
    entry: dict | None = None                  # {lines[], basis, memo, see[], advice, report_advice} — None 이면 코드의 기본으로
    base: str = Field("", max_length=40)       # 화면이 연 판(rev). 파일이 아직 없으면 ""
    force: bool = False


class CriteriaRefsBody(BaseModel):
    refs: list[dict] = Field(default_factory=list, max_length=MAX_REFS * 5)      # 한도 검사는 perf_criteria 가 글로 답한다
    base: str = Field("", max_length=40)
    force: bool = False


@router.put("/criteria/rule/{rule}")
async def perf_criteria_rule(rule: str, request: Request, data: CriteriaRuleBody):
    """규칙 하나의 판정 기준 고치기 — entry 가 null 이면 코드의 기본으로. 틀리면 400 {errors[]}(한 번에 전부), base 가 지금 파일과 다르면 409(conflict). 고치기 전 파일은 _지난판/_판정기준 에."""
    return await _kms_write(request, save_rule, rule, data.entry, data.base, data.force)


@router.put("/criteria/refs")
async def perf_criteria_refs(request: Request, data: CriteriaRefsBody):
    """적용하지 않은 기준(받은 자료에 있지만 규칙이 없거나 잰 것이 달라 판정에 쓰지 않는 것) — 목록을 통째로 쓴다. base 가 지금과 다르면 409."""
    return await _kms_write(request, save_refs, data.refs, data.base, data.force)
