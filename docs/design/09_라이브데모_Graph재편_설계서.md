# 09. 라이브 데모(문서 영향분석)와 메뉴 재편 설계서

> **상태: 구현 중 (2026-12-17 시작). 1단계(메뉴 뼈대 — Graph 재편 · 라이브 데모 목록 · AI Agent 이동 · 옛 주소 넘기기)와 2단계(`app/rdf.py` · 표본 그래프 · Graph › RDF 의 정의 · 트리플 · 추론 · SPARQL)를 넣었다. 2D 그래프는 5단계.** 같은 날 DB 의 Java 를 켰고 SPARQL 이 도는 것을 확인했다(5.3절, 11절).
> 범위: ① 새 메인 메뉴 「라이브 데모」와 그 안의 문서 영향분석 ② 메인 메뉴 「Property Graph」 를 「Graph」 로 바꾸고 서브 메뉴 「RDF」 추가
> ③ Vector Search 와의 문서 연계 ④ NL2SQL 예시 질문을 프로필별 묶음으로 보이기.
> **2026-12-22: 4.1 의 관계 종류, 5절(RDF 온톨로지), 9.2(영향 분석)는 `10_문서영향분석_온톨로지_설계서.md` 가 대신한다.** 메뉴, 화면 뼈대, Vector Search 연계는 이 문서 그대로다.
> 시연 가정: 자산운용 업종. 외부 규범 문서는 공개된 실제 문서, 내부 문서는 그 업종에 있을 법한 것을 지어 만든 가상 문서다.
> 목표일: 2027-01-06(잠정).

---

## 1. 무엇을 만드나

외부 기관의 지침이나 기준이 새로 나오거나 바뀌었을 때,

1. 영향 받는 내부 문서와 조항을 찾고(왜 영향 받는지의 근거와 함께),
2. 그 조항을 어떻게 고칠지 안내한다(현행, 개정안, 사유, 근거가 된 외부 조항).

시연의 중심은 같은 일을 세 방식으로 나란히 해 보는 것이다.

| 방식 | 하는 일 | 쓰는 26ai 기능 |
|---|---|---|
| 자연어 처리만 | LLM 에게 바뀐 조항과 내부 문서의 목차만 주고 영향 받을 곳을 고르게 한다 | Select AI(chat) |
| 벡터 검색 포함 | 바뀐 조항과 글이 비슷한 내부 조항을 찾아 LLM 에게 근거로 준다 | AI Vector Search |
| 온톨로지 함께 | RDF 에서 관계를 따라가 직접, 간접으로 이어진 조항을 찾고, 벡터 검색 결과와 합쳐 LLM 에게 준다 | RDF Graph(추론) |

「자연어 처리만」 을 위처럼 정한 것은 설계자의 해석이다(12절 미정 2).

원칙 두 가지.

- **이 앱의 기본은 26ai 신기능의 시연과 소개다.** 그래서 RDF 는 「라이브 데모」 안에만 두지 않고 「Graph」 메뉴에서 기능으로 따로 볼 수 있게 한다. 문서도 「Vector Search」 에서 그대로 보인다.
- **아무 문서나 올려도 돈다.** 사람이 관계를 하나씩 승인하는 화면은 두지 않는다. 뽑은 관계는 바로 쓰고, 신뢰도와 근거 문장을 남겨 화면에서 끌 수 있게 한다.

## 2. 메뉴 재편

### 2.1 바뀐 뒤의 메인 메뉴

| 순서 | 메뉴(라벨) | 서브 메뉴 | 이번에 바뀌는 것 |
|---|---|---|---|
| 1 | NL2SQL | 환경, 스키마, 질문, 피드백, 이력 | 예시 질문을 프로필별 묶음으로(8절) |
| 2 | Vector Search | 환경, 적재, 검색, 내부 | 라이브 데모가 올린 문서가 여기에도 보인다(7절) |
| 3 | Duality | 그대로 | 없음 |
| 4 | **Graph** | **Property Graph**(그래프 탐색, 질문, SQL/PGQ), **RDF**(6절) | 이름 변경, RDF 신규 |
| 5 | 생산성 | 그대로 | 없음 |
| 6 | DB성능관리 | 그대로 | 없음 |
| 7 | **라이브 데모** | 고르는 목록: 고객 데모(문서, 영향도 분석, 처리방식 비교), AI Agent(정의, 실행, Agent History) | 신규. 옛 「AI Agent」 자리 |
| 8 | 매뉴얼 | 그대로 | 설명 추가 |

### 2.2 주소 규칙과 옛 주소 넘기기

