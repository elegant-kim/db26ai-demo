-- 65_doc_impact_runs.sql — ⑦ 라이브 데모 › 문서 변경 영향도 분석의 실행 결과 (2026-12-24, 설계 docs/design/10 11.4)
--
-- 화면에서 실행한 것의 결과를 한 건에 한 행으로 저장한다. 읽고 쓰는 코드는 app/di_runs.py 하나다.
--   IMPACT   영향 분석 한 번의 결과(app/di_report.view) — 화면을 다시 열면 마지막 결과를 보인다
--   ADVICE   개정 검토 의견(app/di_advice.Advices.dump) — 조 하나만 다시 만들어도 전체를 새 행으로 저장한다
--   COMPARE  세 방식 비교에서 방식 하나를 실행한 결과 — 질의마다 다른 답이 나오는 것을 회차로 비교하고, LLM 이나 망이 멈추면 저장된 회차를 연다
--
-- 규칙:
--   · 그래프를 다시 만들면(graph_built_at 이 달라지면) 저장된 결과는 이전 그래프의 것이다 — 화면이 그렇게 표시한다. 행을 지우지는 않는다.
--   · 종류와 방식마다 최근 30건만 남긴다(pinned = 1 은 지우지 않는다). 지우기는 저장할 때 같은 트랜잭션에서 한다.
--   · payload 에는 문서의 글이 들어 있다 — 문서 세트를 지우면 함께 지워진다(ON DELETE CASCADE).
-- 멱등이 아니다(테이블이 있으면 ORA-00955). 원복: 66_doc_impact_runs_rollback.sql

CREATE TABLE dia_run (
  run_id         NUMBER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  space_key      VARCHAR2(30) NOT NULL REFERENCES dia_space ON DELETE CASCADE,
  run_kind       VARCHAR2(10) NOT NULL CHECK (run_kind IN ('IMPACT', 'ADVICE', 'COMPARE')),
  method         VARCHAR2(10) CHECK (method IN ('nlp', 'vector', 'ontology')),            -- COMPARE 의 방식
  question       VARCHAR2(1000 CHAR),                     -- COMPARE 의 자연어 질의
  subject        VARCHAR2(1000 CHAR),                     -- 대상 — COMPARE 는 개정 조항, IMPACT 는 개정(그래프의 이름, 쉼표로 구분)
  status         VARCHAR2(10) DEFAULT 'OK' NOT NULL CHECK (status IN ('OK', 'PARTIAL', 'ERROR')),
  payload        CLOB NOT NULL CHECK (payload IS JSON),
  elapsed_ms     NUMBER,
  graph_built_at VARCHAR2(20),                            -- 실행할 때의 그래프 — DIA_SPACE.graph_built_at 을 ISO 글자로(UTC)
  pinned         NUMBER(1) DEFAULT 0 NOT NULL,            -- 1 = 자동으로 지우지 않는다
  note           VARCHAR2(400 CHAR),
  created_at     TIMESTAMP DEFAULT SYS_EXTRACT_UTC(SYSTIMESTAMP) NOT NULL,
  CONSTRAINT dia_run_method_ck CHECK ((run_kind = 'COMPARE' AND method IS NOT NULL) OR (run_kind <> 'COMPARE' AND method IS NULL))
);
CREATE INDEX dia_run_space_ix ON dia_run (space_key, run_kind, method, run_id);
COMMENT ON TABLE dia_run IS '문서 변경 영향도 분석 — 화면에서 실행한 분석, 의견, 비교의 결과(app/di_runs.py)';
