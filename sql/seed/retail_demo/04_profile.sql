-- 04_profile.sql — Select AI 프로필 NLQ_RETAIL_PROFILE (PoC 3-B, 2026-09-30)
-- OCI Generative AI(리소스 주체, 오사카) — 51번 §2 의 전제를 따른다. 모델·임베딩은 OCI_SH_PROFILE 과 같다 (2026-11-28 Gemini 에서 전환).
-- GenAI 정책이 걸린 구획(oci_compartment_id)은 이미 되는 OCI_SH_PROFILE 에서 읽는다 — 로더(scripts/seed_retail_demo.py)가 파일을
-- 그대로 실행하므로 자리표시자를 둘 수 없다. OCI_SH_PROFILE 이 없으면 NO_DATA_FOUND 로 멈춘다 → 51번 §4 를 먼저.
-- object_list 의 owner 는 실행 계정(USER)으로 채운다 — 스키마명을 적지 않는다 (2026-10-11 ADMIN → DEMO26AI 이관).
-- 프로필 이름에 RETAIL 이 들어가면 앱이 RETAIL Annotation 세트·'%RETAIL%' 프리셋을 고른다(web/src/lib/annotations.ts · nl2sql.ts).
DECLARE
  v_comp VARCHAR2(256);
BEGIN
  SELECT DBMS_LOB.SUBSTR(attribute_value, 256, 1) INTO v_comp
  FROM   user_cloud_ai_profile_attributes
  WHERE  profile_name = 'OCI_SH_PROFILE' AND attribute_name = 'oci_compartment_id';
  BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => 'NLQ_RETAIL_PROFILE'); EXCEPTION WHEN OTHERS THEN DBMS_OUTPUT.PUT_LINE('NLQ_RETAIL_PROFILE drop skip: ' || SQLERRM); END;
  DBMS_CLOUD_AI.CREATE_PROFILE(
    profile_name => 'NLQ_RETAIL_PROFILE',
    attributes   => '{
      "provider": "oci",
      "credential_name": "OCI$RESOURCE_PRINCIPAL",
      "region": "ap-osaka-1",
      "oci_compartment_id": "' || v_comp || '",
      "model": "meta.llama-3.3-70b-instruct",
      "oci_apiformat": "GENERIC",
      "embedding_model": "cohere.embed-v4.0",
      "object_list": [
        {"owner": "' || USER || '", "name": "NLQ_RETAIL_STORE"},
        {"owner": "' || USER || '", "name": "NLQ_RETAIL_PRODUCT"},
        {"owner": "' || USER || '", "name": "NLQ_RETAIL_DISPLAY"},
        {"owner": "' || USER || '", "name": "NLQ_RETAIL_SALE"}
      ],
      "annotations": true,
      "comments": true,
      "constraints": true,
      "conversation": true
    }',
    description => '유통 시연 NLQ_RETAIL_ 4 표 · OCI GenAI Llama 3.3 70B (제과 유통: 매장·제품·진열·매출) — PoC 3-B');
END;
/
SELECT profile_name, status FROM user_cloud_ai_profiles WHERE profile_name = 'NLQ_RETAIL_PROFILE';
