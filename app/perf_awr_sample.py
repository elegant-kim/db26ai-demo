"""⑥ DB성능관리 — **합성** AWR HTML 리포트 묶음 (2026-12-04).

지어낸 2노드 RAC `DEMODB` 의 하루치(24구간 × 2인스턴스, 한 장이 빠져 있다) — 자료 올리기가 꺼진 서버 · 테스트 · 캡처용.
실제 리포트의 **모양**만 흉내 낸다: 표의 summary 문구, 머리줄, 쉼표 찍힌 숫자, 단위가 붙은 평균 대기('113.78us'), 콜론으로 끝나는 라벨.
숫자는 전부 지어낸 것이고 seed 가 같으면 같은 묶음이 나온다. 읽는 쪽은 app/perf_awrset.py.

이야기: 낮(13~14시)에 OLTP 부하가 몰리고 그 대부분이 1번 노드에 실린다. 새벽 1~3시에는 배치가 I/O 를 쓴다. 15시에 행 잠금 대기가 잠깐 는다.
Exadata(2026-12-05): 새벽 배치가 스마트 스캔을 쓴다 — Storage Index 로 30% 를 건너뛰고 HCC 를 셀이 풀어 거른다. 2시에는 democel02 의 CPU 가 올라
셀이 일부를 Passthru · Reverse Offload 로 넘기고(까닭 cellsrv) 그 시간의 셀 CPU 이상치에 democel02 가 찍힌다. 4시 2번 노드는 대상 바이트만 세고
스마트 스캔이 돌지 않았다(큰 읽기가 direct path read 로 갔다 — 실제 리포트에서 본 일). 셀은 같은 이름의 sar.sh 표본(app/perf_sar_sample.py)과 같다.
"""
from __future__ import annotations

import io
import math
import random
import zipfile
from datetime import datetime, timedelta
from html import escape

DB = "DEMODB"
DBID = "1234567890"
INSTS = {1: ("DEMODB1", "demodb01"), 2: ("DEMODB2", "demodb02")}
CORES = 12
MEM_GB = 512
START = datetime(2026, 11, 10, 0, 0, 12)
HOURS = 24
MISSING = {(2, 13)}          # 2번 인스턴스의 13시 리포트는 받지 못한 것으로 — 「빠진 구간」 이 어떻게 보이는지

# (이벤트, wait class, 그 class 안의 몫, 평균 대기 ms)
EVENTS = [
    ("cell single block physical read", "User I/O", 0.55, 0.21), ("cell smart table scan", "User I/O", 0.30, 0.95), ("direct path read", "User I/O", 0.15, 0.62),
    ("log file sync", "Commit", 1.0, 0.84), ("gc cr block 2-way", "Cluster", 0.6, 0.18), ("gc buffer busy acquire", "Cluster", 0.4, 1.9),
    ("enq: TX - row lock contention", "Application", 1.0, 41.0), ("library cache: mutex X", "Concurrency", 0.6, 0.07), ("cursor: pin S", "Concurrency", 0.4, 0.05),
    ("SQL*Net more data to client", "Network", 1.0, 0.03), ("reliable message", "Other", 1.0, 0.4),
]
CLASSES = ["DB CPU", "User I/O", "System I/O", "Commit", "Cluster", "Application", "Concurrency", "Network", "Other", "Administrative", "Configuration", "Queueing"]
# (SQL ID, 모듈, 글 앞부분, 낮 가중치, 배치 가중치, CPU 비중 %)
SQLS = [
    ("7k2m9qz1x4c8a", "JDBC Thin Client", "SELECT /* 주문 조회 */ o.order_id, o.status FROM orders o WHERE o.cust_id = :1", 5.0, 0.2, 97),
    ("3fw8n5d0y7h2b", "JDBC Thin Client", "UPDATE /* 재고 차감 */ inventory SET qty = qty - :1 WHERE item_id = :2", 3.0, 0.1, 88),
    ("9c1t6v4p2r0ks", "DBMS_SCHEDULER", "BEGIN /* 일 마감 */ pkg_close.run_daily(:1); END;", 0.1, 6.0, 42),
    ("5h3x0j8w6m1dq", "DBMS_SCHEDULER", "INSERT /*+ APPEND */ INTO sales_agg SELECT /* 집계 */ region, SUM(amt) FROM sales", 0.1, 4.0, 35),
    ("1b7g4s9e2u6zn", "JDBC Thin Client", "SELECT /* 대시보드 */ COUNT(*) FROM orders WHERE order_dt >= :1", 2.0, 0.3, 99),
    ("8d5a2k7c3v9fy", "SQL*Plus", "SELECT /* 임시 조회 */ * FROM order_items WHERE order_id IN (SELECT order_id FROM orders", 0.8, 0.0, 64),
    ("4q9r1m6t8x3hj", "JDBC Thin Client", "BEGIN /* 포인트 적립 */ pkg_point.accrue(:1, :2); END;", 1.5, 0.1, 91),
    ("6n0p3y5z7w2cg", "JDBC Thin Client", "SELECT /* 상품 검색 */ item_id, name FROM items WHERE name LIKE :1", 1.2, 0.0, 95),
]
PARAMS = [("compatible", "19.0.0"), ("cluster_database", "TRUE"), ("db_block_size", "8192"), ("open_cursors", "1000"), ("optimizer_adaptive_plans", "TRUE"),
          ("parallel_max_servers", "128"), ("pga_aggregate_target", "34359738368"), ("processes", "2000"), ("sga_target", "137438953472")]


def _c(x, nd=0) -> str:
    """쉼표 찍힌 숫자 — AWR 이 찍는 모양."""
    if x is None:
        return ""
    return f"{x:,.{nd}f}"


def _wait(ms: float) -> str:
    return f"{ms * 1000:.2f}us" if ms < 1 else f"{ms:.2f}ms"


def _tbl(summary: str, head: list[str], rows: list[list], title: str = "") -> str:
    h = f'<h3 class="awr">{escape(title)}</h3>\n' if title else ""
    out = [f'{h}<table border="0" class="tdiff" summary="{escape(summary)}">', "<tr>" + "".join(f'<th class="awrbg" scope="col">{escape(c)}</th>' for c in head) + "</tr>"]
    for i, r in enumerate(rows):
        cls = "awrc" if i % 2 else "awrnc"
        out.append("<tr>" + "".join(f'<td class="{cls}">{escape(str(c))}</td>' for c in r) + "</tr>")
    return "\n".join(out) + "\n</table>\n<p />\n"


def _rates(seed: int) -> dict[tuple[int, int], dict[str, float]]:
    """(인스턴스, 시) → wait class 별 평균 활성 세션."""
    rng = random.Random(seed)
    out = {}
    for inst in INSTS:
        share = 1.0 if inst == 1 else 0.28          # 낮 부하의 대부분이 1번 노드
        for h in range(HOURS):
            day = (0.6 + 9.0 * math.exp(-((h - 13.5) ** 2) / 14)) * share
            batch = (1.0 if 1 <= h <= 3 else 0.0) * (1.0 if inst == 1 else 0.4)

            def j():
                return rng.uniform(0.93, 1.07)
            out[inst, h] = {
                "DB CPU": (0.78 * day + 0.9 * batch) * j(), "User I/O": (0.07 * day + 2.6 * batch) * j(), "System I/O": 0.05 * j(), "Commit": 0.04 * day * j(),
                "Cluster": 0.05 * day * j(), "Application": (0.01 * day + (1.4 if h == 15 and inst == 1 else 0)) * j(), "Concurrency": 0.02 * day * j(),
                "Network": 0.005 * day * j(), "Other": 0.01 * j(), "Administrative": 0.0, "Configuration": 0.0, "Queueing": 0.0,
            }
    return out


