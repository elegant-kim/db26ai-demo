"""문서 변경 영향도 분석 — 자연어 질문을 개정 조항으로 옮기고(질의 분석), 온톨로지 방식의 답을 조회한 사실로 적는다. 설계 `docs/design/10` 11.2.

  understand   질문이 어느 개정 조항의 무엇을 묻는가 — LLM 에게 둘을 따로 묻는다(추론 강도 낮음, 1~2초). 세 방식이 함께 쓰는 첫 단계다
  settle       두 답을 규칙으로 합친다. 번호를 물었으면 번호가 바뀐 조항 전부, 승인이나 불일치를 물었으면 개정 전체, 한 업무를 물었는데 그 업무를 정한 개정 조항이
               없으면 「관련 개정 없음」
  compose      온톨로지 방식의 답 — **LLM 이 쓰지 않는다.** 조항, 값, 번호, 승인권자를 분석 결과에서 그대로 옮긴다(LLM 에게 맡겨 보니 사실에 없는 말을 더했다)
"""
from __future__ import annotations

import logging
import re
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from app import di_impact as E
from app import di_onto as O
from app import di_prompts as P
from app.di_book import Book, Req
from app.di_compare import CHECK, FIX, Answer, Card
from app.di_llm import Ask, salvage
from app.redact import redact

logger = logging.getLogger(__name__)

KINDS = {"fix": "개정 대상", "gap": "미반영 의무", "number": "조항 번호 변경", "order": "승인 및 정비 순서", "conflict": "내규 간 불일치", "none": "관련 개정 없음"}
WHOLE = ("order", "conflict")          # 개정 전체를 보아야 답할 수 있는 질문
# 내규의 승인과 정비 순서를 묻는 말. LLM 은 업무의 승인(「준법감시인 승인만으로 하던 광고」)을 묻는 질문도 order 로 답한다 — 한 조항에 관한 질문이면 이 말이 있어야 order 로 본다
_ORDER = re.compile(r"이사회|대표이사|부서장|승인권자|결재|전결|순서|차례|먼저|부터")


@dataclass
class Asked:
    """질의 분석의 결과."""
    question: str
    kind: str = "fix"
    cards: list[str] = field(default_factory=list)       # 고른 개정 조항(그래프의 이름)
    ms: int = 0
    error: str = ""

    def view(self) -> dict:
        return {"question": self.question, "kind": self.kind, "kind_label": KINDS[self.kind], "cards": self.cards, "ms": self.ms, "error": self.error}


async def understand(question: str, cards: Sequence[Card], ask: Ask) -> Asked:
    t0, out = time.time(), Asked(question)
    names = {f"R{i}": c for i, c in enumerate(cards, 1)}
    body = "\n".join(f"[{k}] {c.text}" for k, c in names.items())
    prompts = {"kind": f"{P.ASK_KIND}\n\n[질문]\n{question}", "articles": f"{P.ASK_WHICH}\n\n[개정된 외부 조항]\n{body}\n\n[질문]\n{question}"}
    got: dict[str, str | list] = {}
    for _ in range(2):                                             # 모양이 틀린 답이면 한 번 더 묻는다 — 온도 0 이어도 답은 물을 때마다 다르다
        left, out.error = [k for k in prompts if k not in got], ""
        for k, raw in zip(left, await ask([prompts[k] for k in left], "low"), strict=True):
            if isinstance(raw, Exception):                         # 다시 묻는 것은 ask 가 이미 했다
                out.error = (redact(str(raw)).splitlines() or [type(raw).__name__])[0][:200]
                logger.warning("[di] 질문을 분석하지 못했다(%s): %s", k, out.error)
            elif (said := _field(raw, k)) is not None:
                got[k] = said
            else:
                logger.warning("[di] 질의 분석의 답을 읽지 못했다(%s): %s", k, raw[:200])
        if out.error or len(got) == len(prompts):
            break
    if len(got) == len(prompts):
        out.kind, out.cards = settle(question, got["kind"], got["articles"], names)
    else:
        out.error = out.error or "질의 분석의 LLM 응답을 해석하지 못했습니다"
    out.ms = int((time.time() - t0) * 1000)
    return out


def _field(raw: str, name: str) -> str | list[str] | None:
    """답에서 그 값 하나 — kind 는 글, articles 는 목록(비어 있을 수 있다). 그 모양이 아니면 None: 「없다」 가 아니라 읽지 못한 것이다."""
    whole = salvage(raw)
    got = whole.get(name) if isinstance(whole, dict) else None
    if name == "articles":
        return [str(x) for x in got] if isinstance(got, list) else None
    return got if isinstance(got, str) and got.strip() else None


