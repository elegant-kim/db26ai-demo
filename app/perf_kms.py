"""⑥ DB성능관리 › 참고-KMS — 지식 라이브러리 읽기 (2026-12-04 다시 만듦).

진단 · 분석 · 튜닝에 쓰는 지식(개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어)을 주제별로 정리해 두고
현장에서 찾아 쓰는 참고서다. **콘텐츠는 저장소에 없다** — `KMS_DIR` 이 가리키는 폴더의 `library/` 에서 읽는다
(설계서 07 §4 · §10). 폴더가 없으면 "연결되지 않았다" 와 지어낸 표본만 보인다.
DB · LLM · 네트워크를 쓰지 않는다 — 고객사에서 네트워크 없이 이 Mac 에 띄워도 읽힌다.

콘텐츠 폴더의 모양(쓰는 규칙은 그 폴더의 `_형식.md`):
    library/library.json                 {"title", "topics": [{code, name, desc, children: [{code, name, desc}]}]}
    library/entries/<주제 코드>/<항목 코드>.md   머리말(--- … ---) + 본문(Markdown)
    library/terms/*.json                 [{term, aliases[], def, topic, see[]}]

읽으면서 찾은 어긋남(없는 주제 · 모르는 종류 · 겹친 코드 · 없는 항목을 가리키는 연결)은 버리지 않고 `problems` 로 돌려준다.
(옛 「자료 쓰임 · 자료 목록」 화면과 kms.json 색인은 2026-12-04 에 걷어냈다 — 자료를 어떻게 썼는지는 사용자가 알 일이 아니다.)
"""
import json
import logging
import os
import re
import sys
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
        for need in ("title", "summary", "basis"):
            if not meta.get(need, "").strip():
                problems.append(f"{code}: '{need}' 가 비었다")
        if not body.strip():
            problems.append(f"{code}: 본문이 비었다")
        entries[code] = {
            "code": code, "title": meta.get("title", "").strip() or code, "kind": kind, "topic": topic,
            "topic_name": leafs[topic]["name"], "group": leafs[topic]["parent"], "group_name": leafs[topic]["parent_name"],
            "summary": meta.get("summary", "").strip(), "tags": _items(meta.get("tags", "")),
            "basis": meta.get("basis", "").strip(), "needs": meta.get("needs", "").strip(),
            "related": _items(meta.get("related", "")), "updated": updated, "body": body,
        }
    for e in entries.values():          # 연결은 있는 항목만 남긴다
        missing = [r for r in e["related"] if r not in entries]
        if missing:
            problems.append(f"{e['code']}: 없는 항목을 가리킨다 — {', '.join(missing)}")
        e["related"] = [r for r in e["related"] if r in entries and r != e["code"]]

    terms: list[dict] = []
    seen: set[str] = set()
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
                          "see": [s for s in see if s in entries]})
    terms.sort(key=lambda t: t["term"].casefold())

    by_topic: dict[str, int] = {}
    for e in entries.values():
        by_topic[e["topic"]] = by_topic.get(e["topic"], 0) + 1
    for t in topics:
        for c in t["children"]:
            c["count"] = by_topic.get(c["code"], 0)
        t["count"] = sum(c["count"] for c in t["children"]) if t["children"] else by_topic.get(t["code"], 0)

    return {"title": str(tree.get("title") or "지식 라이브러리"), "topics": topics, "leafs": leafs, "entries": entries,
            "terms": terms, "problems": problems, "sample": sample}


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
_META = ("code", "title", "kind", "topic", "topic_name", "group", "group_name", "summary", "tags", "basis", "needs", "updated")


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
                    "updated": max((e["updated"] for e in entries), default="")},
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
    back = [o for o in lib["entries"].values() if code in o["related"] and o["code"] not in e["related"]]
    rel = [lib["entries"][r] for r in e["related"]] + sorted(back, key=lambda o: o["code"])
    return {**_meta(e), "body": e["body"],
            "related": [{"code": r["code"], "title": r["title"], "kind": r["kind"]} for r in rel],
            "terms": [{"term": t["term"], "def": t["def"]} for _, t in found[:ENTRY_TERMS]]}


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
