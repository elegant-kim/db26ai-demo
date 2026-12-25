-- 67_doc_impact_dv.sql — ⑦ 라이브 데모 › 문서 변경 영향도 분석 › 컨버지드 질의의 JSON Relational Duality View (2026-12-25)
--
-- 문서(DIA_DOC) → 조항(DIA_CLAUSE) → 조항 ID(DIA_PROV)를 JSON 문서 하나로 읽는 읽기 전용 뷰.
-- 정본은 app/di_converged.py 의 VIEW_DDL 이다 — 아래 문장은 그것과 같아야 한다(tests/test_di_converged.py). 화면에서 처음 실행할 때 뷰가 없으면 앱이 만든다.
-- DIA_DOC.aliases 는 IS JSON 제약이 있어 뷰에 넣지 못한다(ORA-44975). 선행: 63_doc_impact_tables.sql. 원복: 68_doc_impact_dv_rollback.sql

CREATE JSON RELATIONAL DUALITY VIEW DIA_DOC_DV AS
SELECT JSON {'_id': d.doc_id, 'spaceKey': d.space_key, 'docCode': d.doc_code, 'version': d.version_label, 'title': d.title, 'internal': d.internal,
  'clauses': [ SELECT JSON {'clauseId': c.clause_id, 'addr': c.addr, 'seq': c.seq, 'parentId': c.parent_id, 'kind': c.kind, 'label': c.num_label, 'title': c.title, 'body': c.body,
                 'prov': (SELECT JSON {'provId': p.prov_id, 'provKey': p.prov_key} FROM dia_prov p WITH NOINSERT NOUPDATE NODELETE WHERE p.prov_id = c.prov_id)}
               FROM dia_clause c WITH NOINSERT NOUPDATE NODELETE WHERE c.doc_id = d.doc_id ]}
FROM dia_doc d WITH NOINSERT NOUPDATE NODELETE;
