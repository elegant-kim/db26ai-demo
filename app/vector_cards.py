"""② AI Vector Search › 검색 · RAG 의 시연 카드(VEC_DEMO_CARD) — 예시 질문의 DB 판 (2026-12-10).

카드 하나 = 질문 + 「무엇을 보여 주나」(title) + 볼 곳(note) + 그 질문을 돌릴 설정(방식 · 질문 다듬기 · 재정렬 · 문서 고르기).
옛 예시 질문은 코드에 박힌 문장 10개였고 그중 6개가 지금 없는 문서의 것이었다 — 카드는 **문서에 딸린다**:
`doc_pattern`(파일 이름 LIKE 패턴, NULL = 어느 문서든)이 올라와 있는 문서와 맞을 때만 화면에 나온다.
고객 문서의 질문을 공개 저장소의 코드에 적지 않으려는 뜻도 있다 — 카드는 DB 에만 있다(시드 `sql/setup/61` 은 일반 표본 문서 것만).
"""
from __future__ import annotations

import logging

from app.redact import redact

logger = logging.getLogger(__name__)

MODES = ("vector", "keyword", "hybrid", "hvi", "compare")
TITLE_MAX = 100
QUESTION_MAX = 1000
NOTE_MAX = 400
PATTERN_MAX = 200

# 패턴에 맞는 문서가 여럿이면 가장 나중에 올린 것(doc_id 가 큰 것) — 같은 문서를 다시 올려도 카드는 그대로 듣는다
LIST_SQL = """SELECT c.id, c.doc_pattern, c.title, c.question, c.note, c.search_mode, c.use_rewrite, c.use_rerank, c.pin_doc, c.sort_order,
       d.doc_id, d.filename
FROM (SELECT c.*, (SELECT MAX(d.doc_id) FROM documents d
                   WHERE c.doc_pattern IS NOT NULL AND UPPER(d.filename) LIKE UPPER(c.doc_pattern)) AS matched_doc
      FROM vec_demo_card c) c
LEFT JOIN documents d ON d.doc_id = c.matched_doc
ORDER BY c.sort_order, c.id"""


def validate(card: dict) -> list[str]:
    """틀린 것을 한 번에 전부 돌려준다(빈 목록 = 통과)."""
    errors = []
    title = (card.get("title") or "").strip()
    question = (card.get("question") or "").strip()
    if not title:
        errors.append("「보여 줄 것」 이 비었습니다.")
    elif len(title) > TITLE_MAX:
        errors.append(f"「보여 줄 것」 은 {TITLE_MAX}자까지입니다.")
    if not question:
        errors.append("질문이 비었습니다.")
    elif len(question) > QUESTION_MAX:
        errors.append(f"질문은 {QUESTION_MAX}자까지입니다.")
    if len(card.get("note") or "") > NOTE_MAX:
        errors.append(f"「볼 곳」 은 {NOTE_MAX}자까지입니다.")
    if len(card.get("doc_pattern") or "") > PATTERN_MAX:
        errors.append(f"문서 이름 패턴은 {PATTERN_MAX}자까지입니다.")
    if (card.get("mode") or "vector") not in MODES:
        errors.append(f"모르는 검색 방식입니다: {card.get('mode')}")
    if card.get("pin_doc") and not (card.get("doc_pattern") or "").strip():
        errors.append("문서를 고정하려면 문서 이름 패턴이 있어야 합니다.")
    return errors


def clean(card: dict) -> dict:
    """저장할 값 — 앞뒤 공백을 걷고, 비교 방식에는 재정렬을 끈다(답변이 없는 방식이다)."""
    mode = card.get("mode") or "vector"
    return {
        "pat": (card.get("doc_pattern") or "").strip() or None,
        "title": (card.get("title") or "").strip(),
        "q": (card.get("question") or "").strip(),
        "note": (card.get("note") or "").strip() or None,
        "m": mode,
        "rw": 1 if card.get("rewrite") else 0,
        "rr": 1 if card.get("rerank") and mode != "compare" else 0,
        "pin": 1 if card.get("pin_doc") else 0,
        "so": int(card.get("sort_order") or 100),
    }


