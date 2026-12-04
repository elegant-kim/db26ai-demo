"""⑥ DB성능관리 › 1.분석 — 서버 자원 로그(sar.sh) 읽기 단위 테스트. DB · 서버 없이 돈다.

입력은 app/perf_sar_sample.py 의 합성 로그(지어낸 숫자 — 실제 로그의 스탬프 줄 · 글자 자리를 맞춘 머리줄 두 줄 · ANSI 색 · 합계 줄 모양)와
여기서 손으로 쓴 몇 줄짜리 옛 판 로그(KB/s Ethernet · GB 메모리 · user % 셀 CPU · InfiniBand — 값은 지어낸 것).
"""
from __future__ import annotations

import json
from datetime import datetime

import pytest

from app.perf_bundle import BundleError
from app.perf_sar import (
    CELL,
    DB,
    TOTAL,
    SarSet,
    _cell_map,
    _db_map,
    _fmt,
    _stat,
    looks_like_sar,
    read_log,
    sar_part,
)
from app.perf_sar_sample import CELL_H1, CELL_H2, DB_H1, DB_H2, FAILED, GAP, _head, build_sample_sar_logs


@pytest.fixture(scope="module")
def logs():
    return build_sample_sar_logs()


@pytest.fixture(scope="module")
def sar(logs):
    s = SarSet()
    for n, d in logs:
        assert s.add(n, d)
    return s


@pytest.fixture(scope="module")
def part(sar):
    return sar_part(sar)


def _sec(*a) -> int:
    return int((datetime(*a) - datetime(1970, 1, 1)).total_seconds())


def _avg(agg, key):
    return agg[2][agg[0].index(key)] / agg[1]


def _screen(part, sid):
    return next(s for s in part["screens"] if s["id"] == sid)


# ── 옛 판 로그(손으로 쓴 것) ─────────────────────────────────────────
OLD_DB = [("CPU Usage (%)", ["  user   sys  wait  idle runq"]), ("Memory(GB)", ["   used   free   swap"]),
          ("Ethernet KB/sec & packet cnt", ["   rv size&packet", "   tr size&packt"]), ("InfiniBand(TCP:MB, RDS:MB)", [" tcp_rv tcp_tr  rds_rv  rds_tr"])]
OLD_CELL = [("Total", ["     Sum"]), ("Disk I/O (MB)", ["    Read   Write   MB%  TPS%"]), ("Flash I/O (MB)", ["    Read   Write   MB%  TPS%"]),
            ("CPU", ["  usr"]), ("InfiniBand(MByte)", [" rdma_rv  rdba_tr"])]
ODB1, ODB2 = _head("* Node   :", "* Node   :", OLD_DB)
OC1, OC2 = _head("* Node   :", "* MB/s   :", OLD_CELL)
DB_OK = "demodb01: 40.0 10.0  0.5 49.5    9|  300.0 1236.0    0.0|  3072.0  5200  2048.0  4100|  0.1  0.1  20.5  18.7"
DB_RED = "demodb01:\x1b[1;31m 95.0\x1b[0m  2.0  0.0  3.0   30|  300.0 1236.0    0.0|  3072.0  5200  2048.0  4100|  0.1  0.1  20.5  18.7"
DB_NOCPU = "demodb02:  0.0  0.0  0.0  0.0    0|  300.0 1236.0    0.0|  1024.0  1000  1024.0  1000|  0.1  0.1   1.0   1.0"
CELL_OK = "democel01:  310.5|  1.2  20.4  0.9  2.1|  250.1  38.8  4.5  9.0| 12.0|  180.2  95.1"
CELL_ZERO = "democel01:  0.0|  0.0  0.0  0.0  0.0|  0.0  0.0  0.0  0.0|  0.0|  0.0  0.0"
SSH_ERR = "ssh: connect to host democel02 port 22: Connection timed out"


def _old_block(t: str, db: list[str], cells: list[str]) -> str:
    return "\n".join([f"* Tue Nov 10 {t} 2026 0 (Max:0, interval:5 sec) Start : {t} ( 5.1 sec) version : 1.6",
                      "========== DBMS Server ==========", ODB1, ODB2, *db,
                      "========== Cell Disk Server ==========", OC1, OC2, *cells,
                      "---------- I/O Disk Total ----------",
                      "* TOT    :  621.0|  2.4  40.8  0.9  2.1|  500.2  77.6  4.5  9.0| 12.0|  360.4  190.2"]) + "\n"


