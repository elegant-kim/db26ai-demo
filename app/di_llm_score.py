"""문서 변경 영향도 분석 — LLM 으로 추출한 것을 원고의 정답과 비교한다. 추출은 `app/di_llm.py`, 부르는 쪽은 `scripts/di_llm.py --check`. 설계 `docs/design/10` 6.6.

세는 법
  · 이행과 주제는 **조**까지만 맞으면 맞은 것이다. 어느 항인지는 표의 다음 줄에 따로 센다 — 영향을 받는 조문을 찾는 데는 조가, 고칠 자리를 짚는 데는 항이 쓰인다.
  · 정답에 「애매」 라고 적어 둔 것(원고의 `@maybe`)은 맞은 것으로도 틀린 것으로도 세지 않는다. 사람마다 다르게 볼 수 있는 것을 정답이나 오답이라고 우기면 점수가 뜻을 잃는다.
  · 책임 역할과 주제는 내부 문서의 것만 본다(외부 문서에서는 신설 조문의 주제만 읽는다).
DB · LLM 을 쓰지 않는다 — 이미 읽은 것(`di_llm.Reading`)을 받는다.
"""
from __future__ import annotations

from collections.abc import Iterable

from app.di_diff import VersionDiff
from app.di_extract import Extraction, Tally
from app.di_llm import Reading, ReqAt

LABELS = {"implements": "이행(조)", "implements_at": "  이행(항까지)", "topics": "주제(내부 조)", "topics_new": "주제(신설 조문)", "roles": "책임 역할", "scopes": "적용 범위",
          "reqs": "요건 잇기", "defers": "맡긴 값", "copied": "옮겨 적은 값", "duties": "새 의무", "covered": "이미 받는 조문", "terms": "같은 용어"}


def score(corpus, got: dict[tuple[str, str], Extraction], diffs: dict[tuple[str, str], VersionDiff], reading: Reading) -> dict[str, Tally]:
    """정답(`Corpus.records`)과 비교한다. 규칙이 이미 이은 요건은 뺀다 — LLM 에게 묻지 않는 것이다."""
    out = {k: Tally() for k in LABELS}

    def add(name: str, truth: Iterable, mine: Iterable, maybe: Iterable = ()) -> None:
        truth, mine = set(truth), set(mine)
        mine -= set(maybe) - truth
        t = out[name]
        t.truth, t.found, t.same = len(truth), len(truth & mine), len(truth & mine)
        t.got, t.right = len(mine), len(truth & mine)
        t.missed, t.extra = ([("", k) for k in sorted(rows, key=str)] for rows in (truth - mine, mine - truth))

    keys = {k: vd.keys for k, vd in diffs.items()}
    recs = {(d.code, d.version): corpus.records(d) for vs in corpus.series.values() for d in vs}
    inner = {k for k in got if got[k].doc.internal}
    born = {f"{k[0]}_{c.unit}" for k, vd in diffs.items() for c in vd.changes if c.change_type == "Added"}
    home = {f"{k[0]}_{keys[k][u.addr]}": f"{k[0]}_{keys[k][u.top.addr]}" for k in got for u in got[k].doc.units}

    def node(code: str, version: str, addr: str) -> str:
        return f"{code}_{keys[(code, version)][addr]}"

    def marked(kind: str, which: Iterable) -> set:
        return {(o["unit"], o["name"]) for k in which for o in recs[k]["others"] if o["kind"] == kind}

    def maybe(kind: str) -> set:
        return {(x["unit"], x["to"]) for r in recs.values() for x in r["maybes"] if x["kind"] == kind}

    def tagged(kind: str, internal: bool | None = None) -> set:
        return {(node(t.code, t.version, t.unit), t.key) for t in reading.tags if t.kind == kind and (internal is None or ((t.code, t.version) in inner) == internal)}

    def tops(pairs: Iterable, both: bool = False) -> set:
        return {(home.get(a, a), home.get(b, b) if both else b) for a, b in pairs}

    truth = {(ln["src"], ln["dst"]) for k in inner for ln in recs[k]["links"] if ln["rel"] == "implements"}
    mine = {(node(x.code, x.version, x.src), node(x.to, x.to_version, x.dst)) for x in reading.links if x.rel == "implements"}
    add("implements", tops(truth, True), tops(mine, True), tops(maybe("implements"), True))
    add("implements_at", truth, mine, maybe("implements"))
    add("topics", tops(marked("topic", inner)), tops(tagged("TOPIC", True)), tops(maybe("topic")))
    add("topics_new", {x for x in marked("topic", recs) if x[0] in born}, tagged("TOPIC", False), maybe("topic"))
    add("roles", marked("role", inner), tagged("ROLE"), maybe("role"))
    add("scopes", marked("scope", recs), tagged("SCOPE"), maybe("scope"))

    # 요건의 이름은 추출한 것과 정답이 다르다 — (자리, 숫자의 글)로 맞춘다. 값이 없는 의무는 자리만으로
    spot = {q["req"]: (q["unit"], q["text"] if q["value"] is not None else None) for k in sorted(recs, reverse=True) for q in recs[k]["reqs"]}

    def at(req: ReqAt) -> tuple[str, str | None]:
        code, version, unit, start = req
        return node(code, version, unit), next((q.text for q in got[(code, version)].reqs if (q.unit, q.start) == (unit, start)), None)

    rows = [(k, q) for k in recs for q in recs[k]["reqs"]]
    add("reqs", {(spot[q["req"]], spot[y]) for k, q in rows for y in q["implements"] if not q["by_rule"] and q["value"] is not None and y in spot},
        {(at(r.at), at(r.to)) for r in reading.req_links if r.rel == "implements" and r.at[3] >= 0 and node(*r.to[:3]) not in born})
    add("defers", {(spot[q["req"]], spot[y]) for _, q in rows for y in q["defers"] if y in spot}, {(at(r.at), at(r.to)) for r in reading.req_links if r.rel == "defersTo"})
    add("copied", {spot[q["req"]] for k, q in rows if q["direction"] == "Exactly" and k in inner}, {at(m.at) for m in reading.marks if m.direction})
    add("duties", {q["unit"] for _, q in rows if q["kind"] == "Duty" and q["unit"] in born}, {node(*q.at[:3]) for q in reading.reqs if q.kind == "Duty" and q.at[:2] not in inner})
    add("covered", {(spot[y][0], q["unit"]) for k, q in rows if k not in inner for y in q["covered"] if y in spot},
        {(node(*r.at[:3]), node(*r.to[:3])) for r in reading.req_links if r.rel == "implements" and node(*r.to[:3]) in born}, {(b, a) for a, b in maybe("covered")})
    named = {w["term"]: (w["defined_by"], w["label"]) for k in sorted(recs) for w in recs[k]["terms"]}
    add("terms", {(named[y], named[w["term"]]) for r in recs.values() for w in r["terms"] for y in w["covered"] if y in named},
        {((node(x.code, x.version, x.unit), x.label), (node(x.to, x.to_version, x.to_unit), x.to_label)) for x in reading.terms})
    return out


def report(tallies: dict[str, Tally]) -> str:
    """추출의 품질 표(글)."""
    rows = ["무엇                    정답   찾음  재현   |  결과   맞음  정밀"]
    for k, label in LABELS.items():
        t = tallies[k]
        rec, pre = ("  -  " if v is None else f"{v:5.3f}" for v in (t.recall, t.precision))
        rows.append(f"{label:<{22 - sum(1 for ch in label if ord(ch) > 0x2e80)}} {t.truth:5d} {t.found:5d}  {rec}  | {t.got:5d} {t.right:5d}  {pre}")
    return "\n".join(rows)
