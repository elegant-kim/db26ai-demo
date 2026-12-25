"""메뉴 균형 맞추기 — ③ Graph · ⑤ OCI 환경 모니터링. DB · 서버 없이 돈다."""
import pytest

from app import envask as ea
from app import envgraph as eg
from app.envask import check_sql
from app.envgraph import COMPARE_QUERIES
from app.routers.envgraph import EnvCompareRequest


class TestCheckSql:
    """Select AI 가 만든 문장의 거름망 — 주석 · 글을 걷은 토큰으로 FROM 절의 객체와 함수를 본다."""

    @pytest.mark.parametrize("sql", [
        "SELECT display_name FROM env_resource WHERE resource_type = 'Instance' AND is_running",
        "SELECT p.name, COUNT(*) AS n, COUNT(CASE WHEN r.is_running THEN 1 END) FROM SAMPLE1.ENV_PROJECT p LEFT JOIN SAMPLE1.ENV_RESOURCE r ON r.project_key = p.project_key GROUP BY p.name",
        "SELECT * FROM env_finding f JOIN env_resource r ON r.ocid = f.ocid WHERE f.rule_key IN ('EXPIRED') FETCH FIRST 10 ROWS ONLY",
        "WITH last AS (SELECT MAX(run_id) AS id FROM env_run) SELECT c.change_type, c.display_name FROM env_change c, last WHERE c.run_id = last.id",
        "SELECT r.display_name, JSON_VALUE(r.tags, '$.freeform.Purpose') FROM env_resource r WHERE r.time_created < SYSTIMESTAMP - INTERVAL '30' DAY",
        'SELECT DISTINCT n FROM GRAPH_TABLE("SAMPLE1"."ENV_GRAPH" MATCH (a IS OCI_RESOURCE) -[e IS RELATES]-> (d IS OCI_RESOURCE) '
        "WHERE d.DISPLAY_NAME = 'corp-adb-main' AND e.REL_TYPE = 'USES' COLUMNS (a.DISPLAY_NAME AS n))",
        "SELECT DISTINCT b FROM GRAPH_TABLE(env_graph MATCH (b IS OCI_RESOURCE) -[e IS RELATES WHERE e.REL_TYPE <> 'IN_COMPARTMENT']->{1,3} (a IS OCI_RESOURCE) "
        "WHERE a.DISPLAY_NAME = 'x' COLUMNS (b.DISPLAY_NAME AS b)) g ORDER BY g.b",
        'SELECT n, COUNT(*) FROM GRAPH_TABLE("SAMPLE1"."ENV_GRAPH" MATCH (user_res IS "OCI_RESOURCE") -[IS "BELONGS_TO"]-> (p IS PROJECT) '
        "COLUMNS (p.NAME AS n, user_res.OCID AS o)) GROUP BY n",
    ])
    def test_예시_질문이_만드는_모양은_통과한다(self, sql):
        assert check_sql(sql, "SAMPLE1") is None, check_sql(sql, "SAMPLE1")

    @pytest.mark.parametrize("sql", [c[side].replace("{T}", "SAMPLE1.") for c in COMPARE_QUERIES for side in ("sql", "pgq")])
    def test_저장소의_비교_질의는_통과한다(self, sql):
        assert check_sql(sql, "SAMPLE1") is None, check_sql(sql, "SAMPLE1")

    @pytest.mark.parametrize("sql", [
        "SELECT * FROM ai_query_log /* ENV_ */",
        "SELECT * FROM ai_query_log -- ENV_RESOURCE\n",
        "SELECT 'ENV_' FROM dual",
        "SELECT httpuritype('http://x').getclob() FROM env_resource",
        "SELECT \"HTTPURITYPE\"('http://x') FROM env_resource",
        "SELECT SYS_CONTEXT('USERENV','SESSION_USER') FROM env_run",
        "SELECT * FROM env_run, ai_query_log",
        "SELECT * FROM env_run r JOIN ai_query_log l ON 1 = 1",
        "SELECT (SELECT MAX(question) FROM ai_query_log) FROM env_run",
        "SELECT * FROM (env_run CROSS JOIN ai_query_log)",
        "SELECT dbms_random.value FROM env_run",
        "SELECT apex_util.x FROM env_run",
        "SELECT * FROM TABLE(some_fn()), env_run",
        "SELECT * FROM GRAPH_TABLE(other_graph MATCH (a) COLUMNS (a.x AS x))",
        "SELECT * FROM GRAPH_TABLE(env_graph MATCH (a) COLUMNS (my_fn(a.ocid) AS x))",
        "SELECT * FROM OCIENV.env_resource",
        "SELECT * FROM GRAPH_TABLE(OCIENV.env_graph MATCH (a) COLUMNS (a.ocid AS x))",
        "SELECT * FROM env_resource@remote",
    ])
    def test_다른_객체와_함수는_거른다(self, sql):
        assert check_sql(sql, "SAMPLE1"), sql


