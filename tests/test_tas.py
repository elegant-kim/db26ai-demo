"""① NL2SQL › Trusted Answer Search — 정의의 일관성과 답의 갈래 (DB 없이, 가짜 접속)."""
from __future__ import annotations

import asyncio
import re

import pytest

from app import tas
from app.nl2sql_eval import classify_sql
from app.routers import tas as router

_BIND = re.compile(r":([A-Za-z_][A-Za-z0-9_]*)")


class TestDefinitions:
    def test_제목이_겹치지_않는다(self):
        titles = [t["title"] for t in tas.TARGETS]
        assert len(titles) == len(set(titles)) == 13
        names = [v["name"] for v in tas.VALUE_SETS]
        assert len(names) == len(set(names)) == 5

    def test_bind_마다_input_과_값_집합이_있고_기본값은_그_안에_있다(self):
        for t in tas.TARGETS:
            action = t["target_action"]
            # SQL 안의 글자 상수에는 콜론이 없다
            binds = set(_BIND.findall(action["sql"]))
            inputs = {i["name"]: i for i in action["target_inputs"]}
            assert binds == set(inputs), t["title"]
            for name, i in inputs.items():
                assert i["target_value_set"] in tas.ALLOWED_VALUES, (t["title"], name)
                assert i["resolved_default"] in tas.ALLOWED_VALUES[i["target_value_set"]], (t["title"], name)
        for v in tas.VALUE_SETS:
            assert v["default_value"] in tas.ALLOWED_VALUES[v["name"]]

    def test_문장은_거름을_통과한다(self):
        for t in tas.TARGETS:
            assert classify_sql(t["target_action"]["sql"]) == ("ok", ""), t["title"]

    def test_예시_질문(self):
        registered = {q for t in tas.TARGETS for q in t["sample_queries"]}
        groups = {}
        for e in tas.EXAMPLES:
            groups.setdefault(e["group"], []).append(e["text"])
        assert set(groups) == {"등록된 질문", "등록되지 않은 질문"}
        assert set(groups["등록된 질문"]) <= registered
        assert len(groups["등록되지 않은 질문"]) == 3 and not set(groups["등록되지 않은 질문"]) & registered

    def test_화면_정의에는_내부_값이_없다(self):
        d = tas.definitions()
        assert d["space"] == "sh_demo" and len(d["targets"]) == 13
        assert set(d["targets"][0]) == {"title", "description", "sql", "inputs", "sample_queries"}


class _Cursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = [("AMOUNT",)]
        self._out = None

    def var(self, _type):
        cur = self

        class Var:
            def getvalue(self):
                return cur.conn.record
        return Var()

    async def execute(self, sql, binds=None):
        self.conn.executed.append((sql, dict(binds or {})))

    async def fetchmany(self, n):
        return [(1,)] * min(n, self.conn.n_rows)

    def close(self):
        pass


class _Conn:
    def __init__(self, record, n_rows=1):
        self.record, self.n_rows, self.executed = record, n_rows, []

    def cursor(self):
        return _Cursor(self)

    def is_healthy(self):
        return True

    async def rollback(self):
        pass

    async def close(self):
        pass


def _match(title, rank=1, values=None, **extra):
    return {"rank": rank, "search_target_title": title, "score": 0.0328, "original_candidate": "등록 질문", "match_candidate_type": "SAMPLE_QUERY",
            "target_input_matches": values, "sql": "DROP TABLE customers", "resolved_target_action": "DELETE FROM customers", **extra}


def _answer(monkeypatch, record, **kw) -> tuple[dict, list]:
    conn = _Conn(record, **kw)
    monkeypatch.setattr(tas, "_conn", conn)
    monkeypatch.setattr(tas, "_lock", asyncio.Lock())
    out = asyncio.run(tas.answer("질문"))
    # 첫 문장은 preview_search
    assert "preview_search" in conn.executed[0][0]
    return out, conn.executed[1:]


