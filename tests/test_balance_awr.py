"""⑥ LLM 리포트 분석(app/routers/awr.py) — 세션 ID · 캐시 상한 · 파일 형식 · 원문 응답 헤더. DB · LLM 없이 돈다."""
import asyncio
import io

import pytest
from fastapi import UploadFile

from app.routers import awr


@pytest.fixture(autouse=True)
def _empty_cache():
    awr._awr_cache.clear()
    yield
    awr._awr_cache.clear()


def test_session_id_is_unique_and_not_a_timestamp():
    ids = {awr._remember({"html": "x"}) for _ in range(5)}
    assert len(ids) == 5
    assert all(i.startswith("awr_") and len(i) == 36 for i in ids)


def test_cache_keeps_only_the_newest_sessions():
    ids = [awr._remember({"html": str(n)}) for n in range(awr.MAX_SESSIONS + 3)]
    assert list(awr._awr_cache) == ids[3:]


@pytest.mark.parametrize("name,ok", [("a.html", True), ("A.HTM", True), ("a.txt", False), ("html", False), ("", False), (None, False)])
def test_html_name(name, ok):
    assert awr._is_html_name(name) is ok


def test_analyze_rejects_other_files_before_calling_anything():
    upload = UploadFile(io.BytesIO(b"<html></html>"), filename="report.txt")
    res = asyncio.run(awr.awr_analyze_v2(file=upload, provider=""))
    assert res.status_code == 400


def test_source_is_sandboxed():
    sid = awr._remember({"html": "<html><body><script>alert(1)</script></body></html>"})
    res = asyncio.run(awr.awr_source_html_v2(sid))
    assert res.status_code == 200
    assert res.headers["content-security-policy"] == "sandbox"
    assert b"charset" in res.body[:100]
    missing = asyncio.run(awr.awr_source_html_v2("awr_none"))
    assert missing.status_code == 404
    assert missing.headers["content-security-policy"] == "sandbox"
