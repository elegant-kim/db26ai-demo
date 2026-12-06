"""⑥ DB성능관리 › 3.보고서 — 보고서 초안(app/perf_report.py) 단위 테스트. DB · 서버 · LLM 없이 돈다.

입력은 합성 표본뿐이다(정기 점검 한 벌 · 급한 AWR 분석 · AWR 47장 · sar.sh · EXAchk). 지키는 것:
절 순서 · 담을 것(채택만 / 정하지 않은 문제 · 주의는 「확인 전」 / 기각은 빼고 / 판정하지 못함은 부록으로) ·
이름 바꾸기(켜면 자료가 적어 둔 이름이 보고서 · 차트 어디에도 남지 않는다, 다른 글자에 붙은 곳은 경고, 더 바꿀 말은 붙어 있어도 바꾼다) ·
SQL 글 · 모듈은 기본으로 뺀다 · 사람이 쓴 글은 가려 쓴다(HTML 에 스크립트가 없다) · 차트는 XML 로 읽히고 빈칸에서 끊긴다 ·
같은 입력이면 같은 보고서(zip 까지) · 앱의 화면 낱말이 보고서에 새지 않는다 · 만들어 둔 표본(캐시)을 고치지 않는다.
"""
from __future__ import annotations

import asyncio
import io
import json
import re
import zipfile
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

import pytest

from app.perf_bundle import BundleError
from app.perf_report import (
    _BUILTIN,
    REPORT_ADVICE,
    TOKEN_HEX,
    Aliaser,
    build_report,
    clean_advice,
    report_zip,
    svg_chart,
)
from app.routers.perf import _read_capped, _sample

DATE = "2026-12-06"
KINDS = ("hc", "urgent", "awr", "sar", "exachk")
# 보고서는 고객에게 가는 글이다 — 앱의 화면 · 엔지니어에게 하는 말이 들어가면 안 된다
UI_WORDS = ("1.분석", "2.진단결과", "3.보고서", "참고-KMS", "SQL 추적", "보고서에 올릴", "항목 고르기", "기각")


def view(kind: str) -> dict:
    return _sample(kind)[1]


def build(kind: str, decisions=None, manual=None, exachk=None, **opt) -> dict:
    return build_report(view(kind), decisions or {}, manual or [], exachk or {}, {"date": DATE, **opt})


def h2s(md: str) -> list[str]:
    return [ln[3:] for ln in md.splitlines() if ln.startswith("## ")]


def heads(md: str) -> list[str]:
    """담긴 진단결과의 머리줄 — **[문제] 제목** · **[주의] 제목** — 확인 전"""
    return [ln for ln in md.splitlines() if re.match(r"^\*\*\[(문제|주의|양호)\] ", ln)]


def names_of(kind: str) -> list[str]:
    return [x for xs in (view(kind)["meta"].get("names") or {}).values() for x in xs if not _BUILTIN.match(x)]


def adopt_all(kind: str) -> dict:
    f = view(kind)["findings"]
    return {x["id"]: "adopt" for x in f["rules"] + ((f.get("narrow") or {}).get("items") or []) if x["verdict"] != "na"}


# ── 틀 ────────────────────────────────────────────────────────────────

def test_정기_점검_결과서의_절_순서():
    rep = build("hc")
    assert rep["type"] == "hc" and rep["title"] == "DB-A 정기 점검 결과서" and rep["date"] == DATE
    assert h2s(rep["md"]) == ["1. 요약", "2. 점검 개요", "3. 시스템 자원 사용 현황", "4. DB 관점 사용 현황", "5. 구성 점검(EXAchk)",
                              "6. 진단결과 정리와 권고", "부록 A. 판정 기준과 출처", "부록 B. 판정하지 못한 것", "부록 C. 받은 자료",
                              "부록 D. 이 보고서에 대하여"]
    toc = rep["md"].split("**목차**")[1].split("\n\n")[1]          # 목차가 절과 같다
    assert [ln[2:] for ln in toc.splitlines()] == h2s(rep["md"])
    assert '<a href="#s1">' in rep["html"] and 'id="s1"' in rep["html"]