@pytest.fixture(scope="module")
def old():
    text = (_old_block("14:00:05", [DB_OK], [CELL_OK])
            + _old_block("14:00:10", [DB_RED, DB_NOCPU], [CELL_ZERO, SSH_ERR])
            + _old_block("14:20:10", [DB_OK], [CELL_OK]))
    return read_log("old.log", text.encode())


class TestHeader:
    def test_머리줄_두_줄로_열을_정한다(self):
        db = _db_map(DB_H1, DB_H2)
        assert db.n == 18 and not db.unknown and db.fabric == "RoCE"
        assert db.keys[:5] == ("usr", "sys", "wait", "idle", "runq") and db.keys[-1] == "cpu"      # cpu = 100 − idle 를 더 만든다
        assert {"umem", "rmem", "swap", "eth_rv", "eth_tr", "ic_rv", "ic_tr"} <= set(db.keys)

    def test_디스크와_Flash_는_열_이름이_같아_윗줄_제목으로_가른다(self):
        cell = _cell_map(CELL_H1, CELL_H2)
        assert cell.n == 19 and not cell.unknown and cell.fabric == "RoCE"
        k = cell.keys
        assert k[0] == "tot_mb" and k[1:7] == ("dsk_r", "dsk_w", "dsk_avg", "dsk_max", "dsk_tps", "dsk_svctm")
        assert k[7:13] == ("fls_r", "fls_w", "fls_avg", "fls_max", "fls_tps", "fls_svctm") and k[13] == "cpu"

    def test_옛_판_머리줄(self):
        db = _db_map(ODB1, ODB2)
        assert db.fabric == "InfiniBand" and db.gb is not None and "umem" in db.keys
        assert any("KB/s" in n for n in db.notes) and any("GB" in n for n in db.notes)
        cell = _cell_map(OC1, OC2)
        assert cell.fabric == "InfiniBand" and "cpu_usr" in cell.keys and "cpu" not in cell.keys
        assert ("net_rv", "net_tr") == cell.keys[-2:]      # 1.6 판의 머리줄 오타(rdba_tr) 그대로 읽는다

    def test_모르는_묶음은_건너뛰고_다른_열의_자리는_지킨다(self):
        groups = OLD_DB[:2] + [("Disk(MB)", ["  dsk_r  dsk_w"])] + OLD_DB[2:]
        h1, h2 = _head("* Node   :", "* Node   :", groups)
        mp = _db_map(h1, h2)
        assert mp.unknown == ["dsk_r dsk_w"] and mp.n == 18
        line = DB_OK.replace("|  3072.0", "|  7.0  8.0|  3072.0")
        text = "\n".join(["* Tue Nov 10 14:00:05 2026 0 (Max:0, interval:5 sec) version : 1.6", "========== DBMS Server ==========", h1, h2, line])
        f = read_log("x.log", text.encode())
        assert _stat(f.nodes["demodb01"], "eth_rv")["avg"] == pytest.approx(3.0) and "dsk_r dsk_w" in f.unknown


class TestReadLog:
    def test_옛_판_값과_단위(self, old):
        assert old.versions == {"1.6"} and old.interval == 5 and old.fabric == {"InfiniBand"} and old.blocks == 3
        db = old.nodes["demodb01"]
        assert _stat(db, "eth_rv")["avg"] == pytest.approx(3.0)            # 3072 KB/s → 3 MB/s
        assert _stat(db, "umem")["min"] == pytest.approx(300 / 1536 * 100)   # used ÷ (used + free)
        assert _stat(db, "cpu")["max"] == pytest.approx(97.0)                # ANSI 색이 입혀진 값(95.0)도 읽는다 → 100 − 3.0
        cel = old.nodes["democel01"]
        assert _stat(cel, "cpu_usr")["avg"] == 12.0 and _stat(cel, "net_rv")["avg"] == pytest.approx(180.2)
        assert _stat(cel, "dsk_mb_util")["avg"] == pytest.approx(0.9) and _stat(cel, "fls_tps_util")["avg"] == pytest.approx(9.0)
        assert old.nodes["합계"].kind == TOTAL and _stat(old.nodes["합계"], "fls_r")["avg"] == pytest.approx(500.2)

    def test_값이_모두_0_인_줄과_CPU_칸이_빈_줄은_수집_실패로_뺀다(self, old):
        """0 으로 두면 CPU 100%(100 − idle 0) · I/O 0 으로 보인다."""
        assert old.failed == {"democel01": 1, "demodb02": 1}
        assert _stat(old.nodes["democel01"], "cpu_usr")["n"] == 2 and "demodb02" not in old.nodes

    def test_읽지_못한_줄은_세고_넘어간다(self, old):
        assert old.bad_lines == 1

    def test_끊긴_시간(self, old):
        assert old.gaps == [(_sec(2026, 11, 10, 14, 0, 10), _sec(2026, 11, 10, 14, 20, 10))]

    def test_알아보기(self, logs):
        assert looks_like_sar(logs[0][1][:65536])
        assert not looks_like_sar(b"<html><body>DBMS Server</body></html>") and not looks_like_sar(b"========== DBMS Server ====\nno stamp\n")


