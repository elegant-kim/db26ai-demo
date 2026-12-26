"""⑥ DB성능관리 › 참고-KMS — 지식 라이브러리 읽기 (2026-12-04 다시 만듦).

진단 · 분석 · 튜닝에 쓰는 지식(개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어)을 주제별로 정리해 두고
현장에서 찾아 쓰는 참고서다. **콘텐츠는 저장소에 없다** — `KMS_DIR` 이 가리키는 폴더의 `library/` 에서 읽는다
(설계서 07 §4 · §10). 폴더가 없으면 "연결되지 않았다" 와 지어낸 표본만 보인다.
DB · LLM · 네트워크를 쓰지 않는다 — 고객사에서 네트워크 없이 이 Mac 에 띄워도 읽힌다. 운영 VM 은 복사본을 읽기만 한다(KMS_SHARE).

콘텐츠 폴더의 모양(쓰는 규칙은 그 폴더의 `_형식.md`):
    library/library.json                 {"title", "topics": [{code, name, desc, children: [{code, name, desc}]}]}
    library/entries/<주제 코드>/<항목 코드>.md   머리말(--- … ---) + 본문(Markdown)
    library/terms/*.json                 [{term, aliases[], def, topic, see[]}]

읽으면서 찾은 어긋남(없는 주제 · 모르는 종류 · 겹친 코드 · 없는 항목을 가리키는 연결)은 버리지 않고 `problems` 로 돌려준다.
(옛 「자료 쓰임 · 자료 목록」 화면과 kms.json 색인은 2026-12-04 에 걷어냈다 — 자료를 어떻게 썼는지는 사용자가 알 일이 아니다.)

앱에서 쓰고 고치기(2026-12-04): 손으로 쓰는 것과 **같은 형식의 파일**을 쓴다(아래 「쓰기」). 고치거나 지우기 전의 글은
`library/_지난판/<코드>/` 에 남긴다 — 이 폴더는 git 저장소가 아니라 되돌릴 길이 이것뿐이다. 빠른 추가는 `status: 초안` 으로 저장하고,
초안은 요약 · 기준 버전 · 본문이 비어 있어도 어긋남으로 치지 않는다.
"""
import hashlib
import json
import logging
import os
import re
import sys
import threading
from datetime import datetime
from pathlib import Path

from app.config import settings

logger = logging.getLogger(__name__)

# 항목의 종류 — 화면의 걸러 보기 순서이기도 하다
KINDS = ["개념", "절차", "SQL", "스크립트", "체크리스트", "사전"]
MAX_ENTRY_BYTES = 256 * 1024
MAX_PROBLEMS = 80
SEARCH_LIMIT = 80
ENTRY_TERMS = 24          # 항목 아래 「이 글에 나오는 용어」 — 글에 나오는 순서로 이만큼(2026-12-04 실측: 24개를 넘는 항목 6건 · 최대 36)
_CODE = re.compile(r"^[A-Z0-9][A-Z0-9\-]{1,47}$")
_ASCII_WORD = re.compile(r"^[\x20-\x7e]+$")


def kms_dir() -> Path | None:
    """설정된 콘텐츠 폴더의 library/. 설정이 없거나 library.json 이 없으면 None(= 연결되지 않음)."""
    raw = settings.KMS_DIR.strip()
    if not raw:
        return None
    root = Path(os.path.expanduser(raw)) / "library"
    if not (root / "library.json").is_file():
        logger.warning("KMS_DIR 이 설정됐지만 지식 라이브러리가 없다(library/library.json): %s", root)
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
    rest = text[end + 4:]
    return meta, rest.split("\n", 1)[1].lstrip("\n") if "\n" in rest else ""


def _items(v: str) -> list[str]:
    """`[a, b, c]` 또는 `a, b, c` → 목록."""
    v = (v or "").strip()
    if v.startswith("[") and v.endswith("]"):
        v = v[1:-1]
    return [s.strip().strip("'\"") for s in v.split(",") if s.strip().strip("'\"")]


DRAFT = "초안"            # 머리말 `status: 초안` — 빠른 추가로 넣고 아직 정리하지 않은 항목


def rev_of(text: str) -> str:
    """글의 판 — 편집기가 연 판과 지금 파일의 판이 다르면 그사이 누가(다른 창 · 파일을 직접) 고친 것이다."""
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def _term_rev(row: dict) -> str:
    return rev_of(json.dumps(row, sort_keys=True, ensure_ascii=False))


