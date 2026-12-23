"""문서 변경 영향도 분석 — 테이블(`DI_*`)의 행을 층별 트리플로 바꾼다(관계형 → RDF 매핑). 설계 `docs/design/10` 6.3. 순수 함수다 — DB · LLM 을 쓰지 않는다.

  Snapshot           문서 세트 하나의 지금 상태: 버전마다의 조문과 거기 달린 사실. 테이블에서 읽거나(`di_store.read_snapshot` — 모든 층), 추출한 것에서
                     바로 만든다(`from_extraction` — 규칙 층, LLM 이 읽은 것을 주면 그 층까지). 같은 문서면 둘이 같다(통합 테스트가 지킨다)
  choose_versions    문서마다 어느 버전을 「지금」 으로 보고(기준 버전) 어디까지의 개정을 변경으로 볼지 정한다
  to_facts           → 층별 트리플(`di_facts.Facts`)과 사람에게 알릴 것
  compare            정답 그래프(원고의 `Corpus.facts`)와 관계마다 비교한다 — 규칙만으로 어디까지 채워졌고 무엇이 LLM 의 몫인지

어느 층에 넣나(설계 4.1)
  · 기준 버전의 조문과 사실 → 구조 · 관계 · 속성 층. 기준 뒤의 버전으로 간 개정 → 변경 층.
  · 관계의 층은 그 사실을 얻은 방법으로 정한다: 규칙이 추출했거나 사람이 넣은 것은 관계(규칙), LLM 이 읽어 낸 것은 관계(LLM). 같은 사실이 둘 다에 있으면
    규칙 쪽에만 둔다 — 추론의 근거가 어느 층을 가리킬지 정해져야 한다. 규칙이 정한 인용의 종류(근거인가 인용인가)를 LLM 이나 사람이 고쳤으면 고친 것만 넣는다.
  · 변경 층에만 있는 것(신설 조문 · 새 용어 · 새 요건)에 걸린 관계는 누가 적었든 변경 층에 간다 — 추론에 든 그래프를 건드리지 않고 개정만 갈아 끼우려고.
변경 층에 들어가는 것은 원고 도구가 정답을 만들 때와 같다(`di_manuscript.Corpus.facts`): 신설 조문의 구조와 그 조문이 적은 사실 전부, 있던 조문에 새로 적힌
요건 · 용어 · 적용 범위, 고친 조문에 새로 적힌 관계, 그리고 변경 이벤트.

넣지 않는 것(테이블에는 그대로 있다)
  · 풀지 못한 인용(세트 밖의 문서 · 없는 번호), 사람이 뺀 것, 확정하지 않은 역할 · 범위 · 주제, 「삭제」 만 남은 자리
  · 자기 윗단위나 아랫단위를 가리킨 인용(「제3호부터 제6호까지의 경우에는 …」 이라고 적은 항) — 부분과 전체로 이미 이어져 있고, 적으면 물려받기가
    형제끼리 기대게 만든다(그 항의 제1호가 제3호에 기댄다). 개정판 비교가 「새로 적은 관계」 에서 빼는 것과 같다
  · 부칙의 숫자(「직원이 100명 미만인 회사는 …」) — 지킬 요건이 아니라 시행의 조건이다(이것도 개정판 비교와 같다)
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, fields, replace
from typing import TYPE_CHECKING

from app import di_onto as O
from app.di_facts import Facts
from app.di_split import XDoc, unit_label

if TYPE_CHECKING:
    from app.di_llm import Reading

BASE, CHANGE = "BASE", "CHANGE"             # DI_DOC.graph_role — 그래프의 기준 버전 · 변경 층에 든 개정의 버전
LAYER_OF = {"RULE": "REL", "HUMAN": "REL", "LLM": "LLM"}      # DI_* 의 layer → 그래프의 층
NEW_MARK = "(신설)"
CLAUSE_RELS = (*O.CITED_RELS, "implements")                    # 조문이 조문에 거는 관계

_CODE = re.compile(r"^[A-Z][A-Za-z0-9]*$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class MappingError(Exception):
    """화면에 그대로 보여 줄 오류."""


# ── 스냅숏 ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Ref:
    """조문 · 용어 · 요건이 다른 것에 거는 관계 하나."""
    rel: str                 # 어휘의 관계 이름
    doc: str                 # 대상이 든 문서의 코드. "" = 사전의 것(역할 · 범위 · 주제)
    key: str | None          # 대상의 ID(조문 · 용어 · 요건, 또는 사전의 키). None = 문서 자체
    layer: str = "RULE"      # 그 사실을 얻은 방법: RULE · LLM · HUMAN


@dataclass
class Unit:
    key: str                 # 조문 ID
    kind: str
    parent: str | None
    label: str               # 이 버전의 번호로 적은 이름표
    addendum: bool = False   # 부칙(과 그 아래)
    refs: list[Ref] = field(default_factory=list)      # 인용 · 쓰는 용어 · 확정한 역할과 범위와 주제


@dataclass
class Term:
    key: str                 # 용어 ID
    label: str
    unit: str                # 정의한 조문
    layer: str = "RULE"
    refs: list[Ref] = field(default_factory=list)      # adoptsTerm · definedUsing


@dataclass
class Requirement:
    key: str                 # 요건 ID
    unit: str                # 적은 조문
    kind: str
    direction: str | None
    unit_of: str | None
    value: float | int | None
    label: str | None
    layer: str = "RULE"
    refs: list[Ref] = field(default_factory=list)      # implementsRequirement · defersTo


@dataclass(frozen=True)
class Event:
    """변경 이벤트. old · new = 그 글이 있던 앞 버전 · 새 버전의 조문 ID(본문이 항으로 바뀐 개정에서는 `unit` 과 다를 수 있다)."""
    key: str
    unit: str
    change_type: str
    aspects: tuple[str, ...] = ()
    old: str | None = None
    new: str | None = None
    req: str | None = None
    term: str | None = None
    old_value: float | int | None = None
    new_value: float | int | None = None
    old_label: str | None = None
    new_label: str | None = None
    effective: str | None = None
    effective_for: str | None = None
    refers: tuple[str, ...] = ()        # `<문서 코드>_<조문 ID>`


@dataclass
class Revision:
    key: str
    label: str | None = None
    effective: str | None = None
    events: list[Event] = field(default_factory=list)


@dataclass
class Version:
    """문서의 버전 하나."""
    code: str
    version: str
    title: str
    kind: str
    owner: str | None = None
    scopes: tuple[str, ...] = ()
    role: str | None = None             # BASE · CHANGE · None(그래프에 없다)
    units: dict[str, Unit] = field(default_factory=dict)          # 조문 ID → 조문(문서의 차례, 「삭제」 만 남은 자리는 뺀다)
    terms: dict[str, Term] = field(default_factory=dict)
    reqs: dict[str, Requirement] = field(default_factory=dict)
    revision: Revision | None = None    # 앞 버전에서 이 버전으로 온 개정(첫 버전이면 None)

    def line(self, key: str | None) -> list[str]:
        """그 조문부터 맨 윗단위까지의 ID."""
        out: list[str] = []
        while key is not None and key in self.units and key not in out:
            out.append(key)
            key = self.units[key].parent
        return out


@dataclass
class Snapshot:
    key: str                            # 문서 세트의 키(자료의 이름 공간)
    cfg: dict                           # 사전 — `space.toml` 의 모양(`dictionary` 가 고른 것만)
    series: dict[str, list[Version]] = field(default_factory=dict)      # 문서 코드 → 버전(차례대로)

    @property
    def internal(self) -> set[str]:
        return {c for c, vs in self.series.items() if vs[0].kind.startswith("Internal")}


def dictionary(cfg: dict) -> dict:
    """문서 세트의 설정에서 그래프에 넣는 것만, 정해진 차례로 — 파일(`space.toml`)에서 온 것과 테이블에서 온 것이 같아지게."""
    def table(name: str, *cols: str) -> dict[str, dict]:
        return {k: {c: row[c] for c in ("label", *cols) if row.get(c)} for k, row in sorted(cfg.get(name, {}).items())}

    company = {k: v for k, v in (cfg.get("company") or {}).items() if k in ("key", "label", "licenses") and v}
    return {"company": company, "scope": table("scope", "broader"), "disjoint": sorted([list(x) for x in cfg.get("disjoint", [])]),
            "org": table("org"), "role": table("role", "member_of"), "topic": table("topic", "broader"),
            "approval": dict(sorted((cfg.get("approval") or {}).items()))}


class Builder:
    """스냅숏을 만든다 — 테이블에서 읽는 쪽과 추출한 것에서 만드는 쪽이 같은 모양을 내게 하는 한 곳."""

    def __init__(self, key: str, cfg: dict):
        self.snap = Snapshot(key, dictionary(cfg))
        self.at: dict[tuple[str, str], Version] = {}

    def version(self, x: XDoc, ids: dict[str, str], *, owner: str | None = None, scopes: Iterable[str] = (), role: str | None = None) -> None:
        """문서의 버전 하나. ids = 자리 → 조문 ID."""
        v = Version(x.code, x.version, x.title, x.kind, owner, tuple(scopes), role)
        for u in x.units:
            v.units[ids[u.addr]] = Unit(ids[u.addr], u.kind, ids[u.parent.addr] if u.parent is not None else None, unit_label(x, u), u.top.kind == "Addendum")
        self.at[(x.code, x.version)] = v
        self.snap.series.setdefault(x.code, []).append(v)

    def unit_ref(self, code: str, version: str, unit: str, ref: Ref) -> None:
        u = self.at[(code, version)].units.get(unit)
        if u is not None:
            u.refs.append(ref)

    def term(self, code: str, version: str, t: Term) -> None:
        self.at[(code, version)].terms[t.key] = t

    def term_ref(self, code: str, version: str, term: str, ref: Ref) -> None:
        self.at[(code, version)].terms[term].refs.append(ref)

    def req(self, code: str, version: str, q: Requirement) -> None:
        self.at[(code, version)].reqs[q.key] = q

    def req_ref(self, code: str, version: str, req: str, ref: Ref) -> None:
        self.at[(code, version)].reqs[req].refs.append(ref)

    def revision(self, code: str, version: str, r: Revision) -> None:
        self.at[(code, version)].revision = r

    def event(self, code: str, version: str, e: Event) -> None:
        self.at[(code, version)].revision.events.append(e)

    def done(self) -> Snapshot:
        def tidy(refs: list[Ref]) -> list[Ref]:
            mended = {(r.doc, r.key) for r in refs if r.layer != "RULE" and r.rel in O.CITED_RELS}      # 인용의 종류를 고친 자리 — 규칙이 정한 종류는 뺀다
            return sorted({r for r in refs if r.layer != "RULE" or r.rel not in ("basedOn", "cites") or (r.doc, r.key) not in mended},
                          key=lambda r: (r.rel, r.doc, r.key or "", r.layer))

        self.snap.series = {c: sorted(vs, key=lambda v: v.version) for c, vs in sorted(self.snap.series.items())}
        for v in self.at.values():
            v.terms, v.reqs = dict(sorted(v.terms.items())), dict(sorted(v.reqs.items()))
            for x in (*v.units.values(), *v.terms.values(), *v.reqs.values()):
                x.refs = tidy(x.refs)
            if v.revision is not None:
                v.revision.events.sort(key=lambda e: e.key)
        return self.snap


def plain_number(n: float | int | None) -> float | int | None:
    """7.0 → 7 — 같은 값은 같은 글로 적는다(트리플은 글이다)."""
    return int(n) if n is not None and float(n).is_integer() else n


def differences(a: Snapshot, b: Snapshot) -> list[str]:
    """재료 둘이 다른 곳(없으면 빈 목록) — 저장한 것과 테이블에서 다시 읽은 것을 비교할 때 쓴다.

    그래프에서의 자리(`Version.role`)는 보지 않는다 — 그래프를 만든 쪽이 테이블에 적는 값이라 추출한 것에는 없다.
    """
    out = [] if (a.key, a.cfg) == (b.key, b.cfg) else ["사전이 다르다"]
    va, vb = ({(v.code, v.version): v for vs in s.series.values() for v in vs} for s in (a, b))
    if list(va) != list(vb):
        out.append(f"문서 버전이 다르다: {sorted(set(va) ^ set(vb)) or '차례'}")
    for k in (k for k in va if k in vb):
        for name in (f.name for f in fields(Version) if f.name != "role"):
            x, y = getattr(va[k], name), getattr(vb[k], name)
            if x == y:
                continue
            if isinstance(x, dict):
                keys = [n for n in (*x, *(n for n in y if n not in x)) if x.get(n) != y.get(n)]
                out.append(f"{k[0]}@{k[1]} {name}: {len(keys)}곳 {keys[0]} — {x.get(keys[0])} ≠ {y.get(keys[0])}"[:600])
            else:
                out.append(f"{k[0]}@{k[1]} {name}: {x} ≠ {y}"[:600])
    return out


def from_extraction(key: str, cfg: dict, got: dict, lib, diffs: dict, metas: dict | None = None, llm: Reading | None = None) -> Snapshot:
    """추출한 것(`di_extract.extract_space`)과 개정판 비교의 결과(`di_diff.diff_space`)에서 바로 — 규칙 층과, LLM 이 읽은 것(`di_llm.read_space`)을 주면 그 층.

    metas = (문서 코드, 버전) → (소관 부서, 범위들). 문서를 올리는 사람이 정하는 값이라 추출한 것에는 없다.
    """
    b = Builder(key, cfg)
    for k, ex in got.items():
        owner, scopes = (metas or {}).get(k, (None, ()))
        b.version(ex.doc, diffs[k].keys, owner=owner, scopes=scopes)

    def then(code: str, version: str):
        """그 문서의, 글을 쓴 때의 버전의 비교 결과."""
        return diffs[(code, lib.as_of(code, version).version)]

    for (code, version), ex in got.items():
        vd = diffs[(code, version)]
        at = (code, version)
        for c in ex.cites:
            if c.status == "ok":
                dst = None if c.dst is None else (diffs[(c.doc, c.version)] if c.version else then(c.doc, version)).keys[c.dst]
                b.unit_ref(*at, vd.keys[c.src], Ref(c.rel, c.doc, dst))
        first: dict[str, str] = {}
        for d in ex.defs:
            first.setdefault(d.label, vd.terms[(d.unit, d.label)])
        for d in ex.defs:
            me = vd.terms[(d.unit, d.label)]
            b.term(*at, Term(me, d.label, vd.keys[d.unit]))
            for (tc, label), home in zip(d.adopts, d.adopts_at, strict=True):
                b.term_ref(*at, me, Ref("adoptsTerm", tc, then(tc, version).terms[(home, label)]))
            for label in d.using:
                b.term_ref(*at, me, Ref("definedUsing", code, first[label]))
        for x in ex.uses:
            b.unit_ref(*at, vd.keys[x.unit], Ref("usesTerm", x.doc, (vd if x.doc == code else then(x.doc, version)).terms[(x.home, x.label)]))
        for q in ex.reqs:
            me = vd.reqs[(q.unit, q.start)]
            b.req(*at, Requirement(me, vd.keys[q.unit], q.kind, q.direction, q.unit_of, plain_number(q.value), q.text or None))
            for tc, ta, ts in q.implements:
                b.req_ref(*at, me, Ref("implementsRequirement", tc, then(tc, version).reqs[(ta, ts)]))
        if vd.prev is not None:
            before = diffs[(code, vd.prev)].keys
            b.revision(*at, Revision(vd.rev_key, vd.label, vd.effective, [
                Event(c.key, c.unit, c.change_type, c.aspects, before[c.old] if c.old else None, vd.keys[c.new] if c.new else None, c.req, c.term,
                      plain_number(c.old_value), plain_number(c.new_value), c.old_label, c.new_label, c.effective, c.effective_for, c.refers) for c in vd.changes]))
    if llm is not None:
        _read_by_llm(b, llm, diffs)
    return b.done()


REQ_REL = {"implements": "implementsRequirement", "defersTo": "defersTo"}                       # DI_REQ_LINK.rel_type → 어휘
TAG_REL = {"ROLE": "responsibleRole", "SCOPE": "appliesTo", "TOPIC": "hasTopic"}               # DI_CLAUSE_TAG.tag_kind → 어휘


def _read_by_llm(b: Builder, llm: Reading, diffs: dict) -> None:
    """LLM 이 읽은 것을 더한다 — 테이블에 넣었다가 읽은 것(`di_store.put_llm` → `read_snapshot`)과 같아야 한다."""
    from app.di_llm import req_name

    def req(at) -> tuple[str, str]:
        return at[0], req_name(diffs, at)

    for x in llm.links:
        if x.rel != "partial":                                     # 새 의무의 일부만 정해 둔 조문은 그래프에 넣지 않는다 — 공백의 답에 곁들인다
            b.unit_ref(x.code, x.version, diffs[(x.code, x.version)].keys[x.src], Ref(x.rel, x.to, diffs[(x.to, x.to_version)].keys[x.dst], "LLM"))
    for t in llm.tags:
        b.unit_ref(t.code, t.version, diffs[(t.code, t.version)].keys[t.unit], Ref(TAG_REL[t.kind], "", t.key, "LLM"))
    for q in llm.reqs:
        code, version, unit, _ = q.at
        b.req(code, version, Requirement(req_name(diffs, q.at), diffs[(code, version)].keys[unit], q.kind, q.direction, q.unit_of, None, q.label, "LLM"))
    for m in llm.marks:
        q = b.at[m.at[:2]].reqs[req_name(diffs, m.at)]
        q.label = m.label or q.label
        if m.direction:                                            # 뜻을 고쳤으면 그 요건은 LLM 이 읽은 것이다. 이름만 붙인 것은 규칙의 것으로 둔다
            q.direction, q.layer = m.direction, "LLM"
    for r in llm.req_links:
        to_doc, to = req(r.to)
        b.req_ref(*r.at[:2], req_name(diffs, r.at), Ref(REQ_REL[r.rel], to_doc, to, "LLM"))
    for t in llm.terms:
        b.term_ref(t.code, t.version, diffs[(t.code, t.version)].terms[(t.unit, t.label)],
                   Ref("adoptsTerm", t.to, diffs[(t.to, t.to_version)].terms[(t.to_unit, t.to_label)], "LLM"))
    for e in llm.events:
        rev = b.at[(e.code, e.version)].revision
        rev.events = [replace(x, req=req_name(diffs, e.req)) if x.key == e.key else x for x in rev.events]


# ── 버전 고르기 ──────────────────────────────────────────────────────────────
def choose_versions(snap: Snapshot, base: dict[str, str] | None = None, upto: dict[str, str] | None = None) -> tuple[dict[str, str], dict[str, str]]:
    """(문서 → 기준 버전, 문서 → 변경으로 볼 마지막 버전).

    기준 버전은 이 차례로 정한다: 준 것(`base`) → 지금 그래프의 기준(`Version.role`) → 처음이면 **가장 최근의 개정이 일어나기 바로 앞**.
      · 지금 그래프의 기준을 지키는 까닭: 개정판을 올릴 때마다 기준이 따라 움직이면 추론을 처음부터 다시 해야 한다. 기준을 옮기는 것은 개정을 확정할 때다.
      · 처음 정할 때 「문서마다 마지막 개정의 앞」 으로 하지 않는 까닭: 외부 규범이 바뀌기 전에 이미 고쳐 둔 내부 문서는 고친 버전이 「지금」 이다.
        그래서 문서 세트에서 가장 최근에 개정된 날을 찾아, 모든 문서를 그날 바로 앞의 모습으로 놓는다(같은 날 개정된 문서는 함께 변경이 된다).
    그 뒤의 버전은 모두 변경이다 — `upto` 로 어느 버전까지만 보라고 줄 수 있다.
    """
    base, upto = dict(base or {}), dict(upto or {})
    for given in (base, upto):
        for code, version in given.items():
            if code not in snap.series:
                raise MappingError(f"문서 세트에 없는 문서입니다: {code}")
            if version not in {v.version for v in snap.series[code]}:
                raise MappingError(f"{code} 에 그 버전이 없습니다: {version}")
    unset = []
    for code, vs in snap.series.items():
        if code in base:
            continue
        roles = [v.role for v in vs]
        if BASE in roles:
            base[code] = vs[roles.index(BASE)].version
        elif CHANGE in roles:                                     # 기준 버전을 지웠다 다시 올렸다 — 첫 개정의 바로 앞이 기준이다
            base[code] = vs[max(0, roles.index(CHANGE) - 1)].version
        else:
            unset.append(code)
    revised = max((snap.series[c][-1].version for c in unset if len(snap.series[c]) > 1), default=None)
    for code in unset:
        vs = snap.series[code]
        before = [v.version for v in vs if revised is None or v.version < revised]
        base[code] = before[-1] if before else vs[0].version
    for code, vs in snap.series.items():
        upto.setdefault(code, vs[-1].version)
        if upto[code] < base[code]:
            raise MappingError(f"{code} 의 마지막 버전({upto[code]})이 기준 버전({base[code]})보다 앞입니다")
    return dict(sorted(base.items())), dict(sorted(upto.items()))


# ── 트리플 ───────────────────────────────────────────────────────────────────
def local(*parts: str) -> str:
    """ID → 그래프의 이름(IRI 의 끝). 같은 자리가 두 번 나온 문서의 「#2」 는 IRI 에 못 쓰는 글자라 「-r2」 로 적는다."""
    return "_".join(parts).replace("#", "-r")


