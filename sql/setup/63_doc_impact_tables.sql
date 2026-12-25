-- 63_doc_impact_tables.sql — ⑦ 라이브 데모 › 문서 변경 영향도 분석의 테이블 (2026-12-23, 설계 docs/design/10 6.2)
--
-- 테이블이 정본이고 RDF 그래프는 여기서 만든다(app/di_graph.py). 네 무리다:
--   ① 문서 세트와 사전  DIA_SPACE · DIA_SCOPE · DIA_SCOPE_DISJOINT · DIA_ORG · DIA_TOPIC
--   ② 문서와 조문       DIA_DOC · DIA_PROV · DIA_CLAUSE                                  ← 올릴 때 규칙이 채운다(app/di_split.py)
--   ③ 추출한 사실       DIA_LINK · DIA_TERM · DIA_TERM_REL · DIA_TERM_USE · DIA_REQ · DIA_REQ_LINK · DIA_CLAUSE_TAG
--                       ← 규칙이 채우고(app/di_cite.py · di_terms.py · di_reqs.py) LLM 과 사람이 더한다. 줄마다 층(layer)을 적는다
--   ④ 개정과 답         DIA_REVISION · DIA_CHANGE                                       ← 개정판 비교가 채운다(app/di_diff.py)
--                       DIA_EDGE                                                       ← 그래프를 만든 뒤 채운다(app/di_sync.py)
--                       DIA_SCENARIO · DIA_ANSWER                                       ← 뒤 단계가 채운다(정답표)
--
-- 테이블 주석의 정본은 app/table_catalog.py 다(2026-12-26) — 서버가 기동할 때 여기의 COMMENT 를 그 글로 바꾼다. 컬럼 주석과 Annotation 은 scripts/di_select_ai.py 가 등록한다.
--
-- 규칙:
--   · 스키마 이름을 적지 않는다(접속 계정의 테이블). 글 컬럼은 CHAR 단위.
--   · **버전마다 한 줄**이다 — 조문(DIA_CLAUSE) · 용어(DIA_TERM) · 요건(DIA_REQ)은 문서의 버전(DIA_DOC)에 딸리고, 버전이 바뀌어도 같은 것은
--     ID 열(prov_id · term_key · req_key)이 같다. 그래프의 이름(IRI)은 이 ID 로 만든다.
--     ID 는 개정판 비교가 정한다(DIA_DOC.aligned = 1). 그 전까지 prov_id 는 비어 있고 term_key · req_key 는 그 버전에서의 자리로 지은
--     임시 이름이다 — aligned = 0 인 버전을 그래프에 넣지 않는다.
--   · 인용은 **글을 쓴 때의 버전**의 조문을 가리킨다(dst_clause_id) — 2025년 버전이 적은 「제4호」 는 그때의 제4호다.
--   · 층(layer): RULE = 규칙이 글에서 추출했다 · LLM = LLM 이 읽어 냈다 · HUMAN = 사람이 넣었거나 고쳤다. 그래프의 층도 이것으로 정한다.
--   · 문서를 지우면 그 버전의 조문과 추출한 사실이 같이 지워진다(ON DELETE CASCADE). 다른 문서가 그 조문을 가리킨 인용은 대상만 비운다(SET NULL).
--   · ② Vector Search 의 VEC_DOC · VEC_CHUNK 는 건드리지 않는다 — DIA_DOC.vec_doc_id 로 잇기만 한다.
-- 2026-12-23 이 DB 에 적용했다(문장 39개). 넣고 읽는 코드는 app/di_store.py, 원고 폴더를 넣는 스크립트는 scripts/di_load.py.
-- 같은 날 개정판 비교를 저장하면서 바꾼 것(아래 정의에는 들어 있다. 먼저 만든 DB 라면 이 문장들):
--   ALTER TABLE dia_revision ADD (layer VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')), notes CLOB CHECK (notes IS JSON));
--   ALTER TABLE dia_change ADD (note VARCHAR2(1000 CHAR));
--   ALTER TABLE dia_change MODIFY (change_key VARCHAR2(140), refers VARCHAR2(4000));
--   ALTER TABLE dia_revision DROP CONSTRAINT <from_doc_id 의 외래 키>;
--   ALTER TABLE dia_revision ADD CONSTRAINT dia_revision_from_fk FOREIGN KEY (from_doc_id) REFERENCES dia_doc ON DELETE SET NULL;
-- 같은 날 그래프 반영(app/di_sync.py)을 붙이면서 더한 열 둘(아래 정의에는 들어 있다):
--   ALTER TABLE dia_space ADD (graph_started_at TIMESTAMP);
--   ALTER TABLE dia_doc ADD (graph_role VARCHAR2(6) CHECK (graph_role IN ('BASE', 'CHANGE')));
-- 멱등이 아니다(표가 있으면 ORA-00955). 원복: 64_doc_impact_tables_rollback.sql

-- ── ① 문서 세트와 사전 ─────────────────────────────────────────────────────────────
CREATE TABLE dia_space (
  space_key      VARCHAR2(30) PRIMARY KEY,                -- APP_DEMO.space_key 가 가리킨다. 영문 소문자 · 숫자 · 밑줄
  label          VARCHAR2(100 CHAR) NOT NULL,
  graph_prefix   VARCHAR2(20) NOT NULL UNIQUE,            -- 그래프 이름의 머리 DI_<코드> (app/di_graph.Space.prefix)
  company_key    VARCHAR2(30),                            -- 회사(그래프의 이름)
  company_label  VARCHAR2(100 CHAR),
  licenses       VARCHAR2(1000) CHECK (licenses IS JSON), -- 회사가 하는 업무 범위(범위 키의 목록) — 「해당 없음」 을 가린다
  approvals      VARCHAR2(1000) CHECK (approvals IS JSON),-- 문서 종류 → 승인 기구
  llm_extract    NUMBER(1) DEFAULT 0 NOT NULL,            -- LLM 으로 추출 켬(1) · 끔(0)
  onto_version   VARCHAR2(40),                            -- 그래프에 반영한 어휘의 버전(app/di_onto)
  graph_status   VARCHAR2(20) DEFAULT 'NONE' NOT NULL,    -- NONE | BUILDING | READY | STALE(테이블이 그래프보다 새롭다) | FAILED
  graph_started_at TIMESTAMP,                             -- BUILDING 이면 만들기 시작한 때(UTC) — 끊긴 만들기를 가려낸다
  graph_built_at TIMESTAMP,                               -- 마지막으로 다 만든 때(UTC)
  graph_note     VARCHAR2(1000 CHAR),
  note           VARCHAR2(400 CHAR),
  created_at     TIMESTAMP DEFAULT SYSTIMESTAMP
);
COMMENT ON TABLE dia_space IS '문서 변경 영향도 분석 — 문서 세트. 세트 하나 = 그래프 한 벌(app/di_graph.py)';

CREATE TABLE dia_scope (
  space_key   VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  scope_key   VARCHAR2(40) NOT NULL,                      -- sc_PublicFund
  label       VARCHAR2(100 CHAR) NOT NULL,
  aliases     VARCHAR2(1000 CHAR) CHECK (aliases IS JSON),-- 글에서 쓰는 다른 이름 — 규칙이 사전으로 쓴다
  broader_key VARCHAR2(40),
  CONSTRAINT dia_scope_pk PRIMARY KEY (space_key, scope_key)
);
CREATE TABLE dia_scope_disjoint (
  space_key VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  scope_a   VARCHAR2(40) NOT NULL,
  scope_b   VARCHAR2(40) NOT NULL,
  CONSTRAINT dia_scope_disjoint_pk PRIMARY KEY (space_key, scope_a, scope_b)
);
CREATE TABLE dia_org (
  space_key  VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  org_key    VARCHAR2(40) NOT NULL,                       -- U_comp(부서) · R_compliance(역할)
  org_kind   VARCHAR2(10) NOT NULL CHECK (org_kind IN ('ORG', 'ROLE')),
  label      VARCHAR2(100 CHAR) NOT NULL,
  aliases    VARCHAR2(1000 CHAR) CHECK (aliases IS JSON),
  member_of  VARCHAR2(40),                                -- 역할이 속한 부서
  CONSTRAINT dia_org_pk PRIMARY KEY (space_key, org_key)
);
CREATE TABLE dia_topic (
  space_key   VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  topic_key   VARCHAR2(40) NOT NULL,
  label       VARCHAR2(100 CHAR) NOT NULL,
  broader_key VARCHAR2(40),
  CONSTRAINT dia_topic_pk PRIMARY KEY (space_key, topic_key)
);

-- ── ② 문서와 조문 ─────────────────────────────────────────────────────────────
CREATE TABLE dia_doc (
  doc_id        NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  space_key     VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  doc_code      VARCHAR2(20) NOT NULL,                    -- 문서 계열의 코드(그래프의 이름에 쓴다) — 버전이 바뀌어도 같다
  version_label VARCHAR2(20) NOT NULL,                    -- 버전 = 시행일(YYYY-MM-DD). 계열 안의 차례는 이 값의 순서다
  title         VARCHAR2(300 CHAR) NOT NULL,
  short_title   VARCHAR2(100 CHAR),                       -- 줄인 이름 — 인용 풀기가 문서 이름으로 알아본다
  aliases       VARCHAR2(1000 CHAR) CHECK (aliases IS JSON), -- 그 밖의 다른 이름
  kind          VARCHAR2(40) NOT NULL,                    -- 어휘의 문서 종류(app/di_onto): Act … SROStandard · InternalRegulation · InternalGuideline · InternalManual · InternalForm
  internal      NUMBER(1) NOT NULL,                       -- 1 = 내부 문서
  numbering     VARCHAR2(10) DEFAULT 'article' NOT NULL CHECK (numbering IN ('article', 'decimal')),
  partial       NUMBER(1) DEFAULT 0 NOT NULL,             -- 1 = 일부 조문만 실었다(없는 번호를 가리킨 인용이 잘못이 아니다)
  owner_org     VARCHAR2(40),
  scopes        VARCHAR2(1000) CHECK (scopes IS JSON),    -- 문서가 따르는 범위
  filename      VARCHAR2(500 CHAR),
  pages         NUMBER,
  text_hash     VARCHAR2(64),
  vec_doc_id    NUMBER,                                   -- VEC_DOC.doc_id — ② Vector Search 에 올린 같은 문서. FK 를 걸지 않는다(거기서 지워도 여기는 남는다)
  status        VARCHAR2(20) DEFAULT 'LOADED' NOT NULL,   -- LOADED(조문까지) | EXTRACTED(규칙으로 추출) | FAILED
  aligned       NUMBER(1) DEFAULT 0 NOT NULL,             -- 1 = 개정판 비교를 마쳤다(조문 · 용어 · 요건의 ID 가 정해졌다). 다시 추출하면 0
  graph_role    VARCHAR2(6) CHECK (graph_role IN ('BASE', 'CHANGE')),        -- 그래프에서의 자리: BASE = 기준 버전(구조 · 관계 · 속성 층) · CHANGE = 그 뒤의 개정(변경 층) · 비었으면 그래프에 없다
  notes         CLOB CHECK (notes IS JSON),               -- 조문을 나누면서 적은 것(같은 자리가 두 번, 건너뛴 번호 …)
  loaded_at     TIMESTAMP DEFAULT SYSTIMESTAMP,
  CONSTRAINT dia_doc_uk UNIQUE (space_key, doc_code, version_label)
);
COMMENT ON TABLE dia_doc IS '문서 변경 영향도 분석 — 문서의 버전. 한 계열(doc_code)에 버전이 여럿이다';

CREATE TABLE dia_prov (
  prov_id      NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  space_key    VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  doc_code     VARCHAR2(20) NOT NULL,
  prov_key     VARCHAR2(120) NOT NULL,                    -- 조문 ID = 처음 나온 버전에서의 자리(a7_p1_i2, 이미 쓴 이름이면 v2 …). 그래프의 이름은 d:<doc_code>_<prov_key>
  first_version VARCHAR2(20) NOT NULL,                    -- 처음 나온 버전
  CONSTRAINT dia_prov_uk UNIQUE (space_key, doc_code, prov_key)
);
COMMENT ON TABLE dia_prov IS '조문 ID — 번호가 밀려도, 글이 바뀌어도 같은 조문이면 한 줄이다(개정판 비교가 정한다). 정본 app/di_diff.py';

CREATE TABLE dia_clause (
  clause_id   NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id      NUMBER NOT NULL REFERENCES dia_doc ON DELETE CASCADE,
  prov_id     NUMBER REFERENCES dia_prov ON DELETE SET NULL,                 -- 개정판 비교가 채운다
  addr        VARCHAR2(120) NOT NULL,                     -- 이 버전에서의 자리(설계 4.3): a7_p1_i2 · a2-42b2 · ad20261015_a1 · n12-1_u1 · xt1
  parent_id   NUMBER REFERENCES dia_clause ON DELETE CASCADE,
  seq         NUMBER NOT NULL,                            -- 문서 안의 차례
  kind        VARCHAR2(20) NOT NULL,                      -- Article | Paragraph | Item | SubItem | SubSubItem | Addendum | Annex (app/di_split)
  num_label   VARCHAR2(60 CHAR),                          -- 번호 이름표(제7조 · 제1항 · 제2호 · 가목)
  marker      VARCHAR2(400 CHAR),                         -- 글에 적힌 머리 그대로(제7조(심의) · ① · 2. · 가.)
  title       VARCHAR2(300 CHAR),
  part        VARCHAR2(200 CHAR),                         -- 든 편 · 장 · 절 · 관의 머리
  chapter     VARCHAR2(200 CHAR),
  section     VARCHAR2(200 CHAR),
  subsection  VARCHAR2(200 CHAR),
  body        CLOB,                                       -- 그 단위 스스로의 글(아랫단위의 글은 뺀다)
  page_from   NUMBER,
  text_hash   VARCHAR2(64),                               -- 글의 해시(빈칸은 빼고)
  tomb        NUMBER(1) DEFAULT 0 NOT NULL,               -- 1 = 「삭제」 만 남은 자리
  CONSTRAINT dia_clause_uk UNIQUE (doc_id, addr)
);
CREATE INDEX dia_clause_prov_ix ON dia_clause (prov_id);
CREATE INDEX dia_clause_parent_ix ON dia_clause (parent_id);
COMMENT ON TABLE dia_clause IS '버전마다의 조문 단위(조 · 항 · 호 · 목 · 부칙 · 별표). 정본 app/di_split.py';

-- ── ③ 추출한 사실 ───────────────────────────────────────────────────────────────
CREATE TABLE dia_link (
  link_id       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id        NUMBER NOT NULL REFERENCES dia_doc ON DELETE CASCADE,        -- 인용한 쪽의 버전
  src_clause_id NUMBER NOT NULL REFERENCES dia_clause ON DELETE CASCADE,
  rel_type      VARCHAR2(20) NOT NULL,                    -- basedOn | delegatedBy | appliesMutatis | exceptionTo | formFor | cites | citesDocument | implements(글에 인용이 없는 이행 — LLM)
                                                          -- partial = 새 의무의 일부만 정해 둔 내부 조문(LLM — why 에 빠진 것). 공백의 답에 곁들이고 그래프에는 넣지 않는다
  status        VARCHAR2(10) DEFAULT 'ok' NOT NULL CHECK (status IN ('ok', 'outside', 'missing')),
                                                          -- outside = 문서 세트 밖의 문서 · missing = 문서는 있는데 그 번호가 없다
  dst_doc_code  VARCHAR2(20),                             -- 문서 세트 안의 문서면 그 코드
  dst_doc_name  VARCHAR2(300 CHAR),                       -- 글에 적힌 문서 이름(약칭은 풀어서) — 세트 밖의 문서는 이것뿐이다
  dst_clause_id NUMBER REFERENCES dia_clause ON DELETE SET NULL,             -- 글을 쓴 때의 버전의 조문. 비었으면 문서만 가리켰거나 못 찾았다
  cited_as      VARCHAR2(400 CHAR),                       -- 인용 문구 그대로
  dst_version   VARCHAR2(20),                             -- 번호를 읽은 대상 문서의 버전(못 찾았을 때도 어느 버전에서 찾았는지 남긴다)
  span_start    NUMBER,                                   -- 조문의 글(body) 안의 자리
  span_end      NUMBER,
  layer         VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  why           VARCHAR2(200 CHAR),                       -- 관계의 종류를 정한 까닭(규칙: 「에 따라」 · 윗문서의 조문 …  LLM: 한 줄 설명)
  evidence      VARCHAR2(1000 CHAR),                      -- 근거 문장
  confidence    NUMBER,
  active        NUMBER(1) DEFAULT 1 NOT NULL              -- 0 = 사람이 뺐다(지우지 않는다 — 다시 추출해도 되살아나지 않게)
);
CREATE INDEX dia_link_src_ix ON dia_link (src_clause_id);
CREATE INDEX dia_link_dst_ix ON dia_link (dst_clause_id);
CREATE INDEX dia_link_doc_ix ON dia_link (doc_id);
COMMENT ON TABLE dia_link IS '조문 사이의 관계와 문서 인용 — 문서 세트 밖의 문서를 가리킨 것도 남긴다. 정본 app/di_cite.py';

CREATE TABLE dia_term (
  term_id       NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id        NUMBER NOT NULL REFERENCES dia_doc ON DELETE CASCADE,        -- 정의한 문서의 버전
  term_key      VARCHAR2(120) NOT NULL,                   -- 용어 ID(버전이 바뀌어 이름이 달라져도 같다) — 그래프의 이름. <처음 정의한 조문 ID>_w<차례>
  label         VARCHAR2(100 CHAR) NOT NULL,              -- 이 버전에서의 이름
  aliases       VARCHAR2(1000 CHAR) CHECK (aliases IS JSON),
  def_clause_id NUMBER NOT NULL REFERENCES dia_clause ON DELETE CASCADE,
  valid_scope   VARCHAR2(12) DEFAULT 'doc' NOT NULL,      -- 통하는 자리: doc | part | chapter | section | subsection | article
  how           VARCHAR2(12) NOT NULL,                    -- definition(정의 조의 호 · 괄호 안의 정의 「이름(…을 말한다. 이하 같다)」) | abbrev(본문 안의 약칭)
  span_start    NUMBER,
  span_end      NUMBER,
  layer         VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  CONSTRAINT dia_term_uk UNIQUE (doc_id, term_key)
);
CREATE TABLE dia_term_rel (
  term_id    NUMBER NOT NULL REFERENCES dia_term ON DELETE CASCADE,
  rel_type   VARCHAR2(16) NOT NULL CHECK (rel_type IN ('adoptsTerm', 'definedUsing')),
  to_term_id NUMBER NOT NULL REFERENCES dia_term ON DELETE CASCADE,          -- 글을 쓴 때의 버전의 용어
  layer      VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  CONSTRAINT dia_term_rel_pk PRIMARY KEY (term_id, rel_type, to_term_id)
);
CREATE TABLE dia_term_use (
  clause_id  NUMBER NOT NULL REFERENCES dia_clause ON DELETE CASCADE,
  term_id    NUMBER NOT NULL REFERENCES dia_term ON DELETE CASCADE,
  span_start NUMBER,
  span_end   NUMBER,
  named      NUMBER(1) DEFAULT 0 NOT NULL,                -- 1 = 문서 이름으로만 가리킨 다른 문서의 용어(「○○규정에서 정한 투자광고」)
  layer      VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  CONSTRAINT dia_term_use_pk PRIMARY KEY (clause_id, term_id)
);
CREATE INDEX dia_term_use_term_ix ON dia_term_use (term_id);
COMMENT ON TABLE dia_term IS '버전마다의 용어(정의 · 약칭)와 통하는 자리. 정본 app/di_terms.py';

CREATE TABLE dia_req (
  req_id     NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_id     NUMBER NOT NULL REFERENCES dia_doc ON DELETE CASCADE,
  clause_id  NUMBER NOT NULL REFERENCES dia_clause ON DELETE CASCADE,
  req_key    VARCHAR2(120) NOT NULL,                      -- 요건 ID — 그래프의 이름. <처음 적은 조문 ID>_q<차례>
  kind       VARCHAR2(12) NOT NULL,                       -- Deadline | LeadTime | Frequency | Retention | Limit | Threshold | Tenure | Quorum | Duty
  direction  VARCHAR2(8),                                 -- AtMost | AtLeast | Exactly(남의 값을 옮겨 적었다 — 뜻이라 LLM 이나 사람이 정한다)
  value      NUMBER,                                      -- 비었으면 값이 없는 의무(Duty)이거나 값을 다른 문서에 맡겼다
  unit_of    VARCHAR2(12),                                -- BusinessDay | Day | Month | Year | PerYear | PerQuarter | Percent | KRW | Count
  label      VARCHAR2(200 CHAR),                          -- 요건의 이름(무엇에 대한 것인가 — LLM 이나 사람)
  text       VARCHAR2(400 CHAR),                          -- 원문 표현(「5영업일 전까지」)
  span_start NUMBER,
  span_end   NUMBER,
  implicit   NUMBER(1) DEFAULT 0 NOT NULL,                -- 1 = 문구에 숫자가 없다(「분기마다」)
  layer      VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  active     NUMBER(1) DEFAULT 1 NOT NULL,
  CONSTRAINT dia_req_uk UNIQUE (doc_id, req_key)
);
CREATE INDEX dia_req_clause_ix ON dia_req (clause_id);
CREATE TABLE dia_req_link (
  req_id    NUMBER NOT NULL REFERENCES dia_req ON DELETE CASCADE,
  rel_type  VARCHAR2(12) DEFAULT 'implements' NOT NULL CHECK (rel_type IN ('implements', 'defersTo')),
  to_req_id NUMBER NOT NULL REFERENCES dia_req ON DELETE CASCADE,            -- 글을 쓴 때의 버전의 요건
  layer     VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  why       VARCHAR2(200 CHAR),
  active    NUMBER(1) DEFAULT 1 NOT NULL,
  CONSTRAINT dia_req_link_pk PRIMARY KEY (req_id, rel_type, to_req_id)
);
COMMENT ON TABLE dia_req IS '버전마다의 요건(기한 · 주기 · 보존 기간 …). 숫자 표현은 규칙이, 뜻과 이행은 LLM 이. 정본 app/di_reqs.py';

CREATE TABLE dia_clause_tag (
  clause_id  NUMBER NOT NULL REFERENCES dia_clause ON DELETE CASCADE,
  tag_kind   VARCHAR2(8) NOT NULL CHECK (tag_kind IN ('ROLE', 'SCOPE', 'TOPIC')),
  tag_key    VARCHAR2(40) NOT NULL,                       -- DIA_ORG · DIA_SCOPE · DIA_TOPIC 의 키
  text       VARCHAR2(200 CHAR),                          -- 글에 적힌 말
  span_start NUMBER,
  span_end   NUMBER,
  is_subject NUMBER(1) DEFAULT 0 NOT NULL,                -- 역할이 주어 자리에 있다(책임 역할의 후보)
  confirmed  NUMBER(1) DEFAULT 0 NOT NULL,                -- 1 = 그래프에 넣는다(책임 역할 · 따르는 범위 · 주제로 확정 — LLM 이나 사람). 규칙이 찾은 것은 후보다
  layer      VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  CONSTRAINT dia_clause_tag_pk PRIMARY KEY (clause_id, tag_kind, tag_key)
);
COMMENT ON TABLE dia_clause_tag IS '조문의 역할 · 적용 범위 · 주제. 규칙은 사전의 이름이 나온 자리를 후보로 적고, 뜻은 LLM 이나 사람이 확정한다';

-- ── ④ 개정과 답 ────────────────────────────────────────────
CREATE TABLE dia_revision (
  revision_id  NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  space_key    VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  rev_key      VARCHAR2(60) NOT NULL,                     -- 그래프의 이름 rev_<doc_code>_<버전의 숫자>
  doc_code     VARCHAR2(20) NOT NULL,
  from_doc_id  NUMBER,                                    -- 앞 버전. 지우면 비워 두고(개정의 이름과 시나리오는 남는다) 다시 비교할 때 새 앞 버전으로 채운다
  to_doc_id    NUMBER NOT NULL REFERENCES dia_doc ON DELETE CASCADE,
  label        VARCHAR2(200 CHAR),                        -- 개정의 이름(문서를 올리는 사람이 넣는다)
  effective    VARCHAR2(20),                              -- 시행일 — 부칙에서 읽은 것 또는 사람이 넣은 것
  layer        VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),   -- HUMAN = 이름이나 시행일을 사람이 넣었다(다시 비교해도 지킨다)
  notes        CLOB CHECK (notes IS JSON),                -- 사람이 확인할 것(부칙에서 못 읽은 시행 조건 · 글의 개정 표시와 어긋나는 곳 …)
  CONSTRAINT dia_revision_uk UNIQUE (space_key, rev_key),
  CONSTRAINT dia_revision_from_fk FOREIGN KEY (from_doc_id) REFERENCES dia_doc ON DELETE SET NULL
);
CREATE TABLE dia_change (
  change_id     NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  revision_id   NUMBER NOT NULL REFERENCES dia_revision ON DELETE CASCADE,
  change_key    VARCHAR2(140) NOT NULL,                   -- <조문 ID>_add|mod|del|num[n] — 다시 비교해도 같은 이벤트는 같은 이름이다
  prov_id       NUMBER NOT NULL REFERENCES dia_prov ON DELETE CASCADE,       -- 바뀐 조문(조문 ID)
  old_clause_id NUMBER REFERENCES dia_clause ON DELETE SET NULL,
  new_clause_id NUMBER REFERENCES dia_clause ON DELETE SET NULL,
  change_type   VARCHAR2(12) NOT NULL,                    -- Added | Amended | Repealed | Renumbered (app/di_onto)
  aspects       VARCHAR2(400) CHECK (aspects IS JSON),    -- 무엇이 바뀌었나(ValueChanged · DutyAdded · TermChanged …). 비었으면 규칙으로 정하지 못했다
  req_key       VARCHAR2(120),
  term_key      VARCHAR2(120),
  old_value     NUMBER,
  new_value     NUMBER,
  old_label     VARCHAR2(200 CHAR),
  new_label     VARCHAR2(200 CHAR),
  effective     VARCHAR2(20),
  effective_for VARCHAR2(200 CHAR),
  refers        VARCHAR2(4000) CHECK (refers IS JSON),    -- 이 변경이 새로 적은 관계의 대상(<doc_code>_<조문 ID>)
  note          VARCHAR2(1000 CHAR),                      -- 그렇게 본 까닭(「값: 5년 이상 → 7년 이상」 · 「단서 삭제: …」)
  layer         VARCHAR2(10) DEFAULT 'RULE' NOT NULL CHECK (layer IN ('RULE', 'LLM', 'HUMAN')),
  CONSTRAINT dia_change_uk UNIQUE (revision_id, change_key)
);
COMMENT ON TABLE dia_change IS '개정의 변경 이벤트 — 개정판 비교가 만든다. 정본 app/di_diff.py';

