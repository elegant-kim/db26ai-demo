"""⑥ DB성능관리 › 1.분석 — AWR HTML 리포트 여러 장 읽기 단위 테스트. DB · 서버 없이 돈다.

입력은 app/perf_awr_sample.py 의 합성 표본(지어낸 숫자, 실제 리포트의 표 summary · 머리줄 · 숫자 모양 그대로).
"""
from __future__ import annotations

import json
import re

import pytest

from app.perf_awr_sample import MISSING, build_sample_awr_zip, build_sample_reports
from app.perf_awrset import (
    AwrSet,
    _db_time_s,
    _dur,
    _ms,
    _n,
    _time,
    build_awr_view,
    parse_awr_files,
    parse_awr_zip,
    read_report,
    wait_classes,
)
from app.perf_bundle import BundleError
from app.perf_intake import analyze_upload
from app.perf_sample import build_sample_zip


@pytest.fixture(scope="module")
def reports():
    return build_sample_reports()


@pytest.fixture(scope="module")
def view(reports):
    return parse_awr_files(reports)


def _screen(view, sid):
    return next(s for s in view["screens"] if s["id"] == sid)


def _panel(screen, title, **tags):
    return next(p for p in screen["panels"] if p.get("title") == title and all(p.get("tags", {}).get(k) == v for k, v in tags.items()))


class TestValues:
    def test_AWR_이_찍는_숫자(self):
        assert _n("3,044,260") == 3044260 and isinstance(_n("3,044,260"), int)
        assert _n("59.83 (mins)") == 59.83 and _n("1,007.09") == 1007.09 and _n("17.9M") == 17.9e6
        assert _n("") is None and _n("User I/O") is None and _n(None) is None

    def test_단위가_붙은_시간은_숫자로_읽지_않는다(self):
        """'113.78us' 를 113.7 로 잘라 읽으면 그럴듯한 틀린 값이 된다 — 평균 대기는 _ms 만 읽는다."""
        assert _n("113.78us") is None and _n("3.14ms") is None
        assert _ms("113.78us") == pytest.approx(0.11378) and _ms("3.14ms") == 3.14 and _ms("2.5s") == 2500 and _ms("7") == 7

    def test_스냅샷_시각(self):
        assert _time("10-Nov-26 09:00:27").strftime("%Y-%m-%d %H:%M:%S") == "2026-11-10 09:00:27"
        assert _time("2026-11-10 00:00:12") is not None and _time("5월 02 09:00") is None


class TestReadReport:
    def test_한_장에서_꺼내는_것(self, reports):
        name, html = reports[0]
        r = read_report(name, html)
        assert (r["db_name"], r["inst"], r["inst_name"], r["rac"], r["release"]) == ("DEMODB", 1, "DEMODB1", "YES", "19.0.0.0.0")
        assert r["begin"].hour == 0 and r["begin_snap"] == 1001 and r["end_snap"] == 1002 and 59 < r["elapsed_min"] < 61
        assert r["cores"] == 12 and r["host"] == "demodb01"
        assert list(r["load"])[:2] == ["DB Time(s)", "DB CPU(s)"] and r["aas"] == r["load"]["DB Time(s)"]
        assert "DB CPU" in r["wclass"] and r["top10"][0]["event"] == "DB CPU" and r["fg"] and r["sql_elapsed"] and r["params"]

    def test_평균_활성_세션은_DB_Time_나누기_경과와_맞는다(self, reports):
        """다른 표 두 곳(스냅샷 정보 · Load Profile)의 값이 서로 맞아야 열을 제대로 읽은 것이다."""
        for name, html in reports[:10]:
            r = read_report(name, html)
            assert r["aas"] == pytest.approx(r["db_time_min"] / r["elapsed_min"], abs=0.06)

    def test_이벤트의_평균_대기는_시간_나누기_횟수와_맞는다(self, reports):
        r = read_report(*reports[20])
        for e in r["fg"][:5]:
            assert e["avg_ms"] == pytest.approx(e["time"] / e["waits"] * 1000, rel=0.05)

    def test_AWR_이_아닌_HTML_은_None(self):
        assert read_report("x.html", "<html><body><table summary='x'><tr><td>1</td></tr></table></body></html>") is None
        assert read_report("x.html", "") is None


