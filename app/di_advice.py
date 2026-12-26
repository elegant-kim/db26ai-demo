"""문서 변경 영향도 분석 — 개정 검토 의견. 정비할 조마다 개정안(신·구조문대비표의 글)과 사유, 확인할 사항을 만든다. 설계 `docs/design/10` 5.8.

어디를 왜 고치는지는 영향 분석(`di_impact`)이 이미 정했다. 여기서는 글을 만든다. **DB 를 모른다** — LLM 은 `ask`(프롬프트 여러 개 → 답 여러 개)로 부른다.

  규칙이 쓰는 것     사유 — 분석이 아는 사실을 문장으로 적는다. 그리고 셈으로 정해지는 글: 옮겨진 조항 번호, 기준 수치(옮겨 적은 값, 상위 내규의 개정안을 따르는 값,
                     외부의 기한에 회사의 검토 기한을 더해 두는 신청 기한), 바뀐 용어 이름
  LLM 이 쓰는 것     문장을 지어야 하는 글 — 새 의무, 예외, 용어의 정의, 이행 시기
  코드가 검사하는 것 고친 글을 문서에 넣어 앱의 추출 규칙으로 다시 뽑아 본다 — 없는 조항을 인용했나, 적어 준 적 없는 조항이나 숫자를 썼나, 현행의 말과 인용이 빠졌나,
                     기준에 맞나, 새 의무의 조건과 요소가 다 들어갔나(요소마다 구절을 옮기게 하고 그 구절이 글에 있는지 본다)
  LLM 이 검사하는 것 고치면서 문장이 깨졌나 — 현행과 나란히 놓고 묻는다(개정안만 보이고 「문법에 맞나」 를 물으면 멀쩡한 글의 넷 중 하나를 틀렸다고 한다)
  먼저 묻는 것       근거가 된 조항이 바뀌었을 뿐인 조는 **그대로 두면 어긋나는지**부터 묻는다(다섯 번 물어 과반). 곧바로 쓰게 하면 고칠 것이 없는 글도 고친다

LLM 의 답은 온도 0 에서도 부를 때마다 다르다. 한 번에 세 벌을 받아 검사에 가장 덜 걸린 것 가운데 가장 전형적인 것을 고르고(`pick`), 걸린 것이 있으면 무엇이 걸렸는지 적어
다시 쓰게 한다. 끝까지 남은 것은 숨기지 않고 함께 싣는다.
화면과 보고서에 나가는 글(사유, 제목, 확인 사항)은 짧은 명사형으로 적는다. LLM 에게 주는 글(사실, 할 일, 걸린 것)은 그와 따로 두고 풀어 쓴다 — 하나를 고칠 때 다른 하나가 바뀌지 않게.
조마다 따로 나아가되 상위 내규를 기다린다 — 지침의 개정안이 나와야 그것을 따르는 매뉴얼과 서식의 값이 정해진다. 다 쓰면 **개정안대로 고쳤을 때 새로 어긋나는 내규**를 찾아 그것까지 고친다:
값은 셈으로 비교하고(`_ripple`), 글은 고친 조에 기대는 연동 확인 조항마다 그 개정안과 나란히 놓고 묻는다(`_linked` — 규정에서 지침, 매뉴얼, 서식의 차례로. 어긋나지 않으면 현행 유지라고 적는다).
"""
from __future__ import annotations

import asyncio
import copy
import difflib
import json
import logging
import re
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import asdict, dataclass, field, replace

from app import di_impact as E
from app import di_prompts as W
from app.di_book import Book, Unit
from app.di_cite import Cite, Library, aliases_at, declared_aliases, extract_cites
from app.di_diff import _opcodes, plain, sentences, text_diff
from app.di_llm import has_quote
from app.di_reqs import Req, extract_reqs
from app.di_split import XDoc, XUnit, cite_label
from app.llm_client import extract_json_from_response

logger = logging.getLogger(__name__)

Ask = Callable[[list[str], str | None], Awaitable[list]]
ROUNDS = 3                      # 처음 쓰기와 다시 쓰기 두 번
SAMPLES = 3                     # 한 번에 받는 답의 수
LOOKS = 5                       # 그대로 두면 어긋나는지를 묻는 횟수
LONG = 120                      # 이보다 긴 외부 조항은 달라진 말을 따로 적어 준다(글자 수)
_LATEST = "9999-12-31"          # 외부 규정은 개정된 버전으로 읽는다
_GANADA = "가나다라마바사아자차카타파하"


# ── 결과 ─────────────────────────────────────────────────────────────────────
@dataclass
class Row:
    """신·구조문대비표의 한 줄."""
    unit: str                   # 고칠 조항 — 새 항목이면 그것을 둘 윗단위
    label: str                  # 제8조제1항 — 새 항목이면 새 번호
    old: str = ""               # 현행(새 항목이면 빈칸)
    new: str = ""
    by: str = "llm"             # rule · llm
    added: bool = False
    gone: bool = False          # 그 조항을 없앤다(아래 항목까지) — new 는 빈칸이다


@dataclass
class Advice:
    """조 하나의 개정 검토 의견."""
    node: str
    head: str = ""                                            # 무엇을 어떻게 — 한 줄
    by: str = "llm"                                           # rule · llm · both
    rows: list[Row] = field(default_factory=list)
    reasons: list[dict] = field(default_factory=list)         # 사유 — 규칙이 분석의 사실에서 적는다 {text, units: 근거가 된 조항들}
    check: list[dict] = field(default_factory=list)           # 담당자가 정하거나 확인할 것 {text, by}
    parts: list[dict] = field(default_factory=list)           # 새 의무의 요소 → 그것을 정한 구절 {what, quote, label, new: 개정안에서 더한 구절인가}
    issues: list[dict] = field(default_factory=list)          # 검사에 걸린 채 남은 것 {code, text}
    fixed: list[dict] = field(default_factory=list)           # 검사에 걸려 다시 쓰게 해서 고쳐진 것 {code, text}
    sources: dict[str, dict] = field(default_factory=dict)    # 사유의 근거가 된 조항 → {name, text}
    rounds: int = 0                                           # LLM 에게 쓰게 한 횟수
    failed: str = ""                                          # LLM 의 답을 받지 못한 까닭
    ripple: bool = False                                      # 연동 개정 — 상위 내규의 개정안 때문에 고치거나, 그래도 그대로 둘 수 있는지 본 조(그대로 두면 rows 가 비었다)
    elapsed_ms: int = 0
    made_at: str = ""                                         # 쓴 때 — 저장하는 쪽이 적는다


@dataclass
class Advices:
    by_node: dict[str, Advice] = field(default_factory=dict)
    ripples: list[dict] = field(default_factory=list)         # 개정안대로 고치면 새로 어긋나는 요건의 짝
    elapsed_ms: int = 0
    linked: dict[str, list[str]] = field(default_factory=dict)      # 연동 확인 조항 → 그것이 기대는, 고치게 된 조들. 그 개정안과 견줘 본 조다

    def dump(self) -> dict:
        return {"by_node": {k: asdict(a) for k, a in self.by_node.items()}, "ripples": self.ripples, "elapsed_ms": self.elapsed_ms, "linked": self.linked}


def load(data: dict) -> Advices:
    return Advices({k: Advice(**{**a, "rows": [Row(**r) for r in a["rows"]]}) for k, a in data["by_node"].items()}, data.get("ripples", []), data.get("elapsed_ms", 0), data.get("linked", {}))


# ── 앞서 쓴 것 이어 쓰기 ─────────────────────────────────────────────────────
def order(result: E.Result, book: Book, nodes: Iterable[str]) -> dict[str, set[str]]:
    """조 → 먼저 써야 하는 조들. 값을 따르는 상위 내규와, 같은 변경 때문에 고치는 상위 내규가 먼저다."""
    items = {i.node: i for i in result.items}
    todo = [n for n in nodes if n in items]
    level = lambda n: E._LEVEL.get(d.kind, 9) if (d := book.doc_of(n)) else 9      # noqa: E731
    why = {n: {c for f in items[n].findings if f.action in E.TO_DO for c in f.changes} for n in todo}
    on = {n: {m for m in todo if level(m) < level(n) and why[m] & why[n]} for n in todo}
    for a, b in book.req_links:
        low, up = (book.line(book.reqs[r].unit)[-1] if r in book.reqs else "" for r in (a, b))
        if low in on and up in on and low != up:
            on[low].add(up)
    out: dict[str, set[str]] = {}
    while left := [n for n in todo if n not in out]:
        for n in [n for n in left if not on[n] & set(left)] or left[:1]:      # 서로 기대면 앞선 것부터
            out[n] = on[n] & set(out)
    return out


def before(result: E.Result, book: Book, nodes: Iterable[str]) -> set[str]:
    """그 조들보다 먼저 써야 하는 조 전부 — 상위의 상위까지. 이것 없이 한 조만 쓰면 상위 내규의 개정안을 못 보고 외부의 값을 그대로 적는다."""
    nodes = set(nodes)
    on, out, left = order(result, book, dict.fromkeys([*(i.node for i in result.items if i.action in E.TO_DO), *sorted(nodes)])), set(), list(nodes)
    while left:
        new = on.get(left.pop(), set()) - out
        out |= new
        left += new
    return out - nodes


def usable(advices: Advices, made: E.Result, now: E.Result, book: Book) -> Advices:
    """앞서 쓴 의견 가운데 지금의 분석에 그대로 맞는 것. made = 그 의견을 쓸 때의 분석(같은 그래프, 고른 개정이 다를 수 있다).

    고칠 까닭이 그때와 같고, 먼저 써야 하는 상위 조의 의견이 함께 있어야 한다 — 없이 쓴 것은 상위 내규의 개정안을 못 본 글이다.
    연동 개정은 까닭이 된 상위 조의 의견이 남을 때만."""
    why = lambda r: {i.node: sorted((f.unit, f.action, f.kind, f.target, sorted(f.changes)) for f in i.findings if f.action in E.TO_DO) for i in r.items}      # noqa: E731
    then, here, out = why(made), why(now), Advices(elapsed_ms=advices.elapsed_ms)
    for n, ups in order(now, book, [i.node for i in now.items if i.action in E.TO_DO]).items():
        if n in advices.by_node and not advices.by_node[n].ripple and then.get(n) == here[n] and ups <= set(out.by_node):
            out.by_node[n] = advices.by_node[n]
    for r in advices.ripples:
        if book.line(r["upper_unit"])[-1] in out.by_node and (r["node"] in out.by_node or not here.get(r["node"]) and r["node"] in advices.by_node):
            out.ripples.append(r)
            out.by_node.setdefault(r["node"], advices.by_node[r["node"]])
    follow = {i.node for i in now.items if i.action == E.FOLLOW}
    for n, ups in advices.linked.items():                              # 위에서부터 적혀 있다 — 매뉴얼은 지침의 것이 남을 때만
        if n in follow and n in advices.by_node and n not in out.by_node and set(ups) <= set(out.by_node):
            out.by_node[n], out.linked[n] = advices.by_node[n], ups
    return out


def without(advices: Advices, nodes: Iterable[str], book: Book) -> Advices:
    """다시 쓸 조를 뺀 것 — 그 조의 개정안 때문에 생긴 연동 개정도 뺀다(다시 쓴 값으로 새로 찾는다)."""
    gone = set(nodes)
    ripples = [r for r in advices.ripples if r["node"] not in gone and book.line(r["upper_unit"])[-1] not in gone]
    left, linked = {r["node"] for r in ripples}, {}
    for n, ups in advices.linked.items():
        if n in gone or gone & set(ups):
            gone.add(n)                                                # 그 조에 기대는 조도 다시 본다
        else:
            linked[n] = ups
    return Advices({n: a for n, a in advices.by_node.items() if n not in gone and (not a.ripple or n in left or n in linked)}, ripples, advices.elapsed_ms, linked)


# ── 글 바꾸기 ────────────────────────────────────────────────────────────────
_PIECE = re.compile(r"제\s*\d+(?:-\d+)?\s*조(?:의\d+)?|제\s*\d+\s*항(?:의\d+)?|제\s*\d+\s*호(?:의\d+)?|[가-하]목")       # 「제2항의 2영업일」 은 제2항의2 가 아니다
_JOSA = {"을": "을를", "를": "을를", "은": "은는", "는": "은는", "이": "이가", "가": "이가", "과": "과와", "와": "과와"}


def _closed(word: str) -> bool:
    """받침으로 끝나는가."""
    return "가" <= word[-1:] <= "힣" and (ord(word[-1]) - 0xAC00) % 28 > 0


def _josa(word: str, josa: str) -> str:
    """낱말의 받침에 맞춘 조사. 한글로 끝나지 않으면(12.1) 읽는 법을 몰라 그대로 둔다."""
    return _JOSA[josa][0 if _closed(word) else 1] if josa in _JOSA and "가" <= word[-1:] <= "힣" else josa


def _loose(s: str) -> str:
    return r"\s*".join(map(re.escape, "".join(s.split())))


def swap_numbers(text: str, pairs: Iterable[tuple[str, str, str]]) -> tuple[str, list[bool]]:
    """옮겨진 조항의 번호를 바꾼다. pairs = (옛 번호, 새 번호, 글에 적힌 인용 문구). **한 번에 바꾼다** — 제2항 → 제3항, 제3항 → 제4항을 차례로 하면 두 번 밀린다.

    글에 온전한 번호가 없으면(「같은 조 제2항」) 인용 문구 안에서 달라진 조각만 바꾼다. 돌려주는 둘째 값 = 짝마다 바꿨는가.
    """
    pairs, table, hit = list(pairs), {}, []
    for old, new, cited in pairs:
        if re.search(_loose(old) + r"(?!\s*의\s*\d)", text):
            table[_loose(old)] = new
            hit.append(True)
            continue
        a, b = _PIECE.findall(old), _PIECE.findall(new)
        gone = [(x, y) for x, y in zip(a, b, strict=False) if x != y]
        if len(a) == len(b) and len(gone) == 1 and cited and gone[0][0] in "".join(cited.split()) and re.search(_loose(cited), text):
            table[_loose(cited)] = re.sub(_loose(gone[0][0]), gone[0][1], cited)
            hit.append(True)
        else:
            hit.append(False)
    if table:
        rx = re.compile("|".join(f"(?:{k})" for k in sorted(table, key=len, reverse=True)) + r"(?!\s*의\s*\d)")
        text = rx.sub(lambda m: next(v for k, v in table.items() if re.fullmatch(k, m.group())), text)
    return text, hit


def swap_word(text: str, old: str, new: str) -> str:
    """용어의 이름을 바꾸고 뒤의 조사를 맞춘다(을/를 · 은/는 · 이/가 · 과/와 · 으로/로). 붙여 쓴 다른 낱말(「광고」 의 「광고물」 · 「광고주」)은 그 용어가 아니다."""
    end = (ord(new[-1]) - 0xAC00) % 28 if "가" <= new[-1] <= "힣" else 0

    def put(m: re.Match) -> str:
        tail = m.group(1) or ""
        if tail in _JOSA:
            tail = _JOSA[tail][0 if end else 1]
        elif tail in ("으로", "로"):
            tail = "으로" if end and end != 8 else "로"            # 받침 ㄹ 뒤는 「로」
        return new + tail

    return re.sub(re.escape(old) + r"(?![물주업비안문사])(?:(으로|[을를은는이가과와로])(?![가-힣]))?", put, text)


