"""문서 변경 영향도 분석 — 규칙으로 뽑기(`app/di_pdftext` · `di_split` · `di_cite` · `di_terms` · `di_reqs` · `di_extract`)의 단위 테스트. DB 없이 돈다.

지키는 것: ① 표본 원고(`sql/seed/doc_impact_sample/`)의 글에서 뽑은 것이 그 원고의 정답과 같은 만큼 — 숫자를 박아 둔다(규칙을 고쳐 줄면 떨어진다)
② 조문 나누기: 원고 도구와 같은 나무, 넘어온 줄 · 날짜 꼬리 · 목차 · 가운데 줄 ③ 인용의 모양들(연달아 · 범위 · 나열 · 같은 조 · 약칭의 자리 · 묶음 밖 · 없는 번호)과
관계의 종류 ④ 용어(정의 · 약칭 · 통하는 자리 · 따르는 용어 · 쓰는 자리) ⑤ 요건의 숫자와 규칙이 잇는 이행.
여기 문서와 조문은 모두 지어낸 것이다. PDF 에서 읽는 길은 `scripts/di_extract_check.py --pdf` 로 본다(PDF 를 찍으려면 Chrome 이 있어야 한다).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from app import di_cite as C
from app import di_extract as X
from app import di_reqs as R
from app import di_split as S
from app import di_terms as T
from app.di_pdftext import Line, _aligned, clean, from_text

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"

STD = """가나 표준규정(예시)

제1장 총칙

제1조(목적) 이 규정은 회사가 지켜야 할 기준을 정한다.
제2조(정의) 이 규정에서 사용하는 용어의 뜻은 다음과 같다.
1. "광고물"이란 회사가 상품을 알리려고 만든 자료를 말한다.
2. "매체 운영자"란 광고물을 싣는 매체를 운영하는 자를 말한다.

제2장 광고

제10조(심사) ① 회사는 광고물을 내기 전에 심사를 받아야 한다.
② 심사는 신청한 날부터 7영업일 이내에 마쳐야 한다.
③ 회사는 광고물을 5년 이상 보존하여야 하며, 심사 기록은 3년 이상 보존하여야 한다.
제11조(점검) ① 회사는 게시한 광고물을 연 1회 이상 점검하여야 한다.
② 제1항에 따른 점검의 결과는 다음 달 10일까지 보고하여야 한다.
제12조(예외) 제10조제1항에도 불구하고 다음 각 호의 광고물은 심사를 받지 아니할 수 있다.
1. 상품의 이름만 적은 것
2. 제11조제1항 및 제2항을 준용하는 것
"""

RULE = """내부통제규정

제1조(목적) 이 규정은 「가나 표준규정(예시)」(이하 "표준규정"이라 한다) 제1조에 따라 회사의 내부통제에 필요한 사항을 정한다.
제5조(광고) ① 회사가 내는 광고물은 준법감시인의 확인을 받는다.
② 광고물(이하 "심사 대상물"이라 한다)의 세부 절차는 준법감시인이 정한다.
"""

GUIDE = """광고 심의 지침

제1조(목적) 이 지침은 「내부통제규정」 제5조제2항에서 위임한 사항을 정한다.
제2조(정의) 이 지침에서 사용하는 용어의 뜻은 다음과 같다.
1. "광고물"이란 표준규정 제2조제1호에서 정한 것을 말한다.
2. "외부 채널"이란 회사가 운영하지 아니하는 매체를 말한다.
제3조(신청) ① 담당 부서는 광고물을 게시하려면 게시 예정일의 10영업일 전까지 심의를 신청한다.
② 준법감시인은 표준규정 제10조제2항에 따라 신청을 받은 날부터 5영업일 이내에 심의를 마친다.
③ 제2항의 심의 결과는 「광고 관리 서식」 서식 1에 적는다.
제4조(보존) 광고물은 표준규정 제10조제3항에 따라 5년간 보존하고, 심의 기록은 2년간 보존한다.
제5조(외부 채널) ① 외부 채널에 싣는 광고물은 제3조제1항부터 제3항까지의 절차를 거친다.
② 「다라 법」 제7조에 따른 신고를 한 경우에는 전항의 절차를 줄일 수 있다.
③ 「온라인 광고물 안내서」에 실린 예시는 참고로만 쓴다.
"""

MANUAL = """광고 업무 매뉴얼

3. 심의 신청
담당자는 「광고 심의 지침」 제3조제1항의 기한에 맞추어 심의를 신청한다.
3.1 심의 결과는 신청한 날부터 8영업일 이내에 받는다.
3.2 외부 채널에 싣는 광고물은 분기마다 다시 확인한다.

4. 보관
광고물은 「3. 심의 신청」의 절차가 끝난 뒤 보관한다.
"""

FORM = """광고 관리 서식

