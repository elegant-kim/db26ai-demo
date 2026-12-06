"""⑥ DB성능관리 › 3.보고서 — 1.분석의 화면 정의와 2.진단결과에서 사람이 정한 것으로 보고서 초안을 만든다(설계서 07 §15).

- 내는 것: Markdown(고쳐 쓰는 원본) · HTML 하나(차트는 SVG 글자 그대로, 스크립트 없음) · 차트 SVG 파일. `report_zip` 이 셋을 묶는다.
- 종류 둘: 정기 점검 결과서(hc) · 급한 분석 보고(urgent). 틀의 출처 · 기준 버전 · 검증 상태 = TEMPLATE_BASIS.
- 담는 것: 채택한 진단결과(고르면 정하지 않은 문제 · 주의도 「확인 전」 으로) · 고른 EXAchk 항목 · 절마다 정해 둔 차트와 표.
  패널은 `key` 로 찾는다(읽는 쪽이 단다 — app/perf_bundle.py 의 p_*). 없으면 그 차트 · 표만 빠진다.
- 이름 바꾸기(원칙 6): meta.names(읽는 쪽이 자료에서 본 이름) + 사람이 더한 말. 보고서에 들어갈 글 전부(문서 조각)를 한 번 지나가며
  바꾸고 센다. 다 만든 뒤 원래 이름이 남은 곳을 대소문자 무시 · 붙어 있어도 다시 센다(`leftover`).
- 숫자는 화면 정의 · 진단결과의 것을 그대로 옮긴다. LLM · DB · 네트워크를 쓰지 않는다. 서버는 만든 보고서를 남기지 않는다.
"""
from __future__ import annotations

import html
import io
import math
import re
import zipfile
from datetime import date, datetime, timedelta

from app.perf_bundle import NAME_KINDS, BundleError

TEMPLATE_BASIS = "받은 정기 점검 결과서 2건 · 진단 보고 1건의 목차(구성만 — 글 · 수치 · 이름은 옮기지 않았다) · 19c · Exadata · 미검증"
TYPES = {"hc": "정기 점검 결과서", "urgent": "급한 분석 보고"}
VERDICT = {"bad": "문제", "warn": "주의", "ok": "양호", "na": "판정하지 못함"}
V_ORDER = {"bad": 0, "warn": 1, "ok": 2, "na": 3}
AREAS = ["서버 자원", "메모리", "스토리지 서버", "DB 부하", "대기", "SQL", "구성", "Exadata", "EXAchk"]
SEVERITIES, ONLINE = ("상", "중", "하"), ("확인 필요", "가능", "불가")
SQL_TEXT_COLS = {"모듈", "SQL(앞부분)", "SQL 앞부분"}       # 스키마 · 표 · 응용 이름이 든다 — 기본으로 뺀다
KIND_LABEL = {"db": "DB", "instance": "인스턴스", "cluster": "클러스터", "cell": "스토리지 서버", "host": "DB 서버", "ilom": "관리 이름(ILOM)",
              "domain": "도메인", "extra": "더한 말"}
_ALIAS = {"instance": "인스턴스", "cluster": "클러스터", "cell": "셀", "host": "DB서버", "ilom": "관리", "domain": "도메인"}
HOW_FOLDER = "폴더 둘로 나눠 넣은 구간(폴더 이름의 정상 · 문제 낱말로 가렸다)"
# 그대로 옮기면 고객에게 맞지 않는 권고(엔지니어에게 하는 말) — 보고서에서는 이 글로. 나머지는 clean_advice 가 다듬는다
# (다듬은 뒤 비는 권고가 없는지 tests/test_perf_report.py 가 표본의 규칙 전부로 본다)
REPORT_ADVICE = {
    "exachk": "아래 표의 항목을 중요도 순으로 조치한다 — 서비스 중에 조치할 수 없는 항목은 작업 시간을 잡아 한다.",
    "inst_skew": "인스턴스 하나에 DB Time 이 몰렸다 — 서비스가 인스턴스에 어떻게 배치됐는지(선호 · 가용 인스턴스) 확인한다.",
}
PART_KIND = {"awr": "AWR 리포트", "sar": "서버 자원 로그(sar.sh)", "exachk": "EXAchk 결과", "csv": "AWR 수집 결과"}
NOWRAP_COLS = {"No", "영역", "판정", "결과", "중요도", "서비스 중 조치", "검증 상태"}
_BUILTIN = re.compile(r"^(\+ASM\d*|\+APX\d*|-MGMTDB)$", re.I)      # Oracle 이 붙인 이름 — 고객을 드러내지 않는다
MAX_MANUAL, MAX_TEXT = 200, 4000


def today() -> str:
    return date.today().isoformat()


# ── 이름 바꾸기 ────────────────────────────────────────────────────────

_L, _R = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])"      # 영문 · 숫자에 붙지 않은 자리만 — 밑줄 · 하이픈 · 점 · 한글은 경계다
_NO_ALIAS_KEYS = {"t", "key", "color", "id", "file", "kind", "verdict", "level", "status", "sev", "online", "unit_kind"}


class Aliaser:
    """이름 → 별칭. 켜짐(on)이면 바꾸고, 꺼져 있어도 센다(화면의 이름표에 나온 횟수를 보인다).
    읽는 쪽이 적어 둔 이름(meta.names)은 영문 · 숫자에 붙지 않은 자리만 바꾸고, 사람이 더한 말(extra)은 붙어 있어도 바꾼다."""

    def __init__(self, names: dict | None, on: bool = True, overrides: dict | None = None, extra: list | None = None):
        self.on = on
        self.rows: list[dict] = []
        self._by: dict[str, int] = {}
        self._free: set[str] = set()          # 붙어 있어도 바꾸는 말(사람이 더한 것)
        over = {str(k).strip().lower(): str(v).strip()[:60] for k, v in (overrides or {}).items() if str(k).strip() and str(v).strip()}
        listed = [(kind, str(x).strip()) for kind in NAME_KINDS for x in (names or {}).get(kind) or []
                  if str(x).strip() and not _BUILTIN.match(str(x).strip())]
        lows = [x.lower() for _, x in listed]
        made: dict[tuple[str, str], str] = {}
        count: dict[str, int] = {}
        for kind, name in listed:
            low = name.lower()
            if low in self._by:
                continue
            if kind == "ilom" and any(o != low and re.search(_L + re.escape(o) + _R, low) for o in lows):
                continue          # 관리 이름이 서버 이름을 품고 있다 — 서버 이름을 바꾸면 같이 바뀐다
            fqdn = kind in ("host", "cell", "ilom") and "." in low and not re.fullmatch(r"[\d.]+", low)     # IP 꼴은 쪼개지 않는다
            short = low.split(".")[0] if fqdn else low
            default = made.get((kind, short))
            if default is None:
                count[kind] = count.get(kind, 0) + 1
                n = count[kind]
                default = (f"DB-{chr(64 + n)}" if n <= 26 else f"DB-{n}") if kind == "db" else f"{_ALIAS.get(kind, kind)}{n}"
                made[(kind, short)] = default
            self._add(name, kind, over.get(low) or over.get(short) or default, default)
            if short != low:          # 도메인이 붙어 왔다 — 짧은 이름도 같은 별칭으로
                self._add(name.split(".")[0], kind, over.get(short) or over.get(low) or default, default)
        # 서버 이름에 붙어 온 도메인(점이 둘 이상 · 영문이 든 것 — IP 꼴은 아니다)은 그것만 따로 나와도 고객을 드러낸다
        doms: list[str] = []
        for kind, name in listed:
            dom = name.lower().split(".", 1)[1] if kind in ("host", "cell", "ilom") and "." in name else ""
            if "." in dom and re.search(r"[a-z]", dom) and dom not in doms:
                doms.append(dom)
        for n, dom in enumerate(doms, 1):
            self._add(dom, "domain", over.get(dom) or f"도메인{n}", f"도메인{n}")
        for pair in extra or []:
            if not isinstance(pair, (list, tuple)) or not pair or not str(pair[0]).strip():
                continue
            frm = str(pair[0]).strip()[:80]
            to = str(pair[1]).strip()[:60] if len(pair) > 1 and pair[1] is not None else ""
            low = frm.lower()
            if low in self._by:            # 이미 있는 이름 — 붙어 있는 곳까지 바꾸고, 바꿀 말을 적었으면 그 말로
                if to:
                    self.rows[self._by[low]]["alias"] = to
            else:
                self._add(frm, "extra", to or "***", "***")
            if low in self._by:
                self._free.add(low)

        def rx(pats: list[str], bounded: bool):
            if not pats:
                return None
            body = "(" + "|".join(re.escape(p) for p in sorted(pats, key=len, reverse=True)) + ")"
            return re.compile(_L + body + _R if bounded else body, re.I)
        self._rx_free = rx([x for x in self._by if x in self._free], False)
        self._rx = rx([x for x in self._by if x not in self._free], True)

    def _add(self, name: str, kind: str, alias: str, default: str) -> None:
        low = name.lower()
        if low in self._by or len(low) < 2:
            return
        self._by[low] = len(self.rows)
        self.rows.append({"name": name, "kind": kind, "kind_label": KIND_LABEL.get(kind, kind), "alias": alias, "default": default, "count": 0})

    def sub(self, s: str) -> str:
        if not s or not (self._rx or self._rx_free):
            return s

        def rep(m: re.Match) -> str:
            row = self.rows[self._by[m.group(1).lower()]]
            row["count"] += 1
            return row["alias"] if self.on else m.group(0)
        for r in (self._rx_free, self._rx):
            if r:
                s = r.sub(rep, s)
        return s

    def deep(self, x, key: str = ""):
        """문서 조각 전체 — 글은 바꾸고, 사전의 키 · 색 · id 같은 표시 아닌 값은 그대로."""
        if isinstance(x, str):
            return x if key in _NO_ALIAS_KEYS else self.sub(x)
        if isinstance(x, list):
            return [self.deep(v, key) for v in x]
        if isinstance(x, dict):
            return {k: self.deep(v, k) for k, v in x.items()}
        return x

    def leftover(self, texts: list[str], md: str = "") -> list[dict]:
        """바꾼 뒤에도 남은 원래 이름 — 대소문자 무시 · 다른 글자에 붙어 있어도 센다(읽는 쪽이 적은 이름은 붙은 자리를 바꾸지 않는다).
        세 글자보다 짧은 이름은 세지 않는다. 화면에 보일 앞뒤 글(md 에서 세 곳까지)을 같이 — 이 응답은 이 컴퓨터의 화면만 본다."""
        if not self.on:
            return []
        blob = "\n".join(texts).lower()
        low_md = md.lower()
        out = []
        for r in self.rows:
            name = r["name"].lower()
            c = blob.count(name) if len(name) >= 3 else 0
            if not c:
                continue
            where, i = [], low_md.find(name)
            while i >= 0 and len(where) < 3:
                a, b = max(0, i - 24), min(len(md), i + len(name) + 24)
                where.append(md[a:b].replace("\n", " "))
                i = low_md.find(name, i + len(name))
            out.append({"name": r["name"], "kind_label": r["kind_label"], "count": c, "where": where})
        return out


