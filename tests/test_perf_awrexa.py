"""⑥ DB성능관리 › 1.분석 — AWR 리포트의 Exadata 숫자 읽기 단위 테스트. DB · 서버 없이 돈다.

입력은 app/perf_awr_sample.py 의 합성 표본(지어낸 숫자 — 표의 summary · 두세 줄 머리줄 · 빈 칸 <td/> · colspan · rowspan ·
Smart I/O 표의 두 칸 모자란 머리줄은 실제 리포트의 모양)과 손으로 만든 작은 표.
"""
from __future__ import annotations

import copy
import json
import re

import pytest

from app.perf_awr_sample import CELLS, HOT_CELL, HOT_HOUR, NO_SCAN, build_sample_reports
from app.perf_awrexa import (
    _CELL_TABLES,
    _SQL_NEEDLE,
    _STATS_NEEDLE,
    _cells,
    _fmt_pct,
    _grid,
    _read_smart,
    _rows,
    _text,
    exa_db_signal,
)
from app.perf_awrset import (
    _TABLE_END_RE,
    _TABLE_RE,
    _ms,
    _n,
    _Rows,
    build_awr_view,
    parse_awr_files,
    read_report,
)

SNAP0 = 1001          # 표본의 0시 리포트의 시작 스냅샷 번호


@pytest.fixture(scope="module")
def reports():
    return build_sample_reports()


@pytest.fixture(scope="module")
def parsed(reports):
    return [read_report(n, h) for n, h in reports]


@pytest.fixture(scope="module")
def view(reports):
    return parse_awr_files(reports)


def _exa(view):
    return next(s for s in view["screens"] if s["id"] == "exadata")


def _panel(screen, title):
    return next(p for p in screen["panels"] if p.get("title") == title)


def _views(screen):
    return [o["value"] for p in screen["pickers"] for o in p["options"]]


def _text_blocks(screen):
    return {b["label"]: b["body"] for p in screen["panels"] if p["type"] == "text" for b in p["blocks"]}


def _stats(screen):
    return {i["label"]: i for p in screen["panels"] if p["type"] == "stats" for i in p["items"]}


def _tables(html):
    """리포트 한 장의 Exadata 관련 표 — (summary 소문자, 표 조각)."""
    for m in _TABLE_RE.finditer(html):
        s = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        if _STATS_NEEDLE in s or _SQL_NEEDLE in s or any((s == n[1:] if n.startswith("=") else n in s) for _k, n in _CELL_TABLES):
            end = _TABLE_END_RE.search(html, m.end())
            yield s, html[m.start(): end.start()]


def _frag(html, needle):
    return next(f for s, f in _tables(html) if needle in s)


def _at(parsed, inst, h):
    return next(r for r in parsed if r["inst"] == inst and r["begin_snap"] == SNAP0 + h)


def _html(reports, inst, h):
    return next(x for n, x in reports if f"_INST_{inst}_{SNAP0 + h}-" in n)


