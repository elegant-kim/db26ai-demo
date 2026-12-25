"""② AI Vector Search 정확도 측정 — DB · LLM 없이(가짜 검색)."""
import asyncio
import unicodedata

import pytest

from app import vector_eval as ev


def chunk(file="Guide_A.pdf", page=3, text="환매수수료는 30일 안에 부과한다", cid=1):
    return {"chunk_id": cid, "source_file": file, "page_num": page, "chunk_text": text}


class TestHit:
    def test_문서는_대소문자_무시_부분_일치(self):
        assert ev.is_hit({"doc": "guide_a"}, chunk())
        assert not ev.is_hit({"doc": "guide_b"}, chunk())

    def test_자모가_풀린_파일_이름(self):
        assert ev.is_hit({"doc": "약관"}, chunk(file=unicodedata.normalize("NFD", "카드약관.pdf")))

    def test_쪽(self):
        assert ev.is_hit({"doc": "guide", "page": "3"}, chunk())
        assert ev.is_hit({"doc": "guide", "page": "2-4"}, chunk())
        assert not ev.is_hit({"doc": "guide", "page": "4"}, chunk())
        assert not ev.is_hit({"doc": "guide", "page": "3"}, chunk(page=None))

    def test_표현은_하나만_있으면_되고_줄바꿈은_공백(self):
        assert ev.is_hit({"doc": "guide", "expect": "벌금|환매수수료"}, chunk())
        assert ev.is_hit({"doc": "guide", "expect": "30일 안에"}, chunk(text="30일\n안에"))
        assert not ev.is_hit({"doc": "guide", "expect": "벌금"}, chunk())

    def test_쪽_형식(self):
        assert ev.page_range("") is None and ev.page_range(None) is None
        for bad in ("a", "4-2", "1,2"):
            with pytest.raises(ValueError):
                ev.page_range(bad)


class TestRank:
    def test_첫_정답의_순위(self):
        chunks = [chunk("x.pdf"), chunk(), chunk()]
        assert ev.first_rank({"doc": "guide"}, chunks) == 2
        assert ev.first_rank({"doc": "none"}, chunks) is None
        assert ev.first_rank({"doc": "guide"}, [chunk("x.pdf")] * 10 + [chunk()]) is None      # 11위는 없음

    def test_건수와_MRR(self):
        m = ev.metrics([1, 3, 10, None])
        assert (m["total"], m["hit1"], m["hit3"], m["hit10"]) == (4, 1, 2, 3)
        assert m["mrr"] == round((1 + 1 / 3 + 1 / 10) / 4, 3)
        assert ev.metrics([])["mrr"] is None


class TestParse:
    def test_CSV_느슨한_머리줄(self):
        rows = ev.parse_file("s.csv", "\ufeff질문,문서,쪽,표현\n물음,guide,3,환매\n,guide,,\n물음,guide,x,\n".encode())
        assert rows[0] == {"row": 1, "question": "물음", "doc": "guide", "page": "3", "expect": "환매", "error": None}
        assert rows[1]["error"] and rows[2]["error"]

    def test_JSON_과_XLSX(self):
        import io

        import openpyxl
        assert ev.parse_file("s.json", b'{"rows":[{"question":"q","doc":"d","page":3}]}')[0]["page"] == "3"
        wb = openpyxl.Workbook()
        wb.active.append(["question", "doc", "page"])
        wb.active.append(["q", "d", 3.0])
        buf = io.BytesIO()
        wb.save(buf)
        assert ev.parse_file("s.xlsx", buf.getvalue())[0]["page"] == "3"

    def test_다른_확장자(self):
        with pytest.raises(ValueError):
            ev.parse_file("s.txt", b"x")

    def test_표본은_쓸_수_있고_문서가_있는_카드만(self):
        card = {"question": "q", "doc_name": "d.pdf", "available": True}
        got = ev.sample_from_cards([card, dict(card), {**card, "available": False, "question": "r"}, {**card, "doc_name": None, "question": "s"}])
        assert got == [{"question": "q", "doc": "d.pdf", "page": "", "expect": ""}]


