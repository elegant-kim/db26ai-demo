"""⑥ DB성능관리 › 2.진단결과 — 규칙(app/perf_rules.py) 단위 테스트. DB · 서버 없이 돈다.

입력은 합성 표본뿐이다(정기 점검 한 벌 · AWR 47장 · sar.sh · EXAchk · 급한 AWR 분석 8장). 지키는 것:
자료가 없으면 「판정하지 못함」(양호가 아니다) · 그 시스템에 해당하지 않는 규칙은 내지 않는다 · 기준마다 출처와 검증 상태가 있다 ·
급한 분석의 좁히기가 표본의 이야기(전체 읽기로 바뀐 SQL 하나)를 순서대로 찾는다 · 비교 재료가 JSON 을 지나도 같은 결과.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from app.perf_awr_sample import URGENT_PARAM, URGENT_SQL, build_sample_reports, build_urgent_reports
from app.perf_awrset import AwrSet, _per_hour, parse_awr_files, read_report
from app.perf_exachk_sample import RUN, build_sample_exachk_zip
from app.perf_intake import analyze_upload
from app.perf_rules import (
    AREAS,
    CRITERIA,
    NARROW_RULES,
    OLD,
    ORIGIN_GIVEN,
    ORIGINS,
    STEPS,
    UNVERIFIED,
    VERDICT,
    VERIFIED,
    Crit,
    Line,
    _awr_hours,
    _over,
    _Peak,
    narrow,
    run_rules,
)
from app.perf_sar_sample import build_sample_sar_logs
from app.routers.perf import _hc_sample_files


def _upload(items):
    return analyze_upload((n, h.encode() if isinstance(h, str) else h) for n, h in items)


@pytest.fixture(scope="module")
def hc():
    return analyze_upload(_hc_sample_files())


@pytest.fixture(scope="module")
def awr_only():
    return parse_awr_files(build_sample_reports())


@pytest.fixture(scope="module")
def sar_only():
    return analyze_upload(build_sample_sar_logs())


@pytest.fixture(scope="module")
def exachk_only():
    return analyze_upload([(f"{RUN}.zip", build_sample_exachk_zip())])


@pytest.fixture(scope="module")
def urgent():
    return _upload(build_urgent_reports())


def _by_rule(view) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for f in view["findings"]["rules"]:
        out.setdefault(f["rule"], []).append(f)
    return out


def _one(view, rule):
    got = _by_rule(view)[rule]
    assert len(got) == 1, rule
    return got[0]


KMS_ONLY = ("exa_smart_wait",)      # 선이 코드에 없다 — 받은 자료에서만 온 기준이라 참고-KMS 의 판정 기준에 선을 두면 판정한다


class TestCriteria:
    def test_선마다_출처와_검증_상태(self):
        """기준은 데이터다 — 선마다 출처 · 어디서 온 기준 · 검증 상태, 규칙마다 기준 버전 · 필요한 자료. 받은 자료에서 온 기준은 저장소에 두지 않는다."""
        for key, c in CRITERIA.items():
            assert c.basis and c.needs and c.measure, key
            assert c.lines or key in KMS_ONLY, f"{key} — 선이 없는 규칙은 참고-KMS 에만 선이 있는 것뿐이다"
            for ln in c.lines:
                assert ln.level in ("warn", "bad") and ln.source and ln.status in (VERIFIED, OLD, UNVERIFIED), key
                assert ln.status != OLD, f"{key} — 옛 자료 기준은 참고-KMS 에 둔다(5단계)"
                assert ln.origin in ORIGINS and ln.origin != ORIGIN_GIVEN, f"{key} — 받은 자료에서 온 선은 참고-KMS 에(저장소에 두지 않는다)"
                if ln.status == VERIFIED:
                    assert ln.source.startswith(("Oracle", "EXAchk")), f"{key} — 검증됨은 Oracle 문서 · 도구 자신의 판정만"
                    assert ln.origin in ("Oracle 문서", "도구의 판정"), key
            d = c.to_dict()
            assert d["status"] in ((VERIFIED, UNVERIFIED) if c.lines else ("",)) and len(d["lines"]) == len(c.lines)
            assert all(x["origin"] for x in d["lines"]), key

    def test_영역은_정한_순서_안(self):
        for key, c in CRITERIA.items():
            assert c.area in AREAS or (key in NARROW_RULES and c.area == "두 구간"), key

    def test_판정(self):
        c = Crit("t", "DB 부하", "m", "%", (Line("warn", 70, "s", UNVERIFIED), Line("bad", 85, "s", UNVERIFIED)), "b", "n")
        assert [c.judge(v=x) for x in (None, 10, 70, 84.9, 85, 99)] == ["na", "ok", "warn", "warn", "bad", "bad"]
        gt = CRITERIA["log_switch"]          # 20분에 한 번(시간당 3회)까지는 괜찮다 — 3 은 양호, 넘으면 주의
        assert [gt.judge(v=x) for x in (3, 3.01, 12)] == ["ok", "warn", "bad"]
        two = CRITERIA["hard_parse"]         # 값 둘 — 하나라도 넘으면, 하나만 있어도 판정한다
        assert two.judge(rate=1, share=None) == "ok" and two.judge(rate=None, share=20) == "bad" and two.judge(rate=20, share=1) == "warn"

    def test_넘은_시간_세기(self):
        pk = _Peak(90.0, "x", (10.0, 69.9, 70.0, 90.0))
        assert _over(pk, "host_cpu") == "2 / 4"
        assert _over(_Peak(20.0, "x", (10.0, 20.0)), "runq", scale=1 / 24) == "0 / 2"      # CPU 24개 — 0.42 · 0.83 배
        assert _over(_Peak(20.0, "x", (10.0, 20.0)), "runq", scale=1 / 12) == "1 / 2"      # CPU 12개 — 0.83 · 1.67 배


class TestShape:
    @pytest.mark.parametrize("name", ["hc", "awr_only", "sar_only", "exachk_only", "urgent"])
    def test_진단결과의_모양(self, name, request):
        f = request.getfixturevalue(name)["findings"]
        assert f["suggest"] in ("rules", "narrow") and f["note"]
        ids = [x["id"] for x in f["rules"]] + [x["id"] for x in (f["narrow"] or {}).get("items", [])]
        assert len(ids) == len(set(ids)), "채택 · 기각을 브라우저가 id 로 기억한다 — 겹치면 안 된다"
        for x in f["rules"] + (f["narrow"] or {}).get("items", []):
            assert x["verdict"] in VERDICT and x["title"] and x["criterion"]["lines"] and x["needs"]
            if x["verdict"] == "na":
                assert x["why"], x["rule"]
            if x["verdict"] in ("warn", "bad"):
                assert x["advice"], x["rule"]
            else:
                assert not x["advice"], x["rule"]
            if "table" in x:
                assert all(len(r) == len(x["table"]["columns"]) for r in x["table"]["rows"]), x["rule"]
        areas = [AREAS.index(x["area"]) for x in f["rules"]]
        assert areas == sorted(areas)

    def test_csv_묶음에는_진단결과가_없다(self):
        from app.perf_bundle import parse_bundle
        from app.perf_sample import build_sample_zip
        assert "findings" not in parse_bundle(build_sample_zip())


class TestMissingData:
    def test_자료가_없으면_판정하지_못함(self, awr_only, sar_only, exachk_only):
        """양호로 치지 않는다 — 까닭을 적는다."""
        r = _by_rule(awr_only)
        for rule in ("runq", "swap", "mem_real", "cell_cpu", "cell_io", "exachk"):
            assert r[rule][0]["verdict"] == "na", rule
        assert "sar.sh" in r["swap"][0]["why"]
        r = _by_rule(sar_only)
        for rule in ("db_cpu", "aas", "hard_parse", "logons", "wait_mix", "contention", "commit", "top_sql", "log_switch", "sga_pga"):
            assert r[rule][0]["verdict"] == "na", rule
        assert {x["verdict"] for x in exachk_only["findings"]["rules"] if x["rule"] != "exachk"} == {"na"}

    def test_해당하지_않는_규칙은_내지_않는다(self):
        """인스턴스 하나 · Exadata 아님 — RAC 규칙 · 셀 규칙 · Exadata 규칙이 아예 없다(판정하지 못함으로도 내지 않는다)."""
        reports = []
        for name, html in build_sample_reports():
            r = read_report(name, html)
            if r["inst"] == 1:
                reports.append(dict(r, exadata=False, exa=None, rac="NO"))
        got = {x["rule"] for x in run_rules(awr=AwrSet(reports))}
        assert not got & {"inst_skew", "node_skew", "cluster", "cell_cpu", "cell_io", "cell_skew", "exa_passthru", "exa_outlier"}
        assert {"host_cpu", "db_cpu", "aas", "log_switch", "exachk"} <= got


class TestSampleStory:
    """합성 표본의 이야기 — 평일 13~14시 1번 노드 피크 · 새벽 배치 · 02시 셀 하나의 CPU · 리두 로그 4GB · EXAchk 점검 30개."""

    def test_정기_점검_한_벌(self, hc):
        r = _by_rule(hc)
        cpu = _one(hc, "host_cpu")
        assert cpu["verdict"] in ("warn", "bad") and "demodb01" in cpu["title"] and "sar.sh" in dict(cpu["facts"])["근거"]
        assert _one(hc, "node_skew")["verdict"] in ("warn", "bad")
        assert _one(hc, "log_switch")["verdict"] == "warn"            # 낮 피크 · 새벽 배치에 시간당 3회를 넘는다
        assert _one(hc, "exa_outlier")["verdict"] == "warn"           # 02시 셀 하나
        assert _one(hc, "exachk")["verdict"] == "bad"
        assert r["runq"][0]["verdict"] != "na"                        # sar.sh 에 cnt 열이 없어도 AWR 의 CPUs 로
        assert "AWR" in dict(r["runq"][0]["facts"])["CPU 수"]

    def test_AWR_만이면_호스트_CPU_는_AWR_로(self, awr_only):
        cpu = _one(awr_only, "host_cpu")
        assert cpu["verdict"] != "na" and "AWR" in cpu["title"] and cpu["link"]["screen"] == "os"
        assert _one(awr_only, "node_skew")["verdict"] != "na"         # 노드 쏠림도 AWR 의 Host CPU 로

    def test_로그_전환은_리포트에서(self):
        name, html = build_sample_reports()[0]
        r = read_report(name, html)
        assert r["log_switches"] is not None and r["log_switches"] >= 0
        assert _per_hour(r["log_switches"], r) == pytest.approx(r["log_switches"] / (r["elapsed_min"] / 60), abs=0.01)

    def test_EXAchk_고르기(self, hc):
        picks = hc["findings"]["exachk"]
        assert {p["status"] for p in picks} == {"CRITICAL", "FAIL", "WARNING"}
        assert all(p["suggest_pick"] == (p["status"] != "WARNING") for p in picks)
        assert {p["suggest_sev"] for p in picks} == {"상", "중", "하"}
        assert len({p["id"] for p in picks}) == len(picks)


class TestNarrow:
    def test_급한_분석은_좁히기를_먼저(self, urgent, hc):
        assert urgent["findings"]["suggest"] == "narrow" and hc["findings"]["suggest"] == "rules"

    def test_표본의_이야기를_순서대로(self, urgent):
        """부하 → 시간 구성(User I/O) → 대기(전체 읽기 이벤트, 정상 구간에 없었다) → SQL(실행은 그대로 · 건당 증가) → 바뀐 설정."""
        n = urgent["findings"]["narrow"]
        assert n["how"] == "folder" and n["a"] == [0, 1] and n["b"] == [2, 3]
        steps = [x["step"] for x in n["items"]]
        assert steps == sorted(steps) and set(steps) == set(STEPS)
        # 화면은 단계 넷을 다 적는다(찾은 것이 없는 단계는 "없음") — 단계 목록과 항목의 이름표가 같아야 한다
        assert [(x["no"], x["label"]) for x in n["steps"]] == list(STEPS.items())
        assert all(x["step_label"] == STEPS[x["step"]] for x in n["items"])
        first = n["items"][0]
        assert first["rule"] == "n_load" and first["verdict"] == "bad"
        cls = next(x for x in n["items"] if x["rule"] == "n_class")
        assert "User I/O" in cls["title"] and cls["verdict"] == "bad"
        ev = next(x for x in n["items"] if x["rule"] == "n_event")
        assert "cell multiblock physical read" in ev["title"] and "없었다" in ev["title"]
        sql = next(x for x in n["items"] if x["rule"] == "n_sql")
        assert sql["id"] == f"n_sql:{URGENT_SQL}" and "건당" in sql["title"] and "실행계획" in sql["advice"]
        par = next(x for x in n["items"] if x["rule"] == "n_params")
        assert [URGENT_PARAM[0]] == [r[1] for r in par["table"]["rows"]][:1]

    def test_부하가_그대로면_문제로_올리지_않는다(self, awr_only):
        """부하가 가장 높았던 구간과 그 앞 구간 — 전체가 1.2배 아래면 아래 단계는 「주의」 까지만."""
        n = awr_only["findings"]["narrow"]
        assert n["items"][0]["verdict"] == "ok"
        assert all(x["verdict"] != "bad" for x in n["items"])

    def test_한_구간이_비면_판정하지_못함도_1단계에(self, urgent):
        """리포트가 없는 구간을 고르면 n_load 하나가 판정하지 못함 — 그것도 1단계에 놓여 화면의 단계 목록에서 빠지지 않는다."""
        inp = json.loads(json.dumps(urgent["compare_input"]))
        inp["reps"] = [r for r in inp["reps"] if r["s"] != 0]      # 첫 시간 자리의 리포트를 뺀다
        n = narrow(inp, [0, 0], [2, 3])
        assert [(x["rule"], x["verdict"], x["step"]) for x in n["items"]] == [("n_load", "na", 1)]
        assert n["items"][0]["why"] and len(n["steps"]) == len(STEPS)

    def test_재료가_JSON_을_지나도_같다(self, urgent):
        inp = urgent["compare_input"]
        again = json.loads(json.dumps(inp))
        assert narrow(again) == narrow(inp) == urgent["findings"]["narrow"]
        assert narrow(again, [0, 0], [3, 3])["b_label"].startswith(inp["starts"][3])


class TestHours:
    def _set(self, reports, interval):
        slots = sorted(r["slot"] for r in reports)
        return SimpleNamespace(timed=True, interval=interval, slots=slots, labels=slots, at={1: {r["slot"]: r for r in reports}})

    def test_30분_리포트는_1시간으로_모은다(self):
        """초당 값은 시간 가중 평균, 30분이 안 되는 시간(가장자리)은 뺀다."""
        rs = [{"slot": "2026-11-01 10:00", "v": 1.0, "elapsed_min": 30}, {"slot": "2026-11-01 10:30", "v": 3.0, "elapsed_min": 30},
              {"slot": "2026-11-01 11:00", "v": 9.0, "elapsed_min": 20}]
        got = _awr_hours(self._set(rs, 30), 1, lambda r: r["v"])
        assert got == [("2026-11-01 10:00", 2.0)]

    def test_횟수는_시간당으로(self):
        rs = [{"slot": "2026-11-01 10:00", "v": 2, "elapsed_min": 30}, {"slot": "2026-11-01 10:30", "v": 4, "elapsed_min": 30}]
        assert _awr_hours(self._set(rs, 30), 1, lambda r: r["v"], count=True) == [("2026-11-01 10:00", 6.0)]
