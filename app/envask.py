"""
③ Property Graph · 질문 — OCI 환경을 자연어로 묻는다 (2026-11-30, 요청서 화면 5).

Select AI 프로필을 출처 × 방식마다 하나씩 둔다. 이름이 `ENV_` 로 시작한다 — NL2SQL 탭 셀렉트에서는 뺀다(그쪽은 결과를 가리지 않는다).
  ENV_SAMPLE_PGQ · ENV_REAL_PGQ — object_list = 그래프 ENV_GRAPH 하나 → Select AI 가 **SQL/PGQ** 를 만든다
  ENV_SAMPLE_SQL · ENV_REAL_SQL — object_list = 표 6개 → SQL
그래프와 표는 한 프로필에 섞을 수 없다(ORA-20000: Property graph objects cannot be specified along with other object types).
모델·크리덴셜·리전은 기준 프로필(OCI_SH_GPTOSS)에서 복사한다 — 코드에 OCID 를 적지 않는다.

2026-11-30 실측(샘플 6문항, showsql → 실행):
  그래프·안내문 없음 — Llama 3.3 1/6 · gpt-oss-120b 1~2/6 · Cohere Command A 0/6 이 의미상 정답.
    "VM" 이 RESOURCE_TYPE='Instance' 인 줄 모르고, 리소스 이름을 프로젝트 이름으로 찾고, REL_TYPE 을 거르지 않고,
    RESOURCE·LEVEL 같은 예약어를 그래프 변수로 써서 ORA-40957(missing variable name) 이 났다.
  그래프·안내문 붙임 — gpt-oss-120b 6/6 실행, 5/6 정답(Llama 4/6 실행).  표 — gpt-oss-120b 6/6 실행, 5/6 정답.
  → 그래프에는 주석 같은 설명이 붙지 않는다. 안내문(GRAPH_HINT)을 질문 뒤에 붙여 보내고, 화면에 그대로 보여 준다.
    AI_QUERY_LOG 에는 질문만 남긴다(source='ENV').

실행: showsql 로 문장만 받고 앱이 실행한다 — 결과를 가리려면(시연 모드) 앱이 행을 받아야 한다.
SELECT·WITH 한 문장, ENV_* 테이블·그래프와 허용한 함수만, 읽기 전용 · 60초 · 200건까지. 거름망은 check_sql(토큰 검사) — 표 프로필에는 enforce_object_list 도 건다.
그래프 프로필에 enforce_object_list=true 를 걸면 Select AI 가 모든 질문을 거부한다("…with the restriction of enforcing
the use of object list", 2026-11-30 실측 10/10) — 그래프 이름을 목록과 대조하지 못하는 듯하다. 그래서 그래프 쪽은 걸지 않는다.
"""
from __future__ import annotations

import json
import logging
import re
import time
from contextlib import asynccontextmanager

from app import envgraph as eg
from app import select_ai, sqlsafe
from app.database import connect_standalone
from app.di_nlsql import _FROM_END, _FUNCTIONS, _KEYWORDS, _NOT_ALIAS, _Refused, _Statement
from app.redact import redact

logger = logging.getLogger(__name__)

MODES = ("pgq", "sql")
TABLES = ("ENV_RUN", "ENV_PROJECT", "ENV_RESOURCE", "ENV_RELATION", "ENV_CHANGE", "ENV_FINDING")
BASE_PREFER = ("OCI_SH_GPTOSS", "OCI_SH_PROFILE")
_COPY = ("provider", "credential_name", "region", "oci_compartment_id", "oci_endpoint_id", "oci_apiformat", "provider_endpoint", "model")
MAX_ROWS = 200
MAX_TOKENS = 8192
TIMEOUT_MS = 60_000            # 생성된 문장 실행의 제한 시간 — 풀 접속에는 제한이 없어 풀 밖 접속을 쓴다
MAX_QUESTION = 400
MAX_CUSTOM_SQL = 8000          # JOIN · MATCH 비교의 직접 입력 — 문장 하나의 길이

