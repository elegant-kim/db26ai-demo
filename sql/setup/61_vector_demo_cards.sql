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

-- 시드 — 일반 표본 문서(카드 회원 약관 · SQL 작성 가이드)의 카드. 같은 카드(보여 줄 것 + 질문)가 이미 있으면 넣지 않는다(멱등).
-- 질문은 2026-12-10 에 카드의 설정 그대로 돌려 보고 정했다. 다른 문서의 카드는 화면의 「카드 관리」 에서 더한다.
INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
SELECT '%개인회원약관%', '낱말이 달라도 뜻으로 찾는다', '카드를 잃어버리면 누가 물어내나요?',
       '약관에는 ''잃어버리다'' · ''물어내다'' 라는 말이 없다(분실 · 보상). 오른쪽 의미 검색은 분실 · 도난 조항이 1위, 왼쪽 키워드 검색은 ''카드'' 가 많이 나오는 다른 조항이 먼저 온다',
       'compare', 0, 0, 1, 10 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM vec_demo_card WHERE title = '낱말이 달라도 뜻으로 찾는다' AND question = '카드를 잃어버리면 누가 물어내나요?');
INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
SELECT '%개인회원약관%', '답의 근거를 따라간다', '연회비를 돌려받을 수 있나요?',
       '답 속의 번호를 누르면 근거가 된 조각으로 간다. 답이 근거로 적은 조각에는 「답의 근거」 표시가 붙는다',
       'vector', 0, 0, 1, 20 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM vec_demo_card WHERE title = '답의 근거를 따라간다' AND question = '연회비를 돌려받을 수 있나요?');
INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
SELECT '%개인회원약관%', '문서에 없으면 없다고 답한다', '이 카드로 공항 라운지를 무료로 쓸 수 있나요?',
       '약관에 없는 내용이다. 검색은 가장 가까운 조각 5개를 가져오지만 답은 지어내지 않는다',
       'vector', 0, 0, 1, 30 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM vec_demo_card WHERE title = '문서에 없으면 없다고 답한다' AND question = '이 카드로 공항 라운지를 무료로 쓸 수 있나요?');
INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
SELECT '%SQL작성가이드%', '짧은 낱말은 키워드 검색이 정확하다', 'NVL 함수',
       '함수 이름처럼 글자 그대로 찾을 때는 키워드 검색이 본문(NVL 활용 원칙)을 1위로 찾는다. 의미 검색은 목차 쪽이 먼저 온다 — 그래서 둘을 합쳐 쓴다',
       'compare', 0, 0, 1, 40 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM vec_demo_card WHERE title = '짧은 낱말은 키워드 검색이 정확하다' AND question = 'NVL 함수');
INSERT INTO vec_demo_card (doc_pattern, title, question, note, search_mode, use_rewrite, use_rerank, pin_doc, sort_order)
SELECT '%SQL작성가이드%', '텍스트와 벡터를 DB 가 합친다 (26ai)', '인덱스가 있는데도 안 쓰이는 경우는 언제인가요?',
       'Hybrid Vector Index 하나가 키워드 순위와 벡터 순위를 합친다(DBMS_HYBRID_VECTOR.SEARCH). 조각마다 융합 · 벡터 · 키워드 점수가 같이 보인다',
       'hvi', 0, 0, 1, 50 FROM dual
WHERE NOT EXISTS (SELECT 1 FROM vec_demo_card WHERE title = '텍스트와 벡터를 DB 가 합친다 (26ai)' AND question = '인덱스가 있는데도 안 쓰이는 경우는 언제인가요?');
COMMIT;
