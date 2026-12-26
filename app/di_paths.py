"""문서 변경 영향도 분석 — 경로 풀기. 한 단계 관계를 읽어 앱이 영향 범위와 그 길을 찾는다(설계 `docs/design/10` 5.1 · 5.2 · 5.4).

DB 의 경로 질의 `(:directlyDependsOn|^:partOf)+` 가 기준이고, 이 모듈은 같은 답에 **어디를 거쳤는지**를 붙인다(경로 질의는 닿은 노드만 준다).
둘의 답이 같은 것은 통합 테스트가 지킨다. 순수 함수다 — DB · LLM 을 쓰지 않는다.

영향의 뜻: X 에서 바뀐 단위 C 까지 「기대는」 걸음(X → Y: X 가 Y 에 기댄다)과 「아래로 내려가는」 걸음(윗단위 → 아랫단위)만으로 닿는다.
위로 올라가는 걸음이 없어 형제로는 건너가지 못한다. 단계 수는 「기대는」 걸음만 센다.
관계는 단위 전체의 것이다 — 받는 쪽은 「내려가는」 걸음이(단위 전체에 기대면 그 부분 모두에 기댄다), 기대는 쪽은 추론이 만든 한 단계 관계
`inherits…` 가(윗단위가 스스로 기대는 것에는 그 아래 호 · 목도 기댄다) 그것을 적는다. 그래서 여기에는 올라가는 걸음이 없어도 된다.
"""
from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from app import di_onto as O

DOWN = "⊃"          # 윗단위에서 아랫단위로 내려가는 걸음
GRADE_CONTENT = "반영"      # 내용 · 정의 관계만으로 닿는다
GRADE_CITED = "확인"        # 인용을 거쳐야만 닿는다
CONTENT_RELS = frozenset(O.GRADE_CONTENT_RELS)      # 물려받은 내용 · 정의 관계도 든다


class EdgeLike(Protocol):
    src: str
    rel: str
    dst: str
    via_llm: bool


@dataclass(frozen=True)
class Step:
    rel: str          # 관계 이름(`basedOn` …) 또는 DOWN
    to: str           # 이 걸음으로 닿는 노드
    via_llm: bool = False


@dataclass(frozen=True)
class Hit:
    node: str
    hops: int                     # 「기대는」 걸음 수
    path: tuple[Step, ...]        # node 에서 바뀐 단위까지


def reach(targets: Iterable[str], edges: Iterable[EdgeLike], parts: Iterable[tuple[str, str]], *,
          rels: frozenset[str] | None = None, allow_llm: bool = True) -> dict[str, Hit]:
    """바뀐 단위(들)에서 거꾸로 따라가 닿는 노드 전부(바뀐 단위 자신은 뺀다). 단계 수가 가장 적은 길을 고른다.

    rels = 쓸 관계(없으면 전부), allow_llm=False 면 LLM 이 뽑은 사실에 기대는 관계를 빼고 따라간다.
    """
    back: dict[str, list[tuple[str, str, bool]]] = defaultdict(list)
    for e in edges:
        if (rels is None or e.rel in rels) and (allow_llm or not e.via_llm):
            back[e.dst].append((e.src, e.rel, e.via_llm))
    for child, parent in parts:
        back[child].append((parent, DOWN, False))
    for lst in back.values():
        lst.sort()
    sources = list(dict.fromkeys(targets))
    dist: dict[str, int] = {t: 0 for t in sources}
    prev: dict[str, Step] = {}
    dq: deque[str] = deque(sources)
    while dq:                                    # 0-1 너비 우선 — 내려가는 걸음은 0, 기대는 걸음은 1
        n = dq.popleft()
        for m, rel, llm in back.get(n, ()):
            cost = dist[n] + (0 if rel == DOWN else 1)
            if m not in dist or cost < dist[m]:
                dist[m] = cost
                prev[m] = Step(rel, n, llm)
                if rel == DOWN:
                    dq.appendleft(m)
                else:
                    dq.append(m)
    out: dict[str, Hit] = {}
    src = set(sources)
    for m in dist:
        if m in src:
            continue
        path, n = [], m
        while n in prev and len(path) <= len(dist):
            path.append(prev[n])
            n = prev[n].to
        out[m] = Hit(m, dist[m], tuple(path))
    return out


