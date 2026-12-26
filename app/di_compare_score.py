"""문서 변경 영향도 분석 — 세 방식의 답(`di_compare.Answer`)을 글을 읽고 정해 둔 정답표와 비교한다. 설계 `docs/design/10` 10.2 · 10.6.

정답표는 방식을 앱에 넣기 **전에** 글을 읽고 정한다. 조항은 그래프의 짧은 이름에서 `d:` 를 뗀 것이다(`G03_a8`).

정답표(TOML) — 개정된 외부 조항마다 하나
  [[group]]
  node = "바뀐 외부 조"
  [group.fix]     고칠 조항 = { how, fact, why } — fact 는 고칠 내용까지 맞았나를 보는 정규식 하나. 그 조의 현행 글에는 없는 말이어야 한다
  [group.check]   함께 확인할 조항 = { how, why }
  [group.ok]      nodes = [골라도 맞았다고도 틀렸다고도 세지 않는 것 …]
how — 바뀐 외부 조항과 글에서 어떻게 이어지는가: cite 외부 조항을 인용한다 · mean 인용 없이 같은 일을 정했거나 같은 것을 다른 말로 부른다 · via 다른 내규를 거쳐 이어진다

세는 법
  · 고칠 조항과 함께 확인할 조항을 서로 바꿔 적은 것은 찾은 것으로 친다. 정답에도 허용에도 없는 것을 고르면 「잘못 고른 것」이다.
  · 온톨로지 방식의 검토 후보(`Answer.near`)는 찾은 것에도 잘못 고른 것에도 넣지 않고 따로 센다.
  · 여러 번 돌렸으면 번마다 세고, 정답 가운데 모든 번에서 찾은 것(steady)과 한 번이라도 찾은 것(ever)을 함께 적는다.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app.di_compare import CHECK, FIX, METHODS, Answer

HOW = {"cite": "외부 조항을 인용한 조항", "mean": "인용 없이 같은 일을 정한 조항", "via": "다른 내규를 거쳐 이어진 조항"}


@dataclass
class Grade:
    """답 하나(방식 하나, 개정 조항 하나, 한 번)를 센 것."""
    fix: set[str] = field(default_factory=set)            # 찾은 고칠 조항
    right: set[str] = field(default_factory=set)          # 그 가운데 고칠 내용까지 맞은 것
    check: set[str] = field(default_factory=set)
    allowed: set[str] = field(default_factory=set)
    wrong: set[str] = field(default_factory=set)
    near: Counter = field(default_factory=Counter)        # 검토 후보 — 정답 · 허용 · 그 밖
    failed: bool = False


def groups(truth: dict) -> dict[str, dict]:
    return {f"d:{g['node']}": g for g in truth["group"]}


def grade(answer: Answer, group: dict) -> Grade:
    fix, check, allowed = ({f"d:{n}" for n in names} for names in (group["fix"], group.get("check", {}), group.get("ok", {}).get("nodes", [])))
    got = {p.node: p for p in answer.picks}
    said = lambda p: f"{p.change} {p.why}"      # noqa: E731 — 세 방식에 다 있는 칸만 본다(온톨로지의 개정안 `draft` 는 보지 않는다)
    near = Counter("정답" if p.node in fix | check else "허용" if p.node in allowed else "그 밖" for p in answer.near)
    return Grade(set(got) & fix, {n for n in set(got) & fix if re.search(group["fix"][n[2:]].get("fact") or "", said(got[n]), re.S)}, set(got) & check,
                 set(got) & allowed, set(got) - fix - check - allowed, near, bool(answer.error))


@dataclass
class Tally:
    """방식 하나를 여러 번 돌려 센 것 — 번마다의 수와, 번을 넘어선 것."""
    method: str
    runs: list[dict]                                      # 번마다 {fix, right, check, allowed, wrong, cite, mean, via, near, calls, ms, failed}
    steady: int = 0                                       # 모든 번에서 찾은 정답(조항마다, 개정 조항마다)
    ever: int = 0                                         # 한 번이라도 찾은 정답


def tally(method: str, runs: Sequence[Iterable[Answer]], truth: dict) -> Tally:
    """runs = 번마다 그 방식의 답들(개정 조항마다 하나)."""
    by, out, found = groups(truth), Tally(method, []), []
    for answers in runs:
        row, hits, shared = Counter(), set(), 0
        for a in answers:
            if a.card not in by:
                continue
            g, group, shared = grade(a, by[a.card]), by[a.card], max(shared, a.shared_ms)
            row.update(fix=len(g.fix), right=len(g.right), check=len(g.check), allowed=len(g.allowed), wrong=len(g.wrong), near=sum(g.near.values()),
                       near_right=g.near["정답"], calls=a.calls, ms=a.elapsed_ms, failed=int(g.failed))
            row.update(Counter({**group["fix"], **group.get("check", {})}[n[2:]]["how"] for n in g.fix | g.check))
            hits |= {(a.card, n) for n in g.fix | g.check}
        row["ms"] += shared                                       # 분석 한 번의 시간은 개정 조항마다 더하지 않는다
        out.runs.append(dict(row))
        found.append(hits)
    out.steady, out.ever = (len(set.intersection(*found)), len(set.union(*found))) if found else (0, 0)
    return out


def wanted(truth: dict) -> dict[str, int]:
    """정답의 수 — 고칠 조항, 함께 확인할 조항, 이어지는 방식마다."""
    out = Counter()
    for g in truth["group"]:
        out[FIX] += len(g["fix"])
        out[CHECK] += len(g.get("check", {}))
        out.update(x["how"] for w in ("fix", "check") for x in g.get(w, {}).values())
    return dict(out)


def _span(values: list[float]) -> str:
    lo, hi = min(values), max(values)
    f = lambda v: f"{v:g}" if v == int(v) else f"{v:.1f}"      # noqa: E731
    return f(lo) if lo == hi else f"{f(lo)}~{f(hi)}"


def report(tallies: Iterable[Tally], truth: dict) -> str:
    """방식마다 한 줄 — 여러 번 돌렸으면 가장 적은 것과 가장 많은 것."""
    want, out = wanted(truth), []
    for t in tallies:
        col = lambda k, t=t: _span([r.get(k, 0) for r in t.runs])      # noqa: E731
        out.append(f"{METHODS.get(t.method, t.method)} ({len(t.runs)}번)")
        out.append(f"    고칠 조항 {col('fix')}/{want[FIX]}, 고칠 내용까지 맞은 것 {col('right')}/{want[FIX]}, 함께 확인할 조항 {col('check')}/{want[CHECK]}, 잘못 고른 것 {col('wrong')}")
        out.append("    " + ", ".join(f"{label} {col(k)}/{want.get(k, 0)}" for k, label in HOW.items()))
        out.append(f"    정답 {want[FIX] + want[CHECK]} 가운데 모든 번에서 찾은 것 {t.steady}, 한 번이라도 찾은 것 {t.ever} · LLM 호출 {col('calls')}, 걸린 시간의 합 {_span([round(r.get('ms', 0) / 1000, 1) for r in t.runs])}초"
                   + (f" · 검토 후보 {col('near')}(정답 {col('near_right')})" if any(r.get("near") for r in t.runs) else "")
                   + (f" · 답을 받지 못한 것 {col('failed')}" if any(r.get("failed") for r in t.runs) else ""))
    return "\n".join(out)
