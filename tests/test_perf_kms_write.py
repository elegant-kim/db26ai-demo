"""⑥ 참고-KMS — 앱에서 쓰고 고치기(2026-12-04). 지어낸 라이브러리를 tmp 폴더에 만들어 쓴다 — 실제 라이브러리는 건드리지 않는다."""
import json
import warnings

import pytest
from fastapi import FastAPI

from app import perf_kms
from app.perf_kms import (
    HISTORY_DIR,
    KmsWriteError,
    _dump_terms,
    create_entry,
    create_term,
    delete_entry,
    delete_term,
    entry,
    index,
    load_library,
    parse_front_matter,
    rev_of,
    sql_blocks,
    update_entry,
    update_term,
)

TREE = {"title": "시험", "topics": [
    {"code": "wait", "name": "대기", "children": [{"code": "wait-io", "name": "I/O"}, {"code": "wait-lock", "name": "락"}]},
    {"code": "sql", "name": "SQL", "children": [{"code": "sql-plan", "name": "계획"}]},
]}
FULL = {"title": "db file sequential read", "kind": "사전", "topic": "wait-io", "summary": "단일 블록 읽기 대기.",
        "tags": ["single block", "인덱스"], "basis": "11g~19c 공통", "needs": "", "related": [], "body": "## 뜻\n\n블록 하나를 읽는다."}


@pytest.fixture()
def root(tmp_path):
    r = tmp_path / "library"
    (r / "entries").mkdir(parents=True)
    (r / "terms").mkdir()
    (r / "library.json").write_text(json.dumps(TREE, ensure_ascii=False), encoding="utf-8")
    return r


def lib(root):
    return load_library(root)


def test_새_항목은_코드를_정하고_손으로_쓴_것과_같은_형식으로_쓴다(root):
    r = create_entry(root, FULL)
    assert r["code"] == "WAIT-IO-01"
    text = (root / "entries" / "wait-io" / "WAIT-IO-01.md").read_text(encoding="utf-8")
    assert text == ("---\ncode: WAIT-IO-01\ntitle: db file sequential read\nkind: 사전\ntopic: wait-io\nsummary: 단일 블록 읽기 대기.\n"
                    "tags: [single block, 인덱스]\nbasis: 11g~19c 공통\nneeds:\nrelated: []\n---\n\n## 뜻\n\n블록 하나를 읽는다.\n")
    assert r["rev"] == rev_of(text)
    L = lib(root)
    assert L["problems"] == [] and L["entries"]["WAIT-IO-01"]["tags"] == ["single block", "인덱스"]
    # 다음 번호 — 손으로 넣은 파일 · 지운 항목의 코드(_지난판 에 남은 것)는 건너뛴다
    (root / "entries" / "wait-io" / "WAIT-IO-07.md").write_text(perf_kms.render_entry({**FULL, "code": "WAIT-IO-07"}, "본문"), encoding="utf-8")
    assert create_entry(root, FULL)["code"] == "WAIT-IO-08"
    (root / HISTORY_DIR / "WAIT-IO-09").mkdir(parents=True)
    assert create_entry(root, {**FULL, "related": ["WAIT-IO-01", "WAIT-IO-01", "wait-io-01"]})["code"] == "WAIT-IO-10"
    assert lib(root)["entries"]["WAIT-IO-10"]["related"] == ["WAIT-IO-01"]       # 겹친 연결은 한 번만
    assert create_entry(root, {**FULL, "topic": "sql-plan"})["code"] == "SQL-PLAN-01"


def test_값이_틀리면_한_번에_다_알려_준다(root):
    with pytest.raises(KmsWriteError) as e:
        create_entry(root, {**FULL, "title": " ", "kind": "논문", "topic": "wait", "related": ["NOPE-01"], "summary": "", "basis": ""})
    assert e.value.status == 400
    msg = str(e.value)
    for want in ("제목이 비었습니다", "종류는", "주제를 고르세요", "NOPE-01", "요약 · 기준 버전이 비었습니다"):
        assert want in msg, want
    assert not list((root / "entries").rglob("*.md"))            # 아무것도 쓰지 않았다
    # 머리말 값은 한 줄 — 줄바꿈은 띄어쓰기가 되고, 목록 값 안의 쉼표 · 대괄호는 나눔이다
    code = create_entry(root, {**FULL, "title": "둘째\n줄", "tags": ["a, b", "[c]", "A"]})["code"]
    e2 = lib(root)["entries"][code]
    assert e2["title"] == "둘째 줄" and e2["tags"] == ["a", "b", "c"]