def settle(question: str, kind: str, articles: Iterable[str], names: dict[str, Card]) -> tuple[str, list[str]]:
    """(질문의 종류, 개정 조항들). 모르는 종류면 fix 로 본다. 관계없는 질문이면 none 이고 조항이 없다."""
    named = {a.strip("[] ").upper() for a in articles}
    got, whole = [c.node for k, c in names.items() if k in named], [c.node for c in names.values()]
    if kind == "order" and got and "ALL" not in named and not _ORDER.search(question):
        kind = "fix"
    if kind in WHOLE:
        return kind, whole
    if kind == "number":
        moved = [c.node for c in names.values() if any("Renumbered" in r["types"] for r in c.rows)]
        return kind, moved or got
    kind = kind if kind in KINDS else "fix"
    got = whole if "ALL" in named else got
    return (kind, got) if got else ("none", [])


# ── 온톨로지 방식의 답 ───────────────────────────────────────────────────────
def _table(columns: list[str], rows: list[list[dict]]) -> dict | None:
    return {"columns": columns, "rows": rows} if rows else None


def _names(book: Book, nodes: Sequence[str], limit: int = 3) -> str:
    return ", ".join(book.name(n) for n in nodes[:limit]) + (f" 외 {len(nodes) - limit}건" if len(nodes) > limit else "")


def compose(kind: str, cards: Sequence[Card], answers: Sequence[Answer], result: E.Result, book: Book, after: Sequence[tuple] = ()) -> tuple[str, dict | None]:
    """(답, 근거가 된 표). after = 개정 후 기준 수치를 계산한 질의(`di_queries.value_after`)의 행."""
    mine = {c for card in cards for c in card.changes}
    unit = lambda n, new=False: {"t": book.name(n, new=new), "n": n}      # noqa: E731
    if kind == "order":
        rows = [[{"t": str(k)}, {"t": O.label_of(p["approval"]) if p["approval"] else "미정"}, {"t": f"{len(p['items'])}개 조"}, {"t": _names(book, p["items"], 20)}] for k, p in enumerate(result.phases, 1)]
        said = ", ".join(f"{r[1]['t']} 승인 {r[2]['t']}" for r in rows)
        first = result.phases[0] if result.phases else None
        return (f"정비 대상은 {said}입니다. 우선 정비 대상은 {O.label_of(first['approval'])} 승인 대상({_names(book, first['items'])})입니다." if first else "정비 대상 조항이 없습니다."), \
            _table(["순서", "승인권자", "정비 대상", "조항"], rows)
    if kind == "conflict":
        rows = [[unit(c.lower["unit"]), {"t": E.amount(c.lower["value"], c.lower["unit_of"])}, unit(c.upper["unit"]), {"t": E.amount(c.upper["value"], c.upper["unit_of"])}, {"t": E.VERDICTS[c.verdict]}]
                for c in result.conflicts]
        units = len({c.lower["unit"] for c in result.conflicts})
        return (f"기준 수치가 상위 조항과 일치하지 않는 내규 조항은 {units}건입니다. 이번 개정과 관계없이 존재하는 불일치입니다." if rows else "내규 간 기준 수치 불일치가 없습니다."), \
            _table(["내규 조항", "현행", "상위 조항", "상위 기준", "판정"], rows)
    if kind == "number":
        found = [(g, f) for i in result.items for f in i.findings if f.kind == "number" and mine & set(f.changes) for g in (f, *f.also)]
        rows = [[unit(g.unit), {"t": g.facts["old"]}, {"t": g.facts["new"]}] for g, _ in found]
        return (f"조항 번호가 변경된 외부 조항을 개정 전 번호로 인용한 내규 조항은 {len(rows)}건입니다." if rows else "개정 전 번호로 인용한 내규 조항이 없습니다."), \
            _table(["내규 조항", "인용 번호(개정 전)", "개정 후 번호"], rows)
    duties = _duties(result, mine, book, unit)
    if kind == "gap" and any(not ok for _, ok, _ in duties):
        return _said_duties(duties), _duty_table(duties)
    fix, check = ([p for p in dict.fromkeys(p.node for a in answers for p in a.picks if p.action == k)] for k in (FIX, CHECK))
    check = [n for n in check if n not in fix]
    said = f"개정 대상은 {len(fix)}개 조, 연동 확인은 {len(check)}개 조입니다." if fix or check else "이 개정에 따라 개정하거나 확인할 내규 조항이 없습니다."
    rows = [[unit(r[1]), {"t": _req_label(book, r[1], r[2])}, {"t": _amount(r[2], r[7])}, {"t": _amount(r[6], r[7])}] for r in _outermost(after, mine, book)]
    if lead := next((r for r in sorted(_outermost(after, mine, book), key=lambda r: _level(book, r[1])) if r[5]), None):
        said += (f" {book.name(lead[1])} {_req_label(book, lead[1], lead[2])}: 현행 {_amount(lead[2], lead[7])} → 개정 후 {_amount(lead[6], lead[7])}"
                 f"(외부 기준 {_amount(lead[4], lead[7])} + 동일 조의 기한 {_amount(lead[5], lead[7])}).")
    if duties and (kind == "gap" or not rows):                  # 기준 수치가 없는 개정 — 무엇이 새로 생겼고 내규에 있는지로 답한다
        return (f"{_said_duties(duties)} {said}" if kind == "gap" else f"{said} {_said_duties(duties)}"), _duty_table(duties)
    return said, _table(["내규 조항", "요건", "현행", "개정 후 기준"], rows)


