"""문서 변경 영향도 분석 — 「Select AI」 방식의 SQL. Select AI 가 만들고(`DBMS_CLOUD_AI.GENERATE`, showsql) 앱이 실행한다. 설계 `docs/design/10` 10.1.

  NlSql.make   질문 → SQL. 질문 원문만 준다 — 테이블, 주석, 업무 용어는 프로필에 등록되어 있다(`di_select_ai`)
  NlSql.context 그 프로필에 등록된 것과, 이 질문에 DB 가 조립한 프롬프트(showprompt). LLM 을 부르지 않는다
  NlSql.run    SQL → 리턴 결과. 읽기 전용 트랜잭션으로 실행하고, 행마다 어느 조항인지(CLAUSE_ID → 그래프의 이름) 붙인다
  check        실행해도 되는 문장인가 — SELECT · WITH 한 문장, 프로필의 테이블과 허용 목록의 함수만
  terms        LIKE 의 검색어 — 어느 행이 어느 검색어로 걸렸는지 화면에 보인다

LLM 이 만든 문장을 실행하므로 앱 계정의 권한에 기대지 않는다: 문장을 검사하고, `SET TRANSACTION READ ONLY` 안에서 실행하고, 되돌린다.
"""
from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app import di_select_ai as S
from app import di_store as T
from app.redact import redact

logger = logging.getLogger(__name__)

TABLES = S.TABLES
FETCH = 600                      # 가져올 행의 한도

# 문장을 낱말로 나눈다 — Oracle 이 읽는 차례 그대로(글, 주석, 따옴표 이름 안의 글자는 문장이 아니다)
_TOKEN = re.compile(r"""(?P<space>\s+|/\*.*?\*/|--[^\n]*)|(?P<q>N?Q')|(?P<text>N?'(?:[^']|'')*')|(?P<quoted>"[^"]+")|(?P<word>[^\W\d][\w$\#]*)|(?P<number>\d+(?:\.\d+)?)|(?P<sign>.)""",
                    re.X | re.S | re.I)
_FORBIDDEN = frozenset("INSERT UPDATE DELETE MERGE DROP ALTER CREATE GRANT REVOKE TRUNCATE BEGIN DECLARE EXECUTE CALL FUNCTION PROCEDURE PACKAGE PRAGMA INTO LOCK MODEL WINDOW QUALIFY".split())
# 괄호 앞에 올 수 있는 것 — 함수는 여기 적은 것만 쓴다(글자와 숫자를 다루는 것. 밖으로 나가거나 다른 것을 읽는 함수가 없다)
_FUNCTIONS = frozenset("""UPPER LOWER INITCAP TRIM LTRIM RTRIM LPAD RPAD SUBSTR INSTR LENGTH REPLACE TRANSLATE CONCAT CHR ASCII NVL NVL2 COALESCE NULLIF DECODE GREATEST LEAST
    TO_CHAR TO_NUMBER TO_DATE TO_CLOB CAST COUNT SUM MIN MAX AVG LISTAGG ROW_NUMBER RANK DENSE_RANK LAG LEAD ROUND TRUNC MOD ABS CEIL FLOOR SIGN EXTRACT ADD_MONTHS
    REGEXP_LIKE REGEXP_INSTR REGEXP_SUBSTR REGEXP_REPLACE REGEXP_COUNT VARCHAR2 NVARCHAR2 CHAR NUMBER""".split())
_PACKAGED = frozenset({"DBMS_LOB.INSTR", "DBMS_LOB.SUBSTR", "DBMS_LOB.GETLENGTH"})
_KEYWORDS = frozenset("""SELECT FROM JOIN APPLY LATERAL WHERE AND OR NOT IN EXISTS ANY ALL SOME ON USING AS BY HAVING WHEN THEN ELSE CASE UNION INTERSECT MINUS EXCEPT LIKE BETWEEN
    OVER DISTINCT GROUP SETS ROLLUP CUBE FIRST NEXT""".split())
_FROM_END = frozenset("WHERE GROUP ORDER HAVING CONNECT START UNION INTERSECT MINUS EXCEPT FETCH OFFSET".split())
_NEXT = {"FETCH": ("FIRST", "NEXT"), "EXCEPT": ("SELECT", "WITH", "ALL", "DISTINCT")}      # 예약어가 아니라 별칭으로도 쓰인다 — 뒤가 맞을 때만 FROM 절의 끝으로 본다
_NOT_ALIAS = _FROM_END | frozenset("JOIN APPLY ON USING LEFT RIGHT FULL INNER OUTER CROSS NATURAL PARTITION SAMPLE PIVOT UNPIVOT".split())
_LIKE = re.compile(r"\bLIKE\s+(?:(?:UPPER|LOWER|TRIM)\s*\(\s*)?N?'%?((?:[^']|'')*?)%?'(?!')", re.I)


