"""⑥ DB성능관리 › 1.분석 — 서버 자원 로그(sar.sh) 읽기 (2026-12-04).

sar.sh 는 Exadata DB 서버 한 대에서 돌면서 몇 초마다 DB 서버 · 스토리지 서버(셀)의 OS 지표를 한 블록씩 적는 수집 스크립트다
(sysstat 의 sar 가 아니라 그것을 불러 모은 결과 — 셀은 ssh 로 sar · cellsrvstat 을 부른다). 한 블록은 이렇게 생겼다(값은 지어낸 것):

    * Tue Nov 10 14:00:05 KST 2026 0 (Max:0, interval:5 sec) Start : 13:59:59 ( 5.4 sec) version : 2.2.8
    ========== DBMS Server ========…
    * Node :       CPU Usage (%)      |    Memory(%)  |Ethernet MB/sec & packet cnt|  ROCE(TCP:MB, RDS:MB, Total:MB)
    * Node : user  sys wait  idle runq| used real swap|rv size&packet|tr size&packt| tcp_rv tcp_tr rds_rv rds_tr  tot_rv  tot_tr
    demodb01: 40.2 10.1  0.3  49.4    9| 71.0 55.2  0.0|    3.1   5200    2.2   4100|    0.0    0.0   20.5   18.7   120.4   98.1
    ========== Cell Disk Server ========…
    * Node  : Total |   Disk I/O (MB)   |   Flash I/O (MB)   | CPU |   ROCE(MByte)   |   PMEM Usage (MB)
    * MB/s  :   Sum |   Read  Write  Avg%  Max%     tps svctm|   Read  Write  Avg%  Max%     tps svctm|  pct| receive transfer|     Read   Write ReadMis
    democel01:  310.5|    1.2   20.4   0.9   2.1     120  1.10|  250.1   38.8   4.5   9.0   20100  0.02| 12.0|   180.2     95.1|     40.1    10.2     3.3
    ========== I/O Disk Total ========…
    * TOT   :  931.5| …(셀을 더한 값, 셀과 같은 열)

**열은 머리줄 두 줄이 정한다** — 장비 세대(InfiniBand · RoCE · PMEM) · 실행 옵션(-c celld · DB 서버만 · OVM)마다 열이 달라서
열 위치를 외우지 않는다. 머리줄의 묶음(`|` 사이)마다 아는 열 이름 목록(_DB_GROUPS · _CELL_GROUPS — sar.sh 가 자기 로그를 CSV 로 내보낼 때
쓰는 이름을 따랐다)에 맞춰 읽고, 모르는 묶음은 건너뛰며 그 사실을 적는다. 기준 원본은 sar.sh 2.2.8(저장소 밖).

값은 5분 칸(BUCKET_S)에 모은다(표본 수 · 합 · 최소 · 최대) — 5초 간격 8일치(표본 14만 개 × 노드)를 그대로 들고 있지 않는다.
CPU 만 1% 칸의 분포를 따로 센다(분포 차트 · 95 백분위). 빠진 시간은 0 이 아니라 빈칸이다. DB · LLM 을 쓰지 않는다.
"""
from __future__ import annotations

import calendar
import io
import logging
import re
from array import array
from datetime import UTC, datetime

from app.perf_bundle import BundleError, p_kv, p_line, p_stats, p_table

logger = logging.getLogger(__name__)

SAR_BASIS = "sar.sh 2.2.8"
SAR_VERIFIED_NOTE = ("sar.sh 2.2.8 로그 8일치(X9M · RoCE · PMEM, DB 서버 2대 · 스토리지 서버 3대, 5초 간격)로 확인. "
                     "InfiniBand 세대 · celld 모드 · DB 서버만 보는 모드의 머리줄은 스크립트 원본으로만 맞췄다")
MAX_LOG_BYTES = 512 * 1024 * 1024          # 로그 파일 하나
MAX_TOTAL_LOG_BYTES = 8 * 1024 ** 3        # 한 번에 읽는 로그 전체(한 파일씩 읽고 버린다)
MAX_LOG_FILES = 1000
BUCKET_S = 300                             # 모으는 칸 — 5분
MAX_POINTS = 1200                          # 차트 한 계열의 점 수 상한 → 보여 줄 칸 폭을 여기에 맞춘다
VIEW_STEPS_MIN = (5, 10, 15, 30, 60, 120, 240, 480, 1440)
GAP_MIN_S = 60                             # 표본 사이가 이만큼(또는 간격의 3배) 넘게 비면 수집이 끊긴 것으로 본다
TOP_HOURS = 10

_MON = {m: i for i, m in enumerate((b"Jan", b"Feb", b"Mar", b"Apr", b"May", b"Jun", b"Jul", b"Aug", b"Sep", b"Oct", b"Nov", b"Dec"), 1)}
# `date` 의 출력(LANG=C) — 요일 월 일 시:분:초 [시간대] 연도. 시간대는 없을 수도 있다
_STAMP_RE = re.compile(rb"^\* [A-Z][a-z]{2} ([A-Z][a-z]{2}) +(\d{1,2}) (\d\d):(\d\d):(\d\d) (?:\S+ )?(\d{4})\b")
_INTERVAL_RE = re.compile(rb"interval:\s*(\d+)")
_VERSION_RE = re.compile(rb"version\s*:\s*([\d.]+)")
_ANSI_RE = re.compile(rb"\x1b\[[0-9;]*m")

DB, CELL, TOTAL = "db", "cell", "total"

