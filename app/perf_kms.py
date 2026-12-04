"""⑥ DB성능관리 › 참고-KMS — 저장소 밖 콘텐츠 폴더 읽기 (2026-12-04).

참고 자료가 앱의 어디에 쓰이는지(자료 ↔ 쓰임)와 지식 문서를 보여 준다. **콘텐츠는 저장소에 없다** —
`KMS_DIR` 이 가리키는 폴더에서 읽는다(설계서 07 §4 · §10). 폴더가 없으면 "연결되지 않았다" 와 지어낸 표본만 보인다.
DB · LLM 을 쓰지 않는다 — DB 가 꺼져 있어도 읽힌다.

콘텐츠 폴더의 모양:
    kms.json      {"generated": "...", "uses": [...], "materials": [...]}
    docs/*.md     머리말(--- … ---)에 title · kind · sources · basis · verified, 그 아래 본문(Markdown)

    use      = 앱의 한 자리(화면 · 읽기 · 규칙 · 보고서 틀). {id, area, name, state, how, link?, basis?, verified?}
    material = 받은 자료 한 건. {id, name, group, where?, status?, basis?, note?, marks?[], uses: [{use, what}], unused?}

읽으면서 찾은 어긋남(없는 쓰임을 가리키는 자료, 없는 자료를 출처로 든 문서)은 버리지 않고 `problems` 로 돌려준다 — 화면에 그대로 보인다.
"""
import json
import logging
import os
import re
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

# 쓰임의 상태 — 앞에 있을수록 "더 반영됐다". 자료의 상태는 그 자료가 걸린 쓰임 중 가장 앞선 것이다.
STATES = ["done", "next", "plan", "later"]
STATE_LABEL = {"done": "반영됨", "next": "다음 단계", "plan": "예정", "later": "미룸", "none": "쓰지 않음"}
# 서브탭 id — web/src/lib/perf.ts 의 PERF_TABS 와 같다
AREAS = ["collect", "analyze", "findings", "report", "kms", "sql"]
VERIFIED = ["검증됨", "옛 자료 기준", "미검증"]
MAX_DOC_BYTES = 512 * 1024
_DOC_ID = re.compile(r"^[\w가-힣.\- ]{1,120}$")


def kms_dir() -> Path | None:
    """설정된 콘텐츠 폴더. 설정이 없거나 폴더 · kms.json 이 없으면 None(= 연결되지 않음)."""
    raw = settings.KMS_DIR.strip()
    if not raw:
        return None
    root = Path(os.path.expanduser(raw))
    if not (root.is_dir() and (root / "kms.json").is_file()):
        logger.warning("KMS_DIR 이 설정됐지만 콘텐츠가 없다(폴더 또는 kms.json): %s", root)
        return None
    return root


