"""⑥ DB성능관리 › 2.진단결과 — 규칙으로 판정한다(2026-12-05, 구축 3단계). LLM 을 거치지 않는다.

「1.분석」 이 읽은 값(AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과)에 규칙을 돌려 진단결과를 만든다. 사람이 채택 · 기각 · 직접 추가한다(화면).

- **정기 점검 = 규칙 전부**(`run_rules`) — 양호 · 주의 · 문제. 자료가 없으면 「판정하지 못함」 이고 양호로 치지 않는다.
  그 시스템에 해당하지 않는 규칙(인스턴스 하나인 DB 의 RAC 규칙, 셀이 없는 시스템의 셀 규칙)은 내지 않는다.
- **급한 분석 = 두 구간 좁히기**(`narrow`) — 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정. 재료는 「두 구간 비교」 와 같다(app/perf_awrcmp.py).
- **기준값은 데이터다**(`CRITERIA`) — 선(주의 · 문제)마다 출처 · 어디서 온 기준 · 검증 상태, 규칙마다 기준 버전 · 필요한 자료. 이 저장소의 기준은
  Oracle 공식 문서와 일반 지식(미검증)뿐이다 — 받은 자료(옛 보고서 · 교육 자료)에서 온 기준과 그 근거는 저장소 밖 참고-KMS 의
  `library/판정기준.json` 에 있고(app/perf_criteria.py), 이 Mac 에서 온 요청은 그것을 덮어쓴 기준 한 벌로 판정한다(`use_criteria` · `crit`, 2026-12-06).
  규칙 함수는 `CRITERIA` 를 바로 읽지 않는다 — 늘 `crit(규칙)`.
- **EXAchk 는 다시 판정하지 않는다** — EXAchk 의 판정을 그대로 한 줄로 모으고, 보고서에 올릴 항목은 사람이 고른다(`exachk_picks`).

진단결과 하나 = {id, rule, area, name, verdict, title, facts, table?, criterion, needs, advice, report_advice?, kms?, why?, link, step?}.
서버는 남기지 않는다 — 화면 정의에 실려 브라우저로 가고, 채택 · 기각은 브라우저가 들고 있다.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import NamedTuple

from app.perf_awrcmp import _clamp, _period, default_ranges
from app.perf_awrexa import PASSTHRU_REASONS, exa_db_signal, exa_stat, no_smart_scan
from app.perf_awrset import AwrSet, _db_time_s, _dur, wait_classes
from app.perf_sar import BUCKET_S, CELL, DB, SarSet, _cell_cpu_key, _dt, _p95, _stat

VERDICT = {"bad": "문제", "warn": "주의", "ok": "양호", "na": "판정하지 못함"}
_RANK = {"bad": 0, "warn": 1, "ok": 2, "na": 3}
AREAS = ("서버 자원", "메모리", "스토리지 서버", "DB 부하", "대기", "SQL", "구성", "Exadata", "EXAchk")
STEPS = {1: "부하와 시간 구성", 2: "대기 이벤트", 3: "SQL", 4: "바뀐 설정"}
_STEP_LIST = [{"no": k, "label": v} for k, v in STEPS.items()]      # 화면이 찾은 것이 없는 단계도 "없음" 으로 적게

GENERAL = "일반 지식"
VERIFIED, OLD, UNVERIFIED = "검증됨", "옛 자료 기준", "미검증"
DOC_CPU = ("Oracle Database 2 Day + Performance Tuning Guide (19c) — 평균 활성 세션 차트의 CPU 선: CPU 가 이 선에 닿으면 인스턴스가 "
           "호스트 CPU 를 100% 쓰고, 선 위의 세션은 기다리는 세션이다")
DOC_REDO = "Oracle Database Performance Tuning Guide (19c) — 온라인 리두 로그 크기: 로그 전환은 많아야 20분에 한 번"
SRC_AWR = "Oracle AWR 리포트 — 리포트가 스스로 정상 범위를 벗어났다고 표시한 셀 · 디스크"
SRC_EXACHK = "EXAchk 의 판정 그대로(이 앱이 다시 판정하지 않는다)"
ORIGIN_DOC, ORIGIN_GIVEN, ORIGIN_SITE, ORIGIN_TOOL = "Oracle 문서", "받은 자료", "그 시스템의 평소 값", "도구의 판정"
ORIGINS = (ORIGIN_DOC, ORIGIN_GIVEN, ORIGIN_SITE, GENERAL, ORIGIN_TOOL)      # 어디서 온 기준인가 — 원칙 7 의 순서(검증 상태와 따로 단다)
RULES_NOTE = ("기준은 Oracle 공식 문서와 일반 지식(미검증)이다 — 선마다 출처 · 어디서 온 기준 · 검증 상태를 단다. 받은 자료에서 온 기준과 그 근거는 "
              "참고-KMS 의 판정 기준에 있고, 이 Mac 에서는 그것을 덮어써 판정한다. 판정은 규칙이 하고 확정은 사람이 한다.")

MIN_HOUR_S = 1800          # 「가장 바쁜 1시간」 — 30분 넘게 받은 시간만 센다(가장자리의 몇 분이 튀어 오르지 않게)
TOP_SQL_FINDINGS = 3
NARROW_EVENTS = 3
NARROW_SQL = 5
MIN_GROWTH = 0.05          # 두 구간의 DB Time 차이가 이보다 작으면(평균 활성 세션) 늘어난 몫으로 좁히지 않는다


# ── 기준 ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Line:
    level: str             # warn · bad
    value: float
    source: str
    status: str
    op: str = ">="         # ">=" · ">"
    key: str = "v"         # 이 선이 보는 값(규칙 하나가 둘을 볼 때 — 하드 파스의 횟수 · 시간 몫)
    label: str = ""        # 그 값의 이름(둘을 볼 때만)
    origin: str = ""       # 어디서 온 기준인가 — ORIGINS 중 하나

    def hit(self, v: float | None) -> bool:
        return v is not None and (v > self.value if self.op == ">" else v >= self.value)


@dataclass(frozen=True)
class Crit:
    name: str              # 규칙 이름 — 화면 · 보고서
    area: str
    measure: str           # 무엇을 어떻게 재나
    unit: str
    lines: tuple[Line, ...]
    basis: str             # 기준 버전 — 그 기준이 전제한 DB · 장비 · 도구
    needs: str             # 필요한 자료
    note: str = ""         # 판정의 단서

    def judge(self, **vals: float | None) -> str:
        """값 → ok · warn · bad. 모든 값이 None 이면 na."""
        if all(v is None for v in vals.values()):
            return "na"
        level = "ok"
        for ln in self.lines:
            if ln.hit(vals.get(ln.key)):
                level = ln.level if level == "ok" or ln.level == "bad" else level
        return level

    def keys(self) -> dict[str, str]:
        """이 규칙의 선이 보는 값 → 그 이름. 값이 하나면 {"v": ""}(선이 코드에 없는 규칙도)."""
        return {ln.key: ln.label for ln in self.lines} or {"v": ""}

    def to_dict(self) -> dict:
        st = {ln.status for ln in self.lines}
        status = "" if not self.lines else UNVERIFIED if UNVERIFIED in st else OLD if OLD in st else VERIFIED
        return {"name": self.name, "measure": self.measure, "unit": self.unit, "basis": self.basis, "status": status, "note": self.note,
                "lines": [{"level": ln.level, "label": ln.label, "op": "≥" if ln.op == ">=" else ">", "value": ln.value, "source": ln.source, "status": ln.status,
                           "origin": ln.origin, "key": ln.key} for ln in self.lines]}


def _g(level: str, value: float, why: str = "", **kw) -> Line:
    """일반 지식의 선 — 미검증."""
    return Line(level, value, GENERAL + (f" — {why}" if why else ""), UNVERIFIED, origin=GENERAL, **kw)


CRITERIA: dict[str, Crit] = {
    # 서버 자원
    "host_cpu": Crit("DB 서버 CPU", "서버 자원", "가장 바쁜 1시간의 평균 CPU 사용률(100 − idle)", "%",
                     (_g("warn", 70, "순간 부하를 받을 여유를 남긴다"), _g("bad", 85)), "OS 공통", "sar.sh 로그(DB 서버) — 없으면 AWR 리포트의 Host CPU"),
    "runq": Crit("실행 대기열", "서버 자원", "가장 바쁜 1시간의 평균 실행 대기열 ÷ CPU 수", "배",
                 (_g("warn", 1, "대기열이 CPU 수보다 길면 CPU 를 기다리는 프로세스가 있다"), _g("bad", 2)), "Linux sar -q",
                 "sar.sh 로그(DB 서버 runq) + CPU 수(sar.sh 의 cnt 열 또는 AWR 리포트의 CPUs)"),
    "node_skew": Crit("DB 서버끼리 CPU 쏠림", "서버 자원", "DB 서버마다 수집 기간 평균 CPU 사용률의 최대 ÷ 최소", "배",
                      (_g("warn", 1.5, "RAC 는 노드끼리 부하를 나눠야 한 노드가 먼저 차지 않는다"), _g("bad", 2)), "RAC",
                      "sar.sh 로그(DB 서버 둘 이상)", note="두 노드의 차이가 10%p 미만이면 양호로 본다(둘 다 한가한 경우)"),
    # 메모리
    "swap": Crit("스왑 사용", "메모리", "스왑 사용률(스왑 전체 대비)의 최대", "%",
                 (_g("warn", 1, "DB 서버는 스왑을 쓰지 않게 메모리를 잡는다"), _g("bad", 10)), "Linux", "sar.sh 로그(DB 서버 swap)"),
    "mem_real": Crit("메모리 실사용률", "메모리", "실사용 메모리((전체 − free − inactive) ÷ 전체)의 최대", "%",
                     (_g("warn", 90), _g("bad", 95)), "Linux", "sar.sh 로그(DB 서버 real)"),
    "sga_pga": Crit("SGA + PGA 대 호스트 메모리", "메모리", "AWR 리포트의 '% Host Mem used for SGA+PGA'(구간 끝 값)의 최대", "%",
                    (_g("warn", 80, "OS · 클러스터웨어 · 다른 프로세스 몫을 남긴다"), _g("bad", 90)), "19c AWR", "AWR 리포트(Memory Statistics)"),
    # 스토리지 서버
    "cell_cpu": Crit("스토리지 서버 CPU", "스토리지 서버", "셀마다 가장 바쁜 1시간의 평균 CPU 사용률", "%",
                     (_g("warn", 70), _g("bad", 85)), "Exadata · sar.sh", "sar.sh 로그(스토리지 서버)"),
    "cell_io": Crit("스토리지 서버 디스크 사용률", "스토리지 서버", "셀마다 가장 바쁜 1시간의 디스크 평균 %util(Disk · Flash 따로)", "%",
                    (_g("warn", 60, "사용률이 높으면 I/O 가 줄을 선다"), _g("bad", 80)), "Exadata · sar.sh", "sar.sh 로그(스토리지 서버 Disk · Flash I/O)"),
    "cell_skew": Crit("셀끼리 쏠림", "스토리지 서버", "셀마다 수집 기간 평균(CPU · Disk %util)의 최대 ÷ 평균", "배",
                      (_g("warn", 1.5, "ASM 은 셀 전체에 고르게 나눠 쓴다 — 한 셀만 바쁘면 그 셀을 본다"), _g("bad", 2)), "Exadata",
                      "sar.sh 로그(스토리지 서버 둘 이상)", note="셀끼리 차이가 10%p 미만이면 양호로 본다"),
    # DB 부하
    "db_cpu": Crit("DB CPU 대 호스트 CPU", "DB 부하", "가장 바쁜 1시간의 DB CPU(초당) ÷ 호스트 CPU 수 — 100% 면 호스트 CPU 를 다 쓴다", "%",
                   (_g("warn", 70), Line("bad", 85, GENERAL + " · 100% 의 뜻은 " + DOC_CPU, UNVERIFIED, origin=GENERAL)), "19c AWR", "AWR 리포트(Load Profile · Host)"),
    "aas": Crit("평균 활성 세션 대 CPU 수", "DB 부하", "가장 바쁜 1시간의 평균 활성 세션 ÷ 호스트 CPU 수", "배",
                (Line("warn", 1, DOC_CPU, VERIFIED, origin=ORIGIN_DOC), _g("bad", 2)), "19c", "AWR 리포트(Load Profile · Host)"),
    "inst_skew": Crit("인스턴스끼리 DB Time 쏠림", "DB 부하", "모든 인스턴스가 있는 구간의 DB Time 합계 — 최대 ÷ 최소", "배",
                      (_g("warn", 2),), "RAC", "AWR 리포트(인스턴스 둘 이상)",
                      note="서비스를 노드에 나눠 둔 것일 수 있어 문제로는 올리지 않는다 — 의도한 배치면 기각한다"),
    "hard_parse": Crit("하드 파스", "DB 부하", "가장 바쁜 1시간의 하드 파스(초당) · 하드 파스 시간이 DB Time 에서 차지하는 몫", "",
                       (_g("warn", 10, key="rate", label="초당"), _g("bad", 100, key="rate", label="초당"),
                        _g("warn", 5, key="share", label="DB Time 몫 %"), _g("bad", 15, key="share", label="DB Time 몫 %")),
                       "19c AWR", "AWR 리포트(Load Profile · Time Model)"),
    "logons": Crit("로그온", "DB 부하", "가장 바쁜 1시간의 로그온(초당)", "/초",
                   (_g("warn", 1, "접속은 비싸다 — 커넥션 풀을 쓴다"), _g("bad", 10)), "19c AWR", "AWR 리포트(Load Profile)"),
    # 대기
    "wait_mix": Crit("대기 구성", "대기", "CPU 를 뺀 가장 큰 대기 클래스가 DB Time 에서 차지하는 몫(수집 기간 전체, 포그라운드)", "%",
                     (_g("warn", 40),), "19c AWR", "AWR 리포트(Foreground Wait Class)",
                     note="업무 성격(대량 읽기 등)에 따라 달라 문제로는 올리지 않는다"),
    "contention": Crit("경합 대기", "대기", "Application · Concurrency · Configuration 대기가 DB Time 에서 차지하는 몫", "%",
                       (_g("warn", 5, "락 · 래치 · 설정 대기는 줄일 수 있는 시간이다"), _g("bad", 15)), "19c AWR", "AWR 리포트(Foreground Wait Class)"),
    "cluster": Crit("RAC 블록 주고받기", "대기", "Cluster 대기(gc …)가 DB Time 에서 차지하는 몫", "%",
                    (_g("warn", 10), _g("bad", 25)), "RAC · 19c AWR", "AWR 리포트(Foreground Wait Class, 인스턴스 둘 이상)"),
    "commit": Crit("커밋 대기", "대기", "log file sync 의 평균 대기", "ms",
                   (_g("warn", 5), _g("bad", 20)), "19c AWR", "AWR 리포트(Foreground Wait Events)",
                   note="log file sync 가 DB Time 의 1% 미만이면 양호로 본다"),
    # SQL
    "top_sql": Crit("SQL 한 건에 몰린 시간", "SQL", "SQL 한 건의 경과시간 합계가 DB Time 합계에서 차지하는 몫(수집 기간 전체)", "%",
                    (_g("warn", 20, "한 SQL 에 몰린 시간은 튜닝 효과가 크다"), _g("bad", 50)), "19c AWR", "AWR 리포트(SQL ordered by Elapsed Time)"),
    # 구성
    "log_switch": Crit("리두 로그 전환", "구성", "가장 많은 1시간의 로그 전환 횟수(log switches (derived))", "회/시간",
                       (Line("warn", 3, DOC_REDO, VERIFIED, op=">", origin=ORIGIN_DOC), _g("bad", 12, "5분에 한 번")), "19c", "AWR 리포트(Thread Activity)"),
    # Exadata
    "exa_passthru": Crit("스마트 스캔 Passthru", "Exadata", "스마트 스캔이 돈 리포트의 오프로드 대상 바이트 중 Passthru(셀이 거르지 않고 블록째 넘긴 것)의 몫",
                         "%", (_g("warn", 10, "Passthru 만큼 거르는 일이 DB 서버로 돌아온다"), _g("bad", 30)), "19c Exadata AWR",
                         "AWR 리포트(Instance Activity Stats 의 cell … 통계)", note="11.2 리포트에는 이 통계가 없다"),
    "exa_outlier": Crit("셀 · 디스크 이상치", "Exadata", "AWR 의 이상치 표에 셀 · 디스크 이름이 찍힌 구간 수", "구간",
                        (Line("warn", 1, SRC_AWR, UNVERIFIED, origin=ORIGIN_TOOL),), "19c Exadata AWR", "AWR 리포트(Exadata 구역의 outlier 표)",
                        note="이상치 줄의 실제 모양은 아직 확인하지 못했다(합성 표본으로만)"),
    "exa_smart_wait": Crit("스마트 스캔 대기", "Exadata", "인스턴스마다 cell smart table scan 의 평균 대기(포그라운드, 수집 기간 전체)", "ms",
                           (), "19c Exadata AWR", "AWR 리포트(Foreground Wait Events)",
                           note="그 대기가 DB Time 의 1% 미만이면 양호로 본다. 선은 코드에 없다 — 받은 자료에서만 온 기준이라 참고-KMS 의 판정 기준에 선을 두면 판정한다"),
    # EXAchk
    "exachk": Crit("EXAchk 점검", "EXAchk", "EXAchk 의 판정 — CRITICAL · FAIL 은 문제, WARNING 은 주의", "개",
                   (Line("warn", 1, SRC_EXACHK, VERIFIED, key="warn", label="WARNING", origin=ORIGIN_TOOL),
                    Line("bad", 1, SRC_EXACHK, VERIFIED, key="bad", label="CRITICAL · FAIL", origin=ORIGIN_TOOL)), "EXAchk 22.1", "EXAchk 결과(zip)"),
    # 급한 분석 — 두 구간 좁히기
    "n_load": Crit("부하 변화", "두 구간", "문제 구간의 평균 활성 세션 ÷ 정상 구간", "배", (_g("warn", 1.2), _g("bad", 1.5)), "19c AWR", "AWR 리포트(두 구간)"),
    "n_class": Crit("늘어난 시간의 구성", "두 구간", "늘어난 DB Time 중 이 클래스의 몫", "%", (_g("warn", 20), _g("bad", 50)), "19c AWR",
                    "AWR 리포트(두 구간의 Foreground Wait Class)"),
    "n_event": Crit("늘어난 대기 이벤트", "두 구간", "늘어난 대기 시간 중 이 이벤트의 몫", "%", (_g("warn", 10), _g("bad", 30)), "19c AWR",
                    "AWR 리포트(두 구간의 Foreground Wait Events)"),
    "n_sql": Crit("늘어난 SQL", "두 구간", "늘어난 SQL 경과시간 중 이 SQL 의 몫 · 건당 경과시간의 배수 · 정상 구간에 없던 SQL 의 DB Time 몫", "",
                  (_g("warn", 10, key="share", label="늘어난 몫 %"), _g("bad", 30, key="share", label="늘어난 몫 %"),
                   _g("warn", 2, key="per", label="건당 배수"), _g("warn", 1, key="new", label="정상 구간에 없던 SQL 의 DB Time 몫 %")),
                  "19c AWR", "AWR 리포트(두 구간의 SQL ordered by Elapsed Time)",
                  note="건당 배수 · 새 SQL 은 문제 구간 DB Time 의 1% 이상인 SQL 만 본다"),
    "n_params": Crit("바뀐 설정", "두 구간", "두 구간 사이에 값이 달라진 초기화 파라미터 수", "개", (_g("warn", 1),), "19c AWR",
                     "AWR 리포트(두 구간의 init.ora Parameters)"),
}
NARROW_RULES = ("n_load", "n_class", "n_event", "n_sql", "n_params")

ADVICE = {
    "host_cpu": "가장 바쁜 시간대의 Top SQL(CPU 순)과 배치 · 백업 일정을 같이 본다 — CPU 를 많이 쓰는 SQL 을 줄이거나 시간대를 나눈다. "
                "매일 같은 시간에 오르면 그 시간의 일을 옮길 수 있는지 보고, 그래도 모자라면 증설을 검토한다.",
    "runq": "CPU 를 기다리는 프로세스가 있던 시간이다 — DB 서버 CPU 가 오른 시간과 같은지 보고, 그 시간의 Top SQL(CPU 순)과 병렬 처리 정도를 줄인다.",
    "node_skew": "한 노드에 일이 몰렸다 — 서비스가 노드에 어떻게 배치됐는지(선호 · 가용 인스턴스), 배치 작업이 한 노드에서만 도는지 본다. 의도한 배치면 기각한다.",
    "swap": "스왑이 쓰였다면 메모리가 모자란 순간이 있었다 — SGA · PGA 크기, HugePages 설정, DB 밖 프로세스의 메모리를 본다. 사용률이 계속 오르면 누수를 의심한다.",
    "mem_real": "실사용 메모리가 거의 찼다 — PGA 사용량(정렬 · 해시)과 세션 수, SGA 크기를 본다. 스왑이 같이 오르면 문제가 커진다.",
    "sga_pga": "SGA + PGA 가 호스트 메모리의 대부분이다 — OS · 클러스터웨어 · 다른 인스턴스 몫이 남는지 보고, PGA 한도(pga_aggregate_limit)와 HugePages 를 확인한다.",
    "cell_cpu": "셀 CPU 가 높으면 셀이 스마트 스캔을 다 처리하지 못하고 DB 서버로 넘긴다(Passthru) — 그 시간대의 오프로드 대상 SQL 과 압축 풀기(HCC)를 본다.",
    "cell_io": "디스크가 바쁜 시간은 I/O 가 줄을 선다 — Flash Cache 가 받아야 할 읽기가 디스크로 갔는지, 그 시간대의 대량 읽기 · 백업 · ASM 리밸런스를 본다.",
    "cell_skew": "셀 하나에 일이 몰렸다 — 그 셀의 디스크 · Flash 상태(경고 · 교체 이력), ASM 리밸런스, 셀끼리 구성이 다른지 본다.",
    "db_cpu": "인스턴스가 호스트 CPU 의 대부분을 쓴다 — Top SQL(CPU 순)을 튜닝하고, 그 시간대의 병렬 처리 정도를 본다.",
    "aas": "CPU 수보다 많은 세션이 동시에 일한 시간이다 — 그 시간의 시간 구성(「대기」 화면)에서 무엇을 기다렸는지 본다.",
    "inst_skew": "인스턴스 하나에 DB Time 이 몰렸다 — 서비스 배치를 확인하고, 의도한 배치면 기각한다.",
    "hard_parse": "하드 파스가 많다 — 바인드 변수를 쓰지 않는 SQL(리터럴 SQL)을 찾아 바인드로 바꾼다. 「Top SQL」 에 실행 1회짜리 비슷한 SQL 이 많은지 본다. "
                  "cursor_sharing 은 마지막 수단이다.",
    "logons": "접속이 잦다 — 응용이 요청마다 접속 · 끊기를 하는지 보고 커넥션 풀을 쓴다. 리스너 로그로 어느 응용인지 찾는다.",
    "wait_mix": "DB Time 의 큰 몫이 한 대기 클래스다 — 「대기」 화면에서 그 클래스의 이벤트를 보고, 그 대기를 만드는 SQL 을 찾는다. 업무 성격(대량 읽기 등)이면 기각한다.",
    "contention": "락 · 래치 · 설정 대기는 줄일 수 있는 시간이다 — 이벤트 이름으로 원인을 가른다(enq: TX 행 잠금 · library cache · buffer busy …). "
                  "「참고-KMS」 의 대기 이벤트 항목을 본다.",
    "cluster": "노드끼리 블록을 주고받는 시간이 크다 — 같은 블록을 여러 노드에서 고치는 SQL(시퀀스 · 오른쪽 끝 인덱스 · 작은 핫 테이블)을 찾아 "
               "서비스를 노드별로 나누거나 파티셔닝을 검토한다.",
    "commit": "커밋 대기가 길다 — 리두 로그를 쓰는 장치의 쓰기 지연(log file parallel write)과 커밋 횟수(트랜잭션/초)를 본다. 루프 안의 잦은 커밋을 줄인다.",
    "top_sql": "이 SQL 의 실행계획과 건당 시간을 본다(「SQL 추적」). 실행 횟수가 많으면 호출을 줄이고, 건당이 길면 계획 · 인덱스를 본다.",
    "log_switch": "로그 전환이 잦다 — 온라인 리두 로그를 키워 피크에도 20분 넘게 한 번 전환되게 한다(그룹은 넷 이상). 잦은 전환은 체크포인트를 잦게 해 I/O 를 바쁘게 한다.",
    "exa_passthru": "셀이 스마트 스캔을 받아 놓고 거르지 못해 블록째 DB 서버로 넘겼다 — 그만큼 거르는 일을 DB 서버 CPU 가 한다. 「Exadata」 화면에서 "
                    "까닭(셀 서버가 넘기지 못함 · 사용자 설정 · 시간대 업그레이드)을 보고, 셀 CPU 가 높던 시간과 맞춰 본다.",
    "exa_outlier": "AWR 이 정상 범위를 벗어났다고 표시한 셀 · 디스크다 — 그 셀의 경고(alert history)와 디스크 상태를 확인한다.",
    "exa_smart_wait": "스마트 스캔 한 번을 기다리는 시간이 길다 — 그 시간대의 셀 CPU · 디스크 사용률(스토리지 서버)과 Passthru 를 같이 보고, "
                      "오프로드 대상 SQL 이 한꺼번에 몰렸는지(「Exadata」 의 대기 · SQL) 본다.",
    "exachk": "「EXAchk 항목 고르기」 에서 보고서에 올릴 항목을 고르고 중요도와 서비스 중 조치 가능 여부를 정한다.",
    "n_load": "문제 구간에 DB Time 이 늘었다 — 아래 순서(시간 구성 → 대기 이벤트 → SQL)로 늘어난 몫을 따라간다.",
    "n_class": "늘어난 DB Time 의 큰 몫이 이 클래스다 — 다음 단계(대기 이벤트)에서 어느 이벤트인지 본다.",
    "n_event": "이 대기가 늘었다 — 다음 단계(SQL)에서 이 대기를 만드는 SQL 을 찾는다. 「참고-KMS」 에서 이벤트의 뜻과 흔한 원인을 본다.",
    "n_params": "두 구간 사이에 바뀐 설정이다 — 변경 이력과 문제가 시작된 시각을 맞춰 본다.",
}


# 2.진단결과 → 참고-KMS — 제목이 이 이름과 같은 항목으로 잇는다(사전 항목의 제목은 Oracle 이 쓰는 이름 그대로). 항목의 대상(좁히기의 대기 이벤트)과
# 규칙이 데이터에서 고른 이름(경합 대기의 큰 이벤트)도 같이 본다. 판정 기준의 see(사람이 고른 항목)가 먼저다
NAMES = {
    "commit": ("log file sync", "log file parallel write"),
    "cluster": ("gc cr block 2-way", "gc current block 2-way", "gc buffer busy acquire", "gc buffer busy release", "gc cr block busy", "gc current block busy"),
    "hard_parse": ("cursor_sharing",),
    "log_switch": ("log file switch completion", "log file switch (checkpoint incomplete)"),
    "exa_passthru": ("cell smart table scan",),
    "exa_smart_wait": ("cell smart table scan",),
}
KMS_LINKS = 6


# ── 기준 한 벌 — 코드의 기준에 참고-KMS 의 판정 기준을 덮어쓴 것 ─────────────────

@dataclass(frozen=True, eq=False)
class Criteria:
    """규칙이 쓰는 기준 한 벌 — 코드의 기준(`CRITERIA` · `ADVICE`)에 참고-KMS 의 판정 기준을 덮어쓴 것(app/perf_criteria.py 가 만든다).
    key = 이 기준 한 벌의 열쇠(표본을 만들어 두는 자리 — 코드의 기준이면 "code"), rev = 판정 기준 파일의 판(없으면 "")."""
    crit: dict
    advice: dict = field(default_factory=dict)          # 규칙 → 바꾼 앱 권고
    report_advice: dict = field(default_factory=dict)   # 규칙 → 바꾼 보고서 권고
    memo: dict = field(default_factory=dict)            # 규칙 → 엔지니어의 메모(화면에만)
    see: dict = field(default_factory=dict)             # 규칙 → [(항목 코드, 제목)]
    titles: dict = field(default_factory=dict)          # 이름(casefold) → [(항목 코드, 제목)] — 제목이 그 이름인 항목
    changed: frozenset = frozenset()                    # 선 · 기준 버전을 바꾼 규칙
    rev: str = ""
    key: str = "code"

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other) -> bool:
        return isinstance(other, Criteria) and other.key == self.key


CODE = Criteria(CRITERIA)        # 코드의 기준 그대로 — 운영 VM · 라이브러리가 없는 곳 · 이 Mac 밖에서 온 요청
_ACTIVE: ContextVar[Criteria] = ContextVar("perf_criteria", default=CODE)


@contextmanager
def use_criteria(c: Criteria | None):
    """이 안에서 도는 규칙은 기준 한 벌 c 로 판정한다(None = 코드의 기준). 요청마다 정한다 — 스레드 안에서 부른다(asyncio.to_thread 의 함수 안)."""
    tok = _ACTIVE.set(c or CODE)
    try:
        yield
    finally:
        _ACTIVE.reset(tok)


def active() -> Criteria:
    return _ACTIVE.get()


def crit(rule: str) -> Crit:
    """지금 기준 한 벌의 그 규칙."""
    return _ACTIVE.get().crit[rule]


def _kms_links(cur: Criteria, rule: str, target: str, names) -> list[dict]:
    """항목 → 참고-KMS — 판정 기준이 고른 같이 볼 항목, 그리고 제목이 대상 · 이름과 같은 항목(라이브러리가 있는 곳에서만)."""
    out: dict[str, str] = {}
    for code, title in cur.see.get(rule, ()):
        out.setdefault(code, title)
    for n in (target, *names, *NAMES.get(rule, ())):
        for code, title in cur.titles.get((n or "").strip().casefold(), ()):
            out.setdefault(code, title)
    return [{"code": k, "title": v} for k, v in list(out.items())[:KMS_LINKS]]


# ── 진단결과 한 건 ────────────────────────────────────────────────────

def _finding(rule: str, verdict: str, title: str, facts=(), *, target: str = "", table: tuple[list, list] | None = None,
             advice: str | None = None, why: str = "", link: dict | None = None, step: int | None = None, names=()) -> dict:
    cur = _ACTIVE.get()
    c = cur.crit[rule]
    criterion = c.to_dict()
    if rule in cur.changed:
        criterion["changed"] = True          # 참고-KMS 에서 바꾼 기준
    if cur.memo.get(rule):
        criterion["memo"] = cur.memo[rule]
    shown = verdict in ("warn", "bad")
    out = {"id": f"{rule}:{target}" if target else rule, "rule": rule, "area": c.area, "name": c.name, "verdict": verdict, "title": title,
           "facts": [[str(a), str(b)] for a, b in facts if b not in (None, "")], "criterion": criterion, "needs": c.needs,
           "advice": (cur.advice.get(rule) or (ADVICE.get(rule, "") if advice is None else advice)) if shown else "", "link": link or {}}
    if shown and cur.report_advice.get(rule):
        out["report_advice"] = cur.report_advice[rule]
    if kms := _kms_links(cur, rule, target, names):
        out["kms"] = kms
    if table and table[1]:
        out["table"] = {"columns": table[0], "rows": table[1]}
    if verdict == "na":
        out["why"] = why
    if step:
        out["step"] = step
        out["step_label"] = STEPS[step]
    return out


def _na(rule: str, why: str) -> dict:
    return _finding(rule, "na", f"{crit(rule).name} — 자료가 없어 판정하지 못함", why=why)


def _worst(levels) -> str:
    levels = [x for x in levels if x != "na"]
    return min(levels, key=lambda x: _RANK[x]) if levels else "na"


def _n(v, nd: int = 1, unit: str = "") -> str:
    return "—" if v is None else f"{v:,.{nd}f}{unit}"


def _short(host: str) -> str:
    return (host or "").lower().split(".")[0]


# ── 시간 칸 ───────────────────────────────────────────────────────────

def _sar_hours(node, key: str) -> list[tuple[int, float]]:
    """노드 하나의 열 하나 — 시(0~)마다 평균(표본 가중). 30분 넘게 받은 시간만(없으면 받은 시간 전부)."""
    acc: dict[int, list[float]] = {}
    for b, agg in node.buckets.items():
        keys = agg[0]
        if key not in keys:
            continue
        i = keys.index(key)
        a = acc.setdefault(b * BUCKET_S // 3600, [0.0, 0.0, 0.0])
        a[0] += agg[2][i]
        a[1] += agg[1]
        a[2] += 1
    need = MIN_HOUR_S // BUCKET_S
    full = [(h, a[0] / a[1]) for h, a in acc.items() if a[1] and a[2] >= need]
    return sorted(full or [(h, a[0] / a[1]) for h, a in acc.items() if a[1]])


def _hour_label(h: int) -> str:
    return _dt(h * 3600).strftime("%m-%d %H시")


class _Peak(NamedTuple):
    """가장 바쁜 1시간 — 값 · 그 시간 · 1시간 칸 전부의 값(선을 몇 번 넘었나를 센다)."""
    v: float
    at: str
    vals: tuple


def _over(pk: _Peak, rule: str, key: str = "v", scale: float = 1.0) -> str:
    """주의 선을 넘은 1시간 칸 수 — 「n / 전체」. 한 번 튄 것인지 늘 그런 것인지를 가른다."""
    ln = next((x for x in crit(rule).lines if x.level == "warn" and x.key == key), None)
    return "" if ln is None else f"{sum(1 for x in pk.vals if ln.hit(x * scale))} / {len(pk.vals)}"


def _sar_peak(node, key: str) -> _Peak | None:
    hours = _sar_hours(node, key)
    if not hours:
        return None
    h, v = max(hours, key=lambda x: x[1])
    return _Peak(v, _hour_label(h), tuple(x for _, x in hours))


def _awr_hours(s: AwrSet, inst: int, fn, count: bool = False) -> list[tuple[str, float]]:
    """인스턴스 하나의 값을 1시간 칸으로. 리포트 간격이 1시간보다 짧으면 그 시간의 리포트를 모은다(초당 값은 시간 가중 평균, `count` 면
    횟수의 합 ÷ 시간 — 시간당). 1시간 이상이면 리포트 한 장이 한 칸이다."""
    short = bool(s.timed and s.interval and s.interval < 55)
    name = dict(zip(s.slots, s.labels, strict=True))
    acc: dict[str, list[float]] = {}
    for slot, r in sorted(s.at[inst].items()):
        v = fn(r)
        sec = _dur(r)
        if v is None or not sec:
            continue
        key = slot[:13] + ":00" if short else name[slot]
        a = acc.setdefault(key, [0.0, 0.0])
        a[0] += v if count else v * sec
        a[1] += sec
    out = []
    for k, (num, sec) in acc.items():
        if short and sec < MIN_HOUR_S:
            continue
        out.append((k, num / (sec / 3600) if count else num / sec))
    return out


def _awr_peak(s: AwrSet, inst: int, fn, count: bool = False) -> _Peak | None:
    hours = _awr_hours(s, inst, fn, count)
    if not hours:
        return None
    k, v = max(hours, key=lambda x: x[1])
    return _Peak(v, k[5:16] if s.timed and len(k) >= 16 else k, tuple(x for _, x in hours))


def _slot_label(s: AwrSet, slot: str) -> str:
    """시간 자리 → 화면의 짧은 이름(시각이면 월-일 시:분, 아니면 스냅샷 번호)."""
    return slot[5:16] if s.timed else dict(zip(s.slots, s.labels, strict=True)).get(slot, slot)


def _lp(r: dict, prefix: str):
    return next((v for k, v in r["load"].items() if k.lower().startswith(prefix)), None)


# ── 규칙 실행 ─────────────────────────────────────────────────────────

@dataclass
class _Ctx:
    awr: AwrSet | None
    sar: SarSet | None
    checks: list[dict] | None
    dbs: list = field(default_factory=list)
    cells: list = field(default_factory=list)

    def __post_init__(self):
        self.dbs = self.sar.of(DB) if self.sar else []
        self.cells = self.sar.of(CELL) if self.sar else []
        reps = self.awr.reports if self.awr else []
        self.exadata = bool(self.cells) or any(r.get("exadata") or exa_db_signal(r) for r in reps) \
            or any(c.get("target") == "스토리지 서버" for c in self.checks or [])
        self.rac = bool(self.awr and len(self.awr.insts) > 1) or len(self.dbs) > 1 or any((r.get("rac") or "").startswith("Y") for r in reps)

    def host_of(self, inst: int) -> str:
        r = next(iter(self.awr.at[inst].values()))
        return r["host"] or self.awr.inst_name(inst)


def _host_cpu(c: _Ctx) -> dict:
    cr = crit("host_cpu")
    if c.dbs:
        rows, levels = [], []
        for n in c.dbs:
            pk, st = _sar_peak(n, "cpu"), _stat(n, "cpu")
            if pk is None:
                continue
            lv = cr.judge(v=pk[0])
            levels.append((lv, pk[0], n.name))
            rows.append([n.name, _n(pk[0], 1, "%"), pk[1], _over(pk, "host_cpu"), _n(st and st["avg"], 1, "%"), _n(_p95(n), 0, "%"), VERDICT[lv]])
        if rows:
            v = _worst(x[0] for x in levels)
            top = max(levels, key=lambda x: x[1])
            warn = next((ln.value for ln in cr.lines if ln.level == "warn"), None)       # 글에 선을 박지 않는다 — 참고-KMS 가 바꿀 수 있다
            title = f"DB 서버 CPU — 가장 바쁜 1시간에 {top[2]} {top[1]:.1f}%" + (f" (모든 노드가 주의 선 {warn:g}% 아래)" if v == "ok" and warn is not None else "")
            return _finding("host_cpu", v, title, [("근거", "sar.sh 5분 칸을 1시간으로 모은 평균")],
                            table=(["DB 서버", "가장 바쁜 1시간 평균", "그 시간", "주의 선을 넘은 시간", "수집 기간 평균", "표본의 95%", "판정"], rows), link={"screen": "host"})
    if c.awr:
        rows, levels = [], []
        for i in c.awr.insts:
            pk = _awr_peak(c.awr, i, lambda r: r["host_busy"])
            if pk is None:
                continue
            lv = cr.judge(v=pk[0])
            levels.append((lv, pk[0], c.host_of(i)))
            rows.append([c.host_of(i), _n(pk[0], 1, "%"), pk[1], _over(pk, "host_cpu"), VERDICT[lv]])
        if rows:
            v = _worst(x[0] for x in levels)
            top = max(levels, key=lambda x: x[1])
            return _finding("host_cpu", v, f"DB 서버 CPU — 가장 바쁜 1시간에 {top[2]} {top[1]:.1f}% (AWR 의 Host CPU)",
                            [("근거", "AWR 리포트의 Host CPU(100 − %Idle) — sar.sh 로그를 넣으면 5분 단위로 더 촘촘히 본다")],
                            table=(["호스트", "가장 바쁜 1시간 평균", "그 시간", "주의 선을 넘은 시간", "판정"], rows), link={"screen": "os"})
    return _na("host_cpu", "sar.sh 로그(DB 서버)도 AWR 리포트도 없다")


def _cpu_count(c: _Ctx, node) -> tuple[float | None, str]:
    st = _stat(node, "core_cnt")
    if st and st["avg"] and st["avg"] > 0:
        return st["avg"], "sar.sh 의 cnt 열"
    if c.awr:
        by_host = {}
        for r in c.awr.reports:
            if r["cpus"]:
                by_host.setdefault(_short(r["host"]), r["cpus"])
        if _short(node.name) in by_host:
            return by_host[_short(node.name)], "AWR 리포트의 CPUs(같은 호스트)"
        vals = set(by_host.values())
        if len(vals) == 1:
            return vals.pop(), "AWR 리포트의 CPUs(모든 호스트가 같다)"
    return None, ""


def _runq(c: _Ctx) -> dict:
    if not c.dbs:
        return _na("runq", "sar.sh 로그(DB 서버)가 없다")
    cr = crit("runq")
    rows, levels, nocount, hows = [], [], [], []
    for n in c.dbs:
        pk = _sar_peak(n, "runq")
        if pk is None:
            continue
        cpus, how = _cpu_count(c, n)
        if not cpus:
            nocount.append(n.name)
            continue
        ratio = pk[0] / cpus
        lv = cr.judge(v=ratio)
        levels.append((lv, ratio, n.name))
        hows.append(how)
        rows.append([n.name, _n(pk[0], 1), pk[1], f"{cpus:g}", _n(ratio, 2), _over(pk, "runq", scale=1 / cpus), VERDICT[lv]])
    if not rows:
        return _na("runq", "CPU 수를 모른다 — sar.sh 에 cnt 열이 없고 AWR 리포트에서도 찾지 못했다" if nocount else "sar.sh 로그에 runq 열이 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding("runq", v, f"실행 대기열 — 가장 바쁜 1시간에 CPU 수의 {top[1]:.2f}배 ({top[2]})",
                    [("CPU 수", " · ".join(dict.fromkeys(hows))), ("CPU 수를 몰라 뺀 노드", ", ".join(nocount))],
                    table=(["DB 서버", "가장 바쁜 1시간 평균 runq", "그 시간", "CPU 수", "÷ CPU 수", "주의 선을 넘은 시간", "판정"], rows), link={"screen": "host"})


def _awr_host_avgs(c: _Ctx) -> list[tuple[str, float]]:
    """AWR 의 Host CPU — 호스트마다 수집 기간 평균(리포트 시간 가중)."""
    acc: dict[str, list[float]] = {}
    for i in c.awr.insts if c.awr else []:
        for r in c.awr.at[i].values():
            if r["host_busy"] is not None and _dur(r):
                a = acc.setdefault(c.host_of(i), [0.0, 0.0])
                a[0] += r["host_busy"] * _dur(r)
                a[1] += _dur(r)
    return [(h, a[0] / a[1]) for h, a in acc.items() if a[1]]


def _node_skew(c: _Ctx) -> dict | None:
    src = "sar.sh 로그(DB 서버)의 CPU 사용률"
    avgs = [(n.name, st["avg"]) for n in c.dbs if (st := _stat(n, "cpu"))]
    if len(avgs) < 2:
        avgs, src = _awr_host_avgs(c), "AWR 리포트의 Host CPU(리포트 시간으로 가중한 평균)"
    if len(avgs) < 2:
        return _na("node_skew", "DB 서버 둘 이상의 CPU 값이 없다(sar.sh 로그도 AWR 리포트도)") if c.rac else None
    hi, lo = max(avgs, key=lambda x: x[1]), min(avgs, key=lambda x: x[1])
    ratio = hi[1] / lo[1] if lo[1] > 0 else None
    v = "ok" if hi[1] - lo[1] < 10 else crit("node_skew").judge(v=ratio if ratio is not None else 99.0)
    rows = [[name, _n(a, 1, "%")] for name, a in sorted(avgs, key=lambda x: -x[1])]
    return _finding("node_skew", v, f"DB 서버끼리 CPU — {hi[0]} {hi[1]:.1f}% 대 {lo[0]} {lo[1]:.1f}%" + (f" ({ratio:.1f}배)" if ratio else ""),
                    [("차이", f"{hi[1] - lo[1]:.1f}%p"), ("근거", src)], table=(["DB 서버", "수집 기간 평균 CPU"], rows),
                    link={"screen": "host" if c.dbs else "os"})


def _swap_mem(c: _Ctx, rule: str, key: str, what: str) -> dict:
    if not c.dbs:
        return _na(rule, "sar.sh 로그(DB 서버)가 없다")
    cr = crit(rule)
    rows, levels = [], []
    for n in c.dbs:
        st = _stat(n, key)
        if not st:
            continue
        lv = cr.judge(v=st["max"])
        at = _dt(st["max_at"]).strftime("%m-%d %H:%M") if st.get("max_at") is not None else ""
        levels.append((lv, st["max"], n.name))
        rows.append([n.name, _n(st["max"], 1, "%"), at, _n(st["avg"], 1, "%"), VERDICT[lv]])
    if not rows:
        return _na(rule, f"이 판의 sar.sh 로그에는 {what} 열이 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding(rule, v, f"{cr.name} — 가장 높을 때 {top[2]} {top[1]:.1f}%",
                    table=(["DB 서버", "최대", "그때", "수집 기간 평균", "판정"], rows), link={"screen": "host"})


def _sga_pga(c: _Ctx) -> dict:
    if not c.awr:
        return _na("sga_pga", "AWR 리포트가 없다")
    cr = crit("sga_pga")
    rows, levels = [], []
    for i in c.awr.insts:
        vals = [(r["mem"].get("% Host Mem used for SGA+PGA"), slot) for slot, r in c.awr.at[i].items()]
        vals = [x for x in vals if x[0] is not None]
        if not vals:
            continue
        mx = max(vals)
        r0 = next(iter(c.awr.at[i].values()))
        lv = cr.judge(v=mx[0])
        levels.append((lv, mx[0], c.host_of(i)))
        rows.append([c.awr.inst_name(i), c.host_of(i), _n(mx[0], 1, "%"), _slot_label(c.awr, mx[1]), _n(r0["mem_gb"], 0, " GB"), VERDICT[lv]])
    if not rows:
        return _na("sga_pga", "AWR 리포트에 Memory Statistics 표가 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding("sga_pga", v, f"SGA + PGA — 가장 높을 때 호스트 메모리의 {top[1]:.1f}% ({top[2]})",
                    table=(["인스턴스", "호스트", "최대", "그 구간", "호스트 메모리", "판정"], rows), link={"screen": "os"})


def _cell_cpu(c: _Ctx) -> dict | None:
    if not c.cells:
        return _na("cell_cpu", "sar.sh 로그에 스토리지 서버 구역이 없다") if c.exadata else None
    key = _cell_cpu_key(c.cells)
    cr = crit("cell_cpu")
    rows, levels = [], []
    for n in c.cells:
        pk, st = _sar_peak(n, key), _stat(n, key)
        if pk is None:
            continue
        lv = cr.judge(v=pk[0])
        levels.append((lv, pk[0], n.name))
        rows.append([n.name, _n(pk[0], 1, "%"), pk[1], _over(pk, "cell_cpu"), _n(st and st["avg"], 1, "%"), VERDICT[lv]])
    if not rows:
        return _na("cell_cpu", "스토리지 서버의 CPU 값이 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    facts = [("열", "이 판의 sar.sh 는 셀 CPU 를 user % 로만 적는다(sys · wait 빠짐)")] if key == "cpu_usr" else []
    return _finding("cell_cpu", v, f"스토리지 서버 CPU — 가장 바쁜 1시간에 {top[2]} {top[1]:.1f}%", facts,
                    table=(["셀", "가장 바쁜 1시간 평균", "그 시간", "주의 선을 넘은 시간", "수집 기간 평균", "판정"], rows), link={"screen": "cell"})


def _cell_io(c: _Ctx) -> dict | None:
    if not c.cells:
        return _na("cell_io", "sar.sh 로그에 스토리지 서버 구역이 없다") if c.exadata else None
    cr = crit("cell_io")
    rows, levels = [], []
    for n in c.cells:
        for dev, key in (("Disk", "dsk_avg"), ("Flash", "fls_avg")):
            pk, st = _sar_peak(n, key), _stat(n, key)
            if pk is None:
                continue
            lv = cr.judge(v=pk[0])
            levels.append((lv, pk[0], f"{n.name} {dev}"))
            rows.append([n.name, dev, _n(pk[0], 1, "%"), pk[1], _over(pk, "cell_io"), _n(st and st["avg"], 1, "%"), VERDICT[lv]])
    if not rows:
        return _na("cell_io", "이 판의 sar.sh 로그에는 디스크 평균 %util(avg%) 열이 없다 — 모델 대비 사용률(MB% · tps%)만 있는 판은 아직 판정하지 않는다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding("cell_io", v, f"스토리지 서버 디스크 — 가장 바쁜 1시간에 {top[2]} {top[1]:.1f}%",
                    table=(["셀", "장치", "가장 바쁜 1시간 평균 %util", "그 시간", "주의 선을 넘은 시간", "수집 기간 평균", "판정"], rows), link={"screen": "cell"})


def _cell_skew(c: _Ctx) -> dict | None:
    if len(c.cells) < 2:
        return None
    key = _cell_cpu_key(c.cells)
    rows, levels = [], []
    for what, k in (("CPU", key), ("Disk %util", "dsk_avg")):
        avgs = [(n.name, st["avg"]) for n in c.cells if (st := _stat(n, k))]
        if len(avgs) < 2:
            continue
        mean = sum(a for _, a in avgs) / len(avgs)
        hi = max(avgs, key=lambda x: x[1])
        lo = min(avgs, key=lambda x: x[1])
        ratio = hi[1] / mean if mean > 0 else None
        lv = "ok" if hi[1] - lo[1] < 10 else crit("cell_skew").judge(v=ratio)
        levels.append((lv, ratio or 0, f"{what} {hi[0]}"))
        rows.append([what, hi[0], _n(hi[1], 1, "%"), _n(mean, 1, "%"), _n(ratio, 2), VERDICT[lv]])
    if not rows:
        return _na("cell_skew", "셀 둘 이상의 CPU · 디스크 값이 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    title = f"셀끼리 쏠림 — 셀 평균의 {top[1]:.2f}배 ({top[2]})" if v != "ok" else f"셀끼리 쏠림 — 가장 바쁜 셀도 셀 평균의 {top[1]:.2f}배"
    return _finding("cell_skew", v, title,
                    table=(["무엇", "가장 바쁜 셀", "그 셀의 평균", "셀 평균", "최대 ÷ 평균", "판정"], rows), link={"screen": "cell"})


def _per_inst(c: _Ctx, rule: str, fn, title_fn, *, count: bool = False, unit_fmt=lambda v: _n(v, 2), cpus: bool = False, link: str = "load") -> dict:
    """인스턴스마다 가장 바쁜 1시간의 값 → 판정(가장 나쁜 인스턴스)."""
    if not c.awr:
        return _na(rule, "AWR 리포트가 없다")
    cr = crit(rule)
    rows, levels = [], []
    for i in c.awr.insts:
        pk = _awr_peak(c.awr, i, fn, count)
        if pk is None:
            continue
        lv = cr.judge(v=pk[0])
        levels.append((lv, pk[0], c.awr.inst_name(i)))
        row = [c.awr.inst_name(i), unit_fmt(pk[0]), pk[1], _over(pk, rule)]
        if cpus:
            row.insert(1, _n(next(iter(c.awr.at[i].values()))["cpus"], 0))
        rows.append(row + [VERDICT[lv]])
    if not rows:
        return _na(rule, "AWR 리포트에 이 값이 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    cols = ["인스턴스"] + (["CPU 수"] if cpus else []) + ["가장 바쁜 1시간", "그 시간", "주의 선을 넘은 시간", "판정"]
    return _finding(rule, v, title_fn(top), table=(cols, rows), link={"screen": link})


def _ratio_cpu(field: str, scale: float = 1.0):
    def fn(r):
        v, n = r[field], r["cpus"]
        return None if v is None or not n else v / n * scale
    return fn


def _inst_skew(c: _Ctx) -> dict | None:
    if not c.awr or len(c.awr.insts) < 2:
        return None
    s = c.awr
    common = [slot for slot in s.slots if all(slot in s.at[i] for i in s.insts)]
    tot = {i: sum(_db_time_s(s.at[i][slot]) or 0.0 for slot in common) for i in s.insts}
    if not common or not any(tot.values()):
        return _na("inst_skew", "모든 인스턴스의 리포트가 같이 있는 구간이 없다")
    hi, lo = max(tot.items(), key=lambda x: x[1]), min(tot.items(), key=lambda x: x[1])
    ratio = hi[1] / lo[1] if lo[1] > 0 else None
    v = crit("inst_skew").judge(v=ratio if ratio is not None else 99.0)
    whole = sum(tot.values())
    rows = [[s.inst_name(i), _n(t / 60, 0, "분"), _n(t / whole * 100, 1, "%")] for i, t in sorted(tot.items(), key=lambda x: -x[1])]
    return _finding("inst_skew", v, f"인스턴스끼리 DB Time — {s.inst_name(hi[0])} {_n(hi[1] / 60, 0, '분')} 대 {s.inst_name(lo[0])} {_n(lo[1] / 60, 0, '분')}" + (f" ({ratio:.1f}배)" if ratio else ""),
                    [("견준 구간", f"모든 인스턴스의 리포트가 있는 {len(common)}개 구간")], table=(["인스턴스", "DB Time 합계", "몫"], rows), link={"screen": "load"})


def _hard_parse(c: _Ctx) -> dict:
    if not c.awr:
        return _na("hard_parse", "AWR 리포트가 없다")
    cr = crit("hard_parse")
    rows, levels = [], []
    for i in c.awr.insts:
        pk = _awr_peak(c.awr, i, lambda r: _lp(r, "hard parses"))
        num = den = 0.0
        for r in c.awr.at[i].values():
            pct, dbt = r["timemodel"].get("hard parse elapsed time"), _db_time_s(r)
            if pct is not None and dbt:
                num += pct * dbt
                den += dbt
        share = num / den if den else None
        if pk is None and share is None:
            continue
        lv = cr.judge(rate=pk[0] if pk else None, share=share)
        levels.append((lv, pk[0] if pk else 0, c.awr.inst_name(i)))
        rows.append([c.awr.inst_name(i), _n(pk and pk[0], 1), pk[1] if pk else "", _over(pk, "hard_parse", "rate") if pk else "", _n(share, 1, "%"), VERDICT[lv]])
    if not rows:
        return _na("hard_parse", "AWR 리포트에 Load Profile · Time Model 표가 없다")
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding("hard_parse", v, f"하드 파스 — 가장 바쁜 1시간에 초당 {top[1]:.1f}회 ({top[2]})",
                    table=(["인스턴스", "가장 바쁜 1시간 초당", "그 시간", "주의 선을 넘은 시간(초당)", "하드 파스 시간의 DB Time 몫(기간 전체)", "판정"], rows),
                    link={"screen": "load"})


def _class_shares(c: _Ctx) -> tuple[dict[str, float], float, int, int]:
    """수집 기간 전체의 wait class 몫(% of DB Time) — 포그라운드 표(없는 리포트만 전체 표). (몫, DB Time 합, 전체 표를 쓴 장수, 쓴 장수)."""
    tot: dict[str, float] = {}
    dbt_sum = 0.0
    n_full = used = 0
    for r in c.awr.reports:
        got, how = wait_classes(r)
        dbt = _db_time_s(r)
        if not got or not dbt:
            continue
        used += 1
        n_full += how == "full"
        dbt_sum += dbt
        for cls, v in got.items():
            tot[cls] = tot.get(cls, 0.0) + v["time"]
    return ({k: v / dbt_sum * 100 for k, v in tot.items()} if dbt_sum else {}), dbt_sum, n_full, used


def _top_events(c: _Ctx, classes, n: int = 3) -> tuple[str, ...]:
    """수집 기간에 그 클래스로 가장 오래 기다린 이벤트(Top 이벤트 표의 클래스로) — 참고-KMS 로 잇는 이름."""
    tot: dict[str, float] = {}
    for r in c.awr.reports:
        for e in r["top10"]:
            if e["cls"] in classes and e["time"]:
                tot[e["event"]] = tot.get(e["event"], 0.0) + e["time"]
    return tuple(k for k, _ in sorted(tot.items(), key=lambda x: -x[1])[:n])


def _wait_rules(c: _Ctx) -> list[dict]:
    if not c.awr:
        return [_na("wait_mix", "AWR 리포트가 없다"), _na("contention", "AWR 리포트가 없다"), _na("commit", "AWR 리포트가 없다")]
    shares, dbt_sum, n_full, used = _class_shares(c)
    out = []
    note = [("근거", f"리포트 {used}장의 wait class 를 더해 DB Time 합계로 나눴다" + (f" — {n_full}장은 포그라운드 표가 없어 전체 표(백그라운드 포함)" if n_full else ""))]
    if not shares:
        out += [_na("wait_mix", "AWR 리포트에 wait class 표가 없다"), _na("contention", "AWR 리포트에 wait class 표가 없다")]
    else:
        waits = sorted(((k, v) for k, v in shares.items() if k not in ("DB CPU", "Idle")), key=lambda x: -x[1])
        rows = [[k, _n(v, 1, "%")] for k, v in sorted(shares.items(), key=lambda x: -x[1]) if v >= 0.1]
        if waits:
            top = waits[0]
            out.append(_finding("wait_mix", crit("wait_mix").judge(v=top[1]), f"대기 구성 — 가장 큰 대기는 {top[0]} (DB Time 의 {top[1]:.1f}%)",
                                note + [("DB CPU", _n(shares.get("DB CPU"), 1, "%"))], table=(["클래스", "DB Time 몫"], rows), link={"screen": "wait"},
                                names=_top_events(c, (top[0],))))
        cr = crit("contention")
        crows, levels = [], []
        for cls in ("Application", "Concurrency", "Configuration"):
            v = shares.get(cls, 0.0)
            lv = cr.judge(v=v)
            levels.append((lv, v, cls))
            crows.append([cls, _n(v, 1, "%"), VERDICT[lv]])
        lv = _worst(x[0] for x in levels)
        top = max(levels, key=lambda x: x[1])
        out.append(_finding("contention", lv, f"경합 대기 — 가장 큰 것은 {top[2]} (DB Time 의 {top[1]:.1f}%)", note,
                            table=(["클래스", "DB Time 몫", "판정"], crows), link={"screen": "wait"},
                            names=_top_events(c, ("Application", "Concurrency", "Configuration"))))
        if c.rac:
            v = shares.get("Cluster", 0.0)
            out.append(_finding("cluster", crit("cluster").judge(v=v), f"RAC 블록 주고받기 — Cluster 대기가 DB Time 의 {v:.1f}%", note, link={"screen": "wait"},
                                names=_top_events(c, ("Cluster",))))
    # 커밋 대기 — 포그라운드 이벤트 표
    t = w = 0.0
    seen = False
    for r in c.awr.reports:
        if r["fg"]:
            seen = True
        for e in r["fg"]:
            if e["event"] == "log file sync" and e["time"] is not None:
                t += e["time"]
                w += e["waits"] or 0
    if not seen:
        out.append(_na("commit", "AWR 리포트에 Foreground Wait Events 표가 없다"))
    else:
        share = t / dbt_sum * 100 if dbt_sum else None
        avg = t / w * 1000 if w else None
        if share is None or share < 1:
            out.append(_finding("commit", "ok", f"커밋 대기 — log file sync 가 DB Time 의 {_n(share, 2)}%", [("평균 대기", _n(avg, 2, "ms"))], link={"screen": "wait"}))
        else:
            out.append(_finding("commit", crit("commit").judge(v=avg), f"커밋 대기 — log file sync 평균 {_n(avg, 2)}ms (DB Time 의 {share:.1f}%)",
                                [("대기 횟수", _n(w, 0)), ("대기 시간 합계", _n(t / 60, 1, "분"))], link={"screen": "wait"}))
    return out


def _top_sql(c: _Ctx) -> list[dict]:
    if not c.awr:
        return [_na("top_sql", "AWR 리포트가 없다")]
    dbt_sum = sum(_db_time_s(r) or 0.0 for r in c.awr.reports)
    agg: dict[str, dict] = {}
    for r in c.awr.reports:
        for q in r["sql_elapsed"]:
            el = q["elapsed"] if q["elapsed"] is not None else q["value"]
            if el is None:
                continue
            a = agg.setdefault(q["sql_id"], {"el": 0.0, "ex": 0.0, "n": 0, "unf": 0, "module": q["module"], "text": q["text"], "cpu": 0.0, "cw": 0.0})
            a["el"] += el
            a["ex"] += q["execs"] or 0
            a["n"] += 1
            a["unf"] += 1 if el and not q["execs"] else 0
            if q["pct_cpu"] is not None:
                a["cpu"] += el * q["pct_cpu"] / 100
                a["cw"] += el
            a["module"] = a["module"] or q["module"]
            a["text"] = a["text"] or q["text"]
    if not agg or not dbt_sum:
        return [_na("top_sql", "AWR 리포트에 SQL ordered by Elapsed Time 표가 없다")]
    cr = crit("top_sql")
    ranked = sorted(agg.items(), key=lambda x: -x[1]["el"])
    out = []
    for sid, a in ranked[:TOP_SQL_FINDINGS]:
        share = a["el"] / dbt_sum * 100
        lv = cr.judge(v=share)
        if lv == "ok" and out:
            break
        per = a["el"] / a["ex"] if a["ex"] else None
        facts = [("모듈", a["module"]), ("SQL 앞부분", a["text"]), ("경과시간 합계", _n(a["el"] / 60, 1, "분")), ("실행 횟수", _n(a["ex"], 0)),
                 ("건당", _n(per, 3, "초") if per is not None else "끝난 실행 없음"), ("CPU 비중", _n(a["cpu"] / a["cw"] * 100 if a["cw"] else None, 0, "%")),
                 ("나온 구간", f"{a['n']}개" + (f" (그중 {a['unf']}개는 실행 0회 — 구간을 넘겨 도는 실행)" if a["unf"] else ""))]
        title = f"SQL {sid} — DB Time 의 {share:.1f}%" + (f" ({a['module']})" if a["module"] else "")
        if lv == "ok":
            title = f"SQL 한 건에 몰린 시간 — 가장 큰 SQL {sid} 도 DB Time 의 {share:.1f}%"
        out.append(_finding("top_sql", lv, title, facts, target=sid if lv != "ok" else "", link={"screen": "sqltrack", "picks": {"sql": sid}}))
        if lv == "ok":
            break
    return out


def _log_switch(c: _Ctx) -> dict:
    if not c.awr:
        return _na("log_switch", "AWR 리포트가 없다")
    rule = _per_inst(c, "log_switch", lambda r: r["log_switches"], lambda t: f"리두 로그 전환 — 가장 많은 1시간에 {t[1]:.0f}회 ({t[2]})",
                     count=True, unit_fmt=lambda v: f"{v:.0f}회")
    if rule["verdict"] == "na":
        rule["why"] = "AWR 리포트에 Thread Activity 표(log switches)가 없다"
    return rule


def _exa_passthru(c: _Ctx) -> dict | None:
    if not c.exadata:
        return None
    if not c.awr:
        return _na("exa_passthru", "AWR 리포트가 없다")
    reps = [r for r in c.awr.reports if exa_stat(r, "eligible")]
    ran = [r for r in reps if not no_smart_scan(r)]
    if not any(exa_stat(r, "passthru") is not None for r in ran):
        why = "AWR 리포트에 스마트 스캔 대상이 없다" if not reps else "스마트 스캔이 돈 리포트가 없다" if not ran else "이 판의 AWR 리포트에는 Passthru 통계가 없다(11.2)"
        return _na("exa_passthru", why)
    el = sum(exa_stat(r, "eligible") or 0 for r in ran)
    pas = sum(exa_stat(r, "passthru") or 0 for r in ran)
    share = pas / el * 100 if el else None
    v = crit("exa_passthru").judge(v=share)
    why_rows = [(lab, sum(exa_stat(r, k) or 0 for r in ran)) for k, lab in PASSTHRU_REASONS]
    top = max(why_rows, key=lambda x: x[1]) if pas else None
    facts = [("스마트 스캔 대상", _n(el / 1024 ** 3, 1, " GB")), ("Passthru", _n(pas / 1024 ** 3, 1, " GB")),
             ("가장 큰 까닭", f"{top[0]} ({top[1] / pas * 100:.0f}%)" if top and top[1] else ""),
             ("뺀 리포트", f"{len(reps) - len(ran)}장 — 대상만 세고 스마트 스캔이 돌지 않았다" if len(reps) > len(ran) else "")]
    return _finding("exa_passthru", v, f"스마트 스캔 Passthru — 대상의 {share:.1f}%", facts, link={"screen": "exadata", "picks": {"view": "smart"}})


def _exa_outlier(c: _Ctx) -> dict | None:
    if not c.exadata:
        return None
    if not c.awr:
        return _na("exa_outlier", "AWR 리포트가 없다")
    s = c.awr
    with_tables = flagged = 0
    rows = []
    for slot in s.slots:
        cell = next((s.at[i][slot]["exa"]["cell"] for i in s.insts if slot in s.at[i] and (s.at[i][slot].get("exa") or {}).get("cell")), None)
        if not cell or not cell.get("outlier_tables"):
            continue
        with_tables += 1
        outs = cell.get("outliers") or []
        if outs:
            flagged += 1
            rows += [[_slot_label(s, slot), o[0], o[2], o[3]] for o in outs[:5]]
    if not with_tables:
        return _na("exa_outlier", "AWR 리포트에 셀 · 디스크 이상치 표가 없다(그 판의 리포트에 없거나 Exadata 구역이 없다)")
    v = crit("exa_outlier").judge(v=flagged)
    title = f"셀 · 디스크 이상치 — {flagged}개 구간에 이름이 찍혔다" if flagged else f"셀 · 디스크 이상치 — 이상치 표가 있는 {with_tables}개 구간 모두 비었다"
    return _finding("exa_outlier", v, title, [("이상치 표가 있는 구간", f"{with_tables}개")],
                    table=(["구간", "표", "셀", "디스크"], rows[:20]), link={"screen": "exadata", "picks": {"view": "outlier"}})


SMART_EVENT = "cell smart table scan"
SMART_MIN_SHARE = 1.0      # 그 대기가 DB Time 의 이만큼(%) 안 되면 평균이 길어도 양호 — 몇 번 안 기다린 것


def _exa_smart_wait(c: _Ctx) -> dict | None:
    """스마트 스캔 대기 — 인스턴스마다 cell smart table scan 의 평균 대기. 선은 코드에 없다(받은 자료에서만 온 기준) — 참고-KMS 의
    판정 기준에 선이 있을 때만 낸다."""
    cr = crit("exa_smart_wait")
    if not c.exadata or not cr.lines:
        return None
    if not c.awr:
        return _na("exa_smart_wait", "AWR 리포트가 없다")
    rows, levels, seen = [], [], False
    for i in c.awr.insts:
        t = w = dbt = 0.0
        for r in c.awr.at[i].values():
            seen = seen or bool(r["fg"])
            dbt += _db_time_s(r) or 0.0
            for e in r["fg"]:
                if e["event"] == SMART_EVENT and e["time"] is not None:
                    t += e["time"]
                    w += e["waits"] or 0
        if not w:
            continue
        avg, share = t / w * 1000, (t / dbt * 100 if dbt else None)
        lv = "ok" if share is not None and share < SMART_MIN_SHARE else cr.judge(v=avg)
        levels.append((lv, avg, c.awr.inst_name(i)))
        rows.append([c.awr.inst_name(i), _n(avg, 2, "ms"), _n(w, 0), _n(t / 60, 1, "분"), _n(share, 1, "%"), VERDICT[lv]])
    link = {"screen": "exadata", "picks": {"view": "sql"}}
    if not seen:
        return _na("exa_smart_wait", "AWR 리포트에 Foreground Wait Events 표가 없다")
    if not rows:
        return _finding("exa_smart_wait", "ok", f"스마트 스캔 대기 — {SMART_EVENT} 대기 시간이 없다", link=link)
    v = _worst(x[0] for x in levels)
    top = max(levels, key=lambda x: x[1])
    return _finding("exa_smart_wait", v, f"스마트 스캔 대기 — {SMART_EVENT} 평균 {top[1]:.2f}ms ({top[2]})",
                    [("근거", f"AWR 리포트의 Foreground Wait Events — 대기 시간 합계 ÷ 대기 횟수. DB Time 의 {SMART_MIN_SHARE:g}% 가 안 되는 인스턴스는 양호로 본다")],
                    table=(["인스턴스", "평균 대기", "대기 횟수", "대기 시간 합계", "DB Time 몫", "판정"], rows), link=link)


def _exachk(c: _Ctx) -> dict:
    if not c.checks:
        return _na("exachk", "EXAchk 결과가 없다")
    n = {s: sum(1 for x in c.checks if x["status"] == s) for s in ("CRITICAL", "FAIL", "WARNING", "INFO", "PASS")}
    v = crit("exachk").judge(bad=n["CRITICAL"] + n["FAIL"], warn=n["WARNING"])
    title = f"EXAchk — CRITICAL {n['CRITICAL']} · FAIL {n['FAIL']} · WARNING {n['WARNING']}"
    return _finding("exachk", v, title, [("INFO", n["INFO"]), ("PASS", n["PASS"]), ("점검 항목", len(c.checks))], link={"screen": "exachk"})


SEVERITY = {"CRITICAL": "상", "FAIL": "중", "WARNING": "하"}


def exachk_picks(checks: list[dict] | None) -> list[dict] | None:
    """EXAchk 항목 고르기 — CRITICAL · FAIL · WARNING. 처음 고른 것(CRITICAL · FAIL)과 처음 중요도는 제안일 뿐 — 사람이 정한다."""
    if not checks:
        return None
    out = []
    for x in checks:
        if x["status"] not in SEVERITY:
            continue
        where = x["where"][:3]
        out.append({"id": x["id"], "name": x["name"], "status": x["status"], "target": x["target"],
                    "where": ", ".join(where) + (f" 외 {len(x['where']) - 3}곳" if len(x["where"]) > 3 else ""),
                    "message": x["message"][:240], "action": x["action"][:600], "suggest_pick": x["status"] in ("CRITICAL", "FAIL"),
                    "suggest_sev": SEVERITY[x["status"]]})
    return out


def run_rules(awr: AwrSet | None = None, sar: SarSet | None = None, checks: list[dict] | None = None) -> list[dict]:
    """정기 점검 — 규칙 전부. 영역 순서 · 판정이 나쁜 순."""
    c = _Ctx(awr, sar, checks)
    out: list[dict | None] = [_host_cpu(c), _runq(c), _node_skew(c),
                              _swap_mem(c, "swap", "swap", "swap"), _swap_mem(c, "mem_real", "rmem", "real"), _sga_pga(c),
                              _cell_cpu(c), _cell_io(c), _cell_skew(c)]
    out.append(_per_inst(c, "db_cpu", _ratio_cpu("cpu", 100), lambda t: f"DB CPU — 가장 바쁜 1시간에 호스트 CPU 의 {t[1]:.0f}% ({t[2]})", cpus=True,
                         unit_fmt=lambda v: _n(v, 0, "%")))
    out.append(_per_inst(c, "aas", _ratio_cpu("aas"), lambda t: f"평균 활성 세션 — 가장 바쁜 1시간에 CPU 수의 {t[1]:.2f}배 ({t[2]})", cpus=True))
    out.append(_inst_skew(c))
    out.append(_hard_parse(c))
    out.append(_per_inst(c, "logons", lambda r: _lp(r, "logons"), lambda t: f"로그온 — 가장 바쁜 1시간에 초당 {t[1]:.2f}회 ({t[2]})"))
    out += _wait_rules(c)
    out += _top_sql(c)
    out.append(_log_switch(c))
    out.append(_exa_passthru(c))
    out.append(_exa_outlier(c))
    out.append(_exa_smart_wait(c))
    out.append(_exachk(c))
    items = [f for f in out if f]
    return sorted(items, key=lambda f: (AREAS.index(f["area"]), _RANK[f["verdict"]]))


# ── 급한 분석 — 두 구간 좁히기 ─────────────────────────────────────────

def _span(inp: dict, rng: list[int]) -> str:
    s, e = inp["starts"][rng[0]], inp["ends"][rng[1]]
    return f"{s} ~ {e[11:] if s[:10] == e[:10] else e}"


def narrow(inp: dict | None, a: list[int] | None = None, b: list[int] | None = None) -> dict | None:
    """두 구간 비교의 재료 → 좁히기. a = 정상 구간, b = 문제 구간(비우면 기본 구간 — 화면과 같은 것)."""
    if not inp:
        return None
    d = inp.get("default") if isinstance(inp.get("default"), dict) else default_ranges(inp)
    n = len(inp["starts"])
    a, b = _clamp(a or d["a"], n), _clamp(b or d["b"], n)
    A, B = _period(inp, a, None), _period(inp, b, None)
    items: list[dict] = []
    link = {"screen": "compare"}
    if A["aas"] is None or B["aas"] is None:
        na = _na("n_load", "한 구간에 리포트가 없다")
        na.update(step=1, step_label=STEPS[1])
        return {"a": a, "b": b, "a_label": _span(inp, a), "b_label": _span(inp, b), "how": d.get("how", ""), "why": d.get("why", ""),
                "steps": _STEP_LIST, "items": [na]}

    # 1. 부하
    ratio = B["aas"] / A["aas"] if A["aas"] > 0 else None
    grow = B["aas"] - A["aas"]
    lp_rows = []
    for k in inp.get("lp_names", []):
        va, vb = A["lp"].get(k), B["lp"].get(k)
        if va and vb and (vb / va >= 1.5 or vb / va <= 0.67):
            lp_rows.append((abs(vb / va - 1) if vb >= va else abs(va / vb - 1), [k, _n(va, 1), _n(vb, 1), f"×{vb / va:.2f}"]))
    lp_rows = [r for _, r in sorted(lp_rows, key=lambda x: -x[0])[:6]]
    miss = len(A["missing"]) + len(B["missing"])
    facts = [("정상 구간", f"{_span(inp, a)} · 리포트 {A['reps']}장"), ("문제 구간", f"{_span(inp, b)} · 리포트 {B['reps']}장"),
             ("평균 활성 세션", f"{A['aas']:.2f} → {B['aas']:.2f} ({grow:+.2f})"), ("DB CPU(초당)", f"{_n(A['cpu'], 2)} → {_n(B['cpu'], 2)}"),
             ("빠진 리포트", f"{miss}장 — 그 인스턴스 · 구간은 값이 없다" if miss else "")]
    lv = crit("n_load").judge(v=ratio if ratio is not None else 99.0)
    title = f"부하 — 문제 구간의 평균 활성 세션이 정상 구간의 {ratio:.2f}배" if ratio else "부하 — 정상 구간에 DB Time 이 없다"
    if lv == "ok":
        title += " — 부하는 비슷하다"
        facts.append(("아래 단계", "전체 부하가 비슷해 아래 단계의 판정은 「주의」 까지만 — 늘어난 몫이 커도 늘어난 양이 작다"))
    items.append(_finding("n_load", lv, title, facts, table=(["Load Profile(초당)", "정상", "문제", "배수"], lp_rows), link=link, step=1))
    calm = lv == "ok"

    def cap(level: str) -> str:
        return "warn" if calm and level == "bad" else level

    if grow >= max(MIN_GROWTH, 0.05 * A["aas"]):
        # 1. 시간 구성 — 늘어난 몫
        deltas = {k: B["wc"].get(k, 0.0) - A["wc"].get(k, 0.0) for k in set(A["wc"]) | set(B["wc"])}
        up = sum(v for v in deltas.values() if v > 0)
        for cls, dv in sorted(deltas.items(), key=lambda x: -x[1]):
            share = dv / up * 100 if up > 0 else 0
            lv = cap(crit("n_class").judge(v=share)) if dv > 0 else "ok"
            if lv == "ok":
                break
            items.append(_finding("n_class", lv, f"시간 구성 — 늘어난 DB Time 의 {share:.0f}% 가 {cls}",
                                  [("평균 활성 세션", f"{A['wc'].get(cls, 0):.2f} → {B['wc'].get(cls, 0):.2f} ({dv:+.2f})")], target=cls, link=link, step=1))
        # 2. 대기 이벤트
        ev_d = {e: B["ev"].get(e, {}).get("t", 0.0) - A["ev"].get(e, {}).get("t", 0.0) for e in set(A["ev"]) | set(B["ev"])}
        up = sum(v for v in ev_d.values() if v > 0)
        for ev, dv in sorted(ev_d.items(), key=lambda x: -x[1])[:NARROW_EVENTS]:
            share = dv / up * 100 if up > 0 else 0
            lv = cap(crit("n_event").judge(v=share)) if dv > 0 else "ok"
            if lv == "ok":
                break
            ea, eb = A["ev"].get(ev, {}), B["ev"].get(ev, {})
            new = not ea.get("t")
            items.append(_finding("n_event", lv, f"대기 — 늘어난 대기의 {share:.0f}% 가 {ev}" + (" (정상 구간에는 없었다)" if new else ""),
                                  [("클래스", inp.get("ev_cls", {}).get(ev, "")), ("평균 활성 세션", f"{ea.get('t', 0):.3f} → {eb.get('t', 0):.3f}"),
                                   ("평균 대기", f"{_n(ea.get('avg'), 2, 'ms')} → {_n(eb.get('avg'), 2, 'ms')}"),
                                   ("대기 횟수(초당)", f"{_n(ea.get('w'), 1)} → {_n(eb.get('w'), 1)}")], target=ev, link=link, step=2))
    # 3. SQL — 늘어난 몫이 큰 것, 그리고 부하가 그대로여도 건당이 길어진 것
    q_d = {q: B["sql"].get(q, {}).get("el", 0.0) - A["sql"].get(q, {}).get("el", 0.0) for q in set(A["sql"]) | set(B["sql"])}
    up = sum(v for v in q_d.values() if v > 0)
    picked = 0
    for q, dv in sorted(q_d.items(), key=lambda x: -x[1]):
        if picked >= NARROW_SQL or dv <= 0:
            break
        qa, qb = A["sql"].get(q, {}), B["sql"].get(q, {})
        share = dv / up * 100 if up > 0 else 0
        per_x = qb["per"] / qa["per"] if qa.get("per") and qb.get("per") else None
        ex_x = qb["ex"] / qa["ex"] if qa.get("ex") and qb.get("ex") else None
        new = not qa.get("el")
        db_share = qb.get("el", 0) / B["aas"] * 100 if B["aas"] else 0.0
        heavy = db_share >= 1          # 문제 구간 DB Time 의 1% 이상
        lv = cap(crit("n_sql").judge(share=share if grow >= MIN_GROWTH else None, per=per_x if heavy else None,
                                         new=db_share if new and heavy else None))
        if lv == "ok":
            continue
        picked += 1
        info = inp.get("sql_info", {}).get(q, ["", ""])
        if new:
            kind, adv = "정상 구간에 없던 SQL", "정상 구간에 없던 SQL 이다 — 새 배포 · 새 작업인지, 그 시각에 무엇이 시작됐는지 확인한다."
        elif per_x and per_x >= 2 and (ex_x is None or 0.67 <= ex_x <= 1.5):
            kind, adv = f"실행 횟수는 비슷한데 건당 ×{per_x:.1f}", ("실행 횟수는 비슷한데 건당이 길어졌다 — 실행계획이 바뀌었는지(AWR SQL 리포트 awrsqrpt 로 "
                                                             "plan hash 를 견준다), 읽는 데이터가 늘었는지 본다.")
        elif ex_x and ex_x >= 1.5:
            kind, adv = f"실행 ×{ex_x:.1f}", "실행이 늘었다 — 호출하는 쪽(모듈)의 변화와 배치 일정을 본다."
        else:
            kind, adv = "경과시간이 늘었다", "경과시간이 늘었다 — 「두 구간 비교」 의 Top SQL 표에서 건당 · 실행 횟수 · CPU 비중을 견준다."
        facts = [("모듈", info[0]), ("SQL 앞부분", info[1]), ("경과시간(초당)", f"{qa.get('el', 0):.3f} → {qb.get('el', 0):.3f}"),
                 ("실행(초당)", f"{_n(qa.get('ex'), 3)} → {_n(qb.get('ex'), 3)}"),
                 ("건당", f"{_n(qa.get('per'), 3, '초')} → {_n(qb.get('per'), 3, '초')}"), ("CPU 비중(문제 구간)", _n(qb.get("pcpu"), 0, "%")),
                 ("늘어난 SQL 시간 중 몫", f"{share:.0f}%" if grow >= MIN_GROWTH else ""), ("문제 구간 DB Time 중 몫", f"{db_share:.1f}%")]
        items.append(_finding("n_sql", lv, f"SQL {q} — {kind}", facts, target=q, advice=adv, link=link, step=3))
    # 4. 바뀐 설정
    rows = []
    for i, name in inp["insts"]:
        pa, pb = A["params"].get(i), B["params"].get(i)
        if pa is None or pb is None:
            continue
        for k in sorted(set(pa) | set(pb)):
            if pa.get(k) != pb.get(k):
                rows.append([name, k, pa.get(k, "(기본값)"), pb.get(k, "(기본값)")])
    if rows:
        items.append(_finding("n_params", "warn", f"바뀐 설정 — 파라미터 {len({r[1] for r in rows})}개", table=(["인스턴스", "파라미터", "정상 구간", "문제 구간"], rows[:40]),
                              link=link, step=4))
    return {"a": a, "b": b, "a_label": _span(inp, a), "b_label": _span(inp, b), "how": d.get("how", ""), "why": d.get("why", ""),
            "steps": _STEP_LIST, "items": items}


def findings_view(awr: AwrSet | None = None, sar: SarSet | None = None, checks: list[dict] | None = None, cmp_in: dict | None = None) -> dict:
    """화면 정의에 싣는 진단결과 — 규칙(정기 점검) · 두 구간 좁히기(급한 분석) · EXAchk 항목 고르기. 무엇을 먼저 보일지(`suggest`)는
    두 구간이 폴더 둘 · 떨어진 묶음으로 들어왔으면 좁히기(급한 분석), 아니면 규칙."""
    nr = narrow(cmp_in) if cmp_in else None
    cur = _ACTIVE.get()
    return {"rules": run_rules(awr, sar, checks), "narrow": nr, "exachk": exachk_picks(checks),
            "suggest": "narrow" if nr and nr["how"] in ("folder", "runs") else "rules", "note": RULES_NOTE,
            # 어떤 기준으로 판정했나 — 기준을 고친 뒤 2.진단결과가 「다시 판정」 을 권한다(rev 가 다르면)
            "criteria": {"rev": cur.rev, "kms": cur.key != "code", "changed": sorted(cur.changed)}}
