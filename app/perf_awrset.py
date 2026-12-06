"""⑥ DB성능관리 › 1.분석 — AWR HTML 리포트 여러 장 → 화면 정의 (2단계, 2026-12-04).

정기 점검은 AWR 을 "스냅샷 구간마다 · 인스턴스마다 HTML 한 장" 으로 받는다. 한 장은 그 구간의 요약일 뿐이고,
여러 장을 시간 순으로 이어야 추세 · 피크 · 노드 간 쏠림이 보인다 — 이 모듈이 그 일을 한다.
결과는 csv.zip 과 **같은 화면 정의(패널 목록)** 라 화면은 그대로 그린다(app/perf_bundle.py).

읽는 법
  · 표는 `<table summary="…">` 의 summary 문구로 찾는다(섹션 제목 · 순서에 기대지 않는다). 필요한 표만 골라 그 조각만 파싱한다.
  · 한 장 = (DB, 인스턴스, 시작 · 끝 스냅샷). 같은 구간이 두 번 들어오면 한 번만 쓴다.
  · 시간축 = 리포트의 시작 시각(분 단위). 인스턴스마다 그 자리에 리포트가 없으면 빈칸(None) — 0 으로 메우지 않는다.

숫자의 뜻
  · 평균 활성 세션 = Load Profile 의 DB Time(초/초). CPU 비중 = DB CPU ÷ DB Time (둘 다 구간 길이로 가중).
  · Top 이벤트 · Top SQL 의 합계는 **리포트마다 상위 목록에 든 것만** 더한 값이다 — 목록 밖으로 밀린 구간의 값은 빠진다.

  · wait class 는 포그라운드 표(Foreground Wait Class — 세션이 쓴 시간, 더하면 DB Time 에 가깝다)로 본다. 전체 표(Wait Classes by
    Total Wait Time)는 백그라운드 프로세스의 대기까지 들어 합이 DB Time 을 넘는다 — 포그라운드 표가 없는 리포트만 그것으로(`wait_classes`).

검증 범위: 19c 2노드 RAC(Exadata)의 리포트 한 벌 114장(`AWR_VERIFIED_NOTE`). 11.2.0.3 리포트 5장으로 본 것(2026-12-05): Top 이벤트
(「Top 5 Timed Foreground Events」) · 파라미터(init.ora parameters) 표는 summary 문구가 달라 아직 못 읽고, wait class 는 포그라운드 표만
있어 그것을 읽는다. IO Profile 은 그 판에 없다. 12c 의 문구와 RAC 전체 리포트(awrgrpt)는 아직 못 봤다.
Exadata 구역 · DB 쪽 cell 통계는 app/perf_awrexa.py 가 읽고 「Exadata」 화면을 만든다.
DB · LLM 을 쓰지 않는다. 서버는 받은 파일을 남기지 않는다.
"""
from __future__ import annotations

import io
import logging
import re
import statistics
import zipfile
from collections import Counter, OrderedDict
from collections.abc import Iterable
from datetime import datetime
from html.parser import HTMLParser

from app.perf_bundle import (
    MAX_FILE_BYTES,
    MAX_ZIP_BYTES,
    WAIT_COLOR,
    BundleError,
    _decode,
    _span,
    merge_names,
    p_kv,
    p_line,
    p_stats,
    p_table,
)

logger = logging.getLogger(__name__)

AWR_BASIS = "19c AWR HTML 리포트(인스턴스별 awrrpt)"
AWR_VERIFIED_NOTE = ("19c 2노드 RAC · Exadata 리포트 한 벌(114장)로 확인. 11.2.0.3 리포트 5장은 Top 이벤트 · 파라미터 표의 문구가 달라 "
                     "아직 못 읽고(wait class 는 포그라운드 표로 읽는다) IO Profile 은 그 판에 없다. 12c 와 RAC 전체 리포트(awrgrpt)는 미검증")

MAX_REPORTS = 3000                              # 한 번에 읽는 리포트 수
MAX_TOTAL_HTML_BYTES = 4 * 1024 * 1024 * 1024   # 풀어서 읽는 전체(한 장씩 읽고 버린다 — 메모리에 쌓지 않는다)
TOP_EVENTS = 8
TOP_SQL = 8
MAX_FG_EVENTS = 40
MAX_SQL_ROWS = 25

# summary 문구(소문자 · 공백 정리) 안에 이 조각이 있으면 그 표다. 위에서부터 먼저 맞는 것.
_WANTED = [
    ("dbinfo", "database instance information"),
    ("host", "host information"),
    ("snap", "snapshot information"),
    ("load", "displays load profile"),
    ("top10", "wait events by total wait time"),
    ("wclass", "wait class statistics ordered by total wait time"),     # 모든 세션(백그라운드 포함) — 19c
    ("fgwclass", "foreground wait class statistics"),                    # 포그라운드만(DB Time 의 몫) — 19c 에도 11g 에도 있다
    ("hostcpu", "system load statistics"),
    ("instcpu", "cpu usage and wait statistics"),
    ("io", "displays io profile"),
    ("mem", "displays memory statistics"),
    ("timemodel", "time model statistics"),
    ("fgevents", "foreground wait events and their wait statistics"),
    ("sql_elapsed", "top sql by elapsed time"),
    ("sql_cpu", "top sql by cpu time"),
    ("params", "modified initialization parameters"),
    ("thread", "thread activity stats"),                    # 로그 전환 횟수(log switches (derived)) — 19c 에도 11g 에도 같은 문구
]
_MULTI = {"dbinfo"}          # 같은 summary 의 표가 둘(DB · 인스턴스)
_TABLE_RE = re.compile(r"<table\b[^>]*\bsummary\s*=\s*\"([^\"]*)\"", re.I)
_TABLE_END_RE = re.compile(r"</table\s*>", re.I)


# ── 표 꺼내기 ─────────────────────────────────────────────────────────