class TestSampleValues:
    """합성 로그에서 열 사이의 산술 관계 — 열을 잘못 짚으면(디스크 ↔ Flash, 합계 ↔ 평균) 여기서 걸린다."""

    def test_노드와_간격(self, sar):
        assert [n.name for n in sar.of(DB)] == ["demodb01", "demodb02"]
        assert [n.name for n in sar.of(CELL)] == ["democel01", "democel02", "democel03"] and [n.name for n in sar.of(TOTAL)] == ["합계"]
        assert sar.interval() == 60 and sar.actual_interval() == pytest.approx(60.8, abs=0.2)
        assert _fmt(sar.span()[0]) == "2026-11-08 00:00" and sar.fabric() == "RoCE"

    def test_CPU_칸의_합은_100(self, sar):
        for n in sar.of(DB):
            for agg in n.buckets.values():
                assert sum(_avg(agg, k) for k in ("usr", "sys", "wait", "idle")) == pytest.approx(100, abs=0.3)
                assert _avg(agg, "cpu") == pytest.approx(100 - _avg(agg, "idle"))

    def test_메모리_실사용은_캐시_포함_사용보다_작다(self, sar):
        for n in sar.of(DB):
            assert all(_avg(a, "rmem") < _avg(a, "umem") for a in n.buckets.values())

    def test_셀의_Sum_은_디스크와_Flash_의_읽기_쓰기를_더한_값(self, sar):
        for n in sar.of(CELL) + sar.of(TOTAL):
            for agg in n.buckets.values():
                parts = sum(_avg(agg, k) for k in ("dsk_r", "dsk_w", "fls_r", "fls_w"))
                assert _avg(agg, "tot_mb") == pytest.approx(parts, abs=0.3)

    def test_Flash_와_디스크를_뒤바꾸지_않는다(self, sar):
        for n in sar.of(CELL):
            assert _stat(n, "fls_r")["avg"] > 5 * _stat(n, "dsk_r")["avg"] and _stat(n, "fls_tps")["avg"] > 5 * _stat(n, "dsk_tps")["avg"]

    def test_합계_줄은_처리량은_더하고_사용률은_평균(self, sar):
        cells, tot = sar.of(CELL), sar.of(TOTAL)[0]
        checked = 0
        for b, t in tot.buckets.items():
            aggs = [c.buckets.get(b) for c in cells]
            if any(a is None or a[1] != t[1] for a in aggs):      # 셀 하나가 빠진 칸(수집 실패)은 비교하지 않는다
                continue
            checked += 1
            for k in ("fls_r", "fls_w", "dsk_r", "dsk_w", "net_rv", "net_tr", "pmem_r"):
                assert _avg(t, k) == pytest.approx(sum(_avg(a, k) for a in aggs), abs=0.5)
            for k in ("fls_tps", "dsk_tps"):
                assert _avg(t, k) == pytest.approx(sum(_avg(a, k) for a in aggs), abs=3)
            for k in ("cpu", "fls_avg", "dsk_avg", "fls_svctm", "dsk_svctm"):
                assert _avg(t, k) == pytest.approx(sum(_avg(a, k) for a in aggs) / len(aggs), abs=0.1)
        assert checked > 800

    def test_수집_실패와_끊긴_시간(self, sar):
        failed = sum(f.failed.get(FAILED[0], 0) for f in sar.files)
        assert 10 <= failed <= 13 and _stat(sar.nodes[FAILED[0]], "cpu")["min"] > 0      # 0 인 줄은 표본에서 빠졌다
        gaps = sar.gaps()
        assert len(gaps) == 1 and gaps[0][0] < _sec(*GAP[0].timetuple()[:5]) and gaps[0][1] >= _sec(*GAP[1].timetuple()[:5])


