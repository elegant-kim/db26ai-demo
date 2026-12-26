"""문서 변경 영향도 분석 — 축소판 표본 묶음. **전부 지어낸 것이다.** 통합 테스트와, 문서 없이 그래프 층을 확인할 때 쓴다.

실제 규범의 이름과 조 번호를 쓰지 않는다 — 외부 문서도 「…(예시)」 다. 모양만 실제 개정에서 본 것을 따른다(설계 `docs/design/10` 9.1):
새 호가 끼어들어 번호가 밀린 것 · 수치 변경 · 정의 변경 · 약칭의 이름 변경 · 단서 삭제와 그 아래 호의 삭제 · 「할 수 있다」 가 「하여야 한다」 로 ·
대상에 따라 다른 시행일 · 문서 이름으로만 가리킨 용어 · 하이픈 번호(「제2-10조」)와 가지번호(「제20조의2」).
설계 2절의 답 열두 가지가 저마다 한 번 이상 나오게 짰고, 기대 결과는 `tests/test_di_graph.py` 가 지킨다.

층을 나눈 기준(설계 4.1): 글에 번호가 적혀 규칙이 뽑는 관계는 관계(규칙) 층, 적혀 있지 않아 읽어 내야 하는 것(이행 · 요건끼리의 이행 · 주제)은 관계(LLM) 층,
이름표와 값은 속성 층, 개정 이벤트와 개정으로 새로 생긴 단위 · 요건은 변경 층.
"""
from __future__ import annotations

import hashlib

from app.di_facts import Facts

APPROVAL = {"InternalRegulation": "BoardOfDirectors", "InternalGuideline": "ChiefExecutive",
            "InternalManual": "DepartmentHead", "InternalForm": "DepartmentHead"}


