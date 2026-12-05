"""⑥ DB성능관리 › 1.분석 — 받은 자료 알아보기 · 합치기(app/perf_intake.py) 단위 테스트. DB · 서버 없이 돈다.

정기 점검 한 벌(AWR 리포트 · sar.sh 로그 · EXAchk 결과)을 합성 표본(지어낸 숫자)으로 넣어 본다 — 사용자는 종류를 고르지 않는다.
"""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from app.perf_awr_sample import build_sample_reports
from app.perf_bundle import BundleError
from app.perf_exachk_sample import RUN, build_sample_exachk_files, build_sample_exachk_zip
from app.perf_intake import IGNORED_NOTE, UNKNOWN_NOTE, analyze_upload
from app.perf_sample import build_sample_zip
from app.perf_sar_sample import build_sample_sar_logs


def _zip(entries) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries:
            zf.writestr(zipfile.ZipInfo(name, date_time=(2026, 11, 11, 10, 0, 0)), data)
    return buf.getvalue()


@pytest.fixture(scope="module")
def reports():
    return [(n, h.encode()) for n, h in build_sample_reports()]


@pytest.fixture(scope="module")
def logs():
    return build_sample_sar_logs()


@pytest.fixture(scope="module")
def exa():
    return (f"{RUN}.zip", build_sample_exachk_zip())


@pytest.fixture(scope="module")
def hc(reports, logs, exa):
    return analyze_upload(reports + logs + [exa])


def _screen(view, sid):
    return next(s for s in view["screens"] if s["id"] == sid)


def _notes(view, sid="overview"):
    p = next((p for p in _screen(view, sid)["panels"] if p.get("title") == "읽으면서 걸러 낸 것"), None)
    return {r[0]: r[1] for r in p["rows"]} if p else {}


class TestHealthCheck:
    def test_세_자료가_한_화면에(self, hc):
        m = hc["meta"]
        assert (m["kind"], m["title"], m["db_name"], [p["kind"] for p in m["parts"]]) == ("hc", "DEMODB", "DEMODB", ["awr", "sar", "exachk"])
        assert [(s["id"], s.get("part")) for s in hc["screens"]] == [
            ("overview", None), ("compare", "awr"), ("load", "awr"), ("wait", "awr"), ("sql", "awr"), ("sqltrack", "awr"), ("os", "awr"), ("exadata", "awr"),
            ("host", "sar"), ("cell", "sar"), ("exachk", "exachk"), ("exachk_item", "exachk")]
        assert m["files"] == 47 + 3 + 1 and m["skipped"] == 0      # EXAchk 결과 한 벌 = 한 건(그 안의 log · outfiles · HTML 은 세지 않는다)
        json.dumps(hc, ensure_ascii=False)

    def test_개요는_자료마다의_숫자_줄로_시작한다(self, hc):
        panels = _screen(hc, "overview")["panels"]
        assert [(p["type"], p.get("title"), p.get("role")) for p in panels[:3]] == [
            ("stats", "AWR", "summary"), ("stats", "서버 자원(sar.sh)", "summary"), ("stats", "EXAchk", "summary")]
        assert [p.get("title") for p in panels[3:6]] == ["평균 활성 세션 추이", "DB 서버 CPU 사용률 — 노드별", "EXAchk — CRITICAL · FAIL (4개)"]
        assert panels[-1]["title"] == "읽으면서 걸러 낸 것"      # sar 의 끊긴 시간 · 수집 실패 줄
        notes = _notes(hc)
        assert "수집이 끊긴 시간" in notes and "값이 모두 0 인 줄" in notes

    def test_파일_객체로_받아도_같다(self, logs, exa):
        """라우터는 디스크에 받아 둔 파일을 파일 객체로 넘긴다."""
        a = analyze_upload(logs + [exa])
        b = analyze_upload([(n, io.BytesIO(d)) for n, d in logs + [exa]])
        assert a == b and a["meta"]["kind"] == "hc"


