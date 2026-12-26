"""사용 설명서(docs/guides)의 링크 · 그림 · 앵커 검사 — 2026-12-06, ⑥ DB성능관리 설명서 다섯 편과 함께.

문서는 GitHub 에서도 읽히게 쓰고, 매뉴얼 화면(web/src/lib/guideDoc.ts)이 그 링크를 앱 안에서 돌게 바꾼다.
여기서는 그 링크가 실제로 닿는지 본다 — 그림 파일이 있나, 다른 문서가 화이트리스트에 있나, `#제목` 이 그 문서에 있나,
앱 화면 링크의 서브탭이 있나, ⑥ 의 「사용 설명서」 단추(web/src/lib/perf.ts 의 PERF_HELP)가 가리키는 제목이 있나.
서버 · DB 없이 돈다.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import pytest

from app.routes import _GUIDE_WHITELIST

ROOT = Path(__file__).resolve().parent.parent
GUIDES = ROOT / "docs" / "guides"
IMG = GUIDES / "img"
PERF_TS = ROOT / "web" / "src" / "lib" / "perf.ts"
MENU_TS = ROOT / "web" / "src" / "lib" / "menu.ts"
LIVE_TS = ROOT / "web" / "src" / "lib" / "live.ts"

LINK = re.compile(r"(!?)\[([^\]]*)\]\(([^)\s]+)\)")


def slug(text: str) -> str:
    """lib/guideDoc.ts 의 slugify 와 같은 규칙(GitHub 의 앵커) — 소문자, 글자 · 숫자 · 밑줄 · 공백 · 하이픈만, 공백 → 하이픈."""
    t = unicodedata.normalize("NFC", text.strip().lower())
    keep = "".join(ch for ch in t if unicodedata.category(ch)[0] in "LMN" or unicodedata.category(ch) == "Pc" or ch in " -")
    return keep.replace(" ", "-")


def _plain(md_inline: str) -> str:
    """제목 줄의 인라인 표기를 걷는다(화면에서는 textContent 로 읽는다)."""
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", md_inline)
    return re.sub(r"[*`]", "", s)


def _lines(path: Path):
    """코드 블록 밖의 줄만."""
    fence = False
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            yield n, line


def headings(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    out = set()
    for _, line in _lines(path):
        m = re.match(r"(#{1,6})\s+(.*?)\s*#*\s*$", line)
        if not m:
            continue
        base = slug(_plain(m.group(2)))
        n = seen.get(base, 0)
        seen[base] = n + 1
        out.add(f"{base}-{n}" if n else base)
    return out


def guide_files() -> list[Path]:
    return sorted(p for p in GUIDES.glob("*.md") if re.match(r"\d\d_", p.name))


def _by_prefix(prefix: str) -> Path | None:
    hit = sorted(GUIDES.glob(f"{prefix}*.md"))
    return hit[0] if hit else None


def _perf_subs() -> set[str]:
    return set(re.findall(r"id: '([a-z]+)', label:", PERF_TS.read_text(encoding="utf-8")))


def _app_paths() -> set[str]:
    return set(re.findall(r"path: '(/[a-z0-9]+)'", MENU_TS.read_text(encoding="utf-8")))


def test_slug_는_GitHub_앵커와_같다():
    assert slug("4. 따라 하기 2 — 진단결과 보기") == "4-따라-하기-2--진단결과-보기"
    assert slug("5단계 — 결과서 만들기") == "5단계--결과서-만들기"
    assert slug("「SQL튜닝」 은 언제 되나요") == "sql튜닝-은-언제-되나요"
    assert slug("EXAchk 항목 고르기") == "exachk-항목-고르기"


def test_성능관리_설명서_다섯_편이_화이트리스트에_있다():
    keys = {k: v[0] for k, v in _GUIDE_WHITELIST.items()}
    for key, prefix in (("perf-start", "05"), ("perf-hc", "06"), ("perf-urgent", "07"), ("perf-kms", "08"), ("perf-faq", "09")):
        assert keys.get(key) == prefix, key
        assert _by_prefix(prefix), f"{prefix}_*.md 가 없다"


@pytest.mark.parametrize("path", guide_files(), ids=lambda p: p.name)
def test_문서의_링크가_닿는다(path: Path):
    """그림 · 다른 문서 · 제목 · 앱 화면 — 문서 하나의 링크 전부."""
    mine = headings(path)
    prefixes = {v[0] for v in _GUIDE_WHITELIST.values()}
    subs, apps = _perf_subs(), _app_paths()
    errors = []
    for n, line in _lines(path):
        for m in LINK.finditer(line):
            bang, target = m.group(1), m.group(3)
            where = f"{path.name}:{n} {target}"
            if bang:
                if target.startswith("img/"):
                    if not (GUIDES / target).is_file():
                        errors.append(f"그림 파일이 없다 — {where}")
                continue
            if re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
                continue                                    # 바깥 주소
            if target.startswith("#"):
                if target[1:] not in mine:
                    errors.append(f"이 문서에 그 제목이 없다 — {where}")
                continue
            if target.startswith("/"):
                path_part, _, query = target.partition("?")
                if path_part not in apps:
                    errors.append(f"앱에 없는 화면 — {where}")
                sub = re.search(r"(?:^|&)sub=([a-z]+)", query)
                if path_part == "/perf" and sub and sub.group(1) not in subs:
                    errors.append(f"⑥ 에 없는 서브탭 — {where}")
                continue
            m2 = re.match(r"(?:\./)?([^/?#]+\.md)(?:#(.*))?$", target)
            if not m2:
                continue                                    # docs/ 밖 · 위 폴더 문서 — 화면이 바꾸지 않는다(GitHub 에서만)
            name, anchor = m2.group(1), m2.group(2)
            dest = GUIDES / name
            if not dest.is_file():
                errors.append(f"문서가 없다 — {where}")
                continue
            if name[:2] not in prefixes:
                errors.append(f"매뉴얼 화이트리스트에 없는 문서 — {where}")
            if anchor and anchor not in headings(dest):
                errors.append(f"그 문서에 그 제목이 없다 — {where}")
    assert not errors, "\n".join(errors)


def test_설명서_그림은_어느_문서에선가_쓴다():
    used = set()
    for path in guide_files():
        for _, line in _lines(path):
            used |= {m.group(3) for m in LINK.finditer(line) if m.group(1) and m.group(3).startswith("img/")}
    files = {f"img/{p.relative_to(IMG).as_posix()}" for p in IMG.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    assert not (files - used), f"아무 문서도 쓰지 않는 그림: {sorted(files - used)}"


def test_사용_설명서_단추가_가리키는_제목이_있다():
    """⑥ 의 「사용 설명서」 단추(lib/perf.ts 의 PERF_HELP) — 문서 key 와 제목 앵커."""
    src = PERF_TS.read_text(encoding="utf-8")
    block = re.search(r"export const PERF_HELP[^{]*\{(.*?)\n\}", src, re.S)
    assert block, "PERF_HELP 를 찾지 못했다"
    pairs = re.findall(r"'?([a-z/]+)'?: '([a-z-]+)(?:#([^']*))?'", block.group(1))
    assert len(pairs) >= 6, pairs
    subs = _perf_subs()
    for where, key, anchor in pairs:
        assert where.split("/")[0] in subs, where
        spec = _GUIDE_WHITELIST.get(key)
        assert spec, f"{where} → 화이트리스트에 없는 문서 {key}"
        dest = _by_prefix(spec[0])
        assert dest, key
        if anchor:
            assert anchor in headings(dest), f"{where} → {dest.name} 에 「{anchor}」 제목이 없다"


def test_라이브_데모의_사용_설명서_단추가_가리키는_제목이_있다():
    """⑦ 의 「사용 설명서」 단추(lib/live.ts 의 LIVE_HELP) — 서브탭마다 문서 key 와 제목 앵커."""
    src = LIVE_TS.read_text(encoding="utf-8")
    block = re.search(r"export const LIVE_HELP[^{]*\{(.*?)\n\}", src, re.S)
    assert block, "LIVE_HELP 를 찾지 못했다"
    pairs = re.findall(r"'?([a-z/]+)'?: '([a-z-]+)(?:#([^']*))?'", block.group(1))
    tabs = set(re.findall(r"id: '([a-z]+)', label:", re.search(r"DOCIMPACT_TABS = \[(.*?)\]", src, re.S).group(1)))
    assert tabs <= {w for w, _, _ in pairs}, "설명서가 없는 서브탭이 있다"
    for where, key, anchor in pairs:
        spec = _GUIDE_WHITELIST.get(key)
        assert spec, f"{where} → 화이트리스트에 없는 문서 {key}"
        dest = _by_prefix(spec[0])
        assert dest and anchor in headings(dest), f"{where} → {key} 에 「{anchor}」 제목이 없다"
