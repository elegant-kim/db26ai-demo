"""⑥ DB성능관리 › 1.분석 — AWR 수집 결과(csv.zip) 읽기 (1단계, 2026-12-03).

수집 스크립트가 AWR(Exadata 면 셀 통계 포함)을 CSV 수백 개로 내린 묶음을 읽어 **화면 정의(패널 목록)** 로 바꾼다.
화면과 (뒤에 붙을) HTML 리포트가 같은 패널 목록에서 나온다 — 배치를 두 곳에 적지 않는다.

파일은 두 모양이다.
  · 표    — 첫 줄이 열 이름.                           예: db/event/system_top_event_table_inst_00
  · 차트  — 첫 줄이 쉼표로 시작(첫 열 = x 축, 나머지 = 계열). 예: db/sysstat_chart/user_calls_chart
`_inst_NN` 은 인스턴스 번호(00 = 전체).

**머리줄을 그대로 믿지 않는다** — 열 정의는 여기(파서)가 갖는다. 수집 스크립트 2025.12.10.01 에서 확인한 것:
  · sql/elapsed_time_table: 머리줄은 `EXECUTIONS,ELAPSED_TIME,ELAPSED_TIME` 인데 실제 값은 경과시간 · 실행 횟수 · 건당 경과시간 순이다.
  · sysstat_chart/gc_*: 파일 이름의 served/received 가 실제 통계와 서로 바뀌어 있다(통계 ID 로 확인).
  · Top 이벤트 차트의 계열 이름은 `Top 1..10` — 같은 인스턴스의 Top 이벤트 표 행 순서가 그 이름이다.
검증 범위: 데모 DB(단일 인스턴스 · 비 Exadata)에서 낸 표본. Exadata 셀 파일과 다중 인스턴스 모양은 아직 못 봤다(`VERIFIED_NOTE`).
"""
from __future__ import annotations

import io
import re
import zipfile
from collections import OrderedDict, defaultdict

PARSER_BASIS = "2025.12.10.01"          # 이 파서의 열 정의를 확인한 수집 스크립트 버전
VERIFIED_NOTE = "데모 DB(단일 인스턴스 · 비 Exadata) 표본으로 확인. Exadata 셀 파일과 다중 인스턴스 모양은 미검증"

MAX_ZIP_BYTES = 100 * 1024 * 1024       # 올리는 zip
MAX_FILES = 3000
MAX_FILE_BYTES = 30 * 1024 * 1024       # 풀린 CSV 하나
MAX_TOTAL_BYTES = 300 * 1024 * 1024     # 풀린 전체 — zip 폭탄 방지

_PATH_RE = re.compile(r"(?:^|/)csv/((?:db|exa)/[A-Za-z0-9_./-]+)\.csv$")
_INST_RE = re.compile(r"_inst_(\d+)$")


class BundleError(ValueError):
    """사용자에게 그대로 보여 줄 수 있는 오류."""


# ── 읽기 ─────────────────────────────────────────────────────────────

def _decode(raw: bytes) -> str:
    for enc in ("utf-8", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _num(s: str):
    """'.04' · '13.38' · '1304' → 숫자, 그 밖은 원문. 빈 칸은 None."""
    s = s.strip()
    if s == "":
        return None
    try:
        f = float(s)
    except ValueError:
        return s
    if f != f or f in (float("inf"), float("-inf")):
        return s
    return int(f) if f.is_integer() and "." not in s and "e" not in s.lower() else f


# 머리줄이 틀린 파일 — (파일 이름 패턴, 실제 열 이름)
_HEADER_FIX = [
    (re.compile(r"^db/sql/elapsed_time_table_inst_\d+$"),
     ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "ELAPSED_TIME_PE", "TOTAL_RATIO", "CPU_TIME_RATIO", "IOWAIT_RATIO", "SQL_TEXT"]),
]


def _parse_csv(path: str, text: str) -> dict:
    lines = [ln.rstrip("\r").rstrip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln != ""]
    if not lines:
        return {"path": path, "kind": "empty", "header": [], "rows": []}
    kind = "chart" if lines[0].startswith(",") else "table"
    header = [h.strip() for h in lines[0].split(",")]
    for pat, fixed in _HEADER_FIX:
        if pat.match(path) and len(fixed) == len(header):
            header = fixed
    n = len(header)
    rows = []
    for ln in lines[1:]:
        cells = ln.split(",")
        if len(cells) > n:      # 마지막 열(SQL 텍스트 등)에 쉼표가 남았을 때 — 꼬리를 마지막 열로 합친다
            cells = cells[: n - 1] + [",".join(cells[n - 1:])]
        elif len(cells) < n:
            cells = cells + [""] * (n - len(cells))
        rows.append(cells)
    return {"path": path, "kind": kind, "header": header, "rows": rows}


def read_bundle(data: bytes) -> dict[str, dict]:
    """zip → {경로(확장자 없음, db/… · exa/…): {path, kind, header, rows}}"""
    if len(data) > MAX_ZIP_BYTES:
        raise BundleError(f"파일이 너무 큽니다(최대 {MAX_ZIP_BYTES // 1024 // 1024}MB).")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise BundleError("zip 파일이 아닙니다.") from e
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise BundleError(f"파일이 너무 많습니다({len(infos)}개, 최대 {MAX_FILES}개).")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise BundleError("압축을 푼 크기가 너무 큽니다.")
    files: dict[str, dict] = {}
    for i in infos:
        m = _PATH_RE.search(i.filename.replace("\\", "/"))
        if not m or ".." in m.group(1) or i.file_size > MAX_FILE_BYTES:
            continue
        with zf.open(i) as fh:
            raw = fh.read(MAX_FILE_BYTES + 1)
        if len(raw) > MAX_FILE_BYTES:      # 선언한 크기보다 크게 풀리는 항목
            continue
        files[m.group(1)] = _parse_csv(m.group(1), _decode(raw))
    if not any(p.startswith("db/") for p in files):
        raise BundleError("AWR 수집 결과가 아닙니다 — zip 안에 csv/db/… 파일이 없습니다.")
    return files


# ── 꺼내 쓰는 도우미 ──────────────────────────────────────────────────