def test_초안은_비어_있어도_되고_어긋남으로_치지_않는다(root):
    code = create_entry(root, {"title": "AWR 에서 본 것 메모", "kind": "개념", "topic": "wait-io", "draft": True, "body": ""})["code"]
    text = (root / "entries" / "wait-io" / f"{code}.md").read_text(encoding="utf-8")
    assert "status: 초안" in text and text.endswith("---\n")
    L = lib(root)
    assert L["problems"] == [] and L["entries"][code]["draft"] is True and index(L)["summary"]["drafts"] == 1
    # 정식으로 올리면 요약 · 기준 버전 · 본문이 있어야 한다
    rev = L["entries"][code]["rev"]
    with pytest.raises(KmsWriteError, match="본문"):
        update_entry(root, code, {"title": "x", "kind": "개념", "topic": "wait-io", "summary": "s", "basis": "19c"}, rev)
    update_entry(root, code, {**FULL, "kind": "개념"}, rev)
    assert "status:" not in (root / "entries" / "wait-io" / f"{code}.md").read_text(encoding="utf-8")
    assert index(lib(root))["summary"]["drafts"] == 0


def test_고치기는_연_판을_보고_옛_글을_남긴다(root):
    code = create_entry(root, FULL)["code"]
    L = lib(root)
    rev = entry(L, code)["rev"]
    # 고친 게 없으면 쓰지 않는다
    assert update_entry(root, code, FULL, rev)["changed"] is False
    assert not (root / HISTORY_DIR).exists()
    r = update_entry(root, code, {**FULL, "summary": "고친 요약"}, rev)
    assert r["changed"] and r["rev"] != rev
    kept = list((root / HISTORY_DIR / code).glob("*-고치기전.md"))
    assert len(kept) == 1 and "단일 블록 읽기 대기." in kept[0].read_text(encoding="utf-8")
    # 그사이 바뀌었으면(옛 판으로 저장) 409 — force 면 쓰고 그 글도 남긴다
    with pytest.raises(KmsWriteError) as e:
        update_entry(root, code, {**FULL, "summary": "또"}, rev)
    assert e.value.status == 409 and e.value.extra == {"conflict": True}
    update_entry(root, code, {**FULL, "summary": "또"}, rev, force=True)
    assert len(list((root / HISTORY_DIR / code).glob("*.md"))) == 2
    # 주제를 바꾸면 파일이 옮겨 가고 코드는 그대로다
    rev = entry(lib(root), code)["rev"]
    update_entry(root, code, {**FULL, "topic": "wait-lock"}, rev)
    assert not (root / "entries" / "wait-io" / f"{code}.md").exists()
    assert lib(root)["entries"][code]["topic"] == "wait-lock" and lib(root)["problems"] == []
    with pytest.raises(KmsWriteError) as e:
        update_entry(root, "NOPE-01", FULL, "x")
    assert e.value.status == 404


def test_이_앱이_모르는_머리말과_손으로_쓴_모양은_그대로_둔다(root):
    p = root / "entries" / "wait-io" / "WAIT-IO-01.md"
    p.parent.mkdir()
    hand = "---\ncode: WAIT-IO-01\ntitle: t\nkind: 사전\ntopic: wait-io\nsummary: s\ntags: [a,b]\nbasis: 19c\nneeds: \nrelated: []\nowner: 나\n---\n\n본문\n"
    p.write_text(hand, encoding="utf-8")
    rev = rev_of(hand)
    same = {"title": "t", "kind": "사전", "topic": "wait-io", "summary": "s", "tags": ["a", "b"], "basis": "19c", "body": "본문"}
    assert update_entry(root, "WAIT-IO-01", same, rev)["changed"] is False     # `needs: ` 끝 빈칸 · `[a,b]` 는 고친 것이 아니다
    update_entry(root, "WAIT-IO-01", {**same, "summary": "s2"}, rev)
    meta, body = parse_front_matter(p.read_text(encoding="utf-8"))
    assert meta["owner"] == "나" and meta["summary"] == "s2" and body == "본문\n"