GRAPH_HINT = """

[그래프 안내 — SQL/PGQ(GRAPH_TABLE … MATCH)로 답한다]
- 정점 OCI_RESOURCE: OCID, RESOURCE_TYPE, DISPLAY_NAME(리소스 이름), COMPARTMENT, LIFECYCLE_STATE, PROJECT_KEY, MANAGED_BY, IS_RUNNING(BOOLEAN)
- 정점 PROJECT: PROJECT_KEY(예: 'ai-lab'), NAME(한글 표시 이름). 간선 BELONGS_TO: 리소스 → 프로젝트
- 간선 RELATES: 리소스 → 리소스. REL_TYPE 마다 화살표 방향이 정해져 있다
  USES 쓰는 쪽 → 쓰이는 쪽 / ACL_ALLOWS 접속을 허용하는 DB → 허용받는 리소스 / GRANTS_ACCESS 정책 → 대상 / MANAGED_BY 리소스 → 관리하는 스택
  IN_SUBNET·IN_VCN·IN_VAULT 들어 있는 것 → 담은 것 / PROTECTED_BY 보호받는 것 → 보안 목록·NSG / ATTACHED_TO 붙은 것 → 본체 / IN_COMPARTMENT 리소스 → 컴파트먼트
- 관계를 물을 때는 IN_COMPARTMENT 를 뺀다(모든 리소스가 컴파트먼트로 이어져 답이 흐려진다)
- VM 은 RESOURCE_TYPE = 'Instance', DB 는 'AutonomousDatabase', 서브넷 'Subnet', VCN 'Vcn'
- 프로젝트는 PROJECT_KEY 로, 리소스는 DISPLAY_NAME 으로 찾는다
- "A 가 기대는 것" = A 에서 나가는 RELATES, "A 에 기대는 것·A 를 지우면 영향받는 것" = A 로 들어오는 RELATES 를 거슬러 간다
- 여러 단계 예 — "X 를 지우면 3단계 안에서 영향받는 것": MATCH (b IS OCI_RESOURCE) -[e IS RELATES WHERE e.REL_TYPE <> 'IN_COMPARTMENT']->{1,3} (a IS OCI_RESOURCE) WHERE a.DISPLAY_NAME = 'X' 의 b (DISTINCT)
- 변수 이름은 a, b, e 처럼 짧게 — RESOURCE·LEVEL·PROJECT 같은 예약어를 변수로 쓰지 않는다. 그래프 이름은 "스키마"."ENV_GRAPH" 처럼 따로 감싼다
- COUNT 같은 집계는 GRAPH_TABLE 밖에서 한다"""

TABLE_HINT = """

[표 안내 — Oracle SQL 로 답한다]
- 리소스 ENV_RESOURCE(DISPLAY_NAME 이 이름), 관계 ENV_RELATION(SRC_OCID → DST_OCID, REL_TYPE), 프로젝트 ENV_PROJECT(PROJECT_KEY 로 찾는다)
- VM 은 RESOURCE_TYPE = 'Instance', DB 는 'AutonomousDatabase'. IaC 미관리(코드 밖 · 수작업) 리소스는 MANAGED_BY = 'manual'
- 점검 결과는 ENV_FINDING.RULE_KEY: EXPIRED(기한 지남), NO_PURPOSE(Purpose 없음), UNMANAGED(코드 밖), CROSS_PROJECT(다른 프로젝트 설정), RUNNING_COST(가동 비용), DRIFT(코드와 다름) — 기한·용도는 태그를 직접 읽지 말고 이 표를 쓴다
- 변경 이력은 ENV_CHANGE(RUN_ID 가 클수록 최근, CHANGE_TYPE = CREATED·UPDATED·DELETED) — 지워진 리소스는 ENV_RESOURCE 에 없으니 ENV_CHANGE 를 기준으로 LEFT JOIN 한다"""

HINTS = {"pgq": GRAPH_HINT, "sql": TABLE_HINT}


# ── 이름·안내 ────────────────────────────────────────────────────

def profile_name(source: str, mode: str) -> str:
    if source not in ("sample", "real") or mode not in MODES:
        raise eg.EnvError(f"잘못된 출처·방식: {source}/{mode}")
    return f"ENV_{source.upper()}_{mode.upper()}"


_DIGIT_BATCHIM = set("013678")      # 영·일·삼·육·칠·팔


def _has_batchim(word: str) -> bool:
    ch = (word or "").rstrip()[-1:] or "a"
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    if ch.isdigit():
        return ch in _DIGIT_BATCHIM
    return ch.lower() not in "aeiouy"      # 영문은 자음으로 끝나면 받침처럼 읽는다(main → 메인, web → 웹)


def josa(word: str, with_batchim: str, without: str) -> str:
    """예시 질문의 조사 — 리소스 이름이 데이터에서 오므로 을/를·이/가 를 골라 붙인다."""
    return with_batchim if _has_batchim(word) else without


# ── 생성된 문장 거르기 ───────────────────────────────────────────

