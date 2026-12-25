-- 09_teardown.sql — 01~05 의 원복. 프로필 → 프리셋 → 피드백 인덱스(있으면) → 테이블(자식부터)
BEGIN DBMS_CLOUD_AI.DROP_PROFILE(profile_name => 'NLQ_RETAIL_PROFILE'); EXCEPTION WHEN OTHERS THEN NULL; END;
/
DELETE FROM app_ai_preset WHERE profile_name = '%RETAIL%';
DELETE FROM app_ai_feedback WHERE profile_name = 'NLQ_RETAIL_PROFILE';
COMMIT;
DROP TABLE nlq_retail_sale PURGE;
DROP TABLE nlq_retail_display PURGE;
DROP TABLE nlq_retail_product PURGE;
DROP TABLE nlq_retail_store PURGE;