# ── 읽은 것 → 라이브러리 ─────────────────────────────────────────────────────────
def build_library(tree: dict, entry_texts: list[tuple[str, str, str]], term_sets: list[tuple[str, list]], *, sample: bool = False) -> dict:
    """주제 트리 + (경로, 글, 고친 날) 목록 + (파일, 용어 목록) → 메모리 안의 라이브러리.

    돌려주는 것: {title, topics, leafs, entries{code: …(body 포함)}, terms[], problems[], sample}
    """
    problems: list[str] = []
    topics: list[dict] = []
    leafs: dict[str, dict] = {}       # 맨 아래 주제 코드 → {name, parent, parent_name}
    groups: dict[str, str] = {}       # 위 단계 코드 → 이름
    for t in tree.get("topics") or []:
        code, name = str(t.get("code", "")), str(t.get("name", ""))
        if not code or code in groups or code in leafs:
            problems.append(f"주제 코드가 비었거나 겹친다: {code or '(없음)'}")
            continue
        groups[code] = name
        children = []
        for c in t.get("children") or []:
            cc = str(c.get("code", ""))
            if not cc or cc in leafs or cc in groups:
                problems.append(f"주제 코드가 비었거나 겹친다: {cc or '(없음)'}")
                continue
            leafs[cc] = {"name": str(c.get("name", cc)), "parent": code, "parent_name": name}
            children.append({"code": cc, "name": str(c.get("name", cc)), "desc": str(c.get("desc", "")), "count": 0})
        if not children:                # 아래 단계가 없는 주제는 그 자체가 맨 아래다
            leafs[code] = {"name": name, "parent": code, "parent_name": name}
        topics.append({"code": code, "name": name, "desc": str(t.get("desc", "")), "count": 0, "children": children})

    entries: dict[str, dict] = {}
    for path, text, updated in entry_texts:
        meta, body = parse_front_matter(text)
        code = meta.get("code", "").strip()
        if not meta:
            problems.append(f"{path}: 머리말(--- … ---)이 없다")
            continue
        if not _CODE.match(code):
            problems.append(f"{path}: 항목 코드가 없거나 모양이 다르다({code or '없음'})")
            continue
        if code in entries:
            problems.append(f"{path}: 항목 코드가 겹친다({code})")
            continue
        stem = Path(path).stem
        if stem != code:
            problems.append(f"{path}: 파일 이름과 항목 코드가 다르다({code})")
        kind, topic = meta.get("kind", "").strip(), meta.get("topic", "").strip()
        if kind not in KINDS:
            problems.append(f"{code}: 모르는 종류 '{kind}'")
            kind = "개념"
        if topic not in leafs:
            problems.append(f"{code}: 없는 주제 '{topic}'(맨 아래 단계 코드여야 한다)")
            continue
        draft = meta.get("status", "").strip() == DRAFT
        for need in ("title",) if draft else ("title", "summary", "basis"):     # 초안은 정리 전이다 — 비어 있어도 된다
            if not meta.get(need, "").strip():
                problems.append(f"{code}: '{need}' 가 비었다")
        if not body.strip() and not draft:
            problems.append(f"{code}: 본문이 비었다")
        entries[code] = {
            "code": code, "title": meta.get("title", "").strip() or code, "kind": kind, "topic": topic,
            "topic_name": leafs[topic]["name"], "group": leafs[topic]["parent"], "group_name": leafs[topic]["parent_name"],
            "summary": meta.get("summary", "").strip(), "tags": _items(meta.get("tags", "")),
            "basis": meta.get("basis", "").strip(), "needs": meta.get("needs", "").strip(),
            "related": _items(meta.get("related", "")), "updated": updated, "body": body, "draft": draft,
            "path": path, "rev": rev_of(text),
        }
    for e in entries.values():          # 연결은 있는 항목만 남긴다
        missing = [r for r in e["related"] if r not in entries]
        if missing:
            problems.append(f"{e['code']}: 없는 항목을 가리킨다 — {', '.join(missing)}")
        e["related"] = [r for r in e["related"] if r in entries and r != e["code"]]

    terms: list[dict] = []
    seen: set[str] = set()
    term_files: dict[str, str] = {}   # 용어(casefold) → 들어 있는 파일 이름 — 고치기 · 지우기가 그 파일을 고친다
    for fname, rows in term_sets:
        if not isinstance(rows, list):
            problems.append(f"{fname}: 용어 파일은 목록이어야 한다")
            continue
        for r in rows:
            term = str((r or {}).get("term", "")).strip() if isinstance(r, dict) else ""
            if not term or not str(r.get("def", "")).strip():
                problems.append(f"{fname}: 용어 이름이나 뜻이 비었다")
                continue
            if term.casefold() in seen:
                problems.append(f"{fname}: 용어가 겹친다({term})")
                continue
            seen.add(term.casefold())
            topic = str(r.get("topic", "")).strip()
            if topic and topic not in leafs and topic not in groups:
                problems.append(f"용어 {term}: 없는 주제 '{topic}'")
                topic = ""
            see = [str(s) for s in (r.get("see") or [])]
            bad = [s for s in see if s not in entries]
            if bad:
                problems.append(f"용어 {term}: 없는 항목을 가리킨다 — {', '.join(bad)}")
            terms.append({"term": term, "aliases": [str(a) for a in (r.get("aliases") or []) if str(a).strip()],
                          "def": str(r["def"]).strip(), "topic": topic,
                          "topic_name": leafs.get(topic, {}).get("name") or groups.get(topic, ""),
                          "see": [s for s in see if s in entries], "rev": _term_rev(r)})
            term_files[term.casefold()] = fname
    terms.sort(key=lambda t: t["term"].casefold())

    by_topic: dict[str, int] = {}
    for e in entries.values():
        by_topic[e["topic"]] = by_topic.get(e["topic"], 0) + 1
    for t in topics:
        for c in t["children"]:
            c["count"] = by_topic.get(c["code"], 0)
        t["count"] = sum(c["count"] for c in t["children"]) if t["children"] else by_topic.get(t["code"], 0)

    return {"title": str(tree.get("title") or "지식 라이브러리"), "topics": topics, "leafs": leafs, "groups": groups, "entries": entries,
            "terms": terms, "term_files": term_files, "problems": problems, "sample": sample}


# ── 폴더 읽기(바뀌었을 때만 다시) ────────────────────────────────────────────────
_cache: dict = {"sig": None, "lib": None}


def _scan(root: Path) -> tuple[list[Path], list[Path], tuple]:
    mds = sorted(p for p in (root / "entries").rglob("*.md") if not p.name.startswith("_")) if (root / "entries").is_dir() else []
    tfs = sorted((root / "terms").glob("*.json")) if (root / "terms").is_dir() else []
    files = [root / "library.json", *mds, *tfs]
    stats = [f.stat() for f in files]
    return mds, tfs, (str(root), len(files), max(s.st_mtime_ns for s in stats), sum(s.st_size for s in stats))