class Bundle:
    def __init__(self, files: dict[str, dict]):
        self.files = files
        self.used: set[str] = set()       # 화면에 쓴 파일 — 「받은 것과 빈칸」 이 안 쓴 파일을 따로 센다

    def has_data(self, path: str) -> bool:
        f = self.files.get(path)
        return bool(f and f["rows"])

    def table(self, path: str) -> list[dict]:
        """표 → 행(dict) 목록. 숫자는 숫자로."""
        f = self.files.get(path)
        self.used.add(path)
        if not f or f["kind"] != "table":
            return []
        return [{h: _num(c) for h, c in zip(f["header"], r, strict=True)} for r in f["rows"]]

    def chart(self, path: str) -> tuple[list[str], OrderedDict]:
        """차트 → (x 라벨, {계열 이름: 값 목록})."""
        f = self.files.get(path)
        self.used.add(path)
        if not f or f["kind"] != "chart" or not f["rows"]:
            return [], OrderedDict()
        names = f["header"][1:]
        labels = [r[0] for r in f["rows"]]
        series = OrderedDict()
        for j, name in enumerate(names, start=1):
            vals = [_num(r[j]) for r in f["rows"]]
            series[name or f"계열 {j}"] = [v if isinstance(v, (int, float)) else None for v in vals]
        return labels, series

    def insts(self, prefix: str) -> list[str]:
        """`<prefix>_inst_NN` 으로 들어온 인스턴스 번호(문자열, 00 포함) — 값이 있는 것만."""
        out = []
        for p in self.files:
            if p.startswith(prefix + "_inst_"):
                m = _INST_RE.search(p)
                if m and self.has_data(p):
                    out.append(m.group(1))
        out = sorted(set(out))
        # 인스턴스가 하나뿐이면 00(전체)과 그 인스턴스가 같은 내용이다 — 전체만 남긴다
        return ["00"] if len(out) == 2 and out[0] == "00" else out


def _first(rows: list[dict]) -> dict:
    return rows[0] if rows else {}


def _ident(v):
    """Plan hash · DBID 처럼 숫자 모양의 식별자 — 문자열로 보내 화면이 천 단위 쉼표를 찍지 않게."""
    return None if v is None else str(v)


def _inst_label(n: str) -> str:
    return "전체" if int(n) == 0 else f"인스턴스 {int(n)}"


# ── 패널 ─────────────────────────────────────────────────────────────

# 패널의 `key` — 3.보고서(app/perf_report.py)가 패널을 찾는 이름(제목이 바뀌어도 그대로 찾는다). 화면은 쓰지 않는다. 없으면 싣지 않는다.

def _keyed(panel: dict, key: str) -> dict:
    if key:
        panel["key"] = key
    return panel


def p_stats(items: list[dict], key: str = "") -> dict:
    return _keyed({"type": "stats", "items": [i for i in items if i.get("value") not in (None, "")]}, key)


def p_kv(title: str, data: dict, src: list[str], note: str = "", key: str = "") -> dict:
    return _keyed({"type": "kv", "title": title, "data": {k: v for k, v in data.items() if v not in (None, "")}, "src": src, "note": note}, key)


def p_table(title: str, columns: list[str], rows: list[list], src: list[str], note: str = "", tags: dict | None = None, key: str = "") -> dict:
    return _keyed({"type": "table", "title": title, "columns": columns, "rows": rows, "src": src, "note": note, "tags": tags or {}}, key)


def p_line(title: str, labels: list[str], series: list[dict], unit: str, src: list[str], note: str = "",
           stacked: bool = False, wide: bool = False, tags: dict | None = None, bar: bool = False, key: str = "") -> dict:
    return _keyed({"type": "bar" if bar else "line", "title": title, "labels": labels, "series": series, "unit": unit, "src": src,
                   "note": note, "stacked": stacked, "wide": wide, "tags": tags or {}}, key)


# 이름 목록 — 읽는 쪽이 자료에서 본 식별 이름을 종류마다 적어 둔다(meta.names). 3.보고서가 별칭으로 바꾼다(설계서 07 §15).
# 순서 = 한 이름이 두 종류에 보일 때 이기는 쪽. 셀이 DB 서버보다 앞 — EXAchk 의 HOST 점검은 셀에서도 돌아 셀이 서버 쪽에 섞여 오기 쉽다.
NAME_KINDS = ("db", "instance", "cluster", "cell", "host", "ilom")


def merge_names(*groups: dict | None) -> dict[str, list[str]]:
    """여러 자료의 이름 목록을 하나로 — 종류마다 처음 본 순서, 대소문자만 다른 이름은 하나로. 빈 종류는 뺀다.
    한 이름이 두 종류에 있으면 앞 종류(NAME_KINDS 순)에만 둔다 — 별칭은 하나여야 한다."""
    seen: set[str] = set()
    out: dict[str, list[str]] = {}
    for kind in NAME_KINDS:
        for g in groups:
            for name in (g or {}).get(kind) or []:
                n = str(name).strip()
                if n and n.lower() not in seen:
                    seen.add(n.lower())
                    out.setdefault(kind, []).append(n)
    return out


def _has_values(series: list[dict]) -> bool:
    return any(v is not None for s in series for v in s["data"])


# ── 라벨 사전 (열 이름 → 한글 라벨 · 단위) ─────────────────────────────
# 단위는 수집 스크립트의 계산식에서 확인한 것만 적는다.

LOAD_PROFILE = OrderedDict([
    ("DB_TIME", ("DB Time", "초/초")), ("DB_CPU", ("DB CPU", "초/초")), ("BACKGROUND_CPU_TIME", ("Background CPU", "초/초")),
    ("REDO_SIZE_MB", ("Redo", "MB/초")), ("SESSION_LOGICAL_READS", ("논리 읽기", "블록/초")), ("DB_BLOCK_CHANGES", ("블록 변경", "블록/초")),
    ("PHYSICAL_READS", ("물리 읽기", "블록/초")), ("PHYSICAL_WRITES", ("물리 쓰기", "블록/초")),
    ("PHYSICAL_READ_IO_REQUESTS", ("물리 읽기 요청", "회/초")), ("PHYSICAL_WRITE_IO_REQUESTS", ("물리 쓰기 요청", "회/초")),
    ("PHYSICAL_READ_TOTAL_MB", ("물리 읽기(전체)", "MB/초")), ("PHYSICAL_WRITE_TOTAL_MB", ("물리 쓰기(전체)", "MB/초")),
    ("GC_BLOCKS_RECEIVED", ("GC 블록 수신", "블록/초")), ("GC_BLOCKS_SERVED", ("GC 블록 송신", "블록/초")),
    ("USER_CALLS", ("User calls", "회/초")), ("PARSE_COUNT_TOTAL", ("파스(전체)", "회/초")), ("PARSE_COUNT_HARD", ("하드 파스", "회/초")),
    ("EXECUTE_COUNT", ("실행", "회/초")), ("SORTS", ("정렬", "회/초")), ("LOGONS_CUMULATIVE", ("로그온", "회/초")),
    ("USER_LOGONS_CUMULATIVE", ("사용자 로그온", "회/초")), ("USER_COMMITS", ("커밋", "회/초")), ("USER_ROLLBACKS", ("롤백", "회/초")),
    ("WORKAREA_MEMORY_MB", ("Workarea 메모리", "MB")), ("ROWS_PER_SORT", ("정렬당 행", "행")),
    ("BLOCKS_CHANGED_PER_READ", ("읽기 대비 변경 블록", "%")), ("RECURSIVE_CALLS_RATIO", ("Recursive call 비율", "%")),
    ("ROLLBACK_PER_TRANSACTION", ("트랜잭션 중 롤백", "%")), ("BUFFER_NOWAIT", ("Buffer Nowait", "%")), ("BUFFER_HIT", ("Buffer Hit", "%")),
    ("LIBRARY_HIT", ("Library Hit", "%")), ("EXECUTE_TO_PARSE", ("Execute to Parse", "%")),
    ("PARSE_CPU_TO_PARSE_ELAPSD", ("Parse CPU ÷ Parse Elapsed", "%")), ("REDO_NOWAIT", ("Redo Nowait", "%")),
    ("IN_MEMORY_SORT", ("In-memory Sort", "%")), ("SOFT_PARSE", ("Soft Parse", "%")), ("LATCH_HIT", ("Latch Hit", "%")),
    ("NON_PARSE_CPU", ("Non-Parse CPU", "%")),
])