def swap_amount(text: str, phrase: str, old: float, new: float) -> str | None:
    """글 속 요건의 문구에서 숫자만 바꾼다. 문구의 숫자가 그 값이 아니면(「반기마다 1회」 = 연 2회) None."""
    hits = [m for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", phrase) if float(m.group().replace(",", "")) == old]
    if len(hits) != 1 or text.count(phrase) != 1:
        return None
    m = hits[0]
    n = E.num(new)
    return text.replace(phrase, phrase[:m.start()] + (n if "," in m.group() else n.replace(",", "")) + phrase[m.end():])


# ── 고친 글을 문서에 넣어 보는 자리 ──────────────────────────────────────────
class Desk:
    """문서의 사본에 고친 글을 넣고 앱의 추출 규칙으로 인용과 숫자를 다시 뽑는다. 외부 규정은 개정된 버전으로 읽는다."""

    def __init__(self, docs: list[XDoc], book: Book):
        self.book, self.lib = book, Library(docs)
        self._habit: dict[str, set[str]] = {}
        self.base = {code: next((x for x in self.lib.series.get(code, []) if x.version == d.version), None) for code, d in book.docs.items()}

    def trial(self, code: str, rows: list[Row]) -> tuple[dict[str, list[Cite]], dict[str, list[Req]]]:
        """고친 줄마다의 인용과 숫자 — 열쇠는 줄의 번호(label)."""
        if self.base.get(code) is None:
            return {}, {}
        doc = copy.deepcopy(self.base[code])
        doc.version, at = _LATEST, {}
        for i, r in enumerate(rows):
            u = doc.by_addr.get(self.book.unit(r.unit).addr)
            if u is None:
                continue
            if r.added:
                like = u.children[-1] if u.children else None
                u = XUnit(f"new{i}", f"{u.addr}_new{i}", like.kind if like else "Paragraph", r.label, "", "", u)
                u.parent.children.append(u)
                doc.by_addr[u.addr] = u
            u.text = r.new
            at[u.addr] = r.label
            for x in list(u.walk())[1:] if r.gone else ():
                x.text = ""
        cites, reqs = defaultdict(list), defaultdict(list)
        for c in extract_cites(doc, self.lib):
            if c.src in at:
                cites[at[c.src]].append(c)
        for q in extract_reqs(doc):
            if q.unit in at:
                reqs[at[q.unit]].append(q)
        return dict(cites), dict(reqs)

    def label(self, c: Cite) -> str:
        """인용한 대상의 번호 — 개정된 버전에서의 것."""
        u = self.lib.as_of(c.doc, _LATEST).by_addr.get(c.dst) if c.doc in self.lib.series and c.dst else None
        if u is None and c.doc in self.base and self.base[c.doc] is not None:
            u = self.base[c.doc].by_addr.get(c.dst)
        return cite_label(u) if u is not None else ""

    def aliases(self, code: str, unit: Unit) -> dict[str, str]:
        """그 내규가 그 자리에서 쓸 수 있는 약칭 — 문서 코드 → 약칭."""
        doc, out = self.base.get(code), {}
        here = doc.by_addr.get(unit.addr) if doc else None
        for name, (target, _) in (aliases_at(declared_aliases(doc, self.lib), here).items() if here is not None else ()):
            if target:
                out.setdefault(target, name)
        return out

    def cites_doc(self, code: str, other: str) -> bool:
        """그 내규가 그 외부 규정의 조항을 번호로 인용해 왔는가. 아니면 새 글에도 번호를 적지 않고 내용만 적는다(표준안을 본떠 만든 내규가 그렇다)."""
        if code not in self._habit:
            doc = self.base.get(code)
            self._habit[code] = {c.doc for c in extract_cites(doc, self.lib) if c.dst and c.doc != code} if doc else set()
        return other in self._habit[code]


# ── 재료 ─────────────────────────────────────────────────────────────────────
@dataclass
class Line:
    tag: str
    unit: Unit
    text: str                   # 규칙이 고친 뒤의 글(고친 것이 없으면 현행)
    star: bool = False


@dataclass
class Need:
    """고친 글의 요건이 채워야 하는 값."""
    unit: str                   # 그 요건이 적힌 조항
    kind: str
    direction: str
    value: float
    unit_of: str
    why: str                    # 프롬프트에 적는 말(조항은 N2 같은 번호로)
    said: str = ""              # 사유에 적는 말(화면)
    why_plain: str = ""         # 프롬프트에 적는 말인데 조항을 이름으로 — 규칙이 글의 숫자를 가리지 못해 LLM 이 쓰게 될 때


class Brief:
    """조 하나를 고치는 데 쓰는 재료 — 번호 붙인 조항(N) · 외부 조항(E) · 용어(T) · 상위 내규의 개정안(U), 사실과 할 일, 그리고 규칙이 이미 정한 것(고친 글과 사유)."""

    def __init__(self, item: E.Item, result: E.Result, book: Book, desk: Desk, done: dict[str, Advice], values: dict[str, float], findings: list[E.Finding] | None = None):
        self.item, self.result, self.book, self.desk, self.done, self.values = item, result, book, desk, done, values
        self.doc = book.doc_of(item.node)
        self.changes = {c.key: c for c in result.changes}
        self.unsettled = {g.facts["requirement"] for i in result.items for f in i.findings if f.kind == "value" and f.facts["verdict"] in ("short", "stale") for g in (f, *f.also)}
        self.todo = findings if findings is not None else [f for f in item.findings if f.action in E.TO_DO]
        self.kept = [] if findings is not None else [f for f in item.findings if f.action == E.KEEP]
        merged_gap = {id(f) for f in self.todo if f.kind == "gap" and any(g.kind == "restricted" and set(g.changes) & set(f.changes) for g in self.todo)}
        self.todo = [f for f in self.todo if id(f) not in merged_gap]   # 예외를 적으면 새 의무도 정해진다 — 같은 일을 두 번 시키지 않는다
        self.unmet = bool(merged_gap)
        self.settled: list[str] = []                                   # 이 조에 걸렸지만 같은 단계의 다른 조가 정할 의무 — 그 조의 이름
        self.todo = self._shared_out(self.todo)
        self.linked = bool(self.todo) and all(f.kind == "linked" for f in self.todo)      # 상위 내규의 개정안과 견주는 조 — 외부 조항은 보이지 않는다
        self.cause = "고친 상위 조항" if self.linked else "바뀐 외부 조항"
        stars = {u for f in self.todo if f.kind != "gap" for u in self.spots(f)}
        self.lines = [Line(f"N{i}", u, plain(u.text), u.node in stars) for i, u in enumerate([u for u in book.body(item.node) if u.text], 1)]
        self.whole = self.linked or any(not book.unit(u).text for u in stars) or any(f.kind == "gap" for f in self.todo)          # 조 전체에 닿은 까닭이 있다
        self.by_node = {ln.unit.node: ln for ln in self.lines}
        self.reasons: list[dict] = []                                  # 사유 {text, units}
        self.heads: list[tuple[int, str]] = []                         # 규칙이 고친 것 — (글의 차례, 화면의 제목)
        self.ready: list[str] = []                                     # 규칙이 고친 것 — 프롬프트에 적는 말
        self.needs: dict[str, Need] = {}                               # 내규의 요건 → 채워야 하는 값
        self.outer: list[dict] = []
        self.sources: dict[str, dict] = {ln.tag: {"name": book.name(ln.unit.node), "node": ln.unit.node} for ln in self.lines}      # 프롬프트의 번호 → 조항
        self.notes: list[str] = []                                     # 코드가 덧붙이는 확인할 사항
        self.as_is = bool(self.settled) and not self.todo              # 물어 보니(또는 다른 조가 정하니) 글을 고치지 않아도 된다
        self.clashes = False                                           # 물어 보니 어긋난다 — 고친 글이 있어야 한다
        self.looked = f"신설 의무는 {', '.join(self.settled)}에 반영." if self.settled else ""      # 그렇게 본(또는 어긋난다고 본) 까닭
        self.wrong: dict[str, str] = {}                                # 조항 → 바뀐 외부 조항과 어긋나는 말
        self.short = desk.aliases(self.doc.code, self.lines[0].unit) if self.lines else {}
        self.rest = self._rules()
        if self.rest:
            self._outer()
            self._facts()
            fresh = " ".join(o["new"] for o in self.outer if o.get("new") != o.get("old") and "바뀌지 않은 조항" not in o["name"])
            for m in dict.fromkeys(m.group() for m in _LEFT_OPEN.finditer(fresh)) if not self.linked else ():
                self.notes.append(f"외부 규정의 위임 사항 확인 필요 — 「{re.sub(r'(?<=..)(?:에서|에게|에|을|를|은|는|의)$', '', m)}」.")
            self.terms = self._terms()
            self.uppers = self._uppers() if not self.linked else []

    def _shared_out(self, todo: list[E.Finding]) -> list[E.Finding]:
        """외부 조항 하나를 여러 조가 이행하면 새 의무가 그 조마다 걸린다. 같은 단계의 다른 조가 그 의무를 바로 받는 자리면(반영 위치, 예외를 적을 조, 이미 정한 조) 여기에는 적지 않는다
        — 해제일을 근거 조와 지정 조와 해제 조에 세 번 적게 된다. 하위 내규가 받는 것은 그대로 둔다(규정에는 원칙을 적는다)."""
        out, level = [], self._level(self.item.node)
        for f in todo:
            if f.kind == "duty":
                at = {c: i.node for i in self.result.items if i.node != self.item.node and self._level(i.node) == level for g in i.findings
                      if g.kind in ("gap", "restricted", "covered") and g.action != E.FOLLOW for c in g.changes if c in f.changes}
                self.settled += [n for n in dict.fromkeys(self.book.name(x) for x in at.values()) if n not in self.settled]
                if not (left := [c for c in f.changes if c not in at]):
                    continue
                f = replace(f, changes=left)
            out.append(f)
        return out

    # ── 규칙이 고치는 것 ──
    def _rules(self) -> list[E.Finding]:
        """답이 하나로 정해지는 까닭을 풀고, 남은 까닭을 돌려준다."""
        rest: list[E.Finding] = []
        numbers: dict[str, list[tuple[E.Finding, tuple[str, str, str]]]] = defaultdict(list)
        for f in self.todo:
            if f.kind == "number":
                for g in (f, *f.also):
                    numbers[g.unit].append((g, (g.facts["old"], g.facts["new"], g.facts.get("cited_as", ""))))
        for unit, rows in numbers.items():
            ln = self.by_node[unit]
            ln.text, hit = swap_numbers(ln.text, [p for _, p in rows])
            for (g, (old, new, _)), ok in zip(rows, hit, strict=True):
                if ok:
                    self._solved(g, f"인용 조항 번호 정비 — {new}", f"{ln.tag} 의 인용 번호", self._moved(g, old, new))
                else:
                    rest.append(g)
        for f in self.todo:
            if f.kind == "number":
                continue
            left = [g for g in (f, *f.also) if not (self._value(g) if f.kind == "value" else self._rename(g) if f.kind == "term_name" else False)]
            if left:
                rest.append(replace(left[0], also=left[1:]) if len(left) < 1 + len(f.also) else f)
        return rest

    def _solved(self, f: E.Finding, head: str, ready: str, *why: str) -> None:
        self.heads.append((self.book.unit(f.unit).seq, head))
        self.ready.append(ready)
        for text in why:
            self._because(f, text)

    def _because(self, f: E.Finding, text: str) -> None:
        units = list(dict.fromkeys([*(f.facts["rows"] if f.kind == "linked" else [self.changes[c].unit for c in f.changes]), *([f.facts["by"]] if f.facts.get("by") else []), *self.spots(f)]))
        if text not in [r["text"] for r in self.reasons]:
            self.reasons.append({"text": text, "units": units})

    def _moved(self, f: E.Finding, old: str, new: str) -> str:
        """그대로 두면 옛 번호가 무엇을 가리키게 되는가."""
        t = self.book.unit(f.target)
        taken = next((u for u in self.book.units.values() if u.doc == t.doc and u.added and u.label == old), None)
        name = f"「{self.book.docs[t.doc].short or self.book.docs[t.doc].title}」" if t.doc in self.book.docs else ""
        return f"인용 조항 번호 변경 — {name} {old} → {new}." + (f" 현행 유지 시 신설 조항(「{_cut(taken.text)}」) 오인용 발생." if taken else "")

    def _value(self, f: E.Finding) -> bool:
        """값을 셈으로 정하고 글의 숫자만 바꾼다 — 옮겨 적은 값, 상위 내규를 따르는 값, 새 기준에 맞춘 값. 글에서 그 숫자를 가릴 수 없으면 LLM 이 쓴다(채워야 하는 값을 `needs` 에 적어 둔다)."""
        x, me = f.facts, self.book.reqs.get(f.facts.get("requirement", ""))
        of = self.book.reqs.get(x.get("of", ""))
        if me is None or f.unit not in self.by_node or x["verdict"] == "unit":
            return False
        ups, theirs = self._followed(me), float(x["theirs"]) if x["unit"] == x["their_unit"] else None
        same_kind = theirs is not None and of is not None and of.kind == me.kind
        pick = max if x["direction"] == "AtLeast" else min
        if x["verdict"] == "stale" and theirs is not None:
            target, moved = theirs, f"{self.ext(f)} {self._amt(x['was'] or x['mine'], x)} → {self._amt(x['theirs'], x)}."
            why, said = [f"외부 규정의 값을 옮겨 적은 것이다 — {moved}"], [f"외부 규정 수치의 현행화 — {moved}"]
        elif ups or same_kind:
            target = pick([v for _, v, _ in ups] + ([theirs] if same_kind else []))
            q, _, drafted = next((u for u in ups if u[1] == target), (None, 0, False))
            base = f"{self.book.name(q.unit)} {self._amt(target, x)}." if q else f"{self.ext(f)} {self._amt(x['theirs'], x)}."
            why = [f"상위 내규{'의 개정안' if drafted else ''}에 맞춘다 — {base}" if q else f"개정된 기준에 맞춘다 — {base}"]
            said = [f"상위 내규{' 개정안' if drafted else ''} 기준 적용 — {base}" if q else f"개정 기준 적용 — {base}"]
        elif need := self._need(f, me):
            target, why = need.value, [self._norm(f), need.why_plain or need.said]
            said = [self._norm(f), need.said]
        else:
            return False
        ln = self.by_node[f.unit]
        new = swap_amount(ln.text, plain(me.text), float(x["mine"]), target)
        if new is None:
            self.needs[me.node] = Need(f.unit, me.kind, x["direction"], target, x["unit"], " ".join(why), " ".join(said))
            return False
        ln.text = new
        self._solved(f, f"{me.label or '기준 수치'} {'현행화' if x['verdict'] == 'stale' else '조정'} — {self._amt(x['mine'], x)} → {self._amt(target, x)}", f"{ln.tag} 의 값", *said)
        return True

    def _norm(self, f: E.Finding) -> str:
        """외부 기준이 어떻게 달라졌나 — `「영업기준」 제9조제1항(2027. 1. 4. 시행) 심사 기한: 3영업일 → 7영업일.`"""
        x, theirs = f.facts, E.amount(f.facts["theirs"], f.facts["their_unit"])
        label = q.label if (q := self.book.reqs.get(x.get("of", ""))) and q.label else "기준"
        return f"{self.ext(f)} {label}: " + (f"{E.amount(x['was'], x['their_unit'])} → {theirs}." if x.get("was") and x["was"] != x["theirs"] else f"{theirs}.")

    def _followed(self, me) -> list[tuple]:
        """그 요건이 따르는 상위 내규의 요건 — (요건, 맞춰야 하는 값, 개정안의 값인가). 고쳐야 하는데 아직 정하지 못한 것이 있으면 빈 목록(그 값으로는 정할 수 없다)."""
        out = []
        for a, b in self.book.req_links:
            q = self.book.reqs.get(b) if a == me.node else None
            if q is None or not (d := self.book.doc_of(q.unit)) or not d.internal or q.unit_of != me.unit_of:
                continue
            if b in self.values:
                out.append((q, self.values[b], True))
            elif b in self.unsettled:
                return []
            elif q.value is not None:
                out.append((q, q.value, False))
        return out

    @staticmethod
    def _amt(value, x: dict) -> str:
        return E.amount(value, x["unit"])

    def _need(self, f: E.Finding, me) -> Need | None:
        """종류가 다른 기한(미리 두는 시간 ↔ 상대방의 기한) — 현행 값이 「개정 전 기한 + 이 조의 다른 기한」 이었으면 새 값도 같은 셈으로 정한다."""
        x = f.facts
        if x["unit"] != x["their_unit"]:
            return None
        theirs, why = float(x["theirs"]), f"개정된 기준 {self._amt(x['theirs'], x)}"
        if x["direction"] == "AtLeast" and x.get("was"):
            others = [q for q in self.book.reqs.values() if q.unit in self.by_node and q.node != me.node and q.kind == "Deadline" and q.unit_of == me.unit_of and q.value
                      and (q.node, x["of"]) not in self.book.req_links]      # 외부의 기한을 옮겨 적은 것은 이 조가 따로 둔 기한이 아니다
            for mix in ([q] for q in others) if len(others) != 1 else ([others[0]],):
                if float(x["was"]) + sum(q.value for q in mix) == float(x["mine"]):
                    return self._sum(f, me, theirs, mix)
            if len(others) > 1 and float(x["was"]) + sum(q.value for q in others) == float(x["mine"]):
                return self._sum(f, me, theirs, others)
        if x["direction"] == "AtLeast" and x.get("was") and (slack := float(x["mine"]) - float(x["was"])) > 0:
            self.notes.append(f"현행 {self._amt(x['mine'], x)}: 개정 전 기한 {self._amt(x['was'], x)} 대비 {self._amt(slack, x)} 여유 포함. 동일한 여유 적용 시 {self._amt(theirs + slack, x)}.")
        mine = f"현행 {self.labels(f)} {self._amt(x['mine'], x)}"
        return Need(f.unit, me.kind, x["direction"], theirs, x["unit"], why, f"{mine} — 개정 기준 미달.", f"{mine}, 새 기준에 미달한다.")

    def _sum(self, f: E.Finding, me, theirs: float, mix: list) -> Need:
        x, more = f.facts, sum(q.value for q in mix)
        self.notes.append("대안 — 동일 조의 다른 기한(" + ", ".join(f"{self.book.unit(q.unit).label} {self._amt(q.value, x)}" for q in mix) + ") 단축 시 신청 기한의 조정 폭 축소 가능.")
        parts = lambda at: ", ".join(f"{at(q.unit)} {self._amt(q.value, x)}" for q in mix)      # noqa: E731
        label = lambda u: self.book.unit(u).label      # noqa: E731

        def say(at: Callable[[str], str]) -> str:
            return (f"현행 {self._amt(x['mine'], x)}은 개정 전 기한 {self._amt(x['was'], x)}에 이 조의 다른 기한({parts(at)})을 더한 값과 같다. "
                    f"같은 셈으로 새 기한 {self._amt(theirs, x)}에 {self._amt(more, x)}을 더하면 {self._amt(theirs + more, x)}이다.")

        said = (f"현행 {self._amt(x['mine'], x)} = 개정 전 기한 {self._amt(x['was'], x)} + 동일 조의 기한({parts(label)}). "
                f"개정 후 {self._amt(theirs, x)} + {self._amt(more, x)} = {self._amt(theirs + more, x)}.")
        return Need(f.unit, me.kind, x["direction"], theirs + more, x["unit"], say(lambda u: self.by_node[u].tag), said, say(label))

    def _rename(self, f: E.Finding) -> bool:
        ln = self.by_node.get(f.unit)
        if ln is None or f.facts["old"] not in ln.text:
            return False
        ln.text = swap_word(ln.text, f.facts["old"], f.facts["new"])
        self._solved(f, f"용어 명칭 정비 — 「{f.facts['new']}」", f"{ln.tag} 의 용어", f"외부 규정의 용어 명칭 변경 — 「{f.facts['old']}」 → 「{f.facts['new']}」.")
        return True

    # ── LLM 에게 보일 것 ──
    def _outer(self) -> None:
        """[E] 바뀐 외부 조항(글의 차례)과, 새 조항이 제한 · 보충한 조항. 연동 확인이면 상위 내규의 개정안."""
        if self.linked:
            for node in dict.fromkeys(n for f in self.rest for n in f.facts["tops"]):
                doc = self.book.doc_of(node)
                for r in self.done[node].rows:
                    self._add("E", self.outer, r.unit, f"「{doc.title}」 {r.label} — {'삭제' if r.gone else '신설' if r.added else '개정'}", old=r.old, new=r.new or "삭제")
            return
        keys = list(dict.fromkeys(c for f in (*self.rest, *self.kept) for g in (f, *f.also) for c in g.changes))
        if self.doc.kind == "InternalRegulation":                      # 규정에는 원칙만 — 하위 내규가 정하는 세부(새 항 아래 호까지만)는 보이지 않는다
            depth = {c: len(self.book.line(self.changes[c].unit)) for f in self.rest if f.kind == "duty" and self._lower(f) for c in f.changes}
            keys = [c for c in keys if c not in depth or depth[c] <= min(depth.values()) + 1]
        units: dict[str, list[E.Change]] = defaultdict(list)
        for k in keys:
            units[self.changes[k].unit].append(self.changes[k])
        for n in sorted(units, key=lambda n: (self.book.unit(n).doc, self.book.unit(n).seq)):
            cs, text = units[n], next((self.book.changes[c.key] for c in units[n] if c.key in self.book.changes), None)
            kind = " · ".join(dict.fromkeys({"Added": "신설", "Amended": "개정", "Repealed": "삭제", "Renumbered": "번호 변경"}[c.type] for c in cs))
            above = [f"{self.book.unit(p).label}: {plain(self.book.unit(p).text)}" for p in reversed(self.book.line(n)[1:]) if self.book.unit(p).text and p not in units]
            self._add("E", self.outer, n, f"{self.book.name(n, new=True)} — {kind}, {min((c.effective for c in cs if c.effective), default='시행일 미정')} 시행",
                      old=plain(text.old_text) if text else "", new=self._shown(n, plain(text.new_text) if text else plain(self.book.unit(n).text), units), above=above)
        for f in self.rest:
            if f.facts.get("by") and not any(o["node"] == f.target for o in self.outer):
                self._add("E", self.outer, f.target, f"{self.book.name(f.target, new=True)} — 바뀌지 않은 조항", new=plain(self.book.unit(f.target).text))

    def _shown(self, n: str, text: str, units: dict) -> str:
        """아래 목록을 보이지 않는 조항이면 「…로서 다음 각 목의 사항」 을 떼고 보인다 — 없는 목록을 찾게 하지 않는다."""
        kids = [u.node for u in self.book.units.values() if u.parent == n]
        return _LISTED.sub("", text) if kids and not any(k in units for k in kids) else text

    def _add(self, letter: str, into: list[dict], node: str, name: str, **more) -> None:
        tag = f"{letter}{len(into) + 1}"
        into.append({"tag": tag, "node": node, "name": name, **more})
        self.sources[tag] = {"name": name, "node": node}

    def tags(self, f: E.Finding) -> str:
        """그 까닭의 외부 조항 번호들 — `E1, E2`."""
        if f.kind == "linked":
            return ", ".join(o["tag"] for o in self.outer if o["node"] in f.facts["rows"])
        units = {self.changes[c].unit for c in f.changes}
        return ", ".join(o["tag"] for o in self.outer if o["node"] in units)

    def spots(self, f: E.Finding) -> list[str]:
        """그 까닭으로 고칠 조항 — 항과 그 아래 호에 함께 닿았으면 항의 본문만(호를 하나하나 고칠 일이 아니다)."""
        return [u for u in dict.fromkeys(f.units) if not any(up in f.units for up in self.book.line(u)[1:])]

    def at(self, f: E.Finding) -> str:
        return ", ".join(self.by_node[u].tag for u in self.spots(f) if u in self.by_node) or "이 조"

    def labels(self, f: E.Finding) -> str:
        return ", ".join(self.book.unit(u).label for u in self.spots(f))

    def ext(self, f: E.Finding) -> str:
        """그 까닭의 외부 조항과 시행일 — `「표준기준」 제12조제4항(2027. 1. 4. 시행)`. 함께 바뀐 항과 호는 항만 적는다."""
        units = list(dict.fromkeys(self.changes[c].unit for c in f.changes))
        tops = sorted((u for u in units if not any(up in units for up in self.book.line(u)[1:])), key=lambda u: (self.book.unit(u).doc, self.book.unit(u).seq))
        names, last = [], None
        for u in tops[:3]:
            full = self.book.name(u, new=True)
            names.append(full.split("」 ", 1)[-1] if self.book.unit(u).doc == last else full)
            last = self.book.unit(u).doc
        day = min((d for c in f.changes if (d := self.changes[c].effective)), default=None)
        return ", ".join(names) + (" 등" if len(tops) > 3 else "") + (f"({_day(day)} 시행)" if day else "(시행일 미정)")

    def cite(self, f: E.Finding) -> str:
        """새로 생긴 외부 조항을 이 내규의 글에 적는 모양 — `표준기준 제12조제4항`. 번호로 인용하지 않는 규정이면 빈칸."""
        u = self.book.unit(self.changes[f.changes[0]].unit)
        if not self.desk.cites_doc(self.doc.code, u.doc):
            return ""
        return f"{self.short.get(u.doc) or f'「{self.book.docs[u.doc].title}」'} {u.new_label or u.label}"

    def _facts(self) -> None:
        """[사실] 과 [할 일], 그리고 사유. 사실과 할 일은 나눠 적는다 — 섞어 두면 지시한 말이 개정안에 섞인다."""
        self.facts: list[str] = []
        self.todos: list[str] = []
        for f in self.rest:
            facts, todo, why = self._fact(f)
            self.facts += [t for t in facts if t not in self.facts]
            self.todos += [t for t in todo if t not in self.todos]
            if f.kind == "supplemented" and any(g.kind in ("duty", "gap") and set(f.changes) <= set(g.changes) for g in self.rest):
                continue                                               # 같은 신설 조항을 의무로 이미 적었다
            for text in why:
                self._because(f, text)
        cues = [ln.tag for ln in self.lines if _CUE.search(ln.text)]
        if cues and any(f.kind in ("gap", "duty") for f in self.rest):
            self.todos.append(f"{', '.join(cues)} 에는 문장을 더하지 않는다 — 「이 경우 …」 로 이어지는 글이라, 끼우면 그 말이 가리키는 것이 바뀐다. 더할 것은 새 항목으로 적는다.")
        for f in self.kept:
            why = {"covered": "의무를 이미 정해 두었다", "value": "새 기준을 이미 충족한다", "deferred": "값을 외부 규정에 맡겨 두었다"}.get(f.kind)
            if why and f.unit in self.by_node:
                self.facts.append(f"{self.at(f)} — {self.tags(f)} 의 {why}. 이 까닭으로는 고칠 것이 없다.")

    def _fact(self, f: E.Finding) -> tuple[list[str], list[str], list[str]]:
        """까닭 하나 → (사실, 할 일, 사유). 앞의 둘은 LLM 에게 주는 말이라 조항을 번호(N1 · E1)로, 사유는 사람이 읽는 말이라 이름으로 적는다.
        이름과 번호 뒤에는 조사를 붙이지 않는다(제○조제○항 처럼 끝이 정해진 것은 붙인다)."""
        b, x, me, them, ext, here = self.book, f.facts, self.at(f), self.tags(f), self.ext(f), self.labels(f)
        name = b.name(f.target)
        if f.kind == "value":
            mine, theirs = E.amount(x["mine"], x["unit"]), E.amount(x["theirs"], x["their_unit"])
            moved = self._norm(f)
            if x["verdict"] == "unit":
                return [f"{me} — 현행 {mine}, {them} 의 새 기준 {theirs}. 단위가 달라 그대로 비교할 수 없다."], [f"{me} 의 값을 새 기준과 같은 단위로 맞춘다."], \
                    [moved, f"현행 {here} {mine} — 단위 상이, 담당자 확인 필요."]
            need = self.needs.get(x.get("requirement", ""))
            return [f"{me} — 현행 {mine}, {them} 의 새 기준 {theirs}에 미달한다."] + ([need.why] if need else []), \
                [f"{me} 의 값을 {self._amt(need.value, x)}로 고친다." if need else f"{me} 의 값을 새 기준에 맞춘다."], \
                [moved, need.said if need else f"현행 {here} {mine} — 개정 기준 미달."]
        if f.kind == "gap":
            q = b.reqs.get(x["requirement"])
            gap = next((g for g in self.result.gaps if g.change in f.changes), None)
            missing = [p for p in gap.partial if p["unit"] in self.by_node and p["missing"]] if gap else []
            return [f"{them} — 이 새 의무를 정한 내규 조항이 아직 없다{f'({q.label})' if q and q.label else ''}.",
                    *(f"{self.by_node[p['unit']].tag} — {them} 의 의무를 일부만 정해 두었다. 빠진 것: {p['missing']}." for p in missing)], \
                [f"이 조에 {them} 의 의무를 둔다." + (f" 이미 정해 둔 것은 그대로 두고 빠진 것만 더한다 — {'; '.join(p['missing'] for p in missing)}." if missing else "")], \
                [f"{ext} 신설 — 대응하는 내규 조항 없음.", *(f"{b.unit(p['unit']).label} — 일부 반영. 미반영 사항: {p['missing']}." for p in missing)]
        if f.kind == "duty":
            lower, top = self._lower(f) if self.doc.kind == "InternalRegulation" else "", b.name(b.line(f.target)[-1], title=True)
            return [f"이 조가 이행하는 외부 조항 — {top}. 거기에 의무가 새로 생겼다({them}).", *([f"세부는 하위 내규가 정한다 — {lower}."] if lower else [])], \
                [f"이 조에 {them} 의 의무를 원칙으로 적는다." + (" 세부는 하위 내규의 일이니 적지 않는다." if lower else "")], \
                [f"이행 대상 조항({top})에 의무 신설 — {ext}.", *([f"세부 사항은 하위 내규에서 규정 — {lower}."] if lower else [])]
        if f.kind == "restricted":
            end = " 단서" if E._proviso(b.links.get((x["by"], x.get("by_rel", ""), f.target))) else ""
            how = f" 근거로 {self.cite(f)}{'을' if _closed(self.cite(f)) else '를'} 인용한다 — 번호는 그 예외를 말하는 말의 바로 앞에 적는다(「{self.cite(f)}에 따라 …」)." if self.cite(f) else ""
            return [f"{me} — {name}{end}에 기대어 정한 것이다. 거기에 예외가 새로 생겼다({them}). 지금 글대로 하면 그 예외에 해당하는 경우를 어기게 된다."
                    + (" 이 예외를 정한 내규 조항은 아직 없다." if self.unmet else "")], \
                [f"{me} 에 그 예외를 단서로 적는다.{how} 아래 목록(각 호)은 고치지 않는다."
                 + "".join(f" {ln.tag} 에는 이미 단서가 있다(「{m.group().strip()}」). 그 문장에 경우를 하나 더 넣는다 — 「다만 …하는 경우와 …인 경우에는 …한다」 처럼 맺는 말은 하나만 둔다."
                           if (m := _PROVISO.search(ln.text)) else
                           f" {ln.tag} 의 지금 문장은 글자 그대로 두고, **그 문장이 끝난 뒤에 새 문장** 「다만 …」 을 더한다. 그 문장에는 무엇이 예외인지와 그때 누가 무엇을 하는지를 적는다"
                           "(「다만 ○○에 따라 밤에 들이는 물품은 담당자가 미리 신고한다.」). 지금 문장을 나누거나 그 가운데에 끼워 넣지 않는다."
                           for u in self.spots(f) if (ln := self.by_node.get(u)))], \
                [f"{here}의 근거 조항({name}{end})에 예외 신설 — {ext}. 현행 유지 시 해당 예외 위반 소지." + (" 대응하는 내규 조항 없음." if self.unmet else "")]
        if f.kind == "supplemented":
            return [f"{me} — {name}에 기대어 정한 것이다. 그 조항을 보충하는 조항이 새로 생겼다({them})."], [], [f"{here}의 근거 조항({name})에 대한 보충 조항 신설 — {ext}."]
        if self.by_name(f):
            return [f"{me} — 회사의 용어 「{x['own']}」 의 뜻을 외부 용어 「{x['term']}」 의 이름이나 조항 번호로 정해 두었다. 외부 용어의 뜻이 바뀌면 저절로 따라간다."], [], \
                [f"내규 용어 「{x['own']}」 — 외부 용어 「{x['term']}」의 정의를 인용하므로 정의 변경({ext})이 자동 반영됨."]
        if f.kind == "term":
            return [f"같은 대상을 가리키는 용어다 — {them} 의 「{x['term']}」, {me} 의 「{x['own']}」."], \
                [f"회사의 용어는 그대로 둔다. 두 정의를 나란히 놓고 {me} 에 **빠진 말만** 더한다 — 뜻이 같은 말이 이미 있으면(고치다와 수정하다, 알리다와 통지하다) 다시 적지 않는다. "
                 "늘어놓은 말에 더할 때는 앞말의 어미까지 맞춘다(「접수하거나 처리하는 자」 에 보관을 더하면 「접수하거나 처리하거나 보관하는 자」). 빠진 말이 없으면 rows 를 빈 목록으로 둔다."], \
                [f"대응 용어의 정의 대조 — {ext} 「{x['term']}」, {here} 「{x['own']}」. 외부 규정의 정의를 기준으로 누락 문구 보완."]
        if f.kind == "term_use":
            return [f"{me} — 정의가 달라진 외부 용어를 쓴다({them})."], [f"{me} 의 글이 새 정의와 **어긋나는지** 본다. 어긋나는 말만 고치고, {_KEEP_AS_IS}"], [f"{here}에서 사용하는 외부 용어의 정의 변경 — {ext}."]
        if f.kind == "covered":
            return ([f"{me} — {them} 의 의무를 이미 정해 두었다. 다만 이행 시기가 다르다: {them} 의 「{x['at_once']}」, {me} 의 「{x['mine_text']}」."],
                    [f"{me} 의 이행 시기를 「{x['at_once']}」 에 맞춘다."],
                    [f"동일 의무의 이행 시기 상이 — {ext} 「{x['at_once']}」, 현행 {here} 「{x['mine_text']}」."]) if x.get("at_once") else ([], [], [])
        if f.kind == "basis":
            return [f"{me} — 근거로 삼은 조항이 삭제되었다({them}). 지금 글대로 두면 없는 근거에 기대게 된다."], \
                [f"{me} 에서 삭제된 조항에 기댄 말을 고친다. 그 항목이 통째로 필요 없게 되었으면 new 에 「삭제」 라고만 적는다(아래 항목까지 함께 없어진다)."], \
                [f"{here}의 근거 조항 삭제 — {ext}."]
        if f.kind == "term_name":
            return [f"{me} — 외부 규정이 용어의 이름을 바꾸었다({them}): 「{x['old']}」 → 「{x['new']}」."], ["글의 용어를 새 이름에 맞춘다."], [f"외부 규정의 용어 명칭 변경 — {ext} 「{x['old']}」 → 「{x['new']}」."]
        if f.kind == "linked":
            tops = ", ".join(b.name(n) for n in x["tops"])
            return [f"{me} — 회사의 {tops}에 기대어 정한 것이다. 그 조항을 고친다({them})."], \
                [f"이 조의 글이 고친 상위 조항과 **어긋나는지** 본다. 어긋나는 말만 고친다. {_KEEP_AS_IS}"], [f"상위 내규 개정안에 따른 연동 — {tops}."]
        if f.kind == "number":
            return [f"{me} — 인용한 조항의 번호가 바뀌었다: {x['old']} → {x['new']}."], [f"{me} 에 적힌 번호를 고친다."], [self._moved(f, x["old"], x["new"])]
        return [f"{me} — 근거로 삼은 조항의 내용이 바뀌었다({them})."], \
            [f"{me} 의 글이 이번에 바뀐 곳과 **어긋나는지** 본다. 어긋나는 말만 고친다 — 바뀌지 않은 곳의 숫자와 말은 외부 조항과 달라도 손대지 않는다. {_KEEP_AS_IS}"], \
            [f"{here}의 근거 조항 개정 — {ext}." + self._from_to(f)]

    def by_name(self, f: E.Finding) -> bool:
        """회사의 용어를 외부 용어의 이름으로 정해 두었는가(「지분증권등(이하 "대상 증권"이라 한다)」) — 뜻이 바뀌면 저절로 따라간다."""
        return f.kind == "term" and any(f.facts["term"] in self.by_node[u].text or self.by_number(u, f.target) for u in self.spots(f) if u in self.by_node)

    def by_number(self, unit: str, target: str) -> bool:
        """그 용어를 정한 외부 조항의 번호로 뜻을 정해 두었는가(「표준기준 제75조제1항에서 정한 금융투자상품」)."""
        return any(a == unit and (b == target or b in self.book.line(target) or target in self.book.line(b)) for a, _, b in self.book.links if b in self.book.units)

    def to_look(self) -> bool:
        """근거가 바뀌었을 뿐이라, 쓰기 전에 그대로 두면 어긋나는지부터 볼 조인가."""
        return all(f.kind in _LOOK or self.by_name(f) for f in self.rest) or self.only_exception()

    def only_exception(self) -> bool:
        """새 예외만 걸린 조인가 — 예외가 이 조가 정한 일에 해당하는지부터 본다(회사의 거래에 생긴 예외는 임직원의 거래를 정한 조와 상관없다). 새 의무를 둘 자리로 뽑힌 조는 묻지 않는다."""
        return bool(self.rest) and not self.unmet and all(f.kind == "restricted" for f in self.rest)

    def about_change(self, data: dict) -> bool:
        """어긋난다고 짚은 말이 숫자라면, 그 숫자가 이번에 달라진 것인가 — 「2영업일 이내」 가 그대로인데 내규의 「1영업일」 을 짚은 답은 받지 않는다."""
        said = " ".join([str(data.get("words") or ""), *(str(p.get("words") or "") for p in data.get("spots") or [] if isinstance(p, dict))])
        if not _AMOUNT.search(said):
            return True
        old, new = (Counter(_flat(m.group()) for o in self.outer for m in _AMOUNT.finditer(o.get(k) or "")) for k in ("old", "new"))
        return old != new

    def clash(self, words: Iterable[str]) -> None:
        """그대로 두면 어긋난다고 본 조 — 할 일을 그 말을 고치는 것으로 좁힌다."""
        self.clashes = True
        for ln in self.lines:
            if (ln.star or self.linked) and (w := next((w for w in words if len(w) >= 4 and has_quote(ln.text, w)), "")):
                self.wrong[ln.unit.node] = w
        if self.linked and self.wrong:
            for ln in self.lines:
                ln.star = ln.unit.node in self.wrong
        self.todos = [f"{self.by_node[u].tag} 의 「{w}」 — {self.cause}과 어긋난다. 이 말을 고치고 나머지는 글자 그대로 둔다(누가 하는 일인지도 바꾸지 않는다)." for u, w in self.wrong.items()] or [
            f"{', '.join(ln.tag for ln in self.lines if ln.star) or '이 조'} 의 글을 {self.cause}에 맞게 고친다 — {self.looked}"]
        if self.linked:
            self.todos.append("한 항목이 정한 일 **전부**가 상위 조항에서 없앤 것이면(없어진 예외를 신청하거나 알리는 절차) 말을 뒤집어 남기지 말고 new 에 「삭제」 라고만 적는다. 일부만 그러면 그 말만 뺀다.")

    def _from_to(self, f: E.Finding) -> str:
        """근거 조항에서 바뀐 문장 — 「개정 전 → 개정 후」."""
        for c in f.changes:
            t = self.book.changes.get(c)
            if t and t.old_text and t.new_text:
                a, b = ([x[s.start:s.end].strip() for s in sentences(x)] for x in (plain(t.old_text), plain(t.new_text)))
                gone, come = [s for s in a if s not in b], [s for s in b if s not in a]
                if gone and come:
                    return f" 개정 전 「{_cut(gone[0], 80)}」, 개정 후 「{_cut(come[0], 80)}」"
        return ""

    def _lower(self, f: E.Finding) -> str:
        """같은 변경을 받는 하위 내규의 조항(이미 정해 두었거나 새로 둘 자리)."""
        units = {g.unit for i in self.result.items if self._level(i.node) > self._level(self.item.node) for g in i.findings
                 if g.kind in ("covered", "gap") and set(g.changes) & set(f.changes)}
        by: dict[str, list[str]] = defaultdict(list)
        for u in sorted(units, key=lambda u: (self._level(u), self.book.unit(u).doc, self.book.unit(u).seq)):
            by[self.book.docs[self.book.unit(u).doc].title].append(self.book.unit(u).label)
        return "; ".join(f"「{title}」 {', '.join(labels)}" for title, labels in by.items())

    def _level(self, node: str) -> int:
        d = self.book.doc_of(node)
        return E._LEVEL.get(d.kind, 9) if d else 9

    def _terms(self) -> list[dict]:
        """[T] 외부 용어와 회사의 용어 — 외부 조항의 글에 나온 것만."""
        out: list[dict] = []
        words = " ".join(f"{o.get('old', '')} {o.get('new', '')} {' '.join(o.get('above', []))}" for o in self.outer)
        for a, b in sorted(self.book.adopts):
            own, theirs = self.book.terms.get(a), self.book.terms.get(b)
            if own is None or theirs is None or own.label == theirs.label or theirs.label not in words:
                continue
            d, t = self.book.doc_of(own.unit), self.book.doc_of(theirs.unit)
            if d is None or t is None or not d.internal or t.internal:
                continue
            same = self._level(own.unit) <= self._level(self.item.node)
            text = f"외부 규정의 「{theirs.label}」 = 회사의 「{own.label}」({self.book.name(own.unit)}). 이 내규에는 회사의 용어로 쓴다." if same else (
                f"「{theirs.label}」 — 이 내규에 정의가 없는 외부 규정의 용어다. 처음 나오는 곳에 그 뜻을 함께 적는다(외부 조항의 정의를 옮긴다).")       # 하위 내규에만 있는 회사의 용어는 보이지 않는다 — 보이면 쓴다
            tag = f"T{len(out) + 1}"
            out.append({"tag": tag, "text": text, "own": own.label, "theirs": theirs.label, "same": same})
            self.sources[tag] = {"name": self.book.name(own.unit), "node": own.unit}
        for theirs, own, unit in self._offices(" ".join(o["new"] for o in self.outer)):
            tag = f"T{len(out) + 1}"
            out.append({"tag": tag, "text": f"외부 규정의 「{theirs}」 = 이 회사에서는 「{own}」({self.book.name(unit)}). 회사의 이름으로 쓴다.", "own": own, "theirs": theirs, "same": True})
            self.sources[tag] = {"name": self.book.name(unit), "node": unit}
        return out

    def _offices(self, text: str) -> list[tuple[str, str, str]]:
        """외부 규정이 부르는 직책이 회사의 누구인가 — 내규에 「준법감시인은 정보교류통제 담당 임원으로서 …」 처럼 정해 둔 것 → [(외부의 이름, 회사의 이름, 정한 조항)]."""
        out = []
        for name in dict.fromkeys(m.group(1) for m in _OFFICE.finditer(text)):
            here = re.compile(rf"(?:^|[.] )([가-힣]{{2,14}}?)(?:은|는|을|를) {re.escape(name)}(?:으로서|으로 한다|을 맡|를 맡|을 겸|를 겸|로서|로 한다)")
            hit = next(((m.group(1), u.node) for u in self.book.units.values() if (d := self.book.doc_of(u.node)) and d.internal and (m := here.search(plain(u.text)))), None)
            if hit and hit[0] != name:
                out.append((name, *hit))
        return out

    def _uppers(self) -> list[dict]:
        """[U] 같은 변경 때문에 먼저 고친 상위 내규의 개정안."""
        out: list[dict] = []
        mine = {c for f in self.rest for c in f.changes}
        for i in self.result.items:
            a = self.done.get(i.node)
            if a is None or self._level(i.node) >= self._level(self.item.node) or not mine & {c for f in i.findings if f.action in E.TO_DO for c in f.changes}:
                continue
            for r in a.rows:
                d = self.book.doc_of(r.unit)
                self._add("U", out, r.unit, f"「{d.title if d else ''}」 {r.label}의 개정안", new=r.new)
        return out

    def prompt(self) -> str:
        docs = sorted({self.book.unit(o["node"]).doc for o in self.outer if (d := self.book.doc_of(o["node"])) and not d.internal})
        me = self.book.unit(self.item.node)
        parts = [W.ADVICE_LINKED if self.linked else W.ADVICE, f"[고칠 조] 「{self.doc.title}」 {me.label}({me.title})\n" + "\n".join(f"{'★' if ln.star else ''}[{ln.tag}] {ln.unit.label}: {ln.text}" for ln in self.lines)]
        if not any(u.parent == self.item.node for u in self.book.body(self.item.node)):
            parts[-1] += "\n(이 조에는 아래 항목이 없다. 새 항목을 더하지 말고 N1 의 글을 고친다.)"
        if self.ready:
            parts[-1] += "\n(이미 고쳐 둔 것이다: " + ", ".join(dict.fromkeys(self.ready)) + ")"
        parts.append(("[고치는 상위 조항]\n" if self.linked else "[외부 조항]\n") + "\n".join(_outer_text(o) for o in self.outer))
        parts.append("[사실]\n" + "\n".join(f"- {x}" for x in self.facts))
        parts.append("[할 일]\n" + "\n".join(f"- {x}" for x in self.todos))
        if self.terms:
            parts.append("[용어]\n" + "\n".join(f"[{x['tag']}] {x['text']}" for x in self.terms))
        if self.uppers:
            parts.append("[상위 내규의 개정안] 이 조의 글은 이것과 어긋나지 않게 쓴다.\n" + "\n".join(f"[{x['tag']}] {x['name']}: {x['new']}" for x in self.uppers))
        if docs:
            parts.append("[외부 규정을 적는 법]\n" + "\n".join(f"- {self._how(d)}" for d in docs))
        return "\n\n".join([*parts, W.ADVICE_RULES, W.ADVICE_FORM])

    def _how(self, code: str) -> str:
        d = self.book.docs[code]
        if not self.desk.cites_doc(self.doc.code, code):
            return f"「{d.title}」 — 이 내규가 번호로 인용하지 않는 규정이다. new 에 이 규정의 이름과 번호를 적지 않고 내용만 적는다."
        name = f"약칭 {self.short[code]}" if code in self.short else f"온전한 이름 「{d.title}」"
        if not self.must_cite(code):
            return f"「{d.title}」 — 이 조의 지금 글에는 이 규정의 번호가 없다. 번호를 적지 않고 내용만 적어도 된다. 적는다면 이름은 {name} 그대로 적는다."
        return f"「{d.title}」 — 새로 생긴 조항을 반영한 글에는 그 조항의 번호를 인용한다. 이름은 {name} 그대로 적는다."

    def must_cite(self, code: str) -> bool:
        """새 외부 조항의 번호를 글에 적어야 하는가 — 이 조가 그 규정을 이미 번호로 인용하거나, 인용한 조항의 예외를 적을 때."""
        return self.desk.cites_doc(self.doc.code, code) and (
            any(f.kind == "restricted" and self.book.unit(f.target).doc == code for f in self.rest)
            or any(a in self.by_node and b in self.book.units and self.book.unit(b).doc == code for a, _, b in self.book.links))


def changed_words(old: str, new: str, most: int = 6) -> str:
    """긴 조항에서 달라진 말만 — 「A」 → 「B」, 「C」 추가, 「D」 삭제. 전후 글을 통째로만 보이면 LLM 이 달라지지 않은 숫자를 바뀐 것으로 읽는다."""
    parts: list[list[str]] = []                                        # [지운 말, 더한 말]
    near = False
    tight = lambda t: re.sub(r"(?<=[조항호]) (?=제\d)", "", t)            # 띄어쓰기만 다른 번호는 달라진 말이 아니다    # noqa: E731
    for kind, text in text_diff(tight(old), tight(new)):
        if kind == "same":
            if near and len(text.strip()) <= 14:                       # 사이의 짧은 말은 한 덩어리로 본다 — 잘게 끊기면 읽을 수 없다
                parts[-1] = [x + text for x in parts[-1]]
            else:
                near = False
            continue
        if not near:
            parts.append(["", ""])
        parts[-1][kind == "ins"] += text
        near = True
    said = [(a.strip(" ,"), b.strip(" ,")) for a, b in parts]
    out = [f"「{_cut(a, 140)}」 → 「{_cut(b, 140)}」" if a and b else f"「{_cut(b, 140)}」 추가" if b else f"「{_cut(a, 140)}」 삭제" for a, b in said if re.search(r"[가-힣A-Za-z0-9]", a + b)]
    return ", ".join(out) if len(out) <= most else ""


def _outer_text(o: dict) -> str:
    body = [f"  개정 전: {o['old']}", f"  개정 후: {o['new'] or '삭제'}"] if o.get("old") and o["old"] != o["new"] else [f"  글: {o['new']}"]
    if len(body) == 2 and o["new"] and max(len(o["old"]), len(o["new"])) > LONG and (said := changed_words(o["old"], o["new"])):
        body.append(f"  달라진 말: {said}. 나머지는 그대로다.")
    return "\n".join([f"[{o['tag']}] {o['name']}", *(f"  윗글 {a}" for a in o.get("above", [])), *body])


def _day(iso: str) -> str:
    """2027-01-04 → 2027. 1. 4."""
    y, m, d = iso.split("-")
    return f"{y}. {int(m)}. {int(d)}."


def _cut(text: str, n: int = 34) -> str:
    text = plain(text)
    return text if len(text) <= n else text[:n].rstrip() + "…"


# ── 답을 읽기 ────────────────────────────────────────────────────────────────
_DELETED = re.compile(r"[\s<〈(\[]*삭\s*제[\s>〉)\].]*")
_NEW_AT = re.compile(r"\s*새\s*(?:항목|항|호|목)\s*(?:\(?\[?(N\d+)\]?)?.*")
_MARK = re.compile(r"^\s*(?:[①-⑳]|\d+\.(?=\s)|[가-하]\.(?=\s)|-(?=\s))\s*")
_OWN_NUMBER = re.compile(r"^\s*(?:(?:제\d+(?:-\d+)?조(?:의\d+)?)?(?:제\d+항)?(?:제\d+호)?(?:[가-하]목)?|\d+(?:\.\d+)+)(?<=[조항호목\d])\s+(?!제\d|및|또는|단서)")      # 새 항목의 글 앞에 붙여 온 제 번호 — 「제5호 제공하는 정보가 …」
_AMOUNT = re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:영업일|개월|일|년|회|명|인|퍼센트|%|억원|만원|원|시간|분)")
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u00a0": " ", "\u202f": " "})      # LLM 이 섞어 쓰는 모양
_POLITE = re.compile(r"(?:습니다|합니다|됩니다|하세요|주세요|십시오)")
_TAG = re.compile(r"(?<![A-Za-z0-9])[NETU]\d+(?!\d)")          # 한글이 바로 붙어도(「E1에」) 번호다 — \\b 는 한글 앞에서 끊기지 않는다
_UNTAG = re.compile(r"\s*[(\[]\s*[NETU]\d+(?:\s*[,·]?\s*[NETU]\d+)*\s*[)\]]")
_PROVISO = re.compile(r"(?:^|(?<=[.\s]))다만[\s,].*?다\.(?=\s|$)")
_OFFICE = re.compile(r"((?:[가-힣]{2,10} ){0,2}(?:담당 임원|담당자|책임자|책임임원|담당 부서|담당 조직))(?=\s?등?[은는이가의을를에])")      # 외부 규정이 부르는 직책
_LISTED = re.compile(r"(?:으로서|로서)?\s*다음 각 [호목]의 (?:사항|어느 하나)\s*$")
_LEFT_OPEN = re.compile(r"(?<![가-힣])([가-힣]{2,12}(?:장|회|원|처|청))[이가]\s?(?:별도로\s?|따로\s?)?정하는\s?([가-힣]{2,12})")
_HEAD_AT = re.compile(r"^(?:제\s?\d+(?:-\d+)?조(?:의\d+)?(?:\([^)]*\))?\s?)?(?:제\d+항\s?)?(?:제\d+호\s?)?(?:\d+\.\d+\s)?(?:의|에|를|을|은|는|에서)?\s*")      # 어디인지는 화면에 따로 보인다
_NOT_SUBJECT = re.compile(r"(?:하|되|있|없|않|받|오|가|내|주|보|싣|적|만드)는$|(?:같|많|적|않|높|낮|받|얻)은$|(?:없|같|높|깊|낱낱|일일)이$")      # 「보관하는 자」 · 「빠짐없이」
_CUE = re.compile(r"다\.\s+이 경우\s")
_CUT_OFF = re.compile(r"\S*(?:따라|의하여|위하여|관하여|대하여|통하여|하고|하며|하여)다?\.(?=\s|$)")      # 「…에 따라. 다만」 · 「…에 따라다.」
_UNLIKE = re.compile(r"[가-힣]+(?:하는|되는|는|한|된)\s+(?:또는|및|그리고)\s+[가-힣]+(?:하는|되는|는|한|된)\s+(?:자|것|경우|사람|일)(?![가-힣]{2})")      # 「싣는 또는 나르는 자」
_HALF_LISTED = re.compile(r"[가-힣]에는 (?:(?!에는 )[^.])*?([가-힣]+(?:하고|하며)), (?:(?!에는 )[^.])*?(?:사항|내용|것|절차|방법|기준)[을이] 포함")      # 「절차에는 서류를 검사하고, 보관에 관한 사항을 포함한다」
_AFTER_DAY = re.compile(r"(?<!다음) 날부터 (지체 ?없이|즉시)")
KEPT = 0.75                     # 현행 문장의 말 가운데 개정안에 그대로 남아야 하는 비율 — 아래면 문장이 사라졌거나 다른 말로 바꿔 쓴 것이다


