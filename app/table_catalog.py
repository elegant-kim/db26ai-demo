"""앱이 쓰는 스키마의 테이블이 저마다 무엇인가 — 이름, 메뉴, 용도, 만드는 곳. 매뉴얼의 「테이블 설계서」(docs/guides/11_테이블_설계서.md)와 테이블 주석의 정본.

**이름 규칙**(2026-12-26, 사용자 결정): `<코드 3자리>_<묶음>_<대상>`. 코드는 메뉴가 아니라 기능의 것이다(`CODES` — 메뉴 이름은 자주 바뀐다). 대상은 단수로 쓴다.
뷰, 그래프, 인덱스, 함수, 질문용 프로필도 같은 코드로 시작한다. 규칙 밖에 두는 것은 `EXEMPT` 에 까닭과 함께 적는다. `RENAMED` = 규칙을 정하기 전의 이름.
테이블을 새로 만들면 여기에 한 줄 적고 `scripts/gen_table_doc.py` 로 매뉴얼의 표를 다시 만든다 — 규칙에 안 맞거나, 적지 않은 테이블이 DB 나 코드에 있거나,
옛 이름이 다시 나오면 테스트가 떨어진다(tests/test_table_catalog.py).
`PATTERNS` 는 Oracle 이 기능의 저장소로 만드는 테이블이다. 이름에 번호가 붙어 모양으로만 안다. 앱이 직접 읽거나 쓰지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app import di_store as T
from app import di_tables as D

NL2SQL, VECTOR, GRAPH, DUALITY, PRODUCTIVITY, LIVE = "NL2SQL(Select AI)", "AI Vector Search", "Graph", "JSON Relational Duality", "개발생산성 향상", "라이브 데모"
COMMON, NONE = "앱 공통", "앱 밖"

CODES: dict[str, tuple[str, str]] = {              # 코드 → (메뉴, 담는 것)
    "APP": (COMMON, "Select AI 호출 이력, 피드백, 예시 질문, 라이브 데모 목록"),
    "NLQ": (NL2SQL, "유통 매장 시연 데이터, 합성 데이터 생성 데모 (Natural Language Query)"),
    "VEC": (VECTOR, "문서, 청크와 임베딩, 시연 카드"),
    "PGR": (GRAPH, "Property Graph 예제. SNS, 계좌 이체, 대학 수강"),
    "ENV": (f"{GRAPH}, {PRODUCTIVITY}", "OCI 환경 그래프와 모니터링"),
    "JDV": (DUALITY, "Duality View 데모의 주문 (JSON Duality View)"),
    "TXN": (PRODUCTIVITY, "Lock-Free Reservations, Priority Transactions 시뮬레이션"),
    "DIA": (LIVE, "문서 변경 영향도 분석 (Document Impact Analysis)"),
}
_NAME = re.compile(rf"({'|'.join(CODES)})(_[A-Z][A-Z0-9]*)+")
SH = ("SALES", "COSTS", "CUSTOMERS", "COUNTRIES", "PRODUCTS", "CHANNELS", "PROMOTIONS", "TIMES")
EXEMPT: dict[str, str] = {**dict.fromkeys(SH, "Oracle 표본 스키마 SH 의 표준 이름"), "OHLCV_DAILY": "이 앱의 테이블이 아니다", "DBTOOLS$MCP_LOG": "이 앱의 테이블이 아니다"}


@dataclass(frozen=True)
class Entry:
    menu: str
    desc: str
    comment: bool = True             # 테이블 주석을 이 설명으로 둔다. 다른 곳이 주석을 정하는 테이블은 False
    lasting: bool = True             # 늘 있는 테이블인가. False = 실행하는 동안에만 있다


def _sample(desc: str) -> Entry:
    return Entry(NL2SQL, desc, comment=False)


TABLES: dict[str, Entry] = {
    # Oracle 표본 스키마 SH — 설명은 Annotation 에 있다(web/src/lib/annotations.ts)
    "SALES": _sample("판매 내역"),
    "COSTS": _sample("제품 원가"),
    "CUSTOMERS": _sample("고객"),
    "COUNTRIES": _sample("국가와 지역"),
    "PRODUCTS": _sample("제품"),
    "CHANNELS": _sample("판매 채널"),
    "PROMOTIONS": _sample("프로모션"),
    "TIMES": _sample("날짜 차원"),
    # 유통 시연용 — sql/seed/retail_demo
    "NLQ_RETAIL_STORE": _sample("매장"),
    "NLQ_RETAIL_PRODUCT": _sample("제과 제품"),
    "NLQ_RETAIL_DISPLAY": _sample("매장별 진열 조사"),
    "NLQ_RETAIL_SALE": _sample("일자별 매장별 제품별 매출"),
    # Select AI 의 앱 기록 — sql/setup/70
    "APP_AI_LOG": Entry(COMMON, "Select AI 호출 이력. 질문, 생성된 SQL, 소요 시간, 오류"),
    "APP_AI_FEEDBACK": Entry(COMMON, "답변 피드백의 기록"),
    "APP_AI_PRESET": Entry(COMMON, "프로필별 예시 질문"),
    "NLQ_SYN_STORE": Entry(NL2SQL, "합성 데이터 생성 데모의 매장(부모)", comment=False, lasting=False),
    "NLQ_SYN_VISIT": Entry(NL2SQL, "합성 데이터 생성 데모의 방문(자식)", comment=False, lasting=False),
    "VEC_DOC": Entry(VECTOR, "벡터 검색에 적재한 문서"),
    "VEC_CHUNK": Entry(VECTOR, "문서를 나눈 청크의 본문과 임베딩"),
    "VEC_ONNX_FILE": Entry(VECTOR, "ONNX 모델 파일을 올릴 때 잠시 담는 자리. 적재하면 행을 삭제한다", comment=False, lasting=False),
    "VEC_DEMO_CARD": Entry(VECTOR, "검색 화면의 시연 카드. 질문과 검색 설정"),
    "PGR_SNS_PERSON": Entry(GRAPH, "Property Graph 예제(SNS)의 사람. 정점"),
    "PGR_SNS_FOLLOW": Entry(GRAPH, "Property Graph 예제(SNS)의 팔로우. 간선"),
    "PGR_SNS_POST": Entry(GRAPH, "Property Graph 예제(SNS)의 게시글. 정점"),
    "PGR_SNS_LIKE": Entry(GRAPH, "Property Graph 예제(SNS)의 좋아요. 간선"),
    "PGR_BANK_ACCOUNT": Entry(GRAPH, "Property Graph 예제(계좌 이체)의 계좌. 정점"),
    "PGR_BANK_TRANSFER": Entry(GRAPH, "Property Graph 예제(계좌 이체)의 이체. 간선"),
    "PGR_CRS_STUDENT": Entry(GRAPH, "Graph 공통 예제(대학 수강)의 학생. 정점"),
    "PGR_CRS_COURSE": Entry(GRAPH, "Graph 공통 예제(대학 수강)의 과목. 정점"),
    "PGR_CRS_PREREQ": Entry(GRAPH, "Graph 공통 예제(대학 수강)의 선수과목. 간선"),
    "PGR_CRS_ENROLL": Entry(GRAPH, "Graph 공통 예제(대학 수강)의 수강. 간선"),
    # OCI 환경 — 계약은 인프라 저장소, 주석은 sql/seed/env_sample
    "ENV_RUN": Entry(GRAPH, "OCI 환경 수집 회차", comment=False),
    "ENV_PROJECT": Entry(GRAPH, "OCI 리소스를 쓰는 프로젝트", comment=False),
    "ENV_RESOURCE": Entry(GRAPH, "OCI 리소스의 현재 상태", comment=False),
    "ENV_RELATION": Entry(GRAPH, "OCI 리소스 간 관계", comment=False),
    "ENV_CHANGE": Entry(GRAPH, "수집 회차별 변경 이력", comment=False),
    "ENV_FINDING": Entry(GRAPH, "OCI 환경 점검 결과", comment=False),
    "JDV_ORDER": Entry(DUALITY, "Duality View 데모의 주문"),
    "JDV_ORDER_ITEM": Entry(DUALITY, "Duality View 데모의 주문 명세"),
    "TXN_LOCKFREE_ACCOUNT": Entry(PRODUCTIVITY, "Lock-Free Reservations 시뮬레이션의 계좌(RESERVABLE 컬럼)", comment=False, lasting=False),
    "TXN_LOCKFREE_PLAIN": Entry(PRODUCTIVITY, "Lock-Free Reservations 비교용 계좌(일반 컬럼)", comment=False, lasting=False),
    "TXN_PRIORITY_ORDER": Entry(PRODUCTIVITY, "Priority Transactions 시뮬레이션의 주문", comment=False, lasting=False),
    "APP_DEMO": Entry(COMMON, "라이브 데모 메뉴의 목록"),
    # 문서 변경 영향도 분석 — 이름표와 컬럼 설명은 app/di_tables.py
    **{n: Entry(LIVE, f"{t.label}. {t.desc}") for n, t in D.TABLES.items() if n.startswith("DIA_")},
    "DIA_TERM_REL": Entry(LIVE, "용어 간 관계. 따르는 용어, 정의에 쓴 용어"),
    "DIA_TERM_USE": Entry(LIVE, "조항에서 용어를 쓴 자리"),
    "DIA_SCOPE_DISJOINT": Entry(LIVE, "함께 적용되지 않는 적용 범위의 짝"),
    "DIA_EDGE": Entry(LIVE, "RDF 추론 후의 조항 간 직접 관계. 영향 경로 탐색에 사용"),
    "DIA_RUN": Entry(LIVE, "화면에서 실행한 영향 분석, 개정안, 비교의 결과"),
    "DIA_SCENARIO": Entry(LIVE, "시연용 예시 질문"),
    "DIA_ANSWER": Entry(LIVE, "예시 질문의 정답표. 세 방식의 결과와 대조"),
    "OHLCV_DAILY": Entry(NONE, "주가 일봉. 이 앱은 쓰지 않는다", comment=False),
    "DBTOOLS$MCP_LOG": Entry(NONE, "SQLcl MCP 서버의 실행 기록. 이 앱은 쓰지 않는다", comment=False),
}


@dataclass(frozen=True)
class Pattern:
    shape: str                       # 문서에 적는 모양
    regex: str
    menu: str
    desc: str


PATTERNS = (
    Pattern("DEMO_RDF#*", r"DEMO_RDF#.*", f"{GRAPH}, {LIVE}", "RDF 네트워크의 저장소. 트리플, 추론 결과, 규칙, 통계"),
    Pattern("DM$P*", r"DM\$.*", VECTOR, "DB에 적재한 ONNX 임베딩 모델의 부속"),
    Pattern("DR$VEC_CHUNK_HVI$*", r"DR\$.*", VECTOR, "하이브리드 벡터 인덱스의 저장소. 텍스트 토큰과 청크"),
    Pattern("<프로필>_FEEDBACK_VECINDEX$VECTAB", r"[A-Z0-9_]+_FEEDBACK_VECINDEX\$VECTAB", NL2SQL, "Few-shot 예시. 프로필마다 피드백으로 등록한 질문과 SQL"),
    Pattern("<프로필>_OBJECT_LIST_VECINDEX$VECTAB", r"[A-Z0-9_]+_OBJECT_LIST_VECINDEX\$VECTAB", NL2SQL, "테이블 자동 선택(object_list_mode)용 테이블 설명의 임베딩"),
    Pattern("<Semantic source>$SEMCACHE", r"[A-Z0-9_]+\$SEMCACHE", NL2SQL, "Semantic Context의 캐시"),
    Pattern("VECTOR$*", r"VECTOR\$.*", f"{NL2SQL}, {VECTOR}", "벡터 인덱스(HNSW, IVF)의 저장소"),
    Pattern("SYNTHETIC_DATA$*_STATUS", r"SYNTHETIC_DATA\$\d+_STATUS", NL2SQL, "합성 데이터 생성의 작업 상태. 생성 후 앱이 삭제"),
    Pattern("SYS_RESERVJRNL_*", r"SYS_RESERVJRNL_\d+", PRODUCTIVITY, "RESERVABLE 컬럼의 예약 저널"),
    Pattern("SYS_IOT_OVER_*", r"SYS_IOT_OVER_\d+", GRAPH, "인덱스 구성 테이블의 넘침 영역"),
    Pattern("PYTEST_*", r"PYTEST_.*", "테스트", "통합 테스트가 만들고 삭제하는 전용 테이블"),
)


RENAMED: dict[str, str] = {       # 2026-12-26 에 바꾼 이름 — 그 전의 기록(인계 문서, 저장된 이력)을 읽을 때 쓴다
    "AI_QUERY_LOG": "APP_AI_LOG", "AI_FEEDBACK_LOG": "APP_AI_FEEDBACK", "AI_PROMPT_PRESET": "APP_AI_PRESET", "LIVE_DEMO": "APP_DEMO",
    "POC_STORES": "NLQ_RETAIL_STORE", "POC_PRODUCTS": "NLQ_RETAIL_PRODUCT", "POC_DISPLAYS": "NLQ_RETAIL_DISPLAY", "POC_SALES": "NLQ_RETAIL_SALE",
    "GX_SNS_PERSON": "PGR_SNS_PERSON", "GX_SNS_FOLLOW": "PGR_SNS_FOLLOW", "GX_SNS_POST": "PGR_SNS_POST", "GX_SNS_LIKE": "PGR_SNS_LIKE",
    "GX_BANK_ACCOUNT": "PGR_BANK_ACCOUNT", "GX_BANK_TRANSFER": "PGR_BANK_TRANSFER", "GX_CRS_STUDENT": "PGR_CRS_STUDENT", "GX_CRS_COURSE": "PGR_CRS_COURSE",
    "GX_CRS_PREREQ": "PGR_CRS_PREREQ", "GX_CRS_ENROLL": "PGR_CRS_ENROLL", "DEMO_DV_ORDERS": "JDV_ORDER", "DEMO_DV_ORDER_ITEMS": "JDV_ORDER_ITEM",
    "DEMO_SYN_STORE": "NLQ_SYN_STORE", "DEMO_SYN_VISIT": "NLQ_SYN_VISIT", "DEMO_LOCKFREE_ACCOUNT": "TXN_LOCKFREE_ACCOUNT", "DEMO_LOCKFREE_PLAIN": "TXN_LOCKFREE_PLAIN",
    "DEMO_PRIORITY_ORDERS": "TXN_PRIORITY_ORDER", "DOCUMENTS": "VEC_DOC", "DOC_CHUNKS": "VEC_CHUNK", "DI_SPACE": "DIA_SPACE",
    "DI_SCOPE": "DIA_SCOPE", "DI_SCOPE_DISJOINT": "DIA_SCOPE_DISJOINT", "DI_ORG": "DIA_ORG", "DI_TOPIC": "DIA_TOPIC",
    "DI_DOC": "DIA_DOC", "DI_PROV": "DIA_PROV", "DI_CLAUSE": "DIA_CLAUSE", "DI_LINK": "DIA_LINK",
    "DI_TERM": "DIA_TERM", "DI_TERM_REL": "DIA_TERM_REL", "DI_TERM_USE": "DIA_TERM_USE", "DI_REQ": "DIA_REQ",
    "DI_REQ_LINK": "DIA_REQ_LINK", "DI_CLAUSE_TAG": "DIA_CLAUSE_TAG", "DI_REVISION": "DIA_REVISION", "DI_CHANGE": "DIA_CHANGE",
    "DI_EDGE": "DIA_EDGE", "DI_SCENARIO": "DIA_SCENARIO", "DI_ANSWER": "DIA_ANSWER", "DI_RUN": "DIA_RUN",
    "GX_SNS_GRAPH": "PGR_SNS_GRAPH", "GX_BANK_GRAPH": "PGR_BANK_GRAPH", "GX_CRS_GRAPH": "PGR_CRS_GRAPH", "GX_SNS_PGQ": "PGR_SNS_PGQ",
    "GX_BANK_PGQ": "PGR_BANK_PGQ", "ORDERS_DV": "JDV_ORDER_DV", "CUSTOMERS_DV": "JDV_CUSTOMER_DV", "PRODUCTS_DV": "JDV_PRODUCT_DV",
    "RETAIL_DEMO_PROFILE": "NLQ_RETAIL_PROFILE", "DOC_CHUNKS_HNSW_IDX": "VEC_CHUNK_HNSW", "DOC_CHUNKS_HVI": "VEC_CHUNK_HVI", "DI_DOC_DV": "DIA_DOC_DV",
    "RULE_OWN_PROFILE": "DIA_OWN_PROFILE", "RULE_OWN_GLOSSARY": "DIA_OWN_GLOSSARY", "RULE_GLOSSARY": "DIA_GLOSSARY", "ONNX_TEMP": "VEC_ONNX_FILE",
}


def problem(name: str) -> str | None:
    """이름이 규칙에 어긋나면 까닭 — 규칙에 맞거나 규칙 밖에 두기로 한 것이면 None."""
    if name in EXEMPT or _NAME.fullmatch(name):
        return None
    return f"{name} — <코드>_<묶음>_<대상> 꼴이 아닙니다. 코드는 {', '.join(CODES)} 가운데 하나입니다."


def find(name: str) -> Entry | Pattern | None:
    return TABLES.get(name) or next((p for p in PATTERNS if re.fullmatch(p.regex, name)), None)


async def comment(conn, only: tuple[str, ...] = ()) -> int:
    """테이블 주석을 여기 적은 설명으로 맞춘다 → 바꾼 수. only = 이 테이블들만."""
    have = dict(await T._rows(conn, "SELECT t.table_name, c.comments FROM user_tables t LEFT JOIN user_tab_comments c ON c.table_name = t.table_name"))
    todo = {n: e.desc for n, e in TABLES.items() if e.comment and n in have and have[n] != e.desc and (not only or n in only)}
    for name, desc in todo.items():
        text = desc.replace("'", "''")
        await T._run(conn, f"COMMENT ON TABLE {name} IS '{text}'")          # 이름은 이 모듈의 상수뿐이다
    return len(todo)