def path_depth(edges: Iterable[EdgeLike], parts: Iterable[tuple[str, str]], *, rels: frozenset[str] | None = None) -> int:
    """경로 질의에 줄 깊이 — 그래프에서 가장 먼 두 노드 사이의 걸음 수(가장 짧은 길로, 「기대는」 걸음과 「내려가는」 걸음을 모두 센다. 적어도 1).

    DB 의 경로 `(…|^:partOf)+` 는 깊이를 n 으로 주면 n 걸음 안의 길만 따라간다. 어느 단위에서 묻든 닿는 노드는 이 값 안에 있으므로,
    이 값을 주면 한도 없이 묻는 것과 답이 같고 하나 적게 주면 가장 먼 노드가 빠진다(둘 다 통합 테스트가 지킨다).
    rels = 그 경로가 쓰는 관계. 없으면 전부(`PATH_ALL`). 「반영」 의 경로(`PATH_CONTENT`)는 `CONTENT_RELS` 를 주어 **따로 잰다** —
    관계를 줄이면 가장 짧은 길이 더 길어질 수 있다. 단위 8천 개 · 닿는 쌍 2천 5백만의 빽빽한 합성 그래프에서 3.4초였다(묶음이 바뀔 때 한 번 잰다).
    """
    back: dict[str, list[str]] = defaultdict(list)
    for e in edges:
        if rels is None or e.rel in rels:
            back[e.dst].append(e.src)
    for child, parent in parts:
        back[child].append(parent)
    best = 1
    for start in list(back):
        dist = {start: 0}
        dq: deque[str] = deque([start])
        far = 0
        while dq:
            n = dq.popleft()
            far = dist[n]                        # 너비 우선이라 마지막에 꺼낸 것이 가장 멀다
            for m in back.get(n, ()):
                if m not in dist:
                    dist[m] = far + 1
                    dq.append(m)
        best = max(best, far)
    return best


def same_topic(added: Iterable[tuple], parts: Iterable[tuple[str, str]], topics: Iterable[tuple[str, str]]) -> list[tuple[str, str, str]]:
    """둘 자리 후보(주제) — 신설 단위마다, 그 단위나 윗단위에 적힌 주제와 같은 주제가 적힌 단위. (변경, 신설 단위, 단위).

    added = `added` 질의의 줄(변경, 신설 단위, …), topics = `topics` 질의의 줄(단위, 주제). 주제는 조나 매뉴얼의 큰 번호에 적히고
    신설 단위는 그 아래의 항 · 호일 때가 많아 윗단위로 올라가며 맞춘다. 외부 문서의 단위도 온다 — 내부 것만 남기기는 `internal_rows`.
    질의로 묻지 않는 까닭은 `di_queries` 머리말에 있다.
    """
    up = dict(parts)
    of_unit: dict[str, set[str]] = defaultdict(set)
    of_topic: dict[str, set[str]] = defaultdict(set)
    for x, tp in topics:
        of_unit[x].add(tp)
        of_topic[tp].add(x)
    out: set[tuple[str, str, str]] = set()
    for c, t, *_ in added:
        n, seen = t, set()
        while n is not None and n not in seen:
            seen.add(n)
            out.update((c, t, x) for tp in of_unit.get(n, ()) for x in of_topic[tp])
            n = up.get(n)
    return sorted(out)


def same_article(added: Iterable[tuple], parts: Iterable[tuple[str, str]], leaf_edges: Iterable[tuple[str, str, str]]) -> list[tuple[str, str, str, str]]:
    """둘 자리 후보(같은 조) — (변경, 신설 단위, 단위 X, X 가 기대던 단위 U): 신설 단위와 같은 조의 어느 부분에든 **스스로** 기대던 단위.

    새 항이 생긴 조의 다른 항 · 호를 근거로 삼던 내부 조문은 그 조를 이미 다루고 있다 — 새 의무를 둘 자리의 첫 후보다. 물려받은 관계는 세지 않는다
    (호마다 한 줄씩 늘어난다). 신설 단위 자신이 같은 조의 다른 부분을 가리킨 줄도 온다(변경 층의 관계) — 내부 것만 남길 때 빠진다.
    한 문장의 질의로 묻지 않는 까닭은 `di_queries` 머리말에 있다(부분-전체의 경로 둘에 관계 아홉 갈래 — 실제 구조의 묶음에서 0.3초 아래와 17초를 오갔다).
    added = `added` 질의의 줄(변경, 신설 단위[, 개정]), leaf_edges = `leaf_edges` 질의의 줄(단위, 관계, 대상).
    """
    pairs = list(parts)
    own = {":" + r for r in O.LEAF_RELS} | set(O.LEAF_RELS)
    by_target: dict[str, set[str]] = defaultdict(set)
    for x, rel, u in leaf_edges:
        if rel in own:
            by_target[u].add(x)
    out: set[tuple[str, str, str, str]] = set()
    for row in added:
        c, t = row[0], row[1]
        top = top_of(t, pairs)
        if top == t:
            continue                    # 윗단위가 없는 새 단위(새 조) — 같은 조의 다른 부분이 없다
        for u in (top, *descendants(top, pairs)):
            out.update((c, t, x, u) for x in by_target.get(u, ()))
    return sorted(out)


