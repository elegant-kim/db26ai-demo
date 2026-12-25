#!/usr/bin/env python
"""문서 변경 영향도 분석 — 테이블(`DIA_*`)의 문서 세트를 RDF 그래프에 반영한다 (설계 docs/design/10 6.3).

    ./venv/bin/python scripts/di_sync.py own                               # 그래프와 비교해 다른 만큼만 고친다(처음이면 만든다)
    ./venv/bin/python scripts/di_sync.py own --base XS=2026-07-01        # 기준 버전을 정한다(문서마다 하나씩, 안 주면 가장 최근 개정의 바로 앞)
    ./venv/bin/python scripts/di_sync.py own --rebuild                     # 비교하지 않고 처음부터 만든다
    ./venv/bin/python scripts/di_sync.py --status own                      # 상태만 본다
    ./venv/bin/python scripts/di_sync.py --drop own                        # 그래프를 지운다(테이블은 그대로)

  --upto 문서=버전   어느 버전의 개정까지 변경으로 볼지(안 주면 마지막 버전까지)
  --force            다른 쪽이 만드는 중이라고 적혀 있어도 시작한다(만들던 프로세스가 죽은 것이 확실할 때)

처음 만들기는 문서 열 건(트리플 7천 건)에 2~3분, 개정판만 더한 뒤의 반영은 몇 초다. 같은 이름(`DI_<코드>_…`)의 그래프만 만들고 지운다.
Mac 과 운영이 같은 DB 를 쓴다 — 여기서 만든 그래프는 운영에서도 보인다(화면이 생긴 뒤에는).
"""
import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import di_store as T  # noqa: E402
from app import di_sync as S  # noqa: E402
from app.database import connect_standalone  # noqa: E402


async def show_step(d: dict) -> None:
    if d["status"] != "running":
        rows = f" {d['rows']:,}건" if d.get("rows") else ""
        print(f"  {d['elapsed_ms'] / 1000:7.1f}초  {d['label']}{rows}" + (f" — 실패: {d['error']}" if d["status"] == "failed" else ""), flush=True)


def versions(pairs: list[str]) -> dict[str, str]:
    out = {}
    for p in pairs:
        code, _, version = p.partition("=")
        if not version:
            raise SystemExit(f"문서=버전 꼴로 줍니다: {p}")
        out[code] = version
    return out


async def show(key: str) -> int:
    conn = await connect_standalone(call_timeout_ms=60_000)
    try:
        st = await S.graph_state(conn, key)
    finally:
        await conn.close()
    print(f"{key} · {st['label']} — {st['graph_status']}" + (f" · 만든 때 {st['built_at']}" if st["built_at"] else "")
          + (f" · {st['running_for']}초째 만드는 중" if st["running_for"] is not None else ""))
    for g in st["graphs"]:
        print(f"  {g['name']:16s} {g['label']:12s} {'없음' if not g['exists'] else format(g['triples'], ',') + '건'}")
    inf = st["inferred"]
    print(f"  {inf['name']:16s} {'추론':12s} {'없음' if not inf['exists'] else format(inf['triples'], ',') + '건 · ' + str(inf['status'])}")
    print(f"  {st['collection']['name']:16s} {'그래프 묶음':12s} {'있음' if st['collection']['exists'] else '없음'}")
    if st["note"]:
        print(f"  메모: {st['note']}")
    return 0


async def main() -> int:
    ap = argparse.ArgumentParser(description="문서 세트를 RDF 그래프에 반영한다")
    ap.add_argument("space", help="문서 세트의 키")
    ap.add_argument("--base", action="append", default=[], metavar="문서=버전")
    ap.add_argument("--upto", action="append", default=[], metavar="문서=버전")
    ap.add_argument("--rebuild", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--drop", action="store_true")
    args = ap.parse_args()
    try:
        if args.status:
            return await show(args.space)
        if args.drop:
            out = await S.drop_graph(args.space, force=args.force, on_step=show_step)
            print(f"그래프를 지웠습니다({out['dropped']}단계)" + (f" — 남은 오브젝트: {', '.join(out['leftovers'])}" if out["leftovers"] else ""))
            return 0
        out = await S.sync_space(args.space, base=versions(args.base), upto=versions(args.upto), rebuild=args.rebuild, force=args.force, on_step=show_step)
    except (S.SyncError, T.StoreError) as e:
        print(f"반영하지 못했습니다 — {e}")
        return 1
    how = {"build": "처음부터 만들었다", "extend": "더했다", "replace": "층을 바꿨다", "finish": "마무리했다", "none": "고칠 것이 없다"}[out["how"]]
    print(f"{how} — {out['why']} · {out['elapsed_ms'] / 1000:.1f}초 · 상태 {out['graph_status']}")
    print("기준 버전: " + " · ".join(f"{c} {v}" for c, v in out["base"].items()))
    print("변경으로 본 개정: " + (" · ".join(out["revisions"]) or "없음"))
    print("트리플: " + " · ".join(f"{g['label']} {g['triples']:,}" for g in out["graphs"]) + f" · 추론 {out['inferred']['triples']:,}")
    print(f"한 단계 관계 {out['edges']:,}(LLM 에 기대는 것 {out['edges_llm']:,}) · 부분-전체 {out['parts']:,}")
    for n in out["notes"]:
        print(f"메모: {n}")
    for k, n in out["skipped"].items():
        print(f"넣지 않은 것: {k} {n:,}건")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