def test_급한_분석_보고의_절_순서와_좁히기_단계():
    rep = build("urgent", include="pending")
    assert rep["type"] == "urgent"            # 표본이 좁히기를 권하면 종류도 그쪽으로
    assert h2s(rep["md"]) == ["1. 요약", "2. 분석 구간", "3. 원인 좁히기", "4. 그 밖의 진단결과", "5. 권고 정리",
                              "부록 A. 견주기 전에 볼 것", "부록 B. Load Profile — 크게 달라진 지표", "부록 C. 판정 기준과 출처",
                              "부록 D. 이 보고서에 대하여"]
    md = rep["md"]
    steps = [ln[4:] for ln in md.split("## 3. 원인 좁히기")[1].split("## 4.")[0].splitlines() if ln.startswith("### ")]
    assert steps == ["3.1 부하와 시간 구성", "3.2 대기 이벤트", "3.3 SQL", "3.4 바뀐 설정"]
    # 좁히기 항목은 제 단계 밑에 — 표본의 이야기(전체 읽기로 바뀐 SQL 하나 · 바뀐 파라미터)
    sql_part = md.split("### 3.3 SQL")[1].split("### 3.4 바뀐 설정")[0]
    assert "7k2m9qz1x4c8a" in sql_part and "optimizer_index_cost_adj" in md.split("### 3.4 바뀐 설정")[1]


def test_정기_점검_표본으로도_급한_분석_보고를_고를_수_있다():
    """정기 점검 한 벌에도 AWR 의 두 구간(피크 대 지난주)이 있다 — 고르면 좁히기가 실린다"""
    rep = build("hc", include="pending", type="urgent")
    assert rep["type"] == "urgent" and "### 3.1 부하와 시간 구성" in rep["md"]
    assert build("sar", type="urgent")["type"] == "hc"          # AWR 이 없으면 견줄 구간이 없다 — 결과서로


def test_csv_zip_으로는_만들지_않는다():
    with pytest.raises(BundleError, match="csv.zip"):
        build("csv")
    with pytest.raises(BundleError):
        build_report({"meta": {}}, {}, [], {}, {})


def test_자료_기간은_자료_전체():
    """화면 정의의 begin · end 는 AWR 의 것 — sar.sh 사흘이 같이 들어오면 보고서의 기간은 그 사흘까지"""
    md = build("hc")["md"]
    assert "자료 기간 2026-11-08 00:00 ~ 2026-11-11 00:00" in md
    assert "(2026-11-08 00:00 ~ 2026-11-10 23:59)" in md           # 받은 자료 — sar.sh 이름표에는 기간이 없어 붙인다
    ex = build("exachk")["md"]
    assert "자료 시점 2026-11-11 09:30" in ex and "~ 2026-11-11 09:30" not in ex
    awr = build("awr")["md"]
    assert "자료 기간 2026-11-10 00:00 ~ 2026-11-11 00:00" in awr


# ── 담을 것 ────────────────────────────────────────────────────────────

def test_채택한_것만_담는다가_기본():
    rep = build("hc")
    assert heads(rep["md"]) == [] and rep["counts"]["findings"] == 0 and "담은 진단결과가 없다" in rep["md"]
    rep = build("hc", decisions={"host_cpu": "adopt", "runq": "adopt"})
    hs = heads(rep["md"])
    assert rep["counts"]["findings"] == 2 and rep["counts"]["pending"] == 0
    assert any(h.startswith("**[문제] DB 서버 CPU") for h in hs) and not any("확인 전" in h for h in hs)


def test_정하지_않은_문제_주의는_확인_전으로_기각은_빼고():
    f = view("hc")["findings"]["rules"]
    flagged = [x["id"] for x in f if x["verdict"] in ("bad", "warn")]
    rep = build("hc", include="pending")
    assert rep["counts"]["findings"] == rep["counts"]["pending"] == len(flagged)
    assert all(h.endswith("— 확인 전") for h in heads(rep["md"].split("## 6.")[1].split("## 부록")[0]))
    rep = build("hc", decisions={flagged[0]: "reject", flagged[1]: "adopt"}, include="pending")
    assert rep["counts"]["findings"] == len(flagged) - 1 and rep["counts"]["pending"] == len(flagged) - 2
    assert build("hc", decisions={"runq": "adopt"}, include="pending")["counts"]["findings"] == len(flagged) + 1     # 양호도 채택하면 담는다


