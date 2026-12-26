#!/usr/bin/env python
"""문서 변경 영향도 분석 — 글에 번호로 적히지 않은 관계를 LLM 으로 추출한다 (설계 docs/design/10 6.6).

    ./venv/bin/python scripts/di_llm.py own                              # 테이블의 문서 세트를 읽어 LLM 층에 저장한다
    ./venv/bin/python scripts/di_llm.py --check <원고 폴더> --keep r.json  # 원고의 글을 읽어 정답과 비교하고, 읽은 것을 파일로 남긴다(DB 에 저장하지 않는다)
    ./venv/bin/python scripts/di_llm.py own --from r.json                # 남겨 둔 것을 저장한다 — LLM 을 다시 부르지 않는다

  --pdf 폴더       --check 에서 `scripts/di_make_pdf.py` 가 찍은 PDF 로 읽는다. 테이블에 PDF 로 올렸으면 이렇게 재야 그대로 저장할 수 있다
  --votes 3        같은 질문을 몇 번 물을지 — 절반이 넘게 나온 답만 쓴다
  --parallel 16    동시에 보낼 질문의 수(그 수만큼 DB 접속을 연다). 답은 DB 의 Select AI chat 프로필(OCI Generative AI)이 한다
  --keep 파일       읽은 것을 JSON 으로 남긴다 · --from 파일 남겨 둔 것을 쓴다
  --cache 파일      받은 답을 하나씩 적어 두고, 같은 질문은 다시 묻지 않는다 — 끊겨도 이어서 돌고, 문서 하나나 질문 하나를 고친 뒤에는 달라진 질문만 묻는다.
                   답에는 문서의 글이 들어 있다 — 저장소 밖(또는 gitignore 된 폴더)에 둔다
  --partly         답을 받지 못한 질문이 있어도 저장한다(그 질문의 답은 「없음」 이 아니라 「모름」 이다)
  -v 항목 …         --check 에서 빠진 것과 더 나온 것을 줄줄이 적는다: implements implements_at topics topics_new roles scopes reqs defers copied duties covered terms

저장은 한 트랜잭션이다: 앞의 LLM 층을 걷고 → 넣고 → 테이블에서 다시 읽어 읽은 것과 비교하고 → 같을 때만 커밋한다. 사람이 넣거나 고친 줄은 건드리지 않는다.
저장한 뒤에는 그래프가 「낡음」 이 되니 이어서 scripts/di_sync.py 를 돌린다. Mac 과 운영이 같은 DB 를 쓴다 — 여기서 저장한 것은 운영에서도 보인다(화면이 생긴 뒤에는).
"""
import argparse
import asyncio
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_diff as D  # noqa: E402
from app import di_extract as X  # noqa: E402
from app import di_llm as L  # noqa: E402
from app import di_llm_score as LS  # noqa: E402
from app import di_mapping as M  # noqa: E402
from app import di_store as T  # noqa: E402
from app.database import connect_standalone  # noqa: E402
from app.di_cite import Library  # noqa: E402
from app.llm_client import ChatPool  # noqa: E402


class Kept:
    """받은 답을 파일에 남기는 통로. 같은 질문을 n 번째로 물으면 전에 받은 n 번째 답을 준다(오류는 남기지 않는다 — 다음에 다시 묻는다)."""

    def __init__(self, ask: L.Ask, path: str):
        self.ask_llm, self.path = ask, Path(path)
        self.old, self.used, self.hits = defaultdict(list), Counter(), 0
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                key, answer = json.loads(line)
                self.old[key].append(answer)

    async def ask(self, prompts: list[str], effort: str) -> list[str | Exception]:
        return list(await asyncio.gather(*(self._one(p, effort) for p in prompts)))

    async def _one(self, prompt: str, effort: str) -> str | Exception:
        key = hashlib.sha256(f"{effort}\n{prompt}".encode()).hexdigest()
        n = self.used[key]
        self.used[key] += 1
        if n < len(self.old[key]):
            self.hits += 1
            return self.old[key][n]
        got = (await self.ask_llm([prompt], effort))[0]
        if not isinstance(got, Exception):
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps([key, got], ensure_ascii=False) + "\n")
        return got


async def read(cfg: dict, got: dict, lib: Library, diffs: dict, args) -> L.Reading:
    if args.kept:
        return L.Reading.load(json.loads(Path(args.kept).read_text(encoding="utf-8")))
    started = time.time()
    async with ChatPool(args.parallel, {"temperature": 0, "max_tokens": 12000}) as chat:
        kept = Kept(chat.ask, args.cache) if args.cache else None
        reading = await L.read_space(cfg, got, lib, diffs, kept.ask if kept else chat.ask, votes=args.votes, on_step=lambda text: print(f"  {time.time() - started:6.1f}초  {text}", flush=True))
    print(f"  {time.time() - started:6.1f}초  끝 — 질문 {sum(reading.asked.values()):,}개")
    if kept:
        print(f"           그 가운데 전에 받아 둔 답 {kept.hits:,}개")
    if args.keep:
        Path(args.keep).write_text(json.dumps(reading.dump(), ensure_ascii=False, indent=1), encoding="utf-8")
    return reading


