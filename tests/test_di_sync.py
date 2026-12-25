"""문서 변경 영향도 분석 — 테이블의 문서 세트를 그래프에 반영하기(`app/di_sync.py`)의 통합 테스트(실제 DB, 4분쯤). **`DI_GRAPH_TEST=1` 일 때만 돈다.**

    DI_GRAPH_TEST=1 ./venv/bin/python -m pytest tests/test_di_sync.py -q

지어낸 표본 원고(`sql/seed/doc_impact_sample`)를 추출하고 비교해 **테스트 전용 문서 세트**(`pytest_sync`, 그래프 `PYTEST_SYNC_…`)에 넣고, 앱이 하는 순서대로 반영한다:
처음 만들기 → 다시 불러 보기(할 일 없음) → LLM 이 읽은 요건 둘을 테이블에 더하고 반영(더한 만큼만 추론) → 그 그래프로 영향 분석(`app/di_analyze.py`) →
사람이 변경 이벤트를 고치고 반영(변경 층만) → 잘못된 요청(실패로 적힌다) → 다시 반영 → 지우기. 테스트들은 그동안 읽어 둔 것만 본다. 다른 문서 세트와 표본 그래프(`RDF_SAMPLE`)는 건드리지 않는다.
어휘나 질의를 고쳤을 때 돌리는 `tests/test_di_graph.py` 와는 따로다 — 이것은 매핑 · 저장 · 동기화를 고쳤을 때 돌린다.
"""
from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest

from app import di_analyze as A
from app import di_diff as D
from app import di_extract as X
from app import di_graph as G
from app import di_impact as E
from app import di_mapping as M
from app import di_paths as P
from app import di_queries as Q
from app import di_store as T
from app import di_sync as S
from app import rdf
from app.database import connect_standalone
from app.di_manuscript import Corpus

pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(os.getenv("DI_GRAPH_TEST") != "1", reason="DI_GRAPH_TEST=1 일 때만 — DB 에 그래프와 추론을 만든다(4분쯤)")]

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"
KEY, PREFIX = "pytest_sync", "PYTEST_SYNC"
SP = G.Space(KEY, PREFIX, "테스트", test=True)
ASKED = ("impact", "value_impact", "renumbered_cited", "gap", "changes", "internal_units", "effective")


async def _outside(conn) -> tuple:
    """이 테스트가 건드리면 안 되는 것 — 다른 문서 세트(나란히 도는 다른 통합 테스트의 전용 세트는 빼고)의 상태와 표본 그래프."""
    st = await rdf._status(conn, rdf.SETS["sample"])
    spaces = await T._rows(conn, "SELECT space_key, graph_status, (SELECT COUNT(*) FROM dia_edge e WHERE e.space_key = s.space_key) FROM dia_space s WHERE space_key NOT LIKE 'pytest!_%' ESCAPE '!' ORDER BY 1")
    return spaces, st["triples"], [(i["name"], i["status"], i["triples"]) for i in st["inferred"]]


async def _look(conn) -> dict:
    """지금 그래프의 답과, 테이블에 적힌 한 단계 관계."""
    edges, parts = await G.edges(conn, SP)
    depth = {"all": P.path_depth(edges, parts), "content": P.path_depth(edges, parts, rels=P.CONTENT_RELS)}
    q = {}
    for key in ASKED:
        one = Q.QUERIES[key]
        q[key] = G.tuples(await G.select(conn, SP, one.sparql, layers=one.layers, depth=depth[one.path] if one.path else None))
    return {"edges": [(e.src, e.rel, e.dst, e.origin, e.via_llm, e.rule) for e in edges], "saved": await T.read_edges(conn, KEY), "q": q,
            "state": await S.graph_state(conn, KEY)}


async def _refused(call) -> str:
    try:
        await call
    except A.AnalyzeError as e:
        return str(e)
    return ""