# ── 값 다듬기 ──────────────────────────────────────────────────────────

def _num(v) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "예" if v else "아니오"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return ""
        if v.is_integer() and abs(v) < 1e15:
            return f"{int(v):,}"
        return f"{v:,.4f}".rstrip("0").rstrip(".")
    return str(v)


_UI_PAREN = re.compile(r"\s*\(「[^」]*」[^)]*\)")
_UI_REF = re.compile(r"「[^」]*」\s*(?:화면\s*)?(?:에서|의|에|으로|로)?\s*")
_ENGINEER_ONLY = ("참고-KMS", "기각", "보고서에 올릴", "항목 고르기")


def clean_advice(text: str) -> str:
    """진단결과의 권고에서 앱 화면을 가리키는 말(「대기」 화면 · 「SQL 추적」 …)과 엔지니어에게만 하는 말(기각 · 참고-KMS)을 걷는다."""
    if not text:
        return ""
    keep = []
    for s in re.split(r"(?<=다\.)\s+", text.strip()):
        if any(w in s for w in _ENGINEER_ONLY):
            continue
        s = re.sub(r"\s{2,}", " ", _UI_REF.sub("", _UI_PAREN.sub("", s))).strip()
        if s:
            keep.append(s)
    return " ".join(keep)


def _clean_ui(text) -> str:
    return _UI_PAREN.sub("", str(text)).strip() if isinstance(text, str) else _num(text)


def _crit_line(c: dict) -> str:
    unit = c.get("unit") or ""
    return " · ".join(f"{VERDICT.get(ln.get('level'), '')}{'(' + ln['label'] + ')' if ln.get('label') else ''} {ln.get('op', '')} "
                      f"{_num(ln.get('value'))}{'' if ln.get('label') else unit}" for ln in c.get("lines") or [])


# ── 입력 고르기 ────────────────────────────────────────────────────────

def _panels(view: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for sc in view.get("screens") or []:
        for p in sc.get("panels") or [] if isinstance(sc, dict) else []:
            k = p.get("key") if isinstance(p, dict) else None
            if isinstance(k, str) and k and k not in out:
                out[k] = p
    return out


def _pick(cols: list[str], wanted: list[str]) -> list[int]:
    """열 고르기 — 이름이 같은 것, 없으면 '^' 로 시작하는 정규식. 고른 순서대로, 겹치지 않게."""
    out: list[int] = []
    for w in wanted:
        if w in cols:
            hits = [cols.index(w)]
        elif w.startswith("^"):
            hits = [i for i, c in enumerate(cols) if re.fullmatch(w, c)]
        else:
            hits = []
        out += [i for i in hits if i not in out]
    return out


class _Opt:
    def __init__(self, o: dict, kind_default: str):
        o = o if isinstance(o, dict) else {}
        self.type = o.get("type") if o.get("type") in TYPES else kind_default
        self.include_pending = o.get("include") == "pending"
        self.alias = o.get("alias") is not False
        self.aliases = o.get("aliases") if isinstance(o.get("aliases"), dict) else {}
        self.extra = [x for x in (o.get("extra") or []) if isinstance(x, (list, tuple))][:100] if isinstance(o.get("extra"), list) else []
        self.sql_text = o.get("sql_text") is True
        self.title = str(o.get("title") or "").strip()[:200]
        self.memo = str(o.get("memo") or "").strip()[:MAX_TEXT]
        d = str(o.get("date") or "")
        self.date = d if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) else today()


# ── 문서 조각 ──────────────────────────────────────────────────────────

class _Doc:
    """문서 조각 목록 — 번호는 넣는 순서대로 붙는다(빠지는 절이 있어도 번호가 비지 않는다)."""

    def __init__(self, sql_text: bool):
        self.blocks: list[dict] = []
        self.toc: list[list[str]] = []
        self.h2n = self.h3n = self.apx = 0
        self.sql_text = sql_text

    def add(self, **b) -> None:
        self.blocks.append(b)

    def h2(self, text: str, newpage: bool = False) -> None:
        self.h2n += 1
        self.h3n = 0
        hid, t = f"s{self.h2n}", f"{self.h2n}. {text}"
        self.add(t="h", level=2, text=t, id=hid, newpage=newpage)
        self.toc.append({"id": hid, "text": t})

    def h3(self, text: str) -> None:
        self.h3n += 1
        self.add(t="h", level=3, text=f"{self.h2n}.{self.h3n} {text}", id=f"s{self.h2n}-{self.h3n}", newpage=False)

    def appendix(self, text: str, newpage: bool = False) -> None:
        letter = "ABCDEFGHIJ"[self.apx]
        self.apx += 1
        hid, t = f"a{letter}", f"부록 {letter}. {text}"
        self.add(t="h", level=2, text=t, id=hid, newpage=newpage)
        self.toc.append({"id": hid, "text": t})

    def p(self, text: str) -> None:
        if text:
            self.add(t="p", text=text)

    def muted(self, text: str) -> None:
        if text:
            self.add(t="muted", text=text)

    def kv(self, rows: list[list]) -> None:
        rows = [[str(k), _clean_ui(v)] for k, v in rows if v not in (None, "")]
        if rows:
            self.add(t="kv", rows=rows)

    def table(self, columns: list[str], rows: list[list], caption: str = "") -> bool:
        if not columns or not rows:
            return False
        keep = [i for i, c in enumerate(columns) if self.sql_text or c not in SQL_TEXT_COLS]
        self.add(t="table", columns=[columns[i] for i in keep], rows=[[r[i] if i < len(r) else None for i in keep] for r in rows], caption=caption)
        return True

    def ptable(self, p: dict | None, wanted: list[str] | None = None, limit: int | None = None, caption: str = "", rows=None) -> bool:
        """화면 정의의 표 패널 → 표(고른 열 · 앞 몇 줄)."""
        if not p or p.get("type") != "table":
            return False
        cols = p.get("columns") or []
        idx = list(range(len(cols))) if wanted is None else _pick(cols, wanted)
        src = p.get("rows") or [] if rows is None else rows
        if limit:
            src = src[:limit]
        return self.table([cols[i] for i in idx], [[r[i] if i < len(r) else None for i in idx] for r in src], caption)

    def pkv(self, p: dict | None, keys: list[str] | None = None) -> None:
        if p and p.get("type") == "kv":
            data = p.get("data") or {}
            self.kv([[k, data.get(k)] for k in (keys or list(data))])

    def pstats(self, p: dict | None, skip_sql_hint: bool = True) -> None:
        if p and p.get("type") == "stats":
            rows = []
            for it in p.get("items") or []:
                hint = str(it.get("hint") or "")
                if skip_sql_hint and not self.sql_text and "SQL" in str(it.get("label", "")):
                    hint = hint.split(" · ")[0]          # 「가장 크게 늘어난 SQL」 의 힌트 뒤쪽은 SQL 글이다
                rows.append([it.get("label", ""), f"{_num(it.get('value'))}" + (f" ({hint})" if hint else "")])
            self.kv(rows)

    def chart(self, p: dict | None, caption: str = "", colors: dict | None = None) -> bool:
        if not p or p.get("type") not in ("line", "bar"):
            return False
        series = [{"name": str(s.get("name", "")), "data": list(s.get("data") or []), "color": (colors or {}).get(s.get("name")) or s.get("color")}
                  for s in p.get("series") or [] if any(isinstance(v, (int, float)) for v in s.get("data") or [])]
        if not series or not p.get("labels"):
            return False
        self.add(t="chart", key=str(p.get("key") or "chart"), title=str(p.get("title") or ""), labels=[str(x) for x in p.get("labels") or []],
                 series=series, unit=str(p.get("unit") or ""), stacked=bool(p.get("stacked")), bar=p.get("type") == "bar", caption=caption)
        return True

    def finding(self, f: dict) -> None:
        facts = [[k, v] for k, v in f.get("facts") or [] if self.sql_text or k not in SQL_TEXT_COLS]
        tbl = f.get("table")
        if tbl and isinstance(tbl, dict):
            cols = tbl.get("columns") or []
            keep = [i for i, c in enumerate(cols) if self.sql_text or c not in SQL_TEXT_COLS]
            tbl = {"columns": [cols[i] for i in keep], "rows": [[r[i] if i < len(r) else None for i in keep] for r in tbl.get("rows") or []][:20]}
        self.add(t="finding", verdict=f["verdict"], title=f["title"], name=f.get("name", ""), facts=facts, table=tbl if tbl and tbl["rows"] else None,
                 body=f.get("body", ""), advice=f.get("advice", ""), pending=f.get("pending", False))


# ── 자료 기간 ──────────────────────────────────────────────────────────

def _parts(meta: dict) -> list[dict]:
    return [p for p in meta.get("parts") or [] if isinstance(p, dict)]


