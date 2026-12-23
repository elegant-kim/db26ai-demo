"""지어낸 짧은 문서 세트(출장) — 문서 변경 영향도 분석의 엔진과 개정 검토 의견의 테스트가 함께 쓴다. 표본 원고(`sql/seed/doc_impact_sample`)에 없는 모양을 담는다:

  협회 출장기준(예시)   개정 전후 둘. 단서를 제한하는 새 항(제5조제2항), 심사 기한 3 → 7영업일(제6조), 목록 가운데에 들어온 새 호(제7조제2호 — 옛 제2호는 제3호), 정의의 변경,
                        호와 목까지 거느린 새 의무(제8조제2항)
  출장 규정             제8조를 이행하는 조항 — 새 의무를 원칙으로 적을 자리(제4조)
  출장 관리 지침        단서에 기댄 조항(제3조제2항), 신청 기한 5영업일 = 협회의 3영업일 + 내부 검토 2영업일(제4조), 새 의무의 일부만 정해 둔 조항(제6조제2항),
                        이미 정해 두었지만 이행 시기가 다른 조항(제7조제1항 — 새 의무는 「지체 없이」)
  총무 업무 매뉴얼      지침을 따르는 기한(3.1), 협회의 기한을 옮겨 적은 값(3.2), 협회 기준에는 맞지만 지침을 고치면 모자라게 되는 기한(4.1)
"""
from __future__ import annotations

import di_infer as I

from app import di_book as B
from app import di_extract as X
from app import di_impact as E
from app import di_manuscript as M

