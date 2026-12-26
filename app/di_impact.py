"""문서 변경 영향도 분석 — 영향 분석 엔진. 그래프가 준 답을 「어느 내규 조항을, 왜, 어떻게」 로 엮는다. 설계 `docs/design/10` 5.7.

재료는 둘이다: 질의의 답과 한 단계 관계(`Answers` — 추론까지 끝난 RDF 그래프에서), 조항의 이름과 글과 근거 문장(`di_book.Book` — 테이블에서).
결과(`Result`)는 화면 · 세 방식 비교 · 개정 검토 의견이 함께 쓴다. **순수 함수다 — DB · LLM 을 쓰지 않는다.**

영향이 닿는 범위는 이 모듈이 정하지 않는다(뜻은 5.1, 경로는 `di_paths.classify` — DB 의 경로 질의와 같은 답). 여기서 하는 일은 닿은 조항마다
**무엇을 해야 하는가**(조치 구분)를 정하는 것이다. 규칙은 관계의 종류와 변경의 성격에서 나온다:

  개정 필요  그대로 두면 어긋난다 — 기준 수치 미달, 옮겨 적은 값, 바뀐 조항 번호, 바뀐 용어 이름, 없어진 근거
  신설 필요  새 의무를 정한 내규 조항이 없다 — 반영 위치 1순위로 꼽힌 조
  개정 검토  이행하는 조에 의무가 생겼다 · 근거 조항의 내용이 달라졌다 · 근거로 삼은 단서에 예외가 생겼다 · 새 용어와 같은 것을 다르게 부른다 ·
             새 의무를 이미 정해 두었지만 때를 대조해야 한다
  연동 확인  고칠 조항을 거쳐 이어진다 — 그 조항을 고치면 함께 본다
  참고       근거 조 전체에 새 항이 생겼을 뿐이거나 인용으로만 이어진다
  유지       기준을 이미 충족한다 · 더 엄격하다 · 값을 외부 규정에 맡겼다 · 새 의무를 이미 정해 두었다

한 조항의 조치는 까닭(`Finding`)마다 정하고, 조(가장 윗단위)의 조치는 그 가운데 가장 무거운 것이다. 연동은 거슬러 올라가며 정한다 — 앞 조항이 고칠 것이 아니면
뒤 조항도 연동이 아니라 참고다. 값이 바뀐 개정은 그 값을 받는 요건만 고칠 거리가 된다(같은 조항을 다른 까닭으로 인용한 조항은 참고).
"""
from __future__ import annotations

import logging
import math
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from app import di_onto as O
from app import di_paths as P
from app import di_scope as S
from app.di_book import Book, Doc, Proof

logger = logging.getLogger(__name__)

# 엔진이 쓰는 질의(`di_queries.QUERIES` 의 키). 조항 사이의 경로 질의는 없다 — 영향 범위는 한 단계 관계(DIA_EDGE)로 푼다
NEEDS = ("changes", "added", "aspects", "effective", "added_basis", "internal_units", "units", "parts", "topics", "term_users", "term_adopters", "term_renamed",
         "value_check", "value_impact", "deferred", "gap", "covered", "renumbered_cited", "owners", "approvals", "responsible", "scope_stated", "scope_pairs",
         "company_scopes")

REVISE, ADD, REVIEW, FOLLOW, REFER, KEEP = "revise", "add", "review", "follow", "refer", "keep"
ACTIONS = {REVISE: "개정 필요", ADD: "신설 필요", REVIEW: "개정 검토", FOLLOW: "연동 확인", REFER: "참고", KEEP: "유지"}       # 무거운 것부터
WEIGHT = {a: i for i, a in enumerate(ACTIONS)}
TO_DO = (REVISE, ADD, REVIEW)            # 담당자가 손을 대거나 정해야 하는 것
# 반영 위치의 점수. 새 의무의 일부를 정해 둔 조와, 새 의무가 예외를 두거나 보충하는 조항을 이행한 조가 가장 세다
PARTIAL = 4
RESTRICTED = 4
SIBLING = 2                              # 같은 외부 조의 다른 의무를 이미 정해 둔 조
TOPIC = 3                                # 주제가 같은 조 — 그 주제의 조가 하나뿐일 때의 점수이고, 흔한 주제일수록 작다. 내규가 많아져도 위의 셋을 넘지 않는다
_TIES = ("restricted", "supplemented", "sibling", "same_article")
PLACES = 3                               # 새 의무마다 보일 반영 위치 후보의 수

KINDS = {                                # 까닭의 종류
    "value": "기준 수치", "deferred": "외부 기준 적용", "number": "조항 번호", "term_name": "용어 명칭", "basis": "근거 삭제", "gap": "미반영 의무",
    "duty": "의무 신설", "content": "근거 조항 개정", "restricted": "예외 신설", "supplemented": "보충 조항 신설", "term": "용어 정의", "covered": "반영 완료",
    "term_use": "용어 사용", "chain": "연동", "added": "조항 신설", "near": "인용(해당 수치 없음)", "cited": "인용", "mentioned": "신설 조항의 인용 대상",
    "wording": "자구 수정",
}
VERDICTS = {"short": "기준 미달", "stale": "현행화 필요", "meets": "기준 충족", "stricter": "강화 기준", "unit": "단위 상이"}
LINKS = {"content": "내용 의존", "cited": "단순 인용"}
CHAIN, NEAR = "chain", "near"

# 관계마다의 무게 — 조에 의무가 새로 생겼을 때 그 내용이 옮겨 와야 하는 관계(이행 · 준용)와, 근거로 가리키기만 하는 관계
_MIRRORS = frozenset({"implements", "fulfills", "appliesMutatis"})
_CONTENT = frozenset(O.CONTENT_RELS)
_TERM_ASPECTS = frozenset({"TermChanged", "TermRenamed", "TermAdded"})
_AT_ONCE = re.compile(r"지체\s*없이|즉시|곧바로|(?<![가-힣])바로(?=\s(?!앞|다음|위|아래))")           # 때를 숫자 없이 적은 말
_LEVEL = {"InternalRegulation": 1, "InternalGuideline": 2, "InternalManual": 3, "InternalForm": 4}


@dataclass
class Answers:
    """그래프가 준 것. rows = 질의의 키 → 줄(짧은 이름), edges = 한 단계 관계(가장 잔 이름 열둘)."""
    rows: dict[str, list[tuple]]
    edges: list[P.EdgeLike]


@dataclass(frozen=True)
class Edge:
    """DIA_EDGE 의 한 줄."""
    src: str
    rel: str
    dst: str
    origin: str = ""
    via_llm: bool = False
    rule: str = ""


# ── 결과 ─────────────────────────────────────────────────────────────────────
@dataclass
class Change:
    key: str
    unit: str
    type: str                                  # Added · Amended · Repealed · Renumbered
    aspects: tuple[str, ...] = ()
    revision: str = ""
    source: str = ""                           # 바뀐 조항이 든 조
    effective: str | None = None
    effective_for: dict[str, str] = field(default_factory=dict)      # 범위 → 따로 정한 시행일
    actor: tuple[str, ...] = ()                # 그 조항의 책임 역할(의무의 주체)
    not_applicable: str = ""                   # 당사 해당 없음의 까닭(해당하면 빈칸)