# ── 머리줄 → 열 이름 ──────────────────────────────────────────────────
# DB 서버 칸: 열 이름 줄의 묶음 글자 → 열 키(sar.sh 의 CSV 내보내기 이름을 따랐다: usr · sys · wait · idle · runq · umem · rmem …).
# 판마다 다른 모양(1.5 · 1.6 · 2.2 로그로 확인): `&` 앞뒤 빈칸, 메모리를 GB 로(used free swap), 인터커넥트에 TCP 가 없는 것
_DB_GROUPS = {
    "user sys wait idle runq": ("usr", "sys", "wait", "idle", "runq"),
    "user nice sys wait idle runq": ("usr", "nice", "sys", "wait", "idle", "runq"),
    "user sys wait idle runq cnt": ("usr", "sys", "wait", "idle", "runq", "core_cnt"),
    "used real swap": ("umem", "rmem", "swap"),
    "used real swap size": ("umem", "rmem", "swap", "msize"),
    "used free swap": ("mem_used_gb", "mem_free_gb", "swap_gb"),
    "rv size&packet": ("eth_rv", "eth_rv_p"),
    "tr size&packt": ("eth_tr", "eth_tr_p"),
    "tcp_rv tcp_tr rds_rv rds_tr tot_rv tot_tr": ("ic_tcp_rv", "ic_tcp_tr", "ic_rds_rv", "ic_rds_tr", "ic_rv", "ic_tr"),
    "tcp_rv tcp_tr rds_rv rds_tr #ib value none#": ("ic_tcp_rv", "ic_tcp_tr", "ic_rds_rv", "ic_rds_tr"),
    "tcp_rv tcp_tr rds_rv rds_tr": ("ic_tcp_rv", "ic_tcp_tr", "ic_rds_rv", "ic_rds_tr"),
    "rds_rv rds_tr tot_rv tot_tr": ("ic_rds_rv", "ic_rds_tr", "ic_rv", "ic_tr"),
}
_ETH_KEYS = ("eth_rv", "eth_tr")      # 윗 머리줄이 KB/sec 이면 MB/s 로 바꾼다(옛 판)
# 셀 칸: (윗 머리줄의 묶음 제목 → 무리) × (열 이름 줄의 묶음 글자) → 열 키. 디스크와 Flash 는 열 이름이 같아 제목으로 가른다
_CELL_TITLES = (("disk i/o", "dsk"), ("flash i/o", "fls"), ("io type", "io"), ("latency", "lat"), ("features", "feat"),
                ("cluster dbio", "dbio"), ("pmem", "pmem"), ("roce", "net"), ("infini", "net"), ("total", "tot"), ("cpu", "cpu"))
_CELL_GROUPS = {
    ("tot", "sum"): ("tot_mb",),
    ("dsk", "read write avg% max% tps svctm"): ("dsk_r", "dsk_w", "dsk_avg", "dsk_max", "dsk_tps", "dsk_svctm"),
    ("fls", "read write avg% max% tps svctm"): ("fls_r", "fls_w", "fls_avg", "fls_max", "fls_tps", "fls_svctm"),
    ("dsk", "read write mb% tps%"): ("dsk_r", "dsk_w", "dsk_mb_util", "dsk_tps_util"),
    ("fls", "read write mb% tps%"): ("fls_r", "fls_w", "fls_mb_util", "fls_tps_util"),
    ("cpu", "pct"): ("cpu",),
    ("cpu", "usr"): ("cpu_usr",),          # 옛 판은 셀 CPU 를 user % 로만 적는다
    ("cpu", "usr%"): ("cpu_usr",),
    ("net", "receive transfer"): ("net_rv", "net_tr"),
    ("net", "rdma_rv rdma_tr"): ("net_rv", "net_tr"),
    ("net", "rdma_rv rdba_tr"): ("net_rv", "net_tr"),   # 1.6 판의 머리줄 오타 그대로
    ("pmem", "read write readmis"): ("pmem_r", "pmem_w", "pmem_readmis"),
    ("pmem", "readreq read write"): ("pmem_rq", "pmem_r", "pmem_w"),
    ("io", "small large"): ("io_small", "io_large"),
    ("lat", "small large"): ("lat_small", "lat_large"),
    ("feat", "fccread stindex"): ("fcc_mb", "stidx_mb"),
    ("dbio", "flashio otherio"): ("dbio_flash", "dbio_other"),
}
_FABRIC = (("roce", "RoCE"), ("infini", "InfiniBand"))


def _norm(s: str) -> str:
    return re.sub(r"\s*&\s*", "&", " ".join(s.lower().split()))


def _spans(line: str) -> list[tuple[int, int, str]]:
    """머리줄 → 묶음마다 (시작 글자 자리, 끝 자리, 정리한 글자). 윗줄 · 아랫줄은 글자 자리가 맞게 찍힌다."""
    start = line.index(":") + 1 if ":" in line else 0
    out = []
    at = start
    for part in line[start:].rstrip("\r\n").split("|"):
        out.append((at, at + len(part), _norm(part)))
        at += len(part) + 1
    return out


def _title_over(spans1: list[tuple[int, int, str]], a: int, b: int) -> str:
    """아랫줄 묶음(a~b)의 가운데 위에 있는 윗줄 제목. 윗줄 하나가 아랫줄 둘을 덮기도 한다(Ethernet 받은 · 보낸)."""
    mid = (a + b) // 2
    for s, e, t in spans1:
        if s <= mid <= e:
            return t
    return ""


class _Map:
    """한 칸(DB · 셀)의 머리줄 두 줄로 만든 읽는 법 — 값 위치마다 열 키, 단위 바꾸기(KB→MB), 더 만드는 열(cpu · GB 판의 umem)."""
    __slots__ = ("keys", "pos", "n", "unknown", "idle", "scale", "gb", "fabric", "notes", "cpu_parts")

    def __init__(self, keys: list[str], pos: list[int], n: int, unknown: list[str], scale: list[float], fabric: str, notes: list[str]):
        self.pos, self.n, self.unknown, self.fabric, self.notes = tuple(pos), n, unknown, fabric, notes
        self.scale = tuple(scale) if any(s != 1.0 for s in scale) else None
        self.idle = keys.index("idle") if "idle" in keys else -1
        self.cpu_parts = tuple(keys.index(k) for k in ("usr", "nice", "sys", "wait", "idle") if k in keys) if self.idle >= 0 else ()
        self.gb = (keys.index("mem_used_gb"), keys.index("mem_free_gb")) if "mem_used_gb" in keys else None
        extra = (("umem",) if self.gb else ()) + (("cpu",) if self.idle >= 0 else ())
        self.keys = _intern(tuple(keys) + extra)


def _fabric(title: str) -> str:
    return next((name for needle, name in _FABRIC if needle in title), "")


def _db_map(h1: str, h2: str) -> _Map:
    top = _spans(h1)
    keys: list[str] = []
    pos: list[int] = []
    scale: list[float] = []
    unknown: list[str] = []
    notes: list[str] = []
    fabric = ""
    at = 0
    for a, b, g in _spans(h2):
        title = _title_over(top, a, b)
        cols = _DB_GROUPS.get(g)
        if cols is None:      # 모르는 묶음 — 값 개수를 낱말 수로 어림하고 건너뛴다(틀리면 그 줄 전체가 「읽지 못한 줄」 로 세어진다)
            unknown.append(g)
            at += len([t for t in g.split() if not t.startswith("#")])
            continue
        kb = "kb/sec" in title
        if cols[0].startswith("ic_"):
            fabric = _fabric(title) or fabric
        if kb and cols[0] in _ETH_KEYS:
            notes.append("이 판의 sar.sh 는 Ethernet 을 KB/s 로 적는다 — MB/s 로 바꿔 그렸다(÷ 1024)")
        if cols[0] == "mem_used_gb":
            notes.append("이 판의 sar.sh 는 메모리를 GB 로 적는다 — 사용률은 used ÷ (used + free) 로 계산했다(실사용률은 없다)")
        for c in cols:
            keys.append(c)
            pos.append(at)
            scale.append(1 / 1024 if kb and c in _ETH_KEYS else 1.0)
            at += 1
    return _Map(keys, pos, at, unknown, scale, fabric, notes)