class SqlError(Exception):
    """화면에 그대로 보여 줄 오류."""


@dataclass
class Rows:
    """SQL 하나의 리턴 결과."""
    columns: list[str]
    rows: list[tuple]
    nodes: list[str] = field(default_factory=list)      # 행마다의 조항(그래프의 이름) — 모르는 번호면 빈칸
    more: bool = False                                  # 한도까지만 가져왔다


def tidy(text: str | None) -> str:
    """showsql 의 답에서 문장만 — 코드 울타리와 끝의 세미콜론을 뗀다."""
    s = re.sub(r"^\s*```\w*\s*|\s*```\s*$", "", (text or "").strip())
    return s.strip().rstrip(";").strip()


class _Refused(Exception):
    """실행할 수 없는 문장 — 까닭."""


class _Statement:
    """문장 하나를 낱말로 나눠 읽은 것. `check` 가 까닭을 찾는 순서대로 부른다."""

    def __init__(self, sql: str):
        self.toks: list[tuple[str, str]] = []
        for m in _TOKEN.finditer(sql):
            if (kind := m.lastgroup) != "space":
                self.toks.append((kind, m.group()[1:-1].upper() if kind == "quoted" else m.group().upper() if kind == "word" else m.group()))
        self.close: dict[int, int] = {}            # 여는 괄호 → 닫는 괄호
        self.inside: list[int] = []                # 낱말마다 그것을 감싼 여는 괄호(-1 = 없음)
        self.tables: set[int] = set()              # 테이블의 이름이 있던 자리
        self.aliases: set[str] = set()

    def sign(self, i: int, v: str) -> bool:
        return 0 <= i < len(self.toks) and self.toks[i] == ("sign", v)

    def word(self, i: int, *words: str) -> bool:
        return 0 <= i < len(self.toks) and self.toks[i][0] == "word" and self.toks[i][1] in words

    def named(self, i: int) -> bool:
        return 0 <= i < len(self.toks) and self.toks[i][0] in ("word", "quoted")

    def words(self) -> None:
        if any(t == ("sign", ";") for t in self.toks):
            raise _Refused("문장이 둘 이상입니다")
        for kind, v in self.toks:
            if kind == "q":
                raise _Refused("허용하지 않는 구문입니다: Q 따옴표")
            if (kind == "sign" and v in "@'\"") or (kind == "word" and v in _FORBIDDEN):
                raise _Refused(f"허용하지 않는 구문입니다: {v}")
        for i, (kind, v) in enumerate(self.toks):
            if kind == "word" and ((v in _NEXT and not self.word(i + 1, *_NEXT[v])) or (v == "OFFSET" and not (i + 1 < len(self.toks) and self.toks[i + 1][0] == "number"))):
                raise _Refused(f"허용하지 않는 구문입니다: {v}")

    def brackets(self) -> None:
        stack: list[int] = []
        for i in range(len(self.toks)):
            if self.sign(i, ")"):
                if not stack:
                    raise _Refused("괄호가 맞지 않습니다")
                self.close[stack.pop()] = i
            self.inside.append(stack[-1] if stack else -1)
            if self.sign(i, "("):
                stack.append(i)
        if stack:
            raise _Refused("괄호가 맞지 않습니다")

    def defined(self) -> list[tuple[str, int, int]]:
        """WITH 로 정한 이름 — (이름, 통하는 자리의 처음과 끝). 하위 질의 안에서 정한 이름은 그 안에서만 통한다."""
        out = []
        for w in range(len(self.toks)):
            if not self.word(w, "WITH"):
                continue
            end, i = self.close.get(self.inside[w], len(self.toks)), w + 1
            while self.named(i):
                k = self.close[i + 1] + 1 if self.sign(i + 1, "(") else i + 1      # 열 이름의 목록
                if not (self.word(k, "AS") and self.sign(k + 1, "(")):
                    break
                out.append((self.toks[i][1], w, end))
                i = self.close[k + 1] + 1
                if not self.sign(i, ","):
                    break
                i += 1
        return out

    def calls(self, defined: list[tuple[str, int, int]]) -> None:
        names = {n for n, _, _ in defined}
        for i in range(len(self.toks)):
            if not (self.named(i) and self.sign(i + 1, "(")) or (self.sign(i + 2, "+") and self.sign(i + 3, ")")):      # c.id (+) = 옛 외부 조인
                continue
            kind, v = self.toks[i]
            if self.sign(i - 1, "."):
                v = f"{self.toks[i - 2][1]}.{v}"
                ok = v in _PACKAGED and not self.sign(i - 3, ".")
            else:
                ok = kind == "word" and (v in _FUNCTIONS or v in _KEYWORDS) or (v in names and self.word(self.close[i + 1] + 1, "AS"))
            if not ok:
                raise _Refused(f"허용하지 않는 함수입니다: {v}")

    def _refs(self, i: int):
        """FROM 절(또는 괄호로 묶은 조인)에 적힌 이름 — (자리, 이름의 조각들). 하위 질의는 그 안의 FROM 이 따로 걸린다."""
        want = True                                # 다음에 올 것이 테이블인가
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
            if self.sign(i, "("):
                if not self.word(i + 1, "SELECT", "WITH"):
                    yield from self._refs(i + 1)
                i = self.close[i] + 1
            else:
                at, parts = i, []
                while self.named(i):
                    parts.append(self.toks[i][1])
                    self.tables.add(i)
                    i += 1
                    if not self.sign(i, "."):
                        break
                    i += 1
                if not parts or self.sign(i, "("):
                    raise _Refused(f"허용하지 않는 테이블입니다: {'.'.join(parts) or self.toks[at][1]}")
                yield at, parts
            want = False
            if self.word(i, "AS"):
                i += 1
            if self.named(i) and not (self.toks[i][0] == "word" and self.toks[i][1] in _NOT_ALIAS):
                self.aliases.add(self.toks[i][1])
                i += 1

    def check_tables(self, owner: str, defined: list[tuple[str, int, int]]) -> None:
        for i in range(len(self.toks)):
            if not self.word(i, "FROM") or self.word(i - 1, "DISTINCT") and self.word(i - 2, "IS", "NOT"):
                continue
            if self.word(self.inside[i] - 1, "EXTRACT", "TRIM") and not self.word(self.inside[i] + 1, "SELECT", "WITH"):
                continue                           # EXTRACT(… FROM …) · TRIM(… FROM …) 은 FROM 절이 아니다(위는 IS DISTINCT FROM)
            for at, parts in self._refs(i + 1):
                if len(parts) == 1:
                    ok = parts[0] in (*TABLES, "DUAL") or any(n == parts[0] and a <= at < z for n, a, z in defined)
                else:
                    ok = len(parts) == 2 and parts[0] == owner.upper() and parts[1] in TABLES
                if not ok:
                    raise _Refused(f"허용하지 않는 테이블입니다: {'.'.join(parts)}")

    def prefixes(self, owner: str, defined: list[tuple[str, int, int]]) -> None:
        """점 앞의 이름은 테이블이거나 그 별칭이다 — 괄호 없이 부르는 패키지 함수(p.f)를 가려낸다."""
        known = {*TABLES, "DUAL", *self.aliases, *(n for n, _, _ in defined)}
        for i in range(len(self.toks)):
            if i in self.tables or not (self.named(i) and self.sign(i + 1, ".")) or self.sign(i - 1, "."):
                continue
            v = self.toks[i][1]
            if v not in known and not (v == owner.upper() and self.named(i + 2) and self.toks[i + 2][1] in TABLES) \
                    and not (self.named(i + 2) and self.sign(i + 3, "(") and f"{v}.{self.toks[i + 2][1]}" in _PACKAGED):
                raise _Refused(f"허용하지 않는 이름입니다: {v}")