def _period(meta: dict) -> tuple[str, bool]:
    """자료 전체의 기간과 그것이 구간인가 — 자료마다 다르다(AWR 하루 · sar.sh 사흘 · EXAchk 한 시점).
    화면 정의의 begin · end 는 AWR 의 것이라 자료마다의 기간(meta.parts)을 먼저 본다. EXAchk 만이면 한 시점이다."""
    spans = [(str(p["begin"]), str(p["end"])) for p in _parts(meta) if p.get("begin") and p.get("end")]
    if spans:
        return f"{min(b for b, _ in spans)} ~ {max(e for _, e in spans)}", True
    b, e = str(meta.get("begin") or ""), str(meta.get("end") or "")
    if b and e and b != e:
        return f"{b} ~ {e}", True
    return b, False


def _period_words(meta: dict) -> tuple[str, str, str]:
    """(제목 밑의 「자료 기간 …」, 요약 첫머리 「… 동안의 자료로 」, 점검 개요의 칸 이름) — 한 시점이면 「시점」 으로"""
    text, span = _period(meta)
    if not text:
        return "", "", "점검 기간"
    if span:
        return f"자료 기간 {text}", f"{text} 동안의 자료로 ", "점검 기간"
    return f"자료 시점 {text}", f"{text} 에 수집한 자료로 ", "점검 시점"


def _part_text(p: dict) -> str:
    """받은 자료 한 줄 — 이름표에 기간이 없으면(sar.sh 는 「2일 23시간」 만) 붙인다."""
    label, b, e = str(p.get("label", "")), str(p.get("begin") or ""), str(p.get("end") or "")
    return label + (f" ({b} ~ {e})" if b and e and b[5:] not in label else "")


# ── 진단결과 고르기 ────────────────────────────────────────────────────

def _norm(f: dict, state: str) -> dict:
    rule = str(f.get("rule") or "")
    own = f.get("report_advice")      # 참고-KMS 의 판정 기준이 정한 보고서 권고(5단계) — 이미 고객에게 하는 말이라 다듬지 않는다
    advice = (own.strip()[:MAX_TEXT] if isinstance(own, str) and own.strip() else
              REPORT_ADVICE.get(rule) if rule in REPORT_ADVICE else clean_advice(str(f.get("advice") or "")))
    return {"id": str(f.get("id") or ""), "rule": rule, "area": str(f.get("area") or ""), "name": str(f.get("name") or ""),
            "verdict": f.get("verdict") if f.get("verdict") in VERDICT else "warn", "title": str(f.get("title") or ""),
            "facts": [[str(a), str(b)] for a, b in (f.get("facts") or []) if b not in (None, "")], "table": f.get("table"),
            "advice": advice if rule != "manual" else str(f.get("advice") or "")[:MAX_TEXT], "body": str(f.get("body") or "")[:MAX_TEXT],
            "pending": state == "pending", "step": f.get("step"), "criterion": f.get("criterion") if isinstance(f.get("criterion"), dict) else None,
            "needs": str(f.get("needs") or ""), "why": str(f.get("why") or "")}


def _manual(m: dict) -> dict | None:
    if not isinstance(m, dict) or not str(m.get("title") or "").strip():
        return None
    return {"id": str(m.get("id") or "")[:40], "rule": "manual", "area": m.get("area") if m.get("area") in AREAS else "",
            "name": "직접 추가", "verdict": m.get("verdict") if m.get("verdict") in ("bad", "warn", "ok") else "warn",
            "title": str(m.get("title"))[:300], "body": str(m.get("body") or "")[:MAX_TEXT], "advice": str(m.get("advice") or "")[:MAX_TEXT], "facts": []}


def _state(f: dict, decisions: dict, pending: bool) -> str | None:
    """보고서에 담나 — 'adopt' · 'pending'(정하지 않은 문제 · 주의, 고른 때만) · None. 판정하지 못함은 담지 않는다(부록으로)."""
    if f.get("verdict") == "na":
        return None
    d = decisions.get(str(f.get("id")))
    if d == "adopt":
        return "adopt"
    if d is None and pending and f.get("verdict") in ("bad", "warn"):
        return "pending"
    return None


def _sorted(fs: list[dict]) -> list[dict]:
    return sorted(fs, key=lambda f: (V_ORDER.get(f["verdict"], 9), AREAS.index(f["area"]) if f["area"] in AREAS else 99))


# ── 차트(SVG) ─────────────────────────────────────────────────────────
# 규격은 설계서 07 §15 「차트」. 분류 색은 검사기를 통과한 8색(앱의 cat 토큰은 회색 한 칸이 색약 구분에서 떨어진다),
# 대기 클래스 색은 1.분석과 같은 토큰 값(web/src/styles/tokens.css 의 밝은 쪽 — 같은 값인지 테스트가 본다).

CAT = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
REST = "#a3adb9"
TOKEN_HEX = {
    "wait-cpu": "#2fa84f", "wait-bgcpu": "#8fd19e", "wait-scheduler": "#b7d97a", "wait-user-io": "#1c6fd1", "wait-system-io": "#35a7d6",
    "wait-concurrency": "#8c2f2a", "wait-application": "#d64a3a", "wait-commit": "#f08a24", "wait-configuration": "#7a5a3a",
    "wait-administrative": "#6f7a3a", "wait-network": "#9a8a6a", "wait-queueing": "#c2b280", "wait-cluster": "#b9a8c9", "wait-other": "#e389b9",
    "cat-2": CAT[0], "cat-1": CAT[1], "cat-3": CAT[2], "cat-4": CAT[3], "cat-5": CAT[4], "cat-6": CAT[5], "cat-7": CAT[6], "cat-8": CAT[7],
    "text-muted": REST,
}
STATUS_HEX = {"CRITICAL": "#dc3c3d", "FAIL": "#f18a59", "WARNING": "#fbb315", "INFO": "#8898aa", "PASS": "#0aac23"}
INK, INK2, INK3, GRID, AXIS = "#0a2540", "#425466", "#6b7c93", "#e6eaf0", "#c3ccd8"
FONT = "-apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif"
CW, PH, MAX_SERIES = 680, 180, 6
_TS = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})")


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def _tw(s: str, size: float) -> float:
    """글자 폭 어림 — 한글 · 한자는 글자 크기, 나머지는 0.6배."""
    return sum(size * (1.0 if ord(ch) >= 0x1100 else 0.6) for ch in str(s))


def _nice(x: float) -> float:
    if x <= 0:
        return 1.0
    e = math.floor(math.log10(x))
    f = x / 10 ** e
    for m in (1, 2, 2.5, 5, 10):
        if f <= m + 1e-9:
            return m * 10 ** e
    return 10.0 ** (e + 1)


def _ticks(lo: float, hi: float) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    step = _nice((hi - lo) / 4)
    v, end, out = math.floor(lo / step) * step, math.ceil(hi / step - 1e-9) * step, []
    while v <= end + step * 1e-6:
        out.append(round(v, 10))
        v += step
    return out


def _tick_label(v: float) -> str:
    a = abs(v)
    if a >= 1e8:
        return f"{v / 1e8:g}억"
    if a >= 1e4:
        return f"{v / 1e4:g}만"
    return f"{int(v):,}" if float(v).is_integer() else f"{v:g}"


def _xlabels(labels: list[str]) -> list[str]:
    ms = [_TS.match(x) for x in labels]
    if labels and all(ms):
        if len({m.group(1, 2, 3) for m in ms}) == 1:
            return [f"{m.group(4)}:{m.group(5)}" for m in ms]
        return [f"{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}" for m in ms]
    return labels


_STEPS = (5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440, 2880, 10080)       # 분 — 하루를 나누어떨어지게(자정에 맞는다)


def _time_ticks(labels: list[str]) -> list[tuple[int, str]] | None:
    """시각 라벨이면 둥근 시각(4시간 · 12시간 · 자정 …)에 눈금을 둔다 — 여러 날이면 자정에 날짜를 적는다. 아니면 None."""
    ms = [_TS.match(x) for x in labels]
    if len(labels) < 3 or not all(ms):
        return None
    ts = [datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5])) for m in ms]
    if any(b <= a for a, b in zip(ts, ts[1:], strict=False)):
        return None
    span = (ts[-1] - ts[0]).total_seconds() / 60
    step = next((s for s in _STEPS if span / s <= 7), _STEPS[-1])
    gap = min((b - a).total_seconds() / 60 for a, b in zip(ts, ts[1:], strict=False))
    multi = ts[0].date() != ts[-1].date()
    t = datetime(ts[0].year, ts[0].month, ts[0].day)
    while t < ts[0] - timedelta(minutes=gap / 2):
        t += timedelta(minutes=step)
    out, j = [], 0
    while t <= ts[-1] + timedelta(minutes=gap / 2):
        while j + 1 < len(ts) and ts[j + 1] <= t:
            j += 1
        k = min((i for i in (j, j + 1) if i < len(ts)), key=lambda i: abs((ts[i] - t).total_seconds()))
        if abs((ts[k] - t).total_seconds()) / 60 <= gap / 2 + 1 and (not out or out[-1][0] != k):
            out.append((k, f"{t.month:02d}-{t.day:02d}" if multi and t.hour == 0 and t.minute == 0 else f"{t.hour:02d}:{t.minute:02d}"))
        t += timedelta(minutes=step)
    return out if len(out) >= 2 else None


def _even_ticks(n: int) -> list[int]:
    """시각이 아닌 라벨 — 같은 간격(1 · 2 · 3 · 4 · 5 · 6 …)으로 여섯 개 남짓."""
    if n <= 1:
        return [0]
    s = next((s for s in (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 24, 25, 30, 50, 60, 100) if (n - 1) / s <= 6), math.ceil((n - 1) / 6))
    return list(range(0, n, s))


def _fold(series: list[dict], stacked: bool) -> list[dict]:
    """계열이 6개를 넘으면 — 쌓은 것은 작은 것을 「나머지」 하나로 더하고, 선은 큰 5개와 나머지의 평균으로."""
    if len(series) <= MAX_SERIES:
        return series
    def size(s):
        vals = [abs(v) for v in s["data"] if isinstance(v, (int, float))]
        return (sum(vals) if stacked else max(vals)) if vals else 0
    order = sorted(range(len(series)), key=lambda i: -size(series[i]))
    keep, rest = sorted(order[:MAX_SERIES - 1]), [series[i] for i in order[MAX_SERIES - 1:]]
    n = max(len(s["data"]) for s in series)
    data = []
    for i in range(n):
        col = [s["data"][i] for s in rest if i < len(s["data"]) and isinstance(s["data"][i], (int, float))]
        data.append((sum(col) if stacked else sum(col) / len(col)) if col else None)
    return [series[i] for i in keep] + [{"name": f"나머지 {len(rest)}개" + ("" if stacked else " 평균"), "data": data, "color": "#rest"}]