class TestSet:
    def test_인스턴스와_시간_자리(self, reports):
        s = AwrSet([read_report(n, h) for n, h in reports])
        assert s.insts == [1, 2] and len(s.slots) == 24 and s.keys() == ["00", "01", "02"]
        inst, hour = next(iter(MISSING))
        assert f"2026-11-10 {hour:02d}:00" not in s.at[inst] and len(s.at[inst]) == 23

    def test_노드끼리_시작_시각이_분_경계에서_갈려도_한_자리(self, reports):
        """RAC 는 인스턴스끼리 스냅샷 번호가 같다 — 2번 노드가 55초 늦게 찍어 분이 달라져도 같은 구간이어야 한다."""
        from datetime import timedelta
        rs = [read_report(n, h) for n, h in reports]
        for r in rs:
            if r["inst"] == 2:
                r["begin"] += timedelta(seconds=55)
        s = AwrSet(rs)
        assert len(s.slots) == 24 and s.aligned == 23 and s.slots[0] == "2026-11-10 00:00"
        assert all(len(c) == 2 for i, c in enumerate(s.cells("00")) if i != 13)
        for r in rs:      # 스냅샷 번호가 없으면 시각으로 돌아간다 — 그때는 갈린다
            r["begin_snap"] = None
        assert len(AwrSet(rs).slots) == 47

    def test_같은_구간이_두_번_오면_한_번만(self, reports):
        v = parse_awr_files(reports + reports[:3])
        assert v["meta"]["reports"] == 47
        notes = _panel(_screen(v, "overview"), "읽으면서 걸러 낸 것")["rows"]
        assert any("두 번" in r[0] and "3장" in r[1] for r in notes)

    def test_다른_DB_의_리포트는_쓰지_않는다(self, reports):
        other = [(f"o{i}.html", h.replace("1234567890", "999").replace(">DEMODB<", ">OTHER<")) for i, (_n2, h) in enumerate(reports[:2])]
        v = parse_awr_files(reports + other)
        assert v["meta"]["db_name"] == "DEMODB" and v["meta"]["reports"] == 47


