# API 명세서

> **정본은 라우트 정의와 docstring 이다** (`app/routes.py` + `app/routers/*.py`). 이 문서는
> `scripts/gen_api_doc.py` 가 생성한다 — **손으로 고치지 말고 코드를 고친 뒤 다시 생성할 것.**
> 엔드포인트를 추가·변경하면 같은 커밋에서 이 문서와 `CLAUDE.md` API 목록을 함께 갱신한다.
> 전체 **184개** 엔드포인트 · 공통 prefix `/api`

## 공통 규약

| 항목 | 내용 |
|---|---|
| Prefix | 모든 경로에 `/api` 가 붙는다 |
| 성공 응답 | 대부분 `{"success": true, ...}`. 일부는 `success` 없이 데이터만 반환 |
| 실패 응답 | `JSONResponse(status_code=4xx/5xx, content={"success": false, "error": "..."})` |
| DB 미연결 | `503` + `"데이터베이스에 연결되지 않았습니다."` |
| 미정의 `/api/*` | `404` JSON (SPA 셸을 주지 않는다 — `main.py` catch-all) |
| 타임아웃 | DB call 120초 = 프론트엔드 fetch 타임아웃 |
| SSE | `POST /api/vector/upload` · `/api/nl2sql/fewshot/register` · `/api/nl2sql/accuracy-scenario` · `/api/nl2sql/compare-profiles` · `/api/rdf/sample/create` · `/api/live/spaces/{space}/` 의 `compare` · `advice` · `graph/sync` 만 `text/event-stream`. AWR 분석(`/api/awr/analyze`)은 JSON 1회 |

### ⚠ 결과 배열 키가 엔드포인트마다 다르다 (부채 D11)

`data`(execute-sql·duality·recent-queries) / `chunks`(vector/search) / `sql_data`·`pgq_data`(graph/compare) /
`models`·`profiles`·`views`. **새 화면은 `web/src/lib/normalize.ts` 한 층이 흡수한다** — 키 이름을 아는 유일한 곳.

---

## 공통

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/health` | — | DB 연결·스키마·버전·프로필 수·문서/청크/임베딩 수·ONNX 모델·벡터 인덱스 상태를 한 번에 반환한다. | `app/routes.py:23` |
| `GET` | `/api/llm/providers` | — | 사용 가능한 LLM 제공자 목록 반환 (기본 제공자 포함) — oci 의 model 은 DB chat 프로필에서 읽는다. | `app/routes.py:124` |
| `GET` | `/api/selfcheck` | — | 시연 전 점검(읽기 전용) — checked_at · elapsed_ms · summary(ok · warn · fail · skip) · groups[items] · deep=1 이면 LLM · 임베딩 호출 포함. | `app/routers/selfcheck.py:10` |

## ① NL2SQL (Select AI)

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/apply-annotations` | raw JSON | annotation 세트를 DB에 일괄 적용한다 — 실행한 DDL 을 statements 로 돌려준다. | `app/routers/nl2sql.py:338` |
| `POST` | `/api/ask` | AskRequest | Select AI 로 자연어 질문을 처리한다 (action 7종: runsql/showsql/narrate/explainsql/showprompt/summarize/chat). | `app/routers/nl2sql.py:187` |
| `POST` | `/api/conversations` | ConversationRequest | 멀티턴 대화 발급 — DBMS_CLOUD_AI.CREATE_CONVERSATION. 돌려준 conversation_id 를 /api/ask 에 실어 보내면 앞 질문을 이어받는다. | `app/routers/nl2sql.py:223` |
| `DELETE` | `/api/conversations/{conversation_id}` | — | 대화 삭제 — DBMS_CLOUD_AI.DROP_CONVERSATION(force). 「새 대화」는 이걸 부르지 않는다(이력 뷰에 남기려고); 정리용. | `app/routers/nl2sql.py:236` |
| `GET` | `/api/conversations/{conversation_id}/prompts` | — | 대화에 쌓인 프롬프트 — USER_CLOUD_AI_CONVERSATION_PROMPTS (건수 · 질문 · 답 앞부분). | `app/routers/nl2sql.py:249` |
| `POST` | `/api/execute-sql` | ExecuteSqlRequest | 사용자가 입력한 SQL을 직접 실행. `SELECT AI …` 도 받는다 (profile_name 필요). | `app/routers/nl2sql.py:391` |
| `POST` | `/api/explain-plan` | ExecuteSqlRequest | SQL에 대한 실행계획을 조회한다. | `app/routers/nl2sql.py:370` |
| `POST` | `/api/nl2sql/accuracy-scenario` | ScenarioRequest | 같은 질문을 ① annotations/comments 끔 → ② 켬 → ③ ②의 SQL 을 피드백으로 등록 후 다시 — SSE(event: start · step · done · error). | `app/routers/nl2sql.py:661` |
| `POST` | `/api/nl2sql/compare-profiles` | CompareRequest | 같은 질문을 2~3개 프로필로 순차 실행(showsql + 생성 SQL 실행) — SSE(event: start · step · done · error). 이력에 source=COMPARE. | `app/routers/nl2sql.py:679` |
| `GET` | `/api/nl2sql/eval/meta` | — | 정확도 측정의 한도 · 표본 세트 · 템플릿 주소 · 프로필마다의 설정(측정용 EVAL_* 포함, DB 를 읽지 못하면 null). | `app/routers/nl2sql.py:750` |
| `POST` | `/api/nl2sql/eval/run` | NlEvalRequest | 정확도 측정 — SSE(event: start · step · done · error). 한 번에 하나(실행 중 409), 화면이 끊기면 남은 호출을 하지 않는다. | `app/routers/nl2sql.py:764` |
| `GET` | `/api/nl2sql/feedback` | — | 등록된 피드백 목록(앱 기록 기준). | `app/routers/nl2sql.py:543` |
| `POST` | `/api/nl2sql/feedback` | FeedbackRequest | 👍/👎 저장 — DBMS_CLOUD_AI.FEEDBACK(sql_text 오버로드) + APP_AI_FEEDBACK 를 한 트랜잭션으로. 같은 이력에 다시 저장하면 delete 후 add. | `app/routers/nl2sql.py:555` |
| `POST` | `/api/nl2sql/feedback/purge` | PurgeRequest | 프로필의 피드백 전체 삭제 — 벡터 인덱스의 질문마다 FEEDBACK(delete) + APP_AI_FEEDBACK. 되돌릴 수 없다(화면은 확인 모달). | `app/routers/nl2sql.py:647` |
| `GET` | `/api/nl2sql/feedback/status` | — | 피드백 준비 상태 — 프로필 embedding_model 유무 · `<PROFILE>_FEEDBACK_VECINDEX` 존재 · 인덱스 안 행 수 · 앱 기록 수. 환경 탭 배지. | `app/routers/nl2sql.py:531` |
| `DELETE` | `/api/nl2sql/feedback/{feedback_id}` | — | 피드백 삭제 — Oracle FEEDBACK(delete) + 앱 행. | `app/routers/nl2sql.py:580` |
| `POST` | `/api/nl2sql/fewshot/parse` | multipart 파일 | CSV/JSON/XLSX 파싱 → 미리보기 행(question·sql·note, 비어 있으면 error). 등록은 하지 않는다. | `app/routers/nl2sql.py:607` |
| `POST` | `/api/nl2sql/fewshot/register` | FewshotRows | 일괄 등록 — SSE(event: row · done · error). 행마다 SELECT AI showsql 1회(LLM) + FEEDBACK negative + response(넣은 SQL 이 저장된다) + APP_AI_FEEDBACK(FEWSHOT). | `app/routers/nl2sql.py:635` |
| `GET` | `/api/nl2sql/fewshot/template` | — | 템플릿 CSV 다운로드 — 헤더 question,sql,note (한글 헤더 질문/SQL/설명 도 받는다). | `app/routers/nl2sql.py:600` |
| `POST` | `/api/nl2sql/fewshot/validate` | FewshotRows | 각 SQL 을 EXPLAIN PLAN 으로 문법·객체 검증(실행 안 함) → valid/error. | `app/routers/nl2sql.py:622` |
| `GET` | `/api/nl2sql/history` | — | Select AI 호출 이력(APP_AI_LOG) 한 쪽 — 최신순, 필터: 질문 LIKE(대소문자 무시)·기간·프로필·액션·상태·피드백(any/none/positive/negative). 최근 피드백 한 건을 조인. | `app/routers/nl2sql.py:418` |
| `GET` | `/api/nl2sql/history/summary` | — | 이력 요약 — 총 질의·성공률·평균/최대 elapsed·피드백 비율 + 프로필(모델)별·액션별 평균 elapsed. | `app/routers/nl2sql.py:435` |
| `GET` | `/api/nl2sql/history/{log_id}` | — | 이력 한 건 상세 — 질문·생성 SQL·답변 앞부분·오류 전문 + 그 건의 피드백 목록. | `app/routers/nl2sql.py:447` |
| `GET` | `/api/nl2sql/presets` | — | 예시 질문 프리셋 — profile 을 주면 NULL(전체) + LIKE 패턴이 맞는 것만. 화면의 「예시 질문 고르기」 소스. | `app/routers/nl2sql.py:468` |
| `POST` | `/api/nl2sql/presets` | PresetRequest | 프리셋 추가 (제목·질문·action·profile_name 패턴). | `app/routers/nl2sql.py:480` |
| `DELETE` | `/api/nl2sql/presets/{preset_id}` | — | 프리셋 삭제. | `app/routers/nl2sql.py:514` |
| `PUT` | `/api/nl2sql/presets/{preset_id}` | PresetRequest | 프리셋 수정. | `app/routers/nl2sql.py:496` |
| `GET` | `/api/nl2sql/profile-wizard/meta` | — | 「새 프로필 만들기」 폼의 선택지 — 프로바이더·OCI GenAI 리전·엔드포인트 프리셋·크리덴셜(유형 추정)·현재 스키마 테이블. | `app/routers/nl2sql.py:694` |
| `GET` | `/api/nl2sql/recent-queries` | — | V$SQL 에서 Select AI 호출(DBMS_CLOUD_AI · SELECT AI) 최근 10건. | `app/routers/nl2sql.py:262` |
| `GET` | `/api/nl2sql/synth/meta` | — | 합성 데이터 — 행 수 한도 · 만들 테이블의 DDL 과 COMMENT · 기본 지시문 · 실행 중 여부. | `app/routers/nl2sql.py:793` |
| `POST` | `/api/nl2sql/synth/run` | NlSynthRequest | 합성 데이터 생성 — SSE(step · done · error). 데모 테이블 둘을 만들어 GENERATE_SYNTHETIC_DATA 로 채우고 조회 · 확인한 뒤 삭제한다. 실행 중이면 409 | `app/routers/nl2sql.py:800` |
| `POST` | `/api/nl2sql/tas/ask` | NlTasAskRequest | 같은 질문을 TAS 와 Select AI 로 — SSE(event: step(part=tas · selectai) · done · error). | `app/routers/tas.py:94` |
| `GET` | `/api/nl2sql/tas/meta` | — | 검색 공간의 상태와 등록된 대상 · 값 집합 · 예시 질문(정의는 DB 없이도 보인다). | `app/routers/tas.py:45` |
| `GET` | `/api/profiles` | — | 등록된 AI 프로필 목록을 조회한다. | `app/routers/nl2sql.py:274` |
| `POST` | `/api/profiles/create` | ProfileCreateRequest | DBMS_CLOUD_AI.CREATE_PROFILE — 폼을 attributes JSON 으로 만들어 PL/SQL 미리보기(preview_only) 또는 실행. | `app/routers/nl2sql.py:706` |
| `DELETE` | `/api/profiles/{profile_name}` | — | DBMS_CLOUD_AI.DROP_PROFILE(force) — 화면은 확인 모달. | `app/routers/nl2sql.py:735` |
| `POST` | `/api/remove-annotations` | raw JSON | annotation을 일괄 제거한다 — 실행한 DDL 을 statements 로 돌려준다. | `app/routers/nl2sql.py:344` |
| `POST` | `/api/schema-info` | SetProfileRequest | 프로필에 등록된 테이블의 컬럼 정보를 조회한다. | `app/routers/nl2sql.py:350` |
| `POST` | `/api/set-profile` | SetProfileRequest | DBMS_CLOUD_AI.SET_PROFILE 실행 | `app/routers/nl2sql.py:294` |

