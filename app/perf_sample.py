"""⑥ DB성능관리 › 2.분석 — 표본 묶음(합성).

실제 수집 결과가 아니라 **지어낸 숫자**로 만든 csv.zip 이다. 자료 올리기가 꺼진 서버(운영)에서 화면을 보여 주고,
테스트의 고정 입력으로 쓴다. 모양은 수집 스크립트가 내는 그대로 따른다 — 틀린 머리줄(경과시간 Top SQL)과
`.04` 처럼 앞자리 0 이 빠진 숫자, 머리줄만 있는 파일까지.

이야기: 2노드 RAC, 24시간(1시간 스냅샷). 낮에는 OLTP, 01~03시에 배치가 돌아 User I/O 가 솟는다.
"""
from __future__ import annotations

import io
import math
import random
import zipfile
from datetime import datetime, timedelta

VERSION = "2025.12.10.01"
INSTS = [1, 2]
NAMES = {1: "DEMODB1", 2: "DEMODB2"}
CLASSES = ["DB CPU", "Administrative", "Application", "Cluster", "Commit", "Concurrency", "Configuration", "Network", "Other",
           "Queueing", "Scheduler", "System I/O", "User I/O"]
EVENTS = [  # (이벤트, wait class, 그 class 안에서의 몫, 평균 대기 ms)
    ("cell single block physical read", "User I/O", 0.55, 0.6), ("cell smart table scan", "User I/O", 0.45, 4.0),
    ("log file sync", "Commit", 1.0, 0.8), ("gc cr block busy", "Cluster", 0.6, 1.2), ("gc buffer busy acquire", "Cluster", 0.4, 2.5),
    ("enq: TX - row lock contention", "Application", 1.0, 35.0), ("library cache: mutex X", "Concurrency", 1.0, 0.3),
    ("control file sequential read", "System I/O", 1.0, 0.2), ("SQL*Net more data to client", "Network", 1.0, 0.05),
]
CLASS_MS = {"User I/O": 1.4, "Commit": 0.8, "Cluster": 1.6, "Application": 35.0, "Concurrency": 0.3, "System I/O": 0.2, "Network": 0.05, "Other": 0.9}
KEY_EVENTS = ["cell single block physical read", "cell smart table scan", "db file sequential read", "direct path read", "log file parallel write", "log file sync"]
_SQLS = [  # (설명 — 앞 30자만 실린다, 낮 가중치, 배치 가중치)
    ("SELECT /* 주문 조회 */ o.order_id, o.status FROM orders o", 9, 0), ("UPDATE /* 재고 차감 */ stock SET qty = qty - :1", 6, 0),
    ("INSERT /* 주문 등록 */ INTO orders (order_id, cust_id", 5, 0), ("SELECT /* 고객 조회 */ c.name FROM customers c WHERE", 4, 0),
    ("MERGE /* 야간 집계 */ INTO daily_sales d USING (SELECT", 0, 10), ("INSERT /*+ APPEND */ INTO sales_hist SELECT * FROM", 0, 7),
    ("SELECT /* 정산 대사 */ SUM(amount) FROM settlement s", 1, 5), ("SELECT /* 상품 목록 */ p.prod_id FROM products p", 3, 0),
    ("DELETE /* 이력 정리 */ FROM audit_log WHERE log_date <", 0, 3), ("SELECT /* 배송 추적 */ d.status FROM delivery d", 2, 0),
    ("BEGIN /* 포인트 적립 */ pkg_point.accrue(:1, :2); END;", 2, 0), ("SELECT /* 대시보드 */ COUNT(*) FROM orders WHERE", 1, 1),
]


def _o(x) -> str:
    """Oracle 이 찍는 모양 — 소수 둘째 자리, 앞자리 0 없음."""
    if x is None:
        return ""
    if isinstance(x, str):
        return x
    r = round(float(x), 2)
    if r == int(r):
        return str(int(r))
    s = f"{r:.2f}".rstrip("0")
    return s[1:] if s.startswith("0.") else ("-" + s[2:] if s.startswith("-0.") else s)


def _csv(header: list[str], rows: list[list]) -> str:
    return "\n".join([",".join(header)] + [",".join(_o(c) for c in r) for r in rows]) + "\n"