class TestTables:
    def test_빈_칸_td_슬래시가_다음_칸을_삼키지_않는다(self):
        """실제 리포트는 빈 칸을 <td/> 로 쓴다. 닫는 태그를 찾아 칸을 자르면 그 빈 칸이 다음 칸의 글자를 삼켜
        머리줄이 값 줄로 읽히고 값 줄은 칸이 모자랐다 — 줄 수는 그대로라 줄 수 검사로는 안 보인다."""
        frag = ('<table summary="x"><tr><td/><th class="exa" colspan="2">IOPs</th></tr>'
                '<tr><th class="exa">Disk Type</th><th class="exa">Total</th><th class="exa">per Cell</th></tr>'
                '<tr class="exa"><td align="right">F/2.9T</td><td align="right"/><td align="right">12.00</td></tr></table>')
        (b,) = _grid(frag)
        assert b.head == [["", "IOPs", "IOPs"], ["Disk Type", "Total", "per Cell"]]
        assert b.rows == [["F/2.9T", "", "12.00"]]
        assert b.get(b.rows[0], "IOPs", "per Cell") == "12.00" and b.get(b.rows[0], "IOPs", "Total") == ""

    def test_줄_칸_자르기는_HTMLParser_와_칸마다_같다(self, reports):
        """정규식으로 자른 줄 · 칸이 HTMLParser(_Rows)와 칸 하나하나 같다 — 실제 리포트 114장에서도 529,348칸이 같았다."""
        n = 0
        for inst, h in ((1, HOT_HOUR), (2, 6)):
            for _s, frag in _tables(_html(reports, inst, h)):
                p = _Rows()
                p.feed(frag)
                mine = [r for r in ([_text(c[2]) for c in _cells(tr)] for tr in _rows(frag)) if r]
                assert mine == p.rows, _s
                n += 1
        assert n >= 2 * 20

    def test_rowspan_colspan_을_펼쳐_열을_찾는다(self, reports):
        """셀 서버 I/O 표 — 머리줄 세 줄(묶음 · Total 은 rowspan 2 · 값 칸도 colspan 2). Total = 셀 수 × 셀당 네 가지의 합."""
        (b,) = _grid(_frag(_html(reports, 1, 9), "summary of cell server io"))
        assert len(b.paths) == 37
        kinds = ("Small Reads", "Small Writes", "Large Reads", "Large Writes")
        for r in b.rows:
            total = _n(b.get(r, "IOPs", "Total"))
            parts = [_n(b.get(r, "IOPs", "per Cell", k)) for k in kinds]
            assert total == pytest.approx(3 * sum(parts), rel=1e-3) and _n(b.get(r, "IOPs", "per Cell", "Average")) == pytest.approx(total / 3, rel=1e-3)
            lat = [_ms(b.get(r, "Latency", k)) for k in kinds]
            assert min(lat) <= _ms(b.get(r, "Latency", "Average")) <= max(lat)
            assert 0 <= _n(b.get(r, "%Disk Utilization")) < 100

    def test_Smart_IO_표는_머리줄이_두_칸_모자라도_묶음_자리로_읽는다(self, reports):
        """아랫 머리줄에 Hard Disk 묶음의 이름 두 칸이 없어 그 뒤 이름이 두 칸씩 밀린다 — '% Passthru' 로 찾으면 Passthru MB 가 나온다."""
        (b,) = _grid(_frag(_html(reports, 1, HOT_HOUR), "smart i/o statistics"))
        sm = _read_smart(b)
        assert list(sm) == ["Total (3)", *CELLS]
        tot = sm["Total (3)"]
        assert _n(b.get(b.rows[0], "% Passthru")) == tot["pass_mb"] != tot["pass_pct"]
        for v in sm.values():
            assert v["fc_pct"] == pytest.approx(v["fc_mb"] / v["mb"] * 100, abs=0.02)
            assert v["pass_pct"] == pytest.approx(v["pass_mb"] / v["mb"] * 100, abs=0.02)
            assert v["off_mb"] == pytest.approx(v["mb"] - v["pass_mb"], abs=0.02)        # 실제 리포트에서 본 관계
        assert sm[HOT_CELL]["pass_pct"] > 2 * sm["democel01"]["pass_pct"]

    def test_Smart_IO_의_퍼센트가_MB_로_다시_계산한_값과_다르면_읽지_않는다(self, reports):
        (b,) = _grid(_frag(_html(reports, 1, 9), "smart i/o statistics"))
        assert _read_smart(b) is not None
        b.rows[0][9] = "1.00"            # Total 줄의 Flash Cache % — 열을 잘못 짚은 것과 같다
        assert _read_smart(b) is None

    def test_같은_summary_의_표가_여럿인_것(self, parsed):
        """단일 블록 읽기 — 대기 분포 표와 Database IOs 표가 같은 summary, 한 표 안에 머리줄이 여러 번(덩어리마다). 값 줄이 없는 덩어리(PMEM)도 있다."""
        c = _at(parsed, 1, 9)["exa"]["cell"]
        assert c["dbios"]["physical read total io requests"] > 0 and c["dbios"]["cell ram cache read hits"] is None
        assert list(c["smalldist"]) == ["Flash", "Disk", "Memory Cache", "PMEM Cache"]
        assert list(c["smalllat"]) == ["Flash", "Disk"] and c["smalllat"]["Flash"] < c["smalllat"]["Disk"]

    def test_셀_I_O_까닭은_Total_줄에서만(self, parsed):
        """셀 이름은 그 셀의 첫 줄에만 있다 — 뒤 줄은 빈 칸. 셀마다의 줄로 덮어쓰면 값이 1/3 이 된다.
        버퍼 캐시 읽기(초당 요청) = 셀이 받은 작은 읽기(Flash + 디스크)."""
        c = _at(parsed, 1, 9)["exa"]["cell"]
        assert len(c["reasons"]) == 6
        small = sum(v[1] for v in c["smalldist"].values() if v[1])
        assert c["reasons"]["buffer cache reads"][0] == pytest.approx(small, rel=1e-3)