## ② AI Vector Search — 검색·문서

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/vector/documents` | — | 업로드된 문서 목록 조회 — 문서마다 linked{rules[], card_ids[]} (라이브 데모가 연결한 내규 · 파일 이름 패턴이 맞는 시연 카드) | `app/routers/vector.py:349` |
| `DELETE` | `/api/vector/documents/{doc_id}` | — | 특정 문서 및 관련 청크 삭제 — 라이브 데모 내규와 연결된 문서(또는 연결 확인 실패)는 409 {success:false, error, linked} | `app/routers/vector.py:370` |
| `POST` | `/api/vector/embedding-info` | EmbeddingInfoRequest | 질문 텍스트의 임베딩 과정 정보 반환 | `app/routers/vector.py:412` |
| `POST` | `/api/vector/explain-plan` | — | 벡터 검색 SQL의 실행 계획 조회 | `app/routers/vector.py:565` |
| `GET` | `/api/vector/index-info` | — | 벡터 인덱스 메타데이터 조회 | `app/routers/vector.py:392` |
| `GET` | `/api/vector/recent-queries` | — | V$SQL에서 최근 벡터 관련 쿼리 조회 | `app/routers/vector.py:546` |
| `POST` | `/api/vector/search` | VectorSearchRequest | 의미 · 키워드 · 수동 하이브리드 · 하이브리드 인덱스 · 비교 검색 + RAG 답변(답이 적은 근거 번호 cited). 선택: 질의 재작성(rewrite) · 재정렬(rerank) · 문서 고르기(doc_id) | `app/routers/vector.py:176` |
| `POST` | `/api/vector/upload` | multipart 파일 | PDF 파일 업로드 -> SSE 스트리밍으로 실시간 진행 상황 전달. chunker = python(기본, 앱이 자른다) · db(UTL_TO_CHUNKS) · clause(조항 단위 — 규정 문서) | `app/routers/vector.py:126` |
| `POST` | `/api/vector/visualize` | VectorVisRequest | 청크 임베딩을 2D PCA로 축소하여 시각화 데이터 반환 | `app/routers/vector.py:589` |

## ② AI Vector Search — 테이블 관리

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/vector/create-tables` | — | Vector Store 테이블 생성/연결 | `app/routers/vector.py:462` |
| `POST` | `/api/vector/drop-tables` | — | Vector Store 테이블 삭제 — 라이브 데모 내규와 연결된 문서가 있으면(또는 확인 실패) 409 {success:false, error, linked} | `app/routers/vector.py:440` |
| `POST` | `/api/vector/table-data` | TableQueryRequest | 테이블 데이터 조회 | `app/routers/vector.py:506` |
| `POST` | `/api/vector/table-definition` | TableQueryRequest | 테이블 컬럼 정의 조회 | `app/routers/vector.py:487` |
| `POST` | `/api/vector/table-indexes` | TableQueryRequest | 테이블 인덱스 조회 | `app/routers/vector.py:527` |

