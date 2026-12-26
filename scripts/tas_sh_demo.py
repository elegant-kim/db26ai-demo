#!/usr/bin/env python
"""TAS 검색 공간 `sh_demo` 의 대조와 게시 — 정의의 정본은 app/tas.py.

    ./venv/bin/python scripts/tas_sh_demo.py --show               # 검색 공간 ID · 게시된 내용의 요약
    ./venv/bin/python scripts/tas_sh_demo.py --check              # 게시된 내용 = 정의인가 (다르면 종료 코드 1)
    ./venv/bin/python scripts/tas_sh_demo.py --publish <버전 라벨>  # 정의를 새 버전으로 게시

게시는 게시 버전을 복제 → 비우기 → 넣기 → 게시의 차례다. 검색 공간을 삭제하는 호출은 없다(다시 만들 권한이 없다).
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import oracledb  # noqa: E402

from app import tas  # noqa: E402
from app.database import connect_standalone  # noqa: E402

P = tas.PACKAGE
VALUE_SET_KEYS = ("description", "default_value", "use_user_as_default", "use_matched_synonym_in_result", "use_stemming_for_matching", "use_llm")


def norm_value_sets(items: list[dict]) -> dict:
    """비교용 — 순서(값 · 동의어)는 보지 않는다(내보내기가 늘어놓는 차례가 다르다)."""
    return {v["name"]: {**{k: v.get(k) for k in VALUE_SET_KEYS}, "regex_expressions": v.get("regex_expressions") or [],
                        "values": {x["value"]: sorted(x["synonyms"]) for x in v["values"]}} for v in items}


def norm_targets(items: list[dict]) -> dict:
    return {t["title"]: {"descriptions": t["descriptions"], "sql": t["target_action"]["sql"],
                         "inputs": sorted((i["name"], i["resolved_default"], i["target_value_set"]) for i in t["target_action"].get("target_inputs") or []),
                         "regexes": t.get("regexes") or [], "sample_queries": sorted(t["sample_queries"]), "tags": sorted(t.get("tags") or [])}
            for t in items}


def differences(kind: str, ours: dict, theirs: dict) -> list[str]:
    out = [f"{kind} 정의에만 있음: {n}" for n in sorted(ours.keys() - theirs.keys())]
    out += [f"{kind} 게시에만 있음: {n}" for n in sorted(theirs.keys() - ours.keys())]
    for name in sorted(ours.keys() & theirs.keys()):
        keys = [k for k in ours[name] if ours[name][k] != theirs[name][k]]
        if keys:
            out.append(f"{kind} 다름: {name} — {', '.join(keys)}")
    return out


async def _text(cur, call: str, **binds) -> str:
    out = cur.var(str, 4000)
    await cur.execute(f"BEGIN :o := {P}{call}; END;", {"o": out, **binds})
    return out.getvalue()


async def _published(cur) -> tuple[str, str]:
    sid = await _text(cur, "get_search_space_id(:n)", n=tas.SPACE)
    return sid, await _text(cur, "get_published_search_space_version_id(:s)", s=sid)


async def _export(cur, version: str) -> tuple[list, list]:
    a, b = cur.var(oracledb.DB_TYPE_CLOB), cur.var(oracledb.DB_TYPE_CLOB)
    await cur.execute(f"BEGIN {P}bulk_export_all(:v, :a, :b); END;", {"v": version, "a": a, "b": b})
    return tuple([json.loads(await x.getvalue().read()) for x in (a, b)])


async def _publish(conn, cur, label: str) -> None:
    _, source = await _published(cur)
    out = cur.var(str, 4000)
    await cur.execute(f"BEGIN {P}clone_search_space_version(:s, :l, :o); END;", {"s": source, "l": label, "o": out})
    version = out.getvalue()
    await conn.commit()
    print(f"초안 {version} (원본 {source})")
    n1, n2 = cur.var(int), cur.var(int)
    await cur.execute(f"BEGIN {P}cleanup_all_existing(:v, :a, :b); END;", {"v": version, "a": n1, "b": n2})
    await conn.commit()
    print(f"초안 비움: 대상 {n1.getvalue()} · 값 집합 {n2.getvalue()}")
    await cur.execute(f"BEGIN {P}bulk_import_all(:v, :a, :b); END;",
                      {"v": version, "a": await conn.createlob(oracledb.DB_TYPE_CLOB, json.dumps(tas.VALUE_SETS, ensure_ascii=False)),
                       "b": await conn.createlob(oracledb.DB_TYPE_CLOB, json.dumps(tas.TARGETS, ensure_ascii=False))})
    await conn.commit()
    ok = cur.var(oracledb.DB_TYPE_BOOLEAN)
    await cur.execute(f"BEGIN :o := {P}publish_search_space_version(:v); END;", {"o": ok, "v": version})
    await conn.commit()
    print(f"게시 {ok.getvalue()} · 버전 {version}")


async def main(args) -> int:
    conn = await connect_standalone(call_timeout_ms=600000)
    try:
        cur = conn.cursor()
        if args.publish:
            await _publish(conn, cur, args.publish)
            return 0
        sid, version = await _published(cur)
        values, targets = await _export(cur, version)
        if args.show:
            print(f"검색 공간 {tas.SPACE} · ID {sid} · 게시 버전 ID {version}")
            for v in values:
                print(f"  값 집합 {v['name']}: 값 {len(v['values'])}개, 기본값 {v.get('default_value')}")
            for t in targets:
                print(f"  대상 {t['title']}: 예시 질문 {len(t['sample_queries'])}개")
            return 0
        diff = (differences("값 집합", norm_value_sets(tas.VALUE_SETS), norm_value_sets(values))
                + differences("대상", norm_targets(tas.TARGETS), norm_targets(targets)))
        for line in diff:
            print(line)
        print("다름" if diff else f"같음 — 값 집합 {len(values)} · 대상 {len(targets)}")
        return 1 if diff else 0
    finally:
        await conn.rollback()
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--show", action="store_true")
    group.add_argument("--check", action="store_true")
    group.add_argument("--publish", metavar="버전 라벨")
    sys.exit(asyncio.run(main(parser.parse_args())))
