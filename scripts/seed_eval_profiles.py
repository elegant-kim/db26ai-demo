"""정확도 측정용 Select AI 프로필(EVAL_SH_*)과 FEW 의 Few-shot, SEM 의 Semantic Context 객체.

    ./venv/bin/python scripts/seed_eval_profiles.py              # 없는 것만 만들고, 빠진 Few-shot 만 등록한다
    ./venv/bin/python scripts/seed_eval_profiles.py --recreate   # 삭제하고 다시 만든다
    ./venv/bin/python scripts/seed_eval_profiles.py --drop       # 프로필 · Few-shot · Semantic source · 함수를 삭제한다

프로필 목록의 정본은 app/nl2sql_eval.py(eval_profiles) — BASE · ANNO · FEW · SEM(모델 둘)과 CASE · NOCONS · AUTO(gpt-oss-120b).
속성은 기준 프로필(OCI_SH_GPTOSS · OCI_SH_PROFILE)에서 복사하고 model · annotations · comments 와 설정의 속성만 바꾼다 —
크리덴셜 · 리전 · 구획 · 스키마 이름은 코드에 적지 않는다. comments 는 모두 false(Annotation 의 효과만 보이게).
Semantic Context 는 custom source 다: 함수 EVAL_SH_GLOSSARY(업무 용어집, scope global)와 source EVAL_SH_GLOSSARY_SRC.
Few-shot 은 `feedback_type => 'negative'` + `response => 예시 SQL` 로 등록한다. positive 는
response 를 버리고 LLM 이 그때 만든 SQL 을 저장해(2026-12-25 이 DB 실측 — 16건 모두, 틀린 문장 포함) 정해 둔 예시가 들어가지 않는다.
등록한 뒤 저장된 SQL 을 예시와 대조하고, 다르면 종료 코드 1. 질문마다 SELECT AI 1회(LLM). 다른 프로필은 건드리지 않는다.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.database import connect_standalone  # noqa: E402
from app.feedback import _ensure_mapped, statement_for  # noqa: E402
from app.fewshot import purge_profile_feedback  # noqa: E402
from app.nl2sql_eval import (  # noqa: E402
    EVAL_MODEL_NAMES,
    EVAL_MODELS,
    EVAL_VARIANTS,
    FEWSHOT_EXAMPLES,
    GLOSSARY,
    SEM_FUNCTION,
    SEM_SOURCE,
    eval_profiles,
    profile_settings,
)


class OnePool:
    """앱 함수에 넘기는 풀 모양 — 접속 하나를 차례로 빌려준다(겹쳐 잡지 않는다)."""

    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


async def _rows(conn, sql: str, binds: dict | None = None) -> list:
    with conn.cursor() as cur:
        await cur.execute(sql, binds or {})
        return [tuple([await v.read() if hasattr(v, "read") else v for v in r]) for r in await cur.fetchall()]


async def _call(conn, sql: str, binds: dict) -> None:
    with conn.cursor() as cur:
        await cur.execute(sql, binds)


async def base_attributes(conn, base: str) -> dict:
    rows = await _rows(conn, "SELECT attribute_name, attribute_value FROM user_cloud_ai_profile_attributes WHERE profile_name = :p", {"p": base})
    if not rows:
        raise SystemExit(f"기준 프로필이 없습니다: {base}")
    attrs = {name: str(value) for name, value in rows if value is not None}
    attrs["object_list"] = json.loads(attrs["object_list"])
    return attrs


async def drop(conn, pool, name: str) -> None:
    for suffix in ("FEEDBACK_VECINDEX", "OBJECT_LIST_VECINDEX"):
        index = f"{name}_{suffix}"
        if not await _rows(conn, "SELECT 1 FROM user_cloud_vector_indexes WHERE index_name = :n", {"n": index}):
            continue
        if suffix == "FEEDBACK_VECINDEX":
            removed = await purge_profile_feedback(pool, name)
            print(f"  Few-shot 삭제: {name} ({removed['removed_oracle']}건)")
        await _call(conn, "BEGIN DBMS_CLOUD_AI.DROP_VECTOR_INDEX(index_name => :n, include_data => TRUE, force => TRUE); END;", {"n": index})
        print(f"  벡터 인덱스 삭제: {index}")
    await _call(conn, "BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", {"p": name})
    print(f"  프로필 삭제: {name}")


def glossary_function() -> str:
    """업무 용어집을 그대로 돌려주는 global callback."""
    text = json.dumps(GLOSSARY, ensure_ascii=False)
    if "]'" in text:
        raise SystemExit("용어집에 인용 끝 표시가 들어 있습니다.")
    return f"""CREATE OR REPLACE FUNCTION {SEM_FUNCTION}(p_request IN CLOB) RETURN CLOB IS
BEGIN
  RETURN TO_CLOB(q'[{text}]');
