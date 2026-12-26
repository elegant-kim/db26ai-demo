"""단위 테스트 — DB·서버 없이 도는 순수 함수 검증."""
from __future__ import annotations

import asyncio

import oracledb
import pytest

from app.redact import RedactSecretsMiddleware, redact
from app.vector_search import (
    _ctx_stem,
    _vec_to_str,
    chunk_text_python,
    cited_numbers,
    clean_rewritten,
    merge_ranked,
    parse_rerank,
    rag_context,
    rerank_candidates,
    rerank_chunks,
    rewrite_query,
    strip_page_number_lines,
    to_contains_query,
)


class TestRedact:
    """2026-11-28 — provider=google 오류문의 `?key=<API 키>` 가 화면·DB 로 새던 것.
    가짜 키는 실행 중에 만든다(소스에 키 모양을 적으면 시크릿 스캐너가 잡는다)."""

    FAKE = "AIza" + "x" * 35

    def test_URL_쿼리의_키와_키_모양을_가린다(self):
        msg = f"ORA-20402: Request failed with status HTTP 402 - https://generativelanguage.googleapis.com/v1beta/models/m:generateContent?key={self.FAKE} / Error"
        out = redact(msg)
        assert self.FAKE not in out and "generateContent?key=***" in out and "HTTP 402" in out
        assert redact(f"키 {self.FAKE} 끝") == "키 *** 끝"

    def test_평범한_문장과_비문자열은_그대로(self):
        url = "bearer://generativelanguage.googleapis.com/v1beta/openai/v1/chat/completions"
        assert redact(url) == url
        assert redact(None) is None and redact(123) == 123 and redact("") == ""

    def test_미들웨어가_JSON_SSE_를_가리고_HTML_은_둔다(self):
        from fastapi import FastAPI
        from fastapi.responses import JSONResponse, Response, StreamingResponse
        from fastapi.testclient import TestClient

        fake = self.FAKE
        app = FastAPI()
        app.add_middleware(RedactSecretsMiddleware)

        @app.get("/j")
        def j():
            return JSONResponse({"success": False, "error": f"generateContent?key={fake}"})

        @app.get("/s")
        def s():
            return StreamingResponse(iter([f'event: error\ndata: {{"error": "?key={fake}"}}\n\n', "event: done\ndata: {}\n\n"]), media_type="text/event-stream")

        @app.get("/h")
        def h():
            return Response(content=f"<p>{fake}</p>", media_type="text/html")

        c = TestClient(app)
        r = c.get("/j")
        assert r.json()["error"] == "generateContent?key=***" and int(r.headers["content-length"]) == len(r.content)
        s_text = c.get("/s").text
        assert fake not in s_text and "?key=***" in s_text and "event: done" in s_text
        assert fake in c.get("/h").text, "HTML·정적 파일은 건드리지 않는다"


class TestToContainsQuery:
    """자연어 → Oracle Text ACCUM 구문 변환.

    회귀 가드: 2026-09-04 이전에는 사용자 문장을 CONTAINS 에 그대로 넣어
    ORA-29902 로 터졌고, LIKE 폴백이 0건이라 하이브리드가 벡터 전용으로 퇴화했다.
    """

    def test_자연어_문장이_ACCUM_구문으로_변환된다(self):
        got = to_contains_query("인덱스를 효율적으로 사용하려면 어떻게 SQL을 작성해야 하나요?")
        assert got is not None
        assert "?" not in got, "예약 연산자가 남으면 ORA-29902 가 난다"
        assert "," in got, "AND 가 아니라 ACCUM(쉼표)이어야 한다"
        assert "인덱스%" in got, "조사를 떼고 우측 절단해야 한다"

    def test_영문에는_우측절단을_붙이지_않는다(self):
        # "SQL을" 을 우측 절단하면 "SQ%" 로 과매칭된다
        got = to_contains_query("SQL을 작성한다")
        assert "SQL" in got
        assert "SQ%" not in got

    def test_질문_어투는_불용어로_빠진다(self):
        got = to_contains_query("인덱스가 무엇인가요")
        assert "무엇" not in got

    @pytest.mark.parametrize("bad", ["", "?!?", "   ", "&|~"])
    def test_쓸모없는_입력은_None(self, bad):
        # None 이면 호출부가 LIKE 로 폴백한다
        assert to_contains_query(bad) is None

    def test_중복_어간은_한_번만(self):
        got = to_contains_query("인덱스 인덱스를 인덱스가")
        assert got.count("인덱스") == 1


class TestCtxStem:
    @pytest.mark.parametrize("token,expected", [
        ("인덱스를", "인덱스"),
        ("효율적으로", "효율"),
        ("SQL을", "SQL"),
        ("인덱스", "인덱스"),
        ("SELECT", "SELECT"),
    ])
    def test_어간_추출(self, token, expected):
        assert _ctx_stem(token) == expected


class TestVecToStr:
    def test_벡터를_오라클_리터럴로(self):
        assert _vec_to_str([1.0, -0.5, 0.25]) == "[1.0,-0.5,0.25]"

    def test_공백이_없어야_한다(self):
        # 공백이 섞이면 TO_VECTOR 파싱이 실패할 수 있다
        assert " " not in _vec_to_str([0.1, 0.2, 0.3])


class TestChunking:
    """2026-12-09 — 조각 끝 중복과 쪽 번호 줄(docs/design/08 B2)."""

    @staticmethod
    def _text(n):
        # 문장 60자 안팎을 이어 붙인 글. 문장마다 번호가 달라 조각끼리 겹친 글을 가려낼 수 있다
        return " ".join(f"제{i}항 회사는 이 기준에서 정한 바에 따라 업무를 수행하고 그 결과를 기록하여 보관한다." for i in range(n))

    def test_짧은_글은_한_조각(self):
        assert chunk_text_python("짧은 글") == ["짧은 글"]

    @pytest.mark.parametrize("n", [12, 13, 17, 18, 25, 40])
    def test_마지막_조각이_앞_조각의_끝과_같지_않다(self, n):
        chunks = chunk_text_python(self._text(n))
        assert len(chunks) >= 2
        for prev, cur in zip(chunks, chunks[1:], strict=False):
            assert not prev.endswith(cur), f"끝 중복: {cur[:30]!r}"
            assert len(cur) > 50, f"겹침뿐인 조각: {len(cur)}자"

    def test_글이_빠지지_않는다(self):
        text = self._text(30)
        chunks = chunk_text_python(text)
        assert chunks[0].startswith(text[:40]) and chunks[-1].endswith(text[-40:])
        for i in range(30):
            assert any(f"제{i}항" in c for c in chunks)
        assert all(len(c) <= 500 + 50 for c in chunks)      # 꼬리를 붙인 조각만 500 을 조금 넘는다

    def test_겹침보다_짧은_꼬리는_앞_조각에_붙는다(self):
        text = self._text(11)                                # 550자 — 500자에서 자르면 꼬리 50자가 남는다
        assert len(text) == 550 and chunk_text_python(text) == [text]

    def test_옛_함수가_만들던_끝_50자_조각이_없다(self):
        # 마지막 조각이 450자를 넘는 글 — 옛 함수는 여기서 끝 50자만으로 된 조각을 하나 더 만들었다
        text = "가" * 480 + " " + "나" * 480
        chunks = chunk_text_python(text)
        assert [len(c) for c in chunks][-1] > 50 and not chunks[-2].endswith(chunks[-1])

    @pytest.mark.parametrize("line", ["12", " 7 ", "- 12 -", "– 3 –", "12 / 79", "3/47"])
    def test_쪽_번호뿐인_끝_줄과_첫_줄을_뺀다(self, line):
        assert strip_page_number_lines(f"본문 첫 줄\n본문 둘째 줄\n{line}\n") == "본문 첫 줄\n본문 둘째 줄"
        assert strip_page_number_lines(f"{line}\n본문 첫 줄\n본문 둘째 줄") == "본문 첫 줄\n본문 둘째 줄"

    def test_가운데_숫자_줄과_글이_섞인_줄은_둔다(self):
        text = "구분 금액\n100\n합계 2026년 12월\n제12조"
        assert strip_page_number_lines(text) == text