# ── Exadata 구역 (2026-12-05) ─────────────────────────────────────────
# 셀 쪽 표는 셀 전체의 숫자라 같은 시간이면 두 인스턴스의 리포트에 똑같이 찍힌다 — 실제 리포트처럼 시간마다 한 번만 만든다.
# 표의 모양(summary · 두세 줄 머리줄 · 빈 칸 <td/> · colspan · rowspan · 값 칸의 링크 · Smart I/O 표의 두 칸 모자란 아랫 머리줄)은
# 실제 리포트의 것이고, 구성(장비 · 셀 · 디스크 · 같이 쓰는 DB)과 숫자는 지어낸 것이다.
MB = 1024 * 1024
GB = MB * 1024
CELLS = ("democel01", "democel02", "democel03")
CELL_SHARE = (0.35, 0.33, 0.32)
CELL_MODEL = "Oracle Corporation ORACLE SERVER X6-2L High Capacity"
FLASH, DISK = "F/2.9T", "H/7.3T"             # 셀당 Flash 4장 · 디스크 12장
NO_SCAN = (2, 4)                             # 이 리포트는 대상만 세고 스마트 스캔이 돌지 않았다
HOT_HOUR, HOT_CELL = 2, "democel02"          # 이 시간 이 셀의 CPU 가 올라 Passthru · Reverse Offload 가 생긴다
OTHER_DB = ("DEVDB", "2233445566")
_COUNTS = {"pt_cellsrv", "pt_user", "pt_timezone"}       # 구간의 세션 수 — 초당 값이 아니다
_X_STATS = [
    ("hcc_c", "HCC scan rdbms bytes compressed"), ("hcc_d", "HCC scan rdbms bytes decompressed"),
    ("uncompressed", "cell IO uncompressed bytes"), ("flash_hits", "cell flash cache read hits"),
    ("passthru", "cell num bytes in passthru during predicate offload"),
    ("pt_cellsrv", "cell num smart IO sessions using passthru mode due to cellsrv"),
    ("pt_timezone", "cell num smart IO sessions using passthru mode due to timezone"),
    ("pt_user", "cell num smart IO sessions using passthru mode due to user"),
    ("eligible", "cell physical IO bytes eligible for predicate offload"), ("si_saved", "cell physical IO bytes saved by storage index"),
    ("reverse", "cell physical IO bytes sent directly to DB node to balance CPU usage"), ("interconnect", "cell physical IO interconnect bytes"),
    ("returned", "cell physical IO interconnect bytes returned by smart scan"),
    ("read_reqs", "physical read total IO requests"), ("read_bytes", "physical read total bytes"),
]


def _exa_db(inst: int, h: int, rate: dict[str, float]) -> dict[str, float]:
    """한 인스턴스 · 한 시간의 cell 통계 — 바이트 · 요청은 초당 값, 세션 수(_COUNTS)는 구간 합. 셀 쪽 표도 이 값으로 만든다."""
    uio = rate["User I/O"]
    batch = 1 <= h <= 3
    rb = (41 * uio + 2) * MB                     # Load Profile 의 Read IO (MB) 와 같은 크기
    reqs = 2400 * uio + 150
    el = rb * (0.78 if batch else 0.16)
    x = {"scan": 1.0, "read_bytes": rb, "read_reqs": reqs, "eligible": el, "flash_hits": reqs * (0.86 if batch else 0.93),
         "pt_cellsrv": 0.0, "pt_user": 0.0, "pt_timezone": 0.0, "reverse": 0.0, "hcc_c": 0.0, "hcc_d": 0.0}
    if (inst, h) == NO_SCAN:                     # 대상만 세고 블록째 읽었다 — 돌아온 바이트 0, cell smart … 대기도 없다
        x.update(scan=0.0, returned=0.0, passthru=0.0, si_saved=0.0, uncompressed=0.0, interconnect=rb + 3 * MB)
        return x
    pas = el * (0.34 if h == HOT_HOUR else 0.015)
    si = el * (0.31 if batch else 0.05)
    work = el - pas - si
    ret = pas + work * (0.12 if batch else 0.2)
    x.update(passthru=pas, si_saved=si, returned=ret, uncompressed=work * (3.2 if batch else 1.0), interconnect=ret + (rb - el) + 3 * MB)
    if h == HOT_HOUR:
        x.update(pt_cellsrv=38.0 if inst == 1 else 11.0, reverse=el * 0.06)
    if batch:
        x.update(hcc_c=pas, hcc_d=pas * 3.2)     # Passthru 로 블록째 온 HCC 는 DB 서버가 푼다
    return x


class _H(str):
    """표 칸에 그대로 넣는 HTML(링크 · 이름표)."""


def _x_cell(c, head: bool) -> str:
    """칸 하나 — None = 빈 칸(<td/>), (글, colspan[, rowspan])."""
    v, cs, rs = (*c, 1, 1)[:3] if isinstance(c, tuple) else (c, 1, 1)
    a = (f' colspan="{cs}"' if cs > 1 else "") + (f' rowspan="{rs}"' if rs > 1 else "")
    if v is None:
        return f"<td{a}/>" if head else f'<td align="right"{a}/>'
    body = v if isinstance(v, _H) else escape(str(v))
    return f'<th class="exa"{a}>{body}</th>' if head else f'<td align="right"{a}>{body}</td>'


def _xtbl(summary: str, title: str, parts: list[tuple[str, list]]) -> str:
    """Exadata 구역의 표 — parts = [("h", 머리줄) | ("r", 값 줄)], 순서대로. 값 줄 뒤에 머리줄이 오면 같은 표 안의 다음 덩어리다."""
    lines = [f'<h3 class="awr">{escape(title)}</h3>', f'<table class="exa" border="0" width="600" summary="{escape(summary)}">']
    lines += [("<tr>" if k == "h" else '<tr class="exa">') + "".join(_x_cell(c, k == "h") for c in cells) + "</tr>" for k, cells in parts]
    return "\n".join(lines) + "\n</table>\n<p />\n"


