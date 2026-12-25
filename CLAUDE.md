# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **작업 규율·검증 사이클·반복 함정은 `docs/개발노하우.md`가 정본이다** (아래 `@import`로 자동 로드).
> 이 파일은 **무엇을 만드는가(도메인·구조·API·Oracle 사용법)**의 정본이다.
> **지금 상태가 어떤가**는 `docs/SESSION_HANDOFF.md`를 먼저 읽는다.

## Project Overview

Oracle AI Database 26ai 데모 애플리케이션. **7개 탭**으로 구성(2026-09-30 ⑦ 추가, 2026-12-03 ⑥ 을 「DB성능관리」 로, **2026-12-17 「Property Graph」 를 「Graph」 로 · ⑦ 을 「라이브 데모」 로 — 설계 `docs/design/09`**, 2026-12-25 Graph 와 Duality 의 자리를 맞바꿔 ③ Graph · ④ JSON Relational Duality):

| # | 탭 라벨 (화면 그대로) | 내용 | 모듈 |
|---|---|---|---|
| 1 | **NL2SQL(Select AI)** | 자연어 → SQL 생성/실행 (`DBMS_CLOUD_AI`) | `select_ai.py` |
| 2 | **AI Vector Search** | PDF 업로드, 벡터/키워드/하이브리드 검색, RAG | `vector_search.py` |
| 3 | **Graph** | 서브 메뉴 **[공통 · Property Graph · RDF]**(2026-12-17 「Property Graph」 를 「Graph」 로, 2026-12-25 「공통」 추가 — 처음 들어오면 공통). **공통** = 그래프가 무엇이고 왜 · Oracle 에서 어떻게 쓰나(왜 그래프인가 · Property Graph 와 RDF · Oracle 의 그래프 · 예제 둘러보기) — **앱에서 설명을 싣는 유일한 화면**. 두 모델은 같은 뼈대(정의 → 그래프 탐색 → 질의). **공통의 설명 예제는 대학 수강**(학생 · 과목 · 수강 · 선수과목, 2026-12-25). **Property Graph = SQL/PGQ** — 데이터를 고른다(`&data=social|bank|oci`, 2026-12-25): **SNS**(기본 — 팔로우 · 게시글 · 좋아요) · **금융(계좌 이체)**(순환 거래 · 자금 추적 · 경유 계좌 · 깔때기) — 둘은 앱이 만드는 지어낸 예제이고 나눔은 정의 · 그래프 탐색(대표 질의의 결과를 그래프에 강조 — SNS 는 3D, 금융은 2D) · **질문**(자연어 → Select AI 가 SQL/PGQ) · SQL/PGQ(JOIN vs MATCH) — 와 **OCI 환경**(사례, 2026-11-28 개편 — 정의 · 그래프 탐색(2D 구성도, 노드 클릭 = SQL/PGQ 한 문장) · 질문 · SQL/PGQ(JOIN vs MATCH, 직접 입력은 이 데이터에만). Graph 메뉴에서는 샘플 환경만(2026-12-25)). 현황·변경 이력은 ⑤ 로 옮겼다. **RDF**(2026-12-17 — 데이터를 고른다(2026-12-24): **기본 예제**(지어낸 가족 관계 — 14명 4세대, 원본 트리플 85건. 2026-12-25 에 규범 문서 예제를 바꿨다)와 **문서 온톨로지**(라이브 데모의 문서 세트로 만든 그래프 — 온톨로지 모델 도식 · 그래프 상태와 동기화 · 트리플 · 추론 전후 비교 · SPARQL). 나눔은 정의(만드는 문장 · 상태 · 만들기/삭제) · **그래프 탐색**(2026-12-25, 2D — 기본 예제에서만) · 트리플(원본과 추론으로 생긴 것을 따로) · **추론 전후 비교**(같은 SPARQL 을 규칙 없이 · 규칙과 함께) · SPARQL(`SEM_MATCH`, DB 가 바꾼 SQL 까지)) | `envgraph.py` · `envask.py` · `pgx.py` · `pgxask.py` · `rdf.py` |
| 4 | **JSON Relational Duality** | Duality View 생성(2026-12-25 — 중첩 뷰 `ORDERS_DV`: 주문 → 고객 · 명세 → 상품 4테이블 + `CUSTOMERS_DV` · `PRODUCTS_DV`), **뷰 구조**(딕셔너리 · JSON 스키마), 관계형↔JSON 비교, 문서 CRUD(수정·추가·삭제가 어느 테이블의 어느 행에 반영됐는지 **변경분** 표시), ETag 동시성 | `duality.py` |
| 5 | **개발생산성 향상** | Lock-Free Reservations, Priority Transactions 시뮬레이션(2026-12-25 — 둘 다 세션 여러 개를 실제로 돌린 SSE) + **OCI 환경 모니터링**(2026-11-30, 회사 테넌시 중 내 컴파트먼트 — 현황 · 리소스 · 변경 이력 · 질문(표로). 옛 Property Graph 탭의 「현황」·「변경 이력」 을 옮김) | `productivity.py` · `envgraph.py` |
| 6 | **DB성능관리** | **정기 점검(Health Check) · 급한 AWR 분석** — 받은 자료를 넣으면 분석해서 보고서를 만드는 도구. 사용 설명서는 `docs/guides/05~09`(화면 머리의 「사용 설명서」 단추, 2026-12-06)(2026-12-03 옛 「AWR 분석」, **2026-12-04 서브탭 6개로 재편**: 0.수집-가이드 · **1.분석** · 2.진단결과 · 3.보고서 · 참고-KMS · SQL튜닝). 지금 동작하는 것은 **「0.수집-가이드」**(일의 종류별 요청 목록 · 그대로 보내는 안내문 · AWR 뽑는 법) 과 **「1.분석」** — ① 자료 분석(LLM 없음): **정기 점검 한 벌** — AWR 리포트 여러 장(스냅샷마다 한 장 → 화면 6개: 개요 · 부하 · 대기 · Top SQL · SQL 추적 · OS·메모리, Exadata 면 **「Exadata」**(2026-12-05 — 스마트 스캔 · 읽기 · 셀 I/O · 대기·SQL · 구성 · 이상치)) · **서버 자원 로그 sar.sh**(DB 서버 · 스토리지 서버) · **EXAchk 결과**(점검 결과 · 항목별 상세)를 같이 넣으면 개요 한 장에 모인다(2026-12-05) · AWR 수집 결과 `csv.zip`(화면 6개, 따로) — 종류는 서버가 알아본다 · **두 구간 비교**(2026-12-05 — 급한 AWR 분석: 정상 구간 대 문제 구간의 지표별 증감 · 새로 보인 대기 · SQL · 바뀐 파라미터. 구간은 폴더 둘 · 떨어진 묶음 · 부하가 가장 높았던 구간으로 먼저 고르고 화면에서 바꾼다) ② LLM 리포트 분석(시연용, 옛 AWR HTML 분석). **「2.진단결과」**(2026-12-05) — 1.분석에 넣은 자료를 **규칙이 판정**하고 사람이 채택 · 기각 · 직접 추가로 확정한다: 정기 점검 = 규칙 전부(영역별 문제 · 주의 · 양호 · 판정하지 못함, 기준은 선마다 출처 · 검증 상태) · 급한 분석 = 두 구간 좁히기(부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정) · EXAchk 항목 고르기(중요도 · 서비스 중 조치). 사람이 정한 것은 브라우저에만. **「3.보고서」**(2026-12-06) — 1.분석의 화면 정의와 2.진단결과에서 정한 것으로 **보고서 초안**: 정기 점검 결과서 · 급한 분석 보고, HTML 하나(차트는 SVG 가 안에, 인쇄하면 PDF) · Markdown + 차트 SVG zip. DB · 인스턴스 · 서버 · 셀 이름과 도메인은 별칭으로(사람이 더 바꿀 말을 더한다), 바꾼 뒤 남은 이름을 경고한다. LLM 을 거치지 않는다. 그리고 **「참고-KMS」 = 지식 라이브러리**(2026-12-04 — 진단 · 분석 · 튜닝에 쓰는 개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어를 주제별로, 본문까지 찾기. 현장에서 네트워크 없이 연다. 글은 저장소 밖 `KMS_DIR/library`. **이 Mac 에서 연 앱에서는 쓰고 고친다** — 빠른 추가(붙여 넣고 초안으로) · 편집기 · 용어, 고치기 전 글은 `_지난판` 에) — 그리고 **「판정 기준」**(2026-12-06, 구축 5단계 — 2.진단결과의 규칙이 쓰는 선 · 출처 · 검증 상태를 보고 이 Mac 에서 고친다. 받은 자료에서 온 선과 그 근거는 저장소 밖 `KMS_DIR/library/판정기준.json` 에만 두고, 이 Mac 에서 온 요청은 코드의 기본에 그 파일을 덮어쓴 기준으로 판정한다. 진단결과마다 같이 볼 참고-KMS 항목). 나머지 서브탭(SQL튜닝)은 뼈대. 설계 `docs/design/07` | `perf_kms.py` · `perf_criteria.py` · `perf_intake.py` · `perf_rules.py` · `perf_report.py` · `perf_awrset.py` · `perf_awrexa.py` · `perf_awrcmp.py` · `perf_sar.py` · `perf_exachk.py` · `perf_bundle.py` · `awr_analyzer_v2.py` |
| 7 | **라이브 데모** | 누르면 **데모 목록이 펼쳐진다**(2026-12-17, 옛 「AI Agent」 자리 — 목록은 DB 의 `LIVE_DEMO`, 이름은 거기서만 고친다): **문서 변경 영향도 분석**(화면 2026-12-24 — 서브탭 **문서변경 영향도 (기본)분석**(세 열 — **개정된 외부 규정 → 정비 대상 내규 → 개정안**(영향 경로 · 신·구조문대비표). [분석 실행] 전에는 왼쪽만 보인다. 정비 순서 · 내규 간 불일치는 아래에 접어 둔 보조 정보, 보고서. 2026-12-24 밤 다시 구성) · **처리방식 비교**(자연어 질문을 입력하고 「자연어 처리만 = Select AI · 벡터 검색 포함 = AI Vector Search · 온톨로지 함께 = RDF Graph 추론」 을 하나씩 실행 — 답 · 처리 단계 · 실행한 SQL / 벡터 SQL / SPARQL · 리턴 결과 · 결과 비교 · 정답 대조) · **문서 정보**(문서 목록과 조항 상세 · 온톨로지 모델 도식 — RDF 그래프의 상태 · 동기화 · 트리플 · SPARQL 은 2026-12-24 에 ③ Graph › RDF 의 「문서 온톨로지」 로 옮겼다. 온톨로지와 RDF 의 소개는 그쪽에서 한다). 엔진은 `app/di_*.py`, 설계 `docs/design/10`. **화면은 설명하는 곳이 아니다** — 만든 까닭 · 쓰는 법은 화면에 적지 않는다(설계 11.5)) · **AI Agent = Select AI Agent**(`DBMS_CLOUD_AI_AGENT` — 툴·에이전트·태스크·팀 정의, `RUN_TEAM` 대화(Thinking·단계 시간), Agent History — 화면의 글도 2026-12-24 에 이름과 값만 남겼다) | `live.py` · `agent.py` · `di_*.py` |

대상: Oracle 26ai의 AI·컨버지드 기능을 처음 접하는 개발자/DBA.
Oracle Autonomous Database + python-oracledb thin client 기반.

## Commands

```bash
# Setup
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # DB 접속정보 및 API 키 설정

# Run (로컬 개발 — 파일 변경 시 자동 리로드)
python main.py
# → http://localhost:8247

# 로컬(Mac) 상시 구동은 launchd — 개발용. uvicorn reload=True 라 .py 를 저장하면 스스로 재기동된다
#   (진행 중인 SSE 업로드·LLM 요청은 끊긴다 — 2026-09-05 실측). .env·web/dist 변경은 리로드 대상이 아니라 수동 재기동:
launchctl kickstart -k gui/$(id -u)/com.db26ai.server
curl -s http://localhost:8247/api/health
```

```bash
# 운영(2026-10-11 부터) = OCI VM ksh-vm-demo-01 (Oracle Linux 9 · Python 3.12 · Node 22). Mac 은 개발 전용.
#   서비스: systemd `db26ai` (uvicorn 127.0.0.1:8247) ← Caddy 리버스 프록시(HTTPS 자동, basic_auth) — https://193-122-126-219.sslip.io
#   배포: Mac 에서 git push → VM 에서
ssh -i ~/.ssh/ksh_oci_rsa opc@193.122.126.219
/opt/db26ai/deploy.sh           # git pull → venv pip → web build → systemctl restart db26ai → health → Caddy 호스트 갱신
#   2026-12-25: 재기동 뒤 60초 안에 health 가 답하지 않으면 로그 30줄을 찍고 종료 코드 1 (VM 파일은 교체함, 정의의 인프라 저장소 PR elegant-kim/oci-ksh-infra#8 은 병합 전)
journalctl -u db26ai -f         # 로그
#   .env 는 /opt/db26ai/app/.env (gitignore, scp 로 반입), Wallet 은 /opt/db26ai/wallet. docs/slides 는 VM 에 없다(필요하면 scp).
#   VM 구성(terraform·cloud-init)은 별도 저장소 ~/Dev/oci-ksh-infra (docs/02_작업계획서_데모AP서버.md).
```

```bash
# 검증 (X-1, 2026-09-04 도입)
pip install -r requirements-dev.txt
./venv/bin/python -m pytest tests/ -q     # 단위 + 통합(서버 없으면 자동 skip)
DI_GRAPH_TEST=1 ./venv/bin/python -m pytest tests/test_di_graph.py -q   # ⑦ 문서 변경 영향도 분석의 그래프 통합 테스트 — 켤 때만 돈다(5분쯤, DB 에 PYTEST_DI… 그래프와 추론을 만들고 지운다)
DI_GRAPH_TEST=1 ./venv/bin/python -m pytest tests/test_di_sync.py -q    # 테이블 → 그래프 반영과 영향 분석의 통합 테스트 — 전용 문서 세트 pytest_sync 를 만들고 지운다(5분쯤)
./venv/bin/ruff check .                   # 린트
scripts/check-secrets.sh                  # 커밋 전 시크릿 게이트
```

```bash
# 프론트 SPA (web/ — 2026-09-05 부터, 이식 중)
cd web && npm install                     # 최초 1회
npm run dev                               # 개발 HMR (http://localhost:5175, /api·/legacy 는 8247 로 프록시)
npm run build                             # undef-check + vue-tsc + vite → web/dist (FastAPI 가 서빙)
                                          # 타입 검사는 tsconfig.app.json 으로 한다(2026-12-25 부터 빌드에 포함 — 그 전의 `vue-tsc --noEmit` 은 검사할 파일이 0개였다, 개발노하우 3.4)

# 배포 한 방 = pytest + ruff + npm build + 재기동 + 스모크
scripts/deploy.sh
```

**서빙 규칙**: `/` 와 모든 비-API 경로 = `web/dist/index.html`(history 라우팅), `/assets` = 빌드 산출물, 미정의 `/api/*` = JSON 404. `/slides` = `docs/slides`, `/guide-img` = `docs/guides/img`(사용 설명서의 그림, 2026-12-06) — 둘 다 폴더 그대로(없으면 404).
`web/dist` 가 없으면 503 JSON — `cd web && npm run build`. 레거시(templates·static)는 Phase 6-1(2026-09-05)에 삭제됐다.
로그는 `db26ai.log` (gitignore 대상).

## Architecture

### Backend (Python FastAPI)