class TestSearchLlmSteps:
    """2026-12-09 — 질문 다듬기 · 재정렬. LLM 이 엉뚱한 답을 줘도 검색이 멈추지 않아야 한다."""

    @pytest.mark.parametrize("raw,expected", [
        ("환매수수료가 부과되는가?", "환매수수료가 부과되는가?"),
        ('\n"환매대금의 지급일은 언제인가?"\n설명: …', "환매대금의 지급일은 언제인가?"),
        ("바꾼 문장: 「강제휴가 제도가 있는가?」", "강제휴가 제도가 있는가?"),
        ("", None), ("   \n \n", None), (None, None),
    ])
    def test_바꾼_질문_한_줄을_고른다(self, raw, expected):
        assert clean_rewritten(raw) == expected

    def test_바꾼_질문은_300자까지(self):
        assert len(clean_rewritten("가" * 900)) == 300

    @pytest.mark.parametrize("raw,expected", [
        ("[4, 1, 7]", [4, 1, 7]),
        ("```json\n[2,2,9,3]\n```", [2, 9, 3]),          # 되풀이된 번호는 한 번만
        ("답: [11, 0, 5, 1]", [5, 1]),                     # 범위 밖(후보 10개)은 버린다
        ("[1,2,3,4,5,6]", [1, 2, 3]),                      # keep 까지만
        ("4번과 1번이 좋다", None), ("[]", None), ("[99]", None), (None, None),
    ])
    def test_재정렬_번호_읽기(self, raw, expected):
        assert parse_rerank(raw, 10, 3) == expected

    def test_재정렬_후보_수는_10에서_20(self):
        assert [rerank_candidates(k) for k in (1, 3, 5, 8, 10, 20)] == [10, 10, 10, 16, 20, 20]

    @staticmethod
    def _chunks(n):
        return [{"chunk_id": i, "chunk_text": f"조각 {i}", "source_file": "a.pdf", "page_num": i} for i in range(1, n + 1)]

    def _patch(self, monkeypatch, answer):
        async def fake(prompt, provider=None, system_prompt=None):
            if isinstance(answer, Exception):
                raise answer
            return answer
        monkeypatch.setattr("app.llm_client.call_llm", fake)

    async def test_재정렬이_고른_순서와_검색_순위를_남긴다(self, monkeypatch):
        self._patch(monkeypatch, "[7, 2, 5]")
        r = await rerank_chunks("질문", self._chunks(10), keep=3)
        assert [c["chunk_id"] for c in r["chunks"]] == [7, 2, 5]
        assert [c["rank_before"] for c in r["chunks"]] == [7, 2, 5]
        assert r["candidates"] == 10 and r["picked"] == [7, 2, 5] and r["filled"] == 0 and "error" not in r

    async def test_덜_고르면_검색_순서로_채운다(self, monkeypatch):
        self._patch(monkeypatch, "[4]")
        r = await rerank_chunks("질문", self._chunks(10), keep=3)
        assert [c["chunk_id"] for c in r["chunks"]] == [4, 1, 2] and r["filled"] == 2

    @pytest.mark.parametrize("answer", ["고를 수 없습니다", RuntimeError("ORA-20000: output token limit")])
    async def test_재정렬이_실패하면_검색_순서_그대로(self, monkeypatch, answer):
        self._patch(monkeypatch, answer)
        r = await rerank_chunks("질문", self._chunks(10), keep=3)
        assert [c["chunk_id"] for c in r["chunks"]] == [1, 2, 3] and r["error"]

    async def test_다듬기가_실패하면_바꾼_질문이_없다(self, monkeypatch):
        self._patch(monkeypatch, RuntimeError("HTTP 429"))
        r = await rewrite_query("벌금이 있나요")
        assert r["rewritten"] is None and "429" in r["error"] and r["original"] == "벌금이 있나요"
        self._patch(monkeypatch, "환매수수료가 부과되는가?")
        r = await rewrite_query("벌금이 있나요")
        assert r["rewritten"] == "환매수수료가 부과되는가?" and "error" not in r

    def test_원래_질문과_다듬은_질문의_결과를_순위로_합친다(self):
        c = self._chunks(8)
        orig, rw = [c[0], c[1], c[2], c[3]], [c[4], c[1], c[5], c[0]]
        m = merge_ranked(orig, rw, 5)
        # 둘 다 찾은 것(2번 · 1번)이 위로, 그다음은 한쪽 1위끼리 — 점수가 같으면 원래 질문 쪽 먼저
        assert [x["chunk_id"] for x in m] == [2, 1, 5, 3, 6]
        assert [x["found_by"] for x in m] == ["both", "both", "rewritten", "original", "rewritten"]
        assert "found_by" not in orig[0], "넘겨받은 조각을 고치지 않는다"

    def test_합칠_때_한쪽이_비어도_된다(self):
        c = self._chunks(3)
        assert [x["chunk_id"] for x in merge_ranked(c, [], 2)] == [1, 2]
        assert [x["found_by"] for x in merge_ranked([], c, 5)] == ["rewritten"] * 3
        assert merge_ranked([], [], 5) == []

    def test_답변_프롬프트의_조각마다_출처가_붙는다(self):
        ctx = rag_context([{"chunk_text": "환매대금은 …", "source_file": "투자설명서.pdf", "page_num": 12},
                           {"chunk_text": "", "source_file": "빈.pdf", "page_num": 1},
                           {"chunk_text": "제5조 …", "source_file": "기준.pdf", "page_num": 3}])
        # 번호는 응답의 chunks 순서와 같다 — 글이 빈 2번은 건너뛰어도 3번은 3번이다(화면이 번호로 조각을 찾는다)
        assert ctx == "[1] 투자설명서.pdf p.12\n환매대금은 …\n\n[3] 기준.pdf p.3\n제5조 …"

    def test_답이_적은_근거_번호를_읽는다(self):
        assert cited_numbers("환매는 5영업일에 지급한다 [2]. 수수료는 없다 [1][2].", 5) == [2, 1]
        assert cited_numbers("둘 다 해당한다 [1, 3] · 또는 [4·5]", 5) == [1, 3, 4, 5]
        # 조각 수를 넘는 번호 · 연도 · 조문 번호는 근거가 아니다
        assert cited_numbers("[7] 과 [2024] 와 제[3]조", 3) == [3]
        # gpt-oss-120b 는 [1] 처럼 적으라고 해도 【4】 로 적는다 — 줄 범위가 붙은 꼴도 읽는다
        assert cited_numbers("책임은 회원에게 있다【4】. 채무 전액을 진다【2】【4†L1-L3】.", 5) == [4, 2]
        assert cited_numbers("참고 문서에 답이 없습니다.", 5) == []
        assert cited_numbers("", 5) == [] and cited_numbers(None, 5) == []