def _colors(series: list[dict], palette: dict[str, str] | None = None) -> list[str]:
    """계열 색 — 정해 준 색(#hex · 토큰 · 나머지)이 먼저, 나머지는 분류 색을 순서대로. palette(보고서 하나에 하나)를 넘기면
    같은 이름의 계열은 차트가 달라도 같은 색이다(한 차트 안에서 겹치지 않는 한)."""
    palette = {} if palette is None else palette
    out: list[str | None] = []
    for s in series:
        c = str(s.get("color") or "")
        out.append(REST if c == "#rest" else c if c.startswith("#") else TOKEN_HEX.get(c))
    used = {c for c in out if c}
    for i, s in enumerate(series):
        if out[i]:
            continue
        name = str(s.get("name", ""))
        c = palette.get(name)
        if not c or c in used:
            taken = set(palette.values())
            c = next((x for x in CAT if x not in used and x not in taken), None) or next((x for x in CAT if x not in used), CAT[i % len(CAT)])
            palette.setdefault(name, c)
        out[i] = c
        used.add(c)
    return [c or CAT[0] for c in out]


def svg_chart(spec: dict, palette: dict[str, str] | None = None) -> str:
    """차트 하나 → SVG 글자. 그릴 값이 없으면 ''."""
    labels = spec["labels"]
    n = len(labels)
    stacked, bar = spec["stacked"], spec["bar"]
    series = _fold([dict(s, data=[v if isinstance(v, (int, float)) and not isinstance(v, bool) else None for v in s["data"][:n]] + [None] * (n - len(s["data"])))
                    for s in spec["series"]], stacked)
    colors = _colors(series, palette)
    if stacked:
        present = [any(s["data"][i] is not None for s in series) for i in range(n)]
        tops = [sum(max(s["data"][i] or 0, 0) for s in series) for i in range(n) if present[i]]
        vals = tops
    else:
        vals = [v for s in series for v in s["data"] if v is not None]
    if not vals or n == 0:
        return ""
    lo, hi = min(0.0, min(vals)), max(vals)
    ticks = _ticks(lo, hi if hi > lo else lo + 1)
    if spec["unit"] == "%" and 0 < hi <= 100 and ticks[-1] > 100:
        ticks = [t for t in ticks if t <= 100] + ([100.0] if ticks[-2] < 100 else [])
    t_lo, t_hi = ticks[0], ticks[-1]
    tlabels = [_tick_label(t) for t in ticks]
    ml, mr, top = max(32.0, max(_tw(t, 10.5) for t in tlabels) + 12), 14.0, 46.0
    pw = CW - ml - mr

    def y(v: float) -> float:
        return round(top + PH - (v - t_lo) / (t_hi - t_lo) * PH, 1)

    def x(i: int) -> float:
        return round(ml + (i / (n - 1) * pw if n > 1 else pw / 2), 1)

    band = pw / n
    xl = _xlabels(labels)
    parts: list[str] = []
    # 격자 · 눈금
    for t, lab in zip(ticks, tlabels, strict=True):
        yy = y(t)
        parts.append(f'<line x1="{ml}" x2="{CW - mr}" y1="{yy}" y2="{yy}" stroke="{AXIS if t == 0 else GRID}" stroke-width="1"/>')
        parts.append(f'<text x="{ml - 6}" y="{yy + 3.5}" text-anchor="end" font-size="10.5" fill="{INK3}">{_e(lab)}</text>')
    # x 눈금
    rot = False
    if bar:
        idx = list(range(n)) if n <= 16 else _even_ticks(n)
        rot = any(_tw(xl[i], 10.5) > band - 4 for i in idx)
        xs = [(round(ml + (i + 0.5) * band, 1), xl[i]) for i in idx]
    else:
        xs = [(x(i), lab) for i, lab in _time_ticks(labels) or [(i, xl[i]) for i in _even_ticks(n)]]
    base = top + PH
    xlab_h = 18.0
    for xx, lab in xs:
        if rot:
            parts.append(f'<text transform="translate({xx},{base + 12}) rotate(-35)" text-anchor="end" font-size="10.5" fill="{INK3}">{_e(lab)}</text>')
        else:
            w = _tw(lab, 10.5)
            cx = min(max(xx, ml + w / 2), CW - mr - w / 2)
            parts.append(f'<text x="{round(cx, 1)}" y="{base + 15}" text-anchor="middle" font-size="10.5" fill="{INK3}">{_e(lab)}</text>')
    if rot:
        xlab_h = max(_tw(lab, 10.5) for _, lab in xs) * 0.58 + 16
    # 표시
    unit = spec["unit"]
    if bar and stacked:
        bw = min(24.0, band * 0.6)
        for i in range(n):
            cx, cum = ml + (i + 0.5) * band, 0.0
            segs = [(j, v) for j, s in enumerate(series) if (v := s["data"][i]) is not None and v > 0]
            for m, (j, v) in enumerate(segs):
                y1, y0 = y(cum + v), y(cum)
                h = max(y0 - y1 - (2 if m else 0), 0.5)          # 띠 사이 2px 틈
                r = 4 if m == len(segs) - 1 else 0
                parts.append(f'<path d="{_bar_d(cx - bw / 2, y0 - (2 if m else 0), bw, h, r)}" fill="{colors[j]}"><title>{_e(labels[i])} · {_e(series[j]["name"])}: {_e(_num(v))}{_e(unit)}</title></path>')
                cum += v
    elif bar:
        k = len(series)
        gw = min(band * 0.72, k * 24 + (k - 1) * 2)
        bw = (gw - (k - 1) * 2) / k
        for i in range(n):
            x0 = ml + (i + 0.5) * band - gw / 2
            for j, s in enumerate(series):
                v = s["data"][i]
                if v is None:
                    continue
                y0, y1 = y(0), y(v)
                parts.append(f'<path d="{_bar_d(x0 + j * (bw + 2), max(y0, y1), bw, abs(y0 - y1), 4 if v > 0 else 0)}" fill="{colors[j]}"><title>{_e(labels[i])} · {_e(s["name"])}: {_e(_num(v))}{_e(unit)}</title></path>')
    elif stacked:
        cum = [0.0] * n
        for j, s in enumerate(series):
            upper = [cum[i] + max(s["data"][i] or 0, 0) for i in range(n)]
            shapes = []
            for run in _runs(present):
                if len(run) == 1:
                    i = run[0]
                    shapes.append(f'<rect x="{x(i) - 1.5}" y="{y(upper[i])}" width="3" height="{max(y(cum[i]) - y(upper[i]), 0)}" fill="{colors[j]}"/>')
                    continue
                pts = [f"{x(i)},{y(upper[i])}" for i in run] + [f"{x(i)},{y(cum[i])}" for i in reversed(run)]
                shapes.append(f'<polygon points="{" ".join(pts)}" fill="{colors[j]}" stroke="#ffffff" stroke-width="1" stroke-linejoin="round"/>')
            parts.append(f'<g><title>{_e(s["name"])}</title>{"".join(shapes)}</g>')
            cum = [upper[i] if present[i] else cum[i] for i in range(n)]
    else:
        for j, s in enumerate(series):
            have = [v is not None for v in s["data"]]
            shapes = []
            for run in _runs(have):
                if len(run) == 1:
                    i = run[0]
                    shapes.append(f'<circle cx="{x(i)}" cy="{y(s["data"][i])}" r="3.5" fill="{colors[j]}" stroke="#ffffff" stroke-width="1.5"/>')
                else:
                    pts = " ".join(f"{x(i)},{y(s['data'][i])}" for i in run)
                    shapes.append(f'<polyline points="{pts}" fill="none" stroke="{colors[j]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
            parts.append(f'<g><title>{_e(s["name"])}</title>{"".join(shapes)}</g>')
    # 범례 — 계열이 둘 이상이면 언제나. 글자는 글자색
    leg: list[str] = []
    ly = base + xlab_h + 14
    if len(series) > 1:
        lx = ml
        for j, s in enumerate(series):
            w = 18 + _tw(s["name"], 11) + 16
            if lx + w > CW - mr and lx > ml:
                lx, ly = ml, ly + 18
            sw = (f'<rect x="{round(lx, 1)}" y="{round(ly - 8, 1)}" width="10" height="10" rx="2" fill="{colors[j]}"/>' if stacked or bar else
                  f'<line x1="{round(lx, 1)}" x2="{round(lx + 12, 1)}" y1="{round(ly - 3, 1)}" y2="{round(ly - 3, 1)}" stroke="{colors[j]}" stroke-width="2.5" stroke-linecap="round"/>')
            leg.append(sw + f'<text x="{round(lx + 17, 1)}" y="{round(ly + 1, 1)}" font-size="11" fill="{INK2}">{_e(s["name"])}</text>')
            lx += w
        height = ly + 12
    else:
        height = base + xlab_h + 8
    title = spec["title"]
    head = (f'<text x="0" y="16" font-size="13" font-weight="600" fill="{INK}">{_e(title)}</text>'
            f'<text x="0" y="34" font-size="10.5" fill="{INK3}">{_e(unit)}</text>')
    h = round(height)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {CW} {h}" width="{CW}" height="{h}" role="img" aria-label="{_e(title)}" '
            f'font-family="{_e(FONT)}"><title>{_e(title)}</title><rect width="{CW}" height="{h}" fill="#ffffff"/>{head}{"".join(parts)}{"".join(leg)}</svg>')