def next_label(book: Book, parent: str) -> str | None:
    """그 조항의 맨 끝에 둘 새 항목의 번호 — 제15조제4항 다음은 제15조제5항, 5.5 다음은 5.6. 아래 항목이 없으면 None."""
    kids = sorted((u for u in book.units.values() if u.parent == parent and not u.added), key=lambda u: u.seq)
    return _after(kids[-1].label) if kids else None


def _after(label: str) -> str | None:
    if m := re.search(rf"([{_GANADA}])목$", label):
        i = _GANADA.index(m.group(1))
        return label[:m.start()] + (f"{_GANADA[i + 1]}목" if i + 1 < len(_GANADA) else f"{_GANADA[0]}{_GANADA[0]}목")
    m = re.search(r"(\d+)(\D*)$", label)
    return label[:m.start()] + str(int(m.group(1)) + 1) + m.group(2) if m else None


@dataclass
class Draft:
    head: str = ""
    rows: list[Row] = field(default_factory=list)
    check: list[dict] = field(default_factory=list)
    issues: list[dict] = field(default_factory=list)
    parts: list[dict] = field(default_factory=list)
    strange: int = 0            # 재료 어디에도 없는 낱말의 수
    raw: str = ""


def _bad(code: str, text: str) -> dict:
    return {"code": code, "text": text}