## ② 임베딩 · ONNX 모델

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/vector/embedding-config` | — | 현재 임베딩 설정 반환 | `app/routers/vector.py:618` |
| `POST` | `/api/vector/embedding-config` | EmbeddingConfigRequest | 임베딩 설정 런타임 변경 (서버 재시작 시 .env 값으로 복원) | `app/routers/vector.py:631` |
| `GET` | `/api/vector/onnx-models` | — | DB에 로드된 ONNX 임베딩 모델 목록 조회 | `app/routers/vector.py:674` |
| `POST` | `/api/vector/onnx-models/load-cloud` | raw JSON | OCI Object Storage에서 ONNX 모델을 가져와 DB에 적재 | `app/routers/vector.py:751` |
| `POST` | `/api/vector/onnx-models/test` | raw JSON | ONNX 모델 테스트 (샘플 임베딩 생성) | `app/routers/vector.py:819` |
| `POST` | `/api/vector/onnx-models/upload` | multipart 파일 | ONNX 파일 업로드 → DB 모델 적재 | `app/routers/vector.py:697` |
| `DELETE` | `/api/vector/onnx-models/{model_name}` | — | DB에서 ONNX 모델 삭제 | `app/routers/vector.py:794` |
| `GET` | `/api/vector/onnx-models/{model_name}/detail` | — | ONNX 모델 상세 정보 조회 | `app/routers/vector.py:853` |

## ③ Graph › Property Graph — OCI 환경 (⑤ OCI 환경 모니터링도 같은 API)

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/env/ask` | AskRequest | 자연어 질문 → Select AI showsql(그래프면 SQL/PGQ) → 앱이 실행(200행까지)·가림. 이력은 APP_AI_LOG(source=ENV). | `app/routers/envgraph.py:122` |
| `GET` | `/api/env/ask/meta` | — | 질문 — 질문용 프로필(그래프·표) 유무, 모델, 덧붙이는 안내문, 예시 질문(이름은 데이터에서 고른다). | `app/routers/envgraph.py:110` |
| `POST` | `/api/env/ask/setup` | AskSetupRequest | 질문용 Select AI 프로필 ENV_<출처>_PGQ · ENV_<출처>_SQL 을 만든다(recreate 면 지우고 다시). | `app/routers/envgraph.py:116` |
| `GET` | `/api/env/changes` | — | 변경 이력 — 수집 회차별 생김·바뀜·지워짐과 바뀐 항목의 전·후. | `app/routers/envgraph.py:104` |
| `POST` | `/api/env/graph/expand` | NodeRequest | 노드 하나를 펼친다(이웃 + 실행한 SQL/PGQ). | `app/routers/envgraph.py:134` |
| `GET` | `/api/env/graph/full` | — | 전체 펼치기. | `app/routers/envgraph.py:146` |
| `POST` | `/api/env/graph/impact` | ImpactRequest | 영향 범위 — 고른 노드에 기대는(in)/고른 노드가 기대는(out) 리소스를 hops 단계까지. | `app/routers/envgraph.py:140` |
| `GET` | `/api/env/graph/seed` | — | 그래프 시작 화면 — 프로젝트 노드. | `app/routers/envgraph.py:128` |
| `GET` | `/api/env/meta` | — | 출처(샘플/실제) 사용 가능 여부와 가림 설정. | `app/routers/envgraph.py:86` |
| `GET` | `/api/env/overview` | — | 현황 — 마지막 수집, 프로젝트별 리소스 수, 켜져 있는 것, 코드 밖 리소스, 점검 결과, 지난 수집 대비 변경. | `app/routers/envgraph.py:92` |
| `POST` | `/api/env/pgq/compare` | EnvCompareRequest | JOIN 과 SQL/PGQ 를 각각 실행해 결과·소요 시간·실행계획을 비교한다 — 예시 번호(query_index) 또는 직접 쓴 문장(custom, 검사 통과분만). 거부·없는 번호는 400. | `app/routers/envgraph.py:158` |
| `GET` | `/api/env/pgq/graph` | — | 그래프 정의(DDL)와 존재 여부. | `app/routers/envgraph.py:167` |
| `POST` | `/api/env/pgq/graph/create` | — | 샘플 그래프 생성 — 앱 스키마의 것만. | `app/routers/envgraph.py:173` |
| `POST` | `/api/env/pgq/graph/drop` | — | 샘플 그래프 삭제 — 정의만 지운다(표·데이터는 그대로). | `app/routers/envgraph.py:179` |
| `GET` | `/api/env/pgq/queries` | — | JOIN vs SQL/PGQ 비교 질문 목록 (정본은 envgraph.COMPARE_QUERIES). | `app/routers/envgraph.py:152` |
| `GET` | `/api/env/recent-queries` | — | V$SQL 최근 실행 쿼리 — scope=graph(ENV_GRAPH, 기본) · all(ENV_ 표·그래프 전부, 생산성 › OCI 환경 모니터링). | `app/routers/envgraph.py:185` |
| `GET` | `/api/env/resources` | — | 리소스 전체 목록 — 태그 4종·누락·점검 규칙 포함. 필터는 화면에서. | `app/routers/envgraph.py:98` |

