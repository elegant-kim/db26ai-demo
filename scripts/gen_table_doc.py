#!/usr/bin/env python3
"""매뉴얼의 「테이블 설계서」(docs/guides/11_테이블_설계서.md)의 표를 `app/table_catalog.py` 에서 다시 만든다. 표 밖의 글은 그대로 둔다.

    ./venv/bin/python scripts/gen_table_doc.py            # 표를 다시 쓴다
    ./venv/bin/python scripts/gen_table_doc.py --check    # 다르면 종료 코드 1 (테스트가 부른다)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import table_catalog as G  # noqa: E402

DOC = ROOT / "docs" / "guides" / "11_테이블_설계서.md"
_NAMES = ("테이블", "용도")


def _tables(*heads: str, lasting: bool = True) -> tuple:
    return _NAMES, [(f"`{n}`", e.desc) for n, e in G.TABLES.items() if n.startswith(heads) and e.lasting is lasting]


# 제목 → (열, 행) — 그 제목 다음에 처음 나오는 표를 바꾼다
SECTIONS = {
    "## 1. 이름 규칙": (("코드", "메뉴", "담는 것"), [(f"`{c}_*`", menu, what) for c, (menu, what) in G.CODES.items()]),
    "### 질의 대상 — Oracle 표본 스키마 SH": (_NAMES, [(f"`{n}`", G.TABLES[n].desc) for n in G.SH]),
    "### 질의 대상 — 유통 매장": _tables("NLQ_RETAIL_"),
    "### 앱의 기록": _tables("APP_AI_"),
    "## 3. AI Vector Search": _tables("VEC_"),
    "### Property Graph 예제": _tables("PGR_"),
    "### OCI 환경": _tables("ENV_"),
    "## 5. JSON Relational Duality": _tables("JDV_"),
    "## 6. 라이브 데모 — 문서 변경 영향도 분석": _tables("APP_DEMO", "DIA_"),
    "## 7. 실행하는 동안에만 있는 테이블": _tables("", lasting=False),
    "## 8. Oracle 이 만드는 테이블": (("이름", "메뉴", "용도"), [(f"`{p.shape}`", p.menu, p.desc) for p in G.PATTERNS if p.shape != "PYTEST_*"]),
    "## 9. 이 앱이 쓰지 않는 테이블": (_NAMES, [(f"`{n}`", e.desc) for n, e in G.TABLES.items() if e.menu == G.NONE]),
    "## 12. 바뀐 이름": (("옛 이름", "지금 이름"), [(f"`{a}`", f"`{b}`") for a, b in G.RENAMED.items()]),
}


def render(text: str) -> str:
    lines = text.split("\n")
    for title, (head, rows) in SECTIONS.items():
        at = lines.index(title)
        first = next(i for i in range(at + 1, len(lines)) if lines[i].startswith("|"))
        last = next((i for i in range(first, len(lines)) if not lines[i].startswith("|")), len(lines))
        made = ["| " + " | ".join(cells) + " |" for cells in (head, *rows)]
        lines[first:last] = [made[0], "|" + "---|" * len(head), *made[1:]]
    return "\n".join(lines)


def main() -> int:
    now = DOC.read_text(encoding="utf-8")
    want = render(now)
    if "--check" in sys.argv:
        print("같습니다" if now == want else "다릅니다 — scripts/gen_table_doc.py 로 다시 만드세요")
        return int(now != want)
    DOC.write_text(want, encoding="utf-8")
    print(f"{DOC.relative_to(ROOT)} — 테이블 {len(G.TABLES)}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
