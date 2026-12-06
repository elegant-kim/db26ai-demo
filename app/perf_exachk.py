"""⑥ DB성능관리 › 1.분석 — EXAchk 결과 읽기 (2026-12-04).

EXAchk(AHF 에 든 Exadata 점검 도구)는 결과를 zip 하나로 낸다. HTML 리포트가 그리는 값은 전부 그 안의 `upload/` 에 JSON 으로 있다:

    <이름>_exachk_results.json     점검 결과 — (점검, 대상) 마다 한 건. exachkID · exachkName · exachkStatus(PASS · INFO · WARNING · FAIL · CRITICAL)
                                  · exachkTargetType · NodeName · InstanceName · exachkmessage · exachkMsgDetail · 기대값 · 실제값
    exachk_summary.json            건강 점수 · 클러스터 요약 · MAA 점수표 · 인프라 구성 요약
    exachk_recommendations.json    점검마다 권고(HTML — Benefit / Impact · Risk · Action / Repair)
    exachk_metadata.json           시작 · 끝 시각 · 점수
    <이름>_exachk_exceptions.json  시간 초과 등으로 끝나지 않은 점검
    (valid_ 로 시작하는 것은 같은 내용이라 읽지 않는다)

zip 은 log · outfiles 때문에 크다(확인한 한 벌: 48MB 중 upload/ 0.8MB) — `upload/` 의 JSON 만 꺼내 읽는다.
**결과(PASS · FAIL …)는 EXAchk 의 판정을 그대로 옮긴다** — 이 화면은 다시 판정하지 않는다(판정 기준은 「2.진단결과」 단계).
DB · LLM 을 쓰지 않는다.
"""
from __future__ import annotations

import html
import json
import logging
import re
from collections import OrderedDict

from app.perf_bundle import BundleError, p_kv, p_line, p_stats, p_table

logger = logging.getLogger(__name__)

EXACHK_BASIS = "EXAchk 22.1 JSON 결과(upload/)"
EXACHK_VERIFIED_NOTE = ("EXAchk 22.1 결과 한 벌(Exadata X9M · 19c RAC, DB 서버 2대 · 스토리지 서버 3대, 결과 549건)로 확인. "
                        "다른 판은 같은 이름의 열이 있으면 읽는다")
MAX_JSON_BYTES = 64 * 1024 * 1024        # 결과 JSON 하나
DETAIL_CHARS = 8000                       # 점검 하나의 상세 출력 — 화면에 싣는 만큼(원본은 수만 자일 때가 있다)
ACTION_CHARS = 6000
SHORT_CHARS = 180

STATUSES = ("CRITICAL", "FAIL", "WARNING", "INFO", "PASS")
_RANK = {s: i for i, s in enumerate(reversed(STATUSES))}          # PASS 0 … CRITICAL 4
STATUS_COLOR = {"CRITICAL": "cat-6", "FAIL": "accent-negative", "WARNING": "accent-warm", "INFO": "accent-info", "PASS": "accent-positive"}
TARGET_LABEL = {"HOST": "서버(OS)", "STORAGE_CELL": "스토리지 서버", "RDBMS": "데이터베이스", "ASM": "ASM", "CRS": "클러스터웨어",
                "CLUSTER": "클러스터 전체", "CRS_HOME": "ORACLE_HOME", "RDBMS_HOME": "ORACLE_HOME", "ASM_HOME": "ORACLE_HOME", "": "구분 없음"}
_TARGET_ORDER = ("서버(OS)", "스토리지 서버", "데이터베이스", "ASM", "클러스터웨어", "클러스터 전체", "ORACLE_HOME", "구분 없음")


# ── 파일 알아보기 ───────────────────────────────────────────────────