IO_PROFILE = OrderedDict([
    ("READ_TOTAL_IO_REQUESTS", ("읽기 요청(전체)", "회/초")), ("WRITE_TOTAL_IO_REQUESTS", ("쓰기 요청(전체)", "회/초")),
    ("READ_IO_REQUESTS", ("읽기 요청", "회/초")), ("WRITE_IO_REQUESTS", ("쓰기 요청", "회/초")),
    ("READ_REQUESTS_OPTIMIZED", ("읽기 요청(최적화)", "회/초")), ("WRITE_REQUESTS_OPTIMIZED", ("쓰기 요청(최적화)", "회/초")),
    ("READ_TOTAL_MB", ("읽기(전체)", "MB/초")), ("WRITE_TOTAL_MB", ("쓰기(전체)", "MB/초")), ("READ_MB", ("읽기", "MB/초")), ("WRITE_MB", ("쓰기", "MB/초")),
    ("READ_TOTAL_MB_OPTIMIZED", ("읽기(전체, 최적화)", "MB/초")), ("WRITE_TOTAL_MB_OPTIMIZED", ("쓰기(전체, 최적화)", "MB/초")),
    ("READS", ("물리 읽기", "블록/초")), ("WRITES", ("물리 쓰기", "블록/초")), ("READS_CACHE", ("읽기(캐시 경유)", "블록/초")),
    ("WRITES_CACHE", ("쓰기(캐시 경유)", "블록/초")), ("READS_DIRECT", ("읽기(direct)", "블록/초")), ("WRITES_DIRECT", ("쓰기(direct)", "블록/초")),
    ("READS_DIRECT_LOB", ("읽기(direct LOB)", "블록/초")), ("WRITES_DIRECT_LOB", ("쓰기(direct LOB)", "블록/초")),
    ("READS_DIRECT_TEMP", ("읽기(direct temp)", "블록/초")), ("WRITES_DIRECT_TEMP", ("쓰기(direct temp)", "블록/초")),
    ("REDO_READ_MB", ("Redo 읽기", "MB/초")), ("REDO_WRITE_MB", ("Redo 쓰기", "MB/초")),
    ("REDO_READ_REQS", ("Redo 읽기 요청", "회/초")), ("REDO_WRITE_REQS", ("Redo 쓰기 요청", "회/초")),
])

# 부하 화면의 시계열 — (파일, 제목, 단위, 묶음). 계열은 인스턴스
LOAD_CHARTS = [
    ("db/sysmetric_summary_chart/average_active_sessions_avg_chart", "Average Active Sessions", "세션", "activity"),
    ("db/sys_time_model_chart/db_time_chart", "DB Time", "초/초", "activity"),
    ("db/sys_time_model_chart/db_cpu_chart", "DB CPU", "초/초", "activity"),
    ("db/sys_time_model_chart/bg_cpu_time_chart", "Background CPU", "초/초", "activity"),
    ("db/sys_time_model_chart/bg_elapsed_time_chart", "Background Elapsed", "초/초", "activity"),
    ("db/sysmetric_summary_chart/cpu_usage_avg_chart", "DB CPU 사용률(÷ cpu_count)", "%", "activity"),
    ("db/sysmetric_summary_chart/host_cpu_usage_avg_chart", "Host CPU 사용률(÷ cpu_count)", "%", "activity"),
    ("db/sysmetric_summary_chart/active_parallel_sessions_avg_chart", "Active Parallel Sessions", "세션", "activity"),
    ("db/sysmetric_history_chart/average_active_sessions_chart", "Average Active Sessions(분 단위 이력)", "세션", "activity"),
    ("db/sysmetric_history_chart/cpu_usage_chart", "DB CPU 사용률(분 단위 이력)", "%", "activity"),
    ("db/sysmetric_history_chart/host_cpu_usage_chart", "Host CPU 사용률(분 단위 이력)", "%", "activity"),
    ("db/sysmetric_history_chart/background_cpu_usage_chart", "Background CPU 사용률(분 단위 이력)", "%", "activity"),
    ("db/sysstat_chart/user_calls_chart", "User calls", "회/초", "calls"),
    ("db/sysstat_chart/execute_count_chart", "실행", "회/초", "calls"),
    ("db/sysstat_chart/parse_count_total_chart", "파스(전체)", "회/초", "calls"),
    ("db/sysstat_chart/parse_count_hard_chart", "하드 파스", "회/초", "calls"),
    ("db/sysstat_chart/user_commits_chart", "커밋", "회/초", "calls"),
    ("db/sysstat_chart/user_rollbacks_chart", "롤백", "회/초", "calls"),
    ("db/sysmetric_summary_chart/user_transaction_avg_chart", "트랜잭션", "회/초", "calls"),
    ("db/sysstat_chart/logons_chart", "로그온", "회/초", "calls"),
    ("db/sysstat_chart/user_logons_chart", "사용자 로그온", "회/초", "calls"),
    ("db/sysstat_chart/session_logical_reads_chart", "논리 읽기", "블록/초", "io"),
    ("db/sysstat_chart/db_block_changes_chart", "블록 변경", "블록/초", "io"),
    ("db/sysstat_chart/physical_reads_chart", "물리 읽기", "블록/초", "io"),
    ("db/sysstat_chart/physical_writes_chart", "물리 쓰기", "블록/초", "io"),
    ("db/sysstat_chart/physical_read_io_requests_chart", "물리 읽기 요청", "회/초", "io"),
    ("db/sysstat_chart/physical_write_io_requests_chart", "물리 쓰기 요청", "회/초", "io"),
    ("db/sysstat_chart/physical_read_total_mb_chart", "물리 읽기(전체)", "MB/초", "io"),
    ("db/sysstat_chart/physical_write_total_mb_chart", "물리 쓰기(전체)", "MB/초", "io"),
    ("db/sysstat_chart/redo_mb_chart", "Redo", "MB/초", "io"),
    ("db/sysmetric_summary_chart/io_mb_avg_chart", "I/O", "MB/초", "io"),
    ("db/sysmetric_summary_chart/network_mb_avg_chart", "네트워크", "MB/초", "io"),
    ("db/config/log_chart", "로그 스위치", "회/스냅샷", "io"),
    # gc_* 는 파일 이름과 실제 통계가 바뀌어 있다 — 제목은 실제 통계(통계 ID 로 확인) 기준
    ("db/sysstat_chart/gc_cr_blocks_served_chart", "gc cr blocks received", "블록/초", "rac"),
    ("db/sysstat_chart/gc_current_blocks_served_chart", "gc current blocks received", "블록/초", "rac"),
    ("db/sysstat_chart/gc_cr_blocks_received_chart", "gc cr blocks served", "블록/초", "rac"),
    ("db/sysstat_chart/gc_current_blocks_received_chart", "gc current blocks served", "블록/초", "rac"),
    ("db/sysmetric_summary_chart/soft_parse_ratio_avg_chart", "Soft Parse", "%", "ratio"),
    ("db/sysmetric_summary_chart/execute_without_parse_ratio_avg_chart", "Execute Without Parse", "%", "ratio"),
    ("db/sysmetric_summary_chart/memory_sorts_ratio_avg_chart", "Memory Sorts", "%", "ratio"),
    ("db/sysmetric_summary_chart/redo_allocation_hit_ratio_avg_chart", "Redo Allocation Hit", "%", "ratio"),
    ("db/sysmetric_summary_chart/user_calls_ratio_avg_chart", "User Calls Ratio", "%", "ratio"),
    ("db/sysmetric_summary_chart/user_rollbacks_percentage_avg_chart", "User Rollbacks", "%", "ratio"),
    ("db/os/load_chart", "OS Load", "", "os"),
    ("db/os/busy_cpu_chart", "OS CPU busy", "%", "os"),
    ("db/os/user_cpu_chart", "OS CPU user", "%", "os"),
    ("db/os/sys_cpu_chart", "OS CPU sys", "%", "os"),
    ("db/os/iowait_cpu_chart", "OS CPU iowait", "%", "os"),
    ("db/os/nice_cpu_chart", "OS CPU nice", "%", "os"),
    ("db/os/rsrc_mgr_cpu_wait_chart", "Resource Manager CPU 대기", "%", "os"),
    ("db/os/used_memory_chart", "OS 메모리 사용률", "%", "os"),
    ("db/os/real_memory_chart", "OS 메모리 사용률(inactive 제외)", "%", "os"),
    ("db/os/swap_ratio_chart", "Swap 사용 비율", "%", "os"),
    ("db/os/num_cpus_chart", "CPU 수", "개", "os"),
    ("db/os/num_cpu_cores_chart", "CPU 코어 수", "개", "os"),
]
LOAD_GROUPS = [("activity", "활동"), ("calls", "호출 · 트랜잭션"), ("io", "I/O"), ("rac", "RAC"), ("ratio", "비율"), ("os", "OS")]