def _runs(flags: list[bool]) -> list[list[int]]:
    out: list[list[int]] = []
    cur: list[int] = []
    for i, f in enumerate(flags):
        if f:
            cur.append(i)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _bar_d(x: float, y_bottom: float, w: float, h: float, r: float) -> str:
    """막대 — 바닥(y_bottom)에서 위로 h. r > 0 이면 위 모서리만 둥글게."""
    x, w, h = round(x, 1), round(max(w, 0.5), 1), round(max(h, 0), 1)
    yt = round(y_bottom - h, 1)
    r = min(r, w / 2, h)
    if r <= 0:
        return f"M{x},{round(y_bottom, 1)}V{yt}H{round(x + w, 1)}V{round(y_bottom, 1)}Z"
    return (f"M{x},{round(y_bottom, 1)}V{round(yt + r, 1)}Q{x},{yt} {round(x + r, 1)},{yt}H{round(x + w - r, 1)}"
            f"Q{round(x + w, 1)},{yt} {round(x + w, 1)},{round(yt + r, 1)}V{round(y_bottom, 1)}Z")


# ── 정기 점검 결과서 ───────────────────────────────────────────────────

def _area_block(d: _Doc, fs: list[dict], area: str, na: list[dict]) -> None:
    """한 영역의 진단결과 — 담은 것(문제 · 주의 · 양호 순), 없으면 한 줄. 판정하지 못한 규칙은 이름만(까닭은 부록)."""
    mine = _sorted([f for f in fs if f["area"] == area])
    for f in mine:
        d.finding(f)
    if not mine:
        d.muted("이 영역에서 보고서에 담은 진단결과는 없다.")
    miss = [f for f in na if f["area"] == area]
    if miss:
        d.muted("판정하지 못한 것: " + " · ".join(f["name"] for f in miss) + " — 까닭과 필요한 자료는 부록.")


def _report_hc(d: _Doc, view: dict, P: dict, fs: list[dict], picks: list[dict], na: list[dict], opt: _Opt, rules_n: int) -> None:
    meta = view.get("meta") or {}
    bad = [f for f in fs if f["verdict"] == "bad"]
    warn = [f for f in fs if f["verdict"] == "warn"]
    ok = [f for f in fs if f["verdict"] == "ok"]

    # 1. 요약
    d.h2("요약")
    _, lead, period_key = _period_words(meta)
    mans = sum(1 for f in fs if f["rule"] == "manual")
    d.p(lead + f"규칙 {rules_n - len(na)}개가 판정했고, 진단결과 {len(fs)}건을 이 보고서에 담았다"
        + (f"(엔지니어가 직접 더한 {mans}건 포함)" if mans else "") + " — "
        f"문제 {len(bad)} · 주의 {len(warn)} · 양호 {len(ok)}." + (f" EXAchk 항목은 {len(picks)}개를 골랐다." if picks else "")
        + (f" 자료가 없어 판정하지 못한 규칙이 {len(na)}개 있다(부록)." if na else ""))
    if bad or warn:
        d.add(t="list", items=[f"[{VERDICT[f['verdict']]}] {f['title']}" + (" (확인 전)" if f["pending"] else "") for f in _sorted(bad + warn)])
    elif not fs:
        d.muted("담은 진단결과가 없다.")

    # 2. 점검 개요
    d.h2("점검 개요")
    db = (P.get("awr.overview.db") or {}).get("data") or {}
    target = " · ".join(x for x in (db.get("DB 이름", ""), f"Oracle {db['버전']}" if db.get("버전") else "",
                                    f"RAC {len(meta.get('instances') or [])}노드" if db.get("RAC") == "YES" else "",
                                    "Exadata" if str(db.get("Exadata", "")).startswith("예") else "") if x)
    parts = [_part_text(p) for p in _parts(meta)] or [str(meta.get("title") or "")]
    d.kv([["대상", target], [period_key, _period(meta)[0]], ["받은 자료", " / ".join(x for x in parts if x)],
          ["방법", "받은 자료를 프로그램이 읽어 숫자 · 차트를 만들고, 정해 둔 규칙이 판정했다. 보고서에 담을 진단결과는 엔지니어가 골랐다(채택)."],
          ["작성일", opt.date]])
    if opt.memo:
        d.add(t="p", text=opt.memo, pre=True)

    # 3. 시스템 자원 사용 현황
    d.h2("시스템 자원 사용 현황", newpage=True)
    d.h3("DB 서버 CPU")
    if not d.chart(P.get("sar.host.cpu"), "DB 서버 CPU 사용률(100 − idle). 점 하나 = 5분 평균. 빈칸 = 수집이 끊긴 시간."):
        d.chart(P.get("awr.os.host_cpu"), "AWR 리포트의 호스트 CPU 사용률(100 − %Idle) — 리포트 구간의 평균이라 짧은 튐은 묻힌다.")
    d.chart(P.get("sar.host.hourly"), "받은 날들의 같은 시(時) 평균 — 매일 같은 시간에 오르면 업무 · 배치의 피크다.")
    if not d.ptable(P.get("sar.host.summary"), ["노드", "CPU 평균 %", "CPU 95% 지점", "CPU 최대 %", "최대 시각(5분 칸)", "run queue 평균", "run queue 최대"]):
        d.ptable(P.get("awr.os.host_cpu_table"))
    _area_block(d, fs, "서버 자원", na)
    d.h3("메모리")
    if not d.chart(P.get("sar.host.mem_real"), "메모리 실사용률 = (전체 − free − inactive) ÷ 전체."):
        d.chart(P.get("sar.host.mem_gb"), "메모리 사용량(GB).")
    d.ptable(P.get("sar.host.summary"), ["노드", "메모리 실사용 %", "실사용 최대 %", "swap 최대 %"])
    _area_block(d, fs, "메모리", na)
    if any(k in P for k in ("sar.cell.cpu", "sar.cell.summary", "awr.exa.cell_cpu")) or any(f["area"] == "스토리지 서버" for f in fs):
        d.h3("스토리지 서버")
        if not d.chart(P.get("sar.cell.cpu"), "셀 CPU 사용률. 점 하나 = 5분 평균."):
            d.chart(P.get("awr.exa.cell_cpu"), "AWR 리포트의 셀 CPU(Top Cells by CPU).")
        d.chart(P.get("sar.cell.flash_mbps"), "Flash 읽기 · 쓰기 처리량 — 셀을 더한 값.")
        d.chart(P.get("sar.cell.disk_mbps"), "Disk 읽기 · 쓰기 처리량 — 셀을 더한 값.")
        d.ptable(P.get("sar.cell.summary"), ["셀", r"^CPU.* 평균 %", r"^CPU.* 최대 %", "Flash 읽기 MB/s", "Flash 사용률 평균 %", "Flash 서비스 시간 ms",
                                             "Disk 사용률 평균 %", "Disk 사용률 최대 %", "Disk 서비스 시간 ms"])
        _area_block(d, fs, "스토리지 서버", na)

    # 4. DB 관점 사용 현황
    d.h2("DB 관점 사용 현황", newpage=True)
    if not any(k.startswith("awr.") for k in P):
        d.muted("AWR 리포트를 받지 않아 DB 관점(부하 · 대기 · SQL · 구성)은 보지 못했다.")
    d.h3("부하")
    d.pstats(P.get("awr.stats"))
    d.chart(P.get("awr.overview.aas"), "평균 활성 세션 = DB Time(초/초). 코어 수에 가까워지면 CPU 가 모자란다.")
    d.ptable(P.get("awr.overview.peaks"), caption="부하가 높았던 구간 — 평균 활성 세션이 큰 순서로 5개.")
    _area_block(d, fs, "DB 부하", na)
    d.h3("대기")
    d.chart(P.get("awr.wait.classes"), "세션이 쓴 시간(포그라운드)을 대기 클래스로 쌓았다 — 높이 ≈ 평균 활성 세션. DB CPU 는 대기가 아니라 CPU 를 쓴 시간이다.")
    d.ptable(P.get("awr.wait.top"), ["이벤트", "Wait class", "대기 시간(초)", "평균(ms)", "DB Time 대비 %"], limit=10, caption="대기 이벤트(포그라운드) — 구간 합계 상위 10.")
    _area_block(d, fs, "대기", na)
    d.h3("SQL")
    d.ptable(P.get("awr.sql.top_elapsed"), ["SQL ID", "경과시간(초)", "실행", "건당(초)", "한 구간 최대 %Total", "CPU %", "I/O %", "모듈", "SQL(앞부분)"], limit=10,
             caption="경과시간 합계 상위 10 — 리포트의 상위 목록에 든 구간의 값만 더했다. 건당 = 합계 ÷ 실행.")
    _area_block(d, fs, "SQL", na)
    d.h3("구성")
    d.chart(P.get("awr.load.log_switch"), "온라인 리두 로그 전환 — 시간당 횟수. Oracle 은 많아야 20분에 한 번(시간당 3회)을 권한다.")
    _area_block(d, fs, "구성", na)
    if any(k.startswith("awr.exa.") for k in P) or any(f["area"] == "Exadata" for f in fs):
        d.h3("Exadata 기능 활용")
        d.pstats(P.get("awr.exa.stats"))
        d.chart(P.get("awr.exa.passthru"), "Passthru — 스마트 스캔 대상 중 셀이 거르지 않고 블록째 넘긴 몫. 높으면 스마트 스캔이 일을 하지 않았다.")
        d.chart(P.get("awr.exa.saved"), "스마트 스캔으로 줄인 전송 — 1 − 돌려받은 바이트 ÷ 대상.")
        _area_block(d, fs, "Exadata", na)

    # 5. 구성 점검(EXAchk)
    if any(k.startswith("exachk.") for k in P) or picks or any(f["area"] == "EXAchk" for f in fs):
        d.h2("구성 점검(EXAchk)", newpage=True)
        d.pstats(P.get("exachk.stats"))
        d.pkv(P.get("exachk.env"), ["수행", "EXAchk 판", "장비", "Exadata 소프트웨어", "OS · 커널", "Grid Infrastructure", "DB 서버", "스토리지 서버", "점검 결과"])
        d.chart(P.get("exachk.by_target"), "대상 종류별 결과 건수 — 결과는 EXAchk 의 판정 그대로다.", colors=STATUS_HEX)
        for f in _sorted([f for f in fs if f["area"] == "EXAchk"]):
            d.finding(f)
        if picks:
            d.table(["No", "결과", "점검 항목", "대상", "중요도", "서비스 중 조치"],
                    [[i + 1, p["status"], p["name"], p["target"] + (f" — {p['where']}" if p["where"] else ""), p["sev"], p["online"]] for i, p in enumerate(picks)],
                    caption="보고서에 올린 EXAchk 항목 — 중요도 · 서비스 중 조치는 엔지니어가 정했다.")
            d.add(t="exachk", items=[{"no": i + 1, "status": p["status"], "name": p["name"], "message": p["message"], "action": p["action"]} for i, p in enumerate(picks)])
        else:
            d.muted("보고서에 올린 EXAchk 항목이 없다.")

    # 6. 진단결과 정리와 권고
    d.h2("진단결과 정리와 권고", newpage=True)
    rows = [[i + 1, f["area"] or "—", VERDICT[f["verdict"]] + (" (확인 전)" if f["pending"] else ""), f["title"], f["advice"]] for i, f in enumerate(_sorted(bad + warn))]
    if not d.table(["No", "영역", "판정", "진단결과", "권고"], rows):
        d.muted("문제 · 주의로 담은 진단결과가 없다.")
    if ok:
        d.p("양호로 확인한 것")
        d.add(t="list", items=[f"{f['area'] or '—'} — {f['title']}" for f in ok])
    if picks:
        d.muted(f"EXAchk 항목 {len(picks)}개의 조치는 「구성 점검(EXAchk)」 의 표.")


