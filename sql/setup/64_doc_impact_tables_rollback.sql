-- 64_doc_impact_tables_rollback.sql — 63_doc_impact_tables.sql 의 원복 (2026-12-23)
-- ⑦ 문서 변경 영향도 분석의 테이블을 모두 지운다. 표 안의 문서 · 조문 · 뽑은 사실이 같이 사라진다(되돌릴 수 없다).
-- RDF 그래프(DI_<코드>_…)는 여기서 지우지 않는다 — app/di_graph.drop 으로 지운다. ② Vector Search 의 VEC_DOC · VEC_CHUNK 는 건드리지 않는다.
-- 차례는 만든 것의 거꾸로(딸린 표부터). 없는 표는 ORA-00942 — 그대로 넘어가면 된다.

DROP TABLE dia_answer PURGE;
DROP TABLE dia_scenario PURGE;
DROP TABLE dia_edge PURGE;
DROP TABLE dia_change PURGE;
DROP TABLE dia_revision PURGE;
DROP TABLE dia_clause_tag PURGE;
DROP TABLE dia_req_link PURGE;
DROP TABLE dia_req PURGE;
DROP TABLE dia_term_use PURGE;
DROP TABLE dia_term_rel PURGE;
DROP TABLE dia_term PURGE;
DROP TABLE dia_link PURGE;
DROP TABLE dia_clause PURGE;
DROP TABLE dia_prov PURGE;
DROP TABLE dia_doc PURGE;
DROP TABLE dia_topic PURGE;
DROP TABLE dia_org PURGE;
DROP TABLE dia_scope_disjoint PURGE;
DROP TABLE dia_scope PURGE;
DROP TABLE dia_space PURGE;
