"""문서 변경 영향도 분석 — 추출한 것과 개정판 비교의 결과를 테이블(`DIA_*`)에 저장하고 읽기(`app/di_store.py`). 앞의 것은 DB 없이, 뒤의 것은 실제 DB 에서(10초쯤).

DB 테스트는 **테스트 전용 문서 세트 `pytest_store`** 만 만들고 지운다 — Mac 과 운영이 같은 DB 라 다른 세트는 건드리지 않고, 끝에 그 줄 수가 그대로인지도 본다.
한 번의 흐름(`_scenario`)을 돌려 결과를 모아 두고 테스트마다 그 결과를 본다(DB 를 여러 번 채우지 않게).

지키는 것: ① 표본 원고에서 추출한 것을 넣고 다시 읽으면 똑같다(조문 트리 · 인용 · 용어 · 쓰임 · 요건 · 역할과 범위), 테이블의 글로 다시 추출해도 같다
② 두 번 넣어도 줄이 늘지 않고 용어와 요건의 번호가 그대로다 ③ 다시 추출해도 LLM · 사람이 넣은 것은 남고, 사람이 뺀 것은 되살아나지 않는다
④ 조문 ID 는 비교를 저장해야 정해지고(aligned), 저장한 ID 와 변경 이벤트를 읽으면 똑같다. 다시 비교해도 사람이 넣은 시행일과 LLM 이 고친 이벤트가 남는다
⑤ 같은 버전을 두 번 올리면 거부, 다시 올리기는 그 버전만 갈아 끼운다 ⑥ 문서 세트를 지우면 아무것도 남지 않는다
⑦ LLM 이 읽은 것을 저장하고 다시 읽으면 읽은 것에서 바로 만든 재료와 같다. 두 번 저장해도 줄이 늘지 않고, 사람이 물리친 것과 뺀 것은 되살아나지 않는다
⑧ 그래프로 바꿀 재료(스냅숏)는 규칙 층만 있으면 추출한 것에서 바로 만든 것과 같고, LLM · 사람이 넣은 것은 제 층을 달고 온다. 그래프의 상태는 만드는 동안
다른 쪽이 못 들어오게 막고, 만드는 사이에 테이블이 바뀌었으면 「최신」 이라고 적지 않는다(그래프 없이 본다 — 실제 반영은 `tests/test_di_sync.py`).
⑨ 화면에서 실행한 결과(DIA_RUN)는 그대로 되읽히고 방식마다 정해진 건수만 남는다(고정한 것은 남는다). 예시 질문과 정답표는 통째로 바뀐다. 생성된 SQL 은 읽기 전용으로 돈다.
"""
from __future__ import annotations

import asyncio
import contextlib
from pathlib import Path

import di_infer
import pytest
from di_fake_llm import sample_reader

from app import di_book as B
from app import di_diff as D
from app import di_docs, di_scenario
from app import di_extract as X
from app import di_llm as L
from app import di_mapping as M
from app import di_nlsql as N
from app import di_runs as R
from app import di_split as S
from app import di_store as T
from app import di_vector as Z
from app.database import connect_standalone
from app.di_graph import Edge
from app.di_manuscript import Corpus
from app.di_pdftext import from_text

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"
KEY, PREFIX = "pytest_store", "PYTEST_STORE"


# ── DB 없이 ──────────────────────────────────────────────────────────────────
class TestPure:
    def test_hash_ignores_spaces(self):
        assert T.text_hash("5영업일 전까지  신청") == T.text_hash("5영업일전까지 신청\n") != T.text_hash("3영업일 전까지 신청")

    def test_sentence_around_a_citation(self):
        text = "앞 문장이다. 회사는 제3조에 따라 보고한다. 뒤 문장이다."
        a = text.index("제3조")
        assert T.sentence_of(text, a, a + 3) == "회사는 제3조에 따라 보고한다."
        assert len(T.sentence_of("가" * 3000, 1500, 1503)) == 1000

    def test_differences_names_what_changed(self):
        def one(body):
            d = S.split(from_text("규정\n제1조(목적) " + body + "\n"), code="A", title="규정", short="", kind="InternalRegulation", version="2026-01-01", pages=0)
            return X.extract_space([d])[0]

        assert T.differences(one("5영업일 이내에 낸다."), one("5영업일 이내에 낸다.")) == []
        assert {d.split()[1].rstrip(":") for d in T.differences(one("5영업일 이내에 낸다."), one("3영업일 이내에 낸다."))} == {"조문", "요건"}


