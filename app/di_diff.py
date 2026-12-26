"""문서 변경 영향도 분석 — 개정판 비교(버전 diff). 두 버전의 같은 조문을 짝짓고, 무엇이 바뀌었는지 변경 이벤트로 만든다.
설계 `docs/design/10` 6.5(방식과 실측) · 4.10(변경 이벤트). DB · LLM 을 쓰지 않는다.

입력은 규칙으로 추출한 것(`di_extract.Extraction` — 조문 트리 · 인용 · 용어 · 요건 · 역할과 범위)이고, 하는 일은 셋이다.

① **조문 매칭**(`match`) — 번호가 밀리고 글이 고쳐져도 같은 조문이면 잇는다. 윗단위부터 아래로 내려가며 형제끼리 맞춘다:
     번호와 글이 그대로인 것을 기준점으로 고정 → 기준점 사이를 순서를 지키는 정렬(DP)로 맞춘다(닮음의 합이 가장 큰 짝) →
     짝이 없는 것 가운데 글이 거의 같은 것은 다른 자리로 옮겨 간 조문이다 → 그래도 남은 것은 번호가 같으면 같은 조문으로 본다(글을 통째로 바꾼 개정)
     → 「삭제」 만 남은 자리는 이웃한 조문 사이의 그 자리에 있던 옛 조문에 잇는다.
   정렬을 번호보다 먼저 보는 까닭: 새 호가 끼어들어 뒤가 밀린 것을 개정 여럿으로 잘못 읽지 않으려고.
   유사도는 IDF 로 가중한 글자 바이그램의 Dice 계수다(「다음 각 호의 어느 하나에 해당하는」 처럼 흔한 말은 가볍게 센다).
   본문만 있던 조에 항이 생기면(「제목 외의 부분을 제1항으로 하고 제2항을 신설」) 본문이 제1항으로 옮겨 간 것으로 본다 — 신설이 아니다.
   조문 둘을 하나로 합치거나 하나를 둘로 나누면 번호가 그대로인 쪽이 ID 를 잇고, 옮겨 담긴 글은 새 의무로 보지 않는다(`note` 에 적는다).
② **조문 ID**(`diff_space`) — 짝지은 조문은 앞 버전의 ID 를 잇고, 새 조문은 처음 나온 자리로 이름을 짓는다. 이미 쓴 이름이면 `v2`, `v3` 을 붙인다
   (밀려난 자리에 들어온 새 조문). 원고 도구(`di_manuscript`)가 정답을 만들 때와 같은 규칙이라 그대로 비교할 수 있다. 용어와 요건도 ID 를 잇는다.
③ **변경 이벤트**(`Change`) — 신설 · 개정 · 삭제 · 번호 이동과, 개정의 성격(값 · 용어 · 의무 강화 · 예외 삭제 · 자구 …)을 규칙으로 정한다.
   규칙으로 정하지 못한 성격은 **비워 둔다**(`aspects = ()`) — LLM 이나 사람이 채운다. 비어 있는 개정은 내용이 바뀐 것으로 다루어 여러 단계로
   퍼진다. 「자구」(한 단계만 퍼진다)는 확실할 때만 붙인다: 틀리면 영향 받는 조문을 놓치기 때문이다.

규칙:
  · 글을 비교할 때 빈칸 · 가운뎃점과 따옴표의 모양 · 개정 표시(`<개정 2026. 10. 15.>`)는 뺀다. 개정 표시는 비교 결과의 검산에만 쓴다(어긋나면 `notes`).
  · 인용 번호만 바뀌었고 가리키는 조문이 그대로면 내용이 바뀐 것이 아니다. 이름이 바뀐 용어를 따라 낱말만 고친 것도 그렇다.
  · 부칙은 새로 생긴 것만 이벤트로 만든다. 새 버전에 앞의 부칙이 없는 것은 싣지 않은 것이지 삭제가 아니다.
  · 시행일은 새 부칙에서, 부칙이 없으면 본문의 「이 …은 …부터 시행한다」 에서 읽는다. 둘 다 없으면 비워 둔다(문서를 올리는 사람이 넣는다).
"""
from __future__ import annotations

import difflib
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace

from app.di_cite import Library
from app.di_extract import Extraction, Tally
from app.di_reqs import Req
from app.di_split import XDoc, XUnit, cite_label
from app.di_terms import TermDef, definiens

# 매칭의 임계값 — 표본과 가상 회사 문서에 개정을 흉내 낸 변형을 넣어 정했다(설계 6.5)
PAIR_MIN = 0.30             # 번호가 다른 형제를 짝지을 때의 최소 닮음(0.25 ~ 0.45 에서 결과가 거의 같았다)
SAME_NO_MIN = 0.25         # 번호가 같은 형제를 짝지을 때의 최소 닮음(그 아래는 다른 짝이 없을 때만 — 「통째로 바꾼 개정」)
MOVE_MIN = 0.80            # 다른 조 · 다른 장으로 옮겨 간 조문으로 볼 최소 닮음
TITLE_SIM = 0.75           # 제목이 같고 그 제목이 두 버전에 하나씩뿐인 조의 닮음은 적어도 이 값이다
PART_MIN = 0.85            # 조문의 글이 다른 조문에 옮겨 담겼다고 볼 비율(나누기 · 합치기)
LOW_SIM = 0.2              # 이보다 덜 닮은 짝은 글을 새로 쓴 것으로 보고 성격을 정하지 않는다(사람이 확인)

ASPECT_ORDER = ("TermChanged", "TermRenamed", "TermAdded", "ValueChanged", "ScopeChanged", "DutyAdded", "DutyStrengthened", "ExceptionRemoved",
                "RoleChanged", "WordingOnly")


# ── 글 다듬기 ────────────────────────────────────────────────────────────────
_TAG = re.compile(
    r"[<〈]\s*(?:(?:전문|본조|본항|본호|제목|단서|본문|타법)?\s*(?:개정|신설|삭제|시행)[^<>〈〉]{0,120}|\d{4}\s*[.년][^<>〈〉]{0,80})[>〉]"
    r"|\[\s*(?:전문\s*개정|본조\s*신설|본항\s*신설|제목\s*개정|본조\s*개정|종전)[^\[\]]{0,120}\]"
    r"|\(\s*(?:개정|신설|삭제|전문개정)\s*:?\s*\d{4}[^()]{0,60}\)")
_TAG_KIND = re.compile(r"(신설|삭제|개정)")
_TAG_DATE = re.compile(r"(\d{4})\s*[.년]\s*(\d{1,2})\s*[.월]\s*(\d{1,2})")
_SHAPES = str.maketrans({"ㆍ": "·", "・": "·", "･": "·", "‧": "·", "∙": "·", "“": '"', "”": '"', "‘": "'", "’": "'", "〜": "~", "∼": "~", "～": "~",
                         "–": "-", "—": "-", "－": "-", "（": "(", "）": ")", "，": ",", "．": ".", "％": "%", "：": ":", "；": ";"})


def plain(text: str) -> str:
    """개정 표시를 걷어 내고 부호의 모양과 빈칸을 고른 글."""
    return re.sub(r"\s+", " ", _TAG.sub("", text or "").translate(_SHAPES)).strip()


def squeeze(text: str) -> str:
    """비교에 쓰는 글 — `plain` 에서 빈칸까지 뺀 것(PDF 에서 추출한 글은 줄이 넘어간 자리의 빈칸이 다르다)."""
    return plain(text).replace(" ", "")


def _raw(text: str) -> str:
    """개정 표시와 빈칸만 뺀 글 — 부호의 모양만 다른 것을 가려 셀 때 쓴다."""
    return re.sub(r"\s+", "", _TAG.sub("", text or ""))


# ── 닮음 ─────────────────────────────────────────────────────────────────────
def _grams(text: str) -> Counter:
    s = squeeze(text)
    return Counter(s[i:i + 2] for i in range(len(s) - 1)) if len(s) > 1 else Counter([s] if s else [])


