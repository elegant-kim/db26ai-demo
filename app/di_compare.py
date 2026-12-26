"""문서 변경 영향도 분석 — 같은 질문을 세 방식으로 푼다: Select AI, AI Vector Search, RDF Graph 추론. 설계 `docs/design/10` 10절 · 11.2.

답의 단위는 **개정된 외부 조항 하나**(`Card`)다 — 내규의 조마다 개정 대상인가 연동 확인인가, 사유, 개정 내용(`Answer`).
벡터와 온톨로지 방식은 질문이 어느 개정 조항에 관한 것인지를 `di_ask` 가 먼저 가린 뒤 그 조항마다 돈다. Select AI 방식은 질문 원문 하나로 묻는다.

  nlp        Select AI           질문 원문을 Select AI 프로필에 주면 DB 가 등록된 테이블, 주석, 업무 용어(Semantic Context)를 붙여 SQL 을 만들고(`di_nlsql` · `di_select_ai`),
                           앱이 그것을 실행해 찾은 조항의 글을 LLM 이 읽고 판정한다. 개정 대상을 인용하는 조항은 SQL 을 한 번 더 만들어 찾는다
  vector     AI Vector Search    개정된 글을 내규의 말투로 재작성해 찾고(AI Vector Search, 조항 단위 청크), 찾은 조항의 글을 LLM 이 읽고 판정한다. 개정 대상마다 그 글로
                           한 번 더 찾아 연동 확인을 고른다
  ontology   RDF Graph 추론      RDF 그래프의 관계와 추론으로 답한다(`di_impact` 의 결과를 그 조항의 것만). LLM 을 부르지 않는다. 벡터 검색이 고른 것 가운데 그래프에
                           관계가 없는 조항은 **따로** 「검토 후보」 로 붙인다 — 확정한 답과 섞지 않는다

방식마다 **과정**을 남긴다(`Answer.steps`) — 단계의 이름과 시간, 실행한 문장(SQL · SPARQL)과 리턴 결과, 처리 방식. 화면이 그대로 보인다.
앞의 두 방식은 재 본 것 가운데 가장 나은 구성이다(설계 10.6). 지는 쪽을 약하게 만들어 놓고 비교하지 않는다.
"""
from __future__ import annotations

import logging
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Protocol

from app import di_advice as V
from app import di_impact as E
from app import di_nlsql as N
from app import di_prompts as P
from app import di_report as W
from app.config import settings
from app.di_book import Book
from app.di_diff import plain
from app.di_llm import Ask, _items, salvage
from app.di_vector import CLAUSE_MAX, Hit, chunk_head, fuse, search_sql, tops_of

logger = logging.getLogger(__name__)

NLP, VECTOR, ONTOLOGY = "nlp", "vector", "ontology"
METHODS = {NLP: "Select AI", VECTOR: "AI Vector Search", ONTOLOGY: "RDF Graph 추론"}
FIX, CHECK = "fix", "check"
PICKS = {FIX: "개정 대상", CHECK: "연동 확인"}
QUESTION = "이번 개정으로 고치거나 확인해야 하는 내규 조항은 어디이고, 어떻게 고쳐야 하나?"      # 질문을 주지 않았을 때
SHOWN = 30                       # 벡터 검색이 찾은 것 가운데 LLM 에게 글을 보여 줄 조의 수 — 한 번에 묻는다. 나눠 물으면 더 찾지만 잘못 고르는 것이 네 배가 된다(설계 10.6)
REWRITES = 6                     # 재작성한 검색 질의의 최대 수 — 개정 사항마다 하나
NEXT_SHOWN = 15                  # 개정 대상 하나와 닮은 것 가운데 LLM 에게 보여 줄 조의 수
EFFORT = "medium"                # 판정하게 하는 질문의 추론 강도
CHUNK = 30                       # Select AI — 한 번에 판정하게 하는 조의 수. 적으면 잘못 고르는 것이 늘고, 많으면 빠뜨린다(12 · 30 · 60 을 쟀다 — 설계 10.6 의 ⑨)
TRIES = 3                        # 만들어진 SQL 을 실행하지 못했을 때 다시 만들어 보는 횟수까지
CUT = 200                        # 과정에 남길 본문의 길이

Find = Callable[[Sequence[str]], Awaitable[list[list[Hit]]]]           # 찾는 문장들 → 문장마다의 순위(`di_vector.search`)
Tell = Callable[[dict], None]                                          # 단계가 시작하고 끝날 때마다 부른다


class SqlTool(Protocol):
    """Select AI 방식이 쓰는 도구(`di_nlsql.NlSql`)."""

    async def context(self, question: str) -> dict: ...

    def call(self, question: str) -> str: ...

    async def make(self, question: str) -> str: ...

    def where(self, node: str) -> str: ...

    async def run(self, sql: str) -> N.Rows: ...


HOW = {                          # 처리 방식 — 단계마다의 기술 설명
    "context": "DB에 등록된 테이블, 주석, Annotation, 업무 용어(Semantic Context)를 조회. LLM 호출 없음",
    "make": "질문 원문만 전달. 프로필에 등록된 테이블 구조, 주석, 업무 용어는 DB가 프롬프트에 결합",
    "run": "생성된 SQL을 읽기 전용으로 실행",
    "pick_asked": f"질문, 개정 전후 내용, 조회된 조항의 전문을 {CHUNK}개 조씩 나눠 DBMS_CLOUD_AI.GENERATE(action => 'chat') 호출. 개정 대상과 연동 확인을 판정",
    "next_make": "개정 대상 조항을 인용하는 조항을 같은 프로필로 질의",
    "next_run": "생성된 SQL을 읽기 전용으로 실행",
    "next_pick": "개정 대상마다 DBMS_CLOUD_AI.GENERATE(action => 'chat') 호출. 함께 확인할 조항을 판정",
    "rewrite": "개정 조항과 요지로 DBMS_CLOUD_AI.GENERATE(action => 'chat') 호출. 내규의 문체로 쓴 검색 질의를 개정 사항마다 하나씩 생성",
    "search": "질의를 임베딩으로 변환해 청크와의 코사인 거리로 정렬. 질의별 순위는 RRF로 융합하고 조 단위로 집계",
    "pick_vector": "질문, 개정 조항과 요지, 유사도 상위 조항의 전문으로 DBMS_CLOUD_AI.GENERATE(action => 'chat') 호출. 개정 대상과 연동 확인을 판정",
    "next": "개정 대상 조항의 본문을 질의로 재검색해 유사 조항을 조회. 개정 대상마다 DBMS_CLOUD_AI.GENERATE(action => 'chat') 호출로 연동 확인을 판정",
}


