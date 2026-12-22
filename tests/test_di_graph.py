"""문서 변경 영향도 분석 — 그래프 층의 통합 테스트(실제 DB, 5분쯤). **`DI_GRAPH_TEST=1` 일 때만 돈다.**

    DI_GRAPH_TEST=1 ./venv/bin/python -m pytest tests/test_di_graph.py -q

지어낸 표본 묶음(`app/di_sample.py`)을 **테스트 전용 이름**(`PYTEST_DI_…`)으로 한 번 만들어 질의 · 근거 · 경로 · 범위 · 층 바꾸기 · 더하기 ·
끊긴 만들기 마무리(넣다가 죽은 묶음은 거부, 묶음만 없는 것, 도는 추론 기다리기, 취소된 추론 다시 하기)를 모두 해 보고 지운다. 테스트들은 그동안 읽어 둔 것만 본다(그래프 여섯과 추론을 만드는 데 한 번에 1~2분이라 테스트마다 만들지 않는다).
표본 그래프(`RDF_SAMPLE`)와 다른 데이터는 건드리지 않는다 — 끝에 그것이 그대로인지도 본다.

평소의 전체 pytest 에서 빼 둔 까닭: 오래 걸리고, 돌 때마다 운영과 같은 DB 에 그래프 여섯과 OWL2RL 추론을 만든다.
대신 어휘 · 질의 · 표본이 바뀌면 단위 테스트(`test_di_units.py` 의 `test_this_version_was_checked_in_the_database`)가 떨어져 이 테스트를 돌리라고 알린다.

여기 적힌 기대값이 표본의 정답표다 — 무엇이 왜 영향인지 손으로 따져 정했고(까닭은 `app/di_sample.py` 의 주석), DB 의 답이 그것과 같아야 한다.
"""
from __future__ import annotations

import asyncio
import os

import pytest

from app import di_graph as G
from app import di_onto as O
from app import di_paths as P
from app import di_queries as Q
from app import di_sample, rdf
from app.database import connect_standalone
from app.di_facts import Facts
from app.di_scope import Scopes

pytestmark = [pytest.mark.integration,
              pytest.mark.skipif(os.getenv("DI_GRAPH_TEST") != "1", reason="DI_GRAPH_TEST=1 일 때만 — DB 에 그래프와 추론을 만든다(4분쯤)")]

SP = G.TEST_SPACE

# ── 표본의 정답표 ────────────────────────────────────────────────────────────
# 변경마다 영향 받는 내부 단위(조와 그 아래 항 · 호까지). 여기 없는 변경(c3 · c4 · c6 · c8)은 0건이다
IMPACT = {
    "c1": {"G03_a5", "R01_a31", "R01_a31_p1"},                                   # 새 항 — 조 전체를 근거로 삼은 조문만(제2항만 근거로 삼은 R01_a31_p2 는 아니다)
    "c2": {"M01_n20", "M01_n20-2", "R01_a52", "R01_a52_i2", "R01_a52_i2_s1"},    # 번호 이동 — 인용한 호의 아래 목까지
    "c5": {"F04_xf1", "G03_a11", "G03_a5", "G03_a7", "G03_a7_p1", "M02_n12", "M02_n12-1", "M02_n15", "R01_a31", "R01_a31_p1"},    # 수치 — 서식까지 세 단계
    "c7": {"G02_a4", "G02_a4_p1", "G02_a6", "M01_n20", "M01_n20-2", "R01_a40", "R01_a40_p1", "R01_a40_p2", "R01_a40_p2_i1"},       # 정의 — 내부 이름만 쓰는 조문까지
    "c9": {"G03_a5", "M02_n15", "R01_a31", "R01_a31_p1"},
    "c10": {"G03_a5", "R01_a31", "R01_a31_p1", "R01_a31_p2"},
    "c11": {"G02_a8", "G02_a8_p1"},
    "c12": {"G02_a5", "G02_a5_i1", "G02_a5_i2", "G02_a5_i2_s1", "G02_a8", "G02_a8_p1", "M01_n22"},      # 삭제된 호 — 그 호에 기대던 조의 각 호와 목, 그 호를 가리킨 매뉴얼까지
    "c13": {"G03_a5", "R01_a31", "R01_a31_p1"},
    "c14": {"G03_a5", "G03_a9", "G03_a9_p1", "M02_n20", "M02_n20-1", "R01_a31", "R01_a31_p1", "R01_a31_p2"},
}
CITED_ONLY = {"c2": {"R01_a52", "R01_a52_i2", "R01_a52_i2_s1"}, "c5": {"G03_a5", "R01_a31", "R01_a31_p1"}}       # 등급 「확인」 — 인용을 거쳐야만 닿는다
BELOW = {"c11": {"G02_a5", "G02_a5_i1", "G02_a5_i2", "G02_a5_i2_s1", "M01_n22"}}                                # 본문이 바뀐 단위의 아랫단위(호)에 기대는 것
NEEDS_LLM = {"c5": {"F04_xf1", "G03_a11", "G03_a7", "G03_a7_p1", "M02_n12", "M02_n12-1", "M02_n15"}, "c11": {"G02_a8", "G02_a8_p1"},
             "c12": {"G02_a8", "G02_a8_p1"}, "c14": {"M02_n20", "M02_n20-1", "R01_a31_p2"}}      # LLM 이 읽어 낸 관계를 거쳐야만 닿는다
# 윗단위의 관계를 물려받아 닿은 것 — 내용(c11 · c12, 목은 호가 물려받은 것을 다시 물려받는다) · 인용(c2 의 목) · 정의(c7)
INHERITED = {"c2": {"M01_n20-2", "R01_a52_i2_s1"}, "c7": {"R01_a40_p2_i1"}, "c11": {"G02_a5_i1", "G02_a5_i2", "G02_a5_i2_s1"},
             "c12": {"G02_a5_i1", "G02_a5_i2", "G02_a5_i2_s1"}}
INHERITED_EDGES = {("G02_a5_i1", "inheritsContent", "XS_a20_p2_i1"), ("G02_a5_i2", "inheritsContent", "XS_a20_p2_i1"),
                   ("G02_a5_i2_s1", "inheritsContent", "XS_a20_p2_i1"), ("M01_n20-2", "inheritsContent", "XS_a30_i4"),
                   ("R01_a40_p2_i1", "inheritsDefinition", "R01_a40_p1"), ("R01_a40_p2_i1", "inheritsDefinition", "XS_a20_p1"),
                   ("R01_a52_i2_s1", "inheritsCite", "XS_a30_i4")}