def added_bases(added: Iterable[tuple[str, str, str]], basis: Iterable[tuple[str, str, str, str, str]],
                parts: Iterable[tuple[str, str]]) -> list[tuple[str, str, str, str]]:
    """개정으로 새로 적힌 관계가 가리킨 것(설계 5.1 의 다섯째 규칙)의 재료 — (변경, 그 관계를 적은 단위, 관계, 이미 있던 단위).

    새로 생긴 단위가 이미 있던 단위에 스스로 기대면(「제3항에 따라」 · 「제1항에도 불구하고」 · 준용 · 인용) 그 단위에 기대던 조문은 새 조문을
    모르고 쓰인 것이다 — 새 조문과는 형제라 경로 질의에는 나오지 않는다. 있던 단위가 개정으로 그런 관계를 **새로** 적은 경우도 같다
    (제3항을 고치며 「제1항에도 불구하고」 를 넣었다 — 제1항에만 기대던 조문). 여기서 나온 단위마다 `classify(…, include_below=True)` 나
    `impact_of` · `below_of` 로 그것에 기대던 조문을 찾아, 경로로 찾은 영향과 따로 묶어 싣는다(어느 단위가 어떤 관계로 가리켰는지와 함께 —
    그 관계가 대상에 하는 일은 `basis_kind`).
    신설 단위는 윗단위도 **같은 개정에서** 새로 생겼으면 그 윗단위가 적은 것을 물려받는다(새 항 아래의 새 호 · 목). 윗단위가 이미 있던 단위면
    물려받지 않는다 — 그 윗단위에 기대던 것은 경로 질의가 준다. 가리킨 것이 같은 개정에서 생긴 단위이면 뺀다(그것에 기대던 조문은 없다).
    added = `added` 질의의 줄(변경, 신설 단위, 개정), basis = `added_basis` 질의의 줄(변경, 단위, 관계, 가리킨 단위, 개정) — 변경마다 그 변경이
    적은 관계만 온다(변경 이벤트의 `newlyRefersTo`).
    """
    up = dict(parts)
    rows = list(added)
    new_in: dict[str, set[str]] = defaultdict(set)
    for _, t, rev in rows:
        new_in[rev].add(t)
    own: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)      # (개정, 신설 단위) → 그 단위가 적은 관계
    out: set[tuple[str, str, str, str]] = set()
    for c, t, rel, y, rev in basis:
        if t in new_in[rev]:
            own[(rev, t)].append((rel, y))
        elif y not in new_in[rev]:
            out.add((c, t, rel, y))                 # 있던 단위에 개정으로 새로 적힌 관계 — 물려받기가 없다
    for c, t, rev in rows:
        n, seen = t, set()
        while n is not None and n in new_in[rev] and n not in seen:
            seen.add(n)
            out.update((c, n, rel, y) for rel, y in own.get((rev, n), ()) if y not in new_in[rev])
            n = up.get(n)
    return sorted(out)


BASIS_LIMITS = "제한"          # 「…에도 불구하고」 — 그 단위에 예외를 둔다
BASIS_SUPPLEMENTS = "보충"     # 같은 문서 안에서 그 단위를 근거로 삼거나 그 단위의 서식을 새로 둔다 — 그 단위가 정한 것에 보탠다
BASIS_MENTIONS = "가리킴"      # 그 밖 — 준용, 인용, 다른 문서의 단위를 근거로 삼은 것. 그 단위가 하는 일을 바꾸지는 않는다
_SUPPLEMENTING = ("basedOn", "delegatedBy", "formFor")


def basis_kind(rel: str, same_document: bool, same_article: bool = False) -> str:
    """새로 적힌 관계가 그 대상에 하는 일(설계 5.1) — 「제한」 과 「보충」 은 대상에 기대던 조문을 봐야 하고, 「가리킴」 은 함께 볼 것으로만 싣는다.

    rel = 관계 이름(`exceptionTo` · `:exceptionTo`), same_document = 관계를 적은 단위와 대상이 같은 문서인가. 다른 문서의 단위를 근거로 삼은 새
    조문은 그 단위를 따르는 것이지 고치는 것이 아니다(협회 규정의 새 조가 시행령의 조를 근거로 삼았다).
    same_article = 둘이 같은 조 안에 있는가. 있던 조에 새로 넣은 항이 「제3항의 ○○에 대한 …은」 처럼 그 조의 다른 항을 가리키면, 글에 「에 따라」 가 없어도
    그 항이 정한 것에 보태는 것이다(다른 조에서 가리킨 것은 알 수 없다 — 가리킴으로 둔다).
    """
    name = rel.lstrip(":")
    if name == "exceptionTo":
        return BASIS_LIMITS
    if same_document and (name in _SUPPLEMENTING or (same_article and name == "cites")):
        return BASIS_SUPPLEMENTS
    return BASIS_MENTIONS


