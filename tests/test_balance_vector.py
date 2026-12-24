"""② AI Vector Search 보완(2026-12-25)의 단위 테스트 — DB · 서버 없이."""
import asyncio
import json

import pytest

from app import vector_cards, vector_search
from app.routers import vector as router


class TestModelName:
    def test_db_모델은_식별자만(self):
        assert router._model_name("MULTILINGUAL_E5_BASE") == "MULTILINGUAL_E5_BASE"
        for bad in ["a'; drop table t --", "a b", "a-b", "x) from dual", "", None, "A" * 200]:
            with pytest.raises(ValueError):
                router._model_name(bad)

    def test_외부_모델은_점_빗금_허용_따옴표_거부(self):
        assert router._model_name("text-embedding-3-small", "external") == "text-embedding-3-small"
        assert router._model_name("intfloat/e5-base.v2", "external") == "intfloat/e5-base.v2"
        for bad in ["a'b", "a b", "a);", "a--b", "-x", ""]:
            with pytest.raises(ValueError):
                router._model_name(bad, "external")

    def test_틀린_이름은_400_이고_설정을_바꾸지_않는다(self):
        from app.config import settings
        before = (settings.EMBEDDING_SOURCE, settings.EMBEDDING_MODEL)
        res = asyncio.run(router.update_embedding_config(router.EmbeddingConfigRequest(source="database", model="x' || 'y")))
        assert res.status_code == 400 and json.loads(res.body)["success"] is False
        assert (settings.EMBEDDING_SOURCE, settings.EMBEDDING_MODEL) == before


class TestReply:
    def test_error_가_있으면_성공이_아니다(self):
        res = router._reply({"error": "ORA-x", "sql_executed": "SELECT 1"})
        body = json.loads(res.body)
        assert res.status_code == 500 and body["success"] is False and body["sql_executed"] == "SELECT 1"

    def test_정상(self):
        assert router._reply({"rows": []}) == {"rows": [], "success": True}

    def test_테이블_작업의_항목_오류(self):
        out = router._table_error({"tables": [{"table": "A", "status": "dropped"}, {"table": "B", "status": "error", "message": "locked"}]})
        assert out["error"] == "B: locked"
        assert "error" not in router._table_error({"tables": [{"table": "A", "status": "dropped"}]})

    def test_카드_테이블이_없으면_저장은_409(self):
        e = Exception("ORA-00942: table or view does not exist")
        assert router._cards_error(e)["ready"] is False
        assert router._cards_error(e, write=True).status_code == 409


class TestLinks:
    def test_연결_없음과_확인_실패를_가른다(self):
        docs = [{"doc_id": 1}, {"doc_id": 2}]
        out = vector_cards.attach_links(docs, {"rules": {1: ["내규 A"]}, "cards": None})
        assert out[0]["linked"] == {"rules": ["내규 A"], "card_ids": None}
        assert out[1]["linked"] == {"rules": [], "card_ids": None}


class TestUploadSse:
    """업로드 SSE — done 과 error 는 한 번씩만(sse.stream 이 낸다). DB 없이, upload_document 를 가짜로."""

    def _post(self, monkeypatch, fake):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        async def pool():
            return object()

        monkeypatch.setattr(router, "get_pool", pool)
        monkeypatch.setattr(router, "upload_document", fake)
        app = FastAPI()
        app.include_router(router.router)
        path = next(r.path for r in router.router.routes if r.path.endswith("/upload"))
        res = TestClient(app).post(path, files={"file": ("a.pdf", b"%PDF-1.4", "application/pdf")})
        return [line.split(": ", 1)[1] for line in res.text.splitlines() if line.startswith("event: ")]

    def test_성공(self, monkeypatch):
        async def fake(pool, path, name, progress_callback, chunker):
            await progress_callback("step", {"step": 1})
            await progress_callback("progress", {"percent": 50})
            await progress_callback("done", {"doc_id": 1})
            return {"doc_id": 1}

        assert self._post(monkeypatch, fake) == ["step", "progress", "done"]

    def test_실패(self, monkeypatch):
        async def fake(pool, path, name, progress_callback, chunker):
            await progress_callback("error", {"message": "x"})
            raise RuntimeError("x")

        assert self._post(monkeypatch, fake) == ["error"]


class _Cursor:
    """가짜 커서 — 연결 조회만 흉내 낸다. 삭제 문장은 _delete_rows · _drop_tables 감시가 가로챈다."""

    def __init__(self, links, log):
        self.links, self.log = links, log

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, sql, binds=None):
        self.log.append(sql)
        if isinstance(self.links, Exception):
            raise self.links

    async def fetchall(self):
        return self.links


class _Pool:
    def __init__(self, links):
        self.links, self.log, self.commits = links, [], 0

    def acquire(self):
        return self

    def cursor(self):
        return _Cursor(self.links, self.log)

    async def commit(self):
        self.commits += 1

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


class TestDeleteBlocked:
    def test_연결_있음은_거부하고_무엇과_연결됐는지_적는다(self):
        reason = vector_search.delete_blocked({"rules": ["내규 A", "내규 B"], "spaces": ["own"]})
        assert "2건" in reason and "내규 A · 내규 B" in reason and "scripts/di_vector.py own --drop" in reason

    def test_카드만_걸린_것과_연결_없음은_허용(self):
        assert vector_search.delete_blocked({"rules": [], "card_ids": [1, 2]}) is None
        assert vector_search.delete_blocked({"rules": []}) is None

    def test_확인하지_못하면_거부(self):
        assert "확인하지 못했습니다" in vector_search.delete_blocked(None)
        assert "확인하지 못했습니다" in vector_search.delete_blocked({"rules": None, "card_ids": []})


class TestDeleteRoutes:
    """라우터 → 판정 → 삭제. 거부일 때 삭제 함수가 불리지 않는다. DB 없이."""

    def _run(self, monkeypatch, links, call):
        fake = _Pool(links)
        deleted = []

        async def pool():
            return fake

        async def delete_rows(cursor, doc_id):
            deleted.append(doc_id)

        async def drop_tables(cursor):
            deleted.append("tables")
            return [{"table": "DOC_CHUNKS", "status": "dropped"}]

        monkeypatch.setattr(router, "get_pool", pool)
        monkeypatch.setattr(vector_search, "_delete_rows", delete_rows)
        monkeypatch.setattr(vector_search, "_drop_tables", drop_tables)
        res = asyncio.run(call())
        return res, deleted, fake

    @pytest.mark.parametrize("links", [[("own", "내규 A")], Exception("ORA-03113: end-of-file on communication channel")])
    @pytest.mark.parametrize("call", [lambda: router.vector_delete_document(7), router.vector_drop_tables], ids=["문서", "테이블"])
    def test_거부(self, monkeypatch, links, call):
        res, deleted, fake = self._run(monkeypatch, links, call)
        body = json.loads(res.body)
        assert res.status_code == 409 and body["success"] is False and body["error"] and "linked" in body
        assert deleted == [] and fake.commits == 0

    @pytest.mark.parametrize("links", [[], Exception("ORA-00942: table or view does not exist")])
    def test_연결이_없으면_지금처럼_삭제(self, monkeypatch, links):
        res, deleted, fake = self._run(monkeypatch, links, lambda: router.vector_delete_document(7))
        assert res["success"] is True and deleted == [7] and fake.commits == 1
        assert "vec_doc_id = :doc_id" in fake.log[0]

    def test_연결이_없으면_테이블_삭제(self, monkeypatch):
        res, deleted, _ = self._run(monkeypatch, [], router.vector_drop_tables)
        assert res["success"] is True and deleted == ["tables"]
