"""문서 변경 영향도 분석 — 사실을 층별 트리플로 적는 도구(설계 `docs/design/10` 4.1). DB · LLM 을 쓰지 않는다.

한 문서 묶음의 사실은 다섯 층(그래프)으로 나뉜다 — 구조(STR) · 규칙이 뽑은 관계(REL) · LLM 이 뽑은 관계(LLM) · 속성(ATT) · 변경(CHG).
어느 층에 넣을지는 **사실마다, 그 사실을 얻은 방법으로** 정한다. `rel()` 은 관계의 기본 층(`di_onto.PROP[…].layer`)에 넣고, `layer=` 로 바꾼다.
축소판 표본(`di_sample`), 원고 도구(`di_manuscript`), 테이블에서 그래프를 만드는 매핑(`di_mapping`)이 같이 쓴다 — 같은 사실은 누가 적어도 같은 트리플이 된다.
"""
from __future__ import annotations

import re

from app import di_onto as O

_KEY = re.compile(r"^[A-Za-z][A-Za-z0-9_\-]*$")     # IRI 의 끝 이름 — 영문 · 숫자 · 밑줄 · 하이픈(「제2-44조」 → a2-44). 한글은 넣지 않는다


class Facts:
    """층별 트리플 모음. 같은 줄을 두 번 적어도 한 번만 남는다(차례는 처음 적은 대로)."""

    def __init__(self, space_key: str):
        self.space_key = space_key
        self.ns = O.data_ns(space_key)
        self._layers: dict[str, dict[O.Triple, None]] = {k: {} for k in O.LAYERS}

    # ── 낮은 층 ──
    def d(self, key: str) -> str:
        """자료의 이름 → `<IRI>`."""
        if not _KEY.match(key):
            raise ValueError(f"IRI 에 쓸 수 없는 이름입니다: {key!r}")
        return f"<{self.ns}{key}>"

    def add(self, layer: str, s: str, p: str, o: str) -> None:
        if layer not in self._layers:
            raise ValueError(f"모르는 층입니다: {layer}")
        self._layers[layer][(s, p, o)] = None

    def layers(self) -> dict[str, list[O.Triple]]:
        return {k: list(v) for k, v in self._layers.items()}

    def counts(self) -> dict[str, int]:
        return {k: len(v) for k, v in self._layers.items()}

    def drop_overlap(self, keep: str = "REL", drop: str = "LLM") -> int:
        """두 층에 함께 있는 사실을 `drop` 층에서 뺀다 → 뺀 수. 규칙이 추출한 것을 LLM 도 읽었으면 규칙 쪽에만 둔다(그래프 층이 겹친 것을 거부한다)."""
        both = [t for t in self._layers[drop] if t in self._layers[keep]]
        for t in both:
            del self._layers[drop][t]
        return len(both)

    # ── 문서 세트의 사전 ──
    def space(self, cfg: dict) -> None:
        """문서 세트의 설정(`space.toml` 의 모양 — company · scope · disjoint · org · role · topic · approval) → 범위 · 회사 · 조직 · 주제 · 승인."""
        for key, row in cfg.get("scope", {}).items():
            self.node(key, "Scope", row["label"])
        for key, row in cfg.get("scope", {}).items():
            if row.get("broader"):
                self.rel(key, "broaderScope", row["broader"])
        for a, b in cfg.get("disjoint", []):
            self.rel(a, "disjointScope", b)
        comp = cfg.get("company")
        if comp:
            self.node(comp.get("key", "Company"), "Company", comp.get("label"))
            for x in comp.get("licenses", []):
                self.rel(comp.get("key", "Company"), "holdsLicense", x)
        for key, row in cfg.get("org", {}).items():
            self.node(key, "OrgUnit", row["label"])
        for key, row in cfg.get("role", {}).items():
            self.node(key, "Role", row["label"])
            if row.get("member_of"):
                self.rel(key, "memberOf", row["member_of"])
        for key, row in cfg.get("topic", {}).items():
            self.node(key, "Topic", row["label"])
        for key, row in cfg.get("topic", {}).items():
            if row.get("broader"):
                self.rel(key, "broaderTopic", row["broader"])
        if cfg.get("approval"):
            self.approvals(dict(cfg["approval"]))

    # ── 문서와 조문 단위 ──
    def doc(self, key: str, kind: str, label: str, owner: str | None = None, scope: str | None = None) -> None:
        if kind not in O.NORM_KINDS:
            raise ValueError(f"모르는 문서 종류입니다: {kind}")
        self.add("STR", self.d(key), O.TYPE, O.v(kind))
        self.add("ATT", self.d(key), O.LABEL, O.ko(label))
        if owner:
            self.add("REL", self.d(key), O.v("ownedBy"), self.d(owner))
        if scope:
            self.add("REL", self.d(key), O.v("appliesTo"), self.d(scope))

    def unit(self, key: str, kind: str, doc: str, parent: str | None, label: str, layer: str = "STR") -> None:
        """조문 단위 하나. 개정으로 새로 생긴 단위는 layer="CHG" — 구조와 이름표가 모두 변경 층에 들어간다(추론을 다시 하지 않는다)."""
        if kind not in O.PROVISION_KINDS:
            raise ValueError(f"모르는 단위 종류입니다: {kind}")
        if layer not in ("STR", "CHG"):
            raise ValueError("단위는 구조(STR) 또는 변경(CHG) 층에 적는다")
        s = self.d(key)
        self.add(layer, s, O.TYPE, O.v(kind))
        self.add(layer, s, O.v("inDocument"), self.d(doc))
        if parent:
            self.add(layer, s, O.v("partOf"), self.d(parent))
        self.add("ATT" if layer == "STR" else "CHG", s, O.LABEL, O.ko(label))

    # ── 관계 ──
    def rel(self, s: str, prop: str, o: str, layer: str | None = None) -> None:
        """자료 → 자료의 관계. 층을 주지 않으면 그 관계의 기본 층."""
        p = O.PROP.get(prop)
        if p is None:
            raise ValueError(f"모르는 관계입니다: {prop}")
        lay = layer or p.layer
        if lay == "INF":
            raise ValueError(f"{prop} 은 추론이 만드는 관계다 — 적지 않는다")
        self.add(lay, self.d(s), O.v(prop), self.d(o))

    def term(self, key: str, label: str, defined_by: str, layer: str = "REL") -> None:
        self.add(layer, self.d(key), O.TYPE, O.v("Term"))
        self.add("ATT" if layer != "CHG" else "CHG", self.d(key), O.LABEL, O.ko(label))
        self.add(layer, self.d(key), O.v("definedBy"), self.d(defined_by))

    def req(self, key: str, stated_in: str, kind: str, direction: str | None = None, unit: str | None = None,
            value: int | float | None = None, label: str | None = None, layer: str = "REL") -> None:
        """요건 하나. 뼈대(어디에 적혔나 · 종류 · 방향 · 단위)는 관계 층에, 값과 이름표는 속성 층에. layer="CHG" 면 전부 변경 층에.

        LLM 이 찾은 요건(값이 없는 의무 등)은 layer="LLM" — 뼈대가 그 층에 들어간다."""
        if layer not in ("REL", "LLM", "CHG"):
            raise ValueError("요건은 관계(REL · LLM) 또는 변경(CHG) 층에 적는다")
        for name, allowed in ((kind, "paramKind"), (direction, "direction"), (unit, "paramUnit")):
            if name is not None and name not in {n for n, _ in O.ENUMS[allowed]}:
                raise ValueError(f"모르는 {allowed} 값입니다: {name}")
        s = self.d(key)
        self.add(layer, s, O.TYPE, O.v("Requirement"))
        self.add(layer, s, O.v("statedIn"), self.d(stated_in))
        self.add(layer, s, O.v("paramKind"), O.v(kind))
        if direction:
            self.add(layer, s, O.v("direction"), O.v(direction))
        if unit:
            self.add(layer, s, O.v("paramUnit"), O.v(unit))
        att = "CHG" if layer == "CHG" else "ATT"
        if value is not None:
            self.add(att, s, O.v("paramValue"), O.num(value))
        if label:
            self.add(att, s, O.LABEL, O.ko(label))

    def node(self, key: str, kind: str, label: str | None = None, layer: str = "REL") -> None:
        """범위 · 역할 · 부서 · 주제 · 회사 같은 그 밖의 노드."""
        if kind not in {n for n, _ in O.OTHER_CLASSES}:
            raise ValueError(f"모르는 종류입니다: {kind}")
        self.add(layer, self.d(key), O.TYPE, O.v(kind))
        if label:
            self.add("ATT", self.d(key), O.LABEL, O.ko(label))

    def approvals(self, mapping: dict[str, str]) -> None:
        for t in O.approval_axioms(self.ns, mapping):
            self.add("REL", *t)

    # ── 변경 이벤트 ──
    def revision(self, key: str, doc: str, effective: str | None = None, label: str | None = None) -> None:
        s = self.d(key)
        self.add("CHG", s, O.TYPE, O.v("Revision"))
        self.add("CHG", s, O.v("revisionOf"), self.d(doc))
        if effective:
            self.add("CHG", s, O.v("effectiveDate"), O.date(effective))
        if label:
            self.add("CHG", s, O.LABEL, O.ko(label))

    def change(self, key: str, target: str, change_type: str, revision: str, aspects: tuple[str, ...] = (), *,
               requirement: str | None = None, term: str | None = None, old_value: int | float | None = None,
               new_value: int | float | None = None, old_label: str | None = None, new_label: str | None = None,
               effective: str | None = None, effective_for: str | None = None, refers: tuple[str, ...] = ()) -> None:
        """변경 하나 = 글이 실제로 바뀐 단위 하나. 번호도 옮겨지고 글도 바뀌었으면 변경을 둘 만든다(설계 4.10).

        refers = 이 변경이 **새로 적은 관계**의 대상(단위) — 신설 단위가 적은 것, 있던 단위에 개정으로 새로 적힌 것. 관계 자체(`단위 관계 대상`)는
        변경 층에 따로 적는다(`rel(…, layer="CHG")`). 한 층에 개정이 여럿 들어가도 어느 변경이 적었는지가 여기 남는다.
        """
        if change_type not in {n for n, _ in O.ENUMS["changeType"]}:
            raise ValueError(f"모르는 변경 유형입니다: {change_type}")
        known = {n for n, _ in O.ENUMS["aspect"]}
        for a in aspects:
            if a not in known:
                raise ValueError(f"모르는 변경 성격입니다: {a}")
        s = self.d(key)
        self.add("CHG", s, O.TYPE, O.v("Change"))
        self.add("CHG", s, O.v("changes"), self.d(target))
        self.add("CHG", s, O.v("changeType"), O.v(change_type))
        self.add("CHG", s, O.v("inRevision"), self.d(revision))
        for a in aspects:
            self.add("CHG", s, O.v("aspect"), O.v(a))
        if requirement:
            self.add("CHG", s, O.v("affectsRequirement"), self.d(requirement))
        if term:
            self.add("CHG", s, O.v("affectsTerm"), self.d(term))
        if old_value is not None:
            self.add("CHG", s, O.v("oldValue"), O.num(old_value))
        if new_value is not None:
            self.add("CHG", s, O.v("newValue"), O.num(new_value))
        if old_label:
            self.add("CHG", s, O.v("oldLabel"), O.ko(old_label))
        if new_label:
            self.add("CHG", s, O.v("newLabel"), O.ko(new_label))
        if effective:
            self.add("CHG", s, O.v("effectiveDate"), O.date(effective))
        if effective_for:
            self.add("CHG", s, O.v("effectiveFor"), self.d(effective_for))
        for y in refers:
            self.add("CHG", s, O.v("newlyRefersTo"), self.d(y))
