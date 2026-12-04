"""⑥ DB성능관리 › 참고-KMS — 지식 라이브러리 읽기 단위 테스트. DB · 서버 없이 돈다. 콘텐츠는 여기서 지어낸다."""
import json

import pytest

from app import perf_kms
from app.perf_kms import (
    KINDS,
    build_library,
    entry,
    index,
    load_library,
    parse_front_matter,
    sample_library,
    search,
)

TREE = {"title": "시험", "topics": [
    {"code": "wait", "name": "대기", "children": [{"code": "wait-io", "name": "I/O"}, {"code": "wait-lock", "name": "락"}]},
    {"code": "solo", "name": "혼자"},      # 아래 단계가 없으면 그 자체가 맨 아래다
]}


def md(code, topic="wait-io", kind="사전", title="제목", body="본문이다.", **extra):
    head = {"code": code, "title": title, "kind": kind, "topic": topic, "summary": "요약", "basis": "19c", **extra}
    return "---\n" + "\n".join(f"{k}: {v}" for k, v in head.items()) + "\n---\n\n" + body + "\n"


def lib_of(*texts, terms=None):
    return build_library(TREE, [(f"entries/x/{t.split('code: ')[1].split()[0]}.md", t, "2026-01-02") for t in texts],
                         [("t.json", terms or [])])


def test_머리말과_본문을_나눈다():
    meta, body = parse_front_matter("---\ncode: A-01\ntags: [a, b]\n---\n\n# 본문\n글")
    assert meta == {"code": "A-01", "tags": "[a, b]"} and body == "# 본문\n글"
    assert parse_front_matter("머리말 없음") == ({}, "머리말 없음")


def test_주제_트리에_건수를_센다():
    lib = lib_of(md("WAIT-IO-01"), md("WAIT-IO-02"), md("WAIT-LOCK-01", topic="wait-lock"), md("SOLO-01", topic="solo", kind="개념"))
    ix = index(lib)
    assert lib["problems"] == [] and ix["summary"]["entries"] == 4
    wait, solo = ix["topics"]
    assert wait["count"] == 3 and [c["count"] for c in wait["children"]] == [2, 1] and solo["count"] == 1
    assert {k["name"]: k["count"] for k in ix["kinds"]} == {**{k: 0 for k in KINDS}, "사전": 3, "개념": 1}
    assert "body" not in ix["entries"][0]          # 목록에는 본문을 싣지 않는다
    # 목록은 주제 트리 순서다 — 코드 알파벳순이면 SOLO-01 이 맨 앞에 온다
    assert [e["code"] for e in ix["entries"]] == ["WAIT-IO-01", "WAIT-IO-02", "WAIT-LOCK-01", "SOLO-01"]


def test_어긋난_것은_버리지_않고_알려_준다():
    lib = lib_of(md("WAIT-IO-01", related="[WAIT-IO-09]"), md("WAIT-IO-01"), md("X-01", topic="wait"), md("Y-01", kind="논문"),
                 "머리말 없는 글 code: Z-01 ", md("bad code"),
                 terms=[{"term": "ITL", "def": "뜻"}, {"term": "itl", "def": "겹침"}, {"term": "빈", "def": ""},
                        {"term": "T", "def": "뜻", "topic": "없는주제", "see": ["NOPE-01"]}])
    p = "\n".join(lib["problems"])
    for want in ("코드가 겹친다(WAIT-IO-01)", "없는 주제 'wait'", "모르는 종류 '논문'", "머리말", "모양이 다르다",
                 "없는 항목을 가리킨다 — WAIT-IO-09", "용어가 겹친다(itl)", "뜻이 비었다", "없는 주제 '없는주제'", "NOPE-01"):
        assert want in p, want
    assert set(lib["entries"]) == {"WAIT-IO-01", "Y-01"} and lib["entries"]["WAIT-IO-01"]["related"] == []
    assert [t["term"] for t in lib["terms"]] == ["ITL", "T"] and lib["terms"][1]["see"] == []