def build(space_key: str = "sample") -> Facts:
    f = Facts(space_key)

    # ── 범위 · 회사 · 조직 · 주제 ──
    for key, label in (("FinInvest", "금융투자업"), ("CIS", "집합투자업"), ("Dealing", "투자매매업"), ("Brokerage", "투자중개업"),
                       ("Discretionary", "투자일임업"), ("PublicFund", "공모펀드"), ("PrivateFund", "사모펀드")):
        f.node(f"sc_{key}", "Scope", label)
    for kid, par in (("CIS", "FinInvest"), ("Dealing", "FinInvest"), ("Brokerage", "FinInvest"), ("Discretionary", "FinInvest"),
                     ("PublicFund", "CIS"), ("PrivateFund", "CIS")):
        f.rel(f"sc_{kid}", "broaderScope", f"sc_{par}")
    for a, b in (("CIS", "Dealing"), ("CIS", "Brokerage"), ("CIS", "Discretionary"), ("Dealing", "Brokerage"), ("Dealing", "Discretionary"),
                 ("Brokerage", "Discretionary"), ("PublicFund", "PrivateFund")):
        f.rel(f"sc_{a}", "disjointScope", f"sc_{b}")
    f.node("Company", "Company", "예시자산운용")
    f.rel("Company", "holdsLicense", "sc_CIS")
    f.rel("Company", "holdsLicense", "sc_Discretionary")
    for key, label in (("U_comp", "준법감시팀"), ("U_mkt", "마케팅팀"), ("U_alt", "대체투자팀")):
        f.node(key, "OrgUnit", label)
    for key, label, unit in (("CCO", "준법감시인", "U_comp"), ("MKT_mgr", "마케팅팀장", "U_mkt")):
        f.node(key, "Role", label)
        f.rel(key, "memberOf", unit)
    f.node("t_sales", "Topic", "영업행위")
    f.node("t_ad", "Topic", "투자광고")
    f.rel("t_ad", "broaderTopic", "t_sales")
    f.approvals(APPROVAL)

    # ── 외부 문서(예시) ──
    f.doc("XD", "EnforcementDecree", "시행령(예시)")
    f.unit("XD_a10", "Article", "XD", None, "시행령(예시) 제10조")
    f.unit("XD_a10_p1", "Paragraph", "XD", "XD_a10", "시행령(예시) 제10조 제1항")
    f.doc("XR", "SupervisoryRegulation", "감독규정(예시)")
    f.unit("XR_a4-5", "Article", "XR", None, "감독규정(예시) 제4-5조")
    f.unit("XR_a4-5_p1", "Paragraph", "XR", "XR_a4-5", "감독규정(예시) 제4-5조 제1항")
    f.doc("XS", "SROStandard", "협회 표준기준(예시)", scope="sc_FinInvest")
    f.unit("XS_a2", "Article", "XS", None, "표준기준(예시) 제2조(정의)")
    f.unit("XS_a12", "Article", "XS", None, "표준기준(예시) 제12조(투자광고)")
    for k in (1, 2, 3):
        f.unit(f"XS_a12_p{k}", "Paragraph", "XS", "XS_a12", f"표준기준(예시) 제12조 제{k}항")
    f.unit("XS_a20", "Article", "XS", None, "표준기준(예시) 제20조(임직원의 금융투자상품 매매)")
    for k in (1, 2):
        f.unit(f"XS_a20_p{k}", "Paragraph", "XS", "XS_a20", f"표준기준(예시) 제20조 제{k}항")
    for k in (1, 2):
        f.unit(f"XS_a20_p2_i{k}", "Item", "XS", "XS_a20_p2", f"표준기준(예시) 제20조 제2항 제{k}호")
    f.unit("XS_a30", "Article", "XS", None, "표준기준(예시) 제30조(점검 사항)")
    for k in (1, 2, 3, 4):
        f.unit(f"XS_a30_i{k}", "Item", "XS", "XS_a30", f"표준기준(예시) 제30조 제{k}호")
    f.doc("XB", "SROStandard", "협회 업무규정(예시)")
    f.unit("XB_a2-1", "Article", "XB", None, "업무규정(예시) 제2-1조(정의)")
    f.unit("XB_a2-1_i3", "Item", "XB", "XB_a2-1", "업무규정(예시) 제2-1조 제3호")
    f.unit("XB_a2-8b2", "Article", "XB", None, "업무규정(예시) 제2-8조의2(투자광고의 점검)")
    f.unit("XB_a2-8b2_p1", "Paragraph", "XB", "XB_a2-8b2", "업무규정(예시) 제2-8조의2 제1항")
    f.unit("XB_a2-10", "Article", "XB", None, "업무규정(예시) 제2-10조(투자광고의 심사)")
    f.unit("XB_a2-10_p1", "Paragraph", "XB", "XB_a2-10", "업무규정(예시) 제2-10조 제1항")
    # 외부끼리 — 시행령 ← 감독규정 ← 표준기준, 표준기준 → 업무규정
    f.rel("XR_a4-5_p1", "delegatedBy", "XD_a10_p1")
    f.rel("XS_a20_p1", "basedOn", "XR_a4-5_p1")
    f.rel("XS_a12_p1", "cites", "XB_a2-10")               # 인용은 그 문장이 있는 항에 붙는다

    # ── 내부 문서(가상) ──
    f.doc("R01", "InternalRegulation", "내부통제기준", owner="U_comp")
    f.unit("R01_a31", "Article", "R01", None, "내부통제기준 제31조(투자광고)")
    for k in (1, 2):
        f.unit(f"R01_a31_p{k}", "Paragraph", "R01", "R01_a31", f"내부통제기준 제31조 제{k}항")
    f.unit("R01_a40", "Article", "R01", None, "내부통제기준 제40조(임직원의 금융투자상품 매매)")
    for k in (1, 2):
        f.unit(f"R01_a40_p{k}", "Paragraph", "R01", "R01_a40", f"내부통제기준 제40조 제{k}항")
    f.unit("R01_a40_p2_i1", "Item", "R01", "R01_a40_p2", "내부통제기준 제40조 제2항 제1호")       # 제2항이 기대는 정의를 물려받는다
    f.unit("R01_a52", "Article", "R01", None, "내부통제기준 제52조(준법감시 점검)")
    f.unit("R01_a52_i2", "Item", "R01", "R01_a52", "내부통제기준 제52조 제2호")
    f.unit("R01_a52_i2_s1", "SubItem", "R01", "R01_a52_i2", "내부통제기준 제52조 제2호 가목")      # 제2호의 인용을 물려받는다
    f.rel("R01_a31_p1", "basedOn", "XS_a12")              # 조 전체를 근거로 삼았다 — 새 항이 생겨도 영향
    f.rel("R01_a31_p2", "basedOn", "XS_a12_p2")           # 제2항만 — 형제 항이 바뀌어도 영향이 아니다
    f.rel("R01_a40_p1", "basedOn", "XS_a20_p1")
    f.rel("R01_a52_i2", "cites", "XS_a30_i4")
    f.rel("R01_a31", "responsibleRole", "CCO")

    f.doc("G02", "InternalGuideline", "임직원 금융투자상품 매매 지침", owner="U_comp")
    f.unit("G02_a4", "Article", "G02", None, "임직원 매매 지침 제4조(사전 승인)")
    f.unit("G02_a4_p1", "Paragraph", "G02", "G02_a4", "임직원 매매 지침 제4조 제1항")
    f.unit("G02_a5", "Article", "G02", None, "임직원 매매 지침 제5조(신고의 예외)")
    for k in (1, 2):                                       # 본문 아래의 각 호 — 본문이 기대는 것에 함께 기댄다(추론)
        f.unit(f"G02_a5_i{k}", "Item", "G02", "G02_a5", f"임직원 매매 지침 제5조 제{k}호")
    f.unit("G02_a5_i2_s1", "SubItem", "G02", "G02_a5_i2", "임직원 매매 지침 제5조 제2호 가목")     # 호가 물려받은 것을 목이 다시 물려받는다(두 단계)
    f.unit("G02_a6", "Article", "G02", None, "임직원 매매 지침 제6조(계약직 등에 대한 준용)")
    f.unit("G02_a8", "Article", "G02", None, "임직원 매매 지침 제8조(매매명세의 보고)")
    f.unit("G02_a8_p1", "Paragraph", "G02", "G02_a8", "임직원 매매 지침 제8조 제1항")
    f.rel("G02_a5", "basedOn", "XS_a20_p2_i1")            # 외부의 호 하나에 기댄다 — 그 호가 지워지면
    f.rel("G02_a6", "appliesMutatis", "G02_a4")

    f.doc("G03", "InternalGuideline", "투자광고 심의 지침", owner="U_comp")
    for a, title in ((5, "심의 대상"), (7, "심사 신청"), (9, "광고물 보존"), (11, "긴급 광고의 특례")):
        f.unit(f"G03_a{a}", "Article", "G03", None, f"투자광고 심의 지침 제{a}조({title})")
    f.unit("G03_a7_p1", "Paragraph", "G03", "G03_a7", "투자광고 심의 지침 제7조 제1항")
    f.unit("G03_a9_p1", "Paragraph", "G03", "G03_a9", "투자광고 심의 지침 제9조 제1항")
    f.rel("G03_a5", "delegatedBy", "R01_a31_p1")
    f.rel("G03_a9_p1", "basedOn", "XS_a12_p3")
    f.rel("G03_a11", "exceptionTo", "G03_a7")

    f.doc("G09", "InternalGuideline", "사모펀드 운용 지침", owner="U_alt", scope="sc_PrivateFund")
    f.unit("G09_a14", "Article", "G09", None, "사모펀드 운용 지침 제14조(투자자 제공 자료)")

    f.doc("M01", "InternalManual", "컴플라이언스 업무 매뉴얼", owner="U_comp")
    f.unit("M01_n20", "Article", "M01", None, "컴플라이언스 업무 매뉴얼 20.(매매 신고 접수)")
    f.unit("M01_n20-2", "Paragraph", "M01", "M01_n20", "컴플라이언스 업무 매뉴얼 20.2")
    f.unit("M01_n22", "Article", "M01", None, "컴플라이언스 업무 매뉴얼 22.(신고 예외 건의 처리)")
    f.rel("M01_n20", "basedOn", "XS_a30_i4")
    f.rel("M01_n22", "basedOn", "G02_a5_i2")               # 지침의 호 하나만 가리킨다 — 그 호는 본문의 근거를 물려받는다
    f.rel("M01_n20-2", "implements", "G02_a4_p1")          # 인용 문구 없이 지침의 절차를 풀었다 — LLM 층

    f.doc("M02", "InternalManual", "마케팅 업무 매뉴얼", owner="U_mkt", scope="sc_CIS")      # 문서의 범위는 넓다
    for a, title in ((12, "광고 일정 수립"), (15, "디지털 채널"), (18, "사모펀드 판매자료"), (20, "광고물 보관"), (25, "펀드 판매자료 공통 점검")):
        f.unit(f"M02_n{a}", "Article", "M02", None, f"마케팅 업무 매뉴얼 {a}.({title})")
    f.unit("M02_n12-1", "Paragraph", "M02", "M02_n12", "마케팅 업무 매뉴얼 12.1")
    f.unit("M02_n20-1", "Paragraph", "M02", "M02_n20", "마케팅 업무 매뉴얼 20.1")
    f.rel("M02_n12-1", "implements", "G03_a7_p1")          # LLM 층
    f.rel("M02_n15", "appliesMutatis", "M02_n12")
    f.rel("M02_n12", "responsibleRole", "MKT_mgr")
    f.rel("M02_n18", "appliesTo", "sc_PrivateFund")        # 조문이 좁혔다 — 문서의 넓은 범위가 아니라 이것을 따른다
    f.rel("M02_n25", "appliesTo", "sc_PublicFund")         # 「공모펀드와 사모펀드 모두」 — 둘 가운데 하나만 맞아도 범위 안이다
    f.rel("M02_n25", "appliesTo", "sc_PrivateFund")

    f.doc("F04", "InternalForm", "광고물 관리대장", owner="U_mkt")
    f.unit("F04_xf1", "Annex", "F04", None, "광고물 관리대장 서식 1")
    f.rel("F04_xf1", "formFor", "M02_n12-1")

    # ── 용어 ──
    f.term("T_equity", "지분증권등", "XS_a20_p1")
    f.term("T_restricted", "매매제한 대상 증권", "R01_a40_p1")      # 내부 규정이 외부 용어를 다른 이름으로 받았다
    f.rel("T_restricted", "adoptsTerm", "T_equity")
    f.rel("R01_a40_p1", "usesTerm", "T_equity")                      # 정의문이 외부 용어의 이름을 적는다
    for u in ("R01_a40_p2", "G02_a4_p1", "M01_n20-2"):
        f.rel(u, "usesTerm", "T_restricted")                         # 지침과 매뉴얼에는 내부 이름만 나온다
    f.term("T_ad", "투자광고", "XB_a2-1_i3")
    f.rel("XS_a12_p1", "usesTerm", "T_ad")                           # 「업무규정에서 정한 투자광고」 — 조 번호 없이 문서 이름으로만 가리켰다
    for u in ("G03_a5", "M02_n15"):
        f.rel(u, "usesTerm", "T_ad")
    f.term("T_digital", "디지털 채널", "G03_a5")                    # 지침이 온라인으로 싣는 자리를 부르는 이름 — 외부에 같은 뜻의 용어가 생기면 맞춘다(변경 층)
    f.rel("M02_n15", "usesTerm", "T_digital")                        # 매뉴얼에는 내부 이름만 나온다

    # ── 요건 ──
    f.req("er_review", "XB_a2-10_p1", "Deadline", "AtMost", "BusinessDay", 3, "협회 심사결과 통보 기한")
    f.req("ir_review", "G03_a7_p1", "LeadTime", "AtLeast", "BusinessDay", 3, "게시 예정일 전 심사 신청 기한")
    f.rel("ir_review", "implementsRequirement", "er_review")         # 지침은 협회 규정을 인용하지 않는다 — LLM 층
    f.req("ir_sched", "M02_n12-1", "LeadTime", "AtLeast", "BusinessDay", 5, "광고 일정표의 심의 기간")      # 지침(3)과 값이 다르다 — 내부 불일치
    f.rel("ir_sched", "implementsRequirement", "ir_review")
    f.req("ir_copy", "G03_a7_p1", "Deadline", "Exactly", "BusinessDay", 3, "협회 심사결과 통보 기한(옮겨 적음)")
    f.rel("ir_copy", "implementsRequirement", "er_review")           # 같은 외부 요건을 받지만 종류가 다르다(기한 · 신청 기간) — 서로 견주지 않는다
    f.req("er_keep", "XS_a12_p3", "Retention", "AtLeast", "Year", 5, "광고물 보존 기간")
    f.req("ir_keep", "G03_a9_p1", "Retention", "AtLeast", "Year", 10, "광고물 보존 기간(지침)")
    f.rel("ir_keep", "implementsRequirement", "er_keep", layer="REL")    # 그 항을 인용했고 종류와 단위가 같다 — 규칙이 잇는다
    f.req("ir_keep2", "M02_n20-1", "Retention", "AtLeast", "Year", 3, "광고물 보관 기간(매뉴얼)")
    f.rel("ir_keep2", "implementsRequirement", "ir_keep")
    f.req("ir_def", "R01_a31_p2", "Retention", "AtLeast", "Year", None, "광고 관련 기록의 보존(값을 외부에 맡김)")
    f.rel("ir_def", "defersTo", "er_keep")
    f.req("er_keep_e", "XS_a12_p3", "Retention", "AtLeast", "Year", 5, "전자적 방식으로 보존하는 기록의 보존 기간")
    f.req("ir_keep_e", "G03_a9_p1", "Retention", "AtLeast", "Year", 5, "전자 기록의 보존 기간(지침)")
    f.rel("ir_keep_e", "implementsRequirement", "er_keep_e")         # 같은 두 조문 사이의 둘째 길 — 이쪽은 LLM 층
    f.req("er_report", "XS_a20_p2", "Deadline", "AtMost", "Day", 10, "분기 매매명세의 보고 기한")
    f.req("ir_report", "G02_a8_p1", "Deadline", "AtMost", "BusinessDay", 5, "분기 매매명세의 보고 기한(지침)")
    f.rel("ir_report", "implementsRequirement", "er_report")         # 단위가 다르다(일 · 영업일)
    f.req("ir_online", "G03_a5", "Duty", label="디지털 채널에 싣는 광고의 운영자 확인")

    # ── 주제(LLM 층) ──
    for u in ("XS_a12", "XB_a2-8b2", "R01_a31", "G03_a5", "M02_n12", "G09_a14"):
        f.rel(u, "hasTopic", "t_ad")

    changes(f)
    return f