def _exa_cell(h: int, rates: dict, seed: int) -> str:
    """한 시간의 Exadata 구역 HTML — 같은 시간의 두 인스턴스 리포트에 같은 것이 들어간다."""
    rng = random.Random(seed * 1000 + h)
    xs = [_exa_db(i, h, rates[i, h]) for i in INSTS]

    def tot(k: str) -> float:
        return sum(x[k] for x in xs)
    batch, hot = 1 <= h <= 3, h == HOT_HOUR
    secs = 3600.0
    uio = sum(rates[i, h]["User I/O"] for i in INSTS)
    share = [s * rng.uniform(0.97, 1.03) for s in CELL_SHARE]
    share = [s / sum(share) for s in share]
    out = []

    # 구성
    out.append(_xtbl("This table displays Model Configuration of Exadata Cells", "Exadata Storage Server Model", [
        ("h", ["Model", "CPU Count", "Memory (GB)", "# Cells", "Cells"]), ("r", [CELL_MODEL, "40/40", "128", "3", ", ".join(CELLS)])]))
    out.append(_xtbl("This table displays Version Configuration of Exadata Cells", "Exadata Storage Server Version", [
        ("h", ["Package Type", "Package Version", "Cells"]), ("r", ["Kernel", "4.14.35-1902.306.2.11.el7uek.x86_64", "All (3)"]),
        ("r", ["Cell", "cell-19.3.15.0.0_LINUX.X64_210221-1.x86_64", "All (3)"]), ("r", ["Offload", "cellofl-12.2.1.1.7_LINUX.X64_180506", "All (3)"]),
        ("r", ["Offload", "cellofl-19.3.15.0.0_LINUX.X64_210221", "All (3)"])]))
    out.append(_xtbl("This table displays storage information of Exadata Cells", "Exadata Storage Information", [
        ("h", [None, ("Size (GB)", 3), ("# Celldisks", 3), None, None]),
        ("h", ["# Cells", "Flash Cache", "PMEM Cache", "Flash Log", "Hard Disk", "Flash", "PMEM", "# Griddisks", "Cell Name"]),
        ("r", ["3", "11,876.25", None, "0.50", "12", "4", None, "24", "All (3)"]), ("r", ["Total (3)", "35,628.75", None, "1.50", "36", "12", None, "72", "All (3)"])]))
    out.append(_xtbl("This table displays celldisk information of Exadata Cells", "Exadata Celldisks", [
        ("h", ["Disk Type", "Celldisk Size (GB)", "# Celldisks", "Cells"]), ("r", [FLASH, "2,979.66", "4", "All (3)"]), ("r", [DISK, "7,451.59", "12", "All (3)"])]))
    out.append(_xtbl("This table displays ASM Diskgroups", "ASM Diskgroups", [
        ("h", ["Disk Group", "Size (GB)", "Used (GB)", "# Griddisks", "Redundancy", "State"]),
        ("r", ["DATAC1", "214,617.00", "131,402.12", "36", "HIGH", "CONNECTED"]), ("r", ["RECOC1", "53,654.25", "9,870.50", "36", "HIGH", "CONNECTED"])]))
    out.append(_xtbl("This table displays IORM objective", "IORM Objective", [("h", ["Begin", "End", "Cells"]), ("r", ["basic", None, "All (3)"])]))
    out.append(_xtbl("This table displays Flash Cache Configuration", "Flash Cache Configuration", [
        ("h", ["Mode", "Compression", "Status", "Size (GB)", "Cells"]), ("r", ["WriteBack", None, "normal", "35,628.75", "All"])]))

    # 셀 서버 I/O — 디스크 종류별(작은 읽기 · 작은 쓰기 · 큰 읽기 · 큰 쓰기)
    other = (3.0 + 2.0 * rng.random()) * MB                 # DEVDB 의 스마트 I/O(바이트/초)
    req = sum(x["eligible"] for x in xs if x["scan"]) + other
    si = tot("si_saved") + other * 0.05
    pas = tot("passthru") + other * 0.02
    rev = tot("reverse")
    fc = (req - si) * (0.62 if batch else 0.88)
    hd = req - si - fc
    sr = tot("read_reqs") * 0.97 + 40.0
    f_sr = 0.86 if batch else 0.93
    ks = ("sr", "sw", "lr", "lw")
    size = {"sr": 8 / 1024, "sw": 8 / 1024, "lr": 1.0, "lw": 1.0}       # 한 건의 MB
    io = {FLASH: {"sr": sr * f_sr, "sw": 420 + 110 * uio, "lr": fc / MB, "lw": 12 + 30 * batch},
          DISK: {"sr": sr * (1 - f_sr), "sw": 55 + 25 * batch, "lr": hd / MB, "lw": 20 + 45 * batch}}
    base = {FLASH: {"sr": 0.21, "sw": 0.09, "lr": 0.62, "lw": 0.38}, DISK: {"sr": 6.8, "sw": 2.4, "lr": 11.5, "lw": 8.6}}
    lat = {t: {k: v * rng.uniform(0.95, 1.08) * (1.3 if batch else 1.0) for k, v in base[t].items()} for t in base}
    ndisk = {FLASH: 12, DISK: 36}
    rows = []
    for t in (FLASH, DISK):
        d, lt = io[t], lat[t]
        iops, mbps = sum(d.values()), sum(d[k] * size[k] for k in ks)
        avg = sum(d[k] * lt[k] for k in ks) / iops
        util = min(95.0, iops / ndisk[t] / (20000 if t == FLASH else 180) * 100)
        rows.append(("r", [t, "3", str(ndisk[t]), _H(f'<a href="#CELLSRV_IOPS_CELL">{_c(iops, 2)}</a>'), (_c(iops / 3, 2), 2), *((_c(d[k] / 3, 2), 2) for k in ks),
                           _H(f'<a href="#CELLSRV_MBPS_CELL">{_c(mbps, 2)}</a>'), (_c(mbps / 3, 2), 2), *((_c(d[k] * size[k] / 3, 2), 2) for k in ks),
                           (_H(f'<a href="#CELLSRV_LATENCY_CELL">{_wait(avg)}</a>'), 2), *((_wait(lt[k]), 2) for k in ks),
                           (_H(f'<a href="#OS_IO_CELL">{util:.2f}</a>'), 2)]))
    kinds = ["Average", "Small Reads", "Small Writes", "Large Reads", "Large Writes"]
    out.append(_xtbl("This table contains a summary of cell server IO", "Performance Summary", [
        ("h", [None, None, None, ("IOPs", 11), ("IO MB/s", 11), ("Latency", 10)]),
        ("h", [None, None, None, ("Total", 1, 2), ("per Cell", 10), ("Total", 1, 2), ("per Cell", 10), ("per Cell", 10)]),
        ("h", ["Disk Type", "#Cells", "#Disks", *[(k, 2) for k in kinds] * 3, ("%Disk Utilization", 2)]), *rows]))
    oltp, scan = 97.6 - 3.5 * batch + rng.uniform(-0.4, 0.4), 71.0 + 10 * (not batch) + rng.uniform(-2, 2)
    out.append(_xtbl("This table contains flash cache performance summary", "Performance Summary", [
        ("r", ["Database Flash Cache Hit %", f"{rng.uniform(0.0, 0.3):.2f}"]), ("r", ["Database Flash Cache Temp Read Hit %", "0.00"]),
        ("r", ["Database Flash Cache Temp Write Hit %", "0.00"]), ("r", ["Database Memory Cache Hit%", None]), ("r", ["Database PMEM Cache Hit%", None]),
        ("r", ["Database PMEM Cache RDMA Hit%", None]), ("r", [_H('<a href="#CELL_FLASH_CACHE_UREADS_EFF">Cell Flash Cache OLTP Hit %</a>'), f"{oltp:.2f}"]),
        ("r", [_H('<a href="#CELL_FLASH_CACHE_UREADS_EFF">Cell Flash Cache Scan Hit %</a>'), f"{scan:.2f}"]), ("r", ["Cell Memory Cache Hit%", None]),
        ("r", ["Cell PMEM Cache Hit%", None]), ("r", ["Disk Write savings/s", _c(380 + 90 * uio, 2)]), ("r", ["Large Writes/s", f"{12 + 30 * batch:.2f}"])]))
    out.append(_xtbl("This table contains possible sources of disk activity", "Performance Summary", [
        ("h", [("I/O per second", 2)]), ("r", ["Redo log writes", _c(300 + 60 * uio, 2)]), ("r", ["Smart Scans (estd)", f"{hd / MB:.2f}" if batch else None]),
        ("r", ["Flash Cache misses (OLTP)", f"{io[DISK]['sr']:.2f}"]), ("r", ["Flash Cache read skips", None]), ("r", ["Flash Cache write skips", f"{2 + 3 * batch:.2f}"]),
        ("r", ["Flash Cache LW rejections (total)", f"{1 + 8 * batch:.2f}"]), ("r", ["Disk writer writes", f"{36 + 20 * batch:.2f}"]),
        ("r", ["Scrub IO", "30.00" if h < 6 else None]), ("h", [("% Utilization", 2)]), ("r", [_H(f'<a href="#OS_IO_CELL">{DISK}</a>'), f"{min(95.0, io[DISK]['sr'] / 36):.2f}"])]))

    # 단일 블록 읽기 — 대기 분포(읽지 않는 덩어리) · Database IOs · 작은 읽기의 출처와 지연
    buckets = ["<1us", "<2us", "<4us", "<8us", "<16us", "<32us", "<64us", "<128us", "<256us", "<512us", "<1ms", "<2ms", "<4ms", "<8ms",
               "<16ms", "<32ms", "<64ms", "<128ms", "<256ms", "<512ms", "<1s", ">=1s"]
    waits = tot("read_reqs") * secs * 0.9
    pcts = [None] * 4 + ["0.40", "6.10", "38.20", "33.10", "9.40", "3.20", "1.10", "0.90", "1.80", "3.60", "1.70", "0.40", "0.08", "<0.01(31)", "<0.01(9)", "<0.01(2)", None, None]
    out.append(_xtbl("This table contains flash cache performance summary single block reads", "Performance Summary", [
        ("h", [None, None, None, None, ("% of Total Waits", 22)]), ("h", [None, "Total Waits", "FG Waits", "Avg Wait", *buckets]),
        ("r", ["cell single block physical read", _c(waits), _c(waits * 0.97), _wait(lat[FLASH]["sr"] * f_sr + lat[DISK]["sr"] * (1 - f_sr)), *pcts]),
        ("h", [None, None, None, None, None, None, None, None, ("% of Total", 18)]),
        ("h", ["Small Reads Histogram", "Total", None, None, None, None, None, None, *buckets[4:]]),
        ("r", ["flash", _c(io[FLASH]["sr"] * secs), (None, 6), None, "4.10", "41.00", "36.20", "10.30", "4.90", "1.80", "0.90", "0.50", "0.20", "<0.01(3)", *[None] * 7]),
        ("r", ["disk", _c(io[DISK]["sr"] * secs), (None, 6), None, "<0.01(2)", "0.10", "0.30", "0.60", "1.40", "2.90", "8.80", "21.70", "33.40", "22.10", "6.90",
               "1.40", "0.30", "0.08", "<0.01(3)", None])]))
    blocks = [("h", ["Database IOs", "Value", "per Sec"]),
              ("r", ["physical read total IO requests", _c(tot("read_reqs") * secs), _c(tot("read_reqs"), 2)]),
              ("r", ["physical read IO requests", _c(tot("read_reqs") * secs * 0.96), _c(tot("read_reqs") * 0.96, 2)]),
              ("r", ["cell flash cache read hits", _c(tot("flash_hits") * secs), _c(tot("flash_hits"), 2)]),
              ("r", ["cell ram cache read hits", None, None]), ("r", ["cell pmem cache read hits", None, None]), ("r", ["cell RDMA reads", None, None]),
              ("h", ["Small Reads Distribution", "%Small Reads", "Small Reads/s"]),
              ("r", ["Flash", f"{f_sr * 100:.2f}", f"{io[FLASH]['sr']:.2f}"]), ("r", ["Disk", f"{(1 - f_sr) * 100:.2f}", f"{io[DISK]['sr']:.2f}"]),
              ("r", ["Memory Cache", None, "0.00"]), ("r", ["PMEM Cache", None, None])]
    for t, kind in ((FLASH, "Flash"), (DISK, "Disk")):
        n = io[t]["sr"]
        blocks += [("h", [f"Small Reads - {kind}", "# Cells", "Total Small Reads/s", "Cell Small Reads/s", "Disk Small Reads/s", "Latency"]),
                   ("r", [t, "3", _H(f'<a href="#CELLSRV_IOPS_CELL">{_c(n, 2)}</a>'), _H(f'<a href="#CELLSRV_IOPS_CELL">{_c(n / 3, 2)}</a>'),
                          _H(f'<a href="#CELLSRV_IOPS_CELL">{_c(n / ndisk[t], 2)}</a>'), _H(f'<a href="#CELLSRV_LATENCY_CELL">{_wait(lat[t]["sr"])}</a>')])]
    blocks.append(("h", ["Small Reads - PMEM", "# Cells", "Total Small Reads/s", "Cell Small Reads/s", "Disk Small Reads/s", "Latency"]))     # 값 줄이 없는 덩어리
    out.append(_xtbl("This table contains flash cache performance summary single block reads", "Performance Summary", blocks))

    # 스마트 I/O — 셀(과 Total)마다. 아랫 머리줄은 실제 리포트처럼 Hard Disk 묶음의 이름 두 칸이 빠져 있다
    pas_sh = [0.19, 0.62, 0.19] if hot else share
    rev_sh = [0.1, 0.8, 0.1]

    def smart_row(name: str, pct, r: float, s_i: float, f: float, d: float, p_: float, rv: float) -> list:
        def mb(v: float) -> str:
            return _c(v * secs / MB, 2)

        def mbs(v: float) -> str:
            return _c(v / MB, 2)

        def pc(v: float) -> str:
            return f"{v / r * 100:.2f}"
        off = r - p_            # 확인한 실제 리포트에서 Offload MB = 요청 − Passthru 였다
        return [name, pct, mb(r), mbs(r), *((mb(s_i), mbs(s_i), pc(s_i)) if s_i > 0 else (None, None, None)), mb(f), mbs(f), pc(f), mb(d), mbs(d),
                mb(off), mbs(off), pc(off), mb(p_), mbs(p_), pc(p_), *((mb(rv), mbs(rv), pc(rv)) if rv > 0 else (None, None, None))]
    srows = [("r", smart_row("Total (3)", None, req, si, fc, hd, pas, rev))]
    for c, sh, psh, rsh in zip(CELLS, share, pas_sh, rev_sh, strict=True):
        srows.append(("r", smart_row(c, f"{sh * 100:.2f}", req * sh, si * sh, fc * sh, hd * sh, pas * psh, rev * rsh)))
    out.append(_xtbl("This table displays Smart I/O statistics", "Smart IO", [
        ("h", [None, ("MB Requested", 3), ("Storage Index", 3), ("Flash Cache", 3), ("Hard Disk", 2), ("Offload", 3), ("Passthru", 3), ("Reverse Offload", 3)]),
        ("h", ["Cell Name", "% Total", "Total", "per Sec", "MB", "per Sec", "% Optimized", "MB", "per Sec", "% Optimized",
               "MB", "per Sec", "% Efficiency", "MB", "per Sec", "% Passthru", "MB", "per Sec", "% ReverseOffload"]), *srows]))

    # 셀 I/O 의 까닭 — 요청 순 · MB 순(같은 summary 의 표 둘, 읽는 쪽은 앞의 것)
    rsn = {"buffer cache reads": (sr, sr * 8 / 1024), "smart scan": ((fc + hd) / MB, (fc + hd) / MB), "redo log write": (300 + 60 * uio, (300 + 60 * uio) * 0.016),
           "self tune checkpoint writes": (95.0, 0.74), "redo log read": (6.0, 0.4), "Internal IO": (3.0, 0.1)}
    if batch:
        rsn["archive log write"] = (18.0, 18.0)
    if h < 6:
        rsn["scrub IO"] = (30.0, 30.0)
    for by, title in ((0, "Top IO Reasons by Requests"), (1, "Top IO Reasons by MB")):
        parts: list[tuple[str, list]] = [
            ("h", [None, None, ("Requests", 3), ("MB", 2), None] if by == 0 else [None, None, ("MB", 3), ("Requests", 2)]),
            ("h", ["Cell Name", "IO Reason", "%Cell", "Total Requests", "per Sec", "Total MB", "per Sec"] if by == 0 else
                  ["Cell Name", "IO Reason", "%Cell", "Total MB", "per Sec", "Total Requests", "per Sec"])]
        for name, sh in (("Total (3)", 1.0), *zip(CELLS, share, strict=True)):
            items = sorted(rsn.items(), key=lambda kv: -kv[1][by])[:6]
            whole = sum(v[by] for _k, v in rsn.items()) * sh
            for j, (reason, (rq, mbs_)) in enumerate(items):
                a, b = (rq * sh, mbs_ * sh) if by == 0 else (mbs_ * sh, rq * sh)
                parts.append(("r", [name if j == 0 else None, reason, f"{a / whole * 100:.2f}", _c(a * secs), _c(a, 2), _c(b * secs), _c(b, 2)]))
        out.append(_xtbl("This table displays the top IO reasons by requests per cell", title, parts))

    # 셀 CPU — 높은 순
    cpu = {c: (86.4 if hot and c == HOT_CELL else 5.5 + 14 * batch + uio * 0.4) * rng.uniform(0.94, 1.06) for c in CELLS}
    out.append(_xtbl("This table displays the top cells by CPU", "Exadata OS CPU Statistics - Top Cells", [
        ("h", ["Cell Name", ("% CPU", 2), ("% User", 2), ("% Sys", 2)]),
        *(("r", [_H(f'<a name="OS_CPU_CELL_TOP_{c}"/>\n{c}'), (f"{v:.2f}", 2), (f"{v * 0.81:.2f}", 2), (f"{v * 0.19:.2f}", 2)])
          for c, v in sorted(cpu.items(), key=lambda kv: -kv[1]))]))

    # 셀을 같이 쓰는 DB — 이 DB(*) · DEVDB · ASM · OTHER. 앞 표 = 셀 이름 없는 요청 순(읽는 것), 뒤 표 = 셀마다
    dbs = [(_H(f'<a href="#CELL_TOPDB_REQ_DETAIL-{DB}">{DB}(*)</a>'), DBID, tot("read_reqs") + 420 + 110 * uio, tot("read_bytes") / MB + 9, f_sr),
           (OTHER_DB[0], OTHER_DB[1], 160 + 40 * rng.random(), other / MB + 2.5, 0.97), ("ASM", "0", 22.0, 1.1, 0.35), ("OTHER", "0", 5.0, 0.2, 0.5)]
    all_rq = sum(d[2] for d in dbs)

    def db_cells(rq: float, mbs_: float, fl: float, pct: float) -> list:
        return [f"{pct:.2f}", _c(rq * secs), _c(rq, 2), _c(rq * secs * fl), _c(rq * secs * (1 - fl)), _c(mbs_ * secs, 2), _c(mbs_, 2), _c(mbs_ * secs * fl * 0.8, 2),
                _c(mbs_ * secs * (1 - fl * 0.8), 2)]
    out.append(_xtbl("This table displays the top databases by IOPs", "Top Databases by IO Requests", [
        ("h", [None, None, ("IO Requests", 5), ("IO Throughput (MB)", 4)]),
        ("h", ["DB Name", "DBID", "%Captured", "Total Requests", "per Sec", "Flash", "Disk", "Total MB", "per Sec", "Flash", "Disk"]),
        *(("r", [name, dbid, *db_cells(rq, mbs_, fl, rq / all_rq * 100)]) for name, dbid, rq, mbs_, fl in dbs)]))
    per_cell: list[tuple[str, list]] = [("h", [None, None, None, ("IO Requests", 5), ("IO Throughput (MB)", 4)]),
                                        ("h", ["Cell Name", "DB Name", "DBID", "%Cell", "Total Requests", "per Sec", "Flash", "Disk", "Total MB", "per Sec", "Flash", "Disk"])]
    for c, sh in zip(CELLS, share, strict=True):
        for j, (name, dbid, rq, mbs_, fl) in enumerate(dbs):
            per_cell.append(("r", [c if j == 0 else None, name, dbid, *db_cells(rq * sh, mbs_ * sh, fl, rq / all_rq * 100)]))
    out.append(_xtbl("This table displays the top databases by IOPs", "Top Databases by IO Requests per Cell", per_cell))

    # 이상치 — 셀 CPU. 'All' 줄은 정상 범위, 이름이 찍힌 줄이 이상치(그 줄의 모양은 실제 리포트로 확인하지 못한 것 — 지어냈다)
    mean = sum(cpu.values()) / 3
    orows = [("r", ["All", "3", (f"{mean:.2f}", 2), "1.10", f"{mean * 0.7:.2f} - {mean * 1.3:.2f}", (f"{mean * 0.81:.2f}", 2), "0.90",
                    f"{mean * 0.55:.2f} - {mean * 1.05:.2f}", (f"{mean * 0.19:.2f}", 2), "0.30", f"{mean * 0.1:.2f} - {mean * 0.3:.2f}"])]
    if hot:
        v = cpu[HOT_CELL]
        orows.append(("r", [HOT_CELL, "1", (f"{v:.2f}", 2), None, None, (f"{v * 0.81:.2f}", 2), None, None, (f"{v * 0.19:.2f}", 2), None, None]))
    out.append(_xtbl("This table displays cell outliers of cell cpu statistics", "Exadata OS CPU Statistics - Outlier Cells", [
        ("h", [None, None, ("% CPU Usage", 4), ("% User CPU", 4), ("% System CPU", 4)]),
        ("h", ["Cell Name", "# Cells", ("Mean", 2), "Std Dev", "Normal Range", ("Mean", 2), "Std Dev", "Normal Range", ("Mean", 2), "Std Dev", "Normal Range"]), *orows]))
    return "".join(out)


