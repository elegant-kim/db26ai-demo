"""③ Graph › Property Graph 의 예제 세트 — SNS · 계좌 이체 · 대학 수강 (2026-12-25). 라우터 `app/routers/pgx.py`.

세트 하나 = 테이블 · 시드 · 그래프 정의 · 대표 질의. **전부 이 파일의 레지스트리(`SETS`)에 데이터로 있다** — 화면은 이름 · 질의를
여기서 받아 그리고, 예제의 낱말을 부품에 적지 않는다. OCI 환경 그래프(`app/envgraph.py`, `/api/env/*`)와는 따로다.

  social  SNS            사람 · 게시글 / 팔로우 · 작성 · 좋아요        PGR_SNS_*   + 그래프 PGR_SNS_GRAPH
  bank    계좌 이체       계좌 / 이체(금액 · 시각 · 채널)               PGR_BANK_*  + 그래프 PGR_BANK_GRAPH
  course  대학 수강       학생 · 과목 / 수강 · 선수과목 (Graph › 공통 전용) PGR_CRS_*   + 그래프 PGR_CRS_GRAPH

규칙:
- **데이터는 전부 지어낸 것이다** — 사람 · 법인 이름은 가상이고 계좌번호는 두지 않는다. 고정 씨앗의 생성기(`_Rand`, 선형 합동)와
  리터럴로만 만든다: 같은 코드면 언제나 같은 행이다(파이썬 판에 기대지 않는다).
- 스키마 이름을 적지 않는다(접속 계정의 테이블). SQL 에 끼우는 이름은 레지스트리의 상수와 접두어 둘(`pgr_` · `pytest_pgr_`)뿐이고
  요청에서 온 값(노드의 키)은 bind 다.
- 이 모듈이 만들고 지우는 객체는 이름이 `PGR_` 또는 `PYTEST_PGR_` 로 시작한다(`_guard`). `test=True` 는 통합 테스트 전용 한 벌이다 —
  테스트는 시연용 세트를 만들거나 지우지 않는다.
- 대표 질의마다 SQL/PGQ 문장과 **같은 답을 내는 JOIN 문장**, 기대 건수가 있다. 건수는 `tests/test_balance_pgx.py` 가 시드에서
  파이썬으로 다시 계산해 지키고, 두 문장의 결과가 같은지는 `tests/test_api_smoke.py::TestPgx` 가 DB 에서 본다.
- 집계는 `GRAPH_TABLE` 바깥에서 한다(ORA-49011). 길이 한정 경로 위의 변수(간선 e · 거친 정점 m)에는 COLUMNS 와 패턴의 WHERE 안에서
  COUNT · LISTAGG · SUM · MIN · MAX 를 쓴다 — 이 DB(23.26.4.1)에서 실행해 확인한 꼴만 쓴다.
- **경로 위 변수의 `LISTAGG` 는 지금 구현에서 경로 차례로 이어진다**(순환 거래 · 자금 추적의 「거친 계좌」 · 「이체 번호」 가 거기에 기댄다).
  Oracle 문서(SQL Language Reference › Value Expressions for GRAPH_TABLE)는 ORDER BY 없는 차례를 보장하지 않고, 경로 차례로 정렬하는
  문법도 없다고 적는다. 차례가 바뀌면 JOIN 문장과 답이 달라져 `TestPgx` 가 떨어진다 — 그때는 `ONE ROW PER STEP` + 바깥의
  `LISTAGG … WITHIN GROUP (ORDER BY ELEMENT_NUMBER)` 로 바꾼다. 강조(`highlight`)는 차례에 기대지 않는다.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

from app import sqlsafe
from app.config import settings
from app.database import connect_standalone
from app.envgraph import explain_on
from app.redact import redact

logger = logging.getLogger(__name__)

_LOCK = asyncio.Lock()            # 만들기 · 지우기는 한 번에 하나 — 같은 이름의 테이블을 다룬다
_GUARD = re.compile(r"^(PYTEST_)?PGR_[A-Z]{2,6}_[A-Z]{2,12}$")
_NODE_ID = re.compile(r"^([a-z_]{1,20}):(\d{1,9})$")
SETUP_TIMEOUT_MS = 120000


class PgxError(Exception):
    """화면에 그대로 보여 줄 수 있는 오류(모르는 세트 · 없는 예제 · 잘못된 id)."""


# ── 정의의 모양 ─────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Table:
    name: str                       # 접미어 — person → pgr_sns_person
    label: str                      # 보일 이름
    ddl: str                        # CREATE TABLE {T}… — {T} = 접두어
    columns: tuple[str, ...]
    rows: Callable[[], list[tuple]]  # 시드


@dataclass(frozen=True)
class Vertex:
    kind: str                       # 그래프의 라벨
    label: str                      # 보일 이름
    table: str
    key: str
    name: str                       # 노드의 이름으로 보일 컬럼
    props: tuple[tuple[str, str], ...]      # (컬럼, 보일 이름)


@dataclass(frozen=True)
class Edge:
    kind: str
    label: str
    table: str
    key: str
    src: tuple[str, str]            # (정점 라벨, 이 테이블의 컬럼)
    dst: tuple[str, str]
    props: tuple[tuple[str, str], ...] = ()
    way: str = ""                   # 화살표의 뜻 — 출발 쪽 → 도착 쪽 (질문의 안내문에 실린다)


@dataclass(frozen=True)
class Query:
    key: str
    title: str
    question: str                   # 업무의 말로 한 줄
    what: str                       # 무엇을 찾나 한 줄
    pgq: str
    sql: str                        # 같은 답을 내는 JOIN 문장
    expect: int                     # 기대 건수
    hops: int | None = None         # 여러 단계 질의의 최대 단계
    mark: dict = field(default_factory=dict)        # 결과에서 강조할 노드 · 간선을 뽑는 방법 — highlight()


@dataclass(frozen=True)
class AskExample:
    key: str
    q: str                          # 화면의 예시 질문
    expect: int                     # 정답의 건수 — 시드에서 계산한 값(tests/test_balance_pgx.py 가 지킨다)


@dataclass(frozen=True)
class Ask:
    """질문(자연어 → SQL/PGQ, `app/pgxask.py`)의 세트마다 다른 부분. 정점 · 간선 · 속성의 줄은 세트의 정의에서 조립한다."""
    notes: tuple[str, ...]          # 안내문에 손으로 더하는 줄 — 방향의 말 · 여러 단계와 고리의 예. {G} = 그래프 이름
    examples: tuple[AskExample, ...]


@dataclass(frozen=True)
class GraphSet:
    id: str
    code: str                       # 이름의 가운데 — PGR_<code>_…
    label: str
    desc: str
    hidden: bool
    tables: tuple[Table, ...]
    vertices: tuple[Vertex, ...]
    edges: tuple[Edge, ...]
    graph_ddl: str
    queries: tuple[Query, ...]
    columns: dict[str, str] = field(default_factory=dict)       # 결과 열의 보일 이름
    view: str = "2d"                # 그래프 탐색의 보기 — 3d(입체) · 2d
    ask: Ask | None = None          # 질문 — 없으면 그 세트에는 질문이 없다

    def vertex(self, kind: str) -> Vertex:
        for v in self.vertices:
            if v.kind == kind:
                return v
        raise PgxError(f"모르는 노드 종류입니다: {kind}")

    def edge(self, kind: str) -> Edge:
        return next(e for e in self.edges if e.kind == kind)

    def table(self, name: str) -> Table:
        return next(t for t in self.tables if t.name == name)


# ── 재현 가능한 난수 ─────────────────────────────────────────────────────────
class _Rand:
    """선형 합동 난수 — 표준 라이브러리의 섞기 · 고르기는 파이썬 판마다 달라질 수 있어 직접 계산한다."""

    def __init__(self, seed: int):
        self.x = seed & 0x7FFFFFFF

    def next(self, n: int) -> int:
        """0 이상 n 미만."""
        self.x = (self.x * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.x >> 8) % n


def _day(base: dt.date, offset: int) -> dt.date:
    return base + dt.timedelta(days=offset)


# ═══ SNS ═══════════════════════════════════════════════════════════════════
# 무리 셋(서울 1~10 · 부산 11~20 · 대전 21~29)과 그 사이를 잇는 한 사람(30). 팔로워가 뚜렷이 많은 사람은 3 · 14 · 25.
_SNS_PEOPLE = (
    (1, "한이솔", "isol", "서울"), (2, "오세린", "serin", "서울"), (3, "문태오", "taeo", "서울"), (4, "서다인", "dain", "서울"),
    (5, "권하람", "haram", "서울"), (6, "남도윤", "doyun", "서울"), (7, "유채온", "chaeon", "서울"), (8, "임건우", "geonu", "서울"),
    (9, "표나은", "naeun", "서울"), (10, "천시우", "siu", "서울"),
    (11, "배서윤", "seoyun", "부산"), (12, "곽민결", "mingyeol", "부산"), (13, "설아린", "arin", "부산"), (14, "도현서", "hyeonseo", "부산"),
    (15, "방주원", "juwon", "부산"), (16, "변하율", "hayul", "부산"), (17, "석지안", "jian", "부산"), (18, "마루한", "ruhan", "부산"),
    (19, "길소이", "soi", "부산"), (20, "탁예준", "yejun", "부산"),
    (21, "옥시현", "sihyeon", "대전"), (22, "편도경", "dogyeong", "대전"), (23, "봉유진", "yujin", "대전"), (24, "감은호", "eunho", "대전"),
    (25, "연가을", "gaeul", "대전"), (26, "채이든", "eden", "대전"), (27, "반서후", "seohu", "대전"), (28, "육다온", "daon", "대전"),
    (29, "위하진", "hajin", "대전"), (30, "소은결", "eungyeol", "세종"),
)
SNS_ME = "한이솔"                                          # 친구 추천 · 몇 다리의 기준이 되는 사람(1번)
_SNS_GROUPS = (tuple(range(1, 11)), tuple(range(11, 21)), tuple(range(21, 30)))
_SNS_MUTUAL = ((1, 2), (4, 7), (11, 12), (15, 18), (21, 22), (26, 28))          # 서로 팔로우 — 이 여섯 쌍뿐이다
_SNS_PLANTED = {                                           # 누가 → 누구를 (정해 둔 팔로우)
    1: (5, 10, 3), 2: (8, 6, 3), 5: (8, 6, 30, 3), 10: (8, 3), 3: (8, 9),
    14: (20,), 25: (28, 29), 30: (3, 14, 25, 17, 22), 16: (30,), 23: (30,), 13: (3,), 24: (3,),
}
_SNS_FOLLOWERS = {3: (4, 6, 7), 14: (11, 12, 13, 15, 16, 17, 18, 19), 25: (21, 22, 23, 24, 26, 27)}
_SNS_FIXED = frozenset({1, 2, 3, 5, 10, 14, 25, 30})       # 팔로우 목록을 정해 둔 사람 — 무작위 팔로우를 더하지 않는다
_SNS_NO_TARGET = frozenset({8})                            # 무작위 팔로우의 대상에서 뺀다(추천 1위의 팔로워 수를 고정)
_SNS_POSTS = (                                             # (글, 작성자, 주제, 제목, 작성일 = 2026-11-<일>)
    (1, 3, "러닝", "주말 10km 달리기 기록", 1), (2, 3, "러닝", "처음 고르는 러닝화", 4), (3, 3, "등산", "가을 능선 종주 후기", 8),
    (4, 1, "러닝", "아침 달리기 한 달째", 3), (5, 6, "등산", "첫 야간 산행 준비물", 6), (6, 8, "러닝", "달리기 모임 사람 구해요", 9),
    (7, 2, "등산", "비 오는 날의 둘레길", 12),
    (8, 14, "사진", "필름 카메라 첫 롤", 2), (9, 14, "사진", "해 질 녘 바다 색감", 5), (10, 14, "여행", "기차로 떠난 1박 2일", 10),
    (11, 11, "여행", "혼자 가는 섬 여행", 7), (12, 17, "사진", "골목 사진 모음", 11), (13, 19, "여행", "겨울 바다 캠핑", 13),
    (14, 12, "사진", "렌즈 하나로 버티기", 14),
    (15, 25, "개발", "SQL 한 문장으로 그래프 탐색", 3), (16, 25, "보드게임", "주말 보드게임 모임 후기", 9),
    (17, 21, "개발", "사이드 프로젝트 회고", 12), (18, 27, "보드게임", "협력 게임 추천 세 가지", 15),
    (19, 30, "여행", "세 도시 한 바퀴", 16), (20, 30, "개발", "퇴근 후 코딩 모임", 18),
)
_SNS_COLIKE = (((6, 9), (1, 2, 3)), ((13, 16), (8, 9)), ((22, 27), (15, 16)), ((15, 18, 19), (10, 14)))    # 같은 글에 좋아요
_SNS_LIKE_EXTRA = ((5, 19), (16, 19), (23, 19), (1, 20), (26, 20))


@lru_cache(maxsize=1)
def sns_people() -> list[tuple]:
    r = _Rand(30)
    return [(pid, name, handle, city, _day(dt.date(2022, 1, 1), r.next(900))) for pid, name, handle, city in _SNS_PEOPLE]


@lru_cache(maxsize=1)
def sns_follows() -> list[tuple]:
    """(follow_id, src_id, dst_id, since_on) — 정해 둔 것 다음에 무리 안의 무작위 팔로우(되돌아오는 팔로우는 만들지 않는다)."""
    r = _Rand(2026)
    pairs: dict[tuple[int, int], None] = {}
    for a, b in _SNS_MUTUAL:
        pairs[(a, b)] = pairs[(b, a)] = None
    for s, targets in _SNS_PLANTED.items():
        for d in targets:
            pairs[(s, d)] = None
    for d, sources in _SNS_FOLLOWERS.items():
        for s in sources:
            pairs[(s, d)] = None
    for group in _SNS_GROUPS:
        for p in group:
            if p in _SNS_FIXED:
                continue
            got = tries = 0
            while got < 2 and tries < 40:
                tries += 1
                d = group[r.next(len(group))]
                if d == p or d in _SNS_NO_TARGET or (p, d) in pairs or (d, p) in pairs:
                    continue
                pairs[(p, d)] = None
                got += 1
    return [(i, s, d, _day(dt.date(2024, 1, 1), r.next(1000))) for i, (s, d) in enumerate(pairs, 1)]


@lru_cache(maxsize=1)
def sns_posts() -> list[tuple]:
    return [(pid, author, topic, title, dt.date(2026, 11, day)) for pid, author, topic, title, day in _SNS_POSTS]


@lru_cache(maxsize=1)
def sns_likes() -> list[tuple]:
    """(like_id, person_id, post_id, liked_on) — 정해 둔 것 + 사람마다 자기 무리의 글 하나(자기 글은 빼고)."""
    r = _Rand(77)
    posted = {p[0]: p[4] for p in sns_posts()}
    author = {p[0]: p[1] for p in sns_posts()}
    pairs: dict[tuple[int, int], None] = {}
    for people, posts in _SNS_COLIKE:
        for person in people:
            for post in posts:
                pairs[(person, post)] = None
    for person, post in _SNS_LIKE_EXTRA:
        pairs[(person, post)] = None
    for group in _SNS_GROUPS:
        own = [p[0] for p in _SNS_POSTS if p[1] in group]
        for person in group:
            for _ in range(20):
                post = own[r.next(len(own))]
                if author[post] != person and (person, post) not in pairs:
                    pairs[(person, post)] = None
                    break
    return [(i, person, post, _day(posted[post], r.next(6))) for i, (person, post) in enumerate(pairs, 1)]


_SNS_TABLES = (
    Table("person", "사람", """CREATE TABLE {T}person (
    person_id  NUMBER PRIMARY KEY,
    name       VARCHAR2(40 CHAR) NOT NULL UNIQUE,
    handle     VARCHAR2(30) NOT NULL UNIQUE,
    city       VARCHAR2(20 CHAR) NOT NULL,
    joined_on  DATE NOT NULL
)""", ("person_id", "name", "handle", "city", "joined_on"), sns_people),
    Table("follow", "팔로우", """CREATE TABLE {T}follow (
    follow_id  NUMBER PRIMARY KEY,
    src_id     NUMBER NOT NULL REFERENCES {T}person,
    dst_id     NUMBER NOT NULL REFERENCES {T}person,
    since_on   DATE NOT NULL,
    UNIQUE (src_id, dst_id)
)""", ("follow_id", "src_id", "dst_id", "since_on"), sns_follows),
    Table("post", "게시글", """CREATE TABLE {T}post (
    post_id    NUMBER PRIMARY KEY,
    author_id  NUMBER NOT NULL REFERENCES {T}person,
    topic      VARCHAR2(20 CHAR) NOT NULL,
    title      VARCHAR2(100 CHAR) NOT NULL UNIQUE,
    posted_on  DATE NOT NULL
)""", ("post_id", "author_id", "topic", "title", "posted_on"), sns_posts),
    Table("like", "좋아요", """CREATE TABLE {T}like (
    like_id    NUMBER PRIMARY KEY,
    person_id  NUMBER NOT NULL REFERENCES {T}person,
    post_id    NUMBER NOT NULL REFERENCES {T}post,
    liked_on   DATE NOT NULL,
    UNIQUE (person_id, post_id)
)""", ("like_id", "person_id", "post_id", "liked_on"), sns_likes),
)

_SNS_GRAPH = """CREATE PROPERTY GRAPH {T}graph
  VERTEX TABLES (
    {T}person AS person KEY (person_id)
      LABEL person PROPERTIES (person_id, name, handle, city, joined_on),
    {T}post AS post KEY (post_id)
      LABEL post PROPERTIES (post_id, title, topic, posted_on)
  )
  EDGE TABLES (
    {T}follow AS follows KEY (follow_id)
      SOURCE KEY (src_id) REFERENCES person (person_id)
      DESTINATION KEY (dst_id) REFERENCES person (person_id)
      LABEL follows PROPERTIES (follow_id, since_on),
    {T}post AS wrote KEY (post_id)
      SOURCE KEY (author_id) REFERENCES person (person_id)
      DESTINATION KEY (post_id) REFERENCES post (post_id)
      LABEL wrote PROPERTIES (post_id, posted_on),
    {T}like AS likes KEY (like_id)
      SOURCE KEY (person_id) REFERENCES person (person_id)
      DESTINATION KEY (post_id) REFERENCES post (post_id)
      LABEL likes PROPERTIES (like_id, liked_on)
  )"""

_SNS_QUERIES = (
    Query(
        "mutual", "서로 팔로우", "서로 팔로우하는 사이는 누구인가", "a → b → a 로 되돌아오는 두 사람(같은 변수를 양 끝에)",
        pgq="""SELECT person_a, city_a, person_b, city_b