def read(b: Brief, raw: str) -> Draft:
    """LLM 의 답 → 초안. 못 읽은 것은 걸린 것으로 적는다."""
    d, data = Draft(raw=raw), extract_json_from_response(raw)
    if "parse_error" in data or not isinstance(data.get("rows"), list):
        d.issues.append(_bad("shape", "답이 정해 준 모양의 JSON 이 아니다"))
        return d
    d.head = _HEAD_AT.sub("", _named(b, str(data.get("head") or "").strip()))
    tags = {ln.tag: ln for ln in b.lines}
    for r in data["rows"]:
        at, new = str(r.get("at", "")).strip("[]★ "), tidy(b, str(r.get("new") or ""))
        if at in tags and not _DELETED.fullmatch(new) and next_label(b.book, tags[at].unit.node) and _likeness(tags[at].text, new) < 0.4:
            at = f"새 항목 {at}"                                         # 목록의 머리 글을 통째로 바꿨다 — 그 아래 새 항목을 말한 것이다
        if at in tags:
            ln = tags[at]
            if _DELETED.fullmatch(new):
                d.rows.append(Row(ln.unit.node, ln.unit.label, plain(ln.unit.text), "", gone=True))
                continue
            new = restored(b, ln, respace(ln.text, new if _HALF_LISTED.search(ln.text) else nominal(new)))
            if plain(new) != ln.text:
                d.rows.append(Row(ln.unit.node, ln.unit.label, plain(ln.unit.text), new))
        elif m := _NEW_AT.fullmatch(at):
            parent = tags[m.group(1)].unit.node if m.group(1) in tags else b.item.node
            if next_label(b.book, parent) is None and parent != b.item.node:
                parent = b.book.unit(parent).parent or parent          # 「새 항목 N2」 — N2 아래에 목록이 없으면 N2 가 든 목록의 맨 끝을 말한 것이다
            label = next_label(b.book, parent)
            if label is None:
                d.issues.append(_bad("shape", f"{at} — 아래 항목이 없는 조항이다. 새 항목을 더하지 말고 글을 고친다"))
            else:
                for _ in range(sum(x.added and x.unit == parent for x in d.rows)):
                    label = _after(label)
                d.rows.append(Row(parent, label, "", _OWN_NUMBER.sub("", nominal(new)), added=True))
        else:
            d.issues.append(_bad("shape", f"at 이 「{at}」 인 줄이 있다 — N1 같은 번호나 「새 항목」 이어야 한다"))
    for x in data.get("check") or []:
        text = _named(b, str((x.get("text") if isinstance(x, dict) else x) or "").strip())
        if text:
            d.check.append({"text": text, "by": "llm"})
    return d