class TestDemoCards:
    """시연 카드(2026-12-10) — 검사와 저장할 값. DB 없이 돈다."""

    OK = {"title": "낱말이 달라도 찾는다", "question": "카드를 잃어버리면?", "mode": "vector"}

    def test_검사는_틀린_것을_한_번에_전부(self):
        from app.vector_cards import validate
        assert validate(self.OK) == []
        errs = validate({"title": " ", "question": "", "mode": "semantic", "note": "가" * 401, "pin_doc": True})
        assert len(errs) == 5, errs
        for want in ("보여 줄 것", "질문이 비었", "볼 곳", "모르는 검색 방식", "문서를 고정하려면"):
            assert any(want in e for e in errs), want

    def test_비교_방식에는_재정렬을_끄고_빈_값은_NULL_로(self):
        from app.vector_cards import clean
        c = clean({**self.OK, "mode": "compare", "rerank": True, "rewrite": True, "doc_pattern": "  ", "note": ""})
        assert (c["m"], c["rr"], c["rw"], c["pat"], c["note"]) == ("compare", 0, 1, None, None)
        assert clean({**self.OK, "rerank": True})["rr"] == 1

    def test_패턴이_없거나_맞는_문서가_있어야_돌릴_수_있다(self):
        from app.vector_cards import to_card
        row = (7, "%SQL%", "제목", "질문", None, "hvi", 1, 0, 1, 10, None, None)
        assert to_card(row)["available"] is False
        assert to_card(row[:10] + (3, "SQL가이드.pdf"))["available"] is True and to_card(row[:10] + (3, "x"))["doc_id"] == 3
        assert to_card((8, None) + row[2:])["available"] is True
        c = to_card(row)
        assert (c["mode"], c["rewrite"], c["rerank"], c["pin_doc"]) == ("hvi", True, False, True)


class TestSlidesCatalog:
    """장표 연동(P5, 2026-09-29) — 꼬리표 규칙과 앵커 풀기. 덱 파일 없이 순수 함수만."""

    def test_꼬리표_형식(self):
        from app.slides import is_tag
        assert is_tag("VS-12") and is_tag("SA-003") and is_tag("OVW-01")
        assert not is_tag("vs-12") and not is_tag("VS12") and not is_tag("V-1") and not is_tag("VSXX-12")

    def test_레지스트리_slides_는_전부_꼬리표_형식이다(self):
        from app.feature_registry import FEATURES
        from app.slides import is_tag
        for f in FEATURES:
            assert isinstance(f["slides"], list)
            for t in f["slides"]:
                assert is_tag(t), f"{f['name']} 의 slides 에 꼬리표 형식이 아닌 값: {t!r}"

    def test_앵커는_덱에_있는_꼬리표만_풀리고_나머지는_unresolved(self, monkeypatch):
        from app import slides as mod
        fake_features = [
            {"tab": "vector", "tab_label": "AI Vector Search", "name": "A", "path": "/vector?sub=search", "slides": ["VS-01", "VS-99"]},
            {"tab": "graph", "tab_label": "Property Graph", "name": "B", "path": "/graph", "slides": []},
        ]
        monkeypatch.setattr(mod, "FEATURES", fake_features)
        decks = [{"deck": "vector", "title": "벡터", "tags": {"VS-01": 3}}]
        anchors, unresolved = mod.resolve_anchors(decks)
        assert [(a["tag"], a["deck"], a["page"], a["feature"]) for a in anchors] == [("VS-01", "vector", 3, "A")]
        assert [u["tag"] for u in unresolved] == ["VS-99"]


class TestSelectAiLogSummary:
    """run_select_ai 가 이력에 남길 요약 — 액션별로 무엇을 generated_sql / response_text / row_count 로 보내는가 (PoC 1-A)."""

    def test_showsql_은_generated_sql(self):
        from app.select_ai import _summarize_result
        assert _summarize_result("showsql", "SELECT 1 FROM dual") == ("SELECT 1 FROM dual", None, None)

    def test_runsql_은_행수와_JSON_앞부분(self):
        from app.select_ai import _summarize_result
        gen, resp, rows = _summarize_result("runsql", '[{"A": 1}, {"A": 2}]')
        assert gen is None and rows == 2 and resp.startswith("[")

    def test_runsql_이_JSON_이_아니면_텍스트(self):
        from app.select_ai import _summarize_result
        assert _summarize_result("runsql", "no rows")[1] == "no rows"

    def test_없는_결과는_전부_None(self):
        from app.select_ai import _summarize_result
        assert _summarize_result("chat", None) == (None, None, None)


class TestFewshotParse:
    """PoC 2-A — CSV/JSON/XLSX 파서. 헤더 이름은 느슨하게(question/질문, sql/SQL, note/설명)."""

    def test_csv_한글_헤더와_BOM(self):
        from app.fewshot import parse_file
        content = "\ufeff질문,SQL,설명\n채널 수는?,SELECT COUNT(*) FROM channels,채널 표\n,SELECT 1 FROM dual,\n".encode("utf-8")
        rows, headers = parse_file("a.csv", content)
        assert headers == ["질문", "SQL", "설명"]
        assert rows[0]["question"] == "채널 수는?" and rows[0]["sql"] == "SELECT COUNT(*) FROM channels" and rows[0]["note"] == "채널 표" and rows[0]["error"] is None
        assert rows[1]["error"] and "질문" in rows[1]["error"]

    def test_json_배열과_rows_객체(self):
        from app.fewshot import parse_file
        rows, _ = parse_file("a.json", b'[{"question": "q1", "sql": "SELECT 1 FROM dual;"}]')
        assert rows[0]["sql"] == "SELECT 1 FROM dual"      # 끝 세미콜론 제거
        rows, _ = parse_file("b.json", b'{"rows": [{"prompt": "q2", "query": "SELECT 2 FROM dual", "comment": "n"}]}')
        assert rows[0]["question"] == "q2" and rows[0]["note"] == "n"

    def test_xlsx(self):
        import io

        import openpyxl

        from app.fewshot import parse_file
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["question", "sql", "note"])
        ws.append(["q", "SELECT 3 FROM dual", None])
        ws.append([None, None, None])
        buf = io.BytesIO()
        wb.save(buf)
        rows, headers = parse_file("a.xlsx", buf.getvalue())
        assert headers == ["question", "sql", "note"] and len(rows) == 1 and rows[0]["sql"] == "SELECT 3 FROM dual"