| 파일 | 줄수 | 역할 |
|------|-----|------|
| `main.py` | ~175 | FastAPI 엔트리, static 마운트, 라우터 등록, DB 풀 + 벡터 테이블 초기화 + **커넥션 풀 워밍** + keepalive 스케줄러. **DB 를 기다리는 일은 전부 백그라운드** — DB 에 닿지 않는 곳에서도 서버는 바로 뜬다(2026-12-04, 현장에서 쓰는 참고-KMS). 2026-12-25: 요청 검사 실패(422)도 `{success: false, error, detail}` · 환경변수 `WARM_POOL=off` 면 예열을 건너뛴다(같은 DB 에 확인용 서버를 하나 더 띄울 때) · uvicorn `reload_excludes` 로 `.claude/`(다른 세션의 워크트리)를 뺀다 **`reload_excludes` 는 `.claude` 폴더가 있을 때만 준다** — 없는 절대 경로를 주면 uvicorn 이 기동하지 못한다(2026-12-25 운영 VM 이 그렇게 내려갔다) |
| `app/sqlsafe.py` · `app/sse.py` | ~30 · ~70 | **SQL 에 끼우는 이름의 검사**(2026-12-25 — bind 로 넘길 수 없는 테이블·컬럼·뷰·모델 이름: `ident` · `one_of` · `literal`, 틀리면 ValueError → 400) · **SSE 응답 도우미**(`sse.stream(run(emit), cancel_on_disconnect)` — `step`(또는 지정한 이름) · `done` · `error`, 오류 로그는 가린다. DB 에 임시 객체를 만들고 지우는 작업은 `cancel_on_disconnect=False` 로 끝까지 돈다) |
| `app/config.py` | ~55 | `.env` → Settings 클래스 (DB, 임베딩, LLM 설정) |
| `app/database.py` | ~140 | oracledb 비동기 커넥션 풀 (min=1, max=5). **호출(DB 왕복) 제한은 접속마다**(2026-12-25 — 풀에는 그 속성이 없다): `session_callback`(async def 여야 한다)이 새 접속에 `DB_CALL_TIMEOUT_MS`(기본 120000, 0 = 없음)를 건다. 걸리면 `DPY-4024` 이고 접속은 계속 쓸 수 있다. 바꾼 값은 반납 뒤에도 남으므로 늘리는 자리는 `longer(conn, ms)` 로 — 하이브리드 인덱스 생성 · `SYNC_INDEX` 1800초, ONNX 적재 900초, 풀 워밍 300초(`vector_search`). `agent.run_team` 만 300초를 직접 걸고 되돌리지 않는다 · `connect_standalone(call_timeout_ms, keepalive_min)` — 풀 밖 단독 커넥션(LLM 호출 · RDF 만들기와 추론). `keepalive_min` 을 주면 그 분마다 TCP keepalive(`expire_time`) — 호출 하나가 몇 분씩 도는 추론에서 오가는 것이 없는 접속이 끊기지 않게(2026-12-23). **닿지 않는 DB**(2026-12-25) — `unreachable()`(마지막 확인이 오류 또는 8초 넘게 무응답, 커넥션이 전부 쓰이는 중과 풀 예열 중은 제외)이면 `get_pool()` 이 None 이라 API 가 바로 503. 확인(`_start_ping`)은 `/api/health` 와 닿지 않는 동안의 `get_pool` 이 시작한다 — 화면 없이 API 만 부르면 첫 요청은 접속 재시도를 기다린다. 아는 동안 `check_connection` 은 1.5초만 기다린다 |
| `app/select_ai.py` | ~820 | Select AI 핵심. **모든 GENERATE 는 `run_select_ai()` 한 곳**(프로필 해석 → 대화 params → 실행 → `AI_QUERY_LOG` 기록, 2026-09-29 PoC 1-A) · 대화 발급/삭제 · 대화에 쌓인 프롬프트(`USER_CLOUD_AI_CONVERSATION_PROMPTS`, 최근 50건) · `V$SQL` 의 Select AI 문장 10건(2026-12-25) · 프로필 관리(목록에서 `ENV_*` · `GX_*` · `PYTEST_GX_*` 질문용 프로필은 뺀다) · raw SQL 실행(`SELECT AI` 는 RAWSQL 로 로그) · 스키마 정보(응답에 조회 SQL `queries`) · Annotation(이름을 `sqlsafe` 로 전부 거른 뒤에 DDL, 실행한 DDL 을 `statements` 로) · EXPLAIN PLAN |
| `app/routes.py` | ~200 | 공통 6개 — health · llm/providers · guide 4(docs·docs/{key}·features·**slides**). 6탭 API 는 전부 `app/routers/<tab>.py` (D8 완료) |
| `app/selfcheck.py` · `app/routers/selfcheck.py` | ~860 · ~15 | 매뉴얼 › **시연 전 점검**(2026-12-25) `GET /api/selfcheck?deep=0|1` — 메뉴 차례의 그룹 여덟(공통 · ①~⑦), 항목마다 ok · warn · fail · skip 과 값 · 사유 · 여는 화면. **읽기만**(SELECT, 객체 생성 · 삭제 · DML 없음). 항목은 `CHECKS` 한 곳, 판정은 순수 함수 `judge_*`(`tests/test_selfcheck.py`). 항목마다 독립(제한 8초, 동시에 3개 = 풀 접속 상한), DB 에 닿지 않으면 DB 항목은 skip. `deep=1` = LLM chat · showsql · 임베딩을 실제로 호출(항목마다 30초, `AI_QUERY_LOG` 에 남지 않는다). 2026-12-25 이 DB 에서 41건 0.7~1.7초, deep 15.6초(예열 없는 서버) |
| `app/slides.py` | ~110 | **장표(PPT/PDF) 카탈로그** (2026-09-29, P5) — `docs/slides/` 의 덱(이미지/PDF 모드)과 기능 레지스트리 `slides` 앵커를 (deck, page) 로 푼다. 규칙은 `docs/slides/README.md` |
| `app/routers/envgraph.py` | ~190 | ③ Property Graph 17개 엔드포인트 `/api/env/*` (2026-11-28, 옛 `/api/graph/*` 대체). 탭마다 라우터는 `app/routers/` 에 모인다 |
| `app/rdf.py` · `app/routers/rdf.py` | ~620 · ~145 | ③ Graph › RDF 9개 엔드포인트 `/api/rdf/*` (2026-12-17, 설계 `docs/design/09` 5 · 6절. 2026-12-25 — `recent-queries`(V$SQL 의 `SEM_MATCH` · `DEMO_RDF` 문장) · 화면에서 적은 SPARQL 은 풀 밖 접속 · 제한 60초). **RDF 접근은 이 모듈 한 곳**(⑦ 문서 영향분석도 여기를 쓴다) — 네트워크 `DEMO_RDF`(앱 스키마 소유) 안에 그래프 묶음(`GraphSet`)마다 원본 그래프 1 + 추론 그래프 2(RDFS · OWLPRIME). 읽는 길 둘: SPARQL(`SEM_MATCH` — 문장은 리터럴로 조립, 따옴표를 겹쳐 문자열 안에만 넣고 그래프 · 네트워크 이름은 상수만) · SQL(뷰 `…#RDFM_<그래프>` · `…#RDFI_<추론>` 을 `…#RDF_VALUE$` 와 세 번 조인 — 트리플 표 · 건수). **그래프 탐색**(2026-12-25, `GET /api/rdf/graph` — `graph` · 순수 함수 `build_graph`: IRI = 노드, 목적어가 IRI 인 트리플 = 간선, 글자 값 = 노드 속성, 추론은 원본에 없는 것만 `inferred`, 간선 500건까지. 어휘 줄을 빼는 조건 `vocab_filter` 는 트리플 표와 같이 쓴다. 단위 테스트 `tests/test_balance_rdfgraph.py`). `check_sparql` 이 SELECT · ASK 만 통과시킨다(문자열 · IRI · 변수 이름 안의 낱말은 보지 않는다). 표본(`SAMPLE_TRIPLES` 85건 — 지어낸 가족 14명 4세대, 이름 공간 `https://db26ai.example/family#`, 어머니 · 아버지 ⊂ 부모 ⊂ 조상(전이) · 자녀는 부모의 역 · 배우자와 형제자매는 대칭) · 추론 비교의 예시 넷(`INFER_QUERIES` — 사람은 누구 0→14 · 부모 0→2 · 조상 0→8 · 자녀 0→2, 기대 건수를 테스트가 지킨다) · SPARQL 예시가 여기 있다. 만들기 · 지우기는 풀 밖 단독 커넥션(네트워크 12초 · 추론 하나에 12~23초), 만들기는 SSE. 통합 테스트는 전용 묶음 `PYTEST_RDF` 만 만들고 지운다. Java 가 꺼진 DB 면 SPARQL 오류에 까닭(`java_hint`)을 싣는다 |
| `app/pgxask.py` | ~250 | ③ Property Graph 예제의 **질문**(2026-12-25) — 자연어 → Select AI `showsql` → SQL/PGQ → 거름 → 앱이 읽기 전용으로 실행(200건 · 60초). 세트마다 프로필 `GX_<코드>_PGQ`(통합 테스트 `PYTEST_GX_…`, object_list = 그 그래프 하나, 모델 · 크리덴셜은 OCI 질문의 기준 프로필에서 복사). 안내문 = 세트 정의에서 조립한 정점 · 간선 · 속성 + 손으로 적은 줄(`pgx.Ask.notes`) + 공통 줄. 거름은 `envask` 의 토큰 검사 클래스에 허용 목록(그 세트의 테이블 · 그래프)만 바꿔 쓴다. 이력 `AI_QUERY_LOG.source = 'PGX'`. 문장을 만들지 못하면 한 번 더 묻는다(거름에 걸린 문장은 다시 묻지 않는다). **예시 질문(`pgx.Ask.examples`, 세트마다 6개)은 10회씩 물어 9회 이상 정답인 것만**(2026-12-25 측정 765회 — 안내문 없음 SNS 36/50 · 금융 28/55, 있음 107/115 · 102/110. 정답 건수는 `tests/test_balance_pgx.py` 의 `ASK_ANSWERS` 가 시드에서 다시 계산한다. 금융의 깔때기 질문은 2/10 이라 뺐다). 안내문을 고치면 예시를 다시 잰다. 질문이 있는 세트는 SNS · 금융(`course` 없음) |
| `app/pgx.py` · `app/routers/pgx.py` | ~1,550 · ~175 | ③ Graph › Property Graph 의 **예제 세트** 12개 엔드포인트 `/api/pgx/*` (2026-12-25). 세트 = 테이블 · 시드 · 그래프 정의 · 대표 질의 — **전부 `pgx.py` 의 레지스트리(`SETS`)에 데이터로 있다**(화면은 이름 · 질의를 받아 그리고 예제의 낱말을 부품에 적지 않는다). `social`(SNS — `GX_SNS_PERSON`/`FOLLOW`/`POST`/`LIKE` + `GX_SNS_GRAPH`, 질의 5) · `bank`(계좌 이체 — `GX_BANK_ACCOUNT`/`TRANSFER` + `GX_BANK_GRAPH`, 질의 4: 순환 거래 · 자금 추적 · 경유 계좌 · 깔때기) · `course`(대학 수강, Graph › 공통 전용 — `GX_CRS_STUDENT`/`COURSE`/`PREREQ`/`ENROLL` + `GX_CRS_GRAPH`, 질의 5). 질의마다 SQL/PGQ 와 **같은 답의 JOIN** · 기대 건수, 실행 결과에 강조할 노드 · 간선. 데이터는 지어낸 것이고 고정 씨앗이라 코드가 같으면 같은 행. 만들고 지우는 객체는 `GX_`(테스트는 `PYTEST_GX_`) 이름만, 한 번에 하나(실행 중 409), 생성은 SSE. 테스트 `tests/test_balance_pgx.py`(DB 없이 — 시드 지문 · 건수를 파이썬으로 다시 계산) · `tests/test_api_smoke.py::TestPgx`(SQL/PGQ 와 JOIN 의 답이 같은지). OCI 환경 그래프(`envgraph.py`)와는 따로 |
| `app/routers/productivity.py` | ~65 | ⑤ 개발생산성 3개 엔드포인트. 시뮬레이션 둘은 SSE(2026-12-25) — 요청 모델에 범위 검사, DB 없음 503 · 다른 시뮬레이션 실행 중 409 |
| `app/routers/duality.py` | ~160 | ④ Duality 14개 엔드포인트 (5-3 에서 분리, 2026-12-25 뷰 구조 · 초기화 · 문서 추가/삭제). `view_name` 은 `DUALITY_VIEW_DDLS` 목록으로 거른다. 오류는 400 · 404 · 409 · 500 · 503 |
| `app/routers/awr.py` | ~190 | ⑥ DB성능관리 › 1.분석의 LLM 리포트 분석(시연용) 3개 엔드포인트 + 세션 캐시 (5-4 에서 분리, 2026-12-25 — 세션 ID 는 uuid, 20개까지, 원문 응답에 CSP `sandbox`, 파싱은 `to_thread`). **분석은 SSE 가 아니라 JSON 1회** |
| `app/routers/perf.py` | ~560 | ⑥ 1.분석의 **자료 넣기** 3개 · **두 구간 비교** 1개 · 3.보고서 1개 + 참고-KMS(지식 라이브러리) 읽기 3개 · **쓰기 7개** · **판정 기준** 읽기 1 · 쓰기 2 엔드포인트 `/api/perf/*` (2026-12-03, 여러 파일 · 쓰기 2026-12-04 · 판정 기준 2026-12-06). 판정 · 좁히기 · 보고서는 요청마다 기준 한 벌을 고른다(`_criteria` — 이 컴퓨터에서 온 요청이면 참고-KMS 의 판정 기준, 아니면 코드의 기준. 표본은 (종류, 기준의 판)마다 한 번 만들어 둔다). KMS 쓰기는 `KMS_DIR` 이 있고 **이 컴퓨터의 화면에서 온 요청만**(loopback · `X-Forwarded-For` 없음 · Host 와 Origin 이 localhost — 다른 사이트 · DNS 재바인딩 차단), 아니면 403. SQL 구문 검사는 SELECT · WITH 만 `cursor.parse`(실행 안 함), DB 에 닿지 않으면 검사 없이 까닭만. 올리기는 `PERF_UPLOAD=on` 일 때만(기본 off → 403), 표본은 언제나(여섯 가지 — csv · awr · hc · sar · exachk · urgent, 한 번 만들어 둔다). 파일 하나(`file`) 또는 여러 개(`files`, 1,000개까지) + 브라우저가 거른 파일 이름(`ignored`) — 종류는 `perf_intake` 가 알아본다(파일 이름에 폴더 경로가 실려 온다 — 화면의 이름표는 파일 이름만). **서버는 올린 자료를 남기지 않는다**(읽고 화면 정의만 돌려준다) — 두 구간 비교도 화면 정의에 실려 간 재료(`compare_input`)를 되돌려 받아 다시 계산한다(표본은 이름만, 넣은 자료의 재료는 `PERF_UPLOAD=on` 일 때만 · 64MB까지) — 2.진단결과의 두 구간 좁히기(`narrow`)도 같은 구간으로 다시 계산해 같이 돌려준다 |
| `app/routers/nl2sql.py` | ~730 | ① NL2SQL 엔드포인트 전부(ask · profiles · set-profile · annotations 2 · schema-info · explain-plan · execute-sql · env-info · conversations 3 · recent-queries · history 3 · presets 4 · feedback 5 · fewshot 4 · accuracy-scenario · compare-profiles · 프로필 생성 도우미) + 요청 모델 + `VALID_ACTIONS`. SSE 셋은 `_progress_stream`(→ `app/sse.py`) |
| `app/ai_log.py` | ~160 | AI_QUERY_LOG **읽기** — 이력 표(바인드 필터·페이징)·요약·상세 (2026-09-29 PoC 1-C). 요약의 프로필별 줄에 지금 없는 프로필은 `DELETED`(2026-12-25, 행은 지우지 않는다). 쓰기는 `select_ai.py` |
| `app/presets.py` | ~90 | AI_PROMPT_PRESET CRUD — 예시 질문 프리셋 (PoC 1-D) |
| `app/profiles.py` | ~130 | 프로필 생성 도우미 — 프로바이더/OCI 리전 메타, 폼 → CREATE_PROFILE attributes, 크리덴셜 유형 추정 (PoC 3-A) |
| `app/compare_profiles.py` | ~45 | 프로필(모델) 비교 실행 — `accuracy._solve` 재사용 (PoC 3-C) |
| `app/accuracy.py` | ~145 | 정확도 개선 시나리오 ①②③ — 프로필 속성 토글(SET_ATTRIBUTE)·피드백 등록·복원, SSE (PoC 2-B·2-C). 2026-12-25: 서버에서 한 번에 하나(`SCENARIO_LOCK`), ① 에도 showprompt, 속성이 없던 프로필은 `false` 로 되돌린다 |
| `app/fewshot.py` | ~185 | Few-shot 일괄 등록 — 파일 파싱(헤더 느슨) · EXPLAIN PLAN 검증 · SSE 등록(행당 LLM 1회, 행마다 FEEDBACK 호출문 `call`) · 프로필 피드백 전체 삭제 (PoC 2-A) |
| `app/feedback.py` | ~170 | 답변 피드백 — `DBMS_CLOUD_AI.FEEDBACK` + `AI_FEEDBACK_LOG` 한 트랜잭션, 상태(embedding_model·`_FEEDBACK_VECINDEX`·건수) (PoC 1-B). 저장 응답과 목록에 실행한 호출문(`call`, 화면 표시용 — 실행은 bind). 실측 근거는 `docs/verified-signatures.md` §6 |
| `app/live.py` · `app/routers/live.py` | ~50 · ~320 | ⑦ 라이브 데모 — `/api/live/*`: 문서 변경 영향도 분석의 화면(`/spaces/<문서 세트>/…` 18개, 서비스는 `di_live.py` · `di_docs.py`, 오래 걸리는 것은 SSE)과 메뉴에서 고르는 **데모 목록**(`LIVE_DEMO`: demo_key · label · kind(docimpact, agent) · space_key · note · hidden · sort_order, 2026-12-17). 표가 없거나 DB 에 닿지 않으면 코드의 기본 목록(중립 이름 둘, `ready: false`) — 메뉴는 언제나 돈다. **시연 대상의 이름은 코드 · 주소에 적지 않는다**(DB 의 label 만 고친다) |
| `app/di_onto.py` · `di_facts.py` · `di_graph.py` · `di_queries.py` · `di_paths.py` · `di_scope.py` · `di_sample.py` | ~320 · ~200 · ~920 · ~170 · ~370 · ~75 · ~250 | ⑦ 라이브 데모 › **문서 변경 영향도 분석의 그래프 층**(2026-12-23 — 설계 `docs/design/10` 작업 계획의 1번). `di_onto` = **어휘의 정본**(종류와 관계의 계층 · 속성 사슬 11 · 전이 4 · 대칭 1 · 역 2 · 한글 이름표 — 트리플 240건, 어휘의 판) — 추론은 숨은 한 단계 관계만 만들고(조문끼리 기대는 관계를 전이로 두지 않는다 — 끝나지 않았다) 여러 단계는 질의의 경로가 따라간다, 윗단위가 스스로 기대는 것은 아랫단위가 물려받는다(`within` + 사슬 셋). `di_facts` = 사실을 층별 트리플로(구조 STR · 규칙이 뽑은 관계 REL · LLM 이 뽑은 관계 LLM · 속성 ATT · 변경 CHG — 층은 그 사실을 얻은 방법으로 정한다). `di_graph` = 한 문서 묶음(`Space`) = 온톨로지 그래프 1(묶음마다 한 벌) + 층 그래프 5 + 추론 1(OWL2RL, `INC=T,PROOF=T` — 온톨로지 · 구조 · 관계 둘만 넣는다) + 그래프 묶음 1(`DI_<코드>_ALL` — 속성 · 변경까지 한 이름으로 묻는다): 만들기(`build` — **추론을 둘로 나눈다**: 어휘만 넣고 한 번, 사실을 다 넣고 더한 만큼만 한 번. 다 넣고 한 번에 추론하면 트리플 2만 7천 건에서 23~25분, 나누면 2분 30초이고 만드는 것은 같다) · 더하기(`extend`, 증분 추론) · 층 바꾸기(`replace_layer` — `DELETE` + `INSERT` 한 트랜잭션, 추론을 다시 하지 않는다. 개정판을 올릴 때 하는 일) · 끊긴 만들기의 마무리(`finish` — 도는 추론은 기다리고, 취소돼 `FAILED` 로 남은 추론은 지우고 다시 하고, 없는 것만 만든다. 사실을 넣다가 죽은 묶음은 거부한다 — 만들기가 추론 밖의 그래프 둘을 맨 나중에 만들어서 그래프가 다 있는지로 안다) · 상태(`status` — 추론의 상태와 「지금 도는가」) · **동기화(`sync` — `read_layers` 로 그래프에 든 사실을 읽어 넣을 사실과 비교하고 `plan_sync` 가 가장 싼 방법을 고른다: 할 일 없음 · 마무리 · 추론 밖의 층만 바꾸기 · 더하고 증분 추론 · 처음부터. 끝나면 다시 읽어 확인한다)** · 질의(`select` — 옵션 `ALL_MAX_PP_DEPTH(0)` = 한도 없음. `depth` 를 주면 그 걸음 수까지만 따라간다 — 그래프에서 잰 값만 준다, 하나 모자라면 가장 먼 것이 말없이 빠진다) · 근거(`load_proofs` — 추론 뷰의 `EXPLAIN` 을 잎까지. **잎의 층은 근거의 그래프 번호가 아니라 그 사실을 층 그래프에서 찾아 정한다** — 더한 만큼만 한 추론은 새로 넣은 사실을 추론 그래프의 번호로 적는다) · 한 단계 관계(`edges`) · 지우기(`drop`). 만들기 · 추론은 풀 밖 단독 커넥션(호출 제한 60분 · keepalive — 추론을 부른 접속이 끊기면 다시 붙어 도는 추론을 기다렸다가 이어 간다), 만든 뒤 옵티마이저 통계(`ANALYZE_RDF_GRAPH` · `ANALYZE_INFERRED_GRAPH`). 그래프 이름은 이 모듈이 만든 것만 쓴다. `di_queries` = **질의 32개**(답을 내는 것 23 + 도움 질의 9, 설계 2절의 답 열두 가지)와 질의의 규칙 다섯 — 술어를 변수로 두지 않는다 · 문서의 종류 조건은 `internal_units` 한 곳에서만 묻는다 · 경로가 든 질의에 다른 조인을 붙이지 않는다(둘 자리 후보 — 「주제가 같은 단위」 · 「같은 조의 다른 부분에 기대던 단위」 — 도 재료만 묻고 앱이 맞춘다. 부분-전체의 경로 둘을 이은 한 문장은 실제 구조의 묶음에서 0.3초 아래와 17초를 오갔다) · 힌트를 쓰지 않는다(규모에서 같은 질의가 20ms 와 10초를 오갔다 — 설계 3.4) · **조문 사이의 경로가 든 질의(`Query.path` 가 적힌 셋과 `impact_of` · `below_of`)는 그래프에서 잰 깊이로 묻는다**(한도 없이는 인용이 촘촘한 묶음 — 단위 1,300개 — 에서 영향 질의 하나가 21초, 잰 깊이로는 같은 답이 0.1초). 개정으로 새로 적힌 관계(신설 단위가 적은 것 · 있던 단위를 고치며 새로 적은 것)는 변경 층에 있어 추론이 올리지 않는다 — 글에 적는 관계의 이름으로, 변경 층에만 묻는다(`added_basis`). 어느 변경이 적었는지는 변경 사건의 `newlyRefersTo` 가 가리킨다(한 층에 개정이 여럿이어도 앞 개정이 적은 관계가 뒤 개정의 변경에 실리지 않는다). `di_paths` = 경로 풀기(순수 함수 — `classify`: 한 단계 관계에서 영향 범위 · 단계 수 · 등급(반영/확인) · 길. DB 의 경로 질의와 답이 같다는 것을 통합 테스트가 지킨다)와 앱이 거르고 세는 것(`internal_rows` · `external_rows` · `below_rows` · `without_self` — 서로 인용하는 고리 위의 바뀐 단위는 DB 의 경로 질의가 그 자신도 돌려준다, 그것을 뺀다 · `count_by_owner` · `shared_basis`), 경로 질의에 줄 깊이 재기(`path_depth` — 가장 먼 두 단위 사이의 걸음 수. 「반영」 경로는 관계를 줄여 따로 잰다), 둘 자리 후보 맞추기(`same_article` — 신설 단위가 든 조의 어느 부분에든 스스로 기대던 단위 · `same_topic` — 주제가 같은 단위), 개정으로 새로 적힌 관계가 가리킨 것의 재료(`added_bases` — 신설 단위나 고쳐진 단위가 새로 기대게 된, 이미 있던 단위. 신설 단위는 같은 개정의 새 윗단위에서 물려받는다 · `basis_kind` — 그 관계가 대상에 하는 일: 제한 · 보충 · 가리킴). `di_scope` = 적용 범위로 거르기와 「해당 없음」(가까이 적힌 범위가 이긴다 — OWL 로 못 적어 앱이 한다, 모든 짝이 서로소일 때만 뺀다). `di_sample` = **지어낸 표본 묶음**(외부 문서 넷 「…(예시)」 · 내부 문서 일곱 · 개정 셋 · 변경 14개 — 실제 규범의 이름 · 조 번호를 쓰지 않는다)과 `fingerprint()`(어휘 · 추론 설정 · 질의 · 표본의 지문). 테스트 둘: `tests/test_di_units.py`(DB 없이 — 어휘 · 질의의 규칙 · 경로 · 범위, 그리고 「DB 에서 확인한 판」 의 지문 `VERIFIED_IN_DB`: 어휘 · 질의 · 표본을 고치면 떨어져서 통합 테스트를 다시 돌리라고 알린다) · `tests/test_di_graph.py`(`DI_GRAPH_TEST=1` 일 때만 — 전용 묶음 `PYTEST_DI` 를 만들고 답 열두 가지 · 질의마다의 줄 수 · 근거 · 층 바꾸기 · 증분 추론 · 끊긴 만들기 네 경우 · 나눠 한 추론이 한 번에 한 추론과 같은 줄을 만드는지 · 잰 깊이로 물은 답이 한도 없이 물은 답과 같은지(하나 적게 주면 맨 끝이 빠지는지) · 개정으로 새로 적힌 관계가 가리킨 것(신설 단위 · 고쳐진 단위) · 서로 인용하는 조문(고리)에서 DB 가 표적 자신을 돌려주고 그것을 빼면 앱의 답과 같은지를 본 뒤 지운다, 5분쯤) |
| `app/di_manuscript.py` | ~1,430 | ⑦ 문서 변경 영향도 분석의 **원고 도구**(2026-12-23 — 설계 `docs/design/10` 8.4, 작업 계획의 2번). 가상 문서는 정답을 먼저 정하고 글로 푼다: **원고**(한 파일 = 한 문서의 한 판, 머리말 TOML + 조문의 글 + 표시 `{{cite …}}` · `{{req …}}` · `{{def …}}` · `{{term …}}` · `{{role …}}` · `{{scope …}}` + 머리 표시 `@implements` · `@topic` · `@was` · `@aspect` … · 읽기에 따라 다른 관계 `@maybe` — 정답에도 오답에도 세지 않는다)에서 글(`text` · `html` — PDF 로 찍을 것, 표시가 남지 않는다)과 정답(`facts` — `di_facts.Facts`, 층별 트리플)과 변경 사건(`changes` — 앞뒤 판을 견줘서)과 뽑기를 잴 때 견줄 기록(`records` — 단위, 인용과 그 문구의 자리, 용어, 요건)을 같이 낸다. 형식의 정본은 이 모듈의 머리말. 단위는 줄 머리의 번호로 가르고(`제n조` · `①` · `1.` · `가.` · `1)` · 부칙 · 별표 · 서식, 매뉴얼은 `12.` · `12.1` · `-`), 번호가 건너뛰면 오류다. 인용 문구는 대상의 번호에서 만들거나 적은 문구에 그 번호가 있는지 보고, 번호는 **그 글을 쓴 때의 판**의 것이다(`as_of`). 조문의 정체성은 번호가 아니다 — 개정판에서 밀린 조문은 `@was`, 밀려난 자리의 새 조문은 이름에 `v2`. **새 단위에 적은 표시는 모두 변경 층으로 간다**(인용 · 용어 · 요건), 있던 단위를 고치며 새로 적은 인용도 변경 층에 가고 새로 적힌 관계의 대상은 그 변경에 실린다(`Change.refers` → `newlyRefersTo`) — 새 요건을 이미 받는 내부 요건은 `{{req … covered …}}`, 새 용어와 같은 것을 가리키는 내부 용어는 `{{def … covered …}}`, 값이 있는 새 요건은 변경의 새 값으로 실린다. 편 · 장 · 절 · 관의 머리(`# 제1편 …`), 날짜가 다른 부칙 여럿, 따옴표로 묶은 고유 이름 안의 낱말(용어를 쓴 것으로 보지 않는다)을 읽는다. 잘못은 한 번에 전부 알리고(`ManuscriptError.errors` — 제어 문자도 줄 번호와 함께 거부한다: 받은 글의 깨진 글자는 PDF 에서 뽑은 글과 어긋난다), 표시를 빠뜨린 용어 · `@was` 를 빠뜨린 것 같은 조는 경고(`Corpus.warnings`). 묶음 설정은 원고 폴더의 `space.toml`(범위 · 회사 · 조직 · 역할 · 주제 · 승인). 표본 원고 `sql/seed/doc_impact_sample/`(전부 지어낸 것 — `di_sample` 과 같은 내용)이 내는 사실이 손으로 적은 표본과 층마다 같다는 것을 `tests/test_di_manuscript.py`(DB 없이)가 지킨다. DB · LLM 을 안 쓴다 |
| `app/di_pdftext.py` · `di_split.py` · `di_cite.py` · `di_terms.py` · `di_reqs.py` · `di_extract.py` | ~140 · ~440 · ~630 · ~310 · ~190 · ~250 | ⑦ 문서 변경 영향도 분석의 **규칙으로 추출하기**(2026-12-23 — 설계 `docs/design/10` 6.1 · 6.4, 작업 계획 4번. 표에 넣는 것은 아래 `di_store`. **올리는 화면은 아직 없다** — 스크립트 `di_load.py`, 화면은 작업 계획 12). `di_pdftext` = PDF 에서 글의 줄(pdfplumber — 줄마다 자리를 읽어 「앞 줄에서 넘어온 줄일 수 있는가」 를 정한다, 쪽 번호 · 되풀이되는 머리와 꼬리 줄 · 제어 문자를 걷는다. 들여쓰기 자리의 줄은 가운데 줄로 보지 않는다). `di_split` = 줄 → 조문 단위의 나무(`XDoc` · `XUnit` — 자리의 이름은 원고 도구와 같다). **너그럽게 읽는다**: 번호가 건너뛰어도 받고(일부만 실은 문서), 넘어온 줄일 수 있는 줄은 번호가 바로 다음일 때만 머리로 보고(줄 머리의 「제3조에 따라」 · 날짜의 꼬리 「3. 25.>」), 목차는 버리고, 같은 자리가 두 번이면 적어 둔다. 글머리표는 「-」 · 「•」 · 「ㆍ」(넘어온 줄의 가운뎃점은 빼고). 아랫단위까지 모두 삭제된 항은 삭제로 본다. `di_cite` = 인용 풀기와 관계의 종류(`Library` — 묶음의 문서들과 글을 쓴 때의 판 · `extract_cites` · `outside_docs`): 연달아 적은 자리 · 범위 · 나열(괄호를 건너도 앞의 자리를 잇는다) · 같은 조 · 전항 · 별표와 서식 · 매뉴얼의 「12. 제목」 · 문서 이름과 약칭(약칭에는 통하는 자리가 있다 — 「이하 이 조에서」 가 문서 전체의 것을 덮지 않는다). 묶음에 없는 문서를 가리킨 것은 `outside`, 문서는 있는데 번호가 없는 것은 `missing` 으로 남긴다. 관계 = 앞뒤의 말(에도 불구하고 · 준용 · 위임 · 이 서식은) + **문서의 위아래**(`DOC_RANK` — 내부 문서가 윗문서의 조문을 가리키면 근거, 같은 문서 안은 항의 첫머리일 때만, 외부 규범끼리는 인용으로 둔다). `di_terms` = 용어(정의 조의 호 · 본문 안의 약칭 · 이름 뒤 괄호의 정의 「○○(…을 말한다. 이하 이 장에서 같다)」 · 통하는 자리 · 따르는 용어 · 정의에 쓴 용어)와 쓰는 자리(긴 이름부터, 낫표 · 따옴표 안의 고유 이름은 빼고. **다른 문서의 용어가 통하는 자리**: 내부 문서가 가리킨 내부 문서와 윗단계 내부 문서는 문서 전체, 외부 규범은 그 규범을 가리킨 조 안에서만), 그리고 사전으로 찾는 역할 · 범위의 후보(`extract_mentions` — 묶음 설정의 이름표와 `aliases`). `di_reqs` = 요건의 숫자(기한 · 사전 기간 · 주기 · 보존 기간 · 한도 · 금액 · 정족수 → 종류 · 방향 · 단위 · 값, `<개정 …>` 꼬리표의 날짜는 읽지 않는다)와 규칙이 잇는 이행(`link_by_rule` — 같거나 윗단계 문서의 조문을 인용했고 종류와 단위가 같다. 후보가 여럿이면 하나만, 값이 느슨해도 잇는다). `di_extract` = 묶음의 판 전부를 한꺼번에 뽑고(`extract_space` — 인용 · 따르는 용어 · 요건 잇기는 글을 쓴 때의 판을 본다) 원고의 정답과 견준다(`score` · `report` · `check_corpus` — 재현은 정답 전부에, 정밀은 내부 문서에만. 값 없는 의무 · 인용 없는 이행 · 주제는 견주지 않는다). 실측은 설계 6.4 — **규칙을 그 두 묶음의 정답을 보며 다듬은 값이다**. 테스트 `tests/test_di_extract.py`(DB 없이 — 표본 원고의 숫자를 박아 두고, 지어낸 글로 모양마다). DB · LLM 을 안 쓴다 |
| `app/di_diff.py` | ~1,360 | ⑦ 문서 변경 영향도 분석의 **개정판 비교 = 버전 diff**(2026-12-23 — 설계 `docs/design/10` 6.5(방식과 정확도) · 4.10, 작업 계획 7번. 결과는 화면의 영향도 분석 › 변경 내역에). `diff_space(추출 결과, Library)` → 버전마다 `VersionDiff`(조문 ID `keys` · 용어 ID · 요건 ID · 변경 사건 `changes` · 시행일 · 메모). ① **조문 매칭**(`match`): 번호와 글이 그대로인 것을 기준점으로 → 순서를 지키는 정렬(DP, IDF 를 준 두 글자 조각의 Dice) → 옮겨 간 조문 → 남은 것만 번호로 → 「삭제」 자리 → 합치기 · 나누기(번호가 그대로인 쪽이 ID 를 잇는다). **번호를 먼저 보지 않는다** — 새 호가 끼어들어 밀린 것을 개정 여럿으로 읽는다 ② **조문 ID**: 앞 버전의 것을 잇고 새 조문은 처음 나온 자리(쓰인 이름이면 `v2`) — 원고 도구의 규칙과 같다 ③ **변경 사건**(`Change`): 신설 · 개정 · 삭제 · 번호 이동 + 성격(수치 · 용어 · 의무 신설과 강화 · 예외 삭제 · 범위 · 주체 · 자구), 앞뒤의 값과 이름, 새로 적은 인용의 대상. **규칙으로 정하지 못한 성격은 비워 둔다**(여러 단계로 퍼지는 안전한 쪽 — 6단계 LLM 이나 사람이 채운다), 「자구」 는 확실할 때만. 시행일은 새 부칙 → 본문의 「이 …은 …부터 시행한다」. `score` · `report` = 원고의 정답과 비교. 테스트 `tests/test_di_diff.py`(DB 없이 — 표본의 정답, 모양마다, 무작위로 고친 변형 60벌). DB · LLM 을 안 쓴다 |
| `app/di_store.py` | ~880 | ⑦ 문서 변경 영향도 분석의 **테이블(`DI_*`)에 저장하고 읽기**(2026-12-23 — 설계 `docs/design/10` 6.2, 테이블의 정의 `sql/setup/63`). 테이블이 정본이고 그래프는 여기서 만든다. `save_space`(문서 세트와 사전) · `put_doc`(문서 한 버전과 조문 — 같은 버전은 거부, `replace=True` 면 그 버전만 갈아 끼운다 — ② Vector Search 의 문서와의 연결은 이어 간다) · `put_facts`(세트 전체의 규칙 층을 바꿔 넣고 `aligned = 0` — 인용이 다른 문서의 버전을 가리키므로 문서를 하나라도 바꾸면 세트를 통째로 다시 추출한다. LLM · 사람이 넣은 줄과 확정한 역할 · 범위는 남고, 사람이 뺀 인용(`active = 0`)은 되살리지 않으며, 용어 · 요건은 자리와 글이 같으면 번호를 지킨다) · **`put_diffs`(개정판 비교의 결과 — 조문 ID `DI_PROV`, 용어 · 요건 ID, `DI_REVISION` · `DI_CHANGE`, `aligned = 1`. 개정의 번호 · 사람이 넣은 이름과 시행일 · LLM 이나 사람이 고친 사건은 남는다. 앞 버전이 달라지면 그 개정의 사건은 새로 만든다)** · **`put_llm`(LLM 이 읽은 것으로 LLM 층을 통째로 바꿔 넣는다 — 앞의 LLM 층을 걷고 규칙 층을 되살린 다음 얹는다. 사람이 넣거나 고친 줄은 그대로, 사람이 뺀 줄은 다시 읽어도 뺀 채로)** · `read_docs` · `read_space` · `read_diffs`(저장하기 전과 같은 모양으로) · `differences` · `diff_differences`(둘을 비교한다) · `counts` · `drop_space` · **`clear_docs`(문서 세트의 줄은 두고 문서만 지운다 — 통째로 다시 넣을 때. 예시 질문 · 정답표 · 실행 이력이 세트의 줄에 딸려 있어 `drop_space` 로 지우면 함께 사라진다)**. **그래프 쪽**(2026-12-23): `read_snapshot`(그래프로 바꿀 재료 — 모든 층, 쓰는 줄만, `aligned = 0` 이 있으면 거부) · 그래프의 상태(`graph_row` · `claim_graph` · `save_graph` · `fail_graph` · `clear_graph`) · 한 단계 관계(`read_edges`) · 기준 버전(`read_graph_roles` · `keep_graph_roles`) · `touch`(테이블을 고치는 함수들이 먼저 부른다 — READY 를 STALE 로). 차례는 `put_doc` → `put_facts` → `put_diffs` → `put_llm`. **커밋은 부르는 쪽이 한다.** 테스트 `tests/test_di_store.py`(전용 세트 `pytest_store` 만 만들고 지운다, 20초 안팎) |
| `app/di_llm.py` · `app/di_prompts.py` · `app/di_llm_score.py` | ~1,550 · ~360 · ~90 | ⑦ 문서 변경 영향도 분석의 **LLM 으로 추출하기 — 글에 번호로 적히지 않은 관계**(2026-12-23 — 설계 `docs/design/10` 6.6(방법과 측정), 작업 계획 6번. **실행하는 화면은 아직 없다** — 스크립트 `di_llm.py`, 화면은 작업 계획 12). `di_prompts` = 질문의 글(개정 검토 의견의 것도 여기 있다). `di_llm` = `Reader` 가 추출한 것(`Extraction` · `Library` · 개정판 비교)에서 질문을 만들어 `ask`(프롬프트 여러 개 → 답 여러 개)로 보내고, 답을 검사해 `Reading` 으로 낸다 — 이행 `links`(일부만 정한 조문은 `partial`) · 주제와 역할과 범위 `tags` · 더한 요건 `reqs` · 요건의 이름과 방향 `marks` · 요건 잇기 `req_links` · 같은 용어 `terms` · 새 의무 `events` · 버린 답 `dropped` · 답을 받지 못한 질문 `failed`(`dump`/`load` 로 남긴다). **짝마다 질문 하나 · 세 번 물어 절반이 넘은 답만 · 판정은 코드가**(다루는 것과 하는 일을 따로 고르게 한다). 이행은 조끼리 넓게 묻고 항목끼리 다시 확인한다. 근거 문구의 낱말이 그 조문에 없으면 버린다(`has_quote` — 가운데의 말을 빼고 옮긴 것은 받는다). 답을 받지 못한 질문은 「없다」 가 아니다. **글의 구조로 아는 것은 묻지 않거나 걸러 낸다**: `points_away`(다른 규범을 따르라고만 적은 자리) · `given_down` · `basis`(문서 전체의 근거) · `says_basis`(그 문서에서의 근거를 번호로 적어 둔 항목) · `through` · `nearest_numbers` · `aside`. 인용의 종류와 개정의 성격은 묻지 않는다(재 보니 규칙보다 나빴다). `di_llm_score` = 원고의 정답과 비교(원고에 `@maybe` 로 적은 것은 맞은 것으로도 틀린 것으로도 세지 않는다). DB 를 모른다. 테스트 `tests/test_di_llm.py`(정해 둔 답을 주는 가짜 `tests/di_fake_llm.py` 로 — DB · LLM 없이 답을 어떻게 받아 쓰는가를 지킨다) |
| `app/di_mapping.py` · `app/di_sync.py` | ~690 · ~115 | ⑦ 문서 변경 영향도 분석의 **테이블 → RDF 그래프**(2026-12-23 — 설계 `docs/design/10` 6.3, 작업 계획 5번. 화면에서는 ③ Graph › RDF › 정의(문서 온톨로지)의 「동기화」). `di_mapping` = 테이블의 행을 층별 트리플로(순수 함수): `Snapshot`(문서 세트 하나를 읽은 것 — `di_store.read_snapshot`, 또는 추출한 것에서 바로 `from_extraction`) → `to_facts`(`Mapped` — 사실 `di_facts.Facts`, 고른 버전, 메모, 넣지 않은 것의 수). **문서마다 기준 버전 하나의 사실은 구조 · 관계 층에, 그 뒤 개정에서 달라진 것은 변경 층에** 들어간다(기준은 준 것 → 지금 그래프의 기준 → 가장 최근 개정의 바로 앞, `choose_versions`). 규칙 · 사람이 넣은 것은 REL, LLM 이 읽은 것은 LLM 층, 양쪽에 있으면 REL 만. 넣지 않는 것: 자기 윗단위 · 아랫단위를 가리킨 인용, 부칙의 숫자, 사람이 뺀 인용, 확정하지 않은 역할 · 범위, 새 의무의 일부만 정해 둔 조문(`partial` — 공백의 답에 곁들일 것). `compare` · `report` 가 원고의 정답과 비교하고, `differences` 는 저장한 것과 테이블에서 다시 읽은 것이 다른 곳을 말한다(그래프에서의 자리 `Version.role` 은 보지 않는다). `di_sync` = 문서 세트 하나를 그래프에 반영하기: `sync_space`(상태를 「만드는 중」 으로 잠그고 → 테이블 읽기 → 매핑 → `di_graph.sync` → 한 단계 관계를 `DI_EDGE` 에 저장. 만드는 사이에 테이블이 바뀌었으면 READY 가 아니라 STALE, 실패하면 FAILED 와 까닭, 달라진 것이 없으면 만든 때를 그대로 둔다 — 저장한 분석과 개정안이 이 그래프의 것인지를 그 때로 가린다) · `drop_graph`(문서는 남긴다) · `graph_state`. 테스트 `tests/test_di_mapping.py`(DB 없이 — 표본의 정답과 비교하고, 규칙만으로 비는 것을 표 `WAITING` 으로 고정하고, 거기에 정답대로 읽은 LLM 의 결과를 얹으면 정답과 같아지는지 본다) · `tests/test_di_sync.py`(`DI_GRAPH_TEST=1`). **LLM 으로 추출하기 전의 그래프는 답이 비는 데서 그치지 않고 틀린다**(공백 · 수치 판정 — 설계 6.3 의 표) |
| `app/di_analyze.py` · `app/di_impact.py` · `app/di_book.py` · `app/di_report.py` | ~120 · ~850 · ~290 · ~370 | ⑦ 문서 변경 영향도 분석의 **영향 분석 엔진 = 내규 정비 목록**(2026-12-23 — 설계 `docs/design/10` 5.7(규칙과 잰 값), 작업 계획 8번). `di_analyze` = 분석 한 번: `gather(문서 세트)` 가 질의 24개(`di_impact.NEEDS`)를 풀 밖 접속 넷으로 나눠 묻고 한 단계 관계(`DI_EDGE`)와 조항의 글을 테이블에서 읽는다(가상 회사 세트에서 1~4초, 그래프를 막 만들었으면 10초 안팎) → `run(세트, 볼 개정)`. 그래프가 없음 · 만드는 중 · 실패면 `AnalyzeError`, 낡음 · 규칙만 추출한 그래프 · 어휘의 버전이 다름은 결과의 `cautions` 에 적는다(LLM 층이 없는 그래프의 미반영 의무와 수치 판정은 결론이 아니다). `di_impact.analyze(답, 조항, 볼 개정) → Result` = **순수 함수(DB · LLM 을 쓰지 않는다)**: 닿는 범위는 `di_paths.classify`(DB 의 경로 질의와 같은 답 — 경로 질의는 쓰지 않는다, 7~11초), 여기서는 닿은 조항마다 **조치 구분 여섯**(개정 필요 · 신설 필요 · 개정 검토 · 연동 확인 · 참고 · 유지)을 까닭(`Finding`)마다 정하고 조의 조치는 가장 무거운 것으로 한다. 규칙은 관계의 종류와 변경의 성격에서(신설 · 개정 · 삭제 · 새 조항이 제한 · 보충 · 가리킨 조항), 수치 판정(기준 미달 · 현행화 필요 · 기준 충족 · 강화 기준 · 단위 상이), 조항 번호 변경, 용어, 새 의무의 공백과 반영 위치 후보(점수 — 일부만 정해 둔 조항 · 제한과 보충 · 같은 조 · 드문 주제, 위 셋), 연동(고칠 조항에서 거슬러 올라간다), 적용 범위로 빼기와 당사 해당 없음(`di_scope`), 내규 간 불일치, 승인권자별 정비 순서와 함께 볼 조, 변경마다 닿은 조항 전부(`reach` — 세 방식 비교가 쓴다). `di_book` = 조항의 번호 · 제목 · 글(기준 버전과 개정된 버전), 관계의 근거 문장, 요건 · 용어 · 변경의 앞뒤 글, 부서 · 역할 · 주제의 이름(`read_book` — 이름은 그래프의 짧은 이름 `d:<문서>_<조항 ID>` 그대로. `adopts` = 용어의 짝 가운데 같은 것을 가리키는 것, 나머지 `term_rels` 는 정의에 쓴 용어다). `di_report` = 화면용 JSON(`view` · `advice_view`, 길의 칸마다의 근거 넷 — 본문 명시 · 내용 판단 · 추론 · 조항 계층, 신·구조문대비표 `comparison`)과 보고서 초안(`markdown` — 정비 목록에 있는 조의 개정안만). 검증에 걸린 채 남은 것(`issues`)은 종류 · 조항 · 문구만 낸다 — 검사가 적은 글은 LLM 에 돌려보내는 지시문이다. 테스트 `tests/test_di_impact.py`(DB 없이 — 표본의 사실에서 질의의 답을 내는 파이썬 추론기 `tests/di_infer.py` 로. 그 답이 DB 와 같은지는 `tests/test_di_graph.py` 가, 실제 그래프로 끝까지 도는지는 `tests/test_di_sync.py` 가 본다) |
| `app/di_advice.py` · `app/di_impact_score.py` | ~1,500 · ~110 | ⑦ 문서 변경 영향도 분석의 **개정 검토 의견 — 개정안 · 사유 · 확인할 사항**(2026-12-23 — 설계 `docs/design/10` 5.8). `write(분석 결과, 답, 조항, 문서들, ask, nodes=, prior=, on_step=) → Advices`. **어디를 왜 고치는지는 엔진이 이미 정했고 여기서는 글만 만든다.** 규칙이 쓰는 것 = 사유 전부, 옮겨진 조항 번호, 기준 수치(옮겨 적은 값 · 상위 내규의 개정안을 따르는 값 · **외부의 기한 + 회사의 검토 기한** — 협회 3영업일 + 검토 2영업일 = 5영업일이던 신청 기한은 협회가 7영업일이 되면 9영업일이다), 바뀐 용어 이름. LLM 이 쓰는 것 = 새 의무 · 예외 · 용어의 정의 · 이행 시기의 글(한 번에 세 벌 → 검사 → 가장 덜 걸린 것 가운데 전형적인 것, 걸렸으면 무엇이 걸렸는지 적어 세 번까지). 근거가 바뀌었을 뿐인 조는 **그대로 두면 어긋나는지부터 다섯 번 묻는다**(`CLASH`). 검사 = 고친 글을 문서의 사본에 넣고 앱의 추출 규칙으로 다시 뽑아(`Desk.trial`) 없는 조항 · 적어 준 적 없는 숫자 · 빠진 현행의 말과 인용 · 약해진 의무 표현 · 모자란 값 · 단서의 자리 · 회사 용어 · 줄어든 조건을 보고, 고치면서 깨진 문장(`PROOF` — 현행과 나란히)과 새 의무의 요소(`DUTY_PARTS`)는 LLM 에게 묻는다. **끝까지 남은 것은 숨기지 않고 함께 싣는다**(`issues`). 상위 내규의 개정안을 기다렸다가 쓰고, 다 쓰면 개정안대로 고쳤을 때 새로 어긋나는 내규를 찾아 그것까지 고친다(`_ripple`). 한 조에서 오류가 나도 나머지는 마저 쓴다. **한 조만 쓸 때는 먼저 써야 하는 상위 조(`before`)의 의견을 `prior` 로 주거나 함께 쓴다** — 없으면 외부의 값을 그대로 적는다(9영업일이 아니라 7영업일). 다시 쓸 조는 `without` 으로 빼고 준다(그 조에서 온 연동 개정까지). DB 를 모르고 LLM 은 `ask` 로만 부른다(`llm_client.ChatPool`). 화면에서 만든 것은 `DI_RUN` 에(`di_runs`), 스크립트는 파일로 남긴다. `di_impact_score` = 분석을 돌리기 전에 적어 둔 정비 목록과 개정안의 기준(TOML)에 비교. 테스트 `tests/test_di_advice.py`(정해 둔 답을 주는 가짜 LLM 으로, 표본 세트와 지어낸 출장 여비 세트 `tests/di_trip.py`) |
| `app/di_vector.py` · `app/di_compare.py` · `app/di_nlsql.py` · `app/di_compare_score.py` | ~190 · ~610 · ~280 · ~110 | ⑦ 문서 변경 영향도 분석의 **세 방식 비교**(2026-12-23 — 설계 `docs/design/10` 10절(방식과 잰 값은 10.6), 작업 계획 9번). `di_vector` = ② Vector Search 와의 연결: **조항 단위 청킹**(`clause_chunks` · `read_clauses` — 항(매뉴얼은 5.3 꼴의 번호, 항이 없는 조는 호)마다 조각 하나, 첫 줄에 문서 이름과 조의 번호 · 제목, 800자까지. ② 「적재」 의 청킹 「조항 단위」 도 이 함수) · 문서 세트의 내규와 ② 의 문서 연결(`DI_DOC.vec_doc_id` — `link` · `linked`, ② 의 테이블에는 아무 표시도 하지 않는다) · 그 문서들에서만 찾기(`search` — 정확 검색, 조각을 내규의 조로 바꾸는 것은 `Locator`: 첫 줄로, 다른 방법으로 자른 조각은 든 글로) · 순위 융합 `fuse`. `di_compare` = **개정된 외부 조항 하나(`Card`)를 세 방식에 묻는다** — 자연어와 벡터 방식의 LLM 에게 주는 글은 `Card.brief`(바뀐 글 + 조항의 앞머리 + 개정 요지 `gist`, 2026-12-24 — 재료를 바꿔 가며 잰 값은 설계 10.6 ⑦): `nlp`(자연어 처리만 — **Select AI 가 만든 SQL**(showsql, `DI_DOC` · `DI_CLAUSE` 를 LIKE 로)로 조항을 찾고 LLM 이 그 글을 읽고 고른다, 개정 대상을 인용하는 조항은 SQL 을 한 번 더 만들어 찾는다 — 2026-12-24. 도구는 `di_nlsql.NlSql`: 문장 검사(`check` — 정규식이 아니라 토큰으로 나눠 FROM 절을 끝까지 따라간다: SELECT 한 문장 · 그 두 테이블만(괄호 조인 · WITH 의 이름이 통하는 자리까지) · 함수는 허용한 것만) → 읽기 전용 트랜잭션으로 실행 · 600행과 60초까지 · 실패하면 한 번 더 만든다) · `vector`(벡터 검색 포함 — 개정 사항마다 검색 질의를 내규의 말투로 하나씩 쓰게 해(한 문장으로는 나머지 개정에 걸리는 조항이 상위에서 빠진다) 바뀐 글과 함께 찾고, 위 20개 조의 글을 LLM 이 읽고 고른 다음, 고칠 조항마다 그 조의 글로 한 번 더 찾아 함께 확인할 조항을 고른다 — `_next`) · `ontology`(온톨로지 함께 — `di_impact` 의 결과에서 그 조항의 것. LLM 을 부르지 않는다. 고칠 내용의 글은 개정 검토 의견에서 가져온다(`change` 한 줄 · `draft` 개정안). 벡터 방식이 고른 것 가운데 그래프에 관계가 없는 조항은 `near` 「검토 후보」 로 따로). 답은 같은 모양 `Answer`(고칠 조항 · 함께 확인할 조항, 까닭, 고칠 내용, 조회된 조항 전부 `found`, 단계 `steps`(처리 방식 · 실행 쿼리 · 리턴 결과 · 시간 — 도는 동안 `tell` 로 알린다), LLM 호출 수) — **LLM 이 답하지 못한 것은 빈 답이 아니라 `error`**. 벡터 방식의 구성(청킹 · 검색 질의 · 후보 수 · 질문 방식)은 재 본 것 가운데 가장 나은 것이다(지는 쪽을 약하게 만들지 않는다). LLM 의 답을 읽는 것은 `Names` 하나가 한다: 질문에서 조마다 붙인 번호(A917 — 세트의 어느 글에도 「제n조」 로 나오지 않는 901 이상의 수)로도, 번호 대신 적은 조항의 이름으로도 읽고(하나로 정해질 때만), 까닭과 고칠 내용에 섞인 번호는 조항의 이름으로 바꾼다. 하나도 읽지 못한 답이면 한 번 더 묻는다 — 말없이 버리지 않는다. 사유 자리에 조항 이름만 적은 답은 사유를 비운다(`is_name`). `di_compare_score` = 글을 읽고 정해 둔 정답표(TOML — 고칠 조항마다 「고칠 내용까지 맞았나」 의 정규식, 외부 조항과 이어지는 방식 셋)로 센다. 테스트 `tests/test_di_compare.py`(DB · LLM 없이) |
| `app/di_live.py` · `app/di_ask.py` · `app/di_evidence.py` · `app/di_docs.py` · `app/di_runs.py` · `app/di_scenario.py` | ~390 · ~320 · ~175 · ~280 · ~90 · ~70 | ⑦ 문서 변경 영향도 분석의 **화면이 부르는 서비스**(2026-12-24 — 설계 `docs/design/10` 11절, 작업 계획 10번). `di_live` = 문서 세트의 첫 화면 · 질의 분석 · 비교 실행 · 영향 분석 · 개정안 · 보고서 — 질의와 LLM 호출은 실행할 때마다 새로 하고, 조항의 이름과 글만 프로세스 안에 둔다(그래프의 상태 · 만든 때 · 어휘 버전, 또는 테이블(`ORA_ROWSCN`)이 바뀌면 다시 읽는다). 개정안 · 보고서 · 온톨로지 방식은 **마지막 영향 분석이 본 개정**(`_scope`)으로 만들고 그래프나 개정이 달라졌으면 낡은 것으로 표시한다. 개정안은 세트마다 하나씩 만들고, **저장된 것은 조마다 이어 쓴다**(`_drafts` · `di_advice.usable` — 같은 그래프 · 같은 까닭 · 상위 조의 개정안이 함께 있는 것만, 고른 개정이 달라도 된다. 2026-12-24). LLM 이 만든 SQL 과 화면에서 적은 SPARQL 은 제한 시간(60초)이 있는 풀 밖 접속(`limited`)으로 돌린다. 질문이 내규의 이름을 들었으면(`docs`) 세 방식의 답과 정답 대조를 똑같이 그 내규로 좁힌다(`_focus` · `_group`). `di_ask` = 질의 분석 — 질문이 어느 개정 조항의 무엇을 묻고 어느 내규의 이름을 들었나(LLM 에게 셋을 따로 묻고 규칙으로 합친다: 개정 조항은 앞머리 `Card.full` 과 **요지**(`gists` — 업무 · 개정 전후 · 실무 장면, LLM 이 그래프마다 한 번 만들어 프로세스 안에 둔다)를 함께 주고 세 번 물어 과반을 쓴다, 번호로 적은 조항 · 외부 규정과 내규의 이름은 규칙이 찾는다, 종류는 그 종류에 있어야 하는 말이 질문에 있을 때만 받는다 — 답을 읽지 못하면 오류이지 「관련 개정 없음」 이 아니다. 잰 값은 설계 11.2)와 온톨로지 방식의 답 글(**LLM 이 쓰지 않는다** — 분석 결과를 옮겨 적는다. 신설 의무는 조항이 아니라 의무 단위로 센다). `di_evidence` = 온톨로지 방식의 과정: 그 답의 판정에 쓰인 SPARQL 과 리턴 결과(표에 일부만 보이면 `filter` 에 무엇만인지). `di_docs` = 문서 목록 · 조항 상세 · 온톨로지 모델(클래스 · 프로퍼티 · 건수) · RDF 그래프 상태 · 트리플 · SPARQL(내부 이름 옆에 보일 조항 이름 `names`) · **추론 전후 비교**(`infer_examples` · `infer` — 같은 SPARQL 을 층 그래프에만, 추론까지 든 묶음에 한 번씩. 첫 질의의 조항은 지금 그래프의 변경 가운데 직접 의존하는 조항이 가장 많은 것이다). `di_runs` = 실행 결과 저장(`DI_RUN` — 종류와 방식마다 30건, 고정한 것은 남긴다). `di_scenario` = 예시 질문과 정답표(`DI_SCENARIO` · `DI_ANSWER`). 테스트 `tests/test_di_live.py`(DB · LLM 없이) · `tests/test_api_smoke.py` 의 `TestDocImpact`(읽는 API 만) |
| `app/agent.py` · `app/routers/agent.py` | ~300 · ~110 | ⑦ 라이브 데모 › AI Agent = Select AI Agent — 정의(USER_AI_AGENT_* 뷰) · 샘플 팀(네이티브 프로필 자동) · `RUN_TEAM`(conversation_id 필수, 히스토리 뷰로 단계·툴 호출, AI_QUERY_LOG source=RUN_TEAM + exec_id) · History (Phase 4, 2026-09-30) |
| `app/routers/vector.py` | ~940 | ② Vector 26개 엔드포인트(2026-12-25 — 임베딩·ONNX 모델 이름 검사(400) · `success:true` 에 `error` 를 싣지 않고 400·409·500 · 업로드 SSE 는 `app/sse.py`) — 업로드(SSE, 청킹을 앱 · DB · 조항 단위 중 고른다)·검색(순서: 질문 다듬기 → 검색(다듬은 질문이 있으면 원래 질문과 한 번씩 찾아 순위 융합) → 재정렬 → 답변, 단계별 시간 `timing`, 답이 적은 근거 번호 `cited`)·**시연 카드 4**·문서·테이블·임베딩 설정·ONNX (5-6 에서 분리) |
| `app/vector_cards.py` | ~160 | 문서에 **연결된 것**(2026-12-25 — `DI_DOC.vec_doc_id` 의 내규 · 파일 이름 패턴이 맞는 카드, 읽기만) · **검색 · RAG 의 시연 카드**(`VEC_DEMO_CARD`, 2026-12-10) — 카드 = 질문 + 「보여 줄 것」 + 볼 곳 + 설정(방식 · 질문 다듬기 · 재정렬 · 이 문서만). 문서 이름 LIKE 패턴이 올라와 있는 문서와 맞을 때만 `available`(여럿이면 가장 나중에 올린 것). 검사는 한 번에 전부, 비교 방식에는 재정렬을 끈다. 옛 예시 질문(코드에 박힌 문장)을 대신한다 — 고객 문서의 질문을 저장소에 적지 않는다 |
| `app/vector_search.py` | ~2,320 | 벡터 검색 전체: PDF 업로드(SSE — 끊기거나 실패하면 문서 `status='error'`), 청킹(`chunk_text_python` · `db_chunk_text` · 조항 단위 = `di_vector.read_clauses`), 임베딩(ONNX/외부API), 검색 4종(모두 `doc_id` 로 문서 하나만), **질의 재작성(화면 이름, 옛 「질문 다듬기」) · 재정렬**(2026-12-09 — `rewrite_query` · `merge_ranked` · `rerank_chunks`, LLM 이 실패하면 원래 질문 · 검색 순서로 넘어가고 까닭을 돌려준다), RAG(조각마다 `[번호] 문서 이름 p.쪽` — 답이 문장 끝에 그 번호를 적는다, `cited_numbers` 가 `[1]` · `【1】` 둘 다 읽는다. 2026-12-10 근거 따라가기), ONNX 모델 관리, 풀 워밍 |
| `app/duality.py` | ~770 | JSON Relational Duality — 뷰 정의 셋(`ORDERS_DV` = 주문 → 고객 · 명세 → 상품 중첩, 2026-12-25. `CUSTOMERS`·`PRODUCTS` 는 SH 원본이라 UPDATE 만 열고 추가·삭제는 `ORDERS_DV` 만) · 데모 테이블 `DEMO_DV_ORDERS`·`DEMO_DV_ORDER_ITEMS` 생성 · SALES 시드 · 초기화 · 뷰 구조(`USER_JSON_DUALITY_VIEW_TABS`·`_LINKS`·`_TAB_COLS` · `DBMS_JSON_SCHEMA.DESCRIBE`) · 관계형↔JSON 비교(**양쪽 PK 정렬 — 같은 행이 마주 봐야 비교다**) · 문서 쓰기 전후의 테이블 행을 같은 트랜잭션에서 읽어 `changes` · ETag 시뮬레이션(SSE, **4단계 = DB 의 ORA-42699 거부, 원복은 `_metadata` 없이**) · V$SQL |
| `app/envgraph.py` | ~810 | ③ OCI 환경 그래프 — 출처(sample=앱 스키마 / real=`ENV_SCHEMA`) · 서버 가림(OCID·IP·이메일) · 현황/목록 · 펼치기/영향 범위/전체(SQL/PGQ, 실행 문장을 응답에 싣는다) · JOIN vs MATCH 비교 3종(`COMPARE_QUERIES`) · 샘플 그래프 생성/삭제 · 변경 이력(`changes`, 바뀐 항목 이름·값까지 가림). 2026-12-25: overview·resources·changes 에 화면의 숫자를 만든 SQL(`queries[]`, 값은 bind) · 목록 상한(리소스·전체 3,000 · 변경 2,000)과 `truncated` · 비교에 양쪽 실행계획(`sql_plan`·`pgq_plan`), 없는 질문 번호는 400 · 그래프 확인 실패의 사유는 `reason`. 글 가림의 OCID 정규식은 종류 · 리전 자리의 `-` 와 대문자까지 잡는다(2026-12-25 — `ocid1.dns-zone…` 이 「질문」 결과에 원문으로 나가고 있었다) |
| `app/envask.py` | ~540 | ③ 질문(2026-11-30) — 질문용 Select AI 프로필 `ENV_<출처>_PGQ`(object_list = ENV_GRAPH → **SQL/PGQ**)·`ENV_<출처>_SQL`(표 6개) 만들기(모델·크리덴셜은 `OCI_SH_GPTOSS` 복사), 안내문(`GRAPH_HINT`·`TABLE_HINT`)을 붙여 showsql → `check_sql` 거름 → 앱이 실행(200건)·가림. `check_sql` 은 **토큰 검사**(2026-12-25 — 허용 목록은 클래스 속성이고 `check_statement` 를 `app/pgxask.py` 가 같이 쓴다. `app/di_nlsql` 의 문장 읽기를 상속해 `GRAPH_TABLE` 을 더하고, FROM 절의 객체를 ENV_* 테이블 · `ENV_GRAPH` 로, 함수를 허용 목록으로 좁힌다. 스키마를 적은 이름은 그 출처의 것만)이고, 실행은 읽기 전용 트랜잭션 · 풀 밖 접속 · 60초. ENV_* 는 NL2SQL 셀렉트에서 뺀다(그쪽은 가리지 않는다). **JOIN · MATCH 비교의 직접 입력**(`compare_custom`, 2026-12-25)도 여기 — `check_sql` 통과분만, 읽기 전용 · 풀 밖 접속(`CURRENT_SCHEMA` 를 출처의 스키마로) · 60초 · 200건, 가림 상태면 값을 자르거나 바꾸는 함수와 두 세로줄(문자열 잇기)을 거부(`check_custom`). 이력에는 남기지 않는다 |
| `app/productivity.py` · `app/sse.py` | ~420 · ~70 | ⑤ 개발생산성 시뮬레이션 — **세션 여러 개(풀 밖 단독 접속)를 실제로 돌리고 단계마다 `emit` 으로 알린다**(2026-12-25 다시 씀). 단계 = {no, session, description, sql, binds, success, state(ok · fail · wait), elapsed_ms, result{columns, rows}, error}. **Lock-Free** `run_lock_free(emit, balance, a, b, c)`: RESERVABLE 컬럼의 예약 저널(`SYS_RESERVJRNL_<object_id>` — 자기 트랜잭션의 줄만 보인다) · 커밋 전에는 다른 세션이 원래 잔액을 본다 · 예약 합산이 CHECK 를 넘으면 ORA-02290 · 같은 일을 일반 컬럼으로 되풀이해 세션 B 의 대기(V$SESSION 의 `enq: TX - row lock contention`)와 소요 시간을 비교한다. **Priority Transactions** `run_priority_tx(emit, hold_s)`: V$PARAMETER 의 `priority_txns_high_wait_target` 을 읽어, 설정돼 있으면(20초까지) 자동 롤백을 기다린다 — 이 ADB 는 2026-12-25 부터 **10초**(사용자 승인으로 `ALTER SYSTEM`, 공용 DB 의 시스템 파라미터다. 되돌리기 = 같은 문장에 2147483647). 실측: HIGH 가 9,853ms 대기 뒤 진행 · LOW 의 COMMIT 은 `ORA-63302` · 대기 이벤트 `enq: TX - row lock (HIGH priority)` · 통계 `txns rollback priority_txns_high_wait_target` 0 → 1. 롤백되는 것은 우선순위를 낮춘 세션뿐이다(시뮬레이션은 LOW). 미설정(기본값 2147483647)이거나 20초보다 길면 코드의 다른 갈래 — 「대기 지속」 을 그대로 보인 뒤 A 를 수동 롤백한다. 2026-12-25 전에는 6단계 중 5단계가 실행 없이 적어 둔 문구였다. 데모 테이블(`DEMO_LOCKFREE_ACCOUNT` · `DEMO_LOCKFREE_PLAIN` · `DEMO_PRIORITY_ORDERS`)은 실행마다 만들고 지우며 한 번에 하나만 돈다(`busy()`). `app/sse.py` = SSE 응답 도우미 `stream(run)` — emit → step, 돌려준 값 → done, 예외 → error(로그는 redact), `cancel_on_disconnect=False` 면 화면이 끊겨도 끝까지 돈다(임시 객체를 정리해야 하는 작업) |
| `app/awr_analyzer_v2.py` | ~640 | AWR HTML 파싱(23개 섹션), 8개 섹션 분석 보고서, categoryScores/actionItems, 후속 질문 |
| `app/perf_bundle.py` | ~690 | **AWR 수집 결과(csv.zip) 읽기 → 화면 정의**(2026-12-03). 묶음의 CSV 는 두 모양(표 = 첫 줄이 열 이름 / 차트 = 첫 줄이 `,` 로 시작, 첫 열이 x) · `_inst_NN`(00 = 전체). 화면 하나 = **패널 목록**(`stats`·`kv`·`table`·`line`·`bar`) + 고르기(`pickers` — 인스턴스·묶음·지표)이고 프론트는 그리기만 한다(같은 목록이 뒤에 HTML 리포트가 된다). 파일마다의 라벨·단위·머리줄 바로잡기(`_HEADER_FIX`)가 여기 있다. zip 한도(100MB · 3,000파일 · 풀어서 300MB)와 경로 검사. DB·LLM 을 안 쓴다 |
| `app/perf_sample.py` | ~340 | **합성 표본 묶음**(지어낸 2노드 RAC `DEMODB`, 25시간, 재현 가능 seed) — 자료 올리기가 꺼진 서버·테스트·캡처용. 수집 스크립트 산출물의 모양(틀린 머리줄 · `.04` 숫자 · 머리줄만 있는 파일)까지 흉내 낸다. 저장소에 있는 성능 데이터는 이것과 `perf_awr_sample.py` · `perf_sar_sample.py` · `perf_exachk_sample.py` 뿐이고 **전부 지어낸 것**이다 |
| `app/perf_kms.py` | ~960 | **참고-KMS = 지식 라이브러리 읽기 · 쓰기**(2026-12-04 다시 만듦): 저장소 밖 `KMS_DIR/library/` — `library.json`(주제 트리 2단) + `entries/<주제>/<코드>.md`(머리말 code · title · kind · topic · summary · tags · basis · needs · related + Markdown 본문) + `terms/*.json`(용어). 종류 6가지 `KINDS`(개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전). 파일이 바뀌었을 때만 다시 읽는다(수정 시각 · 크기). 찾기는 본문까지(낱말 AND, 제목 · 꼬리표가 위로), 항목 한 건에 같이 볼 항목(거꾸로 가리키는 것 포함)과 글에 나오는 용어를 **나오는 순서로 24개까지** 붙인다(영문 용어는 낱말 경계, 대문자 약어는 대문자 그대로만 — `RDS` ≠ "for Rds"). 어긋남(없는 주제 · 모르는 종류 · 겹친 코드 · 끊긴 연결)은 버리지 않고 `problems` 로. 폴더가 없으면 연결되지 않음 + 일반 지식 표본 4건. 검사 `python -m app.perf_kms <KMS_DIR>`. **글은 저장소에 없다** — 쓰는 규칙은 그 폴더의 `_형식.md`. **쓰기**(같은 날): 항목 만들기(코드 = 주제 대문자-NN, 지운 번호는 다시 쓰지 않는다) · 고치기(`rev` = 글의 해시 — 연 뒤에 바뀌었으면 409, `force` 로 덮는다) · 지우기(가리키던 `related` · 용어의 `see` 도 걷는다) · 용어 더하기 · 고치기 · 지우기. 머리말 순서와 모르는 머리말 줄은 그대로 두고, 초안은 `status: 초안`(요약 · 기준 버전 · 본문이 비어도 된다). 고치기 · 지우기 전의 글은 `library/_지난판/<코드>/<시각>-<까닭>.md`(용어는 `_지난판/_용어/<파일>/`), 쓰기는 임시 파일 → `os.replace`. 용어 파일은 **줄 단위로** 고친다(빈 줄 묶음 · 줄 모양을 지킨다). `sql_blocks` 가 본문의 sql 블록에서 검사할 것(SELECT · WITH)을 고른다. DB·LLM·네트워크를 안 쓴다 |
| `app/perf_criteria.py` | ~550 | **참고-KMS › 판정 기준**(2026-12-06, 구축 5단계). 2.진단결과의 규칙이 쓰는 기준 = 코드의 기본(`perf_rules.CRITERIA`)에 콘텐츠 폴더의 `KMS_DIR/library/판정기준.json` 을 덮어쓴 **기준 한 벌**(`Criteria`). 파일 = {rules: {규칙: {lines[], basis, memo, see[], advice, report_advice, updated}}, refs: [적용하지 않은 기준]} — lines 가 있으면 그 규칙의 선을 통째로 바꾼다. 검사는 한 번에 전부(단계 · 보는 값 · ≥/> · 숫자 · 출처 · 어디서 온 기준 · 검증 상태, 같은 자리에 선 하나, 주의 ≤ 문제, **값을 바꾸면 출처도**, EXAchk 는 바꾸지 못한다, `see` 는 라이브러리에 있는 항목만). 파일에서 읽을 때 틀린 규칙은 버리지 않고 `problems` 로 남기고 그 규칙만 코드의 기본으로. 파일 · 라이브러리가 바뀌었을 때만 다시 만든다(수정 시각 · 크기). 쓰기는 라이브러리 항목과 같다 — 판(`rev`) 대조 409 · 고치기 전 파일은 `_지난판/_판정기준/<시각>-<까닭>.json` · 임시 파일 → `os.replace`. 화면 정의 `criteria_view`(규칙마다 코드 · 덮어쓴 것 · 지금 쓰는 것, 어디서 온 기준 · 검증 상태별 수). 검사 `python -m app.perf_criteria <KMS_DIR>`. **받은 자료의 값은 저장소에 없다** — 형식은 그 폴더의 `_형식.md` 7절. DB·LLM·네트워크를 안 쓴다 |
| `app/perf_intake.py` | ~300 | **넣은 자료가 무엇인지 알아보고 한 화면으로 모은다**(2026-12-04, 합치기 12-05) — zip 하나에 `csv/db/…` = AWR 수집 결과 → `perf_bundle`(그것만 따로) · `.html` = AWR 리포트 → `perf_awrset` · **내용이** sar.sh 로그(스탬프 줄 · 칸 제목 — 확장자는 무엇이든) → `perf_sar` · EXAchk 결과(zip 안 `…/upload/` 의 JSON, 또는 풀어 둔 JSON) → `perf_exachk`. zip 안의 zip 은 두 겹까지, 큰 zip 은 파일 객체로 필요한 항목만 꺼낸다. 둘 이상이면 `combine` — 개요 = 자료마다의 숫자 줄(제목 · `role: summary`) → 자료마다 먼저 볼 패널 → 나머지 → 「읽으면서 걸러 낸 것」, 그 뒤에 자료마다의 화면(`part`). AWR 만이면 예전 화면 그대로, EXAchk 만이면 그 화면이 곧 개요. `meta.parts` 에 자료마다의 종류 · 이름 · 기간(`begin`/`end`, EXAchk 는 `at`)을 싣는다(`_part_info` — 3.보고서의 점검 기간). 읽지 않는 것(외부 분석 프로그램의 CSV · 문서 · 브라우저가 거른 것)은 버리지 않고 적는다. csv.zip 은 다른 파일과 섞지 않는다. 파일 이름은 폴더 경로째 받는다(zip 안의 경로도) — AWR 리포트가 있으면 두 구간 비교 재료(`compare_input`)를 싣는다. 2.진단결과(`findings`)는 넣은 자료 전부로 한 번 만든다(`perf_rules`) |
| `app/perf_awrset.py` | ~890 | **AWR HTML 리포트 여러 장 읽기 → 화면 정의**(2026-12-04, csv.zip 과 같은 모양). 표는 섹션 제목이 아니라 `<table summary>` 문구로 찾는다(`_WANTED` 17종) · 리포트 한 장 = (DB, 인스턴스, **시작 스냅샷 번호**) 한 자리(자리 이름은 그 스냅샷을 가장 먼저 찍은 인스턴스의 시각 — 노드끼리 몇 초 차이로 분이 갈려도 쪼개지지 않는다) · **빠진 자리는 0 이 아니라 값 없음** · 평균 활성 세션 = Load Profile 의 DB Time(s) · `113.78us` 같은 단위 붙은 값은 `_ms` 만 읽는다. 화면 6개(개요 · 부하 · 대기 · Top SQL · **SQL 추적**(SQL 하나를 구간 전체에서 — 실행 0회인 구간은 "그 안에 끝나지 않은 실행" 이라 건당은 합계 ÷ 실행으로 본다) · OS·메모리 — 「부하」 에 리두 로그 전환(Thread Activity Stats, 시간당 — 2026-12-05)) + Exadata 면 「Exadata」(`perf_awrexa`), 시간 자리가 둘 이상이면 개요 뒤에 「두 구간 비교」(`perf_awrcmp`). 대기 클래스 표는 둘을 읽는다 — 전체(`wclass`, Wait Classes by Total Wait Time — **백그라운드 대기까지 든다**)와 포그라운드(`fgwclass`, Foreground Wait Class — 19c · 11g 모두) — 「대기」 화면 · 두 구간 비교는 **포그라운드 표로 쌓는다**(`wait_classes` 하나가 고른다 — 없는 리포트만 전체 표, 장수를 적는다), 전체 표는 「대기」 합계 표의 「백그라운드 포함」 열로만 보인다(2026-12-05). 리포트마다 넣은 경로의 폴더를 적어 둔다(`folder`). 한도 3,000장. 검증: 19c 2노드 RAC · Exadata 한 벌(`AWR_VERIFIED_NOTE`) — 11.2.0.3 은 Top 이벤트 · 파라미터 표의 summary 문구가 달라 그 둘이 비고(wait class 는 포그라운드 표만 있어 그것으로 — 「대기」 차트 · 두 구간 비교의 시간 구성이 채워진다) IO Profile 은 그 판에 없다. DB·LLM 을 안 쓴다 |
| `app/perf_awrexa.py` | ~820 | **AWR 리포트의 Exadata 숫자 → 「Exadata」 화면**(2026-12-05). 두 곳에서 읽는다 — DB 쪽 Instance Activity Stats 의 `cell …` 통계(인스턴스마다, 11g 에도 있다)와 리포트 끝의 Exadata 구역(**셀 전체의 숫자라 인스턴스마다의 리포트에 똑같이 찍힌다 — 시간 자리마다 한 장만, 더하지 않는다**). 표는 여는 태그로 줄 · 칸을 자르고(`<td/>` 가 다음 칸을 삼키지 않게) colspan · rowspan 을 펼쳐 `묶음 / 이름` 경로로 찾는다(`_grid`). Smart I/O 표는 머리줄이 값 줄보다 짧아 묶음 안의 자리로 읽고 `%` 를 MB 로 다시 계산해 대조한다(안 맞으면 읽지 않고 적는다). Exadata 인지는 셀만 세는 통계(대상 · 돌려받은 바이트 · Flash Cache 적중) 또는 셀 구역으로 — 인터커넥트 바이트만으로는 열지 않는다(`exa_db_signal`). 스마트 스캔이 돌지 않은 리포트(대상만 세고 돌려받은 것 0 · cell smart 대기 없음)는 비율에서 뺀다(넣으면 '줄인 전송 100%') — 그 판정(`no_smart_scan`) · 통계 읽기(`exa_stat`)는 2.진단결과의 규칙과 같이 쓴다. 보기 6개(스마트 스캔 · 읽기(Flash · PMEM) · 셀 I/O · 대기·SQL · 구성 · 이상치). 검증 `EXA_VERIFIED_NOTE`. DB·LLM 을 안 쓴다 |
| `app/perf_awrcmp.py` | ~540 | **두 구간 비교 — 정상 구간 대 문제 구간**(2026-12-05, 급한 AWR 분석). 재료(`compare_input`) = 리포트마다의 숫자(길이 · DB Time · wait class · 이벤트 · Load Profile · SQL · 파라미터 묶음 번호)와 SQL 앞부분 80자 · 모듈 이름 — 화면 정의에 실려 브라우저로 가고 구간을 바꾸면 되돌아온다(서버는 자료를 남기지 않는다, 손댄 재료는 400). 값은 모두 **초당** — 인스턴스마다 받은 리포트의 시간으로 나누고 인스턴스끼리 더한다(목록에 없던 이벤트 · SQL 은 0), Load Profile · 호스트 CPU 는 시간 가중 평균, 시간은 평균 활성 세션. **시간 구성은 포그라운드 wait class 표로** — 전체 표는 백그라운드 대기까지 들어 합이 DB Time 을 넘는다(포그라운드 표가 없는 리포트만 전체 표로, 장수를 적는다). SQL 건당 = Σ경과 ÷ Σ실행(실행 0회 리포트는 표시), CPU 비중은 경과시간 가중. 기본 구간(`default_ranges`): 폴더 둘(이름의 정상 · 문제 낱말, 못 가리면 앞선 쪽이 정상) → 시간이 떨어진 묶음 → 부하가 가장 높았던 구간과 지난주 · 전날 같은 시각(없으면 앞 · 뒤 구간). 화면 = 요약 · 두 구간의 자리 · 시간 구성 · 대기 이벤트 · Top SQL · Load Profile · 인스턴스 · 바뀐 파라미터 · 견주기 전에 볼 것(인스턴스마다 고르기). DB·LLM 을 안 쓴다 |
| `app/perf_rules.py` | ~1,160 | **2.진단결과 — 규칙이 판정한다**(2026-12-05, 구축 3단계). 화면 정의에 `findings` = {rules · narrow · exachk · suggest · note} 를 싣는다(csv.zip 에는 없다). **기준은 데이터**(`CRITERIA` — 규칙마다 잰 것 · 단위 · 선(`Line` — 주의/문제 · 값 · 출처 · 검증 상태) · 기준 버전 · 필요한 자료). 검증됨은 Oracle 문서(CPU 선 · 리두 로그 전환 20분)와 EXAchk 자신의 판정뿐이고 나머지는 일반 지식(미검증) — 받은 자료에서 온 기준은 저장소에 두지 않는다(참고-KMS 의 `판정기준.json` 이 덮어쓴다 — `app/perf_criteria.py`). 선마다 어디서 온 기준(`origin` — Oracle 문서 · 받은 자료 · 그 시스템의 평소 값 · 일반 지식 · 도구의 판정). 규칙은 **지금 요청의 기준 한 벌**(`Criteria` — `use_criteria` 로 정하고 `crit(규칙)` 으로 읽는다)로 판정하고, 선이 코드에 없는 규칙(스마트 스캔 대기)은 참고-KMS 에 선이 있을 때만 낸다. 판정 넷 = 문제 · 주의 · 양호 · **판정하지 못함**(자료가 없으면 까닭과 함께 — 양호로 치지 않는다), 맞지 않는 규칙은 아예 뺀다(인스턴스 하나면 RAC 규칙, Exadata 가 아니면 셀 · Exadata 규칙). 값은 **가장 바쁜 1시간**(sar 의 5분 칸 · 1시간보다 짧은 AWR 리포트를 시계 시간으로 모아 30분 이상 찬 시간만)과 「주의 선을 넘은 시간 n / 전체」. 정기 점검 = 규칙 전부(`run_rules` — 서버 자원 · 메모리 · 스토리지 서버 · DB 부하 · 대기 · SQL · 구성 · Exadata · EXAchk) · 급한 분석 = 두 구간 좁히기(`narrow` — `perf_awrcmp` 의 재료로 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정, **부하가 1.2배 아래면 아래 단계는 「주의」 까지만**) · EXAchk 고르기(`exachk_picks` — CRITICAL · FAIL · WARNING, 처음 고른 것과 중요도는 제안). 항목마다 근거(숫자 · 표) · 권고 · 「1.분석에서 보기」 링크(화면 + 그 화면의 고르기) · 같이 볼 참고-KMS(`kms` — 판정 기준의 `see`, 그리고 제목이 대상 · `NAMES` 의 이름과 같은 항목, 6개까지). `findings.criteria = {rev, kms, changed}`. DB·LLM 을 안 쓴다 |
| `app/perf_report.py` | ~1,260 | **3.보고서 — 보고서 초안**(2026-12-06, 구축 4단계). 화면 정의(+ `findings`)와 사람이 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기 · 보고서 설정)으로 Markdown · HTML 하나(스크립트 없음, 차트는 SVG 글자 그대로 — 빈칸에서 선을 끊고 홀로 있는 값은 점, 계열이 6개를 넘으면 쌓은 것은 「나머지」 하나로 · 선은 큰 5개와 나머지 평균) · 차트 SVG 파일을 만든다(`report_zip` 이 묶는다 — 같은 입력이면 같은 zip). 종류 둘 = 정기 점검 결과서(`hc`) · 급한 분석 보고(`urgent` — 두 구간 좁히기가 없는 자료면 hc 로). 담을 것 = 채택한 것만 · 정하지 않은 문제 · 주의도(「확인 전」), 판정하지 못함은 부록. 패널은 `key` 로 찾는다(읽는 쪽 `p_*` 가 단다 — 없으면 그 차트 · 표만 빠진다). 점검 기간은 자료마다의 기간(`meta.parts[].begin/end` · EXAchk 는 `at`)을 합친 것. **이름 바꾸기**(`Aliaser`) = 읽는 쪽이 모은 `meta.names`(DB · 인스턴스 · 클러스터 · 셀 · DB 서버 · 관리 이름 — 영문 · 숫자에 붙지 않은 자리만, FQDN 은 짧은 이름과 같은 별칭, 그 도메인은 「도메인N」, Oracle 이 붙인 +ASM 같은 이름은 그대로) + 사람이 더한 말(붙어 있어도 바꾼다), 다 만든 뒤 남은 이름을 대소문자 무시 · 붙은 자리까지 다시 센다(`leftover`). SQL 글 · 모듈 이름은 기본으로 뺀다. 권고는 화면 낱말을 걷어 고객에게 맞게(`clean_advice` · `REPORT_ADVICE` — 참고-KMS 에서 바꾼 보고서 권고가 있으면 그것). 부록의 판정 기준은 선마다 `출처 (어디서 온 기준 · 검증 상태)`, 참고-KMS 에서 바꾼 기준은 「＊」(메모는 싣지 않는다). 틀의 출처 · 검증 상태 `TEMPLATE_BASIS`(받은 결과서의 목차 구성만). DB·LLM 을 안 쓴다 |
| `app/perf_awr_sample.py` | ~570 | **합성 AWR 리포트 묶음**(지어낸 `DEMODB` 2노드, 24시간 × 2 − 1 = 47장, 재현 가능 seed) — 실제 리포트의 표 summary · 머리줄 · 숫자 표기(쉼표 · `us`/`ms` · `(mins)`)만 흉내 낸다. 한 장이 빠져 있어 빈칸 처리를 보여 준다. **Exadata 구역**(2026-12-05)도 있다 — 지어낸 셀 3대(sar.sh 표본과 같은 이름) · 새벽 배치의 스마트 스캔(Storage Index · 셀이 푸는 HCC) · 02시 셀 하나의 CPU 가 올라 Passthru · Reverse Offload · 이상치 줄 · 04시 2번 인스턴스는 스마트 스캔이 돌지 않은 리포트 · 같은 셀을 쓰는 다른 DB 하나. **급한 AWR 분석 표본**(2026-12-05, `build_urgent_reports` — 폴더 `정상구간_…` · `문제구간_…` 에 4장씩, 인스턴스 2 × 1시간 2개): 주문 조회 SQL 하나가 실행 횟수는 그대로인데 건당이 길어지고(인덱스 대신 전체 읽기 — User I/O · cell multiblock physical read), 그 사이 `optimizer_index_cost_adj` 가 바뀌었고, 새 SQL 이 하나 나온다. 리포트마다 포그라운드 wait class 표도 찍고 전체 표에만 백그라운드 대기(로그 · DB 쓰기 — 하루치는 트랜잭션 수를 따라가고 급한 표본은 고정값)를 더해 실제 리포트처럼 두 표가 갈린다 |
| `app/perf_sar.py` | ~880 | **서버 자원 로그(sar.sh) 읽기 → 화면 조각**(2026-12-04). 열 위치를 외우지 않고 **머리줄 두 줄**(글자 자리를 맞춘 윗줄 제목 + 열 이름)로 정한다(`_DB_GROUPS` · `_CELL_GROUPS` — 디스크와 Flash 는 열 이름이 같아 윗줄 제목으로 가른다). 옛 판의 KB/s Ethernet · GB 메모리 · user % 셀 CPU · InfiniBand 도 읽는다. 값은 5분 칸에 모은다(표본 수 · 합 · 최소 · 최대, CPU 는 1% 분포). **값이 모두 0 인 줄 · CPU 칸의 합이 50 미만인 줄은 그 순간의 수집 실패라 뺀다**(0 으로 그리면 CPU 100% · I/O 0). 끊긴 시간은 빈칸. 합계(TOT) 줄은 처리량 · IOPS · 네트워크는 셀의 합, 사용률 · 서비스 시간 · CPU 는 셀의 평균. 같은 시간 · 같은 노드의 로그는 한 번만, 노드가 겹치지 않는 묶음이 둘이면 "섞인 것 같다". 화면 = DB 서버 · 스토리지 서버. 한도 파일 하나 512MB · 전체 8GB · 1,000개. DB·LLM 을 안 쓴다 |
| `app/perf_exachk.py` | ~500 | **EXAchk 결과 읽기 → 화면 조각**(2026-12-04). `upload/` 의 JSON 다섯 가지(결과 · 요약 · 권고 · 메타 · 끝나지 않은 점검)만 — 이름으로, 바뀌었으면 내용으로(`json_role`). zip 안에서는 `upload/` 의 윗 폴더를 한 벌로 보고 그 아래 log · outfiles · HTML 은 열지도 적지도 않는다. 같은 때 돈 사본(zip + 풀어 둔 upload)은 말없이 하나로, 여러 번 돈 것은 가장 나중 것만(지난 것은 적는다). (점검, 대상) 결과를 **점검마다 한 줄** — 가장 나쁜 결과와 그 결과가 난 곳. 대상 종류 HOST 는 DB 서버 · 셀 양쪽이라 서버 목록은 요약(Cluster Summary)에서, 없으면 DB 쪽 점검의 노드로. 화면 = 점검 결과 · 항목별 상세(상세 출력 · 조치 전문, `text` 패널). 결과는 EXAchk 의 판정 그대로(이 앱이 다시 판정하지 않는다 — 점검마다의 줄 `checks` 를 2.진단결과의 「EXAchk 항목 고르기」 로 넘긴다). DB·LLM 을 안 쓴다 |
| `app/perf_sar_sample.py` · `app/perf_exachk_sample.py` | ~150 · ~230 | **합성 표본**(2026-12-04) — sar.sh 로그 사흘(1분 간격, 지어낸 Exadata `demodb01·02` · `democel01~03`, 끊긴 시간 · 수집 실패 줄 포함) · EXAchk 결과 zip(점검 30개 · 결과 61건). AWR 표본과 같은 이야기(평일 13~14시 1번 노드 피크 · 새벽 배치). **EXAchk 점검 항목 · 메시지 · 권고 글은 여기서 지어 쓴 것**이다(EXAchk 의 글을 옮기지 않았다) |
| `app/llm_client.py` | ~390 | 공통 LLM 클라이언트 — **기본 oci = OCI Generative AI 를 DB 의 Select AI chat 프로필(`OCI_CHAT_PROFILE`, gpt-oss-120b, 리소스 주체)로 부른다 — 앱에 LLM 키가 없다** (2026-11-28 Gemini 대체). OpenAI · Anthropic · xAI 는 키가 있을 때만. 옛 `LLM_PROVIDER=google` 은 oci 로 읽힌다. **`ChatPool`**(2026-12-23) — 같은 chat 프로필에 많은 질문을 동시에 보낸다: 풀 밖 접속 여러 개, 답이 없으면 다시, 실패는 예외로 돌려준다(⑦ 의 추출이 쓴다). 화면에서 부르는 자리는 `second_after` 를 준다 — 8초(낮은 추론 강도) · 25초 동안 답이 없으면 같은 질문을 남는 접속으로 하나 더 보내고 먼저 온 답을 쓴다(2026-12-24). LLM 의 답에 드물게 섞여 오는 깨진 글자는 `mended` 가 되돌린다 |
| `app/redact.py` | ~65 | **시크릿 가리기** (2026-11-28) — `redact()` + JSON·SSE·text 응답 미들웨어(main.py). provider=google 오류문의 `?key=<API 키>` 가 화면·이력으로 새던 것 |
| `app/scheduler.py` | 83 | APScheduler — ADB Keepalive 주간 핑 (OCI Always Free 회수 방지) |