class TestSet:
    def test_같은_로그를_두_번_넣으면_한_번만(self, logs):
        s = SarSet()
        assert s.add(*logs[0]) and not s.add("copy.log", logs[0][1])
        assert len(s.files) == 1 and "같은 시간 · 같은 노드" in s.skipped[0][1]

    def test_다른_시스템이_섞이면_적는다(self, logs):
        s = SarSet()
        s.add(*logs[0])
        s.add("other.log", logs[0][1].replace(b"demodb0", b"otherdb").replace(b"democel0", b"othercel"))
        assert len(s.files) == 2 and len(s.systems()) == 2
        assert any(n[0] == "서로 다른 시스템이 섞인 것 같다" for n in sar_part(s)["notes"])

    def test_표본이_없는_로그(self):
        s = SarSet()
        assert not s.add("empty.log", "\n".join(["* Tue Nov 10 14:00:05 2026 0 (Max:0, interval:5 sec) version : 1.6",
                                                 "========== DBMS Server ==========", ODB1, ODB2]).encode())
        assert "읽을 표본이 없다" in s.skipped[0][1]
        with pytest.raises(BundleError, match="표본을 찾지 못했습니다"):
            sar_part(s)

    def test_파일_수_상한(self, logs, monkeypatch):
        monkeypatch.setattr("app.perf_sar.MAX_LOG_FILES", 1)
        s = SarSet()
        s.add(*logs[0])
        with pytest.raises(BundleError, match="너무 많습니다"):
            s.add(*logs[1])


class TestPart:
    def test_화면과_JSON_직렬화(self, part):
        assert [s["id"] for s in part["screens"]] == ["host", "cell"] and part["kind"] == "sar"
        json.dumps(part, ensure_ascii=False)          # 모으는 데 쓴 array 가 새어 나오지 않는다

    def test_개요_숫자_줄(self, part):
        s = part["summary"]
        assert s["title"] == "서버 자원(sar.sh)" and s["role"] == "summary"
        items = {i["label"]: i for i in s["items"]}
        assert list(items) == ["서버 자원 로그", "DB 서버 CPU 평균", "DB 서버 CPU 최대", "메모리 실사용 최대", "셀 CPU 최대", "Flash 서비스 시간 평균"]
        assert "60초 간격(실제 60.8초)" in items["서버 자원 로그"]["hint"]
        assert items["DB 서버 CPU 최대"]["hint"].startswith("demodb01 · ") and items["DB 서버 CPU 최대"]["hint"].endswith("(60초 표본)")

    def test_고르는_값마다_보일_패널이_있다(self, part):
        host = _screen(part, "host")
        opts = [o["value"] for o in host["pickers"][0]["options"]]
        assert opts == ["demodb01", "demodb02"]
        tagged = {p["tags"]["node"] for p in host["panels"] if p.get("tags")}
        assert tagged == set(opts)

    def test_끊긴_시간은_0_이_아니라_빈칸(self, part):
        cpu = part["overview"][0]
        assert cpu["title"] == "DB 서버 CPU 사용률 — 노드별" and cpu["wide"] and "점 하나 = 5분 평균" in cpu["note"]
        at = cpu["labels"].index("2026-11-09 10:20")
        before = cpu["labels"].index("2026-11-09 09:50")
        for s in cpu["series"]:
            assert s["data"][at] is None and s["data"][before] is not None

    def test_걸러_낸_것(self, part):
        notes = {n[0]: n[1] for n in part["notes"]}
        assert notes["수집이 끊긴 시간"].startswith("1곳 — 11-09 09:5") and f"{FAILED[0]} " in notes["값이 모두 0 인 줄"]
        assert "읽지 못한 줄" not in notes and "모르는 열 묶음" not in notes

    def test_meta(self, part):
        m = part["meta"]
        assert (m["interval_s"], m["db_nodes"], m["cells"], m["sar_version"]) == (60, ["demodb01", "demodb02"], ["democel01", "democel02", "democel03"], "2.2.8")


class TestSample:
    def test_같은_씨앗이면_같은_로그(self):
        assert build_sample_sar_logs(7) == build_sample_sar_logs(7)
        assert build_sample_sar_logs(7) != build_sample_sar_logs(8)

    def test_실제_로그의_모양(self, logs):
        assert [n for n, _ in logs] == ["sar_demodb01_20261108.log", "sar_demodb01_20261109.log", "sar_demodb01_20261110.log"]
        text = logs[1][1].decode()
        assert text.startswith("* Mon Nov  9 00:00:") and "\x1b[1;31m" in text and "* TOT    :" in text
        assert DB_H1 in text and CELL_H2 in text