C5_HOPS = {"G03_a7": 1, "G03_a7_p1": 1, "G03_a11": 2, "M02_n12": 2, "M02_n12-1": 2, "R01_a31": 2, "R01_a31_p1": 2, "F04_xf1": 3, "G03_a5": 3, "M02_n15": 3}
LLM_EDGES = {("M01_n20-2", "implements", "G02_a4_p1"), ("M02_n12-1", "implements", "G03_a7_p1"), ("G02_a8_p1", "fulfills", "XS_a20_p2"),
             ("G03_a7_p1", "fulfills", "XB_a2-10_p1"), ("M02_n12-1", "fulfills", "G03_a7_p1"), ("M02_n20-1", "fulfills", "G03_a9_p1"),
             ("R01_a31_p2", "fulfills", "XS_a12_p3")}
TWO_WAYS = ("G03_a9_p1", "fulfills", "XS_a12_p3")      # 같은 두 조문의 요건이 한 쌍은 규칙으로, 한 쌍은 LLM 으로 이어졌다 — DB 가 어느 근거를 적을지는 정해져 있지 않다
# 열 걸음보다 긴 사슬 — 경로 질의는 깊이 옵션이 없으면 열 걸음에서 **말없이 잘린다**. 조 13개가 차례로 다음 조에 근거하게 더해 두고 끝에서 묻는다
DEEP = [f"G03_k{k:02d}" for k in range(1, 14)]


def _n(name: str) -> str:
    return name[2:] if name.startswith("d:") else name


def _by_change(rows) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for c, x, *_ in rows:
        out.setdefault(_n(c), set()).add(_n(x))
    return out


async def _sample_state() -> dict:
    conn = await connect_standalone()
    try:
        st = await rdf._status(conn, rdf.SETS["sample"])
        return {"triples": st["triples"], "inferred": [(i["name"], i["status"], i["triples"]) for i in st["inferred"]]}
    finally:
        await conn.close()


async def _ask(sparql: str, **kw):
    """질의 한 번 — 돌면 줄들, 틀리면 오류 글(DiError)."""
    conn = await connect_standalone(call_timeout_ms=300_000)
    try:
        return G.tuples(await G.select(conn, SP, sparql, **kw))
    except G.DiError as e:
        return str(e)
    finally:
        await conn.close()


async def _snapshot() -> dict:
    snap: dict = {"sample_before": await _sample_state()}
    facts = di_sample.build(SP.key)
    snap["facts"] = facts.counts()
    try:
        # 넣다가 죽은 만들기 — 사실을 넣기 직전에 멈춘다. 어휘만의 추론은 VALID 로 남지만 마무리가 그것을 다 된 묶음으로 치면 안 된다
        async def die(step: dict) -> None:
            if step["key"] == "insert:STR":
                raise _Died
        try:
            await G.build(SP, facts.layers(), on_step=die)
        except _Died:
            pass
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            snap["half"] = await G.status(conn, SP)
        finally:
            await conn.close()
        try:
            await G.finish(SP)
            snap["half_finish"] = ""
        except G.DiError as e:
            snap["half_finish"] = str(e)
        snap["built"] = await G.build(SP, facts.layers())
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            snap["q"] = {key: G.tuples(await G.select(conn, SP, q.sparql, layers=q.layers)) for key, q in Q.QUERIES.items()}
            proofs = await G.load_proofs(conn, SP)
            snap["edges"], snap["parts"] = await G.edges(conn, SP, proofs)
            snap["rules"] = proofs.rules()
            snap["unresolved"] = proofs.unresolved()
            snap["proof_loops"] = proofs.loops()
            snap["tagged_inferred"] = sum(1 for _, prems in {id(v): v for v in proofs.rows.values()}.values()
                                          for m, k in prems if proofs.layer_of.get(m) == "INF" and k not in proofs.rows)

            def tree(s: str, p: str, o: str):
                key = proofs.key(SP.ns + s, O.VOCAB_NS + p, o if o.startswith("http") else SP.ns + o)
                return proofs.tree(key) if key else None
            snap["trees"] = {"definition": tree("G02_a4_p1", "dependsOnDefinition", "XS_a20_p1"), "inherited": tree("G02_a5_i2", "inheritsContent", "XS_a20_p2_i1"),
                             "inherited_twice": tree("G02_a5_i2_s1", "inheritsContent", "XS_a20_p2_i1"),
                             "within_far": tree("G02_a5_i2_s1", "within", "G02_a5"),
                             "inherited_definition": tree("R01_a40_p2_i1", "inheritsDefinition", "XS_a20_p1"),
                             "inherited_cite": tree("R01_a52_i2_s1", "inheritsCite", "XS_a30_i4"),
                             "deferred": tree("R01_a31_p2", "fulfills", "XS_a12_p3"), "approval": tree("G09", "approvalBody", O.VOCAB_NS + "ChiefExecutive"),
                             "two_ways": tree(*TWO_WAYS), "disjoint": tree("sc_PrivateFund", "disjointScope", "sc_Brokerage")}
        finally:
            await conn.close()
        snap["one_change"] = await _ask(Q.for_change(Q.QUERIES["impact"], SP.iri("c5")))
        snap["impact_of"] = await _ask(Q.impact_of(SP.iri("XS_a12_p3")))
        snap["broken"] = await _ask("SELECT ?x WHERE { ?x :partOf }")
        # 만들다 끊겨 묶음이 없는 채로 남았다고 하고 마무리한다 — 추론은 그대로 두고 묶음과 통계만 한다
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            async with conn.cursor() as cur:
                await cur.execute(G.statements(SP, await rdf._owner(conn))["drop_collection"])
            snap["no_collection"] = await G.status(conn, SP)
        finally:
            await conn.close()
        snap["finished"] = await G.finish(SP)
        # 변경 층만 바꾼다 — 추론은 그대로여야 한다
        one = Facts(SP.key)
        one.revision("rev_xb_1", "XB", "2027-01-04")
        one.change("c5", "XB_a2-10_p1", "Amended", "rev_xb_1", ("ValueChanged",), requirement="er_review", old_value=3, new_value=7)
        snap["chg_one"] = await G.replace_layer(SP, "CHG", one.layers()["CHG"])
        snap["chg_one_impact"] = await _ask(Q.QUERIES["impact"].sparql)
        snap["chg_one_value"] = await _ask(Q.QUERIES["value_impact"].sparql)
        snap["chg_back"] = await G.replace_layer(SP, "CHG", facts.layers()["CHG"])
        snap["chg_back_impact"] = await _ask(Q.QUERIES["impact"].sparql)
        snap["chg_same"] = await G.replace_layer(SP, "CHG", facts.layers()["CHG"])     # 크기가 같다 — 통계를 다시 모으지 않는다
        # 문서를 더한다 — 넣기만 하면 추론이 낡고, 다시 맞추면 더한 만큼만 추론한다
        more = Facts(SP.key)
        more.unit("G03_a13", "Article", "G03", None, "투자광고 심의 지침 제13조(더한 조문)")
        more.rel("G03_a13", "basedOn", "XS_a12_p2")
        for k, name in enumerate(DEEP):
            more.unit(name, "Article", "G03", None, f"투자광고 심의 지침 부칙 제{k + 1}조(깊은 사슬)")
            if k:
                more.rel(DEEP[k - 1], "basedOn", name)
        snap["more"] = more.counts()
        probe = Q.for_change(Q.QUERIES["impact"], SP.iri("c10"))
        snap["added"] = await G.extend(SP, more.layers(), infer=False)
        snap["stale_refused"] = await _ask(probe)
        snap["stale_answer"] = await _ask(probe, index_status=G.stale_status(snap["added"]))
        snap["stale_written"] = await _ask("SELECT ?x WHERE { ?x :basedOn d:XS_a12_p2 }", layers=("REL",))
        # 같은 사실을 한 번 더 넣고 추론을 맞춘다. 그 추론이 도는 동안 다른 접속에서 마무리를 부른다 — 끝나기를 기다려야 하고, 지우거나 또 부르면 안 된다
        inferring = asyncio.Event()

        async def note(step: dict) -> None:
            if step["key"] == "infer" and step["status"] == "running":
                inferring.set()
        again = asyncio.create_task(G.extend(SP, {"REL": more.layers()["REL"]}, on_step=note))
        await asyncio.wait_for(inferring.wait(), 120)
        await asyncio.sleep(3)
        conn = await connect_standalone()
        try:
            snap["seen_running"] = (await G.inference_running(conn, SP), (await G._existing(conn, SP))["inferred"])
        finally:
            await conn.close()
        snap["finish_meanwhile"] = await G.finish(SP)
        snap["again"] = await again
        snap["fresh_answer"] = await _ask(probe)
        snap["deep"] = await _ask(Q.impact_of(SP.iri(DEEP[-1])))
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            snap["edges2"], snap["parts2"] = await G.edges(conn, SP, await G.load_proofs(conn, SP))
        finally:
            await conn.close()
        snap["nothing_to_do"] = await G.extend(SP, {})
        # 추론 호출이 제한 시간에 걸려 취소됐다고 한다 — 끝나지 못한 추론 그래프가 남는다. 마무리가 그것을 지우고 처음부터 다시 해야 한다
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            stmts = G.statements(SP, await rdf._owner(conn))
            snap["inferred_in_steps"] = await _inferred(conn)       # 어휘만 → 사실 → 더한 문서: 세 번에 나눠 한 추론이 만든 줄
            async with conn.cursor() as cur:
                await cur.execute(stmts["drop_infer"])              # 묶음도 함께 지워진다
        finally:
            await conn.close()
        conn = await connect_standalone(call_timeout_ms=4_000)
        try:
            async with conn.cursor() as cur:
                try:
                    await cur.execute(stmts["infer"])
                    snap["cancel_error"] = ""
                except Exception as e:
                    snap["cancel_error"] = str(e)
        finally:
            await G._close(conn)
        conn = await connect_standalone()
        try:
            snap["cancelled"] = ((await G._existing(conn, SP))["inferred"], await G.inference_running(conn, SP))
        finally:
            await conn.close()
        snap["recovered"] = await G.finish(SP)
        snap["after_recovery"] = await _ask(probe)
        conn = await connect_standalone(call_timeout_ms=300_000)
        try:
            snap["inferred_at_once"] = await _inferred(conn)        # 다 들어 있는 그래프를 한 번에 추론한 줄
        finally:
            await conn.close()
    finally:
        snap["dropped"] = await G.drop(SP)
        snap["sample_after"] = await _sample_state()
    return snap