CREATE TABLE dia_edge (
  space_key VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  src       VARCHAR2(160) NOT NULL,                       -- 기대는 쪽(그래프의 짧은 이름 d:R01_a31)
  rel       VARCHAR2(40) NOT NULL,
  dst       VARCHAR2(160) NOT NULL,                       -- 받는 쪽
  origin    VARCHAR2(4) NOT NULL CHECK (origin IN ('REL', 'LLM', 'INF')),   -- 적힌 층(규칙 · LLM) 또는 추론이 만든 것
  via_llm   NUMBER(1) DEFAULT 0 NOT NULL,                 -- LLM 이 읽어 낸 사실에 기대는가
  rule      VARCHAR2(20),                                 -- 추론이면 근거의 규칙 이름
  CONSTRAINT dia_edge_pk PRIMARY KEY (space_key, src, rel, dst)
);
CREATE INDEX dia_edge_dst_ix ON dia_edge (space_key, dst);
COMMENT ON TABLE dia_edge IS '추론을 마친 뒤 떠 둔 한 단계 관계(설계 5.4) — 경로를 풀고 가정을 바꿔 보는 재료. app/di_graph.edges';

CREATE TABLE dia_scenario (
  scenario_id  NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  space_key    VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  scenario_key VARCHAR2(30) NOT NULL,
  label        VARCHAR2(200 CHAR) NOT NULL,
  revision_id  NUMBER REFERENCES dia_revision ON DELETE CASCADE,
  note         VARCHAR2(2000 CHAR),
  sort_order   NUMBER DEFAULT 100,
  CONSTRAINT dia_scenario_uk UNIQUE (space_key, scenario_key)
);
CREATE TABLE dia_answer (
  scenario_id NUMBER NOT NULL REFERENCES dia_scenario ON DELETE CASCADE,
  node        VARCHAR2(160) NOT NULL,                     -- 조문(그래프의 짧은 이름)
  answer_type VARCHAR2(30) NOT NULL,                      -- 답의 유형(설계 2절)
  grade       VARCHAR2(10),                               -- 반영 | 확인
  hops        NUMBER,
  note        VARCHAR2(1000 CHAR),
  CONSTRAINT dia_answer_pk PRIMARY KEY (scenario_id, node, answer_type)
);
COMMENT ON TABLE dia_answer IS '시나리오의 정답표 — 세 방식의 답을 재는 기준(설계 9절)';