def test_판정하지_못한_규칙은_부록으로():
    rep = build("awr", decisions={"runq": "adopt"})          # 판정하지 못함은 채택해도 본문에 들지 않는다
    na = [x for x in view("awr")["findings"]["rules"] if x["verdict"] == "na"]
    assert rep["counts"]["na"] == len(na) > 0 and rep["counts"]["findings"] == 0
    appendix = rep["md"].split("## 부록 B. 판정하지 못한 것")[1].split("## 부록 C")[0]
    assert all(x["name"] in appendix for x in na)
    assert "모든 규칙이 판정했다" in build("hc")["md"]
    # 급한 분석 보고에는 그 부록이 없다 — 화면이 「판정하지 못한 규칙 n개(부록)」 라 적지 않게 건수도 0
    urgent = build("urgent", include="pending")
    assert "판정하지 못한 것" not in urgent["md"] and urgent["counts"]["na"] == 0


def test_직접_추가한_진단결과():
    man = [{"id": "manual:1", "title": "백업 보관 기간이 짧다", "verdict": "warn", "area": "구성", "body": "7일", "advice": "30일로 늘린다."}]
    rep = build("hc", decisions={"manual:1": "adopt"}, manual=man)
    assert rep["counts"]["findings"] == 1 and "**[주의] 백업 보관 기간이 짧다**" in rep["md"] and "> 권고 — 30일로 늘린다." in rep["md"]
    assert "엔지니어가 직접 더한 1건 포함" in rep["md"]
    assert build("hc", manual=man)["counts"]["findings"] == 0          # 채택을 풀면 빠진다


def test_EXAchk_항목은_제안대로_고르고_사람이_바꾼다():
    picks = view("hc")["findings"]["exachk"]
    suggested = [p for p in picks if p["suggest_pick"]]
    rep = build("hc")
    assert rep["counts"]["exachk"] == len(suggested) > 0
    first, other = suggested[0], next(p for p in picks if not p["suggest_pick"])
    rep = build("hc", exachk={first["id"]: {"pick": False}, other["id"]: {"pick": True, "sev": "상", "online": "가능"}})
    assert rep["counts"]["exachk"] == len(suggested)
    sec = rep["md"].split("## 5. 구성 점검(EXAchk)")[1].split("## 6.")[0]
    assert other["name"] in sec and first["name"] not in sec
    order = [ln for ln in sec.splitlines() if re.match(r"^\*\*\d+\. \[", ln)]
    assert other["name"] in order[0]          # 중요도 「상」 이 맨 앞


def test_권고는_고객에게_하는_말만():
    """앱 화면을 가리키는 말 · 엔지니어에게만 하는 말을 걷어도 권고가 비지 않는다(덮어쓰는 규칙은 따로 둔 글)"""
    seen = 0
    for k in KINDS:
        for f in view(k)["findings"]["rules"] + ((view(k)["findings"].get("narrow") or {}).get("items") or []):
            if f.get("advice") and f["rule"] not in REPORT_ADVICE:
                a = clean_advice(f["advice"])
                assert a, f["id"]
                assert not any(w in a for w in UI_WORDS) and "「" not in a, (f["id"], a)
                seen += 1
    assert seen > 20


# ── 이름 바꾸기 ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("kind", KINDS)
def test_별칭을_켜면_자료의_이름이_남지_않는다(kind):
    rep = build(kind, decisions=adopt_all(kind), include="pending", sql_text=True)
    text = (rep["md"] + rep["html"] + "".join(c["svg"] for c in rep["charts"])).lower()
    left = [n for n in names_of(kind) if n.lower() in text]
    assert left == [] and rep["leftover"] == []
    used = [r for r in rep["names"] if r["count"]]
    assert used and all(r["alias"] for r in used)


def test_별칭을_끄면_실제_이름_그대로():
    rep = build("hc", decisions=adopt_all("hc"), alias=False)
    assert "DEMODB" in rep["md"] and "DB-A" not in rep["md"] and rep["leftover"] == []
    assert next(r for r in rep["names"] if r["name"] == "DEMODB")["count"] > 0          # 꺼져 있어도 센다