def test_지우기는_글을_남기고_가리키던_연결을_걷는다(root):
    a = create_entry(root, FULL)["code"]
    b = create_entry(root, {**FULL, "title": "둘", "related": [a], "body": "B 본문 — 그대로 남아야 한다."})["code"]
    create_term(root, {"term": "single block read", "def": "블록 하나", "topic": "wait-io", "see": [a, b]})
    d = entry(lib(root), a)
    assert d["linked_from"] == [b] and d["term_refs"] == 1
    with pytest.raises(KmsWriteError):
        delete_entry(root, a, "옛판")
    r = delete_entry(root, a, d["rev"])
    assert r == {"code": a, "unlinked": [b], "terms_unlinked": ["single block read"]}
    L = lib(root)
    assert a not in L["entries"] and L["problems"] == []
    assert L["entries"][b]["related"] == [] and "B 본문 — 그대로 남아야 한다." in L["entries"][b]["body"]
    assert L["terms"][0]["see"] == [b]
    assert list((root / HISTORY_DIR / a).glob("*-지우기전.md")) and list((root / HISTORY_DIR / b).glob("*-연결정리전.md"))
    assert create_entry(root, FULL)["code"] == "WAIT-IO-03"                    # 지운 코드는 다시 쓰지 않는다


def test_용어를_더하고_고치고_지운다(root):
    (root / "terms" / "wait.json").write_text('[\n  { "term": "대기 이벤트", "aliases": [], "def": "기다린 이유", "topic": "wait-io", "see": [] }\n]\n',
                                              encoding="utf-8")
    (root / "terms" / "sql.json").write_text('[\n  {"term": "PHV", "aliases": [], "def": "계획 번호", "topic": "sql-plan", "see": []}\n]\n', encoding="utf-8")
    # 같은 위 단계 주제(wait)의 용어가 있는 파일로 간다 · 그 파일의 띄어 쓴 모양 그대로
    r = create_term(root, {"term": "ITL", "aliases": ["interested transaction list", "itl", ""], "def": "블록 머리의\n자리", "topic": "wait-lock"})
    assert r["file"] == "wait.json"
    raw = (root / "terms" / "wait.json").read_text(encoding="utf-8")
    assert raw.splitlines()[2] == '  { "term": "ITL", "aliases": ["interested transaction list"], "def": "블록 머리의 자리", "topic": "wait-lock", "see": [] }'
    assert create_term(root, {"term": "새말", "def": "뜻"})["file"] == "추가.json"           # 주제가 없으면
    with pytest.raises(KmsWriteError, match="이미 있는 용어"):
        create_term(root, {"term": "itl", "def": "겹침"})
    t = next(x for x in lib(root)["terms"] if x["term"] == "ITL")
    update_term(root, "ITL", {"term": "ITL", "aliases": [], "def": "고친 뜻", "topic": "wait-lock"}, t["rev"])
    with pytest.raises(KmsWriteError) as e:
        update_term(root, "ITL", {"term": "ITL", "def": "옛 판으로"}, t["rev"])
    assert e.value.status == 409
    t = next(x for x in lib(root)["terms"] if x["term"] == "ITL")
    update_term(root, "ITL", {"term": "ITL 슬롯", "def": "고친 뜻", "topic": "wait-lock"}, t["rev"])     # 이름 바꾸기
    names = [x["term"] for x in lib(root)["terms"]]
    assert "ITL 슬롯" in names and "ITL" not in names
    t = next(x for x in lib(root)["terms"] if x["term"] == "ITL 슬롯")
    delete_term(root, "itl 슬롯", t["rev"])
    assert [x["term"] for x in lib(root)["terms"]] == ["PHV", "대기 이벤트", "새말"] and lib(root)["problems"] == []
    assert len(list((root / HISTORY_DIR / "_용어" / "wait").glob("*.json"))) == 3         # 고치기 둘 · 지우기 하나(같은 초여도 덮지 않는다) — 더하기는 남기지 않는다
    with pytest.raises(KmsWriteError) as e:
        delete_term(root, "없는말", "")
    assert e.value.status == 404


def test_깨진_용어_파일에는_쓰지_않는다(root):
    (root / "terms" / "wait.json").write_text('[\n  {"term": "대기 이벤트", "def": "뜻", "topic": "wait-io"}\n]\n', encoding="utf-8")
    t = lib(root)["terms"][0]
    (root / "terms" / "wait.json").write_text('[{"term": "대기 이벤트", "def": "뜻", "topic": "wait-io"}, {깨짐', encoding="utf-8")
    perf_kms._cache["sig"] = None
    with pytest.raises(KmsWriteError) as e:
        update_term(root, "대기 이벤트", {"term": "대기 이벤트", "def": "새 뜻"}, t["rev"])
    assert e.value.status in (404, 409)
    assert (root / "terms" / "wait.json").read_text(encoding="utf-8").endswith("{깨짐")


