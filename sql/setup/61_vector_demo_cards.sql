-- 61_vector_demo_cards.sql — ② AI Vector Search › 검색 · RAG 의 시연 카드 표 (2026-12-10)
-- 카드 하나 = 질문 + 「무엇을 보여 주나」 + 볼 곳 + 그 질문을 돌릴 설정(방식 · 질문 다듬기 · 재정렬 · 문서 고르기).
-- 옛 예시 질문(코드에 박힌 문장 10개)을 대신한다. 카드는 문서에 딸린다 — doc_pattern 이 올라와 있는 문서의 파일 이름과 맞을 때만 화면에 나온다.
-- 화면(검색 · RAG › 시연 카드 › 카드 관리)에서 더하고 · 고치고 · 지운다. 정본 app/vector_cards.py
-- 원복: DROP TABLE vec_demo_card PURGE;

CREATE TABLE vec_demo_card (
  id           NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  doc_pattern  VARCHAR2(200 CHAR),                    -- 문서 파일 이름 LIKE 패턴('%SQL%'). NULL = 어느 문서든
  title        VARCHAR2(100 CHAR) NOT NULL,           -- 무엇을 보여 주나
  question     VARCHAR2(1000 CHAR) NOT NULL,
  note         VARCHAR2(400 CHAR),                    -- 볼 곳 한 줄(답 위에 같이 보인다)
  search_mode  VARCHAR2(16) DEFAULT 'vector' NOT NULL,-- vector | keyword | hybrid | hvi | compare
  use_rewrite  NUMBER(1) DEFAULT 0 NOT NULL,          -- 질문 다듬기
  use_rerank   NUMBER(1) DEFAULT 0 NOT NULL,          -- 재정렬
  pin_doc      NUMBER(1) DEFAULT 0 NOT NULL,          -- 1 = 패턴에 맞는 문서 하나로 좁혀 찾는다(문서 고르기)
  sort_order   NUMBER DEFAULT 100,
  created_at   TIMESTAMP DEFAULT SYSTIMESTAMP
);
COMMENT ON TABLE vec_demo_card IS 'AI Vector Search 시연 카드 — 질문 · 보여 줄 것 · 검색 설정. 화면에서 추가·수정·삭제';
