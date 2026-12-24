"""⑦ 라이브 데모 › 문서 변경 영향도 분석 — 온톨로지의 어휘(정본). 설계 `docs/design/10` 4절.

여기에 있는 것은 **종류 · 관계 · 추론 규칙의 정의**뿐이다(문서의 내용은 없다). DB · LLM 을 쓰지 않는다.
  · `tbox()` — 온톨로지 그래프에 넣는 트리플: 종류의 계층, 관계의 계층, 속성 사슬, 전이 · 대칭 · 역, 한글 이름표, 어휘의 판.
    어휘의 정본은 이 코드 하나이고, 그래프는 묶음마다 한 벌 만든다(`DI_<묶음>_ONTO`) — 한 묶음의 일이 다른 묶음의 추론을 낡게 하지 않는다.
  · 추론은 **숨은 한 단계 관계만** 만든다(하위 관계 올림 · 속성 사슬). 조문끼리 기대는 관계는 전이로 두지 않는다 — 끝나지 않았다(설계 3.2).
    여러 단계는 질의의 경로 `(:directlyDependsOn|^:partOf)+` 가 따라간다(`app/di_queries.py`).
  · 전이는 끝이 정해진 것에만 둔다: 용어 · 범위 · 주제의 작은 계층과, 부분-전체의 닫힘 `within`(조 > 항 > 호 > 목 — 깊이가 네댓 단인 나무).
  · 관계는 단위 전체의 것이다 — 윗단위가 **스스로** 기대는 것에는 그 아래 호 · 목도 기댄다. 추론이 `within` 과 스스로 맺은 관계를 이어
    `inherits…` 한 단계 관계로 만들어 둔다(되먹임 없이 한 번에 — 물려받은 것을 다시 물려주는 사슬은 규모에서 추론이 곱절로 길어졌다, 설계 3.4).
  · 사슬의 RDF 목록과 제한의 노드는 빈 노드가 아니라 이름 있는 노드로 쓴다 — 추론의 근거(PROOF)에 값 번호로 찍혀 다시 읽을 수 있어야 한다.
  · 승인 주체(문서 종류 → 이사회 · 대표이사 · 부서장)는 회사마다 달라 어휘가 아니라 묶음의 관계 그래프에 넣는다(`approval_axioms`).
관계마다의 `layer` 는 **기본으로 적는 층**이다 — 실제로는 사실마다 그 사실을 얻은 방법으로 정한다(규칙이 뽑으면 REL, LLM 이 뽑으면 LLM).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

VOCAB_IRI = "https://db26ai.example/norm"          # 어휘 자신 — 판(owl:versionInfo)을 여기에 붙인다
VOCAB_NS = "https://db26ai.example/norm#"          # 어휘 — 접두어 `:`
DATA_NS_BASE = "https://db26ai.example/norm/"      # 자료 — 뒤에 `<문서 묶음>/` 이 붙는다, 접두어 `d:`
RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
XSD_NS = "http://www.w3.org/2001/XMLSchema#"

Triple = tuple[str, str, str]          # 값은 이미 적는 모양이다: `<IRI>` · `"글"@ko` · `"7"^^<…decimal>`

LAYERS = ("STR", "REL", "LLM", "ATT", "CHG")       # 묶음마다의 그래프(구조 · 규칙이 뽑은 관계 · LLM 이 뽑은 관계 · 속성 · 변경)
INFER_LAYERS = ("STR", "REL", "LLM")               # 온톨로지와 함께 추론에 들어가는 층. ATT · CHG 는 추론 밖(설계 3.3 의 4)
LAYER_LABELS = {"ONTO": "온톨로지", "STR": "구조", "REL": "관계(규칙 추출)", "LLM": "관계(LLM 추출)", "ATT": "속성", "CHG": "변경 이벤트", "INF": "추론"}


# ── 값을 적는 모양 ───────────────────────────────────────────────────────────
def v(name: str) -> str:
    """어휘의 이름 → `<IRI>`."""
    return f"<{VOCAB_NS}{name}>"


def data_ns(space_key: str) -> str:
    return f"{DATA_NS_BASE}{space_key}/"


def ko(text: str) -> str:
    """한글 글(이름표용). 큰따옴표 · 역슬래시 · 줄바꿈은 바꿔 적는다 — 글 안의 이스케이프를 DB 가 어떻게 읽는지에 기대지 않는다.

    조문의 글은 RDF 에 두지 않는다(테이블이 정본) — 여기로 오는 것은 이름표처럼 짧은 글이다.
    """
    t = str(text).replace("\\", "/").replace('"', "'").replace("\n", " ").replace("\r", " ")
    return f'"{t}"@ko'


def num(n: int | float) -> str:
    return f'"{n}"^^<{XSD_NS}decimal>'


def date(d: str) -> str:
    """`YYYY-MM-DD`."""
    return f'"{d}"^^<{XSD_NS}date>'


_TYPE, _SUB, _SPO, _LABEL = f"<{RDF_NS}type>", f"<{RDFS_NS}subClassOf>", f"<{RDFS_NS}subPropertyOf>", f"<{RDFS_NS}label>"
TYPE, LABEL = _TYPE, _LABEL


# ── 종류 ─────────────────────────────────────────────────────────────────────
NORM_CLASSES: tuple[tuple[str, str, str], ...] = (          # (이름, 윗종류, 한글)
    ("ExternalNorm", "Norm", "외부 규정"), ("InternalNorm", "Norm", "내규"),
    ("Act", "ExternalNorm", "법률"), ("EnforcementDecree", "ExternalNorm", "시행령"), ("SupervisoryRegulation", "ExternalNorm", "감독규정"),
    ("SROStandard", "ExternalNorm", "협회 규정"), ("SROGuideline", "ExternalNorm", "협회 가이드라인"),
    ("InternalRegulation", "InternalNorm", "규정"), ("InternalGuideline", "InternalNorm", "지침"),
    ("InternalManual", "InternalNorm", "매뉴얼"), ("InternalForm", "InternalNorm", "서식"),
)
PROVISION_CLASSES: tuple[tuple[str, str], ...] = (
    ("Article", "조"), ("Paragraph", "항"), ("Item", "호"), ("SubItem", "목"), ("SubSubItem", "세목"), ("Addendum", "부칙"), ("Annex", "별표"),
)
OTHER_CLASSES: tuple[tuple[str, str], ...] = (
    ("Norm", "규정 문서"), ("Provision", "조항"), ("Term", "용어"), ("Requirement", "요건"), ("Scope", "적용 범위"), ("Role", "역할"),
    ("OrgUnit", "부서"), ("Topic", "주제"), ("Company", "회사"), ("Change", "변경 이벤트"), ("Revision", "개정"),
)
NORM_KINDS = tuple(n for n, _, _ in NORM_CLASSES if n not in ("ExternalNorm", "InternalNorm"))
PROVISION_KINDS = tuple(n for n, _ in PROVISION_CLASSES)


# ── 관계 ─────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Prop:
    name: str
    label: str
    layer: str                  # 기본으로 적는 층. INF = 적지 않는다(추론이 만든다)
    parent: str | None = None   # rdfs:subPropertyOf
    note: str = ""


PROPS: tuple[Prop, ...] = (
    # note 는 화면(문서 › 온톨로지 모델)의 정의 칸에 그대로 나간다
    # 구조 — 적는 것은 이 둘뿐이다(설계 4.3)
    Prop("partOf", "상위 조항", "STR", "within", "바로 위 조항. 항 → 조, 호 → 항 또는 조, 목 → 호"),
    Prop("within", "상위 조항(전체)", "INF", note="partOf의 추이적 폐쇄"),
    Prop("inDocument", "소속 문서", "STR", note="조항 → 문서"),
    # 기대는 관계 — X 가 Y 에 기댄다 = Y 가 바뀌면 X 를 봐야 한다(설계 4.4)
    Prop("directlyDependsOn", "직접 의존", "INF", note="조항 간 의존 관계의 최상위 프로퍼티"),
    Prop("contentDependsOn", "내용 의존", "INF", "directlyDependsOn", "근거, 위임, 이행, 준용, 예외, 서식 관계의 상위 프로퍼티"),
    Prop("ownContentDependsOn", "자체 내용 의존", "INF", "contentDependsOn", "조항에 직접 기재된 내용 의존. 하위 조항에 상속되는 대상"),
    Prop("basedOn", "근거", "REL", "ownContentDependsOn", "「○○법 제n조에 따라」"),
    Prop("delegatedBy", "위임", "REL", "ownContentDependsOn", "「제n조에서 위임한 사항」"),
    Prop("implements", "이행", "LLM", "ownContentDependsOn", "인용 없이 상위 조항의 의무를 이행하는 관계"),
    Prop("fulfills", "요건 이행", "INF", "ownContentDependsOn", "요건 간 이행 관계에서 추론"),
    Prop("appliesMutatis", "준용", "REL", "ownContentDependsOn", "「제n조를 준용한다」"),
    Prop("exceptionTo", "예외", "REL", "ownContentDependsOn", "「제n조에도 불구하고」"),
    Prop("formFor", "서식", "REL", "ownContentDependsOn", "서식 → 근거 조항"),
    Prop("inheritsContent", "내용 의존 상속", "INF", "contentDependsOn", "상위 조항의 내용 의존을 하위 조항에 상속"),
    Prop("definitionDependsOn", "정의 의존", "INF", "directlyDependsOn", "용어 정의에 대한 의존의 상위 프로퍼티"),
    Prop("dependsOnDefinition", "용어 정의 참조", "INF", "definitionDependsOn", "사용하는 용어의 정의 조항에 대한 의존"),
    Prop("inheritsDefinition", "정의 의존 상속", "INF", "definitionDependsOn", "상위 조항의 정의 의존을 하위 조항에 상속"),
    Prop("citeDependsOn", "인용 의존", "INF", "directlyDependsOn", "인용에 의한 의존의 상위 프로퍼티"),
    Prop("cites", "인용", "REL", "citeDependsOn", "근거, 위임, 준용, 예외에 해당하지 않는 인용"),
    Prop("inheritsCite", "인용 상속", "INF", "citeDependsOn", "상위 조항의 인용을 하위 조항에 상속"),
    Prop("citesDocument", "문서 인용", "REL", note="조항 번호 없는 문서 인용. 의존 관계에서 제외"),
    # 용어(설계 4.5)
    Prop("definedBy", "정의 조항", "REL", note="용어 → 정의한 조항"),
    Prop("usesTerm", "용어 사용", "REL", note="조항 → 본문에 사용된 용어"),
    Prop("termDependsOn", "용어 의존", "INF", note="용어 간 의존. 추이적"),
    Prop("adoptsTerm", "용어 대응", "REL", "termDependsOn", "내규 용어 → 대응하는 외부 규정 용어"),
    Prop("definedUsing", "정의에 사용한 용어", "REL", "termDependsOn", "용어 → 그 정의에 사용된 용어"),
    # 요건(설계 4.6)
    Prop("statedIn", "명시 조항", "REL", note="요건 → 명시된 조항"),
    Prop("states", "명시 요건", "INF", note="statedIn의 역관계"),
    Prop("implementsRequirement", "이행 대상 요건", "LLM", note="내규 요건 → 외부 규정 요건, 하위 내규 요건 → 상위 내규 요건"),
    Prop("defersTo", "외부 기준 적용", "LLM", "implementsRequirement", "「관련 법령에서 정한 기간 이상」"),
    Prop("paramKind", "요건 유형", "REL", note="기한, 주기, 보존 기간, 한도 등"),
    Prop("direction", "비교 방향", "REL", note="이하, 이상, 일치"),
    Prop("paramUnit", "단위", "REL", note="영업일, 일, 개월, 년, 연 n회 등"),
    Prop("paramValue", "기준 수치", "ATT", note="요건의 수치"),
    # 적용 범위(설계 4.7)
    Prop("withinScope", "상위 범위(전체)", "INF", note="broaderScope의 추이적 폐쇄"),
    Prop("broaderScope", "상위 범위", "REL", "withinScope", "좁은 범위 → 넓은 범위"),
    Prop("hasNarrower", "하위 범위", "INF", note="broaderScope의 역관계"),
    Prop("disjointScope", "상호 배타 범위", "REL", note="대칭 관계. 하위 범위에 상속"),
    Prop("appliesTo", "적용 범위", "REL", note="조항 또는 문서에 명시된 적용 범위"),      # 따르는 범위(가까운 것이 이긴다)는 추론하지 않고 app/di_scope.py 가 정한다
    Prop("coversScope", "영위 범위", "INF", note="회사 → 영위하는 업무와 그 하위 범위"),
    Prop("holdsLicense", "영위 업무", "REL", "coversScope", "회사 → 영위하는 업무"),
    Prop("underScope", "영위 업무의 상위 범위", "INF", note="회사 → 영위하는 업무를 포함하는 범위"),
    # 조직(설계 4.8)
    Prop("responsibleRole", "책임 역할", "REL", note="조항 → 역할"),
    Prop("memberOf", "소속 부서", "REL", note="역할 → 부서"),
    Prop("responsibleUnit", "책임 부서", "INF", note="책임 역할과 소속 부서에서 추론"),
    Prop("ownedBy", "소관", "REL", note="문서 → 부서"),
    Prop("ownerUnit", "소관 부서", "INF", note="조항 → 부서. 문서의 소관에서 추론"),
    Prop("approvalBody", "승인권자", "INF", note="문서 종류별 제약(owl:hasValue)에서 추론"),
    # 주제(설계 4.9) — 영향을 만들지 않는다
    Prop("withinTopic", "상위 주제(전체)", "INF", note="broaderTopic의 추이적 폐쇄"),
    Prop("broaderTopic", "상위 주제", "REL", "withinTopic", "하위 주제 → 상위 주제"),
    Prop("hasTopic", "주제", "LLM", note="조항 → 주제. 영향 범위 산출에는 미사용"),
    # 변경 사건(설계 4.10) — 추론 밖
    Prop("changes", "변경 조항", "CHG", note="변경 이벤트 → 변경된 조항"), Prop("changeType", "변경 유형", "CHG", note="신설, 개정, 삭제, 번호 변경"),
    Prop("aspect", "변경 내용", "CHG", note="기준 수치, 용어 정의, 의무 신설, 적용 범위 등"),
    Prop("inRevision", "소속 개정", "CHG", note="변경 이벤트 → 개정"), Prop("revisionOf", "개정 대상 문서", "CHG", note="개정 → 문서"),
    Prop("effectiveDate", "시행일", "CHG", note="개정 또는 변경 이벤트의 시행일"), Prop("effectiveFor", "시행 대상", "CHG", note="시행일을 별도로 정한 적용 범위"),
    Prop("affectsRequirement", "변경된 요건", "CHG", note="변경 이벤트 → 요건"), Prop("affectsTerm", "변경된 용어", "CHG", note="변경 이벤트 → 용어"),
    # 그 변경이 새로 적은 관계의 대상 — 신설 단위가 적은 것과, 있던 단위에 개정으로 새로 적힌 것. 관계의 이름은 그 단위의 변경 층 사실에 있다
    Prop("newlyRefersTo", "신규 참조 조항", "CHG", note="변경 이벤트 → 개정으로 새로 참조하는 조항"),
    Prop("oldValue", "개정 전 수치", "CHG"), Prop("newValue", "개정 후 수치", "CHG"), Prop("oldLabel", "개정 전 번호", "CHG"), Prop("newLabel", "개정 후 번호", "CHG"),
    # 속성
    Prop("inChapter", "장, 절", "ATT"), Prop("number", "번호", "ATT"),
)
PROP = {p.name: p for p in PROPS}

# 전이는 끝이 정해진 것에만 — 부분-전체의 닫힘(깊이가 네댓 단인 나무)과 작은 계층(용어 · 범위 · 주제는 수백 개). 조문끼리 기대는 관계에는 두지 않는다
TRANSITIVE = ("within", "termDependsOn", "withinScope", "withinTopic")
SYMMETRIC = ("disjointScope",)
INVERSE = (("states", "statedIn"), ("hasNarrower", "broaderScope"))
# 속성 사슬 — (만들어지는 관계, 걸음들, 목록 노드의 꼬리표). OWL2RL 에서만 된다(OWLPRIME 은 사슬을 추론하지 않는다)
CHAINS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("usesTerm", ("usesTerm", "termDependsOn"), "ut"),                      # 내부 용어를 쓰는 조문은 그 용어가 따르는 용어도 쓴다
    ("dependsOnDefinition", ("usesTerm", "definedBy"), "dd"),               # 용어를 쓰는 조문은 정의한 조문에 기댄다
    ("fulfills", ("states", "implementsRequirement", "statedIn"), "ff"),    # 요건끼리 이으면 조문끼리의 「기댄다」 가 생긴다
    # 관계는 단위 전체의 것이다 — 윗단위가 스스로 기대는 것에는 그 아래 호 · 목도 함께 기댄다(본문과 함께 읽히므로). 묶음마다 따로 물려받아 등급을 지킨다.
    # 재료는 윗단위 전부(within)와 **스스로 맺은** 관계다 — 물려받은 것을 다시 재료로 쓰지 않아 한 번에 끝난다
    ("inheritsContent", ("within", "ownContentDependsOn"), "ic"),
    ("inheritsDefinition", ("within", "dependsOnDefinition"), "id"),
    ("inheritsCite", ("within", "cites"), "ix"),
    ("disjointScope", ("disjointScope", "hasNarrower"), "ds"),              # 서로소는 아래로 퍼진다
    ("coversScope", ("coversScope", "hasNarrower"), "cv"),                  # 영위하는 업무의 아래 범위도 덮는다
    ("underScope", ("holdsLicense", "withinScope"), "us"),                  # 영위하는 업무의 윗범위
    ("responsibleUnit", ("responsibleRole", "memberOf"), "ru"),
    ("ownerUnit", ("inDocument", "ownedBy"), "ou"),
)

# 가장 잔 이름의 「기대는」 관계 — 단위가 스스로 기대는 것 아홉(LEAF_RELS)과 윗단위에서 물려받은 것 셋(INHERITED_RELS).
# 한 단계 관계를 읽을 때 이 열두 이름으로 읽는다(경로 풀기, 설계 5.4)
CONTENT_RELS = ("basedOn", "delegatedBy", "implements", "fulfills", "appliesMutatis", "exceptionTo", "formFor")
LEAF_RELS = (*CONTENT_RELS, "dependsOnDefinition", "cites")
INHERITED_RELS = ("inheritsContent", "inheritsDefinition", "inheritsCite")
EDGE_RELS = (*LEAF_RELS, *INHERITED_RELS)
GRADE_CONTENT_RELS = (*CONTENT_RELS, "inheritsContent", "dependsOnDefinition", "inheritsDefinition")      # 등급 「반영」 을 주는 관계(내용 · 정의)
CITED_RELS = ("basedOn", "delegatedBy", "appliesMutatis", "exceptionTo", "formFor", "cites")    # 글에 번호가 적히는 관계 — 번호 이동이 닿는다
INFERRED_LEAF_RELS = ("fulfills", "dependsOnDefinition")

# ── 값의 목록 ────────────────────────────────────────────────────────────────
ENUMS: dict[str, tuple[tuple[str, str], ...]] = {
    "changeType": (("Added", "신설"), ("Amended", "개정"), ("Repealed", "삭제"), ("Renumbered", "번호 변경")),
    "aspect": (("TermChanged", "용어 정의"), ("TermRenamed", "용어 명칭"), ("TermAdded", "용어 신설"), ("ValueChanged", "기준 수치"),
               ("ScopeChanged", "적용 범위"), ("DutyAdded", "의무 신설"), ("DutyStrengthened", "의무 강화"), ("ExceptionRemoved", "예외 삭제"),
               ("RoleChanged", "의무 주체"), ("WordingOnly", "자구 수정")),
    "paramKind": (("Deadline", "기한"), ("LeadTime", "사전 기한"), ("Frequency", "주기"), ("Retention", "보존 기간"), ("Limit", "한도"),
                  ("Threshold", "기준 금액"), ("Tenure", "임기"), ("Quorum", "정족수"), ("Duty", "의무")),
    "direction": (("AtMost", "이하"), ("AtLeast", "이상"), ("Exactly", "일치")),
    "paramUnit": (("BusinessDay", "영업일"), ("Day", "일"), ("Month", "개월"), ("Year", "년"), ("PerYear", "연 n회"), ("PerQuarter", "분기 n회"),
                  ("Percent", "퍼센트"), ("KRW", "원"), ("Count", "건")),
    "approvalBody": (("BoardOfDirectors", "이사회"), ("ChiefExecutive", "대표이사"), ("DepartmentHead", "부서장")),
}
# 변경의 유형과 성격이 퍼지는 방식을 정한다(설계 4.10) — 한 칸만 보는 것들
ONE_STEP_CHANGE_TYPES = ("Renumbered",)
ONE_STEP_ASPECTS = ("WordingOnly",)


# ── 온톨로지 그래프의 트리플 ─────────────────────────────────────────────────
def _chain(prop: str, steps: tuple[str, ...], tag: str) -> list[Triple]:
    out = [(v(prop), f"<{OWL_NS}propertyChainAxiom>", v(f"_L{tag}0"))]
    for k, step in enumerate(steps):
        out.append((v(f"_L{tag}{k}"), f"<{RDF_NS}first>", v(step)))
        out.append((v(f"_L{tag}{k}"), f"<{RDF_NS}rest>", v(f"_L{tag}{k + 1}") if k + 1 < len(steps) else f"<{RDF_NS}nil>"))
    return out


def tbox() -> list[Triple]:
    """온톨로지 그래프에 넣는 트리플(차례가 정해져 있고 겹치는 줄이 없다). 끝 줄은 어휘의 판이다."""
    t = _axioms()
    return [*t, (f"<{VOCAB_IRI}>", f"<{OWL_NS}versionInfo>", f'"{_version(t)}"')]


def tbox_version() -> str:
    """어휘의 판 — 트리플 전체의 해시 앞 12자. 그래프에 같이 넣어 두고, 묶음의 온톨로지가 코드의 어휘와 같은지 본다."""
    return _version(_axioms())


def _version(triples: list[Triple]) -> str:
    return hashlib.sha1("\n".join(" ".join(t) for t in sorted(triples)).encode("utf-8")).hexdigest()[:12]


def _axioms() -> list[Triple]:
    t: list[Triple] = []
    for name, parent, _ in NORM_CLASSES:
        t.append((v(name), _SUB, v(parent)))
    for name, _ in PROVISION_CLASSES:
        t.append((v(name), _SUB, v("Provision")))
    for p in PROPS:
        if p.parent:
            t.append((v(p.name), _SPO, v(p.parent)))
    for name in TRANSITIVE:
        t.append((v(name), _TYPE, f"<{OWL_NS}TransitiveProperty>"))
    for name in SYMMETRIC:
        t.append((v(name), _TYPE, f"<{OWL_NS}SymmetricProperty>"))
    for a, b in INVERSE:
        t.append((v(a), f"<{OWL_NS}inverseOf>", v(b)))
    for prop, steps, tag in CHAINS:
        t.extend(_chain(prop, steps, tag))
    for name, _, label in NORM_CLASSES:
        t.append((v(name), _LABEL, ko(label)))
    for name, label in (*PROVISION_CLASSES, *OTHER_CLASSES):
        t.append((v(name), _LABEL, ko(label)))
    for p in PROPS:
        t.append((v(p.name), _LABEL, ko(p.label)))
    for values in ENUMS.values():
        for name, label in values:
            t.append((v(name), _LABEL, ko(label)))
    return list(dict.fromkeys(t))


def approval_axioms(ns: str, mapping: dict[str, str]) -> list[Triple]:
    """문서 종류 → 승인 주체의 제한(`owl:hasValue`). 회사마다 달라 묶음의 관계 그래프에 넣는다(설계 4.8).

    mapping = {"InternalRegulation": "BoardOfDirectors", …}. 추론이 문서마다 `approvalBody` 를 만든다.
    """
    out: list[Triple] = []
    for cls, body in mapping.items():
        if cls not in NORM_KINDS:
            raise ValueError(f"모르는 문서 종류입니다: {cls}")
        if body not in {n for n, _ in ENUMS["approvalBody"]}:
            raise ValueError(f"모르는 승인 주체입니다: {body}")
        node = f"<{ns}_Rst{cls}>"
        out += [(v(cls), _SUB, node), (node, _TYPE, f"<{OWL_NS}Restriction>"),
                (node, f"<{OWL_NS}onProperty>", v("approvalBody")), (node, f"<{OWL_NS}hasValue>", v(body))]
    return out


# ── 질의와 화면에서 쓰는 이름 ────────────────────────────────────────────────
def prefixes(ns: str) -> str:
    """SPARQL 머리 — `:` 어휘, `d:` 그 묶음의 자료."""
    return (f"PREFIX : <{VOCAB_NS}>\nPREFIX d: <{ns}>\nPREFIX rdf: <{RDF_NS}>\nPREFIX rdfs: <{RDFS_NS}>\n"
            f"PREFIX owl: <{OWL_NS}>\nPREFIX xsd: <{XSD_NS}>\n")


def _prefixes(ns: str | None) -> list[tuple[str, str]]:
    """(머리, 이름 공간). 자료의 이름 공간이 어휘의 것으로 시작하지 않으므로 차례는 상관없다."""
    return [*([("d:", ns)] if ns else []), (":", VOCAB_NS), ("rdf:", RDF_NS), ("rdfs:", RDFS_NS), ("owl:", OWL_NS), ("xsd:", XSD_NS)]


def short(value: str | None, ns: str | None = None) -> str:
    """IRI 를 짧은 이름으로(`:basedOn`, `d:R01_a31`, `rdfs:label`). 모르는 이름 공간과 글은 그대로."""
    if not value:
        return ""
    for pre, full in _prefixes(ns):
        if value.startswith(full):
            return pre + value[len(full):]
    return value


def full(value: str, ns: str | None = None) -> str:
    """짧은 이름을 IRI 로 — `short` 의 반대. 머리가 없는 글은 그대로."""
    for pre, space in _prefixes(ns):
        if value.startswith(pre):
            return space + value[len(pre):]
    return value


def label_of(name: str) -> str:
    """어휘 이름의 한글(관계 · 종류 · 값). 없으면 이름 그대로."""
    if name in PROP:
        return PROP[name].label
    for n, _, lab in NORM_CLASSES:
        if n == name:
            return lab
    for n, lab in (*PROVISION_CLASSES, *OTHER_CLASSES):
        if n == name:
            return lab
    for values in ENUMS.values():
        for n, lab in values:
            if n == name:
                return lab
    return name