_SQL_START = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
# 사전 뷰는 이름까지 맞춰 막는다 — `(?:DBA|ALL|USER)_\w+` 로 넓게 막았더니 LLM 이 지은 그래프 변수 `user_res` 가 걸렸다(2026-11-30, 20회 중 1회).
# 아래 토큰 검사(_EnvStatement)의 바깥쪽 한 겹이다.
_FORBIDDEN = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|GRANT|REVOKE|TRUNCATE|BEGIN|DECLARE|EXECUTE|CALL)\b"
    r"|\bFOR\s+UPDATE\b|\bG?V\$|\bSYS\.|\bUTL_|\bDBMS_"
    r"|\b(?:DBA|CDB|ALL|USER)_(?:USERS|TABLES|TAB_\w+|OBJECTS|SOURCE|VIEWS|CREDENTIALS|CLOUD_\w+|ROLE_PRIVS|SYS_PRIVS|DB_LINKS|SCHEDULER_\w+|ERRORS|SEGMENTS)\b",
    re.IGNORECASE)

GRAPH = "ENV_GRAPH"
# 괄호 앞에 올 수 있는 것 — SQL/PGQ 의 낱말과 조회에 쓰는 함수. 여기 없는 함수(HTTPURITYPE · SYS_CONTEXT · 패키지 함수)는 실행하지 않는다
_PGQ_WORDS = frozenset("IS GRAPH_TABLE MATCH COLUMNS SHORTEST CHEAPEST PATH VERTEX EDGE ROW KEEP WITHIN".split())
_EXTRA_FUNCTIONS = frozenset("""JSON_VALUE JSON_QUERY JSON_EXISTS JSON_SERIALIZE JSON_OBJECT JSON_ARRAY JSON_ARRAYAGG ANY_VALUE FIRST_VALUE LAST_VALUE NTILE MEDIAN STDDEV VARIANCE
    APPROX_COUNT_DISTINCT LAST_DAY MONTHS_BETWEEN NEXT_DAY NUMTODSINTERVAL NUMTOYMINTERVAL SYS_EXTRACT_UTC FROM_TZ TO_TIMESTAMP TO_TIMESTAMP_TZ TO_DSINTERVAL TIMESTAMP DAY INTERVAL
    EDGE_ID VERTEX_ID EDGE_EQUAL VERTEX_EQUAL MATCHNUM ELEMENT_NUMBER PATH_NAME BINDING_COUNT PROPERTY_EXISTS""".split())


def extract_sql(text: str | None) -> str | None:
    """showsql 결과 → 실행할 문장. 실패하면 Select AI 가 'Sorry, unfortunately…' 로 시작하는 설명을 준다(그때는 None)."""
    t = (text or "").strip()
    return t.rstrip(";").strip() if _SQL_START.match(t) else None