> `app/awr_analyzer.py`(구버전)는 2026-09-04 삭제됨. V2가 유일한 정본.

### Frontend — `web/` (Vue 3 + TypeScript + Vite + Tailwind 4 + Pinia, 2026-09-05 이식 완료)

구조는 `docs/design/05`, 시각 규칙은 `06` 이 정본. 탭마다 `pages/<tab>/` + `stores/<tab>.ts` + `lib/<tab>.ts` 셋으로 조립한다(`docs/SESSION_HANDOFF.md` §4-5)

| 경로 | 역할 |
|---|---|
| `web/src/lib/menu.ts` | 상단 메뉴 정본 — 순서·짧은 라벨·페이지 제목·아이콘·경로. 「라이브 데모」 만 누르면 목록이 펼쳐진다(`components/layout/TopNav.vue` — body 에 띄운다, 메뉴 줄이 가로 스크롤이라) |
| `web/src/styles/tokens.css` | 팔레트·간격·타이포 토큰. **컴포넌트에 hex 금지** |
| `web/src/lib/normalize.ts` | D11 어댑터 — 응답 배열 키 불일치를 흡수. 키 이름을 아는 유일한 곳 |
| `web/src/lib/sqlHighlight.ts` | Oracle SQL 토크나이저 (레거시 `highlightOracleSQL` 이식) |
| `web/src/components/ui/` | investhub 이식 13종 (Card·Button·Badge·Stat·LoadingBlock·차트 …). `LoadingBlock` 은 `since`(일을 시작한 시각 — 다시 그려져도 경과 초가 이어진다)·`slowAfter`, `ConfirmModal` 은 Esc·포커스·`aria-modal`(2026-12-25) |
| `web/src/components/demo/` | db26ai 고유 ★ SqlBlock·ResultTable(`truncated` — 서버가 잘라 보냈으면 「상위 n건만 표시」)·CompareView·EmptyState·SubTabs·Segmented·PageHeader·StepList(단계의 세션·소요 시간·바인드·DB 오류 원문·조회 결과, `waitLabel`)·**ErrorBox**(2026-12-25 — 오류 상자 한 모양)·VersusBox·**PipelineProgress·KvGrid·SessionTabs·ChatThread/ChatComposer**(5-4)·FeedbackBox(1-B)·DiffBlock(2-C, `lib/diff.ts` 줄 LCS)·SlideViewer/SlideAnchor(P5) |
| `web/src/composables/useRunParam.ts` · `useEscClose.ts` · `useChartTheme.ts` | (2026-12-25) 딥링크 `&run=` 을 주소 감시로 받아 같은 주소는 한 번만(KeepAlive) · Esc 는 맨 나중에 열린 창 하나만 닫는다 · 차트(canvas)의 색을 CSS 토큰에서 읽는다 |
| `web/src/components/layout/` | AppShell·TopNav·StatusChips(헤더 상태칩 = 옛 사이드바 시스템 상태)·ThemeToggle·Toast |
| `web/src/stores/system.ts` · `composables/useHealth.ts` | `/api/health` 30초 폴링 · 토스트 |
| `web/src/pages/<tab>/` · `stores/<tab>.ts` · `lib/<tab>.ts` | 이식된 탭마다 이 셋 (graph 5-1 · productivity 5-2). 조립 규칙은 `docs/SESSION_HANDOFF.md` §4-5 — 새 탭은 graph 를 복제해 시작한다 |
| `web/src/pages/productivity/OciMonitor.vue` · `productivity/oci/` · `stores/ocimon.ts` · `lib/envSource.ts` · `components/demo/EnvAsk.vue` | ⑤ 생산성 3번째 서브탭 **OCI 환경 모니터링**(2026-11-30): (2026-12-25 — 「다시 조회」 · 오류 상자 · 「조회 SQL」 접이 `oci/OciQueries`) 안쪽 나눔 `?part=` 현황(`OciStatus`)·리소스(`OciResources`, 필터는 스토어 — 현황의 프로젝트 행이 걸러서 넘긴다)·변경 이력(`OciHistory`)·질문(`EnvAsk` mode=sql). 출처·가림 상태는 `createEnvSource` 를 화면마다 따로(Property Graph 기본 샘플 · 모니터링 기본 실제, 기억도 따로). [그래프] = `/graph?sub=explore&source=…&focus=<노드 id>` — 그래프 탐색이 **주소를 감시**해 처리한다(페이지가 KeepAlive 라 마운트는 한 번뿐), 넘어온 출처는 기억하지 않는다. 옛 `/graph?sub=status|history` 는 라우터 `beforeEach` 가 이쪽으로 보낸다 |
| `web/src/components/demo/RecentQueriesPanel.vue` | 「실행 쿼리 확인」 슬라이드 패널 — `endpoint` prop 만 다르다(① NL2SQL · ② Vector · ③ PG/RDF · ④ Duality · ⑤ 생산성/OCI). 열 때마다 다시 읽고 Esc 로 닫는다(2026-12-25) |
| `web/src/pages/duality/` · `stores/duality.ts` · `lib/duality.ts` | ④ 서브탭 4 = 뷰 관리(`DualityViews` — 생성·삭제·**주문 데이터 초기화** + **뷰 구조**(테이블 트리·링크·JSON 키↔컬럼·DDL·JSON 스키마)) · 비교(`DualityCompare`, `&run=1`) · CRUD(`DualityCrud` — 빠른 수정 단추·새 문서·삭제, 변경분 표) · ETag(`DualityEtag`, SSE, `&run=1`). 고른 값은 `localStorage['db26ai.duality.<키>']` |
| `web/src/pages/Perf.vue` · `pages/perf/` · `lib/perf.ts` | ⑥ **DB성능관리**(`/perf` — 옛 `/awr` 은 `/perf?sub=analyze&input=html` 로, 옛 서브탭 주소 `cases`·`diagnose`·`knowledge` 는 라우터 `beforeEach` 가 `collect`·`findings`·`kms` 로 넘긴다). 서브탭 6개(`collect`·`analyze`·`findings`·`report`·`kms`·`sql` = 0.수집-가이드 · 1.분석 · 2.진단결과 · 3.보고서 · 참고-KMS · SQL튜닝)의 순서 · 라벨 · 머리 설명 한 줄 · 구축 단계(아직 없는 서브탭은 들어올 내용까지) 정본은 `lib/perf.ts`(`PERF_TABS`). **화면 글은 짧게** — 쓰는 법 · 까닭 · 주의는 사용 설명서(05~09)로, 화면에는 그 단추가 무엇인지와 믿음 · 안전에 닿는 말(표본 표시 · 올리기 꺼짐 · 기준의 출처 · 브라우저에만 남는다)만 둔다(2026-12-07, 만든 서브탭 아래의 「앞으로 더해질 것」 도 설명서 ⑤ 로 옮겼다). **`PerfCollect`**(0.수집-가이드 — `?kind=hc|awr`, 내용 정본 `lib/perfCollect.ts`: 받을 것(까닭은 「까닭 보기」 를 눌렀을 때만) · 안내문 · AWR 뽑는 법 · 받은 뒤 확인. 수집 스크립트 원본은 넣지 않는다)와 `PerfAnalyze` 가 동작한다 — 분석은 방식 둘을 `?input=bundle|html` 로 가른다(기본 bundle): **bundle = 자료 분석**(`pages/perf/bundle/` `BundleUpload`(자료 넣기 — 입구 셋: 이 Mac에서 분석(파일 · 폴더 · zip, 끌어다 놓기는 `filesFromDrop` 이 폴더 안까지 모은다) · 외부 프로그램 결과 가져오기(자리만) · 표본. 자료가 들어오면 한 줄로 접히고 「다른 자료 넣기」 로 펼친다 — 접힌 줄에도 끌어다 놓는다, 2026-12-07. 카드 맨 아래 「읽기 기준과 검증 상태」 는 접어 둔 한 줄)·`BundleView`·`BundlePanel`, `stores/perfBundle.ts`, `lib/perfBundle.ts` — 화면은 `&screen=overview|compare|load|wait|sql|sqltrack|memory|ash|os|exadata|host|cell|exachk|exachk_item` 중 서버가 준 것, 패널은 서버가 준 목록을 그대로 그린다. 「두 구간 비교」 는 위에 `BundleCompareBar`(정상 · 문제 구간을 시간 자리의 시작 ~ 끝으로 고르기 · 맞바꾸기 · 처음 구간으로 — 고르면 `POST /api/perf/compare` 로 다시 계산, 표본은 이름만 · 넣은 자료는 `compare_input` 을 되돌려 보낸다). 폴더째 넣으면 경로가 같이 간다(`relPath` — 폴더 선택은 `webkitRelativePath`, 끌어다 놓기는 `entry.fullPath`). `meta.kind` = `awrhtml`|`csvzip`|`sar`|`exachk`|`hc` 로 머리줄만 달라진다 — 자료가 섞이면(`hc`) 화면 고르기를 자료별(AWR · sar.sh · EXAchk)로 묶고, 고를 값이 12개를 넘으면 찾아 고르는 목록(`SearchableSelect`). 패널 `text` = 명령 출력 · 조치(줄 그대로), 제목 붙은 숫자 줄 = 개요의 자료마다 한 줄(칸 6개로 맞춘다). 대기 클래스 색은 토큰 `--wait-*`, 누적 영역은 `LineChart` 의 `stacked`·`fill`, 빈칸에서 선을 끊는 것은 `gaps` — ⑥ 만 켠다, 다른 탭은 예전처럼 잇는다), **html = LLM 리포트 분석(시연용)**(부품 `pages/perf/awr/`, 상태 `stores/awr.ts`). **`PerfKms`**(참고-KMS = 지식 라이브러리 — 왼쪽 보기(주제별 · 전체 · 용어집) · 유형 6 · 주제 트리, 오른쪽 찾기(`/` 키) + 목록 / 항목(`pages/perf/kms/KmsEntryView` — 본문을 글 · 코드 블록(복사) · 「주의」 상자로 나눈다, `lib/perfKms.ts` `splitBody`) / 용어집. 상태는 전부 주소 `&topic=` `&kind=` `&q=` `&entry=` `&part=list|terms|drafts|criteria` `&edit=<코드>|new` `&crit=<규칙>`. 최근 본 항목은 localStorage. **쓰고 고치기**(서버가 `editable` 이라 답할 때만 보인다): `KmsEntryEditor`(`e` 키 · 「새 항목」 — 쓰기/미리보기 · 종류별 틀 · 같이 볼 항목 고르기 · SQL 구문 검사 · 삭제, 저장 ⌘S, 고친 채 떠나면 묻는다, 연 뒤에 바뀌었으면 「지금 글 불러오기 / 내 글로 저장」) · `KmsQuickAdd`(`n` 키 — 붙여 넣고 초안으로, 제목 · 종류는 글에서 어림) · 용어집 안의 `KmsTermEditor`)도 동작한다. **판정 기준**(2026-12-06 — 왼쪽 「판정 기준」, `pages/perf/kms/KmsCriteria`: 영역마다 규칙 · 선(출처 · 어디서 온 기준 · 검증 상태) · 거르기(바꾼 것 · 선이 없는 것) · 위 찾기 칸으로 거르기 · 「적용하지 않은 기준」, 이 Mac 에서는 `KmsCriteriaEditor` 로 고치기 · 「코드의 기본으로」, 연 뒤에 파일이 바뀌었으면 409 → 지금 기준 불러오기 / 내 것으로 저장. 라이브러리가 없는 서버도 코드의 기준을 읽기로 보인다. 지금 판은 `stores/perfCriteria`, 타입 · 호출은 `lib/perfCriteria`). **`PerfFindings`**(2.진단결과, 2026-12-05 — 1.분석과 같은 자료 탭(`stores/perfBundle`), 안쪽 나눔 `&part=rules|narrow|exachk`(없으면 서버가 고른 것), 부품 `pages/perf/findings/` — `FindingRow`(한 줄, 펼치면 근거 · 권고 · 같이 볼 참고-KMS · 기준(선마다 출처 · 어디서 온 기준 · 검증 상태, 바꾼 기준 · 메모) · 「1.분석에서 보기」 · 「판정 기준 보기」) · `FindingAdd`(직접 추가 · 고치기) · `ExachkPicks`. 사람이 정한 것은 `stores/perfFindings` — localStorage 에 **자료의 지문**(`lib/perfFindings` 의 `fingerprint` — 표본은 종류, 넣은 자료는 화면 정의 머리의 해시)마다 남고, 좁히기의 결정은 구간마다다. 「1.분석에서 보기」 는 `perfBundle.show()` 가 그 화면의 고르기(SQL · 보기 · 점검 항목)를 맞춰 두고 주소를 넘긴다 — `BundleView` 가 `focus` 를 감시해 받는다. 판정 기준이 바뀌면 `findings/CriteriaStale` 가 「같은 자료로 다시 판정」 — 표본은 다시 받고 넣은 자료는 브라우저가 들고 있는 파일을 다시 보낸다(`perfBundle.rejudge`), 사람이 정한 것은 그대로)도 동작한다. **`PerfReport`**(3.보고서, 2026-12-06 — 같은 자료 탭, `lib/perfReport.ts`. 왼쪽 설정 = 종류 · 담을 것 · 제목 · 작성일 · 메모(급한 분석은 증상) · SQL 글 · 이름 바꾸기(별칭 고치기 · 더 바꿀 말 · 남은 이름 경고), 오른쪽 = 미리 보기(`srcdoc` 틀 — `sandbox` 로 스크립트를 막고 `<base href="about:srcdoc">` 로 목차 `#` 링크가 틀 안에서 돈다) · HTML · zip 내려받기 · Markdown 복사 · 인쇄. 설정은 `stores/perfFindings` 의 `report`(자료의 지문마다), 바꾸면 잠깐 뒤 다시 만들고(한 번에 하나) 내려받기 · 인쇄는 다시 만든 것을 기다린다(`fresh`). 글 칸은 입력마다 담고 바꾼 뒤에 다시 만든다 — Vue 가 다시 그릴 때 `value` 를 되돌려 친 글자가 지워지지 않게)도 동작한다. 나머지 서브탭은 `PerfPlanned` 가 "무엇이 들어오나 · 구축 몇 단계" 를 보여 준다. 페이지 머리의 **「사용 설명서」**(2026-12-06)는 지금 서브탭(과 그 안쪽 나눔 kind · screen · part)에 맞는 설명서의 제목으로 매뉴얼을 연다 — 짝은 `lib/perf.ts` 의 `PERF_HELP`(`문서 key#제목 앵커`, `tests/test_guide_docs.py` 가 있는지 본다). 지식 · 스크립트 · 사례 같은 콘텐츠와 고객 자료는 **저장소 밖**(`~/Dev/db_tuning`)에 둔다 — 경계는 `docs/design/07` §4 |
| `web/src/pages/*.vue` | 7 페이지 전부 이식 완료(각 `pages/<tab>/` + `stores/<tab>.ts` + `lib/<tab>.ts`). `/` 는 `/nl2sql` 로 리다이렉트 |
| `web/src/pages/graph/` · `stores/graph.ts` · `lib/graph.ts` · `components/demo/Graph3D.vue` | ③ **Graph = [공통 \| Property Graph \| RDF]**(2026-12-17, `Graph.vue` — 위 나눔 `?sub=common|pg|rdf` 는 서브탭(2026-12-25 「공통」 추가, 없으면 common). Property Graph 의 안쪽 나눔은 `&part=define|explore|ask|pgq`(세그먼트). `part` 의 값(define · explore)이 RDF 와 겹쳐 `Graph.vue` 는 위 나눔이 그 모델일 때만 그쪽 `part` 를 듣는다. 옛 주소 `?sub=explore|ask|pgq|manage|compare|pattern|viz` 는 라우터 `beforeEach` 가 넘긴다(`manage` → `define`). **공통** = `pages/graph/GraphCommon.vue` + `pages/graph/common/`(`Common{Why,Models,Oracle,Tour}` · 설명 부품 · 그림 `Fig*`) — 안쪽 나눔 `&part=why|models|oracle|tour`, **글의 정본은 `lib/graphCommon.ts` 한 곳**(Oracle 기능 문장은 문서나 이 DB 실측으로 확인한 것만, 설명의 예는 대학 수강(`GX_CRS_*`)의 것). 제목 · 설명은 서브탭마다 바뀐다(`PageHeader` 의 title · subtitle). **RDF** = `pages/graph/GraphRdf.vue` + `pages/graph/rdf/`(`RdfDefine` · **그래프 탐색** `RdfExplore` · `RdfCanvas` · `lib/rdfGraph.ts`(2D, Cytoscape — `[원본 | + RDFS | + OWLPRIME]` 을 고르면 추론으로 생긴 간선이 점선, `rdf:type` 간선 · 종류 노드 토글, 노드를 누르면 오른쪽에 속성 · 트리플 · 실행한 SQL · 「트리플에서 보기」) · `RdfTriples` · `RdfInfer` · `RdfSparql` · 값의 표 `RdfTermTable`) + `stores/rdf.ts` + `lib/rdf.ts` — 안쪽 나눔 `&part=define|explore|triples|infer|sparql`(Property Graph 와 같은 `part` 를 쓰고, 위 나눔을 바꿀 때 그쪽에서 마지막에 보던 나눔을 주소에 같이 적는다). 기본 예제가 없으면 「정의」 로 보낸다. `explore` 는 기본 예제에만 있어 문서 온톨로지 세트에서는 나눔이 없고 주소로 들어오면 정의로 보낸다. 트리플 표는 `&q=<짧은 이름>` 을 받는다. **데이터 고르기 `&set=sample\|<문서 세트>`**(2026-12-24): 문서 온톨로지는 `rdf/Doc*.vue`(`DocDefine` · `DocTriples` · `DocInfer` · `DocSparql` · 결과 표 `DocTerms`) + `stores/docimpact`(`loadGraph` — 첫 화면 조회 `load` 는 부르지 않는다, 그쪽은 LLM 으로 개정 요지를 만들기 시작한다). 고를 수 있는 것과 이름은 `LIVE_DEMO` 의 docimpact 데모 가운데 그래프가 있는 것(`/api/live/demos` 의 `graph`)). **Property Graph 의 데이터 `&data=social|bank|oci`**(2026-12-25, 없으면 social): 예제 세트는 `pages/graph/pgx/`(`PgxDefine` · `PgxExplore` · `PgxCanvas`(2D, Cytoscape — 고른 대표 질의의 노드 · 간선 강조, [전체 | 결과만]) · `PgxCompare` · `canvas.ts` · `layout.ts`) + `stores/pgx.ts` · `lib/pgx.ts`(나눔은 정의 · 그래프 탐색 · SQL/PGQ, 탐색의 `&run=<질의 index>`, 비교의 `&q=<질의 index>` · `&run=1`). 공통의 작은 표는 `common/CommonMiniTable.vue` · `common/commonApi.ts`. 예제의 그래프 탐색의 보기는 세트 정의의 `view`(social = 3d — `components/demo/Graph3D.vue`, bank = 2d — `PgxCanvas`)이고, 「질문」 은 정의의 `ask` 가 있는 세트에만 있다. `data=oci` 만 옛 화면 — `source` · `focus` · `view` · `part=ask` 가 `data` 없이 붙은 옛 주소는 라우터가 `data=oci` 를 더한다(그 밖의 `?sub=pg&part=…` 는 SNS 예제). OCI 환경의 안쪽 나눔 4: **정의**(`GraphDefine` — 그래프 상태 · 건수 · 샘플 그래프 생성/삭제 · 생성 SQL 과 테이블의 역할 표, 실제 환경의 그래프는 읽기만) → **그래프 탐색**(`GraphExplore` — 2D 구성도, 노드 클릭 → `expand`, 영향 범위, 프로젝트 필터 · 「부속 리소스 표시」 · 「맞춤」, 오른쪽에 방금 실행한 SQL/PGQ) → **질문**(`components/demo/EnvAsk.vue` mode=pgq — 자연어 → SQL/PGQ, 안내문 보기·끄기) → **SQL/PGQ**(`GraphPgq` — JOIN vs MATCH 와 양쪽 `DBMS_XPLAN` 실행계획. 비교는 [예시 | 직접 입력] `&input=example|custom` — 직접 입력 `PgqCustom`(문장 둘, 채운 쪽만 실행, ⌘/Ctrl+Enter, [예시 가져오기]), 결과 `PgqResult` · 한쪽 `PgqSide` 는 예시와 같이 쓴다. 적은 문장은 `localStorage['db26ai.graph.pgq.custom']`). Graph 메뉴의 OCI 환경은 **샘플 환경만**(2026-12-25 — 「환경」 줄 · 시연 모드 토글 삭제). 실제 환경은 ⑤ OCI 환경 모니터링의 [그래프] 단추(`source=real&focus=<노드 id>`)로 넘어온 화면에서만 열리고 항상 가리며, [샘플 환경으로] 단추나 나눔 · 데이터를 바꾸면 돌아온다. `Graph3D.vue`(`3d-force-graph`·three.js, **처음 뜰 때만 지연 로드** gzip 약 400KB, 색은 토큰 이름을 받아 푼다)는 예제용이고 WebGL 이 없으면 2D 로 보인다. OCI 의 2D 구성도는 `GraphMap2D.vue`(Cytoscape.js, 지연 로드 gzip 약 143KB) + `lib/graphMap.ts` — **관계의 무게를 나눠 그린다**: 기댄다(USES·ACL_ALLOWS·GRANTS_ACCESS·MANAGED_BY)만 선, 포함(IN_SUBNET·IN_VAULT·IN_VCN)은 상자 안의 상자, 부속(라우트 테이블·게이트웨이·공인 IP·시크릿…)은 「부속 N개」 로 접고, 프로젝트는 필터 버튼(다른 프로젝트 것은 점선). 자리는 힘 배치가 아니라 상자 채우기(`place()`)로 정한다 — 같은 데이터면 같은 자리. 옛 `?sub=manage/compare/pattern/viz` 는 자동 매핑 |
| `web/src/pages/vector/` | 서브탭 4 = 시연 순서 (2026-09-09 재편): **환경**(`VectorEnv`) → **적재**(`VectorLoad` — 청킹을 앱 · DB · 조항 단위 중 고르기, 단계별 실행 SQL·표본 펼침, 진행 숫자는 임베딩이 된 것 · 실패는 따로) → **검색·RAG**(`VectorSearch`, 모드 5 + 스위치 「질의 재작성」 · 「재정렬」 + 문서 고르기. 방식 · 스위치 · 문서는 `localStorage['db26ai.vector.search']`(주소의 값이 이긴다). 문서 삭제 · 초기화 확인 창(`VectorDeleteModal` + `VectorLinked`)은 연결된 내규 · 시연 카드를 알리고, **라이브 데모의 내규와 연결됐거나 연결을 확인하지 못하면 [삭제] 가 비활성**이다(2026-12-25 — 서버도 409 로 거부, 목록 행에 「라이브 데모 연결」 배지). 시연 카드만 걸린 문서는 삭제된다. 답 위의 「검색 과정」 상자(`VectorAnswer`)가 재작성한 질의 · 고른 문서 · 재정렬 결과와 실패 까닭을, 조각 카드가 재정렬 전후 순위와 어느 질의가 찾았는지를 보인다. **시연 카드**(2026-12-10, `VectorCards` · `VectorCardEditor` — 입력줄 위의 접이식 줄: 문서별 카드, 누르면 방식 · 스위치 · 문서를 맞추고 바로 찾는다 · 연필 = 입력줄에만 · 「카드 관리」 = 더하기(입력줄의 질문과 지금 설정에서 시작) · 고치기 · 삭제. 대화가 없으면 펼쳐 두고 한 번 물으면 접는다. 카드로 돌린 답 위에는 그 카드의 「보여 줄 것 — 볼 곳」). **근거 따라가기**(같은 날, `lib/cite.ts` — 답 속의 `[1]` · `【1】` 을 「1 · p.12」 단추로 바꾸고 누르면 그 조각으로 가서 펼치고 강조한다, 답이 적은 조각에는 「답의 근거」)) → **내부**(`VectorInternals` = 실행계획·테이블·`VectorEmbedding` 관리). 옛 `?sub=docs/store/embedding` 은 자동 매핑 |
| `web/src/pages/Live.vue` · `pages/live/` · `stores/live.ts` · `lib/live.ts` | ⑦ **라이브 데모**(2026-12-17): `/live?demo=<키>` 의 데모 `kind` 가 화면을 정한다 — `docimpact` = `live/DocImpact.vue`(서브탭 `&sub=docs|impact|compare`, 정본 `lib/live.ts` 의 `DOCIMPACT_TABS`) · `agent` = `Agent.vue`. `demo` 가 없으면 마지막에 고른 것(`localStorage['db26ai.live.demo']`, 없으면 목록의 첫 줄)으로 주소를 채운다. 목록은 `stores/live.ts`(읽기 전에는 `LIVE_FALLBACK`) — 상단 메뉴의 펼침 목록과 페이지 머리의 「데모」 고르기(`live/LiveDemoPicker`)가 같이 쓴다. 옛 `/agent?…` 는 라우터가 `/live?demo=agent&…` 로 넘긴다 |
| `web/src/pages/live/docimpact/` · `stores/docimpact.ts` · `lib/docimpact.ts` | ⑦ 라이브 데모 › **문서 변경 영향도 분석**(2026-12-24, 설계 `docs/design/10` 11절). 스토어는 문서 세트마다 하나(`useDocImpact(space)`) — 오래 도는 일의 단계 · 오류(비교 실행 · 개정안 생성 · 그래프 동기화)도 여기에 둔다(부품에 두면 다른 서브탭에 다녀오는 사이에 사라진다). **문서변경 영향도 (기본)분석** `ImpactTab`(세 열과 주소 `&change=<개정 조항|all>` `&node=<내규 조>` `&run=1` `&part=order|conflicts`) = `ImpactChanges`(왼쪽 — 개정 조항 카드, 변경마다 한 줄 제목 `heads` 는 서버의 `di_report.headlines`) → `ImpactItems`(가운데 — 고른 개정 조항 때문에 정비할 조, 그 외 영향 조항은 접어 둔다) → `ImpactDetail`(오른쪽 — `ImpactChain` 영향 경로(외부 → 내규 차례, 미반영 의무면 반영 위치 후보) · `DraftView` 신·구조문대비표), 아래에 `ImpactOrder` · `ImpactConflicts`. 개정 조항마다 걸린 내규와 조치는 `targetsOf`(`lib/docimpact`)가 가른다. **저장된 마지막 결과(`saved`)는 저절로 보이지 않고** [결과 조회] 나 `node` · `part` 주소로 연다(`impact`), 고른 개정과 분석한 개정이 다르면 「분석 전」 이다. **처리방식 비교** `CompareTab`(`&q=<질문>` + `&run=1` 이면 질의 분석까지, `&runs=1,2,3&method=<방식>` = 저장된 실행 결과) — `AskBar`(질문 · 실행 이력. 왼쪽 = 개정 조항(규정별)과 대상 내규(질문이 이름을 든 내규 — 누르면 해제), 오른쪽 = 예시 질문(유형별) ↔ 고른 조항의 변경 내역 `CardChanges`) → `MethodCard` 셋(하나씩 실행 · 중지) → `MethodAnswer` + `MethodSteps`(처리 과정 — 개정 요지, 실행 쿼리와 리턴 결과) → `CompareTable`(결과 비교 · 정답 대조), `RunHistory`(실행 이력 · 고정 — 고정한 것, 정상 종료한 것, 나중 것의 차례로 연다). **문서 정보** `DocsTab`(`&part=list|model`) — `DocList` · `OntologyModel` + `OntologyDiagram`(SVG, 클래스 11 · 프로퍼티 20 — 이름이 어휘와 같은지 `tests/test_di_live.py` 가 지킨다). RDF 그래프의 화면은 `pages/graph/rdf/Doc*.vue` 에 있다(2026-12-24). 조항 이름을 누르면 어디서나 `ClausePanel`(상세 창 — 옆 창 둘의 포커스는 `composables/useDialogFocus`). **화면의 글은 이름과 값, 처리 방식 한 줄까지만** — 쓰는 말은 설계 11.5 의 표 |
| `web/src/pages/agent/` · `stores/agent.ts` · `lib/agent.ts` | ⑦ 라이브 데모 › AI Agent 의 서브탭 3: **정의**(`AgentDefine` — 객체 4종 카드 + 샘플 팀 생성/재생성/삭제 + 실행 PL/SQL) → **실행**(`AgentRun` — 팀 선택·Multi Turn·새 대화, 답 아래 Thinking/단계별 소요 시간/메타/피드백) → **Agent History**(`AgentHistory` — 필터·표·상세 모달·피드백 편집) |
| `web/src/pages/nl2sql/` | 서브탭 5 = 시연 순서(2026-10-01 재배치): **환경**(`Nl2sqlEnv` — 프로필→크리덴셜→ACL 사슬 + 실제 호출 테스트. 2026-12-25 — 머리에 「실행 쿼리 확인」, 스키마·Annotation 에 적용/제거 단추(제거는 확인 창) · 실행한 DDL · 조회 SQL, 이력에 「이 질문 다시」, 멀티턴이면 질문 화면에 「대화 프롬프트」 `ConversationPrompts`) → **스키마·Annotation**(프로필이 보는 테이블) → **질문**(`Nl2sqlAsk` **2단 레이아웃**: 왼쪽 접이식 「실행 설정」 패널(실행 모드 세로 목록 · 프리셋 관리 · 대화 설정 · 도구=정확도 시나리오/프로필 비교, `localStorage['db26ai.nl2sql.panel']`) + 오른쪽 대화·입력줄 2개; 전역 사이드바는 없음) → **피드백·Few-shot** **이력**(`Nl2sqlHistory` — 요약 카드·프로필별 소요·필터·표·상세 모달, PoC 1-C). (`Nl2sqlFewshot` — 파일 업로드·직접 입력·검증·SSE 일괄 등록·등록된 피드백 목록/삭제, PoC 2-A). 프로필 셀렉트는 페이지 헤더 공통. conversation_id 와 토글은 브라우저(localStorage)가 들고 매 요청 보낸다 — 서버 무상태 |
| `web/src/components/layout/CommandPalette.vue` · `stores/guide.ts` · `lib/guide.ts` | ⌘K 빠른 이동 + 매뉴얼 탭 데이터(`/api/guide/*`). 기능 카탈로그 정본은 `app/feature_registry.py` (D5). 장표 항목(`장표: 제목 p3 · VS-03`)도 여기 |
| `web/src/pages/Manual.vue` · `pages/manual/ManualCheck.vue` · `CheckRow.vue` · `lib/selfcheck.ts` | 매뉴얼의 서브탭(기능 지도 · **시연 전 점검** · 사용 설명서 · 현재 상태 · 계획 · 장표). 점검은 처음 들어오면 한 번 실행하고 [다시 점검] · 「LLM 호출 포함」, 문제 · 주의를 위에 모은다. 헤더의 DB 칩(`StatusChips.vue`)을 누르면 이 화면. DB 다운 중의 503 은 GET 을 재시도하지 않는다(`lib/api.ts` 의 `setDbDown`, `stores/system.ts` 가 health 로 정한다) |
| `web/src/components/demo/DocViewer.vue` · `lib/guideDoc.ts` · `pages/manual/ManualDocs.vue` | **매뉴얼 › 사용 설명서 뷰어**(2026-12-06 — ⑥ 설명서 다섯 편과 함께). 문서는 GitHub 에서도 읽히게 쓰고(그림 `img/…` · 문서끼리 `06_….md#제목` · 앵커는 GitHub 규칙) 화면이 바꾼다: 그림 → `/guide-img/…`(크기는 서버가 실어 보내 자리를 미리 잡는다 — 늦게 든 그림이 본문을 밀어 앵커로 연 제목이 화면 밖으로 가던 것) · 누르면 크게 · 문서 링크 → 같은 화면의 다른 문서(목록의 `file` = 파일 번호로 찾는다) · 제목 → `data-slug`(`slugify`) · `/perf?…` 같은 앱 링크 → router. `?doc=key#제목` 으로 들어오면 그 제목으로 — 페이지가 KeepAlive 라 `ManualDocs` 가 주소를 감시한다(보이는 목록만). 검사 `tests/test_guide_docs.py`(그림 · 문서 · 제목 · 앱 화면 · ⑥ 단추의 앵커) |
| `web/src/components/demo/SlideViewer.vue` · `SlideAnchor.vue` · `stores/slides.ts` · `lib/slides.ts` · `pages/manual/ManualSlides.vue` | **장표 연동**(2026-09-29 P5): 뷰어는 AppShell 에 하나(오른쪽 슬라이드오버, 이미지/PDF 양쪽, ←→ 키, `?slide=` 양방향 동기화) · 「장표 n」 버튼은 `PageHeader` 가 자동으로 넣고 이 화면(경로+`?sub=`)에 연결된 앵커가 없으면 숨는다 · 매뉴얼 › 장표 = 덱 목록·앵커 표·덱에 없는 꼬리표 |
| `web/src/composables/useSse.ts` · `useRunParam.ts` | SSE 수신(fetch + ReadableStream) · 딥링크 `&run=` 을 주소 감시로 받는 공용 컴포저블(2026-12-25 — 페이지가 KeepAlive 라 onMounted 에서만 보면 다시 들어온 딥링크가 듣지 않는다. 같은 주소로는 한 번만) |
| `web/src/lib/annotations.ts` | SH Display Annotation 세트 정본 (app.js 에서 이전, 5-5) |
| `/styleguide` | 디자인 토대 검증 화면(메뉴에 없음) — 06 캡처와 대조하는 곳 |