def _said_duties(duties: list[tuple[str, bool, list[dict]]]) -> str:
    """신설 의무를 의무 단위로 센다 — 의무 하나를 내규 여러 조가 정해 두었을 수 있다. 미반영 의무는 셋까지 이름을 적는다."""
    names = {of: row[0]["t"] for of, _, row in duties}
    gone = list(dict.fromkeys(of for of, ok, _ in duties if not ok))
    n, listed = len(names), (lambda ofs: f"({', '.join(names[x] for x in ofs)})" if len(ofs) <= 3 else "")
    if not gone:
        return f"신설 의무 {n}건{listed(list(names))}은 내규에 {'모두 ' if n > 1 else ''}반영되어 있습니다."
    lost = f"{len(gone)}건{listed(gone)}은 미반영입니다."
    places = dict.fromkeys(row[2]["t"] for _, ok, row in duties if not ok and row[2]["t"])
    return (f"신설 의무 {lost}" if len(gone) == n else f"신설 의무 {n}건 중 {n - len(gone)}건은 내규에 반영되어 있고 {lost}") + (f" 반영 위치 1순위는 {', '.join(places)}입니다." if places else "")


def _duty_table(duties: list[tuple[str, bool, list[dict]]]) -> dict | None:
    return _table(["신설 의무", "반영 여부", "내규 조항", "비고"], [row for _, _, row in duties])


def _duties(result: E.Result, mine: set[str], book: Book, unit) -> list[tuple[str, bool, list[dict]]]:
    """신설 의무마다 (요건, 내규에 있나, 표의 행) — 이미 정해 둔 조항, 또는 없으면 반영 위치 1순위. 외부 조항의 차례로."""
    rows, seen = [], set()
    gaps = {g.change: g for g in result.gaps if g.change in mine}
    for i in result.items:
        for f in i.findings:
            for g in (f, *f.also):
                if g.kind == "covered" and mine & set(g.changes) and (g.facts["of"], g.unit) not in seen:
                    seen.add((g.facts["of"], g.unit))
                    q = book.reqs.get(g.facts["of"])
                    note = f"이행 시기 상이 — 개정 조항 「{g.facts['at_once']}」, 현행 「{g.facts['mine_text']}」" if g.facts.get("at_once") else ""
                    rows.append((g.facts["of"], True, [{"t": (q.label or q.text) if q else "", "n": q.unit if q else ""}, {"t": "반영"}, unit(g.unit), {"t": note}]))
    for g in gaps.values():
        q, first = book.reqs.get(g.requirement), g.places[0] if g.places else None
        missing = "; ".join(p["missing"] for p in g.partial if p["missing"] and first and p["unit"] == first.unit)
        rows.append((g.requirement or g.change, False, [{"t": (q.label or q.text) if q else book.name(g.unit, new=True), "n": g.unit}, {"t": "미반영"}, unit(first.unit) if first else {"t": ""},
                                                        {"t": f"일부 반영, 누락: {missing}" if missing else "반영 위치 1순위" if first else ""}]))
    place = lambda n: (book.unit(n).doc, book.unit(n).seq) if n else ("", 0)      # noqa: E731
    return sorted(rows, key=lambda r: (place(r[2][0].get("n")), place(r[2][2].get("n"))))


def _outermost(after: Sequence[tuple], mine: set[str], book: Book) -> list[tuple]:
    """개정 후 기준의 행 — 한 조항이 두 길로 닿으면 엄격한 값 하나(내규끼리 따르는 값과 외부 기준 가운데). 「이하」 인 요건은 작은 쪽이 엄격하다."""
    best: dict[tuple[str, str], tuple] = {}
    for r in after:
        if r[0] in mine:
            at = r[1], r[2]
            q = _req_at(book, *at)
            sign = -1 if q and q.direction == "AtMost" else 1
            if at not in best or sign * float(r[6]) > sign * float(best[at][6]):
                best[at] = r
    return list(best.values())


def _amount(value: str, unit: str) -> str:
    return E.amount(value, unit) if value else ""


def _req_at(book: Book, node: str, value: str) -> Req | None:
    """그 조항에 적힌, 그 값의 요건."""
    return next((q for q in sorted(book.reqs.values(), key=lambda q: q.node) if q.unit == node and q.value is not None and q.value == float(value)), None)


def _req_label(book: Book, node: str, value: str) -> str:
    q = _req_at(book, node, value)
    return (q.label or q.text) if q else ""


def _level(book: Book, node: str) -> tuple:
    d = book.doc_of(node)
    return E._LEVEL.get(d.kind, 9) if d else 9, book.unit(node).seq