class _EnvStatement(_Statement):
    """`di_nlsql` 의 문장 읽기에 GRAPH_TABLE 을 더하고, 테이블 · 함수의 허용 목록을 ENV_* 로 바꾼 것. 주석과 글 안의 낱말은 보지 않는다.

    허용 목록은 클래스 속성이다 — 다른 그래프의 질문(`app/pgxask.py`)은 이 둘만 바꾼 하위 클래스를 쓴다.
    """
    allowed_tables: tuple[str, ...] = TABLES
    allowed_graphs: tuple[str, ...] = (GRAPH,)

    def __init__(self, sql: str, owner: str | None):
        super().__init__(sql)
        self.owner = owner.upper() if owner else None
        self.used = False                          # ENV_* 를 읽는 자리가 있었나
        self.variables: set[str] = set()           # MATCH 의 정점 · 간선 변수

    def calls(self, defined: list[tuple[str, int, int]]) -> None:
        names = {n for n, _, _ in defined}
        for i in range(len(self.toks)):
            if not (self.named(i) and self.sign(i + 1, "(")) or (self.sign(i + 2, "+") and self.sign(i + 3, ")")):
                continue
            kind, v = self.toks[i]
            if self.sign(i - 1, "."):
                ok, v = False, f"{self.toks[i - 2][1]}.{v}"
            else:
                ok = kind == "word" and (v in _FUNCTIONS or v in _EXTRA_FUNCTIONS or v in _KEYWORDS or v in _PGQ_WORDS) \
                    or (v in names and self.word(self.close[i + 1] + 1, "AS"))
            if not ok:
                raise _Refused(f"허용하지 않는 함수입니다: {v}")

    def _env_object(self, parts: list[str], names: tuple[str, ...]) -> bool:
        if len(parts) == 1:
            return parts[0] in names
        return len(parts) == 2 and parts[1] in names and (self.owner is None or parts[0] == self.owner)

    def _name(self, i: int) -> tuple[list[str], int]:
        parts: list[str] = []
        while self.named(i):
            parts.append(self.toks[i][1])
            self.tables.add(i)
            i += 1
            if not self.sign(i, "."):
                break
            i += 1
        return parts, i

    def _graph(self, i: int) -> int:
        """GRAPH_TABLE ( 그래프 MATCH … ) — i = GRAPH_TABLE 자리. 그래프 이름을 보고 변수를 모은 뒤 닫는 괄호 다음 자리를 돌려준다."""
        end = self.close[i + 1]
        parts, after = self._name(i + 2)
        if not (self._env_object(parts, self.allowed_graphs) and self.word(after, "MATCH")):
            raise _Refused(f"허용하지 않는 그래프입니다: {'.'.join(parts) or '?'}")
        self.used = True
        for k in range(after, end):
            if (self.sign(k, "(") or self.sign(k, "[")) and self.named(k + 1) \
                    and (self.word(k + 2, "IS", "WHERE") or self.sign(k + 2, ")") or self.sign(k + 2, "]")):
                self.variables.add(self.toks[k + 1][1])
        return end + 1

    def _refs(self, i: int):
        """FROM 절에 적힌 테이블 이름 — (자리, 이름의 조각들). GRAPH_TABLE 은 여기서 확인한다."""
        want = True
        while i < len(self.toks) and not self.sign(i, ")"):
            if not want:
                if self.toks[i][0] == "word" and self.toks[i][1] in _FROM_END:
                    return
                want = self.sign(i, ",") or self.word(i, "JOIN", "APPLY")
                i = self.close[i] + 1 if self.sign(i, "(") else i + 1
                continue
            if self.word(i, "LATERAL"):
                i += 1
                continue
            if self.word(i, "GRAPH_TABLE") and self.sign(i + 1, "("):
                i = self._graph(i)
            elif self.sign(i, "("):
                if not self.word(i + 1, "SELECT", "WITH"):
                    yield from self._refs(i + 1)
                i = self.close[i] + 1
            else:
                at = i
                parts, i = self._name(i)
                if not parts or self.sign(i, "("):
                    raise _Refused(f"허용하지 않는 테이블입니다: {'.'.join(parts) or self.toks[at][1]}")
                yield at, parts
            want = False
            if self.word(i, "AS"):
                i += 1
            if self.named(i) and not (self.toks[i][0] == "word" and self.toks[i][1] in _NOT_ALIAS):
                self.aliases.add(self.toks[i][1])
                i += 1

    def check_tables(self, defined: list[tuple[str, int, int]]) -> None:
        for i in range(len(self.toks)):
            if not self.word(i, "FROM") or self.word(i - 1, "DISTINCT") and self.word(i - 2, "IS", "NOT"):
                continue
            if self.word(self.inside[i] - 1, "EXTRACT", "TRIM") and not self.word(self.inside[i] + 1, "SELECT", "WITH"):
                continue
            for at, parts in self._refs(i + 1):
                if self._env_object(parts, self.allowed_tables):
                    self.used = True
                elif not (len(parts) == 1 and (parts[0] == "DUAL" or any(n == parts[0] and a <= at < z for n, a, z in defined))):
                    raise _Refused(f"허용하지 않는 테이블입니다: {'.'.join(parts)}")

    def prefixes(self, defined: list[tuple[str, int, int]]) -> None:
        """점 앞의 이름은 테이블 · 별칭 · 그래프 변수다 — 괄호 없이 부르는 패키지 함수(p.f)를 가려낸다."""
        known = {*self.allowed_tables, "DUAL", *self.aliases, *self.variables, *(n for n, _, _ in defined)}
        for i in range(len(self.toks)):
            if i in self.tables or not (self.named(i) and self.sign(i + 1, ".")) or self.sign(i - 1, "."):
                continue
            v = self.toks[i][1]
            qualified = (self.owner is None or v == self.owner) and self.named(i + 2) and self.toks[i + 2][1] in self.allowed_tables
            if v not in known and not qualified:
                raise _Refused(f"허용하지 않는 이름입니다: {v}")