@dataclass
class Card:
    """개정된 외부 조항 하나 — 세 방식에 똑같이 주는 재료."""
    node: str
    doc: str                                   # 문서 이름
    label: str
    title: str
    changes: list[str]                         # 이 조에 든 변경들의 이름
    rows: list[dict]                           # 바뀐 단위마다 {unit, types, old_label, new_label, old, new}
    lead: list[tuple[str, str]] = field(default_factory=list)       # 바뀌지 않은 앞머리 (번호, 글) — 바뀐 호만 보아서는 무엇에 관한 조항인지 모른다
    short: str = ""                            # 문서의 약칭
    gist: str = ""                             # 개정의 요지 — 업무, 개정 전후, 실무 장면. LLM 이 쓴다(`di_ask.gists`)

    @property
    def brief(self) -> str:
        """벡터 방식의 LLM 에게 주는 글 — 바뀐 글, 앞머리, 요지. 바뀐 글만 줄 때보다 벡터 방식이 나아졌다(F1 0.56 → 0.64, 설계 10.6). 질의 분석이 만든 요지를 함께 쓴다."""
        return self.full + (f"\n- {self.gist}" if self.gist else "")

    @property
    def full(self) -> str:
        """바뀐 글에 문서의 약칭과 앞머리를 붙인 것."""
        head, *rest = self.text.split("\n")
        named = head.replace(f"「{self.doc}」", f"「{self.doc}」(약칭 {self.short})", 1) if self.short and self.short != self.doc else head
        return "\n".join([named, *rest, *(f"- 유지 {label}\n  글: {text}" for label, text in self.lead)])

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
    similarity: float | None = None            # 벡터 검색의 유사도 — 바뀐 글과 가장 가까운 청크
    via: str = ""                              # 자연어 · 벡터 — 어느 개정 대상으로 한 번 더 찾아 고른 것인가
    path: list[dict] = field(default_factory=list)       # 온톨로지 — 바뀐 조항까지의 경로와 칸마다의 근거(`di_report.path`)


@dataclass
class Found:
    """쿼리가 가져온 내규의 조 하나 — LLM 이 고르지 않은 것까지."""
    node: str
    rank: int = 0                              # 벡터 — 유사도 순위. SQL 의 결과에는 순위가 없다(0)
    similarity: float | None = None
    rows: int = 0                              # 자연어 — 그 조에서 리턴된 행의 수
    terms: list[str] = field(default_factory=list)       # 자연어 — 그 조에 든 검색어
    given: bool = True                         # 글을 LLM 에게 보였다
    note: str = ""                             # 온톨로지 — 닿았지만 손대지 않는 조항의 조치와 까닭(유지 · 참고)


@dataclass
class Answer:
    method: str
    card: str
    picks: list[Pick] = field(default_factory=list)
    near: list[Pick] = field(default_factory=list)       # 온톨로지 — 그래프에는 관계가 없지만 벡터 방식이 고른 조항(검토 후보)
    found: list[Found] = field(default_factory=list)
    text: str = ""                                       # 질문에 대한 답
    calls: int = 0                                       # LLM 호출
    elapsed_ms: int = 0
    shared_ms: int = 0                                   # 온톨로지 — 그래프에 질의하고 분석한 시간. 개정 조항 전체를 한 번에 하므로 조항마다 더하지 않는다
    steps: list[dict] = field(default_factory=list)      # 단계마다 {key, label, ms, detail, how, gist?, query?, result?}
    error: str = ""

    @property
    def seen(self) -> list[str]:
        """LLM 에게 글을 보여 준 조."""
        return [f.node for f in self.found if f.given]


def load(data: dict) -> Answer:
    """`dataclasses.asdict` 로 남긴 것을 되돌린다."""
    return Answer(**{**data, "picks": [Pick(**p) for p in data["picks"]], "near": [Pick(**p) for p in data["near"]], "found": [Found(**f) for f in data.get("found", [])]})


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
        out.append(Card(top, d.title, u.new_label or u.label, u.title, [c.key for xs in units.values() for c in xs], rows, _lead(top, rows, book), d.short))
    return sorted(out, key=lambda c: (book.unit(c.node).doc, [int(n) for n in re.findall(r"\d+", c.label)], book.unit(c.node).seq))      # 새로 끼워 넣은 조(제5조의2)도 번호의 차례로


def _lead(top: str, rows: Sequence[dict], book: Book) -> list[tuple[str, str]]:
    """그 조의 앞머리 — 조의 본문(없으면 첫 항), 바뀐 단위의 윗단위, 바뀐 글이 번호만으로 가리킨 같은 조의 항. 바뀐 것에 이미 실린 단위는 뺀다."""
    said = {int(n) for r in rows for n in re.findall(r"(?<!조)제(\d+)항", r["new"])}
    up, shown, head = {n for r in rows for n in book.line(r["unit"])[1:]}, {r["unit"] for r in rows}, book.unit(top)
    inside = sorted((u for u in book.units.values() if u.parent == top), key=lambda u: u.seq)
    first = "" if head.text else next((u.node for u in inside if not u.added), "")
    number = lambda u: int(m[1]) if (m := re.search(r"제(\d+)항$", u.new_label or u.label)) else 0      # noqa: E731
    want = [head, *(u for u in inside if u.node in up or u.node == first or number(u) in said)]
    return [(u.new_label or u.label, plain(u.text)) for u in want if u.text and u.node not in shown]


