"""문서 변경 영향도 분석 — 화면이 부르는 서비스(`app/routers/live.py`). 설계 `docs/design/10` 11절.

  space      문서 세트 하나의 첫 화면 — 그래프의 상태, 개정과 개정 조항, 예시 질문
  ask        질의 분석 — 질문이 어느 개정 조항에 관한 것인가
  compare    질문을 방식 하나로 실행한다(Select AI · AI Vector Search · RDF Graph 추론). 단계마다 tell 로 알리고 결과를 저장한다
  impact     영향 분석 실행        advice   개정안 생성        report   보고서(Markdown)
방식을 실행할 때마다 질의와 LLM 호출을 새로 한다 — 저장한 결과(DIA_RUN)는 다시 열어 볼 때만 쓴다.

질의 분석과 앞의 두 방식에 필요한 재료(조항의 이름과 글, 개정 조항)는 프로세스 안에 둔다(`context`). 그래프의 상태 · 만든 때 · 온톨로지 버전이 달라지면 다시 읽는다.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from app import di_advice as V
from app import di_analyze as A
from app import di_ask as K
from app import di_compare as C
from app import di_compare_score as S
from app import di_docs as X
from app import di_evidence as D
from app import di_graph as G
from app import di_impact as E
from app import di_nlsql as N
from app import di_onto as O
from app import di_paths as P
from app import di_report as W
from app import di_runs as R
from app import di_scenario as J
from app import di_store as T
from app import di_sync as Y
from app import di_vector as Z
from app.database import connect_standalone
from app.di_book import Book
from app.llm_client import ChatPool
from app.redact import redact

logger = logging.getLogger(__name__)

LLM = {"temperature": 0, "max_tokens": 12000}
LLM_TIMEOUT_MS = 60_000          # 보통 5~20초다. 답이 없으면 끊고 다시 묻는다
SECOND_AFTER = (8, 25)          # 초. 낮은 강도의 질문은 1~3초, 나머지는 5~20초다 — 그보다 오래 답이 없으면 하나 더 보낸다
FINDS = 3                        # 한꺼번에 실행할 벡터 검색과 생성된 SQL 의 수 — 풀(5개)을 다 쥐지 않는다
SQL_TIMEOUT_MS = 60_000          # 앱이 쓰지 않은 문장(LLM 이 만든 SQL, 화면에서 입력한 SPARQL)의 실행 제한
QUESTION_MAX = 400
FOCUS = "질문에 지정된 내규의 조항만 결과에 포함"
Tell = Callable[[dict], None]


class LiveError(Exception):
    """화면에 그대로 보여 줄 오류(400)."""


# ── 재료 ─────────────────────────────────────────────────────────────────────
@dataclass
class Context:
    row: T.GraphRow
    result: E.Result
    material: A.Material
    cards: list[C.Card]
    owner: str
    nodes: dict[int, str]
    at: dict[str, tuple[int, str]]             # 내규 조항의 이름 → (DOC_ID, ADDR)
    where: Z.Locator
    depth: int                                 # 조항 사이의 경로를 따라갈 걸음 수(그래프에서 잰 값)
    tag: tuple = field(default=())
    gisting: asyncio.Task | None = None        # 개정 조항의 요지를 만드는 작업

    @property
    def revisions(self) -> set[str]:
        return set(self.material.book.revisions)

    @property
    def book(self) -> Book:
        return self.material.book


_contexts: dict[str, Context] = {}
_locks: dict[str, asyncio.Lock] = {}
_writing: dict[str, asyncio.Lock] = {}         # 개정안 생성 — 문서 세트마다 한 번에 하나


def _tag(row: T.GraphRow) -> tuple:
    return row.status, row.built_at, row.onto_version, row.scn


@asynccontextmanager
async def limited() -> AsyncIterator:
    """풀 밖 접속 하나 — 앱이 쓰지 않은 문장을 실행 제한을 걸고 돌린다. 풀의 접속에는 제한이 없어 오래 도는 문장 하나가 접속을 붙잡는다."""
    conn = await connect_standalone(call_timeout_ms=SQL_TIMEOUT_MS)
    try:
        yield conn
    finally:
        await G._close(conn)


async def row(pool, key: str) -> T.GraphRow:
    """문서 세트의 줄 — 그래프의 상태. 없는 세트면 LiveError."""
    async with pool.acquire() as conn:
        try:
            return await T.graph_row(conn, key)
        except T.StoreError as e:
            raise LiveError("등록된 문서 세트가 없습니다") from e


async def context(pool, key: str) -> Context:
    tag = _tag(await row(pool, key))
    got = _contexts.get(key)
    if got and got.tag == tag:
        return got
    async with _locks.setdefault(key, asyncio.Lock()):             # 같은 화면이 동시에 여럿을 부른다 — 한 번만 읽는다
        got = _contexts.get(key)
        if got and got.tag == tag:
            return got
        try:
            result, m = await A.run(key)
        except A.AnalyzeError as e:
            raise LiveError(str(e)) from e
        async with pool.acquire() as conn:
            owner, nodes, at = await N.read_nodes(conn, key)
        got = Context(m.graph, result, m, C.cards(result.changes, m.book), owner, nodes, at, Z.Locator(m.book), P.path_depth(m.answers.edges, m.answers.rows["parts"]), _tag(m.graph))
        _contexts[key] = got
        return got


async def _make_gists(cards: Sequence[C.Card]) -> dict[str, str]:
    try:
        async with ChatPool(10, LLM, call_timeout_ms=LLM_TIMEOUT_MS, second_after=SECOND_AFTER) as chat:       # 질문 다섯 + 늦을 때 하나씩 더. 접속은 쓸 때만 열린다
            return await K.gists(cards, chat.ask)
    except Exception as e:      # 요지 없이도 질의 분석은 된다 — 조항의 글만 보고 고른다
        logger.warning("[live] 개정 조항의 요지를 만들지 못했다: %s", redact(str(e))[:300])
        return {}


async def _briefed(c: Context) -> list[C.Card]:
    """개정 조항들 — 요지를 붙여서. 요지는 질의 분석과, 자연어와 벡터 방식의 LLM 이 함께 읽는다."""
    gist = await asyncio.shield(_gists(c))                         # 이 요청이 끊겨도 만들던 것은 끝까지 만든다
    return [replace(x, gist=gist.get(x.node, "")) for x in c.cards]


def _gists(c: Context) -> asyncio.Task:
    """개정 조항마다의 요지를 한 번만 만든다(LLM, 10초 안팎) — 첫 화면이 미리 시작하고 질의 분석이 기다린다. 만들지 못했으면 다음에 다시 만든다."""
    old = c.gisting
    if old is None or old.done() and (old.cancelled() or not old.result()):
        c.gisting = asyncio.create_task(_make_gists(c.cards))
    return c.gisting


async def names(pool, key: str, nodes: Iterable[str]) -> dict[str, str]:
    """트리플과 SPARQL 의 결과에 함께 보일 이름. 그래프가 준비되지 않은 문서 세트면 빈 것 — 결과는 그대로 보인다."""
    try:
        c = await context(pool, key)
    except LiveError as e:
        logger.warning("[live] %s 의 이름을 읽지 못했다: %s", key, e)
        return {}
    return X.names(c.book, c.result.changes, nodes)


async def path_depth(pool, key: str, asked: int | None) -> int | None:
    """화면이 넘긴 경로 깊이를 지금 그래프에서 잰 깊이보다 얕지 않게 올린다 — 깊이가 모자라면 가장 먼 조항이 오류 없이 빠진다.

    asked 가 없으면 한도 없음(None) 그대로. 그래프를 읽지 못하면 받은 값을 쓴다(질의는 어차피 그 까닭으로 실패한다).
    """
    if asked is None:
        return None
    try:
        c = await context(pool, key)
    except LiveError as e:
        logger.warning("[live] %s 의 경로 깊이를 재지 못했다: %s", key, e)
        return asked
    return max(asked, c.depth)


async def infer_examples(pool, key: str) -> list[dict]:
    """추론 전후 비교의 질의 — 개정 조항은 문서 세트에서 고른다."""
    c = await context(pool, key)
    target = X.most_cited(c.result.changes, c.material.answers.edges)
    return X.infer_examples(target, c.book.name(target) if target else "")


async def infer(pool, key: str, index: int) -> dict:
    """추론 전후 비교 하나를 실행한다(실행 제한 60초) — 결과와 내부 이름의 조항 이름."""
    asked = next((x for x in await infer_examples(pool, key) if x["index"] == index), None)
    if asked is None:
        raise LiveError("질의를 찾을 수 없습니다")
    sp = Y.space_of(await row(pool, key))
    async with limited() as conn:
        got = await X.infer(conn, sp, asked)
    return {**got, "names": await names(pool, key, (c["t"] for side in ("plain", "inferred") for r in got[side].get("rows", ()) for c in r))}


def _pick(cards: Iterable[C.Card], nodes: Sequence[str]) -> list[C.Card]:
    chosen = [x for x in cards if x.node in set(nodes)]
    if not chosen:
        raise LiveError("분석할 개정 조항을 선택하세요")
    return chosen


def _card(card: C.Card, book: Book, changes: Sequence[E.Change]) -> dict:
    u, mine = book.unit(card.node), [c for c in changes if c.key in set(card.changes)]
    return {"node": card.node, "name": book.name(card.node, new=True), "doc": u.doc, "doc_title": card.doc, "label": card.label, "title": card.title, "changes": card.changes,
            "revisions": list(dict.fromkeys(c.revision for c in mine)), "aspects": list(dict.fromkeys(O.label_of(a) for c in mine for a in c.aspects)),
            "types": list(dict.fromkeys(W.CHANGE_TYPES[t] for r in card.rows for t in r["types"])), "text": card.text,
            "rows": [{**r, "types": [W.CHANGE_TYPES[t] for t in r["types"]], "name": book.name(r["unit"], new=True),
                      "heads": W.headlines(book, r["unit"], [c for c in mine if c.unit == r["unit"]])} for r in card.rows]}


# ── 첫 화면 ──────────────────────────────────────────────────────────────────
async def space(pool, key: str) -> dict:
    """문서 세트의 상태와 고를 것. 그래프가 없거나 만드는 중이면 ready 가 거짓이고 까닭을 싣는다."""
    g = await row(pool, key)
    async with pool.acquire() as conn:
        out = {"space": {"key": g.key, "label": g.label}, "graph": {"status": g.status, "built_at": g.built_at, "note": g.note, "running_for": g.running_for, "llm": g.llm},
               "questions": await J.questions(conn, key), "truth": await J.truth(conn, key) is not None, "vectors": sum(r["vec_doc_id"] is not None for r in await Z.linked(conn, key)),
               "profile": N.S.profile_name(key),                                 # Select AI 프로필 — NL2SQL 메뉴로 넘어갈 때 고른다
               "runs": {k: r.head() if (r := await R.latest(conn, key, kind)) else None for k, kind in (("impact", R.IMPACT), ("advice", R.ADVICE))}}
    try:
        c = await context(pool, key)
    except LiveError as e:
        return {**out, "ready": False, "reason": str(e), "cautions": [], "revisions": [], "cards": [], "methods": C.METHODS}
    _gists(c)
    v = W.view(c.result, c.book)
    return {**out, "ready": True, "reason": "", "cautions": v["cautions"], "revisions": v["revisions"], "cards": [_card(x, c.book, c.result.changes) for x in c.cards], "methods": C.METHODS, "articles": len(Z.tops_of(c.book))}


# ── 세 방식 비교 ─────────────────────────────────────────────────────────────
def _question(text: str) -> str:
    text = " ".join((text or "").split())
    if not text:
        raise LiveError("질문을 입력하세요")
    if len(text) > QUESTION_MAX:
        raise LiveError(f"질문은 {QUESTION_MAX}자까지 입력할 수 있습니다")
    return text


def _doc_names(docs: Iterable[str], book: Book) -> list[dict]:
    return [{"code": d, "title": book.docs[d].title} for d in docs]


async def ask(pool, key: str, question: str) -> dict:
    question = _question(question)
    c = await context(pool, key)
    cards = await _briefed(c)
    rules = {d.code: d.title for d in sorted(c.book.docs.values(), key=lambda d: d.code) if d.internal}
    async with ChatPool(10, LLM, call_timeout_ms=LLM_TIMEOUT_MS, second_after=SECOND_AFTER) as chat:
        got = await K.understand(question, cards, chat.ask, rules)
    return {**got.view(), "docs": _doc_names(got.docs, c.book)}


def _focus(answer: C.Answer, docs: set[str], book: Book) -> C.Answer:
    """대상 내규의 조항만 남긴 답. 조회된 조항(found)과 앞의 단계는 실행한 그대로 두고, 무엇을 걸렀는지를 단계로 남긴다."""
    if docs:
        kept = [p for p in answer.picks if book.unit(p.node).doc in docs]
        answer.steps = [*answer.steps, {"key": "focus", "label": "대상 내규 필터", "ms": 0, "detail": f"선정 조항 {len(answer.picks)}건 중 {len(kept)}건", "how": FOCUS}]
        answer.picks, answer.near = kept, [p for p in answer.near if book.unit(p.node).doc in docs]
    return answer


def _group(group: dict | None, docs: set[str], book: Book) -> dict | None:
    """정답표도 대상 내규의 조항만 — 세 방식에 같은 잣대를 쓴다."""
    if not group or not docs:
        return group
    here = lambda n: book.unit(f"d:{n}").doc in docs      # noqa: E731
    return {**group, **{k: {n: x for n, x in group.get(k, {}).items() if here(n)} for k in (C.FIX, C.CHECK)}, "ok": {"nodes": [n for n in group.get("ok", {}).get("nodes", []) if here(n)]}}


async def compare(pool, key: str, *, method: str, question: str, cards: Sequence[str], kind: str = "fix", docs: Sequence[str] = (), near_run: int | None = None, asked: dict | None = None,
                  tell: Tell | None = None) -> dict:
    """질문을 방식 하나로. Select AI 는 질문 원문만 받는다 — cards, kind, docs, asked 를 쓰지 않는다.
    벡터와 RDF 는 질의 분석이 고른 개정 조항(cards)마다 함께 돌린다. docs = 대상 내규(비우면 내규 전체) — 답과 정답 대조를 그 내규로 좁힌다.
    asked = 앞서 한 질의 분석의 {ms, calls, cards} — 저장한 결과를 다시 열 때도 그 단계를 보일 수 있게 함께 남긴다."""
    if method not in C.METHODS:
        raise LiveError(f"지원하지 않는 방식입니다: {method}")
    question, kind = _question(question), kind if kind in K.KINDS else "fix"
    c, t0 = await context(pool, key), time.time()
    if method == C.NLP:
        cards, docs, asked, kind = [], K.spoken(question, {d.code: d.title for d in c.book.docs.values() if d.internal}), None, ""
    chosen, table, text = _pick(c.cards, cards) if method != C.NLP else [], None, ""
    only = {d for d in docs if d in c.book.docs and c.book.docs[d].internal}
    seen = lambda d: {**d, "picks": [p for p in d["picks"] if c.book.unit(p["node"]).doc in only]} if only and d.get("picks") else d      # noqa: E731
    told = lambda card: (lambda d: tell({"card": card.node, **seen(d)})) if tell else None      # noqa: E731
    if method == C.ONTOLOGY:
        answers, text, table = await _ontology(pool, key, c, chosen, kind, only, near_run, tell)
    elif method == C.NLP:
        async with ChatPool(12, LLM, call_timeout_ms=LLM_TIMEOUT_MS, second_after=SECOND_AFTER) as chat:
            answers = await C.nlp(question, c.cards, c.book, chat.ask, N.NlSql(key, c.owner, chat.ask, limited, c.nodes, c.at), tell=(lambda d: tell({"card": "", **d})) if tell else None)
        chosen = [x for x in c.cards if x.node in {a.card for a in answers}]
        text, answers[0].text = answers[0].text, ""
    else:
        chosen = _pick(await _briefed(c), cards)
        async with ChatPool(min(24, max(8, 3 * len(chosen))), LLM, call_timeout_ms=LLM_TIMEOUT_MS, second_after=SECOND_AFTER) as chat:       # 연관 조항의 판정은 개정 대상마다 하나 — 접속은 쓸 때만 열린다. 개정 조항이 28개여도 24까지(그 이상은 GenAI 의 요청 한도에서 멈춘다)
            gate = asyncio.Semaphore(FINDS)

            async def find(queries):
                async with gate, pool.acquire() as conn:
                    return await Z.search(conn, key, queries, c.where)

            answers = list(await asyncio.gather(*(C.vector(x, c.book, chat.ask, find, question=question, tell=told(x)) for x in chosen)))
        answers = [_focus(a, only, c.book) for a in answers]
    ms, failed = int((time.time() - t0) * 1000), sum(bool(a.error) for a in answers)
    async with pool.acquire() as conn:
        truth = await J.truth(conn, key)
        groups = S.groups(truth) if truth else {}
        known = {x.node: x for x in chosen}
        mine = {x: _group(groups.get(x), only, c.book) for x in known}
        if method == C.NLP:                                    # 질문 하나의 답을 개정 조항마다 나눈 것 — 다른 개정 조항의 정답을 골랐다고 틀린 것으로 세지 않는다
            every = {n for x in known if groups.get(x) for k in (C.FIX, C.CHECK) for n in groups[x].get(k, {})}
            mine = {x: g and {**g, "ok": {"nodes": [*g.get("ok", {}).get("nodes", []), *(every - {*g[C.FIX], *g.get(C.CHECK, {})})]}} for x, g in mine.items()}
        views = [{**C.view(a, known.get(a.card), c.book), "score": J.score(a, mine.get(a.card))} for a in answers]
        listed = {n for a in views if a["score"] for k in ("fix", "check", "wrong", "missed_fix", "missed_check") for n in a["score"][k]}       # 정답표에만 있는 조항도 화면이 이름으로 보인다
        out = {"question": question, "kind": kind, "kind_label": K.KINDS.get(kind, ""), "method": method, "method_label": C.METHODS[method], "cards": [x.node for x in chosen], "docs": _doc_names(sorted(only), c.book), "text": text, "table": table,
               "answers": views, "names": {n: {"name": c.book.name(n), "title": c.book.unit(n).title} for n in sorted(listed) if n in c.book.units}, "calls": sum(a.calls for a in answers), "elapsed_ms": ms}
        if asked:
            out["asked"] = {"ms": max(0, asked.get("ms") or 0), "calls": max(0, asked.get("calls") or 0), "cards": [x.node for x in c.cards if x.node in set(asked.get("cards") or [])]}
        status = "ERROR" if failed == len(answers) and not any(a.picks for a in answers) else "PARTIAL" if failed else "OK"
        run_id = await R.save(conn, key, R.COMPARE, out, method=method, question=question, subject=out["cards"], status=status, elapsed_ms=ms, graph_built_at=c.row.built_at)
        await conn.commit()
    return {**out, "run_id": run_id, "status": status}


async def _ontology(pool, key: str, c: Context, chosen: list[C.Card], kind: str, docs: set[str], near_run: int | None, tell: Tell | None) -> tuple[list[C.Answer], str, dict | None]:
    mine = {k for x in chosen for k in x.changes}
    sp = Y.space_of(c.row)
    extra = D.extra([x for x in c.result.changes if x.key in mine], sp.iri, c.depth)
    if tell:
        tell({"card": "", "key": "graph", "label": "SPARQL 실행", "status": "running"})
    try:
        m = await A.gather(key, extra=extra)
    except A.AnalyzeError as e:
        raise LiveError(str(e)) from e
    t0 = time.time()
    result = E.analyze(m.answers, m.book)
    analyze_ms = int((time.time() - t0) * 1000)
    advices, _ = await _drafts(pool, key, m.answers, m.book, m.graph.built_at, result)
    looked = None
    if near_run:
        async with pool.acquire() as conn:
            looked = await R.read(conn, key, near_run)
    near = {a["card"]: C.Answer(C.VECTOR, a["card"], [C.Pick(p["node"], p["action"], p["why"], p["change"], similarity=p["similarity"]) for p in a["picks"]])
            for a in (looked.payload["answers"] if looked and looked.method == C.VECTOR else [])}
    shared = m.elapsed_ms + analyze_ms
    answers = [_focus(C.ontology(x, result, m.book, advices, near.get(x.node), shared_ms=shared,
                                 steps=D.steps(m.queries, m.answers.rows, result, set(x.changes), m.book, gather_ms=m.elapsed_ms, analyze_ms=analyze_ms, workers=A.WORKERS, kind=kind)), docs, m.book)
               for x in chosen]
    text, table = K.compose(kind, chosen, answers, result, m.book, m.answers.rows.get(D.AFTER, []), sorted(docs))
    if tell:
        for x, a in zip(chosen, answers, strict=True):
            for s in a.steps:
                tell({"card": x.node, **s, "status": "done"})
    return answers, text, table


# ── 영향 분석 ────────────────────────────────────────────────────────────────
def _scope(run: R.Run, book: Book) -> set[str]:
    """그 실행이 본 개정 — 고르지 않았으면 그래프에 반영된 개정 전부. 개정안은 만들 때 본 개정을 결과에 적어 둔다(subject 는 고른 조항이다)."""
    return set((run.payload or {}).get("revisions", []) if run.kind == R.ADVICE else run.subject) or set(book.revisions)


async def impact(pool, key: str, revisions: Sequence[str] = ()) -> dict:
    """영향 분석을 실행하고 저장한다."""
    await row(pool, key)
    t0 = time.time()
    try:
        result, m = await A.run(key, list(revisions) or None)
    except A.AnalyzeError as e:
        raise LiveError(str(e)) from e
    ms = int((time.time() - t0) * 1000)
    if set(revisions) >= set(m.book.revisions):
        revisions = ()                                                          # 전부 고른 것은 고르지 않은 것과 같다
    view = {**W.view(result, m.book), "queries": [{"key": q["key"], "title": q["title"], "count": q["count"], "ms": q["elapsed_ms"]} for q in m.queries]}
    async with pool.acquire() as conn:
        run_id = await R.save(conn, key, R.IMPACT, view, subject=revisions, elapsed_ms=ms, graph_built_at=m.graph.built_at)
        await conn.commit()
        run = await R.read(conn, key, run_id)
    return {"run": run.head(), "view": view, "outdated": False, **await _advice(pool, key, m.graph.built_at, run)}


async def last_impact(pool, key: str) -> dict:
    """마지막으로 실행한 결과. 없으면 run 이 비었다."""
    g = await row(pool, key)
    async with pool.acquire() as conn:
        run = await R.latest(conn, key, R.IMPACT)
    return {"run": run.head() if run else None, "view": run.payload if run else None, "outdated": bool(run) and run.graph_built_at != g.built_at, **await _advice(pool, key, g.built_at, run)}


def _load(run: R.Run) -> V.Advices:
    """저장한 개정안 — 쓴 때를 적어 두지 않은 것은 그 실행의 때."""
    out = V.load(run.payload)
    for a in out.by_node.values():
        a.made_at = a.made_at or run.created_at
    return out


async def _drafts(pool, key: str, answers: E.Answers, book: Book, built_at: str, result: E.Result) -> tuple[V.Advices, R.Run | None]:
    """저장된 개정안 가운데 이 분석에 그대로 맞는 것(`di_advice.usable`) — 같은 그래프에서 만든 실행을 새것부터 보고, 정비할 조가 다 찰 때까지 조마다 가장 나중 것을 모은다.
    고른 개정이 달라도 고칠 까닭이 같으면 같은 개정안이다. 둘째 값 = 그것이 든 가장 나중 실행(맞는 것이 없으면 None)."""
    todo, kept, source, made = {i.node for i in result.items if i.action in E.TO_DO}, V.Advices(), None, {}
    async with pool.acquire() as conn:
        for head in [r for r in await R.listing(conn, key, R.ADVICE) if r.graph_built_at == built_at]:
            if (run := await R.read(conn, key, head.run_id)) is None:
                continue
            scope = frozenset(_scope(run, book))
            if scope not in made:
                made[scope] = E.analyze(answers, book, scope)
            if (got := V.without(V.usable(_load(run), made[scope], result, book), kept.by_node, book)).by_node:
                source = source or run
                kept = V.Advices(kept.by_node | got.by_node, kept.ripples + got.ripples, source.elapsed_ms, kept.linked | got.linked)
            if todo <= set(kept.by_node):
                break
    return kept, source


async def _advice(pool, key: str, built_at: str, seen: R.Run | None) -> dict:
    """화면에 있는 영향 분석(seen)의 개정안 — 이름을 붙여야 해서 조항의 정보가 있을 때만. 지금 그래프에서 만든 것이 하나도 없으면 마지막에 만든 것을 낡은 것(outdated)으로 보인다."""
    async with pool.acquire() as conn:
        last = await R.latest(conn, key, R.ADVICE)
    if last is None:
        return {"advice": None, "advice_run": None}
    try:
        c = await context(pool, key)
    except LiveError as e:
        logger.info("[di] 개정안을 붙이지 못했다: %s", e)
        return {"advice": None, "advice_run": {**last.head(), "outdated": last.graph_built_at != built_at}}
    if last.graph_built_at != built_at:
        return {"advice": W.advice_view(_load(last), c.book), "advice_run": {**last.head(), "outdated": True}}
    kept, run = await _drafts(pool, key, c.material.answers, c.book, built_at, _seen(c, seen)[1])
    return {"advice": W.advice_view(kept, c.book) if run else None, "advice_run": {**run.head(), "outdated": False} if run else None}


def _seen(c: Context, run: R.Run | None) -> tuple[set[str], E.Result]:
    """그 영향 분석이 본 개정과, 지금 그래프에서의 그 결과. 분석한 적이 없거나 그 개정이 지금은 없으면 전부."""
    scope = (_scope(run, c.book) & c.revisions if run else set()) or c.revisions
    return scope, c.result if scope == c.revisions else E.analyze(c.material.answers, c.book, scope)


async def advice(pool, key: str, nodes: Sequence[str] = (), tell: Tell | None = None) -> dict:
    """개정안 생성 — 마지막 영향 분석의 정비 대상 조 전부, 또는 고른 조만. 고른 조만 쓸 때 나머지는 앞서 만든 것을 잇고(`_drafts`), 먼저 써야 하는 상위 조의 개정안이 없으면
    그것부터 쓴다. 한 번에 하나만 돈다: 겹치면 나중 것이 앞의 것을 덮는다."""
    async with _writing.setdefault(key, asyncio.Lock()):
        c, t0 = await context(pool, key), time.time()
        async with pool.acquire() as conn:
            seen, docs = await R.latest(conn, key, R.IMPACT), await T.read_docs(conn, key)
        scope, result = _seen(c, seen)
        todo = [i.node for i in result.items if i.action in E.TO_DO]
        if unknown := [n for n in nodes if n not in {i.node for i in result.items}]:
            raise LiveError(f"정비 목록에 없는 조항입니다: {', '.join(c.book.name(n) for n in unknown)}")
        prior, wanted = None, None
        if nodes:
            kept, _ = await _drafts(pool, key, c.material.answers, c.book, c.row.built_at, result)
            first = V.before(result, c.book, nodes) - set(kept.by_node)
            prior = V.without(kept, nodes, c.book)
            wanted = [n for n in todo if n in first or n in nodes]                # 연동 개정(정비 대상이 아닌 조)은 상위 조의 개정안에서 다시 찾는다
        on_step = (lambda node, state: tell({"node": node, "name": c.book.name(node, title=True), "state": state})) if tell else None
        if tell:
            tell({"todo": [{"node": n, "name": c.book.name(n, title=True)} for n in (dict.fromkeys([*(wanted or []), *nodes]) if nodes else todo)]})
        async with ChatPool(12, LLM, call_timeout_ms=90_000, second_after=SECOND_AFTER) as chat:
            got = await V.write(result, c.material.answers, c.book, docs, chat.ask, nodes=wanted, on_step=on_step, prior=prior)
        ms, failed, now = int((time.time() - t0) * 1000), sum(bool(a.failed) for a in got.by_node.values()), datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        for a in got.by_node.values():
            a.made_at = a.made_at or now
        async with pool.acquire() as conn:
            await R.save(conn, key, R.ADVICE, {**got.dump(), "revisions": [] if scope == c.revisions else sorted(scope)}, subject=nodes, status="PARTIAL" if failed else "OK", elapsed_ms=ms,
                         graph_built_at=c.row.built_at)
            await conn.commit()
    return await _advice(pool, key, c.row.built_at, seen)


async def report(pool, key: str) -> str:
    """마지막 영향 분석과 개정안으로 만든 보고서(Markdown)."""
    got = await last_impact(pool, key)
    if got["view"] is None:
        raise LiveError("영향도 분석을 먼저 실행하세요")
    notes = ["분석 이후 RDF 그래프가 변경됨 — 영향도 분석 재실행 필요"] if got["outdated"] else []
    if got["advice"] and got["advice_run"]["outdated"]:
        notes.append("개정안은 다른 분석 결과를 기준으로 생성됨 — 개정안 재생성 필요")
    if got["advice"] and (left := sum(i["action"] in E.TO_DO and i["node"] not in got["advice"]["items"] for i in got["view"]["items"])):
        notes.append(f"개정안 미생성 {left}건")
    return W.markdown(got["view"], got["advice"], notes)