## ③ Graph › Property Graph 예제 — SNS · 계좌 이체 · 대학 수강

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/pgx/ask` | PgxAskRequest | 자연어 질문 → Select AI showsql(SQL/PGQ) → 거름 → 앱이 실행(200건까지). stage: generate · check · run · done. 이력은 APP_AI_LOG(source=PGX) | `app/routers/pgx.py:173` |
| `GET` | `/api/pgx/ask/meta` | — | 질문 — 질문용 프로필 유무 · 모델 · 덧붙이는 안내문 · 예시 질문(정답 건수와 함께). {set, profiles[{mode, name, exists, status}], ready, graph{name, exists}, base_profile, model, hints{pgq}, examples[{mode, key, q, expect}], max_rows} | `app/routers/pgx.py:161` |
| `POST` | `/api/pgx/ask/setup` | PgxAskSetupRequest | 질문용 Select AI 프로필 PGR_<세트>_PGQ 생성(recreate 면 삭제하고 다시) — {created[], message, base_profile, sql_executed}. 예제가 없으면 400 | `app/routers/pgx.py:167` |
| `POST` | `/api/pgx/compare` | PgxCompareRequest | 같은 질문을 JOIN 과 SQL/PGQ 로 — 응답은 /api/env/pgq/compare 와 같은 평면 모양(sql_* · pgq_* + 양쪽 실행계획). 예제가 없으면 400 | `app/routers/pgx.py:155` |
| `POST` | `/api/pgx/drop` | PgxSetRequest | 예제 세트 삭제 — 그 세트의 그래프와 테이블, 질문용 프로필만(PGR_ 또는 PYTEST_PGR_ 로 시작하는 것). 응답 {set, dropped[], message} | `app/routers/pgx.py:104` |
| `POST` | `/api/pgx/expand` | PgxNodeRequest | 노드 하나의 이웃 한 단계 — node · nodes[] · edges[] · neighbors[{direction, edge, edge_kind, edge_label, id, label, kind}] · sql_executed · binds · elapsed_ms | `app/routers/pgx.py:128` |
| `GET` | `/api/pgx/graph` | — | 세트 전체 — nodes[{id, label, kind, props}] · edges[{id, s, t, kind, props}] · kinds · sql(읽는 데 쓴 SQL/PGQ) · elapsed_ms · truncated. 예제가 없으면 400 | `app/routers/pgx.py:122` |
| `GET` | `/api/pgx/meta` | — | 예제 세트 전부의 상태 — sets[{id, label, desc, hidden, graph_name, exists, reason, counts{nodes, edges, by_label}, seed, tables[], kinds{nodes[], edges[]}, queries(수), ddl, statements[{key, label, note, sql}]}] · busy | `app/routers/pgx.py:89` |
| `GET` | `/api/pgx/queries` | — | 대표 질의 목록 — queries[{index, key, title, question, what, expect, hops, pgq, sql}]. 예제가 없어도 문장은 준다 | `app/routers/pgx.py:134` |
| `GET` | `/api/pgx/recent-queries` | — | V$SQL 최근 10건 — 그 세트의 그래프를 읽은 문장. {columns, data, row_count, sql_executed} | `app/routers/pgx.py:143` |
| `POST` | `/api/pgx/run` | PgxRunRequest | 대표 질의 하나를 SQL/PGQ 로 실행 — columns · rows[{열: 값}] · row_count · expect · elapsed_ms · sql_executed · highlight{nodes[id], edges[id]}. 예제가 없으면 400 | `app/routers/pgx.py:149` |
| `POST` | `/api/pgx/setup` | PgxSetRequest | 예제 세트 생성 — SSE(step · done · error). 있으면 삭제하고 테이블 → 데이터 → 그래프 정의. 화면이 끊겨도 끝까지 돈다. 실행 중이면 409, 모르는 세트는 400 | `app/routers/pgx.py:95` |

## ③ Graph › RDF — 기본 예제 · 그래프 · 트리플 · 추론 · SPARQL

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/rdf/examples` | — | 추론 전후 비교의 예시(infer[]) · SPARQL 예시(sparql[]) · 기본 이름 공간 선언 · 규칙 이름 · 줄 한도 | `app/routers/rdf.py:60` |
| `GET` | `/api/rdf/graph` | — | 그래프 탐색의 노드와 간선 — rulebase 를 주면(RDFS, OWLPRIME) 추론으로 생긴 간선을 inferred 로 더한다. 간선 500건까지, 실행한 SQL 을 같이. 그래프가 없으면 400 | `app/routers/rdf.py:72` |
| `POST` | `/api/rdf/infer/compare` | CompareRequest | 추론 전후 비교 — 같은 SPARQL 을 규칙 없이(plain)와 규칙과 함께(inferred) 실행, 더 나온 줄에 new 표시. 실행한 SQL(SEM_MATCH)을 같이 | `app/routers/rdf.py:84` |
| `GET` | `/api/rdf/meta` | — | RDF 네트워크 · 그래프 · 추론 그래프(RDFS, OWLPRIME)의 상태와 건수, 만드는 문장, DB 의 Java 상태(sparql_ready) | `app/routers/rdf.py:54` |
| `GET` | `/api/rdf/recent-queries` | — | V$SQL 최근 실행 쿼리 — SEM_MATCH 와 RDF 네트워크를 읽은 문장 10건 | `app/routers/rdf.py:78` |
| `POST` | `/api/rdf/sample/create` | SetRequest | 기본 예제 만들기 — SSE(event: step, done, error). 네트워크(없으면) → 그래프 → 트리플 → 추론 RDFS → OWLPRIME. 있으면 지우고 다시 | `app/routers/rdf.py:96` |
| `POST` | `/api/rdf/sample/drop` | SetRequest | 기본 예제 지우기 — 추론 그래프 둘과 그래프. 네트워크는 남긴다 | `app/routers/rdf.py:137` |
| `POST` | `/api/rdf/sparql` | SparqlRequest | SPARQL SELECT, ASK 실행(SEM_MATCH, 200건까지, 제한 시간 60초). rulebase 로 추론을 붙이고 translate 면 바뀐 SQL(SPARQL_TO_SQL)도. 고치는 문장은 400 | `app/routers/rdf.py:90` |
| `GET` | `/api/rdf/triples` | — | 트리플 표(SQL 로 읽는다) — source: asserted(원본) 또는 RDFS, OWLPRIME(그 추론으로 생긴 것). q 찾는 말, pred 술어, vocab 어휘 줄 포함. 응답에 술어별 건수와 실행한 SQL · bind 값 | `app/routers/rdf.py:66` |

## ④ JSON Relational Duality

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/duality/compare` | DualityCompareRequest | 관계형 SQL(JOIN)과 Duality View 문서를 각각 조회 — relational_tables · relational_rows · document_count, 한쪽 실패는 relational_error 또는 json_error. | `app/routers/duality.py:105` |
| `POST` | `/api/duality/create-views` | — | 데모 테이블 JDV_ORDER · JDV_ORDER_ITEM(없으면 생성 · 시드)와 Duality View 셋을 만든다. 여러 번 불러도 같다. | `app/routers/duality.py:75` |
| `POST` | `/api/duality/doc` | DualityCrudRequest | Duality View 의 단일 JSON 문서를 조회한다 (ETag 포함). 없으면 404. | `app/routers/duality.py:117` |
| `POST` | `/api/duality/doc/delete` | DualityCrudRequest | 문서 DELETE(JDV_ORDER_DV 만) — 주문과 명세가 함께 지워진다. 응답 changes. | `app/routers/duality.py:135` |
| `POST` | `/api/duality/doc/insert` | DualityCrudRequest | 문서 INSERT(JDV_ORDER_DV 만) — 주문과 명세가 함께 생긴다. 응답 changes. | `app/routers/duality.py:129` |
| `POST` | `/api/duality/doc/update` | DualityCrudRequest | 문서 UPDATE — 응답 changes(테이블에 반영된 차이) · new_etag · document. 옛 ETag 409(ORA-42699), 읽기 전용 수정 400(ORA-40940). | `app/routers/duality.py:123` |
| `POST` | `/api/duality/docs` | DualityCrudRequest | Duality View 문서 목록 (ID + 요약) 조회 | `app/routers/duality.py:111` |
| `POST` | `/api/duality/drop-views` | — | Duality View 셋과 데모 테이블 둘을 지운다. CUSTOMERS · PRODUCTS 는 그대로. | `app/routers/duality.py:81` |
| `POST` | `/api/duality/etag-simulation` | — | ETag 시뮬레이션 — SSE(step · done · error). 세션 A · B 가 같은 문서를 읽고 B 의 옛 ETag UPDATE 가 ORA-42699 로 거부된 뒤 원복. 실행 중이면 409. | `app/routers/duality.py:141` |
| `GET` | `/api/duality/recent-queries` | — | V$SQL 에서 Duality View 관련 최근 실행 쿼리를 조회한다. | `app/routers/duality.py:156` |
| `POST` | `/api/duality/reseed` | — | 주문 데이터 초기화 — 데모 테이블 둘만 비우고 SALES 에서 다시 시드한다. 테이블이 없으면 409. | `app/routers/duality.py:87` |
| `GET` | `/api/duality/structure` | — | 뷰 구조 — tables · links · columns(JSON 키와 컬럼) · json_schema · ddl · sql_executed. 없는 이름 400, 뷰 없음 404. | `app/routers/duality.py:99` |
| `GET` | `/api/duality/views` | — | 현재 존재하는 Duality View 목록을 조회한다. | `app/routers/duality.py:93` |

## ⑤ 개발생산성 향상

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/productivity/lockfree` | — | Lock-Free Reservations 시뮬레이션 — SSE(step · done · error). 세 세션이 RESERVABLE 컬럼을 차감하고(예약 저널 · CHECK 거부), 같은 일을 일반 컬럼으로 되풀이해 대기 시간을 비교한다. 실행 중이면 409 | `app/routers/productivity.py:36` |
| `POST` | `/api/productivity/priority-tx` | — | Priority Transactions 시뮬레이션 — SSE(step · done · error). LOW 트랜잭션이 잠근 행을 HIGH 트랜잭션이 요청한다. 자동 롤백은 DB 의 PRIORITY_TXNS_HIGH_WAIT_TARGET 이 설정돼 있을 때만 일어나고, 아니면 대기를 그대로 보인다. 실행 중이면 409 | `app/routers/productivity.py:46` |
| `GET` | `/api/productivity/recent-queries` | — | V$SQL 에서 개발생산성 시뮬레이션 관련 최근 실행 쿼리를 조회한다. | `app/routers/productivity.py:56` |