FROM GRAPH_TABLE ({T}graph
    MATCH (a IS person) -[IS follows]-> (b IS person) -[IS follows]-> (a)
    WHERE a.person_id < b.person_id
    COLUMNS (a.name AS person_a, a.city AS city_a, b.name AS person_b, b.city AS city_b)
)
ORDER BY person_a, person_b""",
        sql="""SELECT a.name AS person_a, a.city AS city_a, b.name AS person_b, b.city AS city_b
FROM {T}follow f1
JOIN {T}follow f2 ON f2.src_id = f1.dst_id AND f2.dst_id = f1.src_id
JOIN {T}person a ON a.person_id = f1.src_id
JOIN {T}person b ON b.person_id = f1.dst_id
WHERE a.person_id < b.person_id
ORDER BY person_a, person_b""",
        expect=6,
        mark={"cols": {"PERSON_A": ("person", None), "PERSON_B": ("person", None)},
              "pairs": [("follows", "PERSON_A", "PERSON_B"), ("follows", "PERSON_B", "PERSON_A")]},
    ),
    Query(
        "recommend", "친구 추천", f"{SNS_ME} 님에게 누구를 추천할까",
        "내가 팔로우하는 사람이 팔로우하는데 나는 아직 팔로우하지 않는 사람 — 겹치는 수가 많은 순",
        pgq=f"""SELECT recommended, city, COUNT(*) AS mutuals,
       LISTAGG(via_name, ', ') WITHIN GROUP (ORDER BY via_name) AS via
FROM GRAPH_TABLE ({{T}}graph
    MATCH (a IS person) -[IS follows]-> (m IS person) -[IS follows]-> (c IS person)
    WHERE a.name = '{SNS_ME}' AND c.person_id <> a.person_id
    COLUMNS (a.person_id AS me_id, c.person_id AS c_id, c.name AS recommended, c.city AS city, m.name AS via_name)
)
WHERE (me_id, c_id) NOT IN (
    SELECT me_id, c_id FROM GRAPH_TABLE ({{T}}graph
        MATCH (a IS person) -[IS follows]-> (c IS person)
        COLUMNS (a.person_id AS me_id, c.person_id AS c_id)))
GROUP BY recommended, city
ORDER BY mutuals DESC, recommended""",
        sql=f"""SELECT c.name AS recommended, c.city, COUNT(*) AS mutuals,
       LISTAGG(m.name, ', ') WITHIN GROUP (ORDER BY m.name) AS via
FROM {{T}}person a
JOIN {{T}}follow f1 ON f1.src_id = a.person_id
JOIN {{T}}person m ON m.person_id = f1.dst_id
JOIN {{T}}follow f2 ON f2.src_id = m.person_id
JOIN {{T}}person c ON c.person_id = f2.dst_id
WHERE a.name = '{SNS_ME}' AND c.person_id <> a.person_id
  AND NOT EXISTS (SELECT 1 FROM {{T}}follow f0 WHERE f0.src_id = a.person_id AND f0.dst_id = c.person_id)
GROUP BY c.name, c.city
ORDER BY mutuals DESC, recommended""",
        expect=4, hops=2,
        mark={"cols": {"RECOMMENDED": ("person", None), "VIA": ("person", ", ")}, "const": [("person", SNS_ME)],
              "pairs": [("follows", "@", "VIA"), ("follows", "VIA", "RECOMMENDED")]},
    ),
    Query(
        "influence", "영향력", "팔로워가 가장 많은 사람은 누구인가", "팔로우 한 단계 패턴 — 집계는 GRAPH_TABLE 바깥에서",
        pgq="""SELECT name, city, COUNT(*) AS followers
FROM GRAPH_TABLE ({T}graph
    MATCH (f IS person) -[IS follows]-> (p IS person)
    COLUMNS (p.person_id AS person_id, p.name AS name, p.city AS city)
)
GROUP BY person_id, name, city
ORDER BY followers DESC, name
FETCH FIRST 5 ROWS ONLY""",
        sql="""SELECT p.name, p.city, COUNT(*) AS followers
FROM {T}follow f
JOIN {T}person p ON p.person_id = f.dst_id
GROUP BY p.person_id, p.name, p.city
ORDER BY followers DESC, name
FETCH FIRST 5 ROWS ONLY""",
        expect=5,
        mark={"cols": {"NAME": ("person", None)}, "into": [("follows", "NAME")]},
    ),
    Query(
        "hops", "몇 다리 건너", f"{SNS_ME} 님에게서 세 다리 안에 닿는 다른 도시 사람은 누구인가",
        "길이 한정 경로 {1,3} — 사람마다 가장 짧은 단계 수",
        pgq=f"""SELECT name, city, MIN(hops) AS hops
FROM GRAPH_TABLE ({{T}}graph
    MATCH (a IS person) -[e IS follows]->{{1,3}} (b IS person)
    WHERE a.name = '{SNS_ME}' AND b.city <> a.city
    COLUMNS (b.person_id AS person_id, b.name AS name, b.city AS city, COUNT(e.follow_id) AS hops)
)
GROUP BY person_id, name, city
ORDER BY hops, name""",
        sql=f"""SELECT name, city, MIN(hops) AS hops
FROM (
    SELECT b.person_id, b.name, b.city, 1 AS hops
    FROM {{T}}person a
    JOIN {{T}}follow f1 ON f1.src_id = a.person_id
    JOIN {{T}}person b ON b.person_id = f1.dst_id
    WHERE a.name = '{SNS_ME}' AND b.city <> a.city
    UNION ALL
    SELECT b.person_id, b.name, b.city, 2
    FROM {{T}}person a
    JOIN {{T}}follow f1 ON f1.src_id = a.person_id
    JOIN {{T}}follow f2 ON f2.src_id = f1.dst_id
    JOIN {{T}}person b ON b.person_id = f2.dst_id
    WHERE a.name = '{SNS_ME}' AND b.city <> a.city
    UNION ALL
    SELECT b.person_id, b.name, b.city, 3
    FROM {{T}}person a
    JOIN {{T}}follow f1 ON f1.src_id = a.person_id
    JOIN {{T}}follow f2 ON f2.src_id = f1.dst_id
    JOIN {{T}}follow f3 ON f3.src_id = f2.dst_id
    JOIN {{T}}person b ON b.person_id = f3.dst_id
    WHERE a.name = '{SNS_ME}' AND b.city <> a.city
)
GROUP BY person_id, name, city
ORDER BY hops, name""",
        expect=5, hops=3,
        mark={"cols": {"NAME": ("person", None)}, "const": [("person", SNS_ME)], "shortest": ("follows", "NAME", 3)},
    ),
    Query(
        "colike", "같은 글에 좋아요", "취향이 겹치는 사람은 누구인가", "사람 → 글 ← 사람 — 같은 글 둘 이상에 좋아요를 누른 두 사람",
        pgq="""SELECT person_a, person_b, COUNT(*) AS posts,
       LISTAGG(title, ' / ') WITHIN GROUP (ORDER BY title) AS titles
