"""문서 변경 영향도 분석 — AI Vector Search 와 연결한다: 조항 단위 청킹, 문서 세트의 내규를 ② Vector Search 에 올리기, 개정된 글로 내규 조항 찾기.
설계 `docs/design/10` 10.6.

  clause_chunks(문서)       조항 단위 청킹 — 항(매뉴얼은 5.3 꼴의 번호, 항이 없는 조는 호)마다 조각 하나. 첫 줄에 문서 이름과 조의 번호와 제목을 단다
  read_clauses(PDF)        PDF 를 그렇게 자른다 — ② 「적재」 의 청킹 「조항 단위」 가 이 함수를 쓴다(`vector_search.upload_document(chunker="clause")`)
  link · linked            문서 세트의 문서(DI_DOC)와 ② 의 문서(DOCUMENTS)를 연결한다 — `DI_DOC.vec_doc_id`. ② 의 테이블에는 아무 표시도 하지 않는다
  search                   그 문서들의 조각에서만 찾는다(정확 검색) → 질문마다 내규 조의 순위
  fuse                     순위 여럿을 순위 융합(RRF)으로 합친다

500자로 자르면 한 조각에 조가 여섯까지 섞여 무엇이 닮았는지 흐려진다. 조항 단위가 나았다 — 재 본 값은 설계 10.6.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.di_book import Book, Unit
from app.di_diff import plain
from app.di_pdftext import read_pdf
from app.di_split import XDoc, XUnit, cite_label, split

CLAUSE_MAX = 800                 # 조각의 최대 글자 수. E5_BASE 는 한글 약 1,000자 뒤를 읽지 않는다(2026-12-09 실측)
RRF_K = 60


# ── 조항 단위 청킹 ───────────────────────────────────────────────────────────
def chunk_head(title: str, label: str, name: str = "") -> str:
    """조각의 첫 줄 — `여비 지급 지침 제8조(출장 신청)` · `출장 매뉴얼 4. 정산` · `출장 서식 서식 1(출장 신청서)`."""
    return f"{title} {label}".strip() + ("" if not name else f" {name}" if label.endswith(".") else f"({name})")


def clause_chunks(x: XDoc, title: str = "") -> list[dict]:
    """[{text, page_num}] — 조마다: 조 스스로의 글, 그리고 바로 아래 단위마다 그 아랫단위까지. 긴 것은 아랫단위의 경계에서 나누고 첫 글을 되풀이한다."""
    out: list[dict] = []
    for top in x.tops:
        if top.tomb:
            continue
        head = chunk_head(title or x.title, cite_label(top), top.title)
        kids = [k for k in top.children if not k.tomb]
        own = plain(top.text)
        if own or not kids:
            out += _pieces(head, own, [], top.page)
        for k in kids:
            out += _pieces(head, _line(k), [_block(c) for c in k.children if not c.tomb], k.page or top.page)
    return out


def _line(u: XUnit) -> str:
    return f"{u.marker} {plain(u.text)}".strip()


def _block(u: XUnit) -> str:
    return "\n".join([_line(u), *(_block(c) for c in u.children if not c.tomb)])


def _pieces(head: str, first: str, rest: list[str], page: int) -> list[dict]:
    """머리 + 첫 글 + 아랫단위들. CLAUSE_MAX 를 넘으면 아랫단위의 경계에서 나눈다 — 나눈 조각마다 머리와 첫 글을 단다."""
    lead = f"{head}\n{first}".strip()
    if len(lead) > CLAUSE_MAX:                                     # 나눌 자리가 없는 긴 문장 — 문장의 끝에서
        room, parts = max(200, CLAUSE_MAX - len(head) - 1), [""]
        for s in re.split(r"(?<=[.다])\s+", first):
            if parts[-1] and len(parts[-1]) + len(s) + 1 > room:
                parts.append("")
            parts[-1] = f"{parts[-1]} {s}".strip()
        return [{"text": f"{head}\n{p}", "page_num": page} for p in parts] + (_pieces(head, "", rest, page) if rest else [])
    groups: list[list[str]] = [[]]
    for r in rest:
        if groups[-1] and len(lead) + sum(len(g) + 1 for g in groups[-1]) + len(r) + 1 > CLAUSE_MAX:
            groups.append([])
        groups[-1].append(r)
    return [{"text": "\n".join([lead, *g]), "page_num": page} for g in groups]


def title_of(filename: str) -> str:
    """파일 이름 → 문서 이름. 끝에 붙은 시행일(「… (2026-03-01).pdf」)은 뗀다."""
    return re.sub(r"\s*[\(_ ]\d{4}[-.]?\d{2}[-.]?\d{2}\)?$", "", Path(filename).stem).strip()


def read_clauses(path: str | Path, filename: str = "") -> list[dict]:
    """PDF → 조항 단위 조각. 조항 번호를 하나도 찾지 못하면 ValueError(부르는 쪽이 다른 방법으로 자른다). 동기 함수다 — 스레드로 부른다."""
    lines, pages = read_pdf(path)
    doc = split(lines, code="X", title=title_of(filename or str(path)), pages=pages)
    out = clause_chunks(doc)
    if not out:
        raise ValueError("조항 번호(제1조, 1.1 꼴)를 찾지 못했습니다")
    return out


# ── 조각 → 내규의 조 ─────────────────────────────────────────────────────────
def tops_of(book: Book) -> list[Unit]:
    """검색의 대상 — 내규의 조(매뉴얼의 큰 번호 · 서식 · 별표). 기준 버전에 있는 것만, 문서와 글의 차례. 부칙은 뺀다."""
    rows = [u for u in book.units.values() if u.parent is None and not u.added and u.kind != "Addendum" and book.docs[u.doc].internal]
    return sorted(rows, key=lambda u: (u.doc, u.seq))


_flat = lambda s: re.sub(r"\s+", "", s)      # noqa: E731


class Locator:
    """조각의 글이 내규의 어느 조인가. 조항 단위로 자른 조각은 첫 줄(`chunk_head`)로, 다른 방법으로 자른 조각은 그 안에 든 글로 안다(조가 여럿일 수 있다)."""
    WINDOW = 24

    def __init__(self, book: Book):
        self.heads: dict[tuple[str, str], str] = {}
        self.texts: dict[str, list[tuple[str, str]]] = {}
        for u in tops_of(book):
            self.heads[(u.doc, _flat(chunk_head(book.docs[u.doc].title, u.label, u.title)))] = u.node
            mine = self.texts.setdefault(u.doc, [])
            mine += [(t, u.node) for x in book.body(u.node) if len(t := _flat(plain(x.text))) >= 8]
            if u.marker:
                mine.append((_flat(u.marker), u.node))

    def find(self, doc: str, text: str) -> list[str]:
        if node := self.heads.get((doc, _flat(text.split("\n", 1)[0]))):
            return [node]
        flat, w = _flat(text), self.WINDOW
        hit = lambda t: t in flat or (len(t) >= w and any(t[i:i + w] in flat for i in range(0, len(t) - w + 1, w // 2)))      # noqa: E731
        return list(dict.fromkeys(n for t, n in self.texts.get(doc, []) if hit(t)))


# ── ② 의 문서와 연결 ─────────────────────────────────────────────────────────
async def link(conn, key: str, code: str, version: str, vec_doc_id: int | None) -> int:
    """문서 세트의 문서 한 버전 ↔ ② 의 문서. 커밋은 부르는 쪽이 한다."""
    with conn.cursor() as cur:
        await cur.execute("UPDATE di_doc SET vec_doc_id = :v WHERE space_key = :s AND doc_code = :c AND version_label = :r", {"v": vec_doc_id, "s": key, "c": code, "r": version})
        return cur.rowcount


async def linked(conn, key: str) -> list[dict]:
    """문서 세트의 내규와 ② 에 올라가 있는 문서 — 그래프의 기준 버전마다 한 줄. ② 에서 지운 문서는 연결되지 않은 것으로 본다."""
    with conn.cursor() as cur:
        await cur.execute(
            "SELECT d.doc_code, d.version_label, d.title, d.filename, v.doc_id, v.filename, "
            "       (SELECT COUNT(*) FROM doc_chunks c WHERE c.doc_id = v.doc_id AND c.embedding IS NOT NULL) "
            "FROM di_doc d LEFT JOIN documents v ON v.doc_id = d.vec_doc_id "
            "WHERE d.space_key = :s AND d.internal = 1 AND (d.graph_role = 'BASE' OR d.graph_role IS NULL) ORDER BY d.doc_code, d.version_label", {"s": key})
        return [dict(zip(("code", "version", "title", "filename", "vec_doc_id", "vec_filename", "chunks"), r, strict=True)) for r in await cur.fetchall()]


# ── 찾기 ─────────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Hit:
    """질문 하나에 대한 내규의 조 하나 — 그 조에서 가장 가까운 조각."""
    node: str
    similarity: float
    chunk_id: int
    page: int
    text: str


def search_sql() -> str:
    """문서 세트의 내규만 정확 검색한다 — 문서 조건이 붙은 검색이라 HNSW 를 타지 않고, 조각이 수백 개라 그편이 정확하고 빠르다."""
    model = settings.EMBEDDING_MODEL.replace("'", "").replace('"', "").replace(";", "")
    return (f"SELECT c.chunk_id, d.doc_code, c.page_num, DBMS_LOB.SUBSTR(c.chunk_text, 4000, 1) AS text,\n"
            f"       VECTOR_DISTANCE(c.embedding, (SELECT VECTOR_EMBEDDING({model} USING :q AS data) FROM dual), COSINE) AS distance\n"
            "FROM   doc_chunks c\n"
            "JOIN   di_doc d ON d.vec_doc_id = c.doc_id AND d.space_key = :space AND d.internal = 1\n"
            "ORDER  BY distance\n"
            "FETCH  EXACT FIRST :k ROWS ONLY")


async def search(conn, key: str, queries: Sequence[str], where: Locator, *, limit: int = 400) -> list[list[Hit]]:
    """질문마다 내규 조의 순위. 조 하나에 조각이 여럿이면 가장 가까운 조각의 자리로 센다."""
    out, sql = [], search_sql()
    with conn.cursor() as cur:
        cur.arraysize = 500
        for q in queries:
            await cur.execute(sql, {"q": q[:4000], "space": key, "k": limit})
            best: dict[str, Hit] = {}
            for chunk, doc, page, text, distance in await cur.fetchall():
                for node in where.find(doc, text or ""):
                    if node not in best:                           # 가까운 차례로 온다
                        best[node] = Hit(node, round(1 - float(distance), 4), chunk, page or 0, text or "")
            out.append(list(best.values()))
    return out


def fuse(rankings: Iterable[tuple[Sequence[str], float]]) -> list[str]:
    """(순위, 무게) 여럿 → 합친 순위. 무게 ÷ (60 + 순위)의 합."""
    score: Counter = Counter()
    for nodes, weight in rankings:
        for i, n in enumerate(nodes, 1):
            score[n] += weight / (RRF_K + i)
    return [n for n, _ in sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))]
