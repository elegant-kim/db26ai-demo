"""⑥ DB성능관리 › 1.분석 — 자료 넣기의 첫 단계: **무엇을 받았는지 알아보고, 종류마다 읽어 한 화면으로 모은다** (2026-12-04).

사용자는 종류를 고르지 않는다. 파일 · 폴더 · zip(zip 안의 zip 도 두 겹까지)을 그대로 넣으면 여기서 나눈다:
  · zip 하나, 안에 `csv/db/…`               → AWR 수집 결과(csv.zip)          — app/perf_bundle.py (이것만 따로 — 다른 자료와 섞지 않는다)
  · `.html`                                  → AWR HTML 리포트(스냅샷마다 한 장) — app/perf_awrset.py
  · sar.sh 로그(이름이 아니라 내용으로)        → 서버 자원                        — app/perf_sar.py
  · EXAchk 결과 zip · 그 안의 upload/*.json   → EXAchk                           — app/perf_exachk.py
정기 점검(Health Check)은 이 셋(AWR · sar · EXAchk)을 같이 받는다 — 둘 이상이면 개요 한 장에 자료마다의 요약을 모으고 화면을 이어 붙인다.
AWR 만 넣으면 예전 화면 그대로다. 읽지 않는 것(외부 분석 프로그램의 CSV · 스크립트 · 문서 …)은 버리지 않고 「읽으면서 걸러 낸 것」 에 적는다.
파일은 하나씩 읽고 버린다 — 큰 zip 은 내용(bytes)이 아니라 파일 객체로 받아 필요한 항목만 꺼낸다.
"""
from __future__ import annotations

import io
import re
import tempfile
import zipfile
from collections.abc import Iterable
from itertools import chain
from typing import BinaryIO

from app.perf_awrset import AWR_BASIS, AWR_VERIFIED_NOTE, AwrReader, AwrSet, awr_part, build_awr_view
from app.perf_bundle import MAX_FILE_BYTES, MAX_ZIP_BYTES, BundleError, merge_names, p_table, parse_bundle
from app.perf_exachk import EXACHK_BASIS, EXACHK_VERIFIED_NOTE, MAX_JSON_BYTES, ExachkSet, exachk_part
from app.perf_rules import findings_view
from app.perf_sar import MAX_LOG_BYTES, SAR_BASIS, SAR_VERIFIED_NOTE, SarSet, looks_like_sar, sar_part

Source = bytes | BinaryIO

_HTML = (".html", ".htm")
_JUNK = (".ds_store", "thumbs.db", "desktop.ini")
MAX_UPLOAD_ZIP_BYTES = 4 * 1024 ** 3      # 올린 zip 하나(디스크에 받아 둔 것을 파일 객체로 연다)
MAX_INNER_ZIP_BYTES = 2 * 1024 ** 3       # zip 안의 zip — 임시 파일로 꺼내 연다
MAX_ZIP_ENTRIES = 50_000
MAX_DEPTH = 2                             # zip 안의 zip 까지
SNIFF = 64 * 1024                         # 내용으로 알아볼 때 읽는 앞부분
MAX_NOTES = 40

EXTERNAL_CSV_NOTE = "외부 분석 프로그램의 결과(CSV)로 보인다. 이 종류는 아직 읽지 못한다 — CSV 한 벌의 모양을 확인한 뒤 만든다"
UNKNOWN_NOTE = "알아보지 못한 파일 — AWR 리포트(.html) · sar.sh 로그 · EXAchk 결과가 아니다"
PART_TITLE = {"awr": "AWR", "sar": "서버 자원(sar.sh)", "exachk": "EXAchk"}
BASIS = {"awr": (AWR_BASIS, AWR_VERIFIED_NOTE), "sar": (SAR_BASIS, SAR_VERIFIED_NOTE), "exachk": (EXACHK_BASIS, EXACHK_VERIFIED_NOTE)}


# ── 파일 다루기 ───────────────────────────────────────────────────────

def _read(src: Source, cap: int) -> bytes:
    """cap + 1 바이트까지 — 넘었는지는 부르는 쪽이 길이로 본다."""
    if isinstance(src, (bytes, bytearray)):
        return bytes(src[: cap + 1])
    return src.read(cap + 1)


