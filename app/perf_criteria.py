"""⑥ DB성능관리 — 판정 기준을 참고-KMS 에서 보고 고친다(2026-12-06, 구축 5단계).

2.진단결과의 규칙(app/perf_rules.py)이 쓰는 기준 = 코드의 기본(`CRITERIA` — Oracle 문서 · 일반 지식)에 콘텐츠 폴더의
`library/판정기준.json` 을 덮어쓴 **기준 한 벌**(`Criteria`). 받은 자료(보고서 · 장표)에서 온 선과 그 근거는 저장소에 두지 않는다 — 그 파일에 있다.

- 파일 = {rules: {규칙: {lines[], basis, memo, see[], advice, report_advice, updated}}, refs: [적용하지 않은 기준]}.
  lines 가 있으면 그 규칙의 선을 통째로 바꾼다. 선마다 출처 · 어디서 온 기준(origin) · 검증 상태.
- 검사는 한 번에 전부 — 단계 · 값 · 출처 · 어디서 온 기준 · 검증 상태, 같은 자리에 선 하나, 주의 ≤ 문제, 값을 바꾸면 출처도, EXAchk 는 바꾸지 못한다,
  같이 볼 항목은 라이브러리에 있는 것만. 파일에서 읽을 때 틀린 규칙은 버리지 않고 `problems` 로 남기고 그 규칙은 코드의 기본으로 판정한다.
- 쓰기는 라이브러리 항목과 같다(app/perf_kms.py) — 판(rev) 대조 · `_지난판/_판정기준/` · 임시 파일 → os.replace · 한 번에 하나.
- 이 기준 한 벌은 지식 라이브러리를 볼 수 있는 요청에만 쓴다(라우터가 고른다) — 이 Mac 에서 연 화면, 그리고 KMS_SHARE=on 인 운영 VM(복사본, 읽기만).
DB · LLM · 네트워크를 쓰지 않는다. 검사: `python -m app.perf_criteria <KMS_DIR>`.
"""
from __future__ import annotations

import json
import logging
import math
import re
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

from app.perf_kms import KmsWriteError, _keep, _write, _write_lock, load_library, rev_of
from app.perf_rules import (
    ADVICE,
    CODE,
    CRITERIA,
    NAMES,
    NARROW_RULES,
    OLD,
    ORIGINS,
    UNVERIFIED,
    VERIFIED,
    Criteria,
    Line,
)

logger = logging.getLogger(__name__)

FILE = "판정기준.json"
HISTORY = "_판정기준"           # 고치기 전의 파일: library/_지난판/_판정기준/<시각>-<까닭>.json
STATUSES = (VERIFIED, OLD, UNVERIFIED)
FIXED = frozenset({"exachk"})   # 선을 바꾸지 못한다 — EXAchk 의 판정 그대로(§14)
MAX_FILE = 1024 * 1024
MAX_LINES = 12
MAX_REFS = 200
MAX_SEE = 12
MAX_SOURCE = 400
MAX_SHORT = 200
MAX_TEXT = 2000
_RULE_KEYS = ("lines", "basis", "memo", "see", "advice", "report_advice", "updated")
_REF_KEYS = ("id", "name", "value", "rule", "source", "origin", "status", "basis", "why")
_OPS = {">=": ">=", "≥": ">=", ">": ">"}
_LEVEL = {"warn": "주의", "bad": "문제"}
_FIELD = {"basis": "기준 버전", "memo": "메모", "advice": "앱 권고", "report_advice": "보고서 권고"}
_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
_DESC = "참고-KMS 판정 기준 — 2.진단결과의 규칙이 코드의 기본 대신 쓰는 선. 형식은 _형식.md 7절. 앱(참고-KMS › 판정 기준)에서 고치면 고치기 전 파일은 _지난판/_판정기준 에 남는다."


# ── 값 다듬기 ──────────────────────────────────────────────────────────

def _one(v, limit: int = MAX_SHORT) -> str:
    """한 줄 글 — 줄바꿈 · 겹친 띄어쓰기를 하나로."""
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[: limit + 1]