class TestLlmProvider:
    """2026-11-28 — Gemini 를 빼면서 옛 .env(LLM_PROVIDER=google)도 oci 로 읽혀야 VM 은 .env 를 안 고치고 배포만으로 바뀐다."""

    def test_표에_없는_제공자는_oci(self):
        from app.llm_client import LLM_CONFIGS, effective_provider, get_max_input_chars
        assert "google" not in LLM_CONFIGS and LLM_CONFIGS["oci"].get("via_db")
        assert effective_provider("google") == "oci" and effective_provider("nosuch") == "oci" and effective_provider("openai") == "openai"
        assert get_max_input_chars("google") == LLM_CONFIGS["oci"]["max_input_chars"]

    def test_JSON_문자열_안의_날_줄바꿈도_읽는다(self):
        """회귀 가드: gpt-oss-120b 의 AWR 분석이 완결된 JSON 인데 값 안 줄바꿈 때문에 통째로 실패했다(strict=False)."""
        from app.llm_client import extract_json_from_response
        js = extract_json_from_response('앞말 {"summary": "첫 줄\n둘째 줄", "score": 70} 뒷말')  # \n = 값 안의 진짜 줄바꿈
        assert "parse_error" not in js and js["score"] == 70 and "둘째 줄" in js["summary"]


class TestMended:
    """LLM 의 답에 섞여 온 깨진 글자 — 실측한 자리만 되돌리고, 모르는 자리는 그대로 두고 로그에 남긴다."""

    def test_바뀌_만_되돌린다(self, caplog):
        from app.llm_client import mended
        assert mended("제6조 내용이 바\ufffd면 정의가 바\ufffd어") == "제6조 내용이 바뀌면 정의가 바뀌어" and not caplog.records
        assert mended("그대로") == "그대로"
        assert mended("광\ufffd물") == "광\ufffd물" and "깨진 글자" in caplog.text


class TestChatPool:
    """여러 질문을 동시에 보내는 통로 — 접속 하나가 끊겨도 그 질문만 다시 묻고, 나머지 질문의 답을 잃지 않는다."""

    class Conn:
        def __init__(self, close_error=None):
            self.close_error, self.closed = close_error, False

        async def close(self):
            self.closed = True
            if self.close_error:
                raise self.close_error

    def _patch(self, monkeypatch, answer, close_error=None):
        opened, self.sent = [], []

        async def connect(call_timeout_ms=None, **kw):
            opened.append(self.Conn(close_error))
            return opened[-1]

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            self.sent.append((action, attributes))
            got = answer(text, len(opened))
            if isinstance(got, Exception):
                raise got
            return got
        monkeypatch.setattr("app.llm_client.connect_standalone", connect)
        monkeypatch.setattr("app.llm_client._generate", generate)
        monkeypatch.setattr("app.llm_client.asyncio.sleep", self._no_wait)
        return opened

    @staticmethod
    async def _no_wait(_):
        return None

    @staticmethod
    async def _nap(seconds):
        """asyncio.sleep 은 위에서 바꿔 두었다."""
        done = asyncio.Event()
        asyncio.get_running_loop().call_later(seconds, done.set)
        await done.wait()

    async def test_끊긴_접속을_닫다가_난_오류가_답을_버리지_않는다(self, monkeypatch):
        """회귀 가드(2026-12-23): 제한 시간에 끊긴 접속의 close() 가 RuntimeError 를 내서, 함께 묻던 질문 열다섯 개의 답을 모두 잃었다."""
        from app.llm_client import ChatPool
        opened = self._patch(monkeypatch, lambda text, n: oracledb.DatabaseError("DPY-4024") if n == 1 else f"답 {text}", RuntimeError("generator raised StopIteration"))
        async with ChatPool(1) as chat:
            assert await chat.ask(["가", "나"]) == ["답 가", "답 나"]
        assert len(opened) == 2 and all(c.closed for c in opened)

    async def test_끝내_실패한_질문의_자리에는_예외가_온다(self, monkeypatch):
        from app.llm_client import ChatPool
        self._patch(monkeypatch, lambda text, n: oracledb.DatabaseError("ORA-20429") if text == "가" else "답")
        async with ChatPool(2, retries=1) as chat:
            a, b = await chat.ask(["가", "나"])
        assert isinstance(a, oracledb.DatabaseError) and b == "답"

    async def test_일본어가_섞인_답은_한_번_다시_묻는다(self, monkeypatch):
        """2026-12-26: 조항을 판정한 답의 사유가 문장 가운데서 일본어로 넘어갔다. 다시 물어도 그러면 그 답을 쓴다 — 끝없이 묻지 않는다."""
        from app.llm_client import ChatPool
        self._patch(monkeypatch, lambda text, n: "3영업일이라고 명시하고いるが、不整合" if "나" in text or "한국어로만" not in text else "7영업일로 수정한다")
        async with ChatPool(2) as chat:
            assert await chat.ask(["가"]) == ["7영업일로 수정한다"] and len(self.sent) == 2
            assert "いる" in (await chat.ask(["나"]))[0] and len(self.sent) == 4
            assert "いる" in (await chat.ask(["다"], action="showsql"))[0] and len(self.sent) == 5

    async def test_SQL_만들기는_테이블_목록까지_따로_준다(self, monkeypatch):
        from app import llm_client
        self._patch(monkeypatch, lambda text, n: "SELECT 1 FROM dual")
        async with llm_client.ChatPool(1, {"temperature": 0}) as chat:
            await chat.ask(["가"], "low")
            await chat.ask(["나"], action="showsql", attributes={"object_list": [{"name": "T"}]})
        assert self.sent == [("chat", {"temperature": 0, "reasoning_effort": "low"}), ("showsql", {"object_list": [{"name": "T"}]})]      # 준 것만 쓴다 — 통로의 속성과 섞지 않는다

    async def test_프로필을_주면_그_프로필에_등록된_속성_그대로_묻는다(self, monkeypatch):
        """규정 문서의 Select AI — 통로의 속성(온도, 추론 강도)을 섞으면 등록한 프로필이 아니라 앱이 고친 것이 된다."""
        from app import llm_client
        self._patch(monkeypatch, lambda text, n: "쓰지 않는다")
        got = []

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            got.append((text, attributes, action, profile))
            return "SELECT 1 FROM dual"
        monkeypatch.setattr("app.llm_client._generate", generate)
        async with llm_client.ChatPool(1, {"temperature": 0}) as chat:
            await chat.ask(["가"], action="showsql", profile="DIA_OWN_PROFILE")
        assert got == [("가", None, "showsql", "DIA_OWN_PROFILE")]

    async def test_답이_늦으면_하나_더_보내고_먼저_온_답을_쓴다(self, monkeypatch):
        """2026-12-24: 화면에서 돌리던 질문 하나가 60초 제한까지 답이 없었다. 늦은 쪽의 커넥션도 끝나면 닫힌다."""
        from app import llm_client
        opened, release = self._patch(monkeypatch, lambda text, n: "쓰지 않는다"), asyncio.Event()

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            self.sent.append(text)
            if text == "늦는 질문" and self.sent.count(text) == 1:
                await release.wait()
                return "늦은 답"
            return f"답 {text}"
        monkeypatch.setattr("app.llm_client._generate", generate)
        async with llm_client.ChatPool(3, second_after=(0.01, 0.02)) as chat:
            assert await chat.ask(["늦는 질문", "나"]) == ["답 늦는 질문", "답 나"]
        assert self.sent.count("늦는 질문") == 2 and self.sent.count("나") == 1
        assert len(llm_client.ChatPool._late) == 1 and [c.closed for c in opened].count(False) == 1
        release.set()
        await self._nap(0.01)
        assert not llm_client.ChatPool._late and all(c.closed for c in opened)

    async def test_남는_커넥션이_없으면_하나_더_보내지_않는다(self, monkeypatch):
        from app import llm_client
        self._patch(monkeypatch, lambda text, n: "쓰지 않는다")

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            self.sent.append(text)
            await self._nap(0.05)
            return f"답 {text}"
        monkeypatch.setattr("app.llm_client._generate", generate)
        async with llm_client.ChatPool(1, second_after=(0.01, 0.01)) as chat:
            assert await chat.ask(["가", "나"]) == ["답 가", "답 나"]
        assert self.sent == ["가", "나"]

    async def test_버린_질문은_통로가_닫힌_뒤에_실패해도_다시_묻지_않는다(self, monkeypatch):
        from app import llm_client
        opened, release = self._patch(monkeypatch, lambda text, n: "쓰지 않는다"), asyncio.Event()

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            self.sent.append(text)
            if len(self.sent) == 1:
                await release.wait()
                raise oracledb.DatabaseError("DPY-4024")
            return "답"
        monkeypatch.setattr("app.llm_client._generate", generate)
        async with llm_client.ChatPool(2, second_after=(0.01, 0.01)) as chat:
            assert await chat.ask(["가"]) == ["답"]
        release.set()
        await self._nap(0.02)
        assert self.sent == ["가", "가"] and all(c.closed for c in opened) and not llm_client.ChatPool._late

    async def test_시작하지_못한_질문은_버릴_때_취소한다(self, monkeypatch):
        """커넥션을 기다리던 질문을 붙들어 두면 통로가 닫힌 뒤 끝없이 기다린다."""
        from app import llm_client
        self._patch(monkeypatch, lambda text, n: "쓰지 않는다")

        async def generate(conn, text, attributes=None, action="chat", profile=""):
            self.sent.append(text)
            await self._nap(0.03)
            return "답"
        monkeypatch.setattr("app.llm_client._generate", generate)
        async with llm_client.ChatPool(1, second_after=(9, 9)) as chat:
            asking = asyncio.create_task(chat.ask(["가", "나"]))
            await self._nap(0.01)
            asking.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asking
            assert len(llm_client.ChatPool._late) == 1              # 도는 「가」 만 — 「나」 는 취소했다
        await self._nap(0.05)
        assert self.sent == ["가"] and not llm_client.ChatPool._late

    async def test_둘_다_실패하면_예외가_온다(self, monkeypatch):
        from app import llm_client
        self._patch(monkeypatch, lambda text, n: oracledb.DatabaseError("DPY-4024"))
        async with llm_client.ChatPool(2, retries=0, second_after=(0.01, 0.01)) as chat:
            [got] = await chat.ask(["가"])
        assert isinstance(got, oracledb.DatabaseError)

    async def test_모르는_action_은_DB_에_보내지_않는다(self):
        from app.llm_client import _generate
        with pytest.raises(ValueError, match="action"):
            await _generate(None, "가", None, "runsql")