| 화면 | 새 주소 | 옛 주소(넘긴다) |
|---|---|---|
| Graph, Property Graph | `/graph?sub=pg&part=explore\|ask\|pgq` (`&view=`, `&source=`, `&focus=` 는 그대로) | `/graph?sub=explore\|ask\|pgq`, 더 옛 `manage\|compare\|pattern\|viz` |
| Graph, RDF | `/graph?sub=rdf&part=define\|triples\|infer\|map\|sparql` | 없음 |
| 라이브 데모, 고객 데모 | `/live?demo=<키>&sub=impact\|compare\|docs` | 없음 |
| 라이브 데모, AI Agent | `/live?demo=agent&sub=define\|run\|history` | `/agent?sub=define\|run\|history` |

- 넘기기는 라우터 한 곳(`web/src/router/index.ts` 의 `beforeEach`)에서 한다. 선례: `/awr`, `/graph?sub=status`.
- 안쪽 나눔은 `useSubTab(ids, fallback, 'part')` 로 키만 바꿔 쓴다(이미 있는 인자).
- `/api/agent/*` 와 `/api/env/*` 는 바꾸지 않는다. 화면 주소만 바뀐다.

### 2.3 같이 고칠 곳

| 곳 | 고칠 것 |
|---|---|
| `web/src/lib/menu.ts` | `MenuId` 의 `agent` 를 `live` 로, 라벨과 제목. `graph` 의 라벨과 제목 |
| `web/src/router/index.ts` | `/live` 라우트, 옛 주소 넘기기 |
| `web/src/components/layout/TopNav.vue` | 「라이브 데모」 에만 펼치는 목록(3절) |
| `web/src/pages/Agent.vue`, `pages/agent/*` | 라이브 데모의 한 항목으로. 서브탭 키는 그대로 `sub` |
| `web/src/pages/Graph.vue`, `pages/graph/*` | 위에 [Property Graph, RDF] 나눔, 지금 서브탭 셋은 `part` 로 |
| `web/src/pages/productivity/oci/*` | [그래프] 단추의 주소(`sub=pg&part=explore`) |
| `app/feature_registry.py` | 탭 라벨, 딥 링크(graph 5개, agent 3개), 새 기능 항목 |
| `tests/test_api_smoke.py` | 기능 지도의 탭 수(7 그대로), 새 API 검사 |
| 문서 | `CLAUDE.md` 탭 표와 API 목록, `docs/guides/01`, `04`, `docs/design/03`, `04`, `docs/SESSION_HANDOFF.md` |

> **지금 상태(2026-12-25, 이 절의 표는 12-17 의 계획)**: 상단 메뉴는 Graph 가 Duality 앞이다(③ Graph · ④ Duality). Graph 의 위 나눔은 「공통 · Property Graph · RDF」(`?sub=common|pg|rdf`), Property Graph 에 「정의」, RDF 에 「그래프 탐색」(2D)이 더해졌다. RDF 기본 예제 = 가족 관계(2026-12-25 — 규범 문서 표본을 바꿨다), Property Graph 는 SNS · 계좌 이체 · OCI 환경. 정본은 CLAUDE.md.

## 3. 「라이브 데모」 메뉴

- 상단의 「라이브 데모」 를 누르면 이 메뉴에만 목록이 펼쳐진다. 항목을 고르면 그 데모로 들어간다. 마지막에 고른 항목은 브라우저가 기억한다.
- **목록은 DB 에서 읽는다.** 저장소는 공개라 고객 이름을 코드와 화면 문구에 적지 않는다. 저장소의 시드에는 중립 이름만 넣고, 실제 이름은 비공개 스크립트로 DB 에만 넣는다(선례: Vector Search 시연 카드의 비공개 카드).
- 주소에는 중립 키만 쓴다(`demo=docimpact`). 이름이 주소나 로그에 남지 않는다.

```sql
CREATE TABLE app_demo (
  demo_key    VARCHAR2(30) PRIMARY KEY,          -- 주소에 쓰는 중립 키: docimpact, agent
  label       VARCHAR2(100 CHAR) NOT NULL,       -- 목록에 보이는 이름(시드는 중립 이름)
  kind        VARCHAR2(20) NOT NULL,             -- 화면 종류: docimpact | agent
  space_key   VARCHAR2(30),                      -- 문서 묶음(4.1). agent 는 NULL
  note        VARCHAR2(400 CHAR),
  hidden      NUMBER(1) DEFAULT 0 NOT NULL,      -- 1 = 목록에서 숨긴다
  sort_order  NUMBER DEFAULT 100
);
```

표가 없는 DB 에서는 코드의 기본 목록(중립 이름 둘)으로 돈다. 고객이 늘면 줄 하나와 문서 묶음 하나를 더한다.

## 4. 문서 영향분석 — 데이터

### 4.1 테이블 (접두어 `DIA_`)

테이블이 정본이고 RDF 는 여기서 만들어 낸다(5절). 문서 본문 조각과 임베딩은 지금의 `VEC_DOC`, `VEC_CHUNK` 를 그대로 쓴다.

