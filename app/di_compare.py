"""문서 변경 영향도 분석 — 같은 질문을 세 방식으로 푼다: 자연어 처리만, 벡터 검색 포함, 온톨로지 함께. 설계 `docs/design/10` 10절.

묻는 단위는 **개정된 외부 조항 하나**(`Card`)다 — 「이 조가 이렇게 바뀌었다. 손을 대거나 확인해야 할 내규 조항은 어디이고, 무엇을 고쳐야 하나」.
세 방식 모두 같은 재료(바뀐 조항의 앞뒤 글)를 받고 같은 모양(`Answer` — 내규의 조, 고칠 것인가 함께 확인할 것인가, 까닭, 고칠 내용)으로 답한다.

  nlp        자연어 처리만     내규의 목차(조의 번호와 제목)를 주고 LLM 이 고른다. 회사 문서에는 목차 말고는 닿지 않는다 — LLM 이 모르는 글이라 짐작한다
  vector     벡터 검색 포함    개정된 글을 내규의 말투로 다듬어 찾고(AI Vector Search, 조항 단위 조각), 찾은 조항의 글을 LLM 이 읽고 고른다. 고칠 조항마다 그 글로
                           한 번 더 찾아 함께 확인할 조항을 고른다
  ontology   온톨로지 함께     RDF 그래프의 관계와 추론으로 답한다(`di_impact` 의 결과를 그 조항의 것만). LLM 을 부르지 않는다. 벡터 검색이 고른 것 가운데 그래프에
                           관계가 없는 조항은 **따로** 「검토 후보」 로 붙인다 — 확정한 답과 섞지 않는다

벡터 방식은 재 본 것 가운데 가장 나은 꼴이다(조각 나누기 · 질문 다듬기 · 후보의 수 · 묻는 방법 — 설계 10.6). 지는 쪽을 약하게 만들어 놓고 비교하지 않는다.
"""
from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field

from app import di_advice as V
from app import di_impact as E
from app import di_prompts as P
from app import di_report as W
from app.di_book import Book, Unit
from app.di_diff import plain
from app.di_llm import Ask, _items, salvage
from app.di_vector import CLAUSE_MAX, Hit, chunk_head, fuse, tops_of

NLP, VECTOR, ONTOLOGY = "nlp", "vector", "ontology"
METHODS = {NLP: "자연어 처리만", VECTOR: "벡터 검색 포함", ONTOLOGY: "온톨로지 함께"}
FIX, CHECK = "fix", "check"
PICKS = {FIX: "고칠 조항", CHECK: "함께 확인할 조항"}
SHOWN = 20                       # 벡터 검색이 찾은 것 가운데 LLM 에게 글을 보여 줄 조의 수
NEXT_SHOWN = 15                  # 고칠 조항 하나와 닮은 것 가운데 LLM 에게 보여 줄 조의 수
EFFORT = "medium"                # 고르게 하는 질문의 추론 강도

Find = Callable[[Sequence[str]], Awaitable[list[list[Hit]]]]           # 찾는 문장들 → 문장마다의 순위(`di_vector.search`)


@dataclass
class Card:
    """개정된 외부 조항 하나 — 세 방식에 똑같이 주는 재료."""
    node: str
    doc: str                                   # 문서 이름
    label: str
    title: str
    changes: list[str]                         # 이 조에 든 변경들의 이름
    rows: list[dict]                           # 바뀐 단위마다 {unit, types, old_label, new_label, old, new}

    @property
    def text(self) -> str:
        out = [f"「{self.doc}」 {self.label}" + (f"({self.title})" if self.title else "")]
        for r in self.rows:
            moved = f"{r['old_label']} → " if r["old_label"] and r["new_label"] and r["old_label"] != r["new_label"] else ""
            out.append(f"- {', '.join(W.CHANGE_TYPES[t] for t in r['types'])} {moved}{r['new_label'] or r['old_label']}")
            if r["old"] and r["old"] != r["new"]:
                out.append(f"  개정 전: {r['old']}")
            if r["new"]:
                out.append(f"  {'개정 후' if r['old'] and r['old'] != r['new'] else '글'}: {r['new']}")
        return "\n".join(out)