class Names:
    """내규의 조를 LLM 에게 부르는 번호([A901] 꼴)와 이름. LLM 이 적은 id 와 글을 조항으로 되돌린다.

    번호는 세트의 어느 글에도 「제n조」 로 나오지 않는 큰 수에서 시작한다: A24 를 붙였더니 LLM 이 「제24조(광고물의 점검)」 로 옮겨 적었다(그 조는 제17조다, 2026-12-24 실측).
    번호 대신 이름을 적는 답도 온다 — 하나로 정해지면 그 조로 읽는다. 처음부터 이름만 쓰게 해도 고르는 것이 나아지지 않았다(같은 날, 같은 후보로 다섯 번씩)."""

    def __init__(self, book: Book):
        self.book, tops = book, tops_of(book)
        said = {int(n) for t in [u.text for u in book.units.values()] + [c.new_text or "" for c in book.changes.values()] for n in re.findall(r"제(\d{3,})조", t or "")}
        first = next(k for k in range(901, 100_000, 100) if not said & set(range(k, k + len(tops))))
        self.at = {u.node: k for k, u in enumerate(tops)}                      # 문서와 조항의 차례
        self.code = {n: f"A{first + k}" for n, k in self.at.items()}
        self.back = {int(c[1:]): n for n, c in self.code.items()}
        self.heads = {u.node: (_bare(chunk_head(book.docs[u.doc].title, u.label, u.title)), _bare(book.docs[u.doc].title), _bare(u.title)) for u in tops}
        self.parts = {_bare(book.name(x.node)): u.node for u in tops for x in book.body(u.node)}      # 항과 호의 이름 → 그 조

    def sort(self, nodes: Iterable[str]) -> list[str]:
        return sorted(nodes, key=self.at.__getitem__)

    def listed(self, nodes: Iterable[str]) -> str:
        """고를 목록 — 조마다 번호와 이름과 글 전부."""
        return "\n".join(f"[{self.code[n]}] {article(self.book, n)}" for n in nodes)

    def find(self, said) -> str | None:
        """LLM 이 적은 id → 조. 어느 조인지 하나로 정해지지 않으면 None."""
        text = str(said or "").translate(_PLAIN)
        if m := _CODE.search(text):
            return self.back.get(int(m[1] or m[2]))
        me = _bare(text)
        if len(me) < 4:
            return None
        if me in self.parts:
            return self.parts[me]
        for same in (lambda h, d, t: h == me, lambda h, d, t: h.startswith(me) or me.startswith(h), lambda h, d, t: t and d in me and t in me, lambda h, d, t: t and t in me):
            if got := [n for n, head in self.heads.items() if same(*head)]:
                return got[0] if len(got) == 1 else None
        return None

    def is_name(self, text: str) -> bool:
        """조항의 이름뿐인 글인가 — 사유 자리에 까닭 대신 조항 이름만 적은 답이 열에 하나쯤 온다."""
        me = _bare(text)
        return me in self.parts or any(me == head for head, _, _ in self.heads.values())

    def read(self, text, node: str = "") -> str:
        """LLM 이 적은 글을 사람이 읽을 글로 — 섞어 적은 번호(A917 · 제917조)는 조항의 이름으로. node 와 다른 문서의 조항이면(node 가 빈칸이면 언제나) 문서 이름까지.
        번호 옆에 이름을 또 적은 것(「A917(투자광고 심의 지침 제10조)」 · 「제10조(A917)」)은 한 번만 남긴다."""
        text, book = str(text or "").translate(_PLAIN), self.book

        def beside(m: re.Match) -> str:
            n = self.back.get(int(m[1]))
            before = _bare(text[max(0, m.start() - 90):m.start()])
            return "" if n and before.endswith((_bare(book.unit(n).label), self.heads[n][0], self.heads[n][2] or "\0")) else m[0]

        def name(m: re.Match) -> str:
            n, sub, paren = self.back.get(int(m[1] or m[2])), m[3] or "", m[4] or ""
            if n is None:
                return m[0]
            u, (_, title, own) = book.unit(n), self.heads[n]
            manual, rest = u.label.endswith("."), _bare(text[m.end():m.end() + 90])
            if not sub and not paren and rest.startswith((_bare(u.label), title + _bare(u.label))):      # 「A917 제17조(점검)」 — 이름이 바로 뒤에 또 적혀 있다
                return ""
            said = "" if node and u.doc == book.unit(node).doc else f"「{book.docs[u.doc].title}」 "
            if sub in _CIRCLED:
                said += (f"「{chunk_head('', u.label, u.title)}」 " if manual else u.label) + f"제{_CIRCLED.index(sub) + 1}항"
            elif sub.startswith(u.label) and manual:               # 「A930-5.3」 — 매뉴얼의 5. 아래 5.3
                said += sub
            else:
                said += (f"「{chunk_head('', u.label, u.title)}」" if manual else u.label) + (f" {sub}" if sub else "")
            if paren and (_bare(paren) == own and not manual or _bare(paren) != own and self.find(paren) != n):      # 제목이나 다른 말은 남기고, 이름을 되풀이한 것은 뺀다
                return said + paren.strip() + (m[5] or "" if self.find(paren) != n else _josa(said, m[5]))
            return said + _josa(said, m[5])
        text = _BESIDE.sub(beside, text)
        return re.sub(r"  +", " ", _CODE.sub(name, text)).strip()


def _bare(text: str) -> str:
    """이름을 견줄 때 — 띄어쓰기 · 괄호 · 낫표를 뺀다."""
    return re.sub(r"[^\w.]", "", text)


def article(book: Book, node: str) -> str:
    """내규의 조 하나 — 이름과 글 전부."""
    u = book.unit(node)
    lines = [f"  {x.marker + ' ' if x.parent and x.marker else ''}{t}" for x in book.body(node) if (t := plain(x.text))]
    return "\n".join([chunk_head(book.docs[u.doc].title, u.label, u.title), *lines])


_PLAIN = str.maketrans({"\u2010": "-", "\u2011": "-", "\u00a0": " ", "\u202f": " ", "\u200b": ""})      # LLM 이 섞어 적는 줄표와 빈칸(2026-12-23 실측 611건에 205자)