END;"""


async def create_source(conn) -> None:
    with conn.cursor() as cur:
        await cur.execute(glossary_function())
    errors = await _rows(conn, "SELECT text FROM user_errors WHERE name = :n", {"n": SEM_FUNCTION})
    if errors:
        raise SystemExit(f"용어집 함수 컴파일 실패: {errors[0][0]}")
    if await _rows(conn, "SELECT 1 FROM user_ai_semantic_sources WHERE source_name = :n", {"n": SEM_SOURCE}):
        return
    await _call(conn, "BEGIN DBMS_AI_SEM.CREATE_SEMANTIC_SOURCE(source_name => :n, type => 'custom', attributes => :a); END;",
                {"n": SEM_SOURCE, "a": json.dumps({"scope": "global", "global_callback_func": SEM_FUNCTION})})
    print(f"  Semantic source 생성: {SEM_SOURCE} (함수 {SEM_FUNCTION})")


async def drop_source(conn) -> None:
    if await _rows(conn, "SELECT 1 FROM user_ai_semantic_sources WHERE source_name = :n", {"n": SEM_SOURCE}):
        await _call(conn, "BEGIN DBMS_AI_SEM.DROP_SEMANTIC_SOURCE(source_name => :n, force => TRUE); END;", {"n": SEM_SOURCE})
        print(f"  Semantic source 삭제: {SEM_SOURCE}")
    if await _rows(conn, "SELECT 1 FROM user_objects WHERE object_type = 'FUNCTION' AND object_name = :n", {"n": SEM_FUNCTION}):
        with conn.cursor() as cur:
            await cur.execute(f"DROP FUNCTION {SEM_FUNCTION}")
        print(f"  함수 삭제: {SEM_FUNCTION}")


async def stored(conn, name: str) -> dict[str, str]:
    """등록된 Few-shot — {질문 글(SELECT AI 문장): 저장된 SQL}."""
    index = f"{name}_FEEDBACK_VECINDEX"
    if not await _rows(conn, "SELECT 1 FROM user_cloud_vector_indexes WHERE index_name = :n", {"n": index}):
        return {}
    out = {}
    for content, attributes in await _rows(conn, f'SELECT content, attributes FROM "{index}$VECTAB"'):
        a = attributes if isinstance(attributes, dict) else json.loads(str(attributes))
        out[" ".join(str(content).split())] = a.get("response") or ""
    return out


def missing(have: dict[str, str]) -> list[dict]:
    """예시 가운데 없거나 저장된 SQL 이 다른 것."""
    return [x for x in FEWSHOT_EXAMPLES if not any(x["question"] in q and sql == x["sql"] for q, sql in have.items())]


async def register(conn, name: str) -> int:
    """빠진 예시를 등록하고, 저장 결과가 예시와 다른 건수를 돌려준다."""
    with conn.cursor() as cur:
        await cur.execute("BEGIN DBMS_CLOUD_AI.SET_PROFILE(:p); END;", {"p": name})
        have = await stored(conn, name)
        for x in missing(have):
            statement = statement_for(x["question"])
            sql_id = await _ensure_mapped(cur, statement)
            if any(x["question"] in q for q in have):
                await cur.execute("BEGIN DBMS_CLOUD_AI.FEEDBACK(profile_name => :p, sql_text => :t, operation => 'delete'); END;",
                                  {"p": name, "t": statement})
            await cur.execute("""BEGIN DBMS_CLOUD_AI.FEEDBACK(profile_name => :p, sql_text => :t, feedback_type => 'negative',
                                 response => :r, feedback_content => :f, operation => 'add'); END;""",
                              {"p": name, "t": statement, "r": x["sql"], "f": x["note"]})
            # 앱의 「피드백 · Few-shot」 목록에도 보이게
            await cur.execute("DELETE FROM app_ai_feedback WHERE profile_name = :p AND DBMS_LOB.SUBSTR(question, 4000, 1) = :q", {"p": name, "q": x["question"]})
            await cur.execute("""INSERT INTO app_ai_feedback (log_id, profile_name, question, generated_sql, sql_id, feedback_type, feedback_content, corrected_sql, source)
                                 VALUES (NULL, :p, :q, :s, :sid, 'negative', :f, :s, 'FEWSHOT')""",
                              {"p": name, "q": x["question"], "s": x["sql"], "sid": sql_id or None, "f": x["note"]})
            await conn.commit()
            print(f"    {name} 예시 등록: {x['question']}")
    return len(missing(await stored(conn, name)))


async def main(args) -> int:
    conn = await connect_standalone(300000)
    pool = OnePool(conn)
    failed = 0
    try:
        have = {r[0] for r in await _rows(conn, "SELECT profile_name FROM user_cloud_ai_profiles")}
        names, bases = [], {}
        if not args.drop:
            await create_source(conn)
        for name, model_key, variant in eval_profiles():
            cfg, base = EVAL_VARIANTS[variant], EVAL_MODELS[model_key]
            if name in have and (args.drop or args.recreate):
                await drop(conn, pool, name)
                have.discard(name)
            if args.drop:
                continue
            names.append(name)
            if name not in have:
                if base not in bases:
                    bases[base] = await base_attributes(conn, base)
                new = {**bases[base], "model": EVAL_MODEL_NAMES[model_key], "annotations": "true" if cfg["annotations"] else "false",
                       "comments": "false", **cfg.get("attrs", {})}
                await _call(conn, "BEGIN DBMS_CLOUD_AI.CREATE_PROFILE(profile_name => :p, attributes => :a); END;",
                            {"p": name, "a": json.dumps(new, ensure_ascii=False)})
                print(f"  프로필 생성: {name} (기준 {base} · annotations={new['annotations']} · 속성 {cfg.get('attrs', {})})")
            if cfg.get("fewshot"):
                wrong = await register(conn, name)
                failed += wrong
                print(f"  {name}: 예시 {len(FEWSHOT_EXAMPLES)}건 중 저장 내용이 다른 것 {wrong}건")
        if args.drop:
            await drop_source(conn)
        for s in await profile_settings(pool, names):
            print(f"{s['name']}: {s['model']} · annotations={s['annotations']} · comments={s['comments']} · Few-shot {s['fewshot']}건 · {', '.join(s['extra']) or '-'}")
    finally:
        await conn.close()
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--recreate", action="store_true", help="삭제하고 다시 만든다")
    ap.add_argument("--drop", action="store_true", help="프로필 · Few-shot · Semantic source 를 삭제한다")
    sys.exit(asyncio.run(main(ap.parse_args())))