def test_용어_파일은_고친_줄만_바꾸고_손으로_묶은_빈_줄은_둔다(root):
    raw = ('[\n  { "term": "SGA", "aliases": [], "def": "공유 메모리", "topic": "wait-io", "see": [] },\n\n'
           '  {"term": "ITL", "aliases": [], "def": "자리", "topic": "wait-lock", "see": []},\n'
           '  { "term": "TX", "aliases": [], "def": "행 락", "topic": "wait-lock", "see": [] }\n]\n')
    f = root / "terms" / "mix.json"
    f.write_text(raw, encoding="utf-8")
    ts = {t["term"]: t for t in lib(root)["terms"]}
    update_term(root, "ITL", {"term": "ITL", "def": "블록 머리의 자리", "topic": "wait-lock"}, ts["ITL"]["rev"])
    lines = f.read_text(encoding="utf-8").split("\n")
    assert lines[2] == "" and lines[3] == '  {"term": "ITL", "aliases": [], "def": "블록 머리의 자리", "topic": "wait-lock", "see": []},'
    delete_term(root, "TX", ts["TX"]["rev"])                       # 마지막 줄을 지우면 그 앞 줄의 쉼표가 빠진다
    create_term(root, {"term": "PGA", "def": "프로세스 메모리", "topic": "wait-io"})
    out = f.read_text(encoding="utf-8")
    assert out == ('[\n  { "term": "SGA", "aliases": [], "def": "공유 메모리", "topic": "wait-io", "see": [] },\n\n'
                   '  {"term": "ITL", "aliases": [], "def": "블록 머리의 자리", "topic": "wait-lock", "see": []},\n'
                   '  {"term": "PGA", "aliases": [], "def": "프로세스 메모리", "topic": "wait-io", "see": []}\n]\n')
    assert [t["term"] for t in lib(root)["terms"]] == ["ITL", "PGA", "SGA"] and lib(root)["problems"] == []


def test_용어_파일은_원래_모양으로_다시_쓴다():
    for raw in ('[\n  {"term": "a", "aliases": [], "def": "b", "topic": "", "see": []},\n  {"term": "c", "aliases": ["d"], "def": "e", "topic": "x", "see": ["X-01"]}\n]\n',
                '[\n  { "term": "a", "aliases": [], "def": "b", "topic": "", "see": [] },\n  { "term": "한글", "aliases": [], "def": "뜻", "topic": "", "see": [] }\n]\n'):
        assert _dump_terms(json.loads(raw), raw) == raw
    assert _dump_terms([], "") == "[]\n"


def test_SQL_블록은_SELECT_와_WITH_만_검사한다():
    body = ("```sql\n-- 주석\nSELECT * FROM v$session WHERE sid = &sid AND name = 'a&b';\n```\n\n"
            "```sql\nWITH x AS (SELECT 1 FROM dual) SELECT * FROM x\n/\n```\n\n"
            "```sql\nALTER SYSTEM KILL SESSION '&sid,&serial';\n```\n\n```bash\nls\n```\n")
    bs = sql_blocks(body)
    assert [(b["no"], b["check"]) for b in bs] == [(1, True), (2, True), (3, False)]
    assert bs[0]["sql"] == "SELECT * FROM v$session WHERE sid = 1 AND name = 'a&b'"
    assert bs[1]["sql"].endswith("SELECT * FROM x") and bs[2]["status"] == "skip" and "sql" not in bs[2]


# ── API — 이 Mac 의 브라우저에서만 쓴다 ────────────────────────────────────────────────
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