def descendants(node: str, parts: Iterable[tuple[str, str]]) -> list[str]:
    """그 단위의 아랫단위 전부(자신은 빼고)."""
    kids: dict[str, list[str]] = defaultdict(list)
    for child, parent in parts:
        kids[parent].append(child)
    out, todo = [], [node]
    while todo:
        for k in sorted(kids.get(todo.pop(), ())):
            out.append(k)
            todo.append(k)
    return out


def top_of(node: str, parts: Iterable[tuple[str, str]]) -> str:
    """그 단위가 든 가장 윗단위(조 · 매뉴얼의 큰 번호 · 서식) — 결과와 정답표의 기본 단위다."""
    up = dict(parts)
    seen = {node}
    while node in up and up[node] not in seen:
        node = up[node]
        seen.add(node)
    return node


def internal_rows(rows: Iterable[tuple], internal: Iterable[str], at: int = 1) -> list[tuple]:
    """줄 가운데 `at` 번째 값이 내부 문서의 단위인 것만.

    조문 사이의 경로 질의는 닿은 단위를 모두 준다(외부 문서의 단위도). 내부 것만 남기기를 질의에 넣지 않는 까닭은 `di_queries` 머리말에 있다.
    """
    keep = internal if isinstance(internal, (set, frozenset)) else set(internal)
    return [r for r in rows if r[at] in keep]


def external_rows(rows: Iterable[tuple], internal: Iterable[str], at: int = 1) -> list[tuple]:
    """줄 가운데 `at` 번째 값이 내부 문서의 단위가 **아닌** 것만 — 요건을 외부 문서에 적힌 요건까지 따라간 줄을 고를 때(수치 정합 · 내부 불일치)."""
    drop = internal if isinstance(internal, (set, frozenset)) else set(internal)
    return [r for r in rows if r[at] not in drop]


def without_self(rows: Iterable[tuple], target_of: dict[str, str], at: int = 1) -> list[tuple]:
    """경로 질의의 줄(변경, 단위, …)에서 바뀐 단위 자신을 뺀다. target_of = 변경 → 바뀐 단위.

    서로 인용하는 조문은 고리를 이룬다(서식이 매뉴얼의 절을 근거로 삼고, 그 절이 서식을 가리킨다). 고리 위의 단위는 「기대는」 걸음과 「내려가는」 걸음만으로
    제 자신에게 돌아오므로 경로 질의가 그 단위 자신도 돌려준다 — 영향 받는 조문이 아니라 바뀐 조문 자신이다(`classify` 는 싣지 않는다).
    바뀐 단위가 외부 문서의 것이면 내부 것만 남길 때 함께 빠진다. 내부 문서의 단위가 바뀐 경우에는 여기서 빼야 `classify` 와 같아진다
    (`impact_of` 로 표적 하나를 준 답에서는 부르는 쪽이 표적을 뺀다).
    """
    return [r for r in rows if target_of.get(r[0]) != r[at]]


def below_rows(rows: Iterable[tuple], target_of: dict[str, str], parts: Iterable[tuple[str, str]], at: int = 1) -> list[tuple]:
    """`impact_below` 의 줄(변경, 단위, …)에서 바뀐 단위 자신과 그 아랫단위를 뺀다. target_of = 변경 → 바뀐 단위.

    윗단위는 「내려가는」 걸음만으로 제 아랫단위에 닿는다 — 그래서 질의는 바뀐 단위 자신과, 아랫단위가 있는 그 아랫단위도 돌려준다.
    바뀐 단위가 외부 문서의 것이면 내부 것만 남길 때 함께 빠지지만, 내부 문서의 단위가 바뀐 경우에는 여기서 빼야 `classify` 와 같아진다.
    """
    up = list(parts)
    same: dict[str, set[str]] = {}
    out = []
    for r in rows:
        t = target_of.get(r[0])
        if t is not None and t not in same:
            same[t] = {t, *descendants(t, up)}
        if t is None or r[at] not in same[t]:
            out.append(r)
    return out


