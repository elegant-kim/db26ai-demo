"""문서 변경 영향도 분석 — 분석의 결과를 사람이 정해 둔 정비 목록과, 개정 검토 의견의 글을 정해 둔 기준과 비교한다. 설계 `docs/design/10` 5.7 · 5.8.

정답은 분석을 돌리기 **전에** 글을 읽고 정한다. 결과를 보고 더하거나 고친 것은 그 까닭을 적어 둔다. 조항은 그래프의 짧은 이름에서 `d:` 를 뗀 것이다(`G03_a8_p1`).

정비 목록(TOML)
  [actions]    조치 → 조항들(조 · 매뉴얼의 큰 번호 · 서식). 여기 없는 것이 결과에 나오면 「더 나온 것」
  [maybe]      조치 → 나와도 되고 안 나와도 되는 조항들 — 읽기에 따라 다른 관계(원고의 `@maybe`)에서만 이어지는 것
  [findings]   must = [[바뀐 외부 조항, 내규 조항, 조치, 까닭의 종류], …]
  [gaps]       "새 의무가 적힌 조항" = [반영 위치 1순위, 후보로 나와도 되는 것 …]
  [conflicts]  pairs = [[아래 조항, 윗조항], …]
  [order]      승인권자 → 정비할 조의 수
개정안의 기준(TOML)
  [items.조항] none 글을 고치지 않아야 한다 · at 고칠 조항 · must 있어야 하는 것(정규식) · never 있으면 안 되는 것(정규식) · keep 현행에서 그대로 남아야 하는 말 · still 고치지 않아야 하는 조항
  [all]        never 어느 개정안에도 있으면 안 되는 것
  [ripple]     pairs = [[개정안 때문에 새로 어긋나는 조항, 그 상위 조항], …]
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app import di_advice as V
from app import di_impact as E


@dataclass
class Line:
    """비교 한 줄."""
    name: str
    want: int
    hit: int
    notes: list[str] = field(default_factory=list)            # 다른 것 하나하나

    @property
    def ok(self) -> bool:
        return self.hit == self.want and not self.notes


def score(result: E.Result, truth: dict) -> list[Line]:
    """분석 결과와 정비 목록."""
    out, unit = [], {c.key: c.unit for c in result.changes}
    want = {f"d:{n}": a for a, nodes in truth.get("actions", {}).items() for n in nodes}
    got = {i.node: i for i in result.items}
    line = Line("조마다의 조치", len(want), sum(n in got and got[n].action == a for n, a in want.items()))
    for n in sorted(set(want) | set(got)):
        a, i = want.get(n), got.get(n)
        if a is None and n[2:] in truth.get("maybe", {}).get(i.action, []):
            continue
        if i is None:
            line.notes.append(f"빠짐 {n[2:]} — 정답 {E.ACTIONS[a]}")
        elif i.action != a:
            f = i.findings[0] if i.findings else None
            line.notes.append(f"{'다름' if a else '더 나옴'} {n[2:]} — " + (f"정답 {E.ACTIONS[a]}, " if a else "") + f"결과 {E.ACTIONS[i.action]}" + (f"({f.unit[2:]}, {E.KINDS[f.kind]})" if f else ""))
    out.append(line)

    have = {(unit[c], u, f.action, f.kind) for i in result.items for f in i.findings for c in f.changes for u in f.units}
    must = [tuple(m) for m in truth.get("findings", {}).get("must", [])]
    miss = [m for m in must if (f"d:{m[0]}", f"d:{m[1]}", m[2], m[3]) not in have]
    out.append(Line("꼭 있어야 하는 까닭", len(must), len(must) - len(miss), [f"빠짐 {' '.join(m)}" for m in miss]))

    places, line = {g.unit[2:]: [p.node[2:] for p in g.places] for g in result.gaps}, Line("미반영 의무의 반영 위치 1순위", len(truth.get("gaps", {})), 0)
    for u, allowed in truth.get("gaps", {}).items():
        first = (places.get(u) or [None])[0]
        line.hit += first == allowed[0]
        if first != allowed[0]:
            line.notes.append(f"다름 {u} — 정답 {allowed[0]}, 결과 {first or '없음'}")
        line.notes += [f"더 나온 후보 {u} — {p}" for p in places.get(u, []) if p not in allowed]
    line.notes += [f"더 나옴 {u}" for u in places if u not in truth.get("gaps", {})]
    out.append(line)

    pairs, mine = {tuple(p) for p in truth.get("conflicts", {}).get("pairs", [])}, {(c.lower["unit"][2:], c.upper["unit"][2:]) for c in result.conflicts}
    out.append(Line("이미 어긋나 있는 내규", len(pairs), len(pairs & mine), [f"빠짐 {' < '.join(p)}" for p in sorted(pairs - mine)] + [f"더 나옴 {' < '.join(p)}" for p in sorted(mine - pairs)]))
    if "order" in truth:
        order = {p["approval"]: len(p["items"]) for p in result.phases}
        out.append(Line("승인권자마다의 조", len(truth["order"]), sum(order.get(k) == n for k, n in truth["order"].items()),
                        [f"다름 {k} — 정답 {truth['order'].get(k, 0)}, 결과 {order.get(k, 0)}" for k in sorted({*order, *truth["order"]}, key=str) if order.get(k, 0) != truth["order"].get(k, 0)]))
    return out


def score_advice(advices: V.Advices, truth: dict) -> list[Line]:
    """개정안의 글과 기준. 글을 다 읽는 것을 대신하지 못한다 — 기준에 맞아도 읽어 봐야 한다."""
    line = Line("기준에 맞는 개정안", len(truth.get("items", {})), 0)
    everywhere = truth.get("all", {}).get("never", [])
    for name, t in truth.get("items", {}).items():
        a, bad = advices.by_node.get(f"d:{name}"), []
        if a is None:
            line.notes.append(f"{name} — 의견이 없다")
            continue
        if t.get("none"):
            line.hit += not a.rows
            line.notes += [f"{name} — 고치지 않아야 하는데 고쳤다: {r.label}" for r in a.rows]
            continue
        at = [r for r in a.rows if not r.added and r.unit == f"d:{t['at']}"] if t.get("at") else []
        text = "\n".join("삭제" if r.gone else r.new for r in at[:1] or a.rows)
        if t.get("at") and not at:
            bad.append(f"고치지 않았다: {t['at']}")
        bad += [f"없다: {p}" for p in t.get("must", []) if not re.search(p, text)]
        bad += [f"있으면 안 된다: {p}" for p in t.get("never", []) if re.search(p, text)]
        bad += [f"현행의 말이 빠졌다: {p}" for p in t.get("keep", []) if p not in text]
        bad += [f"고치지 않아야 하는데 고쳤다: {u}" for u in t.get("still", []) if any(r.unit == f"d:{u}" and not r.added for r in a.rows)]
        bad += [f"글에 섞였다({r.label}): {m.group()}" for r in a.rows for p in everywhere if (m := re.search(p, r.new))]
        line.hit += not bad
        line.notes += [f"{name} — {b}" for b in bad]
    pairs = {tuple(p) for p in truth.get("ripple", {}).get("pairs", [])}
    mine = {(r["lower_unit"][2:], r["upper_unit"][2:]) for r in advices.ripples}
    return [line, Line("개정안에 따라 함께 고칠 내규", len(pairs), len(pairs & mine), [f"빠짐 {' < '.join(p)}" for p in sorted(pairs - mine)] + [f"더 나옴 {' < '.join(p)}" for p in sorted(mine - pairs)])]


def report(lines: list[Line]) -> str:
    return "\n".join(f"{'○' if x.ok else '✗'} {x.name} {x.hit}/{x.want}" + "".join(f"\n    {n}" for n in x.notes) for x in lines)
