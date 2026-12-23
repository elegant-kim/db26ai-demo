"""문서 변경 영향도 분석 — 글의 줄을 조문 단위의 나무로 나눈다(조 · 항 · 호 · 목 · 세목 · 부칙 · 별표 · 서식, 「12.1」 꼴의 번호와 글머리표).
설계 `docs/design/10` 6.1 의 1단계. DB · LLM 을 쓰지 않는다.

원고 도구(`app/di_manuscript.py`)는 우리가 쓴 원고를 **엄격하게** 읽는다(번호가 건너뛰면 오류). 이 모듈은 받은 PDF 의 글을 **너그럽게** 읽는다 —
틀린 데서 멈추지 않고 읽은 대로 나누되, 이상한 곳은 `XDoc.notes` 에 적는다. 자리의 이름(`a7_p1_i2` · `a2-42b2` · `n12-1` · `ad20261015_a1` ·
`xf1`)과 단위의 종류는 원고 도구와 같다(설계 4.3) — 같은 문서를 두 길로 읽으면 같은 나무가 나와야 한다(`tests/test_di_extract.py`).

줄의 머리가 번호처럼 보여도 단위의 머리가 아닐 수 있다. 가리는 법:
  · 새 문단인 줄(`Line.wrapped` 가 False · None)은 번호가 앞 번호보다 크면 머리로 본다(건너뛰었으면 적어 둔다).
  · 앞 줄에서 넘어온 줄일 수 있으면(`wrapped` 가 True) 번호가 **바로 다음**일 때만 머리로 본다. 「2021.」 뒤에서 줄이 넘어간 「3. 25.>」 같은
    날짜의 꼬리는 번호가 맞아도 머리가 아니다.
  · 조의 머리는 제목의 괄호 뒤가 빈칸 · 항 번호 · 줄 끝일 때만이다(「제7조(심사 신청)에 따라」 는 인용이다). 제목까지 갖춘 조의 머리는
    넘어온 줄일 수 있어도 번호가 앞보다 크면 받는다(뒤가 「및 제8조」 같은 인용의 꼴이 아닐 때) — 지워진 조가 빠진 문서에서 번호가 건너뛴다.
  · 같은 조가 두 번 나오면: 앞의 것들이 속이 빈 머리뿐이었으면 목차로 보고 버린다. 아니면 뒤의 줄을 본문으로 잇는다.
번호 매기는 방식(조문 꼴인가 「12.1」 꼴인가)은 글에서 알아본다 — `제n조(` 꼴의 머리가 하나라도 있으면 조문 꼴이다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.di_pdftext import Line

HEAD_LEVELS = ("part", "chapter", "section", "subsection")
_HEAD_WORD = {"편": "part", "장": "chapter", "절": "section", "관": "subsection"}
_KIND_BY_DEPTH = ("Article", "Paragraph", "Item", "SubItem", "SubSubItem")
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_GANADA = "가나다라마바사아자차카타파하"

_RE_HEADING = re.compile(r"^제\s*\d+\s*(편|장|절|관)(?:\s+\S.*)?$")
_RE_ARTICLE = re.compile(r"^제\s*(\d+)(?:-(\d+))?\s*조(?:의\s*(\d+))?\s*(?:\(([^)]*)\)|\[([^\]]*)\]|【([^】]*)】|(?=\s+삭\s*제))(\s*)(.*)$")
_RE_CITE_TAIL = re.compile(r"^(?:및|또는|내지|부터|까지|제\s*\d|[,ㆍ·]|(?:에|의|을|를|은|는|와|과|로|으로)(?:\s|$))")       # 조의 머리처럼 보이는 인용의 뒤
_RE_PARA = re.compile(rf"^([{_CIRCLED}])\s*(.*)$")
_RE_ITEM = re.compile(r"^(\d+)(?:의(\d+))?\.\s+(.*)$")
_RE_SUB = re.compile(rf"^([{_GANADA}])\.\s+(.*)$")
_RE_SUBSUB = re.compile(r"^(\d+)\)\s+(.*)$")
_RE_ADDENDUM = re.compile(r"^부\s*칙(?:\s*[<(〈]([^>)〉]*)[>)〉])?\s*$")
_RE_ANNEX = re.compile(r"^[\[<〈【]\s*(별표|별지|서식)\s*(?:제\s*)?(\d+)\s*호?(?:\s*서식)?\s*[\]>〉】]\s*(.*)$")
_RE_DECIMAL = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(.*)$")
_RE_BULLET = re.compile(r"^([-•∙○●▪■□◦￭])\s+(.*)$")
_RE_DOT_BULLET = re.compile(r"^([ㆍ·‧])\s?(\S.*)$")            # 가운뎃점 글머리 — 넘어온 줄의 머리(「이자 · 배당」)일 수 있어 새 문단에서만 본다
_RE_TOMB = re.compile(r"^삭\s*제(\s*[<(〈][^>)〉]*[>)〉])?\.?$")
_RE_DATE_TAIL = re.compile(r"^\d{1,2}\.\s*(?:\d{1,2}\.?)?\s*[>〉),]")          # 「2021.」 뒤에서 넘어온 「3. 25.>」
_RE_SENTENCE_END = re.compile(r"(?:[다요음함임됨]\.|[.!?:;])\s*(?:<[^>]*>)?$")
_TITLE_MAX = 60
_TOP_JUMP = 60            # 「12.」 꼴의 맨 윗번호가 한 번에 이보다 많이 뛰면 번호가 아니다(연도 「2026.」)


def bullet(s: str, wrapped: bool = False) -> tuple[str, str] | None:
    """글머리표로 시작하는 줄 → (기호, 글). 아니면 None."""
    m = _RE_BULLET.match(s) or (None if wrapped else _RE_DOT_BULLET.match(s))
    return (m.group(1), m.group(2)) if m else None


@dataclass(eq=False)
class XUnit:
    seg: str
    addr: str
    kind: str
    num: str
    marker: str
    title: str
    parent: XUnit | None
    page: int = 0
    text: str = ""
    part: str = ""
    chapter: str = ""
    section: str = ""
    subsection: str = ""
    children: list[XUnit] = field(default_factory=list)
    tomb: bool = False                           # 「삭제」 뿐인 자리
    head: str = ""                               # 머리 줄의 글(넘어온 줄까지)
    body: list[str] = field(default_factory=list)      # 머리 줄 뒤의 문단들

    def ancestors(self) -> list[XUnit]:
        return [] if self.parent is None else [self.parent, *self.parent.ancestors()]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    @property
    def top(self) -> XUnit:
        return self if self.parent is None else self.parent.top


@dataclass(eq=False)
class XDoc:
    code: str
    title: str = ""
    short: str = ""
    kind: str = ""
    version: str = ""
    numbering: str = "article"
    pages: int = 0
    tops: list[XUnit] = field(default_factory=list)
    by_addr: dict[str, XUnit] = field(default_factory=dict)
    preamble: list[str] = field(default_factory=list)       # 첫 단위 앞의 줄(제목 등)
    notes: list[str] = field(default_factory=list)          # 읽으면서 이상했던 곳

    @property
    def all_units(self) -> list[XUnit]:
        return [u for t in self.tops for u in t.walk()]

    @property
    def units(self) -> list[XUnit]:
        """지워진 자리(「삭제」)와 그 아래를 뺀 단위."""
        return [u for u in self.all_units if not u.tomb and not any(a.tomb for a in u.ancestors())]

    @property
    def internal(self) -> bool:
        return self.kind.startswith("Internal")


def cite_label(u) -> str:
    """인용할 때 적는 번호: `제7조제1항제2호가목` · `12.1` · `부칙 제1조` · `별표 1`. 글머리표는 윗단위의 번호다.

    원고 도구의 단위(`di_manuscript.Unit`)도 같은 이름의 속성(seg · kind · num · ancestors)을 가져서 이 함수를 함께 쓴다.
    """
    chain = [x for x in (*reversed(u.ancestors()), u) if not x.seg.startswith("u")]
    if not chain:
        return ""
    head = chain[0]
    if head.kind in ("Addendum", "Annex"):
        rest = "".join(x.num for x in chain[1:])
        return head.num + (f" {rest}" if rest else "")
    if head.seg.startswith("n"):                # 「12.1」 꼴 — 가장 깊은 번호 하나가 온전한 이름이다
        nums = [x for x in chain if x.seg.startswith("n")]
        return nums[-1].num + "".join(x.num for x in chain[chain.index(nums[-1]) + 1:])
    return "".join(x.num for x in chain)


def chain_of(u) -> list:
    """맨 윗단위부터 이 단위까지."""
    return [*reversed(u.ancestors()), u]


def unit_label(doc, u) -> str:
    """화면과 그래프의 이름표: `투자광고 심의 지침 제7조(심사 신청)` · `… 제7조 제1항` · `… 12.(광고 일정 수립)` · `… 12.1`.

    `cite_label` 처럼 원고 도구의 문서와 단위도 이 함수를 쓴다 — 같은 조문은 어느 길로 만들어도 이름표가 같다.
    """
    name = doc.short or doc.title
    chain = chain_of(u)
    many = sum(1 for x in doc.tops if x.kind == "Addendum") > 1      # 부칙이 여럿이면 어느 부칙인지 날짜까지 — 「… 부칙 <2026.10.15>」
    num = lambda x: x.marker if x.kind == "Addendum" and many else x.num      # noqa: E731
    if u.kind == "Article" and u.title and not u.seg.startswith("n") and all(x.kind == "Addendum" for x in chain[:-1]):
        head = "".join(f"{num(x)} " for x in chain[:-1])             # 부칙의 조도 제목까지 적는다 — 「… 부칙 제2조(경과조치)」
        return f"{name} {head}{u.num}({u.title})"
    if u.seg.startswith("n") and u.title:
        return f"{name} {u.num.rstrip('.')}.({u.title})" if u.num.endswith(".") else f"{name} {u.num}({u.title})"
    if u.seg.startswith("n"):
        return f"{name} {u.num}"
    if any(x.seg.startswith("n") for x in chain):
        nums = [x for x in chain if x.seg.startswith("n")]
        return f"{name} {nums[-1].num.rstrip('.')} " + " ".join(x.num for x in chain[chain.index(nums[-1]) + 1:])
    return f"{name} " + " ".join(num(x) for x in chain)


def _follows(prev: tuple | None, cur: tuple) -> bool:
    """번호가 앞 번호의 바로 다음인가(원고 도구와 같은 규칙). 번호 = (큰 번호, [하이픈 뒤 번호,] 가지번호)."""
    if prev is None:
        return cur[-1] == 0 and cur[-2] == 1
    *pm, pb = prev
    *cm, cb = cur
    if pm == cm:
        return cb == (2 if pb == 0 else pb + 1)
    if cb != 0 or len(pm) != len(cm):
        return False
    if len(cm) == 1:
        return cm[0] == pm[0] + 1
    return cm == [pm[0], pm[1] + 1] or (cm[0] == pm[0] + 1 and cm[1] == 1)


_NO_SPACE_AFTER = "·ㆍ(「『[<〈-/"
_NO_SPACE_BEFORE = ")」』]>〉,.·ㆍ"
_RE_PARTICLE = re.compile(r"^(?:으로|에서|에게|을|를|이|가|은|는|의|에|와|과|로|도|만)(?:\s|$)")      # 닫는 괄호 뒤에 붙여 쓰는 조사


def join(a: str, b: str) -> str:
    """넘어온 줄을 앞 줄에 잇는다 — 빈칸 하나로. 가운뎃점 · 여는 괄호 뒤와 닫는 괄호 · 쉼표 앞에서 줄이 바뀐 것은 붙여 쓴 것이다."""
    if not a or not b:
        return a or b
    if a[-1] in _NO_SPACE_AFTER or b[0] in _NO_SPACE_BEFORE or b[0] == "(" or (a[-1] == ")" and _RE_PARTICLE.match(b)):
        return a + b
    return f"{a} {b}"


def detect_numbering(lines: list[Line]) -> str:
    """조문 꼴(`article`)인가 「12.1」 꼴(`decimal`)인가."""
    if any(_RE_ARTICLE.match(ln.text) for ln in lines if ln.wrapped is not True):
        return "article"
    deep = sum(1 for ln in lines if re.match(r"^\d+\.\d+(?:\.\d+)*\s+\S", ln.text))
    return "decimal" if deep else "article"


class _Splitter:
    def __init__(self, doc: XDoc):
        self.doc = doc
        self.heads = dict.fromkeys(HEAD_LEVELS, "")
        self.cur: XUnit | None = None
        self.box: XUnit | None = None
        self.heading: str | None = None              # 방금 읽은 편 · 장 머리의 수준(그 줄이 넘어가면 잇는다)
        self.open: dict[str, XUnit | None] = {}
        self.last: dict[tuple, tuple] = {}
        self.bullets: dict[int, int] = {}
        self.addenda = 0
        self.dropped_toc = 0

    # ── 넣기 ──
    def ok(self, parent: XUnit | None, family: str, order: tuple, strict: bool) -> bool:
        prev = self.last.get((id(parent), family))
        return _follows(prev, order) if strict else (prev is None or order > prev)

    def add(self, seg: str, kind: str, num: str, marker: str, title: str, parent: XUnit | None, line: Line, head: str,
            order: tuple | None, family: str, flat: bool = False) -> XUnit:
        addr = seg if parent is None or flat else f"{parent.addr}_{seg}"
        u = XUnit(seg, addr, kind, num, marker, title, parent, line.page, head=head.strip(), **self.heads)
        if order is not None:
            sibs = (id(parent), family)
            prev = self.last.get(sibs)
            if not _follows(prev, order) and not (kind == "Article" and prev is None) and not (family == "d1" and prev is None):
                self.doc.notes.append(f"p.{line.page} 번호를 건너뛰었습니다: {marker}")
            self.last[sibs] = order
        (parent.children if parent else self.doc.tops).append(u)
        if addr in self.doc.by_addr:
            self.doc.notes.append(f"p.{line.page} 같은 자리가 두 번 나옵니다: {addr}")
            addr = u.addr = f"{addr}#{sum(1 for a in self.doc.by_addr if a.split('#')[0] == addr) + 1}"
        self.doc.by_addr[addr] = u
        self.cur, self.heading = u, None
        return u

    def close(self, *kinds: str) -> None:
        for k in kinds:
            self.open[k] = None

    # ── 한 줄 ──
    def feed(self, line: Line) -> None:
        s, strict = line.text, line.wrapped is True
        if self.box_line(s, line) or self.heading_line(s, line, strict):
            return
        head = self.decimal_line(s, line, strict) if self.doc.numbering == "decimal" else self.article_line(s, line, strict)
        if not head:
            self.more(s, line)

    def more(self, s: str, line: Line) -> None:
        """머리가 아닌 줄 — 넘어온 줄이면 앞 글에 잇고, 새 문단이면 그 단위의 다음 문단으로 둔다."""
        if self.cur is None:
            if self.heading and line.wrapped is True:
                self.heads[self.heading] = join(self.heads[self.heading], s)
            elif not self.doc.tops:
                self.doc.preamble.append(s)
            else:
                self.doc.notes.append(f"p.{line.page} 어느 단위에도 붙지 않은 줄: {s[:30]}")
            return
        u = self.cur
        if line.wrapped is True:
            if u.body:
                u.body[-1] = join(u.body[-1], s)
            else:
                u.head = join(u.head, s)
        else:
            u.body.append(s)

    def box_line(self, s: str, line: Line) -> bool:
        m = _RE_ANNEX.match(s)
        if m:
            word, n, title = m.group(1), int(m.group(2)), m.group(3).strip()
            seg = f"{'xt' if word == '별표' else 'xf'}{n}"
            self.box = self.add(seg, "Annex", f"{word} {n}", f"[{word} {n}]" + (f" {title}" if title else ""), title, None, line, "", None, "")
            self.close("Article", "Paragraph", "Item", "SubItem", "d1", "d2", "d3", "d4")
            return True
        m = _RE_ADDENDUM.match(s)
        if m:
            self.addenda += 1
            date = re.match(r"^\D*(\d{4})\D+(\d{1,2})\D+(\d{1,2})\D*$", m.group(1) or "")
            digits = f"{date.group(1)}{int(date.group(2)):02d}{int(date.group(3)):02d}" if date else re.sub(r"\D", "", m.group(1) or "")
            self.box = self.add(f"ad{digits}" if digits else f"ad{self.addenda}", "Addendum", "부칙", s, "", None, line, "", None, "")
            self.close("Article", "Paragraph", "Item", "SubItem", "d1", "d2", "d3", "d4")
            return True
        return False

    def heading_line(self, s: str, line: Line, strict: bool) -> bool:
        m = _RE_HEADING.match(s)
        named = bool(m) and len(s) <= _TITLE_MAX and not _RE_SENTENCE_END.search(s) and (not strict or line.centered or len(s) <= 30)
        plain = not m and line.centered and bool(self.doc.tops) and len(s) <= _TITLE_MAX and not _RE_SENTENCE_END.search(s)
        if not named and not plain:
            return False
        level = _HEAD_WORD[m.group(1)] if named else "chapter"
        k = HEAD_LEVELS.index(level)
        self.heads[level] = s
        for lower in HEAD_LEVELS[k + 1:]:
            self.heads[lower] = ""
        self.cur, self.heading = None, level
        return True

    # ── 조 · 항 · 호 · 목 ──
    def article_line(self, s: str, line: Line, strict: bool) -> bool:
        m = _RE_ARTICLE.match(s)
        titled = bool(m) and any(m.group(k) is not None for k in (4, 5, 6))
        if m and (not m.group(8) or m.group(7) or m.group(8)[0] in _CIRCLED or not titled):
            major, minor, branch, body = int(m.group(1)), m.group(2), int(m.group(3) or 0), m.group(8)
            title = (m.group(4) or m.group(5) or m.group(6) or "").strip()
            base = f"{major}-{minor}" if minor else f"{major}"
            parent = self.box if self.box is not None and self.box.kind == "Addendum" else None
            order = (major, int(minor), branch) if minor else (major, branch)
            # 넘어온 줄일 수 있어도, 제목까지 갖춘 머리이고 뒤가 인용의 꼴이 아니면 번호가 건너뛰어도 조의 머리다(지워진 조가 빠진 문서)
            loose = strict and titled and not _RE_CITE_TAIL.match(body.strip()) and self.ok(parent, "Article", order, False)
            if not loose and not self.ok(parent, "Article", order, strict) and not (not strict and self.restart(parent, order)):
                return False
            if self.box is not None and self.box.kind == "Annex":
                self.box = None
            num = f"제{base}조" + (f"의{branch}" if branch else "")
            art = self.add(f"a{base}" + (f"b{branch}" if branch else ""), "Article", num, num + (f"({title})" if title else ""), title,
                           parent, line, "", order, "Article")
            self.open["Article"] = art
            self.close("Paragraph", "Item", "SubItem")
            first = _RE_PARA.match(body.strip())
            if first:
                self.paragraph(first, line, False)
            else:
                art.head = body.strip()
            return True
        m = _RE_PARA.match(s)
        if m:
            return self.paragraph(m, line, strict)
        m = _RE_ITEM.match(s)
        if m and not _RE_DATE_TAIL.match(s):
            parent = self.open.get("Paragraph") or self.open.get("Article") or self.box
            n, branch = int(m.group(1)), int(m.group(2) or 0)
            if parent is None or not self.ok(parent, "Item", (n, branch), strict):
                return False
            num = f"제{n}호" + (f"의{branch}" if branch else "")
            self.open["Item"] = self.add(f"i{n}" + (f"b{branch}" if branch else ""), "Item", num, f"{n}{'의' + str(branch) if branch else ''}.", "",
                                         parent, line, m.group(3), (n, branch), "Item")
            self.close("SubItem")
            return True
        return self.sub_lines(s, line, strict)

    def restart(self, parent: XUnit | None, order: tuple) -> bool:
        """조 번호가 되돌아갔다 — 지금까지의 조가 모두 속 빈 머리였으면 목차였다. 버리고 처음부터 다시 센다."""
        if parent is not None or not self.doc.tops:
            return False
        if any(u.head or u.body or u.children for u in self.doc.tops):
            return False
        self.dropped_toc += len(self.doc.tops)
        self.doc.tops.clear()
        self.doc.by_addr.clear()
        self.last.clear()
        self.open.clear()
        self.box = None
        return True

    def paragraph(self, m: re.Match, line: Line, strict: bool) -> bool:
        parent = self.open.get("Article") or self.box
        n = _CIRCLED.index(m.group(1)) + 1
        if parent is None or not self.ok(parent, "Paragraph", (n, 0), strict):
            return False
        self.open["Paragraph"] = self.add(f"p{n}", "Paragraph", f"제{n}항", m.group(1), "", parent, line, m.group(2), (n, 0), "Paragraph")
        self.close("Item", "SubItem")
        return True

    def sub_lines(self, s: str, line: Line, strict: bool) -> bool:
        m = _RE_SUB.match(s)
        if m:
            parent = self.open.get("Item") or (self.numbered() if self.doc.numbering == "decimal" else None)
            n = _GANADA.index(m.group(1)) + 1
            if parent is None or not self.ok(parent, "SubItem", (n, 0), strict):
                return False
            kind = "SubItem" if self.doc.numbering == "article" else _KIND_BY_DEPTH[min(len(parent.ancestors()) + 1, 4)]
            self.open["SubItem"] = self.add(f"s{n}", kind, f"{m.group(1)}목", f"{m.group(1)}.", "", parent, line, m.group(2), (n, 0), "SubItem")
            return True
        m = _RE_SUBSUB.match(s)
        if m:
            parent, n = self.open.get("SubItem"), int(m.group(1))
            if parent is None or not self.ok(parent, "SubSubItem", (n, 0), strict):
                return False
            self.add(f"t{n}", "SubSubItem", f"{n})", f"{n})", "", parent, line, m.group(2), (n, 0), "SubSubItem")
            return True
        return False

    # ── 「12.1」 꼴의 번호 ──
    def numbered(self) -> XUnit | None:
        for d in (4, 3, 2, 1):
            if self.open.get(f"d{d}") is not None:
                return self.open[f"d{d}"]
        return None

    def decimal_line(self, s: str, line: Line, strict: bool) -> bool:
        m = _RE_DECIMAL.match(s)
        if m and not _RE_DATE_TAIL.match(s):
            nums = [int(x) for x in m.group(1).split(".")]
            depth = len(nums)
            if depth > 4:
                return False
            parent = None
            if depth > 1:
                parent = self.open.get(f"d{depth - 1}")
                if parent is None or parent.seg != "n" + "-".join(str(x) for x in nums[:-1]):
                    return False
            box = self.box if depth == 1 and self.box is not None and self.box.kind == "Addendum" else None
            holder = parent or box
            prev = self.last.get((id(holder), f"d{depth}"))
            if not self.ok(holder, f"d{depth}", (nums[-1], 0), strict) or (depth == 1 and nums[0] > (prev[0] if prev else 0) + _TOP_JUMP):
                return False
            label = ".".join(str(x) for x in nums) + ("." if depth == 1 else "")
            u = self.add("n" + "-".join(str(x) for x in nums), _KIND_BY_DEPTH[depth - 1], label, label, "", holder, line, m.group(2),
                         (nums[-1], 0), f"d{depth}", flat=box is None)
            if self.box is not None and box is None and depth == 1:
                self.box = None
            self.open[f"d{depth}"] = u
            self.close(*(f"d{k}" for k in range(depth + 1, 5)), "SubItem")
            return True
        dot = bullet(s, strict)
        if dot:
            parent = self.numbered() or self.box
            if parent is None:
                return False
            k = self.bullets[id(parent)] = self.bullets.get(id(parent), 0) + 1
            self.add(f"u{k}", _KIND_BY_DEPTH[min(len(parent.ancestors()) + 1, 4)], f"글머리표 {k}", dot[0], "", parent, line, dot[1], None, "")
            self.close("SubItem")
            return True
        return self.sub_lines(s, line, strict)


def _looks_like_title(s: str) -> bool:
    return bool(s) and len(s) <= _TITLE_MAX and not _RE_SENTENCE_END.search(s)


def _settle(doc: XDoc) -> None:
    """머리 줄의 글과 그 뒤의 문단을 제목과 글로 가른다. 「12.」 꼴은 머리 줄이 짧고 문장이 아니면 제목이다(아래에 글이나 아랫단위가 있을 때)."""
    for u in doc.all_units:
        body = " ".join(u.body)
        if u.kind in ("Addendum", "Annex"):
            u.text = body
        elif u.seg.startswith("n") and _looks_like_title(u.head) and (body or (u.children and u.parent is None)):
            u.title, u.text = u.head, body
            u.marker = f"{u.num} {u.title}"
        else:
            u.text = f"{u.head} {body}".strip()
    for u in reversed(doc.all_units):                            # 아랫단위까지 모두 삭제된 항(「② 삭제 <…> 1. 삭제 <…>」)도 삭제다
        u.tomb = bool(_RE_TOMB.match(u.text)) and all(c.tomb for c in u.children)


def split(lines: list[Line], *, code: str, title: str = "", short: str = "", kind: str = "", version: str = "", pages: int = 0,
          numbering: str | None = None) -> XDoc:
    """글의 줄 → 조문 단위의 나무. 문서의 이름 · 종류 · 판은 올리는 쪽이 준다(글에서 정하지 않는다)."""
    doc = XDoc(code=code, title=title, short=short or title, kind=kind, version=version, pages=pages,
               numbering=numbering or detect_numbering(lines))
    sp = _Splitter(doc)
    for ln in lines:
        sp.feed(ln)
    if sp.dropped_toc:
        doc.notes.insert(0, f"목차로 보고 버린 줄 {sp.dropped_toc}개")
    _settle(doc)
    if not doc.title and doc.preamble:
        doc.title = doc.preamble[0]
        doc.short = doc.short or doc.title
    return doc