[서식 1] 심의 신청서
이 서식은 「광고 심의 지침」 제3조제1항에 따른 신청에 쓴다.
1. 게시 예정일: 신청일부터 10영업일 뒤의 날짜를 적는다.
"""


def xdoc(text: str, code: str, kind: str, version: str = "2026-01-01", short: str = "") -> S.XDoc:
    lines = from_text(text)
    return S.split(lines, code=code, title=text.splitlines()[0], short=short, kind=kind, version=version, pages=0)


@pytest.fixture(scope="module")
def space():
    docs = [xdoc(STD, "XA", "SROStandard", short="표준규정"), xdoc(RULE, "R1", "InternalRegulation"), xdoc(GUIDE, "G1", "InternalGuideline"),
            xdoc(MANUAL, "M1", "InternalManual"), xdoc(FORM, "F1", "InternalForm")]
    got, lib = X.extract_space(docs, roles={"R_cco": "준법감시인"}, scopes={"sc_ext": ["외부 매체", "외부 채널"]})
    return {code: ex for (code, _), ex in got.items()}, lib


def links(ex, src=None):
    return {(c.src, c.doc, c.dst, c.rel, c.status) for c in ex.cites if src is None or c.src == src}


# ── ① 표본 원고 ──────────────────────────────────────────────────────────────
class TestSampleCorpus:
    @pytest.fixture(scope="class")
    @classmethod
    def result(cls):
        return X.check_corpus(SAMPLE)

    def test_units_are_the_manuscripts(self, result):
        t = result[0]["units"]
        assert (t.truth, t.found, t.same, t.got, t.right) == (103, 103, 103, 103, 103)

    def test_every_citation_is_found(self, result):
        t = result[0]["links"]
        assert (t.truth, t.found) == (22, 22) and t.missed == []
        assert (t.got, t.right) == (13, 13), t.extra            # 내부 문서에서 더 뽑힌 것이 없다
        assert t.same >= 18                                      # 관계의 종류까지 — 같은 문서 안의 「에 따른」 은 뜻이라 규칙이 다 가르지 못한다

    def test_terms(self, result):
        tl = result[0]
        assert (tl["defs"].truth, tl["defs"].found, tl["defs"].same) == (8, 8, 8)
        assert (tl["adopts"].truth, tl["adopts"].found, tl["adopts"].got) == (1, 1, 1)
        assert (tl["uses"].truth, tl["uses"].found) == (11, 9)
        assert tl["uses"].got == tl["uses"].right                # 더 뽑힌 것이 없다
        # 못 찾는 둘은 그 문서를 한 번도 가리키지 않고 받아 쓴 용어다 — 글로는 알 수 없다
        assert {(tag.split("@")[0], k[1]) for tag, k in tl["uses"].missed} == {("G03", ("XB", "투자광고")), ("M02", ("XB", "투자광고"))}

    def test_requirements(self, result):
        tl = result[0]
        assert (tl["reqs"].truth, tl["reqs"].found, tl["reqs"].same) == (16, 16, 16)
        assert tl["reqs"].got == tl["reqs"].right == 6
        assert (tl["req_links"].truth, tl["req_links"].found) == (1, 1)
        assert tl["req_links"].got == tl["req_links"].right == 2  # 하나는 정답이 뜻으로 이은 것을 규칙도 찾았다

    def test_roles_and_scopes(self, result):
        t = result[0]["mentions"]
        assert (t.truth, t.found) == (7, 7)

    def test_report_has_a_row_for_each(self, result):
        text = X.report(result[0])
        assert all(label in text for label in X.LABELS.values())


# ── ② 조문 나누기 ────────────────────────────────────────────────────────────
class TestSplit:
    def test_tree(self):
        d = xdoc(STD, "XA", "SROStandard")
        assert d.numbering == "article"
        assert [u.addr for u in d.units][:6] == ["a1", "a2", "a2_i1", "a2_i2", "a10", "a10_p1"]
        u = d.by_addr["a10_p2"]
        assert (u.kind, u.parent.addr, u.chapter, u.top.title) == ("Paragraph", "a10", "제2장 광고", "심사")
        assert u.text.startswith("심사는 신청한 날부터")
        assert d.by_addr["a12_i2"].parent.addr == "a12"

    def test_decimal_manual_and_form(self):
        m = xdoc(MANUAL, "M1", "InternalManual")
        assert m.numbering == "decimal"
        assert [u.addr for u in m.units] == ["n3", "n3-1", "n3-2", "n4"]
        assert m.by_addr["n3"].title == "심의 신청" and m.by_addr["n3"].text.startswith("담당자는")
        f = xdoc(FORM, "F1", "InternalForm")
        assert [(u.addr, u.kind) for u in f.units] == [("xf1", "Annex"), ("xf1_i1", "Item")]

    def test_wrapped_line_joins_and_is_not_a_heading(self):
        lines = [Line("제1조(목적) 이 규정은 회사가 지켜야 할 기준과 그 밖에 필요한 사항을 「가나 법」(이하 \"법\"이라 한다)", wrapped=False),
                 Line("제3조에 따라 정한다.", wrapped=True),                       # 넘어온 줄 — 「제3조」 로 시작해도 조의 머리가 아니다
                 Line("제2조(적용) 이 규정은 회사에 적용한다. <개정 2021.", wrapped=False),
                 Line("3. 25.>", wrapped=True)]                                    # 날짜의 꼬리 — 제3호가 아니다
        d = S.split(lines, code="XA", title="가나 표준규정(예시)", short="", kind="SROStandard", version="2026-01-01", pages=1)
        assert [u.addr for u in d.units] == ["a1", "a2"]
        assert d.by_addr["a1"].text.endswith("(이하 \"법\"이라 한다) 제3조에 따라 정한다.")
        assert d.by_addr["a2"].text.endswith("<개정 2021. 3. 25.>")

    def test_bullets(self):
        text = "평가 안내서(예시)\n1. 평가\n1.1 다음의 경우에는 평가하지 아니할 수 있다.\nㆍ 만기가 정해진 경우\nㆍ투자자가 모두 동의한 경우\n- 비용이 큰 경우\n1.2 평가는 해마다 한다.\n"
        d = xdoc(text, "XG", "SROGuideline")
        assert [(u.addr, u.marker, u.text) for u in d.units if "_u" in u.addr] == [
            ("n1-1_u1", "ㆍ", "만기가 정해진 경우"), ("n1-1_u2", "ㆍ", "투자자가 모두 동의한 경우"), ("n1-1_u3", "-", "비용이 큰 경우")]
        lines = [Line("1. 평가", wrapped=False), Line("1.1 이자", wrapped=False), Line("ㆍ 배당은 뺀다.", wrapped=True)]        # 넘어온 줄의 가운뎃점은 글머리가 아니다
        d = S.split(lines, code="XG", kind="SROGuideline", version="1", numbering="decimal")
        assert [u.addr for u in d.units] == ["n1", "n1-1"] and d.units[-1].text.replace(" ", "") == "이자ㆍ배당은뺀다."

    def test_table_of_contents_is_dropped(self):
        text = "가나 표준규정(예시)\n제1조(목적)\n제2조(정의)\n제1조(목적) 이 규정은 기준을 정한다.\n제2조(정의) 용어의 뜻은 법에 따른다.\n"
        d = xdoc(text, "XA", "SROStandard")
        assert [u.addr for u in d.units] == ["a1", "a2"]
        assert d.by_addr["a1"].text == "이 규정은 기준을 정한다."

    def test_deleted_slot_is_kept_out_of_units(self):
        text = "가나 표준규정(예시)\n제1조(목적) 이 규정은 기준을 정한다.\n제2조 삭제\n제3조(적용) 회사에 적용한다.\n"
        d = xdoc(text, "XA", "SROStandard")
        assert [u.addr for u in d.units] == ["a1", "a3"]
        assert d.by_addr["a2"].tomb

    def test_paragraph_deleted_with_everything_below(self):
        text = "가나 표준규정(예시)\n제1조(목적) ① 이 규정은 기준을 정한다.\n② 삭제 <2026. 1. 1.>\n1. 삭제 <2026. 1. 1.>\n2. 삭제 <2026. 1. 1.>\n③ 삭제\n1. 남은 호\n"
        d = xdoc(text, "XA", "SROStandard")
        assert [u.addr for u in d.all_units if u.tomb] == ["a1_p2", "a1_p2_i1", "a1_p2_i2"]           # 호까지 모두 지워진 항만 — 남은 호가 있으면 항도 산 것이다
        assert [u.addr for u in d.units] == ["a1", "a1_p1", "a1_p3", "a1_p3_i1"]

    def test_clean_strips_control_characters(self):
        assert clean("제1조\x08(목적)\u200b  이   규정") == "제1조(목적) 이 규정"


# ── ③ 인용 ───────────────────────────────────────────────────────────────────
    def test_an_indent_is_not_a_centred_line(self):
        """단이 셋 넘는 문서에서 우연히 쪽의 가운데에 걸린 본문 줄 — 같은 자리에서 시작하는 다른 줄이 가운데에 걸리지 않으면 들여쓰기다."""
        rows = [{"x0": 77.2, "x1": 518.0}, {"x0": 77.2, "x1": 430.0}, {"x0": 77.4, "x1": 500.0}, {"x0": 250.0, "x1": 345.2}, {"x0": 250.0, "x1": 345.2}]
        assert _aligned([rows], [595.2]) == {77}


class TestCites:
    def test_chain_range_and_list(self, space):
        got, _ = space
        assert links(got["G1"], "a5_p1") == {("a5_p1", "G1", f"a3_p{n}", "cites", "ok") for n in (1, 2, 3)}       # 제3조제1항부터 제3항까지
        assert links(got["XA"], "a12_i2") == {("a12_i2", "XA", "a11_p1", "appliesMutatis", "ok"),
                                               ("a12_i2", "XA", "a11_p2", "appliesMutatis", "ok")}                   # 제11조제1항 및 제2항
        (c,) = [c for c in got["XA"].cites if c.src == "a11_p2"]
        assert (c.dst, c.cited_as) == ("a11_p1", "제1항") and STD.count("제1항에 따른 점검") == 1
        assert got["XA"].doc.by_addr["a11_p2"].text[c.start:c.end] == "제1항"

    def test_relations(self, space):
        got, _ = space
        assert ("a12", "XA", "a10_p1", "exceptionTo", "ok") in links(got["XA"])           # 에도 불구하고
        assert ("a1", "R1", "a5_p2", "delegatedBy", "ok") in links(got["G1"])            # 에서 위임한
        assert ("a1", "XA", "a1", "basedOn", "ok") in links(got["R1"])                   # 내부 문서가 윗문서의 조문을 「에 따라」
        assert ("a3_p2", "XA", "a10_p2", "basedOn", "ok") in links(got["G1"])
        assert ("xf1", "G1", "a3_p1", "formFor", "ok") in links(got["F1"])               # 이 서식은 …에 따른
        assert ("n3", "G1", "a3_p1", "basedOn", "ok") in links(got["M1"])                # 매뉴얼이 지침의 조문을 — 윗문서
        assert ("a3_p3", "F1", "xf1", "cites", "ok") in links(got["G1"])                 # 지침이 서식을 — 아랫문서는 근거가 아니다
        assert ("a3_p3", "G1", "a3_p2", "cites", "ok") in links(got["G1"])               # 같은 문서 안의 「제2항의」

    def test_short_name_of_a_space_document(self, space):
        """지침은 「표준규정」 이라고만 적는다 — 묶음에 올린 문서의 줄인 이름이라 약칭을 스스로 정하지 않아도 알아본다."""
        got, lib = space
        row = [c for c in got["G1"].cites if c.src == "a3_p2" and c.dst == "a10_p2"]
        assert row and row[0].doc == "XA"
        assert lib.find("가나 표준규정(예시)") == lib.find("표준규정") == "XA"

    @pytest.mark.parametrize("word", ["가이드라인", "모범규준", "기준"])
    def test_the_same_document_by_its_kind(self, word):
        """「같은 가이드라인 제3조」 — 앞에 가리킨 문서의 조다. 문서의 종류마다 부르는 말이 다르다."""
        out = xdoc(f"가나 위탁 {word}(예시)\n제3조(적용범위) 큰 회사에 적용한다.\n", "XA", "SROGuideline")
        own = xdoc(f"위탁 규정\n제3조(적용 범위) 협회의 「가나 위탁 {word}(예시)」은 회사가 같은 {word} 제3조에서 정한 규모에 이르지 아니하므로 적용하지 아니한다.\n", "R1", "InternalRegulation")
        got = X.extract_space([out, own])[0][("R1", own.version)]
        assert ("XA", "a3") in {(c.doc, c.dst) for c in got.cites} and not [c for c in got.cites if c.status != "ok"]

    def test_alias_declared_in_another_document_does_not_leak(self):
        """「법」 은 앞 문서가 정한 약칭이다 — 뒤 문서의 「법 제2조」 를 그 법으로도, 제 문서의 제2조로도 풀지 않는다(묶음 밖 문서로 남긴다)."""
        act = xdoc("가나 법\n제1조(목적) 목적.\n제2조(정의) 뜻.\n", "A1", "Act")
        a = xdoc("가나 표준규정(예시)\n제1조(목적) 「가나 법」(이하 \"법\"이라 한다) 제1조에 따라 정한다.\n", "XA", "SROStandard")
        b = xdoc("내부통제규정\n제1조(목적) 목적.\n제2조(보고) 보고한다.\n제3조(신고) 회사는 법 제2조에 따라 신고한다.\n", "R1", "InternalRegulation")
        got, _ = X.extract_space([act, a, b])
        (c,) = got[("R1", "2026-01-01")].cites
        assert (c.doc, c.dst, c.status, c.doc_name) == (None, None, "outside", "법")

    def test_same_article_of_another_document(self):
        """「영 제3조제1항 …이란 같은 조 같은 항 제2호의 정보 … 같은 조 제2항」 — 앞에 가리킨 문서의 조다. 제 문서의 조로 적으면 그래프가 깨진다."""
        a = xdoc("가나 표준규정(예시)\n제1조(목적) 목적.\n제3조(정보) ① 다음 각 호의 정보를 말한다.\n1. 이름\n2. 번호\n② 회사는 알린다.\n", "XA", "SROStandard")
        b = xdoc("다라 세부규정(예시)\n제1조(정보) \"정하는 정보\"란 「가나 표준규정(예시)」 제3조제1항에서 정한 것 가운데 같은 조 같은 항 제2호의 정보로서 같은 조 제2항에 따라 알린 것을 말한다.\n", "XB", "SRORule")
        got, _ = X.extract_space([a, b])
        assert [(c.doc, c.dst, c.status) for c in got[("XB", "2026-01-01")].cites] == [("XA", "a3_p1", "ok"), ("XA", "a3_p1_i2", "ok"), ("XA", "a3_p2", "ok")]

    def test_outside_and_document_only(self, space):
        got, _ = space
        c = next(c for c in got["G1"].cites if c.src == "a5_p2" and c.status == "outside")
        assert (c.doc, c.doc_name, c.dst) == (None, "다라 법", None) and c.cited_as.endswith("제7조")
        assert [o.name for o in C.outside_docs(got["G1"].cites)] == ["다라 법", "온라인 광고물 안내서"]
        prev = next(c for c in got["G1"].cites if c.src == "a5_p2" and c.status == "ok")
        assert (prev.dst, prev.cited_as) == ("a5_p1", "전항")

    def test_quoted_manual_section(self, space):
        got, _ = space
        assert ("n4", "M1", "n3", "cites", "ok") in links(got["M1"])                    # 「3. 심의 신청」

    def test_direction_between_company_documents(self):
        """목적 조항이 윗문서를 받으면 위임, 아랫문서를 가리키면 인용, 같은 단계의 문서에 「따른다」 고만 적으면 인용이다."""
        rule = xdoc("내부통제규정\n제1조(목적) 기준을 정한다.\n제5조(광고) ① 심의의 절차는 「광고 심의 지침」 제3조에서 정한다.\n② 회사의 정보는 「정보 관리 규정」 제2조에 따른다.\n"
                    "③ 광고에 쓸 정보는 「정보 관리 규정」 제2조에 따라 분류한 뒤에 쓴다.\n", "R1", "InternalRegulation")
        info = xdoc("정보 관리 규정\n제1조(목적) 기준을 정한다.\n제2조(분류) 정보를 나눈다.\n", "R2", "InternalRegulation")
        guide = xdoc("광고 심의 지침\n제1조(목적) 이 지침은 「내부통제규정」 제5조에 따라 광고 심의에 필요한 사항을 정함을 목적으로 한다.\n"
                     "제3조(신청) 담당 부서는 「내부통제규정」 제5조에 따라 신청한다.\n", "G1", "InternalGuideline")
        got, _ = X.extract_space([rule, info, guide])
        rel = {(c.doc, c.src, c.dst): c.rel for d in ("R1", "G1") for c in got[(d, "2026-01-01")].cites}
        assert rel == {("G1", "a5_p1", "a3"): "cites", ("R2", "a5_p2", "a2"): "cites", ("R2", "a5_p3", "a2"): "basedOn",
                       ("R1", "a1", "a5"): "delegatedBy", ("R1", "a3", "a5"): "basedOn"}

    def test_manual_section_by_its_number(self):
        """「○○ 매뉴얼」 3. 항목에 따라 — 문서 이름 바로 뒤에 적은 번호만. 목록의 번호나 날짜는 아니다."""
        manual = xdoc("광고 업무 매뉴얼\n\n3. 심의 신청\n담당자가 신청한다.\n3.1 사흘 안에 한다.\n\n4. 보관\n이 매뉴얼 3. 항목의 절차가 끝나면 보관한다.\n", "M1", "InternalManual")
        guide = xdoc("광고 심의 지침\n제1조(목적) 심의에 필요한 사항을 정한다.\n제3조(신청) ① 신청의 순서는 「광고 업무 매뉴얼」 3. 항목에 따른다.\n② 시행일은 2026. 3. 에 알린다.\n",
                     "G1", "InternalGuideline")
        got, _ = X.extract_space([manual, guide])
        assert links(got[("G1", "2026-01-01")]) == {("a3_p1", "M1", "n3", "cites", "ok")}
        assert links(got[("M1", "2026-01-01")]) == {("n4", "M1", "n3", "cites", "ok")}

    def test_decree_named_by_one_letter_in_a_supervisory_rule(self):
        """감독규정의 발췌본은 약칭을 정한 조가 빠져 있다 — 「영 제80조」 는 묶음에 하나뿐인 시행령이다. 「영업」 · 「영향」 은 아니고, 내규에서는 읽지 않는다."""
        decree = xdoc("가나법 시행령\n제80조(한도) ① 한도를 정한다.\n", "DE", "EnforcementDecree")
        body = "제4조(한도) 영 제80조제1항에서 정한 한도를 말하며, 영업의 영향은 제외한다.\n"
        got, _ = X.extract_space([decree, xdoc("가나업규정\n" + body, "SR", "SupervisoryRegulation"), xdoc("위험관리규정\n" + body, "R1", "InternalRegulation")])
        assert links(got[("SR", "2026-01-01")]) == {("a4", "DE", "a80_p1", "cites", "ok")}
        assert all(c.doc != "DE" for c in got[("R1", "2026-01-01")].cites)

    def test_missing_number_is_reported_not_dropped(self):
        a = xdoc("가나 표준규정(예시)\n제1조(목적) 기준을 정한다.\n", "XA", "SROStandard")
        b = xdoc("내부통제규정\n제1조(목적) 이 규정은 「가나 표준규정(예시)」 제99조에 따라 정한다.\n", "R1", "InternalRegulation")
        got, _ = X.extract_space([a, b])
        (c,) = got[("R1", "2026-01-01")].cites
        assert (c.doc, c.dst, c.status) == ("XA", None, "missing")

    def test_alias_scope_narrow_wins(self):
        """「이하 이 조에서 "법"」 은 그 조 안에서만 — 문서 전체의 「법」 을 덮지 않는다."""
        act1 = xdoc("가나 법\n제1조(목적) 목적을 정한다.\n제2조(정의) 뜻을 정한다.\n", "A1", "Act")
        act2 = xdoc("다라 법\n제1조(목적) 목적을 정한다.\n제2조(정의) 뜻을 정한다.\n", "A2", "Act")
        std = xdoc("가나 표준규정(예시)\n"
                   "제1조(목적) 이 규정은 「가나 법」(이하 \"법\"이라 한다) 제1조에 따라 정한다.\n"
                   "제2조(신고) 회사는 「다라 법」(이하 이 조에서 \"법\"이라 한다) 제1조와 법 제2조를 지킨다.\n"
                   "제3조(보고) 회사는 법 제2조에 따라 보고한다.\n", "XA", "SROStandard")
        got, _ = X.extract_space([act1, act2, std])
        ex = got[("XA", "2026-01-01")]
        assert {(c.src, c.doc, c.dst) for c in ex.cites} == {("a1", "A1", "a1"), ("a2", "A2", "a1"), ("a2", "A2", "a2"), ("a3", "A1", "a2")}

    def test_as_of_version(self):
        """인용은 글을 쓴 때의 판에서 푼다 — 2025년 판이 적은 제2조는 그때의 제2조다."""
        old = xdoc("가나 표준규정(예시)\n제1조(목적) 목적.\n제2조(심사) 심사를 받는다.\n", "XA", "SROStandard", "2025-01-01")
        new = xdoc("가나 표준규정(예시)\n제1조(목적) 목적.\n제2조(정의) 뜻.\n제3조(심사) 심사를 받는다.\n", "XA", "SROStandard", "2026-06-01")
        rule = xdoc("내부통제규정\n제1조(목적) 「가나 표준규정(예시)」 제2조에 따라 심사를 받는다.\n", "R1", "InternalRegulation", "2025-03-01")
        got, lib = X.extract_space([old, new, rule])
        assert lib.as_of("XA", "2025-03-01").version == "2025-01-01"
        (c,) = got[("R1", "2025-03-01")].cites
        assert (c.dst, c.version) == ("a2", "2025-01-01")


# ── ④ 용어 ───────────────────────────────────────────────────────────────────
class TestTerms:
    def test_definitions_and_abbreviations(self, space):
        got, _ = space
        assert [(d.label, d.unit, d.how, d.scope) for d in got["XA"].defs] == [("광고물", "a2_i1", "definition", "doc"),
                                                                              ("매체 운영자", "a2_i2", "definition", "doc")]
        assert [(d.label, d.how) for d in got["R1"].defs] == [("심사 대상물", "abbrev")]      # 문서의 약칭 「표준규정」 은 용어가 아니다
        assert got["XA"].defs[1].using == ("광고물",)                                          # 정의에 쓴 같은 문서의 용어

    @pytest.mark.parametrize("text, want", [
        ("회사는 상담 창구(고객을 직접 만나는 자리를 말한다. 이하 이 장에서 같다)에 안내문을 둔다. 상담 창구의 안내문은 해마다 고친다.", [("상담 창구", "chapter")]),
        ("회사는 해마다 홍보 영상 목록(동영상의 이름과 길이를 적은 표를 말한다. 이하 같다)을 만든다. 홍보 영상 목록은 대장에 붙인다.", [("홍보 영상 목록", "doc")]),
        ("회사(해외 지점은 제외한다. 이하 같다)는 안내문을 둔다.", []),                                  # 흔한 낱말의 범위를 고치는 것 — 용어가 아니다
        ("상담 창구(고객을 직접 만나는 자리를 말한다. 이하 이 항에서 같다)에 안내문을 둔다.", []),       # 그 항에서만 통하는 것은 다른 조문이 쓸 수 없다
        ("상담 창구(고객을 직접 만나는 자리(전화 상담은 뺀다)를 말하며, 이하 이 조에서 같다)에 둔다.", [("상담 창구", "article")]),
    ])
    def test_definition_in_brackets(self, text, want):
        d = xdoc(f"가나 표준규정(예시)\n제1장 총칙\n제1조(안내) {text}\n", "XA", "SROStandard")
        got = X.extract_space([d])[0][("XA", d.version)]
        assert [(t.label, t.scope) for t in got.defs] == want
        assert all(t.how == "definition" and d.by_addr["a1"].text[t.start:t.end] == t.label for t in got.defs)

    def test_abbreviation_without_the_verb(self):
        """「(이하 "○○")」 — 「라 한다」 를 적지 않은 약칭도 약칭이다(감독기관의 가이드라인이 이렇게 적는다)."""
        d = xdoc("가나 표준규정(예시)\n제1조(선정) 회사는 중점적으로 볼 계약(이하 \"중점 계약\")을 정한다.\n제2조(점검) 중점 계약은 해마다 점검한다.\n", "XA", "SROStandard")
        got = X.extract_space([d])[0][("XA", d.version)]
        assert [(t.label, t.how) for t in got.defs] == [("중점 계약", "abbrev")] and [u.unit for u in got.uses] == ["a2"]

    def test_definiens(self):
        text = "회사는 상담 창구(고객을 직접 만나는 자리를 말한다. 이하 이 장에서 같다)에 안내문(이하 \"고지문\"이라 한다)을 둔다."
        d = xdoc(f"가나 표준규정(예시)\n제1조(안내) {text}\n", "XA", "SROStandard")
        by = {t.label: t for t in X.extract_space([d])[0][("XA", d.version)].defs}
        assert T.definiens(text, by["상담 창구"]) == "고객을 직접 만나는 자리"
        assert T.definiens(text, by["고지문"]).endswith("에 안내문")

    @pytest.mark.parametrize("text, want", [
        ("회사는 신문 또는 방송에 싣는 글과 그림(이하 \"게시물\"이라 한다)을 확인한다.", "신문 또는 방송에 싣는 글과 그림"),
        ("회사는 신문 혹은 방송에 싣는 글과 그림(이하 \"게시물\"이라 한다)을 확인한다.", "신문 혹은 방송에 싣는 글과 그림"),
    ])
    def test_a_linking_word_does_not_end_the_topic(self, text, want):
        """「또는」 · 「혹은」 의 「는 · 은」 은 주제를 나타내는 말이 아니다 — 거기서 끊으면 뜻풀이의 앞쪽을 잃는다."""
        d = xdoc(f"가나 표준규정(예시)\n제1조(확인) {text}\n", "XA", "SROStandard")
        assert T.definiens(text, X.extract_space([d])[0][("XA", d.version)].defs[0]) == want

    def test_adopts(self, space):
        got, _ = space
        d = next(d for d in got["G1"].defs if d.label == "광고물")
        assert d.adopts == (("XA", "광고물"),)
        assert next(d for d in got["G1"].defs if d.label == "외부 채널").adopts == ()

    def test_uses_follow_the_nearest_definition(self, space):
        got, _ = space
        uses = {(u.unit, u.doc, u.label) for u in got["G1"].uses}
        assert ("a3_p1", "G1", "광고물") in uses and ("a5_p1", "G1", "외부 채널") in uses
        assert not any(u.doc == "XA" and u.label == "광고물" for u in got["G1"].uses)         # 자기 문서의 용어가 이긴다
        assert ("a2_i1", "G1", "광고물") not in uses                                            # 정의한 자리 자신은 쓴 자리가 아니다
        # 매뉴얼은 윗단계 내부 문서(지침)의 용어를 문서 전체에서 쓴다 — 가리킨 조가 아니어도
        assert ("n3-2", "G1", "외부 채널") in {(u.unit, u.doc, u.label) for u in got["M1"].uses}
        # 규정은 외부 규범을 가리킨 조(제1조) 안에서만 그 규범의 용어를 쓴다 — 제5조의 「광고물」 은 잇지 않는다
        assert not any(u.unit.startswith("a5") and u.doc == "XA" for u in got["R1"].uses)

    def test_quoted_names_are_not_uses(self, space):
        got, _ = space
        assert not any(u.unit == "a5_p3" and u.label == "광고물" for u in got["G1"].uses)      # 「온라인 광고물 안내서」 는 문서 이름이다

    def test_scoped_term_and_longest_first(self):
        std = xdoc("가나 표준규정(예시)\n"
                   "제1장 총칙\n"
                   "제1조(목적) 이 장에서 \"광고\"란 알리는 일을 말한다.\n"
                   "제2조(온라인) 온라인으로 하는 광고(이하 \"온라인 광고\"라 한다)는 따로 정한다.\n"
                   "제3조(심사) 회사는 온라인 광고의 심사를 받는다.\n"
                   "제2장 보칙\n"
                   "제4조(기타) 광고에 관한 그 밖의 사항은 따로 정한다.\n", "XA", "SROStandard")
        got, _ = X.extract_space([std])
        ex = got[("XA", "2026-01-01")]
        assert {(d.label, d.scope) for d in ex.defs} == {("광고", "chapter"), ("온라인 광고", "doc")}
        assert {(u.unit, u.label) for u in ex.uses} == {("a2", "광고"), ("a3", "온라인 광고")}  # 제3조는 긴 이름만 · 제4조는 다른 장이다


# ── ⑤ 요건 ───────────────────────────────────────────────────────────────────
class TestReqs:
    @pytest.mark.parametrize("text, want", [
        ("신청한 날부터 7영업일 이내에 마친다.", ("Deadline", "AtMost", 7, "BusinessDay")),
        ("게시 예정일의 3영업일 전까지 신청한다.", ("LeadTime", "AtLeast", 3, "BusinessDay")),
        ("심의에 드는 기간을 5영업일 이상 둔다.", ("LeadTime", "AtLeast", 5, "BusinessDay")),
        ("분기가 끝난 뒤 10일 이내에 보고한다.", ("Deadline", "AtMost", 10, "Day")),
        ("내역을 다음 달 15일까지 낸다.", ("Deadline", "AtMost", 15, "Day")),
        ("기록은 5년간 보존한다.", ("Retention", "AtLeast", 5, "Year")),
        ("기록을 7년 이상 보존하여야 한다.", ("Retention", "AtLeast", 7, "Year")),
        ("교육을 연 1회 이상 한다.", ("Frequency", "AtLeast", 1, "PerYear")),
        ("반기마다 1회 이상 점검한다.", ("Frequency", "AtLeast", 2, "PerYear")),
        ("분기마다 1회 이상 점검한다.", ("Frequency", "AtLeast", 1, "PerQuarter")),
        ("자산총액의 100분의 10을 넘지 못한다.", ("Limit", "AtMost", 10, "Percent")),
        ("위원 3명 이상의 찬성으로 정한다.", ("Quorum", "AtLeast", 3, "Count")),
        ("자산은 1년에 한 번 이상 평가한다.", ("Frequency", "AtLeast", 1, "PerYear")),                    # 한글로 적은 횟수
        ("반기마다 두 번 점검한다.", ("Frequency", "AtLeast", 4, "PerYear")),
        ("설정액을 매월 한 번 집계한다.", ("Frequency", "AtLeast", 3, "PerQuarter")),
        ("위원의 임기는 2년 이상으로 한다.", ("Tenure", "AtLeast", 2, "Year")),
        ("위원의 임기는 2년으로 한다.", ("Tenure", "Exactly", 2, "Year")),
        ("5천만원 이하의 거래는 뺀다.", ("Threshold", "AtMost", 50_000_000, "KRW")),
    ])
    def test_expressions(self, text, want):
        d = xdoc("가나 표준규정(예시)\n제1조(기준) " + text + "\n", "XA", "SROStandard")
        (q,) = [q for q in R.extract_reqs(d) if not q.implicit]
        assert (q.kind, q.direction, q.value, q.unit_of) == want
        assert d.by_addr["a1"].text[q.start:q.end] == q.text

    @pytest.mark.parametrize("text, want", [
        ("광고물은 6년 이상, 전자 기록은 3년 이상 보존하여야 한다.", [("Retention", 6), ("Retention", 3)]),       # 앞의 것은 뒤의 술어를 같이 쓴다
        ("경력이 6년 이상, 교육을 40시간 이상 받은 사람으로 한다.", [])])
    def test_listed_years(self, text, want):
        d = xdoc("가나 표준규정(예시)\n제1조(기준) " + text + "\n", "XA", "SROStandard")
        assert [(q.kind, q.value) for q in R.extract_reqs(d)] == want

    def test_dates_and_numbers_that_are_not_requirements(self):
        d = xdoc("가나 표준규정(예시)\n제1조(기준) 회사는 제3조에 따라 보고한다. <개정 2021. 3. 25.>\n"
                 "제2조(시행일) 이 규정은 2026년 1월 2일부터 시행한다.\n제3조(보고) 보고는 분기마다 한다.\n", "XA", "SROStandard")
        reqs = R.extract_reqs(d)
        assert [(q.unit, q.kind, q.implicit) for q in reqs] == [("a3", "Frequency", True)]      # 숫자 없는 주기는 따로 표시한다

    def test_links_by_rule(self, space):
        got, _ = space
        by = {(q.unit, q.value, q.unit_of): q for q in got["G1"].reqs}
        # 표준규정 제10조제2항(7영업일 이내)을 「에 따라」 받은 5영업일 이내
        assert by[("a3_p2", 5, "BusinessDay")].implements == (("XA", "a10_p2", STD_REQ_START["7영업일"]),)
        # 같은 조문에 보존 기간이 둘 — 5년은 5년에, 2년은 느슨한 채로 3년에 잇는다(그것이 찾을 거리다)
        assert by[("a4", 5, "Year")].implements[0][:2] == ("XA", "a10_p3")
        assert by[("a4", 5, "Year")].implements[0][2] == STD_REQ_START["5년"]
        assert by[("a4", 2, "Year")].implements[0][2] == STD_REQ_START["3년"]
        # 인용이 없는 10영업일 전까지는 잇지 않는다(뜻으로 잇는 것은 LLM 의 몫)
        assert by[("a3_p1", 10, "BusinessDay")].implements == ()

    def test_form_implements_guideline_not_the_reverse(self, space):
        got, _ = space
        (f,) = [q for q in got["F1"].reqs if q.value == 10]
        assert [t[:2] for t in f.implements] == [("G1", "a3_p1")]                       # 서식이 지침을 받는다
        g = next(q for q in got["G1"].reqs if q.unit == "a3_p1")
        assert g.implements == ()                                                        # 지침이 서식을 가리켜도 서식을 받는 것이 아니다

    def test_different_kind_is_not_linked(self, space):
        got, _ = space
        (m,) = [q for q in got["M1"].reqs if q.value == 8]
        assert (m.kind, m.implements) == ("Deadline", ())            # 가리킨 조문의 요건은 사전 기간이다 — 종류가 다르면 잇지 않는다
        assert [q.implicit for q in got["M1"].reqs if q.unit == "n3-2"] == [True]        # 「분기마다」 — 숫자 없는 주기

    def test_roles_and_scopes_from_the_dictionary(self, space):
        got, _ = space
        tags = {(m.unit, m.kind, m.key, m.subject) for m in got["G1"].mentions}
        assert ("a3_p2", "role", "R_cco", True) in tags                                  # 준법감시인은 … — 주어 자리
        assert ("a5_p1", "scope", "sc_ext", False) in tags                               # 다른 이름(외부 채널)으로 찾는다


def _req_starts() -> dict[str, int]:
    d = xdoc(STD, "XA", "SROStandard")
    return {q.text.split()[0].rstrip("이내에간상"): q.start for q in R.extract_reqs(d) if q.unit in ("a10_p2", "a10_p3")}


STD_REQ_START = _req_starts()