def check_statement(sql: str, make, unused: str) -> str | None:
    """`check_sql` 의 몸통 — make(문장) = 허용 목록을 가진 `_EnvStatement`(또는 그 하위 클래스), unused = 허용한 객체를 하나도 읽지 않을 때의 말."""
    s = (sql or "").strip().rstrip(";").strip()
    if not _SQL_START.match(s):
        return "SELECT·WITH 로 시작하는 문장만 실행합니다."
    st = make(s)
    if any(t == ("sign", ";") for t in st.toks):
        return "한 문장만 실행합니다."
    m = _FORBIDDEN.search(s)
    if m:
        return f"허용하지 않는 구문이 있어 실행하지 않았습니다: {m.group(0)}"
    try:
        st.words()
        st.brackets()
        defined = st.defined()
        st.calls(defined)
        st.check_tables(defined)
        st.prefixes(defined)
    except _Refused as e:
        return str(e)
    if not st.used:
        return unused
    return None


def check_sql(sql: str, owner: str | None = None) -> str | None:
    """앱이 실행해도 되는 문장인지 — 안 되면 그 이유. 주석과 글을 걷은 토큰으로, FROM 절의 객체가 ENV_* 테이블 · ENV_GRAPH 뿐인지 본다.

    owner = 그 출처의 테이블이 있는 스키마(스키마를 적은 이름은 이것만 — 샘플 질문이 실제 환경 테이블을 가림 없이 읽지 않게).
    """
    return check_statement(sql, lambda s: _EnvStatement(s, owner), "환경 테이블·그래프(ENV_*)를 읽지 않는 문장은 실행하지 않습니다.")


# 가림은 결과의 글에서 OCID · IP · 이메일의 모양을 찾는다 — 사람이 직접 쓰는 문장이 값을 자르거나 바꾸면 그 모양이 사라진다.
# 가림 상태의 직접 입력에서는 그런 함수와 || 를 받지 않는다(대소문자를 바꾸는 것은 가림이 따라간다).
_RESHAPE = frozenset("SUBSTR REPLACE TRANSLATE LPAD RPAD TRIM LTRIM RTRIM CONCAT CHR ASCII REGEXP_SUBSTR REGEXP_REPLACE CAST LISTAGG".split())


def check_custom(sql: str, owner: str, mask: bool) -> str | None:
    """직접 쓴 문장 — `check_sql` 을 그대로 통과해야 하고, 가림 상태면 값을 바꾸는 구문이 없어야 한다."""
    why = check_sql(sql, owner)
    if why or not mask:
        return why
    st = _EnvStatement(sql, owner)
    for i, (kind, v) in enumerate(st.toks):
        if kind in ("word", "quoted") and v in _RESHAPE and st.sign(i + 1, "("):
            return f"가림 상태에서는 값을 자르거나 바꾸는 함수를 실행하지 않습니다: {v}"
        if st.sign(i, "|") and st.sign(i + 1, "|"):
            return "가림 상태에서는 문자열을 잇는 || 를 실행하지 않습니다."
    return None


# ── 프로필 ──────────────────────────────────────────────────────

async def _existing(pool) -> dict[str, str]:
    _, rows, _ = await eg._fetch(pool, "SELECT profile_name, status FROM user_cloud_ai_profiles WHERE profile_name LIKE 'ENV\\_%' ESCAPE '\\'")
    return {r["PROFILE_NAME"]: r["STATUS"] for r in rows}


async def _base_profile(pool) -> str | None:
    _, rows, _ = await eg._fetch(pool, "SELECT profile_name FROM user_cloud_ai_profiles WHERE UPPER(status) = 'ENABLED'")
    names = {r["PROFILE_NAME"] for r in rows}
    return next((n for n in BASE_PREFER if n in names), None)


async def _owner(pool, source: str) -> str:
    if source == "sample":
        return (await select_ai.get_current_schema(pool)).upper()
    s = eg.real_schema()
    if not s:
        raise eg.EnvError("실제 환경이 꺼져 있습니다 — 설정 ENV_SCHEMA 가 비어 있습니다.")
    return s.upper()


async def _pick(pool, sql: str) -> str | None:
    """예시 질문에 넣을 이름 — 가림을 거쳐도 그대로인 것만(이름에 OCID·IP 가 든 리소스가 있다)."""
    try:
        _, rows, _ = await eg._fetch(pool, sql)
    except Exception as e:
        logger.warning("env ask 예시 고르기 실패: %s", redact(str(e)).splitlines()[0])
        return None
    for r in rows:
        v = r.get("N")
        if v and eg.mask_text(v) == v:
            return v
    return None