### 운영 파일

| 경로 | 역할 |
|---|---|
| `scripts/deploy.sh` | **배포 한 방**: pytest → ruff → `npm run build` → kickstart → 스모크 |
| `scripts/slides_import.py` · `slides_sample_deck.py` | **장표 변환**: `docs/slides/src/<deck>.pdf` → `out/<deck>/001.webp… + manifest.json`(제목·쪽·꼬리표→쪽). 표본 덱(2쪽, `SM-01/02`)은 헤드리스 Chrome 으로 만든다 |
| `scripts/di_make_pdf.py` · `sql/seed/doc_impact_sample/` | ⑦ 문서 변경 영향도 분석의 **원고 → PDF**(2026-12-23): 원고 폴더의 문서를 판마다 PDF 로 찍고(이 Mac 의 헤드리스 Chrome, 임시 프로필) 앱과 같은 pdfplumber 로 다시 뽑아 띄어쓰기(공백 비율이 원문의 80% 이상)와 줄이 빠짐없이 차례대로 뽑혔는지를 원고와 견준다 — 어긋나면 그 PDF 를 남기지 않고 종료 코드 1. 출력 폴더에 `manifest.json`(파일 · 문서 코드 · 판 · 쪽 수). 표본 원고 폴더는 외부 문서 넷(「…(예시)」)과 내부 문서 일곱, 판 열넷 — 형식의 예이자 테스트의 기준 |
| `scripts/di_load.py` | ⑦ 문서 변경 영향도 분석(2026-12-23): **원고 폴더의 문서를 추출하고 개정판을 비교해 테이블에 저장한다**(`<원고 폴더> --space own --graph DI_OWN --label … --pdf <PDF 폴더> [--replace]` · `--list` · `--drop <키>`). 원고의 정답은 넣지 않고 글에서 나온 것만 넣는다(개정의 이름과 시행일은 원고의 머리말 — 올리는 사람이 넣는 값). 한 트랜잭션 — 다시 읽은 것이 넣은 것과 같을 때만 커밋한다. 그래프가 있는 문서 세트를 다시 넣으면 그래프는 「낡음」 이 되고(기준 버전은 이어 간다), 지우기는 그래프를 먼저 지우라고 거부한다. `--replace` 는 문서만 지우고 다시 넣는다 — 예시 질문 · 정답표 · 실행 이력 · ② 와의 연결은 남고, LLM 이 추출한 관계는 사라진다(`scripts/di_llm.py` 를 다시 돌린다). 지금 올라와 있는 문서 세트는 `own`(가상 회사 세트, 문서 10건 · 버전 12개 · 변경 사건 15건) |
| `scripts/di_llm.py` | ⑦ 문서 변경 영향도 분석(2026-12-23): **글에 번호로 적히지 않은 관계를 LLM 으로 추출한다** — `--check <원고 폴더> [--pdf <PDF 폴더>] [--keep r.json] [-v 항목]`(정답과 비교하고 읽은 것을 파일로 남긴다, DB 에 저장하지 않는다) · `<문서 세트> [--from r.json]`(LLM 층에 저장한다 — 다시 읽은 것이 넣은 것과 같을 때만 커밋). 시나리오 B 의 세트에서 질문 약 860개를 세 번씩, 10분 안팎. 저장한 뒤 `scripts/di_sync.py` 를 돌린다 |
| `scripts/di_sync.py` | ⑦ 문서 변경 영향도 분석(2026-12-23): **테이블의 문서 세트를 RDF 그래프에 반영한다**(`<문서 세트> [--base 문서=버전] [--upto 문서=버전] [--rebuild] [--force]` · `--status` · `--drop`). 그래프와 비교해 가장 싼 방법을 고르고 끊겼으면 이어서 한다. 지금 있는 그래프는 `own`(가상 회사 세트)의 `DI_OWN_…` — 트리플 7,474건(어휘 포함, LLM 층 171), 추론 9,767건, 한 단계 관계 2,042건(LLM 에 기대는 것 84). 용어에서 온 관계가 섞인 전체 경로 질의는 이 그래프에서 7~11초다(용어를 뺀 경로 0.1초, 앱의 경로 풀기 0.05초 — 설계 6.3). **추론이 도는 동안 다른 창에서 또 부르지 않는다**(거부한다) |
| `scripts/di_impact.py` | ⑦ 문서 변경 영향도 분석(2026-12-23): **영향 분석을 실행하고 개정 검토 의견을 쓴다**(`<문서 세트> [--revision 개정 …] [--advice] [--only 조항 …] [--advice-from advice.json] [--out 폴더] [--truth 정비목록.toml] [--advice-truth 기준.toml] [--parallel 12]`). 분석 1~4초(그래프를 막 만들었으면 10초 안팎), 의견은 조 16개에 40~70초(LLM). 남기는 것은 파일뿐이다(`impact.json` · `advice.json` · `report.md` — 받은 문서의 글이 들어 있으니 저장소에 두지 않는다). **DB 에는 쓰지 않는다.** 정답이나 기준과 다르면 종료 코드 1 |
| `scripts/di_extract_check.py` · `sql/setup/63_doc_impact_tables.sql` · `64_…_rollback.sql` | ⑦ 문서 변경 영향도 분석(2026-12-23): **추출과 개정판 비교의 결과를 원고의 정답과 비교하는 스크립트**(`<원고 폴더> [--pdf <PDF 폴더>] [-v 항목]` — 품질 표, 조문 단위나 조문 ID 가 정답과 다르면 종료 코드 1) · **테이블의 정의**(`DI_SPACE` … `DI_ANSWER` 스무 개 — 버전마다 한 줄, 조문 ID, 층(RULE · LLM · HUMAN). 이 DB 에 적용했다 — 설계 `docs/design/10` 6.2. 나중에 더한 열은 머리말의 ALTER 문으로)와 원복 |
| `scripts/di_vector.py` · `scripts/di_compare.py` | ⑦ 문서 변경 영향도 분석(2026-12-23): **문서 세트의 내규를 ② Vector Search 에 조항 단위로 올리고 잇는다**(`own --pdf <PDF 폴더> [--replace]` · 연결 보기 · `--find "…"` · `--drop` — ② 의 문서 목록에도 보인다. 접속 하나로 올린다 — 여럿이면 PGA 한도. 지금 올라가 있는 것은 가상 회사 내규 8건, 문서 63~70 · 조각 167개) · **같은 개정을 세 방식으로 풀어 비교한다**(`own [--only 조항 …] [--methods nlp vector ontology] [--runs 5] [--question "…"] [--truth 정답표.toml] [--advice-from advice.json] [--out 폴더]` — DB 에는 쓰지 않는다. 답을 받지 못한 질문이 있으면 종료 코드 1) |
| `scripts/di_scenario.py` · `sql/setup/65_doc_impact_runs.sql` · `66_…_rollback.sql` | ⑦ 문서 변경 영향도 분석(2026-12-24): **화면의 예시 질문과 정답표를 테이블에 넣는다**(`own --questions 질문.txt --truth 정답표.toml`, 인자 없이 = 들어 있는 것 보기. 정답표에는 받은 문서의 내용이 있다 — 파일은 저장소에 두지 않는다) · **실행 결과 테이블 `DI_RUN` 의 정의**(이 DB 에 적용했다)와 원복 |
| `docs/slides/` | 장표 원본(`src/`)과 생성물(`out/`). **기본 gitignore**(공개 저장소 — 고객명·수치 보호), README 와 `src/sample.pdf` 만 추적. 준비 규칙·꼬리표 규칙은 `docs/slides/README.md` |
| `deploy/com.db26ai.server.plist` · `install-launchd.sh` / `uninstall-launchd.sh` · `run.sh`(caffeinate) | **Mac 로컬 개발용** launchd 상시 구동 정의·등록/해제. 운영은 2026-10-11 부터 OCI VM(systemd `db26ai` + Caddy, 정의는 `~/Dev/oci-ksh-infra/templates/cloud-init-demo.yaml.tftpl`) |
| `sql/setup/*.sql` | 일회성 셋업·마이그레이션 SQL (**시크릿은 자리표시자**, 원본은 `_private/`에 gitignore) |
| `sql/seed/retail_demo/01~05, 09` · `scripts/seed_retail_demo.py` | **유통 시연용 샘플 데이터셋**(PoC 3-B): 테이블 4 + COMMENT → 합성 데이터(재현 가능) → Annotation(정본 `web/src/lib/annotations.ts` RETAIL 세트에서 생성) → 프로필 `RETAIL_DEMO_PROFILE` → 프리셋 10. 09 원복. 로더는 병렬을 끄고 순서대로 돈다 |
| `sql/setup/70_poc_ai_tables.sql` · `71_…_rollback.sql` · `72_poc_prompt_preset_seed.sql` | 고객사 PoC 확장(2026-09-29): 이력·피드백·프리셋 표 3개 + 롤백 + 예시 질문 시드 27건(멱등). 이 DB 에 적용 완료 |
| `sql/setup/51_selectai_adb_setup.sql`<br>`52_..._demo.sql` · `53_..._teardown.sql` | **앱 없이 SQLcl 만으로** Select AI 를 세팅·시연·원복하는 ADB 전용 3종 세트 (2026-09-07). Annotation 목록의 정본은 `web/src/lib/annotations.ts` 이고 51번 §5 는 거기서 생성한 것이다. 옛 `selectAI_설정.sql`·`selectAI_demo.sql` 은 **다른 환경용**이라 보존만 한다 |
| `docs/` | 사람이 읽는 문서 — 아래 "문서 체계" 참조 |