def test_항목_한_건에_같이_볼_항목과_나오는_용어가_붙는다():
    lib = lib_of(md("WAIT-IO-01", body="PGA 가 아니라 UPGAS 다. 버퍼 캐시를 본다.", related="[WAIT-IO-02]"), md("WAIT-IO-02", title="둘"),
                 md("WAIT-LOCK-01", topic="wait-lock", related="[WAIT-IO-01]"),
                 terms=[{"term": "PGA", "def": "프로세스 메모리"}, {"term": "SGA", "def": "공유 메모리"},
                        {"term": "buffer cache", "aliases": ["버퍼 캐시"], "def": "블록을 담는 곳"}, {"term": "제목", "def": "자기 제목은 뺀다"}])
    e = entry(lib, "WAIT-IO-01")
    assert [r["code"] for r in e["related"]] == ["WAIT-IO-02", "WAIT-LOCK-01"]      # 나를 가리키는 항목도 온다
    assert [t["term"] for t in e["terms"]] == ["PGA", "buffer cache"]             # 글에 나오는 순서. 영문은 낱말 경계로 — SGA 는 없고 UPGAS 에 속지 않는다
    assert entry(lib, "없는-01") is None and entry(lib, "../library") is None
    # 대문자 약어는 대문자 그대로만 — "for Rds"(읽기)에 RDS(Reliable Datagram Sockets)가 붙지 않는다. 소문자가 섞인 용어는 대소문자를 가리지 않는다
    rds = [{"term": "RDS", "def": "Reliable Datagram Sockets"}, {"term": "DB Time", "def": "DB 안에서 쓴 시간"}]
    assert entry(lib_of(md("WAIT-IO-01", body="Est %DBtime for Rds. db time 을 본다."), terms=rds), "WAIT-IO-01")["terms"] == [{"term": "DB Time", "def": "DB 안에서 쓴 시간"}]
    assert [t["term"] for t in entry(lib_of(md("WAIT-IO-01", body="인터커넥트는 RDS 로 묶는다."), terms=rds), "WAIT-IO-01")["terms"]] == ["RDS"]


def test_찾기는_낱말_모두가_들어_있는_것만_제목이_위로():
    lib = lib_of(md("WAIT-IO-01", title="db file sequential read", body="인덱스로 한 블록씩 읽는다."),
                 md("WAIT-IO-02", title="direct path read", body="db file sequential read 와 달리 버퍼 캐시를 거치지 않는다."),
                 md("WAIT-LOCK-01", topic="wait-lock", title="enq: TX", body="행 락.", tags="[row lock, 블로킹]"),
                 terms=[{"term": "ITL", "aliases": ["interested transaction list"], "def": "블록 머리의 트랜잭션 자리"}])
    r = search(lib, "SEQUENTIAL")
    assert [e["code"] for e in r["entries"]] == ["WAIT-IO-01", "WAIT-IO-02"] and r["entries"][1]["where"] == "body"
    assert "sequential read 와 달리" in r["entries"][1]["snippet"] and r["entries"][0]["snippet"] == ""
    assert [e["code"] for e in search(lib, "sequential 버퍼")["entries"]] == ["WAIT-IO-02"]      # 둘 다 들어 있는 것만
    assert [e["code"] for e in search(lib, "블로킹")["entries"]] == ["WAIT-LOCK-01"]
    assert search(lib, "sequential 블로킹")["entries"] == [] and search(lib, "  ")["entries"] == []
    assert [t["term"] for t in search(lib, "transaction")["terms"]] == ["ITL"]


def test_폴더에서_읽고_파일이_바뀌면_다시_읽는다(tmp_path, monkeypatch):
    root = tmp_path / "library"
    (root / "entries" / "wait-io").mkdir(parents=True)
    (root / "terms").mkdir()
    (root / "library.json").write_text(json.dumps(TREE, ensure_ascii=False), encoding="utf-8")
    (root / "entries" / "wait-io" / "WAIT-IO-01.md").write_text(md("WAIT-IO-01"), encoding="utf-8")
    (root / "entries" / "wait-io" / "_메모.md").write_text("밑줄로 시작하는 파일은 항목이 아니다", encoding="utf-8")
    (root / "terms" / "a.json").write_text(json.dumps([{"term": "ITL", "def": "뜻"}]), encoding="utf-8")
    lib = load_library(root)
    assert set(lib["entries"]) == {"WAIT-IO-01"} and len(lib["terms"]) == 1 and lib["problems"] == []
    assert load_library(root) is lib                                   # 바뀐 게 없으면 읽어 둔 것
    (root / "entries" / "wait-io" / "WAIT-IO-02.md").write_text(md("WAIT-IO-02"), encoding="utf-8")
    assert set(load_library(root)["entries"]) == {"WAIT-IO-01", "WAIT-IO-02"}
    (root / "terms" / "b.json").write_text("{깨진", encoding="utf-8")
    assert any("b.json" in p for p in load_library(root)["problems"])  # 깨진 용어 파일 하나가 전체를 막지 않는다

    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", str(tmp_path))
    assert perf_kms.kms_dir() == root
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", str(tmp_path / "없음"))
    assert perf_kms.kms_dir() is None
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", "")
    assert perf_kms.kms_dir() is None
    (root / "library.json").write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        load_library(root)


def test_표본은_어긋남_없이_읽힌다():
    lib = sample_library()
    assert lib["sample"] and lib["problems"] == [] and len(lib["entries"]) >= 4 and len(lib["terms"]) >= 4
    assert all(e["related"] == [r for r in e["related"] if r in lib["entries"]] for e in lib["entries"].values())