# Wait class → 색 토큰 이름(web/src/styles/tokens.css 의 --wait-*)
WAIT_COLOR = {
    "DB CPU": "wait-cpu", "FG CPU": "wait-cpu", "BG CPU": "wait-bgcpu", "User I/O": "wait-user-io", "System I/O": "wait-system-io",
    "Concurrency": "wait-concurrency", "Application": "wait-application", "Commit": "wait-commit", "Configuration": "wait-configuration",
    "Administrative": "wait-administrative", "Network": "wait-network", "Cluster": "wait-cluster", "Scheduler": "wait-scheduler",
    "Queueing": "wait-queueing", "Other": "wait-other",
}

# Top SQL 기준 — (파일 접두어, 라벨, 차트 단위, 표 열 라벨)
_T = {"SQL_ID": "SQL ID", "ELAPSED_TIME": "경과(초)", "EXECUTIONS": "실행", "TOTAL_RATIO": "전체 대비 %", "CPU_TIME_RATIO": "CPU %",
      "IOWAIT_RATIO": "I/O 대기 %", "SQL_TEXT": "SQL(앞 30자)"}
SQL_METRICS = [
    ("elapsed_time", "경과시간", "초/스냅샷", {"ELAPSED_TIME_PE": "건당 경과(초)"}),
    ("cpu_time", "CPU 시간", "초/스냅샷", {"CPU_TIME": "CPU(초)", "CPU_TIME_PE": "건당 CPU(초)"}),
    ("iowait", "I/O 대기", "초/스냅샷", {"IOWAIT": "I/O 대기(초)", "IOWAIT_PE": "건당 I/O 대기(초)"}),
    ("clwait", "클러스터 대기", "초/스냅샷", {"CLWAIT": "클러스터 대기(초)", "CLWAIT_PE": "건당(초)", "CLWAIT_RATIO": "클러스터 대기 %"}),
    ("buffer_gets", "Buffer Gets", "블록/스냅샷", {"BUFFER_GETS": "Buffer Gets", "BUFFER_GETS_PE": "건당 Gets"}),
    ("disk_reads", "Disk Reads", "블록/스냅샷", {"DISK_READS": "Disk Reads", "DISK_READS_PE": "건당 Reads"}),
    ("executions", "실행 횟수", "회/스냅샷", {"ROWS": "처리 행", "ROWS_PE": "건당 행"}),
    ("parse_calls", "파스 횟수", "회/스냅샷", {"PARSE": "파스", "PARSE_PE": "실행당 파스"}),
    ("physical_read_gb", "물리 읽기(GB)", "GB/스냅샷", {"PHYSICAL_READ_GB": "읽기(GB)", "PHYSICAL_READ_GB_PE": "건당(GB)"}),
    ("physical_write_gb", "물리 쓰기(GB)", "GB/스냅샷", {"PHYSICAL_WRITE_GB": "쓰기(GB)", "PHYSICAL_WRITE_GB_PE": "건당(GB)"}),
    ("unopt_physical_reads", "최적화 안 된 읽기 요청", "회/스냅샷",
     {"PHYSICAL_READ_REQ": "읽기 요청", "UNOPT_PHYSICAL_READ_REQ": "최적화 안 된 요청", "UNOPT_PHYSICAL_READ_REQ_PE": "건당", "OPT_PHYSICAL_READ_REQ_RATIO": "최적화 %"}),
    ("io_offload_elig_gb", "오프로드 대상(GB)", "GB/스냅샷",
     {"IO_OFFLOAD_ELIG_GB": "오프로드 대상(GB)", "IO_OFFLOAD_RETURN_GB": "돌려받은(GB)", "IO_OFFLOAD_ELIG_GB_PE": "건당(GB)", "IO_OFFLOAD_RETURN_RATIO": "돌려받은 %"}),
]

