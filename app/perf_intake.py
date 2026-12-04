"""⑥ DB성능관리 › 1.분석 — 자료 넣기의 첫 단계: **무엇을 받았는지 알아본다** (2026-12-04).

끌어다 놓은 파일을 종류별 읽기로 넘긴다. 사용자는 종류를 고르지 않는다.
  · zip 하나, 안에 `csv/db/…`      → AWR 수집 결과(csv.zip)                — app/perf_bundle.py
  · zip 하나, 안에 `.html`          → AWR HTML 리포트 여러 장(스냅샷마다 한 장) — app/perf_awrset.py
  · `.html` 여러 개(zip 이 섞여도 됨) → 위와 같다
sar 로그 · EXAchk 결과는 다음 조각에서 여기에 더한다 — 지금은 "아직 읽지 않는 종류" 로 걸러 내고 그 사실을 화면에 적는다.
"""
from __future__ import annotations

import io
import zipfile
from collections.abc import Iterable, Iterator
from itertools import chain

from app.perf_awrset import iter_zip_html, parse_awr_files
from app.perf_bundle import MAX_ZIP_BYTES, BundleError, parse_bundle

_HTML = (".html", ".htm")
EXTERNAL_CSV_NOTE = "외부 분석 프로그램의 결과(CSV)로 보인다. 이 종류는 아직 읽지 못한다 — CSV 한 벌의 모양을 확인한 뒤 만든다"


def _zip_names(data: bytes) -> list[str]:
    if len(data) > MAX_ZIP_BYTES:
        raise BundleError(f"zip 이 너무 큽니다(최대 {MAX_ZIP_BYTES // 1024 // 1024}MB). 기간을 나눠 묶어 주세요.")
    try:
        return [n.replace("\\", "/") for n in zipfile.ZipFile(io.BytesIO(data)).namelist()]
    except zipfile.BadZipFile as e:
        raise BundleError("zip 파일이 아닙니다.") from e


def _is_csv_bundle(names: list[str]) -> bool:
    return any("csv/db/" in n and n.lower().endswith(".csv") for n in names)


def analyze_upload(files: Iterable[tuple[str, bytes]]) -> dict:
    """(파일 이름, 내용) 들 → 화면 정의. 내용은 하나씩 꺼내 쓰고 버린다(제너레이터를 넘겨도 된다)."""
    it = iter(files)
    first = next(it, None)
    if first is None:
        raise BundleError("파일이 없습니다.")
    name, data = first
    second = next(it, None)
    if second is None and name.lower().endswith(".zip"):
        names = _zip_names(data)
        if _is_csv_bundle(names):
            return parse_bundle(data)
        if any(n.lower().endswith(_HTML) for n in names):
            return parse_awr_files(iter_zip_html(data))
        raise BundleError("알아볼 수 있는 자료가 없습니다 — zip 안에 AWR 수집 결과(csv/db/…)나 AWR HTML 리포트(.html)가 있어야 합니다.")

    skipped: list[tuple[str, str]] = []
    csvs = 0

    def htmls() -> Iterator[tuple[str, bytes]]:
        nonlocal csvs
        head = [first] if second is None else [first, second]
        for n, d in chain(head, it):          # 나머지는 하나씩 — 300MB 를 한꺼번에 올리지 않는다
            low = n.lower()
            if low.endswith(_HTML):
                yield n, d
            elif low.endswith(".zip"):
                if _is_csv_bundle(_zip_names(d)):
                    raise BundleError(f"AWR 수집 결과(csv.zip)는 그것 하나만 따로 올려 주세요 — {n}")
                yield from iter_zip_html(d)
            elif low.endswith(".csv"):      # 외부 분석 프로그램이 뽑은 CSV — 모양을 확인한 뒤 읽는다(설계서 07 §9). 지금은 적어만 둔다
                csvs += 1
                skipped.append((n, EXTERNAL_CSV_NOTE))
            else:
                skipped.append((n, "아직 읽지 않는 종류의 파일(sar 로그 · EXAchk 결과는 다음 단계에서 읽는다)"))

    try:
        return parse_awr_files(htmls(), skipped)
    except BundleError:
        if csvs and csvs == len(skipped):      # CSV 만 넣었다 — "AWR 리포트가 없다" 보다 무슨 일인지를 말해 준다
            raise BundleError(f"CSV 파일 {csvs}개를 받았습니다 — {EXTERNAL_CSV_NOTE}") from None
        raise
