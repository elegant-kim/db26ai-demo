"""정해 둔 답을 돌려주는 LLM — 문서 변경 영향도 분석의 테스트들이 함께 쓴다(`test_di_llm` · `test_di_mapping` · `test_di_store`).

LLM 이 낀 코드를 LLM 없이 돌리려고 있다. 질문은 `app/di_prompts.py` 의 글로 끝나므로 그것으로 종류를 알아본다. 답에 적을 번호는 질문마다 새로 매겨지니 테스트에
적지 않고 `at`(그 글이 적힌 줄의 번호)과 `number`(제목 목록에서의 번호)로 찾는다.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict

from app import di_prompts as P

TASKS = {"topic": P.TOPIC, "topic_new": P.TOPIC_NEW, "role": P.ROLE, "outside": P.OUTSIDE, "scope": P.SCOPE, "pick_upper": P.PICK_UPPER, "pick_home": P.PICK_HOME,
         "implements": P.IMPLEMENTS, "check": P.CHECK, "duty": P.DUTY, "holds": P.HOLDS, "except": P.EXCEPT, "covered": P.COVERED, "term": P.TERM, "req": P.REQ, "lead": P.LEAD,
         "defer": P.DEFER, "copied": P.COPIED, "label": P.LABEL}
NONE = {"what": "그 일", "at": "", "quote": ""}
AXES = {"ours": "", "theirs": "", "target": "other", "act": "other"}
SAME = {"ours": "그 일", "theirs": "그 일", "target": "same", "act": "same"}
# 정하지 않은 질문의 답은 「없다」 다. 하나만 다르다 — 이행의 확인은 앞에서 그렇다고 한 짝만 묻는 것이라 맞다고 답한다
NOTHING = {"implements": {"ours": "", "theirs": "", "rel": "no", "pairs": []}, "check": SAME, "holds": {"target": "", "ours": "", "reach": "other", "parts": [NONE]},
           "except": {"picked": "그것", "at": "", "named": ""},
           "covered": {"parts": [NONE], "missing": ["그 일"]}, "req": AXES, "lead": {"steps": [], "theirs": "", "when": "other"},
           "topic_new": {"about": "", "about_topic": "", "does": "", "does_topic": "", "quote": ""}, "defer": {"says": "", "to": "", "name": "", "quote": ""}}


class Fake:
    """질문의 종류마다 정해 둔 답. 답 = 질문의 글을 받아 답 하나(dict · 글 · 예외)나 **회차마다의 답 목록**을 돌려주는 함수. 정하지 않은 질문에는 「없다」 고 답한다."""

    def __init__(self, **answers):
        self.answers, self.seen, self.round, self.effort = answers, defaultdict(list), Counter(), defaultdict(set)

    async def ask(self, prompts: list[str], effort: str) -> list:
        return [self.one(p, effort) for p in prompts]

    def one(self, prompt: str, effort: str):
        kind = next(k for k, task in TASKS.items() if prompt.endswith(task.strip("\n")))
        if not self.round[prompt]:
            self.seen[kind].append(prompt)
        self.effort[kind].add(effort)
        got = self.answers[kind](prompt) if kind in self.answers else words(prompt) if kind == "scope" else NOTHING.get(kind, {"empty": []})
        if isinstance(got, list):
            got = got[self.round[prompt] % len(got)]
        self.round[prompt] += 1
        return got if isinstance(got, (str, Exception)) else json.dumps(got, ensure_ascii=False)


def at(prompt: str, text: str) -> str:
    """그 글이 적힌 줄의 번호."""
    tag = ""
    for ln in prompt.splitlines():
        m = re.match(r"\s*\[([A-Z]\d+(?:-\d+)?)\]", ln)
        tag = m.group(1) if m else tag
        if text in ln and not ln.strip().startswith(("(윗글", "(가리킨 글")):
            return tag
    raise AssertionError(f"질문에 없는 글: {text}\n{prompt[-1500:]}")


def words(prompt: str, part: str = "other", only: tuple[str, ...] = ()) -> dict:
    """적용 범위의 답 — 나온 말마다 한 줄씩. only 를 주면 그 말들만 part, 나머지는 지나가는 말이다."""
    found = re.findall(r"S\d+", next(ln for ln in prompt.splitlines() if "나온 말:" in ln).split("나온 말:")[1])
    return {"who": "", "what": "", "words": [{"word": s, "part": part if not only or s in only else "other"} for s in found]}


def number(prompt: str, title: str) -> int:
    """제목 목록에서 그 조의 번호."""
    return int(next(ln for ln in prompt.splitlines() if re.match(r"\d+ ", ln) and title in ln).split()[0])


def numbers(prompt: str) -> tuple[str, str]:
    """숫자 둘을 마주 놓은 질문에서 (회사의 숫자가 든 줄, 윗문서의 숫자가 든 줄). 값은 ⟦ ⟧ 로 가려져 있다."""
    ours, theirs = prompt.split("[윗문서의 숫자]")
    return ours.split("[회사 규정의 숫자]")[1], theirs.split("[물음]")[0]


# ── 표본 원고(sql/seed/doc_impact_sample)를 빠짐없이 맞게 읽는 답 ─────────────
def sample_reader() -> Fake:
    """원고의 정답대로 답한다 — LLM 이 다 맞혔을 때 그래프가 정답과 같아지는지를 보려고."""
    def given(p: str, rows: list[tuple]) -> list[tuple]:
        return [r for r in rows if r[0] in p]

    def topic(p):
        return {"topics": [{"at": at(p, t).split("-")[0], "does": "투자광고", "topic": "T2", "quote": q} for t, q in given(p, [
            ("에서 정한 바에 따른다", "회사의 투자광고는"), ("이 지침에서 정한 심의를 거친다", "투자광고는 이 지침에서"), ("투자자에게 제공하는 자료는 운용", "투자자에게 제공하는 자료"),
            ("분기마다 광고 일정표를", "광고 일정표를 만든다")])]}

    def role(p):
        return {"roles": [{"at": at(p, t), "duty": q, "role": "R1", "part": "does", "quote": q} for t, q in given(p, [
            ("광고의 내용을 확인할 수 있으며", "준법감시인은 같은 기준"), ("분기마다 광고 일정표를", "마케팅팀장은 분기마다")])]}

    def scope(p):
        rows = given(p, [("위탁매매 담당 임직원은", "who"), ("공모집합투자기구의 광고물을 온라인 매체에", "what"), ("사모집합투자기구의 판매자료는 투자자에게", "what"),
                         ("판매자료는 모두 배포 전에", "what")])
        return words(p, rows[0][1]) if rows else words(p)

    def pick_upper(p):                                              # 글자가 닮지 않은 조 — 제목 목록에서 고른다
        return {"picks": [{"at": at(p, t), "does": "승인 확인", "list": [number(p, "제4조(사전 승인)")]} for t, in given(p, [("사전 승인을 받았는지 확인한다",)])]}

    def implements(p):
        for mine, upper in (("매매 신고가 들어오면 사전 승인을 받았는지 확인한다", "매매하려면 미리 준법감시팀의 승인을 받는다"), ("심의에 드는 기간을", "준법감시팀에 심사를 신청한다")):
            if mine in p and upper in p:
                return {"ours": mine, "theirs": "앞 단계의 일", "rel": "method", "pairs": [{"at": at(p, mine), "to": at(p, upper), "quote": mine, "to_quote": upper}]}
        return NOTHING["implements"]

    def req(p):
        mine, theirs = numbers(p)
        rows = [("임직원 매매 지침", "분기별 매매명세를", "표준기준(예시) 제20조 제2항"), ("투자광고 심의 지침", "협회의 심사 결과는", "업무규정(예시) 제2-10조"),
                ("마케팅 업무 매뉴얼", "광고물은 ⟦기간⟧ 보관한다", "투자광고 심의 지침 제9조")]
        return SAME if any(doc in mine and own in mine and upper in theirs for doc, own, upper in rows) else AXES

    def lead(p):
        mine, theirs = numbers(p)
        rows = [("투자광고 심의 지침", "업무규정(예시) 제2-10조"), ("마케팅 업무 매뉴얼", "투자광고 심의 지침 제7조")]
        return {**NOTHING["lead"], "when": "between"} if any(a in mine and b in theirs for a, b in rows) else NOTHING["lead"]

    def duty(p):
        if "그 매체의 운영자가 광고물의 내용을" not in p:
            return {"duties": []}
        return {"duties": [{"at": at(p, "그 매체의 운영자가 광고물의 내용을"), "who": "company", "kind": "duty", "name": "온라인 채널 운영자의 확인", "quote": "그 매체의 운영자가 광고물의 내용을 바꾸지 못하게"}]}

    def held(p):
        text = "그 채널의 운영자가 광고의 내용을 바꾸지 못하게"
        return [{"what": "운영자가 내용을 바꾸지 못하는지 확인", "at": at(p, text), "quote": text}] if text in p else None

    def holds(p):
        return {**NOTHING["holds"], "reach": "same", "parts": rows} if (rows := held(p)) else NOTHING["holds"]

    def covered(p):
        return {"parts": held(p), "missing": []}

    def term(p):
        return {"terms": [{"b": at(p, "「디지털 채널」"), "is": "인터넷 홈페이지와 앱", "same": at(p, "「온라인 매체」"), "why": "광고를 싣는 전자적 매체"}] if "「온라인 매체」" in p else []}

    def defer(p):
        return {"says": "기준에 맡김", "to": next(re.match(r"\[(C\d+)\]", ln).group(1) for ln in p.splitlines() if "표준기준(예시) 제12조 제3항" in ln), "name": "광고 관련 기록의 보존",
                "quote": "같은 기준에서 정한 기간 이상 보존"} if "같은 기준에서 정한 기간 이상" in p else NOTHING["defer"]

    def copied(p):
        return {"who": [{"at": at(p, "숫자 「3영업일 이내」"), "side": "them", "quote": "협회의 심사 결과는 신청한 날부터"}] if "숫자 「3영업일 이내」" in p else []}

    return Fake(topic=topic, role=role, scope=scope, pick_upper=pick_upper, implements=implements, req=req, lead=lead, duty=duty, holds=holds,
                covered=covered, term=term, defer=defer, copied=copied)