_CIRCLED = [chr(0x2460 + k) for k in range(20)]                       # ① … ⑳
_CODE = re.compile(r"\[?(?<![A-Za-z0-9-])(?:A(\d{3,})|제(\d{3,})조)(?!\d)\]?(?:\s*-?\s*(\d+\.\d|[\u2460-\u2473]))?(\s*\((?:[^()]|\([^()]*\)){2,90}\))?"
                   r"(?:(을|를|은|는|이|가|과|와|으로|로)(?![가-힣]))?")
_BESIDE = re.compile(r"\s*\(\s*\[?A(\d{3,})\]?\s*\)")                    # 이름 뒤 괄호에 적은 번호
_JOSA = {j: pair for pair in (("을", "를"), ("은", "는"), ("이", "가"), ("과", "와"), ("으로", "로")) for j in pair}
_DIGIT_END = {"0": 21, "1": 8, "3": 16, "6": 1, "7": 8, "8": 8}         # 숫자를 읽을 때의 받침(영 · 일 · 삼 · 육 · 칠 · 팔)


def _josa(word: str, j: str | None) -> str:
    """이름 뒤의 조사 — LLM 은 번호(A917)에 맞춰 적었으므로 이름의 받침에 맞춘다."""
    last = word.rstrip("」』)]\"' .")[-1:]
    if not j or not last:
        return j or ""
    end = (ord(last) - 0xAC00) % 28 if "가" <= last <= "힣" else _DIGIT_END.get(last, 0) if last.isdigit() else -1
    if end < 0:
        return j
    closed, opened = _JOSA[j]
    return opened if end == 0 or (closed == "으로" and end == 8) else closed


def _parts(book: Book, node: str) -> list[str]:
    """조 하나를 청크의 모양으로(조 스스로의 글, 항마다) — 그 조와 닮은 조항을 찾는 문장이 된다."""
    u, kids = book.unit(node), [x for x in book.body(node) if x.parent == node]
    head, own = chunk_head(book.docs[u.doc].title, u.label, u.title), plain(u.text)
    blocks = [own] if own or not kids else []
    blocks += [" ".join(f"{x.marker} {plain(x.text)}".strip() for x in book.body(k.node)) for k in kids]
    return [f"{head}\n{b}"[:CLAUSE_MAX] for b in blocks]


def _read(raw: str | Exception, names: Names, only: str = "") -> tuple[list[Pick], str]:
    """LLM 이 고른 것과 질문에 대한 답. only = 답에 구분이 없는 질문(모두 이것으로 본다). 답을 받지 못했거나 읽을 수 없으면 예외 — 「고를 것이 없다」 와 다르다."""
    if isinstance(raw, Exception):
        raise raw
    said = salvage(raw)
    if not isinstance(said.get("items"), list):
        raise ValueError("LLM 응답 형식 오류")
    out, lost = {}, []
    for r in _items(said, "items"):
        node, action = names.find(r.get("id")), only or r.get("action")
        if node is None or action not in PICKS:
            lost.append(f"{r.get('id')} {action}")
        elif node not in out:
            why = names.read(r.get("why"), node)
            out[node] = Pick(node, action, "" if names.is_name(why) else why, names.read(r.get("change"), node))
    if lost:
        logger.warning("[di] LLM 의 답 %d줄 가운데 %d줄의 조항을 식별하지 못했다: %s", len(lost) + len(out), len(lost), "; ".join(lost)[:300])
    if lost and not out:
        raise ValueError("LLM 응답에서 조항을 식별하지 못했습니다")
    return sorted(out.values(), key=lambda p: (list(PICKS).index(p.action), names.at[p.node])), names.read(said.get("answer"))


class _Clock:
    """단계의 시간을 재고 과정을 적는다. tell 이 있으면 시작할 때와 끝날 때 알린다."""

    def __init__(self, answer: Answer, tell: Tell | None = None):
        self.answer, self.tell, self.start, self.last = answer, tell, time.time(), time.time()

    def begin(self, key: str, label: str) -> None:
        if self.tell:
            self.tell({"key": key, "label": label, "status": "running"})

    def step(self, key: str, label: str, detail: str = "", **more) -> None:
        now = time.time()
        done = {"key": key, "label": label, "ms": int((now - self.last) * 1000), "detail": detail, **{k: v for k, v in more.items() if v}}
        self.answer.steps.append(done)
        self.answer.elapsed_ms, self.last = int((now - self.start) * 1000), now
        if self.tell:
            self.tell({**done, "status": "done"})


def _question(card: Card, nodes: Iterable[str], names: Names, question: str = "") -> str:
    return "\n\n".join([P.COMPARE, f"[질문]\n{question or QUESTION}", f"[개정된 외부 규정]\n{card.brief}", f"[회사의 내규 조항] 검색으로 찾은 것이다.\n{names.listed(nodes)}", P.COMPARE_FORM])


def _why(e) -> str:
    return (str(e).splitlines() or [type(e).__name__])[0][:200] if isinstance(e, Exception) else "LLM 응답 없음"


def _cut(text: str, n: int = CUT) -> str:
    text = " ".join(plain(text).split())
    return text if len(text) <= n else text[:n].rstrip() + " …"


def _tally(picks: Sequence[Pick]) -> str:
    return ", ".join(f"{lab} {sum(p.action == a for p in picks)}건" for a, lab in PICKS.items())


def _early(out: Answer, book: Book) -> list[dict]:
    """첫 판정에서 고른 것 — 연관 조항을 찾는 동안 화면이 먼저 보인다."""
    return [{"node": p.node, "name": book.name(p.node), "title": book.unit(p.node).title, "action": p.action, "why": p.why, "change": p.change} for p in out.picks]


# ── ① Select AI ──────────────────────────────────────────────────────────
ARTICLE = re.compile(r"(?:제\s*)?(\d+(?:-\d+)?)\s*조(?!\s*원)(?:\s*의\s*(\d+))?")
_LOOSE_ENDS, _NEAR_NAME = ("모범규준", "가이드라인"), 30      # 이름의 일부만 적어도 알아보는 규정의 끝말(「기준」 · 「규정」 은 내규의 이름이기도 하다) · 규정의 이름에서 번호까지의 글자 수


