"""규정 문서를 Select AI 로 묻는 데 필요한 DB 설정 — 라이브 데모 「문서변경 영향도 (자연어)질의」 와 NL2SQL 메뉴가 같은 프로필을 쓴다. 설계 `docs/design/10` 11.2.

앱은 **질문 원문만** 프로필에 준다. 테이블의 뜻과 업무 용어, 이번 개정의 내용은 모두 DB 에 등록되어 있다:
  주석 · Annotation    컬럼의 이름과 값의 뜻. Annotation 의 정본은 web/src/lib/annotationsRule.json(NL2SQL 화면의 적용 · 제거와 같은 세트)
  Semantic Context     함수 DIA_GLOSSARY 가 질문을 받을 때마다 업무 용어를 돌려준다. 회사가 정의한 용어(DIA_TERM), 승인권자(DIA_SPACE), 이번 개정(DIA_CHANGE)은
                       그때의 테이블에서 읽는다 — 문서를 다시 올리거나 개정이 바뀌어도 함수를 고치지 않는다
  추가 지시            프로필 속성 additional_instructions — 조항을 어떻게 찾고 무엇을 돌려줄지
문서 세트마다 프로필과 Semantic source 가 하나씩이다(함수는 하나 — 문서 세트의 키를 params 로 받는다).
만들기 · 확인 · 삭제는 scripts/di_select_ai.py. 등록한 것이 없으면 이 방식만 실행되지 않는다.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from app import di_store as T

TABLES = ("DIA_DOC", "DIA_CLAUSE", "DIA_LINK", "DIA_REQ", "DIA_TERM", "DIA_REVISION", "DIA_CHANGE")      # 프로필의 object_list
BASE_PROFILE = "OCI_SH_GPTOSS"             # 모델 · 크리덴셜 · 리전 · 구획을 여기서 복사한다
FUNCTION = "DIA_GLOSSARY"
ANNOTATIONS_FILE = Path(__file__).resolve().parents[1] / "web" / "src" / "lib" / "annotationsRule.json"
_KEY = re.compile(r"[a-z][a-z0-9_]{0,29}")

INSTRUCTIONS = """조항이나 내규를 찾는 질문이면 조항마다 한 행씩 조회하고, SELECT 절에 조항의 CLAUSE_ID, 문서의 TITLE, MARKER, BODY 를 이 순서로 넣는다. 내규가 무엇인지만 물어도 문서만 조회하지 않는다.
사용자의 표현은 규정의 문장과 다르므로 질문의 말을 통째로 찾지 않는다. 같은 업무를 정한 조항에 실제로 쓰였을 낱말을 여러 개 골라 BODY 와 TITLE 에서 LIKE '%낱말%' 로 찾고 OR 로 잇는다. 개정 전의 숫자와 조항 번호도 찾을 낱말로 쓴다.
내규에서 고칠 곳을 물으면 회사 내규의 조항을 조회한다."""

# 업무 용어 — 질문의 말이 어느 테이블의 무엇인지. 회사와 개정에 따라 달라지는 것은 함수가 테이블에서 읽는다
GLOSSARY = (
    ("우리 내규", "회사 내규는 DIA_DOC.INTERNAL = 1 인 문서다. 외부 규정은 INTERNAL = 0 이다."),
    ("업무를 묻는 질문", "질문이 업무(신청, 심사, 점검, 보관, 정보 제공, 외부에 맡긴 광고 같은 일)를 말하거나, 의무가 내규에 있는지, 확인할 것이 늘었는지, 어떻게 해야 하는지를 물으면 그 업무를 정한 회사 내규의 조항을 DIA_CLAUSE 에서 글로 찾는다. 외부 규정의 조항 번호만 말한 질문도 그 조항이 정한 "
     "업무로 찾는다. 이때 DIA_CHANGE, DIA_LINK, DIA_REQ 와 조인하지 않는다. 질문의 말이 아니라 내규에 쓰였을 짧은 낱말(두세 글자의 명사)을 여덟 개 넘게 골라 저마다 LIKE 로 쓰고 모두 OR 로 잇는다. AND 로 잇거나 한 LIKE 에 "
     "낱말을 여럿 넣지 않는다. 어느 조항에나 나오는 낱말(규정, 내규, 절차, 방법, 확인, 변경, 의무)은 넣지 않는다. 내규에는 개정 내용이 아직 없으므로 새로 생긴 용어에는 같은 뜻의 내규 용어를 함께 넣는다."),
    ("이번 개정 전체", "업무를 말하지 않고 이번 개정 전체를 묻는 질문(고칠 내규 전부, 승인권자, 정비 순서)이면 DIA_LINK 로 조회한다. 바뀐 외부 조항은 DIA_CHANGE 의 OLD_CLAUSE_ID 와 NEW_CLAUSE_ID 이고, 거기에 이어진 내규 조항은 "
     "DIA_LINK.DST_CLAUSE_ID = 바뀐 조항인 행의 SRC_CLAUSE_ID 다. DIA_REVISION 과 DIA_CHANGE 의 문서와 조항은 외부 규정의 것이라 내규와 DOC_ID 로 조인하지 않는다. 문서를 물어도 조항을 한 행씩 조회하고 CLAUSE_ID 를 넣는다."),
    ("조항 번호 변경, 번호가 밀림", "DIA_CHANGE.CHANGE_TYPE = 'Renumbered' 인 행이다. 잘못 인용하게 된 내규는 개정 전 조항을 인용한 조항이다: DIA_LINK.DST_CLAUSE_ID = DIA_CHANGE.OLD_CLAUSE_ID 이고 DIA_LINK.SRC_CLAUSE_ID 가 내규 조항이다. 이 조인으로 정해지므로 글의 낱말로 더 거르지 않는다."),
    ("기한, 주기, 보존 기간, 한도", "값을 비교하거나 문서마다 견주는 질문(몇 일 이내인 조항, 보존 기간이 몇 년 이상인 조항)에만 DIA_REQ 를 쓴다. 종류는 KIND, 값은 VALUE, 단위는 UNIT_OF, 본문의 표현은 TEXT 다. ACTIVE = 1 인 것만 쓴다."),
    ("인용, 근거", "어느 조항이 다른 조항을 인용하거나 근거로 삼는가는 DIA_LINK 다. SRC_CLAUSE_ID 가 인용한 쪽, DST_CLAUSE_ID 가 인용된 쪽이고 ACTIVE = 1 인 것만 쓴다."),
)
# NL2SQL 메뉴의 예시 질문 — 화면에서 고치거나 더할 수 있다(APP_AI_PRESET)
PRESET_FOR = "DIA%"
PRESETS = ("내규별로 정한 보존 기간을 비교해줘", "기한이 5영업일 이내인 내규 조항과 기한을 보여줘", "번호가 바뀐 외부 조항을 옛 번호로 인용한 내규 조항을 찾아줘", "이번 개정으로 바뀐 외부 조항과 시행일을 보여줘",
           "외부 규정을 많이 인용하는 내규 순서는?", "내규에서 정의한 용어와 정의한 조항을 보여줘", "회사 내규마다 조항이 몇 개인지 보여줘")
CHANGES = "이번 개정: "                     # 함수가 개정 조항마다 붙이는 용어의 머리말


def profile_name(space: str) -> str:
    return f"DIA_{_checked(space).upper()}_PROFILE"


def source_name(space: str) -> str:
    return f"DIA_{_checked(space).upper()}_GLOSSARY"


def _checked(space: str) -> str:
    if not _KEY.fullmatch(space or ""):
        raise ValueError(f"문서 세트의 키가 올바르지 않습니다: {space!r}")
    return space


def annotations() -> dict[str, dict[str, str]]:
    """테이블 → {_table 또는 컬럼: 설명}."""
    return json.loads(ANNOTATIONS_FILE.read_text(encoding="utf-8"))


def _lit(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def function_ddl() -> str:
    """Semantic Context 의 콜백 — {user_prompt, params{space_key}} 를 받아 [{term, definition}] 을 돌려준다."""
    fixed = "\n".join(f"  put({_lit(t)}, {_lit(d)});" for t, d in GLOSSARY)
    return f"""CREATE OR REPLACE FUNCTION {FUNCTION}(p_request IN CLOB) RETURN CLOB IS
  a     JSON_ARRAY_T := JSON_ARRAY_T();
  v_key VARCHAR2(30);
  v_txt VARCHAR2(32767);
  o_app JSON_OBJECT_T;
  k_app JSON_KEY_LIST;
  PROCEDURE put(t VARCHAR2, d VARCHAR2) IS
    o JSON_OBJECT_T := JSON_OBJECT_T();
  BEGIN
    o.put('term', t); o.put('definition', d); a.append(o);
  END;
