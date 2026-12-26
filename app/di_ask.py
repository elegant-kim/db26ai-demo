"""문서 변경 영향도 분석 — 자연어 질문을 개정 조항으로 옮기고(질의 분석), 온톨로지 방식의 답을 조회한 사실로 적는다. 설계 `docs/design/10` 11.2.

  gists        개정 조항마다의 요지 — LLM 이 그래프마다 한 번 만든다. 질의 분석과, 자연어와 벡터 방식의 프롬프트가 함께 쓴다
  understand   질문이 어느 개정 조항의 무엇을 묻고, 어느 내규의 이름을 들었는가 — LLM 에게 셋을 따로 묻는다(추론 강도 낮음, 1~2초). 세 방식이 함께 쓰는 첫 단계다
  settle       LLM 의 답을 규칙으로 바로잡는다. 번호로 적은 조항은 규칙이 안다(`pointed`), 번호를 물었으면 번호가 바뀐 조항 전부, 승인이나 불일치를 물었으면 개정 전체,
               새로 생긴 것이 없는 개정이면 미반영 의무를 묻는 질문이 아니다, 한 업무를 물었는데 그 업무를 정한 개정 조항이 없으면 「관련 개정 없음」
  spoken       질문이 이름을 든 내규(대상 내규) — 세 방식의 답과 정답 대조를 그 내규로 좁힌다. 잘못 좁히면 답을 감추므로, LLM 이 고른 것도 질문에 그 이름의 말이 있을 때만 받는다
  compose      온톨로지 방식의 답 — **LLM 이 쓰지 않는다.** 조항, 값, 번호, 승인권자를 분석 결과에서 그대로 옮긴다(LLM 에게 맡겨 보니 사실에 없는 말을 더했다)
"""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace

from app import di_impact as E
from app import di_onto as O
from app import di_prompts as P
from app.di_book import Book, Req
from app.di_compare import ARTICLE, CHECK, FIX, Answer, Card, named, numbered, written
from app.di_llm import Ask, salvage
from app.redact import redact

logger = logging.getLogger(__name__)

KINDS = {"fix": "개정 대상", "gap": "미반영 의무", "number": "조항 번호 변경", "order": "승인 및 정비 순서", "conflict": "내규 간 불일치", "none": "관련 개정 없음"}
WHOLE = ("order", "conflict")          # 개정 전체를 보아야 답할 수 있는 질문
_FIRST = 901                           # 개정 조항에 붙이는 번호의 처음
VOTES = 3                              # 개정 조항은 여러 번 물어 과반을 쓴다 — 같은 질문이 돌릴 때마다 다른 조항으로 가지 않게
# 질문의 종류마다 있어야 하는 말 — LLM 이 고른 종류를 그대로 믿지 않는다. 업무의 승인(「준법감시인 승인만으로 하던 광고」)을 물어도 order 로, 「어디를 고치나」 를 gap 으로 답한다
_CUES = {"order": re.compile(r"이사회|대표이사|부서장|승인권자|결재|순서|차례|먼저|부터"),      # 「전결」 은 업무의 승인에도 쓰여 뺐다
         "conflict": re.compile(r"다르|다른|달라|차이|충돌|(?<!이해)상충|모순|어긋|불일치|일치|맞지|안\s*맞|끼리|느슨"),
         "gap": re.compile(r"빠[져졌진뜨]|없[는나다던고]|없으|없지|반영|커버|다루|들어|포함[되돼된됐하시]|이미|넣|누락|갭|gap|충족|(?:내규|규정|지침|매뉴얼|서식|기준|절차|양식|우리)\S{0,2}\s*있", re.I)}
_WHO = re.compile(r"누가|누구")          # 업무의 승인을 묻는 말이기도 하다 — 개정 조항이 함께 잡혔을 때만 order 로 본다
_RULE_WORDS = ("기준", "규정", "지침", "세칙", "매뉴얼", "서식", "절차")      # 내규 이름의 끝말