# ── 급한 분석 보고 ─────────────────────────────────────────────────────

def _report_urgent(d: _Doc, view: dict, P: dict, nfs: list[dict], others: list[dict], narrow: dict | None, cmp_meta: dict, opt: _Opt) -> None:
    steps = (narrow or {}).get("steps") or [{"no": k, "label": v} for k, v in ((1, "부하와 시간 구성"), (2, "대기 이벤트"), (3, "SQL"), (4, "바뀐 설정"))]
    cand = [f for f in nfs if f["verdict"] in ("bad", "warn")]

    # 1. 요약
    d.h2("요약")
    d.kv([["증상", opt.memo or "(적지 않았다)"], ["정상 구간", (narrow or {}).get("a_label", "")], ["문제 구간", (narrow or {}).get("b_label", "")]])
    if not narrow:
        d.muted("두 구간을 견줄 자료가 없다 — AWR 리포트를 두 구간 이상 넣어야 한다.")
    if cand:
        d.p("원인 후보 — 좁히기에서 문제 · 주의로 담은 것")
        d.add(t="list", items=[f"[{VERDICT[f['verdict']]}] {f['title']}" + (" (확인 전)" if f["pending"] else "") for f in sorted(cand, key=lambda f: (f.get("step") or 9))])
    elif narrow:
        d.muted("좁히기에서 원인 후보로 담은 진단결과가 없다.")

    # 2. 분석 구간
    d.h2("분석 구간")
    if narrow:
        how = cmp_meta.get("how_text", "")
        d.kv([["정상 구간", narrow.get("a_label", "")], ["문제 구간", narrow.get("b_label", "")], ["고른 방법", how]])
        d.chart(P.get("cmp.aas"), "평균 활성 세션 — 고른 두 구간을 색으로 나눴다(인스턴스 합).")
        d.ptable(P.get("cmp.insts"), caption="인스턴스마다 — 세션 = 평균 활성 세션, 호스트 CPU = 100 − %Idle.")

    # 3. 원인 좁히기
    d.h2("원인 좁히기")
    d.muted("부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정 순으로 늘어난 몫을 따라갔다. 값은 모두 초당(구간 길이로 나눴다).")
    for st in steps:
        no = st.get("no")
        d.h3(str(st.get("label", "")))
        if no == 1:
            d.chart(P.get("cmp.class_bar"), "DB CPU 와 대기 클래스마다 평균 활성 세션 — 두 막대의 차이가 문제 구간에 더 든 시간이다.")
            d.ptable(P.get("cmp.class"), limit=8, caption="시간 구성 — 늘어난 순(세션 = 평균 활성 세션, 배율 = 문제 ÷ 정상).")
        elif no == 2:
            d.ptable(P.get("cmp.events"), ["이벤트", "Wait class", "정상(세션)", "문제(세션)", "차이", "정상 평균(ms)", "문제 평균(ms)", "비고"], limit=10,
                     caption="대기 이벤트 — 늘어난 순 상위 10.")
        elif no == 3:
            d.ptable(P.get("cmp.sql"), ["SQL ID", "정상(세션)", "문제(세션)", "차이", "정상 실행(회/시)", "문제 실행(회/시)", "정상 건당(초)", "문제 건당(초)", "비고", "모듈", "SQL(앞부분)"],
                     limit=10, caption="SQL — 경과시간이 늘어난 순 상위 10. 건당 = 경과시간 합 ÷ 실행 합.")
        elif no == 4 and not d.ptable(P.get("cmp.params"), caption="두 구간 사이에 바뀐 초기화 파라미터(리포트에는 기본값에서 바꾼 것만 나온다)."):
            d.muted("두 구간 사이에 바뀐 초기화 파라미터가 리포트에 없다.")
        mine = [f for f in nfs if f.get("step") == no]
        for f in mine:
            d.finding(f)
        if not mine and narrow:
            d.muted("이 단계에서 담은 진단결과는 없다.")

    # 4. 그 밖의 진단결과
    d.h2("그 밖의 진단결과")
    for f in _sorted(others):
        d.finding(f)
    if not others:
        d.muted("좁히기 밖에서 담은 진단결과는 없다.")

    # 5. 권고 정리
    d.h2("권고 정리")
    allf = sorted(cand, key=lambda f: (f.get("step") or 9)) + _sorted([f for f in others if f["verdict"] in ("bad", "warn")])
    rows = [[i + 1, (next((s["label"] for s in steps if s.get("no") == f.get("step")), "") if f.get("step") else f["area"] or "—"),
             VERDICT[f["verdict"]] + (" (확인 전)" if f["pending"] else ""), f["title"], f["advice"]] for i, f in enumerate(allf)]
    if not d.table(["No", "단계 · 영역", "판정", "진단결과", "권고"], rows):
        d.muted("문제 · 주의로 담은 진단결과가 없다.")


# ── 부록 ──────────────────────────────────────────────────────────────

def _source(ln: dict) -> str:
    """선 하나의 출처 — 「출처 (어디서 온 기준 · 검증 상태)」. 출처 글이 어디서 온 기준으로 시작하면(「일반 지식 — …」) 겹쳐 쓰지 않는다."""
    src, origin, status = str(ln.get("source") or ""), str(ln.get("origin") or ""), str(ln.get("status") or "")
    tail = " · ".join(x for x in (origin if origin and not src.startswith(origin) else "", status) if x)
    return f"{src} ({tail})" if tail else src


def _appendix_criteria(d: _Doc, fs: list[dict]) -> None:
    seen, rows, changed = set(), [], False
    for f in fs:
        c = f.get("criterion")
        if not c or f["rule"] in seen:
            continue
        seen.add(f["rule"])
        changed |= bool(c.get("changed"))
        srcs = list(dict.fromkeys(_source(ln) for ln in c.get("lines") or []))
        rows.append([f["name"] + (" ＊" if c.get("changed") else ""), c.get("measure", ""), _crit_line(c), " · ".join(srcs), c.get("basis", "")])
    d.appendix("판정 기준과 출처", newpage=True)
    if not d.table(["규칙", "잰 것", "기준", "출처(어디서 온 기준 · 검증 상태)", "기준 버전"], rows):
        d.muted("담은 진단결과 중 규칙이 판정한 것이 없다.")
    d.muted("검증 상태 — 검증됨: Oracle 문서 · 도구 자신의 판정으로 확인한 것, 옛 자료 기준: 이전 판 · 이전 자료의 값, 미검증: 확인하지 않은 일반 지식 · 받은 자료의 값."
            + (" ＊ 표시는 기본 기준 대신 엔지니어가 정한 기준을 쓴 규칙이다." if changed else "")
            + " 직접 추가한 진단결과는 엔지니어의 판단이라 기준이 없다.")


def _appendix_about(d: _Doc, opt: _Opt, al: Aliaser) -> None:
    d.appendix("이 보고서에 대하여")
    n = len({r["alias"] for r in al.rows if r["count"]})
    d.kv([["만든 방법", "받은 자료를 프로그램이 읽어 숫자 · 차트를 만들고, 정해 둔 규칙이 판정했다. 보고서에 담을 진단결과는 엔지니어가 골랐다. "
                     "문장 · 숫자를 LLM 으로 만들지 않았다."],
          ["이름 바꾸기", f"켜짐 — DB · 인스턴스 · 서버 · 셀 이름을 별칭으로 바꿨다(별칭 {n}개)" if opt.alias else "꺼짐 — 실제 이름 그대로"],
          ["SQL 글 · 모듈", "넣었다" if opt.sql_text else "넣지 않았다(스키마 · 응용 이름이 들 수 있다)"],
          ["틀", TEMPLATE_BASIS], ["작성일", opt.date]])


# ── 입구 ──────────────────────────────────────────────────────────────