def tidy(b: Brief, new: str) -> str:
    """개정안의 글에서 사람이 한눈에 지울 것을 걷는다 — 앞에 붙인 번호(「제8조제1항: 」 · 「① 」), 근거의 번호(「(E1)」), 약칭을 정하지 않은 규정의 줄인 이름."""
    text = _UNTAG.sub("", new.strip()).translate(_QUOTES)
    text = re.sub(r"(?<![A-Za-z0-9])[ETU]\d+\s*(?=「)", "", text)
    text = re.sub(r"^\s*(?:제\s*\d[^\s:]*|\d+(?:\.\d+)+|서식\s*\d+[^:]{0,8}|새 항목[^:]{0,6})\s*[:：]\s*", "", text)
    text = _MARK.sub("", text)
    text = _AFTER_DAY.sub(r" 후 \1", text)                        # 「게시한 날부터 지체 없이」 — 기한의 숫자만 바꾼 자국
    text = re.sub(r'\(이하 "([^"]+)"\)', lambda m: f'(이하 "{m.group(1)}"{"이라" if _closed(m.group(1)) else "라"} 한다)', text)
    text = re.sub(r'(\S[^"()]*자)\(이하 "\1"라 한다\)', r'자(이하 "\1"라 한다)', text)      # 「…하는 위탁 제작자(이하 "위탁 제작자"라 한다)」 — 제 이름으로 저를 정했다
    if "다만," in text and not any("다만," in u.text for u in b.book.units.values() if u.doc == b.doc.code):
        text = re.sub(r"다만,\s*", "다만 ", text)                  # 이 내규가 쉼표 없이 쓰면 그대로
    if "해야" in text and not any(re.search(r"해야\s?(?:한|하|할)", u.text) for u in b.book.units.values() if u.doc == b.doc.code):
        text = re.sub(r"해야(?=\s?(?:한|하|할))", "하여야", text)     # 「…하여야 한다」 로 쓰는 내규다
    for d in b.book.docs.values():
        if d.short and d.short != d.title and not d.internal and d.code not in b.short:
            text = text.replace(f"「{d.short}」", f"「{d.title}」")
        text = re.sub(rf"(?<!「){re.escape(d.title)}(?!」)(?=[\s에의을를은는이가과와])", f"「{d.title}」", text) if len(d.title) >= 8 else text
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def nominal(text: str) -> str:
    """「포함한다」 로 맺는 나열에 섞인 문장 조각을 명사로 — 「절차에는 결과를 확인하고, 공유에 관한 사항을 포함한다」 → 「… 확인하는 것과 공유에 관한 사항을 포함한다」.

    다시 쓰라고 해도 같은 꼴로 돌아온다(세 벌 가운데 둘이 끝까지 그랬다). 뜻이 달라지지 않는 자리라 코드가 고친다."""
    while m := _HALF_LISTED.search(text):
        rest = text[m.end(1) + 1:m.end()].lstrip()
        text = text[:m.end(1) - 2] + ("하는 것, " if re.search(r"[가-힣](?:하고|하며), ", rest) else "하는 것과 ") + rest + text[m.end():]
    return text


def _named(b: Brief, text: str) -> str:
    """제목과 확인할 사항, 검사에 걸린 까닭의 글에서 번호를 조항의 이름으로 바꾸고 뒤의 조사를 붙여 맞춘다 — 읽는 사람은 N1 이 무엇인지 모른다."""
    text = re.sub(r"[NETU]\d+\(((?:제\d|서식|별표|부칙|\d)[^()]*)\)", r"\1", text)      # 「N1(제4조제1항)」 — 이미 이름을 곁에 적었다
    text = _UNTAG.sub("", text).translate(_QUOTES)
    for tag in sorted({t for t in _TAG.findall(text) if t in b.sources}, key=len, reverse=True):
        name = b.book.unit(b.sources[tag]["node"]).label if tag[0] == "N" else b.sources[tag]["name"].split(" — ")[0]
        text = re.sub(rf"(?<![A-Za-z0-9]){tag}(?!\d)(?:([을를은는이가과와])(?=[\s,.]|$))?", lambda m, name=name: name + _josa(name, m.group(1) or ""), text)
    text = re.sub(r"(제\d[\d\-조항호목의가-하]*[조항호목]|제\d+조의\d+) (은|는|이|가|을|를|과|와|의)(?=\s)",
                  lambda m: m.group(1) + _josa(m.group(1), m.group(2)), text)
    text = re.sub(r"(?<!구)조문(?!대비표)", "조항", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def respace(old: str, new: str) -> str:
    """현행과 띄어쓰기 · 따옴표의 모양만 다른 곳은 현행대로 — 「심사 자료」 를 「심사자료」 로 적어 온 것은 고친 것이 아니다(신·구조문대비표에 바뀐 말로 보인다)."""
    a, b = ([(m.group(2), m.group(1)) for m in re.finditer(r"(\s*)(\S)", t)] for t in (plain(old), new))
    same = lambda cs: [c.replace("'", '"') for c, _ in cs]      # noqa: E731
    out, end = [[g, c] for c, g in b], None
    for i, j, n in difflib.SequenceMatcher(None, same(a), same(b), autojunk=False).get_matching_blocks():
        if n >= 3:
            for k in range(n):
                out[j + k] = [a[i + k][1] if k else out[j][0], a[i + k][0]]
            if i and j > 1 and (end and end[0] == i and end[1] == j - 1) and out[j - 1][1] == ",":
                out[j - 1] = ["", ""]                                  # 이어진 글 사이에 쉼표만 끼웠다
            end = (i + n, j + n)
    return "".join(g + c for g, c in out).strip()


def restored(b: Brief, ln: Line, new: str) -> str:
    """그대로 두어야 하는 현행의 말을 코드가 되돌린다 — LLM 은 글을 베껴 쓰다가 낱말을 비슷한 말로 바꾸고(「지키기」 → 「준수하기」) 번호를 두 번 적는다."""
    if {f.kind for f in b.rest} <= _EXACT:
        new = keep_words(ln.text, new, " ".join(f.facts.get("mine_text", "") for f in b.rest))
    if ln.star and {f.kind for f in b.rest if ln.unit.node in b.spots(f)} == {"restricted"}:
        new = keep_sentences(ln.text, new)
    for word in re.findall(r'"([^"]{2,30})"', ln.text):               # 뜻을 정하는 용어의 따옴표를 빼고 적어 온다
        if f'"{word}"' not in new:
            new = new.replace(f"「{word}」" if f"「{word}」" in new else word, f'"{word}"', 1)
    return new


def keep_words(old: str, new: str, allowed: str = "") -> str:
    """앞뒤의 말은 그대로인데 한 낱말만 다른 말로 바뀐 자리 — 현행의 낱말로. 어미만 달라졌으면(「싣는」 → 「싣거나」) 그대로 두고, 「의」 만 빼거나 넣은 것(「출장의 결과」 → 「출장 결과」)은
    되돌린다. allowed = 바꾸는 것이 일인 말."""
    a, b, gone = plain(old).split(), re.split(r"(\s+)", new), set(reworded(old, new, allowed))
    words = b[::2]
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, words, autojunk=False).get_opcodes():
        if op != "replace":
            continue
        paired = i2 - i1 == j2 - j1 <= 2                               # 낱말끼리 짝이 맞는다. 아니면 바뀐 자리의 처음과 끝만 본다
        for i, j in zip(range(i1, i2), range(j1, j2), strict=True) if paired else ((i1, j1), (i2 - 1, j2 - 1)):
            if paired and any(w in a[i] for w in gone) or a[i].removesuffix("의") == words[j].removesuffix("의"):
                words[j] = a[i]
    b[::2] = words
    return "".join(b)


def keep_sentences(old: str, new: str) -> str:
    """단서를 더하는 일에서 현행의 문장과 거의 같은 문장은 현행의 문장으로."""
    for s in cut_into(old, new):
        near = max(sentences(new), key=lambda x: _likeness(s, new[x.start:x.end]), default=None)
        if near is not None and _likeness(s, new[near.start:near.end]) >= 0.9:
            new = new[:near.start] + s + new[near.end:]
    return new


def merged(b: Brief, d: Draft | None) -> list[Row]:
    """규칙이 고친 줄과 LLM 이 쓴 줄을 합친다(글의 차례). LLM 은 규칙이 고친 글을 보고 썼다 — 같은 조항이면 LLM 의 것."""
    rows = {r.unit: r for r in (d.rows if d else []) if not r.added}
    out = []
    for ln in b.lines:
        r = rows.get(ln.unit.node)
        if r is None and ln.text != plain(ln.unit.text):
            r = Row(ln.unit.node, ln.unit.label, plain(ln.unit.text), ln.text, "rule")
        if r is not None:
            out.append(r)
    gone = {r.unit for r in out if r.gone}                             # 없앤 조항의 아래 항목은 함께 없어진다
    return [r for r in out if not gone & set(b.book.line(r.unit)[1:])] + [r for r in (d.rows if d else []) if r.added and r.unit not in gone]


def _likeness(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _squeezed(a), _squeezed(b), autojunk=False).ratio()


def _typical(texts: list[str]) -> str:
    """여러 글 가운데 다른 것들과 가장 비슷한 것."""
    return max(texts, key=lambda t: sum(_likeness(t, o) for o in texts), default="")


def pick(drafts: list[Draft]) -> Draft:
    """검사에 가장 덜 걸린 것, 재료에 없는 낱말이 적은 것, 그 가운데 다른 답들과 가장 비슷한 것 — 어쩌다 한 번 나온 별난 글을 고르지 않는다."""
    text = {id(d): "\n".join(f"{r.label} {r.new}" for r in d.rows) for d in drafts}
    return min(drafts, key=lambda d: (len(d.issues), d.strange, -sum(_likeness(text[id(d)], text[id(o)]) for o in drafts if o is not d)))


