"""⑥ DB성능관리 — **합성** AWR HTML 리포트 묶음 (2026-12-04).

지어낸 2노드 RAC `DEMODB` 의 하루치(24구간 × 2인스턴스, 한 장이 빠져 있다) — 자료 올리기가 꺼진 서버 · 테스트 · 캡처용.
실제 리포트의 **모양**만 흉내 낸다: 표의 summary 문구, 머리줄, 쉼표 찍힌 숫자, 단위가 붙은 평균 대기('113.78us'), 콜론으로 끝나는 라벨.
숫자는 전부 지어낸 것이고 seed 가 같으면 같은 묶음이 나온다. 읽는 쪽은 app/perf_awrset.py.

이야기: 낮(13~14시)에 OLTP 부하가 몰리고 그 대부분이 1번 노드에 실린다. 새벽 1~3시에는 배치가 I/O 를 쓴다. 15시에 행 잠금 대기가 잠깐 는다.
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


def _report(inst: int, h: int, rate: dict[str, float], rng: random.Random) -> tuple[str, str]:
    name, host = INSTS[inst]
    begin = START + timedelta(hours=h)
    end = begin + timedelta(hours=1, seconds=rng.randint(-8, 8))
    el_s = (end - begin).total_seconds()
    snap = 1001 + h
    aas = sum(rate.values())
    cpu = rate["DB CPU"]
    dbt_s = aas * el_s
    day_w = max(0.05, (aas - 0.6) / 9.0)
    batch_w = 1.0 if 1 <= h <= 3 else 0.0
    tx = 40 + 900 * day_w + 20 * batch_w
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
    for ev, cls, share, ms in EVENTS:
        t = rate[cls] * share * el_s
        ms = ms * rng.uniform(0.9, 1.15) * (1.6 if cls == "User I/O" and batch_w else 1.0)
        ev_rows.append((ev, cls, t / (ms / 1000), t, ms, t / dbt_s * 100))
    ev_rows.sort(key=lambda r: -r[3])
    top = [["DB CPU", "", _c(cpu * el_s, 1), "", f"{cpu / aas * 100:.1f}", ""]] + [[e, _c(w), _c(t, 1), _wait(ms), f"{pct:.1f}", c] for e, c, w, t, ms, pct in ev_rows[:9]]
    p.append(_tbl("This table displays top 10 wait events by total wait time", ["Event", "Waits", "Total Wait Time (sec)", "Avg Wait", "% DB time", "Wait Class"], top,
                  "Top 10 Foreground Events by Total Wait Time"))
    wc = sorted(((c, rate[c]) for c in CLASSES), key=lambda x: -x[1])
    p.append(_tbl("This table displays wait class statistics ordered by total wait time",
                  ["Wait Class", "Waits", "Total Wait Time (sec)", "Avg Wait Time", "% DB time", "Avg Active Sessions"],
                  [[c, "" if c == "DB CPU" else _c(v * el_s * 900), _c(v * el_s), "" if c == "DB CPU" else "1.10ms", f"{v / aas * 100:.1f}", f"{v:.1f}"] for c, v in wc],
                  "Wait Classes by Total Wait Time"))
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
    for sid, mod, text, dw, bw, cpu_pct in SQLS:
        el = (dw * day_w + bw * batch_w) * el_s * 0.11 * rng.uniform(0.85, 1.15) * (1.0 if inst == 1 else 0.3)
        if el < 5:
            continue          # 상위 목록에 못 든 구간 — 실제 리포트에서도 그 자리는 비어 있다
        per = 0.004 * (1 + 2 * rng.random()) if mod.startswith("JDBC") else el
        sq.append((sid, mod, text, el, max(1, round(el / per)), cpu_pct * rng.uniform(0.96, 1.0)))
    sq.sort(key=lambda r: -r[3])
    p.append(_tbl("This table displays top SQL by elapsed time", ["Elapsed Time (s)", "Executions", "Elapsed Time per Exec (s)", "%Total", "%CPU", "%IO", "SQL Id", "SQL Module", "SQL Text"],
                  [[_c(el, 2), _c(ex), _c(el / ex, 2), f"{el / dbt_s * 100:.2f}", f"{cp:.2f}", f"{max(0.0, 96 - cp):.2f}", sid, mod, text[:40]] for sid, mod, text, el, ex, cp in sq],
                  "SQL ordered by Elapsed Time"))
    bycpu = sorted(sq, key=lambda r: -(r[3] * r[5]))
    p.append(_tbl("This table displays top SQL by CPU time", ["CPU Time (s)", "Executions", "CPU per Exec (s)", "%Total", "Elapsed Time (s)", "%CPU", "%IO", "SQL Id", "SQL Module", "SQL Text"],
                  [[_c(el * cp / 100, 2), _c(ex), _c(el * cp / 100 / ex, 2), f"{el * cp / 100 / (cpu * el_s) * 100:.2f}", _c(el, 2), f"{cp:.2f}", f"{max(0.0, 96 - cp):.2f}", sid, mod, text[:40]]
                   for sid, mod, text, el, ex, cp in bycpu], "SQL ordered by CPU Time"))
    p.append(_tbl("This table displays name and value of the modified initialization parameters", ["Parameter Name", "Begin value", "End value (if different)"],
                  [[k, v, ""] for k, v in PARAMS], "init.ora Parameters"))
    p.append("</body></html>\n")
    fname = f"awrrpt_{begin:%Y%m%d_%H%M}-{end:%Y%m%d_%H%M}_INST_{inst}_{snap}-{snap + 1}.html"
    return fname, "\n".join(p)


def build_sample_reports(seed: int = 26) -> list[tuple[str, str]]:
    """(파일 이름, HTML) 목록 — 47장."""
    rates = _rates(seed)
    rng = random.Random(seed + 1)
    return [_report(inst, h, rates[inst, h], rng) for h in range(HOURS) for inst in INSTS if (inst, h) not in MISSING]


def build_sample_awr_zip(seed: int = 26) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, html in build_sample_reports(seed):
            zf.writestr(zipfile.ZipInfo(f"awr/{name}", date_time=(2026, 1, 1, 0, 0, 0)), html, zipfile.ZIP_DEFLATED)      # 시각 고정 — 같은 씨앗이면 바이트까지 같게
    return buf.getvalue()