| 테이블 | 한 줄 | 주요 컬럼 |
|---|---|---|
| `DIA_KIND` | 문서 종류 계층 | kind_code, parent_code, label, side(EXT, INT) |
| `DIA_TOPIC` | 주제 계층 | topic_code, parent_code, label, hint(낱말) |
| `DIA_DOC` | 문서의 속성 | doc_id(= `VEC_DOC.doc_id`), space_key, side, kind_code, issuer, title, version_label, effective_date, prev_doc_id(앞 판) |
| `DOC_PAGES` | 쪽마다의 원문 | doc_id, page_num, text. 올릴 때 남긴다(7절) |
| `DIA_CLAUSE` | 조항 | clause_id, doc_id, label(제12조), art_no, para_no, title, body, page_from, page_to, parent_id, seq, embedding |
| `DIA_CLAUSE_TOPIC` | 조항의 주제 | clause_id, topic_code, confidence, method |
| `DIA_LINK` | 조항 사이의 관계 | link_id, from_clause_id, to_clause_id, to_doc_id, rel_type, method(RULE, LLM), confidence, evidence(근거 문장), active |
| `DIA_DIFF` | 앞 판과 뒤 판의 조항 대조 | old_doc_id, new_doc_id, old_clause_id, new_clause_id, change(ADDED, CHANGED, DELETED, SAME), similarity |
| `DIA_RUN`, `DIA_RUN_ITEM` | 영향 분석 한 번과 찾은 조항 | run_id, 기준 조항, 방식, 걸린 시간 / clause_id, 방식(LLM, VECTOR, ONTO), 점수, 경로(JSON), 까닭 |
| `DIA_GUIDE` | 개정 안내 | run_id, clause_id, current_text, proposed_text, reason, basis(JSON), elapsed_ms |

- 관계 종류(`rel_type`): `BASED_ON`(근거한다), `DELEGATED_BY`(위임받았다), `CITES`(인용한다). 뒤의 둘은 앞의 하위 종류다.
- 문서 묶음(`space_key`)으로 데모마다 문서를 나눈다. 지금은 하나다.
- 스키마 이름은 적지 않는다(접속 계정의 표). VARCHAR2 는 `CHAR` 단위.

### 4.2 문서 종류와 주제의 계층 (시드)

문서 종류는 공개된 규범 체계를 따라 온전히 넣는다. 문서가 아직 없는 종류도 자리로 보인다.

- 외부 규범: 법률, 시행령, 감독규정(고시), 시행세칙, 가이드라인과 모범규준, 협회 규정과 표준기준, 유관 기관 가이드.
- 내부 규범: 규정, 지침(세칙), 매뉴얼(절차서), 기준과 정책 문서.
- 주제: 내부통제(이해상충 관리, 정보교류차단, 임직원 매매, 내부고발), 운용과 리스크, 상품과 판매, 전자금융과 정보보호, 개인(신용)정보, 업무위탁, 자금세탁방지 등. 세부는 시나리오가 정해지면 다듬는다.

### 4.3 조항 나누기

- 규정 모양의 문서: `제N조(제목)`, `제N조의M`, 항(①②), 호(1. 2.), 부칙, 별표를 규칙으로 나눈다. 조가 기본 단위이고 항은 그 아래에 둔다.
- 규정 모양이 아닌 문서: 번호 붙은 제목 단위로, 그것도 없으면 쪽 단위로 나눈다.
- 임베딩: 조 제목과 본문 앞부분을 조 단위로 넣는다. 지금 모델은 한글 약 1,000자 뒤를 버리므로(실측) 긴 조는 항 단위로도 넣는다.
- **재 볼 것**: 조 단위 임베딩이 "바뀐 조항과 비슷한 조항 찾기"에 맞는지. 지난 측정(08)에서 조 단위 조각은 질문 검색에서 지금 조각보다 낮았지만, 그것은 질문과 조각을 견준 것이고 여기는 조항과 조항을 견준다. 넣기 전에 가상 문서의 정답으로 잰다.

### 4.4 관계와 주제 뽑기

1. 명시 인용은 규칙으로 뽑는다. 「○○기준 제N조」, 「같은 규정 제N조」 같은 문구에서 대상 문서와 조를 찾는다. 근거 문장을 남긴다.
2. 주제는 LLM 이 주제 목록에서 고른다(조항마다 1~2개, 신뢰도와 함께).
3. 명시 인용이 없는 관계(내부 지침이 내부 규정의 어느 조를 구체화하는지)는 LLM 이 후보 조항(같은 주제 + 벡터 상위)을 보고 판단한다. 근거 문장이 없으면 만들지 않는다.
4. LLM 이 실패하면 그 조항은 건너뛰고 건수와 첫 오류를 화면에 싣는다(조용히 넘어가지 않는다).