def _report(inst: int, h: int, rate: dict[str, float], rng: random.Random, cell_html: str = "", *, start: datetime = START, snap0: int = 1001,
            events: list = EVENTS, sqls: list = SQLS, params: list = PARAMS, base_aas: float | None = None,
            sql_extra: dict[str, tuple[float, float]] | None = None, sql_per: dict[str, float] | None = None,
            bg: dict[str, float] | None = None) -> tuple[str, str]:
    """리포트 한 장. 뒤의 이름 붙은 값은 급한 AWR 표본(build_urgent_reports)이 쓴다 — 하루치 표본은 기본값 그대로(같은 씨앗이면 같은 바이트).
    base_aas = 업무량(트랜잭션 · 호출 수를 정하는 평균 활성 세션 — 사고로 는 시간은 빼고), sql_extra = {SQL ID: (더 든 평균 활성 세션, %CPU)},
    sql_per = {SQL ID: 건당 초} — 실행 횟수를 구간끼리 견줄 SQL 의 건당을 고정한다(난수는 그대로 꺼내 다른 값이 바뀌지 않게),
    bg = {wait class: 평균 활성 세션} — 백그라운드 프로세스의 대기. 전체 표(Wait Classes by Total Wait Time)에만 더한다 — DB Time 에도
    포그라운드 표(Foreground Wait Class)에도 들지 않는다(실제 리포트에서 전체 표의 합이 DB Time 을 넘는 까닭). 주지 않으면 트랜잭션 수를
    따라가는 값(로그 · DB 쓰기는 일한 만큼 는다) — 2026-12-05 까지 하루치 표본은 두 표가 같은 숫자였다."""
    name, host = INSTS[inst]
    begin = start + timedelta(hours=h)
    end = begin + timedelta(hours=1, seconds=rng.randint(-8, 8))
    el_s = (end - begin).total_seconds()
    snap = snap0 + h
    aas = sum(rate.values())
    cpu = rate["DB CPU"]
    dbt_s = aas * el_s
    day_w = max(0.05, ((aas if base_aas is None else base_aas) - 0.6) / 9.0)
    batch_w = 1.0 if 1 <= h <= 3 else 0.0
    tx = 40 + 900 * day_w + 20 * batch_w
    if bg is None:
        bg = {"System I/O": 0.04 + 0.0004 * tx + 0.15 * batch_w, "Other": 0.02}      # 난수를 쓰지 않는다 — 다른 값이 그대로
    fmt = "%d-%b-%y %H:%M:%S"
    busy = min(97.0, (cpu * 1.25 + 0.5) / CORES * 100 + 4)

    p = [f"<html lang=\"en\"><head><title>AWR Report for DB: {DB}, Inst: {name}, Snaps: {snap}-{snap + 1}</title></head><body class=\"awr\">",
         "<h1 class=\"awr\">WORKLOAD REPOSITORY report for</h1>\n<!-- 합성 표본: 지어낸 숫자다. app/perf_awr_sample.py -->"]
    p.append(_tbl("This table displays database instance information", ["DB Name", "DB Id", "Unique Name", "Role", "Edition", "Release", "RAC", "CDB"],
                  [[DB, DBID, DB, "PRIMARY", "EE", "19.0.0.0.0", "YES", "NO"]]))
    p.append(_tbl("This table displays database instance information", ["Instance", "Inst Num", "Startup Time", "User Name", "System Data Visible"],
                  [[name, inst, "01-Oct-26 02:00", "SYS", "YES"]]))
    p.append(_tbl("This table displays host information", ["Host Name", "Platform", "CPUs", "Cores", "Sockets", "Memory (GB)"],
                  [[host, "Linux x86 64-bit", CORES * 2, CORES, 2, _c(MEM_GB, 2)]]))
    sess = int(300 + 900 * day_w)
    p.append(_tbl("This table displays snapshot information", ["", "Snap Id", "Snap Time", "Sessions", "Cursors/Session", "Instances"], [
        ["Begin Snap:", snap, begin.strftime(fmt), sess - 20, "18.4", 2], ["End Snap:", snap + 1, end.strftime(fmt), sess, "18.6", 2],
        ["Elapsed:", "", f"{el_s / 60:.2f} (mins)", "", "", ""], ["DB Time:", "", f"{dbt_s / 60:.2f} (mins)", "", "", ""]]))

    lp = [("DB Time(s):", aas, 1), ("DB CPU(s):", cpu, 1), ("Background CPU(s):", 0.2 + 0.02 * aas, 1), ("Redo size (bytes):", tx * 5200, 1),
          ("Logical read (blocks):", 42000 * aas, 1), ("Block changes:", tx * 14, 1), ("Physical read (blocks):", 5200 * rate["User I/O"] + 300, 1),
          ("Physical write (blocks):", tx * 2.1, 1), ("Read IO requests:", 2400 * rate["User I/O"] + 150, 1), ("Write IO requests:", tx * 1.3, 1),
          ("Read IO (MB):", 41 * rate["User I/O"] + 2, 1), ("Write IO (MB):", tx * 0.016, 1), ("Global Cache blocks received:", 3800 * rate["Cluster"], 1),
          ("Global Cache blocks served:", 3600 * rate["Cluster"], 1), ("User calls:", tx * 9, 1), ("Parses (SQL):", tx * 2.2, 1), ("Hard parses (SQL):", 1.5 + 6 * day_w, 1),
          ("Logons:", 1.0 + 3 * day_w, 2), ("Executes (SQL):", tx * 18, 1), ("Rollbacks:", tx * 0.01, 1), ("Transactions:", tx, 1)]
    p.append(_tbl("This table displays load profile", ["", "Per Second", "Per Transaction", "Per Exec", "Per Call"],
                  [[k, _c(v, nd), _c(v / tx, 2), "0.00", "0.00"] for k, v, nd in lp], "Load Profile"))

    ev_rows = []
    for ev, cls, share, ms in events:
        t = rate[cls] * share * el_s
        ms = ms * rng.uniform(0.9, 1.15) * (1.6 if cls == "User I/O" and batch_w else 1.0)
        ev_rows.append((ev, cls, t / (ms / 1000), t, ms, t / dbt_s * 100))
    if (inst, h) == NO_SCAN:      # 스마트 스캔이 돌지 않은 리포트 — 그 큰 읽기는 direct path read 로 기다렸다(난수를 다 쓴 뒤에 바꿔 다른 리포트의 값은 그대로)
        sm = next(r for r in ev_rows if r[0] == "cell smart table scan")
        ev_rows = [(e, c, w + sm[2], t + sm[3], (t + sm[3]) / (w + sm[2]) * 1000, pct + sm[5]) if e == "direct path read" else (e, c, w, t, ms, pct)
                   for e, c, w, t, ms, pct in ev_rows if e != "cell smart table scan"]
    ev_rows.sort(key=lambda r: -r[3])
    top = [["DB CPU", "", _c(cpu * el_s, 1), "", f"{cpu / aas * 100:.1f}", ""]] + [[e, _c(w), _c(t, 1), _wait(ms), f"{pct:.1f}", c] for e, c, w, t, ms, pct in ev_rows[:9]]
    p.append(_tbl("This table displays top 10 wait events by total wait time", ["Event", "Waits", "Total Wait Time (sec)", "Avg Wait", "% DB time", "Wait Class"], top,
                  "Top 10 Foreground Events by Total Wait Time"))
    wc = sorted(((c, rate[c] + bg.get(c, 0.0)) for c in CLASSES), key=lambda x: -x[1])
    p.append(_tbl("This table displays wait class statistics ordered by total wait time",
                  ["Wait Class", "Waits", "Total Wait Time (sec)", "Avg Wait Time", "% DB time", "Avg Active Sessions"],
                  [[c, "" if c == "DB CPU" else _c(v * el_s * 900), _c(v * el_s), "" if c == "DB CPU" else "1.10ms", f"{v / aas * 100:.1f}", f"{v:.1f}"] for c, v in wc],
                  "Wait Classes by Total Wait Time"))
    fg_wc = sorted(((c, rate[c]) for c in CLASSES), key=lambda x: -x[1])
    p.append(_tbl("This table displays foreground wait class statistics", ["Wait Class", "Waits", "%Time -outs", "Total Wait Time (s)", "Avg wait", "%DB time"],
                  [[c, "" if c == "DB CPU" else _c(v * el_s * 900), "" if c == "DB CPU" else "0", _c(v * el_s), "" if c == "DB CPU" else "1.10ms", f"{v / aas * 100:.1f}"]
                   for c, v in fg_wc], "Foreground Wait Class"))
    p.append(_tbl("This table displays system load statistics", ["CPUs", "Cores", "Sockets", "Load Average Begin", "Load Average End", "%User", "%System", "%WIO", "%Idle"],
                  [[CORES * 2, CORES, 2, f"{cpu * 1.1 + 0.4:.2f}", f"{cpu * 1.2 + 0.5:.2f}", f"{busy * 0.82:.1f}", f"{busy * 0.18:.1f}", f"{0.1 + 1.5 * batch_w:.1f}", f"{100 - busy:.1f}"]], "Host CPU"))
    p.append(_tbl("This table displays CPU usage and wait statistics", ["%Total CPU", "%Busy CPU", "%DB time waiting for CPU (Resource Manager)"],
                  [[f"{cpu / (CORES * 2) * 100:.1f}", f"{min(99.0, cpu / (CORES * 2) * 100 / busy * 100):.1f}", "0.0"]], "Instance CPU"))
    rd, wr = 2400 * rate["User I/O"] + 150, tx * 1.3
    p.append(_tbl("This table displays IO profile", ["", "Read+Write Per Second", "Read per Second", "Write Per Second"], [
        ["Total Requests:", _c(rd + wr, 1), _c(rd, 1), _c(wr, 1)], ["Database Requests:", _c(rd * 0.95 + wr * 0.4, 1), _c(rd * 0.95, 1), _c(wr * 0.4, 1)],
        ["Optimized Requests:", _c(rd * 0.6, 1), _c(rd * 0.55, 1), _c(rd * 0.05, 1)], ["Total (MB):", _c(rd * 0.017 + wr * 0.012, 1), _c(rd * 0.017, 1), _c(wr * 0.012, 1)]], "IO Profile"))
    pga = 9000 + 16000 * day_w + 6000 * batch_w
    p.append(_tbl("This table displays memory statistics", ["", "Begin", "End"], [
        ["Host Mem (MB):", _c(MEM_GB * 1024, 1), _c(MEM_GB * 1024, 1)], ["SGA use (MB):", _c(131072, 1), _c(131072, 1)], ["PGA use (MB):", _c(pga * 0.97, 1), _c(pga, 1)],
        ["% Host Mem used for SGA+PGA:", f"{(131072 + pga * 0.97) / (MEM_GB * 1024) * 100:.2f}", f"{(131072 + pga) / (MEM_GB * 1024) * 100:.2f}"]], "Memory Statistics"))
    tm = [("DB CPU", cpu / aas * 100), ("sql execute elapsed time", 93.0 - 2 * batch_w), ("PL/SQL execution elapsed time", 6.0 + 20 * batch_w),
          ("parse time elapsed", 1.2 + 1.5 * day_w), ("hard parse elapsed time", 0.6 + 0.9 * day_w), ("connection management call elapsed time", 0.8)]
    p.append(_tbl("This table displays different time model statistics. For each statistic, time and % of DB time are displayed",
                  ["Statistic Name", "Time (s)", "% of DB Time", "% of Total CPU Time"], [[k, _c(dbt_s * v / 100, 2), f"{v:.2f}", ""] for k, v in tm], "Time Model Statistics"))
    p.append(_tbl("This table displays Foreground Wait Events and their wait statistics", ["Event", "Waits", "%Time -outs", "Total Wait Time (s)", "Avg wait", "Waits /txn", "% DB time"],
                  [[e, _c(w), "", _c(t), _wait(ms), f"{w / (tx * el_s):.2f}", f"{pct:.2f}"] for e, _c2, w, t, ms, pct in ev_rows], "Foreground Wait Events"))

    sq = []
    for sid, mod, text, dw, bw, cpu_pct in sqls:
        el = (dw * day_w + bw * batch_w) * el_s * 0.11 * rng.uniform(0.85, 1.15) * (1.0 if inst == 1 else 0.3)
        if el < 5:
            continue          # 상위 목록에 못 든 구간 — 실제 리포트에서도 그 자리는 비어 있다
        per = 0.004 * (1 + 2 * rng.random()) if mod.startswith("JDBC") else el
        if sql_per and sid in sql_per:
            per = sql_per[sid]
        execs = max(1, round(el / per))
        if sql_extra and sid in sql_extra:      # 실행 횟수는 그대로인데 시간이 더 든다 — 실행계획이 바뀐 SQL
            add, cpu_pct = sql_extra[sid]
            el += add * el_s
        sq.append((sid, mod, text, el, execs, cpu_pct * rng.uniform(0.96, 1.0)))
    sq.sort(key=lambda r: -r[3])
    p.append(_tbl("This table displays top SQL by elapsed time", ["Elapsed Time (s)", "Executions", "Elapsed Time per Exec (s)", "%Total", "%CPU", "%IO", "SQL Id", "SQL Module", "SQL Text"],
                  [[_c(el, 2), _c(ex), _c(el / ex, 2), f"{el / dbt_s * 100:.2f}", f"{cp:.2f}", f"{max(0.0, 96 - cp):.2f}", sid, mod, text[:40]] for sid, mod, text, el, ex, cp in sq],
                  "SQL ordered by Elapsed Time"))
    bycpu = sorted(sq, key=lambda r: -(r[3] * r[5]))
    p.append(_tbl("This table displays top SQL by CPU time", ["CPU Time (s)", "Executions", "CPU per Exec (s)", "%Total", "Elapsed Time (s)", "%CPU", "%IO", "SQL Id", "SQL Module", "SQL Text"],
                  [[_c(el * cp / 100, 2), _c(ex), _c(el * cp / 100 / ex, 2), f"{el * cp / 100 / (cpu * el_s) * 100:.2f}", _c(el, 2), f"{cp:.2f}", f"{max(0.0, 96 - cp):.2f}", sid, mod, text[:40]]
                   for sid, mod, text, el, ex, cp in bycpu], "SQL ordered by CPU Time"))

    # Exadata — DB 쪽 cell 통계(인스턴스마다)와 오프로드 대상 Top SQL. 통계 이름은 Oracle 의 것, 값은 _exa_db
    x = _exa_db(inst, h, rate)
    stats = [(name, x[k]) for k, name in _X_STATS]
    stats += [("CPU used by this session", cpu * 100), ("cell blocks processed by cache layer", x["eligible"] / 8192 * 0.9 * x["scan"]),
              ("cell scans", (0.4 + 2.5 * batch_w) * x["scan"]), ("execute count", tx * 18), ("physical read total bytes optimized", x["read_bytes"] * 0.6),
              ("redo size", tx * 5200), ("session logical reads", 42000 * aas), ("user calls", tx * 9), ("user commits", tx)]
    rows = []
    for name, v in sorted(stats, key=lambda kv: kv[0].lower()):
        total, per_s = (v, v / el_s) if any(name == n for k, n in _X_STATS if k in _COUNTS) else (v * el_s, v)
        rows.append([name, _c(total), _c(per_s, 2), _c(per_s / tx, 2)])
    p.append(_tbl("This table displays Instance activity statistics. For each instance, activity total, activity per second, and activity per transaction are displayed",
                  ["Statistic", "Total", "per Second", "per Trans"], rows, "Instance Activity Stats"))
    # 로그 전환 — 온라인 리두 로그 4GB(지어낸 값)를 리두 양만큼 넘긴 횟수. 낮 피크 · 새벽 배치에는 시간당 3회를 넘는다(난수를 쓰지 않는다)
    sw = round(tx * 5200 * el_s / (4 * 1024 ** 3) + 1.2 * batch_w)
    p.append(_tbl("This table displays thread activity stats in the instance. For each activity , total number of activity and activity per hour are displayed",
                  ["Statistic", "Total", "per Hour"], [["log switches (derived)", _c(sw), f"{sw / (el_s / 3600):.2f}"]], "Instance Activity Stats - Thread Activity"))
    sql_of = {q[0]: q for q in sqls}
    off = []
    for sid, f, execs in ((("5h3x0j8w6m1dq", 0.55, 1), ("9c1t6v4p2r0ks", 0.3, 1)) if batch_w else (("1b7g4s9e2u6zn", 0.5, int(tx * el_s * 0.02)), ("8d5a2k7c3v9fy", 0.25, 3))):
        e = x["eligible"] * el_s * f / GB
        ret = x["returned"] / x["eligible"] if x["scan"] else 1.02          # 돌지 않았으면 대상을 다 보냈다
        unc = x["uncompressed"] / x["eligible"] if x["scan"] else 0.0
        if e >= 0.5:
            off.append([f"{e:,.2f}", f"{e * ret:,.2f}", f"{e * unc:,.2f}", f"{ret * 100:.2f}", _c(max(1, execs)), f"{(1 - ret) * 100:.2f}", f"{f * 100:.2f}",
                        sid, sql_of[sid][1], sql_of[sid][2][:40]])
    p.append(_tbl("This table displays top SQL by Offload Eligible Bytes",
                  ["Offload Elig (GB)", "Inter connect(GB)", "Uncompress (GB)", "%Ret SS", "Executions", "%Cell Eff", "%Total", "SQL Id", "SQL Module", "SQL Text"],
                  off, "SQL ordered by Offload Eligible Bytes"))
    p.append(_tbl("This table displays name and value of the modified initialization parameters", ["Parameter Name", "Begin value", "End value (if different)"],
                  [[k, v, ""] for k, v in params], "init.ora Parameters"))
    if cell_html:
        p.append('<h2 class="awr">Exadata Configuration and Statistics</h2>\n' + cell_html)
    p.append("</body></html>\n")
    fname = f"awrrpt_{begin:%Y%m%d_%H%M}-{end:%Y%m%d_%H%M}_INST_{inst}_{snap}-{snap + 1}.html"
    return fname, "\n".join(p)


