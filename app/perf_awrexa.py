"""⑥ DB성능관리 › 1.분석 — AWR HTML 리포트의 **Exadata** 숫자 → 화면 하나 (2단계 나머지, 2026-12-05).

정기 점검 보고서가 Exadata 장비에서 짚는 것을 리포트 여러 장에서 시간 순으로 잇는다:
스마트 스캔이 일을 했나(대상 · Passthru 와 그 까닭 · 줄인 전송 · Storage Index · 압축), 단일 블록 읽기를 어디서 읽었나
(Flash · PMEM · RDMA · 디스크), 셀 서버 I/O(디스크 종류별 IOPS · MB/s · 지연 · 사용률, 디스크 I/O 의 출처, 셀 CPU), 셀 · 디스크 이상치, 구성.
결과는 app/perf_awrset.py 의 다른 화면과 같은 패널 목록이다.

숫자는 두 곳에서 온다
  · DB 쪽 — Instance Activity Stats 의 cell … 통계. 인스턴스마다 다르다. 11g 리포트에도 있다.
  · 셀 쪽 — 리포트 끝의 Exadata 구역. **셀 전체의 숫자**라 같은 스냅샷이면 인스턴스마다의 리포트에 똑같이 찍힌다
    (실제 리포트 114장 — 57구간 × 2인스턴스, 다른 곳 0). 그래서 시간 자리마다 한 장의 것만 쓴다 — 더하면 두 배가 된다.
    그 셀을 같이 쓰는 다른 DB 와 ASM 의 I/O 도 들어 있다(표의 OTHER · ASM 줄).

표 읽기: Exadata 구역의 표는 머리줄이 두세 줄이고 colspan · rowspan 이 섞이며 값 칸에도 colspan 이 붙는다 — 열 자리를 펼쳐
'묶음 / 이름' 경로로 찾는다(`_grid`). 머리줄이 값 줄보다 짧은 표도 있다: Smart I/O 표는 Hard Disk 묶음의 아랫줄 이름이 빠져 있어
그 뒤 이름이 두 칸씩 밀린다. 그 표는 맨 윗줄 묶음 안의 자리로 읽고, `%` 열이 MB 열로 다시 계산한 값과 맞는지 본다 — 안 맞으면 읽지 않고 적는다.

Exadata 인지는 셀만 세는 통계(대상 · 돌려받은 바이트 · Flash Cache 적중)나 셀 구역으로 가린다 — `cell physical IO interconnect bytes` 는
Exadata 가 아니어도 0 이 아닐 수 있어(모든 물리 I/O 를 센다) 그것만으로는 화면을 열지 않는다. 11g 리포트에는 셀 구역이 없다 — DB 쪽 통계로만 그린다.
스마트 스캔이 돌지 않은 리포트(대상만 세고 돌려받은 바이트 0 · cell smart 대기 없음)는 비율에서 뺀다 — 넣으면 '줄인 전송 100%' 가 된다.

검증: 19c 2노드 RAC · X9M 리포트 한 벌(114장, 스마트 스캔이 거의 다 Passthru 였던 시스템)과 11.2 리포트 5장(셀 구역 없음 — DB 쪽에서
Storage Index · 압축 풀기가 일한 구간이 있다). 셀 쪽 Smart I/O 표에서 Storage Index 가 일한 모양과 이상치 줄, 12c 리포트는 아직 못 봤다.
DB · LLM 을 쓰지 않는다.
"""
from __future__ import annotations

import html as _html
import re
from collections import OrderedDict

from app.perf_awrset import _TABLE_END_RE, _TABLE_RE, AwrSet, _db_time_s, _ms, _n, _r, _sum
from app.perf_bundle import p_kv, p_line, p_stats, p_table

EXA_VERIFIED_NOTE = ("19c 2노드 RAC · X9M 리포트 한 벌(114장 — 스마트 스캔이 거의 다 Passthru 였다)과 11.2 리포트 5장(셀 구역 없음, DB 쪽 통계만)으로 확인. "
                     "셀 쪽 Smart I/O 표에서 Storage Index 가 일한 모양, 이상치 줄의 실제 모양, 12c 리포트는 아직 못 봤다")

MB = 1024 * 1024
GB = MB * 1024
MAX_OFFLOAD_SQL = 25

# ── 표 고르기 ──────────────────────────────────────────────────────────
# summary 문구(소문자 · 공백 정리) 안에 이 조각이 있으면 그 표다. '=' 로 시작하면 문구 전체가 같아야 한다(앞부분이 같은 표가 여럿 있다).
_CELL_TABLES = [
    ("model", "model configuration of exadata cells"),
    ("version", "version configuration of exadata cells"),
    ("storage", "storage information of exadata cells"),
    ("celldisk", "celldisk information of exadata cells"),
    ("asm", "displays asm diskgroups"),
    ("iorm", "displays iorm objective"),
    ("fcconf", "=this table displays flash cache configuration"),
    ("pmemconf", "displays pmem cache configuration"),
    ("cellio", "summary of cell server io"),
    ("fcperf", "=this table contains flash cache performance summary"),
    ("sources", "possible sources of disk activity"),
    ("single", "flash cache performance summary single block reads"),      # 같은 문구의 표가 둘(대기 분포 · Database IOs)
    ("smart", "displays smart i/o statistics"),
    ("reasons", "top io reasons by requests per cell"),                    # 같은 문구가 둘(요청 순 · MB 순) — 앞의 것
    ("cellcpu", "displays the top cells by cpu"),
    ("dbs", "displays the top databases by iops"),                         # 같은 문구가 넷 — 셀 이름이 없는 요청 순
    ("outlier", "outliers of"),
]
_STATS_NEEDLE = "displays instance activity statistics"      # 'key instance activity' 표와 가른다
_SQL_NEEDLE = "top sql by offload eligible bytes"

# DB 쪽 통계(Instance Activity Stats) — 이름(소문자) → 키. 값은 (Total, per Second)
_STATS = {
    "physical read total bytes": "read_bytes",
    "physical read total io requests": "read_reqs",
    "cell physical io bytes eligible for predicate offload": "eligible",
    "cell physical io interconnect bytes": "interconnect",
    "cell physical io interconnect bytes returned by smart scan": "returned",
    "cell physical io bytes saved by storage index": "si_saved",
    "cell io uncompressed bytes": "uncompressed",
    "cell num bytes in passthru during predicate offload": "passthru",
    "cell num smart io sessions using passthru mode due to user": "pt_user",
    "cell num smart io sessions using passthru mode due to cellsrv": "pt_cellsrv",
    "cell num smart io sessions using passthru mode due to timezone": "pt_timezone",
    "cell flash cache read hits": "flash_hits",
    "cell pmem cache read hits": "pmem_hits",
    "cell rdma reads": "rdma",
    "hcc scan rdbms bytes compressed": "hcc_c",
    "hcc scan rdbms bytes decompressed": "hcc_d",
}
_STATS_PREFIX = [("cell physical io bytes sent directly to db node", "reverse")]      # 버전마다 꼬리가 다르다
# 이 셋 중 하나라도 0 이 아니면 Exadata 다 — 셀만 세는 통계. interconnect 는 넣지 않는다(Exadata 가 아니어도 모든 물리 I/O 로 쌓일 수 있다)
DB_SIGNALS = ("eligible", "returned", "flash_hits")


def exa_db_signal(r: dict) -> bool:
    """리포트 한 장(read_report 의 dict)의 DB 쪽 통계가 Exadata 를 가리키나."""
    stats = (r.get("exa") or {}).get("stats") or {}
    return any((stats.get(k) or (None,))[0] for k in DB_SIGNALS)


def exa_stat(r: dict, k: str, i: int = 0):
    """리포트 한 장의 DB 쪽 cell 통계 하나 — i = 0 합계, 1 초당."""
    v = ((r.get("exa") or {}).get("stats") or {}).get(k)
    return v[i] if v else None


