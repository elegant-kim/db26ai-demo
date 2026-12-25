"""스키마의 테이블마다 용도가 적혀 있나 — `app/table_catalog.py`, 매뉴얼의 「테이블 설계서」(docs/guides/11), 테이블 주석. 그리고 규정 문서의 Select AI 등록(`app/di_select_ai.py`).

위의 셋은 DB 없이, 「실제 DB」 는 서버가 DB 에 닿을 때만.
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

from app import di_nlsql as N
from app import di_select_ai as S
from app import di_store as T
from app import di_tables as D
from app import table_catalog as G
from app.database import connect_standalone

DOC = (Path(__file__).resolve().parent.parent / "docs" / "guides" / "11_테이블_설계서.md").read_text(encoding="utf-8")


class TestCatalog:
    def test_the_manual_says_the_same(self):
        assert [n for n, e in G.TABLES.items() if f"| `{n}` | {e.desc} |" not in DOC] == []
        assert [p.shape for p in G.PATTERNS if f"`{p.shape}`" not in DOC] == []
        listed = set(re.findall(r"^\| `([A-Z][A-Z0-9_$]+)` \|", DOC, re.M)) - {"RETAIL_DEMO_PROFILE", "RULE_OWN_PROFILE"}
        assert listed <= set(G.TABLES)                                                    # 문서에만 있는 테이블이 없다

    @pytest.mark.parametrize("name, want", [("DEMO_RDF#RDF_LINK$", "RDF"), ("DM$P5MULTILINGUAL_E5_BASE", "ONNX"), ("DR$DOC_CHUNKS_HVI$I", "하이브리드"), ("OCI_SH_PROFILE_FEEDBACK_VECINDEX$VECTAB", "Few-shot"),
                                            ("RULE_OWN_GLOSSARY$SEMCACHE", "Semantic"), ("VECTOR$DOC_CHUNKS_HNSW_IDX$1_2_0$HNSW_CHECKPOINTS", "HNSW"), ("DI_LINK", "조항 간 관계")])
    def test_a_name_leads_to_its_use(self, name, want):
        assert want in G.find(name).desc

    def test_an_unknown_table_is_unknown(self):
        assert G.find("SOMETHING_NEW") is None and G.find("DEMO_NEW") is None


class TestSelectAi:
    def test_the_annotations_describe_columns_that_exist(self):
        got = S.annotations()
        assert set(S.TABLES) <= set(got) and all(set(cols) - {"_table"} <= {c.upper() for c in D.TABLES[t].columns} for t, cols in got.items())
        assert all(text and len(text) < 400 for cols in got.values() for text in cols.values())

    def test_the_table_model_marks_the_same_tables(self):
        assert {n for n, t in D.TABLES.items() if D.SELECT_AI in t.uses} == set(S.TABLES)

    def test_the_function_holds_every_fixed_term(self):
        ddl = S.function_ddl()
        assert ddl.startswith("CREATE OR REPLACE FUNCTION RULE_GLOSSARY(p_request IN CLOB) RETURN CLOB") and ddl.endswith("END;")
        assert ddl.count("\n  put('") >= len(S.GLOSSARY) and all(t.replace("'", "''") in ddl for t, _ in S.GLOSSARY)
        assert "'Renumbered'" not in "".join(t for t, _ in S.GLOSSARY) and "CHANGE_TYPE = ''Renumbered''" in ddl      # 글 안의 따옴표는 겹쳐 쓴다

    @pytest.mark.parametrize("space", ["", "own; DROP", "Own", "a'b", "가상"])
    def test_a_name_that_cannot_be_an_identifier_is_refused(self, space):
        with pytest.raises(ValueError, match="문서 세트의 키"):
            S.profile_name(space)

    def test_the_call_on_the_screen(self):
        tool = N.NlSql("own", "O", None, None, {}, {"d:G_a1": (7, "a1")})
        assert "prompt       => 'it''s 언제?'" in tool.call("it's 언제?") and "'RULE_OWN_PROFILE'" in tool.call("")
        assert tool.where("d:G_a1") == "DOC_ID = 7, ADDR = 'a1'" and tool.where("d:없음") == ""

    def test_the_prompt_is_made_readable(self):
        assert S.readable('[{"role":"SYSTEM","content":[{"type":"TEXT","text":"가"}]},{"role":"USER","content":[{"type":"TEXT","text":"나"}]}]') == "[SYSTEM]\n가\n\n[USER]\n나"
        assert S.readable("글") == "글"

    def test_the_tables_of_a_statement(self):
        assert N.used("SELECT 1 FROM \"O\".\"DI_LINK\" l JOIN di_doc d ON 1 = 1 JOIN DI_DOCX x ON 1 = 1") == ["DI_DOC", "DI_LINK"]


@pytest.fixture(scope="module")
def db(client):
    async def read():
        conn = await connect_standalone(call_timeout_ms=60_000)
        try:
            tables = dict(await T._rows(conn, "SELECT t.table_name, c.comments FROM user_tables t LEFT JOIN user_tab_comments c ON c.table_name = t.table_name"))
            got = await S.registered(conn, "own")
            return tables, got, await S.terms(conn, "own", "통보 기한은?") if got else []
        finally:
            await conn.close()
    return asyncio.run(read())


class TestDatabase:
    """실제 DB — 읽기만."""

    def test_every_table_has_an_entry(self, db):
        assert [n for n in db[0] if G.find(n) is None] == []

    def test_the_comments_say_the_use(self, db):
        assert {n for n, e in G.TABLES.items() if e.comment and n in db[0] and db[0][n] != e.desc} == set()

    def test_the_profile_is_registered(self, db):
        _, got, terms = db
        if got is None:
            pytest.skip("RULE_OWN_PROFILE 이 등록되어 있지 않다 — scripts/di_select_ai.py own --setup")
        assert tuple(got["tables"]) == S.TABLES and got["source"] == S.source_name("own") and got["instructions"].startswith(S.INSTRUCTIONS) and got["annotations"] >= 60
        names = [t["term"] for t in terms]
        assert [t for t, _ in S.GLOSSARY] == names[:len(S.GLOSSARY)] and any(n.startswith(S.CHANGES) for n in names)      # 고정 용어 다음에 테이블에서 읽은 것


class TestSelfcheck:
    def test_the_profile_of_the_live_demo(self):
        from app import selfcheck as K
        ok = {"tables": list(S.TABLES), "source": "RULE_OWN_GLOSSARY"}
        assert K.judge_rule_profile("P", ok, 19) == K.Result(K.OK, "테이블 7개 · 업무 용어 19건")
        assert [K.judge_rule_profile("P", got, n).status for got, n in ((None, 0), (ok, 0), ({**ok, "source": ""}, 5))] == [K.WARN] * 3