@dataclass
class Mapped:
    facts: Facts
    base: dict[str, str]                # 문서 → 기준 버전
    upto: dict[str, str]                # 문서 → 변경으로 본 마지막 버전
    revisions: list[str]                # 변경 층에 든 개정의 이름
    notes: list[str]                    # 사람에게 알릴 것
    skipped: dict[str, int]             # 규칙대로 넣지 않은 것의 수

    def roles(self, snap: Snapshot) -> dict[tuple[str, str], str | None]:
        """버전마다 그래프에서의 자리 — DI_DOC.graph_role 에 적는다."""
        return {(c, v.version): BASE if v.version == self.base[c] else CHANGE if self.base[c] < v.version <= self.upto[c] else None
                for c, vs in snap.series.items() for v in vs}


_MISS = {
    "gone": "기준 버전에 없는 조문이나 용어, 요건을 가리켜 넣지 않은 관계",
    "later": "기준 버전보다 뒤에 생긴 조문을 가리켜 넣지 않은 관계(그 문서의 버전 날짜가 개정보다 뒤입니다)",
    "moved": "다른 조로 옮겨 간 조문(그래프에는 옛 윗단위 아래에 남습니다)",
    "dict": "사전에 없는 이름이라 넣지 않은 것",
    "date": "날짜로 읽지 못해 넣지 않은 시행일",
    "event": "대상이 그래프에 없어 일부를 빼고 넣은 변경 이벤트",
}