def tell(reading: L.Reading) -> None:
    print("읽은 것: " + " · ".join(f"{name} {n:,}" for name, n in (
        ("이행", sum(x.rel == "implements" for x in reading.links)), ("일부만 정한 조문", sum(x.rel == "partial" for x in reading.links)),
        ("주제 · 역할 · 범위", len(reading.tags)), ("더한 요건", len(reading.reqs)), ("요건 잇기", len(reading.req_links)), ("같은 용어", len(reading.terms)))))
    for why, n in sorted(reading.dropped.items()):
        if n:
            print(f"버린 답: {why} {n:,}건")
    for f in reading.failed:
        print(f"답을 받지 못한 질문: {f}")


async def check(args) -> int:
    _, got, lib, corpus = X.check_corpus(args.check, args.pdf)
    diffs = D.diff_space(got, lib)
    reading = await read(corpus.space, got, lib, diffs, args)
    tell(reading)
    tallies = LS.score(corpus, got, diffs, reading)
    print(LS.report(tallies))
    for key in args.v:
        t = tallies.get(key)
        if t is None:
            print(f"모르는 항목: {key} — {' '.join(LS.LABELS)}")
            continue
        print(f"--- {LS.LABELS[key].strip()}: 빠짐 {len(t.missed)} · 더 나옴 {len(t.extra)}")
        for name, rows in (("빠짐", t.missed), ("더  ", t.extra)):
            for _, row in rows:
                print(" ", name, row)
    return 1 if reading.failed else 0


async def material(key: str) -> tuple:
    """테이블에서 읽은 재료 — (사전, 추출한 것, 개정판 비교, 문서마다의 부서와 범위)."""
    conn = await connect_standalone(call_timeout_ms=120_000)
    try:
        return await T.read_cfg(conn, key), await T.read_space(conn, key), await T.read_diffs(conn, key), await T.read_metas(conn, key)
    finally:
        await conn.close()


async def store(args) -> int:
    cfg, got, diffs, metas = await material(args.space)               # 읽는 몇 분 동안 접속을 잡아 두지 않는다
    if not got:
        print(f"문서가 없는 세트입니다({args.space}) — 먼저 scripts/di_load.py 로 올립니다")
        return 1
    lib = Library([ex.doc for ex in got.values()])
    reading = await read(cfg, got, lib, diffs, args)
    tell(reading)
    if reading.failed and not args.partly:
        print("답을 받지 못한 질문이 있어 저장하지 않았습니다 — 다시 돌리거나, 그대로 저장하려면 --partly")
        return 1
    started = time.time()
    conn = await connect_standalone(call_timeout_ms=120_000)
    try:
        moved = T.differences(got, await T.read_space(conn, args.space)) + T.diff_differences(diffs, await T.read_diffs(conn, args.space))
        if moved:
            print(f"읽는 동안 테이블의 문서가 바뀌었습니다({len(moved)}곳) — 저장하지 않았습니다. 다시 돌리세요")
            return 1
        n = await T.put_llm(conn, args.space, reading, got, lib, diffs)
        want, have, hand = M.from_extraction(args.space, cfg, got, lib, diffs, metas, llm=reading), await T.read_snapshot(conn, args.space), await T.by_hand(conn, args.space)
        if hand:
            print(f"사람이 넣거나 고친 줄이 {hand:,}개 있어, 다시 읽은 것과의 비교는 건너뜁니다")
        elif off := M.differences(want, have):
            await conn.rollback()
            print(f"테이블에서 다시 읽은 것이 읽은 것과 다릅니다({len(off)}곳) — 되돌렸습니다.")
            for line in off[:10]:
                print("  " + line)
            return 1
        await conn.commit()
    except (T.StoreError, M.MappingError, KeyError) as e:              # KeyError = 남겨 둔 것(--from)이 지금의 문서와 맞지 않는다
        await conn.rollback()
        print(f"저장하지 않았습니다 — {type(e).__name__}: {e}")
        return 1
    finally:
        await conn.close()
    print(f"저장: {time.time() - started:.1f}초 — 다시 읽은 것이 넣은 것과 같다. " + " · ".join(f"{t.upper()} {v:,}" for t, v in n.items()))
    print(f"이어서 그래프에 반영하세요: ./venv/bin/python scripts/di_sync.py {args.space}")
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser(description="글에 번호로 적히지 않은 관계를 LLM 으로 추출한다")
    ap.add_argument("space", nargs="?", help="문서 세트의 키 — 읽어서 LLM 층에 저장한다")
    ap.add_argument("--check", metavar="원고 폴더", help="원고의 글을 읽어 정답과 비교한다(저장하지 않는다)")
    ap.add_argument("--pdf", metavar="폴더")
    ap.add_argument("--votes", type=int, default=3)
    ap.add_argument("--parallel", type=int, default=16)
    ap.add_argument("--keep", metavar="파일")
    ap.add_argument("--from", dest="kept", metavar="파일")
    ap.add_argument("--cache", metavar="파일")
    ap.add_argument("--partly", action="store_true")
    ap.add_argument("-v", nargs="*", default=[], metavar="항목")
    args = ap.parse_args()
    if bool(args.space) == bool(args.check):
        ap.error("문서 세트의 키나 --check <원고 폴더> 가운데 하나를 준다")
    return await (check(args) if args.check else store(args))


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
