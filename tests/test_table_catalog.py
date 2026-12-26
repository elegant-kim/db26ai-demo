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
from scripts import gen_table_doc as D11

ROOT = Path(__file__).resolve().parent.parent
DOC = D11.DOC.read_text(encoding="utf-8")
PAST = re.compile(r"sql/setup/(41|42)\.|sql/setup/selectAI_|sql/test/")            # 옛 환경에서 한 번 돌린 것


def _sources(*folders: str) -> list[Path]:
    return [p for f in folders for p in sorted((ROOT / f).rglob("*")) if p.suffix in {".py", ".sql", ".ts", ".vue", ".md", ".json"} and not PAST.search(str(p.relative_to(ROOT)))]


class TestCatalog:
    def test_the_manual_is_generated_from_here(self):
        assert D11.render(DOC) == DOC, "scripts/gen_table_doc.py 로 표를 다시 만든다"

    def test_every_name_follows_the_rule(self):
        assert [p for n in G.TABLES if (p := G.problem(n))] == []
        assert all(len(c) == 3 for c in G.CODES) and set(G.SH) <= set(G.TABLES)
        used = {n[:3] for n in G.TABLES if n not in G.EXEMPT}
        assert used == set(G.CODES)                                                       # 쓰지 않는 코드도, 적지 않은 코드도 없다

    @pytest.mark.parametrize("name", ["DOCUMENTS", "DI_DOC", "DIA", "DIA_", "DIA_doc", "XYZ_DOC", "APP2_LOG", "MY_TABLE"])
    def test_a_name_outside_the_rule_is_refused(self, name):
        assert "꼴이 아닙니다" in G.problem(name)

    def test_the_code_creates_only_registered_tables(self):
        """CREATE TABLE 을 쓴 자리마다 — 새 테이블을 적지 않고 만들면 여기서 떨어진다."""
        made = {(m.group(1).upper(), str(p.relative_to(ROOT))) for p in _sources("app", "scripts", "sql") for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?([A-Za-z][A-Za-z0-9_]+)\b(?! IS)", p.read_text(encoding="utf-8"))}
        assert {x for x in made if G.find(x[0]) is None} == set()

    def test_the_old_names_do_not_come_back(self):
        """소문자 documents · di_scope · di_scenario 는 일반 낱말과 모듈 이름이기도 해서 대문자만 본다."""
        old = "|".join(sorted(map(re.escape, G.RENAMED), key=len, reverse=True))
        plain = "|".join(sorted((re.escape(n.lower()) for n in G.RENAMED if n not in ("DOCUMENTS", "DI_SCOPE", "DI_SCENARIO")), key=len, reverse=True))
        rx = re.compile(rf"(?<![A-Za-z0-9_])(?:{old}|{plain})(?![A-Za-z0-9_])")
        files = [*_sources("app", "scripts", "sql", "tests", "web/src", "docs/guides", "docs/design"), ROOT / "CLAUDE.md", ROOT / "docs" / "개발노하우.md", ROOT / "main.py"]
        skip = {"table_catalog.py", "test_table_catalog.py", "11_테이블_설계서.md"}
        assert {(str(p.relative_to(ROOT)), m.group(0)) for p in files if p.name not in skip for m in rx.finditer(p.read_text(encoding="utf-8"))} == set()

    @pytest.mark.parametrize("name, want", [("DEMO_RDF#RDF_LINK$", "RDF"), ("DM$P5MULTILINGUAL_E5_BASE", "ONNX"), ("DR$VEC_CHUNK_HVI$I", "하이브리드"), ("OCI_SH_PROFILE_FEEDBACK_VECINDEX$VECTAB", "Few-shot"),
                                            ("DIA_OWN_GLOSSARY$SEMCACHE", "Semantic"), ("VECTOR$VEC_CHUNK_HNSW$1_2_0$HNSW_CHECKPOINTS", "HNSW"), ("DIA_LINK", "조항 간 관계")])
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
        assert ddl.startswith("CREATE OR REPLACE FUNCTION DIA_GLOSSARY(p_request IN CLOB) RETURN CLOB") and ddl.endswith("END;")
        assert ddl.count("\n  put('") >= len(S.GLOSSARY) and all(t.replace("'", "''") in ddl for t, _ in S.GLOSSARY)
        assert "'Renumbered'" not in "".join(t for t, _ in S.GLOSSARY) and "CHANGE_TYPE = ''Renumbered''" in ddl      # 글 안의 따옴표는 겹쳐 쓴다

    @pytest.mark.parametrize("space", ["", "own; DROP", "Own", "a'b", "가상"])
    def test_a_name_that_cannot_be_an_identifier_is_refused(self, space):
        with pytest.raises(ValueError, match="문서 세트의 키"):
            S.profile_name(space)

    def test_the_call_on_the_screen(self):
        tool = N.NlSql("own", "O", None, None, {}, {"d:G_a1": (7, "a1")})
        assert "prompt       => 'it''s 언제?'" in tool.call("it's 언제?") and "'DIA_OWN_PROFILE'" in tool.call("")
        assert tool.where("d:G_a1") == "DOC_ID = 7, ADDR = 'a1'" and tool.where("d:없음") == ""

    def test_the_prompt_is_made_readable(self):
        assert S.readable('[{"role":"SYSTEM","content":[{"type":"TEXT","text":"가"}]},{"role":"USER","content":[{"type":"TEXT","text":"나"}]}]') == "[SYSTEM]\n가\n\n[USER]\n나"
        assert S.readable("글") == "글"

    def test_the_tables_of_a_statement(self):
        assert N.used("SELECT 1 FROM \"O\".\"DIA_LINK\" l JOIN dia_doc d ON 1 = 1 JOIN DIA_DOCX x ON 1 = 1") == ["DIA_DOC", "DIA_LINK"]


@pytest.fixture(scope="module")
def db(client):
    async def read():
        conn = await connect_standalone(call_timeout_ms=60_000)
        try:
            tables = dict(await T._rows(conn, "SELECT t.table_name, c.comments FROM user_tables t LEFT JOIN user_tab_comments c ON c.table_name = t.table_name"))
            got = await S.registered(conn, "own")
            objects = await T._rows(conn, "SELECT object_name FROM user_objects WHERE object_type IN ('VIEW', 'PROPERTY GRAPH', 'FUNCTION', 'PROCEDURE', 'PACKAGE', 'TRIGGER') "
                                          "UNION SELECT index_name FROM user_indexes WHERE SUBSTR(table_name, 4, 1) = '_' AND index_name NOT LIKE 'SYS\\_%' ESCAPE '\\'")
            mine = sorted(n for (n,) in objects if not re.search(r"[$#]", n) and not n.startswith(("OCI_SH_", "EVAL_SH_", "PYTEST_")))
            return tables, got, await S.terms(conn, "own", "통보 기한은?") if got else [], mine, (await D.model(conn, "own"))["total"]
        finally:
            await conn.close()
    return asyncio.run(read())


class TestDatabase:
    """실제 DB — 읽기만."""

    def test_every_table_has_an_entry(self, db):
        assert [n for n in db[0] if G.find(n) is None] == []

    def test_every_other_object_starts_with_a_code(self, db):
        """뷰, 그래프, 함수, 이름 붙은 인덱스. Oracle 이 만든 것(`$`, `#`)과 SH 를 보는 프로필에 딸린 것(OCI_SH_, EVAL_SH_)은 뺀다."""
        assert [n for n in db[3] if n[:4] not in {f"{c}_" for c in G.CODES}] == []

    def test_the_old_tables_are_gone(self, db):
        """옛 코드의 서버가 다시 뜨면 빈 DOCUMENTS 를 만들 수 있다."""
        assert set(db[0]) & set(G.RENAMED) == set()

    def test_the_screen_counts_only_our_tables(self, db):
        """테이블 모델 화면의 「전체 n개」 — Oracle 이 만든 저장소(`DIA_…$SEMCACHE`)를 세지 않는다."""
        assert db[4] == sum(n.startswith("DIA_") for n in G.TABLES)

    def test_the_comments_say_the_use(self, db):
        assert {n for n, e in G.TABLES.items() if e.comment and n in db[0] and db[0][n] != e.desc} == set()

    def test_the_profile_is_registered(self, db):
        _, got, terms, *_ = db
        if got is None:
            pytest.skip("DIA_OWN_PROFILE 이 등록되어 있지 않다 — scripts/di_select_ai.py own --setup")
        assert tuple(got["tables"]) == S.TABLES and got["source"] == S.source_name("own") and got["instructions"].startswith(S.INSTRUCTIONS) and got["annotations"] >= 60
        names = [t["term"] for t in terms]
        assert [t for t, _ in S.GLOSSARY] == names[:len(S.GLOSSARY)] and any(n.startswith(S.CHANGES) for n in names)      # 고정 용어 다음에 테이블에서 읽은 것


class TestSelfcheck:
    def test_the_profile_of_the_live_demo(self):
        from app import selfcheck as K
        ok = {"tables": list(S.TABLES), "source": "DIA_OWN_GLOSSARY"}
        assert K.judge_rule_profile("P", ok, 19) == K.Result(K.OK, "테이블 7개 · 업무 용어 19건")
        assert [K.judge_rule_profile("P", got, n).status for got, n in ((None, 0), (ok, 0), ({**ok, "source": ""}, 5))] == [K.WARN] * 3