@dataclass(frozen=True)
class Step:
    """경로의 한 칸 — 앞의 조항에서 `to` 로."""
    rel: str
    to: str
    ai: bool = False                           # LLM 이 읽은 관계에 기댄다


@dataclass
class Finding:
    """내규 조항 하나에 영향이 닿은 까닭 하나."""
    unit: str
    action: str
    kind: str
    changes: list[str]
    target: str                                # 길이 닿는 조항 — 바뀐 조항, 또는 새 조항이 제한 · 보충한 조항
    hops: int = 1
    link: str = "content"
    ai: bool = False
    upstream: str = ""                         # 연동이면 먼저 고칠 내규 조항(없으면 함께 볼 내규 조항)
    path: list[Step] = field(default_factory=list)
    facts: dict = field(default_factory=dict)  # 종류마다의 값
    why: str = ""
    also: list[Finding] = field(default_factory=list)                 # 같은 조의 다른 조항에 닿은 같은 까닭

    @property
    def units(self) -> list[str]:
        return [self.unit, *(f.unit for f in self.also)]


@dataclass
class Item:
    """정비 목록의 한 줄 — 내규의 조 하나."""
    node: str
    action: str
    findings: list[Finding]
    owner: str = ""
    approval: str = ""
    phase: int = 0                             # 정비 순서(1 = 먼저)
    effective: str | None = None               # 가장 이른 시행일
    sources: list[str] = field(default_factory=list)                  # 영향을 준 개정 조항(조)
    followers: list[dict] = field(default_factory=list)               # 이 조를 고치면 함께 볼 내규의 조


@dataclass
class Place:
    """새 의무를 둘 자리의 후보 — 내규의 조 하나."""
    node: str
    unit: str
    score: float
    reasons: list[dict]


@dataclass
class Gap:
    """새 의무인데 그것을 정한 내규 조항이 없다."""
    change: str
    unit: str
    requirement: str
    partial: list[dict] = field(default_factory=list)                 # 일부만 정해 둔 조항과 빠진 것
    places: list[Place] = field(default_factory=list)


@dataclass
class Conflict:
    """개정과 관계없이 이미 어긋나 있는 것 — 아래 요건이 그것이 받는 요건에 못 미친다."""
    lower: dict
    upper: dict
    verdict: str
    in_worklist: bool = False


@dataclass
class Result:
    changes: list[Change]
    items: list[Item]
    gaps: list[Gap]
    conflicts: list[Conflict]
    excluded: list[dict]                       # 적용 범위가 달라 뺀 것과 그 까닭
    reach: dict[str, dict[str, dict]]          # 변경 → 영향이 닿은 내규 조항 → 단계 수 · 연결 · AI(조치와 관계없이 5.1 의 뜻 그대로)
    phases: list[dict]
    cautions: list[dict]

    def counts(self) -> dict[str, int]:
        return {a: sum(i.action == a for i in self.items) for a in ACTIONS}


# ── 수치 ─────────────────────────────────────────────────────────────────────
_SAME = ({"PerYear": 1, "PerQuarter": 4, "PerMonth": 12}, {"Month": 1, "Year": 12})        # 바꿔 견줄 수 있는 단위(영업일과 일은 바꿀 수 없다)


def compare(direction: str, mine: float, unit: str, theirs: float, their_unit: str) -> str:
    """내규의 값을 받는 요건의 값에 비교한다 → `VERDICTS` 의 키. direction 은 내규 요건의 방향(`AtLeast` · `AtMost` · `Exactly`)."""
    if unit != their_unit:
        table = next((t for t in _SAME if unit in t and their_unit in t), None)
        if table is None:
            return "unit"
        mine, theirs = mine * table[unit], theirs * table[their_unit]
    if mine == theirs:
        return "meets"
    if direction == "Exactly":
        return "stale"
    return "stricter" if (mine > theirs) == (direction == "AtLeast") else "short"


def num(value: str | float) -> str:
    """숫자의 글 — 큰 금액도 자리마다 적는다(`:g` 는 100만부터 지수로 적는다). 천 단위에 쉼표."""
    v = float(value)
    return f"{v:,.0f}" if v.is_integer() else f"{v:,.10g}"


def amount(value: str | float, unit: str) -> str:
    """`5영업일` · `연 2회` · `분기 1회` · `1,000,000원`."""
    n = num(value)
    lab = O.label_of(unit.lstrip(":"))
    return lab.replace("n회", f"{n}회") if "n회" in lab else f"{n}{lab}"


# ── 엔진 ─────────────────────────────────────────────────────────────────────
@dataclass
class _Cause:
    """영향이 퍼지기 시작하는 곳 하나 — 바뀐 조항, 또는 새 조항이 제한 · 보충 · 가리킨 조항."""
    target: str
    how: str                                   # added · amended · repealed · restricted · supplemented · mentioned
    changes: list[str]
    aspects: frozenset[str]
    below: bool = False                        # 아랫단위에 기대는 것까지 본다
    proviso: bool = False                      # 제한이 「단서」 를 겨냥했다
    by: str = ""                               # 제한 · 보충한 새 조항
    by_rel: str = ""                           # 그 새 조항이 적은 관계


@dataclass(frozen=True)
class _Act:
    """한 곳에서 퍼진 영향이 조항 하나에 요구하는 것."""
    action: str
    kind: str
    path: tuple[Step, ...]
    upstream: str = ""


def _lighter(a: _Act | None, b: _Act) -> _Act:
    """둘 가운데 남길 것 — 조치가 무거운 쪽, 같으면 길이 짧은 쪽, 그것도 같으면 글에 적힌 관계 · 내용 관계로 이어진 쪽."""
    def key(x: _Act) -> tuple:
        deps = [s for s in x.path if s.rel != P.DOWN]
        return WEIGHT[x.action], len(deps), sum(s.ai for s in deps), sum(s.rel == "cites" for s in deps), len(x.path)

    return b if a is None or key(b) < key(a) else a


def _step(s) -> Step:
    return s if isinstance(s, Step) else Step(s.rel, s.to, s.via_llm)


def analyze(ans: Answers, book: Book, revisions: Iterable[str] | None = None) -> Result:
    """영향 분석. revisions = 볼 개정의 이름(`d:rev_…`, 없으면 변경 층에 든 것 전부)."""
    return _Engine(ans, book, set(revisions) if revisions is not None else None).run()


