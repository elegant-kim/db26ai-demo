"""⑥ DB성능관리 › 1.분석 — EXAchk 결과 읽기 단위 테스트. DB · 서버 없이 돈다.

입력은 app/perf_exachk_sample.py 의 합성 결과 — 점검 항목 · 메시지 · 권고 글 · 숫자는 전부 지어낸 것이고,
실제 결과 zip 의 폴더 · JSON 모양(upload/ 의 결과 · 요약 · 권고 · 메타 · 끝나지 않은 점검)만 흉내 낸다.
"""
from __future__ import annotations

import json

import pytest

from app.perf_bundle import BundleError
from app.perf_exachk import (
    ExachkSet,
    _checks,
    _detail,
    _names,
    _Run,
    exachk_part,
    json_role,
    rec_sections,
    rec_text,
    zip_wants,
)
from app.perf_exachk_sample import RUN, SCORE, _rec, build_sample_exachk_files


@pytest.fixture(scope="module")
def files():
    return build_sample_exachk_files()


def _set(files, group="g", drop=(), edit=None) -> ExachkSet:
    """upload/ 의 JSON 을 넣은 한 벌. drop = 빼는 파일(이름 일부), edit = {이름 일부: JSON 을 고치는 함수}."""
    xs = ExachkSet()
    for n, d in files:
        if not zip_wants(n) or any(x in n for x in drop):
            continue
        for key, fn in (edit or {}).items():
            if key in n:
                d = json.dumps(fn(json.loads(d))).encode()
        xs.add(n, d, group)
    return xs


@pytest.fixture(scope="module")
def part(files):
    return exachk_part(_set(files))


def _screen(part, sid):
    return next(s for s in part["screens"] if s["id"] == sid)


def _panel(screen, title_start):
    return next(p for p in screen["panels"] if (p.get("title") or "").startswith(title_start))


def _body(files, key):
    return next(d for n, d in files if n.endswith(key))


class TestRole:
    def test_이름으로(self):
        up = f"{RUN}/upload/"
        assert json_role(f"{up}{RUN}_exachk_results.json") == "results" and json_role(f"{up}exachk_summary.json") == "summary"
        assert json_role("exachk_recommendations.json") == "recs" and json_role("exachk_metadata.json") == "meta"
        assert json_role(f"{RUN}_exachk_exceptions.json") == "exceptions"
        assert json_role("exachk_valid_checks.json") == "skip" and json_role("check_env.json") == "skip"
        assert json_role("exachk_demodb01_DEMODB_111126_093012.json") == "results?"      # 결과와 같은 내용의 사본 — 결과가 없을 때만 쓴다
        assert json_role("notes.txt") == "" and json_role("other.json") == ""

    def test_이름이_바뀌었으면_내용으로(self, files):
        assert json_role("a.json", _body(files, "_exachk_results.json")) == "results"
        assert json_role("b.json", _body(files, "exachk_summary.json")) == "summary"
        assert json_role("c.json", _body(files, "exachk_recommendations.json")) == "recs"
        assert json_role("d.json", _body(files, "_exachk_exceptions.json")) == "exceptions"
        assert json_role("e.json", _body(files, "exachk_metadata.json")) == "meta"
        assert json_role("f.json", b'{"a": 1}') == ""

    def test_zip_에서_꺼낼_것은_upload_의_JSON_만(self):
        assert zip_wants(f"{RUN}/upload/exachk_summary.json") and zip_wants("upload/x.json")
        assert not zip_wants(f"{RUN}/{RUN}.html") and not zip_wants(f"{RUN}/outfiles/check_env.json")


class TestText:
    def test_권고_HTML_을_글로_나눈다(self):
        text = rec_text(_rec("good", "bad", "run <cmd> & wait\nthen check"))
        assert "<br>" not in text and "<pre>" not in text and "run <cmd> & wait" in text
        assert rec_sections(text) == {"benefit": "good", "risk": "bad", "action": "run <cmd> & wait\nthen check"}

    def test_제목이_없으면_글_전체가_조치(self):
        assert rec_sections("just do it") == {"action": "just do it"}

    def test_상세_출력의_줄바꿈은_글자로_들어_있다(self):
        assert _detail("a\\nb\\tc ") == "a\nb\tc"