def test_쓰기_API_는_이_컴퓨터의_페이지에서만(api, root, monkeypatch):
    c = api()
    r = c.post("/api/perf/kms/entry", json=FULL)
    assert r.status_code == 200 and r.json()["code"] == "WAIT-IO-01"
    ix = c.get("/api/perf/kms").json()
    assert ix["editable"] is True and ix["summary"]["entries"] == 1
    assert c.get("/api/perf/kms?sample=1").json()["editable"] is False
    # 다른 컴퓨터 · 프록시 · 다른 사이트(Origin) · 이 컴퓨터 이름이 아닌 주소(DNS 재바인딩)
    for client, headers in ((api(host="10.0.0.9"), {}), (c, {"X-Forwarded-For": "203.0.113.9"}),
                            (c, {"Origin": "https://evil.example"}), (api(base="http://evil.example:8247"), {})):
        r = client.post("/api/perf/kms/entry", json=FULL, headers=headers)
        assert r.status_code == 403, headers
    assert c.post("/api/perf/kms/entry", json=FULL, headers={"Origin": "http://localhost:5175"}).status_code == 200   # 개발 서버(vite)
    # 값이 틀리면 400 + 틀린 것 목록, 옛 판이면 409 + conflict
    r = c.post("/api/perf/kms/entry", json={**FULL, "kind": "논문"})
    assert r.status_code == 400 and r.json()["errors"]
    d = c.get("/api/perf/kms/entry/WAIT-IO-01").json()
    assert c.put("/api/perf/kms/entry/WAIT-IO-01", json={**FULL, "summary": "고침", "base": d["rev"]}).json()["changed"] is True
    r = c.put("/api/perf/kms/entry/WAIT-IO-01", json={**FULL, "summary": "또", "base": d["rev"]})
    assert r.status_code == 409 and r.json()["conflict"] is True
    assert c.delete("/api/perf/kms/entry/WAIT-IO-01", params={"base": "x"}).status_code == 409
    d = c.get("/api/perf/kms/entry/WAIT-IO-01").json()
    assert c.delete("/api/perf/kms/entry/WAIT-IO-01", params={"base": d["rev"]}).status_code == 200
    assert c.get("/api/perf/kms/entry/WAIT-IO-01").status_code == 404
    # 용어
    assert c.post("/api/perf/kms/term", json={"term": "ITL", "def": "뜻", "aliases": ["itl slot"]}).status_code == 200
    t = c.get("/api/perf/kms").json()["terms"][0]
    assert c.put("/api/perf/kms/term", json={"original": "ITL", "term": "ITL", "def": "새 뜻", "base": t["rev"]}).status_code == 200
    assert c.delete("/api/perf/kms/term", params={"term": "ITL", "base": t["rev"]}).status_code == 409
    # 폴더가 연결되지 않은 서버(운영 VM)
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", "")
    assert c.post("/api/perf/kms/entry", json=FULL).status_code == 403
    assert c.post("/api/perf/kms/check-sql", json={"body": "```sql\nSELECT 1 FROM dual\n```"}).status_code == 403


def test_복사본을_둔_서버는_누구에게나_읽기만(api, monkeypatch):
    """KMS_SHARE=on(운영 VM) — 프록시를 거쳐 온 요청도 읽고, 고치기는 그 서버 안에서 와도 거부한다(고치는 곳은 Mac 하나)."""
    from app.routers import perf
    c, far = api(), {"X-Forwarded-For": "203.0.113.9"}
    assert c.post("/api/perf/kms/entry", json=FULL).status_code == 200
    assert c.get("/api/perf/kms", headers=far).json()["connected"] is False          # 설정이 없으면 닫혀 있다
    monkeypatch.setattr(perf.settings, "KMS_SHARE", "on")
    for client, headers in ((c, far), (api(host="203.0.113.9", base="https://demo.example"), {}), (c, {})):
        ix = client.get("/api/perf/kms", headers=headers).json()
        assert ix["connected"] is True and ix["editable"] is False and ix["summary"]["entries"] == 1
        assert client.get("/api/perf/kms/entry/WAIT-IO-01", headers=headers).json()["body"]
        assert client.get("/api/perf/kms/search?q=ITL", headers=headers).json()["connected"] is True
        cr = client.get("/api/perf/criteria", headers=headers).json()
        assert cr["connected"] is True and cr["editable"] is False
        for r in (client.post("/api/perf/kms/entry", json=FULL, headers=headers), client.delete("/api/perf/kms/entry/WAIT-IO-01", headers=headers),
                  client.put("/api/perf/criteria/refs", json={"refs": []}, headers=headers), client.post("/api/perf/kms/check-sql", json={"body": "x"}, headers=headers)):
            assert r.status_code == 403 and "복사본" in r.json()["error"]


def test_SQL_검사는_DB_가_없으면_하지_않았다고_답한다(api, monkeypatch):
    from app import database
    monkeypatch.setattr(database, "pool", None)
    r = api().post("/api/perf/kms/check-sql", json={"body": "```sql\nSELECT 1 FROM dual;\n```\n```sql\nDROP TABLE x;\n```"}).json()
    assert r["checked"] is False and "닿지 않아" in r["reason"]
    assert [b["status"] for b in r["blocks"]] == ["unchecked", "skip"] and "sql" not in r["blocks"][0]
    r = api().post("/api/perf/kms/check-sql", json={"body": "SQL 블록이 없는 글"}).json()
    assert r["checked"] is True and r["blocks"] == []
