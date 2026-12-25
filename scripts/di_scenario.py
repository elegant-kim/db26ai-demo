#!/usr/bin/env python
"""문서 변경 영향도 분석 — 화면의 예시 질문과 정답표를 테이블(DIA_SCENARIO · DIA_ANSWER)에 넣는다 (설계 docs/design/10 10.2 · 11.2).

    ./venv/bin/python scripts/di_scenario.py own --questions <질문.txt> --truth <정답표.toml>
    ./venv/bin/python scripts/di_scenario.py own                       # 들어 있는 것을 보인다

  --questions 파일    한 줄에 질문 하나 — 「유형 | 질문」(유형은 화면에서 묶는 이름, 없어도 된다. 빈 줄과 # 으로 시작하는 줄은 건너뛴다)
  --truth 파일        `scripts/di_compare.py --truth` 가 읽는 것과 같은 TOML
준 것만 통째로 바꿔 넣는다. 정답표에는 받은 문서의 내용이 들어 있다 — 파일은 공개 저장소에 두지 않는다.
"""
import argparse
import asyncio
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_scenario as J  # noqa: E402
from app import di_store as T  # noqa: E402
from app.database import connect_standalone  # noqa: E402


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("space")
    ap.add_argument("--questions")
    ap.add_argument("--truth")
    args = ap.parse_args()
    asked = [x for x in Path(args.questions).read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")] if args.questions else None
    truth = tomllib.loads(Path(args.truth).read_text(encoding="utf-8")) if args.truth else None
    conn = await connect_standalone(call_timeout_ms=60_000)
    try:
        await T.graph_row(conn, args.space)
        if asked is not None or truth is not None:
            print("넣은 것:", await J.put(conn, args.space, asked, truth))
        kept = await J.truth(conn, args.space)
        if truth is not None and {g["node"]: {k: g.get(k) for k in ("fix", "check")} for g in kept["group"]} != {g["node"]: {k: {n: {a: b for a, b in x.items() if b} for n, x in g.get(k, {}).items()} for k in ("fix", "check")} for g in truth["group"]}:
            print("다시 읽은 정답표가 넣은 것과 다르다 — 되돌린다")
            await conn.rollback()
            return 1
        await conn.commit()
        for q in await J.questions(conn, args.space):
            print(f"  질문  {q['type']:<12} {q['text']}")
        for g in (kept or {"group": []})["group"]:
            print(f"  정답  {g['node']} — 개정 대상 {len(g['fix'])}, 연동 확인 {len(g['check'])}, 허용 {len(g['ok']['nodes'])}")
    except T.StoreError as e:
        print(e)
        return 1
    finally:
        await conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