class TestAnswer:
    def test_일치_없음(self, monkeypatch):
        out, ran = _answer(monkeypatch, {"search_matches": []})
        assert out["matched"] is False and out["top"] is None and ran == []

    def test_정의에_없는_제목은_실행하지_않는다(self, monkeypatch):
        out, ran = _answer(monkeypatch, {"search_matches": [_match("모르는 대상")]})
        assert out["matched"] is True and out["error"] and out["sql"] is None and ran == []

    def test_TAS_가_돌려준_SQL_은_실행하지도_싣지도_않는다(self, monkeypatch):
        out, ran = _answer(monkeypatch, {"search_matches": [_match("전체 고객 수")]})
        statements = [s for s, _ in ran]
        assert statements == ["SET TRANSACTION READ ONLY", "SELECT COUNT(*) AS customers FROM customers"]
        assert "DROP" not in str(out) and "DELETE" not in str(out)

    def test_뽑힌_값과_기본값(self, monkeypatch):
        out, ran = _answer(monkeypatch, {"search_matches": [_match("채널과 연도의 상위 제품 카테고리", values={"CHANNEL": "Partners", "SALES_YEAR": "2005"})]})
        assert ran[-1][1] == {"CHANNEL": "Partners", "SALES_YEAR": "2000"}      # 값 집합에 없는 2005 는 기본값
        assert [(v["name"], v["value"], v["is_default"], v["in_question"]) for v in out["values"]] == [
            ("CHANNEL", "Partners", False, False), ("SALES_YEAR", "2000", True, False)]

    def test_기본값과_같아도_질문에_적혀_있으면_in_question(self):
        target = tas.BY_TITLE["채널과 연도의 상위 제품 카테고리"]
        _, said = tas.bind_values(target, {"CHANNEL": "Internet", "SALES_YEAR": "2000"}, "2000년 인터넷 채널에서 많이 팔린 분류")
        assert [(v["is_default"], v["in_question"]) for v in said] == [(True, True), (True, True)]
        _, unsaid = tas.bind_values(target, {}, "2005년에 잘 팔린 제품 분류")           # 범위 밖의 값 → 기본값
        assert [(v["is_default"], v["in_question"]) for v in unsaid] == [(True, False), (True, False)]

    def test_숫자는_다른_숫자의_일부로_세지_않는다(self):
        assert tas.mentioned("2005년 상위 제품", ["5", "상위 5개"]) is False
        assert tas.mentioned("상위 5개 제품", ["5"]) is True and tas.mentioned("TOP 5", ["top 5"]) is True

    def test_값이_없으면_기본값(self, monkeypatch):
        out, ran = _answer(monkeypatch, {"search_matches": [_match("매출액 상위 제품", values=None)]})
        assert ran[-1][1] == {"TOP_N": "5"} and out["values"][0]["is_default"] is True

    def test_순위와_다음_후보(self, monkeypatch):
        record = {"search_matches": [_match("국가별 고객 수", rank=2), _match("전체 고객 수", rank=1), _match("유효 상태 고객 수", rank=3),
                                     _match("여성 고객 구매액", rank=4)]}
        out, _ = _answer(monkeypatch, record)
        assert out["top"]["title"] == "전체 고객 수"
        assert [o["title"] for o in out["others"]] == ["국가별 고객 수", "유효 상태 고객 수"]

    def test_200건에서_자른다(self, monkeypatch):
        out, _ = _answer(monkeypatch, {"search_matches": [_match("전체 고객 수")]}, n_rows=500)
        assert len(out["rows"]) == 200 and out["truncated"] is True


class TestVerdict:
    def test_행이_있을_때만_비교한다(self):
        left = {"columns": ["A"], "rows": [[1]], "truncated": False}
        right = {"columns": ["B", "C"], "rows": [[1, "x"]], "all_rows": [(1, "x")]}
        assert router.verdict(left, right) == {"verdict": "match_subset_cols"}
        assert router.verdict(left, {**right, "error": "x"}) is None
        assert router.verdict({**left, "rows": []}, right) is None
        assert router.verdict(left, {**right, "all_rows": None}) is None


@pytest.mark.parametrize("text,word", [("ORA-20006: not found", "검색 공간이 없습니다"), ("ORA-06550: PLS-00201: x", "EXECUTE"),
                                       ("DPY-4011: closed", "확인 실패")])
def test_준비되지_않은_까닭(text, word):
    assert word in tas.reason_of(RuntimeError(text))