FROM GRAPH_TABLE ({T}graph
    MATCH (a IS person) -[IS likes]-> (p IS post) <-[IS likes]- (b IS person)
    WHERE a.person_id < b.person_id
    COLUMNS (a.name AS person_a, b.name AS person_b, p.title AS title)
)
GROUP BY person_a, person_b
HAVING COUNT(*) >= 2
ORDER BY posts DESC, person_a, person_b""",
        sql="""SELECT a.name AS person_a, b.name AS person_b, COUNT(*) AS posts,
       LISTAGG(p.title, ' / ') WITHIN GROUP (ORDER BY p.title) AS titles
FROM {T}like l1
JOIN {T}like l2 ON l2.post_id = l1.post_id
JOIN {T}person a ON a.person_id = l1.person_id
JOIN {T}person b ON b.person_id = l2.person_id
JOIN {T}post p ON p.post_id = l1.post_id
WHERE a.person_id < b.person_id
GROUP BY a.name, b.name
HAVING COUNT(*) >= 2
ORDER BY posts DESC, person_a, person_b""",
        expect=6,
        mark={"cols": {"PERSON_A": ("person", None), "PERSON_B": ("person", None), "TITLES": ("post", " / ")},
              "pairs": [("likes", "PERSON_A", "TITLES"), ("likes", "PERSON_B", "TITLES")]},
    ),
)

# 질문의 안내문에 더하는 줄 — 이 DB 에서 실행해 확인한 꼴만 가르친다. 예시 질문은 재서 5회 중 4회 이상 맞은 것만 둔다
_SNS_ASK = Ask(
    notes=(
        "'A 가 팔로우하는 사람' = A 에서 나가는 FOLLOWS 의 도착 쪽, 'A 의 팔로워 · A 를 팔로우하는 사람' = A 로 들어오는 FOLLOWS 의 출발 쪽",
        "서로 팔로우(고리) 예 — 같은 변수를 양 끝에: MATCH (a IS PERSON) -[IS FOLLOWS]-> (b IS PERSON) -[IS FOLLOWS]-> (a) "
        "WHERE a.PERSON_ID < b.PERSON_ID (한 쌍을 한 번만)",
        "여러 단계 예 — \"X 에게서 3단계 안에 닿는 사람\": MATCH (a IS PERSON) -[e IS FOLLOWS]->{1,3} (b IS PERSON) WHERE a.NAME = 'X' "
        "COLUMNS (b.NAME AS name, COUNT(e.FOLLOW_ID) AS hops), 밖에서 GROUP BY name 과 MIN(hops)",
        "같은 글에 좋아요를 누른 두 사람 예: MATCH (a IS PERSON) -[IS LIKES]-> (p IS POST) <-[IS LIKES]- (b IS PERSON) WHERE a.PERSON_ID < b.PERSON_ID",
        "\"아직 팔로우하지 않는\" 같은 부정 예 — 밖에서 NOT IN 으로 뺀다: SELECT DISTINCT name FROM GRAPH_TABLE ({G} "
        "MATCH (a IS PERSON) -[IS FOLLOWS]-> (m IS PERSON) -[IS FOLLOWS]-> (c IS PERSON) WHERE a.NAME = 'X' AND c.PERSON_ID <> a.PERSON_ID "
        "COLUMNS (c.PERSON_ID AS id, c.NAME AS name)) WHERE id NOT IN (SELECT id FROM GRAPH_TABLE ({G} "
        "MATCH (a IS PERSON) -[IS FOLLOWS]-> (d IS PERSON) WHERE a.NAME = 'X' COLUMNS (d.PERSON_ID AS id)))",
    ),
    # 2026-12-25 측정 — 지금 안내문으로 10회씩: 9~10회 정답(안내문 없이는 5회 중 0~5회)
    examples=(
        AskExample("s_out", f"{SNS_ME}이 팔로우하는 사람은?", 4),
        AskExample("s_mutual", "서로 팔로우하는 두 사람의 쌍은?", 6),
        AskExample("s_recommend2", f"{SNS_ME}이 팔로우하는 사람들이 팔로우하는 사람 가운데, {SNS_ME}이 아직 팔로우하지 않는 사람은? ({SNS_ME} 본인은 제외)", 4),
        AskExample("s_top", "팔로워가 가장 많은 사람 3명과 팔로워 수는?", 3),
        AskExample("s_hops", f"{SNS_ME}에게서 팔로우를 따라 3단계 안에 닿는 사람 가운데 {SNS_ME}과 다른 도시에 사는 사람은?", 5),
        AskExample("s_colike", "같은 글 두 개 이상에 함께 좋아요를 누른 두 사람의 쌍은?", 6),
    ),
)

SOCIAL = GraphSet(
    "social", "SNS", "SNS", "사람 · 팔로우 · 게시글 · 좋아요 — 지어낸 데이터", False, _SNS_TABLES,
    vertices=(
        Vertex("person", "사람", "person", "person_id", "name",
               (("name", "이름"), ("handle", "아이디"), ("city", "도시"), ("joined_on", "가입일"))),
        Vertex("post", "게시글", "post", "post_id", "title", (("title", "제목"), ("topic", "주제"), ("posted_on", "작성일"))),
    ),
    edges=(
        Edge("follows", "팔로우", "follow", "follow_id", ("person", "src_id"), ("person", "dst_id"), (("since_on", "시작일"),),
             way="팔로우하는 사람 → 팔로우받는 사람"),
        Edge("wrote", "작성", "post", "post_id", ("person", "author_id"), ("post", "post_id"), (("posted_on", "작성일"),),
             way="글쓴이 → 쓴 글"),
        Edge("likes", "좋아요", "like", "like_id", ("person", "person_id"), ("post", "post_id"), (("liked_on", "누른 날"),),
             way="좋아요를 누른 사람 → 그 글"),
    ),
    graph_ddl=_SNS_GRAPH, queries=_SNS_QUERIES,
    columns={"PERSON_A": "사람 A", "CITY_A": "도시 A", "PERSON_B": "사람 B", "CITY_B": "도시 B", "RECOMMENDED": "추천할 사람", "CITY": "도시",
             "MUTUALS": "겹치는 사람 수", "VIA": "함께 아는 사람", "NAME": "이름", "FOLLOWERS": "팔로워 수", "HOPS": "단계",
             "POSTS": "겹치는 글 수", "TITLES": "글"},
    view="3d", ask=_SNS_ASK,
)


# ═══ 계좌 이체 ══════════════════════════════════════════════════════════════
# 평범한 이체 속에 심어 둔 것: 순환 거래 고리 셋(3 · 4 · 5단계, 이틀 안) · 느린 고리 하나(3주에 걸친 대금 — 시간 조건으로 빠진다) ·
# 경유 사슬 둘(받은 돈을 한 시간 안에 거의 그대로 내보낸다) · 깔때기 둘(여러 계좌 → 한 계좌 → 한 번에 출금).
_BANK_PEOPLE = {
    1: "고은채", 3: "라지후", 4: "마서진", 5: "사도하", 6: "주현오", 7: "진유림", 8: "차민솔", 9: "추이든", 10: "탁서율", 11: "나윤성",
    13: "표지완", 14: "피하은", 15: "함도겸", 17: "현라온", 18: "홍새벽", 19: "기태린", 21: "노아진", 22: "도가온", 23: "류시완",
    24: "명하루", 25: "민소율", 26: "변로운", 27: "석지호", 29: "선우빈", 32: "어진서", 33: "엄다울", 35: "여름찬", 37: "용하늬",
}
_BANK_FIRMS = {
    2: "가람상사(가상)", 12: "누리물산(가상)", 16: "다온테크(가상)", 20: "마루유통(가상)", 28: "바른식품(가상)", 30: "새봄건설(가상)",
    31: "아라무역(가상)", 34: "이든컨설팅(가상)", 36: "채움전자(가상)", 38: "하람물류(가상)", 39: "한결기획(가상)", 40: "푸른농산(가상)",
}
_BANK_REGIONS = ("서울", "경기", "부산", "대구", "광주", "대전", "인천")
_BANK_CHANNELS = ("모바일", "인터넷", "ATM", "창구")
_BANK_RECENT = frozenset({6, 14, 17, 20, 25, 29, 33})      # 두 달 안에 개설한 계좌 — 경유 · 깔때기에 쓰인 것
BANK_SUSPECT = _BANK_PEOPLE[11]                            # 자금 추적의 출발 계좌
BANK_RINGS = ((5, 12, 19), (7, 15, 23, 31), (3, 9, 21, 27, 36))
_BANK_PLANTED = (                                          # (보낸 계좌, 받는 계좌, 금액, 월, 일, 시, 분, 채널)
    # 순환 거래 — 3단계
    (5, 12, 9_000_000, 11, 10, 9, 10, "인터넷"), (12, 19, 8_950_000, 11, 10, 14, 40, "인터넷"), (19, 5, 8_900_000, 11, 10, 20, 5, "인터넷"),
    # 순환 거래 — 4단계
    (7, 15, 12_000_000, 11, 14, 10, 2, "인터넷"), (15, 23, 11_900_000, 11, 14, 15, 30, "모바일"),
    (23, 31, 11_800_000, 11, 14, 21, 10, "모바일"), (31, 7, 11_700_000, 11, 15, 8, 20, "인터넷"),
    # 순환 거래 — 5단계
    (3, 9, 7_000_000, 11, 20, 9, 3, "모바일"), (9, 21, 6_950_000, 11, 20, 13, 1, "모바일"), (21, 27, 6_900_000, 11, 20, 18, 30, "모바일"),
    (27, 36, 6_850_000, 11, 20, 23, 10, "인터넷"), (36, 3, 6_800_000, 11, 21, 7, 40, "인터넷"),
    # 느린 고리 — 법인 셋의 대금이 3주에 걸쳐 돈다(이틀 조건으로 빠진다)
    (2, 16, 6_000_000, 11, 3, 10, 30, "인터넷"), (16, 30, 8_000_000, 11, 12, 14, 15, "인터넷"), (30, 2, 5_500_000, 11, 25, 11, 45, "인터넷"),
    # 경유 사슬 — 받은 돈을 한 시간 안에 거의 그대로
    (11, 14, 20_000_000, 11, 18, 10, 2, "모바일"), (14, 25, 19_900_000, 11, 18, 10, 31, "모바일"),
    (25, 33, 19_800_000, 11, 18, 10, 58, "모바일"), (33, 38, 19_700_000, 11, 18, 11, 20, "모바일"),
    (11, 6, 8_000_000, 11, 18, 10, 5, "모바일"), (6, 20, 7_950_000, 11, 18, 10, 40, "모바일"), (20, 28, 7_900_000, 11, 18, 11, 15, "인터넷"),
    # 깔때기 — 일곱 계좌 → 17 → 40
    (1, 17, 1_800_000, 11, 22, 2, 14, "ATM"), (4, 17, 2_000_000, 11, 22, 5, 41, "모바일"), (8, 17, 2_200_000, 11, 22, 8, 9, "ATM"),
    (13, 17, 2_400_000, 11, 22, 11, 27, "모바일"), (22, 17, 2_600_000, 11, 22, 14, 52, "모바일"), (26, 17, 2_100_000, 11, 22, 17, 6, "ATM"),
    (35, 17, 1_900_000, 11, 22, 19, 33, "모바일"), (17, 40, 14_800_000, 11, 22, 21, 30, "인터넷"),
    # 깔때기 — 다섯 계좌 → 29 → 39
    (10, 29, 2_900_000, 11, 26, 7, 12, "모바일"), (18, 29, 3_000_000, 11, 26, 10, 48, "ATM"), (24, 29, 3_100_000, 11, 26, 13, 20, "모바일"),
    (32, 29, 2_800_000, 11, 26, 16, 55, "ATM"), (37, 29, 3_200_000, 11, 26, 19, 37, "모바일"), (29, 39, 14_900_000, 11, 26, 22, 10, "인터넷"),
    # 고액이지만 평범한 이체 — 고리를 만들지 않는다
    (1, 34, 7_000_000, 11, 4, 11, 20, "창구"), (4, 34, 5_500_000, 11, 6, 15, 5, "인터넷"), (8, 39, 6_200_000, 11, 9, 10, 40, "창구"),
    (10, 40, 9_000_000, 11, 12, 13, 15, "인터넷"), (13, 34, 5_800_000, 11, 16, 9, 50, "창구"), (34, 39, 12_500_000, 11, 19, 16, 30, "인터넷"),
    (34, 40, 8_400_000, 11, 24, 11, 1, "인터넷"), (39, 40, 6_600_000, 11, 27, 14, 20, "인터넷"),
)
_BANK_BACKGROUND = 106                                     # 평범한 소액 · 중간 금액 이체 수
_BANK_FUNNELS = frozenset({17, 29})


@lru_cache(maxsize=1)
def bank_accounts() -> list[tuple]:
    r = _Rand(40)
    rows = []
    for acct in range(1, 41):
        firm = acct in _BANK_FIRMS
        opened = _day(dt.date(2026, 9, 10), r.next(50)) if acct in _BANK_RECENT else _day(dt.date(2019, 1, 1), r.next(2500))
        rows.append((acct, _BANK_FIRMS[acct] if firm else _BANK_PEOPLE[acct], "법인" if firm else "개인",
                     _BANK_REGIONS[r.next(len(_BANK_REGIONS))], opened))
    return rows


@lru_cache(maxsize=1)
def bank_transfers() -> list[tuple]:
    """(transfer_id, src_acct, dst_acct, amount, sent_at, channel) — 번호는 시각 순서(1001~)."""
    r = _Rand(1125)
    items = [(s, d, amount, dt.datetime(2026, mo, day, hh, mm), ch) for s, d, amount, mo, day, hh, mm, ch in _BANK_PLANTED]
    made = 0
    while made < _BANK_BACKGROUND:
        s, d = 1 + r.next(40), 1 + r.next(40)
        big = r.next(100) >= 85
        amount = (10 + r.next(36)) * 100_000 if big else (1 + r.next(90)) * 10_000       # 100만~450만 · 1만~90만
        when = dt.datetime(2026, 11, 1 + r.next(30), r.next(24), 1 + r.next(59))
        ch = _BANK_CHANNELS[r.next(len(_BANK_CHANNELS))]
        if s == d or (big and d in _BANK_FUNNELS):         # 깔때기 계좌의 입금 합계를 흐리지 않게
            continue
        items.append((s, d, amount, when, ch))
        made += 1
    items.sort(key=lambda x: (x[3], x[0], x[1], x[2]))
    return [(1001 + i, *item) for i, item in enumerate(items)]


_BANK_TABLES = (
    Table("account", "계좌", """CREATE TABLE {T}account (
    acct_id    NUMBER PRIMARY KEY,
    holder     VARCHAR2(40 CHAR) NOT NULL UNIQUE,
    acct_type  VARCHAR2(10 CHAR) NOT NULL,
    region     VARCHAR2(20 CHAR) NOT NULL,
    opened_on  DATE NOT NULL
)""", ("acct_id", "holder", "acct_type", "region", "opened_on"), bank_accounts),
    Table("transfer", "이체", """CREATE TABLE {T}transfer (
    transfer_id NUMBER PRIMARY KEY,
    src_acct    NUMBER NOT NULL REFERENCES {T}account,
    dst_acct    NUMBER NOT NULL REFERENCES {T}account,
    amount      NUMBER(12) NOT NULL,
    sent_at     TIMESTAMP NOT NULL,
    channel     VARCHAR2(10 CHAR) NOT NULL
)""", ("transfer_id", "src_acct", "dst_acct", "amount", "sent_at", "channel"), bank_transfers),
)

_BANK_GRAPH = """CREATE PROPERTY GRAPH {T}graph
  VERTEX TABLES (
    {T}account AS account KEY (acct_id)
      LABEL account PROPERTIES (acct_id, holder, acct_type, region, opened_on)
  )
  EDGE TABLES (
    {T}transfer AS transfer KEY (transfer_id)
      SOURCE KEY (src_acct) REFERENCES account (acct_id)
      DESTINATION KEY (dst_acct) REFERENCES account (acct_id)
      LABEL transfer PROPERTIES (transfer_id, amount, sent_at, channel)
  )"""


def _hop_joins(n: int, close: bool) -> list[str]:
    """이체 n 번과 그 사이에 거친 계좌(m1…)의 JOIN 줄 — close 면 마지막 이체가 출발 계좌로 돌아온다."""
    out = ["    JOIN {T}transfer t1 ON t1.src_acct = a.acct_id"]
    for i in range(2, n + 1):
        out.append(f"    JOIN {{T}}account m{i - 1} ON m{i - 1}.acct_id = t{i - 1}.dst_acct")
        out.append(f"    JOIN {{T}}transfer t{i} ON t{i}.src_acct = t{i - 1}.dst_acct")
    if close:
        out[-1] += f" AND t{n}.dst_acct = a.acct_id"
    return out


def _cycle_join(n: int) -> str:
    """n 단계 고리의 JOIN 갈래 — 이체 테이블을 n 번, 거친 계좌를 n-1 번 잇는다."""
    t = [f"t{i}" for i in range(1, n + 1)]
    return "\n".join([
        f"    SELECT a.holder AS start_holder, {n} AS hops,",
        "           " + " || ' → ' || ".join([f"m{i}.holder" for i in range(1, n)] + ["a.holder"]) + " AS route,",
        "           " + " + ".join(f"{x}.amount" for x in t) + " AS total_amount,",
        "           LEAST(" + ", ".join(f"{x}.sent_at" for x in t) + ") AS first_at,",
        "           GREATEST(" + ", ".join(f"{x}.sent_at" for x in t) + ") AS last_at,",
        "           " + " || ' → ' || ".join(f"{x}.transfer_id" for x in t) + " AS path",
        "    FROM {T}account a", *_hop_joins(n, close=True),
        "    WHERE " + " AND ".join(f"{x}.amount >= 5000000" for x in t),
    ])


def _trace_join(n: int) -> str:
    """n 단계 자금 추적의 JOIN 갈래."""
    t = [f"t{i}" for i in range(1, n + 1)]
    path = " || ' → ' || ".join(f"{x}.transfer_id" for x in t)
    least = t[0] + ".amount" if n == 1 else "LEAST(" + ", ".join(f"{x}.amount" for x in t) + ")"
    return "\n".join([
        f"    SELECT {n} AS hops, b.holder AS reached, b.acct_type, b.region,",
        "           " + " || ' → ' || ".join([f"m{i}.holder" for i in range(1, n)] + ["b.holder"]) + " AS route,",
        f"           {'TO_CHAR(' + path + ')' if n == 1 else path} AS path,",
        f"           {least} AS min_amount",
        "    FROM {T}account a", *_hop_joins(n, close=False),
        f"    JOIN {{T}}account b ON b.acct_id = {t[-1]}.dst_acct",
        f"    WHERE a.holder = '{BANK_SUSPECT}' AND " + " AND ".join(f"{x}.amount >= 5000000" for x in t),
    ])


_BANK_QUERIES = (
    Query(
        "cycle", "순환 거래", "돈이 몇 단계를 돌아 처음 계좌로 돌아오는 거래가 있는가",
        "500만 원 이상 이체가 3~5단계를 거쳐 출발 계좌로 돌아오고(같은 변수 a 를 양 끝에), 처음부터 끝까지 이틀 안 — 고리 위의 계좌마다 한 줄",
        pgq="""SELECT start_holder, hops, route, total_amount, first_at, last_at, path