def fingerprint() -> str:
    """어휘 · 질의 · 추론 설정 · 이 표본을 합친 지문(12자).

    통합 테스트(`tests/test_di_graph.py`)는 운영과 같은 DB 에 그래프와 추론을 만들고 4분쯤 걸려 평소의 전체 테스트에서 빠져 있다. 대신 단위 테스트가
    「DB 에서 확인한 판」 의 지문을 들고 있다 — 넷 가운데 하나라도 바뀌면 지문이 달라져 단위 테스트가 떨어지고, 그때 통합 테스트를 다시 돌린 뒤 그 값을 고친다.
    """
    # 그래프 모듈은 DB 드라이버까지 딸려 온다 — 표본만 쓸 때는 들이지 않으려고 여기서 들인다
    from app import di_graph as G
    from app import di_onto as O
    from app import di_queries as Q
    h = hashlib.sha256()
    for part in (O.tbox_version(), G.RULEBASE, G.INFER_OPTIONS, G.MATCH_OPTIONS):
        h.update(part.encode())
    for q in Q.QUERIES.values():
        h.update(f"{q.key}|{q.sparql}|{q.layers}|{q.path}".encode())       # path = 어느 깊이를 주어 묻는가 — 바꾸면 DB 에서 다시 본다
    for layer, triples in build(G.TEST_SPACE.key).layers().items():
        for t in triples:
            h.update(f"{layer}|{'|'.join(t)}".encode())
    return h.hexdigest()[:12]