def _open_zip(name: str, src: Source) -> zipfile.ZipFile:
    if isinstance(src, (bytes, bytearray)):
        size = len(src)
        src = io.BytesIO(src)
    else:
        src.seek(0, io.SEEK_END)
        size = src.tell()
        src.seek(0)
    if size > MAX_UPLOAD_ZIP_BYTES:
        raise BundleError(f"zip 이 너무 큽니다({size // 1024 ** 2:,}MB, 최대 {MAX_UPLOAD_ZIP_BYTES // 1024 ** 2:,}MB): {name}")
    try:
        return zipfile.ZipFile(src)
    except zipfile.BadZipFile as e:
        raise BundleError(f"zip 파일이 아닙니다: {name}") from e


def _members(zf: zipfile.ZipFile) -> list[tuple[zipfile.ZipInfo, str]]:
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_ZIP_ENTRIES:
        raise BundleError(f"zip 안의 파일이 너무 많습니다({len(infos):,}개).")
    return [(i, i.filename.replace("\\", "/")) for i in infos]


def _is_csv_bundle(names: Iterable[str]) -> bool:
    return any("csv/db/" in n and n.lower().endswith(".csv") for n in names)


_EXA_ANCHOR = re.compile(r"(?:^|/)upload/(?:exachk_summary\.json|[^/]*_exachk_results\.json)$", re.I)


def _exachk_roots(names: list[str]) -> list[str]:
    """zip 안의 EXAchk 결과 폴더(…/upload/ 의 윗 폴더). 그 아래의 log · outfiles · HTML 리포트는 EXAchk 의 부속이라 읽지도 적지도 않는다."""
    roots = {n[: n.lower().rfind("upload/")] for n in names if _EXA_ANCHOR.search(n)}
    return sorted(roots, key=len, reverse=True)


def _spool(fh: BinaryIO, cap: int) -> BinaryIO | None:
    """zip 안의 zip → 임시 파일(작으면 메모리). cap 을 넘으면 None."""
    tmp = tempfile.SpooledTemporaryFile(max_size=64 * 1024 * 1024)
    copied = 0
    while chunk := fh.read(1024 * 1024):
        copied += len(chunk)
        if copied > cap:
            tmp.close()
            return None
        tmp.write(chunk)
    tmp.seek(0)
    return tmp


# ── 모으기 ───────────────────────────────────────────────────────────