class TestReport:
    def test_DB_쪽_통계(self, parsed, reports):
        st = _at(parsed, 1, HOT_HOUR)["exa"]["stats"]
        html = _html(reports, 1, HOT_HOUR)
        total = _n(re.search(r">physical read total bytes</td><td class=\"awrn?c\">([\d,]+)</td>", html).group(1))
        assert st["read_bytes"][0] == total                 # 'physical read total bytes optimized' 줄에 덮이지 않는다
        assert st["pt_cellsrv"][0] == 38                    # 세션 수 — 구간의 값
        assert st["reverse"][0] > 0                         # 'sent directly to DB node to balance CPU usage' — 이름 앞부분으로
        assert {"eligible", "returned", "passthru", "si_saved", "uncompressed", "flash_hits", "hcc_c", "hcc_d"} <= set(st)

    def test_셀_쪽_표는_인스턴스_리포트끼리_같다(self, parsed):
        by_snap: dict = {}
        for r in parsed:
            by_snap.setdefault(r["begin_snap"], []).append(r["exa"]["cell"])
        pairs = [v for v in by_snap.values() if len(v) == 2]
        assert len(pairs) == 23 and all(a == b for a, b in pairs)

    def test_오프로드_대상_SQL(self, parsed):
        batch = [q["sql_id"] for q in _at(parsed, 1, HOT_HOUR)["exa"]["sql"]]
        day = [q["sql_id"] for q in _at(parsed, 1, 13)["exa"]["sql"]]
        assert batch == ["5h3x0j8w6m1dq", "9c1t6v4p2r0ks"] and day == ["1b7g4s9e2u6zn", "8d5a2k7c3v9fy"]

    def test_Exadata_신호(self):
        """interconnect 바이트만으로는 Exadata 라 하지 않는다 — Exadata 가 아닌 DB 에서도 쌓일 수 있다."""
        assert not exa_db_signal({"exa": {"stats": {"interconnect": (5.0, 1.0), "read_bytes": (5.0, 1.0)}}})
        assert exa_db_signal({"exa": {"stats": {"eligible": (5.0, 1.0)}}}) and exa_db_signal({"exa": {"stats": {"flash_hits": (3, 0.1)}}})
        assert not exa_db_signal({"exa": None}) and not exa_db_signal({})


