"""⑥ 참고-KMS › 판정 기준(2026-12-06, 5단계) — app/perf_criteria.py · 규칙에 덮어쓰기 · 보고서 · API.

지어낸 라이브러리를 tmp 폴더에 만들어 쓴다 — 실제 라이브러리(KMS_DIR)는 건드리지 않는다. 선의 값 · 출처도 지어낸 것이다.
지키는 것: 틀린 기준은 한 번에 전부 알리고 쓰지 않는다 · 값을 바꾸면 출처도 · EXAchk 의 판정은 못 바꾼다 · 파일이 깨지거나 규칙 하나가 틀려도
판정은 멈추지 않는다(그 규칙만 코드의 기준) · 쓰기는 판을 보고 고치기 전 파일을 남긴다 · 바꾼 기준은 이 컴퓨터의 화면에서 온 판정에만 쓴다 ·
선이 코드에 없는 규칙은 참고-KMS 에 선이 있을 때만 판정한다 · 진단결과에서 참고-KMS 항목으로 잇는다.
"""
import json
import warnings

import pytest
from fastapi import FastAPI

from app import perf_kms
from app.perf_criteria import (
    FILE,
    HISTORY,
    _main,
    check_lines,
    check_refs,
    check_rule,
    criteria_view,
    dump,
    load_criteria,
    save_refs,
    save_rule,
)
from app.perf_kms import HISTORY_DIR, KmsWriteError, create_entry, rev_of
from app.perf_report import build_report
from app.perf_rules import CODE, CRITERIA, UNVERIFIED, VERIFIED
from app.routers.perf import _sample

TREE = {"title": "시험", "topics": [{"code": "wait", "name": "대기", "children": [{"code": "wait-commit", "name": "커밋"}]}]}
ENTRY = {"title": "log file sync", "kind": "사전", "topic": "wait-commit", "summary": "커밋 대기.", "tags": [], "basis": "19c", "needs": "",
         "related": [], "body": "본문"}
SRC = "시험 자료 — 지어낸 선"


def line(level, value, source=SRC, origin="받은 자료", status=UNVERIFIED, **kw) -> dict:
    return {"level": level, "value": value, "source": source, "origin": origin, "status": status, **kw}


@pytest.fixture()
def root(tmp_path):
    r = tmp_path / "library"
    (r / "entries").mkdir(parents=True)
    (r / "terms").mkdir()
    (r / "library.json").write_text(json.dumps(TREE, ensure_ascii=False), encoding="utf-8")
    return r


def put(root, data: dict) -> None:
    (root / FILE).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def rules_of(view: dict) -> dict:
    return {f["rule"]: f for f in view["findings"]["rules"]}


# ── 검사 ───────────────────────────────────────────────────────────────

def test_선_검사는_한_번에_다_알려_준다():
    ok, errs = check_lines("host_cpu", [line("warn", "60"), line("bad", 80, op="≥")])
    assert errs == [] and [(x["key"], x["op"], x["value"]) for x in ok] == [("v", ">=", 60), ("v", ">=", 80)]
    _, errs = check_lines("host_cpu", [line("주의", "x", source=" ", origin="어딘가", status="몰라")])
    msg = " ".join(errs)
    for want in ("단계는", "값은 숫자", "출처를 적는다", "어디서 온 기준", "검증 상태"):
        assert want in msg, want
    assert any("주의 선(90)이 문제 선(80)보다 크다" in e for e in check_lines("host_cpu", [line("warn", 90), line("bad", 80)])[1])
    assert any("주의 선이 둘" in e for e in check_lines("host_cpu", [line("warn", 60), line("warn", 65)])[1])
    for bad in (-1, float("nan"), float("inf"), True, None, "1e999"):
        assert check_lines("host_cpu", [line("warn", bad)])[1], bad
    assert check_lines("host_cpu", [])[1] and check_lines("host_cpu", "x")[1]       # 선을 다 걷으려면 「코드의 기본으로」
    assert check_lines("host_cpu", [line("warn", 1)] * 13)[1]
    # 값만 바꾸고 출처는 코드의 것 그대로 두면 출처가 거짓이 된다 — 값이 같으면 괜찮다(손대지 않은 선을 그대로 옮긴 것)
    c = CRITERIA["host_cpu"].lines[0]
    same = {"source": c.source, "origin": c.origin, "status": c.status}
    assert any("값을 바꾸면 출처도 바꾼다" in e for e in check_lines("host_cpu", [line("warn", c.value + 1, **same)])[1])
    assert check_lines("host_cpu", [line("warn", c.value, **same), line("bad", 90)])[1] == []
    # 여러 값을 보는 규칙은 무엇을 보는 선인지 고른다
    assert any("무엇을 보는 선인지" in e for e in check_lines("hard_parse", [line("warn", 5)])[1])
    ok, errs = check_lines("hard_parse", [line("warn", 5, key="rate", op=">"), line("warn", 3, key="share")])
    assert errs == [] and [(x["key"], x["op"]) for x in ok] == [("rate", ">"), ("share", ">=")]


