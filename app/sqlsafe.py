"""SQL 에 문자열로 끼우는 이름의 검사 — bind 로 넘길 수 없는 자리(테이블 · 컬럼 · 뷰 · 모델 이름)에 쓴다 (2026-12-25).

DDL 과 `VECTOR_EMBEDDING(모델 USING …)` 은 이름을 bind 로 받지 않는다. 그런 자리에 요청에서 온 글을 그대로 넣으면
아무 문장이나 실행된다 — 넣기 전에 여기서 거른다. 거르지 못하면 ValueError(라우터가 400 으로 답한다).
"""
import re
from collections.abc import Iterable

# 따옴표 없는 Oracle 식별자: 글자로 시작, 글자 · 숫자 · _ $ #, 128자까지
_IDENT = re.compile(r"^[A-Za-z][A-Za-z0-9_$#]{0,127}$")


def ident(name: object, what: str = "이름") -> str:
    """따옴표 없는 식별자인지 보고 대문자로 돌려준다. 아니면 ValueError."""
    text = str(name or "").strip()
    if not _IDENT.match(text):
        raise ValueError(f"{what} 형식이 올바르지 않습니다 (영문으로 시작, 영문 · 숫자 · _ $ # 만): {text[:60]!r}")
    return text.upper()


def one_of(name: object, allowed: Iterable[str], what: str = "이름") -> str:
    """정해 둔 목록(대소문자 무시) 안의 이름인지 보고 목록의 표기로 돌려준다. 아니면 ValueError."""
    text = str(name or "").strip().upper()
    for item in allowed:
        if item.upper() == text:
            return item
    raise ValueError(f"{what} 값이 목록에 없습니다: {str(name)[:60]!r}")


def literal(text: object) -> str:
    """작은따옴표 문자열 리터럴 안에 넣을 글 — 따옴표를 겹친다(양쪽 따옴표는 붙이지 않는다)."""
    return str(text if text is not None else "").replace("'", "''")
