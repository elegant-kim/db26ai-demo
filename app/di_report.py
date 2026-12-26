"""문서 변경 영향도 분석 — 분석 결과(`di_impact.Result`)와 개정 검토 의견(`di_advice.Advices`)을 화면과 문서에 쓸 모양으로. 설계 `docs/design/10` 5.5 · 5.7 · 5.8.

  view(결과, 조항)               영향 분석의 JSON — 조항의 이름과 글, 길의 칸마다의 근거. 값은 모두 글 · 숫자 · 목록이다
  advice_view(의견, 조항)        개정 검토 의견의 JSON — 신·구조문대비표(`comparison`), 사유와 그 근거 조항, 새 의무의 요소, 확인할 사항
  markdown(view, advice_view)    사람이 다듬을 보고서 초안

길의 근거는 넷으로 나눠 적는다 — 화면이 「무엇이 그렇게 말하는가」 를 색으로 가른다:
  text       글에 적혀 있다(인용 문구와 그 문장)          ai         LLM 이 읽어 냈다(까닭과, 여러 번 읽어 그렇게 답한 비율)
  inferred   온톨로지가 추론했다(무엇과 무엇을 이어서)     structure  조항의 구성(조 ⊃ 항 ⊃ 호)
여기서 만드는 글은 화면과 보고서에 그대로 나간다 — 짧은 명사형으로, 까닭을 설명하지 않는다.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence

from app import di_advice as V
from app import di_impact as E
from app import di_onto as O
from app import di_paths as P
from app.di_book import Book, Proof, Unit, kind_label
from app.di_diff import plain, text_diff

REL_NAMES = {
    "basedOn": "근거", "delegatedBy": "위임", "implements": "이행", "fulfills": "요건 이행", "appliesMutatis": "준용", "exceptionTo": "예외", "formFor": "서식",
    "dependsOnDefinition": "용어 정의 참조", "cites": "인용", "inheritsContent": "내용 의존 상속", "inheritsDefinition": "정의 의존 상속", "inheritsCite": "인용 상속",
    "usesTerm": "용어 사용", "adoptsTerm": "용어 대응", P.DOWN: "하위 조항",
}
BASIS_NAMES = {"text": "본문 명시", "ai": "내용 판단", "inferred": "추론", "structure": "조항 계층", "place": "반영 위치"}
# 검사(`di_advice.check` …)에 걸린 것의 종류 — 화면의 꼬리표
ISSUE_NAMES = {
    "lost": "현행 문구 누락", "cite": "인용 오류", "habit": "인용 방식", "source": "근거 조항 미기재", "number": "근거 없는 수치", "value": "기준 수치 미충족", "broken": "문장 오류",
    "cut": "문장 오류", "order": "문장 순서", "part": "의무 요소 누락", "thin": "조건 누락", "untouched": "미반영", "timing": "이행 시기 미반영", "term": "용어 불일치", "extra": "범위 외 수정",
    "mismatch": "상위 내규와 불일치", "unchecked": "미검증", "empty": "개정안 없음", "shape": "형식", "style": "문체", "tag": "형식",
}
CHANGE_TYPES = {"Added": "신설", "Amended": "개정", "Repealed": "삭제", "Renumbered": "번호 변경"}


# ── 근거 ─────────────────────────────────────────────────────────────────────
def _written(proof: Proof) -> dict:
    if proof.layer == "LLM":
        return {"basis": "ai", "sentence": proof.sentence, "why": proof.why, "share": proof.share}
    return {"basis": "text", "sentence": proof.sentence, "cited_as": proof.cited_as}


def evidence(book: Book, x: str, step: E.Step) -> dict:
    """길의 한 칸(조항 x 에서 step.to 로)이 어디에서 왔는가."""
    if step.rel == P.DOWN:
        return {"basis": "structure"}
    if step.rel == "fulfills":                                      # 요건끼리의 연결에서 추론한 것
        pairs = _requirement_pairs(book, x, step.to)
        return {"basis": "inferred", "rule": "요건 이행 관계의 프로퍼티 체인", "requirements": pairs}
    if step.rel in ("dependsOnDefinition", "usesTerm"):
        used = [{"used": book.terms[a].label, "defined": book.terms[b].label} for a, b, _ in book.used_terms(x, step.to) if a in book.terms]
        return {"basis": "inferred" if step.rel == "dependsOnDefinition" else "text", "rule": "용어 정의의 프로퍼티 체인", "terms": used}
    if step.rel == "adoptsTerm":
        rows = [(a, b, p) for (a, b), p in book.term_rels.items() if (a, b) in book.adopts and a in book.terms and b in book.terms and book.terms[a].unit == x and book.terms[b].unit == step.to]
        return {"basis": "ai" if any(p.layer == "LLM" for *_, p in rows) else "text", "terms": [{"used": book.terms[a].label, "defined": book.terms[b].label} for a, b, _ in rows]}
    if step.rel in O.INHERITED_RELS:                                 # 윗단위가 스스로 맺은 관계를 물려받았다
        for up in book.line(x)[1:]:
            for rel in O.LEAF_RELS:
                if (up, rel, step.to) in book.links:
                    return {"basis": "inferred", "rule": "상위 조항의 관계 상속", "upper": up, "upper_name": book.name(up), "upper_rel": REL_NAMES[rel],
                            "of": _written(book.links[(up, rel, step.to)])}
        return {"basis": "inferred", "rule": "상위 조항의 관계 상속"}
    proof = book.links.get((x, step.rel, step.to))
    return _written(proof) if proof else {"basis": "ai" if step.ai else "text"}


def _requirement_pairs(book: Book, x: str, y: str) -> list[dict]:
    """조항 x 의 요건 가운데 조항 y 의 요건을 (몇 단계를 거쳐서라도) 받는 것."""
    nexts: dict[str, list[tuple[str, Proof]]] = {}
    for (a, b), proof in book.req_links.items():
        nexts.setdefault(a, []).append((b, proof))
    out = []
    for me in sorted(q.node for q in book.reqs.values() if q.unit == x):
        seen, todo = {me}, [(me, [])]
        while todo:
            n, proofs = todo.pop(0)
            for b, proof in nexts.get(n, ()):
                if b in seen or b not in book.reqs:
                    continue
                seen.add(b)
                if book.reqs[b].unit == y:
                    out.append({"mine": _req(book, me), "theirs": _req(book, b), "ai": any(p.layer == "LLM" for p in (*proofs, proof)), "why": proof.why})
                todo.append((b, [*proofs, proof]))
    return out


def _req(book: Book, node: str) -> dict:
    q = book.reqs.get(node)
    return {"node": node, "label": (q.label or q.text) if q else "", "text": q.text if q else "", "kind": O.label_of(q.kind) if q else ""}


def path(book: Book, f: E.Finding, unit_of: Mapping[str, str] | None = None) -> list[dict]:
    """까닭의 길 — 내규 조항에서 바뀐 조항까지. 새 조항이 제한 · 보충한 조항에 닿았으면 그 새 조항까지.
    새 의무를 반영할 내규 조항에서 끝나는 길이면(그 의무와 이어진 관계는 없다) 그 의무를 정한 조항을 끝에 붙인다. unit_of = 변경 → 바뀐 조항."""
    out, x = [], f.unit
    for s in f.path:
        out.append({"from": x, "from_name": book.name(x), "rel": s.rel, "rel_name": REL_NAMES.get(s.rel, s.rel), "to": s.to, "to_name": book.name(s.to), **evidence(book, x, s)})
        x = s.to
    by, rel = f.facts.get("by"), f.facts.get("by_rel", "")
    if by:                                                         # 마지막 칸은 거꾸로다 — 새 조항이 그 조항을 가리켰다
        proof = book.links.get((by, rel, f.target))
        out.append({"from": x, "from_name": book.name(x), "rel": rel, "rel_name": REL_NAMES.get(rel, rel), "to": by, "to_name": book.name(by, new=True), "reversed": True,
                    **(_written(proof) if proof else {"basis": "text"})})
    end = book.doc_of(x)
    if not by and f.path and end and end.internal and (src := next((u for c in f.changes if (u := (unit_of or {}).get(c))), "")):
        out.append({"from": x, "from_name": book.name(x), "rel": "place", "rel_name": "신설 의무의 반영 위치", "to": src, "to_name": book.name(src, new=True), "basis": "place"})
    return out


# ── 화면의 모양 ──────────────────────────────────────────────────────────────
# 버전 비교(`di_diff`)와 LLM 이 남긴 판정 근거 — 저장된 글은 그대로 두고, 보일 때 화면의 말로 바꾼다(위에서부터 차례로)
_NOTE_WORDS = [(re.compile(a), b) for a, b in (
    ("윗단위가 의무로 늘어놓은 것", "상위 항에 규정된 의무 항목"), ("윗단위가 늘어놓은 예외에 더해짐", "상위 항의 예외 항목 추가"),
    ("윗단위가 늘어놓은 예외 가운데 하나가 없어짐", "상위 항의 예외 항목 삭제"), (r"글을 거의 새로 씀\(사람이 확인\)", "전면 개정 — 검토 필요"),
    ("성격을 규칙으로 정하지 못함", "변경 유형 미분류 — 검토 필요"), ("가리키는 조문과 용어는 그대로이고 번호 · 이름만 바뀜", "참조 대상 동일, 번호와 명칭만 변경"), ("뜻이 같은 말로 바뀜", "동의어로 변경"),
    ("제목만 바뀜", "제목 변경"), ("적용 범위를 정한 조의 글이 바뀜", "적용 범위 조항의 문구 변경"), ("다른 자리로 옮겨 감", "조항 위치 이동"), ("본문이 항으로 바뀜", "본문을 항으로 변경"), ("항이 본문으로 바뀜", "항을 본문으로 변경"),
    ("문장에 의무가 덧붙음: ", "의무 문구 추가 "), ("의무가 느슨해짐: ", "의무 완화 "), ("단서가 새로 붙음: ", "단서 추가 "), ("새 문장: ", "문장 추가 "), ("(?:없어진 숫자): ", "삭제된 기준 수치 "),
    ("새로 정한 값: ", "신규 기준 "), ("(?<![가-힣])의무: ", "의무 문구 "), ("(?<![가-힣])값: ", "기준 "), ("새 용어 ", "신규 용어 "), ("용어 이름: ", "용어 명칭 "), ("의 통하는 범위", "의 적용 범위"), ("뜻 · 통하는 범위", "정의, 적용 범위"),
    ("(용어 「[^」]*」) 의 정의가 없어짐", r"\1 정의 삭제"), ("(용어 「[^」]*」) 의 뜻", r"\1 정의 변경"), ("(용어 「[^」]*」) 의 (정의, )?적용 범위", r"\1 \2적용 범위 변경"),
    ("(단서|예외) 삭제: ", r"\1 삭제 "), ("(?<![가-힣] )적용 범위: ", "적용 범위 "), ("(?<![가-힣])주체: ", "수범자 "),
    (r"글이 (\S.*?) 에 합쳐짐", r"\1에 통합"), (r"(\S.*?) 의 글이 합쳐짐", r"\1 통합"), ("글의 일부가 다른 조문으로 나뉨: ", "일부 문구 이동 "), (r"앞 버전 (\S.*?) 의 글이 나뉜 것", r"앞 버전 \1에서 분리"),
    ("가운뎃점 · 따옴표의 모양만 다른 조문", "가운뎃점과 따옴표만 다른 조항"), ("글에는 (신설|개정)으로 표시되어 있는데", r"본문 표시는 \1이나"), ("앞 버전의 조문과 짝지었습니다", "앞 버전의 조항과 매칭되었습니다"), ("바뀐 글을 찾지 못했습니다", "변경된 문구가 없습니다"),
    ("앞 버전의 조문", "앞 버전의 조항"), (" 가운데 (\\d+)개만 이어졌습니다", r" 가운데 \1개만 매칭되었습니다"), (r"\(사람이 확인\)", "(검토 필요)"), ("조문", "조항"), (" · ", ", "))]


def note_text(note: str) -> str:
    for old, new in _NOTE_WORDS:
        note = old.sub(new, note)
    return note


def _cut(s: str, n: int) -> str:
    return s if len(s) <= n else f"{s[:n].rstrip()}…"


def changed_words(old: str, new: str) -> str:
    """앞뒤 글에서 가장 크게 바뀐 곳 하나 — 「주식」 → 「지분증권등」 · 「연 1회 이상」 추가 · 「서면으로」 삭제. 더 있으면 「외 n곳」, 문장이 거의 새로 쓰였으면 빈 글."""
    groups: list[list[str]] = []                                  # 이웃한 변경은 한 곳으로 본다(사이에 남은 말이 두 글자까지)
    gap = None
    parts = text_diff(old, new)
    for kind, t in parts:
        if kind == "same":
            gap = t
            continue
        if not groups or (gap is not None and len(gap.strip()) > 2):
            groups.append(["", ""])
        elif gap:
            groups[-1][0] += gap
            groups[-1][1] += gap
        groups[-1][kind == "ins"] += t
        gap = None
    rows = [(a.strip(" ,.·ㆍ"), b.strip(" ,.·ㆍ")) for a, b in groups]
    rows = [(a, b) for a, b in rows if a or b]
    if not rows or sum(len(t) for k, t in parts if k == "same") < 0.3 * min(len(old), len(new)):
        return ""
    a, b = max(rows, key=lambda x: len(x[0]) + len(x[1]))
    if a and b and max(len(a), len(b)) <= 3:                      # 「4」 → 「5」 — 붙어 있는 말까지 적는다(「제4항」 → 「제5항」)
        for i, (kind, t) in enumerate(parts):
            if kind == "del" and t.strip(" ,.·ㆍ") == a and parts[i + 1:i + 2] and parts[i + 1][1].strip(" ,.·ㆍ") == b:
                head = parts[i - 1][1].rsplit(" ", 1)[-1] if i else ""
                tail = parts[i + 2][1].split(" ", 1)[0] if parts[i + 2:] else ""
                a, b = f"{head}{a}{tail}", f"{head}{b}{tail}"
                break
    said = f"「{_cut(a, 24)}」 → 「{_cut(b, 24)}」" if a and b else f"「{_cut(b, 36)}」 추가" if b else f"「{_cut(a, 36)}」 삭제"
    return said + (f" 외 {len(rows) - 1}곳" if len(rows) > 1 else "")


def headlines(book: Book, unit: str, changes: Sequence[E.Change]) -> list[dict]:
    """바뀐 조항의 변경마다 한 줄 {type, text} — 요건의 이름과 값, 새 용어, 조항 번호로 적는다. 붙일 이름이 없으면 변경의 성격과 바뀐 문구, 신설과 삭제는 본문의 첫머리
    (본문 없이 제목만 있는 조는 제목)."""
    me, top = book.unit(unit), book.unit(book.line(unit)[-1])
    reqs = sorted((q for q in book.reqs.values() if q.unit == unit), key=lambda q: q.node)
    valued = [q for q in reqs if q.value is not None]
    names = [f"{q.label}({q.text})" if q in valued and q.label not in ("", q.text) else q.label or q.text for q in reqs]

    def within(label: str, head: str) -> str:                       # 조 안에서의 번호 — 제2-10조제3항 → 제3항. 조 자신이면 그대로
        return label.removeprefix(head) or label

    def text(c: E.Change) -> str:
        t = book.changes.get(c.key)
        note, body = (t.note if t else "").split(" · "), plain((t.new_text or t.old_text) if t else "")
        lead = _cut(body, 40) or me.title
        if c.type == "Renumbered":
            return f"{within(me.label, top.label)} → {within(me.new_label or me.label, top.new_label or top.label)}"
        if c.type != "Amended":
            terms = [f"용어 「{w.label}」" for w in book.terms.values() if w.unit == unit] if "TermAdded" in c.aspects or c.type == "Repealed" else []
            return ", ".join([*names, *terms]) or lead
        values = [s.removeprefix("값: ") for s in note if s.startswith("값: ")]
        if values and len(valued) == 1 and valued[0].label:
            values = [f"{valued[0].label} {v}" for v in values]
        said = [note_text(s) for s in note if s.startswith(("새로 정한 값: ", "용어 이름: "))]
        old, new = (plain(t.old_text), plain(t.new_text)) if t else ("", "")
        fresh = [f"용어 신설 「{w.label}」" for w in book.terms.values() if w.unit == unit and w.label in new and w.label not in old] if "TermAdded" in c.aspects else []
        rest = [O.label_of(a) for a in c.aspects if not (a == "ValueChanged" and (values or said) or a == "TermRenamed" and said or a == "TermAdded" and fresh)]
        words = "" if values or said or fresh else changed_words(old, new)          # 이름을 붙이지 못한 변경은 바뀐 문구를 함께 적는다
        return " — ".join(x for x in (", ".join([*values, *said, *fresh, *rest]), words) if x) or lead
    return [{"type": CHANGE_TYPES[c.type], "text": text(c)} for c in changes]


def view(result: E.Result, book: Book) -> dict:
    name = lambda n, **kw: book.name(n, **kw) if n else ""      # noqa: E731
    who = lambda n: book.names.get(n, n.removeprefix("d:")) if n else ""      # noqa: E731
    unit_of = {c.key: c.unit for c in result.changes}

    def finding(f: E.Finding) -> dict:
        return {"unit": f.unit, "name": name(f.unit), "text": book.unit(f.unit).text, "action": f.action, "action_label": E.ACTIONS[f.action],
                "kind": f.kind, "kind_label": E.KINDS[f.kind], "why": f.why, "changes": f.changes, "change_units": list(dict.fromkeys(unit_of[c] for c in f.changes)),
                "target": f.target, "target_name": name(f.target), "hops": f.hops, "link": f.link, "link_label": E.LINKS[f.link], "ai": f.ai,
                "upstream": f.upstream, "upstream_name": name(f.upstream), "path": path(book, f, unit_of), "facts": f.facts,
                "verdict_label": E.VERDICTS.get(f.facts.get("verdict", ""), ""),
                "also": [{"unit": a.unit, "name": name(a.unit), "text": book.unit(a.unit).text, "path": path(book, a, unit_of), "facts": a.facts} for a in f.also]}

    items = [{
        "node": i.node, "name": name(i.node), "title": book.unit(i.node).title, "doc": book.unit(i.node).doc, "doc_title": d.title if (d := book.doc_of(i.node)) else "",
        "doc_kind": kind_label(d), "action": i.action, "action_label": E.ACTIONS[i.action], "owner": i.owner, "owner_name": who(i.owner), "approval": i.approval,
        "approval_label": O.label_of(i.approval) if i.approval else "", "phase": i.phase, "effective": i.effective,
        "sources": [{"node": s, "name": name(s, title=True)} for s in i.sources], "findings": [finding(f) for f in i.findings],
        "followers": [{**r, "name": name(r["node"], title=True), "unit_name": name(r["unit"]), "rel_name": REL_NAMES.get(r["rel"], r["rel"])} for r in i.followers],
    } for i in result.items]
    touched = Counter(c for i in result.items for c in {c for f in i.findings for c in f.changes})
    changes = [{
        "key": c.key, "unit": c.unit, "name": name(c.unit, new=True), "old_name": name(c.unit) if c.type != "Added" else "", "title": book.unit(c.unit).title,
        "type": c.type, "type_label": CHANGE_TYPES[c.type], "aspects": [O.label_of(a) for a in c.aspects], "revision": c.revision, "source": c.source,
        "source_name": name(c.source, title=True), "old_text": t.old_text if (t := book.changes.get(c.key)) else "", "new_text": t.new_text if t else "",
        "effective": c.effective, "effective_for": [{"scope": who(k), "date": v} for k, v in c.effective_for.items()], "actor": [who(r) for r in c.actor],
        "not_applicable": c.not_applicable, "note": note_text(t.note) if t else "", "reach": len(result.reach.get(c.key, ())),
        "items": touched.get(c.key, 0),
    } for c in result.changes]
    gaps = [{
        "change": g.change, "unit": g.unit, "name": name(g.unit, new=True), "text": book.unit(g.unit).text, "requirement": _req(book, g.requirement),
        "partial": [{**p, "name": name(p["unit"], title=True)} for p in g.partial],
        "places": [{"node": p.node, "name": name(p.node, title=True), "unit": p.unit, "unit_name": name(p.unit), "score": p.score,
                    "reasons": [_reason(book, r) for r in p.reasons if r["code"] != "same_article" or not {"restricted", "supplemented"} & {x["code"] for x in p.reasons}]}
                   for p in g.places],
    } for g in result.gaps]
    side = lambda r: {**r, "name": name(r["unit"]), "amount": E.amount(r["value"], r["unit_of"]), "label": _req(book, r["requirement"])["label"]}      # noqa: E731
    revisions = [{"key": r.node, "doc": r.doc, "doc_title": book.docs[r.doc].title, "doc_short": book.docs[r.doc].short or book.docs[r.doc].title, "label": r.label, "effective": r.effective, "notes": list(r.notes),
                  "changes": sum(c.revision == r.node for c in result.changes)} for r in book.revisions.values() if any(c.revision == r.node for c in result.changes)]
    revisions.sort(key=lambda r: r["effective"] or "", reverse=True)               # 최근에 시행되는 것부터
    todo = [i for i in items if i["action"] in E.TO_DO]
    return {
        "revisions": revisions, "changes": changes, "items": items, "gaps": gaps,
        "conflicts": [{"lower": side(c.lower), "upper": side(c.upper), "verdict": c.verdict, "verdict_label": E.VERDICTS[c.verdict], "in_worklist": c.in_worklist}
                      for c in result.conflicts],
        "excluded": [{**r, "name": name(r["unit"], title=True), "target_name": name(r["target"])} for r in result.excluded],
        "phases": [{"phase": p["phase"], "approval": p["approval"], "approval_label": O.label_of(p["approval"]) if p["approval"] else "",
                    "items": [{"node": n, "name": name(n, title=True)} for n in p["items"]], "owners": {who(o): n for o, n in p["owners"].items()}} for p in result.phases],
        "cautions": [{**c, "text": note_text(c["text"])} if c["code"] == "revision_note" else c for c in result.cautions],
        "summary": {
            "actions": [{"action": a, "label": lab, "count": n} for a, lab in E.ACTIONS.items() if (n := sum(i["action"] == a for i in items))],
            "todo": len(todo), "documents": len({i["doc"] for i in todo}), "owners": dict(Counter(i["owner_name"] for i in todo)),
            "reached": len({n for r in result.reach.values() for n in r}), "needs_check": sum(any(f["ai"] for f in i["findings"] if f["action"] == i["action"]) for i in todo),
        },
    }


def _reason(book: Book, r: dict) -> dict:
    """반영 위치 후보의 까닭을 글로."""
    code = r["code"]
    text = {
        "partial": f"동일 의무 일부 반영 — 미반영 사항: {r.get('missing', '')}",
        "restricted": f"예외가 신설된 조항을 참조 — {book.name(r['target'])}" if r.get("target") else "",
        "supplemented": f"보충 조항이 신설된 조항을 참조 — {book.name(r['target'])}" if r.get("target") else "",
        "sibling": f"동일 외부 조항의 다른 의무를 반영한 조항 — {book.name(r['target'])}" if r.get("target") else "",
        "same_article": f"동일 조의 다른 조항을 근거로 참조 — {book.name(r['target'])}" if r.get("target") else "",
    }.get(code) or f"동일 주제 — {book.names.get(r.get('topic', ''), '')}"
    return {"code": code.split(":")[0], "unit": r["unit"], "unit_name": book.name(r["unit"]), "text": text}


# ── 개정 검토 의견 ───────────────────────────────────────────────────────────
_CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
OMITTED, UNCHANGED, NEW, GONE = "(생략)", "(현행과 같음)", "〈신설〉", "〈삭제〉"


def comparison(book: Book, a: V.Advice) -> list[dict]:
    """신·구조문대비표. 바뀌지 않은 항목은 관례대로 (생략) 과 (현행과 같음) 으로 줄이고, 바뀐 항목은 앞뒤 글에서 달라진 말을 표시한다.

    [{kind: head · same · changed · added · gone, label: 항목의 번호, old: [[표시, 글]], new: [[표시, 글]]}] — 표시는 same(그대로) · del(없어진 말) · ins(새 말).
    """
    rows = {r.unit: r for r in a.rows if not r.added}
    added: dict[str, list[V.Row]] = {}
    for r in a.rows:
        if r.added:
            added.setdefault(r.unit, []).append(r)
    touched = {up for n in (*rows, *added) for up in book.line(n)}
    root, out = book.unit(a.node), []
    out.append({"kind": "head", "label": root.label, "old": [["same", root.marker or root.label]], "new": [["same", root.marker or root.label]]})

    def changed(u: Unit, mark: str) -> None:
        r, head = rows[u.node], [["same", f"{mark} "]] if mark else []
        if r.gone:
            out.append({"kind": "gone", "label": u.label, "old": head + [["del", r.old]], "new": [["ins", GONE]]})
            for k in book.body(u.node)[1:]:                            # 아래 항목도 함께 없어진다 — 현행 칸에 무엇이 없어지는지 보인다
                out.append({"kind": "gone", "label": k.label, "old": [["same", f"{k.marker} "], ["del", plain(k.text)]], "new": []})
            return
        parts = text_diff(r.old, r.new)
        out.append({"kind": "changed", "label": u.label, "old": head + [[k, t] for k, t in parts if k != "ins"], "new": head + [[k, t] for k, t in parts if k != "del"]})

    def same(units: list[Unit]) -> None:
        marks = [u.marker for u in units]
        text = marks[0] if len(marks) == 1 else "·".join(marks) if len(marks) == 2 else f"{marks[0]} ~ {marks[-1]}"
        out.append({"kind": "same", "label": units[0].label, "old": [["same", f"{text} {OMITTED}"]], "new": [["same", f"{text} {UNCHANGED}"]]})

    def walk(parent: Unit) -> None:
        if parent.node in rows and rows[parent.node].gone:
            return
        run: list[Unit] = []
        for u in sorted((u for u in book.units.values() if u.parent == parent.node and not u.added), key=lambda u: u.seq):
            if u.node not in touched:
                run.append(u)
                continue
            if run:
                same(run)
                run = []
            if u.node in rows:
                changed(u, u.marker)
            else:
                same([u])                                              # 글은 그대로이고 그 아래가 바뀌었다
            walk(u)
        if run:
            same(run)
        for r in added.get(parent.node, []):
            out.append({"kind": "added", "label": r.label, "old": [["same", NEW]], "new": [["ins", f"{_marker(r.label)} {plain(r.new)}"]]})

    if root.node in rows:
        changed(root, "")
    walk(root)
    return out


def _marker(label: str) -> str:
    """새 항목의 머리 — 제15조제5항 → ⑤, 제71조제2항제5호 → 5., 가목 → 가., 5.6 → 5.6."""
    if m := re.search(r"제(\d+)항$", label):
        n = int(m.group(1))
        return _CIRCLED[n - 1] if 0 < n <= len(_CIRCLED) else f"({n})"
    if m := re.search(r"제(\d+)호$|([가-하])목$", label):
        return f"{m.group(1) or m.group(2)}."
    return label


_WHERE = re.compile(r"(?:새 항목 )?(?:제\d[^\s(,—]*|\d+(?:\.\d+)*\.?|서식[^\s(,—]*|별표[^\s(,—]*)(?=[\s(,]|$)")


def _issue(x: dict) -> dict:
    """검증을 통과하지 못한 항목 — 종류, 조항, 문제가 된 문구. 검사가 적은 글은 LLM 에 돌려보내는 지시문이라 그대로 보이지 않는다."""
    text = x["text"]
    if x["code"] != "mismatch":                                    # 이것만 처음부터 담당자에게 보일 글이다
        head, _, tail = text.partition(" — ")
        where = _WHERE.match(head)
        words = re.findall(r"「([^」]+)」", head) or [w for w in re.findall(r"「([^」]+)」", tail) if "…" not in w]      # 뒤쪽의 「…한다」 는 고치는 법의 예다
        text = ", ".join([*([where.group()] if where else []), *(f"「{w}」" for w in dict.fromkeys(words))])
    return {"code": x["code"], "label": ISSUE_NAMES.get(x["code"], "검증 미통과"), "text": text}


def advice_view(advices: V.Advices, book: Book) -> dict:
    """개정 검토 의견의 JSON — 조항 → 의견."""
    items = {node: {
        "node": node, "name": book.name(node), "full_name": book.name(node, title=True), "title": book.unit(node).title, "head": a.head, "by": a.by, "by_label": V.kinds_of(a), "ripple": a.ripple,
        "rows": [{"unit": r.unit, "label": r.label, "old": r.old, "new": r.new, "by": r.by, "added": r.added, "gone": r.gone} for r in a.rows], "table": comparison(book, a),
        "reasons": [{"text": r["text"], "sources": [{"unit": u, **a.sources[u]} for u in r["units"] if u in a.sources]} for r in a.reasons],
        "parts": a.parts, "check": a.check, "issues": [_issue(x) for x in a.issues], "fixed": [_issue(x) for x in a.fixed],
        "rounds": a.rounds, "failed": a.failed, "made_at": a.made_at,
    } for node, a in advices.by_node.items()}
    ripples = [{**r, "lower_name": book.name(r["lower_unit"]), "upper_name": book.name(r["upper_unit"]), "upper_node": book.line(r["upper_unit"])[-1], "mine_amount": E.amount(r["mine"], r["unit_of"]),
                "theirs_amount": E.amount(r["theirs"], r["unit_of"])} for r in advices.ripples]
    linked = [{"node": n, "name": book.name(n), "revised": bool(advices.by_node[n].rows), "uppers": [{"node": u, "name": book.name(u)} for u in ups]}
              for n, ups in advices.linked.items() if n in advices.by_node]
    return {"items": items, "ripples": ripples, "linked": linked, "elapsed_ms": advices.elapsed_ms}


# ── 보고서 초안 ──────────────────────────────────────────────────────────────
def markdown(v: dict, advice: dict | None = None, notes: Sequence[str] = ()) -> str:
    """개정 영향 분석 보고 — 사람이 다듬을 초안. advice = `advice_view` 가 낸 것(정비 목록에 있는 조만 싣는다), notes = 머리에 적을 주의."""
    out = ["# 외부 규정 개정에 따른 내규 영향도 분석", ""]
    out += [f"- {r['doc_title']}(이하 「{r['doc_short']}」) — {r['label'] or '개정'}, 시행일 {r['effective'] or '미정'}, 변경 {r['changes']}건" for r in v["revisions"]]
    s = v["summary"]
    out += ["", "정비 대상 " + str(s["todo"]) + "개 조 — " + ", ".join(f"{a['label']} {a['count']}" for a in s["actions"]),
            "소관 — " + ", ".join(f"{o or '미정'} {n}" for o, n in s["owners"].items()), ""]
    said = [*notes, *(c["text"] for c in v["cautions"])]
    out += [f"> {s}" for s in said] + ([""] if said else [])
    out += ["## 내규 정비 목록", "", "| 조치 | 내규 조항 | 사유 | 근거 개정 조항 | 소관 | 승인권자 |", "|---|---|---|---|---|---|"]
    names = {c["unit"]: c["name"] for c in v["changes"]}
    for i in v["items"]:
        if i["action"] in E.TO_DO or i["action"] == E.FOLLOW:
            f = i["findings"][0]
            src = ", ".join(dict.fromkeys(names[u] for u in f["change_units"][:2])) + (" 등" if len(f["change_units"]) > 2 else "")
            out.append(f"| {i['action_label']} | {f['name']} {i['title']} | {_cell(f['why'])} | {src} | {i['owner_name']} | {i['approval_label']} |")
    if v["gaps"]:
        out += ["", "## 미반영 의무와 반영 위치", ""]
        for g in v["gaps"]:
            out.append(f"- **{g['name']}** — {g['requirement']['label']}")
            out += [f"  {k}. {p['name']} — {', '.join(r['text'] for r in p['reasons'][:2])}" for k, p in enumerate(g["places"], 1)]
    if v["phases"]:
        out += ["", "## 정비 순서", ""]
        out += [f"{k}. {p['approval_label'] or '승인권자 미정'} 승인 — {', '.join(x['name'] for x in p['items'])}" for k, p in enumerate(v["phases"], 1)]
    if v["conflicts"]:
        out += ["", "## 내규 간 불일치(개정 무관)", ""]
        out += [f"- {c['lower']['name']} {c['lower']['amount']} — {c['upper']['name']} {c['upper']['amount']} ({c['verdict_label']})" for c in v["conflicts"]]
    if v["excluded"]:
        out += ["", "## 적용 범위 상이로 제외한 내규", ""]
        out += [f"- {x['name']} — 적용 범위 {x['scope']}, 개정 조항 {x['target_name']}의 적용 범위 {x['target_scope']}" for x in v["excluded"]]
    if advice:
        done = advice["items"]
        kept = [x for x in advice.get("linked", []) if not x["revised"]]        # 상위 내규를 고쳐도 그대로 둘 수 있는 조 — 대비표 없이 목록으로만
        listed = [i["node"] for i in v["items"] if i["node"] in done and i["node"] not in {x["node"] for x in kept}]
        for _ in advice["ripples"]:                                # 개정안 때문에 새로 어긋나는 조 — 정비 목록에 없다. 그 까닭인 상위 조가 실렸을 때만 싣는다(이어서 어긋나는 것까지)
            listed += [n for n in done if n not in listed and any(r["node"] == n and r["upper_node"] in listed for r in advice["ripples"])]
        ripples = [r for r in advice["ripples"] if r["upper_node"] in listed]
        if listed:
            out += ["", "> 이하 개정안은 초안이다. 확정 전에 소관 부서와 준법감시인의 검토가 필요하다."]
        for node in listed:
            out += ["", f"## 개정 검토 의견 — {done[node]['full_name']}", "", *_advice_lines(done[node])]
        if ripples:
            out += ["", "## 개정안 반영에 따른 연동 개정", "", "외부 기준은 충족하나 개정안 반영 시 상위 내규 기준에 미달하는 조항"]
            out += [f"- {r['lower_name']} {r['mine_amount']} — {r['upper_name']} 개정안 {r['theirs_amount']}" for r in ripples]
        if kept := [x for x in kept if any(i["node"] == x["node"] for i in v["items"])]:
            out += ["", "## 상위 내규 개정안과 대조한 결과 현행 유지 가능", ""]
            out += [f"- {x['name']} — {', '.join(u['name'] for u in x['uppers'])}" for x in kept]
    return "\n".join(out) + "\n"


def _advice_lines(a: dict) -> list[str]:
    out = [f"{a['head']} ({a['by_label']})", "", "| 현행 | 개정안 |", "|---|---|"]
    out += [f"| {_marked(r['old'])} | {_marked(r['new'])} |" for r in a["table"]]
    out += ["", "개정 사유", *(f"- {r['text']}" for r in a["reasons"])]
    if a["parts"]:
        out += ["", "의무 요소 반영 확인", *(f"- {p['what']} — " + (f"{p['label']}{'(개정안)' if p['new'] else '(현행)'}" if p["label"] else "**누락**") for p in a["parts"])]
    if a["check"] or a["issues"]:
        out += ["", "확인 사항", *(f"- {x['text']}" for x in a["check"]), *(f"- **{x['label']}(검증 미통과)**" + (f": {x['text']}" if x["text"] else "") for x in a["issues"])]
    return out + ([f"- 개정안 생성 실패: {a['failed']}"] if a["failed"] else [])


def _marked(parts: list[list[str]]) -> str:
    """바뀐 말은 굵게 — 신·구조문대비표의 밑줄 자리."""
    out = ""
    for kind, text in parts:
        text = _cell(text, keep=True)
        core = text.strip()
        out += text if kind == "same" or not core else text.replace(core, f"**{core}**", 1)
    return out.strip()


def _cell(text: str, *, keep: bool = False) -> str:
    text = re.sub(r"\s+", " ", str(text)).replace("|", "/")
    return text if keep else text.strip()