def json_role(name: str, data: bytes | None = None) -> str:
    """EXAchk 의 어떤 JSON 인지 — results · summary · recs · meta · exceptions · skip(같은 내용의 사본 · 쓰지 않는 것) · ''(EXAchk 아님).
    이름으로 먼저, 이름이 바뀌었으면 내용으로."""
    base = name.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if not base.endswith(".json"):
        return ""
    if "_valid_" in base or base.startswith("exachk_valid_") or base == "check_env.json":
        return "skip"
    if base == "exachk_summary.json":
        return "summary"
    if base == "exachk_recommendations.json":
        return "recs"
    if base == "exachk_metadata.json":
        return "meta"
    if base.endswith("_exachk_results.json"):
        return "results"
    if base.endswith("_exachk_exceptions.json"):
        return "exceptions"
    if base.startswith("exachk_") and data is None:
        return "results?"          # exachk_<호스트>_<DB>_<날짜>_<시각>.json — 결과와 같은 내용(결과가 없을 때만 쓴다)
    if data is None:
        return ""
    head = data[:4096].lstrip()
    if head.startswith(b"[") and b'"exachkID"' in head and b'"exachkStatus"' in head:
        return "results?" if base.startswith("exachk_") else "results"
    if head.startswith(b"{") and b'"System Health Score"' in data[:65536]:
        return "summary"
    if head.startswith(b"[") and b'"Recommendation"' in head:
        return "recs"
    if head.startswith(b"[") and b'"exachkCheckID"' in head:
        return "exceptions"
    if head.startswith(b"[") and b'"health_score"' in head:
        return "meta"
    return ""


def zip_wants(name: str) -> bool:
    """zip 안에서 꺼낼 항목 — upload/ 의 JSON 만(log · outfiles 는 크고 쓰지 않는다)."""
    n = name.replace("\\", "/").lower()
    return n.endswith(".json") and ("/upload/" in n or n.startswith("upload/"))


# ── 읽기 ─────────────────────────────────────────────────────────────

def _load(name: str, data: bytes):
    if len(data) > MAX_JSON_BYTES:
        raise BundleError(f"{name}: EXAchk JSON 이 너무 큽니다({len(data) // 1024 // 1024}MB).")
    try:
        return json.loads(data.decode("utf-8-sig", "replace"))
    except ValueError as e:
        raise BundleError(f"{name}: JSON 으로 읽지 못했습니다 — {e}") from None


class _Run:
    """EXAchk 한 번(한 zip · 한 폴더)의 JSON 들."""

    def __init__(self, group: str):
        self.group = group
        self.results: list[dict] | None = None
        self.results_alt: list[dict] | None = None
        self.summary: dict | None = None
        self.recs: dict[str, str] = {}
        self.meta: dict | None = None
        self.exceptions: list[dict] = []
        self.files: list[str] = []

    def stamp(self) -> str:
        rs = self.results or self.results_alt or []
        return max((str(r.get("exachkExecTimestamp") or "") for r in rs), default="")


class ExachkSet:
    """받은 EXAchk JSON 전부 — 한 벌(가장 나중에 돈 것)을 화면으로 만든다. add() 로 넣고 part() 로 꺼낸다."""

    def __init__(self):
        self.runs: dict[str, _Run] = {}
        self.skipped: list[tuple[str, str]] = []

    def add(self, name: str, data: bytes, group: str = "") -> bool:
        role = json_role(name, data)
        if not role:
            return False
        if role == "skip":
            return True
        base = name.replace("\\", "/").rsplit("/", 1)[-1]
        try:
            doc = _load(base, data)
        except BundleError as e:          # 한 파일이 깨졌다고 나머지를 버리지 않는다
            self.skipped.append((base, str(e).split(": ", 1)[-1]))
            return True
        run = self.runs.setdefault(group, _Run(group))
        run.files.append(name)
        if role in ("results", "results?"):
            if not isinstance(doc, list) or not all(isinstance(r, dict) for r in doc[:50]):
                self.skipped.append((name, "EXAchk 결과 JSON 의 모양이 아니다(점검 결과 목록이 아님)"))
                return True
            if role == "results":
                run.results = doc
            else:
                run.results_alt = doc
        elif role == "summary" and isinstance(doc, dict):
            run.summary = doc
        elif role == "recs" and isinstance(doc, list):
            run.recs = {str(r.get("exachkID")): str(r.get("Recommendation") or "") for r in doc if isinstance(r, dict)}
        elif role == "meta":
            run.meta = doc[0] if isinstance(doc, list) and doc and isinstance(doc[0], dict) else doc if isinstance(doc, dict) else None
        elif role == "exceptions" and isinstance(doc, list):
            run.exceptions = [x for x in doc if isinstance(x, dict)]
        return True

    def has_results(self) -> bool:
        return any(r.results or r.results_alt for r in self.runs.values())

    def pick(self) -> _Run:
        runs = [r for r in self.runs.values() if r.results or r.results_alt]
        if not runs:
            raise BundleError("EXAchk 결과(…_exachk_results.json)를 찾지 못했습니다. EXAchk 가 만든 zip 을 그대로, 또는 그 안의 upload 폴더를 넣어 주세요.")
        # 같은 때 돈 것(zip 과 그 안의 upload 폴더를 같이 넣은 경우)은 같은 결과다 — 요약 · 권고까지 갖춘 쪽을 말없이 고른다
        runs.sort(key=lambda r: (r.stamp(), r.summary is not None, bool(r.recs), len(r.results or r.results_alt or [])))
        last = runs[-1]
        older = sorted({r.stamp()[:16] for r in runs if r.stamp() != last.stamp()})
        if older:
            self.skipped.append(("EXAchk 결과", f"EXAchk 결과가 {len(older) + 1}벌이다 — 가장 나중에 돈 것({last.stamp()[:16]})만 보였다. 지난 것: {' · '.join(older)}"))
        return last