def load_library(root: Path) -> dict:
    """콘텐츠 폴더 → 라이브러리. 파일이 바뀌지 않았으면 읽어 둔 것을 준다. library.json 이 깨졌으면 ValueError."""
    mds, tfs, sig = _scan(root)
    if _cache["sig"] == sig:
        return _cache["lib"]
    try:
        tree = json.loads((root / "library.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ValueError(f"library.json 을 읽지 못했다: {e}") from e
    texts, extra = [], []
    for p in mds:
        rel = str(p.relative_to(root))
        try:
            if p.stat().st_size > MAX_ENTRY_BYTES:
                extra.append(f"{rel}: 너무 크다({p.stat().st_size // 1024}KB) — 나눠 쓴다")
                continue
            texts.append((rel, p.read_text(encoding="utf-8"), datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d")))
        except (OSError, UnicodeDecodeError) as e:
            extra.append(f"{rel}: 읽지 못했다 — {e}")
    term_sets = []
    for p in tfs:
        try:
            term_sets.append((p.name, json.loads(p.read_text(encoding="utf-8"))))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            extra.append(f"terms/{p.name}: 읽지 못했다 — {e}")
    lib = build_library(tree, texts, term_sets)
    lib["problems"] = extra + lib["problems"]
    _cache.update(sig=sig, lib=lib)
    if lib["problems"]:
        logger.warning("지식 라이브러리에 어긋난 것 %d건 — 첫 건: %s", len(lib["problems"]), lib["problems"][0])
    return lib


# ── 화면에 주는 것 ───────────────────────────────────────────────────────────────
_META = ("code", "title", "kind", "topic", "topic_name", "group", "group_name", "summary", "tags", "basis", "needs", "updated", "draft")


def _meta(e: dict) -> dict:
    return {k: e[k] for k in _META}


def index(lib: dict) -> dict:
    """목록 화면이 한 번에 받는 것 — 주제 트리(건수) · 종류별 건수 · 항목 머리말 전부 · 용어.

    항목은 주제 트리 순서(진단 방법 → AWR → … → 운영 점검), 같은 주제 안에서는 코드순 — 코드의 알파벳순이 아니다.
    """
    order: dict[str, int] = {}
    for t in lib["topics"]:
        order.setdefault(t["code"], len(order))
        for c in t["children"]:
            order.setdefault(c["code"], len(order))
    entries = sorted(lib["entries"].values(), key=lambda e: (order.get(e["topic"], len(order)), e["code"]))
    by_kind = {k: 0 for k in KINDS}
    for e in entries:
        by_kind[e["kind"]] += 1
    return {
        "connected": True, "sample": lib["sample"], "title": lib["title"],
        "summary": {"entries": len(entries), "terms": len(lib["terms"]), "topics": len(lib["leafs"]),
                    "drafts": sum(1 for e in entries if e["draft"]), "updated": max((e["updated"] for e in entries), default="")},
        "topics": lib["topics"], "kinds": [{"name": k, "count": by_kind[k]} for k in KINDS],
        "entries": [_meta(e) for e in entries], "terms": lib["terms"], "problems": lib["problems"][:MAX_PROBLEMS],
    }


def _term_pos(text: str, text_cf: str, word: str) -> int:
    """글에서 용어가 처음 나오는 자리(없으면 -1)."""
    w = word.casefold()
    if len(w) < 2:
        return -1
    if _ASCII_WORD.match(w):            # 영문 용어는 낱말 경계로 — 'PGA' 가 'UPGAS' 에 걸리지 않게
        if any(c.isupper() for c in word) and not any(c.islower() for c in word):
            # 대문자 약어는 대문자 그대로만 — 'RDS'(Reliable Datagram Sockets)가 AWR 의 "for Rds"(읽기)에 붙었다(2026-12-04)
            m = re.search(rf"(?<![A-Za-z0-9_]){re.escape(word)}(?![A-Za-z0-9_])", text)
        else:
            m = re.search(rf"(?<![a-z0-9_]){re.escape(w)}(?![a-z0-9_])", text_cf)
        return m.start() if m else -1
    return text_cf.find(w)


def entry(lib: dict, code: str) -> dict | None:
    """항목 한 건 — 본문 + 같이 볼 항목(제목까지) + 이 글에 나오는 용어."""
    e = lib["entries"].get(code)
    if e is None:
        return None
    text = e["title"] + "\n" + e["body"]
    text_cf = text.casefold()
    found = []
    for t in lib["terms"]:
        if t["term"].casefold() == e["title"].casefold():      # 이 항목이 그 용어 자체면 빼고
            continue
        pos = [p for p in (_term_pos(text, text_cf, w) for w in (t["term"], *t["aliases"])) if p >= 0]
        if pos:
            found.append((min(pos), t))
    found.sort(key=lambda x: x[0])      # 글에 나오는 순서 — 파일 순서로 자르면 무엇이 남을지가 우연이다
    pointing = sorted((o for o in lib["entries"].values() if code in o["related"]), key=lambda o: o["code"])
    back = [o for o in pointing if o["code"] not in e["related"]]
    rel = [lib["entries"][r] for r in e["related"]] + back
    return {**_meta(e), "body": e["body"], "rev": e["rev"], "own_related": e["related"],
            "related": [{"code": r["code"], "title": r["title"], "kind": r["kind"]} for r in rel],
            "terms": [{"term": t["term"], "def": t["def"]} for _, t in found[:ENTRY_TERMS]],
            # 지울 때 걷게 될 연결 — 이 항목을 가리키는 항목과 용어
            "linked_from": [o["code"] for o in pointing], "term_refs": sum(1 for t in lib["terms"] if code in t["see"])}


def _snippet(body: str, token: str, width: int = 70) -> str:
    i = body.casefold().find(token)
    if i < 0:
        return ""
    a, b = max(0, i - width // 2), min(len(body), i + len(token) + width)
    s = re.sub(r"\s+", " ", body[a:b]).strip()
    return ("… " if a > 0 else "") + s + (" …" if b < len(body) else "")


def search(lib: dict, q: str) -> dict:
    """본문까지 찾는다. 낱말을 띄어 쓰면 모두 들어 있는 것만(AND). 제목 · 코드 · 꼬리표에 걸린 것이 위로 온다."""
    tokens = [t for t in q.casefold().split() if t][:6]
    if not tokens:
        return {"q": q, "entries": [], "terms": []}
    hits = []
    for e in lib["entries"].values():
        fields = {"title": (e["title"] + " " + e["code"]).casefold(), "tags": " ".join(e["tags"]).casefold(),
                  "summary": e["summary"].casefold(), "body": e["body"].casefold()}
        score, where = 0, "body"
        for t in tokens:
            if t in fields["title"]:
                s, w = 12, "title"
            elif t in fields["tags"]:
                s, w = 7, "tags"
            elif t in fields["summary"]:
                s, w = 4, "summary"
            elif t in fields["body"]:
                s, w = 1 + min(fields["body"].count(t), 5) * 0.2, "body"
            else:
                score = 0
                break
            score += s
            if s >= 4 and where == "body":
                where = w
        if score:
            snippet = _snippet(e["body"], tokens[0]) if where == "body" else ""
            hits.append((score, {**_meta(e), "where": where, "snippet": snippet}))
    hits.sort(key=lambda h: (-h[0], h[1]["code"]))
    terms = [t for t in lib["terms"]
             if all(any(tok in s.casefold() for s in (t["term"], *t["aliases"], t["def"])) for tok in tokens)]
    terms.sort(key=lambda t: 0 if tokens[0] in t["term"].casefold() else 1)
    return {"q": q, "entries": [h[1] for h in hits[:SEARCH_LIMIT]], "total": len(hits), "terms": terms[:20]}


# ── 쓰기 — 앱에서 쓰고 고치기(2026-12-04). 손으로 쓰는 파일과 같은 형식으로 쓴다 ──────────────────
HISTORY_DIR = "_지난판"          # 고치거나 지우기 전의 글: _지난판/<항목 코드>/<시각>-<까닭>.md · _지난판/_용어/<파일>/<시각>-<까닭>.json
NEW_TERMS_FILE = "추가.json"     # 같은 주제의 용어 파일이 없을 때 새 용어가 들어가는 곳
_ORDER = ("code", "title", "kind", "topic", "summary", "tags", "basis", "needs", "related", "status")
_LIST_KEYS = ("tags", "related")
MAX_TITLE = 200
_write_lock = threading.Lock()   # 쓰기는 asyncio.to_thread 로 돈다 — 한 번에 하나씩(읽고 → 검사하고 → 쓰는 사이에 끼어들지 않게)


class KmsWriteError(Exception):
    """쓰기를 거절한 까닭. status = HTTP 상태(400 값이 틀림 · 404 없음 · 409 그사이 바뀜 · 파일이 깨짐)."""

    def __init__(self, message: str, status: int = 400, **extra):
        super().__init__(message)
        self.status = status
        self.extra = extra


def _line(v) -> str:
    """머리말 값은 한 줄이다 — 줄바꿈을 띄어쓰기로."""
    return re.sub(r"\s*\n\s*", " ", str(v if v is not None else "")).strip()


def _list(values) -> list[str]:
    """꼬리표 · 연결 — 파일에는 `[a, b]` 한 줄로 쓰므로 값 안의 쉼표 · 대괄호는 나눔으로 본다. 겹친 것(대소문자 무시)은 한 번만."""
    out, seen = [], set()
    for v in values or []:
        for s in re.split(r"[,\[\]]", _line(v)):
            s = s.strip().strip("'\"").strip()
            if s and s.casefold() not in seen:
                seen.add(s.casefold())
                out.append(s)
    return out


def render_entry(meta: dict, body: str, extra: dict | None = None) -> str:
    """머리말 + 본문 → 파일 글. 키 순서는 `_형식.md` 그대로, 목록은 `[a, b]`, 초안이면 `status: 초안`.
    extra = 옛 파일에만 있던 키(이 앱이 모르는 것) — 버리지 않고 뒤에 붙인다."""
    lines = ["---"]
    for k in _ORDER:
        if k == "status":
            if meta.get("draft"):
                lines.append(f"status: {DRAFT}")
            continue
        v = meta.get(k, "")
        lines.append((f"{k}: [{', '.join(v)}]" if k in _LIST_KEYS else f"{k}: {v}").rstrip())
    lines += [f"{k}: {v}".rstrip() for k, v in (extra or {}).items()]
    body = body.replace("\r\n", "\n").strip("\n")
    return "\n".join(lines) + "\n---\n" + (f"\n{body}\n" if body else "")


def _set_meta_line(text: str, key: str, value: str) -> str:
    """머리말의 한 줄만 바꾼다(다른 줄 · 본문은 손대지 않는다). 그 키가 없으면 닫는 --- 앞에 넣는다."""
    end = text.find("\n---", 3)
    head, rest = text[:end], text[end:]
    line = f"{key}: {value}".rstrip()
    pat = re.compile(rf"^{re.escape(key)}\s*:.*$", re.M)
    head = pat.sub(lambda _m: line, head, count=1) if pat.search(head) else head + "\n" + line
    return head + rest


def _write(path: Path, text: str) -> None:
    """한 번에 바꾼다 — 임시 파일에 쓰고 os.replace(쓰다 만 파일이 남지 않게). 임시 파일은 .md · .json 으로 끝나지 않아 읽기에 안 걸린다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def _keep(root: Path, folder: str, text: str, why: str, ext: str = ".md") -> str:
    """바꾸기 전의 글을 _지난판/<folder>/<시각>-<까닭><ext> 로 남긴다(이 폴더는 git 이 아니라 되돌릴 길이 이것뿐이다)."""
    d = root / HISTORY_DIR / folder
    d.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    p, n = d / f"{stamp}-{why}{ext}", 2
    while p.exists():                   # 같은 초에 두 번 — 덮어쓰지 않는다
        p, n = d / f"{stamp}-{why}-{n}{ext}", n + 1
    p.write_text(text, encoding="utf-8")
    return str(p.relative_to(root))


def new_code(lib: dict, root: Path, topic: str) -> str:
    """새 항목 코드 = 주제 코드 대문자 + 다음 번호(두 자리). 지운 항목의 코드(_지난판 에 남은 것)는 다시 쓰지 않는다."""
    prefix = topic.upper() + "-"
    pat = re.compile(rf"^{re.escape(prefix)}(\d+)$")
    names = list(lib["entries"])
    for d, pick in ((root / "entries" / topic, lambda p: p.stem), (root / HISTORY_DIR, lambda p: p.name)):
        if d.is_dir():
            names += [pick(p) for p in d.iterdir()]
    used = [int(m.group(1)) for n in names if (m := pat.match(n))]
    return f"{prefix}{max(used, default=0) + 1:02d}"


def check_entry(lib: dict, data: dict, code: str | None = None) -> tuple[dict, str]:
    """화면이 보낸 항목 → 쓸 머리말 · 본문. 틀린 것이 있으면 KmsWriteError(400) — 틀린 것을 한 번에 다 알려 준다."""
    body = str(data.get("body") or "").replace("\r\n", "\n")
    draft = bool(data.get("draft"))
    meta = {"title": _line(data.get("title")), "kind": _line(data.get("kind")), "topic": _line(data.get("topic")),
            "summary": _line(data.get("summary")), "tags": _list(data.get("tags")), "basis": _line(data.get("basis")),
            "needs": _line(data.get("needs")), "related": [r for r in _list(data.get("related")) if r != code], "draft": draft}
    errs = []
    if not meta["title"]:
        errs.append("제목이 비었습니다")
    elif len(meta["title"]) > MAX_TITLE:
        errs.append(f"제목이 너무 깁니다({len(meta['title'])}자 — {MAX_TITLE}자까지)")
    if meta["kind"] not in KINDS:
        errs.append(f"종류는 {' · '.join(KINDS)} 중 하나입니다")
    if meta["topic"] not in lib["leafs"]:
        errs.append("주제를 고르세요(맨 아래 단계)")
    bad = [r for r in meta["related"] if r not in lib["entries"]]
    if bad:
        errs.append(f"같이 볼 항목에 없는 코드가 있습니다 — {', '.join(bad)}")
    if not draft:
        empty = [n for n, v in (("요약", meta["summary"]), ("기준 버전", meta["basis"]), ("본문", body.strip())) if not v]
        if empty:
            errs.append(f"{' · '.join(empty)}이 비었습니다 — 채우거나 초안으로 저장하세요")
    if len(body.encode("utf-8")) > MAX_ENTRY_BYTES - 8 * 1024:
        errs.append(f"본문이 너무 깁니다({len(body.encode('utf-8')) // 1024}KB) — 나눠 쓰세요")
    if errs:
        raise KmsWriteError(" / ".join(errs), errors=errs)
    return meta, body


def create_entry(root: Path, data: dict) -> dict:
    """새 항목 — 코드는 여기서 정한다. 돌려주는 것: {code, rev}."""
    with _write_lock:
        lib = load_library(root)
        meta, body = check_entry(lib, data)
        code = new_code(lib, root, meta["topic"])
        if not _CODE.match(code):
            raise KmsWriteError(f"이 주제 코드로는 항목 코드를 만들 수 없습니다({code})")
        path = root / "entries" / meta["topic"] / f"{code}.md"
        if path.exists():
            raise KmsWriteError(f"{code} 파일이 이미 있습니다 — 다시 저장해 주세요", 409)
        text = render_entry({"code": code, **meta}, body)
        _write(path, text)
        _cache["sig"] = None
    logger.info("지식 라이브러리: 항목 %s 를 만들었다(%s%s)", code, meta["topic"], " · 초안" if meta["draft"] else "")
    return {"code": code, "rev": rev_of(text)}


def _current(root: Path, lib: dict, code: str, base: str, force: bool, what: str) -> tuple[dict, Path, str]:
    e = lib["entries"].get(code)
    if e is None:
        raise KmsWriteError(f"{code} 항목이 없습니다", 404)
    path = root / e["path"]
    try:
        old = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as ex:
        raise KmsWriteError(f"{code} 파일을 읽지 못했습니다 — {ex}", 409) from ex
    if rev_of(old) != base and not force:
        raise KmsWriteError(f"이 항목을 연 뒤에 글이 바뀌었습니다(다른 창이나 파일에서) — 지금 글을 다시 불러온 뒤 {what}", 409, conflict=True)
    return e, path, old


def update_entry(root: Path, code: str, data: dict, base: str = "", force: bool = False) -> dict:
    """항목 고치기. 주제를 바꾸면 파일이 그 주제 폴더로 옮겨 가고 코드는 그대로다(가리키는 연결이 끊기지 않게).
    base = 편집기가 연 판(rev). 그사이 바뀌었으면 409 — force 면 그래도 쓴다(바뀐 글은 _지난판 에 남는다)."""
    with _write_lock:
        lib = load_library(root)
        _e, path, old = _current(root, lib, code, base, force, "고치세요")
        meta, body = check_entry(lib, data, code)
        old_meta, old_body = parse_front_matter(old)
        extra = {k: v for k, v in old_meta.items() if k not in _ORDER}
        text = render_entry({"code": code, **meta}, body, extra)
        # 고친 게 없으면 쓰지 않는다 — 옛 파일을 같은 규칙으로 다시 쓴 것과 견준다(`needs: ` 끝의 빈칸 같은 차이는 고친 것이 아니다)
        before = render_entry({**{k: old_meta.get(k, "") for k in _ORDER}, **{k: _items(old_meta.get(k, "")) for k in _LIST_KEYS},
                               "draft": old_meta.get("status", "").strip() == DRAFT}, old_body, extra)
        if text == before:
            return {"code": code, "rev": rev_of(old), "changed": False}
        dest = root / "entries" / meta["topic"] / f"{code}.md"
        if dest != path and dest.exists():
            raise KmsWriteError(f"옮겨 갈 자리에 같은 이름의 파일이 있습니다({dest.relative_to(root)})", 409)
        kept = _keep(root, code, old, "고치기전")
        _write(dest, text)
        if dest != path:
            path.unlink()
        _cache["sig"] = None
    logger.info("지식 라이브러리: 항목 %s 를 고쳤다(옛 글 %s)", code, kept)
    return {"code": code, "rev": rev_of(text), "changed": True}


def _dump_terms(rows: list, like: str = "") -> str:
    """용어 파일을 통째로 — 한 줄에 하나씩. 옛 파일이 `{ "term": … }` 처럼 띄어 썼으면 그 모양 그대로."""
    if not rows:
        return "[]\n"
    spaced = '\n  { "' in like

    def one(r) -> str:
        s = json.dumps(r, ensure_ascii=False)
        return f"  {{ {s[1:-1]} }}" if spaced and isinstance(r, dict) and r else f"  {s}"
    return "[\n" + ",\n".join(one(r) for r in rows) + "\n]\n"


def _row_of(line: str) -> dict | None:
    s = line.strip().rstrip(",").strip()
    if not (s.startswith("{") and s.endswith("}")):
        return None
    try:
        r = json.loads(s)
    except json.JSONDecodeError:
        return None
    return r if isinstance(r, dict) else None


def _terms_text(raw: str, rows: list, *, replace: tuple = (), delete: int | None = None, append: bool = False) -> str:
    """용어 파일을 줄 단위로 고친다 — 손으로 넣은 빈 줄(묶음 나눔) · 줄마다의 모양을 그대로 둔다(2026-12-04: 빈 줄로 묶은 파일이 있다).
    rows = 고친 뒤의 목록. 한 줄에 하나가 아닌 파일이거나 결과가 rows 와 다르면 통째로 다시 쓴다."""
    lines = raw.split("\n")
    pos = [n for n, ln in enumerate(lines) if _row_of(ln) is not None]
    if not pos or len(pos) != len(rows) + (delete is not None) - append:
        return _dump_terms(rows, raw)

    def fmt(r: dict, like: str) -> str:
        s = json.dumps(r, ensure_ascii=False)
        return like[:len(like) - len(like.lstrip())] + (f"{{ {s[1:-1]} }}" if like.lstrip().startswith('{ "') else s)
    for i in replace:
        lines[pos[i]] = fmt(rows[i], lines[pos[i]])
    if delete is not None:
        del lines[pos[delete]]
    elif append:
        lines.insert(pos[-1] + 1, fmt(rows[-1], lines[pos[-1]]))
    pos = [n for n, ln in enumerate(lines) if _row_of(ln) is not None]
    for k, n in enumerate(pos):           # 쉼표는 마지막 줄만 빼고
        lines[n] = lines[n].rstrip().rstrip(",") + ("," if k < len(pos) - 1 else "")
    out = "\n".join(lines)
    try:
        if json.loads(out) == rows:
            return out
    except json.JSONDecodeError:
        pass
    logger.warning("용어 파일을 줄 단위로 고치지 못해 통째로 다시 쓴다")
    return _dump_terms(rows, raw)


def _read_terms(p: Path) -> tuple[str, list]:
    try:
        raw = p.read_text(encoding="utf-8")
        rows = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise KmsWriteError(f"terms/{p.name} 을 읽지 못했습니다 — 파일을 먼저 고쳐 주세요({e})", 409) from e
    if not isinstance(rows, list):
        raise KmsWriteError(f"terms/{p.name} 이 목록이 아닙니다 — 파일을 먼저 고쳐 주세요", 409)
    return raw, rows


def delete_entry(root: Path, code: str, base: str = "", force: bool = False) -> dict:
    """항목 지우기 — 글은 _지난판 에 남기고, 이 항목을 가리키던 연결(다른 항목의 related · 용어의 see)도 걷는다."""
    with _write_lock:
        lib = load_library(root)
        _e, path, old = _current(root, lib, code, base, force, "삭제하세요")
        _keep(root, code, old, "지우기전")
        path.unlink()
        unlinked, terms_unlinked = [], []
        for o in lib["entries"].values():
            if o["code"] == code or code not in o["related"]:
                continue
            p = root / o["path"]
            try:
                t = p.read_text(encoding="utf-8")
            except OSError as e:
                logger.warning("지식 라이브러리: %s 의 연결을 걷지 못했다 — %s", o["code"], e)
                continue
            rel = [r for r in _items(parse_front_matter(t)[0].get("related", "")) if r != code]
            _keep(root, o["code"], t, "연결정리전")
            _write(p, _set_meta_line(t, "related", f"[{', '.join(rel)}]"))
            unlinked.append(o["code"])
        tdir = root / "terms"
        for p in sorted(tdir.glob("*.json")) if tdir.is_dir() else []:
            try:
                raw, rows = _read_terms(p)
            except KmsWriteError as e:
                logger.warning("지식 라이브러리: %s", e)
                continue
            hit = tuple(i for i, r in enumerate(rows) if isinstance(r, dict) and code in (r.get("see") or []))
            for i in hit:
                rows[i]["see"] = [x for x in rows[i]["see"] if x != code]
                terms_unlinked.append(str(rows[i].get("term", "")))
            if hit:
                _keep(root, f"_용어/{p.stem}", raw, "연결정리전", ".json")
                _write(p, _terms_text(raw, rows, replace=hit))
        _cache["sig"] = None
    logger.info("지식 라이브러리: 항목 %s 를 지웠다(연결 걷음: 항목 %d · 용어 %d)", code, len(unlinked), len(terms_unlinked))
    return {"code": code, "unlinked": unlinked, "terms_unlinked": terms_unlinked}


def check_term(lib: dict, data: dict, original: str = "") -> dict:
    """화면이 보낸 용어 → 파일에 쓸 한 줄. 틀린 것이 있으면 KmsWriteError(400)."""
    term, topic = _line(data.get("term")), _line(data.get("topic"))
    aliases, seen = [], {term.casefold()}
    for a in data.get("aliases") or []:
        a = _line(a)
        if a and a.casefold() not in seen:
            seen.add(a.casefold())
            aliases.append(a)
    row = {"term": term, "aliases": aliases, "def": _line(data.get("def")), "topic": topic, "see": _list(data.get("see"))}
    errs = []
    if not term:
        errs.append("용어가 비었습니다")
    elif len(term) > 100:
        errs.append("용어가 너무 깁니다(100자까지)")
    elif term.casefold() != original.casefold() and term.casefold() in lib["term_files"]:
        errs.append(f"'{term}' 은 이미 있는 용어입니다")
    if not row["def"]:
        errs.append("뜻이 비었습니다")
    if topic and topic not in lib["leafs"] and topic not in lib["groups"]:
        errs.append(f"없는 주제입니다({topic})")
    bad = [s for s in row["see"] if s not in lib["entries"]]
    if bad:
        errs.append(f"자세히 볼 항목에 없는 코드가 있습니다 — {', '.join(bad)}")
    if errs:
        raise KmsWriteError(" / ".join(errs), errors=errs)
    return row


def _term_file_for(lib: dict, topic: str) -> str:
    """새 용어가 들어갈 파일 — 같은 위 단계 주제의 용어가 가장 많은 파일. 없으면 추가.json."""
    def group(t: str) -> str:
        return lib["leafs"].get(t, {}).get("parent", t)
    counts: dict[str, int] = {}
    if topic:
        for t in lib["terms"]:
            if t["topic"] and group(t["topic"]) == group(topic):
                f = lib["term_files"][t["term"].casefold()]
                counts[f] = counts.get(f, 0) + 1
    return max(counts, key=lambda f: (counts[f], f)) if counts else NEW_TERMS_FILE


def _find_term(root: Path, lib: dict, name: str, base: str, force: bool) -> tuple[Path, str, list, int]:
    fname = lib["term_files"].get(name.strip().casefold())
    if not fname:
        raise KmsWriteError(f"'{name}' 용어가 없습니다", 404)
    p = root / "terms" / fname
    raw, rows = _read_terms(p)
    i = next((i for i, r in enumerate(rows) if isinstance(r, dict) and str(r.get("term", "")).strip().casefold() == name.strip().casefold()), None)
    if i is None:
        raise KmsWriteError(f"'{name}' 용어가 없습니다", 404)
    if _term_rev(rows[i]) != base and not force:
        raise KmsWriteError("이 용어를 연 뒤에 바뀌었습니다 — 용어집을 다시 불러온 뒤 고치세요", 409, conflict=True)
    return p, raw, rows, i


def create_term(root: Path, data: dict) -> dict:
    """새 용어 — 같은 주제의 용어 파일 끝에 붙인다(붙이기는 아무것도 지우지 않으니 옛 판을 남기지 않는다)."""
    with _write_lock:
        lib = load_library(root)
        row = check_term(lib, data)
        p = root / "terms" / _term_file_for(lib, row["topic"])
        raw, rows = _read_terms(p) if p.exists() else ("", [])
        rows.append(row)
        _write(p, _terms_text(raw, rows, append=True))
        _cache["sig"] = None
    logger.info("지식 라이브러리: 용어 '%s' 를 더했다(terms/%s)", row["term"], p.name)
    return {"term": row["term"], "file": p.name, "rev": _term_rev(row)}


def update_term(root: Path, original: str, data: dict, base: str = "", force: bool = False) -> dict:
    """용어 고치기 — 들어 있던 파일의 그 줄만 바꾼다(이 앱이 모르는 키는 그대로 둔다)."""
    with _write_lock:
        lib = load_library(root)
        p, raw, rows, i = _find_term(root, lib, original, base, force)
        row = check_term(lib, data, original)
        new = {**row, **{k: v for k, v in rows[i].items() if k not in row}}
        if new == rows[i]:
            return {"term": row["term"], "rev": _term_rev(new), "changed": False}
        _keep(root, f"_용어/{p.stem}", raw, "고치기전", ".json")
        rows[i] = new
        _write(p, _terms_text(raw, rows, replace=(i,)))
        _cache["sig"] = None
    return {"term": row["term"], "rev": _term_rev(new), "changed": True}


def delete_term(root: Path, name: str, base: str = "", force: bool = False) -> dict:
    with _write_lock:
        lib = load_library(root)
        p, raw, rows, i = _find_term(root, lib, name, base, force)
        _keep(root, f"_용어/{p.stem}", raw, "지우기전", ".json")
        term = rows.pop(i).get("term", name)
        _write(p, _terms_text(raw, rows, delete=i))
        _cache["sig"] = None
    logger.info("지식 라이브러리: 용어 '%s' 를 지웠다(terms/%s)", term, p.name)
    return {"term": term}


# 본문의 SQL 구문 검사(DB 에 닿을 때만 — 라우터가 parse 한다). 규칙은 콘텐츠 폴더의 `_sql검사.py` 와 같다
_FENCE = re.compile(r"^```(\w*)[ \t]*\n(.*?)^```[ \t]*$", re.S | re.M)


def _strip_sql_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return "\n".join(ln for ln in sql.split("\n") if not ln.strip().startswith("--")).strip()


def _fill_amp(sql: str) -> str:
    """SQL*Plus 치환 변수(&sql_id) → 1. 따옴표 안의 & 는 그냥 글자다."""
    out, quote, i = [], False, 0
    while i < len(sql):
        ch = sql[i]
        if ch == "'":
            quote = not quote
        if ch == "&" and not quote and (m := re.match(r"&&?\w+\.?", sql[i:])):
            out.append("1")
            i += m.end()
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def sql_blocks(body: str) -> list[dict]:
    """본문의 ```sql 블록 → [{no, head, check, sql}]. SELECT · WITH 만 검사한다 — DDL 은 parse 만으로도 실행되므로 나머지는 건너뛴다."""
    out, n = [], 0
    for lang, block in _FENCE.findall(body.replace("\r\n", "\n")):
        if lang.lower() != "sql":
            continue
        n += 1
        sql = _strip_sql_comments(block).rstrip().rstrip(";").rstrip("/").strip()
        head = re.sub(r"\s+", " ", sql)[:70]
        if re.match(r"(?is)^\s*(select|with)\b", sql):
            out.append({"no": n, "head": head, "check": True, "sql": _fill_amp(sql)})
        else:
            out.append({"no": n, "head": head, "check": False, "status": "skip"})
    return out


# ── 표본 — 콘텐츠 폴더가 없는 서버(운영)에서 화면을 보기 위한 것. 일반 지식 몇 건이다 ────────────
_SAMPLE_TREE = {"title": "지식 라이브러리(표본)", "topics": [
    {"code": "method", "name": "진단 방법", "desc": "무엇부터 어떤 순서로 보는가", "children": [
        {"code": "method-time", "name": "시간 모델", "desc": "DB Time · 평균 활성 세션"}]},
    {"code": "wait", "name": "대기 이벤트", "desc": "이벤트마다 뜻 · 원인 · 확인 · 조치", "children": [
        {"code": "wait-io", "name": "I/O", "desc": "db file * 이벤트"},
        {"code": "wait-lock", "name": "락 · Enqueue", "desc": "블로킹 세션 찾기"}]},
    {"code": "sql", "name": "SQL 튜닝", "desc": "문제 SQL 을 찾고 계획을 읽는다", "children": [
        {"code": "sql-plan", "name": "실행 계획 읽기", "desc": "DBMS_XPLAN"}]},
]}
_SAMPLE_ENTRIES = [
    ("entries/method-time/METHOD-TIME-01.md", """---
code: METHOD-TIME-01
title: DB Time 과 평균 활성 세션
kind: 개념
topic: method-time
summary: DB Time 은 세션들이 DB 안에서 쓴 시간의 합이고, 이것을 경과 시간으로 나눈 값이 평균 활성 세션이다. CPU 코어 수와 견주어 부하의 크기를 본다.
tags: [db time, aas, average active sessions, 부하]
basis: 10g 이상 공통
related: [WAIT-IO-01]
---

**DB Time = DB CPU + 유휴가 아닌 대기 시간**(포그라운드 세션만). 한 시간 동안 DB Time 이 4시간이면 평균 4개 세션이 계속 일하고 있었다는 뜻이다.

| 값 | 계산 | 읽는 법 |
|---|---|---|
| 평균 활성 세션(AAS) | DB Time ÷ 경과 시간 | 코어 수보다 작으면 CPU 는 남는다 |
| DB CPU 비율 | DB CPU ÷ DB Time | 높으면 CPU 를 쓰는 SQL, 낮으면 대기 이벤트를 본다 |

## 어떻게 판단하나

1. AAS 가 평소보다 얼마나 큰가(평소 값이 기준이다).
2. DB Time 의 대부분이 CPU 인가 대기인가.
3. 대기라면 어느 대기 클래스 · 이벤트인가 → 그 이벤트의 항목으로 간다.

## 주의

- AAS 가 코어 수를 넘어도 그 시간이 전부 I/O 대기라면 CPU 는 한가할 수 있다. 무엇으로 이루어졌는지를 같이 본다.
- 유휴 대기(`SQL*Net message from client`)는 DB Time 에 들어가지 않는다.
"""),
    ("entries/wait-io/WAIT-IO-01.md", """---
code: WAIT-IO-01
title: db file sequential read
kind: 사전
topic: wait-io
summary: 단일 블록 읽기 대기. 대개 인덱스를 거쳐 테이블 블록을 하나씩 읽을 때 나온다. 횟수가 많으면 SQL 을, 한 번이 느리면 스토리지를 본다.
tags: [single block read, 인덱스, user i/o]
basis: 10g 이상 공통
related: [SQL-PLAN-01]
---

## 뜻

세션이 블록 하나를 디스크에서 읽어 오기를 기다린다. 인덱스 범위 스캔 뒤의 테이블 접근, 롤백(undo) 읽기에서 나온다.

## 흔한 원인

- 선택도가 나쁜 인덱스로 많은 행을 하나씩 읽는 SQL
- 버퍼 캐시가 작아 같은 블록을 자주 다시 읽는다
- 스토리지가 느리다(평균 대기 시간이 길다)

## 확인

어느 SQL 이 이 이벤트로 기다리는지 본다.

```sql
SELECT sql_id, COUNT(*) AS samples
  FROM v$active_session_history
 WHERE event = 'db file sequential read'
   AND sample_time > SYSDATE - 1/24
 GROUP BY sql_id
 ORDER BY samples DESC
 FETCH FIRST 10 ROWS ONLY;
```

## 조치

- 횟수가 많다 → 그 SQL 의 실행 계획(인덱스 · 조인 순서)을 본다.
- 한 번이 느리다 → 스토리지 응답 시간, 같은 시각의 다른 I/O 부하를 본다.

## 주의

- 평균 대기 시간의 "좋다 · 나쁘다" 는 스토리지마다 다르다. 같은 시스템의 평소 값과 견준다.
"""),
    ("entries/wait-lock/WAIT-LOCK-01.md", """---
code: WAIT-LOCK-01
title: 블로킹 세션 찾기
kind: SQL
topic: wait-lock
summary: 누가 누구를 막고 있는지 한 번에 본다. blocking_session 으로 막는 쪽을 따라 올라간다.
tags: [lock, blocking session, enq: TX, 락]
basis: 11g 이상 공통
related: []
---

락 대기(`enq: TX - row lock contention`)가 보이면 먼저 막는 세션을 찾는다.

```sql
SELECT w.inst_id, w.sid, w.serial#, w.username, w.event, w.seconds_in_wait,
       w.blocking_instance, w.blocking_session, w.sql_id
  FROM gv$session w
 WHERE w.blocking_session IS NOT NULL
 ORDER BY w.seconds_in_wait DESC;
```

## 결과 읽는 법

- `blocking_session` 이 같은 값으로 여러 줄이면 그 세션 하나가 여러 세션을 막고 있다.
- 막는 세션의 `status` 가 INACTIVE 면 커밋하지 않고 자리를 비운 것이다.

## 주의

- 막는 세션을 끊기 전에 무엇을 하던 세션인지(프로그램 · 사용자 · 마지막 SQL)를 먼저 확인한다.
"""),
    ("entries/sql-plan/SQL-PLAN-01.md", """---
code: SQL-PLAN-01
title: 실제 실행 계획 보기 — DBMS_XPLAN.DISPLAY_CURSOR
kind: SQL
topic: sql-plan
summary: 커서 캐시에 있는 SQL 의 실제 실행 계획을 본다. EXPLAIN PLAN 은 예측이고 이것이 실제로 쓴 계획이다.
tags: [dbms_xplan, display_cursor, 실행 계획]
basis: 10g 이상 공통
related: []
---

```sql
SELECT * FROM TABLE(DBMS_XPLAN.DISPLAY_CURSOR('&sql_id', NULL, 'ALLSTATS LAST +PEEKED_BINDS'));
```

## 결과 읽는 법

- `E-Rows`(예측)와 `A-Rows`(실제)가 크게 다른 줄이 계획이 틀어진 자리다.
- `A-Rows` 는 `STATISTICS_LEVEL=ALL` 이거나 `gather_plan_statistics` 힌트로 실행했을 때만 나온다.
"""),
]
_SAMPLE_TERMS = [("sample.json", [
    {"term": "DB Time", "aliases": ["DB 시간"], "def": "세션들이 DB 안에서 쓴 시간의 합(CPU + 유휴가 아닌 대기).", "topic": "method-time", "see": ["METHOD-TIME-01"]},
    {"term": "AAS", "aliases": ["평균 활성 세션", "Average Active Sessions"], "def": "DB Time 을 경과 시간으로 나눈 값. 평균적으로 몇 개 세션이 일하고 있었나.", "topic": "method-time", "see": ["METHOD-TIME-01"]},
    {"term": "ASH", "aliases": ["Active Session History"], "def": "활성 세션을 1초마다 표본으로 남긴 기록. '그 시각에 누가 무엇을 기다렸나' 를 본다.", "topic": "wait", "see": []},
    {"term": "E-Rows", "aliases": [], "def": "옵티마이저가 예측한 행 수. 실제(A-Rows)와 크게 다르면 통계나 조건 추정이 틀린 것이다.", "topic": "sql-plan", "see": ["SQL-PLAN-01"]},
])]


def sample_library() -> dict:
    return build_library(_SAMPLE_TREE, [(p, t, "2026-12-04") for p, t in _SAMPLE_ENTRIES], _SAMPLE_TERMS, sample=True)


# ── 검사 — `python -m app.perf_kms <KMS_DIR>` ────────────────────────────────────
def _main(argv: list[str]) -> int:
    root = Path(os.path.expanduser(argv[1])) / "library" if len(argv) > 1 else kms_dir()
    if root is None or not (root / "library.json").is_file():
        print("지식 라이브러리를 찾지 못했다 — 폴더를 인자로 주거나 KMS_DIR 을 설정한다")
        return 2
    lib = load_library(root)
    idx = index(lib)
    print(f"항목 {idx['summary']['entries']} · 용어 {idx['summary']['terms']} · 주제 {idx['summary']['topics']}")
    print("종류: " + " · ".join(f"{k['name']} {k['count']}" for k in idx["kinds"]))
    for t in idx["topics"]:
        kids = " · ".join(f"{c['name']} {c['count']}" for c in t["children"])
        print(f"  {t['name']} {t['count']}" + (f"  ({kids})" if kids else ""))
    print(f"어긋난 것 {len(lib['problems'])}건")
    for p in lib["problems"]:
        print("  - " + p)
    return 1 if lib["problems"] else 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv))
