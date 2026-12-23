"""문서 변경 영향도 분석 — 뽑은 것을 표(`DI_*`)에 넣고 읽기(`app/di_store.py`). 앞의 것은 DB 없이, 뒤의 것은 실제 DB 에서(10초쯤).

DB 테스트는 **테스트 전용 묶음 `pytest_store`** 만 만들고 지운다 — Mac 과 운영이 같은 DB 라 다른 묶음은 건드리지 않고, 끝에 그 줄 수가 그대로인지도 본다.
한 번의 흐름(`_scenario`)을 돌려 결과를 모아 두고 테스트마다 그 결과를 본다(DB 를 여러 번 채우지 않게).

지키는 것: ① 표본 원고에서 뽑은 것을 넣고 다시 읽으면 똑같다(조문의 나무 · 인용 · 용어 · 쓰임 · 요건 · 역할과 범위), 표의 글로 다시 뽑아도 같다
② 두 번 넣어도 줄이 늘지 않고 용어와 요건의 번호가 그대로다 ③ 다시 뽑아도 LLM · 사람이 넣은 것은 남고, 사람이 뺀 것은 되살아나지 않는다
④ 계열의 첫 판만 정체성이 정해진다 ⑤ 같은 판을 두 번 올리면 거부, 다시 올리기는 그 판만 갈아 끼운다 ⑥ 묶음을 지우면 아무것도 남지 않는다.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from app import di_extract as X
from app import di_split as S
from app import di_store as T
from app.database import connect_standalone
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
async def _scenario() -> dict:
    corpus = Corpus.load(str(SAMPLE))
    got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
    out: dict = {"got": got}
    conn = await connect_standalone(call_timeout_ms=60000)

    async def one(sql, **b):
        return (await T._rows(conn, sql, **b))[0]

    async def others():
        return (await T._rows(conn, "SELECT space_key, (SELECT COUNT(*) FROM di_doc d WHERE d.space_key = s.space_key) FROM di_space s "
                                    "WHERE space_key <> :k ORDER BY space_key", k=KEY))

    ids = ("SELECT 'T', t.term_id, t.term_key FROM di_term t JOIN di_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :k UNION ALL "
           "SELECT 'Q', q.req_id, q.req_key FROM di_req q JOIN di_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k")
    try:
        await T.drop_space(conn, KEY)                                            # 앞의 실행이 끊겨 남은 것
        await conn.commit()
        out["others_before"] = await others()
        await T.save_space(conn, KEY, PREFIX, "테스트", corpus.space)
        for k in sorted(got):
            await T.put_doc(conn, KEY, got[k].doc, T.DocMeta(filename=f"{k[0]}.pdf"))
        await T.put_facts(conn, KEY, got, lib)
        await conn.commit()

        # ① 읽은 것 = 넣은 것
        out["back"] = await T.read_space(conn, KEY)
        roles, scopes = await T.read_names(conn, KEY)
        out["again"] = X.extract_space(await T.read_docs(conn, KEY), roles=roles, scopes=scopes)[0]
        out["counts"] = await T.counts(conn, KEY)
        out["aligned"] = {(c, v): (a, n, p) for c, v, a, n, p in await T._rows(
            conn, "SELECT d.doc_code, d.version_label, d.aligned, COUNT(*), COUNT(c.prov_id) FROM di_doc d JOIN di_clause c ON c.doc_id = d.doc_id "
                  "WHERE d.space_key = :k GROUP BY d.doc_code, d.version_label, d.aligned", k=KEY)}

        # ② 한 번 더
        before = sorted(await T._rows(conn, ids, k=KEY))
        await T.put_facts(conn, KEY, got, lib)
        out["same_ids"] = before == sorted(await T._rows(conn, ids, k=KEY)) and len(before) > 0
        out["counts2"] = await T.counts(conn, KEY)

        # ③ LLM 과 사람이 손댄 것
        link, cited = await one("SELECT l.link_id, l.cited_as FROM di_link l JOIN di_doc d ON d.doc_id = l.doc_id WHERE d.space_key = :k AND l.dst_clause_id IS NOT NULL "
                                "ORDER BY l.link_id FETCH FIRST 1 ROW ONLY", k=KEY)
        await T._run(conn, "UPDATE di_link SET active = 0 WHERE link_id = :i", i=link)
        src, dst = await one("SELECT MIN(q.req_id), MAX(q.req_id) FROM di_req q JOIN di_doc d ON d.doc_id = q.doc_id WHERE d.space_key = :k", k=KEY)
        await T._run(conn, "INSERT INTO di_req_link (req_id, to_req_id, layer, why) VALUES (:a, :b, 'LLM', '테스트')", a=src, b=dst)
        cl, term = await one("SELECT (SELECT MAX(c.clause_id) FROM di_clause c JOIN di_doc d ON d.doc_id = c.doc_id WHERE d.space_key = :k), "
                             "(SELECT MIN(t.term_id) FROM di_term t JOIN di_doc d ON d.doc_id = t.doc_id WHERE d.space_key = :k) FROM dual", k=KEY)
        await T._run(conn, "INSERT INTO di_term_use (clause_id, term_id, layer) VALUES (:c, :t, 'HUMAN')", c=cl, t=term)
        tag = await one("SELECT g.clause_id, g.tag_kind, g.tag_key FROM di_clause_tag g JOIN di_clause c ON c.clause_id = g.clause_id JOIN di_doc d ON d.doc_id = c.doc_id "
                        "WHERE d.space_key = :k ORDER BY g.clause_id, g.tag_key FETCH FIRST 1 ROW ONLY", k=KEY)
        await T._run(conn, "UPDATE di_clause_tag SET confirmed = 1, layer = 'HUMAN' WHERE clause_id = :c AND tag_kind = :t AND tag_key = :g", c=tag[0], t=tag[1], g=tag[2])
        await T.put_facts(conn, KEY, got, lib)
        out["kept"] = {
            "link_off": await one("SELECT active FROM di_link WHERE link_id = :i", i=link),
            "link_twin": await one("SELECT COUNT(*) FROM di_link a JOIN di_link b ON b.src_clause_id = a.src_clause_id AND b.dst_clause_id = a.dst_clause_id "
                                   "AND b.cited_as = a.cited_as AND b.link_id <> a.link_id WHERE a.link_id = :i", i=link),
            "req_link": await one("SELECT COUNT(*) FROM di_req_link WHERE req_id = :a AND to_req_id = :b AND layer = 'LLM'", a=src, b=dst),
            "term_use": await one("SELECT COUNT(*) FROM di_term_use WHERE clause_id = :c AND term_id = :t AND layer = 'HUMAN'", c=cl, t=term),
            "tag": await one("SELECT confirmed, layer FROM di_clause_tag WHERE clause_id = :c AND tag_kind = :t AND tag_key = :g", c=tag[0], t=tag[1], g=tag[2]),
        }
        await conn.rollback()

        # ⑤ 같은 판 — 거부 · 갈아 끼우기. 긴 글(별표 하나가 4만 자)도
        k = ("M02", next(v for c, v in got if c == "M02"))
        try:
            await T.put_doc(conn, KEY, got[k].doc)
            out["dup"] = None
        except T.StoreError as e:
            out["dup"] = str(e)
        await T.put_doc(conn, KEY, got[k].doc, replace=True)
        await T.put_facts(conn, KEY, got, lib)
        out["after_replace"] = T.differences(got, await T.read_space(conn, KEY))
        out["counts3"] = await T.counts(conn, KEY)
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
        await conn.rollback()
        out["after_rollback"] = await T.counts(conn, KEY)
    finally:
        try:
            await conn.rollback()
            out["dropped"] = await T.drop_space(conn, KEY)
            await conn.commit()
            out["left"] = await T.counts(conn, KEY)
            out["left_dict"] = [(await one(f"SELECT COUNT(*) FROM {t} WHERE space_key = :k", k=KEY))[0]
                                for t in ("di_space", "di_scope", "di_scope_disjoint", "di_org", "di_topic")]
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
        assert T.differences(run["got"], run["again"]) == []          # 표의 글과 사전으로 다시 뽑아도 같다
        assert run["counts"]["di_doc"] == 14 and run["counts"]["di_link"] == sum(len(e.cites) for e in run["got"].values())

    def test_only_the_first_version_has_its_identity(self, run):
        first: dict[str, str] = {}
        for code, version in sorted(run["got"]):
            first.setdefault(code, version)
        for (code, version), (aligned, n, with_prov) in run["aligned"].items():
            assert (aligned, with_prov) == ((1, n) if first[code] == version else (0, 0)), (code, version)
        assert run["counts"]["di_prov"] == sum(n for a, n, _ in run["aligned"].values() if a)

    def test_twice_is_the_same(self, run):
        assert run["same_ids"]
        assert run["counts2"] == run["counts"]

    def test_llm_and_human_rows_survive(self, run):
        k = run["kept"]
        assert k["req_link"] == (1,) and k["term_use"] == (1,) and k["tag"] == (1, "HUMAN")

    def test_removed_link_does_not_come_back(self, run):
        assert run["kept"]["link_off"] == (0,)
        assert run["kept"]["link_twin"] == (0,)

    def test_same_version_is_refused_or_replaced(self, run):
        assert run["dup"] and "이미 올라와 있는 판" in run["dup"]
        assert run["after_replace"] == []
        assert run["counts3"] == run["counts"]

    def test_long_text_and_mismatch(self, run):
        assert run["long_len"] > 32767 and run["long"]
        assert run["mismatch"] and "LONG" in run["mismatch"]

    def test_nothing_is_written_without_commit(self, run):
        assert run["after_rollback"] == run["counts"]

    def test_drop_leaves_nothing_and_touches_nothing_else(self, run):
        assert run["dropped"] and set(run["left"].values()) == {0} and run["left_dict"] == [0] * 5
        assert run["others_after"] == run["others_before"]