class _Died(Exception):
    """만들기 도중에 프로세스가 죽은 것을 흉내 낸다."""


async def _inferred(conn) -> set[tuple]:
    """추론 그래프의 줄 전부(주어 · 술어 · 목적어)."""
    _, rows = await rdf._rows(conn, f"SELECT s, p, o FROM ({rdf.triple_sql(G._view('RDFI', SP.inf))})")
    return {tuple(r) for r in rows}


@pytest.fixture(scope="module")
def di() -> dict:
    return asyncio.run(_snapshot())


def _layer_counts(status: dict) -> dict[str, int]:
    return {g["layer"]: g["triples"] for g in status["graphs"]}


def _internal(di) -> set[str]:
    return {x for (x,) in di["q"]["internal_units"]}


def _hits(di, key: str) -> dict[str, set[str]]:
    """경로 질의의 답에서 내부 문서의 단위만 — 질의는 닿은 단위를 모두 주고, 내부 것만 남기기는 앱이 한다(`di_paths.internal_rows`)."""
    return _by_change(P.internal_rows(di["q"][key], _internal(di)))


def _keys(result: dict) -> list[str]:
    return [s["key"] for s in result["steps"]]


def _prem(node: dict, pred: str) -> dict:
    """근거 나무에서 술어가 pred 인 전제 하나(전제의 차례에 기대지 않는다)."""
    found = [p for p in node.get("premises", []) if p["p"] == pred]
    assert len(found) == 1, (pred, node)
    return found[0]


def _leaves(node: dict) -> list[dict]:
    return [node] if "premises" not in node else [x for p in node["premises"] for x in _leaves(p)]


def _walk(node: dict) -> list[dict]:
    """근거 나무의 모든 마디(자신부터)."""
    return [node] + [x for p in node.get("premises", []) for x in _walk(p)]


