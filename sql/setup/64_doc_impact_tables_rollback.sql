-- 64_doc_impact_tables_rollback.sql — 63_doc_impact_tables.sql 의 원복 (2026-12-23)
-- ⑦ 문서 변경 영향도 분석의 테이블을 모두 지운다. 표 안의 문서 · 조문 · 뽑은 사실이 같이 사라진다(되돌릴 수 없다).
-- RDF 그래프(DI_<코드>_…)는 여기서 지우지 않는다 — app/di_graph.drop 으로 지운다. ② Vector Search 의 DOCUMENTS · DOC_CHUNKS 는 건드리지 않는다.
-- 차례는 만든 것의 거꾸로(딸린 표부터). 없는 표는 ORA-00942 — 그대로 넘어가면 된다.

DROP TABLE di_answer PURGE;
DROP TABLE di_scenario PURGE;
DROP TABLE di_edge PURGE;
DROP TABLE di_change PURGE;
DROP TABLE di_revision PURGE;
DROP TABLE di_clause_tag PURGE;
DROP TABLE di_req_link PURGE;
DROP TABLE di_req PURGE;
DROP TABLE di_term_use PURGE;
DROP TABLE di_term_rel PURGE;
DROP TABLE di_term PURGE;
DROP TABLE di_link PURGE;
DROP TABLE di_clause PURGE;
DROP TABLE di_prov PURGE;
DROP TABLE di_doc PURGE;
DROP TABLE di_topic PURGE;
DROP TABLE di_org PURGE;
DROP TABLE di_scope_disjoint PURGE;
DROP TABLE di_scope PURGE;
DROP TABLE di_space PURGE;