def to_card(row: tuple) -> dict:
    """LIST_SQL 한 줄 → 화면이 쓰는 모양. available = 지금 돌릴 수 있나(패턴이 없거나 맞는 문서가 올라와 있다)."""
    cid, pat, title, question, note, mode, rw, rr, pin, so, doc_id, filename = row
    return {
        "id": int(cid), "doc_pattern": pat, "title": title, "question": question, "note": note,
        "mode": mode or "vector", "rewrite": bool(rw), "rerank": bool(rr), "pin_doc": bool(pin), "sort_order": int(so or 0),
        "doc_id": int(doc_id) if doc_id is not None else None, "doc_name": filename,
        "available": pat is None or doc_id is not None,
    }


def is_missing_table(e: Exception) -> bool:
    return "ORA-00942" in str(e)


# === 문서에 연결된 것 (삭제 전 경고) — 읽기만 한다 ===

LINKED_RULES_SQL = """SELECT d.vec_doc_id, d.title FROM di_doc d
WHERE d.vec_doc_id IS NOT NULL ORDER BY d.space_key, d.doc_code, d.version_label"""
LINKED_CARDS_SQL = """SELECT d.doc_id, c.id FROM documents d
JOIN vec_demo_card c ON c.doc_pattern IS NOT NULL AND UPPER(d.filename) LIKE UPPER(c.doc_pattern)
ORDER BY d.doc_id, c.id"""


async def document_links(pool) -> dict:
    """{"rules": {doc_id: [내규 제목]}, "cards": {doc_id: [카드 id]}} — 확인하지 못한 쪽은 None.

    테이블이 없으면(라이브 데모 · 카드를 쓰지 않는 DB) 연결 없음({})이다.
    """
    out: dict = {"rules": None, "cards": None}
    for key, sql in (("rules", LINKED_RULES_SQL), ("cards", LINKED_CARDS_SQL)):
        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cur:
                    await cur.execute(sql)
                    found: dict = {}
                    for doc_id, value in await cur.fetchall():
                        found.setdefault(int(doc_id), []).append(value)
            out[key] = found
        except Exception as e:
            if is_missing_table(e):
                out[key] = {}
            else:
                logger.warning("[vector links] %s 조회 실패: %s", key, (redact(str(e)).splitlines() or ["?"])[0][:200])
    return out


def attach_links(docs: list[dict], links: dict) -> list[dict]:
    """문서 목록의 문서마다 linked 를 붙인다. 확인하지 못한 쪽의 값은 None(연결 없음과 가른다)."""
    rules, cards = links.get("rules"), links.get("cards")
    return [{**d, "linked": {"rules": None if rules is None else rules.get(d["doc_id"], []),
                             "card_ids": None if cards is None else cards.get(d["doc_id"], [])}} for d in docs]


async def list_cards(pool) -> list[dict]:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(LIST_SQL)
            return [to_card(r) for r in await cur.fetchall()]


async def create_card(pool, card: dict) -> int:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            out = cur.var(int)
            await cur.execute("""INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
                                 VALUES (:pat, :title, :q, :note, :m, :rw, :rr, :pin, :so) RETURNING id INTO :out""", {**clean(card), "out": out})
            await conn.commit()
            v = out.getvalue()
            return int(v[0] if isinstance(v, list) else v)


async def update_card(pool, card_id: int, card: dict) -> bool:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("""UPDATE vec_demo_card SET doc_pattern = :pat, title = :title, question = :q, note = :note, search_mode = :m,
                                        use_rewrite = :rw, use_rerank = :rr, pin_doc = :pin, sort_order = :so WHERE id = :id""",
                              {**clean(card), "id": int(card_id)})
            n = cur.rowcount
            await conn.commit()
            return n > 0


async def delete_card(pool, card_id: int) -> bool:
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM vec_demo_card WHERE id = :id", {"id": int(card_id)})
            n = cur.rowcount
            await conn.commit()
            return n > 0