def _cell_map(h1: str, h2: str) -> _Map:
    top = _spans(h1)
    keys: list[str] = []
    pos: list[int] = []
    unknown: list[str] = []
    notes: list[str] = []
    fabric = ""
    at = 0
    for a, b, g in _spans(h2):
        t = _title_over(top, a, b)
        kind = next((k for needle, k in _CELL_TITLES if needle in t), "")
        if not kind:      # 제목을 못 찾았으면 열 이름으로 — sum · pct · receive transfer 는 하나뿐이다
            kind = {"sum": "tot", "pct": "cpu", "receive transfer": "net"}.get(g, "")
        cols = _CELL_GROUPS.get((kind, g))
        if cols is None:
            unknown.append(f"{t or '?'}: {g}")
            at += len(g.split())
            continue
        if kind == "net":
            fabric = _fabric(t) or fabric
        if cols == ("cpu_usr",):
            notes.append("이 판의 sar.sh 는 셀 CPU 를 user % 로만 적는다 — 셀 CPU 는 그 값이다")
        for c in cols:
            keys.append(c)
            pos.append(at)
            at += 1
    return _Map(keys, pos, at, unknown, [1.0] * len(keys), fabric, notes)


# ── 모으기 ───────────────────────────────────────────────────────────

class _Node:
    """노드 하나 — 5분 칸마다 (열 키들, 표본 수, 합, 최소, 최대). 지금 칸의 표본은 rows 에 모았다가 칸이 바뀌면 접는다."""
    __slots__ = ("name", "kind", "buckets", "cur_b", "cur_keys", "rows", "hist")

    def __init__(self, name: str, kind: str):
        self.name, self.kind = name, kind
        self.buckets: dict[int, tuple] = {}
        self.cur_b = None
        self.cur_keys: tuple = ()
        self.rows: list[list[float]] = []
        self.hist = array("l", [0]) * 101       # CPU % — 1% 칸

    def add(self, b: int, keys: tuple, row: list[float]) -> None:
        if b != self.cur_b or keys is not self.cur_keys:
            self.flush()
            self.cur_b, self.cur_keys = b, keys
        self.rows.append(row)

    def flush(self) -> None:
        if not self.rows:
            return
        cols = list(zip(*self.rows, strict=True))
        keys = self.cur_keys
        if "cpu" in keys:
            h = self.hist
            for v in cols[keys.index("cpu")]:
                h[0 if v < 0 else 100 if v >= 100 else int(v)] += 1
        agg = (keys, len(self.rows), array("d", map(sum, cols)), array("d", map(min, cols)), array("d", map(max, cols)))
        old = self.buckets.get(self.cur_b)
        self.buckets[self.cur_b] = agg if old is None else _merge(old, agg)
        self.rows = []

    def merge_from(self, other: _Node) -> None:
        for b, agg in other.buckets.items():
            old = self.buckets.get(b)
            self.buckets[b] = agg if old is None else _merge(old, agg)
        for i in range(101):
            self.hist[i] += other.hist[i]


def _merge(a: tuple, b: tuple) -> tuple:
    """같은 칸의 두 몫(파일 경계 · 같은 칸에 다시 들어온 표본)을 합친다. 열이 다르면 표본이 많은 쪽."""
    if a[0] != b[0]:
        return a if a[1] >= b[1] else b
    return (a[0], a[1] + b[1], array("d", map(float.__add__, a[2], b[2])), array("d", map(min, a[3], b[3])), array("d", map(max, a[4], b[4])))


class _FileRead:
    """로그 파일 하나를 읽은 결과(합치기 전)."""

    def __init__(self, name: str):
        self.name = name
        self.nodes: dict[str, _Node] = {}
        self.first: int | None = None
        self.last: int | None = None
        self.blocks = 0
        self.bad_lines = 0
        self.interval: int | None = None
        self.versions: set[str] = set()
        self.unknown: set[str] = set()
        self.notes: set[str] = set()
        self.fabric: set[str] = set()
        self.failed: dict[str, int] = {}       # 노드마다 — 값이 모두 0 이거나 CPU 칸의 합이 100 근처가 아닌 줄(그 순간 수집 실패)
        self.gaps: list[tuple[int, int]] = []


def _ts(m: re.Match) -> int | None:
    """스탬프 → 초(현지 시각을 그대로 UTC 인 척 — 시간대 변환 없이 차이만 쓴다)."""
    mon = _MON.get(m.group(1))
    if mon is None:
        return None
    try:
        return calendar.timegm((int(m.group(6)), mon, int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), 0, 0, 0))
    except (ValueError, OverflowError):
        return None


def _dt(sec: int) -> datetime:
    return datetime.fromtimestamp(sec, tz=UTC).replace(tzinfo=None)


def looks_like_sar(head: bytes) -> bool:
    """파일 앞부분으로 sar.sh 로그인지 — 스탬프 줄과 칸 제목이 함께 있어야 한다."""
    if b"========== DBMS Server" not in head and b"========== Cell Disk Server" not in head:
        return False
    return any(_STAMP_RE.match(line) for line in head.splitlines()[:200])