def changes(f: Facts) -> None:
    """변경 층 — 개정 이벤트와, 개정으로 새로 생긴 단위 · 요건. 이 층은 추론 밖이라 통째로 바꿔도 추론을 다시 하지 않는다."""
    f.revision("rev_xs_1", "XS", "2026-07-01", "표준기준(예시) 1차 개정")
    f.revision("rev_xs_2", "XS", "2027-01-04", "표준기준(예시) 2차 개정")
    f.revision("rev_xb_1", "XB", "2027-01-04", "업무규정(예시) 개정")
    # 새로 생긴 단위
    f.unit("XS_a12_p4", "Paragraph", "XS", "XS_a12", "표준기준(예시) 제12조 제4항(신설)", layer="CHG")
    f.rel("XS_a12_p4", "basedOn", "XS_a12_p2", layer="CHG")         # 새 항이 제2항을 근거로 삼았다 — 제2항에만 기대던 내부 조문(형제)을 찾는 재료
    f.rel("XS_a12_p4", "appliesTo", "sc_PublicFund", layer="CHG")
    f.rel("XS_a12_p4", "usesTerm", "T_online", layer="CHG")
    f.unit("XS_a30_i4v2", "Item", "XS", "XS_a30", "표준기준(예시) 제30조 제4호(신설)", layer="CHG")     # 옛 제4호의 자리에 들어왔다
    f.rel("XS_a30_i4v2", "cites", "XS_a20_p2", layer="CHG")         # 새 호가 제20조제2항의 보고를 가리킨다 — 그 항과 아래 호에 기대던 것을 찾는 재료
    f.unit("XS_a2_i7", "Item", "XS", "XS_a2", "표준기준(예시) 제2조 제7호(신설 정의)", layer="CHG")
    f.term("T_online", "온라인 매체", "XS_a2_i7", layer="CHG")
    f.rel("T_digital", "adoptsTerm", "T_online", layer="CHG")       # 새 용어는 지침이 다른 이름으로 불러 온 것과 같다(변경을 만들 때 맞춰 본 결과)
    f.unit("XS_a20b2", "Article", "XS", None, "표준기준(예시) 제20조의2(신설)", layer="CHG")
    f.rel("XS_a20b2", "appliesTo", "sc_Brokerage", layer="CHG")
    f.unit("XB_a2-8b2_p2", "Paragraph", "XB", "XB_a2-8b2", "업무규정(예시) 제2-8조의2 제2항(신설)", layer="CHG")
    # 새로 생긴 요건과, 그것을 이미 받고 있는 내부 요건(변경을 만들 때 맞춰 본 결과)
    f.req("er_online", "XS_a12_p4", "Duty", label="온라인 채널 운영자의 확인", layer="CHG")
    f.rel("ir_online", "implementsRequirement", "er_online", layer="CHG")
    f.req("er_check", "XB_a2-8b2_p2", "Frequency", "AtLeast", "PerYear", 1, "온라인 투자광고 점검 주기", layer="CHG")
    # 변경
    f.change("c1", "XS_a12_p4", "Added", "rev_xs_2", ("DutyAdded",), requirement="er_online", refers=("XS_a12_p2",))
    f.change("c2", "XS_a30_i4", "Renumbered", "rev_xs_2", old_label="제30조제4호", new_label="제30조제5호")
    f.change("c3", "XS_a30_i4v2", "Added", "rev_xs_2", ("DutyAdded",), refers=("XS_a20_p2",))
    f.change("c4", "XS_a2_i7", "Added", "rev_xs_2", ("TermAdded",), term="T_online")
    f.change("c5", "XB_a2-10_p1", "Amended", "rev_xb_1", ("ValueChanged",), requirement="er_review", old_value=3, new_value=7)
    f.change("c6", "XB_a2-8b2_p2", "Added", "rev_xb_1", ("DutyAdded",), requirement="er_check", new_value=1,
             effective="2027-07-01", effective_for="sc_PrivateFund")
    f.change("c7", "XS_a20_p1", "Amended", "rev_xs_1", ("TermChanged",), term="T_equity")
    f.change("c8", "XS_a20b2", "Added", "rev_xs_1", ("DutyAdded",))
    f.change("c9", "XB_a2-1_i3", "Amended", "rev_xb_1", ("TermChanged", "TermRenamed"), term="T_ad", old_label="투자광고", new_label="투자광고등")
    f.change("c10", "XS_a12_p2", "Amended", "rev_xs_2", ("DutyStrengthened",))
    f.change("c11", "XS_a20_p2", "Amended", "rev_xs_2", ("ExceptionRemoved",))
    f.change("c12", "XS_a20_p2_i1", "Repealed", "rev_xs_2")
    f.change("c13", "XS_a12_p1", "Amended", "rev_xs_2", ("WordingOnly",))
    f.change("c14", "XS_a12_p3", "Amended", "rev_xs_2", ("ValueChanged",), requirement="er_keep", old_value=5, new_value=7)