async def _scenario() -> dict:
    corpus = Corpus.load(str(SAMPLE))
    got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
    diffs = D.diff_space(got, lib)
    out: dict = {}
    conn = await connect_standalone(call_timeout_ms=120_000)
    try:
        out["outside_before"] = await _outside(conn)
        await G.drop(SP)                                                        # 앞의 실행이 끊겨 남은 것
        await T.drop_space(conn, KEY)
        await T.save_space(conn, KEY, PREFIX, "테스트", corpus.space)
        for k in sorted(got):
            await T.put_doc(conn, KEY, got[k].doc, T.DocMeta(owner=corpus.doc(*k).owner, scopes=list(corpus.doc(*k).scopes)))
        await T.put_facts(conn, KEY, got, lib)
        await T.put_diffs(conn, KEY, diffs)
        await conn.commit()

        out["too_early"] = await _refused(A.run(KEY))
        out["built"] = await S.sync_space(KEY)
        out["first"] = await _look(conn)
        out["again"] = await S.sync_space(KEY)
        out["again_at"] = (await T.graph_row(conn, KEY)).built_at

        # LLM 이 읽은 것 — 지침의 신청 기한은 협회의 심사 기한을 받고, 매뉴얼의 기간은 지침의 기한을 받는다. 글에 인용이 없어 규칙은 잇지 못했다
        await T.touch(conn, KEY)
        out["touched"] = (await T.graph_row(conn, KEY)).status
        find = ("SELECT q.req_id FROM dia_req q JOIN dia_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k AND d.doc_code = :c AND q.req_key = :r "
                "ORDER BY d.version_label FETCH FIRST 1 ROW ONLY")
        ids = {(c, r): (await T._rows(conn, find, k=KEY, c=c, r=r))[0][0] for c, r in
               (("G03", "a7_p1_q1"), ("XB", "a2-10_p1_q1"), ("M02", "n12-1_q1"))}
        for a, b in ((("G03", "a7_p1_q1"), ("XB", "a2-10_p1_q1")), (("M02", "n12-1_q1"), ("G03", "a7_p1_q1"))):
            await T._run(conn, "INSERT INTO dia_req_link (req_id, to_req_id, layer, why) VALUES (:a, :b, 'LLM', '테스트')", a=ids[a], b=ids[b])
        await T._run(conn, "UPDATE dia_req SET label = '게시 예정일 전 심사 신청 기한' WHERE req_id = :i", i=ids[("G03", "a7_p1_q1")])
        await conn.commit()
        out["more"] = await S.sync_space(KEY)
        out["second"] = await _look(conn)
        out["analysis"], out["material"] = await A.run(KEY)
        out["one_revision"], _ = await A.run(KEY, ["d:rev_XB_20270104"], material=out["material"])
        out["no_such_revision"] = await _refused(A.run(KEY, ["d:rev_none"], material=out["material"]))

        # 사람이 변경 이벤트를 고친다 — 추론을 다시 하지 않는다
        await T.touch(conn, KEY)
        await T._run(conn, "UPDATE dia_change SET layer = 'HUMAN', effective = '2027-07-01' WHERE change_key = 'a30_i4_num' AND revision_id IN "
                           "(SELECT revision_id FROM dia_revision WHERE space_key = :k)", k=KEY)
        await conn.commit()
        out["behind"] = (await A.run(KEY))[0].cautions                         # 그래프가 테이블보다 낡았다
        out["swap"] = await S.sync_space(KEY)
        out["third"] = await _look(conn)

        # 잘못된 요청은 실패로 적히고, 그래프는 그대로라 다시 부르면 곧바로 최신이 된다
        try:
            await S.sync_space(KEY, base={"XS": "1999-01-01"})
            out["bad"] = None
        except S.SyncError as e:
            out["bad"] = str(e)
        row = await T.graph_row(conn, KEY)
        out["bad_row"] = (row.status, row.note)
        out["back"] = await S.sync_space(KEY)
    finally:
        try:
            await conn.rollback()
            out["dropped"] = await S.drop_graph(KEY, force=True)
            row = await T.graph_row(conn, KEY)
            out["dropped_row"] = (row.status, await T.read_edges(conn, KEY), await T.read_graph_roles(conn, KEY), (await T.counts(conn, KEY))["dia_doc"])
            await T.drop_space(conn, KEY)
            await conn.commit()
            out["outside_after"] = await _outside(conn)
        finally:
            await conn.close()
    return out