class Vectors:
    """두 버전의 조문을 IDF 로 가중한 글자 바이그램으로 — 자기 글(own)과 아랫단위까지 모은 글(full)."""

    def __init__(self, *docs: XDoc):
        self.own: dict[int, Counter] = {}
        self.full: dict[int, Counter] = {}
        self.lead: dict[int, Counter] = {}                       # 문장이 둘 넘는 조문의 첫 문장 — 단서나 후단이 붙거나 떨어져도 첫 문장은 남는다
        df: Counter = Counter()
        n = 0
        for d in docs:
            for u in d.all_units:
                g = self.own[id(u)] = Counter() if u.tomb else _grams(u.text)
                if g:
                    n += 1
                    df.update(g.keys())
                    ss = sentences(plain(u.text))
                    if len(ss) > 1:
                        self.lead[id(u)] = _grams(ss[0].text)
        self.idf = {g: math.log(1 + n / c) for g, c in df.items()}
        self.rare = math.log(1 + n)                              # 한 번도 안 나온 바이그램(문장을 나눈 자리에서 생긴다)
        self.w_own = {k: self._weight(g) for k, g in self.own.items()}
        for d in docs:
            for u in reversed(d.all_units):                      # 아랫단위가 먼저 모인다
                full = Counter(self.own[id(u)])
                for c in u.children:
                    full.update(self.full[id(c)])
                self.full[id(u)] = full
        self.w_full = {k: self._weight(g) for k, g in self.full.items()}
        weights = sorted(w for w in self.w_own.values() if w > 0)
        self.typical = weights[len(weights) // 2] if weights else 1.0        # 보통 조문 하나의 정보량

    def _weight(self, g: Counter) -> float:
        return sum(c * self.idf.get(k, self.rare) for k, c in g.items())

    def _shared(self, a: Counter, b: Counter) -> float:
        if len(a) > len(b):
            a, b = b, a
        return sum(min(c, b[k]) * self.idf.get(k, self.rare) for k, c in a.items() if k in b)

    @staticmethod
    def _dice(shared: float, a: float, b: float) -> float:
        return 2 * shared / (a + b) if a + b else 0.0

    def own_sim(self, a: XUnit, b: XUnit) -> float:
        s = self._dice(self._shared(self.own[id(a)], self.own[id(b)]), self.w_own[id(a)], self.w_own[id(b)])
        if s < 0.9 and (id(a) in self.lead or id(b) in self.lead):
            p, q = (self.lead.get(id(u), self.own[id(u)]) for u in (a, b))
            wp, wq = self._weight(p), self._weight(q)
            if min(wp, wq) >= 0.5 * self.typical:
                s = max(s, 0.95 * self._dice(self._shared(p, q), wp, wq))
        return s

    def sim(self, a: XUnit, b: XUnit) -> float:
        """두 조문의 닮음(0 ~ 1). 아랫단위가 있으면 자기 글과 전체 글 가운데 더 닮은 쪽 — 자기 글이 흔한 말뿐이면(「다음 각 호와 같다」) 그만큼 깎는다."""
        own = self.own_sim(a, b)
        if not a.children and not b.children:
            return own
        full = self._dice(self._shared(self.full[id(a)], self.full[id(b)]), self.w_full[id(a)], self.w_full[id(b)])
        informative = min(1.0, min(self.w_own[id(a)], self.w_own[id(b)]) / self.typical)
        return max(full, own * informative)

    def whole_sim(self, a: XUnit, b: XUnit) -> float:
        """아랫단위까지의 글 전체로 잰 닮음 — 흔한 말뿐인 짧은 글도 깎지 않는다."""
        return self._dice(self._shared(self.full[id(a)], self.full[id(b)]), self.w_full[id(a)], self.w_full[id(b)])

    def title_sim(self, a: XUnit, b: XUnit) -> float:
        """조 제목끼리의 닮음. 제목이 없으면 0."""
        x, y = _grams(a.title), _grams(b.title)
        return self._dice(self._shared(x, y), self._weight(x), self._weight(y)) if x and y else 0.0

    def part(self, small: XUnit, big: XUnit) -> float:
        """`small` 의 글(아랫단위까지)이 `big` 에 담긴 비율."""
        w = self.w_full[id(small)]
        return self._shared(self.full[id(small)], self.full[id(big)]) / w if w else 0.0

    def rich(self, u: XUnit, share: float = 0.5) -> bool:
        """글만 보고 어느 조문인지 가릴 수 있을 만큼의 정보가 있나(「성명」 같은 짧은 호는 아니다)."""
        return self.w_full[id(u)] >= share * self.typical


# ── ① 조문 매칭 ──────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Pair:
    old: str                 # 앞 버전에서의 자리
    how: str                 # same(번호와 글이 그대로) · similar(닮음으로) · number(번호로) · moved(옮겨 갔다) · deleted(「삭제」 만 남았다)
    score: float


@dataclass
class Matching:
    pairs: dict[str, Pair] = field(default_factory=dict)         # 새 버전의 자리 → 앞 버전의 조문
    lifted: dict[str, str] = field(default_factory=dict)         # 새 버전의 제1항 → 그 글이 본문으로 있던 앞 버전의 조
    sunk: dict[str, str] = field(default_factory=dict)           # 앞 버전의 제1항 → 그 글이 본문이 된 새 버전의 조
    merged: dict[str, str] = field(default_factory=dict)         # 앞 버전의 조문 → 그 글이 합쳐진 새 버전의 조문
    split: dict[str, str] = field(default_factory=dict)          # 새 버전의 조문 → 그 글이 갈라져 나온 앞 버전의 조문


def _family(u: XUnit) -> str:
    """같은 무리끼리만 짝짓는다 — 조 · 항 · 호 · 목 · 부칙 · 별표와 서식 · 「12.1」 꼴 · 글머리표."""
    s = u.seg
    return "ad" if s.startswith("ad") else "x" if s.startswith("x") else s[:1]


class _Matcher:
    def __init__(self, old: XDoc, new: XDoc):
        self.old, self.new, self.v, self.out = old, new, Vectors(old, new), Matching()
        self.to_old: dict[int, XUnit] = {}                       # id(새 단위) → 앞 버전의 단위
        self.to_new: dict[int, XUnit] = {}
        self.sig: dict[int, tuple] = {}
        for d in (old, new):
            for u in reversed(d.all_units):
                self.sig[id(u)] = (u.seg, squeeze(u.title), squeeze(u.text), tuple(self.sig[id(c)] for c in u.children))
        titles = [Counter(squeeze(u.title) for u in d.units if u.title and _family(u) in "an") for d in (old, new)]
        self.unique_titles = {t for t, n in titles[0].items() if n == 1 and titles[1].get(t) == 1}
        self.gaps: list[tuple[list[XUnit], list[XUnit]]] = []    # 정렬이 짝을 못 찾은 형제들 — 두 짝 사이의 (옛 것, 새 것)

    def run(self) -> Matching:
        self.level(self.old.tops, self.new.tops)
        self.moves()
        while self.gaps:                                         # 옮겨 간 조문을 먼저 가려낸 뒤에 번호로 맞춘다
            todo, self.gaps = self.gaps, []
            for olds, news in todo:
                self.numbers(olds, news)
            self.moves()
        self.tombs(self.old.tops, self.new.tops)
        for n in self.new.units:
            if any(c.tomb for c in n.children):
                o = self.to_old.get(id(n)) or self.old.by_addr.get(self.out.lifted.get(n.addr, ""))
                if o is not None:
                    sunk = next((c for c in o.children if self.out.sunk.get(c.addr) == n.addr), o)
                    self.tombs(sunk.children, n.children)
        self.parts()
        return self.out

    def join(self, o: XUnit, n: XUnit, how: str, score: float) -> None:
        self.to_old[id(n)], self.to_new[id(o)] = o, n
        self.out.pairs[n.addr] = Pair(o.addr, how, round(score, 3))

    def score(self, o: XUnit, n: XUnit) -> float:
        s = self.v.sim(o, n)
        if o.title and n.title and squeeze(o.title) == squeeze(n.title):
            s = max(s, TITLE_SIM) if squeeze(o.title) in self.unique_titles else min(1.0, s + 0.1)
        return s

    # ── 형제끼리 ──
    def level(self, olds: list[XUnit], news: list[XUnit]) -> None:
        for fam in dict.fromkeys(_family(u) for u in news):
            o = [u for u in olds if _family(u) == fam and not u.tomb and id(u) not in self.to_new]
            n = [u for u in news if _family(u) == fam and not u.tomb and id(u) not in self.to_old]
            if fam == "ad" and all(len(u.seg) >= 10 for u in (*o, *n)):          # 날짜가 붙은 부칙은 날짜가 곧 이름이다
                by = {u.seg: u for u in o}
                found = [(by[u.seg], u, "same", 1.0) for u in n if u.seg in by]
            else:
                found = self.align(o, n)
            for a, b, how, s in found:
                self.join(a, b, how, s)
            for a, b, _, _ in found:
                self.children(a, b)

    def align(self, olds: list[XUnit], news: list[XUnit]) -> list[tuple[XUnit, XUnit, str, float]]:
        """형제 두 줄의 짝 — 기준점(번호와 글이 그대로) → 그 사이를 순서를 지키는 정렬로."""
        if not olds or not news:
            return []
        at = {u.seg: i for i, u in enumerate(olds)}
        fixed, last = [], -1
        for j, n in enumerate(news):
            i = at.get(n.seg, -1)
            if i > last and self.sig[id(olds[i])] == self.sig[id(n)]:
                fixed.append((i, j))
                last = i
        out = [(olds[i], news[j], "same", 1.0) for i, j in fixed]
        edges = [(-1, -1), *fixed, (len(olds), len(news))]
        for (i0, j0), (i1, j1) in zip(edges, edges[1:], strict=False):
            out += self.gap(olds[i0 + 1:i1], news[j0 + 1:j1])
        return out

    def gap(self, olds: list[XUnit], news: list[XUnit]) -> list[tuple[XUnit, XUnit, str, float]]:
        if not olds or not news:
            return []
        score = [[self.score(o, n) for n in news] for o in olds]

        def gain(i: int, j: int) -> float:
            s = score[i][j]
            return s - SAME_NO_MIN if olds[i].seg == news[j].seg else s - PAIR_MIN

        best = [[0.0] * (len(news) + 1) for _ in range(len(olds) + 1)]
        for i in range(len(olds) - 1, -1, -1):
            for j in range(len(news) - 1, -1, -1):
                g = gain(i, j)
                best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + g if g > 0 else 0.0)
        path, i, j = [], 0, 0
        while i < len(olds) and j < len(news):
            g = gain(i, j)
            if g > 0 and best[i][j] == best[i + 1][j + 1] + g:
                path.append((i, j))
                i, j = i + 1, j + 1
            elif best[i][j] == best[i + 1][j]:
                i += 1
            else:
                j += 1
        edges = [(-1, -1), *path, (len(olds), len(news))]
        for (i0, j0), (i1, j1) in zip(edges, edges[1:], strict=False):
            if i1 - i0 > 1 and j1 - j0 > 1:
                self.gaps.append((olds[i0 + 1:i1], news[j0 + 1:j1]))
        return [(olds[i], news[j], "similar", score[i][j]) for i, j in path]

    def numbers(self, olds: list[XUnit], news: list[XUnit]) -> None:
        """두 짝 사이에 남은 형제 가운데 번호가 같은 것 — 글을 통째로 바꾼 개정으로 본다."""
        by = {o.seg: o for o in olds if id(o) not in self.to_new}
        for n in news:
            o = by.get(n.seg)
            if o is not None and id(n) not in self.to_old:
                s = self.score(o, n)
                if self.same_slot(o, n, s):
                    self.join(o, n, "number", s)
                    self.children(o, n)

    def same_slot(self, o: XUnit, n: XUnit, s: float) -> bool:
        """번호만 같은 둘을 같은 조문으로 볼 것인가 — 제목도 글도 다른 조는 없어진 조와 새 조다. 글머리표는 번호가 없어 글로만 본다."""
        if _family(n) == "u":
            return False
        if o.title and n.title and squeeze(o.title) != squeeze(n.title):
            return s >= 0.15 or _ratio(squeeze(o.title), squeeze(n.title)) >= 0.5
        return True

    # ── 아랫단위 ──
    def children(self, o: XUnit, n: XUnit) -> None:
        op, np = ([c for c in u.children if c.kind == "Paragraph"] for u in (o, n))
        if o.kind == n.kind == "Article":
            if not op and np and o.text and not n.text:
                p = max(np, key=lambda x: self.v.own_sim(o, x))
                if self.v.own_sim(o, p) >= 0.4:
                    self.out.lifted[p.addr] = o.addr
                    self.level(o.children, p.children)
                    return
            if op and not np and n.text and not o.text:
                p = max(op, key=lambda x: self.v.own_sim(x, n))
                if self.v.own_sim(p, n) >= 0.4:
                    self.out.sunk[p.addr] = n.addr
                    self.level(p.children, n.children)
                    return
        self.level(o.children, n.children)

    # ── 옮겨 간 조문 ──
    def moves(self) -> None:
        """형제끼리 맞춰 짝을 못 찾은 것 가운데 글이 거의 같은 것 — 다른 조 · 다른 장으로 옮겼거나 차례가 바뀐 조문."""
        def free(d: XDoc, taken: dict[int, XUnit]) -> list[XUnit]:
            skip = {*self.out.lifted, *self.out.sunk}
            return [u for u in d.units if id(u) not in taken and u.top.kind != "Addendum" and (self.v.rich(u) or u.title) and u.addr not in skip]

        for kinds in (("Article",), ("Article", "Paragraph"), ("Item",), ("SubItem", "SubSubItem")):
            olds = [u for u in free(self.old, self.to_new) if u.kind in kinds]
            news = [u for u in free(self.new, self.to_old) if u.kind in kinds]
            cands = []
            for o in olds:
                wo = self.v.w_full[id(o)]
                for n in news:
                    wn = self.v.w_full[id(n)]
                    titled = bool(o.title and squeeze(o.title) == squeeze(n.title) and squeeze(o.title) in self.unique_titles)
                    if not titled and min(wo, wn) < 0.7 * max(wo, wn):          # 크기가 이만큼 다르면 MOVE_MIN 에 닿지 못한다
                        continue
                    if o.kind != n.kind and any(c.kind == "Paragraph" for c in (*o.children, *n.children)):
                        continue                                                # 항이 조가 되는 것은 항이 하나뿐인 조일 때만
                    s = self.score(o, n)
                    if s >= MOVE_MIN or (titled and self.v.sim(o, n) >= PAIR_MIN):
                        cands.append((s, o, n))
            for s, o, n in sorted(cands, key=lambda x: -x[0]):
                if id(o) not in self.to_new and id(n) not in self.to_old:
                    self.join(o, n, "moved", s)
                    self.children(o, n)

    # ── 「삭제」 만 남은 자리 ──
    def tombs(self, olds: list[XUnit], news: list[XUnit]) -> None:
        """「삭제」 만 남은 자리 → 두 이웃 사이에 있던 옛 조문. 수가 같으면 차례로 잇고, 다르면 전부터 삭제였던 자리 → 번호가 같은 자리의 차례로 찾는다."""
        rules = (None, lambda o, t: o.tomb and o.seg == t.seg, lambda o, t: o.tomb and len(t.text) > 3 and o.text == t.text, lambda o, t: o.seg == t.seg)
        for fam in dict.fromkeys(_family(u) for u in news if u.tomb):
            o_line = [u for u in olds if _family(u) == fam]
            at = {id(u): i for i, u in enumerate(o_line)}
            lo, run = 0, []
            for n in [*(u for u in news if _family(u) == fam), None]:
                if n is not None and n.tomb:
                    run.append(n)
                    continue
                hit = at.get(id(self.to_old.get(id(n)))) if n is not None else len(o_line)
                if hit is None or hit < lo:                      # 새 조문이거나 다른 데서 온 조문 — 자리를 정해 주지 못한다
                    continue
                free = [u for u in o_line[lo:hit] if id(u) not in self.to_new]
                for same in rules:
                    if same is None:
                        found = list(zip(free, run, strict=True)) if len(free) == len(run) else []
                    else:
                        found = [(o, t) for t in run for o in free if same(o, t)]
                    for o, t in found:
                        if id(o) not in self.to_new and id(t) not in self.to_old:
                            self.join(o, t, "same" if o.tomb else "deleted", 1.0)
                            self.tombs(o.children, t.children)
                    free, run = [o for o in free if id(o) not in self.to_new], [t for t in run if id(t) not in self.to_old]
                lo, run = hit + 1, []

    # ── 나누기 · 합치기 ──
    def parts(self) -> None:
        """없어진 조문의 글이 다른 조문에 담겼으면 합친 것이고, 새 조문의 글이 옛 조문에서 빠져나온 것이면 나눈 것이다.
        합치거나 나눈 것 가운데 번호가 그대로인 쪽이 조문 ID 를 잇는다(글이 긴 쪽이 아니라)."""
        for o in self.old.units:
            if id(o) in self.to_new or o.addr in self.out.sunk or not self.v.rich(o, 0.4) or o.top.kind == "Addendum":
                continue
            for n in self.near(o, self.to_new, self.old.tops):
                was = self.to_old.get(id(n))
                if self.v.part(o, n) >= PART_MIN and (was is None or self.v.part(o, was) < 0.6):
                    if was is not None and self.keeps_number(o, was, n) and self.v.part(was, n) >= PART_MIN:
                        del self.to_new[id(was)]
                        self.join(o, n, "similar", self.v.sim(o, n))
                        o = was
                    self.out.merged[o.addr] = n.addr
                    break
        for n in self.new.units:
            if id(n) in self.to_old or n.addr in self.out.lifted or not self.v.rich(n, 0.4) or n.top.kind == "Addendum":
                continue
            for o in self.near(n, self.to_old, self.new.tops):
                now = self.to_new.get(id(o))
                if self.v.part(n, o) >= PART_MIN and (now is None or self.v.part(n, now) < 0.6):
                    if now is not None and self.keeps_number(n, now, o) and self.v.part(now, o) >= PART_MIN:
                        del self.to_old[id(now)], self.out.pairs[now.addr]
                        self.join(o, n, "similar", self.v.sim(o, n))
                        n = now
                    self.out.split[n.addr] = o.addr
                    break

    @staticmethod
    def keeps_number(a: XUnit, b: XUnit, home: XUnit) -> bool:
        """`home` 과 짝지을 것이 b 가 아니라 a 인가 — a 만 번호가 같다(아랫단위가 있으면 바꾸지 않는다)."""
        return a.seg == home.seg != b.seg and not (a.children or b.children or home.children)

    @staticmethod
    def near(u: XUnit, taken: dict[int, XUnit], tops: list[XUnit]) -> list[XUnit]:
        """짝을 못 찾은 단위의 글이 옮겨 담겼을 만한 곳 — 짝지은 윗단위의 아래(같은 조 안). 조는 바로 앞뒤 조의 짝(「제7조의2」 로 나눈 것)."""
        top = taken.get(id(u.top))
        if top is not None:
            return [x for x in top.walk() if not x.tomb and x.kind == u.kind]
        if u.kind != "Article":
            return []
        line = [x for x in tops if x.kind == "Article" and not x.tomb]
        i = next(k for k, x in enumerate(line) if x is u)
        beside = [taken.get(id(x)) for x in (*line[max(0, i - 1):i], *line[i + 1:i + 2])]
        return [x for b in beside if b is not None for x in b.walk() if not x.tomb and x.kind in ("Article", "Paragraph") and x.text]