@dataclass
class Asked:
    """질의 분석의 결과."""
    question: str
    kind: str = "fix"
    cards: list[str] = field(default_factory=list)       # 고른 개정 조항(그래프의 이름)
    docs: list[str] = field(default_factory=list)        # 질문이 이름을 든 내규(문서 코드) — 비어 있으면 내규 전체
    ms: int = 0
    calls: int = 0                                       # LLM 에게 물은 수 — 세 방식이 함께 쓰는 단계라 방식의 호출 수에는 넣지 않는다
    error: str = ""

    def view(self) -> dict:
        return {"question": self.question, "kind": self.kind, "kind_label": KINDS[self.kind], "cards": self.cards, "docs": self.docs, "ms": self.ms, "calls": self.calls, "error": self.error}


async def gists(cards: Sequence[Card], ask: Ask) -> dict[str, str]:
    """개정 조항마다의 요지 — 다루는 업무, 개정 전후, 걸리는 실무 장면. 조항의 글만 보여 주면 LLM 이 「기자 인터뷰」 와 「대외 정보제공」 을 잇지 못한다.
    읽지 못한 답은 한 번 더 묻고, 그래도 만들지 못한 것은 빼고 돌려준다(그 조항은 글만 보고 고른다)."""
    out: dict[str, str] = {}
    for _ in range(2):
        if not (left := [c for c in cards if c.node not in out]):
            break
        for c, raw in zip(left, await ask([f"{P.ASK_GIST}\n\n[개정된 외부 조항]\n{c.full}" for c in left], "medium"), strict=True):
            d = salvage(raw) if isinstance(raw, str) else None
            if isinstance(d, dict) and d.get("work"):
                scenes = [s for x in d["scenes"] if (s := str(x).strip())] if isinstance(d.get("scenes"), list) else []
                parts = [f"요지: {d['work']}", f"개정 전 — {d.get('before') or '정한 것 없음'}", f"개정 후 — {d.get('after') or '정한 것 없음'}", *([f"실무 장면 — {', '.join(scenes)}"] if scenes else [])]
                out[c.node] = " ".join(". ".join(parts).split())
            else:
                logger.warning("[di] 개정 조항의 요지를 만들지 못했다(%s): %s", c.node, redact(str(raw))[:200])
    return out


def _listed(k: str, card: Card) -> str:
    head, *rest = card.full.split("\n")
    return "\n".join([f"[{k}] {head}", *([f"  {card.gist}"] if card.gist else []), *rest])


async def understand(question: str, cards: Sequence[Card], ask: Ask, rules: Mapping[str, str] | None = None) -> Asked:
    """cards 에는 요지(`gists`)를 붙여 준다. rules = 회사 내규의 문서 코드와 이름."""
    t0, out, rules = time.time(), Asked(question), dict(rules or {})
    # 번호는 조의 번호가 될 수 없는 큰 수로 붙인다 — R1, R2 … 를 붙였더니 제75조를 "R75" 라고, 제9조를 "R9" 라고 답했다(2026-12-26, 개정 조항이 28개일 때)
    names, codes = {f"R{i}": c for i, c in enumerate(cards, _FIRST)}, {f"D{i}": c for i, c in enumerate(rules, 1)}
    body = "\n".join(_listed(k, c) for k, c in names.items())
    listed = f"\n\n[회사 내규의 이름] {', '.join(rules.values())}" if rules else ""
    prompts = {"kind": f"{P.ASK_KIND}\n\n[질문]\n{question}", "articles": f"{P.ASK_WHICH}\n\n[개정된 외부 조항]\n{body}{listed}\n\n[질문]\n{question}"}
    if rules and any(w in _tidy(question) for w in _RULE_WORDS):     # 내규의 이름에 쓰는 말이 없으면 묻지 않는다
        prompts["rules"] = f"{P.ASK_RULES}\n\n[회사 내규]\n" + "\n".join(f"[{k}] {rules[c]}" for k, c in codes.items()) + f"\n\n[질문]\n{question}"
    known = {"articles": {*names, "ALL"}, "rules": set(codes)}
    got: dict[str, list] = {k: [] for k in prompts}
    for turn in range(2):                                          # 모양이 틀린 답이면 한 번 더 묻는다 — 온도 0 이어도 답은 물을 때마다 다르다
        left, failed = [k for k in prompts if not got[k] for _ in range(VOTES if k == "articles" and not turn else 1)], ""
        out.calls += len(left)
        for k, raw in zip(left, await ask([prompts[k] for k in left], "low"), strict=True):
            if isinstance(raw, Exception):                         # 다시 묻는 것은 ask 가 이미 했다
                failed = (redact(str(raw)).splitlines() or [type(raw).__name__])[0][:200]
                logger.warning("[di] 질문을 분석하지 못했다(%s): %s", k, failed)
            elif (said := _field(raw, k, known.get(k))) is not None:
                got[k].append(said)
            else:
                logger.warning("[di] 질의 분석의 답을 읽지 못했다(%s): %s", k, raw[:200])
        if failed or all(got.values()):
            break
    if got["kind"] and got["articles"]:
        out.docs = spoken(question, rules, [codes[k] for k in (got.get("rules") or [[]])[0]])
        out.kind, out.cards = settle(question, got["kind"][0], _majority(got["articles"]), names, [rules[c] for c in out.docs])
        out.docs = out.docs if out.cards else []
    else:
        out.error = failed or "질의 분석의 LLM 응답을 해석하지 못했습니다"
    out.ms = int((time.time() - t0) * 1000)
    return out