class _Rows(HTMLParser):
    """표 조각 하나 → 행 목록(칸은 글자)."""

    def __init__(self):
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: str | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._row = []
        elif tag in ("th", "td") and self._row is not None:
            self._cell = ""

    def handle_endtag(self, tag):
        if tag in ("th", "td") and self._cell is not None and self._row is not None:
            self._row.append(re.sub(r"\s+", " ", self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    def handle_data(self, data):
        if self._cell is not None:
            self._cell += data


def _pick_tables(html: str) -> dict[str, list[list[list[str]]]]:
    out: dict[str, list] = {}
    for m in _TABLE_RE.finditer(html):
        summary = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        key = next((k for k, needle in _WANTED if needle in summary), None)
        if not key or (key in out and key not in _MULTI):
            continue
        end = _TABLE_END_RE.search(html, m.end())
        p = _Rows()
        p.feed(html[m.start(): end.start() if end else len(html)])
        if p.rows:
            out.setdefault(key, []).append(p.rows)
    return out


# ── 값 읽기 ───────────────────────────────────────────────────────────

_NUM_RE = re.compile(r"^(-?[\d,]*\.?\d+)(?![\d.,])\s*([KMGTP](?![A-Za-z]))?")
_MULT = {"K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12, "P": 1e15}
_DUR_RE = re.compile(r"^(-?[\d,]*\.?\d+)\s*(ns|us|ms|s|m|h)?$")
_DUR_MS = {"ns": 1e-6, "us": 1e-3, "ms": 1.0, "s": 1000.0, "m": 60_000.0, "h": 3_600_000.0}


def _n(s):
    """'3,044,260' · '59.83 (mins)' · '17.9M' → 숫자. 숫자로 시작하지 않으면 None."""
    if s is None:
        return None
    m = _NUM_RE.match(str(s).strip())
    if not m:
        return None
    if str(s).strip()[m.end():][:1].isalpha():      # '113.78us' 같은 것은 숫자가 아니다(_ms 가 읽는다)
        return None
    txt = m.group(1).replace(",", "")
    try:
        v = float(txt)
    except ValueError:
        return None
    if m.group(2):
        return v * _MULT[m.group(2)]
    return int(v) if "." not in txt else v


def _ms(s):
    """평균 대기 — 19c 는 '113.78us' · '3.14ms' 처럼 단위를 붙인다. 단위가 없으면 ms 로 본다(옛 버전)."""
    if s is None:
        return None
    m = _DUR_RE.match(str(s).strip())
    if not m:
        return None
    try:
        v = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return v * _DUR_MS[m.group(2) or "ms"]


_TIME_FORMATS = ("%d-%b-%y %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%b-%y %H:%M", "%Y-%m-%d %H:%M")


def _time(s) -> datetime | None:
    s = str(s or "").strip()
    for f in _TIME_FORMATS:
        try:
            return datetime.strptime(s, f)
        except ValueError:
            continue
    return None


def _dicts(rows: list[list[str]]) -> list[dict]:
    """첫 줄이 머리줄인 표 → 행(dict) 목록. 열 이름은 소문자."""
    if not rows:
        return []
    head = [h.lower() for h in rows[0]]
    return [dict(zip(head, r, strict=False)) for r in rows[1:]]


def _get(d: dict, *needles: str):
    """열 이름에 조각이 든 첫 칸 — 버전마다 열 이름이 조금씩 달라서('Total Wait Time (sec)' · '(s)')."""
    for needle in needles:
        for k, v in d.items():
            if needle in k:
                return v
    return None


def _label(s: str) -> str:
    return s.strip().rstrip(":").strip()


def _labeled(rows: list[list[str]], col: int = 1) -> OrderedDict:
    """'DB Time(s): | 2.8 | …' 모양 → {라벨: 숫자}."""
    out: OrderedDict = OrderedDict()
    for r in rows[1:]:
        if len(r) > col and _label(r[0]):
            out[_label(r[0])] = _n(r[col])
    return out


# ── 한 장 읽기 ────────────────────────────────────────────────────────

def read_report(name: str, html: str) -> dict | None:
    """AWR HTML 한 장 → 값 묶음. AWR 리포트가 아니면 None."""
    t = _pick_tables(html)
    if not t.get("dbinfo") or not t.get("snap"):
        return None
    info: dict = {}
    for rows in t["dbinfo"]:
        for d in _dicts(rows)[:1]:
            info.update(d)
    inst_num = _n(_get(info, "inst num"))
    if not info.get("db name") or inst_num is None:
        return None
    host = (_dicts(t["host"][0])[:1] or [{}])[0] if t.get("host") else {}

    snap_rows = t["snap"][0]
    head = [h.lower() for h in snap_rows[0]]
    col = {k: next((i for i, h in enumerate(head) if k in h), None) for k in ("snap id", "snap time", "sessions")}
    snap: dict = {}
    for r in snap_rows[1:]:
        lab = _label(r[0]).lower() if r else ""
        if lab in ("begin snap", "end snap"):
            pre = lab.split()[0]
            for k, i in col.items():
                if i is not None and i < len(r):
                    snap[f"{pre} {k}"] = r[i]
        elif lab in ("elapsed", "db time"):
            snap[lab] = next((v for v in (_n(c) for c in r[1:]) if v is not None), None)
    begin, end = _time(snap.get("begin snap time")), _time(snap.get("end snap time"))
    elapsed_min = snap.get("elapsed")
    if elapsed_min is None and begin and end:
        elapsed_min = (end - begin).total_seconds() / 60

    load = _labeled(t["load"][0]) if t.get("load") else OrderedDict()
    aas = next((v for k, v in load.items() if k.lower().startswith("db time")), None)
    if aas is None and snap.get("db time") is not None and elapsed_min:
        aas = snap["db time"] / elapsed_min
    cpu = next((v for k, v in load.items() if k.lower().startswith("db cpu")), None)

    wclass = OrderedDict()
    for d in _dicts(t["wclass"][0]) if t.get("wclass") else []:
        cls = _get(d, "wait class")
        if cls:
            wclass[cls] = {"time": _n(_get(d, "total wait time")), "pct": _n(_get(d, "% db time")), "aas": _n(_get(d, "avg active"))}
    fgwclass = OrderedDict()      # 포그라운드만 — 머리줄이 '%DB time'(띄어쓰기 없음)
    for d in _dicts(t["fgwclass"][0]) if t.get("fgwclass") else []:
        cls = _get(d, "wait class")
        if cls:
            fgwclass[cls] = {"time": _n(_get(d, "total wait time")), "pct": _n(_get(d, "% db time", "%db time"))}

    def events(rows, with_class):
        out = []
        for d in _dicts(rows)[:MAX_FG_EVENTS]:
            ev = _get(d, "event")
            if ev:
                out.append({"event": ev, "waits": _n(_get(d, "waits")), "time": _n(_get(d, "total wait time")), "avg_ms": _ms(_get(d, "avg wait")),
                            "pct": _n(_get(d, "% db time")), "cls": (_get(d, "wait class") or "") if with_class else ""})
        return out

    def sqls(rows, main):
        out = []
        for d in _dicts(rows)[:MAX_SQL_ROWS]:
            sid = _get(d, "sql id")
            if sid:
                out.append({"sql_id": sid, "value": _n(_get(d, main)), "elapsed": _n(_get(d, "elapsed time (s)")), "execs": _n(_get(d, "executions")),
                            "pct_total": _n(_get(d, "%total")), "pct_cpu": _n(_get(d, "%cpu")), "pct_io": _n(_get(d, "%io")),
                            "module": _get(d, "sql module") or "", "text": (_get(d, "sql text") or "")[:80]})
        return out

    log_switches = None      # 이 인스턴스(스레드)의 로그 전환 횟수 — 구간 합계. 시간당은 구간 길이로 나눈다
    for d in _dicts(t["thread"][0]) if t.get("thread") else []:
        if (_get(d, "statistic") or "").lower().startswith("log switches"):
            log_switches = _n(_get(d, "total"))
            break

    hostcpu = (_dicts(t["hostcpu"][0])[:1] or [{}])[0] if t.get("hostcpu") else {}
    instcpu = (_dicts(t["instcpu"][0])[:1] or [{}])[0] if t.get("instcpu") else {}
    idle = _n(_get(hostcpu, "%idle"))
    exa = None
    if "of Exadata Cells" in html or "cell physical IO interconnect bytes" in html:     # Exadata 구역 · DB 쪽 cell 통계 — 없으면 읽지 않는다
        from app.perf_awrexa import read_exa  # 순환 참조 회피 — perf_awrexa 가 이 모듈의 값 읽기를 쓴다
        exa = read_exa(html)
    return {
        "file": name,
        "db_name": info.get("db name", ""), "dbid": str(_get(info, "db id") or ""), "release": _get(info, "release") or "", "rac": (_get(info, "rac") or "").upper(),
        "cdb": _get(info, "cdb") or "", "edition": _get(info, "edition") or "", "role": _get(info, "role") or "",
        "inst_name": info.get("instance", ""), "inst": int(inst_num), "startup": _get(info, "startup time") or "",
        "host": _get(host, "host name") or "", "platform": _get(host, "platform") or "", "cpus": _n(_get(host, "cpus")), "cores": _n(_get(host, "cores")),
        "sockets": _n(_get(host, "sockets")), "mem_gb": _n(_get(host, "memory")),
        "begin": begin, "end": end, "begin_snap": _n(snap.get("begin snap id")), "end_snap": _n(snap.get("end snap id")),
        "elapsed_min": elapsed_min, "db_time_min": snap.get("db time"), "sessions": _n(snap.get("end sessions")),
        "aas": aas, "cpu": cpu, "load": load, "wclass": wclass, "fgwclass": fgwclass,
        "top10": events(t["top10"][0], True) if t.get("top10") else [],
        "fg": events(t["fgevents"][0], False) if t.get("fgevents") else [],
        "host_busy": None if idle is None else round(100 - idle, 2), "host_user": _n(_get(hostcpu, "%user")), "host_sys": _n(_get(hostcpu, "%system")),
        "host_wio": _n(_get(hostcpu, "%wio")), "load_avg": _n(_get(hostcpu, "load average end")),
        "inst_cpu": _n(_get(instcpu, "%total cpu")), "inst_busy": _n(_get(instcpu, "%busy cpu")),
        "io": _labeled(t["io"][0]) if t.get("io") else OrderedDict(),
        "mem": _labeled(t["mem"][0], 2) if t.get("mem") else OrderedDict(),
        "timemodel": OrderedDict((d.get("statistic name", ""), _n(_get(d, "% of db time"))) for d in _dicts(t["timemodel"][0])) if t.get("timemodel") else OrderedDict(),
        "sql_elapsed": sqls(t["sql_elapsed"][0], "elapsed time (s)") if t.get("sql_elapsed") else [],
        "sql_cpu": sqls(t["sql_cpu"][0], "cpu time (s)") if t.get("sql_cpu") else [],
        "params": [(d.get("parameter name", ""), d.get("begin value", "")) for d in _dicts(t["params"][0])] if t.get("params") else [],
        "log_switches": log_switches,
        "exadata": "of Exadata Cells" in html,          # Exadata 섹션의 표 summary 에만 나오는 문구
        "exa": exa,                                     # Exadata 숫자(app/perf_awrexa.py) — 셀 쪽 표 · DB 쪽 cell 통계 · 오프로드 대상 Top SQL
    }


# ── 여러 장 잇기 ──────────────────────────────────────────────────────

class AwrSet:
    """같은 DB 의 리포트들을 인스턴스 × 시간 자리에 놓는다."""

    def __init__(self, reports: list[dict]):
        by_db = Counter(r["dbid"] or r["db_name"] for r in reports)
        self.main_db = by_db.most_common(1)[0][0]
        self.other_db = sum(n for k, n in by_db.items() if k != self.main_db)
        mine = [r for r in reports if (r["dbid"] or r["db_name"]) == self.main_db]
        timed = all(r["begin"] for r in mine)
        fmt = "%Y-%m-%d %H:%M"
        # 시간 자리 — 같은 **시작 스냅샷 번호**면 같은 자리다(RAC 는 인스턴스끼리 스냅샷 번호가 같다). 자리의 이름은 그 스냅샷을
        # 가장 먼저 찍은 인스턴스의 시각(분). 시각만으로 놓으면 노드끼리 몇 초 차이로 분이 갈린 구간이 두 자리로 쪼개진다.
        # 스냅샷 번호가 없는 리포트가 섞이면 시각으로, 시각도 없으면 번호로 놓는다
        self.aligned = 0
        snap_label: dict[int, str] = {}
        if timed and all(r["begin_snap"] is not None for r in mine):
            first: dict[int, object] = {}
            for r in mine:
                k = int(r["begin_snap"])
                first[k] = min(first[k], r["begin"]) if k in first else r["begin"]
            snap_label = {k: t.strftime(fmt) for k, t in first.items()}
            if len(set(snap_label.values())) != len(snap_label):      # 서로 다른 스냅샷이 같은 분에 떨어진다(1분 미만 간격) — 번호로 못 가른다
                snap_label = {}
        if snap_label:
            self.slot_of = lambda r: snap_label[int(r["begin_snap"])]
            self.aligned = sum(1 for r in mine if r["begin"].strftime(fmt) != snap_label[int(r["begin_snap"])])
        elif timed:
            self.slot_of = lambda r: r["begin"].strftime(fmt)
        else:
            self.slot_of = lambda r: f"snap {int(r['begin_snap'] or 0):08d}"
        self.timed = timed
        self.insts = sorted({r["inst"] for r in mine})
        self.at: dict[int, dict[str, dict]] = {i: {} for i in self.insts}
        self.reports: list[dict] = []          # 자리에 놓인 것만 — 같은 인스턴스 · 같은 시작 시각이 또 오면 버린다(합계가 두 번 더해지지 않게)
        self.dups = 0
        for r in mine:
            slot = self.slot_of(r)
            if slot in self.at[r["inst"]]:
                self.dups += 1
                continue
            self.at[r["inst"]][slot] = r
            self.reports.append(r)
        self.slots = sorted({self.slot_of(r) for r in self.reports})
        self.labels = self.slots if timed else [f"스냅샷 {int(s.split()[1])}" for s in self.slots]
        el = [r["elapsed_min"] for r in self.reports if r["elapsed_min"]]
        self.interval = statistics.median(el) if el else None
        self.mixed = bool(el) and max(el) > 1.5 * self.interval

    def keys(self) -> list[str]:
        """고르기 값 — 인스턴스가 둘 이상이면 '00'(전체)이 맨 앞."""
        return (["00"] if len(self.insts) > 1 else []) + [f"{i:02d}" for i in self.insts]

    def all_key(self) -> str:
        return "00" if len(self.insts) > 1 else f"{self.insts[0]:02d}"

    def cells(self, key: str) -> list[list[dict]]:
        """시간 자리마다 그 자리의 리포트들(전체면 여러 장, 인스턴스 하나면 0~1장)."""
        insts = self.insts if key == "00" else [int(key)]
        return [[self.at[i][s] for i in insts if s in self.at[i]] for s in self.slots]

    def by_inst(self, fn) -> list[dict]:
        """인스턴스가 계열인 시계열."""
        out = []
        for i in self.insts:
            data = [fn(self.at[i][s]) if s in self.at[i] else None for s in self.slots]
            out.append({"name": self.inst_name(i), "data": data})
        return out

    def inst_name(self, i: int) -> str:
        r = next(iter(self.at[i].values()))
        return r["inst_name"] or f"인스턴스 {i}"


def _key_label(key: str) -> str:
    return "전체" if key == "00" else f"인스턴스 {int(key)}"


def _sum(vals) -> float | None:
    vals = [v for v in vals if v is not None]
    return sum(vals) if vals else None


def _r(v, nd=2):
    return None if v is None else round(v, nd)


def _has(series: list[dict]) -> bool:
    return any(v for s in series for v in s["data"])


def _fmt_dt(d: datetime | None) -> str:
    return d.strftime("%Y-%m-%d %H:%M") if d else ""


def _dur(r: dict) -> float:
    """리포트 구간 길이(초)."""
    return (r["elapsed_min"] or 0) * 60


def _per_hour(count, r: dict) -> float | None:
    """구간 합계(횟수) → 시간당."""
    sec = _dur(r)
    return None if count is None or not sec else round(count / (sec / 3600), 2)


def _db_time_s(r: dict) -> float | None:
    if r["db_time_min"] is not None:
        return r["db_time_min"] * 60
    return None if r["aas"] is None else r["aas"] * _dur(r)


def wait_classes(r: dict) -> tuple[dict[str, dict], str]:
    """리포트 한 장의 wait class — 세션이 쓴 시간(DB CPU + 대기)을 보는 곳(「대기」 화면 · 두 구간 비교 app/perf_awrcmp.py)이 같이 쓴다.
    'fg' = Foreground Wait Class: 더하면 DB Time 에 가깝다(오라클이 DB Time 과 대기를 따로 재서 어긋난다 — 그 비율이 리포트의 'Captured Time'.
    실제 19c 한 벌에서 전체 합으로는 몇 %, 인스턴스 하나 · 리포트 한 장으로는 그보다 크게 어긋난 것도 있었다).
    'full' = Wait Classes by Total Wait Time: 백그라운드 프로세스의 대기까지 들어 합이 DB Time 을 넘는다(실제 19c 한 벌 — 합성 표본으로는
    안 보였다) — 포그라운드 표가 없는 리포트만 이것으로. '' = 둘 다 없다. 시간이 빈 줄은 뺀다."""
    for how, tbl in (("fg", r.get("fgwclass") or {}), ("full", r.get("wclass") or {})):
        got = {c: v for c, v in tbl.items() if v.get("time") is not None}
        if got:
            return got, how
    return {}, ""


# ── 화면 ─────────────────────────────────────────────────────────────

def _screen_overview(s: AwrSet, skipped: list[tuple[str, str]], files: int) -> tuple[dict, dict]:
    first = min(s.reports, key=lambda r: (s.slot_of(r), r["inst"]))
    last = max(s.reports, key=lambda r: (s.slot_of(r), r["inst"]))
    begin, end = _fmt_dt(first["begin"]), _fmt_dt(last["end"])

    total = [_sum(r["aas"] for r in cell) for cell in s.cells(s.all_key())]
    peak_i = max((i for i, v in enumerate(total) if v is not None), key=lambda i: total[i], default=None)
    dbt = _sum(_db_time_s(r) for r in s.reports)
    cpu_s = _sum(r["cpu"] * _dur(r) for r in s.reports if r["cpu"] is not None)
    span_s = sum(max((_dur(r) for r in cell), default=0) for cell in s.cells(s.all_key()))
    interval = f"{s.interval:.0f}분" if s.interval else ""

    panels = [p_stats([
        {"label": "분석 구간", "value": _span(begin, end) or f"{len(s.slots)}구간", "hint": f"{begin[5:]} ~ {end[5:]}" if begin else ""},
        {"label": "AWR 리포트", "value": f"{len(s.reports)}장", "hint": f"인스턴스 {len(s.insts)}개 × {len(s.slots)}구간" + (f" · 간격 {interval}" if interval else "")},
        {"label": "피크 평균 활성 세션", "value": _r(total[peak_i]) if peak_i is not None else None,
         "hint": f"{s.labels[peak_i][5:] if s.timed else s.labels[peak_i]} 시작 구간" + (" · 인스턴스 합" if len(s.insts) > 1 else "") if peak_i is not None else ""},
        {"label": "평균 활성 세션(구간 평균)", "value": _r(dbt / span_s) if dbt and span_s else None, "hint": "DB Time ÷ 경과 시간" + (" · 인스턴스 합" if len(s.insts) > 1 else "")},
        {"label": "DB Time 중 CPU", "value": f"{cpu_s / dbt * 100:.0f}%" if dbt and cpu_s is not None else None, "hint": "DB CPU ÷ DB Time — 높으면 CPU 를 쓰는 부하, 낮으면 기다리는 부하"},
    ], key="awr.stats")]
    panels[0]["role"] = "summary"      # 다른 자료와 합칠 때 개요 맨 위에 모은다(app/perf_intake.py)

    aas = s.by_inst(lambda r: r["aas"])
    if _has(aas):
        cores = sorted({int(r["cores"]) for r in s.reports if r["cores"]})
        note = "Load Profile 의 DB Time(초/초). 이 값이 코어 수에 가까워지면 CPU 가 모자란다" + (f" — 이 장비는 노드당 {' · '.join(str(c) for c in cores)}코어." if cores else ".")
        panels.append(p_line("평균 활성 세션 추이", s.labels, aas, "세션", ["AWR › Load Profile"], note=note, wide=True, key="awr.overview.aas"))

    cell_model = next(((r.get("exa") or {}).get("cell", {}).get("model") for r in reversed(s.reports) if (r.get("exa") or {}).get("cell", {}).get("model")), None)
    exadata = ""
    if any(r["exadata"] for r in s.reports):
        exadata = "예" + (f" — 셀 {int(cell_model['cells'])}대 · {cell_model['model']}" if cell_model and cell_model.get("cells") else "") + " (「Exadata」 화면)"
    else:
        from app.perf_awrexa import exa_db_signal  # 순환 참조 회피
        if any(exa_db_signal(r) for r in s.reports):      # 11g — 셀 구역이 없고 DB 쪽 cell 통계만 있다
            exadata = "예 — DB 쪽 cell 통계로 보아(리포트에 셀 구역이 없다) (「Exadata」 화면)"
    panels.append(p_kv("DB", {
        "DB 이름": first["db_name"], "DBID": first["dbid"], "버전": first["release"], "에디션": first["edition"], "역할": first["role"],
        "RAC": first["rac"], "CDB": first["cdb"], "Exadata": exadata,
    }, ["AWR › 리포트 머리"], key="awr.overview.db"))

    rows = []
    for i in s.insts:
        mine = sorted(s.at[i].values(), key=s.slot_of)
        r0 = mine[-1]
        missing = [lab for slot, lab in zip(s.slots, s.labels, strict=True) if slot not in s.at[i]]
        rows.append([i, r0["inst_name"], r0["host"], r0["cpus"], r0["cores"], r0["sockets"], r0["mem_gb"], len(mine),
                     _fmt_dt(mine[0]["begin"]), _fmt_dt(mine[-1]["end"]), len(missing), " · ".join(m[5:] if s.timed else m for m in missing[:6]) + (" …" if len(missing) > 6 else "")])
    panels.append(p_table("인스턴스 · 받은 리포트", ["인스턴스", "이름", "호스트", "CPU", "코어", "소켓", "메모리(GB)", "리포트", "첫 구간 시작", "끝 구간 끝", "빠진 구간", "빠진 구간 시작 시각"],
                          rows, ["AWR › 리포트 머리"], note="빠진 구간 = 다른 인스턴스에는 있는데 이 인스턴스에는 없는 시간 자리. 차트에서는 그 자리가 끊겨 보인다.",
                          key="awr.overview.insts"))

    if len(total) > 1:
        order = sorted((i for i, v in enumerate(total) if v is not None), key=lambda i: -total[i])[:5]
        cols = ["구간 시작", "평균 활성 세션" + ("(합)" if len(s.insts) > 1 else "")] + ([s.inst_name(i) for i in s.insts] if len(s.insts) > 1 else []) + ["DB Time 중 CPU %"]
        prow = []
        for i in order:
            cell = s.cells(s.all_key())[i]
            c, d = _sum(r["cpu"] for r in cell), _sum(r["aas"] for r in cell)
            per = [_r(s.at[n][s.slots[i]]["aas"]) if s.slots[i] in s.at[n] else None for n in s.insts] if len(s.insts) > 1 else []
            prow.append([s.labels[i], _r(total[i])] + per + [_r(c / d * 100, 1) if c is not None and d else None])
        panels.append(p_table("부하가 높았던 구간", cols, prow, ["AWR › Load Profile"], note="평균 활성 세션이 큰 순서로 5개. 빈칸이 있는 구간의 합은 받은 인스턴스만 더한 값이다.",
                              key="awr.overview.peaks"))

    notes = []
    if s.mixed:
        notes.append(["구간 길이가 다른 리포트가 섞여 있다", f"보통 {interval}인데 더 긴 리포트가 있다 — 합계와 추이를 같이 볼 때 주의"])
    if s.dups:
        notes.append(["같은 구간이 두 번 들어왔다", f"{s.dups}장은 쓰지 않았다"])
    if s.aligned:
        notes.append(["시작 시각이 분 단위로 어긋난 리포트", f"{s.aligned}장 — 시작 스냅샷 번호가 같아 같은 구간에 놓았다(노드끼리 스냅샷을 찍는 시각이 몇 초 다르다)"])
    if s.other_db:
        notes.append(["다른 DB 의 리포트", f"{s.other_db}장은 쓰지 않았다 — 리포트가 가장 많은 DB 하나만 본다"])
    if not s.timed:
        notes.append(["스냅샷 시각을 읽지 못했다", "시간축을 스냅샷 번호로 놓았다"])
    for name, why in skipped[:30]:
        notes.append([name, why])
    if notes:
        panels.append(p_table("읽으면서 걸러 낸 것", ["무엇", "어떻게 했나"], notes, [],
                              note=f"올린 파일 {files}개 중 {len(s.reports)}장을 썼다." + (f" 못 읽은 파일은 {len(skipped)}개 중 30개까지만 적었다." if len(skipped) > 30 else "")))
        panels[-1]["role"] = "notes"

    params: OrderedDict = OrderedDict()
    for i in s.insts:
        latest = max(s.at[i].values(), key=s.slot_of)
        for name, val in latest["params"]:
            if name:
                params.setdefault(name, {})[i] = val
    if params:
        panels.append(p_table("바꿔 둔 초기화 파라미터", ["파라미터"] + [s.inst_name(i) for i in s.insts],
                              [[name] + [vals.get(i) for i in s.insts] for name, vals in params.items()], ["AWR › init.ora Parameters"],
                              note="인스턴스마다 가장 나중 리포트의 값(구간 시작 시점)."))

    meta = {"kind": "awrhtml", "db_name": first["db_name"], "dbid": first["dbid"], "begin": begin, "end": end, "instances": [str(i) for i in s.insts],
            "version": first["release"], "collector_version": "", "collected_at": "", "reports": len(s.reports), "skipped": len(skipped),
            "interval_min": round(s.interval) if s.interval else None, "peak": s.labels[peak_i] if peak_i is not None else "",
            "names": {"db": [first["db_name"]], "instance": [s.inst_name(i) for i in s.insts],      # 3.보고서의 이름 바꾸기 — 인스턴스 번호 순
                      "host": list(OrderedDict.fromkeys(r["host"] for i in s.insts for r in [max(s.at[i].values(), key=s.slot_of)] if r["host"]))}}
    return {"id": "overview", "label": "개요", "pickers": [], "panels": panels}, meta


def _load_group(name: str) -> str:
    n = name.lower()
    if n.startswith(("db time", "db cpu", "background cpu")) or any(k in n for k in ("redo", "logical read (", "block changes")):
        return "activity"
    if "global cache" in n:
        return "rac"
    if any(k in n for k in ("physical", "io ", "io(", "im scan", "logical read im")):
        return "io"
    return "calls"


_TIME_MODEL = ["DB CPU", "sql execute elapsed time", "parse time elapsed", "hard parse elapsed time", "PL/SQL execution elapsed time", "connection management call elapsed time"]


def _screen_load(s: AwrSet) -> dict:
    panels: list[dict] = []
    groups: list[str] = []

    def add(title, series, unit, group, src, note="", key=""):
        if _has(series):
            panels.append(p_line(title, s.labels, series, unit, [src], note=note, tags={"group": group}, key=key))
            if group not in groups:
                groups.append(group)

    names = list(OrderedDict.fromkeys(k for r in s.reports for k in r["load"]))
    for name in names:
        add(name, s.by_inst(lambda r, n=name: r["load"].get(n)), "/초", _load_group(name), "AWR › Load Profile")
    add("로그 전환 — 시간당", s.by_inst(lambda r: _per_hour(r["log_switches"], r)), "회/시간", "activity", "AWR › Thread Activity",
        note="온라인 리두 로그를 다 쓰고 다음 그룹으로 넘어간 횟수(log switches (derived))를 구간 길이로 나눈 값. "
             "Oracle 은 많아야 20분에 한 번(시간당 3회)을 권한다 — 2.진단결과의 「리두 로그 전환」 규칙.", key="awr.load.log_switch")
    for name in _TIME_MODEL:
        add(f"{name} — DB Time 대비", s.by_inst(lambda r, n=name: r["timemodel"].get(n)), "%", "timemodel", "AWR › Time Model Statistics")
    for name in list(OrderedDict.fromkeys(k for r in s.reports for k in r["io"])):
        add(name, s.by_inst(lambda r, n=name: r["io"].get(n)), "읽기+쓰기 /초", "ioprofile", "AWR › IO Profile")

    # 구간 전체 — 지표 × 인스턴스의 평균과 최대
    cols = ["지표"] + [f"{s.inst_name(i)} {x}" for i in s.insts for x in ("평균", "최대")]
    rows = []
    for name in names:
        row = [name]
        for i in s.insts:
            vals = [r["load"].get(name) for r in s.at[i].values() if r["load"].get(name) is not None]
            row += [_r(sum(vals) / len(vals)), _r(max(vals))] if vals else [None, None]
        rows.append(row)
    if rows:
        panels.append(p_table("Load Profile — 구간 평균과 최대(초당)", cols, rows, ["AWR › Load Profile"], note="평균은 리포트 값의 단순 평균이다(구간 길이가 같다고 본다).",
                              key="awr.load.profile"))
    labels = {"activity": "활동", "calls": "호출 · 트랜잭션", "io": "I/O", "rac": "RAC", "timemodel": "시간 구성", "ioprofile": "I/O Profile"}
    pickers = [{"key": "group", "label": "시계열", "options": [{"value": g, "label": labels[g]} for g in labels if g in groups]}] if groups else []
    return {"id": "load", "label": "부하", "pickers": pickers, "panels": panels}


def _inst_picker(s: AwrSet) -> list[dict]:
    keys = s.keys()
    return [{"key": "inst", "label": "인스턴스", "options": [{"value": k, "label": _key_label(k)} for k in keys]}] if len(keys) > 1 else []


def _screen_wait(s: AwrSet) -> dict:
    panels: list[dict] = []
    cls_of: dict[str, str] = {}
    for r in s.reports:
        for e in r["top10"]:
            if e["cls"]:
                cls_of.setdefault(e["event"], e["cls"])

    # wait class 는 포그라운드 표(세션이 쓴 시간)로 쌓는다 — 전체 표는 백그라운드 프로세스의 대기까지 들어 쌓은 높이가 평균 활성 세션을 넘는다
    # (실제 19c 한 벌에서 본 일). 전체 표의 시간은 합계 표의 「백그라운드 포함」 열로만 보인다.
    wc_of = {id(r): wait_classes(r) for r in s.reports}
    FG_SRC, ALL_SRC = "AWR › Foreground Wait Class", "AWR › Wait Classes by Total Wait Time"
    for key in s.keys():
        tag = {"inst": key}
        rk = key == s.all_key()       # 보고서는 전체(인스턴스가 하나면 그 인스턴스)만 찾는다
        cells = s.cells(key)
        flat = [r for cell in cells for r in cell]
        dbt = _sum(_db_time_s(r) for r in flat)
        how = [wc_of[id(r)][1] for r in flat]
        n_full, n_none = how.count("full"), how.count("")
        fixes = ([f"포그라운드 표가 없는 리포트 {n_full}장은 전체 표(백그라운드 포함)로 쌓았다 — 그 자리는 평균 활성 세션보다 높게 나온다."] if n_full else []) + \
                ([f"wait class 표가 없는 리포트 {n_none}장은 빠졌다 — 그 자리는 받은 리포트만 쌓았다."] if n_none else [])

        classes = list(OrderedDict.fromkeys(c for r in flat for c in wc_of[id(r)][0]))
        series = []
        for c in classes:
            data = [_r(_sum(wc_of[id(r)][0][c]["time"] / _dur(r) for r in cell if c in wc_of[id(r)][0] and _dur(r)), 3) for cell in cells]
            if any(data):
                series.append({"name": c, "data": data, "color": WAIT_COLOR.get(c)})
        if series:
            panels.append(p_line("Wait class 별 평균 활성 세션", s.labels, series, "세션", [FG_SRC] + ([ALL_SRC] if n_full else []), stacked=True, wide=True, tags=tag,
                                 key="awr.wait.classes" if rk else "",
                                 note=" ".join(["쌓은 높이 ≈ 그 구간의 평균 활성 세션 — 세션이 쓴 시간(포그라운드)만 쌓는다. 백그라운드 프로세스의 대기는 "
                                                "DB Time 에 들지 않아 뺐다. 오라클이 DB Time 과 대기를 따로 재서 높이가 평균 활성 세션과 어긋날 수 있다(그 비율이 "
                                                "리포트의 'Captured Time … of Total DB time'). DB CPU 는 대기가 아니라 CPU 를 쓴 시간이다.", *fixes])))

        # 「백그라운드 포함」 열 — 포그라운드 표로 더한 리포트 중 전체 표도 있는 것의 전체 표 시간. 포그라운드 시간이 0 이고 백그라운드만 있는 class 도 줄로 낸다
        both = [r for r in flat if wc_of[id(r)][1] == "fg" and r["wclass"]]
        rows = []
        for c in OrderedDict.fromkeys(classes + [c for r in both for c in r["wclass"]]):
            tm = _sum(wc_of[id(r)][0].get(c, {}).get("time") for r in flat)
            bg = _sum(r["wclass"].get(c, {}).get("time") for r in both) if both else None
            if not tm and not bg:
                continue
            pcts = []
            for r in flat:
                v, dt = wc_of[id(r)][0].get(c), _db_time_s(r)
                if v:
                    pcts.append(v["pct"] if v.get("pct") is not None else v["time"] / dt * 100 if dt else None)
            row = [c, _r(tm or 0, 1), _r((tm or 0) / dbt * 100, 2) if dbt else None, _r(max((p for p in pcts if p is not None), default=None), 2)]
            rows.append(row + ([_r(bg, 1)] if both else []))
        rows.sort(key=lambda x: (-(x[1] or 0), -(x[4] or 0) if both else 0))
        if rows:
            note = ["시간 = 세션이 쓴 시간(포그라운드 표). DB Time 대비 % 를 더하면 100 과 어긋날 수 있다(오라클이 따로 잰다 — 리포트의 'Captured Time')."]
            if both:
                note.append("백그라운드 포함 = 전체 표(Wait Classes by Total Wait Time)의 시간 — 두 열의 차이가 백그라운드 프로세스(로그 · DB 쓰기 등)의 대기다"
                            + (f"(두 표가 다 있는 리포트 {len(both)}장의 합)." if len(both) < len(flat) else "."))
            panels.append(p_table("Wait class — 구간 합계", ["Wait class", "시간(초)", "DB Time 대비 %", "한 구간 최대 %"] + (["백그라운드 포함(초)"] if both else []), rows,
                                  [FG_SRC] + ([ALL_SRC] if both or n_full else []), note=" ".join(note + fixes), tags=tag, key="awr.wait.class_table" if rk else ""))

        agg: dict[str, dict] = {}
        for r in flat:
            for e in r["fg"]:
                a = agg.setdefault(e["event"], {"time": 0.0, "waits": 0.0, "n": 0, "pct": 0.0})
                a["time"] += e["time"] or 0
                a["waits"] += e["waits"] or 0
                a["n"] += 1
                a["pct"] = max(a["pct"], e["pct"] or 0)
        top = sorted(agg, key=lambda k: -agg[k]["time"])
        series = []
        for ev in top[:TOP_EVENTS]:
            data = [_r(_sum(e["time"] for r in cell for e in r["fg"] if e["event"] == ev), 1) for cell in cells]
            if any(data):
                series.append({"name": ev, "data": data})
        if series:
            panels.append(p_line("Top 이벤트 추이(foreground)", s.labels, series, "초/리포트", ["AWR › Foreground Wait Events"], wide=True, tags=tag))
        if top:
            rows = [[ev, cls_of.get(ev, ""), int(agg[ev]["waits"]), _r(agg[ev]["time"], 1), _r(agg[ev]["time"] / agg[ev]["waits"] * 1000, 3) if agg[ev]["waits"] else None,
                     _r(agg[ev]["time"] / dbt * 100, 2) if dbt else None, _r(agg[ev]["pct"], 2), agg[ev]["n"]] for ev in top[:30]]
            panels.append(p_table("Top 이벤트(foreground) — 구간 합계",
                                  ["이벤트", "Wait class", "대기 횟수", "대기 시간(초)", "평균(ms)", "DB Time 대비 %", "한 구간 최대 %", "나온 리포트"], rows,
                                  ["AWR › Foreground Wait Events", "AWR › Top 10 Foreground Events"], tags=tag,
                                  note="Wait class 는 Top 10 표에 한 번이라도 든 이벤트만 채워진다. 평균(ms) = 합계 시간 ÷ 합계 횟수.", key="awr.wait.top" if rk else ""))

    # 이벤트별 평균 대기 — 계열은 인스턴스(느려진 노드가 보인다)
    total: dict[str, float] = {}
    for r in s.reports:
        for e in r["fg"]:
            total[e["event"]] = total.get(e["event"], 0) + (e["time"] or 0)
    for ev in sorted(total, key=lambda k: -total[k])[:6]:
        series = s.by_inst(lambda r, n=ev: next((_r(e["avg_ms"], 3) for e in r["fg"] if e["event"] == n), None))
        if _has(series):
            panels.append(p_line(f"{ev} — 평균 대기", s.labels, series, "ms", ["AWR › Foreground Wait Events"]))
    return {"id": "wait", "label": "대기", "pickers": _inst_picker(s), "panels": panels}


_SQL_METRICS = [("elapsed", "경과시간", "sql_elapsed", "AWR › SQL ordered by Elapsed Time"), ("cpu", "CPU 시간", "sql_cpu", "AWR › SQL ordered by CPU Time")]


def _screen_sql(s: AwrSet) -> dict:
    panels: list[dict] = []
    seen = []
    for key in s.keys():
        cells = s.cells(key)
        for mid, mlabel, field, src in _SQL_METRICS:
            agg: dict[str, dict] = {}
            for cell in cells:
                for r in cell:
                    for q in r[field]:
                        a = agg.setdefault(q["sql_id"], {"value": 0.0, "elapsed": 0.0, "execs": 0.0, "n": 0, "pct": 0.0, "cpu_w": 0.0, "io_w": 0.0, "module": "", "text": ""})
                        v = q["value"] or 0
                        a["value"] += v
                        a["elapsed"] += q["elapsed"] or 0
                        a["execs"] += q["execs"] or 0
                        a["n"] += 1
                        a["pct"] = max(a["pct"], q["pct_total"] or 0)
                        a["cpu_w"] += (q["pct_cpu"] or 0) * (q["elapsed"] or 0)
                        a["io_w"] += (q["pct_io"] or 0) * (q["elapsed"] or 0)
                        a["module"] = a["module"] or q["module"]
                        a["text"] = a["text"] or q["text"]
            if not agg:
                continue
            if mid not in seen:
                seen.append(mid)
            tag = {"inst": key, "metric": mid}
            top = sorted(agg, key=lambda k: -agg[k]["value"])
            series = []
            for sid in top[:TOP_SQL]:
                data = [_r(_sum(q["value"] for r in cell for q in r[field] if q["sql_id"] == sid), 1) for cell in cells]
                if any(data):
                    series.append({"name": sid, "data": data})
            if series:
                panels.append(p_line(f"Top SQL 추이 — {mlabel}", s.labels, series, "초/리포트", [src], stacked=True, wide=True, tags=tag,
                                     note="리포트의 상위 목록에 든 구간만 값이 있다 — 0 인 자리는 '목록에 없었다' 는 뜻이지 '안 돌았다' 가 아니다."))
            rows = []
            for sid in top[:40]:
                a = agg[sid]
                el = a["elapsed"]
                rows.append([sid, _r(a["value"], 1), int(a["execs"]), _r(a["value"] / a["execs"], 3) if a["execs"] else None, a["n"], _r(a["pct"], 2),
                             _r(a["cpu_w"] / el, 1) if el else None, _r(a["io_w"] / el, 1) if el else None, a["module"], a["text"]])
            panels.append(p_table(f"Top SQL — {mlabel} 합계", ["SQL ID", f"{mlabel}(초)", "실행", "건당(초)", "나온 리포트", "한 구간 최대 %Total", "CPU %", "I/O %", "모듈", "SQL(앞부분)"],
                                  rows, [src], tags=tag, note="합계 = 상위 목록에 든 리포트의 값만 더한 것. 건당 = 합계 ÷ 실행. CPU % · I/O % 는 경과시간으로 가중한 평균. SQL 하나를 시간 흐름으로 보려면 「SQL 추적」 화면.",
                                  key=f"awr.sql.top_{mid}" if key == s.all_key() else ""))
    pickers = _inst_picker(s)
    if len(seen) > 1:
        pickers.append({"key": "metric", "label": "기준", "options": [{"value": m, "label": lab} for m, lab, *_ in _SQL_METRICS if m in seen]})
    return {"id": "sql", "label": "Top SQL", "pickers": pickers, "panels": panels}


SQL_TRACK = 12      # 따라갈 SQL 수 — 구간 전체의 경과시간 합계가 큰 순서


def _screen_sqltrack(s: AwrSet) -> dict:
    """SQL 하나를 구간 전체에서 따라간다 — 언제 · 어느 노드에서 돌았고, 건당 시간이 달라졌는가."""
    total: dict[str, float] = {}
    info: dict[str, dict] = {}
    for r in s.reports:
        for q in r["sql_elapsed"]:
            total[q["sql_id"]] = total.get(q["sql_id"], 0.0) + (q["value"] or 0)
            i = info.setdefault(q["sql_id"], {"module": "", "text": ""})
            i["module"] = i["module"] or q["module"]
            i["text"] = i["text"] or q["text"]
    top = sorted(total, key=lambda k: -total[k])[:SQL_TRACK]
    src = ["AWR › SQL ordered by Elapsed Time"]
    gap = "선이 끊긴 자리 = 그 구간 리포트의 상위 목록에 없었다(안 돌았다는 뜻은 아니다)."
    panels: list[dict] = []

    def find(r: dict, sid: str, field: str = "sql_elapsed") -> dict | None:
        return next((q for q in r[field] if q["sql_id"] == sid), None)

    def per(q: dict | None) -> float | None:
        return q["elapsed"] / q["execs"] if q and q["elapsed"] is not None and q["execs"] else None

    for sid in top:
        tag = {"sql": sid}
        hits = [(slot, i, q) for slot in s.slots for i in s.insts if slot in s.at[i] and (q := find(s.at[i][slot], sid))]
        slots_hit = sorted({h[0] for h in hits})
        el = sum(q["elapsed"] or 0 for *_x, q in hits)
        ex = sum(q["execs"] or 0 for *_x, q in hits)
        pers = [v for v in (per(q) for *_x, q in hits) if v]
        swing = max(pers) / min(pers) if len(pers) > 1 and min(pers) > 0 else None
        # 실행 0회인 구간 = 그 스냅샷 구간 안에 끝나지 않은 실행(시간은 그 구간에, 횟수는 끝난 구간에 적힌다).
        # 이런 SQL 은 구간별 건당이 맞지 않는다 — 구간 전체의 합계 ÷ 실행이 한 번 도는 시간에 가깝다
        unfinished = sum(1 for *_x, q in hits if q["elapsed"] and not q["execs"])
        if unfinished:
            per_hint = f"실행 0회인 구간이 {unfinished}곳 — 한 번이 구간을 넘겨 돈다. 구간별 건당은 참고만"
        elif swing:
            per_hint = f"{swing:.1f}배 차이" + (" — 구간에 따라 크게 달라진다" if swing >= 3 else "")
        else:
            per_hint = ""
        panels.append({**p_stats([
            {"label": "나온 구간", "value": f"{len(slots_hit)} / {len(s.slots)}", "hint": f"{slots_hit[0][5:]} ~ {slots_hit[-1][5:]}" if slots_hit and s.timed else ""},
            {"label": "경과시간 합계", "value": f"{el:,.0f}초", "hint": "상위 목록에 든 구간만"},
            {"label": "실행 합계", "value": f"{ex:,.0f}회"},
            {"label": "건당(합계 ÷ 실행)", "value": f"{el / ex:,.3f}초" if ex else "", "hint": "구간 전체로 본 한 번의 시간"},
            {"label": "구간별 건당 최소 ~ 최대", "value": f"{min(pers):,.3f} ~ {max(pers):,.3f}초" if pers else "", "hint": per_hint},
        ]), "tags": tag})
        panels.append(p_kv("SQL", {"SQL ID": sid, "모듈": info[sid]["module"], "SQL(앞부분)": info[sid]["text"]}, src) | {"tags": tag})
        panels.append(p_line("경과시간", s.labels, s.by_inst(lambda r, sid=sid: _r((find(r, sid) or {}).get("value"), 1)), "초/리포트", src, note=gap, wide=True, tags=tag))
        panels.append(p_line("건당 경과시간", s.labels, s.by_inst(lambda r, sid=sid: _r(per(find(r, sid)), 4)), "초", src, tags=tag,
                             note="실행 횟수는 그대로인데 건당이 뛰면 실행계획 · 데이터량 · 대기가 달라진 것이다 — 그 구간을 「대기」 화면과 같이 본다. "
                                  "실행이 0회인 구간(그 안에 끝나지 않은 실행)은 건당을 구할 수 없어 끊긴다."))
        panels.append(p_line("실행 횟수", s.labels, s.by_inst(lambda r, sid=sid: (find(r, sid) or {}).get("execs")), "회/리포트", src, tags=tag))
        panels.append(p_line("DB Time 대비", s.labels, s.by_inst(lambda r, sid=sid: (find(r, sid) or {}).get("pct_total")), "%", src, tags=tag))
        cpu = s.by_inst(lambda r, sid=sid: _r((find(r, sid, "sql_cpu") or {}).get("value"), 1))
        if any(v is not None for x in cpu for v in x["data"]):
            panels.append(p_line("CPU 시간", s.labels, cpu, "초/리포트", ["AWR › SQL ordered by CPU Time"], tags=tag))
        rows = [[slot, s.inst_name(i), _r(q["elapsed"], 1), q["execs"], _r(per(q), 4), q["pct_total"], q["pct_cpu"], q["pct_io"]] for slot, i, q in hits]
        panels.append(p_table("구간별 값", ["구간 시작", "인스턴스", "경과시간(초)", "실행", "건당(초)", "%Total", "%CPU", "%IO"], rows[:400], src, tags=tag))
    opts = [{"value": sid, "label": sid, "hint": f"{total[sid]:,.0f}초 · {info[sid]['text'][:60]}"} for sid in top]
    return {"id": "sqltrack", "label": "SQL 추적", "pickers": [{"key": "sql", "label": "SQL", "options": opts}] if opts else [], "panels": panels}


def _screen_os(s: AwrSet) -> dict:
    panels: list[dict] = []
    busy = s.by_inst(lambda r: r["host_busy"])
    if _has(busy):
        panels.append(p_line("호스트 CPU 사용률", s.labels, busy, "%", ["AWR › Host CPU"], wide=True, key="awr.os.host_cpu",
                             note="100 − %Idle. 그 서버에서 도는 모든 것(다른 DB · OS 포함)의 사용률이고, 리포트 구간의 평균이라 짧은 튐은 묻힌다."))
        rows = []
        for i, ser in zip(s.insts, busy, strict=True):
            vals = [(v, lab) for v, lab in zip(ser["data"], s.labels, strict=True) if v is not None]
            if vals:
                top = max(vals)
                rows.append([s.inst_name(i), _r(sum(v for v, _ in vals) / len(vals), 1), top[0], top[1], sum(1 for v, _ in vals if v >= 80), len(vals)])
        panels.append(p_table("호스트 CPU — 인스턴스별", ["인스턴스", "평균 %", "최대 %", "최대였던 구간", "80% 이상인 구간", "구간 수"], rows, ["AWR › Host CPU"],
                              key="awr.os.host_cpu_table"))
    for title, fn, unit, src, note in (
        ("%User", lambda r: r["host_user"], "%", "AWR › Host CPU", ""),
        ("%System", lambda r: r["host_sys"], "%", "AWR › Host CPU", ""),
        ("I/O 대기(%WIO)", lambda r: r["host_wio"], "%", "AWR › Host CPU", ""),
        ("Load average(구간 끝)", lambda r: r["load_avg"], "", "AWR › Host CPU", ""),
        ("이 인스턴스가 쓴 CPU(%Total CPU)", lambda r: r["inst_cpu"], "%", "AWR › Instance CPU", "호스트 전체 CPU 중 이 인스턴스가 쓴 몫."),
        ("세션 수(구간 끝)", lambda r: r["sessions"], "개", "AWR › 스냅샷 정보", ""),
    ):
        series = s.by_inst(fn)
        if _has(series):
            panels.append(p_line(title, s.labels, series, unit, [src], note=note))
    for name in list(OrderedDict.fromkeys(k for r in s.reports for k in r["mem"])):
        if name.lower().startswith("host mem"):
            continue
        series = s.by_inst(lambda r, n=name: r["mem"].get(n))
        if _has(series):
            panels.append(p_line(name, s.labels, series, "", ["AWR › Memory Statistics"], note="구간 끝의 값."))
    return {"id": "os", "label": "OS · 메모리", "pickers": [], "panels": panels}


# ── 입구 ─────────────────────────────────────────────────────────────

def build_awr_view(reports: list[dict], skipped: list[tuple[str, str]], files: int, findings: bool = True) -> dict:
    """AWR 리포트만 넣었을 때의 화면 정의. `findings` = 진단결과(app/perf_rules.py)를 싣나 — 다른 자료와 합칠 때는 합친 쪽이 모든 자료로 만든다."""
    if not reports:
        why = f" (예: {skipped[0][0]} — {skipped[0][1]})" if skipped else ""
        raise BundleError("AWR HTML 리포트를 찾지 못했습니다" + why)
    from app.perf_awrcmp import compare_input, screen_compare  # 순환 참조 회피
    from app.perf_awrexa import exa_names, screen_exadata
    s = AwrSet(reports)
    overview, meta = _screen_overview(s, skipped, files)
    meta["names"] = merge_names(meta["names"], exa_names(s.reports))
    cmp_in = compare_input(s)             # 시간 자리가 둘 이상일 때만 — 구간을 바꾸면 이 재료가 되돌아온다(app/perf_awrcmp.py)
    screens = [overview] + ([screen_compare(cmp_in)] if cmp_in else []) + [
        _screen_load(s), _screen_wait(s), _screen_sql(s), _screen_sqltrack(s), _screen_os(s), screen_exadata(s)]
    meta.update({"files": files, "files_with_data": len(s.reports), "exa_files": 0, "exa_files_with_data": 0,
                 "parser_basis": AWR_BASIS, "verified_note": AWR_VERIFIED_NOTE, "version_mismatch": False})
    view = {"meta": meta, "screens": [x for x in screens if x["id"] == "overview" or x["panels"]]}
    if cmp_in:
        view["compare_input"] = cmp_in
    if findings:
        from app.perf_rules import findings_view
        view["findings"] = findings_view(awr=s, cmp_in=cmp_in)
    return view


class AwrReader:
    """HTML 을 한 장씩 받아 읽는다 — 원문은 버리고 읽은 값만 쌓는다. 다 받으면 build_awr_view(reader.reports, reader.skipped, reader.files)."""

    def __init__(self, skipped: list[tuple[str, str]] | None = None):
        self.reports: list[dict] = []
        self.skipped = [] if skipped is None else skipped      # 같은 목록에 이어 적는다 — 부르는 쪽이 넘긴 목록이면 거기에
        self.files = 0
        self.total = 0

    def add(self, name: str, raw: bytes | str) -> None:
        """`name` 은 경로여도 된다(폴더/…/파일.html) — 파일 이름은 r["file"], 폴더는 r["folder"](두 구간 비교가 폴더로 구간을 가른다)."""
        path = name.replace("\\", "/")
        folder, _, name = path.rpartition("/")
        self.files += 1
        if self.files > MAX_REPORTS:
            raise BundleError(f"리포트가 너무 많습니다(최대 {MAX_REPORTS}장). 기간을 나눠 올려 주세요.")
        size = len(raw)
        self.total += size
        if self.total > MAX_TOTAL_HTML_BYTES:
            raise BundleError("전체 크기가 너무 큽니다. 기간을 나눠 올려 주세요.")
        if size > MAX_FILE_BYTES:
            self.skipped.append((name, f"파일이 너무 크다({size // 1024 // 1024}MB)"))
            return
        html = raw if isinstance(raw, str) else _decode(raw)
        try:
            r = read_report(name, html)
        except Exception as e:      # 처음 보는 모양의 리포트 한 장 때문에 전체를 버리지 않는다 — 걸러 낸 목록에 남긴다
            logger.warning("AWR HTML 을 읽다 실패: %s — %s: %s", name, type(e).__name__, e)
            self.skipped.append((name, f"읽다 실패: {type(e).__name__}"))
            return
        if r is None:
            self.skipped.append((name, "AWR 리포트가 아니거나 처음 보는 모양(RAC 전체 리포트 awrgrpt 는 아직 읽지 않는다)"))
        else:
            r["folder"] = folder
            self.reports.append(r)


def parse_awr_files(items: Iterable[tuple[str, bytes | str]], skipped: list[tuple[str, str]] | None = None) -> dict:
    """(파일 이름, 내용) 들 → 화면 정의. 한 장씩 읽고 원문은 버린다. `skipped` = 부르는 쪽이 이미 걸러 낸 파일(이름, 까닭)."""
    rd = AwrReader(skipped)
    for name, raw in items:
        rd.add(name, raw)
    return build_awr_view(rd.reports, rd.skipped, rd.files)


def awr_part(view: dict) -> dict:
    """AWR 화면 정의 → 다른 자료와 합칠 조각(app/perf_intake.py) — 개요의 숫자 줄 · 개요의 나머지 패널 · 나머지 화면 · 걸러 낸 것 · meta."""
    ov = view["screens"][0]
    summary = next(p for p in ov["panels"] if p.get("role") == "summary")
    notes = next((p for p in ov["panels"] if p.get("role") == "notes"), None)
    rest = [p for p in ov["panels"] if p is not summary and p is not notes]
    m = view["meta"]
    head = dict(summary, title="AWR")
    label = f"AWR 리포트 {m['reports']}장 · {m['db_name']}" + (f" · {m['begin'][5:16]} ~ {m['end'][5:16]}" if m.get("begin") else "")
    return {"kind": "awr", "label": label, "summary": head, "overview": rest, "screens": view["screens"][1:],
            "notes": notes["rows"] if notes else [], "meta": m, "compare_input": view.get("compare_input")}


def iter_zip_html(data: bytes):
    """zip 안의 .html — (zip 안의 경로, 내용). 크기 한도는 parse_awr_files 가 본다."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise BundleError("zip 파일이 아닙니다.") from e
    for i in zf.infolist():
        name = i.filename.replace("\\", "/")
        base = name.rsplit("/", 1)[-1]
        if i.is_dir() or not base.lower().endswith((".html", ".htm")) or base.startswith("._") or "__MACOSX/" in name:
            continue
        with zf.open(i) as fh:
            yield name, fh.read(MAX_FILE_BYTES + 1)      # 경로째 — 폴더로 두 구간을 가른다


def parse_awr_zip(data: bytes) -> dict:
    if len(data) > MAX_ZIP_BYTES:
        raise BundleError(f"파일이 너무 큽니다(최대 {MAX_ZIP_BYTES // 1024 // 1024}MB).")
    return parse_awr_files(iter_zip_html(data))
