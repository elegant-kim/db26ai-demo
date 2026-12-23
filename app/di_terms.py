"""문서 변경 영향도 분석 — 글에서 용어를 뽑는다(정의 · 따르는 용어 · 쓰는 자리)와, 사전으로 맞추는 역할 · 적용 범위. 설계 `docs/design/10` 4.5 · 6.1.
DB · LLM 을 쓰지 않는다.

용어의 정의는 세 꼴이다:
  · 정의 조의 호 — `"투자광고"란 … 말한다` · `"○○"이라 함은 …`(단위의 첫머리).
  · 이름 뒤 괄호의 정의 — `상담 창구(고객을 직접 만나는 자리를 말한다. 이하 이 장에서 같다)`. 「포함한다 · 제외한다 · 한한다. 이하 같다」 는 흔한 낱말의 범위를
    고치는 것이라(「회사(해외 지점은 제외한다. 이하 같다)」) 용어로 보지 않는다.
  · 본문 안의 약칭 — `…(이하 "디지털 채널"이라 한다)` · `(이하 이 장에서 "투자광고"라 한다)`. 문서 이름의 약칭(`(이하 "법"이라 한다)`)은 용어가 아니다
    (인용 풀기가 쓴다 — `di_cite.declared_aliases`).
통하는 자리(문서 전체 · 편 · 장 · 절 · 관 · 조)는 「이하 이 장에서」 가 정한다 — 안 적었으면 문서 전체다.

따르는 용어(`adopts`): 정의하는 글이 **다른 문서의 조문**을 가리키고 그 조문(이 든 조)이 용어를 정의하고 있으면, 이름이 같거나 그 이름이 정의문에
적혀 있을 때 그 용어를 따른다 — `"광고물"이란 표준규정 제2조제1호에서 정한 것을 말한다` · `…기준 제20조제1항의 지분증권등(이하 "매매제한 대상 증권"이라 한다)`.

쓰는 자리(`uses`): 단위의 글에서 통하는 용어의 이름을 **긴 것부터** 맞춘다. 통하는 용어 = 자기 문서의 용어(통하는 자리 안) + 다른 문서의 용어
(내부 문서가 가리킨 내부 문서와 윗단계의 내부 문서는 문서 전체에서, 외부 규범은 그 규범을 가리킨 조 안에서만 — `extract_uses`).
같은 이름이 둘이면 가까운 쪽이 이긴다: 자기 문서 → 내부 문서 → 외부 문서, 그리고 다른 것을 따르는 용어가 따라지는 용어보다 먼저다.
이름을 한 번도 적지 않은 문서의 용어를 받아 쓴 것은 글로는 알 수 없다 — 규칙이 뽑지 못한다.
낫표 · 따옴표로 묶은 고유 이름 안의 낱말은 용어를 쓴 것으로 보지 않는다(「온라인 광고물 안내서」 는 문서 이름이다).
문서 이름 바로 뒤에 온 용어(「○○규정에서 정한 투자광고」)는 `named` — 조 번호 없이 문서 이름으로만 가리킨 다른 문서의 용어다(설계 4.5).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from app.di_cite import _DECL, DOC_RANK, Cite, Library, decl_scope, declared_aliases, in_scope
from app.di_split import XDoc, XUnit

_DEF_HEAD = re.compile(r"^(?:이\s?[가-힣]{1,3}에서\s)?[\"“”]([^\"“”]{1,40})[\"“”]\s?(?:\([^)]{0,40}\)\s?)?(?:이란|란|이라\s?함은|라\s?함은|이라\s?하면|라\s?하면)[\s,]")
_DEF_HEAD_SCOPE = re.compile(r"^이\s?(편|장|절|관|조)에서\s")
_DEF_PAREN = re.compile(r"(?:말한다|말하며|의미한다|의미하며|뜻한다|뜻하며)\s?[.,]?\s?이하\s?(?:이\s?(?P<scope>편|장|절|관|조|항|호)\s?에서\s?)?같다\s?\.?\s?\)")
_NAME_BEFORE = re.compile(r"([가-힣A-Za-z0-9·ㆍ]+(?:\s[가-힣A-Za-z0-9·ㆍ]+){0,3})\s?$")
_NOT_NAME = re.compile(r"(?:은|는|이|가|을|를|의|에|로|서|도|며|고|한|된|할|인|따라|다|및|또는|과|와|각|해당|다음|경우|위하여)$")     # 이름의 앞에서 끊어 주는 말
_QUOTED = re.compile(r"「[^」]*」|\"[^\"]*\"|“[^”]*”|‘[^’]*’")
_SCOPE_OF = {"편": "part", "장": "chapter", "절": "section", "관": "subsection", "조": "article"}
_SCOPE_RANK = {"article": 0, "subsection": 1, "section": 2, "chapter": 3, "part": 4, "doc": 5}


@dataclass(frozen=True)
class TermDef:
    doc: str                 # 정의한 문서
    label: str
    unit: str                # 정의한 단위의 자리
    scope: str               # 통하는 자리: doc · part · chapter · section · subsection · article
    how: str                 # definition(정의 조의 호) · abbrev(본문 안의 약칭)
    start: int
    end: int
    adopts: tuple[tuple[str, str], ...] = ()      # 따르는 용어 (문서, 이름)
    adopts_at: tuple[str, ...] = ()               # 그 용어를 정의한 단위의 자리(adopts 와 같은 차례) — 한 문서에 같은 이름이 둘이어도 가른다
    using: tuple[str, ...] = ()                   # 정의문이 쓰는 같은 문서의 다른 용어


@dataclass(frozen=True)
class TermUse:
    unit: str                # 쓴 단위의 자리
    doc: str                 # 용어를 정의한 문서
    label: str
    start: int
    end: int
    named: bool = False      # 문서 이름으로만 가리킨 다른 문서의 용어
    home: str = ""           # 그 용어를 정의한 단위의 자리(정의한 문서에서) — 한 문서에 같은 이름이 둘이어도 가른다


def _open_paren(text: str, close: int) -> int:
    """닫는 괄호의 짝이 되는 여는 괄호의 자리(없으면 -1)."""
    depth = 0
    for i in range(close, -1, -1):
        depth += (text[i] == ")") - (text[i] == "(")
        if depth == 0:
            return i
    return -1


def _paren_defs(u: XUnit, whole: str) -> list[tuple[str, str, int]]:
    """이름 뒤 괄호의 정의 → (이름, 통하는 자리, 이름의 시작). 그 항 · 호 안에서만 통하는 것은 다른 조문이 쓸 수 없어 뺀다."""
    out = []
    for m in _DEF_PAREN.finditer(u.text):
        a = _open_paren(u.text, m.end() - 1)
        w = _NAME_BEFORE.search(u.text[:a]) if a > 0 and m.group("scope") not in ("항", "호") else None
        if w is None:
            continue
        words = w.group(1).split()
        k = len(words) - 1
        while k > 0 and not _NOT_NAME.search(words[k - 1]):
            k -= 1
        names = [" ".join(words[i:]) for i in range(k, len(words))]              # 긴 것부터 — 「홍보 영상 목록」 → 「영상 목록」 → 「목록」
        name = next((x for x in names if whole.count(x) > 1), names[-1])         # 다른 데서도 그렇게 부르는 가장 긴 이름
        if len(names) > 1 and name == names[-1] and len(name) <= 2:              # 「방법」 · 「관리」 처럼 혼자서는 이름이 못 되는 말
            name = names[-2]
        out.append((name, _SCOPE_OF.get(m.group("scope") or "", "doc"), u.text.rindex(name, 0, a)))
    return out


def definiens(text: str, d: TermDef) -> str:
    """용어가 가리키는 것을 적은 글 — 이름과 「이하 … 같다 · 라 한다」 는 뺀다. 버전 비교에서 뜻이 바뀌었는지 볼 때 쓴다.

    괄호의 정의는 괄호 안, 정의 조의 호는 이름을 뺀 전부, 본문 안의 약칭은 그 문장에서 약칭 앞까지(문장의 주제 「회사는」 뒤부터).
    """
    rest = text[d.end:].lstrip()
    if d.how == "definition" and rest.startswith("(") and not _DEF_HEAD.match(text):
        a = len(text) - len(rest)
        for m in _DEF_PAREN.finditer(text, a):
            if _open_paren(text, m.end() - 1) == a:
                return re.sub(r"\s?(?:을|를)$", "", _DECL.sub("", text[a + 1:m.start()]).strip())
    if d.how == "definition":
        return text[:d.start] + text[d.end:]
    ends = [m.end() for m in re.finditer(r"(?<=[가-힣)]\.)\s", text[:d.start])]
    a = ends[-1] if ends else 0
    paren = text.rfind("(", a, d.start)
    seg = _DECL.sub("", text[a:paren if paren >= 0 else d.start])
    return seg[_topic_end(seg):].strip()


# 문장의 주제(「회사는」 · 「증권은」)인가, 꾸미는 말(「준하는」 · 「받은」)이나 잇는 말(「또는」 · 「혹은」)인가 — 앞 글자로 가린다. 어느 쪽인지 모를 글자는 꾸미는 말로 본다
_VERB_BEFORE_NEUN = set("또하되있없받않주두지리치키기나내루우추시보쓰르으누꾸담넘남맡얻갖맞찾닫놓오가이히끼피미비크트뜨끄짓잇듣걷묻싣깨세매배대재채먹막적찍읽붙맺")
_VERB_BEFORE_EUN = set("혹받얻같많적높낮좁넓않맞남맡찾닫놓짧굳잃입잡묶뽑깊쌓넣옳젊심싣읽먹막찍붙맺")


def _topic_end(seg: str) -> int:
    """마지막 주제(「…은 · 는」)가 끝난 자리 — 없으면 0."""
    at = 0
    for m in re.finditer(r"([가-힣])(은|는)\s", seg):
        if m.group(1) not in (_VERB_BEFORE_EUN if m.group(2) == "은" else _VERB_BEFORE_NEUN) or seg[:m.end()].rstrip().endswith("경우는"):
            at = m.end()
    return at


def extract_defs(doc: XDoc, lib: Library) -> list[TermDef]:
    """문서 한 판이 정의한 용어(따르는 용어는 아직 비어 있다 — `link_terms` 가 채운다)."""
    doc_aliases = {(a.home.addr, a.alias) for a in declared_aliases(doc, lib)}
    out: list[TermDef] = []
    seen: set[tuple[str, str]] = set()
    formal: set[str] = set()                                   # 정의 조의 호가 정한 이름
    whole = "\n".join(u.text for u in doc.units)
    for u in doc.units:
        m = _DEF_HEAD.match(u.text)
        if m:
            sm = _DEF_HEAD_SCOPE.match(u.text)
            label = re.sub(r"\s?\([^)]*\)$", "", m.group(1).strip()) or m.group(1).strip()      # "침입차단시스템(Firewall)" → 괄호 앞까지
            formal.add(label)
            if (u.addr, label) not in seen:
                seen.add((u.addr, label))
                out.append(TermDef(doc.code, label, u.addr, _SCOPE_OF[sm.group(1)] if sm else "doc", "definition", m.start(1), m.start(1) + len(label)))
        for label, scope, at in _paren_defs(u, whole):
            if (u.addr, label) not in seen:
                seen.add((u.addr, label))
                out.append(TermDef(doc.code, label, u.addr, scope, "definition", at, at + len(label)))
        for m in _DECL.finditer(u.text):
            label = m.group("alias").strip()
            if (u.addr, label) in doc_aliases or (u.addr, label) in seen:
                continue
            seen.add((u.addr, label))
            out.append(TermDef(doc.code, label, u.addr, decl_scope(m), "abbrev", m.start("alias"), m.end("alias")))
    # 「…광고(이하 이 장에서 "투자광고"라 한다)」 뒤에 「"투자광고"란 …」 이 따로 있으면 정의는 뒤의 것이다 — 앞의 것은 그 용어를 쓴 자리다
    return [d for d in out if d.how == "definition" or d.label not in formal]


def link_terms(doc: XDoc, defs: list[TermDef], cites: list[Cite], all_defs: dict[str, list[TermDef]], lib: Library) -> list[TermDef]:
    """따르는 용어와 정의에 쓴 용어를 채운다. `all_defs` = 문서 코드 → 그 문서(인용한 문서의 글을 쓴 때의 판)가 정의한 용어."""
    by_unit: dict[str, list[Cite]] = {}
    for c in cites:
        if c.status == "ok" and c.dst is not None and c.doc != doc.code:
            by_unit.setdefault(c.src, []).append(c)
    own = sorted({d.label for d in defs}, key=len, reverse=True)
    out = []
    for d in defs:
        text = doc.by_addr[d.unit].text
        adopts: dict[tuple[str, str], str] = {}                # (문서, 이름) → 정의한 단위의 자리
        for c in by_unit.get(d.unit, []):
            target = lib.as_of(c.doc, doc.version)
            home = target.by_addr.get(c.dst)
            if home is None:
                continue
            near = [t for t in all_defs.get(c.doc, []) if target.by_addr.get(t.unit) is not None and target.by_addr[t.unit].top is home.top]
            exact = [t for t in near if t.unit == c.dst or _under(target.by_addr[t.unit], home)]
            # 정의문에서 그 인용 뒤(약칭이면 약칭 앞까지)에 적힌 이름, 또는 같은 이름
            span = text[c.end:d.start] if d.how == "abbrev" and c.end <= d.start else text[c.end:]
            for t in near:
                if (t.label == d.label or t.label in span) and (c.doc, t.label) not in adopts:
                    adopts[(c.doc, t.label)] = t.unit
            if not adopts and len(exact) == 1 and re.search(r"(?:에서|에)\s?(?:정한|정하는|따른)\s?것을\s?말한다", text[c.end:c.end + 30]):
                adopts[(c.doc, exact[0].label)] = exact[0].unit
        body = _QUOTED.sub(lambda m: " " * len(m.group(0)), text)
        using = tuple(x for x in own if x != d.label and x in body)
        out.append(replace(d, adopts=tuple(adopts), adopts_at=tuple(adopts.values()), using=using))
    return out


def _under(u: XUnit, top: XUnit) -> bool:
    return u is top or top in u.ancestors()


def _blank(text: str, keep) -> str:
    return _QUOTED.sub(lambda m: m.group(0) if m.group(0)[1:-1].strip() in keep else " " * len(m.group(0)), text)


def _rank(lib: Library, code: str) -> int:
    return DOC_RANK.get(lib.series[code][0].kind, 0)


def extract_uses(doc: XDoc, cites: list[Cite], all_defs: dict[str, list[TermDef]], lib: Library) -> list[TermUse]:
    """단위마다 쓴 용어 — (단위, 용어) 하나에 한 줄(처음 나온 자리).

    다른 문서의 용어가 통하는 자리(머리말의 규칙):
      · 문서 전체 — 내부 문서가 **가리킨 내부 문서**와 **윗단계의 내부 문서**(규정 → 지침 → 매뉴얼 → 서식). 회사의 말은 위에서 아래로 흐른다.
      · 그 조 안에서만 — 그 밖의 문서(외부 규범)는 그 문서를 가리킨 조(맨 윗단위) 안에서만. 외부 규범의 「이하 이 장에서 "○○"」 같은 줄임말이
        그 규범을 한 번 가리켰다는 까닭으로 문서 전체의 흔한 낱말에 붙지 않게 한다.
    """
    own = all_defs.get(doc.code, [])
    adopted = {(code, label) for defs in all_defs.values() for d in defs for code, label in d.adopts}

    def terms_of(codes) -> list[TermDef]:
        out: list[TermDef] = []
        for code in codes:
            out += sorted(all_defs.get(code, []), key=lambda d: (d.doc, d.label) in adopted)        # 다른 것을 따르는 용어가 먼저
        return out

    others = sorted({c.doc for c in cites if c.doc is not None and c.doc != doc.code and c.status != "outside"})
    wide: list[str] = []
    if doc.internal:
        cited_in = [c for c in others if lib.internal(c)]
        upper = [c for c in lib.series if c != doc.code and lib.internal(c) and _rank(lib, c) > _rank(lib, doc.code) and c not in cited_in]
        wide = sorted(cited_in, key=lambda c: (_rank(lib, c), c)) + sorted(upper, key=lambda c: (_rank(lib, c), c))      # 가리킨 것 · 가까운 것이 먼저
    local: dict[str, list[str]] = {}                       # 맨 윗단위 → 그 안에서 가리킨 (문서 전체로는 통하지 않는) 문서
    mentions: dict[str, list[tuple[int, str]]] = {}        # 단위 → 문서를 가리킨 말이 끝난 자리와 그 문서
    for c in cites:
        if c.doc is None or c.doc == doc.code or c.status == "outside":
            continue
        mentions.setdefault(c.src, []).append((c.end, c.doc))
        if c.doc not in wide:
            row = local.setdefault(doc.by_addr[c.src].top.addr, [])
            if c.doc not in row:
                row.append(c.doc)
    wide_terms = terms_of(wide)
    defining = {(d.unit, d.label) for d in own}
    out: list[TermUse] = []
    for u in doc.units:
        if not u.text:
            continue
        cands: dict[str, TermDef] = {}
        for d in sorted((d for d in own if in_scope(u, doc.by_addr[d.unit], d.scope)), key=lambda d: _SCOPE_RANK[d.scope]):
            cands.setdefault(d.label, d)
        near = sorted(local.get(u.top.addr, []), key=lambda c: (not lib.internal(c), c))
        for d in (*wide_terms, *terms_of(near)):
            cands.setdefault(d.label, d)
        # 낫표 · 따옴표 안은 비운다(자리는 그대로) — 따옴표 안이 용어의 이름 그대로인 것은 그 용어를 가리킨 것이라 둔다
        body = _blank(u.text, cands)
        seen: set[tuple[str, str]] = set()
        for label in sorted(cands, key=len, reverse=True):
            d = cands[label]
            k = body.find(label)
            if k < 0:
                continue
            body = body.replace(label, " " * len(label))                    # 긴 이름이 차지한 자리는 짧은 이름이 다시 쓰지 않는다
            if (d.doc, d.label) in seen or (d.doc == doc.code and (u.addr, d.label) in defining):
                continue                                                    # 정의한 자리 자신은 쓴 자리가 아니다
            seen.add((d.doc, d.label))
            named = d.doc != doc.code and any(0 <= k - end <= 16 and code == d.doc for end, code in mentions.get(u.addr, []))
            out.append(TermUse(u.addr, d.doc, d.label, k, k + len(label), named, d.unit))
        # 「○○규정에서 정한 투자광고」 — 문서 이름 바로 뒤의 낱말이 그 문서의 「투자광고등」 의 줄인 꼴이다
        for end, code in mentions.get(u.addr, []):
            for d in all_defs.get(code, []):
                if not d.label.endswith("등") or len(d.label) < 4 or (d.doc, d.label) in seen:
                    continue
                m = re.match(r"\s?(?:에서\s?정한|에서\s?정하는|에\s?따른|의)\s?" + re.escape(d.label[:-1]), body[end:end + 40])
                if m:
                    seen.add((d.doc, d.label))
                    out.append(TermUse(u.addr, d.doc, d.label, end + m.end() - len(d.label) + 1, end + m.end(), True, d.unit))
    return out


# ── 사전으로 맞추는 것: 역할 · 적용 범위 ─────────────────────────────────────
@dataclass(frozen=True)
class Mention:
    unit: str
    kind: str                # role · scope
    key: str                 # 묶음 설정의 열쇠(`R_compliance` · `sc_PublicFund`)
    text: str
    start: int
    end: int
    subject: bool = False    # 역할이 그 문장의 주어 자리에 있다(「준법감시인은 …」) — 책임 역할의 후보


def extract_mentions(doc: XDoc, roles: dict[str, str | list[str]], scopes: dict[str, str | list[str]]) -> list[Mention]:
    """역할과 범위의 이름이 나온 자리 — 이름은 묶음 설정에서 온다(열쇠 → 이름 또는 이름들: 이름표와 글에서 쓰는 다른 이름). 긴 이름부터, 단위마다 (종류, 열쇠) 하나.

    역할은 주어 자리(「○○은 · 는 · 이 · 가」)에 있을 때만 책임 역할의 후보로 표시한다. 나온 것 모두가 책임 역할은 아니다 — 뜻은 사람이나 LLM 이 정한다.
    """
    def flat(kind, table):
        return [(kind, k, n) for k, v in table.items() for n in ([v] if isinstance(v, str) else v) if n]

    names = sorted(flat("role", roles) + flat("scope", scopes), key=lambda x: len(x[2]), reverse=True)
    out: list[Mention] = []
    for u in doc.units:
        if not u.text:
            continue
        body = _QUOTED.sub(lambda m: " " * len(m.group(0)), u.text)
        done: set[tuple[str, str]] = set()
        for kind, key, name in names:
            k = body.find(name)
            if k < 0 or (kind, key) in done:
                continue
            done.add((kind, key))
            first = k
            subject = False
            while k >= 0:
                subject = subject or bool(re.match(r"(?:은|는|이|가)\s", body[k + len(name):k + len(name) + 2]))
                k = body.find(name, k + len(name))
            body = body.replace(name, " " * len(name))
            out.append(Mention(u.addr, kind, key, name, first, first + len(name), subject))
    return out