def test_규칙_검사():
    clean, errs, _ = check_rule("host_cpu", {"lines": [line("warn", 60), line("bad", 80)], "basis": "  시험\n판 ", "memo": "메모  \n둘째 줄",
                                             "advice": " ", "see": []}, set())
    assert errs == [] and clean["basis"] == "시험 판" and clean["memo"] == "메모\n둘째 줄" and "advice" not in clean and "see" not in clean
    assert check_rule("nope", {}, set())[1] and check_rule("host_cpu", "x", set())[1]
    assert check_rule("host_cpu", {"memo": "가" * 2001}, set())[1] and check_rule("host_cpu", {"memo": 3}, set())[1]
    # EXAchk 의 판정은 바꾸지 못한다 — 메모 · 권고는 된다
    assert any("EXAchk" in e for e in check_rule("exachk", {"lines": [line("warn", 2, key="warn")]}, set())[1])
    assert check_rule("exachk", {"memo": "조치 순서는 고객과 정한다"}, set())[1] == []
    # 같이 볼 항목 — 쓸 때는 없는 코드가 틀린 것, 파일을 읽을 때는 그 코드만 빼고 알린다
    errs = check_rule("commit", {"see": ["NOPE-01"]}, {"WAIT-COMMIT-01"})[1]
    assert errs and "NOPE-01" in errs[0]
    clean, errs, notes = check_rule("commit", {"see": ["NOPE-01", "WAIT-COMMIT-01", "WAIT-COMMIT-01"], "odd": 1}, {"WAIT-COMMIT-01"}, strict=False)
    assert errs == [] and clean["see"] == ["WAIT-COMMIT-01"] and any("NOPE-01" in n for n in notes) and any("odd" in n for n in notes)


def test_적용하지_않은_기준():
    one = {"name": "코어당 CPU 부하", "value": "주의 3 · 문제 5", "source": SRC, "origin": "받은 자료", "status": UNVERIFIED, "rule": "host_cpu",
           "why": "잰 것이 다르다(코어당 실행 대기 — 이 앱은 사용률)"}
    refs, errs = check_refs([one, {**one, "id": "r1", "rule": ""}, {**one, "id": "r1"}])
    assert errs == [] and len({r["id"] for r in refs}) == 3 and refs[1]["id"] == "r1"
    _, errs = check_refs([{"name": "", "value": "", "source": "", "origin": "?", "status": "?", "why": "", "rule": "nope"}, "x"])
    msg = " ".join(errs)
    for want in ("이름", "값", "출처", "까닭", "어디서 온 기준", "검증 상태", "모르는 규칙", "모양이 다르다"):
        assert want in msg, want
    assert check_refs(None) == ([], []) and check_refs("x")[1]