def test_별칭은_사람이_고칠_수_있다():
    rep = build("hc", aliases={"DEMODB": "고객DB", "demodb01": "서버가"})
    assert rep["title"] == "고객DB 정기 점검 결과서" and "서버가" in rep["md"] and "DB-A" not in rep["md"]
    row = next(r for r in rep["names"] if r["name"] == "DEMODB")
    assert (row["alias"], row["default"]) == ("고객DB", "DB-A")


def test_다른_글자에_붙은_이름은_경고하고_더_바꿀_말은_붙어_있어도_바꾼다():
    man = [{"id": "manual:1", "title": "XDEMODB 표가 크다", "verdict": "warn", "area": "구성"}]
    rep = build("hc", decisions={"manual:1": "adopt"}, manual=man)
    left = rep["leftover"]
    assert [x["name"] for x in left] == ["DEMODB"] and left[0]["count"] >= 1 and "XDEMODB" in left[0]["where"][0]
    rep = build("hc", decisions={"manual:1": "adopt"}, manual=man, extra=[["DEMODB", ""]])
    assert rep["leftover"] == [] and "XDB-A 표가 크다" in rep["md"]
    rep = build("hc", decisions={"n_sql:7k2m9qz1x4c8a": "adopt"}, type="urgent", sql_text=True, extra=[["pkg_close", "업무1"], ["order", ""]])
    assert "pkg_close" not in rep["md"] and "업무1" in rep["md"]
    assert "order_id" not in rep["md"] and "***_id" in rep["md"]           # 사람이 더한 말은 붙어 있어도(order_id)


def test_Oracle_이_붙인_이름은_바꾸지_않는다():
    al = Aliaser({"instance": ["DEMODB1", "+ASM1", "+APX2"], "db": ["-MGMTDB", "DEMODB"]})
    assert {r["name"] for r in al.rows} == {"DEMODB", "DEMODB1"}
    assert al.sub("+ASM1 위의 DEMODB1") == "+ASM1 위의 인스턴스1"


def test_도메인이_붙은_이름은_짧은_이름과_같은_별칭():
    al = Aliaser({"host": ["dbhost01.example.com"], "ilom": ["dbhost01-ilom"]})
    out = al.sub("dbhost01.example.com 와 dbhost01 · dbhost01-ilom")
    assert out.startswith("DB서버1 와 DB서버1 · ") and "dbhost01" not in out


def test_도메인만_따로_나와도_가리고_IP_꼴은_쪼개지_않는다():
    """서버 이름에 붙어 온 도메인은 그것만 나와도(검색 도메인 · 메일 주소) 고객을 드러낸다. IP 꼴의 이름을 점으로 쪼개면 '10' 같은 짧은
    숫자가 이름이 되어 본문의 숫자가 바뀐다."""
    al = Aliaser({"host": ["db01.example.co.kr", "10.1.2.3"], "cell": ["cel01.example.co.kr"]})
    out = al.sub("db01.example.co.kr · cel01 · search example.co.kr · ops@example.co.kr · 10.1.2.3 · 점검 10개 · 19.1.2.3")
    assert out == "DB서버1 · 셀1 · search 도메인1 · ops@도메인1 · DB서버2 · 점검 10개 · 19.1.2.3"
    assert [r["kind_label"] for r in al.rows if r["kind"] == "domain"] == ["도메인"]
    assert Aliaser({"host": ["db01.localdomain"]}).sub("localdomain") == "localdomain"      # 점 하나짜리는 낱말과 헷갈린다 — 두지 않는다


def test_별칭을_켜면_폴더_이름도_뺀다():
    """급한 분석 표본은 폴더 이름(정상구간_1117 …)으로 구간을 갈랐다 — 폴더 이름에는 고객 · 업무 이름이 들기 쉽다"""
    on = build("urgent")["md"]
    off = build("urgent", alias=False)["md"]
    assert "정상구간_1117" not in on and "폴더 둘로 나눠 넣은 구간" in on
    assert "정상구간_1117" in off


