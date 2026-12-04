"""⑥ DB성능관리 — **합성** sar.sh 로그 (2026-12-04).

지어낸 Exadata(RoCE · PMEM) — DB 서버 demodb01 · 02, 스토리지 서버 democel01~03 — 의 사흘치(2026-11-08 일 ~ 11-10 화, 1분 간격, 하루 한 파일).
자료 올리기가 꺼진 서버 · 테스트 · 캡처용. 실제 로그의 **모양**만 흉내 낸다: 블록마다의 스탬프 줄 · 칸 제목 · 글자 자리가 맞춰진 머리줄 두 줄 ·
`|` 로 나뉜 값 · 높은 값에 입힌 ANSI 색 · 셀을 모은 합계(TOT) 줄. 숫자는 전부 지어낸 것이고 seed 가 같으면 같은 로그가 나온다. 읽는 쪽은 app/perf_sar.py.

이야기(AWR 표본 app/perf_awr_sample.py 와 같다): 평일 낮(13~14시)에 OLTP 부하가 1번 노드에 몰린다. 새벽 1~4시에는 배치가 셀에서 스캔한다
(Flash · Disk 읽기, 셀 CPU). 일요일(11-08)은 낮 부하가 적다. 11-09 10:00~10:40 에는 수집이 끊겼고, 11-09 03:10 무렵 democel03 의 값이
몇 분 동안 모두 0 으로 찍혔다(그 셀에 ssh 가 실패한 순간 — 읽는 쪽은 이것을 빼고 「걸러 낸 것」 에 적는다).
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta

DB_NODES = ("demodb01", "demodb02")
CELLS = ("democel01", "democel02", "democel03")
CELL_FACTOR = (1.0, 0.94, 1.07)            # 셀마다 조금씩 다르게
START = datetime(2026, 11, 8, 0, 0, 5)
DAYS = 3
INTERVAL = 60
VERSION = "2.2.8"
GAP = (datetime(2026, 11, 9, 10, 0), datetime(2026, 11, 9, 10, 40))
FAILED = ("democel03", datetime(2026, 11, 9, 3, 10), datetime(2026, 11, 9, 3, 22))
CORES = 12
RED, OFF = "\x1b[1;31m", "\x1b[0m"
_DOW = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")         # `date` 의 LANG=C 출력 — 실행 환경의 로캘을 타지 않게 직접
_MON = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# 칸마다 (윗 머리줄 제목, [아랫 머리줄 묶음]) — 제목 하나가 묶음 여럿을 덮기도 한다. 글자 자리를 맞춰 찍는다(읽는 쪽이 자리로 제목을 찾는다)
_DB_HEAD = [("CPU Usage (%)", ["  user   sys  wait  idle runq"]), ("Memory(%)", ["  used  real  swap"]),
            ("Ethernet MB/sec & packet cnt", ["   rv size&packet", "   tr size&packt"]),
            ("ROCE(TCP:MB, RDS:MB, Total:MB)", [" tcp_rv tcp_tr  rds_rv  rds_tr  tot_rv  tot_tr"])]
_CELL_HEAD = [("Total", ["     Sum"]), ("Disk I/O (MB)", ["    Read   Write  Avg%  Max%     tps svctm"]),
              ("Flash I/O (MB)", ["    Read   Write  Avg%  Max%     tps svctm"]), ("CPU", ["   pct"]),
              ("ROCE(MByte)", [" receive transfer"]), ("PMEM Usage (MB)", ["    Read   Write ReadMis"])]


def _head(p1: str, p2: str, groups: list[tuple[str, list[str]]]) -> tuple[str, str]:
    tops, lows = [], []
    for title, subs in groups:
        w = sum(len(x) for x in subs) + len(subs) - 1
        tops.append(title.center(w))
        lows.append("|".join(subs))
    return p1 + "|".join(tops), p2 + "|".join(lows)


DB_H1, DB_H2 = _head("* Node   :", "* Node   :", _DB_HEAD)
CELL_H1, CELL_H2 = _head("* Node   :", "* MB/s   :", _CELL_HEAD)
RULE = "=" * 10


def _levels(t: datetime) -> tuple[float, float, float]:
    """(1번 노드 낮 부하, 2번 노드 낮 부하, 배치) — 0~1. AWR 표본의 평균 활성 세션 곡선과 같은 모양."""
    h = t.hour + t.minute / 60
    week = 0.35 if t.weekday() >= 5 else 1.0
    curve = math.exp(-((h - 13.5) ** 2) / 14) * week
    batch = 1.0 if 1 <= h < 4 else 0.0
    return curve, curve * 0.28, batch


def _db_line(name: str, day: float, batch: float, node: int, rng: random.Random, io_rx: float, io_tx: float) -> str:
    aas = 0.78 * (0.6 + 9.0 * day) + 0.9 * batch * (1.0 if node == 0 else 0.4)
    busy = min(97.0, (aas * 1.25 + 0.5) / CORES * 100 + 4) * rng.uniform(0.92, 1.08)
    wait = 0.6 + 5.5 * batch * (1.0 if node == 0 else 0.5) + rng.uniform(0, 0.5)
    sys_ = busy * rng.uniform(0.12, 0.16)
    usr = max(0.5, busy - sys_ - wait)
    idle = max(0.0, 100 - usr - sys_ - wait)
    runq = max(0, int(busy / 100 * 26 * rng.uniform(0.7, 1.3)))
    umem = min(98.5, 93.5 + 3 * day + rng.uniform(-0.3, 0.3))
    rmem = 47 + 16 * day + 4 * batch + rng.uniform(-0.8, 0.8)
    swap = 0.2 if node == 0 and day > 0.85 else 0.0
    erv, etr = 1.5 + 9 * day + rng.uniform(0, 0.6), 2.5 + 14 * day + rng.uniform(0, 0.8)
    trv, ttr = rng.uniform(0.1, 0.5), rng.uniform(0.1, 0.5)
    rrv, rtr = 4 + 55 * day * rng.uniform(0.9, 1.1), 4 + 50 * day * rng.uniform(0.9, 1.1)
    share = 0.7 if node == 0 else 0.3
    u = f"{usr:6.1f}"
    if usr > 60:
        u = f"{RED}{u}{OFF}"
    return (f"{name}:{u}{sys_:6.1f}{wait:6.1f}{idle:6.1f}{runq:5d}|{umem:6.1f}{rmem:6.1f}{swap:6.1f}|"
            f"{erv:9.1f}{int(erv * 750):9d}|{etr:7.1f}{int(etr * 620):9d}|"
            f"{trv:7.1f}{ttr:7.1f}{rrv:8.1f}{rtr:8.1f}{trv + rrv + io_tx * share:8.1f}{ttr + rtr + io_rx * share:8.1f}")


def _cell_vals(day: float, batch: float, f: float, rng: random.Random) -> list[float]:
    """셀 하나의 값 — 열 순서는 _CELL_HEAD 와 같다(Sum · Disk 6 · Flash 6 · CPU · 받은 · 보낸 · PMEM 3)."""
    def j(x):
        return x * f * rng.uniform(0.9, 1.1)
    fr, fw = j(120 + 650 * day + 2600 * batch), j(40 + 110 * day + 260 * batch)
    dr, dw = j(4 + 14 * day + 480 * batch), j(15 + 35 * day + 60 * batch)
    favg = 1.5 + 7 * day + 28 * batch + rng.uniform(0, 1)
    davg = 1.5 + 6 * day + 45 * batch + rng.uniform(0, 1.5)
    pr, pw, pm = j(60 + 260 * day), j(8 + 30 * day), j(3 + 15 * day)
    return [dr + dw + fr + fw,
            dr, dw, davg, min(100.0, davg * rng.uniform(1.4, 1.8)), int(j(90 + 300 * day + 2400 * batch)), 1.2 + 0.8 * day + 3.5 * batch + rng.uniform(0, 0.3),
            fr, fw, favg, min(100.0, favg * rng.uniform(1.6, 2.0)), int(j(4000 + 52000 * day + 26000 * batch)), 0.02 + 0.02 * day + 0.03 * batch + rng.uniform(0, 0.005),
            3 + 9 * day + 32 * batch + rng.uniform(0, 2),
            fw + dw * 0.3, (fr + dr) * (1 - 0.8 * batch) + pr,
            pr, pw, pm]


_SUM = {0, 1, 2, 5, 7, 8, 11, 14, 15, 16, 17, 18}      # 합계 줄에서 더하는 열(처리량 · IOPS · 네트워크 · PMEM). 나머지(사용률 · 서비스 시간 · CPU)는 평균


def _cell_line(name: str, v: list[float]) -> str:
    cpu = f"{v[13]:6.1f}"
    if v[13] > 30:
        cpu = f"{RED}{cpu}{OFF}"
    return (f"{name}:{v[0]:8.1f}|{v[1]:8.1f}{v[2]:8.1f}{v[3]:6.1f}{v[4]:6.1f}{int(v[5]):8d}{v[6]:6.2f}|"
            f"{v[7]:8.1f}{v[8]:8.1f}{v[9]:6.1f}{v[10]:6.1f}{int(v[11]):8d}{v[12]:6.2f}|{cpu}|{v[14]:8.1f}{v[15]:9.1f}|{v[16]:8.1f}{v[17]:8.1f}{v[18]:8.1f}")


def _block(t: datetime, rng: random.Random) -> str:
    d1, d2, batch = _levels(t)
    io_day = min(1.0, d1 + d2)
    cells = []
    for name, f in zip(CELLS, CELL_FACTOR, strict=True):
        if name == FAILED[0] and FAILED[1] <= t < FAILED[2]:
            cells.append((name, [0.0] * 19))
        else:
            cells.append((name, _cell_vals(io_day, batch, f, rng)))
    tot = [sum(v[i] for _, v in cells) if i in _SUM else sum(v[i] for _, v in cells) / len(cells) for i in range(19)]
    dur = rng.uniform(4.6, 6.4)
    start = t - timedelta(seconds=dur)
    lines = [f"* {_DOW[t.weekday()]} {_MON[t.month - 1]} {t.day:2d} {t:%H:%M:%S} KST {t.year} 0 (Max:0, interval:{INTERVAL} sec) Start : {start:%H:%M:%S} ( {dur:.1f} sec) version : {VERSION}",
             f"{RULE} DBMS Server {'=' * 60}", DB_H1, DB_H2]
    lines += [_db_line(n, (d1, d2)[i], batch, i, rng, tot[14], tot[15]) for i, n in enumerate(DB_NODES)]
    lines += [f"{RULE} Cell Disk Server {'=' * 55}", CELL_H1, CELL_H2]
    lines += [_cell_line(n, v) for n, v in cells]
    lines += [f"{RULE} I/O Disk Total {'=' * 57}", _cell_line("* TOT    ", tot), ""]
    return "\n".join(lines)


def build_sample_sar_logs(seed: int = 26) -> list[tuple[str, bytes]]:
    """(파일 이름, 내용) — 하루 한 파일. 블록 하나가 실제로는 간격보다 조금 더 걸려(명령이 도는 몫) 스탬프가 조금씩 밀린다."""
    rng = random.Random(seed)
    files: dict[str, list[str]] = {}
    t = float(0)
    end = DAYS * 86400
    while t < end:
        at = START + timedelta(seconds=int(t))
        if not GAP[0] <= at < GAP[1]:
            files.setdefault(f"sar_{DB_NODES[0]}_{at:%Y%m%d}.log", []).append(_block(at, rng))
        t += INTERVAL + rng.uniform(0.5, 1.1)
    return [(name, ("\n".join(blocks) + "\n").encode()) for name, blocks in files.items()]