class _Engine:
    def __init__(self, ans: Answers, book: Book, revisions: set[str] | None):
        q = {k: ans.rows.get(k, []) for k in NEEDS}
        self.q, self.book, self.edges = q, book, ans.edges
        self.parts = [(a, b) for a, b in q["parts"]]
        self.up = dict(self.parts)
        self.kids: dict[str, list[str]] = defaultdict(list)
        for c, p in self.parts:
            self.kids[p].append(c)
        self.out: dict[str, list[P.EdgeLike]] = defaultdict(list)       # 스스로 맺은 관계 — 기대는 쪽에서 · 받는 쪽에서
        self.into: dict[str, list[P.EdgeLike]] = defaultdict(list)
        for e in sorted((e for e in ans.edges if e.rel in O.LEAF_RELS), key=lambda e: (e.src, e.rel, e.dst)):
            self.out[e.src].append(e)
            self.into[e.dst].append(e)
        self.doc = dict(q["units"])
        self.internal = {r[0] for r in q["internal_units"]}
        self.scopes = S.Scopes(q["scope_stated"], q["scope_pairs"], q["company_scopes"], self.parts, q["units"])
        self.on: dict[str, set[str]] = defaultdict(set)                 # 조항 → 적힌 주제
        self.about: dict[str, set[str]] = defaultdict(set)              # 주제 → 그 주제가 적힌 내규 조항
        for x, tp in q["topics"]:
            self.on[x].add(tp)
            if x in self.internal:
                self.about[tp].add(x)
        self.rev_of = {c: r for c, _, r in q["added"]}
        self.changes = self._changes(revisions)
        self.target_of = {c.key: c.unit for c in self.changes.values()}
        self.found: dict[tuple[str, str], Finding] = {}            # (내규 조항, 까닭의 자리) → 까닭
        self.excluded: list[dict] = []
        self.reach: dict[str, dict[str, dict]] = {}
        self._seen: dict[tuple[str, bool], dict[str, P.Impact]] = {}

    # ── 구조 ──
    def top(self, n: str) -> str:
        seen = {n}
        while n in self.up and self.up[n] not in seen:
            n = self.up[n]
            seen.add(n)
        return n

    def line(self, n: str) -> list[str]:
        """그 단위와 윗단위 전부."""
        out = [n]
        while out[-1] in self.up and self.up[out[-1]] not in out:
            out.append(self.up[out[-1]])
        return out

    def under(self, n: str) -> set[str]:
        out, todo = set(), [n]
        while todo:
            for k in self.kids.get(todo.pop(), ()):
                if k not in out:
                    out.add(k)
                    todo.append(k)
        return out

    def order(self, n: str) -> tuple:
        """문서의 차례 — 규정 · 지침 · 매뉴얼 · 서식, 그 안에서는 문서와 조항의 차례."""
        u, d = self.book.unit(n), self.book.doc_of(n)
        return (_LEVEL.get(d.kind, 9) if d else 9, u.doc, u.seq, n)

    # ── 변경 ──
    def _changes(self, revisions: set[str] | None) -> dict[str, Change]:
        aspects: dict[str, list[str]] = defaultdict(list)
        for c, a in self.q["aspects"]:
            aspects[c].append(a.lstrip(":"))
        roles: dict[str, list[str]] = defaultdict(list)
        for x, role, *_ in self.q["responsible"]:
            if role not in roles[x]:
                roles[x].append(role)
        when: dict[str, dict] = {}
        for c, _, eff, own, whom in self.q["effective"]:
            row = when.setdefault(c, {"eff": eff or None, "for": {}})
            if own and whom:
                row["for"][whom] = own
            elif own:
                row["eff"] = own
        out: dict[str, Change] = {}
        for c, t, kind in self.q["changes"]:
            rev = self.book.changes[c].revision if c in self.book.changes else self.rev_of.get(c, "")
            if revisions is not None and rev not in revisions:
                continue
            at = when.get(c, {"eff": None, "for": {}})
            ch = Change(c, t, kind.lstrip(":"), tuple(sorted(aspects[c])), rev, self.top(t), at["eff"], at["for"], tuple(roles.get(t, ())))
            if self.scopes.not_applicable(t):
                names = ", ".join(sorted(self.book.names.get(s, s) for s in self.scopes.of(t)))
                ch.not_applicable = f"회사가 영위하지 않는 업무에만 적용({names})"
            out[c] = ch
        return dict(sorted(out.items(), key=lambda kv: (self.order(kv[1].unit), kv[0])))

    def _causes(self) -> list[_Cause]:
        """변경 → 영향이 퍼지기 시작하는 곳. 함께 생기거나 함께 없어진 조항은 가장 윗것 하나로 본다."""
        live = [c for c in self.changes.values() if not c.not_applicable and self.book.unit(c.source).kind != "Addendum"]
        whole = {(c.revision, c.type, c.unit) for c in live if c.type in ("Added", "Repealed")}
        out: list[_Cause] = []
        roots: dict[tuple[str, str, str], list[Change]] = defaultdict(list)
        for c in live:
            if c.type in ("Added", "Repealed"):
                roots[(c.revision, c.type, [a for a in self.line(c.unit) if (c.revision, c.type, a) in whole][-1])].append(c)
            elif c.type == "Amended":                                # 번호 이동은 그 번호로 인용한 조항만 본다(`_numbers`)
                out.append(_Cause(c.unit, "amended", [c.key], frozenset(c.aspects), below=True))
        for (_, kind, root), cs in roots.items():                    # 새 조항의 아랫단위에는 아직 아무도 기대지 않는다. 없어진 조항의 아랫단위에는 기대던 것이 있다
            out.append(_Cause(root, kind.lower(), [c.key for c in cs], frozenset(a for c in cs for a in c.aspects), below=kind == "Repealed"))
        keys = {c.key for c in live}
        for c, n, rel, y in P.added_bases([r for r in self.q["added"] if r[0] in keys], [r for r in self.q["added_basis"] if r[0] in keys], self.parts):
            kind = P.basis_kind(rel, self.doc.get(n) == self.doc.get(y), self.line(n)[-1] == self.line(y)[-1])
            how = {P.BASIS_LIMITS: "restricted", P.BASIS_SUPPLEMENTS: "supplemented", P.BASIS_MENTIONS: "mentioned"}[kind]
            same = next((x for x in out if (x.target, x.how, x.by) == (y, how, n)), None)
            if same:
                same.changes.append(c)
            else:
                out.append(_Cause(y, how, [c], frozenset(self.changes[c].aspects), below=True, by=n, by_rel=rel.lstrip(":"),
                                  proviso=_proviso(self.book.links.get((n, rel.lstrip(":"), y)))))
        for x in out:                                                # 물려받은 관계(새 항 아래의 새 호)는 그 관계를 적은 조항의 변경 하나로
            x.changes = list(dict.fromkeys(c for c in x.changes if not x.by or self.changes[c].unit == x.by)) or list(dict.fromkeys(x.changes))
        return out

    # ── 까닭 ──
    def put(self, f: Finding, spot: str) -> None:
        """까닭 하나를 싣는다. 같은 자리(변경된 조항)의 것이 있으면 무거운 쪽을 남기고 변경은 합친다."""
        if not f.why:
            f.why = self.why(f)
        key = (f.unit, spot)
        old = self.found.get(key)
        if old is None:
            self.found[key] = f
        elif WEIGHT[f.action] < WEIGHT[old.action]:
            self.found[key] = f
            f.changes = list(dict.fromkeys(f.changes + (old.changes if old.kind == f.kind else [])))
        elif old.kind == f.kind and old.action == f.action:
            old.changes = list(dict.fromkeys(old.changes + f.changes))

    def off_scope(self, x: str, target: str, changes: list[str]) -> bool:
        if not self.scopes.excluded(x, target):
            return False
        (mine, at), (theirs, their_at) = self.scopes.resolve(x), self.scopes.resolve(target)
        names = lambda s: ", ".join(sorted(self.book.names.get(k, k) for k in s))      # noqa: E731
        self.excluded.append({"unit": x, "target": target, "changes": changes, "scope": names(mine), "scope_at": at, "target_scope": names(theirs), "target_at": their_at})
        return True

    def run(self) -> Result:
        causes = self._causes()
        self._numbers()
        self._terms()
        for cause in causes:
            self._spread(cause)
        self._merge()
        gaps = self._gaps(causes)
        items = self._items()
        self._reach()
        self._look_alikes()
        return Result(list(self.changes.values()), items, gaps, self._conflicts(items), _distinct(self.excluded), self.reach, self._phases(items), self._cautions(gaps))

    def _merge(self) -> None:
        """새 조항이 제한 · 보충 · 가리킨 조항에서 온 까닭이 같은 변경의 다른 까닭과 겹치면 무거운 쪽만 남긴다(무게가 같으면 바뀐 조항에서 바로 온 것)."""
        for (u, spot), f in list(self.found.items()):
            if spot.startswith("새 관계 ") and any(
                    x == u and s != spot and set(g.changes) & set(f.changes) and (WEIGHT[g.action], s.startswith("새 관계 ")) <= (WEIGHT[f.action], True) and (x, s) in self.found
                    for (x, s), g in list(self.found.items())):
                del self.found[(u, spot)]

    def impact(self, target: str, below: bool) -> dict[str, P.Impact]:
        if (target, below) not in self._seen:
            self._seen[(target, below)] = P.classify(target, self.edges, self.parts, include_below=below)
        return self._seen[(target, below)]

    def _numbers(self) -> None:
        """번호가 바뀐 조항을 옛 번호로 인용한 조항."""
        for c, x, rel, t, old, new in self.q["renumbered_cited"]:
            if c in self.changes and x in self.internal and not self.changes[c].not_applicable:
                rel = rel.lstrip(":")
                proof = self.book.links.get((x, rel, t), Proof())
                self.put(Finding(x, REVISE, "number", [c], t, 1, "cited" if rel == "cites" else "content", proof.layer == "LLM", path=[Step(rel, t, proof.layer == "LLM")],
                                 facts={"old": old, "new": new, "cited_as": proof.cited_as}), f"번호 {c}")

    def _terms(self) -> None:
        """바뀌거나 새로 생긴 용어 — 그것을 받는 내부 용어의 정의 조항, 그 용어를 쓰는 조항."""
        labels = lambda t: self.book.terms[t].label if t in self.book.terms else t.removeprefix("d:")      # noqa: E731
        home: dict[tuple[str, str], str] = {}
        for c, x, own, term in self.q["term_adopters"]:
            if c in self.changes and x in self.internal and not self.changes[c].not_applicable:
                home[(c, own)] = x
                ai = self.book.term_rels.get((own, term), Proof()).layer == "LLM"
                self.put(Finding(x, REVIEW, "term", [c], self.changes[c].unit, 1, "content", ai, path=[Step("adoptsTerm", self.changes[c].unit, ai)],
                                 facts={"own": labels(own), "term": labels(term)}), f"용어 {c}")
        renamed = {(c, x): (old, new) for c, x, old, new in self.q["term_renamed"]}
        for c, x, own, term in self.q["term_users"]:
            if c not in self.changes or x not in self.internal or self.changes[c].not_applicable:
                continue
            at = home.get((c, own))
            facts = {"own": labels(own), "term": labels(term)}
            if (c, x) in renamed and own == term:
                old, new = renamed[(c, x)]
                self.put(Finding(x, REVISE, "term_name", [c], self.changes[c].unit, 1, path=[Step("usesTerm", self.changes[c].unit)], facts={"old": old, "new": new}), f"용어 {c}")
            elif at and at != x:
                self.put(Finding(x, FOLLOW, "term_use", [c], self.changes[c].unit, 2, upstream=at, path=[Step("usesTerm", at), Step("adoptsTerm", self.changes[c].unit)],
                                 facts=facts), f"용어 {c}")
            elif at is None and "TermChanged" in self.changes[c].aspects:         # 내부 용어를 거치지 않고 외부 용어를 바로 쓴다
                self.put(Finding(x, REVIEW, "term_use", [c], self.changes[c].unit, 1, path=[Step("usesTerm", self.changes[c].unit)], facts=facts), f"용어 {c}")

    # ── 퍼지기 ──
    def _spread(self, cause: _Cause) -> None:
        """한 곳에서 퍼져 닿은 조항마다의 조치.

        ① 요건으로 정해지는 것(수치 · 맡긴 값 · 이미 정한 의무) ② 바로 기대는 조항 — 관계가 여럿이면 무거운 쪽 ③ 고칠 조항에서 거슬러 연동을 퍼뜨린다
        (고칠 조항에 기대는 것은 연동, 연동에 내용으로 기대는 것도 연동) ④ 닿기는 했지만 거기까지 오지 못한 것은 참고.
        """
        spot = f"{'새 관계 ' if cause.by else ''}{cause.target}"
        imp = self.impact(cause.target, cause.below)
        whole, inner = set(self.line(cause.target)), self.under(cause.target)
        own_tree = whole | inner
        given: dict[str, Finding] = {}
        judged = [] if cause.by else self._requirements(cause)
        for f in judged:
            if f.unit not in given or WEIGHT[f.action] < WEIGHT[given[f.unit].action]:
                given[f.unit] = f
        for f in judged:
            if f is given[f.unit]:
                self.put(f, spot)
            elif f.action in TO_DO:                                   # 한 조항에 고칠 요건이 둘이다 — 신청 기한과, 옮겨 적은 심사 기한
                self.put(f, f"{spot} {f.facts['requirement']}")
        value_only = cause.how == "added" or cause.aspects <= {"ValueChanged"}
        known: dict[str, _Act] = {}
        for n in imp:
            if n in own_tree:
                continue
            best = _Act(given[n].action, given[n].kind, tuple(given[n].path)) if n in given else None
            for e in self.out.get(n, ()) if best is None or not value_only else ():
                if e.dst in whole or cause.below and e.dst in inner:
                    action, kind = self._direct(cause, n, e, e.dst in inner)
                    best = _lighter(best, _Act(action, kind, (Step(e.rel, e.dst, e.via_llm), *self._down(e.dst, cause.target))))
            if best is not None:
                known[n] = best
        for n, f in given.items():                                    # 새 조항의 수치에 못 미치는 조항 — 추론 밖의 층이라 조항끼리의 관계로는 닿지 않는다
            if f.action in TO_DO and n not in own_tree:
                known.setdefault(n, _Act(f.action, f.kind, tuple(f.path)))
        self._chain(known, own_tree | set(given), imp)
        for n in {**imp, **known}:
            i = imp.get(n)
            if n not in self.internal or n in own_tree or n in given and (value_only or i is None) or i and i.container:
                continue
            k = known.get(n)
            if k is None:
                if not i.path or i.path[0].rel not in O.LEAF_RELS:
                    continue                                         # 윗단위의 관계를 물려받아 닿은 것 — 그 윗단위의 까닭으로 낸다
                near = next((s.to for s in i.path if s.rel != P.DOWN and s.to in self.internal), "")
                k = _Act(REFER, CHAIN if i.path[0].rel != "cites" else "cited", tuple(map(_step, i.path)), near)
            if k.path and k.path[0].rel == "dependsOnDefinition" and any(
                    s.startswith("용어 ") and set(f.changes) & set(cause.changes) for (u, s), f in self.found.items() if u == n):
                continue                                             # 용어로 이어진 것은 `_terms` 가 이미 냈다
            if self.off_scope(n, cause.target, cause.changes):
                continue
            steps = list(k.path)
            deps = [s.rel for s in steps if s.rel != P.DOWN]
            self.put(Finding(n, k.action, k.kind, list(cause.changes), cause.target, len(deps), "content" if all(r in P.CONTENT_RELS for r in deps) else "cited",
                             any(s.ai for s in steps), k.upstream, steps, {"by": cause.by, "by_rel": cause.by_rel} if cause.by else {}), spot)

    def _chain(self, known: dict[str, _Act], skip: set[str], imp: dict[str, P.Impact]) -> None:
        """고칠 조항에서 거슬러 올라가 연동할 조항을 known 에 더한다 — 고칠 조항에는 인용까지, 연동에는 내용으로 기대는 것만 잇는다."""
        wave = sorted((n for n, k in known.items() if k.action in TO_DO), key=self.order)
        while wave:
            found: dict[str, _Act] = {}
            for z in wave:
                todo = known[z].action in TO_DO
                for y in (*self.line(z), *sorted(self.under(z), key=self.order)):
                    for e in self.into.get(y, ()):
                        n, solid = e.src, e.rel in _CONTENT or e.rel == "dependsOnDefinition"
                        if n in skip or n in known and WEIGHT[known[n].action] <= WEIGHT[FOLLOW] or z in self.line(n) or n in self.line(z):
                            continue
                        if e.rel == "dependsOnDefinition" and known[z].action == ADD:
                            continue                                 # 글을 더할 뿐이다 — 그 조에 정의된 용어의 뜻은 그대로다
                        if solid or todo and z in self.internal:
                            tail = known[z].path if y in self.line(z) else (imp[y].path if y in imp else known[z].path)
                            steps = (Step(e.rel, y, e.via_llm), *(self._down(y, z) if y in self.line(z) else ()), *map(_step, tail))
                            root = known[z].upstream or (z if z in self.internal else "")
                            found[n] = _lighter(found.get(n), _Act(FOLLOW, CHAIN, steps, root))
            known.update(found)
            wave = sorted(found, key=self.order)

    def _down(self, top: str, bottom: str) -> tuple[Step, ...]:
        """윗단위에서 아랫단위로 내려가는 칸들. 바뀐 조항의 아랫단위에 바로 기댔으면 내려갈 것이 없다."""
        line = self.line(bottom)
        return tuple(Step(P.DOWN, n) for n in reversed(line[:line.index(top)])) if top in line else ()

    def _direct(self, cause: _Cause, n: str, e: P.EdgeLike, below: bool) -> tuple[str, str]:
        """바뀐 조항(이나 그 윗단위 · 아랫단위)에 바로 기대는 조항 → (조치, 종류)."""
        rel = e.rel
        content, known = rel in _CONTENT, bool(cause.aspects)
        if cause.how == "added":                                      # 그 조 전체에 기대던 조항이다 — 의무가 생겼으면 이행하는 쪽만 옮겨 적을 거리가 있다
            if rel in _MIRRORS and ("DutyAdded" in cause.aspects or not known):
                return REVIEW, "duty"
            return REFER, "added"
        if cause.how == "repealed":
            if e.dst != cause.target and not below:                   # 기댄 것은 윗단위다 — 그 일부가 없어졌을 뿐 근거가 사라진 것은 아니다
                return (REVIEW, "content") if content or rel == "dependsOnDefinition" else (REFER, "cited")
            return (REVISE if rel != "dependsOnDefinition" else REVIEW), "basis"
        if cause.how == "restricted":
            hit = content and (not cause.proviso or below or _proviso(self.book.links.get((n, rel, e.dst))))
            return (REVIEW if hit else REFER), "restricted"
        if cause.how == "supplemented":
            return (REVIEW if rel in _MIRRORS else REFER), "supplemented"
        if cause.how == "mentioned":
            return REFER, "mentioned"
        if cause.aspects and cause.aspects <= set(O.ONE_STEP_ASPECTS):
            return REFER, "wording"
        if cause.aspects == {"ValueChanged"}:
            return REFER, NEAR
        if rel == "dependsOnDefinition":
            return (REVIEW if not known or cause.aspects & _TERM_ASPECTS else REFER), "term_use"
        return (REVIEW, "content") if content else (REFER, "cited")

    def _requirements(self, cause: _Cause) -> list[Finding]:
        """그 변경이 바꾸거나 새로 만든 요건을 받는 내규의 요건 — 수치 판정 · 값을 맡긴 것 · 이미 정해 둔 것."""
        out: list[Finding] = []
        mine = set(cause.changes)
        judged: dict[str, str] = {}                                   # 내규 요건 → 판정
        rows = [r for r in self.q["value_impact"] if r[0] in mine and r[2] in self.internal]
        for _, ir, _, iv, iu, _, nv, eu, way, said in rows:
            judged[ir] = compare(way.lstrip(":"), float(iv), iu.lstrip(":"), float(nv), eu.lstrip(":"))
            if iu == eu and VERDICTS[judged[ir]] != said:                 # 질의의 판정 글도 같은 낱말이다(`di_queries._VERDICT`)
                logger.warning("[di] 수치 판정이 질의와 다르다: %s %s %s — %s, 질의는 %s", ir, iv, nv, judged[ir], said)
        uppers: dict[str, list[tuple[str, str]]] = defaultdict(list)  # 내규 요건 → 그것이 받는 내규 요건과 적힌 조항
        was: dict[str, str] = {}                                      # 요건 → 개정 전의 값(새로 생긴 요건이면 없다)
        for r in self.q["value_check"]:
            was[r[3]] = r[4]
            if r[8] in self.internal:
                uppers[r[0]].append((r[3], r[8]))
        for c, ir, x, iv, iu, er, nv, eu, way, _ in rows:
            verdict = judged[ir]
            action = REVISE if verdict in ("short", "stale") else REVIEW if verdict == "unit" else KEEP
            above = [(q, at) for q, at in uppers.get(ir, ()) if judged.get(q) in ("short", "stale")]
            upstream = sorted(at for _, at in above)[0] if above and action == KEEP else ""
            steps, ai = self._requirement_path(ir, er, x)
            out.append(Finding(x, FOLLOW if upstream else action, "value", [c], self.changes[c].unit, len(steps), "content", ai, upstream, steps, {
                "requirement": ir, "of": er, "mine": iv, "unit": iu.lstrip(":"), "theirs": nv, "their_unit": eu.lstrip(":"), "was": was.get(er, ""), "direction": way.lstrip(":"), "verdict": verdict}))
        deferred = set()
        for c, ir, x, er in self.q["deferred"]:
            if c in mine and x in self.internal:
                deferred.add(ir)
                steps, ai = self._requirement_path(ir, er, x)
                out.append(Finding(x, KEEP, "deferred", [c], self.changes[c].unit, len(steps), "content", ai, "", steps, {"requirement": ir, "of": er}))
        for c, ir, x, er in self.q["covered"]:
            if c not in mine or x not in self.internal or ir in judged or ir in deferred or self.changes[c].type != "Added":
                continue
            steps, ai = self._requirement_path(ir, er, x)
            theirs = self.book.changes[c].new_text if c in self.book.changes else self.book.unit(self.changes[c].unit).text
            word = _AT_ONCE.search(theirs or "")                      # 새 의무는 「지체 없이」, 내규의 그 조항은 「3영업일 이내」 — 이행한 것인지 사람이 봐야 한다
            timed = next((q for q in sorted(self.book.reqs.values(), key=lambda q: (q.node != ir, q.node)) if q.unit == x and q.kind in ("Deadline", "LeadTime")), None) if word else None
            out.append(Finding(x, REVIEW if timed else KEEP, "covered", [c], self.changes[c].unit, len(steps), "content", ai, "", steps,
                               {"requirement": ir, "of": er, **({"at_once": word.group(), "mine_text": timed.text} if timed else {})}))
        return [f for f in out if not self.off_scope(f.unit, f.target, f.changes)]

    def _requirement_path(self, ir: str, er: str, x: str) -> tuple[list[Step], bool]:
        """요건끼리의 이행을 따라간 길 — (칸, LLM 이 읽은 연결을 거쳐야만 닿는가). 규칙만의 길이 있으면 그 길."""
        for only_rule in (True, False):
            prev: dict[str, str] = {ir: ""}
            todo = [ir]
            while todo and er not in prev:
                n = todo.pop(0)
                for (a, b), proof in self.book.req_links.items():
                    if a == n and b not in prev and (not only_rule or proof.layer != "LLM"):
                        prev[b] = a
                        todo.append(b)
            if er in prev:
                chain = [er]
                while prev[chain[0]]:
                    chain.insert(0, prev[chain[0]])
                return [Step("fulfills", self.book.reqs[b].unit if b in self.book.reqs else b, self.book.req_links[(a, b)].layer == "LLM")
                        for a, b in zip(chain, chain[1:], strict=False)], not only_rule
        return [Step("fulfills", self.book.reqs[er].unit if er in self.book.reqs else er)], False

    # ── 공백과 반영 위치 ──
    def _gaps(self, causes: list[_Cause]) -> list[Gap]:
        out: list[Gap] = []
        tops = {self.top(x) for x in self.internal}
        for c, er, t in self.q["gap"]:
            if c not in self.changes or self.changes[c].not_applicable or self.changes[c].type != "Added":
                continue
            seen: dict[str, dict] = {}

            def add(x: str, score: float, code: str, seen=seen, t=t, **more) -> None:
                if x not in self.internal or self.scopes.excluded(x, t):
                    return
                p = seen.setdefault(self.top(x), {"score": 0.0, "reasons": {}, "unit": x, "best": 0.0, "tie": 0.0})
                if code not in p["reasons"]:                          # 같은 까닭은 조마다 한 번만 센다
                    if code in _TIES:                                 # 셋 다 「그 외부 조와 이미 이어져 있다」 는 말이다 — 가장 센 것 하나만
                        p["score"], p["tie"] = p["score"] + max(score - p["tie"], 0), max(score, p["tie"])
                    else:
                        p["score"] += score
                    p["reasons"][code] = {"code": code, "unit": x, **more}
                if score > p["best"]:
                    p["best"], p["unit"] = score, x

            for x, proof in self.book.partial.get(t, ()):
                add(x, PARTIAL * (proof.share or 1), "partial", missing=proof.why.removeprefix("빠진 것:").strip())
            for cause in causes:
                if cause.by and cause.how in ("restricted", "supplemented") and c in cause.changes:
                    for (x, spot), f in self.found.items():
                        if spot == f"새 관계 {cause.target}" and f.action == REVIEW:
                            add(x, RESTRICTED, cause.how, target=cause.target)
            for _, _, x, u in P.same_article([(c, t)], self.parts, [(e.src, e.rel, e.dst) for e in self.edges]):
                add(x, 1, "same_article", target=u)
            held: dict[str, dict[str, tuple[str, str]]] = {}          # 같은 조의 다른 의무를 이미 정해 둔 조가 그 의무도 적을 자리다 — 여럿을 정해 둔 조일수록
            for ir, q in self.book.req_links:
                mine, theirs = self.book.reqs.get(ir), self.book.reqs.get(q)
                if mine and theirs and q != er and self.top(theirs.unit) == self.top(t):
                    held.setdefault(self.top(mine.unit), {}).setdefault(q, (mine.unit, theirs.unit))
            for rows in held.values():
                x, u = next(iter(rows.values()))
                add(x, SIBLING + 0.5 * (len(rows) - 1), "sibling", target=u)
            for n in self.line(t):
                for tp in sorted(self.on.get(n, ())):
                    here = {self.top(x) for x in self.about[tp]}
                    for x in sorted(self.about[tp], key=self.order):     # 드문 주제일수록 무겁다
                        add(x, TOPIC * math.log(len(tops) / max(len(here), 1)) / math.log(max(len(tops), 2)), f"topic:{tp}", topic=tp)
            places = sorted((Place(n, p["unit"], round(p["score"], 2), list(p["reasons"].values())) for n, p in seen.items()),
                            key=lambda p: (self._kind(p.node) in _FOLLOWS, -p.score, _PLACE_ORDER.get(self._kind(p.node), 9), self.order(p.node)))
            missing = [{"unit": x, "missing": proof.why.removeprefix("빠진 것:").strip(), "share": proof.share} for x, proof in self.book.partial.get(t, ()) if x in self.internal]
            out.append(Gap(c, t, er, missing, places[:PLACES]))
            if places:
                self.put(Finding(places[0].unit, ADD, "gap", [c], t, 0, "content", True, facts={"requirement": er, "rank": 1}), f"공백 {c}")
        for g in out:                                                 # 새 의무를 적을 조를 고치면 그 조에 기대는 조항도 함께 본다
            if g.places:
                at = g.places[0].unit
                known = {at: _Act(ADD, "gap", ())}
                self._chain(known, set(), {})
                for n, k in known.items():
                    seen = any(u == n and g.change in f.changes and WEIGHT[f.action] <= WEIGHT[FOLLOW] for (u, _), f in self.found.items())
                    if n != at and n in self.internal and not seen and not self.scopes.excluded(n, g.unit):
                        self.put(Finding(n, FOLLOW, CHAIN, [g.change], at, len(k.path), "content" if all(s.rel in (*P.CONTENT_RELS, P.DOWN) for s in k.path) else "cited",
                                         True, at, list(k.path)), f"신설 {at}")
        return sorted(out, key=lambda g: self.order(g.unit))

    def _kind(self, n: str) -> str:
        d = self.book.doc_of(n)
        return d.kind if d else ""

    # ── 정비 목록 ──
    def _items(self) -> list[Item]:
        owners, bodies = dict(self.q["owners"]), {d: b.lstrip(":") for d, b in self.q["approvals"]}
        rank = self._ranks(bodies)
        by: dict[str, list[Finding]] = defaultdict(list)
        for f in self.found.values():
            by[self.top(f.unit)].append(f)
        out = []
        for node, fs in by.items():
            settled = {c for f in fs if f.action != REFER for c in f.changes}
            fs = self._fold([f for f in fs if f.action != REFER or not set(f.changes) <= settled])
            days = [self.changes[c].effective for f in fs for c in f.changes if self.changes[c].effective]
            body = bodies.get(self.doc.get(node, ""), "")
            it = Item(node, fs[0].action, fs, owners.get(node, ""), body, rank.get(body, len(rank) + 1), min(days, default=None),
                      sorted({self.changes[c].source for f in fs for c in f.changes}, key=self.order))
            if it.action in TO_DO:
                it.followers = self._followers(node, sorted({u for f in fs if f.action in TO_DO for u in f.units}, key=self.order))
            out.append(it)
        return sorted(out, key=lambda i: (WEIGHT[i.action], i.phase, self.order(i.node)))

    def _fold(self, findings: list[Finding]) -> list[Finding]:
        """한 조의 까닭들 — 같은 까닭(조치 · 종류 · 변경 · 설명)이 여러 항과 호에 닿았으면 가장 바로 기대는 조항 하나로 묶는다."""
        out: dict[tuple, Finding] = {}
        for f in sorted(findings, key=lambda f: (WEIGHT[f.action], f.hops, len(f.path), self.order(f.unit), f.kind)):
            first = out.setdefault((f.action, f.kind, tuple(sorted(f.changes)), f.why), f)
            if first is not f:
                first.also.append(f)
        return list(out.values())

    def _ranks(self, bodies: dict[str, str]) -> dict[str, int]:
        """승인권자 → 정비 순서. 그 승인권자의 문서 가운데 가장 윗단계의 차례다(규정 → 지침 → 매뉴얼 · 서식)."""
        level: dict[str, int] = {}
        for d, body in bodies.items():
            doc: Doc | None = self.book.docs.get(d.removeprefix("d:"))
            level[body] = min(level.get(body, 9), _LEVEL.get(doc.kind if doc else "", 9))
        return {b: i + 1 for i, b in enumerate(sorted(level, key=lambda b: (level[b], b)))}

    def _followers(self, node: str, units: list[str]) -> list[dict]:
        """그 조를 고치면 함께 볼 내규의 조 — 내용으로 이어지는 것은 여러 단계까지, 인용은 한 단계까지."""
        content = P.reach(units, self.edges, self.parts, rels=P.CONTENT_RELS)
        every = P.reach(units, self.edges, self.parts)
        best: dict[str, dict] = {}
        for hits, kind in ((content, "content"), (every, "cited")):
            for n, h in hits.items():
                top = self.top(n)
                if n not in self.internal or top == node or h.hops == 0 or h.path[0].rel not in O.LEAF_RELS or kind == "cited" and h.hops > 1:
                    continue
                if h.path[0].rel == "dependsOnDefinition":
                    continue                                         # 용어를 쓰는 조항은 용어의 까닭으로 따로 낸다
                if top not in best or h.hops < best[top]["hops"]:
                    best[top] = {"node": top, "unit": n, "hops": h.hops, "link": kind, "rel": h.path[0].rel}
        return sorted(best.values(), key=lambda r: (r["hops"], self.order(r["node"])))

    def _reach(self) -> None:
        """변경마다 영향이 닿은 내규 조항 전부(5.1 의 뜻) — 세 방식 비교와 정답표가 쓰는 모양이다. 조치와 관계없다. 당사 해당 없음이면 비고, 적용 범위 밖의 조항은 뺀다."""
        for c in self.changes.values():
            if c.not_applicable:
                self.reach[c.key] = {}
            elif c.type == "Renumbered":                             # 번호 이동은 한 칸 — 그 번호로 인용한 조항만
                self.reach[c.key] = {f.unit: {"hops": 1, "link": f.link, "ai": f.ai} for (_, spot), f in self.found.items() if spot == f"번호 {c.key}"}
            else:
                self.reach[c.key] = {n: {"hops": i.hops, "link": "content" if i.grade == P.GRADE_CONTENT else "cited", "ai": i.needs_llm, "inherited": i.inherited, "below": i.below}
                                     for n, i in self.impact(c.unit, c.type == "Amended").items()
                                     if n in self.internal and not i.container and n not in self.under(c.unit) and not self.scopes.excluded(n, c.unit)}

    def _look_alikes(self) -> None:
        """같은 주제를 다루지만 적용 범위가 달라 뺀 조항 — 글이 닮은 것을 찾는 검색이면 함께 나올 것이라, 뺀 까닭을 보인다."""
        for c in self.changes.values():
            if not c.not_applicable and c.type != "Renumbered":
                for x in sorted({x for n in self.line(c.unit) for tp in self.on.get(n, ()) for x in self.about[tp]}, key=self.order):
                    self.off_scope(x, c.unit, [c.key])

    def _conflicts(self, items: list[Item]) -> list[Conflict]:
        todo = {f.unit for i in items for f in i.findings if f.action == REVISE}
        out, later = [], {t for c, t, _ in self.q["changes"] if c not in self.changes}      # 이번에 보지 않는 개정이 바꾼 조항 — 전부터 어긋나 있던 것이 아니다
        for ir, iv, iu, er, ev, eu, way, _, at in self.q["value_check"]:
            me = self.book.reqs.get(ir)
            x = me.unit if me else ir
            if x not in self.internal or at in later:
                continue
            verdict = compare(way.lstrip(":"), float(iv), iu.lstrip(":"), float(ev), eu.lstrip(":"))
            if verdict in ("short", "stale"):
                out.append(Conflict({"requirement": ir, "unit": x, "value": iv, "unit_of": iu.lstrip(":")}, {"requirement": er, "unit": at, "value": ev, "unit_of": eu.lstrip(":")},
                                    verdict, x in todo))
        return sorted(out, key=lambda c: (self.order(c.lower["unit"]), self.order(c.upper["unit"])))

    def _phases(self, items: list[Item]) -> list[dict]:
        out: dict[int, dict] = {}
        for i in items:
            if i.action in TO_DO:
                p = out.setdefault(i.phase, {"phase": i.phase, "approval": i.approval, "items": [], "owners": {}})
                p["items"].append(i.node)
                if i.owner:
                    p["owners"][i.owner] = p["owners"].get(i.owner, 0) + 1
        after = {i.node: {f["node"] for f in i.followers if f["link"] == "content"} for i in items}        # 이 조를 고친 뒤에 볼 조
        for p in out.values():
            p["items"] = _in_order(sorted(p["items"], key=self.order), after)
        return [out[k] for k in sorted(out)]

    def _cautions(self, gaps: list[Gap]) -> list[dict]:
        out = []
        unknown = [c.key for c in self.changes.values() if not c.effective and not c.effective_for]
        if unknown:
            whose = dict.fromkeys(self.book.revisions[r].label if r in self.book.revisions else r for r in (self.changes[k].revision for k in unknown))
            out.append({"code": "no_effective", "text": f"시행일 미확인 — {', '.join(whose)}", "changes": unknown})
        for c in self.changes.values():
            if c.not_applicable:
                out.append({"code": "not_applicable", "text": f"당사 해당 없음 — {c.not_applicable}", "changes": [c.key]})
        for r in self.book.revisions.values():
            for note in r.notes:
                if any(c.revision == r.node for c in self.changes.values()):
                    out.append({"code": "revision_note", "text": note, "revision": r.node})
        if lost := [g for g in gaps if not g.places]:
            label = lambda g: self.book.reqs[g.requirement].label if g.requirement in self.book.reqs else ""      # noqa: E731
            named = [f"{self.book.name(g.unit, new=True)} {label(g)}".strip() for g in lost]
            out.append({"code": "no_place", "text": f"반영 위치 후보가 없는 신설 의무 — {', '.join(named)}", "changes": [g.change for g in lost]})
        return out

    # ── 한 줄 까닭 ──
    def why(self, f: Finding) -> str:
        """까닭을 한 줄로 — 화면의 「사유」 다. 이름 뒤에 조사를 붙이지 않는다(받침을 모른다)."""
        b, x = self.book, f.facts
        req = lambda k: (b.reqs[x[k]].label or b.reqs[x[k]].text) if x.get(k) in b.reqs else ""      # noqa: E731
        about = lambda k: f"({req(k)})" if req(k) else ""      # noqa: E731
        if f.kind == "value":
            mine, theirs = amount(x["mine"], x["unit"]), amount(x["theirs"], x["their_unit"])
            return {"short": f"현행 {mine}, 개정 기준 {theirs} — 기준 미달{about('of')}",
                    "stale": f"현행 {mine}, 개정 후 {theirs} — 현행화 필요{about('of')}",
                    "meets": f"현행 {mine}, 개정 기준 {theirs} — 기준 충족{about('of')}",
                    "stricter": f"현행 {mine}, 개정 기준 {theirs} — 강화 기준{about('of')}",
                    "unit": f"현행 {mine}, 개정 기준 {theirs} — 단위 상이, 담당자 확인{about('of')}"}[x["verdict"]] + \
                   (f". 상위 조항 개정 시 재검토 — {b.name(f.upstream)}" if f.upstream else "")
        if f.kind == "number":
            return f"인용 조항 번호 변경 — {x['old']} → {x['new']}"
        if f.kind == "term":
            return f"대응 용어의 정의 변경 또는 신설 — 외부 규정 「{x['term']}」, 내규 「{x['own']}」"
        if f.kind == "term_name":
            return f"용어 명칭 변경 — 「{x['old']}」 → 「{x['new']}」"
        if f.kind == "term_use":
            return f"「{x['own']}」 용어 사용 — 정의 개정 시 연동 확인" if f.upstream and x.get("own") else "정의가 변경된 용어 사용 — 적용 대상 변동"
        if f.kind == "covered":
            return f"신설 의무 반영 완료{about('requirement')}" + (
                f" — 이행 시기 대조 필요: 개정 조항 「{x['at_once']}」, 현행 「{x['mine_text']}」" if x.get("at_once") else "")
        if f.kind == "gap":
            return f"신설 의무에 대응하는 내규 조항 없음{about('requirement')} — 반영 위치 1순위"
        if f.kind == "chain":
            if not f.upstream:
                return "외부 조항을 경유해 개정 조항과 연결"
            todo = f.action != REFER and any(u == f.upstream and g.action in TO_DO for (u, _), g in self.found.items())
            return f"{'선행 개정' if todo else '연동 확인'} 조항과 연결 — {b.name(f.upstream)}"
        by = f" — {b.name(x['by'], new=True)}" if x.get("by") else ""
        return {"deferred": "외부 규정의 기준을 그대로 적용 — 개정 불필요",
                "basis": "근거 조항 삭제",
                "duty": "이행 대상 외부 조항에 의무 신설",
                "content": "근거 조항의 내용 변경",
                "restricted": f"참조 조항에 예외 신설{by}",
                "supplemented": f"참조 조항의 보충 조항 신설{by}",
                "mentioned": f"신설 조항이 인용한 조항을 참조{by}",
                "added": "근거 조항에 항목 신설",
                "near": "기준 수치가 변경된 조항을 인용하나 해당 수치를 규정하지 않음",
                "wording": "근거 조항의 자구 수정",
                "cited": "인용 관계"}[f.kind]