# ── SQL 글 ────────────────────────────────────────────────────────────

def test_SQL_글과_모듈은_기본으로_뺀다():
    dec = {"n_sql:7k2m9qz1x4c8a": "adopt", "top_sql:7k2m9qz1x4c8a": "adopt"}
    off = build("urgent", decisions=dec)
    on = build("urgent", decisions=dec, sql_text=True)
    for col in ("SQL(앞부분)", "| 모듈 |"):
        assert col not in off["md"] and col in on["md"]
    assert "SELECT /*" not in off["md"] and "SELECT /*" in on["md"]
    assert "(JDBC Thin Client)" not in off["md"]               # 진단결과 제목 끝의 「(모듈)」 도
    assert "SQL 글 · 모듈**: 넣지 않았다" in off["md"] and "SQL 글 · 모듈**: 넣었다" in on["md"]


# ── 글자 가리기 ─────────────────────────────────────────────────────────

def test_사람이_쓴_글은_가려_쓴다():
    bad = '<script>alert(1)</script><img src=x onerror=alert(2)>'
    man = [{"id": "manual:1", "title": bad, "verdict": "bad", "area": "구성", "body": bad, "advice": bad}]
    rep = build("hc", decisions={"manual:1": "adopt"}, manual=man, memo=bad, title=bad)
    h = rep["html"]
    assert "<script" not in h.lower() and "<img" not in h.lower()
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in h
    assert "<script" not in rep["md"] and "&lt;script&gt;" in rep["md"]


def test_HTML_에는_스크립트가_없다():
    for k in KINDS:
        h = build(k, decisions=adopt_all(k), include="pending")["html"].lower()
        assert "<script" not in h and "javascript:" not in h and " onload=" not in h and " onclick=" not in h


# ── 차트 ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("kind", KINDS)
def test_차트는_XML_로_읽힌다(kind):
    rep = build(kind)
    assert rep["counts"]["charts"] == len(rep["charts"]) > 0
    for c in rep["charts"]:
        root = ET.fromstring(c["svg"])
        assert root.tag.endswith("svg") and c["file"].startswith("charts/") and c["file"].endswith(".svg")
        assert 'src="data:image/svg' not in c["svg"]
    assert [c["file"] for c in rep["charts"]] == sorted(c["file"] for c in rep["charts"])          # 나오는 순서대로 번호
    assert all(f"]({c['file']})" in rep["md"] for c in rep["charts"])


def _spec(series, labels=None, **kw):
    labels = labels or [f"2026-11-10 {h:02d}:00" for h in range(len(series[0]["data"]))]
    return {"t": "chart", "key": "t.x", "title": "시험", "labels": labels, "series": series, "unit": kw.get("unit", ""),
            "stacked": kw.get("stacked", False), "bar": kw.get("bar", False), "caption": ""}


def _lines(svg: str) -> list[ET.Element]:
    return [e for e in ET.fromstring(svg).iter() if e.tag.endswith("polyline")]


def test_빈칸에서_선이_끊긴다():
    svg = svg_chart(_spec([{"name": "a", "data": [1, 2, None, 3, 4]}]))
    assert [len(e.get("points").split()) for e in _lines(svg)] == [2, 2]           # 빈칸 앞 · 뒤 두 토막(0 으로 잇지 않는다)
    lone = svg_chart(_spec([{"name": "a", "data": [1, None, 3, None, 5]}]))
    assert _lines(lone) == [] and lone.count("<circle") == 3           # 홀로 있는 값은 점으로
    assert svg_chart(_spec([{"name": "a", "data": [None, None]}])) == ""


def test_계열이_많으면_나머지로_접고_같은_이름은_같은_색():
    many = [{"name": f"s{i}", "data": [i, i + 1, i + 2]} for i in range(9)]
    svg = svg_chart(_spec(many))          # 선은 큰 5개 + 나머지의 평균
    titles = [e.text for e in ET.fromstring(svg).iter() if e.tag.endswith("title")]
    assert titles == ["시험", "s4", "s5", "s6", "s7", "s8", "나머지 4개 평균"]          # 맨 앞은 차트 제목
    stacked = svg_chart(_spec(many, stacked=True))
    assert "나머지 4개</title>" in stacked
    pal: dict = {}
    a = svg_chart(_spec([{"name": "DB서버1", "data": [1, 2]}, {"name": "DB서버2", "data": [2, 3]}]), pal)
    b = svg_chart(_spec([{"name": "DB서버2", "data": [1, 2]}]), pal)
    c2 = pal["DB서버2"]
    assert c2 in a and c2 in b


