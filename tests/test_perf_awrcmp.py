"""⑥ DB성능관리 › 1.분석 — 「두 구간 비교」(app/perf_awrcmp.py) 단위 테스트. DB · 서버 없이 돈다.

입력은 합성 표본 — 하루치 AWR 리포트 47장(build_sample_reports)과 급한 AWR 분석 8장(build_urgent_reports: 정상 구간 · 문제 구간을
폴더 둘로 받은 것). 비교 재료(compare_input)는 브라우저를 거쳐 되돌아오므로 JSON 을 한 번 지난 재료로도 같은 화면이 나와야 한다.
"""
from __future__ import annotations

import io
import json
import re
import zipfile

import pytest

from app.perf_awr_sample import (
    MISSING,
    URGENT_NEW_SQL,
    URGENT_PARAM,
    URGENT_SQL,
    build_sample_reports,
    build_urgent_reports,
)
from app.perf_awrcmp import A_NAME, B_NAME, MAX_INSTS, default_ranges, screen_compare
from app.perf_awrset import _db_time_s, _dur, parse_awr_files, read_report
from app.perf_bundle import BundleError
from app.perf_intake import analyze_upload


def _upload(items):
    return analyze_upload((n, h.encode() if isinstance(h, str) else h) for n, h in items)


@pytest.fixture(scope="module")
def urgent():
    return _upload(build_urgent_reports())


@pytest.fixture(scope="module")
def daily():
    return parse_awr_files(build_sample_reports())


def _cmp(view):
    return next(s for s in view["screens"] if s["id"] == "compare")


def _panel(screen, title, inst="00"):
    return next(p for p in screen["panels"] if p.get("title") == title and p["tags"].get("inst") == inst)


def _row(panel, first):
    return next(r for r in panel["rows"] if r[0] == first)


def _stats(screen, inst="00"):
    p = next(p for p in screen["panels"] if p["type"] == "stats" and p["tags"].get("inst") == inst)
    return {i["label"]: i for i in p["items"]}


def _inp(starts, reps, insts=((1, "DB1"),), interval=60):
    """가짜 재료 — 기본 구간 고르기만 볼 때."""
    inp = {"v": 1, "insts": [list(x) for x in insts], "timed": True, "starts": starts, "ends": starts, "interval": interval,
           "reps": reps, "ev_cls": {}, "sql_info": {}, "psets": [{}], "lp_names": [], "groups": None, "slot_group": None}
    inp["default"] = default_ranges(inp)
    return inp


def _rep(s, aas, i=1, sec=3600.0):
    return {"s": s, "i": i, "sec": sec, "dbt": aas * sec, "cpu": None, "wc": {}, "ev": {}, "lp": {}, "sql": {}, "host": None, "p": 0}


def _hours(n, start="2026-11-01"):
    from datetime import datetime, timedelta
    t0 = datetime.fromisoformat(start)
    return [(t0 + timedelta(hours=k)).strftime("%Y-%m-%d %H:%M") for k in range(n)]