## 5. RDF 온톨로지

### 5.1 담는 것

| 내용 | 트리플 | 나온 곳 |
|---|---|---|
| 문서 종류 계층 | `:InternalGuideline rdfs:subClassOf :InternalNorm` | `DIA_KIND` |
| 주제 계층 | `:TopicInfoBarrier :broader :TopicConflict` | `DIA_TOPIC` |
| 문서 | `:doc25 rdf:type :AssociationStandard`, 라벨, 시행일, 앞 판 | `DIA_DOC` |
| 조항 | `:c1203 :partOf :doc25`, 라벨, `:hasTopic` | `DIA_CLAUSE`, `DIA_CLAUSE_TOPIC` |
| 관계 | `:c88 :delegatedBy :c1203` | `DIA_LINK`(active 인 것) |
| 규칙 | `:delegatedBy rdfs:subPropertyOf :basedOn`, `:basedOn rdf:type owl:TransitiveProperty`, `:partOf rdfs:domain :Clause` | 고정 |

조항 본문과 임베딩은 넣지 않는다. IRI 의 끝이 테이블의 ID 라서 서로 잇는다.

### 5.2 오브젝트와 반영

- 네트워크 1개(스키마 소유), 원본 그래프 1개, 추론 그래프 2개(RDFS, OWLPRIME). 표본 그래프(6절)는 같은 네트워크에 따로 둔다.
- **반영 = 다시 만들기.** 원본 그래프를 비우고 테이블에서 다시 넣은 뒤 추론 그래프를 다시 만든다. 조항 1,000개 규모에서 넣기 약 9초, 추론 하나에 약 18~24초였다(11절). 화면에는 진행을 SSE 로 보인다.
- 테이블이 바뀌었는데 반영하지 않았으면 화면에 「반영 전 변경 n건」 을 보인다. Oracle 도 원본이 바뀌면 추론 그래프를 `INVALID` 로 표시한다(실측).

### 5.3 읽는 길 — SPARQL 과 SQL 둘 다

이 DB(Autonomous Database)에서 SPARQL 조회(`SEM_MATCH`), SPARQL 갱신, SPARQL 을 SQL 로 바꾸기는 **DB 의 Java 가 켜져 있어야 돈다**. 처음 확인했을 때는 꺼져 있어 `ORA-29538` 이 났고, 2026-12-17 에 켰다(11절). Java 는 한 번 켜면 끌 수 없다(Oracle 문서).

| 길 | 방법 | 쓰는 곳 |
|---|---|---|
| SPARQL | SQL 안에서 `SEM_MATCH` 로 실행한다. 추론은 규칙 이름(`SEM_RULEBASES('RDFS')`)을 주면 붙고, 여러 단계는 경로 표현(`:basedOn+`)으로 묻는다 | 영향 따라가기, 추론 전후 비교, Graph 의 SPARQL 화면. 화면에 보이는 문장이 이것이다 |
| SQL | 네트워크의 뷰(원본 `…#RDFM_<그래프>`, 추론 `…#RDFI_<추론 그래프>`)를 값 테이블(`…#RDF_VALUE$`)과 조인해 읽는다 | 트리플 표(거르기, 쪽 나누기), 건수, 그래프의 이웃 읽기. 그리고 SPARQL 이 Java 오류로 실패했을 때의 대신 길 |

- `SEM_MATCH` 의 SPARQL 문장은 바인드 변수로 못 넘긴다(`ORA-20000 … compile-time constant`, Java 를 켠 뒤에도 같다). 서버가 문장을 리터럴로 조립한다. IRI 는 서버가 테이블 ID(숫자)로 만들고, 화면에서 받은 글은 작은따옴표를 이스케이프해 문자열 안에만 넣는다.
- 새 문장의 첫 실행은 0.1~3.5초, 같은 문장의 다음 실행은 7~8ms 였다(실측). 시연 전에 예시 문장을 한 번씩 돌려 둔다.
- Java 패치가 도는 정기 점검 시간에는 SPARQL 이 `ORA-29548` 로 실패한다(Oracle 문서). 영향 따라가기는 그때 SQL 길로 넘어가고 화면에 그렇게 적는다.
- 모듈은 `app/rdf.py` 하나에 모은다: 네트워크 준비, 반영, 트리플 읽기, 추론 결과 읽기, 영향 따라가기(SPARQL, 실패하면 SQL), SPARQL 실행.

### 5.4 추론이 하는 일