## ⑥ DB성능관리 › 1.분석 — LLM 리포트 분석(시연용)

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/awr/analyze` | multipart 파일 | AWR HTML 파일 업로드 → 파싱 (23개 섹션) → LLM 분석 (8개 섹션 보고서) | `app/routers/awr.py:57` |
| `POST` | `/api/awr/followup` | AWRFollowupRequest | AWR 분석 결과에 대한 후속 질문 | `app/routers/awr.py:136` |
| `GET` | `/api/awr/source/{session_id}` | — | AWR HTML 원문 보기 — 응답 헤더 CSP sandbox(스크립트 실행 안 함) | `app/routers/awr.py:175` |

## ⑥ DB성능관리 › 1.분석 자료 넣기 · 참고-KMS

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/perf/bundle` | raw JSON | 받은 자료 → 화면 정의. 종류는 서버가 알아본다(app/perf_intake.py) — AWR 리포트 여러 장 · sar.sh 로그 · EXAchk 결과는 섞어 넣으면 한 화면(정기 점검 한 벌), AWR 수집 결과(csv.zip)는 그것 하나만. 화면 정의에 `findings`(2.진단결과 — `{rules[], narrow, exachk[], suggest, note}`, 정본 app/perf_rules.py, csv.zip 에는 없다)가 실린다. | `app/routers/perf.py:157` |
| `GET` | `/api/perf/bundle/sample` | raw JSON | 합성 표본(지어낸 숫자) — `kind`: csv(AWR 수집 결과, 기본) · awr(AWR HTML 47장) · hc(정기 점검 한 벌 — AWR · sar.sh · EXAchk) · sar · exachk · | `app/routers/perf.py:146` |
| `POST` | `/api/perf/compare` | raw JSON | 「두 구간 비교」 다시 계산 — 본문 {sample: 표본 종류} 또는 {input: 비교 재료}, a · b = [첫 자리, 끝 자리](정상 구간 · 문제 구간). 응답 `{success, screen, narrow}` — narrow = 같은 구간의 2.진단결과 두 구간 좁히기. | `app/routers/perf.py:207` |
| `GET` | `/api/perf/criteria` | raw JSON | 판정 기준 — 규칙마다 코드의 기본 · 참고-KMS 에서 바꾼 것 · 지금 쓰는 기준 · 같이 볼 항목 · 권고(앱 · 보고서)와 적용하지 않은 기준, 판(rev). 라이브러리가 없거나 볼 수 없는 요청이면 코드의 기준만(connected=false). | `app/routers/perf.py:535` |
| `PUT` | `/api/perf/criteria/refs` | CriteriaRefsBody | 적용하지 않은 기준(받은 자료에 있지만 규칙이 없거나 잰 것이 달라 판정에 쓰지 않는 것) — 목록을 통째로 쓴다. base 가 지금과 다르면 409. | `app/routers/perf.py:568` |
| `PUT` | `/api/perf/criteria/rule/{rule}` | CriteriaRuleBody | 규칙 하나의 판정 기준 고치기 — entry 가 null 이면 코드의 기본으로. 틀리면 400 {errors[]}(한 번에 전부), base 가 지금 파일과 다르면 409(conflict). 고치기 전 파일은 _지난판/_판정기준 에. | `app/routers/perf.py:562` |
| `GET` | `/api/perf/kms` | raw JSON | 지식 라이브러리 색인 — 주제 트리(건수) · 종류별 건수 · 항목 머리말 · 용어. `sample=1` 이면 표본, `shared` = 다른 컴퓨터에도 보이는 복사본인 서버(읽기만). | `app/routers/perf.py:344` |
| `POST` | `/api/perf/kms/check-sql` | KmsSqlBody | 본문의 ```sql 블록을 DB 에서 구문 검사한다 — SELECT · WITH 만 parse 하고 실행하지 않는다. | `app/routers/perf.py:503` |
| `POST` | `/api/perf/kms/entry` | KmsEntryBody | 새 항목 — 코드는 서버가 정한다(주제 코드 대문자 + 다음 번호). 초안(draft)이면 요약 · 기준 버전 · 본문이 비어도 된다. | `app/routers/perf.py:456` |
| `DELETE` | `/api/perf/kms/entry/{code}` | raw JSON | 항목 지우기 — 글은 _지난판 에 남기고 이 항목을 가리키던 연결(항목의 related · 용어의 see)도 걷는다. | `app/routers/perf.py:468` |
| `GET` | `/api/perf/kms/entry/{code}` | raw JSON | 항목 한 건 — 본문(Markdown) + 같이 볼 항목 + 이 글에 나오는 용어. 없는 코드는 404. | `app/routers/perf.py:369` |
| `PUT` | `/api/perf/kms/entry/{code}` | KmsEntryBody | 항목 고치기 — base(편집기가 연 판)가 지금 파일과 다르면 409(conflict). 고치기 전 글은 _지난판 에 남는다. | `app/routers/perf.py:462` |
| `GET` | `/api/perf/kms/search` | raw JSON | 본문까지 찾기 — 낱말을 띄어 쓰면 모두 들어 있는 항목만. 용어도 같이 찾는다. | `app/routers/perf.py:357` |
| `DELETE` | `/api/perf/kms/term` | raw JSON | 용어 지우기 — 그 용어 파일의 지우기 전 모습은 _지난판/_용어 에 남는다. base 가 지금과 다르면 409. | `app/routers/perf.py:486` |
| `POST` | `/api/perf/kms/term` | KmsTermBody | 새 용어 — 같은 주제의 용어가 가장 많은 파일 끝에(없으면 terms/추가.json). | `app/routers/perf.py:474` |
| `PUT` | `/api/perf/kms/term` | KmsTermBody | 용어 고치기 — original(고치기 전 이름)의 줄을 바꾼다. base 가 지금과 다르면 409. | `app/routers/perf.py:480` |
| `GET` | `/api/perf/meta` | — | 자료 올리기가 켜져 있는지 · 한도 · 읽기가 기준으로 삼은 버전과 검증 상태(자료 종류별). | `app/routers/perf.py:85` |
| `POST` | `/api/perf/report` | raw JSON | 3.보고서 — 본문 {sample: 표본 종류} 또는 {view: 화면 정의} + a? · b? · decisions · manual · exachk · options → 보고서 초안(Markdown · HTML · 차트 SVG, `?format=zip` 이면 묶어서). 넣은 자료(view)는 올리기가 켜진 서버에서만. | `app/routers/perf.py:251` |

## ⑦ 라이브 데모 — 데모 목록 · 문서 변경 영향도 분석

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/live/demos` | — | 라이브 데모 목록 — {demos[{key, label, kind: docimpact 또는 agent, space, note, sort_order, graph(문서 세트의 RDF 그래프 상태)}], ready, reason?}. 표가 없거나 DB 에 닿지 않으면 기본 목록(ready: false) | `app/routers/live.py:33` |
| `GET` | `/api/live/spaces/{space}` | — | 문서 세트의 상태 — {space, graph, ready, reason, revisions[], cards[개정 조항], questions[예시 질문], methods, runs(마지막 영향 분석과 개정안)} | `app/routers/live.py:173` |
| `POST` | `/api/live/spaces/{space}/advice` | AdviceRequest | 개정안 생성 — SSE(event: step, done, error). 정비 대상 조마다 신·구조문대비표, 사유, 확인 사항. nodes 를 주면 그 조만 다시 | `app/routers/live.py:239` |
| `POST` | `/api/live/spaces/{space}/ask` | LiveAskRequest | 질의 분석 — 자연어 질문이 어느 개정 조항의 무엇을 묻는지, 어느 내규의 이름을 들었는지 LLM 이 식별. {kind, kind_label, cards[], docs[{code, title}], ms, error} | `app/routers/live.py:179` |
| `GET` | `/api/live/spaces/{space}/clause/{node}` | — | 조항 상세 — 전문(개정 전후), 나가고 들어오는 관계와 근거, 요건, 용어 | `app/routers/live.py:289` |
| `POST` | `/api/live/spaces/{space}/compare` | LiveCompareRequest | 질문을 방식 하나로 실행 — SSE(event: step, done, error). done = {answers[개정 조항마다 답, 조회 조항, 단계별 쿼리와 리턴 결과], text, table, run_id, elapsed_ms} | `app/routers/live.py:185` |
| `GET` | `/api/live/spaces/{space}/converged` | — | 컨버지드 질의의 준비 상태 — {ready, reason, view{name, exists}, model, parts[{key, title, how}]}. 그래프가 READY 이고 AI Vector Search 에 연결된 내규가 있어야 ready | `app/routers/live.py:371` |
| `POST` | `/api/live/spaces/{space}/converged` | LiveConvergedRequest | 컨버지드 질의 — SSE(event: step = 부분 하나, done, error). 관계형, JSON Duality, 그래프, 벡터, 넷을 합친 SELECT 한 문장을 접속 하나에서 차례로 실행. LLM 호출 없음. 질문 300자까지 | `app/routers/live.py:379` |
| `GET` | `/api/live/spaces/{space}/docs` | — | 문서 목록 — 문서마다 종류, 소관, 버전별 조항, 용어, 요건, 청크, 추출 관계 수 | `app/routers/live.py:262` |
| `GET` | `/api/live/spaces/{space}/docs/{code}` | — | 문서 하나의 조 목록 — 조마다 참조, 피참조 관계 수와 이번 개정의 변경 | `app/routers/live.py:278` |
| `GET` | `/api/live/spaces/{space}/graph` | — | RDF 그래프의 상태 — 그래프별 트리플 수, 추론 상태, 생성 문장, SPARQL 예시 | `app/routers/live.py:312` |
| `GET` | `/api/live/spaces/{space}/graph/infer` | — | 추론 전후 비교의 질의 — {examples[{index, title, rule, sparql}]} | `app/routers/live.py:341` |
| `POST` | `/api/live/spaces/{space}/graph/infer` | LiveInferRequest | 추론 전후 비교 — 같은 SPARQL 을 추론 그래프 없이, 추론 그래프와 함께 실행. {plain, inferred(행마다 new, added), rulebase, names}. 한쪽의 오류는 200 에 ok: false | `app/routers/live.py:349` |
| `POST` | `/api/live/spaces/{space}/graph/sparql` | LiveSparqlRequest | SPARQL SELECT, ASK 실행(SEM_MATCH, 200건, 60초까지) — 결과와 names(내부 이름의 조항 이름). depth(경로 깊이, 1~60)를 주면 그 걸음 수까지만 따라간다(지금 그래프에서 잰 깊이보다 얕으면 올린다). 문장 오류와 시간 초과는 200 에 ok: false | `app/routers/live.py:329` |
| `POST` | `/api/live/spaces/{space}/graph/sync` | SyncRequest | RDF 그래프 동기화 — SSE(event: step, done, error). 테이블과 비교해 달라진 만큼만 반영, rebuild 면 전체 재생성. 연결이 끊겨도 계속 실행 | `app/routers/live.py:357` |
| `GET` | `/api/live/spaces/{space}/graph/triples` | — | 트리플 조회 — layer: ONTO, STR, REL, LLM, ATT, CHG 또는 INF(추론). q 검색어, pred 술어. 술어별 건수, 실행한 SQL, names(내부 이름의 조항 이름) | `app/routers/live.py:320` |
| `GET` | `/api/live/spaces/{space}/impact` | — | 마지막 영향 분석의 결과와 개정안 — {run, view, outdated, advice, advice_run}. 실행한 적이 없으면 run 이 null | `app/routers/live.py:227` |
| `POST` | `/api/live/spaces/{space}/impact` | LiveImpactRequest | 영향 분석 실행 — RDF 그래프에 질의해 내규 정비 목록, 미반영 의무, 정비 순서, 내규 간 불일치를 산출하고 저장. LLM 호출 없음 | `app/routers/live.py:233` |
| `GET` | `/api/live/spaces/{space}/ontology` | — | 온톨로지 모델 — 클래스, 프로퍼티(정의, 적재와 추론 건수), 프로퍼티 체인, 공리 | `app/routers/live.py:304` |
| `GET` | `/api/live/spaces/{space}/report` | — | 영향 분석 보고서(Markdown 파일) — 마지막 분석 결과와 개정안으로 | `app/routers/live.py:248` |
| `GET` | `/api/live/spaces/{space}/runs` | — | 실행 이력 — kind: COMPARE, IMPACT, ADVICE. 새것부터, 결과 본문은 빼고 | `app/routers/live.py:194` |
| `GET` | `/api/live/spaces/{space}/runs/{run_id}` | — | 저장된 실행 결과 하나 — {run, result}. 없으면 400 | `app/routers/live.py:202` |
| `PUT` | `/api/live/spaces/{space}/runs/{run_id}/pin` | PinRequest | 실행 결과 고정 — 고정한 결과는 보관 건수를 넘겨도 지우지 않는다 | `app/routers/live.py:213` |
| `GET` | `/api/live/spaces/{space}/tables` | — | 테이블 모델 — 주요 테이블의 컬럼, 타입, 키, 설명과 이 문서 세트의 행 수, 쓰는 기능. {tables[], groups{}, uses{}, total} | `app/routers/live.py:270` |

