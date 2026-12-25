#!/usr/bin/env python
"""문서 변경 영향도 분석 — 원고 폴더의 문서를 추출하고 개정판을 비교해 테이블(`DIA_*`)에 저장한다 (설계 docs/design/10 6절).

    ./venv/bin/python scripts/di_load.py <원고 폴더> --space own --graph DI_OWN --label "가상 회사 문서 세트" --pdf <PDF 폴더>
    ./venv/bin/python scripts/di_load.py --drop own          # 문서 세트를 지운다(문서 · 조문 · 추출한 사실 전부, 되돌릴 수 없다)
    ./venv/bin/python scripts/di_load.py --list              # 올라와 있는 문서 세트

  원고 폴더   `app/di_manuscript.py` 형식의 원고와 space.toml. 원고의 **정답은 넣지 않는다** — 글에서 규칙으로 추출하고 비교한 것만 넣는다(정답은 품질을
              재는 데만 쓴다). 개정의 이름과 시행일은 화면에서 문서를 올리는 사람이 넣는 값이라 머리말의 것을 쓴다
  --pdf       `scripts/di_make_pdf.py` 가 찍은 PDF 폴더. 주면 앱과 같은 길(pdfplumber)로 읽는다
  --replace   이미 있는 문서 세트면 문서를 모두 지우고 다시 넣는다(안 주면 거부한다). 예시 질문 · 정답표 · 실행 이력은 남고, LLM 이 추출한 것은 사라진다
              — 이어서 scripts/di_llm.py. 그래프가 있으면 「낡음」 으로 적어 두니 그다음에 scripts/di_sync.py
  --drop      그래프가 있으면 거부한다 — 먼저 scripts/di_sync.py 로 그래프를 지운다(테이블만 지우면 그래프가 주인 없이 남는다)

한 트랜잭션이다: 넣고 → 테이블에서 다시 읽어 넣기 전의 것과 비교하고 → 같을 때만 커밋한다. 다르면 되돌리고 종료 코드 1.
Mac 과 운영이 같은 DB 를 쓴다 — 여기서 넣은 것은 운영에서도 보인다(화면이 생긴 뒤에는).
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_diff as D  # noqa: E402
from app import di_extract as X  # noqa: E402
from app import di_store as T  # noqa: E402
from app import di_vector as Z  # noqa: E402
from app.database import connect_standalone  # noqa: E402
from app.di_graph import DiError, Space  # noqa: E402


async def list_spaces(conn) -> None:
    rows = await T._rows(conn, "SELECT s.space_key, s.graph_prefix, s.label, s.graph_status, (SELECT COUNT(*) FROM dia_doc d WHERE d.space_key = s.space_key) "
                               "FROM dia_space s ORDER BY s.space_key")
    for key, prefix, label, status, n in rows:
        print(f"{key:14s} {prefix:16s} 문서 버전 {n:3d}개 · 그래프 {status} · {label}")
    if not rows:
        print("올라와 있는 문서 세트가 없습니다.")


async def load(conn, args) -> int:
    sp = Space(args.space, args.graph, args.label or args.space)          # 세트의 키와 그래프 이름의 규칙을 여기서 확인한다
    started = time.time()
    tallies, got, lib, corpus = X.check_corpus(args.folder, args.pdf)
    print(f"추출: 문서 {len(corpus.series)}건 · 버전 {len(got)}개 · {'PDF 에서' if args.pdf else '원고의 글에서'} · {time.time() - started:.1f}초")
    print(X.report(tallies))
    started = time.time()
    diffs = D.diff_space(got, lib)
    revised = [vd for vd in diffs.values() if vd.prev is not None]
    if revised:
        print(f"개정판 비교 {len(revised)}건 · {time.time() - started:.1f}초")
        print(D.report(D.score(corpus, got, diffs)))
    for vd in revised:
        rev = corpus.doc(vd.code, vd.version).revision or {}
        vd.given(rev.get("label"), str(rev["effective"]) if rev.get("effective") else None)
    files = {(r["code"], r["version"]): r["file"] for r in json.loads((Path(args.pdf) / "manifest.json").read_text(encoding="utf-8"))} if args.pdf else {}
    there = (await T._rows(conn, "SELECT COUNT(*) FROM dia_doc WHERE space_key = :k", k=sp.key))[0][0]
    if there and not args.replace:
        print(f"이미 있는 문서 세트입니다({sp.key}, 문서 버전 {there}개) — 다시 넣으려면 --replace")
        return 1
    started = time.time()
    was = await T.read_graph_roles(conn, sp.key)
    links = await T.clear_docs(conn, sp.key) if there else {}
    await T.save_space(conn, sp.key, sp.prefix, sp.label, corpus.space)
    for code, version in sorted(got):
        d = corpus.doc(code, version)
        await T.put_doc(conn, sp.key, got[(code, version)].doc,
                        T.DocMeta(filename=files.get((code, version), ""), owner=d.owner, scopes=list(d.scopes), partial=d.partial))
    await T.put_facts(conn, sp.key, got, lib)
    await T.put_diffs(conn, sp.key, diffs)
    linked = sum([await Z.link(conn, sp.key, *k, doc) for k, doc in links.items()])
    if was:                                                       # 그래프의 기준 버전을 이어 간다 — 잊으면 다음 반영이 처음부터 다시 만든다
        await T.keep_graph_roles(conn, sp.key, was)
    diff = T.differences(got, await T.read_space(conn, sp.key)) + T.diff_differences(diffs, await T.read_diffs(conn, sp.key))
    if diff:
        await conn.rollback()
        print(f"테이블에서 다시 읽은 것이 넣은 것과 다릅니다({len(diff)}곳) — 되돌렸습니다.")
        print("\n".join(diff[:20]))
        return 1
    await conn.commit()
    print(f"저장: {time.time() - started:.1f}초 — 다시 읽은 것이 넣은 것과 같다. 줄 수: "
          + " · ".join(f"{t.upper()} {n:,}" for t, n in (await T.counts(conn, sp.key)).items()))
    if linked:
        print(f"Vector Search 의 문서 {linked}건은 그대로 연결했습니다 — 글이 바뀌었으면 다시 올리세요: ./venv/bin/python scripts/di_vector.py {sp.key} --pdf <PDF 폴더> --replace")
    if was:
        print(f"그래프가 이제 낡았습니다 — 이어서 반영하세요: ./venv/bin/python scripts/di_sync.py {sp.key}")
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser(description="원고 폴더의 문서를 추출하고 개정판을 비교해 테이블에 저장한다")
    ap.add_argument("folder", nargs="?", help="원고 폴더")
    ap.add_argument("--space", help="문서 세트의 키(영문 소문자)")
    ap.add_argument("--graph", help="그래프 이름의 머리(DI_<코드>)")
    ap.add_argument("--label", help="문서 세트의 이름")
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
            if await T.read_graph_roles(conn, args.drop):
                print(f"그래프가 있습니다 — 먼저 그래프를 지우세요: ./venv/bin/python scripts/di_sync.py {args.drop} --drop")
                return 1
            gone = await T.drop_space(conn, args.drop)
            await conn.commit()
            print(f"문서 세트 {args.drop}: {'지웠습니다' if gone else '없습니다'}")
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