| 규칙 | 효과 | 화면에서 보이는 것 |
|---|---|---|
| 상위 종류(`subClassOf`) | 「내부 규범」 으로 물으면 지침, 매뉴얼 문서까지 | 추론 전 0건, 추론 후 n건 |
| 상위 관계(`subPropertyOf`) | 「근거한다」 로 물으면 위임, 인용까지 | 관계 종류를 하나로 묻는다 |
| 정의역과 치역 | `partOf` 를 가진 것은 조항 | 따로 적지 않은 종류가 생긴다 |
| 전이(OWLPRIME) | A←B←C 이면 C 도 A 에 근거 | 직접 인용하지 않은 하위 문서가 나온다 |

## 6. Graph 메뉴 재편과 RDF

- 메인 메뉴 이름을 「Graph」 로 바꾸고 위에 [Property Graph | RDF] 나눔을 둔다. Property Graph 쪽 화면과 기능은 그대로다(출처 고르기, 시연 모드, 3D와 2D 포함).
  (2026-12-25 갱신: OCI 환경은 2D 구성도만이고 출처 고르기 · 시연 모드는 Graph 에서 뺐다. 예제 SNS 는 3D, 금융은 2D. 「질문」 은 SNS · 금융에도 있다 — 정본은 CLAUDE.md)
- RDF 는 기능 소개 화면이다. 데이터는 **라이브 데모가 만든 문서 온톨로지**와 **작은 표본 그래프** 중에서 고른다. 표본은 문서 없이도 RDF 를 소개할 수 있게 하는 것으로, Property Graph 의 샘플 그래프와 같은 자리다.
- **2026-12-24 — 문서 온톨로지를 데이터로 붙였다.** 화면에서 고르는 이름은 「기본 예제」(위의 표본)와 「문서 온톨로지 — <데모 이름>」, 주소는 `&set=sample|<문서 세트>`. 그래프가 있는 문서 세트만 나온다. 라이브 데모의 「문서 › RDF 그래프」 를 이리로 옮긴 것이다(사용자 결정 — 온톨로지와 RDF 의 소개는 Graph 메뉴에서 하고, 라이브 데모에는 그래프의 기술 정보를 두지 않는다). 나눔 넷의 이름은 같고 안은 다르다: 정의 = 온톨로지 모델 도식 + 그래프의 상태와 동기화 + 생성 SQL, 트리플 = 층 그래프마다, 추론 = 규칙 묶음 하나(OWL2RL)의 전후 비교, SPARQL = 묶음 전체에.
- 문서 온톨로지의 추론 비교는 같은 SPARQL 을 층 그래프에만, 추론까지 든 그래프 묶음에 한 번씩 실행한다. 가상 회사 세트에서(2026-12-24): 외부 조항 하나의 개정에서 여러 단계로 닿는 영향 조항 3건 → 10건, 조항 간 직접 의존 관계 346건 → 1,822건, 내규에 속하는 문서 0건 → 8건, 조항의 책임 부서 0건 → 18건. 처음 실행 0.6 ~ 1.3초, 다시 0.02초. 영향 조항의 질의에는 적재한 관계의 이름을 모두 적었다 — `directlyDependsOn` 만 적으면 추론 없이는 언제나 0건이라 비교가 되지 않는다.

| 안쪽 나눔 | 내용 |
|---|---|
| 정의 | 네트워크, 그래프, 추론 그래프를 만든 문장과 상태(VALID, INVALID), 트리플 건수(원본, 추론). 표본 그래프 만들기와 지우기 |
| 트리플 | 주어, 술어, 목적어 표. 종류(계층, 문서, 조항, 관계)와 찾는 말로 거르기. 추론으로 생긴 것 표시 |
| 추론 | 같은 질문을 「추론 없이」 와 「추론 포함」 으로 나란히 실행(예시 3~4개). 실행한 SQL 을 같이 보인다 |
| 그래프 | 2D. 노드를 누르면 이웃이 펼쳐지고 추론으로 생긴 선은 점선. 일정이 밀리면 가장 먼저 뒤로 미룬다 |
| SPARQL | 예시 질의와 직접 입력(SELECT 만). 규칙(없음, RDFS, OWLPRIME)을 골라 실행하고, 그 SPARQL 이 바뀐 SQL(`SPARQL_TO_SQL`)을 펼쳐 볼 수 있다 |

빼는 것: 3D, 자연어 질문(Select AI 가 RDF 질의를 만드는지 확인하지 못했다).

## 7. Vector Search 와의 연계