SPACE = {
    "company": {"key": "Company", "label": "예시회사", "licenses": ["sc_Firm"]},
    "scope": {"sc_Firm": {"label": "회사"}},
    "org": {"U_gen": {"label": "총무팀"}},
    "topic": {"t_trip": {"label": "출장"}, "t_fund": {"label": "지원금"}, "t_keep": {"label": "기록의 보관"}, "t_check": {"label": "출장 결과의 확인"}},
    "approval": {"InternalRegulation": "BoardOfDirectors", "InternalGuideline": "ChiefExecutive", "InternalManual": "DepartmentHead", "InternalForm": "DepartmentHead"},
}
_T = '''+++
code = "T"
title = "협회 출장기준(예시)"
short = "출장기준(예시)"
kind = "SROStandard"
version = "{version}"
partial = true
{revision}+++
제2조(정의) 이 기준에서 쓰는 용어의 뜻은 다음과 같다.
{terms}
제5조(출장의 승인)
@topic t_trip
① 회사는 임직원이 출장을 가기 전에 승인하여야 한다. 다만, 당일 출장은 다녀온 뒤에 보고하게 할 수 있다.
{abroad}제6조(지원금의 심사)
@topic t_fund
① 협회는 회사가 지원을 신청한 날부터 {{{{req er_notice Deadline AtMost {days} BusinessDay label "지원금의 심사 기한"|{days}영업일 이내}}}}에 그 결과를 회사에 알린다.
제7조(출장의 관리) 회사는 다음 각 호의 사항을 지켜야 한다.
@topic t_keep
1. 출장의 목적과 기간을 적어 둘 것
{items}
제8조(출장 결과의 확인)
@topic t_check
① 회사는 출장의 결과를 확인하는 절차를 마련하여야 한다.
{check}'''
STANDARD = (
    _T.format(version="2026-01-01", revision="", days=3, abroad="", check="", items="2. 출장비를 정해진 기준에 따라 지급할 것",
              terms='1. "{{def T_host|초청 기관}}"이란 회사의 임직원을 초청하여 출장비를 부담하는 기관을 말한다.'),
    _T.format(version="2027-01-04", revision='[revision]\nkey = "rev_t_1"\nlabel = "출장기준(예시) 개정"\neffective = "2027-01-04"\n', days=7,
              abroad='② {{cite a5.p1 → exceptionTo|제1항}} 단서에도 불구하고 국외로 가는 당일 출장은 {{req er_abroad Duty label "국외 당일 출장의 사전 승인"|미리 승인하여야 한다}}.\n'
                     '@aspect DutyAdded\n',
              items='2. {{req er_keep Duty label "출장 보고서와 영수증의 보관"|출장 보고서와 영수증을 빠짐없이 보관할 것}}\n@aspect DutyAdded\n3. 출장비를 정해진 기준에 따라 지급할 것\n@was a7.i2',
              check='② 제1항의 절차에는 다음 각 호의 사항이 포함되어야 한다.\n@aspect DutyAdded\n'
                    '1. {{req er_result Duty covered ir_result label "출장 결과와 승인한 내용의 확인"|출장의 결과가 승인한 내용과 같은지를 출장이 끝난 뒤 지체 없이 확인할 것}}\n@aspect DutyAdded\n'
                    '2. 출장에서 얻은 자료의 공유에 관한 다음 각 목의 사항\n@aspect DutyAdded\n'
                    '가. {{req er_share Duty covered ir_share label "출장 자료의 목록 작성"|자료의 목록을 만들 것}}\n@aspect DutyAdded\n',
              terms='1. "{{def T_host|초청 기관}}"이란 회사의 임직원을 초청하여 출장비의 전부나 일부를 부담하는 기관을 말한다.\n@aspect TermChanged'),
)
REGULATION = '''+++
code = "R"
title = "출장 규정"
kind = "InternalRegulation"
owner = "U_gen"
version = "2026-02-01"
partial = true
+++
제4조(출장 결과의 확인)
@implements T.a8
① 총무팀장은 출장의 결과를 확인하는 절차를 정하여 운영하여야 한다.
'''
GUIDELINE = '''+++
code = "G"
title = "출장 관리 지침"
kind = "InternalGuideline"
owner = "U_gen"
version = "2026-03-01"
partial = true
+++
제2조(용어의 정의) 이 지침에서 쓰는 용어의 뜻은 다음과 같다.
1. "{{def T_sponsor adopts T_host|후원사}}"란 임직원을 초청하여 출장비를 내는 곳을 말한다.
제3조(출장의 승인)
@topic t_trip
① 임직원은 출장을 가기 전에 부서장의 승인을 받는다.
② 「협회 출장기준(예시)」 {{cite T.a5.p1 → basedOn}} 단서에 따라 당일 출장은 다녀온 뒤에 총무팀에 보고할 수 있다.
제4조(지원금의 신청)
@topic t_fund
① 협회의 지원을 받으려는 부서는 출장 예정일 {{req ir_apply LeadTime AtLeast 5 BusinessDay implements er_notice label "지원금의 신청 기한"|5영업일 전까지}} 총무팀에 신청한다.
② 총무팀은 신청을 받은 날부터 {{req ir_check Deadline AtMost 2 BusinessDay label "지원 신청의 내부 검토 기한"|2영업일 이내}}에 검토하여 협회에 낸다.
제5조(출장비의 지급) 출장비는 「협회 출장기준(예시)」 {{cite T.a7.i2 → basedOn}}에 따라 지급한다.
제6조(출장 결과의 보고)
@topic t_keep
① 임직원은 출장에서 돌아온 뒤 출장 보고서를 총무팀에 낸다.
② 총무팀은 출장 보고서를 문서함에 보관한다.
제7조(출장 결과의 확인)
@topic t_check
① {{req ir_result Duty implicit label "출장 결과의 확인"|총무팀은}} 임직원이 돌아온 날부터 {{req ir_days Deadline AtMost 3 BusinessDay label "출장 결과의 확인 기한"|3영업일 이내}}에 출장의 결과가 승인한 내용과 같은지 확인한다.
② {{req ir_share Duty implicit label "출장 자료의 공유"|총무팀은}} 출장에서 얻은 자료의 목록을 만들어 공유한다.
'''
MANUAL = '''+++
code = "M"
title = "총무 업무 매뉴얼"
kind = "InternalManual"
owner = "U_gen"
numbering = "decimal"
version = "2026-04-01"
partial = true
+++
3. [지원금 신청]
@topic t_fund
3.1 지원 신청서는 출장 예정일 {{req ir_form LeadTime AtLeast 5 BusinessDay implements ir_apply label "신청서의 제출 기한"|5영업일 전까지}} 총무팀에 낸다.
3.2 협회의 심사 결과는 신청한 날부터 {{req ir_copy Deadline Exactly 3 BusinessDay implements er_notice label "협회의 심사 기한"|3영업일 이내}}에 온다.
4. [출장 일정]
4.1 {{term T_sponsor|후원사}}가 정한 출장 일정은 출장 예정일 {{req ir_plan LeadTime AtLeast 7 BusinessDay implements ir_apply label "출장 일정의 확정 기한"|7영업일 전까지}} 확정한다.
'''


def corpus() -> M.Corpus:
    return M.Corpus(SPACE, [M.parse(t, f"trip{k}.txt") for k, t in enumerate((*STANDARD, REGULATION, GUIDELINE, MANUAL))])


def material() -> tuple[E.Answers, B.Book, list]:
    """(질의의 답, 조항의 글, 문서) — `di_impact.analyze` 와 `di_advice.write` 의 재료. 새 의무의 일부만 정해 둔 조항은 원고에 적는 표시가 없어 여기서 넣는다(실제로는 LLM 이 읽는다)."""
    c = corpus()
    b = I.book(c)
    b.partial["d:T_a7_i2v2"] = [("d:G_a6_p2", B.Proof("LLM", why="빠진 것: 영수증의 보관", share=1.0))]
    return I.Graph(c.facts("trip")).answers(E.NEEDS), b, X.xdocs_of(c)