def match(old: XDoc, new: XDoc) -> Matching:
    """두 버전의 같은 조문을 짝짓는다."""
    return _Matcher(old, new).run()


def _alike(a: str, b: str) -> float:
    """두 글의 닮음 — 글자 바이그램의 Dice 계수(가중치 없이)."""
    p, q = _grams(a), _grams(b)
    total = sum(p.values()) + sum(q.values())
    return 2 * sum((p & q).values()) / total if total else 0.0


def _ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0.0


# ── 글의 차이 ────────────────────────────────────────────────────────────────
_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[가-힣]+|[A-Za-z]+|\s+|[^\w\s]|\w")


def _opcodes(a: str, b: str) -> tuple[list[tuple[str, int, int]], list[tuple[str, int, int]], list[tuple]]:
    """두 글의 낱말을 맞춘 것(difflib 의 opcodes). 숫자는 값이 달라도 같은 낱말로 본다 — 「5년 …, 3년 …」 → 「7년 …, 5년 …」 에서 5년끼리 맞으면
    앞뒤의 값이 엇갈린다. 빈칸은 기준점으로 삼지 않는다 — 가운데 빈칸끼리 맞으면 바뀐 곳이 잘게 어긋난다."""
    ta, tb = ([(m.group(0), m.start(), m.end()) for m in _TOKEN.finditer(t)] for t in (a, b))
    ka, kb = (["#" if x[0][0].isdigit() else x[0] for x in t] for t in (ta, tb))
    return ta, tb, difflib.SequenceMatcher(str.isspace, ka, kb, autojunk=False).get_opcodes()


def text_diff(old: str, new: str) -> list[tuple[str, str]]:
    """바뀐 곳을 표시한 글 — `[("same", …), ("del", …), ("ins", …)]`. 개정 표시는 뺀다. 화면과 안내문이 쓴다."""
    a, b = plain(old), plain(new)
    ta, tb, ops = _opcodes(a, b)
    out: list[tuple[str, str]] = []

    def put(kind: str, text: str) -> None:
        if text:
            if out and out[-1][0] == kind:
                out[-1] = (kind, out[-1][1] + text)
            else:
                out.append((kind, text))

    for op, i1, i2, j1, j2 in ops:
        if op == "equal":
            for x, y in zip(ta[i1:i2], tb[j1:j2], strict=True):
                if x[0] == y[0]:
                    put("same", x[0])
                else:                                            # 값만 다른 숫자
                    put("del", x[0])
                    put("ins", y[0])
        else:
            put("del", a[ta[i1][1]:ta[i2 - 1][2]] if i2 > i1 else "")
            put("ins", b[tb[j1][1]:tb[j2 - 1][2]] if j2 > j1 else "")
    return out


def _span_map(old: str, new: str):
    """앞 글의 자리 [s, e) 가 새 글의 어디에 해당하나(낱말 단위로) — 바뀐 덩어리 안이면 그 덩어리 전체."""
    ta, tb, ops = _opcodes(old, new)

    def where(s: int, e: int) -> tuple[int, int]:
        lo, hi = None, None
        for op, i1, i2, j1, j2 in ops:
            if i1 == i2:
                continue
            a0, a1 = ta[i1][1], ta[i2 - 1][2]
            if a1 <= s or a0 >= e:
                continue
            if op == "equal":                                    # 낱말끼리 맞춘다(숫자는 길이가 다를 수 있다)
                hit = [k for k in range(i1, i2) if ta[k][1] < e and s < ta[k][2]]
                b0, b1 = tb[j1 + hit[0] - i1][1], tb[j1 + hit[-1] - i1][2]
            elif j2 > j1:
                b0, b1 = tb[j1][1], tb[j2 - 1][2]
            else:
                b0 = b1 = tb[j1][1] if j1 < len(tb) else len(new)
            lo = b0 if lo is None else min(lo, b0)
            hi = b1 if hi is None else max(hi, b1)
        return (lo, hi) if lo is not None else (0, 0)

    return where


# ── 문장과 말의 세기 ─────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Sentence:
    start: int
    end: int
    text: str                # 다듬은 글(`plain`)

    @property
    def proviso(self) -> bool:
        """단서인가 — 「다만, …」."""
        return bool(re.match(r"(?:다만|단)\s?,", self.text))


def sentences(text: str) -> list[Sentence]:
    """문장으로 나눈다 — 한글 뒤의 마침표와 빈칸에서(날짜 「2027. 1. 4.」 의 점은 숫자 뒤라 나뉘지 않는다). 괄호 안(「(…을 말한다. 이하 같다)」)에서는
    나누지 않는다 — 괄호의 짝이 맞지 않는 글이면 괄호를 보지 않는다."""
    cuts = list(re.finditer(r"(?<=[가-힣)\"”」]\.)\s+", text))
    if cuts and "(" in text and text.count("(") == text.count(")"):
        cuts = [m for m in cuts if text.count("(", 0, m.start()) <= text.count(")", 0, m.start())]
    out, a = [], 0
    for m in [*cuts, None]:
        b = m.start() if m else len(text)
        s = plain(text[a:b])
        if s:
            out.append(Sentence(a, b, s))
        a = m.end() if m else b
    return out


_EXEMPT = re.compile(r"(?:아니할|않을|아니하여도 될|제외할|생략할|면제할|갈음할)\s?수\s?있|(?:적용|포함|산입)하지\s?(?:아니한|않는)|제외한다|그러하지\s?아니하다"
                     r"|(?:아니하여도|않아도)\s?된다")