# ── 실제 DB ──────────────────────────────────────────────────────────────────
async def _graph_side(conn, snap_of_rules: M.Snapshot) -> dict:
    """⑧ 스냅숏과 그래프의 상태. 조문 ID 까지 정해진 문서 세트에서 돌고, 끝나면 테이블을 처음 그대로 돌려놓는다."""
    out: dict = {}

    async def one(sql, **b):
        return (await T._rows(conn, sql, **b))[0]

    async def refused(call) -> str:
        try:
            await call
        except T.StoreError as e:
            return str(e)
        return ""

    out["same"] = await T.read_snapshot(conn, KEY) == snap_of_rules
    # LLM 과 사람이 더한 것 — 이행(사람) · 값이 없는 의무와 그것이 맡긴 값(LLM) · 확정한 역할(LLM) · 사람이 뺀 인용
    at = "SELECT c.clause_id, c.doc_id FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :k AND d.doc_code = :c AND c.addr = :a ORDER BY d.version_label"
    (m02, m02_doc), (g03, _) = await one(at, k=KEY, c="M02", a="n12-1"), await one(at, k=KEY, c="G03", a="a7_p1")
    link = "INSERT INTO dia_link (doc_id, src_clause_id, rel_type, dst_doc_code, dst_clause_id, cited_as, layer) VALUES (:d, :a, 'implements', 'G03', :b, '-', 'HUMAN')"
    await T._run(conn, link, d=m02_doc, a=m02, b=g03)
    await T._run(conn, "INSERT INTO dia_req (doc_id, clause_id, req_key, kind, label, layer) VALUES (:d, :c, 'n12-1_x1', 'Duty', '광고 일정의 확보', 'LLM')", d=m02_doc, c=m02)
    duty, other = await one("SELECT (SELECT q.req_id FROM dia_req q WHERE q.doc_id = :d AND q.req_key = 'n12-1_x1'), (SELECT MIN(q.req_id) FROM dia_req q WHERE q.clause_id = :g) "
                            "FROM dual", d=m02_doc, g=g03)
    await T._run(conn, "INSERT INTO dia_req_link (req_id, rel_type, to_req_id, layer) VALUES (:a, 'defersTo', :b, 'LLM')", a=duty, b=other)
    tag = await one("SELECT g.clause_id, g.tag_key, p.prov_key, d.doc_code, d.version_label FROM dia_clause_tag g JOIN dia_clause c ON c.clause_id = g.clause_id JOIN dia_prov p ON p.prov_id = c.prov_id "
                    "JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :k AND g.tag_kind = 'ROLE' ORDER BY g.clause_id, g.tag_key FETCH FIRST 1 ROW ONLY", k=KEY)
    await T._run(conn, "UPDATE dia_clause_tag SET confirmed = 1, layer = 'LLM' WHERE clause_id = :c AND tag_kind = 'ROLE' AND tag_key = :g", c=tag[0], g=tag[1])
    gone = await one("SELECT l.link_id, d.doc_code, d.version_label, p.prov_key, l.rel_type FROM dia_link l JOIN dia_clause c ON c.clause_id = l.src_clause_id JOIN dia_prov p ON p.prov_id = c.prov_id "
                     "JOIN dia_doc d ON d.doc_id = l.doc_id WHERE d.space_key = :k AND l.layer = 'RULE' AND l.rel_type = 'delegatedBy' ORDER BY l.link_id FETCH FIRST 1 ROW ONLY", k=KEY)
    await T._run(conn, "UPDATE dia_link SET active = 0 WHERE link_id = :i", i=gone[0])
    snap = await T.read_snapshot(conn, KEY)
    unit = lambda code, version, key: next(v for v in snap.series[code] if v.version == version).units[key]      # noqa: E731
    m = snap.series["M02"][0]
    out["human_link"] = M.Ref("implements", "G03", "a7_p1", "HUMAN") in m.units["n12-1"].refs
    q = m.reqs["n12-1_x1"]
    out["llm_req"] = (q.kind, q.value, q.label, q.layer, [(r.rel, r.doc, r.layer) for r in q.refs])
    out["llm_tag"] = M.Ref("responsibleRole", "", tag[1], "LLM") in unit(tag[3], tag[4], tag[2]).refs
    out["other_tags"] = sum(1 for vs in snap.series.values() for v in vs for u in v.units.values() for r in u.refs if not r.doc)      # 확정한 것은 하나뿐이다
    out["removed_link"] = [r for r in unit(*gone[1:4]).refs if r.rel == gone[4]]
    await conn.rollback()

    # 그래프의 상태
    first = await T.claim_graph(conn, KEY, 3600)
    out["claimed"] = (first.status, (await T.graph_row(conn, KEY)).status)
    out["claim_twice"] = await refused(T.claim_graph(conn, KEY, 3600))
    out["claim_forced"] = (await T.claim_graph(conn, KEY, 3600, force=True)).status
    await T._run(conn, "UPDATE dia_space SET graph_started_at = graph_started_at - INTERVAL '2' HOUR WHERE space_key = :k", k=KEY)
    out["claim_abandoned"] = (await T.claim_graph(conn, KEY, 3600)).running_for                       # 두 시간 전에 시작한 채로 남은 것은 이어받는다
    snap = await T.read_snapshot(conn, KEY)
    mapped = M.to_facts(snap)
    edges = [Edge("d:A_a1", "cites", "d:B_a2", "REL", False), Edge("d:A_a1", "fulfills", "d:B_a3", "INF", True, "CHAIN")]
    out["saved"] = await T.save_graph(conn, KEY, snap, mapped, edges, "v1", "메모")
    await conn.commit()
    row = await T.graph_row(conn, KEY)
    out["row"] = (row.status, row.note, row.onto_version, bool(row.built_at), row.running_for)
    out["edges"] = await T.read_edges(conn, KEY)
    out["roles"] = await T.read_graph_roles(conn, KEY)
    out["book"] = await B.read_book(conn, KEY)
    out["base_again"] = M.choose_versions(await T.read_snapshot(conn, KEY))[0]
    await T._run(conn, "UPDATE dia_space SET graph_built_at = TIMESTAMP '2026-01-02 03:04:05' WHERE space_key = :k", k=KEY)
    out["built_at"] = []
    for same in (True, False):                                                                       # 바뀐 것이 없는 동기화는 만든 때를 그대로 둔다
        await T.save_graph(conn, KEY, snap, mapped, edges, "v1", "메모", same=same)
        out["built_at"].append((await T.graph_row(conn, KEY)).built_at)
    await conn.commit()
    # 만드는 사이에 테이블이 바뀌었다
    await T.claim_graph(conn, KEY, 3600)
    snap = await T.read_snapshot(conn, KEY)
    await T._run(conn, "UPDATE dia_req SET label = '바뀐 이름' WHERE req_id = (SELECT MIN(q.req_id) FROM dia_req q JOIN dia_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k)", k=KEY)
    await conn.commit()
    out["changed_meanwhile"] = await T.save_graph(conn, KEY, snap, mapped, [], "v1", "")
    await conn.commit()
    await T._run(conn, "UPDATE dia_req SET label = NULL WHERE label = '바뀐 이름'")
    # 최신인 그래프는 테이블을 고치면 낡는다. 실패는 까닭과 함께, 지우면 처음으로
    await T._run(conn, "UPDATE dia_space SET graph_status = 'READY' WHERE space_key = :k", k=KEY)
    await T.touch(conn, KEY)
    out["touched"] = (await T.graph_row(conn, KEY)).status
    await conn.commit()
    await T.fail_graph(conn, KEY, "추론에서 멈췄습니다")
    row = await T.graph_row(conn, KEY)
    out["failed"] = (row.status, row.note)
    was = await T.read_graph_roles(conn, KEY)
    await T.clear_graph(conn, KEY)
    out["cleared"] = ((await T.graph_row(conn, KEY)).status, await T.read_edges(conn, KEY), await T.read_graph_roles(conn, KEY))
    await T.keep_graph_roles(conn, KEY, was)                                       # 문서 세트를 통째로 다시 넣은 뒤 — 기준 버전을 이어 간다
    out["kept"] = (await T.read_graph_roles(conn, KEY) == was, (await T.graph_row(conn, KEY)).status)
    await T.clear_graph(conn, KEY)
    await conn.commit()
    out["no_such"] = await refused(T.touch(conn, "pytest_none"))
    return out


