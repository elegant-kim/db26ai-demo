"""문서 변경 영향도 분석 — 「RDF Graph 추론」 방식의 과정: 실행한 SPARQL 과 그 리턴 결과, 영향 경로 탐색, 조치 판정. 설계 `docs/design/10` 11.2.

분석 한 번은 질의 스물 몇 개를 나눠 묻는다(`di_analyze.gather`). 그 가운데 **고른 개정 조항의 판정에 실제로 쓰인 것**만 앞에 놓고, 리턴 결과는 그 조항의 행만 남긴다
(`count` 는 질의가 돌려준 행 전부의 수다). 값은 질의가 준 그대로이고, 이름만 사람이 읽는 것으로 바꾼다 — 칸마다 {"t": 글, "n": 조항(누르면 상세)}.

  extra(개정 조항들)   분석에 더해 그 조항만 묻는 질의 둘 — 영향 범위(프로퍼티 경로), 개정 후 기준 수치
  steps(…)            과정의 단계 셋(`Answer.steps` 의 모양)
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Sequence

from app import di_impact as E
from app import di_onto as O
from app import di_queries as Q
from app import di_report as W
from app.di_book import Book

SCOPE, AFTER = "impact_scope", "value_after"
Cell = dict

HOW = {
    "graph": "추론 그래프를 포함한 그래프 컬렉션에 SPARQL(SEM_MATCH)을 실행. 관계, 기준 수치, 변경 이벤트를 조회하고 질의 안에서 비교와 계산을 수행",
    "path": "추론된 1단계 관계를 너비 우선으로 탐색해 조항마다 최단 경로와 관계별 근거를 산출",
    "judge": "관계 유형, 개정 유형, 기준 수치 판정에 규칙을 적용해 조치를 결정. LLM 호출 없음",
}


# ── 그 조항만 묻는 질의 ──────────────────────────────────────────────────────
def extra(changes: Iterable[E.Change], iri: Callable[[str], str], depth: int | None) -> list[Q.Query]:
    """고른 개정 조항의 변경만 묻는 질의. 번호만 바뀐 것은 여러 단계로 퍼지지 않아 영향 범위를 묻지 않는다."""
    rows = list(changes)
    spread = [iri(c.key.removeprefix("d:")) for c in rows if c.type != "Renumbered"]
    values = [iri(c.key.removeprefix("d:")) for c in rows if "ValueChanged" in c.aspects]
    out = []
    if spread:
        q = Q.QUERIES["impact"]
        out.append(Q.Query(SCOPE, "", "영향 범위", Q.for_change(q, " ".join(spread)), depth=depth, how=q.how))
    if values:
        out.append(Q.value_after(" ".join(values), key=AFTER))
    return out


# ── 리턴 결과 ────────────────────────────────────────────────────────────────
class _Show:
    """질의의 행을 화면의 칸으로."""

    def __init__(self, book: Book):
        self.book = book

    def unit(self, n: str, new: bool = False) -> Cell:
        return {"t": self.book.name(n, new=new), "n": n}

    def req(self, n: str) -> Cell:
        q = self.book.reqs.get(n)
        return {"t": (q.label or q.text) if q else n.removeprefix("d:"), "n": q.unit if q else ""}

    def term(self, n: str) -> Cell:
        t = self.book.terms.get(n)
        return {"t": t.label if t else n.removeprefix("d:"), "n": t.unit if t else ""}

    def doc(self, n: str) -> Cell:
        d = self.book.docs.get(n.removeprefix("d:"))
        return {"t": d.title if d else n.removeprefix("d:")}

    @staticmethod
    def amount(value: str, unit: str) -> Cell:
        return {"t": E.amount(value, unit) if value else ""}

    @staticmethod
    def label(name: str) -> Cell:
        return {"t": O.label_of(name.lstrip(":"))}

    @staticmethod
    def rel(name: str) -> Cell:
        return {"t": W.REL_NAMES.get(name.lstrip(":"), name.lstrip(":"))}

    @staticmethod
    def text(v: str) -> Cell:
        return {"t": v}


# 질의마다의 칸 — (제목, 행에서 칸을 만드는 함수). 행의 차례는 질의의 SELECT 절 그대로다
_COLUMNS: dict[str, list[tuple[str, Callable[[_Show, tuple], Cell]]]] = {
    SCOPE: [("내규 조항", lambda s, r: s.unit(r[0])), ("단계", lambda s, r: s.text(str(r[1]))), ("연결 유형", lambda s, r: s.text(r[2]))],      # `_scope_rows` 의 행
    AFTER: [("내규 조항", lambda s, r: s.unit(r[1])), ("현행", lambda s, r: s.amount(r[2], r[7])), ("외부 기준(개정 전)", lambda s, r: s.amount(r[3], r[7])),
            ("외부 기준(개정 후)", lambda s, r: s.amount(r[4], r[7])), ("내부 기한", lambda s, r: s.amount(r[5], r[7])), ("개정 후 기준", lambda s, r: s.amount(r[6], r[7]))],
    "value_impact": [("내규 조항", lambda s, r: s.unit(r[2])), ("요건", lambda s, r: s.req(r[1])), ("현행", lambda s, r: s.amount(r[3], r[4])), ("비교 방향", lambda s, r: s.label(r[8])),
                     ("개정 기준", lambda s, r: s.amount(r[6], r[7])), ("판정", lambda s, r: s.text(r[9]))],
    "value_check": [("내규 요건", lambda s, r: s.req(r[0])), ("현행", lambda s, r: s.amount(r[1], r[2])), ("상위 조항", lambda s, r: s.unit(r[8])), ("상위 기준", lambda s, r: s.amount(r[4], r[5])),
                    ("판정", lambda s, r: s.text(r[7]))],
    "deferred": [("내규 조항", lambda s, r: s.unit(r[2])), ("요건", lambda s, r: s.req(r[1])), ("외부 요건", lambda s, r: s.req(r[3]))],
    "renumbered_cited": [("내규 조항", lambda s, r: s.unit(r[1])), ("관계", lambda s, r: s.rel(r[2])), ("인용 번호(개정 전)", lambda s, r: s.text(r[4])), ("개정 후", lambda s, r: s.text(r[5]))],
    "term_renamed": [("내규 조항", lambda s, r: s.unit(r[1])), ("명칭(개정 전)", lambda s, r: s.text(r[2])), ("개정 후", lambda s, r: s.text(r[3]))],
    "term_adopters": [("내규 조항", lambda s, r: s.unit(r[1])), ("내규 용어", lambda s, r: s.term(r[2])), ("외부 용어", lambda s, r: s.term(r[3]))],
    "term_users": [("내규 조항", lambda s, r: s.unit(r[1])), ("사용 용어", lambda s, r: s.term(r[2])), ("개정 용어", lambda s, r: s.term(r[3]))],
    "gap": [("신설 의무", lambda s, r: s.req(r[1])), ("개정 조항", lambda s, r: s.unit(r[2], new=True))],
    "covered": [("신설 의무", lambda s, r: s.req(r[3])), ("내규 조항", lambda s, r: s.unit(r[2])), ("내규 요건", lambda s, r: s.req(r[1]))],
    "added_basis": [("개정 조항", lambda s, r: s.unit(r[1], new=True)), ("관계", lambda s, r: s.rel(r[2])), ("참조 조항", lambda s, r: s.unit(r[3]))],
    "approvals": [("문서", lambda s, r: s.doc(r[0])), ("승인권자", lambda s, r: s.label(r[1]))],
}
# 사유의 종류 → 그 판정을 낸 질의
_BY_KIND = {"value": "value_impact", "deferred": "deferred", "number": "renumbered_cited", "term_name": "term_renamed", "term": "term_adopters", "term_use": "term_users",
            "gap": "gap", "covered": "covered", "restricted": "added_basis", "supplemented": "added_basis", "mentioned": "added_basis"}
_ORDER = (SCOPE, AFTER, "value_impact", "renumbered_cited", "gap", "covered", "added_basis", "term_adopters", "term_renamed", "term_users", "deferred", "value_check", "approvals")
_BY_ASK = {"order": ("approvals",), "conflict": ("value_check",)}       # 질문의 종류 → 함께 보일 질의
_SHOWN = {SCOPE: "내규 조항만, 중복 제거", "value_check": "불일치만", "approvals": "정비 대상 문서만"}      # 리턴된 행 가운데 표에 보이는 것. 나머지 질의는 선택한 개정 조항의 행만


def queries(ran: Sequence[dict], rows: dict[str, list[tuple]], result: E.Result, mine: set[str], book: Book, kind: str = "fix") -> list[dict]:
    """고른 개정 조항의 판정에 쓰인 질의 — {key, title, how, sparql, sql, ms, count(리턴된 행), filter(표가 그보다 적을 때 무엇만 보이나), columns, rows}."""
    kinds = {f.kind for i in result.items for f in i.findings if mine & set(f.changes)}
    want = {SCOPE, AFTER, *(k for x, k in _BY_KIND.items() if x in kinds), *_BY_ASK.get(kind, ())}
    show, meta = _Show(book), {q["key"]: q for q in ran}
    bad = {(c.lower["requirement"], c.upper["requirement"]) for c in result.conflicts}
    todo_docs = {f"d:{book.unit(i.node).doc}" for i in result.items if i.action in E.TO_DO}
    out = []
    for key in _ORDER:
        if key not in want or key not in meta:
            continue
        got = rows.get(key, [])
        if key == "value_check":                                   # 어긋나 있는 것만
            got = [r for r in got if (r[0], r[3]) in bad]
        elif key == "approvals":
            got = [r for r in got if r[0] in todo_docs]
        else:
            got = [r for r in got if r[0] in mine]
        if key == "value_impact":
            got = [r for r in got if r[2] in book.units and (d := book.doc_of(r[2])) and d.internal]
        q, cols = meta[key], _COLUMNS[key]
        if key == SCOPE:
            got = _scope_rows(got, result, mine, book)
        lines = [[f(show, r) for _, f in cols] for r in got]
        lines = [list(x) for x in dict.fromkeys(tuple(tuple(c.items()) for c in ln) for ln in lines)]      # 같은 행은 한 번(변경이 둘이면 같은 조항이 두 번 온다)
        out.append({"key": key, "title": q["title"], "how": q["how"], "sparql": Q.pretty(q["sparql"]), "sql": q["sql"], "ms": q["elapsed_ms"], "count": q["count"],
                    "filter": _SHOWN.get(key, "선택한 개정 조항만") if len(lines) != q["count"] else "", "columns": [t for t, _ in cols], "rows": [[dict(c) for c in ln] for ln in lines]})
    return out


def _nearest(result: E.Result, mine: Iterable[str]) -> dict[str, dict]:
    """고른 변경이 닿은 조항마다 가장 가까운 길 하나 — 단계가 같으면 연결 유형의 차례, LLM 추출 관계를 거치지 않는 쪽."""
    order = {k: i for i, k in enumerate(E.LINKS)}
    near = lambda r: (r["hops"], order[r["link"]], bool(r.get("ai")))      # noqa: E731
    best: dict[str, dict] = {}
    for c in sorted(mine):
        for n, r in result.reach.get(c, {}).items():
            if n not in best or near(r) < near(best[n]):
                best[n] = r
    return best


def _scope_rows(got: list[tuple], result: E.Result, mine: set[str], book: Book) -> list[tuple]:
    """영향 범위의 조항마다 단계 수와 연결 유형 — 같은 조항이 변경 여럿에서 오면 가까운 쪽. 외부 조항과 바뀐 조항 자신은 뺀다."""
    best = _nearest(result, mine)
    nodes = dict.fromkeys(r[1] for r in got if r[1] in best)
    return sorted(((n, best[n]["hops"], E.LINKS[best[n]["link"]]) for n in nodes), key=lambda r: (r[1], book.unit(r[0]).doc, book.unit(r[0]).seq))


# ── 단계 ─────────────────────────────────────────────────────────────────────
def steps(ran: Sequence[dict], rows: dict[str, list[tuple]], result: E.Result, mine: set[str], book: Book, *, gather_ms: int, analyze_ms: int, workers: int, kind: str = "fix") -> list[dict]:
    used = queries(ran, rows, result, mine, book, kind)
    reached = _nearest(result, mine)
    hops = Counter(r["hops"] for r in reached.values())
    done = Counter()
    for i in result.items:
        fs = [f for f in i.findings if mine & set(f.changes)]
        if fs:
            done[min((f.action for f in fs), key=E.WEIGHT.get)] += 1
    return [
        {"key": "graph", "label": "SPARQL 실행", "ms": gather_ms, "detail": f"{len(ran)}건을 {workers}개 세션에서 병렬 실행, {sum(q['count'] for q in ran):,}행 리턴", "how": HOW["graph"], "queries": used,
         "all": [{"key": q["key"], "title": q["title"], "ms": q["elapsed_ms"], "count": q["count"]} for q in ran]},
        {"key": "path", "label": "영향 경로 탐색", "ms": analyze_ms, "how": HOW["path"],
         "detail": f"영향 조항 {len(reached)}건" + (f" — {', '.join(f'{h}단계 {n}건' for h, n in sorted(hops.items()))}" if hops else "") + f", 내용으로 판단한 관계 경유 {sum(bool(r.get('ai')) for r in reached.values())}건"},
        {"key": "judge", "label": "조치 판정", "ms": 0, "how": HOW["judge"], "detail": ", ".join(f"{lab} {done[a]}건" for a, lab in E.ACTIONS.items() if done[a]) or "해당 조항 없음"},
    ]
