"""문서 변경 영향도 분석 — 글에 적힌 인용을 조문으로 푼다(인용 풀기와 관계의 종류). 설계 `docs/design/10` 6.1 의 2 · 3단계, 4.4.
DB · LLM 을 쓰지 않는다.

한 인용을 푸는 차례: ① 어느 문서인가 → ② 그 문서의 어느 조문인가 → ③ 무슨 관계인가.

① 문서 — 인용 바로 앞의 말로 정한다(가까운 것부터):
     낫표 이름(「…」) · 이 문서가 스스로 정한 약칭(「…」(이하 "표준규정"이라 한다)) · 묶음에 있는 문서의 이름과 짧은 이름 →
     「같은 법」 · 「동 규정」(바로 앞에 가리킨 문서) → 「이 규정」 · 「본 지침」(자기 문서) →
     문서 이름처럼 끝나는 낱말(「금융투자업규정 제4-19조」 — 묶음에 없으면 **묶음 밖 문서**로 남긴다) → 아무것도 없으면 자기 문서.
   문서 이름을 못 알아보면 남의 조 번호를 자기 문서에서 찾게 된다(같은 번호의 조가 있으면 틀린 관계가 생긴다) — 그래서 낱말의 끝을 본다.
   외부 규범이 회사의 내부 문서를 가리키는 일은 없다: 이름이 겹쳐도 내부 문서로 풀지 않는다.
② 조문 — `제n조(의n)제n항제n호(의n)○목` 을 왼쪽부터 읽으며 자리를 만든다. 앞이 빠진 번호는 인용한 단위의 자리에서 채운다
   (「제2항」 = 같은 조의 제2항, 「제3호」 = 같은 항의 제3호). 나열(「제2호, 제3호 또는 제4호」)과 범위(「제3조부터 제5조까지」, 「내지」)는 펼친다.
   「같은 조 · 같은 항 · 같은 호」 는 바로 앞에 푼 인용에서, 「전조 · 전항 · 전호」 는 인용한 단위의 앞자리에서 읽는다. 「각 호」 · 「단서」 · 「본문」 ·
   「전단」 · 「후단」 은 그 단위 자신이다. 번호는 **그 글을 쓴 때의 판**에서 찾는다(`Library.as_of` — 인용한 문서의 판보다 늦지 않은 마지막 판).
   「12.1」 꼴은 그 문서에 그 번호의 단위가 있을 때만, 「12. 제목」 은 낫표로 묶였을 때만 인용이다. 별표 · 별지 · 서식은 번호로 찾는다.
③ 관계 — 인용 앞뒤의 말로 정한다: 「에도 불구하고」 예외 · 「준용한다」 · 「를 적용한다」 · 「…로 보아 제n조의 기준을 지켜야」 준용 ·
   「에서 위임한」 · 「에 따라 ○○이 정하는」 위임 · 서식 머리의 「이 서식은 … 에 따른」 서식 · 그 밖은 근거이거나 인용.
   **내부 문서가 윗문서(문서 종류의 위아래 — `DOC_RANK`)의 조문을 가리키면 근거**다. 같거나 아랫문서(지침 → 서식)는 「에 따라 · 에 따른 · 에서 정한」 일 때만 근거.
   같은 문서 안의 「제n항에 따라」 는 인용으로 둔다 — 그 조문이 정한 것을 가리킬 뿐인 경우가 더 많고, 근거인지는 글의 뜻이라 규칙이 가르지 못한다
   (LLM 으로 뽑는 단계에서 다시 본다). 다만 항의 첫머리가 「제n항에 따른 …」 으로 시작하면 그 항을 이어받는 규정이라 근거로 본다.
   외부 규범끼리의 인용은 인용으로 둔다(회사가 고칠 글이 아니다 — 등급을 올리지 않는다). 조 번호 없이 문서만 가리킨 것은 문서 인용(`citesDocument`)이다.
푼 결과의 상태: `ok` · `outside`(묶음 밖 문서) · `missing`(문서는 있는데 그 번호의 조문이 없다 — 옛 번호이거나 잘못 읽은 것).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.di_split import XDoc, XUnit

_GANADA = "가나다라마바사아자차카타파하"
DOC_SUFFIXES = ("법률", "시행령", "시행규칙", "시행세칙", "규정", "규칙", "세칙", "기준", "지침", "준칙", "매뉴얼", "요령", "정관", "강령", "규준",
                "가이드라인", "유의사항", "안내서", "약관", "법", "령")
_NOT_DOC_WORDS = {"방법", "불법", "위법", "적법", "편법", "수법", "준법", "사법", "입법", "법령", "명령", "요령", "연령", "발령", "수령"}

# 「같은 조」 · 「전항」 뒤에 올 수 있는 것 — 「같은 조건」 · 「같은 조치」 · 「전조등」 을 인용으로 읽지 않는다
_AFTER_REL = r"(?=\s?제\s?\d|\s[가-하]목|에\s?따|에서|에도|에\s|의\s|[을를은는과와]\s|\s?각\s?[호목]|\s?(?:본문|단서|전단|후단)|[\s,.)]|$)"
_TOKEN = re.compile(
    r"제\s?(?P<an>\d+)(?:-(?P<am>\d+))?조(?:의\s?(?P<ab>\d+))?"
    r"|제\s?(?P<pn>\d+)항"
    r"|제\s?(?P<in>\d+)호(?:의\s?(?P<ib>\d+))?"
    rf"|(?P<sn>[{_GANADA}])목(?!적)"
    rf"|(?:같은|동)\s?(?P<same>조|항|호){_AFTER_REL}"
    rf"|전\s?(?P<prev>조|항|호){_AFTER_REL}"
    r"|\[?(?P<xw>별표|별지|서식)\s?(?:제\s?)?(?P<xn>\d+(?:-\d+)?)\s?호?(?:\s?서식)?\]?(?:의\s?[\"“][^\"”]{1,40}[\"”])?"
)
_START = re.compile(
    r"제\s?\d+(?:-\d+)?조|제\s?\d+항|제\s?\d+호"
    rf"|(?<![가-힣])[{_GANADA}]목(?!적)"
    rf"|(?:같은|(?<![가-힣])동)\s?[조항호]{_AFTER_REL}"
    rf"|(?<![가-힣])전\s?[조항호]{_AFTER_REL}"
    r"|(?<![가-힣])\[?(?:별표|별지|서식)\s?(?:제\s?)?\d+"
)
_LEVEL = {"an": 1, "pn": 2, "in": 3, "sn": 4}
_WORD_LEVEL = {"조": 1, "항": 2, "호": 3}
_KIND_AT = {1: "Article", 2: "Paragraph", 3: "Item", 4: "SubItem"}
_SUFFIX = re.compile(r"(?:\s?(?:각\s?호|각\s?목|본문|단서|전단|후단))+")
_RANGE = re.compile(r"\s?(?:부터|내지|[~∼〜])\s?")
_UPTO = re.compile(r"\s?까지")
_LIST = re.compile(r"\s?(?:,|및|또는|혹은|그리고|이나|나|와|과|ㆍ|·)\s?")
_PARTICLE = r"(?:에서|에게|에는|에도|에|의|을|를|이|가|은|는|과|와|으로|로|도|및|만|상)"
_GAP = re.compile(r"[\s(),ㆍ·]*(?:단,?\s?)?(?:[은는을를]\s?)?(?:제외|포함|한정)?(?:한다|함)?[\s(),ㆍ·]*(?:및|또는|와|과)?\s?")      # 묶음 사이에 이것뿐이면 한 나열이다
_QUOTE = re.compile(r"「([^」]{1,80})」")
_DECL = re.compile(r"\(\s?이하\s?(?:이\s?(?P<scope>편|장|절|관|조|항|호)\s?에서\s?)?[\"“”'‘’](?P<alias>[^\"“”'‘’]{1,30})[\"“”'‘’](?:\s?(?:이라고|라고|이라|라)\s?(?:한다|함)[^)]*)?\s?\)")
_QUOTED_SECTION = re.compile(r"^(\d+)\.\s+\S")
_DECIMAL = re.compile(r"(?<![\d.])(\d+(?:\.\d+){1,3})(?![\d.])(?!\s?(?:%|퍼센트|배|회|원|억|만|천|년|월|일|시간|영업일|개|명|건|점))")

_SECTION_NO = re.compile(r"(?<![\d.])(\d{1,2})\.\s?(?:항목)?(?=\s?(?:의\s|에\s|에서|을\s|를\s|과\s|와\s|[).,]))")       # 「○○ 매뉴얼」 8. 항목에 따라 — 문서 이름 바로 뒤에서만
_POINTS_AWAY = re.compile(r"\s?(?:에서\s?정한\s?(?:바에\s?)?|의\s[^.。]{0,16}?절차에\s?|에\s?)?(?:[을를]\s)?(?:따른다|따르[며고]|정한다|정하[며고])")
_PURPOSE = re.compile(r"목적으로\s?한다|목적으로\s?함")

CITE_RELS = ("basedOn", "delegatedBy", "appliesMutatis", "exceptionTo", "formFor", "cites")


@dataclass(frozen=True)
class Cite:
    src: str                 # 인용한 단위의 자리
    doc: str | None          # 대상 문서 코드(묶음 밖이면 None)
    doc_name: str            # 글에 적힌 문서 이름(자기 문서면 빈 글)
    dst: str | None          # 대상 단위의 자리(문서 인용 · 못 푼 인용이면 None)
    rel: str                 # basedOn · delegatedBy · appliesMutatis · exceptionTo · formFor · cites · citesDocument
    cited_as: str            # 글의 문구(이 대상 하나를 가리킨 조각)
    start: int
    end: int
    status: str = "ok"       # ok · outside · missing
    why: str = ""            # 관계를 정한 말
    version: str = ""        # 번호를 읽은 대상 문서의 판


@dataclass
class _Mention:
    start: int
    end: int
    code: str | None
    name: str
    strong: bool             # 낫표 이름이나 스스로 정한 약칭 — 조 번호 없이도 문서 인용으로 센다
    used: bool = False


def norm_name(s: str) -> str:
    return re.sub(r"\s+", "", s)


def looks_like_doc(name: str) -> bool:
    """문서 이름처럼 끝나는 말인가 — 뒤의 괄호(「(예시)」)는 떼고 본다."""
    w = re.sub(r"\([^)]*\)$", "", name.strip()).split()[-1:] or [""]
    w = w[0]
    return w == "영" or (w not in _NOT_DOC_WORDS and w.endswith(DOC_SUFFIXES))


class Library:
    """묶음의 문서들(판마다) — 이름으로 문서를 찾고, 글을 쓴 때의 판을 고른다."""

    def __init__(self, docs: list[XDoc], aliases: dict[str, str] | None = None):
        self.series: dict[str, list[XDoc]] = {}
        for d in docs:
            self.series.setdefault(d.code, []).append(d)
        for vs in self.series.values():
            vs.sort(key=lambda d: d.version)
        self.names: dict[str, str] = {}
        for code, vs in self.series.items():
            for d in vs:
                for n in (d.title, d.short):
                    if n:
                        self.names.setdefault(norm_name(n), code)
        for n, code in (aliases or {}).items():
            self.names[norm_name(n)] = code
        self._bare = sorted((n for n in self.names if len(n) >= 2), key=len, reverse=True)

    def as_of(self, code: str, version: str) -> XDoc:
        vs = self.series[code]
        best = vs[0]
        for d in vs:
            if d.version <= version:
                best = d
        return best

    def find(self, name: str) -> str | None:
        return self.names.get(norm_name(name))

    def internal(self, code: str) -> bool:
        return self.series[code][0].internal


# ── 문서 이름 ────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Alias:
    alias: str
    code: str | None         # 묶음 안의 문서면 그 코드
    name: str                # 온전한 이름
    scope: str               # 통하는 자리: doc · part · chapter · section · subsection · article
    home: XUnit              # 정한 단위


_SCOPE_WORD = {"편": "part", "장": "chapter", "절": "section", "관": "subsection", "조": "article", "항": "article", "호": "article"}


def decl_scope(m: re.Match) -> str:
    """「이하 이 장에서 "○○"이라 한다」 의 통하는 자리 — 안 적었으면 문서 전체."""
    return _SCOPE_WORD.get(m.group("scope") or "", "doc")


def in_scope(u: XUnit, home: XUnit, scope: str) -> bool:
    """단위 u 가, home 에서 정한 이름이 통하는 자리 안에 있는가. 장이 같다는 것은 그 윗수준(편)도 같다는 뜻이다."""
    if scope == "doc":
        return True
    if scope == "article":
        return u.top is home.top
    levels = ("part", "chapter", "section", "subsection")
    return all(getattr(u, lv) == getattr(home, lv) for lv in levels[:levels.index(scope) + 1])


_SCOPE_RANK = {"article": 0, "subsection": 1, "section": 2, "chapter": 3, "part": 4, "doc": 5}


def declared_aliases(doc: XDoc, lib: Library) -> list[Alias]:
    """이 문서가 스스로 정한 문서 약칭 — 「…」(이하 "법"이라 한다) · ○○법(이하 이 조에서 "법"이라 한다). 통하는 자리와 함께."""
    out: list[Alias] = []
    for u in doc.units:
        for m in _DECL.finditer(u.text):
            alias, before = m.group("alias").strip(), u.text[:m.start()].rstrip()
            if before.endswith("」") and "「" in before:
                full = before[before.rindex("「") + 1:-1]
                code = lib.find(full)
                if code is not None or looks_like_doc(full):
                    out.append(Alias(alias, code, full, decl_scope(m), u))
            elif looks_like_doc(alias):
                w = re.search(r"([가-힣A-Za-z0-9·ㆍ]+(?:\s[가-힣A-Za-z0-9·ㆍ]+){0,7})$", before)
                if w and looks_like_doc(w.group(1)):
                    words = w.group(1).split()
                    k = len(words) - 1
                    while k > 0 and (re.search(r"(?:및|관한|대한|위한|의|과|와|등에)$", words[k - 1])          # 「…에 관한 법률」 처럼 이어지는 이름
                                     or not re.search(r"(?:은|는|이|가|을|를|에|로|서|도|며|고|한|된|할|인|따라|다)$", words[k - 1])):
                        k -= 1
                    full = " ".join(words[k:])
                    out.append(Alias(alias, lib.find(full), full, decl_scope(m), u))
    return out


def aliases_at(decls: list[Alias], u: XUnit) -> dict[str, tuple[str | None, str]]:
    """단위 u 에서 통하는 약칭 — 같은 약칭을 두 번 정했으면 좁은 자리의 것이 이긴다."""
    best: dict[str, Alias] = {}
    for d in decls:
        if in_scope(u, d.home, d.scope) and (d.alias not in best or _SCOPE_RANK[d.scope] < _SCOPE_RANK[best[d.alias].scope]):
            best[d.alias] = d
    return {a: (d.code, d.name) for a, d in best.items()}


def _usual_aliases(doc: XDoc, lib: Library) -> dict[str, tuple[str | None, str]]:
    """감독규정이 「영 제80조」 라고만 적은 시행령 — 약칭을 정한 조가 실리지 않은 발췌본에서도 읽는다. 묶음에 시행령이 하나일 때만."""
    found = [vs[0] for vs in lib.series.values() if vs[0].kind == "EnforcementDecree" and vs[0].code != doc.code]
    return {"영": (found[0].code, found[0].title)} if doc.kind == "SupervisoryRegulation" and len(found) == 1 else {}


def _mentions(text: str, doc: XDoc, lib: Library, aliases: dict[str, tuple[str | None, str]]) -> list[_Mention]:
    """글에 나온 문서 이름의 자리 — 낫표 이름, 약칭, 묶음에 있는 문서의 이름."""
    out: list[_Mention] = []
    taken: list[tuple[int, int]] = []

    def free(a: int, b: int) -> bool:
        return all(b <= x or a >= y for x, y in taken)

    for m in _QUOTE.finditer(text):
        name = m.group(1).strip()
        if _QUOTED_SECTION.match(name):
            continue
        code = lib.find(name)
        if code is not None or looks_like_doc(name):
            out.append(_Mention(m.start(), m.end(), code, name, True))
        taken.append((m.start(), m.end()))            # 낫표 안의 낱말은 따로 문서 이름으로 읽지 않는다
    spaced = {a: (c, n) for a, (c, n) in aliases.items()}
    for alias in sorted(spaced, key=len, reverse=True):
        for m in re.finditer(rf"(?<![가-힣A-Za-z0-9]){re.escape(alias)}(?![가-힣A-Za-z0-9]|{_PARTICLE}?[가-힣]{{2}})|(?<![가-힣A-Za-z0-9]){re.escape(alias)}(?={_PARTICLE}(?![가-힣]))",
                             text):
            if free(m.start(), m.end()) and text[max(0, m.start() - 1):m.start()] not in ('"', "“", "'", "‘"):
                out.append(_Mention(m.start(), m.end(), spaced[alias][0], spaced[alias][1], True))
                taken.append((m.start(), m.end()))
    flat = norm_name(text)
    if any(n in flat for n in lib._bare):
        for n in lib._bare:
            pat = r"\s?".join(re.escape(ch) for ch in n)
            for m in re.finditer(rf"(?<![가-힣A-Za-z0-9]){pat}(?![가-힣A-Za-z0-9]{{3}})", text):
                if free(m.start(), m.end()):
                    out.append(_Mention(m.start(), m.end(), lib.names[n], text[m.start():m.end()], False))
                    taken.append((m.start(), m.end()))
    out.sort(key=lambda x: x.start)
    return out


# ── 한 단위의 인용 ───────────────────────────────────────────────────────────
@dataclass
class _Ctx:
    doc: XDoc
    unit: XUnit
    lib: Library
    text: str
    mentions: list[_Mention]
    aliases: dict[str, tuple[str | None, str]] = field(default_factory=dict)
    last_doc: tuple[str | None, str] | None = None      # 바로 앞에 가리킨 문서(코드, 이름)
    last_unit: XUnit | None = None                      # 바로 앞에 푼 조문
    last_target: XDoc | None = None


def _ancestor(u: XUnit | None, kind: str) -> XUnit | None:
    while u is not None and u.kind != kind:
        u = u.parent
    return u


def _prev_sibling(u: XUnit | None) -> XUnit | None:
    if u is None:
        return None
    sibs = [x for x in (u.parent.children if u.parent else []) if x.kind == u.kind]
    k = sibs.index(u) if u in sibs else -1
    return sibs[k - 1] if k > 0 else None


def _doc_before(ctx: _Ctx, pos: int, first: str) -> tuple[str, str | None, str, _Mention | None]:
    """인용 앞의 말에서 문서를 정한다 → (종류, 코드, 이름, 쓴 문서 이름의 자리). 종류 = self · doc · outside · addendum."""
    before = ctx.text[:pos].rstrip()
    while before.endswith(")"):                                  # 「…」(이하 "표준규정"이라 한다) 제2조 — 약칭을 정한 괄호는 건너뛴다
        k = before.rfind("(")
        if k < 0 or not before[k + 1:].lstrip().startswith("이하"):
            break
        before = before[:k].rstrip()
    for m in ctx.mentions:
        if m.end == len(before) or (m.end < len(before) and not ctx.text[m.end:len(before)].strip()):
            m.used = True
            return ("doc" if m.code else "outside"), m.code, m.name, m
    if re.search(r"(?:같은|(?<![가-힣])동|(?<![가-힣])위|해당)\s?[가-힣]{0,6}(?:법|영|령|규정|규칙|기준|지침|매뉴얼|세칙|준칙|규준|요령|강령|가이드라인)$", before):
        near = [m for m in ctx.mentions if m.end <= len(before)]             # 「같은 법」 — 바로 앞에 가리킨 문서
        code, name = (near[-1].code, near[-1].name) if near else (ctx.last_doc or (None, "(앞에 가리킨 문서)"))
        return ("doc" if code else "outside"), code, name, None
    if re.search(r"(?<![가-힣])(?:이|본)\s?(?:법|영|규정|규칙|기준|지침|매뉴얼|요령|세칙|준칙|서식|정관|강령|규준|모범규준|가이드라인)$", before):
        return "self", ctx.doc.code, "", None
    if re.search(r"부\s?칙$", before):
        return "addendum", ctx.doc.code, "", None
    if first == "an":                                            # 문서 이름처럼 끝나는 낱말 뒤의 조 번호 — 묶음 밖 문서다
        w = re.search(r"([가-힣A-Za-z0-9·ㆍ]+)$", before)
        if w and looks_like_doc(w.group(1)):
            name, rest = w.group(1), before[:w.start()].rstrip()
            while True:
                p = re.search(r"([가-힣A-Za-z0-9·ㆍ]+)$", rest)
                if not p or not looks_like_doc(p.group(1)):
                    break
                name, rest = f"{p.group(1)} {name}", rest[:p.start()].rstrip()
            head = name.split()[0]
            if head in ctx.aliases and head != name:                 # 「법 시행령」 — 약칭으로 시작하면 온전한 이름으로
                name = f"{ctx.aliases[head][1]} {name[len(head):].strip()}"
            code = ctx.lib.find(name)
            return ("doc" if code else "outside"), code, name, None
    return "self", ctx.doc.code, "", None


def _child(doc: XDoc, parent: XUnit | None, seg: str) -> XUnit | None:
    return doc.by_addr.get(seg if parent is None else f"{parent.addr}_{seg}")


def _expand(doc: XDoc, a: XUnit, b: XUnit) -> list[XUnit]:
    """「부터 ~ 까지」 — 같은 윗단위의 같은 종류 가운데 둘 사이의 것 전부(지워진 자리는 뺀다)."""
    sibs = [x for x in (a.parent.children if a.parent else doc.tops) if x.kind == a.kind]
    if a.parent is not b.parent or a not in sibs or b not in sibs or sibs.index(a) > sibs.index(b):
        return [a, b]
    return [x for x in sibs[sibs.index(a):sibs.index(b) + 1] if not x.tomb]


# 문서 종류의 위아래 — 내부 문서가 윗문서의 조문을 가리키면 근거다
DOC_RANK = {"Act": 9, "EnforcementDecree": 8, "SupervisoryRegulation": 7, "SROStandard": 6, "SROGuideline": 5,
            "InternalRegulation": 4, "InternalGuideline": 3, "InternalManual": 2, "InternalForm": 1}
_BASIS = re.compile(r"\s?(?:에\s?따라|에\s?따른|에\s?따르|에\s?의하여|에\s?의한|에\s?의거|에\s?근거|에서\s?정한|에서\s?정하는|에서\s?규정|에\s?정한"
                    r"|[을를]\s?따른다|[을를]\s?따라)")


def _relation(ctx: _Ctx, start: int, end: int, target: XDoc | None, boxed: bool) -> tuple[str, str]:
    """인용 앞뒤의 말과 문서의 위아래로 관계를 정한다 → (관계, 정한 까닭)."""
    text = ctx.text
    tail = re.sub(r"^(?:\s?(?:까지|의\s?규정|각\s?호|각\s?목|본문|단서|전단|후단))*", "", text[end:end + 70])
    m = re.match(r"\s?에도?\s?불구하고", tail)
    if m:
        return "exceptionTo", m.group(0).strip()
    if re.match(r"\s?(?:[을를은는]|의\s?규정[을은])\s?(?:[^.。]{0,30}?에\s)?(?:각각\s)?준용|\s?에\s?준하여|[^.。]{0,4}준용", tail):
        return "appliesMutatis", "준용"
    m = re.match(r"\s?[을를]\s?적용한다", tail)
    if m:
        return "appliesMutatis", m.group(0).strip()
    if re.search(r"(?:으로|로)\s?(?:보아|간주되어|간주하여)\s?$", text[max(0, start - 12):start]) and re.match(r"[^.。]{0,14}(?:준수|지켜|적용|따라)", tail):
        return "appliesMutatis", "…로 보아"                       # 「공개된 자리의 발언으로 보아 제n조의 기준을 지켜야 한다」
    m = re.match(r"\s?(?:에서|에\s?따라|에\s?의하여)\s?위임|\s?의\s?위임|\s?에\s?따라\s[가-힣]{2,12}[이가]\s정하는", tail)
    if m:
        return "delegatedBy", m.group(0).strip()
    rank = DOC_RANK.get(target.kind, 0) - DOC_RANK.get(ctx.doc.kind, 0) if target is not None and target.code != ctx.doc.code else 0
    if ctx.doc.internal and rank >= 0 and target is not None and target.code != ctx.doc.code and target.internal and ctx.unit.top.addr == "a1" and _PURPOSE.search(text[end:]):
        return "delegatedBy", "목적 조항"                          # 「이 지침은 ○○규정 제n조에 따라 … 정함을 목적으로 한다」
    sentence_start = max(text.rfind(". ", 0, start), text.rfind("다. ", 0, start)) + 1
    if ctx.unit.kind == "Annex" and re.match(r"\s*(?:이|본)\s?(?:서식|양식|별지|별표)[은는]", text[sentence_start:start]):
        return "formFor", "이 서식은"
    basis = _BASIS.match(tail)
    if target is None or target.code == ctx.doc.code:              # 같은 문서 — 항의 첫머리가 「제n항에 따른 …」 이면 그 항을 이어받는 규정이다
        if basis and not text[:start].strip() and ctx.unit.kind in ("Article", "Paragraph") and re.match(r"제\s?\d+항", text[start:]):
            return "basedOn", "첫머리의 " + basis.group(0).strip()
        return "cites", ""
    if not ctx.doc.internal:                                       # 외부 규범끼리 — 회사가 고칠 글이 아니다. 등급을 올리지 않는다
        return "cites", ""
    if rank < 0:
        return "cites", ""                                         # 규정이 지침이나 서식을 가리킨다 — 맡긴 것이지 근거가 아니다
    if rank == 0 and _POINTS_AWAY.match(tail):
        return "cites", ""                                         # 「민원의 처리는 ○○기준 제n조에 따른다」 — 같은 단계의 문서에 있다고 알려 준다
    if rank > 0:
        return "basedOn", "윗문서의 조문" + (" " + basis.group(0).strip() if basis else "")
    if basis:
        return "basedOn", basis.group(0).strip()
    if boxed:
        return "basedOn", "(괄호로 단 근거)"
    return "cites", ""


def _tok_kind(m: re.Match) -> str:
    return next(g for g in ("an", "pn", "in", "sn", "same", "prev", "xw") if m.group(g) is not None)


def _tok_level(m: re.Match, g: str) -> int:
    return _LEVEL[g] if g in _LEVEL else (1 if g == "xw" else _WORD_LEVEL[m.group(g)])


def _read_piece(ctx: _Ctx, pos: int, target: XDoc | None, kind: str, chain: dict[int, XUnit | None]) -> tuple[int, XUnit | None, XDoc | None]:
    """한 대상(`제n조제n항제n호○목`)을 왼쪽부터 읽는다 → (끝, 푼 단위 또는 None, 대상 문서). `chain` = 이 묶음에서 바로 앞에 읽은 자리."""
    text, u = ctx.text, ctx.unit
    level, cur, failed, i = 0, None, False, pos
    m = _TOKEN.match(text, i)
    while m is not None:
        g = _tok_kind(m)
        lv = _tok_level(m, g)
        if g == "same":                                  # 같은 조 · 항 · 호 — 바로 앞에 푼 인용의 것
            cur = chain.get(lv)
            if cur is None:
                cur = _ancestor(ctx.last_unit, _KIND_AT[lv])
                if cur is not None and ctx.last_target is not None:
                    target = ctx.last_target
        elif g == "prev":                                # 전조 · 전항 · 전호 — 인용한 단위의 앞자리
            cur, target = _prev_sibling(_ancestor(u, _KIND_AT[lv])), ctx.doc
        elif target is None:
            cur = None
        elif g == "xw":
            cur = target.by_addr.get(f"{'xt' if m.group('xw') == '별표' else 'xf'}{m.group('xn').lstrip('0') or '0'}")
        elif g == "an":
            base = f"{int(m.group('an'))}-{int(m.group('am'))}" if m.group("am") else f"{int(m.group('an'))}"
            seg = f"a{base}" + (f"b{int(m.group('ab'))}" if m.group("ab") else "")
            if kind == "addendum":
                cur = next((x for t in reversed(target.tops) if t.kind == "Addendum" for x in [target.by_addr.get(f"{t.addr}_{seg}")] if x is not None), None)
            else:
                cur = target.by_addr.get(seg)
        else:
            seg = (f"p{int(m.group('pn'))}" if g == "pn" else
                   f"i{int(m.group('in'))}" + (f"b{int(m.group('ib'))}" if m.group("ib") else "") if g == "in" else
                   f"s{_GANADA.index(m.group('sn')) + 1}")
            if level:                                    # 앞 조각에 이어진 것
                cur = None if cur is None else _child(target, cur, seg)
            else:                                        # 앞이 빠진 번호 — 이 묶음에서 바로 앞에 읽은 자리, 없으면 인용한 단위의 자리에서 채운다
                holders = [chain.get(k) for k in range(lv - 1, 0, -1)]
                if target is ctx.doc:
                    holders += ([_ancestor(u, "Article")] if g == "pn" else
                                [_ancestor(u, "Paragraph"), _ancestor(u, "Article"), u.top if u.top.kind in ("Annex", "Addendum") else None]
                                if g == "in" else [_ancestor(u, "Item")])
                cur = next((x for h in holders if h is not None for x in [_child(target, h, seg)] if x is not None), None)
        failed = failed or cur is None
        level = lv
        if cur is not None:                              # 이 묶음에서 읽은 자리 — 윗수준까지 적어 둔다(「같은 항」 · 앞이 빠진 번호가 읽는다)
            up, k = cur, lv
            while up is not None and k >= 1:
                chain[k] = up
                up, k = (up.parent, k - 1) if up.parent is not None and up.parent.kind == _KIND_AT.get(k - 1) else (None, 0)
        else:
            chain[lv] = None
        for deeper in [k for k in chain if k > lv]:
            del chain[deeper]
        i = m.end()
        j = i + 1 if text[i:i + 1] == " " else i
        nxt = _TOKEN.match(text, j)
        if nxt is not None and g == "same" and _tok_kind(nxt) == "same" and _tok_level(nxt, "same") > level:     # 「같은 조 같은 항 제2호」
            m = nxt
            continue
        if nxt is None or _tok_kind(nxt) not in _LEVEL or (_LEVEL[_tok_kind(nxt)] <= level and g != "xw"):       # 더 깊은 조각만 잇는다(별표 뒤에는 조 · 호가 온다)
            break
        if g == "xw":
            level = 0 if cur is None else level
            if cur is not None:
                chain.clear()
                chain[_LEVEL[_tok_kind(nxt)] - 1] = cur
            else:
                target = None                            # 별표를 못 찾았다 — 그 아래의 번호를 다른 데서 찾지 않는다
            level = _LEVEL[_tok_kind(nxt)] - 1
        m = nxt
    return i, (None if failed else cur), target


def _read_run(ctx: _Ctx, pos: int, target: XDoc | None, kind: str, chain: dict[int, XUnit | None]
              ) -> tuple[list[tuple[XUnit | None, int, int]], int, XDoc | None]:
    """한 묶음(나열과 범위까지)을 읽는다 → (대상마다 (단위 또는 None, 시작, 끝), 묶음의 끝, 대상 문서)."""
    text, i = ctx.text, pos
    pieces: list[tuple[XUnit | None, int, int]] = []
    range_from: tuple[XUnit | None, int] | None = None
    while True:
        a = i
        i, unit, target = _read_piece(ctx, i, target, kind, chain)
        b = i
        sm = _SUFFIX.match(text, i)
        i = sm.end() if sm else i
        if range_from is not None:
            um = _UPTO.match(text, i)
            if um:
                sm = _SUFFIX.match(text, um.end())
                i = sm.end() if sm else um.end()
            fa, fstart = range_from
            units = _expand(target, fa, unit) if fa is not None and unit is not None and target is not None else [fa, unit]
            pieces += [(x, fstart, b) for x in units]
            range_from = None
        else:
            pieces.append((unit, a, b))
        rm = _RANGE.match(text, i)
        if rm and _TOKEN.match(text, rm.end()):
            last = pieces.pop()
            range_from, i = (last[0], last[1]), rm.end()
            continue
        lm = _LIST.match(text, i)
        if lm and _TOKEN.match(text, lm.end()):
            i = lm.end()
            continue
        return pieces, i, target


def _cites_in(ctx: _Ctx) -> list[Cite]:
    text, u = ctx.text, ctx.unit
    out: list[Cite] = []
    runs: list[tuple[int, int, int, int]] = []           # (시작, 끝, out 의 첫 자리, 끝 자리)
    last_chain: dict[int, XUnit | None] = {}
    last_target: XDoc | None = None
    last_code: str | None = None
    last_name = ""
    pos = 0
    while True:
        s = _START.search(text, pos)
        if s is None:
            break
        i = s.start()
        m = _TOKEN.match(text, i)
        if m is None:
            pos = s.end()
            continue
        kind, code, name, mention = _doc_before(ctx, i, _tok_kind(m))
        target: XDoc | None = None
        if code is not None:
            if kind == "doc" and not ctx.doc.internal and ctx.lib.internal(code):
                kind, code = "outside", None                     # 외부 규범은 내부 문서를 가리키지 않는다
            else:
                target = ctx.doc if code == ctx.doc.code else ctx.lib.as_of(code, ctx.doc.version)
        if _tok_kind(m) == "an" and kind == "self" and ctx.doc.numbering != "article" and ctx.last_target is not None and ctx.last_doc:
            target, (code, name) = ctx.last_target, ctx.last_doc         # 조가 없는 문서에 적힌 「제n조」 — 앞에 가리킨 문서의 것이다
        start_at = mention.start if mention is not None else i
        carry = bool(runs) and mention is None and kind == "self" and _GAP.fullmatch(text[runs[-1][1]:i]) is not None
        chain: dict[int, XUnit | None] = dict(last_chain) if carry else {}        # 「제4호(다목 제외), 제6호」 — 괄호를 건너 앞의 자리를 잇는다
        if carry and (last_target is not None or last_code is None):
            target, code, name = last_target, last_code, last_name
        first_at = i
        pieces, i, target = _read_run(ctx, first_at, target, kind, chain)
        if (kind == "self" and mention is None and _tok_kind(m) == "an" and ctx.last_doc is not None and ctx.last_doc[0] != ctx.doc.code
                and all(x is None for x, _, _ in pieces) and not re.search(r"다\.\s", text[runs[-1][1] if runs else 0:first_at])):
            # 「○○법 제32조에 따라 …, 제33조의2에 따른」 — 자기 문서에 없는 번호이고 같은 문장의 앞에서 다른 문서를 가리켰다: 그 문서의 조다
            code, name = ctx.last_doc
            target = ctx.lib.as_of(code, ctx.doc.version) if code is not None else None
            chain = {}
            pieces, i, target = _read_run(ctx, first_at, target, "doc" if code else "outside", chain)
        if code is not None and target is not None and target.code != code:      # 「같은 조」 가 앞에 가리킨 다른 문서의 것이었다
            code, name = target.code, ctx.last_doc[1] if ctx.last_doc and ctx.last_doc[0] == target.code else target.title
        cross = code != ctx.doc.code
        boxed = text[:start_at].rstrip().endswith("(") and text[i:i + 1] == ")"
        rel, why = _relation(ctx, start_at, i, target if code is not None else None, boxed)
        first_out = len(out)
        for unit, a, b in pieces:
            status = "outside" if code is None else ("ok" if unit is not None else "missing")
            out.append(Cite(u.addr, code, name, unit.addr if unit is not None else None, rel, text[a:b], a, b, status, why,
                            target.version if target is not None else ""))
            if unit is not None:
                ctx.last_unit, ctx.last_target = unit, target
        if name or cross:
            ctx.last_doc = (code, name)
        runs.append((start_at, i, first_out, len(out)))
        last_chain, last_target, last_code, last_name = chain, target, code, name
        pos = max(i, s.end())
    # 「A 및 B 에 따라」 — 뒤 묶음의 관계를 앞 묶음이 같이 받는다(사이에 이음말뿐일 때). 근거는 다른 문서를 가리킨 묶음만 받는다
    for k in range(len(runs) - 2, -1, -1):
        (_, a_end, lo, hi), (b_start, _, nlo, nhi) = runs[k], runs[k + 1]
        if nlo == nhi or not re.fullmatch(r"\s?(?:,|및|또는|와|과|ㆍ|·)\s?", text[a_end:b_start]):
            continue
        nxt = out[nlo]
        for n in range(lo, hi):
            c = out[n]
            if c.rel == "cites" and nxt.rel != "cites" and (nxt.rel != "basedOn" or c.doc != ctx.doc.code):
                out[n] = Cite(c.src, c.doc, c.doc_name, c.dst, nxt.rel, c.cited_as, c.start, c.end, c.status, nxt.why, c.version)
    return out


def _decimal_cites(ctx: _Ctx, taken: list[tuple[int, int]]) -> list[Cite]:
    """「12.1」 꼴과 「12. 제목」 — 가리킨 문서에 그 번호의 단위가 있을 때만."""
    text, u, out = ctx.text, ctx.unit, []

    def target_for(pos: int) -> tuple[XDoc | None, str | None, str]:
        kind, code, name, _ = _doc_before(ctx, pos, "n")
        if code is None:
            return None, None, name
        if kind == "doc" and not ctx.doc.internal and ctx.lib.internal(code):
            return None, None, name
        return (ctx.doc if code == ctx.doc.code else ctx.lib.as_of(code, ctx.doc.version)), code, name

    for m in _QUOTE.finditer(text):
        sec = _QUOTED_SECTION.match(m.group(1).strip())
        if not sec:
            continue
        target, code, name = target_for(m.start())
        hit = target.by_addr.get(f"n{int(sec.group(1))}") if target is not None and target.numbering == "decimal" else None
        if target is None or target.numbering != "decimal":
            continue
        rel, why = _relation(ctx, m.start(), m.end(), target, False)
        out.append(Cite(u.addr, code, name, hit.addr if hit else None, rel, m.group(0), m.start(), m.end(), "ok" if hit else "missing", why, target.version))
        taken.append((m.start(), m.end()))
    for m in _SECTION_NO.finditer(text):
        before = text[:m.start()].rstrip()
        if any(a < m.end() and m.start() < b for a, b in taken) or not (before.endswith("이 매뉴얼") or any(x.end == len(before) for x in ctx.mentions)):
            continue
        target, code, name = target_for(m.start())
        hit = target.by_addr.get(f"n{int(m.group(1))}") if target is not None and target.numbering == "decimal" else None
        if hit is None or (hit is u and code == ctx.doc.code):
            continue
        rel, why = _relation(ctx, m.start(), m.end(), target, False)
        out.append(Cite(u.addr, code, name, hit.addr, rel, m.group(0).strip(), m.start(), m.end(), "ok", why, target.version))
        taken.append((m.start(), m.end()))
    for m in _DECIMAL.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        target, code, name = target_for(m.start())
        if target is None or target.numbering != "decimal":
            continue
        hit = target.by_addr.get("n" + m.group(1).replace(".", "-"))
        if hit is None or (hit is u and code == ctx.doc.code):
            continue
        rel, why = _relation(ctx, m.start(), m.end(), target, False)
        out.append(Cite(u.addr, code, name, hit.addr, rel, m.group(1), m.start(), m.end(), "ok", why, target.version))
    return out


def extract_cites(doc: XDoc, lib: Library) -> list[Cite]:
    """문서 한 판의 인용 전부 — 조문을 가리킨 것과 문서만 가리킨 것(`citesDocument`)."""
    decls = declared_aliases(doc, lib)
    usual = {} if doc.internal else _usual_aliases(doc, lib)
    out: list[Cite] = []
    prev: _Ctx | None = None
    for u in doc.units:
        if not u.text:
            continue
        al = {**usual, **aliases_at(decls, u)}
        ctx = _Ctx(doc, u, lib, u.text, _mentions(u.text, doc, lib, al), al)
        if prev is not None and prev.unit.top is u.top:          # 「같은 기준」 은 같은 조의 앞 항이 가리킨 문서일 수 있다
            ctx.last_doc = prev.last_doc
            if ctx.last_doc is None:
                strong = [m for m in prev.mentions if m.strong]
                ctx.last_doc = (strong[-1].code, strong[-1].name) if strong else None
        prev = ctx
        found = _cites_in(ctx)
        found += _decimal_cites(ctx, [(c.start, c.end) for c in found])
        for m in ctx.mentions:                       # 조 번호 없이 문서만 가리킨 것
            if m.used or not m.strong or m.code == doc.code:
                continue
            if m.code is not None and not doc.internal and lib.internal(m.code):
                continue
            if any(c.start <= m.start < c.end for c in found):
                continue
            found.append(Cite(u.addr, m.code, m.name, None, "citesDocument", ctx.text[m.start:m.end], m.start, m.end,
                              "ok" if m.code else "outside"))
        seen: set[tuple] = set()
        for c in sorted(found, key=lambda c: (c.start, c.end)):
            key = (c.src, c.doc, c.doc_name if c.doc is None else "", c.dst, c.rel, c.status == "missing" and c.cited_as)
            if key not in seen and not (c.dst == c.src and c.doc == doc.code):
                seen.add(key)
                out.append(c)
    return out


@dataclass
class OutsideDoc:
    name: str
    count: int = 0
    units: list[str] = field(default_factory=list)


def outside_docs(cites: list[Cite]) -> list[OutsideDoc]:
    """묶음 밖 문서 — 이름마다 몇 번, 어느 단위가 가리켰나. 어떤 문서가 더 있어야 하는지를 알려 준다."""
    by: dict[str, OutsideDoc] = {}
    for c in cites:
        if c.status == "outside" and c.doc_name:
            o = by.setdefault(norm_name(c.doc_name), OutsideDoc(c.doc_name))
            o.count += 1
            if c.src not in o.units:
                o.units.append(c.src)
    return sorted(by.values(), key=lambda o: (-o.count, o.name))
