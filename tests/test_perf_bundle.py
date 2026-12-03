"""⑥ DB성능관리 › 시스템 분석 — AWR 수집 결과(csv.zip) 파서 단위 테스트. DB · 서버 없이 돈다.

입력은 app/perf_sample.py 의 합성 표본(지어낸 숫자, 수집 스크립트가 내는 모양 그대로).
"""
from __future__ import annotations

import io
import json
import zipfile

import pytest

from app.perf_bundle import BundleError, _num, _parse_csv, build_view, parse_bundle, read_bundle
from app.perf_sample import build_sample_zip


@pytest.fixture(scope="module")
def view():
    return parse_bundle(build_sample_zip())


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


def _screen(view, sid):
    return next(s for s in view["screens"] if s["id"] == sid)


class TestCsv:
    def test_오라클식_숫자(self):
        assert _num(".04") == 0.04 and _num("13.38") == 13.38 and _num("1304") == 1304 and isinstance(_num("1304"), int)
        assert _num("") is None and _num("User I/O") == "User I/O" and _num("-.5") == -0.5

    def test_표와_차트를_첫_줄로_가른다(self):
        assert _parse_csv("db/x_table", "A,B\n1,2\n")["kind"] == "table"
        assert _parse_csv("db/x_chart", ",I1,I2\n2026-11-10 01:00,1,2\n")["kind"] == "chart"
        assert _parse_csv("db/x_chart", ",I1\n")["rows"] == []          # 머리줄만

    def test_마지막_열에_남은_쉼표는_합치고_모자란_칸은_채운다(self):
        f = _parse_csv("db/x_table", "ID,N,TEXT\na,1,select a, b from t\nb\n")
        assert f["rows"] == [["a", "1", "select a, b from t"], ["b", "", ""]]

    def test_경과시간_Top_SQL_의_틀린_머리줄을_바로잡는다(self):
        """수집 스크립트 머리줄은 EXECUTIONS,ELAPSED_TIME,ELAPSED_TIME 이지만 값은 경과 · 실행 · 건당 경과 순이다."""
        f = _parse_csv("db/sql/elapsed_time_table_inst_00", "SQL_ID,EXECUTIONS,ELAPSED_TIME,ELAPSED_TIME,TOTAL_RATIO,CPU_TIME_RATIO,IOWAIT_RATIO,SQL_TEXT\nabc,333,34556,.01,10.39,99.01,0,SELECT ...\n")
        assert f["header"][1:4] == ["ELAPSED_TIME", "EXECUTIONS", "ELAPSED_TIME_PE"]
        # 다른 기준의 표는 머리줄이 맞다 — 건드리지 않는다
        g = _parse_csv("db/sql/cpu_time_table_inst_00", "SQL_ID,ELAPSED_TIME,EXECUTIONS,CPU_TIME\n")
        assert g["header"] == ["SQL_ID", "ELAPSED_TIME", "EXECUTIONS", "CPU_TIME"]


class TestReadBundle:
    def test_zip_이_아니면_거절(self):
        with pytest.raises(BundleError, match="zip 파일이 아닙니다"):
            read_bundle(b"not a zip")

    def test_수집_결과가_아니면_거절(self):
        with pytest.raises(BundleError, match="csv/db"):
            read_bundle(_zip({"readme.txt": "hello", "csv/other/x.csv": "A\n1\n"}))

    def test_앞에_폴더가_더_있어도_읽고_경로_탈출은_버린다(self):
        files = read_bundle(_zip({
            "site_a/csv/db/intro/setup_table.csv": "DBID\n1\n",
            "csv/db/../../etc/passwd.csv": "A\n1\n",
            "csv/db/intro/notes.txt": "x",
        }))
        assert list(files) == ["db/intro/setup_table"]

    def test_파일_수_상한(self, monkeypatch):
        import app.perf_bundle as pb
        monkeypatch.setattr(pb, "MAX_FILES", 2)
        with pytest.raises(BundleError, match="너무 많습니다"):
            read_bundle(_zip({f"csv/db/a{i}.csv": "A\n" for i in range(3)}))

    def test_풀린_크기_상한(self, monkeypatch):
        import app.perf_bundle as pb
        monkeypatch.setattr(pb, "MAX_TOTAL_BYTES", 10)
        with pytest.raises(BundleError, match="압축을 푼 크기"):
            read_bundle(_zip({"csv/db/a.csv": "A\n" + "1\n" * 100}))