FROM GRAPH_TABLE ({T}graph
    MATCH (a IS account) (-[e IS transfer WHERE e.amount >= 5000000]-> (m IS account)){3,5} (a)
    WHERE MAX(e.sent_at) - MIN(e.sent_at) < INTERVAL '2' DAY
    COLUMNS (a.holder AS start_holder, COUNT(e.transfer_id) AS hops,
             LISTAGG(m.holder, ' → ') AS route, SUM(e.amount) AS total_amount,
             MIN(e.sent_at) AS first_at, MAX(e.sent_at) AS last_at,
             LISTAGG(e.transfer_id, ' → ') AS path)
)
ORDER BY hops, path""",
        sql="SELECT start_holder, hops, route, total_amount, first_at, last_at, path\nFROM (\n"
            + "\n    UNION ALL\n".join(_cycle_join(n) for n in (3, 4, 5))
            + "\n)\nWHERE last_at - first_at < INTERVAL '2' DAY\nORDER BY hops, path",
        expect=12, hops=5,
        mark={"keys": [("transfer", "PATH", " → ")]},
    ),
    Query(
        "trace", "자금 추적", f"신고된 계좌({BANK_SUSPECT})에서 나간 돈은 어디까지 갔는가",
        "500만 원 이상 이체를 4단계까지 따라간 경로 — 경로마다 한 줄, 거친 계좌를 차례로",
        pgq=f"""SELECT hops, reached, acct_type, region, route, path, min_amount
FROM GRAPH_TABLE ({{T}}graph
    MATCH (a IS account) (-[e IS transfer WHERE e.amount >= 5000000]-> (m IS account)){{1,4}} (b IS account)
    WHERE a.holder = '{BANK_SUSPECT}'
    COLUMNS (COUNT(e.transfer_id) AS hops, b.holder AS reached, b.acct_type AS acct_type, b.region AS region,
             LISTAGG(m.holder, ' → ') AS route, LISTAGG(e.transfer_id, ' → ') AS path, MIN(e.amount) AS min_amount)
)
ORDER BY hops, path""",
        sql="SELECT hops, reached, acct_type, region, route, path, min_amount\nFROM (\n"
            + "\n    UNION ALL\n".join(_trace_join(n) for n in (1, 2, 3, 4))
            + "\n)\nORDER BY hops, path",
        expect=7, hops=4,
        mark={"keys": [("transfer", "PATH", " → ")]},
    ),
    Query(
        "passthrough", "경유 계좌", "받은 돈을 곧바로 거의 그대로 내보낸 계좌는 어디인가",
        "300만 원 이상을 받고 한 시간 안에 그 95% 이상을 다른 계좌로 보낸 계좌 — 두 간선의 금액 · 시각을 비교",
        pgq="""SELECT via, sender, in_id, received, in_at, receiver, out_id, sent, out_at
FROM GRAPH_TABLE ({T}graph
    MATCH (a IS account) -[e1 IS transfer]-> (m IS account) -[e2 IS transfer]-> (b IS account)
    WHERE e1.amount >= 3000000
      AND e2.amount BETWEEN e1.amount * 0.95 AND e1.amount
      AND e2.sent_at > e1.sent_at AND e2.sent_at <= e1.sent_at + INTERVAL '1' HOUR
      AND a.acct_id <> b.acct_id
    COLUMNS (m.holder AS via, a.holder AS sender, e1.transfer_id AS in_id, e1.amount AS received, e1.sent_at AS in_at,
             b.holder AS receiver, e2.transfer_id AS out_id, e2.amount AS sent, e2.sent_at AS out_at)
)
ORDER BY in_at, in_id""",
        sql="""SELECT m.holder AS via, a.holder AS sender, t1.transfer_id AS in_id, t1.amount AS received, t1.sent_at AS in_at,
       b.holder AS receiver, t2.transfer_id AS out_id, t2.amount AS sent, t2.sent_at AS out_at
FROM {T}transfer t1
JOIN {T}transfer t2 ON t2.src_acct = t1.dst_acct
JOIN {T}account a ON a.acct_id = t1.src_acct
JOIN {T}account m ON m.acct_id = t1.dst_acct
JOIN {T}account b ON b.acct_id = t2.dst_acct
WHERE t1.amount >= 3000000
  AND t2.amount BETWEEN t1.amount * 0.95 AND t1.amount
  AND t2.sent_at > t1.sent_at AND t2.sent_at <= t1.sent_at + INTERVAL '1' HOUR
  AND a.acct_id <> b.acct_id
ORDER BY in_at, in_id""",
        expect=5, hops=2,
        mark={"keys": [("transfer", "IN_ID", None), ("transfer", "OUT_ID", None)]},
    ),
    Query(
        "funnel", "깔때기 계좌", "여러 계좌의 돈이 한 계좌로 모였다가 한 번에 빠져나간 곳은 어디인가",
        "1,000만 원 이상 출금 전 하루 동안 100만 원 이상을 보낸 계좌가 다섯 곳 이상 — 집계는 GRAPH_TABLE 바깥에서",
        pgq="""SELECT funnel, COUNT(DISTINCT sender) AS senders, SUM(in_amount) AS in_total, receiver, out_amount,
       LISTAGG(sender, ', ') WITHIN GROUP (ORDER BY sender) AS sender_list
