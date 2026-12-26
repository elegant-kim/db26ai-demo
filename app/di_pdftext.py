"""문서 변경 영향도 분석 — PDF 에서 글의 줄을 뽑는다(조문 나누기의 재료). 설계 `docs/design/10` 6.1. DB · LLM 을 쓰지 않는다.

PDF 의 글은 **종이의 줄**로 온다 — 한 조문이 여러 줄에 걸치고, 줄의 머리가 우연히 번호처럼 보이기도 한다(「2021.」 에서 줄이 넘어가 다음 줄이
「3. 25.>」 로 시작한다). 그래서 줄마다 「앞 줄에서 넘어온 줄일 수 있는가」(`Line.wrapped`)를 같이 준다: 앞 줄의 끝에 이 줄의 첫 낱말이 들어갈
자리가 남아 있었으면 넘어온 줄이 아니다(새 문단이다). 줄 사이가 보통보다 벌어져 있어도 새 문단이다. 둘 다 아니면 넘어온 줄일 수 있다 —
그때는 조문 나누기가 번호의 차례로 가린다.

  · `read_pdf(source)` — pdfplumber 로 줄 · 가로 자리 · 쪽을 읽는다. 쪽 번호뿐인 줄과 쪽마다 되풀이되는 머리 · 꼬리 줄은 뺀다. 제어 문자는 걷어 낸다
    (받은 글의 깨진 글자 — 설계 9.1). 동기 함수다 — 앱에서는 `asyncio.to_thread` 로 부른다(개발노하우 3.3).
  · `from_text(text)` — 글(한 줄 = 한 문단)에서 같은 모양의 줄을 만든다. 테스트와, 이미 글로 가진 문서에 쓴다.
줄을 잇는 법: 넘어온 줄은 앞 줄에 **빈칸 하나**로 잇는다. 낱말 가운데에서 줄을 바꾸는 PDF(한글 문서에서 흔하다)에서는 낱말 사이에 빈칸이 끼어든다 —
그런 문서를 받으면 여기서 다시 본다(지금 확인한 것은 낱말 단위로 줄을 바꾼 PDF 다).
"""
from __future__ import annotations

import io
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f\u200b\ufeff]")
_PAGE_NO = re.compile(r"^[\s\-–—·]*(?:제\s*)?\d{1,4}(?:\s*/\s*\d{1,4})?(?:\s*쪽)?[\s\-–—·]*$")
_SPACE_EM = 0.25          # 빈칸 하나의 너비(글자 높이에 견준 값) — 넘어온 줄인지 따질 때 쓴다
_EDGE_SLACK = 1.5         # 오른쪽 끝을 견줄 때의 여유(pt)
_PARA_GAP = 1.3           # 줄 사이가 보통 간격의 이만큼을 넘으면 문단이 바뀐 것이다


@dataclass(frozen=True)
class Line:
    text: str
    page: int = 0                    # 1부터. 글에서 만든 줄은 0
    x0: float = 0.0
    x1: float = 0.0
    top: float = 0.0
    wrapped: bool | None = None      # 앞 줄에서 넘어온 줄일 수 있나 — True 그럴 수 있다 · False 아니다(새 문단) · None 모른다
    centered: bool = False           # 가운데에 놓인 줄(제목 · 장 머리)


def clean(text: str) -> str:
    """제어 문자를 걷어 내고 빈칸을 하나로."""
    return re.sub(r"[ \t\u00a0\u3000]+", " ", _CONTROL.sub("", text)).strip()


def from_text(text: str) -> list[Line]:
    """글의 줄 — 한 줄이 한 문단이다(넘어온 줄이 없다)."""
    return [Line(s, wrapped=False) for s in (clean(x) for x in text.splitlines()) if s]


def _first_word_width(chars: list[dict]) -> float:
    """줄의 첫 낱말의 너비 — 글자 사이가 벌어지거나 빈칸이 나오는 데까지."""
    if not chars:
        return 0.0
    start = end = None
    for ch in chars:
        if not ch.get("text", "").strip():
            if start is not None:
                break
            continue
        if start is None:
            start = ch["x0"]
        elif ch["x0"] - end > 0.3 * max(ch.get("size") or (ch["bottom"] - ch["top"]), 1.0):
            break
        end = ch["x1"]
    return 0.0 if start is None or end is None else end - start