async def examples(pool, source: str) -> list[dict]:
    """예시 질문 — 리소스 이름은 데이터에서 고른다(이름을 코드에 적으면 수집이 바뀔 때 틀린 예시가 된다)."""
    t = eg.prefix(source)
    out = [{"mode": "pgq", "q": "지금 켜져 있는 VM 은?"}]
    used = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.dst_ocid
WHERE e.rel_type = 'USES' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if used:
        out.append({"mode": "pgq", "q": f"{used} {josa(used, '을', '를')} 쓰는 리소스는?"})
    acl = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.src_ocid
WHERE e.rel_type = 'ACL_ALLOWS' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if acl:
        out.append({"mode": "pgq", "q": f"{acl} {josa(acl, '이', '가')} 접속을 허용한 리소스는?"})
    vcn = await _pick(pool, f"""SELECT r.display_name AS n FROM {t}env_relation e JOIN {t}env_resource r ON r.ocid = e.dst_ocid
WHERE r.resource_type = 'Vcn' AND e.rel_type <> 'IN_COMPARTMENT' GROUP BY r.display_name ORDER BY COUNT(*) DESC, r.display_name FETCH FIRST 5 ROWS ONLY""")
    if vcn:
        out.append({"mode": "pgq", "q": f"{vcn} {josa(vcn, '을', '를')} 삭제하면 3단계 안에서 영향받는 리소스는?"})
    proj = await _pick(pool, f"""SELECT a.project_key AS n FROM {t}env_relation e
JOIN {t}env_resource a ON a.ocid = e.src_ocid JOIN {t}env_resource b ON b.ocid = e.dst_ocid
WHERE e.rel_type IN ('USES', 'ACL_ALLOWS', 'GRANTS_ACCESS', 'MANAGED_BY', 'IN_SUBNET', 'IN_VAULT') AND a.project_key <> b.project_key
  AND a.project_key NOT IN ('system', 'unclassified') AND b.project_key NOT IN ('system', 'unclassified')
GROUP BY a.project_key ORDER BY COUNT(*) DESC, a.project_key FETCH FIRST 5 ROWS ONLY""")
    if proj:
        out.append({"mode": "pgq", "q": f"{proj} 프로젝트 리소스가 기대는 다른 프로젝트의 리소스는?"})
    out += [
        {"mode": "sql", "q": "프로젝트별 리소스 수와 켜져 있는 수는?"},
        {"mode": "sql", "q": "기한이 지난 리소스와 그 프로젝트는?"},
        {"mode": "sql", "q": "IaC 미관리(수작업) 리소스를 프로젝트별로 세어 줘"},
        {"mode": "sql", "q": "가장 최근 수집에서 신규 · 변경 · 삭제된 리소스는?"},
    ]
    return out


async def meta(pool, source: str) -> dict:
    eg.prefix(source)
    have = await _existing(pool)
    profiles = [{"mode": m, "name": profile_name(source, m), "exists": profile_name(source, m) in have,
                 "status": have.get(profile_name(source, m))} for m in MODES]
    model = None
    if profiles[0]["exists"]:
        model = await select_ai.profile_model(pool, profiles[0]["name"])
    return {
        "source": source, "profiles": profiles, "ready": all(p["exists"] for p in profiles),
        "base_profile": await _base_profile(pool), "model": model,
        "hints": {m: HINTS[m].strip() for m in MODES}, "examples": await examples(pool, source),
        "max_rows": MAX_ROWS,
    }