def _majority(answers: Sequence[Sequence[str]]) -> list[str]:
    """여러 번 물은 답에서 과반이 고른 것. 과반이 고른 것이 없으면 — 과반이 비어 있으면 없음, 서로 다르면 첫 답."""
    votes = Counter(x for a in answers for x in dict.fromkeys(a))
    most = [x for x, n in votes.items() if 2 * n > len(answers)]
    return most or ([] if 2 * sum(not a for a in answers) > len(answers) else next((list(a) for a in answers if a), []))


def _field(raw: str, name: str, known: set[str] | None = None) -> str | list[str] | None:
    """답에서 그 값 하나 — kind 는 글, 나머지는 목록(비어 있을 수 있다). 그 모양이 아니거나 적은 것이 모두 준 적 없는 번호면 None: 「없다」 가 아니라 읽지 못한 것이다."""
    whole = salvage(raw)
    got = whole.get(name) if isinstance(whole, dict) else None
    if known is None:
        return got if isinstance(got, str) and got.strip() else None
    if not isinstance(got, list):
        return None
    said = [k for x in got if (k := str(x).strip("[] ").upper()) in known]
    return said if said or not got else None


def _tidy(question: str) -> str:
    """내규의 이름을 찾기 전에 흔한 오기를 바로잡는다."""
    return question.replace("메뉴얼", "매뉴얼")


def spoken(question: str, rules: Mapping[str, str], said: Iterable[str] = ()) -> list[str]:
    """질문이 이름을 든 내규의 코드. 그대로 적은 것은 규칙이 찾고, LLM 이 고른 것(said)은 이름의 끝말(지침, 매뉴얼 …) 바로 앞에 그 이름의 다른 말이 있을 때만 받는다."""
    left, out = _tidy(question), set()
    for code, title in sorted(rules.items(), key=lambda kv: -len(kv[1])):          # 긴 이름부터 — 「외화자산 내부통제기준」 은 「내부통제기준」 이 아니다
        if (at := written(title)).search(left):
            out.add(code)
            left = at.sub(" ", left)
    flat = left.replace(" ", "")
    for code in set(said) - out:
        title = rules[code].replace(" ", "")
        end = next((w for w in _RULE_WORDS if w in title[-4:]), "")
        head = title[:title.rfind(end)] if end else ""
        if title not in flat and any(flat[m.start() - 2:m.start()] in head for m in re.finditer(end, flat) if end and m.start() > 1):      # 「심의 지침」 은 되고 「우리 지침」 은 아니다
            out.add(code)
    return [c for c in rules if c in out]


def pointed(question: str, cards: Iterable[Card], titles: Iterable[str] = ()) -> list[str]:
    """질문이 번호로 적은 개정 조항. 내규의 이름 뒤에 적은 번호(「심의 지침 제7조」)는 그 내규의 조항이다."""
    question = _tidy(question)
    return numbered(question, cards, [m.end() for t in titles for m in re.finditer(written(t).pattern + r"[」』\"'”’]?\s*의?\s*", question)])