def read_log(name: str, data: bytes) -> _FileRead:
    """sar.sh 로그 하나 → 노드별 5분 칸. 모르는 줄(ssh 오류 · 깨진 줄)은 세기만 하고 넘어간다."""
    f = _FileRead(name)
    nodes = f.nodes
    section = None
    h1 = None
    maps: dict[tuple, _Map] = {}
    cur_map: _Map | None = None
    b = None
    prev_ts = None
    gap_at = GAP_MIN_S
    for raw in io.BytesIO(data):
        if raw[:1] == b"*":
            m = _STAMP_RE.match(raw)
            if m:
                ts = _ts(m)
                if ts is None:
                    f.bad_lines += 1
                    continue
                if f.interval is None:
                    iv = _INTERVAL_RE.search(raw)
                    if iv:
                        f.interval = int(iv.group(1))
                        gap_at = max(GAP_MIN_S, 3 * f.interval)
                    vm = _VERSION_RE.search(raw)
                    if vm:
                        f.versions.add(vm.group(1).decode())
                if prev_ts is not None:
                    d = ts - prev_ts
                    if d > gap_at:
                        f.gaps.append((prev_ts, ts))
                prev_ts = ts
                if f.first is None or ts < f.first:
                    f.first = ts
                if f.last is None or ts > f.last:
                    f.last = ts
                b = ts // BUCKET_S
                f.blocks += 1
                section, h1, cur_map = None, None, None
                continue
            if raw.startswith((b"* Node", b"* MB/s")):
                text = _ANSI_RE.sub(b"", raw).decode("ascii", "replace")
                if h1 is None or (section == DB and not raw.startswith(b"* Node")):
                    h1 = text
                    continue
                key = (section, h1, text)
                cur_map = maps.get(key)
                if cur_map is None:
                    cur_map = maps[key] = (_db_map if section == DB else _cell_map)(h1, text)
                    f.unknown.update(cur_map.unknown)
                    f.notes.update(cur_map.notes)
                    if cur_map.fabric:
                        f.fabric.add(cur_map.fabric)
                continue
            if not raw.startswith(b"* TOT"):
                continue
            name = "합계"
            rest = raw.split(b":", 1)[1] if b":" in raw else b""
        elif raw[:10] in (b"==========", b"----------"):      # 칸 제목 — 옛 판은 합계 칸을 `----------` 로 연다
            low = raw.lower()
            section = DB if b"dbms server" in low else CELL if b"cell disk server" in low else TOTAL if b"total" in low else None
            h1 = None
            if section != TOTAL:
                cur_map = None
            continue
        else:
            if b":" not in raw or section is None or cur_map is None or b is None:
                if raw.strip():
                    f.bad_lines += 1
                continue
            head, rest = raw.split(b":", 1)
            name = head.strip().decode("ascii", "replace")
        if b"\x1b" in rest:
            rest = _ANSI_RE.sub(b"", rest)
        try:
            vals = [float(x) for x in rest.replace(b"|", b" ").split()]
        except ValueError:
            f.bad_lines += 1
            continue
        mp = cur_map
        if mp is None or len(vals) != mp.n or b is None:
            f.bad_lines += 1
            continue
        if not any(vals):                 # 값이 모두 0 — 그 서버의 수집이 실패한 순간(0 으로 두면 CPU 100% · I/O 0 으로 보인다)
            f.failed[name] = f.failed.get(name, 0) + 1
            continue
        row = [vals[p] for p in mp.pos]
        if mp.cpu_parts and sum(row[i] for i in mp.cpu_parts) < 50:      # user+sys+wait+idle 은 100 근처여야 한다
            f.failed[name] = f.failed.get(name, 0) + 1
            continue
        if mp.scale:
            row = [v * k for v, k in zip(row, mp.scale, strict=True)]
        if mp.gb:
            used, free = row[mp.gb[0]], row[mp.gb[1]]
            if used + free <= 0:          # 메모리가 0 · 0 인 줄 — 그 순간 수집이 실패한 것
                f.bad_lines += 1
                continue
            row.append(used / (used + free) * 100)
        if mp.idle >= 0:
            row.append(100.0 - row[mp.idle])
        kind = TOTAL if name == "합계" else section
        node = nodes.get(name)
        if node is None:
            node = nodes[name] = _Node(name, kind)
        node.add(b, mp.keys, row)
    for n in nodes.values():
        n.flush()
    return f


_KEYS: dict[tuple, tuple] = {}


def _intern(keys: tuple) -> tuple:
    """같은 열 목록은 같은 객체로 — 칸이 바뀌었는지를 `is` 로 본다."""
    return _KEYS.setdefault(keys, keys)


# ── 여러 파일을 한 벌로 ──────────────────────────────────────────────

class SarSet:
    """받은 sar.sh 로그 전부. 파일 하나씩 add() 하고 화면은 screens()."""

    def __init__(self):
        self.nodes: dict[str, _Node] = {}
        self.files: list[_FileRead] = []
        self.skipped: list[tuple[str, str]] = []
        self.total = 0

    def add(self, name: str, data: bytes) -> bool:
        """로그 하나를 읽어 합친다. 같은 시간 · 같은 노드의 로그가 이미 있으면 버리고 False."""
        if len(self.files) >= MAX_LOG_FILES:
            raise BundleError(f"서버 자원 로그가 너무 많습니다(최대 {MAX_LOG_FILES}개). 기간을 나눠 넣어 주세요.")
        self.total += len(data)
        if self.total > MAX_TOTAL_LOG_BYTES:
            raise BundleError("서버 자원 로그 전체가 너무 큽니다. 기간을 나눠 넣어 주세요.")
        f = read_log(name, data)
        if not f.blocks or not f.nodes:
            self.skipped.append((name, "sar.sh 로그의 머리는 있는데 읽을 표본이 없다"))
            return False
        for g in self.files:
            mine = set(f.nodes) - {"합계"}
            same_nodes = len(mine & set(g.nodes)) * 2 >= max(len(mine), 1)
            overlap = min(f.last, g.last) - max(f.first, g.first)
            span = max(min(f.last - f.first, g.last - g.first), 1)
            if same_nodes and overlap > 0 and overlap * 2 >= span:
                self.skipped.append((name, f"같은 시간 · 같은 노드의 로그가 이미 있다({g.name}) — 다른 서버에서 돈 sar.sh 이거나 같은 파일"))
                return False
        self.files.append(f)
        for n in f.nodes.values():
            mine = self.nodes.get(n.name)
            if mine is None:
                self.nodes[n.name] = n
            else:
                mine.merge_from(n)
        return True

    # ── 꺼내 쓰는 도우미 ──
    def of(self, kind: str) -> list[_Node]:
        return sorted((n for n in self.nodes.values() if n.kind == kind), key=lambda n: _natural(n.name))

    def span(self) -> tuple[int, int]:
        return min(f.first for f in self.files), max(f.last for f in self.files)

    def interval(self) -> int | None:
        ivs = [f.interval for f in self.files if f.interval]
        return max(set(ivs), key=ivs.count) if ivs else None

    def actual_interval(self) -> float | None:
        """실제 간격 — 끊긴 시간을 뺀 수집 시간 ÷ 표본 사이 수. 적힌 간격보다 조금 긴 것이 보통이다(명령이 도는 시간)."""
        secs = sum(f.last - f.first - sum(b - a for a, b in f.gaps) for f in self.files)
        steps = sum(f.blocks - 1 - len(f.gaps) for f in self.files)
        return secs / steps if steps > 0 else None

    def systems(self) -> list[list[str]]:
        """노드 이름이 겹치는 파일끼리 묶는다 — 묶음이 둘 이상이면 서로 다른 시스템의 로그가 섞인 것이다."""
        groups: list[tuple[set[str], list[str]]] = []
        for f in self.files:
            mine = set(f.nodes) - {"합계"}
            hit = [g for g in groups if g[0] & mine]
            nodes, names = set(mine), [f.name]
            for g in hit:
                nodes |= g[0]
                names = g[1] + names
                groups.remove(g)
            groups.append((nodes, names))
        return [sorted(g[0], key=_natural) for g in groups]

    def fabric(self) -> str:
        names = {x for f in self.files for x in f.fabric}
        return names.pop() if len(names) == 1 else ""

    def gaps(self) -> list[tuple[int, int]]:
        out = [g for f in self.files for g in f.gaps]
        fs = sorted(self.files, key=lambda f: f.first)
        limit = max(GAP_MIN_S, 3 * (self.interval() or 5))
        for a, b in zip(fs, fs[1:], strict=False):
            if b.first - a.last > limit:
                out.append((a.last, b.first))
        return sorted(out)


