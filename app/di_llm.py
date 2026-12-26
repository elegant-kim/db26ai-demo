"""문서 변경 영향도 분석 — LLM 으로 추출하기: 글에 번호로 적히지 않아 **뜻을 읽어야 아는 관계**. 설계 `docs/design/10` 6.6.

규칙(`di_cite` · `di_terms` · `di_reqs` · `di_diff`)은 글에 적힌 것을 추출한다. 여기서는 규칙이 비워 둔 것만 LLM 에게 묻는다.

  (A) 내부 문서를 읽는다 — 윗문서는 **그 내부 문서를 쓴 때의 버전**을 본다
      주제            조문이 정하는 일 → 사전의 주제
      책임 역할        규칙이 찾은 역할 후보 가운데 그 일을 맡은 역할
      적용 범위        규칙이 찾은 범위 후보 가운데 그 조문을 적용할 곳을 좁힌 말 — 이것은 외부 문서에서도 읽는다(「해당 없음」 이 여기서 나온다)
      이행            인용 없이 윗문서의 조문을 회사의 말로 옮겨 적었거나, 그 조문이 요구하는 일을 하는 방법을 정한 것
      요건 잇기        내부의 숫자가 맞춘 윗문서의 숫자 · 값을 스스로 적지 않고 맡긴 것 · 남이 지킬 값을 옮겨 적은 것(방향 Exactly) · 요건의 이름
  (B) 개정을 읽는다 — 신설되거나 고쳐진 글마다
      새 의무          회사에 새로 지우는 의무(값이 없는 요건)
      이미 받는 조문    그 의무를 이미 정해 둔 내부 조문. 일부만 정해 두었으면 받는 것이 아니다 — 무엇이 빠졌는지 적어 둔다(`partial`)
      새 용어          새 용어와 같은 것을 가리키는 내부 용어
      주제            신설 조문의 주제

묻지 않는 것 — 물어 보고 규칙보다 나쁜 것을 확인한 둘(2026-12-23 실측 — 설계 6.6)
  · 개정의 성격(용어의 뜻 · 수치 · 의무 신설 · 자구 …). 규칙이 비워 둔 것을 채우게 했더니 처음 보는 실제 개정 문서에서 거의 틀렸다. 비어 있는 개정은 내용이 바뀐 것으로
    다루어 여러 단계로 퍼지니, 틀린 성격이 붙는 것보다 비워 두는 쪽이 안전하다.
  · 인용의 종류(근거인가 가리킴인가). 규칙이 맞힌 것을 더 많이 틀리게 고쳤다.

지키는 것
  · LLM 에게는 조문마다 번호를 붙여 주고 **번호로만** 답하게 한다(`Sheet`). 준 번호 밖의 답은 버린다.
  · 근거 문구를 함께 받아, 그 문구의 낱말이 그 조문의 글에 없으면 답을 버린다(`has_quote` — 빈칸과 부호의 모양은 보지 않고, 가운데의 말을 빼고 옮긴 것은 받는다).
  · 같은 질문을 `votes` 번 묻고 절반이 넘게 나온 답만 쓴다. 몇 번 나왔는지가 확신도다.
  · 판정은 **짝 하나에 질문 하나**로 한다(이행 · 요건 잇기 · 이미 받는 조문). 후보를 늘어놓고 물으면 답이 짧아지고 빠지는 것이 매번 다르다. 대부분은 「아니다」
    이므로 넓게 거르는 질문은 첫 답이 「아니다」 면 거기서 끝낸다(`Question.screen`).
  · 이행은 **두 번 거른다** — 조와 조를 놓고 넓게(`implements`), 그 답이 짚은 항목 둘만 놓고 다시(`confirm`). 한 번만 물으면 같은 분야의 조문까지 받아들인다.
  · 글의 **구조로 아는 것은 묻지 않는다.** 다른 규범을 따르라고만 적은 조문(`points_away`), 문서 전체가 받는 조문(`basis`), 그 문서에서의 근거를 번호로 적어 둔
    항목(`says_basis`), 사이의 문서를 거쳐 이미 이어진 것(`through` · `nearest_numbers`), 이미 끝난 승인을 꾸미는 말(`aside`). 앞의 둘에 이행이 몰리면 그 조문 하나가 바뀔 때 상관없는 조문이 줄줄이 걸린다.
  · 이행과 숫자는 **바로 윗문서와의 관계만** 적는다. 매뉴얼이 지침을 옮기고 그 지침이 규정을 옮겼으면 매뉴얼과 규정 사이는 그래프의 경로가 잇는다.
  · 답을 받지 못한 질문은 「없다」 가 아니다 — `Reading.failed` 에 무엇을 묻다 실패했는지 남긴다.
  · 후보는 글자 닮음(`di_diff.Vectors`)과 **제목 목록에서 LLM 이 고른 것**을 합친다. 같은 일을 전혀 다른 말로 적은 짝은 글자로는 닿지 않는다.
  · DB 를 모른다. LLM 은 `ask`(질문 여러 개 → 답 여러 개)로 받는다 — 테스트는 정해진 답을 돌려주는 가짜를 준다. 실제로는 `llm_client.ChatPool.ask`.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Hashable, Iterable
from dataclasses import asdict, dataclass, field

from app import di_prompts as P
from app.di_cite import DOC_RANK, Library, norm_name
from app.di_diff import Change, Vectors, VersionDiff, squeeze
from app.di_extract import Extraction
from app.di_reqs import Req
from app.di_split import XDoc, XUnit, chain_of, unit_label
from app.di_terms import TermDef, definiens
from app.llm_client import extract_json_from_response

logger = logging.getLogger(__name__)

Ask = Callable[[list[str], str], Awaitable[list["str | Exception"]]]      # (질문들, 추론 강도) → 답들
Key = tuple[str, str]                    # (문서 코드, 버전)
ReqAt = tuple[str, str, str, int]        # (문서 코드, 버전, 조문의 자리, 글 안의 시작). 시작이 음수면 LLM 이 더한 요건이다(-1 = 그 조문의 첫째)

# 같은 종류의 일에 대한 숫자끼리만 비교한다 — 「3영업일 이내」 와 「5년 보존」 은 서로 맞출 수 있는 숫자가 아니다
REQ_GROUP = {"Deadline": "기한", "LeadTime": "기한", "Retention": "보존 기간", "Frequency": "주기", "Limit": "비율", "Threshold": "금액",
             "Tenure": "임기", "Quorum": "수"}
_HIDDEN = {"Deadline": "기한", "LeadTime": "기한", "Retention": "기간", "Frequency": "횟수", "Limit": "비율", "Threshold": "금액", "Tenure": "기간", "Quorum": "수"}     # 값을 가린 자리에 적는 말
NEAR = 8                 # 글자가 닮은 조 가운데 후보로 줄 수. 4 였다 — 윗문서가 둘일 때 정한 수라, 스물여섯이 되자 후보에서 빠지는 짝이 다섯에 하나였다(2026-12-26)
LONG_TOP = 1500          # 조가 없는 문서(가이드라인)의 장이 이보다 길면 그 아래 번호(「1.4」)마다 따로 비교한다
UPPER_PICKS = 4          # 제목 목록에서 고른 윗문서의 조 가운데 조마다 후보로 쓸 수
FORM = 1                 # 서식의 차례(`DOC_RANK`) — 서식은 의무를 정하는 글이 아니라 의무를 할 때 쓰는 종이다
ARTICLE_MAX = 2600       # 조 하나를 적을 글자 수 — 넘으면 호 아래를 줄인다
LIST_MAX = 260           # 한 질문에 줄 제목의 수
HOMES_MAX = 16           # 새 의무 하나와 비교할 내부 조의 수
NEW_NEAR = 30            # 새로 생긴 숫자 하나와 비교할 내부의 숫자의 수(글이 닮은 차례)
SAYS_BASIS = ("basedOn", "appliesMutatis", "delegatedBy")      # 번호로 가리킨 것 가운데 「여기서 나왔다」 는 뜻인 것
AWAY_TAIL = 70           # 다른 규범의 이름과 「따른다 · 지켜야 한다」 사이의 글자 수 — 이보다 멀면 그 사이에 스스로 정한 것이 있다


# ── 읽어 낸 것 ───────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Link:
    """조문이 조문에 거는 관계. 자리는 그 버전에서의 것이다."""
    code: str
    version: str
    src: str
    to: str
    to_version: str
    dst: str
    rel: str                 # implements · partial(새 의무의 일부만 정해 둔 조문 — 그래프에 넣지 않는다)
    why: str = ""
    quote: str = ""
    share: float = 1.0       # 확신도 — 물은 횟수 가운데 이 답이 나온 비율


@dataclass(frozen=True)
class Tag:
    code: str
    version: str
    unit: str
    kind: str                # TOPIC · ROLE · SCOPE
    key: str
    quote: str = ""
    share: float = 1.0


@dataclass(frozen=True)
class NewReq:
    """규칙이 만들지 않은 요건 — 값이 없는 의무(Duty), 또는 값을 다른 조문에 맡긴 요건."""
    at: ReqAt
    kind: str
    label: str
    quote: str = ""
    direction: str | None = None
    unit_of: str | None = None
    share: float = 1.0


@dataclass(frozen=True)
class ReqMark:
    """규칙이 추출한 요건에 더하는 것 — 이름, 남이 지킬 값이라는 표시."""
    at: ReqAt
    label: str | None = None
    direction: str | None = None


@dataclass(frozen=True)
class ReqLink:
    at: ReqAt
    rel: str                 # implements · defersTo
    to: ReqAt
    why: str = ""
    share: float = 1.0


@dataclass(frozen=True)
class TermLink:
    """내부 용어가 가리키는 것이 윗문서의 용어와 같다."""
    code: str
    version: str
    unit: str                # 내부 용어를 정의한 자리
    label: str
    to: str
    to_version: str
    to_unit: str
    to_label: str
    why: str = ""
    share: float = 1.0


@dataclass(frozen=True)
class EventMark:
    """변경 이벤트에 더하는 것 — 그 이벤트가 새로 지운 의무."""
    code: str
    version: str
    key: str
    req: ReqAt


@dataclass
class Reading:
    """LLM 이 읽어 낸 것 전부."""
    links: list[Link] = field(default_factory=list)
    tags: list[Tag] = field(default_factory=list)
    reqs: list[NewReq] = field(default_factory=list)
    marks: list[ReqMark] = field(default_factory=list)
    req_links: list[ReqLink] = field(default_factory=list)
    terms: list[TermLink] = field(default_factory=list)
    events: list[EventMark] = field(default_factory=list)
    asked: Counter = field(default_factory=Counter)          # 질문의 종류 → 물은 수(투표까지 곱한 것이 아니라 질문의 수)
    failed: list[str] = field(default_factory=list)          # 답을 받지 못한 질문
    dropped: Counter = field(default_factory=Counter)        # 버린 답의 까닭

    def tidy(self) -> Reading:
        """줄의 차례를 정한다 — 질문이 끝난 차례에 결과가 기대지 않게."""
        for name in _ROWS:
            setattr(self, name, sorted(dict.fromkeys(getattr(self, name)), key=repr))
        self.failed.sort()
        return self

    def dump(self) -> dict:
        """JSON 으로 남길 모양 — 읽는 데 몇 분이 걸리니, 저장이나 비교만 다시 할 때 쓴다."""
        return {name: [asdict(r) for r in getattr(self, name)] for name in _ROWS} | {"asked": dict(self.asked), "failed": self.failed, "dropped": dict(self.dropped)}

    @classmethod
    def load(cls, raw: dict) -> Reading:
        """`dump` 한 것을 되돌린다. 튜플(요건의 자리)은 JSON 에서 목록이 된다."""
        def back(v):
            return tuple(back(x) for x in v) if isinstance(v, list) else v

        rows = {name: [kind(**{k: back(v) for k, v in r.items()}) for r in raw[name]] for name, kind in _ROWS.items()}
        return cls(**rows, asked=Counter(raw["asked"]), failed=list(raw["failed"]), dropped=Counter(raw["dropped"]))


_ROWS = {"links": Link, "tags": Tag, "reqs": NewReq, "marks": ReqMark, "req_links": ReqLink, "terms": TermLink, "events": EventMark}


# ── 글을 번호와 함께 적기 ────────────────────────────────────────────────────
class Sheet:
    """조문마다 번호를 붙여 적는다. LLM 은 번호로 답하고, 번호를 조문으로 되돌리는 것도 여기서 한다.

    번호는 두 단이다: 조가 `N1`, 그 안의 항 · 호가 `N1-1`, `N1-2` … — 한 줄마다 번호 하나로 매겼더니 조마다 답하라는 질문에 호마다 답했다.
    """

    def __init__(self) -> None:
        self.at: dict[str, tuple[XDoc, XUnit]] = {}
        self.count: Counter = Counter()

    def tag(self, letter: str, x: XDoc, u: XUnit) -> str:
        self.count[letter] += 1
        t = f"{letter}{self.count[letter]}"
        self.at[t] = (x, u)
        return t

    def article(self, letter: str, x: XDoc, top: XUnit, limit: int = ARTICLE_MAX) -> str:
        """조 하나를 항 · 호까지 적는다. 길면 깊은 단위부터 줄인다(줄였다고 적는다)."""
        units = [u for u in top.walk() if not u.tomb]
        long = sum(len(u.text) for u in units) > limit
        if long:
            units = [u for u in units if u is top or u.parent is top]
        room = max(160, limit // max(1, len(units)))
        head = self.tag(letter, x, top)
        out = []
        for i, u in enumerate(units):
            text = _flat(u.text)
            if long and len(text) > room:
                text = text[:room] + " …(줄임)"
            if u is top:
                out.append(f"[{head}] {unit_label(x, u)} {text}".rstrip())
                continue
            self.at[f"{head}-{i}"] = (x, u)
            out.append(f"{'  ' * (len(chain_of(u)) - len(chain_of(top)))}[{head}-{i}] {u.marker or u.num} {text}".rstrip())
        if long:
            out.append("  (길어서 아래의 호와 목은 줄였다)")
        return "\n".join(out)

    def line(self, letter: str, x: XDoc, u: XUnit, note: str = "", name: str = "", text: str | None = None) -> str:
        """단위 하나를 윗글과 함께 — 호만 떼어 놓으면 무엇에 대한 호인지 알 수 없다. name 을 주면 이름표 대신, text 를 주면 글 대신 그것을 적는다."""
        up = " / ".join(_cut(_flat(a.text), 160) for a in reversed(u.ancestors()) if a.text)
        return f"[{self.tag(letter, x, u)}] {name or place(x, u)}{note}\n    " + (f"(윗글: {up})\n    " if up else "") + _flat(u.text if text is None else text)

    def find(self, tag, letter: str) -> tuple[XDoc, XUnit] | None:
        """답에 적힌 번호 → 조문. `[N3-1]` · `N3-1` · `n3-1` 을 모두 받는다. 준 번호가 아니면 None.

        항이 없는 조를 `N3-2` 라고 적은 것은 그 조다 — 둘째 문장을 가리킨 것이다."""
        m = re.search(rf"{letter}\s?(\d+)(?:\s?-\s?(\d+))?", str(tag or "").upper())
        if m is None:
            return None
        head = f"{letter}{m.group(1)}"
        return self.at.get(head if m.group(2) is None or f"{head}-1" not in self.at else f"{head}-{m.group(2)}")


def place(x: XDoc, u: XUnit) -> str:
    """단위의 이름표에 그 조의 제목까지 — 「영업규정 제2조 제5항」 만으로는 무엇에 대한 조인지 알 수 없다."""
    return unit_label(x, u) + (f"〔{u.top.title}〕" if u.top is not u and u.top.title else "")


def lift(u: XUnit) -> XUnit:
    """제목뿐인 조의 하나뿐인 아랫단위면 그 조 — 조 전체의 주제는 조에 적는다(`settle` 의 반대쪽)."""
    while u.parent is not None and not u.parent.text.strip() and len(_kids(u.parent)) == 1:
        u = u.parent
    return u


def _flat(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def _cut(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n].rstrip() + "…"


_MARKS = str.maketrans("", "", "\"'「」『』“”‘’[]()<>·,.:;①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳")
_UNSEEN = re.compile("[\u200b-\u200f\u2060\ufeff]")                  # 답에 섞여 오는 보이지 않는 글자
_HEAD = re.compile(r"^\s*(?:\[?[A-Z]\d+(?:-\d+)?\]?\s*)?(?:[①-⑳]|\d+(?:\.\d+)*[.)]?\s|[가-하]\.\s)?\s*")


def has_quote(text: str, quote: str) -> bool:
    """근거 문구가 글에 있나 — 빈칸과 부호의 모양, 문구 앞에 딸려 온 번호(「① …」 · 「2. …」)는 보지 않는다. 가운데를 「…」 로 줄인 문구는 조각마다 본다.

    줄였다는 표시 없이 **가운데의 말을 빼고** 옮긴 것도 받는다: 문장 하나 안에서 문구의 낱말이 적힌 차례 그대로 있고, 끊긴 자리가 둘까지일 때(`_in_order`). LLM 은
    긴 문장을 그렇게 옮긴다(「투자광고에 해당하는지를 검토하고」 ← 「…해당하는지를 그 정보를 제공하기 전에 검토하고」) — 이것을 버리자 맞는 답이 줄줄이 사라졌다.
    글에 없는 낱말이 하나라도 있으면 받지 않는다.
    """
    clean = lambda t: squeeze(t).translate(_MARKS)      # noqa: E731
    body, pieces = clean(text), [_HEAD.sub("", x) for x in re.split(r"…|\.{3,}", _UNSEEN.sub(" ", str(quote or "")))]
    parts = [p for p in map(clean, pieces) if p]
    if sum(map(len, parts)) < 4:
        return False
    if all(p in body for p in parts):
        return True
    words = [w for x in pieces for w in map(clean, x.split()) if w]
    return any(_in_order(clean(m.group(0)), words) for m in _SENTENCE.finditer(text))


_PARTICLE = re.compile(r"(?<=..)(?:으로|에서|에게|까지|부터|을|를|이|가|은|는|와|과|의|에|도|로)$")


def _in_order(body: str, words: list[str]) -> bool:
    """낱말들이 그 문장에 차례대로 있나 — 끊긴 자리는 둘까지. 조사만 다른 낱말은 같은 낱말이다(「회사 홈페이지」 와 「회사의 홈페이지」)."""
    stems = [_PARTICLE.sub("", w) for w in words]
    for m in re.finditer(re.escape(stems[0]), body):
        at, gaps = m.start(), 0
        for w, stem in zip(words, stems, strict=True):
            hits = [(i, -len(x)) for x in (w, stem) if (i := body.find(x, at)) >= 0]
            if not hits:
                break
            i, n = min(hits)
            gaps += i - at > 2                       # 두 글자까지는 조사가 달라 생긴 틈이다
            at = i - n
        else:
            if gaps <= 2:
                return True
    return False


def full_text(u: XUnit) -> str:
    return " ".join(x.text for x in u.walk() if not x.tomb)


def articles(x: XDoc) -> list[XUnit]:
    """물어볼 맨 윗단위 — 부칙과 지워진 자리, 글이 없는 것은 뺀다."""
    return [u for u in x.tops if u.kind != "Addendum" and not u.tomb and full_text(u).strip()]


_ONE_OF = re.compile(r"다음 각\s?[호목](?:의|\s중)\s?(?:어느 하나(?!에 해당하는 행위)|(?!사항|내용|업무|요건|기준|방법|행위|조치|의무)[가-힣]{1,14}[이가은는]\s|자\s?(?:중에서|이어야|여야|로서|로 한다))")


def one_of(u: XUnit) -> bool:
    """아래의 호들이 저마다의 의무가 아니라 **대상을 늘어놓은 것**인가 — 「다음 각 호의 어느 하나에 해당하는 자여야 한다」, 「다음 각 호의 집합투자기구가 …하는 경우」. 의무는 그 항 하나다."""
    return bool(_kids(u)) and _ONE_OF.search(u.text) is not None


def targets(x: XDoc) -> list[XUnit]:
    """윗문서에서 마주 놓을 자리 — 조. 조가 없는 문서의 긴 장(「2. 각론」 아래에 2.1 ~ 2.4)은 그 아래 번호마다 하나다. 장을 통째로 놓으면 글이 잘리고 닮음도 묽어진다."""
    out = []
    for u in articles(x):
        kids = [c for c in _kids(u) if full_text(c).strip()]
        out += kids if u.addr.startswith("n") and len(kids) > 1 and len(full_text(u)) > LONG_TOP else [u]
    return out


# 역할의 이름 바로 뒤의 말만 보고 아는 것 — 이미 끝난 승인을 꾸미는 말(「○○의 승인을 받은 광고」 · 「○○이 승인한 광고안」 · 「○○의 승인 내역」)과,
# 보고나 협의를 받는 상대(「○○에게 보고한다」 · 「○○과 협의하여」). 「승인을 받은 뒤에」 는 승인을 받으라는 말이라 꾸미는 말로 보지 않는다.
_APPROVAL = r"(?:승인|심사|심의|확인|검토|동의|결재|허가|허락)"
_ASIDE = re.compile(rf"의 (?:\S+ )?{_APPROVAL} (?:내역|결과|기록|번호|사실|여부|의견)"
                    rf"|(?:이|가) (?:\S+ ){{0,2}}{_APPROVAL}(?:한|하는) (?!뒤|후|다음|경우|때)"
                    rf"|의 (?:\S+ )?{_APPROVAL}(?:을|를|만으로|이나|과|와)? [^,.]{{0,24}}?(?:받은|받지 아니한|받지 않은|거친|얻은|한|할 수 있는) (?!뒤|후|다음|경우|때)"
                    r"|에게 (?:\S+ ){0,3}(?:보고|신고|알|통보|통지|제출|요청|문의|낸)"
                    r"|(?:과|와) (?:\S+ )?(?:협의|상의|의논|합의)")
_NO_DUTY = re.compile(r"목적|정의|용어의 뜻|적용\s?범위")             # 이런 조에 나온 역할은 맡은 일이 아니라 설명이다


def aside(text: str, name: str) -> bool:
    """그 글에서 역할의 이름이 **나온 자리마다** 그 일을 맡은 것이 아님을 말의 모양으로 알 수 있나."""
    body = _flat(text)
    spots = [m.end() for m in re.finditer(re.escape(name), body)]
    return bool(spots) and all(_ASIDE.match(body, at) for at in spots)


_SENTENCE = re.compile(r"\S.*?(?:다\.(?=\s|$)|$)", re.S)
_OBEY = re.compile(r"(?:따른다|따라야 한다|지킨다|지켜야 한다|준수한다|준수하여야 한다|준수해야 한다)[.\s]*$")          # 다른 규범을 따르라는 말의 끝


# ── 묻기와 투표 ───────────────────────────────────────────────────────────────
@dataclass
class Question:
    kind: str                                    # 질문의 종류(세고 알리는 데 쓴다)
    about: str                                   # 무엇에 대한 질문인가 — 실패했을 때 사람에게 보인다
    prompt: str
    read: Callable[[dict], dict | None]          # 답(JSON) → {열쇠: 딸린 것}. 근거가 맞지 않는 답은 여기서 버린다. 판정할 것이 빠진 답이면 None
    effort: str = "low"                          # 추론 강도 — low 로 물으면 답이 회차마다 갈리는 질문만 medium(새 의무를 빠짐없이 받는가 · 미리 두는 시간 · 새 용어 · 신설 조문의 주제). 한 건의 시간이 세 배가 된다
    loose: bool = False                          # 한 번이라도 나온 것을 모두 돌려준다 — 후보를 고르는 질문(맞는지는 뒤의 질문이 가린다), 답을 스스로 세는 질문
    screen: int = 0                              # 「아니다」(빈 답)가 처음부터 이만큼 이어지면 나머지 회차를 묻지 않는다 — 넓게 거르는 질문은 1, 세 번 묻는 판정은 2(세 번째가 결과를 바꾸지 못한다)


@dataclass(frozen=True)
class Vote:
    info: dict
    share: float


# 옮긴 것으로 본 짝 — (내부 문서, 조) → [(윗문서, 조, 그렇다고 한 표, {(내부의 자리, 윗문서의 자리): 표})]
Moved = dict[tuple[Key, str], list[tuple[Key, str, Vote, dict[tuple[str, str], Vote]]]]


def _items(answer: dict, name: str) -> list[dict]:
    rows = answer.get(name)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


# 답의 줄마다 꼭 있는 열쇠 — 깨진 JSON 에서 건진 줄이 어느 목록의 것인지 가린다
_ROW_KEY = {"topics": "topic", "roles": "part", "sides": "is", "words": "word", "picks": "list", "duties": "who", "terms": "b", "who": "side", "names": "name", "items": "action"}
_LOST_BRACE = re.compile(r'(?<=\})\s*,\s*(?="\w+"\s*:)')          # 「}, "at": …」 — 다음 줄의 여는 괄호를 빠뜨렸다. 우리가 시키는 답에는 객체 뒤에 열쇠가 오는 자리가 없다


def salvage(raw: str) -> dict:
    """깨진 JSON 에서 온전한 줄만 건진다 — 줄은 다 맞게 적고 괄호를 하나 빠뜨리거나 잘못 닫은 답이 온다(2026-12-23 실측 1,654건에 18건). 건질 줄이 없으면 빈 것."""
    def rows(text: str) -> list[dict]:
        decoder, out, i = json.JSONDecoder(strict=False), [], 0
        while (i := text.find("{", i)) >= 0:
            try:
                row, i = decoder.raw_decode(text, i)
            except ValueError:
                i += 1
                continue
            out.append(row)
        return out

    mended = _LOST_BRACE.sub(",{", raw)
    if "parse_error" not in (whole := extract_json_from_response(mended)):
        return whole
    best = max((rows(raw), rows(mended)), key=len)
    return {name: got for name, key in _ROW_KEY.items() if (got := [r for r in best if key in r])}


def _axes(a: dict) -> tuple[str, str] | None:
    """대상의 사이와 하는 일의 사이 — 둘 가운데 하나라도 정해 준 말이 아니면 온전한 답이 아니다."""
    target, act = (str(a.get(n) or "").strip().lower() for n in ("target", "act"))
    return (target, act) if target in ("same", "part", "other") and act in ("same", "how", "step", "other") else None


def same_thing(a: dict) -> bool | None:
    """숫자 둘이 같은 일에 대한 것인가 — 대상이 같거나 한쪽이 다른 쪽에 들고, 하는 일이 같다."""
    got = _axes(a)
    return None if got is None else got[0] != "other" and got[1] == "same"


def moved_from(a: dict) -> bool | None:
    """회사의 항목이 윗문서의 항목을 받아 적었나 — 같은 일이거나, 그 일을 하는 방법을 정했다."""
    got = _axes(a)
    return None if got is None else got[0] != "other" and got[1] in ("same", "how")


def fits_inside(a: dict) -> bool | None:
    """윗문서의 기한이 회사가 미리 두는 시간 안에 드는가 — 시작하는 때와 그 날 사이에 거치는 일의 기한인가."""
    when = str(a.get("when") or "").strip().lower()
    return when == "between" if when in ("between", "after", "other") else None


def _batches(rows: Iterable, weights: Iterable[int], size: int, room: int = 5000) -> Iterable[list]:
    """줄을 `size` 개 · 글자 `room` 안에서 묶는다. weights = 줄마다의 글자 수."""
    batch, used = [], 0
    for r, w in zip(rows, weights, strict=True):
        if batch and (len(batch) >= size or used + w > room):
            yield batch
            batch, used = [], 0
        batch.append(r)
        used += w
    if batch:
        yield batch


# ── 짝 → 관계 ─────────────────────────────────────────────────────────────────
def _kids(u: XUnit) -> list[XUnit]:
    return [c for c in u.children if not c.tomb]


def settle(u: XUnit) -> XUnit:
    """제목뿐인 자리에 아랫단위가 하나면 그 아랫단위 — 「11. [승인번호의 관리]」 와 「11.1 …」 은 같은 것을 가리킨다."""
    while not u.text.strip() and len(_kids(u)) == 1:
        u = _kids(u)[0]
    return u


def widen(top: XUnit, target: XUnit, pairs: Iterable[tuple[XUnit, XUnit]]) -> set[tuple[str, str]]:
    """항 · 호끼리의 짝 → 적어 둘 관계(내부 조 하나와 윗문서의 조 하나 사이). (거는 자리, 대상의 자리).

    짝은 그대로 적고, 거기에 **그것을 품은 단위의 관계**를 더한다 — 윗문서의 그 조(또는 그 항)에 새 항이나 호가 생기면 짝이 없는 새것은 품은 단위를 거쳐서만 닿는다.
      · 대상 B 를 통째로 받는가: 짝이 B 자신이거나, B 의 아랫단위 가운데 절반 이상을 통째로 받는다. 여러 항 가운데 하나에만 대응하면 그 항에만 적는다 — 매뉴얼의
        한 줄이 지침 한 조의 넷째 항만 따른다면, 그 조에 다른 항이 생겨도 그 줄과는 상관이 없다.
      · 거는 쪽은 어디까지인가: 짝을 가진 자리에서 위로 올라간다. 항은 저마다 따로 정한 것이라 **모든 항**이 짝을 가져야 조 전체이고, 호와 목은 한 문장의
        늘어놓은 부분이라 둘 이상, 절반 이상이 짝을 가지면 그 항 전체다.
    """
    def climb(a: XUnit, held: set[int]) -> XUnit:
        while a is not top and a.parent is not None:
            sibs = _kids(a.parent)
            if len(sibs) == 1 and not a.parent.text.strip():         # 제목뿐인 자리는 그 한 줄과 같은 것이다(`settle`)
                break
            mine = [k for k in sibs if any(id(x) in held for x in k.walk())]
            listed = all(k.kind in ("Item", "SubItem", "SubSubItem") for k in sibs)
            if not (len(mine) == len(sibs) or listed and len(mine) >= 2 and 2 * len(mine) >= len(sibs)):
                break
            a = a.parent
        return a

    rows = [(settle(a), b) for a, b in pairs]
    paired = {id(b) for _, b in rows}

    def whole(b: XUnit) -> bool:
        kids = _kids(b)
        return id(b) in paired or 2 * sum(whole(k) for k in kids) >= len(kids) > 0

    out = {(a.addr, b.addr) for a, b in rows}
    for home in target.walk():
        if whole(home):
            inside = {id(x) for x in home.walk()}
            held = {id(a) for a, b in rows if id(b) in inside}
            out |= {(climb(a, held).addr, home.addr) for a, b in rows if id(b) in inside}
    return out


def req_name(diffs: dict[Key, VersionDiff], at: ReqAt) -> str:
    """요건의 ID — 규칙이 추출한 것은 개정판 비교가 정한 이름, LLM 이 더한 것은 `<조문 ID>_d<n>`(규칙의 `_q<n>` 과 겹치지 않는다)."""
    code, version, unit, start = at
    vd = diffs[(code, version)]
    return vd.reqs[(unit, start)] if start >= 0 else f"{vd.keys[unit]}_d{-start}"


# ── 읽기 ─────────────────────────────────────────────────────────────────────
@dataclass
class _Job:
    questions: list[Question]
    take: Callable[[list], None]                 # 질문마다의 투표 결과(답을 받지 못했으면 None) → `Reading` 에 적는다


class Reader:
    """문서 세트 하나를 읽는다. 질문은 다섯 번에 나눠 보낸다 — 뒤의 질문이 앞의 답(후보로 고른 조, 새 의무, 이행, 이은 숫자)을 재료로 쓴다."""

    def __init__(self, cfg: dict, got: dict[Key, Extraction], lib: Library, diffs: dict[Key, VersionDiff], ask: Ask, votes: int = 3,
                 on_step: Callable[[str], None] | None = None):
        self.cfg, self.got, self.lib, self.diffs, self.ask, self.votes = cfg, got, lib, diffs, ask, max(1, votes)
        self.on_step = on_step or (lambda text: None)
        self.vec = Vectors(*(ex.doc for ex in got.values()))
        self.out = Reading()
        self.inner = [k for k in sorted(got) if got[k].doc.internal]
        self.picks: dict[tuple[Key, str], list[tuple[Key, str]]] = defaultdict(list)       # 내부 조 → 제목 목록에서 고른 윗문서의 조
        self.homes: dict[ReqAt, list[tuple[Key, str]]] = defaultdict(list)                 # 새 의무 → 제목 목록에서 고른 내부 조
        self.holding: dict[ReqAt, list[tuple[Key, str]]] = defaultdict(list)               # 새 의무 → 그 일의 전부나 일부를 정해 둔 내부 조
        self.moved: Moved = defaultdict(list)                                              # 내부 조 → 이행한다고 본 윗문서의 조
        self.duties: dict[ReqAt, tuple[Change, str]] = {}                                  # 새 의무 → (변경 이벤트, 이름)

    # ── 문서 고르기 ──
    def rank(self, code: str) -> int:
        return DOC_RANK.get(self.lib.series[code][0].kind, 0)

    def uppers(self, k: Key) -> list[Key]:
        """그 문서를 쓴 때의 윗문서들 — 위에서부터."""
        mine = self.rank(k[0])
        return sorted(((c, self.lib.as_of(c, k[1]).version) for c in self.lib.series if self.rank(c) > mine), key=lambda x: (-self.rank(x[0]), x[0]))

    def followers(self, k: Key) -> list[Key]:
        """그 개정이 있던 때의 내부 문서(아랫문서)와, 그 뒤에 고쳐진 버전들."""
        out = []
        for c, vs in sorted(self.lib.series.items()):
            if vs[0].internal and self.rank(c) < self.rank(k[0]):
                now = self.lib.as_of(c, k[1]).version
                out += [(c, d.version) for d in vs if d.version >= now]
        return out

    def doc(self, k: Key) -> XDoc:
        return self.got[k].doc

    def cited(self, k: Key, top: XUnit) -> set[tuple[str, str]]:
        """그 조가 이미 번호로 가리킨 윗문서의 조와, 가리킨 자리에서 거기까지의 단위 — 이행을 다시 묻지 않는다."""
        x, out = self.doc(k), set()
        for c in self.got[k].cites:
            if c.status == "ok" and c.dst is not None and c.doc != k[0] and x.by_addr[c.src].top is top:
                target = self.doc((c.doc, c.version or self.lib.as_of(c.doc, k[1]).version))
                out |= {(c.doc, a.addr) for a in chain_of(target.by_addr[c.dst])}
        return out

    # ── 묻고 세기 ──
    async def phase(self, name: str, *jobs: _Job) -> None:
        flat = [q for j in jobs for q in j.questions]
        self.on_step(f"{name}: 질문 {len(flat)}개를 {self.votes}번씩")
        got = await self.poll(flat)
        i = 0
        for j in jobs:
            j.take(got[i:i + len(j.questions)])
            i += len(j.questions)

    async def poll(self, questions: list[Question]) -> list[dict[Hashable, Vote] | None]:
        """질문마다 `votes` 번 묻고 절반이 넘게 나온 답만 남긴다(`loose` 는 한 번이라도 나온 것). 절반 넘게 답을 받지 못한 질문은 None 이고 `failed` 에 적는다."""
        runs: list[list[dict]] = [[] for _ in questions]
        errors: list[list[str]] = [[] for _ in questions]

        async def ask(todo: list[tuple[int, int]]) -> None:
            levels = sorted({questions[i].effort for i, _ in todo})
            groups = await asyncio.gather(*(self.ask([questions[i].prompt for i, n in todo if questions[i].effort == e for _ in range(n)], e) for e in levels))
            answers = {e: iter(got) for e, got in zip(levels, groups, strict=True)}
            for i, n in todo:
                for a in itertools.islice(answers[questions[i].effort], n):
                    self.hear(questions[i], a, runs[i], errors[i])

        first = [min(q.screen or self.votes, self.votes) for q in questions]
        await ask(list(enumerate(first)))
        again = [(i, self.votes - n) for i, n in enumerate(first) if n < self.votes and (any(runs[i]) or len(runs[i]) < n)]
        if again:
            await ask(again)
        out: list[dict[Hashable, Vote] | None] = []
        for q, got, wrong in zip(questions, runs, errors, strict=True):
            self.out.asked[q.kind] += 1
            if q.screen and got and not any(got) and not wrong:
                out.append({})
            elif 2 * len(got) <= self.votes:
                self.out.failed.append(f"{q.kind} {q.about} — {wrong[0] if wrong else '답이 없다'}")
                logger.warning("LLM 추출 실패: %s", self.out.failed[-1])
                out.append(None)
            else:
                counts = Counter(k for r in got for k in r)
                out.append({k: Vote(next(r[k] for r in got if k in r), round(c / len(got), 2)) for k, c in counts.items() if q.loose or 2 * c > len(got)})
        return out

    def hear(self, q: Question, a: str | Exception, runs: list[dict], errors: list[str]) -> None:
        """답 하나를 읽는다 — 읽은 것은 runs 에, 못 읽은 까닭은 errors 에."""
        if isinstance(a, Exception):
            errors.append(f"{type(a).__name__}: {_cut(_flat(str(a)), 160)}")
            return
        parsed = extract_json_from_response(a)
        if "parse_error" in parsed:
            parsed = salvage(a)
            self.out.dropped["답의 JSON 이 깨져 온전한 줄만 읽었다" if parsed else "JSON 이 아닌 답"] += 1
        got = q.read(parsed) if parsed else None
        if got is None:
            errors.append(f"읽을 수 없는 답: {_cut(_flat(a), 80)}")
        else:
            runs.append(got)

    def quoted(self, u: XUnit, row: dict, name: str = "quote") -> str | None:
        """답의 근거 문구 — 그 조문의 글(아랫단위까지)이나 함께 보인 윗글에 없으면 None 이고 버린 것으로 센다.

        호의 의무는 윗글에 적혀 있다(「다음 각 호의 사항을 고려하여야 한다」) — 거기서 옮긴 것을 버리자 맞는 답 셋이 모두 사라졌다(2026-12-26)."""
        q = _flat(str(row.get(name) or ""))
        if any(has_quote(t, q) for t in (full_text(u), *(a.text for a in u.ancestors() if a.text))):
            return _cut(q, 180)
        self.out.dropped["근거 문구가 글에 없다"] += 1
        return None

    def unit(self, sheet: Sheet, tag, letter: str) -> tuple[XDoc, XUnit] | None:
        hit = sheet.find(tag, letter)
        if hit is None:
            self.out.dropped["준 번호가 아니다"] += 1
        return hit

    def shown(self, sheet: Sheet, letter: str, k: Key, u: XUnit, note: str = "", name: str = "", text: str | None = None) -> str:
        """개정으로 바뀐 단위 하나 — 윗글에 더해, 그 글과 윗글이 번호로 가리킨 조문의 글까지."""
        return "\n".join([sheet.line(letter, self.doc(k), u, note, name, text), *self.pointed(k, u)])

    def pointed(self, k: Key, u: XUnit) -> list[str]:
        """그 글과 윗글이 번호로 가리킨 조문의 글, 셋까지. 「제1항 단서」 라고 가리켰으면 그 단서만 적는다."""
        x, chain, refs = self.doc(k), {a.addr for a in chain_of(u)}, {}
        for c in self.got[k].cites:
            if c.src in chain and c.status == "ok" and c.dst is not None and c.dst not in chain:
                y = self.doc((c.doc, c.version or self.lib.as_of(c.doc, k[1]).version))
                body, part = _flat(full_text(y.by_addr[c.dst])), re.match(r"\s?(단서|본문)", x.by_addr[c.src].text[c.end:])
                if part and (cut := body.find("다만")) > 0:
                    body = body[cut:] if part.group(1) == "단서" else body[:cut]
                what = ("이 글이 예외를 두는 " if c.rel == "exceptionTo" else "") + unit_label(y, y.by_addr[c.dst]) + (f" {part.group(1)}" if part else "")
                refs.setdefault((c.doc, c.dst), f"    (가리킨 글 — {what}: {_cut(body, 260)})")
        return list(refs.values())[:3]

    # ── 주제 ──
    def topics(self) -> _Job:
        table = self.cfg.get("topic") or {}
        names = {f"T{i}": k for i, k in enumerate(table, 1)}

        def path(k: str) -> str:
            up = table[k].get("broader")
            return (path(up) + " > " if up in table else "") + table[k]["label"]

        listing = "[주제 목록]\n" + "\n".join(f"{t} {path(k)}" for t, k in names.items())
        qs: list[tuple[Question, Key]] = []

        def topic_of(value) -> str | None:
            return names.get(str(value or "").strip().upper())

        def leanest(got: dict) -> dict:                       # 윗주제와 아랫주제를 함께 고른 것은 아랫주제만
            return {x: i for x, i in got.items() if not any(self.narrower(table, x[1], y[1]) and x[0] == y[0] for y in got)}

        def ask_articles(k: Key, batch: list[XUnit]) -> None:
            sheet = Sheet()
            body = "[조문]\n" + "\n\n".join(sheet.article("N", self.doc(k), u) for u in batch)

            def read(a: dict) -> dict:
                got = {}
                for r in _items(a, "topics"):
                    topic = topic_of(r.get("topic"))
                    hit = self.unit(sheet, r.get("at"), "N") if topic else None
                    if hit is not None and (q := self.quoted(hit[1], r)) is not None:
                        got[(lift(hit[1]).addr, topic)] = {"quote": q}
                return leanest(got)

            qs.append((Question("주제", f"{k[0]}@{k[1]} {batch[0].addr}~{batch[-1].addr}", P.prompt(listing, body, P.TOPIC), read), k))

        def ask_new(k: Key, about: str, u: XUnit) -> None:
            """신설된 글은 무엇에 대한 것인지와 무엇을 시키는지를 따로 묻는다 — 한 번에 물으면 하는 일만 보고, 윗글에 적힌 상대를 놓친다."""
            def read(a: dict) -> dict | None:
                if "about_topic" not in a or "does_topic" not in a:
                    return None
                found = {t for t in (topic_of(a["about_topic"]), topic_of(a["does_topic"])) if t}
                q = self.quoted(u, a) if found else None
                return leanest({(u.addr, t): {"quote": q} for t in found}) if q is not None else {}

            qs.append((Question("주제", about, P.prompt(listing, "[조문]\n" + self.shown(Sheet(), "N", k, u), P.TOPIC_NEW), read, "medium"), k))

        heads: list[tuple[Key, XUnit]] = []                   # 아랫단위가 있는 새 단위
        if table:
            for k in self.inner:
                tops = articles(self.doc(k))
                for batch in _batches(tops, [len(full_text(u)) for u in tops], 6):
                    ask_articles(k, batch)
            for k, vd in sorted(self.diffs.items()):
                for c in vd.changes:
                    u = self.doc(k).by_addr[c.new] if c.change_type == "Added" and c.new else None
                    if u is None or u.top.kind == "Addendum":
                        continue
                    if _kids(u):
                        heads.append((k, u))
                    else:
                        ask_new(k, f"{vd.rev_key} 신설 {c.new}", u)

        def take(votes: list) -> None:
            for (_, k), v in zip(qs, votes, strict=True):
                self.out.tags += [Tag(*k, unit, "TOPIC", topic, w.info["quote"], w.share) for (unit, topic), w in (v or {}).items()]
            for k, u in sorted(heads, key=lambda h: -len(chain_of(h[1]))):                 # 「다음 각 호의 사항」 뿐인 윗단위는 묻지 않는다 — 아랫단위의 절반 넘게가 함께 가진 주제가 그 주제다
                low = {c.addr for c in _kids(u)}
                have = [t for t in self.out.tags if t.kind == "TOPIC" and (t.code, t.version) == k and t.unit in low]
                for topic, n in sorted(Counter(t.key for t in have).items()):
                    if 2 * n > len(low):
                        self.out.tags.append(Tag(*k, u.addr, "TOPIC", topic, share=min(t.share for t in have if t.key == topic)))

        return _Job([q for q, _ in qs], take)

    @staticmethod
    def narrower(table: dict, up: str, low: str) -> bool:
        """low 가 up 의 아랫주제인가."""
        while (low := table.get(low, {}).get("broader")) is not None:
            if low == up:
                return True
        return False

    # ── 책임 역할 ──
    def roles(self) -> _Job:
        """역할의 이름이 나온 조문마다, 그 역할의 구실 — 그 일을 하거나(does) 승인하거나(approves) 그 일을 맡게 된(named) 것만 책임 역할이다. 회사 밖의 기관은 뺀다.

        말의 모양만 보고 아는 것(`aside`)과 목적 · 정의 · 적용 범위 조에 나온 것은 묻지 않는다 — 물으면 회차마다 답이 갈린다.
        """
        table = self.cfg.get("role") or {}
        qs: list[tuple[Question, Key]] = []
        spoken: dict[str, list[str]] = defaultdict(list)                  # 역할 → 그 이름이 나온 글 몇 개
        for k in self.inner:
            x = self.doc(k)
            seen: dict[str, list[str]] = {}
            for m in self.got[k].mentions:
                if m.kind != "role" or m.key not in table:
                    continue
                u = x.by_addr[m.unit]
                spoken[m.key].append(_flat(u.text[max(0, m.start - 40):m.end + 40]))
                if m.key not in seen.get(m.unit, ()) and not _NO_DUTY.search(u.top.title or "") and not aside(u.text, m.text):
                    seen.setdefault(m.unit, []).append(m.key)
            units = [a for a in x.by_addr if a in seen]
            for batch in _batches(units, [len(x.by_addr[a].text) for a in units], 6):
                sheet, given, lines = Sheet(), {}, []
                for addr in batch:
                    opts = {f"R{i}": r for i, r in enumerate(seen[addr], 1)}
                    lines.append(sheet.line("N", x, x.by_addr[addr], " — 나온 역할: " + ", ".join(f"{t} {table[r]['label']}" for t, r in opts.items())))
                    given[addr] = opts

                def read(a: dict, sheet=sheet, given=given) -> dict:
                    got = {}
                    for r in _items(a, "roles"):
                        part, no = str(r.get("part") or "").strip().lower(), re.sub(r"[^R\d]", "", str(r.get("role") or "").upper())
                        hit = self.unit(sheet, r.get("at"), "N") if part in ("does", "approves", "named") else None
                        role = given.get(hit[1].addr, {}).get(no) if hit else None
                        if role and (q := self.quoted(hit[1], r)) is not None:
                            got[(hit[1].addr, role)] = {"quote": q}
                    return got

                qs.append((Question("책임 역할", f"{k[0]}@{k[1]} {batch[0]}~{batch[-1]}", P.prompt("[조문]\n" + "\n".join(lines), P.ROLE), read), k))
        names = {f"R{i}": r for i, r in enumerate(sorted(spoken), 1)}
        lines = [f"[{t}] {table[r]['label']}\n" + "\n".join(f"    보기: {x}" for x in spoken[r][:4]) for t, r in names.items()]

        def sides(a: dict) -> dict:
            return {names[t]: {} for r in _items(a, "sides") if (t := re.sub(r"[^R\d]", "", str(r.get("no") or "").upper())) in names
                    and str(r.get("side")).strip().lower() == "out"}

        questions = [q for q, _ in qs] + ([Question("회사 밖의 역할", f"{len(names)}개", P.prompt("[역할]\n" + "\n".join(lines), P.OUTSIDE), sides)] if names else [])

        def take(votes: list) -> None:
            outside = set(votes[len(qs)] or {}) if names else set()
            for (_, k), v in zip(qs, votes[:len(qs)], strict=True):
                self.out.tags += [Tag(*k, unit, "ROLE", role, w.info["quote"], w.share) for (unit, role), w in (v or {}).items() if role not in outside]

        return _Job(questions, take)

    # ── 적용 범위 ──
    def scopes(self) -> _Job:
        """범위의 이름이 나온 조문마다 — 지켜야 하는 회사나 다루는 것을 좁힌 말인가, 거래 상대처럼 지나가는 말인가. 버전이 달라도 글이 그대로인 조문은 한 번만 묻는다.

        회사가 하는 업무가 모두 드는 넓은 범위(「금융투자업」)는 묻지 않는다 — 좁히는 힘이 없다."""
        table = self.cfg.get("scope") or {}
        licenses = (self.cfg.get("company") or {}).get("licenses") or []
        whole = {s for s in table if licenses and all(self.narrower(table, s, x) for x in licenses)}
        same: dict[tuple, list[tuple[Key, str]]] = defaultdict(list)            # (문서, 윗글까지의 글, 후보마다 글에 적힌 말) → 그 글이 있는 자리들
        for k in sorted(self.got):
            x, found = self.doc(k), defaultdict(list)
            for m in sorted(self.got[k].mentions, key=lambda m: m.start):
                u = x.by_addr[m.unit]
                if m.kind == "scope" and m.key in table and m.key not in whole and u.top.kind != "Addendum" and not _NORM_NAME.match(u.text, m.end):
                    found[m.unit].append((m.key, m.text))
            for unit, said in found.items():
                same[(k[0], " ".join(squeeze(a.text) for a in chain_of(x.by_addr[unit])), tuple(dict.fromkeys(said)))].append((k, unit))
        qs: list[tuple[Question, list[tuple[Key, str]]]] = []
        for (_, _, said), places in same.items():
            (k, unit), given = places[0], {f"S{j}": s for j, s in enumerate(said, 1)}
            x = self.doc(k)
            u = x.by_addr[unit]

            def read(a: dict, given=given) -> dict | None:
                parts = {str(r.get("word") or "").strip().upper(): str(r.get("part") or "").strip().lower() for r in _items(a, "words")}
                if any(parts.get(t) not in ("who", "what", "other") for t in given):
                    return None                                               # 나온 말마다 답해야 온전한 답이다
                return {key: {"quote": word} for t, (key, word) in given.items() if parts[t] != "other"}

            body = "[조문]\n" + Sheet().line("N", x, u, " — 나온 말: " + ", ".join(f"{t} 「{word}」" for t, (_, word) in given.items()))
            qs.append((Question("적용 범위", f"{k[0]}@{k[1]} {unit}", P.prompt(body, P.SCOPE), read, screen=2), places))

        def take(votes: list) -> None:
            for (_, places), v in zip(qs, votes, strict=True):
                self.out.tags += [Tag(*k, unit, "SCOPE", scope, w.info["quote"], w.share) for scope, w in (v or {}).items() for k, unit in places]

        return _Job([q for q, _ in qs], take)

    # ── 이행: 제목 목록에서 후보 고르기 → 항마다 짝짓기 ──
    def listing(self, keys: list[Key], cut: Callable[[XDoc], list[XUnit]] = articles) -> tuple[list[str], dict[int, tuple[Key, str]]]:
        """조 제목의 목록과 번호 → 조."""
        rows, at = [], {}
        for k in keys:
            x = self.doc(k)
            for u in cut(x):
                at[len(at) + 1] = (k, u.addr)
                rows.append(f"{len(at)} {unit_label(x, u)}" + ("" if u.title else f": {_cut(_flat(full_text(u)), 40)}"))
        return rows, at

    @staticmethod
    def best(votes: Iterable[tuple[Hashable, tuple[Key, str], Vote]], n: int) -> dict[Hashable, list[tuple[Key, str]]]:
        """목록을 여러 장으로 나눠 물은 답에서 고른 것 n개씩 — **장마다 돌아가며** 가장 그럴듯하다고 한 것부터. 앞 장의 것부터 채웠더니 목록의 앞쪽에 있는
        문서(법령, 협회 규정)가 자리를 다 차지해 뒤쪽의 회사 규정이 밀려났다(2026-12-26, 목록이 넉 장일 때)."""
        got: dict[Hashable, dict[tuple[Key, str], tuple]] = defaultdict(dict)
        for who, home, w in votes:
            rank = (w.info.get("n", 0), -w.share, home)
            got[who][home] = min(rank, got[who].get(home, rank))
        return {who: sorted(rows, key=rows.get)[:n] for who, rows in got.items()}

    def pick_uppers(self) -> _Job:
        qs: list[tuple[Question, Key]] = []
        for k in self.inner:
            x = self.doc(k)
            rows, at = self.listing(self.uppers(k), targets)
            tops = articles(x)
            for lo in range(0, len(rows), LIST_MAX):
                part = "[윗문서의 조 목록]\n" + "\n".join(rows[lo:lo + LIST_MAX])
                for batch in _batches(tops, [min(ARTICLE_MAX, len(full_text(u))) for u in tops], 5):
                    sheet = Sheet()
                    body = "[회사의 조문]\n" + "\n\n".join(sheet.article("N", x, u) for u in batch)
                    qs.append((Question("후보 고르기", f"{k[0]}@{k[1]} {batch[0].addr}~{batch[-1].addr}", P.prompt(body, part, P.PICK_UPPER),
                                        self.reading_picks(sheet, at), loose=True), k))

        def take(votes: list) -> None:
            self.picks.update(self.best((((k, addr), home, w) for (_, k), v in zip(qs, votes, strict=True) for (addr, home), w in (v or {}).items()), UPPER_PICKS))

        return _Job([q for q, _ in qs], take)

    def reading_picks(self, sheet: Sheet, at: dict[int, tuple[Key, str]]) -> Callable[[dict], dict]:
        def read(a: dict) -> dict:
            got = {}
            for r in _items(a, "picks"):
                hit = self.unit(sheet, r.get("at"), "N")
                for i, n in enumerate((r.get("list") or [])[:P.PICKS] if hit else ()):
                    m = re.search(r"\d+", str(n))
                    if m and int(m.group(0)) in at:
                        got.setdefault((hit[1].top.addr, at[int(m.group(0))]), {"n": i})
            return got

        return read

    def near(self, u: XUnit, keys: list[Key], n: int = NEAR, cut: Callable[[XDoc], list[XUnit]] = articles) -> list[tuple[Key, str]]:
        """글자가 닮은 조 — 넷으로 재어 순위를 합친다: 조끼리의 닮음, 가장 닮은 항끼리의 닮음, 제목의 닮음, 한 항의 글이 그 조에 담긴 비율.

        조끼리만 재면 항이 일곱인 조의 항 하나를 옮긴 조가 밀린다. 문서 38건의 정답 187짝에서 8개 안에 든 것이 160 → 172 였다."""
        v, mine, rows = self.vec, [u, *(c for c in _kids(u) if c.text.strip())], []
        for k in keys:
            for t in cut(self.doc(k)):
                theirs = [t, *(c for c in _kids(t) if c.text.strip())]
                rows.append((k, t.addr, (v.sim(u, t), max(v.whole_sim(a, b) for a in mine for b in theirs), v.title_sim(u.top, t), max(v.part(a, t) for a in mine[1:] or mine))))
        score: dict[int, float] = defaultdict(float)
        for i in range(4):
            for place, j in enumerate(sorted((j for j, r in enumerate(rows) if r[2][i] > 0.03), key=lambda j: (-rows[j][2][i], rows[j][:2])), 1):
                score[j] += 1 / (20 + place)
        return [rows[j][:2] for j in sorted(score, key=lambda j: (-score[j], rows[j][:2]))[:n]]

    def points_away(self, k: Key, u: XUnit) -> bool:
        """스스로 정한 것 없이 **다른 규범을 따르라고만** 적은 자리인가 — 「○○ 지침에서 정하는 바에 따른다」 · 「○○법 제22조에서 정한 사항을 지킨다」."""
        kids = _kids(u)
        if not u.text.strip():
            return bool(kids) and all(self.points_away(k, c) for c in kids)
        ends = [c.end for c in self.got[k].cites if c.src == u.addr and c.doc != k[0] and c.doc_name]
        return not kids and all(_OBEY.search(m.group(0)) and any(m.start() < e and m.end() - e <= AWAY_TAIL for e in ends if e <= m.end()) for m in _SENTENCE.finditer(u.text))

    def given_down(self, k: Key, c: Key, t: XUnit) -> bool:
        """윗문서의 그 자리가 일을 **아랫문서에 맡긴다고만** 적었나. 맡은 문서의 조문 하나하나가 그 글을 옮긴 것은 아니다."""
        under = {u.addr for u in t.walk()}
        return self.points_away(c, t) and any(x.src in under and x.doc in self.lib.series and self.rank(k[0]) <= self.rank(x.doc) < self.rank(c[0]) for x in self.got[c].cites)

    def basis(self, k: Key) -> set[tuple[str, str]]:
        """그 문서 **전체**가 받는 윗문서의 자리 — 목적 조가 번호로 가리키거나 옮긴 자리와, 거기서 위로 이어지는 자리(문서 코드, 자리)."""
        todo = [(k, u.addr) for u in articles(self.doc(k)) if self.is_purpose(k, u.addr)]
        seen = set(todo)
        while todo:
            here, addr = todo.pop()
            inside = {u.addr for u in self.doc(here).by_addr[addr].walk()}
            up = [((c.doc, c.version or self.lib.as_of(c.doc, here[1]).version), c.dst) for c in self.got[here].cites if c.src in inside and c.status == "ok" and c.dst is not None]
            up += [(c, q) for c, _, _, pairs in self.moved.get((here, self.doc(here).by_addr[addr].top.addr), ()) for p, q in pairs if p in inside]
            for c, dst in up:
                if self.rank(c[0]) > self.rank(here[0]) and (c, dst) not in seen:
                    seen.add((c, dst))
                    todo.append((c, dst))
        return {(c[0], addr) for c, addr in seen if c != k}

    def implements(self) -> _Job:
        """내부 조와 윗문서의 조를 짝마다 — 후보는 글자가 닮은 것과 제목 목록에서 고른 것. **넓게 거르는** 질문이다(맞는지는 `confirm` 이 가린다).

        번호로 이미 가리킨 조와, 쓰이는 조문을 스스로 적은 서식은 묻지 않는다.
        """
        qs: list[tuple[Question, Key, XUnit, Key, str]] = []
        for k in self.inner:
            x = self.doc(k)
            for top in articles(x):
                if any(c.rel == "formFor" and c.status == "ok" and x.by_addr[c.src].top is top for c in self.got[k].cites):
                    continue
                done = self.cited(k, top)
                for c, a in dict.fromkeys([*self.near(top, self.uppers(k), cut=targets), *self.picks[(k, top.addr)]]):
                    if (c[0], a) in done:
                        continue
                    sheet = Sheet()

                    def read(a: dict, sheet=sheet) -> dict | None:
                        rel = str(a.get("rel") or "").strip().lower()
                        if rel not in ("same", "method"):
                            return {} if rel == "no" else None
                        why = ("같은 내용: " if rel == "same" else "하는 방법: ") + _flat(str(a.get("theirs") or ""))
                        got: dict[Hashable, dict] = {"yes": {"why": _cut(why, 180)}}
                        for r in _items(a, "pairs"):
                            s, t = self.unit(sheet, r.get("at"), "N"), self.unit(sheet, r.get("to"), "C")
                            if s is not None and t is not None and (q := self.quoted(s[1], r)) is not None:
                                got[(s[1].addr, t[1].addr)] = {"quote": q}
                        return got

                    qs.append((Question("이행", f"{k[0]}@{k[1]} {top.addr} → {c[0]} {a}", P.prompt(self.facing(sheet, k, top, c, a), P.IMPLEMENTS), read,
                                        loose=True, screen=1), k, top, c, a))

        def take(votes: list) -> None:
            for (_, k, top, c, a), v in zip(qs, votes, strict=True):
                if v and "yes" in v and v["yes"].share > 0.5:        # 짝은 한 번이라도 짚은 것을 모두 확인한다. 하나도 못 짚었으면 조끼리
                    pairs = {p: w for p, w in v.items() if p != "yes"} or {(settle(top).addr, a): Vote({"quote": ""}, v["yes"].share)}
                    if kept := {p: w for p, w in pairs.items() if self.of_its_own(k, p[0], c, p[1])}:
                        self.moved[(k, top.addr)].append((c, a, v["yes"], kept))

        return _Job([q for q, *_ in qs], take)

    def of_its_own(self, k: Key, src: str, c: Key, dst: str) -> bool:
        """윗문서의 그 자리가 스스로 정한 것이 있나. 다른 규범을 따르라고만 적은 자리라면, 그것을 옮긴 것은 **같은 규범을 똑같이 따르라고 다시 적은**
        조문뿐이다(거기 적힌 규범의 절반 넘게를 함께 말한다) — 내용을 정한 조문이 따른 것은 그 자리가 아니라 거기에 적힌 규범이다."""
        t = self.doc(c).by_addr[dst]
        if not self.points_away(c, t):
            return True
        if self.given_down(k, c, t):
            self.out.dropped["이행: 일을 아랫문서에 맡긴다고만 적은 자리"] += 1
        elif not self.points_away(k, u := settle(self.doc(k).by_addr[src])) or 2 * len((far := self.norms(c, t)) & self.norms(k, u)) <= len(far):
            self.out.dropped["이행: 다른 규범을 따르라고만 적은 자리"] += 1
        else:
            return True
        return False

    def norms(self, k: Key, u: XUnit) -> set[str]:
        """그 자리가 이름을 들어 가리킨 다른 규범들."""
        inside = {w.addr for w in u.walk()}
        return {c.doc or norm_name(c.doc_name) for c in self.got[k].cites if c.src in inside and c.doc != k[0] and c.doc_name}

    def facing(self, sheet: Sheet, k: Key, top: XUnit, c: Key, a: str) -> str:
        """내부 조와 윗문서의 조를 마주 놓은 글."""
        return "[회사의 조문]\n" + sheet.article("N", self.doc(k), top) + "\n\n[윗문서의 조문]\n" + sheet.article("C", self.doc(c), self.doc(c).by_addr[a])

    def alone(self, letter: str, k: Key, u: XUnit) -> str:
        """항목 하나를 윗글, 아랫단위와 함께."""
        x = self.doc(k)
        up = " / ".join(_cut(_flat(a.text), 200) for a in reversed(u.ancestors()) if a.text)
        low = " ".join(_flat(f"{w.marker or w.num} {w.text}") for w in u.walk() if w is not u and not w.tomb)
        return f"[{letter}1] {place(x, u)}\n    " + (f"(윗글: {up})\n    " if up else "") + _cut(f"{_flat(u.text)} {low}".strip(), 900)

    def confirm(self) -> _Job:
        """넓게 거른 짝을 **항목끼리** 확인하고 맞는 것을 적는다. 조와 조를 통째로 놓고 물으면 같은 분야의 조문을 거의 다 「하는 방법」 이라고 한다 —
        항목 둘만 놓고 대상과 하는 일을 따로 비교하게 하고, 맞는지는 코드가 그 둘로 정한다."""
        rows = []
        for (k, addr), found in sorted(self.moved.items()):
            whole = set() if self.is_purpose(k, addr) else self.basis(k)
            for c, a, _, pairs in found:
                own = [p for p in sorted(pairs) if (c[0], p[1]) not in whole]
                self.out.dropped["이행: 문서 전체가 받는 자리"] += len(pairs) - len(own)
                free = [p for p in own if not self.says_basis(k, self.doc(k).by_addr[p[0]], c)]
                self.out.dropped["이행: 그 문서에서의 근거를 번호로 적어 둔 자리"] += len(own) - len(free)
                rows += [((k, addr), (c, a), p) for p in free]
        apart = {(k, s, c, t): (settle(self.doc(k).by_addr[s]), settle(self.doc(c).by_addr[t])) for (k, _), (c, _), (s, t) in rows}

        def read(a: dict) -> dict | None:
            yes = moved_from(a)
            return None if yes is None else {"yes": {}} if yes else {}

        names = sorted({(k, s.addr, c, t.addr) for (k, _, c, _), (s, t) in apart.items()})
        qs = [Question("이행의 확인", f"{k[0]}@{k[1]} {s} → {c[0]} {t}", P.prompt("[회사 규정의 항목]\n" + self.alone("N", k, self.doc(k).by_addr[s]),
                       "[윗문서의 항목]\n" + self.alone("C", c, self.doc(c).by_addr[t]), P.CHECK), read) for k, s, c, t in names]

        def take(votes: list) -> None:
            sure = {n: v["yes"].share for n, v in zip(names, votes, strict=True) if v}
            kept: dict[tuple[tuple[Key, str], tuple[Key, str]], dict[tuple[str, str], Vote]] = defaultdict(dict)
            for (k, addr), (c, a), (s, t) in rows:
                x, y = apart[(k, s, c, t)]
                if (share := sure.get((k, x.addr, c, y.addr))) is not None:
                    kept[((k, addr), (c, a))][(s, t)] = Vote({}, share)
            for here, found in list(self.moved.items()):
                self.moved[here] = [(c, a, yes, {p: Vote(pairs[p].info, w.share) for p, w in ok.items()}) for c, a, yes, pairs in found if (ok := kept.get((here, (c, a))))]
            self.write_implements()

        return _Job(qs, take)

    def says_basis(self, k: Key, u: XUnit, c: Key) -> bool:
        """그 항목(윗글과 아랫단위까지)이 **그 문서에서의 근거를 번호로 적어 두었나**. 적어 두었으면 같은 문서의 다른 조를 더 찾아 주지 않는다 —
        「지침 제7조제2항에 따라 가린다」 는 항목이 지침 제4조도 옮긴 것이라는 추측은 글쓴이가 적은 것과 다투는 것이다."""
        line = {w.addr for w in (*u.ancestors(), *u.walk())}
        return any(x.src in line and x.doc == c[0] and x.dst is not None and x.rel in SAYS_BASIS for x in self.got[k].cites)

    def is_purpose(self, k: Key, addr: str) -> bool:
        return "목적" in (self.doc(k).by_addr[addr].top.title or "")

    def write_implements(self) -> None:
        """확인된 짝 가운데 **바로 이어진 것**만 적는다 — 사이의 문서를 거쳐 이미 이어진 것은 뺀다."""
        for (k, addr), rows in sorted(self.moved.items()):
            x = self.doc(k)
            for c, a, yes, pairs in rows:
                direct = {p: w for p, w in sorted(pairs.items()) if not self.through((k, addr), c, p[1], self.moved)}
                if not direct:
                    self.out.dropped["이행: 사이의 문서를 거쳐 이미 이어졌다"] += 1
                    continue
                y, some = self.doc(c), max(direct.values(), key=lambda w: w.share)
                named = {(settle(x.by_addr[p]).addr, q): w for (p, q), w in direct.items()}
                for p, q in widen(x.by_addr[addr], y.by_addr[a], [(x.by_addr[p], y.by_addr[q]) for p, q in direct]):
                    w = named.get((p, q), some)
                    self.out.links.append(Link(*k, p, *c, q, "implements", yes.info["why"], w.info["quote"], w.share))

    def through(self, start: tuple[Key, str], to: Key, unit: str, found: Moved) -> bool:
        """그 조가 **두 문서 사이의 문서를 거쳐** 이미 그 자리에 이어져 있나. 거치는 것은 번호로 가리킨 관계와 방금 찾은 이행이다.

        매뉴얼이 지침을, 지침이 규정을 옮겼으면 매뉴얼이 규정을 따로 옮긴 것이 아니다 — 적는 것은 바로 윗문서와의 관계뿐이고 그 위는 그래프의 경로가 따라간다.
        """
        goal, seen, todo = self.doc(to).by_addr[unit], set(), [start]
        near = {a.addr for a in chain_of(goal)} | {u.addr for u in goal.walk()}
        while todo:
            k, addr = here = todo.pop()
            if here in seen:
                continue
            seen.add(here)
            steps = [((c.doc, c.version or self.lib.as_of(c.doc, k[1]).version), c.dst) for c in self.got[k].cites
                     if c.status == "ok" and c.dst is not None and c.doc != k[0] and self.doc(k).by_addr[c.src].top.addr == addr]
            steps += [(c, q) for c, _, _, pairs in found.get(here, ()) for _, q in pairs]
            for c, dst in steps:
                if c[0] == to[0]:
                    if here != start and dst in near:
                        return True
                elif self.rank(k[0]) < self.rank(c[0]) < self.rank(to[0]):
                    todo.append((c, self.doc(c).by_addr[dst].top.addr))
        return False

    # ── 새 의무 ──
    def req_at(self, k: Key, name: str | None) -> ReqAt | None:
        """규칙이 추출한 요건의 ID → 자리."""
        return next(((*k, unit, start) for (unit, start), n in self.diffs[k].reqs.items() if n == name), None)

    def new_duties(self) -> _Job:
        qs: list[tuple[Question, Key, dict[str, Change]]] = []
        for k, vd in sorted(self.diffs.items()):
            x = self.doc(k)
            todo = {c.new: c for c in vd.changes if c.new and c.req is None and (one_of(x.by_addr[c.new]) or not _kids(x.by_addr[c.new]))
                    and not any(one_of(a) for a in x.by_addr[c.new].ancestors())
                    and (c.change_type == "Added" or c.change_type == "Amended" and "DutyAdded" in c.aspects)}
            for batch in _batches(todo, [len(x.by_addr[a].text) for a in todo], 8):
                sheet = Sheet()
                lines = [self.shown(sheet, "N", k, x.by_addr[a], " (신설)" if todo[a].change_type == "Added" else f" (고침 — {_cut(todo[a].note, 200)})",
                                    text=_cut(_flat(full_text(x.by_addr[a])), 600) if _kids(x.by_addr[a]) else None) for a in batch]

                def read(a: dict, sheet=sheet) -> dict:
                    got = {}
                    for r in _items(a, "duties"):
                        ours = (str(r.get("who")).strip().lower(), str(r.get("kind")).strip().lower()) == ("company", "duty")
                        hit, name = self.unit(sheet, r.get("at"), "N") if ours else None, _cut(_flat(str(r.get("name") or "")), 80)
                        if hit and name and (q := self.quoted(hit[1], r)) is not None:
                            got[hit[1].addr] = {"name": name, "quote": q}
                    return got

                qs.append((Question("새 의무", f"{vd.rev_key} {batch[0]}~{batch[-1]}",
                                    P.prompt(f"[{x.title} 의 개정으로 새로 생기거나 고쳐진 글]\n" + "\n".join(lines), P.DUTY), read), k, todo))

        def take(votes: list) -> None:
            for (_, k, todo), v in zip(qs, votes, strict=True):
                for unit, w in (v or {}).items():
                    at = (*k, unit, -1)
                    self.duties[at] = (todo[unit], w.info["name"])
                    self.out.reqs.append(NewReq(at, "Duty", w.info["name"], w.info["quote"], share=w.share))
                    self.out.events.append(EventMark(*k, todo[unit].key, req=at))
                    self.out.reqs += [NewReq((*later, addr, -1), "Duty", w.info["name"], w.info["quote"], share=w.share) for later, addr in self.later(k, unit)]

        return _Job([q for q, _, _ in qs], take)

    def later(self, k: Key, unit: str) -> Iterable[tuple[Key, str]]:
        """그 뒤의 버전에 글이 그대로 있는 같은 조문 — 요건도 같은 이름으로 거기 있어야 다음 개정에서 새것으로 보이지 않는다."""
        name, text = self.diffs[k].keys[unit], squeeze(self.doc(k).by_addr[unit].text)
        for d in self.lib.series[k[0]]:
            if d.version > k[1]:
                addr = next((a for a, n in self.diffs[(d.code, d.version)].keys.items() if n == name), None)
                if addr is None or squeeze(d.by_addr[addr].text) != text:
                    return
                yield (d.code, d.version), addr

    # ── 새 의무를 이미 받는 내부 조문 ──
    def pick_homes(self) -> _Job:
        """새 의무마다, 그 일을 이미 정해 두었을 만한 내부 조를 제목 목록에서."""
        qs: list[tuple[Question, list[ReqAt]]] = []
        by_rev: dict[Key, list[ReqAt]] = defaultdict(list)
        for at in sorted(self.duties):
            by_rev[at[:2]].append(at)
        for k, ats in by_rev.items():
            x = self.doc(k)
            rows, at_no = self.listing([f for f in self.followers(k) if self.rank(f[0]) > FORM])
            for lo in range(0, len(rows), LIST_MAX):
                part = "[회사 규정의 조 목록]\n" + "\n".join(rows[lo:lo + LIST_MAX])
                for batch in _batches(ats, [len(x.by_addr[a[2]].text) for a in ats], 6):
                    sheet = Sheet()
                    lines = [self.shown(sheet, "N", k, x.by_addr[a[2]], f" — {self.duties[a][1]}") for a in batch]
                    tags = {f"N{i}": a for i, a in enumerate(batch, 1)}

                    def read(a: dict, sheet=sheet, at_no=at_no, tags=tags) -> dict:
                        got = {}
                        for r in _items(a, "picks"):
                            if self.unit(sheet, r.get("at"), "N") is None:
                                continue
                            tag = re.sub(r"[^N\d]", "", str(r.get("at")).upper())
                            for i, n in enumerate((r.get("list") or [])[:P.PICKS]):
                                m = re.search(r"\d+", str(n))
                                if m and int(m.group(0)) in at_no and tag in tags:
                                    got.setdefault((tags[tag], at_no[int(m.group(0))]), {"n": i})
                        return got

                    qs.append((Question("후보 고르기", f"새 의무 {k[0]}@{k[1]}", P.prompt("[새 의무]\n" + "\n".join(lines), part, P.PICK_HOME), read, loose=True), batch))

        def take(votes: list) -> None:
            self.homes.update(self.best(((at, home, w) for v in votes for (at, home), w in (v or {}).items()), P.PICKS))

        return _Job([q for q, _ in qs], take)

    def words(self, texts: list[str], keys: list[Key]) -> str:
        """글에 나오는 용어의 뜻풀이 — 이름이 다른 같은 것을 가리려면 뜻을 알아야 한다."""
        body, out = " ".join(texts), {}
        for k in keys:
            x = self.doc(k)
            for d in self.got[k].defs:
                if d.label in body and (d.label, x.code) not in out:
                    out[(d.label, x.code)] = f"- 「{d.label}」({x.short or x.title}): {_cut(self.meaning(k, d), 200)}"
        return "[용어의 뜻]\n" + "\n".join(out.values()) if out else ""

    def meaning(self, k: Key, d: TermDef) -> str:
        """용어의 뜻풀이 — 정의 조의 호(「"○○"란 …을 말한다」)는 그 문장 그대로, 본문 안의 약칭은 그것이 가리키는 말만."""
        text = self.doc(k).by_addr[d.unit].text
        got = _flat(definiens(text, d))
        return _flat(text) if d.how == "definition" and got.startswith(('""', "“”", "「」", "‘’", "''")) else got

    def alike(self, k: Key, u: XUnit, keys: list[Key]) -> list[tuple[Key, str]]:
        """새 글과 말은 달라도 같은 것을 다루는 내부 조 — 새 용어와 같다고 본 용어를 쓰는 조, 주제가 같은 조. 앞의 질문에서 읽은 것을 재료로 쓴다."""
        chain = {a.addr for a in chain_of(u)}
        same = {(t.code, t.label) for t in self.out.terms if (t.to, t.to_version) == k and (t.to_unit in chain or t.to_label in u.text)}
        used = Counter((f, self.doc(f).by_addr[w.unit].top.addr) for f in keys for w in self.got[f].uses if (w.doc, w.label) in same)
        topics = {t.key for t in self.out.tags if t.kind == "TOPIC" and (t.code, t.version) == k and t.unit in chain}
        about = Counter(((t.code, t.version), self.doc((t.code, t.version)).by_addr[t.unit].top.addr) for t in self.out.tags
                        if t.kind == "TOPIC" and t.key in topics and (t.code, t.version) in keys)
        return [c for c, _ in used.most_common(5)] + [c for c, _ in about.most_common(5)]

    def against(self, sheet: Sheet, at: ReqAt, home: tuple[Key, str]) -> str:
        """새 의무 하나와 내부 조 하나를 나란히. 새 글의 번호는 적지 않는다 — 회사의 글이 적은 옛 번호(「제2항제4호」)와 새 번호가 같으면 그것만 보고 같은 것이라 한다.

        「지체 없이」 처럼 때를 적은 말도 뺀다(`_WHEN`) — 그 일을 정해 두었는지를 묻는 자리인데, 보이면 회사가 며칠이라고 정해 둔 것을 「지체 없이가 빠졌다」 고 한다."""
        k, (c, a) = at[:2], home
        x, y = self.doc(k), self.doc(c)
        u, top = x.by_addr[at[2]], y.by_addr[a]
        duty = self.shown(sheet, "D", k, u, f" — {_WHEN.sub('', self.duties[at][1])}", f"{x.short or x.title} 「{u.top.title}」 에 새로 생긴 글", _WHEN.sub("", u.text))
        words = self.words([full_text(u), *(b.text for b in u.ancestors()), full_text(top)], [k, c])
        return "\n\n".join(p for p in ("[새 의무]\n" + duty, "[회사의 조문] (여기에 적힌 다른 규범의 번호는 이번 개정 전의 것이다)\n" + sheet.article("N", y, top), words) if p)

    def parts(self, sheet: Sheet, rows: list[dict]) -> tuple[list[str], list[str]]:
        """새 의무가 시키는 일 가운데 (정해 둔 자리들, 빠진 일들)."""
        held, lost = [], []
        for r in rows:
            hit = self.unit(sheet, r.get("at"), "N") if str(r.get("at") or "").strip() else None
            if hit is not None and self.quoted(hit[1], r) is not None:
                held.append(settle(hit[1]).addr)
            else:
                lost.append(_cut(_flat(str(r.get("what") or "")), 60))
        return held, lost

    def holds(self) -> _Job:
        """새 의무마다, 그 일의 전부나 일부를 정해 둔 내부 조를 가린다 — 조 하나에 질문 하나. 빠짐없이 정했는지는 `covered` 가 따진다.

        새 의무가 앞의 조문에 **예외**를 두는 것이면(「제1항 단서에도 불구하고 ○○이 정하는 것은 …」) 질문이 다르다: 골라낸 것(「○○이 정하는 것」)을 따로 말한 조문인가.
        회사의 일반 규정은 예외가 없던 때의 것이라 그것을 받지 못하는데, 대상을 요약하게 하면 그 꾸밈말을 빠뜨리고 같다고 한다.
        """
        qs: list[tuple[Question, ReqAt, tuple[Key, str]]] = []
        for at in sorted(self.duties):
            k, x = at[:2], self.doc(at[:2])
            u, keys = x.by_addr[at[2]], [f for f in self.followers(at[:2]) if self.rank(f[0]) > FORM]
            up = u.parent if u.parent is not None and u.parent.text else u
            chain = {a.addr for a in chain_of(u)}
            excepts = any(c.rel == "exceptionTo" and c.src in chain for c in self.got[k].cites)
            for home in list(dict.fromkeys([*self.homes[at], *self.alike(k, u, keys), *self.near(u, keys), *self.near(up, keys, 2)]))[:HOMES_MAX]:
                sheet = Sheet()

                def holds(a: dict, sheet=sheet) -> dict | None:
                    reach = str(a.get("reach") or "").strip().lower()
                    if reach not in ("same", "wider", "part", "other") or not isinstance(a.get("parts"), list):
                        return None                                   # 온전하지 않은 답. 빈 목록은 온전한 답이다 — 정해 둔 데가 없다
                    return {"yes": {}} if reach != "other" and self.parts(sheet, _items(a, "parts"))[0] else {}

                def names(a: dict, sheet=sheet) -> dict | None:
                    if not isinstance(a.get("named"), str) or not isinstance(a.get("picked"), str) or a["named"].strip() and not a["picked"].strip():
                        return None                                   # 둘 다 비운 것은 온전한 답이다 — 골라낸 것을 말한 데가 없다
                    hit = self.unit(sheet, a.get("at"), "N") if a["named"].strip() else None
                    return {"yes": {}} if hit is not None and self.quoted(hit[1], a, "named") is not None else {}

                body = self.against(sheet, at, home)
                qs.append((Question("그 일을 정한 조문", f"{k[0]}@{k[1]} {at[2]} ← {home[0][0]} {home[1]}", P.prompt(body, P.EXCEPT if excepts else P.HOLDS),
                                    names if excepts else holds, screen=2), at, home))

        def take(votes: list) -> None:
            for (_, at, home), v in zip(qs, votes, strict=True):
                if v:
                    self.holding[at].append(home)

        return _Job([q for q, *_ in qs], take)

    def covered(self) -> _Job:
        """그 일을 정해 둔 조마다, 새 의무를 **빠짐없이** 받는가. 하나라도 빠졌으면 받는 것이 아니다 — 무엇이 빠졌는지 적어 둔다(`partial`)."""
        qs: list[tuple[Question, ReqAt, Key]] = []
        for at, homes in sorted(self.holding.items()):
            for home in homes:
                sheet = Sheet()

                def read(a: dict, sheet=sheet) -> dict | None:
                    rows, gone = _items(a, "parts"), a.get("missing")
                    if not isinstance(gone, list) or not (rows or gone):
                        return None
                    held, lost = self.parts(sheet, rows)
                    lost += [m for m in (_cut(_flat(str(m)), 60) for m in gone) if m and not any(squeeze(m) in squeeze(x) or squeeze(x) in squeeze(m) for x in lost if x)]
                    verdict = "full" if held and not lost else "partial" if held else "none"
                    return {("verdict", verdict): {"lost": [x for x in lost if x]}} | {("at", unit): {} for unit in held}

                body = self.against(sheet, at, home)
                qs.append((Question("이미 받는 조문", f"{at[0]}@{at[1]} {at[2]} ← {home[0][0]} {home[1]}", P.prompt(body, P.COVERED), read, effort="medium", loose=True), at, home[0]))

        def take(votes: list) -> None:
            for (_, at, k), v in zip(qs, votes, strict=True):
                share = {key[1]: w for key, w in (v or {}).items() if key[0] == "verdict"}
                full, some = (share[n].share if n in share else 0.0 for n in ("full", "partial"))
                if full + some <= 0.5:
                    continue
                unit = min((-w.share, key[1]) for key, w in v.items() if key[0] == "at")[1]            # 가장 많이 짚은 자리
                if full > 0.5:
                    me = self.duty_at(k, unit, self.duties[at][1], full)
                    self.out.req_links.append(ReqLink(me, "implements", at, "새 의무를 이미 정해 두었다", full))
                else:
                    lost = ", ".join((share.get("partial") or share["full"]).info["lost"])
                    self.out.links.append(Link(*k, unit, *at[:3], "partial", _cut(f"빠진 것: {lost}", 190), share=round(full + some, 2)))

        return _Job([q for q, *_ in qs], take)

    def duty_at(self, k: Key, unit: str, name: str, share: float) -> ReqAt:
        """내부 조문의, 값이 없는 의무 — 이미 만들어 둔 것이 있으면 그것."""
        have = [q for q in self.out.reqs if q.at[:3] == (*k, unit)]
        same = next((q for q in have if q.kind == "Duty" and q.label == name), None)
        if same is not None:
            return same.at
        at = (*k, unit, -1 - len(have))
        self.out.reqs.append(NewReq(at, "Duty", name, _cut(_flat(self.doc(k).by_addr[unit].text), 180), share=share))
        return at

    # ── 새 용어 ──
    def terms(self) -> _Job:
        qs: list[Question] = []

        def ask(about: str, new: list[tuple[Key, TermDef]], mine: list[tuple[Key, TermDef]]) -> None:
            def show(letter: str, rows: list[tuple[Key, TermDef]]) -> tuple[str, dict[str, tuple[Key, TermDef]]]:
                at, lines = {}, []
                for i, (k, d) in enumerate(rows, 1):
                    x = self.doc(k)
                    at[f"{letter}{i}"] = (k, d)
                    lines.append(f"[{letter}{i}] 「{d.label}」 — {unit_label(x, x.by_addr[d.unit])}: {_cut(self.meaning(k, d), 260)}")
                    if letter == "A":                                 # 「시행령 제○조제○호의 금융투자상품」 이 무엇인지는 그 글을 보아야 안다
                        lines += self.pointed(k, x.by_addr[d.unit])
                return "\n".join(lines), at

            upper, at_a = show("A", new)
            lower, at_b = show("B", mine)

            def read(a: dict) -> dict:
                got = {}
                for r in _items(a, "terms"):
                    q = at_b.get(re.sub(r"[^B\d]", "", str(r.get("b") or "").upper()))
                    for t in re.findall(r"A\d+", str(r.get("same") or "").upper()) if q else ():
                        if (p := at_a.get(t)) is not None:
                            got[((*q[0], q[1].unit, q[1].label), (*p[0], p[1].unit, p[1].label))] = {"why": _cut(_flat(str(r.get("why") or "")), 180)}
                return got

            qs.append(Question("새 용어", about, P.prompt("[윗문서의 용어]\n" + upper, "[회사 규정의 용어]\n" + lower, P.TERM), read, effort="medium"))

        for k, vd in sorted(self.diffs.items()):
            born = {c.term for c in vd.changes if c.term and "TermAdded" in c.aspects}
            new = [(k, d) for d in self.got[k].defs if vd.terms[(d.unit, d.label)] in born]
            # 뜻이나 이름이 바뀐 용어는 **바뀌기 전의 것**과 비교한다 — 회사의 용어는 그때의 뜻을 받아 적은 것이다
            old, moved = (k[0], vd.prev), {c.term for c in vd.changes if c.term and {"TermChanged", "TermRenamed"} & set(c.aspects)}
            was = [(old, d) for d in self.got[old].defs if self.diffs[old].terms[(d.unit, d.label)] in moved] if moved else []
            mine = [(f, d) for f in self.followers(k) for d in self.got[f].defs]
            for part in _batches(mine, [min(len(self.meaning(f, d)), 260) for f, d in mine], 30, 9000):
                if new:
                    ask(vd.rev_key, new, part)
                if was:
                    ask(f"{vd.rev_key} 바뀐 용어", was, part)

        # 정의가 번호나 문서 이름으로 가리켜 규칙이 이미 이은 것 — 두 번 적지 않는다
        known = {(*k, d.unit, d.label, code, label) for k, e in self.got.items() for d in e.defs for code, label in d.adopts}

        def take(votes: list) -> None:
            for v in votes:
                self.out.terms += [TermLink(*mine, *upper, w.info["why"], w.share) for (mine, upper), w in (v or {}).items() if (*mine, upper[0], upper[3]) not in known]

        return _Job(qs, take)

    # ── 요건 잇기 ──
    def number(self, k: Key, q: Req) -> str:
        """요건 하나를 적는 법 — 조문의 글과 그 안의 숫자."""
        return f"{self.whose(k, q)}: {_cut(_flat(self.doc(k).by_addr[q.unit].text), 420)} — 숫자 「{q.text}」"

    def whose(self, k: Key, q: Req) -> str:
        """그 숫자가 적힌 조문의 이름과 윗글."""
        u = self.doc(k).by_addr[q.unit]
        up = " / ".join(_cut(_flat(a.text), 120) for a in reversed(u.ancestors()) if a.text)
        return unit_label(self.doc(k), u) + (f" (윗글: {up})" if up else "")

    def blank(self, k: Key, q: Req) -> str:
        """숫자 둘이 같은 일에 대한 것인지 물을 때 적는 법 — **값을 가리고, 그 숫자가 든 문장만** 적는다.

        같은 일인지는 값과 상관이 없는데 값을 보여 주면 3년과 10년처럼 크게 다를 때 아니라고 하고, 한 항에 숫자가 둘이면 앞의 숫자를 보고 답한다(2026-12-23 실측).
        """
        text = self.hidden(self.doc(k).by_addr[q.unit], q)
        said = next((m.group(0) for m in _SENTENCE.finditer(text) if m.start() <= q.start < m.end()), text)
        return f"{self.whose(k, q)}: {_cut(_flat(said), 420)}"

    @staticmethod
    def hidden(u: XUnit, q: Req) -> str:
        return f"{u.text[:q.start]}⟦{_HIDDEN.get(q.kind, '숫자')}⟧{u.text[q.start + len(q.text):]}"

    def upper_reqs(self, k: Key, unit: XUnit, group: str | None, n: int = 8) -> list[tuple[Key, Req]]:
        """맞출 만한 윗문서의 숫자 — 그 조가 인용했거나 이행하는 조, 후보로 고른 조의 것이 먼저이고 그다음은 글이 닮은 차례."""
        top, x = unit.top, self.doc(k)
        linked = self.cited(k, top) | {(c[0], self.doc(c).by_addr[a].top.addr) for c, a in self.picks[(k, top.addr)]}
        linked |= {(ln.to, self.doc((ln.to, ln.to_version)).by_addr[ln.dst].top.addr) for ln in self.out.links
                   if ln.rel == "implements" and (ln.code, ln.version) == k and x.by_addr[ln.src].top is top}
        rows = []
        for c in self.uppers(k):
            y = self.doc(c)
            for q in self.got[c].reqs:
                t = y.by_addr[q.unit]
                if (group is None or REQ_GROUP.get(q.kind) == group) and t.top.kind != "Addendum":
                    rows.append(((c[0], t.top.addr) not in linked, -self.vec.sim(unit, t), c, q.unit, q.start, q))
        rows.sort(key=lambda r: r[:5])
        return [(r[2], r[5]) for r in rows[:n]]

    def loose_numbers(self) -> Iterable[tuple[Key, Req, XUnit]]:
        """이을 데를 규칙이 찾지 못한 내부의 숫자."""
        for k in self.inner:
            for q in self.got[k].reqs:
                u = self.doc(k).by_addr[q.unit]
                if not q.implements and u.top.kind != "Addendum":
                    yield k, q, u

    def req_links(self) -> _Job:
        """내부의 숫자마다 그것이 따른 윗문서의 숫자 — 같은 일에 대한 것인가를 짝마다 묻는다. 여럿이면 가까운 것 하나(`upper_reqs` 의 차례)."""
        rows = [(k, q, u, self.upper_reqs(k, u, REQ_GROUP.get(q.kind))) for k, q, u in self.loose_numbers() if q.kind != "LeadTime"]
        return self.number_pairs("요건 잇기", P.REQ, same_thing, "같은 일: ", rows)

    def leads(self) -> _Job:
        """「며칠 전까지」 처럼 **미리 두는 시간** 안에 들어가야 하는 윗문서의 기한 — 그 기한이 길어지면 미리 둔 시간이 모자라게 된다.

        윗문서도 미리 두게 한 시간이 있으면 그것이 먼저다. 매뉴얼의 신청 기한은 지침의 신청 기한 안에 들고, 그 위의 심사 기한은 지침을 거쳐 닿는다.
        """
        rows = []
        for k, q, u in self.loose_numbers():
            if q.kind == "LeadTime":
                near = [c for c in self.upper_reqs(k, u, REQ_GROUP["LeadTime"]) if c[1].kind in ("LeadTime", "Deadline")]
                rows.append((k, q, u, sorted(near, key=lambda c: c[1].kind != "LeadTime")))
        return self.number_pairs("미리 두는 시간", P.LEAD, fits_inside, "미리 둔 시간 안에 끝나야 하는 일: ", rows, effort="medium")

    def number_pairs(self, kind: str, task: str, verdict: Callable[[dict], bool | None], why: str,
                     rows: Iterable[tuple[Key, Req, XUnit, list[tuple[Key, Req]]]], once: bool = True, effort: str = "low", pointed: bool = False) -> _Job:
        """내부의 숫자 하나와 윗문서의 숫자 하나를 마주 놓고 묻는다 → 숫자마다 그렇다고 한 것을 고른다(`choose`, once 가 아니면 모두)."""
        def read(a: dict) -> dict | None:
            yes = verdict(a)
            return None if yes is None else {"yes": {"why": _cut(why + _flat(str(a.get("theirs") or "")), 180)}} if yes else {}

        qs: list[tuple[Question, ReqAt, ReqAt, bool]] = []
        for k, q, u, cands in rows:
            whole = Sheet().article("N", self.doc(k), u.top).replace(_flat(u.text), _flat(self.hidden(u, q)))
            ours = f"[회사의 조문]\n{whole}\n[회사 규정의 숫자]\n[N1] {self.blank(k, q)}"
            for c, r in cands:
                about = f"{k[0]}@{k[1]} {q.unit} 「{q.text}」 → {c[0]} {r.unit} 「{r.text}」"
                theirs = "\n".join([f"[윗문서의 숫자]\n[C1] {self.blank(c, r)}", *(self.pointed(c, self.doc(c).by_addr[r.unit]) if pointed else ())])
                qs.append((Question(kind, about, P.prompt(ours, theirs, task), read, effort, screen=2),
                           (*k, q.unit, q.start), (*c, r.unit, r.start), r.kind == q.kind))

        def take(votes: list) -> None:
            found: dict[ReqAt, list[tuple[bool, ReqLink]]] = defaultdict(list)
            for (_, me, to, alike), v in zip(qs, votes, strict=True):
                if v:
                    found[me].append((alike, ReqLink(me, "implements", to, v["yes"].info["why"], v["yes"].share)))
            for rows in found.values():
                self.out.req_links += [self.choose(rows)] if once else [link for _, link in rows]

        return _Job([q for q, *_ in qs], take)

    @staticmethod
    def choose(rows: list[tuple[bool, ReqLink]]) -> ReqLink:
        """그렇다고 한 숫자 가운데 이을 것 하나. 한 문서 안에서는 같은 종류의 숫자(미리 두는 시간이면 윗문서의 미리 두는 시간)가 먼저고, 문서끼리는 **많이 그렇다고 한 것**이 먼저다.

        문서를 가리지 않고 종류부터 보았더니, 회사 규정의 상관없는 「5영업일 전까지」 가 협회의 심사 기한을 밀어냈다(2026-12-26). 같으면 앞의 것이다."""
        best: dict[str, tuple[bool, ReqLink]] = {}
        for row in rows:
            doc = row[1].to[0]
            best[doc] = max(best.get(doc, row), row, key=lambda r: (r[0], r[1].share))
        return max(best.values(), key=lambda r: (r[1].share, r[0]))[1]

    def new_numbers(self) -> _Job:
        """개정으로 새로 생긴 숫자마다 — 같은 일을 이미 정해 둔 내부의 숫자. 새 숫자 하나를 여러 조문이 정해 두었을 수 있다.

        새 글이 번호로 가리킨 글을 함께 보인다: 「제3호 각 목의 자가 제공한 가격」 만 보고는 회사가 이름을 풀어 적은 것(회계법인, 감정평가법인)과 같은 줄 모른다.
        """
        rows = []
        for k, vd in sorted(self.diffs.items()):
            for c in vd.changes:
                to = self.req_at(k, c.req) if c.req and c.old_value is None and c.new_value is not None else None
                if to is None:
                    continue
                q = next(r for r in self.got[k].reqs if (r.unit, r.start) == to[2:])
                u = self.doc(k).by_addr[q.unit]
                near = [(-self.vec.sim(u, self.doc(f).by_addr[r.unit]), f, r.unit, r.start, r) for f in self.followers(k) for r in self.got[f].reqs
                        if REQ_GROUP.get(r.kind) == REQ_GROUP.get(q.kind) and self.doc(f).by_addr[r.unit].top.kind != "Addendum"]
                rows += [(f, r, self.doc(f).by_addr[r.unit], [(k, q)]) for _, f, _, _, r in sorted(near, key=lambda r: r[:4])[:NEW_NEAR]]
        return self.number_pairs("새 숫자", P.REQ, same_thing, "같은 일: ", rows, once=False, effort="medium", pointed=True)

    def defers(self) -> _Job:
        """값을 스스로 적지 않고 다른 조문에 맡긴 것 — 「…에서 정한 기간 이상」. 그런 말이 있는 조문만 묻는다."""
        qs: list[tuple[Question, Key, str]] = []
        for k in self.inner:
            x = self.doc(k)
            for u in x.units:
                m = _DEFER.search(u.text)
                if m is None or u.top.kind == "Addendum":
                    continue
                cands = self.upper_reqs(k, u, None, 12)
                if not cands:
                    continue
                at = {f"C{i}": (c, r) for i, (c, r) in enumerate(cands, 1)}
                body = f"[회사의 조문]\n[N1] {unit_label(x, u)}: {_flat(u.text)}\n\n[후보 — 윗문서의 숫자]\n" + "\n".join(f"[C{i}] {self.number(c, r)}" for i, (c, r) in enumerate(cands, 1))

                def read(a: dict, at=at, u=u) -> dict:
                    t = at.get(re.sub(r"[^C\d]", "", str(a.get("to") or "").upper()))
                    q = self.quoted(u, a) if t else None
                    return {(*t[0], t[1].unit, t[1].start): {"quote": q, "name": _cut(_flat(str(a.get("name") or "")), 80), "like": t[1]}} if q else {}

                qs.append((Question("맡긴 값", f"{k[0]}@{k[1]} {u.addr}", P.prompt(body, P.DEFER), read), k, u.addr))

        def take(votes: list) -> None:
            for (_, k, unit), v in zip(qs, votes, strict=True):
                for to, w in (v or {}).items():
                    like: Req = w.info["like"]
                    n = sum(1 for q in self.out.reqs if q.at[:3] == (*k, unit))
                    at = (*k, unit, -1 - n)
                    self.out.reqs.append(NewReq(at, like.kind, w.info["name"] or w.info["quote"], w.info["quote"], like.direction, like.unit_of, w.share))
                    self.out.req_links.append(ReqLink(at, "defersTo", to, "값을 스스로 적지 않고 맡겼다", w.share))

        return _Job([q for q, _, _ in qs], take)

    # ── 옮겨 적은 값 · 요건의 이름 ──
    def copied(self) -> _Job:
        """윗문서의 숫자와 값이 같은 내부의 숫자 — 우리가 지킬 값인가, 남이 지킬 값을 옮겨 적은 것인가."""
        value = {(*k, q.unit, q.start): q for k in self.got for q in self.got[k].reqs}
        rows = []
        for k in self.inner:
            for q in self.got[k].reqs:
                me = (*k, q.unit, q.start)
                to = [(c, self.lib.as_of(c, k[1]).version, unit, start) for c, unit, start in q.implements] + [r.to for r in self.out.req_links if r.at == me]
                if any(t in value and (value[t].value, value[t].unit_of) == (q.value, q.unit_of) for t in to):
                    rows.append((k, q))
        qs: list[tuple[Question, dict[str, ReqAt]]] = []
        for batch in _batches(rows, [400] * len(rows), 10):
            at = {f"N{i}": (*k, q.unit, q.start) for i, (k, q) in enumerate(batch, 1)}
            units = {f"N{i}": self.doc(k).by_addr[q.unit] for i, (k, q) in enumerate(batch, 1)}

            def read(a: dict, at=at, units=units) -> dict:
                got = {}
                for r in _items(a, "who"):
                    t = re.sub(r"[^N\d]", "", str(r.get("at") or "").upper())
                    if t in at and str(r.get("side")).strip().lower() == "them" and self.quoted(units[t], r) is not None:
                        got[at[t]] = {}
                return got

            qs.append((Question("옮겨 적은 값", f"{len(batch)}개", P.prompt("[회사 규정의 숫자]\n" + "\n".join(f"[N{i}] {self.number(k, q)}" for i, (k, q) in enumerate(batch, 1)),
                                                                              P.COPIED), read), at))

        def take(votes: list) -> None:
            for v in votes:
                self.out.marks += [ReqMark(at, direction="Exactly") for at in (v or {})]

        return _Job([q for q, _ in qs], take)

    def labels(self) -> _Job:
        """화면에 보일 요건의 이름 — 내부의 숫자 전부와, 거기에 이어졌거나 개정으로 바뀐 외부의 숫자."""
        want = {(*k, q.unit, q.start): (k, q) for k in self.inner for q in self.got[k].reqs}
        linked = {r.to for r in self.out.req_links} | {(c, self.lib.as_of(c, k[1]).version, unit, start)
                                                       for k in self.inner for q in self.got[k].reqs for c, unit, start in q.implements}
        moved = {(k[0], c.req) for k, vd in self.diffs.items() for c in vd.changes if c.req}
        for k in sorted(self.got):
            for q in self.got[k].reqs:
                if (*k, q.unit, q.start) in linked or (k[0], self.diffs[k].reqs[(q.unit, q.start)]) in moved:
                    want.setdefault((*k, q.unit, q.start), (k, q))
        qs: list[Question] = []
        for batch in _batches(sorted(want), [350] * len(want), 12):
            at = {f"N{i}": a for i, a in enumerate(batch, 1)}

            def read(a: dict, at=at) -> dict:
                got = {}
                for r in _items(a, "names"):
                    t, name = re.sub(r"[^N\d]", "", str(r.get("at") or "").upper()), _cut(_flat(str(r.get("name") or "")), 60)
                    if t in at and name:
                        got[at[t]] = {"name": name}
                return got

            qs.append(Question("요건의 이름", f"{len(batch)}개", P.prompt("[숫자]\n" + "\n".join(f"[N{i}] {self.number(*want[a])}" for i, a in enumerate(batch, 1)), P.LABEL), read))

        def take(votes: list) -> None:
            for v in votes:
                self.out.marks += [ReqMark(at, label=w.info["name"]) for at, w in (v or {}).items()]

        return _Job(qs, take)

    # ── 차례 ──
    async def run(self) -> Reading:
        await self.phase("조문과 개정 읽기", self.topics(), self.roles(), self.scopes(), self.pick_uppers(), self.new_duties(), self.terms())
        await self.phase("이행 찾기", self.implements(), self.pick_homes())
        await self.phase("이행의 확인과 새 의무를 정한 조문", self.confirm(), self.holds())
        await self.phase("요건 잇기와 이미 받는 조문", self.req_links(), self.leads(), self.new_numbers(), self.defers(), self.covered())
        await self.phase("옮겨 적은 값과 요건의 이름", self.copied(), self.labels())
        self.nearest_numbers()
        return self.done()

    def nearest_numbers(self) -> None:
        """숫자끼리의 잇기도 **바로 윗문서와의 것만** 남긴다 — 매뉴얼의 숫자가 지침의 것을, 지침의 것이 규정의 것을 따르면 매뉴얼과 규정 사이는 그래프의 경로가 잇는다."""
        name = lambda at: (at[0], req_name(self.diffs, at))      # noqa: E731 — 버전이 달라도 같은 요건이다
        up: dict[tuple[str, str], set[tuple[str, str]]] = defaultdict(set)
        for k in self.got:
            for q in self.got[k].reqs:
                up[name((*k, q.unit, q.start))] |= {name((c, self.lib.as_of(c, k[1]).version, unit, start)) for c, unit, start in q.implements}
        for r in self.out.req_links:
            up[name(r.at)].add(name(r.to))

        def above(n: tuple[str, str], seen: set) -> set:
            for m in up.get(n, ()):
                if m not in seen:
                    seen.add(m)
                    above(m, seen)
            return seen

        far = [r for r in self.out.req_links if r.rel == "implements" and any(name(r.to) in above(m, set()) for m in up[name(r.at)] - {name(r.to)})]
        self.out.dropped["요건 잇기: 사이의 문서를 거쳐 이미 이어졌다"] += len(far)
        self.out.req_links = [r for r in self.out.req_links if r not in far]

    def done(self) -> Reading:
        """같은 요건에 나눠 적은 것(이름, 방향)을 한 줄로 모은다."""
        marks: dict[ReqAt, ReqMark] = {}
        for m in self.out.marks:
            was = marks.get(m.at, ReqMark(m.at))
            marks[m.at] = ReqMark(m.at, was.label or m.label, was.direction or m.direction)
        self.out.marks = list(marks.values())
        return self.out.tidy()


async def read_space(cfg: dict, got: dict[Key, Extraction], lib: Library, diffs: dict[Key, VersionDiff], ask: Ask, *, votes: int = 3,
                     on_step: Callable[[str], None] | None = None) -> Reading:
    """문서 세트 하나를 LLM 으로 읽는다. 재료는 규칙으로 추출한 것(`di_extract.extract_space`)과 개정판을 비교한 것(`di_diff.diff_space`)이다."""
    return await Reader(cfg, got, lib, diffs, ask, votes, on_step).run()


_WHEN = re.compile(r"(?:지체\s?없(?:이|는)|즉시|곧바로|신속(?:히|하게)|조속히|정기적으로|주기적으로|수시로)\s?")            # 때를 숫자 없이 적은 말
_NORM_NAME = re.compile(r"(?:규정|기준|법|에\s?관한\s?법률)")            # 범위의 이름 바로 뒤에 이 말이 오면 규범의 이름이다(「금융투자업규정」)
_AMOUNT = r"(?:기간|기한|횟수|주기|한도|비율|금액|시한|기일)"
_DEFER = re.compile(rf"(?:정한|정하는|정해진|따른|규정한|규정하는|의한|통보받은)\s?(?:[가-힣]{{1,8}}\s){{0,2}}{_AMOUNT}"      # 「…에서 정한 기간 이상」
                    rf"|{_AMOUNT}(?:은|는|에 관하여는)\s[^.]{{0,60}}?(?:정하는|정한|규정하는|규정한)\s?바에")                    # 「기한은 …에서 정하는 바에 따른다」