## ⑦ 라이브 데모 › AI Agent (Select AI Agent)

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/agent/definitions` | — | 팀·에이전트·태스크·툴 목록 + 속성 JSON (USER_AI_AGENT_* 뷰). 샘플 이름은 demo 로 같이 준다. | `app/routers/agent.py:40` |
| `DELETE` | `/api/agent/demo-team` | — | 샘플 팀·태스크·에이전트·툴 삭제(프로필은 남긴다) — 그 팀의 실행 이력도 지워진다. ?test=true 면 통합 테스트 전용 한 벌(PYTEST_*). | `app/routers/agent.py:64` |
| `POST` | `/api/agent/demo-team` | DemoTeamRequest | 샘플 팀 생성 — 고른 프로필(기본 OCI_SH_PROFILE)로 SQL 툴 → 에이전트 → 태스크 → 팀(sequential). 있으면 지우고 다시 — DROP_TEAM(force) 라 그 팀의 실행 이력도 지워진다. test=true 면 통합 테스트 전용 한 벌(PYTEST_*). | `app/routers/agent.py:52` |
| `GET` | `/api/agent/history` | — | Agent History — USER_AI_AGENT_TEAM_HISTORY ⋈ APP_AI_LOG(exec_id) ⋈ 최근 피드백. 필터 질문 LIKE·기간·팀·상태. | `app/routers/agent.py:95` |
| `GET` | `/api/agent/history/{exec_id}` | — | 실행 한 건 — 팀 행 + 태스크 단계 + 툴 호출 + 앱 로그(답·SQL) + 피드백. | `app/routers/agent.py:107` |
| `POST` | `/api/agent/run` | RunRequest | DBMS_CLOUD_AI_AGENT.RUN_TEAM — 답 + team_exec_id + 단계(태스크)·툴 호출(Thinking) + APP_AI_LOG(source RUN_TEAM). conversation_id 로 멀티턴. | `app/routers/agent.py:77` |

## 매뉴얼

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `GET` | `/api/guide/docs` | — | 앱에서 열람 가능한 문서 목록을 반환한다 (가이드 + 현황 문서). 항목마다 file = 파일 번호(문서 속 05_….md 링크를 key 로). | `app/routes.py:165` |
| `GET` | `/api/guide/docs/{key}` | — | 단일 문서의 마크다운 원문을 반환한다 (화이트리스트 key 만). images = 문서가 쓰는 그림(img/…)마다 [너비, 높이]. | `app/routes.py:175` |
| `GET` | `/api/guide/features` | — | 기능 지도 — 7탭 전 기능 카탈로그 (정본: app/feature_registry.py). | `app/routes.py:189` |
| `GET` | `/api/guide/slides` | — | 장표 카탈로그 — 덱 목록(이미지/PDF 모드 · 꼬리표→쪽) + 기능 레지스트리 `slides` 앵커를 (deck, page) 로 푼 것. 정본: docs/slides/ · app/slides.py. | `app/routes.py:200` |

## 기타

| Method | 경로 | 요청 | 설명 | 구현 |
|---|---|---|---|---|
| `POST` | `/api/env-info` | EnvInfoRequest | Select AI 환경 3종을 조회한다 — profile(프로필 속성) · acl(네트워크 ACL) · credential(크리덴셜). | `app/routers/nl2sql.py:168` |
| `GET` | `/api/vector/hybrid-index` | — | Hybrid Vector Index(26ai) 상태 — 있는가, 내부에 몇 청크가 임베딩돼 있는가, 옛 CONTEXT 인덱스가 남았는가. | `app/routers/vector.py:307` |
| `GET` | `/api/vector/hybrid-index/internals` | — | Hybrid Vector Index 안 들여다보기 — 내부 테이블 목록·행 수, 상위 토큰 15($I), 조각 표본 5($VR). 없으면 exists=false. | `app/routers/vector.py:323` |
| `POST` | `/api/vector/hybrid-index/create` | HybridIndexRequest | Hybrid Vector Index 생성(옛 Oracle Text 인덱스 대체). 청크 수 × ~200ms — 180청크 약 50초. | `app/routers/vector.py:336` |
| `GET` | `/api/vector/eval/meta` | — | 정확도 측정의 한도 · 표본 세트(지금 쓸 수 있는 시연 카드의 질문과 문서 이름) | `app/routers/vector.py:888` |
| `POST` | `/api/vector/eval/parse` | UploadFile | 정확도 측정의 세트 파일(CSV · JSON · XLSX) → 행마다 question · doc · page · expect · error | `app/routers/vector.py:897` |
| `POST` | `/api/vector/eval/run` | VectorEvalRequest | 정확도 측정 — SSE(event: start · step · done · error). 검색만(답변 없음), 한 번에 하나(실행 중 409), 화면이 끊기면 새 호출을 하지 않는다 | `app/routers/vector.py:911` |
| `GET` | `/api/vector/cards` | — | 시연 카드 목록 — 카드마다 질문 · 보여 줄 것 · 설정(방식 · 질의 재작성 · 재정렬 · 문서 고정) · 맞는 문서(doc_id · doc_name) · available | `app/routers/vector.py:943` |
| `POST` | `/api/vector/cards` | DemoCardRequest | 시연 카드 더하기 — 틀린 것은 400 {errors[]} 로 한 번에 | `app/routers/vector.py:955` |
| `PUT` | `/api/vector/cards/{card_id}` | DemoCardRequest | 시연 카드 고치기 — 없는 카드는 404 | `app/routers/vector.py:971` |
| `DELETE` | `/api/vector/cards/{card_id}` | — | 시연 카드 삭제 — 없는 카드는 404 | `app/routers/vector.py:989` |

---

## 요청 모델 (Pydantic)

### `AWRFollowupRequest`

```python
    question: str (필수)
    session_id: str = 'default'
    provider: str = ''