class TestProfileWizard:
    """PoC 3-A — 폼 → CREATE_PROFILE attributes. OCI 는 region 필수, 빈 값은 안 넣는다."""

    def test_openai_호환(self):
        from app.profiles import build_attributes, plsql_for
        attrs, errs = build_attributes({"provider": "openai", "credential_name": "MY_OPENAI_CRED", "model": "gpt-4o",
                                        "provider_endpoint": "https://api.openai.com/v1",
                                        "object_list": [{"owner": "demo26ai", "name": "nlq_retail_store"}, {"name": "nlq_retail_sale"}], "annotations": True, "conversation": False, "embedding_model": ""},
                                       default_owner="APPUSER")
        # 명시한 owner 는 대문자로, 비운 owner 는 접속 스키마(default_owner)로 — 'ADMIN' 같은 상수는 없다 (2026-10-11)
        assert not errs and attrs["object_list"] == [{"owner": "DEMO26AI", "name": "NLQ_RETAIL_STORE"}, {"owner": "APPUSER", "name": "NLQ_RETAIL_SALE"}] and attrs["annotations"] is True and "embedding_model" not in attrs
        assert "DBMS_CLOUD_AI.CREATE_PROFILE" in plsql_for("X", attrs)

    def test_oci_는_region_필수(self):
        from app.profiles import build_attributes, oci_host
        _, errs = build_attributes({"provider": "oci", "credential_name": "OCI_CRED", "model": "cohere.command-r-plus-08-2024"})
        assert any("region" in e for e in errs)
        attrs, errs = build_attributes({"provider": "oci", "credential_name": "OCI_CRED", "model": "cohere.command-r-plus-08-2024", "region": "ap-osaka-1", "oci_apiformat": "COHERE"})
        assert not errs and attrs["region"] == "ap-osaka-1" and attrs["oci_apiformat"] == "COHERE"
        assert oci_host("ap-osaka-1") == "inference.generativeai.ap-osaka-1.oci.oraclecloud.com"

    def test_크리덴셜_유형_추정(self):
        from app.profiles import credential_kind, validate_name
        assert credential_kind("OCI$RESOURCE_PRINCIPAL", None) == "resource_principal"
        assert credential_kind("OCI_KEY", "ocid1.user.oc1..aaaa") == "oci_api_key"
        assert credential_kind("OPENAI_CRED", "OPENAI") == "api_key"
        assert validate_name("MY_PROFILE") is None and validate_name("1bad") and validate_name("has space")