async def _llm_side(conn, corpus: Corpus, got: dict, lib, diffs: dict, metas: dict) -> dict:
    """⑦ LLM 이 읽은 것. LLM 은 원고의 정답대로 답하는 가짜다. 끝나면 되돌린다."""
    out: dict = {}
    reading = await L.read_space(corpus.space, got, lib, diffs, sample_reader().ask, votes=1)

    def want(r: L.Reading) -> M.Snapshot:
        return M.from_extraction(KEY, corpus.space, got, lib, diffs, metas, llm=r)

    # 그래프가 이미 있는 문서 세트에 저장한다 — 버전마다의 자리(BASE · CHANGE)는 그래프를 만든 쪽이 적은 것이라 읽은 것과의 비교에서 빼고, 저장이 지우지 않는다
    seats = {("XS", "2026-07-01"): M.BASE, ("XS", "2027-01-04"): M.CHANGE}
    await T.keep_graph_roles(conn, KEY, seats)
    before = await T.counts(conn, KEY)
    out["stored"] = await T.put_llm(conn, KEY, reading, got, lib, diffs)
    have = await T.read_snapshot(conn, KEY)
    out["llm_flag"] = (await T.graph_row(conn, KEY)).llm
    out["same"], out["apart"] = have != want(reading) and M.differences(want(reading), have) == [], M.differences(want(L.Reading()), have)
    out["seats"] = await T.read_graph_roles(conn, KEY) == seats
    await T.clear_graph(conn, KEY)
    out["same_without_graph"] = await T.read_snapshot(conn, KEY) == want(reading)
    first = await T.counts(conn, KEY)
    out["more"] = {t: first[t] - before[t] for t in before if first[t] != before[t]}
    out["by_hand"] = [await T.by_hand(conn, KEY)]
    await T.put_llm(conn, KEY, reading, got, lib, diffs)
    out["twice"] = await T.counts(conn, KEY) == first and await T.read_snapshot(conn, KEY) == want(reading)

    # 사람이 이행 하나를 빼고 역할 하나를 물리쳤다 — 같은 것을 다시 읽어도 그대로다
    ((link, code, src, to, dst),) = await T._rows(
        conn, "SELECT l.link_id, d.doc_code, c.addr, l.dst_doc_code, t.addr FROM dia_link l JOIN dia_doc d ON d.doc_id = l.doc_id JOIN dia_clause c ON c.clause_id = l.src_clause_id "
              "JOIN dia_clause t ON t.clause_id = l.dst_clause_id WHERE d.space_key = :k AND l.rel_type = 'implements' ORDER BY l.link_id FETCH FIRST 1 ROW ONLY", k=KEY)
    await T._run(conn, "UPDATE dia_link SET active = 0 WHERE link_id = :i", i=link)
    tag = next(t for t in reading.tags if t.kind == "ROLE")
    await T._run(conn, "UPDATE dia_clause_tag SET confirmed = 0, layer = 'HUMAN' WHERE tag_kind = 'ROLE' AND tag_key = :g AND clause_id = (SELECT c.clause_id FROM dia_clause c "
                       "JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :k AND d.doc_code = :c AND d.version_label = :v AND c.addr = :a)",
                 g=tag.key, k=KEY, c=tag.code, v=tag.version, a=tag.unit)
    await T.put_llm(conn, KEY, reading, got, lib, diffs)
    kept = L.Reading.load(reading.dump())
    kept.links = [x for x in kept.links if (x.code, x.src, x.to, x.dst, x.rel) != (code, src, to, dst, "implements")]
    kept.tags = [t for t in kept.tags if t != tag]
    out["taken_out"] = (len(kept.links), len(reading.links)), await T.counts(conn, KEY) == first, await T.read_snapshot(conn, KEY) == want(kept)
    out["by_hand"].append(await T.by_hand(conn, KEY))

    # LLM 이 읽은 것이 하나도 없으면 규칙 층만 남는다
    await T._run(conn, "DELETE FROM dia_link WHERE link_id = :i", i=link)
    await T._run(conn, "UPDATE dia_clause_tag SET layer = 'LLM' WHERE layer = 'HUMAN' AND clause_id IN (SELECT c.clause_id FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id "
                       "WHERE d.space_key = :k)", k=KEY)
    await T.put_llm(conn, KEY, L.Reading(), got, lib, diffs)
    out["emptied"] = await T.counts(conn, KEY) == before and await T.read_snapshot(conn, KEY) == M.from_extraction(KEY, corpus.space, got, lib, diffs, metas)
    await conn.rollback()
    return out


TRUTH = {"group": [{"node": "XB_a2-10", "fix": {"G03_a7": {"how": "mean", "fact": "7\\\\s?영업일", "why": "이유"}}, "check": {"G03_a11": {}}, "ok": {"nodes": ["M01_n20"]}},
                   {"node": "XS_a30", "fix": {"R01_a52": {"how": "cite"}}, "check": {}, "ok": {"nodes": []}}]}


