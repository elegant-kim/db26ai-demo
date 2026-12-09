"""기능 레지스트리 — 앱 전 기능의 단일 정본 카탈로그 (2026-09-04 신설, 계획서 3-3).

소비처: 「매뉴얼」 탭의 기능 지도 — "어디에 뭐가 있고 언제 쓰나".
투입 배경: 이 프로젝트를 5개월 만에 열었을 때 **개발자 본인이 무엇을 만들었는지
기억하지 못했다.** investhub 의 featureRegistry.ts 주석이 같은 문제를 이렇게 적고 있다 —
"기능이 많아 관리자조차 저사용 기능을 잊는 문제".

규칙: **새 탭·기능을 만들면 여기 한 줄 추가한다.** 탭 라벨을 바꾸면 `tab_label` 도
글자 그대로 맞춘다 — 화면과 다른 이름이 적혀 있으면 사람이 그 이름으로 화면을 못 찾는다.
정본이 두 곳이 되지 않도록, 이 파일이 기능 카탈로그의 정본이다.

path 형식: 실제 라우트(`/vector?sub=search`) — 기능 지도의 [이동]·⌘K 가 그대로 push 한다.

slides (선택, 7번째 자리): 이 기능을 설명하는 장표의 꼬리표 목록 — `["VS-12", "VS-13"]`.
장표 연동(2026-09-29, P5)의 앵커 정본이 여기다. 페이지 헤더 「장표」 버튼·⌘K·매뉴얼이 같은 값을 본다.
꼬리표는 docs/slides/README.md 규칙(`덱코드-번호`). 덱이 아직 없거나 꼬리표가 덱에 없으면 화면에서 조용히 빠진다
(매뉴얼 › 장표 에 「덱에 없는 꼬리표」로만 보인다) — 문서보다 코드가 먼저여도 앱은 그대로 돈다.
"""
from __future__ import annotations

TAB_LABELS = {
    "nl2sql": "NL2SQL(Select AI)",
    "vector": "AI Vector Search",
    "duality": "JSON Relational Duality",
    "graph": "Property Graph",
    "productivity": "개발생산성 향상",
    "perf": "DB성능관리",
    "agent": "Select AI Agent",
}