def settle(question: str, kind: str, articles: Iterable[str], names: Mapping[str, Card], titles: Sequence[str] = ()) -> tuple[str, list[str]]:
    """(질문의 종류, 개정 조항들). titles = 질문이 이름을 든 내규. 모르는 종류면 fix 로 본다. 관계없는 질문이면 none 이고 조항이 없다."""
    said, cards = {a.strip("[] ").upper() for a in articles}, list(names.values())
    whole, by_number, docs = [c.node for c in cards], pointed(question, cards, titles), named(question, cards)
    every = not by_number and ("ALL" in said or (bool(titles) and not said))      # 업무를 말하지 않았다 — 내규의 이름만 말한 질문도 그렇다
    inside = lambda nodes: [c.node for c in cards if c.node in nodes and c.doc in docs] or nodes      # noqa: E731 — 외부 규정의 이름을 들었으면 그 규정의 조항만
    got = inside(whole) if every else by_number or inside([c.node for k, c in names.items() if k in said])
    if kind in WHOLE:
        if every or _CUES[kind].search(question) or (kind == "order" and got and _WHO.search(question)):
            return kind, whole
        kind = "fix"
    if kind == "number":
        moved = inside([c.node for c in cards if _has(c, "Renumbered")])
        by_number = list(dict.fromkeys([*by_number, *_formerly(question, cards, titles)]))
        if not by_number:
            return kind, (moved if every else [n for n in moved if n in got] or moved) or got or whole      # 「언론 정보제공 쪽에서」 처럼 업무를 말했으면 그 조항만
        if hit := [n for n in by_number if n in moved]:
            return kind, hit
        kind = "fix"                                               # 번호를 적었을 뿐, 번호가 바뀐 조항이 아니다
    fresh = [c.node for c in cards if _has(c, "Added")]
    if kind == "gap" and got == whole:                             # 새 의무 전체를 물었다 — 새로 생긴 것이 있는 조항만
        got = fresh or whole
    if kind not in KINDS or (kind == "gap" and not (set(got) & set(fresh) and _CUES["gap"].search(_tidy(question)))):
        kind = "fix"                                               # 있는지를 묻지 않았거나, 값만 바뀐 개정이라 미반영 의무가 없다
    return (kind, got) if got else ("none", [])


def _formerly(question: str, cards: Iterable[Card], titles: Sequence[str]) -> list[str]:
    """질문이 **개정 전 번호로** 적은 개정 조항 — 「제11조에 따른 이행점검이라고 적어 둔 인용」 의 제11조가 이제 제12조다. 번호가 바뀌었느냐는 질문은 대개 옛 번호로 묻는다."""
    before = [replace(c, label=m[0]) for c in cards for r in c.rows if "Renumbered" in r["types"] and (m := ARTICLE.search(r["old_label"] or ""))]
    return pointed(question, before, titles)


def _has(card: Card, change: str) -> bool:
    return any(change in r["types"] for r in card.rows)


# ── 온톨로지 방식의 답 ───────────────────────────────────────────────────────
def _table(columns: list[str], rows: list[list[dict]]) -> dict | None:
    return {"columns": columns, "rows": rows} if rows else None


def _names(book: Book, nodes: Sequence[str], limit: int = 3) -> str:
    return ", ".join(book.name(n) for n in nodes[:limit]) + (f" 외 {len(nodes) - limit}건" if len(nodes) > limit else "")


