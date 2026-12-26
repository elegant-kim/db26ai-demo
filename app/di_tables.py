"""문서 변경 영향도 분석 — 「문서 및 테이블 정보 › 테이블 모델」 이 보이는 관계형 테이블. 설계 `docs/design/10` 11.3.

  TABLES      화면에 놓는 주요 테이블의 이름표, 묶음, 쓰는 기능, 컬럼 설명 — 설명의 정본
  model       딕셔너리에서 읽은 컬럼 · 타입 · 키와 이 문서 세트의 행 수를 여기에 붙인 것
컬럼의 목록과 타입, 키는 늘 DB 에서 읽는다. DB 에 컬럼 주석(COMMENT)이 있으면 그것을 보이고, 없으면 여기 적은 설명을 보인다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app import di_store as T

SELECT_AI, VECTOR, RDF = "select_ai", "vector", "rdf"
USES = {SELECT_AI: "Select AI", VECTOR: "AI Vector Search", RDF: "RDF Graph"}
GROUPS = {"doc": "문서와 조항", "fact": "추출한 사실", "rev": "개정", "code": "기준 정보", "vec": "벡터"}


@dataclass(frozen=True)
class Table:
    label: str
    group: str
    desc: str
    mine: str                                                  # 이 문서 세트의 행만 — WHERE 조건(:s = 문서 세트)
    columns: dict[str, str]
    uses: tuple[str, ...] = (RDF,)
    refs: dict[str, str] = field(default_factory=dict)         # 외래키로 걸지 않은 참조 — 컬럼 → 테이블(여럿이면 쉼표)


_SPACE = "space_key = :s"
_DOC = "doc_id IN (SELECT doc_id FROM dia_doc WHERE space_key = :s)"
_CLAUSE = f"clause_id IN (SELECT clause_id FROM dia_clause WHERE {_DOC})"
_REQ = f"req_id IN (SELECT req_id FROM dia_req WHERE {_DOC})"
_REV = "revision_id IN (SELECT revision_id FROM dia_revision WHERE space_key = :s)"
_VEC = "doc_id IN (SELECT vec_doc_id FROM dia_doc WHERE space_key = :s)"
_SPAN = {"span_start": "본문에서의 시작 위치", "span_end": "본문에서의 끝 위치"}
_LAYER = {"layer": "추출 구분"}

TABLES: dict[str, Table] = {
    "DIA_SPACE": Table("문서 세트", "code", "함께 분석하는 문서의 묶음. 문서 세트 하나에 RDF 그래프 하나", _SPACE, {
        "space_key": "문서 세트의 키", "label": "이름", "graph_prefix": "RDF 그래프 이름의 접두어", "company_key": "회사 키", "company_label": "회사 이름", "licenses": "인가받은 업무 범위(JSON)",
        "approvals": "문서 종류별 승인권자(JSON)", "llm_extract": "LLM 추출 사용 여부", "onto_version": "그래프에 반영한 온톨로지 버전", "graph_status": "그래프 상태(READY, STALE, BUILDING, FAILED)",
        "graph_built_at": "그래프 생성 일시", "graph_note": "그래프 상태의 사유", "note": "비고", "created_at": "등록 일시", "graph_started_at": "그래프 생성 시작 일시"}),
    "DIA_DOC": Table("문서", "doc", "문서의 버전마다 한 행. 외부 규정과 회사 내규를 함께 저장", _SPACE, {
        "doc_id": "문서 버전의 번호", "space_key": "문서 세트의 키", "doc_code": "문서 코드. 버전이 바뀌어도 같음", "version_label": "버전(시행일)", "title": "문서 이름", "short_title": "약칭", "aliases": "그 밖의 이름(JSON)",
        "kind": "문서 종류(법률, 규정, 지침, 매뉴얼, 서식)", "internal": "1 = 회사 내규, 0 = 외부 규정", "numbering": "번호 체계(제n조, 1.1)", "partial": "1 = 일부 조항만 수록", "owner_org": "소관 부서",
        "scopes": "적용 범위(JSON)", "filename": "원본 파일 이름", "pages": "쪽수", "text_hash": "본문의 해시", "vec_doc_id": "벡터 검색에 적재한 문서의 번호", "status": "처리 상태",
        "aligned": "1 = 개정 전후 비교 완료", "notes": "조항 분리 시 확인 사항(JSON)", "loaded_at": "적재 일시", "graph_role": "그래프에서의 역할(BASE = 기준 버전, CHANGE = 개정 버전)"},
        uses=(SELECT_AI, VECTOR, RDF), refs={"owner_org": "DIA_ORG", "vec_doc_id": "VEC_DOC"}),
    "DIA_PROV": Table("조항 ID", "doc", "버전이 바뀌고 번호가 옮겨져도 같은 조항을 가리키는 ID", _SPACE, {
        "prov_id": "조항 ID의 번호", "space_key": "문서 세트의 키", "doc_code": "문서 코드", "prov_key": "조항 ID. RDF 그래프의 이름에 사용", "first_version": "처음 나온 버전"}),
    "DIA_CLAUSE": Table("조항", "doc", "버전마다 조, 항, 호, 목을 한 행씩 저장", _DOC, {
        "clause_id": "조항의 번호", "doc_id": "조항이 든 문서 버전", "prov_id": "조항 ID", "addr": "문서 안의 위치", "parent_id": "상위 조항", "seq": "문서 안의 순서", "kind": "단위(조, 항, 호, 목, 부칙, 별표)",
        "num_label": "번호(제7조, 제1항)", "marker": "본문에 적힌 번호와 제목", "title": "조항 제목", "part": "편", "chapter": "장", "section": "절", "subsection": "관", "body": "조항의 본문", "page_from": "시작 쪽",
        "text_hash": "본문의 해시", "tomb": "1 = 삭제된 조항"}, uses=(SELECT_AI, RDF)),
    "DIA_LINK": Table("조항 간 관계", "fact", "근거, 위임, 준용, 예외, 인용 등 조항에서 조항으로 이어지는 관계", _DOC, {
        "link_id": "관계의 번호", "doc_id": "인용한 문서 버전", "src_clause_id": "인용한 조항", "rel_type": "관계의 종류(근거, 위임, 준용, 예외, 서식, 인용, 이행)", "status": "연결 상태(ok, outside, missing)",
        "dst_doc_code": "대상 문서 코드", "dst_doc_name": "대상 문서 이름", "dst_clause_id": "대상 조항", "cited_as": "인용 문구", "dst_version": "대상 문서의 버전", **_SPAN, **_LAYER, "why": "관계의 종류를 정한 근거",
        "evidence": "근거 문장", "confidence": "신뢰도", "active": "1 = 사용"}, uses=(SELECT_AI, RDF)),
    "DIA_TERM": Table("용어", "fact", "내규와 규정이 정의한 용어와 약칭", _DOC, {
        "term_id": "용어의 번호", "doc_id": "정의한 문서 버전", "term_key": "용어 ID", "label": "용어", "aliases": "다른 이름(JSON)", "def_clause_id": "정의한 조항", "valid_scope": "용어가 통하는 범위(문서, 장, 조)",
        "how": "정의 방식(정의 조항, 약칭)", **_SPAN, **_LAYER}, uses=(SELECT_AI, RDF)),
    "DIA_REQ": Table("요건", "fact", "조항이 정한 기한, 주기, 보존 기간, 한도 등의 기준 수치와 의무", _DOC, {
        "req_id": "요건의 번호", "doc_id": "요건이 든 문서 버전", "clause_id": "요건을 정한 조항", "req_key": "요건 ID", "kind": "종류(기한, 주기, 보존 기간, 한도, 의무)", "direction": "이내, 이상, 정확히",
        "value": "기준 수치", "unit_of": "단위(영업일, 일, 개월, 원)", "label": "요건 이름", "text": "본문의 표현", **_SPAN, "implicit": "1 = 본문에 숫자가 없음", **_LAYER, "active": "1 = 사용"}, uses=(SELECT_AI, RDF)),
    "DIA_REQ_LINK": Table("요건 이행", "fact", "내규의 요건이 이행하는 외부 규정의 요건", _REQ, {
        "req_id": "내규의 요건", "rel_type": "관계(이행, 위임)", "to_req_id": "이행 대상 요건", **_LAYER, "why": "연결 근거", "active": "1 = 사용"}),
    "DIA_CLAUSE_TAG": Table("조항 분류", "fact", "조항의 주제, 책임 역할, 적용 범위", _CLAUSE, {
        "clause_id": "조항", "tag_kind": "분류(TOPIC, ROLE, SCOPE)", "tag_key": "주제, 역할, 적용 범위의 키", "text": "본문의 표현", **_SPAN, "is_subject": "1 = 역할이 문장의 주어", "confirmed": "1 = 그래프에 반영", **_LAYER},
        refs={"tag_key": "DIA_TOPIC, DIA_ORG, DIA_SCOPE"}),
    "DIA_ORG": Table("부서와 역할", "code", "소관 부서와 책임 역할", _SPACE, {
        "space_key": "문서 세트의 키", "org_key": "부서 또는 역할의 키", "org_kind": "ORG = 부서, ROLE = 역할", "label": "이름", "aliases": "다른 이름(JSON)", "member_of": "역할이 속한 부서"}),
    "DIA_TOPIC": Table("업무 주제", "code", "조항이 다루는 업무의 분류", _SPACE, {
        "space_key": "문서 세트의 키", "topic_key": "주제의 키", "label": "이름", "broader_key": "상위 주제"}),
    "DIA_SCOPE": Table("적용 범위", "code", "펀드 유형, 업무 유형 등 조항이 적용되는 대상", _SPACE, {
        "space_key": "문서 세트의 키", "scope_key": "적용 범위의 키", "label": "이름", "aliases": "다른 이름(JSON)", "broader_key": "상위 범위"}),
    "DIA_REVISION": Table("개정", "rev", "외부 규정의 개정 한 건", _SPACE, {
        "revision_id": "개정의 번호", "space_key": "문서 세트의 키", "rev_key": "개정 ID", "doc_code": "개정된 문서 코드", "from_doc_id": "개정 전 버전", "to_doc_id": "개정 후 버전", "label": "개정 이름", "effective": "시행일",
        **_LAYER, "notes": "확인 사항(JSON)"}, uses=(SELECT_AI, RDF)),
    "DIA_CHANGE": Table("변경 이벤트", "rev", "개정으로 바뀐 조항 하나. 신설, 개정, 삭제, 번호 변경", _REV, {
        "change_id": "변경의 번호", "revision_id": "개정", "change_key": "변경 ID", "prov_id": "바뀐 조항의 ID", "old_clause_id": "개정 전 조항", "new_clause_id": "개정 후 조항",
        "change_type": "유형(Added 신설, Amended 개정, Repealed 삭제, Renumbered 번호 변경)", "aspects": "변경의 성격(수치, 의무, 용어, 예외)(JSON)", "req_key": "바뀐 요건", "term_key": "바뀐 용어", "old_value": "개정 전 수치",
        "new_value": "개정 후 수치", "old_label": "개정 전 이름", "new_label": "개정 후 이름", "effective": "시행일", "effective_for": "시행일의 적용 대상", "refers": "새로 인용한 조항(JSON)", **_LAYER, "note": "변경 내용"}, uses=(SELECT_AI, RDF)),
    "VEC_DOC": Table("벡터 검색 문서", "vec", "AI Vector Search에 적재한 문서", _VEC, {
        "doc_id": "문서의 번호", "filename": "파일 이름", "upload_date": "적재 일시", "status": "적재 상태", "chunks_count": "청크 수"}, uses=(VECTOR,)),
    "VEC_CHUNK": Table("청크", "vec", "조항 단위로 나눈 본문과 임베딩", _VEC, {
        "chunk_id": "청크의 번호", "doc_id": "문서의 번호", "chunk_text": "청크의 본문", "source_file": "파일 이름", "page_num": "쪽", "embedding": "임베딩 벡터"}, uses=(VECTOR,), refs={"doc_id": "VEC_DOC"}),
}


def _type(name: str, length: int | None, char: str | None) -> str:
    base = name.split("(")[0]
    return f"{base}({length}{' CHAR' if char == 'C' else ''})" if base in ("VARCHAR2", "CHAR", "NVARCHAR2") else base


async def model(conn, key: str) -> dict:
    """주요 테이블마다 컬럼, 키, 이 문서 세트의 행 수. 이 DB 에 없는 테이블은 뺀다."""
    names = ", ".join(f"'{n}'" for n in TABLES)                  # 이 모듈의 상수뿐이다
    cols = await T._rows(conn, "SELECT c.table_name, c.column_name, c.data_type, c.data_length, c.char_length, c.char_used, c.nullable, m.comments FROM user_tab_columns c "
                               "LEFT JOIN user_col_comments m ON m.table_name = c.table_name AND m.column_name = c.column_name "
                               f"WHERE c.table_name IN ({names}) ORDER BY c.table_name, c.column_id")
    keys = await T._rows(conn, "SELECT c.table_name, k.column_name, c.constraint_type, r.table_name FROM user_constraints c JOIN user_cons_columns k ON k.constraint_name = c.constraint_name "
                               f"LEFT JOIN user_constraints r ON r.constraint_name = c.r_constraint_name WHERE c.constraint_type IN ('P', 'R') AND c.table_name IN ({names})")
    primary, foreign = {(t, c) for t, c, kind, _ in keys if kind == "P"}, {(t, c): to for t, c, kind, to in keys if kind == "R"}
    found: dict[str, list[dict]] = {}
    for table, column, kind, length, chars, used, nullable, comment in cols:
        spec, low = TABLES[table], column.lower()
        ref = foreign.get((table, column)) or spec.refs.get(low, "")
        found.setdefault(table, []).append({"name": column, "type": _type(kind, chars or length, used), "nullable": nullable == "Y", "pk": (table, column) in primary, "ref": ref, "fk": (table, column) in foreign,
                                            "desc": comment or spec.columns.get(low, "")})
    here = [n for n in TABLES if n in found]
    counted = (await T._rows(conn, "SELECT " + ", ".join(f"(SELECT COUNT(*) FROM {n} WHERE {TABLES[n].mine})" for n in here) + " FROM dual", s=key))[0] if here else ()
    [(total,)] = await T._rows(conn, r"SELECT COUNT(*) FROM user_tables WHERE table_name LIKE 'DIA\_%' ESCAPE '\' AND INSTR(table_name, '$') = 0")          # DIA_OWN_GLOSSARY$SEMCACHE 는 Oracle 이 만든 저장소
    return {"groups": GROUPS, "uses": USES, "total": total,
            "tables": [{"name": n, "label": TABLES[n].label, "group": TABLES[n].group, "desc": TABLES[n].desc, "uses": list(TABLES[n].uses), "rows": rows, "columns": found[n]} for n, rows in zip(here, counted, strict=True)]}
