"""문서 변경 영향도 분석 — LLM 으로 추출하기(`app/di_llm.py`)와 질문의 글(`app/di_prompts.py`). LLM 도 DB 도 없이 1초.

LLM 은 정해 둔 답을 돌려주는 가짜(`Fake`)다 — 여기서 지키는 것은 「LLM 이 맞히는가」 가 아니라 **답을 어떻게 받아 쓰는가**이다:
① 번호와 근거 문구가 맞지 않는 답은 버린다 ② 절반 넘게 나온 답만 쓰고, 답을 받지 못한 질문은 「없다」 로 치지 않는다 ③ 후보는 글을 쓴 때의 버전에서 고른다
④ 항끼리의 짝에서 조 전체의 관계를 만드는 규칙, 그리고 글의 구조만 보고 아는 것(다른 규범을 따르라고만 적은 자리, 문서 전체가 받는 자리, 사이의 문서를 거쳐
이미 이어진 것) ⑤ 새 의무는 뒤 버전에도 같은 이름으로 남고, 일부만 정해 둔 조문은 받는 것이 아니다 ⑥ 숫자는 값을 가리고 묻는다, 값을 맡긴 것과 옮겨 적은 것
⑦ 결과의 차례가 답이 온 차례에 기대지 않고, 남겨 둔 결과를 다시 읽으면 같다.
얼마나 맞히는지는 원고의 정답과 비교하는 `scripts/di_llm.py --check` 가 잰다(실제 LLM 을 부른다).
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

import pytest
from di_fake_llm import NOTHING, SAME, TASKS, Fake, at, number, numbers, sample_reader, words

from app import di_diff as D
from app import di_extract as X
from app import di_llm as L
from app import di_split as S
from app.di_llm_score import LABELS, report, score
from app.di_manuscript import Corpus
from app.di_pdftext import from_text

SAMPLE = Path(__file__).resolve().parent.parent / "sql" / "seed" / "doc_impact_sample"


def doc(text: str, version: str = "2026-01-01", code: str = "K", title: str = "기준", kind: str = "SROStandard") -> S.XDoc:
    return S.split(from_text(f"{title}\n{text.strip()}\n"), code=code, title=title, short="", kind=kind, version=version, pages=0)


def read(docs: list[S.XDoc], fake: Fake, cfg: dict | None = None, votes: int = 1) -> tuple[L.Reading, L.Reader]:
    cfg = cfg or {}
    names = lambda t: {k: [v["label"], *v.get("aliases", [])] for k, v in (cfg.get(t) or {}).items()}      # noqa: E731
    got, lib = X.extract_space(docs, roles=names("role"), scopes=names("scope"))
    reader = L.Reader(cfg, got, lib, D.diff_space(got, lib), fake.ask, votes)
    return asyncio.run(reader.run()), reader


# ── 번호 붙이기와 근거 문구 ───────────────────────────────────────────────────
class TestSheet:
    X1 = doc("제1조(보존) ① 회사는 광고물을 보존한다.\n② 다음 각 호의 기록을 남긴다.\n1. 심의 기록\n2. 삭제\n제2조(목적) 이 기준은 필요한 사항을 정한다.\n")

    def test_articles_are_numbered_and_their_parts_hang_below(self):
        sheet = L.Sheet()
        text = "\n".join(sheet.article("N", self.X1, u) for u in self.X1.tops)
        assert [ln.strip().split("]")[0] + "]" for ln in text.splitlines()] == ["[N1]", "[N1-1]", "[N1-2]", "[N1-3]", "[N2]"]        # 지워진 호에는 번호가 없다
        assert {t: u.addr for t, (_, u) in sheet.at.items()} == {"N1": "a1", "N1-1": "a1_p1", "N1-2": "a1_p2", "N1-3": "a1_p2_i1", "N2": "a2"}

    @pytest.mark.parametrize("tag, addr", [("N1-1", "a1_p1"), ("[N1-3]", "a1_p2_i1"), (" n2 ", "a2"), ("N2-1", "a2"), ("N2-3", "a2"), ("N1-9", None), ("N9", None), ("C1", None), ("", None), (None, None)])
    def test_answers_come_back_as_provisions(self, tag, addr):
        """항이 없는 조를 `N2-3` 이라고 적은 것은 그 조다 — 셋째 문장을 가리킨 것이다. 항이 있는 조의 없는 번호는 버린다."""
        sheet = L.Sheet()
        for u in self.X1.tops:
            sheet.article("N", self.X1, u)
        hit = sheet.find(tag, "N")
        assert (hit[1].addr if hit else None) == addr

    def test_a_single_unit_is_shown_with_what_stands_above_it(self):
        text = L.Sheet().line("D", self.X1, self.X1.by_addr["a1_p2_i1"])
        assert text.startswith("[D1] 기준 제1조") and "(윗글: 다음 각 호의 기록을 남긴다.)" in text and text.endswith("심의 기록")

    def test_a_long_article_is_cut_from_its_deepest_parts(self):
        x = doc("제1조(보존) ① " + "가나다라 " * 200 + "\n1. 첫 호의 글\n② 짧은 항이다.\n")
        text = L.Sheet().article("N", x, x.tops[0], 400)
        assert "(줄임)" in text and "첫 호" not in text and "짧은 항이다." in text and len(text) < 700


class TestQuotes:
    TEXT = "① 회사는 「광고물」을 5년 이상 보존하여야 한다.\n2. 심의 기록(사본을 포함한다)"

    @pytest.mark.parametrize("quote", ["광고물을 5년 이상 보존", "회사는 '광고물'을 5년  이상", "① 회사는 「광고물」을", "2. 심의 기록", "회사는 … 보존하여야 한다", "[N1-2] 심의 기록(사본을"])
    def test_spacing_marks_and_numbers_do_not_matter(self, quote):
        assert L.has_quote(self.TEXT, quote)

    @pytest.mark.parametrize("quote", ["회사는 5년 이상 보존하여야 한다", "광고물을 보존하여야 한다", "회사는 광고물을 보존하여야 한다", "광고물\u200b을 5년 이상", "회사\u200b는\u200b광고물\u200b을\u200b보존하여야",
                                       "회사가 광고물을 보존하여야 한다", "광고물의 보존"])
    def test_words_left_out_of_the_middle(self, quote):
        """줄였다는 표시 없이 가운데의 말을 빼고 옮긴 문구도 근거다 — 낱말이 한 문장 안에 적힌 차례 그대로 있으면."""
        assert L.has_quote(self.TEXT, quote)

    def test_no_more_than_two_places_are_left_out(self):
        text = "담당자는 신청서를 받은 날부터 그 광고의 문구와 그림을 살펴 기준에 맞는지를 적고 부서장에게 바로 알린다."
        assert L.has_quote(text, "담당자는 광고의 문구와 그림을 살펴 부서장에게 알린다") and not L.has_quote(text, "담당자는 광고의 그림을 기준에 부서장에게")

    @pytest.mark.parametrize("quote", ["광고물을 3년 이상 보존", "회사는 … 폐기하여야 한다", "보존", "", None, "회사는 심의 기록(사본을", "보존하여야 한다 회사는", "회사는 광고물을 3년 보존하여야 한다"])
    def test_words_that_are_not_there(self, quote):
        assert not L.has_quote(self.TEXT, quote)


# ── 짝 → 관계 ─────────────────────────────────────────────────────────────────
class TestWiden:
    """항끼리의 짝에 조 전체의 관계를 더한다 — 윗문서의 그 조에 새 항이 생기면 조를 거쳐서만 닿는다."""
    IN = doc("제1조(심의) ① 신청한다.\n② 승인한다.\n제2조(보관) 보관한다.\n제3조(점검) ① 점검한다.\n② 보고한다.\n③ 고친다.\n", code="G", kind="InternalGuideline")
    OUT = doc("제1조(심사) ① 심사한다.\n② 알린다.\n③ 기록한다.\n④ 보존한다.\n제2조(보존) 보존한다.\n")

    def rel(self, top: str, target: str, *pairs: tuple[str, str]) -> set[tuple[str, str]]:
        a, b = self.IN.by_addr, self.OUT.by_addr
        return L.widen(a[top], b[target], [(a[x], b[y]) for x, y in pairs])

    def test_every_paragraph_matched_means_the_whole_article(self):
        assert self.rel("a1", "a1", ("a1_p1", "a1_p1"), ("a1_p2", "a1_p2")) == {("a1_p1", "a1_p1"), ("a1_p2", "a1_p2"), ("a1", "a1")}

    def test_one_of_many_paragraphs_stays_with_that_paragraph(self):
        assert self.rel("a2", "a1", ("a2", "a1_p4")) == {("a2", "a1_p4")}

    def test_only_some_of_ours_matched(self):
        """항은 저마다 따로 정한 것이다 — 짝이 없는 셋째 항까지 그 조를 받는다고 적지 않는다."""
        assert self.rel("a3", "a2", ("a3_p1", "a2")) == {("a3_p1", "a2")}
        assert self.rel("a3", "a1", ("a3_p1", "a1_p1"), ("a3_p2", "a1_p2")) == {("a3_p1", "a1_p1"), ("a3_p2", "a1_p2"), ("a3_p1", "a1"), ("a3_p2", "a1")}

    def test_listed_items_stand_for_the_sentence_that_lists_them(self):
        """호는 한 문장의 늘어놓은 부분이다 — 윗문서의 그 항에 새 호가 생기면 고칠 곳은 호 하나가 아니라 그것을 늘어놓은 항이다."""
        a = doc("제1조(검토) ① 협의한다.\n② 다음 각 호를 검토한다.\n1. 거짓\n2. 오해\n3. 자격\n", code="G", kind="InternalGuideline")
        b = doc("제9조(검토) ① 협의하여야 한다.\n② 다음 각 호를 검토하여야 한다.\n1. 거짓\n2. 오해\n3. 자격\n4. 매체\n")
        got = L.widen(a.by_addr["a1"], b.by_addr["a9"], [(a.by_addr[f"a1_p2_i{i}"], b.by_addr[f"a9_p2_i{i}"]) for i in (1, 2)])
        assert got == {("a1_p2_i1", "a9_p2_i1"), ("a1_p2_i2", "a9_p2_i2"), ("a1_p2", "a9_p2"), ("a1_p2", "a9")}
        one = L.widen(a.by_addr["a1"], b.by_addr["a9"], [(a.by_addr["a1_p2_i1"], b.by_addr["a9_p2_i1"])])
        assert one == {("a1_p2_i1", "a9_p2_i1")}

    def test_a_heading_with_a_single_line_below(self):
        x = doc("1. 보관\n1.1 광고물은 5년간 보관한다.\n2. 점검\n2.1 점검한다.\n2.2 보고한다.\n", code="M", kind="InternalManual")
        assert L.settle(x.by_addr["n1"]).addr == "n1-1" and L.settle(x.by_addr["n2"]).addr == "n2"
        assert L.widen(x.by_addr["n1"], self.OUT.by_addr["a2"], [(x.by_addr["n1"], self.OUT.by_addr["a2"])]) == {("n1-1", "a2")}


# ── 묻고 세기 ─────────────────────────────────────────────────────────────────
class TestVotes:
    def poll(self, *answers, votes: int = 3, loose: bool = False, screen: int = 0, read=None):
        rest = list(answers)

        async def ask(prompts, effort):
            return [rest.pop(0) for _ in prompts]
        reader = L.Reader.__new__(L.Reader)
        reader.ask, reader.votes, reader.out = ask, votes, L.Reading()
        q = L.Question("시험", "그 조문", "질문", read or (lambda a: {k: {} for k in a["got"]}), loose=loose, screen=screen)
        return asyncio.run(reader.poll([q]))[0], reader.out

    def test_more_than_half_must_agree(self):
        got, _ = self.poll('{"got": ["가", "나"]}', '{"got": ["가"]}', '{"got": ["다"]}')
        assert {k: v.share for k, v in got.items()} == {"가": 0.67}

    def test_picking_candidates_takes_whatever_came_up(self):
        got, _ = self.poll('{"got": ["가", "나"]}', '{"got": ["가"]}', '{"got": ["다"]}', loose=True)
        assert {k: v.share for k, v in got.items()} == {"가": 0.67, "나": 0.33, "다": 0.33}

    def test_no_answer_is_not_the_same_as_nothing(self):
        got, out = self.poll(RuntimeError("끊겼다"), RuntimeError("끊겼다"), '{"got": []}')
        assert got is None and len(out.failed) == 1 and "시험 그 조문" in out.failed[0] and "끊겼다" in out.failed[0]
        got, out = self.poll('{"got": []}', RuntimeError("끊겼다"), '{"got": []}')
        assert got == {} and not out.failed

    def test_an_incomplete_answer_is_not_a_no(self):
        got, out = self.poll('{"elements": []}', '{"elements": []}', '{"main": ""}', read=lambda a: None if "main" not in a else {})
        assert got is None and out.failed

    def test_questions_of_different_effort_keep_their_own_answers(self):
        async def ask(prompts, effort):
            return [json.dumps({"got": [f"{p} {effort}"]}) for p in prompts]
        reader = L.Reader.__new__(L.Reader)
        reader.ask, reader.votes, reader.out = ask, 1, L.Reading()
        qs = [L.Question("시험", str(i), f"질문{i}", lambda a: {k: {} for k in a["got"]}, effort=e) for i, e in enumerate(("low", "medium", "low"))]
        assert [next(iter(v)) for v in asyncio.run(reader.poll(qs))] == ["질문0 low", "질문1 medium", "질문2 low"]

    @pytest.mark.parametrize("screen, votes, asked", [(1, 3, [4, 2]), (2, 3, [8, 1]), (2, 2, [8]), (2, 1, [4]), (0, 3, [12])])
    def test_a_run_of_noes_ends_it(self, screen, votes, asked):
        """대부분의 짝은 「아니다」 다. 넓게 거르는 질문은 한 번, 세 번 묻는 판정은 두 번 아니라고 하면 끝난다 — 세 번째 답은 결과를 바꾸지 못한다."""
        sent = []

        async def ask(prompts, effort):
            sent.append(len(prompts))
            return ['{"got": ["가"]}' if p == "질문1" else '{"got": []}' for p in prompts]
        reader = L.Reader.__new__(L.Reader)
        reader.ask, reader.votes, reader.out = ask, votes, L.Reading()
        qs = [L.Question("시험", str(i), f"질문{i}", lambda a: {k: {} for k in a["got"]}, screen=screen) for i in range(4)]
        got = asyncio.run(reader.poll(qs))
        assert sent == asked and [set(v) for v in got] == [set(), {"가"}, set(), set()] and not reader.out.failed

    def test_one_no_does_not_end_a_judgement(self):
        got, _ = self.poll('{"got": []}', '{"got": ["가"]}', '{"got": ["가"]}', screen=2)
        assert {k: v.share for k, v in got.items()} == {"가": 0.67}

    @pytest.mark.parametrize("screen", [1, 2])
    def test_a_first_answer_that_failed_is_asked_again(self, screen):
        got, out = self.poll(RuntimeError("끊겼다"), '{"got": ["가"]}', '{"got": ["가"]}', screen=screen)
        assert set(got) == {"가"} and not out.failed
        got, out = self.poll(RuntimeError("끊겼다"), RuntimeError("끊겼다"), '{"got": []}', screen=screen)
        assert got is None and out.failed

    def test_rows_are_saved_from_broken_json(self):
        broken = '{"terms": [{"b": "B1", "same": "A1", "why": "같은 것"}, {"b": "B2", "same": "", "why": ""}}]'
        assert [r["b"] for r in L.salvage(broken)["terms"]] == ["B1", "B2"]
        assert L.salvage("읽을 것이 없다") == {}
        lost = '{"topics": [{"at": "N1", "topic": "T1"}, "at": "N2", "topic": "T2"}, "at": "N3", "topic": "T3"}]}'                # 여는 괄호를 빠뜨렸다
        assert [r["at"] for r in L.salvage(lost)["topics"]] == ["N1", "N2", "N3"]
        assert [r["at"] for r in L.salvage(lost + "]")["topics"]] == ["N1", "N2", "N3"]
        got, out = self.poll(broken, votes=1, read=lambda a: {r["b"]: {} for r in a["terms"] if r["same"]})
        assert set(got) == {"B1"} and out.dropped == {"답의 JSON 이 깨져 온전한 줄만 읽었다": 1}
        assert self.poll("JSON 이 아니다", votes=1)[0] is None


class TestAxes:
    """대상과 하는 일을 따로 답하게 하고, 맞는지는 코드가 정한다. 정해 준 말이 아니면 온전한 답이 아니다."""

    @pytest.mark.parametrize("target, act, moved, same", [("same", "same", True, True), ("part", "how", True, False), ("same", "step", False, False), ("other", "same", False, False),
                                                          ("part", "other", False, False), (" Same ", "HOW", True, False), ("same", "", None, None), ("비슷함", "same", None, None)])
    def test_the_two_axes_decide(self, target, act, moved, same):
        assert (L.moved_from({"target": target, "act": act}), L.same_thing({"target": target, "act": act})) == (moved, same)

    def test_whether_a_deadline_fits_inside(self):
        assert [L.fits_inside({"when": w}) for w in ("between", " Between ", "after", "other", "", "before")] == [True, True, False, False, None, None]


class TestPrompts:
    def test_the_shape_shown_to_the_model_is_the_shape_that_is_read(self):
        for kind, task in TASKS.items():
            shape = json.loads(task[task.index("[답의 모양]") + len("[답의 모양]"):])
            rows = {k: v for k, v in shape.items() if isinstance(v, list) and v and isinstance(v[0], dict)}
            known = {name: key for name, key in L._ROW_KEY.items() if name in rows}
            assert known or kind in ("topic_new", "defer", "implements", "check", "holds", "except", "covered", "req", "lead"), kind      # 질문 하나에 답 하나 — 건질 줄이 없다
            assert all(key in rows[name][0] for name, key in known.items()), kind


# ── 지어낸 짧은 문서로 한 바퀴 ───────────────────────────────────────────────
OUT = """제1조(목적) 이 기준은 회사가 광고를 할 때 지켜야 할 사항을 정한다.
제2조(기록의 보존) ① 회사는 광고물을 5년 이상 보존하여야 한다.
② 회사는 심의에 쓴 문서를 함께 보존하여야 한다.
제3조(심사) 협회는 신청을 받은 날부터 3영업일 이내에 심사 결과를 알린다.
"""
NEW = """제4조(제휴 매체) ① 회사는 제휴 매체에 싣는 광고를 게시하기 전에 확인하여야 한다.
② 회사는 제휴 매체의 운영자에게 지급한 대가를 공개하여야 한다.
③ 협회는 제휴 매체의 목록을 공개한다.
"""
IN = """제1조(목적) 이 지침은 광고 업무에 필요한 사항을 정한다.
제2조(자료 관리) ① 마케팅부는 광고물을 5년간 보관한다.
② 심의에 쓴 문서도 광고물과 함께 보관한다.
제3조(심의 신청) 마케팅부장은 게시 예정일 5영업일 전까지 심의를 신청한다.
제4조(외부 제작물) 협력사가 만든 광고는 게시하기 전에 준법감시인이 확인한다.
제5조(재심사) 재심사의 청구 기한은 기준에서 정하는 바에 따른다.
"""
CFG = {"role": {"R_comp": {"label": "준법감시인"}, "R_mkt": {"label": "마케팅부장"}}, "topic": {"t_ad": {"label": "광고"}, "t_keep": {"label": "보존", "broader": "t_ad"}},
       "scope": {"sc_a": {"label": "사모펀드"}}}


def docs(*more: S.XDoc) -> list[S.XDoc]:
    return [doc(OUT, "2026-01-01"), doc(OUT + NEW, "2026-06-01"), doc(IN, "2026-02-01", "G", "지침", "InternalGuideline"), *more]


def moved(prompt: str, *rows: tuple[str, str], rel: str = "same") -> dict:
    """이행의 답 — 짝의 두 글이 모두 질문에 있을 때만 옮긴 것이라고 한다."""
    if not all(a in prompt and b in prompt for a, b in rows):
        return NOTHING["implements"]
    return {"ours": "보관", "theirs": "보존", "rel": rel, "pairs": [{"at": at(prompt, a), "to": at(prompt, b), "quote": a, "to_quote": b} for a, b in rows]}


class TestVersions:
    def test_a_document_is_read_against_what_was_in_force_when_it_was_written(self):
        old = doc(IN, "2025-06-01", "M", "매뉴얼", "InternalManual")
        got, lib = X.extract_space(docs(old, doc(IN, "2026-07-01", "G", "지침", "InternalGuideline")))
        r = L.Reader({}, got, lib, D.diff_space(got, lib), Fake().ask)
        assert r.uppers(("G", "2026-02-01")) == [("K", "2026-01-01")] and r.uppers(("G", "2026-07-01")) == [("K", "2026-06-01")]
        assert r.uppers(("M", "2025-06-01")) == [("K", "2026-01-01"), ("G", "2026-02-01")]          # 그때 아직 없던 문서는 가장 이른 버전
        assert r.followers(("K", "2026-06-01")) == [("G", "2026-02-01"), ("G", "2026-07-01"), ("M", "2025-06-01")]      # 개정 때 있던 버전과 그 뒤에 고친 버전


class TestImplements:
    ROWS = (("마케팅부는 광고물을 5년간 보관한다", "회사는 광고물을 5년 이상 보존"), ("심의에 쓴 문서도 광고물과 함께", "심의에 쓴 문서를 함께 보존"))

    def test_pairs_become_links_with_their_reason(self):
        got, _ = read(docs(), Fake(implements=lambda p: moved(p, *self.ROWS)))
        assert {(x.src, x.to_version, x.dst) for x in got.links} == {("a2_p1", "2026-01-01", "a2_p1"), ("a2_p2", "2026-01-01", "a2_p2"), ("a2", "2026-01-01", "a2")}
        one = next(x for x in got.links if x.src == "a2_p1")
        assert (one.rel, one.why, one.quote, one.share) == ("implements", "같은 내용: 보존", self.ROWS[0][0], 1.0)

    def test_every_pair_of_articles_is_a_question_of_its_own(self):
        fake = Fake()
        read(docs(), fake)
        asked = fake.seen["implements"]
        assert len(asked) == len(set(asked)) > 5 and all(p.count("[C1] ") == p.count("[N1] ") == 1 and "[C2]" not in p for p in asked)
        assert sum("[N1] 지침 제2조" in p for p in asked) > 1                                                           # 한 조가 여러 조와 저마다 마주 놓인다

    def test_first_widely_then_item_by_item(self):
        """조끼리 넓게 거른 뒤 항목 둘만 놓고 다시 묻는다. 확인에서 떨어진 짝은 적지 않고, 남은 짝만으로 조 전체의 관계를 다시 정한다."""
        def check(p):
            return {**SAME, "act": "step"} if "심의에 쓴 문서도" in p else SAME
        fake = Fake(implements=lambda p: moved(p, *self.ROWS), check=check)
        got, _ = read(docs(), fake)
        assert len(fake.seen["check"]) == 2 and all(p.count("[N1]") == p.count("[C1]") == 1 for p in fake.seen["check"])
        assert not any("심의에 쓴 문서" in p for p in fake.seen["check"] if "마케팅부는 광고물을" in p)                       # 다른 항은 보여 주지 않는다
        assert {(x.src, x.dst) for x in got.links} == {("a2_p1", "a2_p1"), ("a2_p1", "a2")}
        got, _ = read(docs(), Fake(implements=lambda p: moved(p, *self.ROWS), check=lambda p: {**SAME, "target": "other"}))
        assert not got.links

    def test_a_quote_that_is_not_in_the_text_is_thrown_away(self):
        def lie(p):
            a = moved(p, *self.ROWS)
            for r in a["pairs"][:1]:
                r["quote"] = "마케팅부는 광고물을 7년간 보관한다"
            return a
        got, _ = read(docs(), Fake(implements=lie))
        assert {(x.src, x.dst) for x in got.links} == {("a2_p2", "a2_p2"), ("a2_p2", "a2")} and got.dropped["근거 문구가 글에 없다"] == 1

    def test_whether_it_was_moved_and_which_lines_are_counted_apart(self):
        """세 번 모두 옮긴 것이라 했는데 짚은 항이 저마다 다르면 — 옮긴 것은 맞고, 짚은 자리는 모두 확인해 본다. 자리를 하나도 못 짚었으면 조끼리의 관계다."""
        def answer(*rows):
            return lambda p: [moved(p, *r) if self.ROWS[0][0] in p and self.ROWS[0][1] in p else NOTHING["implements"] for r in rows]
        fake = Fake(implements=answer(self.ROWS[:1], self.ROWS[1:], self.ROWS[:1]), check=lambda p: SAME if "마케팅부는 광고물을" in p else {**SAME, "target": "other"})
        got, _ = read(docs(), fake, votes=3)
        assert len(fake.seen["check"]) == 2 and {(x.src, x.dst, x.share) for x in got.links} == {("a2_p1", "a2_p1", 1.0), ("a2_p1", "a2", 1.0)}
        got, _ = read(docs(), Fake(implements=answer((), (), ())), votes=3)
        assert {(x.src, x.dst) for x in got.links} == {("a2", "a2")}

    def test_what_is_already_cited_is_not_asked_again(self):
        cited = doc(IN.replace("마케팅부는 광고물을", "마케팅부는 기준 제2조제1항에 따라 광고물을"), "2026-02-01", "G", "지침", "InternalGuideline")
        fake = Fake()
        read([*docs()[:2], cited], fake)
        assert not any("[N1] 지침 제2조" in p and "[C1] 기준 제2조" in p for p in fake.seen["implements"]) and any("[N1] 지침 제2조" in p for p in fake.seen["implements"])

    def test_an_item_that_names_its_basis_is_not_given_another(self):
        """근거를 번호로 적어 둔 항목에게 같은 문서의 다른 조를 더 찾아 주지 않는다 — 옆의 항은 그대로 찾는다."""
        cited = doc(IN.replace("마케팅부는 광고물을", "마케팅부는 기준 제3조에 따라 광고물을"), "2026-02-01", "G", "지침", "InternalGuideline")
        rows = (("따라 광고물을 5년간 보관한다", self.ROWS[0][1]), self.ROWS[1])
        fake = Fake(implements=lambda p: moved(p, *rows))
        got, _ = read([*docs()[:2], cited], fake)
        assert {(x.src, x.dst) for x in got.links} == {("a2_p2", "a2_p2"), ("a2_p2", "a2")} and len(fake.seen["check"]) == 1
        assert got.dropped["이행: 그 문서에서의 근거를 번호로 적어 둔 자리"] == 1

    def test_a_form_names_the_provision_it_serves(self):
        """서식은 제가 쓰이는 조문을 글에 적는다 — 그 윗문서까지 따로 묻지 않는다."""
        form = doc("[서식 1] 보관 대장\n이 서식은 「지침」 제2조에 따른 보관에 쓴다.\n1. 광고물의 이름\n2. 보관을 시작한 날\n", "2026-02-01", "F", "광고 서식", "InternalForm")
        fake = Fake()
        got, r = read(docs(form), fake)
        assert [c.rel for c in r.got[("F", "2026-02-01")].cites] == ["formFor"] and not any("보관 대장" in p for p in fake.seen["implements"])

    def test_only_the_nearest_step_is_written_down(self):
        """매뉴얼이 지침을, 지침이 기준을 옮겼으면 매뉴얼과 기준 사이는 적지 않는다 — 그래프의 경로가 잇는다. 지침이 그 항을 옮기지 않았으면 적는다."""
        manual = doc("1. 보관\n1.1 담당자는 광고물을 창고에 5년간 둔다.\n1.2 담당자는 심의에 쓴 문서를 같은 상자에 둔다.\n", "2026-02-01", "M", "매뉴얼", "InternalManual")
        low = (("담당자는 광고물을 창고에", "마케팅부는 광고물을 5년간 보관한다"),)
        far = (("담당자는 광고물을 창고에", "회사는 광고물을 5년 이상 보존"), ("심의에 쓴 문서를 같은 상자에", "심의에 쓴 문서를 함께 보존"))

        def answer(p):
            for rows in (low, far, self.ROWS[:1]):
                if (a := moved(p, *rows, rel="method"))["rel"] != "no":
                    return a
            return NOTHING["implements"]
        got, _ = read(docs(manual), Fake(implements=answer))
        mine = {(x.src, x.to, x.dst) for x in got.links if x.code == "M"}
        assert ("n1-1", "G", "a2_p1") in mine and ("n1-2", "K", "a2_p2") in mine and not any(to == "K" and src == "n1-1" for src, to, _ in mine)
        assert ("a2_p1", "a2_p1") in {(x.src, x.dst) for x in got.links if x.code == "G"}

    def test_candidates_picked_from_the_titles_are_asked_about(self):
        """글자가 닮지 않은 조도 제목 목록에서 한 번이라도 골라지면 후보가 된다."""
        far = "제9조(임직원의 품위) 임직원은 회사의 명예를 지킨다.\n"
        outs = [doc(OUT + "\n".join(f"제{n}조(광고 {n}) 회사는 심의에 쓴 광고물 문서를 마케팅 보관 기준 {n}에 맞춘다." for n in range(4, 9)) + "\n" + far, "2026-01-01")]
        ask = lambda fake: read([*outs, docs()[2]], fake, votes=3)      # noqa: E731
        plain, picked = Fake(), Fake(pick_upper=lambda p: [{"picks": [{"at": at(p, "마케팅부는 광고물을"), "does": "보관", "list": [number(p, "제9조")]}]}, {"picks": []}, {"picks": []}])
        ask(plain), ask(picked)
        assert [sum("임직원의 품위" in p for p in f.seen["implements"] if "제2조(자료 관리)" in p) for f in (plain, picked)] == [0, 1]


    def test_the_quote_may_come_from_the_line_above(self):
        """호의 의무는 윗글에 적혀 있다(「다음 각 호의 사항을 고려하여야 한다」) — 거기서 옮긴 근거 문구를 버리면 맞는 답이 사라진다."""
        old = doc("제1조(목적) 이 기준은 필요한 사항을 정한다.\n", "2026-01-01")
        new = doc("제1조(목적) 이 기준은 필요한 사항을 정한다.\n제2조(판단 기준) 회사는 우려를 판단할 때 다음 각 호의 사항을 고려하여야 한다.\n1. 고객의 비용으로 이익을 얻는지 여부\n2. 다른 이해관계가 있는지 여부\n", "2026-06-01")
        rule = doc("제1조(목적) 이 규정은 필요한 사항을 정한다.\n", "2026-02-01", "R", "규정", "InternalRegulation")
        got, _ = read([old, new, rule], Fake(duty=lambda p: {"duties": [{"at": at(p, w), "who": "company", "kind": "duty", "name": w, "quote": "다음 각 호의 사항을 고려하여야 한다"} for w in ("고객의 비용으로", "다른 이해관계가")]}))
        assert {e.req[2] for e in got.events} == {"a2_i1", "a2_i2"} and not got.dropped["근거 문구가 글에 없다"]


class TestCandidates:
    """무엇을 LLM 에게 물을지 고르기 — 여기서 빠진 짝은 묻지도 않은 채 「없다」 가 된다."""

    def test_the_lists_take_turns(self):
        """목록을 여러 장으로 나눠 물으면 장마다 돌아가며 채운다 — 앞 장의 것부터 채우면 뒤 장에 있는 회사 규정이 밀려난다."""
        k, v = ("K", "1"), lambda n, share=1.0: L.Vote({"n": n}, share)
        rows = [("x", (k, "a1"), v(0)), ("x", (k, "a2"), v(1)), ("x", (k, "a3"), v(2)), ("x", (("R", "1"), "a9"), v(0)), ("x", (("R", "1"), "a8"), v(1, 0.3))]
        assert L.Reader.best(rows, 3) == {"x": [(k, "a1"), (("R", "1"), "a9"), (k, "a2")]}

    def test_a_long_chapter_of_a_guideline_is_split(self):
        """조가 없는 문서의 긴 장은 그 아래 번호마다 마주 놓는다 — 짧은 장과 조는 그대로."""
        long = "".join(f"1.{i} 자산의 평가 방법 {i}에 관하여 정한다. " + "평가에 필요한 자료를 갖춘다. " * 40 + "\n" for i in range(1, 4))
        g = doc(f"1. 총론\n{long}2. 기타\n2.1 시행일을 정한다.\n2.2 문의처를 정한다.\n", "2026-01-01", "N", "평가 가이드라인", "SROGuideline")
        assert [u.addr for u in L.targets(g)] == ["n1-1", "n1-2", "n1-3", "n2"] and [u.addr for u in L.articles(g)] == ["n1", "n2"]
        law = doc("제1조(정의) " + "이 기준에서 쓰는 용어는 다음과 같다. " * 90 + "\n제2조(적용) 회사에 적용한다.\n", "2026-01-01")
        assert [u.addr for u in L.targets(law)] == ["a1", "a2"]

    def test_one_paragraph_that_matches_brings_its_article_in(self):
        """항이 많은 조의 항 하나를 옮긴 조 — 조끼리의 닮음으로는 밀린다."""
        filler = "".join(f"제{n}조(신고 {n}) 임직원은 매매 내역을 신고한다.\n" for n in range(3, 14))
        many = "".join(f"{c} {t}\n" for c, t in zip("①②③④⑤", ("위원회는 해마다 계획을 세운다.", "감사는 결산 서류를 살핀다.", "임직원은 산 증권을 닷새 넘게 보유한다.", "지점장은 창구의 표지판을 고친다.", "전산실은 백업 매체를 옮긴다."), strict=True))
        std = doc("제1조(목적) 이 기준은 필요한 사항을 정한다.\n제2조(내부통제)\n" + many + filler, "2026-01-01")
        rule = doc("제1조(보유 기간) 임직원은 산 증권을 닷새 넘게 보유한 뒤에 판다.\n", "2026-02-01", "R", "규정", "InternalRegulation")
        _, r = read([std, rule], Fake())
        assert (("K", "2026-01-01"), "a2") in r.near(rule.by_addr["a1"], [("K", "2026-01-01")], 2)


class TestWhatTheStructureTells:
    """LLM 이 그렇다고 해도 적지 않는 것 — 글의 구조만 보고 안다. 이런 자리에 이행이 몰리면 그 자리 하나가 바뀔 때 상관없는 조문이 줄줄이 걸린다."""
    LAW = "제1조(목적) 이 기준은 필요한 사항을 정한다.\n제2조(광고) ① 회사는 광고를 할 때 「광고법」 제22조에서 정한 사항을 지켜야 한다.\n② 준법감시인은 광고의 심의에 관한 세부기준을 정한다.\n"
    RULE = ("제1조(목적) 이 규정은 필요한 사항을 정한다.\n제2조(광고) ① 회사는 광고를 할 때 「광고법」 제22조에서 정한 사항을 지킨다.\n② 광고의 심의에 관한 세부기준은 준법감시인이 정한다.\n"
            "③ 광고의 심의 절차는 「지침」에서 정하는 바에 따른다.\n")
    GUIDE = "제1조(목적) 이 지침은 「규정」 제2조제2항에 따라 광고의 심의에 관한 사항을 정함을 목적으로 한다.\n제2조(심의) 광고 담당 부서는 광고를 하기 전에 심의를 받는다.\n"

    def read(self, *rows: tuple[str, str], more: str = "") -> tuple[L.Reading, L.Reader]:
        """rows = 옮긴 것이라고 답할 (회사의 글, 윗문서의 글), more = 지침에 더할 조."""
        three = [doc(self.LAW, "2026-01-01"), doc(self.RULE, "2026-01-15", "R", "규정", "InternalRegulation"), doc(self.GUIDE + more, "2026-02-01", "G", "지침", "InternalGuideline")]
        return read(three, Fake(implements=lambda p: next((a for r in rows if (a := moved(p, r))["rel"] != "no"), NOTHING["implements"])))

    @staticmethod
    def links(got: L.Reading) -> set[tuple[str, str]]:
        return {(f"{x.code}_{x.src}", f"{x.to}_{x.dst}") for x in got.links}

    def test_a_place_that_only_hands_the_work_down(self):
        got, _ = self.read(("광고를 하기 전에 심의를 받는다", "「지침」에서 정하는 바에 따른다"))
        assert not got.links and got.dropped["이행: 일을 아랫문서에 맡긴다고만 적은 자리"] == 1

    def test_a_place_that_only_points_at_another_norm(self):
        """「○○법에서 정한 사항을 지킨다」 를 옮긴 것은 똑같이 지키라고 다시 적은 조문뿐이다."""
        got, _ = self.read(("광고를 하기 전에 심의를 받는다", "제22조에서 정한 사항을 지켜야"), ("제22조에서 정한 사항을 지킨다", "제22조에서 정한 사항을 지켜야"))
        assert self.links(got) >= {("R_a2_p1", "K_a2_p1")} and not any(a.startswith("G_") for a, _ in self.links(got))
        assert got.dropped["이행: 다른 규범을 따르라고만 적은 자리"] == 1

    def test_pointing_at_a_different_norm_is_not_saying_the_same(self):
        got, _ = self.read(("「표시 기준」 제5조에서 정한 사항을 지킨다", "제22조에서 정한 사항을 지켜야"), more="제3조(표시) 온라인 매체의 광고는 「표시 기준」 제5조에서 정한 사항을 지킨다.\n")
        assert not got.links and got.dropped["이행: 다른 규범을 따르라고만 적은 자리"] == 1

    def test_a_place_the_whole_document_stands_on(self):
        """목적 조가 가리킨 자리와 거기서 위로 이어지는 자리는 문서 전체가 받는다 — 조마다 다시 적지 않는다."""
        got, r = self.read(("광고를 하기 전에 심의를 받는다", "세부기준은 준법감시인이 정한다"), ("광고를 하기 전에 심의를 받는다", "심의에 관한 세부기준을 정한다"),
                           ("세부기준은 준법감시인이 정한다", "심의에 관한 세부기준을 정한다"))
        assert r.basis(("G", "2026-02-01")) == {("R", "a2_p2"), ("K", "a2_p2")}
        assert self.links(got) >= {("R_a2_p2", "K_a2_p2")} and not any(a.startswith("G_") for a, _ in self.links(got))
        assert got.dropped["이행: 문서 전체가 받는 자리"] == 2

    def test_what_counts_as_only_pointing(self):
        _, r = self.read()
        rule, law = r.doc(("R", "2026-01-15")).by_addr, r.doc(("K", "2026-01-01")).by_addr
        assert [r.points_away(("R", "2026-01-15"), rule[a]) for a in ("a1", "a2", "a2_p1", "a2_p2", "a2_p3")] == [False, False, True, False, True]
        assert r.points_away(("K", "2026-01-01"), law["a2_p1"])


class TestNewDuties:
    DUTY = staticmethod(lambda p: {"duties": [{"at": at(p, "게시하기 전에 확인하여야"), "who": "company", "kind": "duty", "name": "제휴 매체 광고의 사전 확인", "quote": "게시하기 전에 확인하여야 한다"},
                                              {"at": at(p, "대가를 공개하여야"), "who": "company", "kind": "duty", "name": "대가의 공개", "quote": "대가를 공개하여야 한다"},
                                              {"at": at(p, "협회는 제휴 매체의 목록"), "who": "other", "kind": "duty", "name": "목록의 공개", "quote": "목록을 공개한다"}]})

    @staticmethod
    def parts(p: str) -> list[dict]:
        if "제휴 매체 광고의 사전 확인" in p and "게시하기 전에 준법감시인이" in p:
            return [{"what": "제휴 광고의 사전 확인", "at": at(p, "게시하기 전에 준법감시인이"), "quote": "게시하기 전에 준법감시인이 확인"}]
        if "대가의 공개" in p and "마케팅부는 광고물을" in p:
            return [{"what": "광고물의 관리", "at": at(p, "마케팅부는 광고물을"), "quote": "광고물을 5년간 보관"}, {"what": "대가의 공개", "at": "", "quote": ""}]
        return []

    @staticmethod
    def holds(p: str) -> dict:
        return {"target": "제휴 매체", "ours": "협력사", "reach": "same", "parts": rows} if (rows := TestNewDuties.parts(p)) else NOTHING["holds"]

    @staticmethod
    def covered(p: str) -> dict:
        return {"parts": TestNewDuties.parts(p), "missing": [r["what"] for r in TestNewDuties.parts(p) if not r["at"]]}

    PICKED = staticmethod(lambda p: {"picks": [{"at": at(p, "대가를 공개하여야"), "does": "공개", "list": [number(p, "제2조")]}]})        # 글자로는 닿지 않는 조

    def test_new_duties_and_the_provisions_that_already_hold_them(self):
        got, r = read(docs(), Fake(duty=self.DUTY, holds=self.holds, covered=self.covered))
        k, g = ("K", "2026-06-01"), ("G", "2026-02-01")
        assert {(q.at, q.label) for q in got.reqs} == {((*k, "a4_p1", -1), "제휴 매체 광고의 사전 확인"), ((*k, "a4_p2", -1), "대가의 공개"), ((*g, "a4", -1), "제휴 매체 광고의 사전 확인")}
        assert [(x.at, x.rel, x.to) for x in got.req_links] == [((*g, "a4", -1), "implements", (*k, "a4_p1", -1))]
        assert {(e.key, e.req) for e in got.events} == {("a4_p1_add", (*k, "a4_p1", -1)), ("a4_p2_add", (*k, "a4_p2", -1))}
        assert L.req_name(r.diffs, (*k, "a4_p1", -1)) == "a4_p1_d1"

    def test_holding_only_a_part_is_not_holding_it(self):
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=self.holds, covered=self.covered, pick_home=self.PICKED))
        assert [(x.code, x.src, x.dst, x.why) for x in got.links if x.rel == "partial"] == [("G", "a2_p1", "a4_p2", "빠진 것: 대가의 공개")]

    def test_only_what_holds_it_is_judged_in_full(self):
        """그 일을 정해 두지 않은 조는 빠짐없이 정했는지 따지지 않는다. 대상이 다르면 비슷한 일을 정했어도 정해 둔 것이 아니다."""
        fake = Fake(duty=self.DUTY, holds=self.holds, covered=self.covered, pick_home=self.PICKED)
        read(docs(), fake)
        assert len(fake.seen["holds"]) > len(fake.seen["covered"]) == 2
        other = Fake(duty=self.DUTY, holds=lambda p: {**self.holds(p), "reach": "other"}, covered=self.covered)
        got, _ = read(docs(), other)
        assert not other.seen["covered"] and not got.req_links

    @pytest.mark.parametrize("reach, held", [("same", True), ("wider", True), ("part", True), ("other", False), ("아무 말", False)])
    def test_whom_the_provision_reaches(self, reach, held):
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=lambda p: {**self.holds(p), "reach": reach}, covered=self.covered))
        assert bool(got.req_links) == held

    @pytest.mark.parametrize("named, held", [("협력사가 만든 광고는", True), ("모든 광고는", False), ("", False)])
    def test_an_exception_needs_a_provision_that_names_what_was_picked_out(self, named, held):
        """앞의 조문에 예외를 두는 새 의무는, 골라낸 것을 따로 말한 조문만 받는다 — 회사의 일반 규정은 예외가 없던 때의 것이다. 글에 없는 구절을 댄 답은 버린다."""
        new = NEW.replace("① 회사는 제휴 매체에", "① 제2조제1항에도 불구하고 회사는 제휴 매체에")
        name = lambda p: {"picked": "제휴 매체에 싣는 광고", "at": at(p, "협력사가 만든 광고") if named and "협력사가 만든" in p else "", "named": named if "협력사가 만든" in p else ""}      # noqa: E731
        fake = Fake(duty=self.DUTY, holds=self.holds, covered=self.covered, **{"except": name})
        got, _ = read([doc(OUT, "2026-01-01"), doc(OUT + new, "2026-06-01"), docs()[2]], fake)
        assert bool(got.req_links) == held
        assert fake.seen["except"] and not [p for p in fake.seen["holds"] if "사전 확인" in p.split("[회사의 조문]")[0]]        # 예외인 의무는 이 질문으로만 묻는다

    def test_an_exception_is_shown_with_what_it_departs_from(self):
        """「제2조제1항 단서에도 불구하고」 면 그 단서만 보여 준다 — 예외가 걸리는 것은 단서가 정한 일이다."""
        out = OUT.replace("① 회사는 광고물을 5년 이상 보존하여야 한다.", "① 회사는 광고물을 5년 이상 보존하여야 한다. 다만, 짧은 문구는 1년만 보존할 수 있다.")
        for word, has, lacks in (("단서에도", "다만, 짧은 문구는 1년만", "5년 이상"), ("본문에도", "5년 이상", "짧은 문구"), ("에도", "5년 이상 보존하여야 한다. 다만", "없는 말")):
            new = NEW.replace("① 회사는 제휴 매체에", f"① 제2조제1항{' ' if word != '에도' else ''}{word} 불구하고 회사는 제휴 매체에")
            fake = Fake()
            read([doc(out, "2026-01-01"), doc(out + new, "2026-06-01"), docs()[2]], fake, CFG)
            (line,) = {ln for p in fake.seen["topic_new"] for ln in p.splitlines() if ln.strip().startswith("(가리킨 글")}
            assert "이 글이 예외를 두는 기준 제2조 제1항" in line and has in line and lacks not in line, line

    def test_when_it_is_done_is_not_judged_here(self):
        """「지체 없이」 같은 말은 보여 주지 않는다 — 보이면 회사가 며칠이라고 정해 둔 것을 「지체 없이가 빠졌다」 고 한다. 의무의 이름에는 그대로 남는다."""
        new = NEW.replace("게시하기 전에 확인하여야", "게시하기 전에 지체 없이 확인하여야")
        duty = lambda p: {"duties": [{"at": at(p, "지체 없이 확인하여야"), "who": "company", "kind": "duty", "name": "제휴 매체 광고의 지체 없는 사전 확인", "quote": "지체 없이 확인하여야 한다"}]}      # noqa: E731
        fake = Fake(duty=duty, holds=lambda p: {**NOTHING["holds"], "reach": "same", "parts": [{"what": "확인", "at": at(p, "게시하기 전에 준법감시인이"), "quote": "준법감시인이 확인"}]}
                    if "게시하기 전에 준법감시인이" in p else NOTHING["holds"], covered=lambda p: {"parts": [{"what": "확인", "at": at(p, "게시하기 전에 준법감시인이"), "quote": "준법감시인이 확인"}], "missing": []})
        got, _ = read([doc(OUT, "2026-01-01"), doc(OUT + new, "2026-06-01"), docs()[2]], fake)
        assert fake.seen["holds"] and fake.seen["covered"] and not any("지체 없" in p.split("[물음]")[0] for k in ("holds", "covered") for p in fake.seen[k])
        assert {q.label for q in got.reqs} == {"제휴 매체 광고의 지체 없는 사전 확인"} and len(got.req_links) == 1

    @pytest.mark.parametrize("said, asked", [
        ("위원은 다음 각 호의 자 중에서 선임하여야 한다.", ["a4"]), ("다음 각 호의 펀드가 산 자산은 우선 평가하여야 한다.", ["a4"]), ("다음 각 호의 어느 하나에 해당하는 절차를 두어야 한다.", ["a4"]),
        ("다음 각 호의 사항을 확인하여야 한다.", ["a4_i1", "a4_i2"]), ("다음 각 호의 어느 하나에 해당하는 행위를 하여서는 아니 된다.", ["a4_i1", "a4_i2"])])
    def test_a_list_of_whom_or_what_is_one_duty(self, said, asked):
        """대상을 늘어놓은 호는 저마다의 의무가 아니다 — 자격 다섯 가지를 늘어놓은 조항이 미반영 의무 다섯 건으로 나왔다."""
        new = OUT + f"제4조(평가) {said}\n1. 부동산에 투자하는 것\n2. 특별자산에 투자하는 것\n"
        fake = Fake(duty=lambda p: {"duties": [{"at": m, "who": "company", "kind": "duty", "name": "평가", "quote": said[-9:-1]} for m in re.findall(r"(?m)^\[(N\d+)\]", p)]})
        _, r = read([doc(OUT, "2026-01-01"), doc(new, "2026-06-01"), docs()[2]], fake)
        assert sorted(k[2] for k in r.duties) == asked

    def test_nothing_held_is_an_answer(self):
        """정해 둔 데가 하나도 없다는 빈 목록은 온전한 답이다 — 실패로 세면 공백인지 모르게 된다."""
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=lambda p: {"target": "", "ours": "", "reach": "other", "parts": []}))
        assert not got.failed and not got.req_links
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=self.holds, covered=lambda p: {"parts": [], "missing": ["확인", "공개"]}))
        assert not got.failed and not got.req_links

    def test_the_new_number_is_not_shown(self):
        """회사의 글이 적은 옛 번호와 새 조문의 번호가 같으면 그것만 보고 같은 것이라 한다."""
        fake = Fake(duty=self.DUTY, holds=self.holds, covered=self.covered)
        read(docs(), fake)
        assert all("[D1] 기준 「제휴 매체」 에 새로 생긴 글" in p and "[D1] 기준 제4조" not in p for k in ("holds", "covered") for p in fake.seen[k])

    def test_every_provision_that_holds_it_in_full_is_tied(self):
        """매뉴얼도 같은 일을 빠짐없이 정했으면 둘 다 받는 조문이다. 빠진 것을 하나라도 적은 답이 절반이면 받는 것이 아니다."""
        manual = doc("1. 외부 광고\n1.1 협력사의 광고는 게시하기 전에 준법감시인이 확인한다.\n", "2026-02-01", "M", "매뉴얼", "InternalManual")
        got, _ = read(docs(manual), Fake(duty=self.DUTY, holds=self.holds, covered=self.covered))
        assert {(x.at[0], x.at[2]) for x in got.req_links} == {("G", "a4"), ("M", "n1-1")}

        def torn(p):
            full = self.covered(p)
            return [full, {**full, "missing": ["대가"]}, {**full, "missing": ["기간"]}]
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=self.holds, covered=torn), votes=3)
        assert not got.req_links and {(x.src, x.dst, x.why) for x in got.links if x.rel == "partial"} >= {("a4", "a4_p1", "빠진 것: 대가")}

    def test_an_answer_without_a_verdict_is_a_failure_not_a_gap(self):
        got, _ = read(docs(), Fake(duty=self.DUTY, holds=self.holds, covered=lambda p: {"parts": self.parts(p)}, pick_home=self.PICKED))
        assert len(got.failed) == 2 and all("이미 받는 조문" in f for f in got.failed) and not got.req_links

    def test_the_duty_stays_the_same_one_in_later_versions(self):
        """다음 개정에서 글이 그대로면 같은 요건이다 — 이름이 바뀌면 지워지고 새로 생긴 것으로 보인다. 글이 바뀌었으면 거기서 그친다."""
        later = doc(OUT + NEW.replace("대가를 공개", "대가와 기간을 공개"), "2026-09-01")
        got, r = read(docs(later), Fake(duty=lambda p: self.DUTY(p) if "협회는 제휴 매체의 목록" in p else {"duties": []}))
        names = {(q.at[1], L.req_name(r.diffs, q.at)) for q in got.reqs}
        assert names == {("2026-06-01", "a4_p1_d1"), ("2026-06-01", "a4_p2_d1"), ("2026-09-01", "a4_p1_d1")}


class TestNumbers:
    INSIDE = {"steps": ["1. 심의를 신청한다", "2. 심사 결과를 받는다"], "theirs": "심사 결과의 통보", "when": "between"}

    @staticmethod
    def when(own: str, other: str, answer: dict, no: dict):
        """회사의 숫자가 든 글에 own 이, 윗문서의 숫자가 든 글에 other 가 있을 때만 그렇다고 한다."""
        def reply(p):
            mine, theirs = numbers(p)
            return answer if own in mine and other in theirs else no
        return reply

    @classmethod
    def same(cls, own: str, other: str):
        return cls.when(own, other, SAME, NOTHING["req"])

    @classmethod
    def lead(cls, own: str, other: str):
        return cls.when(own, other, cls.INSIDE, NOTHING["lead"])

    def test_a_number_is_tied_to_the_number_it_follows(self):
        fake = Fake(req=self.same("마케팅부는 광고물을 ⟦기간⟧ 보관", "광고물을 ⟦기간⟧ 보존"))
        got, _ = read(docs(), fake)
        assert [(x.at[:3], x.to[:3], x.why) for x in got.req_links] == [(("G", "2026-02-01", "a2_p1"), ("K", "2026-01-01", "a2_p1"), "같은 일: 그 일")]

    def test_the_value_is_hidden(self):
        """같은 일인지는 값과 상관이 없다 — 값을 보여 주면 크게 다를 때 아니라고 하고 같으면 맞다고 한다."""
        fake = Fake()
        read(docs(), fake)
        assert fake.seen["req"] and all("5년" not in p and p.count("⟦기간⟧") >= 2 for p in fake.seen["req"])
        assert fake.seen["lead"] and all("영업일" not in p for p in fake.seen["lead"])

    def test_only_the_sentence_that_holds_the_number_is_compared(self):
        """한 항에 숫자가 둘이면 앞의 숫자를 보고 답한다 — 그 숫자가 든 문장만 보여 준다."""
        mine = doc(IN.replace("심의를 신청한다.", "심의를 신청한다. 협회의 결과는 신청한 날부터 3영업일 이내에 온다."), "2026-02-01", "G", "지침", "InternalGuideline")
        fake = Fake()
        read([docs()[0], mine], fake)
        one = next(p for p in fake.seen["req"] if "협회의 결과는" in numbers(p)[0])
        assert "게시 예정일" not in numbers(one)[0] and "게시 예정일 5영업일 전까지" in one.split("[회사 규정의 숫자]")[0]

    def test_a_deadline_that_must_fit_inside_our_lead_time(self):
        """미리 두는 시간은 따로 묻는다 — 그 조의 글을 끝까지 보여 주고, 그 안에 끝나야 하는 일을 먼저 적게 한다."""
        fake = Fake(lead=self.lead("게시 예정일 ⟦기한⟧ 심의를", "신청을 받은 날부터 ⟦기한⟧"))
        got, _ = read(docs(), fake)
        assert [(x.at[2], x.to[2], x.why) for x in got.req_links] == [("a3", "a3", "미리 둔 시간 안에 끝나야 하는 일: 심사 결과의 통보")]
        assert len(fake.seen["lead"]) == 1 and "[N1] 지침 제3조(심의 신청)" in fake.seen["lead"][0] and not any("게시 예정일" in numbers(p)[0] for p in fake.seen["req"])

    def test_our_upper_lead_time_comes_before_the_deadline_inside_it(self):
        both = OUT.replace("심사 결과를 알린다.", "심사 결과를 알린다.\n제4조(신청) 회사는 게시 예정일 7영업일 전까지 심의를 신청한다.")
        got, _ = read([doc(both, "2026-01-01"), docs()[2]], Fake(lead=self.lead("게시 예정일", "⟦기한⟧")))
        assert [x.to[2] for x in got.req_links] == ["a4"]

    def test_one_of_several_is_the_one_agreed_on_most(self):
        """그렇다고 한 것이 여럿이면 많이 그렇다고 한 것을 고른다 — 앞에 있다고 고르지 않는다. 다만 윗문서도 미리 두게 한 시간은 표가 적어도 먼저다."""
        out = OUT.replace("심사 결과를 알린다.", "심사 결과를 알린다.\n제4조(재심사) 회사는 결과를 받은 날부터 7영업일 이내에 재심사를 청구한다.")
        both = out + "제5조(신청) 회사는 게시 예정일 9영업일 전까지 심의를 신청한다.\n"

        def lead(p):
            theirs = numbers(p)[1]
            n = 3 if "재심사를 청구" in theirs else 2                     # 심사 결과의 통보와 신청은 세 번에 두 번, 재심사는 세 번 모두
            return [self.INSIDE] * n + [NOTHING["lead"]] * (3 - n)
        for text, want in ((out, "a4"), (both, "a5")):
            got, _ = read([doc(text, "2026-01-01"), docs()[2]], Fake(lead=lead), votes=3)
            assert [x.to[2] for x in got.req_links] == [want]

    def test_an_unrelated_lead_time_of_another_document_does_not_win(self):
        """종류가 같은 것을 먼저 고르는 것은 한 문서 안에서만이다 — 회사 규정의 상관없는 「미리 두는 시간」 이 협회의 심사 기한을 밀어내면 안 된다."""
        at = lambda c, u: (c, "1", u, 0)      # noqa: E731
        link = lambda c, u, share: L.ReqLink(at("G", "a8"), "implements", at(c, u), "", share)      # noqa: E731
        own, sro = (True, link("R", "a18", 2 / 3)), (False, link("K", "a44", 1.0))
        assert L.Reader.choose([own, sro]).to[0] == "K" and L.Reader.choose([sro, own]).to[0] == "K"
        assert L.Reader.choose([(False, link("K", "a44", 1.0)), (True, link("K", "a50", 2 / 3))]).to[2] == "a50"
        assert L.Reader.choose([(False, link("K", "a44", 1.0)), (True, link("R", "a18", 1.0))]).to[0] == "R"

    def test_numbers_too_are_tied_to_the_nearest_only(self):
        """매뉴얼의 점검 횟수는 지침의 것을, 지침의 것은 새로 생긴 기준의 것을 따른다 — 매뉴얼과 기준 사이는 그래프의 경로가 잇는다."""
        new = OUT + "제4조(점검) 회사는 광고물을 연 1회 이상 점검하여야 한다.\n"
        mine = doc(IN + "제6조(점검) 마케팅부는 광고물을 반기마다 1회 이상 점검한다.\n", "2026-02-01", "G", "지침", "InternalGuideline")
        manual = doc("1. 점검\n1.1 담당자는 광고물을 분기마다 1회 이상 점검한다.\n", "2026-02-01", "M", "매뉴얼", "InternalManual")
        got, _ = read([doc(OUT, "2026-01-01"), doc(new, "2026-06-01"), mine, manual], Fake(req=self.same("점검", "점검")))
        assert {(x.at[0], x.to[0]) for x in got.req_links} == {("M", "G"), ("G", "K")} and got.dropped["요건 잇기: 사이의 문서를 거쳐 이미 이어졌다"] == 1

    def test_a_value_left_to_another_provision(self):
        out = [doc(OUT + "제4조(재심사) 회사는 결과를 받은 날부터 7영업일 이내에 재심사를 청구한다.\n", "2026-01-01"), docs()[2]]
        fake = Fake(defer=lambda p: {"says": "기준에 맡김", "to": at(p, "7영업일 이내에 재심사"), "name": "재심사 청구 기한", "quote": "기준에서 정하는 바에 따른다"})
        got, _ = read(out, fake)
        assert len(fake.seen["defer"]) == 1                                       # 그런 말이 있는 조문만 묻는다
        me = ("G", "2026-02-01", "a5", -1)
        assert [(q.at, q.kind, q.direction, q.unit_of, q.label) for q in got.reqs] == [(me, "Deadline", "AtMost", "BusinessDay", "재심사 청구 기한")]
        assert [(x.at, x.rel, x.to[2]) for x in got.req_links] == [(me, "defersTo", "a4")]

    def test_a_copied_number_and_the_names(self):
        mine = doc(IN.replace("심의를 신청한다.", "심의를 신청한다. 협회의 결과는 신청한 날부터 3영업일 이내에 온다."), "2026-02-01", "G", "지침", "InternalGuideline")
        fake = Fake(req=self.same("협회의 결과는 신청한 날부터", "신청을 받은 날부터"), label=lambda p: {"names": [{"at": "N1", "name": "첫 숫자"}]},
                    copied=lambda p: {"who": [{"at": at(p, "3영업일 이내에 온다"), "side": "them", "quote": "협회의 결과는 신청한 날부터"}]})
        got, _ = read([docs()[0], mine], fake)
        exact = [m for m in got.marks if m.direction]
        assert [(m.at[:3], m.direction) for m in exact] == [(("G", "2026-02-01", "a3"), "Exactly")]
        assert "「5년간」" not in fake.seen["copied"][0]                              # 값이 같아도 이어지지 않은 숫자는 묻지 않는다
        assert sum(1 for m in got.marks if m.label == "첫 숫자") == 1

    def test_a_new_number_finds_the_ones_we_already_have(self):
        new = OUT + "제4조(점검) 회사는 광고물의 보존 상태를 3년 이상 점검 기록으로 보존하여야 한다.\n"
        got, _ = read([doc(OUT, "2026-01-01"), doc(new, "2026-06-01"), docs()[2]],
                      Fake(req=self.same("마케팅부는 광고물을 ⟦기간⟧", "점검 기록으로 보존")))
        assert [(x.at[2], x.to[1:3]) for x in got.req_links] == [("a2_p1", ("2026-06-01", "a4"))]


class TestTags:
    def test_topics_go_to_the_article_and_the_narrower_one_wins(self):
        def topic(p):
            tag = at(p, "제2조(자료 관리)")
            return {"topics": [{"at": tag, "does": "보관", "topic": t, "quote": "광고물을 5년간 보관"} for t in ("T1", "T2")] + [{"at": tag, "topic": "T9", "quote": "광고물을"}]}
        got, _ = read(docs(), Fake(topic=topic), CFG)
        assert [(t.unit, t.kind, t.key) for t in got.tags] == [("a2", "TOPIC", "t_keep")]

    @staticmethod
    def about(rows: dict[str, tuple[str, str, str]]):
        """새 글마다 (무엇에 대한 것인가의 주제, 시키는 일의 주제, 근거 문구)."""
        def reply(p):
            for text, (a, d, q) in rows.items():
                if text in p.split("[조문]")[1]:
                    return {"about": "그것", "about_topic": a, "does": "그 일", "does_topic": d, "quote": q}
            return NOTHING["topic_new"]
        return reply

    def test_what_a_new_provision_is_about_and_what_it_asks_for(self):
        """무엇에 대한 글인지와 무엇을 시키는지를 따로 묻고 둘 다 적는다. 윗주제와 아랫주제를 골랐으면 아랫주제만, 없는 주제와 글에 없는 근거는 버린다."""
        cfg = {**CFG, "topic": {**CFG["topic"], "t_pay": {"label": "대가"}}}
        fake = Fake(topic_new=self.about({"게시하기 전에 확인하여야": ("T1", "T3", "제휴 매체에 싣는 광고"), "대가를 공개하여야": ("T1", "T2", "지급한 대가를"), "협회는 제휴 매체의 목록": ("T9", "T1", "글에 없는 말")}))
        got, _ = read(docs(), fake, cfg)
        assert {(t.code, t.version, t.unit, t.key) for t in got.tags} == {("K", "2026-06-01", "a4_p1", "t_ad"), ("K", "2026-06-01", "a4_p1", "t_pay"), ("K", "2026-06-01", "a4_p2", "t_keep")}
        assert len(fake.seen["topic_new"]) == 3 and not any("[N1] 기준 제4조(제휴 매체)" in p for p in fake.seen["topic_new"])

    def test_a_heading_takes_what_its_parts_share(self):
        """아랫단위가 있는 새 단위는 묻지 않는다 — 아랫단위의 절반 넘게가 함께 가진 주제가 그 주제다."""
        rows = {"게시하기 전에 확인하여야": ("T1", "", "제휴 매체에 싣는 광고"), "대가를 공개하여야": ("T1", "", "지급한 대가를")}
        got, _ = read(docs(), Fake(topic_new=self.about(rows)), CFG)
        assert {(t.unit, t.key) for t in got.tags} == {("a4_p1", "t_ad"), ("a4_p2", "t_ad"), ("a4", "t_ad")}
        got, _ = read(docs(), Fake(topic_new=self.about({**rows, "대가를 공개하여야": ("", "T2", "지급한 대가를")})), CFG)
        assert {(t.unit, t.key) for t in got.tags} == {("a4_p1", "t_ad"), ("a4_p2", "t_keep")}

    def test_only_the_one_who_does_or_decides_it_is_responsible(self):
        def role(part):
            return lambda p: {"roles": [{"at": at(p, "준법감시인이 확인한다"), "duty": "확인", "role": "R1", "part": part, "quote": "준법감시인이 확인한다"},
                                        {"at": at(p, "마케팅부장은 게시"), "duty": "신청", "role": "R7", "part": "does", "quote": "마케팅부장은 게시"}]}
        for part, want in (("does", [("a4", "ROLE", "R_comp")]), ("approves", [("a4", "ROLE", "R_comp")]), ("named", [("a4", "ROLE", "R_comp")]), ("told", []), ("mention", [])):
            fake = Fake(role=role(part))
            got, _ = read(docs(), fake, CFG)
            assert [(t.unit, t.kind, t.key) for t in got.tags] == want, part
        assert "나온 역할: R1 준법감시인" in fake.seen["role"][0]

    def test_a_role_outside_the_company_is_not_responsible(self):
        role = lambda p: {"roles": [{"at": at(p, "준법감시인이 확인한다"), "duty": "확인", "role": "R1", "part": "does", "quote": "준법감시인이 확인한다"}]}      # noqa: E731
        got, _ = read(docs(), Fake(role=role, outside=lambda p: {"sides": [{"no": at(p, "준법감시인"), "is": "밖의 기관", "side": "out"}]}), CFG)
        assert not got.tags

    @pytest.mark.parametrize("text, want", [
        ("준법감시인의 승인을 받은 광고를 대장에 적는다.", True), ("준법감시인이 승인한 광고안과 같은지 본다.", True), ("준법감시인의 승인 내역을 붙인다.", True),
        ("결과를 준법감시인에게 보고한다.", True), ("준법감시인과 협의하여 정한다.", True),
        ("준법감시인의 승인을 받은 뒤에 제작을 시작한다.", False), ("준법감시인의 승인을 받는다.", False), ("준법감시인이 승인한다.", False),
        ("준법감시인이 확인하고, 다시 준법감시인에게 보고한다.", False), ("담당자가 적는다.", False)])
    def test_a_name_that_only_stands_beside_the_work(self, text, want):
        """말의 모양만 보고 아는 것 — 이미 끝난 승인을 꾸미는 말과, 보고나 협의를 받는 상대. 나온 자리가 모두 그럴 때만이다."""
        assert L.aside(text, "준법감시인") is want

    def test_what_the_wording_tells_is_not_asked(self):
        more = "제6조(보고) 마케팅부는 결과를 준법감시인에게 보고한다.\n제7조(정의) 이 지침에서 \"심의\"란 준법감시인이 광고를 살펴보는 일을 말한다.\n"
        fake = Fake()
        read([*docs()[:2], doc(IN + more, "2026-02-01", "G", "지침", "InternalGuideline")], fake, CFG)
        asked = "\n".join(fake.seen["role"])
        assert "게시하기 전에 준법감시인이 확인한다" in asked and "준법감시인에게 보고한다" not in asked and "살펴보는 일" not in asked

    SCOPES = {**CFG, "scope": {"sc_all": {"label": "금융투자업"}, "sc_a": {"label": "사모펀드", "broader": "sc_all"}, "sc_b": {"label": "투자중개업자", "broader": "sc_all"}},
              "company": {"licenses": ["sc_a"]}}

    def test_a_scope_is_read_once_and_written_in_every_version(self):
        more = "제5조(사모펀드) 사모펀드의 광고물은 따로 보존한다.\n제6조(그 밖) 사모펀드규정에 따른 서류는 제외한다.\n"
        fake = Fake(scope=lambda p: words(p, "what"))
        got, _ = read([doc(OUT + more, "2026-01-01"), doc(OUT + NEW + more.replace("그 밖", "기타"), "2026-06-01"), docs()[2]], fake, CFG)
        assert {(t.code, t.version, t.unit, t.kind, t.key) for t in got.tags} == {("K", v, "a5", "SCOPE", "sc_a") for v in ("2026-01-01", "2026-06-01")}
        assert len(fake.seen["scope"]) == 1 and "사모펀드규정" not in fake.seen["scope"][0]            # 규범의 이름 속에 든 말은 묻지 않는다

    def test_only_what_narrows_the_provision_is_its_scope(self):
        """지켜야 하는 회사나 다루는 것을 좁힌 말만 적용 범위다 — 거래하는 상대로 나온 말에 범위를 적으면 회사가 지켜야 할 조문이 「해당 없음」 이 된다."""
        more = "제5조(위탁) 회사는 사모펀드를 운용할 때 투자중개업자를 고르는 기준을 둔다.\n"
        fake = Fake(scope=lambda p: words(p, "what", only=("S1",)))
        got, _ = read([doc(OUT + more), docs()[2]], fake, self.SCOPES)
        assert "S1 「사모펀드」, S2 「투자중개업자」" in fake.seen["scope"][0] and [(t.unit, t.key) for t in got.tags] == [("a5", "sc_a")]

    def test_a_scope_that_covers_the_whole_company_is_not_asked(self):
        fake = Fake()
        read([doc(OUT + "제5조(윤리) 회사는 금융투자업을 영위할 때 윤리강령을 지킨다.\n"), docs()[2]], fake, self.SCOPES)
        assert not fake.seen["scope"]

    def test_every_word_must_be_answered(self):
        """나온 말 가운데 하나라도 빠뜨린 답은 온전한 답이 아니다."""
        more = "제5조(위탁) 회사는 사모펀드를 운용할 때 투자중개업자를 고르는 기준을 둔다.\n"
        fake = Fake(scope=lambda p: {**words(p, "what"), "words": words(p, "what")["words"][:1]})
        got, _ = read([doc(OUT + more), docs()[2]], fake, self.SCOPES)
        assert not got.tags and any("적용 범위" in f for f in got.failed)


class TestTerms:
    def test_a_new_term_and_the_name_we_already_use(self):
        new = OUT + '제4조(정의) 이 기준에서 "제휴 매체"란 회사와 계약을 맺고 광고를 싣는 자를 말한다.\n'
        mine = doc(IN + '제6조(정의) 이 지침에서 "협력사"란 회사와 계약하여 광고를 만들거나 싣는 업체를 말한다.\n', "2026-02-01", "G", "지침", "InternalGuideline")
        fake = Fake(term=lambda p: {"terms": [{"b": at(p, "「협력사」"), "is": "업체", "same": at(p, "「제휴 매체」"), "why": "계약을 맺고 광고를 싣는 자"}]})
        got, _ = read([doc(OUT, "2026-01-01"), doc(new, "2026-06-01"), mine], fake)
        assert [(t.code, t.unit, t.label, t.to, t.to_version, t.to_unit, t.to_label) for t in got.terms] == [("G", "a6", "협력사", "K", "2026-06-01", "a4", "제휴 매체")]
        assert fake.effort["term"] == {"medium"}

    def test_a_term_whose_meaning_changed_is_compared_as_it_was(self):
        """회사의 용어는 바뀌기 전의 뜻을 받아 적은 것이다 — 바뀐 뜻과 비교하면 다르다고 한다."""
        said = '제4조(정의) 이 기준에서 "상장증권"이란 증권시장에 상장된 주식{}을 말한다.\n'
        mine = doc(IN + '제6조(정의) 이 지침에서 "상장주식"이란 증권시장에 상장된 주식을 말한다. 상장지수펀드는 뺀다.\n', "2026-02-01", "G", "지침", "InternalGuideline")
        fake = Fake(term=lambda p: {"terms": [{"b": at(p, "「상장주식」"), "is": "주식", "same": at(p, "「상장증권」"), "why": "상장된 주식"}]})
        got, _ = read([doc(OUT + said.format(""), "2026-01-01"), doc(OUT + said.format("과 상장지수증권"), "2026-06-01"), mine], fake)
        assert [(t.label, t.to_version, t.to_label) for t in got.terms] == [("상장주식", "2026-01-01", "상장증권")]
        assert all("상장지수증권" not in p for p in fake.seen["term"])

    def test_a_change_the_rules_left_open_stays_open(self):
        """규칙이 정하지 못한 개정의 성격은 묻지 않는다 — 비워 두면 여러 단계로 퍼지고, 틀린 성격이 붙으면 영향 받는 조문이 빠진다."""
        new = OUT.replace("회사는 심의에 쓴 문서를 함께 보존하여야 한다.", "회사는 심의에 쓴 문서와 그 사본, 담당자의 의견을 모두 정리하여 함께 보존하여야 한다.")
        got, r = read([doc(OUT, "2026-01-01"), doc(new, "2026-06-01"), docs()[2]], Fake())
        (change,) = r.diffs[("K", "2026-06-01")].changes
        assert change.change_type == "Amended" and not change.aspects and not got.events


class TestScore:
    """정답과 비교해 세는 법(`di_llm_score`) — 채점이 틀리면 추출이 틀린 것으로 읽게 된다."""

    @staticmethod
    def scored(wrong: tuple = (), maybe: tuple = ()) -> dict:
        """표본 원고를 다 맞히는 답으로 읽은 것에 wrong(내부 조, 윗문서의 조)을 더해 잰다. maybe 는 정답에 「애매」 로 적어 둔 것."""
        corpus = Corpus.load(str(SAMPLE))
        got, lib = X.extract_space(X.xdocs_of(corpus), roles=X.names_of(corpus.roles), scopes=X.names_of(corpus.scopes))
        diffs = D.diff_space(got, lib)
        reading = asyncio.run(L.read_space(corpus.space, got, lib, diffs, sample_reader().ask, votes=1))
        reading.links += [L.Link("G03", "2025-05-01", a, "R01", "2025-03-01", b, "implements", "그렇게도 볼 수 있다") for a, b in wrong]
        records = corpus.records
        corpus.records = lambda d: {**records(d), "maybes": [{"unit": f"G03_{a}", "kind": "implements", "to": f"R01_{b}"} for a, b in maybe]}
        return score(corpus, got, diffs, reading)

    def test_a_perfect_reader(self):
        """남는 둘은 읽기의 몫이 아니다: 규칙이 이미 (같은 값의 다른 숫자에) 이은 요건은 다시 묻지 않고, 역할은 정답이 조에 · 읽은 것은 그 말이 적힌 항에 적혀 있다."""
        got = self.scored()
        assert {k: t.truth - t.found for k, t in got.items() if t.truth != t.found} == {"reqs": 1, "roles": 1}
        assert got["roles"].missed == [("", ("R01_a31", "CCO"))] and got["roles"].extra == [("", ("R01_a31_p2", "CCO"))]
        assert not [k for k, t in got.items() if t.got != t.right and k not in ("implements_at", "roles")]
        assert len(report(got).splitlines()) == len(LABELS) + 1

    def test_what_may_be_read_either_way_counts_neither_way(self):
        clean, wrong, either = (self.scored(*x)["implements"] for x in ((), ([("a5", "a31")],), ([("a5", "a31")], [("a5", "a31")])))
        assert (wrong.got, wrong.right, wrong.truth) == (clean.got + 1, clean.right, clean.truth)
        assert (either.got, either.right, either.truth) == (clean.got, clean.right, clean.truth)


class TestSteadiness:
    def whole(self) -> Fake:
        return Fake(implements=lambda p: moved(p, *TestImplements.ROWS), duty=TestNewDuties.DUTY, holds=TestNewDuties.holds, covered=TestNewDuties.covered, pick_home=TestNewDuties.PICKED,
                    req=TestNumbers.same("마케팅부는 광고물을", "광고물을 ⟦기간⟧ 보존"), lead=TestNumbers.lead("게시 예정일", "신청을 받은 날부터"),
                    topic_new=TestTags.about({"게시하기 전에 확인하여야": ("T1", "", "제휴 매체에 싣는 광고")}))

    def test_the_result_does_not_depend_on_the_order_of_the_documents(self):
        a, b = read(docs(), self.whole(), CFG)[0], read(docs()[::-1], self.whole(), CFG)[0]
        assert a == b and all(getattr(a, n) for n in ("links", "tags", "reqs", "req_links", "events"))

    def test_what_was_kept_comes_back_the_same(self):
        got, _ = read(docs(), self.whole(), CFG)
        assert L.Reading.load(json.loads(json.dumps(got.dump(), ensure_ascii=False))) == got

    def test_the_questions_that_are_hard_to_judge_get_more_thought(self):
        fake = self.whole()
        read(docs(), fake, CFG)
        hard = {k for k, e in fake.effort.items() if e == {"medium"}}
        assert hard == {"covered", "lead", "topic_new"} and {"low"} == set().union(*(e for k, e in fake.effort.items() if k not in hard))