def test_파일_모양은_사람이_고쳐_쓰기_좋게():
    data = {"_설명": "x", "손으로": [1, 2], "rules": {"host_cpu": {"lines": [line("warn", 60), line("bad", 80)], "memo": "줄\n바꿈", "odd": {"a": 1}},
                                                    "commit": {}}, "refs": [{"id": "r1", "name": "n"}]}
    text = dump(data)
    assert json.loads(text) == data
    assert '\n      "lines": [\n        {"level": "warn"' in text and '\n    {"id": "r1"' in text     # 선 · 적용하지 않은 기준은 한 줄에 하나
    assert json.loads(dump({"rules": {}, "refs": []})) == {"rules": {}, "refs": []}


# ── 판정에 쓰기 ────────────────────────────────────────────────────────

def test_덮어쓴_기준으로_판정하고_보고서도_그것을_쓴다(root):
    code = rules_of(_sample("hc")[1])
    assert "exa_smart_wait" not in code and code["host_cpu"]["verdict"] == "bad"       # 선이 코드에 없는 규칙은 내지 않는다
    assert all("kms" not in f for f in code.values())
    put(root, {"rules": {"host_cpu": {"lines": [line("warn", 95), line("bad", 99)], "basis": "시험 판", "memo": "시험 메모",
                                      "advice": "앱 권고(시험)", "report_advice": "보고서 권고(시험)"},
                         "exa_smart_wait": {"lines": [line("warn", 1, op=">"), line("bad", 1000)]}}})
    cur, info = load_criteria(root)
    assert info["problems"] == [] and info["exists"] and cur.changed == {"host_cpu", "exa_smart_wait"} and cur.key.startswith("kms:")
    assert cur.crit["host_cpu"].lines[0].value == 95 and CRITERIA["host_cpu"].lines[0].value == 70 and CODE.crit["host_cpu"] is CRITERIA["host_cpu"]
    assert load_criteria(root)[0] is cur                       # 파일이 그대로면 만들어 둔 것

    view = _sample("hc", cur)[1]
    got = rules_of(view)
    h = got["host_cpu"]
    assert h["verdict"] == "ok" and "주의 선 95%" in h["title"]
    c = h["criterion"]
    assert c["changed"] is True and c["memo"] == "시험 메모" and c["basis"] == "시험 판"
    assert [(x["value"], x["origin"], x["source"]) for x in c["lines"]] == [(95, "받은 자료", SRC), (99, "받은 자료", SRC)]
    assert h["advice"] == "" and "report_advice" not in h       # 양호에는 권고를 달지 않는다
    s = got["exa_smart_wait"]
    assert s["verdict"] == "warn" and s["criterion"]["changed"] and s["table"]
    assert view["findings"]["criteria"] == {"rev": info["rev"], "kms": True, "changed": ["exa_smart_wait", "host_cpu"]}
    assert _sample("hc")[1]["findings"]["criteria"] == {"rev": "", "kms": False, "changed": []}      # 코드의 기준으로 만든 것은 따로

    # 문제 · 주의에는 바꾼 권고가 붙고, 보고서는 보고서 권고를 쓴다 — 메모는 엔지니어의 것이라 보고서에 싣지 않는다
    put(root, {"rules": {"host_cpu": {"lines": [line("warn", 1), line("bad", 2)], "memo": "시험 메모", "advice": "앱 권고(시험)",
                                      "report_advice": "보고서 권고(시험)"}}})
    cur2, _ = load_criteria(root)
    h = rules_of(_sample("hc", cur2)[1])["host_cpu"]
    assert h["verdict"] == "bad" and h["advice"] == "앱 권고(시험)" and h["report_advice"] == "보고서 권고(시험)"
    rep = build_report(_sample("hc", cur2)[1], {h["id"]: "adopt"}, [], {}, {"date": "2026-12-06"})
    md = rep["md"]
    assert "보고서 권고(시험)" in md and "앱 권고(시험)" not in md and "시험 메모" not in md
    assert "DB 서버 CPU ＊" in md and "엔지니어가 정한 기준" in md and f"{SRC} (받은 자료 · 미검증)" in md
    plain = build_report(_sample("hc")[1], {rules_of(_sample("hc")[1])["host_cpu"]["id"]: "adopt"}, [], {}, {"date": "2026-12-06"})["md"]
    assert "＊" not in plain and "엔지니어가 정한 기준" not in plain and "일반 지식 — 순간 부하를 받을 여유를 남긴다 (미검증)" in plain