def read_pdf(source: str | Path | bytes) -> tuple[list[Line], int]:
    """PDF → (줄, 쪽 수). 줄은 읽는 차례대로다."""
    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)      # 글꼴 상자를 못 읽었다는 경고가 줄마다 찍힌다
    raw: list[list[dict]] = []
    widths: list[float] = []
    with pdfplumber.open(io.BytesIO(source) if isinstance(source, bytes) else str(source)) as pdf:
        for page in pdf.pages:
            widths.append(float(page.width))
            rows = []
            for ln in page.extract_text_lines():
                text = clean(ln["text"])
                if text:
                    chars = ln.get("chars") or []
                    size = max((c.get("size") or (c["bottom"] - c["top"]) for c in chars), default=10.0)
                    rows.append({"text": text, "x0": float(ln["x0"]), "x1": float(ln["x1"]), "top": float(ln["top"]),
                                 "first": _first_word_width(chars), "size": float(size)})
            raw.append(rows)
    pages = len(raw)
    _strip_furniture(raw)
    edges = sorted(r["x1"] for rows in raw for r in rows)
    right = edges[int(len(edges) * 0.98)] if edges else 0.0            # 본문의 오른쪽 끝(튀는 줄 하나에 끌려가지 않게)
    left, step = _indents([r["x0"] for rows in raw for r in rows])
    aligned = _aligned(raw, widths)
    gaps = sorted(b["top"] - a["top"] for rows in raw for a, b in zip(rows, rows[1:], strict=False) if b["top"] > a["top"])
    pitch = gaps[len(gaps) // 2] if gaps else 0.0                       # 줄 사이의 보통 간격
    out: list[Line] = []
    prev: dict | None = None
    for k, rows in enumerate(raw, 1):
        mid = widths[k - 1] / 2
        for n, r in enumerate(rows):
            wrapped = None if prev is None else prev["x1"] + _SPACE_EM * prev["size"] + r["first"] > right - _EDGE_SLACK
            if wrapped and n and pitch and r["top"] - prev["top"] > _PARA_GAP * pitch:
                wrapped = False                                        # 줄 사이가 벌어졌다 — 새 문단이다
            centered = abs((r["x0"] + r["x1"]) / 2 - mid) < 3.0 and r["x0"] > left + 12.0 and not _is_indent(r["x0"], left, step) and round(r["x0"]) not in aligned
            if centered or (prev is not None and prev.get("centered")):
                wrapped = False                                        # 가운데 줄과 그 다음 줄은 새 문단이다
            r["centered"] = centered
            out.append(Line(r["text"], k, r["x0"], r["x1"], r["top"], wrapped, centered))
            prev = r
    return out, pages


def _indents(xs: list[float]) -> tuple[float, float]:
    """본문의 왼쪽 끝과 들여쓰기 한 단의 너비 — 가장 흔한 줄 머리 자리 둘에서 읽는다(들여 쓴 줄이 우연히 가운데에 걸려도 제목으로 보지 않게)."""
    common = [x for x, _ in Counter(round(x, 1) for x in xs).most_common(2)]
    if not common:
        return 0.0, 0.0
    left = min(common)
    step = abs(common[0] - common[-1]) if len(common) == 2 else 0.0
    return left, (step if 5.0 <= step <= 40.0 else 0.0)


def _aligned(raw: list[list[dict]], widths: list[float]) -> set[int]:
    """들여 쓴 줄이 시작하는 자리 — 같은 자리에서 시작하는데 쪽의 가운데에 걸리지 않은 줄이 둘 이상이면 가운데 맞춤이 아니라 들여쓰기다.

    가운데 맞춘 줄은 너비가 같을 때만 같은 자리에서 시작하고, 그때는 모두 가운데에 걸린다. 단이 셋 넘는 문서(제목 · 본문 · 항목 · 넘어온 줄)는
    흔한 자리 둘만으로 한 단의 너비를 알 수 없어, 우연히 가운데에 걸린 「2.1.1 …」 의 줄을 장의 머리로 읽었다.
    """
    seen = Counter(round(r["x0"]) for k, rows in enumerate(raw) for r in rows if abs((r["x0"] + r["x1"]) / 2 - widths[k] / 2) >= 3.0)
    return {x for x, n in seen.items() if n >= 2}


def _is_indent(x0: float, left: float, step: float) -> bool:
    if abs(x0 - left) < 1.5:
        return True
    return bool(step) and any(abs(x0 - (left + k * step)) < 1.5 for k in range(1, 6))


def _strip_furniture(raw: list[list[dict]]) -> None:
    """쪽 번호뿐인 줄(쪽의 첫 줄 · 끝 줄)과 쪽마다 되풀이되는 머리 · 꼬리 줄을 뺀다."""
    for rows in raw:
        while rows and _PAGE_NO.match(rows[-1]["text"]):
            rows.pop()
        while rows and _PAGE_NO.match(rows[0]["text"]) and len(rows) > 1:
            rows.pop(0)
    if len(raw) < 3:
        return
    for at in (0, -1):
        seen = Counter(re.sub(r"\d+", "#", rows[at]["text"]) for rows in raw if rows)
        common = {t for t, n in seen.items() if n >= max(3, 0.6 * len(raw))}
        for rows in raw:
            if rows and re.sub(r"\d+", "#", rows[at]["text"]) in common:
                rows.pop(at)