FROM GRAPH_TABLE ({T}graph
    MATCH (s IS account) -[e1 IS transfer]-> (f IS account) -[e2 IS transfer]-> (d IS account)
    WHERE e2.amount >= 10000000 AND e1.amount >= 1000000
      AND e1.sent_at < e2.sent_at AND e1.sent_at >= e2.sent_at - INTERVAL '1' DAY
    COLUMNS (f.holder AS funnel, s.holder AS sender, e1.amount AS in_amount,
             d.holder AS receiver, e2.amount AS out_amount, e2.transfer_id AS out_id)
)
GROUP BY funnel, receiver, out_amount, out_id
HAVING COUNT(DISTINCT sender) >= 5
ORDER BY senders DESC, funnel""",
        sql="""SELECT f.holder AS funnel, COUNT(DISTINCT s.holder) AS senders, SUM(t1.amount) AS in_total,
       d.holder AS receiver, t2.amount AS out_amount,
       LISTAGG(s.holder, ', ') WITHIN GROUP (ORDER BY s.holder) AS sender_list
FROM {T}transfer t1
JOIN {T}transfer t2 ON t2.src_acct = t1.dst_acct
JOIN {T}account s ON s.acct_id = t1.src_acct
JOIN {T}account f ON f.acct_id = t1.dst_acct
JOIN {T}account d ON d.acct_id = t2.dst_acct
WHERE t2.amount >= 10000000 AND t1.amount >= 1000000
  AND t1.sent_at < t2.sent_at AND t1.sent_at >= t2.sent_at - INTERVAL '1' DAY
GROUP BY f.holder, d.holder, t2.amount, t2.transfer_id
HAVING COUNT(DISTINCT s.holder) >= 5
ORDER BY senders DESC, funnel""",
        expect=2, hops=2,
        mark={"cols": {"FUNNEL": ("account", None), "RECEIVER": ("account", None), "SENDER_LIST": ("account", ", ")},
              "pairs": [("transfer", "SENDER_LIST", "FUNNEL"), ("transfer", "FUNNEL", "RECEIVER")]},
    ),
)

_BANK_ASK = Ask(
    notes=(
        "금액 AMOUNT 의 단위는 원이다(500만 원 = 5000000)",
        "방향 — 화살표는 돈이 가는 쪽이다(-> 의 왼쪽이 보낸 계좌, 오른쪽이 받은 계좌). "
        "'A 계좌가 돈을 보낸 계좌는?' · 'A 에서 나간 이체를 받은 계좌는?' 은 A 가 보낸 쪽이고 답은 받은 계좌다: "
        "SELECT DISTINCT receiver FROM GRAPH_TABLE ({G} MATCH (a IS ACCOUNT) -[e IS TRANSFER]-> (b IS ACCOUNT) WHERE a.HOLDER = 'A' COLUMNS (b.HOLDER AS receiver)). "
        "'A 계좌에 돈을 보낸 계좌는?' · 'A 가 돈을 받은 계좌는?' 은 A 가 받은 쪽이고 답은 보낸 계좌다: 같은 문장에 WHERE b.HOLDER = 'A' COLUMNS (a.HOLDER AS sender)",
        "여러 단계 예 — \"X 계좌에서 500만 원 이상 이체를 따라 4단계 안에 닿는 계좌\": "
        "MATCH (a IS ACCOUNT) -[e IS TRANSFER WHERE e.AMOUNT >= 5000000]->{1,4} (b IS ACCOUNT) WHERE a.HOLDER = 'X' COLUMNS (b.HOLDER AS reached)",
        "순환 거래(고리) 예 — 같은 변수 a 를 양 끝에: MATCH (a IS ACCOUNT) -[e IS TRANSFER WHERE e.AMOUNT >= 5000000]->{3,5} (a) "
        "COLUMNS (a.HOLDER AS start_holder, COUNT(e.TRANSFER_ID) AS hops, SUM(e.AMOUNT) AS total_amount)",
        "고리 · 경로 전체가 걸린 기간의 조건은 패턴의 WHERE 에 집계로 적는다: … (a) WHERE MAX(e.SENT_AT) - MIN(e.SENT_AT) < INTERVAL '2' DAY COLUMNS (…)",
        "이웃한 두 이체의 금액 · 시각을 견줄 때는 길이를 정한 패턴으로: MATCH (a IS ACCOUNT) -[e1 IS TRANSFER]-> (m IS ACCOUNT) -[e2 IS TRANSFER]-> (b IS ACCOUNT) "
        "WHERE e2.SENT_AT > e1.SENT_AT AND e2.SENT_AT <= e1.SENT_AT + INTERVAL '1' HOUR",
    ),
    # 2026-12-25 측정 — 지금 안내문으로 10회씩 모두 정답(안내문 없이는 5회 중 0~5회). 깔때기를 묻는 질문은 10회 중 2회라 싣지 않았다
    examples=(
        AskExample("b_out", f"{BANK_SUSPECT} 계좌가 돈을 보낸 계좌는?", 4),
        AskExample("b_cycle", "500만 원 이상 이체가 3~5단계를 거쳐 출발 계좌로 되돌아오는 순환 거래 가운데, "
                              "처음부터 끝까지 이틀 안에 끝난 것의 출발 계좌와 단계 수는?", 12),
        AskExample("b_trace", f"{BANK_SUSPECT} 계좌에서 500만 원 이상 이체를 따라 4단계 안에 닿는 계좌는?", 7),
        AskExample("b_pass", "300만 원 이상을 받고, 받은 뒤 한 시간 안에 받은 금액의 95% 이상(받은 금액 이하)을 다른 계좌로 보낸 경유 계좌는?", 5),
        AskExample("b_recv", "받은 이체 금액의 합계가 가장 큰 계좌 3곳과 그 합계는?", 3),
        AskExample("b_channel", "채널별 이체 건수는?", 4),
    ),
)

BANK = GraphSet(
    "bank", "BANK", "금융(계좌 이체)", "계좌 · 이체 — 순환 거래 등 이상거래 탐지(FDS · AML). 지어낸 데이터", False, _BANK_TABLES,
    vertices=(
        Vertex("account", "계좌", "account", "acct_id", "holder",
               (("holder", "예금주"), ("acct_type", "유형"), ("region", "지역"), ("opened_on", "개설일"))),
    ),
    edges=(
        Edge("transfer", "이체", "transfer", "transfer_id", ("account", "src_acct"), ("account", "dst_acct"),
             (("amount", "금액"), ("sent_at", "시각"), ("channel", "채널")), way="보낸 계좌 → 받는 계좌"),
    ),
    graph_ddl=_BANK_GRAPH, queries=_BANK_QUERIES,
    columns={"START_HOLDER": "출발 계좌", "HOPS": "단계", "ROUTE": "거친 계좌", "TOTAL_AMOUNT": "이체 합계", "FIRST_AT": "첫 이체",
             "LAST_AT": "마지막 이체", "PATH": "이체 번호", "REACHED": "도착 계좌", "ACCT_TYPE": "유형", "REGION": "지역",
             "MIN_AMOUNT": "가장 적은 이체액", "VIA": "경유 계좌", "SENDER": "보낸 계좌", "IN_ID": "입금 번호", "RECEIVED": "받은 금액",
             "IN_AT": "받은 시각", "RECEIVER": "받는 계좌", "OUT_ID": "출금 번호", "SENT": "보낸 금액", "OUT_AT": "보낸 시각",
             "FUNNEL": "모인 계좌", "SENDERS": "보낸 계좌 수", "IN_TOTAL": "입금 합계", "OUT_AMOUNT": "출금액", "SENDER_LIST": "보낸 계좌 목록"},
    view="2d", ask=_BANK_ASK,
)


# ═══ 대학 수강 (Graph › 공통 전용) ═══════════════════════════════════════════
_CRS_STUDENTS = ((1, "민하늘", "컴퓨터공학", 2), (2, "이도윤", "컴퓨터공학", 3), (3, "박서아", "통계학", 2),
                 (4, "최지호", "컴퓨터공학", 4), (5, "정유나", "산업공학", 3))
_CRS_COURSES = ((1, "프로그래밍 기초", "전공기초", 3), (2, "이산수학", "전공기초", 3), (3, "자료구조", "전공필수", 3),
                (4, "알고리즘", "전공필수", 3), (5, "데이터베이스", "전공필수", 3), (6, "확률과 통계", "전공기초", 3),
                (7, "인공지능", "전공선택", 3), (8, "웹 프로그래밍", "전공선택", 3))
_CRS_PREREQS = ((3, 1), (3, 2), (4, 3), (5, 3), (7, 4), (7, 6), (8, 1), (8, 5))          # (과목, 먼저 들어야 하는 과목)
_CRS_ENROLLS = (                                                                       # (학생, 과목, 학기, 성적)
    (1, 1, "2025-1", 92), (1, 2, "2025-2", 88), (1, 3, "2026-1", 95),
    (2, 1, "2024-1", 85), (2, 2, "2024-2", 79), (2, 3, "2025-1", 90), (2, 4, "2025-2", 87),
    (3, 6, "2025-1", 96), (3, 1, "2025-2", 81),
    (4, 1, "2023-1", 90), (4, 3, "2024-1", 84),            # 이산수학 없이 자료구조
    (5, 5, "2026-1", 77),                                  # 자료구조 없이 데이터베이스
)
CRS_TARGET = "인공지능"                                     # 여러 단계 예의 과목
CRS_STUDENT = "이도윤"                                      # 한 문장 예의 학생


def crs_students() -> list[tuple]:
    return list(_CRS_STUDENTS)


def crs_courses() -> list[tuple]:
    return list(_CRS_COURSES)


def crs_prereqs() -> list[tuple]:
    return [(i, c, n) for i, (c, n) in enumerate(_CRS_PREREQS, 1)]


def crs_enrolls() -> list[tuple]:
    return [(i, *e) for i, e in enumerate(_CRS_ENROLLS, 1)]


_CRS_TABLES = (
    Table("student", "학생", """CREATE TABLE {T}student (
    student_id  NUMBER PRIMARY KEY,
    name        VARCHAR2(40 CHAR) NOT NULL UNIQUE,
    major       VARCHAR2(30 CHAR) NOT NULL,
    grade_year  NUMBER(1) NOT NULL
)""", ("student_id", "name", "major", "grade_year"), crs_students),
    Table("course", "과목", """CREATE TABLE {T}course (
    course_id  NUMBER PRIMARY KEY,
    title      VARCHAR2(60 CHAR) NOT NULL UNIQUE,
    category   VARCHAR2(20 CHAR) NOT NULL,
    credits    NUMBER(1) NOT NULL
)""", ("course_id", "title", "category", "credits"), crs_courses),
    Table("prereq", "선수과목", """CREATE TABLE {T}prereq (
    prereq_id  NUMBER PRIMARY KEY,
    course_id  NUMBER NOT NULL REFERENCES {T}course,
    needs_id   NUMBER NOT NULL REFERENCES {T}course,
    UNIQUE (course_id, needs_id)
)""", ("prereq_id", "course_id", "needs_id"), crs_prereqs),
    Table("enroll", "수강", """CREATE TABLE {T}enroll (
    enroll_id   NUMBER PRIMARY KEY,
    student_id  NUMBER NOT NULL REFERENCES {T}student,
    course_id   NUMBER NOT NULL REFERENCES {T}course,
    term        VARCHAR2(10) NOT NULL,
    score       NUMBER(3) NOT NULL,
    UNIQUE (student_id, course_id)
)""", ("enroll_id", "student_id", "course_id", "term", "score"), crs_enrolls),
)

_CRS_GRAPH = """CREATE PROPERTY GRAPH {T}graph
  VERTEX TABLES (
    {T}student AS student KEY (student_id)
      LABEL student PROPERTIES (student_id, name, major, grade_year),
    {T}course AS course KEY (course_id)
      LABEL course PROPERTIES (course_id, title, category, credits)
  )
  EDGE TABLES (
    {T}enroll AS enrolled KEY (enroll_id)
      SOURCE KEY (student_id) REFERENCES student (student_id)
      DESTINATION KEY (course_id) REFERENCES course (course_id)
      LABEL enrolled PROPERTIES (enroll_id, term, score),
    {T}prereq AS requires KEY (prereq_id)
      SOURCE KEY (course_id) REFERENCES course (course_id)
      DESTINATION KEY (needs_id) REFERENCES course (course_id)
      LABEL requires PROPERTIES (prereq_id)
  )"""


def _prereq_join(n: int) -> str:
    """n 단계 앞 과목의 JOIN 갈래 — 선수과목 테이블을 n 번 잇는다."""
    r = [f"r{i}" for i in range(1, n + 1)]
    joins = ["    JOIN {T}prereq r1 ON r1.course_id = c.course_id"]
    joins += [f"    JOIN {{T}}prereq {r[i]} ON {r[i]}.course_id = {r[i - 1]}.needs_id" for i in range(1, n)]
    return "\n".join([f"    SELECT p.course_id, p.title, {n} AS steps", "    FROM {T}course c", *joins,
                      f"    JOIN {{T}}course p ON p.course_id = {r[-1]}.needs_id", f"    WHERE c.title = '{CRS_TARGET}'"])


_CRS_ALL_JOIN = "\n    UNION ALL\n".join(_prereq_join(n) for n in (1, 2, 3))
_CRS_ALL_JOIN_IN = "\n".join("    " + ln for ln in _CRS_ALL_JOIN.splitlines())
_CRS_NEAREST = """(SELECT k.chunk_id FROM doc_chunks k
         ORDER BY VECTOR_DISTANCE(k.embedding,
                  (SELECT VECTOR_EMBEDDING({MODEL} USING g.needs AS data) FROM dual), COSINE)
         FETCH FIRST 1 ROWS ONLY) AS nearest_chunk"""

_CRS_QUERIES = (
    Query(
        "prereq_1", "1단계 — 바로 앞 과목", "자료구조를 들으려면 바로 앞에 무엇을 들어야 하는가", "과목 → 선수과목 한 단계",
        pgq="""SELECT course, needs