def test_틀린_규칙은_그_규칙만_코드의_기준으로_판정한다(root):
    put(root, {"rules": {"host_cpu": {"lines": [line("warn", 90), line("bad", 80)]}, "db_cpu": {"lines": [line("warn", 1), line("bad", 2)]},
                         "nope": {"memo": "x"}}, "refs": "x"})
    cur, info = load_criteria(root)
    assert cur.crit["host_cpu"] is CRITERIA["host_cpu"] and cur.changed == {"db_cpu"}
    probs = " ".join(info["problems"])
    assert "host_cpu: 주의 선(90)이 문제 선(80)보다 크다" in probs and "host_cpu: 이 규칙은 코드의 기준으로 판정한다" in probs
    assert "nope: 모르는 규칙이다(이 앱의 규칙 이름이 아니다)" in probs and "nope: 이 규칙은" not in probs
    assert "refs" in probs
    # 깨진 파일 · 모양이 다른 파일 — 전부 코드의 기준, 판정은 멈추지 않는다
    for text, want in (("{ 깨짐", "깨져 있다"), ("[1, 2]", "모양이 다르다"), (json.dumps({"rules": [1]}), "rules 의 모양이 다르다")):
        (root / FILE).write_text(text, encoding="utf-8")
        cur, info = load_criteria(root)
        assert cur.changed == frozenset() and want in " ".join(info["problems"]), text
    # 파일이 없으면 어긋난 것도 없다
    (root / FILE).unlink()
    cur, info = load_criteria(root)
    assert info == {**info, "exists": False, "rev": "", "problems": []} and cur.changed == frozenset()


def test_진단결과에서_참고_KMS_로_잇는다(root):
    c_title = create_entry(root, ENTRY)["code"]                                                          # 제목 = 대기 이벤트 이름
    c_see = create_entry(root, {**ENTRY, "title": "커밋이 느릴 때", "kind": "절차"})["code"]
    c_multi = create_entry(root, {**ENTRY, "title": "Log File Parallel Write · redo 쓰기"})["code"]        # 이름 여럿을 묶은 제목 · 대소문자
    c_draft = create_entry(root, {**ENTRY, "title": "log file sync", "draft": True, "summary": "", "basis": "", "body": ""})["code"]
    put(root, {"rules": {"commit": {"see": [c_see, "NOPE-01"]}}})
    cur, info = load_criteria(root)
    assert any("NOPE-01" in p for p in info["problems"])                 # 없는 코드는 빼고 알린다 — 판정은 그대로
    commit = rules_of(_sample("hc", cur)[1])["commit"]
    codes = [k["code"] for k in commit["kms"]]
    assert codes[0] == c_see and {c_title, c_multi} <= set(codes) and c_draft not in codes       # 고른 항목이 먼저 · 초안은 잇지 않는다
    assert next(k for k in commit["kms"] if k["code"] == c_see)["title"] == "커밋이 느릴 때"
    v = criteria_view(root, editable=True)
    r = next(x for x in v["rules"] if x["rule"] == "commit")
    assert r["see"] == [{"code": c_see, "title": "커밋이 느릴 때"}] and "log file sync" in r["names"] and v["editable"] is True


# ── 쓰기 ───────────────────────────────────────────────────────────────