# ── JOIN · MATCH 비교의 직접 입력 ────────────────────────────────

EXAMPLES = [(i, side, q[side]) for i, q in enumerate(eg.COMPARE_QUERIES) for side in ("sql", "pgq")]


@pytest.mark.parametrize("owner,prefix", [("DEMO", ""), ("OCIENV", ""), ("OCIENV", "OCIENV.")])
@pytest.mark.parametrize("index,side,template", EXAMPLES)
def test_examples_pass_verbatim(index, side, template, owner, prefix):
    sql = template.replace("{T}", prefix)
    assert ea.check_sql(sql, owner) is None
    assert ea.check_custom(sql, owner, True) is None      # 가림 상태에서도 예시는 실행된다


def test_list_gives_example_text_without_schema():
    for q, src in zip(eg.compare_queries(), eg.COMPARE_QUERIES, strict=True):
        assert q["sql"] == src["sql"].replace("{T}", "") and q["pgq"] == src["pgq"].replace("{T}", "")


@pytest.mark.parametrize("sql", [
    "DELETE FROM env_resource",
    "UPDATE env_resource SET display_name = 'x'",
    "SELECT * FROM env_resource; SELECT * FROM env_project",
    "SELECT * FROM customers",
    "SELECT * FROM env_resource, user_tables",
    "SELECT * FROM OCIENV.env_resource",
    "SELECT SYS_CONTEXT('USERENV','CURRENT_USER') FROM env_resource",
    "SELECT HTTPURITYPE('http://x').getclob() FROM env_resource",
    "SELECT * FROM/**/user_tables",
    "SELECT * FROM env_resource /* ; drop table env_resource */",
    "SELECT * FROM env_resource -- x\n, all_users",
    "SELECT * FROM env_resource FOR UPDATE",
    "SELECT v FROM GRAPH_TABLE (other_graph MATCH (a) COLUMNS (a.name AS v))",
    "SELECT 1 FROM dual",
    'SELECT "SUBSTR"(ocid, 7) FROM env_resource',
    "-- 주석\nSELECT * FROM env_resource",
])
def test_refused(sql):
    assert ea.check_custom(sql, "DEMO", False)


@pytest.mark.parametrize("sql", [
    "SELECT SUBSTR(ocid, 7) FROM env_resource",
    "SELECT ocid || 'x' FROM env_resource",
    "SELECT REPLACE(display_name, '.', ' ') FROM env_resource",
    "SELECT CAST(ocid AS VARCHAR2(10)) FROM env_resource",
    "SELECT v FROM GRAPH_TABLE (env_graph MATCH (a IS oci_resource) COLUMNS (SUBSTR(a.ocid, 7) AS v))",
])
def test_reshaping_refused_only_when_masked(sql):
    assert ea.check_custom(sql, "DEMO", False) is None
    assert "가림" in ea.check_custom(sql, "DEMO", True)


def test_mask_follows_case_and_keys():
    ocid = "ocid1.instance.oc1.ap-seoul-1.abcdefghijklmnop"
    assert "ABCDEFGHIJ" not in eg.mask_text(ocid.upper())
    assert ocid not in next(iter(eg.mask_any({ocid: 1})))


def test_mask_hyphenated_resource_type():
    """종류에 - 가 든 OCID(dns-zone) — 열 이름 없이 글로만 가리는 직접 입력에서 새고 있었다."""
    assert "abcdefghij" not in eg.mask_text("ocid1.dns-zone.oc1.ap-seoul-1.abcdefghijklmnop")


def test_request_model():
    assert EnvCompareRequest().custom is None
    r = EnvCompareRequest(custom={"pgq": "x"})
    assert (r.custom.sql, r.custom.pgq) == ("", "x")
    with pytest.raises(ValueError):
        EnvCompareRequest(custom={"sql": 1})