def _in_order(nodes: list[str], after: dict[str, set[str]]) -> list[str]:
    """먼저 고칠 것이 앞에 오게 — 서로 기대는 것끼리는 문서의 차례 그대로."""
    out, left = [], list(nodes)
    while left:
        free = next((n for n in left if not any(n in after.get(m, ()) for m in left if m != n)), left[0])
        out.append(free)
        left.remove(free)
    return out


_FOLLOWS = ("InternalManual", "InternalForm")      # 새 의무는 규정이나 지침에 적고 매뉴얼과 서식은 그것을 따른다 — 규정과 지침에 후보가 없을 때만 앞에 온다
_PLACE_ORDER = {"InternalGuideline": 0, "InternalRegulation": 1, "InternalManual": 2, "InternalForm": 3}       # 점수가 같으면 — 세부 의무는 지침에 두는 것이 보통이다


def _proviso(proof: Proof | None) -> bool:
    """그 관계가 조항의 단서를 가리켰는가 — 「제12조제2항 단서에 따라」 · 「제1항 단서에도 불구하고」."""
    if proof is None or not proof.cited_as:
        return False
    return re.search(r"\s*".join(map(re.escape, "".join(proof.cited_as.split()))) + r"\s*단서", proof.sentence) is not None


def _distinct(rows: list[dict]) -> list[dict]:
    seen: dict[tuple[str, str], dict] = {}
    for r in rows:
        old = seen.setdefault((r["unit"], r["target"]), {**r, "changes": []})
        old["changes"] = list(dict.fromkeys([*old["changes"], *r["changes"]]))
    return list(seen.values())