class _Collector:
    """받은 파일을 하나씩 종류별 읽기로 넘긴다."""

    def __init__(self):
        self.awr = AwrReader()
        self.sar = SarSet()
        self.exa = ExachkSet()
        self.skipped: list[tuple[str, str]] = []
        self.csvs = 0
        self.seen = 0

    def add(self, name: str, src: Source, depth: int = 0, group: str = "", where: str = "") -> None:
        """`where` = 이 파일을 담은 zip 의 경로(맨 위 파일은 빈 값). 그것까지 붙인 경로로 AWR 리포트의 폴더를 안다 — 두 구간 비교가 폴더로 구간을 가른다."""
        path = name.replace("\\", "/")
        base = path.rsplit("/", 1)[-1]
        low = base.lower()
        if not base or low in _JUNK or base.startswith("._") or "__MACOSX/" in path:
            return
        full = f"{where}/{path}" if where else path
        if low.endswith(".zip"):              # zip 은 그릇 — 안의 파일을 센다
            self._zip(base, src, depth, full)
            return
        self.seen += 1
        if low.endswith(_HTML):
            self.awr.add(full, _read(src, MAX_FILE_BYTES))
        elif low.endswith(".json"):
            data = _read(src, MAX_JSON_BYTES)
            if len(data) > MAX_JSON_BYTES:
                self.skipped.append((base, f"JSON 이 너무 크다(최대 {MAX_JSON_BYTES // 1024 // 1024}MB)"))
            elif not self.exa.add(path, data, group):
                self.skipped.append((base, "EXAchk 결과가 아닌 JSON — 읽지 않았다"))
        elif low.endswith(".csv"):            # 외부 분석 프로그램이 뽑은 CSV — 모양을 확인한 뒤 읽는다(설계서 07 §9). 지금은 적어만 둔다
            self.csvs += 1
            self.skipped.append((base, EXTERNAL_CSV_NOTE))
        else:                                 # 이름이 아니라 내용으로 — sar.sh 로그는 .log · .txt · 확장자 없음 무엇이든 온다
            head = _read(src, SNIFF - 1)
            if not looks_like_sar(head):
                self.skipped.append((base, UNKNOWN_NOTE))
                return
            data = bytes(src[: MAX_LOG_BYTES + 1]) if isinstance(src, (bytes, bytearray)) else head + src.read(MAX_LOG_BYTES + 1 - len(head))
            if len(data) > MAX_LOG_BYTES:
                self.skipped.append((base, f"sar.sh 로그가 너무 크다(최대 {MAX_LOG_BYTES // 1024 // 1024}MB) — 날짜별로 나눠 넣어 주세요"))
            else:
                self.sar.add(base, data)

    def _zip(self, base: str, src: Source, depth: int, where: str = "") -> None:
        if depth >= MAX_DEPTH:
            self.skipped.append((base, "zip 안의 zip 안의 zip — 두 겹까지만 연다"))
            return
        zf = _open_zip(base, src)
        members = _members(zf)
        names = [n for _, n in members]
        if _is_csv_bundle(names):
            raise BundleError(f"AWR 수집 결과(csv.zip)는 그것 하나만 따로 올려 주세요 — {base}")
        roots = _exachk_roots(names)
        self.seen += len(roots)               # EXAchk 결과 한 벌 = 한 건(안의 log · outfiles 는 세지 않는다)
        for info, n in members:
            if "__MACOSX/" in n:
                continue
            root = next((r for r in roots if n.startswith(r)), None)
            if root is not None:             # EXAchk 결과 폴더 — upload/ 의 JSON 만
                if n.startswith(root + "upload/") and n.lower().endswith(".json") and n.count("/") == root.count("/") + 1:
                    with zf.open(info) as fh:
                        data = fh.read(MAX_JSON_BYTES + 1)
                    if len(data) <= MAX_JSON_BYTES:
                        self.exa.add(n, data, group=f"{base}:{root}")
                continue
            with zf.open(info) as fh:
                if n.lower().endswith(".zip"):
                    tmp = _spool(fh, MAX_INNER_ZIP_BYTES)
                    if tmp is None:
                        self.skipped.append((n, "zip 안의 zip 이 너무 크다"))
                        continue
                    try:
                        self._zip(f"{base}/{n.rsplit('/', 1)[-1]}", tmp, depth + 1, f"{where or base}/{n}")
                    finally:
                        tmp.close()
                else:
                    self.add(n, fh, depth, group=base, where=where or base)

    # ── 화면 만들기 ──
    def build(self) -> dict:
        has_awr, has_sar, has_exa = bool(self.awr.reports), bool(self.sar.files), self.exa.has_results()
        skipped = list(self.skipped)          # 자료마다 걸러 낸 것은 그 자료의 조각이 적는다 — 그 자료를 못 쓰게 됐으면 여기에
        if not has_sar:
            skipped += self.sar.skipped
        if not has_exa:
            skipped += self.exa.skipped
            if self.exa.runs:
                skipped.append(("EXAchk", "EXAchk 의 JSON 은 있는데 점검 결과(…_exachk_results.json)가 없다 — EXAchk 가 만든 zip 을 그대로 넣어 주세요"))
        if has_awr and not has_sar and not has_exa:      # AWR 만 — 예전 화면 그대로(걸러 낸 것도 AWR 개요에)
            return build_awr_view(self.awr.reports, skipped + self.awr.skipped, self.seen)
        parts = []
        if has_awr:
            parts.append(awr_part(build_awr_view(self.awr.reports, self.awr.skipped, self.awr.files, findings=False)))
        else:
            skipped += self.awr.skipped
        if has_sar:
            parts.append(sar_part(self.sar))
        if has_exa:
            parts.append(exachk_part(self.exa))
        if not parts:
            raise self._nothing(skipped)
        out = combine(parts, skipped, self.seen)
        # 진단결과 — 모든 자료를 같이 놓고 판정한다(DB 서버 CPU 는 sar.sh 가 있으면 그것, 없으면 AWR 의 Host CPU)
        exa = next((p for p in parts if p["kind"] == "exachk"), None)
        out["findings"] = findings_view(awr=AwrSet(self.awr.reports) if has_awr else None, sar=self.sar if has_sar else None,
                                        checks=exa["checks"] if exa else None, cmp_in=out.get("compare_input"))
        return out

    def _nothing(self, skipped: list[tuple[str, str]]) -> BundleError:
        if self.awr.files and self.awr.files == self.seen:      # HTML 만 넣었는데 AWR 리포트가 없다
            why = f" (예: {self.awr.skipped[0][0]} — {self.awr.skipped[0][1]})" if self.awr.skipped else ""
            return BundleError("AWR HTML 리포트를 찾지 못했습니다" + why)
        if self.csvs and self.csvs == len(skipped):              # CSV 만 넣었다 — "없다" 보다 무슨 일인지를 말해 준다
            return BundleError(f"CSV 파일 {self.csvs}개를 받았습니다 — {EXTERNAL_CSV_NOTE}")
        why = f" (예: {skipped[0][0]} — {skipped[0][1]})" if skipped else ""
        return BundleError("알아볼 수 있는 자료가 없습니다 — AWR 리포트(.html) · sar.sh 로그 · EXAchk 결과(zip) · AWR 수집 결과(csv.zip) 중 하나여야 합니다" + why)


