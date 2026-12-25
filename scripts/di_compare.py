#!/usr/bin/env python
"""문서 변경 영향도 분석 — 같은 개정을 세 방식으로 풀어 비교한다 (설계 docs/design/10 10절).

    ./venv/bin/python scripts/di_compare.py own                                   # 개정된 외부 조항마다 세 방식의 답을 적는다
    ./venv/bin/python scripts/di_compare.py own --runs 5 --truth <정답표.toml>     # 다섯 번 돌려 정답표로 센다
    ./venv/bin/python scripts/di_compare.py own --only XB_a2-10 --methods vector      # 외부 조항 하나만

  --methods …       nlp(Select AI) · vector(AI Vector Search) · ontology(RDF Graph 추론). 안 주면 셋 다
  --question "…"    질문. 안 주면 「이번 개정으로 고치거나 확인해야 하는 내규 조항은 어디이고, 어떻게 고쳐야 하나?」
  --runs 1          LLM 을 부르는 두 방식을 돌릴 횟수 — 답이 매번 조금씩 다르다. 온톨로지 방식은 늘 같은 답이라 한 번만 계산한다
  --advice-from 파일  앞서 남긴 개정 검토 의견(scripts/di_impact.py --advice 의 advice.json). 온톨로지 방식의 「고칠 내용」 으로 쓴다
  --out 폴더         compare.json(답 전부) · compare.txt(센 것). 받은 문서의 글이 들어 있다 — 공개 저장소에 두지 않는다
  --parallel 12     동시에 보낼 질문의 수(그 수만큼 DB 접속을 연다)

벡터 방식은 내규를 ② Vector Search 에 올린 뒤에 돈다(scripts/di_vector.py). DB 에는 아무것도 쓰지 않는다.
"""
import argparse
import asyncio
import contextlib
import json
import sys
import time
import tomllib
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_advice as V  # noqa: E402
from app import di_analyze as A  # noqa: E402
from app import di_ask as K  # noqa: E402
from app import di_compare as C  # noqa: E402
from app import di_compare_score as S  # noqa: E402
from app import di_nlsql as N  # noqa: E402
from app import di_vector as Z  # noqa: E402
from app.database import connect_standalone  # noqa: E402
from app.llm_client import ChatPool  # noqa: E402

LLM_TIMEOUT_MS = 60_000           # 보통 5~20초다. 답이 없으면 끊고 다시 묻는다


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("space")
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--methods", nargs="+", choices=list(C.METHODS), default=list(C.METHODS))
    ap.add_argument("--question", default="")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--truth")
    ap.add_argument("--advice-from")
    ap.add_argument("--out")
    ap.add_argument("--parallel", type=int, default=12)
    args = ap.parse_args()
    try:
        result, m = await A.run(args.space)
    except A.AnalyzeError as e:
        print(e)
        return 1
    book = m.book
    only = {f"d:{n.removeprefix('d:')}" for n in args.only or []}
    cards = [c for c in C.cards(result.changes, book) if not only or c.node in only]
    advices = V.load(json.loads(Path(args.advice_from).read_text(encoding="utf-8"))) if args.advice_from else None
    where, lock, conn = Z.Locator(book), asyncio.Lock(), await connect_standalone(call_timeout_ms=60_000)

    @contextlib.asynccontextmanager
    async def only_one():                                         # 임베딩 모델은 접속마다 올라간다 — 접속 하나를 돌려쓴다
        async with lock:
            yield conn

    async def find(queries):
        async with only_one() as c:
            return await Z.search(c, args.space, queries, where)

    owner, nodes, at = await N.read_nodes(conn, args.space)

    answers: dict[str, list[dict[str, C.Answer]]] = {}            # 방식 → 번마다 {개정 조항: 답}
    t0 = time.time()
    try:
        async with ChatPool(args.parallel, {"temperature": 0, "max_tokens": 12000}, call_timeout_ms=LLM_TIMEOUT_MS) as chat:
            gist = await K.gists(cards, chat.ask) if C.VECTOR in args.methods else {}
            cards = [replace(c, gist=gist.get(c.node, "")) for c in cards]
            tool = N.NlSql(args.space, owner, chat.ask, only_one, nodes, at)
            asked = [(C.NLP, i, C.nlp(args.question, cards, book, chat.ask, tool)) for i in range(args.runs if C.NLP in args.methods else 0)]      # 질문 하나 — 개정 조항마다 돌리지 않는다
            asked += [(C.VECTOR, i, C.vector(c, book, chat.ask, find, question=args.question)) for i in range(args.runs if C.VECTOR in args.methods else 0) for c in cards]
            got = await asyncio.gather(*(x for _, _, x in asked))
        for (k, i, _), a in zip(asked, got, strict=True):
            runs = answers.setdefault(k, [{c.node: C.Answer(k, c.node) for c in cards} for _ in range(args.runs)])
            runs[i].update({x.card or cards[0].node: x for x in (a if isinstance(a, list) else [a])})
    finally:
        await conn.close()
    if C.ONTOLOGY in args.methods:
        near = answers.get(C.VECTOR) or [{}]
        answers[C.ONTOLOGY] = [{c.node: C.ontology(c, result, book, advices, run.get(c.node), shared_ms=m.elapsed_ms) for c in cards} for run in near]
    print(f"{time.time() - t0:.1f}초")
    for c in cards:
        print(f"\n■ 「{c.doc}」 {c.label}({c.title})")
        for k in args.methods:
            a = answers[k][0][c.node]
            print(f"  {C.METHODS[k]} — {(a.elapsed_ms + a.shared_ms) / 1000:.1f}초, 조회 {len(a.found)}개 조, LLM {a.calls}번" + (f" ※ {a.error}" if a.error else ""))
            if a.text:
                print(f"    답: {a.text}")
            for p in a.picks:
                print(f"    [{C.PICKS[p.action]}] {book.name(p.node, title=True)} — {p.change or p.why}")
            for p in a.near:
                print(f"    [검토 후보] {book.name(p.node, title=True)} — 그래프에 관계가 없다. 벡터 검색: {p.why}")
    text = ""
    if args.truth:
        truth = tomllib.loads(Path(args.truth).read_text(encoding="utf-8"))
        if only:                                                  # 고른 외부 조항의 정답만 센다 — 돌리지 않은 것을 놓친 것으로 보이지 않게
            truth["group"] = [g for g in truth["group"] if f"d:{g['node']}" in only]
        text = S.report([S.tally(k, [run.values() for run in answers[k]], truth) for k in args.methods], truth)
        print("\n" + text)
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "compare.json").write_text(json.dumps({k: [{n: asdict(a) for n, a in run.items()} for run in runs] for k, runs in answers.items()}, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "compare.txt").write_text(text + "\n", encoding="utf-8")
        print(f"남긴 것: {out}")
    return 1 if any(a.error for runs in answers.values() for run in runs for a in run.values()) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
