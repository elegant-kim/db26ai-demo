#!/usr/bin/env python
"""문서 변경 영향도 분석 — 원고 묶음의 문서를 뽑아 표(`DI_*`)에 넣는다 (설계 docs/design/10 6절).

    ./venv/bin/python scripts/di_load.py <원고 폴더> --space own --graph DI_OWN --label "가상 회사 묶음" --pdf <PDF 폴더>
    ./venv/bin/python scripts/di_load.py --drop own          # 묶음을 지운다(문서 · 조문 · 뽑은 사실 전부, 되돌릴 수 없다)
    ./venv/bin/python scripts/di_load.py --list              # 올라와 있는 묶음

  원고 폴더   `app/di_manuscript.py` 형식의 원고와 space.toml. 원고의 **정답은 넣지 않는다** — 글에서 규칙으로 뽑은 것만 넣는다(정답은 품질을 재는 데만 쓴다)
  --pdf       `scripts/di_make_pdf.py` 가 찍은 PDF 폴더. 주면 앱과 같은 길(pdfplumber)로 읽는다
  --replace   이미 있는 묶음이면 문서를 모두 지우고 다시 넣는다(안 주면 거부한다)

한 트랜잭션이다: 넣고 → 표에서 다시 읽어 뽑은 것과 견주고 → 같을 때만 커밋한다. 다르면 되돌리고 종료 코드 1.
Mac 과 운영이 같은 DB 를 쓴다 — 여기서 넣은 것은 운영에서도 보인다(화면이 생긴 뒤에는).
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_extract as X  # noqa: E402
from app import di_store as T  # noqa: E402
from app.database import connect_standalone  # noqa: E402
from app.di_graph import DiError, Space  # noqa: E402


async def list_spaces(conn) -> None:
    rows = await T._rows(conn, "SELECT s.space_key, s.graph_prefix, s.label, s.graph_status, (SELECT COUNT(*) FROM di_doc d WHERE d.space_key = s.space_key) "
                               "FROM di_space s ORDER BY s.space_key")
    for key, prefix, label, status, n in rows:
        print(f"{key:14s} {prefix:16s} 문서 판 {n:3d} · 그래프 {status} · {label}")
    if not rows:
        print("올라와 있는 묶음이 없습니다.")


async def load(conn, args) -> int:
    sp = Space(args.space, args.graph, args.label or args.space)          # 묶음 키와 그래프 이름의 규칙을 여기서 확인한다
    started = time.time()
    tallies, got, lib, corpus = X.check_corpus(args.folder, args.pdf)
    print(f"뽑기: 문서 {len(corpus.series)}건 · 판 {len(got)}개 · {'PDF 에서' if args.pdf else '원고의 글에서'} · {time.time() - started:.1f}초")
    print(X.report(tallies))
    files = {(r["code"], r["version"]): r["file"] for r in json.loads((Path(args.pdf) / "manifest.json").read_text(encoding="utf-8"))} if args.pdf else {}
    there = (await T._rows(conn, "SELECT COUNT(*) FROM di_doc WHERE space_key = :k", k=sp.key))[0][0]
    if there and not args.replace:
        print(f"묶음 {sp.key} 에 문서 판이 {there}개 있습니다 — 다시 넣으려면 --replace")
        return 1
    started = time.time()
    if there:
        await T.drop_space(conn, sp.key)
    await T.save_space(conn, sp.key, sp.prefix, sp.label, corpus.space)
    for code, version in sorted(got):                                     # 판의 차례대로 — 첫 판의 자리가 정체성이 된다
        d = corpus.doc(code, version)
        await T.put_doc(conn, sp.key, got[(code, version)].doc,
                        T.DocMeta(filename=files.get((code, version), ""), owner=d.owner, scopes=list(d.scopes), partial=d.partial))
    await T.put_facts(conn, sp.key, got, lib)
    diff = T.differences(got, await T.read_space(conn, sp.key))
    if diff:
        await conn.rollback()
        print(f"표에서 다시 읽은 것이 뽑은 것과 다릅니다({len(diff)}곳) — 되돌렸습니다.")
        print("\n".join(diff[:20]))
        return 1
    await conn.commit()
    print(f"넣기: {time.time() - started:.1f}초 — 다시 읽어 견준 것과 같다. 줄 수: "
          + " · ".join(f"{t.upper()} {n:,}" for t, n in (await T.counts(conn, sp.key)).items()))
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser(description="원고 묶음의 문서를 뽑아 표에 넣는다")
    ap.add_argument("folder", nargs="?", help="원고 폴더")
    ap.add_argument("--space", help="묶음 키(영문 소문자)")
    ap.add_argument("--graph", help="그래프 이름의 머리(DI_<코드>)")
    ap.add_argument("--label", help="묶음의 이름")
    ap.add_argument("--pdf", help="PDF 폴더")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--drop", metavar="키")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if not (args.list or args.drop or (args.folder and args.space and args.graph)):
        ap.error("원고 폴더와 --space · --graph 를 주거나, --list · --drop 가운데 하나를 준다")
    conn = await connect_standalone(call_timeout_ms=120000)
    try:
        if args.list:
            await list_spaces(conn)
            return 0
        if args.drop:
            gone = await T.drop_space(conn, args.drop)
            await conn.commit()
            print(f"묶음 {args.drop}: {'지웠습니다' if gone else '없습니다'}")
            return 0 if gone else 1
        return await load(conn, args)
    except (T.StoreError, DiError) as e:
        await conn.rollback()
        print(f"넣지 않았습니다 — {e}")
        return 1
    finally:
        await conn.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