class TestScreen:
    def test_보기와_JSON(self, view):
        x = _exa(view)
        assert [s["id"] for s in view["screens"]][-1] == "exadata"
        assert _views(x) == ["smart", "reads", "cellio", "sql", "config", "outlier"]
        json.dumps(x)
        ov = next(p for p in view["screens"][0]["panels"] if p["type"] == "kv" and "Exadata" in p["data"])
        assert ov["data"]["Exadata"] == "예 — 셀 3대 · ORACLE SERVER X6-2L High Capacity (「Exadata」 화면)"

    def test_셀_쪽은_구간마다_한_장만_더한다(self, view, parsed):
        """두 인스턴스의 리포트에 같은 셀 표가 찍힌다 — 더하면 두 배가 된다."""
        one = {}
        for r in parsed:
            one.setdefault(r["begin_snap"], r["exa"]["cell"]["smart"]["Total (3)"]["mb"])
        rows = {r[0]: r for r in _panel(_exa(view), "셀 쪽 스마트 I/O — 셀별 구간 합계")["rows"]}
        assert rows["Total (3)"][1] == pytest.approx(sum(one.values()) / 1024, abs=0.1) and rows["Total (3)"][6] == 24

    def test_스마트_스캔이_돌지_않은_리포트는_비율에서_뺀다(self, view):
        """대상만 세고 돌려받은 바이트 0 · cell smart 대기 없음 — 넣으면 '줄인 전송 100% · Passthru 0%' 로 보인다."""
        x = _exa(view)
        inst, h = NO_SCAN
        for title in ("Passthru — 대상 중", "스마트 스캔으로 줄인 전송", "Storage Index 로 건너뛴 읽기 — 대상 중"):
            s1, s2 = _panel(x, title)["series"]
            assert (s1, s2)[inst - 1]["data"][h] is None and (s1, s2)[2 - inst]["data"][h] is not None, title
        body = _text_blocks(x)["스마트 스캔이 돌지 않은 구간"]
        assert "리포트 1장" in body and "direct path read" in body
        t = _panel(x, "스마트 스캔 — 구간 합계")
        col = t["columns"].index("스마트 스캔이 안 돈 대상(GB)")
        assert [r[col] for r in t["rows"]] == [0.0, pytest.approx(t["rows"][1][col]), pytest.approx(t["rows"][1][col])] and t["rows"][1][col] > 0
        st = _stats(x)
        assert st["스마트 스캔으로 줄인 전송"]["value"] not in ("100%", "") and "1장은 뺐다" in st["Passthru"]["hint"]

    def test_돌아온_바이트가_있으면_대기가_없어도_빼지_않는다(self, parsed):
        """합이 1ms 가 안 되는 대기는 리포트에 안 찍힌다 — 실제 리포트에도 돌려받은 바이트는 있는데 cell smart 대기가 없는 것이 있었다."""
        reps = copy.deepcopy(parsed)
        r = _at(reps, 1, 6)
        r["fg"] = [e for e in r["fg"] if not e["event"].startswith("cell smart")]
        x = _exa(build_awr_view(reps, [], len(reps)))
        assert _panel(x, "Passthru — 대상 중")["series"][0]["data"][6] is not None
        assert "리포트 1장" in _text_blocks(x)["스마트 스캔이 돌지 않은 구간"]

    def test_Passthru_까닭과_셀_CPU_이상치(self, view):
        x = _exa(view)
        (s,) = _panel(x, "Passthru 세션 — 까닭별")["series"]
        assert s["name"].startswith("셀 서버(cellsrv)") and s["data"][HOT_HOUR] == 49 and sum(s["data"]) == 49
        rows = _panel(x, "이상치 — 셀 · 디스크 이름이 찍힌 줄")["rows"]
        assert len(rows) == 1 and rows[0][:4] == [f"2026-11-10 {HOT_HOUR:02d}:00", "셀 — CPU", "", HOT_CELL] and "% CPU Usage Mean" in rows[0][5]
        assert _stats(x)["이상치가 나온 구간"]["value"] == "1 / 24"
        cpu = {s["name"]: s["data"][HOT_HOUR] for s in _panel(x, "셀 CPU 사용률 — 셀별")["series"]}
        assert max(cpu, key=cpu.get) == HOT_CELL

    def test_셀_쪽_Passthru_가_100_을_넘는_구간은_표의_값_그대로_적는다(self, parsed):
        """실제 리포트에서 Passthru MB 가 요청 MB 보다 큰(Offload 음수) 구간이 있었다 — 고치지 않고 그렇다고 적는다."""
        reps = copy.deepcopy(parsed)
        for inst in (1, 2):
            _at(reps, inst, 5)["exa"]["cell"]["smart"]["Total (3)"]["pass_pct"] = 112.0
        p = _panel(_exa(build_awr_view(reps, [], len(reps))), "셀 쪽 스마트 I/O — 요청 MB 대비")
        assert next(s for s in p["series"] if s["name"] == "Passthru")["data"][5] == 112.0 and "구간 1곳" in p["note"]
        assert "구간 1곳" not in _panel(_exa(build_awr_view(parsed, [], len(parsed))), "셀 쪽 스마트 I/O — 요청 MB 대비")["note"]

    def test_못_읽은_Smart_IO_표는_적는다(self, parsed):
        reps = copy.deepcopy(parsed)
        for inst in (1, 2):
            c = _at(reps, inst, 7)["exa"]["cell"]
            c.pop("smart")
            c["smart_bad"] = True
        x = _exa(build_awr_view(reps, [], len(reps)))
        assert _text_blocks(x)["읽지 않은 Smart I/O 표"].startswith("1구간")
        assert next(s for s in _panel(x, "셀 쪽 스마트 I/O — 요청 MB 대비")["series"] if s["name"] == "Passthru")["data"][7] is None

    def test_구성(self, view):
        d = _panel(_exa(view), "셀 구성")["data"]
        assert d["모델"] == "ORACLE SERVER X6-2L High Capacity" and d["셀"] == "3대 — " + ", ".join(CELLS)
        assert d["셀 디스크(셀당)"] == "F/2.9T × 4 · H/7.3T × 12" and d["IORM objective"] == "basic" and d["Offload 라이브러리"].count("cellofl-") == 2
        assert "PMEM Cache" not in d                    # 빈 값은 싣지 않는다
        names = [r[0] for r in _panel(_exa(view), "셀을 같이 쓰는 DB — 구간 평균")["rows"]]
        assert names == ["DEMODB — 이 DB", "DEVDB", "ASM", "OTHER"]

    def test_셀_구역이_없는_리포트_11g(self, reports):
        """11g 리포트에는 셀 구역이 없다 — DB 쪽 통계로만 그리고 그렇다고 적는다."""
        cut = [(n, h.split('<h2 class="awr">Exadata Configuration')[0] + "</body></html>\n") for n, h in reports]
        v = parse_awr_files(cut)
        x = _exa(v)
        assert _views(x) == ["smart", "reads", "sql"]
        assert "셀 쪽 — 없음" in _text_blocks(x) and "셀" not in _stats(x)
        ov = next(p for p in v["screens"][0]["panels"] if p["type"] == "kv" and "Exadata" in p["data"])
        assert ov["data"]["Exadata"].startswith("예 — DB 쪽 cell 통계로")

    def test_Exadata_가_아니면_화면이_없다(self, reports):
        """interconnect 바이트만 있는 리포트 — Exadata 가 아닌 DB 에서도 그 통계는 쌓일 수 있다."""
        def plain(h):
            h = h.split('<h2 class="awr">Exadata Configuration')[0] + "</body></html>\n"
            h = re.sub(r'<h3 class="awr">SQL ordered by Offload Eligible Bytes</h3>.*?</table>', "", h, flags=re.S)
            return re.sub(r'<tr><td class="awrn?c">(?:cell (?!physical IO interconnect bytes<)|HCC )[^<]*</td>.*?</tr>\n?', "", h)
        v = parse_awr_files([(n, plain(h)) for n, h in reports])
        assert "exadata" not in [s["id"] for s in v["screens"]]
        assert not any("Exadata" in p.get("data", {}) for p in v["screens"][0]["panels"] if p["type"] == "kv")


def test_비율_글자():
    """99.6 을 '100%' 로 쓰면 '전부' 로 읽힌다."""
    assert _fmt_pct(99.57) == "99.6%" and _fmt_pct(100.0) == "100%" and _fmt_pct(55.4) == "55%" and _fmt_pct(0.21) == "0.2%"
    assert _fmt_pct(None) == ""