def test_쓰기는_판을_보고_고치기_전_파일을_남긴다(root):
    entry = {"lines": [line("warn", 60), line("bad", 80)], "memo": "m"}
    r = save_rule(root, "host_cpu", entry, base="")
    text = (root / FILE).read_text(encoding="utf-8")
    data = json.loads(text)
    assert r == {"rev": rev_of(text), "changed": True}
    assert data["_설명"] and data["refs"] == [] and data["rules"]["host_cpu"]["updated"] and data["rules"]["host_cpu"]["memo"] == "m"
    assert not (root / HISTORY_DIR / HISTORY).exists()                                     # 처음 만들 때는 남길 것이 없다
    assert save_rule(root, "host_cpu", entry, base=r["rev"]) == {"rev": r["rev"], "changed": False}
    # 손으로 넣은 것(모르는 키 · 다른 규칙)은 그대로 둔다
    data["손으로"] = {"a": 1}
    data["rules"]["db_cpu"] = {"memo": "손으로 쓴 메모", "odd": 1}
    (root / FILE).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    hand = (root / FILE).read_text(encoding="utf-8")
    # 옛 판으로 쓰면 409(conflict), force 면 쓴다 — 고치기 전 파일은 _지난판/_판정기준 에
    with pytest.raises(KmsWriteError) as e:
        save_rule(root, "host_cpu", {"memo": "n"}, base=r["rev"])
    assert e.value.status == 409 and e.value.extra["conflict"] is True
    r2 = save_rule(root, "host_cpu", {"memo": "n"}, base=r["rev"], force=True)
    kept = sorted((root / HISTORY_DIR / HISTORY).iterdir())
    assert [p.read_text(encoding="utf-8") for p in kept] == [hand] and kept[0].name.endswith("-고치기전.json")
    data = json.loads((root / FILE).read_text(encoding="utf-8"))
    assert data["손으로"] == {"a": 1} and data["rules"]["db_cpu"] == {"memo": "손으로 쓴 메모", "odd": 1}
    assert "lines" not in data["rules"]["host_cpu"] and list(data["rules"]) == ["host_cpu", "db_cpu"]      # 규칙은 코드의 순서로
    # 틀리면 400 + 틀린 것 전부, 아무것도 쓰지 않는다
    before = (root / FILE).read_text(encoding="utf-8")
    with pytest.raises(KmsWriteError) as e:
        save_rule(root, "host_cpu", {"lines": [line("warn", "x")], "see": ["NOPE-01"]}, base=r2["rev"])
    assert e.value.status == 400 and len(e.value.extra["errors"]) >= 2 and (root / FILE).read_text(encoding="utf-8") == before
    with pytest.raises(KmsWriteError) as e:
        save_rule(root, "host_cpu", {"advice": " "}, base=r2["rev"])
    assert e.value.status == 400
    with pytest.raises(KmsWriteError) as e:
        save_rule(root, "nope", {}, base=r2["rev"])
    assert e.value.status == 404
    # 코드의 기본으로 — 덮어쓰기를 걷는다
    r3 = save_rule(root, "host_cpu", None, base=r2["rev"])
    assert r3["changed"] and "host_cpu" not in json.loads((root / FILE).read_text(encoding="utf-8"))["rules"]
    assert any(p.name.endswith("-되돌리기전.json") for p in (root / HISTORY_DIR / HISTORY).iterdir())
    assert save_rule(root, "host_cpu", None, base=r3["rev"])["changed"] is False
    # 깨진 파일에는 쓰지 않는다
    (root / FILE).write_text("{ 깨짐", encoding="utf-8")
    with pytest.raises(KmsWriteError) as e:
        save_rule(root, "host_cpu", entry, base=rev_of("{ 깨짐"))
    assert e.value.status == 409 and "깨져" in str(e.value)


def test_적용하지_않은_기준_쓰기(root):
    one = {"name": "디스크 서비스 시간", "value": "10ms", "source": SRC, "origin": "받은 자료", "status": UNVERIFIED, "why": "아직 규칙이 없다"}
    r = save_refs(root, [one], base="")
    data = json.loads((root / FILE).read_text(encoding="utf-8"))
    assert r["changed"] and data["rules"] == {} and data["refs"][0]["id"] == "r1" and data["refs"][0]["name"] == "디스크 서비스 시간"
    assert save_refs(root, [{**one, "id": "r1"}], base=r["rev"])["changed"] is False
    with pytest.raises(KmsWriteError) as e:
        save_refs(root, [{**one, "why": ""}], base=r["rev"])
    assert e.value.status == 400 and e.value.extra["errors"]
    assert save_refs(root, [], base=r["rev"])["changed"] is True
    assert criteria_view(root)["refs"] == [] and criteria_view(root)["editable"] is False