def build_report(view: dict, decisions: dict | None = None, manual: list | None = None, exachk: dict | None = None, options: dict | None = None) -> dict:
    """화면 정의 + 사람이 정한 것 → {title, type, md, html, charts[{file, title, svg}], names[], leftover[], counts}.
    view 는 읽기만 한다(표본은 캐시된 것을 그대로 넘긴다)."""
    if not isinstance(view, dict) or not isinstance(view.get("meta"), dict) or not isinstance(view.get("screens"), list):
        raise BundleError("화면 정의의 모양이 아닙니다.")
    meta = view["meta"]
    fd = view.get("findings")
    if not isinstance(fd, dict):
        raise BundleError("AWR 수집 결과(csv.zip)로는 아직 보고서를 만들지 않습니다 — AWR 리포트 · sar.sh 로그 · EXAchk 결과를 넣어 주세요.")
    decisions = {str(k): v for k, v in (decisions or {}).items() if v in ("adopt", "reject")} if isinstance(decisions, dict) else {}
    opt = _Opt(options or {}, "urgent" if fd.get("suggest") == "narrow" else "hc")
    P = _panels(view)

    rules = [f for f in fd.get("rules") or [] if isinstance(f, dict)]
    mans = [m for m in (_manual(x) for x in (manual or [])[:MAX_MANUAL]) if m]
    narrow = fd.get("narrow") if isinstance(fd.get("narrow"), dict) else None
    nitems = [f for f in (narrow or {}).get("items") or [] if isinstance(f, dict)]
    if not narrow:
        opt.type = "hc"           # 견줄 두 구간이 없다(AWR 이 없거나 시간 자리가 하나) — 급한 분석 보고의 뼈대가 빈다. 화면도 그 선택지를 숨긴다

    def take(fs: list[dict]) -> list[dict]:
        out = [_norm(f, st) for f in fs if (st := _state(f, decisions, opt.include_pending))]
        if not opt.sql_text:          # 제목 끝의 「(모듈)」 도 뺀다 — 응용 이름이 든다
            for f in out:
                for k, v in f["facts"]:
                    if k in SQL_TEXT_COLS and v:
                        f["title"] = f["title"].replace(f" ({v})", "")
        return out
    rule_fs = take(rules) + take(mans)
    na = [_norm(f, "na") for f in rules if f.get("verdict") == "na"]
    choices = exachk if isinstance(exachk, dict) else {}
    picks = []
    for p in fd.get("exachk") or []:
        if not isinstance(p, dict):
            continue
        c = choices.get(str(p.get("id"))) if isinstance(choices.get(str(p.get("id"))), dict) else {}
        pick = c.get("pick") if isinstance(c.get("pick"), bool) else bool(p.get("suggest_pick"))
        if pick:
            picks.append({"status": str(p.get("status", "")), "name": str(p.get("name", "")), "target": str(p.get("target", "")), "where": str(p.get("where", "")),
                          "message": str(p.get("message", "")), "action": str(p.get("action", "")),
                          "sev": c.get("sev") if c.get("sev") in SEVERITIES else (p.get("suggest_sev") if p.get("suggest_sev") in SEVERITIES else "중"),
                          "online": c.get("online") if c.get("online") in ONLINE else "확인 필요"})
    picks.sort(key=lambda p: (SEVERITIES.index(p["sev"]), ("CRITICAL", "FAIL", "WARNING").index(p["status"]) if p["status"] in ("CRITICAL", "FAIL", "WARNING") else 9))

    nfs = take(nitems) if opt.type == "urgent" else []
    d = _Doc(opt.sql_text)
    names = meta.get("names") if isinstance(meta.get("names"), dict) else {}
    db0 = (names.get("db") or [""])[0]
    title = opt.title or (f"{db0} " if db0 else "") + ("정기 점검 결과서" if opt.type == "hc" else "성능 문제 분석 보고")
    d.add(t="title", text=title, sub=[x for x in (f"{TYPES[opt.type]} · 초안", _period_words(meta)[0], f"작성일 {opt.date}") if x])
    if opt.type == "hc":
        _report_hc(d, view, P, rule_fs, picks, na, opt, len(rules))
        _appendix_criteria(d, rule_fs)
        d.appendix("판정하지 못한 것")
        if not d.table(["규칙", "영역", "까닭", "필요한 자료"], [[f["name"], f["area"], f["why"], f["needs"]] for f in na]):
            d.muted("모든 규칙이 판정했다.")
        d.appendix("받은 자료")
        d.kv([[PART_KIND.get(p.get("kind"), str(p.get("kind", ""))), _part_text(p)] for p in _parts(meta)] or [["자료", meta.get("title", "")]])
        d.pkv(P.get("sar.info"), ["수집 도구", "기간", "간격", "DB 서버", "스토리지 서버", "파일"])
        d.muted(f"받은 파일 {_num(meta.get('files'))}개 중 {_num(meta.get('files_with_data'))}개를 읽었다." if meta.get("files") else "")
    else:
        cmp_sc = next((s for s in view["screens"] if isinstance(s, dict) and s.get("id") == "compare"), {})
        cm = cmp_sc.get("compare") if isinstance(cmp_sc.get("compare"), dict) else {}
        dflt = cm.get("default") if isinstance(cm.get("default"), dict) else {}
        is_default = bool(narrow) and narrow.get("a") == dflt.get("a") and narrow.get("b") == dflt.get("b")
        how = ((HOW_FOLDER if opt.alias and dflt.get("how") == "folder" else str(dflt.get("why") or "")) if is_default else "엔지니어가 고른 구간")
        _report_urgent(d, view, P, nfs, rule_fs, narrow, {"how_text": how}, opt)
        d.appendix("견주기 전에 볼 것", newpage=True)
        if not d.ptable(P.get("cmp.notes")):
            d.muted("두 구간 비교 자료가 없다.")
        lp = P.get("cmp.lp")
        if lp and lp.get("type") == "table":
            def drift(r):
                x = r[4] if len(r) > 4 and isinstance(r[4], (int, float)) and r[4] > 0 else None
                return abs(math.log(x)) if x else -1
            moved = sorted([r for r in lp.get("rows") or [] if drift(r) >= math.log(1.2)], key=lambda r: -drift(r))[:15]
            d.appendix("Load Profile — 크게 달라진 지표")
            if not d.ptable(lp, rows=moved, caption="정상 대 문제(초당) — 배율이 1.2배 넘게 달라진 지표, 큰 순서로 15개까지."):
                d.muted("1.2배 넘게 달라진 지표가 없다.")
        _appendix_criteria(d, nfs + rule_fs)
    # 이름 바꾸기 — 문서 조각 전체를 한 번에. 「이 보고서에 대하여」 는 바꾼 뒤에 붙인다(별칭 수를 그때 안다 · 이름이 들지 않는다)
    al = Aliaser(names, on=opt.alias, overrides=opt.aliases, extra=opt.extra)
    blocks = al.deep(d.blocks)
    _appendix_about(d, opt, al)
    blocks += d.blocks[len(blocks):]
    blocks.insert(1, {"t": "toc", "items": d.toc})

    charts, palette = [], {}
    for b in blocks:
        if b.get("t") == "chart":
            svg = svg_chart(b, palette)
            if svg:
                b["svg"] = svg
                b["file"] = f"charts/{len(charts) + 1:02d}-{b['key'].replace('.', '-')}.svg"
                charts.append({"file": b["file"], "title": b["title"], "svg": svg})
    blocks = [b for b in blocks if b.get("t") != "chart" or b.get("svg")]
    title_a = blocks[0]["text"]
    md = _to_md(blocks)
    page = _to_html(blocks, title_a)
    left = al.leftover([md] + [c["svg"] for c in charts], md)
    # 건수는 이 보고서에 든 것만 — 급한 분석 보고에는 EXAchk 절도 「판정하지 못한 것」 부록도 없다(화면이 "(부록)" 이라 적는다)
    counts = {"findings": len(rule_fs) + len(nfs), "charts": len(charts), "exachk": len(picks) if opt.type == "hc" else 0,
              "na": len(na) if opt.type == "hc" else 0, "pending": sum(1 for b in blocks if b.get("t") == "finding" and b.get("pending"))}
    return {"title": title_a, "type": opt.type, "date": opt.date, "md": md, "html": page, "charts": charts,
            "names": [dict(r) for r in al.rows], "leftover": left, "counts": counts}


def report_zip(rep: dict) -> bytes:
    """보고서.md · 보고서.html · charts/*.svg — 항목 시각은 작성일로 고정(같은 보고서면 같은 zip)."""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(rep.get("date") or ""))
    dt = (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0, 0, 0) if m else (2026, 1, 1, 0, 0, 0)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in [("보고서.md", rep["md"]), ("보고서.html", rep["html"])] + [(c["file"], c["svg"]) for c in rep["charts"]]:
            zf.writestr(zipfile.ZipInfo(name, date_time=dt), data.encode("utf-8"), compress_type=zipfile.ZIP_DEFLATED)
    return buf.getvalue()


# ── Markdown ──────────────────────────────────────────────────────────

def _md_text(s) -> str:
    return str(s).replace("<", "&lt;").replace(">", "&gt;")


def _md_cell(v) -> str:
    return _md_text(_num(v)).replace("|", "\\|").replace("\r", "").replace("\n", " / ").strip()


def _md_table(cols: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(_md_cell(c) for c in cols) + " |", "|" + "|".join("---:" if _numeric_col(rows, i) else "---" for i in range(len(cols))) + "|"]
    out += ["| " + " | ".join(_md_cell(r[i] if i < len(r) else "") for i in range(len(cols))) + " |" for r in rows]
    return "\n".join(out)


def _numeric_col(rows: list[list], i: int) -> bool:
    vals = [r[i] for r in rows if i < len(r) and r[i] not in (None, "")]
    return bool(vals) and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals)