- 라이브 데모의 올리기는 지금의 올리기 로직(`upload_document`)을 그대로 부른다. 그래서 그 문서는 Vector Search 의 문서 목록에 올린 문서로 보이고, 거기서 찾고 물을 수 있다.
- 올릴 때 쪽마다의 원문을 `DOC_PAGES` 에 남긴다(Vector Search 에서 올린 것도). 조항 나누기는 이 원문으로 한다.
- 이미 Vector Search 에 올라가 있는 문서는 원문이 없다. 조각의 겹친 부분을 맞춰 원문을 되살려 가져오는 방식을 쓰되, 넣을 때 원본 PDF 와 대조해 본다(미검증). 안 맞으면 다시 올린다.
- Vector Search 에서 문서를 지우면 영향분석의 조항, 관계도 같이 지운다. 확인 창에 그 건수를 적고, RDF 에는 「반영 전 변경」 으로 남는다.
- 문서 화면에서 「Vector Search 에서 보기」(`/vector?sub=search&doc=<id>`)와 「Graph, RDF 에서 보기」 로 넘어간다.

## 8. NL2SQL 예시 질문 묶음

지금 상태(2026-12-17 확인): 예시 질문은 DB(`APP_AI_PRESET`)에 있고 프로필 이름 패턴으로 걸러 보인다. `%SH%` 14건, `%RETAIL%` 10건, 공통 3건, `%SSB%` 10건(맞는 프로필이 없어 어디에도 안 보인다). 화면에는 고른 프로필의 것만 한 목록으로 나와 묶음이 보이지 않는다.

바꿀 것.

- 예시 질문 목록을 묶음 머리글과 함께 보인다: 「이 프로필의 질문」, 「공통 질문」.
- 프리셋 관리에 묶음별 건수를 보이고, 맞는 프로필이 없는 묶음을 따로 표시한다. 그 묶음(SSB 10건)을 지울지는 사용자가 정한다.
- 묶는 기준은 지금처럼 프로필 이름 패턴이다. 데이터셋 단위로 바꾸는 것은 이번 범위가 아니다(13절).

## 9. 처리 흐름

### 9.1 문서 올리기 (SSE)

1. PDF 글 추출, 쪽 원문 저장, 조각과 임베딩(지금 로직).
2. 문서 속성: 종류, 기관, 판, 시행일. 올릴 때 넣거나 첫 쪽에서 LLM 이 어림하고 사람이 고친다.
3. 조항 나누기와 조항 임베딩.
4. 주제와 관계 뽑기(4.4).
5. 같은 문서의 앞 판이 있으면 조항 대조(`DIA_DIFF`).
6. RDF 반영(5.2).

### 9.2 영향 분석

1. 기준 조항을 정한다: 외부 문서의 뒤 판에서 바뀐 조항(신설, 변경). 앞 판이 없으면 고른 조항 전부.
2. 온톨로지: 기준 조항에 근거한 내부 조항을 추론 그래프에서 읽는다(직접, 간접, 단계 수와 경로). 같은 주제의 조항은 약한 후보로 더한다.
3. 벡터: 기준 조항과 글이 비슷한 내부 조항 상위 n개.
4. 합치기: 온톨로지로 찾은 것을 위에, 벡터로만 찾은 것은 「글이 비슷함」 으로 따로 표시한다.
5. 개정 안내: 영향 조항마다 LLM 이 현행, 개정안, 사유, 근거 조항을 만든다. 「사람이 확인할 초안」 으로 표시한다.

개정 안내는 조항마다 LLM 을 부르므로 미리 만들어 `DIA_GUIDE` 에 저장한다. 시연에서는 저장된 결과를 열고, 고른 한 조항만 즉석에서 다시 만든다.

### 9.3 세 방식 비교

- 입력: 기준 조항 하나(또는 자유 질문).
- 세 칸이 차례로 돈다. 칸마다 찾은 조항, 근거, 걸린 시간, LLM 호출 수, 실행한 SQL 을 보인다.
- 가상 내부 문서는 영향 받는 조항을 알고 만든 것이라 **정답표**가 있다. 정답표가 있는 기준 조항에서는 칸마다 맞힌 것, 놓친 것, 잘못 고른 것의 수를 같이 보인다. 정답표가 없는 문서에서는 결과의 차이만 보인다.
- 벡터만으로도 다 찾는 경우를 숨기지 않는다. 차이가 나는 경우와 안 나는 경우를 예시에 둘 다 둔다.

## 10. 화면과 API

### 10.1 고객 데모의 서브탭

| 서브탭 | 내용 |
|---|---|
| 영향 분석 | 단계 카드 넷: 외부 문서와 판 고르기, 바뀐 조항(앞 판과 뒤 판을 나란히), 영향 받는 내부 조항(문서별 묶음, 경로, 근거 문장), 개정 안내(현행과 개정안 표). 옆에 처리 단계와 걸린 시간, 실행한 SQL |
| 세 방식 비교 | 기준 조항 고르기, 세 칸의 결과 |
| 문서 | 문서 목록(외부와 내부, 종류, 판, 조항 수, 관계 수), 올리기, 문서 하나의 조항과 뽑힌 관계(근거 문장, 신뢰도, 끄기), 「RDF 반영」 |