def check(sql: str, owner: str) -> str:
    """실행할 수 없는 까닭. 실행해도 되면 빈 글. owner = 테이블이 있는 스키마."""
    s = _Statement(sql or "")
    if not s.word(0, "SELECT", "WITH"):
        return f"SELECT 문이 아닙니다: {(sql or '빈 응답')[:120]}"
    try:
        s.words()
        s.brackets()
        defined = s.defined()
        s.calls(defined)
        s.check_tables(owner, defined)
        s.prefixes(owner, defined)
    except _Refused as e:
        return str(e)
    return ""


def terms(sql: str) -> list[str]:
    """LIKE 로 찾는 검색어 — 적힌 차례대로, 겹치는 것은 하나로."""
    return list(dict.fromkeys(t for m in _LIKE.finditer(sql or "") if (t := m.group(1).replace("''", "'").strip("% "))))


def matched(row_text: str, words: list[str]) -> list[str]:
    """그 글에 든 검색어."""
    text = row_text.lower()
    return [w for w in words if all(p in text for p in w.lower().split("%"))]


def used(sql: str) -> list[str]:
    """그 문장이 읽는 테이블."""
    return [t for t in TABLES if re.search(rf"(?<![\w$#]){t}(?![\w$#])", sql or "", re.I)]


class NlSql:
    """Select AI 방식이 쓰는 도구. ask = `ChatPool.ask`, connection = 읽을 접속을 빌려주는 함수(`async with`), nodes · at = `read_nodes` 가 준 것."""

    def __init__(self, space: str, owner: str, ask: Callable, connection: Callable, nodes: dict[int, str], at: dict[str, tuple[int, str]] | None = None):
        self.space, self.owner, self.ask, self.connection, self.nodes, self.at = space, owner, ask, connection, nodes, at or {}
        self.profile, self.ran_ms = S.profile_name(space), 0

    async def make(self, question: str) -> str:
        got = (await self.ask([question], None, action="showsql", profile=self.profile))[0]
        if isinstance(got, Exception):
            raise SqlError((redact(str(got)).splitlines() or [type(got).__name__])[0][:300]) from got
        return tidy(got)

    def call(self, question: str) -> str:
        """화면에 보이는 호출문 — 실행은 바인드로 한다."""
        text = question.replace("'", "''")
        return f"SELECT DBMS_CLOUD_AI.GENERATE(\n         prompt       => '{text}',\n         profile_name => '{self.profile}',\n         action       => 'showsql')\nFROM   dual"

    async def context(self, question: str) -> dict:
        async with self.connection() as conn:
            got = await S.registered(conn, self.space)
            if got is None:
                raise SqlError(f"Select AI 프로필이 등록되어 있지 않습니다: {self.profile}")
            return {**got, "terms": await S.terms(conn, self.space, question), "prompt": S.readable(await S.generate(conn, self.space, question, "showprompt"))}

    def where(self, node: str) -> str:
        """SQL 이 그 조항을 짚을 수 있게 적은 것."""
        doc, addr = self.at.get(node, (0, ""))
        return f"DOC_ID = {doc}, ADDR = '{addr}'" if doc else ""

    async def run(self, sql: str) -> Rows:
        if why := check(sql, self.owner):
            raise SqlError(why)
        t0 = time.time()
        async with self.connection() as conn:
            try:
                await T._run(conn, "SET TRANSACTION READ ONLY")
                with T._cursor(conn) as cur:
                    await cur.execute(sql)
                    names = [d[0].upper() for d in cur.description]
                    if "CLAUSE_ID" not in names:
                        raise SqlError("리턴 결과에 CLAUSE_ID 컬럼이 없습니다")
                    rows = await cur.fetchmany(FETCH + 1)
            except SqlError:
                raise
            except Exception as e:
                logger.warning("[di] 만들어진 SQL 을 실행하지 못했다: %s", redact(str(e)).splitlines()[0])
                raise SqlError("실행 제한 시간 초과" if "DPY-4024" in str(e) else (redact(str(e)).splitlines() or [type(e).__name__])[0][:300]) from e
            finally:
                await conn.rollback()
        self.ran_ms = int((time.time() - t0) * 1000)
        k = names.index("CLAUSE_ID")
        return Rows(names, rows[:FETCH], [self.nodes.get(int(r[k]), "") if r[k] is not None else "" for r in rows[:FETCH]], len(rows) > FETCH)


async def read_nodes(conn, space: str) -> tuple[str, dict[int, str], dict[str, tuple[int, str]]]:
    """(접속 계정의 스키마, 내규 조항의 번호 CLAUSE_ID → 그래프의 이름, 그 이름 → (DOC_ID, ADDR))."""
    [(owner,)] = await T._rows(conn, "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual")
    rows = await T._rows(conn, "SELECT c.clause_id, d.doc_code, p.prov_key, c.doc_id, c.addr FROM dia_clause c JOIN dia_doc d ON d.doc_id = c.doc_id JOIN dia_prov p ON p.prov_id = c.prov_id "
                               "WHERE d.space_key = :s AND d.internal = 1 ORDER BY DECODE(d.graph_role, 'BASE', 1, 0)", s=space)      # 같은 조항의 버전이 여럿이면 기준 버전을 짚는다
    return owner, {int(i): f"d:{doc}_{prov}" for i, doc, prov, _, _ in rows}, {f"d:{doc}_{prov}": (int(d), addr) for _, doc, prov, d, addr in rows}