def _natural(s: str):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


# ── 칸 → 값 ──────────────────────────────────────────────────────────

def _bucket_val(agg: tuple, key: str, what: str = "avg") -> float | None:
    keys, n = agg[0], agg[1]
    try:
        i = keys.index(key)
    except ValueError:
        return None
    if what == "avg":
        return agg[2][i] / n
    return agg[4][i] if what == "max" else agg[3][i]


def _stat(node: _Node, key: str) -> dict | None:
    """노드 하나의 열 하나 — 평균(표본 가중) · 최소 · 최대와 그 칸."""
    n = s = 0.0
    mx = mn = None
    mx_b = None
    for b, agg in node.buckets.items():
        keys = agg[0]
        if key not in keys:
            continue
        i = keys.index(key)
        n += agg[1]
        s += agg[2][i]
        if mx is None or agg[4][i] > mx:
            mx, mx_b = agg[4][i], b
        if mn is None or agg[3][i] < mn:
            mn = agg[3][i]
    if not n:
        return None
    return {"avg": s / n, "max": mx, "min": mn, "max_at": mx_b * BUCKET_S if mx_b is not None else None, "n": int(n)}


def _p95(node: _Node) -> float | None:
    total = sum(node.hist)
    if not total:
        return None
    need, acc = total * 0.95, 0
    for i, c in enumerate(node.hist):
        acc += c
        if acc >= need:
            return float(i)
    return 100.0


def _r(v, nd=1):
    return None if v is None else round(v, nd)


def _fmt(sec: int | None, short: bool = False) -> str:
    if sec is None:
        return ""
    return _dt(sec).strftime("%m-%d %H:%M" if short else "%Y-%m-%d %H:%M")


def _span_text(a: int, b: int) -> str:
    d = b - a
    days, rest = divmod(d, 86400)
    hours = rest // 3600
    return f"{days}일 {hours}시간" if days else f"{hours}시간 {rest % 3600 // 60}분"


class _Timeline:
    """보여 줄 칸 — 5분 칸을 MAX_POINTS 에 맞춰 넓힌 시간 축."""

    def __init__(self, first: int, last: int):
        self.step_min = next((m for m in VIEW_STEPS_MIN if (last - first) / (m * 60) <= MAX_POINTS), VIEW_STEPS_MIN[-1])
        self.step = self.step_min * 60
        self.start = first // self.step * self.step
        self.count = (last - self.start) // self.step + 1
        self.labels = [_dt(self.start + i * self.step).strftime("%Y-%m-%d %H:%M") for i in range(self.count)]

    def series(self, node: _Node, key: str, what: str = "avg", scale: float = 1.0) -> list[float | None]:
        """칸마다 — avg 는 표본 가중 평균, max 는 칸 안의 최대. 표본이 없는 칸은 None."""
        cnt = [0.0] * self.count
        acc: list[float | None] = [None] * self.count
        for b, agg in node.buckets.items():
            keys = agg[0]
            if key not in keys:
                continue
            i = keys.index(key)
            j = (b * BUCKET_S - self.start) // self.step
            if not 0 <= j < self.count:
                continue
            if what == "avg":
                acc[j] = (acc[j] or 0.0) + agg[2][i]
                cnt[j] += agg[1]
            else:
                v = agg[4][i]
                if acc[j] is None or v > acc[j]:
                    acc[j] = v
        if what == "avg":
            return [None if c == 0 else round(a / c * scale, 2) for a, c in zip(acc, cnt, strict=True)]
        return [None if a is None else round(a * scale, 2) for a in acc]


def _has(series: list[dict]) -> bool:
    return any(v for s in series for v in s["data"])


# ── 화면 ─────────────────────────────────────────────────────────────

CPU_NOTE = "CPU 사용률 = 100 − idle(user · sys · wait 를 더한 값). 셀의 CPU 도 sar.sh 가 같은 식으로 낸 값이다."


def _hours(node: _Node, key: str = "cpu") -> tuple[list[str], dict[str, list[float | None]]]:
    """날짜마다 · 시(0~23)마다 평균 — 매일 같은 시간에 오르는지 보려고."""
    acc: dict[str, list[list[float]]] = {}
    for b, agg in node.buckets.items():
        keys = agg[0]
        if key not in keys:
            continue
        i = keys.index(key)
        d = _dt(b * BUCKET_S)
        day = d.strftime("%m-%d")
        row = acc.setdefault(day, [[0.0, 0.0] for _ in range(24)])
        row[d.hour][0] += agg[2][i]
        row[d.hour][1] += agg[1]
    days = sorted(acc)
    return days, {day: [round(s / c, 1) if c else None for s, c in acc[day]] for day in days}


def _sample_word(s: SarSet) -> str:
    iv = s.interval()
    return f"{iv}초 표본" if iv else "표본"


