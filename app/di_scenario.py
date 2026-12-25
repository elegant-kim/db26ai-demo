"""문서 변경 영향도 분석 — 예시 질문과 정답표를 테이블(DIA_SCENARIO · DIA_ANSWER)에 둔다. 설계 `docs/design/10` 10.2 · 11.2.

문서 세트마다 다르고 받은 문서의 내용이 들어 있어 코드에 적지 않는다 — `scripts/di_scenario.py` 가 파일(TOML)에서 넣는다.
  예시 질문  scenario_key = ask:01 …            label = 질문, note = 유형(화면이 유형끼리 묶는다)
  정답표     scenario_key = compare:<개정 조>    label = 그 조의 이름, 줄마다 grade = fix · check · ok, note = {how, fact, why}
정답표의 모양과 세는 법은 `di_compare_score`(파일의 모양 그대로 돌려준다).
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict

from app import di_compare as C
from app import di_compare_score as S
from app import di_store as T

ASK, COMPARE = "ask:", "compare:"
KEY_MAX = 30                     # DIA_SCENARIO.scenario_key 의 길이


async def put(conn, key: str, questions: Sequence[str] | None = None, truth: dict | None = None) -> dict[str, int]:
    """준 것만 통째로 바꿔 넣는다. 질문은 「유형 | 질문」 이거나 질문만. 커밋은 부르는 쪽이 한다."""
    out = {}
    if questions is not None:
        await T._run(conn, "DELETE FROM dia_scenario WHERE space_key = :s AND scenario_key LIKE 'ask:%'", s=key)
        rows = [(kind.strip(), text.strip()) for kind, _, text in (q.rpartition("|") for q in questions)]
        out["questions"] = await T._many(conn, "INSERT INTO dia_scenario (space_key, scenario_key, label, note, sort_order) VALUES (:s, :k, :l, :t, :n)",
                                         [{"s": key, "k": f"{ASK}{i:02}", "l": text, "t": kind or None, "n": i} for i, (kind, text) in enumerate(rows, 1) if text])
    if truth is not None:
        await T._run(conn, "DELETE FROM dia_scenario WHERE space_key = :s AND scenario_key LIKE 'compare:%'", s=key)
        out["answers"] = 0
        for i, g in enumerate(truth["group"], 1):
            name = COMPARE + g["node"]
            if len(name) > KEY_MAX:
                raise T.StoreError(f"정답표의 조 이름이 깁니다: {g['node']}")
            await T._run(conn, "INSERT INTO dia_scenario (space_key, scenario_key, label, sort_order) VALUES (:s, :k, :l, :n)", s=key, k=name, l=g.get("label") or g["node"], n=100 + i)
            [(sid,)] = await T._rows(conn, "SELECT scenario_id FROM dia_scenario WHERE space_key = :s AND scenario_key = :k", s=key, k=name)
            rows = [(n, grade, {k: v for k, v in x.items() if v}) for grade in (C.FIX, C.CHECK) for n, x in g.get(grade, {}).items()] + [(n, "ok", {}) for n in g.get("ok", {}).get("nodes", [])]
            out["answers"] += await T._many(conn, "INSERT INTO dia_answer (scenario_id, node, answer_type, grade, note) VALUES (:i, :n, 'compare', :g, :o)",
                                            [{"i": sid, "n": n, "g": grade, "o": json.dumps(x, ensure_ascii=False)} for n, grade, x in rows])
    return out


async def questions(conn, key: str) -> list[dict[str, str]]:
    return [{"type": kind or "", "text": text} for text, kind in await T._rows(conn, "SELECT label, note FROM dia_scenario WHERE space_key = :s AND scenario_key LIKE 'ask:%' ORDER BY sort_order, scenario_id", s=key)]


async def truth(conn, key: str) -> dict | None:
    """정답표 — `di_compare_score` 가 읽는 모양. 넣은 것이 없으면 None."""
    groups: dict[str, dict] = {}
    for name, node, grade, note in await T._rows(
            conn, "SELECT s.scenario_key, a.node, a.grade, a.note FROM dia_scenario s JOIN dia_answer a ON a.scenario_id = s.scenario_id "
                  "WHERE s.space_key = :s AND s.scenario_key LIKE 'compare:%' ORDER BY s.sort_order, a.node", s=key):
        g = groups.setdefault(name, {"node": name.removeprefix(COMPARE), "fix": {}, "check": {}, "ok": {"nodes": []}})
        if grade == "ok":
            g["ok"]["nodes"].append(node)
        else:
            g[grade][node] = T._unjson(note, {})
    return {"group": list(groups.values())} if groups else None


def score(answer: C.Answer, group: dict | None) -> dict | None:
    """답 하나를 정답표와 대조한 것 — 화면의 「정답 대조」."""
    if group is None:
        return None
    g = S.grade(answer, group)
    want = {k: {f"d:{n}" for n in group.get(k, {})} for k in (C.FIX, C.CHECK)}
    got = asdict(g)
    return {**{k: sorted(got[k]) for k in ("fix", "right", "check", "allowed", "wrong")}, "want_fix": len(want[C.FIX]), "want_check": len(want[C.CHECK]),
            "missed_fix": sorted(want[C.FIX] - g.fix), "missed_check": sorted(want[C.CHECK] - g.check)}