def strange_words(b: Brief, d: Draft) -> list[str]:
    """재료(현행, 외부 조항, 할 일) 어디에도 없는 낱말 — 지어낸 조건이 섞였을 때 나온다. 어미가 달라 걸리는 것도 있어 고를 때만 쓴다."""
    given = _squeezed(b.prompt())
    return [w for r in d.rows for stem, w in _words(r.new).items() if len(stem) >= 2 and stem not in given]


# ── 검사하기 ─────────────────────────────────────────────────────────────────
_EXACT = {"value", "number", "term_name", "gap", "duty", "restricted", "supplemented", "term", "covered"}      # 무엇을 고칠지 정해진 까닭 — 나머지 말은 그대로여야 한다
_LOOK = {"content", "term_use", "supplemented", "linked"}                          # 근거가 바뀌었을 뿐인 까닭 — 그대로 두면 어긋나는지를 먼저 묻는다
_KEEP_AS_IS = "그대로 두어도 되면 rows 를 빈 목록으로 둔다."


def check(b: Brief, d: Draft) -> list[dict]:
    """초안을 문서에 넣어 보고 걸리는 것 — [{code, text}]. 글은 LLM 에게 그대로 돌려주는 말이다."""
    if not d.rows:                                                     # 고칠 것이 없으면 비워 두라고 한 조가 있다
        return [] if not b.clashes and all(f.kind == "term" or f.kind in _LOOK for f in b.rest) else [_bad("empty", "고친 글이 없다 — ★ 이 붙은 항목을 고치거나 새 항목을 더한다")]
    before, _ = b.desk.trial(b.doc.code, [Row(r.unit, r.label, r.old, b.by_node[r.unit].text) for r in d.rows if not r.added])
    cites, reqs = b.desk.trial(b.doc.code, d.rows)
    given = b.prompt()
    out = [x for r in d.rows for x in (_removed(b, r) if r.gone else (*_shape(b, r), *(_kept(b, r) if not r.added else ())))]
    out += [*_cites(b, d, before, cites, given), *_job(b, d, reqs), *_terms_used(b, d), *_invented(d, given)]
    return list({x["text"]: x for x in out}.values())


def _spot(b: Brief, r: Row) -> str:
    return r.label if r.added else f"{b.by_node[r.unit].tag}({r.label})"


def _removed(b: Brief, r: Row) -> Iterable[dict]:
    if not any(f.kind == "basis" and r.unit in b.book.line(u) for f in b.rest for u in f.units) and not (b.linked and (not b.wrong or r.unit in b.wrong)):
        yield _bad("lost", f"지운 항목({_spot(b, r)})은 근거가 삭제된 항목이 아니다 — 지우지 않는다")


def _shape(b: Brief, r: Row) -> Iterable[dict]:
    """글의 모양 — 말투, 늘어놓기, 단서의 자리, 목록의 끝맺음."""
    at, kids = _spot(b, r), [u.text for u in b.book.units.values() if u.parent == r.unit and not u.added and u.text]
    if _POLITE.search(r.new):
        yield _bad("style", f"{at} 의 말투가 내규와 다르다 — 「…한다」 로 쓴다")
    if "생략" in r.new or "…" in r.new:
        yield _bad("cut", f"{at} 의 글을 줄였다 — 전체를 적는다")
    if re.search(r"[(\[]\s?\d\s?[)\]]", r.new):
        yield _bad("style", f"{at} 의 글에 (1), (2) 로 늘어놓은 것이 있다 — 문장으로 이어 쓴다")
    if re.search(r"다음 각 [호목]", r.new) and "\n" not in r.new and (r.added or not kids):
        yield _bad("style", f"{at} — 「다음 각 호(목)」 라고 적었지만 그 아래 목록이 없다. 내용을 문장으로 적는다")
    if m := _TAG.search(r.new):
        yield _bad("tag", f"{at} 의 글에 번호({m.group()})가 섞였다 — 조항의 이름으로 적거나 뺀다")
    starts = lambda t: len(re.findall(r"(?:^|\.\s*)다만(?=[\s,])", t))      # noqa: E731
    if starts(r.new) > max(1, starts(r.old)):
        yield _bad("style", f"{at} 에 「다만」 이 잇달아 나온다 — 단서를 한 문장으로 잇는다. 「다만 …하는 경우와 …인 경우에는 …한다」 처럼 맺는 말은 하나만 둔다")
    if len(re.findall(r"[^.\s]\s+다만(?=[\s,])", r.new)) > len(re.findall(r"[^.\s]\s+다만(?=[\s,])", r.old)):
        yield _bad("style", f"{at} — 「다만」 이 문장의 가운데에 있다. 현행의 문장은 그대로 두고, 그 문장이 끝난 뒤에 「다만 …」 을 새 문장으로 적는다")
    if (m := _CUT_OFF.search(r.new)) and not _CUT_OFF.search(r.old):
        yield _bad("broken", f"{at} 의 「{m.group().strip()}」 — 문장이 도중에 끊겼다. 현행의 문장은 그대로 두고 더할 말은 새 문장으로 적는다")
    if (m := _UNLIKE.search(r.new)) and not _UNLIKE.search(r.old):
        yield _bad("broken", f"{at} 의 「{m.group().strip()}」 — 늘어놓은 말의 꼴이 맞지 않는다. 「접수하거나 처리하는」 처럼 앞말의 어미를 맞춘다")
    if r.added and kids and _is_sentence(kids[-1]) != _is_sentence(r.new):
        yield _bad("shape", f"{at} 의 끝맺음이 그 목록의 다른 항목과 다르다 — " + ("온전한 문장(「…한다.」)으로 적는다" if _is_sentence(kids[-1]) else f"문장이 아니라 「…{plain(kids[-1])[-10:]}」 처럼 끝낸다"))
    if r.added and kids and _is_sentence(r.new) and _has_subject(plain(kids[-1])) and not _has_subject(r.new):
        yield _bad("shape", f"{at} 에 누가 하는지가 없다 — 어느 부서나 누가 하는 일인지 주어를 적는다")
    if not r.added and _is_sentence(r.old) and not _is_sentence(r.new):
        yield _bad("shape", f"{at} 의 글이 문장으로 끝나지 않는다 — 목록에 더할 항목이면 at 에 「새 항목 {b.by_node[r.unit].tag}」 라고 적고 {b.by_node[r.unit].tag} 의 글은 그대로 둔다")


def _kept(b: Brief, r: Row) -> Iterable[dict]:
    """고칠 곳인가, 그리고 고치지 않을 말이 그대로 있나."""
    at, me = _spot(b, r), b.by_node[r.unit]
    wide = {u for f in b.rest if f.kind != "restricted" for u in b.spots(f)}
    if not (b.whole or me.star or any(r.unit in b.book.line(s) or s in b.book.line(r.unit) for s in wide)):
        yield _bad("extra", f"{at} — 사실과 상관없는 항목이다. 고치지 않는다")
    wrong = _squeezed(b.wrong.get(r.unit, ""))
    cut = [(old, gone) for old, gone in lost(me.text, r.new) if not wrong or wrong not in _squeezed(old)]      # 어긋나는 말을 빼는 것이 일이다
    for old, gone in cut:
        yield _bad("lost", f"{at} 의 현행 문장(「{_cut(old, 60)}」)에서 빠졌거나 다른 말로 바뀐 것이 있다: 「{'」, 「'.join(gone)}」 — 사실과 상관없는 말은 글자 그대로 둔다")
    if not cut and {f.kind for f in b.rest} <= _EXACT and (gone := reworded(me.text, r.new, " ".join(f.facts.get("mine_text", "") for f in b.rest))):
        yield _bad("lost", f"{at} 의 현행 글에 있던 말이 없어졌다: 「{'」, 「'.join(gone)}」 — 뜻이 같은 다른 말로 바꾸지 말고 글자 그대로 둔다")
    if not cut and {f.kind for f in b.rest} <= _EXACT and (must := softened(me.text, r.new)):
        yield _bad("lost", f"{at} 의 의무 표현(「…{must}」)이 「한다」 로 약해졌다 — 현행의 문장은 그 말까지 글자 그대로 두고, 더할 말은 그 뒤에 새 문장으로 적거나 「…하여야 하며」 로 잇는다")
    if me.star and {f.kind for f in b.rest if r.unit in b.spots(f)} == {"restricted"}:
        for s in (cut := cut_into(me.text, r.new)):
            yield _bad("lost", f"{at} 의 현행 문장이 달라졌다(「{_cut(s, 60)}」) — 그 문장은 글자 그대로 두고, 그 뒤에 「다만 …」 을 새 문장으로 더한다")
        first = plain(me.text)[:sentences(plain(me.text))[0].end]
        if not cut and not _squeezed(r.new).startswith(_squeezed(first)):
            yield _bad("order", f"{at} 의 현행 문장 앞에 다른 말을 끼웠다 — 예외는 그 문장 뒤에 「다만 …」 으로 적는다")
    if not any(f.kind in ("value", "covered") and r.unit in f.units for f in b.rest):
        old, new = ({_flat(m.group()) for m in _AMOUNT.finditer(t)} for t in (me.text, r.new))
        swapped = {_flat(m.group()) for o in b.outer for m in _AMOUNT.finditer(o.get("old") or "")} - {_flat(m.group()) for o in b.outer for m in _AMOUNT.finditer(o["new"])}
        if gone := sorted(old - new - swapped):
            yield _bad("number", f"{at} — 이번 개정으로 달라지지 않은 값을 바꾸었다: 「{'」, 「'.join(gone)}」. 그대로 둔다")
    if cue := moved_cue(me.text, r.new):
        yield _bad("order", f"{at} — 이어지는 문장(「{_cut(cue, 40)}」)이 가리키는 것이 달라졌다. 더한 문장을 그 뒤로 옮기거나, 새 항목으로 더하고 이 항목은 그대로 둔다")


def _cites(b: Brief, d: Draft, before: dict[str, list[Cite]], cites: dict[str, list[Cite]], given: str) -> Iterable[dict]:
    """인용 — 없는 조항, 적어 준 적 없는 조항, 빠진 인용, 번호로 인용하지 않는 규정, 새로 생긴 외부 조항."""
    number = lambda n: _flat(b.book.unit(n).new_label or b.book.unit(n).label)      # noqa: E731
    known = [(b.book.unit(o["node"]).doc, number(o["node"])) for o in b.outer] + [(b.doc.code, _flat(b.book.unit(b.item.node).label))]
    known += [(b.book.unit(s["node"]).doc, _flat(b.book.unit(s["node"]).label)) for t, s in b.sources.items() if t[0] in "TU"]
    had = {(c.doc or c.doc_name, c.dst) for cs in before.values() for c in cs}
    kept = {(c.doc or c.doc_name, c.dst) for cs in cites.values() for c in cs}
    for r in d.rows:
        at = _spot(b, r)
        for c in cites.get(r.label, []):
            label = _flat(b.desk.label(c)) if c.status == "ok" and c.dst else ""
            if c.status == "missing":
                yield _bad("cite", f"{at} 의 「{c.cited_as}」 — 그런 조항이 없다")
            elif c.status == "outside" and c.doc_name not in given:
                yield _bad("cite", f"{at} 의 「{c.doc_name}」 — 적어 준 적이 없는 문서다")
            elif label and (c.doc, c.dst) not in had and not any(doc == c.doc and (k.startswith(label) or label.startswith(k)) for doc, k in known):
                yield _bad("cite", f"{at} 의 「{c.cited_as}」 — 적어 준 적이 없는 조항을 인용했다")
            if label and c.doc == b.doc.code and (c.doc, c.dst) not in had and any(c.cited_as in o["new"] for o in b.outer if not b.linked):
                yield _bad("cite", f"{at} 의 「{c.cited_as}」 — 외부 조항 안에서 쓰는 번호를 그대로 옮겼다. 이 내규의 {c.cited_as} 이 아니다. 번호를 빼고 무엇인지를 적는다")
            if r.added and label and c.doc == b.doc.code and re.match(r"\s*(?:에|의 규정에)\s*(?:따라|따른|의하여|의한)", r.new.split(c.cited_as, 1)[-1]):
                yield _bad("cite", f"{at} 의 「{c.cited_as}」 — 이 항목의 근거가 아니다. 빼고 내용만 적는다")
            if c.doc and c.dst and c.status != "outside" and (c.doc, c.dst) not in had and not b.book.docs[c.doc].internal and not b.desk.cites_doc(b.doc.code, c.doc):
                yield _bad("habit", f"{at} — 이 내규가 번호로 인용하지 않는 규정이다(「{b.book.docs[c.doc].title}」). 이름과 번호를 빼고 내용만 적는다")
        for c in before.get(r.label, []) if not r.gone else ():
            if c.status == "ok" and (c.doc, c.dst) not in kept:
                yield _bad("lost", f"{at} 의 현행 글에 있던 인용이 빠졌다: 「{c.cited_as}」")
    fresh = [o for o in b.outer if o["node"] in _new_units(b) and b.must_cite(b.book.unit(o["node"]).doc)]
    targets = {(b.book.unit(o["node"]).doc, number(o["node"])) for o in fresh}
    if targets and not any(c.doc == doc and (label := _flat(b.desk.label(c))) and (k.startswith(label) and len(label) > 2 or label.startswith(k))
                           for cs in cites.values() for c in cs for doc, k in targets if (c.doc, c.dst) not in had):
        yield _bad("source", "새로 생긴 외부 조항의 번호를 인용하지 않았다 — 어느 조항에 따른 것인지 적는다: " + ", ".join(f"{o['tag']} {o['name'].split(' — ')[0]}" for o in fresh))


def _job(b: Brief, d: Draft, reqs: dict[str, list[Req]]) -> Iterable[dict]:
    """시킨 일을 했나 — 채워야 하는 값, 예외, 이행 시기, 정의, 새 의무의 조건."""
    changed = {r.unit: r for r in d.rows if not r.added}
    for need in b.needs.values():
        unit = need.unit
        at = f"{b.by_node[unit].tag}({b.book.unit(unit).label})"
        mine = [q for q in reqs.get(b.book.unit(unit).label, []) if q.kind == need.kind and q.unit_of == need.unit_of]
        if unit not in changed:
            yield _bad("value", f"{at} 의 값을 고치지 않았다 — {need.why}")
        elif not mine:
            yield _bad("value", f"{at} 에서 기한을 읽을 수 없다 — 현행 글의 모양 그대로 값만 고친다")
        elif E.compare(need.direction, float(mine[0].value), need.unit_of, need.value, need.unit_of) == "short":
            yield _bad("value", f"{at} 의 값이 모자란다({E.amount(mine[0].value, need.unit_of)}) — {need.why}")
    for unit, words in b.wrong.items():
        if unit in b.by_node and _squeezed(words) in _squeezed(changed[unit].new if unit in changed else b.by_node[unit].text):
            yield _bad("untouched", f"{b.by_node[unit].tag} 의 글에 {b.cause}과 어긋나는 말이 그대로 있다: 「{_cut(words, 60)}」")
    for f in b.rest:
        if f.kind == "restricted" and not any(s in b.book.line(u) for u in changed for s in b.spots(f)):
            yield _bad("untouched", f"{b.at(f)} 의 글을 고치지 않았다 — 「다만 …」 으로 그 글에 예외를 적는다. 아래 목록에 넣으면 뜻이 거꾸로 된다")
        if f.kind == "basis" and not set(b.spots(f)) & set(changed):
            yield _bad("untouched", f"{b.at(f)} 의 글을 고치지 않았다 — 삭제된 조항에 기댄 글이다")
        if f.kind == "covered" and f.facts.get("at_once") and not (f.unit in changed and E._AT_ONCE.search(changed[f.unit].new)):
            yield _bad("timing", f"{b.at(f)} 의 이행 시기를 「{f.facts['at_once']}」 에 맞추지 않았다")
    for o, gone in thin(b, d):
        yield _bad("thin", f"{o['tag']} 의 조건 가운데 빠진 것이 있다: 「{'」, 「'.join(gone)}」 — 누가, 무엇을, 어떤 기준으로 하는지를 줄이지 않는다")


def _terms_used(b: Brief, d: Draft) -> Iterable[dict]:
    """용어 — 회사의 용어가 있으면 그것으로, 하위 내규에만 있는 용어면 외부 규정의 것으로. 외부 용어의 이름으로 뜻을 정한 자리(「지분증권등(이하 "대상 증권"이라 한다)」)는 현행에 이미 있는 말이라 걸리지 않는다."""
    for t in b.terms:
        for r in d.rows:
            if t["same"] and t["theirs"] in r.new and t["theirs"] not in r.old:
                yield _bad("term", f"{_spot(b, r)} — 외부 규정의 말(「{t['theirs']}」)을 빼고 회사의 용어(「{t['own']}」)만 쓴다. 괄호로 함께 적지도 않는다")
            if not t["same"] and t["own"] in r.new and t["own"] not in r.old:
                yield _bad("term", f"{_spot(b, r)} — 이 내규에 정의가 없는 말이다(「{t['own']}」). 외부 규정의 용어(「{t['theirs']}」)로 적고 그 뜻을 함께 적는다")