def _para(v) -> str:
    """여러 줄 글 — 줄 끝 공백만 걷는다."""
    t = str(v if v is not None else "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(x.rstrip() for x in t.split("\n")).strip()


def _num(v) -> float | None:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    elif isinstance(v, str) and v.strip():
        try:
            x = float(v.strip().replace(",", ""))
        except ValueError:
            return None
    else:
        return None
    return x if math.isfinite(x) else None


def _tidy(x: float):
    return int(x) if x == int(x) and abs(x) < 1e15 else x


def _fmt(x) -> str:
    return f"{x:g}" if isinstance(x, (int, float)) else str(x)


# ── 검사 ───────────────────────────────────────────────────────────────

def check_lines(rule: str, raw) -> tuple[list[dict], list[str]]:
    """선 목록 → (정리한 선, 틀린 것). 정리한 선 = {level, key, op, value, source, origin, status}."""
    base = CRITERIA[rule]
    keys = base.keys()
    if not isinstance(raw, list):
        return [], ["선(lines)은 목록이다"]
    if not raw:
        return [], ["선이 하나도 없다 — 바꾼 선을 모두 삭제하려면 「코드의 기본으로」"]
    errs: list[str] = []
    if len(raw) > MAX_LINES:
        errs.append(f"선이 너무 많다({len(raw)}개 — {MAX_LINES}개까지)")
    code_lines = {(ln.key, ln.level): ln for ln in base.lines}
    out: list[dict] = []
    for i, ln in enumerate(raw[:MAX_LINES], 1):
        if not isinstance(ln, dict):
            errs.append(f"선 {i}: 모양이 다르다")
            continue
        e: list[str] = []
        level = ln.get("level")
        if level not in _LEVEL:
            e.append("단계는 주의 · 문제 중 하나")
        key = ln.get("key") or (next(iter(keys)) if len(keys) == 1 else "")
        if key not in keys:
            e.append("무엇을 보는 선인지 고른다 — " + " · ".join(lab or k for k, lab in keys.items()))
        op = _OPS.get(str(ln.get("op") or ">="))
        if op is None:
            e.append("견주는 법은 ≥ · > 중 하나")
        value = _num(ln.get("value"))
        if value is None:
            e.append("값은 숫자다")
        elif value < 0:
            e.append("값은 0 이상이다")
        source = _one(ln.get("source"), MAX_SOURCE)
        if not source:
            e.append("출처를 적는다 — 어느 문서 · 자료의 무엇인지")
        elif len(source) > MAX_SOURCE:
            e.append(f"출처가 너무 길다({MAX_SOURCE}자까지)")
        if ln.get("origin") not in ORIGINS:
            e.append("어디서 온 기준인지 고른다 — " + " · ".join(ORIGINS))
        if ln.get("status") not in STATUSES:
            e.append("검증 상태를 고른다 — " + " · ".join(STATUSES))
        old = code_lines.get((key, level))
        if not e and old is not None and value != old.value and source == old.source:
            e.append(f"값을 바꾸면 출처도 바꾼다 — 이 출처는 코드의 기준({_fmt(old.value)})의 것이다")
        if e:
            errs += [f"선 {i}: {x}" for x in e]
            continue
        out.append({"level": level, "key": key, "op": op, "value": _tidy(value), "source": source, "origin": ln["origin"], "status": ln["status"]})
    seen: dict[tuple, dict] = {}
    for ln in out:
        k = (ln["key"], ln["level"])
        if k in seen:
            errs.append(f"{keys[ln['key']] or '같은 값'}의 {_LEVEL[ln['level']]} 선이 둘이다")
        seen[k] = ln
    for key, lab in keys.items():
        w, b = seen.get((key, "warn")), seen.get((key, "bad"))
        if w and b and w["value"] > b["value"]:
            errs.append(f"{lab + ' — ' if lab else ''}주의 선({_fmt(w['value'])})이 문제 선({_fmt(b['value'])})보다 크다")
    return out, errs


def check_rule(rule: str, entry, codes: set[str] | None, *, strict: bool = True) -> tuple[dict, list[str], list[str]]:
    """규칙 하나의 덮어쓰기 → (정리한 것, 틀린 것, 알릴 것). 틀린 것이 있으면 그 덮어쓰기를 쓰지 않는다.
    strict(쓸 때)면 라이브러리에 없는 같이 볼 항목도 틀린 것, 아니면(파일을 읽을 때) 그 코드만 빼고 알린다. codes 가 None 이면 같이 볼 항목을 대조하지 않는다."""
    if rule not in CRITERIA:
        return {}, ["모르는 규칙이다(이 앱의 규칙 이름이 아니다)"], []
    if not isinstance(entry, dict):
        return {}, ["모양이 다르다(객체가 아니다)"], []
    errs: list[str] = []
    notes: list[str] = []
    out: dict = {}
    if entry.get("lines") is not None:
        if rule in FIXED:
            errs.append("EXAchk 의 판정은 바꾸지 못한다 — 선은 EXAchk 자신의 판정이다")
        else:
            lines, e = check_lines(rule, entry["lines"])
            errs += e
            if lines and not e:
                out["lines"] = lines
    for k, limit, one_line in (("basis", MAX_SHORT, True), ("memo", MAX_TEXT, False), ("advice", MAX_TEXT, False), ("report_advice", MAX_TEXT, False)):
        v = entry.get(k)
        if v is None:
            continue
        if not isinstance(v, str):
            errs.append(f"{_FIELD[k]} — 글로 적는다")
            continue
        t = _one(v, limit) if one_line else _para(v)
        if len(t) > limit:
            errs.append(f"{_FIELD[k]} — 너무 길다({len(t):,}자, {limit:,}자까지)")
        elif t:
            out[k] = t
    see = entry.get("see")
    if see is not None:
        if not isinstance(see, list) or not all(isinstance(x, str) for x in see):
            errs.append("같이 볼 항목은 항목 코드 목록이다")
        else:
            got = list(dict.fromkeys(x.strip() for x in see if x.strip()))
            if len(got) > MAX_SEE:
                errs.append(f"같이 볼 항목이 너무 많다({len(got)}개 — {MAX_SEE}개까지)")
            missing = [x for x in got if codes is not None and x not in codes]
            if missing:
                (errs if strict else notes).append("같이 볼 항목이 라이브러리에 없다 — " + ", ".join(missing[:5]))
            got = [x for x in got if x not in missing][:MAX_SEE]
            if got:
                out["see"] = got
    if isinstance(entry.get("updated"), str) and re.match(r"^\d{4}-\d{2}-\d{2}$", entry["updated"]):
        out["updated"] = entry["updated"]
    unknown = [k for k in entry if k not in _RULE_KEYS]
    if unknown and not strict:
        notes.append("모르는 키는 읽지 않았다 — " + ", ".join(map(str, unknown[:5])))
    return out, errs, notes


def check_refs(raw) -> tuple[list[dict], list[str]]:
    """적용하지 않은 기준 목록 → (정리한 것, 틀린 것). id 가 없거나 겹치면 새로 준다."""
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["적용하지 않은 기준(refs)은 목록이다"]
    errs: list[str] = []
    if len(raw) > MAX_REFS:
        errs.append(f"적용하지 않은 기준이 너무 많다({len(raw)}개 — {MAX_REFS}개까지)")
    out: list[dict] = []
    for i, r in enumerate(raw[:MAX_REFS], 1):
        if not isinstance(r, dict):
            errs.append(f"적용하지 않은 기준 {i}: 모양이 다르다")
            continue
        row = {"id": str(r.get("id") or "").strip(), "name": _one(r.get("name")), "value": _one(r.get("value")), "rule": str(r.get("rule") or "").strip(),
               "source": _one(r.get("source"), MAX_SOURCE), "origin": r.get("origin"), "status": r.get("status"), "basis": _one(r.get("basis")),
               "why": _para(r.get("why"))}
        e: list[str] = []
        for k, what in (("name", "이름을"), ("value", "값을"), ("source", "출처를")):
            if not row[k]:
                e.append(f"{what} 적는다")
        if not row["why"]:
            e.append("왜 판정에 쓰지 않는지(까닭)를 적는다")
        for k, what, limit in (("name", "이름", MAX_SHORT), ("value", "값", MAX_SHORT), ("basis", "기준 버전", MAX_SHORT),
                               ("source", "출처", MAX_SOURCE), ("why", "까닭", MAX_TEXT)):
            if len(row[k]) > limit:
                e.append(f"{what} — 너무 길다({limit:,}자까지)")
        if row["origin"] not in ORIGINS:
            e.append("어디서 온 기준인지 고른다 — " + " · ".join(ORIGINS))
        if row["status"] not in STATUSES:
            e.append("검증 상태를 고른다 — " + " · ".join(STATUSES))
        if row["rule"] and row["rule"] not in CRITERIA:
            e.append(f"모르는 규칙이다: {row['rule']}")
        if e:
            errs += [f"적용하지 않은 기준 {i}" + (f"({row['name'][:40]})" if row["name"] else "") + f": {x}" for x in e]
            continue
        out.append(row)
    used: set[str] = set()
    for row in out:
        if not _ID.match(row["id"]) or row["id"] in used:
            row["id"] = ""
        used.add(row["id"])
    n = 0
    for row in out:
        while not row["id"]:
            n += 1
            if f"r{n}" not in used:
                row["id"] = f"r{n}"
                used.add(row["id"])
    return out, errs


# ── 읽기 · 기준 한 벌 만들기 ─────────────────────────────────────────────

def title_index(lib: dict) -> dict[str, list[tuple[str, str]]]:
    """이름(casefold) → [(항목 코드, 제목)] — 제목 그대로, 그리고 「a · b」 · 「a, b」 로 이름 여럿을 묶은 제목은 하나씩. 초안은 뺀다."""
    idx: dict[str, list[tuple[str, str]]] = {}
    for code, e in sorted(lib["entries"].items()):
        if e.get("draft"):
            continue
        t = str(e.get("title") or "")
        for n in dict.fromkeys(x.strip().casefold() for x in [t, *re.split(r"\s+·\s+|,\s+", t)]):
            if n and (code, t) not in idx.get(n, []):
                idx.setdefault(n, []).append((code, t))
    return idx


def _lib_key(lib: dict | None) -> str:
    return rev_of("\n".join(f"{c}\t{e.get('title', '')}\t{int(bool(e.get('draft')))}" for c, e in sorted(lib["entries"].items()))) if lib else "-"


def read_file(root: Path) -> tuple[dict | None, str, list[str]]:
    """(내용, 판, 어긋난 것). 파일이 없으면 (None, "", [])."""
    p = root / FILE
    try:
        if p.stat().st_size > MAX_FILE:
            return None, "", [f"{FILE} 이 너무 크다({p.stat().st_size // 1024}KB) — 코드의 기준으로 판정한다"]
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None, "", []
    except (OSError, UnicodeDecodeError) as e:
        return None, "", [f"{FILE} 을 읽지 못했다 — {e}. 코드의 기준으로 판정한다"]
    rev = rev_of(text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, rev, [f"{FILE} 이 깨져 있다({e.lineno}번째 줄: {e.msg}) — 코드의 기준으로 판정한다"]
    if not isinstance(data, dict):
        return None, rev, [f"{FILE} 의 모양이 다르다({{rules, refs}} 가 아니다) — 코드의 기준으로 판정한다"]
    return data, rev, []


def build(data: dict | None, rev: str, lib: dict | None) -> tuple[Criteria, dict]:
    """파일 내용 + 라이브러리 → (기준 한 벌, {rules: 정리한 덮어쓰기, refs, problems})."""
    problems: list[str] = []
    codes = set(lib["entries"]) if lib else None
    raw = (data or {}).get("rules")
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        problems.append("rules 의 모양이 다르다({규칙: …} 가 아니다) — 코드의 기준으로 판정한다")
        raw = {}
    crit_map = dict(CRITERIA)
    advice: dict = {}
    report_advice: dict = {}
    memo: dict = {}
    see: dict = {}
    changed: set[str] = set()
    rules: dict[str, dict] = {}
    for rule, entry in raw.items():
        clean, errs, notes = check_rule(rule, entry, codes, strict=False)
        problems += [f"{rule}: {x}" for x in notes]
        if errs:
            problems += [f"{rule}: {x}" for x in errs] + ([f"{rule}: 이 규칙은 코드의 기준으로 판정한다"] if rule in CRITERIA else [])
            continue
        rules[rule] = clean
        base = CRITERIA[rule]
        if "lines" in clean or "basis" in clean:
            labels = base.keys()
            lines = tuple(Line(ln["level"], ln["value"], ln["source"], ln["status"], op=ln["op"], key=ln["key"], label=labels.get(ln["key"], ""),
                               origin=ln["origin"]) for ln in clean["lines"]) if "lines" in clean else base.lines
            crit_map[rule] = replace(base, lines=lines, basis=clean.get("basis") or base.basis)
            changed.add(rule)
        for k, d in (("advice", advice), ("report_advice", report_advice), ("memo", memo)):
            if clean.get(k):
                d[rule] = clean[k]
        if clean.get("see") and lib:
            see[rule] = [(c, lib["entries"][c]["title"]) for c in clean["see"] if c in lib["entries"]]
    refs, errs = check_refs((data or {}).get("refs"))
    problems += errs
    cur = Criteria(crit_map, advice, report_advice, memo, see, title_index(lib) if lib else {}, frozenset(changed), rev, key=f"kms:{rev}:{_lib_key(lib)}")
    return cur, {"rules": rules, "refs": refs, "problems": problems}


_cache: dict = {"sig": None, "val": None}


def load_criteria(root: Path) -> tuple[Criteria, dict]:
    """콘텐츠 폴더(library) → (기준 한 벌, 정리한 것). 파일 · 라이브러리가 바뀌지 않았으면 만들어 둔 것을 준다."""
    problems: list[str] = []
    try:
        lib = load_library(root)
    except ValueError as e:      # library.json 이 깨졌다 — 판정 기준은 그래도 읽는다(같이 볼 항목을 대조하지 못한다)
        lib = None
        problems.append(str(e))
    p = root / FILE
    try:
        st = p.stat()
        fsig = (st.st_mtime_ns, st.st_size)
    except OSError:
        fsig = None
    sig = (str(root), fsig, _lib_key(lib))
    if _cache["sig"] == sig:
        return _cache["val"]
    data, rev, read_problems = read_file(root)
    cur, info = build(data, rev, lib)
    info.update(problems=problems + read_problems + info["problems"], exists=data is not None, rev=rev, updated=_updated(data))
    _cache.update(sig=sig, val=(cur, info))
    if info["problems"]:
        logger.warning("판정 기준에 어긋난 것 %d건 — 첫 건: %s", len(info["problems"]), info["problems"][0])
    return cur, info


def _updated(data: dict | None) -> str:
    rules = (data or {}).get("rules")
    days = [e["updated"] for e in (rules.values() if isinstance(rules, dict) else ()) if isinstance(e, dict) and isinstance(e.get("updated"), str)]
    return max(days, default="")


# ── 화면에 주는 것 ────────────────────────────────────────────────────

def criteria_view(root: Path | None, *, editable: bool = False, reason: str = "") -> dict:
    """참고-KMS › 판정 기준 — 규칙마다 코드의 기본 · 덮어쓴 것 · 지금 쓰는 기준 · 같이 볼 항목 · 권고(앱 · 보고서), 적용하지 않은 기준, 모아 보기.
    root 가 None 이면(라이브러리가 없는 서버 · 볼 수 없는 요청) 코드의 기준만 — 읽기만."""
    from app.perf_report import REPORT_ADVICE  # 보고서는 규칙을 읽는다 — 거꾸로 가져오지 않게 여기서

    if root is None:
        cur, info = CODE, {"rules": {}, "refs": [], "problems": [], "exists": False, "rev": "", "updated": ""}
    else:
        cur, info = load_criteria(root)
    rules, by_origin, by_status = [], {}, {}
    for rule, base in CRITERIA.items():
        eff = cur.crit[rule]
        for ln in eff.lines:
            by_origin[ln.origin] = by_origin.get(ln.origin, 0) + 1
            by_status[ln.status] = by_status.get(ln.status, 0) + 1
        rules.append({"rule": rule, "name": base.name, "area": base.area, "measure": base.measure, "unit": base.unit, "needs": base.needs, "note": base.note,
                      "keys": [{"key": k, "label": lab} for k, lab in base.keys().items()],
                      "fixed": rule in FIXED, "kms_only": not base.lines, "narrow": rule in NARROW_RULES,
                      "code": base.to_dict(), "effective": eff.to_dict(), "changed": rule in cur.changed, "override": info["rules"].get(rule),
                      "advice": ADVICE.get(rule, ""), "report_advice": REPORT_ADVICE.get(rule, ""),
                      "see": [{"code": c, "title": t} for c, t in cur.see.get(rule, [])], "names": list(NAMES.get(rule, ()))})
    return {"success": True, "connected": root is not None, "editable": editable and root is not None, "reason": reason,
            "file": FILE, "exists": info["exists"], "rev": info["rev"], "updated": info["updated"],
            "origins": list(ORIGINS), "statuses": list(STATUSES), "rules": rules, "refs": info["refs"], "problems": info["problems"],
            "counts": {"rules": len(rules), "changed": len(cur.changed), "overridden": len(info["rules"]),
                       "no_lines": sum(1 for r in rules if not r["effective"]["lines"]), "refs": len(info["refs"]),
                       "by_origin": by_origin, "by_status": by_status}}


# ── 쓰기 ───────────────────────────────────────────────────────────────

def dump(data: dict) -> str:
    """사람이 고쳐 쓰기 좋은 모양 — 규칙마다 한 덩어리, 선 · 적용하지 않은 기준은 한 줄에 하나. json.loads 하면 같은 값이다."""
    def j(o) -> str:
        return json.dumps(o, ensure_ascii=False)

    parts = [f"  {j(k)}: {j(v)}" for k, v in data.items() if k not in ("rules", "refs")]
    blocks = []
    for rule, e in (data.get("rules") or {}).items():
        if not isinstance(e, dict):
            blocks.append(f"    {j(rule)}: {j(e)}")
            continue
        fields = []
        for k in [*[k for k in _RULE_KEYS if k in e], *[k for k in e if k not in _RULE_KEYS]]:
            if k == "lines" and isinstance(e[k], list) and e[k]:
                fields.append('      "lines": [\n' + ",\n".join(f"        {j(x)}" for x in e[k]) + "\n      ]")
            else:
                fields.append(f"      {j(k)}: {j(e[k])}")
        blocks.append(f"    {j(rule)}: {{\n" + ",\n".join(fields) + "\n    }" if fields else f"    {j(rule)}: {{}}")
    parts.append('  "rules": {' + ("\n" + ",\n".join(blocks) + "\n  }" if blocks else "}"))
    refs = data.get("refs") or []
    parts.append('  "refs": [' + ("\n" + ",\n".join(f"    {j(r)}" for r in refs) + "\n  ]" if refs else "]"))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def _ordered(rules: dict) -> dict:
    """규칙은 코드의 순서로(영역 · 판정 순서 그대로), 모르는 규칙은 뒤에 그대로."""
    known = [r for r in CRITERIA if r in rules]
    return {**{r: rules[r] for r in known}, **{r: v for r, v in rules.items() if r not in CRITERIA}}


def _read_for_write(root: Path) -> tuple[dict, str]:
    p = root / FILE
    if not p.exists():
        return {}, ""
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise KmsWriteError(f"{FILE} 을 읽지 못했습니다 — {e}", 409) from e
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise KmsWriteError(f"{FILE} 이 깨져 있습니다({e.lineno}번째 줄: {e.msg}) — 파일을 고친 뒤에 저장합니다", 409) from e
    if not isinstance(data, dict) or not isinstance(data.get("rules", {}), dict) or not isinstance(data.get("refs", []), list):
        raise KmsWriteError(f"{FILE} 의 모양이 다릅니다({{rules: {{…}}, refs: […]}} 가 아니다) — 파일을 고친 뒤에 저장합니다", 409)
    return data, text


def _commit(root: Path, data: dict, text: str, why: str) -> str:
    if not text:
        data = {"_설명": _DESC, **data}
    new = dump(data)
    if text:
        _keep(root, HISTORY, text, why, ".json")
    _write(root / FILE, new)
    return rev_of(new)


def _check_base(text: str, base: str, force: bool) -> str:
    rev = rev_of(text) if text else ""
    if rev != (base or "") and not force:
        raise KmsWriteError("판정 기준을 연 뒤에 파일이 바뀌었습니다(다른 창이나 손으로) — 지금 기준을 다시 불러온 뒤 고칩니다", 409, conflict=True)
    return rev


def save_rule(root: Path, rule: str, entry: dict | None, base: str = "", force: bool = False) -> dict:
    """규칙 하나의 덮어쓰기를 쓴다. entry=None 이면 덮어쓰기를 걷는다(코드의 기본으로). base = 화면이 연 판 — 그사이 바뀌었으면 409."""
    if rule not in CRITERIA:
        raise KmsWriteError(f"모르는 규칙입니다: {rule}", 404)
    with _write_lock:
        data, text = _read_for_write(root)
        rev = _check_base(text, base, force)
        rules = dict(data.get("rules") or {})
        old = rules.get(rule)
        if entry is None:
            if old is None:
                return {"rev": rev, "changed": False}
            del rules[rule]
            why = "되돌리기전"
        else:
            lib = load_library(root)
            clean, errs, _ = check_rule(rule, entry, set(lib["entries"]), strict=True)
            if errs:
                raise KmsWriteError("판정 기준이 틀렸습니다", 400, errors=errs)
            clean.pop("updated", None)
            if not clean:
                raise KmsWriteError("바꾼 것이 없습니다 — 코드의 기본으로 두려면 「코드의 기본으로」", 400, errors=["선 · 기준 버전 · 메모 · 같이 볼 항목 · 권고 중 하나는 있어야 한다"])
            if isinstance(old, dict) and {k: v for k, v in old.items() if k != "updated"} == clean:
                return {"rev": rev, "changed": False}
            rules[rule] = {**clean, "updated": date.today().isoformat()}
            why = "고치기전"
        new_rev = _commit(root, {**data, "rules": _ordered(rules), "refs": data.get("refs") or []}, text, why)
    logger.info("판정 기준: %s 를 %s", rule, "코드의 기본으로 되돌렸다" if entry is None else "고쳤다")
    return {"rev": new_rev, "changed": True}


def save_refs(root: Path, refs: list, base: str = "", force: bool = False) -> dict:
    """적용하지 않은 기준 목록을 통째로 쓴다(화면은 더하기 · 고치기 · 지우기를 목록으로 보낸다)."""
    with _write_lock:
        data, text = _read_for_write(root)
        rev = _check_base(text, base, force)
        clean, errs = check_refs(refs)
        if errs:
            raise KmsWriteError("적용하지 않은 기준이 틀렸습니다", 400, errors=errs)
        old, _ = check_refs(data.get("refs") or [])
        if old == clean and (text or not clean):
            return {"rev": rev, "changed": False}
        new_rev = _commit(root, {**data, "rules": _ordered(dict(data.get("rules") or {})), "refs": clean}, text, "고치기전")
    logger.info("판정 기준: 적용하지 않은 기준 %d개를 썼다", len(clean))
    return {"rev": new_rev, "changed": True}


def _main(argv: list[str]) -> int:
    """검사 — `python -m app.perf_criteria <KMS_DIR>`: 덮어쓴 규칙 · 적용하지 않은 기준 · 어긋난 것."""
    if len(argv) != 1:
        print("쓰는 법: python -m app.perf_criteria <KMS_DIR>")
        return 2
    root = Path(argv[0]).expanduser() / "library"
    if not root.is_dir():
        print(f"라이브러리 폴더가 없다: {root}")
        return 2
    cur, info = load_criteria(root)
    print(f"{FILE}: {'있음' if info['exists'] else '없음'} · 판 {info['rev'] or '-'} · 덮어쓴 규칙 {len(info['rules'])} (선을 바꾼 것 {len(cur.changed)}) · "
          f"적용하지 않은 기준 {len(info['refs'])} · 어긋난 것 {len(info['problems'])}")
    for rule, e in info["rules"].items():
        print(f"  {rule}: " + " · ".join(k for k in _RULE_KEYS if k in e))
    for p in info["problems"]:
        print(f"  ! {p}")
    return 1 if info["problems"] else 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