def _to_md(blocks: list[dict]) -> str:
    out: list[str] = []
    for b in blocks:
        t = b["t"]
        if t == "title":
            out += [f"# {_md_text(b['text'])}", "", " · ".join(_md_text(x) for x in b["sub"]), ""]
        elif t == "toc":
            out += ["**목차**", ""] + [f"- {_md_text(x['text'])}" for x in b["items"]] + [""]
        elif t == "h":
            out += ["#" * b["level"] + " " + _md_text(b["text"]), ""]
        elif t == "p":
            out += [_md_text(b["text"]) if not b.get("pre") else "\n".join(_md_text(x) + "  " for x in str(b["text"]).splitlines()), ""]
        elif t == "muted":
            out += [f"*{_md_text(b['text'])}*", ""]
        elif t == "list":
            out += [f"- {_md_text(x)}" for x in b["items"]] + [""]
        elif t == "kv":
            out += [f"- **{_md_text(k)}**: {_md_text(v)}" for k, v in b["rows"]] + [""]
        elif t == "table":
            out += [_md_table(b["columns"], b["rows"]), ""] + ([f"*{_md_text(b['caption'])}*", ""] if b.get("caption") else [])
        elif t == "chart":
            out += [f"![{_md_text(b['title'])}]({b['file']})", ""] + ([f"*{_md_text(b['caption'])}*", ""] if b.get("caption") else [])
        elif t == "finding":
            head = f"**[{VERDICT[b['verdict']]}] {_md_text(b['title'])}**" + (" — 확인 전" if b.get("pending") else "")
            out += [head, ""]
            if b.get("body"):
                out += ["\n".join(_md_text(x) + "  " for x in str(b["body"]).splitlines()), ""]
            if b.get("facts"):
                out += [f"- {_md_text(k)}: {_md_text(v)}" for k, v in b["facts"]] + [""]
            if b.get("table"):
                out += [_md_table(b["table"]["columns"], b["table"]["rows"]), ""]
            if b.get("advice"):
                out += [f"> 권고 — {_md_text(b['advice'])}", ""]
        elif t == "exachk":
            for it in b["items"]:
                out += [f"**{it['no']}. [{_md_text(it['status'])}] {_md_text(it['name'])}**", ""]
                if it.get("message"):
                    out += [_md_text(it["message"]), ""]
                if it.get("action"):
                    out += ["```text", str(it["action"]).replace("```", "``\u200b`"), "```", ""]
    return "\n".join(out).rstrip() + "\n"


# ── HTML ──────────────────────────────────────────────────────────────

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #eef1f5; color: #1d2a3a;
  font: 14px/1.65 -apple-system, BlinkMacSystemFont, 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', sans-serif; word-break: keep-all; }
.doc { max-width: 840px; margin: 24px auto; background: #fff; padding: 44px 52px 60px; box-shadow: 0 1px 3px rgba(10,37,64,.10); }
h1 { font-size: 25px; line-height: 1.35; margin: 0 0 6px; color: #0a2540; }
.sub { color: #6b7c93; font-size: 13px; margin: 0 0 18px; }
.toc { border: 1px solid #dde3ea; border-radius: 6px; padding: 10px 16px; margin: 0 0 8px; font-size: 13px; }
.toc b { color: #0a2540; } .toc ol { margin: 4px 0 0; padding: 0; list-style: none; columns: 2; } .toc a { color: #1d4f91; text-decoration: none; }
h2 { font-size: 19px; margin: 36px 0 12px; padding-bottom: 6px; border-bottom: 2px solid #0a2540; color: #0a2540; }
h3 { font-size: 15.5px; margin: 26px 0 8px; color: #0a2540; }
p { margin: 8px 0; } .pre { white-space: pre-wrap; }
.muted { color: #6b7c93; font-size: 12.5px; }
ul { margin: 6px 0 10px; padding-left: 20px; }
table { border-collapse: collapse; width: 100%; margin: 10px 0 4px; font-size: 12.5px; }
th, td { border: 1px solid #dde3ea; padding: 5px 8px; text-align: left; vertical-align: top; }
th { background: #f1f4f8; font-weight: 600; color: #0a2540; }
td.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
th.nw, td.nw { white-space: nowrap; }
tbody tr:nth-child(even) td { background: #fafbfd; }
table.kv th { width: 24%; background: #f6f8fb; font-weight: 500; }
.cap { color: #6b7c93; font-size: 12px; margin: 0 0 14px; }
figure { margin: 16px 0 18px; }
figure svg { width: 100%; height: auto; display: block; }
figcaption { color: #6b7c93; font-size: 12px; margin-top: 2px; }
.badge { display: inline-block; font-size: 11.5px; font-weight: 600; line-height: 1.5; padding: 0 8px; border-radius: 999px; border: 1px solid; white-space: nowrap; }
.badge.bad, .badge.CRITICAL { color: #a8211f; border-color: #dc3c3d; background: #fdeeee; }
.badge.FAIL { color: #9a3d12; border-color: #f18a59; background: #fdf1ea; }
.badge.warn, .badge.WARNING { color: #6f4a00; border-color: #fbb315; background: #fff6de; }
.badge.ok { color: #08711b; border-color: #0aac23; background: #eaf8ed; }
.badge.na { color: #4b5b70; border-color: #c3ccd8; background: #f3f5f8; }
.finding { border: 1px solid #dde3ea; border-left: 4px solid #c3ccd8; border-radius: 6px; padding: 10px 14px; margin: 10px 0; }
.finding.bad { border-left-color: #dc3c3d; } .finding.warn { border-left-color: #fbb315; } .finding.ok { border-left-color: #0aac23; }
.finding .head { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; }
.finding .ttl { font-weight: 600; color: #0a2540; }
.pending { font-size: 11.5px; color: #6f4a00; border: 1px dashed #fbb315; border-radius: 4px; padding: 0 6px; }
.finding dl { display: grid; grid-template-columns: max-content 1fr; gap: 2px 14px; margin: 8px 0 0; font-size: 12.5px; }
.finding dt { color: #6b7c93; } .finding dd { margin: 0; }
.advice { margin-top: 8px; padding: 6px 10px; background: #f0f6ff; border-left: 3px solid #257de0; border-radius: 4px; font-size: 13px; }
.advice b { color: #1d4f91; margin-right: 6px; }
.xitem { margin: 12px 0; } .xitem pre { background: #f6f8fb; border: 1px solid #dde3ea; border-radius: 4px; padding: 8px 10px; font-size: 11.5px;
  white-space: pre-wrap; word-break: break-all; margin: 6px 0 0; }
@media print {
  @page { size: A4; margin: 16mm 14mm; }
  body { background: #fff; font-size: 10pt; }
  .doc { max-width: none; margin: 0; padding: 0; box-shadow: none; }
  h2.newpage { break-before: page; }
  h2, h3 { break-after: avoid; }
  figure, .finding, table.keep, .xitem { break-inside: avoid; }
  thead { display: table-header-group; }
  .toc a { color: inherit; }
}
"""


def _h_cell(v, tag: str = "td", nw: bool = False) -> str:
    num = tag == "td" and isinstance(v, (int, float)) and not isinstance(v, bool)
    cls = " ".join(x for x in ("num" if num else "", "nw" if nw else "") if x)
    return f'<{tag}{f' class="{cls}"' if cls else ""}>{_e(_num(v))}</{tag}>'


def _h_table(cols: list[str], rows: list[list], cls: str = "") -> str:
    c = cls + (" keep" if len(rows) <= 15 else "")
    nw = [str(x) in NOWRAP_COLS for x in cols]
    return (f'<table class="{c.strip()}"><thead><tr>' + "".join(_h_cell(x, "th", nw[i]) for i, x in enumerate(cols)) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(_h_cell(r[i] if i < len(r) else "", "td", nw[i]) for i in range(len(cols))) + "</tr>" for r in rows)
            + "</tbody></table>")


def _to_html(blocks: list[dict], title: str) -> str:
    out: list[str] = []
    for b in blocks:
        t = b["t"]
        if t == "title":
            out.append(f"<h1>{_e(b['text'])}</h1><p class=\"sub\">{' · '.join(_e(x) for x in b['sub'])}</p>")
        elif t == "toc":
            out.append('<nav class="toc"><b>목차</b><ol>' + "".join(f'<li><a href="#{_e(x["id"])}">{_e(x["text"])}</a></li>' for x in b["items"]) + "</ol></nav>")
        elif t == "h":
            cls = ' class="newpage"' if b.get("newpage") else ""
            out.append(f'<h{b["level"]} id="{_e(b["id"])}"{cls}>{_e(b["text"])}</h{b["level"]}>')
        elif t == "p":
            out.append(f'<p class="pre">{_e(b["text"])}</p>' if b.get("pre") else f"<p>{_e(b['text'])}</p>")
        elif t == "muted":
            out.append(f'<p class="muted">{_e(b["text"])}</p>')
        elif t == "list":
            out.append("<ul>" + "".join(f"<li>{_e(x)}</li>" for x in b["items"]) + "</ul>")
        elif t == "kv":
            out.append('<table class="kv keep"><tbody>' + "".join(f"<tr><th>{_e(k)}</th><td>{_e(v)}</td></tr>" for k, v in b["rows"]) + "</tbody></table>")
        elif t == "table":
            out.append(_h_table(b["columns"], b["rows"]) + (f'<p class="cap">{_e(b["caption"])}</p>' if b.get("caption") else ""))
        elif t == "chart":
            out.append(f"<figure>{b['svg']}" + (f"<figcaption>{_e(b['caption'])}</figcaption>" if b.get("caption") else "") + "</figure>")
        elif t == "finding":
            v = b["verdict"]
            body = [f'<div class="finding {v}"><div class="head"><span class="badge {v}">{VERDICT[v]}</span><span class="ttl">{_e(b["title"])}</span>'
                    + ('<span class="pending">확인 전</span>' if b.get("pending") else "") + "</div>"]
            if b.get("body"):
                body.append(f'<p class="pre">{_e(b["body"])}</p>')
            if b.get("facts"):
                body.append("<dl>" + "".join(f"<dt>{_e(k)}</dt><dd>{_e(x)}</dd>" for k, x in b["facts"]) + "</dl>")
            if b.get("table"):
                body.append(_h_table(b["table"]["columns"], b["table"]["rows"]))
            if b.get("advice"):
                body.append(f'<div class="advice"><b>권고</b>{_e(b["advice"])}</div>')
            out.append("".join(body) + "</div>")
        elif t == "exachk":
            for it in b["items"]:
                out.append(f'<div class="xitem"><div><b>{it["no"]}.</b> <span class="badge {_e(it["status"])}">{_e(it["status"])}</span> <b>{_e(it["name"])}</b></div>'
                           + (f"<p>{_e(it['message'])}</p>" if it.get("message") else "") + (f"<pre>{_e(it['action'])}</pre>" if it.get("action") else "") + "</div>")
    return (f'<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{_e(title)}</title><style>{CSS}</style></head><body><main class=\"doc\">{''.join(out)}</main></body></html>\n")
