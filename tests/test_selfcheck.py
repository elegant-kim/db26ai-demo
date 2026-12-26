"""시연 전 점검 — 판정 함수의 경계값과 실행의 모양 (DB 없이)."""
from __future__ import annotations

import asyncio
from urllib.parse import parse_qs, urlparse

from app import selfcheck as sc
from app.feature_registry import FEATURES


def _check(cid: str, run, **kw) -> sc.Check:
    return sc.Check(cid, cid, run, **kw)


class TestJudge:
    def test_임베딩(self):
        assert sc.judge_embedding(0, 0).status == "skip"
        assert sc.judge_embedding(10, 0).status == "ok"
        assert sc.judge_embedding(10, 1).status == "warn"
        assert sc.judge_embedding(10, 10).status == "fail"

    def test_tas(self):
        ok = sc.judge_tas(True, "", 13)
        assert ok.status == "ok" and "13" in ok.value
        warn = sc.judge_tas(False, "검색 공간이 없습니다", 13)
        assert warn.status == "warn" and "검색 공간이 없습니다" in warn.detail

    def test_호출_실패(self):
        ok, bad = "SUCCEEDED", "FAILED"
        assert sc.judge_calls([]).status == "skip"
        assert sc.judge_calls([ok] * 8 + [bad] * 2).status == "ok"
        assert sc.judge_calls([ok] * 7 + [bad] * 3).status == "warn"
        assert sc.judge_calls([bad] * 9).status == "warn"            # 10건이 안 되면 비율로
        assert sc.judge_calls([bad] * 10 + [ok] * 90).status == "fail"
        assert sc.judge_calls([ok] + [bad] * 10).status == "warn"    # 마지막 하나는 성공

    def test_기본_프로필(self):
        profiles = [("A", "DISABLED"), ("B", "ENABLED"), ("OCI_SH_GPTOSS", "ENABLED")]
        assert sc.resolve_default("", profiles) == "OCI_SH_GPTOSS"
        assert sc.resolve_default("", profiles[:2]) == "B"
        assert sc.resolve_default("X", profiles) == "X"
        assert sc.judge_profiles([], "").status == "fail"
        assert sc.judge_profiles(profiles, "X").status == "fail"
        assert sc.judge_profiles(profiles, "A").status == "fail"
        assert sc.judge_profiles(profiles, "B").status == "ok"

    def test_object_list(self):
        assert sc.parse_object_list('[{"owner":"a","name":"t"},{"owner":"SH"}]') == [("A", "T")]
        assert sc.parse_object_list('{"name":"t"}') == [("", "T")]
        assert sc.parse_object_list("깨진 글") == []
        assert sc.judge_objects(0, []).status == "warn"
        assert sc.judge_objects(2, ["A.T"]).status == "fail"

    def test_벡터(self):
        assert sc.judge_hnsw(None).status == sc.judge_hnsw("UNUSABLE").status == "fail"
        assert sc.judge_hybrid(None, 0).status == "warn"
        assert sc.judge_hybrid("VALID", 3).status == "warn"
        assert sc.judge_model("database", "e5", ["E5"]).status == "ok"
        assert sc.judge_model("database", "E5", []).status == "fail"
        assert sc.judge_model("external", "m", []).status == "skip"
        assert sc.judge_dims([384, 768]).status == "fail"
        assert sc.judge_docs(0, 0).status == "fail"

    def test_그래프와_데모(self):
        assert sc.judge_pgx(False, False, 0, 0, None).status == "fail"
        assert sc.judge_pgx(True, True, 1, 1, None).status == "warn"
        assert sc.judge_triples(True, True, 84, 85).status == "warn"
        assert sc.judge_inferred([{"rulebase": "RDFS", "exists": True, "status": "INVALID"}]).status == "fail"
        ready = {"graph_status": "READY", "ready": True, "onto_current": True}
        assert sc.judge_graph_state(ready).status == "ok"
        assert sc.judge_graph_state({**ready, "ready": False}).status == "fail"
        assert sc.judge_graph_state({**ready, "graph_status": "STALE"}).status == "warn"
        assert sc.judge_demo_rows({"T": None}).status == "fail"
        assert sc.judge_demo_rows({"T": 0}).status == "warn"
        assert sc.judge_views(["V"], ["V"], ["V"]).status == "warn"

    def test_생산성_KMS(self):
        assert sc.judge_priority(None).status == "warn"
        assert sc.judge_priority(20).status == "ok"
        assert sc.judge_priority(21).status == "warn"
        assert sc.judge_env_real(False, False, "", None).status == "skip"
        assert sc.judge_env_real(True, False, "x", None).status == "fail"
        assert sc.judge_kms(False, False).status == "ok"
        assert sc.judge_kms(True, False).status == "warn"


class TestRun:
    def test_하나가_실패해도_나머지는_돈다(self):
        async def boom(pool):
            raise RuntimeError("ORA-00942: 없음\n둘째 줄")

        async def slow(pool):
            await asyncio.sleep(0.3)
            return sc.Result("ok", "늦음")

        async def many(pool):
            return [("a", "A", sc.Result("ok", "1")), ("b", "B", sc.Result("warn", "2", link=""))]

        async def go():
            slots = asyncio.Semaphore(sc.SLOTS)
            checks = [_check("common.boom", boom), _check("common.slow", slow, timeout=0.05), _check("common.many", many, link="/live")]
            return await asyncio.gather(*[sc.run_check(c, None, slots) for c in checks])

        boomed, slowed, many_items = asyncio.run(go())
        assert (boomed[0]["status"], boomed[0]["detail"]) == ("fail", "ORA-00942: 없음")
        assert slowed[0]["value"] == "제한 시간 초과"
        assert [(i["id"], i["link"]) for i in many_items] == [("common.many.a", "/live"), ("common.many.b", "")]

    def test_자리를_못_얻으면_건너뛴다(self):
        async def go():
            return await sc.run_check(_check("common.x", None), None, asyncio.Semaphore(0), queue_s=0.01)

        assert asyncio.run(go())[0]["status"] == "skip"

    def test_DB_가_없을_때의_모양(self, monkeypatch):
        async def no_connection():
            return False

        monkeypatch.setattr(sc.database, "check_connection", no_connection)
        d = asyncio.run(sc._run(False, sc.CHECKS))
        items = {i["id"]: i for g in d["groups"] for i in g["items"]}
        assert [g["id"] for g in d["groups"]] == [g for g, _ in sc.GROUPS]
        assert items["common.db"]["status"] == "fail"
        assert all(items[c.id]["status"] == "skip" for c in sc.CHECKS if c.db and not c.deep and c.id != "common.db")
        assert items["perf.upload"]["status"] == "ok"
        assert not any(c.id in items for c in sc.CHECKS if c.deep)
        assert sum(d["summary"].values()) == len(items)

    def test_항목_정의(self):
        ids = [c.id for c in sc.CHECKS]
        assert len(ids) == len(set(ids))
        assert {c.group for c in sc.CHECKS} == {g for g, _ in sc.GROUPS}
        allowed: dict[str, set] = {"/manual": {"check"}}
        for f in FEATURES:
            url = urlparse(f["path"])
            allowed.setdefault(url.path, set()).update(parse_qs(url.query).get("sub", []))
        for c in sc.CHECKS:
            if not c.link:
                continue
            url = urlparse(c.link)
            assert c.link.startswith("/") and url.path in allowed, c.link
            assert set(parse_qs(url.query).get("sub", [])) <= allowed[url.path], c.link