async def setup(pool, source: str, recreate: bool = False) -> dict:
    """질문용 프로필 두 개(그래프·표)를 만든다. 모델·크리덴셜·리전은 기준 프로필에서 복사한다."""
    owner = await _owner(pool, source)
    base = await _base_profile(pool)
    if not base:
        raise eg.EnvError(f"기준 프로필({' · '.join(BASE_PREFER)})이 없습니다 — NL2SQL 탭의 프로필이 먼저입니다.")
    _, rows, _ = await eg._fetch(pool, """SELECT attribute_name, DBMS_LOB.SUBSTR(attribute_value, 4000, 1) AS v
FROM user_cloud_ai_profile_attributes WHERE profile_name = :p""", {"p": base})
    copied = {r["ATTRIBUTE_NAME"]: r["V"] for r in rows if r["ATTRIBUTE_NAME"] in _COPY and r["V"]}
    have = await _existing(pool)
    created, shown = [], []
    for mode in MODES:
        name = profile_name(source, mode)
        if name in have and not recreate:
            continue
        objects = [{"owner": owner, "name": "ENV_GRAPH"}] if mode == "pgq" else [{"owner": owner, "name": t} for t in TABLES]
        # max_tokens: gpt-oss-120b 는 추론에 토큰을 쓴다 — 기본 2048 이면 여러 단계 질문에서 "output token limit being reached"(2026-11-30 실측 2/4)
        attrs = {**copied, "object_list": objects, "comments": "true", "max_tokens": MAX_TOKENS}
        if mode == "sql":
            attrs["enforce_object_list"] = "true"      # 그래프 쪽에 걸면 전부 거부된다(위 설명)
        async with pool.acquire() as conn:
            async with conn.cursor() as cur:
                if name in have:
                    await cur.execute("BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", {"p": name})
                await cur.execute("BEGIN DBMS_CLOUD_AI.CREATE_PROFILE(profile_name => :p, attributes => :a); END;",
                                  {"p": name, "a": json.dumps(attrs)})
        created.append(name)
        shown.append(f"BEGIN\n  DBMS_CLOUD_AI.CREATE_PROFILE(\n    profile_name => '{name}',\n"
                     f"    attributes   => '{json.dumps(attrs, ensure_ascii=False, indent=2)}');\nEND;")
    for mode in MODES:      # 다시 만들면 모델이 바뀌었을 수 있다
        select_ai._PROFILE_MODEL_CACHE.pop(profile_name(source, mode), None)
    msg = f"{' · '.join(created)} 를 만들었습니다 (기준 프로필 {base} 의 모델)" if created else "질문용 프로필이 이미 있습니다."
    # 화면에 보여 줄 PL/SQL — 크리덴셜·컴파트먼트 OCID 는 가린다(실행한 것은 가리지 않은 값)
    return {"created": created, "message": msg, "base_profile": base, "sql_executed": eg.mask_text("\n\n".join(shown)) or None}


# ── 묻기 ────────────────────────────────────────────────────────

def _cell(v):
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    return v


@asynccontextmanager
async def _connection():
    """문장을 실행할 풀 밖 접속(제한 시간 60초). 쓰고 닫는다 — 세션에 건 설정이 풀에 남지 않는다."""
    conn = await connect_standalone(call_timeout_ms=TIMEOUT_MS)
    try:
        yield conn
    finally:
        try:                       # 읽기 전용이라 되돌릴 것은 없다 — 시간 초과로 끊긴 접속의 뒤처리가 원래 오류를 덮지 않게
            await conn.close()
        except Exception as e:
            logger.warning("env 접속 닫기 실패: %s", redact(str(e)).splitlines()[0])


async def _read(conn, sql: str) -> tuple[list[str], list[dict], bool]:
    """읽기 전용 트랜잭션으로 실행, 200건까지. 같은 이름의 열이 둘이면 뒤에 _2 를 붙인다(dict 로 바꾸면서 열이 사라지지 않게)."""
    async with conn.cursor() as cur:
        await cur.execute("SET TRANSACTION READ ONLY")
        await cur.execute(sql)
        cols: list[str] = []
        for c in cur.description:
            name, i = c[0], 2
            while name in cols:
                name, i = f"{c[0]}_{i}", i + 1
            cols.append(name)
        raw = await cur.fetchmany(MAX_ROWS + 1)
        rows = []
        for r in raw[:MAX_ROWS]:
            vals = [await v.read() if hasattr(v, "read") else v for v in r]
            rows.append({c: _cell(v) for c, v in zip(cols, vals, strict=True)})
    return cols, rows, len(raw) > MAX_ROWS


async def _execute(sql: str) -> tuple[list[str], list[dict], bool, int]:
    """생성된 문장 실행 — 결과와 소요 시간(ms)."""
    t0 = time.time()
    async with _connection() as conn:
        cols, rows, truncated = await _read(conn, sql)
    return cols, rows, truncated, int((time.time() - t0) * 1000)


def _run_error(e: Exception) -> str:
    msg = redact(str(e)).splitlines()[0]
    return f"실행 제한 시간 초과({TIMEOUT_MS // 1000}초)" if "DPY-4024" in msg else msg


# ── JOIN · MATCH 비교 — 직접 입력 ─────────────────────────────────

_SIDE_LABEL = {"sql": "관계형 SQL", "pgq": "SQL/PGQ"}


