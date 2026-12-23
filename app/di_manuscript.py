"""문서 변경 영향도 분석 — 원고(표시가 든 원본)에서 글과 정답을 같이 뽑는다. 설계 `docs/design/10` 8.4. DB · LLM 을 쓰지 않는다.

가상 문서는 **정답을 먼저 정하고 글로 푼다.** 원고 하나에 조문의 글과, 그 글이 뜻하는 관계의 표시를 같이 적는다 —
표시를 걷어 내면 PDF 로 찍을 글이 되고, 표시만 모으면 정답 관계가 된다. 글과 정답이 어긋날 수 없다.

원고의 모양(한 파일 = 한 문서의 한 판)

    +++
    code = "G03"                       # 문서 코드(IRI 에 쓴다 — 대문자로 시작하는 영문 · 숫자)
    title = "투자광고 심의 지침(예시)"
    short = "광고지침"                 # 화면 이름표에 쓰는 짧은 이름(없으면 title)
    kind = "InternalGuideline"         # di_onto.NORM_KINDS
    owner = "U_comp"                   # 소관 부서(묶음 설정의 org) — 내부 문서는 반드시
    scope = ["sc_CIS"]                 # 문서 전체의 적용 범위(없으면 범위를 가리지 않는다)
    version = "2026-03-02"             # 판 — 같은 code 의 판은 이 값의 차례로 잇는다
    terms_from = ["XB"]                # 이 문서가 받아 쓰는 용어의 문서 — 표시를 빠뜨린 용어를 경고로 알린다
    [revision]                         # 둘째 판부터: 이 판을 만든 개정
    key = "rev_g03_1"
    label = "투자광고 심의 지침 개정"
    effective = "2026-03-02"
    +++
    # 제2장 심의                                         ← 편 · 장 · 절 · 관. 단위가 아니라 조의 속성이다. 수준은 글에서 읽는다(「제n편」 · 「제n장」 ·
                                                           「제n절」 · 「제n관」). 그 꼴이 아닌 머리는 `#` = 장, `##` = 절
    제7조(심사 신청) ① 마케팅 담당 부서장은 {{req ir_review LeadTime AtLeast 3 BusinessDay implements er_review|게시 예정일 3영업일 전까지}}
    {{role CCO}}에게 심사를 신청하여야 한다.             ← 단위의 머리로 시작하지 않는 줄은 앞 단위에 이어 붙는다
    @implements R01.a31.p1                               ← 글에 나타나지 않는 관계(머리 표시) — 바로 앞 단위에 붙는다
    ② {{cite a5 → exceptionTo}}에도 불구하고 …           ← 표시 문구를 안 적으면 대상의 번호에서 만든다(「제5조」)
    1. …        가. …        1) …                        ← 호 · 목 · 세목

  · 단위는 줄 머리의 번호로 가른다: `제n조(제목)` · `①` · `1.` · `가.` · `1)` · `부칙 <날짜>` · `[별표 n]` · `[서식 n]`.
    `numbering = "decimal"` 인 문서(매뉴얼 · 가이드라인)는 `12. [제목]` · `12.1 글` · `12.1.3 글` · `- 글머리표`.
    번호는 차례대로여야 한다 — 건너뛰면 오류다(줄이 앞 단위에 잘못 이어 붙은 것을 잡는다). 일부만 실은 문서는 머리말에 `partial = true`.
    `1. 삭제 <2027. 1. 4.>` 처럼 「삭제」 뿐인 줄은 글에는 남고 정답에서는 없는 단위다(지워진 자리).
  · 표시 `{{종류 인자|글에 보이는 문구}}` — 그 표시가 든 줄의 단위에 붙는다:
      cite   `{{cite 대상 → 관계 [free|stale] [REL|LLM]|문구}}`   관계 = basedOn · delegatedBy · appliesMutatis · exceptionTo · formFor · cites · citesDocument
             대상 = `a7.p1`(같은 문서) · `R01.a31.p1`(다른 문서) · `a3..a5`(부터 ~ 까지) · `a3,a5`(여럿) · `R01`(문서 인용)
             문구를 적으면 대상의 번호가 그 안에 있는지 본다(`free` = 「전항」 처럼 번호가 없는 문구 · `stale` = 일부러 남긴 옛 번호)
             층을 안 적으면 그 관계의 층(규칙이 읽는 인용은 REL)이다. 번호 없이 뜻으로만 가리킨 인용은 `LLM` 이라고 적는다
      req    `{{req 이름 종류 [방향 값 단위] [implements 요건] [defers 요건] [covered 요건] [rule] [implicit] [label "…"]|문구}}`
             값을 외부에 맡긴 요건은 값 자리에 `-`. `rule` = 규칙이 잇는 이행(그 조문을 인용했고 종류와 단위가 같다) — 관계(규칙) 층.
             `covered` = 새로 생긴 요건을 이미 받고 있는 내부 요건(개정판의 원고에 적는다). `implicit` = 문구에 숫자가 없다(「분기별로」)
      def    `{{def 용어 [adopts 용어] [using 용어] [covered 용어] [alias "…"] [valid doc|part|chapter|section|subsection|article]|이름}}`
             `covered` = 새로 생긴 용어와 같은 것을 이미 다른 이름으로 부르는 내부 용어(개정판의 원고에 적는다) — 그 내부 용어를 쓰는 조문이
             「새 용어가 가리키는 것을 이미 다루는 조문」 으로 나온다(변경 층에 `내부 용어 adoptsTerm 새 용어`)
      term   `{{term 용어 [named]|문구}}`   `named` = 조 번호 없이 문서 이름으로만 가리킨 다른 문서의 용어
      role   `{{role 역할|문구}}`           scope  `{{scope 범위|문구}}`
  · 머리 표시 `@종류 …`(글에 나타나지 않는다 — 바로 앞 단위에 붙는다. 조에 붙이려면 조의 머리를 한 줄로 따로 적고 그 아래에 둔다):
      `@implements 대상`(글에 인용이 없는 이행 — LLM 층) · `@topic 주제` · `@role 역할` · `@scope 범위` · `@req 이름 종류 …`(문구 없는 요건) ·
      `@rel 관계 대상 [층]`(글에 인용이 없는 단위끼리의 관계) · `@decoy 까닭`(관계처럼 보이지만 아닌 곳 — 뽑기를 잴 때 쓴다) · `@note …`
      개정판에서만: `@was 옛 자리` · `@new`(같은 자리의 옛 조문과 다른 새 조문) · `@aspect 성격…` · `@effective 날짜 [for 범위]`
  · `//` 로 시작하는 줄은 원고의 주석이다(글에도 정답에도 들지 않는다).

묶음 설정 `space.toml`(원고 폴더에 하나): `disjoint`(서로소인 범위의 짝) · `[company]`(key · label · licenses) · `[scope.X]`(label · broader · aliases — 글에서 쓰는 다른 이름, 규칙으로 뽑을 때의 사전 `di_extract.names_of`) ·
`[org.X]`(label) · `[role.X]`(label · member_of) · `[topic.X]`(label · broader) · `[approval]`(문서 종류 = 승인 기구).

판과 정체성(설계 4.3): 조문의 정체성은 번호가 아니다. 첫 판의 자리가 이름이 되고, 뒤 판에서 번호가 밀린 단위는 `@was` 로 앞 판의 자리를 적는다
(그 아랫단위는 따라간다). 밀려난 자리에 새로 들어온 단위는 이름 끝에 `v2` 가 붙는다. 앞뒤 판을 견주면 변경 사건이 나온다(`Corpus.changes`) —
신설 · 삭제 · 번호 이동은 저절로, 개정의 성격은 표시에서 읽히는 것(값 · 용어의 이름 · 범위)은 저절로, 나머지는 `@aspect` 로 적는다
(`@aspect` 를 적으면 그것이 전부다 — 표시에서 읽힌 성격이 빠지면 경고한다). 개정으로 새로 생긴 것은 모두 변경 층에 적힌다: 새 단위의 구조와
표시 전부, 있던 단위에 새로 적힌 요건 · 용어 · 범위, 그리고 있던 단위에 **새로 적힌 관계**(고친 글에 「제1항에도 불구하고」 가 들어왔다).
새로 적힌 관계의 대상은 그 변경에도 실린다(`Change.refers` — 어느 변경이 적었는지가 남는다). 제목이 같은 조가 앞 판의 다른 번호에 있으면 `@was` 를 빠뜨린 것 같다고 경고한다.
대상의 자리는 **그 글을 쓴 때의 번호**로 적는다: 가리키는 문서의 판 가운데 이 원고의 `version` 보다 늦지 않은 마지막 판의 번호다.
"""
from __future__ import annotations

import html as _html
import re
import shlex
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from app import di_onto as O
from app.di_facts import Facts

CITE_RELS = (*O.CITED_RELS, "citesDocument")
ASPECTS = tuple(n for n, _ in O.ENUMS["aspect"])
VALID_IN = ("doc", "part", "chapter", "section", "subsection", "article")
HEAD_LEVELS = ("part", "chapter", "section", "subsection")       # 편 · 장 · 절 · 관 — 윗수준이 바뀌면 아랫수준은 비운다
_HEAD_WORD = {"편": "part", "장": "chapter", "절": "section", "관": "subsection"}
_KIND_BY_DEPTH = ("Article", "Paragraph", "Item", "SubItem", "SubSubItem")
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_GANADA = "가나다라마바사아자차카타파하"
_META = ("implements", "topic", "role", "scope", "req", "rel", "was", "new", "aspect", "effective", "decoy", "note")
HIDDEN_RELS = (*CITE_RELS, "implements")     # 글에 인용이 없는 관계로 적을 수 있는 것