class TestSet:
    def test_깨진_파일_하나가_나머지를_버리지_않는다(self, files):
        xs = _set(files)
        xs.add(f"{RUN}/upload/broken_exachk_exceptions.json", b"[{broken", "g")
        assert xs.skipped and xs.skipped[0][0] == "broken_exachk_exceptions.json" and "JSON 으로 읽지 못했습니다" in xs.skipped[0][1]
        p = exachk_part(xs)
        assert any(n[0] == "broken_exachk_exceptions.json" for n in p["notes"]) and len(p["screens"]) == 2

    def test_결과_목록이_아니면_적는다(self, files):
        xs = _set(files, drop=("_exachk_results.json",))
        xs.add(f"{RUN}/upload/{RUN}_exachk_results.json", b'{"exachkID": 1}', "g")
        assert "모양이 아니다" in xs.skipped[0][1] and not xs.has_results()
        with pytest.raises(BundleError, match="찾지 못했습니다"):
            xs.pick()

    def test_같은_때_돈_사본은_말없이_하나로(self, files):
        """zip 과 그 안의 upload 폴더를 같이 넣은 경우 — 요약 · 권고까지 갖춘 쪽을 고르고 아무것도 적지 않는다."""
        xs = _set(files, group="loose", drop=("exachk_summary.json", "exachk_recommendations.json"))
        for n, d in files:
            if zip_wants(n):
                xs.add(n, d, "zip")
        run = xs.pick()
        assert run.group == "zip" and run.summary is not None and not xs.skipped

    def test_여러_번_돈_결과는_가장_나중_것만(self, files):
        def older(rows):
            return [dict(r, exachkExecTimestamp="2026-10-01 08:00:00") for r in rows]
        xs = _set(files, group="old", edit={"_exachk_results.json": older})
        for n, d in files:
            if zip_wants(n):
                xs.add(n, d, "new")
        assert xs.pick().group == "new"
        assert "2벌" in xs.skipped[0][1] and "2026-10-01 08:00" in xs.skipped[0][1]


class TestChecks:
    def test_화면과_JSON_직렬화(self, part):
        assert [s["id"] for s in part["screens"]] == ["exachk", "exachk_item"] and part["kind"] == "exachk"
        json.dumps(part, ensure_ascii=False)
        assert part["label"] == f"EXAchk 2026-11-11 · 점수 {SCORE} · 결과 61건" and not part["notes"]

    def test_결과별_건수(self, part):
        items = {i["label"]: (i["value"], i.get("hint")) for i in _screen(part, "exachk")["panels"][0]["items"]}
        assert items["EXAchk 건강 점수"][0] == str(SCORE)
        assert [items[s] for s in ("CRITICAL", "FAIL", "WARNING", "INFO", "PASS")] == [
            (1, "점검 1개 · 결과 2건"), (3, "점검 3개 · 결과 4건"), (5, "점검 5개 · 결과 6건"), (4, "점검 4개 · 결과 6건"), (17, "점검 17개 · 결과 43건")]

    def test_대상_종류별_막대는_결과_건수를_쌓는다(self, part):
        bar = _panel(_screen(part, "exachk"), "대상 종류별 결과")
        assert bar["type"] == "bar" and bar["stacked"] and bar["wide"]
        assert sum(sum(s["data"]) for s in bar["series"]) == 61 and bar["labels"][0] == "서버(OS)"

    def test_먼저_볼_것이_위에(self, part):
        titles = [p.get("title") for p in _screen(part, "exachk")["panels"]]
        assert titles[3:6] == ["CRITICAL · FAIL — 먼저 볼 것 (4개)", "WARNING (5개)", "INFO (4개)"] and titles[-1] == "통과한 점검 (17개)"

    def test_한_점검의_결과는_가장_나쁜_것으로_모은다(self, files):
        """HugePages 점검은 demodb01 FAIL · demodb02 PASS — 한 줄로, 결과가 난 곳은 demodb01 만."""
        c = next(c for c in _checks(_set(files).pick()) if c["name"].startswith("HugePages"))
        assert (c["status"], c["where"], c["places"], c["bad_places"], c["target"]) == ("FAIL", ["demodb01"], 2, 1, "서버(OS)")
        assert "\nHugePages_Total:   61440" in c["detail"] and "# sysctl -p" in c["action"] and c["risk"] and c["benefit"]

    def test_항목별_상세는_고르는_값마다_패널이_있다(self, part):
        item = _screen(part, "exachk_item")
        opts = [o["value"] for o in item["pickers"][0]["options"]]
        assert len(opts) == 13 and [p["tags"]["check"] for p in item["panels"]] == opts
        hp = next(p for p in item["panels"] if "HugePages" in p["title"])
        blocks = {b["label"]: b for b in hp["blocks"]}
        assert blocks["상세 출력"]["mono"] and blocks["조치(Action / Repair)"]["mono"] and "확인한 곳 2곳 중 1곳" in blocks["그 결과가 난 곳"]["body"]

    def test_점검_환경의_서버는_요약에서_없으면_DB_쪽_점검에서(self, files):
        """대상 종류 HOST 의 점검은 DB 서버 · 스토리지 서버 양쪽에서 돈다 — 그것으로 세면 셀이 DB 서버로 들어간다."""
        for xs in (_set(files), _set(files, drop=("exachk_summary.json",))):
            env = _panel(_screen(exachk_part(xs), "exachk"), "점검 환경")["data"]
            assert env["DB 서버"] == "2대 — demodb01, demodb02" and env["스토리지 서버"] == "3대 — democel01, democel02, democel03"

    def test_빠진_파일과_건수가_다른_요약은_적는다(self, files):
        p = exachk_part(_set(files, drop=("exachk_summary.json", "exachk_recommendations.json")))
        notes = {n[0]: n[1] for n in p["notes"]}
        assert "건강 점수" in notes["EXAchk 요약"] and "조치 칸이 비어" in notes["EXAchk 권고"]

        def more_fails(s):
            s["System Health Score"]["Failed checks"] = 9
            return s
        p = exachk_part(_set(files, edit={"exachk_summary.json": more_fails}))
        notes = {n[0]: n[1] for n in p["notes"]}
        assert "FAIL 요약 9 · 결과 4" in notes["EXAchk 요약과 결과 파일의 건수가 다르다"]

    def test_개요에_놓을_것(self, part):
        s = part["summary"]
        assert s["title"] == "EXAchk" and s["role"] == "summary" and s["items"][1]["value"] == "1 · 3"
        assert part["overview"][0]["title"] == "EXAchk — CRITICAL · FAIL (4개)" and len(part["overview"][0]["rows"]) == 4