# ── 만들기 ───────────────────────────────────────────────────────────────────
class TestBuild:
    def test_six_graphs_one_inference_one_collection(self, di):
        b = di["built"]
        assert b["ready"] and b["onto_current"] and b["onto_version"] == O.tbox_version()
        assert _layer_counts(b) == {"ONTO": len(O.tbox()), **di["facts"]}
        assert all(g["exists"] for g in b["graphs"]) and [g["name"] for g in b["graphs"]] == SP.all_graphs
        assert b["inferred"]["status"] == "VALID" and b["inferred"]["triples"] > 200 and b["collection"]["exists"]
        assert not [s for s in b["steps"] if s["status"] == "failed"]
        # 추론은 둘로 나눈다 — 어휘만 넣고 한 번, 사실을 다 넣고 더한 만큼만 한 번(한 번에 하면 규모에서 열 배 가까이 걸린다. 설계 3.4 의 ①).
        # 추론 밖의 그래프 둘은 사실을 넣은 뒤에 만든다. 통계까지 모아야 다 만든 것이다
        assert [k for k in _keys(b) if k != "drop"] == [
            "graph:ONTO", "graph:STR", "graph:REL", "graph:LLM", "insert:ONTO", "infer:onto", "insert:STR", "insert:REL", "insert:LLM",
            "graph:ATT", "insert:ATT", "graph:CHG", "insert:CHG", "infer", "collection", "stats"]
        assert _keys(b)[:6].count("drop") == 5                                  # 앞서 죽은 만들기가 남긴 것(추론과 그래프 넷)을 먼저 지웠다

    def test_a_build_that_died_while_loading_is_not_finished(self, di):
        """사실을 넣다가 죽은 묶음 — 어휘만의 추론이 VALID 로 남아 있어도 마무리는 거부한다(다 된 묶음으로 치면 빈 묶음이 「준비됨」 이 된다).

        추론 밖의 그래프 둘을 사실을 넣은 뒤에 만들기 때문에, 그래프가 다 있지 않다는 것으로 안다.
        """
        half = di["half"]
        assert half["inferred"]["status"] == "VALID" and not half["ready"] and not half["collection"]["exists"]
        assert {g["layer"] for g in half["graphs"] if g["exists"]} == {"ONTO", "STR", "REL", "LLM"}
        assert _layer_counts(half)["ONTO"] == len(O.tbox()) and _layer_counts(half)["STR"] == 0
        assert "다 있지 않습니다" in di["half_finish"]

    def test_every_answer_shows_up_in_the_sample(self, di):
        """설계 2절의 답마다 질의가 돌고, 표본에서 한 줄 이상 나온다."""
        assert set(di["q"]) == set(Q.QUERIES)
        for key in Q.ANSWER_KEYS:
            assert di["q"][key], key

    def test_a_broken_query_is_reported(self, di):
        assert isinstance(di["broken"], str) and di["broken"].startswith("질의가 실패했습니다")


# ── 답 1: 여러 단계 영향 ─────────────────────────────────────────────────────
class TestImpact:
    def test_impact_per_change(self, di):
        assert _hits(di, "impact") == IMPACT

    def test_the_path_query_returns_every_unit_reached_and_the_app_keeps_the_internal_ones(self, di):
        """경로 질의에는 「내부 문서의 단위」 조건이 없다 — 바뀐 항이 든 조처럼 외부 문서의 단위도 답에 온다."""
        internal, raw = _internal(di), di["q"]["impact"]
        assert {x for _, x in raw} - internal and len(P.internal_rows(raw, internal)) < len(raw)
        assert ("d:c13", "d:XS_a12") in raw and "XS_a12" not in IMPACT["c13"]            # 제12조제1항이 바뀌었다 — 그 항이 든 조(외부)
        imp = P.classify("d:XS_a12_p1", di["edges"], di["parts"])                        # 앱의 분류에서는 단계 수 0 — 바뀐 단위를 품은 윗단위다
        assert {n for n, i in imp.items() if i.container} == {"d:XS_a12"} and "d:XS_a12" not in internal

    def test_grade(self, di):
        content = _hits(di, "impact_content")
        assert content == {c: xs - CITED_ONLY.get(c, set()) for c, xs in IMPACT.items()}

    def test_siblings_are_not_affected(self, di):
        hit = _hits(di, "impact")
        assert "R01_a31_p2" not in hit["c1"]            # 제2항만 근거로 삼았다 — 새 제4항과는 형제다
        assert "G02_a5" not in hit["c11"]               # 제2항의 본문이 아니라 그 아래 제1호에만 기댄다(본문이 바뀌면 따로 본다 — 아래)
        assert "G02_a8_p1" not in hit["c7"]             # 제20조제2항에 기댄다 — 제1항의 정의 변경과는 형제다

    def test_below_the_amended_unit(self, di):
        """본문이 바뀐 단위(c11 — 제20조제2항)의 아랫단위에 기대는 것. 질의는 바뀐 단위 자신도 돌려준다(내려가는 걸음만으로 제 호에 닿는다) —
        바뀐 단위와 그 아랫단위는 앱이 뺀다(`di_paths.below_rows`). 내부 문서의 단위가 바뀐 경우에 바뀐 조문 자신이 영향으로 세어지지 않게."""
        raw = di["q"]["impact_below"]
        assert ("d:c11", "d:XS_a20_p2") in raw
        kept = P.below_rows(raw, {c: t for c, t, _ in di["q"]["changes"]}, di["parts"])
        assert ("d:c11", "d:XS_a20_p2") not in kept and ("d:c11", "d:XS_a20") in kept        # 윗단위(조)는 남는다 — 영향 질의에도 있는 것이다
        assert _by_change(P.internal_rows(kept, _internal(di))) == _hits(di, "impact_below") == {"c11": IMPACT["c11"] | BELOW["c11"]}

    def test_a_whole_unit_passes_what_it_rests_on_to_its_parts(self, di):
        """조 본문이 외부의 호에 기대면 그 아래 각 호도 기댄다(추론). 그래서 「제5조제2호」 만 가리킨 매뉴얼이 외부 호의 삭제에 닿는다."""
        edges = {(_n(e.src), e.rel, _n(e.dst)): e for e in di["edges"]}
        assert {k for k in edges if k[1] in O.INHERITED_RELS} == INHERITED_EDGES
        for k in INHERITED_EDGES:
            assert (edges[k].origin, edges[k].via_llm, edges[k].rule) == ("INF", False, "CHAIN"), k
        assert "M01_n22" in IMPACT["c12"] and ("M01_n22", "basedOn", "G02_a5_i2") in edges
        t = di["trees"]["inherited"]              # 호가 조 안에 있고, 조가 스스로 외부의 호에 근거한다
        assert t["rule"] == "CHAIN"
        inside = _prem(t, ":within")
        assert (inside["s"], inside["o"], inside["layer"], inside["rule"]) == ("d:G02_a5_i2", "d:G02_a5", "INF", "SPO")
        assert _prem(inside, ":partOf") == {"s": "d:G02_a5_i2", "p": ":partOf", "o": "d:G02_a5", "layer": "STR"}
        own = _prem(t, ":ownContentDependsOn")
        assert (own["s"], own["layer"], own["rule"]) == ("d:G02_a5", "INF", "SPO")
        assert _prem(own, ":basedOn") == {"s": "d:G02_a5", "p": ":basedOn", "o": "d:XS_a20_p2_i1", "layer": "REL"}

    def test_inheritance_reaches_every_level_at_once_and_covers_definitions_and_citations(self, di):
        """목은 조가 스스로 기대는 것을 한 번에 물려받는다 — 재료는 「안에 있다」(부분-전체의 닫힘)와 조가 스스로 맺은 관계이고,
        호가 물려받은 것을 다시 거치지 않는다(되먹임이 없어 추론이 나무의 깊이만큼 되풀이되지 않는다)."""
        twice = di["trees"]["inherited_twice"]
        assert twice["rule"] == "CHAIN" and not [x for x in _walk(twice)[1:] if x["p"].startswith(":inherits")]
        far = _prem(twice, ":within")
        assert (far["s"], far["o"], far["layer"], far["rule"]) == ("d:G02_a5_i2_s1", "d:G02_a5", "INF", "TRANS")
        assert {(x["s"], x["o"]) for x in far["premises"] if x["p"] == ":within"} == {("d:G02_a5_i2_s1", "d:G02_a5_i2"), ("d:G02_a5_i2", "d:G02_a5")}
        assert di["trees"]["within_far"] == far
        own = _prem(twice, ":ownContentDependsOn")
        assert (own["s"], own["rule"]) == ("d:G02_a5", "SPO") and _prem(own, ":basedOn")["layer"] == "REL"
        assert {(x["p"], x["layer"]) for x in _leaves(twice)} >= {(":partOf", "STR"), (":basedOn", "REL")}
        assert {x["layer"] for x in _leaves(twice)} == {"STR", "REL", "ONTO"}
        d = di["trees"]["inherited_definition"]   # 항이 쓰는 용어의 정의에, 그 아래 호도 기댄다
        assert d["rule"] == "CHAIN" and _prem(d, ":within")["o"] == "d:R01_a40_p2"
        assert _prem(d, ":dependsOnDefinition")["rule"] == "CHAIN"
        c = di["trees"]["inherited_cite"]         # 호의 인용에, 그 아래 목도 기댄다 — 등급은 인용과 같다(「확인」)
        assert c["rule"] == "CHAIN" and _prem(c, ":within")["o"] == "d:R01_a52_i2" and _prem(c, ":cites")["layer"] == "REL"
        assert "R01_a52_i2_s1" in CITED_ONLY["c2"] and "R01_a40_p2_i1" in IMPACT["c7"]

    def test_wording_only_looks_one_step(self, di):
        direct = [(_n(x), _n(u)) for c, x, u in P.internal_rows(di["q"]["direct"], _internal(di)) if c == "d:c13"]
        assert direct == [("R01_a31_p1", "XS_a12")]

    def test_narrowed_to_one_change(self, di):
        internal = _internal(di)
        assert _by_change(P.internal_rows(di["one_change"], internal)) == {"c5": IMPACT["c5"]}
        assert {_n(x) for (x,) in P.internal_rows(di["impact_of"], internal, at=0)} == IMPACT["c14"]

    def test_paths_longer_than_ten_steps_are_followed(self, di):
        """깊이 옵션(`ALL_MAX_PP_DEPTH(0)`)이 빠지거나 꺼지면 경로 질의는 열 걸음에서 말없이 잘린다 — 열두 걸음짜리 사슬로 지킨다."""
        assert {_n(x) for (x,) in di["deep"]} == set(DEEP[:-1])
        imp = P.classify("d:" + DEEP[-1], di["edges2"], di["parts2"])
        assert {_n(n): i.hops for n, i in imp.items()} == {name: len(DEEP) - 1 - k for k, name in enumerate(DEEP[:-1])}
        assert max(i.hops for i in imp.values()) == 12