class TestView:
    def test_화면과_JSON_직렬화(self, view):
        assert [s["id"] for s in view["screens"]] == ["overview", "compare", "load", "wait", "sql", "sqltrack", "os", "exadata"]
        m = view["meta"]
        assert (m["kind"], m["db_name"], m["instances"], m["reports"], m["skipped"]) == ("awrhtml", "DEMODB", ["1", "2"], 47, 0)
        assert m["begin"] == "2026-11-10 00:00" and m["end"] == "2026-11-11 00:00"
        json.dumps(view)

    def test_고르는_값마다_보일_패널이_있다(self, view):
        for s in view["screens"]:
            for p in s["pickers"]:
                for o in p["options"]:
                    assert any(x.get("tags", {}).get(p["key"]) == o["value"] for x in s["panels"]), (s["id"], p["key"], o["value"])

    def test_피크는_낮이고_1번_노드에_쏠려_있다(self, view):
        ov = _screen(view, "overview")
        assert view["meta"]["peak"][11:13] in ("13", "14", "15")
        aas = _panel(ov, "평균 활성 세션 추이")
        s1, s2 = aas["series"]
        assert s1["name"] == "DEMODB1" and max(v for v in s1["data"] if v) > 2 * max(v for v in s2["data"] if v)

    def test_빠진_구간은_0_이_아니라_빈칸(self, view):
        aas = _panel(_screen(view, "overview"), "평균 활성 세션 추이")
        i = aas["labels"].index("2026-11-10 13:00")
        assert aas["series"][1]["data"][i] is None and aas["series"][0]["data"][i] is not None
        row = _panel(_screen(view, "overview"), "인스턴스 · 받은 리포트")["rows"][1]
        assert row[7] == 23 and row[10] == 1 and "13:00" in row[11]

    def test_전체는_인스턴스의_합(self, view):
        w = _screen(view, "wait")
        tot, a, b = (_panel(w, "Wait class — 구간 합계", inst=k)["rows"] for k in ("00", "01", "02"))
        cpu = [next(r[1] for r in rows if r[0] == "DB CPU") for rows in (tot, a, b)]
        assert cpu[0] == pytest.approx(cpu[1] + cpu[2], rel=0.01)

    def test_대기_화면_wait_class_는_색_토큰을_단다(self, view):
        p = _panel(_screen(view, "wait"), "Wait class 별 평균 활성 세션", inst="00")
        assert p["stacked"] and p["wide"] and {s["name"]: s["color"] for s in p["series"]}["DB CPU"] == "wait-cpu"

    def test_Top_SQL_합계의_산술(self, view, reports):
        """건당 = 합계 ÷ 실행. 그리고 합계는 리포트의 값을 그대로 더한 것."""
        rows = _panel(_screen(view, "sql"), "Top SQL — 경과시간 합계", inst="01", metric="elapsed")["rows"]
        top = rows[0]
        assert top[3] == pytest.approx(top[1] / top[2], abs=0.001)
        want = sum(q["value"] for n, h in reports if "_INST_1_" in n for q in read_report(n, h)["sql_elapsed"] if q["sql_id"] == top[0])
        assert top[1] == pytest.approx(want, abs=0.1)

    def test_SQL_추적(self, view):
        """SQL 하나를 구간 전체에서 — 순서는 경과시간 합계, 건당 = 경과 ÷ 실행, 리포트가 없는 자리는 빈칸."""
        t = _screen(view, "sqltrack")
        opts = [o["value"] for o in t["pickers"][0]["options"]]
        top = _panel(_screen(view, "sql"), "Top SQL — 경과시간 합계", inst="00", metric="elapsed")["rows"]
        assert 1 <= len(opts) <= 12 and opts[0] == top[0][0]
        sid = opts[0]
        for row in _panel(t, "구간별 값", sql=sid)["rows"]:
            assert row[4] == pytest.approx(row[2] / row[3], abs=0.0005)
        el = _panel(t, "경과시간", sql=sid)
        i = el["labels"].index("2026-11-10 13:00")
        assert el["series"][1]["data"][i] is None and el["series"][0]["data"][i] is not None
        total = sum(v for x in el["series"] for v in x["data"] if v)
        assert total == pytest.approx(top[0][1], rel=0.001)

    def test_SQL_추적_구간을_넘겨_도는_SQL(self, view, reports):
        """실행 0회인 구간 = 그 안에 끝나지 않은 실행. 구간별 건당은 못 구하고(빈칸), 건당은 구간 전체의 합계 ÷ 실행으로 본다."""
        sid = _screen(view, "sqltrack")["pickers"][0]["options"][0]["value"]
        rs = [read_report(n, h) for n, h in reports]
        zeroed = 0
        for r in rs:
            if r["inst"] == 1 and r["begin"].hour < 3:
                next(q for q in r["sql_elapsed"] if q["sql_id"] == sid)["execs"] = 0
                zeroed += 1
        t = _screen(build_awr_view(rs, [], len(rs)), "sqltrack")
        items = {i["label"]: i for i in next(p for p in t["panels"] if p["type"] == "stats" and p["tags"] == {"sql": sid})["items"]}
        assert zeroed == 3 and "실행 0회인 구간이 3곳" in items["구간별 건당 최소 ~ 최대"]["hint"]
        per = _panel(t, "건당 경과시간", sql=sid)["series"][0]["data"]
        assert per[:3] == [None, None, None] and per[3] is not None
        rows = _panel(t, "구간별 값", sql=sid)["rows"]
        el, ex = sum(r[2] for r in rows), sum(r[3] for r in rows)
        assert float(items["건당(합계 ÷ 실행)"]["value"].rstrip("초").replace(",", "")) == pytest.approx(el / ex, abs=0.001)

    def test_호스트_CPU_요약(self, view):
        rows = _panel(_screen(view, "os"), "호스트 CPU — 인스턴스별")["rows"]
        assert rows[0][0] == "DEMODB1" and rows[0][2] >= 80 and rows[0][4] >= 1 and rows[1][4] == 0