def parse_front_matter(text: str) -> tuple[dict, str]:
    """`--- … ---` 머리말(key: value 한 줄씩)과 본문. 머리말이 없으면 ({}, 전체)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    meta: dict = {}
    for line in text[3:end].splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip()
    body = text[end + 4:]
    return meta, body.lstrip("\n")


def _doc_meta(doc_id: str, meta: dict) -> dict:
    return {"id": doc_id, "title": meta.get("title") or doc_id, "kind": meta.get("kind") or "문서", "summary": meta.get("summary", ""),
            "sources": [s.strip() for s in meta.get("sources", "").split(",") if s.strip()],
            "basis": meta.get("basis", ""), "verified": meta.get("verified", "미검증")}


def build_index(raw: dict, docs: list[dict], *, sample: bool = False) -> dict:
    """kms.json 의 내용 + 문서 머리말 → 화면이 그대로 그리는 색인. 어긋남은 `problems` 에."""
    problems: list[str] = []
    uses = []
    for u in raw.get("uses") or []:
        if not u.get("id") or not u.get("name"):
            problems.append(f"쓰임에 id · name 이 없다: {str(u)[:60]}")
            continue
        state = u.get("state") if u.get("state") in STATES else "plan"
        area = u.get("area") if u.get("area") in AREAS else "kms"
        uses.append({"id": u["id"], "area": area, "name": u["name"], "state": state, "state_label": STATE_LABEL[state], "how": u.get("how", ""),
                     "link": u.get("link", ""), "basis": u.get("basis", ""), "verified": u.get("verified", ""), "materials": [], "docs": []})
    use_by = {u["id"]: u for u in uses}

    materials = []
    for m in raw.get("materials") or []:
        if not m.get("id") or not m.get("name"):
            problems.append(f"자료에 id · name 이 없다: {str(m)[:60]}")
            continue
        links = []
        for x in m.get("uses") or []:
            u = use_by.get(x.get("use"))
            if not u:
                problems.append(f"자료 「{m['name']}」 이 없는 쓰임을 가리킨다: {x.get('use')}")
                continue
            links.append({"use": u["id"], "what": x.get("what", "")})
            u["materials"].append({"id": m["id"], "what": x.get("what", "")})
        state = min((use_by[x["use"]]["state"] for x in links), key=STATES.index, default="none")
        materials.append({"id": m["id"], "name": m["name"], "group": m.get("group", ""), "where": m.get("where", ""), "status": m.get("status", ""),
                          "basis": m.get("basis", ""), "note": m.get("note", ""), "marks": list(m.get("marks") or []), "uses": links,
                          "unused": m.get("unused", ""), "state": state, "state_label": STATE_LABEL[state]})
    mat_ids = {m["id"] for m in materials}

    for d in docs:
        for s in d["sources"]:
            if s not in mat_ids:
                problems.append(f"문서 「{d['title']}」 의 출처에 없는 자료: {s}")
        if d["verified"] not in VERIFIED:
            problems.append(f"문서 「{d['title']}」 의 검증 상태를 알 수 없다: {d['verified']}")
        for uid in d.get("use_ids", []):      # 문서가 어느 쓰임의 것인지는 문서 쪽 머리말(use)이 정한다
            if uid in use_by:
                use_by[uid]["docs"].append(d["id"])
            else:
                problems.append(f"문서 「{d['title']}」 이 없는 쓰임을 가리킨다: {uid}")
    for d in docs:
        d.pop("use_ids", None)

    by_state = {s: sum(1 for m in materials if m["state"] == s) for s in [*STATES, "none"]}
    groups: dict[str, int] = {}
    for m in materials:
        g = m["group"].split("/")[0] or "(분류 없음)"
        groups[g] = groups.get(g, 0) + 1
    summary = {"materials": len(materials), "uses": len(uses), "docs": len(docs), "by_state": by_state, "state_labels": STATE_LABEL,
               "uses_by_state": {s: sum(1 for u in uses if u["state"] == s) for s in STATES}, "groups": groups}
    return {"connected": True, "sample": sample, "generated": raw.get("generated", ""), "note": raw.get("note", ""),
            "summary": summary, "uses": uses, "materials": materials, "docs": docs, "problems": problems[:50]}


def _read_docs(root: Path) -> list[tuple[str, dict, str]]:
    out = []
    folder = root / "docs"
    if not folder.is_dir():
        return out
    for p in sorted(folder.glob("*.md")):
        try:
            if p.stat().st_size > MAX_DOC_BYTES:
                logger.warning("KMS 문서가 너무 크다(건너뜀): %s", p.name)
                continue
            meta, body = parse_front_matter(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError) as e:
            logger.warning("KMS 문서를 읽지 못했다: %s — %s", p.name, e)
            continue
        out.append((p.stem, meta, body))
    return out


def _metas(docs: list[tuple[str, dict, str]]) -> list[dict]:
    out = []
    for doc_id, meta, _ in docs:
        d = _doc_meta(doc_id, meta)
        d["use_ids"] = [s.strip() for s in meta.get("use", "").split(",") if s.strip()]
        out.append(d)
    return out


def load_index(root: Path) -> dict:
    """콘텐츠 폴더 → 색인. kms.json 이 깨져 있으면 ValueError(화면에 그 사실을 보인다)."""
    try:
        raw = json.loads((root / "kms.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError(f"kms.json 을 읽지 못했습니다: {type(e).__name__}: {e}") from e
    if not isinstance(raw, dict):
        raise ValueError("kms.json 의 맨 위가 객체가 아닙니다.")
    return build_index(raw, _metas(_read_docs(root)))


def load_doc(root: Path, doc_id: str) -> dict | None:
    """문서 한 건 — 머리말 + 본문. 폴더 안의 문서 이름과 **정확히 같은 것만** 찾는다(경로를 조립하지 않는다)."""
    if not _DOC_ID.match(doc_id):
        return None
    for stem, meta, body in _read_docs(root):
        if stem == doc_id:
            return {**_doc_meta(doc_id, meta), "content": body}
    return None


# ── 표본(지어낸 것) — 콘텐츠 폴더가 없는 서버에서도 화면 모양을 볼 수 있게 ────────────────────────────────

_SAMPLE = {
    "generated": "표본",
    "note": "지어낸 목록입니다 — 실제 참고 자료가 아닙니다.",
    "uses": [
        {"id": "awr", "area": "analyze", "name": "AWR 리포트 여러 장 읽기", "state": "done", "how": "리포트 표의 모양(표 이름 · 머리줄 · 숫자 표기)을 받은 리포트에서 확인했다",
         "link": "/perf?sub=analyze&input=bundle&run=1", "basis": "19c", "verified": "검증됨"},
        {"id": "letter", "area": "collect", "name": "보내는 안내문", "state": "done", "how": "무엇을 · 어떤 순서로 받는지", "link": "/perf?sub=collect", "basis": "", "verified": "미검증"},
        {"id": "oslog", "area": "analyze", "name": "서버 자원 로그 읽기", "state": "next", "how": "로그의 열 구성", "basis": "", "verified": ""},
        {"id": "rules", "area": "findings", "name": "판정 규칙 · 기준값", "state": "plan", "how": "보고서가 쓴 기준 수치를 후보로 — 공식 문서와 대조한 뒤 쓴다", "basis": "", "verified": "미검증"},
        {"id": "sqlbook", "area": "sql", "name": "SQL 패턴 사전", "state": "later", "how": "교육 자료의 패턴", "basis": "11g", "verified": "옛 자료 기준"},
    ],
    "materials": [
        {"id": "s1", "name": "표본_AWR_리포트_묶음(48장)", "group": "최근 자료", "status": "최근 자료", "basis": "19c · 2노드 RAC",
         "uses": [{"use": "awr", "what": "읽기를 맞춘 표본"}]},
        {"id": "s2", "name": "표본_점검_결과_보고서.pdf", "group": "최근 자료", "status": "최근 자료", "basis": "2025", "marks": ["고객명"],
         "uses": [{"use": "rules", "what": "기준 수치 후보"}, {"use": "letter", "what": "받는 자료의 구성"}]},
        {"id": "s3", "name": "표본_자원_로그_수집_스크립트.sh", "group": "수집 도구", "status": "바로 씀", "basis": "v2", "uses": [{"use": "oslog", "what": "로그 형식의 정의"}]},
        {"id": "s4", "name": "표본_SQL_튜닝_교육.pptx", "group": "교육 자료", "status": "옛 판", "basis": "11g", "uses": [{"use": "sqlbook", "what": "패턴의 재료"}]},
        {"id": "s5", "name": "표본_옛_점검_결과(2015).zip", "group": "수집물 표본", "status": "최근 자료로 대체", "basis": "2015",
         "unused": "형식이 판마다 달라 옛 결과로 읽기를 만들지 않는다 — 최근 결과를 받아 대신한다"},
        {"id": "s6", "name": "표본_초안_v0.3.pptx", "group": "교육 자료", "status": "쓰지 않음", "basis": "", "unused": "최종본이 따로 있다(중복)"},
    ],
}
_SAMPLE_DOCS = [
    ("표본_판정기준_후보", {"title": "판정 기준 후보(표본)", "kind": "판정 기준", "sources": "s2", "use": "rules", "basis": "2025 보고서", "verified": "미검증",
                      "summary": "보고서에 적힌 기준 수치 — 대조 전"},
     "# 판정 기준 후보(표본)\n\n지어낸 문서입니다. 실제 지식 문서는 콘텐츠 폴더가 연결된 곳에서만 보입니다.\n\n"
     "| 항목 | 기준 | 출처 | 검증 |\n|---|---|---|---|\n| 예시 지표 A | 80% 넘으면 주의 | 표본 보고서 | 대조 전 |\n| 예시 지표 B | 15% 밑이면 문제 | 표본 보고서 | 대조 전 |\n"),
]


def sample_index() -> dict:
    return build_index(json.loads(json.dumps(_SAMPLE)), _metas(_SAMPLE_DOCS), sample=True)


def sample_doc(doc_id: str) -> dict | None:
    for stem, meta, body in _SAMPLE_DOCS:
        if stem == doc_id:
            return {**_doc_meta(doc_id, meta), "content": body}
    return None