FROM GRAPH_TABLE ({T}graph
    MATCH (c IS course) -[IS requires]-> (p IS course)
    WHERE c.title = '자료구조'
    COLUMNS (c.title AS course, p.title AS needs)
)
ORDER BY needs""",
        sql="""SELECT c.title AS course, p.title AS needs
FROM {T}prereq r
JOIN {T}course c ON c.course_id = r.course_id
JOIN {T}course p ON p.course_id = r.needs_id
WHERE c.title = '자료구조'
ORDER BY needs""",
        expect=2, hops=1,
        mark={"cols": {"COURSE": ("course", None), "NEEDS": ("course", None)}, "pairs": [("requires", "COURSE", "NEEDS")]},
    ),
    Query(
        "prereq_2", "2단계 — 앞 과목의 앞 과목", "알고리즘의 선수과목은 또 무엇을 먼저 들어야 하는가", "과목 → 선수과목 → 선수과목 두 단계",
        pgq="""SELECT course, via, needs
FROM GRAPH_TABLE ({T}graph
    MATCH (c IS course) -[IS requires]-> (m IS course) -[IS requires]-> (p IS course)
    WHERE c.title = '알고리즘'
    COLUMNS (c.title AS course, m.title AS via, p.title AS needs)
)
ORDER BY via, needs""",
        sql="""SELECT c.title AS course, m.title AS via, p.title AS needs
FROM {T}prereq r1
JOIN {T}prereq r2 ON r2.course_id = r1.needs_id
JOIN {T}course c ON c.course_id = r1.course_id
JOIN {T}course m ON m.course_id = r1.needs_id
JOIN {T}course p ON p.course_id = r2.needs_id
WHERE c.title = '알고리즘'
ORDER BY via, needs""",
        expect=2, hops=2,
        mark={"cols": {"COURSE": ("course", None), "VIA": ("course", None), "NEEDS": ("course", None)},
              "pairs": [("requires", "COURSE", "VIA"), ("requires", "VIA", "NEEDS")]},
    ),
    Query(
        "prereq_all", "여러 단계 — 먼저 들어야 하는 과목 전부", f"{CRS_TARGET}을 들으려면 먼저 들어야 하는 과목은 전부 무엇인가",
        "길이 한정 경로 {1,3} — 과목마다 가장 짧은 단계 수. JOIN 은 단계마다 자기 조인을 하나씩 더한다",
        pgq=f"""SELECT title, MIN(steps) AS steps
FROM GRAPH_TABLE ({{T}}graph
    MATCH (c IS course) -[e IS requires]->{{1,3}} (p IS course)
    WHERE c.title = '{CRS_TARGET}'
    COLUMNS (p.course_id AS course_id, p.title AS title, COUNT(e.prereq_id) AS steps)
)
GROUP BY course_id, title
ORDER BY steps, title""",
        sql=f"SELECT title, MIN(steps) AS steps\nFROM (\n{_CRS_ALL_JOIN}\n)\nGROUP BY course_id, title\nORDER BY steps, title",
        expect=5, hops=3,
        mark={"cols": {"TITLE": ("course", None)}, "const": [("course", CRS_TARGET)], "shortest": ("requires", "TITLE", 3)},
    ),
    Query(
        "skipped", "선수과목을 건너뛴 수강", "선수과목을 듣지 않고 수강한 학생이 있는가",
        "학생 → 과목 → 선수과목 패턴에서 학생 → 선수과목 수강이 있는 것을 뺀다(패턴의 차집합)",
        pgq="""SELECT student, course, missing
FROM GRAPH_TABLE ({T}graph
    MATCH (s IS student) -[IS enrolled]-> (c IS course) -[IS requires]-> (p IS course)
    COLUMNS (s.student_id AS student_id, p.course_id AS needs_id, s.name AS student, c.title AS course, p.title AS missing)
)
WHERE (student_id, needs_id) NOT IN (
    SELECT student_id, needs_id FROM GRAPH_TABLE ({T}graph
        MATCH (s IS student) -[IS enrolled]-> (p IS course)
        COLUMNS (s.student_id AS student_id, p.course_id AS needs_id)))
ORDER BY student, course, missing""",
        sql="""SELECT s.name AS student, c.title AS course, p.title AS missing
FROM {T}enroll en
JOIN {T}prereq r ON r.course_id = en.course_id
JOIN {T}student s ON s.student_id = en.student_id
JOIN {T}course c ON c.course_id = en.course_id
JOIN {T}course p ON p.course_id = r.needs_id
WHERE NOT EXISTS (SELECT 1 FROM {T}enroll x WHERE x.student_id = en.student_id AND x.course_id = r.needs_id)
ORDER BY student, course, missing""",
        expect=2, hops=2,
        mark={"cols": {"STUDENT": ("student", None), "COURSE": ("course", None), "MISSING": ("course", None)},
              "pairs": [("enrolled", "STUDENT", "COURSE"), ("requires", "COURSE", "MISSING")]},
    ),
    Query(
        "one_statement", "한 문장에 넷 — 그래프 · JOIN · JSON · 벡터",
        f"{CRS_STUDENT} 학생이 {CRS_TARGET}을 들으려면 무엇이 남았고, 과목마다 가까운 문서는 무엇인가",
        "GRAPH_TABLE(여러 단계) + 관계형 JOIN(수강 기록) + JSON_OBJECT + VECTOR_DISTANCE 를 SELECT 한 문장에",
        pgq=f"""SELECT g.needs, g.steps, s.name AS student, en.term, en.score,
       JSON_OBJECT('course' VALUE g.course, 'needs' VALUE g.needs, 'steps' VALUE g.steps) AS as_json,
       {_CRS_NEAREST}
FROM GRAPH_TABLE ({{T}}graph
       MATCH (c IS course) -[e IS requires]->{{1,3}} (p IS course)
       WHERE c.title = '{CRS_TARGET}'
       COLUMNS (c.title AS course, p.course_id AS needs_id, p.title AS needs, COUNT(e.prereq_id) AS steps)) g
JOIN {{T}}student s ON s.name = '{CRS_STUDENT}'
LEFT JOIN {{T}}enroll en ON en.student_id = s.student_id AND en.course_id = g.needs_id
ORDER BY g.steps, g.needs""",
        sql=f"""SELECT g.needs, g.steps, s.name AS student, en.term, en.score,
       JSON_OBJECT('course' VALUE g.course, 'needs' VALUE g.needs, 'steps' VALUE g.steps) AS as_json,
       {_CRS_NEAREST}