class TestSingleKind:
    def test_sar_만(self, logs):
        v = analyze_upload(logs)
        assert (v["meta"]["kind"], v["meta"]["title"]) == ("sar", "서버 자원 로그")
        assert [s["id"] for s in v["screens"]] == ["overview", "host", "cell"] and v["screens"][0]["panels"][0]["role"] == "summary"

    def test_EXAchk_만은_자기_화면이_곧_개요(self, exa):
        v = analyze_upload([exa], ignored=["memo.pdf"])
        assert (v["meta"]["kind"], v["meta"]["title"]) == ("exachk", "EXAchk") and [s["id"] for s in v["screens"]] == ["exachk", "exachk_item"]
        assert _notes(v, "exachk") == {"memo.pdf": IGNORED_NOTE}

    def test_AWR_만은_예전_화면_그대로(self, reports):
        v = analyze_upload(reports[:4], ignored=["memo.pdf"])
        assert v["meta"]["kind"] == "awrhtml" and v["meta"]["reports"] == 4 and _notes(v)["memo.pdf"] == IGNORED_NOTE


class TestSkipped:
    def test_브라우저가_거른_파일도_적는다(self, logs):
        v = analyze_upload(logs, ignored=["a.pdf", "b.docx"])
        notes = _notes(v)
        assert notes["a.pdf"] == IGNORED_NOTE and notes["b.docx"] == IGNORED_NOTE
        assert v["meta"]["skipped"] == 2 and v["meta"]["files"] == 5

    def test_같은_까닭이_많으면_한_줄로(self, logs):
        notes = _notes(analyze_upload(logs, ignored=[f"f{i}.pdf" for i in range(6)]))
        assert notes["f0.pdf 외 5개"].startswith(IGNORED_NOTE + " — f1.pdf")

    def test_모르는_파일과_EXAchk_가_아닌_JSON(self, logs):
        v = analyze_upload(logs + [("readme.txt", b"hello"), ("conf.json", b'{"a": 1}')])
        notes = _notes(v)
        assert notes["readme.txt"] == UNKNOWN_NOTE and "EXAchk 결과가 아닌 JSON" in notes["conf.json"]

    def test_운영체제가_붙인_파일은_세지도_적지도_않는다(self, logs):
        v = analyze_upload(logs + [(".DS_Store", b"x"), ("__MACOSX/._sar.log", b"x"), ("Thumbs.db", b"x")])
        assert v["meta"]["files"] == 3 and v["meta"]["skipped"] == 0

    def test_결과가_없는_EXAchk(self, logs):
        summary = next(d for n, d in build_sample_exachk_files() if n.endswith("exachk_summary.json"))
        v = analyze_upload(logs + [("exachk_summary.json", summary)])
        assert v["meta"]["kind"] == "sar" and "점검 결과" in _notes(v)["EXAchk"]

    def test_큰_로그(self, logs, monkeypatch):
        monkeypatch.setattr("app.perf_intake.MAX_LOG_BYTES", 1000)
        with pytest.raises(BundleError, match="알아볼 수 있는 자료가 없습니다.*너무 크다"):
            analyze_upload(logs[:1])


class TestZip:
    def test_zip_안의_zip(self, logs, exa):
        v = analyze_upload([("hc.zip", _zip(logs + [exa]))])
        assert [p["kind"] for p in v["meta"]["parts"]] == ["sar", "exachk"] and v["meta"]["skipped"] == 0

    def test_두_겹까지만_연다(self, logs, exa):
        inner = _zip([exa])
        v = analyze_upload([("hc.zip", _zip(logs + [("mid.zip", _zip([("inner.zip", inner)]))]))])
        assert [p["kind"] for p in v["meta"]["parts"]] == ["sar"] and "두 겹까지만" in _notes(v)["hc.zip/mid.zip/inner.zip"]

    def test_EXAchk_zip_과_풀어_둔_upload_를_같이_넣어도_한_벌(self, exa):
        loose = [(n.rsplit("/", 1)[-1], d) for n, d in build_sample_exachk_files() if "/upload/" in n]
        v = analyze_upload([exa] + loose)
        assert v["meta"]["kind"] == "exachk" and not _notes(v, "exachk")

    def test_csv_묶음은_섞지_않는다(self, logs):
        with pytest.raises(BundleError, match="하나만 따로"):
            analyze_upload(logs + [("b.zip", build_sample_zip())])

    def test_읽을_것이_없으면_까닭을_말한다(self):
        with pytest.raises(BundleError, match="알아볼 수 있는 자료가 없습니다.*readme.txt"):
            analyze_upload([("readme.txt", b"hello"), ("b.txt", b"x")])