async def _screen_side(conn) -> dict:
    """⑨ 실행 결과, 예시 질문과 정답표, 생성된 SQL, 문서 목록."""
    out: dict = {}
    big = {"text": "가" * 40_000, "rows": [{"node": "d:G03_a7", "n": 1.5}], "none": None}      # 32KB 를 넘는 글
    first = await R.save(conn, KEY, R.COMPARE, big, method="nlp", question="질문", subject=["d:a", "d:b"], elapsed_ms=1234, graph_built_at="2026-12-24T00:00:00Z")
    got = await R.read(conn, KEY, first)
    out["run_back"], out["head"] = got.payload == big, got.head()
    out["pinned"] = await R.pin(conn, KEY, first, True)
    for i in range(R.KEEP + 3):
        last = await R.save(conn, KEY, R.COMPARE, {"i": i}, method="nlp")
    other = await R.save(conn, KEY, R.COMPARE, {"v": 1}, method="vector")
    rows = await R.listing(conn, KEY, R.COMPARE, limit=200)
    out["kept"] = sum(r.method == "nlp" for r in rows), {first, last, other} <= {r.run_id for r in rows}, rows[0].run_id == other
    out["latest"] = (await R.latest(conn, KEY, R.COMPARE, "nlp")).payload
    out["no_run"] = [await R.latest(conn, KEY, R.IMPACT), await R.read(conn, "pytest_none", first), await R.remove(conn, KEY, first) and await R.read(conn, KEY, first)]
    for _ in range(2):                                                          # 두 번 넣어도 늘지 않는다
        await di_scenario.put(conn, KEY, ["개정 대상 | 첫 질문", " 둘째 질문 ", ""], TRUTH)
    out["questions"], out["truth"] = await di_scenario.questions(conn, KEY), await di_scenario.truth(conn, KEY)
    await di_scenario.put(conn, KEY, questions=["다른 질문"])
    out["questions_only"] = await di_scenario.questions(conn, KEY), await di_scenario.truth(conn, KEY) == out["truth"]
    out["docs"] = await di_docs.documents(conn, KEY)
    await conn.rollback()

    owner, nodes, at = await N.read_nodes(conn, KEY)
    out["at"] = nodes, at
    reader = await connect_standalone(call_timeout_ms=60000)

    @contextlib.asynccontextmanager
    async def borrow():
        yield reader
    tool = N.NlSql(KEY, owner, None, borrow, nodes)
    try:
        rows = await tool.run(f"SELECT c.CLAUSE_ID, d.TITLE, c.MARKER, c.BODY FROM DIA_CLAUSE c JOIN {owner}.DIA_DOC d ON d.DOC_ID = c.DOC_ID "
                              f"WHERE d.SPACE_KEY = '{KEY}' AND c.BODY LIKE '%영업일%'")
        out["sql_rows"] = rows.columns, sorted({n for n in rows.nodes if n}), sum(not n for n in rows.nodes)
        out["sql_wrong"] = ""
        try:
            await tool.run("SELECT c.CLAUSE_ID FROM DIA_CLAUSE c WHERE c.NO_SUCH_COLUMN = 1")
        except N.SqlError as e:
            out["sql_wrong"] = str(e)
        await T._run(reader, "SET TRANSACTION READ ONLY")                        # 같은 방법으로 연 트랜잭션에서 쓰기는 DB 가 막는다
        try:
            await T._run(reader, "UPDATE dia_space SET label = label WHERE space_key = :k", k=KEY)
            out["write"] = ""
        except Exception as e:
            out["write"] = str(e)
    finally:
        await reader.close()
    return out


