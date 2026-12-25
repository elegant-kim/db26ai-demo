-- 66_doc_impact_runs_rollback.sql — 65번(DIA_RUN) 원복. 저장된 실행 결과가 모두 지워진다(다시 실행하면 새로 생긴다)
DROP TABLE dia_run PURGE;