def _group_notes(skipped: list[tuple[str, str]]) -> list[list[str]]:
    """같은 까닭으로 걸러 낸 파일이 많으면 한 줄로 — 「알아보지 못한 파일 12개 (a.sql · b.pdf …)」."""
    by: dict[str, list[str]] = {}
    for name, why in skipped:
        by.setdefault(why, []).append(name)
    rows = []
    for why, names in by.items():
        if len(names) <= 3:
            rows += [[n, why] for n in names]
        else:
            rows.append([f"{names[0]} 외 {len(names) - 1}개", f"{why} — " + " · ".join(names[1:8]) + (" …" if len(names) > 8 else "")])
    return rows


def _part_info(p: dict) -> dict:
    """meta.parts 한 줄 — 자료마다 기간이 다르다(AWR 하루 · sar.sh 사흘 · EXAchk 한 시점). 화면 정의의 begin · end 는 AWR 의 것이라
    3.보고서는 이것으로 자료 전체의 기간을 적는다."""
    m = p.get("meta") or {}
    out = {"kind": p["kind"], "label": p["label"]}
    if m.get("begin") and m.get("end"):
        out.update(begin=m["begin"], end=m["end"])
    if m.get("exachk_at"):
        out["at"] = m["exachk_at"]
    return out


def combine(parts: list[dict], skipped: list[tuple[str, str]], files: int) -> dict:
    """자료마다의 조각 → 화면 정의 하나. 개요 = 자료마다의 숫자 줄 → 자료마다 가장 먼저 볼 패널 → 나머지 → 걸러 낸 것."""
    notes = [list(n) for p in parts for n in p["notes"]] + _group_notes(skipped)
    notes_panel = p_table("읽으면서 걸러 낸 것", ["무엇", "어떻게 했나"], notes[:MAX_NOTES], [],
                          note=f"받은 파일 {files}개." + (f" {len(notes)}줄 중 {MAX_NOTES}줄까지만 적었다." if len(notes) > MAX_NOTES else "")) if notes else None
    screens: list[dict] = []
    if len(parts) == 1 and parts[0]["kind"] == "exachk":       # EXAchk 만 — 자기 화면이 곧 개요다
        screens = [dict(s, panels=list(s["panels"])) for s in parts[0]["screens"]]
        if notes_panel:
            screens[0]["panels"].append(notes_panel)
    else:
        over = [dict(p["summary"], title=p["summary"].get("title") or PART_TITLE[p["kind"]]) for p in parts]
        over += [p["overview"][0] for p in parts if p["overview"]]
        over += [x for p in parts for x in p["overview"][1:]]
        if notes_panel:
            over.append(notes_panel)
        screens = [{"id": "overview", "label": "개요", "pickers": [], "panels": over}] + [dict(s, part=p["kind"]) for p in parts for s in p["screens"]]

    kinds = [p["kind"] for p in parts]
    by = {p["kind"]: p for p in parts}
    awr_m = by["awr"]["meta"] if "awr" in by else {}
    sar_m = by["sar"]["meta"] if "sar" in by else {}
    exa_m = by["exachk"]["meta"] if "exachk" in by else {}
    meta: dict = {"db_name": "", "dbid": "", "instances": [], "version": "", "collector_version": "", "collected_at": "",
                  "begin": sar_m.get("begin") or exa_m.get("exachk_at", ""), "end": sar_m.get("end") or exa_m.get("exachk_at", ""),
                  "exa_files": 0, "exa_files_with_data": 0, "version_mismatch": False}
    meta.update(awr_m)                      # AWR 가 있으면 DB 이름 · 구간 · 인스턴스는 AWR 의 것
    meta.update({k: v for k, v in {**sar_m, **exa_m}.items() if k not in ("begin", "end")})
    meta.update({
        "names": merge_names(*(p["meta"].get("names") for p in parts)),      # 3.보고서의 이름 바꾸기 — 자료마다 본 이름을 하나로
        "kind": "hc" if len(parts) > 1 else kinds[0],
        "title": awr_m.get("db_name") or ("EXAchk" if kinds == ["exachk"] else "서버 자원 로그" if kinds == ["sar"] else "정기 점검 자료"),
        "parts": [_part_info(p) for p in parts],
        "skipped": len(skipped) + int(awr_m.get("skipped") or 0), "files": files, "files_with_data": max(files - len(skipped), 0),
        "parser_basis": " · ".join(BASIS[k][0] for k in kinds), "verified_note": " / ".join(BASIS[k][1] for k in kinds),
    })
    out = {"meta": meta, "screens": [s for s in screens if s["id"] == "overview" or s["panels"]]}
    if by.get("awr", {}).get("compare_input"):          # 두 구간 비교의 재료(AWR) — 구간을 바꾸면 되돌아온다
        out["compare_input"] = by["awr"]["compare_input"]
    return out


