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
(잎 관계로 묻는다), 어느 변경이 적었는지는 변경 사건의 `newlyRefersTo` 가 가리킨다(단위에 붙은 사실만으로는 한 층에 개정이 여럿일 때 모른다).
그 대상에 기대던 조문은 `impact_of` · `below_of` 나 앱의 경로 풀기가 잇는다(`di_paths.added_bases` · `basis_kind`).
"""
from __future__ import annotations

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
_VERDICT = ('IF(?iu != ?eu, "단위가 달라 사람 확인", IF((?dir = :AtLeast && ?iv < {ev}) || (?dir = :AtMost && ?iv > {ev}) || (?dir = :Exactly && ?iv != {ev}), '
            '"고쳐야 함", IF(?iv = {ev}, "맞음", "더 엄격(유지 가능)")))')


@dataclass(frozen=True)
class Query:
    key: str
    answer: str                 # 설계 2절의 답 번호. 도움 질의는 ""
    title: str
    sparql: str
    layers: tuple[str, ...] | None = None      # None = 묶음(추론 포함)
    path: str = ""              # 조문 사이의 경로가 든 질의 — "all"(PATH_ALL) · "content"(PATH_CONTENT). 깊이를 재서 묻는다(머리말)


_Q = [
    Query("impact", "1", "여러 단계 영향 — 변경마다 닿는 단위(내부 문서의 것만 남기기는 앱이)",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?x {PATH_ALL} ?t }}", path="all"),
    Query("impact_content", "1", "그 가운데 「반영」 — 내용과 정의 관계만으로 닿는 것",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?x {PATH_CONTENT} ?t }}", path="content"),
    Query("impact_below", "1", "본문이 바뀐 단위의 아랫단위에 기대는 것",
          f"SELECT DISTINCT ?c ?x WHERE {{ ?c :changes ?t . ?u :partOf+ ?t . ?x {PATH_ALL} ?u }}", path="all"),
    Query("added_basis", "1", "개정으로 새로 적힌 관계 — 신설 단위나 고쳐진 단위가 새로 기대게 된(보충 · 제한 · 준용 · 인용한) 단위. 변경 층에만 묻는다. "
                              "그 단위에 기대던 조문은 앱이 잇는다",
          "SELECT ?c ?t ?p ?y ?r WHERE { ?c :changes ?t ; :inRevision ?r ; :newlyRefersTo ?y . " + _each(ADDED_RELS, "?t", "?y") + " }", CHANGE_ONLY),
    Query("direct", "1", "한 칸만 — 바뀐 단위나 그 윗단위에 바로 기대는 것(자구 변경)",
          f"SELECT DISTINCT ?c ?x ?u WHERE {{ ?c :changes ?t . ?t :partOf* ?u . ?x {_OWN} ?u }}"),
    Query("term_users", "2", "정의 의존 — 바뀐 용어를(또는 그 용어를 따르는 내부 용어를) 글에 쓴 단위",
          "SELECT DISTINCT ?c ?x ?own ?term WHERE { ?c :changes ?t ; :affectsTerm ?term . ?own (:adoptsTerm|:definedUsing)* ?term . "
          "?x :usesTerm ?own }", WRITTEN),
    Query("term_adopters", "2", "정의 의존 — 바뀌거나 새로 생긴 용어를 받는 내부 용어와, 그 정의가 적힌 단위(뜻을 맞춰 볼 자리)",
          "SELECT DISTINCT ?c ?x ?own ?term WHERE { ?c :changes ?t ; :affectsTerm ?term . ?own (:adoptsTerm|:definedUsing)+ ?term . "
          "?own :definedBy ?x }", WRITTEN),
    Query("term_renamed", "2", "이름이 바뀐 용어 — 옛 이름을 글에 쓴 단위",
          "SELECT DISTINCT ?c ?x ?old ?new WHERE { ?c :aspect :TermRenamed ; :affectsTerm ?term ; :oldLabel ?old ; :newLabel ?new . "
          "?x :usesTerm ?term }", WRITTEN),
    Query("value_check", "3", "수치 정합 — 요건을 그것이 받는 요건까지 따라가 지금 값끼리 견준다(?stated = 받는 요건이 적힌 단위. 외부 것만 남기기는 앱이)",
          "SELECT ?ir ?iv ?iu ?er ?ev ?eu ?dir ?verdict ?stated WHERE { ?ir :implementsRequirement+ ?er . ?er :statedIn ?stated . "
          "?ir :paramValue ?iv ; :paramUnit ?iu ; :direction ?dir . ?er :paramValue ?ev ; :paramUnit ?eu "
          f"BIND({_VERDICT.format(ev='?ev')} AS ?verdict) }}"),
    Query("value_impact", "3", "수치 변경 — 바뀌거나 새로 생긴 요건을 받는 내부 요건을 새 값에 견준다",
          "SELECT ?c ?ir ?x ?iv ?iu ?er ?nv ?eu ?dir ?verdict WHERE { ?c :affectsRequirement ?er ; :newValue ?nv . ?er :paramUnit ?eu . "
          "?ir :implementsRequirement+ ?er . ?ir :statedIn ?x ; :paramValue ?iv ; :paramUnit ?iu ; :direction ?dir "
          f"BIND({_VERDICT.format(ev='?nv')} AS ?verdict) }}"),
    Query("deferred", "3", "값을 외부에 맡긴 요건 — 조문을 고칠 것이 없다",
          "SELECT ?c ?ir ?x ?er WHERE { ?c :affectsRequirement ?er . ?ir :defersTo ?er ; :statedIn ?x }"),
    Query("gap", "4", "공백 — 바뀌거나 새로 생긴 요건을 받는 내부 요건이 없다",
          "SELECT ?c ?er ?t WHERE { ?c :changes ?t ; :affectsRequirement ?er FILTER NOT EXISTS { ?ir (:implementsRequirement|:defersTo) ?er } }"),
    Query("covered", "4", "이미 받고 있다 — 바뀌거나 새로 생긴 요건을 받는 내부 요건과 그것이 적힌 단위(공백의 반대쪽)",
          "SELECT ?c ?ir ?x ?er WHERE { ?c :affectsRequirement ?er . ?ir :implementsRequirement+ ?er . ?ir :statedIn ?x }"),
    Query("scope_stated", "5", "범위로 거르기 — 문서와 단위가 스스로 적은 적용 범위(따르는 범위와 판정은 app/di_scope.py)",
          "SELECT ?x ?sc WHERE { ?x :appliesTo ?sc }", WRITTEN),
    Query("scope_pairs", "5", "범위의 계층과 서로소 — 좁은 범위는 넓은 범위의 서로소를 물려받는다(추론)",
          "SELECT ?a ?p ?b WHERE " + _each(("withinScope", "disjointScope"), "?a", "?b")),
    Query("owners", "6", "소관 — 단위마다의 소관 부서(문서의 소관에서, 추론). 영향 받는 조문을 묶어 세기는 앱이",
          "SELECT ?x ?ou WHERE { ?x :ownerUnit ?ou }"),
    Query("approvals", "6", "승인 주체 — 문서마다(문서 종류의 제한에서, 추론)",
          "SELECT ?xdoc ?body WHERE { ?xdoc :approvalBody ?body }"),
    Query("responsible", "6", "책임 역할이 적힌 단위와 그 부서",
          "SELECT ?x ?role ?ru WHERE { ?x :responsibleRole ?role ; :responsibleUnit ?ru }"),
    Query("renumbered_cited", "7", "번호 이동 — 옛 번호로 인용한 단위(내부 문서의 것만 남기기는 앱이)",
          f"SELECT DISTINCT ?c ?x ?p ?t ?old ?new WHERE {{ ?c :changes ?t ; :changeType :Renumbered ; :oldLabel ?old ; :newLabel ?new . "
          f"{_each(O.CITED_RELS, '?x', '?t')} }}"),
    Query("inconsistent", "8", "내부 불일치 — 같은 요건을 받는 **같은 종류의** 요건끼리 값이 다르다(?stated = 그 요건이 적힌 단위. 외부 것만 남기기는 앱이)",
          "SELECT DISTINCT ?er ?ir1 ?v1 ?ir2 ?v2 ?stated WHERE { ?ir1 :implementsRequirement+ ?er . ?ir2 :implementsRequirement+ ?er . "
          "?ir1 :paramValue ?v1 ; :paramUnit ?u1 ; :paramKind ?k1 . ?ir2 :paramValue ?v2 ; :paramUnit ?u2 ; :paramKind ?k2 . "
          "?er :statedIn ?stated FILTER(?u1 = ?u2 && ?k1 = ?k2 && ?v1 < ?v2) }"),
    Query("effective", "10", "시행일 — 개정의 시행일, 변경에 따로 적힌 시행일과 그 대상",
          "SELECT ?c ?t ?eff ?ceff ?cfor WHERE { ?c :changes ?t ; :inRevision ?r OPTIONAL { ?r :effectiveDate ?eff } "
          "OPTIONAL { ?c :effectiveDate ?ceff } OPTIONAL { ?c :effectiveFor ?cfor } }"),              # 시행일을 모르는 개정의 변경도 빈칸으로 나온다 — 빠지면 아무도 모른다
    Query("special", "11", "준용과 예외",
          "SELECT ?x ?p ?y WHERE " + _each(("appliesMutatis", "exceptionTo"), "?x", "?y")),
    Query("company_scopes", "12", "해당 없음 — 회사가 하는 업무가 덮는 범위와, 그것을 품는 넓은 범위(추론)",
          "SELECT ?co ?p ?sc WHERE " + _each(("coversScope", "underScope"), "?co", "?sc")),
    # ── 도움 질의 ──
    Query("changes", "", "변경 목록", "SELECT ?c ?t ?ctype WHERE { ?c :changes ?t ; :changeType ?ctype }"),
    Query("added", "", "신설 단위와 그 개정 — 같은 개정에서 함께 생긴 윗단위의 근거를 물려받는지 가를 때",
          "SELECT ?c ?t ?r WHERE { ?c :changes ?t ; :changeType :Added ; :inRevision ?r }"),
    Query("aspects", "", "변경의 성격", "SELECT ?c ?asp WHERE { ?c :aspect ?asp }"),
    Query("internal_units", "", "내부 문서의 단위", f"SELECT ?x WHERE {{ {INT} }}"),
    Query("units", "", "단위와 그 문서", "SELECT ?x ?xdoc WHERE { ?x :inDocument ?xdoc }"),
    Query("labels", "", "이름표", "SELECT ?x ?lab WHERE { ?x rdfs:label ?lab }"),
    Query("leaf_edges", "", "한 단계 관계(가장 잔 이름 — 스스로 기대는 것 아홉과 물려받은 것 셋)",
          "SELECT ?x ?p ?y WHERE " + _each(O.EDGE_RELS, "?x", "?y")),
    Query("parts", "", "부분과 전체", "SELECT ?x ?y WHERE { ?x :partOf ?y }"),
    Query("topics", "", "단위에 적힌 주제 — 둘 자리 후보(주제)를 앱이 맞추는 재료", "SELECT ?x ?tp WHERE { ?x :hasTopic ?tp }"),
]
QUERIES: dict[str, Query] = {q.key: q for q in _Q}
ANSWER_KEYS = tuple(q.key for q in _Q if q.answer)


def for_change(q: Query, change_iri: str) -> str:
    """변경 하나로 좁힌 문장 — `change_iri` 는 `<…>` 꼴의 온전한 IRI."""
    if "?c " not in q.sparql:
        raise ValueError(f"{q.key} 는 변경으로 좁히는 질의가 아니다")
    return q.sparql.replace("WHERE {", f"WHERE {{ VALUES ?c {{ {change_iri} }}", 1)


def impact_of(target_iri: str, path: str = PATH_ALL) -> str:
    """단위 하나가 바뀌었다고 할 때 닿는 단위 — 변경 사건 없이 묻는다(`target_iri` 는 `<…>`). 내부 문서의 것만 남기기는 앱이 한다."""
    return f"SELECT DISTINCT ?x WHERE {{ ?x {path} {target_iri} }}"


def below_of(target_iri: str) -> str:
    """그 단위의 아랫단위(항 · 호 · 목)에 기대는 단위 — `impact_below` 를 단위 하나로 묻는 것.

    그 단위 자신과 아랫단위가 있는 아랫단위도 답에 온다(「내려가는」 걸음만으로 닿는다) — 그것과 내부 것만 남기기는 앱이 한다.
    """
    return f"SELECT DISTINCT ?x WHERE {{ ?u :partOf+ {target_iri} . ?x {PATH_ALL} ?u }}"