def no_smart_scan(r: dict) -> bool:
    """대상은 셌는데 스마트 스캔이 돌지 않은 구간 — 돌아온 바이트가 0 이고 cell smart … 대기도 없다. 실제 리포트 4장이 그랬다
    (큰 읽기가 direct path read · cell multiblock physical read 로 갔다). 비율에 넣으면 '줄인 전송 100% · Passthru 0%' 가 된다.
    대기만으로 가르지 않는다 — 합이 1ms 가 안 되는 대기는 리포트에 안 찍힌다(돌아온 바이트가 있는데 대기가 없는 리포트 7장).
    「Exadata」 화면과 2.진단결과(app/perf_rules.py)가 같이 쓴다."""
    return bool(exa_stat(r, "eligible")) and exa_stat(r, "returned") == 0 and not any(e["event"].startswith("cell smart") for e in r["fg"])
# Passthru 까닭 — Oracle Exadata 문서(Smart I/O 점검)의 설명을 줄인 것
PASSTHRU_REASONS = [
    ("pt_timezone", "DB 시간대(timezone) 업그레이드 중"),
    ("pt_cellsrv", "셀 서버(cellsrv)가 넘기지 못함"),
    ("pt_user", "사용자 설정(cell_offload_processing 등)"),
]

# 줄 · 칸은 여는 태그부터 다음 줄 · 칸 앞까지로 자른다 — 닫는 태그를 찾지 않는다. 실제 리포트는 빈 칸을 <td/> 로 쓰는데,
# 닫는 태그를 찾으면 그 빈 칸이 다음 칸의 글자를 삼킨다(머리줄이 값 줄로 읽히고 값 줄은 칸이 모자랐다 — 줄 수는 그대로라 안 보인다)
_TR_SPLIT = re.compile(r"<tr\b[^>]*>", re.I)
_CELL_SPLIT = re.compile(r"<(t[hd])\b([^>]*)>", re.I)
_SPAN_RE = re.compile(r"\b(colspan|rowspan)\s*=\s*[\"']?(\d+)", re.I)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _rows(frag: str) -> list[str]:
    """표 조각 → 줄마다의 글(여는 <tr> 다음부터 다음 <tr> 앞까지). 여는 태그로 한 번에 자른다 — 앞을 내다보는 정규식은 두 배 느렸다."""
    return _TR_SPLIT.split(frag)[1:]


def _cells(tr: str) -> list[tuple[str, str, str]]:
    """줄 하나 → (태그, 속성, 글) — 칸은 여는 태그부터 다음 칸 앞까지."""
    p = _CELL_SPLIT.split(tr)
    return [(p[i], p[i + 1], p[i + 2]) for i in range(1, len(p), 3)]


def _text(s: str) -> str:
    return _WS_RE.sub(" ", _html.unescape(_TAG_RE.sub(" ", s))).strip()


def _key(s: str) -> str:
    """열 이름 맞추기 — 소문자, 공백 하나, '% Disk' 와 '%Disk' 를 같게."""
    return re.sub(r"%\s+", "%", _WS_RE.sub(" ", s or "")).strip().lower()


# ── 표 하나 → 덩어리들 ─────────────────────────────────────────────────

class _Block:
    """표 안의 한 덩어리 — 머리줄(펼쳐서 열마다 '묶음 / 이름' 경로)과 값 줄(열 자리에 맞춘 것)."""

    def __init__(self, head: list[list[str]], rows: list[list[str]]):
        self.head, self.rows = head, rows
        width = max([len(h) for h in head] + [len(r) for r in rows] + [0])
        self.paths: list[tuple[str, ...]] = []
        for c in range(width):
            parts: list[str] = []
            for h in head:
                t = h[c] if c < len(h) else ""
                if t and (not parts or parts[-1] != t):
                    parts.append(t)
            self.paths.append(tuple(parts))
        self.title = next((t for t in (head[0] if head else []) if t), "")
        self._keys = [{_key(x) for x in p} for p in self.paths]
        self._cols: dict[tuple[str, ...], int | None] = {}

    def col(self, *names: str) -> int | None:
        """경로에 이 이름들이 다 든 첫 열(이름 하나하나는 경로의 한 마디와 같아야 한다 — 'Total' 이 '% Total' 에 걸리지 않게)."""
        if names not in self._cols:
            want = [_key(n) for n in names]
            self._cols[names] = next((i for i, parts in enumerate(self._keys) if all(w in parts for w in want)), None)
        return self._cols[names]

    def get(self, row: list[str], *names: str) -> str | None:
        i = self.col(*names)
        return row[i] if i is not None and i < len(row) else None

    def group(self, name: str) -> int | None:
        """맨 윗 머리줄에서 그 묶음이 시작하는 열."""
        k = _key(name)
        return next((i for i, t in enumerate(self.head[0] if self.head else []) if _key(t) == k), None)


def _grid(frag: str) -> list[_Block]:
    """표 조각 → 덩어리 목록. 머리줄(th 만, 빈 td 는 섞여도 된다)은 colspan 만큼 글자를 펼치고 rowspan 은 아랫줄로 내린다.
    값 줄의 colspan 칸은 첫 자리에 값, 나머지는 빈칸. 값 줄 뒤에 다시 머리줄이 오면 같은 표 안의 새 덩어리다."""
    blocks: list[_Block] = []
    head: list[list[str]] = []
    rows: list[list[str]] = []
    carry: dict[int, tuple[str, int]] = {}      # rowspan 으로 아랫줄에 내려오는 머리 칸: 열 → (글자, 남은 줄)
    for tr in _rows(frag):
        cells = []
        for tag, attrs, body in _cells(tr):
            span = {k.lower(): int(v) for k, v in _SPAN_RE.findall(attrs)}
            cells.append((tag.lower() == "th", max(1, span.get("colspan", 1)), max(1, span.get("rowspan", 1)), _text(body)))
        if not cells:
            continue
        if any(c[0] for c in cells) and all(c[0] or not c[3] for c in cells):
            if rows:
                blocks.append(_Block(head, rows))
                head, rows, carry = [], [], {}
            line: list[str] = []
            pending = list(cells)
            while pending or len(line) in carry:
                if len(line) in carry:
                    t, left = carry.pop(len(line))
                    if left > 1:
                        carry[len(line)] = (t, left - 1)
                    line.append(t)
                    continue
                _th, cs, rs, t = pending.pop(0)
                for _k in range(cs):
                    if rs > 1:
                        carry[len(line)] = (t, rs - 1)
                    line.append(t)
            head.append(line)
        else:
            carry = {}
            line = []
            for _th, cs, _rs, t in cells:
                line.append(t)
                line.extend([""] * (cs - 1))
            rows.append(line)
    if head or rows:
        blocks.append(_Block(head, rows))
    return blocks


# ── 리포트 한 장 ──────────────────────────────────────────────────────

def read_exa(html: str) -> dict | None:
    """리포트 한 장의 Exadata 숫자 — {cell: 셀 쪽 표(구역이 없으면 {}), stats: DB 쪽 cell 통계, sql: 오프로드 대상 Top SQL}. 하나도 없으면 None."""
    x: dict[str, list[tuple[str, str]]] = {}
    stats: dict[str, tuple] = {}
    sql: list[dict] = []
    for m in _TABLE_RE.finditer(html):
        summary = _WS_RE.sub(" ", m.group(1)).strip().lower()
        if _STATS_NEEDLE in summary:
            key = "stats"
        elif _SQL_NEEDLE in summary:
            key = "sql"
        else:
            key = next((k for k, n in _CELL_TABLES if (summary == n[1:] if n.startswith("=") else n in summary)), None)
            if key is None:
                continue
        end = _TABLE_END_RE.search(html, m.end())
        frag = html[m.start(): end.start() if end else len(html)]
        if key == "stats":
            stats = _read_stats(frag)
        elif key == "sql":
            sql = _read_offload_sql(frag)
        else:
            x.setdefault(key, []).append((summary, frag))
    cell = _read_cell(x) if x else {}
    if not cell and not stats and not sql:
        return None
    return {"cell": cell, "stats": stats, "sql": sql}