## 문서 체계 (4층)

| 층 | 파일 | 독자 | 로드 | 답하는 질문 |
|---|---|---|---|---|
| L1 | **`CLAUDE.md`** (이 파일) | Claude+사람 | 매 세션 자동 | 이 앱은 무엇이고 어떤 규칙으로 만드나 |
| L2 | **`docs/개발노하우.md`** | Claude | `@import` 자동 | 어떻게 일하나 — 작업 규율·검증·함정 |
| L3 | **`docs/SESSION_HANDOFF.md`** | Claude+사람 | 세션 시작 시 | **지금 상태 / 마지막에 뭘 했나 / 뭐가 미완인가** |
| L4 | `docs/guides/*.md` | 사람 | **앱 「매뉴얼」 탭(`/manual`)** | 어떤 기능이 어디 있고 언제 쓰나 — ⑥ DB성능관리는 `05~09`(처음 시작 · 정기 점검 · 급한 AWR 분석 · 참고-KMS · 이럴 땐, 그림은 `img/perf` 의 표본 화면) |

부속: `docs/README.md`(인덱스) · `docs/design/`(설계 명세) · `docs/ROADMAP.md`(업데이트 계획서)

## API Endpoints 전체 목록

### 공통
- `GET /api/health` — DB 연결 상태, 스키마, DB 버전, 프로필 수, 문서/청크/임베딩 수, ONNX 모델, 벡터 인덱스 상태
- `GET /api/llm/providers` — 사용 가능한 LLM 제공자 목록
- 요청 본문 검사에 걸리면(422) 어느 API 든 `{success: false, error: "입력값이 올바르지 않습니다 — …", detail[]}` (2026-12-25, `main.py`)