_RE_HEAD = re.compile(r"^(#{1,4})\s+(.*)$")
_RE_HEAD_LEVEL = re.compile(r"^제\s*\d+\s*(편|장|절|관)(?=\s|$)")
_RE_ARTICLE = re.compile(r"^제(\d+)(?:-(\d+))?조(?:의(\d+))?(?:\(([^)]*)\)|(?=\s+삭제))\s*(.*)$")
_RE_PARA = re.compile(rf"^([{_CIRCLED}])\s*(.*)$")
_RE_ITEM = re.compile(r"^(\d+)(?:의(\d+))?\.\s+(.*)$")
_RE_SUB = re.compile(rf"^([{_GANADA}])\.\s+(.*)$")
_RE_SUBSUB = re.compile(r"^(\d+)\)\s+(.*)$")
_RE_ADDENDUM = re.compile(r"^부칙(?:\s*<([^>]*)>)?\s*$")
_RE_ANNEX = re.compile(r"^\[(별표|별지|서식)\s*(\d+)\]\s*(.*)$")
_RE_DECIMAL = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(?:\[([^\]]*)\]\s*)?(.*)$")
_RE_BULLET = re.compile(r"^[-•]\s+(.*)$")
_RE_MARK = re.compile(r"\{\{\s*(\w+)\s*([^|{}]*?)\s*(?:\|([^{}]*))?\}\}")
_RE_SEG = re.compile(r"^[a-z]+\d[0-9a-z\-]*$")
_RE_CODE = re.compile(r"^[A-Z][A-Za-z0-9]*$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_RE_TOMB = re.compile(r"^삭제(\s*<[^>]*>)?\.?$")
_RE_QUOTED = re.compile(r'「[^」]*」|"[^"]*"|“[^”]*”')        # 문서 · 별표 · 서식의 이름처럼 따옴표로 묶어 적은 것


class ManuscriptError(ValueError):
    """원고의 잘못 — 한 번에 전부 모아 알린다."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("원고에 고칠 곳이 있습니다:\n  " + "\n  ".join(self.errors))


@dataclass(eq=False)
class Mark:
    kind: str                                   # cite · req · def · term · role · scope · topic
    line: int
    display: str | None = None                  # 원고가 적은 문구(없으면 만든다)
    hidden: bool = False                        # 머리 표시에서 온 것 — 글에 나타나지 않는다
    start: int = 0                              # 단위의 글 안에서의 자리
    end: int = 0
    shown: str = ""                             # 글에 실제로 보이는 문구
    name: str = ""                              # 요건 · 용어 · 역할 · 범위 · 주제의 이름(cite 는 원고에 적힌 대상 글)
    flags: set[str] = field(default_factory=set)
    # cite
    rel: str = ""
    layer: str | None = None
    targets: list[tuple[str, str]] = field(default_factory=list)     # (문서 코드, 정체성) — 문서 인용이면 정체성이 ""
    # req
    pkind: str = ""
    direction: str | None = None
    value: float | int | None = None
    punit: str | None = None
    implements: list[str] = field(default_factory=list)
    defers: list[str] = field(default_factory=list)
    covered: list[str] = field(default_factory=list)
    label: str | None = None
    # def
    adopts: list[str] = field(default_factory=list)
    using: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)
    valid: str = "doc"


@dataclass(eq=False)
class Unit:
    seg: str                                    # 자리 조각: a7 · p1 · i2 · s1 · t1 · n12-1 · u1 · ad20261015 · xt1 · xf1
    addr: str                                   # 이 판에서의 자리(번호에서 나온다): a7_p1_i2 · n12-1 · ad20261015_a1
    kind: str
    num: str                                    # 번호 이름표 조각: 제7조 · 제1항 · 제2호 · 가목 · 1) · 12.1 · 별표 1
    marker: str                                 # 글에 찍는 머리: 제7조(심사 신청) · ① · 1. · 가. · 1) · 12.1
    title: str
    parent: Unit | None
    line: int
    raw: str = ""                               # 표시가 든 글(자기 줄만 — 아랫단위의 글은 들지 않는다)
    part: str = ""                              # 편 · 장 · 절 · 관의 머리 글(없으면 빈 글)
    chapter: str = ""
    section: str = ""
    subsection: str = ""
    meta: list[tuple[str, str, int]] = field(default_factory=list)       # (종류, 값, 줄)
    children: list[Unit] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    text: str = ""                              # 표시를 걷어 낸 글
    key: str = ""                               # 정체성(문서 안의 이름) — 판을 잇고 나서 정해진다
    was: str | None = None                      # 앞 판에서의 자리(옮겨진 단위와 그 아랫단위)
    fresh: bool = False                         # `@new` — 앞 판의 같은 자리에 있던 조문과 다른 새 조문이다
    tomb: bool = False                          # 「삭제」 뿐인 줄 — 글에는 남고 정답에는 없다

    def ancestors(self) -> list[Unit]:
        return [] if self.parent is None else [self.parent, *self.parent.ancestors()]

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def metas(self, kind: str) -> list[tuple[str, int]]:
        return [(v, ln) for k, v, ln in self.meta if k == kind]


@dataclass(eq=False)
class Doc:
    code: str
    title: str
    short: str
    kind: str
    version: str
    numbering: str = "article"
    partial: bool = False
    owner: str | None = None
    scopes: list[str] = field(default_factory=list)
    terms_from: list[str] = field(default_factory=list)         # 이 문서가 받아 쓰는 용어의 문서 — 표시되지 않은 용어를 찾을 때만 쓴다
    revision: dict | None = None
    path: str = ""
    tops: list[Unit] = field(default_factory=list)
    by_addr: dict[str, Unit] = field(default_factory=dict)
    by_key: dict[str, Unit] = field(default_factory=dict)
    reqs: dict[str, tuple[Unit, Mark]] = field(default_factory=dict)       # 이 판에 적힌 요건 → (단위, 표시)
    terms: dict[str, tuple[Unit, Mark]] = field(default_factory=dict)      # 이 판이 정의한 용어

    @property
    def all_units(self) -> list[Unit]:
        """글에 있는 줄 전부(지워진 자리까지)."""
        return [u for t in self.tops for u in t.walk()]

    @property
    def units(self) -> list[Unit]:
        """정답의 단위 — 지워진 자리와 그 아래는 빠진다."""
        return [u for u in self.all_units if not u.tomb and not any(a.tomb for a in u.ancestors())]

    @property
    def internal(self) -> bool:
        return self.kind.startswith("Internal")

    def where(self, line: int) -> str:
        return f"{self.path or self.code}:{line}"


@dataclass(frozen=True)
class Change:
    key: str
    doc: str
    revision: str
    unit: str                                   # 정체성(문서 코드까지 붙인 이름)
    change_type: str
    aspects: tuple[str, ...] = ()
    requirement: str | None = None
    term: str | None = None
    old_value: float | int | None = None
    new_value: float | int | None = None
    old_label: str | None = None
    new_label: str | None = None
    effective: str | None = None
    effective_for: str | None = None
    refers: tuple[str, ...] = ()                # 이 변경이 새로 적은 관계의 대상(단위) — 신설 단위가 적은 것, 있던 단위에 새로 적힌 것

    def signature(self) -> tuple:
        """변경의 이름(key)을 뺀 내용 — 두 길로 만든 변경을 견줄 때 쓴다."""
        return (self.revision, self.unit, self.change_type, tuple(sorted(self.aspects)), self.requirement, self.term, self.old_value,
                self.new_value, self.old_label, self.new_label, self.effective, self.effective_for, tuple(sorted(self.refers)))


def _new_cites(old: Unit | None, u: Unit) -> list[tuple[str, str, str]]:
    """개정으로 새로 적힌 관계 — (관계, 문서 코드, 정체성). 새 단위(`old` 없음)는 적은 것 전부, 있던 단위는 앞 판에 없던 것만. 문서 인용은 뺀다."""
    had = {(m.rel, code, tkey) for m in old.marks if m.kind == "cite" for code, tkey in m.targets} if old is not None else set()
    return list(dict.fromkeys((m.rel, code, tkey) for m in u.marks if m.kind == "cite" for code, tkey in m.targets
                              if tkey and (m.rel, code, tkey) not in had))


def _refers(cites: list[tuple[str, str, str]]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(f"{code}_{tkey}" for _, code, tkey in cites))


# ── 원고 읽기 ────────────────────────────────────────────────────────────────
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]")      # 줄바꿈(\n · \r)과 탭을 뺀 제어 문자


def _split_front(text: str, path: str) -> tuple[dict, list[tuple[int, str]]]:
    # 제어 문자는 받은 글의 깨진 글자다(공개 화면의 본문에서 가운뎃점 자리에 U+009E 가 온 일이 있다). 보이지 않는데 PDF 로 찍으면
    # 뽑은 글에서 다른 자리로 밀려 그 줄이 통째로 어긋난다 — 그리고 몇몇은 `splitlines` 가 줄을 가르는 글자다. 읽기 전에 막는다
    bad = [(text.count("\n", 0, m.start()) + 1, ord(m.group())) for m in _CONTROL.finditer(text)]
    if bad:
        raise ManuscriptError([f"{path}:{n} 제어 문자가 있습니다(U+{code:04X}) — 보이지 않는 깨진 글자입니다. 지우거나 맞는 글자로 바꿔 주세요" for n, code in bad])
    lines = text.splitlines()
    if not lines or lines[0].strip() != "+++":
        raise ManuscriptError([f"{path}:1 원고는 `+++` 로 시작하는 머리말이 있어야 합니다"])
    end = next((k for k in range(1, len(lines)) if lines[k].strip() == "+++"), None)
    if end is None:
        raise ManuscriptError([f"{path}:1 머리말을 닫는 `+++` 가 없습니다"])
    try:
        head = tomllib.loads("\n".join(lines[1:end]))
    except tomllib.TOMLDecodeError as e:
        raise ManuscriptError([f"{path}: 머리말(TOML)을 읽지 못했습니다 — {e}"]) from None
    return head, [(k + 1, lines[k]) for k in range(end + 1, len(lines))]


def _num(v: str) -> float | int:
    f = float(v)
    return int(f) if f == int(f) else f


def _words(s: str, where: str, errors: list[str]) -> list[str]:
    try:
        return shlex.split(s.replace("->", " → ").replace("→", " → "))
    except ValueError as e:
        errors.append(f"{where} 표시의 따옴표가 맞지 않습니다 — {e}")
        return []


def _parse_mark(kind: str, body: str, display: str | None, line: int, where: str, errors: list[str], hidden: bool = False) -> Mark | None:
    """표시 하나의 인자를 읽는다. 대상이 실제로 있는지는 `Corpus` 가 본다."""
    w = _words(body, where, errors)
    m = Mark(kind, line, display, hidden)
    enum = {k: {n for n, _ in v} for k, v in O.ENUMS.items()}

    def bad(msg: str) -> None:
        errors.append(f"{where} {{{{{kind} …}}}} {msg}")

    if kind == "cite":
        if len(w) < 3 or w[1] != "→":
            bad("는 `대상 → 관계` 꼴이어야 합니다")
            return None
        m.name, m.rel, m.flags = w[0], w[2], set(w[3:])
        if m.rel not in CITE_RELS:
            bad(f"모르는 관계입니다: {m.rel} (쓸 수 있는 것: {', '.join(CITE_RELS)})")
        layers = m.flags & {"REL", "LLM"}
        if len(layers) > 1:
            bad("층은 REL 또는 LLM 하나입니다")
        m.layer = next(iter(layers), None)
        m.flags -= layers
        if m.flags - {"free", "stale"}:
            bad(f"모르는 꼬리표입니다: {', '.join(sorted(m.flags - {'free', 'stale'}))}")
    elif kind == "req":
        if len(w) < 2:
            bad("는 `이름 종류 …` 로 시작해야 합니다")
            return None
        m.name, m.pkind, rest = w[0], w[1], w[2:]
        if m.pkind not in enum["paramKind"]:
            bad(f"모르는 요건 종류입니다: {m.pkind}")
        if rest and rest[0] in enum["direction"]:
            if len(rest) < 3:
                bad("방향 뒤에는 값과 단위가 와야 합니다")
                return None
            m.direction, val, m.punit, rest = rest[0], rest[1], rest[2], rest[3:]
            if m.punit not in enum["paramUnit"]:
                bad(f"모르는 단위입니다: {m.punit}")
            if val != "-":
                try:
                    m.value = _num(val)
                except ValueError:
                    bad(f"값이 숫자가 아닙니다: {val}")
        k = 0
        while k < len(rest):
            t = rest[k]
            if t in ("implements", "defers", "covered", "label") and k + 1 < len(rest):
                if t == "label":
                    m.label = rest[k + 1]
                else:
                    getattr(m, t).append(rest[k + 1])
                k += 2
            elif t in ("rule", "implicit"):
                m.flags.add(t)
                k += 1
            else:
                bad(f"읽지 못한 낱말입니다: {t}")
                k += 1
    elif kind == "def":
        if not w:
            bad("에 용어의 이름이 없습니다")
            return None
        m.name, rest, k = w[0], w[1:], 0
        while k < len(rest):
            t = rest[k]
            if t in ("adopts", "using", "covered", "alias", "valid") and k + 1 < len(rest):
                if t == "valid":
                    m.valid = rest[k + 1]
                    if m.valid not in VALID_IN:
                        bad(f"통하는 자리는 {', '.join(VALID_IN)} 가운데 하나입니다: {m.valid}")
                else:
                    {"adopts": m.adopts, "using": m.using, "covered": m.covered, "alias": m.aliases}[t].append(rest[k + 1])
                k += 2
            else:
                bad(f"읽지 못한 낱말입니다: {t}")
                k += 1
    elif kind in ("term", "role", "scope", "topic"):
        if not w:
            bad("에 이름이 없습니다")
            return None
        m.name, m.flags = w[0], set(w[1:])
        if m.flags - ({"named"} if kind == "term" else set()):
            bad(f"모르는 꼬리표입니다: {', '.join(sorted(m.flags))}")
    else:
        errors.append(f"{where} 모르는 표시입니다: {{{{{kind} …}}}}")
        return None
    return m


def _follows(prev: tuple | None, cur: tuple) -> bool:
    """번호가 앞 번호의 바로 다음인가. 번호 = (큰 번호, [하이픈 뒤 번호,] 가지번호)."""
    if prev is None:
        return cur[-1] == 0 and cur[-2] == 1
    *pm, pb = prev
    *cm, cb = cur
    if pm == cm:                                # 같은 번호의 가지: 제7조 → 제7조의2 → 제7조의3
        return cb == (2 if pb == 0 else pb + 1)
    if cb != 0:
        return False
    if len(cm) == 1:
        return cm[0] == pm[0] + 1
    return cm == [pm[0], pm[1] + 1] or (cm[0] == pm[0] + 1 and cm[1] == 1)     # 제2-44조 → 제2-45조 · 제3-1조


class _Reader:
    """원고의 줄을 단위의 나무로 만든다."""

    def __init__(self, doc: Doc, errors: list[str]):
        self.doc, self.errors = doc, errors
        self.heads = dict.fromkeys(HEAD_LEVELS, "")
        self.cur: Unit | None = None            # 지금 글이 이어 붙는 단위
        self.box: Unit | None = None            # 열려 있는 부칙 · 별표
        self.open: dict[str, Unit | None] = {}  # 종류 → 지금 열려 있는 단위
        self.last: dict[tuple[int, str], tuple] = {}
        self.bullets: dict[int, int] = {}
        self.addenda = 0

    def head(self, hashes: int, text: str, line: int) -> None:
        """편 · 장 · 절 · 관의 머리. 수준은 글에서 읽고(「제n편」 …), 그 꼴이 아니면 `#` 의 수로(하나 = 장, 둘 = 절)."""
        m = _RE_HEAD_LEVEL.match(text)
        if m:
            level = _HEAD_WORD[m.group(1)]
        elif hashes <= 2:
            level = ("chapter", "section")[hashes - 1]
        else:
            self.errors.append(f"{self.doc.where(line)} 머리의 수준을 알 수 없습니다(「제n편 · 장 · 절 · 관」 꼴이 아니면 # 또는 ## 만): {text[:30]}")
            return
        k = HEAD_LEVELS.index(level)
        self.heads[level] = text
        for lower in HEAD_LEVELS[k + 1:]:
            self.heads[lower] = ""
        self.cur = None

    def add(self, seg: str, kind: str, num: str, marker: str, title: str, parent: Unit | None, line: int, body: str,
            order: tuple | None, family: str, flat: bool = False) -> Unit:
        addr = seg if parent is None or flat else f"{parent.addr}_{seg}"
        u = Unit(seg, addr, kind, num, marker, title, parent, line, raw=body.strip(), **self.heads)
        if order is not None:
            sibs = (id(parent), family)
            prev = self.last.get(sibs)
            if prev is not None and order <= prev:
                self.errors.append(f"{self.doc.where(line)} 번호가 차례대로가 아닙니다: {marker}")
            elif not self.doc.partial and not _follows(prev, order) and not (kind == "Article" and prev is None):
                self.errors.append(f"{self.doc.where(line)} 번호를 건너뛰었습니다: {marker} — 줄이 앞 단위에 잘못 이어 붙지 않았는지 보세요"
                                   "(문서의 일부만 실었으면 머리말에 partial = true)")
            self.last[sibs] = order
        (parent.children if parent else self.doc.tops).append(u)
        if addr in self.doc.by_addr:
            self.errors.append(f"{self.doc.where(line)} 같은 자리가 두 번 나옵니다: {addr}")
        self.doc.by_addr[addr] = u
        self.cur = u
        return u

    def need(self, kind: str, line: int, what: str) -> Unit | None:
        u = self.open.get(kind)
        if u is None:
            self.errors.append(f"{self.doc.where(line)} {what}")
        return u

    def close(self, *kinds: str) -> None:
        for k in kinds:
            self.open[k] = None

    # ── 조 · 항 · 호 · 목 ──
    def article_line(self, s: str, line: int) -> bool:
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
            date = re.match(r"^\D*(\d{4})\D+(\d{1,2})\D+(\d{1,2})\D*$", m.group(1) or "")       # 「2026.9.10」 도 여덟 자리로
            digits = f"{date.group(1)}{int(date.group(2)):02d}{int(date.group(3)):02d}" if date else re.sub(r"\D", "", m.group(1) or "")
            seg = f"ad{digits}" if digits else f"ad{self.addenda}"
            self.box = self.add(seg, "Addendum", "부칙", s, "", None, line, "", None, "")
            self.close("Article", "Paragraph", "Item", "SubItem", "d1", "d2", "d3", "d4")
            return True
        if self.doc.numbering == "decimal":
            return self.decimal_line(s, line)
        m = _RE_ARTICLE.match(s)
        if m:
            major, minor, branch, title, body = int(m.group(1)), m.group(2), int(m.group(3) or 0), (m.group(4) or "").strip(), m.group(5)
            base = f"{major}-{minor}" if minor else f"{major}"
            seg = f"a{base}" + (f"b{branch}" if branch else "")
            num = f"제{base}조" + (f"의{branch}" if branch else "")
            parent = self.box if self.box is not None and self.box.kind == "Addendum" else None
            if self.box is not None and self.box.kind == "Annex":
                self.box = None
            order = (major, int(minor), branch) if minor else (major, branch)
            art = self.add(seg, "Article", num, num + (f"({title})" if title else ""), title, parent, line, "", order, "Article")
            self.open["Article"] = art
            self.close("Paragraph", "Item", "SubItem")
            first = _RE_PARA.match(body.strip())
            if first:
                self.paragraph(first, line)
            else:
                art.raw = body.strip()
            return True
        m = _RE_PARA.match(s)
        if m:
            self.paragraph(m, line)
            return True
        m = _RE_ITEM.match(s)
        if m:
            parent = self.open.get("Paragraph") or self.open.get("Article") or self.box
            if parent is None:
                self.errors.append(f"{self.doc.where(line)} 호가 붙을 조나 항이 없습니다: {s[:20]}")
                return True
            n, branch = int(m.group(1)), int(m.group(2) or 0)
            seg = f"i{n}" + (f"b{branch}" if branch else "")
            num = f"제{n}호" + (f"의{branch}" if branch else "")
            self.open["Item"] = self.add(seg, "Item", num, f"{n}{'의' + str(branch) if branch else ''}.", "", parent, line, m.group(3),
                                         (n, branch), "Item")
            self.close("SubItem")
            return True
        return self.sub_lines(s, line)

    def paragraph(self, m: re.Match, line: int) -> None:
        parent = self.open.get("Article") or self.box
        if parent is None:
            self.errors.append(f"{self.doc.where(line)} 항이 붙을 조가 없습니다")
            return
        n = _CIRCLED.index(m.group(1)) + 1
        self.open["Paragraph"] = self.add(f"p{n}", "Paragraph", f"제{n}항", m.group(1), "", parent, line, m.group(2), (n, 0), "Paragraph")
        self.close("Item", "SubItem")

    def sub_lines(self, s: str, line: int) -> bool:
        m = _RE_SUB.match(s)
        if m:
            parent = self.open.get("Item") or (self.numbered() if self.doc.numbering == "decimal" else None)
            if parent is None:
                self.errors.append(f"{self.doc.where(line)} 목이 붙을 호가 없습니다: {s[:20]}")
                return True
            n = _GANADA.index(m.group(1)) + 1
            kind = "SubItem" if self.doc.numbering == "article" else _KIND_BY_DEPTH[min(len(parent.ancestors()) + 1, 4)]
            self.open["SubItem"] = self.add(f"s{n}", kind, f"{m.group(1)}목", f"{m.group(1)}.", "", parent, line, m.group(2), (n, 0), "SubItem")
            return True
        m = _RE_SUBSUB.match(s)
        if m:
            parent = self.open.get("SubItem")
            if parent is None:
                self.errors.append(f"{self.doc.where(line)} 세목이 붙을 목이 없습니다: {s[:20]}")
                return True
            n = int(m.group(1))
            self.add(f"t{n}", "SubSubItem", f"{n})", f"{n})", "", parent, line, m.group(2), (n, 0), "SubSubItem")
            return True
        return False

    # ── 「12.1」 꼴의 번호 ──
    def numbered(self) -> Unit | None:
        for d in (4, 3, 2, 1):
            if self.open.get(f"d{d}") is not None:
                return self.open[f"d{d}"]
        return None

    def decimal_line(self, s: str, line: int) -> bool:
        m = _RE_DECIMAL.match(s)
        if m:
            nums = [int(x) for x in m.group(1).split(".")]
            depth, title, body = len(nums), (m.group(2) or "").strip(), m.group(3)
            if depth > 4:
                self.errors.append(f"{self.doc.where(line)} 번호가 너무 깊습니다: {m.group(1)}")
                return True
            parent = None
            if depth > 1:
                parent = self.open.get(f"d{depth - 1}")
                want = "n" + "-".join(str(x) for x in nums[:-1])
                if parent is None or parent.seg != want:
                    self.errors.append(f"{self.doc.where(line)} 윗번호가 없습니다: {m.group(1)} ({'.'.join(str(x) for x in nums[:-1])} 아래가 아니다)")
                    return True
            label = ".".join(str(x) for x in nums) + ("." if depth == 1 else "")
            seg = "n" + "-".join(str(x) for x in nums)
            box = self.box if depth == 1 and self.box is not None and self.box.kind == "Addendum" else None
            u = self.add(seg, _KIND_BY_DEPTH[depth - 1], label, label + (f" {title}" if title else ""), title, parent or box, line, body,
                         (nums[-1], 0), f"d{depth}", flat=box is None)
            if self.box is not None and box is None and depth == 1:
                self.box = None
            self.open[f"d{depth}"] = u
            self.close(*(f"d{k}" for k in range(depth + 1, 5)), "SubItem")
            return True
        m = _RE_BULLET.match(s)
        if m:
            parent = self.numbered() or self.box
            if parent is None:
                self.errors.append(f"{self.doc.where(line)} 글머리표가 붙을 단위가 없습니다")
                return True
            k = self.bullets[id(parent)] = self.bullets.get(id(parent), 0) + 1
            self.add(f"u{k}", _KIND_BY_DEPTH[min(len(parent.ancestors()) + 1, 4)], f"글머리표 {k}", "-", "", parent, line, m.group(1), None, "")
            self.close("SubItem")
            return True
        return self.sub_lines(s, line)


def parse(text: str, path: str = "") -> Doc:
    """원고 한 편을 읽는다(구조와 표시까지 — 표시가 가리키는 대상은 `Corpus` 가 푼다)."""
    head, lines = _split_front(text, path)
    errors: list[str] = []
    for need in ("code", "title", "kind", "version"):
        if not head.get(need):
            errors.append(f"{path}: 머리말에 {need} 가 없습니다")
    if errors:
        raise ManuscriptError(errors)
    doc = Doc(code=str(head["code"]), title=str(head["title"]), short=str(head.get("short") or head["title"]), kind=str(head["kind"]),
              version=str(head["version"]), numbering=str(head.get("numbering", "article")), partial=bool(head.get("partial", False)),
              owner=head.get("owner"), scopes=list(head.get("scope", [])), terms_from=list(head.get("terms_from", [])),
              revision=head.get("revision"), path=path)
    if not _RE_CODE.match(doc.code):
        errors.append(f"{path}: 문서 코드는 대문자로 시작하는 영문 · 숫자입니다: {doc.code}")
    if doc.kind not in O.NORM_KINDS:
        errors.append(f"{path}: 모르는 문서 종류입니다: {doc.kind}")
    if doc.numbering not in ("article", "decimal"):
        errors.append(f"{path}: numbering 은 article 또는 decimal 입니다: {doc.numbering}")
    if doc.internal and not doc.owner:
        errors.append(f"{path}: 내부 문서에는 소관 부서(owner)가 있어야 합니다")
    unknown = set(head) - {"code", "title", "short", "kind", "version", "numbering", "partial", "owner", "scope", "terms_from", "revision"}
    if unknown:
        errors.append(f"{path}: 머리말에 모르는 항목이 있습니다: {', '.join(sorted(unknown))}")

    r = _Reader(doc, errors)
    for no, rawline in lines:
        s = rawline.strip()
        if not s or s.startswith("//"):
            continue
        if s.startswith("@"):
            kind, _, val = s[1:].partition(" ")
            if kind not in _META:
                errors.append(f"{doc.where(no)} 모르는 머리 표시입니다: @{kind}")
            elif r.cur is None:
                errors.append(f"{doc.where(no)} 머리 표시 앞에 단위가 없습니다: {s}")
            else:
                r.cur.meta.append((kind, val.strip(), no))
            continue
        h = _RE_HEAD.match(s)
        if h:
            r.head(len(h.group(1)), h.group(2).strip(), no)
            continue
        if r.article_line(s, no):
            continue
        if r.cur is None:
            errors.append(f"{doc.where(no)} 어느 단위의 글인지 알 수 없습니다(단위의 머리 없이 글이 시작됐다): {s[:30]}")
        else:
            r.cur.raw = f"{r.cur.raw} {s}".strip()
    for u in doc.all_units:
        _read_marks(doc, u, errors)
    if not doc.tops:
        errors.append(f"{path}: 조문이 하나도 없습니다")
    if errors:
        raise ManuscriptError(errors)
    return doc


def _read_marks(doc: Doc, u: Unit, errors: list[str]) -> None:
    """단위의 글과 머리 표시에서 표시를 읽는다. 글 안의 자리는 `Corpus` 가 문구를 정한 뒤에 잡는다."""
    where = doc.where(u.line)
    if _RE_TOMB.match(u.raw) and not u.children:
        u.tomb = True
    for m in _RE_MARK.finditer(u.raw):
        mark = _parse_mark(m.group(1), m.group(2), m.group(3), u.line, where, errors)
        if mark is None:
            continue
        if mark.kind == "topic":
            errors.append(f"{where} 주제는 머리 표시(@topic)로 적습니다")
            continue
        if mark.display is not None and not mark.display.strip():
            errors.append(f"{where} {{{{{mark.kind} …|}}}} 문구가 비어 있습니다")
        mark.start, mark.end = m.start(), m.end()          # 지금은 원고 안의 자리 — 글을 만들 때 글 안의 자리로 바뀐다
        u.marks.append(mark)
    if "{{" in _RE_MARK.sub("", u.raw) or "}}" in _RE_MARK.sub("", u.raw):
        errors.append(f"{where} 닫히지 않았거나 겹친 표시가 있습니다")
    for kind, val, line in u.meta:
        w = doc.where(line)
        if kind == "implements":
            for t in re.split(r"[,\s]+", val):
                if t:
                    u.marks.append(Mark("cite", line, hidden=True, name=t, rel="implements"))
        elif kind == "rel":
            parts = val.split()
            if len(parts) not in (2, 3) or (len(parts) == 3 and parts[2] not in ("REL", "LLM")):
                errors.append(f"{w} @rel 은 `관계 대상 [REL|LLM]` 입니다: {val}")
            elif parts[0] not in HIDDEN_RELS:
                errors.append(f"{w} @rel 로 적을 수 있는 관계는 {', '.join(HIDDEN_RELS)} 입니다: {parts[0]}")
            else:
                u.marks.append(Mark("cite", line, hidden=True, name=parts[1], rel=parts[0], layer=parts[2] if len(parts) == 3 else None))
        elif kind in ("topic", "role", "scope"):
            for t in re.split(r"[,\s]+", val):
                if t:
                    u.marks.append(Mark(kind, line, hidden=True, name=t))
        elif kind == "req":
            mark = _parse_mark("req", val, None, line, w, errors, hidden=True)
            if mark is not None:
                u.marks.append(mark)
        elif kind == "was":
            u.was = _addr_of(val.strip(), w, errors)
        elif kind == "new":
            u.fresh = True
        elif kind == "aspect":
            for a in re.split(r"[,\s]+", val):
                if a and a not in ASPECTS:
                    errors.append(f"{w} 모르는 변경 성격입니다: {a} (쓸 수 있는 것: {', '.join(ASPECTS)})")
        elif kind == "effective":
            parts = val.split()
            if not parts or not _RE_DATE.match(parts[0]) or (len(parts) > 1 and (len(parts) != 3 or parts[1] != "for")):
                errors.append(f"{w} @effective 는 `YYYY-MM-DD [for 범위]` 입니다: {val}")


def _addr_of(token: str, where: str, errors: list[str]) -> str | None:
    """`a7.p1` → `a7_p1`(문서 안의 자리)."""
    segs = token.split(".")
    if not token or not all(_RE_SEG.match(x) for x in segs):
        errors.append(f"{where} 자리를 읽지 못했습니다: {token}")
        return None
    return "_".join(segs)


# ── 이름표 ───────────────────────────────────────────────────────────────────
def _chain(u: Unit) -> list[Unit]:
    """맨 윗단위부터 이 단위까지."""
    return [*reversed(u.ancestors()), u]


def cite_label(u: Unit) -> str:
    """인용할 때 적는 번호: `제7조제1항제2호가목` · `12.1` · `부칙 제1조` · `별표 1`. 글머리표는 윗단위의 번호다."""
    chain = [x for x in _chain(u) if not x.seg.startswith("u")]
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


def cite_text(src: Unit, tgt: Unit, same_doc: bool) -> str:
    """문구를 적지 않은 인용에 찍는 글. 제목이 있는 「12.」 꼴은 제목까지 적는다(「12. 광고 일정 수립」) — 번호만으로는 문장이 되지 않는다."""
    if tgt.seg.startswith("n") and tgt.parent is None and tgt.title:
        return f"「{tgt.num} {tgt.title}」"
    return relative_label(src, tgt) if same_doc else cite_label(tgt)


def relative_label(src: Unit, tgt: Unit) -> str:
    """같은 문서 안에서 가리킬 때의 번호 — 같은 조 안이면 조를, 같은 항 안이면 항까지 뺀다(「제2항」 · 「제1호」)."""
    a, b = _chain(src), _chain(tgt)
    if a[0] is not b[0] or tgt in a or a[0].seg.startswith("n") or a[0].kind in ("Addendum", "Annex"):
        return cite_label(tgt)
    k = 0
    while k < len(a) and k < len(b) and a[k] is b[k]:
        k += 1
    return "".join(x.num for x in b[k:] if not x.seg.startswith("u")) or cite_label(tgt)


def unit_label(doc: Doc, u: Unit) -> str:
    """화면의 이름표: `투자광고 심의 지침 제7조(심사 신청)` · `… 제7조 제1항` · `… 12.(광고 일정 수립)` · `… 12.1`."""
    chain = _chain(u)
    many = sum(1 for x in doc.tops if x.kind == "Addendum") > 1      # 부칙이 여럿이면 어느 부칙인지 날짜까지 — 「… 부칙 <2026.10.15>」
    num = lambda x: x.marker if x.kind == "Addendum" and many else x.num      # noqa: E731
    if u.kind == "Article" and u.title and not u.seg.startswith("n") and all(x.kind == "Addendum" for x in chain[:-1]):
        head = "".join(f"{num(x)} " for x in chain[:-1])             # 부칙의 조도 제목까지 적는다 — 「… 부칙 제2조(경과조치)」
        return f"{doc.short} {head}{u.num}({u.title})"
    if u.seg.startswith("n") and u.title:
        return f"{doc.short} {u.num.rstrip('.')}.({u.title})" if u.num.endswith(".") else f"{doc.short} {u.num}({u.title})"
    if u.seg.startswith("n"):
        return f"{doc.short} {u.num}"
    if any(x.seg.startswith("n") for x in chain):
        nums = [x for x in chain if x.seg.startswith("n")]
        return f"{doc.short} {nums[-1].num.rstrip('.')} " + " ".join(x.num for x in chain[chain.index(nums[-1]) + 1:])
    return f"{doc.short} " + " ".join(num(x) for x in chain)


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


# ── 묶음: 여러 원고와 설정 ───────────────────────────────────────────────────
class Corpus:
    """원고 여러 편과 묶음 설정(범위 · 회사 · 조직 · 주제 · 승인). 판을 잇고, 표시의 대상을 풀고, 글 · 정답 · 변경을 낸다.

    설정(dict, 파일로는 `space.toml`):
        company = {key, label, licenses[]} · scope.<이름> = {label, broader?} · disjoint = [[a, b], …] ·
        org.<이름> = {label} · role.<이름> = {label, member_of} · topic.<이름> = {label, broader?} · approval = {문서 종류: 승인 주체}
    """

    def __init__(self, space: dict, docs: list[Doc]):
        self.space = space
        self.warnings: list[str] = []
        errors: list[str] = []
        self.series: dict[str, list[Doc]] = {}
        for d in sorted(docs, key=lambda d: (d.code, d.version)):
            vs = self.series.setdefault(d.code, [])
            if vs and vs[-1].version == d.version:
                errors.append(f"{d.path}: 같은 문서의 같은 판이 두 번 있습니다: {d.code} {d.version}")
            vs.append(d)
        self.scopes: dict = space.get("scope", {})
        self.orgs: dict = space.get("org", {})
        self.roles: dict = space.get("role", {})
        self.topics: dict = space.get("topic", {})
        self._check_space(errors)
        for code, vs in self.series.items():
            self._link_versions(code, vs, errors)
        if errors:
            raise ManuscriptError(errors)
        self._changes: dict[tuple[str, str], list[Change]] = {}
        self.req_home: dict[str, str] = {}      # 요건 → 그것을 적은 문서
        self.term_home: dict[str, str] = {}
        self.term_label: dict[str, str] = {}
        for vs in self.series.values():
            for d in vs:
                self._register(d, errors)
        for vs in self.series.values():
            for d in vs:
                self._resolve(d, errors)
        if errors:
            raise ManuscriptError(errors)
        for vs in self.series.values():
            for d in vs:
                self._lint_terms(d)

    @classmethod
    def load(cls, folder: str | Path) -> Corpus:
        """폴더 하나 = 묶음 하나: `space.toml` 과 원고(`*.txt`)들."""
        root = Path(folder)
        try:
            space = tomllib.loads((root / "space.toml").read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise ManuscriptError([f"{root / 'space.toml'}: 묶음 설정을 읽지 못했습니다 — {e}"]) from None
        docs, errors = [], []
        for p in sorted(root.glob("*.txt")):
            try:
                docs.append(parse(p.read_text(encoding="utf-8"), p.name))
            except ManuscriptError as e:
                errors += e.errors
        if errors:
            raise ManuscriptError(errors)
        return cls(space, docs)

    # ── 고르기 ──
    def doc(self, code: str, version: str | None = None) -> Doc:
        vs = self.series[code]
        if version is None:
            return vs[0]
        for d in vs:
            if d.version == version:
                return d
        raise KeyError(f"{code} 에 그 판이 없습니다: {version}")

    def as_of(self, code: str, version: str) -> Doc:
        """그 문서의 판 가운데 `version` 보다 늦지 않은 마지막 판(없으면 첫 판) — 글을 쓴 때의 번호를 읽는 판."""
        vs = self.series[code]
        best = vs[0]
        for d in vs:
            if d.version <= version:
                best = d
        return best

    # ── 설정 ──
    def _check_space(self, errors: list[str]) -> None:
        sp = self.space
        for name, table in (("scope", self.scopes), ("org", self.orgs), ("role", self.roles), ("topic", self.topics)):
            for key, row in table.items():
                if not re.match(r"^[A-Za-z][A-Za-z0-9_\-]*$", key):
                    errors.append(f"space: {name}.{key} — 이름은 영문 · 숫자 · 밑줄입니다")
                if not isinstance(row, dict) or not row.get("label"):
                    errors.append(f"space: {name}.{key} 에 label 이 없습니다")
        for key, row in self.scopes.items():
            if row.get("broader") and row["broader"] not in self.scopes:
                errors.append(f"space: scope.{key}.broader 가 없는 범위입니다: {row['broader']}")
        for pair in sp.get("disjoint", []):
            if len(pair) != 2 or any(x not in self.scopes for x in pair):
                errors.append(f"space: disjoint 는 있는 범위 둘의 짝입니다: {pair}")
        for key, row in self.roles.items():
            if row.get("member_of") not in self.orgs:
                errors.append(f"space: role.{key}.member_of 가 없는 부서입니다: {row.get('member_of')}")
        for key, row in self.topics.items():
            if row.get("broader") and row["broader"] not in self.topics:
                errors.append(f"space: topic.{key}.broader 가 없는 주제입니다: {row['broader']}")
        comp = sp.get("company")
        if comp:
            for x in comp.get("licenses", []):
                if x not in self.scopes:
                    errors.append(f"space: company.licenses 에 없는 범위가 있습니다: {x}")
        bodies = {n for n, _ in O.ENUMS["approvalBody"]}
        for kind, body in sp.get("approval", {}).items():
            if kind not in O.NORM_KINDS or body not in bodies:
                errors.append(f"space: approval.{kind} = {body} — 모르는 문서 종류이거나 승인 주체입니다")
        for vs in self.series.values():
            for d in vs:
                if d.owner and d.owner not in self.orgs:
                    errors.append(f"{d.path}: 소관 부서가 설정에 없습니다: {d.owner}")
                for s in d.scopes:
                    if s not in self.scopes:
                        errors.append(f"{d.path}: 문서의 범위가 설정에 없습니다: {s}")
                for c in d.terms_from:
                    if c not in self.series:
                        errors.append(f"{d.path}: 머리말이 가리키는 문서가 묶음에 없습니다: {c}")

    # ── 판 잇기: 정체성 ──
    def _link_versions(self, code: str, vs: list[Doc], errors: list[str]) -> None:
        used: set[str] = set()
        prev: Doc | None = None
        for d in vs:
            if prev is None:
                for u in d.all_units:
                    if u.was or u.fresh or u.metas("aspect") or u.metas("effective"):
                        errors.append(f"{d.where(u.line)} 첫 판에는 @was · @new · @aspect · @effective 를 적지 않습니다")
                    u.key = u.addr
                if d.revision:
                    errors.append(f"{d.path}: 첫 판의 머리말에는 [revision] 을 적지 않습니다")
            else:
                rev = d.revision or {}
                if not rev.get("key") or not re.match(r"^[A-Za-z][A-Za-z0-9_\-]*$", str(rev["key"])):
                    errors.append(f"{d.path}: 둘째 판부터는 머리말에 [revision] key 가 있어야 합니다")
                if rev.get("effective") and not _RE_DATE.match(str(rev["effective"])):
                    errors.append(f"{d.path}: [revision] effective 는 YYYY-MM-DD 입니다")
                self._carry_keys(prev, d, used, errors)
            for u in d.units:
                if u.key in d.by_key:
                    errors.append(f"{d.where(u.line)} 정체성이 겹칩니다: {u.key}")
                d.by_key[u.key] = u
                used.add(u.key)
            prev = d

    def _carry_keys(self, prev: Doc, d: Doc, used: set[str], errors: list[str]) -> None:
        """앞 판의 조문을 이 판의 조문에 잇는다 — 정체성(key)은 번호가 아니라 이어진 조문을 따라간다.

        ① `@was` 를 적은 단위는 앞 판의 그 자리의 것이다. ② 그 밖의 단위는 윗단위가 이어진 조문이면 그 조문의 같은 아랫자리의 것이고
        (윗단위가 옮겨졌으면 옛 윗자리 아래에서 찾는다), 그 자리가 없거나 다른 단위가 `@was` 로 가져갔으면 새 단위다. ③ 새 윗단위의 아랫단위는 모두 새 단위다.
        ④ `@new` 를 적은 단위는 같은 자리에 옛 조문이 있어도 새 단위다(전부 고쳐 쓴 판에서 번호를 다시 쓴 경우).
        새 단위의 이름은 윗단위의 정체성 + 자리 조각이고, 이미 쓰인 이름이면 `v2`, `v3` 을 붙인다(밀려난 자리에 새로 들어온 조문).
        """
        prev_live = {u.addr: u for u in prev.units}
        claimed: dict[str, Unit] = {}           # 앞 판의 자리 → `@was` 로 그 자리를 가리킨 단위
        for u in d.all_units:
            if u.was is not None and u.fresh:
                errors.append(f"{d.where(u.line)} @was 와 @new 를 함께 적을 수 없습니다")
            if u.was is None:
                continue
            if u.was not in prev_live:
                errors.append(f"{d.where(u.line)} @was 가 가리키는 자리가 앞 판({prev.version})에 없습니다: {u.was}")
            elif u.was in claimed:
                errors.append(f"{d.where(u.line)} 두 단위가 앞 판의 같은 자리를 가리킵니다: {u.was}")
            else:
                claimed[u.was] = u
        origin: dict[int, Unit | None] = {}
        for u in d.all_units:                   # 윗단위가 먼저 나온다
            if u.was is not None:
                origin[id(u)] = prev_live.get(u.was)
                continue
            if u.fresh:
                guess = None
            elif u.parent is None:
                guess = u.addr
            else:
                up = origin.get(id(u.parent))
                guess = None if up is None else up.addr + u.addr[len(u.parent.addr):]
            origin[id(u)] = prev_live.get(guess) if guess is not None and guess not in claimed else None
        for u in d.all_units:
            o = origin[id(u)]
            if o is not None:
                u.key = o.key
                if o.addr != u.addr:
                    u.was = o.addr              # 윗단위를 따라 옮겨진 것까지 적어 둔다
                continue
            base = u.addr if u.parent is None else u.parent.key + u.addr[len(u.parent.addr):]
            key, n = base, 1
            while key in used or any(x.key == key for x in d.all_units if x is not u):
                n += 1
                key = f"{base}v{n}"
            u.key = key
        titles: dict[str, list[Unit]] = {}
        for o in prev.units:
            if o.parent is None and o.title:
                titles.setdefault(o.title, []).append(o)
        for u in d.units:                       # `@was` 를 빠뜨린 것 같은 자리: 제목이 같은 조가 앞 판의 다른 자리에 하나 있다
            same = titles.get(u.title, []) if u.parent is None and u.title else []
            if len(same) == 1 and origin[id(u)] is not same[0] and same[0].addr not in claimed:
                self.warnings.append(f"{d.where(u.line)} 제목이 같은 조가 앞 판의 다른 자리({same[0].marker})에 있습니다 — 번호가 옮겨진 것이면 @was 를 적으세요: {u.marker}")

    # ── 이름 모으기 · 대상 풀기 · 글 만들기 ──
    def _register(self, d: Doc, errors: list[str]) -> None:
        for u in d.units:
            for m in u.marks:
                if m.kind == "req":
                    if self.req_home.setdefault(m.name, d.code) != d.code:
                        errors.append(f"{d.where(m.line)} 같은 요건 이름이 다른 문서({self.req_home[m.name]})에도 있습니다: {m.name}")
                    if m.name in d.reqs:
                        errors.append(f"{d.where(m.line)} 같은 요건 이름이 한 문서에 두 번 있습니다: {m.name}")
                    d.reqs[m.name] = (u, m)
                elif m.kind == "def":
                    if self.term_home.setdefault(m.name, d.code) != d.code:
                        errors.append(f"{d.where(m.line)} 같은 용어 이름이 다른 문서({self.term_home[m.name]})에도 있습니다: {m.name}")
                    if m.name in d.terms:
                        errors.append(f"{d.where(m.line)} 같은 용어를 한 문서에서 두 번 정의했습니다: {m.name}")
                    d.terms[m.name] = (u, m)
                    if m.display:
                        self.term_label.setdefault(m.name, m.display)

    def _targets(self, d: Doc, u: Unit, m: Mark, errors: list[str]) -> list[tuple[str, list[Unit]]] | None:
        """cite 의 대상 글(`a3..a5,R01.a7`)을 단위로 푼다. 돌려주는 것은 덩이(하나 또는 「부터 ~ 까지」)의 목록. 문서 인용이면 빈 목록."""
        where = d.where(m.line)
        groups: list[tuple[str, list[Unit]]] = []
        for tok in m.name.split(","):
            first, _, last = tok.partition("..")
            parts = first.split(".")
            code = d.code
            if parts and _RE_CODE.match(parts[0]):
                code, parts = parts[0], parts[1:]
            if code not in self.series:
                errors.append(f"{where} 묶음에 없는 문서를 가리킵니다: {tok}")
                return None
            tdoc = d if code == d.code else self.as_of(code, d.version)
            if not parts:
                if m.rel != "citesDocument" or last:
                    errors.append(f"{where} 문서만 가리키는 인용은 citesDocument 입니다: {tok}")
                    return None
                m.targets.append((code, ""))
                continue
            if m.rel == "citesDocument":
                errors.append(f"{where} citesDocument 의 대상은 문서 코드입니다: {tok}")
                return None
            a = _addr_of(".".join(parts), where, errors)
            if a is None:
                return None
            ends = [a]
            if last:
                lp = last.split(".")
                b = _addr_of(last, where, errors)
                if b is None:
                    return None
                ends.append("_".join([*parts[:len(parts) - len(lp)], *lp]) if len(lp) < len(parts) else b)
            found = []
            for x in ends:
                t = tdoc.by_addr.get(x)
                if t is None or t.tomb or any(p.tomb for p in t.ancestors()):
                    errors.append(f"{where} 가리키는 자리가 {code}({tdoc.version} 판)에 없습니다: {x}")
                    return None
                found.append(t)
            if len(found) == 2:
                s, e = found
                sibs = [x for x in (s.parent.children if s.parent else tdoc.tops) if x.kind == s.kind and not x.tomb]
                if e not in sibs or sibs.index(e) <= sibs.index(s):
                    errors.append(f"{where} 「부터 ~ 까지」 의 두 끝은 같은 윗단위 아래의 앞뒤 단위여야 합니다: {tok}")
                    return None
                found = sibs[sibs.index(s):sibs.index(e) + 1]
            groups.append((code, found))
            m.targets += [(code, t.key) for t in found]
        return groups

    def _resolve(self, d: Doc, errors: list[str]) -> None:
        for u in d.all_units:
            if u.tomb or any(a.tomb for a in u.ancestors()):
                u.text = _RE_MARK.sub(lambda x: x.group(3) or "", u.raw)
                continue
            for v, line in u.metas("effective"):
                parts = v.split()
                if len(parts) == 3 and parts[2] not in self.scopes:
                    errors.append(f"{d.where(line)} @effective 의 범위가 설정에 없습니다: {parts[2]}")
            for m in u.marks:
                where = d.where(m.line)
                if m.kind == "cite":
                    groups = self._targets(d, u, m, errors)
                    if groups is None or m.hidden:
                        continue
                    same = [[relative_label(u, t) if code == d.code else cite_label(t) for t in g] for code, g in groups]
                    full = [[cite_label(t) for t in g] for _, g in groups]
                    if m.display is None:
                        if not groups:
                            m.shown = "「" + self.as_of(m.targets[0][0], d.version).title + "」"
                        else:
                            made = [[cite_text(u, t, code == d.code) for t in g] for code, g in groups]
                            bits = [g[0] if len(g) == 1 else f"{g[0]}부터 {g[-1]}까지" for g in made]
                            m.shown = bits[0] if len(bits) == 1 else ", ".join(bits[:-1]) + " 및 " + bits[-1]
                    else:
                        m.shown = m.display
                        if not (m.flags & {"free", "stale"}):
                            got = _norm(m.display)
                            for gs, gf in zip(same, full, strict=True):
                                for k in ((0,) if len(gs) == 1 else (0, len(gs) - 1)):
                                    if _norm(gs[k]) not in got and _norm(gf[k]) not in got:
                                        errors.append(f"{where} 인용 문구에 대상의 번호(「{gs[k]}」)가 없습니다: 「{m.display}」 — 번호 없이 가리킨 것이면 free, "
                                                      "일부러 남긴 옛 번호면 stale")
                elif m.kind == "req":
                    for x in (*m.implements, *m.defers, *m.covered):
                        if x not in self.req_home:
                            errors.append(f"{where} 묶음에 없는 요건을 가리킵니다: {x}")
                    if not m.hidden:
                        if m.display is None:
                            errors.append(f"{where} 요건 {m.name} 에 글에 보이는 문구가 없습니다(문구가 없는 요건은 @req 로 적는다)")
                        m.shown = m.display or ""
                        digits = "" if m.value is None else (str(m.value) if isinstance(m.value, int) else f"{m.value:g}")
                        if digits and "implicit" not in m.flags and not re.search(rf"(?<![\d.]){re.escape(digits)}(?![\d.]*\d)", m.shown.replace(",", "")):
                            errors.append(f"{where} 요건 {m.name} 의 값 {digits} 이 문구에 없습니다: 「{m.shown}」 — 숫자 없이 적은 것이면 implicit")
                elif m.kind == "def":
                    for x in (*m.adopts, *m.using, *m.covered):
                        if x not in self.term_home:
                            errors.append(f"{where} 묶음에 없는 용어를 가리킵니다: {x}")
                    if m.display is None:
                        errors.append(f"{where} 용어 {m.name} 의 이름(문구)이 없습니다")
                    m.shown = m.display or ""
                elif m.kind == "term":
                    if m.name not in self.term_home:
                        errors.append(f"{where} 정의되지 않은 용어입니다: {m.name}")
                    m.shown = m.display if m.display is not None else self.term_label.get(m.name, "")
                elif m.kind == "role":
                    if m.name not in self.roles:
                        errors.append(f"{where} 설정에 없는 역할입니다: {m.name}")
                    m.shown = m.display if m.display is not None else self.roles.get(m.name, {}).get("label", "")
                elif m.kind == "scope":
                    if m.name not in self.scopes:
                        errors.append(f"{where} 설정에 없는 범위입니다: {m.name}")
                    if m.display is None and not m.hidden:
                        errors.append(f"{where} 범위 {m.name} 에 글에 보이는 문구가 없습니다(문구가 없으면 @scope 로 적는다)")
                    m.shown = m.display or ""
                elif m.kind == "topic" and m.name not in self.topics:
                    errors.append(f"{where} 설정에 없는 주제입니다: {m.name}")
            out, pos = [], 0                    # 표시를 문구로 바꾸며 글을 만든다 — 표시마다 글 안의 자리를 적어 둔다
            visible = iter([m for m in u.marks if not m.hidden])
            size = 0
            for hit in _RE_MARK.finditer(u.raw):
                m = next(visible, None)
                piece = u.raw[pos:hit.start()]
                out.append(piece)
                size += len(piece)
                if m is not None and (m.start, m.end) == (hit.start(), hit.end()):
                    m.start, m.end = size, size + len(m.shown)
                    out.append(m.shown)
                    size += len(m.shown)
                else:                           # 읽다가 버린 표시(오류가 이미 적혀 있다) — 문구만 남긴다
                    visible = iter([x for x in u.marks if not x.hidden and x.start > hit.start()])
                    out.append(hit.group(3) or "")
                    size += len(hit.group(3) or "")
                pos = hit.end()
            out.append(u.raw[pos:])
            u.text = "".join(out)
            if not u.text and not u.title and not u.children and u.kind not in ("Addendum", "Annex"):
                errors.append(f"{d.where(u.line)} 글이 없는 단위입니다: {u.marker}")

    def _terms_in_force(self, d: Doc) -> list[tuple[str, str, Unit | None, str]]:
        """이 문서에서 통하는 용어: (글에 적히는 이름, 용어, 정의한 단위(이 문서의 것일 때), 통하는 자리). 긴 이름부터."""
        out = []
        for tid, (u, m) in d.terms.items():
            out += [(name, tid, u, m.valid) for name in (m.shown, *m.aliases) if name]
        for code in d.terms_from:
            src = self.as_of(code, d.version)
            for tid, (_, m) in src.terms.items():
                out += [(name, tid, None, "doc") for name in (m.shown, *m.aliases) if name]
        return sorted(out, key=lambda x: -len(x[0]))

    def _lint_terms(self, d: Doc) -> None:
        """통하는 용어의 이름이 글에 있는데 표시가 없는 자리를 알린다(오류는 아니다 — 같은 낱말을 다른 뜻으로 쓴 곳일 수 있다)."""
        names = self._terms_in_force(d)
        for u in d.units:
            marked = [(m.start, m.end) for m in u.marks if m.kind in ("term", "def") and not m.hidden]
            marked += [(q.start(), q.end()) for q in _RE_QUOTED.finditer(u.text)]       # 고유 이름(「…」 · "…") 안의 낱말은 쓰임이 아니다
            seen: list[tuple[int, int]] = []
            for name, tid, home, valid in names:
                if home is not None and valid != "doc":
                    here = _same_place(u, home, valid)
                    if not here:
                        continue
                for hit in re.finditer(re.escape(name), u.text):
                    span = (hit.start(), hit.end())
                    if any(a < span[1] and span[0] < b for a, b in (*marked, *seen)):
                        continue
                    seen.append(span)
                    self.warnings.append(f"{d.where(u.line)} 표시되지 않은 용어: 「{name}」({tid}) — {cite_label(u)}")

    # ── 정답: 층별 트리플 ──
    def facts(self, space_key: str, at: dict[str, str] | None = None, upto: dict[str, str] | None = None) -> Facts:
        """정답 그래프. 문서마다 기준 판(`at`, 없으면 첫 판)의 사실이 구조 · 관계 · 속성 층에, 그 뒤 판(`upto` 까지, 없으면 끝까지)으로의 개정이 변경 층에 들어간다."""
        f = Facts(space_key)
        self._space_facts(f)
        base = {code: self.doc(code, (at or {}).get(code)) for code in self.series}
        errors: list[str] = []
        for d in base.values():
            f.doc(d.code, d.kind, d.title, owner=d.owner, scope=d.scopes[0] if d.scopes else None)
            for s in d.scopes[1:]:
                f.rel(d.code, "appliesTo", s)
        for d in base.values():
            for u in d.units:
                key = f"{d.code}_{u.key}"
                f.unit(key, u.kind, d.code, f"{d.code}_{u.parent.key}" if u.parent else None, unit_label(d, u))
                self._mark_facts(f, d, u, key, base, False, errors)
        for code, vs in self.series.items():
            k = vs.index(base[code])
            for prev, new in zip(vs[k:], vs[k + 1:], strict=False):
                if upto is not None and new.version > upto.get(code, vs[-1].version):
                    break
                self._revision_facts(f, prev, new, base, errors)
        layers = f.layers()
        both = set(layers["REL"]) & set(layers["LLM"])
        errors += [f"같은 사실이 관계(규칙)와 관계(LLM) 층에 함께 있습니다: {' '.join(t)}" for t in sorted(both)]
        if errors:
            raise ManuscriptError(errors)
        return f

    def _space_facts(self, f: Facts) -> None:
        sp = self.space
        for key, row in self.scopes.items():
            f.node(key, "Scope", row["label"])
        for key, row in self.scopes.items():
            if row.get("broader"):
                f.rel(key, "broaderScope", row["broader"])
        for a, b in sp.get("disjoint", []):
            f.rel(a, "disjointScope", b)
        comp = sp.get("company")
        if comp:
            f.node(comp.get("key", "Company"), "Company", comp.get("label"))
            for x in comp.get("licenses", []):
                f.rel(comp.get("key", "Company"), "holdsLicense", x)
        for key, row in self.orgs.items():
            f.node(key, "OrgUnit", row["label"])
        for key, row in self.roles.items():
            f.node(key, "Role", row["label"])
            f.rel(key, "memberOf", row["member_of"])
        for key, row in self.topics.items():
            f.node(key, "Topic", row["label"])
        for key, row in self.topics.items():
            if row.get("broader"):
                f.rel(key, "broaderTopic", row["broader"])
        if sp.get("approval"):
            f.approvals(dict(sp["approval"]))

    def _mark_facts(self, f: Facts, d: Doc, u: Unit, key: str, base: dict[str, Doc], chg: bool, errors: list[str],
                    only: set[int] | None = None) -> None:
        """단위의 표시를 사실로 적는다. `chg` = 개정으로 새로 생긴 것 — 전부 변경 층에. `only` = 이 표시들만."""
        lay = "CHG" if chg else None
        for m in u.marks:
            if only is not None and id(m) not in only:
                continue
            if m.kind == "cite":
                for code, tkey in m.targets:
                    if not tkey:
                        f.rel(key, "citesDocument", code, layer=lay)
                    elif chg or tkey in base[code].by_key:
                        f.rel(key, m.rel, f"{code}_{tkey}", layer=lay or m.layer)
                    else:
                        self.warnings.append(f"{d.where(m.line)} 기준 판({base[code].version})에 없는 단위를 가리켜 관계를 적지 않았습니다: {code}_{tkey}")
            elif m.kind == "req":
                f.req(m.name, key, m.pkind, m.direction, m.punit, m.value, m.label, layer="CHG" if chg else "REL")
                for x in m.implements:
                    f.rel(m.name, "implementsRequirement", x, layer=lay or ("REL" if "rule" in m.flags else None))
                for x in m.defers:
                    f.rel(m.name, "defersTo", x, layer=lay)
                for x in m.covered:
                    f.rel(x, "implementsRequirement", m.name, layer=lay)
            elif m.kind == "def":
                f.term(m.name, m.shown, key, layer="CHG" if chg else "REL")
                for x in m.adopts:
                    f.rel(m.name, "adoptsTerm", x, layer=lay)
                for x in m.using:
                    f.rel(m.name, "definedUsing", x, layer=lay)
                for x in m.covered:                 # 같은 것을 가리키는 내부 용어가 이 새 용어를 받는다
                    f.rel(x, "adoptsTerm", m.name, layer=lay)
            elif m.kind == "term":
                f.rel(key, "usesTerm", m.name, layer=lay)
            elif m.kind == "role":
                f.rel(key, "responsibleRole", m.name, layer=lay)
            elif m.kind == "scope":
                f.rel(key, "appliesTo", m.name, layer=lay)
            elif m.kind == "topic":
                f.rel(key, "hasTopic", m.name, layer=lay)

    def _revision_facts(self, f: Facts, prev: Doc, new: Doc, base: dict[str, Doc], errors: list[str]) -> None:
        rev = new.revision or {}
        f.revision(rev["key"], new.code, rev.get("effective"), rev.get("label"))
        try:
            changes = self.changes(new.code, new.version)
        except ManuscriptError as e:
            errors += e.errors
            return
        amended = {c.unit for c in changes if c.change_type == "Amended"}
        for u in new.units:
            key = f"{new.code}_{u.key}"
            old = prev.by_key.get(u.key)
            if old is None:                     # 새로 생긴 단위 — 구조와 이름표, 그 단위의 표시까지 변경 층에
                f.unit(key, u.kind, new.code, f"{new.code}_{u.parent.key}" if u.parent else None, unit_label(new, u) + "(신설)", layer="CHG")
                self._mark_facts(f, new, u, key, base, True, errors)
                continue
            had = {m.name for m in old.marks if m.kind == "scope"}
            fresh = {id(m) for m in u.marks if (m.kind == "req" and m.name not in prev.reqs) or (m.kind == "def" and m.name not in prev.terms)
                     or (m.kind == "scope" and m.name not in had)}
            if fresh:                           # 있던 단위에 새로 적힌 요건 · 용어 · 범위(바뀐 뒤의 범위로 「해당 없음」 을 가린다)
                self._mark_facts(f, new, u, key, base, True, errors, only=fresh)
            if key in amended:                  # 있던 단위에 개정으로 **새로 적힌 관계** — 그 대상에 기대던 조문을 함께 보게 한다(설계 5.1 의 다섯째)
                for rel, code, tkey in _new_cites(old, u):
                    f.rel(key, rel, f"{code}_{tkey}", layer="CHG")
        for c in changes:
            f.change(c.key, c.unit, c.change_type, c.revision, c.aspects, requirement=c.requirement, term=c.term, old_value=c.old_value,
                     new_value=c.new_value, old_label=c.old_label, new_label=c.new_label, effective=c.effective, effective_for=c.effective_for,
                     refers=c.refers)

    # ── 변경: 앞뒤 판을 견준다 ──
    def changes(self, code: str, version: str) -> list[Change]:
        """그 판을 만든 개정의 변경 사건. 신설 · 삭제 · 번호 이동은 정체성과 번호에서, 개정의 성격은 표시의 차이와 `@aspect` 에서 나온다."""
        if (code, version) in self._changes:
            return self._changes[code, version]
        vs = self.series[code]
        new = self.doc(code, version)
        k = vs.index(new)
        if k == 0:
            raise ManuscriptError([f"{new.path}: 첫 판에는 변경이 없습니다"])
        prev, rev = vs[k - 1], (new.revision or {})["key"]
        out: list[Change] = []
        errors: list[str] = []

        def emit(u: Unit, change_type: str, aspects: tuple[str, ...] = (), **kw) -> None:
            out.append(Change(f"{rev}_c{len(out) + 1}", code, rev, f"{code}_{u.key}", change_type, aspects, **kw))

        for u in new.units:
            old = prev.by_key.get(u.key)
            explicit = tuple(a for v, _ in u.metas("aspect") for a in re.split(r"[,\s]+", v) if a)
            eff: dict = {}
            for v, _ in u.metas("effective"):
                parts = v.split()
                eff = {"effective": parts[0], "effective_for": parts[2] if len(parts) == 3 else None}
            reqs = {m.name: m for m in u.marks if m.kind == "req"}
            defs = {m.name: m for m in u.marks if m.kind == "def"}
            if old is None:
                derived = (*(("DutyAdded",) if reqs else ()), *(("TermAdded",) if defs else ()))
                first = next(iter(reqs), None)
                fresh = {"new_value": reqs[first].value} if first and reqs[first].value is not None else {}    # 새 요건의 값 — 받는 내부 요건과 견준다
                emit(u, "Added", explicit or derived, requirement=first, term=next(iter(defs), None), refers=_refers(_new_cites(None, u)),
                     **fresh, **eff)
                continue
            if cite_label(old) != cite_label(u):
                emit(u, "Renumbered", old_label=cite_label(old), new_label=cite_label(u))
            if _norm(old.text) == _norm(u.text) and old.title == u.title:
                if explicit or eff:
                    errors.append(f"{new.where(u.line)} 글이 바뀌지 않은 단위에 @aspect · @effective 가 있습니다: {cite_label(u)}")
                if _new_cites(old, u):          # 글은 그대로인데 정답만 달라졌다 — 변경이 없으니 변경 층에도 적지 않는다
                    self.warnings.append(f"{new.where(u.line)} 글이 바뀌지 않은 단위에 앞 판에 없던 관계 표시가 있습니다(적지 않았습니다): {cite_label(u)}")
                continue
            oreqs = {m.name: m for m in old.marks if m.kind == "req"}
            odefs = {m.name: m for m in old.marks if m.kind == "def"}
            valued = [n for n in reqs if n in oreqs and (reqs[n].value, reqs[n].punit, reqs[n].direction) !=
                      (oreqs[n].value, oreqs[n].punit, oreqs[n].direction)]
            renamed = [n for n in defs if n in odefs and defs[n].shown != odefs[n].shown]
            kept = [n for n in defs if n in odefs]
            added_reqs = [n for n in reqs if n not in oreqs and n not in prev.reqs]
            added_defs = [n for n in defs if n not in odefs and n not in prev.terms]
            marks_of = lambda x, kind: {m.name for m in x.marks if m.kind == kind}      # noqa: E731
            derived = [*(("ValueChanged",) if valued else ()), *(("TermChanged",) if kept else ()), *(("TermRenamed",) if renamed else ()),
                       *(("TermAdded",) if added_defs else ()), *(("DutyAdded",) if added_reqs else ()),
                       *(("ScopeChanged",) if marks_of(u, "scope") != marks_of(old, "scope") else ()),
                       *(("RoleChanged",) if marks_of(u, "role") != marks_of(old, "role") else ())]
            aspects = explicit or tuple(derived)
            lost = [a for a in derived if a not in aspects]
            if lost:                            # 적은 것이 전부다 — 표시에서 읽힌 것을 일부러 뺀 것인지 한 번 더 보게 한다
                self.warnings.append(f"{new.where(u.line)} 표시에서는 {', '.join(lost)} 로 읽히는데 @aspect 에 없습니다: {cite_label(u)}")
            if not aspects:
                errors.append(f"{new.where(u.line)} 글이 바뀐 단위에 변경의 성격을 적어야 합니다(@aspect …): {cite_label(u)}")
                continue
            kw: dict = dict(eff)
            req = (valued or added_reqs or [None])[0]
            if req and ({"ValueChanged", "DutyAdded", "DutyStrengthened"} & set(aspects)):
                kw["requirement"] = req
                if req in valued and "ValueChanged" in aspects:
                    kw["old_value"], kw["new_value"] = oreqs[req].value, reqs[req].value
                elif req in added_reqs and reqs[req].value is not None:      # 있던 단위에 새로 적힌 요건 — 옛 값은 없다
                    kw["new_value"] = reqs[req].value
            term = (renamed or kept or added_defs or [None])[0]
            if term and ({"TermChanged", "TermRenamed", "TermAdded"} & set(aspects)):
                kw["term"] = term
                if term in renamed and "TermRenamed" in aspects:
                    kw["old_label"], kw["new_label"] = odefs[term].shown, defs[term].shown
            emit(u, "Amended", aspects, refers=_refers(_new_cites(old, u)), **kw)
            if "ValueChanged" in aspects:
                for extra in valued[1:]:        # 한 단위에서 값이 둘 바뀌었으면 요건마다 변경을 하나씩
                    emit(u, "Amended", ("ValueChanged",), requirement=extra, old_value=oreqs[extra].value, new_value=reqs[extra].value, **eff)
        for old in prev.units:
            if old.key not in new.by_key:
                emit(old, "Repealed")
        if errors:
            raise ManuscriptError(errors)
        self._changes[code, version] = out
        return out

    # ── 글 ──
    def lines(self, d: Doc) -> list[tuple[str, Unit | None, str]]:
        """문서를 찍는 줄: (종류, 단위, 글). 종류 = title · part · chapter · section · subsection · unit · body(제목 아래의 본문)."""
        out: list[tuple[str, Unit | None, str]] = [("title", None, d.title)]
        heads = dict.fromkeys(HEAD_LEVELS, "")
        skip: Unit | None = None
        for u in d.all_units:
            if u is skip:
                continue
            if u.parent is None and u.kind not in ("Addendum", "Annex"):
                for k, level in enumerate(HEAD_LEVELS):
                    if getattr(u, level) != heads[level]:
                        heads[level] = getattr(u, level)
                        for lower in HEAD_LEVELS[k + 1:]:
                            heads[lower] = ""
                        if heads[level]:
                            out.append((level, None, heads[level]))
            first = u.children[0] if u.children else None
            if u.kind == "Article" and not u.text and first is not None and first.kind == "Paragraph" and not u.seg.startswith("n"):
                out.append(("unit", u, f"{u.marker} {first.marker} {first.text}".strip()))      # 「제7조(제목) ① …」 는 한 줄이다
                skip = first
            elif u.text and (u.kind in ("Addendum", "Annex") or (u.seg.startswith("n") and u.title)):
                out.append(("unit", u, u.marker))
                out.append(("body", u, u.text))
            else:
                out.append(("unit", u, f"{u.marker} {u.text}".strip()))
        return out

    def text(self, d: Doc) -> str:
        """표시를 걷어 낸 글 — 문서를 사람이 읽는 모양 그대로."""
        out: list[str] = []
        for kind, u, s in self.lines(d):
            if kind in HEAD_LEVELS or (kind == "unit" and u is not None and u.parent is None):
                out.append("")
            out.append(s)
        return "\n".join(out).strip() + "\n"

    def html(self, d: Doc) -> str:
        """PDF 로 찍을 HTML(글만 — 표시도 정답도 들지 않는다). 글꼴은 뽑았을 때 띄어쓰기가 남는 것을 쓴다(개발노하우 3.4)."""
        rows = []
        for kind, u, s in self.lines(d):
            esc = _html.escape(s)
            if kind == "title":
                rows.append(f"<h1>{esc}</h1>")
            elif kind in HEAD_LEVELS:
                rows.append(f'<h2 class="{kind}">{esc}</h2>')
            else:
                depth = 0 if u is None else _INDENT.get(u.kind, 0)       # 들여쓰기는 깊이가 아니라 단위의 종류로(조 바로 아래의 호도 들여 쓴다)
                top = " top" if u is not None and u.parent is None and kind == "unit" else ""
                rows.append(f'<p class="d{depth}{top}">{esc}</p>')
        return ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\"><title>" + _html.escape(d.title) + "</title><style>" + PDF_CSS
                + "</style></head><body>\n" + "\n".join(rows) + "\n</body></html>\n")

    # ── 정답 기록(뽑기의 품질을 잴 때 견주는 것 — 설계 6.4) ──
    def records(self, d: Doc) -> dict:
        units, links, terms, uses, reqs, others = [], [], [], [], [], []
        for u in d.units:
            key = f"{d.code}_{u.key}"
            units.append({"key": key, "addr": u.addr, "kind": u.kind, "num": u.num, "cite_label": cite_label(u), "label": unit_label(d, u),
                          "parent": f"{d.code}_{u.parent.key}" if u.parent else None, "title": u.title, "part": u.part, "chapter": u.chapter,
                          "section": u.section, "subsection": u.subsection, "text": u.text})
            for m in u.marks:
                span = None if m.hidden else [m.start, m.end]
                if m.kind == "cite":
                    for code, tkey in m.targets:
                        prop = O.PROP[m.rel if tkey else "citesDocument"]
                        links.append({"src": key, "rel": prop.name, "dst": f"{code}_{tkey}" if tkey else code, "layer": m.layer or prop.layer,
                                      "cited_as": None if m.hidden else m.shown, "span": span, "flags": sorted(m.flags)})
                elif m.kind == "req":
                    reqs.append({"req": m.name, "unit": key, "kind": m.pkind, "direction": m.direction, "value": m.value, "unit_of": m.punit,
                                 "label": m.label, "text": None if m.hidden else m.shown, "span": span, "implements": list(m.implements),
                                 "defers": list(m.defers), "covered": list(m.covered), "by_rule": "rule" in m.flags})
                elif m.kind == "def":
                    terms.append({"term": m.name, "label": m.shown, "aliases": list(m.aliases), "defined_by": key, "valid": m.valid,
                                  "adopts": list(m.adopts), "using": list(m.using), "covered": list(m.covered), "span": span})
                elif m.kind == "term":
                    uses.append({"unit": key, "term": m.name, "text": m.shown, "span": span, "named": "named" in m.flags})
                else:
                    others.append({"unit": key, "kind": m.kind, "name": m.name, "text": None if m.hidden else m.shown, "span": span})
        decoys = [{"unit": f"{d.code}_{u.key}", "why": v} for u in d.units for v, _ in u.metas("decoy")]
        return {"doc": {"code": d.code, "title": d.title, "short": d.short, "kind": d.kind, "version": d.version, "owner": d.owner,
                        "scopes": list(d.scopes), "numbering": d.numbering, "terms_from": list(d.terms_from)},
                "units": units, "links": links, "terms": terms, "term_uses": uses, "reqs": reqs, "others": others, "decoys": decoys}


_INDENT = {"Item": 1, "SubItem": 2, "SubSubItem": 3}


def _same_place(u: Unit, home: Unit, valid: str) -> bool:
    """단위 u 가, home 에서 정의한 용어가 통하는 자리(`valid`) 안에 있는가. 장이 같다는 것은 그 윗수준(편)도 같다는 뜻이다."""
    if valid == "article":
        return _chain(u)[0] is _chain(home)[0]
    upto = HEAD_LEVELS[:HEAD_LEVELS.index(valid) + 1]
    return all(getattr(u, lv) == getattr(home, lv) for lv in upto)

PDF_CSS = """
@page { size: A4; margin: 22mm 20mm; }
body { font-family: "AppleMyungjo", "Apple SD Gothic Neo", serif; font-size: 10.5pt; line-height: 1.75; color: #111; }
h1 { font-size: 16pt; text-align: center; margin: 0 0 10mm; }
h2 { font-size: 12pt; text-align: center; margin: 8mm 0 3mm; }
h2.part { font-size: 13pt; margin-top: 10mm; }
h2.section, h2.subsection { font-size: 11pt; }
p { margin: 0; text-align: left; word-break: keep-all; }      /* 양쪽 맞춤이면 뽑은 글의 낫표 안팎에 공백이 끼어든다 */
p.top { margin-top: 3.5mm; }
p.d1 { padding-left: 5mm; } p.d2 { padding-left: 10mm; } p.d3 { padding-left: 15mm; }
"""