# ── 경로와 근거 ──────────────────────────────────────────────────────────────
class TestPaths:
    def changes(self, di):
        return [(_n(c), t) for c, t, _ in di["q"]["changes"]]

    def test_the_app_walk_equals_the_db_path_query(self, di):
        """DB 의 경로 질의가 기준이고, 앱은 같은 답에 어디를 거쳤는지를 붙인다 — 둘이 같아야 한다(전체 · 반영 · 아랫단위까지)."""
        internal = _internal(di)
        db_all, db_content = (_hits(di, k) for k in ("impact", "impact_content"))
        target_of = {c: t for c, t, _ in di["q"]["changes"]}
        db_below = _by_change(P.internal_rows(P.below_rows(di["q"]["impact_below"], target_of, di["parts"]), internal))
        raw = _by_change(di["q"]["impact"])
        for c, target in self.changes(di):
            imp = P.classify(target, di["edges"], di["parts"], include_below=True)
            own = {_n(n) for n, i in imp.items() if n in internal and not i.below}
            content = {_n(n) for n, i in imp.items() if n in internal and not i.below and i.grade == P.GRADE_CONTENT}
            with_below = {_n(n) for n in imp if n in internal}
            assert own == db_all.get(c, set()), c
            assert content == db_content.get(c, set()), c
            assert with_below == db_all.get(c, set()) | db_below.get(c, set()), c
            assert {_n(n) for n, i in imp.items() if not i.below} == raw.get(c, set()), c      # 외부 문서의 단위까지 — 거르기 전의 답도 같다

    def test_steps_and_sources(self, di):
        internal = _internal(di)
        seen_llm, seen_inherited = {}, {}
        for c, target in self.changes(di):
            imp = {_n(n): i for n, i in P.classify(target, di["edges"], di["parts"], include_below=True).items() if n in internal}
            if c == "c5":
                assert {n: i.hops for n, i in imp.items()} == C5_HOPS
                form = imp["F04_xf1"]                                   # 서식 → 매뉴얼 → 지침 → 외부: 세 걸음 모두 글에 인용이 없다
                assert [(s.rel, _n(s.to), s.via_llm) for s in form.path] == [("formFor", "M02_n12-1", False), ("fulfills", "G03_a7_p1", True),
                                                                             ("fulfills", "XB_a2-10_p1", True)]
                assert form.grade == P.GRADE_CONTENT and form.written_grade is None
                assert imp["G03_a5"].grade == P.GRADE_CITED and imp["G03_a5"].written_grade == P.GRADE_CITED
            if c == "c11":
                assert {n for n, i in imp.items() if i.below} == BELOW[c]
            seen_llm[c] = {n for n, i in imp.items() if i.needs_llm}
            seen_inherited[c] = {n for n, i in imp.items() if i.inherited}
        assert {c: v for c, v in seen_llm.items() if v} == NEEDS_LLM
        assert {c: v for c, v in seen_inherited.items() if v} == INHERITED

    def test_one_step_relations(self, di):
        edges = {(_n(e.src), e.rel, _n(e.dst)): e for e in di["edges"]}
        assert len(edges) == len(di["edges"]) == 41
        by_origin: dict[str, int] = {}
        for e in edges.values():
            by_origin[e.origin] = by_origin.get(e.origin, 0) + 1
        assert by_origin == {"REL": 16, "LLM": 2, "INF": 23}             # 추론: 요건 이행 6 · 정의 의존 10 · 물려받은 것 7
        assert {k for k, e in edges.items() if e.via_llm} - {TWO_WAYS} == LLM_EDGES
        assert all(e.rule == "CHAIN" for e in edges.values() if e.origin == "INF")
        assert ("G03_a9_p1", "basedOn", "XS_a12_p3") in edges and not edges[("G03_a9_p1", "basedOn", "XS_a12_p3")].via_llm
        assert set(di["parts"]) >= {("d:XS_a12_p4", "d:XS_a12"), ("d:R01_a31_p1", "d:R01_a31")}       # 변경 층의 새 단위도 든다
        assert {(_n(x), p[1:], _n(y)) for x, p, y in di["q"]["leaf_edges"]} == set(edges)             # SQL 로 읽은 것 = SPARQL 로 읽은 것

    def test_every_premise_of_every_proof_is_found(self, di):
        """근거가 쓴 사실은 모두 추론 그래프 아니면 층 그래프에 있다. 사실을 더한 만큼만 추론한 묶음에서는 적힌 사실의 여럿이 근거에
        추론 그래프의 번호로 적힌다 — 번호만 믿으면 그 잎들의 층을 잃는다(읽는 쪽이 층 그래프에서 찾아 정한다)."""
        assert di["unresolved"] == []
        assert di["tagged_inferred"] > 50
        assert di["proof_loops"] == 0        # 근거가 제 자신으로 되돌아오는 사실은 없다

    def test_proofs_end_in_written_facts(self, di):
        t = di["trees"]["definition"]            # 지침은 내부 용어만 쓴다 → 그 용어가 따르는 외부 용어 → 그것을 정의한 외부 조문
        assert (t["s"], t["p"], t["o"], t["rule"]) == ("d:G02_a4_p1", ":dependsOnDefinition", "d:XS_a20_p1", "CHAIN")
        assert _prem(t, ":definedBy") == {"s": "d:T_equity", "p": ":definedBy", "o": "d:XS_a20_p1", "layer": "REL"}
        uses = _prem(t, ":usesTerm")
        assert (uses["o"], uses["rule"]) == ("d:T_equity", "CHAIN")
        assert _prem(uses, ":usesTerm") == {"s": "d:G02_a4_p1", "p": ":usesTerm", "o": "d:T_restricted", "layer": "REL"}
        follows = _prem(uses, ":termDependsOn")
        assert follows["rule"] == "SPO" and _prem(follows, ":adoptsTerm")["layer"] == "REL"
        d = di["trees"]["deferred"]              # 값을 외부에 맡긴 요건 — LLM 이 읽어 낸 사실 하나에 기댄다
        assert {(x["p"], x["layer"]) for x in _leaves(d)} >= {(":defersTo", "LLM"), (":statedIn", "REL")}
        a = di["trees"]["approval"]              # 승인 주체는 문서 종류에서 나온다
        assert a["rule"] == "HVB" and {x["layer"] for x in _leaves(a)} == {"REL", "STR"}
        two = di["trees"]["two_ways"]
        assert two["rule"] == "CHAIN" and {x["layer"] for x in _leaves(two)} <= {"ONTO", "REL", "LLM"}
        s = di["trees"]["disjoint"]              # 사모펀드와 투자중개업은 적혀 있지 않다 — 집합투자업의 서로소를 물려받았다
        # DB 가 적는 근거는 사실마다 하나다. 사슬로 만든 것이 적힐 수도, 그것을 뒤집은 것(대칭)이 적힐 수도 있다 — 뿌리의 규칙이 아니라 나무의 내용을 본다
        assert s is not None and "CHAIN" in {x.get("rule") for x in _walk(s)} and {x["layer"] for x in _leaves(s)} <= {"REL", "ONTO"}
        assert {(x["s"], x["p"], x["o"]) for x in _leaves(s) if x["layer"] == "REL"} >= {("d:sc_CIS", ":disjointScope", "d:sc_Brokerage"),
                                                                                         ("d:sc_PrivateFund", ":broaderScope", "d:sc_CIS")}
        assert (":disjointScope", "REL") in {(x["p"], x["layer"]) for x in _leaves(s)}
        assert {"CHAIN", "SPO", "SCO", "INV", "TRANS", "HVB"} <= set(di["rules"])
        assert sum(di["rules"].values()) == di["built"]["inferred"]["triples"]