class TestWaitScreen:
    """「대기」 화면의 wait class 는 포그라운드 표(세션이 쓴 시간)로 — 전체 표는 백그라운드 프로세스의 대기까지 들어 쌓은 높이가 평균 활성
    세션을 넘는다(실제 19c 한 벌에서 본 일). 하루치 표본도 전체 표에만 백그라운드 몫을 더해 실제 리포트처럼 두 표가 갈린다."""
    FG = re.compile(r'<h3 class="awr">Foreground Wait Class</h3>\s*<table[^>]*foreground wait class statistics.*?</table>', re.S)
    ALL = re.compile(r'<h3 class="awr">Wait Classes by Total Wait Time</h3>\s*<table[^>]*ordered by total wait time.*?</table>', re.S)

    def _cut(self, reports, cut, pick=lambda n: True):
        out, k = [], 0
        for n, h in reports:
            if pick(n):
                for rx in cut:
                    h, m = rx.subn("", h)
                    assert m == 1
                k += 1
            out.append((n, h))
        return _screen(parse_awr_files(out), "wait"), k

    def test_표_고르기(self):
        fg = {"DB CPU": {"time": 1.0, "pct": 50.0}}
        full = {"DB CPU": {"time": 1.0, "pct": 50.0}, "System I/O": {"time": 3.0, "pct": None}}
        assert wait_classes({"fgwclass": fg, "wclass": full}) == (fg, "fg")
        assert wait_classes({"fgwclass": {}, "wclass": full}) == (full, "full")
        assert wait_classes({"fgwclass": {"Other": {"time": None, "pct": None}}, "wclass": {}}) == ({}, "")

    def test_표본의_두_표는_실제처럼_갈린다(self, reports):
        for r in (read_report(n, h) for n, h in reports):
            dbt = _db_time_s(r)
            assert sum(v["time"] for v in r["fgwclass"].values()) == pytest.approx(dbt, rel=0.01)
            assert sum(v["time"] for v in r["wclass"].values()) > dbt * 1.005
            assert wait_classes(r)[1] == "fg"

    def test_쌓은_높이는_DB_Time_나누기_길이(self, view, reports):
        s = AwrSet([r for r in (read_report(n, h) for n, h in reports) if r])
        for key in s.keys():
            p = _panel(_screen(view, "wait"), "Wait class 별 평균 활성 세션", inst=key)
            assert p["src"] == ["AWR › Foreground Wait Class"] and "포그라운드" in p["note"]
            for i, cell in enumerate(s.cells(key)):
                if cell:
                    want = sum(_db_time_s(r) / _dur(r) for r in cell)
                    # 계열마다 소수 셋째 자리로 반올림해 보낸다 — class 가 열 개 남짓이면 합이 0.005 쯤 흔들린다(새벽의 작은 값에서 1% 를 넘는다)
                    assert sum(x["data"][i] or 0 for x in p["series"]) == pytest.approx(want, rel=0.01, abs=0.006), (key, p["labels"][i])

    def test_백그라운드_포함_열(self, view):
        t = _panel(_screen(view, "wait"), "Wait class — 구간 합계", inst="00")
        assert t["columns"][-1] == "백그라운드 포함(초)" and "AWR › Wait Classes by Total Wait Time" in t["src"]
        rows = {r[0]: r for r in t["rows"]}
        assert rows["System I/O"][4] > rows["System I/O"][1] * 2 and rows["Other"][4] > rows["Other"][1]
        assert rows["DB CPU"][4] == rows["DB CPU"][1] and rows["User I/O"][4] == rows["User I/O"][1]
        assert sum(r[2] for r in t["rows"]) == pytest.approx(100, abs=1), "DB Time 대비 % 를 더하면 100 — 표본은 그렇게 만들었다"

    def test_포그라운드_표가_없으면_전체_표로_쌓고_적는다(self, reports):
        w, k = self._cut(reports, [self.FG], lambda n: "_INST_1_" in n)
        p = _panel(w, "Wait class 별 평균 활성 세션", inst="01")
        assert f"포그라운드 표가 없는 리포트 {k}장은 전체 표" in p["note"] and "AWR › Wait Classes by Total Wait Time" in p["src"]
        assert "포그라운드 표가 없는" not in _panel(w, "Wait class 별 평균 활성 세션", inst="02")["note"]
        assert "백그라운드 포함(초)" not in _panel(w, "Wait class — 구간 합계", inst="01")["columns"], "전체 표로 쌓은 리포트뿐이면 같은 값이라 열을 내지 않는다"
        both = sum(1 for n, _ in reports if "_INST_2_" in n)
        assert f"두 표가 다 있는 리포트 {both}장의 합" in _panel(w, "Wait class — 구간 합계", inst="00")["note"]

    def test_전체_표가_없으면_포그라운드만(self, reports):
        """11g 리포트가 그렇다 — 전체 표의 summary 문구가 달라 읽지 못하고 포그라운드 표만 있다."""
        w, _ = self._cut(reports, [self.ALL])
        t = _panel(w, "Wait class — 구간 합계", inst="00")
        assert t["columns"] == ["Wait class", "시간(초)", "DB Time 대비 %", "한 구간 최대 %"] and t["src"] == ["AWR › Foreground Wait Class"]
        assert _panel(w, "Wait class 별 평균 활성 세션", inst="00")["series"]

    def test_둘_다_없으면_빠지고_적는다(self, reports):
        w, k = self._cut(reports, [self.FG, self.ALL], lambda n: "_INST_2_" in n)
        assert f"wait class 표가 없는 리포트 {k}장은 빠졌다" in _panel(w, "Wait class 별 평균 활성 세션", inst="00")["note"]
        assert not any(p.get("title") == "Wait class 별 평균 활성 세션" and p["tags"].get("inst") == "02" for p in w["panels"])