_MAY = re.compile(r"수\s?있(?:다|으며|고)")
_EFFORT = re.compile(r"노력(?:하여야|해야)")
_BAN = re.compile(r"(?:아니|안)\s?(?:된다|되며)|(?:지|수)\s?(?:못한다|없다|없으며)|금지(?:한다|된다)|삼가야")
_DUTY = re.compile(r"[가-힣]야\s?(?:한다|하며|하고|하되|함)(?![가-힣])|의무(?:를|가)\s?(?:진다|부담한다|있다)")
_DEFINE = re.compile(r"말한다\.?$|(?:으로|로)\s?본다\.?$|다음과\s?같다\.?$")
_STATE = re.compile(r"(?:다|함|음)\.?$")
_RANK = {"exempt": 0, "may": 0, "effort": 1, "state": 2, "duty": 2}


def _bare(sentence: str) -> str:
    """술어를 볼 글 — 따옴표 · 낫표 안의 이름과 괄호 안의 덧말(「(제5호는 제외한다)」)을 뺀 것."""
    s = re.sub(r'"[^"]*"|「[^」]*」', "", sentence)
    for _ in range(3):
        s = re.sub(r"\([^()]*\)", "", s)
    return s


def modality(sentence: str) -> str | None:
    """문장의 말의 세기 — exempt(면제) · may(재량) · effort(노력) · duty(의무와 금지) · define(정의) · state(서술). 술어가 없는 말(「…에 관한 사항」)은 None."""
    s = _bare(sentence)
    tail = s[-45:]                                               # 술어는 문장 끝에 있다 — 앞의 꾸미는 말(「할 수 있는 자는」)을 술어로 보지 않는다
    for name, rx in (("exempt", _EXEMPT), ("effort", _EFFORT), ("duty", _BAN), ("duty", _DUTY), ("may", _MAY)):
        if rx.search(tail):
            return name
    if _DEFINE.search(s):
        return "define"
    return "state" if _STATE.search(s) else None


def _cut(text: str, n: int = 40) -> str:
    return text if len(text) <= n else text[:n].rstrip() + "…"


def _duties(sentence: str) -> list[str]:
    """문장 안의 의무 술어 — 「…하여야 하고, …하여야 한다」 는 둘이다."""
    return _DUTY.findall(_bare(sentence))


def _sentence_pairs(old: str, new: str) -> tuple[list[tuple[Sentence, Sentence]], list[Sentence], list[Sentence]]:
    """두 글의 문장을 차례를 지키며 짝짓는다 → (짝, 없어진 문장, 새 문장)."""
    a, b = sentences(old), sentences(new)
    if len(a) == len(b) == 1:
        return [(a[0], b[0])], [], []
    sim = [[_alike(p.text, q.text) for q in b] for p in a]
    best = [[0.0] * (len(b) + 1) for _ in range(len(a) + 1)]
    gain = lambda i, j: sim[i][j] - 0.35 + (0.02 if a[i].proviso == b[j].proviso else -0.1)      # noqa: E731
    for i in range(len(a) - 1, -1, -1):
        for j in range(len(b) - 1, -1, -1):
            g = gain(i, j)
            best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + g if g > 0 else 0.0)
    pairs, i, j = [], 0, 0
    while i < len(a) and j < len(b):
        g = gain(i, j)
        if g > 0 and best[i][j] == best[i + 1][j + 1] + g:
            pairs.append((a[i], b[j]))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    pa, pb = {x.start for x, _ in pairs}, {y.start for _, y in pairs}
    return pairs, [s for s in a if s.start not in pa], [s for s in b if s.start not in pb]


# ── 자구: 뜻이 같은 말 ───────────────────────────────────────────────────────
_SAME_WORDS = [(re.compile(p), r) for p, r in (
    (r"(?:경우|때)(?:에는|에|는)?(?=[\s,.]|$)", "경우"),
    (r"아니하(?:는|다|여|며|고|면|였)", "않"), (r"아니한다", "않는다"), (r"않(?:는|다|아|으며|고|으면|았)(?!다)", "않"),
    (r"하여야", "해야"), (r"되어야", "돼야"), (r"하였", "했"), (r"되었", "됐"), (r"(?<=[가-힣])하여(?=[\s,])", "해"),
    (r"에\s?(?:의하여|의거하여|의해|따라서)", "에 따라"), (r"에\s?(?:의한|의거한)", "에 따른"),
    (r"당해", "해당"), (r"금번", "이번"), (r"익월", "다음 달"), (r"익영업일", "다음 영업일"), (r"(?<![가-힣])동(?=\s?(?:조|항|호|법|규정|기준|지침)(?![가-힣]))", "같은"),
    (r"(?<=[가-힣])(?:과|와)(?=\s)", " 및"),
)]


_PARTICLES = {"은": 1, "는": 1, "이": 1, "가": 1, "을": 2, "를": 2, "의": 3}


def _only_wording(a: str, b: str) -> bool:
    """뜻이 같은 말로 바꾸거나 조사만 붙이고 뗀 것인가 — 확실할 때만 True(그 밖에는 내용이 바뀐 것으로 둔다)."""
    x, y = (plain(t) for t in (a, b))
    for rx, to in _SAME_WORDS:
        x, y = rx.sub(to, x), rx.sub(to, y)
    if re.sub(r"[\s,]+", "", x) == re.sub(r"[\s,]+", "", y):
        return True
    p, q = x.split(), y.split()
    return len(p) == len(q) and all(_same_word(v.rstrip(",."), w.rstrip(",.")) for v, w in zip(p, q, strict=True))


def _same_word(v: str, w: str) -> bool:
    if v == w:
        return True
    a, b = (_PARTICLES.get(t[-1:], 0) if len(t) > 1 else 0 for t in (v, w))
    return (a and v[:-1] == w) or (b and w[:-1] == v) or (a and a == b and v[:-1] == w[:-1])


# ── ② 조문 ID ───────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Change:
    """변경 이벤트 하나 = 글이나 번호가 실제로 바뀐 조문 하나. 번호도 옮겨지고 글도 바뀌었으면 둘이다(퍼지는 방식이 다르다 — 설계 4.10)."""
    unit: str                                   # 조문 ID(문서 안의 이름)
    change_type: str                            # Added · Amended · Repealed · Renumbered
    old: str | None                             # 앞 버전에서의 자리
    new: str | None                             # 새 버전에서의 자리
    aspects: tuple[str, ...] = ()               # 비었으면 규칙으로 정하지 못했다(신설 · 개정일 때)
    req: str | None = None                      # 요건 ID
    term: str | None = None                     # 용어 ID
    old_value: float | int | None = None
    new_value: float | int | None = None
    old_label: str | None = None                # 번호 이동 · 용어의 이름
    new_label: str | None = None
    effective: str | None = None                # 이 조문에만 따로 적힌 시행일
    effective_for: str | None = None            # 그 시행일이 통하는 범위
    refers: tuple[str, ...] = ()                # 이 개정이 새로 적은 관계의 대상 — `<문서 코드>_<조문 ID>`
    note: str = ""                              # 그렇게 본 까닭
    key: str = ""                               # 이 개정 안에서의 이름 — `<조문 ID>_add|mod|del|num`, 같은 것이 여럿이면 `_mod2`, `_mod3` …


@dataclass
class VersionDiff:
    """문서 한 버전의 조문 ID 와, 앞 버전에서 바뀐 것(첫 버전이면 비어 있다)."""
    code: str
    version: str
    prev: str | None
    keys: dict[str, str]                                         # 자리 → 조문 ID
    terms: dict[tuple[str, str], str] = field(default_factory=dict)      # (정의한 자리, 이름) → 용어 ID
    reqs: dict[tuple[str, int], str] = field(default_factory=dict)       # (적은 자리, 글 안의 시작) → 요건 ID
    matching: Matching = field(default_factory=Matching)
    changes: list[Change] = field(default_factory=list)
    label: str | None = None                                     # 개정의 이름 — 문서를 올리는 사람이 넣는다
    effective: str | None = None                                 # 시행일 — 부칙에서 읽은 것. 사람이 넣은 것이 있으면 그것
    by_person: bool = False                                      # 이름이나 시행일을 사람이 넣었다
    notes: list[str] = field(default_factory=list)

    @property
    def rev_key(self) -> str:
        """개정의 이름(그래프의 이름에 쓴다)."""
        return f"rev_{self.code}_{re.sub(r'[^0-9A-Za-z]', '', self.version)}"

    def given(self, label: str | None, effective: str | None) -> None:
        """사람이 넣은 개정의 이름과 시행일 — 글에서 읽은 것보다 앞선다. 둘이 다르면 메모로 남긴다."""
        if effective and self.effective and effective != self.effective:
            self.notes.append(f"부칙에서 읽은 시행일({self.effective})과 입력한 시행일({effective})이 다릅니다")
        self.label, self.effective, self.by_person = label or self.label, effective or self.effective, True


_KEY_OF = {"Added": "add", "Amended": "mod", "Repealed": "del", "Renumbered": "num"}


def _named(changes: list[Change]) -> list[Change]:
    """이벤트마다 이름을 붙인다 — 순번이 아니라 조문 ID 와 유형으로 지어, 규칙을 고쳐 다시 비교해도 같은 이벤트는 같은 이름이다."""
    seen: Counter = Counter()
    out = []
    for c in changes:
        base = f"{c.unit}_{_KEY_OF[c.change_type]}"
        seen[base] += 1
        out.append(replace(c, key=base if seen[base] == 1 else f"{base}{seen[base]}"))
    return out


def _carry_keys(new: XDoc, m: Matching, prev: dict[str, str], used: set[str]) -> dict[str, str]:
    """새 버전의 자리 → 조문 ID. 짝지은 것은 앞 버전의 ID, 새 조문은 윗단위의 ID + 자리 조각(이미 쓴 이름이면 `v2`, `v3` …)."""
    keys: dict[str, str] = {}
    taken = {prev[p.old] for p in m.pairs.values()}
    for u in new.all_units:                                      # 윗단위가 먼저 나온다
        p = m.pairs.get(u.addr)
        if p is not None:
            keys[u.addr] = prev[p.old]
            continue
        base = u.addr if u.parent is None else keys[u.parent.addr] + u.addr[len(u.parent.addr):]
        key, n = base, 1
        while key in used or key in taken:
            n += 1
            key = f"{base}v{n}"
        keys[u.addr] = key
        taken.add(key)
    return keys


def _fresh(taken: set[str], head: str) -> str:
    n = 1
    while f"{head}{n}" in taken:
        n += 1
    taken.add(f"{head}{n}")
    return f"{head}{n}"


