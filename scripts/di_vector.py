#!/usr/bin/env python
"""문서 변경 영향도 분석 — 문서 세트의 내규를 ② Vector Search 에 올리고 연결한다 (설계 docs/design/10 10.6).

    ./venv/bin/python scripts/di_vector.py own --pdf <PDF 폴더>        # 아직 올리지 않은 내규를 조항 단위로 잘라 올리고 DIA_DOC.vec_doc_id 에 연결한다
    ./venv/bin/python scripts/di_vector.py own                        # 무엇이 연결되어 있나
    ./venv/bin/python scripts/di_vector.py own --find "협회 심사 신청 기한"   # 그 내규들에서 찾아 본다(LLM 을 부르지 않는다)
    ./venv/bin/python scripts/di_vector.py own --drop                 # 이 스크립트가 올려 연결한 문서를 ② 에서 지우고 연결을 푼다

  --pdf 폴더     파일 이름은 테이블의 것(DIA_DOC.filename)과 같아야 한다. 그래프의 기준 버전만 올린다. 외부 규정은 올리지 않는다(찾을 대상이 내규다)
  --replace      이미 올린 것도 지우고 다시 올린다

올린 문서는 ② Vector Search 의 문서 목록에도 보인다(테이블이 같다). 올리는 길도 그 화면과 같다 — `vector_search.upload_document(chunker="clause")`.
"""
import argparse
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import oracledb  # noqa: E402

from app import di_vector as V  # noqa: E402
from app import vector_search as VS  # noqa: E402
from app.config import settings  # noqa: E402
from app.di_book import read_book  # noqa: E402


async def upload(pool, key: str, folder: Path, replace: bool) -> int:
    async with pool.acquire() as conn:
        rows = await V.linked(conn, key)
    missing = [r["filename"] for r in rows if not r["filename"] or not (folder / r["filename"]).is_file()]
    if missing:
        print("PDF 가 없다: " + ", ".join(str(m) for m in missing))
        return 1
    for r in rows:
        if r["vec_doc_id"] and not replace:
            print(f"  {r['title']} — 이미 올라가 있다(문서 {r['vec_doc_id']}, 조각 {r['chunks']}개)")
            continue
        if r["vec_doc_id"]:
            await VS.delete_document(pool, r["vec_doc_id"])
        t = time.time()
        got = await VS.upload_document(pool, str(folder / r["filename"]), r["filename"], chunker="clause")
        async with pool.acquire() as conn:
            await V.link(conn, key, r["code"], r["version"], got["doc_id"])
            await conn.commit()
        print(f"  {r['title']} — 문서 {got['doc_id']}, 조각 {got['chunks_count']}개, 임베딩 {got['embedded_count']}개, {time.time() - t:.1f}초" + (f" ※ {got['warning']}" if got.get("warning") else ""), flush=True)
        if got["not_embedded_count"]:
            return 1
    return 0


async def drop(pool, key: str) -> int:
    async with pool.acquire() as conn:
        rows = [r for r in await V.linked(conn, key) if r["vec_doc_id"]]
    for r in rows:
        if r["vec_filename"] != r["filename"]:                    # 이름이 다르면 이 스크립트가 올린 것이 아니다 — 지우지 않고 연결만 푼다
            print(f"  {r['title']} — 연결된 문서의 이름이 다르다({r['vec_filename']}). 지우지 않고 연결만 푼다")
        else:
            await VS.delete_document(pool, r["vec_doc_id"])
            print(f"  {r['title']} — 문서 {r['vec_doc_id']} 지움")
        async with pool.acquire() as conn:
            await V.link(conn, key, r["code"], r["version"], None)
            await conn.commit()
    return 0


async def show(pool, key: str, find: str | None) -> int:
    async with pool.acquire() as conn:
        rows = await V.linked(conn, key)
        if not rows:
            print(f"문서 세트가 없거나 내규가 없다: {key}")
            return 1
        for r in rows:
            print(f"  {r['title']} ({r['version']}) — " + (f"문서 {r['vec_doc_id']}, 조각 {r['chunks']}개" if r["vec_doc_id"] else "올리지 않았다"))
        if find:
            book = await read_book(conn, key)
            t = time.time()
            for h in (await V.search(conn, key, [find], V.Locator(book)))[0][:10]:
                print(f"  {h.similarity:.4f}  {book.name(h.node, title=True)} — {h.text.split(chr(10), 1)[-1][:70]}")
            print(f"  {time.time() - t:.1f}초")
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("space")
    ap.add_argument("--pdf", type=Path)
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--drop", action="store_true")
    ap.add_argument("--find")
    args = ap.parse_args()
    pool = oracledb.create_pool_async(user=settings.ORACLE_USER, password=settings.ORACLE_PASSWORD, dsn=settings.ORACLE_DSN, config_dir=settings.ORACLE_WALLET_DIR,
                                      wallet_location=settings.ORACLE_WALLET_DIR, wallet_password=settings.ORACLE_WALLET_PASSWORD, min=1, max=2)
    try:
        if args.drop:
            return await drop(pool, args.space)
        if args.pdf:
            return await upload(pool, args.space, args.pdf, args.replace)
        return await show(pool, args.space, args.find)
    finally:
        await pool.close(force=True)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