def _invented(d: Draft, given: str) -> Iterable[dict]:
    """재료에 없는 숫자와 번호."""
    pool, flat = {_flat(m.group()) for m in _AMOUNT.finditer(given)}, _flat(given + " ".join(f"{r.label} {r.new}" for r in d.rows))
    for where, text in [(f"{r.label} 의", r.new) for r in d.rows] + [("확인할 사항의", x["text"]) for x in d.check]:
        for m in _AMOUNT.finditer(text):
            if _flat(m.group()) not in pool:
                yield _bad("number", f"{where} 숫자가 어디에도 적혀 있지 않은 것이다: 「{m.group()}」")
    for x in d.check:
        for m in _PIECE.finditer(x["text"]):
            if _flat(m.group()) not in flat:
                yield _bad("cite", f"확인할 사항에 적어 준 적이 없는 조항이 있다: {m.group()}")


def lost(old: str, new: str) -> list[tuple[str, list[str]]]:
    """현행 문장 가운데 개정안에서 많이 사라진 것 → (문장, 사라진 말들). 숫자는 값이 달라도 남은 것으로 본다(값을 고치는 것이 일이다)."""
    a, b = plain(old), plain(new)
    ta, _, ops = _opcodes(a, b)
    gone = [(ta[i1][1], ta[i2 - 1][2]) for op, i1, i2, _, _ in ops if op in ("delete", "replace") and i2 > i1]
    out = []
    for s in sentences(a):
        cut = [(max(x, s.start), min(y, s.end)) for x, y in gone if x < s.end and y > s.start]
        size = len(a[s.start:s.end].replace(" ", ""))
        if size and 1 - sum(len(a[x:y].replace(" ", "")) for x, y in cut) / size < KEPT:
            out.append((a[s.start:s.end].strip(), [w for x, y in cut if len(w := a[x:y].strip()) >= 2]))
    return out


_ENDING = re.compile(r"(?:하여야|되어야|하도록|하거나|되거나|하면서|하여|하고|하며|하는|한다|된다|되는|되어|하기|거나|으로서|로서|으로써|로써|으로|에서|에게|까지|부터|는다|이나"
                     r"|한|할|함|된|될|됨|기|고|며|는|을|를|이|가|은|와|과|의|에|도|로|만|나|다)$")
_COMMON = {"경우", "사항", "관하", "대하", "대한", "관한", "따라", "따른", "여부", "다음", "각호", "해당", "해당되", "해당하", "위한", "위하", "이하", "포함", "있다", "없다", "있는", "없는", "대해", "대해서", "날", "때"}


def _words(text: str) -> dict[str, str]:
    """글의 뜻이 든 낱말 — {줄기: 글에 적힌 모양}. 조사와 어미를 뗀다(한 글자가 남아도 된다 — 「싣는」 → 「싣」)."""
    out: dict[str, str] = {}
    for w in re.findall(r"[가-힣]{2,}", plain(text)):
        stem = w
        while (m := _ENDING.search(stem)) and len(stem) > len(m.group()):
            stem = stem[:m.start()]
        if stem not in _COMMON and w not in _COMMON and (len(stem) >= 2 or len(w) <= 3):
            out.setdefault(stem, w)
    return out


def _squeezed(text: str) -> str:
    return re.sub(r"[^가-힣A-Za-z0-9]", "", plain(text))


def reworded(old: str, new: str, allowed: str = "") -> list[str]:
    """현행 글에는 있는데 개정안 어디에도 없는 낱말 — 뜻이 같은 다른 말로 바꿔 쓴 자국. allowed = 바꾸는 것이 일인 말(「3영업일 이내」).

    어미를 떼면 한 글자가 남는 말(「정하여」 → 「정」)은 낱말의 처음에서만 찾는다 — 「제정·운영하며」 의 「정」 에 맞으면 바뀐 것을 놓친다.
    """
    body, free, text = _squeezed(new), _squeezed(allowed), plain(new)
    here = lambda stem: stem in body if len(stem) > 1 else re.search(rf"(?<![가-힣]){stem}", text)      # noqa: E731
    return [w for stem, w in _words(old).items() if not here(stem) and stem not in free]


_MUST = re.compile(r"[가-힣]야\s?(?:만\s)?(?:한다|하며|하고|하되|할|하는)|(?:아니|안)\s?(?:된다|되며|되고|될)|수 없(?:다|으며|고)|못한다")


def softened(old: str, new: str) -> str:
    """현행의 의무 표현(「하여야 한다」, 「아니 된다」)이 줄었으면 그 말 — 고칠 까닭이 없는데 「하여야 한다」 가 「한다」 로 바뀌는 일이 있다."""
    was = [m.group() for m in _MUST.finditer(plain(old))]
    return was[0] if len(was) > len(_MUST.findall(plain(new))) else ""


def moved_cue(old: str, new: str) -> str:
    """「이 경우 …」 의 앞 문장이 다른 문장으로 바뀌었으면 그 문장 — 사이에 문장을 끼우면 「이 경우」 가 끼운 문장을 가리키게 된다. 앞 문장에 말을 더한 것은 괜찮다."""
    a, b = ([t[s.start:s.end].strip() for s in sentences(t)] for t in (plain(old), plain(new)))
    for i, s in enumerate(b):
        if i and s.startswith("이 경우") and s in a and (j := a.index(s)):
            same = sum(m.size for m in difflib.SequenceMatcher(None, a[j - 1], b[i - 1], autojunk=False).get_matching_blocks())
            if same < 0.7 * len(a[j - 1]):
                return s
    return ""


def cut_into(old: str, new: str) -> list[str]:
    """단서를 더하는 일인데 그대로 있지 않은 현행 문장(단서는 빼고 본다 — 이어 쓸 수 있다)."""
    body, text = _squeezed(new), plain(old)
    return [s for x in sentences(text) if (s := text[x.start:x.end].strip()) and not s.startswith("다만") and _squeezed(s) not in body]


def thin(b: Brief, d: Draft) -> list[tuple[dict, list[str]]]:
    """새 의무의 조건을 줄여 적은 것 → (외부 조항, 빠진 말). 외부 조항에서 이어진 말이 통째로 빠졌거나(「…의 목적을 가지고」) 낱말이 열에 셋 넘게 빠졌으면 줄인 것이다."""
    body = _squeezed(" ".join([ln.text for ln in b.lines] + [r.new for r in d.rows]))
    body += "".join(_squeezed(t["theirs"]) for t in b.terms if _squeezed(t["own"]) in body)
    out = []
    for o in _duties(b):
        words = [(k, w) for k, w in _words(o["new"]).items() if len(k) >= 2]
        here = [k in body for k, _ in words]
        gone = [w for (_, w), ok in zip(words, here, strict=True) if not ok]
        if any(not x and not y for x, y in zip(here, here[1:], strict=False)) or len(gone) > 3 and len(gone) > 0.3 * len(words):
            out.append((o, gone))
    return out


def _has_subject(text: str) -> bool:
    """「…은 · 는 · 이 · 가」 로 끝나는 말이 있는가 — 꾸밈말의 어미와 부사는 뺀다."""
    return any(len(w) >= 2 and w[-1] in "은는이가" and not _NOT_SUBJECT.search(w) for w in text.split())


def _is_sentence(text: str) -> bool:
    return re.search(r"다\.?$", re.sub(r"\s*\([^()]*\)\s*(?=\.?$)", "", plain(text))) is not None


def _new_units(b: Brief) -> set[str]:
    return {b.changes[c].unit for f in b.rest if f.kind in ("gap", "restricted", "supplemented") for c in f.changes if b.changes[c].type == "Added"}


def _flat(s: str) -> str:
    return re.sub(r"[\s,]+", "", s)


# ── 새 의무의 요소 ───────────────────────────────────────────────────────────
def _duties(b: Brief) -> list[dict]:
    """개정안에 다 들어갔는지 볼 외부 조항 — 공백은 그 조항, 상위 조의 의무는 새 항과 바로 아래 호까지(세부는 하위 내규의 일이다)."""
    out = []
    for f in b.rest:
        units = [b.changes[c].unit for c in f.changes]
        if f.kind == "gap" or f.kind == "restricted" and b.unmet:
            out += units
        elif f.kind == "duty":
            root = min(len(b.book.line(u)) for u in units)
            out += [u for u in units if len(b.book.line(u)) <= root + 1]
    heads = {b.book.unit(o["node"]).parent for o in b.outer if o["node"] in out}          # 「다음 각 호의 사항이 포함되어야 한다」 — 목록의 머리는 일이 아니다
    return [o for o in b.outer if o["node"] in out and o["node"] not in heads]


_ASKED = re.compile(r"^제\s?\d[\d\-조항호목의가-하]*(?:에서|이|가)?\s*(?:요구하는|요구하고 있는|정한|정하는|시키는),?\s*")      # 요소의 이름 앞에 붙여 온 외부 조항의 번호


def clash_prompt(b: Brief) -> str:
    if b.only_exception():
        body = "\n".join(f"{ln.unit.label}: {ln.text}" for ln in b.lines if ln.star or b.whole)
        return f"{W.EXCEPTION}\n\n[내규] 「{b.doc.title}」 {b.book.unit(b.item.node).title}\n{body}\n\n[새 예외]\n" + "\n".join(_outer_text(o) for o in b.outer)
    if b.linked:
        body = "\n".join(f"[{ln.tag}] {ln.unit.label}: {ln.text}" for ln in b.lines)
        return f"{W.CLASH_LINKED}\n\n[내규] 「{b.doc.title}」 {b.book.unit(b.item.node).title}\n{body}\n\n[고치는 조항]\n" + "\n".join(_outer_text(o) for o in b.outer)
    body = "\n".join(f"{ln.unit.label}: {ln.text}" for ln in b.lines if ln.star or b.whole)
    return f"{W.CLASH}\n\n[내규] 「{b.doc.title}」\n{body}\n\n[외부 조항]\n" + "\n".join(_outer_text(o) for o in b.outer)


def parts_prompt(b: Brief, d: Draft) -> str:
    mine = {r.unit: r.new for r in merged(b, d) if not r.added}
    body = [f"{ln.unit.label}: {plain(mine.get(ln.unit.node, ln.text))}" for ln in b.lines] + [f"{r.label}(신설): {plain(r.new)}" for r in d.rows if r.added]
    terms = "\n".join(t["text"] for t in b.terms)
    return "\n\n".join([W.DUTY_PARTS, "[새 의무]\n" + "\n".join(_outer_text(o) for o in _duties(b)), f"[내규] 「{b.doc.title}」\n" + "\n".join(body), *([f"[용어]\n{terms}"] if terms else [])])


def read_parts(b: Brief, d: Draft, raw: str) -> None:
    """요소마다 그것을 정한 구절 — 구절이 내규의 글에 없으면 정하지 않은 것이다. new = 현행에는 없던 구절(이번에 채운 것)."""
    data = extract_json_from_response(raw)
    now = {ln.unit.label: ln.text for ln in b.lines}
    texts = now | {r.label: r.new for r in merged(b, d)}
    for p in data.get("parts") or []:
        what = _ASKED.sub("", str(p.get("what") or "").strip())
        quote = re.sub(r"^[^:：「]{1,24}[:：]\s*", "", str(p.get("quote") or "").strip()).strip("….\u00b7 ")      # 앞에 붙여 온 번호와 줄임표를 뗀다
        if not what:
            continue
        at = next((label for label, t in texts.items() if quote and has_quote(t, quote)), "")
        words, body = _words(what), _squeezed(now.get(at, ""))
        d.parts.append({"what": what, "quote": quote if at else "", "label": at, "new": bool(at) and sum(k in body for k in words) < 0.6 * len(words)})
        if not at:
            d.issues.append(_bad("part", f"새 의무 가운데 빠진 것이 있다 — 「{what}」"))