def build_sample_zip(seed: int = 26) -> bytes:
    rng = random.Random(seed)
    start = datetime(2026, 11, 10, 0, 0)
    times = [(start + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M") for h in range(25)]   # 스냅샷 끝 시각 25개(구간 24개 + 시작)
    hours = list(range(25))

    def day(h):      # 낮 OLTP 곡선
        return 1.0 + 5.0 * math.exp(-((h % 24 - 13.5) ** 2) / 18)

    def batch(h):    # 01~03시 배치
        return 1.0 if 1 <= h % 24 <= 3 else 0.0

    def jit():
        return rng.uniform(0.92, 1.08)

    # 인스턴스 · 시각별 class 시간(초/초)
    rate = {i: [] for i in INSTS}
    for i in INSTS:
        k = 1.0 if i == 1 else 0.8
        for h in hours:
            d, bt = day(h) * k, batch(h) * (1.0 if i == 1 else 0.3)
            rate[i].append({
                "DB CPU": (0.55 * d + 1.2 * bt) * jit(), "User I/O": (0.15 * d + 4.5 * bt) * jit(), "Commit": 0.08 * d * jit(),
                "Cluster": 0.06 * d * jit(), "Concurrency": 0.03 * d * jit(), "Application": (0.02 * d + (0.9 if h % 24 == 15 else 0)) * jit(),
                "System I/O": 0.02 * jit(), "Network": 0.01 * d * jit(), "Other": 0.01 * jit(), "Administrative": 0, "Configuration": 0,
                "Queueing": None, "Scheduler": 0,
            })

    def cls(i, h, c):          # i = 0 이면 전체
        vals = [rate[x][h][c] for x in (INSTS if i == 0 else [i])]
        return None if all(v is None for v in vals) else sum(v or 0 for v in vals)

    def dbtime(i, h):
        return sum(cls(i, h, c) or 0 for c in CLASSES)

    f: dict[str, str] = {}
    inst_head = [""] + [NAMES[i] for i in INSTS]

    def chart(path, fn, xs=None):          # 인스턴스가 계열인 차트
        xs = hours if xs is None else xs
        f[path] = _csv(inst_head, [[times[h]] + [fn(i, h) for i in INSTS] for h in xs])

    # ── intro · config
    f["db/intro/setup_table"] = _csv(["DBID", "INST_NUM", "BEGIN_INTERVAL_TIME", "END_INTERVAL_TIME", "BEGIN_SNAP_ID", "END_SNAP_ID"],
                                     [["1234567890", "1", times[0].replace(" ", "_"), times[-1].replace(" ", "_"), 1001, 1025]])
    f["db/intro/snapshot_table"] = _csv(
        ["INSTANCE_NUMBER", "STARTUP_TIME", "MIN_END_INTERVAL_TIME", "MAX_END_INTERVAL_TIME", "MIN_SNAP_ID", "MAX_SNAP_ID", "SNAP_COUNT", "SNAP_INTERVAL", "ELAPSED_TIME"],
        [[i, "2026-10-01 02:00", times[0], times[-1], 1001, 1025, 25, "00 01:00", "01 00:00"] for i in INSTS])
    f["db/intro/report_table"] = _csv(["CSV_VERSION", "PPT_VERSION", "CSV_CREATE_TIME", "PPT_CREATE_TIME"], [[VERSION, "", "2026-11-11 09:10", ""]])
    f["db/config/database_table"] = _csv(["DBID", "DB_NAME", "DATABASE_ROLE", "EDITION", "PARALLEL", "CDB"], [["1234567890", "DEMODB", "PRIMARY", "EE", "YES", "YES"]])
    f["db/config/instance_table"] = _csv(
        ["INSTANCE_NUMBER", "INSTANCE_NAME", "VERSION", "PLATFORM_NAME", "NUM_CPUS", "NUM_CPU_CORES", "NUM_CPU_SOCKETS", "PHYSICAL_MEMORY_GB"],
        [[i, NAMES[i], "19.24.0.0.0", "Linux x86 64-bit", 96, 48, 2, 768] for i in INSTS])
    f["db/config/current_database_table"] = _csv(["LOG_MODE", "SUPPLEMENTAL_LOG_DATA_MIN", "FORCE_LOGGING", "BCT_STATUS"], [["ARCHIVELOG", "NO", "YES", "ENABLED"]])
    f["db/config/memory_param_table"] = _csv(
        ["INSTANCE_NUMBER", "MEMORY_MAX_TARGET", "MEMORY_TARGET", "SGA_MAX_SIZE", "SGA_TARGET", "DB_CACHE_SIZE", "DB_KEEP_CACHE_SIZE", "DB_RECYCLE_CACHE_SIZE",
         "SHARED_POOL_SIZE", "LARGE_POOL_SIZE", "JAVA_POOL_SIZE", "STREAMS_POOL_SIZE", "PGA_AGGREGATE_LIMIT", "PGA_AGGREGATE_TARGET"],
        [[i, 0, 0, 200, 200, 0, 0, 0, 0, 0, 0, 0, 120, 60] for i in INSTS])
    f["db/config/tablespace_table"] = _csv(["CONTENTS", "TABLESPACE_GB", "USED_GB", "USED_RATIO", "TABLESPACE_COUNT", "FILE_COUNT"],
                                           [["PERMANENT", 4200, 3310.5, 78.82, 14, 96], ["TEMPORARY", 512, 0, 0, 1, 16], ["UNDO", 256, 61.4, 23.98, 2, 8]])
    f["db/config/log_table"] = _csv(["INSTANCE_NUMBER", "LOG_BUFFER", "THREAD_COUNT", "FILE_COUNT", "MIN_GB", "MAX_GB", "SUM_GB"], [[i, 0.25, 1, 4, 8, 8, 32] for i in INSTS])
    f["db/config/parameter_01_table"] = _csv(["PARAMETER_NAME", "INSTANCE_NUMBER", "VALUE"],
                                             [["cpu_count", "*", 96], ["processes", "*", 4000], ["optimizer_features_enable", "*", "19.1.0"], ["parallel_max_servers", "*", 320]])
    f["db/config/memory_dyn_comp_table"] = "INSTANCE_NUMBER,DEFAULT_BUFFER,KEEP_BUFFER,RECYCLE_BUFFER,SHARED_POOL,LARGE_POOL,JAVA_POOL,STREAMS_POOL\n"   # 머리줄만
    chart("db/config/log_chart", lambda i, h: round(2 + 6 * batch(h) + day(h) * 0.5))

    # ── 요약(구간 평균)
    def avg(fn):
        rows = [[i] + fn(i) for i in INSTS]
        return rows + [["Total"] + fn(0)]

    def mean(i, c):
        return sum((cls(i, h, c) or 0) for h in hours[1:]) / 24

    def mdb(i):
        return sum(dbtime(i, h) for h in hours[1:]) / 24

    def calls(i):
        return sum(day(h) for h in hours[1:]) / 24 * (1800 if i == 0 else (1000 if i == 1 else 800))

    f["db/summary/load_profile_table_01"] = _csv(
        ["INSTANCE_NUMBER", "DB_TIME", "DB_CPU", "BACKGROUND_CPU_TIME", "REDO_SIZE_MB", "REDO_NOWAIT", "SESSION_LOGICAL_READS", "DB_BLOCK_CHANGES", "BLOCKS_CHANGED_PER_READ"],
        avg(lambda i: [mdb(i), mean(i, "DB CPU"), 0.12, calls(i) / 400, 100, calls(i) * 95, calls(i) * 2.1, 2.21]))
    f["db/summary/load_profile_table_02"] = _csv(
        ["INSTANCE_NUMBER", "BUFFER_NOWAIT", "PHYSICAL_READS", "PHYSICAL_WRITES", "BUFFER_HIT", "PHYSICAL_READ_IO_REQUESTS", "PHYSICAL_WRITE_IO_REQUESTS", "PHYSICAL_READ_TOTAL_MB", "PHYSICAL_WRITE_TOTAL_MB"],
        avg(lambda i: [99.98, calls(i) * 9, calls(i) * 0.6, 97.4, calls(i) * 1.5, calls(i) * 0.3, calls(i) / 14, calls(i) / 160]))
    f["db/summary/load_profile_table_03"] = _csv(
        ["INSTANCE_NUMBER", "GC_BLOCKS_RECEIVED", "GC_BLOCKS_SERVED", "USER_CALLS", "RECURSIVE_CALLS_RATIO", "PARSE_COUNT_TOTAL", "PARSE_COUNT_HARD", "SOFT_PARSE", "PARSE_CPU_TO_PARSE_ELAPSD"],
        avg(lambda i: [calls(i) * 0.4, calls(i) * 0.4, calls(i), 38.2, calls(i) * 0.3, 1.8, 99.4, 82.1]))
    f["db/summary/load_profile_table_04"] = _csv(
        ["INSTANCE_NUMBER", "NON_PARSE_CPU", "LIBRARY_HIT", "EXECUTE_COUNT", "EXECUTE_TO_PARSE", "WORKAREA_MEMORY_MB", "SORTS", "ROWS_PER_SORT", "IN_MEMORY_SORT"],
        avg(lambda i: [98.7, 99.6, calls(i) * 1.4, 78.5, 240, calls(i) * 0.05, 412.3, 99.99]))
    f["db/summary/load_profile_table_05"] = _csv(
        ["INSTANCE_NUMBER", "LOGONS_CUMULATIVE", "USER_LOGONS_CUMULATIVE", "USER_COMMITS", "USER_ROLLBACKS", "ROLLBACK_PER_TRANSACTION", "LATCH_HIT"],
        avg(lambda i: [1.2, 0.9, calls(i) * 0.12, calls(i) * 0.001, 0.83, 99.97]))
    f["db/summary/io_profile_table_01"] = _csv(
        ["INSTANCE_NUMBER", "READ_TOTAL_IO_REQUESTS", "WRITE_TOTAL_IO_REQUESTS", "READ_IO_REQUESTS", "WRITE_IO_REQUESTS", "READ_REQUESTS_OPTIMIZED", "WRITE_REQUESTS_OPTIMIZED", "REDO_READ_REQS", "REDO_WRITE_REQS"],
        avg(lambda i: [calls(i) * 1.6, calls(i) * 0.4, calls(i) * 1.5, calls(i) * 0.3, calls(i) * 1.1, calls(i) * 0.1, 2.1, calls(i) * 0.12]))
    f["db/summary/instance_cpu_table"] = _csv(["INSTANCE_NUMBER", "TOTAL_CPU", "BUSY_CPU", "DB_TIME_RSC_MGR"], [[i, mean(i, "DB CPU") / 96 * 100, 71.5, 0] for i in INSTS])
    f["db/summary/memory_stats_table"] = _csv(["INSTANCE_NUMBER", "MEMORY", "SGA", "PGA", "DB_MEMORY_RATIO"], [[i, 768, 200, 41.5, 31.45] for i in INSTS])
    f["db/summary/shared_pool_stats_table"] = _csv(["INSTANCE_NUMBER", "MEMORY_USAGE", "SQL_OVER_ONCE", "MEMORY_OVER_ONCE"], avg(lambda i: [84.2, 91.3, 88.6]))

    # ── OS · 시계열
    f["db/os/cpu_table"] = _csv(["INSTANCE_NUMBER", "NUM_CPUS", "NUM_CPU_CORES", "LOAD", "BUSY_TIME", "USER_TIME", "SYS_TIME", "IOWAIT_TIME", "RSRC_MGR_CPU_WAIT_TIME"],
                                [[i, 96, 48, 4.2, 6.1, 4.4, 1.3, 0.4, 0] for i in INSTS])
    f["db/os/memory_table"] = _csv(["INSTANCE_NUMBER", "PHYSICAL_MEMORY", "USED_MEMORY", "REAL_MEMORY", "VM_IN_BYTES", "VM_OUT_BYTES", "SWAP_RATIO"], [[i, 768, 62.4, 48.9, 0, 0, 0] for i in INSTS])
    chart("db/os/busy_cpu_chart", lambda i, h: (rate[i][h]["DB CPU"] + 0.3) / 96 * 100 * 1.4)
    chart("db/os/load_chart", lambda i, h: rate[i][h]["DB CPU"] * 1.6 + 0.5)
    chart("db/os/num_cpu_cores_chart", lambda i, h: 48)
    f["db/os/swap_ratio_chart"] = ",".join(inst_head) + "\n"                                            # 머리줄만
    chart("db/sys_time_model_chart/db_time_chart", dbtime)
    chart("db/sys_time_model_chart/db_cpu_chart", lambda i, h: rate[i][h]["DB CPU"])
    chart("db/sysmetric_summary_chart/average_active_sessions_avg_chart", lambda i, h: dbtime(i, h) * 1.02)
    chart("db/sysmetric_summary_chart/cpu_usage_avg_chart", lambda i, h: rate[i][h]["DB CPU"] / 96 * 100)
    chart("db/sysmetric_summary_chart/host_cpu_usage_avg_chart", lambda i, h: (rate[i][h]["DB CPU"] + 0.3) / 96 * 100 * 1.4)
    chart("db/sysmetric_summary_chart/pga_gb_avg_chart", lambda i, h: 28 + 9 * batch(h) + day(h))
    chart("db/sysmetric_summary_chart/temp_gb_avg_chart", lambda i, h: 2 + 60 * batch(h) * (1 if i == 1 else 0.2))
    chart("db/sysmetric_summary_chart/soft_parse_ratio_avg_chart", lambda i, h: 99.5 - 0.4 * batch(h))
    k = {1: 1000, 2: 800}
    chart("db/sysstat_chart/user_calls_chart", lambda i, h: day(h) * k[i] * jit())
    chart("db/sysstat_chart/execute_count_chart", lambda i, h: day(h) * k[i] * 1.4 * jit())
    chart("db/sysstat_chart/parse_count_hard_chart", lambda i, h: 1.5 + 4 * batch(h))
    chart("db/sysstat_chart/session_logical_reads_chart", lambda i, h: (day(h) * 95 + batch(h) * 2500) * k[i] * jit())
    chart("db/sysstat_chart/physical_reads_chart", lambda i, h: (day(h) * 4 + batch(h) * 900) * k[i] * jit())
    chart("db/sysstat_chart/redo_mb_chart", lambda i, h: day(h) * k[i] / 400 + batch(h) * 12)
    chart("db/sysstat_chart/workarea_memory_mb_chart", lambda i, h: 180 + 4000 * batch(h))
    # 수집 스크립트가 내는 그대로 — 파일 이름은 served 인데 값은 received(파서가 제목을 바로잡는다)
    chart("db/sysstat_chart/gc_cr_blocks_served_chart", lambda i, h: day(h) * k[i] * 0.25 * jit())
    chart("db/sysstat_chart/gc_cr_blocks_received_chart", lambda i, h: day(h) * k[3 - i] * 0.25 * jit())

    # ── 대기 이벤트
    def ev_rate(i, h, e):
        name, c, share, _ms = e
        if c == "User I/O":       # 배치 때는 스마트 스캔, 낮에는 단일 블록 읽기
            share = (0.1 if "single" in name else 0.9) if batch(h) else (0.9 if "single" in name else 0.1)
        return (cls(i, h, c) or 0) * share

    for i in [0] + INSTS:
        tag = f"{i:02d}"
        total_db = sum(dbtime(i, h) for h in hours[1:]) * 3600
        f[f"db/event/system_class_chart_inst_{tag}"] = _csv([""] + CLASSES, [[times[h]] + [None if cls(i, h, c) is None else cls(i, h, c) * 3600 for c in CLASSES] for h in hours])
        rows = []
        for c in CLASSES:
            sec = sum((cls(i, h, c) or 0) for h in hours[1:]) * 3600
            if c == "Queueing":
                continue
            waits = None if c == "DB CPU" else round(sec * 1000 / CLASS_MS.get(c, 1.0))
            rows.append([c, waits, sec, None if c == "DB CPU" else (sec / waits * 1000 if waits else 0), sec / total_db * 100])
        rows.sort(key=lambda r: -r[2])
        f[f"db/event/system_class_table_inst_{tag}"] = _csv(["WAIT_CLASS", "TOTAL_WAITS", "TIME_WAITED", "AVG_WAITED_MS", "DB_TIME_RATIO"], rows[:10])
        ev = [("DB CPU", "", sum((cls(i, h, "DB CPU") or 0) for h in hours[1:]) * 3600, None)]
        ev += [(e[0], e[1], sum(ev_rate(i, h, e) for h in hours[1:]) * 3600, e[3]) for e in EVENTS]
        ev.sort(key=lambda x: -x[2])
        top = ev[:10]
        f[f"db/event/system_top_event_table_inst_{tag}"] = _csv(
            ["EVENT_NAME", "TOTAL_WAITS_FG", "TIME_WAITED_FG", "AVG_WAITED_MS", "DB_TIME_RATIO", "WAIT_CLASS"],
            [[n, None if ms is None else round(sec / ms * 1000), sec, ms, sec / total_db * 100, c] for n, c, sec, ms in top])
        by_name = {e[0]: e for e in EVENTS}
        f[f"db/event/system_top_event_chart_inst_{tag}"] = _csv(
            [""] + [f"Top {n}" for n in range(1, 11)],
            [[times[h]] + [((cls(i, h, "DB CPU") or 0) if n == "DB CPU" else ev_rate(i, h, by_name[n])) * 3600 for n, *_ in top] for h in hours])
        f[f"db/event/system_key_event_table_inst_{tag}"] = _csv(
            ["EVENT_NAME", "TOTAL_WAITS", "TIME_WAITED", "AVG_WAITED_MS", "DB_TIME_RATIO", "WAIT_CLASS"],
            [[n, round(sum(ev_rate(i, h, by_name[n]) for h in hours[1:]) * 3600 / by_name[n][3] * 1000), sum(ev_rate(i, h, by_name[n]) for h in hours[1:]) * 3600,
              by_name[n][3], sum(ev_rate(i, h, by_name[n]) for h in hours[1:]) * 3600 / total_db * 100, by_name[n][1]] if n in by_name else [n, 0, 0, None, 0, "User I/O"]
             for n in KEY_EVENTS])
    ranked = sorted(EVENTS, key=lambda e: -sum(ev_rate(0, h, e) for h in hours[1:]))[:3]
    f["db/event/system_top_event_chart"] = _csv(["ROWNUM", "EVENT_NAME"], [[n, e[0]] for n, e in enumerate(ranked, 1)])
    f["db/event/system_key_event_chart"] = _csv(["ROWNUM", "EVENT_NAME"], [[n, name] for n, name in enumerate(KEY_EVENTS, 1)])
    by_name = {e[0]: e for e in EVENTS}
    for kind, lst in (("top", [e[0] for e in ranked]), ("key", KEY_EVENTS)):
        for n, name in enumerate(lst, 1):
            e = by_name.get(name)
            for m in ("avg", "waits", "waited"):
                path = f"db/system_event_chart/system_{kind}_event_{n:02d}_{m}_chart"
                if not e:
                    f[path] = ",".join(inst_head) + "\n"
                    continue
                chart(path, {"avg": lambda i, h, e=e: e[3] * (1.6 if batch(h) and e[1] == "User I/O" else 1) * jit(),
                             "waits": lambda i, h, e=e: ev_rate(i, h, e) * 3600 / e[3] * 1000,
                             "waited": lambda i, h, e=e: ev_rate(i, h, e) * 3600}[m])

    # ── Top SQL
    SQLS = list(_SQLS) + [(f"SELECT /* 업무 조회 {n:02d} */ col_a FROM app_tab_{n:02d} WHERE", round(rng.uniform(0.5, 3), 1), 0) for n in range(1, 13)] \
        + [(f"INSERT /* 배치 적재 {n:02d} */ INTO stage_{n:02d} SELECT", 0, round(rng.uniform(0.5, 3), 1)) for n in range(1, 5)]
    ids = ["".join(rng.choice("0123456789abcdfghjkmnpqrstuvwxyz") for _ in range(13)) for _ in SQLS]
    skew = {(n, m): rng.lognormvariate(0, 0.9) for n in range(len(SQLS)) for m in range(12)}     # (SQL, 기준) 별 치우침
    txt = [s[0].replace(",", "?")[:30] + "..." for s in SQLS]        # 수집 스크립트는 SQL 텍스트의 쉼표를 ? 로 바꾼다

    def sql_w(n, h, i):
        _t, dw, bw = SQLS[n]
        share = 1.0 if i == 0 else (0.55 if i == 1 else 0.45)
        return (dw * day(h) / 6 + bw * batch(h) * (1 if i != 2 else 0.3)) * share

    metric_scale = {  # 기준 → (스냅샷당 값 배율, 배치 SQL 가중)
        "elapsed_time": (180, 3), "cpu_time": (110, 1.5), "iowait": (25, 12), "clwait": (9, 0.3), "buffer_gets": (4.0e6, 2), "disk_reads": (2.0e4, 30),
        "executions": (3.0e5, 0.001), "parse_calls": (9.0e4, 0.001), "physical_read_gb": (0.15, 40), "physical_write_gb": (0.02, 25),
        "unopt_physical_reads": (800, 20), "io_offload_elig_gb": (0.05, 80),
    }
    headers = {
        "elapsed_time": ["SQL_ID", "EXECUTIONS", "ELAPSED_TIME", "ELAPSED_TIME", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],   # 수집 스크립트의 틀린 머리줄 그대로
        "cpu_time": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "CPU_TIME", "CPU_TIME_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "iowait": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "IOWAIT", "IOWAIT_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "clwait": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "CLWAIT", "CLWAIT_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "CLWAIT_RATIO", "SQL_TEXT"],
        "buffer_gets": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "BUFFER_GETS", "BUFFER_GETS_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "disk_reads": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "DISK_READS", "DISK_READS_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "executions": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "ROWS", "ROWS_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "parse_calls": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "PARSE", "PARSE_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "physical_read_gb": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "PHYSICAL_READ_GB", "PHYSICAL_READ_GB_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "physical_write_gb": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "PHYSICAL_WRITE_GB", "PHYSICAL_WRITE_GB_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"],
        "unopt_physical_reads": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "PHYSICAL_READ_REQ", "UNOPT_PHYSICAL_READ_REQ", "UNOPT_PHYSICAL_READ_REQ_PE", "TOTAL_RATIO", "OPT_PHYSICAL_READ_REQ_RATIO", "SQL_TEXT"],
        "io_offload_elig_gb": ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "IO_OFFLOAD_ELIG_GB", "IO_OFFLOAD_RETURN_GB", "IO_OFFLOAD_ELIG_GB_PE", "TOTAL_RATIO", "IO_OFFLOAD_RETURN_RATIO", "SQL_TEXT"],
    }
    for i in [0] + INSTS:
        tag = f"{i:02d}"
        for mi, (metric, (scale, bfac)) in enumerate(metric_scale.items()):
            def val(n, h, i=i, scale=scale, bfac=bfac, mi=mi):
                _t, dw, bw = SQLS[n]
                return sql_w(n, h, i) * scale * (bfac if bw > dw else 1) * skew[(n, mi)]
            tot = {n: sum(val(n, h) for h in hours[1:]) for n in range(len(SQLS))}
            order = sorted(tot, key=lambda n: -tot[n])[:10]
            grand = sum(tot.values()) or 1
            rows = []
            for n in order:
                ela = sum(sql_w(n, h, i) for h in hours[1:]) * 180 * (3 if SQLS[n][2] > SQLS[n][1] else 1)
                execs = max(1, round(sum(sql_w(n, h, i) for h in hours[1:]) * (3.0e5 if SQLS[n][1] >= SQLS[n][2] else 2)))
                v, pe, ratio = tot[n], tot[n] / execs, tot[n] / grand * 100
                io_pct = 70 if SQLS[n][2] > SQLS[n][1] else 6
                if metric == "elapsed_time":
                    rows.append([ids[n], v, execs, pe, ratio, 100 - io_pct - 5, io_pct, txt[n]])
                elif metric in ("unopt_physical_reads", "io_offload_elig_gb"):
                    rows.append([ids[n], ela, execs, v * 1.3, v, pe, ratio, 23.1 if metric.startswith("unopt") else 4.2, txt[n]])
                else:
                    rows.append([ids[n], ela, execs, v, pe, ratio, 100 - io_pct - 5, io_pct, txt[n]])
            f[f"db/sql/{metric}_table_inst_{tag}"] = _csv(headers[metric], rows)
            f[f"db/sql/{metric}_chart_inst_{tag}"] = _csv([""] + [ids[n] for n in order], [[times[h]] + [val(n, h) for n in order] for h in hours])

    # ── ASH (10분 구간)
    ash_cls = ["FG CPU", "BG CPU"] + CLASSES[1:]
    ticks = [(start + timedelta(minutes=10 * t)) for t in range(1, 145)]
    for i in [0] + INSTS:
        tag = f"{i:02d}"
        rows = []
        for t in ticks:
            h = t.hour if t.minute else (t.hour - 1) % 24
            h = h if t.day == start.day else 24
            vals = [(cls(i, h, "DB CPU") or 0) * jit(), 0.1 * (2 if i == 0 else 1)] + [None if cls(i, h, c) is None else (cls(i, h, c) * rng.uniform(0.7, 1.3) or None) for c in CLASSES[1:]]
            rows.append([t.strftime("%Y-%m-%d %H:%M")] + vals)
        f[f"db/ash/class_chart_inst_{tag}"] = _csv([""] + ash_cls, rows)
        f[f"db/ash/ash_sql_table_inst_{tag}"] = _csv(
            ["SQL_ID", "SQL_PLAN_HASH_VALUE", "SQL_EXEC_COUNT", "SQL_RATIO", "SQL_PLAN_LINE_ID", "SQL_PLAN_OPERATION", "PLAN_RATIO", "EVENT", "EVENT_RATIO"],
            [[ids[4], 2841035561, 3, 21.4, 7, "TABLE ACCESS STORAGE FULL", 14.2, "cell smart table scan", 15.1], [ids[4], 2841035561, 3, 21.4, 5, "HASH JOIN", 4.9, "FG CPU", 6.3],
             [ids[5], 918273645, 3, 12.8, 3, "TABLE ACCESS STORAGE FULL", 9.7, "cell smart table scan", 8.8], [ids[0], 1357924680, 41200, 9.6, 2, "INDEX RANGE SCAN", 6.1, "FG CPU", 7.4],
             [ids[0], 1357924680, 41200, 9.6, 1, "TABLE ACCESS BY INDEX ROWID", 3.5, "cell single block physical read", 2.2],
             [ids[1], 2468013579, 30100, 7.9, 1, "UPDATE", 5.2, "enq: TX - row lock contention", 3.1]])

    # ── Advisory
    factors = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]
    one = ["", NAMES[1], NAMES[2]]
    f["db/advisory/sga_target_01_chart"] = _csv(one, [[x, 200 * x, 200 * x] for x in factors])
    f["db/advisory/sga_target_02_chart"] = _csv(one, [[x, max(0.82, 1 + (1 - x) * 0.9), max(0.85, 1 + (1 - x) * 0.7)] for x in factors])
    f["db/advisory/pga_01_chart"] = _csv(one, [[x, 60 * x, 60 * x] for x in factors])
    f["db/advisory/pga_02_chart"] = _csv(one, [[x, min(100, 62 + 30 * x), min(100, 70 + 25 * x)] for x in factors])
    buckets = ["2K-4K", "64K-128K", "1M-2M", "16M-32M", "256M-512M", "1G-2G", "4G-8G"]
    for n, vals in enumerate(([920000, 310000, 84000, 9100, 620, 48, 6], [920000, 310000, 84000, 9100, 540, 21, 0], [0, 0, 0, 0, 80, 25, 4], [0, 0, 0, 0, 0, 2, 2]), 1):
        f[f"db/advisory/pga_histogram_{n:02d}_chart"] = _csv(one, [[bk, v, round(v * 0.6)] for bk, v in zip(buckets, vals, strict=True)])
    f["db/advisory/pga_summary_table"] = _csv(["INSTANCE_NUMBER", "CACHE_HIT", "WA_GB", "WA_EXTRA_GB"], [[1, 91.2, 5120.4, 494.1], [2, 96.8, 1210.7, 40.0]])
    f["db/advisory/pga_stats_table"] = _csv(
        ["INSTANCE_NUMBER", "PGA_TARGET_GB", "PGA_AUTO_TARGET_GB", "PGA_ALLOCATED_GB", "PGA_USED_WA_GB", "WA_USED_RATIO", "AUTO_WA_USED_RATIO", "MANUAL_WA_USED_RATIO", "GLOBAL_MEMORY_BOUND_GB"],
        [[i, 60, 38.2, 41.5 - i, 6.3, 15.2, 100, 0, 6] for i in INSTS])
    f["db/advisory/buffer_pool_01_chart"] = ",".join(one) + "\n"                                          # 머리줄만

    # ── Exadata — 이 표본에는 셀 값이 없다(머리줄만)
    f["exa/config/version_table"] = "TYPE,VERSION,CELLS\n"
    f["exa/resource/os_cpu_table"] = "CELL_NAME,CPU_USAGE_AVG,USER_USAGE_AVG,SYS_USAGE_AVG\n"
    f["exa/cell_global_summary_chart/os_cpu_usage_chart"] = ",\n"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(f):
            zf.writestr(zipfile.ZipInfo(f"csv/{path}.csv", date_time=(2026, 1, 1, 0, 0, 0)), f[path], zipfile.ZIP_DEFLATED)      # 시각 고정 — 같은 씨앗이면 바이트까지 같게
    return buf.getvalue()