- `GET /api/selfcheck?deep=0|1` — 시연 전 점검(읽기 전용) `{success, deep, checked_at, elapsed_ms, summary{ok, warn, fail, skip}, groups[{id, label, items[{id, label, status, value, detail, link, elapsed_ms}]}]}`. 같은 점검이 도는 중이면 그 결과를 함께 받는다. 정본 `app/selfcheck.py`

### ① NL2SQL (Select AI) (`app/routers/nl2sql.py`)
- `POST /api/ask` — Select AI 쿼리 실행 (action: runsql/showsql/narrate/explainsql/showprompt/summarize/chat). `conversation_id` 를 주면 **멀티턴**(`GENERATE(params => conversation_id)`), 응답에 `log_id`(AI_QUERY_LOG) · `conversation_id` · `model`
- `POST /api/conversations` · `DELETE /api/conversations/{id}` — 멀티턴 대화 발급(`CREATE_CONVERSATION`, retention 7일)/삭제. 「새 대화」는 ID 만 버리고 DROP 은 안 한다
- `GET /api/conversations/{id}/prompts` — 그 대화에 쌓인 프롬프트 `{count, prompts[](최근 50건 — 앞부분만), sql_executed}` · `GET /api/nl2sql/recent-queries` — `V$SQL` 의 Select AI 문장 10건(`ENV_` 프로필 것은 뺀다) (2026-12-25)
- `GET/POST /api/nl2sql/presets` · `PUT/DELETE /api/nl2sql/presets/{id}` — 저장 질문 프리셋(AI_PROMPT_PRESET). `profile_name` NULL = 전체, `%SH%` 같은 LIKE 패턴. 정본 `app/presets.py`, 시드 `sql/setup/72`
- `GET /api/nl2sql/feedback/status` · `GET /api/nl2sql/feedback` · `POST /api/nl2sql/feedback` · `DELETE /api/nl2sql/feedback/{id}` — 답변 피드백(PoC 1-B, 2026-09-30). POST 는 `DBMS_CLOUD_AI.FEEDBACK(sql_text 오버로드)` + `AI_FEEDBACK_LOG` 를 한 트랜잭션으로; 같은 이력에 다시 저장 = delete 후 add. **피드백은 실행된 `SELECT AI` 문장에만 붙으므로** 매핑이 없으면 그 자리에서 `SELECT AI showsql <질문>` 을 1회 실행(LLM). 프로필에 `embedding_model` 이 없으면 ORA-20048. 정본 `app/feedback.py`
- `GET /api/nl2sql/fewshot/template` · `POST /api/nl2sql/fewshot/parse`(multipart CSV/JSON/XLSX) · `POST /api/nl2sql/fewshot/validate`(EXPLAIN PLAN) · `POST /api/nl2sql/fewshot/register`(**SSE** event: row|done|error — 행마다 `SELECT AI showsql` 1회 + FEEDBACK positive) · `POST /api/nl2sql/feedback/purge` — Few-shot 일괄 등록(PoC 2-A, 2026-09-30). 정본 `app/fewshot.py`
- `POST /api/nl2sql/accuracy-scenario` — **SSE**(start|step|done|error) 정확도 개선 시나리오(PoC 2-B·2-C): ① `SET_ATTRIBUTE(annotations/comments=false)` → showsql+실행 ② true → showsql+showprompt+실행 ③ ②의 SQL(또는 corrected_sql)을 positive 피드백으로 등록 후 showsql+showprompt+실행 → 속성 복원, 피드백은 `keep_feedback` 아니면 삭제. 화면은 ①→② · ②→③ 프롬프트 diff(2026-12-25 — ① 에도 showprompt). 한 번에 하나만 — 실행 중이면 409. 정본 `app/accuracy.py`
- `POST /api/nl2sql/compare-profiles` — **SSE**(start|step|done|error) 같은 질문을 프로필 2~3개로 순차(showsql + 실행), 이력 source=COMPARE (PoC 3-C). 정본 `app/compare_profiles.py`
- `GET /api/nl2sql/profile-wizard/meta` · `POST /api/profiles/create`(`preview_only` 면 PL/SQL 만) · `DELETE /api/profiles/{name}` — 프로필 생성 도우미(PoC 3-A): 프로바이더 9종·OCI GenAI 리전·크리덴셜 유형 추정·테이블 목록. 정본 `app/profiles.py`
- `GET /api/nl2sql/history` · `/history/summary` · `/history/{id}` — 호출 이력(AI_QUERY_LOG) 표(필터 q·date_from·date_to·profile·action·status·feedback, 페이징)·요약(성공률·평균/최대 elapsed·피드백 비율·프로필별)·상세(+피드백 목록). 읽기 전용, 정본 `app/ai_log.py`. 요약의 프로필별 줄에 `DELETED`(지금 없는 프로필). 피드백 저장 응답에 `call`, 피드백 목록의 줄에 `CALL`, Few-shot 등록의 행 결과에 `call`(실행한 FEEDBACK 호출문)
- `GET /api/profiles` — AI 프로필 목록
- `POST /api/set-profile` — 프로필 설정 + 속성 조회
- `POST /api/apply-annotations` / `POST /api/remove-annotations` — Display Annotation 일괄 적용/제거. 응답 `{applied_count 또는 removed_count, error_count, errors[], statements[](실행한 DDL)}`. 본문 모양 · 식별자 이름이 틀리면 DDL 을 하나도 실행하지 않고 400, 전부 실패하면 500(2026-12-25)
- `POST /api/schema-info` — 프로필의 참조 테이블 스키마 조회(+ 조회 SQL `queries`, 테이블마다 `annotation_error`). `object_list` 가 없는 프로필은 `success: true` 와 `notice`, 속성 조회 실패는 500
- `POST /api/explain-plan` — SQL 실행계획
- `POST /api/execute-sql` — SELECT 문 직접 실행 (**SELECT로 시작하는 문장만 허용 — `WITH` CTE도 거부됨**). `SELECT AI …` 축약구문도 받는다 — `profile_name` 을 주면 **같은 커넥션에서 `SET_PROFILE` 후 실행**(없으면 ORA-00923)
- `POST /api/env-info` — Select AI 환경 확인 3종 (`kind`: profile/acl/credential). 조회 SQL 정본은 `app/select_ai.py` 의 `ENV_QUERIES`. DB 가 없으면 503

### 매뉴얼 · 장표 (`app/routes.py`)
- `GET /api/guide/docs` · `GET /api/guide/docs/{key}` — 화이트리스트 문서 목록/원문 (`docs/guides/*.md` + 현황 문서). 목록 항목마다 `file`(파일 번호 — 문서 속 `05_….md` 링크를 key 로), 원문에 `images`(`img/…` 그림마다 [너비, 높이] — webp · png 머리만 읽는다)
- `GET /api/guide/features` — 기능 지도 (정본 `app/feature_registry.py`; 항목마다 `slides` 꼬리표 목록)
- `GET /api/guide/slides` — 장표 카탈로그: 덱(`mode: images|pdf`, `tags` 꼬리표→쪽, `page_tags`) + `anchors`(레지스트리 꼬리표를 deck/page 로 푼 것) + `unresolved`. 파일은 `/slides/src/<deck>.pdf` · `/slides/out/<deck>/001.webp` 정적 마운트

### ② AI Vector Search (`app/routers/vector.py`)
- `POST /api/vector/upload` — PDF 업로드 (SSE 스트리밍 진행률). 폼 필드 `chunker` = `python`(기본, 앱이 자른다) | `db`(`UTL_TO_CHUNKS`) | `clause`(조항 단위 — 규정 문서, 2026-12-23. 조항 번호가 없는 PDF 면 앱의 기본 방법으로 자르고 단계 설명에 까닭을 적는다). progress 이벤트 `{current, total, percent, embedded, failed}` — 된 것과 안 된 것을 따로
- `POST /api/vector/search` {query, mode: vector|keyword|hybrid|hvi|compare, top_k(1~20), provider, **rewrite**, **rerank**, **doc_id**} — 검색 + RAG 답변. `rewrite` = LLM 이 질문을 문서 말투로 바꿔 쓰고 원래 질문과 둘로 찾아 순위 융합(조각마다 `found_by`), `rerank` = 후보(top_k 의 두 배, 10~20)를 LLM 이 다시 고름(조각마다 `rank_before`, compare 에서는 안 한다), `doc_id` = 그 문서의 조각만. 응답에 `query_used` · `doc_id` · `timing{rewrite_ms, search_ms, rerank_ms, answer_ms}` · `rewrite{original, rewritten, elapsed_ms, merged, error?}` · `rerank{candidates, picked, filled, elapsed_ms, error?}` · `cited[]`(답이 근거로 적은 조각 번호 — 1부터, `chunks` 순서). 재정렬 · 답변은 **원래 질문**으로 한다
- `GET /api/vector/cards` · `POST /api/vector/cards` · `PUT /api/vector/cards/{id}` · `DELETE /api/vector/cards/{id}` — **시연 카드**(2026-12-10). 목록 `{cards[{id, title, question, note, mode, rewrite, rerank, pin_doc, doc_pattern, sort_order, doc_id, doc_name, available}], ready}` — `available` = 패턴이 없거나 맞는 문서가 올라와 있다. 표가 없는 DB 는 `ready: false` 와 까닭(빈 목록). 쓰기는 {title, question, note, mode, rewrite, rerank, doc_pattern, pin_doc, sort_order}, 틀리면 400 `{errors[]}`(한 번에 전부), 없는 카드는 404. 정본 `app/vector_cards.py`
- `GET /api/vector/documents` · `DELETE /api/vector/documents/{doc_id}` — 문서 목록/삭제. 목록의 문서마다 `linked{rules[], card_ids[]}`(연결된 내규 · 파일 이름 패턴이 맞는 시연 카드 — 확인하지 못했으면 null)
- **삭제 거부**(2026-12-25) — `DELETE /api/vector/documents/{doc_id}` 와 `POST /api/vector/drop-tables` 는 라이브 데모의 내규(`DI_DOC.vec_doc_id`)와 연결된 문서가 있거나 연결을 확인하지 못하면 **409** `{success:false, error, linked{rules[], spaces[]}}`(확인 실패면 `linked: null`). 푸는 방법은 `error` 에 있다 — `scripts/di_vector.py <문서 세트> --drop`(그 세트가 연결한 문서를 삭제하고 연결을 해제). 시연 카드만 걸린 문서는 삭제된다, `DI_DOC` 테이블이 없는 DB 는 연결 없음. 확인과 삭제는 같은 접속(`delete_unlinked_document`)
- `GET /api/vector/index-info` — 벡터 인덱스 메타데이터(조회 실패는 `index_error`)
- 실패는 `success: false` 와 400 · 409(`visualize`) · 500 — `success: true` 에 `error` 를 싣지 않는다(2026-12-25). `table-data` 는 `DOC_CHUNKS`·`DOCUMENTS` 만, 500건까지. 업로드가 끊기거나 실패한 문서는 `status='error'`
- `POST /api/vector/embedding-info` — 임베딩 과정 정보
- `POST /api/vector/drop-tables` · `POST /api/vector/create-tables` — Vector Store 테이블 삭제/생성
- `POST /api/vector/table-definition` · `table-data` · `table-indexes` — 테이블 정의/데이터/인덱스 조회
- `GET /api/vector/recent-queries` — V$SQL 최근 벡터 쿼리
- `POST /api/vector/explain-plan` — 벡터 검색 실행계획 (before/after 두 계획)
- `GET /api/vector/hybrid-index` · `POST /api/vector/hybrid-index/create` · `GET /api/vector/hybrid-index/internals` — Hybrid Vector Index 상태 / 생성(CONTEXT 인덱스 대체) / 내부 표본(테이블·상위 토큰·조각)
- `POST /api/vector/visualize` — 벡터 시각화 데이터

### 임베딩 & ONNX 관리 (`app/routers/vector.py`)
- `GET /api/vector/embedding-config` · `POST /api/vector/embedding-config` — 임베딩 소스/모델 조회·변경(모르는 소스 · 규칙에 안 맞는 모델 이름은 400 — ONNX 적재 · 삭제 · 테스트 · 상세도 같은 검사)
- `GET /api/vector/onnx-models` — DB 내 ONNX 모델 목록
- `POST /api/vector/onnx-models/upload` · `load-cloud` — ONNX 파일 업로드 / OML Cloud 로드
- `DELETE /api/vector/onnx-models/{model_name}` — 삭제
- `POST /api/vector/onnx-models/test` — 테스트 임베딩 (차원·소요시간 반환)
- `GET /api/vector/onnx-models/{model_name}/detail` — 상세

