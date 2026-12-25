"""Property Graph 예제 세트(`app/pgx.py`) — DB · 서버 없이.

대표 질의의 답을 시드에서 **파이썬으로 다시 계산**해(아래 `REFERENCE`) 레지스트리의 기대 건수와 대조한다. 같은 답이 DB 에서
SQL/PGQ · JOIN 두 문장으로도 나오는지는 `tests/test_api_smoke.py::TestPgx` 가 본다(그 테스트가 이 파일의 `REFERENCE` 를 쓴다).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
from itertools import combinations

import pytest

from app import pgx, pgxask

FIVE_M = 5_000_000


# ── 시드를 읽기 쉬운 모양으로 ────────────────────────────────────────────────
def _sns():
    people = {r[0]: r for r in pgx.sns_people()}                 # id → (id, 이름, 아이디, 도시, 가입일)
    follows = {(r[1], r[2]) for r in pgx.sns_follows()}
    out: dict[int, list[int]] = {}
    for s, d in sorted(follows):
        out.setdefault(s, []).append(d)
    return people, follows, out


def _bank():
    holder = {r[0]: r for r in pgx.bank_accounts()}              # id → (id, 예금주, 유형, 지역, 개설일)
    transfers = pgx.bank_transfers()                             # (번호, 보낸, 받는, 금액, 시각, 채널)
    return holder, transfers


def _walks(edges: list[tuple], start: int, lo: int, hi: int):
    """start 에서 나가는 길이 lo~hi 의 모든 길(간선을 되풀이해도 된다 — SQL/PGQ 의 길이 한정 경로와 같다)."""
    out: dict[int, list[tuple]] = {}
    for e in edges:
        out.setdefault(e[1], []).append(e)
    found, stack = [], [(start, [])]
    while stack:
        at, path = stack.pop()
        if lo <= len(path) <= hi:
            found.append(path)
        if len(path) < hi:
            for e in out.get(at, []):
                stack.append((e[2], [*path, e]))
    return found


# ── 질의마다의 답 (열 이름은 SQL/PGQ 문장의 것) ─────────────────────────────────
def ref_mutual():
    people, follows, _ = _sns()
    rows = [(people[a][1], people[a][3], people[b][1], people[b][3]) for a, b in follows if a < b and (b, a) in follows]
    return ["PERSON_A", "CITY_A", "PERSON_B", "CITY_B"], sorted(rows, key=lambda r: (r[0], r[2]))


def ref_recommend():
    people, follows, out = _sns()
    me = next(i for i, p in people.items() if p[1] == pgx.SNS_ME)
    via: dict[int, list[str]] = {}
    for m in out[me]:
        for c in out.get(m, []):
            if c != me and (me, c) not in follows:
                via.setdefault(c, []).append(people[m][1])
    rows = [(people[c][1], people[c][3], len(v), ", ".join(sorted(v))) for c, v in via.items()]
    return ["RECOMMENDED", "CITY", "MUTUALS", "VIA"], sorted(rows, key=lambda r: (-r[2], r[0]))


def ref_influence():
    people, follows, _ = _sns()
    n: dict[int, int] = {}
    for _, d in follows:
        n[d] = n.get(d, 0) + 1
    rows = sorted(((people[p][1], people[p][3], c) for p, c in n.items()), key=lambda r: (-r[2], r[0]))
    return ["NAME", "CITY", "FOLLOWERS"], rows[:5]


def ref_hops():
    people, follows, _ = _sns()
    me = next(i for i, p in people.items() if p[1] == pgx.SNS_ME)
    best: dict[int, int] = {}
    for path in _walks([(0, s, d) for s, d in follows], me, 1, 3):
        end = path[-1][2]
        best[end] = min(best.get(end, 9), len(path))
    rows = [(people[p][1], people[p][3], h) for p, h in best.items() if people[p][3] != people[me][3]]
    return ["NAME", "CITY", "HOPS"], sorted(rows, key=lambda r: (r[2], r[0]))


def ref_colike():
    people, _, _ = _sns()
    title = {p[0]: p[3] for p in pgx.sns_posts()}
    liked: dict[int, set[int]] = {}
    for _, person, post, _ in pgx.sns_likes():
        liked.setdefault(person, set()).add(post)
    rows = []
    for a, b in combinations(sorted(liked), 2):
        both = liked[a] & liked[b]
        if len(both) >= 2:
            rows.append((people[a][1], people[b][1], len(both), " / ".join(sorted(title[p] for p in both))))
    return ["PERSON_A", "PERSON_B", "POSTS", "TITLES"], sorted(rows, key=lambda r: (-r[2], r[0], r[1]))


def _time(t: dt.datetime) -> str:
    return pgx._cell(t)


def ref_cycle(window: dt.timedelta | None = dt.timedelta(days=2)):
    holder, transfers = _bank()
    big = [t for t in transfers if t[3] >= FIVE_M]
    rows = []
    for a in holder:
        for path in _walks(big, a, 3, 5):
            if path[-1][2] != a:
                continue
            times = [e[4] for e in path]
            if window is not None and not max(times) - min(times) < window:
                continue
            rows.append((holder[a][1], len(path), " → ".join(holder[e[2]][1] for e in path), sum(e[3] for e in path),
                         _time(min(times)), _time(max(times)), " → ".join(str(e[0]) for e in path)))
    return ["START_HOLDER", "HOPS", "ROUTE", "TOTAL_AMOUNT", "FIRST_AT", "LAST_AT", "PATH"], sorted(rows, key=lambda r: (r[1], r[6]))


def ref_trace():
    holder, transfers = _bank()
    start = next(i for i, h in holder.items() if h[1] == pgx.BANK_SUSPECT)
    rows = []
    for path in _walks([t for t in transfers if t[3] >= FIVE_M], start, 1, 4):
        end = holder[path[-1][2]]
        rows.append((len(path), end[1], end[2], end[3], " → ".join(holder[e[2]][1] for e in path),
                     " → ".join(str(e[0]) for e in path), min(e[3] for e in path)))
    return ["HOPS", "REACHED", "ACCT_TYPE", "REGION", "ROUTE", "PATH", "MIN_AMOUNT"], sorted(rows, key=lambda r: (r[0], r[5]))


def ref_passthrough():
    holder, transfers = _bank()
    rows = []
    for e1 in transfers:
        for e2 in transfers:
            if (e2[1] == e1[2] and e1[3] >= 3_000_000 and e1[3] * 0.95 <= e2[3] <= e1[3]
                    and e1[4] < e2[4] <= e1[4] + dt.timedelta(hours=1) and e1[1] != e2[2]):
                rows.append((holder[e1[2]][1], holder[e1[1]][1], e1[0], e1[3], _time(e1[4]), holder[e2[2]][1], e2[0], e2[3], _time(e2[4]), e1[4]))
    rows.sort(key=lambda r: (r[9], r[2]))
    return ["VIA", "SENDER", "IN_ID", "RECEIVED", "IN_AT", "RECEIVER", "OUT_ID", "SENT", "OUT_AT"], [r[:9] for r in rows]


def ref_funnel():
    holder, transfers = _bank()
    rows = []
    for e2 in transfers:
        if e2[3] < 10_000_000:
            continue
        ins = [e1 for e1 in transfers if e1[2] == e2[1] and e1[3] >= 1_000_000 and e2[4] - dt.timedelta(days=1) <= e1[4] < e2[4]]
        senders = sorted(holder[e[1]][1] for e in ins)
        if len(set(senders)) >= 5:
            rows.append((holder[e2[1]][1], len(set(senders)), sum(e[3] for e in ins), holder[e2[2]][1], e2[3], ", ".join(senders)))
    return ["FUNNEL", "SENDERS", "IN_TOTAL", "RECEIVER", "OUT_AMOUNT", "SENDER_LIST"], sorted(rows, key=lambda r: (-r[1], r[0]))


def _crs():
    title = {c[0]: c[1] for c in pgx.crs_courses()}
    needs = [(0, c, n) for _, c, n in pgx.crs_prereqs()]
    student = {s[0]: s[1] for s in pgx.crs_students()}
    enroll = {(e[1], e[2]): e for e in pgx.crs_enrolls()}        # (학생, 과목) → (번호, 학생, 과목, 학기, 성적)
    return title, needs, student, enroll


def _course(name: str) -> int:
    return next(c[0] for c in pgx.crs_courses() if c[1] == name)


def ref_prereq_1():
    title, needs, _, _ = _crs()
    c = _course("자료구조")
    return ["COURSE", "NEEDS"], sorted((title[c], title[n]) for _, x, n in needs if x == c)


def ref_prereq_2():
    title, needs, _, _ = _crs()
    c = _course("알고리즘")
    rows = [(title[c], title[p[0][2]], title[p[1][2]]) for p in _walks(needs, c, 2, 2)]
    return ["COURSE", "VIA", "NEEDS"], sorted(rows, key=lambda r: (r[1], r[2]))


def _all_prereqs() -> dict[int, int]:
    _, needs, _, _ = _crs()
    best: dict[int, int] = {}
    for path in _walks(needs, _course(pgx.CRS_TARGET), 1, 3):
        best[path[-1][2]] = min(best.get(path[-1][2], 9), len(path))
    return best


def ref_prereq_all():
    title = _crs()[0]
    return ["TITLE", "STEPS"], sorted(((title[c], s) for c, s in _all_prereqs().items()), key=lambda r: (r[1], r[0]))


def ref_skipped():
    title, needs, student, enroll = _crs()
    rows = [(student[s], title[c], title[n]) for (s, c) in enroll for _, x, n in needs if x == c and (s, n) not in enroll]
    return ["STUDENT", "COURSE", "MISSING"], sorted(rows)


def ref_one_statement():
    """벡터 쪽(NEAREST_CHUNK)과 JSON 글은 DB 가 만든다 — 여기서는 그래프 · JOIN 쪽 열만."""
    title, needs, student, enroll = _crs()
    sid = next(i for i, n in student.items() if n == pgx.CRS_STUDENT)
    walks = _walks(needs, _course(pgx.CRS_TARGET), 1, 3)
    rows = []
    for path in walks:
        n = path[-1][2]
        e = enroll.get((sid, n))
        rows.append((title[n], len(path), pgx.CRS_STUDENT, e[3] if e else None, e[4] if e else None))
    return ["NEEDS", "STEPS", "STUDENT", "TERM", "SCORE"], sorted(rows, key=lambda r: (r[1], r[0]))


def _graph_tables(sql: str) -> list[str]:
    """문장 안의 GRAPH_TABLE( … ) 마다 괄호 안의 글."""
    out = []
    for m in re.finditer(r"GRAPH_TABLE \(", sql):
        depth, i = 1, m.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(sql[i], 0)
            i += 1
        out.append(sql[m.end():i - 1])
    return out


REFERENCE = {
    ("social", "mutual"): ref_mutual, ("social", "recommend"): ref_recommend, ("social", "influence"): ref_influence,
    ("social", "hops"): ref_hops, ("social", "colike"): ref_colike,
    ("bank", "cycle"): ref_cycle, ("bank", "trace"): ref_trace, ("bank", "passthrough"): ref_passthrough, ("bank", "funnel"): ref_funnel,
    ("course", "prereq_1"): ref_prereq_1, ("course", "prereq_2"): ref_prereq_2, ("course", "prereq_all"): ref_prereq_all,
    ("course", "skipped"): ref_skipped, ("course", "one_statement"): ref_one_statement,
}
ALL = [(gs.id, q.key) for gs in pgx.SETS.values() for q in gs.queries]


def reference(set_id: str, key: str) -> list[dict]:
    """질의 하나의 답을 줄[{열: 값}] 로 — DB 가 돌려주는 모양."""
    cols, rows = REFERENCE[(set_id, key)]()
    return [dict(zip(cols, r, strict=True)) for r in rows]


# ── 시드 ───────────────────────────────────────────────────────────────────
SEEDS = {"social": (pgx.sns_people, pgx.sns_follows, pgx.sns_posts, pgx.sns_likes), "bank": (pgx.bank_accounts, pgx.bank_transfers),
         "course": (pgx.crs_students, pgx.crs_courses, pgx.crs_prereqs, pgx.crs_enrolls)}
# 시드를 고치면 떨어진다 — 고쳤으면 DB 의 세트를 다시 만들고(`POST /api/pgx/setup`) TestPgx 를 돌린 뒤 이 값을 바꾼다
FINGERPRINT = {"social": "d9a2797ed935f433", "bank": "65803ea8b70755ea", "course": "ac0d002b700aa87c"}


def _digest(set_id: str) -> str:
    return hashlib.sha1(repr([fn() for fn in SEEDS[set_id]]).encode("utf-8")).hexdigest()[:16]


class TestSeed:
    def test_같은_코드면_같은_행이다(self):
        before = {k: _digest(k) for k in SEEDS}
        for fns in SEEDS.values():
            for fn in fns:
                if hasattr(fn, "cache_clear"):
                    fn.cache_clear()
        assert {k: _digest(k) for k in SEEDS} == before

    @pytest.mark.parametrize("set_id", list(SEEDS))
    def test_시드의_지문(self, set_id):
        assert _digest(set_id) == FINGERPRINT[set_id], "시드가 바뀌었다 — DB 의 세트를 다시 만들고 기대 건수를 확인한 뒤 지문을 고친다"

    def test_크기는_그림_한_장에_든다(self):
        assert pgx.seed_counts(pgx.SOCIAL)["by_label"] == {"person": 30, "post": 20, "follows": 99, "wrote": 20, "likes": 54}
        assert pgx.seed_counts(pgx.BANK)["by_label"] == {"account": 40, "transfer": 150}
        assert pgx.seed_counts(pgx.COURSE)["by_label"] == {"student": 5, "course": 8, "enrolled": 12, "requires": 8}

    @pytest.mark.parametrize("gs", list(pgx.SETS.values()), ids=lambda g: g.id)
    def test_키는_겹치지_않고_간선의_양_끝이_있다(self, gs):
        g = pgx.seed_graph(gs)
        ids = [n["id"] for n in g["nodes"]]
        assert len(ids) == len(set(ids)) and len({e["id"] for e in g["edges"]}) == len(g["edges"])
        assert all(e["s"] in ids and e["t"] in ids for e in g["edges"])
        names = [(n["kind"], n["label"]) for n in g["nodes"]]
        assert len(names) == len(set(names)), "강조는 노드를 이름으로 찾는다 — 종류 안에서 이름이 겹치면 안 된다"
        for t in gs.tables:
            assert all(len(r) == len(t.columns) for r in t.rows()), t.name

    def test_이름에_구분자가_없다(self):
        """LISTAGG 로 이은 이름을 강조가 다시 가른다 — 이름 안에 구분자가 있으면 틀린다."""
        for gs in pgx.SETS.values():
            for n in pgx.seed_graph(gs)["nodes"]:
                assert not re.search(r", | / | → ", n["label"]), n["label"]

    def test_계좌번호_모양의_값이_없다(self):
        text = repr(pgx.bank_accounts())
        assert not re.search(r"\d{3,6}-\d{2,6}-\d{3,8}", text)
        assert all(r[1].endswith("(가상)") for r in pgx.bank_accounts() if r[2] == "법인")


# ── 심어 둔 패턴 ────────────────────────────────────────────────────────────
class TestPlanted:
    def test_서로_팔로우는_심어_둔_여섯_쌍뿐이다(self):
        _, follows, _ = _sns()
        mutual = {(a, b) for a, b in follows if a < b and (b, a) in follows}
        assert mutual == set(pgx._SNS_MUTUAL)

    def test_팔로워가_뚜렷이_많은_사람은_셋이다(self):
        cols, rows = ref_influence()
        assert [r[0] for r in rows[:3]] == ["문태오", "도현서", "연가을"] and [r[2] for r in rows[:3]] == [10, 9, 7]
        assert rows[3][2] < rows[2][2], "넷째부터는 뚜렷이 적다"

    def test_다른_도시로는_다리_역할_한_사람을_거쳐서만_닿는다(self):
        cols, rows = ref_hops()
        assert rows[0] == ("소은결", "세종", 2) and {r[2] for r in rows[1:]} == {3}
        people, follows, _ = _sns()
        city = {i: p[3] for i, p in people.items()}
        leaving = {(s, d) for s, d in follows if city[s] == "서울" and city[d] != "서울"}
        assert leaving == {(5, 30)}, "서울 무리에서 밖으로 나가는 팔로우는 다리 역할에게 가는 하나뿐이다"

    def test_친구_추천의_순서(self):
        cols, rows = ref_recommend()
        assert [(r[0], r[2]) for r in rows] == [("임건우", 4), ("남도윤", 2), ("소은결", 1), ("표나은", 1)]

    def test_순환_거래는_고리_셋이고_느린_고리는_시간_조건으로_빠진다(self):
        cols, rows = ref_cycle()
        rings = {frozenset(r[6].split(" → ")) for r in rows}
        assert rows[0][:3] == ("사도하", 3, "누리물산(가상) → 기태린 → 사도하"), "거친 계좌를 차례로 — 출발 계좌에서 끝난다"
        assert len(rings) == 3 and sorted(len(r) for r in rings) == [3, 4, 5]
        assert len(rows) == 3 + 4 + 5, "고리 위의 계좌마다 한 줄"
        holder, transfers = _bank()
        by_id = {str(t[0]): t for t in transfers}
        on_ring = {frozenset(by_id[x][1] for x in ring) for ring in rings}
        assert on_ring == {frozenset(r) for r in pgx.BANK_RINGS}
        _, loose = ref_cycle(window=None)
        assert len(loose) == len(rows) + 3, "시간 조건이 없으면 3주에 걸친 법인 셋의 고리(3줄)가 더 나온다"

    def test_자금_추적은_두_갈래의_사슬이다(self):
        cols, rows = ref_trace()
        assert [r[0] for r in rows] == [1, 1, 2, 2, 3, 3, 4]
        assert rows[-1][1] == "하람물류(가상)" and {r[1] for r in rows if r[0] == 3} == {"엄다울", "바른식품(가상)"}
        assert rows[-1][4] == "피하은 → 민소율 → 엄다울 → 하람물류(가상)"

    def test_경유_계좌와_깔때기(self):
        _, via = ref_passthrough()
        assert sorted(r[0] for r in via) == sorted(["피하은", "민소율", "엄다울", "주현오", "마루유통(가상)"])
        _, funnels = ref_funnel()
        assert [(r[0], r[1], r[2], r[3]) for r in funnels] == [("현라온", 7, 15_000_000, "푸른농산(가상)"), ("선우빈", 5, 15_000_000, "한결기획(가상)")]

    def test_수강의_답(self):
        assert ref_prereq_1()[1] == [("자료구조", "이산수학"), ("자료구조", "프로그래밍 기초")]
        assert ref_prereq_all()[1] == [("알고리즘", 1), ("확률과 통계", 1), ("자료구조", 2), ("이산수학", 3), ("프로그래밍 기초", 3)]
        assert ref_skipped()[1] == [("정유나", "데이터베이스", "자료구조"), ("최지호", "자료구조", "이산수학")]
        rows = ref_one_statement()[1]
        assert [r[0] for r in rows if r[3] is None] == ["확률과 통계"], "이도윤 학생에게 남은 과목"
        assert len({r[0] for r in rows}) == len(rows), "길이 하나씩이라 과목이 겹치지 않는다"


# ── 레지스트리 ──────────────────────────────────────────────────────────────
class TestRegistry:
    def test_세트는_셋이고_공통용만_감춘다(self):
        assert list(pgx.SETS) == ["social", "bank", "course"]
        assert [gs.hidden for gs in pgx.SETS.values()] == [False, False, True]
        assert all(4 <= len(gs.queries) <= 5 for gs in pgx.SETS.values())

    @pytest.mark.parametrize("set_id,key", ALL)
    def test_기대_건수는_시드에서_계산한_답과_같다(self, set_id, key):
        q = next(q for q in pgx.SETS[set_id].queries if q.key == key)
        assert len(reference(set_id, key)) == q.expect > 0

    @pytest.mark.parametrize("set_id,key", ALL)
    def test_질의의_모양(self, set_id, key):
        gs = pgx.SETS[set_id]
        q = next(q for q in gs.queries if q.key == key)
        assert "GRAPH_TABLE ({T}graph" in q.pgq and "GRAPH_TABLE" not in q.sql, "JOIN 문장에는 그래프가 없다"
        assert re.search(r"\bMATCH\b", q.pgq) and re.search(r"\bJOIN\b", q.sql)
        assert "ORDER BY" in q.pgq and "ORDER BY" in q.sql, "양쪽 정렬이 같아야 비교다"
        assert q.pgq.split("ORDER BY")[-1].strip() == q.sql.split("ORDER BY")[-1].strip()
        for text in (pgx.fill(q.pgq, gs), pgx.fill(q.sql, gs), pgx.fill(q.pgq, gs, test=True)):
            assert "{T}" not in text and "{MODEL}" not in text and ";" not in text
        assert f"pgr_{gs.code.lower()}_graph" in pgx.fill(q.pgq, gs) and f"pytest_pgr_{gs.code.lower()}_graph" in pgx.fill(q.pgq, gs, test=True)
        assert q.title and q.question and q.what and not q.question.endswith(".")
        # 집계는 GRAPH_TABLE 바깥(ORA-49011) — 안에서는 길이 한정 경로 위의 변수(간선 e · 거친 정점 m)에만 쓴다
        for inside in _graph_tables(q.pgq):
            used = re.findall(r"\b(?:COUNT|SUM|MIN|MAX|AVG|LISTAGG)\((\S+)", inside)
            assert all(arg.startswith(("e.", "m.")) for arg in used), used
            if used:
                assert re.search(r"\{\d?,?\d\}", inside), "집계를 쓰면 길이 한정 경로가 있다"

    @pytest.mark.parametrize("set_id,key", ALL)
    def test_결과_열마다_보일_이름이_있다(self, set_id, key):
        gs = pgx.SETS[set_id]
        cols = set(REFERENCE[(set_id, key)]()[0]) | set(next(q for q in gs.queries if q.key == key).mark.get("cols", {}))
        assert cols <= set(gs.columns), cols - set(gs.columns)

    def test_질의_목록의_응답(self):
        d = pgx.queries("bank")
        assert [q["index"] for q in d["queries"]] == [0, 1, 2, 3] and [q["key"] for q in d["queries"]] == ["cycle", "trace", "passthrough", "funnel"]
        assert all(set(q) >= {"index", "key", "title", "question", "what", "pgq", "sql", "expect", "hops"} for q in d["queries"])
        assert any(q["key"] == "one_statement" for q in pgx.queries("course")["queries"]), "공통 페이지가 key 로 찾는다"
        with pytest.raises(pgx.PgxError):
            pgx.queries("nope")

    def test_한_문장_예에_넷이_다_있다(self):
        q = next(q for q in pgx.COURSE.queries if q.key == "one_statement")
        text = pgx.fill(q.pgq, pgx.COURSE)
        for word in ("GRAPH_TABLE", "LEFT JOIN pgr_crs_enroll", "JSON_OBJECT", "VECTOR_DISTANCE", "FROM doc_chunks"):
            assert word in text, word
        assert re.search(r"\(SELECT VECTOR_EMBEDDING\(\w+ USING g\.needs AS data\) FROM dual\)", text), "임베딩은 스칼라 서브쿼리로 감싼다"

    def test_이름은_접두어로만_만든다(self):
        assert pgx.table_name(pgx.SOCIAL, "person") == "PGR_SNS_PERSON" and pgx.graph_name(pgx.BANK) == "PGR_BANK_GRAPH"
        assert pgx.table_name(pgx.COURSE, "prereq", test=True) == "PYTEST_PGR_CRS_PREREQ"
        for bad in ("ENV_GRAPH", "DOC_CHUNKS", "PGR_SNS_PERSON; DROP TABLE X", "SALES", "PYTEST_RDF", "PGR_"):
            with pytest.raises((pgx.PgxError, ValueError)):
                pgx._guard(bad)
        for gs in pgx.SETS.values():
            for s in pgx.statements(gs) + pgx.statements(gs, test=True):
                assert "{T}" not in s["sql"]
            made = re.findall(r"(?:CREATE TABLE|CREATE PROPERTY GRAPH|INSERT INTO) (\w+)", " ".join(s["sql"] for s in pgx.statements(gs, test=True)))
            assert made and all(m.startswith(f"pytest_pgr_{gs.code.lower()}_") for m in made), made

    def test_생성_문장의_순서는_테이블_데이터_그래프다(self):
        keys = [s["key"] for s in pgx.statements(pgx.SOCIAL)]
        assert keys == ["table:person", "table:follow", "table:post", "table:like", "data:person", "data:follow", "data:post", "data:like", "graph"]
        ddl = pgx.statements(pgx.SOCIAL)[-1]["sql"]
        assert "pgr_sns_post AS post" in ddl and "pgr_sns_post AS wrote" in ddl, "게시글 테이블은 정점이자 간선(작성)이다"

    def test_그래프의_라벨과_변수에_예약어가_없다(self):
        reserved = {"LEVEL", "RESOURCE", "USER", "DATE", "NUMBER", "COMMENT", "SIZE", "MODE", "TABLE", "ORDER", "GROUP", "START", "END"}
        for gs in pgx.SETS.values():
            assert not {v.kind.upper() for v in gs.vertices} & reserved and not {e.kind.upper() for e in gs.edges} & reserved
            for q in gs.queries:
                names = {m.upper() for m in re.findall(r"[(\[](\w+) IS ", q.pgq)}
                assert not names & reserved, (q.key, names)

    def test_펼치기_문장은_그_종류의_간선마다_한_갈래다(self):
        sql = pgx.expand_sql(pgx.SOCIAL, "person")
        assert sql.count("GRAPH_TABLE (pgr_sns_graph") == 4 and sql.count(":key") == 4 and sql.count("UNION ALL") == 3
        assert pgx.expand_sql(pgx.SOCIAL, "post").count("GRAPH_TABLE") == 2
        assert pgx.expand_sql(pgx.BANK, "account", test=True).count("pytest_pgr_bank_graph") == 2
        with pytest.raises(pgx.PgxError):
            pgx.expand_sql(pgx.BANK, "person")


# ── 강조 ───────────────────────────────────────────────────────────────────
class TestHighlight:
    def _mark(self, set_id: str, key: str) -> dict:
        gs = pgx.SETS[set_id]
        q = next(q for q in gs.queries if q.key == key)
        return pgx.highlight(gs, q, reference(set_id, key), pgx.seed_graph(gs))

    @pytest.mark.parametrize("set_id,key", ALL)
    def test_강조는_그래프에_있는_것만_낸다(self, set_id, key):
        g = pgx.seed_graph(pgx.SETS[set_id])
        h = self._mark(set_id, key)
        assert h["nodes"] and set(h["nodes"]) <= {n["id"] for n in g["nodes"]} and set(h["edges"]) <= {e["id"] for e in g["edges"]}
        assert h["edges"], "간선도 하나는 강조한다"
        assert len(h["nodes"]) == len(set(h["nodes"])) and len(h["edges"]) == len(set(h["edges"]))

    def test_순환_거래는_고리의_간선_열둘과_계좌_열둘이다(self):
        h = self._mark("bank", "cycle")
        assert len(h["edges"]) == 12 and len(h["nodes"]) == 12
        assert {int(n.split(":")[1]) for n in h["nodes"]} == {a for ring in pgx.BANK_RINGS for a in ring}

    def test_자금_추적은_사슬의_간선_일곱이다(self):
        h = self._mark("bank", "trace")
        assert len(h["edges"]) == 7 and {int(n.split(":")[1]) for n in h["nodes"]} == {11, 14, 25, 33, 38, 6, 20, 28}

    def test_깔때기는_보낸_계좌에서_모이는_간선과_나가는_간선이다(self):
        g = pgx.seed_graph(pgx.BANK)
        h = self._mark("bank", "funnel")
        ends = {(e["s"], e["t"]) for e in g["edges"] if e["id"] in h["edges"]}
        assert ("account:17", "account:40") in ends and ("account:29", "account:39") in ends
        assert {t for _, t in ends} == {"account:17", "account:29", "account:40", "account:39"}

    def test_서로_팔로우는_두_방향_간선이다(self):
        h = self._mark("social", "mutual")
        assert len(h["nodes"]) == 12 and len(h["edges"]) == 12

    def test_몇_다리는_가장_짧은_길을_따라간다(self):
        h = self._mark("social", "hops")
        g = pgx.seed_graph(pgx.SOCIAL)
        ends = {(e["s"], e["t"]) for e in g["edges"] if e["id"] in h["edges"]}
        assert ends == {("person:1", "person:5"), ("person:5", "person:30"), ("person:30", "person:14"), ("person:30", "person:17"),
                        ("person:30", "person:22"), ("person:30", "person:25")}
        assert "person:1" in h["nodes"] and "person:5" in h["nodes"]

    def test_영향력은_들어오는_팔로우만_강조한다(self):
        h = self._mark("social", "influence")
        assert len(h["nodes"]) == 5
        g = pgx.seed_graph(pgx.SOCIAL)
        assert all(e["t"] in h["nodes"] for e in g["edges"] if e["id"] in h["edges"])

    def test_가장_짧은_길은_단계_한도를_지킨다(self):
        edges = [{"id": f"e{i}", "s": s, "t": t} for i, (s, t) in enumerate([("a", "b"), ("b", "c"), ("c", "d"), ("a", "c")])]
        assert pgx.shortest_edges(edges, "a", ["c"], 3) == ["e3"]
        assert set(pgx.shortest_edges(edges, "a", ["d"], 3)) == {"e3", "e2"}
        assert pgx.shortest_edges(edges, "a", ["d"], 1) == []

    def test_모르는_값은_지나친다(self):
        q = pgx.SOCIAL.queries[0]
        h = pgx.highlight(pgx.SOCIAL, q, [{"PERSON_A": "없는 사람", "PERSON_B": None}], pgx.seed_graph(pgx.SOCIAL))
        assert h == {"nodes": [], "edges": []}


def test_값의_글_모양():
    assert pgx._cell(dt.datetime(2026, 11, 10, 9, 10)) == "2026-11-10 09:10"
    assert pgx._cell(dt.datetime(2026, 11, 10)) == "2026-11-10" and pgx._cell(dt.date(2026, 11, 10)) == "2026-11-10"
    assert pgx._cell(3.0) == 3 and pgx._cell("x") == "x" and pgx._cell(None) is None
    assert pgx.node_id("person", 3) == "person:3"


# ── 질문(자연어 → SQL/PGQ) — app/pgxask.py ───────────────────────────────────
def _ddl_properties(gs) -> dict[str, list[str]]:
    """그래프 정의의 LABEL 마다 PROPERTIES 목록(대문자)."""
    return {m.group(1).upper(): [c.strip().upper() for c in m.group(2).split(",")]
            for m in re.finditer(r"LABEL (\w+) PROPERTIES \(([^)]*)\)", gs.graph_ddl)}


ASK_SETS = [gs for gs in pgx.SETS.values() if gs.ask is not None]


class TestAsk:
    """안내문은 세트의 정의에서 조립하고, 거름은 그 세트의 테이블 · 그래프만 통과시킨다. DB · LLM 없이."""

    def test_질문이_있는_세트와_보기(self):
        assert [gs.id for gs in ASK_SETS] == ["social", "bank"]
        assert {gs.id: gs.view for gs in pgx.SETS.values()} == {"social": "3d", "bank": "2d", "course": "2d"}
        with pytest.raises(pgx.PgxError):
            pgxask.ask_set("course")
        with pytest.raises(pgx.PgxError):
            pgxask.hint(pgx.COURSE)

    def test_프로필_이름(self):
        assert pgxask.profile_name(pgx.SOCIAL) == "PGR_SNS_PGQ" and pgxask.profile_name(pgx.BANK, True) == "PYTEST_PGR_BANK_PGQ"
        assert pgxask.allowed(pgx.BANK) == (("PGR_BANK_ACCOUNT", "PGR_BANK_TRANSFER"), ("PGR_BANK_GRAPH",))
        assert pgxask.allowed(pgx.SOCIAL, True)[1] == ("PYTEST_PGR_SNS_GRAPH",)

    @pytest.mark.parametrize("gs", ASK_SETS, ids=lambda g: g.id)
    def test_안내문은_그래프_정의의_라벨과_속성을_빠짐없이_적는다(self, gs):
        text = pgxask.hint(gs)
        assert text.startswith("\n\n[그래프 안내") and pgx.graph_name(gs) in text
        props = _ddl_properties(gs)
        assert set(props) == {v.kind.upper() for v in gs.vertices} | {e.kind.upper() for e in gs.edges}
        for line in text.splitlines():
            m = re.match(r"- (정점|간선) (\w+)\(", line)
            if not m:
                continue
            cols = re.findall(r"([A-Z_]+)(?:\(|,|$)", line.split(": ", 1)[1].split("속성 ")[-1])
            assert [c for c in cols if c in props[m.group(2)]] == props[m.group(2)], line
            props.pop(m.group(2))
        assert not props, f"안내문에 없는 라벨: {list(props)}"
        for e in gs.edges:
            assert e.way and f"{e.src[0].upper()} → {e.dst[0].upper()} — {e.way}" in text
        for v in gs.vertices:
            assert f"{v.kind.upper()} → {v.name.upper()}" in text

    def test_안내문은_값이_적은_열의_값과_형을_시드에서_읽는다(self):
        sns, bank = pgxask.hint(pgx.SOCIAL), pgxask.hint(pgx.BANK)
        assert "CITY(도시, 값 '대전' · '부산' · '서울' · '세종')" in sns and "JOINED_ON(가입일, DATE)" in sns and "NAME(이름)" in sns
        assert "ACCT_TYPE(유형, 값 '개인' · '법인')" in bank and "SENT_AT(시각, TIMESTAMP)" in bank and "AMOUNT(금액)" in bank
        assert "ACCT_ID(키)" in bank and "HOLDER(예금주)," in bank, "이름처럼 값이 많은 열은 늘어놓지 않는다"

    @pytest.mark.parametrize("gs", ASK_SETS, ids=lambda g: g.id)
    def test_안내문은_이_DB_가_되는_꼴만_가르친다(self, gs):
        """`+` · `*` · SHORTEST 는 쓰지 말라고 적고, 예로 든 패턴에는 쓰지 않는다. 테스트 세트는 제 그래프의 이름을 적는다."""
        text = pgxask.hint(gs)
        assert "+ · * · SHORTEST · ANY · ALL 은 쓰지 않는다" in text and "{1,3}" in text
        assert "GRAPH_TABLE 밖에서" in text and "예약어" in text and "VERTEX_ID · EDGE_ID 는 쓰지 않는다" in text
        for line in text.splitlines():
            if "MATCH (" in line:
                assert not re.search(r"\]->\s*[+*]|\bSHORTEST\b.*MATCH|MATCH\s+(ANY|ALL)\b", line), line
        assert "{G}" not in text and "{T}" not in text
        test = pgxask.hint(gs, True)
        assert pgx.graph_name(gs, True) in test and f" {pgx.graph_name(gs)} " not in test and f"({pgx.graph_name(gs)} " not in test
        assert pgxask.prompt(gs, "질문", True) == "질문" + text and pgxask.prompt(gs, "질문", False) == "질문"
        assert len(pgxask.prompt(gs, "가" * 400).encode()) < 32000

    @pytest.mark.parametrize("gs", ASK_SETS, ids=lambda g: g.id)
    def test_안내문에_적은_온전한_문장은_거름을_통과한다(self, gs):
        """안내문이 가르친 꼴을 앱이 거부하면 안 된다 — `SELECT … FROM GRAPH_TABLE (…)` 로 온전히 적은 예만 본다(패턴만 적은 줄은 문장이 아니다)."""
        found = re.findall(r"(SELECT (?:DISTINCT )?name[^\n]*)", pgxask.hint(gs))
        assert found, "문장의 꼴을 보이는 예가 하나는 있다"
        for sql in found:
            assert pgxask.check_sql(sql, gs, "OWNER1") is None, (sql, pgxask.check_sql(sql, gs, "OWNER1"))

    @pytest.mark.parametrize("gs", ASK_SETS, ids=lambda g: g.id)
    def test_대표_질의는_거름을_통과한다(self, gs):
        for q in gs.queries:
            for test in (False, True):
                sql = pgx.fill(q.pgq, gs, test)
                assert pgxask.check_sql(sql, gs, "OWNER1", test) is None, (q.key, pgxask.check_sql(sql, gs, "OWNER1", test))
                assert pgxask.check_sql(pgx.fill(q.sql, gs, test), gs, "OWNER1", test) is None, q.key

    def test_Select_AI_가_만드는_꼴도_통과한다(self):
        """스키마를 붙이고 이름을 따옴표로 감싼 그래프, 따옴표 속성, 긴 변수 이름 — 재면서 본 꼴."""
        ok = [
            'SELECT DISTINCT name FROM GRAPH_TABLE("OWNER1"."PGR_SNS_GRAPH" MATCH (a IS "PERSON") -[f IS "FOLLOWS"]-> (b IS "PERSON") '
            "WHERE UPPER(a.\"NAME\") = UPPER('한이솔') COLUMNS (b.\"NAME\" AS name))",
            "SELECT city, COUNT(*) AS n FROM (SELECT city FROM GRAPH_TABLE(pgr_sns_graph MATCH (p IS person) COLUMNS (p.city AS city))) GROUP BY city",
            "WITH f AS (SELECT name FROM GRAPH_TABLE(pgr_sns_graph MATCH (a IS person) -[e IS follows]->{1,3} (b IS person) "
            "COLUMNS (b.name AS name, COUNT(e.follow_id) AS hops))) SELECT name FROM f ORDER BY name FETCH FIRST 3 ROWS ONLY",
            "SELECT p.name FROM pgr_sns_person p JOIN pgr_sns_follow f ON f.dst_id = p.person_id",
        ]
        for sql in ok:
            assert pgxask.check_sql(sql, pgx.SOCIAL, "OWNER1") is None, (sql, pgxask.check_sql(sql, pgx.SOCIAL, "OWNER1"))

    @pytest.mark.parametrize("sql", [
        "SELECT * FROM app_ai_log",                                                          # 다른 테이블
        "SELECT * FROM pgr_sns_person p, user_tables t",                                        # 쉼표 뒤의 다른 테이블
        "SELECT * FROM GRAPH_TABLE(env_graph MATCH (a IS oci_resource) COLUMNS (a.ocid AS o))",  # 다른 그래프
        "SELECT * FROM GRAPH_TABLE(pgr_bank_graph MATCH (a IS account) COLUMNS (a.holder AS h))",  # 다른 세트의 그래프
        "SELECT * FROM pgr_bank_account",                                                       # 다른 세트의 테이블
        "SELECT * FROM pytest_pgr_sns_person",                                                  # 테스트 한 벌의 테이블
        'SELECT * FROM "OTHER"."PGR_SNS_PERSON"',                                               # 다른 스키마
        "SELECT * FROM GRAPH_TABLE(\"OTHER\".\"PGR_SNS_GRAPH\" MATCH (a IS person) COLUMNS (a.name AS n))",
        "DELETE FROM pgr_sns_person",                                                           # DML
        "SELECT name FROM pgr_sns_person FOR UPDATE",
        "SELECT name FROM pgr_sns_person; DROP TABLE pgr_sns_person",                            # 두 문장
        "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM pgr_sns_person",                    # 허용 밖 함수
        "SELECT DBMS_RANDOM.VALUE FROM pgr_sns_person",                                         # 패키지
        "SELECT HTTPURITYPE('http://example.invalid').getclob() FROM pgr_sns_person",
        "SELECT 1 FROM dual",                                                                  # 예제를 읽지 않는 문장
        "",
    ])
    def test_거름은_그_세트_밖의_것을_거부한다(self, sql):
        assert pgxask.check_sql(sql, pgx.SOCIAL, "OWNER1"), sql

    def test_거름의_허용_목록은_세트마다_따로이고_OCI_의_것은_그대로다(self):
        from app import envask as ea
        bank = "SELECT h FROM GRAPH_TABLE(pgr_bank_graph MATCH (a IS account) COLUMNS (a.holder AS h))"
        assert pgxask.check_sql(bank, pgx.BANK, "OWNER1") is None and pgxask.check_sql(bank, pgx.SOCIAL, "OWNER1")
        assert pgxask.check_sql(bank, pgx.BANK, "OWNER1", test=True), "테스트 한 벌은 시연용 그래프를 읽지 못한다"
        assert ea._EnvStatement.allowed_tables == ea.TABLES and ea._EnvStatement.allowed_graphs == ("ENV_GRAPH",)
        assert ea.check_sql(bank, "OWNER1") and ea.check_sql("SELECT * FROM pgr_sns_person", "OWNER1")
        env = "SELECT n FROM GRAPH_TABLE(env_graph MATCH (a IS oci_resource) COLUMNS (a.display_name AS n))"
        assert ea.check_sql(env, "OWNER1") is None and pgxask.check_sql(env, pgx.BANK, "OWNER1")

    @pytest.mark.parametrize("gs", ASK_SETS, ids=lambda g: g.id)
    def test_예시_질문의_형식(self, gs):
        """예시는 재서 5회 중 4회 이상 맞은 것만 둔다(측정은 사람이 돌린다) — 여기서는 형식과 정답 건수가 시드의 답과 같은지."""
        xs = gs.ask.examples
        assert len({x.key for x in xs}) == len(xs) == len({x.q for x in xs}) and 4 <= len(xs) <= 6
        for x in xs:
            assert "?" in x.q and len(x.q) <= 120 and x.expect >= 1, x
            assert x.expect == len(ASK_ANSWERS[(gs.id, x.key)]()), f"{gs.id}/{x.key} 의 정답 건수가 시드에서 계산한 답과 다르다"
        assert pgxask.examples(gs) == [{"mode": "pgq", "key": x.key, "q": x.q, "expect": x.expect} for x in xs]


# 예시 질문의 답(시드에서 계산) — 예시를 더하면 여기에 답을 적는다
def _ask_follow_out():
    people, follows, _ = _sns()
    me = next(i for i, p in people.items() if p[1] == pgx.SNS_ME)
    return {people[d][1] for s, d in follows if s == me}


def _ask_top_followed():
    people, follows, _ = _sns()
    n: dict[int, int] = {}
    for _, d in follows:
        n[d] = n.get(d, 0) + 1
    top = sorted(n.items(), key=lambda kv: -kv[1])
    assert top[2][1] > top[3][1], "팔로워 3위와 4위가 같으면 '3명' 의 답이 하나로 정해지지 않는다"
    return {(people[k][1], v) for k, v in top[:3]}


def _ask_sent_to():
    holder, transfers = _bank()
    sus = next(i for i, a in holder.items() if a[1] == pgx.BANK_SUSPECT)
    return {holder[t[2]][1] for t in transfers if t[1] == sus}


def _ask_top_received():
    holder, transfers = _bank()
    got: dict[int, int] = {}
    for t in transfers:
        got[t[2]] = got.get(t[2], 0) + t[3]
    top = sorted(got.items(), key=lambda kv: -kv[1])
    assert top[2][1] > top[3][1], "받은 합계 3위와 4위가 같으면 '3곳' 의 답이 하나로 정해지지 않는다"
    return {(holder[k][1], v) for k, v in top[:3]}


ASK_ANSWERS: dict[tuple[str, str], object] = {
    ("social", "s_out"): _ask_follow_out,
    ("social", "s_mutual"): lambda: {frozenset((r[0], r[2])) for r in ref_mutual()[1]},
    ("social", "s_recommend2"): lambda: {r[0] for r in ref_recommend()[1]},
    ("social", "s_top"): _ask_top_followed,
    ("social", "s_hops"): lambda: {r[0] for r in ref_hops()[1]},
    ("social", "s_colike"): lambda: {frozenset((r[0], r[1])) for r in ref_colike()[1]},
    ("bank", "b_out"): _ask_sent_to,
    ("bank", "b_cycle"): lambda: {(r[0], r[1]) for r in ref_cycle()[1]},
    ("bank", "b_trace"): lambda: {r[1] for r in ref_trace()[1]},
    ("bank", "b_pass"): lambda: {r[0] for r in ref_passthrough()[1]},
    ("bank", "b_recv"): _ask_top_received,
    ("bank", "b_channel"): lambda: {t[5] for t in _bank()[1]},
}


class TestAskRetry:
    """문장을 만들지 못하면 한 번 더 묻는다 — 거름에 걸린 문장은 다시 묻지 않는다 (DB · LLM 없이)."""

    SQL = "SELECT DISTINCT name FROM GRAPH_TABLE (PGR_SNS_GRAPH MATCH (a IS person) -[e IS follows]-> (b IS person) COLUMNS (b.name AS name))"

    def _patch(self, monkeypatch, answers):
        from app import envask, pgxask, select_ai
        calls = []

        async def fake_generate(pool, prompt, action, profile, **kw):
            calls.append(profile)
            return {"elapsed_ms": 100, "log_id": len(calls), "model": "m", **answers[min(len(calls), len(answers)) - 1]}

        async def fake_existing(pool, name):
            return name

        async def fake_schema(pool):
            return "APP"

        async def fake_execute(sql):
            return ["NAME"], [{"NAME": "가"}], False, 5

        monkeypatch.setattr(select_ai, "run_select_ai", fake_generate)
        monkeypatch.setattr(select_ai, "get_current_schema", fake_schema)
        monkeypatch.setattr(pgxask, "_existing", fake_existing)
        monkeypatch.setattr(envask, "_execute", fake_execute)
        return calls

    async def test_첫_생성이_실패하면_한_번_더_묻고_시간을_더한다(self, monkeypatch):
        from app import pgxask
        calls = self._patch(monkeypatch, [{"result": "죄송합니다, 만들 수 없습니다."}, {"result": self.SQL}])
        r = await pgxask.ask(None, "social", "누가 누구를 팔로우하나")
        assert r["stage"] == "done" and r["row_count"] == 1
        assert len(calls) == 2 and r["attempts"] == 2 and r["gen_ms"] == 200

    async def test_두_번_다_실패하면_생성_단계의_오류다(self, monkeypatch):
        from app import pgxask
        calls = self._patch(monkeypatch, [{"error": "ORA-20000: 실패"}, {"error": "ORA-20000: 실패"}])
        r = await pgxask.ask(None, "social", "질문")
        assert r["stage"] == "generate" and "ORA-20000" in r["error"] and len(calls) == 2

    async def test_거름에_걸린_문장은_다시_묻지_않는다(self, monkeypatch):
        from app import pgxask
        calls = self._patch(monkeypatch, [{"result": "SELECT * FROM user_tables"}])
        r = await pgxask.ask(None, "social", "질문")
        assert r["stage"] == "check" and len(calls) == 1 and r["attempts"] == 1
