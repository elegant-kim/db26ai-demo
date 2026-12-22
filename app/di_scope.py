"""문서 변경 영향도 분석 — 적용 범위로 거르기와 「해당 없음」(설계 `docs/design/10` 4.7 · 5.6). 순수 함수다 — DB · LLM 을 쓰지 않는다.

나눈 일
  · 범위의 **계층과 서로소**는 온톨로지가 추론한다 — 좁은 범위는 넓은 범위의 서로소를 물려받고, 회사가 하는 업무는 그 아래 범위를 덮는다.
  · 단위가 **따르는 범위**는 여기서 정한다 — 스스로 적은 것이 있으면 그것, 없으면 가장 가까운 윗단위의 것, 그것도 없으면 문서의 것.
    가까운 것이 먼 것을 이기는 규칙은, 사실을 더할수록 결론이 늘기만 하는 추론(OWL)으로는 적지 못한다. 추론으로 물려받게 하면 문서의 넓은 범위와
    조문의 좁은 범위가 한 단위에 함께 붙어, 「공모펀드와 사모펀드 모두」 라고 적은 조문과 가를 수 없게 된다.

빼는 판정은 좁게 한다 — 틀리게 빼면 봐야 할 조문을 놓친다. 양쪽 범위의 **모든 짝이** 서로소일 때만 빼고, 어느 한쪽의 범위를 모르면 빼지 않는다.
이름은 질의 결과의 짧은 이름 그대로 쓴다(`d:M02_n18` · `d:sc_PrivateFund`).
"""
from __future__ import annotations

from collections.abc import Iterable

WITHIN, DISJOINT, COVERS, UNDER = ":withinScope", ":disjointScope", ":coversScope", ":underScope"


class Scopes:
    def __init__(self, stated: Iterable[tuple[str, str]], pairs: Iterable[tuple[str, str, str]], company: Iterable[tuple[str, str, str]],
                 parts: Iterable[tuple[str, str]], units: Iterable[tuple[str, str]]):
        """stated = (단위나 문서, 범위) — 글에 적힌 것만 · pairs = (범위, `:withinScope` 나 `:disjointScope`, 범위) — 추론 포함 ·
        company = (회사, `:coversScope` 나 `:underScope`, 범위) · parts = (아랫단위, 윗단위) · units = (단위, 문서).
        `di_queries` 의 scope_stated · scope_pairs · company_scopes · parts · units 가 이 모양으로 준다."""
        self._stated: dict[str, set[str]] = {}
        for x, sc in stated:
            self._stated.setdefault(x, set()).add(sc)
        pairs = list(pairs)
        self._within = {(a, b) for a, p, b in pairs if p == WITHIN}                 # (좁은 것, 넓은 것)
        self._disjoint = {(a, b) for a, p, b in pairs if p == DISJOINT}
        self._disjoint |= {(b, a) for a, b in self._disjoint}
        company = list(company)
        self.has_company = bool(company)
        self._covers = {sc for _, p, sc in company if p == COVERS}
        self._under = {sc for _, p, sc in company if p == UNDER}
        self._up = dict(parts)
        self._doc = dict(units)

    def narrowest(self, scopes: Iterable[str]) -> frozenset[str]:
        """넓은 범위와 그 안의 좁은 범위가 한자리에 함께 적혔으면 좁은 것만 남긴다."""
        s = set(scopes)
        return frozenset(a for a in s if not any((b, a) in self._within for b in s if b != a))

    def resolve(self, node: str) -> tuple[frozenset[str], str | None]:
        """그 단위(또는 문서)가 따르는 범위와, 그것이 적힌 자리(자신 · 윗단위 · 문서). 어디에도 적히지 않았으면 (빈 것, None) — 모른다는 뜻이다."""
        n, seen = node, set()
        while n is not None and n not in seen:
            if self._stated.get(n):
                return self.narrowest(self._stated[n]), n
            seen.add(n)
            n = self._up.get(n)
        doc = self._doc.get(node)
        if doc and self._stated.get(doc):
            return self.narrowest(self._stated[doc]), doc
        return frozenset(), None

    def of(self, node: str) -> frozenset[str]:
        return self.resolve(node)[0]

    def is_disjoint(self, a: str, b: str) -> bool:
        return (a, b) in self._disjoint

    def excluded(self, unit: str, target: str) -> bool:
        """그 단위는 바뀐 단위(target)의 적용 범위 밖이다 — 양쪽 범위가 모두 알려져 있고 모든 짝이 서로소일 때만 참."""
        xs, ts = self.of(unit), self.of(target)
        return bool(xs) and bool(ts) and all((a, b) in self._disjoint for a in xs for b in ts)

    def not_applicable(self, target: str) -> bool:
        """바뀐 단위가 회사가 하지 않는 업무에만 적용된다 — 범위를 모르거나 회사의 업무가 적혀 있지 않으면 거짓(해당한다고 본다)."""
        ts = self.of(target)
        if not ts or not self.has_company:
            return False
        return not any(s in self._covers or s in self._under for s in ts)