def test_검사_명령(root, capsys):
    assert _main([str(root.parent)]) == 0 and "없음" in capsys.readouterr().out
    put(root, {"rules": {"host_cpu": {"lines": [line("warn", 90), line("bad", 80)]}}})
    assert _main([str(root.parent)]) == 1 and "! host_cpu" in capsys.readouterr().out
    assert _main([]) == 2 and _main([str(root)]) == 2


def test_코드의_기준만_볼_때(root):
    v = criteria_view(None, reason="까닭")
    assert v["connected"] is False and v["editable"] is False and v["reason"] == "까닭" and v["exists"] is False
    assert [r["rule"] for r in v["rules"]] == list(CRITERIA) and v["counts"]["changed"] == 0
    r = {x["rule"]: x for x in v["rules"]}
    assert r["exa_smart_wait"]["kms_only"] and r["exa_smart_wait"]["effective"]["lines"] == [] and r["exachk"]["fixed"]
    assert r["n_sql"]["narrow"] and r["hard_parse"]["keys"] == [{"key": "rate", "label": "초당"}, {"key": "share", "label": "DB Time 몫 %"}]
    assert sum(v["counts"]["by_status"].values()) == sum(len(c.lines) for c in CRITERIA.values())
    assert set(v["counts"]["by_status"]) <= {VERIFIED, UNVERIFIED} and v["origins"][0] == "Oracle 문서"


# ── API — 바꾼 기준은 이 Mac 의 화면에서 온 판정에만 ─────────────────────

@pytest.fixture()
def api(root, monkeypatch):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from starlette.testclient import TestClient
    from app.routers import perf
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", str(root.parent))
    app = FastAPI()
    app.include_router(perf.router)

    def client(host="127.0.0.1", base="http://localhost:8247", **kw):
        return TestClient(app, base_url=base, client=(host, 50000), **kw)
    return client