def written(title: str) -> re.Pattern:
    """문서의 이름을 그대로 적은 자리 — 띄어쓰기는 달라도 된다. 더 긴 이름의 끝(「표준내부통제기준」 속의 「내부통제기준」)은 아니다."""
    return re.compile(r"(?<![가-힣A-Za-z0-9])" + r"\s*".join(map(re.escape, title.replace(" ", ""))))


def named(text: str, cards: Iterable[Card]) -> dict[str, list[int]]:
    """글에 이름이 적힌 외부 규정(문서 이름) → 이름이 끝난 자리들. 약칭으로 적어도, 「대체투자 모범규준」 처럼 이름의 말과 끝말만 적어도 그 규정이다."""
    out: dict[str, list[int]] = {}
    for doc, short in dict.fromkeys((c.doc, c.short) for c in cards):
        ends = {m.end() for n in {doc, short} if n for m in written(n).finditer(text)}
        if not ends and (tail := next((w for w in _LOOSE_ENDS if doc.endswith(w)), "")):
            head = doc[:-len(tail)].replace(" ", "")
            ends = {m.end() for m in re.finditer(rf"([가-힣]{{2,}})\s*{tail}", text) if m[1][:2] in head or m[1][-2:] in head}
        if ends:
            out[doc] = sorted(ends)
    return out


def numbered(text: str, cards: Iterable[Card], skip: Iterable[int] = ()) -> list[str]:
    """글에 번호로 적힌 개정 조항. 번호 앞에 규정의 이름을 적었으면 그 규정의 조항이다(제3조는 여러 규정에 있다). 조가 아닌 번호(가이드라인의 「1.」)는 이름을 함께 적은 것만.
    skip = 세지 않을 자리(내규의 이름 바로 뒤에 적은 번호는 그 내규의 조항이다)."""
    number, at, skip, cards = lambda m: (m[1], m[2] or ""), {}, set(skip), list(cards)      # noqa: E731
    for c in cards:
        if m := ARTICLE.search(c.label):
            at.setdefault(number(m), []).append(c)
    docs, hits = named(text, cards), []
    for m in ARTICLE.finditer(text):
        if m.start() in skip or not (found := at.get(number(m))):
            continue
        near = max(((e, d) for d, ends in docs.items() for e in ends if e <= m.start()), default=(-1, ""))
        hits += [(m.start(), c.node) for c in found if near[1] in ("", c.doc) or m.start() - near[0] > _NEAR_NAME]
    for c in cards:
        if m := re.fullmatch(r"(\d+)\.", c.label):
            hits += [(e, c.node) for e in docs.get(c.doc, []) if re.match(rf"[」』\"'”’)\s]*(?:제\s*)?{m[1]}(?:[.\s(장]|$)", text[e:])]
    return list(dict.fromkeys(n for _, n in sorted(hits)))


def _about(entry: str, cards: Sequence[Card]) -> list[str]:
    """LLM 이 적은 개정 조항의 이름 하나 → 개정 조항들. 번호 없이 규정의 이름만 적었으면 그 규정의 것 전부."""
    return numbered(entry, cards) or [c.node for c in cards if c.doc in named(entry, cards)]


async def nlp(question: str, cards: Sequence[Card], book: Book, ask: Ask, sql: SqlTool, *, effort: str = EFFORT, tell: Tell | None = None) -> list[Answer]:
    """질문 원문 하나로 묻는다. 어느 개정에 관한 질문인지는 조항을 판정하면서 함께 고른다(cards 가운데).
    답은 그 개정 조항마다 하나로 나눠 돌려준다 — 과정, 답의 글, 시간, 호출 수는 첫 답에만 있다. 관련된 개정이 없으면 개정 조항이 빈 답 하나."""
    out, about, question = Answer(NLP, ""), [], question or QUESTION
    clock, names = _Clock(out, tell), Names(book)
    try:
        clock.begin("context", "프로필 조회")
        got = await sql.context(question)
        prompt, n = got.pop("prompt"), {k: got.get(k) or 0 for k in ("comments", "annotations")}
        clock.step("context", "프로필 조회", f"{got['profile']}, 테이블 {len(got['tables'])}개, 업무 용어 {len(got['terms'])}건", how=HOW["context"], fn=["Semantic Context", "Annotation"],
                   prompt=prompt, result={"kind": "context", "count": len(got["terms"]), **got, **n})
        rows, words = await _query(out, clock, sql, question, ("make", "SQL 생성"), ("run", "SQL 실행"))
        out.found = _collect(rows, words, names)
        clock.step("run", "SQL 실행", f"{len(rows.rows)}건 리턴, 조 단위 {len(out.found)}건", how=HOW["run"], fn=["SQL"], result=_sql_result(rows, words, book))
        if not out.found:
            out.text = "조회된 내규 조항이 없습니다."
            return [out]
        clock.begin("pick", "조항 판정")
        about = await _judge_asked(out, question, cards, ask, names, effort)
        clock.step("pick", "조항 판정", f"{len(out.found)}개 조 입력, {_tally(out.picks)}", how=HOW["pick_asked"], fn=["Select AI chat"], picks=_early(out, book), text=out.text)
        if fixes := [p for p in out.picks if p.action == FIX]:
            citing = "\n".join([P.COMPARE_CITING, *(f"- {book.name(p.node)}" + (f" ({w})" if (w := sql.where(p.node)) else "") for p in fixes)])
            rows, words = await _query(out, clock, sql, citing, ("next_make", "연관 조항 SQL 생성"), ("next_run", "연관 조항 조회"))
            more = [f for f in _collect(rows, words, names) if f.node not in {p.node for p in fixes}]
            seen = {f.node for f in out.found}
            out.found += [f for f in more if f.node not in seen]
            clock.step("next_run", "연관 조항 조회", f"{len(rows.rows)}건 리턴, 조 단위 {len(more)}건", how=HOW["next_run"], fn=["SQL"], result=_sql_result(rows, words, book))
            if more:
                clock.begin("next_pick", "연관 조항 판정")
                added = await _judge_next(out, [(p, [f.node for f in more]) for p in fixes], ask, names, effort)
                clock.step("next_pick", "연관 조항 판정", f"{len(more)}개 조 입력, 연동 확인 {added}건 추가", how=HOW["next_pick"], fn=["Select AI chat"])
    except Exception as e:                                         # LLM 이 답하지 못한 것은 「없다」 가 아니다
        logger.warning("[di] Select AI 방식이 끝나지 못했다: %s", _why(e), exc_info=True)
        out.error = _why(e)
        clock.step("stop", "중단", out.error, failed=True)
    return _by_card(out, about, cards)


