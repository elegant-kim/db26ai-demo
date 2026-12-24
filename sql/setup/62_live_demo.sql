-- 62_live_demo.sql — ⑦ 「라이브 데모」 메뉴에서 고르는 데모 목록 (2026-12-17, 설계 docs/design/09 3절)
-- 상단 메뉴의 「라이브 데모」 를 누르면 이 표의 줄이 펼쳐진다. kind 가 어느 화면을 열지 정한다:
--   docimpact = 문서 변경 영향도 분석(영향 분석 · 세 방식 비교 · 문서) / agent = Select AI Agent(정의 · 실행 · Agent History)
--   docimpact 는 문서 세트(space_key → DI_SPACE)마다 한 줄이다. docimpact_own(가상 회사의 내규)은 2026-12-24 에 더했다
-- 이름(label)을 DB 에 두는 까닭: 저장소가 공개라 시연 대상의 이름을 코드 · 화면 문구 · 주소에 적지 않는다.
--   여기 시드는 중립 이름이고, 시연에 쓸 이름은 이 표의 label 만 고친다(UPDATE). 주소에는 demo_key 만 실린다.
-- 표가 없어도 앱은 돈다(코드의 기본 목록 — app/live.py DEFAULT_DEMOS). 멱등: 다시 돌려도 이미 있는 줄은 건드리지 않는다.
-- 원복: DROP TABLE live_demo PURGE;

CREATE TABLE live_demo (
  demo_key    VARCHAR2(30) PRIMARY KEY,              -- 주소에 쓰는 중립 키 (?demo=docimpact)
  label       VARCHAR2(100 CHAR) NOT NULL,           -- 목록에 보이는 이름
  kind        VARCHAR2(20) NOT NULL,                 -- docimpact | agent
  space_key   VARCHAR2(30),                          -- 문서 세트(DI_SPACE.space_key). agent 는 NULL
  note        VARCHAR2(400 CHAR),                    -- 목록의 설명 한 줄
  hidden      NUMBER(1) DEFAULT 0 NOT NULL,          -- 1 = 목록에서 숨긴다
  sort_order  NUMBER DEFAULT 100,
  created_at  TIMESTAMP DEFAULT SYSTIMESTAMP
);
COMMENT ON TABLE live_demo IS '라이브 데모 메뉴의 목록 — 이름(label)은 여기서만 고친다. 정본 app/live.py';

INSERT INTO live_demo (demo_key, label, kind, space_key, note, sort_order)
SELECT 'docimpact', '문서 변경 영향도 분석', 'docimpact', 'default', '외부 규정 개정에 따른 내규 영향 분석', 10 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM live_demo WHERE demo_key = 'docimpact');
INSERT INTO live_demo (demo_key, label, kind, space_key, note, sort_order)
SELECT 'docimpact_own', '샘플 자산운용사', 'docimpact', 'own', '외부 규정 개정에 따른 내규 영향 분석 — 가상 내규', 20 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM live_demo WHERE demo_key = 'docimpact_own');
INSERT INTO live_demo (demo_key, label, kind, space_key, note, sort_order)
SELECT 'agent', 'AI Agent', 'agent', NULL, 'Select AI Agent — 툴 · 에이전트 · 팀 · RUN_TEAM', 90 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM live_demo WHERE demo_key = 'agent');
COMMIT;