def compose(kind: str, cards: Sequence[Card], answers: Sequence[Answer], result: E.Result, book: Book, after: Sequence[tuple] = (), docs: Sequence[str] = ()) -> tuple[str, dict | None]:
    """(답, 근거가 된 표). after = 개정 후 기준 수치를 계산한 질의(`di_queries.value_after`)의 행, docs = 대상 내규(비어 있으면 전체). answers 의 조항은 이미 대상 내규의 것뿐이다."""
    mine = {c for card in cards for c in card.changes}
    unit = lambda n, new=False: {"t": book.name(n, new=new), "n": n}      # noqa: E731
    here = lambda n: not docs or book.unit(n).doc in docs      # noqa: E731
    whose = ", ".join(f"「{book.docs[d].title}」" for d in docs if d in book.docs)
    of = f"{whose}의 " if whose else ""
    absent = lambda text, everywhere="": f"{whose}에는 {text}" if whose else everywhere or text      # noqa: E731
    if kind == "order":
        phases = [(p, items) for p in result.phases if (items := [n for n in p["items"] if here(n)])]
        rows = [[{"t": str(k)}, {"t": O.label_of(p["approval"]) if p["approval"] else "미정"}, {"t": f"{len(items)}개 조"}, {"t": _names(book, items, 20)}] for k, (p, items) in enumerate(phases, 1)]
        said = ", ".join(f"{r[1]['t']} 승인 {r[2]['t']}" for r in rows)
        first = f" 우선 정비 대상은 {rows[0][1]['t']} 승인 대상({_names(book, phases[0][1])})입니다." if len(rows) > 1 else ""
        return (f"{of}정비 대상은 {said}입니다.{first}" if rows else absent("정비 대상 조항이 없습니다.")), _table(["순서", "승인권자", "정비 대상", "조항"], rows)
    if kind == "conflict":
        found = [c for c in result.conflicts if here(c.lower["unit"]) or here(c.upper["unit"])]
        rows = [[unit(c.lower["unit"]), {"t": E.amount(c.lower["value"], c.lower["unit_of"])}, unit(c.upper["unit"]), {"t": E.amount(c.upper["value"], c.upper["unit_of"])}, {"t": E.VERDICTS[c.verdict]}]
                for c in found]
        units = len({c.lower["unit"] for c in found})
        said = f"{whose} 관련 기준 수치 불일치는 내규 조항 {units}건입니다." if whose else f"기준 수치가 상위 조항과 일치하지 않는 내규 조항은 {units}건입니다."      # 이름을 든 내규가 상위 조항 쪽일 수도 있다
        return (f"{said} 이번 개정과 관계없이 존재하는 불일치입니다." if rows else absent("상위 조항과 일치하지 않는 기준 수치가 없습니다.", "내규 간 기준 수치 불일치가 없습니다.")), \
            _table(["내규 조항", "현행", "상위 조항", "상위 기준", "판정"], rows)
    if kind == "number":
        found = [g for i in result.items for f in i.findings if f.kind == "number" and mine & set(f.changes) for g in (f, *f.also) if here(g.unit)]
        rows = [[unit(g.unit), {"t": g.facts["old"]}, {"t": g.facts["new"]}] for g in found]
        return (f"{of}조항 가운데 번호가 변경된 외부 조항을 개정 전 번호로 인용한 것은 {len(rows)}건입니다." if rows and of else
                f"조항 번호가 변경된 외부 조항을 개정 전 번호로 인용한 내규 조항은 {len(rows)}건입니다." if rows else absent("개정 전 번호로 인용한 조항이 없습니다.", "개정 전 번호로 인용한 내규 조항이 없습니다.")), \
            _table(["내규 조항", "인용 번호(개정 전)", "개정 후 번호"], rows)
    fix, check = ([p for p in dict.fromkeys(p.node for a in answers for p in a.picks if p.action == k)] for k in (FIX, CHECK))
    check = [n for n in check if n not in fix]
    said = f"{of}개정 대상은 {len(fix)}개 조, 연동 확인은 {len(check)}개 조입니다." if fix or check else absent("이 개정에 따라 개정하거나 확인할 조항이 없습니다.", "이 개정에 따라 개정하거나 확인할 내규 조항이 없습니다.")
    values, duties = [r for r in _outermost(after, mine, book) if here(r[1])], _duties(result, mine, book, unit)
    if kind == "gap" and duties:
        return f"{_said_duties(duties)} {said}", _duty_table(duties)
    if lead := next((r for r in sorted(values, key=lambda r: _level(book, r[1])) if r[5]), None):
        said += (f" {book.name(lead[1])} {_req_label(book, lead[1], lead[2])}: 현행 {_amount(lead[2], lead[7])} → 개정 후 {_amount(lead[6], lead[7])}"
                 f"(외부 기준 {_amount(lead[4], lead[7])} + 내부 기한 {_amount(lead[5], lead[7])}).")
    rows = [[unit(r[1]), {"t": _req_label(book, r[1], r[2])}, {"t": _amount(r[2], r[7])}, {"t": _amount(r[6], r[7])}] for r in values]
    if duties:                                                      # 기준 수치와 함께, 무엇이 새로 생겼고 내규에 있는지도 답한다
        said += f" {_said_duties(duties)}"
    return said, _table(["내규 조항", "요건", "현행", "개정 후 기준"], rows) or _duty_table(duties)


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