```

### `AdviceRequest`

```python
    nodes: list[str] = []
```

### `AskRequest`

```python
    prompt: str (필수)
    action: str = 'runsql'
    profile_name: str = ''
    conversation_id: str = ''
```

### `AskSetupRequest`

```python
    source: str = 'sample'
    recreate: bool = False
```

### `CompareRequest`

```python
    set: str = 'sample'
    index: int = 0
```

### `ConversationRequest`

```python
    title: str = ''
```

### `CriteriaRefsBody`

```python
    refs: list[dict] = Field(default_factory=list, max_length=MAX_REFS * 5)
    base: str = Field('', max_length=40)
    force: bool = False
```

### `CriteriaRuleBody`

```python
    entry: dict | None = None
    base: str = Field('', max_length=40)
    force: bool = False
```

### `DemoCardRequest`

```python
    title: str (필수)
    question: str (필수)
    note: str = ''
    mode: str = 'vector'
    rewrite: bool = False
    rerank: bool = False
    doc_pattern: str = ''
    pin_doc: bool = False
    sort_order: int = 100
```

### `DemoTeamRequest`

```python
    base_profile: str = 'OCI_SH_PROFILE'
    test: bool = False
```

### `DualityCompareRequest`

```python
    view_name: str = duality.ORDER_VIEW
    limit: int = Field(5, ge=1, le=50)
