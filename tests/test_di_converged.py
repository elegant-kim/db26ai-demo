"""⑦ 라이브 데모 › 컨버지드 질의(`app/di_converged.py`) — 앞은 DB 없이, 뒤(TestConvergedApi)는 떠 있는 서버로.

조항의 글과 문서 이름은 단언하지 않는다 — 건수 · 키 · 모양만 본다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app import di_converged as C
from app import di_graph as G

ROOT = Path(__file__).resolve().parent.parent
SPACE = G.Space("pytest", "PYTEST_DI", "테스트", test=True)


def _flat(sql: str) -> str:
    return " ".join(sql.split())


def test_질문_검사():
    assert C.clean_question("  가  나\n다 ") == "가 나 다"
    for bad in ("", "   ", "가" * (C.QUESTION_MAX + 1)):
        with pytest.raises(C.ConvergedError):
            C.clean_question(bad)
    assert len(C.clean_question("가" * C.QUESTION_MAX)) == C.QUESTION_MAX


def test_뷰의_SQL_파일은_코드의_문장과_같다():
    text = (ROOT / "sql/setup/67_doc_impact_dv.sql").read_text(encoding="utf-8")
    body = "\n".join(x for x in text.splitlines() if not x.startswith("--")).strip()
    assert body.endswith(";") and _flat(body[:-1]) == _flat(C.VIEW_DDL)
    assert "aliases" not in C.VIEW_DDL.lower()          # IS JSON 제약이 있는 열은 뷰에 넣지 못한다
    assert C.VIEW_NAME in C.VIEW_DDL and "DROP VIEW " + C.VIEW_NAME in (ROOT / "sql/setup/68_doc_impact_dv_rollback.sql").read_text(encoding="utf-8")


def test_한_문장():
    sql = C.one_sql(SPACE, "OWNER_X", "MODEL_X")
    assert "SEM_MODELS('PYTEST_DI_ALL')" in sql and "'OWNER_X'" in sql and SPACE.ns in sql
    assert "(SELECT VECTOR_EMBEDDING(MODEL_X USING :q AS data) FROM dual)" in sql      # 스칼라 서브쿼리
    assert sql.count("VECTOR_EMBEDDING") == 2 and "CONNECT BY PRIOR clause_id = parent_id" in sql
    for name in ("JSON_OBJECT", "SEM_MATCH", "VECTOR_DISTANCE", "vec_chunk", "dia_clause"):
        assert name in sql
    code = re.sub(r"'(?:[^']|'')*'", "''", sql)          # 문자열 안을 뺀 bind 이름
    assert set(re.findall(r"(?<![:\w]):([a-z]+)\b", code)) == {"q", "space", "ns"}
    with pytest.raises(ValueError):
        C.one_sql(SPACE, "OWNER_X", "M) FROM dual --")


def test_일치_확인():
    assert C.check(8, 8)["same"] is True
    assert C.check(7, 8)["same"] is False
    assert C.check(None, 8)["same"] is None


def test_조_안의_경로():
    assert C.unit_path(">제8조>제2항") == "제8조 제2항" and C.unit_path(">서식 1>-") == "서식 1" and C.unit_path("") == ""
    assert C.unit_path(">12.>12.1") == "12.1"


# ── 서버 ─────────────────────────────────────────────────────────────────────
@pytest.mark.integration
class TestConvergedApi:
    BASE = "/api/live/spaces"

    @pytest.fixture(scope="class")
    def space(self, client):
        for demo in client.get("/api/live/demos").json()["demos"]:
            if demo["kind"] == "docimpact" and demo["space"]:
                r = client.get(f"{self.BASE}/{demo['space']}/converged")
                if r.status_code == 200 and r.json()["ready"]:
                    return demo["space"], r.json()
        pytest.skip("컨버지드 질의를 실행할 수 있는 문서 세트가 없다")

    def test_준비_상태(self, space):
        _, d = space
        assert [p["key"] for p in d["parts"]] == ["relational", "json", "graph", "vector", "one"]
        assert d["view"]["name"] == C.VIEW_NAME and d["model"] and all(p["title"] and p["how"] for p in d["parts"])

    def test_입력_검사(self, client, space):
        key, _ = space
        for body in ({"question": ""}, {"question": "가" * 301}):
            r = client.post(f"{self.BASE}/{key}/converged", json=body)
            assert r.status_code == 400 and r.json()["error"]
        r = client.post(f"{self.BASE}/no_such_space/converged", json={"question": "가"})
        assert r.status_code == 400 and r.json()["error"]

    def test_실행(self, client, space):
        key, _ = space
        r = client.post(f"{self.BASE}/{key}/converged", json={"question": "통보 기한"})
        assert r.headers["content-type"].startswith("text/event-stream")
        events = [(b.split("\n")[0][7:], json.loads(b.split("\n", 1)[1][6:])) for b in r.text.split("\n\n") if b.startswith("event: ")]
        assert [e for e, _ in events] == ["step"] * 5 + ["done"]
        done = events[-1][1]
        by = {p["key"]: p for p in done["parts"]}
        assert not [p.get("error") for p in done["parts"] if p.get("error")]
        assert all(p["sql"] and p["elapsed_ms"] >= 0 and p["count"] > 0 for p in by.values())
        assert by["json"]["count"] == 1 and by["json"]["json"]["spaceKey"] == key and by["json"]["json"]["clauses"]
        assert by["vector"]["count"] == 5
        assert not [v for row in by["graph"]["rows"] for v in row.values() if str(v).startswith("d:")]      # 내부 이름이 화면에 나가지 않는다
        assert len(by["one"]["json"]["articles"]) == by["one"]["count"]
        # 한 문장의 조 수 = 그래프 단계의 답을 조 단위로 센 수
        assert done["check"]["same"] is True and done["check"]["articles_one"] == done["check"]["articles_graph"] > 0