# ── 글 다듬기 ─────────────────────────────────────────────────────────

def rec_text(raw: str) -> str:
    """권고 HTML(<pre> · <br> · &lt;)을 글로."""
    t = re.sub(r"<br\s*/?>", "\n", raw or "", flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("\r", "")
    return re.sub(r"\n{3,}", "\n\n", t).strip()


_REC_HEADS = {"benefit / impact": "benefit", "risk": "risk", "action / repair": "action"}


def rec_sections(text: str) -> dict[str, str]:
    """권고 글을 단락으로 — benefit · risk · action. 제목이 없으면 글 전체가 action."""
    out: dict[str, list[str]] = {}
    cur = None
    for line in text.split("\n"):
        key = _REC_HEADS.get(line.strip().rstrip(":").strip().lower())
        if key and line.strip().endswith(":"):
            cur = key
            out.setdefault(cur, [])
            continue
        if cur is None:
            cur = "action"
            out.setdefault(cur, [])
        out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items() if "\n".join(v).strip()}


def _detail(s: str) -> str:
    """exachkMsgDetail — 줄바꿈이 `\\n` 글자로 들어 있다."""
    return (s or "").replace("\\n", "\n").replace("\\t", "\t").strip()


def _cut(s: str, n: int) -> str:
    s = s or ""
    return s if len(s) <= n else s[:n].rstrip() + f"\n…(이하 {len(s) - n:,}자 생략 — 원본 결과 파일에 있다)"


def _one_line(s: str, n: int = SHORT_CHARS) -> str:
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _status(r: dict) -> str:
    s = str(r.get("exachkStatus") or "").upper()
    return s if s in _RANK else (s or "?")


def _rank(s: str) -> int:
    return _RANK.get(s, -1)


def _target(r: dict) -> str:
    t = str(r.get("exachkTargetType") or "")
    return TARGET_LABEL.get(t, t)


def _where(r: dict) -> str:
    node = str(r.get("NodeName") or "").strip()
    inst = str(r.get("InstanceName") or "").strip()
    db = str(r.get("DBName") or "").strip()
    sub = inst if inst and inst != node else (db if db and db != node else "")
    return f"{node} · {sub}" if node and sub else (node or sub)


# ── 점검 단위로 모으기 ────────────────────────────────────────────────