@dataclass
class _Side:
    """비교하는 한쪽 — 추출한 것을 자리로 찾기 쉽게."""
    ex: Extraction
    diff: VersionDiff

    def __post_init__(self):
        self.doc = self.ex.doc
        self.defs: dict[str, list[TermDef]] = {}
        self.reqs: dict[str, list[Req]] = {}
        self.cites: dict[str, list] = {}
        self.uses: dict[str, list] = {}
        self.mentions: dict[str, list] = {}
        for rows, into, at in ((self.ex.defs, self.defs, "unit"), (self.ex.reqs, self.reqs, "unit"), (self.ex.cites, self.cites, "src"),
                               (self.ex.uses, self.uses, "unit"), (self.ex.mentions, self.mentions, "unit")):
            for r in rows:
                into.setdefault(getattr(r, at), []).append(r)


def _pair_terms(old: _Side, new: _Side, m: Matching) -> dict[tuple[str, str], tuple[str, str]]:
    """새 버전의 용어 → 앞 버전의 용어. 짝지은 조문 안에서 이름이 같은 것 → 같은 자리에서 이름만 바뀐 것 → 다른 조문으로 옮겨 간 정의(이름이 같은 것)."""
    out: dict[tuple[str, str], tuple[str, str]] = {}
    left_old = {(d.unit, d.label): d for d in old.ex.defs}
    left_new = {(d.unit, d.label): d for d in new.ex.defs}

    def join(n: TermDef, o: TermDef) -> None:
        out[(n.unit, n.label)] = (o.unit, o.label)
        del left_new[(n.unit, n.label)], left_old[(o.unit, o.label)]

    source = {n: p.old for n, p in m.pairs.items() if p.how != "deleted"} | m.lifted | {n: o for o, n in m.sunk.items()}
    for n_addr, ds in new.defs.items():
        o_addr = source.get(n_addr)
        if o_addr is None:
            continue
        for d in ds:
            if (o_addr, d.label) in left_old:
                join(d, left_old[(o_addr, d.label)])
        rest_new = [d for d in ds if (d.unit, d.label) in left_new]
        rest_old = [d for d in old.defs.get(o_addr, []) if (d.unit, d.label) in left_old]
        if rest_new and rest_old:
            where = _span_map(old.doc.by_addr[o_addr].text, new.doc.by_addr[n_addr].text)
            alone = len(rest_new) == len(rest_old) == 1
            cands = []
            for o in rest_old:                                    # 이름이 닮은 것이 먼저고, 글의 같은 자리에 있는 것이 그다음이다
                a, b = where(o.start, o.end)
                for d in rest_new:
                    here = d.start < b and a < d.end
                    s = _ratio(d.label.replace(" ", ""), o.label.replace(" ", "")) + (0.25 if here else 0.0)
                    if s >= 0.5 or (alone and (here or d.how == o.how == "definition")):
                        cands.append((s, o.start, d.start, d, o))
            for _, _, _, d, o in sorted(cands, key=lambda x: (-x[0], x[1], x[2])):
                if (d.unit, d.label) in left_new and (o.unit, o.label) in left_old:
                    join(d, o)
    for d in list(left_new.values()):
        same = [o for o in left_old.values() if o.label == d.label]
        if len(same) == 1:
            join(d, same[0])
    return out


def _pair_reqs(old: _Side, new: _Side, m: Matching) -> dict[tuple[str, int], tuple[str, int]]:
    """새 버전의 요건 → 앞 버전의 요건. 짝지은 조문 안에서, 글의 같은 자리에 있는 숫자끼리(값이 같다고 잇지 않는다 — 「5년 … 5년」 의 앞만 바뀔 수 있다)."""
    out: dict[tuple[str, int], tuple[str, int]] = {}
    source = {n: p.old for n, p in m.pairs.items() if p.how != "deleted"} | m.lifted | {n: o for o, n in m.sunk.items()}
    for n_addr, news in new.reqs.items():
        olds = old.reqs.get(source.get(n_addr, ""), [])
        if not olds:
            continue
        where = _span_map(old.doc.by_addr[olds[0].unit].text, new.doc.by_addr[n_addr].text)
        cands = []
        for i, o in enumerate(olds):
            a, b = where(o.start, o.end)
            for j, n in enumerate(news):
                over = min(b, n.end) - max(a, n.start)
                alike = (o.kind == n.kind) + (o.unit_of == n.unit_of)
                if over > 0:
                    cands.append((over / max(1, n.end - n.start) + alike, i, j))
        gone, done = set(), set()
        for _, i, j in sorted(cands, key=lambda x: (-x[0], x[1], x[2])):
            if i not in gone and j not in done:
                gone.add(i)
                done.add(j)
                out[(n_addr, news[j].start)] = (olds[i].unit, olds[i].start)
        rest_o = [o for i, o in enumerate(olds) if i not in gone]
        rest_n = [n for j, n in enumerate(news) if j not in done]
        for o in rest_o:                                          # 문장을 고쳐 써서 자리가 어긋난 것 — 종류와 단위가 같은 것이 하나씩만 남았으면 잇는다
            same_n = [n for n in rest_n if (n.kind, n.unit_of) == (o.kind, o.unit_of)]
            same_o = [x for x in rest_o if (x.kind, x.unit_of) == (o.kind, o.unit_of)]
            if len(same_n) == 1 and len(same_o) == 1:
                out[(n_addr, same_n[0].start)] = (o.unit, o.start)
    # 합쳐지거나 나뉜 조문을 따라간 숫자 — 값과 단위가 같은 것
    left = {(r.unit, r.start): r for r in old.ex.reqs}
    for k in out.values():
        left.pop(k, None)
    for o_addr, n_addr in (*m.merged.items(), *((o, n) for n, o in m.split.items())):
        for r in new.reqs.get(n_addr, []):
            hit = next((k for k, q in left.items() if k[0] == o_addr and (q.kind, q.value, q.unit_of, q.direction) == (r.kind, r.value, r.unit_of, r.direction)), None)
            if hit is not None and (r.unit, r.start) not in out:
                out[(r.unit, r.start)] = hit
                del left[hit]
    return out


# ── ③ 변경 이벤트 ────────────────────────────────────────────────────────────
_SCOPE_TITLE = re.compile(r"적용\s?(?:범위|대상)")
_LIST_HEAD = re.compile(r"다음\s?각\s?[호목]|다음의?\s?(?:사항|각)|아래\s?각")
# 늘어놓은 것이 지킬 내용인가(「다음 각 호의 사항을 · 행위를 · 각 호를」) — 사람이나 대상(「다음 각 호의 자 · 상품」)이면 그 호는 의무가 아니다
_LIST_OF_ACTS = re.compile(r"각\s?[호목]\s?(?:의\s?(?:어느\s?하나에\s?해당(?:하는|되는)\s?)?(?:사항|내용|행위|조치|업무|기준|요건|절차|방법|원칙|의무|정보|서류|자료|항목|구분|방식|바(?:에|와|를))"
                           r"|를|을|와\s?같이|에\s?따(?:라|른))|다음의?\s?(?:사항|내용)")
_NOT_ACT = re.compile(r"(?:이다|같다|본다|말한다|따른다|준용한다|시행한다|적용한다|의한다|한한다)\.?$")