```

### `DualityCrudRequest`

```python
    view_name: str (필수)
    doc_id: str = ''
    doc_json: dict = {}
```

### `DualityEtagRequest`

```python
    view_name: str = duality.ORDER_VIEW
```

### `EmbeddingConfigRequest`

```python
    source: str = ''
    model: str = ''
    reset_model: bool = False
```

### `EmbeddingInfoRequest`

```python
    text: str (필수)
```

### `EnvCompareRequest`

```python
    source: str = 'sample'
    query_index: int = 0
    custom: EnvCustomSql | None = None
    mask: bool | None = None
```

### `EnvCustomSql`

```python
    sql: str = ''
    pgq: str = ''
```

### `EnvInfoRequest`

```python
    kind: str = 'profile'
    profile_name: str = ''
```

### `ExecuteSqlRequest`

```python
    sql: str (필수)
    profile_name: str = ''
```

### `FeedbackRequest`

```python
    log_id: int (필수)
    feedback_type: str (필수)
    feedback_content: str = ''
    corrected_sql: str = ''
    source: str = 'INLINE'
```

### `FewshotRows`

```python
    rows: list[dict] (필수)
    profile_name: str = ''
```

### `HybridIndexRequest`

```python
    force: bool = False
```

### `ImpactRequest`

```python
    source: str = 'sample'
    id: str (필수)
    mask: bool | None = None
    hops: int = 2
    direction: str = 'in'
    include_system: bool = False
```

### `KmsEntryBody`

```python
    title: str = Field('', max_length=400)
    kind: str = Field('', max_length=20)
    topic: str = Field('', max_length=80)
    summary: str = Field('', max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=80)
    basis: str = Field('', max_length=200)
    needs: str = Field('', max_length=200)
    related: list[str] = Field(default_factory=list, max_length=80)
    body: str = Field('', max_length=MAX_ENTRY_BYTES)
    draft: bool = False
    base: str = Field('', max_length=40)
    force: bool = False
```

### `KmsSqlBody`

```python
    body: str = Field('', max_length=MAX_ENTRY_BYTES)
```

### `KmsTermBody`

```python
    term: str = Field('', max_length=200)
    aliases: list[str] = Field(default_factory=list, max_length=40)
    definition: str = Field('', alias='def', max_length=2000)
    topic: str = Field('', max_length=80)
    see: list[str] = Field(default_factory=list, max_length=40)
    original: str = Field('', max_length=200)
    base: str = Field('', max_length=40)
    force: bool = False
```

### `LiveAskRequest`

```python
    question: str = ''
```

### `LiveAskedInfo`

```python
    ms: int = 0
    calls: int = 0
    cards: list[str] = []
```

### `LiveCompareRequest`

```python
    question: str = ''
    method: str = 'nlp'
    cards: list[str] = []
    kind: str = 'fix'
    docs: list[str] = []
    near_run: int | None = None
    asked: LiveAskedInfo | None = None
```

### `LiveConvergedRequest`

```python
    question: str = ''
```

### `LiveImpactRequest`

```python
    revisions: list[str] = []
```

### `LiveInferRequest`

```python
    index: int = 0
```

### `LiveSparqlRequest`

```python
    query: str = ''
    depth: int | None = Field(None, ge=1, le=60)
```

### `LockFreeRequest`

```python
    balance: int = Field(500, ge=1, le=1000000000)
    a: int = Field(200, ge=1, le=1000000000)
    b: int = Field(100, ge=1, le=1000000000)
    c: int = Field(300, ge=1, le=1000000000)
```

### `NlEvalRequest`

```python
    items: list[dict] (필수)
    profiles: list[str] (필수)
    repeats: int = 3
```

### `NlSynthRequest`

```python
    profile_name: str (필수)
    rows_parent: int = Field(5, ge=1, le=synth.MAX_PARENT_ROWS)
    rows_child: int = Field(12, ge=1, le=synth.MAX_CHILD_ROWS)
    user_prompt: str = Field(synth.DEFAULT_PROMPT, max_length=synth.MAX_PROMPT)
    test: bool = False
```

### `NlTasAskRequest`

```python
    question: str (필수)
    profile_name: str = ''
```

### `NodeRequest`

```python
    source: str = 'sample'
    id: str (필수)
    mask: bool | None = None
    include_system: bool = False
    include_compartment: bool = False
```

### `PgxAskRequest`

```python
    set: str = 'social'
    question: str = ''
    use_hint: bool = True
    test: bool = False
```

### `PgxAskSetupRequest`

```python
    set: str = 'social'
    recreate: bool = False
    test: bool = False
```

### `PgxCompareRequest`

```python
    set: str = 'social'
    query_index: int = 0
    test: bool = False
```

### `PgxNodeRequest`

```python
    set: str = 'social'
    id: str (필수)
    test: bool = False
```

### `PgxRunRequest`

```python
    set: str = 'social'
    index: int = 0
    test: bool = False
```

### `PgxSetRequest`

```python
    set: str = 'social'
    test: bool = False
```

### `PinRequest`

```python
    on: bool = True
```

### `PresetRequest`

```python
    title: str (필수)
    question: str (필수)
    action: str = 'runsql'
    profile_name: str | None = None
```

### `PriorityTxRequest`

```python
    hold_s: int = Field(3, ge=2, le=10)
```

### `ProfileCreateRequest`

```python
    profile_name: str (필수)
    form: dict (필수)
    description: str = ''
    preview_only: bool = False
```

### `PurgeRequest`

```python
    profile_name: str (필수)
```

### `RunRequest`

```python
    team_name: str (필수)
    prompt: str (필수)
    conversation_id: str = ''
```

### `ScenarioRequest`

```python
    question: str (필수)
    profile_name: str (필수)
    corrected_sql: str = ''
    keep_feedback: bool = False
```

### `SetProfileRequest`

```python
    profile_name: str (필수)
```

### `SetRequest`

```python
    set: str = 'sample'
```

### `SparqlRequest`

```python
    set: str = 'sample'
    query: str = ''
    rulebase: str = ''
    translate: bool = False
```

### `SyncRequest`

```python
    rebuild: bool = False
```

### `TableQueryRequest`

```python
    table_name: str = 'VEC_CHUNK'
    limit: int = 50
```

### `VectorEvalRequest`

```python
    items: list[dict] (필수)
    modes: list[str] (필수)
    rewrite: bool = False
    rerank: bool = False
    repeats: int = 1
```

### `VectorSearchRequest`

```python
    query: str (필수)
    mode: str = 'vector'
    top_k: int = 5
    profile_name: str = ''
    provider: str = ''
    rewrite: bool = False
    rerank: bool = False
    doc_id: int | None = None
```

### `VectorVisRequest`

```python
    query: str (필수)
    matched_chunk_ids: list = []
```