# ── 답 2 ~ 12 ────────────────────────────────────────────────────────────────
class TestAnswers:
    def test_terms(self, di):
        users = {(_n(c), _n(x), _n(own)) for c, x, own, _ in P.internal_rows(di["q"]["term_users"], _internal(di))}
        assert users == {("c7", "R01_a40_p1", "T_equity"), ("c7", "R01_a40_p2", "T_restricted"), ("c7", "G02_a4_p1", "T_restricted"),
                         ("c7", "M01_n20-2", "T_restricted"), ("c9", "G03_a5", "T_ad"), ("c9", "M02_n15", "T_ad")}
        renamed = di["q"]["term_renamed"]                                             # 옛 이름을 쓴 단위 전부 — 외부 문서의 것도 온다
        assert P.internal_rows(renamed, _internal(di)) == [("d:c9", "d:G03_a5", "투자광고", "투자광고등"), ("d:c9", "d:M02_n15", "투자광고", "투자광고등")]
        assert ("d:c9", "d:XS_a12_p1", "투자광고", "투자광고등") in renamed

    def test_values(self, di):
        internal = _internal(di)
        raw = di["q"]["value_check"]                                                  # 요건이 받는 요건 전부 — 매뉴얼이 지침의 요건을 받는 줄도 온다
        assert ("d:ir_sched", "d:ir_review") in {(r[0], r[3]) for r in raw} and len(P.external_rows(raw, internal, at=8)) < len(raw)
        now = {_n(r[0]): (r[1], r[4], r[7]) for r in P.external_rows(raw, internal, at=8)}      # 외부 문서에 적힌 요건까지 따라간 것만
        assert now == {"ir_review": ("3", "3", "맞음"), "ir_sched": ("3", "3", "맞음"), "ir_keep": ("10", "5", "더 엄격(유지 가능)"),
                       "ir_keep2": ("3", "5", "고쳐야 함"), "ir_keep_e": ("5", "5", "맞음"), "ir_report": ("5", "10", "단위가 달라 사람 확인")}
        after = {(_n(r[0]), _n(r[1])): (_n(r[2]), r[3], r[6], r[9]) for r in di["q"]["value_impact"]}
        assert after == {("c5", "ir_review"): ("G03_a7_p1", "3", "7", "고쳐야 함"), ("c5", "ir_sched"): ("M02_n12-1", "3", "7", "고쳐야 함"),
                         ("c14", "ir_keep"): ("G03_a9_p1", "10", "7", "더 엄격(유지 가능)"), ("c14", "ir_keep2"): ("M02_n20-1", "3", "7", "고쳐야 함")}
        assert di["q"]["deferred"] == [("d:c14", "d:ir_def", "d:R01_a31_p2", "d:er_keep")]
        assert P.external_rows(di["q"]["inconsistent"], internal, at=5) == [("d:er_keep", "d:ir_keep2", "3", "d:ir_keep", "10", "d:XS_a12_p3")]

    def test_gap_and_where_to_put_it(self, di):
        assert di["q"]["gap"] == [("d:c6", "d:er_check", "d:XB_a2-8b2_p2")]          # 새 의무를 받는 내부 요건이 없다(c1 의 새 의무는 이미 받고 있다)
        internal = _internal(di)
        same_article = {(_n(c), _n(x), _n(u)) for c, _, x, u in P.internal_rows(di["q"]["place_same_article"], internal, at=2)}
        assert same_article == {("c1", "G03_a9_p1", "XS_a12_p3"), ("c1", "R01_a31_p1", "XS_a12"), ("c1", "R01_a31_p2", "XS_a12_p2"),
                                ("c1", "R01_a31_p2", "XS_a12_p3"), ("c3", "M01_n20", "XS_a30_i4"), ("c3", "R01_a52_i2", "XS_a30_i4")}
        same_topic = _by_change([(c, x) for c, _, x in P.internal_rows(di["q"]["place_same_topic"], internal, at=2)])
        assert same_topic == {"c1": {"G03_a5", "G09_a14", "M02_n12", "R01_a31"}, "c6": {"G03_a5", "G09_a14", "M02_n12", "R01_a31"}}

    def test_scope(self, di):
        """범위의 계층과 서로소는 추론이 주고, 단위가 따르는 범위와 판정은 앱이 한다(가까운 것이 이긴다 · 모든 짝이 서로소일 때만 뺀다)."""
        q = di["q"]
        sc = Scopes(q["scope_stated"], q["scope_pairs"], q["company_scopes"], di["parts"], q["units"])
        assert sc.resolve("d:M02_n12-1") == (frozenset({"d:sc_CIS"}), "d:M02") and sc.resolve("d:M02_n18") == (frozenset({"d:sc_PrivateFund"}), "d:M02_n18")
        assert sc.of("d:G09_a14") == {"d:sc_PrivateFund"} and sc.of("d:R01_a31") == frozenset() and sc.of("d:XS_a12_p2") == {"d:sc_FinInvest"}
        assert sc.is_disjoint("d:sc_PrivateFund", "d:sc_Brokerage")                  # 적혀 있지 않다 — 집합투자업의 서로소를 물려받았다(추론)
        tops = sorted(x for (x,) in q["internal_units"] if P.top_of(x, di["parts"]) == x)
        out, none = {}, []
        for c, target, _ in q["changes"]:
            ex = {_n(x) for x in tops if sc.excluded(x, target)}
            if ex:
                out[_n(c)] = ex
            if sc.not_applicable(target):
                none.append(_n(c))
        assert out == {"c1": {"G09_a14", "M02_n18"},                                  # 공모펀드에만 — 「공모와 사모 모두」 인 M02_n25 는 남는다
                       "c8": {"G09_a14", "M02_n12", "M02_n15", "M02_n18", "M02_n20", "M02_n25"}}
        assert none == ["c8"]                                                         # 투자중개업 — 회사가 하지 않는 업무

    def test_owner_and_approval(self, di):
        """소관 부서(문서의 소관에서)와 승인 주체(문서 종류에서)는 추론이 붙이고, 영향 받는 조문을 그것으로 묶어 세기는 앱이 한다."""
        q, internal = di["q"], _internal(di)
        owner_of, doc_of, approval_of = dict(q["owners"]), dict(q["units"]), dict(q["approvals"])
        assert owner_of["d:R01_a31_p1"] == "d:U_comp" and approval_of["d:G09"] == ":ChiefExecutive" and set(owner_of) <= internal
        hit: dict[str, set[str]] = {}
        for c, x in P.internal_rows(q["impact"], internal):
            hit.setdefault(_n(c), set()).add(x)

        def count(c: str) -> dict:
            return {(_n(ou), body[1:]): n for (ou, body), n in P.count_by_owner(hit[c], di["parts"], owner_of, doc_of, approval_of).items()}
        assert count("c5") == {("U_comp", "BoardOfDirectors"): 1, ("U_comp", "ChiefExecutive"): 3, ("U_mkt", "DepartmentHead"): 3}
        assert count("c12") == {("U_comp", "ChiefExecutive"): 2, ("U_comp", "DepartmentHead"): 1}
        assert q["responsible"] == [("d:M02_n12", "d:MKT_mgr", "d:U_mkt"), ("d:R01_a31", "d:CCO", "d:U_comp")]

    def test_renumbered(self, di):
        cited = P.internal_rows(di["q"]["renumbered_cited"], _internal(di))
        assert cited == [("d:c2", "d:M01_n20", ":basedOn", "d:XS_a30_i4", "제30조제4호", "제30조제5호"),
                         ("d:c2", "d:R01_a52_i2", ":cites", "d:XS_a30_i4", "제30조제4호", "제30조제5호")]

    def test_shared_basis(self, di):
        """한 외부 단위에 스스로 기대는 내부 단위의 수 — 질의가 아니라 한 단계 관계에서 앱이 센다(윗단위에서 물려받은 것은 세지 않는다)."""
        got = {_n(u): n for u, n in P.shared_basis(di["edges"], _internal(di)).items()}
        assert got == {"XB_a2-10_p1": 1, "XB_a2-1_i3": 2, "XS_a12": 1, "XS_a12_p2": 1, "XS_a12_p3": 2, "XS_a20_p1": 4, "XS_a20_p2": 1,
                       "XS_a20_p2_i1": 1, "XS_a30_i4": 2}                             # 정의 항(XS_a20_p1)에 가장 많이 몰려 있다

    def test_effective_dates(self, di):
        eff = {_n(c): (d, own, _n(who)) for c, _, d, own, who in di["q"]["effective"]}
        assert len(eff) == 14 and eff["c7"] == ("2026-07-01", "", "") and eff["c1"] == ("2027-01-04", "", "")
        assert eff["c6"] == ("2027-01-04", "2027-07-01", "sc_PrivateFund")            # 대상에 따라 다른 시행일

    def test_mutatis_and_exception(self, di):
        assert {(_n(x), p[1:], _n(y)) for x, p, y in di["q"]["special"]} == {("G02_a6", "appliesMutatis", "G02_a4"), ("G03_a11", "exceptionTo", "G03_a7"),
                                                                           ("M02_n15", "appliesMutatis", "M02_n12")}
        assert "G02_a6" in IMPACT["c7"] and "G03_a11" in IMPACT["c5"]                 # 내용이 없는 한 줄짜리 조문도 영향으로 나온다