# ── 쓰기 ─────────────────────────────────────────────────────────────────────
class Writer:
    def __init__(self, result: E.Result, answers: E.Answers, book: Book, docs: list[XDoc], ask: Ask | None, on_step: Callable[[str, str], None] | None = None,
                 prior: Advices | None = None):
        self.result, self.answers, self.book, self.ask = result, answers, book, ask
        self.desk = Desk(docs, book)
        self.items = {i.node: i for i in result.items}
        self.on_step = on_step or (lambda node, state: None)           # (조, 어디까지 했나)
        self.out = Advices()
        self.values: dict[str, float] = {}                             # 개정안이 바꾼 내규 요건의 값
        self._read: dict[tuple[str, str], str | None] = {}             # (현행, 개정안) → 깨진 곳(없으면 빈칸, 묻지 못했으면 None)
        self._compared: set[str] = set()                               # 상위 내규의 개정안과 견줘 본 연동 확인 조항
        self.out.ripples, self.out.linked = (list(prior.ripples), dict(prior.linked)) if prior else ([], {})
        for node, a in (prior.by_node if prior else {}).items():
            self.out.by_node[node] = a
            self._values(book.unit(node).doc, a.rows)

    # ── 차례 ──
    async def run(self, nodes: Iterable[str] | None = None) -> Advices:
        t0 = time.time()
        wanted = [i.node for i in self.result.items if i.action in E.TO_DO] if nodes is None else list(nodes)
        on = order(self.result, self.book, wanted)
        tasks: dict[str, asyncio.Task] = {}

        async def one(n: str) -> None:
            for m in on[n]:
                await tasks[m]
            await self._safely(n, lambda: Brief(self.items[n], self.result, self.book, self.desk, self.out.by_node, self.values))

        async with asyncio.TaskGroup() as group:
            for n in on:
                tasks[n] = group.create_task(one(n))
        while more := self._ripple() or self._linked():
            async with asyncio.TaskGroup() as group:
                for b in more:
                    group.create_task(self._safely(b.item.node, lambda b=b: b, ripple=True))
        self.out.by_node = {n: self.out.by_node[n] for n in dict.fromkeys([*(n for n in wanted if n in on), *self.out.by_node])}      # 끝난 차례가 아니라 정비 목록의 차례로
        self.out.elapsed_ms = int((time.time() - t0) * 1000)
        return self.out

    async def _safely(self, node: str, brief: Callable[[], Brief], *, ripple: bool = False) -> None:
        """조 하나를 쓴다. 한 조에서 오류가 나도 나머지는 마저 쓰고, 그 조에는 쓰지 못했다고 적는다."""
        try:
            await self._write(brief(), ripple=ripple)
        except Exception as e:
            logger.exception("[di] 개정 검토 의견을 쓰다가 멈췄다(%s)", node)
            self.out.by_node[node] = Advice(node, failed=f"처리 중 오류({type(e).__name__})", ripple=ripple)
            self.on_step(node, "완료")

    async def _write(self, b: Brief, *, ripple: bool = False) -> None:
        t0, best, past, rounds, failed = time.time(), None, [], 0, ""      # past = 고른 답이 걸렸던 것
        if b.rest and self.ask is not None:
            if b.to_look() and not await self._look(b) and b.linked:
                self.out.linked.pop(b.item.node)                       # 견줘 보지 못했다 — 「연동 확인」 으로 남긴다
                self.on_step(b.item.node, "완료")
                return
            while not b.as_is and rounds < ROUNDS and (best is None or best.issues):
                self.on_step(b.item.node, f"개정안 작성({rounds + 1}차)")
                rounds += 1
                got: list[Draft] = []
                for raw in await self.ask([_again(b, best) if best else b.prompt()] * SAMPLES, "medium"):
                    if isinstance(raw, Exception):
                        failed = str(raw).splitlines()[0][:200] if str(raw) else type(raw).__name__
                        logger.warning("[di] 개정 검토 의견을 받지 못했다(%s): %s", b.item.node, failed)
                        continue
                    d = read(b, raw)
                    d.issues += check(b, d) if not d.issues else []
                    d.strange = len(strange_words(b, d))
                    got.append(d)
                if not got:
                    break
                await self._proof(b, got)
                d = pick(got)
                if d.rows and _duties(b):
                    await self._parts(b, d)
                past += d.issues
                if best is None or len(d.issues) < len(best.issues):
                    best = d
        a = self._done(b, best, rounds, failed, ripple, int((time.time() - t0) * 1000))
        a.issues, past = ([_bad(x["code"], _named(b, x["text"])) for x in xs] for xs in (a.issues, past))      # LLM 에게 돌려준 말에는 N1 · E2 같은 번호가 있다
        left = {x["text"] for x in a.issues}
        a.fixed = [x for x in {x["text"]: x for x in past}.values() if x["text"] not in left]
        self.on_step(b.item.node, "완료")

    async def _look(self, b: Brief) -> bool:
        """근거가 된 조항이 바뀌었을 뿐인 조 — 그대로 두면 어긋나는지. 답을 하나도 받지 못했으면 False(그 조는 쓰게 한다)."""
        self.on_step(b.item.node, "상위 내규 개정안 대조" if b.linked else "개정 필요 여부 검토")
        got = []
        for raw in await self.ask([clash_prompt(b)] * LOOKS, "medium"):
            data = {} if isinstance(raw, Exception) else extract_json_from_response(raw)
            if b.only_exception():
                data = {**data, "clash": data.get("applies")}
            if isinstance(data.get("clash"), bool):
                got.append(data if not data["clash"] or b.about_change(data) else {**data, "clash": False, "why": "이번 개정으로 달라지지 않은 기준의 차이다."})
        if not got:
            logger.warning("[di] 고칠 것이 있는지 묻지 못했다(%s)", b.item.node)
            return False
        b.as_is = sum(x["clash"] for x in got) * 2 <= len(got)
        side = [x for x in got if x["clash"] != b.as_is]
        b.looked = _named(b, _typical([str(x.get("why") or "").strip() for x in side]))
        if not b.as_is and not b.only_exception():                     # 예외는 할 일이 정해져 있다 — 단서로 적는다
            said = [str(p.get("words") or "") for x in side for p in x.get("spots") or [] if isinstance(p, dict)] if b.linked else [str(x.get("words") or "") for x in side]
            words = Counter(re.sub(r"^[^:：「]{1,24}[:：]\s*", "", w.strip()).strip("\"'“”.… ") for w in said)
            b.clash(sorted(words, key=lambda w: (-words[w], len(w))))
        return True

    async def _proof(self, b: Brief, drafts: list[Draft]) -> None:
        """고치면서 깨진 문장이 있는지 — 같은 글은 한 번만 묻는다. 목록의 항목(「…는지 여부」)은 문장이 아니라 묻지 않는다. 현행이나 외부 조항에 있는 말 그대로를 짚은 것은 버린다."""
        given = [_squeezed(o["new"]) for o in b.outer]
        pairs = list(dict.fromkeys((r.old, r.new) for d in drafts for r in d.rows if _is_sentence(r.new) and self._read.get((r.old, r.new)) is None))
        raws = await self.ask([f"{W.PROOF}\n\n[현행] {old or '(새로 더하는 항목이다)'}\n\n[개정안] {new}" for old, new in pairs], "low") if pairs else []
        for pair, raw in zip(pairs, raws, strict=True):
            data = {"parse_error": True} if isinstance(raw, Exception) else extract_json_from_response(raw)
            if "parse_error" in data:
                logger.warning("[di] 개정안의 문장을 확인하지 못했다(%s): %s", b.item.node, str(raw).splitlines()[0][:200] if str(raw) else "빈 답")
                self._read[pair] = None
                continue
            hits = [x for x in data.get("broken") or [] if isinstance(x, dict) and has_quote(pair[1], q := str(x.get("quote") or "")) and not any(_squeezed(q) in t for t in (_squeezed(pair[0]), *given))]
            self._read[pair] = "; ".join(f"「{_cut(str(x['quote']), 50)}」 — {str(x.get('why') or '').strip()}" for x in hits)
        for d in drafts:
            for r in d.rows:
                if text := self._read.get((r.old, r.new), ""):
                    d.issues.append(_bad("broken", f"{_spot(b, r)} 의 문장이 깨졌다: {text}"))

    async def _parts(self, b: Brief, d: Draft) -> None:
        raw = (await self.ask([parts_prompt(b, d)], "low"))[0]
        if isinstance(raw, Exception):
            logger.warning("[di] 새 의무의 요소를 확인하지 못했다(%s): %s", b.item.node, str(raw).splitlines()[0][:200] if str(raw) else "빈 답")
            d.issues.append(_bad("unchecked", "새 의무의 요소가 다 들어갔는지 확인하지 못했다"))
        else:
            read_parts(b, d, raw)

    def _done(self, b: Brief, d: Draft | None, rounds: int, failed: str, ripple: bool, ms: int) -> Advice:
        rows = merged(b, d)
        kinds = {r.by for r in rows}
        a = Advice(b.item.node, by="both" if len(kinds) > 1 else next(iter(kinds), "llm" if b.rest else "rule"), rows=rows, rounds=rounds, ripple=ripple, elapsed_ms=ms)
        as_is = b.as_is or d is not None and not d.rows and not b.clashes      # 어긋난다고 봤는데 고친 글이 없으면 유지가 아니다 — 걸린 것(empty)을 그대로 보인다
        a.head = self._head(b, d, rows, as_is)
        a.reasons = b.reasons
        a.check = (d.check if d else []) + ([{"text": ("상위 내규를 개정안대로 고쳐도" if b.linked else "근거 조항이 개정되었으나") + " 현행 유지 가능으로 판단." + (f" {b.looked}" if b.looked else ""), "by": "llm"}] if as_is else []) + self._notes(b, rows)
        a.parts, a.issues = (d.parts, d.issues) if d else ([], [])
        if b.rest and d is None and not b.as_is:
            a.failed = failed or "LLM 미호출"
        a.sources = {u: {"name": self.book.name(u, new=True), "text": self._now(u)} for r in a.reasons for u in r["units"]}
        a.sources |= {o["node"]: {"name": f"{self.book.name(o['node'])} 개정안", "text": o["new"]} for o in b.outer} if b.linked else {}
        self.out.by_node[a.node] = a
        self._values(b.doc.code, rows)
        return a

    def _now(self, unit: str) -> str:
        """근거로 보일 조항의 글 — 이번에 바뀐 조항이면 개정된 글, 삭제된 조항이면 없어진 글."""
        text = next((t for c in self.result.changes if c.unit == unit and (t := self.book.changes.get(c.key)) and (t.new_text or t.old_text)), None)
        return plain(text.new_text or text.old_text) if text else plain(self.book.unit(unit).text)

    @staticmethod
    def _head(b: Brief, d: Draft | None, rows: list[Row], as_is: bool) -> str:
        """무엇을 어떻게 고치나 한 줄 — 규칙이 아는 것은 규칙이 적고, LLM 이 쓴 것에는 LLM 이 적은 제목을 앞에 둔다."""
        ruled = "; ".join(dict.fromkeys(h for _, h in sorted(b.heads)))
        if rows and all(r.gone for r in rows):
            return f"{'상위 내규의 개정' if b.linked else '근거 조항 삭제'}에 따른 조항 삭제"
        if as_is:
            return ruled or f"개정 불필요 — {'상위 내규의 개정안과 대조' if b.linked else '근거 조항의 개정 내용 확인'}"
        if d and b.rest and all(f.kind == "covered" for f in b.rest):
            return f"이행 시기 조정 — {b.rest[0].facts['mine_text']} → {b.rest[0].facts['at_once']}"
        return "; ".join(x for x in (d.head if d else "", ruled) if x)

    def _values(self, code: str, rows: list[Row]) -> None:
        """고친 글에서 요건의 새 값을 읽어 둔다 — 그것을 따르는 하위 내규와 `ripple` 이 쓴다."""
        _, reqs = self.desk.trial(code, rows)
        for r in rows:
            mine = sorted((q for q in self.book.reqs.values() if q.unit == r.unit and q.value is not None and not r.added), key=lambda q: q.node)
            left = list(reqs.get(r.label, []))
            for q in mine:
                got = next((x for x in left if x.kind == q.kind and x.unit_of == q.unit_of), None)
                if got is not None:
                    left.remove(got)
                    if float(got.value) != q.value:
                        self.values[q.node] = float(got.value)

    def _leaning_on(self, unit: str) -> list[str]:
        """그 조항이나 그 아래 항목을 인용한 내규의 다른 조항."""
        inside = lambda u: unit in self.book.line(u)      # noqa: E731
        return sorted({a for a, _, b in self.book.links if b in self.book.units and inside(b) and a in self.book.units and not inside(a) and (d := self.book.doc_of(a)) and d.internal},
                      key=lambda u: (self.book.unit(u).doc, self.book.unit(u).seq))

    def _notes(self, b: Brief, rows: list[Row]) -> list[dict]:
        """코드가 덧붙이는 확인할 사항."""
        out = [{"text": t, "by": "rule"} for t in b.notes]
        for r in rows:
            if r.gone and (who := self._leaning_on(r.unit)):
                out.append({"text": f"삭제 대상 조항({r.label})을 인용한 내규의 연동 개정 필요 — {', '.join(self.book.name(u) for u in who)}.", "by": "rule"})
        for f in b.todo:
            if f.ai and f.kind in ("value", "term", "covered"):
                out.append({"text": f"내용으로 판단한 관계에 근거한 판정 — {self.book.name(f.unit)}, {self.book.name(f.target, new=True)}. 두 조항의 규율 대상 동일 여부 확인 필요.",
                            "by": "rule"})
        for f in b.todo:
            if f.kind == "value" and f not in b.rest:
                out.append({"text": "수치를 직접 기재하는 대신 상위 조항을 인용하면 이후 개정 시 연동 개정 불필요.", "by": "rule"})
                break
        return out

    # ── 개정안대로 고친 뒤 ──
    def _ripple(self) -> list[Brief]:
        """개정안의 값으로 내규끼리 다시 비교한다 — 새로 어긋나는 조 가운데 아직 손대지 않은 것의 재료."""
        out = []
        for lower, upper, _ in self._mismatched():
            top = self.book.line(self.book.reqs[lower].unit)[-1]
            if any(r["lower"] == lower and r["upper"] == upper for r in self.out.ripples):
                continue
            low, up = self.book.reqs[lower], self.book.reqs[upper]
            self.out.ripples.append({"lower": lower, "lower_unit": low.unit, "mine": self.values.get(lower, low.value), "upper": upper, "upper_unit": up.unit,
                                     "theirs": self.values.get(upper, up.value), "unit_of": low.unit_of, "node": top, "handled": top not in self.out.by_node})
            if top in self.out.by_node:                                 # 이미 고친 조가 아직 어긋난다 — 되풀이하지 않고 알린다
                self.out.by_node[top].issues.append(_bad("mismatch", f"{self.book.name(low.unit)} — 상위 내규 개정안({self.book.name(up.unit)})의 기준에 미달"))
                continue
            item = self.items.get(top) or E.Item(top, E.FOLLOW, [])
            base = next((f for f in item.findings if f.kind == "value" and f.unit == low.unit), None)
            f = E.Finding(low.unit, E.REVISE, "value", list(base.changes) if base else [], up.unit, 1, ai=self.book.req_links[(lower, upper)].layer == "LLM", upstream=up.unit,
                          path=[E.Step("fulfills", up.unit)], facts={"requirement": lower, "of": upper, "mine": f"{low.value:.15g}", "unit": low.unit_of, "was": f"{up.value:.15g}",
                                                                    "theirs": f"{self.values.get(upper, up.value):.15g}", "their_unit": up.unit_of, "direction": low.direction, "verdict": "short"})
            out.append(Brief(item, self.result, self.book, self.desk, self.out.by_node, self.values, [f]))
        return out

    def _linked(self) -> list[Brief]:
        """고치게 된 조에 바로 기대는 연동 확인 조항 — 그 개정안과 견줘 본다. 상위 내규부터 한 단계씩: 지침을 고치게 되면 그것에 기대는 매뉴얼도 이어서 본다."""
        found: list[tuple[E.Item, list[E.Finding]]] = []
        for i in self.result.items if self.ask is not None else ():
            if i.action != E.FOLLOW or i.node in self.out.by_node or i.node in self._compared:
                continue
            by_unit: dict[str, list[E.Finding]] = defaultdict(list)
            for f in (g for one in i.findings for g in (one, *one.also)):       # 같은 까닭으로 묶인 항과 호도 — 정의를 바로 가리킨 것이 묶인 쪽에 있을 수 있다
                if f.action == E.FOLLOW and f.path and (self._changed(f.path[0].to) or self._redefined([f.path[0].to])):
                    by_unit[f.unit].append(f)
            if by_unit:
                found.append((i, [self._link(u, fs) for u, fs in by_unit.items()]))
        level = lambda i: E._LEVEL.get(d.kind, 9) if (d := self.book.doc_of(i.node)) else 9      # noqa: E731
        first, out = min((level(i) for i, _ in found), default=0), []
        for i, fs in found:
            if level(i) == first:
                self._compared.add(i.node)
                self.out.linked[i.node] = list(dict.fromkeys(n for f in fs for n in f.facts["tops"]))
                out.append(Brief(i, self.result, self.book, self.desk, self.out.by_node, self.values, fs))
        return out

    def _changed(self, unit: str) -> list[Row]:
        """그 조항이나 그 윗단위 · 아랫단위에서 개정안이 고친 줄 — 다른 항만 고쳤으면 기댄 것은 그대로다."""
        a = self.out.by_node.get(self.book.line(unit)[-1])
        return [r for r in a.rows if r.unit in self.book.line(unit) or unit in self.book.line(r.unit)] if a else []

    def _redefined(self, leans: list[str], *own: str) -> list[str]:
        """그 조항들이 쓰는 용어 가운데 개정안이 뜻을 고친 내규의 정의 — 「상장주식」 의 정의를 고치면 그 말을 쓰는 사전승인 조는 그대로여도, 그 조의 절차를 풀어 적은 매뉴얼은 견줘 봐야 한다."""
        used = {e.dst for e in self.answers.edges if e.rel == "dependsOnDefinition" and any(e.src in (*own, *self.book.line(u)) or u in self.book.line(e.src) for u in leans)}
        return [u for u in sorted(used) if (d := self.book.doc_of(u)) and d.internal and self._changed(u)]

    def _link(self, unit: str, findings: list[E.Finding]) -> E.Finding:
        direct = list(dict.fromkeys(f.path[0].to for f in findings))
        words = self._redefined(direct, unit)
        leans = list(dict.fromkeys([*(u for u in direct if self._changed(u)), *words]))
        way = next((f.path[0] for f in findings if f.path[0].to == leans[0]), None)
        path = [way] if way else [findings[0].path[0], E.Step("dependsOnDefinition", leans[0])]                # 기댄 조항은 그대로이고 그 조항이 쓰는 용어의 뜻만 고쳤다
        return E.Finding(unit, E.REVISE, "linked", list(dict.fromkeys(c for f in findings for c in f.changes)), leans[0], len(path), ai=any(f.path[0].ai for f in findings), upstream=leans[0], path=path,
                         facts={"tops": list(dict.fromkeys(self.book.line(u)[-1] for u in leans)), "rows": list(dict.fromkeys(r.unit for u in leans for r in self._changed(u)))})

    def _mismatched(self) -> list[tuple[str, str, str]]:
        out = []
        for ir, iv, iu, er, ev, eu, way, _, at in self.answers.rows.get("value_check", []):
            d = self.book.doc_of(at)
            if d is None or not d.internal or ir not in self.book.reqs or er not in self.book.reqs or not {ir, er} & set(self.values):
                continue
            was = E.compare(way.lstrip(":"), float(iv), iu.lstrip(":"), float(ev), eu.lstrip(":"))
            now = E.compare(way.lstrip(":"), self.values.get(ir, float(iv)), iu.lstrip(":"), self.values.get(er, float(ev)), eu.lstrip(":"))
            if now in ("short", "stale") and was not in ("short", "stale"):
                out.append((ir, er, now))
        return out


def _again(b: Brief, d: Draft) -> str:
    return "\n\n".join([b.prompt(), W.ADVICE_AGAIN, f"[앞의 답]\n{_compact(d)}", "[고칠 것]\n" + "\n".join(f"- {x['text']}" for x in d.issues)])


def _compact(d: Draft) -> str:
    data = extract_json_from_response(d.raw)
    return d.raw[:4000] if "parse_error" in data else json.dumps(data, ensure_ascii=False)


async def write(result: E.Result, answers: E.Answers, book: Book, docs: list[XDoc], ask: Ask | None, *, nodes: Iterable[str] | None = None,
                on_step: Callable[[str, str], None] | None = None, prior: Advices | None = None) -> Advices:
    """정비할 조마다의 개정 검토 의견. ask 가 None 이면 규칙이 고칠 수 있는 것만 쓴다. nodes = 쓸 조(없으면 개정 필요 · 신설 필요 · 개정 검토 전부),
    prior = 앞서 써 둔 의견(한 조만 다시 쓸 때 상위 내규의 개정안과 값을 여기서 읽는다)."""
    return await Writer(result, answers, book, docs, ask, on_step, prior).run(nodes)


def kinds_of(advice: Advice) -> str:
    """누가 썼나 — 화면의 꼬리표."""
    if not advice.rows and not advice.failed:
        return "LLM 검토"
    return {"rule": "규칙 기반", "llm": "LLM 초안", "both": "규칙 + LLM"}[advice.by]

