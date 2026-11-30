"""단위 테스트 — DB·서버 없이 도는 순수 함수 검증."""
from __future__ import annotations

import pytest

from app.redact import RedactSecretsMiddleware, redact
from app.vector_search import _ctx_stem, _vec_to_str, to_contains_query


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


class TestProfileWizard:
    """PoC 3-A — 폼 → CREATE_PROFILE attributes. OCI 는 region 필수, 빈 값은 안 넣는다."""

    def test_openai_호환(self):
        from app.profiles import build_attributes, plsql_for
        attrs, errs = build_attributes({"provider": "openai", "credential_name": "MY_OPENAI_CRED", "model": "gpt-4o",
                                        "provider_endpoint": "https://api.openai.com/v1",
                                        "object_list": [{"owner": "demo26ai", "name": "poc_stores"}, {"name": "poc_sales"}], "annotations": True, "conversation": False, "embedding_model": ""},
                                       default_owner="APPUSER")
        # 명시한 owner 는 대문자로, 비운 owner 는 접속 스키마(default_owner)로 — 'ADMIN' 같은 상수는 없다 (2026-10-11)
        assert not errs and attrs["object_list"] == [{"owner": "DEMO26AI", "name": "POC_STORES"}, {"owner": "APPUSER", "name": "POC_SALES"}] and attrs["annotations"] is True and "embedding_model" not in attrs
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
    """④ Property Graph(OCI 환경) — 가림·출처·태그 해석. DB 없이 돈다."""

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
    """④ 질문(app/envask.py) — Select AI 가 만든 문장을 실행하기 전 거름망, 예시 질문의 조사, 변경 항목 가림. DB 없이 돈다."""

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

        from app.feature_registry import FEATURES
        subs = {"/graph": {"explore", "ask", "pgq"}, "/productivity": {"lockfree", "priority", "oci"}}
        parts = {"status", "resources", "history", "ask"}
        for f in FEATURES:
            url = urlparse(f["path"])
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path in subs and "sub" in q:
                assert q["sub"] in subs[url.path], f"{f['name']} → {f['path']}: 없는 서브탭"
            if q.get("sub") == "oci":
                assert q.get("part") in parts, f"{f['name']} → {f['path']}: 안쪽 나눔(part)이 없거나 틀렸다"
        oci = [f for f in FEATURES if "sub=oci" in f["path"]]
        assert {parse_qs(urlparse(f["path"]).query)["part"][0] for f in oci} == parts, "모니터링 네 나눔이 다 기능 지도에 있어야 한다"