async def compare_custom(pool, source: str, sql: str, pgq: str, mask: bool) -> dict:
    """직접 쓴 문장을 실행한다(채운 쪽만). 응답은 `eg.compare` 와 같은 평면 구조. 이력(AI_QUERY_LOG)에는 남기지 않는다.

    문장에는 스키마를 적지 않는다 — 접속의 CURRENT_SCHEMA 를 출처의 스키마로 바꿔, 검사를 통과한 원문 그대로 실행한다.
    하나라도 거부되면 어느 쪽도 실행하지 않는다.
    """
    eg.prefix(source)
    texts = {side: t.strip().rstrip(";").strip() for side, t in (("sql", sql), ("pgq", pgq)) if (t or "").strip()}
    if not texts:
        raise eg.EnvError("실행할 문장을 입력하세요.")
    m = eg.mask_text if mask else (lambda x: x)
    owner = sqlsafe.ident(await _owner(pool, source), "스키마 이름")
    for side, text in texts.items():
        if len(text) > MAX_CUSTOM_SQL:
            raise eg.EnvError(f"{_SIDE_LABEL[side]}: 문장은 {MAX_CUSTOM_SQL}자까지입니다.")
        why = check_custom(text, owner, mask)
        if why:
            raise eg.EnvError(m(f"{_SIDE_LABEL[side]}: {why}"))
    out: dict = {"label": "직접 입력", "why": "", "source": source, "custom": True, "masked": mask}
    for side, text in texts.items():
        out[f"{side}_query"] = m(text)
        async with _connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(f"ALTER SESSION SET CURRENT_SCHEMA = {owner}")
            t0 = time.time()
            try:
                cols, rows, truncated = await _read(conn, text)
            except Exception as e:
                msg = _run_error(e)
                logger.warning("env 직접 입력 %s 실행 실패: %s", side, m(msg))
                out[f"{side}_error"] = m(msg)
                continue
            out[f"{side}_elapsed"] = int((time.time() - t0) * 1000)
            out[f"{side}_columns"] = [m(c) for c in cols]
            out[f"{side}_data"] = [eg.mask_any(r) for r in rows] if mask else rows
            out[f"{side}_truncated"] = truncated
            try:
                await conn.rollback()                  # 읽기 전용 트랜잭션을 끝낸다 — EXPLAIN PLAN 은 PLAN_TABLE 에 쓴다
                out[f"{side}_plan"] = m(await eg.explain_on(conn, text))
            except Exception as e:
                msg = _run_error(e)
                logger.warning("env 직접 입력 %s 실행계획 실패: %s", side, m(msg))
                out[f"{side}_plan_error"] = m(msg)
    return out


async def ask(pool, source: str, mode: str, question: str, mask: bool, use_hint: bool = True) -> dict:
    q = (question or "").strip()
    if not q:
        raise eg.EnvError("질문을 입력하세요.")
    if len(q) > MAX_QUESTION:
        raise eg.EnvError(f"질문은 {MAX_QUESTION}자까지입니다.")
    eg.prefix(source)
    name = profile_name(source, mode)
    if name not in await _existing(pool):
        raise eg.EnvError(f"질문용 프로필 {name} 이 없습니다 — [질문용 프로필 만들기] 를 먼저 누르세요.")
    hint = HINTS[mode] if use_hint else ""
    r = await select_ai.run_select_ai(pool, q + hint, "showsql", name, source="ENV", log_question=q)
    m = eg.mask_text if mask else (lambda x: x)
    out = {"source": source, "mode": mode, "question": q, "profile": name, "model": r.get("model"), "hint_used": bool(hint),
           "gen_ms": r.get("elapsed_ms"), "log_id": r.get("log_id"), "masked": mask}
    if r.get("error"):
        return {**out, "stage": "generate", "error": m(redact(str(r["error"])))}
    text = (r.get("result") or "").strip()
    sql = extract_sql(text)
    if not sql:
        return {**out, "stage": "generate", "error": m(text) or "Select AI 가 문장을 만들지 못했습니다."}
    out["sql"] = m(sql)      # 화면용 — 질문에 OCID 를 넣으면 문장에도 실린다. 실행은 가리지 않은 문장으로
    why = check_sql(sql, await _owner(pool, source))
    if why:
        return {**out, "stage": "check", "error": m(why)}
    try:
        cols, rows, truncated, run_ms = await _execute(sql)
    except Exception as e:
        msg = _run_error(e)
        logger.warning("env ask 실행 실패(%s): %s", name, msg)
        return {**out, "stage": "run", "error": m(msg)}
    if mask:
        rows = [eg.mask_any(row) for row in rows]
    return {**out, "stage": "done", "columns": cols, "data": rows, "row_count": len(rows), "truncated": truncated, "run_ms": run_ms}