def _checks(run: _Run) -> list[dict]:
    """(점검, 대상) 결과를 점검마다 하나로 — 가장 나쁜 결과, 그 결과가 난 곳들, 메시지 · 기대값 · 실제값 · 상세 · 권고."""
    by: dict[str, dict] = {}
    for r in run.results or run.results_alt or []:
        cid = str(r.get("exachkID") or r.get("exachkName") or "")
        if not cid:
            continue
        c = by.setdefault(cid, {"id": cid, "name": str(r.get("exachkName") or cid), "records": []})
        c["records"].append(r)
    out = []
    for c in by.values():
        recs = c.pop("records")
        worst = max((_status(r) for r in recs), key=_rank)
        bad = [r for r in recs if _status(r) == worst]
        where = list(dict.fromkeys(w for w in (_where(r) for r in bad) if w))
        details = []
        for r in bad:
            d = _detail(str(r.get("exachkMsgDetail") or ""))
            if d and d not in details:
                details.append(d)
        sec = rec_sections(rec_text(run.recs.get(c["id"], "")))
        c.update({
            "status": worst, "target": _target(bad[0]), "type": str(bad[0].get("exachkTypeInHtml") or bad[0].get("exachkType") or ""),
            "where": where, "places": len(recs), "bad_places": len(bad),
            "message": next((str(r.get("exachkmessage")) for r in bad if r.get("exachkmessage")), ""),
            "expected": str(bad[0].get("exachkExpectedValue") or ""), "actual": str(bad[0].get("exachkActualValue") or ""),
            "detail": "\n\n".join(details), "action": sec.get("action", ""), "risk": sec.get("risk", ""), "benefit": sec.get("benefit", ""),
            "stamp": str(bad[0].get("exachkExecTimestamp") or ""),
        })
        out.append(c)
    out.sort(key=lambda c: (-_rank(c["status"]), _TARGET_ORDER.index(c["target"]) if c["target"] in _TARGET_ORDER else 99, c["name"]))
    return out


def _counts(run: _Run, checks: list[dict]) -> dict[str, dict]:
    rows = run.results or run.results_alt or []
    out = {s: {"checks": 0, "records": 0} for s in STATUSES}
    for c in checks:
        out.setdefault(c["status"], {"checks": 0, "records": 0})["checks"] += 1
    for r in rows:
        out.setdefault(_status(r), {"checks": 0, "records": 0})["records"] += 1
    return out


def _summary_counts(summ: dict | None) -> dict[str, str]:
    hs = (summ or {}).get("System Health Score") or {}
    keys = {"CRITICAL": "Critical checks", "FAIL": "Failed checks", "WARNING": "Warning checks", "INFO": "Info checks", "PASS": "Passed checks"}
    return {s: str(hs.get(k)) for s, k in keys.items() if hs.get(k) not in (None, "")}


def _score(run: _Run) -> str:
    hs = (run.summary or {}).get("System Health Score") or {}
    v = hs.get("Score")
    if v in (None, "") and run.meta:
        v = run.meta.get("health_score")
    return "" if v in (None, "") else str(v)


def _maa(summ: dict | None) -> list[list]:
    maa = next((v for k, v in (summ or {}).items() if "MAA" in k and isinstance(v, dict)), None) or {}
    rows = []
    for area, v in maa.items():
        if isinstance(v, list) and v:
            text = str(v[1]) if len(v) > 1 else ""
            text = re.sub(r"^\s*\[Updated:[^\]]*\]\s*", "", text)
            rows.append([str(v[0]), area.title(), _one_line(text, 240)])
    order = {"FAIL": 0, "WARN": 1, "WARNING": 1, "INFO": 2, "PASS": 3}
    rows.sort(key=lambda r: order.get(r[0].upper(), 9))
    return rows


def _infra(summ: dict | None) -> list[list]:
    infra = next((v for k, v in (summ or {}).items() if k.lower().startswith("infrastructure") and isinstance(v, dict)), None) or {}
    rows = []
    for comp, items in infra.items():
        if not isinstance(items, dict):
            continue
        for item, groups in items.items():
            label = re.sub(r"\s*-\s*\[Host,\s*\[Value\]\]\s*$", "", item).strip()
            for g in groups if isinstance(groups, list) else []:
                if not (isinstance(g, list) and len(g) == 2):
                    continue
                hosts, vals = g
                vals = vals if isinstance(vals, list) else [vals]
                text = "\n".join(str(v).strip() for v in vals if str(v).strip())
                rows.append([comp, label, str(hosts).replace(",", ", "), _one_line(text, 300)])
    return rows