def test_보고서가_가릴_이름_실제_결과의_모양():
    """실제 결과의 클러스터 요약은 「호스트 : 장비 모델」 이다(관리 이름이 아니다). 스토리지 서버 점검의 노드에는 그 점검을 돌린 DB 서버와
    'Cluster Wide' 가 섞여 온다 — 그대로 모으면 보고서가 DB 서버를 「셀4」 로, 모델(X8-2)을 「관리1」 로 바꿨다(2026-12-06 실제 자료)."""
    run = _Run("x")
    run.summary = {"Cluster Summary": {
        "Cluster Name": "demo-clu",
        "Database Servers": {"2": ["demodb01   : X8-2", "demodb02   : X8-2"]},
        "Storage Servers": {"3": ["democel01   :   X8-2", "democel02   :   X8-2", "democel03   :   X8-2"]}}}
    run.results = (
        [{"exachkTargetType": "STORAGE_CELL", "NodeName": n} for n in ("demodb01", "democel01", "democel02", "democel03", "Cluster Wide")]
        + [{"exachkTargetType": "CLUSTER", "NodeName": "Cluster Wide"}, {"exachkTargetType": "CRS", "NodeName": "Cluster Wide"}]
        + [{"exachkTargetType": "HOST", "NodeName": n} for n in ("demodb01", "democel02")]
        + [{"exachkTargetType": "RDBMS", "NodeName": f"demodb0{i}", "InstanceName": f"DEMODB{i}", "DBName": "DEMODB"} for i in (1, 2)])
    n = _names(run)
    assert n["cell"] == ["democel01", "democel02", "democel03"]
    assert n["host"] == ["demodb01", "demodb02"]
    assert n["cluster"] == ["demo-clu"] and "ilom" not in n
    # 요약이 없으면 스토리지 서버 점검의 노드 중 DB 쪽 점검에 나오지 않는 것만 셀
    run.summary = None
    n = _names(run)
    assert n["cell"] == ["democel01", "democel02", "democel03"] and n["host"] == ["demodb01", "demodb02"] and "cluster" not in n
    # 뒤가 모델 꼴이 아니면 관리 이름일 수 있다 — 가린다
    run.summary = {"Cluster Summary": {"Database Servers": {"1": ["demodb01 : demodb01-ilom"]},
                                       "Storage Servers": {"1": ["democel01 : X9M-2L", "democel02 : X10M", "democel03 : X8M-2"]}}}
    assert _names(run)["ilom"] == ["demodb01-ilom"]

