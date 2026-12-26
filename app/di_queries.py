"""문서 변경 영향도 분석 — 답을 내는 질의(정본). 설계 `docs/design/10` 2절 · 5절 · 부록 A.

  · 질의는 묶음 이름으로 묻는다(여섯 그래프 + 추론). `layers` 가 있는 질의만 그 층의 그래프를 **추론 없이** 묻는다 —
    「글에 그 낱말이 적혀 있는가」 처럼 적힌 사실만 봐야 하는 것(추론은 내부 용어를 쓰는 조문도 외부 용어를 쓴다고 만든다).
  · 변수: `?c` 변경, `?t` 바뀐 단위, `?x` 내부 단위. `for_change()` 가 변경 하나로 좁힌다.
  · 여기 있는 것은 SPARQL 글뿐이다 — 실행은 `di_graph.select`, 이름 공간 선언은 그쪽이 붙인다(`:` 어휘 · `d:` 자료).
  · SQL 예약어는 변수 이름으로 못 쓴다(`?date` · `?insert` 에서 오류). `FILTER NOT EXISTS { … FILTER(…) }` 안에서 바깥 변수를 쓰지 않는다.
  · 술어를 변수로 두지 않는다(`VALUES ?p { … } ?x ?p ?u`) — 규모(트리플 2만 7천 건)에서 조인이 끝나지 않거나 느렸다(설계 3.4). 어느 관계인지
    몰라도 되면 갈래 `(:a|:b)`, 알아야 하면 관계마다 `UNION` 으로 나누고 `BIND` 로 이름을 붙인다(`_any` · `_each`).
  · **문서의 종류로 거르는 조건(「내부 문서의 단위」 · 「외부 문서에 적힌 요건」)은 `internal_units` 한 곳에서만 묻는다.** 다른 질의에는 붙이지 않는다 —
    닿은 것을 모두 받고, 내부 것만 · 외부 것만 남기기, 소관과 승인 주체로 묶기, 같은 외부 단위에 기대는 수 세기는 앱이 한다
    (`di_paths.internal_rows` · `external_rows` · `count_by_owner` · `shared_basis`). 조건 둘을 이은 조인(`?x :inDocument ?d . ?d rdf:type …`)을
    옵티마이저는 한 줄로 어림한다. 그것을 먼저 풀고 경로를 줄마다 다시 푸는 계획이 고르면 규모(트리플 2만 7천 건)에서 같은 질의가 20ms 와 10초를 오갔고,
    그런 조인이 둘 든 집계 질의는 카티션 조인이 되어 2분 제한에 걸렸다(설계 3.4). 조문 사이의 경로(`+` · `*`)가 든 질의에는 다른 속성 조인도 붙이지 않는다.
  · 조인 차례를 힌트로 고정하지 않는다 — `HINT0={…}` 를 주면 경로의 깊이 옵션이 꺼져 열 걸음에서 **말없이 잘린다**(같은 절).
  · **조문 사이의 경로가 든 질의(`path` 가 적힌 것 — 그리고 `impact_of` · `below_of`)는 깊이를 재서 묻는다.** 한도 없이 물으면 틀리지는 않지만
    서로 인용이 촘촘한 묶음(단위 1,300개)에서 영향 질의 하나가 21초였고, 그래프에서 잰 깊이를 주면 같은 답이 0.1초에 나왔다. 깊이는
    `di_paths.path_depth` 가 한 단계 관계에서 잰다 — `path="all"` 은 관계 전부로, `"content"` 는 내용 · 정의 관계만으로(관계를 줄이면 가장 짧은
    길이 더 길어질 수 있어 따로 잰다). 재지 못했으면 깊이를 주지 않는다(한도 없음). 요건 · 용어 · 부분-전체만의 경로는 그래프가 작아 그대로 묻는다.
6번(소관과 승인)의 집계, 8번의 「같은 외부 단위에 기대는 수」, 9번(고치는 순서)은 질의가 아니다 — 풀어낸 경로와 한 단계 관계, `owners` · `approvals` 로
앱이 만든다(`di_paths`). 4번의 둘 자리 후보도 질의가 아니다 — 「주제가 같은 단위」 는 `topics` 와 부분-전체로(`di_paths.same_topic`), 「같은 조의 다른
부분에 기대던 단위」 는 한 단계 관계(`leaf_edges`)와 부분-전체로(`di_paths.same_article`) 앱이 맞춘다. 한 문장으로 물었을 때 앞의 것(경로에 주제 조인
둘)은 같은 문장이 실행마다 0.04초와 3.4초를 오갔고, 뒤의 것(부분-전체의 경로 둘에 관계 아홉 갈래)은 실제 구조의 묶음(단위 1,300개)에서 0.3초 아래와
17초를 오갔다(깊이 4 를 주자 세 번 실행이 10분 안에 끝나지 않아 멈췄다). 앱이 맞춘 답은 질의의 답과 같다(표본 7줄, 그 묶음 56줄).
조문 사이의 경로 질의는 **서로 인용하는 고리 위의 단위에는 그 단위 자신도** 돌려준다(「기대는」 걸음과 「내려가는」 걸음만으로 제 자신에게 돌아온다) —
바뀐 조문 자신이지 영향 받는 조문이 아니다. 앱이 뺀다(`di_paths.without_self`, `impact_of` 의 답에서는 표적을). 「개정으로 새로 적힌 관계」(신설 단위가 적은 것과,
있던 단위에 개정으로 새로 적힌 것)는 `added_basis` 가 **변경 층에만** 물어 준다 — 그 관계는 추론 밖이라 `directlyDependsOn` 으로 올라가지 않고
(잎 관계로 묻는다), 어느 변경이 적었는지는 변경 이벤트의 `newlyRefersTo` 가 가리킨다(단위에 붙은 사실만으로는 한 층에 개정이 여럿일 때 모른다).
그 대상에 기대던 조문은 `impact_of` · `below_of` 나 앱의 경로 풀기가 잇는다(`di_paths.added_bases` · `basis_kind`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app import di_onto as O

# 내부 문서의 단위 — `internal_units` 만 쓴다(문서의 윗종류 「내부 규범」 은 추론이 붙인다). 다른 질의에 붙이지 않는 까닭은 머리말에
INT = "?x :inDocument ?xdoc . ?xdoc rdf:type :InternalNorm ."
WRITTEN = ("ONTO", "STR", "REL", "LLM", "CHG")            # 추론 없이 묻는 그래프들

# 영향 — 「기대는」 걸음과 「아래로 내려가는」 걸음(설계 5.1). 윗단위의 관계를 물려받는 것은 추론이 한 단계 관계로 만들어 둔다(`inherits…`)
PATH_ALL = "(:directlyDependsOn|^:partOf)+"
PATH_CONTENT = "(:contentDependsOn|:definitionDependsOn|^:partOf)+"      # 등급 「반영」 — 인용을 거치지 않는다(설계 5.2)


def _any(rels: tuple[str, ...]) -> str:
    """그 관계들 가운데 어느 것으로든 한 걸음 — `(:a|:b|:c)`."""
    return "(" + "|".join(":" + r for r in rels) + ")"


def _each(rels: tuple[str, ...], s: str, o: str, var: str = "?p") -> str:
    """관계마다 갈래를 나누고 그 이름을 `var` 에 붙인다 — `{ { s :a o BIND(:a AS ?p) } UNION … }`."""
    return "{ " + " UNION ".join(f"{{ {s} :{r} {o} BIND(:{r} AS {var}) }}" for r in rels) + " }"


_OWN = _any(O.LEAF_RELS)                  # 단위가 스스로 기대는 관계(윗단위에서 물려받은 것은 뺀다)
# 개정으로 새로 적힌 관계(신설 단위가 적은 것 · 있던 단위에 새로 적힌 것)의 이름 — 변경 층에 있어 추론이 올리지 않는다
# (사슬로 만드는 `fulfills` · `dependsOnDefinition` 도 생기지 않는다)
ADDED_RELS = (*O.CITED_RELS, "implements")
CHANGE_ONLY = ("CHG",)                   # 변경 층에 적힌 사실만 묻는다 — 있던 단위가 앞 판부터 갖고 있던 관계(관계 층)는 답에 들지 않는다
# 판정의 낱말은 엔진의 것과 같다(`di_impact.VERDICTS`) — 엔진은 바꿔 셀 수 있는 단위(분기 1회 = 연 4회)까지 스스로 다시 비교하고, 다르면 로그에 남긴다
_VERDICT = ('IF(?iu != ?eu, "단위 상이", IF(?dir = :Exactly && ?iv != {ev}, "현행화 필요", IF((?dir = :AtLeast && ?iv < {ev}) || (?dir = :AtMost && ?iv > {ev}), '
            '"기준 미달", IF(?iv = {ev}, "기준 충족", "강화 기준"))))')


@dataclass(frozen=True)
class Query:
    key: str
    answer: str                 # 설계 2절의 답 번호. 도움 질의는 ""
    title: str
    sparql: str
    layers: tuple[str, ...] | None = None      # None = 묶음(추론 포함)
    path: str = ""              # 조문 사이의 경로가 든 질의 — "all"(PATH_ALL) · "content"(PATH_CONTENT). 깊이를 재서 묻는다(머리말)
    how: str = ""               # 처리 방식 한 문장 — 화면이 실행한 질의 옆에 보인다
    depth: int | None = None    # 경로를 따라갈 걸음 수(그래프에서 잰 값). None = 한도 없음


# title · how 는 화면에 나간다. 질의를 그렇게 쓴 까닭은 주석과 머리말에 둔다
_Q = [
    # 변경마다 닿는 단위 전부 — 내부 문서의 것만 남기기는 앱이 한다
    Query("impact", "1", "영향 범위(다단계)",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?x {PATH_ALL} ?t }}", path="all",
          how="추론된 의존 관계와 조항 계층을 프로퍼티 경로(+)로 재귀 탐색해 개정 조항에 연결된 조항을 모두 조회"),
    # 그 가운데 「반영」 — 내용과 정의 관계만으로 닿는 것
    Query("impact_content", "1", "영향 범위 — 내용 의존",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?x {PATH_CONTENT} ?t }}", path="content",
          how="인용 관계를 제외하고 내용 의존과 정의 의존 경로만 탐색"),
    Query("impact_below", "1", "영향 범위 — 하위 조항 기준",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?u :partOf+ ?t . ?x {PATH_ALL} ?u }}", path="all",
          how="개정 조항의 하위 조항(항, 호, 목)에 의존하는 조항까지 탐색"),
    # 신설 단위나 고쳐진 단위가 새로 기대게 된(보충 · 제한 · 준용 · 인용한) 단위. 변경 층에만 묻는다. 그 단위에 기대던 조문은 앱이 잇는다
    Query("added_basis", "1", "신설 조항의 참조 대상",
          "SELECT ?c ?t ?p ?y ?r WHERE { ?c :changes ?t ; :inRevision ?r ; :newlyRefersTo ?y . " + _each(ADDED_RELS, "?t", "?y") + " }", CHANGE_ONLY,
          how="개정으로 새로 기재된 관계의 대상 조항을 조회. 예외 또는 보충 조항이 신설된 기존 조항을 식별"),
    # 한 칸만 — 바뀐 단위나 그 윗단위에 바로 기대는 것(자구 변경)
    Query("direct", "1", "직접 참조 조항",
          f"SELECT DISTINCT ?c ?x ?u WHERE {{ ?c :changes ?t . ?t :partOf* ?u . ?x {_OWN} ?u }}",
          how="개정 조항 또는 그 상위 조항을 직접 참조하는 조항을 1단계로 조회"),
    # 정의 의존 — 바뀐 용어를(또는 그 용어를 따르는 내부 용어를) 글에 쓴 단위
    Query("term_users", "2", "개정 용어 사용 조항",
          "SELECT DISTINCT ?c ?x ?own ?term WHERE { ?c :changes ?t ; :affectsTerm ?term . ?own (:adoptsTerm|:definedUsing)* ?term . "
          "?x :usesTerm ?own }", WRITTEN, how="변경된 외부 용어와 그에 대응하는 내규 용어를 본문에 사용한 조항을 조회"),
    # 바뀌거나 새로 생긴 용어를 받는 내부 용어와, 그 정의가 적힌 단위(뜻을 맞춰 볼 자리)
    Query("term_adopters", "2", "내규 대응 용어",
          "SELECT DISTINCT ?c ?x ?own ?term WHERE { ?c :changes ?t ; :affectsTerm ?term . ?own (:adoptsTerm|:definedUsing)+ ?term . "
          "?own :definedBy ?x }", WRITTEN, how="변경된 외부 용어에 대응하는 내규 용어와 그 정의 조항을 조회"),
    # 이름이 바뀐 용어 — 옛 이름을 글에 쓴 단위
    Query("term_renamed", "2", "명칭 변경 용어 사용 조항",
          "SELECT DISTINCT ?c ?x ?old ?new WHERE { ?c :aspect :TermRenamed ; :affectsTerm ?term ; :oldLabel ?old ; :newLabel ?new . "
          "?x :usesTerm ?term }", WRITTEN, how="개정 전 명칭을 본문에 사용한 조항을 조회"),
    # 요건을 그것이 받는 요건까지 따라가 지금 값끼리 견준다(?stated = 받는 요건이 적힌 단위. 외부 것만 남기기는 앱이)
    Query("value_check", "3", "기준 수치 비교(현행)",
          "SELECT ?ir ?iv ?iu ?er ?ev ?eu ?dir ?verdict ?stated WHERE { ?ir :implementsRequirement+ ?er . ?er :statedIn ?stated . "
          "?ir :paramValue ?iv ; :paramUnit ?iu ; :direction ?dir . ?er :paramValue ?ev ; :paramUnit ?eu "
          f"BIND({_VERDICT.format(ev='?ev')} AS ?verdict) }}", how="요건 이행 관계를 따라 내규의 수치와 상위 기준 수치를 비교하고 비교 방향에 따라 판정"),
    Query("value_impact", "3", "기준 수치 비교(개정 후)",
          "SELECT ?c ?ir ?x ?iv ?iu ?er ?nv ?eu ?dir ?verdict WHERE { ?c :affectsRequirement ?er ; :newValue ?nv . ?er :paramUnit ?eu . "
          "?ir :implementsRequirement+ ?er . ?ir :statedIn ?x ; :paramValue ?iv ; :paramUnit ?iu ; :direction ?dir "
          f"BIND({_VERDICT.format(ev='?nv')} AS ?verdict) }}", how="변경된 요건을 이행하는 내규 요건을 조회해 현행 수치를 개정 후 수치와 비교"),
    # 값을 외부에 맡긴 요건 — 조문을 고칠 것이 없다
    Query("deferred", "3", "외부 기준 적용 요건",
          "SELECT ?c ?ir ?x ?er WHERE { ?c :affectsRequirement ?er . ?ir :defersTo ?er ; :statedIn ?x }", how="수치를 외부 규정의 기준으로 정한 내규 요건을 조회. 개정 불필요"),
    Query("gap", "4", "미반영 의무",
          "SELECT ?c ?er ?t WHERE { ?c :changes ?t ; :affectsRequirement ?er FILTER NOT EXISTS { ?ir (:implementsRequirement|:defersTo) ?er } }",
          how="신설 또는 변경된 요건 중 이행하는 내규 요건이 없는 것을 부정 패턴(FILTER NOT EXISTS)으로 조회"),
    # 이미 받고 있다 — 공백의 반대쪽
    Query("covered", "4", "반영 완료 의무",
          "SELECT ?c ?ir ?x ?er WHERE { ?c :affectsRequirement ?er . ?ir :implementsRequirement+ ?er . ?ir :statedIn ?x }", how="신설 또는 변경된 요건을 이행하는 내규 요건과 그 조항을 조회"),
    # 범위로 거르기 — 문서와 단위가 스스로 적은 적용 범위(따르는 범위와 판정은 app/di_scope.py)
    Query("scope_stated", "5", "조항별 적용 범위", "SELECT ?x ?sc WHERE { ?x :appliesTo ?sc }", WRITTEN, how="문서와 조항에 명시된 적용 범위를 조회"),
    # 좁은 범위는 넓은 범위의 서로소를 물려받는다(추론)
    Query("scope_pairs", "5", "적용 범위의 계층과 상호 배타 관계",
          "SELECT ?a ?p ?b WHERE " + _each(("withinScope", "disjointScope"), "?a", "?b"), how="적용 범위가 겹치지 않는 조항을 제외하기 위한 범위 간 관계를 조회"),
    # 단위마다의 소관 부서(문서의 소관에서, 추론). 영향 받는 조문을 묶어 세기는 앱이
    Query("owners", "6", "소관 부서", "SELECT ?x ?ou WHERE { ?x :ownerUnit ?ou }", how="문서의 소관에서 추론된 조항별 소관 부서를 조회"),
    Query("approvals", "6", "승인권자", "SELECT ?xdoc ?body WHERE { ?xdoc :approvalBody ?body }", how="문서 종류별 OWL 제약(owl:hasValue)에서 추론된 승인권자를 조회"),
    Query("responsible", "6", "책임 역할", "SELECT ?x ?role ?ru WHERE { ?x :responsibleRole ?role ; :responsibleUnit ?ru }", how="조항의 책임 역할과 그 소속 부서를 조회"),
    # 옛 번호로 인용한 단위(내부 문서의 것만 남기기는 앱이)
    Query("renumbered_cited", "7", "변경 전 번호 인용 조항",
          f"SELECT DISTINCT ?c ?x ?p ?t ?old ?new WHERE {{ ?c :changes ?t ; :changeType :Renumbered ; :oldLabel ?old ; :newLabel ?new . "
          f"{_each(O.CITED_RELS, '?x', '?t')} }}", how="번호가 변경된 조항을 근거, 위임, 준용, 예외, 서식, 인용 관계로 참조하는 조항을 조회"),
    # 같은 요건을 받는 **같은 종류의** 요건끼리 값이 다르다(?stated = 그 요건이 적힌 단위. 외부 것만 남기기는 앱이)
    Query("inconsistent", "8", "내규 간 불일치",
          "SELECT DISTINCT ?er ?ir1 ?v1 ?ir2 ?v2 ?stated WHERE { ?ir1 :implementsRequirement+ ?er . ?ir2 :implementsRequirement+ ?er . "
          "?ir1 :paramValue ?v1 ; :paramUnit ?u1 ; :paramKind ?k1 . ?ir2 :paramValue ?v2 ; :paramUnit ?u2 ; :paramKind ?k2 . "
          "?er :statedIn ?stated FILTER(?u1 = ?u2 && ?k1 = ?k2 && ?v1 < ?v2) }", how="동일한 요건을 이행하는 같은 유형의 내규 요건 중 수치가 서로 다른 쌍을 조회"),
    Query("effective", "10", "시행일",
          "SELECT ?c ?t ?eff ?ceff ?cfor WHERE { ?c :changes ?t ; :inRevision ?r OPTIONAL { ?r :effectiveDate ?eff } "
          "OPTIONAL { ?c :effectiveDate ?ceff } OPTIONAL { ?c :effectiveFor ?cfor } }", how="개정의 시행일과 변경별로 정한 시행일을 조회"),      # 시행일을 모르는 개정의 변경도 빈칸으로 나온다 — 빠지면 아무도 모른다
    Query("special", "11", "준용과 예외",
          "SELECT ?x ?p ?y WHERE " + _each(("appliesMutatis", "exceptionTo"), "?x", "?y"), how="준용 또는 예외 관계로 연결된 조항을 조회"),
    # 해당 없음 — 회사가 하는 업무가 덮는 범위와, 그것을 품는 넓은 범위(추론)
    Query("company_scopes", "12", "회사 업무 범위",
          "SELECT ?co ?p ?sc WHERE " + _each(("coversScope", "underScope"), "?co", "?sc"), how="회사가 영위하는 업무의 상위, 하위 범위를 조회. 당사 해당 여부 판정에 사용"),
    # ── 도움 질의 ──
    Query("changes", "", "변경 이벤트", "SELECT ?c ?t ?ctype WHERE { ?c :changes ?t ; :changeType ?ctype }"),
    # 같은 개정에서 함께 생긴 윗단위의 근거를 물려받는지 가를 때
    Query("added", "", "신설 조항",
          "SELECT ?c ?t ?r WHERE { ?c :changes ?t ; :changeType :Added ; :inRevision ?r }"),
    Query("aspects", "", "변경 내용", "SELECT ?c ?asp WHERE { ?c :aspect ?asp }"),
    Query("internal_units", "", "내규 조항", f"SELECT ?x WHERE {{ {INT} }}"),
    Query("units", "", "조항별 소속 문서", "SELECT ?x ?xdoc WHERE { ?x :inDocument ?xdoc }"),
    Query("labels", "", "레이블", "SELECT ?x ?lab WHERE { ?x rdfs:label ?lab }"),
    # 가장 잔 이름 — 스스로 기대는 것 아홉과 물려받은 것 셋
    Query("leaf_edges", "", "1단계 의존 관계",
          "SELECT ?x ?p ?y WHERE " + _each(O.EDGE_RELS, "?x", "?y")),
    Query("parts", "", "조항 계층", "SELECT ?x ?y WHERE { ?x :partOf ?y }"),
    # 둘 자리 후보(주제)를 앱이 맞추는 재료
    Query("topics", "", "조항별 주제", "SELECT ?x ?tp WHERE { ?x :hasTopic ?tp }"),
]
QUERIES: dict[str, Query] = {q.key: q for q in _Q}
ANSWER_KEYS = tuple(q.key for q in _Q if q.answer)


def for_change(q: Query, change_iri: str) -> str:
    """변경 하나로 좁힌 문장 — `change_iri` 는 `<…>` 꼴의 온전한 IRI. 여럿이면 빈칸으로 잇는다."""
    if "?c " not in q.sparql:
        raise ValueError(f"{q.key} 는 변경으로 좁히는 질의가 아니다")
    return q.sparql.replace("WHERE {", f"WHERE {{ VALUES ?c {{ {change_iri} }}", 1)


def impact_of(target_iri: str, path: str = PATH_ALL) -> str:
    """단위 하나가 바뀌었다고 할 때 닿는 단위 — 변경 이벤트 없이 묻는다(`target_iri` 는 `<…>`). 내부 문서의 것만 남기기는 앱이 한다."""
    return f"SELECT DISTINCT ?x WHERE {{ ?x {path} {target_iri} }}"


def below_of(target_iri: str) -> str:
    """그 단위의 아랫단위(항 · 호 · 목)에 기대는 단위 — `impact_below` 를 단위 하나로 묻는 것.

    그 단위 자신과 아랫단위가 있는 아랫단위도 답에 온다(「내려가는」 걸음만으로 닿는다) — 그것과 내부 것만 남기기는 앱이 한다.
    """
    return f"SELECT DISTINCT ?x WHERE {{ ?u :partOf+ {target_iri} . ?x {PATH_ALL} ?u }}"


def value_after(change_iris: str, key: str = "value_after") -> Query:
    """기한이 바뀐 외부 요건을 (몇 단계를 거쳐서라도) 이행하는 내규 요건마다 개정 후의 값.

    내규가 외부 규정을 바로 이행하는 요건(`?base`)에 미리 두는 기한을 「외부의 기한 + 같은 조의 다른 기한(회사의 검토 기한)」 으로 잡아 두었으면 — 개정 전의 값이
    그 합과 같으면 — 개정 후에도 같은 셈으로 더한다. 외부의 기한을 옮겨 적은 요건은 회사가 따로 둔 기한이 아니라 더하지 않는다. 개정 검토 의견의 셈
    (`di_advice.Brief._need`)과 같은 뜻이고, 값이 같다는 것을 테스트가 지킨다(더할 기한이 하나이고 같은 조의 항에 적혀 있을 때).
    """
    return Query(key, "3", "개정 후 기준 수치",
                 f"SELECT DISTINCT ?c ?x ?iv ?ov ?nv ?rv ?after ?iu WHERE {{ VALUES ?c {{ {change_iris} }} ?c :affectsRequirement ?er ; :oldValue ?ov ; :newValue ?nv . "
                 "?er :paramUnit ?iu . ?base :implementsRequirement ?er ; :statedIn ?bx ; :paramValue ?bv ; :paramUnit ?iu . "
                 "OPTIONAL { ?bx :partOf ?top . ?rx :partOf ?top . ?rq :statedIn ?rx ; :paramKind :Deadline ; :paramUnit ?iu ; :paramValue ?rv "
                 "FILTER (?bv = ?ov + ?rv) FILTER NOT EXISTS { ?rq :implementsRequirement ?er } } BIND (?nv + COALESCE(?rv, 0) AS ?after) "
                 "?ir :implementsRequirement* ?base ; :statedIn ?x ; :paramValue ?iv ; :paramUnit ?iu }",
                 how="변경된 외부 기한을 이행하는 내규 요건을 추적하고, 현행 기한이 외부 기한과 동일 조의 검토 기한의 합이면 개정 후 기한으로 재계산")


# ── 화면에 보일 글 ───────────────────────────────────────────────────────────
_IRI = re.compile(r"<" + re.escape(O.DATA_NS_BASE) + r"[^/<>\s]+/([\w.\-]+)>")
_BREAK = re.compile(r"(?<=\s\.)\s+|\s+(?=(?:OPTIONAL|FILTER|BIND|VALUES)\b)|\n")
_INLINE = 104                   # 이보다 짧고 안에 다른 묶음이 없는 중괄호는 한 줄에 둔다


def pretty(sparql: str) -> str:
    """실행한 SPARQL 을 읽기 좋게 — 줄을 나누고 들여 쓴다. 온전한 IRI 는 접두어 `d:` 로 줄인다(실행한 문장의 머리에 같은 선언이 있다). 뜻은 그대로다."""
    text = re.sub(r"(AS \?\w+\)) (?=\?)", "\\1\n", _IRI.sub(r"d:\1", " ".join(sparql.split())))
    items, _ = _nest(text, 0)
    return "\n".join(_lines(items, 0))


def _nest(text: str, i: int) -> tuple[list, int]:
    """중괄호로 묶인 나무 — 글과 목록이 번갈아 온다. 따옴표 안의 괄호는 글이다."""
    out: list = []
    start, quoted = i, False
    while i < len(text):
        ch = text[i]
        if ch == '"':
            quoted = not quoted
        elif not quoted and ch in "{}":
            if text[start:i].strip():
                out.append(text[start:i].strip())
            if ch == "}":
                return out, i + 1
            kid, i = _nest(text, i + 1)
            out.append(kid)
            start = i
            continue
        i += 1
    if text[start:].strip():
        out.append(text[start:].strip())
    return out, i


def _flat(items: list) -> str:
    return " ".join(x if isinstance(x, str) else "{ " + _flat(x) + " }" for x in items)


def _lines(items: list, depth: int) -> list[str]:
    pad, out, cur = "  " * depth, [], ""

    def flush() -> None:
        nonlocal cur
        if cur.strip():
            out.append(pad + cur.strip())
        cur = ""

    for x in items:
        if isinstance(x, str):
            for k, part in enumerate(p for p in _BREAK.split(x) if p.strip()):
                if k or part.startswith("UNION") or cur.endswith("}"):
                    flush()
                cur = f"{cur} {part}".strip()
        elif depth and all(isinstance(y, str) for y in x) and len(_flat(x)) <= _INLINE:
            cur = f"{cur} {{ {_flat(x)} }}".strip()
        else:
            if cur.endswith(" ."):
                flush()
            cur = f"{cur} {{".strip()
            flush()
            out.extend(_lines(x, depth + 1))
            cur = "}"
    flush()
    return [ln if len(ln) <= 150 or ", IF(" not in ln else ln.replace(", IF(", ",\n" + " " * (len(ln) - len(ln.lstrip()) + 5) + "IF(") for ln in out]
