"""② AI Vector Search 보완(2026-12-25)의 단위 테스트 — DB · 서버 없이."""
import asyncio
import json

import pytest

from app import vector_cards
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