def _servers(v) -> list[str]:
    """클러스터 요약의 서버 목록 — {"2": ["호스트 : 장비 모델", …]} 에서 호스트만(뒤는 실제 자료에서 X8-2 꼴의 모델이었다)."""
    out: list[str] = []
    if isinstance(v, dict):
        for items in v.values():
            for it in items if isinstance(items, list) else [items]:
                name = str(it).split(":")[0].strip()
                if name:
                    out.append(name)
    return out


def _dbhomes(v) -> str:
    """{"<홈> - <판> -  <DB> database :: [Name, RAC/SingleInstance, Type, Role]": ["<DB>, RAC, Traditional, PRIMARY"]} → 한 줄."""
    if isinstance(v, dict):
        parts = []
        for k, vals in v.items():
            home = " ".join(str(k).split(" database ::")[0].split()).strip(" -")
            info = "; ".join(str(x) for x in (vals if isinstance(vals, list) else [vals]))
            parts.append(f"{home} ({info})" if info else home)
        return " / ".join(parts)
    return " ".join(str(v or "").split(" database ::")[0].split())


def _env(run: _Run, checks: list[dict]) -> dict:
    """점검 환경 — 서버 목록은 클러스터 요약에서(대상 종류 HOST 의 점검은 DB 서버 · 스토리지 서버 양쪽에서 돌아 셀 수 없다)."""
    cs = (run.summary or {}).get("Cluster Summary") or {}
    rows = run.results or run.results_alt or []
    first = rows[0] if rows else {}
    hosts = _servers(cs.get("Database Servers"))
    cells = _servers(cs.get("Storage Servers"))
    if not hosts:         # 요약이 없으면 DB 쪽 점검이 돈 노드로(클러스터 단위 점검의 이름은 뺀다)
        cluster = {str(r.get("NodeName")) for r in rows if r.get("exachkTargetType") == "CLUSTER"}
        hosts = sorted({str(r.get("NodeName")) for r in rows if r.get("exachkTargetType") in ("RDBMS", "ASM", "CRS_HOME", "RDBMS_HOME") and r.get("NodeName")} - cluster)
        cells = sorted({str(r.get("NodeName")) for r in rows if r.get("exachkTargetType") == "STORAGE_CELL" and r.get("NodeName")} - set(hosts) - cluster)
    m = run.meta or {}
    when = f"{m.get('start_time', '')} ~ {str(m.get('end_time', ''))[11:]}" if m.get("start_time") else ""
    dbhome = _dbhomes(cs.get("DB Home - Version - Names"))
    return {
        "수행": " · ".join(x for x in (when, str(cs.get("Duration") or "")) if x) or run.stamp(),
        "EXAchk 판": str(cs.get("EXAchk Version") or first.get("modelVersion") or ""),
        "장비": " · ".join(x for x in (str(first.get("EngineeredSystems") or ""), str(first.get("HardwareType") or "")) if x),
        "Exadata 소프트웨어": str(cs.get("Exadata Version") or first.get("ExadataVersion") or ""),
        "OS · 커널": str(cs.get("OS/Kernel Version") or ""),
        "Grid Infrastructure": str(cs.get("CRS Home - Version") or ""),
        "DB Home": _one_line(dbhome, 200),
        "DB 서버": f"{len(hosts)}대 — {', '.join(hosts)}" if hosts else "",
        "스토리지 서버": f"{len(cells)}대 — {', '.join(cells)}" if cells else "",
        "점검 결과": f"{len(rows):,}건(점검 {len(checks)}개 × 대상)",
    }


# 이름이 아닌 자리표시 — 클러스터 단위 점검의 노드는 'Cluster Wide' 로 온다(실제 자료)
_NOT_NAMES = ("all", "none", "null", "-", "cluster wide")
# 클러스터 요약의 서버 목록 「호스트 : 뒤」 의 뒤 — 실제 자료에서는 장비 모델이었다(X8-2 · X8M-2 · X9M-2L · X10M 꼴). 모델 꼴이 아니면 관리(ILOM) 이름일 수 있어 가린다
_MODEL = re.compile(r"^[VX]\d+[A-Z]?(?:-\d+[A-Z]?)?$", re.I)
_DB_SIDE = ("RDBMS", "ASM", "CRS", "CRS_HOME", "RDBMS_HOME", "ASM_HOME")