@dataclass
class Pick:
    """고른 내규의 조 하나."""
    node: str
    action: str                                # fix · check
    why: str = ""
    change: str = ""                           # 무엇을 어떻게 고치는지
    draft: str = ""                            # 온톨로지 — 개정 검토 의견의 개정안(고치는 조항마다 한 줄)
    similarity: float | None = None            # 벡터 검색의 유사도 — 바뀐 글과 가장 가까운 조각
    via: str = ""                              # 벡터 — 어느 고칠 조항으로 한 번 더 찾아 고른 것인가
    path: list[dict] = field(default_factory=list)       # 온톨로지 — 바뀐 조항까지의 길과 칸마다의 근거(`di_report.path`)


@dataclass
class Answer:
    method: str
    card: str
    picks: list[Pick] = field(default_factory=list)
    near: list[Pick] = field(default_factory=list)       # 온톨로지 — 그래프에는 관계가 없지만 벡터 방식이 고른 조항(검토 후보)
    seen: list[str] = field(default_factory=list)        # LLM 에게 글을 보여 준 조(벡터 방식)
    calls: int = 0                                       # LLM 호출
    elapsed_ms: int = 0
    shared_ms: int = 0                                   # 온톨로지 — 그래프에 질의하고 분석한 시간. 개정 조항 전체를 한 번에 하므로 조항마다 더하지 않는다
    steps: list[dict] = field(default_factory=list)      # 단계마다 {label, ms, detail}
    error: str = ""


# ── 재료 ─────────────────────────────────────────────────────────────────────
def cards(changes: Iterable[E.Change], book: Book) -> list[Card]:
    """변경들을 바뀐 외부 조항(조)마다 하나로. 부칙은 뺀다(시행일 — 고칠 내규를 묻는 질문이 아니다)."""
    by: dict[str, dict[str, list[E.Change]]] = {}
    for c in changes:
        by.setdefault(book.line(c.unit)[-1], {}).setdefault(c.unit, []).append(c)
    out = []
    for top, units in by.items():
        u, d = book.unit(top), book.doc_of(top)
        if u.kind == "Addendum" or d is None:
            continue
        rows = []
        for n, xs in sorted(units.items(), key=lambda kv: book.unit(kv[0]).seq):
            me, text = book.unit(n), next((book.changes[c.key] for c in xs if c.key in book.changes), None)
            gone = any(c.type == "Repealed" for c in xs)
            rows.append({"unit": n, "types": [c.type for c in xs], "old_label": "" if me.added else me.label, "new_label": "" if gone else me.new_label or me.label,
                         "old": plain(text.old_text) if text else "", "new": plain(text.new_text) if text else ""})
        out.append(Card(top, d.title, u.new_label or u.label, u.title, [c.key for xs in units.values() for c in xs], rows))
    return sorted(out, key=lambda c: (book.unit(c.node).doc, book.unit(c.node).seq))


def _ids(tops: Sequence[Unit]) -> dict[str, str]:
    """내규 조마다의 짧은 번호 — 세트 전체에서 하나로 매겨, 어느 방식의 질문에서든 같은 조는 같은 번호다."""
    return {u.node: f"A{i}" for i, u in enumerate(tops, 1)}


def _contents(book: Book, tops: Sequence[Unit], ids: dict[str, str]) -> str:
    out, doc = ["[회사의 내규 목차] 조항의 제목만 있다. 글은 볼 수 없다."], None
    for u in tops:
        if u.doc != doc:
            out.append(f"「{book.docs[u.doc].title}」")
            doc = u.doc
        out.append(f"  [{ids[u.node]}] {chunk_head('', u.label, u.title)}")
    return "\n".join(out)


def article(book: Book, node: str) -> str:
    """내규의 조 하나 — 이름과 글 전부."""
    u = book.unit(node)
    lines = [f"  {x.marker + ' ' if x.parent and x.marker else ''}{t}" for x in book.body(node) if (t := plain(x.text))]
    return "\n".join([chunk_head(book.docs[u.doc].title, u.label, u.title), *lines])