def _screen_host(s: SarSet, tl: _Timeline) -> dict | None:
    dbs = s.of(DB)
    if not dbs:
        return None
    sw = _sample_word(s)
    step = f"점 하나 = {tl.step_min}분 평균" if tl.step_min < 60 else f"점 하나 = {tl.step_min // 60}시간 평균"
    panels: list[dict] = []

    rows = []
    for n in dbs:
        st = {k: _stat(n, k) for k in ("cpu", "usr", "sys", "wait", "runq", "umem", "rmem", "swap", "eth_rv", "eth_tr", "ic_rv", "ic_tr", "core_cnt")}
        cpu = st["cpu"]

        def g(k, what="avg", nd=1, st=st):
            return _r(st[k][what], nd) if st[k] else None
        rows.append([n.name, g("cpu"), _r(_p95(n), 0), g("cpu", "max"), _fmt(cpu["max_at"], True) if cpu else "", g("usr"), g("sys"), g("wait"),
                     g("runq"), g("runq", "max", 0), g("umem"), g("rmem"), g("rmem", "max"), g("swap", "max"),
                     g("eth_rv"), g("eth_tr"), g("ic_rv"), g("ic_tr"), g("ic_rv", "max"), g("ic_tr", "max"), cpu["n"] if cpu else None])
    panels.append(p_table("DB 서버 — 노드별 요약", ["노드", "CPU 평균 %", "CPU 95% 지점", "CPU 최대 %", "최대 시각(5분 칸)", "user %", "sys %", "wait %",
                                                  "run queue 평균", "run queue 최대", "메모리 사용 %", "메모리 실사용 %", "실사용 최대 %", "swap 최대 %",
                                                  "Ethernet 받은 MB/s", "보낸 MB/s", "인터커넥트 받은 MB/s", "보낸 MB/s", "받은 최대", "보낸 최대", "표본 수"],
                          rows, ["sar.sh › DBMS Server"],
                          note=CPU_NOTE + f" 메모리 사용 = (전체 − free) ÷ 전체, 실사용 = (전체 − free − inactive) ÷ 전체(sar.sh 의 식). 최대는 {sw}의 최대, 시각은 그 표본이 든 5분 칸.",
                          key="sar.host.summary"))

    cpu_series = [{"name": n.name, "data": tl.series(n, "cpu")} for n in dbs]
    if _has(cpu_series):
        panels.append(p_line("DB 서버 CPU 사용률 — 노드별", tl.labels, cpu_series, "%", ["sar.sh › DBMS Server"], note=f"{CPU_NOTE} {step}.", wide=True,
                             key="sar.host.cpu"))

    # 분포 — 표본이 어느 구간에 몰려 있나(10% 칸)
    bins = [f"{i * 10}–{i * 10 + 10}" for i in range(10)]
    dist = []
    for n in dbs:
        total = sum(n.hist)
        if total:
            dist.append({"name": n.name, "data": [round(sum(n.hist[i * 10:(i + 1) * 10 + (1 if i == 9 else 0)]) / total * 100, 1) for i in range(10)]})
    if dist:
        panels.append(p_line("CPU 사용률 분포 — 표본이 든 구간(%)", bins, dist, "% of 표본", ["sar.sh › DBMS Server"],
                             note=f"{sw}을 CPU 사용률 10% 칸으로 나눈 비율. 평균이 같아도 오른쪽 칸이 두꺼우면 자주 바빴다는 뜻이다.", bar=True))

    hours = [f"{h:02d}시" for h in range(24)]
    prof = []
    for n in dbs:
        days, by = _hours(n)
        if not days:
            continue
        avg = []
        for h in range(24):
            vals = [by[d][h] for d in days if by[d][h] is not None]
            avg.append(round(sum(vals) / len(vals), 1) if vals else None)
        prof.append({"name": n.name, "data": avg})
    if prof:
        panels.append(p_line("시간대별 CPU 평균 — 노드별", hours, prof, "%", ["sar.sh › DBMS Server"],
                             note="받은 날들의 같은 시(時)를 평균했다. 매일 같은 시간에 오르면 업무 · 배치의 피크다.", key="sar.host.hourly"))

    tops = []
    for n in dbs:
        days, by = _hours(n)
        for d in days:
            for h, v in enumerate(by[d]):
                if v is not None:
                    tops.append((v, n.name, d, h))
    if tops:
        tops.sort(reverse=True)
        panels.append(p_table("CPU 가 높았던 시간 — 상위 10", ["노드", "날짜", "시간", "그 1시간의 CPU 평균 %"],
                              [[nm, d, f"{h:02d}:00–{h + 1:02d}:00", v] for v, nm, d, h in tops[:TOP_HOURS]], ["sar.sh › DBMS Server"],
                              note="노드 · 날짜 · 시(時)마다 평균을 내어 큰 순서로."))

    for n in dbs:
        days, by = _hours(n)
        if len(days) > 1:
            panels.append(p_line(f"날마다 겹쳐 보기 — {n.name} 시간대별 CPU", hours, [{"name": d, "data": by[d]} for d in days], "%",
                                 ["sar.sh › DBMS Server"], note="선 하나가 하루. 선들이 같은 시간에 함께 오르면 매일 되풀이되는 피크다.", wide=True, tags={"node": n.name}))
        parts = [{"name": lab, "data": tl.series(n, k)} for k, lab in (("usr", "user"), ("nice", "nice"), ("sys", "sys"), ("wait", "wait"))]
        parts = [p for p in parts if any(v is not None for v in p["data"])]
        if _has(parts):
            total = tl.series(n, "cpu")
            rest = [None if t is None else max(0.0, round(t - sum(p["data"][i] or 0 for p in parts), 2)) for i, t in enumerate(total)]
            if max((v for v in rest if v is not None), default=0) >= 1:
                parts.append({"name": "그 밖", "data": rest})
            panels.append(p_line(f"CPU 내역 — {n.name}", tl.labels, parts, "%", ["sar.sh › DBMS Server"], stacked=True, wide=True, tags={"node": n.name},
                                 note=f"쌓은 높이 = CPU 사용률. 「그 밖」 은 CPU 사용률에서 나머지를 뺀 것(steal · irq 같은, sar.sh 가 따로 적지 않은 몫). {step}."))

    def per_node(title, key, unit, note="", what="avg", rkey=""):
        ser = [{"name": n.name, "data": tl.series(n, key, what)} for n in dbs]
        if _has(ser):
            panels.append(p_line(title, tl.labels, ser, unit, ["sar.sh › DBMS Server"], note=note or f"{step}.", key=rkey))

    per_node("Run queue — 노드별", "runq", "개", note=f"실행을 기다리는 프로세스 수. 코어 수보다 오래 크면 CPU 가 모자란다. {step}.", rkey="sar.host.runq")
    per_node("메모리 실사용률 — 노드별", "rmem", "%", note=f"(전체 − free − inactive) ÷ 전체. {step}.", rkey="sar.host.mem_real")
    per_node("메모리 사용률(캐시 포함) — 노드별", "umem", "%", note=f"(전체 − free) ÷ 전체 — 파일 캐시까지 든 값이라 늘 높다. {step}.", rkey="sar.host.mem_used")
    per_node("swap 사용률 — 노드별", "swap", "%", rkey="sar.host.swap")
    per_node("메모리 사용량(GB) — 노드별", "mem_used_gb", "GB", note=f"이 판의 sar.sh 는 메모리를 GB 로 적는다(free 와 더하면 전체). {step}.", rkey="sar.host.mem_gb")
    per_node("swap 사용량(GB) — 노드별", "swap_gb", "GB")
    per_node("Ethernet 받은 MB/s — 노드별", "eth_rv", "MB/s")
    per_node("Ethernet 보낸 MB/s — 노드별", "eth_tr", "MB/s")
    fab = s.fabric()
    ic = f"인터커넥트({fab})" if fab else "인터커넥트"
    per_node(f"{ic} 받은 MB/s — 노드별", "ic_rv", "MB/s", note=f"RDS(와 TCP)를 더한 전체(sar.sh 의 tot). {step}.")
    per_node(f"{ic} 보낸 MB/s — 노드별", "ic_tr", "MB/s")
    if not any(p.get("tags") for p in panels):
        pickers = []
    else:
        pickers = [{"key": "node", "label": "노드", "options": [{"value": n.name, "label": n.name} for n in dbs]}]
    return {"id": "host", "label": "DB 서버", "pickers": pickers, "panels": panels}