@pytest.fixture(scope="module")
def run() -> dict:
    return asyncio.run(_scenario())


def _by_unit(look: dict, key: str) -> set[str]:
    """바뀐 조문(이벤트의 이름) 하나가 닿는 내부 단위."""
    internal = {r[0] for r in look["q"]["internal_units"]}
    return {r[1][2:] for r in look["q"]["impact"] if r[0].endswith(key) and r[1] in internal}


def _verdicts(look: dict) -> set[tuple[str, str, str]]:
    """값이 바뀐 요건을 받는 내부 요건 — (단위, 값, 판정)."""
    return {(r[2][2:], r[3], r[9]) for r in look["q"]["value_impact"]}


class TestSync:
    def test_first_time_builds_everything(self, run):
        b = run["built"]
        assert (b["how"], b["graph_status"], b["ready"], b["notes"]) == ("build", "READY", True, [])
        assert {c: v for c, v in b["base"].items() if b["upto"][c] != v} == {"XB": "2025-01-01", "XS": "2026-07-01"}
        assert b["revisions"] == ["rev_XB_20270104", "rev_XS_20270104"] and b["facts"]["LLM"] == 0
        st = run["first"]["state"]
        assert st["graph_status"] == "READY" and st["built_at"] and {g["layer"]: g["triples"] for g in st["graphs"] if g["layer"] != "ONTO"} == b["facts"]

    def test_one_step_relations_are_kept_in_the_table(self, run):
        for look in (run["first"], run["second"], run["third"]):
            assert look["saved"] == look["edges"]
        assert [(len(run[k]["saved"]), sum(e[4] for e in run[k]["saved"])) for k in ("first", "second")] == [(33, 0), (35, 2)]      # (전부, LLM 에 기대는 것)

    def test_nothing_to_do_the_second_time(self, run):
        assert (run["again"]["how"], run["again"]["steps"], run["again"]["graph_status"]) == ("none", [], "READY")
        assert run["again_at"] == run["first"]["state"]["built_at"]        # 바뀐 것이 없으면 저장해 둔 분석과 개정안이 그대로 이 그래프의 것이다

    def test_what_the_llm_adds_is_inferred_incrementally(self, run):
        more = run["more"]
        assert run["touched"] == "STALE"
        assert (more["how"], more["added"], more["replaced"], more["graph_status"]) == ("extend", 2, ["ATT"], "READY")      # 요건 둘의 연결 + 이름표
        assert more["facts"]["LLM"] == 2 and more["edges_llm"] >= 2
        assert not [s for s in more["steps"] if s["key"].startswith("graph:") or s["key"] == "drop"]                       # 처음부터 만들지 않았다

    def test_answers_grow_as_facts_are_added(self, run):
        # 번호 이동은 글에 적힌 인용만으로 답이 다 나온다
        assert _by_unit(run["first"], "a30_i4_num") == {"M01_n20", "M01_n20-2", "R01_a52", "R01_a52_i2", "R01_a52_i2_s1"}
        assert len(run["first"]["q"]["renumbered_cited"]) == 2
        # 값이 바뀐 것 — 글에 인용이 있는 보존 기간(5 → 7년)은 규칙만으로, 인용이 없는 심사 기한(3 → 7영업일)은 LLM 이 이어야 지침과 매뉴얼에 닿는다
        retention = {("G03_a9_p1", "10", "강화 기준"), ("G03_a9_p1", "5", "기준 미달")}
        assert _verdicts(run["first"]) == retention and _verdicts(run["second"]) == retention | {("G03_a7_p1", "3", "기준 미달"), ("M02_n12-1", "5", "기준 미달")}
        reach = {"G03_a7", "G03_a7_p1", "G03_a11", "M02_n12", "M02_n12-1", "F04_xf1"}
        assert not _by_unit(run["first"], "a2-10_p1_mod") & reach and reach <= _by_unit(run["second"], "a2-10_p1_mod")
        # 「받는 내부 요건이 없다」 는 답은 이어지기 전에는 거짓이다
        gap = {k: {r[2][2:] for r in run[k]["q"]["gap"]} for k in ("first", "second")}
        assert gap["first"] - gap["second"] == {"XB_a2-10_p1"}

    def test_analysis_of_the_synced_graph(self, run):
        """그래프의 답과 테이블의 글로 돌린 분석 — LLM 이 이어 둔 두 요건은 고칠 것으로, 번호가 바뀐 인용은 규칙만으로."""
        r, m = run["analysis"], run["material"]
        assert [q["key"] for q in m.queries] == list(E.NEEDS) and all(q["sparql"] and q["sql"] for q in m.queries)
        found = {(f.unit[2:], f.kind, f.facts.get("verdict", "")): f for i in r.items for f in i.findings for f in (f, *f.also)}
        assert {("G03_a7_p1", "value", "short"), ("M02_n12-1", "value", "short"), ("R01_a52_i2", "number", ""), ("M01_n20", "number", "")} <= set(found)
        value = found[("G03_a7_p1", "value", "short")]
        assert value.ai and value.action == E.REVISE and (value.facts["was"], value.facts["mine"], value.facts["theirs"]) == ("3", "3", "7")
        assert not found[("R01_a52_i2", "number", "")].ai and m.book.name("d:R01_a52_i2") == "「내부통제기준」 제52조제2호"
        # 고른 개정만 보면 다른 개정에서 온 것은 나오지 않는다
        kinds = {f.kind for i in run["one_revision"].items for f in i.findings}
        assert "value" in kinds and "number" not in kinds and {c.revision for c in run["one_revision"].changes} == {"d:rev_XB_20270104"}

    def test_the_state_of_the_graph_is_told_with_the_result(self, run):
        assert "RDF 그래프가 없습니다" in run["too_early"] and "RDF 그래프에 없는 개정" in run["no_such_revision"]
        assert [c["code"] for c in run["material"].cautions] == ["rules_only"]          # 요건 둘을 손으로 이었을 뿐 LLM 추출은 돌리지 않았다
        assert [c["code"] for c in run["behind"]][:2] == ["stale", "rules_only"]

    def test_an_edited_change_event_only_swaps_the_change_layer(self, run):
        swap = run["swap"]
        assert (swap["how"], swap["replaced"], swap["graph_status"]) == ("replace", ["CHG"], "READY")
        assert swap["inferred"] == run["more"]["inferred"]
        # 표본의 글에는 새 버전의 시행일이 없다 — 시행일을 모르는 개정의 변경도 빈칸으로 나오고, 사람이 변경 하나에 넣은 날짜는 그 줄에만 붙는다
        day = {k: {r[0].split("_", 3)[3]: r[2:4] for r in run[k]["q"]["effective"]} for k in ("second", "third")}
        assert len(day["second"]) == len(run["second"]["q"]["changes"]) == 12 and {tuple(v) for v in day["second"].values()} == {("", "")}
        assert {k: tuple(v) for k, v in day["third"].items() if day["second"][k] != v} == {"a30_i4_num": ("", "2027-07-01")}

    def test_a_failure_is_written_down_and_recovered(self, run):
        assert "그 버전이 없습니다" in run["bad"]
        assert run["bad_row"][0] == "FAILED" and "그 버전이 없습니다" in run["bad_row"][1]
        assert (run["back"]["how"], run["back"]["graph_status"]) == ("none", "READY")

    def test_dropping_the_graph_keeps_the_documents(self, run):
        assert run["dropped"]["leftovers"] == [] and run["dropped_row"] == ("NONE", [], {}, 14)
        assert run["outside_after"] == run["outside_before"]

    def test_the_mapping_is_the_one_checked_without_a_database(self, run):
        """테이블을 거친 층의 건수 = `tests/test_di_mapping.py` 가 정답과 비교하는 매핑의 건수."""
        corpus = Corpus.load(str(SAMPLE))
        got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
        snap = M.from_extraction(KEY, corpus.space, got, lib, D.diff_space(got, lib), {k: (corpus.doc(*k).owner, tuple(corpus.doc(*k).scopes)) for k in got})
        assert M.to_facts(snap).facts.counts() == run["built"]["facts"]