BEGIN
  v_key := JSON_VALUE(p_request, '$.params.space_key');
{fixed}
  -- 내규를 개정할 때의 승인권자(문서 종류마다)
  FOR r IN (SELECT s.approvals FROM dia_space s WHERE s.space_key = v_key AND s.approvals IS NOT NULL) LOOP
    o_app := JSON_OBJECT_T.parse(r.approvals); k_app := o_app.get_keys; v_txt := '';
    FOR i IN 1 .. k_app.COUNT LOOP
      v_txt := v_txt || k_app(i) || ' = ' || CASE o_app.get_string(k_app(i)) WHEN 'BoardOfDirectors' THEN '이사회' WHEN 'ChiefExecutive' THEN '대표이사'
                                             WHEN 'DepartmentHead' THEN '부서장' ELSE o_app.get_string(k_app(i)) END || ' 승인. ';
    END LOOP;
    put('내규 개정의 승인권자', '문서 종류 DIA_DOC.KIND 로 정해진다. ' || v_txt || '이번 개정으로 누구의 승인을 받을지 물으면 이번 개정 전체를 DIA_LINK 로 조회하고 KIND 조건을 더한다.');
  END LOOP;
  -- 회사가 정의한 용어
  FOR r IN (SELECT DISTINCT t.label, DBMS_LOB.SUBSTR(c.body, 300, 1) AS body FROM dia_term t JOIN dia_doc d ON d.doc_id = t.doc_id JOIN dia_clause c ON c.clause_id = t.def_clause_id
            WHERE d.space_key = v_key AND d.internal = 1 AND t.how = 'definition' ORDER BY t.label) LOOP
    put(r.label, '내규의 용어. ' || r.body);
  END LOOP;
  -- 이번 개정: 바뀐 외부 조항(조)마다 하나
  FOR g IN (
    WITH ch AS (SELECT h.*, v.effective AS eff, NVL(h.new_clause_id, h.old_clause_id) AS cid FROM dia_change h JOIN dia_revision v ON v.revision_id = h.revision_id WHERE v.space_key = v_key)
    SELECT NVL(d.short_title, d.title) AS doc, top.num_label, MAX(top.title) AS title, MIN(ch.eff) AS eff,
           LISTAGG(CASE ch.change_type WHEN 'Added' THEN '[신설] ' || c.marker || ' ' || DBMS_LOB.SUBSTR(c.body, 260, 1)
                        WHEN 'Renumbered' THEN '[번호 변경] ' || ch.old_label || ' → ' || ch.new_label
                        WHEN 'Repealed' THEN '[삭제] ' || o.marker || ' ' || DBMS_LOB.SUBSTR(o.body, 160, 1)
                        ELSE '[개정] ' || c.marker || ' ' || CASE WHEN NOT REGEXP_LIKE(ch.note, '^(성격을 규칙으로|뜻이 같은|가리키는)') THEN ch.note || ' ' END || DBMS_LOB.SUBSTR(c.body, 260, 1) END, ' / ' ON OVERFLOW TRUNCATE) WITHIN GROUP (ORDER BY c.seq) AS txt
    FROM ch JOIN dia_clause c ON c.clause_id = ch.cid LEFT JOIN dia_clause o ON o.clause_id = ch.old_clause_id JOIN dia_doc d ON d.doc_id = c.doc_id
    JOIN dia_clause top ON top.clause_id = (SELECT MAX(x.clause_id) FROM dia_clause x WHERE x.parent_id IS NULL AND x.kind <> 'Addendum' START WITH x.clause_id = ch.cid CONNECT BY x.clause_id = PRIOR x.parent_id)
    GROUP BY NVL(d.short_title, d.title), top.num_label ORDER BY 1, MIN(top.seq)) LOOP
    put({_lit(CHANGES)} || g.doc || ' ' || g.num_label || CASE WHEN g.title IS NOT NULL THEN '(' || g.title || ')' END, CASE WHEN g.eff IS NOT NULL THEN '시행 ' || g.eff || '. ' END || g.txt);
  END LOOP;
  RETURN a.to_clob;