FROM (
    SELECT '{CRS_TARGET}' AS course, course_id AS needs_id, title AS needs, steps
    FROM (
{_CRS_ALL_JOIN_IN}
    )
) g
JOIN {{T}}student s ON s.name = '{CRS_STUDENT}'
LEFT JOIN {{T}}enroll en ON en.student_id = s.student_id AND en.course_id = g.needs_id
ORDER BY g.steps, g.needs""",
        expect=5, hops=3,
        mark={"cols": {"NEEDS": ("course", None), "STUDENT": ("student", None)}, "const": [("course", CRS_TARGET)],
              "shortest": ("requires", "NEEDS", 3), "pairs": [("enrolled", "STUDENT", "NEEDS")]},
    ),
)

COURSE = GraphSet(
    "course", "CRS", "대학 수강", "학생 · 과목 · 수강 · 선수과목 — Graph › 공통의 설명용. 지어낸 데이터", True, _CRS_TABLES,
    vertices=(
        Vertex("student", "학생", "student", "student_id", "name", (("name", "이름"), ("major", "전공"), ("grade_year", "학년"))),
        Vertex("course", "과목", "course", "course_id", "title", (("title", "과목"), ("category", "구분"), ("credits", "학점"))),
    ),
    edges=(
        Edge("enrolled", "수강", "enroll", "enroll_id", ("student", "student_id"), ("course", "course_id"), (("term", "학기"), ("score", "성적"))),
        Edge("requires", "선수과목", "prereq", "prereq_id", ("course", "course_id"), ("course", "needs_id")),
    ),
    graph_ddl=_CRS_GRAPH, queries=_CRS_QUERIES,
    columns={"COURSE": "과목", "NEEDS": "선수과목", "VIA": "거치는 과목", "TITLE": "과목", "STEPS": "단계", "STUDENT": "학생",
             "MISSING": "듣지 않은 선수과목", "TERM": "수강 학기", "SCORE": "성적", "AS_JSON": "JSON", "NEAREST_CHUNK": "가장 가까운 문서 조각"},
)

SETS: dict[str, GraphSet] = {s.id: s for s in (SOCIAL, BANK, COURSE)}


# ── 이름 ───────────────────────────────────────────────────────────────────
def get_set(set_id: str) -> GraphSet:
    gs = SETS.get(str(set_id or "").strip().lower())
    if gs is None:
        raise PgxError(f"모르는 예제입니다: {str(set_id)[:40]!r} — {' · '.join(SETS)} 중 하나")
    return gs


def prefix(gs: GraphSet, test: bool = False) -> str:
    """테이블 · 그래프 이름의 앞부분(소문자) — pgr_sns_ · pytest_pgr_sns_."""
    return f"{'pytest_pgr' if test else 'pgr'}_{gs.code.lower()}_"


def _guard(name: str) -> str:
    """이 모듈이 만들고 지우는 이름인지 — 아니면 멈춘다(다른 객체를 건드리지 않는다)."""
    upper = sqlsafe.ident(name, "객체 이름")
    if not _GUARD.match(upper):
        raise PgxError(f"예제의 객체 이름이 아닙니다: {upper}")
    return upper


def table_name(gs: GraphSet, table: str, test: bool = False) -> str:
    return _guard(prefix(gs, test) + table)


def graph_name(gs: GraphSet, test: bool = False) -> str:
    return _guard(prefix(gs, test) + "graph")


def model_name() -> str:
    """임베딩 모델 — SQL 에 이름으로 끼운다(bind 불가). 설정값을 식별자 검사 후에만."""
    return sqlsafe.ident(settings.EMBEDDING_MODEL, "임베딩 모델 이름")


def fill(text: str, gs: GraphSet, test: bool = False) -> str:
    """문장의 자리표시를 채운다 — {T} = 접두어, {MODEL} = 임베딩 모델."""
    out = text.replace("{T}", prefix(gs, test))
    return out.replace("{MODEL}", model_name()) if "{MODEL}" in out else out


def node_id(kind: str, key) -> str:
    return f"{kind}:{key}"


def _cell(v):
    """화면 · JSON 에 싣는 값 — 날짜는 글로(자정이면 날짜만)."""
    if isinstance(v, dt.datetime):
        return v.strftime("%Y-%m-%d") if (v.hour, v.minute, v.second) == (0, 0, 0) else v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


# ── 시드로 만든 그래프 (DB 없이) ─────────────────────────────────────────────
def seed_graph(gs: GraphSet) -> dict:
    """시드에서 바로 만든 노드 · 간선 — DB 에서 읽은 것(`graph`)과 같은 모양이다. 강조 계산과 테스트가 쓴다."""
    nodes, edges = [], []
    for v in gs.vertices:
        t = gs.table(v.table)
        at = {c: i for i, c in enumerate(t.columns)}
        for row in t.rows():
            nodes.append({"id": node_id(v.kind, row[at[v.key]]), "label": str(row[at[v.name]]), "kind": v.kind,
                          "props": {c: _cell(row[at[c]]) for c, _ in v.props}})
    for e in gs.edges:
        t = gs.table(e.table)
        at = {c: i for i, c in enumerate(t.columns)}
        for row in t.rows():
            edges.append({"id": node_id(e.kind, row[at[e.key]]), "s": node_id(e.src[0], row[at[e.src[1]]]),
                          "t": node_id(e.dst[0], row[at[e.dst[1]]]), "kind": e.kind,
                          "props": {c: _cell(row[at[c]]) for c, _ in e.props}})
    return {"nodes": nodes, "edges": edges}


def seed_counts(gs: GraphSet) -> dict:
    by = {v.kind: len(gs.table(v.table).rows()) for v in gs.vertices} | {e.kind: len(gs.table(e.table).rows()) for e in gs.edges}
    return {"nodes": sum(by[v.kind] for v in gs.vertices), "edges": sum(by[e.kind] for e in gs.edges), "by_label": by}


def kinds(gs: GraphSet, count: dict | None = None) -> dict:
    """노드 · 간선 종류의 이름표와 속성 이름 — 화면의 범례 · 속성 표. count = {종류: 건수}."""
    count = count or {}
    return {
        "nodes": [{"kind": v.kind, "label": v.label, "n": count.get(v.kind, 0), "name": v.name,
                   "props": [{"key": c, "label": lb} for c, lb in v.props]} for v in gs.vertices],
        "edges": [{"kind": e.kind, "label": e.label, "n": count.get(e.kind, 0), "src": e.src[0], "dst": e.dst[0],
                   "props": [{"key": c, "label": lb} for c, lb in e.props]} for e in gs.edges],
    }


def _count(graph: dict) -> dict:
    out: dict[str, int] = {}
    for item in graph["nodes"] + graph["edges"]:
        out[item["kind"]] = out.get(item["kind"], 0) + 1
    return out


# ── 강조 — 결과의 줄에서 노드 · 간선을 뽑는다 (순수 함수) ─────────────────────────
def _split(value, sep: str | None) -> list[str]:
    if value is None:
        return []
    return [x.strip() for x in str(value).split(sep) if x.strip()] if sep else [str(value).strip()]


def highlight(gs: GraphSet, query: Query, rows: list[dict], graph: dict) -> dict:
    """질의의 `mark` 대로 결과에 든 노드 · 간선의 id 를 고른다. 그래프에 실제로 있는 것만 낸다.

    mark 의 낱말: cols {열: (정점 종류, 구분자)} — 그 열의 값은 노드의 이름 · const [(정점 종류, 이름)] — 늘 넣는 노드(시작점) ·
    pairs [(간선 종류, 출발 열, 도착 열)] — 두 열의 노드 사이 간선("@" = const) · keys [(간선 종류, 열, 구분자)] — 간선의 키가 든 열 ·
    into [(간선 종류, 열)] — 그 노드로 들어오는 간선(출발 노드는 넣지 않는다) · shortest (간선 종류, 열, 단계) — const 에서 그 열의 노드까지 가장 짧은 길.
    """
    mark = query.mark or {}
    by_name = {(n["kind"], n["label"]): n["id"] for n in graph["nodes"]}
    edge_by_id = {e["id"]: e for e in graph["edges"]}
    between: dict[tuple[str, str, str], list[str]] = {}
    for e in graph["edges"]:
        between.setdefault((e["kind"], e["s"], e["t"]), []).append(e["id"])
    nodes: dict[str, None] = {}
    edges: dict[str, None] = {}
    const = [by_name[(k, name)] for k, name in mark.get("const", []) if (k, name) in by_name]
    for nid in const:
        nodes[nid] = None

    def ids(row: dict, col: str) -> list[str]:
        if col == "@":
            return const
        kind, sep = mark["cols"][col]
        return [by_name[(kind, x)] for x in _split(row.get(col), sep) if (kind, x) in by_name]

    for row in rows:
        for col in mark.get("cols", {}):
            for nid in ids(row, col):
                nodes[nid] = None
        for kind, a, b in mark.get("pairs", []):
            for s in ids(row, a):
                for t in ids(row, b):
                    for eid in between.get((kind, s, t), []):
                        edges[eid] = None
        for kind, col, sep in mark.get("keys", []):
            for key in _split(row.get(col), sep):
                e = edge_by_id.get(node_id(kind, key))
                if e:
                    edges[e["id"]] = nodes[e["s"]] = nodes[e["t"]] = None
        for kind, col in mark.get("into", []):
            targets = set(ids(row, col))
            for e in graph["edges"]:
                if e["kind"] == kind and e["t"] in targets:
                    edges[e["id"]] = None
    if mark.get("shortest") and const:
        kind, col, limit = mark["shortest"]
        targets = [nid for row in rows for nid in ids(row, col)]
        for eid in shortest_edges([e for e in graph["edges"] if e["kind"] == kind], const[0], targets, limit):
            e = edge_by_id[eid]
            edges[eid] = nodes[e["s"]] = nodes[e["t"]] = None
    return {"nodes": list(nodes), "edges": list(edges)}


def shortest_edges(edges: list[dict], start: str, targets: list[str], limit: int) -> list[str]:
    """start 에서 targets 까지 가장 짧은 길(limit 단계까지) 위의 간선 전부 — 너비 우선으로 거리를 재고 거꾸로 따라간다."""
    out: dict[str, list[dict]] = {}
    for e in edges:
        out.setdefault(e["s"], []).append(e)
    dist = {start: 0}
    layer = [start]
    for step in range(1, limit + 1):
        nxt = []
        for u in layer:
            for e in out.get(u, []):
                if e["t"] not in dist:
                    dist[e["t"]] = step
                    nxt.append(e["t"])
        layer = nxt
    into: dict[str, list[dict]] = {}
    for e in edges:
        if e["s"] in dist and dist.get(e["t"]) == dist[e["s"]] + 1:
            into.setdefault(e["t"], []).append(e)
    found: dict[str, None] = {}
    todo, seen = [t for t in targets if t in dist], set()
    while todo:
        v = todo.pop()
        if v in seen:
            continue
        seen.add(v)
        for e in into.get(v, []):
            found[e["id"]] = None
            todo.append(e["s"])
    return list(found)


# ── 문장 ───────────────────────────────────────────────────────────────────
def insert_sql(gs: GraphSet, t: Table, test: bool = False) -> str:
    binds = ", ".join(f":{i}" for i in range(1, len(t.columns) + 1))
    return f"INSERT INTO {table_name(gs, t.name, test).lower()} ({', '.join(t.columns)})\nVALUES ({binds})"


def statements(gs: GraphSet, test: bool = False) -> list[dict]:
    """「정의」 에 보이는 생성 문장 — setup 이 실행하는 것과 같은 글. 순서: 테이블 → 데이터 → 그래프."""
    out = [{"key": f"table:{t.name}", "label": f"테이블 — {t.label}", "note": table_name(gs, t.name, test), "sql": fill(t.ddl, gs, test)}
           for t in gs.tables]
    out += [{"key": f"data:{t.name}", "label": f"데이터 — {t.label}", "note": f"{len(t.rows())}건", "rows": len(t.rows()),
             "sql": insert_sql(gs, t, test)} for t in gs.tables]
    out.append({"key": "graph", "label": "그래프 정의", "note": "테이블 위의 정의(메타데이터) — 데이터를 복사하지 않는다",
                "sql": fill(gs.graph_ddl, gs, test)})
    return out


def queries(set_id: str, test: bool = False) -> dict:
    gs = get_set(set_id)
    return {"set": gs.id, "column_labels": dict(gs.columns), "queries": [
        {"index": i, "key": q.key, "title": q.title, "question": q.question, "what": q.what, "expect": q.expect, "hops": q.hops,
         "pgq": fill(q.pgq, gs, test), "sql": fill(q.sql, gs, test)} for i, q in enumerate(gs.queries)]}


def _query(gs: GraphSet, index: int) -> Query:
    if not isinstance(index, int) or not 0 <= index < len(gs.queries):
        raise PgxError(f"없는 질의입니다: {index}")
    return gs.queries[index]


# ── DB ─────────────────────────────────────────────────────────────────────
def _first(e: Exception) -> str:
    return (redact(str(e)).splitlines() or ["?"])[0][:300]


def _absent(gs: GraphSet) -> PgxError:
    return PgxError(f"{gs.label} 예제가 없습니다 — 「예제 생성」 을 먼저 실행하세요.")


def _missing(gs: GraphSet, e: Exception) -> PgxError | None:
    """확인한 뒤에 그래프가 삭제돼 난 오류(ORA-42421: property graph does not exist)면 화면에 보일 말로."""
    return _absent(gs) if "ORA-42421" in str(e) else None


async def _rows(conn, sql: str, binds: dict | None = None) -> tuple[list[str], list[dict], int]:
    """문장 하나 — (열, 줄[{열: 값}], 소요 ms). LOB 은 글로, 날짜는 `_cell` 로."""
    start = time.perf_counter()
    async with conn.cursor() as cur:
        await cur.execute(sql, binds or {})
        cols = [c[0] for c in cur.description]
        out = []
        for raw in await cur.fetchall():
            row = {}
            for col, val in zip(cols, raw, strict=True):
                if hasattr(val, "read"):
                    val = await val.read()
                row[col] = _cell(val)
            out.append(row)
    return cols, out, int((time.perf_counter() - start) * 1000)


async def _require(conn, gs: GraphSet, test: bool = False) -> None:
    """읽기 전에 — 그 세트의 그래프와 테이블이 다 있는지(문장 하나). 없으면 「예제를 먼저 생성」."""
    names = [table_name(gs, t.name, test) for t in gs.tables]
    binds = {f"t{i}": n for i, n in enumerate(names)} | {"g": graph_name(gs, test)}
    sql = ("SELECT (SELECT COUNT(*) FROM user_property_graphs WHERE graph_name = :g) AS g, "
           f"(SELECT COUNT(*) FROM user_tables WHERE table_name IN ({', '.join(f':t{i}' for i in range(len(names)))})) AS t FROM dual")
    _, rows, _ = await _rows(conn, sql, binds)
    if not rows[0]["G"] or rows[0]["T"] != len(names):
        raise _absent(gs)


async def _status(conn, gs: GraphSet, test: bool = False) -> dict:
    """그 세트의 테이블 · 그래프가 있는지와 건수."""
    names = {t.name: table_name(gs, t.name, test) for t in gs.tables}
    binds = {f"t{i}": n for i, n in enumerate(names.values())}
    _, found, _ = await _rows(conn, f"SELECT table_name FROM user_tables WHERE table_name IN ({', '.join(':' + b for b in binds)})", binds)
    have = {r["TABLE_NAME"] for r in found}
    gname = graph_name(gs, test)
    _, g, _ = await _rows(conn, "SELECT COUNT(*) AS n FROM user_property_graphs WHERE graph_name = :g", {"g": gname})
    rows: dict[str, int] = {}
    for name, full in names.items():
        if full in have:
            _, c, _ = await _rows(conn, f"SELECT COUNT(*) AS n FROM {full}")
            rows[name] = int(c[0]["N"])
    return {"tables": have, "graph": bool(g[0]["N"]), "rows": rows, "names": names, "graph_name": gname}


def _describe(gs: GraphSet, st: dict, test: bool = False) -> dict:
    """세트 하나의 상태를 응답 모양으로."""
    rows = st["rows"]
    complete = st["graph"] and len(st["tables"]) == len(gs.tables)
    by = ({v.kind: rows.get(v.table, 0) for v in gs.vertices} | {e.kind: rows.get(e.table, 0) for e in gs.edges}) if complete else {}
    elems = [{"table": st["names"][v.table], "role": "vertex", "kind": v.kind, "label": v.label, "key": v.key, "rows": rows.get(v.table)}
             for v in gs.vertices]
    elems += [{"table": st["names"][e.table], "role": "edge", "kind": e.kind, "label": e.label, "key": e.key,
               "src": e.src[0], "dst": e.dst[0], "rows": rows.get(e.table)} for e in gs.edges]
    seed = seed_counts(gs)
    stale = bool(complete and by != seed["by_label"])       # 코드의 시드와 건수가 다르다 — 옛 판으로 만든 세트
    reason = None
    if not complete:
        reason = "일부만 있습니다 — 「다시 생성」 으로 맞추세요." if (st["graph"] or st["tables"]) else "예제가 없습니다 — 「예제 생성」 으로 만듭니다."
    elif stale:
        reason = "건수가 지금 정의와 다릅니다 — 「다시 생성」 으로 맞추세요."
    return {
        "id": gs.id, "label": gs.label, "desc": gs.desc, "hidden": gs.hidden, "test": test, "view": gs.view, "ask": gs.ask is not None,
        "graph_name": st["graph_name"], "exists": complete, "stale": stale, "reason": reason,
        "counts": {"nodes": sum(by.get(v.kind, 0) for v in gs.vertices), "edges": sum(by.get(e.kind, 0) for e in gs.edges), "by_label": by},
        "seed": seed, "tables": elems, "kinds": kinds(gs, by), "queries": len(gs.queries),
        "ddl": fill(gs.graph_ddl, gs, test), "statements": statements(gs, test),
    }


async def meta(pool, test: bool = False) -> dict:
    """세트 전부의 상태 — 있는지 · 건수 · 그래프 정의 · 생성 문장."""
    async with pool.acquire() as conn:
        return {"sets": [_describe(gs, await _status(conn, gs, test), test) for gs in SETS.values()], "busy": busy()}


def busy() -> bool:
    """만들기 · 지우기가 돌고 있나 — 라우터가 409 로 거절할 때 본다."""
    return _LOCK.locked()


async def _drop_all(conn, gs: GraphSet, st: dict, run) -> None:
    if st["graph"]:
        await run("drop", "옛 그래프 삭제", f"DROP PROPERTY GRAPH {st['graph_name'].lower()}")
    for t in reversed(gs.tables):
        if st["names"][t.name] in st["tables"]:
            await run("drop", f"옛 테이블 삭제 — {t.label}", f"DROP TABLE {st['names'][t.name].lower()} CASCADE CONSTRAINTS PURGE")


async def setup(emit, set_id: str, test: bool = False) -> dict:
    """세트를 만든다 — 있으면 지우고(그래프 → 테이블) 테이블 → 데이터 → 그래프. 단계마다 emit(step). 풀 밖 접속."""
    gs = get_set(set_id)
    async with _LOCK:
        conn = await connect_standalone(call_timeout_ms=SETUP_TIMEOUT_MS)
        steps: list[dict] = []
        t0 = time.perf_counter()

        async def run(key: str, label: str, sql: str, many: list[tuple] | None = None) -> None:
            await emit({"key": key, "label": label, "status": "running", "sql": sql})
            start = time.perf_counter()
            try:
                async with conn.cursor() as cur:
                    if many is not None:
                        await cur.executemany(sql, many)
                    else:
                        await cur.execute(sql)
                await conn.commit()
            except Exception as e:
                step = {"key": key, "label": label, "status": "failed", "sql": sql, "elapsed_ms": int((time.perf_counter() - start) * 1000),
                        "error": _first(e)}
                steps.append(step)
                await emit(step)
                raise PgxError(f"{label} 단계 실패 — {_first(e)}") from e
            step = {"key": key, "label": label, "status": "done", "sql": sql, "elapsed_ms": int((time.perf_counter() - start) * 1000),
                    "rows": len(many) if many is not None else None}
            steps.append(step)
            await emit(step)

        try:
            await _drop_all(conn, gs, await _status(conn, gs, test), run)
            for t in gs.tables:
                await run(f"table:{t.name}", f"테이블 — {t.label}", fill(t.ddl, gs, test))
            for t in gs.tables:
                rows = t.rows()
                await run(f"data:{t.name}", f"데이터 — {t.label} {len(rows)}건", insert_sql(gs, t, test), many=rows)
            await run("graph", "그래프 정의", fill(gs.graph_ddl, gs, test))
            item = _describe(gs, await _status(conn, gs, test), test)
            return {"set": gs.id, "test": test, "steps": steps, "elapsed_ms": int((time.perf_counter() - t0) * 1000), "meta": item}
        finally:
            try:
                await conn.close()
            except Exception as e:
                logger.warning("[pgx] 접속 닫기 실패: %s", _first(e))


async def drop(pool, set_id: str, test: bool = False) -> dict:
    """그 세트의 그래프와 테이블만 지운다."""
    gs = get_set(set_id)
    done: list[str] = []
    async with _LOCK:
        async with pool.acquire() as conn:

            async def run(key: str, label: str, sql: str) -> None:
                async with conn.cursor() as cur:
                    await cur.execute(sql)
                done.append(sql)

            await _drop_all(conn, gs, await _status(conn, gs, test), run)
    return {"set": gs.id, "test": test, "dropped": done,
            "message": f"삭제 완료 — {gs.label}" if done else f"{gs.label} 예제가 없습니다."}


def _vertex_sql(gs: GraphSet, v: Vertex, test: bool) -> str:
    cols = ", ".join(f"v.{c} AS {c}" for c in dict.fromkeys([v.key, *[c for c, _ in v.props]]))
    return f"SELECT *\nFROM GRAPH_TABLE ({prefix(gs, test)}graph\n    MATCH (v IS {v.kind})\n    COLUMNS ({cols})\n)\nORDER BY {v.key}"


def _edge_sql(gs: GraphSet, e: Edge, test: bool) -> str:
    src, dst = gs.vertex(e.src[0]), gs.vertex(e.dst[0])
    cols = ", ".join([f"e.{e.key} AS edge_key", f"a.{src.key} AS src_key", f"b.{dst.key} AS dst_key", *[f"e.{c} AS {c}" for c, _ in e.props]])
    return (f"SELECT *\nFROM GRAPH_TABLE ({prefix(gs, test)}graph\n    MATCH (a IS {src.kind}) -[e IS {e.kind}]-> (b IS {dst.kind})\n"
            f"    COLUMNS ({cols})\n)\nORDER BY edge_key")


async def _load(conn, gs: GraphSet, test: bool = False) -> tuple[dict, list[str], int]:
    """세트 전체를 SQL/PGQ 로 읽는다 — (노드 · 간선, 실행한 문장들, 소요 ms)."""
    nodes, edges, sqls, total = [], [], [], 0
    await _require(conn, gs, test)
    try:
        for v in gs.vertices:
            sql = _vertex_sql(gs, v, test)
            _, rows, ms = await _rows(conn, sql)
            sqls.append(sql)
            total += ms
            for r in rows:
                nodes.append({"id": node_id(v.kind, r[v.key.upper()]), "label": str(r[v.name.upper()]), "kind": v.kind,
                              "props": {c: r[c.upper()] for c, _ in v.props}})
        for e in gs.edges:
            sql = _edge_sql(gs, e, test)
            _, rows, ms = await _rows(conn, sql)
            sqls.append(sql)
            total += ms
            for r in rows:
                edges.append({"id": node_id(e.kind, r["EDGE_KEY"]), "s": node_id(e.src[0], r["SRC_KEY"]), "t": node_id(e.dst[0], r["DST_KEY"]),
                              "kind": e.kind, "props": {c: r[c.upper()] for c, _ in e.props}})
    except Exception as err:
        raise _missing(gs, err) or err from err
    return {"nodes": nodes, "edges": edges}, sqls, total


async def graph(pool, set_id: str, test: bool = False) -> dict:
    """세트 전체 — 노드 · 간선과 읽는 데 쓴 SQL/PGQ. 세트가 작아 한 번에 준다."""
    gs = get_set(set_id)
    async with pool.acquire() as conn:
        g, sqls, ms = await _load(conn, gs, test)
    return {"set": gs.id, **g, "kinds": kinds(gs, _count(g)), "sql": ";\n\n".join(sqls), "elapsed_ms": ms, "truncated": False}


def expand_sql(gs: GraphSet, kind: str, test: bool = False) -> str:
    """노드 하나의 이웃 한 단계 — 그 종류가 출발 · 도착인 간선마다 한 갈래(UNION ALL). 키는 bind(:key)."""
    me = gs.vertex(kind)
    parts = []
    for e in gs.edges:
        for direction, mine, other, arrow in (("OUT", e.src[0], e.dst[0], f"-[e IS {e.kind}]->"), ("IN", e.dst[0], e.src[0], f"<-[e IS {e.kind}]-")):
            if mine != kind:
                continue
            o = gs.vertex(other)
            parts.append(f"""SELECT '{direction}' AS direction, '{e.kind}' AS edge_kind, edge_key, '{o.kind}' AS node_kind, node_key