async def _judge_asked(out: Answer, question: str, cards: Sequence[Card], ask: Ask, names: Names, effort: str) -> list[str]:
    """조회된 조항을 나눠 판정한다 → 질문이 가리킨 개정 조항들. 읽을 수 없는 답은 한 번 더 묻고, 일부만 받지 못했으면 받은 것을 남기고 알린다."""
    nodes, revised = [f.node for f in out.found], "\n\n".join(c.full for c in cards)
    n = -(-len(nodes) // CHUNK)
    prompts = ["\n\n".join([P.COMPARE_ASKED, f"[질문]\n{question}", f"[개정된 외부 규정]\n{revised}",
                            f"[회사의 내규 조항] 검색으로 찾은 것이다.\n{names.listed(names.sort(nodes[i::n]))}", P.COMPARE_ASKED_FORM]) for i in range(n)]
    said: list = [None] * n
    for turn in range(2):
        left = [i for i, x in enumerate(said) if x is None or (turn and isinstance(x, ValueError))]
        out.calls += len(left)
        for i, raw in zip(left, await ask([prompts[i] for i in left], effort) if left else [], strict=True):
            try:
                said[i] = (*_read(raw, names), list(dict.fromkeys(c for x in salvage(raw).get("revisions") or [] for c in _about(str(x), cards))))
            except Exception as e:
                said[i] = e
    out.picks, out.text = _joined(out, said, names)
    good = [x for x in said if isinstance(x, tuple)]
    votes = Counter(c for _, _, cs in good for c in cs)
    meant = {c for p in out.picks for c in numbered(f"{p.why} {p.change}", cards) if c in votes}
    about = [c.node for c in cards if votes[c.node] * 2 > len(good) or c.node in meant]
    return about or ([c.node for c in cards if votes[c.node]] or [c.node for c in cards] if out.picks else [])


def _by_card(out: Answer, about: list[str], cards: Sequence[Card]) -> list[Answer]:
    """고른 조항을 개정 조항마다 나눈다 — 사유에 적힌 개정 조항으로, 적히지 않았으면 질문이 가리킨 것 모두에. 연동 확인은 그것을 데려온 개정 대상을 따른다."""
    if not about:
        return [out]
    of = {p.node: [c for c in numbered(f"{p.why} {p.change}", cards) if c in about] or about for p in out.picks if not p.via}
    got = [Answer(NLP, c, [p for p in out.picks if c in (of[p.node] if not p.via else of.get(p.via, about))], found=out.found) for c in about]
    first = got[0]
    first.text, first.calls, first.elapsed_ms, first.steps, first.error = out.text, out.calls, out.elapsed_ms, out.steps, out.error
    return got


async def _query(out: Answer, clock: _Clock, sql: SqlTool, question: str, make: tuple[str, str], run: tuple[str, str]) -> tuple[N.Rows, list[str]]:
    """SQL 을 만들어 실행한다 → (리턴 결과, 검색어). 실행하지 못했으면 오류를 함께 주고 다시 만든다. 실행 단계를 끝났다고 적는 것은 부르는 쪽이다."""
    why, asked = "", question
    for turn in range(TRIES):
        clock.begin(*make)
        out.calls += 1
        try:
            text = await sql.make(asked)
            words = N.terms(text)
            clock.step(*make, ", ".join(N.used(text)) + (f", 검색어 {len(words)}개" if words else ""), how=HOW[make[0]], fn=["Select AI showsql"], call=sql.call(asked),
                       query={"lang": "sql", "text": text}, terms=words)
            clock.begin(*run)
            return await sql.run(text), words
        except N.SqlError as e:
            why = str(e)
            asked = f"{question}\n\n[앞서 만든 SQL 의 오류] {why}"
            clock.step(*run, f"실패 — {why}" + (", SQL 재생성" if turn + 1 < TRIES else ""), failed=True)
    raise ValueError(f"SQL 실행 실패 — {why}")


def _collect(got: N.Rows, words: list[str], names: Names) -> list[Found]:
    """리턴된 행을 조마다 모은다 — 문서와 조항의 차례로(SQL 의 결과에는 순위가 없다)."""
    by, book = {}, names.book
    for n in got.nodes:
        top = book.line(n)[-1] if n else ""
        if top in names.at:                                        # 부칙은 조의 목록에 없다
            f = by.setdefault(top, Found(top))
            f.rows += 1
            f.terms += [w for w in N.matched(f"{book.unit(n).title} {book.unit(n).text}", words) if w not in f.terms]
    return [by[n] for n in names.sort(by)]


def _fix_text(p: Pick, book: Book) -> str:
    return f"[고칠 조항]\n{article(book, p.node)}\n[고칠 내용] {p.change or p.why}"


async def _judge(out: Answer, prompts: Sequence[str], ask: Ask, names: Names, effort: str) -> tuple[list[Pick], str]:
    """벡터 방식의 첫 판정 — 조항을 나눠 물은 답을 합친다. 답의 모양이 아니거나 조항을 하나도 식별하지 못했으면 한 번 더 묻는다: 온도 0 이어도 답은 물을 때마다 다르다."""
    said: list = [None] * len(prompts)
    for turn in range(2):
        left = [i for i, x in enumerate(said) if x is None or (turn and isinstance(x, ValueError))]
        out.calls += len(left)
        for i, raw in zip(left, await ask([prompts[i] for i in left], effort) if left else [], strict=True):
            try:
                said[i] = _read(raw, names)
            except Exception as e:
                said[i] = e
    return _joined(out, said, names)


def _joined(out: Answer, said: list, names: Names) -> tuple[list[Pick], str]:
    """나눠 판정한 답을 하나로 — 고칠 조항으로 고른 답이 확인할 조항으로 고른 답을 이긴다. 하나도 받지 못했으면 오류, 일부만 받지 못했으면 받은 것을 남기고 알린다."""
    good, lost = [x for x in said if not isinstance(x, Exception)], [x for x in said if isinstance(x, Exception)]
    if not good:
        raise lost[0]
    if lost:
        out.error = f"조항 묶음 {len(said)}개 가운데 {len(lost)}개를 판정하지 못했습니다 — {_why(lost[0])}"
    best: dict[str, Pick] = {}
    for p in (p for x in good for p in x[0]):
        if p.node not in best or (p.action == FIX and best[p.node].action != FIX):
            best[p.node] = p
    text = max(good, key=lambda x: (sum(p.action == FIX for p in x[0]), len(x[0]), bool(x[1])))[1]      # 묶음마다 온 답 가운데 고칠 조항을 가장 많이 고른 것
    return sorted(best.values(), key=lambda p: (list(PICKS).index(p.action), names.at[p.node])), text


async def _judge_next(out: Answer, looked: list[tuple[Pick, list[str]]], ask: Ask, names: Names, effort: str) -> int:
    """(개정 대상, 그것으로 한 번 더 찾은 조들)마다 함께 확인할 조항을 고르게 한다 → 더한 수. 자연어와 벡터 방식이 같은 질문을 쓴다."""
    prompts = ["\n\n".join([P.COMPARE_NEXT, _fix_text(p, names.book), f"[다른 내규 조항]\n{names.listed(look)}", P.COMPARE_NEXT_FORM]) for p, look in looked]
    out.calls += len(prompts)
    chosen, lost, before = {p.node for p in out.picks}, [], len(out.picks)
    for (p, _), raw in zip(looked, await ask(prompts, effort) if prompts else [], strict=True):
        try:
            more, _ = _read(raw, names, CHECK)
        except Exception as e:
            logger.warning("[di] 연동 확인 조항을 판정하지 못했다(%s): %s", p.node, _why(e))
            lost.append(_why(e))
            continue
        for m in more:
            if m.node not in chosen:
                m.via = p.node
                chosen.add(m.node)
                out.picks.append(m)
    if lost:                                                       # 고른 것은 남기고, 덜 물었다고 알린다
        out.error = f"개정 대상 {len(looked)}개 조 가운데 {len(lost)}개는 연동 확인 조항을 판정하지 못했습니다 — {lost[0]}"
    return len(out.picks) - before


def _sql_result(got: N.Rows, words: list[str], book: Book) -> dict:
    rows = [{"node": n, "name": book.name(n, title=True), "text": _cut(book.unit(n).text), "terms": N.matched(f"{book.unit(n).title} {book.unit(n).text}", words)} for n in got.nodes if n]
    return {"kind": "sql", "count": len(got.rows), "more": got.more, "rows": rows}


# ── ② AI Vector Search ─────────────────────────────────────────────────────────
async def vector(card: Card, book: Book, ask: Ask, find: Find, *, question: str = "", shown: int = SHOWN, chunk: int = SHOWN, effort: str = EFFORT, tell: Tell | None = None) -> Answer:
    out = Answer(VECTOR, card.node)
    clock, names = _Clock(out, tell), Names(book)
    try:
        clock.begin("rewrite", "질의 재작성")
        out.calls += 1
        raw = (await ask([f"{P.COMPARE_REWRITE}\n\n" + (f"[질문]\n{question}\n\n" if question else "") + card.brief], "low"))[0]
        said = [] if isinstance(raw, Exception) else [s[:400] for x in raw.splitlines() if (s := re.sub(r"^\s*(?:[-·•*]|\d+[.)])\s+", "", x).strip(" \t\"'「」“”"))][:REWRITES]
        clock.step("rewrite", "질의 재작성", "\n".join(said) or f"재작성 실패, 개정 조항 본문으로 검색 — {_why(raw)}", how=HOW["rewrite"], gist=card.gist)
        clock.begin("search", "벡터 검색")
        own = [f"{card.title} {r['new'] or r['old']}".strip() for r in card.rows if r["new"] or r["old"]]
        asked = [*said, *own]
        rankings = await find(asked)
        best: dict[str, Hit] = {}
        for h in (h for r in rankings for h in r):
            if h.node not in best or h.similarity > best[h.node].similarity:
                best[h.node] = h
        mine = fuse(([h.node for h in r], 1.0) for r in rankings[len(said):])
        order = fuse([*(([h.node for h in r], 2.0) for r in rankings[:len(said)]), (mine, 1.0)])
        out.found = [Found(n, k, best[n].similarity, given=k <= shown) for k, n in enumerate(order, 1)]
        given = [f.node for f in out.found if f.given]
        clock.step("search", "벡터 검색", f"질의 {len(asked)}개, 내규 {len(best)}개 조 중 상위 {len(given)}개", how=HOW["search"],
                   query={"lang": "sql", "text": search_sql(), "binds": {"q": asked}, "model": settings.EMBEDDING_MODEL},
                   result={"kind": "vector", "count": len(best), "rows": [{"node": f.node, "name": book.name(f.node, title=True), "rank": f.rank, "similarity": f.similarity,
                                                                          "text": _cut(best[f.node].text.split("\n", 1)[-1]), "given": f.given} for f in out.found]})
        if not given:
            raise ValueError("Vector Search에 등록된 내규가 없습니다")
        clock.begin("pick", "조항 판정")
        n = -(-len(given) // chunk)
        out.picks, out.text = await _judge(out, [_question(card, names.sort(given[i::n]), names, question) for i in range(n)], ask, names, effort)
        clock.step("pick", "조항 판정", f"{len(given)}개 조 입력, {_tally(out.picks)}", how=HOW["pick_vector"], picks=_early(out, book), text=out.text)
        if fixes := [p for p in out.picks if p.action == FIX]:
            clock.begin("next", "연관 조항 검색")
            looked = await _next(out, fixes, ask, find, names, effort)
            clock.step("next", "연관 조항 검색", f"개정 대상 {len(fixes)}개 조로 재검색, 연동 확인 {sum(bool(p.via) for p in out.picks)}건 추가", how=HOW["next"],
                       result={"kind": "next", "count": len(looked), "rows": looked})
        for p in out.picks:
            p.similarity = best[p.node].similarity if p.node in best else None
    except Exception as e:
        logger.warning("[di] 벡터 방식이 끝나지 못했다(%s): %s", card.node, _why(e), exc_info=True)
        out.error = out.error or _why(e)
        clock.step("stop", "중단", out.error, failed=True)
    return out


async def _next(out: Answer, fixes: list[Pick], ask: Ask, find: Find, names: Names, effort: str) -> list[dict]:
    """개정 대상마다 그 글로 한 번 더 찾아, 그 조항을 고치면 함께 확인할 조항을 고른다 — 바뀐 글과는 닮지 않은 조항이 여기서 나온다."""
    book = names.book
    parts = [_parts(book, p.node) for p in fixes]
    rankings, looked, rows, given = iter(await find([t for ts in parts for t in ts])), [], [], {f.node: f for f in out.found}
    for p, ts in zip(fixes, parts, strict=True):
        near: dict[str, float] = {}
        for h in (h for _ in ts for h in next(rankings)):
            near[h.node] = max(near.get(h.node, -1.0), h.similarity)
        look = sorted((n for n in near if n != p.node and n not in {f.node for f in fixes}), key=lambda n: (-near[n], n))[:NEXT_SHOWN]
        if not look:
            continue
        for n in look:
            if n not in given:
                given[n] = Found(n)
                out.found.append(given[n])
            given[n].given = True
        rows.append({"node": p.node, "name": book.name(p.node, title=True), "rows": [{"node": n, "name": book.name(n, title=True), "similarity": near[n]} for n in look]})
        looked.append((p, look))
    await _judge_next(out, looked, ask, names, effort)
    return rows


# ── ③ RDF Graph 추론 ──────────────────────────────────────────────────────────
def ontology(card: Card, result: E.Result, book: Book, advices: V.Advices | None = None, near: Answer | None = None, *, shared_ms: int = 0, steps: Iterable[dict] = (),
             text: str = "") -> Answer:
    """영향 분석의 결과에서 이 조항의 것만 — 개정 대상(개정 필요 · 신설 필요 · 개정 검토)과 연동 확인.

    advices = 개정 검토 의견(개정 내용 한 줄을 여기서 가져온다) · near = 같은 조항에 대한 벡터 방식의 답(검토 후보를 여기서 고른다) · shared_ms = 분석 한 번에 걸린 시간
    (`di_analyze.Material.elapsed_ms`) · steps = 과정(`di_evidence.steps`) · text = 질문에 대한 답(`di_ask.compose`).
    """
    out, mine, t0 = Answer(ONTOLOGY, card.node, shared_ms=shared_ms, steps=list(steps), text=text), set(card.changes), time.time()
    kept: dict[str, str] = {}
    for i in result.items:
        fs = [f for f in i.findings if mine & set(f.changes)]
        if not fs:
            continue
        f = min(fs, key=lambda f: (E.WEIGHT[f.action], f.hops))
        if f.action not in (*E.TO_DO, E.FOLLOW):                      # 참고 · 유지 — 닿기는 하지만 손댈 것이 아니다
            kept[i.node] = f"{E.ACTIONS[f.action]} — {f.why}"
            continue
        a = advices.by_node.get(i.node) if advices and f.action in E.TO_DO else None
        out.picks.append(Pick(i.node, FIX if f.action in E.TO_DO else CHECK, f.why, a.head if a else "", "\n".join(f"{r.label} {r.new or '삭제'}" for r in a.rows) if a else "",
                              path=W.path(book, f, {c.key: c.unit for c in result.changes})))
    order = {u.node: k for k, u in enumerate(tops_of(book))}
    out.picks.sort(key=lambda p: (list(PICKS).index(p.action), order.get(p.node, 0)))
    reached = {book.line(n)[-1] for c in card.changes for n in result.reach.get(c, ())} | {i.node for i in result.items if any(mine & set(f.changes) for f in i.findings)}
    out.found = [Found(n, given=False, note=kept.get(n, "")) for n in sorted(reached, key=lambda n: order.get(n, 0))]
    if near is not None:
        out.near = [p for p in near.picks if p.node not in reached]
    out.elapsed_ms = int((time.time() - t0) * 1000)
    return out


# ── 화면의 모양 ──────────────────────────────────────────────────────────────
def view(answer: Answer, card: Card | None, book: Book) -> dict:
    """답 하나의 JSON — 조항의 이름을 붙인다. card 가 없으면 관련된 개정이 없다는 답이다."""
    ranks = {f.node: f for f in answer.found}

    def pick(p: Pick) -> dict:
        u, d = book.unit(p.node), book.doc_of(p.node)
        return {**asdict(p), "name": book.name(p.node), "title": u.title, "doc": u.doc, "doc_title": d.title if d else "", "action_label": PICKS[p.action],
                "via_name": book.name(p.via) if p.via else "", "rank": ranks[p.node].rank if p.node in ranks else 0}

    return {"method": answer.method, "card": answer.card, "card_name": book.name(card.node, new=True) if card else "", "card_title": card.title if card else "", "text": answer.text,
            "picks": [pick(p) for p in answer.picks], "near": [pick(p) for p in answer.near], "found": [{**asdict(f), "name": book.name(f.node), "title": book.unit(f.node).title} for f in answer.found],
            "calls": answer.calls, "elapsed_ms": answer.elapsed_ms, "shared_ms": answer.shared_ms, "steps": answer.steps, "error": answer.error}
