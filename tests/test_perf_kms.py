"""⑥ DB성능관리 › 참고-KMS — 콘텐츠 폴더 읽기 단위 테스트. DB · 서버 없이 돈다. 콘텐츠는 여기서 지어낸다."""
import json

import pytest

from app import perf_kms
from app.perf_kms import build_index, load_doc, load_index, parse_front_matter, sample_doc, sample_index


def _folder(tmp_path, raw, docs=None):
    (tmp_path / "kms.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "docs").mkdir()
    for name, text in (docs or {}).items():
        (tmp_path / "docs" / f"{name}.md").write_text(text, encoding="utf-8")
    return tmp_path


RAW = {
    "generated": "2026-01-01",
    "uses": [
        {"id": "a", "area": "analyze", "name": "읽기", "state": "done", "how": "모양", "link": "/perf?sub=analyze"},
        {"id": "b", "area": "findings", "name": "규칙", "state": "plan"},
        {"id": "c", "area": "sql", "name": "튜닝", "state": "later"},
    ],
    "materials": [
        {"id": "m1", "name": "리포트 묶음", "group": "최근 자료/한 벌", "uses": [{"use": "a", "what": "표본"}, {"use": "b", "what": "기준"}]},
        {"id": "m2", "name": "교육 자료", "group": "교육", "uses": [{"use": "c", "what": "패턴"}]},
        {"id": "m3", "name": "옛 초안", "group": "교육", "unused": "중복"},
    ],
}
DOC = "---\ntitle: 기준 후보\nkind: 판정 기준\nsources: m1, m2\nuse: b\nbasis: 2025\nverified: 미검증\n---\n# 기준 후보\n\n본문\n"


def test_머리말과_본문을_나눈다():
    meta, body = parse_front_matter(DOC)
    assert meta["title"] == "기준 후보" and meta["sources"] == "m1, m2" and body.startswith("# 기준 후보")
    assert parse_front_matter("머리말 없는 글") == ({}, "머리말 없는 글")
    assert parse_front_matter("---\n닫히지 않은 머리말")[0] == {}


def test_자료의_상태는_걸린_쓰임_중_가장_앞선_것(tmp_path):
    ix = load_index(_folder(tmp_path, RAW, {"기준": DOC}))
    by = {m["id"]: m for m in ix["materials"]}
    assert by["m1"]["state"] == "done"          # 반영됨(a)과 예정(b)에 걸렸으면 반영됨
    assert by["m2"]["state"] == "later" and by["m3"]["state"] == "none" and by["m3"]["unused"] == "중복"
    assert ix["summary"]["by_state"] == {"done": 1, "next": 0, "plan": 0, "later": 1, "none": 1}
    assert ix["summary"]["groups"] == {"최근 자료": 1, "교육": 2}
    use = {u["id"]: u for u in ix["uses"]}
    assert [x["id"] for x in use["a"]["materials"]] == ["m1"] and use["b"]["docs"] == ["기준"]
    assert ix["docs"][0]["sources"] == ["m1", "m2"] and ix["problems"] == [] and ix["connected"] and not ix["sample"]


def test_어긋난_곳은_버리지_않고_알린다(tmp_path):
    raw = json.loads(json.dumps(RAW))
    raw["materials"][0]["uses"].append({"use": "없는쓰임", "what": "?"})
    doc = DOC.replace("sources: m1, m2", "sources: m1, m9").replace("use: b", "use: z").replace("verified: 미검증", "verified: 아마도")
    ix = load_index(_folder(tmp_path, raw, {"기준": doc}))
    text = " / ".join(ix["problems"])
    assert "없는쓰임" in text and "m9" in text and "z" in text and "아마도" in text
    assert len(ix["materials"][0]["uses"]) == 2      # 어긋난 연결만 빠지고 자료는 남는다


def test_문서는_폴더_안의_이름과_같은_것만(tmp_path):
    root = _folder(tmp_path, RAW, {"기준": DOC})
    (tmp_path / "밖.md").write_text("# 밖", encoding="utf-8")
    d = load_doc(root, "기준")
    assert d["title"] == "기준 후보" and d["content"].startswith("# 기준 후보") and d["verified"] == "미검증"
    for bad in ("../밖", "..", "기준/../기준", "없는문서", "a" * 200, ""):
        assert load_doc(root, bad) is None


def test_깨진_색인은_그렇다고_말한다(tmp_path):
    (tmp_path / "kms.json").write_text("{ 깨짐", encoding="utf-8")
    with pytest.raises(ValueError, match="kms.json"):
        load_index(tmp_path)


def test_설정이_없으면_연결되지_않음(tmp_path, monkeypatch):
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", "")
    assert perf_kms.kms_dir() is None
    monkeypatch.setattr(perf_kms.settings, "KMS_DIR", str(tmp_path))          # 폴더는 있는데 kms.json 이 없다
    assert perf_kms.kms_dir() is None
    _folder(tmp_path, RAW)
    assert perf_kms.kms_dir() == tmp_path


def test_표본은_지어낸_것이고_어긋남이_없다():
    ix = sample_index()
    assert ix["sample"] and ix["problems"] == [] and ix["summary"]["materials"] == 6
    assert all(m["name"].startswith("표본") for m in ix["materials"])
    assert sample_doc(ix["docs"][0]["id"])["content"] and sample_doc("없음") is None


def test_모르는_상태와_영역은_기본값으로():
    ix = build_index({"uses": [{"id": "x", "name": "자리", "state": "???", "area": "???"}, {"name": "id 없음"}], "materials": [{"id": "m"}]}, [])
    assert ix["uses"][0]["state"] == "plan" and ix["uses"][0]["area"] == "kms" and len(ix["uses"]) == 1
    assert len(ix["problems"]) == 2 and ix["materials"] == []