class _Events:
    """한 버전의 변경 이벤트를 만든다. `key_at(문서, 이 문서의 버전, 자리)` = 인용이 가리킨 조문의 ID, `term_at` = 쓴 용어의 ID."""

    def __init__(self, old: _Side, new: _Side, terms: dict, reqs: dict, key_at, term_at):
        self.old, self.new, self.m = old, new, new.diff.matching
        self.pair_terms, self.pair_reqs, self.key_at, self.term_at = terms, reqs, key_at, term_at
        self.gone_terms = {(d.unit, d.label) for d in old.ex.defs} - set(terms.values())
        self.gone_reqs = {(r.unit, r.start) for r in old.ex.reqs} - set(reqs.values())
        self.notes = new.diff.notes
        self.shape_only = 0

    # ── 한 조문의 글에서 읽는 것 ──
    def intro_of(self, u: XUnit) -> tuple[str | None, bool]:
        """술어가 없는 호 · 목의 말의 세기 — 그것을 늘어놓은 윗단위의 문장에서 물려받는다. 둘째 값 = 늘어놓은 것이 지킬 내용(사항 · 행위)인가."""
        for up in u.ancestors():
            ss = sentences(up.text)
            listing = [s for s in ss if _LIST_HEAD.search(s.text) or re.search(r"각\s?[호목]", s.text)]
            for s in listing or ss[-1:]:
                mode = modality(s.text)
                if mode:
                    return mode, bool(_LIST_OF_ACTS.search(s.text)) or not listing
        return None, False

    def is_duty(self, u: XUnit, doc: XDoc, only: list[Sentence] | None = None) -> str | None:
        """의무를 새로 두는 글인가 → 그 근거 문구. 상위 문장이 의무인 호 · 목도 의무다(아랫단위를 늘어놓기만 하는 머리는 아니다)."""
        ss = sentences(u.text) if only is None else only
        modes = [(s, modality(s.text)) for s in ss]
        for s, mode in modes:
            if mode in ("duty", "effort") or (mode == "state" and doc.internal and not _NOT_ACT.search(s.text)):
                return s.text[-24:]
        if only is None and ss and all(mode is None for _, mode in modes) and not (_LIST_HEAD.search(u.text) and u.children):
            mode, acts = self.intro_of(u)
            if mode in ("duty", "effort") and acts:
                return "윗단위가 의무로 늘어놓은 것"
        return None

    def refers(self, n: XUnit, o: XUnit | None) -> tuple[str, ...]:
        """이 개정이 새로 적은 관계의 대상(조문) — 앞 버전의 같은 조문에 이미 있던 관계와, 자기 윗단위 · 아랫단위를 가리킨 것(「제2호에 해당하는 …」)은 뺀다."""
        def of(side: _Side, u: XUnit) -> dict[tuple[str, str], None]:
            kin = {x.addr for x in (*u.ancestors(), *u.walk())}
            return dict.fromkeys((c.rel, f"{c.doc}_{self.key_at(c.doc, side.doc.version, c.dst)}") for c in side.cites.get(u.addr, [])
                                 if c.status == "ok" and c.dst is not None and not (c.doc == side.doc.code and c.dst in kin))
        had = of(self.old, o) if o is not None else {}
        return tuple(dict.fromkeys(y for rel, y in of(self.new, n) if (rel, y) not in had))

    def swapped(self, side: _Side, u: XUnit, names: dict[str, str]) -> str:
        """인용을 가리킨 조문의 ID 로, 이름이 바뀐 용어를 용어 ID 로 갈아 끼운 글 — 이것이 같으면 가리키는 것은 그대로다."""
        spans: list[list] = []                                   # [시작, 끝, 가리킨 조문들] — 「제1호부터 제3호까지」 는 한 자리가 여럿을 가리킨다
        for c in sorted(side.cites.get(u.addr, []), key=lambda c: (c.start, c.end)):
            if c.status == "ok" and c.dst is not None:
                name = f"{c.doc}:{self.key_at(c.doc, side.doc.version, c.dst)}"
                if spans and c.start < spans[-1][1]:
                    spans[-1][1] = max(spans[-1][1], c.end)
                    spans[-1][2].append(name)
                else:
                    spans.append([c.start, c.end, [name]])
        text = u.text
        for a, b, names_ in reversed(spans):
            text = text[:a] + "«" + ",".join(names_) + "»" + text[b:]
        for label in sorted(names, key=len, reverse=True):
            text = text.replace(label, f"«{names[label]}»")
        return text

    def renamed_in(self, o: XUnit, n: XUnit) -> tuple[dict[str, str], dict[str, str]]:
        """두 글이 함께 쓰는 용어 가운데 이름이 바뀐 것 — (옛 이름 → 용어 ID, 새 이름 → 용어 ID)."""
        def names(side: _Side, u: XUnit) -> dict[str, str]:
            # 정의된 이름이 아니라 이 글에 적힌 말로 — 용어의 이름이 바뀌었어도 이 글은 옛 이름을 그대로 쓰고 있을 수 있다
            return {f"{x.doc}:{self.term_at(x.doc, side.doc.version, x.home, x.label)}": u.text[x.start:x.end] for x in side.uses.get(u.addr, [])}
        a, b = names(self.old, o), names(self.new, n)
        both = [k for k in a if k in b and a[k] != b[k]]
        return {a[k]: k for k in both}, {b[k]: k for k in both}

    # ── 개정의 성격 ──
    def amended(self, o: XUnit, n: XUnit, key: str) -> list[Change]:
        """글이 바뀐 조문 하나 → 변경 이벤트(값이나 용어가 둘 넘게 바뀌었으면 하나씩 더)."""
        found: dict[str, str] = {}                                # 성격 → 까닭
        names_o, names_n = self.renamed_in(o, n)
        a_text, b_text = self.swapped(self.old, o, names_o), self.swapped(self.new, n, names_n)
        same_ref = squeeze(a_text) == squeeze(b_text)
        wording = same_ref or _only_wording(a_text, b_text)
        if not wording and o.text and n.text and _alike(o.text, n.text) < LOW_SIM:
            terms = self.term_changes(o, n, False)                # 글을 새로 썼다 — 문장끼리 비교해 얻은 성격은 믿을 수 없다. 용어의 정의만 본다
            aspects = tuple(a for a in ASPECT_ORDER if any(a in t["aspects"] for t in terms))
            return [Change(key, "Amended", o.addr, n.addr, aspects, refers=self.refers(n, o), **self.term_fields(next(iter(terms), None)),
                           note=" · ".join(("글을 거의 새로 씀(사람이 확인)", *(t["note"] for t in terms))))]
        pairs, gone, fresh = _sentence_pairs(o.text, n.text)
        gone, fresh, also = self.moved_text(o, n, gone, fresh)   # also = 어휘에 맞는 성격이 없어 까닭에만 적는 것
        terms, reqs = self.term_changes(o, n, wording), self.req_changes(o, n)
        for t in terms[:1]:                                       # 둘째 용어부터는 이벤트를 따로 만든다
            for a in t["aspects"]:
                found[a] = t["note"]
        changed_reqs = [r for r in reqs if r["how"] == "changed"]
        if changed_reqs:
            found["ValueChanged"] = "값: " + ", ".join(r["note"] for r in changed_reqs)
        if not wording:
            for a, b in pairs:
                x, y = modality(a.text), modality(b.text)
                if x in _RANK and y in _RANK and _RANK[x] < _RANK[y]:
                    found["DutyStrengthened"] = f"「…{a.text[-16:]}」 → 「…{b.text[-16:]}」"
                elif x in _RANK and y in _RANK and _RANK[x] > _RANK[y]:
                    also.append(f"의무가 느슨해짐: 「…{a.text[-16:]}」 → 「…{b.text[-16:]}」")
                elif len(_duties(b.text)) > len(_duties(a.text)):  # 「…하여야 한다」 → 「…하여야 하고, …하여야 한다」
                    put_in = max((t for k, t in text_diff(a.text, b.text) if k == "ins"), key=len, default="")
                    found["DutyAdded"] = "문장에 의무가 덧붙음: 「" + re.sub(r"^\s*(?:하고|하며|하되)[,\s]*", "", put_in).strip()[:60] + "」"
            duty = self.is_duty(n, self.new.doc, fresh) if fresh else None
            if duty:
                found["DutyAdded"] = f"새 문장: 「…{duty}」"
            exc = self.exception_removed(o, n, gone)
            if exc:
                found["ExceptionRemoved"] = exc
            also += [f"단서가 새로 붙음: 「{_cut(s.text)}」" for s in fresh if s.proviso or modality(s.text) == "exempt"]
            scopes = [{x.key: x.text for x in s.mentions.get(u.addr, []) if x.kind == "scope"} for s, u in ((self.old, o), (self.new, n))]
            if set(scopes[0]) != set(scopes[1]):                    # 견주는 것은 열쇠로, 적는 것은 글에 나온 말로
                found["ScopeChanged"] = "적용 범위: " + " → ".join(", ".join(t for _, t in sorted(x.items())) or "없음" for x in scopes)
            elif any(_SCOPE_TITLE.search(u.title) for u in (n, *n.ancestors())):
                found["ScopeChanged"] = "적용 범위를 정한 조의 글이 바뀜"
            roles = [{x.key for x in s.mentions.get(u.addr, []) if x.kind == "role" and x.subject} for s, u in ((self.old, o), (self.new, n))]
            if roles[0] and roles[1] and roles[0] != roles[1]:
                found["RoleChanged"] = f"주체: {', '.join(sorted(roles[0]))} → {', '.join(sorted(roles[1]))}"
        if not found and wording:
            found["WordingOnly"] = ("제목만 바뀜" if squeeze(o.text) == squeeze(n.text) else
                                    "가리키는 조문과 용어는 그대로이고 번호 · 이름만 바뀜" if same_ref else "뜻이 같은 말로 바뀜")
        new_reqs = [r for r in reqs if r["how"] == "added"]
        if new_reqs and "DutyAdded" not in found and not wording:          # 있던 문장에 숫자가 새로 들어갔다 — 옛 값이 없는 값 변경
            found["ValueChanged"] = " · ".join(x for x in (found.get("ValueChanged"), "새로 정한 값: " + ", ".join(r["note"] for r in new_reqs)) if x)
            changed_reqs += new_reqs
            new_reqs = []
        lost = [r["note"] for r in reqs if r["how"] == "gone"]
        note = " · ".join(dict.fromkeys((*found.values(), *also))) or "성격을 규칙으로 정하지 못함"
        if lost and not wording:
            note += f" · 없어진 숫자: {', '.join(lost)}"
        base = Change(key, "Amended", o.addr, n.addr, tuple(a for a in ASPECT_ORDER if a in found), refers=self.refers(n, o), note=note)
        first_term, first_req = next(iter(terms), None), next(iter(changed_reqs), None)
        out = [replace(base, **self.term_fields(first_term), **self.req_fields(first_req or next(iter(new_reqs), None)))]
        for t in terms[1:]:
            out.append(Change(key, "Amended", o.addr, n.addr, t["aspects"], note=t["note"], **self.term_fields(t)))
        for r in changed_reqs[1:]:
            out.append(Change(key, "Amended", o.addr, n.addr, ("ValueChanged",), note="값: " + r["note"], **self.req_fields(r)))
        return out

    def moved_text(self, o: XUnit, n: XUnit, gone: list[Sentence], fresh: list[Sentence]) -> tuple[list[Sentence], list[Sentence], list[str]]:
        """없어진 문장과 새 문장에서, 다른 조문으로 나뉘어 간 것과 다른 조문에서 합쳐져 온 것을 뺀다 → (없어진, 새, 그 까닭)."""
        came = [self.old.doc.by_addr[a] for a, t in self.m.merged.items() if t == n.addr]
        left = [self.new.doc.by_addr[a] for a, f in self.m.split.items() if f == o.addr]

        def held(s: Sentence, us: list[XUnit]) -> bool:
            g = _grams(s.text)
            return any(sum((g & _grams(u.text)).values()) >= PART_MIN * sum(g.values()) for u in us)
        why = [f"{cite_label(u)} 의 글이 합쳐짐" for u in came] + [f"글의 일부가 다른 조문으로 나뉨: {cite_label(u)}" for u in left]
        return [s for s in gone if not held(s, left)], [s for s in fresh if not held(s, came)], why

    @staticmethod
    def term_fields(t: dict | None) -> dict:
        return {} if t is None else {"term": t["key"], "old_label": t["old"], "new_label": t["new"]}

    @staticmethod
    def req_fields(r: dict | None) -> dict:
        return {} if r is None else {"req": r["key"], "old_value": r["old"], "new_value": r["new"]}

    def term_changes(self, o: XUnit, n: XUnit, wording: bool) -> list[dict]:
        """이 조문이 정의한 용어 가운데 뜻이나 이름이 바뀐 것, 새로 생긴 것."""
        out = []
        for d in self.new.defs.get(n.addr, []):
            key = self.new.diff.terms[(d.unit, d.label)]
            was = self.pair_terms.get((d.unit, d.label))
            if was is None:
                out.append({"key": key, "aspects": ("TermAdded",), "old": None, "new": None, "note": f"새 용어 「{d.label}」"})
                continue
            if was[0] != o.addr:
                continue                                          # 다른 조문에서 옮겨 온 정의
            old = next(x for x in self.old.defs[o.addr] if x.label == was[1])
            renamed, meant = old.label != d.label, not wording and squeeze(definiens(o.text, old)) != squeeze(definiens(n.text, d))
            moved = not wording and old.scope != d.scope
            aspects = (*(("TermChanged",) if meant or moved else ()), *(("TermRenamed",) if renamed else ()))
            if aspects:
                what = " · ".join(x for x, on in (("뜻", meant), ("통하는 범위", moved)) if on)
                note = " · ".join(x for x in (f"용어 이름: {old.label} → {d.label}" if renamed else "", f"용어 「{d.label}」 의 {what}" if what else "") if x)
                out.append({"key": key, "aspects": aspects, "old": old.label if renamed else None, "new": d.label if renamed else None, "note": note})
        for d in self.old.defs.get(o.addr, []):
            if (d.unit, d.label) in self.gone_terms:
                out.append({"key": self.old.diff.terms[(d.unit, d.label)], "aspects": ("TermChanged",), "old": d.label, "new": None,
                            "note": f"용어 「{d.label}」 의 정의가 없어짐"})
        return sorted(out, key=lambda t: t["aspects"] == ("TermAdded",))      # 있던 용어의 변경이 먼저

    def req_changes(self, o: XUnit, n: XUnit) -> list[dict]:
        """이 조문의 숫자 가운데 바뀐 것(값 · 단위 · 방향), 새로 생긴 것, 없어진 것."""
        out = []
        olds = {(r.unit, r.start): r for r in self.old.reqs.get(o.addr, [])}
        for r in self.new.reqs.get(n.addr, []):
            key = self.new.diff.reqs[(r.unit, r.start)]
            was = self.pair_reqs.get((r.unit, r.start))
            if was is None:
                out.append({"key": key, "how": "added", "old": None, "new": r.value, "note": f"{r.text}"})
            elif was in olds:
                q = olds[was]
                if (q.value, q.unit_of, q.direction) != (r.value, r.unit_of, r.direction):
                    out.append({"key": key, "how": "changed", "old": q.value, "new": r.value, "note": f"{q.text} → {r.text}"})
        out += [{"key": self.old.diff.reqs[k], "how": "gone", "old": r.value, "new": None, "note": r.text} for k, r in olds.items() if k in self.gone_reqs]
        return out

    def exception_removed(self, o: XUnit, n: XUnit, gone: list[Sentence]) -> str | None:
        """단서가 지워졌거나, 단서가 늘어놓은 예외(호 · 목)가 지워졌다."""
        for s in gone:
            if s.proviso or modality(s.text) == "exempt":
                return f"단서 삭제: 「{_cut(s.text)}」"
        listing = [s for s in sentences(o.text) if (s.proviso or modality(s.text) == "exempt") and re.search(r"각\s?[호목]", s.text)]
        if listing:
            alive = {p.old for p in self.m.pairs.values() if p.how != "deleted"}
            lost = [c for c in o.children if not c.tomb and c.addr not in alive]
            if lost:
                return "예외 삭제: " + ", ".join(cite_label(c) for c in lost[:4])
        return None

    # ── 전체 ──
    def run(self) -> list[Change]:
        out: list[Change] = []
        keys_n, keys_o = self.new.diff.keys, self.old.diff.keys
        deleted = {p.old for p in self.m.pairs.values() if p.how == "deleted"}
        paired = {p.old for p in self.m.pairs.values() if p.how != "deleted"}
        for n in self.new.doc.units:
            p = self.m.pairs.get(n.addr)
            if p is None:
                if n.addr not in self.m.lifted:
                    out += self.added(n, keys_n[n.addr])
                continue
            o = self.old.doc.by_addr[p.old]
            body = next((x for x in n.children if self.m.lifted.get(x.addr) == o.addr), n)        # 본문이 제1항으로 옮겨 갔으면 그 항의 글과 비교한다
            if n.addr in self.m.sunk.values():                    # 제1항이 본문이 되었으면 그 항의 이벤트로 적는다(아래) — 조의 글이 새로 생긴 것이 아니다
                if squeeze(o.title) != squeeze(n.title):
                    out.append(Change(keys_n[n.addr], "Amended", o.addr, n.addr, ("WordingOnly",), note="제목만 바뀜"))
                continue
            out += self.kept(o, n, body, keys_n[n.addr], p)
        for o in self.old.doc.units:
            if o.addr in paired:
                continue
            if o.addr in self.m.sunk:
                out += self.kept(o, self.new.doc.by_addr[self.m.sunk[o.addr]], self.new.doc.by_addr[self.m.sunk[o.addr]], keys_o[o.addr], None)
            elif o.addr in self.m.merged:
                n = self.new.doc.by_addr[self.m.merged[o.addr]]
                out.append(Change(keys_o[o.addr], "Renumbered", o.addr, n.addr, old_label=cite_label(o), new_label=cite_label(n),
                                  note=f"글이 {cite_label(n)} 에 합쳐짐"))
            elif o.top.kind == "Addendum" and o.addr not in deleted:
                if o.parent is None:
                    self.notes.append(f"앞 버전의 부칙이 새 버전에 실려 있지 않습니다(삭제로 보지 않습니다): {o.marker}")
            else:
                out.append(self.repealed(o, keys_o[o.addr]))
        self.check_tags(out)
        if self.shape_only:
            self.notes.append(f"가운뎃점 · 따옴표의 모양만 다른 조문 {self.shape_only}개는 바뀐 것으로 보지 않았습니다")
        return out

    def added(self, n: XUnit, key: str) -> list[Change]:
        body = n.top.kind != "Addendum"                           # 부칙의 숫자(「직원이 100명 미만인 회사는 …」)는 지킬 요건이 아니라 시행의 조건이다
        defs = self.new.defs.get(n.addr, [])
        reqs = [r for r in self.new.reqs.get(n.addr, []) if (r.unit, r.start) not in self.pair_reqs] if body else []
        new_defs = [d for d in defs if (d.unit, d.label) not in self.pair_terms]
        found: dict[str, str] = {}
        if new_defs:
            found["TermAdded"] = "새 용어 " + ", ".join(f"「{d.label}」" for d in new_defs)
        src = self.m.split.get(n.addr)
        if src is not None:
            found_note = f"앞 버전 {cite_label(self.old.doc.by_addr[src])} 의 글이 나뉜 것"
        else:
            duty = self.is_duty(n, self.new.doc) if body else None
            if duty and not (new_defs and modality(sentences(n.text)[0].text) in (None, "define")):
                found["DutyAdded"] = f"의무: 「…{duty}」" if not duty.startswith("윗단위") else duty
            listed = body and not duty and n.text and all(modality(x.text) is None for x in sentences(n.text)) and self.intro_of(n)[0] == "exempt"
            found_note = "윗단위가 늘어놓은 예외에 더해짐" if listed else ""
        first = next(iter(reqs), None)
        base = Change(key, "Added", None, n.addr, tuple(a for a in ASPECT_ORDER if a in found), refers=self.refers(n, None),
                      note=" · ".join(x for x in (*found.values(), found_note) if x),
                      req=self.new.diff.reqs[(first.unit, first.start)] if first else None, new_value=first.value if first else None,
                      term=self.new.diff.terms[(new_defs[0].unit, new_defs[0].label)] if new_defs else None)
        out = [base]
        for d in new_defs[1:]:
            out.append(Change(key, "Added", None, n.addr, ("TermAdded",), term=self.new.diff.terms[(d.unit, d.label)], note=f"새 용어 「{d.label}」"))
        for r in reqs[1:]:
            out.append(Change(key, "Added", None, n.addr, ("DutyAdded",) if "DutyAdded" in found else (), req=self.new.diff.reqs[(r.unit, r.start)],
                              new_value=r.value, note=f"값: {r.text}"))
        return out

    def kept(self, o: XUnit, n: XUnit, body: XUnit, key: str, p: Pair | None) -> list[Change]:
        """짝지은 조문 — 번호가 달라졌으면 번호 이동, 글이 달라졌으면 개정."""
        out = []
        a, b = cite_label(o), cite_label(body)
        if a != b:
            why = {"moved": "다른 자리로 옮겨 감"}.get(p.how if p else "", "본문이 항으로 바뀜" if body is not n else "항이 본문으로 바뀜" if p is None else "")
            out.append(Change(key, "Renumbered", o.addr, body.addr, old_label=a, new_label=b, note=why))
        if squeeze(o.text) != squeeze(body.text) or squeeze(o.title) != squeeze(n.title if o.title else ""):
            out += self.amended(o, body, key)
        elif _raw(o.text) != _raw(body.text):
            self.shape_only += 1
        return out

    def repealed(self, o: XUnit, key: str) -> Change:
        aspects, note = (), ""
        up = o.parent
        if up is not None:
            pair = next((n for n, p in self.m.pairs.items() if p.old == up.addr and p.how != "deleted"), None)
            same_text = pair is not None and squeeze(self.new.doc.by_addr[pair].text) == squeeze(up.text)
            if same_text and self.intro_of(o)[0] == "exempt":     # 윗단위의 글이 그대로면 예외가 하나 없어졌다는 사실이 여기에만 남는다
                aspects, note = ("ExceptionRemoved",), "윗단위가 늘어놓은 예외 가운데 하나가 없어짐"
        return Change(key, "Repealed", o.addr, None, aspects, note=note)

    # ── 개정 표시로 검산 ──
    def check_tags(self, changes: list[Change]) -> None:
        """새 버전에만 있는 개정 표시와 비교 결과가 어긋나는 곳을 적는다. 번호만 밀린 조문에는 표시가 붙지 않는다(설계 9.1)."""
        def tags(u: XUnit) -> set[tuple[str, str]]:
            out = set()
            for t in _TAG.finditer(u.text):
                kind, last = None, None
                for m in re.finditer(rf"{_TAG_KIND.pattern}|{_TAG_DATE.pattern}", t.group(0)):
                    if m.group(1):
                        kind = m.group(1)
                    else:
                        last = f"{m.group(2)}-{int(m.group(3)):02d}-{int(m.group(4)):02d}"
                        out.add((kind or "개정", last))
            return out

        kinds: dict[str, set[str]] = {}
        for c in changes:
            if c.new:
                kinds.setdefault(c.new, set()).add(c.change_type)
        olds = {n: self.old.doc.by_addr[p.old] for n, p in self.m.pairs.items()}
        known = {d for u in self.old.doc.units for _, d in tags(u)}
        for u in self.new.doc.units:
            fresh = {(k, d) for k, d in tags(u) - (tags(olds[u.addr]) if u.addr in olds else set()) if d not in known or d == self.new.doc.version}
            got = kinds.get(u.addr, set())
            if any(k == "신설" for k, _ in fresh) and "Added" not in got and u.addr not in self.m.lifted:
                self.notes.append(f"{cite_label(u)}: 글에는 신설로 표시되어 있는데 앞 버전의 조문과 짝지었습니다({cite_label(olds[u.addr])})" if u.addr in olds
                                  else f"{cite_label(u)}: 글에는 신설로 표시되어 있습니다")
            elif any(k == "개정" for k, _ in fresh) and not got & {"Amended", "Added"} and not any(c.addr in kinds for c in u.walk() if c is not u):
                self.notes.append(f"{cite_label(u)}: 글에는 개정으로 표시되어 있는데 바뀐 글을 찾지 못했습니다")