class TestEnvGraph:
    """③ Property Graph(OCI 환경) — 가림·출처·태그 해석. DB 없이 돈다."""

    def test_OCID_는_고유부만_가린다(self):
        from app.envgraph import mask_ocid
        real = "ocid1.instance.oc1.ap-seoul-1.anuwgljrabcdefghijklmnopqrstuvwxyz0123456789wxyz"
        assert mask_ocid(real) == "ocid1.instance.oc1.ap-seoul-1.••••wxyz"
        assert mask_ocid("ex.vm.shopweb") == "ex.vm.••••" and mask_ocid("plain") == "••••" and mask_ocid(None) is None
        vault = "ocid1.vault.oc1.ap-seoul-1.gzsab3cdaaaa2.abuwgljrabcdefghijklmnopqrstuvwxyz0123456789wxyz"      # 고유부 앞에 조각이 하나 더 있는 모양
        assert mask_ocid(vault) == "ocid1.vault.oc1.ap-seoul-1.••••wxyz"

    def test_글_속의_OCID_IP_이메일을_가린다(self):
        from app.envgraph import mask_any
        d = mask_any({"ip": "203.0.113.10", "cidr": "10.0.1.0/24", "note": "문의 ops@example.com", "n": 3,
                      "list": ["ocid1.vcn.oc1.ap-seoul-1.amaaaaaaabcdefghijklmnop", {"x": "198.51.100.7"}]})
        assert d["ip"] == "203.x.x.x" and d["cidr"] == "10.x.x.x/24" and d["note"] == "문의 •••@•••" and d["n"] == 3
        assert "amaaaaaa" not in d["list"][0] and d["list"][0].startswith("ocid1.vcn.oc1.ap-seoul-1.••••") and d["list"][1]["x"] == "198.x.x.x"

    def test_이름에_든_OCID_도_가린다(self):
        """실제 데이터에서 발견(2026-11-28): NAT 게이트웨이의 공인 IP·DNS 리졸버는 이름이 곧 다른 리소스의 OCID 다."""
        from app.envgraph import _resource_node
        row = {"OCID": "ocid1.publicip.oc1.ap-seoul-1.amaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaq", "RESOURCE_TYPE": "PublicIp",
               "DISPLAY_NAME": "ocid1.natgateway.oc1.ap-seoul-1.aaaaaaaabbbbbbbbccccccccddddddddeeeeeeeeffffffffgggggggghhhh", "MANAGED_BY": "system", "IS_RUNNING": False}
        masked, plain = _resource_node(row, True), _resource_node(row, False)
        assert masked["name"] == "ocid1.natgateway.oc1.ap-seoul-1.••••hhhh" and "aaaaaaaabbbb" not in masked["ocid"]
        assert plain["name"] == row["DISPLAY_NAME"] and masked["id"] == plain["id"]

    def test_노드_id_는_가림과_무관하게_같다(self):
        from app.envgraph import _NODE_ID, node_id
        assert node_id("ex.adb.main") == "56ddc2dc665b" and _NODE_ID.match(node_id("ocid1.x"))      # DB 의 STANDARD_HASH(ocid,'SHA1') 앞 12자와 같은 값

    def test_태그는_네임스페이스_이름에_기대지_않는다(self):
        from app.envgraph import pick_tags
        t = pick_tags({"defined": {"coe_ksh": {"Purpose": "demo", "AutoStop": "true"}, "Oracle-Tags": {"CreatedBy": "x"}}, "freeform": {"ExpiryDate": "2026-12-31"}})
        assert t == {"Purpose": "demo", "AutoStop": "true", "ExpiryDate": "2026-12-31", "Owner": None}
        assert pick_tags(None)["Purpose"] is None and pick_tags({"defined_tags": {"ns": {"Owner": "a@b.c"}}})["Owner"] == "a@b.c"

    def test_출처와_가림_설정(self, monkeypatch):
        from app import envgraph as eg
        monkeypatch.setattr(eg.settings, "ENV_SCHEMA", "", raising=False)
        assert eg.prefix("sample") == ""
        with pytest.raises(eg.EnvError):
            eg.prefix("real")
        with pytest.raises(eg.EnvError):
            eg.prefix("other")
        monkeypatch.setattr(eg.settings, "ENV_SCHEMA", "OCIENV", raising=False)
        assert eg.prefix("real") == "OCIENV."
        monkeypatch.setattr(eg.settings, "ENV_SCHEMA", "x; DROP TABLE t", raising=False)      # 식별자가 아니면 꺼진 것으로 본다
        with pytest.raises(eg.EnvError):
            eg.prefix("real")
        for mode, req, want in (("on", None, True), ("on", False, False), ("lock", False, True), ("off", None, False), ("off", True, True)):
            monkeypatch.setattr(eg.settings, "ENV_MASK", mode, raising=False)
            assert eg.effective_mask("real", req) is want, (mode, req)
        monkeypatch.setattr(eg.settings, "ENV_MASK", "lock", raising=False)
        assert eg.effective_mask("sample", None) is False and eg.effective_mask("sample", True) is True      # 샘플은 가짜 값 — 잠금 대상이 아니다

    def test_비교_질문은_양쪽에_같은_접두어_자리가_있다(self):
        from app.envgraph import COMPARE_QUERIES
        for q in COMPARE_QUERIES:
            assert "{T}env_graph" in q["pgq"] and "{T}env_relation" in q["sql"] and "GRAPH_TABLE" not in q["sql"]
            assert "ORDER BY" in q["sql"] and "ORDER BY" in q["pgq"], "정렬이 없으면 다른 행이 뜬다"


class TestEnvAsk:
    """③ 질문(app/envask.py) — Select AI 가 만든 문장을 실행하기 전 거름망, 예시 질문의 조사, 변경 항목 가림. DB 없이 돈다."""

    def test_실행해도_되는_문장만_통과한다(self):
        from app.envask import check_sql
        ok = ["SELECT * FROM env_change WHERE change_type = 'UPDATED'",
              "WITH x AS (SELECT ocid FROM env_resource) SELECT * FROM x;",
              'SELECT a FROM GRAPH_TABLE("OCIENV"."ENV_GRAPH" MATCH (b IS OCI_RESOURCE) -[e IS RELATES]->{1,3} (a) COLUMNS (a.DISPLAY_NAME AS a))',
              # LLM 이 지은 그래프 변수·별칭이 사전 뷰 접두어로 시작해도 통과해야 한다(2026-11-30 실제로 걸렸던 문장)
              'SELECT n FROM GRAPH_TABLE("OCIENV"."ENV_GRAPH" MATCH (user_res IS "OCI_RESOURCE") -[e IS "RELATES"]-> (t) COLUMNS (user_res."DISPLAY_NAME" AS n, 1 AS all_count))']
        for s in ok:
            assert check_sql(s) is None, s
        bad = ["DELETE FROM env_resource", "SELECT 1 FROM dual", "SELECT * FROM env_resource; DROP TABLE env_run",
               "SELECT * FROM dba_users, env_resource", "SELECT * FROM env_run, all_credentials", "SELECT * FROM user_cloud_ai_profiles, env_run", "SELECT UTL_HTTP.REQUEST('http://x') FROM env_resource",
               "SELECT * FROM env_resource FOR UPDATE", "SELECT * FROM v$session, env_resource", "SELECT * FROM sys.obj$, env_run"]
        for s in bad:
            assert check_sql(s), s

    def test_Select_AI_의_실패_설명은_문장으로_보지_않는다(self):
        from app.envask import extract_sql
        assert extract_sql("Sorry, unfortunately a valid SELECT statement could not be generated …\n```sql\nSELECT 1\n```") is None
        assert extract_sql("  SELECT a FROM env_run;  ") == "SELECT a FROM env_run" and extract_sql(None) is None

    def test_예시_질문의_조사(self):
        from app.envask import josa
        assert josa("corp-adb-main", "을", "를") == "을" and josa("ksh-adb-atp-01", "이", "가") == "이"      # main(메인) · 01(일)
        assert josa("ksh-vm-02", "을", "를") == "를" and josa("데이터", "을", "를") == "를" and josa("서브넷", "을", "를") == "을"

    def test_프로필_이름(self):
        from app import envgraph as eg
        from app.envask import profile_name
        assert profile_name("sample", "pgq") == "ENV_SAMPLE_PGQ" and profile_name("real", "sql") == "ENV_REAL_SQL"
        for src, mode in (("other", "pgq"), ("sample", "graph")):
            with pytest.raises(eg.EnvError):
                profile_name(src, mode)

    def test_바뀐_항목은_이름까지_가린다(self):
        from app.envgraph import change_fields
        raw = '{"whitelisted_ips": {"before": ["203.0.113.10", "ex.subnet.app"], "after": []}, "tags.Oracle-Tags.CreatedBy": {"before": null, "after": "kim@example.com"}}'
        plain = change_fields(raw, False)
        assert plain[0] == {"field": "tags.Oracle-Tags.CreatedBy", "before": None, "after": "kim@example.com"}
        masked = change_fields(raw, True)
        assert masked[0]["after"] == "•••@•••" and masked[1]["before"][0] == "203.x.x.x"
        assert change_fields(None, True) == [] and change_fields({"x": 1}, False) == [{"field": "x", "before": None, "after": 1}]


