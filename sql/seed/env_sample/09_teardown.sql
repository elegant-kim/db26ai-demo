-- 샘플 환경 원복 — 그래프와 표 6개. 실제 OCIENV 스키마와는 무관하다(앱 스키마의 것만 지운다).
DROP PROPERTY GRAPH IF EXISTS env_graph;
DROP TABLE IF EXISTS env_finding PURGE;
DROP TABLE IF EXISTS env_change PURGE;
DROP TABLE IF EXISTS env_relation PURGE;
DROP TABLE IF EXISTS env_resource PURGE;
DROP TABLE IF EXISTS env_project PURGE;
DROP TABLE IF EXISTS env_run PURGE;