END;"""


async def setup(conn, space: str, owner: str) -> list[str]:
    """함수 · Semantic source · Annotation · 프로필을 만든다(있으면 바꾼다). 한 일을 한 줄씩 돌려준다. DDL 이라 되돌리기는 `drop` 이다."""
    profile, source, out = profile_name(space), source_name(space), []
    if not await T._rows(conn, "SELECT 1 FROM dia_space WHERE space_key = :s", s=space):
        raise ValueError(f"등록된 문서 세트가 없습니다: {space}")
    base = {k: str(v) for k, v in await T._rows(conn, "SELECT attribute_name, attribute_value FROM user_cloud_ai_profile_attributes WHERE profile_name = :p", p=BASE_PROFILE) if v is not None}
    if not base:
        raise ValueError(f"기준 프로필이 없습니다: {BASE_PROFILE}")
    out.append(f"Annotation {await annotate(conn)}건")
    await T._run(conn, function_ddl())                          # Annotation 뒤에 — 컬럼의 Annotation 을 바꾸면 그 테이블을 읽는 함수가 무효가 되고, 무효인 함수는 등록이 거부된다(ORA-20061). 등록한 뒤에는 부를 때 저절로 다시 컴파일된다
    if bad := await T._rows(conn, "SELECT text FROM user_errors WHERE name = :n", n=FUNCTION):
        raise ValueError(f"함수 컴파일 실패: {bad[0][0]}")
    out.append(f"함수 {FUNCTION}")
    await T._run(conn, "BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", p=profile)      # 쓰고 있는 source 는 바꿀 수 없다
    await T._run(conn, "BEGIN DBMS_AI_SEM.DROP_SEMANTIC_SOURCE(source_name => :s, force => TRUE); END;", s=source)
    await T._run(conn, "BEGIN DBMS_AI_SEM.CREATE_SEMANTIC_SOURCE(source_name => :s, type => 'custom', attributes => :a); END;",
                 s=source, a=json.dumps({"scope": "global", "global_callback_func": FUNCTION, "params": {"space_key": space}}))
    out.append(f"Semantic source {source}")
    [(spaces,)] = await T._rows(conn, "SELECT COUNT(*) FROM dia_space")
    only = f"\nDIA_DOC.SPACE_KEY = '{space}' 인 문서만 조회한다." if spaces > 1 else ""                              # 문서 세트가 하나면 적지 않는다 — SQL 이 짧아진다
    attrs = {**{k: v for k, v in base.items() if k != "semantic_source"}, "object_list": [{"owner": owner, "name": t} for t in TABLES], "annotations": "true", "comments": "true", "constraints": "true",
             "temperature": 0, "max_tokens": 8192, "additional_instructions": INSTRUCTIONS + only, "semantic_source": [source]}
    await T._run(conn, "BEGIN DBMS_CLOUD_AI.CREATE_PROFILE(profile_name => :p, attributes => :a, description => :d); END;",
                 p=profile, a=json.dumps(attrs, ensure_ascii=False), d=f"규정 문서 {len(TABLES)}개 테이블 · 문서 세트 {space}")
    out.append(f"프로필 {profile}({attrs['model']})")
    have = {q for (q,) in await T._rows(conn, "SELECT question FROM app_ai_preset WHERE profile_name = :p", p=PRESET_FOR)}
    new = [{"p": PRESET_FOR, "q": q, "s": 300 + 10 * i} for i, q in enumerate(PRESETS) if q not in have]
    await T._many(conn, "INSERT INTO app_ai_preset (profile_name, title, question, action, sort_order) VALUES (:p, :q, :q, 'runsql', :s)", new)
    await conn.commit()
    out.append(f"NL2SQL 예시 질문 {len(new)}건 추가")
    return out


async def annotate(conn) -> int:
    """Display Annotation 을 등록한다 — 있던 것은 바꾼다(ADD 만 하면 중복으로 쌓인다)."""
    have = {(t, c or "") for t, c in await T._rows(conn, "SELECT object_name, column_name FROM user_annotations_usage WHERE annotation_name = 'DISPLAY'")}
    n = 0
    for table, columns in annotations().items():
        for column, text in columns.items():
            column = "" if column == "_table" else column
            head = f"ALTER TABLE {table} " + (f"MODIFY {column} " if column else "")
            if (table, column) in have:
                await T._run(conn, f"{head}ANNOTATIONS (DROP DISPLAY)")
            await T._run(conn, f"{head}ANNOTATIONS (ADD DISPLAY {_lit(text)})")
            n += 1
    for (view,) in await T._rows(conn, r"SELECT DISTINCT o.object_name FROM user_objects o JOIN user_dependencies d ON d.name = o.object_name "
                                       r"WHERE o.object_type = 'VIEW' AND o.status = 'INVALID' AND d.referenced_name LIKE 'DIA\_%' ESCAPE '\'"):
        await T._run(conn, f"ALTER VIEW {view} COMPILE")         # 컬럼의 Annotation 을 바꾸면 그 테이블의 뷰(DIA_DOC_DV)도 무효가 된다
    return n


async def drop(conn, space: str) -> list[str]:
    """프로필과 Semantic source 를 삭제한다. 다른 문서 세트가 쓰지 않으면 함수도. 주석과 Annotation 은 남긴다(테이블의 설명이다)."""
    out = []
    await T._run(conn, "BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => :p, force => TRUE); END;", p=profile_name(space))
    await T._run(conn, "BEGIN DBMS_AI_SEM.DROP_SEMANTIC_SOURCE(source_name => :s, force => TRUE); END;", s=source_name(space))
    out += [f"프로필 {profile_name(space)}", f"Semantic source {source_name(space)}"]
    left = await T._rows(conn, r"SELECT source_name FROM user_ai_semantic_sources WHERE source_name LIKE 'DIA\_%\_GLOSSARY' ESCAPE '\'")
    if not left and await T._rows(conn, "SELECT 1 FROM user_objects WHERE object_type = 'FUNCTION' AND object_name = :n", n=FUNCTION):
        await T._run(conn, f"DROP FUNCTION {FUNCTION}")
        out.append(f"함수 {FUNCTION}")
        n = await T._many(conn, "DELETE FROM app_ai_preset WHERE profile_name = :p AND question = :q", [{"p": PRESET_FOR, "q": q} for q in PRESETS])
        await conn.commit()
        out.append(f"NL2SQL 예시 질문 {n}건")
    return out


async def registered(conn, space: str) -> dict | None:
    """프로필에 등록된 것 — 화면이 「프로필」 로 보인다. 프로필이 없으면 None."""
    profile = profile_name(space)
    attrs = {k: str(v) for k, v in await T._rows(conn, "SELECT attribute_name, attribute_value FROM user_cloud_ai_profile_attributes WHERE profile_name = :p", p=profile) if v is not None}
    if not attrs:
        return None
    names = [o["name"] for o in json.loads(attrs.get("object_list") or "[]") if o.get("name")]
    inside = ", ".join(_lit(n) for n in names if re.fullmatch(r"[A-Z][A-Z0-9_$#]*", n)) or "''"
    [(comments,)] = await T._rows(conn, f"SELECT (SELECT COUNT(*) FROM user_col_comments WHERE comments IS NOT NULL AND table_name IN ({inside})) + "
                                        f"(SELECT COUNT(*) FROM user_tab_comments WHERE comments IS NOT NULL AND table_name IN ({inside})) FROM dual")
    [(annotated,)] = await T._rows(conn, f"SELECT COUNT(*) FROM user_annotations_usage WHERE object_name IN ({inside})")
    return {"profile": profile, "model": attrs.get("model", ""), "tables": names, "comments": comments, "annotations": annotated, "instructions": attrs.get("additional_instructions", ""),
            "source": ", ".join(re.findall(r"[A-Za-z0-9_$#]+", attrs.get("semantic_source", "")))}


async def terms(conn, space: str, question: str) -> list[dict]:
    """이 질문에 Semantic Context 가 돌려주는 업무 용어 — [{term, definition}]. LLM 을 부르지 않는다."""
    [(raw,)] = await T._rows(conn, f"SELECT {FUNCTION}(:r) FROM dual", r=json.dumps({"user_prompt": question, "params": {"space_key": _checked(space)}}, ensure_ascii=False))
    return json.loads(raw) if isinstance(raw, str) else raw


GENERATE = "SELECT DBMS_CLOUD_AI.GENERATE(prompt => :q, profile_name => :p, action => :a) FROM dual"


async def generate(conn, space: str, question: str, action: str) -> str:
    """프로필에 질문 원문만 준다. action = showsql(LLM 1회) · showprompt(LLM 없음)."""
    [(got,)] = await T._rows(conn, GENERATE, q=question, p=profile_name(space), a=action)
    return got or ""


def readable(prompt: str) -> str:
    """showprompt 의 답(JSON)을 사람이 읽는 글로 — 역할마다 나눈다. JSON 이 아니면 그대로."""
    try:
        said = json.loads(prompt)
        return "\n\n".join(f"[{m['role']}]\n" + "\n".join(c.get("text", "") for c in m["content"]).strip() for m in said)
    except (ValueError, KeyError, TypeError):
        return prompt