AREAS = [("db/intro", "수집 정보"), ("db/config", "구성"), ("db/summary", "요약"), ("db/activity", "활동 요약"), ("db/os", "OS"),
         ("db/sys_time_model_chart", "Time Model"), ("db/sysstat_chart", "시스템 통계"), ("db/sysmetric_summary_chart", "메트릭(스냅샷 평균)"),
         ("db/sysmetric_history_chart", "메트릭(분 단위)"), ("db/event", "대기 이벤트"), ("db/system_event_chart", "이벤트별 추이"),
         ("db/sql", "Top SQL"), ("db/ash", "ASH"), ("db/advisory", "Advisory"), ("exa", "Exadata")]


# ── 화면 만들기 ───────────────────────────────────────────────────────

def _fmt_time(s) -> str:
    return str(s).replace("_", " ") if s not in (None, "") else ""


def _span(begin: str, end: str) -> str:
    """'2026-12-02 08:00' ~ '2026-12-03 08:00' → '24시간'. 모양이 다르면 빈 값."""
    from datetime import datetime
    try:
        d = datetime.strptime(end[:16], "%Y-%m-%d %H:%M") - datetime.strptime(begin[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return ""
    hours = d.total_seconds() / 3600
    if hours <= 0:
        return ""
    if hours >= 48:
        return f"{hours / 24:.1f}".rstrip("0").rstrip(".") + "일"
    return f"{hours:.1f}".rstrip("0").rstrip(".") + "시간"


def _pivot_profile(b: Bundle, paths: list[str], labels: OrderedDict, title: str) -> dict | None:
    """load/io profile — 파일 여러 개의 열을 '지표 = 행, 인스턴스 = 열' 로 뒤집는다."""
    per_inst: OrderedDict = OrderedDict()
    src = []
    for p in paths:
        rows = b.table(p)
        if rows:
            src.append(p)
        for r in rows:
            inst = str(r.get("INSTANCE_NUMBER"))
            per_inst.setdefault(inst, {}).update({k: v for k, v in r.items() if k != "INSTANCE_NUMBER"})
    if not per_inst:
        return None
    insts = list(per_inst)
    seen = [k for k in labels if any(k in per_inst[i] for i in insts)]
    extra = [k for i in insts for k in per_inst[i] if k not in labels]
    rows = []
    for k in seen + list(OrderedDict.fromkeys(extra)):
        lab, unit = labels.get(k, (k, ""))
        rows.append([lab, unit] + [per_inst[i].get(k) for i in insts])
    cols = ["지표", "단위"] + [("전체" if i == "Total" else f"인스턴스 {i}") for i in insts]
    return p_table(title, cols, rows, src)


def _screen_overview(b: Bundle) -> tuple[dict, dict]:
    setup = _first(b.table("db/intro/setup_table"))
    report = _first(b.table("db/intro/report_table"))
    snaps = b.table("db/intro/snapshot_table")
    db = _first(b.table("db/config/database_table"))
    cur = _first(b.table("db/config/current_database_table"))
    inst = {str(r.get("INSTANCE_NUMBER")): r for r in b.table("db/config/instance_table")}
    lp = {str(r.get("INSTANCE_NUMBER")): r for r in b.table("db/summary/load_profile_table_01")}
    total = lp.get("Total") or _first(list(lp.values()))

    begin, end = _fmt_time(setup.get("BEGIN_INTERVAL_TIME")), _fmt_time(setup.get("END_INTERVAL_TIME"))
    s0 = _first(snaps)
    version = next((str(r.get("VERSION")) for r in inst.values() if r.get("VERSION")), "")
    meta = {
        "db_name": str(db.get("DB_NAME") or ""), "dbid": _ident(setup.get("DBID") or db.get("DBID")) or "", "begin": begin, "end": end,
        "instances": [str(r.get("INSTANCE_NUMBER")) for r in snaps], "version": version,
        "collector_version": str(report.get("CSV_VERSION") or ""), "collected_at": str(report.get("CSV_CREATE_TIME") or ""),
    }
    panels = [p_stats([
        {"label": "분석 구간", "value": _span(begin, end), "hint": f"{begin[5:]} ~ {end[5:]} · 스냅샷 {setup.get('BEGIN_SNAP_ID', '')}~{setup.get('END_SNAP_ID', '')}" if begin else ""},
        {"label": "스냅샷", "value": f"{s0.get('SNAP_COUNT')}개" if s0.get("SNAP_COUNT") is not None else "", "hint": f"간격 {s0.get('SNAP_INTERVAL', '')} (일 시:분)"},
        {"label": "인스턴스", "value": f"{len(snaps)}개" if snaps else "", "hint": "RAC" if len(snaps) > 1 else "단일 인스턴스"},
        {"label": "DB Time", "value": total.get("DB_TIME"), "hint": "초/초 — 구간 평균 활성 세션 수"},
        {"label": "DB CPU", "value": total.get("DB_CPU"), "hint": "초/초 — 구간 평균으로 쓴 CPU 코어 수"},
    ])]
    panels.append(p_kv("DB · 수집 정보", {
        "DB 이름": db.get("DB_NAME"), "DBID": _ident(setup.get("DBID") or db.get("DBID")), "역할": db.get("DATABASE_ROLE"), "에디션": db.get("EDITION"),
        "RAC(parallel)": db.get("PARALLEL"), "CDB": db.get("CDB"), "로그 모드": cur.get("LOG_MODE"), "Force logging": cur.get("FORCE_LOGGING"),
        "Supplemental log": cur.get("SUPPLEMENTAL_LOG_DATA_MIN"), "Block change tracking": cur.get("BCT_STATUS"),
        "수집 스크립트 버전": report.get("CSV_VERSION"), "수집 시각": report.get("CSV_CREATE_TIME"),
    }, ["db/intro/setup_table", "db/intro/report_table", "db/config/database_table", "db/config/current_database_table"]))

    if snaps:
        cols = ["인스턴스", "이름", "버전", "플랫폼", "CPU", "코어", "소켓", "메모리(GB)", "기동 시각", "첫 스냅샷", "끝 스냅샷", "스냅샷 수", "간격", "경과"]
        rows = []
        for s in snaps:
            i = inst.get(str(s.get("INSTANCE_NUMBER")), {})
            rows.append([s.get("INSTANCE_NUMBER"), i.get("INSTANCE_NAME"), i.get("VERSION"), i.get("PLATFORM_NAME"), i.get("NUM_CPUS"), i.get("NUM_CPU_CORES"),
                         i.get("NUM_CPU_SOCKETS"), i.get("PHYSICAL_MEMORY_GB"), s.get("STARTUP_TIME"), s.get("MIN_END_INTERVAL_TIME"),
                         s.get("MAX_END_INTERVAL_TIME"), s.get("SNAP_COUNT"), s.get("SNAP_INTERVAL"), s.get("ELAPSED_TIME")])
        note = "" if inst else "인스턴스 구성(이름 · 버전 · CPU · 메모리) 파일에 값이 없습니다 — 스냅샷 정보만 보입니다."
        panels.append(p_table("인스턴스", cols, rows, ["db/intro/snapshot_table", "db/config/instance_table"], note))

    for path, title in (("db/config/tablespace_table", "테이블스페이스(종류별)"), ("db/config/log_table", "리두 로그"),
                        ("db/config/memory_param_table", "메모리 파라미터"), ("db/config/memory_dyn_comp_table", "SGA 동적 구성 요소"),
                        ("db/config/current_autotask_table", "자동 작업"), ("db/config/current_scheduler_table", "유지보수 윈도우")):
        rows = b.table(path)
        f = b.files.get(path)
        if rows and any(v is not None for r in rows for k, v in r.items() if k != "INSTANCE_NUMBER"):
            panels.append(p_table(title, f["header"], [[r.get(h) for h in f["header"]] for r in rows], [path]))

    params, psrc = [], []
    for n in range(1, 10):
        path = f"db/config/parameter_{n:02d}_table"
        rows = b.table(path)
        if rows:
            psrc.append(path)
        params += [[r.get("PARAMETER_NAME"), r.get("INSTANCE_NUMBER"), r.get("VALUE")] for r in rows]
    if params:
        filled = sum(1 for r in params if r[2] is not None)
        note = "" if filled else "파라미터 이름만 있고 값이 비어 있습니다(수집한 DB 가 값을 내주지 않았습니다)."
        panels.append(p_table("주요 파라미터", ["파라미터", "인스턴스", "값"], params, psrc, note))
    return {"id": "overview", "label": "개요", "pickers": [], "panels": panels}, meta


def _screen_load(b: Bundle) -> dict:
    panels: list[dict] = []
    merged: dict = {}
    for n in range(1, 6):
        for r in b.table(f"db/summary/load_profile_table_{n:02d}"):
            if str(r.get("INSTANCE_NUMBER")) == "Total":
                merged.update(r)
    if merged:
        def st(key, label):
            lab, unit = LOAD_PROFILE.get(key, (key, ""))
            return {"label": label or lab, "value": merged.get(key), "hint": unit}
        panels.append(p_stats([st("DB_TIME", "DB Time"), st("DB_CPU", "DB CPU"), st("USER_CALLS", ""), st("EXECUTE_COUNT", ""),
                               st("PARSE_COUNT_HARD", ""), st("SESSION_LOGICAL_READS", ""), st("PHYSICAL_READS", ""), st("REDO_SIZE_MB", "")]))
    tables: list[dict] = []
    charts: list[dict] = []
    t = _pivot_profile(b, [f"db/summary/load_profile_table_{n:02d}" for n in range(1, 6)], LOAD_PROFILE, "Load Profile(구간 평균)")
    if t:
        tables.append(t)
    t = _pivot_profile(b, [f"db/summary/io_profile_table_{n:02d}" for n in range(1, 4)], IO_PROFILE, "I/O Profile(구간 평균)")
    if t:
        tables.append(t)
    for path, title, note in (
        ("db/summary/instance_cpu_table", "인스턴스 CPU", "TOTAL_CPU = (DB CPU + Background CPU) ÷ 전체 CPU 시간 · BUSY_CPU = ÷ busy 시간 · DB_TIME_RSC_MGR = Resource Manager 대기 ÷ DB Time (모두 %)"),
        ("db/os/cpu_table", "OS CPU(구간 평균, %)", ""), ("db/os/memory_table", "OS 메모리", "PHYSICAL_MEMORY · VM_IN/OUT 은 GB, 나머지는 %"),
        ("db/activity/db_table", "활동 요약", ""),
    ):
        rows = b.table(path)
        f = b.files.get(path)
        if rows:
            tables.append(p_table(title, f["header"], [[r.get(h) for h in f["header"]] for r in rows], [path], note))

    groups_with_data = []
    for path, title, unit, group in LOAD_CHARTS:
        labels, series = b.chart(path)
        s = [{"name": k, "data": v} for k, v in series.items()]
        if labels and _has_values(s):
            charts.append(p_line(title, labels, s, unit, [path], tags={"group": group}))
            if group not in groups_with_data:
                groups_with_data.append(group)
    panels += charts + tables        # 시계열을 고르는 줄 바로 아래에 차트가 오게 — 표는 그 뒤
    pickers = []
    if groups_with_data:
        pickers.append({"key": "group", "label": "시계열", "options": [{"value": g, "label": lab} for g, lab in LOAD_GROUPS if g in groups_with_data]})
    return {"id": "load", "label": "부하", "pickers": pickers, "panels": panels}


def _inst_picker(insts: list[str]) -> list[dict]:
    return [{"key": "inst", "label": "인스턴스", "options": [{"value": i, "label": _inst_label(i)} for i in insts]}] if len(insts) > 1 else []


def _screen_wait(b: Bundle) -> dict:
    insts = sorted(set(b.insts("db/event/system_class_table") + b.insts("db/event/system_top_event_table") + b.insts("db/event/system_class_chart")))
    panels: list[dict] = []
    for i in insts:
        tag = {"inst": i}
        path = f"db/event/system_class_chart_inst_{i}"
        labels, series = b.chart(path)
        s = [{"name": k, "data": v, "color": WAIT_COLOR.get(k)} for k, v in series.items() if any(x for x in v)]
        if labels and s:
            panels.append(p_line("Wait class 별 시간", labels, s, "초/스냅샷", [path], stacked=True, wide=True, tags=tag,
                                 note="스냅샷 구간마다 쓴 시간(초). DB CPU 는 대기가 아니라 CPU 를 쓴 시간이다."))
        path = f"db/event/system_class_table_inst_{i}"
        rows = b.table(path)
        if rows:
            panels.append(p_table("Wait class", ["Wait class", "대기 횟수", "대기 시간(초)", "평균(ms)", "DB Time 대비 %"],
                                  [[r.get("WAIT_CLASS"), r.get("TOTAL_WAITS"), r.get("TIME_WAITED"), r.get("AVG_WAITED_MS"), r.get("DB_TIME_RATIO")] for r in rows],
                                  [path], tags=tag))
        tpath = f"db/event/system_top_event_table_inst_{i}"
        top = b.table(tpath)
        cpath = f"db/event/system_top_event_chart_inst_{i}"
        labels, series = b.chart(cpath)
        if labels and series:
            names = [str(r.get("EVENT_NAME")) for r in top]
            s = []
            for n, (k, v) in enumerate(series.items()):
                name = names[n] if n < len(names) else k        # Top N = 표의 N 번째 행
                if any(x for x in v):
                    s.append({"name": name, "data": v, "color": WAIT_COLOR.get(name)})
            if s:
                panels.append(p_line("Top 이벤트 추이(foreground)", labels, s, "초/스냅샷", [cpath, tpath], wide=True, tags=tag))
        if top:
            panels.append(p_table("Top 이벤트(foreground)", ["이벤트", "대기 횟수", "대기 시간(초)", "평균(ms)", "DB Time 대비 %", "Wait class"],
                                  [[r.get("EVENT_NAME"), r.get("TOTAL_WAITS_FG"), r.get("TIME_WAITED_FG"), r.get("AVG_WAITED_MS"), r.get("DB_TIME_RATIO"), r.get("WAIT_CLASS")] for r in top],
                                  [tpath], tags=tag))
        kpath = f"db/event/system_key_event_table_inst_{i}"
        key = b.table(kpath)
        if key:
            panels.append(p_table("주요 I/O · 커밋 이벤트", ["이벤트", "대기 횟수", "대기 시간(초)", "평균(ms)", "DB Time 대비 %", "Wait class"],
                                  [[r.get("EVENT_NAME"), r.get("TOTAL_WAITS"), r.get("TIME_WAITED"), r.get("AVG_WAITED_MS"), r.get("DB_TIME_RATIO"), r.get("WAIT_CLASS")] for r in key],
                                  [kpath], tags=tag, note="값이 0 이어도 보이는 고정 목록(단일 블록 읽기 · 스마트 스캔 · direct path · 로그 쓰기 등)."))

    # 이벤트별 추이 — 평균 대기(ms) · 횟수 · 시간. 계열은 인스턴스
    measures = [("avg", "평균 대기(ms)", "ms"), ("waits", "대기 횟수", "회/스냅샷"), ("waited", "대기 시간(초)", "초/스냅샷")]
    seen_measure = []
    for kind, lst in (("top", "db/event/system_top_event_chart"), ("key", "db/event/system_key_event_chart")):
        for r in b.table(lst):
            num, name = r.get("ROWNUM"), r.get("EVENT_NAME")
            if not isinstance(num, int):
                continue
            for m, _lab, unit in measures:
                path = f"db/system_event_chart/system_{kind}_event_{num:02d}_{m}_chart"
                labels, series = b.chart(path)
                s = [{"name": k, "data": v} for k, v in series.items()]
                if labels and any(x for d in s for x in d["data"] if x):
                    panels.append(p_line(str(name), labels, s, unit, [path], tags={"measure": m}))
                    if m not in seen_measure:
                        seen_measure.append(m)
    pickers = _inst_picker(insts)
    if seen_measure:
        pickers.append({"key": "measure", "label": "이벤트별 추이", "options": [{"value": m, "label": lab} for m, lab, _u in measures if m in seen_measure]})
    return {"id": "wait", "label": "대기", "pickers": pickers, "panels": panels}


def _screen_sql(b: Bundle) -> dict:
    insts = sorted({i for key, *_ in SQL_METRICS for i in b.insts(f"db/sql/{key}_table")})
    panels: list[dict] = []
    metrics_with_data = []
    appear: dict = defaultdict(lambda: defaultdict(dict))     # inst → sql_id → {기준 라벨: 순위}
    text: dict = {}
    for key, label, unit, extra in SQL_METRICS:
        col_label = {**_T, **extra}
        for i in insts:
            tag = {"inst": i, "metric": key}
            tpath, cpath = f"db/sql/{key}_table_inst_{i}", f"db/sql/{key}_chart_inst_{i}"
            rows = b.table(tpath)
            labels, series = b.chart(cpath)
            f = b.files.get(tpath)
            if rows:
                if key not in metrics_with_data:
                    metrics_with_data.append(key)
                for rank, r in enumerate(rows, start=1):
                    sid = str(r.get("SQL_ID"))
                    appear[i][sid][label] = rank
                    text.setdefault(sid, r.get("SQL_TEXT"))
                panels.append(p_table(f"Top SQL — {label}", [col_label.get(h, h) for h in f["header"]],
                                      [[r.get(h) for h in f["header"]] for r in rows], [tpath], tags=tag))
            s = [{"name": k, "data": v} for k, v in series.items()]
            if labels and _has_values(s):
                panels.append(p_line(f"SQL 별 추이 — {label}", labels, s, unit, [cpath], wide=True, tags=tag))
    for i in insts:
        multi = sorted(((sid, m) for sid, m in appear[i].items() if len(m) > 1), key=lambda x: (-len(x[1]), min(x[1].values())))
        if multi:
            rows = [[sid, len(m), " · ".join(f"{k} {v}위" for k, v in sorted(m.items(), key=lambda kv: kv[1])), text.get(sid)] for sid, m in multi]
            panels.insert(0, p_table("여러 기준에 겹쳐 나오는 SQL", ["SQL ID", "기준 수", "기준별 순위", "SQL(앞 30자)"], rows,
                                     [f"db/sql/*_table_inst_{i}"], tags={"inst": i},
                                     note="기준마다 상위 10개만 들어 있다. 여러 기준에 같이 나오는 SQL 이 먼저 볼 대상이다."))
    pickers = _inst_picker(insts)
    if metrics_with_data:
        pickers.append({"key": "metric", "label": "기준", "options": [{"value": k, "label": lab} for k, lab, _u, _e in SQL_METRICS if k in metrics_with_data]})
    return {"id": "sql", "label": "Top SQL", "pickers": pickers, "panels": panels}


def _screen_memory(b: Bundle) -> dict:
    panels: list[dict] = []
    for path, title, note in (
        ("db/summary/memory_stats_table", "메모리 요약", "MEMORY · SGA · PGA 는 GB, DB_MEMORY_RATIO = (SGA + PGA) ÷ 물리 메모리 %"),
        ("db/summary/shared_pool_stats_table", "Shared Pool", "MEMORY_USAGE = 사용률 % · SQL_OVER_ONCE = 두 번 이상 실행된 SQL 비율 % · MEMORY_OVER_ONCE = 그 SQL 이 차지한 메모리 비율 %"),
        ("db/advisory/pga_summary_table", "PGA 요약", "CACHE_HIT = PGA cache hit % · WA_GB = 작업 영역에서 처리한 양(GB) · WA_EXTRA_GB = 디스크로 넘친 추가 처리량(GB)"),
        ("db/advisory/pga_stats_table", "PGA 통계", ""), ("db/advisory/mttr_table", "MTTR", ""),
    ):
        rows = b.table(path)
        f = b.files.get(path)
        if rows and any(v is not None for r in rows for k, v in r.items() if k != "INSTANCE_NUMBER"):
            panels.append(p_table(title, f["header"], [[r.get(h) for h in f["header"]] for r in rows], [path], note))
    charts = [
        ("db/sysmetric_summary_chart/pga_gb_avg_chart", "PGA 할당량", "GB", False, ""),
        ("db/sysmetric_summary_chart/temp_gb_avg_chart", "Temp 사용량", "GB", False, ""),
        ("db/sysstat_chart/workarea_memory_mb_chart", "Workarea 메모리", "MB", False, ""),
        ("db/advisory/sga_target_01_chart", "SGA Target Advisory — 크기", "GB", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/sga_target_02_chart", "SGA Target Advisory — 예상 물리 읽기 배율", "배", True, "x = 지금 크기 대비 배율. 1 보다 작으면 읽기가 준다"),
        ("db/advisory/buffer_pool_01_chart", "Buffer Pool Advisory — 크기", "GB", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/buffer_pool_02_chart", "Buffer Pool Advisory — 예상 물리 읽기 배율", "배", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/shared_pool_01_chart", "Shared Pool Advisory — 크기", "GB", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/shared_pool_02_chart", "Shared Pool Advisory — 파스 시간 절감 배율", "배", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/pga_01_chart", "PGA Target Advisory — 크기", "GB", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/pga_02_chart", "PGA Target Advisory — 예상 cache hit", "%", True, "x = 지금 크기 대비 배율"),
        ("db/advisory/pga_histogram_01_chart", "작업 영역 실행 — 전체", "회", True, "x = 작업 영역 크기 구간"),
        ("db/advisory/pga_histogram_02_chart", "작업 영역 실행 — optimal", "회", True, "메모리 안에서 끝난 실행"),
        ("db/advisory/pga_histogram_03_chart", "작업 영역 실행 — one-pass", "회", True, "디스크를 한 번 거친 실행"),
        ("db/advisory/pga_histogram_04_chart", "작업 영역 실행 — multi-pass", "회", True, "디스크를 여러 번 거친 실행 — 0 이 아니면 PGA 가 모자란다"),
        ("db/advisory/mttr_chart", "MTTR Advisory — 예상 쓰기 배율", "배", True, ""),
    ]
    for path, title, unit, bar, note in charts:
        labels, series = b.chart(path)
        s = [{"name": k, "data": v} for k, v in series.items()]
        if labels and _has_values(s):
            panels.append(p_line(title, labels, s, unit, [path], note=note, bar=bar))
    return {"id": "memory", "label": "메모리", "pickers": [], "panels": panels}


def _screen_ash(b: Bundle) -> dict:
    insts = sorted(set(b.insts("db/ash/class_chart") + b.insts("db/ash/ash_sql_table")))
    panels: list[dict] = []
    for i in insts:
        tag = {"inst": i}
        path = f"db/ash/class_chart_inst_{i}"
        labels, series = b.chart(path)
        s = [{"name": k, "data": v, "color": WAIT_COLOR.get(k)} for k, v in series.items() if any(x for x in v)]
        if labels and s:
            panels.append(p_line("활성 세션(ASH)", labels, s, "세션", [path], stacked=True, wide=True, tags=tag,
                                 note="10분 구간의 평균 활성 세션 수. AWR 에 남은 ASH 는 10초에 한 번 뜬 표본이라 짧은 대기는 빠질 수 있다."))
        path = f"db/ash/ash_sql_table_inst_{i}"
        rows = b.table(path)
        if rows:
            panels.append(p_table("SQL × 실행계획 줄 × 이벤트", ["SQL ID", "Plan hash", "실행 수", "SQL %", "계획 줄", "오퍼레이션", "줄 %", "이벤트", "이벤트 %"],
                                  [[r.get("SQL_ID"), _ident(r.get("SQL_PLAN_HASH_VALUE")), r.get("SQL_EXEC_COUNT"), r.get("SQL_RATIO"), r.get("SQL_PLAN_LINE_ID"),
                                    r.get("SQL_PLAN_OPERATION"), r.get("PLAN_RATIO"), r.get("EVENT"), r.get("EVENT_RATIO")] for r in rows],
                                  [path], tags=tag, note="% 는 구간 전체 ASH 표본 대비. 상위 10줄만 들어 있다."))
    return {"id": "ash", "label": "ASH", "pickers": _inst_picker(insts), "panels": panels}


def _inventory(b: Bundle) -> dict:
    """받은 것과 빈칸 — 영역별 파일 수 · 값이 있는 파일 · 머리줄만 있는 파일 · 아직 화면이 없는 파일."""
    rows = []
    for prefix, label in AREAS:
        paths = [p for p in b.files if p.startswith(prefix + "/") or p == prefix]
        if not paths:
            continue
        with_data = [p for p in paths if b.files[p]["rows"]]
        unused = [p for p in with_data if p not in b.used]
        rows.append([label, len(paths), len(with_data), len(paths) - len(with_data), len(unused)])
    known = tuple(p + "/" for p, _ in AREAS)
    other = [p for p in b.files if not p.startswith(known)]
    if other:
        rows.append(["그 밖", len(other), sum(1 for p in other if b.files[p]["rows"]), sum(1 for p in other if not b.files[p]["rows"]),
                     sum(1 for p in other if b.files[p]["rows"] and p not in b.used)])
    return p_table("받은 것과 빈칸", ["영역", "파일", "값 있음", "머리줄만", "값은 있는데 아직 화면이 없는 파일"], rows, [],
                   note="머리줄만 있는 파일은 수집한 DB 에 그 정보가 없었다는 뜻이다(예: Exadata 가 아니면 셀 파일이 비어 있다).")


def build_view(files: dict[str, dict]) -> dict:
    """파일 묶음 → 화면 정의. 값이 없는 화면은 뺀다(개요는 항상 둔다)."""
    b = Bundle(files)
    overview, meta = _screen_overview(b)
    screens = [overview, _screen_load(b), _screen_wait(b), _screen_sql(b), _screen_memory(b), _screen_ash(b)]
    overview["panels"].append(_inventory(b))
    exa = [p for p in files if p.startswith("exa/")]
    meta.update({
        "files": len(files), "files_with_data": sum(1 for f in files.values() if f["rows"]),
        "exa_files": len(exa), "exa_files_with_data": sum(1 for p in exa if files[p]["rows"]),
        "kind": "csvzip", "parser_basis": PARSER_BASIS, "verified_note": VERIFIED_NOTE,
        "version_mismatch": bool(meta["collector_version"]) and meta["collector_version"] != PARSER_BASIS,
    })
    return {"meta": meta, "screens": [s for s in screens if s["id"] == "overview" or s["panels"]]}


def parse_bundle(data: bytes) -> dict:
    return build_view(read_bundle(data))
