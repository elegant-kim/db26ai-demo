#!/usr/bin/env python
"""문서 변경 영향도 분석 — 영향 분석을 실행하고, 개정 검토 의견을 쓴다 (설계 docs/design/10 5.7 · 5.8).

    ./venv/bin/python scripts/di_impact.py own                                # 분석하고 내규 정비 목록을 적는다
    ./venv/bin/python scripts/di_impact.py own --advice --out <폴더>           # 개정 검토 의견까지 쓰고(LLM) 보고서 초안을 남긴다
    ./venv/bin/python scripts/di_impact.py own --truth <정비 목록.toml>        # 사람이 정해 둔 정비 목록과 비교한다(다르면 종료 코드 1)

  --revision d:rev_… …     볼 개정(없으면 그래프에 반영된 개정 전부)
  --advice                 정비할 조마다 개정안 · 사유 · 확인할 사항을 쓴다. 답은 DB 의 Select AI chat 프로필(OCI Generative AI)이 한다 — 조항의 글이 그리로 간다
  --only 조항 …            그 조와, 먼저 써야 하는 상위 조만 쓴다(그래프의 짧은 이름 — G03_a8)
  --advice-from 파일        앞서 남긴 의견(advice.json)을 쓴다 — LLM 을 부르지 않는다. --only 와 함께 주면 그 조만 다시 쓴다
  --advice-truth 파일       개정안의 글을 정해 둔 기준과 비교한다
  --out 폴더                impact.json(분석) · advice.json(의견) · report.md(보고서 초안). 받은 문서의 글이 들어 있다 — 공개 저장소에 두지 않는다
  --parallel 12            동시에 보낼 질문의 수(그 수만큼 DB 접속을 연다)

DB 에는 아무것도 쓰지 않는다(읽기와 LLM 호출만).
"""
import argparse
import asyncio
import json
import sys
import time
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_advice as V  # noqa: E402
from app import di_analyze as A  # noqa: E402
from app import di_impact as E  # noqa: E402
from app import di_impact_score as S  # noqa: E402
from app import di_report as W  # noqa: E402
from app import di_store as T  # noqa: E402
from app.database import connect_standalone  # noqa: E402
from app.llm_client import ChatPool  # noqa: E402


async def advise(key: str, result: E.Result, m: A.Material, args) -> V.Advices:
    prior = V.load(json.loads(Path(args.advice_from).read_text(encoding="utf-8"))) if args.advice_from else None
    if prior and not args.only:
        return prior
    conn = await connect_standalone(call_timeout_ms=60_000)
    try:
        docs = await T.read_docs(conn, key)
    finally:
        await conn.close()
    nodes = {f"d:{n.removeprefix('d:')}" for n in args.only} if args.only else None
    if nodes:                                                     # 먼저 써야 하는 상위 조의 의견이 없으면 그것부터 쓴다
        need = nodes | (V.before(result, m.book, nodes) - set(prior.by_node if prior else ()))
        prior = V.without(prior, nodes, m.book) if prior else None
        nodes = [i.node for i in result.items if i.node in need and i.action in E.TO_DO]
    t0 = time.time()
    async with ChatPool(args.parallel, {"temperature": 0, "max_tokens": 12000}) as chat:
        got = await V.write(result, m.answers, m.book, docs, chat.ask, nodes=nodes, prior=prior, on_step=lambda node, state: print(f"  {time.time() - t0:5.1f}초  {m.book.name(node)} — {state}", flush=True))
    print(f"  {time.time() - t0:5.1f}초  끝")
    return got


def tell(v: dict) -> None:
    """화면에 적는 정비 목록."""
    s = v["summary"]
    print("개정 " + ", ".join(f"「{r['doc_short']}」 {r['label'] or ''} {r['changes']}건" for r in v["revisions"]))
    print(f"정비 대상 {s['todo']}개 조, 문서 {s['documents']}건 — " + ", ".join(f"{a['label']} {a['count']}" for a in s["actions"]))
    for i in v["items"]:
        if i["action"] != E.KEEP:
            f = i["findings"][0]
            print(f"  [{i['action_label']}] {i['name']} {i['title']} — {f['kind_label']}: {f['why']}" + (" (AI 가 읽은 관계)" if f["ai"] else ""))
    for g in v["gaps"]:
        print(f"  [미반영 의무] {g['name']} — 반영 위치 " + ", ".join(p["name"] for p in g["places"][:3]))
    for c in v["conflicts"]:
        print(f"  [내규 간 불일치] {c['lower']['name']} {c['lower']['amount']} — {c['upper']['name']} {c['upper']['amount']}")
    for x in v["excluded"]:
        print(f"  [적용 범위 제외] {x['name']} {x['scope']} — {x['target_name']} {x['target_scope']}")
    for c in v["cautions"]:
        print(f"  ※ {c['text']}")


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("space")
    ap.add_argument("--revision", nargs="+")
    ap.add_argument("--advice", action="store_true")
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--advice-from")
    ap.add_argument("--advice-truth")
    ap.add_argument("--truth")
    ap.add_argument("--out")
    ap.add_argument("--parallel", type=int, default=12)
    args = ap.parse_args()
    t0 = time.time()
    try:
        result, m = await A.run(args.space, args.revision)
    except A.AnalyzeError as e:
        print(e)
        return 1
    print(f"분석 {time.time() - t0:.1f}초(질의 {len(m.queries)}개, 재료 {m.elapsed_ms / 1000:.1f}초)")
    v = W.view(result, m.book)
    tell(v)
    lines = S.score(result, tomllib.loads(Path(args.truth).read_text(encoding="utf-8"))) if args.truth else []
    got = await advise(args.space, result, m, args) if args.advice or args.advice_from else None
    if got is not None:
        for node, a in got.by_node.items():
            print(f"  [{V.kinds_of(a)}] {m.book.name(node)} — {a.head}" + (f" (검사에 걸린 채 남은 것 {len(a.issues)})" if a.issues else "") + (f" — {a.failed}" if a.failed else ""))
        if args.advice_truth:
            lines += S.score_advice(got, tomllib.loads(Path(args.advice_truth).read_text(encoding="utf-8")))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        dump = lambda name, data: (out / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")      # noqa: E731
        dump("impact.json", v)
        if got is not None:
            dump("advice.json", got.dump())
        (out / "report.md").write_text(W.markdown(v, W.advice_view(got, m.book) if got else None), encoding="utf-8")
        print(f"남긴 것: {out}")
    if lines:
        print(S.report(lines))
    return 0 if all(x.ok for x in lines) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