class _Mapper:
    def __init__(self, snap: Snapshot, base: dict[str, str], upto: dict[str, str]):
        self.snap, self.base, self.upto = snap, base, upto
        self.f = Facts(snap.key)
        self.here: set[str] = set()                               # 기준에 있는 이름(문서 · 조문 · 용어 · 요건 · 사전)
        self.added: set[str] = set()                              # 변경 층에만 있는 이름
        self.misses: dict[str, list[str]] = defaultdict(list)
        self.skipped: Counter = Counter()

    def run(self) -> Mapped:
        snap, f = self.snap, self.f
        bad = [c for c in snap.series if not _CODE.match(c)]
        if bad:
            raise MappingError(f"문서 코드는 대문자로 시작하는 영문 · 숫자입니다(그래프의 이름에 씁니다): {', '.join(bad)}")
        self.dictionary()
        now, steps = [], []
        for code, vs in snap.series.items():
            names = [v.version for v in vs]
            a, z = names.index(self.base[code]), names.index(self.upto[code])
            now.append(vs[a])
            steps += list(zip(vs[a:z], vs[a + 1:z + 1], strict=True))
        for v in now:
            self.new(v.code, self.here)
        for v in now:
            self.document(v)
            self.nodes(v)
        for prev, new in steps:
            self.new_nodes(prev, new)
        for v in now:
            for src, refs in self.sources(v):
                for r in refs:
                    self.relate(v, src, r)
        for prev, new in steps:
            self.new_relations(prev, new)
            self.events(prev, new)
        twice = f.drop_overlap()
        if twice:
            self.skipped["규칙이 이미 추출한 것을 LLM 도 읽은 관계"] += twice
        notes = [f"{_MISS[k]} {len(xs)}건: {', '.join(xs[:6])}{' …' if len(xs) > 6 else ''}" for k, xs in sorted(self.misses.items())]
        return Mapped(f, self.base, self.upto, [new.revision.key for _, new in steps], notes, dict(self.skipped))

    # ── 이름 ──
    def new(self, name: str, into: set[str]) -> None:
        if name in self.here or name in self.added:
            raise MappingError(f"그래프의 이름이 겹칩니다: {name}")
        into.add(name)

    def known(self, name: str) -> bool:
        return name in self.here or name in self.added

    @staticmethod
    def name(r: Ref) -> str:
        return r.key if not r.doc else r.doc if r.key is None else local(r.doc, r.key)

    # ── 기준 버전 ──
    def dictionary(self) -> None:
        cfg = self.snap.cfg
        self.f.space(cfg)
        for kind in ("scope", "org", "role", "topic"):
            for k in cfg.get(kind, {}):
                self.new(k, self.here)
        if cfg.get("company"):
            self.new(cfg["company"].get("key", "Company"), self.here)

    def document(self, v: Version) -> None:
        def ok(key: str | None, kind: str) -> str | None:
            if key and key not in self.snap.cfg.get(kind, {}):
                self.misses["dict"].append(f"{v.code} 의 {key}")
                return None
            return key

        scopes = [s for s in v.scopes if ok(s, "scope")]
        self.f.doc(v.code, v.kind, v.title, owner=ok(v.owner, "org"), scope=scopes[0] if scopes else None)
        for s in scopes[1:]:
            self.f.rel(v.code, "appliesTo", s)

    def nodes(self, v: Version) -> None:
        f, code = self.f, v.code
        for u in v.units.values():
            self.new(local(code, u.key), self.here)
            f.unit(local(code, u.key), u.kind, code, local(code, u.parent) if u.parent else None, u.label)
        for t in v.terms.values():
            if t.unit in v.units:
                self.new(local(code, t.key), self.here)
                f.term(local(code, t.key), t.label, local(code, t.unit), layer=LAYER_OF[t.layer])
        for q in self.requirements(v):
            self.new(local(code, q.key), self.here)
            self.requirement(code, q, LAYER_OF[q.layer])

    def requirements(self, v: Version) -> Iterable[Requirement]:
        for q in v.reqs.values():
            if q.unit in v.units and v.units[q.unit].addendum:
                self.skipped["부칙의 숫자"] += 1
            elif q.unit in v.units:
                yield q

    def requirement(self, code: str, q: Requirement, layer: str) -> None:
        self.f.req(local(code, q.key), local(code, q.unit), q.kind, q.direction, q.unit_of, plain_number(q.value), q.label, layer=layer)

    @staticmethod
    def sources(v: Version) -> Iterable[tuple[str, list[Ref]]]:
        """관계를 거는 쪽 — 조문, 용어, 요건의 ID 와 그 관계."""
        for x in (*v.units.values(), *v.terms.values(), *v.reqs.values()):
            yield x.key, x.refs

    def own(self, v: Version, src: str, r: Ref) -> bool:
        """자기 자신이나 자기 윗단위 · 아랫단위를 가리킨 관계인가."""
        return r.rel in CLAUSE_RELS and r.doc == v.code and r.key is not None and (r.key in v.line(src) or src in v.line(r.key))

    def relate(self, v: Version, src: str, r: Ref, changed: bool = False) -> None:
        s, o = local(v.code, src), self.name(r)
        if not self.known(s):                                     # 넣지 않은 것(부칙의 숫자)에 달린 관계
            return
        if self.own(v, src, r):
            self.skipped["자기 윗단위나 아랫단위를 가리킨 인용"] += 1
            return
        if not self.known(o):
            self.misses["gone" if r.doc else "dict"].append(f"{s} → {o}")
            return
        if not changed and o in self.added and r.layer == "RULE":
            self.misses["later"].append(f"{s} → {o}")
            return
        changed = changed or s in self.added or o in self.added
        self.f.rel(s, r.rel, o, layer="CHG" if changed else LAYER_OF[r.layer])

    # ── 개정 ──
    def new_nodes(self, prev: Version, new: Version) -> None:
        if new.revision is None:
            raise MappingError(f"{new.code} {new.version} 은 앞 버전과 비교한 결과가 없습니다 — 개정판 비교를 먼저 저장해야 합니다")
        f, code, rev = self.f, new.code, new.revision
        self.new(local(rev.key), self.added)
        f.revision(local(rev.key), code, self.day(rev.effective, rev.key), rev.label)
        born = {e.unit for e in rev.events if e.change_type == "Added"}
        for u in new.units.values():
            if u.key in prev.units:
                old = prev.units[u.key]
                if old.parent != u.parent and old.parent not in new.line(u.key) and u.parent not in prev.line(u.key):
                    self.misses["moved"].append(u.label)
                continue
            self.new(local(code, u.key), self.added)              # 신설 이벤트가 없는 새 ID 는 본문이 제1항으로 바뀐 것이다 — 신설이라고 적지 않는다
            f.unit(local(code, u.key), u.kind, code, local(code, u.parent) if u.parent else None, u.label + (NEW_MARK if u.key in born else ""), layer="CHG")
        for t in new.terms.values():
            if t.key not in prev.terms and t.unit in new.units:
                self.new(local(code, t.key), self.added)
                f.term(local(code, t.key), t.label, local(code, t.unit), layer="CHG")
        for q in self.requirements(new):
            if q.key not in prev.reqs:
                self.new(local(code, q.key), self.added)
                self.requirement(code, q, "CHG")

    def new_relations(self, prev: Version, new: Version) -> None:
        born = {e.unit for e in new.revision.events if e.change_type == "Added"}
        for u in new.units.values():
            if u.key not in prev.units:
                source = prev.units.get(u.parent) if u.key not in born and u.parent else None      # 본문이 제1항으로 바뀌었다 — 그 조가 이미 걸고 있던 관계는 새것이 아니다
                refs = [r for r in u.refs if source is None or r not in source.refs]
            else:                                                 # 있던 조문은 새로 적힌 적용 범위만(관계는 변경 이벤트가 적는다)
                refs = [r for r in u.refs if r.rel == "appliesTo" and r not in prev.units[u.key].refs]
            for r in refs:
                self.relate(new, u.key, r, changed=True)
        for now, was in ((new.terms, prev.terms), (new.reqs, prev.reqs)):
            for k, x in now.items():
                if k not in was:
                    for r in x.refs:
                        self.relate(new, k, r, changed=True)

    def events(self, prev: Version, new: Version) -> None:
        f, code, rev = self.f, new.code, new.revision
        for e in rev.events:
            target = local(code, e.unit)
            if not self.known(target):
                self.misses["event"].append(f"{rev.key} {e.key}")
                continue
            refers = tuple(dict.fromkeys(local(y) for y in e.refers))
            req, term = (local(code, k) if k else None for k in (e.req, e.term))
            lost = [x for x in (req, term, *refers) if x and not self.known(x)]
            if lost:
                self.misses["event"].append(f"{rev.key} {e.key}({', '.join(lost)})")
                refers = tuple(y for y in refers if self.known(y))
            whom = e.effective_for if e.effective_for in self.snap.cfg.get("scope", {}) else None
            if e.effective_for and not whom:
                self.misses["dict"].append(f"{rev.key} {e.key} 의 {e.effective_for}")
            f.change(local(rev.key, e.key), target, e.change_type, local(rev.key), e.aspects, requirement=req if req and self.known(req) else None,
                     term=term if term and self.known(term) else None, old_value=plain_number(e.old_value), new_value=plain_number(e.new_value),
                     old_label=e.old_label, new_label=e.new_label, effective=self.day(e.effective, f"{rev.key} {e.key}"), effective_for=whom, refers=refers)
            now, was = new.units.get(e.new or ""), prev.units.get(e.old or "")
            had = {(r.rel, self.name(r)) for r in was.refs} if was is not None else set()
            for r in now.refs if now is not None else ():         # 새로 적은 관계의 이름 — 대상은 이벤트가 알고, 이름은 새 글의 인용이 안다
                if r.rel in CLAUSE_RELS and self.name(r) in refers and (r.rel, self.name(r)) not in had:
                    f.rel(target, r.rel, self.name(r), layer="CHG")

    def day(self, text: str | None, where: str) -> str | None:
        if text and not _DATE.match(text):
            self.misses["date"].append(f"{where} 「{text}」")
            return None
        return text or None