class TestDefaultRanges:
    def test_폴더_둘이면_그_폴더_이름으로(self, urgent):
        """정상구간_1117 · 문제구간_1124 — 이름의 뜻대로. 폴더 이름은 정렬 순서와 상관없다(문제 쪽이 먼저 정렬된다)."""
        c = _cmp(urgent)["compare"]
        assert (c["a"], c["b"], c["default"]["how"]) == ([0, 1], [2, 3], "folder")
        assert "「정상구간_1117」 를 정상 구간" in c["default"]["why"] and "「문제구간_1124」 를 문제 구간" in c["default"]["why"]
        assert urgent["compare_input"]["groups"] == ["문제구간_1124", "정상구간_1117"]

    def test_이름으로_못_가리면_시간이_앞선_쪽이_정상(self):
        items = [(n.replace("정상구간_1117", "case_1117").replace("문제구간_1124", "case_1124"), h) for n, h in build_urgent_reports()]
        d = _cmp(_upload(items))["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([0, 1], [2, 3], "folder") and "이름으로 가리지 못해" in d["why"]

    def test_영문_이름도_가린다(self):
        """incident(문제)가 시간상 앞이어도 이름이 이긴다."""
        items = [(n.replace("정상구간_1117", "incident").replace("문제구간_1124", "baseline"), h) for n, h in build_urgent_reports()]
        d = _cmp(_upload(items))["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([2, 3], [0, 1], "folder")

    def test_노드별_폴더는_구간이_아니다(self):
        """한 시간 자리에 두 폴더의 리포트가 같이 있으면 노드별로 나눈 폴더 — 시간이 떨어진 묶음으로 가른다."""
        items = [(f"node{'1' if '_1_' in n.rsplit('/', 1)[1] else '2'}/{n.rsplit('/', 1)[1]}", h) for n, h in build_urgent_reports()]
        v = _upload(items)
        assert v["compare_input"]["groups"] is None
        d = _cmp(v)["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([0, 1], [2, 3], "runs")

    def test_폴더가_없으면_시간이_떨어진_묶음(self):
        d = _cmp(_upload([(n.rsplit("/", 1)[1], h) for n, h in build_urgent_reports()]))["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([0, 1], [2, 3], "runs") and "묶음 2개" in d["why"]

    def test_이어진_하루치는_부하가_가장_높은_구간과_빠진_구간을_건너뛴_앞_구간(self, daily):
        inp = daily["compare_input"]
        d = inp["default"]
        load = [0.0] * len(inp["starts"])
        for r in inp["reps"]:
            load[r["s"]] += r["dbt"] / r["sec"]
        peak = max(range(len(load)), key=load.__getitem__)
        (inst, hour), = MISSING
        assert d["how"] == "peak" and d["b"] == [peak, peak]
        assert hour == peak - 1 and d["a"] == [peak - 2, peak - 2] and "건너뛰었다" in d["why"]

    def test_지난주_같은_시각이_있으면_그것(self):
        n = 8 * 24
        d = _inp(_hours(n), [_rep(k, 5.0 if k == n - 2 else 1.0) for k in range(n)])["default"]
        assert (d["a"], d["b"], d["how"]) == ([n - 2 - 168, n - 2 - 168], [n - 2, n - 2], "peak") and "지난주" in d["why"]

    def test_없으면_전날_같은_시각(self):
        d = _inp(_hours(48), [_rep(k, 5.0 if k == 40 else 1.0) for k in range(48)])["default"]
        assert (d["a"], d["b"]) == ([16, 16], [40, 40]) and "전날" in d["why"]

    def test_맨_앞이_가장_높으면_뒤의_구간(self):
        d = _inp(_hours(5), [_rep(k, 5.0 if k == 0 else 1.0) for k in range(5)])["default"]
        assert (d["a"], d["b"]) == ([1, 1], [0, 0]) and "뒤의 구간" in d["why"]


class TestNumbers:
    def test_한_리포트면_그_리포트의_DB_Time_나누기_길이(self, daily):
        """구간 하나 · 인스턴스 하나 · 리포트 한 장이면 평균 활성 세션 = 그 리포트의 DB Time ÷ 길이."""
        inp = daily["compare_input"]
        rep = next(r for r in (read_report(n, h) for n, h in build_sample_reports()) if r and r["inst"] == 1 and r["begin"].hour == 3)
        want = _db_time_s(rep) / _dur(rep)
        s = screen_compare(inp, [3, 3], [5, 5])
        assert _row(_panel(s, "시간 구성 — 정상 대 문제", "01"), "DB Time(합계)")[1] == pytest.approx(want, abs=0.001)

    def test_시간_구성의_합은_DB_Time(self, urgent, daily):
        """DB CPU + wait class 마다의 평균 활성 세션을 더하면 DB Time — 표본은 그렇게 만들었다(리포트 하나하나에서도 같다)."""
        for view in (urgent, daily):
            t = _panel(_cmp(view), "시간 구성 — 정상 대 문제")
            total, rest = t["rows"][0], t["rows"][1:]
            assert total[0] == "DB Time(합계)"
            assert sum(r[1] or 0 for r in rest) == pytest.approx(total[1], rel=0.01)
            assert sum(r[2] or 0 for r in rest) == pytest.approx(total[2], rel=0.01)

    def test_시간_구성은_포그라운드_표로_더한다(self):
        """전체 wait class 표(Wait Classes by Total Wait Time)에는 백그라운드 프로세스의 대기가 든다 — 급한 표본은 System I/O · Other 를
        일부러 더했다. 그 표로 더하면 합이 DB Time 을 넘는다. 포그라운드 표(Foreground Wait Class)로 더해야 맞는다 — 실제 19c 리포트에서 본 일."""
        rep = next(r for r in (read_report(n, h) for n, h in build_urgent_reports()) if r)
        dbt = _db_time_s(rep)
        assert sum(v["time"] for v in rep["wclass"].values()) > dbt * 1.03
        assert sum(v["time"] for v in rep["fgwclass"].values()) == pytest.approx(dbt, rel=0.01)
        assert rep["fgwclass"]["DB CPU"]["pct"] is not None, "'%DB time'(띄어쓰기 없음)도 읽는다"

    def test_차이와_배율(self, urgent):
        t = _panel(_cmp(urgent), "시간 구성 — 정상 대 문제")
        for name, a, b, d, ratio, *_ in t["rows"]:
            if a is not None and b is not None:
                assert d == pytest.approx(b - a, abs=0.002), name
                if a >= 0.1:          # 표의 세션은 소수 셋째 자리로 반올림 · 배율은 반올림 전 값으로 — 작은 값은 대조하지 않는다
                    assert ratio == pytest.approx(b / a, rel=0.02), name
        assert all(not (isinstance(r[3], float) and r[3] == 0 and str(r[3]) == "-0.0") for r in t["rows"])

    def test_인스턴스_합은_인스턴스마다의_합(self, urgent):
        s = _cmp(urgent)
        tot = _row(_panel(s, "시간 구성 — 정상 대 문제"), "DB Time(합계)")
        one, two = (_row(_panel(s, "시간 구성 — 정상 대 문제", i), "DB Time(합계)") for i in ("01", "02"))
        assert tot[1] == pytest.approx(one[1] + two[1], abs=0.002) and tot[2] == pytest.approx(one[2] + two[2], abs=0.002)

    def test_구간을_바꾸면_차이의_부호가_바뀐다(self, urgent):
        inp = urgent["compare_input"]
        x, y = screen_compare(inp, [0, 1], [2, 3]), screen_compare(inp, [2, 3], [0, 1])
        dx, dy = (_row(_panel(s, "시간 구성 — 정상 대 문제"), "DB Time(합계)")[3] for s in (x, y))
        assert dx > 4 and dy == pytest.approx(-dx, abs=0.002)


class TestUrgentStory:
    """표본의 이야기 — 주문 조회 SQL 의 실행 횟수는 그대로인데 건당이 길어졌다(인덱스 대신 전체 읽기), 그 사이 파라미터 하나가 바뀌었다."""

    def test_요약(self, urgent):
        st = _stats(_cmp(urgent))
        assert st[A_NAME]["value"] == st[B_NAME]["value"] == "2시간" and "리포트 4장" in st[A_NAME]["hint"]
        assert st["가장 크게 늘어난 시간"]["value"] == "User I/O" and st["가장 크게 늘어난 SQL"]["value"] == URGENT_SQL

    def test_새로_보인_대기_이벤트(self, urgent):
        r = _row(_panel(_cmp(urgent), "대기 이벤트 — 정상 대 문제"), "cell multiblock physical read")
        assert r[2] is None and r[3] > 1 and r[-1] == "정상 구간 목록에 없었다"

    def test_건당이_뛴_SQL과_새로_보인_SQL(self, urgent):
        t = _panel(_cmp(urgent), "Top SQL — 정상 대 문제")
        assert t["rows"][0][0] == URGENT_SQL
        q = _row(t, URGENT_SQL)
        assert 0.8 < q[5] / q[4] < 1.25, "실행 횟수는 그대로"
        assert q[7] / q[6] > 10 and "건당 ×" in q[8] and "CPU 비중" in q[8]
        assert _row(t, URGENT_NEW_SQL[0])[8] == "정상 구간 목록에 없었다"

    def test_바뀐_파라미터(self, urgent):
        rows = _panel(_cmp(urgent), "바뀐 초기화 파라미터")["rows"]
        assert [(r[0], r[2], r[3]) for r in rows] == [(URGENT_PARAM[0], "(기본값)", URGENT_PARAM[1])] * 2
        assert len(_panel(_cmp(urgent), "바뀐 초기화 파라미터", "01")["rows"]) == 1


class TestNotes:
    def _notes(self, screen, inst="00"):
        return {r[0]: r[1] for r in _panel(screen, "견주기 전에 볼 것", inst)["rows"]}

    def test_겹친_구간(self, urgent):
        n = self._notes(screen_compare(urgent["compare_input"], [0, 2], [1, 3]))
        assert "두 구간이 겹친다" in n and "2개" in n["두 구간이 겹친다"]

    def test_빠진_리포트와_인스턴스가_다른_구간(self, daily):
        (inst, hour), = MISSING
        s = screen_compare(daily["compare_input"], [hour, hour], [hour + 1, hour + 1])
        n = self._notes(s)
        assert f"{A_NAME} — 빠진 리포트 1장" in n and "인스턴스가 다르다" in n
        one = _panel(s, "두 구간 비교", f"{inst:02d}")
        assert one["rows"][0][0] == f"{A_NAME}에 리포트가 없다"

    def test_늘_붙는_안내(self, urgent):
        n = self._notes(_cmp(urgent))
        assert "값은 모두 초당" in n and "목록에 든 것만" in n and "두 구간이 겹친다" not in n


class TestWaitClassSource:
    """포그라운드 표가 없는 리포트(지운 것)는 전체 표로, 둘 다 없으면 DB CPU 만 — 어느 쪽이든 「견주기 전에 볼 것」 에 장수를 적는다."""
    FG = re.compile(r'<h3 class="awr">Foreground Wait Class</h3>\s*<table[^>]*foreground wait class statistics.*?</table>', re.S)
    ALL = re.compile(r'<h3 class="awr">Wait Classes by Total Wait Time</h3>\s*<table[^>]*ordered by total wait time.*?</table>', re.S)

    def _view(self, cut):
        items = build_urgent_reports()
        out = []
        for k, (n, h) in enumerate(items):
            if k % 2 == 0:
                for rx in cut:
                    h, m = rx.subn("", h)
                    assert m == 1
            out.append((n, h))
        return _upload(out), len(items[::2])

    def test_포그라운드_표가_없으면_전체_표로_가고_적는다(self):
        view, cut = self._view([self.FG])
        s = _cmp(view)
        n = {r[0]: r[1] for r in _panel(s, "견주기 전에 볼 것")["rows"]}
        assert f"시간 구성 — 전체 wait class 표를 쓴 리포트 {cut}장" in n
        t = _panel(s, "시간 구성 — 정상 대 문제")
        assert "AWR › Wait Classes by Total Wait Time" in t["src"]
        total, rest = t["rows"][0], t["rows"][1:]
        assert sum(r[1] or 0 for r in rest) > total[1] * 1.02, "그 리포트는 백그라운드까지 들어 합이 DB Time 을 넘는다 — 그래서 적는다"

    def test_둘_다_없으면_DB_CPU_만(self):
        view, cut = self._view([self.FG, self.ALL])
        s = _cmp(view)
        n = {r[0]: r[1] for r in _panel(s, "견주기 전에 볼 것")["rows"]}
        assert f"시간 구성 — wait class 표가 없는 리포트 {cut}장" in n and not any(k.startswith("시간 구성 — 전체") for k in n)
        assert _row(_panel(s, "시간 구성 — 정상 대 문제"), "DB CPU")[1] > 0

    def test_표본은_적을_것이_없다(self, urgent, daily):
        for view in (urgent, daily):
            n = {r[0] for r in _panel(_cmp(view), "견주기 전에 볼 것")["rows"]}
            assert not any(k.startswith("시간 구성") for k in n)
            assert "AWR › Wait Classes by Total Wait Time" not in _panel(_cmp(view), "시간 구성 — 정상 대 문제")["src"]


class TestInput:
    def test_JSON_을_지나도_같은_화면(self, urgent, daily):
        """재료는 브라우저에 있다가 되돌아온다 — 튜플 · 정수 키가 JSON 에서 바뀌면 다른 화면이 된다."""
        for view in (urgent, daily):
            inp = view["compare_input"]
            back = json.loads(json.dumps(inp, ensure_ascii=False))
            assert screen_compare(back) == screen_compare(inp) == {k: v for k, v in _cmp(view).items() if k != "part"}

    def test_재료는_숫자만_담는다(self, urgent):
        """SQL 글은 앞부분, 원문 HTML 은 없다 — 화면 정의 전체보다 작다."""
        inp = urgent["compare_input"]
        size = len(json.dumps(inp, ensure_ascii=False))
        assert size < len(json.dumps(urgent, ensure_ascii=False)) and "<table" not in json.dumps(inp)

    @pytest.mark.parametrize("bad", [
        None, {}, {"v": 99}, {"v": 1, "starts": [], "ends": [], "reps": [], "insts": [[1, "A"]], "psets": []},
    ])
    def test_모양이_틀린_재료(self, bad):
        with pytest.raises(BundleError):
            screen_compare(bad)

    def test_손댄_재료(self, urgent):
        inp = json.loads(json.dumps(urgent["compare_input"]))
        for broken in (
            {**inp, "reps": [{**inp["reps"][0], "s": 99}]},
            {**inp, "reps": [{**inp["reps"][0], "sec": 0}]},
            {**inp, "insts": [[k, "X"] for k in range(MAX_INSTS + 1)]},
            {**inp, "insts": [["1", "X"]]},
            {**inp, "starts": inp["starts"][:-1]},
        ):
            with pytest.raises(BundleError):
                screen_compare(broken)

    def test_구간이_자료_밖이면(self, urgent):
        with pytest.raises(BundleError, match="자료 밖"):
            screen_compare(urgent["compare_input"], [0, 9], [1, 1])
        with pytest.raises(BundleError, match="두 숫자"):
            screen_compare(urgent["compare_input"], "x", [1, 1])
        assert screen_compare(urgent["compare_input"], [3, 2], [0, 0])["compare"]["a"] == [2, 3]

    def test_리포트가_한_장이면_비교하지_않는다(self):
        v = parse_awr_files(build_sample_reports()[:1])
        assert "compare_input" not in v and all(s["id"] != "compare" for s in v["screens"])


class TestFolders:
    """폴더는 받는 길마다 다르게 온다 — 파일 이름에 붙은 경로(브라우저의 폴더 넣기) · zip 안의 경로 · zip 안의 zip 이름."""

    @staticmethod
    def _zip(entries):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in entries:
                zf.writestr(zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0)), data)
        return buf.getvalue()

    def test_zip_안의_폴더(self):
        z = self._zip([(f"case/{n}", h) for n, h in build_urgent_reports()])
        d = _cmp(analyze_upload([("case.zip", z)]))["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([0, 1], [2, 3], "folder")

    def test_zip_안의_zip(self):
        by: dict[str, list] = {}
        for n, h in build_urgent_reports():
            folder, base = n.split("/")
            by.setdefault(folder, []).append((base, h))
        z = self._zip([(f"{folder}.zip", self._zip(items)) for folder, items in by.items()])
        d = _cmp(analyze_upload([("all.zip", z)]))["compare"]["default"]
        assert (d["a"], d["b"], d["how"]) == ([0, 1], [2, 3], "folder") and "정상구간_1117.zip" in d["why"]

    def test_정기_점검_한_벌에도_비교가_있다(self):
        """AWR 이 다른 자료와 섞여도 비교 재료는 화면 정의 맨 위에 — 비교 화면은 AWR 쪽 화면이다."""
        from app.perf_sar_sample import build_sample_sar_logs
        v = analyze_upload([*((n, h.encode()) for n, h in build_sample_reports()), *build_sample_sar_logs()])
        assert v["meta"]["kind"] == "hc" and v["compare_input"] and _cmp(v).get("part") == "awr"
