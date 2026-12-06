"""⑥ DB성능관리 › 1.분석 — AWR 리포트 여러 장의 **두 구간 비교** (2026-12-05, 화면 「두 구간 비교」).

급한 AWR 분석은 문제 구간과, 견줄 정상 구간(같은 요일 · 같은 시각의 평소)을 받는다(0.수집-가이드). 두 구간을 나란히 놓고
무엇이 늘었나를 분석 순서대로 — 시간 구성(DB CPU · wait class) → 대기 이벤트 → Top SQL → Load Profile — 보여 주고,
한쪽 목록에만 보인 이벤트 · SQL 과 바뀐 초기화 파라미터를 짚는다. Oracle 의 AWR Compare Periods 리포트가 하는 일을 리포트 여러 장으로 한다.
판정은 하지 않는다(3단계 「2.진단결과」).

숫자의 뜻
  · 모든 값은 **초당** — 구간 길이로 나눈다. 길이가 다른 두 구간(정상 2시간 · 문제 40분)도 견줄 수 있다.
    시간은 평균 활성 세션(초/초)으로 적는다 — 1 이면 한 세션이 내내 그 일을 한 만큼.
  · 인스턴스마다 받은 리포트의 시간으로 나누고 인스턴스끼리 더한다. 빠진 리포트는 0 이 아니라 없는 것이다(나누는 시간에서도 빠진다).
  · 이벤트 · SQL 은 리포트의 상위 목록에 든 것만 있다 — 「정상 구간 목록에 없었다」 는 그때 없었다는 뜻이 아니다.

구간 고르기 — 서버는 받은 자료를 남기지 않는다. 화면 정의에 비교 재료(`compare_input` — 리포트마다의 숫자)를 실어 보내고,
화면에서 구간을 바꾸면 그 재료를 다시 받아 계산한다(`POST /api/perf/compare`, 표본은 서버가 만들어 둔 것을 쓴다).
기본 구간(`default_ranges`): ① 폴더 둘로 나눠 넣었으면 그 폴더(이름에 문제 · 정상 …이 있으면 그 뜻대로, 없으면 시간이 앞선 쪽이 정상)
② 시간이 떨어진 묶음이면 마지막 묶음(문제)과 그 앞 묶음(정상) ③ 아니면 부하가 가장 높았던 구간(문제)과, 지난주 · 전날의 같은 시각
— 없으면 바로 앞 구간(정상).
DB · LLM 을 쓰지 않는다.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from app.perf_awrset import (
    MAX_FG_EVENTS,
    MAX_REPORTS,
    MAX_SQL_ROWS,
    AwrSet,
    _db_time_s,
    _dur,
    _key_label,
    _r,
    wait_classes,
)
from app.perf_bundle import BundleError, _span, p_line, p_stats, p_table

INPUT_VERSION = 1
FMT = "%Y-%m-%d %H:%M"
A_NAME, B_NAME = "정상 구간", "문제 구간"
A_COLOR, B_COLOR, REST_COLOR = "cat-2", "cat-1", "text-muted"
MAX_ROWS = 30                 # 이벤트 · SQL 표의 줄 — 늘어난 순 25 + 가장 많이 준 5
MIN_AAS = 0.0005              # 이보다 작은 이벤트 · SQL 은 표에 넣지 않는다(한 시간에 2초 남짓)
MAX_INSTS = 64                # 재료의 인스턴스 수 — 되돌아온 재료를 믿지 않는다(인스턴스마다 화면을 한 벌 만든다)
_PROBLEM_WORDS = ("문제", "장애", "이슈", "느림", "느려", "지연", "저하", "problem", "issue", "slow", "incident", "abnormal")
_NORMAL_WORDS = ("정상", "평소", "평상", "기준", "normal", "baseline")


# ── 비교 재료 ─────────────────────────────────────────────────────────

def _folder_groups(s: AwrSet) -> tuple[list[str], dict[str, int]] | None:
    """리포트를 폴더 둘로 나눠 넣었나 — (폴더 이름 둘, 시간 자리 → 0 · 1).
    공통 윗 폴더를 걷은 다음 단계의 이름으로 가른다. 폴더가 없거나 하나 · 셋 이상이면, 또는 한 시간 자리에
    두 폴더의 리포트가 같이 있으면(노드별로 나눈 폴더) None."""
    parts = [[p for p in (r.get("folder") or "").split("/") if p] for r in s.reports]
    if not parts or any(not p for p in parts):
        return None
    common = 0
    while all(len(p) > common for p in parts) and len({p[common] for p in parts}) == 1:
        common += 1
    if any(len(p) <= common for p in parts):
        return None
    names = sorted({p[common] for p in parts})
    if len(names) != 2:
        return None
    slot_group: dict[str, int] = {}
    for r, p in zip(s.reports, parts, strict=True):
        g = names.index(p[common])
        if slot_group.setdefault(s.slot_of(r), g) != g:
            return None
    return names, slot_group


def compare_input(s: AwrSet) -> dict | None:
    """비교 재료 — 리포트마다의 숫자(구간 길이 · DB Time · wait class · 이벤트 · Load Profile · SQL · 파라미터). 시간 자리가 둘 이상일 때만.
    화면 정의에 실려 브라우저로 가고, 구간을 바꾸면 되돌아온다 — 숫자만 담는다(SQL 글은 앞부분 80자, 모듈 이름)."""
    if len(s.slots) < 2:
        return None
    idx = {slot: k for k, slot in enumerate(s.slots)}
    ends = []
    for slot, lab in zip(s.slots, s.labels, strict=True):
        here = [s.at[i][slot] for i in s.insts if slot in s.at[i]]
        if s.timed:
            e = [r["end"] for r in here if r["end"]]
            ends.append(max(e).strftime(FMT) if e else lab)
        else:
            e = [int(r["end_snap"]) for r in here if r["end_snap"] is not None]
            ends.append(f"스냅샷 {max(e)}" if e else lab)
    psets: list[dict] = []
    pidx: dict[tuple, int] = {}
    ev_cls: dict[str, str] = {}
    info: dict[str, list[str]] = {}
    reps: list[dict] = []
    for r in sorted(s.reports, key=lambda r: (idx[s.slot_of(r)], r["inst"])):
        sec, dbt = _dur(r), _db_time_s(r)
        if not sec or dbt is None:          # 길이나 DB Time 을 모르면 초당으로 못 바꾼다
            continue
        for e in r["top10"]:
            if e["cls"]:
                ev_cls.setdefault(e["event"], e["cls"])
        # 시간 구성은 포그라운드 표로 — 전체 표(Wait Classes by Total Wait Time)는 백그라운드 프로세스의 대기까지 들어 합이 DB Time 을 넘는다
        # (실제 19c 리포트에서 본 일 — 합성 표본으로는 안 보였다). 포그라운드 표가 없는 리포트만 전체 표로, 표시를 남긴다. 고르는 규칙은 「대기」 화면과 하나다.
        got, how = wait_classes(r)
        wc = {c: round(v["time"], 3) for c, v in got.items()}
        if "DB CPU" not in wc and r["cpu"] is not None:      # 표에 DB CPU 줄이 없으면 Load Profile 의 값으로
            wc["DB CPU"] = round(r["cpu"] * sec, 3)
        wsrc = {"fg": {}, "full": {"wa": 1}}.get(how, {"wn": 1})      # wa = 전체 표를 썼다 · wn = wait class 표가 없다(DB CPU 만)
        sql: dict[str, list] = {}
        for q in r["sql_elapsed"]:
            el = q["elapsed"] if q["elapsed"] is not None else q["value"]
            if el is None:
                continue
            sql[q["sql_id"]] = [round(el, 3), q["execs"] or 0, q["pct_cpu"]]
            i = info.setdefault(q["sql_id"], ["", ""])
            i[0], i[1] = i[0] or q["module"], i[1] or q["text"]
        key = tuple(r["params"])
        if key not in pidx:
            pidx[key] = len(psets)
            psets.append({n: v for n, v in r["params"] if n})
        reps.append({
            "s": idx[s.slot_of(r)], "i": r["inst"], "sec": round(sec, 1), "dbt": round(dbt, 3),
            "cpu": None if r["cpu"] is None else round(r["cpu"] * sec, 3), "wc": wc, **wsrc,
            "ev": {e["event"]: [round(e["time"], 3), e["waits"] or 0] for e in r["fg"] if e["time"] is not None},
            "lp": {k: v for k, v in r["load"].items() if v is not None}, "sql": sql, "host": r["host_busy"], "p": pidx[key],
        })
    if not reps or len({r["s"] for r in reps}) < 2:
        return None
    groups = _folder_groups(s)
    inp = {
        "v": INPUT_VERSION, "insts": [[i, s.inst_name(i)] for i in s.insts], "timed": s.timed, "starts": list(s.labels), "ends": ends,
        "interval": s.interval, "reps": reps, "ev_cls": ev_cls, "sql_info": info, "psets": psets,
        "lp_names": list(dict.fromkeys(k for r in s.reports for k in r["load"])),
        "groups": groups[0] if groups else None, "slot_group": [groups[1].get(slot) for slot in s.slots] if groups else None,
    }
    inp["default"] = default_ranges(inp)
    return inp


# ── 기본 구간 ─────────────────────────────────────────────────────────

def _role(name: str) -> str:
    n = name.lower()
    if any(w in n for w in _PROBLEM_WORDS):
        return "problem"
    if any(w in n for w in _NORMAL_WORDS):
        return "normal"
    return ""


def default_ranges(inp: dict) -> dict:
    """처음 보여 줄 두 구간 — {a: [첫 자리,끝 자리], b: […], how: folder|runs|peak, why: 화면에 적는 까닭}. a = 정상 구간, b = 문제 구간."""
    n = len(inp["starts"])
    total, count = [0.0] * n, [0] * n
    for r in inp["reps"]:
        total[r["s"]] += r["dbt"] / r["sec"]
        count[r["s"]] += 1

    groups, sg = inp.get("groups"), inp.get("slot_group")
    if groups and sg and len(groups) == 2:          # ① 폴더 둘
        idx = [[k for k in range(n) if sg[k] == g] for g in (0, 1)]
        if all(idx) and (idx[0][-1] < idx[1][0] or idx[1][-1] < idx[0][0]):
            roles = [_role(g) for g in groups]
            if roles.count("problem") == 1:
                b = roles.index("problem")
            elif roles.count("normal") == 1:
                b = 1 - roles.index("normal")
            else:
                b = 0 if idx[0][0] > idx[1][0] else 1
            a = 1 - b
            why = f"폴더 둘로 나눠 넣었다 — 정상 구간 「{groups[a]}」 · 문제 구간 「{groups[b]}」"      # 폴더 이름 뒤에 조사를 붙이지 않는다(받침을 모른다)
            if not (roles[a] or roles[b]):
                why += "(이름으로 가리지 못해 시간이 앞선 쪽을 정상으로)"
            return {"a": [idx[a][0], idx[a][-1]], "b": [idx[b][0], idx[b][-1]], "how": "folder", "why": why}

    interval = inp.get("interval") or 60
    dts = [datetime.strptime(x, FMT) for x in inp["starts"]] if inp.get("timed") else None
    if dts:                                          # ② 시간이 떨어진 묶음 — 리포트 한두 장이 빠진 것은 끊긴 것으로 보지 않는다
        gap = timedelta(minutes=max(2.5 * interval, 60))
        runs = [[0]]
        for k in range(1, n):
            if dts[k] - dts[k - 1] > gap:
                runs.append([k])
            else:
                runs[-1].append(k)
        if len(runs) >= 2:
            ra, rb = runs[-2], runs[-1]
            return {"a": [ra[0], ra[-1]], "b": [rb[0], rb[-1]], "how": "runs",
                    "why": f"시간이 떨어진 묶음 {len(runs)}개 — 마지막 묶음을 문제 구간, 그 앞 묶음을 정상 구간으로"}

    peak = max(range(n), key=lambda k: total[k])     # ③ 부하가 가장 높았던 구간
    if dts:
        tol = timedelta(minutes=interval / 2)
        for days, word in ((7, "지난주"), (1, "전날")):
            want = dts[peak] - timedelta(days=days)
            k = next((k for k in range(n) if abs(dts[k] - want) <= tol), None)
            if k is not None:
                return {"a": [k, k], "b": [peak, peak], "how": "peak", "why": f"부하가 가장 높았던 구간을 문제 구간, {word} 같은 시각을 정상 구간으로"}
    full = [k for k in range(n) if k != peak and count[k] == len(inp["insts"])]
    before, after = [k for k in full if k < peak], [k for k in full if k > peak]
    k = before[-1] if before else after[0] if after else (peak - 1 if peak else peak + 1)
    why = f"부하가 가장 높았던 구간을 문제 구간, 그 {'앞' if k < peak else '뒤'}의 구간을 정상 구간으로"
    if abs(k - peak) > 1:
        why += " — 리포트가 빠진 구간은 건너뛰었다"
    return {"a": [k, k], "b": [peak, peak], "how": "peak", "why": why}


# ── 한 구간 모으기 ────────────────────────────────────────────────────

def _period(inp: dict, rng: list[int], inst: int | None) -> dict:
    """구간 하나(시간 자리 lo ~ hi, 인스턴스 하나 또는 전체)의 초당 값.
    이벤트 · SQL · wait class 는 인스턴스마다 받은 리포트 전체의 시간으로 나눈다(목록에 없던 리포트는 0). Load Profile · 호스트 CPU 는
    리포트마다 이미 초당 · 비율인 값이라 그 값이 있는 리포트의 시간으로 가중해 평균한다. 인스턴스끼리는 더한다(호스트 CPU 는 따로)."""
    lo, hi = rng
    reps = [r for r in inp["reps"] if lo <= r["s"] <= hi and (inst is None or r["i"] == inst)]
    by: dict[int, list[dict]] = {}
    for r in reps:
        by.setdefault(r["i"], []).append(r)
    wc: dict[str, float] = {}
    ev: dict[str, dict] = {}
    sql: dict[str, dict] = {}
    lp: dict[str, float] = {}
    aas_by: dict[int, float] = {}
    host: dict[int, float] = {}
    cpu = None
    for i, rs in by.items():
        sec = sum(r["sec"] for r in rs)
        aas_by[i] = sum(r["dbt"] for r in rs) / sec
        cpus = [r["cpu"] for r in rs if r["cpu"] is not None]
        if cpus:
            cpu = (cpu or 0.0) + sum(cpus) / sec
        hs = [(r["host"], r["sec"]) for r in rs if r["host"] is not None]
        if hs:
            host[i] = sum(v * w for v, w in hs) / sum(w for _, w in hs)
        num: dict[str, float] = {}
        den: dict[str, float] = {}
        for r in rs:
            for c, t in r["wc"].items():
                wc[c] = wc.get(c, 0.0) + t / sec
            for e, (t, w) in r["ev"].items():
                a = ev.setdefault(e, {"t": 0.0, "w": 0.0, "T": 0.0, "W": 0.0})
                a["t"] += t / sec
                a["w"] += (w or 0) / sec
                a["T"] += t
                a["W"] += w or 0
            for q, (el, ex, pc) in r["sql"].items():
                a = sql.setdefault(q, {"el": 0.0, "ex": 0.0, "EL": 0.0, "EX": 0.0, "unf": 0, "n": 0, "C": 0.0, "CE": 0.0})
                a["el"] += el / sec
                a["ex"] += (ex or 0) / sec
                a["EL"] += el
                a["EX"] += ex or 0
                a["unf"] += 1 if el and not ex else 0
                a["n"] += 1
                if pc is not None:
                    a["C"] += el * pc / 100
                    a["CE"] += el
            for k, v in r["lp"].items():
                num[k] = num.get(k, 0.0) + v * r["sec"]
                den[k] = den.get(k, 0.0) + r["sec"]
        for k in num:
            lp[k] = lp.get(k, 0.0) + num[k] / den[k]
    for a in ev.values():
        a["avg"] = a["T"] / a["W"] * 1000 if a["W"] else None
    for a in sql.values():
        a["per"] = a["EL"] / a["EX"] if a["EX"] else None
        a["pcpu"] = a["C"] / a["CE"] * 100 if a["CE"] else None      # 경과시간 중 CPU — 경과시간으로 가중
    last: dict[int, dict] = {}
    for r in reps:
        if r["i"] not in last or r["s"] >= last[r["i"]]["s"]:
            last[r["i"]] = r
    want = [i for i, _ in inp["insts"]] if inst is None else [inst]
    have = {(r["s"], r["i"]) for r in reps}
    slots = sorted({r["s"] for r in inp["reps"] if lo <= r["s"] <= hi})
    return {
        "lo": lo, "hi": hi, "reps": len(reps), "insts": sorted(by), "n_by": {i: len(rs) for i, rs in by.items()},
        "aas": sum(aas_by.values()) if aas_by else None, "cpu": cpu, "aas_by": aas_by, "host": host,
        "wc": wc, "ev": ev, "sql": sql, "lp": lp,
        "wa": sum(1 for r in reps if r.get("wa")), "wn": sum(1 for r in reps if r.get("wn")),
        "params": {i: inp["psets"][r["p"]] for i, r in last.items() if isinstance(r.get("p"), int) and 0 <= r["p"] < len(inp["psets"])},
        "missing": [(k, i) for k in slots for i in want if (k, i) not in have],
    }


# ── 화면 ─────────────────────────────────────────────────────────────

def _d(a, b, nd: int = 3):
    """차이(문제 − 정상). 한쪽이 없으면 0 으로 본다 — 목록에 없던 것. 반올림해 0 이 된 음수는 -0.0 이 아니라 0.0 으로."""
    return None if a is None and b is None else round((b or 0) - (a or 0), nd) + 0.0


def _ratio(a, b):
    return round(b / a, 2) if a and b is not None and a > 0 else None


def _pct(v, whole):
    return round(v / whole * 100, 1) if v is not None and whole else None


def _num(v, nd: int = 2) -> str:
    return "—" if v is None else f"{v:,.{nd}f}"


def _change(a, b) -> str:
    if a and b is not None and a > 0:
        return f"×{b / a:.1f} ({b - a:+,.2f})"
    return "정상 구간 값 없음" if b else ""


def _cap(rows: list[list], key: int) -> list[list]:
    rows.sort(key=lambda x: -(x[key] or 0))
    return rows if len(rows) <= MAX_ROWS else rows[: MAX_ROWS - 5] + rows[-5:]


def _check(inp) -> None:
    bad = BundleError("비교 재료의 모양이 맞지 않습니다 — 자료를 다시 넣어 주세요.")
    if not isinstance(inp, dict) or inp.get("v") != INPUT_VERSION:
        raise BundleError("비교 재료가 없거나 이 판의 것이 아닙니다 — 자료를 다시 넣어 주세요.")
    starts, ends, reps = inp.get("starts"), inp.get("ends"), inp.get("reps")
    if not (isinstance(starts, list) and isinstance(ends, list) and isinstance(reps, list)) or not reps or len(starts) != len(ends) \
            or len(starts) > MAX_REPORTS or len(reps) > MAX_REPORTS or not isinstance(inp.get("psets"), list):
        raise bad
    insts = inp.get("insts")
    if not isinstance(insts, list) or not 0 < len(insts) <= MAX_INSTS \
            or any(not (isinstance(x, list) and len(x) == 2 and isinstance(x[0], int) and isinstance(x[1], str)) for x in insts):
        raise bad
    n = len(starts)
    for r in reps:
        if not isinstance(r, dict) or not isinstance(r.get("s"), int) or not 0 <= r["s"] < n or not isinstance(r.get("sec"), (int, float)) \
                or r["sec"] <= 0 or not isinstance(r.get("dbt"), (int, float)):
            raise bad


def _clamp(rng, n: int) -> list[int]:
    try:
        lo, hi = (int(x) for x in rng)
    except (TypeError, ValueError):
        raise BundleError("구간은 [첫 자리, 끝 자리] 두 숫자입니다.") from None
    lo, hi = min(lo, hi), max(lo, hi)
    if lo < 0 or hi >= n:
        raise BundleError(f"구간이 자료 밖입니다(0 ~ {n - 1}).")
    return [lo, hi]


def screen_compare(inp: dict, a: list[int] | None = None, b: list[int] | None = None) -> dict:
    """「두 구간 비교」 화면 — a = 정상 구간, b = 문제 구간(시간 자리 번호 [첫, 끝]). 비우면 기본 구간."""
    _check(inp)
    n = len(inp["starts"])
    d = inp.get("default")
    if not (isinstance(d, dict) and isinstance(d.get("a"), list) and isinstance(d.get("b"), list)):
        d = default_ranges(inp)
    a, b = _clamp(a or d["a"], n), _clamp(b or d["b"], n)
    insts = inp["insts"]
    keys = (["00"] if len(insts) > 1 else []) + [f"{i:02d}" for i, _ in insts]
    panels: list[dict] = []
    for key in keys:      # 3.보고서는 맨 앞(전체, 인스턴스가 하나면 그 인스턴스)의 패널만 key 로 찾는다
        panels += _panels(inp, a, b, None if key == "00" else int(key), {"inst": key}, rk=key == keys[0])
    pickers = [{"key": "inst", "label": "인스턴스", "options": [{"value": k, "label": _key_label(k)} for k in keys]}] if len(keys) > 1 else []
    return {"id": "compare", "label": "두 구간 비교", "pickers": pickers, "panels": panels,
            "compare": {"starts": inp["starts"], "ends": inp["ends"], "a": a, "b": b,
                        "default": {"a": d["a"], "b": d["b"], "how": d.get("how", ""), "why": d.get("why", "")}}}


def _panels(inp: dict, a: list[int], b: list[int], inst: int | None, tag: dict, rk: bool = False) -> list[dict]:
    A, B = _period(inp, a, inst), _period(inp, b, inst)

    def K(name: str) -> str:
        return f"cmp.{name}" if rk else ""
    names = {i: nm for i, nm in inp["insts"]}
    starts, ends = inp["starts"], inp["ends"]
    multi = inst is None and len(inp["insts"]) > 1
    if not A["reps"] or not B["reps"]:
        empty = A_NAME if not A["reps"] else B_NAME
        return [{**p_table("두 구간 비교", ["무엇", "어떻게 했나"], [[f"{empty}에 리포트가 없다",
                 "이 인스턴스는 그 구간의 리포트가 없다 — 구간이나 인스턴스를 바꿔 고른다"]], [], key=K("empty")), "tags": tag}]

    def where(P) -> str:
        s, e = starts[P["lo"]], ends[P["hi"]]
        if not inp["timed"]:
            return f"{s} ~ {e}"
        return f"{s[5:]} ~ {e[11:] if s[:10] == e[:10] else e[5:]}"

    def length(P) -> str:
        return _span(starts[P["lo"]], ends[P["hi"]]) or f"{P['hi'] - P['lo'] + 1}구간"

    panels: list[dict] = []
    src_lp = ["AWR › Load Profile"]

    # 요약 — 두 구간 · 평균 활성 세션 · CPU 비중 · 가장 크게 늘어난 시간과 SQL
    cpu_a = A["cpu"] / A["aas"] * 100 if A["cpu"] is not None and A["aas"] else None
    cpu_b = B["cpu"] / B["aas"] * 100 if B["cpu"] is not None and B["aas"] else None
    grew = sorted(set(A["wc"]) | set(B["wc"]), key=lambda c: -((B["wc"].get(c) or 0) - (A["wc"].get(c) or 0)))
    top_c = grew[0] if grew and (B["wc"].get(grew[0]) or 0) > (A["wc"].get(grew[0]) or 0) else None
    sq_grew = sorted(set(A["sql"]) | set(B["sql"]), key=lambda q: -((B["sql"].get(q) or {}).get("el", 0) - (A["sql"].get(q) or {}).get("el", 0)))
    top_q = sq_grew[0] if sq_grew and (B["sql"].get(sq_grew[0]) or {}).get("el", 0) > (A["sql"].get(sq_grew[0]) or {}).get("el", 0) else None

    def grew_hint(va, vb) -> str:
        return f"{_num(va)} → {_num(vb)} 세션 ({(vb or 0) - (va or 0):+,.2f})"
    panels.append({**p_stats([
        {"label": A_NAME, "value": length(A), "hint": f"{where(A)} · 리포트 {A['reps']}장"},
        {"label": B_NAME, "value": length(B), "hint": f"{where(B)} · 리포트 {B['reps']}장"},
        {"label": "평균 활성 세션", "value": f"{_num(A['aas'])} → {_num(B['aas'])}", "hint": _change(A["aas"], B["aas"])},
        {"label": "DB Time 중 CPU", "value": f"{cpu_a:.0f}% → {cpu_b:.0f}%" if cpu_a is not None and cpu_b is not None else None, "hint": "DB CPU ÷ DB Time"},
        {"label": "가장 크게 늘어난 시간", "value": top_c, "hint": grew_hint(A["wc"].get(top_c), B["wc"].get(top_c)) if top_c else ""},
        {"label": "가장 크게 늘어난 SQL", "value": top_q,
         "hint": (grew_hint((A["sql"].get(top_q) or {}).get("el"), B["sql"][top_q]["el"]) + " · " + inp["sql_info"].get(top_q, ["", ""])[1][:30]) if top_q else ""},
    ], key=K("stats")), "tags": tag})

    # 시간 축 위의 두 구간
    per_slot: list[float | None] = [None] * len(starts)
    for r in inp["reps"]:
        if inst is None or r["i"] == inst:
            per_slot[r["s"]] = (per_slot[r["s"]] or 0.0) + r["dbt"] / r["sec"]

    def part(cond) -> list:
        return [_r(v) if cond(k) else None for k, v in enumerate(per_slot)]

    def in_a(k):
        return a[0] <= k <= a[1]

    def in_b(k):
        return b[0] <= k <= b[1]
    series = [{"name": "그 밖", "data": part(lambda k: not in_a(k) and not in_b(k)), "color": REST_COLOR},
              {"name": A_NAME, "data": part(in_a), "color": A_COLOR}, {"name": B_NAME, "data": part(in_b), "color": B_COLOR}]
    panels.append(p_line("평균 활성 세션 — 두 구간의 자리", starts, [x for x in series if any(v is not None for v in x["data"])], "세션", src_lp,
                         note="고른 두 구간을 색으로 나눴다. 구간은 위에서 바꾼다." + (" 인스턴스의 합." if multi else ""), wide=True, tags=tag, key=K("aas")))

    # 시간 구성 — DB CPU · wait class
    src_wc = ["AWR › Foreground Wait Class", "AWR › Load Profile"] + (["AWR › Wait Classes by Total Wait Time"] if A["wa"] or B["wa"] else [])
    classes = sorted(set(A["wc"]) | set(B["wc"]), key=lambda c: -(B["wc"].get(c) or 0))
    shown = [c for c in classes if max(A["wc"].get(c) or 0, B["wc"].get(c) or 0) >= 0.005]
    if shown:
        panels.append(p_line("시간 구성 — 무엇이 늘었나", shown,
                             [{"name": A_NAME, "data": [_r(A["wc"].get(c) or 0, 3) for c in shown], "color": A_COLOR},
                              {"name": B_NAME, "data": [_r(B["wc"].get(c) or 0, 3) for c in shown], "color": B_COLOR}],
                             "평균 활성 세션", src_wc, note="DB CPU 와 wait class 마다 평균 활성 세션(초/초) — 두 막대의 차이가 문제 구간에 더 든 시간이다. "
                                                         "세션이 기다린 시간(포그라운드)만 — 백그라운드 프로세스의 대기는 DB Time 에 들지 않는다.",
                             wide=True, bar=True, tags=tag, key=K("class_bar")))
    rows = [["DB Time(합계)", _r(A["aas"], 3), _r(B["aas"], 3), _d(A["aas"], B["aas"]), _ratio(A["aas"], B["aas"]), 100.0, 100.0]]
    body = [[c, _r(A["wc"].get(c), 3), _r(B["wc"].get(c), 3), _d(A["wc"].get(c), B["wc"].get(c)), _ratio(A["wc"].get(c), B["wc"].get(c)),
             _pct(A["wc"].get(c), A["aas"]), _pct(B["wc"].get(c), B["aas"])]
            for c in classes if max(A["wc"].get(c) or 0, B["wc"].get(c) or 0) >= MIN_AAS]      # 두 구간 모두 0 인 class(Queueing …)는 뺀다
    body.sort(key=lambda x: -(x[3] or 0))
    panels.append(p_table("시간 구성 — 정상 대 문제", ["항목", "정상(세션)", "문제(세션)", "차이", "배율", "정상 중 %", "문제 중 %"], rows + body, src_wc, tags=tag,
                          note="늘어난 순. 세션 = 평균 활성 세션(초/초), 배율 = 문제 ÷ 정상, % = DB Time 대비. 항목의 합은 DB Time 에 가깝지만 어긋날 수 있다 — "
                               "DB Time 과 대기 시간을 오라클이 따로 재기 때문이다(리포트의 Foreground Wait Class 위에 적힌 'Captured Time … of Total DB time' 이 "
                               "그 비율). 두 구간 모두 거의 0 인 class 는 뺐다.", key=K("class")))

    # 대기 이벤트
    rows = []
    for e in set(A["ev"]) | set(B["ev"]):
        ea, eb = A["ev"].get(e), B["ev"].get(e)
        ta, tb = ea and ea["t"], eb and eb["t"]
        if max(ta or 0, tb or 0) < MIN_AAS:
            continue
        note = "정상 구간 목록에 없었다" if ea is None else "문제 구간 목록에 없었다" if eb is None else ""
        if not note and ea["avg"] and eb["avg"] and not 0.5 < eb["avg"] / ea["avg"] < 2:
            note = f"평균 대기 ×{eb['avg'] / ea['avg']:.1f}"
        elif not note and ea["w"] and eb["w"] and not 0.5 < eb["w"] / ea["w"] < 2:
            note = f"대기 횟수 ×{eb['w'] / ea['w']:.1f}"
        rows.append([e, inp["ev_cls"].get(e, ""), _r(ta, 3), _r(tb, 3), _d(ta, tb), _r(ea and ea["avg"], 3), _r(eb and eb["avg"], 3),
                     _r(ea and ea["w"], 2), _r(eb and eb["w"], 2), note])
    if rows:
        panels.append(p_table("대기 이벤트 — 정상 대 문제", ["이벤트", "Wait class", "정상(세션)", "문제(세션)", "차이", "정상 평균(ms)", "문제 평균(ms)",
                                                       "정상 대기(회/초)", "문제 대기(회/초)", "비고"], _cap(rows, 4), ["AWR › Foreground Wait Events"], tags=tag,
                              note="늘어난 순(가장 많이 준 것은 맨 아래). 평균 = 대기 시간 합 ÷ 횟수 합. 평균이 늘었으면 한 번이 느려진 것이고, "
                                   "횟수가 늘었으면 일이 많아진 것이다. Wait class 는 Top 10 표에 한 번이라도 든 이벤트만 채워진다.", key=K("events")))

    # Top SQL
    rows = []
    for q in set(A["sql"]) | set(B["sql"]):
        sa, sb = A["sql"].get(q), B["sql"].get(q)
        ea, eb = sa and sa["el"], sb and sb["el"]
        if max(ea or 0, eb or 0) < MIN_AAS:
            continue
        notes = []
        if sa is None:
            notes.append("정상 구간 목록에 없었다")
        elif sb is None:
            notes.append("문제 구간 목록에 없었다")
        else:
            if sa["per"] and sb["per"] and not 0.5 < sb["per"] / sa["per"] < 2:
                notes.append(f"건당 ×{sb['per'] / sa['per']:.1f}")
            if sa["ex"] and sb["ex"] and not 0.5 < sb["ex"] / sa["ex"] < 2:
                notes.append(f"실행 ×{sb['ex'] / sa['ex']:.1f}")
            if sa["pcpu"] is not None and sb["pcpu"] is not None and abs(sb["pcpu"] - sa["pcpu"]) >= 30:
                notes.append(f"CPU 비중 {sa['pcpu']:.0f}% → {sb['pcpu']:.0f}%")
        if (sa and sa["unf"]) or (sb and sb["unf"]):
            notes.append("실행 0회인 리포트가 있다 — 건당은 참고만")
        module, text = (inp["sql_info"].get(q) or ["", ""])[:2]
        rows.append([q, _r(ea, 3), _r(eb, 3), _d(ea, eb), _r(sa and sa["ex"] * 3600, 1), _r(sb and sb["ex"] * 3600, 1),
                     _r(sa and sa["per"], 4), _r(sb and sb["per"], 4), " · ".join(notes), module, text])
    if rows:
        panels.append(p_table("Top SQL — 정상 대 문제", ["SQL ID", "정상(세션)", "문제(세션)", "차이", "정상 실행(회/시)", "문제 실행(회/시)",
                                                    "정상 건당(초)", "문제 건당(초)", "비고", "모듈", "SQL(앞부분)"], _cap(rows, 3),
                              ["AWR › SQL ordered by Elapsed Time"], tags=tag,
                              note="경과시간이 늘어난 순. 세션 = 경과시간 ÷ 구간 길이(그 SQL 이 평균 몇 세션을 썼나). 건당 = 경과시간 합 ÷ 실행 합 — "
                                   "실행이 그대로인데 건당이 뛰면 실행계획 · 데이터량 · 대기가 달라진 것이다. CPU 비중(경과시간 중 CPU)이 크게 바뀐 것도 비고에 적는다 — "
                                   "CPU 위주가 I/O 위주로 바뀌었으면 읽는 길이 달라진 것일 수 있다. 한 SQL 을 시간 흐름으로 보려면 「SQL 추적」.", key=K("sql")))

    # Load Profile
    rows = []
    for name in inp["lp_names"]:
        va, vb = A["lp"].get(name), B["lp"].get(name)
        if va is not None or vb is not None:
            rows.append([name, _r(va), _r(vb), _d(va, vb, 2), _ratio(va, vb)])
    if rows:
        panels.append(p_table("Load Profile — 정상 대 문제(초당)", ["지표", "정상", "문제", "차이", "배율"], rows, src_lp, tags=tag,
                              note="리포트마다 초당인 값을 리포트 길이로 가중해 평균했다" + (" — 인스턴스끼리 더했다." if multi else "."), key=K("lp")))

    # 인스턴스 — 쏠림
    if multi:
        rows = []
        for i, nm in inp["insts"]:
            va, vb = A["aas_by"].get(i), B["aas_by"].get(i)
            rows.append([nm, _r(va), _r(vb), _d(va, vb, 2), _pct(vb, B["aas"]), _r(A["host"].get(i), 1), _r(B["host"].get(i), 1),
                         A["n_by"].get(i, 0), B["n_by"].get(i, 0)])
        panels.append(p_table("인스턴스 — 정상 대 문제", ["인스턴스", "정상(세션)", "문제(세션)", "차이", "문제 구간 몫 %", "정상 호스트 CPU %", "문제 호스트 CPU %",
                                                    "정상 리포트", "문제 리포트"], rows, src_lp + ["AWR › Host CPU"], tags=tag,
                              note="세션 = 평균 활성 세션. 호스트 CPU = 100 − %Idle 의 시간 가중 평균(그 서버의 모든 것).", key=K("insts")))

    # 바뀐 초기화 파라미터
    rows = []
    for i in ([inst] if inst is not None else [i for i, _ in inp["insts"]]):
        pa, pb = A["params"].get(i), B["params"].get(i)
        if pa is None or pb is None:
            continue
        for k in sorted(set(pa) | set(pb)):
            if pa.get(k) != pb.get(k):
                rows.append([k, names.get(i, str(i)), pa.get(k, "(기본값)"), pb.get(k, "(기본값)")])
    if rows:
        panels.append(p_table("바뀐 초기화 파라미터", ["파라미터", "인스턴스", "정상 구간", "문제 구간"], rows, ["AWR › init.ora Parameters"], tags=tag,
                              note="구간마다 가장 나중 리포트의 값(그 리포트 구간의 시작 시점). 리포트에는 기본값에서 바꾼 것만 나온다 — 한쪽에만 있으면 다른 쪽은 기본값이었다.",
                              key=K("params")))

    # 견주기 전에 볼 것
    notes = []
    if a[0] <= b[1] and b[0] <= a[1]:
        notes.append(["두 구간이 겹친다", f"겹친 시간 자리 {min(a[1], b[1]) - max(a[0], b[0]) + 1}개가 양쪽에 들어갔다 — 차이가 작게 나온다"])
    for P, nm in ((A, A_NAME), (B, B_NAME)):
        if P["missing"]:
            miss = [f"{names.get(i, i)} {starts[k][5:] if inp['timed'] else starts[k]}" for k, i in P["missing"]]
            notes.append([f"{nm} — 빠진 리포트 {len(miss)}장", " · ".join(miss[:8]) + (" …" if len(miss) > 8 else "") + " — 받은 리포트의 시간으로만 나눴다"])
    if multi and set(A["insts"]) != set(B["insts"]):
        only = [f"{names.get(i, i)}({'정상' if i in A['insts'] else '문제'} 구간에만)" for i in sorted(set(A["insts"]) ^ set(B["insts"]))]
        notes.append(["인스턴스가 다르다", " · ".join(only) + " — 전체의 합끼리는 견주기 어렵다. 인스턴스를 골라 본다"])
    wa, wn = A["wa"] + B["wa"], A["wn"] + B["wn"]
    if wa:
        notes.append([f"시간 구성 — 전체 wait class 표를 쓴 리포트 {wa}장", "포그라운드 표가 없는 리포트라 백그라운드 프로세스의 대기까지 든 표로 더했다 — "
                      "그 구간에서는 시간 구성의 합이 DB Time 을 넘을 수 있다"])
    if wn:
        notes.append([f"시간 구성 — wait class 표가 없는 리포트 {wn}장", "DB CPU 만 들어갔다 — 그 리포트의 대기는 「대기 이벤트」 표로 본다"])
    notes.append(["값은 모두 초당", "구간 길이로 나눴다 — 길이가 다른 두 구간도 견줄 수 있다. 시간은 평균 활성 세션(초/초)."])
    notes.append(["목록에 든 것만", f"리포트마다 대기 이벤트는 상위 {MAX_FG_EVENTS}개, SQL 은 {MAX_SQL_ROWS}개까지 읽는다 — "
                                "「목록에 없었다」 는 그때 없었다는 뜻이 아니라 상위에 들지 못했다는 뜻이다."])
    panels.append(p_table("견주기 전에 볼 것", ["무엇", "어떻게 했나"], notes, [], tags=tag, key=K("notes")))
    return panels