다시 쓰는 부품: `StepList`, `PipelineProgress`, `DiffBlock`, `CompareView`, `SqlBlock`, `ResultTable`, `SessionTabs`, 2D 그래프의 Cytoscape.

### 10.2 API (초안)

| 묶음 | 엔드포인트 |
|---|---|
| 라이브 데모 | `GET /api/live/demos` |
| 문서 | `GET /api/di/docs`, `POST /api/di/docs/upload`(SSE), `PUT /api/di/docs/{id}`, `DELETE /api/di/docs/{id}`, `GET /api/di/docs/{id}/clauses`, `PUT /api/di/links/{id}`(끄기) |
| 분류 | `GET /api/di/kinds`, `GET /api/di/topics` |
| 영향 분석 | `GET /api/di/diff?old=&new=`, `POST /api/di/impact`(SSE), `GET /api/di/runs/{id}`, `POST /api/di/guide`(한 조항) |
| 세 방식 비교 | `POST /api/di/compare`(SSE) |
| RDF | `GET /api/rdf/meta`, `GET /api/rdf/triples`, `GET /api/rdf/infer/queries`, `POST /api/rdf/infer/compare`, `POST /api/rdf/neighbors`, `POST /api/rdf/sync`(SSE), `POST /api/rdf/sample/create`, `POST /api/rdf/sample/drop`, `POST /api/rdf/sparql` |

모듈: `app/rdf.py`, `app/docimpact.py`, `app/doc_clauses.py`, `app/routers/live.py`, `app/routers/rdf.py`. 프런트는 `pages/Live.vue`, `pages/live/`, `pages/graph/rdf/`, `stores/live.ts`, `stores/rdf.ts`, `lib/live.ts`, `lib/rdf.ts`.

## 11. 기술 확인 결과 (2026-12-17, 이 DB 에서 실행)

시험용 네트워크를 만들어 확인하고 모두 지웠다(남은 오브젝트 0).

| 항목 | 결과 |
|---|---|
| DB 버전 | 23.26.4.1.0 |
| RDF 패키지 | `SEM_APIS` 는 `MDSYS.RDF_APIS` 의 공개 동의어. 앱 계정에 실행 권한 있음 |
| 네트워크 만들기 | 됨. 테이블스페이스 `DATA`, 약 18초. 부속 오브젝트 약 140개가 `<네트워크>#…` 이름으로 생긴다 |
| 그래프 만들기 | 됨. 약 2초 |
| 트리플 넣기 | 뷰(`…#RDFT_<그래프>`)에 `SDO_RDF_TRIPLE_S` 로 INSERT. 3,499건에 8.7초. 한글 라벨 저장과 읽기 됨 |
| SPARQL 로 넣기 | Java 를 켜기 전에는 `ORA-29538: Java not installed`. 켠 뒤 됨(한 건 250ms) |
| 추론 | RDFS, OWLPRIME, OWL2RL 모두 됨. 트리플 36건에서 13~22초, 3,535건에서 RDFS 18초(추론 2,601건), OWLPRIME 24초(추론 2,000건). 크기보다 고정 시간이 크다 |
| 원본이 바뀐 뒤 | 추론 그래프와 컬렉션이 `INVALID` 가 된다. 같은 이름으로 다시 만들면 된다(24초) |
| 컬렉션 만들기 | 됨 |
| SPARQL 조회(`SEM_MATCH`) | Java 를 켜기 전에는 안 됨. 켠 뒤 됨: 추론 없이, RDFS, OWLPRIME, 경로 표현(`+`), 한글 라벨 FILTER. 새 문장의 첫 실행 0.1~3.5초, 다음부터 7~8ms. 문장은 리터럴이어야 한다(바인드는 켠 뒤에도 `ORA-20000`) |
| SPARQL 을 SQL 로 | Java 를 켠 뒤 됨 |
| **Java 켜기** | 앱 계정으로 `DBMS_CLOUD_ADMIN.ENABLE_FEATURE(feature_name => 'JAVAVM')` 실행(바로 끝남) → 콘솔에서 DB 다시 시작 → 다시 뜬 뒤 `DBA_REGISTRY` 의 JAVAVM 이 LOADING 이다가 약 2분 30초 뒤 VALID. 그 직후 40초쯤은 SPARQL 이 `ORA-29540`(RDF 의 Java 클래스가 아직 없음)이었고 그 뒤 돌았다 |
| 켠 뒤의 앱 | Mac 과 운영 화면 모두 DB 에 다시 붙었다. 벡터 검색, Select AI 가 돈다(다시 시작 뒤 첫 벡터 검색은 모델을 다시 올리느라 15초) |
| SQL 로 읽기 | 됨. 원본과 추론 뷰를 값 테이블과 조인. 영향 조항 한 번 읽기 38ms, 재귀 SQL(단계 수 포함) 31~53ms |
| 지우기 | `DROP_RDF_NETWORK(cascade)` 약 5초 |