def test_대기_클래스_색은_화면_토큰과_같다():
    """보고서는 앱 밖에서 읽히니 색을 글자로 박는다 — 화면(tokens.css 의 밝은 테마)과 어긋나면 같은 대기가 다른 색이 된다"""
    css = (Path(__file__).resolve().parents[1] / "web/src/styles/tokens.css").read_text(encoding="utf-8")
    light = css.split("}", 1)[0]
    tokens = dict(re.findall(r"--(wait-[a-z-]+):\s*(#[0-9a-fA-F]{6})", light))
    mine = {k: v for k, v in TOKEN_HEX.items() if k.startswith("wait-")}
    assert mine and {k: v.lower() for k, v in mine.items()} == {k: tokens[k].lower() for k in mine}


# ── 같은 입력 → 같은 보고서 ───────────────────────────────────────────────

def test_같은_입력이면_같은_보고서_같은_zip():
    a = build("hc", decisions=adopt_all("hc"), include="pending")
    b = build("hc", decisions=adopt_all("hc"), include="pending")
    assert a["md"] == b["md"] and a["html"] == b["html"]
    za, zb = report_zip(a), report_zip(b)
    assert za == zb
    with zipfile.ZipFile(io.BytesIO(za)) as z:
        infos = z.infolist()
        assert [i.filename for i in infos] == ["보고서.md", "보고서.html"] + [c["file"] for c in a["charts"]]
        assert {i.date_time for i in infos} == {(2026, 12, 6, 0, 0, 0)}
        assert z.read("보고서.md").decode() == a["md"]


def test_만들어_둔_표본을_고치지_않는다():
    before = {k: json.dumps(view(k), ensure_ascii=False, sort_keys=True) for k in KINDS}
    for k in KINDS:
        build(k, decisions=adopt_all(k), include="pending", aliases={"DEMODB": "X"}, extra=[["DEMO", "Y"]], sql_text=True)
    assert {k: json.dumps(view(k), ensure_ascii=False, sort_keys=True) for k in KINDS} == before


@pytest.mark.parametrize("kind", KINDS)
def test_앱의_화면_낱말이_보고서에_새지_않는다(kind):
    for opt in ({}, {"include": "pending", "sql_text": True}):
        md = build(kind, decisions=adopt_all(kind), **opt)["md"]
        assert [w for w in UI_WORDS if w in md] == []


def test_LLM_을_거치지_않았다고_적는다():
    md = build("hc")["md"]
    about = md.split("## 부록 D. 이 보고서에 대하여")[1]
    assert "LLM 으로 만들지 않았다" in about and "이름 바꾸기**: 켜짐" in about


# ── 이상한 입력 ─────────────────────────────────────────────────────────

def test_손댄_옵션은_조용히_기본값으로():
    rep = build_report(view("hc"), {"host_cpu": "maybe", 3: "adopt"}, [{"title": ""}, "x", None], {"x": "y"},
                       {"type": "nope", "include": 1, "alias": "yes", "aliases": "x", "extra": [["", "a"], "bad", [None]], "date": DATE})
    assert rep["type"] == "hc" and rep["counts"]["findings"] == 0


def test_본문_한도를_넘으면_읽다가_멈춘다():
    async def stream(parts):
        for p in parts:
            yield p

    async def go(headers, parts, limit):
        return await _read_capped(SimpleNamespace(headers=headers, stream=lambda: stream(parts)), limit)

    assert asyncio.run(go({"content-length": "99"}, [b"x"], 10)) is None            # 길이 머리줄로 바로
    assert asyncio.run(go({}, [b"x" * 6, b"x" * 6], 10)) is None                   # chunked — 읽다가
    assert asyncio.run(go({}, [b"ab", b"cd"], 10)) == b"abcd"