def _names(run: _Run) -> dict[str, list[str]]:
    """3.보고서의 이름 바꾸기(app/perf_report.py)가 쓸 이름 — 클러스터 요약의 서버 · 클러스터 이름 · DB Home 의 DB 와
    결과 줄의 노드 · 인스턴스 · DB. 셀은 요약으로 정한다 — 스토리지 서버 점검의 노드에는 그 점검을 돌린 DB 서버와 'Cluster Wide' 도
    섞여 온다(실제 자료). 요약이 없을 때만 그 노드 중 DB 쪽 점검에 나오지 않는 것을 셀로 본다. 셀 · 클러스터가 아닌 노드는 DB 서버."""
    cs = (run.summary or {}).get("Cluster Summary") or {}
    rows = run.results or run.results_alt or []
    out: dict[str, OrderedDict] = {k: OrderedDict() for k in ("db", "instance", "cluster", "cell", "host", "ilom")}

    def put(kind: str, v) -> None:
        n = str(v or "").strip()
        if n and n.lower() not in _NOT_NAMES:
            out[kind].setdefault(n, None)
    put("cluster", cs.get("Cluster Name"))
    for kind, key in (("host", "Database Servers"), ("cell", "Storage Servers")):
        v = cs.get(key)
        for items in (v.values() if isinstance(v, dict) else []):
            for it in items if isinstance(items, list) else [items]:
                host, _, tail = str(it).partition(":")
                put(kind, host)
                if not _MODEL.match(tail.strip()):
                    put("ilom", tail)
    dbh = cs.get("DB Home - Version - Names")
    for k, vals in (dbh.items() if isinstance(dbh, dict) else []):
        for x in vals if isinstance(vals, list) else [vals]:
            put("db", str(x).split(",")[0])
        head = str(k).split(" database ::")[0].rsplit(" - ", 1)[-1]
        for n in re.split(r"[,\s]+", head):
            put("db", n)
    from_summary = bool(out["cell"])
    db_side = {str(r.get("NodeName") or "").strip().lower() for r in rows if r.get("exachkTargetType") in _DB_SIDE}
    for r in rows:
        t, node = r.get("exachkTargetType"), r.get("NodeName")
        if t == "CLUSTER":
            put("cluster", node)
        elif t == "STORAGE_CELL" and not from_summary and str(node or "").strip().lower() not in db_side:
            put("cell", node)
    cells, clusters = {n.lower() for n in out["cell"]}, {n.lower() for n in out["cluster"]}
    for r in rows:
        node = str(r.get("NodeName") or "").strip()
        if r.get("exachkTargetType") not in ("CLUSTER", "STORAGE_CELL") and node.lower() not in cells | clusters:
            put("host", node)
        put("instance", r.get("InstanceName"))
        put("db", r.get("DBName"))
    return {k: list(v) for k, v in out.items() if v}


# ── 화면 ─────────────────────────────────────────────────────────────

def _check_rows(checks: list[dict]) -> list[list]:
    return [[c["status"], c["name"], c["target"], ", ".join(c["where"][:6]) + (f" 외 {len(c['where']) - 6}곳" if len(c["where"]) > 6 else ""),
             _one_line(c["message"]), c["expected"], c["actual"], _one_line(c["action"])] for c in checks]


CHECK_COLS = ["결과", "점검 항목", "대상 종류", "그 결과가 난 곳", "메시지", "기대값", "실제값", "조치(권고 요약)"]


