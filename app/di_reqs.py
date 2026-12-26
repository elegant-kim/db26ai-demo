"""문서 변경 영향도 분석 — 글에서 요건의 숫자를 뽑는다(기한 · 사전 기간 · 주기 · 보존 기간 · 한도 · 금액 · 정족수). 설계 `docs/design/10` 4.6 · 6.1 의 5단계.
DB · LLM 을 쓰지 않는다.

규칙이 하는 일은 **숫자 표현을 찾고 종류 · 방향 · 단위 · 값으로 읽는 것**까지다. 그 숫자가 무엇에 대한 것인지, 값이 없는 의무(「지체 없이 통보한다」),
남의 값을 옮겨 적은 것인지(방향 `Exactly`), 값을 다른 문서에 맡긴 것(「관련 법령에서 정한 기간 이상」)은 뜻이라 LLM 이 정한다(설계 6.1).

  표현                                   종류          방향      단위
  n영업일 이내 · 안에                     Deadline      AtMost    BusinessDay
  n영업일 전까지 · 이상 · 뒤              LeadTime      AtLeast   BusinessDay        (「게시 예정일 3영업일 전까지」 · 「심의 기간을 5영업일 이상 둔다」)
  n일 이내 · 다음 달 n일까지              Deadline      AtMost    Day
  n개월 이내 · n년 이내                   Deadline      AtMost    Month · Year
  n년간 · n년 이상 (보존 · 보관)          Retention     AtLeast   Year
  연 n회 · 반기마다 n회 · 분기마다 n회    Frequency     AtLeast   PerYear · PerQuarter (반기 n회 = 연 2n회, 월 n회 = 분기 3n회)
  1년에 한 번 · 분기마다 두 번     Frequency     AtLeast   (한글로 적은 횟수)
  분기마다 · 반기마다 · 해마다 · 달마다   Frequency     AtLeast   (숫자 없이 — `implicit`)
  100분의 n · n% · n분의 m                Limit         (뒤의 말) Percent
  n원 · n억원                             Threshold     (뒤의 말) KRW
  n명 이상                                Quorum        (뒤의 말) Count
  임기는 n년                              Tenure        Exactly   Year

규칙이 잇는 이행(`link_by_rule`): 요건을 적은 단위(또는 그 윗단위 — 서식 머리가 근거 조문을 적는다)가 **같거나 윗단계인 다른 문서의 조문을 인용했고**,
그 조문(과 그 아래)에 종류와 단위가 같은 요건이 있으면 그것을 받는 것으로 잇는다(관계(규칙) 층의 `implementsRequirement`). 값이 대상보다 느슨해도 잇는다
— 매뉴얼의 「15일까지」 가 지침의 「10일까지」 를 받는다는 것이 곧 어긋남을 찾는 재료다. 인용이 없는 이행은 LLM 이 찾는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.di_cite import DOC_RANK, Cite, Library
from app.di_split import XDoc

_N = r"(\d+(?:\.\d+)?)"
_COUNT = {"한": 1, "두": 2, "세": 3, "네": 4}
_KN = r"(한|두|세|네|\d+)"          # 「1년에 한 번 이상」
_AT_MOST = r"(?:이내|이하|미만|안에|내에|까지)"
_AT_LEAST = r"(?:이상|초과)"
_KEEP = r"(?:보존|보관|보유|유지|비치)"


@dataclass(frozen=True)
class Req:
    doc: str
    unit: str                # 적은 단위의 자리
    kind: str                # di_onto 의 paramKind
    direction: str | None
    value: float | int
    unit_of: str             # di_onto 의 paramUnit
    text: str
    start: int
    end: int
    implicit: bool = False   # 문구에 숫자가 없다(「분기마다」)
    implements: tuple[tuple[str, str, int], ...] = ()      # 규칙이 이은 대상 요건 (문서, 단위의 자리, 글 안의 시작 자리)


def _num(s: str) -> float | int:
    f = float(s.replace(",", ""))
    return int(f) if f == int(f) else f


def _dir(tail: str) -> str | None:
    if re.match(rf"\s?{_AT_MOST}", tail) or re.match(r"\s?(?:을|를)?\s?(?:넘지|초과하지|초과할 수 없)", tail):
        return "AtMost"
    if re.match(rf"\s?{_AT_LEAST}", tail):
        return "AtLeast"
    return None


# (정규식, 읽는 법) — 앞의 것이 먼저다. 읽는 법은 (match, 글) → (종류, 방향, 값, 단위, implicit) 또는 None
def _rules():
    def fixed(kind, direction, unit, scale=1):
        return lambda m, t: (kind, direction, _num(m.group(1)) * scale, unit, False)

    def by_tail(kind, unit):
        return lambda m, t: (kind, _dir(t[m.end():m.end() + 8]), _num(m.group(1)), unit, False)

    def year(m, t):
        tail = t[m.end():m.end() + 16]
        if m.group(2) in ("이내",):
            return ("Deadline", "AtMost", _num(m.group(1)), "Year", False)
        listed = re.match(rf"[^.]{{0,40}}?\d\s?년\s?(?:간|이상)[^.]{{0,16}}{_KEEP}", t[m.end():m.end() + 70])       # 「광고물은 5년 이상, 전자 기록은 3년 이상 보존」
        if re.search(_KEEP, tail) or re.search(_KEEP, t[max(0, m.start() - 14):m.start()]) or listed:
            return ("Retention", "AtLeast", _num(m.group(1)), "Year", False)
        return ("Retention", "AtLeast", _num(m.group(1)), "Year", False) if m.group(2) == "간" else None

    def fraction(m, t):
        a, b = _num(m.group(1)), _num(m.group(2))
        return None if not a else ("Limit", _dir(t[m.end():m.end() + 8]), round(100 * b / a, 2), "Percent", False)

    def won(m, t):
        scale = {"조": 10 ** 12, "억": 10 ** 8, "천만": 10 ** 7, "백만": 10 ** 6, "만": 10 ** 4, "천": 10 ** 3, None: 1}[m.group(2)]
        return ("Threshold", _dir(t[m.end():m.end() + 8]), _num(m.group(1)) * scale, "KRW", False)

    def counted(unit, scale=1):
        return lambda m, t: ("Frequency", "AtLeast", (_COUNT.get(m.group(1)) or _num(m.group(1))) * scale, unit, False)

    def implied(value, unit):
        return lambda m, t: ("Frequency", "AtLeast", value, unit, True)

    return [
        (re.compile(rf"{_N}\s?영업일\s?(?:이내|안에|내에)"), fixed("Deadline", "AtMost", "BusinessDay")),
        (re.compile(rf"{_N}\s?영업일\s?(?:전까지|전에|이전까지|이전에|이상|뒤|후|이후)"), fixed("LeadTime", "AtLeast", "BusinessDay")),
        (re.compile(rf"(?:다음\s?달|익월|매월|매달|달마다)\s?{_N}\s?일\s?까지"), fixed("Deadline", "AtMost", "Day")),
        (re.compile(rf"(?<![\d.월]\s)(?<![\d.월]){_N}\s?일\s?(?:이내|안에|내에)"), fixed("Deadline", "AtMost", "Day")),
        (re.compile(rf"(?<![\d.월]\s)(?<![\d.월]){_N}\s?일\s?(?:전까지|전에|이상)"), fixed("LeadTime", "AtLeast", "Day")),
        (re.compile(rf"{_N}\s?개월\s?(?:이내|안에|내에)"), fixed("Deadline", "AtMost", "Month")),
        (re.compile(rf"{_N}\s?개월\s?(?:이상|간|동안)"), fixed("Retention", "AtLeast", "Month")),
        (re.compile(rf"임기[는은]\s?{_N}\s?년"), lambda m, t: ("Tenure", _dir(t[m.end():m.end() + 8]) or "Exactly", _num(m.group(1)), "Year", False)),
        (re.compile(rf"(?<!\d){_N}\s?년\s?(간|이상|동안|이내)"), year),
        (re.compile(rf"(?:1년에|한\s?해에|연|매년|해마다)\s?{_KN}\s?(?:번|차례)(?:\s?이상)?"), counted("PerYear")),
        (re.compile(rf"반기(?:마다|에)\s?{_KN}\s?(?:번|차례)(?:\s?이상)?"), counted("PerYear", 2)),
        (re.compile(rf"(?:매\s?분기|분기(?:마다|에))\s?{_KN}\s?(?:번|차례)(?:\s?이상)?"), counted("PerQuarter")),
        (re.compile(rf"(?:매월|매달|달마다|한\s?달에)\s?{_KN}\s?(?:번|차례)(?:\s?이상)?"), counted("PerQuarter", 3)),
        (re.compile(rf"(?:1년에|연|매년|해마다|연간)\s?{_N}\s?회(?:\s?이상)?"), fixed("Frequency", "AtLeast", "PerYear")),
        (re.compile(rf"반기(?:마다|별로|별)?\s?{_N}\s?회(?:\s?이상)?"), fixed("Frequency", "AtLeast", "PerYear", 2)),
        (re.compile(rf"(?:매\s?분기|분기(?:마다|별로|별)?)\s?{_N}\s?회(?:\s?이상)?"), fixed("Frequency", "AtLeast", "PerQuarter")),
        (re.compile(rf"(?:매월|매달|달마다|월)\s?{_N}\s?회(?:\s?이상)?"), fixed("Frequency", "AtLeast", "PerQuarter", 3)),
        (re.compile(r"(?:매\s?분기|분기마다|분기별로|분기별)(?!\s?\d)"), implied(1, "PerQuarter")),
        (re.compile(r"(?:매\s?반기|반기마다|반기별로|반기별)(?!\s?\d)"), implied(2, "PerYear")),
        (re.compile(r"(?:매년|해마다)(?!\s?\d+\s?회)"), implied(1, "PerYear")),
        (re.compile(r"(?:매월|매달|달마다)(?!\s?\d)"), implied(3, "PerQuarter")),
        (re.compile(rf"100분의\s?{_N}"), by_tail("Limit", "Percent")),
        (re.compile(rf"{_N}\s?분의\s?{_N}"), fraction),
        (re.compile(rf"{_N}\s?(?:%|퍼센트|프로(?![가-힣]))"), by_tail("Limit", "Percent")),
        (re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(조|억|천만|백만|만|천)?\s?원(?![가-힣])"), won),
        (re.compile(rf"{_N}\s?(?:명|인)(?=\s?(?:이상|이하|이내))"), by_tail("Quorum", "Count")),
    ]


_RULES = _rules()
_AMEND_TAG = re.compile(r"<[^<>]{0,60}>")          # <개정 2021. 3. 25.> — 날짜의 숫자를 요건으로 읽지 않는다


def extract_reqs(doc: XDoc) -> list[Req]:
    """문서 한 판의 숫자 요건 — 단위의 글에서 표현마다 한 줄. 같은 자리를 두 규칙이 읽으면 앞 규칙의 것이다."""
    out: list[Req] = []
    for u in doc.units:
        if not u.text:
            continue
        text = _AMEND_TAG.sub(lambda m: " " * len(m.group(0)), u.text)
        taken: list[tuple[int, int]] = []
        found: list[Req] = []
        for rx, read in _RULES:
            for m in rx.finditer(text):
                if any(a < m.end() and m.start() < b for a, b in taken):
                    continue
                got = read(m, text)
                if got is None:
                    continue
                kind, direction, value, unit_of, implicit = got
                taken.append((m.start(), m.end()))
                found.append(Req(doc.code, u.addr, kind, direction, value, unit_of, u.text[m.start():m.end()], m.start(), m.end(), implicit))
        out += sorted(found, key=lambda r: r.start)
    return out


def _fits(r: Req, t: Req) -> bool:
    """받는 쪽(r)이 대상(t)보다 느슨하지 않다 — 「5영업일 전까지」 는 「3영업일 전까지」 를 채운다."""
    if r.direction == "AtMost" or t.direction == "AtMost":
        return r.value <= t.value
    return r.value >= t.value


def link_by_rule(doc: XDoc, reqs: list[Req], cites: list[Cite], all_reqs: dict[str, list[Req]], lib: Library) -> list[Req]:
    """규칙이 잇는 이행 — 요건을 적은 단위나 그 윗단위가 다른 문서의 조문을 인용했고, 그 조문(과 그 아래)에 종류와 단위가 같은 요건이 있다.

    · 아랫문서를 가리킨 것은 잇지 않는다(지침이 서식을 가리킨다고 지침이 서식을 받는 것이 아니다 — 서식이 지침을 받는다).
    · 숫자 없이 읽은 것(「분기마다」)은 잇지 않는다.
    · 후보가 여럿이면 하나만: 느슨하지 않은 것 가운데 값이 가장 가까운 것, 없으면 값이 가장 가까운 것(느슨한 채로 잇는다 — 그것이 찾을 거리다).
    `all_reqs` = 문서 코드 → 그 문서(글을 쓴 때의 판)의 요건.
    """
    cited: dict[str, list[Cite]] = {}
    for c in cites:
        if c.status == "ok" and c.dst is not None and c.doc != doc.code and DOC_RANK.get(lib.series[c.doc][0].kind, 0) >= DOC_RANK.get(doc.kind, 0):
            cited.setdefault(c.src, []).append(c)
    out = []
    for r in reqs:
        u = doc.by_addr[r.unit]
        cands: list[Req] = []
        for holder in ((u, *u.ancestors()) if not r.implicit else ()):
            for c in cited.get(holder.addr, []):
                target = lib.as_of(c.doc, doc.version)
                home = target.by_addr.get(c.dst)
                if home is None:
                    continue
                for t in all_reqs.get(c.doc, []):
                    tu = target.by_addr.get(t.unit)
                    if (tu is not None and (tu is home or home in tu.ancestors()) and (t.kind, t.unit_of) == (r.kind, r.unit_of)
                            and not t.implicit and t not in cands):
                        cands.append(t)
            if cands:
                break                                    # 가까운 단위의 인용이 먼저다
        best = min(cands, key=lambda t: (not _fits(r, t), abs(r.value - t.value)), default=None)
        targets = ((best.doc, best.unit, best.start),) if best else ()
        out.append(Req(r.doc, r.unit, r.kind, r.direction, r.value, r.unit_of, r.text, r.start, r.end, r.implicit, targets))
    return out