FROM GRAPH_TABLE ({prefix(gs, test)}graph
    MATCH (a IS {me.kind}) {arrow} (b IS {o.kind})
    WHERE a.{me.key} = :key
    COLUMNS (e.{e.key} AS edge_key, b.{o.key} AS node_key)
)""")
    return "\nUNION ALL\n".join(parts) + "\nORDER BY direction DESC, edge_kind, node_key"


async def expand(pool, set_id: str, nid: str, test: bool = False) -> dict:
    """노드 하나를 펼친다 — 이웃 한 단계(SQL/PGQ 한 문장, 키는 bind)."""
    gs = get_set(set_id)
    m = _NODE_ID.match(str(nid or ""))
    if not m:
        raise PgxError("잘못된 노드 id 입니다.")
    kind, key = m.group(1), int(m.group(2))
    gs.vertex(kind)
    sql = expand_sql(gs, kind, test)
    async with pool.acquire() as conn:
        g, _, _ = await _load(conn, gs, test)
        _, rows, ms = await _rows(conn, sql, {"key": key})
    by_id = {n["id"]: n for n in g["nodes"]}
    edge_by_id = {e["id"]: e for e in g["edges"]}
    center = by_id.get(node_id(kind, key))
    if center is None:
        raise PgxError("노드를 찾지 못했습니다.")
    labels = {e.kind: e.label for e in gs.edges}
    nodes: dict[str, dict] = {}
    edges, neighbors = [], []
    for r in rows:
        other = by_id[node_id(r["NODE_KIND"], r["NODE_KEY"])]
        edge = edge_by_id[node_id(r["EDGE_KIND"], r["EDGE_KEY"])]
        nodes[other["id"]] = other
        edges.append(edge)
        neighbors.append({"direction": r["DIRECTION"], "edge": edge["id"], "edge_kind": edge["kind"], "edge_label": labels[edge["kind"]],
                          "id": other["id"], "label": other["label"], "kind": other["kind"]})
    return {"set": gs.id, "node": center, "nodes": list(nodes.values()), "edges": edges, "neighbors": neighbors,
            "sql_executed": sql, "binds": {"key": key}, "elapsed_ms": ms}


async def run(pool, set_id: str, index: int, test: bool = False) -> dict:
    """대표 질의 하나를 SQL/PGQ 로 실행하고, 결과에 든 노드 · 간선을 고른다."""
    gs = get_set(set_id)
    q = _query(gs, index)
    sql = fill(q.pgq, gs, test)
    async with pool.acquire() as conn:
        g, _, _ = await _load(conn, gs, test)
        cols, rows, ms = await _rows(conn, sql)
    return {"set": gs.id, "index": index, "key": q.key, "title": q.title, "question": q.question, "what": q.what, "expect": q.expect,
            "columns": cols, "column_labels": {c: gs.columns.get(c, c) for c in cols}, "rows": rows, "row_count": len(rows),
            "elapsed_ms": ms, "sql_executed": sql,
            "highlight": highlight(gs, q, rows, g)}


async def compare(pool, set_id: str, index: int, test: bool = False) -> dict:
    """같은 질문을 JOIN 과 SQL/PGQ 로 — 응답 모양은 `/api/env/pgq/compare` 와 같다(sql_* / pgq_* + 양쪽 실행계획)."""
    gs = get_set(set_id)
    q = _query(gs, index)
    out: dict = {"set": gs.id, "index": index, "key": q.key, "label": q.title, "why": q.what, "question": q.question, "expect": q.expect,
                 "column_labels": dict(gs.columns)}
    async with pool.acquire() as conn:
        await _require(conn, gs, test)
        for side in ("sql", "pgq"):
            text = fill(getattr(q, side), gs, test)
            out[f"{side}_query"] = text
            try:
                cols, rows, ms = await _rows(conn, text)
                out[f"{side}_columns"], out[f"{side}_data"], out[f"{side}_elapsed"] = cols, rows, ms
            except Exception as e:
                logger.warning("pgx compare[%s/%s] %s 실패: %s", gs.id, q.key, side, _first(e))
                out[f"{side}_error"] = str(e)
                continue
            try:
                out[f"{side}_plan"] = await explain_on(conn, text)
            except Exception as e:
                logger.warning("pgx compare[%s/%s] %s 실행계획 실패: %s", gs.id, q.key, side, _first(e))
                out[f"{side}_plan_error"] = _first(e)
    return out


async def recent(pool, set_id: str, test: bool = False) -> dict:
    """V$SQL 최근 10건 — 그 세트의 그래프 이름이 든 문장(실행 쿼리 확인 패널). 값은 bind 다."""
    gs = get_set(set_id)
    name = graph_name(gs, test).upper().replace("_", "\\_")
    skip = "" if test else "\n  AND UPPER(sql_text) NOT LIKE '%PYTEST\\_%' ESCAPE '\\'"
    sql = f"""SELECT sql_id, SUBSTR(sql_text, 1, 200) AS sql_text,
       executions, elapsed_time/1000 AS elapsed_ms,
       TO_CHAR(last_active_time, 'HH24:MI:SS') AS last_active
FROM v$sql
WHERE UPPER(sql_text) LIKE :p ESCAPE '\\'
  AND sql_text NOT LIKE '%v$sql%'{skip}
ORDER BY last_active_time DESC NULLS LAST
FETCH FIRST 10 ROWS ONLY"""
    async with pool.acquire() as conn:
        cols, rows, _ = await _rows(conn, sql, {"p": f"%{name}%"})
    return {"columns": cols, "data": rows, "row_count": len(rows), "sql_executed": sql}