def _screen_cell(s: SarSet, tl: _Timeline) -> dict | None:
    cells = s.of(CELL)
    tot = s.of(TOTAL)
    if not cells:
        return None
    step = f"점 하나 = {tl.step_min}분 평균" if tl.step_min < 60 else f"점 하나 = {tl.step_min // 60}시간 평균"
    src = ["sar.sh › Cell Disk Server"]
    panels: list[dict] = []
    cpu_key = _cell_cpu_key(cells)
    cpu_label = "CPU" if cpu_key == "cpu" else "CPU(user)"
    fab = s.fabric()
    net = f"네트워크({fab})" if fab else "네트워크"
    keys = (cpu_key, "fls_r", "fls_w", "fls_tps", "fls_avg", "fls_max", "fls_svctm", "dsk_r", "dsk_w", "dsk_tps", "dsk_avg", "dsk_max", "dsk_svctm",
            "pmem_r", "pmem_w", "net_rv", "net_tr")
    rows = []
    for n in cells + tot:
        st = {k: _stat(n, k) for k in keys}

        def g(k, what="avg", nd=1, st=st):
            return _r(st[k][what], nd) if st[k] else None
        rows.append([n.name, g(cpu_key), g(cpu_key, "max"), g("fls_r"), g("fls_w"), g("fls_r", "max"), g("fls_tps", nd=0), g("fls_tps", "max", 0),
                     g("fls_avg"), g("fls_max", "max"), g("fls_svctm", nd=2), g("fls_svctm", "max", 2),
                     g("dsk_r"), g("dsk_w"), g("dsk_tps", nd=0), g("dsk_avg"), g("dsk_max", "max"), g("dsk_svctm", nd=2), g("dsk_svctm", "max", 2),
                     g("pmem_r"), g("net_rv"), g("net_tr")])
    panels.append(p_table("스토리지 서버 — 셀별 요약", ["셀", f"{cpu_label} 평균 %", f"{cpu_label} 최대 %", "Flash 읽기 MB/s", "Flash 쓰기 MB/s", "Flash 읽기 최대", "Flash IOPS", "Flash IOPS 최대",
                                                    "Flash 사용률 평균 %", "Flash 사용률 최대 %", "Flash 서비스 시간 ms", "Flash 서비스 시간 최대",
                                                    "Disk 읽기 MB/s", "Disk 쓰기 MB/s", "Disk IOPS", "Disk 사용률 평균 %", "Disk 사용률 최대 %", "Disk 서비스 시간 ms", "Disk 서비스 시간 최대",
                                                    "PMEM 읽기 MB/s", f"{net} 받은 MB/s", "보낸 MB/s"],
                          rows, src, note="사용률 = 셀 안 디스크들의 %util(sar -d) 평균 · 최대, 서비스 시간 = svctm 평균, IOPS = tps 합. "
                          "「합계」 는 sar.sh 가 셀을 모은 줄이다 — MB/s · IOPS · 네트워크는 셀을 더한 값, 사용률 · 서비스 시간 · CPU 는 셀의 평균. "
                          "값이 없는 열은 이 장비 · 판에 없는 것이다.", key="sar.cell.summary"))

    def per_cell(title, key, unit, note="", wide=False, what="avg", rkey=""):
        ser = [{"name": n.name, "data": tl.series(n, key, what)} for n in cells]
        if _has(ser):
            panels.append(p_line(title, tl.labels, ser, unit, src, note=note or f"{step}.", wide=wide, key=rkey))

    if cpu_key == "cpu":
        per_cell("셀 CPU 사용률 — 셀별", "cpu", "%", note=f"{CPU_NOTE} {step}.", wide=True, rkey="sar.cell.cpu")
    else:
        per_cell("셀 CPU(user %) — 셀별", "cpu_usr", "%", note=f"이 판의 sar.sh 는 셀 CPU 를 user % 로만 적는다(sys · wait 는 빠져 있다). {step}.", wide=True,
                 rkey="sar.cell.cpu")
    for t in tot:
        rw = [{"name": "읽기", "data": tl.series(t, "fls_r")}, {"name": "쓰기", "data": tl.series(t, "fls_w")}]
        if _has(rw):
            panels.append(p_line("Flash 처리량 — 셀 합계", tl.labels, rw, "MB/s", src, note=f"{step}.", stacked=True, key="sar.cell.flash_mbps"))
        rw = [{"name": "읽기", "data": tl.series(t, "dsk_r")}, {"name": "쓰기", "data": tl.series(t, "dsk_w")}]
        if _has(rw):
            panels.append(p_line("Disk 처리량 — 셀 합계", tl.labels, rw, "MB/s", src, note=f"{step}.", stacked=True, key="sar.cell.disk_mbps"))
    per_cell("Flash IOPS — 셀별", "fls_tps", "IOPS")
    per_cell("Flash 사용률(디스크 평균 %util) — 셀별", "fls_avg", "%", rkey="sar.cell.flash_util")
    per_cell("Flash 서비스 시간 — 셀별", "fls_svctm", "ms", note=f"svctm 평균. {step}.", rkey="sar.cell.flash_svc")
    per_cell("Disk IOPS — 셀별", "dsk_tps", "IOPS")
    per_cell("Disk 사용률(디스크 평균 %util) — 셀별", "dsk_avg", "%", rkey="sar.cell.disk_util")
    per_cell("Disk 서비스 시간 — 셀별", "dsk_svctm", "ms", note=f"svctm 평균. {step}.", rkey="sar.cell.disk_svc")
    per_cell("PMEM 읽기 — 셀별", "pmem_r", "MB/s")
    per_cell(f"셀 {net} 받은 MB/s — 셀별", "net_rv", "MB/s")
    per_cell(f"셀 {net} 보낸 MB/s — 셀별", "net_tr", "MB/s")
    return {"id": "cell", "label": "스토리지 서버", "pickers": [], "panels": panels}


def _cell_cpu_key(cells: list[_Node]) -> str:
    """셀 CPU 를 무엇으로 — 100 − idle 이 있으면 그것, 옛 판은 user % 뿐이다."""
    has = any("cpu" in agg[0] for n in cells for agg in list(n.buckets.values())[:1])
    return "cpu" if has else "cpu_usr"