class TestOciMonitorMove:
    """2026-11-30 — ④ 의 현황·변경 이력이 ⑤ 생산성 › OCI 환경 모니터링으로 옮겨 갔다. 기능 지도의 링크가 없는 서브탭을 가리키면 사람이 길을 잃는다."""

    def test_기능_지도_링크는_있는_서브탭만_가리킨다(self):
        from urllib.parse import parse_qs, urlparse

        from app import pgx
        from app.feature_registry import FEATURES
        # 2026-12-17: /graph 는 [Property Graph | RDF] 가 서브탭이고 옛 서브탭은 그 안쪽 나눔(part)이다. 라이브 데모는 데모마다 서브탭이 다르다
        subs = {"/graph": {"common", "pg", "rdf"}, "/productivity": {"lockfree", "priority", "oci"}}
        common_parts = {"why", "models", "oracle", "tour"}           # 2026-12-25 「공통」
        graph_data = {"social", "bank", "oci"}
        graph_parts = {"define", "explore", "ask", "pgq"}
        rdf_parts = {"define", "explore", "triples", "infer", "sparql"}
        impact = {"impact": {"items", "changes", "gaps", "order", "conflicts"}, "compare": set(), "converged": set(), "docs": {"list", "tables", "model", "graph"}}
        live_subs = {"agent": {"define": set(), "run": set(), "history": set()}, "docimpact": impact, "docimpact_own": impact}      # 서브탭 → 안쪽 나눔
        parts = {"status", "resources", "history", "ask"}
        for f in FEATURES:
            url = urlparse(f["path"])
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path in subs and "sub" in q:
                assert q["sub"] in subs[url.path], f"{f['name']} → {f['path']}: 없는 서브탭"
            if url.path == "/graph" and q.get("sub") == "common":
                assert q.get("part") in common_parts, f"{f['name']} → {f['path']}: 공통에 없는 안쪽 나눔"
            if url.path == "/graph" and q.get("sub") == "pg" and "part" in q:
                assert q["part"] in graph_parts, f"{f['name']} → {f['path']}: 없는 안쪽 나눔"
            if url.path == "/graph" and q.get("sub") == "pg":
                # 2026-12-25 데이터 셋 — 빠뜨리면 SNS 예제가 열린다. 직접 입력은 OCI 환경에만, 「질문」 은 OCI 환경과 질문이 있는 세트에
                assert q.get("data") in graph_data, f"{f['name']} → {f['path']}: data 가 없거나 틀렸다"
                if "input" in q:
                    assert q["data"] == "oci", f"{f['name']} → {f['path']}: OCI 환경에만 있는 화면"
                if q.get("part") == "ask" and q["data"] != "oci":
                    assert pgx.SETS[q["data"]].ask is not None, f"{f['name']} → {f['path']}: 질문이 없는 세트"
                if q["data"] != "oci" and q.get("part") == "explore" and "run" in q:
                    assert int(q["run"]) < len(pgx.SETS[q["data"]].queries), f"{f['name']} → {f['path']}: 없는 대표 질의"
            if url.path == "/graph" and q.get("sub") == "rdf":
                assert q.get("part") in rdf_parts, f"{f['name']} → {f['path']}: RDF 에 없는 안쪽 나눔"
            if url.path == "/live" and "sub" in q:
                has = live_subs.get(q.get("demo", ""), {})
                assert q["sub"] in has, f"{f['name']} → {f['path']}: 그 데모에 없는 서브탭"
                assert "part" not in q or q["part"] in has[q["sub"]], f"{f['name']} → {f['path']}: 그 서브탭에 없는 안쪽 나눔"
            if q.get("sub") == "oci":
                assert q.get("part") in parts, f"{f['name']} → {f['path']}: 안쪽 나눔(part)이 없거나 틀렸다"
        oci = [f for f in FEATURES if "sub=oci" in f["path"]]
        assert {parse_qs(urlparse(f["path"]).query)["part"][0] for f in oci} == parts, "모니터링 네 나눔이 다 기능 지도에 있어야 한다"


class TestLiveDemoList:
    """⑦ 라이브 데모 — 목록의 기본값과 줄 모양(app/live.py). 공개 저장소라 기본 목록에는 중립 이름만 둔다."""

    def test_기본_목록은_세_줄이고_키가_주소에_쓸_수_있다(self):
        from app import live
        assert [(d["key"], d["space"]) for d in live.DEFAULT_DEMOS] == [("docimpact", "default"), ("docimpact_own", "own"), ("agent", None)]      # 받은 문서 · 가상 회사 · AI Agent
        for d in live.DEFAULT_DEMOS:
            assert d["kind"] in live.KINDS and d["key"].isascii() and d["label"]

    def test_줄을_화면_모양으로_바꾼다(self):
        from app import live
        assert live.to_demo(("k1", "이름", "agent", None, None, None)) == {"key": "k1", "label": "이름", "kind": "agent", "space": None, "note": None, "sort_order": 0}

    def test_표가_없는_오류를_알아본다(self):
        from app import live
        assert live.is_missing_table(Exception("ORA-00942: table or view does not exist"))
        assert not live.is_missing_table(Exception("ORA-01017: invalid credential"))

    def test_시드와_프론트의_기본_목록이_서버와_같은_키를_쓴다(self):
        import pathlib

        from app import live
        root = pathlib.Path(__file__).resolve().parent.parent
        seed = (root / "sql" / "setup" / "62_live_demo.sql").read_text(encoding="utf-8")
        front = (root / "web" / "src" / "lib" / "live.ts").read_text(encoding="utf-8")
        for d in live.DEFAULT_DEMOS:
            assert f"'{d['key']}', '{d['label']}', '{d['kind']}'" in seed
            assert f"key: '{d['key']}', label: '{d['label']}', kind: '{d['kind']}'" in front


