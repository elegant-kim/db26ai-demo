"""문서 변경 영향도 분석 — 개정판 비교(`app/di_diff.py`). DB · LLM 없이 몇 초.

세 겹으로 본다: ① 표본 원고의 정답과 비교(조문 ID · 변경 유형 · 성격 · 값 · 새로 적은 관계) ② 지어낸 짧은 기준으로 모양마다 — 번호가 밀린 것, 옮겨 간 것,
합치고 나눈 것, 성격 열 가지와 「정하지 못함」 ③ 정답을 아는 변형 문서(표본 문서에 신설 · 삭제 · 이동 · 고쳐쓰기를 섞은 것) 수십 벌로 매칭만.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

from app import di_diff as D
from app import di_extract as X
from app import di_split as S
from app.di_manuscript import Corpus
from app.di_pdftext import from_text

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"

BASE = """제1조(목적) 이 기준은 회사가 지켜야 할 사항을 정한다.
제2조(정의) 이 기준에서 쓰는 용어의 뜻은 다음과 같다.
1. "광고물"이란 회사가 고객에게 보이는 글과 그림을 말한다.
2. "온라인 매체"란 인터넷 홈페이지와 이동통신 응용프로그램을 말한다.
제3조(적용 범위) 이 기준은 공모펀드를 다루는 회사에 적용한다.
제4조(보고) ① 회사는 분기가 끝난 날부터 10일 이내에 매매명세를 보고하여야 한다. 다만, 다음 각 호의 어느 하나에 해당하는 매매는 보고하지 아니할 수 있다.
1. 거래소가 정한 소액 매매
2. 회사가 미리 승인한 적립식 매매
② 회사는 제1항에 따른 보고를 전자문서로 할 수 있다.
제5조(확인) 준법감시인은 광고물을 게시하기 전에 확인할 수 있다.
제6조(점검) 준법감시인은 다음 각 호의 사항을 점검하여야 한다.
1. 광고물의 보존 여부
2. 매매명세의 보고 여부
제7조(보존) ① 회사는 광고물을 5년 이상 보존하여야 한다.
② 회사는 심의 기록을 함께 보존하여야 한다. 다만, 전자 기록은 그러하지 아니하다.
제8조(심의) 회사는 광고를 하기 전에 준법감시인의 심의를 받아야 한다. 심의 결과는 서면으로 남겨야 한다.
"""
OLD, NEW = "2026-01-01", "2027-01-04"


def doc(text: str, version: str, kind: str = "SROStandard", code: str = "T") -> S.XDoc:
    return S.split(from_text("기준\n" + text.strip() + "\n"), code=code, title="기준", short="", kind=kind, version=version, pages=0)


def diff(new: str, old: str = BASE, kind: str = "SROStandard") -> D.VersionDiff:
    got, lib = X.extract_space([doc(old, OLD, kind), doc(new, NEW, kind)])
    return D.diff_space(got, lib)[("T", NEW)]


def edit(*pairs: tuple[str, str]) -> str:
    text = BASE
    for a, b in pairs:
        assert text.count(a) == 1, (text.count(a), a)
        text = text.replace(a, b)
    return text


def events(vd: D.VersionDiff) -> list[tuple]:
    return [(c.key, c.old, c.new) for c in vd.changes]


def one(vd: D.VersionDiff) -> D.Change:
    assert len(vd.changes) == 1, events(vd)
    return vd.changes[0]


# ── ① 표본 원고의 정답 ───────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def sample():
    corpus = Corpus.load(str(SAMPLE))
    got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
    return corpus, got, D.diff_space(got, lib)


class TestSample:
    def test_matches_the_answer(self, sample):
        for name, t in D.score(*sample).items():
            assert (t.missed, t.extra) == ([], []), (name, t.missed, t.extra)
            assert t.truth == t.found == t.got, name
        n = D.score(*sample)
        assert (n["ids"].truth, n["ids_moved"].truth, n["events"].truth, n["aspects"].truth, n["links"].truth) == (41, 13, 14, 13, 10)
        assert n["effective"].truth == 0                    # 표본의 외부 문서에는 부칙이 없다 — 시행일은 올리는 사람이 넣는다

    def test_first_version_has_ids_and_no_events(self, sample):
        for (code, _), vd in sample[2].items():
            if vd.prev is None:
                assert vd.changes == [] and all(a == k for a, k in vd.keys.items()), code

    def test_event_names_do_not_repeat(self, sample):
        for vd in sample[2].values():
            assert len({c.key for c in vd.changes}) == len(vd.changes)
            assert all(re.fullmatch(rf"{c.unit}_(add|mod|del|num)\d*", c.key) for c in vd.changes)

    def test_report_has_every_row(self, sample):
        assert len(D.report(D.score(*sample)).splitlines()) == len(D.LABELS) + 1


# ── ② 매칭 ───────────────────────────────────────────────────────────────────
class TestMatching:
    def test_nothing_changed(self):
        assert diff(BASE).changes == []

    def test_a_new_item_pushes_the_rest_down(self):
        vd = diff(edit(("1. 거래소가 정한 소액 매매\n2. 회사가", "1. 상속으로 취득한 주식의 매도\n2. 거래소가 정한 소액 매매\n3. 회사가")))
        assert events(vd) == [("a4_p1_i1v2_add", None, "a4_p1_i1"), ("a4_p1_i1_num", "a4_p1_i1", "a4_p1_i2"), ("a4_p1_i2_num", "a4_p1_i2", "a4_p1_i3")]
        assert (vd.changes[1].old_label, vd.changes[1].new_label) == ("제4조제1항제1호", "제4조제1항제2호")

    def test_a_removed_article_pulls_the_rest_up(self):
        vd = diff(edit(("제5조(확인) 준법감시인은 광고물을 게시하기 전에 확인할 수 있다.\n", ""), ("제6조(", "제5조("), ("제7조(", "제6조("), ("제8조(", "제7조(")))
        assert {c.change_type for c in vd.changes} == {"Renumbered", "Repealed"}
        assert vd.keys["a5"] == "a6" and vd.keys["a6_p1"] == "a7_p1" and vd.keys["a7"] == "a8"
        assert [c.key for c in vd.changes if c.change_type == "Repealed"] == ["a5_del"]

    def test_deleted_mark_is_a_repeal(self):
        vd = diff(edit(("제5조(확인) 준법감시인은 광고물을 게시하기 전에 확인할 수 있다.", "제5조 삭제 <2027. 1. 4.>")))
        assert events(vd) == [("a5_del", "a5", None)]
        assert vd.keys["a5"] == "a5"

    def test_a_paragraph_moves_to_another_article(self):
        vd = diff(edit(("② 회사는 심의 기록을 함께 보존하여야 한다. 다만, 전자 기록은 그러하지 아니하다.\n", ""),
                       ("전자문서로 할 수 있다.\n", "전자문서로 할 수 있다.\n③ 회사는 심의 기록을 함께 보존하여야 한다. 다만, 전자 기록은 그러하지 아니하다.\n")))
        c = one(vd)
        assert (c.key, c.old, c.new, c.new_label) == ("a7_p2_num", "a7_p2", "a4_p3", "제4조제3항")

    def test_body_becomes_the_first_paragraph(self):
        vd = diff(edit(("제5조(확인) 준법감시인은", "제5조(확인) ① 준법감시인은"), ("확인할 수 있다.\n", "확인할 수 있다.\n② 회사는 확인에 필요한 자료를 내야 한다.\n")))
        assert events(vd) == [("a5_num", "a5", "a5_p1"), ("a5_p2_add", None, "a5_p2")]
        assert (vd.changes[0].old_label, vd.changes[0].new_label) == ("제5조", "제5조제1항")

    def test_the_first_paragraph_becomes_the_body(self):
        vd = diff(edit(("제7조(보존) ① 회사는", "제7조(보존) 회사는"), ("② 회사는 심의 기록을 함께 보존하여야 한다. 다만, 전자 기록은 그러하지 아니하다.\n", "")))
        assert events(vd) == [("a7_p1_num", "a7_p1", "a7"), ("a7_p2_del", "a7_p2", None)]      # 조의 글이 새로 생긴 것이 아니다

    def test_two_paragraphs_become_one(self):
        vd = diff(edit(("5년 이상 보존하여야 한다.\n② 회사는 심의", "5년 이상 보존하여야 한다. 회사는 심의")))
        assert events(vd) == [("a7_p1_mod", "a7_p1", "a7_p1"), ("a7_p2_num", "a7_p2", "a7_p1")]
        assert vd.changes[0].aspects == () and "합쳐짐" in vd.changes[0].note                  # 옮겨 온 글을 새 의무로 보지 않는다

    def test_a_sentence_becomes_its_own_article(self):
        vd = diff(edit((" 심의 결과는 서면으로 남겨야 한다.", "\n제8조의2(결과의 기록) 심의 결과는 서면으로 남겨야 한다.")))
        assert events(vd) == [("a8_mod", "a8", "a8"), ("a8b2_add", None, "a8b2")]
        assert all(c.aspects == () for c in vd.changes) and "나뉜 것" in vd.changes[1].note

    def test_rewritten_article_with_the_same_number(self):
        c = one(diff(edit(("회사는 광고를 하기 전에 준법감시인의 심의를 받아야 한다. 심의 결과는 서면으로 남겨야 한다.", "임직원의 겸직 신청은 인사부서가 매월 모아 처리한다."))))
        assert (c.key, c.aspects) == ("a8_mod", ()) and "새로 씀" in c.note                     # 문장끼리 비교해 얻은 성격을 믿지 않는다

    def test_another_article_in_the_same_place(self):
        vd = diff(edit(("제5조(확인) 준법감시인은 광고물을 게시하기 전에 확인할 수 있다.", "제5조(겸직의 신청) 임직원의 겸직 신청은 인사부서가 매월 모아 처리한다.")))
        assert events(vd) == [("a5v2_add", None, "a5"), ("a5_del", "a5", None)]

    def test_shape_and_marks_are_not_changes(self):
        vd = diff(edit(('"광고물"이란', "“광고물”이란"), ("확인할 수 있다.", "확인할  수 있다. <개정 2027. 1. 4.>")))
        assert vd.changes == []
        assert any("모양만 다른 조문 1개" in n for n in vd.notes)
        assert any("제5조: 글에는 개정으로 표시되어 있는데" in n for n in vd.notes)          # 표시와 비교 결과가 어긋나면 적는다

    def test_everything_replaced_asks_whether_it_is_the_same_document(self):
        other = "\n".join(f"제{i}조(항목{i}) 부서 {i}의 책상과 의자는 총무 담당이 {i}개월마다 바꾼다." for i in range(1, 12))
        assert any("같은 문서의 개정판이 맞는지" in n for n in diff(other).notes)

    def test_old_addenda_left_out_are_not_repealed(self):
        tail = "부칙\n제1조(시행일) 이 기준은 2026년 1월 1일부터 시행한다.\n"
        vd = diff(BASE, BASE + tail)
        assert vd.changes == [] and any("실려 있지 않습니다" in n for n in vd.notes)


# ── ② 성격 ───────────────────────────────────────────────────────────────────
class TestAspects:
    def test_value(self):
        c = one(diff(edit(("5년 이상", "7년 이상"))))
        assert (c.key, c.aspects, c.old_value, c.new_value, c.req) == ("a7_p1_mod", ("ValueChanged",), 5, 7, "a7_p1_q1")

    def test_two_values_are_two_events(self):
        old = edit(("5년 이상 보존하여야 한다", "5년 이상, 전자 기록은 3년 이상 보존하여야 한다"))
        vd = diff(old.replace("5년 이상", "7년 이상").replace("3년 이상", "5년 이상"), old)
        assert [(c.key, c.old_value, c.new_value) for c in vd.changes] == [("a7_p1_mod", 5, 7), ("a7_p1_mod2", 3, 5)]

    def test_duty_strengthened_and_loosened(self):
        assert one(diff(edit(("확인할 수 있다", "확인하여야 한다")))).aspects == ("DutyStrengthened",)
        c = one(diff(edit(("매매명세를 보고하여야 한다", "매매명세를 보고할 수 있다"))))
        assert c.aspects == () and "느슨해짐" in c.note                                          # 맞는 성격이 어휘에 없다 — 까닭에만 적는다

    @pytest.mark.parametrize("pair", [
        ("확인할 수 있다.", "확인할 수 있다. 준법감시인은 확인한 내용을 기록하여야 한다."),                                # 새 문장
        ("광고물을 5년 이상 보존하여야 한다", "광고물의 목록을 만들어야 하고, 광고물을 5년 이상 보존하여야 한다"),          # 한 문장 안에
    ])
    def test_duty_added_to_an_article(self, pair):
        assert one(diff(edit(pair))).aspects == ("DutyAdded",)

    def test_new_article_and_items(self):
        vd = diff(edit(("매매명세의 보고 여부\n", "매매명세의 보고 여부\n3. 온라인 매체에 게시한 광고물의 갱신 여부\n")))
        assert (one(vd).key, one(vd).aspects) == ("a6_i3_add", ("DutyAdded",))                    # 「다음 각 호의 사항을 점검하여야 한다」 의 호
        c = one(diff(edit(("적립식 매매\n", "적립식 매매\n3. 상속으로 취득한 주식의 매도\n"))))
        assert c.aspects == () and "예외에 더해짐" in c.note                                     # 예외가 늘어난 것은 의무가 아니다
        c = one(diff(BASE + "제9조(대상) 다음 각 호의 자는 교육을 받아야 한다.\n", BASE))
        assert c.aspects == ("DutyAdded",)
        vd = diff(BASE + "제9조(대상) 다음 각 호의 자는 교육을 받아야 한다.\n1. 광고를 맡은 임직원\n", BASE)
        assert [c.aspects for c in vd.changes] == [("DutyAdded",), ()]                            # 늘어놓은 것이 사람이면 그 호는 의무가 아니다

    def test_state_is_a_duty_only_inside(self):
        new = edit(("확인할 수 있다.", "확인할 수 있다. 준법감시팀은 결과를 대장에 적는다."))
        assert one(diff(new, kind="InternalRegulation")).aspects == ("DutyAdded",)
        assert one(diff(new)).aspects == ()

    def test_exception_removed(self):
        c = one(diff(edit((" 다만, 전자 기록은 그러하지 아니하다.", ""))))
        assert (c.key, c.aspects) == ("a7_p2_mod", ("ExceptionRemoved",))
        vd = diff(edit(("1. 거래소가 정한 소액 매매\n2. 회사가", "1. 회사가")))
        assert [(c.key, c.aspects) for c in vd.changes] == [("a4_p1_i2_num", ()), ("a4_p1_i1_del", ("ExceptionRemoved",))]

    def test_terms(self):
        c = one(diff(edit(("글과 그림을 말한다", "글, 그림과 영상을 말한다"))))
        assert (c.aspects, c.term, c.old_label) == (("TermChanged",), "a2_i1_w1", None)
        vd = diff(edit(('"광고물"이란', '"투자광고물"이란'), ("준법감시인은 광고물을", "준법감시인은 투자광고물을"), ("1. 광고물의 보존", "1. 투자광고물의 보존"),
                       ("회사는 광고물을 5년", "회사는 투자광고물을 5년")))
        assert [(c.key, c.aspects) for c in vd.changes] == [
            ("a2_i1_mod", ("TermRenamed",)), ("a5_mod", ("WordingOnly",)), ("a6_i1_mod", ("WordingOnly",)), ("a7_p1_mod", ("WordingOnly",))]
        assert (vd.changes[0].old_label, vd.changes[0].new_label) == ("광고물", "투자광고물")
        c = one(diff(edit(("응용프로그램을 말한다.\n", '응용프로그램을 말한다.\n3. "심의"란 광고의 내용을 미리 확인하는 일을 말한다.\n'))))
        assert (c.aspects, c.term) == (("TermAdded",), "a2_i3_w1")

    def test_a_term_defined_in_brackets(self):
        old = edit(("제5조(확인) 준법감시인은 광고물을", "제5조(확인) 준법감시인은 홍보 영상(동영상으로 만든 것을 말한다. 이하 이 조에서 같다)을"))
        new = old.replace("홍보 영상(동영상으로 만든 것을", "홍보영상등(동영상과 음성으로 만든 것을")
        c = one(diff(new, old))
        assert (c.aspects, c.old_label, c.new_label) == (("TermChanged", "TermRenamed"), "홍보 영상", "홍보영상등")

    def test_scope(self):
        assert one(diff(edit(("공모펀드를 다루는 회사에", "공모펀드와 사모펀드를 다루는 회사에")))).aspects == ("ScopeChanged",)

    def test_role_from_the_dictionary(self):
        got, lib = X.extract_space([doc(BASE, OLD), doc(edit(("제5조(확인) 준법감시인은", "제5조(확인) 대표이사는")), NEW)],
                                   roles={"R_comp": "준법감시인", "R_ceo": "대표이사"})
        c = one(D.diff_space(got, lib)[("T", NEW)])
        assert c.aspects == ("RoleChanged",) and "R_comp → R_ceo" in c.note

    @pytest.mark.parametrize("pair", [
        ("준법감시인은 광고물을 게시하기", "준법감시인이 광고물을 게시하기"),            # 조사
        ("서면으로 남겨야 한다", "서면으로 남겨야 한다 "),                              # 빈칸 — 바뀐 것이 아니다
        ("심의를 받아야 한다. 심의", "심의를 받아야 한다. 그 심의"),                    # 낱말이 늘었다 — 정하지 못함
    ])
    def test_wording(self, pair):
        vd = diff(edit(pair))
        want = {"이 광고물": [("WordingOnly",)], "한다 ": [], "그 심의": [()]}
        assert [c.aspects for c in vd.changes] == next(v for k, v in want.items() if k in pair[1])

    def test_only_the_cited_number_moved(self):
        vd = diff(edit(("② 회사는 제1항에 따른 보고를", "② 회사는 보고를 받으면 접수증을 준다.\n③ 회사는 제1항에 따른 보고를"),
                       ("② 회사는 심의 기록을", "② 회사는 제4조제2항에 따른 전자문서도 보존할 수 있다.\n③ 회사는 심의 기록을")))
        assert {c.change_type for c in vd.changes} == {"Added", "Renumbered"}
        old = edit(("심의 결과는 서면으로 남겨야 한다.", "심의 결과는 제4조제2항에 따른 전자문서로 남긴다."))
        new = old.replace("② 회사는 제1항에 따른 보고를", "② 회사는 보고를 받으면 접수증을 준다.\n③ 회사는 제1항에 따른 보고를").replace("제4조제2항에 따른 전자문서로", "제4조제3항에 따른 전자문서로")
        c = next(c for c in diff(new, old).changes if c.unit == "a8")
        assert c.aspects == ("WordingOnly",)                                                     # 번호만 따라 고쳤고 가리키는 조문은 그대로다

    def test_new_relation(self):
        vd = diff(edit(("확인할 수 있다.", "확인할 수 있다. 준법감시인은 제7조제1항에 따른 보존 여부도 확인하여야 한다.")))
        assert one(vd).refers == ("T_a7_p1",)
        assert one(diff(edit(("전자문서로 할 수 있다", "전자문서나 서면으로 할 수 있다")))).refers == ()      # 전부터 있던 관계는 싣지 않는다


# ── ② 시행일과 이름 ──────────────────────────────────────────────────────────
class TestRevision:
    def test_effective_date_from_the_addendum(self):
        vd = diff(edit(("5년 이상", "7년 이상")) + "부칙\n제1조(시행일) 이 기준은 2027년 1월 4일부터 시행한다. 다만, 제7조의 개정규정은 2027년 7월 1일부터 시행한다.\n")
        assert vd.effective == "2027-01-04"
        by = {c.key: c for c in vd.changes}
        assert by["a7_p1_mod"].effective == "2027-07-01" and by["ad1_a1_add"].effective is None

    def test_special_dates_that_cannot_be_read_are_left_to_a_person(self):
        vd = diff(BASE + "부칙\n제1조(시행일) 이 기준은 2027년 1월 4일부터 시행한다. 다만, 직원이 100명 미만인 회사는 2028년 1월 1일부터 시행한다.\n")
        assert vd.effective == "2027-01-04" and any("시행 조건을 읽지 못했습니다" in n for n in vd.notes)
        assert all(c.new_value is None for c in vd.changes)                                      # 부칙의 숫자는 요건이 아니다

    def test_effective_date_written_in_the_body(self):
        old = "1. 총칙\n1.1 이 지침은 광고를 맡은 부서에 적용한다.\n1.2 이 지침은 2026년 1월 1일부터 시행한다.\n"
        assert diff(old.replace("2026년 1월 1일", "2027년 1월 4일"), old, "InternalManual").effective == "2027-01-04"

    def test_person_first(self):
        vd = diff(edit(("5년 이상", "7년 이상")) + "부칙\n제1조(시행일) 이 기준은 2027년 1월 4일부터 시행한다.\n")
        vd.given("1차 개정", "2027-03-01")
        assert (vd.label, vd.effective, vd.by_person) == ("1차 개정", "2027-03-01", True)
        assert any("2027-01-04" in n and "2027-03-01" in n for n in vd.notes)
        assert vd.rev_key == "rev_T_20270104"

    def test_ids_carry_over_three_versions(self):
        v2 = edit(("1. 거래소가 정한 소액 매매\n2. 회사가", "1. 상속으로 취득한 주식의 매도\n2. 거래소가 정한 소액 매매\n3. 회사가"), ("5년 이상", "7년 이상"))
        v3 = v2.replace("1. 상속으로 취득한 주식의 매도\n2. 거래소가", "1. 거래소가").replace("3. 회사가", "2. 회사가").replace("7년 이상", "10년 이상")
        got, lib = X.extract_space([doc(BASE, OLD), doc(v2, NEW), doc(v3, "2028-01-03")])
        diffs = D.diff_space(got, lib)
        last = diffs[("T", "2028-01-03")]
        assert last.prev == NEW and last.keys["a4_p1_i1"] == "a4_p1_i1" and last.keys["a4_p1_i2"] == "a4_p1_i2"
        assert [(c.key, c.old, c.new) for c in last.changes if c.change_type == "Repealed"] == [("a4_p1_i1v2_del", "a4_p1_i1", None)]
        c = next(c for c in last.changes if c.unit == "a7_p1")
        assert (c.req, c.old_value, c.new_value) == ("a7_p1_q1", 7, 10)                          # 요건의 ID 도 이어진다


# ── 글의 차이 ────────────────────────────────────────────────────────────────
class TestText:
    def test_text_diff_puts_the_text_back(self):
        a, b = "회사는 광고물을 5년 이상 보존한다. <개정 2026. 1. 1.>", "회사는 광고물과 기록을 7년 이상 보존한다."
        parts = D.text_diff(a, b)
        assert parts == [("same", "회사는 "), ("del", "광고물을"), ("ins", "광고물과 기록을"), ("same", " "), ("del", "5"), ("ins", "7"), ("same", "년 이상 보존한다.")]
        assert "".join(t for k, t in parts if k != "ins") == D.plain(a) and "".join(t for k, t in parts if k != "del") == b
        parts = D.text_diff("광고물은 5년, 기록은 3년간 보존한다.", "광고물은 7년, 기록은 5년간 보존한다.")          # 5년끼리 맞추지 않는다
        assert [t for t in parts if t[0] != "same"] == [("del", "5"), ("ins", "7"), ("del", "3"), ("ins", "5")]

    def test_sentences(self):
        s = [x.text for x in D.sentences("회사는 2027. 1. 4. 부터 보고한다. 다만, 매체(홈페이지를 말한다. 이하 같다)는 제외한다.")]
        assert s == ["회사는 2027. 1. 4. 부터 보고한다.", "다만, 매체(홈페이지를 말한다. 이하 같다)는 제외한다."]
        assert D.sentences("다만, 그러하지 아니하다.")[0].proviso and not D.sentences("다만 하나의 기준")[0].proviso

    @pytest.mark.parametrize("text, mode", [
        ("회사는 이를 보고하여야 한다.", "duty"), ("회사는 이를 알려서는 아니 된다.", "duty"), ("회사는 보고하지 아니할 수 있다.", "exempt"),
        ("확인할 수 있는 자는 이를 보고하여야 한다.", "duty"), ("회사는 전자문서로 할 수 있다.", "may"), ("회사는 알리도록 노력하여야 한다.", "effort"),
        ('"광고물"이란 글과 그림을 말한다.', "define"), ("준법감시팀은 대장에 적는다.", "state"), ("광고물의 보존에 관한 사항", None),
        ("회사는 이를 보고하여야 한다(소액 매매는 제외한다).", "duty")])
    def test_modality(self, text, mode):
        assert D.modality(text) == mode


# ── ③ 정답을 아는 변형 문서 ──────────────────────────────────────────────────
class _Node:
    """번호를 다시 매길 수 있는 조문 하나 — `src` 가 앞 버전의 자리(새 조문은 None)."""

    def __init__(self, u: S.XUnit | None, kind: str, text: str, src: str | None, kids: list):
        self.title, self.kind, self.text, self.src, self.kids = (u.title if u else ""), kind, text, src, kids


def _tree(d: S.XDoc) -> list[_Node]:
    def f(u):
        return _Node(u, u.kind, u.text, f"{d.code}:{u.addr}", [f(c) for c in u.children if not c.tomb])
    return [f(t) for t in d.tops if t.kind == "Article" and not t.tomb]


def _build(nodes: list[_Node], version: str) -> tuple[S.XDoc, dict[str, str | None]]:
    d, truth = S.XDoc(code="V", title="변형", short="", kind="SROStandard", version=version), {}

    def put(n, parent, i):
        seg = {"Article": "a", "Paragraph": "p", "Item": "i", "SubItem": "s", "SubSubItem": "t"}[n.kind] + str(i)
        addr = seg if parent is None else f"{parent.addr}_{seg}"
        u = S.XUnit(seg=seg, addr=addr, kind=n.kind, num=addr, marker=addr, title=n.title, parent=parent, text=n.text)
        (d.tops if parent is None else parent.children).append(u)
        d.by_addr[addr], truth[addr] = u, n.src
        count: dict[str, int] = {}
        for k in n.kids:
            count[k.kind] = count.get(k.kind, 0) + 1
            put(k, u, count[k.kind])
    for i, n in enumerate(nodes, 1):
        put(n, None, i)
    return d, truth


def _mutate(nodes: list[_Node], pool: list[str], r: random.Random, k: int) -> None:
    """개정 k 번 — 고쳐 쓰기(숫자 · 낱말 셋 가운데 하나 · 문장 덧붙이기), 새 호와 항, 새 조, 지우기, 다른 조로 옮기기."""
    def every(ns):
        return [x for n in ns for x in (n, *every(n.kids))]
    for _ in range(k):
        op = r.choice(["edit", "edit", "edit", "new", "new", "drop", "drop", "article", "move"])
        kept = [x for x in every(nodes) if x.src and len(x.text) >= 15]
        lists = [x for x in every(nodes) if x.kids]
        if op == "edit" and kept:
            x = r.choice(kept)
            how = r.choice(["number", "words", "more"])
            if how == "number" and re.search(r"\d", x.text):
                x.text = re.sub(r"\d+", lambda m: str(int(m.group()) + 2), x.text, count=1)
            elif how == "more":
                x.text += " " + r.choice(pool)
            else:
                x.text = " ".join(r.choice(pool).split()[0] if r.random() < 0.3 else w for w in x.text.split())
        elif op == "new" and lists:
            h = r.choice(lists)
            h.kids.insert(r.randrange(len(h.kids) + 1), _Node(None, h.kids[0].kind, r.choice(pool), None, []))
        elif op == "drop" and lists:
            h = r.choice([x for x in lists if len(x.kids) > 1] or lists)
            if len(h.kids) > 1:
                h.kids.pop(r.randrange(len(h.kids)))
        elif op == "article":
            nodes.insert(r.randrange(len(nodes) + 1), _Node(None, "Article", r.choice(pool), None, []))
        elif op == "move":
            homes = [n for n in nodes if any(x.kind == "Paragraph" for x in n.kids)]
            src = [(h, x) for h in homes for x in h.kids if x.kind == "Paragraph" and x.src and len(x.text) > 40 and len(h.kids) > 1]
            if src and len(homes) > 1:
                h, x = r.choice(src)
                h.kids.remove(x)
                r.choice([g for g in homes if g is not h]).kids.append(x)


def test_matching_on_mutated_documents():
    """표본의 조로 된 문서를 하나로 이어 붙인 기준을 조문의 5% · 15% 만큼 고친 변형 60벌 — 이어야 할 것을 거의 다 잇고, 잘못 잇는 것은 드물다."""
    docs = {d.code: d for d in X.xdocs_of(Corpus.load(str(SAMPLE))) if d.numbering == "article"}
    pool = [f"{who} {what} {how}" for who in ("총무부서는", "시설 담당자는", "인사부서의 장은", "교육 담당 임원은")
            for what in ("주차 구역의 배정표를", "사무용 가구의 목록을", "신입 직원의 교육 일정을", "회의실의 예약 현황을", "휴가 사용 계획을")
            for how in ("매월 고쳐 게시판에 올려야 한다.", "담당 임원에게 알려야 한다.", "필요하면 바꿀 수 있다.")]

    def whole():
        return [n for d in docs.values() for n in _tree(d)]
    old, back = _build(whole(), "1")
    at = {src: addr for addr, src in back.items()}
    links = wrong = missed = false = new = 0
    for seed in range(60):
        nodes = whole()
        _mutate(nodes, pool, random.Random(seed), round(len(old.units) * (0.05 if seed % 2 else 0.15)))
        after, truth = _build(nodes, "2")
        m = D.match(old, after)
        for addr, src in truth.items():
            want, got = (at[src] if src else None), (m.pairs[addr].old if addr in m.pairs else None)
            links, new = links + (want is not None), new + (want is None)
            wrong += want is not None and got is not None and got != want
            missed += want is not None and got is None
            false += want is None and got is not None
    assert len(old.units) > 50 and links > 3000 and new > 100, (len(old.units), links, new)
    assert wrong <= links * 0.001 and missed <= links * 0.005, (links, wrong, missed)
    assert false <= new * 0.1, (new, false)            # 지운 자리에 들어온 새 글은 「그 조문의 개정」 으로 읽는 편이 맞을 때도 있다