def _read_stats(frag: str) -> dict[str, tuple]:
    """Instance Activity Stats 에서 필요한 줄만(600줄 남짓 — 이름이 걸리는 줄만 칸을 나눈다)."""
    out: dict[str, tuple] = {}
    for tr in _rows(frag):
        low = tr.lower()
        if "cell" not in low and "physical read total" not in low and "hcc scan rdbms bytes" not in low:
            continue
        cells = [_text(c[2]) for c in _cells(tr)]
        if len(cells) < 3:
            continue
        name = _key(cells[0])
        k = _STATS.get(name) or next((v for p, v in _STATS_PREFIX if name.startswith(p)), None)
        if k:
            out[k] = (_n(cells[1]), _n(cells[2]))
    return out


def _read_offload_sql(frag: str) -> list[dict]:
    b = next(iter(_grid(frag)), None)
    out = []
    for r in (b.rows if b else [])[:MAX_OFFLOAD_SQL]:
        sid = b.get(r, "SQL Id")
        if sid:
            out.append({"sql_id": sid, "elig_gb": _n(b.get(r, "Offload Elig (GB)")), "ic_gb": _n(b.get(r, "Inter connect(GB)")),
                        "unc_gb": _n(b.get(r, "Uncompress (GB)")), "execs": _n(b.get(r, "Executions")),
                        "module": b.get(r, "SQL Module") or "", "text": (b.get(r, "SQL Text") or "")[:80]})
    return out


def _read_cell(x: dict[str, list[tuple[str, str]]]) -> dict:
    """셀 쪽 표들 → 값 묶음. 표마다 없으면 그 키가 없다."""
    out: dict = {}

    def blocks(key: str) -> list[_Block]:
        frags = x.get(key) or []
        return _grid(frags[0][1]) if frags else []

    def block(key: str) -> _Block | None:
        return next(iter(blocks(key)), None)

    if (b := block("model")) and b.rows:
        r = b.rows[0]
        out["model"] = {"model": re.sub(r"^Oracle Corporation\s+", "", b.get(r, "Model") or ""), "cpu": b.get(r, "CPU Count") or "",
                        "mem_gb": _n(b.get(r, "Memory (GB)")), "cells": _n(b.get(r, "# Cells")), "names": b.get(r, "Cells") or ""}
    if b := block("version"):
        out["versions"] = [(b.get(r, "Package Type") or "", b.get(r, "Package Version") or "") for r in b.rows if b.get(r, "Package Version")]
    if (b := block("storage")) and b.rows:
        r = b.rows[0]          # 첫 줄 = 같은 구성의 셀 한 대 몫, 'Total (N)' 줄 = 합
        out["storage"] = {"flash_gb": _n(b.get(r, "Size (GB)", "Flash Cache")), "pmem_gb": _n(b.get(r, "Size (GB)", "PMEM Cache")),
                          "flashlog_gb": _n(b.get(r, "Size (GB)", "Flash Log")), "griddisks": _n(b.get(r, "# Griddisks"))}
    if b := block("celldisk"):
        out["celldisks"] = [(b.get(r, "Disk Type") or "", _n(b.get(r, "Celldisk Size (GB)")), _n(b.get(r, "# Celldisks"))) for r in b.rows if b.get(r, "Disk Type")]
    if b := block("asm"):
        out["asm"] = [(b.get(r, "Disk Group") or "", _n(b.get(r, "Size (GB)")), _n(b.get(r, "Used (GB)")), _n(b.get(r, "# Griddisks")),
                       b.get(r, "Redundancy") or "", b.get(r, "State") or "") for r in b.rows if b.get(r, "Disk Group")]
    if (b := block("iorm")) and b.rows:
        out["iorm"] = b.get(b.rows[0], "End") or b.get(b.rows[0], "Begin") or ""
    if (b := block("fcconf")) and b.rows:
        r = b.rows[0]
        out["fcconf"] = {"mode": b.get(r, "Mode") or "", "status": b.get(r, "Status") or "", "size_gb": _n(b.get(r, "Size (GB)"))}
    if (b := block("pmemconf")) and b.rows:
        out["pmemconf"] = {"mode": b.get(b.rows[0], "Mode") or "", "size_gb": _n(b.get(b.rows[0], "Size (GB)"))}

    if b := block("cellio"):
        io: OrderedDict = OrderedDict()
        for r in b.rows:
            dt = b.get(r, "Disk Type")
            if dt:
                io[dt] = {"iops": _n(b.get(r, "IOPs", "Total")), "mbps": _n(b.get(r, "IO MB/s", "Total")), "lat_ms": _ms(b.get(r, "Latency", "Average")),
                          "util": _n(b.get(r, "%Disk Utilization")), "disks": _n(b.get(r, "#Disks"))}
        out["cellio"] = io
    if b := block("fcperf"):        # 머리줄 없는 '이름 | 값' 표. 'Database … Hit %' 줄은 음수가 나오기도 해 쓰지 않는다
        kv = {_key(r[0]): r[1] for r in b.rows if len(r) > 1}

        def pick(prefix: str):
            return next((_n(v) for k, v in kv.items() if k.startswith(prefix)), None)
        out["fcperf"] = {"oltp": pick("cell flash cache oltp hit"), "scan": pick("cell flash cache scan hit"), "pmem": pick("cell pmem cache hit")}
    for b in blocks("sources"):
        t = _key(b.title)
        if t.startswith("i/o per second"):
            out["sources"] = OrderedDict((r[0], _n(r[1]) if len(r) > 1 else None) for r in b.rows if r and r[0])
    for _s, frag in x.get("single", []):
        for b in _grid(frag):
            t = _key(b.title)
            if t == "database ios":
                out["dbios"] = {_key(r[0]): _n(b.get(r, "per Sec")) for r in b.rows if r and r[0]}
            elif t == "small reads distribution":
                out["smalldist"] = OrderedDict((r[0], (_n(b.get(r, "%Small Reads")), _n(b.get(r, "Small Reads/s")))) for r in b.rows if r and r[0])
            elif t.startswith("small reads - "):
                kind = b.title.split("-", 1)[1].strip()
                w = [(_n(b.get(r, "Total Small Reads/s")) or 0, _ms(b.get(r, "Latency"))) for r in b.rows]
                w = [(n, ms) for n, ms in w if ms is not None]
                if w:
                    tot = sum(n for n, _ in w)
                    out.setdefault("smalllat", OrderedDict())[kind] = sum(n * ms for n, ms in w) / tot if tot else w[0][1]

    if b := block("smart"):
        smart = _read_smart(b)
        if smart is None:
            out["smart_bad"] = True
        elif smart:
            out["smart"] = smart
    if b := block("reasons"):
        rs: OrderedDict = OrderedDict()
        cell = ""
        for r in b.rows:
            cell = b.get(r, "Cell Name") or cell          # 셀 이름은 그 셀의 첫 줄에만 있다
            reason = b.get(r, "IO Reason")
            if cell.lower().startswith("total") and reason:
                rs[reason] = (_n(b.get(r, "Requests", "per Sec")), _n(b.get(r, "MB", "per Sec")))
        out["reasons"] = rs
    if b := block("cellcpu"):
        out["cellcpu"] = OrderedDict((b.get(r, "Cell Name"), _n(b.get(r, "% CPU"))) for r in b.rows if b.get(r, "Cell Name"))
    for _s, frag in x.get("dbs", []):
        b = next(iter(_grid(frag)), None)
        if b and b.col("Cell Name") is None and b.col("IO Requests", "per Sec") is not None and b.col("IO Throughput (MB)", "per Sec") is not None:
            out["dbs"] = [(b.get(r, "DB Name") or "", _n(b.get(r, "IO Requests", "per Sec")), _n(b.get(r, "IO Requests", "Flash")),
                           _n(b.get(r, "IO Requests", "Total Requests")), _n(b.get(r, "IO Throughput (MB)", "per Sec")))
                          for r in b.rows if b.get(r, "DB Name")]
            break
    if x.get("outlier"):
        out["outliers"] = _read_outliers(x["outlier"])
        out["outlier_tables"] = len(x["outlier"])
    return out