def to_facts(snap: Snapshot, base: dict[str, str] | None = None, upto: dict[str, str] | None = None) -> Mapped:
    """스냅숏 → 층별 트리플. 어느 버전을 기준으로 할지는 `choose_versions` 가 정한다(준 것이 있으면 그것)."""
    if not snap.series:
        raise MappingError("문서 세트에 문서가 없습니다")
    try:
        return _Mapper(snap, *choose_versions(snap, base, upto)).run()
    except ValueError as e:                                       # `Facts` 가 거부한 값(모르는 종류 · 관계 · 단위) — 테이블에 어휘에 없는 값이 있다
        raise MappingError(f"어휘에 없는 값이 있어 그래프로 바꾸지 못했습니다: {e}") from e


# ── 정답과 비교 ──────────────────────────────────────────────────────────────
GROUPS = {"구조": ("STR",), "관계": ("REL", "LLM"), "속성": ("ATT",), "변경": ("CHG",)}


@dataclass
class Row:
    """한 묶음의 층(GROUPS)에서 관계 하나를 비교한 것."""
    group: str
    rel: str
    truth: int                          # 정답에 있는 것
    found: int                          # 그 가운데 있는 것
    extra: int                          # 내부 문서에서 정답보다 더 나온 것(외부 문서의 정답은 시나리오에 닿는 조문까지만 있다 — 세지 않는다)
    missed: list[tuple[str, str, str]] = field(default_factory=list)
    more: list[tuple[str, str, str]] = field(default_factory=list)