async def _scenario() -> dict:
    corpus = Corpus.load(str(SAMPLE))
    got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
    diffs = D.diff_space(got, lib)
    out: dict = {"got": got, "diffs": diffs}
    conn = await connect_standalone(call_timeout_ms=60000)

    async def one(sql, **b):
        return (await T._rows(conn, sql, **b))[0]

    async def others():                        # 다른 문서 세트 — 나란히 도는 다른 통합 테스트의 전용 세트는 뺀다
        return (await T._rows(conn, "SELECT space_key, (SELECT COUNT(*) FROM dia_doc d WHERE d.space_key = s.space_key) FROM dia_space s "
                                    "WHERE space_key NOT LIKE 'pytest!_%' ESCAPE '!' ORDER BY space_key"))

    ids = ("SELECT 'T', t.term_id, t.term_key FROM dia_term t JOIN dia_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :k UNION ALL "
           "SELECT 'Q', q.req_id, q.req_key FROM dia_req q JOIN dia_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k")
    try:
        await T.drop_space(conn, KEY)                                            # 앞의 실행이 끊겨 남은 것
        await conn.commit()
        out["others_before"] = await others()
        await T.save_space(conn, KEY, PREFIX, "테스트", corpus.space)
        for k in sorted(got):
            await T.put_doc(conn, KEY, got[k].doc, T.DocMeta(filename=f"{k[0]}.pdf", owner=corpus.doc(*k).owner, scopes=list(corpus.doc(*k).scopes)))
        await T.put_facts(conn, KEY, got, lib)
        await conn.commit()

        # ① 읽은 것 = 넣은 것
        out["back"] = await T.read_space(conn, KEY)
        roles, scopes = await T.read_names(conn, KEY)
        out["again"] = X.extract_space(await T.read_docs(conn, KEY), roles=roles, scopes=scopes)[0]
        out["counts"] = await T.counts(conn, KEY)
        aligned = ("SELECT d.aligned, COUNT(*), COUNT(c.prov_id) FROM dia_doc d JOIN dia_clause c ON c.doc_id = d.doc_id WHERE d.space_key = :k GROUP BY d.aligned")
        out["aligned_before"] = await T._rows(conn, aligned, k=KEY)

        # ② 한 번 더
        before = sorted(await T._rows(conn, ids, k=KEY))
        await T.put_facts(conn, KEY, got, lib)
        out["same_ids"] = before == sorted(await T._rows(conn, ids, k=KEY)) and len(before) > 0
        out["counts2"] = await T.counts(conn, KEY)

        # ③ LLM 과 사람이 손댄 것
        link, cited = await one("SELECT l.link_id, l.cited_as FROM dia_link l JOIN dia_doc d ON d.doc_id = l.doc_id WHERE d.space_key = :k AND l.dst_clause_id IS NOT NULL "
                                "ORDER BY l.link_id FETCH FIRST 1 ROW ONLY", k=KEY)
        await T._run(conn, "UPDATE dia_link SET active = 0 WHERE link_id = :i", i=link)
        src, dst = await one("SELECT MIN(q.req_id), MAX(q.req_id) FROM dia_req q JOIN dia_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k", k=KEY)
        await T._run(conn, "INSERT INTO dia_req_link (req_id, to_req_id, layer, why) VALUES (:a, :b, 'LLM', '테스트')", a=src, b=dst)
        cl, term = await one("SELECT (SELECT MAX(c.clause_id) FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :k), "
                             "(SELECT MIN(t.term_id) FROM dia_term t JOIN dia_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :k) FROM dual", k=KEY)
        await T._run(conn, "INSERT INTO dia_term_use (clause_id, term_id, layer) VALUES (:c, :t, 'HUMAN')", c=cl, t=term)
        tag = await one("SELECT g.clause_id, g.tag_kind, g.tag_key FROM dia_clause_tag g JOIN dia_clause c ON c.clause_id = g.clause_id JOIN dia_doc d ON d.doc_id = c.doc_id "
                        "WHERE d.space_key = :k ORDER BY g.clause_id, g.tag_key FETCH FIRST 1 ROW ONLY", k=KEY)
        await T._run(conn, "UPDATE dia_clause_tag SET confirmed = 1, layer = 'HUMAN' WHERE clause_id = :c AND tag_kind = :t AND tag_key = :g", c=tag[0], t=tag[1], g=tag[2])
        await T.put_facts(conn, KEY, got, lib)
        out["kept"] = {
            "link_off": await one("SELECT active FROM dia_link WHERE link_id = :i", i=link),
            "link_twin": await one("SELECT COUNT(*) FROM dia_link a JOIN dia_link b ON b.src_clause_id = a.src_clause_id AND b.dst_clause_id = a.dst_clause_id "
                                   "AND b.cited_as = a.cited_as AND b.link_id <> a.link_id WHERE a.link_id = :i", i=link),
            "req_link": await one("SELECT COUNT(*) FROM dia_req_link WHERE req_id = :a AND to_req_id = :b AND layer = 'LLM'", a=src, b=dst),
            "term_use": await one("SELECT COUNT(*) FROM dia_term_use WHERE clause_id = :c AND term_id = :t AND layer = 'HUMAN'", c=cl, t=term),
            "tag": await one("SELECT confirmed, layer FROM dia_clause_tag WHERE clause_id = :c AND tag_kind = :t AND tag_key = :g", c=tag[0], t=tag[1], g=tag[2]),
        }
        await conn.rollback()

        # ④ 조문 ID 와 변경 이벤트
        vd = diffs[("XS", "2027-01-04")]
        vd.given("2차 개정", "2027-02-01")                                        # 사람이 넣은 것
        out["stored"] = await T.put_diffs(conn, KEY, diffs)
        await conn.commit()
        out["aligned"] = await T._rows(conn, aligned, k=KEY)
        out["diffs_back"] = await T.read_diffs(conn, KEY)
        metas = {k: (corpus.doc(*k).owner, tuple(corpus.doc(*k).scopes)) for k in got}
        out["metas"] = await T.read_metas(conn, KEY) == metas
        out["graph"] = await _graph_side(conn, M.from_extraction(KEY, corpus.space, got, lib, diffs, metas))
        out["screen"] = await _screen_side(conn)
        out["llm"] = await _llm_side(conn, corpus, got, lib, diffs, metas)
        out["still_same"] = T.differences(got, await T.read_space(conn, KEY))
        out["prov_first"] = dict(await T._rows(conn, "SELECT prov_key, first_version FROM dia_prov WHERE space_key = :k AND doc_code = 'XS'", k=KEY))
        out["old_new"] = await one("SELECT a.addr, b.addr, p.prov_key FROM dia_change x JOIN dia_prov p ON p.prov_id = x.prov_id JOIN dia_clause a ON a.clause_id = x.old_clause_id "
                                   "JOIN dia_clause b ON b.clause_id = x.new_clause_id WHERE p.space_key = :k AND x.change_key = 'a30_i4_num'", k=KEY)
        #    다시 비교 — LLM 이 고친 이벤트, 사람이 넣은 시행일
        await T._run(conn, "UPDATE dia_change SET layer = 'LLM', aspects = '[\"DutyAdded\"]' WHERE change_key = 'a12_p1_mod' AND revision_id IN "
                           "(SELECT revision_id FROM dia_revision WHERE space_key = :k)", k=KEY)
        rev_ids = "SELECT rev_key, revision_id FROM dia_revision WHERE space_key = :k"
        was = dict(await T._rows(conn, rev_ids, k=KEY))
        await T.put_facts(conn, KEY, got, lib)                                    # 다시 추출하면 aligned = 0 으로 돌아간다
        out["aligned_after_facts"] = await T._rows(conn, "SELECT DISTINCT aligned FROM dia_doc WHERE space_key = :k", k=KEY)
        try:
            await T.read_snapshot(conn, KEY)
            out["loose"] = None
        except T.StoreError as e:
            out["loose"] = str(e)
        again = D.diff_space(got, lib)                                            # 사람이 넣은 것을 모르는 새 비교
        await T.put_diffs(conn, KEY, again)
        out["rev_ids_kept"] = was == dict(await T._rows(conn, rev_ids, k=KEY))
        out["mended"] = await T._rows(conn, "SELECT x.layer, x.aspects, COUNT(*) OVER () FROM dia_change x JOIN dia_revision r ON r.revision_id = x.revision_id "
                                            "WHERE r.space_key = :k AND x.change_key = 'a12_p1_mod'", k=KEY)
        out["given"] = (again[("XS", "2027-01-04")].label, again[("XS", "2027-01-04")].effective)
        out["counts_again"] = await T.counts(conn, KEY)
        #    규칙이 쓰는 이름을 다른 층이 쓰고 있으면 거부한다
        tid, tkey = await one("SELECT t.term_id, t.term_key FROM dia_term t JOIN dia_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :k ORDER BY t.term_id FETCH FIRST 1 ROW ONLY", k=KEY)
        await T._run(conn, "UPDATE dia_term SET layer = 'HUMAN' WHERE term_id = :i", i=tid)
        await T.put_facts(conn, KEY, got, lib)
        await T.put_diffs(conn, KEY, D.diff_space(got, lib))                      # 사람이 고친 용어라도 같은 자리의 같은 이름이면 ID 를 받는다
        out["human_term"] = (await one("SELECT term_key FROM dia_term WHERE term_id = :i", i=tid))[0] == tkey
        await T._run(conn, "UPDATE dia_term SET layer = 'LLM', label = '딴 용어' WHERE term_id = :i", i=tid)
        await T.put_facts(conn, KEY, got, lib)
        try:
            await T.put_diffs(conn, KEY, D.diff_space(got, lib))
            out["clash"] = None
        except T.StoreError as e:
            out["clash"] = str(e)
        await conn.rollback()
        #    가운데 버전을 지우면 마지막 버전은 첫 버전과 비교한 것이 된다 — LLM 이 고친 것도 옛 비교의 것이라 지운다
        await T._run(conn, "UPDATE dia_change SET layer = 'LLM' WHERE change_key = 'a12_p3_mod' AND revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :k)", k=KEY)
        await T._run(conn, "DELETE FROM dia_doc WHERE space_key = :k AND doc_code = 'XS' AND version_label = '2026-07-01'", k=KEY)
        fewer = {k: v for k, v in got.items() if k != ("XS", "2026-07-01")}
        less, lib2 = X.extract_space([e.doc for e in fewer.values()], roles=roles, scopes=scopes)
        await T.put_facts(conn, KEY, less, lib2)
        less_diffs = D.diff_space(less, lib2)
        await T.put_diffs(conn, KEY, less_diffs)
        out["middle_gone"] = T.diff_differences(less_diffs, await T.read_diffs(conn, KEY))
        out["middle_from"] = await one("SELECT f.version_label, r.label FROM dia_revision r JOIN dia_doc f ON f.doc_id = r.from_doc_id WHERE r.space_key = :k AND r.doc_code = 'XS'", k=KEY)
        await conn.rollback()

        # ⑤ 같은 버전 — 거부 · 갈아 끼우기. 긴 글(별표 하나가 4만 자)도
        k = ("M02", next(v for c, v in got if c == "M02"))
        try:
            await T.put_doc(conn, KEY, got[k].doc)
            out["dup"] = None
        except T.StoreError as e:
            out["dup"] = str(e)
        out["linked"] = await Z.link(conn, KEY, *k, -7)                         # ② Vector Search 의 문서 번호(없는 번호)
        await T.put_doc(conn, KEY, got[k].doc, replace=True)
        out["vec_doc_id"] = await one("SELECT vec_doc_id FROM dia_doc WHERE space_key = :k AND doc_code = :c AND version_label = :v", k=KEY, c=k[0], v=k[1])
        out["vec_rows"] = [(r["code"], r["vec_doc_id"]) for r in await Z.linked(conn, KEY)]
        await T.put_facts(conn, KEY, got, lib)
        await T.put_diffs(conn, KEY, D.diff_space(got, lib))
        out["after_replace"] = T.differences(got, await T.read_space(conn, KEY))
        out["counts3"] = await T.counts(conn, KEY)
        await T._run(conn, "UPDATE dia_space SET llm_extract = 1 WHERE space_key = :k", k=KEY)
        before = await T.graph_row(conn, KEY)
        run_id = await R.save(conn, KEY, R.IMPACT, {"x": 1}, pinned=True)
        await di_scenario.put(conn, KEY, ["질문 하나", "질문 둘"], {"group": [{"node": "XS_a30", "label": "제30조", "fix": {"G03_a7": {"fact": "7영업일"}}}]})
        links = await T.clear_docs(conn, KEY)                                    # scripts/di_load.py --replace 가 하는 차례
        out["cleared"] = (links, (await one("SELECT COUNT(*) FROM dia_doc WHERE space_key = :k", k=KEY))[0], (await one("SELECT COUNT(*) FROM dia_prov WHERE space_key = :k", k=KEY))[0])
        await T.save_space(conn, KEY, PREFIX, "테스트", corpus.space)
        for c in sorted(got):
            await T.put_doc(conn, KEY, got[c].doc)
        await T.put_facts(conn, KEY, got, lib)
        await T.put_diffs(conn, KEY, D.diff_space(got, lib))
        out["relinked"] = sum([await Z.link(conn, KEY, *c, doc) for c, doc in links.items()])
        out["reloaded"] = T.differences(got, await T.read_space(conn, KEY))
        kept, now = await R.read(conn, KEY, run_id), await T.graph_row(conn, KEY)
        out["reload_kept"] = (kept is not None and kept.pinned, [q["text"] for q in await di_scenario.questions(conn, KEY)], len((await di_scenario.truth(conn, KEY))["group"]), now.llm)
        out["scn"] = (before.scn, now.scn)
        long = S.split(from_text("긴 서식\n[별표 1] 표\n" + "가나다 " * 10000 + "\n"), code="LONG", title="긴 서식", short="", kind="InternalForm",
                       version="2026-01-01", pages=1)
        await T.put_doc(conn, KEY, long)
        out["long"] = next(d for d in await T.read_docs(conn, KEY) if d.code == "LONG").by_addr["xt1"].text == long.by_addr["xt1"].text
        out["long_len"] = len(long.by_addr["xt1"].text)
        try:                                                                     # 올린 문서와 뽑은 것이 어긋난 채로는 넣지 않는다
            await T.put_facts(conn, KEY, got, lib)
            out["mismatch"] = None
        except T.StoreError as e:
            out["mismatch"] = str(e)
        try:
            await T.put_diffs(conn, KEY, D.diff_space(got, lib))
            out["mismatch2"] = None
        except T.StoreError as e:
            out["mismatch2"] = str(e)
        await conn.rollback()
        out["after_rollback"] = await T.counts(conn, KEY)
    finally:
        try:
            await conn.rollback()
            out["dropped"] = await T.drop_space(conn, KEY)
            await conn.commit()
            out["left"] = await T.counts(conn, KEY)
            out["left_dict"] = [(await one(f"SELECT COUNT(*) FROM {t} WHERE space_key = :k", k=KEY))[0]
                                for t in ("dia_space", "dia_scope", "dia_scope_disjoint", "dia_org", "dia_topic")]
            out["others_after"] = await others()
        finally:
            await conn.close()
    return out


