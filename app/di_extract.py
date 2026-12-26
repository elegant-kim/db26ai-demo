"""문서 변경 영향도 분석 — 규칙으로 뽑기를 묶음 단위로 돌리고, 정답과 견준다. 설계 `docs/design/10` 6.1 · 6.4. DB · LLM 을 쓰지 않는다.

  글의 줄(`di_pdftext`) → 조문 단위(`di_split`) → 인용(`di_cite`) → 용어(`di_terms`) → 요건의 숫자(`di_reqs`) → 역할 · 범위(`di_terms`)

`extract_space(docs)` 는 한 묶음의 문서 판 전부를 한꺼번에 받는다 — 인용은 **글을 쓴 때의 판**에서 풀고(문서 A 의 2025년 판이 가리킨 「제4호」 는
문서 B 의 2025년 판의 제4호다), 따르는 용어와 규칙이 잇는 요건도 그 판의 것을 본다. 그래서 판마다 따로 돌리지 않는다.

`score(truth, got, lib)` 는 뽑은 것을 정답 기록(`di_manuscript.Corpus.records` 의 모양)과 견준다 — 가상 문서 묶음에는 저작할 때 정해 둔 정답이 있다.
세는 법: 정답에 있는 것 가운데 찾은 것(재현)과, **내부 문서에서** 뽑은 것 가운데 정답에 있는 것(정밀). 외부 문서는 정답의 표시가 시나리오에 닿는
조문까지만 있어서(설계 9.4) 정밀을 재지 않는다 — 거기서 더 뽑힌 것은 틀린 것이 아니라 정답이 덮지 않는 것이다.
값이 없는 의무(`Duty`) · 값을 맡긴 요건 · 글에 인용이 없는 이행 · 주제는 규칙이 뽑는 것이 아니라서 견주지 않는다(LLM 단계의 몫).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from app import di_cite as C
from app import di_reqs as R
from app import di_terms as T
from app.di_pdftext import from_text, read_pdf
from app.di_split import XDoc, split


@dataclass
class Extraction:
    """문서 한 판에서 규칙이 뽑은 것."""
    doc: XDoc
    cites: list[C.Cite] = field(default_factory=list)
    defs: list[T.TermDef] = field(default_factory=list)
    uses: list[T.TermUse] = field(default_factory=list)
    reqs: list[R.Req] = field(default_factory=list)
    mentions: list[T.Mention] = field(default_factory=list)


def extract_space(docs: list[XDoc], *, roles: dict[str, str | list[str]] | None = None, scopes: dict[str, str | list[str]] | None = None,
                  aliases: dict[str, str] | None = None) -> tuple[dict[tuple[str, str], Extraction], C.Library]:
    """묶음의 문서 판 전부 → (문서 코드, 판)마다 뽑은 것. `roles` · `scopes` = 묶음 설정의 열쇠 → 이름, `aliases` = 문서의 다른 이름 → 문서 코드."""
    lib = C.Library(docs, aliases)
    out = {(d.code, d.version): Extraction(d) for d in docs}

    def view(d: XDoc, what: str) -> dict[str, list]:
        """문서 d 의 글을 쓴 때의 판에서 본 것 — 문서 코드 → 그 판의 용어 정의(또는 요건)."""
        return {code: getattr(out[(code, lib.as_of(code, d.version).version)], what) for code in lib.series}

    for ex in out.values():
        ex.cites = C.extract_cites(ex.doc, lib)
        ex.defs = T.extract_defs(ex.doc, lib)
        ex.reqs = R.extract_reqs(ex.doc)
        ex.mentions = T.extract_mentions(ex.doc, roles or {}, scopes or {})
    linked = {k: T.link_terms(ex.doc, ex.defs, ex.cites, view(ex.doc, "defs"), lib) for k, ex in out.items()}
    for k, ex in out.items():
        ex.defs = linked[k]
    for ex in out.values():
        ex.uses = T.extract_uses(ex.doc, ex.cites, view(ex.doc, "defs"), lib)
    linked_reqs = {k: R.link_by_rule(ex.doc, ex.reqs, ex.cites, view(ex.doc, "reqs"), lib) for k, ex in out.items()}
    for k, ex in out.items():
        ex.reqs = linked_reqs[k]
    return out, lib


# ── 원고 묶음에서 ────────────────────────────────────────────────────────────
def names_of(table: dict[str, dict]) -> dict[str, list[str]]:
    """묶음 설정의 한 표(역할 · 범위) → 열쇠 → 글에서 찾을 이름들(이름표와 `aliases`)."""
    return {k: [row.get("label", ""), *row.get("aliases", [])] for k, row in table.items()}


def xdocs_of(corpus, pdf_dir: str | Path | None = None) -> list[XDoc]:
    """원고 묶음(`di_manuscript.Corpus`)의 문서 판마다 조문 단위의 나무.

    `pdf_dir` 를 주면 그 폴더의 PDF(`scripts/di_make_pdf.py` 가 찍은 것 — manifest.json 이 파일과 문서 판을 잇는다)를 앱과 같은 길로 읽고,
    안 주면 원고가 내는 글(한 줄 = 한 문단)에서 나눈다. PDF 가 없는 판은 글에서 나눈다.
    """
    files: dict[tuple[str, str], Path] = {}
    if pdf_dir is not None:
        folder = Path(pdf_dir)
        for row in json.loads((folder / "manifest.json").read_text(encoding="utf-8")):
            files[(row["code"], row["version"])] = folder / row["file"]
    out = []
    for code in sorted(corpus.series):
        for d in corpus.series[code]:
            if (d.code, d.version) in files:
                lines, pages = read_pdf(files[(d.code, d.version)])
            else:
                lines, pages = from_text(corpus.text(d)), 0
            out.append(split(lines, code=d.code, title=d.title, short=d.short, kind=d.kind, version=d.version, pages=pages))
    return out


def check_corpus(folder: str | Path, pdf_dir: str | Path | None = None):
    """원고 폴더의 문서를 규칙으로 뽑아 그 원고의 정답과 견준다 → (품질 표의 재료, 뽑은 것, 문서들, 원고 묶음)."""
    from app.di_manuscript import Corpus  # 원고 도구는 여기서만 쓴다(앱이 올린 PDF 를 뽑는 길에는 필요 없다)

    corpus = Corpus.load(str(folder))
    got, lib = extract_space(xdocs_of(corpus, pdf_dir), roles=names_of(corpus.roles), scopes=names_of(corpus.scopes))
    truth = {(d.code, d.version): corpus.records(d) for code in corpus.series for d in corpus.series[code]}
    return score(truth, got, lib), got, lib, corpus


# ── 정답과 견주기 ────────────────────────────────────────────────────────────
@dataclass
class Tally:
    truth: int = 0           # 정답에 있는 것
    found: int = 0           # 그 가운데 찾은 것
    same: int = 0            # 찾은 것 가운데 속성(관계의 종류 · 방향 …)까지 같은 것
    got: int = 0             # 내부 문서에서 뽑은 것
    right: int = 0           # 그 가운데 정답에 있는 것
    missed: list = field(default_factory=list)
    extra: list = field(default_factory=list)
    differ: list = field(default_factory=list)

    @property
    def recall(self) -> float | None:
        return self.found / self.truth if self.truth else None

    @property
    def precision(self) -> float | None:
        return self.right / self.got if self.got else None


LABELS = {"units": "조문 단위", "links": "인용(조문과 문서)", "defs": "용어 정의", "adopts": "따르는 용어", "uses": "용어를 쓰는 자리",
          "reqs": "요건의 숫자", "req_links": "규칙이 잇는 요건", "mentions": "역할과 범위"}


def score(truth: dict[tuple[str, str], dict], got: dict[tuple[str, str], Extraction], lib: C.Library) -> dict[str, Tally]:
    """정답 기록과 견준다. `truth` = (문서 코드, 판) → `Corpus.records(d)` 의 dict. 정답의 정체성(key)은 판마다의 자리(addr)로 바꿔 견준다."""
    out = {k: Tally() for k in LABELS}
    addr_of = {k: {u["key"]: u["addr"] for u in r["units"]} for k, r in truth.items()}
    term_doc = {t["term"]: code for (code, _), r in truth.items() for t in r["terms"]}
    term_label = {k: {t["term"]: t["label"] for t in r["terms"]} for k, r in truth.items()}
    marked = {(code, t["label"]) for (code, _), r in truth.items() for t in r["terms"]}     # 정답이 다룬 용어(판마다의 이름)
    req_home = {q["req"]: (code, q["unit"]) for (code, _), r in truth.items() for q in r["reqs"]}

    def at(code: str, version: str, key: str) -> str | None:
        """정답의 정체성 → 그 문서의 (글을 쓴 때의) 판에서의 자리."""
        v = lib.as_of(code, version).version if code in lib.series else version
        return addr_of.get((code, v), {}).get(key)

    def term_at(name: str, version: str) -> tuple[str, str] | None:
        """정답의 용어 → (정의한 문서, 그 문서의 글을 쓴 때의 판에서의 이름). 용어의 이름은 판에 따라 바뀐다."""
        code = term_doc.get(name)
        if code is None:
            return None
        v = lib.as_of(code, version).version if code in lib.series else version
        label = term_label.get((code, v), {}).get(name)
        return (code, label) if label else None

    for (code, version), r in sorted(truth.items()):
        ex = got.get((code, version))
        if ex is None:
            continue
        internal, here = ex.doc.internal, addr_of[(code, version)]
        tag = f"{code}@{version}"

        t_units = {u["addr"]: u for u in r["units"]}
        g_units = {u.addr: u for u in ex.doc.units}
        same = sum(1 for a in t_units if a in g_units and _squeeze(t_units[a]["text"]) == _squeeze(g_units[a].text)
                   and t_units[a]["kind"] == g_units[a].kind)
        _add(out["units"], set(t_units), set(g_units), same, True, tag)

        t_links = {}
        for ln in r["links"]:
            if ln["cited_as"] is None:
                continue                                 # 글에 인용이 없는 관계 — 규칙의 몫이 아니다
            dst = ln["dst"] if ln["rel"] == "citesDocument" else None
            if dst is None:
                dcode = next((c for c in sorted(lib.series, key=len, reverse=True) if ln["dst"].startswith(c + "_")), code)
                a = at(dcode, version, ln["dst"])
                dst = f"{dcode}:{a}" if a else ln["dst"]
            t_links[(here[ln["src"]], dst)] = ln["rel"]
        g_links = {}
        for c in ex.cites:
            if c.status == "ok":
                g_links.setdefault((c.src, c.doc if c.dst is None else f"{c.doc}:{c.dst}"), c.rel)
        same = sum(1 for k, rel in t_links.items() if g_links.get(k) == rel)
        _add(out["links"], set(t_links), set(g_links), same, internal, tag)
        out["links"].differ += [(tag, k, t_links[k], g_links[k]) for k in t_links if k in g_links and g_links[k] != t_links[k]]

        t_defs = {(here[t["defined_by"]], t["label"]): t for t in r["terms"]}
        g_defs = {(d.unit, d.label): d for d in ex.defs}
        same = sum(1 for k, t in t_defs.items() if k in g_defs and g_defs[k].scope == t["valid"])
        _add(out["defs"], set(t_defs), set(g_defs), same, False, tag)
        t_adopts = {(k, term_at(a, version)) for k, t in t_defs.items() for a in t["adopts"] if term_at(a, version)}
        g_adopts = {(k, a) for k, d in g_defs.items() for a in d.adopts}
        _add(out["adopts"], t_adopts, g_adopts, len(t_adopts & g_adopts), internal, tag)

        t_uses = {(here[x["unit"]], term_at(x["term"], version)) for x in r["term_uses"] if term_at(x["term"], version)}
        g_uses = {(x.unit, (x.doc, x.label)) for x in ex.uses}
        # 정답이 다룬 용어만 정밀에 넣는다(정답이 표시하지 않은 용어도 뽑힌다)
        _add(out["uses"], t_uses, {k for k in g_uses if k[1] in marked}, len(t_uses & g_uses), internal, tag)

        t_reqs = {(here[q["unit"]], q["value"], q["unit_of"]): q for q in r["reqs"] if q["value"] is not None and q["text"]}
        g_reqs = {(q.unit, q.value, q.unit_of): q for q in ex.reqs}
        same = sum(1 for k, q in t_reqs.items() if k in g_reqs and g_reqs[k].kind == q["kind"]
                   and (g_reqs[k].direction == q["direction"] or q["direction"] == "Exactly"))       # 옮겨 적은 값(Exactly)인지는 뜻이다
        _add(out["reqs"], set(t_reqs), {k for k, q in g_reqs.items() if not q.implicit or k in t_reqs}, same, internal, tag)       # 숫자 없이 읽은 것(「분기마다」)은 정답에 있을 때만 센다
        out["reqs"].differ += [(tag, k, (q["kind"], q["direction"]), (g_reqs[k].kind, g_reqs[k].direction)) for k, q in t_reqs.items()
                               if k in g_reqs and (g_reqs[k].kind != q["kind"] or g_reqs[k].direction not in (q["direction"], None)
                                                   and q["direction"] != "Exactly")]
        t_rl, t_any, g_rl = set(), set(), set()            # 정답이 「규칙으로 잇는다」 고 한 것 · 정답의 이행 전부 · 뽑은 것
        for k, q in t_reqs.items():
            for name in q["implements"]:
                if name in req_home:
                    dcode, ukey = req_home[name]
                    t_any.add((k, dcode, at(dcode, version, ukey)))
                    if q["by_rule"]:
                        t_rl.add((k, dcode, at(dcode, version, ukey)))
        for k, q in g_reqs.items():
            g_rl |= {(k, dcode, daddr) for dcode, daddr, _ in q.implements}
        tr = out["req_links"]
        _add(tr, t_rl, g_rl, len(t_rl & g_rl), False, tag)
        if internal:                                         # 규칙이 이은 것이 정답의 이행(규칙이든 뜻이든)에 있으면 맞은 것이다
            tr.got += len(g_rl)
            tr.right += len(g_rl & t_any)
            tr.extra += [(tag, k) for k in sorted(g_rl - t_any, key=str)]

        t_m = {(here[x["unit"]], x["kind"], x["name"]) for x in r["others"] if x["kind"] in ("role", "scope") and x["text"]}
        g_m = {(m.unit, m.kind, m.key) for m in ex.mentions}
        _add(out["mentions"], t_m, g_m, len(t_m & g_m), False, tag)
    return out


def _squeeze(s: str) -> str:
    return "".join((s or "").split())


def _add(t: Tally, truth: set, got: set, same: int, precision: bool, tag: str) -> None:
    t.truth += len(truth)
    t.found += len(truth & got)
    t.same += same
    t.missed += [(tag, k) for k in sorted(truth - got, key=str)]
    if precision:
        t.got += len(got)
        t.right += len(got & truth)
        t.extra += [(tag, k) for k in sorted(got - truth, key=str)]


def report(tallies: dict[str, Tally]) -> str:
    """뽑기의 품질 표(글)."""
    rows = ["무엇                    정답   찾음  재현    속성까지  | 내부 문서: 뽑음  맞음  정밀"]
    for k, label in LABELS.items():
        t = tallies[k]
        rec = "  -  " if t.recall is None else f"{t.recall:5.3f}"
        pre = "  -  " if t.precision is None else f"{t.precision:5.3f}"
        rows.append(f"{label:<{22 - sum(1 for ch in label if ord(ch) > 0x2e80)}} {t.truth:5d} {t.found:5d}  {rec}  {t.same:7d}  | {t.got:14d} {t.right:5d}  {pre}")
    return "\n".join(rows)