### ③ Property Graph — OCI 환경 (`app/routers/envgraph.py`, 2026-11-28)
공통 파라미터: `source=sample|real`(기본 sample) · `mask`(생략하면 실제 환경은 가림, 샘플은 안 가림. `ENV_MASK=lock` 이면 실제 환경은 항상 가림). 노드 id = OCID 의 SHA1 앞 12자 또는 `p:<프로젝트 키>`
- `GET /api/env/meta` — 출처별 사용 가능 여부(실제 환경은 `ENV_SCHEMA` + 읽기 권한이 있어야) · 가림 설정
- `GET /api/env/overview` — 마지막 수집 · 합계(켜짐 VM/DB · 수작업 · 자동 생성) · 프로젝트별 · 관계 종류별 · 점검 결과 · 지난 수집 대비 변경
- `GET /api/env/resources` — 리소스 전체(태그 Purpose·AutoStop·ExpiryDate·Owner, 누락, details, 점검 규칙). 필터는 화면에서
- `GET /api/env/graph/seed` — 시작 화면(프로젝트 노드) · `POST /api/env/graph/expand` {id, include_system, include_compartment} — 이웃 + `sql_executed`·`binds`
- `POST /api/env/graph/impact` {id, hops 1~3, direction in|out} — 영향 범위(길이 한정 경로 `->{1,N}`, 거리 = `COUNT(e.rel_type)` 의 최소) · `GET /api/env/graph/full` — 전체
- `GET /api/env/pgq/queries`(예시마다 두 문장 `sql` · `pgq` 도 준다) · `POST /api/env/pgq/compare` {query_index} 또는 {custom{sql, pgq}, source, mask} — JOIN vs SQL/PGQ (응답은 `sql_*`/`pgq_*` 평면 구조 + 양쪽 실행계획 `sql_plan`·`pgq_plan`, 없는 번호는 400). `custom`(직접 입력, 2026-12-25) = 채운 쪽만 실행: SELECT · WITH 한 문장 · ENV_ 테이블과 `ENV_GRAPH` 만 · 읽기 전용 · 60초 · 200건 · 8,000자, 가림 상태면 값을 자르거나 바꾸는 구문 거부, 하나라도 거부되면 둘 다 실행하지 않고 400. 응답에 `custom: true` · `{sql|pgq}_truncated`
- `GET /api/env/pgq/graph` — 그래프 정의(DDL)·존재 여부(확인 실패의 사유는 `reason`) · `POST /api/env/pgq/graph/create` · `/drop` — **샘플 그래프만**(정의만 만들고 지운다)
- `GET /api/env/changes` — 변경 이력(2026-11-30): 회차 표(신규·변경·삭제 건수) + 항목(바뀐 항목의 전·후, 지금 있는 리소스만 `node_id`). 가림은 항목 이름·값까지
- `GET /api/env/ask/meta` · `POST /api/env/ask/setup` {source, recreate} · `POST /api/env/ask` {source, mode: pgq|sql, question, mask, use_hint} — 자연어 질문(2026-11-30): 질문용 프로필 유무·안내문·예시(이름은 데이터에서 고른다) / 프로필 만들기 / showsql → 거름(`check_sql`) → 앱이 실행(200행)·가림. 이력은 AI_QUERY_LOG `source=ENV`(질문만, 안내문은 빼고). 정본 `app/envask.py`
- `GET /api/env/recent-queries` {scope: graph(기본, ENV_GRAPH) | all(ENV_ 표·그래프 전부 — ⑤ OCI 환경 모니터링)} — V$SQL 최근 쿼리
- 2026-12-25 — overview · resources · changes 에 `queries[{label, sql}]`, resources · changes · graph/full 에 `limit` · `truncated`(3,000 · 2,000 · 3,000). 그래프 만들기 · 지우기와 recent-queries 의 실패는 500
- **⑤ 생산성 › OCI 환경 모니터링도 같은 API 를 쓴다** — overview · resources · changes · ask(mode=sql). ③ 은 graph/* · pgq/* · ask(mode=pgq)

### ③ Graph › Property Graph 예제 (`app/routers/pgx.py`, 2026-12-25)
공통 `set=social|bank|course`(기본 social) · `test`(통합 테스트 전용 `PYTEST_GX_*`). 실패는 `{success:false, error}` — 400(모르는 세트 · 없는 예제 · 잘못된 id) · 409(다른 생성 · 삭제 실행 중) · 503 · 500
- `GET /api/pgx/meta` — `busy` · `sets[{id, label, desc, hidden, graph_name, exists, stale, reason, counts, seed, tables[], kinds, queries(수), ddl, statements[], view(3d|2d), ask(질문이 있는 세트인가)}]`
- `POST /api/pgx/setup` {set} — **SSE**(step · done · error): 있으면 삭제 → 테이블 → 데이터 → 그래프 정의 · `POST /api/pgx/drop` {set} — 그 세트의 그래프 · 테이블 · 질문용 프로필만 `{dropped[], message}`
- `GET /api/pgx/graph` — `nodes[{id, label, kind, props}]` · `edges[{id, s, t, kind, props}]` · `kinds` · `sql` · `POST /api/pgx/expand` {set, id} — 이웃 한 단계 + `sql_executed` · `binds`
- `GET /api/pgx/queries` — `queries[{index, key, title, question, what, expect, hops, pgq, sql}]`(예제가 없어도) · `GET /api/pgx/recent-queries` — `V$SQL` 의 그 세트 그래프 문장 10건
- `POST /api/pgx/run` {set, index} — 결과 + `highlight{nodes[], edges[]}` · `POST /api/pgx/compare` {set, query_index} — `/api/env/pgq/compare` 와 같은 평면 모양(+ 실행계획)
- 질문(`app/pgxask.py`, social · bank 만 — course 는 400. 응답의 키는 `/api/env/ask*` 의 mode=pgq 와 같고 `source` · `masked` 대신 `set`): `GET /api/pgx/ask/meta?set=` — `profiles[{mode: pgq, name, exists, status}]` · `ready` · `graph{name, exists}` · `base_profile` · `model` · `hints{pgq}` · `examples[{mode, key, q, expect}]` · `max_rows` · `POST /api/pgx/ask/setup` {set, recreate} — 프로필 생성(예제가 없으면 400) · `POST /api/pgx/ask` {set, question, use_hint} — `stage: generate|check|run|done`

### ③ Graph › RDF (`app/routers/rdf.py`, 2026-12-17)
공통 파라미터 `set`(그래프 묶음 — 지금은 `sample` 하나, `pytest` 는 테스트 전용). 값 하나 = `{v, short, kind: uri|literal|bnode|none, lang}`(`short` = `:intB_c12` · `rdfs:label`)
- `GET /api/rdf/meta` — `{network, graph, triples, inferred[{rulebase, name, exists, status, triples}], ready, java, sparql_ready, statements[{key, label, note, sql}], sample_triples, network_name, graph_name, namespace}`
- `GET /api/rdf/examples` — `{infer[{index, title, rule, rulebase, what, sparql}], sparql[{title, rulebase, sparql}], prefix, rulebases, row_limit}`
- `GET /api/rdf/triples` {source: asserted|RDFS|OWLPRIME, q, pred, vocab, page, size(200까지)} — `{total, rows[{s, p, o}], predicates[{p, short, n}], sql, elapsed_ms}`. 추론 쪽은 기본으로 우리 이름 공간의 주어만(`vocab=true` 면 rdf · rdfs · owl 낱말 자체에 대한 줄까지). 그래프가 없으면 400
- `POST /api/rdf/infer/compare` {index} — `{plain, inferred, added, rule, rulebase, what, sparql}`, 양쪽 = `{ok, sql, columns, rows[[값]], count, elapsed_ms, error?, hint?}`, 추론 쪽에서 더 나온 줄의 값에 `new: true`
- `POST /api/rdf/sparql` {query, rulebase: ""|RDFS|OWLPRIME, translate} — 같은 모양 + `translated_sql`(`SEM_APIS.SPARQL_TO_SQL`). SELECT · ASK 만(아니면 400), 200줄까지. SPARQL 이 틀린 것은 200 에 `ok: false` 와 ORA 오류
- `GET /api/rdf/graph` {set, rulebase: ""|RDFS|OWLPRIME} — 그래프 탐색의 재료(2026-12-25): `{set, rulebase, nodes[{id, short, label, kind: class|property|resource, types[], literals[{p, v, lang, inferred}]}], edges[{s, p, o, p_short, inferred, rulebase}], truncated, edge_limit(500), counts{asserted, inferred}, sql, binds, elapsed_ms}`. 규칙을 주면 원본에 없는 추론만 `inferred`. 어휘 줄 제외(트리플 표와 같다). 모르는 규칙 · 그래프 없음은 400
- `GET /api/rdf/recent-queries` — `V$SQL` 의 RDF 문장 10건 `{columns, data, row_count, sql_executed}`(2026-12-25). `/sparql` · `/infer/compare` 의 SPARQL 은 60초에서 끊는다
- `POST /api/rdf/sample/create` {set} — **SSE**(event: step|done|error): 네트워크(없으면) → 그래프(있으면 지우고) → 트리플 → 추론 RDFS → OWLPRIME · `POST /api/rdf/sample/drop` {set} — 추론 둘과 그래프(네트워크는 남긴다)

### ④ JSON Relational Duality (`app/routers/duality.py`)
성공은 `{success: true, …}`, 실패는 `{success: false, error, sql_executed?}` — 400(모르는 `view_name` · 입력 · 그 밖의 ORA) · 404 · 409(`ORA-42699` 옛 ETag · `ORA-00001` · 실행 중) · 500 · 503
- `POST /api/duality/create-views` · `POST /api/duality/drop-views` — 데모 테이블 둘(없으면 생성 · SALES 시드)과 뷰 셋 생성(여러 번 불러도 같다) / 뷰 셋과 그 테이블 둘 삭제(`CUSTOMERS`·`PRODUCTS` 는 그대로)
- `POST /api/duality/reseed` — 주문 데이터 초기화(데모 테이블 둘만 비우고 다시 시드, 테이블이 없으면 409)
- `GET /api/duality/views` — View 목록 · `GET /api/duality/structure?view_name=`(기본 `ORDERS_DV`) — `tables` · `links` · `columns`(JSON 키와 컬럼 · PK · ETag 대상) · `json_schema` · `ddl` · `sql_executed`, 뷰가 없으면 404
- `POST /api/duality/compare` {view_name, limit(1~50, 기본 5)} — 관계형 SQL JOIN vs Duality JSON. `relational_sql` · `relational_tables` · `relational_columns` · `relational_data` · `relational_rows` · `json_sql` · `json_data` · `document_count` · 양쪽 소요 시간, 한쪽 실패는 `relational_error`/`json_error`
- `POST /api/duality/docs` · `/doc` · `/doc/update` — 문서 목록/조회/수정 · `POST /api/duality/doc/insert` · `/doc/delete` — 추가/삭제(`ORDERS_DV` 만, 그 밖은 400). 쓰기 셋의 응답 `changes[{table, pk, kind: updated|inserted|deleted, column, before, after}]` · `sql_executed` · `document` · `new_etag`
- `POST /api/duality/etag-simulation` {view_name} — **SSE**(step · done · error) 세션 둘을 실제로 열어 5단계(A 읽기 · B 읽기 · A 수정 · B 의 옛 ETag → ORA-42699 · 원복). 화면이 끊겨도 원복까지 돈다, 실행 중이면 409
- `GET /api/duality/recent-queries` — V$SQL 최근 쿼리

### ⑤ 개발생산성 향상 (`app/routers/productivity.py`)
- `POST /api/productivity/lockfree` {balance(500), a(200), b(100), c(300) — 1 이상} — **SSE**(step, done {steps, summary{journal, reservable_b_ms, plain_b_ms, c_rejected, final_balance}}, error) Lock-Free Reservations 시뮬레이션. 범위 밖 422, 다른 시뮬레이션 실행 중 409
- `POST /api/productivity/priority-tx` {hold_s(3, 2~10)} — **SSE** Priority Transactions 시뮬레이션. summary{target_s(대기 목표 — 미설정이면 null), armed, auto_rollback, high_waited_ms}
- `GET /api/productivity/recent-queries` — V$SQL 최근 쿼리

### ⑦ 라이브 데모 (`app/routers/live.py`, 2026-12-17 · 문서 변경 영향도 분석 2026-12-24)
- `GET /api/live/demos` — `{demos[{key, label, kind: docimpact|agent, space, note, sort_order, graph(그 문서 세트의 그래프 상태, 없으면 빈 글)}], ready, reason?}`. `LIVE_DEMO` 의 숨기지 않은 줄(모르는 kind 는 뺀다). 표가 없거나 · 비었거나 · DB 에 닿지 않으면 코드의 기본 목록과 `ready: false` · 까닭. 정본 `app/live.py`
- 아래는 모두 `/api/live/spaces/{space}`(= `LIVE_DEMO.space_key`) 밑이다. 없는 문서 세트를 비롯해 화면에 그대로 보일 오류는 400 `{error}`(SSE 는 `error` 이벤트)
- `GET` 세트 자신 — `{space, graph{status, built_at, note, running_for, llm}, ready, reason, cautions[], revisions[], cards[](개정된 외부 조항 — `revisions` · `aspects`(변경의 성격) · 행마다 `heads[{type, text}]` 변경 한 줄 제목), questions[{type, text}](예시, 유형별), methods{}, truth(정답표가 있나), vectors(② 에 올라간 내규 수), articles, runs{impact, advice}(마지막 실행)}`
- `POST /ask` {question} — 질의 분석 `{question, kind, kind_label, cards[], docs[{code, title}](질문이 이름을 든 내규), ms, error}` (LLM 4~5회를 한꺼번에, 1~2초. 서버를 다시 띄웠거나 그래프가 바뀐 뒤의 첫 질문은 개정 요지를 만드느라 10초 안팎 — 첫 화면이 미리 시작한다. 자연어와 벡터 방식의 `/compare` 도 같은 요지를 쓴다)
- `POST /compare` {question, method: nlp|vector|ontology, cards[], kind, docs[](대상 내규 — 비우면 전체), near_run?} — **SSE**(step {card, key, label, status, detail, how, gist?(개정 요지), query?, terms?, result?, picks?, ms} | done | error). 결과를 저장하고 `done` 에 답 전부(`answers[{picks, near, found, steps, text, score?}]` — 개정 조항마다 하나, `text` · `table`(온톨로지 방식의 답 글), `run_id`, `status: OK|PARTIAL|ERROR`)
- `GET /runs?kind=` · `GET /runs/{id}` · `PUT /runs/{id}/pin` {on} — 실행 이력(저장된 결과 다시 열기 · 고정)
- `GET /impact`(마지막 결과) · `POST /impact` {revisions[]} — 영향 분석 실행 `{run, view, outdated(그 뒤 그래프가 바뀌었나), advice, advice_run}`(1~10초, LLM 없음) · `POST /advice` {nodes[] — 비우면 정비 대상 전부} — **SSE** 개정안 생성(step {todo[]} 다음 {node, name, state} | done) · `GET /report` — 보고서 Markdown 첨부
- `GET /docs` · `GET /docs/{code}` · `GET /clause/{node}` — 문서 목록 · 조 목록 · 조항 상세
- `GET /ontology` — 온톨로지 모델(클래스 · 프로퍼티(주어 · 목적어 · 정의 · 층별 건수) · 속성 사슬 · 공리) · `GET /graph` — 그래프 상태 · 층별 트리플 수 · 생성 문장 · SPARQL 예시 · `GET /graph/triples` {layer, q, pred, page, size} · `POST /graph/sparql` {query} — SELECT · ASK 만, 200건까지(둘 다 `names{내부 이름: 조항 이름}`) · `GET /graph/infer` · `POST /graph/infer` {index} — 추론 전후 비교(예시 넷. 한쪽 = `{ok, columns, rows, new[], count, added, sql, elapsed_ms, limited}`) · `POST /graph/sync` {rebuild} — **SSE** 테이블 → 그래프 동기화(바뀐 것이 없으면 몇 초, 다시 만들면 3분 안팎)

### ⑦ 라이브 데모 › AI Agent = Select AI Agent (`app/routers/agent.py`)
- `GET /api/agent/definitions` — 팀·에이전트·태스크·툴 + 속성 JSON
- `POST /api/agent/demo-team` {base_profile, test} · `DELETE /api/agent/demo-team?test=` — 샘플 팀(SQL 툴 → 에이전트 → 태스크 → 팀 sequential). 고른 프로필(기본 `OCI_SH_PROFILE`)을 툴·에이전트가 그대로 쓴다 — OCI 프로필로 RUN_TEAM 5초 안팎(2026-11-28 ~ 12-07 짧은 질문 60번, 가운데 5.0초 · 최대 11.4초). **둘 다 `DROP_TEAM(force)` 로 시작해 그 팀의 Agent History 를 지운다**(2026-12-07 실측). `test: true`(지우기는 `?test=true`)면 통합 테스트 전용 한 벌 `PYTEST_*` — 테스트는 이것만 만들고 · 돌리고 · 지운다(Mac 과 운영이 같은 DB 라 샘플 팀을 다시 만드는 테스트가 운영 화면의 이력을 지우고 있었다, 2026-12-07). OpenAI 호환 엔드포인트 프로필은 마지막 호출이 HTTP 400
- `POST /api/agent/run` {team_name, prompt, conversation_id?} — `RUN_TEAM` → 답 · team_exec_id · tasks · tools(Thinking) · sql · log_id · conversation_id
- `GET /api/agent/history` · `/history/{exec_id}` — `USER_AI_AGENT_TEAM_HISTORY` ⋈ `AI_QUERY_LOG.exec_id` ⋈ 피드백

### ⑥ DB성능관리 › 1.분석 — 자료 넣기 (`app/routers/perf.py`, 2026-12-03 · 여러 파일 2026-12-04)
- `GET /api/perf/meta` — `upload_enabled`(= `PERF_UPLOAD=on`) · `max_mb`(csv.zip) · `max_upload_mb`(그 밖의 zip) · `max_files` · `max_reports` · 자료 종류별 읽기 기준과 검증 상태(`parser_basis`·`verified_note` = csv.zip, `awr_basis`·`awr_verified_note` = AWR 리포트, `sar_basis`·`sar_verified_note` = sar.sh, `exachk_basis`·`exachk_verified_note` = EXAchk, `exa_verified_note` = AWR 리포트의 Exadata 구역)
- `GET /api/perf/bundle/sample?kind=csv|awr|hc|sar|exachk|urgent` — 합성 표본의 화면 정의(올리기가 꺼진 서버에서도 열린다, 한 번 만들어 둔다). csv(기본) = AWR 수집 결과, awr = AWR 리포트 47장, hc = 정기 점검 한 벌(AWR 47장 · sar.sh 3일 · EXAchk), sar · exachk = 하나씩, urgent = 급한 AWR 분석(정상 · 문제 구간 폴더 둘, 8장). 모르는 값은 400. 응답 `{success, filename, sample:true, elapsed_ms, view}`
- `POST /api/perf/bundle` — multipart `file`(하나) 또는 `files`(여러 개, 1,000개까지) → 같은 모양. 종류는 서버가 알아본다(`app/perf_intake.py`): zip 안 `csv/db/…` = AWR 수집 결과 · `.html` 들(또는 그 zip) = AWR 리포트 여러 장 · sar.sh 로그(`.log` · `.txt` — 내용으로 알아본다) · EXAchk 결과(zip 또는 `upload/` 의 JSON) — 섞어 넣으면 한 화면(`meta.kind = hc`). 폼 필드 `ignored`(여러 번) = 브라우저가 확장자로 걸러 보내지 않은 파일 이름 — 「걸러 낸 것」 에 적는다. 꺼져 있으면 **403**, 받지 않는 확장자 · zip 이 아님 · 알아볼 자료가 없음(외부 분석 프로그램의 CSV 만 넣은 경우 포함 — 아직 읽지 않는다고 답한다)은 400. `view = {meta, screens[]}` · `meta.kind = csvzip|awrhtml|sar|exachk|hc`(awrhtml 은 `reports`·`skipped`·`interval_min`·`peak`, sar · exachk · hc 는 `title` · `parts[{kind, label}]` · `skipped`) · `screens[] = {id, label, pickers[], panels[], part?}` · 패널 `type: stats|kv|table|line|bar|text` + `src`(근거) + `tags`(고르기에 걸리는 값) + `role`(summary · notes) — stats 는 `title` 이 붙기도 한다(개요의 자료마다 한 줄). 정본 `app/perf_bundle.py`(csv.zip) · `app/perf_awrset.py`(AWR 리포트) · `app/perf_sar.py` · `app/perf_exachk.py` · 합치기 `app/perf_intake.py`. AWR 리포트가 든 결과에는 `view.compare_input`(두 구간 비교 재료 — 시간 자리가 둘 이상일 때)이 붙고, 화면 목록에 `compare` 가 개요 뒤에 온다. `view.findings` = 2.진단결과(2026-12-05, csv.zip 에는 없다) — `{rules[], narrow|null, exachk[]|null, suggest: rules|narrow, note}`, 항목 = `{id, rule, area, name, verdict: bad|warn|ok|na, title, facts[[k,v]], table?, criterion{measure, unit, basis, status, note, lines[{level, label, op, value, source, status}]}, needs, advice, link{screen?, picks?}, why?(na), step? · step_label?(좁히기)}`, narrow = `{a, b, a_label, b_label, how, why, steps[{no, label}], items[]}`, EXAchk 고르기 = `{id, name, status, target, where, message, action, suggest_pick, suggest_sev}`. 정본 `app/perf_rules.py`
- `POST /api/perf/compare` {sample: 표본 이름 | input: compare_input, a: [첫 자리, 끝 자리], b} → `{success, screen, narrow}`(narrow = 같은 구간의 2.진단결과 좁히기. screen = id `compare` 화면 하나 — `screen.compare` = 시간 자리 라벨 · 고른 구간 · 기본 구간과 그 까닭). a = 정상 구간, b = 문제 구간, 비우면 기본 구간. `input` 은 `PERF_UPLOAD=on` 일 때만(아니면 403), 64MB 넘으면 413, 모양이 틀리거나 · 구간이 자료 밖이거나 · 그 표본에 비교가 없으면 400. 정본 `app/perf_awrcmp.py`

### ⑥ DB성능관리 › 3.보고서 (`app/routers/perf.py`, 2026-12-06)
- `POST /api/perf/report` {sample: 표본 이름 | view: 화면 정의, a?, b?, decisions: {id: adopt|reject}, manual: [직접 추가], exachk: {id: {pick, sev, online}}, options: {type: hc|urgent, include: adopted|pending, alias, aliases{이름: 별칭}, extra[[말, 바꿀 말]], sql_text, title, memo, date}} → `{success, title, type, date, md, html, charts[{file, title}], names[{name, kind, kind_label, alias, default, count}], leftover[{name, kind_label, count, where[]}], counts, elapsed_ms}`. `?format=zip` 이면 `보고서.md` · `보고서.html` · `charts/*.svg` 를 묶은 zip(`filename*=UTF-8''…`). 표본은 어디서나(a · b 를 주면 그 두 구간으로 — 만들어 둔 표본은 고치지 않는다), `view` 는 `PERF_UPLOAD=on` 일 때만(아니면 403), 64MB 넘으면 413, 모르는 표본 · csv.zip · 모양이 틀린 화면 정의 · JSON 아님은 400. 서버는 만든 보고서를 남기지 않는다. 정본 `app/perf_report.py`

### ⑥ DB성능관리 › 참고-KMS › 판정 기준 (`app/routers/perf.py`, 2026-12-06)
- `GET /api/perf/criteria` — `{connected, editable, reason, file, rev, exists, updated, origins[], statuses[], rules[{rule, name, area, measure, unit, names[], code, override?, effective, changed, fixed, kms_only, …}], refs[], counts{rules, changed, overridden, no_lines, refs, by_origin, by_status}, problems[]}`. 라이브러리가 없거나 이 컴퓨터에서 온 요청이 아니면 코드의 기준만(`connected: false`, 읽기만)
- `PUT /api/perf/criteria/rule/{rule}` {entry: {lines[], basis, memo, see[], advice, report_advice} 또는 null(코드의 기본으로), base(=rev), force} → `{rev, changed}` · `PUT /api/perf/criteria/refs` {refs[], base, force} → `{rev, changed}` — `KMS_DIR` + 이 컴퓨터의 화면에서 온 요청만(아니면 403), 틀리면 400 `{errors[]}`(한 번에 전부), 연 뒤에 파일이 바뀌었으면 409 `{conflict: true}`, 파일이 깨져 있으면 409. 정본 `app/perf_criteria.py`
- 이 컴퓨터에서 온 `/bundle` · `/bundle/sample` · `/compare` · `/report` 는 이 기준으로 판정한다 — `findings.criteria = {rev, kms, changed[]}`, 항목마다 `kms[{code, title}]` · `criterion.changed` · `criterion.memo` · 선마다 `origin`

### ⑥ DB성능관리 › 참고-KMS = 지식 라이브러리 (`app/routers/perf.py`, 2026-12-04)
- `GET /api/perf/kms` — 색인 `{connected, sample, editable, title, summary{entries, terms, topics, drafts, updated}, topics[{code, name, desc, count, children[]}], kinds[{name, count}], entries[머리말(+draft) — 본문 없음, 주제 트리 순서], terms[+rev], problems[]}`. `editable` = 이 요청이 쓰기를 할 수 있나(표본이 아니고 이 컴퓨터의 화면). 콘텐츠 폴더(`KMS_DIR/library`)가 없으면 `{connected:false, reason}`. `?sample=1` = 표본(어느 서버에서나). **실제 라이브러리는 이 컴퓨터에서 온 요청에만** 준다 — 프록시를 거친 요청(`X-Forwarded-For`)에는 연결되지 않은 것으로 답한다
- `GET /api/perf/kms/search?q=` — 본문까지 찾기(띄어 쓰면 AND, 80건까지) `{q, entries[+where, snippet], total, terms[]}`
- `GET /api/perf/kms/entry/{code}` — 항목 한 건(머리말 + `body` Markdown + `related[]` + `terms[]` + `rev` · `own_related` · `linked_from` · `term_refs`). 없는 코드 · 경로 탈출은 404. 정본 `app/perf_kms.py`
- **쓰기 7개**(2026-12-04, `KMS_DIR` + 이 컴퓨터의 화면에서 온 요청만 — 아니면 403):
  `POST /api/perf/kms/entry` {title, kind, topic, summary, tags[], basis, needs, related[], body, draft} → `{code, rev}` (틀리면 400 `{errors[]}` — 한 번에 전부) ·
  `PUT /api/perf/kms/entry/{code}` {… + base(=rev), force} → `{code, rev, changed}` (연 뒤에 바뀌었으면 409 `{conflict: true}`) ·
  `DELETE /api/perf/kms/entry/{code}?base=&force=` → `{code, unlinked, terms_unlinked}` ·
  `POST /api/perf/kms/term` {term, aliases[], def, topic, see[]} → `{term, file, rev}` · `PUT /api/perf/kms/term` {+ original, base, force} → `{term, rev, changed}` · `DELETE /api/perf/kms/term?term=&base=` ·
  `POST /api/perf/kms/check-sql` {body} → `{checked, reason, blocks[{no, head, check, status: ok|fail|skip|unchecked, error?}], ok, fail, skip, unchecked}` — SELECT · WITH 만 parse(실행 안 함), DB 에 닿지 않으면 `checked: false` 와 까닭

### ⑥ DB성능관리 › 1.분석 — LLM 리포트 분석(시연용) (`app/routers/awr.py`)
- `POST /api/awr/analyze` — AWR HTML 업로드 + LLM 분석 (**JSON 1회 응답, 30~120초** — SSE 아님. 2026-09-05 정정)
- `POST /api/awr/followup` — 후속 질문
- `GET /api/awr/source/{session_id}` — AWR 원본 HTML 반환(응답 헤더 CSP `sandbox` · `nosniff`, 2026-12-25). 세션은 메모리에 20개까지(넘으면 오래된 것부터), 올리기 20MB 까지

## Vector Search 상세

### 검색 모드 5가지
1. **의미 검색 (vector)**: `VECTOR_DISTANCE(embedding, (SELECT VECTOR_EMBEDDING(model USING :q AS data) FROM dual), COSINE)` — 코사인 유사도.
   **`ORDER BY distance FETCH APPROX FIRST :k`, `WHERE embedding IS NOT NULL` 없이** — 2026-09-08 실측: 이 술어가 붙으면 HNSW 인덱스를 안 탄다(아래 Critical Notes)
2. **키워드 검색 (keyword)**: `CONTAINS(chunk_text, :q, 1)` + `SCORE(1)` (Oracle Text). 인덱스 없거나 실패 시 `LIKE` 폴백
3. **수동 하이브리드 (hybrid)**: 단일 SQL에서 CONTAINS + VECTOR_DISTANCE 를 앱이 가중합 — 23ai 어디서나 되는 방식.
   `hybrid_score = 0.7 × vector_similarity + 0.3 × keyword_score/100`.
   SCORE는 WHERE에 CONTAINS가 있어야 쓸 수 있는데 WHERE에 두면 키워드 미매칭 청크가 걸러지므로,
   **CONTAINS를 LEFT JOIN 서브쿼리로 분리하고 `NVL(k.kw_score, 0)`으로 0을 채운다.**
4. **Hybrid Vector Index (hvi, 26ai)**: `CREATE HYBRID VECTOR INDEX doc_chunks_hvi ON doc_chunks(chunk_text) PARAMETERS('MODEL … LEXER …')` 하나가
   청킹·임베딩·텍스트 인덱스·벡터 인덱스를 스스로 만들고, `DBMS_HYBRID_VECTOR.SEARCH(JSON(…))` 가 융합 점수(score·vector_score·text_score)를 돌려준다.
   채점은 **순위 융합 `search_scorer: rrf`**(2026-12-09 — 기본 RSF 는 요청 개수에 따라 위쪽 순위가 바뀌었다). 문서 조건을 줄 자리가 없어 문서 고르기는 200개를 받아 앱이 거른다.
   **같은 컬럼의 CONTEXT 인덱스를 대체**한다(ORA-29880) — 하이브리드 인덱스가 CONTAINS 도 서빙한다. `sql/setup/60_hybrid_vector_index.sql`
5. **비교 모드 (compare)**: 키워드/벡터 검색 동시 실행, UI에서 좌우 비교 (RAG 미생성)

### 검색에 얹는 것 셋 (2026-12-09, `docs/design/08`) — 스위치 둘(기본 끔)과 문서 고르기
화면 이름은 2026-12-25 부터 「질의 재작성」 이다(아래의 「질문 다듬기」 · 「다듬은 질문」 이 그것).
- **질문 다듬기**(`rewrite`): LLM 이 질문을 문서에 쓰였을 법한 말로 한 문장으로 바꿔 쓴다(`REWRITE_PROMPT`). **다듬은 질문만으로 찾지 않는다** — 원래 질문과 한 번씩 찾아 순위 융합(`merge_ranked`, RRF)으로 합친다.
  다듬은 질문만 쓰면 LLM 이 문장을 어떻게 바꾸느냐에 따라 원래 질문이 찾던 것을 잃는다(19문항 3위 안, 같은 프롬프트의 두 답: 12 · 15 → 합치면 15 · 14).
- **재정렬**(`rerank`): 검색이 가져온 후보 10~20개(조각마다 700자)를 LLM 이 질문에 맞는 순서로 다시 고른다. 번호를 못 지키면 검색 순서 그대로, 덜 고르면 검색 순서로 채운다.
- **문서 고르기**(`doc_id`): 네 방식 모두. 의미 검색은 `WHERE doc_id = :id` 가 붙으면 HNSW 를 타지 않고 그 문서의 조각만 정확 검색한다(실측 계획 `TABLE ACCESS FULL` + filter — 이 크기에서는 0.1초대).
- LLM 이 실패해도 검색은 끝난다 — 원래 질문 · 검색 순서로 넘어가고 까닭을 응답(`rewrite.error` · `rerank.error`)과 화면에 싣는다. 다듬기 · 재정렬은 `AI_QUERY_LOG` 에 남기지 않는다.
- RAG 프롬프트의 조각마다 `[번호] 문서 이름 p.쪽` 을 붙이고 답이 문장 끝에 그 번호를 적는다(2026-12-10 — 그 전날의 글 출처 `(문서 이름 p.쪽)` 는 쪽까지만 가리켜 같은 쪽의 조각을 가르지 못했다). 번호는 응답 `chunks` 의 순서라 화면이 번호를 그 조각으로 잇는다. gpt-oss-120b 는 `[1]` 로 적으라고 해도 `【1】` 로 적기도 해서 둘 다 읽는다. 답을 못 찾으면 「참고 문서에서 답을 찾지 못했습니다.」 — 「없다고만 답하라」 고 하면 「없습니다.」 한 낱말이 와서 '안 된다' 는 뜻과 가릴 수 없었다.

### 임베딩 듀얼 모드
- **DB 내장 (ONNX)**: `EMBEDDING_SOURCE=database` — `VECTOR_EMBEDDING(model USING text AS data)`
- **외부 API**: `EMBEDDING_SOURCE=external` — OpenAI 호환 embedding API(`EMBEDDING_API_URL`·`KEY`). 기본 `.env` 는 비어 있어 꺼져 있다 — 원래 Google AI Studio 용이었고, 운영 VM `.env` 에 남아 있던 Google 값은 2026-11-28 Gemini 잔재 정리 때 비웠다
- 「내부」 서브탭(임베딩 설정 카드)에서 런타임 전환 가능 (인덱스 모델과 다르면 화면이 경고한다)
- ⚠ **모델을 바꾸면 벡터 차원이 바뀌고 HNSW 인덱스가 깨진다** — 아래 Critical Notes 참조

### PDF 업로드 파이프라인 (SSE 스트리밍)
1. 문서 레코드 생성 (DOCUMENTS)
2. pdfplumber로 PDF 텍스트 추출 — **추출만 앱**이다(쪽 번호를 청크에 남기려고; `UTL_TO_TEXT` 는 문서 전체를 한 덩어리로 준다). 쪽의 첫 줄 · 끝 줄이 쪽 번호뿐이면 뺀다(`strip_page_number_lines`)
3. 청킹 — **쪽마다**, 500자 · 겹침 50자(`CHUNK_SIZE` · `CHUNK_OVERLAP`). 기본은 앱(`chunk_text_python` — 문장 · 줄 경계에서 자르고, 겹침보다 짧은 꼬리는 앞 조각에 붙인다), 「적재」 에서 고르면 DB(`db_chunk_text` — `DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS`, 파라미터 `DB_CHUNK_PARAMS`, 결과는 `TABLE(…)` 의 `COLUMN_VALUE` JSON). DB 청킹이 실패한 쪽은 앱이 자르고 첫 오류를 화면에 싣는다.
   셋째 방법 **「조항 단위」**(2026-12-23, `di_vector.read_clauses`)는 규정 문서용이다 — 쪽이 아니라 조의 항마다 자르고 첫 줄에 문서 이름과 조의 번호 · 제목을 단다. 500자로 자르면 한 조각에 조가 여섯까지 섞여, 개정된 글로 고칠 내규 조항을 찾을 때 위 10개 안에 드는 것이 16개 가운데 5개였다(조항 단위 8, 질문까지 다듬으면 13~14 — `docs/design/10` 10.6).
   2026-12-09 전에는 DB 청킹이 한 번도 돈 적이 없었고(틀린 파라미터 이름 · 결과를 문자열로 읽음) 앱 청킹은 쪽 끝 50자를 중복 조각으로 만들었다 — 둘 다 고쳤다. **이미 올린 문서의 조각은 그대로다**(다시 올려야 바뀐다).
   조각을 다시 자르는 변형(쪽 넘김 · 800자 · 머리말 · 조 단위)은 19문항 측정에서 지금 조각을 넘지 못했다 — 오른 것은 질문 다듬기 · 재정렬이다. 측정은 `docs/design/08`
4. 본문 일괄 INSERT 후 **DB 안에서 `UPDATE doc_chunks SET embedding = VECTOR_EMBEDDING(model USING chunk_text)` 20청크씩**(진행률 SSE).
   2026-09-08 실측 180청크: UPDATE ~200ms/행 · UTL_TO_EMBEDDINGS 197 · 파이썬 루프 340 — DB 안 UPDATE 가 가장 빠르다. 외부 API 소스는 청크별 루프.
   (이 수치는 옛 Free Trial DB 의 것이다. 회사 ADB 에서 2026-12-09 실측은 청크당 약 0.7초 — 252청크 업로드 전체 191초 · 188청크 150초. 임베딩만 재면 길이에 비례한다: 100자 120ms · 500자 500ms · 1,000자 930ms, 약 1ms/자. E5_BASE 는 한글 약 1,000~1,100자 뒤를 버린다)
   **임베딩 실패 건수와 첫 오류를 응답에 실어 보낸다**(성공 카운트는 `COUNT(embedding IS NOT NULL)` 실측)
5. 인덱싱: HNSW 는 자동, Hybrid Vector Index 가 있으면 `CTX_DDL.SYNC_INDEX` (새 청크를 인덱스 안에서 다시 임베딩 — 청크 × ~200ms 가 여기 보인다) → 'indexed'

### DB 테이블·인덱스 구조
```sql
CREATE TABLE documents (
    doc_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    filename VARCHAR2(500), upload_date TIMESTAMP DEFAULT SYSTIMESTAMP,
    status VARCHAR2(20) DEFAULT 'processing', chunks_count NUMBER
);

CREATE TABLE doc_chunks (
    chunk_id NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doc_id NUMBER NOT NULL, chunk_text CLOB,
    source_file VARCHAR2(500), page_num NUMBER,
    embedding VECTOR                      -- 차원 무제약. 차원을 고정하는 것은 인덱스다
);

-- 벡터 인덱스 (main.py 기동 시 자동 생성)
CREATE VECTOR INDEX doc_chunks_hnsw_idx ON doc_chunks(embedding)
ORGANIZATION INMEMORY NEIGHBOR GRAPH DISTANCE COSINE WITH TARGET ACCURACY 95;

-- PoC 확장 (sql/setup/70_poc_ai_tables.sql, 2026-09-29): AI_QUERY_LOG(모든 Select AI 호출 이력 — source GENERATE|RAWSQL|RUN_TEAM) ·
-- AI_FEEDBACK_LOG(답변 피드백, Oracle FEEDBACK 과 같이 기록) · AI_PROMPT_PRESET(저장 질문). 롤백 71번. 컬럼 정본은 그 파일
-- Property Graph 예제 (2026-12-25 — 앱의 「예제 생성」 이 만든다, 정본 app/pgx.py): GX_SNS_PERSON·FOLLOW·POST·LIKE + 그래프 GX_SNS_GRAPH · GX_BANK_ACCOUNT·TRANSFER + GX_BANK_GRAPH ·
-- GX_CRS_STUDENT·COURSE·PREREQ·ENROLL + GX_CRS_GRAPH. 통합 테스트는 PYTEST_GX_* 를 만들고 지운다. 그래프 정의는 테이블 위의 메타데이터라 데이터를 복사하지 않는다
-- RDF (2026-12-17 — SQL 파일이 아니라 앱이 만든다: Graph › RDF › 정의의 [예제 생성], 정본 app/rdf.py. 기본 예제 = 가족 관계, 2026-12-25): 네트워크 DEMO_RDF(부속 표 · 뷰가 "DEMO_RDF#…" 이름으로 생긴다)
-- 안에 그래프 RDF_SAMPLE + 추론 그래프 RDF_SAMPLE_RDFS · RDF_SAMPLE_OWL. 통합 테스트는 PYTEST_RDF 를 만들고 지운다. 네트워크째 지우기는 SEM_APIS.DROP_RDF_NETWORK(cascade)
-- 라이브 데모 목록 (sql/setup/62_live_demo.sql, 2026-12-17): LIVE_DEMO(demo_key · label · kind · space_key · note · hidden · sort_order) — ⑦ 메뉴에서 고르는 데모.
-- 시드는 중립 이름 셋(docimpact = 받은 문서용, 문서 세트 default · docimpact_own = 가상 회사, 문서 세트 own · agent). 시연에 쓸 이름은 label 만 UPDATE 한다(저장소에 적지 않는다)
-- 문서 변경 영향도 분석의 테이블 (sql/setup/63_doc_impact_tables.sql, 2026-12-23 적용, 정본 app/di_store.py): DI_SPACE · DI_DOC · DI_PROV · DI_CLAUSE ·
-- DI_LINK · DI_TERM(+ _REL · _USE) · DI_REQ(+ _LINK) · DI_CLAUSE_TAG · DI_SCOPE(+ _DISJOINT) · DI_ORG · DI_TOPIC · DI_REVISION · DI_CHANGE · DI_EDGE · DI_SCENARIO · DI_ANSWER. 원복 64번.
-- 화면에서 실행한 결과 (sql/setup/65_doc_impact_runs.sql, 2026-12-24 적용, 정본 app/di_runs.py): DI_RUN(run_kind IMPACT|ADVICE|COMPARE · method · question · subject · status · payload JSON · pinned) — 원복 66번
-- 그 그래프는 app/di_sync.py 가 테이블에서 만든다: 네트워크 DEMO_RDF 안의 DI_<세트>_ONTO · STR · REL · LLM · ATT · CHG + 추론 _INF + 묶음 _ALL (지금 있는 것 DI_OWN)
-- 시연 카드 (sql/setup/61_vector_demo_cards.sql, 2026-12-10): VEC_DEMO_CARD(doc_pattern · title · question · note · search_mode · use_rewrite · use_rerank · pin_doc · sort_order)
-- — ② 검색 · RAG 의 예시 질문. 시드는 일반 표본 문서(카드 약관 · SQL 가이드) 것 5장, 나머지는 화면에서 더한다

-- ④ Duality 데모 (2026-12-25 — SQL 파일이 아니라 앱의 「뷰 생성」 이 만든다, 정본 app/duality.py): DEMO_DV_ORDERS(order_id PK · cust_id FK customers · order_date · status) ·
-- DEMO_DV_ORDER_ITEMS(item_id PK · order_id FK · line_no · prod_id FK products · quantity · unit_price), 시드는 SALES 에서. 뷰 ORDERS_DV(위 둘 + CUSTOMERS·PRODUCTS 읽기) · CUSTOMERS_DV · PRODUCTS_DV
-- ⑤ 개발생산성 시뮬레이션의 테이블 (app/productivity.py — 실행마다 만들고 지운다): DEMO_LOCKFREE_ACCOUNT · DEMO_LOCKFREE_PLAIN · DEMO_PRIORITY_ORDERS

-- Hybrid Vector Index (sql/setup/60_hybrid_vector_index.sql) — 2026-09-08 부터. CONTEXT 인덱스(50번)를 대체한다
CREATE HYBRID VECTOR INDEX doc_chunks_hvi ON doc_chunks(chunk_text)
PARAMETERS ('MODEL MULTILINGUAL_E5_BASE LEXER HVI_WORLD_LEXER');
-- 내부: DR$DOC_CHUNKS_HVI$I(텍스트 토큰) · $VR(인덱스가 다시 자른 조각 + 임베딩, 180청크 → 452조각) · IVF 벡터 인덱스
-- CONTAINS(chunk_text, …) 는 이 인덱스로 돈다. 새 청크는 CTX_DDL.SYNC_INDEX('DOC_CHUNKS_HVI')
```

## Environment Variables (.env)

```bash
# Database
ORACLE_DSN=kshatp01_low                # 회사 ADB kshatp01 (26ai, 서울) — 2026-10-11 Free Trial(db26aidemo) 에서 Data Pump 이관
ORACLE_USER=DEMO26AI                   # 앱 전용 스키마. ADMIN 이 아니다 — 코드에 스키마명을 쓰지 말고 CURRENT_SCHEMA 를 믿는다
ORACLE_PASSWORD=<DEMO26AI 암호>         # Terraform 이 만든 난수 → OCI Vault `ksh-sec-adb-atp-01-demo26ai` (ADMIN 암호와 다르다)
ORACLE_WALLET_DIR=/path/to/Wallet_kshatp01   # mTLS 필수
ORACLE_WALLET_PASSWORD=<지갑 암호>      # 지갑 다운로드 때 정한 값(ewallet.pem 복호화용). DB 암호와 별개 — 이 지갑은 ADMIN 암호로 받았다
DB_CALL_TIMEOUT_MS=120000              # 풀 접속의 DB 호출 하나의 제한(밀리초). 0 = 제한 없음 (2026-12-25)

SELECT_AI_PROFILE=                     # 빈 값이면 DB에서 동적 결정

APP_HOST=0.0.0.0
APP_PORT=8247
# WARM_POOL=off                        # 기동 때 커넥션 풀 예열(ONNX 모델 로드)을 건너뛴다 — 같은 DB 에 확인용 서버를 하나 더 띄울 때만

# Vector Embedding
EMBEDDING_SOURCE=database              # "database"(ONNX) 또는 "external"
EMBEDDING_MODEL=MULTILINGUAL_E5_BASE   # ONNX 모델명 또는 외부 API 모델명
EMBEDDING_DIM=768                      # 폴백용 — 화면은 저장된 벡터의 VECTOR_DIMS 실측을 쓴다(2026-09-09), 벡터가 없을 때만 이 값
EMBEDDING_API_URL=                     # 외부 API 사용 시
EMBEDDING_API_KEY=

# LLM (AWR 분석, RAG 답변 생성용) — 2026-11-28 부터 OCI Generative AI. 키가 없다(DB 의 리소스 주체)
LLM_PROVIDER=oci                       # 기본값. 옛 google 은 oci 로 읽힌다. openai·anthropic·xai 는 키가 있을 때만
OCI_CHAT_PROFILE=OCI_CHAT_PROFILE      # RAG·AWR 이 부르는 DB 의 chat 전용 프로필(object_list 없음 — NL2SQL 셀렉트엔 안 뜬다)

# ③ Property Graph — OCI 환경 (2026-11-28). 샘플 환경은 항상 있고, 아래 둘은 "실제 환경" 용
ENV_SCHEMA=                            # 수집된 실제 리소스 표의 스키마(예: OCIENV, 읽기 권한만). 비우면 실제 환경 꺼짐
ENV_MASK=on                            # 실제 환경의 OCID·IP·이메일 가림 — on(기본 가림) · lock(항상) · off

# ⑥ DB성능관리 — 자료 넣기(AWR 리포트 · sar.sh · EXAchk · csv.zip) (2026-12-03). 고객 자료는 로컬에서만 다룬다
KMS_DIR=                               # ⑥ 참고-KMS 지식 라이브러리 폴더(저장소 밖 — 그 아래 library/). 비우면 안내와 표본만. Mac 은 launchd 등록 파일이 넣는다
PERF_UPLOAD=off                        # 기본 off(운영 VM — 합성 표본만 열린다). 로컬 Mac 에서만 on (미리보기 서버는 .claude/launch.json 이 켠다)
```

## Key Oracle DB Dependencies

- `DBMS_CLOUD_AI.GENERATE(prompt, profile_name, action[, attributes, params])` / `SET_PROFILE` — NL2SQL 핵심. `params => '{"conversation_id": …}'` 가 멀티턴
- **RDF Graph**(2026-12-17 — ③ Graph › RDF 가 쓴다, ⑦ 문서 영향분석이 쓸 것. 정본 `app/rdf.py`) — `SEM_APIS`(= `MDSYS.RDF_APIS` 의 공개 동의어) 네트워크 · 그래프 · 추론(RDFS · OWLPRIME · OWL2RL), `SEM_MATCH`(SPARQL, 문장은 리터럴만). **SPARQL 은 DB 의 Java 가 있어야 돈다 — 이 ADB 는 2026-12-17 에 켰다(되돌릴 수 없다)**. 실측 · 읽는 길은 `docs/design/09` 5.3 · 11절, 개발노하우 3.2. 문서 영향분석의 온톨로지 · 추론 설계(추론은 한 단계 관계만, 여러 단계는 경로 질의 · 근거 `PROOF` · 증분 추론)와 그 실측은 `docs/design/10` 3 · 4절. 그 그래프 층의 정본은 `app/di_graph.py`(2026-12-23) — 층 그래프 여섯 + 추론(`INC=T,PROOF=T` — **어휘만 넣고 한 번, 사실을 넣고 한 번으로 나눠 부른다**. 한 번에 부르면 규모에서 열 배 느리다) + 그래프 묶음(`CREATE_RDF_GRAPH_COLLECTION`), **경로 질의는 옵션 `ALL_MAX_PP_DEPTH(0)`**(없으면 열 걸음에서 말없이 잘린다 · 조인 차례 힌트를 주면 그 옵션이 꺼진다 · 한도 없음은 인용이 촘촘한 묶음에서 느려 — 영향 질의 하나 21초 — 조문 사이의 경로에는 그래프에서 잰 깊이 `ALL_MAX_PP_DEPTH(n)` 을 준다, 0.1초), 만든 뒤 통계(`ANALYZE_RDF_GRAPH` · `ANALYZE_INFERRED_GRAPH`), 추론 밖의 층은 DML 로 바꾼다(`TRUNCATE_RDF_GRAPH` 는 네트워크의 `SEM_MATCH` 커서를 무효로 만든다), 추론이 도는 동안의 상태는 `FAILED`(도는지는 `gv$sql`) — 호출 문장은 `docs/design/10` 부록 B, 함정은 개발노하우 3.2
- `DBMS_CLOUD_AI.CREATE_CONVERSATION` / `DROP_CONVERSATION` — 대화 객체(`USER_CLOUD_AI_CONVERSATIONS` · `_CONVERSATION_PROMPTS`)
- `DBMS_CLOUD_AI.FEEDBACK(profile_name, sql_text|sql_id, feedback_type, response, feedback_content, operation)` — 답변 피드백 → `<PROFILE>_FEEDBACK_VECINDEX`(`USER_CLOUD_VECTOR_INDEXES`) → 유사 질문 프롬프트에 예시로 주입. **프로필 `embedding_model` 필수**, `V$MAPPED_SQL` 에 있는 `SELECT AI` 문장에만
- `USER_CLOUD_AI_PROFILES` / `USER_CLOUD_AI_PROFILE_ATTRIBUTES` — 프로필 메타데이터. **DBA_ 뷰를 owner 없이 읽으면 같은 DB 의 다른 스키마(PAF 실습 SAILAB_*) 프로필까지 셀렉트에 뜬다**(2026-11-28 수정)
- **OCI Generative AI** — 프로필 `provider: oci` · `credential_name: OCI$RESOURCE_PRINCIPAL`(ADMIN 소유, `DBMS_CLOUD_ADMIN.ENABLE_RESOURCE_PRINCIPAL(username => 'DEMO26AI')` 로 부여) · `region: ap-osaka-1`(한국 리전엔 GenAI 없음) · `oci_compartment_id`(GenAI 정책이 걸린 ksh_ai_comp — 비우면 권한 오류) · 네트워크 ACL 불필요. 프로필: `OCI_SH_PROFILE`(Llama 3.3 70B, NL2SQL 기본) · `OCI_SH_GPTOSS` · `OCI_SH_COHERE`(비교용) · `RETAIL_DEMO_PROFILE` · `OCI_CHAT_PROFILE`(앱 chat). 임베딩 `cohere.embed-v4.0`
- `ALL_ANNOTATIONS_USAGE` — 테이블/컬럼 Annotation (23ai+)
- `DBMS_XPLAN.DISPLAY()` — 실행계획 · `V$SQL` — 최근 SQL 조회
- `VECTOR_EMBEDDING(model USING expr AS data)` — DB 내 ONNX 임베딩
- `VECTOR_DISTANCE(v1, v2, COSINE)` — 벡터 유사도
- `CONTAINS(column, query, label)` / `SCORE(label)` — Oracle Text 키워드 검색
- `DBMS_VECTOR_CHAIN.UTL_TO_CHUNKS()` — DB 기반 텍스트 청킹
- `DBMS_DATA_MINING.IMPORT_ONNX_MODEL()` / `DBMS_VECTOR.LOAD_ONNX_MODEL()` — ONNX 모델 로드
- **Select AI + Property Graph**(2026-11-30 실측) — 프로필 `object_list` 에 그래프를 넣으면 `GENERATE(showsql)` 이 **SQL/PGQ** 를 만든다. 그래프와 표는 한 프로필에 못 섞고(ORA-20000), `enforce_object_list=true` 면 그래프 질문을 전부 거부한다. 그래프에는 주석이 없어 안내문 없이는 거의 틀린다(③ 질문, `app/envask.py` · 예제의 질문 `app/pgxask.py` — 프로필 `ENV_*_PGQ` · `GX_SNS_PGQ` · `GX_BANK_PGQ`)
- `CREATE PROPERTY GRAPH` / `GRAPH_TABLE(... MATCH ... COLUMNS ...)` — SQL/PGQ (SQL:2023). 이 DB(23.26)에서 실측으로 되는 것: `MATCH` 안의 bind · 요소 안 조건 `-[e IS relates WHERE …]->` · 길이 한정 경로 `->{1,3}` · 그 경로의 `COUNT(e.col)`(= 단계 수) · 다른 스키마 그래프 `스키마.그래프`(SELECT 권한). 2026-12-25 실측(23.26, 샘플 환경): 한 SELECT 문장에 `GRAPH_TABLE` + 관계형 JOIN + `JSON_OBJECT` + `VECTOR_DISTANCE` 가 함께 돈다 · 테이블을 UPDATE 한 트랜잭션 안에서 커밋 전에 `GRAPH_TABLE` 질의가 바뀐 값을 본다(0건 → 1건, ROLLBACK 뒤 0건). 2026-12-25 실측(23.26.4.1, `GX_*` 예제): **된다** — 같은 변수를 양 끝에 둔 고리(`(a)-[e]->{3,5}(a)`) · 패턴의 WHERE 안 집계(`MAX(e.sent_at) - MIN(e.sent_at) < INTERVAL '2' DAY`) · 경로 위 변수의 `COUNT` · `SUM` · `MIN` · `MAX` · `LISTAGG` · 한 테이블을 정점과 간선으로. **안 된다** — `->+` · `->*`(ORA-40985) · `ANY`/`ALL SHORTEST`(ORA-40987) · `ACYCLIC`/`TRAIL` · `GRAPH_TABLE` 안의 하위 질의(ORA-40988)
- `CREATE OR REPLACE JSON RELATIONAL DUALITY VIEW` — Duality View. 딕셔너리는 `USER_JSON_DUALITY_VIEWS` · `_VIEW_TABS` · `_VIEW_LINKS` · `_VIEW_TAB_COLS`(`user_views` 에는 `json_duality` 컬럼이 없다), JSON 스키마는 `DBMS_JSON_SCHEMA.DESCRIBE`. 중첩 뷰에서 읽기 전용으로 건 하위 객체(고객)의 값을 고치면 `ORA-40940`(2026-12-25 실측)
- **Lock-Free · Priority**(2026-12-25 실측) — `user_tab_cols.reservable_column = 'YES'`, 예약 저널 `SYS_RESERVJRNL_<object_id>` 는 자기 트랜잭션의 줄만 보인다 · `ALTER SESSION SET TXN_PRIORITY = LOW|HIGH` · `PRIORITY_TXNS_HIGH_WAIT_TARGET` 은 세션에서 바꿀 수 없다(`ALTER SYSTEM` — 이 ADB 는 2026-12-25 부터 10초, 앱 계정 DEMO26AI 의 권한으로 됐다. 롤백된 세션의 COMMIT 은 `ORA-63302: Transaction must roll back`)
- **OCI 환경 표 `ENV_RUN/ENV_PROJECT/ENV_RESOURCE/ENV_RELATION/ENV_CHANGE/ENV_FINDING` + 그래프 `ENV_GRAPH`** (③ 탭, 2026-11-28) — 앱 스키마의 것은 가상 회사 샘플(`scripts/seed_env_sample.py`, 리소스 51·관계 110), 같은 이름의 실제 표는 스키마 `OCIENV`(oci-ksh-infra 가 쓰고 이 앱은 읽기만, 계약 정본 `oci-ksh-infra/sql/07a_ocienv_schema.sql`). 옛 `SALES_GRAPH` 는 삭제
- Sample schema: **SH** (Sales History) 8 테이블 — **앱 스키마 DEMO26AI 소유**(2026-10-11 이관 때 내장 SH 에서 복사). **유통 시연용 샘플 `POC_STORES/POC_PRODUCTS/POC_DISPLAYS/POC_SALES`**(제과 유통, 합성 6만 행, `sql/seed/retail_demo/`, 프로필 `RETAIL_DEMO_PROFILE`, 2026-09-30 PoC 3-B). ⚠ 같은 스키마에 SH 의 `PRODUCTS`·`SALES` 가 있어 새 테이블은 반드시 접두어를 쓴다.
  **스키마명은 코드·SQL 에 적지 않는다** — DDL·질의는 접두어 없이, 서버는 `SYS_CONTEXT('USERENV','CURRENT_SCHEMA')`, 셋업 SQL 은 `USER`. 2026-10-11 ADMIN → DEMO26AI 이관 때 `admin.` 하드코딩(duality·graph·annotations.ts·profiles.py·시드 SQL)이 전부 깨져 제거했다

## Critical Implementation Notes

### ⚡ VECTOR_EMBEDDING은 반드시 스칼라 서브쿼리로 감쌀 것 (100배 차이)
쿼리 안에 `VECTOR_EMBEDDING(...)`을 인라인으로 두면 **행마다 재평가**된다.
79청크 기준 hybrid 11.3초 / vector 5.4초 → 감싸면 0.1초 / 0.095초 (2026-09-04 실측).
```sql
-- 올바른 사용법
VECTOR_DISTANCE(embedding, (SELECT VECTOR_EMBEDDING(MODEL USING :q AS data) FROM dual), COSINE)
-- 잘못된 사용법 (행마다 재평가!)
VECTOR_DISTANCE(embedding, VECTOR_EMBEDDING(MODEL USING :q AS data), COSINE)
```

### VECTOR_EMBEDDING 모델명은 bind variable 불가
모델명은 SQL identifier(리터럴)여야 한다. `:model_name`으로 넘기면 silent failure.
반드시 f-string 삽입 + 이스케이프(`replace("'", "")` 등).

### ONNX 모델은 커넥션마다 최초 1회 로드된다 (콜드스타트)
E5_BASE 5.2초 / E5_SMALL 1.1초, 2회차부터 20~40ms. 풀이 max=5라 데모 중 산발적 멈춤이 생긴다.
→ `warm_embedding_pool()`이 기동 시 커넥션 5개를 **동시에** 잡아 예열한다.
순차 acquire/release 하면 같은 커넥션이 재사용되어 하나만 달궈지니 주의.

### 임베딩 모델을 바꾸면 HNSW 인덱스를 재생성해야 한다
`embedding VECTOR` 컬럼은 차원 무제약이지만 **HNSW 인덱스가 첫 데이터의 차원으로 고정**된다.
차원이 다른 벡터를 넣으면 `ORA-51932: Mismatched dimension count`.
→ 순서: 기존 청크 삭제 → `DROP INDEX doc_chunks_hnsw_idx` → 새 모델로 재적재 → 인덱스 재생성.

### DB 를 이관·복원한 뒤에는 HNSW 인덱스를 다시 만든다 (ORA-04020, 2026-12-09 실측)
2026-10-11 Data Pump 로 넘어온 `doc_chunks_hnsw_idx` 는 검색은 되는데 **벡터를 쓰는 UPDATE·INSERT 를 전부 거부**했다
(`ORA-04020: deadlock detected … HNSW_SHARED_JOURNAL_CHANGE_LOG`) — 업로드가 청크만 넣고 임베딩 0건으로 끝난다. 이관 뒤 두 달간 업로드가 한 번도 성공하지 않았다.
→ `DROP INDEX doc_chunks_hnsw_idx` 후 `HNSW_DDL` 로 다시 만든다(문서·청크는 그대로). 이관 뒤 점검은 업로드 한 건까지.

### SQL/PGQ: GRAPH_TABLE() 안에서 집계함수 불가
`COLUMNS` 절에 `COUNT`/`SUM`을 쓰면 `ORA-49011`. 원시 행을 투영하고 **바깥에서 집계**한다.

### 3D 그래프(`Graph3D.vue`)는 라이브러리의 `zoomToFit` 을 쓰지 않는다 (2026-11-28 실측)
`3d-force-graph` 의 `zoomToFit` 은 화면에 그려진 뒤의 행렬(matrixWorld)로 상자를 잰다. 노드를 막 붙인 직후나 탭이 뒤에 있을 때는 그 행렬이 아직 원점이라
카메라가 그래프 **안으로** 들어갔다(거리 32, 그래프 반지름 105). → 노드 좌표로 거리를 직접 계산하는 `fitNow()` 를 쓴다.
같은 데이터면 같은 모양이 되게 처음 자리는 부모가 주고, 힘 계산은 시간이 아니라 그리기 전에 정해진 횟수(`warmupTicks`)로 끝낸다. 크기가 0 인 자리에서는 만들지 않는다. 캔버스 클릭 자동 검증은 **먼저 hover** 해야 잡힌다(라이브러리가 pointermove 로 대상 노드를 정한다).

### Duality View 문서에 `_metadata.etag` 가 실려 있으면 UPDATE 때 DB 가 ETag 를 검사한다
문서를 읽은 그대로(`_metadata` 포함) 고쳐서 UPDATE 하면 현재 ETag 와 다를 때 `ORA-42699` 로 거부된다 — 이것이 낙관적 잠금이다.
**원복·무조건 쓰기는 `_metadata` 를 뺀 문서로 보낸다**(검사 생략). 2026-09-05 까지 ETag 시뮬의 원복이 옛 ETag 를 실은 채 UPDATE 해
조용히 실패했고, 그 결과 고객 5명의 신용한도가 +1 씩 오염돼 있었다(되돌림). `SAMPLE(n)` 절은 테이블 별칭 **앞**에 온다.

### 벡터 컬럼에 술어가 붙으면 HNSW 인덱스를 안 탄다 (2026-09-08 실측)
`WHERE embedding IS NOT NULL … ORDER BY VECTOR_DISTANCE … FETCH APPROX FIRST` 는 `TABLE ACCESS FULL` 이다.
술어를 빼면 `VECTOR INDEX HNSW SCAN` — 이 ADB(23.26) 에서는 `FETCH FIRST`(정확) 도 인덱스를 탔다.
NULL 임베딩 행은 인덱스에 없어 근사 검색에서 자연히 빠지므로 그 술어는 필요도 없었다. 이 앱은 2026-09-08 까지 5개월간 인덱스를 한 번도 안 탔다.
가중합 ORDER BY(수동 하이브리드)는 인덱스를 못 쓴다 — 그건 원래 그렇고, Hybrid Vector Index 모드가 그 답이다.
「내부」 서브탭 「실행계획」 카드가 술어 유무 두 계획을 나란히 보여준다.
2026-12-09 다시 재니(HNSW 인덱스를 다시 만들고 조각이 620개가 된 뒤) `IS NOT NULL` 술어의 계획은 `VECTOR INDEX HNSW SCAN PRE-FILTER` 로 바뀌어 있었다 — 인덱스를 타긴 하지만 표 전체를 먼저 읽어 거른다(TABLE ACCESS FULL + HASH JOIN 이 계획에 남는다). `WHERE doc_id = :id`(문서 고르기)는 TABLE ACCESS FULL. **술어가 계획을 바꾼다는 것은 같고, 어느 모양이 될지는 옵티마이저가 그때의 통계로 정한다**(바뀐 까닭은 확인하지 못했다).

### Hybrid Vector Index 는 같은 컬럼의 CONTEXT 인덱스와 공존하지 못한다 (ORA-29880)
`CREATE HYBRID VECTOR INDEX` 는 CONTEXT_V2 도메인 인덱스라 컬럼당 하나. 대신 CONTAINS/SCORE 를 그대로 서빙하므로 **대체**한다.
토큰은 공백 단위(WORLD_LEXER 도 한글은 분절 안 함)라 텍스트 조건은 `to_contains_query()` 의 ACCUM/우측절단을 그대로 쓴다 —
`'보험금'` 은 `'보험금을'` 과 다르다. 새 청크는 커밋만으로 안 들어가고 `CTX_DDL.SYNC_INDEX` 가 필요하다(업로드 5단계).

### VECTOR 컬럼에는 집계함수를 직접 못 쓴다
`COUNT(embedding)` → `ORA-22849`. `COUNT(CASE WHEN embedding IS NOT NULL THEN 1 END)`로 우회.

### LOB 처리
Oracle LOB 값은 `await _lob_to_str(val)` 변환 필수. `hasattr(row[0], 'read')` 체크 후 변환.

### DDL과 bind variable
`ALTER TABLE ... ANNOTATIONS` 등 DDL은 bind variable 사용 불가.
문자열 포맷팅 + `replace("'", "''")` 이스케이프.

### 오류문에 API 키가 실릴 수 있다 — 응답·이력은 자동으로 가려진다 (2026-11-28)
provider=google(네이티브 Gemini) 프로필이 실패하면 DBMS_CLOUD_AI 오류문에 `…:generateContent?key=<키>` 가 그대로 왔다(Gemini 는 같은 날 OCI 로 대체 — 리소스 주체라 키 자체가 없다).
`app/redact.py` 미들웨어가 JSON·SSE·text 응답을, `_insert_query_log` 가 AI_QUERY_LOG 를 가린다. **`logger` 로 Oracle 오류를 찍을 때만 `redact(str(e))` 를 직접 거친다.**
Oracle 이 쓰는 Agent 히스토리(`USER_AI_AGENT_TASK_HISTORY`)는 앱이 못 고친다 — `DROP_TEAM(force)` 로만 지워진다.

### `except: pass` 금지
이 저장소에서 이 패턴이 만든 버그가 2026-09-04 하루에 **4건** 확인됐다
(ONNX 거짓보고 5개월, 임베딩 전량 NULL을 "성공"으로 보고 등).
예외를 삼켜야 하는 자리라도 **`logger.warning`은 반드시 남긴다.**

### 프론트 배포 = 빌드 + 재기동
SPA(`web/`)는 Vite 해시 파일명이라 캐시버스팅 버전이 없다. 로컬은 `npm run build` 뒤 `scripts/deploy.sh` 또는 kickstart, 운영(VM)은 push 후 `/opt/db26ai/deploy.sh` 가 빌드까지 한다.
배포 직후 옛 chunk 404 는 `main.ts` 의 stale-chunk 자동 새로고침이 흡수한다.

### SSE 스트리밍
`StreamingResponse` + `text/event-stream` 인 것: **PDF 업로드** · **Few-shot 일괄 등록** · **정확도 시나리오** · **프로필 비교**(`/api/nl2sql/compare-profiles`) · **ETag 시뮬레이션**(`/api/duality/etag-simulation`) · **개발생산성 시뮬레이션 둘** · **RDF 예제 생성** · **Property Graph 예제 생성** · ⑦ 문서 변경 영향도 분석의 비교 · 개정안 · 그래프 동기화(2026-12-25). 새 SSE 는 `app/sse.py` 의 `stream()` 으로 만든다(RDF 만들기와 라이브 데모는 자체 구현). 프론트는 `fetch` + `ReadableStream`, `composables/useSse.ts`.
AWR 분석은 SSE 가 아니라 분석 후 JSON 1회 — 화면은 경과 시간만 보인다(2026-12-25, 타이머로 만든 단계 표시는 없앴다).

### API 응답 구조가 엔드포인트마다 다르다 (알려진 부채 D11)
결과 배열 키가 `data`(execute-sql) / `chunks`(vector/search) / `sql_data`·`pgq_data`(env/pgq/compare) /
`models`(onnx)로 통일돼 있지 않다. **SPA 이식 시 정규화 대상.**

## Important Conventions

- UI 텍스트는 전부 한국어 (데모 대상: 한국 개발자/DBA)
- **대표 예제는 도메인 지식 없이 이해되는 것 — OCI 환경은 사례다**(2026-12-25). 예제의 낱말(이름 · 질의 · 열 이름)을 화면 부품에 박지 않는다 — 서버의 세트 정의에서 온다
- **화면의 글은 이름과 값, 처리 방식 한 줄까지** — 만든 까닭 · 쓰는 법은 매뉴얼에. ⑦ 의 기준을 2026-12-25 부터 ①~⑥ 에도 적용한다. **예외 한 곳 = ③ Graph › 공통**(개념 · 사용 순서 · 차이의 설명 — 글은 `web/src/lib/graphCommon.ts`)
- **풀은 `database.get_pool()` 로만 얻고 None 이면 503** — 닿지 않는 DB 에서 `pool.acquire()` 는 100초 넘게 매달린다(2026-12-25)
- **요청에서 온 이름(테이블 · 컬럼 · 뷰 · 모델)을 SQL 에 끼울 때는 `app/sqlsafe.py`** 로 거른다(값은 bind)
- 새 SSE 는 `app/sse.py`, 화면의 오류 상자는 `ErrorBox`, 딥링크 `&run=` 은 `useRunParam`, 창의 Esc 는 `useEscClose`
- `explainsql` action은 한국어 지시 자동 추가: `"(Please explain in Korean / 한국어로 설명해 주세요)"`
- `execute_raw_sql()` — SELECT 문만 허용 (보안). `WITH` CTE도 거부되니 주의
- 프론트엔드 fetch 120초 타임아웃 = 풀 접속의 호출 제한 기본값(`DB_CALL_TIMEOUT_MS=120000`, 2026-12-25 부터 실제로 걸린다). 더 걸리는 DB 호출은 그 자리에서만 `database.longer` 로 늘린다
- 프로필 이름에 'RETAIL' 이 들어가면 유통 시연용 세트(`POC_*`), 'SH' 면 SH 세트의 Annotation 을 적용 (`web/src/lib/annotations.ts`, RETAIL 검사가 먼저). **예시 질문은 2026-09-29 부터 DB 의 `AI_PROMPT_PRESET`** 이 정본(프로필 이름 LIKE 패턴 `%SH%`·`%SSB%`·NULL) — 화면에서 추가·수정·삭제. `lib/nl2sql.ts` 의 `EXAMPLE_QUESTIONS` 는 API 실패 시 폴백 + 시드(72번) 원천
- ③ Property Graph 의 **새 표·관계 종류가 필요하면 직접 바꾸지 않는다** — 계약은 oci-ksh-infra 쪽(`sql/07a_ocienv_schema.sql`)이고 사용자를 통해 요청한다. 샘플(`sql/seed/env_sample/`)은 그 계약을 따라간다. `OCIENV` 에는 쓰지 않고, 화면은 OCID 모양(`ex.` 접두어 등)·`rel_id`·`finding_id` 에 기대지 않는다
- ③ 의 **가림은 응답 전체로 검증한다** — 리소스 이름에도 OCID 가 들어 있다. 가림 관련 코드를 고치면 실제 환경(`source=real`)의 모든 엔드포인트 응답을 OCID·IP·이메일 정규식으로 훑어 0건인지 본다(개발노하우 3.4). **훑는 정규식은 가림 코드의 것과 따로, 더 넓게 쓴다**(종류 · 리전 자리에 `-` 허용, 대소문자 무시)
- **저장된 것을 없애는 동작의 화면 낱말은 「삭제」**(2026-12-25 — 「지우기」 를 쓰지 않는다. Annotation 의 「제거」 는 적용/제거의 짝, 입력 칸 비우기는 그대로)
- ⑥ DB성능관리에 올리는 것은 **코드와 설계서뿐** — 참고 자료 · 고객 사례 · 수집 스크립트 원본은 저장소 밖(`~/Dev/db_tuning`)에 두고, 화면 문구 · 테스트 · 표본에도 고객 이름 · 자료 원문 · 실제 수치를 옮기지 않는다(`docs/design/07` §4). 실제 리포트에서 가져오는 것은 표의 모양뿐이다
- ⑥ 의 분석은 **LLM 을 거치지 않는다** — 프로그램이 읽고 계산하고 규칙으로 판정, 사람이 확정. LLM 은 (나중에, 선택으로) 채택한 진단결과의 글만 다듬는다. 화면 낱말은 「진단결과」(발견사항이라 쓰지 않는다), 서브탭 이름은 사용자가 정한 여섯 그대로
- ⑥ 「참고-KMS」 는 **현장(네트워크 없음)에서 찾아 쓰는 지식 라이브러리**다 — 받은 자료를 어디에 어떻게 썼는지(출처 · 쓰임 추적)를 화면에 만들지 않는다(2026-12-04 사용자 지적: "그 과정을 왜 앱에서 설명하느냐"). 자료가 낡았거나 쓸모없으면 버리고, 새 자료를 달라고 하거나 Claude 의 지식으로 대신한다고 **대화에서** 말한다. 글은 저장소 밖 `KMS_DIR/library`(형식은 그 폴더의 `_형식.md`), 항목 SQL 은 실제 DB 에서 구문 검사(`20_KMS/_sql검사.py` · 앱 편집기의 「SQL 구문 검사」). 앱에서 쓰고 고치는 것은 이 Mac 에서만(운영 VM 에는 폴더가 없다) — **테스트 · 화면 확인은 실제 라이브러리에 쓰지 않는다**(임시 폴더 · 복사본으로, 떠 있는 서버에는 거부되는 경우만 묻는다)
- **딥링크 규약 3층**: `?sub=` 서브탭 · `&run=1` 들어오면 기본 동작(2026-12-25 — `useRunParam` 이 주소를 감시해 같은 주소는 한 번. ① 환경 · 질문(`&action=` `&q=` `&profile=`) · 이력, ④ 비교 · ETag, ⑤ Lock-Free · Priority, ③ 그래프 탐색 · SQL/PGQ · 질문도 받는다) · `&slide=VS-12` 장표 뷰어(꼬리표 또는 `deck:page`). 매뉴얼은 `/manual?sub=features|check|guide|status|slides` — `check` = 시연 전 점검(들어오면 자동 실행, `&run=1` 은 다시 실행). (③ Graph 는 `?sub=common|pg|rdf`(없으면 common) 와 공통의 `&part=why|models|oracle|tour` · Property Graph 의 `&data=social|bank|oci`(없으면 social — OCI 를 뜻하는 링크에는 `data=oci` 를 붙인다) `&part=define|explore|ask|pgq`(`ask` 는 oci 와 질문이 있는 세트 social · bank — `&q=<질문>` `&run=1`. 예제의 탐색은 `&run=<질의 index>`, 비교는 `&part=pgq&q=<질의 index>&run=1`. OCI 의 `&run=1` 은 `data=oci` 가 있어야 듣고 그래프 탐색에는 없다) · RDF 의 `&part=define|explore|triples|infer|sparql` `&set=sample|<문서 세트>`(추론 · SPARQL 은 `&run=1` 이면 바로 실행, `&part=triples&q=<찾는 말>` 은 트리플 표를 그 말로 거른다, `explore` 는 기본 예제만), ⑦ 라이브 데모는 `?demo=<데모 키>` 와 그 데모의 `&sub=`(agent: `define|run|history`, docimpact: `docs|impact|compare` — 영향도 분석 `&change=<개정 조항|all>` `&node=<내규 조>` `&run=1` `&part=order|conflicts`, 처리방식 비교 `&q=<질문>` `&run=1` 또는 `&runs=<실행 번호,…>&method=nlp|vector|ontology`, 문서 `&part=list|model` `&doc=<문서>` — 옛 `&part=graph` 는 라우터가 ③ RDF 로 넘긴다). 페이지가 KeepAlive 라 같은 이름의 값이 뒤에 있는 화면까지 바꾼다 — 새 화면은 `useSubTab(ids, 기본, 키, 경로)` 의 경로를 준다. ② 검색 · RAG 는 `&mode=<방식>` `&q=<질문>` `&rewrite=1` `&rerank=1` `&doc=<doc_id>` — 또는 `&card=<시연 카드 id>` 하나로 그 카드를 바로 돌린다, ③ OCI 그래프 탐색은 `&source=…&focus=<노드 id>`(⑤ 모니터링의 [그래프] 가 쓴다 — `source` 는 `focus` 와 함께만, `view` 는 무시), ③ SQL/PGQ 비교는 `&input=example|custom`(`&run=1` 은 예시일 때만 실행), ⑤ OCI 환경 모니터링은 안쪽 나눔 `&part=status|resources|history|ask`, ⑥ 0.수집-가이드는 `&kind=hc|awr`, 참고-KMS 는 `&topic=<주제>` `&kind=<종류>` `&q=<찾는 말>` `&entry=<항목 코드>` `&part=list|terms|drafts|criteria` `&edit=<항목 코드>|new` `&crit=<규칙>`(판정 기준의 그 규칙을 펼쳐 연다), 1.분석은 `&input=bundle|html` 과 `&screen=<화면 id>` — bundle 의 `&run=1` 은 AWR 리포트 표본, `&run=hc` 는 정기 점검 한 벌, `&run=sar` · `&run=exachk` 는 하나씩, `&run=csv` 는 csv.zip 표본, `&run=urgent` 는 급한 AWR 분석 표본(`&screen=compare` 와 같이 쓰면 바로 두 구간 비교)을 연다. 2.진단결과는 `&part=rules|narrow|exachk`(없으면 서버가 고른 것)와 `&run=1|hc`(정기 점검 한 벌) · `urgent` · `awr` · `sar` · `exachk` — 넣은 자료가 없을 때 그 표본을 연다. 3.보고서도 같은 `&run=` 을 받는다.) 시연 대본의 링크 하나가 화면+결과+장표를 연다
- 새 화면의 기본 프로필 우선순위는 `stores/nl2sql.ts` 의 `PREFER` (OCI_SH 우선 — 서버의 `select_ai.DEFAULT_PROFILE_PREFER` 와 같게. 2026-11-28 Gemini → OCI Generative AI, GROQ 는 2026-10-11 제거)
- AWR 결과 탭과 벡터 검색 세션 탭은 같은 `SessionTabs` 컴포넌트를 쓴다
- 저장소는 **GitHub 공개(PUBLIC)** — 커밋 전 시크릿 검사 필수 (`docs/개발노하우.md` 참조)

@docs/개발노하우.md