# ── 층 바꾸기 · 더하기 ───────────────────────────────────────────────────────
class TestLayers:
    def test_replacing_the_change_layer_keeps_the_inference(self, di):
        """개정판을 올릴 때 바뀌는 것은 변경 층뿐이다 — 추론을 다시 하지 않고 답이 바뀐다."""
        one, back = di["chg_one"], di["chg_back"]
        internal = _internal(di)
        assert _layer_counts(one)["CHG"] == 11 and one["inferred"] == di["built"]["inferred"] and one["ready"]
        assert _by_change(P.internal_rows(di["chg_one_impact"], internal)) == {"c5": IMPACT["c5"]}
        assert {(_n(r[1]), r[9]) for r in di["chg_one_value"]} == {("ir_review", "고쳐야 함"), ("ir_sched", "고쳐야 함")}
        assert _layer_counts(back) == _layer_counts(di["built"]) and back["inferred"] == di["built"]["inferred"]
        assert _by_change(P.internal_rows(di["chg_back_impact"], internal)) == IMPACT

    def test_the_layer_is_swapped_by_dml_and_its_statistics_follow_only_when_far_off(self, di):
        """지우고 넣기는 한 트랜잭션의 DML 이다(그래프를 비우는 DDL 은 질의의 커서를 모두 무효로 만든다). 통계는 열 배 넘게 어긋났을 때만 다시 모은다."""
        full = di["facts"]["CHG"]
        assert G.stats_off(full, 11) and G.stats_off(11, full) and not G.stats_off(full, full)
        assert _keys(di["chg_one"]) == ["clear:CHG", "insert:CHG", "stats:CHG"]          # 130줄로 모은 통계 → 11줄
        assert _keys(di["chg_back"]) == ["clear:CHG", "insert:CHG", "stats:CHG"]         # 11줄 → 130줄
        assert _keys(di["chg_same"]) == ["clear:CHG", "insert:CHG"] and di["chg_same"]["ready"]
        assert "DELETE FROM" in di["chg_same"]["steps"][0]["sql"] and _layer_counts(di["chg_same"]) == _layer_counts(di["built"])

    def test_an_interrupted_build_is_finished_without_inferring_again(self, di):
        """묶음이 없는 채로 남은 것(추론까지 끝나고 끊겼다) — 추론은 그대로 두고 묶음과 통계만 한다."""
        gone, done = di["no_collection"], di["finished"]
        assert not gone["ready"] and not gone["collection"]["exists"] and gone["inferred"]["status"] == "VALID"
        assert _keys(done) == ["collection", "stats"] and done["ready"] and done["inferred"] == di["built"]["inferred"]

    def test_finishing_waits_for_an_inference_that_is_still_running(self, di):
        """추론이 DB 에서 도는 동안 부른 마무리는 끝나기를 기다린다 — 그동안 추론의 상태만 보면 실패한 것과 가릴 수 없다."""
        running, status_then = di["seen_running"]
        assert running is True and status_then != "VALID"
        waited = [s for s in di["finish_meanwhile"]["steps"] if s["key"] == "infer"]
        assert len(waited) == 1 and waited[0]["status"] == "done" and "기다렸다" in waited[0]["label"]
        assert _keys(di["finish_meanwhile"]) == ["infer", "stats"] and di["finish_meanwhile"]["ready"]      # 지우지도, 추론을 또 부르지도 않았다

    def test_a_cancelled_inference_is_dropped_and_done_again(self, di):
        """추론 호출이 취소되면(제한 시간) 끝나지 못한 추론 그래프가 `FAILED` 로 남는다 — 도는 것이 없으면 마무리가 그것을 지우고 처음부터 다시 한다.

        처음부터 다시 한 추론(다 들어 있는 그래프를 한 번에)은 나눠 한 추론과 **같은 줄**을 만든다 — 만들기가 추론을 나눠 해도 되는 근거다.
        """
        assert "DPY-4024" in di["cancel_error"] and di["cancelled"][0] == "FAILED"
        rec = di["recovered"]
        assert _keys(rec) == ["drop", "infer", "collection", "stats"] and rec["ready"] and rec["inferred"]["status"] == "VALID"
        assert rec["inferred"]["triples"] == di["again"]["inferred"]["triples"] and di["after_recovery"] == di["fresh_answer"]
        assert di["inferred_at_once"] == di["inferred_in_steps"] and len(di["inferred_at_once"]) == rec["inferred"]["triples"]

    def test_adding_facts_then_inferring_only_what_was_added(self, di):
        added, again = di["added"], di["again"]
        base = _layer_counts(di["built"])
        assert added["inferred"]["status"] == "INCOMPLETE" and not added["ready"] and G.stale_status(added) == "INCOMPLETE"
        assert not [s for s in added["steps"] if s["key"] == "infer"]
        assert isinstance(di["stale_refused"], str)                                   # 낡은 추론으로는 그냥 답하지 않는다
        assert ("d:G03_a13",) in di["stale_written"]                                  # 적힌 사실은 바로 보인다
        after, more = _layer_counts(again), di["more"]
        assert (more["STR"], more["REL"], more["ATT"]) == (2 * 14, 13, 14) and more["LLM"] == more["CHG"] == 0
        assert all(after[k] == base[k] + more[k] for k in ("STR", "REL", "LLM", "ATT", "CHG"))      # 같은 사실을 두 번 넣어도 한 번
        assert _keys(again) == ["insert:REL", "infer", "stats"]
        assert again["inferred"]["status"] == "VALID" and again["ready"] and again["inferred"]["triples"] > di["built"]["inferred"]["triples"]
        internal_now = _internal(di) | {"d:G03_a13"}
        assert _by_change(P.internal_rows(di["fresh_answer"], internal_now)) == {"c10": IMPACT["c10"] | {"G03_a13"}}
        assert _by_change(P.internal_rows(di["stale_answer"], internal_now)) == {"c10": IMPACT["c10"]}      # 상태를 주면 옛 추론 결과로 답한다
        assert di["nothing_to_do"]["steps"] == []                                     # 낡지 않았으면 추론을 부르지 않는다

    def test_nothing_is_left_and_the_sample_graph_is_untouched(self, di):
        assert di["dropped"]["leftovers"] == []
        assert di["sample_after"] == di["sample_before"]
        if di["sample_before"]["triples"]:
            assert all(status == "VALID" for _, status, _ in di["sample_before"]["inferred"])