def _named(f: Facts) -> dict[str, list[tuple[str, str, str]]]:
    """층 → 짧은 이름의 트리플."""
    def s(x: str) -> str:
        return O.short(x[1:-1], f.ns) if x.startswith("<") else x

    return {k: [(s(a), s(b), s(c)) for a, b, c in rows] for k, rows in f.layers().items()}


def _anchors(layers: dict[str, list[tuple[str, str, str]]]) -> dict[str, tuple]:
    """지은 이름(용어 · 요건 · 개정 · 변경 이벤트) → 이름에 기대지 않는 표식. 정답의 이름은 사람이 지은 것이라 이름으로는 맞출 수 없다."""
    of: dict[str, dict[str, str]] = defaultdict(dict)
    for rows in layers.values():
        for a, p, c in rows:
            of[a].setdefault(p, c)
    out: dict[str, tuple] = {}
    count: Counter = Counter()

    def put(node: str, mark: tuple) -> None:
        count[mark] += 1
        out[node] = (*mark, count[mark])

    for node, p in sorted(of.items()):
        kind = p.get("rdf:type")
        if kind == ":Term":
            put(node, ("term", p.get(":definedBy"), p.get("rdfs:label")))
        elif kind == ":Requirement":
            put(node, ("req", p.get(":statedIn"), p.get(":paramKind"), p.get(":paramUnit"), p.get(":paramValue")))
        elif kind == ":Revision":
            put(node, ("rev", p.get(":revisionOf")))
    for node, p in sorted(of.items()):
        if p.get("rdf:type") == ":Change":
            put(node, ("change", p.get(":changes"), p.get(":changeType"), out.get(p.get(":inRevision", ""))))
    return out