def build_sample_reports(seed: int = 26) -> list[tuple[str, str]]:
    """(파일 이름, HTML) 목록 — 47장."""
    rates = _rates(seed)
    rng = random.Random(seed + 1)
    cells = {h: _exa_cell(h, rates, seed) for h in range(HOURS)}       # 셀 쪽 표는 시간마다 하나 — 두 인스턴스의 리포트에 같은 것
    return [_report(inst, h, rates[inst, h], rng, cells[h]) for h in range(HOURS) for inst in INSTS if (inst, h) not in MISSING]


# ── 급한 AWR 분석 표본 (2026-12-05) ─────────────────────────────────────
# 이야기(지어낸 것): 11/24(화) 오전부터 주문 조회 화면이 느려졌다. 같은 요일 지난주(11/17) 같은 시각과 견준다 — 받을 때 문제 구간 ·
# 정상 구간을 폴더로 나눠 받았다(0.수집-가이드의 안내 그대로). 문제 구간에서 바뀐 것: 주문 조회 SQL(7k2m9qz1x4c8a)의 실행 횟수는
# 그대로인데 한 번에 드는 시간이 길어졌다 — 인덱스 대신 전체를 읽어 cell multiblock physical read 가 새로 보이고 User I/O 가 는다.
# 그 사이 optimizer_index_cost_adj 가 바뀌었고, 월간 매출을 보는 임시 조회가 하나 새로 돈다. 읽는 쪽: app/perf_awrcmp.py(두 구간 비교).
URGENT_PERIODS = (           # (폴더, 그날 0시, 첫 스냅샷 번호 — 한 주 뒤면 168개 뒤) — 시간은 URGENT_HOURS
    ("정상구간_1117", datetime(2026, 11, 17, 0, 0, 9), 3001, False),
    ("문제구간_1124", datetime(2026, 11, 24, 0, 0, 14), 3001 + 7 * 24, True),
)
URGENT_HOURS = (10, 11)
URGENT_SQL = "7k2m9qz1x4c8a"
URGENT_NEW_SQL = ("2v6c9w1k8d4mz", "SQL Developer", "SELECT /* 월간 매출 확인 */ s.region, SUM(s.amt) FROM sales s WHERE s.sale_dt >= :1", 1.2, 0.0, 22)
URGENT_PARAM = ("optimizer_index_cost_adj", "400")
URGENT_BG = {"System I/O": 0.35, "Other": 0.08}      # 백그라운드(로그 · DB 쓰기)의 대기 — 전체 wait class 표에만. 두 구간 비교는 포그라운드 표를 써야 DB Time 과 맞는다
URGENT_EVENTS = [            # 문제 구간 — User I/O 의 몫이 전체 읽기 쪽으로 옮겨 간다
    ("cell single block physical read", "User I/O", 0.18, 0.24), ("cell multiblock physical read", "User I/O", 0.70, 1.35),
    ("cell smart table scan", "User I/O", 0.08, 0.95), ("direct path read", "User I/O", 0.04, 0.62),
] + [e for e in EVENTS if e[1] != "User I/O"]