확인하지 못한 것: Select AI 가 RDF 질의를 만드는지, Agent 의 사용자 함수 툴이 이 DB 에서 도는지(주 경로가 아니라 뒤로 미뤘다), 조항 1,000개 규모에서의 SPARQL 속도(SQL 길은 그 규모에서 쟀다).

## 12. 미정

1. ~~DB 의 Java 를 켤지~~ 2026-12-17 에 켰다(사용자 결정).
2. 「자연어 처리만」 의 정의(1절의 해석이 맞는지).
3. 시나리오와 문서: 어느 외부 문서의 어떤 개정인지, 가상 내부 문서의 목록과 규모(어림: 외부 10건 안팎, 내부 20건 안팎, 조항 1,000개 수준).
4. 맞는 프로필이 없는 예시 질문 묶음(SSB 10건)을 지울지.
5. 운영 배포 시점.

## 13. 이번에 하지 않는 것

- 사람이 관계를 승인하는 검토 화면, 은행 사례식의 정형 데이터 결합.
- HWP, HWPX 올리기(PDF 만).
- 부서 단위 권한, 문서 암호화, 대량 문서.
- NL2SQL 을 업종별 데이터셋 묶음으로 바꾸는 일(테이블과 데이터 올리기, 주석 세트를 DB 로 옮기기, LLM 으로 스키마 초안 만들기). 의견만 정리했고 워크샵 뒤에 다시 본다.
- AI Agent 에게 영향 분석을 맡기는 길. 주 경로는 앱이 순서대로 부른다(재현성과 응답 시간 때문).

## 14. 진행 순서

| 단계 | 기간(안) | 할 일 | 끝난 모습 |
|---|---|---|---|
| 0 | 12/17 | 기술 확인, 설계서 초안 | 이 문서 |
| 1 | ~12/19 | 메뉴 뼈대: Graph 재편, 라이브 데모 목록, AI Agent 이동, 옛 주소 넘기기 | 기존 화면이 새 자리에서 그대로 돈다. 테스트 통과 — **12/17 넣음** |
| 2 | ~12/23 | `app/rdf.py`, 표본 그래프, Graph, RDF 의 정의, 트리플, 추론, SPARQL | 문서 없이 RDF 를 소개할 수 있다 — **12/17 넣음**(네트워크 이름 `DEMO_RDF`, 표본 그래프 `RDF_SAMPLE`) |
| 3 | ~12/27 | 테이블, 올리기와 조항 나누기, 주제와 관계 뽑기, RDF 반영, 문서 화면 | 문서를 올리면 조항과 관계가 보이고 Vector Search 와 Graph 에서도 보인다 |
| 4 | ~12/31 | 영향 분석, 개정 안내, 세 방식 비교 | 시나리오 하나가 끝까지 돈다 |
| 5 | ~1/3 | 가상 내부 문서 전부 적재, 정답표로 측정, 다른 문서로 시험, NL2SQL 묶음, 2D 그래프 | 시연 대본의 링크가 다 돈다 |
| 6 | ~1/5 | 문서와 매뉴얼, 운영 배포, 리허설 | 운영 화면에서 리허설 |

우선순위는 라이브 데모, Graph 의 RDF, NL2SQL 순이다. 시나리오 문서는 3단계가 끝나기 전에 있어야 한다.

## 15. 위험

| 위험 | 대비 |
|---|---|
| 가상 문서로 만든 결과가 짜 맞춘 것처럼 보인다 | 외부 문서는 실제 것, 정답표와 놓친 것을 그대로 보인다, 시연 중 처음 보는 문서를 한 건 올린다 |
| LLM 이 뽑은 관계가 틀린다 | 근거 문장이 없으면 만들지 않는다, 신뢰도 표시, 화면에서 끄기, 정답표로 재고 숫자를 적는다 |
| 응답이 느리다 | 개정 안내는 미리 만들어 저장, 즉석 실행은 한 조항만, RDF 읽기는 수십 ms |
| 반영에 30초 넘게 걸린다 | 올릴 때 한 번, 진행 표시. 시연 중에는 미리 반영된 상태로 시작 |
| Mac 과 운영이 같은 DB | 테스트는 따로 이름 붙인 묶음과 표본 그래프만 만들고 지운다. 시연용 네트워크와 문서는 테스트가 건드리지 않는다 |
| Java 패치 시간에 SPARQL 이 실패한다 | 영향 따라가기는 SQL 길로 넘어간다. 시연 시각이 정기 점검 시간과 겹치는지 미리 본다 |
| 일정 | 2D 그래프, NL2SQL 묶음 순으로 뒤로 미룬다 |