class TestRdfModule:
    """③ Graph › RDF — DB 없이 볼 수 있는 것(app/rdf.py): 문장 거르기 · 이름 줄이기 · SEM_MATCH 조립 · 표본의 모양."""

    def test_SELECT_와_ASK_만_받는다(self):
        from app import rdf
        assert rdf.check_sparql("  SELECT ?s WHERE { ?s ?p ?o } ; ") == "SELECT ?s WHERE { ?s ?p ?o }"
        assert rdf.check_sparql("PREFIX x: <http://e/#> ask { x:a x:b x:c }").lower().endswith("}")
        for bad in ("", "INSERT DATA { :a :b :c }", "DELETE WHERE { ?s ?p ?o }", "SELECT ?s WHERE { ?s ?p ?o } ; DROP GRAPH <g>",
                    "PREFIX : <http://e/#> CLEAR ALL", "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }", "x" * (rdf.SPARQL_MAX + 1)):
            with pytest.raises(rdf.RdfError):
                rdf.check_sparql(bad)

    def test_문자열과_IRI_와_변수_안의_낱말은_막지_않는다(self):
        from app import rdf
        for ok in ('SELECT ?x WHERE { ?x rdfs:label "DROP 금지" }', "SELECT ?x WHERE { ?x <http://e/#delete> ?y }", "SELECT ?add WHERE { ?add ?p ?o }"):
            assert rdf.check_sparql(ok) == ok

    def test_이름을_짧게_줄인다(self):
        from app import rdf
        assert rdf.short(rdf.NS + "doyun") == ":doyun"
        assert rdf.short(rdf.RDFS_NS + "label") == "rdfs:label" and rdf.short(rdf.RDF_NS + "type") == "rdf:type"
        assert rdf.short("http://other.example/x") == "http://other.example/x" and rdf.short(None) == ""

    def test_SEM_MATCH_문장은_따옴표를_겹치고_이름은_상수만_쓴다(self):
        from app import rdf
        sql = rdf.match_sql("SELECT ?s WHERE { ?s ?p 'x' }", "RDF_SAMPLE", "RDFS", "OWNER1")
        assert "?p ''x'' }'" in sql and "SEM_MODELS('RDF_SAMPLE')" in sql and "SEM_RULEBASES('RDFS')" in sql
        assert f"'OWNER1', '{rdf.NET}'" in sql and sql.rstrip().endswith(f"FETCH FIRST {rdf.ROW_LIMIT} ROWS ONLY")
        assert ", NULL, NULL, NULL, NULL, NULL, NULL, NULL,\n" in rdf.match_sql("ASK { ?s ?p ?o }", "G", "", "O")       # 규칙 없음 = NULL
        assert rdf.with_prefix("SELECT ?s WHERE { ?s a :X }").startswith("PREFIX : <")
        assert rdf.with_prefix("PREFIX a: <http://e/#> SELECT ?s WHERE { ?s ?p ?o }").startswith("PREFIX a:")

    def test_모르는_묶음과_Java_오류의_안내(self):
        from app import rdf
        with pytest.raises(rdf.RdfError):
            rdf.get_set("nope")
        assert rdf.SETS["pytest"].test and not rdf.SETS["sample"].test and rdf.SETS["pytest"].graph != rdf.SETS["sample"].graph
        assert rdf.SETS["sample"].inferred("RDFS") == "RDF_SAMPLE_RDFS" and rdf.SETS["sample"].inferred("OWLPRIME") == "RDF_SAMPLE_OWL"
        assert "Java" in rdf.java_hint("ORA-29538: Java not installed") and rdf.java_hint("ORA-29548: x") and rdf.java_hint("ORA-00942") is None

    def test_표본_트리플의_모양(self):
        from app import rdf
        assert len(rdf.SAMPLE_TRIPLES) == len(set(rdf.SAMPLE_TRIPLES)), "겹친 트리플이 있다"
        for s, p, o in rdf.SAMPLE_TRIPLES:
            assert s.startswith("<") and s.endswith(">") and p.startswith("<") and p.endswith(">")
            assert (o.startswith("<") and o.endswith(">")) or o.endswith('"@ko') or o.endswith(f"^^<{rdf.XSD_NS}integer>"), o
        assert len(rdf.SAMPLE_TRIPLES) == 85
        # 추론 비교가 기대는 것 — 부모 · 조상 · 자녀 · 「사람」 은 적지 않는다(추론이 만든다)
        derived = {f"<{rdf.NS}{name}>" for name in ("hasParent", "hasAncestor", "hasChild")}
        assert not [t for t in rdf.SAMPLE_TRIPLES if t[1] in derived]
        assert not [t for t in rdf.SAMPLE_TRIPLES if t[2] == f"<{rdf.NS}Person>" and t[1].endswith("type>")]

    def test_만드는_문장과_예시(self):
        from app import rdf
        st = rdf.define_statements(rdf.SETS["sample"], "OWNER1")
        assert [s["key"] for s in st] == ["network", "graph", "insert", "rdfs", "owl"]
        assert all("OWNER1" in s["sql"] and rdf.NET in s["sql"] for s in st)
        ex = rdf.examples()
        assert len(ex["infer"]) == len(rdf.INFER_QUERIES) and all(q["rulebase"] in rdf.RULEBASES for q in ex["infer"])
        for q in [*rdf.INFER_QUERIES, *rdf.SPARQL_EXAMPLES]:
            assert rdf.check_sparql(q["sparql"]) == q["sparql"]
        assert all(q["inferred"] > q["plain"] for q in rdf.INFER_QUERIES), "예시마다 추론으로 더 나오는 것이 있어야 한다"


class TestProductivityUnits:
    """⑤ 개발생산성 — DB 없이 보는 것: 대기 목표 읽기, SSE 도우미."""

    def test_대기_목표는_기본값이면_미설정이다(self):
        from app.productivity import UNSET_WAIT_TARGET, wait_target
        row = lambda v: {"rows": [{"NAME": "priority_txns_high_wait_target", "VALUE": v}]}  # noqa: E731
        assert wait_target(row(str(UNSET_WAIT_TARGET))) is None
        assert wait_target(row("5")) == 5
        assert wait_target(row("0")) is None and wait_target(row(None)) is None and wait_target(row("x")) is None
        assert wait_target({"rows": [], "error": "ORA-00942"}) is None

    def test_sse_는_단계와_끝과_오류를_이벤트로_낸다(self):
        import asyncio

        from app import sse

        async def collect(run):
            resp = sse.stream(run, label="t")
            return "".join([chunk async for chunk in resp.body_iterator])

        async def good(emit):
            await emit({"no": 1})
            await emit({"p": 50}, "progress")
            return {"ok": True}

        async def bad(emit):
            await emit({"no": 1})
            raise RuntimeError("ORA-00001: 실패\n둘째 줄")

        text = asyncio.run(collect(good))
        assert text == 'event: step\ndata: {"no": 1}\n\nevent: progress\ndata: {"p": 50}\n\nevent: done\ndata: {"ok": true}\n\n'
        text = asyncio.run(collect(bad))
        assert text.startswith('event: step\n') and 'event: error\ndata: {"message": "ORA-00001: 실패\\n둘째 줄"}' in text and "event: done" not in text


class TestSqlSafe:
    """SQL 에 문자열로 끼우는 이름의 검사(app/sqlsafe.py) — bind 를 못 쓰는 자리의 관문."""

    def test_식별자는_대문자로_돌려주고_나머지는_거부한다(self):
        from app.sqlsafe import ident
        assert ident("jdv_customer_dv") == "JDV_CUSTOMER_DV" and ident(" Sys$x#1 ") == "SYS$X#1"
        for bad in ["", None, "1abc", "a b", "a;drop table t", "a'--", 'a"b', "a.b", "가나다", "a" * 129, "x) UNION SELECT"]:
            with pytest.raises(ValueError):
                ident(bad)

    def test_목록에_있는_이름만_받는다(self):
        from app.sqlsafe import one_of
        assert one_of("jdv_customer_dv", ["JDV_CUSTOMER_DV", "JDV_ORDER_DV"]) == "JDV_CUSTOMER_DV"
        with pytest.raises(ValueError):
            one_of("user_tables", ["JDV_CUSTOMER_DV"])

    def test_리터럴은_따옴표를_겹친다(self):
        from app.sqlsafe import literal
        assert literal("it's") == "it''s" and literal(None) == ""


class TestValidationErrorShape:
    """요청 모델 검사 실패(422)도 `{success: false, error}` 모양이다 — 화면이 배열을 그대로 보이지 않게."""

    def test_422_는_앱의_오류_모양이다(self):
        from fastapi.testclient import TestClient

        import main
        c = TestClient(main.app)   # lifespan 을 돌리지 않는다 — DB 에 붙지 않는다
        r = c.post("/api/productivity/lockfree", json={"balance": 0})
        assert r.status_code == 422, r.text
        d = r.json()
        assert d["success"] is False and "balance" in d["error"] and isinstance(d["detail"], list), d