# ── 시행일 ───────────────────────────────────────────────────────────────────
_FROM = re.compile(r"(\d{4})\s*[년.]\s*(\d{1,2})\s*[월.]\s*(\d{1,2})\s*[일.]?\s*(?:부터|자로)")
_IN_BODY = re.compile(r"^이\s?[가-힣\s]{1,20}(?:은|는)\s.{0,40}부터\s?시행")
_ON_DAY = re.compile(r"(?:공포|제정|개정|승인|의결|발령|고시)(?:한|된|일)?\s?(?:날|일)?\s?부터\s?(?:즉시\s?)?시행")


def _effective(old: XDoc, side: _Side) -> tuple[str | None, list[tuple[str | None, str | None, str]], list[str]]:
    """새 부칙에서 읽는 시행일 → (개정의 시행일, [(그 조문의 자리, 범위, 시행일)], 읽지 못한 문장).

    새 부칙이 없으면 글이 바뀐 부칙을, 그것도 없으면(부칙이 없는 가이드라인 · 매뉴얼) 이번에 바뀐 조문 가운데 「이 …은 …부터 시행한다」 고 적은 것을 읽는다.
    """
    pairs = side.diff.matching.pairs

    def changed(u: XUnit) -> bool:
        p = pairs.get(u.addr)
        return p is None or squeeze(u.text) != squeeze(old.by_addr[p.old].text)

    addenda = [u for u in side.doc.tops if u.kind == "Addendum" and not u.tomb]
    fresh = [u for u in addenda if u.addr not in pairs] or [u for u in addenda if any(changed(x) for x in u.walk())]
    lines = [(ad, u) for ad in fresh for u in ad.walk()]
    if not lines:
        lines = [(None, u) for u in side.doc.units if u.top.kind != "Addendum" and changed(u) and _IN_BODY.search(u.text)]
    main, special, unread = None, [], []
    for ad, u in lines:
        day = re.match(r"ad(\d{4})(\d{2})(\d{2})$", ad.seg) if ad is not None else None
        for s in sentences(u.text):
            if "시행" not in s.text and "적용" not in s.text:
                continue
            m = _FROM.search(s.text)
            date = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else ("-".join(day.groups()) if day and _ON_DAY.search(s.text) else None)
            here = [c for c in side.cites.get(u.addr, []) if s.start <= c.start < s.end and c.doc == side.doc.code and c.status == "ok" and c.dst]
            scope = [x.key for x in side.mentions.get(u.addr, []) if x.kind == "scope" and s.start <= x.start < s.end]
            if s.proviso or (main is not None and (here or scope)):
                if date is None or not (here or scope):
                    unread.append(s.text)
                else:
                    special += [(c.dst, scope[0] if scope else None, date) for c in here] or [(None, scope[0], date)]
            elif date is not None and main is None:
                main = date
    return main, special, unread


