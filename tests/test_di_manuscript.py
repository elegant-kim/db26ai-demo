"""문서 변경 영향도 분석 — 원고 도구(`app/di_manuscript.py`)의 단위 테스트. DB 없이 돈다.

지키는 것: ① 표본 원고(`sql/seed/doc_impact_sample/`)가 내는 정답이 손으로 적은 표본(`di_sample`)과 같다 — 한쪽만 고치면 떨어진다
② 원고의 잘못을 한 번에 전부 잡는다(건너뛴 번호 · 없는 대상 · 문구와 다른 번호 · 문구에 없는 값) ③ 판을 이으면 정체성이 번호를 따라가지 않는다
④ 글에는 표시가 남지 않고, 정답 기록의 자리가 글의 그 문구를 가리킨다.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from app import di_manuscript as M
from app import di_onto as O
from app import di_sample as S

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"

SPACE = {
    "disjoint": [["sc_A", "sc_B"]],
    "company": {"key": "Company", "label": "회사(예시)", "licenses": ["sc_A"]},
    "scope": {"sc_All": {"label": "전체"}, "sc_A": {"label": "가 업무", "broader": "sc_All"}, "sc_B": {"label": "나 업무", "broader": "sc_All"}},
    "org": {"U_1": {"label": "일팀"}},
    "role": {"R_1": {"label": "일팀장", "member_of": "U_1"}},
    "topic": {"t_1": {"label": "주제 하나"}},
    "approval": {"InternalGuideline": "ChiefExecutive"},
}


def ms(code: str, body: str, *, version: str = "2025-01-01", kind: str = "InternalGuideline", extra: str = "", partial: bool = False) -> str:
    owner = 'owner = "U_1"\n' if kind.startswith("Internal") else ""
    return (f'+++\ncode = "{code}"\ntitle = "{code} 문서(예시)"\nshort = "{code}"\nkind = "{kind}"\n{owner}version = "{version}"\n'
            f'{"partial = true" if partial else ""}\n{extra}\n+++\n{body}\n')


def corpus(*texts: str, space: dict | None = None) -> M.Corpus:
    return M.Corpus(space or SPACE, [M.parse(t, f"t{k}.txt") for k, t in enumerate(texts)])


def errors_of(*texts: str) -> list[str]:
    with pytest.raises(M.ManuscriptError) as e:
        corpus(*texts)
    return e.value.errors


def short(f, triples) -> set[tuple[str, str, str]]:
    def cut(x: str) -> str:
        if x == O.TYPE:
            return "rdf:type"
        return x.replace(f"<{f.ns}", "d:").replace(f"<{O.VOCAB_NS}", ":").rstrip(">") if x.startswith("<") else x
    return {(cut(s), cut(p), cut(o)) for s, p, o in triples}


# ── ① 표본 원고 = 손으로 적은 표본 ───────────────────────────────────────────
@pytest.fixture(scope="module")
def sample() -> M.Corpus:
    return M.Corpus.load(SAMPLE)


def _content(layers: dict) -> dict[str, set]:
    """이름표와 변경의 이름을 뺀 내용 — 변경은 (술어, 목적어)의 묶음으로 견준다."""
    out = {}
    for lay, triples in layers.items():
        changes = {s for s, p, o in triples if p == O.TYPE and o == O.v("Change")}
        rows: set = set()
        per: dict[str, set] = {}
        for s, p, o in triples:
            if p == O.LABEL:
                continue
            if s in changes:
                per.setdefault(s, set()).add((p, o))
            else:
                rows.add((s, p, o))
        rows |= {("<변경>", tuple(sorted(v))) for v in per.values()}
        out[lay] = rows
    return out


class TestSampleManuscripts:
    def test_same_facts_as_handwritten_sample(self, sample):
        mine, ref = sample.facts("sample"), S.build("sample")
        assert mine.counts() == ref.counts()
        a, b = _content(mine.layers()), _content(ref.layers())
        for lay in O.LAYERS:
            assert a[lay] - b[lay] == set(), f"{lay}: 원고에만 있는 사실"
            assert b[lay] - a[lay] == set(), f"{lay}: 손으로 적은 표본에만 있는 사실"

    def test_labels_differ_only_where_the_manuscript_has_a_title(self, sample):
        def labels(f):
            return {s: o for lay in f.layers().values() for s, p, o in lay if p == O.LABEL}
        mine, ref = sample.facts("sample"), S.build("sample")
        a, b = labels(mine), labels(ref)
        changes = {s for lay in mine.layers().values() for s, p, o in lay if p == O.TYPE and o == O.v("Change")}
        diff = {s.rsplit("/", 1)[-1].rstrip(">") for s in set(a) - changes if s in b and a[s] != b[s]}
        assert diff == {"XD_a10", "XR_a4-5", "XS_a20b2", "XS_a2_i7"}        # 조 제목까지 적은 것 · 「신설」 뒤의 말

    def test_no_warnings_and_no_marks_left_in_text(self, sample):
        assert sample.warnings == []
        for versions in sample.series.values():
            for d in versions:
                text = sample.text(d)
                assert "{{" not in text and "}}" not in text and "@" not in text and "//" not in text, d.path
                assert "{{" not in sample.html(d)

    def test_changes_come_from_comparing_versions(self, sample):
        got = {(c.unit, c.change_type, c.aspects, c.requirement, c.term, c.old_value, c.new_value, c.old_label, c.new_label, c.effective,
                c.effective_for) for c in (*sample.changes("XS", "2026-07-01"), *sample.changes("XS", "2027-01-04"), *sample.changes("XB", "2027-01-04"))}
        assert ("XS_a30_i4", "Renumbered", (), None, None, None, None, "제30조제4호", "제30조제5호", None, None) in got
        assert ("XS_a30_i4v2", "Added", ("DutyAdded",), None, None, None, None, None, None, None, None) in got    # 밀려난 자리에 새로 들어온 호
        assert ("XS_a2_i7", "Added", ("TermAdded",), None, "T_online", None, None, None, None, None, None) in got      # 새 용어
        assert ("XS_a20_p2_i1", "Repealed", (), None, None, None, None, None, None, None, None) in got            # 「삭제」 뿐인 줄
        assert ("XS_a12_p3", "Amended", ("ValueChanged",), "er_keep", None, 5, 7, None, None, None, None) in got   # 값은 표시에서 읽힌다
        assert ("XB_a2-1_i3", "Amended", ("TermChanged", "TermRenamed"), None, "T_ad", None, None, "투자광고", "투자광고등", None, None) in got
        # 새로 생긴 요건에 값이 있으면 그것이 변경의 새 값이다(옛 값은 없다) — 그 요건을 이미 받는 내부 요건과 견줄 때 쓴다
        assert ("XB_a2-8b2_p2", "Added", ("DutyAdded",), "er_check", None, None, 1, None, None, "2027-07-01", "sc_PrivateFund") in got
        assert ("XS_a12_p4", "Added", ("DutyAdded",), "er_online", None, None, None, None, None, None, None) in got   # 값이 없는 의무
        assert len(got) == 14

    def test_what_a_new_unit_says_goes_to_the_change_layer(self, sample):
        """개정으로 새로 생긴 단위가 적은 관계 · 용어 · 맞춰 본 결과는 모두 변경 층이다(추론 밖 — 개정판을 올려도 추론을 다시 하지 않는다).

        새 항이 「제2항에 따른」 이라고 적은 근거, 새 호가 가리킨 조문, 새 정의와 그것을 이미 다른 이름으로 불러 온 내부 용어(`covered`).
        """
        f = sample.facts("sample")
        lay = {k: short(f, v) for k, v in f.layers().items()}
        new = {("d:XS_a12_p4", ":basedOn", "d:XS_a12_p2"), ("d:XS_a30_i4v2", ":cites", "d:XS_a20_p2"), ("d:XS_a12_p4", ":usesTerm", "d:T_online"),
               ("d:T_online", ":definedBy", "d:XS_a2_i7"), ("d:T_digital", ":adoptsTerm", "d:T_online"), ("d:ir_online", ":implementsRequirement", "d:er_online")}
        assert new <= lay["CHG"] and not new & (lay["REL"] | lay["LLM"])
        assert ("d:T_digital", ":definedBy", "d:G03_a5") in lay["REL"] and ("d:M02_n15", ":usesTerm", "d:T_digital") in lay["REL"]
        chg = {s: {(p, o) for s2, p, o in lay["CHG"] if s2 == s} for s, p, o in lay["CHG"] if p == ":changes"}
        added_term = next(v for v in chg.values() if (":changes", "d:XS_a2_i7") in v)
        assert (":affectsTerm", "d:T_online") in added_term
        added_duty = next(v for v in chg.values() if (":changes", "d:XB_a2-8b2_p2") in v)
        assert any(p == ":newValue" and o.startswith('"1"') for p, o in added_duty) and not any(p == ":oldValue" for p, _ in added_duty)

    def test_base_version_can_be_moved(self, sample):
        """기준 판을 1차 개정 뒤로 옮기면 1차 개정의 것은 구조 층에, 2차 개정만 변경 층에 든다."""
        f = sample.facts("sample", at={"XS": "2026-07-01"})
        lay = {k: short(f, v) for k, v in f.layers().items()}
        assert ("d:XS_a20b2", "rdf:type", ":Article") in lay["STR"] and ("d:XS_a20b2", ":appliesTo", "d:sc_Brokerage") in lay["REL"]
        assert not any(o == "d:rev_xs_1" for _, _, o in lay["CHG"])
        assert any(o == "d:rev_xs_2" for _, _, o in lay["CHG"])

    def test_changes_can_stop_at_a_version(self, sample):
        """개정판을 하나씩 올리는 시연: 1차 개정까지만 변경 층에 넣는다 — 2차 개정의 것은 아직 없다."""
        f = sample.facts("sample", upto={"XS": "2026-07-01", "XB": "2025-01-01"})
        chg = short(f, f.layers()["CHG"])
        revs = {o for _, p, o in chg if p == ":inRevision"}
        assert revs == {"d:rev_xs_1"}
        assert ("d:XS_a20b2", "rdf:type", ":Article") in chg and not any(s == "d:XS_a12_p4" for s, _, _ in chg)

    def test_record_spans_point_at_the_words(self, sample):
        for versions in sample.series.values():
            for d in versions:
                rec = sample.records(d)
                texts = {u["key"]: u["text"] for u in rec["units"]}
                for row in rec["links"]:
                    if row["span"]:
                        a, b = row["span"]
                        assert texts[row["src"]][a:b] == row["cited_as"], (d.path, row)
                for row in (*rec["reqs"], *rec["term_uses"]):
                    if row["span"]:
                        a, b = row["span"]
                        assert texts[row["unit"]][a:b] == row["text"], (d.path, row)
        g03 = sample.records(sample.doc("G03"))
        keep = next(r for r in g03["reqs"] if r["req"] == "ir_keep")
        assert keep["text"] == "10년간" and keep["by_rule"] and keep["implements"] == ["er_keep"]
        stale = next(r for r in sample.records(sample.doc("R01"))["links"] if r["dst"] == "XS_a30_i4")
        assert stale["cited_as"] == "제30조제4호" and stale["rel"] == "cites"

    def test_decoys_are_listed_for_the_extraction_check(self):
        c = corpus(ms("G1", "제1조(목적) 협회의 기준과 비슷한 말을 쓰지만 가리키는 것은 없다.\n@decoy 번호 없는 「기준」 — 관계가 아니다\n"))
        assert c.records(c.doc("G1"))["decoys"] == [{"unit": "G1_a1", "why": "번호 없는 「기준」 — 관계가 아니다"}]

    def test_what_may_be_read_either_way_stays_out_of_the_answers(self):
        """그렇게 볼 수도 있는 것은 정답에 넣지 않고, 추출의 품질을 잴 때 맞았다고도 틀렸다고도 세지 않게 따로 준다."""
        out = ms("X1", "제1조(원칙) 회사는 정직하게 한다.\n", kind="SROStandard")
        body = "제1조(목적) 이 지침은 원칙을 정한다.\n@maybe implements X1.a1\n@maybe topic t_1\n@maybe role R_1\n"
        c = corpus(out, ms("G1", body))
        assert c.records(c.doc("G1"))["maybes"] == [{"unit": "G1_a1", "kind": "implements", "to": "X1_a1"}, {"unit": "G1_a1", "kind": "topic", "to": "t_1"},
                                                    {"unit": "G1_a1", "kind": "role", "to": "R_1"}]
        assert c.facts("t").layers() == corpus(out, ms("G1", body.split("@")[0])).facts("t").layers()

    def test_a_new_duty_may_be_held_by_a_provision_of_ours(self):
        """내부 문서를 쓸 때는 없던 의무라 새 의무 쪽에 적는다."""
        old, new = "제1조(원칙) 회사는 정직하게 한다.\n", "제2조(점검) 회사는 광고를 점검하여야 한다.\n@maybe covered G1.a1\n"
        second = ms("X1", old + new, version="2026-01-01", kind="SROStandard", extra='[revision]\nkey = "r1"')
        c = corpus(ms("X1", old, kind="SROStandard"), second, ms("G1", "제1조(목적) 글.\n", version="2025-06-01"))
        assert c.records(c.doc("X1", "2026-01-01"))["maybes"] == [{"unit": "X1_a2", "kind": "covered", "to": "G1_a1"}]

    def test_a_maybe_that_points_nowhere_is_an_error(self):
        shape = errors_of(ms("G1", "제1조(목적) 글.\n@maybe scope sc_A\n@maybe role\n"))                       # 종류나 대상이 빠졌다
        assert len(shape) == 2 and all("@maybe" in e for e in shape)
        where = errors_of(ms("G1", "제1조(목적) 글.\n@maybe topic t_9\n@maybe implements G1.a9\n"))            # 사전에도 문서에도 없는 이름이다
        assert len(where) == 2 and any("t_9" in e for e in where) and any("a9" in e for e in where)


# ── ② 줄 읽기 ────────────────────────────────────────────────────────────────
class TestParse:
    def test_units_addresses_and_kinds(self):
        d = M.parse(ms("G1", "# 제1장 총칙\n제1조(목적) 이 지침은 예시다.\n제2조(정의) ① 첫 항이다.\n② 둘째 항이다.\n1. 첫 호\n가. 첫 목\n1) 첫 세목\n"
                             "제2조의2(가지) 가지번호다.\n부칙 <2026. 10. 15.>\n제1조(시행일) 이 지침은 공포한 날부터 시행한다.\n[별표 1] 기준표\n표의 글이다.\n"))
        got = [(u.addr, u.kind, u.num) for u in d.all_units]
        assert got == [("a1", "Article", "제1조"), ("a2", "Article", "제2조"), ("a2_p1", "Paragraph", "제1항"), ("a2_p2", "Paragraph", "제2항"),
                       ("a2_p2_i1", "Item", "제1호"), ("a2_p2_i1_s1", "SubItem", "가목"), ("a2_p2_i1_s1_t1", "SubSubItem", "1)"),
                       ("a2b2", "Article", "제2조의2"), ("ad20261015", "Addendum", "부칙"), ("ad20261015_a1", "Article", "제1조"),
                       ("xt1", "Annex", "별표 1")]
        assert d.by_addr["a1"].chapter == "제1장 총칙" and d.by_addr["a2"].title == "정의"
        assert M.cite_label(d.by_addr["a2_p2_i1_s1"]) == "제2조제2항제1호가목"
        assert M.cite_label(d.by_addr["ad20261015_a1"]) == "부칙 제1조" and M.cite_label(d.by_addr["xt1"]) == "별표 1"
        assert M.unit_label(d, d.by_addr["a2"]) == "G1 제2조(정의)" and M.unit_label(d, d.by_addr["a2_p2_i1"]) == "G1 제2조 제2항 제1호"

    def test_part_chapter_section_subsection(self):
        """머리의 수준은 글에서 읽는다(「제n편 · 장 · 절 · 관」) — 단위가 아니라 조의 속성이고, 윗수준이 바뀌면 아랫수준은 비운다."""
        d = M.parse(ms("G1", "# 제1편 총칙\n# 제1장 통칙\n제1조(목적) 글.\n# 제2장 조직\n# 제1절 위원회\n# 제1관 구성\n제2조(구성) ① 글.\n# 제2관 운영\n"
                             "제3조(운영) 글.\n# 제2편 업무\n제4조(업무) 글.\n# 붙임\n## 서식\n제5조(서식) 글.\n"))
        a = d.by_addr
        assert (a["a1"].part, a["a1"].chapter, a["a1"].section, a["a1"].subsection) == ("제1편 총칙", "제1장 통칙", "", "")
        assert (a["a2"].part, a["a2"].chapter, a["a2"].section, a["a2"].subsection) == ("제1편 총칙", "제2장 조직", "제1절 위원회", "제1관 구성")
        assert a["a2_p1"].subsection == "제1관 구성"                                  # 아랫단위는 조의 것을 따른다
        assert (a["a3"].section, a["a3"].subsection) == ("제1절 위원회", "제2관 운영")
        assert (a["a4"].part, a["a4"].chapter, a["a4"].section, a["a4"].subsection) == ("제2편 업무", "", "", "")
        assert (a["a5"].chapter, a["a5"].section) == ("붙임", "서식")                  # 그 꼴이 아닌 머리는 # = 장, ## = 절
        text = M.Corpus(SPACE, [d]).text(d)
        assert "\n제1편 총칙\n\n제1장 통칙\n\n제1조(목적) 글.\n" in text and "\n제1절 위원회\n\n제1관 구성\n\n제2조(구성)" in text
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", "### 알 수 없는 머리\n제1조(목적) 글.\n"))
        assert "머리의 수준을 알 수 없습니다" in e.value.errors[0]

    def test_addendum_dates_make_eight_digit_names(self):
        """부칙의 자리 이름은 날짜 여덟 자리다 — 「2026.9.10」 과 「2026. 10. 15.」 가 차례대로 놓인다. 부칙이 여럿이면 이름표에 날짜까지 적는다."""
        d = M.parse(ms("G1", "제1조(목적) 글.\n부칙 <2026.9.10>\n제1조(시행일) 하나.\n부칙 <2026. 10. 15.>\n제1조(시행일) 둘.\n제2조(경과조치) 셋.\n"))
        assert [u.addr for u in d.all_units] == ["a1", "ad20260910", "ad20260910_a1", "ad20261015", "ad20261015_a1", "ad20261015_a2"]
        assert M.unit_label(d, d.by_addr["ad20260910_a1"]) == "G1 부칙 <2026.9.10> 제1조(시행일)"
        assert M.unit_label(d, d.by_addr["ad20261015_a2"]) == "G1 부칙 <2026. 10. 15.> 제2조(경과조치)"
        one = M.parse(ms("G1", "제1조(목적) 글.\n부칙 <2026.9.10>\n제1조(시행일) 하나.\n"))
        assert M.unit_label(one, one.by_addr["ad20260910_a1"]) == "G1 부칙 제1조(시행일)"     # 하나뿐이면 날짜 없이

    def test_decimal_numbering(self):
        d = M.parse(ms("M1", "1. [목적]\n이 매뉴얼은 예시다.\n2. [절차]\n2.1 첫 단계다.\n2.1.1 더 잘게 나눈 단계다.\n- 글머리표 하나\n- 글머리표 둘\n2.2 둘째 단계다.\n",
                       kind="InternalManual", extra='numbering = "decimal"'))
        got = [(u.addr, u.kind) for u in d.all_units]
        assert got == [("n1", "Article"), ("n2", "Article"), ("n2-1", "Paragraph"), ("n2-1-1", "Item"), ("n2-1-1_u1", "SubItem"),
                       ("n2-1-1_u2", "SubItem"), ("n2-2", "Paragraph")]
        assert d.by_addr["n2-1"].parent is d.by_addr["n2"]
        assert M.cite_label(d.by_addr["n2"]) == "2." and M.cite_label(d.by_addr["n2-1-1"]) == "2.1.1"
        assert M.cite_label(d.by_addr["n2-1-1_u2"]) == "2.1.1"                     # 글머리표는 윗단위의 번호로 가리킨다
        assert M.unit_label(d, d.by_addr["n2"]) == "M1 2.(절차)" and M.unit_label(d, d.by_addr["n2-1"]) == "M1 2.1"

    def test_continuation_lines_join_the_unit(self):
        d = M.parse(ms("G1", "제1조(목적) 첫 줄이고\n둘째 줄이 이어진다.\n"))
        assert d.by_addr["a1"].raw == "첫 줄이고 둘째 줄이 이어진다."

    def test_skipped_number_is_an_error_unless_partial(self):
        body = "제1조(목적) 하나.\n제3조(셋) 셋.\n"
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", body))
        assert "번호를 건너뛰었습니다" in e.value.errors[0]
        assert [u.addr for u in M.parse(ms("G1", body, partial=True)).all_units] == ["a1", "a3"]
        with pytest.raises(M.ManuscriptError) as e:      # 줄어드는 번호는 일부만 실은 문서에서도 잘못이다
            M.parse(ms("G1", "제3조(셋) 셋.\n제1조(하나) 하나.\n", partial=True))
        assert "차례대로가 아닙니다" in e.value.errors[0]

    def test_hyphen_and_branch_numbers_follow(self):
        d = M.parse(ms("X1", "제2-1조(하나) 글.\n제2-2조(둘) 글.\n제2-2조의2(가지) 글.\n제3-1조(다음 장) 글.\n", kind="SROStandard"))
        assert [u.addr for u in d.all_units] == ["a2-1", "a2-2", "a2-2b2", "a3-1"]

    def test_errors_are_collected_together(self):
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", "머리 없는 글\n① 조 없는 항\n제1조(목적) {{cite a2 basedOn}} {{foo bar}}\n@모름 값\n제1조(겹침) 글.\n"))
        text = "\n".join(e.value.errors)
        for want in ("어느 단위의 글인지", "항이 붙을 조가 없습니다", "`대상 → 관계` 꼴", "모르는 표시", "모르는 머리 표시", "차례대로가 아닙니다"):
            assert want in text, want

    def test_control_characters_are_refused(self):
        """받은 글의 깨진 글자(제어 문자)는 보이지 않는데 PDF 에서 뽑은 글과 어긋나게 만든다 — 줄 번호와 함께 한 번에 알린다."""
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", "제1조(목적) 점검\x9e평가를 한다.\n제2조(둘) 글\x0b이다.\n"), "g1.txt")
        assert len(e.value.errors) == 2 and all("제어 문자가 있습니다" in x for x in e.value.errors)
        assert "U+009E" in e.value.errors[0] and "U+000B" in e.value.errors[1]
        assert e.value.errors[0].startswith("g1.txt:11 ") and e.value.errors[1].startswith("g1.txt:12 ")      # 머리말 열 줄 뒤의 첫 줄과 둘째 줄
        M.parse(ms("G1", "제1조(목적) 탭\t과 줄바꿈은 된다.\r\n"))

    def test_front_matter_is_checked(self):
        with pytest.raises(M.ManuscriptError) as e:
            M.parse('+++\ncode = "g1"\ntitle = "x"\nkind = "Nope"\nversion = "1"\nwhat = 1\n+++\n제1조(목적) 글.\n')
        text = "\n".join(e.value.errors)
        assert "문서 코드는" in text and "모르는 문서 종류" in text and "모르는 항목" in text
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", "제1조(목적) 글.\n").replace('owner = "U_1"\n', ""))
        assert "소관 부서" in e.value.errors[0]

    def test_tombstone_stays_in_text_but_not_in_units(self):
        d = M.parse(ms("G1", "제1조(목적) 글.\n제2조 삭제 <2026. 1. 1.>\n제3조(셋) 다음 각 호와 같다.\n1. 삭제\n2. 남은 호\n"))
        assert [u.addr for u in d.all_units] == ["a1", "a2", "a3", "a3_i1", "a3_i2"]
        assert [u.addr for u in d.units] == ["a1", "a3", "a3_i2"]


# ── ③ 표시 ───────────────────────────────────────────────────────────────────
class TestMarks:
    def test_cite_words_are_generated_from_the_target(self):
        c = corpus(ms("X1", "제1조(하나) ① 첫 항.\n② 둘째 항.\n제2조(둘) 글.\n제3조(셋) 글.\n", kind="SROStandard"),
                   ms("G1", "제1조(목적) ① {{cite a1.p2 → cites}}과 {{cite a2 → exceptionTo}}와 {{cite X1.a1.p2 → basedOn}}을 본다.\n"
                            "② {{cite X1.a1..a3 → basedOn}}와 {{cite X1.a1,X1.a3 → cites}} 그리고 {{cite X1 → citesDocument}}.\n제2조(둘) 글.\n"))
        d = c.doc("G1")
        assert d.by_addr["a1_p1"].text == "제2항과 제2조와 제1조제2항을 본다."        # 같은 조 안은 조를 뺀다 · 다른 문서는 온전한 번호
        assert d.by_addr["a1_p2"].text == "제1조부터 제3조까지와 제1조 및 제3조 그리고 「X1 문서(예시)」."
        f = short(c.facts("t"), c.facts("t").layers()["REL"])
        assert {("d:G1_a1_p2", ":basedOn", f"d:X1_a{k}") for k in (1, 2, 3)} <= f
        assert ("d:G1_a1_p2", ":citesDocument", "d:X1") in f and ("d:G1_a1_p1", ":exceptionTo", "d:G1_a2") in f

    def test_written_words_must_carry_the_number(self):
        x1 = ms("X1", "제1조(하나) ① 첫 항.\n② 둘째 항.\n", kind="SROStandard")
        errs = errors_of(x1, ms("G1", "제1조(목적) {{cite X1.a1.p2 → basedOn|제1조제3항}}에 따른다.\n"))
        assert len(errs) == 1 and "인용 문구에 대상의 번호" in errs[0]
        c = corpus(x1, ms("G1", "제1조(목적) {{cite X1.a1.p2 → basedOn stale|제1조제3항}}과 {{cite X1.a1.p1 → cites free|위 기준의 첫 항}}에 따른다.\n"))
        assert c.doc("G1").by_addr["a1"].text == "제1조제3항과 위 기준의 첫 항에 따른다."
        rec = c.records(c.doc("G1"))["links"]
        assert [r["flags"] for r in rec] == [["stale"], ["free"]]

    def test_missing_targets_and_names(self):
        errs = errors_of(ms("G1", "제1조(목적) {{cite a9 → cites}} {{cite Z9.a1 → cites}} {{term T_none|낱말}} {{role R_none}} {{scope sc_none|범위}} "
                                  "{{req q1 Deadline AtMost 3 Day implements q_none|3일 이내}}\n@topic t_none\n"))
        text = "\n".join(errs)
        for want in ("가리키는 자리가", "묶음에 없는 문서", "정의되지 않은 용어", "설정에 없는 역할", "설정에 없는 범위", "묶음에 없는 요건", "설정에 없는 주제"):
            assert want in text, want

    def test_requirement_value_must_be_in_the_words(self):
        errs = errors_of(ms("G1", "제1조(목적) {{req q1 Deadline AtMost 3 Day|닷새 이내}}에 낸다.\n"))
        assert "값 3 이 문구에 없습니다" in errs[0]
        errs = errors_of(ms("G1", "제1조(목적) {{req q1 Deadline AtMost 3 Day|30일 이내}}에 낸다.\n"))        # 다른 숫자의 일부로는 치지 않는다
        assert "값 3 이 문구에 없습니다" in errs[0]
        corpus(ms("G1", "제1조(목적) {{req q1 Limit AtMost 0.5 Percent|100분의 0.5 이하}}로 하고 {{req q2 Deadline AtMost 3 Day|3. 31.까지 또는 3일 이내}}에 낸다.\n"))
        c = corpus(ms("G1", "제1조(목적) {{req q1 Frequency AtLeast 4 PerYear implicit|분기마다}} 점검하고 {{req q2 Limit AtMost 1000000 KRW|1,000,000원 이하}}로 한다.\n"
                            "@req q3 Duty label \"글에 문구가 없는 요건\"\n"))
        f = c.facts("t")
        att = short(f, f.layers()["ATT"])
        assert ("d:q1", ":paramValue", O.num(4)) in att and ("d:q2", ":paramValue", O.num(1000000)) in att
        assert c.records(c.doc("G1"))["reqs"][2]["span"] is None

    def test_hidden_relations_default_to_their_layer(self):
        c = corpus(ms("X1", "제1조(하나) 글.\n", kind="SROStandard"),
                   ms("G1", "제1조(목적) 글.\n@implements X1.a1\n@rel basedOn X1.a1 LLM\n@role R_1\n@scope sc_A\n제2조(둘) {{cite X1.a1 → basedOn free LLM|관계 규정}}에 따른다.\n"))
        f = c.facts("t")
        llm, rel = short(f, f.layers()["LLM"]), short(f, f.layers()["REL"])
        assert {("d:G1_a1", ":implements", "d:X1_a1"), ("d:G1_a1", ":basedOn", "d:X1_a1"), ("d:G1_a2", ":basedOn", "d:X1_a1")} <= llm
        assert {("d:G1_a1", ":responsibleRole", "d:R_1"), ("d:G1_a1", ":appliesTo", "d:sc_A")} <= rel
        with pytest.raises(M.ManuscriptError) as e:
            M.parse(ms("G1", "제1조(목적) 글.\n@rel usesTerm T_1\n@rel within a1\n"))
        assert len(e.value.errors) == 2

    def test_same_fact_in_both_relation_layers_is_refused(self):
        c = corpus(ms("X1", "제1조(하나) 글.\n", kind="SROStandard"), ms("G1", "제1조(목적) {{cite X1.a1 → basedOn}}에 따른다.\n@rel basedOn X1.a1 LLM\n"))
        with pytest.raises(M.ManuscriptError) as e:
            c.facts("t")
        assert "관계(규칙)와 관계(LLM) 층에 함께" in e.value.errors[0]

    def test_terms_definitions_and_unmarked_uses(self):
        x1 = ms("X1", "제1조(정의) \"{{def T_a alias \"갑\"|가나다}}\"란 예시다.\n", kind="SROStandard")
        g1 = ms("G1", "제1조(목적) 이 지침에서 {{term T_a|가나다}}를 쓴다.\n제2조(둘) 가나다와 갑을 표시 없이 적었다.\n", extra='terms_from = ["X1"]')
        c = corpus(x1, g1)
        assert len(c.warnings) == 2 and all("표시되지 않은 용어" in w and "제2조" in w for w in c.warnings)
        f = c.facts("t")
        assert ("d:G1_a1", ":usesTerm", "d:T_a") in short(f, f.layers()["REL"])
        assert corpus(x1, g1.replace('terms_from = ["X1"]', "")).warnings == []      # 그 문서의 용어를 받아 쓴다고 적지 않았으면 보지 않는다
        errs = errors_of(x1, ms("G1", "제1조(정의) \"{{def T_a|다른 뜻}}\"이란 겹친다.\n"))
        assert "같은 용어 이름이 다른 문서" in errs[0]

    def test_definition_valid_only_in_its_article(self):
        c = corpus(ms("G1", "제1조(정의) 이 조에서 \"{{def T_x valid article|이 조의 말}}\"이란 예시다.\n제2조(둘) 이 조의 말을 적어도 그 용어가 아니다.\n"))
        assert c.warnings == []

    def test_definition_valid_in_its_chapter(self):
        """「이 장에서 …이라 한다」 — 그 장 안에서 표시 없이 적으면 알리고, 다른 장에서는 같은 낱말이어도 그 용어가 아니다."""
        body = ("# 제1장 하나\n제1조(정의) 이 장에서 \"{{def T_x valid chapter|장의 말}}\"이란 예시다.\n제2조(둘) 장의 말을 표시 없이 적었다.\n"
                "# 제2장 둘\n제3조(셋) 장의 말을 적어도 그 용어가 아니다.\n")
        c = corpus(ms("G1", body))
        assert len(c.warnings) == 1 and "표시되지 않은 용어" in c.warnings[0] and "제2조" in c.warnings[0]

    def test_names_in_quotes_are_not_uses_of_a_term(self):
        """문서 · 별표 · 서식의 이름처럼 따옴표로 묶어 적은 것 안의 낱말은 그 용어를 쓴 것이 아니다(「가나다 심의 지침」 의 「가나다」)."""
        x1 = ms("X1", "제1조(정의) \"{{def T_a|가나다}}\"란 예시다.\n", kind="SROStandard")
        body = ("제1조(목적) 「가나다 심의 지침」과 \"가나다 관리대장\", “가나다 점검표”는 이름일 뿐이다.\n"
                "제2조(둘) 가나다를 표시 없이 적었다.\n")
        c = corpus(x1, ms("G1", body, extra='terms_from = ["X1"]'))
        assert len(c.warnings) == 1 and "제2조" in c.warnings[0]


# ── ④ 판을 잇는다 ────────────────────────────────────────────────────────────
V1 = ms("X1", "제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n", kind="SROStandard")


def v2(body: str, version: str = "2026-01-01", key: str = "r1") -> str:
    return ms("X1", body, kind="SROStandard", version=version, extra=f'[revision]\nkey = "{key}"\neffective = "{version}"')


class TestVersions:
    def test_identity_does_not_follow_the_number(self):
        # 조에 붙이는 머리 표시는 조의 머리를 한 줄로 따로 적고 그 아래에 둔다(같은 줄에 ① 이 있으면 그 항에 붙는다)
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n@aspect DutyAdded\n제3조(둘)\n@was a2\n① 둘의 첫 항.\n② 둘의 둘째 항.\n제4조(셋) 셋.\n@was a3\n"))
        new = c.doc("X1", "2026-01-01")
        assert {u.addr: u.key for u in new.units} == {"a1": "a1", "a2": "a2v2", "a3": "a2", "a3_p1": "a2_p1", "a3_p2": "a2_p2", "a4": "a3"}
        got = {(ch.unit, ch.change_type, ch.old_label, ch.new_label) for ch in c.changes("X1", "2026-01-01")}
        assert got == {("X1_a2v2", "Added", None, None), ("X1_a2", "Renumbered", "제2조", "제3조"), ("X1_a2_p1", "Renumbered", "제2조제1항", "제3조제1항"),
                       ("X1_a2_p2", "Renumbered", "제2조제2항", "제3조제2항"), ("X1_a3", "Renumbered", "제3조", "제4조")}

    def test_cite_resolves_to_the_number_of_its_time(self):
        """내부 문서는 옛 판의 번호로 적었다 — 외부가 번호를 옮겨도 같은 조문을 가리킨다. 뒤에 쓴 문서는 새 번호로 적는다."""
        new = v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n@aspect DutyAdded\n제3조(둘)\n@was a2\n① 둘의 첫 항.\n② 둘의 둘째 항.\n제4조(셋) 셋.\n@was a3\n")
        old_doc = ms("G1", "제1조(목적) {{cite X1.a3 → basedOn}}에 따른다.\n", version="2025-06-01")
        new_doc = ms("G2", "제1조(목적) {{cite X1.a4 → basedOn}}에 따른다.\n", version="2026-06-01")
        c = corpus(V1, new, old_doc, new_doc)
        f = c.facts("t")
        rel = short(f, f.layers()["REL"])
        assert ("d:G1_a1", ":basedOn", "d:X1_a3") in rel and ("d:G2_a1", ":basedOn", "d:X1_a3") in rel
        assert c.doc("G1").by_addr["a1"].text == "제3조에 따른다." and c.doc("G2").by_addr["a1"].text == "제4조에 따른다."

    def test_amended_needs_an_aspect_unless_marks_tell(self):
        errs = []
        with pytest.raises(M.ManuscriptError) as e:
            corpus(V1, v2("제1조(하나) 하나를 고쳤다.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n")).changes("X1", "2026-01-01")
        errs = e.value.errors
        assert len(errs) == 1 and "변경의 성격을 적어야 합니다" in errs[0]
        c = corpus(V1, v2("제1조(하나) 하나를 고쳤다.\n@aspect WordingOnly\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n@aspect WordingOnly\n"))
        with pytest.raises(M.ManuscriptError) as e:      # 글이 그대로인데 성격을 적었다
            c.changes("X1", "2026-01-01")
        assert "글이 바뀌지 않은 단위" in e.value.errors[0]

    def test_renumbered_and_amended_make_two_changes(self):
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제2조의2(셋) 셋을 고쳤다.\n@was a3\n@aspect WordingOnly\n"))
        got = sorted((ch.change_type, ch.aspects) for ch in c.changes("X1", "2026-01-01"))
        assert got == [("Amended", ("WordingOnly",)), ("Renumbered", ())]

    def test_third_version_keeps_names(self):
        second = v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n@aspect DutyAdded\n제3조(둘)\n@was a2\n① 둘의 첫 항.\n② 둘의 둘째 항.\n제4조(셋) 셋.\n@was a3\n")
        third = v2("제1조(하나) 하나.\n제2조(또 새 조) 또 들어왔다.\n@aspect DutyAdded\n제3조(새 조) 새로 들어왔다.\n@was a2\n제4조(둘)\n@was a3\n① 둘의 첫 항.\n"
                   "② 둘의 둘째 항.\n제5조(셋) 셋.\n@was a4\n", version="2027-01-01", key="r2")
        c = corpus(V1, second, third)
        assert {u.addr: u.key for u in c.doc("X1", "2027-01-01").units} == {"a1": "a1", "a2": "a2v3", "a3": "a2v2", "a4": "a2", "a4_p1": "a2_p1",
                                                                                 "a4_p2": "a2_p2", "a5": "a3"}

    def test_first_version_takes_no_revision_marks(self):
        errs = errors_of(ms("G1", "제1조(목적) 글.\n@was a2\n@aspect WordingOnly\n"))
        assert "첫 판에는" in errs[0]
        errs = errors_of(V1, ms("X1", "제1조(하나) 하나.\n", kind="SROStandard", version="2026-01-01", partial=True))
        assert "[revision] key" in errs[0]

    def test_moved_unit_can_gain_and_reorder_children(self):
        """번호가 옮겨진 조에 새 항이 끼어들었다: 옛 제2항은 제3항이 되고(@was), 그 자리의 새 제2항과 맨 끝의 새 제4항은 새 단위다."""
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n@aspect DutyAdded\n제3조(둘)\n@was a2\n① 둘의 첫 항.\n② 끼어든 항.\n@aspect DutyAdded\n"
                          "③ 둘의 둘째 항.\n@was a2.p2\n④ 맨 끝의 새 항.\n@aspect DutyAdded\n제4조(셋) 셋.\n@was a3\n"))
        new = c.doc("X1", "2026-01-01")
        assert {u.addr: u.key for u in new.units} == {"a1": "a1", "a2": "a2v2", "a3": "a2", "a3_p1": "a2_p1", "a3_p2": "a2_p2v2", "a3_p3": "a2_p2",
                                                      "a3_p4": "a2_p4", "a4": "a3"}
        got = {(ch.unit, ch.change_type) for ch in c.changes("X1", "2026-01-01")}
        assert got == {("X1_a2v2", "Added"), ("X1_a2", "Renumbered"), ("X1_a2_p1", "Renumbered"), ("X1_a2_p2v2", "Added"), ("X1_a2_p2", "Renumbered"),
                       ("X1_a2_p4", "Added"), ("X1_a3", "Renumbered")}

    def test_new_unit_at_an_old_address(self):
        """옛 제2조를 버리고 그 번호에 전혀 다른 조를 썼다(@new) — 아랫자리가 같아도 옛 조의 항이 아니다."""
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(전혀 다른 조)\n@new\n① 새 조의 첫 항.\n제3조(셋) 셋.\n"))
        assert {u.addr: u.key for u in c.doc("X1", "2026-01-01").units} == {"a1": "a1", "a2": "a2v2", "a2_p1": "a2v2_p1", "a3": "a3"}
        got = {(ch.unit, ch.change_type) for ch in c.changes("X1", "2026-01-01")}
        assert got == {("X1_a2v2", "Added"), ("X1_a2v2_p1", "Added"), ("X1_a2", "Repealed"), ("X1_a2_p1", "Repealed"), ("X1_a2_p2", "Repealed")}
        errs = errors_of(V1, v2("제1조(하나) 하나.\n제2조(둘)\n@new\n@was a3\n① 첫 항.\n"))
        assert any("함께 적을 수 없습니다" in e for e in errs)

    def test_forgotten_was_is_noticed_by_the_title(self):
        with pytest.raises(M.ManuscriptError):      # 글이 바뀐 것으로 읽혀 성격을 적으라고 한다 — 그 전에 경고도 남는다
            corpus(V1, v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n제3조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제4조(셋) 셋.\n")).changes("X1", "2026-01-01")
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(새 조) 새로 들어왔다.\n제3조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제4조(셋) 셋.\n"))
        assert sum("@was 를 적으세요" in w for w in c.warnings) == 2          # 제3조(둘) · 제4조(셋)

    def test_two_units_cannot_claim_one_old_place(self):
        errs = errors_of(V1, v2("제1조(하나) 하나.\n제2조(둘)\n@was a3\n① 첫 항.\n제3조(셋) 셋.\n@was a3\n"))
        assert "두 단위가 앞 판의 같은 자리" in errs[0]

    def test_was_must_point_at_the_previous_version(self):
        errs = errors_of(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n제4조(넷) 넷.\n@was a9\n"))
        assert "@was 가 가리키는 자리가 앞 판" in errs[0]

    def test_new_scope_in_an_old_unit_goes_to_the_change_layer(self):
        c = corpus(V1, v2("제1조(하나) {{scope sc_B|나 업무를 하는 회사}}에만 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n"))
        assert [(x.unit, x.aspects) for x in c.changes("X1", "2026-01-01")] == [("X1_a1", ("ScopeChanged",))]
        f = c.facts("t")
        assert ("d:X1_a1", ":appliesTo", "d:sc_B") in short(f, f.layers()["CHG"])       # 바뀐 뒤의 범위 — 「해당 없음」 을 가리는 데 쓴다

    def test_written_aspect_replaces_what_the_marks_tell_and_says_so(self):
        first = ms("X1", "제1조(하나) {{req q1 Deadline AtMost 3 Day|3일 이내}}에 한다.\n", kind="SROStandard")
        c = corpus(first, v2("제1조(하나) {{req q1 Deadline AtMost 5 Day|5일 이내}}에 하여야 한다.\n@aspect DutyStrengthened\n"))
        ch = c.changes("X1", "2026-01-01")
        assert [(x.aspects, x.requirement, x.old_value, x.new_value) for x in ch] == [(("DutyStrengthened",), "q1", None, None)]
        assert len(c.warnings) == 1 and "ValueChanged" in c.warnings[0]
        c = corpus(first, v2("제1조(하나) {{req q1 Deadline AtMost 5 Day|5일 이내}}에 하여야 한다.\n@aspect ValueChanged DutyStrengthened\n"))
        ch = c.changes("X1", "2026-01-01")
        assert [(x.aspects, x.requirement, x.old_value, x.new_value) for x in ch] == [(("ValueChanged", "DutyStrengthened"), "q1", 3, 5)]
        assert c.warnings == [] and c.changes("X1", "2026-01-01") is ch                    # 변경은 한 번만 만든다

    def test_new_decimal_unit_is_named_after_its_parent(self):
        head = 'numbering = "decimal"'
        first = ms("M1", "1. [하나]\n1.1 첫 단계.\n2. [둘]\n2.1 둘의 첫 단계.\n", kind="InternalManual", extra=head)
        second = ms("M1", "1. [하나]\n1.1 첫 단계.\n2. [새 절]\n새로 들어왔다.\n@aspect DutyAdded\n3. [둘]\n@was n2\n3.1 둘의 첫 단계.\n3.2 새 단계.\n@aspect DutyAdded\n",
                    kind="InternalManual", version="2026-01-01", extra=head + '\n[revision]\nkey = "r1"')
        c = corpus(first, second)
        assert {u.addr: u.key for u in c.doc("M1", "2026-01-01").units} == {"n1": "n1", "n1-1": "n1-1", "n2": "n2v2", "n3": "n2", "n3-1": "n2-1",
                                                                                "n3-2": "n2-2"}

    def test_new_requirement_in_an_old_unit_goes_to_the_change_layer(self):
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항은 {{req q_new Deadline AtMost 5 Day|5일 이내}}로 한다.\n제3조(셋) 셋.\n"))
        ch = c.changes("X1", "2026-01-01")
        assert [(x.unit, x.aspects, x.requirement) for x in ch] == [("X1_a2_p2", ("DutyAdded",), "q_new")]
        f = c.facts("t")
        assert ("d:q_new", ":statedIn", "d:X1_a2_p2") in short(f, f.layers()["CHG"])
        assert not any(s == "d:q_new" for s, _, _ in short(f, f.layers()["REL"]))
        assert (ch[0].old_value, ch[0].new_value) == (None, 5)          # 새 요건의 값이 변경의 새 값이다 — 받는 내부 요건과 견줄 때 쓴다

    def test_new_relation_in_an_amended_unit_goes_to_the_change_layer(self):
        """있던 단위를 고치며 새로 적은 관계는 변경 층에 가고, 그 대상이 변경에 실린다 — 그 대상에 기대던 조문을 함께 보게 하는 재료다."""
        old = ms("X1", "제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② {{cite a1 → cites}}를 따른다.\n제3조(셋) 셋.\n", kind="SROStandard")
        new = v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② {{cite a1 → cites}}를 따르되 {{cite a3 → exceptionTo}}에도 불구하고 달리 정할 수 있다.\n"
                 "@aspect DutyStrengthened\n제3조(셋) 셋.\n제4조(넷) {{cite a2.p2 → basedOn}}에 따른 새 조다.\n@aspect DutyAdded\n")
        c = corpus(old, new)
        got = {x.unit: (x.change_type, x.refers) for x in c.changes("X1", "2026-01-01")}
        assert got == {"X1_a2_p2": ("Amended", ("X1_a3",)), "X1_a4": ("Added", ("X1_a2_p2",))}      # 그대로인 인용(제1조)은 새로 적힌 것이 아니다
        f = c.facts("t")
        chg, rel = short(f, f.layers()["CHG"]), short(f, f.layers()["REL"])
        assert ("d:X1_a2_p2", ":exceptionTo", "d:X1_a3") in chg and ("d:X1_a2_p2", ":cites", "d:X1_a1") not in chg
        assert ("d:X1_a2_p2", ":cites", "d:X1_a1") in rel and not [t for t in rel if t[1] == ":exceptionTo"]
        assert ("d:X1_a4", ":basedOn", "d:X1_a2_p2") in chg and c.warnings == []
        refers = {(s, o) for s, p, o in chg if p == ":newlyRefersTo"}
        assert {o for _, o in refers} == {"d:X1_a3", "d:X1_a2_p2"} and len(refers) == 2          # 변경마다 그 변경이 적은 것만
        # 글만 바뀌고 인용은 그대로면 새로 적힌 관계가 없다
        same = corpus(old, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② {{cite a1 → cites}}를 반드시 따른다.\n@aspect WordingOnly\n제3조(셋) 셋.\n"))
        fs = same.facts("t")
        assert [x.refers for x in same.changes("X1", "2026-01-01")] == [()]
        assert not [t for t in short(fs, fs.layers()["CHG"]) if t[1] in (":cites", ":newlyRefersTo")]

    def test_a_relation_belongs_to_the_change_that_wrote_it(self):
        """한 묶음에 개정이 둘 — 앞 개정에서 새로 생기며 관계를 적은 단위를 뒤 개정이 다시 고쳐도, 관계마다 그것을 적은 변경에만 실린다.

        관계는 단위에 붙어 변경 층에 있다. 단위에 붙은 사실만으로 물으면 두 관계가 두 변경 모두에 실린다(넷) — 변경이 직접 가리켜서 둘이다.
        """
        old = ms("X1", "제1조(하나) 하나.\n제2조(둘) 둘.\n", kind="SROStandard")
        r1 = v2("제1조(하나) 하나.\n제2조(둘) 둘.\n제3조(셋) {{cite a1 → basedOn}}에 따른 새 조다.\n@aspect DutyAdded\n")
        r2 = v2("제1조(하나) 하나.\n제2조(둘) 둘.\n제3조(셋) {{cite a1 → basedOn}}에 따른 새 조이며 {{cite a2 → exceptionTo}}에도 불구하고 적용한다.\n"
                "@aspect DutyStrengthened\n", version="2027-01-01", key="r2")
        c = corpus(old, r1, r2)
        assert [(x.unit, x.change_type, x.refers) for x in c.changes("X1", "2026-01-01")] == [("X1_a3", "Added", ("X1_a1",))]
        assert [(x.unit, x.change_type, x.refers) for x in c.changes("X1", "2027-01-01")] == [("X1_a3", "Amended", ("X1_a2",))]
        f = c.facts("t")
        chg = short(f, f.layers()["CHG"])
        written = {(p, o) for s, p, o in chg if s == "d:X1_a3" and p in (":basedOn", ":exceptionTo")}
        assert written == {(":basedOn", "d:X1_a1"), (":exceptionTo", "d:X1_a2")}                  # 두 관계 모두 그 단위에 붙어 있다
        events = {s for s, p, o in chg if p == ":changes" and o == "d:X1_a3"}
        assert events == {"d:r1_c1", "d:r2_c1"} and len(events) * len(written) == 4               # 단위로만 이으면 넷
        assert {(s, o) for s, p, o in chg if p == ":newlyRefersTo"} == {("d:r1_c1", "d:X1_a1"), ("d:r2_c1", "d:X1_a2")}

    def test_hidden_relation_added_without_a_text_change_is_reported(self):
        """글은 그대로인데 숨은 관계 표시만 늘었다 — 변경이 아니므로 적지 않고 알린다."""
        old = ms("X1", "제1조(하나) 하나.\n제2조(둘) 둘.\n", kind="SROStandard")
        c = corpus(old, v2("제1조(하나) 하나.\n제2조(둘) 둘.\n@rel exceptionTo a1\n"))
        f = c.facts("t")
        assert c.changes("X1", "2026-01-01") == [] and not [t for t in short(f, f.layers()["CHG"]) if t[1] == ":exceptionTo"]
        assert len(c.warnings) == 1 and "앞 판에 없던 관계 표시" in c.warnings[0]

    def test_new_unit_with_a_valued_requirement_carries_the_new_value(self):
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n③ 새 항은 {{req q_n Frequency AtLeast 2 PerYear|연 2회 이상}} 한다.\n"
                          "④ 값이 없는 새 의무는 {{req q_d Duty|하여야 한다}}.\n제3조(셋) 셋.\n"))
        got = {x.unit: (x.change_type, x.aspects, x.requirement, x.old_value, x.new_value) for x in c.changes("X1", "2026-01-01")}
        assert got == {"X1_a2_p3": ("Added", ("DutyAdded",), "q_n", None, 2), "X1_a2_p4": ("Added", ("DutyAdded",), "q_d", None, None)}

    def test_new_term_covered_by_an_internal_term(self):
        """새로 생긴 용어와 같은 것을 내부가 이미 다른 이름으로 부른다(`covered`) — 변경 층에 「내부 용어가 새 용어를 받는다」 로 적힌다.

        추론 밖이라 개정판을 올려도 추론을 다시 하지 않고, 그 내부 용어를 쓰는 조문은 용어의 연결을 따라가는 질의가 찾는다.
        """
        g1 = ms("G1", "제1조(정의) \"{{def T_in|안의 말}}\"이란 예시다.\n제2조(둘) {{term T_in|안의 말}}을 쓴다.\n")
        c = corpus(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n"
                          "제4조(정의) \"{{def T_out covered T_in|밖의 말}}\"이란 새 용어다.\n"), g1)
        ch = c.changes("X1", "2026-01-01")
        assert [(x.unit, x.change_type, x.aspects, x.term) for x in ch] == [("X1_a4", "Added", ("TermAdded",), "T_out")]
        f = c.facts("t")
        chg, rel = short(f, f.layers()["CHG"]), short(f, f.layers()["REL"])
        assert {("d:T_in", ":adoptsTerm", "d:T_out"), ("d:T_out", ":definedBy", "d:X1_a4"), ("d:T_out", "rdf:type", ":Term")} <= chg
        assert ("d:T_in", ":definedBy", "d:G1_a1") in rel and not any(p == ":adoptsTerm" for _, p, _ in rel)
        errs = errors_of(V1, v2("제1조(하나) 하나.\n제2조(둘) ① 둘의 첫 항.\n② 둘의 둘째 항.\n제3조(셋) 셋.\n제4조(정의) \"{{def T_out covered T_none|밖의 말}}\"이란 새 용어다.\n"))
        assert any("T_none" in e for e in errs)


# ── ⑤ 글 ─────────────────────────────────────────────────────────────────────
class TestText:
    def test_layout_of_printed_lines(self):
        c = corpus(ms("G1", "# 제1장 총칙\n제1조(목적)\n@topic t_1\n① 첫 항이다.\n② 둘째 항이다.\n1. 호 하나\n제2조(둘) 본문이 있는 조다.\n[별표 1] 기준표\n표의 글 <a&b>.\n"))
        d = c.doc("G1")
        assert c.text(d) == ("G1 문서(예시)\n\n제1장 총칙\n\n제1조(목적) ① 첫 항이다.\n② 둘째 항이다.\n1. 호 하나\n\n제2조(둘) 본문이 있는 조다.\n\n"
                             "[별표 1] 기준표\n표의 글 <a&b>.\n")
        html = c.html(d)
        assert "&lt;a&amp;b&gt;" in html and "<h2 class=\"chapter\">제1장 총칙</h2>" in html and html.count("<p") == 6

    def test_addendum_and_annex_layout(self):
        c = corpus(ms("G1", "제1조(목적) 글.\n부칙 <2026. 10. 15.>\n제1조(시행일) 이 지침은 2026년 11월 1일부터 시행한다.\n제2조(경과조치) 종전의 것은 종전에 따른다.\n"
                            "[서식 1] 신청서\n{{cite a1 → formFor}}에 따른 신청서\n"))
        d = c.doc("G1")
        assert c.text(d) == ("G1 문서(예시)\n\n제1조(목적) 글.\n\n부칙 <2026. 10. 15.>\n제1조(시행일) 이 지침은 2026년 11월 1일부터 시행한다.\n"
                             "제2조(경과조치) 종전의 것은 종전에 따른다.\n\n[서식 1] 신청서\n제1조에 따른 신청서\n")
        f = c.facts("t")
        rel, st = short(f, f.layers()["REL"]), short(f, f.layers()["STR"])
        assert ("d:G1_xf1", ":formFor", "d:G1_a1") in rel
        assert ("d:G1_ad20261015_a1", ":partOf", "d:G1_ad20261015") in st and ("d:G1_ad20261015", "rdf:type", ":Addendum") in st
        assert M.unit_label(d, d.by_addr["ad20261015_a2"]) == "G1 부칙 제2조(경과조치)"

    def test_decimal_layout(self):
        c = corpus(ms("M1", "1. [목적]\n이 매뉴얼은 예시다.\n2. [절차]\n2.1 {{cite n1 → cites}}에 따라 한다.\n- 글머리표\n", kind="InternalManual",
                      extra='numbering = "decimal"'))
        assert c.text(c.doc("M1")) == "M1 문서(예시)\n\n1. 목적\n이 매뉴얼은 예시다.\n\n2. 절차\n2.1 「1. 목적」에 따라 한다.\n- 글머리표\n"


def test_marks_regex_does_not_eat_plain_braces():
    with pytest.raises(M.ManuscriptError) as e:
        M.parse(ms("G1", "제1조(목적) {{cite a1 → cites 에 따른다.\n"))
    assert "닫히지 않았거나 겹친 표시" in e.value.errors[0]
    assert re.fullmatch(r"[0-9a-f]{12}", S.fingerprint())          # 원고 도구는 「DB 에서 확인한 판」 의 지문에 들지 않는다 — 손으로 적은 표본이 그 기준이다
