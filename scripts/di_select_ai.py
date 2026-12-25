#!/usr/bin/env python
"""규정 문서를 Select AI 로 묻는 데 필요한 DB 설정을 등록한다 (설계 docs/design/10 11.2, 정본 app/di_select_ai.py).

    ./venv/bin/python scripts/di_select_ai.py own                     # 무엇이 등록되어 있나
    ./venv/bin/python scripts/di_select_ai.py own --setup             # 함수, Annotation, Semantic source, 프로필, NL2SQL 예시 질문을 등록한다(여러 번 해도 같다)
    ./venv/bin/python scripts/di_select_ai.py own --comments          # 앱이 쓰는 테이블의 용도를 테이블 주석으로 등록한다(정본 app/table_catalog.py)
    ./venv/bin/python scripts/di_select_ai.py own --ask "질문"        # 질문 원문으로 SQL 을 만들어 본다(LLM 1회, 실행하지 않는다). --terms 면 업무 용어만(LLM 없음)
    ./venv/bin/python scripts/di_select_ai.py own --drop              # 프로필, Semantic source, 함수, 예시 질문을 삭제한다. 주석과 Annotation 은 남긴다

등록한 프로필은 라이브 데모 「문서변경 영향도 (자연어)질의」 와 NL2SQL 메뉴가 함께 쓴다.
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_select_ai as S  # noqa: E402
from app import di_store as T  # noqa: E402
from app import table_catalog as G  # noqa: E402
from app.database import connect_standalone  # noqa: E402


async def main(args: argparse.Namespace) -> int:
    conn = await connect_standalone(call_timeout_ms=120_000)
    try:
        [(owner,)] = await T._rows(conn, "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual")
        if args.comments:
            print(f"테이블 주석 {await G.comment(conn)}건")
        if args.drop:
            for line in await S.drop(conn, args.space):
                print("삭제:", line)
        elif args.setup:
            for line in await S.setup(conn, args.space, owner):
                print("등록:", line)
        if args.ask:
            for t in await S.terms(conn, args.space, args.ask):
                print(f"  {t['term']}: {t['definition'][:150]}")
            if not args.terms:
                print(await S.generate(conn, args.space, args.ask, "showsql"))
            return 0
        got = await S.registered(conn, args.space)
        if not got:
            print(f"등록된 프로필이 없다: {S.profile_name(args.space)}")
            return 0 if args.drop or args.comments else 1
        print(f"{got['profile']}({got['model']}) 테이블 {', '.join(got['tables'])}, 주석 {got['comments']}, Annotation {got['annotations']}, Semantic source {got['source']}")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("space")
    for flag in ("--setup", "--drop", "--comments", "--terms"):
        p.add_argument(flag, action="store_true")
    p.add_argument("--ask", metavar="질문")
    sys.exit(asyncio.run(main(p.parse_args())))