def shared_basis(edges: Iterable[EdgeLike], internal: Iterable[str]) -> dict[str, int]:
    """외부 단위마다, 그것에 **스스로** 기대는 내부 단위의 수 — 한 조문에 내부 문서가 얼마나 몰려 기대는가(바뀌면 넓게 퍼지는 자리).

    윗단위에서 물려받은 관계는 세지 않는다(호마다 한 줄씩 늘어난다). 질의로 세지 않는 까닭은 `di_queries` 머리말에 있다.
    """
    own, inside = frozenset(O.LEAF_RELS), internal if isinstance(internal, (set, frozenset)) else set(internal)
    by: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        if e.rel in own and e.src in inside and e.dst not in inside:
            by[e.dst].add(e.src)
    return {u: len(xs) for u, xs in by.items()}


def count_by_owner(units: Iterable[str], parts: Iterable[tuple[str, str]], owner_of: dict[str, str], doc_of: dict[str, str],
                   approval_of: dict[str, str]) -> dict[tuple[str, str], int]:
    """영향 받는 단위를 (소관 부서, 승인 주체)로 묶어 센다(답 6) — 세는 것은 가장 윗단위다(조 · 매뉴얼의 큰 번호 · 서식).

    항 하나만 닿아도 고칠 것은 그 조다. 소관이나 승인 주체를 모르는 단위(외부 문서의 것)는 세지 않는다.
    owner_of = 단위 → 부서(`owners`), doc_of = 단위 → 문서(`units`), approval_of = 문서 → 승인 주체(`approvals`).
    """
    up = list(parts)
    out: dict[tuple[str, str], int] = defaultdict(int)
    for top in sorted({top_of(u, up) for u in units}):
        ou, body = owner_of.get(top), approval_of.get(doc_of.get(top, ""))
        if ou and body:
            out[(ou, body)] += 1
    return dict(out)


@dataclass(frozen=True)
class Impact:
    node: str
    hops: int
    grade: str                    # 반영 · 확인
    written_grade: str | None     # 적힌 관계(규칙이 뽑은 사실)만으로 닿을 때의 등급. None = LLM 이 읽어 낸 관계를 거쳐야만 닿는다
    path: tuple[Step, ...]        # 등급을 정한 길(반영이면 내용 · 정의 관계만의 길)
    below: bool = False           # 바뀐 단위 자신이 아니라 그 아랫단위에 기대어 닿았다(본문이 바뀐 경우에 함께 본다)

    @property
    def needs_llm(self) -> bool:
        return self.written_grade is None

    @property
    def container(self) -> bool:
        """바뀐 단위를 품은 윗단위다(「내려가는」 걸음만으로 닿았다, 단계 수 0) — 영향 받는 단위가 아니라 바뀐 조문 자신이다.

        경로 질의도 이것을 돌려준다. 바뀐 단위가 외부 문서의 것이면 내부 것만 남길 때 빠지고, 내부 문서의 단위가 바뀐 경우에는 이 표시로 가른다.
        """
        return self.hops == 0

    @property
    def inherited(self) -> bool:
        """스스로 기대는 것이 아니라 윗단위의 관계를 물려받아 닿았다 — 결과에서는 그 윗단위 아래의 세부로만 보인다."""
        return bool(self.path) and self.path[0].rel in O.INHERITED_RELS


def classify(target: str, edges: list[EdgeLike], parts: list[tuple[str, str]], *, include_below: bool = False) -> dict[str, Impact]:
    """바뀐 단위 하나의 영향 — 노드마다 단계 수 · 등급 · 출처(적힌 관계만으로 닿는가) · 길.

    include_below = 바뀐 단위의 아랫단위에 기대는 것도 넣는다(`below=True` 로 표시). 본문이 바뀐 개정에 쓴다.
    """
    def run(sources: list[str]) -> dict[str, Impact]:
        full = reach(sources, edges, parts)
        content = reach(sources, edges, parts, rels=CONTENT_RELS)
        w_full = reach(sources, edges, parts, allow_llm=False)
        w_content = reach(sources, edges, parts, rels=CONTENT_RELS, allow_llm=False)
        out = {}
        for n, hit in full.items():
            best = content.get(n, hit)
            written = GRADE_CONTENT if n in w_content else (GRADE_CITED if n in w_full else None)
            out[n] = Impact(n, best.hops, GRADE_CONTENT if n in content else GRADE_CITED, written, best.path)
        return out

    own = run([target])
    if not include_below:
        return own
    kids = descendants(target, parts)
    if not kids:
        return own
    skip = {target, *kids}
    for n, imp in run([target, *kids]).items():
        if n not in own and n not in skip:
            own[n] = Impact(imp.node, imp.hops, imp.grade, imp.written_grade, imp.path, below=True)
    return own