# (tab, name, desc, how, path, keyword[, slides])
_F = [
 # ── ① NL2SQL ──────────────────────────────────────────────
 ("nl2sql", "AI 프로필 선택", "Select AI 프로필(LLM 제공자·모델·참조 테이블 묶음) 전환",
  "페이지 우상단 셀렉트 — 모든 서브탭이 같은 프로필을 본다. OCI_SH(SH 8 표, Llama 3.3) / OCI_SH_GPTOSS · OCI_SH_COHERE(같은 표, 다른 모델 — 프로필 비교용) / RETAIL_DEMO(POC_ 4 표). 전부 OCI Generative AI(오사카, 리소스 주체).",
  "/nl2sql?sub=env", "profile 프로필 oci generative ai llama gpt-oss cohere retail select ai"),
 ("nl2sql", "실행 모드 7종", "runsql·showsql·narrate·explainsql·showprompt·summarize·chat",
  "SQL 만 보려면 showsql, 바로 실행하려면 runsql, 생성된 SQL 해설은 explainsql(한국어).",
  "/nl2sql?sub=ask", "action runsql showsql narrate explainsql showprompt summarize chat 모드"),
 ("nl2sql", "환경 — 프로필 · 크리덴셜 · ACL 사슬", "시연의 시작점. 프로필이 무엇을 보는지 → credential_name 의 크리덴셜 → provider_endpoint 호스트의 ACL 을 한 화면에",
  "Select AI 가 돌기 위한 세 조건을 먼저 보여준다. 상태 스트립이 ✓/✗ 로 요약하고, 카드마다 조회 SQL 을 펼쳐 볼 수 있다. ACL 이 없으면 ORA-24247, 키가 틀리면 ORA-20404.",
  "/nl2sql?sub=env", "env environment acl credential 크리덴셜 네트워크 권한 ORA-24247 ORA-20404 진단 환경"),
 ("nl2sql", "새 프로필 만들기 (OCI · OpenAI 호환 · Azure …)", "환경 탭 상태 줄의 버튼 — provider · 모델 · 크리덴셜 · object_list · 플래그를 폼으로 받아 DBMS_CLOUD_AI.CREATE_PROFILE PL/SQL 을 미리보고 실행. OCI Generative AI 는 region 필수(제공 리전만 선택지)",
  "다른 모델·다른 테이블 묶음의 프로필을 만들 때. OCI 는 이미 되는 프로필의 region·구획·크리덴셜(OCI$RESOURCE_PRINCIPAL)을 기본값으로 채운다. 환경 탭이 OCI 프로필의 region·oci_apiformat·크리덴셜 유형(API Key/Resource Principal)도 읽는다. 2026-09-30 PoC 3-A.",
  "/nl2sql?sub=env", "profile create wizard oci generative ai region 프로필 생성 오사카 azure"),
 ("nl2sql", "실제 호출 테스트", "선택한 프로필로 chat 한 번을 보내 크리덴셜 · ACL · LLM 경로가 실제로 통하는지 확인",
  "세 카드가 전부 ✓ 여도 키가 만료됐으면 실패한다 — ENABLED='TRUE' 는 유효성이 아니다. 시연 전에 한 번 눌러 둔다. ?sub=env&run=1 로 바로 돌릴 수 있다.",
  "/nl2sql?sub=env&run=1", "test call 호출 테스트 검증 키 만료 ORA-20404"),
 ("nl2sql", "멀티턴 대화", "Multi Turn · 이어서 질문하기 · 정상답변시 대화초기화 · 새 대화 — DBMS_CLOUD_AI 대화(conversation_id)로 앞 질문을 이어받는다",
  "\"그중 1위 제품만 월별로\" 처럼 앞 답을 가리키는 질문을 할 때. 답변 아래 메타 줄에 conversation_id · elapsed · 모델 · log # 이 보인다. 2026-09-29 PoC 1-A.",
  "/nl2sql?sub=ask", "multi turn 멀티턴 대화 conversation 이어서 새 대화 conversation_id"),
 ("nl2sql", "유통 시연용 샘플 데이터셋 (RETAIL_DEMO_PROFILE)", "제과 유통 합성 데이터 4 테이블(POC_STORES·POC_PRODUCTS·POC_DISPLAYS·POC_SALES, 6만 행) + 한국어 Annotation + 프로필 + 예시 질문 10 — 진열위치 미입력 30% 로 데이터 품질 시연",
  "고객 업무와 닮은 데이터로 시연할 때. 프로필을 바꾸면 질문·Annotation·이력이 전부 따라온다. 적재·원복 sql/seed/retail_demo/. 2026-09-30 PoC 3-B.",
  "/nl2sql?sub=ask&profile=RETAIL_DEMO_PROFILE", "retail 유통 샘플 데이터셋 진열 매장 제품 매출 미입력 dataset"),
 ("nl2sql", "예시 질문 · 저장 프리셋", "DB 표 AI_PROMPT_PRESET 의 질문(제목 + 질문 + 실행 모드) — 화면에서 추가·수정·삭제, 프로필 이름 패턴(%SH%)으로 범위",
  "무엇을 물어야 할지 막힐 때, 시연에서 잘 먹힌 질문을 제목 붙여 저장해 둘 때. 2026-09-29 PoC 1-D — 옛 내장 예시 27건이 시드.",
  "/nl2sql?sub=ask", "sample 예시 질문 데모 preset 프리셋 저장 질문"),
 ("nl2sql", "참조 테이블 · Annotation", "프로필이 보는 테이블의 컬럼 정의와 Display Annotation 일괄 적용/제거",
  "LLM 이 컬럼 의미를 잘못 잡을 때 Annotation 을 붙여 정확도를 올린다. 23ai+ 기능.",
  "/nl2sql?sub=schema", "schema annotation 어노테이션 컬럼 코멘트"),
 ("nl2sql", "답변 피드백 👍/👎", "답변 아래 좋음/나쁨 + 사유 + (나쁨이면) 올바른 SQL → DBMS_CLOUD_AI.FEEDBACK 벡터 인덱스 + AI_FEEDBACK_LOG. 유사 질문의 프롬프트에 예시로 자동 주입",
  "LLM 이 틀린 SQL 을 만들었을 때 고쳐 가르칠 때, 잘 만든 SQL 을 정답 예시로 굳힐 때. 26ai 전용. 등록 후 showprompt 로 주입을 확인한다. 2026-09-30 PoC 1-B.",
  "/nl2sql?sub=ask", "feedback 피드백 좋음 나쁨 thumbs few-shot 예시 정확도 FEEDBACK_VECINDEX"),
 ("nl2sql", "정확도 개선 시나리오 ①②③", "같은 질문을 ① Annotation 없이 → ② Annotation 적용 → ③ 피드백 반영 으로 풀어 3열 비교 + ②/③ showprompt diff 로 피드백 예시가 주입된 자리를 하이라이트",
  "\"Annotation 과 피드백이 정확도를 어떻게 올리나\" 를 한 번에 보여줄 때. 프로필 속성 annotations/comments 를 SET_ATTRIBUTE 로 잠시 끄고 켜며 끝나면 복원(피드백은 기본 삭제). 1분 안팎. 2026-09-30 PoC 2-B·2-C.",
  "/nl2sql?sub=ask", "accuracy 정확도 시나리오 annotation 비교 showprompt diff 프롬프트 주입 few-shot"),
 ("nl2sql", "프로필(모델) 비교 실행", "같은 질문을 고른 프로필 2~3개로 순차 실행 — 프로필마다 모델 · 생성 SQL · 결과 앞 5행 · 생성/실행 소요를 한 열씩. 이력 탭 「프로필(모델)별 소요」 가 누적 평균",
  "\"모델을 바꾸면 SQL 이 어떻게 달라지나, 얼마나 빠른가\" 를 보여줄 때. 같은 테이블을 보는 프로필끼리 비교해야 뜻이 있다(다르면 경고). 2026-09-30 PoC 3-C.",
  "/nl2sql?sub=ask", "compare 비교 프로필 모델 elapsed 속도 벤치마크"),
 ("nl2sql", "Few-shot 일괄 등록", "시연자가 만든 (질문, 정답 SQL, 설명) CSV/JSON/XLSX 를 올려 미리보기 → EXPLAIN PLAN 검증 → positive 피드백으로 일괄 등록(진행률·실패만 재시도) + 등록된 피드백 목록·개별/전체 삭제",
  "인수인계 때 시연자가 검증한 정답 SQL 수십 건을 한 번에 가르칠 때. 행마다 SELECT AI 가 1회 돌아 수 초씩 걸린다. 2026-09-30 PoC 2-A.",
  "/nl2sql?sub=fewshot", "few-shot fewshot 일괄 등록 업로드 csv xlsx 피드백 목록 전체 삭제 정확도"),
 ("nl2sql", "질의 이력", "모든 Select AI 호출(질문·후속 버튼·SELECT AI 직접 실행)이 AI_QUERY_LOG 에 남는다 — 요약 카드 · 프로필(모델)별 소요 · 필터(질문·기간·프로필·액션·상태·피드백) · 행 클릭 상세",
  "\"아까 그 질문 SQL 이 뭐였지\", \"실패한 호출은 왜 실패했나\"(ORA 오류 전문이 남는다), \"모델별로 얼마나 걸리나\". 2026-09-29 PoC 1-C. ?sub=history&run=1 로 바로 조회.",
  "/nl2sql?sub=history&run=1", "history 이력 로그 log 질의 기록 elapsed 실패 원인 ai_query_log"),
 ("nl2sql", "SQL 직접 실행", "화면 하단 입력창에서 SELECT 문을 직접 실행",
  "AI 가 만든 SQL 을 손봐서 다시 돌려볼 때. SELECT 로 시작하는 문장만 허용(WITH 도 거부).",
  "/nl2sql?sub=ask", "execute sql select 직접 실행"),
 ("nl2sql", "실행계획", "생성된 SQL 의 EXPLAIN PLAN 조회",
  "AI 가 만든 SQL 이 인덱스를 타는지 확인할 때.",
  "/nl2sql?sub=ask", "explain plan 실행계획 dbms_xplan"),

 # ── ② AI Vector Search ────────────────────────────────────
 ("vector", "환경 — 이 DB 에 무엇이 준비돼 있나", "VECTOR 타입 테이블 · DB 안 ONNX 모델 · HNSW/Hybrid Vector Index 를 시연 시작 전에 한 화면에서",
  "시연의 시작점(기본 진입). 준비 상태 한눈에 → ① 벡터를 담는 테이블 → ② 텍스트를 벡터로 바꾸는 모델(「이 문장을 벡터로」 실제 호출) → ③ 인덱스 2종. 값마다 뜻이 붙어 있어 보는 사람이 그대로 이해한다. 바꾸는 것은 「내부」에서.",
  "/vector?sub=env", "env environment 환경 준비 상태 vector table onnx index"),
 ("vector", "내부 — 테이블·인덱스 조회", "DOCUMENTS/DOC_CHUNKS 테이블 생성·삭제·정의·데이터·인덱스 조회",
  "벡터 저장소가 실제로 어떤 테이블·인덱스로 되어 있는지 보여줄 때. DBA 가 반드시 묻는 것.",
  "/vector?sub=internals", "table 테이블 인덱스 정의 doc_chunks documents"),
 ("vector", "적재 — PDF 업로드 파이프라인", "PDF → 텍스트 추출(앱) → 청킹(앱 또는 DB 의 UTL_TO_CHUNKS — 고른다) → 임베딩(UPDATE … VECTOR_EMBEDDING) → 인덱싱(SYNC_INDEX), SSE 진행률",
  "새 문서를 넣을 때. 5단계가 실시간으로 보이고, 끝나면 단계 라벨을 눌러 실행된 SQL 과 결과 표본(청크 3개 · 벡터 앞 8차원 · 인덱스 조각 수)을 펼친다.",
  "/vector?sub=load", "upload pdf 업로드 청킹 임베딩 chunk"),
 ("vector", "비정형 문서 검색", "4가지 모드로 문서 검색 + RAG 답변 생성",
  "이 탭의 핵심. 같은 질문을 모드만 바꿔 물어보면 차이가 바로 드러난다.",
  "/vector?sub=search", "search rag 검색 질문 유사도"),
 ("vector", "검색 모드 — 벡터", "VECTOR_DISTANCE 코사인 유사도 (의미 검색)",
  "단어가 달라도 의미가 같으면 찾는다. 키워드 검색과 비교해 보여줄 때 기준선.",
  "/vector?sub=search", "vector 벡터 의미 semantic cosine"),
 ("vector", "검색 모드 — 키워드", "Oracle Text CONTAINS + SCORE (인덱스 없으면 LIKE 폴백)",
  "전통적 검색. 정확한 단어가 있어야 찾는다 — 벡터 검색의 대조군.",
  "/vector?sub=search", "keyword contains score oracle text 키워드"),
 ("vector", "검색 모드 — 수동 하이브리드", "단일 SQL 에서 CONTAINS + VECTOR_DISTANCE 를 직접 가중합",
  "hybrid = 0.7×벡터유사도 + 0.3×키워드점수 를 앱이 SQL 로 짠 것. 23ai 어디서나 되는 방식 — 26ai 의 Hybrid Vector Index 와 나란히 보여준다.",
  "/vector?sub=search&mode=hybrid", "hybrid 하이브리드 가중합 결합"),
 ("vector", "검색 모드 — Hybrid Vector Index (26ai)", "CREATE HYBRID VECTOR INDEX 하나 + DBMS_HYBRID_VECTOR.SEARCH 로 텍스트·벡터 융합",
  "26ai 의 대표 기능. 텍스트 컬럼 하나에 인덱스 하나를 만들면 DB 가 청킹·임베딩·인덱싱·융합을 다 한다. 융합 점수·벡터 점수·텍스트 점수가 청크마다 보인다.",
  "/vector?sub=search&mode=hvi", "hybrid vector index 하이브리드 인덱스 26ai DBMS_HYBRID_VECTOR fusion rrf"),
 ("vector", "질문 다듬기 · 재정렬", "LLM 이 질문을 문서 말투로 바꿔 쓴 뒤 찾고(다듬기), 검색이 가져온 후보를 다시 고른다(재정렬) — 스위치 둘, 기본은 끔",
  "「벌금」 처럼 문서에 없는 말로 물었을 때, 또는 맞는 조각이 4~10위에 묻혔을 때. 끈 결과와 켠 결과를 나란히 보여 준다 — 다듬은 문장 · 조각마다 「검색 4위 → 1위」 · 단계별 걸린 시간이 화면에 남는다. LLM 을 한 번씩 더 부른다.",
  "/vector?sub=search&rewrite=1&rerank=1", "rewrite rerank 질문 다듬기 재정렬 재작성 리랭크 query"),
 ("vector", "문서 고르기", "검색을 문서 하나로 좁힌다 — 네 방식 모두",
  "문서가 여럿일 때 다른 문서의 조각이 섞이는 것을 막는다. 의미 검색은 이때 그 문서의 조각만 놓고 정확 검색한다(실행된 SQL 에 그대로 보인다).",
  "/vector?sub=search", "doc filter 문서 고르기 필터 doc_id"),
 ("vector", "Hybrid Vector Index 안 들여다보기", "내부 테이블 12개 · 자주 나온 단어 15 · 조각 표본 5 — 인덱스 하나가 실제로 무엇을 만들어 놓았나",
  "DBA 가 \"인덱스 안에 뭐가 있냐\"고 물을 때. 단어가 조사 붙은 채 저장되는 것($I)과 조각마다 벡터가 있는 것($VR)이 그대로 보인다.",
  "/vector?sub=internals", "hybrid index internals 내부 토큰 조각 $I $VR ivf"),
 ("vector", "Hybrid Vector Index 생성", "「환경」 탭에서 인덱스 상태 확인 · 생성(옛 Oracle Text 인덱스 대체)",
  "청크 수 × 0.2초. 업로드마다 CTX_DDL.SYNC_INDEX 로 새 청크가 반영된다. 실행되는 DDL 이 화면에 남는다.",
  "/vector?sub=env", "hybrid vector index create 생성 ctx_ddl sync"),
 ("vector", "실행계획 — 술어 하나가 계획을 바꾼다", "같은 벡터 검색을 WHERE embedding IS NOT NULL 유무로 EXPLAIN 해 나란히",
  "2026-09-08 까지 앱의 검색 SQL 은 이 술어 때문에 HNSW 인덱스를 한 번도 안 탔다. 술어가 붙은 쪽은 표 전체를 읽고(TABLE ACCESS FULL, 지금 데이터에서는 HNSW SCAN PRE-FILTER) 없는 쪽은 VECTOR INDEX HNSW SCAN 하나인 것을 보여준다.",
  "/vector?sub=internals", "explain plan 실행계획 hnsw approx 근사 술어"),
 ("vector", "검색 모드 — 비교", "키워드·벡터를 동시에 실행해 좌우로 나란히 표시",
  "차이를 한 화면에서 보여줄 때 가장 설득력 있다. RAG 답변은 생성하지 않아 빠르다(40~70ms).",
  "/vector?sub=search", "compare 비교 좌우"),
 ("vector", "임베딩 설정", "DB 내장(ONNX) ↔ 외부 API 런타임 전환, 모델 선택",
  "같은 질문을 다른 임베딩 모델로 돌려 결과 차이를 보여줄 때. ⚠ 차원이 다른 모델로 바꾸면 HNSW 인덱스 재생성이 필요하다.",
  "/vector?sub=internals", "embedding onnx 임베딩 모델 전환 e5"),
 ("vector", "ONNX 모델 관리", "DB 내 ONNX 모델 목록·상세·테스트 임베딩·업로드·OML Cloud 로드·삭제",
  "\"임베딩이 DB 안에서 돈다\"를 증명할 때. 테스트 임베딩이 차원과 소요시간을 보여준다.",
  "/vector?sub=internals", "onnx model 모델 적재 테스트 차원"),
 ("vector", "실행 쿼리 확인", "V$SQL 에서 방금 돈 벡터 쿼리 원문 조회",
  "화면 뒤에서 어떤 SQL 이 돌았는지 보여줄 때. 데모의 신뢰도를 크게 올린다.",
  "/vector?sub=internals", "v$sql recent query 실행 쿼리"),

 # ── ③ JSON Relational Duality ─────────────────────────────
 ("duality", "Duality View 생성/삭제", "관계형 테이블 위에 JSON 문서 뷰를 만든다",
  "시작점. CUSTOMERS_DV·PRODUCTS_DV 두 개가 생긴다. 데이터 복제가 없다는 점이 핵심.",
  "/duality?sub=views", "duality view 생성 json 이중성"),
 ("duality", "관계형 vs JSON 비교", "같은 데이터를 SQL JOIN 과 JSON 문서로 나란히 조회",
  "\"하나의 데이터, 두 개의 얼굴\"을 보여주는 화면.",
  "/duality?sub=compare", "compare 관계형 json 비교 join"),
 ("duality", "JSON 문서 CRUD", "JSON 문서를 조회·수정하면 관계형 테이블에 그대로 반영",
  "JSON 을 고쳤는데 테이블이 바뀌는 것을 보여줄 때. Duality 의 진짜 가치.",
  "/duality?sub=crud", "crud 수정 update 문서 json"),
 ("duality", "ETag 동시성 제어", "낙관적 동시성 — 두 사용자가 같은 문서를 고칠 때 충돌 재현",
  "실제 서비스에서 왜 안전한지 설명할 때. ETag 불일치로 뒤늦은 수정이 거부된다.",
  "/duality?sub=etag", "etag 동시성 낙관적 충돌 concurrency"),
 ("duality", "실행 쿼리 확인", "V$SQL 에서 Duality 관련 최근 쿼리 조회",
  "JSON 조회가 실제로 어떤 SQL 로 도는지 보여줄 때.",
  "/duality?sub=views", "v$sql 실행 쿼리"),

 # ── ④ Property Graph — 예: OCI 인프라 관계 (2026-11-28 개편, 11-30 현황·변경 이력은 ⑤ 로) ──
 ("graph", "그래프 탐색 (3D · 2D)", "예: OCI 인프라 — 리소스가 점, '쓴다·안에 있다' 가 선. 3D 는 돌려 보다 노드를 누르면 이웃이 펼쳐지고, 2D 구성도는 포함을 상자로 그린다 — 누를 때마다 SQL/PGQ 한 문장",
  "이 탭의 주인공. 프로젝트 → 리소스 → 관계 순으로 펼치고, [영향 범위 보기] 로 여러 단계 떨어진 리소스까지 강조한다. 오른쪽에 방금 실행한 MATCH 문.",
  "/graph?sub=explore&run=1", "3d 2d 구성도 상자 입체 그래프 탐색 시각화 노드 펼치기 영향 범위 match oci 인프라"),
 ("graph", "질문 (Select AI → SQL/PGQ)", "관계를 자연어로 물으면 Select AI 가 그래프 질의(GRAPH_TABLE … MATCH)를 만들고 앱이 실행 — 결과는 가림",
  "\"이걸 쓰는 리소스는?\" \"지우면 무엇이 영향받나?\" — 안내문을 끄면 틀리는 것까지 보여 주면 LLM 에게 무엇이 필요한지가 전해진다.",
  "/graph?sub=ask&run=1", "자연어 질문 select ai sql/pgq 그래프 질의 프로필 안내문"),
 ("graph", "JOIN vs SQL/PGQ 비교", "같은 질문 3개를 기존 JOIN 과 그래프 질의로 각각 실행 — 그래프 정의(DDL)·생성/삭제도 여기",
  "Property Graph 가 무엇인지 소개할 때. 3번 「쓰는데 접속 허용이 없는 연결」 이 하이라이트 — 접속 장애의 원인을 질의로 찾는다.",
  "/graph?sub=pgq&run=1", "compare join pgq 비교 graph_table ddl 그래프 생성"),
 ("graph", "샘플 환경 ↔ 실제 환경 · 시연 모드", "같은 화면이 가상 회사 샘플(기본)과 수집된 실제 OCI 환경을 본다. 시연 모드는 OCID·IP·이메일을 가린다",
  "고객 시연은 샘플로. 실제 환경은 설정 ENV_SCHEMA 가 있어야 켜진다. 생산성 › OCI 환경 모니터링의 [그래프] 로 넘어오면 잠깐 그쪽 출처로 바뀐다(기본값은 그대로).",
  "/graph?sub=explore", "샘플 실제 ocienv 가림 시연 모드 mask"),
 ("graph", "실행 쿼리 확인", "V$SQL 에서 ENV_GRAPH 관련 최근 쿼리 조회 — 페이지 우상단 버튼",
  "그래프 질의가 실제로 어떤 SQL 인지 보여줄 때.",
  "/graph?sub=pgq", "v$sql 실행 쿼리 graph_table"),

 # ── ⑤ 개발생산성 향상 (+ OCI 환경 모니터링, 2026-11-30) ─────────────
 ("productivity", "Lock-Free Reservations", "동시 차감 시뮬레이션 — 잠금 경합 없이 잔액을 예약",
  "여러 세션이 같은 잔액을 동시에 차감할 때, 기존 방식은 잠금 대기가 생기지만 26ai 는 예약으로 처리한다. CHECK 제약 위반도 재현된다.",
  "/productivity?sub=lockfree", "lock free reservation 동시 차감 잠금 예약"),
 ("productivity", "Priority Transactions", "우선순위 충돌 시뮬레이션 — 높은 우선순위가 낮은 쪽을 선점",
  "긴급 트랜잭션이 일반 트랜잭션에 막히지 않아야 할 때.",
  "/productivity?sub=priority", "priority transaction 우선순위 선점"),
 ("productivity", "OCI 환경 모니터링 — 현황", "회사 테넌시 중 내 컴파트먼트: 마지막 수집·켜져 있는 것·코드 밖 리소스·점검 결과·프로젝트별",
  "\"무엇이 켜져 있고 무엇이 남았나\" 를 볼 때. 기본은 실제 환경(시연 모드면 가림). 프로젝트 행을 누르면 그 프로젝트의 리소스로, [그래프] 는 Property Graph 에서 관계를 연다.",
  "/productivity?sub=oci&part=status", "oci 환경 모니터링 현황 점검 켜짐 수작업 컴파트먼트 테넌시"),
 ("productivity", "OCI 환경 모니터링 — 리소스", "프로젝트 → 컴파트먼트 → 리소스 목록 — 필터(프로젝트·종류·관리 주체·상태)·태그(Purpose·AutoStop·ExpiryDate) 누락",
  "특정 리소스를 찾거나 Purpose 없는 것·코드 밖 것을 추릴 때. 행을 누르면 OCID·details 가 펼쳐진다.",
  "/productivity?sub=oci&part=resources", "리소스 목록 필터 태그 purpose 관리 주체 terraform 수작업"),
 ("productivity", "OCI 환경 모니터링 — 변경 이력", "수집 회차마다 생김·바뀜·지워짐 — 바뀐 항목은 전 → 후",
  "\"지난 수집 뒤 무엇이 달라졌나\" 를 볼 때. 실제 환경은 주 1회 수집이라 두 번째 수집부터 쌓인다(0건이어도 회차 표는 보인다).",
  "/productivity?sub=oci&part=history", "변경 이력 회차 생김 바뀜 지워짐 change history diff"),
 ("productivity", "OCI 환경 모니터링 — 질문", "상태를 자연어로 — Select AI 가 SQL 을 만들어 실행(기한 지남·변경·프로젝트별 집계)",
  "목록을 뒤지기보다 바로 묻고 싶을 때. 만들어진 SQL 이 같이 보인다. 관계 질문은 Property Graph › 질문(그래프로) 쪽이 맞다.",
  "/productivity?sub=oci&part=ask", "자연어 질문 select ai sql 점검 기한 변경 집계"),
 ("productivity", "실행 쿼리 확인", "V$SQL 에서 시뮬레이션 관련 최근 쿼리 조회 — OCI 환경 모니터링에서는 ENV_ 표 쿼리",
  "시뮬레이션이(또는 모니터링 화면이) 실제로 어떤 SQL 을 돌렸는지 확인할 때.",
  "/productivity?sub=lockfree", "v$sql 실행 쿼리"),

 # ── ⑥ DB성능관리 (2026-12-03 옛 「AWR 분석」, 2026-12-04 서브탭 6개로 재편) ─────────
 ("perf", "서브탭 6개 — 일의 순서", "0.수집-가이드 → 1.분석 → 2.진단결과 → 3.보고서, 그리고 참고-KMS · SQL튜닝. 지금 동작하는 것은 「0.수집-가이드」 · 「1.분석」 · 「2.진단결과」 · 「3.보고서」 · 「참고-KMS」 이고 SQL튜닝은 들어올 내용과 구축 단계를 보여 준다",
  "하는 일은 정기 점검(Health Check)과 급한 AWR 분석 — 받은 자료를 넣으면 분석해서 보고서를 만드는 것이 목표다. 설계는 docs/design/07_DB성능관리_설계서.md. 옛 주소 /awr 과 옛 서브탭 주소는 새 자리로 넘어온다.",
  "/perf", "db 성능관리 perf 정기 점검 health check awr 분석 수집 진단결과 보고서 kms sql 튜닝"),
 ("perf", "사용 설명서 — 그림으로 따라 하기", "DB성능관리 설명서 다섯 편 — ① 처음 시작(표본으로 10분 한 바퀴) · ② 정기 점검 · ③ 급한 AWR 분석(일의 순서대로) · ④ 참고-KMS · 판정 기준 · ⑤ 이럴 땐 · 말 풀이. 그림의 번호가 글의 번호와 맞고, 글 속 링크가 그 화면 · 표본을 바로 연다",
  "처음이면 ① 처음 시작부터. 일하다 막히면 DB성능관리 머리의 「사용 설명서」 단추 — 지금 서브탭에 맞는 설명서의 그 대목을 연다. 문서는 docs/guides/05~09, 그림은 지어낸 표본 화면이다.",
  "/manual?sub=guide&doc=perf-start", "사용 설명서 매뉴얼 도움말 따라 하기 처음 시작 표본 정기 점검 급한 awr 분석 참고-kms 판정 기준 이럴 땐 말 풀이 용어 faq"),
 ("perf", "참고-KMS — 지식 라이브러리", "진단 · 분석 · 튜닝에 쓰는 지식을 주제별로 정리한 참고서. 개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전(대기 이벤트 · 지표 · 오류) · 용어집. 본문까지 찾고 SQL 은 복사해 쓴다",
  "현장에서 '이 이벤트가 뭐였지', '락 걸린 세션 찾는 SQL', 'AWR 의 이 표는 어떻게 읽지' 를 찾을 때. DB · 네트워크 없이 열린다. 실제 라이브러리는 콘텐츠 폴더가 연결된 곳(Mac)에서 열리고, 그 밖에서는 표본으로 화면만 본다.",
  "/perf?sub=kms", "kms 지식 라이브러리 대기 이벤트 사전 용어집 sql 스크립트 체크리스트 awr 읽기 실행 계획 exadata rac 진단 방법 dba_hist"),
 ("perf", "참고-KMS — 쓰고 고치기 · 빠른 추가", "이 Mac 에서 연 앱에서는 지식 라이브러리를 앱에서 쓴다 — 빠른 추가(붙여 넣고 초안으로, n 키) · 편집기(종류별 틀 · 미리보기 · SQL 구문 검사, e 키) · 용어 더하기 · 고치기 · 지우기",
  "현장에서 찾은 SQL · 메모를 그 자리에서 넣어 둘 때, 보던 항목을 고칠 때. 고치거나 지우기 전의 글은 라이브러리 폴더의 _지난판 에 남는다. 운영 사이트 · 표본 화면에는 단추가 없다.",
  "/perf?sub=kms", "kms 쓰기 고치기 빠른 추가 초안 편집기 용어 더하기 지난판 sql 구문 검사 새 항목"),
 ("perf", "참고-KMS — 판정 기준", "2.진단결과의 규칙이 쓰는 기준 — 규칙마다 잰 것 · 선(주의 · 문제) · 출처 · 어디서 온 기준 · 검증 상태, 그리고 적용하지 않은 기준. 이 Mac 에서 연 앱에서는 선 · 기준 버전 · 메모 · 같이 볼 항목 · 권고를 고친다",
  "보고서 · 사내 기준에서 본 선을 규칙에 넣거나 한 사이트에 맞지 않는 선을 고칠 때. 고친 기준은 라이브러리 폴더의 판정기준.json 에만 있고(저장소 밖) 이 Mac 에서 연 화면의 판정 · 보고서에만 쓰인다. 운영 사이트는 코드의 기준을 읽기로 보여 준다. 2.진단결과의 항목에서 「판정 기준 보기」 로 온다.",
  "/perf?sub=kms&part=criteria", "판정 기준 임계값 문턱값 선 출처 검증 상태 어디서 온 기준 받은 자료 일반 지식 oracle 문서 적용하지 않은 기준 권고 고치기 판정기준.json"),
 ("perf", "0.수집-가이드 — 요청 목록 · 안내문", "정기 점검 / 급한 AWR 분석별로 받을 것(무엇을 · 왜 · 지금 읽나)과 그대로 복사해 보내는 안내문, AWR 리포트 뽑는 표준 방법, 받은 뒤 확인할 것",
  "고객에게 자료를 요청할 때. 급한 분석은 문제 구간과 견줄 정상 구간을 같이 받는다(링크의 kind=awr). 수집 스크립트 원본은 앱에 없다 — 안내문에 따로 첨부한다.",
  "/perf?sub=collect", "수집 요청 안내문 정기 점검 health check awr sar exawatcher oswatcher exachk 문제 구간 정상 구간 awrrpti"),
 ("perf", "2.진단결과 — 정기 점검: 규칙 전부", "1.분석에 넣은 자료(AWR 리포트 · sar.sh · EXAchk)를 규칙이 판정 — 영역마다 문제 · 주의 · 양호 · 판정하지 못함, 항목마다 근거 · 권고 · 기준(선마다 출처 · 검증 상태). 사람이 채택 · 기각 · 직접 추가. LLM 을 거치지 않는다",
  "정기 점검 결과서를 쓰기 전에 무엇을 올릴지 정할 때. 값은 가장 바쁜 1시간과 「주의 선을 넘은 시간」 으로 잰다. 정한 것은 이 브라우저에만 남는다. 링크(run=hc)는 지어낸 숫자의 Exadata 2노드 한 벌.",
  "/perf?sub=findings&run=hc", "진단결과 판정 규칙 기준 임계값 문턱값 채택 기각 직접 추가 정기 점검 health check 문제 주의 양호 판정하지 못함 권고 검증 상태"),
 ("perf", "2.진단결과 — 급한 분석: 두 구간 좁히기", "정상 구간 대 문제 구간을 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정 순으로 좁힌다 — 단계마다 늘어난 것을 큰 것부터 판정하고, 부하가 그대로면 문제로 올리지 않는다",
  "급한 AWR 분석에서 원인을 좁힐 때. 구간은 1.분석 › 두 구간 비교에서 바꾸면 따라온다. 링크(run=urgent)는 SQL 하나가 건당 길어진 지어낸 이야기.",
  "/perf?sub=findings&run=urgent&part=narrow", "두 구간 좁히기 급한 분석 원인 장애 평소 대비 부하 시간 구성 대기 이벤트 sql 건당 실행계획 바뀐 파라미터 진단결과"),
 ("perf", "2.진단결과 — EXAchk 항목 고르기", "EXAchk 의 CRITICAL · FAIL · WARNING 중 보고서에 올릴 것을 고르고 중요도(상 · 중 · 하)와 서비스 중 조치 가능 여부를 붙인다. 결과는 EXAchk 의 판정 그대로",
  "정기 점검 결과서의 구성 점검 부분을 정할 때. 처음 고른 것(CRITICAL · FAIL)과 중요도는 제안이다.",
  "/perf?sub=findings&run=hc&part=exachk", "exachk 항목 고르기 중요도 서비스 중 조치 온라인 critical fail warning 보고서 구성 점검"),
 ("perf", "3.보고서 — 정기 점검 결과서 · 급한 분석 보고", "2.진단결과에서 채택한 것과 절마다 정해 둔 차트 · 표로 보고서 초안 — HTML 하나(차트가 안에, 인쇄하면 PDF) · Markdown + 차트 SVG(zip). DB · 인스턴스 · 서버 · 셀 이름과 도메인은 별칭으로 바꾸고 남은 이름을 경고한다. LLM 을 거치지 않는다",
  "진단결과를 정한 뒤 고객에게 낼 초안을 만들 때. 정하지 않은 문제 · 주의를 「확인 전」 으로 같이 담을 수 있고, 자료가 모르는 말(스키마 · 업무 이름)은 「더 바꿀 말」 로 가린다. 설정은 이 브라우저에만, 서버는 보고서를 남기지 않는다. 링크(run=hc)는 지어낸 숫자의 Exadata 2노드 한 벌, run=urgent 는 급한 분석 보고.",
  "/perf?sub=report&run=hc", "보고서 결과서 정기 점검 결과서 급한 분석 보고 초안 html pdf 인쇄 markdown zip 별칭 이름 바꾸기 비식별 가리기 차트 svg"),
 ("perf", "정기 점검 한 벌 — AWR · sar.sh · EXAchk 를 한 화면에", "정기 점검 자료 폴더(AWR 리포트 · 서버 자원 로그 sar.sh · EXAchk 결과)를 섞인 채로 넣으면 서버가 종류를 알아보고 개요 한 장(자료마다의 요약 줄 · 먼저 볼 것) + 자료마다의 화면으로 모은다. LLM 을 거치지 않는다",
  "정기 점검 자료를 받자마자 한 번에 훑을 때 — 피크 시각의 AWR 부하 · 서버 CPU · EXAchk 의 CRITICAL · FAIL 을 한 화면에서. 읽지 않는 파일은 「읽으면서 걸러 낸 것」 에 까닭과 함께 남는다. 링크(run=hc)는 지어낸 숫자의 Exadata 2노드 한 벌을 연다. 고객 자료 넣기는 PERF_UPLOAD=on 인 서버(로컬)에서만.",
  "/perf?sub=analyze&input=bundle&run=hc", "정기 점검 health check 한 벌 awr sar sar.sh exachk 개요 자료 폴더 zip 섞어 넣기 exadata 표본"),
 ("perf", "서버 자원 로그(sar.sh) — DB 서버 · 스토리지 서버", "Exadata 의 sar.sh 로그(여러 날 · 여러 파일) → DB 서버(CPU 분포 · 시간대별 · 날마다 겹쳐 보기 · Run queue · 메모리 · 네트워크)와 스토리지 서버(셀별 CPU · Flash · Disk 처리량 · IOPS · 사용률 · 서비스 시간). 옛 판 sar.sh 도 읽는다",
  "CPU 가 매일 같은 시간에 오르나(업무 · 배치 피크), 짧은 피크가 평균에 묻혔나(95% 지점 · 최대), 셀끼리 고른가를 볼 때. 값이 모두 0 인 줄(그 순간의 수집 실패)은 빼고 끊긴 시간은 빈칸으로 둔다. 링크(run=sar)는 지어낸 사흘치 로그.",
  "/perf?sub=analyze&input=bundle&run=sar&screen=host", "sar sar.sh 서버 자원 로그 os cpu 사용률 run queue 메모리 swap 셀 cell flash disk iops svctm 서비스 시간 roce infiniband pmem exadata"),
 ("perf", "EXAchk 결과 — 점검 결과 · 항목별 상세", "EXAchk 결과 zip(또는 풀어 둔 upload 폴더) → 건강 점수 · 결과별 점검 수 · CRITICAL · FAIL 표(점검마다 한 줄, 난 곳을 모아) · MAA 점수표 · 인프라 구성, 그리고 점검 하나의 상세 출력 · 조치 전문",
  "EXAchk 를 받았을 때 먼저 볼 것을 추리고, 조치 글을 그대로 옮겨 쓸 때. 결과는 EXAchk 의 판정 그대로다(이 앱의 판정은 2.진단결과 단계). 여러 번 돈 결과는 가장 나중 것만 본다. 링크(run=exachk)는 지어낸 결과.",
  "/perf?sub=analyze&input=bundle&run=exachk", "exachk 점검 결과 건강 점수 critical fail warning maa 권고 조치 action repair exadata 구성 점검 health check"),
 ("perf", "두 구간 비교 — 정상 구간 대 문제 구간", "급한 AWR 분석에서 문제 구간과 정상 구간의 AWR 리포트를 나란히 — 평균 활성 세션 · 시간 구성(DB CPU · wait class) · 대기 이벤트 · Top SQL · Load Profile · 인스턴스의 증감(모두 초당), 한쪽에만 보인 대기 · SQL, 바뀐 초기화 파라미터",
  "\"평소와 무엇이 달라졌나\" 를 볼 때. 구간은 처음에 서버가 고른다 — 리포트가 폴더 둘이면 그 폴더(이름의 정상 · 문제), 아니면 시간이 떨어진 묶음, 아니면 부하가 가장 높았던 자리와 지난주 · 전날 같은 시각. 화면에서 시작 · 끝을 바꾸고 맞바꾼다. 시간 구성은 포그라운드 wait class 표로 더해 DB Time 과 맞춘다. 링크(run=urgent)는 지어낸 숫자의 급한 분석 — SQL 하나가 실행 횟수는 그대로인데 건당이 길어졌고 그 사이 파라미터 하나가 바뀌었다.",
  "/perf?sub=analyze&input=bundle&run=urgent&screen=compare", "두 구간 비교 정상 구간 문제 구간 급한 분석 장애 비교 전후 비교 증감 차이 배율 새로 나타난 sql 대기 이벤트 바뀐 파라미터 init.ora awr diff 평소 대비"),
 ("perf", "SQL 추적 — SQL 하나를 구간 전체에서", "AWR 리포트 여러 장에서 경과시간이 큰 SQL 12개 중 하나를 골라 인스턴스별 경과시간 · 건당 · 실행 횟수 · DB Time 대비의 흐름을 본다",
  "실행 횟수는 그대로인데 건당 시간이 뛴 구간(실행계획 · 데이터량 · 대기 변화)을 찾을 때. 실행 0회인 구간이 있으면 한 번이 스냅샷 구간을 넘겨 도는 SQL 이다.",
  "/perf?sub=analyze&input=bundle&run=1&screen=sqltrack", "sql 추적 sql id 건당 경과시간 실행 횟수 plan 변화 장시간 sql top sql 흐름"),
 ("perf", "Exadata — 스마트 스캔 · 셀 I/O · 구성", "AWR 리포트 여러 장의 Exadata 숫자(DB 쪽 cell 통계 + 리포트 끝의 Exadata 구역)를 시간 순으로 — 스마트 스캔 대상 · Passthru 와 그 까닭 · 줄인 전송 · Storage Index · 압축, 단일 블록 읽기를 어디서 읽었나(Flash · PMEM · 디스크), 셀 서버 I/O(디스크 종류별 · 셀 CPU · 같이 쓰는 DB), 오프로드 대상이 큰 SQL, 구성, 이상치",
  "Exadata 정기 점검에서 스마트 스캔이 제 일을 했나, Flash 가 단일 블록 읽기를 받아 주나, 어느 셀 · 디스크가 튀었나를 볼 때. 셀 쪽 숫자는 셀 전체의 것이라 같은 셀을 쓰는 다른 DB · ASM 의 I/O 도 들어 있다. 스마트 스캔이 돌지 않은 리포트는 비율에서 뺀다. 11g 리포트는 셀 구역이 없어 DB 쪽 통계로만. 링크(run=1)는 지어낸 숫자의 셀 3대.",
  "/perf?sub=analyze&input=bundle&run=1&screen=exadata", "exadata 엑사데이터 smart scan 스마트 스캔 offload 오프로드 passthru storage index 스토리지 인덱스 flash cache 플래시 캐시 pmem hcc 압축 cell 셀 interconnect 이상치 outlier cellsrv"),
 ("perf", "AWR 리포트 여러 장 분석", "스냅샷마다 · 인스턴스마다 한 장씩 뽑은 AWR HTML 리포트 묶음(파일 · 폴더 · zip) → 개요 · 부하 · 대기 · Top SQL · SQL 추적 · OS·메모리 화면 6개(Exadata 면 「Exadata」 하나 더). 리포트 한 장이 시간축의 한 점이다. LLM 을 거치지 않는다",
  "정기 점검에서 받은 AWR 을 한 번에 볼 때 — 피크가 언제였나, 어느 노드가 올랐나, 그 시각에 어느 대기 · 어느 SQL 이 늘었나, 빠진 구간이 있나. 링크(run=1)는 지어낸 숫자의 2노드 RAC 47장을 연다. 고객 자료 넣기는 PERF_UPLOAD=on 인 서버(로컬)에서만. 19c 리포트로 확인(11.2 는 Top 이벤트 · 대기 클래스 · 파라미터 표를 아직 못 읽는다 · 12c · awrgrpt 미검증).",
  "/perf?sub=analyze&input=bundle&run=1", "awr html 리포트 여러 장 스냅샷 정기 점검 health check 추이 피크 평균 활성 세션 aas wait class top sql host cpu rac 인스턴스 표본"),
 ("perf", "AWR 수집 결과(csv.zip) 보기", "수집 스크립트가 AWR 을 CSV 로 내린 묶음 → 개요 · 부하 · 대기 · Top SQL · 메모리 · ASH 화면 6개. 인스턴스 · 기준 · 시계열 묶음을 골라 본다. LLM 을 거치지 않는다",
  "수집 스크립트를 돌릴 수 있는 곳에서 받은 묶음일 때 — ASH · 메모리 권고 · 기준 12개의 Top SQL 까지 들어 있다. 링크(run=csv)는 지어낸 숫자의 묶음을 연다. 넣는 곳은 AWR 리포트와 같다(종류는 알아서 구분).",
  "/perf?sub=analyze&input=bundle&run=csv", "awr csv zip 수집 결과 묶음 부하 대기 이벤트 top sql ash 메모리 advisory load profile 시계열 표본"),
 ("perf", "LLM 리포트 분석(시연용)", "AWR HTML 리포트 한 건 업로드 → 23개 섹션 파싱 → LLM 이 8개 섹션 보고서 생성",
  "LLM 이 성능 리포트를 읽고 진단하는 것을 시연할 때. 최대 20MB. 리포트 원문이 LLM 으로 가므로 고객 자료에는 쓰지 않는다 — 고객 자료는 「자료 분석」 쪽.",
  "/perf?sub=analyze&input=html", "awr 성능 분석 리포트 튜닝 llm ai 시연"),
 ("perf", "카테고리 점수 · 액션 아이템", "7개 카테고리 0-100점 + 우선순위별 조치 목록",
  "\"어디가 문제인가\"를 한눈에 볼 때. 각 액션에 근거(evidence)가 붙는다.",
  "/perf?sub=analyze&input=html", "score 점수 action item 액션 우선순위"),
 ("perf", "후속 질문", "분석 결과에 대해 이어서 질문",
  "보고서만으로 부족할 때. 원본 AWR 을 컨텍스트로 답한다.",
  "/perf?sub=analyze&input=html", "followup 후속 질문"),
 ("perf", "AWR 원본 보기", "업로드한 AWR HTML 원문을 그대로 열람",
  "AI 분석의 근거를 원문에서 확인할 때.",
  "/perf?sub=analyze&input=html", "source 원본 html"),

 # ── ⑦ Select AI Agent (Phase 4, 2026-09-30) ──────────────────
 ("agent", "정의 — 팀 · 에이전트 · 태스크 · 툴", "DBMS_CLOUD_AI_AGENT 로 만든 객체 4종의 목록과 속성 JSON. 「샘플 팀 만들기」가 SQL 툴 → 에이전트 → 태스크 → 팀(sequential)을 PL/SQL 4개로 만든다(고른 OCI 프로필 그대로)",
  "\"에이전트가 DB 안에 객체로 있다\" 를 보여줄 때. USER_AI_AGENT_TEAMS/AGENTS/TASKS/TOOLS(+_ATTRIBUTES) 뷰가 정본. OCI 프로필(OCI_SH_PROFILE)로 RUN_TEAM 이 된다(2026-11-28 실측 11초). OpenAI 호환 프로필은 마지막 호출이 HTTP 400(2026-09-30).",
  "/agent?sub=define", "agent team task tool 에이전트 팀 정의 DBMS_CLOUD_AI_AGENT create_team"),
 ("agent", "실행 — RUN_TEAM 대화", "팀을 골라 자연어로 묻는다. 답 아래 「Thinking」(툴 호출 입력→출력) · 「단계별 시간」(태스크·툴 단위 ms, 이 대화 누적) · 메타(conv_id·elapsed·team·multi turn) · 👍/👎",
  "\"에이전트가 도구를 골라 쓰고 답을 만든다\" 를 보여줄 때. 멀티턴(\"그중 …\")은 conversation_id 로 이어진다. 1턴 15~20초.",
  "/agent?sub=run", "run_team 실행 에이전트 대화 thinking 단계 시간"),
 ("agent", "Agent History", "USER_AI_AGENT_TEAM_HISTORY 기반 표 — 시작시각 · Team · 질문 · 상태 · 소요 · 피드백 · conversation_id, 질문 LIKE·기간·팀·상태 필터. 행 클릭 → 단계·툴 호출·답·피드백 편집",
  "실행 이력을 되짚거나 피드백을 뒤늦게 붙일 때. 피드백은 팀의 NL2SQL 프로필에 FEEDBACK 으로 들어간다.",
  "/agent?sub=history", "history 이력 agent 실행 기록 team_exec_id"),

 # ── 공통 ──────────────────────────────────────────────────
 ("nl2sql", "시스템 상태", "DB 연결·임베딩 모델·LLM 모델 — 헤더 상태칩(전 화면 공통), 호버하면 상세",
  "무언가 이상할 때 여기부터 본다. /api/health 와 같은 값이다.",
  "/nl2sql", "health 상태 연결 버전 시스템 상태칩"),
]

FEATURES = [
    {"tab": row[0], "tab_label": TAB_LABELS.get(row[0], row[0]), "name": row[1], "desc": row[2],
     "how": row[3], "path": row[4], "keyword": row[5], "slides": list(row[6]) if len(row) > 6 else []}
    for row in _F
]


def list_features(tab: str | None = None) -> list[dict]:
    """기능 목록. tab 을 주면 해당 탭만."""
    return [f for f in FEATURES if tab is None or f["tab"] == tab]


def grouped() -> list[dict]:
    """탭 순서대로 묶은 기능 지도 — 「매뉴얼」 탭이 그대로 그린다."""
    return [
        {"tab": t, "tab_label": label, "items": [f for f in FEATURES if f["tab"] == t]}
        for t, label in TAB_LABELS.items()
    ]