def exachk_part(xs: ExachkSet) -> dict:
    """화면 묶음 한 조각 — 개요의 숫자 줄 · 개요에 놓을 패널 · 자기 화면 둘(EXAchk · 항목별) · 걸러 낸 것 · meta."""
    run = xs.pick()
    checks = _checks(run)
    if not checks:
        raise BundleError("EXAchk 결과 파일에 점검 결과가 없습니다.")
    counts = _counts(run, checks)
    score = _score(run)
    src = ["EXAchk › upload/*_exachk_results.json"]
    by = {s: [c for c in checks if c["status"] == s] for s in STATUSES}
    other = [c for c in checks if c["status"] not in STATUSES]
    stamp = run.stamp()[:16]

    items = []
    if score:
        items.append({"label": "EXAchk 건강 점수", "value": score, "hint": f"100점 만점 · {stamp}" if stamp else "100점 만점"})
    for s in STATUSES:
        n = counts.get(s, {})
        items.append({"label": s, "value": n.get("checks", 0), "hint": f"점검 {n.get('checks', 0)}개 · 결과 {n.get('records', 0)}건"})
    stats = p_stats(items, key="exachk.stats")

    panels = [stats, p_kv("점검 환경", {k: v for k, v in _env(run, checks).items() if v}, ["EXAchk › exachk_summary.json · exachk_metadata.json"], key="exachk.env")]

    # 대상 종류별 결과 — 쌓은 막대(결과 건수)
    targets = [t for t in _TARGET_ORDER if any(_target(r) == t for r in run.results or run.results_alt or [])]
    targets += sorted({_target(r) for r in run.results or run.results_alt or []} - set(targets))
    series = []
    for s in STATUSES:
        data = [sum(1 for r in run.results or run.results_alt or [] if _status(r) == s and _target(r) == t) for t in targets]
        if any(data):
            series.append({"name": s, "data": data, "color": STATUS_COLOR[s]})
    if series:
        panels.append(p_line("대상 종류별 결과", targets, series, "건", src, bar=True, stacked=True, wide=True,
                             note="결과 한 건 = 점검 하나 × 대상 하나(노드 · 인스턴스). 결과는 EXAchk 의 판정 그대로다.", key="exachk.by_target"))

    for title, group, note in (
        ("CRITICAL · FAIL — 먼저 볼 것", by["CRITICAL"] + by["FAIL"], "점검마다 한 줄 — 같은 점검이 여러 노드에서 나면 「그 결과가 난 곳」 에 모았다. 상세 출력과 조치 전문은 「항목별 상세」 화면."),
        ("WARNING", by["WARNING"], ""), ("INFO", by["INFO"], ""), ("그 밖의 결과", other, "EXAchk 의 다섯 가지 결과(PASS · INFO · WARNING · FAIL · CRITICAL)가 아닌 것."),
    ):
        if group:
            panels.append(p_table(f"{title} ({len(group)}개)", CHECK_COLS, _check_rows(group), src, note=note))

    maa = _maa(run.summary)
    if maa:
        panels.append(p_table("MAA 점수표", ["결과", "영역", "설명"], maa, ["EXAchk › exachk_summary.json"],
                              note="Maximum Availability Architecture 모범 사례 영역마다 EXAchk 가 매긴 결과."))
    if run.exceptions:
        panels.append(p_table(f"끝나지 않은 점검 ({len(run.exceptions)}개)", ["점검 항목", "대상 종류", "노드", "까닭"],
                              [[str(x.get("exachkName") or ""), TARGET_LABEL.get(str(x.get("exachkTargetType") or ""), str(x.get("exachkTargetType") or "")),
                                str(x.get("NodeName") or ""), _one_line(str(x.get("Message") or ""), 240)] for x in run.exceptions],
                              ["EXAchk › upload/*_exachk_exceptions.json"], note="시간 초과 등으로 결과를 내지 못한 점검 — 결과 표에 없거나 결과가 비어 있다."))
    infra = _infra(run.summary)
    if infra:
        panels.append(p_table("인프라 구성 요약", ["구성 요소", "항목", "호스트", "값"], infra, ["EXAchk › exachk_summary.json"],
                              note="EXAchk 가 모은 구성 값(소프트웨어 판 · 하드웨어 · 플래시 캐시 모드 …). 호스트끼리 값이 다르면 줄이 나뉜다."))
    if by["PASS"]:
        panels.append(p_table(f"통과한 점검 ({len(by['PASS'])}개)", ["점검 항목", "대상 종류", "확인한 곳"],
                              [[c["name"], c["target"], c["places"]] for c in by["PASS"]], src))
    main = {"id": "exachk", "label": "점검 결과", "pickers": [], "panels": panels}

    # 항목별 — 점검 하나의 상세 출력 · 권고 전문
    flagged = [c for c in checks if c["status"] != "PASS"]
    item_panels = []
    for c in flagged:
        blocks = [{"label": "메시지", "body": c["message"]},
                  {"label": "그 결과가 난 곳", "body": ", ".join(c["where"]) + (f"  (확인한 곳 {c['places']}곳 중 {c['bad_places']}곳)" if c["places"] > 1 else "")},
                  {"label": "기대값 · 실제값", "body": f"{c['expected'] or '—'}  →  {c['actual'] or '—'}"} if (c["expected"] or c["actual"]) else None,
                  {"label": "상세 출력", "body": _cut(c["detail"], DETAIL_CHARS), "mono": True} if c["detail"] else None,
                  {"label": "조치(Action / Repair)", "body": _cut(c["action"], ACTION_CHARS), "mono": True} if c["action"] else None,
                  {"label": "위험(Risk)", "body": _cut(c["risk"], 2000)} if c["risk"] else None,
                  {"label": "이점(Benefit / Impact)", "body": _cut(c["benefit"], 2000)} if c["benefit"] else None]
        item_panels.append({"type": "text", "title": f"[{c['status']}] {c['name']}", "blocks": [b for b in blocks if b and b["body"]],
                            "note": f"대상 종류 {c['target']} · {c['type']} · 점검 ID {c['id']}", "src": src + ["EXAchk › exachk_recommendations.json"],
                            "tags": {"check": c["id"]}})
    screens = [main]
    if flagged:
        screens.append({"id": "exachk_item", "label": "항목별 상세", "panels": item_panels,
                        "pickers": [{"key": "check", "label": "점검 항목", "options": [
                            {"value": c["id"], "label": f"[{c['status']}] {c['name']}", "hint": c["target"]} for c in flagged]}]})

    # 개요에 놓을 것
    flagged_cf = by["CRITICAL"] + by["FAIL"]
    summary_items = []
    if score:
        summary_items.append({"label": "EXAchk 건강 점수", "value": score, "hint": stamp})
    summary_items.append({"label": "EXAchk CRITICAL · FAIL", "value": f"{len(by['CRITICAL'])} · {len(by['FAIL'])}",
                          "hint": f"점검 항목 수 · WARNING {len(by['WARNING'])} · INFO {len(by['INFO'])}"})
    summary = p_stats(summary_items)
    summary["title"] = "EXAchk"
    summary["role"] = "summary"
    over = []
    if flagged_cf:
        over.append(p_table(f"EXAchk — CRITICAL · FAIL ({len(flagged_cf)}개)", ["결과", "점검 항목", "대상 종류", "그 결과가 난 곳"],
                            [r[:4] for r in _check_rows(flagged_cf)], src, note="전체 목록은 EXAchk 의 「점검 결과」, 상세 출력 · 조치는 「항목별 상세」 화면."))

    notes = [[n, why] for n, why in xs.skipped]
    sc = _summary_counts(run.summary)
    diff = [f"{s} 요약 {sc[s]} · 결과 {counts.get(s, {}).get('records', 0)}" for s in sc if sc[s].isdigit() and int(sc[s]) != counts.get(s, {}).get("records", 0)]
    if diff:
        notes.append(["EXAchk 요약과 결과 파일의 건수가 다르다", " · ".join(diff) + " — 화면의 건수는 결과 파일을 센 것이다"])
    if not run.recs:
        notes.append(["EXAchk 권고", "exachk_recommendations.json 이 없어 조치 칸이 비어 있다"])
    if not run.summary:
        notes.append(["EXAchk 요약", "exachk_summary.json 이 없어 건강 점수 · MAA 점수표 · 구성 요약이 빠졌다"])
    rows = run.results or run.results_alt or []
    label = f"EXAchk {stamp[:10]} · 점수 {score} · 결과 {len(rows):,}건" if score else f"EXAchk {stamp[:10]} · 결과 {len(rows):,}건"
    meta = {"exachk_at": stamp, "exachk_score": score, "exachk_version": _env(run, checks).get("EXAchk 판", ""), "names": _names(run)}
    return {"kind": "exachk", "label": label, "summary": summary, "overview": over, "screens": screens, "notes": notes, "meta": meta,
            "checks": checks}      # 진단결과(app/perf_rules.py)가 다시 쓴다 — 화면 정의에는 싣지 않는다