def compare(truth: Facts, mine: Facts) -> list[Row]:
    """정답 그래프와 비교한다. 문서 · 조문 · 사전의 이름은 두 쪽이 같고, 나머지는 표식(`_anchors`)으로 맞춘다."""
    t, m = _named(truth), _named(mine)
    by = {mark: node for node, mark in _anchors(m).items()}
    same = {node: by.get(mark, f"정답:{node}") for node, mark in _anchors(t).items()}
    kind = {a: c for a, p, c in m["STR"] if p == "rdf:type"}
    doc_of = {a: c for lay in ("STR", "CHG") for a, p, c in m[lay] if p == ":inDocument"}
    doc_of |= {a: doc_of.get(c, "") for lay in ("REL", "LLM", "CHG") for a, p, c in m[lay] if p in (":definedBy", ":statedIn")}

    def internal(a: str) -> bool:
        return kind.get(doc_of.get(a, a), "").startswith(":Internal")

    out = []
    for group, layers in GROUPS.items():
        want = {(same.get(a, a), p, same.get(c, c)) for lay in layers for a, p, c in t[lay]}
        have = {x for lay in layers for x in m[lay]}
        for rel in sorted({p for _, p, _ in want | have}):
            w, h = {x for x in want if x[1] == rel}, {x for x in have if x[1] == rel}
            more = sorted(x for x in h - w if internal(x[0]))
            out.append(Row(group, rel, len(w), len(w & h), len(more), sorted(w - h), more))
    return out


def report(rows: list[Row]) -> str:
    """비교한 것의 표(글)."""
    out = ["층      관계                        정답   찾음  재현   | 내부 문서에서 더 나온 것"]
    for r in rows:
        rate = f"{r.found / r.truth:5.3f}" if r.truth else "  -  "
        out.append(f"{r.group}    {r.rel:<26} {r.truth:5d} {r.found:6d}  {rate}  | {r.extra:5d}")
    return "\n".join(out)