# ── 입구 ─────────────────────────────────────────────────────────────

IGNORED_NOTE = "읽는 종류가 아니라 보내지 않았다(브라우저에서 걸렀다)"


def analyze_upload(files: Iterable[tuple[str, Source]], ignored: Iterable[str] = ()) -> dict:
    """(파일 이름, 내용 또는 파일 객체) 들 → 화면 정의. 하나씩 꺼내 쓰고 버린다(제너레이터를 넘겨도 된다).
    `ignored` = 브라우저가 확장자를 보고 보내지 않은 파일의 이름 — 「걸러 낸 것」 에 같이 적는다."""
    ignored = [n for n in ignored if n][:1000]
    it = iter(files)
    first = next(it, None)
    if first is None:
        raise BundleError("파일이 없습니다.")
    second = next(it, None)
    if second is None and first[0].lower().endswith(".zip"):       # zip 하나 — AWR 수집 결과(csv.zip)면 그것만 따로 읽는다
        name, src = first
        zf = _open_zip(name, src)
        if _is_csv_bundle(n for _, n in _members(zf)):
            if not isinstance(src, (bytes, bytearray)):
                src.seek(0)
            data = _read(src, MAX_ZIP_BYTES)
            if len(data) > MAX_ZIP_BYTES:
                raise BundleError(f"zip 이 너무 큽니다(최대 {MAX_ZIP_BYTES // 1024 // 1024}MB). 기간을 나눠 묶어 주세요.")
            return parse_bundle(data)
    col = _Collector()
    col.skipped += [(n.replace("\\", "/").rsplit("/", 1)[-1], IGNORED_NOTE) for n in ignored]
    col.seen += len(ignored)
    for name, src in chain([first] + ([second] if second is not None else []), it):
        col.add(name, src)
    return col.build()