# ── 문서 세트 전체 ───────────────────────────────────────────────────────────
def diff_space(got: dict[tuple[str, str], Extraction], lib: Library) -> dict[tuple[str, str], VersionDiff]:
    """문서 세트의 버전마다 조문 ID 와 변경 이벤트. 문서마다 버전의 차례로 앞 버전과 비교한다.

    조문 ID 를 모든 문서에 먼저 정한 뒤에 이벤트를 만든다 — 「새로 적은 관계」 와 「인용 번호만 바뀐 것」 은 다른 문서의 조문 ID 도 본다.
    """
    out: dict[tuple[str, str], VersionDiff] = {}
    pairs: dict[tuple[str, str], tuple[dict, dict]] = {}
    for code, vs in lib.series.items():
        used: set[str] = set()                                    # 이 문서에서 한 번이라도 쓴 조문 ID(지워진 자리는 빼고)
        used_terms: set[str] = set()
        used_reqs: set[str] = set()
        prev: XDoc | None = None
        for doc in vs:
            k = (code, doc.version)
            if prev is None:
                vd = VersionDiff(code, doc.version, None, {u.addr: u.addr for u in doc.all_units})
                side, terms, reqs = _Side(got[k], vd), {}, {}
            else:
                before = out[(code, prev.version)]
                m = match(prev, doc)
                vd = VersionDiff(code, doc.version, prev.version, _carry_keys(doc, m, before.keys, used), matching=m)
                side, was = _Side(got[k], vd), _Side(got[(code, prev.version)], before)
                terms, reqs = _pair_terms(was, side, m), _pair_reqs(was, side, m)
                vd.terms = {n: before.terms[o] for n, o in terms.items()}
                vd.reqs = {n: before.reqs[o] for n, o in reqs.items()}
            for d in side.ex.defs:
                vd.terms.setdefault((d.unit, d.label), "")
            for r in side.ex.reqs:
                vd.reqs.setdefault((r.unit, r.start), "")
            for (unit, label), name in vd.terms.items():
                if not name:
                    vd.terms[(unit, label)] = _fresh(used_terms, f"{vd.keys[unit]}_w")
            for (unit, start), name in vd.reqs.items():
                if not name:
                    vd.reqs[(unit, start)] = _fresh(used_reqs, f"{vd.keys[unit]}_q")
            used |= {vd.keys[u.addr] for u in doc.units}
            out[k], pairs[k], prev = vd, (terms, reqs), doc

    def key_at(code: str, version: str, addr: str) -> str:
        return out[(code, lib.as_of(code, version).version)].keys[addr]

    def term_at(code: str, version: str, home: str, label: str) -> str:
        return out[(code, lib.as_of(code, version).version)].terms.get((home, label), label)

    for k, vd in out.items():
        if vd.prev is None:
            continue
        old, new = _Side(got[(k[0], vd.prev)], out[(k[0], vd.prev)]), _Side(got[k], vd)
        vd.changes = _Events(old, new, *pairs[k], key_at, term_at).run()
        vd.effective, special, unread = _effective(old.doc, new)
        vd.notes += [f"부칙에 따로 적힌 시행 조건을 읽지 못했습니다(사람이 확인): 「{_cut(s, 80)}」" for s in unread]
        vd.changes = _named([_with_effective(c, special, new.doc) for c in vd.changes])
        live = len(old.doc.units)
        kept = sum(1 for p in vd.matching.pairs.values() if p.how != "deleted")
        if live >= 10 and kept < 0.3 * live:
            vd.notes.append(f"앞 버전의 조문 {live}개 가운데 {kept}개만 이어졌습니다 — 같은 문서의 개정판이 맞는지 확인하세요")
    return out


def _with_effective(c: Change, special: list[tuple[str | None, str | None, str]], doc: XDoc) -> Change:
    """부칙이 조문이나 범위를 짚어 따로 정한 시행일 — 가장 가까운 단위의 것."""
    u = doc.by_addr[c.new] if c.new is not None else None         # 삭제는 새 버전에 자리가 없다 — 범위만 짚은 시행일을 따른다
    if not special or (u is not None and u.top.kind == "Addendum"):
        return c
    for x in (u, *u.ancestors()) if u is not None else ():
        for addr, scope, date in special:
            if addr == x.addr:
                return replace(c, effective=date, effective_for=scope)
    for addr, scope, date in special:
        if addr is None:
            return replace(c, effective=date, effective_for=scope)
    return c


# ── 정답과 비교 ──────────────────────────────────────────────────────────────
LABELS = {"ids": "조문 ID", "ids_moved": "  번호·글이 바뀐 조문", "events": "변경 조문과 유형", "aspects": "변경의 성격", "values": "앞뒤의 값과 이름",
          "refers": "새로 적은 관계", "effective": "부칙의 시행일", "links": "용어·요건의 ID"}


def score(corpus, got: dict[tuple[str, str], Extraction], diffs: dict[tuple[str, str], VersionDiff]) -> dict[str, Tally]:
    """원고의 정답(`Corpus.changes` · 단위의 이름)과 비교한다 — 앞 버전이 있는 버전만. 성격은 한 조문의 이벤트를 모아서 본다."""
    out = {k: Tally() for k in LABELS}

    def add(name: str, tag: str, truth: set, mine: set) -> None:
        t = out[name]
        t.truth, t.found, t.same = t.truth + len(truth), t.found + len(truth & mine), t.same + len(truth & mine)
        t.got, t.right = t.got + len(mine), t.right + len(truth & mine)
        t.missed += [(tag, k) for k in sorted(truth - mine, key=str)]
        t.extra += [(tag, k) for k in sorted(mine - truth, key=str)]

    def anchors(d, x: XDoc) -> tuple[dict, dict]:
        """정답의 용어 · 요건 → 이 버전에서의 (자리, 이름) · (자리, 글 안의 시작). 글 안의 자리는 빈칸을 뺀 글에서 맞춘다."""
        def at(text: str, i: int) -> int:
            return len("".join(text[:i].split()))
        key = {u.key: u.addr for u in d.units}
        r = corpus.records(d)
        text = {u["key"]: u["text"] for u in r["units"]}
        terms = {t["term"]: (key[t["defined_by"].split("_", 1)[1]], t["label"]) for t in r["terms"]}
        reqs = {}
        for q in r["reqs"]:
            if q["span"]:
                addr = key[q["unit"].split("_", 1)[1]]
                want = at(text[q["unit"]], q["span"][0])
                hit = next((e for e in got[(d.code, d.version)].reqs if e.unit == addr and abs(at(x.by_addr[addr].text, e.start) - want) <= 2), None)
                if hit is not None:
                    reqs[q["req"]] = (addr, hit.start)
        return terms, reqs

    for (code, version), vd in sorted(diffs.items()):
        if vd.prev is None:
            continue
        d, tag = corpus.doc(code, version), f"{code}@{version}"
        prev = corpus.doc(code, vd.prev)
        x = got[(code, version)].doc
        head = len(code) + 1
        truth = corpus.changes(code, version)
        keys = {(u.addr, u.key) for u in d.units}
        mine = {(u.addr, vd.keys[u.addr]) for u in x.units}
        moving = {c.unit[head:] for c in truth} | {k for a, k in keys if a != k}
        add("ids", tag, keys, mine)
        add("ids_moved", tag, {k for k in keys if k[1] in moving}, {k for k in mine if k[1] in moving or k[0] in {a for a, b in keys if b in moving}})
        add("events", tag, {(c.unit[head:], c.change_type) for c in truth}, {(c.unit, c.change_type) for c in vd.changes})
        add("aspects", tag, {(c.unit[head:], c.change_type, a) for c in truth for a in c.aspects}, {(c.unit, c.change_type, a) for c in vd.changes for a in c.aspects})
        def facts(cs, cut):
            return {(c.unit[cut:], c.old_value, c.new_value) for c in cs if c.old_value is not None or c.new_value is not None} \
                | {(c.unit[cut:], c.old_label, c.new_label) for c in cs if c.old_label is not None or c.new_label is not None}
        add("values", tag, facts(truth, head), facts(vd.changes, 0))
        add("refers", tag, {(c.unit[head:], y) for c in truth for y in c.refers}, {(c.unit, y) for c in vd.changes for y in c.refers})
        day = str((d.revision or {}).get("effective") or "")
        written = " ".join(u.text for u in x.units if u.top.kind == "Addendum")
        if day and all(str(int(n)) in written for n in day.split("-")):          # 글(부칙)에 적힌 것만 — 없으면 문서를 올리는 사람이 넣는다
            add("effective", tag, {day}, {vd.effective} - {None})
        (t0, r0), (t1, r1) = anchors(prev, got[(code, vd.prev)].doc), anchors(d, x)
        was = diffs[(code, vd.prev)]
        names = {("term", k) for k in t0.keys() & t1.keys()} | {("req", k) for k in r0.keys() & r1.keys()}
        kept = {("term", k) for k in t0.keys() & t1.keys() if was.terms.get(t0[k]) == vd.terms.get(t1[k]) is not None} \
            | {("req", k) for k in r0.keys() & r1.keys() if was.reqs.get(r0[k]) == vd.reqs.get(r1[k]) is not None}
        add("links", tag, names, kept)
    return out


def report(tallies: dict[str, Tally]) -> str:
    """버전 비교의 품질 표(글)."""
    rows = ["무엇                    정답   찾음  재현   |  결과   맞음  정밀"]
    for k, label in LABELS.items():
        t = tallies[k]
        rec, pre = ("  -  " if v is None else f"{v:5.3f}" for v in (t.recall, t.precision))
        rows.append(f"{label:<{22 - sum(1 for ch in label if ord(ch) > 0x2e80)}} {t.truth:5d} {t.found:5d}  {rec}  | {t.got:5d} {t.right:5d}  {pre}")
    return "\n".join(rows)