class TestLimits:
    item = [{"question": "q", "doc": "d"}]

    def check(self, items=None, modes=("vector",), rewrite=False, rerank=False, repeats=1):
        return ev.check_request(self.item if items is None else items, list(modes), rewrite, rerank, repeats)

    def test_한도(self):
        assert self.check() == ""
        assert self.check(rewrite=True, repeats=3) == ""
        assert self.check(items=self.item * 50, modes=ev.MODES, rerank=True, repeats=2) == ""          # 400
        assert self.check(items=self.item * 50, modes=ev.MODES, rerank=True, repeats=3)                # 600
        assert self.check(items=[])
        assert self.check(items=self.item * 51)
        assert self.check(modes=())
        assert self.check(modes=("compare",))
        assert self.check(repeats=2)                                                                   # 스위치를 끄면 1회
        assert self.check(rewrite=True, repeats=4) and self.check(repeats=0)
        assert self.check(items=[{"question": "q", "doc": " "}])


class Fake:
    """검색 · LLM 함수를 바꿔 끼우고 부른 차례를 남긴다."""

    def __init__(self, monkeypatch, delay=0.0):
        self.calls, self.running, self.peak, self.delay = [], 0, 0, delay

        async def search(name, query, n):
            self.running += 1
            self.peak = max(self.peak, self.running)
            await asyncio.sleep(self.delay)
            self.running -= 1
            self.calls.append((name, query, n))
            return {"chunks": [chunk("other.pdf", cid=2), chunk(cid=1)]}

        for attr, name in (("vector_search", "vector"), ("hybrid_search", "hybrid"), ("hybrid_index_search", "hvi"), ("keyword_search", "keyword")):
            async def fn(pool, query, n, name=name):
                return await search(name, query, n)
            monkeypatch.setattr(ev, attr, fn)

        async def docs(pool):
            return [{"filename": "Guide_A.pdf"}]

        async def rewrite(q):
            self.calls.append(("rewrite", q, 0))
            return {"rewritten": q + " (공식)"}

        async def rerank(q, chunks, keep):
            self.calls.append(("rerank", q, keep))
            return {"chunks": list(reversed(chunks))[:keep]}

        monkeypatch.setattr(ev, "list_documents", docs)
        monkeypatch.setattr(ev, "rewrite_query", rewrite)
        monkeypatch.setattr(ev, "rerank_chunks", rerank)


def collect(events):
    async def emit(data, name="step"):
        events.append((name, data))
    return emit


class TestRun:
    def test_재작성과_재정렬은_화면과_같은_차례(self, monkeypatch):
        fake, events = Fake(monkeypatch), []
        items = [{"question": "q", "doc": "guide"}, {"question": "r", "doc": "없는 문서"}]
        done = asyncio.run(ev.run_eval(None, items, ["vector", "hvi"], True, True, 2, collect(events)))
        start = events[0][1]
        assert start["total"] == 4 and start["questions"][1]["error"]
        assert [c[0] for c in fake.calls[:4]] == ["rewrite", "vector", "vector", "rerank"]           # 원래 질문 → 재작성 → 재정렬
        assert fake.calls[1] == ("vector", "q", 20) and fake.calls[2] == ("vector", "q (공식)", 20)
        assert fake.calls[3] == ("rerank", "q", 10)                                                 # 재정렬은 원래 질문
        assert sum(c[0] == "rewrite" for c in fake.calls) == 2                                      # 회차 · 질문마다 한 번
        assert done["searches"] == 4 and done["summary"][0]["total"] == 2 and fake.peak == 1
        assert not ev.EVAL_LOCK.locked()

    def test_검색_오류는_없음과_가른다(self, monkeypatch):
        Fake(monkeypatch)

        async def boom(pool, query, n):
            raise RuntimeError("ORA-00000")

        monkeypatch.setattr(ev, "keyword_search", boom)
        events = []
        done = asyncio.run(ev.run_eval(None, [{"question": "q", "doc": "guide"}], ["keyword"], False, False, 1, collect(events)))
        assert events[1][1]["error"] == "ORA-00000"
        assert done["summary"][0] == {"mode": "keyword", "total": 0, "hit1": 0, "hit3": 0, "hit10": 0, "mrr": None, "errors": 1}

    def test_취소하면_새_검색을_하지_않고_도는_검색이_끝난_뒤_잠금을_푼다(self, monkeypatch):
        fake = Fake(monkeypatch, delay=0.05)

        async def scenario():
            task = asyncio.create_task(ev.run_eval(None, [{"question": "q", "doc": "guide"}] * 3, ["vector"], False, False, 1, collect([])))
            await asyncio.sleep(0.02)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            locked = ev.EVAL_LOCK.locked()
            await asyncio.sleep(0.1)
            return locked, ev.EVAL_LOCK.locked()

        assert asyncio.run(scenario()) == (True, False)
        assert len(fake.calls) == 1