def test_판정_기준_API(api, root, monkeypatch):
    c = api()
    d = c.get("/api/perf/criteria").json()
    assert d["connected"] and d["editable"] and d["exists"] is False and d["rev"] == "" and len(d["rules"]) == len(CRITERIA)
    body = {"entry": {"lines": [line("warn", 95), line("bad", 99)]}, "base": ""}
    r = c.put("/api/perf/criteria/rule/host_cpu", json=body)
    assert r.status_code == 200 and r.json()["changed"] is True
    rev = r.json()["rev"]
    d = c.get("/api/perf/criteria").json()
    h = next(x for x in d["rules"] if x["rule"] == "host_cpu")
    assert d["rev"] == rev and d["counts"]["changed"] == 1 and h["changed"] and h["override"]["lines"][0]["value"] == 95
    assert h["effective"]["lines"][0]["value"] == 95 and h["code"]["lines"][0]["value"] == 70

    # 판정 — 이 컴퓨터의 화면이면 바꾼 기준, 프록시를 거쳐 온 요청이면 코드의 기준(참고-KMS 의 제목 · 연결도 싣지 않는다)
    s = c.get("/api/perf/bundle/sample?kind=hc").json()["view"]["findings"]
    assert s["criteria"] == {"rev": rev, "kms": True, "changed": ["host_cpu"]} and rules_of({"findings": s})["host_cpu"]["verdict"] == "ok"
    far = c.get("/api/perf/bundle/sample?kind=hc", headers={"X-Forwarded-For": "203.0.113.9"}).json()["view"]["findings"]
    assert far["criteria"] == {"rev": "", "kms": False, "changed": []} and rules_of({"findings": far})["host_cpu"]["verdict"] == "bad"
    d2 = c.get("/api/perf/criteria", headers={"X-Forwarded-For": "203.0.113.9"}).json()
    assert d2["connected"] is False and d2["editable"] is False and d2["counts"]["changed"] == 0 and d2["reason"]
    monkeypatch.setattr(perf_kms.settings, "KMS_SHARE", "on")      # 복사본을 둔 서버(운영 VM) — 어디서 와도 바꾼 기준으로 판정한다
    shared = c.get("/api/perf/bundle/sample?kind=hc", headers={"X-Forwarded-For": "203.0.113.9"}).json()["view"]["findings"]
    assert shared["criteria"] == s["criteria"] and rules_of({"findings": shared})["host_cpu"]["verdict"] == "ok"
    monkeypatch.setattr(perf_kms.settings, "KMS_SHARE", "off")
    # 두 구간 좁히기 · 보고서도 같은 기준
    r = c.put("/api/perf/criteria/rule/n_load", json={"entry": {"lines": [line("warn", 50), line("bad", 60)]}, "base": rev})
    rev = r.json()["rev"]
    nr = c.post("/api/perf/compare", json={"sample": "urgent"}).json()["narrow"]
    load = next(x for x in nr["items"] if x["rule"] == "n_load")
    assert load["criterion"]["changed"] is True and load["verdict"] == "ok"
    far_nr = c.post("/api/perf/compare", json={"sample": "urgent"}, headers={"X-Forwarded-For": "203.0.113.9"}).json()["narrow"]
    assert next(x for x in far_nr["items"] if x["rule"] == "n_load")["verdict"] != "ok"
    r = c.put("/api/perf/criteria/rule/db_cpu", json={"entry": {"lines": [line("warn", 0.001), line("bad", 0.002)]}, "base": rev})
    rev = r.json()["rev"]
    rep = c.post("/api/perf/report", json={"sample": "hc", "options": {"date": "2026-12-06", "include": "pending"}}).json()
    assert rep["success"] and "엔지니어가 정한 기준" in rep["md"] and "＊" in rep["md"]
    far_rep = c.post("/api/perf/report", json={"sample": "hc", "options": {"date": "2026-12-06", "include": "pending"}},
                     headers={"X-Forwarded-For": "203.0.113.9"}).json()
    assert far_rep["success"] and "＊" not in far_rep["md"]

    # 쓰기 — 다른 컴퓨터 · 프록시 · 다른 사이트 · DNS 재바인딩은 403, 틀리면 400, 옛 판은 409
    for client, headers in ((api(host="10.0.0.9"), {}), (c, {"X-Forwarded-For": "203.0.113.9"}), (c, {"Origin": "https://evil.example"}),
                            (api(base="http://evil.example:8247"), {})):
        assert client.put("/api/perf/criteria/rule/host_cpu", json=body, headers=headers).status_code == 403, headers
        assert client.put("/api/perf/criteria/refs", json={"refs": [], "base": rev}, headers=headers).status_code == 403, headers
    r = c.put("/api/perf/criteria/rule/host_cpu", json={"entry": {"lines": [line("warn", "x")]}, "base": rev})
    assert r.status_code == 400 and r.json()["errors"]
    r = c.put("/api/perf/criteria/rule/host_cpu", json={"entry": None, "base": "old"})
    assert r.status_code == 409 and r.json()["conflict"] is True
    assert c.put("/api/perf/criteria/rule/nope", json={"entry": None, "base": rev}).status_code == 404
    one = {"name": "n", "value": "v", "source": SRC, "origin": "받은 자료", "status": UNVERIFIED, "why": "규칙이 없다"}
    assert c.put("/api/perf/criteria/refs", json={"refs": [one], "base": rev}).json()["changed"] is True
    # 폴더가 연결되지 않은 서버(운영 VM) — 코드의 기준만 보이고 쓰지 못한다
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", "")
    d = c.get("/api/perf/criteria").json()
    assert d["connected"] is False and "연결되어 있지 않습니다" in d["reason"] and d["counts"]["changed"] == 0
    assert c.put("/api/perf/criteria/rule/host_cpu", json=body).status_code == 403
    assert c.get("/api/perf/bundle/sample?kind=hc").json()["view"]["findings"]["criteria"]["kms"] is False