class TestView:
    def test_화면_여섯과_JSON_직렬화(self, view):
        assert [s["id"] for s in view["screens"]] == ["overview", "load", "wait", "sql", "memory", "ash"]
        json.dumps(view)        # NaN · 직렬화 못 하는 값이 없어야 한다
        m = view["meta"]
        assert m["instances"] == ["1", "2"] and m["version_mismatch"] is False and m["exa_files_with_data"] == 0

    def test_패널마다_출처_파일이_실제로_있다(self, view):
        files = read_bundle(build_sample_zip())
        for s in view["screens"]:
            for p in s["panels"]:
                for src in p.get("src", []):
                    assert "*" in src or src in files, f"{s['id']} / {p.get('title')}: {src}"

    def test_고르는_값마다_보일_패널이_있다(self, view):
        for s in view["screens"]:
            for pk in s["pickers"]:
                for o in pk["options"]:
                    assert any(p.get("tags", {}).get(pk["key"]) == o["value"] for p in s["panels"]), f"{s['id']} {pk['key']}={o['value']}"

    def test_부하_화면은_차트가_표보다_먼저(self, view):
        types = [p["type"] for p in _screen(view, "load")["panels"]]
        assert types[0] == "stats" and types[1] == "line" and types.index("table") > types.index("line")

    def test_Load_Profile_은_지표가_행_인스턴스가_열(self, view):
        t = next(p for p in _screen(view, "load")["panels"] if p.get("title", "").startswith("Load Profile"))
        assert t["columns"] == ["지표", "단위", "인스턴스 1", "인스턴스 2", "전체"]
        db_time = next(r for r in t["rows"] if r[0] == "DB Time")
        assert db_time[1] == "초/초" and abs(db_time[2] + db_time[3] - db_time[4]) < 0.02

    def test_gc_차트_제목은_파일_이름이_아니라_실제_통계(self, view):
        """수집 스크립트의 gc_*_served 파일에는 received 통계가 들어 있다(통계 ID 로 확인, 2026-12-03)."""
        p = next(p for p in _screen(view, "load")["panels"] if p.get("src") == ["db/sysstat_chart/gc_cr_blocks_served_chart"])
        assert p["title"] == "gc cr blocks received"

    def test_Top_이벤트_차트의_계열_이름은_표의_행_순서(self, view):
        w = _screen(view, "wait")
        table = next(p for p in w["panels"] if p.get("title") == "Top 이벤트(foreground)" and p["tags"]["inst"] == "00")
        chart = next(p for p in w["panels"] if p.get("title", "").startswith("Top 이벤트 추이") and p["tags"]["inst"] == "00")
        names = [r[0] for r in table["rows"]]
        assert [s["name"] for s in chart["series"]] == names[: len(chart["series"])]
        assert chart["series"][0]["name"] == "DB CPU" and chart["series"][0]["color"] == "wait-cpu"
        # 차트 합(시작 스냅샷 포함 25점) ≥ 표 합(24구간), 순위는 같다
        sums = [sum(v or 0 for v in s["data"]) for s in chart["series"]]
        assert sums == sorted(sums, reverse=True)

    def test_Top_SQL_표는_바로잡은_열_순서로_읽는다(self, view):
        t = next(p for p in _screen(view, "sql")["panels"] if p["type"] == "table" and p["tags"].get("metric") == "elapsed_time" and p["tags"]["inst"] == "00")
        assert t["columns"][:4] == ["SQL ID", "경과(초)", "실행", "건당 경과(초)"]
        for r in t["rows"]:                                           # 경과 ≈ 실행 × 건당 — 열이 바뀌어 읽히면 깨진다
            assert abs(r[1] - r[2] * r[3]) <= max(0.01 * r[2], 0.02 * r[1]), r

    def test_여러_기준에_겹치는_SQL_이_맨_앞(self, view):
        s = _screen(view, "sql")
        first = next(p for p in s["panels"] if p["tags"].get("inst") == "00")
        assert first["title"] == "여러 기준에 겹쳐 나오는 SQL"
        counts = [r[1] for r in first["rows"]]
        assert counts == sorted(counts, reverse=True) and counts[0] > 1 and counts[0] > counts[-1]

    def test_인스턴스가_하나면_전체만_남긴다(self):
        files = {
            "db/intro/setup_table": _parse_csv("db/intro/setup_table", "DBID,INST_NUM,BEGIN_INTERVAL_TIME,END_INTERVAL_TIME,BEGIN_SNAP_ID,END_SNAP_ID\n1,2,2026-12-02_08:00,2026-12-03_08:00,1,2\n"),
            "db/event/system_class_table_inst_00": _parse_csv("db/event/system_class_table_inst_00", "WAIT_CLASS,TOTAL_WAITS,TIME_WAITED,AVG_WAITED_MS,DB_TIME_RATIO\nDB CPU,,10,,80\n"),
            "db/event/system_class_table_inst_02": _parse_csv("db/event/system_class_table_inst_02", "WAIT_CLASS,TOTAL_WAITS,TIME_WAITED,AVG_WAITED_MS,DB_TIME_RATIO\nDB CPU,,10,,80\n"),
        }
        w = _screen(build_view(files), "wait")
        assert w["pickers"] == [] and all(p["tags"]["inst"] == "00" for p in w["panels"])

    def test_값이_없는_화면은_빠지고_개요는_남는다(self):
        files = {"db/intro/setup_table": _parse_csv("db/intro/setup_table", "DBID\n1\n")}
        v = build_view(files)
        assert [s["id"] for s in v["screens"]] == ["overview"]

    def test_받은_것과_빈칸(self, view):
        inv = _screen(view, "overview")["panels"][-1]
        assert inv["title"] == "받은 것과 빈칸"
        exa = next(r for r in inv["rows"] if r[0] == "Exadata")
        assert exa[1:4] == [3, 0, 3]                                   # 파일 3 · 값 있음 0 · 머리줄만 3
        assert sum(r[1] for r in inv["rows"]) == view["meta"]["files"]
        assert all(r[4] == 0 for r in inv["rows"]), "표본의 값 있는 파일은 전부 어느 화면에든 쓰여야 한다"


class TestSample:
    def test_같은_씨앗이면_같은_묶음(self):
        assert build_sample_zip() == build_sample_zip()

    def test_수집_스크립트가_내는_모양을_따른다(self):
        zf = zipfile.ZipFile(io.BytesIO(build_sample_zip()))
        head = zf.read("csv/db/sql/elapsed_time_table_inst_00.csv").decode().split("\n")[0]
        assert head.startswith("SQL_ID,EXECUTIONS,ELAPSED_TIME,ELAPSED_TIME")      # 틀린 머리줄 그대로
        body = zf.read("csv/db/summary/load_profile_table_05.csv").decode()
        assert ",.9," in body or ",.83," in body                                    # 앞자리 0 없는 숫자