class TestIntake:
    def test_zip_안의_HTML(self):
        v = parse_awr_zip(build_sample_awr_zip())
        assert v["meta"]["reports"] == 47

    def test_종류를_알아본다(self, reports):
        assert analyze_upload([("a.zip", build_sample_awr_zip())])["meta"]["kind"] == "awrhtml"
        assert analyze_upload([("b.zip", build_sample_zip())])["meta"]["kind"] == "csvzip"
        assert analyze_upload((n, h.encode()) for n, h in reports[:4])["meta"]["reports"] == 4

    def test_못_읽는_파일은_걸러_내고_적는다(self, reports):
        n, h = reports[0]
        v = analyze_upload([(n, h.encode()), ("sar_20261110.log", b"x"), ("memo.html", b"<html>memo</html>")])
        assert v["meta"]["reports"] == 1 and v["meta"]["skipped"] == 2
        notes = {r[0]: r[1] for r in _panel(_screen(v, "overview"), "읽으면서 걸러 낸 것")["rows"]}
        assert "알아보지 못한 파일" in notes["sar_20261110.log"] and "AWR 리포트가 아니" in notes["memo.html"]

    def test_거절(self):
        with pytest.raises(BundleError, match="zip 파일이 아닙니다"):
            analyze_upload([("x.zip", b"not a zip")])
        with pytest.raises(BundleError, match="AWR HTML 리포트를 찾지 못했습니다"):
            analyze_upload([("a.html", b"<html></html>"), ("b.html", b"<html></html>")])
        with pytest.raises(BundleError, match="파일이 없습니다"):
            analyze_upload([])

    def test_외부_프로그램의_CSV_는_아직_읽지_않고_그렇다고_말한다(self, reports):
        with pytest.raises(BundleError, match="CSV 파일 2개.*외부 분석 프로그램"):
            analyze_upload([("load_profile.csv", b"a,b\n1,2\n"), ("top_sql.csv", b"a,b\n1,2\n")])
        n, h = reports[0]
        v = analyze_upload([(n, h.encode()), ("load_profile.csv", b"a,b\n1,2\n")])
        notes = {r[0]: r[1] for r in _panel(_screen(v, "overview"), "읽으면서 걸러 낸 것")["rows"]}
        assert v["meta"]["reports"] == 1 and "외부 분석 프로그램" in notes["load_profile.csv"]

    def test_csv_묶음은_다른_파일과_섞지_않는다(self, reports):
        n, h = reports[0]
        with pytest.raises(BundleError, match="하나만 따로"):
            analyze_upload([(n, h.encode()), ("b.zip", build_sample_zip())])

    def test_리포트_수_상한(self, reports, monkeypatch):
        monkeypatch.setattr("app.perf_awrset.MAX_REPORTS", 3)
        with pytest.raises(BundleError, match="너무 많습니다"):
            parse_awr_files(reports[:5])


class TestSample:
    def test_같은_씨앗이면_같은_묶음(self):
        assert build_sample_reports(7) == build_sample_reports(7)
        assert build_sample_reports(7) != build_sample_reports(8)

    def test_실제_리포트의_모양(self, reports):
        html = reports[0][1]
        assert 'summary="This table displays load profile"' in html and "DB Time(s):" in html
        assert "us</td>" in html and "(mins)" in html      # 단위 붙은 평균 대기 · 경과 시간