def sar_part(s: SarSet) -> dict:
    """화면 묶음 한 조각 — 개요의 숫자 줄 · 개요에 놓을 패널 · 자기 화면 · 걸러 낸 것 · meta (app/perf_intake.py 가 다른 자료와 합친다)."""
    if not s.files:
        raise BundleError("서버 자원 로그(sar.sh)에서 읽을 표본을 찾지 못했습니다.")
    first, last = s.span()
    tl = _Timeline(first, last)
    dbs, cells = s.of(DB), s.of(CELL)
    iv = s.interval()
    act = s.actual_interval()
    versions = sorted({v for f in s.files for v in f.versions})
    items = [{"label": "서버 자원 로그", "value": _span_text(first, last), "hint": f"{_fmt(first, True)} ~ {_fmt(last, True)} · 파일 {len(s.files)}개"
              + (f" · {iv}초 간격" if iv else "") + (f"(실제 {act:.1f}초)" if act and iv and abs(act - iv) >= 0.5 else "")}]
    if dbs:
        avg = {n.name: (_stat(n, "cpu") or {}).get("avg") for n in dbs}
        avg = {k: v for k, v in avg.items() if v is not None}
        if avg:
            hi = max(avg, key=avg.get)
            lo = min(avg, key=avg.get)
            items.append({"label": "DB 서버 CPU 평균", "value": f"{avg[hi]:.0f}%", "hint": f"가장 높은 노드 {hi}" + (f" · 가장 낮은 {lo} {avg[lo]:.0f}%" if lo != hi else "")})
        mx = [(st["max"], n.name, st["max_at"]) for n in dbs if (st := _stat(n, "cpu"))]
        if mx:
            v, nm, at = max(mx)
            items.append({"label": "DB 서버 CPU 최대", "value": f"{v:.0f}%", "hint": f"{nm} · {_fmt(at, True)} 무렵({_sample_word(s)})"})
        mem = [(st["max"], n.name) for n in dbs if (st := _stat(n, "rmem"))]
        if mem:
            v, nm = max(mem)
            items.append({"label": "메모리 실사용 최대", "value": f"{v:.0f}%", "hint": nm})
    if cells:
        ck = _cell_cpu_key(cells)
        cc = [(st["max"], n.name) for n in cells if (st := _stat(n, ck))]
        if cc:
            v, nm = max(cc)
            items.append({"label": "셀 CPU 최대" if ck == "cpu" else "셀 CPU(user) 최대", "value": f"{v:.0f}%", "hint": nm})
        sv = [st["avg"] for n in cells if (st := _stat(n, "fls_svctm"))]
        if sv:
            items.append({"label": "Flash 서비스 시간 평균", "value": f"{sum(sv) / len(sv):.2f}ms", "hint": f"셀 {len(sv)}대 평균"})
    summary = p_stats(items, key="sar.stats")
    summary["title"] = "서버 자원(sar.sh)"
    summary["role"] = "summary"

    notes = [[n, why] for n, why in s.skipped]
    bad = sum(f.bad_lines for f in s.files)
    if bad:
        notes.append(["읽지 못한 줄", f"{bad:,}줄 — 깨진 줄 · ssh 오류 같은 글. 표본에서 뺐다"])
    unknown = sorted({u for f in s.files for u in f.unknown})
    if unknown:
        notes.append(["모르는 열 묶음", " · ".join(unknown[:6]) + " — 그 열은 건너뛰었다(sar.sh 판이 다르면 머리줄이 다르다)"])
    gaps = s.gaps()
    if gaps:
        long = sorted(gaps, key=lambda g: g[0] - g[1])[:5]
        notes.append(["수집이 끊긴 시간", f"{len(gaps)}곳 — " + " · ".join(f"{_fmt(a, True)}~{_fmt(b, True)}" for a, b in sorted(long))
                      + (" …" if len(gaps) > 5 else "") + ". 차트에서는 그 자리가 끊겨 보인다"])
    if len(versions) > 1:
        notes.append(["sar.sh 판이 섞여 있다", " · ".join(versions)])
    for msg in sorted({m for f in s.files for m in f.notes}):
        notes.append(["판에 따른 읽기", msg])
    failed: dict[str, int] = {}
    for f in s.files:
        for nm, c in f.failed.items():
            failed[nm] = failed.get(nm, 0) + c
    if failed:
        notes.append(["값이 모두 0 인 줄", " · ".join(f"{nm} {c:,}줄" for nm, c in sorted(failed.items(), key=lambda x: _natural(x[0])))
                      + " — 그 순간 그 서버의 수집이 실패한 것이다. 0 으로 그리면 CPU 100% · I/O 0 으로 보여 뺐다(차트에서 끊겨 보인다)"])
    systems = s.systems()
    if len(systems) > 1:
        notes.append(["서로 다른 시스템이 섞인 것 같다", f"노드가 겹치지 않는 묶음 {len(systems)}개 — "
                      + " / ".join(" · ".join(g[:4]) + (" …" if len(g) > 4 else "") for g in systems) + ". 한 시스템씩 따로 넣는 것이 맞다"])

    screens = [x for x in (_screen_host(s, tl), _screen_cell(s, tl)) if x]
    over = []
    cpu = [{"name": n.name, "data": tl.series(n, "cpu")} for n in dbs]
    if _has(cpu):
        step = f"{tl.step_min}분" if tl.step_min < 60 else f"{tl.step_min // 60}시간"
        over.append(p_line("DB 서버 CPU 사용률 — 노드별", tl.labels, cpu, "%", ["sar.sh › DBMS Server"], note=f"{CPU_NOTE} 점 하나 = {step} 평균.", wide=True))
    over += [p_kv("서버 자원 로그", {
        "수집 도구": f"sar.sh {' · '.join(versions)}" if versions else "sar.sh",
        "기간": f"{_fmt(first)} ~ {_fmt(last)}", "간격": f"{iv}초" + (f"(실제 {act:.1f}초)" if act else "") if iv else "",
        "DB 서버": f"{len(dbs)}대 — {' · '.join(n.name for n in dbs)}" if dbs else "", "스토리지 서버": f"{len(cells)}대 — {' · '.join(n.name for n in cells)}" if cells else "",
        "파일": f"{len(s.files)}개", "차트의 점": f"{tl.step_min}분 평균" if tl.step_min < 60 else f"{tl.step_min // 60}시간 평균",
    }, ["sar.sh"], key="sar.info")]
    label = f"서버 자원 로그 {_span_text(first, last)} · DB 서버 {len(dbs)}대" + (f" · 스토리지 서버 {len(cells)}대" if cells else "")
    meta = {"begin": _fmt(first), "end": _fmt(last), "sar_version": " · ".join(versions), "interval_s": iv,
            "db_nodes": [n.name for n in dbs], "cells": [n.name for n in cells],
            "names": {"host": [n.name for n in dbs], "cell": [n.name for n in cells]}}      # 3.보고서의 이름 바꾸기
    return {"kind": "sar", "label": label, "summary": summary, "overview": over, "screens": screens, "notes": notes, "meta": meta}