_PLAIN = str.maketrans({"\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " ", "\u200b": ""})      # LLM 이 섞어 적는 줄표와 빈칸(2026-12-23 실측 611건에 205자)
_ID = re.compile(r"\[?(?<![A-Za-z0-9])A(\d+)(?!\d|\s*(?:용지|크기|규격))\]?(?:\s*-?\s*(\d+\.\d))?")      # 「A4 용지」 는 번호가 아니다


def _said(text, node: str, back: dict[str, str], book: Book) -> str:
    """LLM 이 적은 글을 사람이 읽을 글로 — 질문에서 붙인 번호(A17)는 조항의 이름으로 바꾼다. 다른 문서의 조항이면 문서 이름까지."""
    text = str(text or "").translate(_PLAIN)

    def name(m: re.Match) -> str:
        n, sub = back.get(f"A{m[1]}"), m[2]
        if n is None:
            return m[0]
        u, near = book.unit(n), "" if book.unit(n).doc == book.unit(node).doc else f"「{book.docs[book.unit(n).doc].title}」 "
        if sub and sub.startswith(u.label):                        # 「A30-5.3」 — 매뉴얼의 5. 아래 5.3
            return near + sub
        tail = m[0][m.start(2) - m.start():] if sub else ""
        if not sub and text[m.end():].lstrip(" (「").startswith(u.label):      # 「A24 제17조(점검)」 — 이름이 바로 뒤에 또 적혀 있다
            return ""
        return (near + (f"「{chunk_head('', u.label, u.title)}」" if u.label.endswith(".") else u.label) + (" " + tail if tail else ""))
    return re.sub(r"  +", " ", _ID.sub(name, text)).strip()


def _parts(book: Book, node: str) -> list[str]:
    """조 하나를 조각의 모양으로(조 스스로의 글, 항마다) — 그 조와 닮은 조항을 찾는 문장이 된다."""
    u, kids = book.unit(node), [x for x in book.body(node) if x.parent == node]
    head, own = chunk_head(book.docs[u.doc].title, u.label, u.title), plain(u.text)
    blocks = [own] if own or not kids else []
    blocks += [" ".join(f"{x.marker} {plain(x.text)}".strip() for x in book.body(k.node)) for k in kids]
    return [f"{head}\n{b}"[:CLAUSE_MAX] for b in blocks]


def _read(raw: str | Exception, ids: dict[str, str], book: Book, only: str = "") -> list[Pick]:
    """LLM 이 고른 것. only = 답에 구분이 없는 질문(모두 이것으로 본다). 답을 받지 못했거나 읽을 수 없으면 예외 — 「고를 것이 없다」 와 다르다."""
    if isinstance(raw, Exception):
        raise raw
    said = salvage(raw)
    if not isinstance(said.get("items"), list):
        raise ValueError("LLM 의 답을 읽지 못했습니다")
    back, out = {v: k for k, v in ids.items()}, {}
    for r in _items(said, "items"):
        node = back.get(str(r.get("id", "")).strip("[] "))
        action = only or r.get("action")
        if node and node not in out and action in PICKS:
            out[node] = Pick(node, action, _said(r.get("why"), node, back, book), _said(r.get("change"), node, back, book))
    return sorted(out.values(), key=lambda p: (list(PICKS).index(p.action), int(ids[p.node][1:])))


class _Clock:
    def __init__(self, answer: Answer):
        self.answer, self.start, self.last = answer, time.time(), time.time()

    def step(self, label: str, detail: str = "") -> None:
        now = time.time()
        self.answer.steps.append({"label": label, "ms": int((now - self.last) * 1000), "detail": detail})
        self.answer.elapsed_ms, self.last = int((now - self.start) * 1000), now


# ── ① 자연어 처리만 ──────────────────────────────────────────────────────────
async def nlp(card: Card, book: Book, ask: Ask, *, effort: str = EFFORT) -> Answer:
    out = Answer(NLP, card.node)
    clock, tops = _Clock(out), tops_of(book)
    ids = _ids(tops)
    try:
        out.calls = 1
        out.picks = _read((await ask([_question(card, _contents(book, tops, ids))], effort))[0], ids, book)
    except Exception as e:                                         # LLM 이 답하지 못한 것은 「없다」 가 아니다
        out.error = _why(e)
    clock.step("LLM 이 목차에서 고르기", f"내규의 조 {len(tops)}개의 제목")
    return out


# ── ② 벡터 검색 포함 ─────────────────────────────────────────────────────────
async def vector(card: Card, book: Book, ask: Ask, find: Find, *, shown: int = SHOWN, effort: str = EFFORT) -> Answer:
    out = Answer(VECTOR, card.node)
    clock, tops = _Clock(out), tops_of(book)
    ids = _ids(tops)
    try:
        out.calls += 1
        raw = (await ask([f"{P.COMPARE_REWRITE}\n\n{card.text}"], "low"))[0]
        said = "" if isinstance(raw, Exception) else raw.strip().strip("\"'「」“”").splitlines()[0][:400] if raw.strip() else ""
        clock.step("질문 다듬기", said or f"다듬지 못해 개정된 글로만 찾는다 — {_why(raw)}")
        own = [f"{card.title} {r['new'] or r['old']}".strip() for r in card.rows if r["new"] or r["old"]]
        rankings = await find([*([said] if said else []), *own])
        best: dict[str, Hit] = {}
        for h in (h for r in rankings for h in r):
            if h.node not in best or h.similarity > best[h.node].similarity:
                best[h.node] = h
        mine = fuse(([h.node for h in r], 1.0) for r in rankings[1 if said else 0:])
        order = fuse([([h.node for h in rankings[0]], 2.0), (mine, 1.0)]) if said else mine
        out.seen = order[:shown]
        clock.step("조항 단위 청크에서 의미 검색", f"내규의 조 {len(best)}개 가운데 위 {len(out.seen)}개")
        if not out.seen:
            raise ValueError("Vector Search 에 올라가 있는 내규가 없습니다")
        look = sorted(out.seen, key=lambda n: int(ids[n][1:]))
        body = "[회사의 내규 조항] 검색으로 찾은 것이다.\n" + "\n".join(f"[{ids[n]}] {article(book, n)}" for n in look)
        out.calls += 1
        out.picks = _read((await ask([_question(card, body)], effort))[0], ids, book)
        clock.step("LLM 이 찾은 조항을 읽고 고르기", f"고른 것 {len(out.picks)}개")
        if fixes := [p for p in out.picks if p.action == FIX]:
            await _next(out, fixes, book, ask, find, ids, effort)
            clock.step("고칠 조항으로 한 번 더 검색하고 고르기", f"고칠 조항 {len(fixes)}개, 더 고른 것 {sum(bool(p.via) for p in out.picks)}개")
        for p in out.picks:
            p.similarity = best[p.node].similarity if p.node in best else None
    except Exception as e:
        out.error = out.error or _why(e)
        clock.step("멈춤", out.error)
    return out


async def _next(out: Answer, fixes: list[Pick], book: Book, ask: Ask, find: Find, ids: dict[str, str], effort: str) -> None:
    """고칠 조항마다 그 글로 한 번 더 찾아, 그 조항을 고치면 함께 확인할 조항을 고른다 — 바뀐 글과는 닮지 않은 조항이 여기서 나온다."""
    parts, chosen, prompts, asked = [_parts(book, p.node) for p in fixes], {p.node for p in out.picks}, [], []
    rankings = iter(await find([t for ts in parts for t in ts]))
    for p, ts in zip(fixes, parts, strict=True):
        near: dict[str, float] = {}
        for h in (h for _ in ts for h in next(rankings)):
            near[h.node] = max(near.get(h.node, -1.0), h.similarity)
        look = sorted((n for n in near if n != p.node and n not in {f.node for f in fixes}), key=lambda n: (-near[n], n))[:NEXT_SHOWN]
        if not look:
            continue
        out.seen += [n for n in look if n not in out.seen]
        asked.append(p)
        prompts.append("\n\n".join([P.COMPARE_NEXT, f"[고칠 조항]\n{article(book, p.node)}\n[고칠 내용] {p.change or p.why}",
                                    "[다른 내규 조항]\n" + "\n".join(f"[{ids[n]}] {article(book, n)}" for n in look), P.COMPARE_NEXT_FORM]))
    out.calls += len(prompts)
    lost = []
    for p, raw in zip(asked, await ask(prompts, effort) if prompts else [], strict=True):
        try:
            more = _read(raw, ids, book, CHECK)
        except Exception as e:
            lost.append(_why(e))
            continue
        for m in more:
            if m.node not in chosen:
                m.via = p.node
                chosen.add(m.node)
                out.picks.append(m)
    if lost:                                                       # 고른 것은 남기고, 덜 물었다고 알린다
        out.error = f"고칠 조항 {len(asked)}개 가운데 {len(lost)}개는 함께 확인할 조항을 묻지 못했습니다 — {lost[0]}"


def _question(card: Card, body: str) -> str:
    return "\n\n".join([P.COMPARE, f"[개정된 외부 규정]\n{card.text}", body, P.COMPARE_FORM])


def _why(e) -> str:
    return (str(e).splitlines() or [type(e).__name__])[0][:200] if isinstance(e, Exception) else "답이 비었다"


# ── ③ 온톨로지 함께 ──────────────────────────────────────────────────────────
def ontology(card: Card, result: E.Result, book: Book, advices: V.Advices | None = None, near: Answer | None = None, *, shared_ms: int = 0) -> Answer:
    """영향 분석의 결과에서 이 조항의 것만 — 고칠 조항(개정 필요 · 신설 필요 · 개정 검토)과 함께 확인할 조항(연동 확인).

    advices = 개정 검토 의견(고칠 내용 한 줄을 여기서 가져온다) · near = 같은 조항에 대한 벡터 방식의 답(검토 후보를 여기서 고른다) · shared_ms = 분석 한 번에 걸린 시간(`di_analyze.Material.elapsed_ms`).
    """
    out, mine = Answer(ONTOLOGY, card.node, shared_ms=shared_ms), set(card.changes)
    if shared_ms:
        out.steps.append({"label": "RDF 그래프에 질의하고 분석하기", "ms": shared_ms, "detail": "개정된 조항 전체를 한 번에"})
    clock = _Clock(out)
    for i in result.items:
        fs = [f for f in i.findings if mine & set(f.changes)]
        if not fs:
            continue
        f = min(fs, key=lambda f: (E.WEIGHT[f.action], f.hops))
        if f.action not in (*E.TO_DO, E.FOLLOW):
            continue                                              # 참고 · 유지 — 닿기는 하지만 손댈 것이 아니다
        a = advices.by_node.get(i.node) if advices and f.action in E.TO_DO else None
        out.picks.append(Pick(i.node, FIX if f.action in E.TO_DO else CHECK, f.why, a.head if a else "", "\n".join(f"{r.label} {r.new or '삭제'}" for r in a.rows) if a else "",
                              path=W.path(book, f)))
    order = {u.node: k for k, u in enumerate(tops_of(book))}
    out.picks.sort(key=lambda p: (list(PICKS).index(p.action), order.get(p.node, 0)))
    if near is not None:
        reached = {n for c in card.changes for n in result.reach.get(c, ())}
        tops = {book.line(n)[-1] for n in reached} | {i.node for i in result.items if any(mine & set(f.changes) for f in i.findings)}
        out.near = [p for p in near.picks if p.node not in tops]
    clock.step("그래프의 관계와 추론에서 고르기", f"고른 것 {len(out.picks)}개" + (f", 검토 후보 {len(out.near)}개" if out.near else ""))
    return out


async def compare(card: Card, result: E.Result, book: Book, ask: Ask, find: Find, advices: V.Advices | None = None, *, shared_ms: int = 0) -> dict[str, Answer]:
    """한 조항을 세 방식으로."""
    a, b = await asyncio.gather(nlp(card, book, ask), vector(card, book, ask, find))
    return {NLP: a, VECTOR: b, ONTOLOGY: ontology(card, result, book, advices, b, shared_ms=shared_ms)}