def _day_rate(day: float, j) -> dict[str, float]:
    """낮 시간의 wait class 별 평균 활성 세션 — _rates 와 같은 식(배치 없음)."""
    return {"DB CPU": 0.78 * day * j(), "User I/O": 0.07 * day * j(), "System I/O": 0.05 * j(), "Commit": 0.04 * day * j(),
            "Cluster": 0.05 * day * j(), "Application": 0.01 * day * j(), "Concurrency": 0.02 * day * j(), "Network": 0.005 * day * j(),
            "Other": 0.01 * j(), "Administrative": 0.0, "Configuration": 0.0, "Queueing": 0.0}


def build_urgent_reports(seed: int = 27) -> list[tuple[str, str]]:
    """(폴더/파일 이름, HTML) 목록 — 정상 구간 4장 · 문제 구간 4장(인스턴스 2개 × 1시간 구간 2개)."""
    rng = random.Random(seed)

    def j():
        return rng.uniform(0.95, 1.05)
    out = []
    for folder, start, snap0, bad in URGENT_PERIODS:
        rates: dict[tuple[int, int], dict[str, float]] = {}
        base: dict[tuple[int, int], float] = {}
        for inst in INSTS:
            for h in URGENT_HOURS:
                r = _day_rate((0.6 + 9.0 * math.exp(-((h - 13.5) ** 2) / 14)) * (1.0 if inst == 1 else 0.3), j)
                base[inst, h] = sum(r.values())
                if bad:                                   # 그 SQL 하나가 더 쓰는 시간 — 대부분 I/O, 조금 CPU
                    r["User I/O"] += (3.2 if inst == 1 else 0.9) * j()
                    r["DB CPU"] += (0.7 if inst == 1 else 0.2) * j()
                rates[inst, h] = r
        cells = {h: _exa_cell(h, rates, seed) for h in URGENT_HOURS}
        for h in URGENT_HOURS:
            for inst in INSTS:
                kw: dict = {"start": start, "snap0": snap0, "sql_per": {URGENT_SQL: 0.006}, "bg": URGENT_BG}
                if bad:
                    kw.update(events=URGENT_EVENTS, sqls=SQLS + [URGENT_NEW_SQL], params=PARAMS + [URGENT_PARAM], base_aas=base[inst, h],
                              sql_extra={URGENT_SQL: (sum(rates[inst, h].values()) - base[inst, h], 31.0)})
                fname, html = _report(inst, h, rates[inst, h], rng, cells[h], **kw)
                out.append((f"{folder}/{fname}", html))
    return out


def build_sample_awr_zip(seed: int = 26) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, html in build_sample_reports(seed):
            zf.writestr(zipfile.ZipInfo(f"awr/{name}", date_time=(2026, 1, 1, 0, 0, 0)), html, zipfile.ZIP_DEFLATED)      # 시각 고정 — 같은 씨앗이면 바이트까지 같게
    return buf.getvalue()
