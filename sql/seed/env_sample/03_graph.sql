-- 그래프 (SQL Property Graph) — 07a 3절과 같은 정의, 접두어 없이
--    노드: 리소스, 프로젝트 / 간선: 리소스 사이 관계(relates), 리소스 → 프로젝트 소속(belongs_to)
CREATE OR REPLACE PROPERTY GRAPH env_graph
  VERTEX TABLES (
    env_resource KEY (ocid)
      LABEL oci_resource
      PROPERTIES (ocid, resource_type, display_name, compartment, lifecycle_state, project_key, managed_by, is_running),
    env_project KEY (project_key)
      LABEL project
      PROPERTIES (project_key, name)
  )
  EDGE TABLES (
    env_relation KEY (rel_id)
      SOURCE KEY (src_ocid) REFERENCES env_resource (ocid)
      DESTINATION KEY (dst_ocid) REFERENCES env_resource (ocid)
      LABEL relates
      PROPERTIES (rel_type, rel_source, note),
    env_resource AS membership KEY (ocid)
      SOURCE KEY (ocid) REFERENCES env_resource (ocid)
      DESTINATION KEY (project_key) REFERENCES env_project (project_key)
      LABEL belongs_to NO PROPERTIES
  );