_SMART_GROUPS = ("MB Requested", "Storage Index", "Flash Cache", "Hard Disk", "Offload", "Passthru", "Reverse Offload")


def _read_smart(b: _Block) -> OrderedDict | None:
    """Smart I/O 표 — 셀(과 'Total (N)')마다. 아랫 머리줄이 두 칸 모자라(Hard Disk 묶음의 이름이 없다) 이름으로 못 찾는다:
    맨 윗줄 묶음이 시작하는 열 + 묶음 안의 자리로 읽는다. 그리고 Flash Cache · Passthru 의 % 가 MB ÷ 요청 MB 와 맞는지 본다 —
    하나라도 안 맞으면 None(열을 잘못 짚었다)."""
    g = {name: b.group(name) for name in _SMART_GROUPS}
    if g["MB Requested"] is None or g["Passthru"] is None:
        return None

    def at(r: list[str], grp: str, k: int):
        i = g[grp]
        return _n(r[i + k]) if i is not None and i + k < len(r) else None
    out: OrderedDict = OrderedDict()
    for r in b.rows:
        name = r[0] if r else ""
        if not name:
            continue
        v = {"mb": at(r, "MB Requested", 1), "mbps": at(r, "MB Requested", 2), "si_mb": at(r, "Storage Index", 0), "si_pct": at(r, "Storage Index", 2),
             "fc_mb": at(r, "Flash Cache", 0), "fc_pct": at(r, "Flash Cache", 2), "hd_mb": at(r, "Hard Disk", 0),
             "off_mb": at(r, "Offload", 0), "off_pct": at(r, "Offload", 2), "pass_mb": at(r, "Passthru", 0), "pass_pct": at(r, "Passthru", 2),
             "rev_mb": at(r, "Reverse Offload", 0), "rev_pct": at(r, "Reverse Offload", 2)}
        for mb, pct in (("fc_mb", "fc_pct"), ("pass_mb", "pass_pct")):
            if v["mb"] and v[mb] is not None and v[pct] is not None and abs(v[mb] / v["mb"] * 100 - v[pct]) > 1.0:
                return None
        out[name] = v
    return out


_OUTLIER_LABEL = [
    ("cell outliers of os statistics", "셀 — OS 통계(IOPS · MB/s · 사용률)"),
    ("disk outliers of os statistics", "디스크 — OS 통계"),
    ("cell outliers of i/o latency statistics", "셀 — I/O 지연(OS)"),
    ("disk outliers of i/o latency statistics", "디스크 — I/O 지연(OS)"),
    ("cell outliers of cell cpu statistics", "셀 — CPU"),
    ("cell outliers of cell server iops", "셀 — 셀 서버 IOPS"),
    ("disk outliers of cell server iops", "디스크 — 셀 서버 IOPS"),
    ("cell outliers of cell server io mb/s", "셀 — 셀 서버 MB/s"),
    ("disk outliers of cell server mb/s", "디스크 — 셀 서버 MB/s"),
    ("cell outliers of cell i/o latency", "셀 — 셀 서버 지연"),
    ("outliers of cell statistics", "디스크 — 셀 서버 지연"),
]


def _at(r: list[str], i: int | None) -> str:
    return r[i] if i is not None and i < len(r) else ""


def _read_outliers(frags: list[tuple[str, str]]) -> list[tuple]:
    """이상치 표 — 'All' 줄(정상 범위)이 아니라 셀 · 디스크 이름이 찍힌 줄. 그 줄의 모양은 실제 리포트로 아직 못 봤다 —
    열을 해석하지 않고 '열 이름 값' 을 그대로 잇는다."""
    out = []
    for summary, frag in frags:
        label = next((lab for k, lab in _OUTLIER_LABEL if k in summary), summary.replace("this table displays ", ""))
        b = next(iter(_grid(frag)), None)
        if not b:
            continue
        ci, di, ti = b.col("Cell Name"), b.col("Disk Name"), b.col("Disk Type")
        dtype = ""
        for r in b.rows:
            dtype = _at(r, ti) or dtype
            cell, disk = _at(r, ci), _at(r, di)
            if (cell and cell != "All") or (disk and disk != "All"):
                vals = [f"{' '.join(b.paths[i]) if i < len(b.paths) else ''} {v}".strip() for i, v in enumerate(r) if v and i not in (ci, di, ti)]
                out.append((label, dtype, cell, disk, " · ".join(vals)[:400]))
    return out


_NOT_NAME = re.compile(r"^(all|total|other|asm)\b", re.I)
_HOSTISH = re.compile(r"^[A-Za-z][\w.-]*$")


def exa_names(reports: list[dict]) -> dict[str, list[str]]:
    """3.보고서의 이름 바꾸기(app/perf_report.py)가 쓸 이름 — 셀 구역에 찍힌 셀 이름과 같은 셀을 쓰는 다른 DB 이름.
    'All (3)' · 'Total' · 'OTHER' · 'ASM' 은 이름이 아니다. 디스크 이름(CD_00_<셀>)은 셀 이름을 바꾸면 같이 바뀐다."""
    cells: OrderedDict = OrderedDict()
    dbs: OrderedDict = OrderedDict()

    def put(d: OrderedDict, name) -> None:
        n = str(name or "").replace("(*)", "").strip()
        if n and not _NOT_NAME.match(n) and _HOSTISH.match(n):
            d.setdefault(n, None)
    for r in reports:
        c = (r.get("exa") or {}).get("cell") or {}
        for n in re.split(r"[,\s]+", (c.get("model") or {}).get("names") or ""):
            put(cells, n)
        for n in c.get("cellcpu") or {}:
            put(cells, n)
        for n in c.get("smart") or {}:
            put(cells, n)
        for _lab, _dtype, cell, _disk, _vals in c.get("outliers") or []:
            put(cells, cell)
        for name, *_ in c.get("dbs") or []:
            put(dbs, name)
    return {"cell": list(cells), "db": list(dbs)}


# ── 화면 ─────────────────────────────────────────────────────────────

SRC_STATS = ["AWR › Instance Activity Stats"]
SRC_EXA = "AWR › Exadata"


def _pct(a, b, nd: int = 1):
    return round(a / b * 100, nd) if a is not None and b else None


def _fmt_pct(v) -> str:
    """비율 글자 — 10 아래와 100 바로 아래는 소수 한 자리(99.6 을 '100%' 로 쓰면 '전부' 로 읽힌다)."""
    if v is None:
        return ""
    return f"{v:.1f}%" if abs(v) < 10 or 99.5 <= v < 100 else f"{v:.0f}%"