@pytest.fixture(scope="module")
def run():
    return asyncio.run(_scenario())


@pytest.mark.integration
class TestStore:
    def test_what_comes_back_is_what_went_in(self, run):
        assert T.differences(run["got"], run["back"]) == []
        assert T.differences(run["got"], run["again"]) == []          # 테이블의 글과 사전으로 다시 추출해도 같다
        assert run["counts"]["dia_doc"] == 14 and run["counts"]["dia_link"] == sum(len(e.cites) for e in run["got"].values())

    def test_ids_are_set_when_the_diff_is_stored(self, run):
        assert [(a, p) for a, _, p in run["aligned_before"]] == [(0, 0)] and run["counts"]["dia_prov"] == 0      # 비교 전에는 조문 ID 가 없다
        ((aligned, n, with_id),) = run["aligned"]
        assert aligned == 1 and n == with_id == run["counts"]["dia_clause"]
        assert run["aligned_after_facts"] == [(0,)]

    def test_stored_diff_comes_back(self, run):
        assert T.diff_differences(run["diffs"], run["diffs_back"]) == []
        assert run["still_same"] == []                                # 용어와 요건의 이름만 바뀌고 추출한 것은 그대로다
        assert run["stored"] == {"dia_prov": len({(c, k) for (c, _), v in run["diffs"].items() for k in v.keys.values()}), "dia_revision": 3,
                                 "dia_change": sum(len(v.changes) for v in run["diffs"].values())}
        assert run["prov_first"]["a30_i4"] == "2025-01-01" and run["prov_first"]["a30_i4v2"] == "2027-01-04"
        assert run["old_new"] == ("a30_i4", "a30_i5", "a30_i4")

    def test_the_graph_is_made_from_what_the_tables_hold(self, run):
        g = run["graph"]
        assert g["same"]                                              # 규칙 층만 있으면 추출한 것에서 바로 만든 재료와 같다
        assert g["human_link"] and g["llm_tag"] and g["other_tags"] == 1 and g["removed_link"] == []
        assert g["llm_req"] == ("Duty", None, "광고 일정의 확보", "LLM", [("defersTo", "G03", "LLM")])
        assert run["loose"] and "완료되지 않은 문서" in run["loose"]     # 조문 ID 가 정해지지 않은 채로는 그래프로 바꾸지 않는다

    def test_names_and_texts_for_the_analysis(self, run):
        """영향 분석이 읽는 조항의 이름과 글(`di_book.read_book`) — 원고에서 바로 만든 것과 같다. 번호, 조의 제목, 윗단위, 개정된 버전의 번호까지."""
        mine, corpus = run["graph"]["book"], Corpus.load(str(SAMPLE))
        want = di_infer.book(corpus, at={code: d.version for code, d in mine.docs.items()})
        assert {c: (d.title, d.short, d.kind, d.owner, d.version, d.revised) for c, d in mine.docs.items()} == {c: (d.title, d.short, d.kind, d.owner, d.version, d.revised) for c, d in want.docs.items()}
        shape = lambda u: (u.label, u.new_label, u.title, u.kind, u.parent, u.added, D.plain(u.text))      # noqa: E731
        assert {n: shape(u) for n, u in mine.units.items()} == {n: shape(u) for n, u in want.units.items()}
        for doc in mine.docs:                                         # 글의 차례
            line = lambda b, doc=doc: [u.node for u in sorted(b.units.values(), key=lambda u: u.seq) if u.doc == doc and not u.added]      # noqa: E731
            assert line(mine) == line(want), doc
        rules = {k for k, p in want.links.items() if p.layer == "RULE"}   # 근거 문장과 인용 문구 — 글에 번호로 적힌 관계
        other = {("d:R01_a52_i2", "cites", "d:XS_a30_i4"), ("d:XS_a20_p1", "basedOn", "d:XR_a4-5_p1")}      # 관계의 종류를 규칙이 다르게 본 둘 — 짝은 있다
        assert len(rules) == 18 and rules - set(mine.links) == other and {(a, b) for a, _, b in other} <= {(a, b) for a, _, b in mine.links}
        assert all(D.plain(mine.links[k].sentence) in D.plain(want.links[k].sentence) for k in rules - other)
        assert {t.label for t in mine.terms.values()} == {t.label for t in want.terms.values()} and mine.names.items() >= want.names.items()

    def test_runs_come_back_and_old_ones_go(self, run):
        g = run["screen"]
        assert g["run_back"] and g["pinned"] and (g["head"]["question"], g["head"]["subject"], g["head"]["elapsed_ms"], g["head"]["status"]) == ("질문", ["d:a", "d:b"], 1234, "OK")
        assert "payload" not in g["head"] and g["head"]["created_at"].endswith("Z")
        assert g["kept"] == (R.KEEP + 1, True, True) and g["latest"] == {"i": R.KEEP + 2} and g["no_run"] == [None, None, None]      # 고정한 것 하나 + 새것

    def test_questions_and_answers_are_replaced_as_a_whole(self, run):
        g = run["screen"]
        assert g["questions"] == [{"type": "개정 대상", "text": "첫 질문"}, {"type": "", "text": "둘째 질문"}] and g["questions_only"] == ([{"type": "", "text": "다른 질문"}], True)
        assert g["truth"] == TRUTH

    def test_generated_sql_runs_read_only(self, run):
        columns, nodes, outside = run["screen"]["sql_rows"]
        by_id, at = run["screen"]["at"]
        assert set(at) == set(by_id.values()) and all(doc and addr for doc, addr in at.values())      # 조항마다 SQL 이 짚을 자리
        assert columns[:2] == ["CLAUSE_ID", "TITLE"] and "d:G03_a7_p1" in nodes and not [n for n in nodes if n[2] == "X"] and outside > 0      # 외부 규정의 행에는 이름이 붙지 않는다
        assert run["screen"]["sql_wrong"].startswith("ORA-00904") and "ORA-01456" in run["screen"]["write"]

    def test_the_document_list(self, run):
        docs = run["screen"]["docs"]
        assert len(docs) == 11 and sum(len(d["versions"]) for d in docs) == 14 and [d["internal"] for d in docs] == sorted(d["internal"] for d in docs)
        for key, table in (("clauses", "dia_clause"), ("links", "dia_link"), ("terms", "dia_term"), ("reqs", "dia_req")):
            assert sum(v[key] for d in docs for v in d["versions"]) <= run["counts"][table]
        assert all(d["kind_label"] and (d["owner"] or not d["internal"]) and v["chunks"] == 0 for d in docs for v in d["versions"])
        for d in docs:
            for v in d["versions"]:
                units = [u for u in run["got"][(d["code"], v["version"])].doc.by_addr.values() if not u.tomb]
                assert (v["clauses"], v["articles"]) == (len(units), sum(u.parent is None and u.kind != "Addendum" for u in units)), (d["code"], v["version"])

    def test_what_the_llm_read_comes_back(self, run):
        g = run["llm"]
        assert g["llm_flag"] is True
        assert run["metas"] and g["same"] and g["seats"] and g["same_without_graph"] and g["by_hand"][0] == 0
        assert g["apart"] and all("units" in line or "reqs" in line or "terms" in line or "revision" in line for line in g["apart"])      # LLM 층이 없는 것과는 다르다
        assert g["stored"]["dia_link"] > 0 and g["stored"]["dia_clause_tag"] > 0 and g["stored"]["dia_req"] == g["more"]["dia_req"] > 0
        assert set(g["more"]) <= {"dia_link", "dia_clause_tag", "dia_req", "dia_req_link", "dia_term_rel"}      # 변경 이벤트와 조문은 늘지 않는다 — 있던 줄을 고친다

    def test_reading_again_replaces_and_does_not_pile_up(self, run):
        assert run["llm"]["twice"] and run["llm"]["emptied"]

    def test_what_a_person_took_out_stays_out(self, run):
        (left, all_), same_rows, same = run["llm"]["taken_out"]
        assert left == all_ - 1 and same_rows and same and run["llm"]["by_hand"][1] == 2

    def test_only_one_builds_the_graph_at_a_time(self, run):
        g = run["graph"]
        assert g["claimed"] == ("NONE", "BUILDING") and "이미 진행 중" in g["claim_twice"] and g["claim_forced"] == "BUILDING"
        assert g["claim_abandoned"] >= 7200

    def test_the_graph_is_ready_only_if_the_tables_did_not_move(self, run):
        g = run["graph"]
        assert g["saved"] == "READY" and g["row"] == ("READY", "메모", "v1", True, None)
        assert g["built_at"][0] == "2026-01-02T03:04:05Z" and g["built_at"][1] > "2026-12"      # 바뀐 것이 없으면 그대로, 다시 만들었으면 지금
        assert g["edges"] == [("d:A_a1", "cites", "d:B_a2", "REL", False, ""), ("d:A_a1", "fulfills", "d:B_a3", "INF", True, "CHAIN")]
        assert g["changed_meanwhile"] == "STALE" and g["touched"] == "STALE"
        assert g["failed"] == ("FAILED", "추론에서 멈췄습니다") and g["cleared"] == ("NONE", [], {}) and g["no_such"]

    def test_the_base_version_is_remembered(self, run):
        g = run["graph"]
        assert {k: r for k, r in g["roles"].items() if k[0] == "XS"} == {("XS", "2026-07-01"): "BASE", ("XS", "2027-01-04"): "CHANGE"}      # 첫 버전(2025)은 그래프에 없다
        assert g["base_again"]["XS"] == "2026-07-01" and g["kept"] == (True, "STALE")

    def test_person_and_llm_survive_a_new_diff(self, run):
        assert run["rev_ids_kept"]                                    # 시나리오가 개정의 번호를 가리킨다 — 다시 비교해도 번호를 지킨다
        assert run["given"] == ("2차 개정", "2027-02-01")
        ((layer, aspects, n),) = run["mended"]
        assert (layer, aspects, n) == ("LLM", ["DutyAdded"], 1)       # 같은 이름의 규칙 이벤트를 다시 넣지 않는다
        assert run["counts_again"]["dia_change"] == run["stored"]["dia_change"]

    def test_names_held_by_another_layer_are_refused(self, run):
        assert run["human_term"]
        assert run["clash"] and "dia_term" in run["clash"]

    def test_removing_a_version_in_between(self, run):
        assert run["middle_gone"] == []
        assert run["middle_from"] == ("2025-01-01", "2차 개정")

    def test_twice_is_the_same(self, run):
        assert run["same_ids"]
        assert run["counts2"] == run["counts"]

    def test_llm_and_human_rows_survive(self, run):
        k = run["kept"]
        assert k["req_link"] == (1,) and k["term_use"] == (1,) and k["tag"] == (1, "HUMAN")

    def test_removed_link_does_not_come_back(self, run):
        assert run["kept"]["link_off"] == (0,)
        assert run["kept"]["link_twin"] == (0,)

    def test_reloading_every_document_keeps_what_people_made(self, run):
        """2026-12-24: `di_load.py --replace` 가 문서 세트의 줄을 지워 실행 이력(고정한 것까지) · 예시 질문 · 정답표가 연쇄로 사라질 뻔했다."""
        links, docs, provs = run["cleared"]
        assert links and docs == provs == 0 and run["relinked"] == len(links) and run["reloaded"] == []
        assert run["reload_kept"] == (True, ["질문 하나", "질문 둘"], 1, False)                      # LLM 이 추출한 것은 문서와 함께 사라졌다
        assert run["scn"][1] >= run["scn"][0] > 0

    def test_same_version_is_refused_or_replaced(self, run):
        assert run["dup"] and "이미 올라와 있는 버전" in run["dup"]
        assert run["after_replace"] == []
        assert run["linked"] == 1 and run["vec_doc_id"][0] == -7                    # 다시 넣어도 ② Vector Search 의 문서와의 연결은 이어진다
        assert run["vec_rows"] and all(v is None for _, v in run["vec_rows"])     # ② 에 없는 문서를 가리키면 연결되지 않은 것으로 본다
        assert run["counts3"] == run["counts_again"]

    def test_long_text_and_mismatch(self, run):
        assert run["long_len"] > 32767 and run["long"]
        assert run["mismatch"] and "LONG" in run["mismatch"] and run["mismatch2"] and "LONG" in run["mismatch2"]

    def test_nothing_is_written_without_commit(self, run):
        assert run["after_rollback"] == run["counts_again"]

    def test_drop_leaves_nothing_and_touches_nothing_else(self, run):
        assert run["dropped"] and set(run["left"].values()) == {0} and run["left_dict"] == [0] * 5
        assert run["others_after"] == run["others_before"]