def screen_exadata(s: AwrSet) -> dict:
    """Exadata 화면. 리포트에 Exadata 숫자가 없으면 패널 없는 화면(입구에서 빠진다)."""
    empty = {"id": "exadata", "label": "Exadata", "pickers": [], "panels": []}

    def ex(r: dict) -> dict:
        return r.get("exa") or {}

    st = exa_stat

    # 셀 쪽 — 시간 자리마다 한 장(인스턴스 번호가 작은 것). 인스턴스끼리 다르면 센다
    cell_at: list[dict | None] = []
    differ = 0
    for slot in s.slots:
        here = [ex(s.at[i][slot])["cell"] for i in s.insts if slot in s.at[i] and ex(s.at[i][slot]).get("cell")]
        cell_at.append(here[0] if here else None)
        differ += any(h != here[0] for h in here[1:])
    has_cell = any(cell_at)
    has_db = any(exa_db_signal(r) for r in s.reports)
    if not has_cell and not has_db:
        return empty

    def tot(k: str, rs=None):
        return _sum(st(r, k) for r in (s.reports if rs is None else rs))

    no_scan = no_smart_scan

    def ran(rs: list[dict]) -> list[dict]:
        return [r for r in rs if not no_scan(r)]

    skipped = [r for r in s.reports if no_scan(r)]

    panels: list[dict] = []
    views: list[tuple[str, str]] = []

    def add(view: str, label: str, p: dict) -> None:
        p["tags"] = {"view": view}
        panels.append(p)
        if (view, label) not in views:
            views.append((view, label))

    latest = next((c for c in reversed(cell_at) if c), {})
    model = latest.get("model") or {}

    # ── 숫자 줄 ──
    rb, el = tot("read_bytes"), tot("eligible")
    el_ok, ret, pas = tot("eligible", ran(s.reports)), tot("returned", ran(s.reports)), tot("passthru", ran(s.reports))     # 비율은 스마트 스캔이 돈 구간끼리
    left_out = f" — 스마트 스캔이 돌지 않은 리포트 {len(skipped)}장은 뺐다" if skipped else ""
    pt = {k: tot(k) or 0 for k, _ in PASSTHRU_REASONS}
    pt_all = sum(pt.values())
    top_reason = max(PASSTHRU_REASONS, key=lambda kv: pt[kv[0]]) if pt_all else None
    disk_share = None
    reads = [c["smalldist"] for c in cell_at if c and c.get("smalldist")]
    if reads:
        all_rs = sum((v[1] or 0) for d in reads for v in d.values())
        disk_rs = sum((d.get("Disk", (None, 0))[1] or 0) for d in reads)
        disk_share = disk_rs / all_rs * 100 if all_rs else None
    outl = [(lab, c) for lab, c in zip(s.labels, cell_at, strict=True) if c and c.get("outliers")]
    seen_outlier = any(c and "outliers" in c for c in cell_at)
    items = [
        {"label": "셀", "value": f"{int(model['cells'])}대" if model.get("cells") else "", "hint": model.get("model", "")},
        {"label": "스마트 스캔 대상", "value": _fmt_pct(_pct(el, rb)), "hint": "물리 읽기 바이트 중 셀로 넘길 수 있었던 몫(대상 ÷ 물리 읽기)"},
        {"label": "Passthru", "value": _fmt_pct(_pct(pas, el_ok)),
         "hint": "대상 중 셀이 거르지 않고 블록째 넘긴 몫" + (f" — 세션 {pt_all:,.0f}개, 대부분 '{top_reason[1]}'" if top_reason else "") + left_out},
        {"label": "스마트 스캔으로 줄인 전송", "value": _fmt_pct(100 - _pct(ret, el_ok, 3)) if ret is not None and el_ok else "",
         "hint": "1 − 돌려받은 바이트 ÷ 대상" + left_out},
        {"label": "단일 블록 읽기 중 디스크", "value": _fmt_pct(disk_share), "hint": "셀 쪽 — 나머지는 Flash · PMEM · 메모리 캐시에서(다른 DB 포함)"},
        {"label": "이상치가 나온 구간", "value": f"{len(outl)} / {len(s.slots)}" if seen_outlier else "",
         "hint": "셀 · 디스크 이상치 표에 이름이 찍힌 구간" + (" — 없음" if seen_outlier and not outl else "")},
    ]
    panels.append(p_stats(items, key="awr.exa.stats"))

    # ── 스마트 스캔 (DB 쪽 — 인스턴스마다) ──
    v_smart = ("smart", "스마트 스캔")
    if has_db:
        add(*v_smart, p_line("스마트 스캔 대상 — 물리 읽기 중", s.labels, s.by_inst(lambda r: _pct(st(r, "eligible"), st(r, "read_bytes"))), "%", SRC_STATS,
                             note="cell physical IO bytes eligible for predicate offload ÷ physical read total bytes. 큰 읽기(전체 스캔 · direct path)가 셀로 넘어갈 수 있었던 몫이다."))
        add(*v_smart, p_line("스마트 스캔 대상", s.labels, s.by_inst(lambda r: _r((st(r, "eligible", 1) or 0) / MB if st(r, "eligible", 1) is not None else None, 1)),
                             "MB/초", SRC_STATS))
        gap = " 빈칸 = 대상이 없거나 스마트 스캔이 돌지 않은 구간(아래 「이 화면의 숫자」)." if skipped else " 빈칸 = 그 구간에 대상이 없다."
        if any(st(r, "passthru") is not None for r in s.reports):          # 11.2 리포트에는 이 통계가 없다
            add(*v_smart, p_line("Passthru — 대상 중", s.labels, s.by_inst(lambda r: None if no_scan(r) else _pct(st(r, "passthru"), st(r, "eligible"))), "%", SRC_STATS,
                                 note="cell num bytes in passthru during predicate offload ÷ 대상. 높으면 셀이 거르지 않고 블록째 돌려준 것이다 — 스마트 스캔이 일을 하지 않았다." + gap,
                                 key="awr.exa.passthru"))
        add(*v_smart, p_line("스마트 스캔으로 줄인 전송", s.labels,
                             s.by_inst(lambda r: _r(100 - _pct(st(r, "returned"), st(r, "eligible"), 3), 1)
                                       if st(r, "returned") is not None and st(r, "eligible") and not no_scan(r) else None),
                             "%", SRC_STATS, note="1 − cell physical IO interconnect bytes returned by smart scan ÷ 대상. 셀이 걸러서 덜 보낸 몫 — Passthru 면 0 에 가깝다." + gap,
                             key="awr.exa.saved"))
        if any(st(r, "si_saved") is not None for r in s.reports):
            add(*v_smart, p_line("Storage Index 로 건너뛴 읽기 — 대상 중", s.labels, s.by_inst(lambda r: None if no_scan(r) else _pct(st(r, "si_saved"), st(r, "eligible"))),
                                 "%", SRC_STATS, note="cell physical IO bytes saved by storage index ÷ 대상. 셀이 디스크를 읽지 않고 건너뛴 몫." + gap))
        if any(st(r, "uncompressed") for r in s.reports):
            add(*v_smart, p_line("셀에서 푼 압축 — 대상 대비", s.labels,
                                 s.by_inst(lambda r: _r(st(r, "uncompressed") / st(r, "eligible"), 2) if st(r, "uncompressed") and st(r, "eligible") and not no_scan(r) else None),
                                 "배", SRC_STATS, note="cell IO uncompressed bytes ÷ 대상. 1 보다 크면 압축(HCC)된 데이터를 셀이 풀어 걸렀다 — 디스크에서는 그만큼 덜 읽었다."))
        if any(st(r, "hcc_c") for r in s.reports):
            add(*v_smart, p_line("DB 에서 푼 HCC — 압축 배율", s.labels,
                                 s.by_inst(lambda r: _r(st(r, "hcc_d") / st(r, "hcc_c"), 2) if st(r, "hcc_c") and st(r, "hcc_d") is not None else None), "배", SRC_STATS,
                                 note="HCC scan rdbms bytes decompressed ÷ compressed. HCC 를 셀이 아니라 DB 서버가 풀었다는 뜻이다 — 스마트 스캔이 Passthru 면 여기로 온다."))
        if pt_all:
            series = []
            for k, lab in PASSTHRU_REASONS:
                data = [_sum(st(r, k) for r in cell) for cell in s.cells(s.all_key())]
                if any(data):
                    series.append({"name": lab, "data": data})
            add(*v_smart, p_line("Passthru 세션 — 까닭별", s.labels, series, "세션/리포트", SRC_STATS, stacked=True, bar=True,
                                 note="cell num smart IO sessions using passthru mode due to … (인스턴스 합). 까닭은 Oracle Exadata 문서(Smart I/O 점검)의 설명."))
        def gb(v):
            return _r(v / GB, 1) if v is not None else None
        rows = []
        for i in [*s.insts, None]:
            rs = list(s.at[i].values()) if i is not None else s.reports
            if i is None and len(s.insts) < 2:
                break
            r_rb, r_el = tot("read_bytes", rs), tot("eligible", rs)
            r_ok = tot("eligible", ran(rs))                     # 비율의 분모 — 스마트 스캔이 돈 구간의 대상
            r_ret, r_pas, r_si = (tot(k, ran(rs)) for k in ("returned", "passthru", "si_saved"))
            row = [s.inst_name(i) if i is not None else "합계", gb(r_rb), gb(r_el), _pct(r_el, r_rb)]
            if skipped:
                row.append(gb((r_el or 0) - (r_ok or 0)) if r_el is not None else None)
            row += [gb(r_ret), _r(100 - _pct(r_ret, r_ok, 3), 1) if r_ret is not None and r_ok else None, gb(r_pas), _pct(r_pas, r_ok), gb(r_si), _pct(r_si, r_ok),
                    " · ".join(f"{lab} {tot(k, rs):,.0f}" for k, lab in PASSTHRU_REASONS if tot(k, rs)) or None]
            rows.append(row)
        cols = ["인스턴스", "물리 읽기(GB)", "대상(GB)", "대상 %", *(["스마트 스캔이 안 돈 대상(GB)"] if skipped else []), "돌려받은(GB)", "줄인 전송 %", "Passthru(GB)",
                "Passthru %", "Storage Index(GB)", "Storage Index %", "Passthru 세션"]
        add(*v_smart, p_table("스마트 스캔 — 구간 합계", cols, rows, SRC_STATS,
                              note="받은 리포트의 Total 을 더한 것. 비율 = 합계끼리 나눈 값" + (" — 줄인 전송 · Passthru · Storage Index 는 대상에서 '스마트 스캔이 안 돈 대상' 을 뺀 값으로 "
                                                                                       "나눴다(돌려받은 · Passthru · Storage Index 도 그 구간 것은 더하지 않았다)" if skipped else "")
                                   + ". 빈칸 = 그 통계가 리포트에 없다(0 과 다르다).", key="awr.exa.smart_table"))
    smart = [c.get("smart") if c else None for c in cell_at]
    if any(smart):
        def total_row(sm):
            return next((v for k, v in sm.items() if k.lower().startswith("total")), None) if sm else None
        tr = [total_row(sm) for sm in smart]
        series = [{"name": lab, "data": [t.get(k) if t else None for t in tr]} for k, lab in
                  (("fc_pct", "Flash Cache 에서 읽음"), ("si_pct", "Storage Index 로 건너뜀"), ("off_pct", "Offload(% Efficiency)"), ("pass_pct", "Passthru"),
                   ("rev_pct", "Reverse Offload"))]
        series = [x for x in series if any(v is not None for v in x["data"])]
        over = sum(1 for t in tr if t and (t.get("pass_pct") or 0) > 100)
        if series:
            add(*v_smart, p_line("셀 쪽 스마트 I/O — 요청 MB 대비", s.labels, series, "%", [f"{SRC_EXA} › Smart IO"], wide=True,
                                 note="셀 전체(다른 DB 포함). 표의 % 열 그대로 — 요청 MB 중 Flash Cache 에서 읽은 몫 · Storage Index 로 건너뛴 몫 · Offload · 거르지 않고 넘긴 몫(Passthru). "
                                      "Oracle 문서는 이 표의 열을 글로 풀어 두지 않았다 — 확인한 리포트(114장)에서는 Offload MB = 요청 − Passthru, % = 그 MB ÷ 요청이었다."
                                      + (f" Passthru 가 100% 를 넘고 Offload 가 음수인 구간 {over}곳도 표에 적힌 값이다 — 그 구간에는 Passthru 로 센 MB 가 요청으로 센 MB 보다 "
                                         "많았다(둘을 세는 때가 다른 것으로 보인다)." if over else "")))
        per: OrderedDict = OrderedDict()
        for sm in smart:
            for name, v in (sm or {}).items():
                a = per.setdefault(name, {"mb": 0.0, "fc": 0.0, "hd": 0.0, "si": 0.0, "pass": 0.0, "n": 0})
                for k, f in (("mb", "mb"), ("fc", "fc_mb"), ("hd", "hd_mb"), ("si", "si_mb"), ("pass", "pass_mb")):
                    a[k] += v.get(f) or 0
                a["n"] += 1
        rows = [[name, _r(a["mb"] / 1024, 1), _pct(a["fc"], a["mb"]), _pct(a["hd"], a["mb"]), _pct(a["si"], a["mb"]), _pct(a["pass"], a["mb"]), a["n"]] for name, a in per.items()]
        add(*v_smart, p_table("셀 쪽 스마트 I/O — 셀별 구간 합계", ["셀", "요청(GB)", "Flash Cache %", "디스크 %", "Storage Index %", "Passthru %", "구간"], rows, [f"{SRC_EXA} › Smart IO"],
                              note="구간마다 한 장(인스턴스 리포트끼리 같은 값)을 더했다. 셀끼리 몫이 크게 다르면 데이터가 한쪽 셀에 몰린 것이다."))

    # ── 읽기(Flash · PMEM · RDMA · 디스크) ──
    v_reads = ("reads", "읽기(Flash · PMEM)")
    dist = [c.get("smalldist") if c else None for c in cell_at]
    if any(dist):
        kinds = list(OrderedDict.fromkeys(k for d in dist if d for k in d))
        series = [{"name": k, "data": [d[k][0] if d and k in d else None for d in dist]} for k in kinds]
        series = [x for x in series if any(v for v in x["data"])]
        if series:
            add(*v_reads, p_line("단일 블록 읽기 — 어디서 읽었나(셀 쪽)", s.labels, series, "%", [f"{SRC_EXA} › Single Block Reads"], stacked=True, wide=True,
                                 note="셀이 받은 작은 읽기(Small Reads) 중 Flash · PMEM · 메모리 캐시 · 디스크의 몫. 셀 전체라 다른 DB 의 읽기도 들어 있다."))
    if has_db and any(st(r, "flash_hits") is not None or st(r, "rdma") is not None for r in s.reports):
        cells = s.cells(s.all_key())

        def share(k: str) -> list:
            out = []
            for cell in cells:
                a, b = _sum(st(r, k) for r in cell), _sum(st(r, "read_reqs") for r in cell)
                out.append(_pct(a, b))
            return out
        series = [{"name": lab, "data": share(k)} for k, lab in (("rdma", "RDMA 로 읽음"), ("pmem_hits", "PMEM 캐시 적중"), ("flash_hits", "Flash Cache 적중"))]
        series = [x for x in series if any(v is not None for v in x["data"])]
        if series:
            add(*v_reads, p_line("DB 의 읽기 요청 중", s.labels, series, "%", SRC_STATS,
                                 note="cell RDMA reads · cell pmem cache read hits · cell flash cache read hits ÷ physical read total IO requests (인스턴스 합). "
                                      "RDMA 는 DB 서버가 셀의 메모리(PMEM)를 셀 소프트웨어를 거치지 않고 바로 읽은 것이다."))
    lat = [c.get("smalllat") if c else None for c in cell_at]
    if any(lat):
        kinds = list(OrderedDict.fromkeys(k for d in lat if d for k in d))
        add(*v_reads, p_line("단일 블록 읽기 지연(셀 쪽)", s.labels, [{"name": k, "data": [_r(d.get(k), 3) if d else None for d in lat]} for k in kinds], "ms",
                             [f"{SRC_EXA} › Single Block Reads"], note="셀이 Flash · 디스크에서 작은 읽기 하나를 끝낸 시간(평균). DB 가 기다린 시간은 「대기 · SQL」 의 이벤트 표."))
    fc = [c.get("fcperf") if c else None for c in cell_at]
    if any(fc):
        series = [{"name": lab, "data": [d.get(k) if d else None for d in fc]} for k, lab in (("oltp", "Flash Cache OLTP"), ("scan", "Flash Cache Scan"), ("pmem", "PMEM Cache"))]
        series = [x for x in series if any(v is not None for v in x["data"])]
        if series:
            add(*v_reads, p_line("셀 캐시 적중률", s.labels, series, "%", [f"{SRC_EXA} › Flash Cache Performance Summary"],
                                 note="Cell … Hit % 줄. 같은 표의 'Database … Hit %' 줄은 음수가 나오기도 해 쓰지 않는다."))

    # ── 셀 I/O ──
    v_io = ("cellio", "셀 I/O")
    io = [c.get("cellio") if c else None for c in cell_at]
    if any(io):
        types = list(OrderedDict.fromkeys(k for d in io if d for k in d))
        for k, title, unit, nd, note in (
            ("iops", "셀 서버 IOPS — 디스크 종류별", "IOPS", 0, "셀 전체의 합. 디스크 종류: F = Flash · H = 하드 디스크 · M = PMEM, 뒤는 디스크 하나의 크기."),
            ("mbps", "셀 서버 MB/초 — 디스크 종류별", "MB/초", 1, ""),
            ("lat_ms", "셀 서버 I/O 평균 지연 — 디스크 종류별", "ms", 3, "셀이 I/O 하나를 끝낸 평균 시간."),
            ("util", "디스크 사용률 — 디스크 종류별", "%", 2, "%Disk Utilization."),
        ):
            series = [{"name": t, "data": [_r(d[t].get(k), nd) if d and t in d else None for d in io]} for t in types]
            series = [x for x in series if any(v is not None for v in x["data"])]
            if series:
                add(*v_io, p_line(title, s.labels, series, unit, [f"{SRC_EXA} › Cell Server IO Summary"], note=note))
    src = [c.get("sources") if c else None for c in cell_at]
    if any(src):
        names = list(OrderedDict.fromkeys(k for d in src if d for k in d))
        series = [{"name": n, "data": [d.get(n) if d else None for d in src]} for n in names]
        series = [x for x in series if any(v for v in x["data"])]
        if series:
            add(*v_io, p_line("디스크 I/O 의 출처(AWR 어림)", s.labels, series, "I/O/초", [f"{SRC_EXA} › Possible Sources of Disk Activity"], stacked=True, wide=True,
                              note="AWR 이 어림한 디스크 활동의 출처. Smart Scans 와 Flash Cache misses 가 많으면 큰 읽기 · 캐시에 없는 읽기가 디스크로 갔다."))
    cpu = [c.get("cellcpu") if c else None for c in cell_at]
    if any(cpu):
        names = list(OrderedDict.fromkeys(k for d in cpu if d for k in d))
        add(*v_io, p_line("셀 CPU 사용률 — 셀별", s.labels, [{"name": n, "data": [d.get(n) if d else None for d in cpu]} for n in names], "%",
                          [f"{SRC_EXA} › Top Cells by CPU"], note="셀 서버의 CPU. 높으면 셀이 스마트 스캔을 거르지 못하고 넘기기도 한다(Passthru · Reverse Offload).",
                          key="awr.exa.cell_cpu"))
    rsn = [c.get("reasons") if c else None for c in cell_at]
    if any(rsn):
        ragg: OrderedDict = OrderedDict()
        for d in rsn:
            for name, (rq, mbs) in (d or {}).items():
                a = ragg.setdefault(name, [0.0, 0.0, 0])
                a[0] += rq or 0
                a[1] += mbs or 0
                a[2] += 1
        n = sum(1 for d in rsn if d)
        rq_all, mb_all = sum(a[0] for a in ragg.values()), sum(a[1] for a in ragg.values())
        rows = [[name, _r(a[0] / n, 1), _pct(a[0], rq_all), _r(a[1] / n, 2), _pct(a[1], mb_all), a[2]] for name, a in sorted(ragg.items(), key=lambda kv: -kv[1][0])]
        add(*v_io, p_table("셀 I/O 의 까닭 — 구간 평균(셀 전체)", ["까닭", "요청/초", "요청 %", "MB/초", "MB %", "나온 구간"], rows[:20], [f"{SRC_EXA} › Top IO Reasons"],
                           note=f"구간 {n}곳의 평균. 각 구간의 표에 든 까닭만 — 표 밖으로 밀린 구간은 0 으로 들어간다."))
    dbs = [c.get("dbs") if c else None for c in cell_at]
    if any(dbs):
        dagg: OrderedDict = OrderedDict()
        for d in dbs:
            for name, rq, flash, total, mbs in d or []:
                a = dagg.setdefault(name.replace("(*)", "").strip() + (" — 이 DB" if "(*)" in name else ""), [0.0, 0.0, 0.0, 0.0])
                a[0] += rq or 0
                a[1] += mbs or 0
                a[2] += flash or 0
                a[3] += total or 0
        n = sum(1 for d in dbs if d)
        rq_all, mb_all = sum(a[0] for a in dagg.values()), sum(a[1] for a in dagg.values())
        rows = [[name, _r(a[0] / n, 1), _pct(a[0], rq_all), _r(a[1] / n, 2), _pct(a[1], mb_all), _pct(a[2], a[3])] for name, a in dagg.items()]
        add(*v_io, p_table("셀을 같이 쓰는 DB — 구간 평균", ["DB", "요청/초", "요청 %", "MB/초", "MB %", "Flash 로 간 요청 %"], rows, [f"{SRC_EXA} › Top Databases by IO"],
                           note="셀 쪽 숫자는 이 DB 만의 것이 아니다 — 같은 셀을 쓰는 DB(OTHER = 표에 이름이 안 나온 나머지)와 ASM 의 I/O 가 같이 들어 있다."))

    # ── 대기 · SQL ──
    v_sql = ("sql", "대기 · SQL")
    wagg: OrderedDict = OrderedDict()
    dbt = _sum(_db_time_s(r) for r in s.reports)
    for r in s.reports:
        for e in r["fg"]:
            n = e["event"]
            if n.startswith("cell ") or n in ("direct path read", "direct path read temp"):
                a = wagg.setdefault(n, {"waits": 0.0, "time": 0.0, "n": 0})
                a["waits"] += e["waits"] or 0
                a["time"] += e["time"] or 0
                a["n"] += 1
    if wagg and (has_cell or has_db):
        rows = [[n, int(a["waits"]), _r(a["time"], 1), _r(a["time"] / a["waits"] * 1000, 3) if a["waits"] else None, _r(a["time"] / dbt * 100, 2) if dbt else None, a["n"]]
                for n, a in sorted(wagg.items(), key=lambda kv: -kv[1]["time"])]
        add(*v_sql, p_table("Exadata 관련 대기 이벤트(foreground) — 구간 합계", ["이벤트", "대기 횟수", "시간(초)", "평균(ms)", "DB Time 대비 %", "나온 리포트"], rows,
                            ["AWR › Foreground Wait Events"],
                            note="스마트 스캔이 일을 하면 cell smart table scan · cell smart index scan 으로 기다린다. 같은 큰 읽기가 cell multiblock physical read · "
                                 "direct path read 로 보이면 스마트 I/O 가 아니다. Passthru 여도 cell smart table scan 으로 찍힐 수 있다(릴리스에 따라 "
                                 "': passthrough' · ': db timezone upgrade' 가 붙는다) — 「스마트 스캔」 의 Passthru 와 같이 본다."))
    osql: dict[str, dict] = {}
    for r in s.reports:
        for q in ex(r).get("sql", []):
            a = osql.setdefault(q["sql_id"], {"elig": 0.0, "ic": 0.0, "unc": 0.0, "execs": 0.0, "n": 0, "module": "", "text": ""})
            a["elig"] += q["elig_gb"] or 0
            a["ic"] += q["ic_gb"] or 0
            a["unc"] += q["unc_gb"] or 0
            a["execs"] += q["execs"] or 0
            a["n"] += 1
            a["module"] = a["module"] or q["module"]
            a["text"] = a["text"] or q["text"]
    if osql:
        rows = [[sid, _r(a["elig"], 2), _r(a["ic"], 2), _r(a["unc"], 2), int(a["execs"]), a["n"], a["module"], a["text"]]
                for sid, a in sorted(osql.items(), key=lambda kv: -kv[1]["elig"])[:40]]
        add(*v_sql, p_table("오프로드 대상이 큰 SQL — 구간 합계", ["SQL ID", "대상(GB)", "인터커넥트(GB)", "압축 푼 크기(GB)", "실행", "나온 리포트", "모듈", "SQL(앞부분)"], rows,
                            ["AWR › SQL ordered by Offload Eligible Bytes"],
                            note="대상 = 셀로 넘길 수 있었던 바이트, 인터커넥트 = 셀과 DB 사이에 실제로 오간 바이트. 인터커넥트가 대상보다 크면 거르지 못하고 다 보낸 것이다(Passthru). "
                                 "합계는 리포트의 상위 목록에 든 구간만 더한 값."))

    # ── 구성 ──
    v_cfg = ("config", "구성")
    if latest:
        def cfg(c: dict) -> OrderedDict:
            m = c.get("model") or {}
            stg = c.get("storage") or {}
            fcc = c.get("fcconf") or {}
            pm = c.get("pmemconf") or {}
            ver = c.get("versions") or []
            return OrderedDict([
                ("모델", m.get("model", "")),
                ("셀", f"{int(m['cells'])}대" + (f" — {m['names']}" if m.get("names") else "") if m.get("cells") else ""),
                ("셀 CPU · 메모리", " · ".join(x for x in (m.get("cpu", ""), f"{m['mem_gb']:,.0f}GB" if m.get("mem_gb") else "") if x)),
                ("셀 소프트웨어", " · ".join(v for t, v in ver if t.lower() == "cell")),
                ("커널", " · ".join(v for t, v in ver if t.lower() == "kernel")),
                ("Offload 라이브러리", " · ".join(v for t, v in ver if t.lower() == "offload")),
                ("Flash Cache", " · ".join(x for x in (fcc.get("mode", ""), fcc.get("status", ""), f"셀당 {stg['flash_gb']:,.0f}GB" if stg.get("flash_gb") else "") if x)),
                ("PMEM Cache", " · ".join(x for x in (pm.get("mode", ""), f"셀당 {stg['pmem_gb']:,.0f}GB" if stg.get("pmem_gb") else "") if x)),
                ("Flash Log", f"셀당 {stg['flashlog_gb']:,.2f}GB" if stg.get("flashlog_gb") else ""),
                ("셀 디스크(셀당)", " · ".join(f"{t} × {int(n)}" for t, _gb, n in c.get("celldisks", []) if n)),
                ("Griddisk(셀당)", f"{int(stg['griddisks'])}개" if stg.get("griddisks") else ""),
                ("IORM objective", c.get("iorm", "")),
            ])
        hist: OrderedDict = OrderedDict()
        for c in cell_at:
            if c:
                for k, v in cfg(c).items():
                    if v and v not in hist.setdefault(k, []):
                        hist[k].append(v)
        now = cfg(latest)
        for k, vals in hist.items():
            if len(vals) > 1:
                now[k] = f"{vals[-1]} (구간 중 바뀜 — 처음 {vals[0]})"
        add(*v_cfg, p_kv("셀 구성", now, [f"{SRC_EXA} › Exadata Configuration"]))
        if latest.get("celldisks"):
            add(*v_cfg, p_table("셀 디스크", ["디스크 종류", "Celldisk 크기(GB)", "셀당 개수"], [[t, gb, n] for t, gb, n in latest["celldisks"]], [f"{SRC_EXA} › Exadata Configuration"]))
        if latest.get("asm"):
            add(*v_cfg, p_table("ASM 디스크 그룹", ["디스크 그룹", "크기(GB)", "사용(GB)", "사용 %", "Griddisk", "Redundancy", "상태"],
                                [[g, size, used, _pct(used, size), n, red, state] for g, size, used, n, red, state in latest["asm"]], [f"{SRC_EXA} › ASM Diskgroups"],
                                note="가장 나중 리포트의 값."))

    # ── 이상치 ──
    if outl:
        rows = [[lab, *o] for lab, c in outl for o in c["outliers"]]
        add("outlier", "이상치", p_table("이상치 — 셀 · 디스크 이름이 찍힌 줄", ["구간 시작", "표", "디스크 종류", "셀", "디스크", "값(표의 열 이름 그대로)"], rows[:400],
                                         [f"{SRC_EXA} › Outliers"],
                                         note="AWR 이 정상 범위를 벗어났다고 본 셀 · 디스크. 이 줄의 모양은 실제 리포트로 아직 확인하지 못해 열을 풀지 않고 그대로 보인다."))

    # ── 이 화면의 숫자 ──
    blocks = [
        {"label": "DB 쪽 — 인스턴스마다", "body": "Instance Activity Stats 의 cell … 통계. 비율의 식은 차트 아래에 적었다. 바이트는 1024 로 나눠 MB · GB 로 보인다."},
        {"label": "셀 쪽 — 셀 전체", "body": "리포트 끝 Exadata 구역의 표. 셀 전체의 숫자라 인스턴스마다의 리포트에 같은 값이 찍힌다 — 구간마다 한 장만 썼다(더하면 두 배가 된다). "
                                         "그 셀을 같이 쓰는 다른 DB 와 ASM 의 I/O 도 들어 있다(「셀 I/O」 의 마지막 표)."} if has_cell else
        {"label": "셀 쪽 — 없음", "body": "리포트에 Exadata 구역(셀 쪽 표)이 없다 — 11g 리포트에는 이 구역이 없다(확인한 11.2 리포트도 없었다). "
                                       "그래서 셀 I/O · 구성 · 이상치 보기가 없고, 이 화면은 DB 쪽 통계로만 그렸다."},
    ]
    if skipped:
        evs = [n for n in ("direct path read", "cell multiblock physical read", "direct path read temp") if any(e["event"] == n for r in skipped for e in r["fg"])]
        gbs = _sum(st(r, "eligible") for r in skipped) or 0
        blocks.append({"label": "스마트 스캔이 돌지 않은 구간",
                       "body": f"리포트 {len(skipped)}장(대상 {gbs / GB:,.1f}GB) — 대상 바이트는 셌는데 스마트 스캔으로 돌아온 바이트가 0 이고 cell smart … 대기도 없다"
                               + (f"(그 구간의 큰 읽기 대기: {' · '.join(evs)} — 스마트 I/O 가 아니다)" if evs else "")
                               + ". Passthru · 줄인 전송 · Storage Index 비율에서 뺐다 — 넣으면 '줄인 전송 100% · Passthru 0%' 로 보인다."})
    if differ:
        blocks.append({"label": "인스턴스 리포트끼리 다른 구간", "body": f"{differ}곳 — 같은 구간인데 Exadata 표가 달라 인스턴스 번호가 작은 쪽의 것을 썼다."})
    bad = sum(1 for c in cell_at if c and c.get("smart_bad"))
    if bad:
        blocks.append({"label": "읽지 않은 Smart I/O 표", "body": f"{bad}구간 — % 열이 MB 열로 다시 계산한 값과 맞지 않아(열 자리가 예상과 다르다) 그 구간은 비워 두었다."})
    blocks.append({"label": "확인 범위", "body": EXA_VERIFIED_NOTE})
    panels.append({"type": "text", "title": "이 화면의 숫자", "blocks": blocks, "src": [], "note": ""})

    pickers = [{"key": "view", "label": "보기", "options": [{"value": v, "label": lab} for v, lab in views]}] if views else []
    return {"id": "exadata", "label": "Exadata", "pickers": pickers, "panels": panels}
