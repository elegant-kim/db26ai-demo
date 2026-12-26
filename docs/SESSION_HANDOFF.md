# db26ai-demo — 세션 핸드오프

> **목적:** 새 대화창에서, 또는 몇 달 뒤에 다시 열었을 때 **끊김 없이 이어가기 위한 인수인계.**
> **최종 갱신:** 2026-12-26 밤 (**⑦ 문서 변경 영향도 분석 — 「변경 이벤트」 이름, 정답표의 독립 검토, 실무자 검토표. 보안 항목은 남은 과제에서 뺐다. 4-99. 운영 배포함(`b1d2766`).**) · 2026-12-26 저녁 (**⑦ 문서 변경 영향도 분석 13단계 — 사용 설명서 두 편과 「사용 설명서」 단추. 4-98. 운영 배포함(`8624fde`).**) · 2026-12-26 오후 (**⑥ DB성능관리를 운영 웹에서도 — 자료 넣기 · 참고-KMS 읽기. 4-97. 운영 배포함(`95c8507`).**) · 2026-12-26 오후 (**⑦ 문서 변경 영향도 분석 11단계 — 문서 38건, 시나리오 다섯. 4-96. 운영 배포함(`6d0cb0d`).**) · 2026-12-26 (**① NL2SQL › Trusted Answer Search 화면 — 4-95. 운영 배포함(`039842f`).**) · 2026-12-26 (**DB 객체의 이름을 3자리 기능 코드로 시작하게 전부 바꿨다 — 4-94. 이 문서의 앞 기록에는 옛 이름이 있다. 대응표는 매뉴얼 「테이블 설계서」 12절. 운영 VM 배포함.**) · 2026-12-26 (**라이브 데모의 Select AI 를 DB 에 등록한 프로필 · 주석 · Annotation · Semantic Context 로 바꾸고 「테이블 설계서」 를 매뉴얼에 넣었다 — 4-82 의 마지막 두 줄. 4-94 와 함께 운영 배포.**)) · 2026-12-25 (**TAS 설치 · 검색 공간 `sh_demo` 등록과 시험(4-93) — 앱 화면은 아직 없다, 사용자가 말하면 시작.**) · 2026-12-25 (**NL2SQL 기본 모델 gpt-oss-120b · Few-shot 등록 수정 · SH 설명 정정 · Semantic Context 측정(4-92). 운영 VM 은 `76874f6`(4-91) — 4-92 는 미배포.**) · 2026-12-25 (정확도 측정 정리 — 그래프 측정 제거 · 벡터 측정 비활성 · NL2SQL 측정용 프로필(4-91)) · 2026-12-25 (**앱 전체 업데이트 ④ — 측정 화면 둘 · 컨버지드 질의 · 합성 데이터 · 워크숍 대본(4-90).**) · 2026-12-25 (**앱 전체 업데이트 ② ③ — 라이브 데모 ↔ 기능 메뉴 링크 · NL2SQL 정확도 측정(4-89). 같은 날 저녁 운영 VM 에 `907c23e` 배포.**) · 2026-12-25 (**Graph 화면 다듬기 · 예제의 「질문」 · 시연 전 점검 · DB 끊김 처리 — 4-88. 사용자가 앱 전체 업데이트를 내 계획으로 맡겼다(다음 = 라이브 데모 ↔ 기능 메뉴 링크). 운영 VM 은 `6a5d481` 그대로.**) · 2026-12-25 (**Graph 의 대표 예제 교체 — 4-87: 공통 = 대학 수강 · Property Graph = SNS · 금융(+ OCI 사례) · RDF = 가족 관계. 운영 VM 은 `6a5d481` 그대로이고 운영의 RDF 기본 예제 화면이 0건이다 — 배포를 묻는 중.**) · 2026-12-25 (**Graph 메뉴 재구성 — 4-86: 「공통」 페이지 · Property Graph 「정의」 · RDF 「그래프 탐색」, 메뉴는 Graph 가 Duality 앞(③ Graph · ④ Duality). 운영 VM 은 `6a5d481` 그대로.**) · 2026-12-25 (**4-84 의 「물을 것」 여덟 가지를 진행 — 4-85. 가림의 구멍(하이픈이 든 OCID)을 찾아 고치고 운영에 배포. 운영 VM 은 `6a5d481`, 그 뒤 커밋 셋은 미배포.**) · 2026-12-25 (**메뉴 ①~⑥ 균형 맞추기와 매뉴얼 최신화 — 4-84. 사용자에게 물을 것 여덟 가지가 거기 있다. 운영 VM 배포함(`2b39c6c`) — 배포 중 2분 30초 장애와 그 원인도 4-84.**) · 2026-12-24 (**메뉴 균형과 매뉴얼 정비는 다른 세션에서 한다 — 시작하기 전에 4-83 을 읽는다.**) · 2026-12-24 (**라이브 데모 — 사용자와 화면을 보며 고치는 중: 「영향도 분석」 을 「개정된 외부 규정 → 정비 대상 내규 → 개정안」 세 열로 다시 구성했다. 4-82.**) · 2026-12-24 (**문서 변경 영향도 분석 — 자유 질문의 질의 분석을 보강하고(처음 보는 질문 40개 가운데 32~33 → 38~39), 질문이 이름을 든 내규로 좁히고, 앞의 두 방식에도 같은 재료를 줬다. 세 방식을 열 번씩 다시 쟀다(고칠 조항 16 가운데 6~13 · 8~13 · 16). 4-81.**) · 2026-12-24 (**문서 변경 영향도 분석 — 화면 셋과 API, 실행 결과 저장: 질문을 직접 입력해 세 방식을 하나씩 실행하고 처리 과정과 쿼리를 본다. 라이브 데모 화면의 말을 IT · 금융권 용어로 바꾸고 설명문을 뺐다. 세 방식을 다시 쟀다(고칠 조항 16 가운데 6~12 · 8~10 · 16). 작업 계획 10 끝, 4-80.**) · 2026-12-24 (**문서 변경 영향도 분석 — 시연 화면의 구성을 정했다: 질문을 직접 입력하고 세 방식을 하나씩 실행하며, 실행한 쿼리와 과정을 보인다. 자연어 방식은 10단계에서 Select AI 의 SQL 로 바꾼다. 코드는 아직 그대로, 4-79.**) · 2026-12-23 (**문서 변경 영향도 분석 — 세 방식 비교와 측정: 같은 개정을 자연어 처리만, 벡터 검색 포함, 온톨로지 함께로 풀어 정답표로 셌다. 고칠 조항 16 가운데 1~7 · 11~12 · 16. 가상 회사 내규 8건이 ② Vector Search 에도 올라갔다. 작업 계획 9 끝, 4-78.**) · 2026-12-23 (**문서 변경 영향도 분석 — 영향 분석 엔진과 개정 검토 의견: 내규 정비 목록(조치 구분, 수치 판정, 반영 위치, 정비 순서)과 신·구조문대비표의 글이 끝까지 나온다. 작업 계획 8 끝, 4-77.**) · 2026-12-23 (**문서 변경 영향도 분석 — LLM 으로 추출하기: 글에 번호로 적히지 않은 관계를 읽어 LLM 층과 그래프에 채웠다. 영향 받는 내부 조문 157 가운데 44 → 157, 공백과 숫자 판정도 정답과 같다. 작업 계획 6 끝, 4-76.**) · 2026-12-23 (**문서 변경 영향도 분석 — 테이블의 사실을 RDF 그래프에 반영한다: 매핑, 동기화, 상태, 한 단계 관계 저장. 가상 회사 세트로 그래프 `DI_OWN` 을 만들었다. 작업 계획 5 끝, 4-75.**) · 2026-12-23 (**문서 변경 영향도 분석 — 개정판 비교(버전 diff): 조문 매칭과 조문 ID, 변경 유형과 성격, 앞뒤의 값, 시행일을 코드로 만들고 결과를 `DI_*` 에 저장했다. 작업 계획 7 끝, 4-74.**) · 2026-12-23 (**문서 변경 영향도 분석 — 올린 글에서 규칙으로 뽑기(조문 나누기 · 인용과 관계 · 용어 · 요건의 숫자)와 정답과 견주기, 표의 정의 파일. 두 묶음의 정답에 견줘 조문 단위와 인용을 모두 찾았다. 표는 DB 에 아직 만들지 않았다, 4-72.**) · 2026-12-23 (**문서 변경 영향도 분석의 시나리오 B 정답 그래프와 원고(작업 계획 3 — 원고는 비공개 폴더). 실제 구조의 묶음에서 다시 재서 그래프 층을 보완: 경로의 깊이를 재서 묻기 · 개정으로 새로 적힌 관계가 가리킨 것 · 둘 자리 후보를 앱으로 · 서로 인용하는 고리, 4-71.**) · 2026-12-23 (**문서 변경 영향도 분석의 그래프 층을 코드로(어휘 · 사실 · 만들기와 추론 · 질의 29개 · 경로 · 범위 · 표본, 통합 테스트) + 원고 도구(원고 → 글 · 정답 · 변경 · PDF). 규모 추론이 23~25분이던 것을 추론을 둘로 나눠 2분 30초로. API 와 화면은 아직 없다, 4-70.**) · 2026-12-22 (**문서 변경 영향도 분석의 온톨로지 · 가상 문서 묶음 설계와 DB 실측 — 설계서 `docs/design/10`, 코드는 그대로, 4-69.**) · 2026-12-17 (**Graph › RDF 를 넣었다 — 표본 그래프 · 정의 · 트리플 · 추론 전후 비교 · SPARQL, 4-68. 2026-12-19 운영 VM 배포(2aacdf9) — 운영 화면도 새 메뉴, 12-09 · 12-10 의 ② Vector 변경도 같이 올라갔다.** 그 앞: **메뉴 뼈대 — 「Graph」 = [Property Graph | RDF(자리만)] · 「라이브 데모」 = 데모 목록(문서 영향분석(자리만) · AI Agent), 옛 주소는 넘긴다, 4-67.** 그 앞: 설계서 `docs/design/09` · SPARQL(`SEM_MATCH`)은 DB 의 Java 가 있어야 돌아 같은 날 Java 를 켰다(되돌릴 수 없다, DB 다시 시작 1회), 4-66.**) · 2026-12-10 (**② Vector 검색 · RAG 에 시연 카드와 근거 따라가기 — 예시 질문을 문서에 딸린 카드(DB 의 VEC_DEMO_CARD, 13장)로 바꾸고, 답의 근거 번호를 누르면 그 조각으로 간다(4-65). 운영 VM 은 아직 12-08 이전 코드.** 그 전날: **② Vector 업데이트 — 제안서 1~3단계를 넣었다: 버그 5건 · 「질문 다듬기」 · 「재정렬」 스위치 · 문서 고르기. 앱으로 다시 잰 19문항 3위 안: 의미 12 → 둘 다 켜면 16, 하이브리드 인덱스 11 → 16. 문서는 다시 올리지 않았다, 4-64.**) · 2026-12-09 (**② Vector 개선 제안서 — 지금 로직 · 실측 결함 · 청킹 / 임베딩 모델 대안 · 할 순서, `docs/design/08`. 코드는 안 바꿨다. 측정을 마치니 새 청커(800자 · 머리말 · 조 단위)는 지금보다 낮아(12 → 7) 그 권고를 거뒀고, 오른 것은 질문 다듬기 · 재정렬(12 → 16)이다, 4-63.**) · 2026-12-09 (**② Vector 에 공개 문서 2건(투자설명서 · 표준내부통제기준)을 넣어 검색 시험 — 이관 뒤 업로드가 전부 실패하던 HNSW 인덱스를 다시 만듦, 4-62 · 과제 26.**) · 2026-12-08 (**⑥ 남은 일 정리 — 주요 기능은 SQL튜닝 하나(뒤로), 나머지는 자료 대기 · 선택으로 나눠 과제 20 에 적음.**) · 2026-12-07 (**사용자 가이드 ①~⑤ · ⑦ 절을 지금 화면과 한 줄씩 대조해 고침 — ⑦ 을 ⑥ 뒤 7절로, 검색 모드 5가지 · 오늘 잰 성능 표 · 「실행 설정」 패널 — 4-60, 과제 24 끝.** 이어서 4-60 에 적어 둔 것을 고침 — ③ 옛 스키마 이름 · ④ 이름 뒤 조사 · **⑦ 팀을 지우거나 다시 만들면 실행 이력도 지워진다(실측 — 확인 창이 반대로 말하고 있었다)** · 02~04 의 옛 수치 · Oracle Text 줄(4-60 끝의 「이어서」). 이어서 **통합 테스트가 운영 화면의 Agent History 를 지우던 것을 고침 — 테스트는 전용 팀(`PYTEST_*`)만 만들고 지운다 — 4-61.** 같은 날: **⑥ 화면 글 줄이기 — 쓰는 법 · 까닭은 사용 설명서로, 화면에는 단추가 무엇인지와 믿음 · 안전에 닿는 말만(설명 글 대략 절반) — 4-59 끝의 「이어서」.** 다음: 과제 25(모자란 자료).) · 2026-12-06 (**⑥ 사용 설명서 다섯 편(처음 시작 · 정기 점검 · 급한 AWR 분석 · 참고-KMS · 이럴 땐, 그림 31장) + 매뉴얼 화면이 그림 · 문서 링크 · 제목 앵커를 보여 주고, ⑥ 머리의 「사용 설명서」 단추가 지금 화면의 대목을 연다 — 4-59, 과제 24 의 ⑥ 몫.** 다음: 과제 25(모자란 자료) · 과제 24 의 나머지(다른 탭 절을 화면과 대조).) · 2026-12-06 (**⑥ 5단계 — 판정 기준을 참고-KMS 에서 보고 이 Mac 에서 고친다(받은 자료에서 온 선은 저장소 밖 `판정기준.json` 에만 두고, 규칙은 코드의 기본에 그 파일을 덮어쓴 기준으로 판정), 진단결과마다 같이 볼 참고-KMS 항목 — 4-58. 5단계 끝.** 다음: 과제 24(매뉴얼 — ⑥ 마무리) · 과제 25(모자란 자료). SQL튜닝(6단계)은 사용자 결정으로 뒤로.) · 2026-12-06 (**⑥ 「3.보고서」 — 채택한 진단결과와 절마다 정한 차트로 보고서 초안(정기 점검 결과서 · 급한 분석 보고), HTML 하나(차트는 SVG) · Markdown + 차트 zip, 이름은 별칭으로 — 4-57. 4단계 끝.** 다음: 5단계(판정 기준 보기 · 고치기 · 권고를 참고-KMS 로) 또는 과제 24 · 25(⑥ 마무리 때). 같이: 실제 EXAchk 요약의 서버 목록이 「호스트 : 장비 모델」 이라 이름 모으기를 고쳤다.) · 2026-12-05 (**⑥ 「2.진단결과」 — 규칙이 판정하고(선마다 출처 · 검증 상태) 사람이 채택 · 기각 · 직접 추가로 정한다, 급한 분석은 두 구간 좁히기(부하 → 대기 → SQL → 바뀐 설정), EXAchk 항목 고르기 — 4-56. 3단계 끝.** 다음: 「3.보고서」(4단계).) · 2026-12-05 (**⑥ 「대기」 화면의 wait class 를 포그라운드 표로 — 쌓은 높이 ≈ 평균 활성 세션, 합계 표에 「백그라운드 포함」 열 — 4-55.** 다음: 「2.진단결과」(3단계).) · 2026-12-05 (**⑥ 두 구간 비교 — 급한 AWR 분석에서 정상 구간 대 문제 구간(지표별 증감 · 새로 보인 대기 · SQL · 바뀐 파라미터) — 4-54. 2단계 끝.** 다음: 「2.진단결과」(3단계). 같이: 비교의 시간 구성은 포그라운드 wait class 표로 — 전체 표는 백그라운드 대기까지 든다.) · 2026-12-05 (**⑥ AWR 리포트의 Exadata 구역 → 「Exadata」 화면(스마트 스캔 · 읽기 · 셀 I/O · 대기·SQL · 구성 · 이상치) — 4-53, 같은 날 운영 배포까지.** 다음: 두 구간 비교(2단계의 마지막) 또는 「2.진단결과」(3단계). 같이: ⑥ 차트가 빈칸을 이어 그리던 것을 끊었다(`LineChart` `gaps`).) · 2026-12-05 (**⑥ 정기 점검 한 벌 — 서버 자원 로그(sar.sh) · EXAchk 결과를 읽어 AWR 과 한 화면에 모은다 — 4-52.** 다음: 「2.진단결과」(3단계) 또는 2단계의 나머지(AWR 리포트의 Exadata 섹션 · 두 구간 비교). 같이: Mac 상시 구동을 낮은 우선순위(Background)에서 Standard 로 — 정기 점검 한 벌 분석 17초 → 3초(4-52 끝). 과제 25 — 자료가 없거나 모자란 것은 목록 하나에 적고 단계마다 알린다(사용자 지시).) · 2026-12-04 (**⑥ 참고-KMS 를 앱에서 쓰고 고친다 — 빠른 추가(초안) · 편집기 · 용어 · 지난판 · SQL 구문 검사, 공용 셀렉트의 찾기 칸이 석 달간 안 보이던 것도 고침 — 4-51.** 같은 날 앞서: **⑥ 「참고-KMS」 를 지식 라이브러리로 다시 만듦(항목 368 · 용어 396 — 사용자 지적으로 "자료 쓰임" 화면을 걷어냄) · DB 에 닿지 않는 곳에서도 서버가 바로 뜬다 — 4-50.** 같은 날 앞서: ⑥ 서브탭 이름 변경(0.수집-가이드 · 1.분석 · 2.진단결과 · 3.보고서) · 「참고-KMS」 먼저 구축 — 4-49. 같은 날 앞서: ⑥ 「1.수집」 동작 · 「SQL 추적」 화면 · 스냅샷 번호로 시간 자리 맞추기 · 외부 프로그램 CSV 입구 준비 — 4-48.** 같은 날 앞서: DB성능관리 재편 — 서브탭 6개 · 「2.분석」 에 AWR 리포트 여러 장 읽기 — 4-47. 다음: sar 로그 · EXAchk 결과 읽기(외부 프로그램의 CSV 한 벌을 받으면 그 변환기를 앞에 둔다).) · 2026-12-03 (⑥ DB성능관리 1단계 일부 — AWR 수집 결과(csv.zip) 올리기 · 화면 6개 — 4-46. 같은 날 앞서: 메뉴 「AWR 분석」 → 「DB성능관리」 0단계 — 4-45.) · 그 전 2026-11-28 (**LLM 을 Gemini → OCI Generative AI 로 전부 대체(리소스 주체, 오사카) — 4-38.** 그 전 같은 날: 이관 잔재로 깨진 Few-shot·피드백·Agent 복구 + API 키 누출 차단 — 4-37. 이어서 **SSH 키 복구(직렬 콘솔) + 운영 배포 — 4-39**: 운영도 OCI 로 동작. 마지막으로 **Gemini 잔재 삭제 — 4-40**(프로필 2·크리덴셜·ACE·`.env` 의 Google 키·잔재 빈 표). 그리고 **④ Property Graph 를 OCI 환경 그래프로 전면 개편 — 4-41**(현황 · 3D 그래프 탐색 · SQL/PGQ, 샘플 환경). 열린 것: 실제 환경 `OCIENV` 전환(과제 17 — 데이터 쪽 SQL 실행 대기) · 변경 이력·자연어 질문 화면(과제 18) · 누출된 Google 키 폐기(과제 13, 사용자) · 아침 헬스 적체 재발 방지(과제 14). 그 전: 4-35 회사 ADB·VM 이관, 4-36 Groq 제거. 보류: Vector P6·P7·④ Select AI RAG, VM 시크릿 위치(과제 11)) · **정본 소스:** `~/Dev/db26ai-demo` · **운영:** https://193-122-126-219.sslip.io
> **함께 읽기:** `CLAUDE.md`(자동 로드) · `docs/개발노하우.md`(자동 로드) · `docs/ROADMAP.md`(작업 계획)
>
> **이 파일이 존재하는 이유:** 2026-04에 멈춘 이 프로젝트를 2026-09에 다시 열었을 때,
> 개발자 본인이 `docs/41`·`42` SQL 이 무엇이었는지 기억하지 못했다. 코드도 커밋 메시지도
> 있었지만 **"지금 이 앱이 어떤 상태인가"에 답하는 문서가 없었다.** 결국 앱을 실행해 DB에
> 직접 질의해서야 이관이 끝났음을 확인했다. 그 상황을 다시 만들지 않기 위한 문서다.
> **작업을 끝낼 때마다 3·4·6절을 갱신한다.**

---

## 1. 한 줄 요약

Oracle AI Database 26ai 기능 데모 앱. **FastAPI(:8247) + Oracle ADB 26ai + Vue 3/TS/Vite SPA(`web/`, 빌드 산출물 `web/dist` 서빙)**.
7개 탭(NL2SQL / Vector Search / JSON Duality / Graph(Property Graph · RDF) / 개발생산성 / DB성능관리 / 라이브 데모(문서 변경 영향도 분석 · AI Agent)) + 매뉴얼.
**⑦ 문서 변경 영향도 분석(2026-12-26)**: 설계 `docs/design/10` 의 작업 계획 13단계 가운데 1~11 과 13 을 마쳤고 12(받은 문서용 메뉴)는 문서가 와야 하는 일이라 보류다(4-98) — 가상 회사 문서 세트 `own`(문서 38건 = 외부 7 · 내규 31, 개정 9건)로 추출 → 개정판 비교 → RDF 그래프와 추론(`DI_OWN`) → 영향 분석과 개정안 → 세 방식 비교가 화면에서 돈다(`/live?demo=docimpact_own`). 운영 VM 에도 같은 코드가 있다(`b1d2766`, 2026-12-26 밤 배포). 고객사 데모(`docimpact`)는 문서 세트가 아직 없다(12단계 — 보류). 실무자에게 줄 검토표를 만들었고 답을 기다린다(4-99) — 4-70 ~ 4-82, 4-96, 4-98, 4-99, 6절 과제 27.
**⑥ DB성능관리 남은 일(2026-12-08 정리)**: 주요 기능으로 남은 것은 **SQL튜닝 하나**(사용자 결정: 뒤로). 나머지는 자료가 와야 만드는 것과 선택 사항뿐이다 — 6절 과제 20.
**운영은 OCI VM `ksh-vm-demo-01`**(systemd `db26ai` + Caddy HTTPS, 2026-10-11 부터), **DB 는 회사 ADB `kshatp01` 의 앱 스키마 `DEMO26AI`**. Mac 은 개발 전용(launchd 선택). **.py 저장 시 uvicorn 이 스스로 재기동**(reload=True) — `.env`·`web/dist` 변경만 수동 `kickstart`.

## 2. 운영 빠른 참조

```bash
# 운영(VM) 반영 = push 후 VM 에서 deploy.sh (pull → pip → web build → restart → health)
git push && ssh -i ~/.ssh/ksh_oci_rsa opc@193.122.126.219 /opt/db26ai/deploy.sh
ssh -i ~/.ssh/ksh_oci_rsa opc@193.122.126.219 journalctl -u db26ai -n 50
# 로컬(Mac) 배포 한 방 (pytest → ruff → npm build → 재기동 → 스모크)
scripts/deploy.sh
# 로컬 재기동만
launchctl kickstart -k gui/$(id -u)/com.db26ai.server
# 헬스 (DB·프로필·문서·ONNX·벡터인덱스 상태 한 번에)
curl -s http://localhost:8247/api/health | python3 -m json.tool
# 로그 (기동 메시지·워밍 결과·경고)
tail -f db26ai.log
# 구문 검사
./venv/bin/python -c "import ast; ast.parse(open('app/routes.py').read())"
# 일회성 DB 작업 (DDL·CTE 는 /api/execute-sql 로 안 된다)
./venv/bin/python <스크립트>     # 반드시 프로젝트 루트 cwd — .env 로딩
```

- **재기동 후 ~15초**간 커넥션 풀 워밍(ONNX 예열)이 백그라운드로 돈다.
  서버는 즉시 응답하지만 첫 벡터 질의는 워밍 완료 후가 정확하다. 로그에 `✓ 커넥션 풀 워밍 완료`.
- `/api/execute-sql` 은 **SELECT 로 시작하는 문장만** 받는다(`WITH` CTE 도 거부).

## 3. 현재 환경 실측 스냅샷 (2026-10-11 갱신 — DB·운영 행. 나머지는 2026-09-05 값이며 이관 후 건수 동일 확인)

| 항목 | 값 |
|---|---|
| **DB** | `kshatp01_low` (회사 ADB, mTLS) · schema **DEMO26AI** · Oracle AI Database 26ai **23.26.4.1.0** (2026-10-11 이관, 4-35) |
| **테넌시** | **회사 테넌시 ADB kshatp01**(서울) — 2026-10-11 Data Pump 이관 완료. 그 전 Free Trial `db26aidemo`(2026-04-14 이관) 는 더 이상 안 씀 |
| **운영 서버** | OCI VM `ksh-vm-demo-01` — https://193-122-126-219.sslip.io (systemd `db26ai` + Caddy). Mac 은 개발 전용 |
| **Wallet** | Mac `~/Dev/Wallets/Wallet_kshatp01` · VM `/opt/db26ai/wallet` |
| **SH 샘플** | SALES 918,843 · CUSTOMERS 55,500 · COSTS 82,112 · TIMES 1,826 · PROMOTIONS 503 · PRODUCTS 72 · COUNTRIES 23 · CHANNELS 5 |
| **Select AI 프로필** | OCI Generative AI(provider=oci, OCI$RESOURCE_PRINCIPAL, ap-osaka-1) — `OCI_SH_PROFILE`(Llama 3.3 70B, 기본) · `OCI_SH_GPTOSS`(gpt-oss-120b) · `OCI_SH_COHERE`(Command A) · `NLQ_RETAIL_PROFILE`(Llama) · `OCI_CHAT_PROFILE`(앱 chat, gpt-oss-120b, max_tokens 16000). 임베딩 cohere.embed-v4.0. 옛 Gemini 프로필·크리덴셜·ACE 는 2026-11-28 삭제(4-40) — 크리덴셜은 ADMIN 소유 `OCI$RESOURCE_PRINCIPAL` 하나, 네트워크 ACL 은 필요 없다 |
| **Vector Store** | 문서 35개(2026-12-26) — `SQL작성가이드.pdf` 79 · `현대Card개인회원약관.pdf` 101 · 공개 투자설명서 1건 252 · `금융투자회사_표준내부통제기준_20261015.pdf` 188(뒤 둘은 시험용 — 둘지 지울지는 사용자 결정 대기, 4-62) · **가상 회사의 내규 31건**(문서 103~133, 조항 단위 — `scripts/di_vector.py own --drop` 으로 지운다) · 청크 2,336(768차원). 원본 PDF 는 앱이 보관하지 않는다(업로드 임시 파일은 처리 뒤 삭제) |
| **ONNX 모델** | `MULTILINGUAL_E5_BASE`(768, 사용 중) · `MULTILINGUAL_E5_SMALL`(384) |
| **임베딩 설정** | `database` / `MULTILINGUAL_E5_BASE` |
| **인덱스** | `VEC_CHUNK_HNSW`(VECTOR, 768차원 고정 — 2026-12-26 다시 만듦, 4-94) · `VEC_CHUNK_HVI`(Hybrid Vector Index, 2026-12-26 다시 만듦 — 2026-09-08 부터 옛 `DOC_CHUNKS_TEXT_IDX` 를 대체) |
| **LLM** | oci / `OCI_CHAT_PROFILE`(gpt-oss-120b) — RAG 답변·AWR 분석을 DB 의 Select AI chat 으로(앱에 키 없음, 2026-11-28). 실측: RAG 수 초, AWR 실제 보고서 25초 |
| **Property Graph** | `ENV_GRAPH`(앱 스키마 = 샘플 환경: 리소스 51 · 관계 110 · 점검 16, `scripts/seed_env_sample.py`). 옛 `SALES_GRAPH` 는 2026-11-28 삭제. 실제 환경 `OCIENV.ENV_GRAPH` 는 아직 없다(oci-ksh-infra 07-1 대기) |
| **RDF · 문서 변경 영향도 분석** (2026-12-26) | 네트워크 `DEMO_RDF`: 기본 예제 `RDF_SAMPLE`(③) · 가상 회사 문서 세트 `own` 의 `DI_OWN_…`(적재 22,961 · 추론 25,892 트리플, OWL2RL VALID, 2026-12-26 13:35). 테이블 `DIA_*` 스물한 개(문서 38건 · 버전 47개 · 조항 단위 6,906 · 개정 9건 · 변경 이벤트 105건). 고정한 실행 결과: 분석 5384 · 개정안 5385 · 비교 5388(Select AI) · 5391(벡터) · 5392(RDF). `APP_DEMO` 3행 — 고객사(문서 세트 없음) · 「샘플 자산운용사」(`own`) · AI Agent |
| **keepalive** | 주 1회 월 09:00 ADB 핑 (OCI Always Free 회수 방지) |
| **저장소** | `elegant-kim/db26ai-demo` — **GitHub 공개(PUBLIC)** ⚠ |
| **프론트** | `web/` Vue 3 SPA 단일 서빙(2026-09-05). 레거시 templates/static 없음. `/` → `/nl2sql` |

**성능 실측 (2026-09-04, 79청크 기준, RAG 제외 SQL 시간):**
vector 95ms · keyword 49ms · hybrid 0.1초대 · compare 39~69ms.
검색 응답 전체는 3~4초이며 나머지는 RAG LLM 호출 시간이다.

## 4. 직전 세션에서 한 일 (2026-09-04, 커밋 `8a5582b` → `6c864fd`)

5개월 만에 재개. 계획서(`docs/ROADMAP.md`)를 세우고 Phase 0·1 을 완료했다.

1. **`019d2a1` 보안** — `docs/` 아래 SQL 5종에 OCI API 개인키·테넌시 OCID·Groq/Google 키가
   평문이었고 `.gitignore`가 그 경로를 막지 않았다(공개 저장소!). 자리표시자로 치환해
   `sql/setup/` 으로 옮기고 원본은 `sql/setup/_private/`(gitignore)로 격리. **git 이력에
   올라간 적은 없음을 전 브랜치·태그에서 확인.**
2. **`c3526d6`** — `/api/health` 가 5개월간 ONNX 모델을 `[]`로 거짓 보고. list 를 dict 로
   취급한 타입 오류 + `except: pass`. 계획서의 "ONNX 재로드 미완" 판단도 이 거짓 보고 탓이었다(정정).
3. **`c4aa907`** — 4월에 미커밋으로 멈춰 있던 Property Graph 작업 완결. PGQ 집계가
   `ORA-49011` 로 0행이었고, SQL/PGQ 가 서로 다른 10행을 보여주고 있었다(정렬 부재).
4. **`fbd06bd`** — `/health` bare except 5곳 전부 로깅 추가, 죽은 `awr_analyzer.py` 517줄 삭제.
5. **`31cf617` (가장 큰 건)** — 4개 검색 모드 중 **2개가 스펙과 다르게 동작**하고 있었다.
   Oracle Text 인덱스 부재로 키워드가 LIKE 폴백(9.9초), 하이브리드는 CONTAINS 를 아예 미사용.
   인덱스 생성 + `hybrid_search` 재작성. **또 업로드가 임베딩 실패를 "성공"으로 보고**하던
   문제(ORA-51932, 임베딩 전량 NULL)도 여기서 잡았다.
6. **`6c864fd`** — 커넥션 풀 워밍 신설 + `vector_search` 스칼라 서브쿼리(5.4초 → 95ms).

**관통하는 패턴**: 고친 버그 4개가 전부 **"실패를 삼키고 성공이라 보고"**하는 코드였다.
`docs/개발노하우.md` 3.1절에 표로 정리했다.

## 4-1. 이어서 한 일 (Phase 2 · X-1 · Phase 3 일부)

| 커밋 | 내용 |
|---|---|
| `f2ec83d` `28ff138` | 문서 체계 L1·L2·L3 구축 + 시크릿 게이트를 **실제로 막도록** 수정 |
| `292e7a5` | `docs/README.md` 인덱스 · 폴더 체계 · changelog |
| `a7f742a` | `design/` 4종 (개요·아키텍처·**API 명세 53개**·DB 설계) + 라우트 docstring 20개 |
| `4fee5ae` | **pytest·ruff 도입** + Select AI 프로필 세션 의존 버그 수정 |
| `4c33db3` | 인앱 매뉴얼 API (화이트리스트 리졸버) |
| `a40bbc4` | 기능 레지스트리 34개 + 기능 지도 API |

**pytest 가 곧바로 진짜 버그를 둘 잡았다.** 특히 로그에 남아 있던 간헐적 500 의 정체가
`ORA-20046` 이었다 — `profile_name` 을 비워 `GENERATE` 를 부르면 Oracle 이 **세션 프로필**로
폴백하는데 `SET_PROFILE` 은 세션 단위이고 커넥션 풀은 요청마다 다른 세션을 준다.
**커넥션 풀 워밍으로 커넥션이 5개가 되면서 발생 확률이 오히려 올라갔다.**
`resolve_profile()` 로 항상 이름을 명시해 해결.

### 검증 명령 (이제 존재한다)

```bash
./venv/bin/python -m pytest tests/ -q   # 45 passed (서버 없으면 통합 자동 skip)
./venv/bin/ruff check .                 # All checks passed
scripts/check-secrets.sh                # 커밋 전 필수
```

## 4-2. ✅ Phase 3 완료 — 인앱 매뉴얼

**앱에 7번째 탭 「매뉴얼」이 생겼다.** 이제 소스 폴더를 뒤지지 않고 화면에서 문서를 읽는다.

| ID | 산출물 |
|---|---|
| 3-1·3-2 | `app/guide_docs.py` 화이트리스트 리졸버 + `/api/guide/docs[/{key}]` |
| 3-3 | `app/feature_registry.py` 6탭 **34개 기능 카탈로그** + `/api/guide/features` |
| 3-4~3-7 | `docs/guides/` 4종 (사용자 296줄 · 운영 230 · 트러블슈팅 254 · 데모시연 147) |
| 3-8 | 레거시 UI 「매뉴얼」 탭 — 기능 지도 + 문서 뷰어 (`?v=75`) |

**새 가이드를 추가하려면**: `docs/guides/` 에 `NN_제목.md` 로 넣고
`routes.py: _GUIDE_WHITELIST` 에 한 줄 추가. 번호 prefix glob 이라 코드 변경은 그 한 줄뿐이다.
**새 기능을 만들면** `app/feature_registry.py` 에 한 줄 추가한다.

> `renderDoc()`(app.js)은 `renderMarkdown()`과 별개다 — 가이드에 `<스크립트>` 같은
> 자리표시자가 많아 **HTML 이스케이프가 필요**한데, AWR 렌더링에 영향을 주지 않으려고
> 분리했다. **Phase 5 SPA 이식 때 통합 대상.**

## 4-3. ✅ Phase 4 완료 (2026-09-05, Fable 5.1) — 다음은 5-0

| 산출물 | 내용 |
|---|---|
| `docs/design/05_SPA_이식_설계서.md` | 결정 10건 · 사이드바 항목의 새 위치(IA 매핑) · 디렉터리 · 레이어(api/normalize/sse/stores) · `/legacy` 공존과 롤백 · 탭별 컴포넌트 트리 · 품질 게이트 |
| `docs/design/06_디자인_시스템.md` | 토큰(Oracle 재매핑) · 타이포 측정값 · 레이아웃 골격 · 컴포넌트 15종 스펙 · 상태 표현 · 편차 분류 |
| `docs/design/captures/` | investhub 실제 화면 5장 + db26ai 현재 1장 (헤드리스 Chrome, 1440px) |

**꼭 알아둘 결정**: 좌측 사이드바를 없애고 investhub 골격(상단 메뉴 → h1 → 서브탭 pill → 카드)으로 간다(D1).
백엔드 API 는 손대지 않고 응답 키 불일치는 `lib/normalize.ts` 한 층이 흡수한다(D2).
`/` 는 SPA, `/legacy` 는 기존 화면이며 `web/dist` 를 지우면 `/` 가 레거시로 돌아간다(D3 = 롤백).

**다음 작업 = 5-0 디자인 토대 (★ Fable)**. 설계서 05 §6.0 의 표가 곧 작업 목록이다.
착수 전 사용자가 05 §0 결정 요약과 06 §10 확인 포인트를 훑고 이의가 없으면 그대로 간다.

## 4-4. ✅ Phase 5-0 완료 (2026-09-05, Fable 5.1)

**`web/` 62개 파일 신설, `/` 에서 새 화면이 서빙 중.** 이식 전 7탭은 `LegacyStub` 이고 메뉴에서 `/legacy#탭` 으로 나간다.

| 만든 것 | 위치 |
|---|---|
| 토큰(Oracle Red 재매핑)·타이포·베이스 | `web/src/styles/tokens.css` |
| 헤더(56px `#312D2A`)·상단 메뉴·상태칩·테마 토글·토스트 | `web/src/components/layout/` |
| investhub ui 13종 이식 | `web/src/components/ui/` |
| db26ai 고유 ★ SqlBlock·ResultTable·CompareView·EmptyState·SubTabs·Segmented·PageHeader | `web/src/components/demo/` |
| api(GET 재시도)·normalize(D11)·sqlHighlight·format·markdown·theme·menu | `web/src/lib/` |
| system 스토어(health 30초 폴링·토스트)·useHealth·useSubTab | `web/src/stores/` `composables/` |
| FastAPI 공존 서빙(`/`·`/legacy`·`/assets`·catch-all·`/api/*` JSON 404) | `main.py` |
| 레거시 해시 shim(`/legacy#tab`)·헤더 "새 화면" 링크·v=76 | `static/js/app.js` `templates/index.html` |
| `scripts/deploy.sh` · 서빙 테스트 4개(총 50) | |
| 검증 화면 `/styleguide` + 캡처 `captures/db26ai_after_*` | |

**5-1 을 시작할 때**: `lib/menu.ts` 의 graph `migrated: true`, `pages/Graph.vue` 를 LegacyStub 에서 실제 화면으로,
`app/routers/graph.py` 분리(설계서 05 §6.1). 조립 규칙 = "Card 안에 SqlBlock + ResultTable", 비교는 CompareView.

**미결(5-7 에서 정리)**: 헤더 라벨은 짧게(`NL2SQL`·`Vector Search`…) 두었고 기능 레지스트리 `tab_label` 은
레거시 풀네임 그대로다. 페이지 h1 은 풀네임을 쓰므로 "화면 라벨 = 레지스트리" 규칙은 h1 기준으로 지켜진다.

## 4-5. ✅ Phase 5-1 완료 (2026-09-05, Fable 5.1)

**Property Graph 가 첫 이식 탭이다.** 메뉴 `migrated: true` → `/graph` 가 SPA 로 열리고 나머지 5탭은 아직 `/legacy#탭`.

| 만든 것 | 위치 |
|---|---|
| 페이지 + 서브탭 4개(`?sub=manage\|compare\|pattern\|viz`) | `web/src/pages/Graph.vue` · `pages/graph/Graph{Manage,Compare,Pattern,Viz}.vue` |
| 스토어(질의 목록 1회 로드·결과 캐시·busy 상태) · 타입드 API | `web/src/stores/graph.ts` · `lib/graph.ts` |
| **「실행 쿼리 확인」 슬라이드 패널 — 전 탭 공통 부품** (`endpoint` 만 바꿔 재사용) | `web/src/components/demo/RecentQueriesPanel.vue` |
| **그래프 시각화 신설** — 레거시는 자리표시자("향후 구현 예정")였다. 패턴 질의 0 결과를 SVG 이분 그래프로(간선 굵기=매출, 색=카테고리). 라이브러리 없음 | `pages/graph/GraphViz.vue` |
| `?run=1` 자동 실행 규약 — 딥링크·시연·헤드리스 캡처용 | compare/pattern/viz 의 `onMounted` |
| 백엔드 라우터 분리 1호 `app/routers/graph.py` (경로·응답 불변, 테스트 50 그대로) + API 명세 생성기 `scripts/gen_api_doc.py` | |
| 기능 레지스트리 graph 5항목 `path` → 실제 딥링크(`/graph?sub=…`) | `app/feature_registry.py` |
| 캡처 4장 `captures/db26ai_graph_{compare_light,compare_dark,manage_light,viz_light}.png` | 사용자 확인 포인트 ② 제시용 |

**여기서 확정된 조립 규칙(5-2~5-6 이 상속)**: 페이지 = `PageHeader`(우상단 `RecentQueriesPanel`) › `SubTabs` › `KeepAlive` 로 서브탭 컴포넌트 전환.
서브탭 = `Card` 하나 안에 [입력 행(`SearchableSelect`+`Button`)] › [`LoadingBlock` | `EmptyState` | 결과]. 결과 = `SqlBlock` + `ResultTable`,
비교는 `CompareView`(좌·우 슬롯에 같은 조합, `equal=rowsEqual(...)`). 응답 → `Rows` 변환은 `lib/normalize.ts` 에서만.
페이지가 API 를 직접 부르지 않는다 — `lib/<tab>.ts`(타입드 호출) → `stores/<tab>.ts`(상태) → 페이지.

**5-2 를 시작할 때**: `lib/menu.ts` productivity `migrated: true`, `pages/Productivity.vue` 를 위 규칙대로, `app/routers/productivity.py` 분리
(`routes.py` 의 `# === 개발생산성` 블록을 `routers/graph.py` 와 같은 모양으로), 레지스트리 `path` 갱신, `scripts/gen_api_doc.py` 재실행.
~~모델은 Opus 5~~ → 사용자 결정(2026-09-05): **5-2·5-3 도 Fable 로 진행.** 5-1 실측 시간은 측정되지 않았다.

## 4-6. ✅ Phase 5-2 완료 (2026-09-05, Fable 5.1)

**사용자 확인 포인트 ② 확정: SQL 블록은 두 테마 모두 다크 유지** (D10 그대로). 5-1 의 조립 규칙을 그대로 따라 두 번째 탭을 옮겼다.

| 만든 것 | 위치 |
|---|---|
| 페이지 + 서브탭 2개(`?sub=lockfree\|priority`) | `web/src/pages/Productivity.vue` · `pages/productivity/{LockFree,PriorityTx}.vue` |
| 스토어 — 결과는 한 번에 오지만 **한 단계씩 드러내는 연출**(첫 0.3초, 이후 1.2초; 레거시 계승) + [바로 보기] | `web/src/stores/productivity.ts` · `lib/productivity.ts` |
| **`StepList.vue`** — 단계 카드 목록(성공/거부 토큰 색, 단계별 SqlBlock, 진행 중 표시). 5-3 ETag 시뮬·5-6 업로드 파이프라인이 재사용 | `web/src/components/demo/StepList.vue` |
| **`VersusBox.vue`** — "기존 방식 vs 26ai" 두 칸 비교 상자. graph 관리 화면도 이걸로 바꿨다 | `web/src/components/demo/VersusBox.vue` |
| Priority 화면에 **정직한 안내** 추가 — ADB 는 `PRIORITY_TXNS_MODE` 를 못 바꿔 1단계만 실제 실행, 2~6단계는 설명 (레거시는 이 사실을 숨겼다) | `PriorityTx.vue` |
| 라우터 분리 2호 `app/routers/productivity.py` (경로·응답 불변) | |
| 회귀 테스트 `TestProductivity` 2개 — 동시 차감 성공·CHECK 거부·최종 잔액 400 을 고정 (총 52) | `tests/test_api_smoke.py` |
| 레지스트리 productivity 3항목 딥링크 · 캡처 3장 `captures/db26ai_productivity_*` | |

**5-3 을 시작할 때**: duality 도 같은 순서 — `lib/menu.ts` migrated, `pages/Duality.vue` + `pages/duality/` 4서브탭(views·compare·crud·etag),
`app/routers/duality.py`(routes.py 의 `# === JSON Duality` 블록), 레지스트리 path, `gen_api_doc.py`. 관계형 vs JSON 은 `CompareView`
(우측은 `SqlBlock lang="json"`), ETag 는 `StepList`, 문서 CRUD 는 `ResultTable` 클릭 → 편집 카드. 설계서 05 §6.3.

## 4-7. ✅ Phase 5-3 완료 (2026-09-05, Fable 5.1)

**이식하면서 백엔드 버그 2건을 찾았다 — 둘 다 HTTP 200 뒤에 숨어 있었다** (`개발노하우.md` 3.1 표에 5·6번째 행으로 추가):

| 증상 | 원인 | 고침 |
|---|---|---|
| 관계형 vs JSON 비교의 관계형 쪽이 5개월간 `ORA-03049` | `FROM admin.customers c SAMPLE(5)` — SAMPLE 은 별칭 **앞**에 와야 한다. 게다가 양쪽이 `SAMPLE` 무작위라 비교 자체가 불가능했다 | 양쪽 다 PK 오름차순 + `FETCH FIRST n` → 같은 엔티티가 마주 본다. 테스트가 id 배열 일치를 고정 |
| ETag 시뮬이 4단계에서 끊기고 `error` 동반, **고객 5명의 신용한도가 +1 씩 오염** | 4단계는 WHERE 로 흉내 냈고, 5단계 원복이 옛 ETag 를 실은 문서로 UPDATE → 진짜 ETag 검사(ORA-42699)가 거기서 터짐 → `except: pass` | 4단계가 **DB 의 ORA-42699 거부**를 그대로 보여준다(진짜 낙관적 잠금). 원복은 `_metadata` 를 뺀 문서로(검사 생략). 오염 5건은 SH 표준값으로 되돌렸다(`UPDATE … -1 WHERE IN (1501,5001,7001,11001)`) |

| 만든 것 | 위치 |
|---|---|
| 페이지 + 서브탭 4개(`?sub=views\|compare\|crud\|etag`) | `web/src/pages/Duality.vue` · `pages/duality/Duality{Views,Compare,Crud,Etag}.vue` |
| 스토어(뷰 목록 1회 로드·비교/문서/ETag 결과 캐시) · 타입드 API · `normalize.fromDualityRelational` | `web/src/stores/duality.ts` · `lib/duality.ts` |
| 비교 = `CompareView`(좌 `ResultTable`, 우 `SqlBlock lang="json"` ↔ **앱 화면 카드** `Segmented` 토글). `equal` 은 PK/_id 배열 일치, 배너 문구는 `equalText` prop | `DualityCompare.vue` |
| 문서 CRUD = 목록(클릭 행) → 편집 카드(textarea + ETag 배지 + 저장). 저장 성공 시 새 ETag 를 textarea 의 `_metadata` 에 되써서 연속 저장이 된다 | `DualityCrud.vue` |
| ETag 시뮬 = `StepList`(ETag 배지 지원 — `Step.etag`, 공용 타입 `lib/types/steps.ts`) | `DualityEtag.vue` · `StepList.vue` |
| 라우터 분리 3호 `app/routers/duality.py` · 테스트 `TestDuality` 2개 강화(총 52) · 레지스트리 5항목 딥링크 · 캡처 `captures/db26ai_duality_*` | |

**5-4 를 시작할 때 (AWR, ★ Fable)**: 서브탭 없이 한 페이지. SSE(`POST /api/awr/analyze`) 수신용 `composables/useSse.ts` 를 먼저 만들고,
`PipelineProgress`(SSE 단계) · `SessionTabs` · `ScoreGauge`(7 카테고리) · `KvGrid` · 액션아이템 · 후속질문 · 원문 모달 순으로. 설계서 05 §6.4.
**완료 판정은 픽셀이 아니라 정보 누락 0** — 기존 분석 JSON 을 그대로 넣어 렌더가 같은가. `app/routers/awr.py` 분리.

## 4-8. ✅ Phase 5-4 완료 (2026-09-05, Fable 5.1)

**문서와 코드가 갈라져 있던 것 하나 정정**: CLAUDE.md·설계서는 AWR 분석을 SSE 라고 적었지만 **`POST /api/awr/analyze` 는 분석이 끝난 뒤 JSON 을 한 번 돌려준다**(30~120초).
레거시 화면의 진행 표시는 타이머 연출이었고, 새 화면도 같은 연출을 유지한다(`stores/awr.ts`). SSE 는 PDF 업로드뿐이다 → `useSse` 는 5-6 에서 만든다.

| 만든 것 | 위치 |
|---|---|
| 페이지(서브탭 없음): 업로드 카드(드롭존 + LLM 셀렉트) › 진행 카드 › `SessionTabs` › 보고서 | `web/src/pages/Awr.vue` · `pages/awr/{AwrUpload,AwrReport,AwrSection}.vue` |
| 보고서 = 분석 정보 배지 행(옛 사이드바) › 점수 카드 7(막대, 80/60/40 톤) › 8섹션 카드(접기; data→`KvGrid` · table(s)→`ResultTable` · interpretation) › 액션아이템(우선순위 배지·근거·기대효과) › 후속질문(`ChatThread`+`ChatComposer`) › 원문 iframe 모달 | `AwrReport.vue` |
| **공용 부품 4종 신설** — `PipelineProgress`(링 % + 단계, 5-6 업로드 재사용) · `KvGrid` · `SessionTabs` · `ChatThread`/`ChatComposer`(5-5·5-6 의 대화 화면 기초) + `lib/types/chat.ts` | `web/src/components/demo/` |
| `.md-body` 마크다운 스타일(06 §5.13) — 후속질문 답의 표·목록. 5-7 가이드 문서 렌더가 같은 클래스를 쓴다 | `web/src/styles/tokens.css` 끝 |
| `?load=<json url>` — 저장해 둔 분석 응답을 세션으로 연다(시연·캡처용). 픽스처는 **커밋하지 않는다**(고객 DB 이름이 든 실제 AWR) — `web/dist/awr_sample.json` 에 세션 한정으로 둔다 | `stores/awr.ts` `loadFromUrl` |
| 라우터 분리 4호 `app/routers/awr.py` (routes.py 에 남아 있던 잔존 헤더·상수도 정리) · 레지스트리 extra 4항목 → `/awr` | |
| 캡처 `captures/db26ai_awr_report_{light,dark}.png` (샘플 = `~/Dev/db26ai-demo/awr분석/awrrpt_1_199355_199359.html`, RAC+Exadata, Gemini 73초) | |

**5-5 를 시작할 때 (NL2SQL, ★ Fable — 앱의 첫 화면)**: 사용자 확인 포인트 ①(실행 모드 7종 배치: 세그먼트 vs 셀렉트, 두 안 시연)과 ④(스레드 폭 `max-w-[960px]`) 가 여기 있다.
`ChatThread`/`ChatComposer` 를 확장(결과 블록 = `SqlBlock`+`ResultTable`+차트+실행계획 버튼, 컴포저 위 슬롯에 프로필 셀렉트·모드 세그먼트·예시 질문). 서브탭 `ask|schema`(스키마 트리 + Annotation 적용/제거).
`app/routers/nl2sql.py`(ask·profiles·set-profile·annotations·schema-info·explain-plan·execute-sql). 5-5 가 끝나면 `homePath()` 가 `/nl2sql` 로 바뀐다(menu.ts 의 첫 migrated). 설계서 05 §6.5.

## 4-9. ✅ Phase 5-5 완료 (2026-09-05, Fable 5.1) — 확인 포인트 ①·④ 확정

**`/` 가 이제 `/nl2sql` 로 열린다** (`menu.ts` 의 `homePath()` — nl2sql 이 migrated 면 첫 화면). 앱의 얼굴이 새 화면이 됐다.

| 만든 것 | 위치 |
|---|---|
| 페이지 + 서브탭 2(`?sub=ask\|schema`). 스레드·컴포저는 ~~폭 960 중앙 정렬~~ → **전체 폭**(확인 포인트 ④, 2026-09-05 사용자 지시로 변경: "첫 탭만 좁아 보인다") | `web/src/pages/Nl2sql.vue` · `pages/nl2sql/{Nl2sqlAsk,Nl2sqlAnswer,Nl2sqlSchema}.vue` |
| 스토어 — 프로필(기본 GROQ_SH_PROFILE)·실행 모드·스레드·스키마·Annotation. 레거시 sendQuestion/executeAction/processResult 를 그대로 옮기고 결과는 `Rows` 로 | `web/src/stores/nl2sql.ts` · `lib/nl2sql.ts`(ACTIONS·ACTION_BUTTONS·예시 질문) · `lib/annotations.ts`(SH 세트 — app.js 에서 이전) |
| 어시스턴트 메시지 = 카드 없는 블록: 프로필 속성 표 · 생성 SQL(`SqlBlock`) · 결과 표(`ResultTable`) · **차트(Bar/Line/Donut, 세그먼트 전환)** · 서술(md-body) · 프롬프트(text) · 실행계획 · 후속 버튼 행(캐시된 것은 primary) | `Nl2sqlAnswer.vue` |
| `ChatThread` 에 `user`/`assistant` 스코프 슬롯 + `minHeight` — 결과 블록을 꽂는 자리. 5-6 도 같은 방식 | `components/demo/ChatThread.vue` |
| 컴포저 위 슬롯: 프로필 셀렉트 · **실행 모드 세그먼트 7종** · 예시 질문 셀렉트. 아래 줄: SELECT 직접 실행 + 대화 비우기 | `Nl2sqlAsk.vue` |
| 딥링크 `?profile=…&action=runsql&q=…&run=1` (캡처·시연) | |
| **기본 프로필을 GEMINI 우선으로** — 2026-09-05 GROQ_SH_PROFILE 이 DB 자격증명 문제(`ORA-20404 Object not found - bearer://api.groq.com/...`)로 모든 질문에 실패한다. Groq 를 고치면 `stores/nl2sql.ts` 의 `PREFER` 순서만 되돌리면 된다 | `stores/nl2sql.ts` |
| 라우터 분리 5호 `app/routers/nl2sql.py`(8 라우트 + 모델 3 + VALID_ACTIONS). routes.py 에는 health·llm/providers·vector·guide 27개만 남았다 | |
| 캡처 3장 `captures/db26ai_nl2sql_{ask_light,ask_dark,schema_light}.png` | 확인 포인트 ①·④ 근거 |

**사용자 확인 포인트 ①·④ 확정 (2026-09-05)** — ① 세그먼트 한 줄("계속 진행" = 기본안). ④ 는 처음 960 중앙 정렬로 갔다가 **사용자 지시로 전체 폭으로 변경** — 서브탭마다 폭이 다르면 첫 탭만 좁아 보인다. NL2SQL 질문·Vector 검색 모두 다른 화면과 같은 1400 컨테이너를 채운다. B 셀렉트 분기와 캡처는 삭제(git 125bfdd 에 남음).

**5-6 을 시작할 때 (Vector, ★ Fable — 상태 의존 최상위)**: 스토어를 먼저 설계한다(세션·모드·임베딩 설정이 서로 참조 — R2). `composables/useSse.ts`(fetch+ReadableStream) 는 여기서 만든다 —
업로드만 SSE 다. 서브탭 `search|docs|store|embedding`. 검색은 `SessionTabs` › `ChatThread`(답변 + `ChunkCard` 목록 + 시각화) + 컴포저 슬롯에 검색모드 `Segmented` 4 · top_k · LLM. compare 모드는 `CompareView`.
업로드는 드롭존 › `PipelineProgress`(SSE, **warning 표시**) › 문서 목록. 임베딩·ONNX 탭에 **차원 경고 배너**(HNSW 함정). `app/routers/vector.py`(25개). 설계서 05 §6.6. 완료 판정: 4모드 회귀 · 자연어 질문 keyword>0 · 세션탭 전환 시 대화 보존.

## 4-10. ✅ Phase 5-6 완료 (2026-09-05, Fable 5.1)

**6개 데모 탭이 전부 새 화면이다.** 레거시(`/legacy`)로 남은 것은 「매뉴얼」 탭 하나. 상태가 가장 얽힌 vector 는 스토어를 먼저 설계했다(R2):
임베딩 설정 → 문서/업로드(SSE) → 검색(세션) → Store 점검 네 덩어리, 화면은 스토어만 본다.

| 만든 것 | 위치 |
|---|---|
| 페이지 + 서브탭 4(`?sub=search\|docs\|store\|embedding`). 레거시의 5메뉴(store·upload·search·query·onnx) 중 query 는 헤더 「실행 쿼리 확인」 + Store 탭의 EXPLAIN PLAN 으로 흡수 | `web/src/pages/Vector.vue` · `pages/vector/Vector{Search,Answer,Docs,Store,Embedding}.vue` |
| **`composables/useSse.ts`** — fetch + ReadableStream 파서(event/data). 이 앱의 유일한 SSE 소비자 = PDF 업로드 | |
| 스토어 — 임베딩 소스/모델/ONNX/인덱스 · 문서 · 업로드 파이프라인(5단계 + 임베딩 진행률 + `warning`) · 검색(모드 4 · top_k · LLM · 세션 탭) · Store 점검 · ONNX 적재 | `web/src/stores/vector.ts` · `lib/vector.ts` |
| 검색 답변 = md-body 답 · **`ChunkCard`**(출처·점수 배지·유사도 막대·4줄 접기) · SQL · 후속(임베딩 과정/키워드 비교/인덱스 정보/**2D 시각화 `ScatterChart`**). compare 모드는 `CompareView` 좌 키워드/우 의미 | `VectorAnswer.vue` · `components/demo/ChunkCard.vue` · `components/ui/ScatterChart.vue` |
| 세션 탭: 「현재」 + 보관 세션(임베딩 소스를 바꾸면 자동 보관, 수동 「세션으로 보관」도 있음). 보관 세션은 읽기 전용 | `SessionTabs` 에 탭별 `closable` 추가 |
| 업로드: 드롭존 › `PipelineProgress`(SSE step/progress/done/error, 단계별 ms, 임베딩 n/N) › 결과 요약 + **warning 배너**(임베딩 없이 저장된 청크 수) › 문서 목록(삭제 ConfirmModal) | `VectorDocs.vue` · `PipelineProgress` 에 `time`·`barLabel` 추가 |
| 임베딩·ONNX: 소스 세그먼트(변경 → 확인 2단계: 변경 → 초기화?) · 모델 셀렉트 · **차원 경고 배너**(인덱스 모델 ≠ 현재 모델이면 ORA-51932 예고 — 열린 과제 1의 화면 대응) · 모델 목록(선택/테스트/삭제) · 로컬/Object Storage 적재 · PL/SQL 참고 | `VectorEmbedding.vue` |
| Store: VersusBox 도입 · 테이블 생성/초기화 · 조회 3종(`ResultTable`) · EXPLAIN PLAN | `VectorStore.vue` |
| 라우터 분리 6호 `app/routers/vector.py`(22 라우트). **routes.py 에는 health · llm/providers · guide 3개 = 5개만 남았다** | |
| **백엔드 결함 수정**: PDF 텍스트 추출(pdfplumber, 동기)이 이벤트 루프를 막아 195쪽 PDF 에서 84초간 SSE 가 1단계에 멈춰 보이고 서버 전체가 응답하지 않았다 → `asyncio.to_thread`. 실측(자동차보험약관.pdf 3.6MB): 추출 84초 · 800청크 · 임베딩 약 50초 | `app/vector_search.py` |
| 딥링크 `?sub=search&mode=hybrid&q=…&run=1` · 레지스트리 vector 10항목 딥링크 · 캡처 `captures/db26ai_vector_*` | |

**5-7 을 시작할 때 (매뉴얼 + ⌘K, 계획서상 Opus — 사용자가 Fable 로 이어가는 것도 허용)**: `Manual.vue` 서브탭 3(기능 지도 `/api/guide/features` · 사용 설명서 `DocViewer`(md-body) · 현재 상태·계획),
`CommandPalette`(⌘K, 데이터는 `/api/guide/features`), 헤더 `?` = `/manual`(확인 포인트 ⑤). 레지스트리 `tab_label` 과 헤더 짧은 라벨 정리(§4-4 미결). 그 뒤 Phase 6(레거시 삭제·문서 동기화·UI 검수).

## 4-11. ✅ Phase 5-7 완료 (2026-09-05, Fable 5.1) — Phase 5 끝

**7페이지가 전부 새 화면이다. `/legacy` 는 이제 아무 메뉴에서도 열리지 않는다** (Phase 6-1 에서 파일째 삭제).

| 만든 것 | 위치 |
|---|---|
| `/manual` 서브탭 3: 기능 지도(`/api/guide/features`, 탭별 카드 + 검색 + [이동] 딥링크) · 사용 설명서 · 현재 상태·계획(`DocViewer`, `?doc=key`) | `web/src/pages/Manual.vue` · `pages/manual/{FeatureMap,ManualDocs}.vue` · `components/demo/DocViewer.vue` |
| **⌘K 빠른 이동** — investhub CommandPalette 이식. 메뉴 7 + 기능 34, 최근 5(localStorage). 헤더에 🔍 ⌘K 버튼 | `components/layout/CommandPalette.vue` · `stores/guide.ts` |
| 헤더 `?` → `/manual` (확인 포인트 ⑤ — 기본안대로 진입) | `AppShell.vue` |
| 레지스트리: 「시스템 상태」 항목을 헤더 상태칩 기준으로 정정. 6탭 34항목 전부 실제 딥링크 | `app/feature_registry.py` |
| 문서 렌더는 `.md-body`(marked + DOMPurify) 하나 — 레거시의 정규식 렌더러 2개(renderMarkdown/renderDoc)는 사라진다(D6) | |
| 캡처 `captures/db26ai_manual_{features_light,features_dark,guide_light}.png` | |

**Phase 6 착수 순서**: 6-1 레거시 3파일(`templates/index.html`·`static/js/app.js`·`static/css/style.css`) + `/legacy` 라우트 + `main.py` 의 dist 폴백 + `LegacyStub`·`legacyUrl`·`migrated` 플래그 삭제 →
6-2 (routes.py 분리는 이미 끝) → 6-3 UI 검수(★ Fable: 6탭 캡처를 06 §10 다섯 분류로 재점검, 다크 캡처 갱신) → 6-4 문서 동기화(CLAUDE.md 프론트 절·개발노하우 §4·가이드 01·README) → 배포 스크립트 점검.

## 4-12. ✅ Phase 6-1 · 6-2 · 6-4 완료 (2026-09-05, Fable 5.1) — 레거시 삭제, SPA 단일 서빙

| 한 것 | 내용 |
|---|---|
| 6-1 레거시 삭제 | `templates/index.html`(2,724줄) · `static/js/app.js`(2,890) · `static/css/style.css`(3,000) 삭제. `main.py` 에서 `/legacy`·`/static`·Jinja2·dist 폴백 제거 → 비-API 경로는 전부 `web/dist/index.html`, dist 없으면 503 JSON. `requirements.txt` 에서 jinja2 제거 |
| 프론트 정리 | `menu.ts` 의 `migrated`·`legacyTab`·`legacyUrl` 삭제, `LegacyStub.vue` 삭제, TopNav·MobileDrawer·AppShell·StatusChips 는 항상 라우터. `homePath()` = `/nl2sql` |
| 테스트 | `TestServing` 을 SPA 단일 서빙 기준 4개로 교체(`/`·딥링크·`/legacy`(SPA 셸)·미정의 API 404). 전체 통과 |
| 6-2 | 이미 5-1~5-6 에서 탭별 분리 완료 — `routes.py` 는 공통 5개 |
| 6-4 문서 동기화 | CLAUDE.md 프론트 절(공존 서술·캐시버스팅 규칙 삭제) · 개발노하우 §2 표·§4 도입부 · 가이드 01 §0 「화면 구성」을 새 화면 기준으로 다시 그림 · 02 레거시 절 삭제 · 03/04 「사이드바」 표현 정정 |


## 4-13. ✅ Phase 6-3 · 6-5 · 6-6 완료 (2026-09-05, Fable 5.1) — 계획서 끝

**6-3 UI 검수** — 7페이지 × 라이트/다크 14장(`captures/final_<tab>_{light,dark}.png`)을 06 §10 다섯 분류로 점검:

| 분류 | 결과 |
|---|---|
| A 의도된 편차 | 헤더 차콜 · SQL 다크 블록(두 테마) · 레드 액센트 — 전 페이지 일관. 사용자 확정 ②③ + 기본안 ①④⑤ |
| B 도메인 편차 | CompareView·StepList·VersusBox·ChunkCard·PipelineProgress·ScatterChart·GraphViz·SessionTabs·RecentQueriesPanel — investhub 에 없는 db26ai 부품, 토큰만 사용 |
| C 밀도 | 카드 패딩 24 · 서브탭 pill · 표 8px/14 — 기준선과 동일. 비교 화면의 좌우 SQL 블록 높이 차는 06 §5 의 `items-start` 규칙대로 둠 |
| D 색 | 컴포넌트에 hex 없음(차트 팔레트·GraphViz 카테고리색만 상수). 다크에서 배지·막대·코드 블록 대비 확인 |
| E 상태 | 로딩(LoadingBlock/PipelineProgress)·빈 상태(EmptyState)·오류(배너, 삼키지 않음)·경고(warm 배너) 전 탭 존재 |

교정 1건: 기능 지도의 `how` 문구에 마크다운 강조·백틱이 평문으로 찍혀 레지스트리 문자열을 평문으로 정리.

**6-6 회귀** — pytest 53개 통과. 7탭 실제 조작(브라우저 패널): NL2SQL runsql→차트→SQL 보기, Vector 하이브리드→시각화→업로드 SSE(101청크), Duality 비교→앱 화면 토글→CRUD 저장→ETag 시뮬, Graph 3쿼리 동일 배너·시각화, 생산성 2시뮬 연출, AWR 픽스처 렌더→후속질문→원문 모달, 매뉴얼 기능 지도·문서·⌘K.

**이 뒤에 열린 과제만 남는다** — §6 표. 특히 7번(GROQ 프로필 ORA-20404)은 사용자 판단.

## 4-14. Select AI 독립 실행 SQL 3종 세트 (2026-09-07, Opus 5)

**계기** — 사용자가 "앱 화면이 아니라 SQL 만으로 세팅·시연하던 옛 파일 2개를 검토해 달라"고 요청.
검토 결과 두 파일은 **다른 환경에서 쓰던 작업 로그**였고 이 ADB 에서는 첫 줄부터 깨졌다.

| 발견 | 내용 |
|---|---|
| 프로필명 불일치 | `set_profile('GROQ_PROFILE')` — 실제는 `GROQ_SH_PROFILE`. 두 파일 모두 시연 첫 줄에서 ORA-20000 |
| 실행 순서 역전 | 프로필의 `object_list` 가 `ADMIN.*` 인데 ADMIN 복제(CTAS)는 180줄 뒤에 있었다 |
| 스키마 불일치 | 대본은 `SH` 를 조회하는데 프로필은 `ADMIN` 을 본다 |
| DROP 블록 | `DROP_PROFILE` 4개가 한 BEGIN/END — 첫 실패가 나머지를 막는다 |
| 죽은 설정 | `OCI_CRED` 생성 — 참조하는 프로필 없음, 현재 DB 에도 없음. SSB 프로필 2개도 대상 테이블이 주석 처리돼 있었다 |
| 시크릿 | `create user mhmc identified by Welcome12345` 가 **두 파일에 각각** + 무관한 고객사 테이블명 |

**기존 2개는 보존**(다른 환경용, 사용자 지시). 새로 3개를 추가했다:

| 파일 | 내용 |
|---|---|
| `sql/setup/51_selectai_adb_setup.sql` | §0 사전확인 → §1 SH→ADMIN 복제 → §2 ACL → §3 크리덴셜 → §4 프로필 2개 → §5 Annotation 59건 → §6 검증 6종 |
| `sql/setup/52_selectai_adb_demo.sql` | §0 프로필·워밍업 → §2 액션 6종 → §3 한국어 질문 → **§4 Annotation 효과 비교(핵심)** → §5 멀티턴 → §6 함수 호출 → §7 실행계획·프로필 전환 |
| `sql/setup/53_selectai_adb_teardown.sql` | 프로필 → 크리덴셜 → Annotation → ACL 순 원복. **테이블 삭제(§5)는 주석 처리**(다른 탭의 기반이라) |

**실측으로 확인한 것** (추측으로 쓰지 않기 위해 전부 이 ADB 에서 돌렸다):

- `select AI` 축약구문에서 액션 6종(`runsql`·`showsql`·`narrate`·`explainsql`·`showprompt`·`summarize`) 전부 동작
- `explainsql` 은 한국어 지시를 질문에 직접 붙여야 한국어로 답한다(앱은 자동으로 붙인다)
- `summarize` 는 질의 **결과**가 아니라 **프롬프트 텍스트**를 요약한다 — 짧은 질문에는 쓸모가 없다
- **`ANNOTATIONS (ADD Display ...)` 는 덮어쓰지 않고 중복 행을 만든다** → `개발노하우.md` 3.3 에 추가
- §5 블록 왕복 검증: 59건 적용 → 0건 제거 → 59건 복원, 중복 0
- 검증 쿼리 12개 전부 오류 없이 실행

**Annotation 목록은 손으로 옮기지 않았다** — 정본 `web/src/lib/annotations.ts` 에서 생성했다(59건 일치).
내용을 바꿀 때는 TS 를 먼저 고치고 51번 §5 를 다시 생성한다.

## 4-15. NL2SQL 액션 라벨 `영문(한글)` + 「환경 확인」 3종 (2026-09-07, Opus 5)

> **② 는 4-16 에서 폐기됐다** — 사용자가 "직관적이지 않고 일관성이 떨어진다"고 기각. ① 라벨은 유지.

**요청** — ① Select AI 옵션 라벨이 전부 한글이라 실제 action 이름을 알 수 없다 → `runsql(실행)` 형태로.
② 프로필 속성만 보여주지 말고 네트워크 ACL·크리덴셜도 같은 버튼 방식으로 확인하게.

**① 라벨** — `web/src/lib/nl2sql.ts` 의 `ACTIONS` 7종을 `showsql(SQL 보기)`처럼 바꿨다.
영문이 곧 `DBMS_CLOUD_AI.GENERATE` 의 action 값이자 `SELECT AI <영문> <질문>` 의 이름이라 화면이 그걸 가르쳐야 한다.
답변 아래 후속 버튼(`ACTION_BUTTONS`)도 영문으로 통일하되 **`차트`·`실행계획`만 한글로 남겼다** —
그 둘은 Select AI 액션이 아니라 앱이 붙인 기능이라, 표기 차이가 그대로 구분 힌트가 된다.
1400px 컨테이너에서 7개 버튼 + 프로필 셀렉트 + 예시 셀렉트가 한 줄에 들어가는 것을 캡처로 확인했다.

**② 환경 확인** — 질문 입력창 아래에 세그먼트 버튼 3개(`profile` · `acl` · `credential`).
누르면 조회 SQL + 결과 표가 대화 스레드에 남는다(무엇을 어떻게 확인했는지가 화면에 남아야 시연에서 설명이 된다).

| 계층 | 추가한 것 |
|---|---|
| `app/select_ai.py` | `ENV_QUERIES`(조회 SQL 정본) · `_run_display_query()`(DBA_ 뷰 막히면 USER_ 뷰 폴백) · `get_env_info()` |
| `app/routers/nl2sql.py` | `POST /api/env-info` (`kind`: profile/acl/credential, 그 외 400) · `VALID_ENV_KINDS` |
| `web/src/lib/nl2sql.ts` | `ENV_CHECKS` · `getEnvInfo()` |
| `web/src/stores/nl2sql.ts` | `checkEnv()` · `envRows()` · 메시지 타입에 `envResult` |
| `Nl2sqlAsk.vue` · `Nl2sqlAnswer.vue` | 세그먼트 행 + 결과 렌더(크리덴셜·ACL 은 주의 문구 동반) |

**설계 판단 2개**
- ACL 조회는 `host='*'` 인 DB 내부 계정 ACE 를 뒤로 밀었다(`ORDER BY CASE WHEN host='*' THEN 2 ELSE 1 END, …`).
  안 그러면 정작 봐야 할 LLM 엔드포인트가 아래로 밀린다.
- 크리덴셜 표 아래에 **"ENABLED='TRUE' 는 키가 유효하다는 뜻이 아니다"** 를 명시했다.
  실제로 GROQ_CRED 가 TRUE 인데 호출은 ORA-20404 다(열린 과제 7). 이 화면이 그 오해를 만들면 안 된다.
  API 키 값은 어떤 뷰에도 나오지 않으므로 노출 위험은 없다.

**검증** — pytest 53개 · ruff · `npm run build`(vue-tsc) 통과. `/api/env-info` 3종 + 잘못된 kind(400) 스모크.
화면에서 버튼 3개를 실제로 눌러 결과가 스레드에 쌓이는 것 확인(브라우저 패널이 숨겨져 있으면 물리 클릭이
안 되므로 `javascript_tool` 로 눌렀다 — 노하우 3.4 의 그 함정). 캡처 `captures/nl2sql_envcheck_{light,dark}.png`.

## 4-16. NL2SQL 메인 화면 재설계 — 환경 서브탭 + 페이지 공통 프로필 (2026-09-07, Fable 5.1)

**계기** — 4-15 ② 를 사용자가 기각했다: "화면이 직관적이지 않고 일관성이 떨어진다. Select AI 기능 시연 *이전에* 세팅된 환경을
보여주는 부분이 필요하다. 버튼은 아래인데 결과는 위 창에 나온다. 요청을 무작정 시행하지 말고 편의성·일관성·직관성으로 대폭 수정하라."
먼저 이해를 말로 정리해 확인받은 뒤(이견 없음) 진행했다.

**무엇이 잘못됐었나 (4-15 ②)** — ① 시연 흐름(환경 → 시연)을 무시하고 요청받은 자리에 붙였다. ② 누른 곳(하단)과 결과(상단 스레드)가 달랐다.
③ 모드 선택기(`Segmented`)와 같은 생김새로 한 번 조회하는 버튼을 만들어 동작이 달랐다. ④ 정적인 환경 정보를 동적인 대화 스레드에 섞었다.

**새 구조** — 이 앱의 다른 탭과 같은 문법("단계 = 서브탭")으로.

```
NL2SQL(Select AI)                          [AI 프로필 ▾]   ← 페이지 헤더 공통, 세 서브탭이 같이 본다
 환경 (기본) │ 질문 │ 스키마 · Annotation
```

| 서브탭 | 내용 |
|---|---|
| **환경** `Nl2sqlEnv.vue` (신규) | 소개 카드(질문 탭에서 이동) › 상태 스트립(프로필·모델·크리덴셜 ✓/✗·ACL ✓/✗·참조 테이블·Annotation) › 3열 카드 ① 프로필 `KvGrid cols=1` + object_list 칩 · ② 크리덴셜 ← `credential_name` · ③ ACL ← `provider_endpoint` 호스트(권한 배지, 해당 호스트 ACE 표, 전체 11건 토글) — 카드마다 접힌 조회 SQL › **실제 호출 테스트**(chat 1회 → 응답·소요시간 또는 ORA 코드 + 원인 힌트) |
| **질문** `Nl2sqlAsk.vue` | 대화만. 소개 카드·프로필 셀렉트·환경 버튼 제거 → 입력창 행은 `[실행 모드 7종] [예시 질문]`. 프로필을 바꿔도 스레드에 속성 표가 끼지 않는다 |
| **스키마 · Annotation** | 그대로, 위치만 셋째 |

**설계 판단**
- **사슬로 보여준다**: 11건 ACL 을 덤프하지 않고 프로필의 endpoint 호스트에 해당하는 것만(`aclHostMatches` — 정확·`*`·`*.suffix`), 크리덴셜도 프로필이 가리키는 한 건만. "왜 동작하는가"가 한 줄로 읽힌다.
- **✓ 판정은 앱 계정(`system.health.schema`, 지금은 DEMO26AI) 기준**: 다른 principal 의 ACE 는 이 앱에 도움이 안 되므로 `system.health.schema` 와 대조한다. USER_ 뷰 폴백엔 PRINCIPAL 열이 없어 그때는 거르지 않는다.
- **`DBMS_CLOUD_AI.SET_PROFILE` 호출 제거**: 세션 단위라 풀 커넥션에선 무의미(ORA-20046 교훈)하고 `/api/ask` 가 매번 프로필명을 명시한다. 옛 화면이 이걸 부른 이유는 속성 표를 얻기 위해서였는데 그건 `/api/env-info` 가 대신한다. `/api/set-profile` 엔드포인트는 남아 있으나 SPA 는 안 부른다.
- **`?profile=` 딥링크는 스토어 `init(preferred)` 가 받는다**: 페이지·서브탭이 같은 인자로 부르므로 첫 호출이 이기고, 로드 뒤에 다른 값이 오면 그때 바꾼다. `?sub=env&run=1` 은 실제 호출 테스트를 바로 돌린다(캡처용).
- `KvGrid` 에 `cols` prop 추가(기본 2) — 1/3 폭 카드에서 2열이면 라벨이 잘린다.

**실측** — 헤드리스 캡처 `captures/nl2sql_env_{light,dark}.png` · `nl2sql_env_run_light.png`(GEMINI 호출 "네, 준비됐습니다." 4.05초) · `nl2sql_ask_light.png`.
브라우저 패널에서 조회 SQL 토글 · 전체 11건 토글 · 헤더 셀렉트로 GROQ 전환(스트립이 GROQ_CRED · api.groq.com 으로 바뀜) → 호출 시 ORA-20404 · GEMINI 복귀 · 질문 탭 showsql 왕복 확인.

## 4-17. 「SQL 직접 실행」이 `SELECT AI …` 를 받는다 (2026-09-07, Fable 5.1)

**계기** — 사용자가 직접 실행창에 `select ai 매출 상위 5개 제품을 알려주세요` 를 쳤더니 `ORA-00923: FROM keyword not found`.
"SQL 직접 실행이면 select AI 도 되어야 하는 것 아닌가?" — 맞다. `execute_raw_sql` 의 주석은 이미 "SELECT 또는 SELECT AI만 허용"이었는데
세션 프로필을 아무도 안 잡았다.

**원인** — `SELECT AI` 는 DB 가 번역하지만 **그 세션에 프로필이 있어야** 번역이 걸린다. 풀 커넥션에는 없으니 일반 SELECT 로 파싱된다.
ORA-20046(4-9)과 같은 뿌리, 다른 증상. 오전에 SQL Developer 가 낸 `Unknown Command` 는 이것과 별개 — 클라이언트가 보내기 전에 거른 것.

**수정** — `execute_raw_sql(pool, sql, profile_name)`: 문장이 `^SELECT\s+AI\b` 이면 **같은 커넥션에서 `SET_PROFILE` 후 실행**, 응답에
`select_ai: true, profile_name` 을 싣는다. 프로필 없이 오면 "페이지 우상단에서 프로필을 고르세요" 오류. 화면은 `SqlBlock` 에 `SELECT AI · 프로필` 배지.
덤으로 같은 오류가 상단 배너 + 표 오류행에 **두 번** 찍히던 것을 표 자리 한 번으로 정리했다(사용자 캡처에 그대로 보였다).

**검증** — 테스트 3개 추가(`TestSelectAiShorthand`: 프로필 동반 → RESPONSE 열에 CUSTOMERS SQL · 프로필 없음 → 명확한 오류 · 일반 SELECT 는 인자 무시), 56개 통과.
브라우저에서 `select ai showsql 고객이 모두 몇 명인가요` → 배지 + RESPONSE, `select foo from nowhere` → ORA-00942 한 번.
`개발노하우.md` 3.4 · 가이드 01 「직접 SQL 실행」 · CLAUDE.md API 목록 갱신.

## 4-18. 직접 실행한 `SELECT AI` 도 자연어 답변과 같은 블록으로 + 입력줄 두 개 통일 (2026-09-07, Fable 5.1)

**계기** — 사용자 캡처: `select ai showsql 월별 매출 추이` 를 직접 실행하니 생성 SQL 이 `RESPONSE` 한 칸에 **한 줄로 주욱** 나왔다.
"자연어 질문 결과처럼 들여쓰기된 SQL 로 나올 수 없나? 그리고 자연어 줄과 SQL 직접 실행 줄의 글자 크기가 다르다 — 일관되게, 대신 SQL 을 직접
넣는 줄이라는 특징은 살려서."

**① 결과 블록** — `SELECT AI [액션] 질문` 은 자연어 질문과 같은 것이므로 **같은 길로 보낸다.**
- 서버 `execute_raw_sql` 이 액션과 질문을 분리해 `select_ai_action` · `select_ai_prompt` 로 돌려준다(액션 생략 = runsql).
  액션 7종 목록은 `select_ai.py` 의 `SELECT_AI_ACTIONS` 하나로 모았고 라우터 `VALID_ACTIONS` 는 그것을 쓴다.
- 스토어 `runSql` 이 `select_ai` 응답이면 `msg.action = 액션`, `msg.prompt = 질문`, `msg.cached[액션] = 응답` 을 채우고
  **`processResult()` 를 그대로 태운다** → showsql 은 「생성된 SQL」 줄번호 블록, narrate/explainsql 은 마크다운 서술, runsql 은 표 + 차트.
  친 문장은 위 「직접 실행한 SQL」 블록(배지 `SELECT AI · 프로필`)에 남고, `RESPONSE` 한 칸짜리 표는 `aiDirect` 로 숨긴다.
- 그래서 **후속 버튼(runsql · narrate · 실행계획 · showprompt …)이 자연어 답변과 똑같이 달린다** — `runAction` 이 `msg.prompt`/`msg.profileName` 으로 `/api/ask` 를 부르므로 추가 코드 없이 동작.

**② 입력줄 통일** — 두 줄이 **같은 부품(`ChatComposer`)** 을 쓰게 했다. 높이 38px · 글자 14px · 버튼 크기가 같아진다(실측).
성격을 말하는 것만 다르다: 앞 아이콘(말풍선 vs `>_`), SQL 줄은 mono 글꼴, 버튼은 primary 「질문」 vs secondary 「실행」(▶).
`ChatComposer` 에 `icon` · `sendIcon` · `mono` · `sendVariant` 를 추가했고 기본값은 기존 동작 그대로(Vector 탭 영향 없음).
덤: `Button` secondary 가 `border` 로 테두리를 그려 옆의 primary 보다 **2px 컸다**(39.7 vs 37.7). inset `box-shadow` 로 바꿔 앱 전체에서
primary 옆에 놓인 secondary 가 같은 높이가 된다 — 이 화면만이 아니라 모든 탭에 적용되는 변경이다(모양은 동일).

**검증** — 테스트 +1(`select ai 질문` 기본 액션이 진짜 결과 집합을 돌려준다), 57개 통과. 브라우저에서 showsql → 줄번호 SQL 블록 + 후속 4개,
기본형 → 고객수 55,500 표 + 후속 7개(차트 포함), `RESPONSE` 표 없음. 두 입력줄 computed: 38px/14px, `-apple-system` vs `SF Mono`.

## 4-19. Vector 탭 보완 ①②③ — HNSW 실제 사용 · Hybrid Vector Index · DB 안 배치 임베딩 (2026-09-08, Fable 5.1)

**계기** — 사용자 요청 "Vector Search 가 26ai 최신 기능을 충분히 보여주는지 판단해 보완하라". 소스 검토에서 5개를 제안했고 ①②③ 진행(④ Select AI RAG · ⑤ VECTOR_DIMS 는 대화 후 결정).
셋 다 **만들기 전에 이 ADB 에서 실측**했고, 그 실측이 설계를 바꿨다.

### ① HNSW 인덱스를 5개월간 한 번도 안 탔다
- 검색 SQL 4종이 전부 `WHERE embedding IS NOT NULL … FETCH FIRST`. 실측: **술어가 붙으면 `FETCH APPROX FIRST` 여도 `TABLE ACCESS FULL`**, 술어를 빼면
  `VECTOR INDEX HNSW SCAN` — 그리고 이 ADB(23.26) 에선 정확 `FETCH FIRST` 도 인덱스를 탔다. 즉 범인은 정확/근사가 아니라 **술어 하나**.
- Vector Store 탭 실행계획 카드는 제목이 "APPROX 가 HNSW 를 타는지 본다" 인데 대상 SQL 은 정확 검색 — **제목과 반대되는 계획을 보여주고 있었다**.
- 수정: `vector_search()` 술어 제거 + `FETCH APPROX FIRST`(의도를 SQL 에 적는다). 실행계획 카드 = `CompareView` **전(술어 있음) vs 후(없음)** — `query_explain_plan` 이 둘 다 EXPLAIN 해 `before/after` + `access`·`uses_index` 를 준다. 수동 하이브리드는 가중합 ORDER BY 라 인덱스를 못 쓴다(원래 그렇다) — 화면 SQL 주석에 명시.

### ② Hybrid Vector Index (26ai) — "하이브리드 (26ai)" 라벨이 가리키던 것이 사실은 23ai 수동 가중합이었다
- 실측 순서: 임시 테이블에서 문법·SEARCH 확인(OK) → 실제 `doc_chunks` 에 생성 → **ORA-29880** (같은 컬럼에 CONTEXT 인덱스) → 텍스트 쪽 0건 → 원인은 토큰(공백 단위, `보험금`≠`보험금을`)이지 인덱스가 아님 → 앱의 `to_contains_query()` ACCUM 변환을 그대로 쓰면 됨 → 동기화는 `CTX_DDL.SYNC_INDEX`(0.3초).
- 결정: **CONTEXT 인덱스를 대체**한다(하이브리드 인덱스가 CONTAINS/SCORE 도 서빙 — 키워드 모드 코드 무변경). 이 DB 에서 실행: `DROP INDEX doc_chunks_text_idx` → `CREATE HYBRID VECTOR INDEX doc_chunks_hvi … PARAMETERS('MODEL MULTILINGUAL_E5_BASE LEXER HVI_WORLD_LEXER')` **56.8초, 180청크 → 인덱스 내부 452조각**.
- 추가: 검색 모드 `hvi`(라벨 "Hybrid Vector Index (26ai)", 옛 hybrid 는 "수동 하이브리드"로 개명) → `DBMS_HYBRID_VECTOR.SEARCH(JSON)` 융합 검색, 청크마다 score/vector_score/text_score(`ChunkCard` hybrid 모드 재사용).
  `GET /api/vector/hybrid-index` · `POST /api/vector/hybrid-index/create` · Vector Store 탭 카드(상태·생성·실행 DDL). 업로드 5단계가 `SYNC_INDEX` 를 부르고 시간을 단계로 드러낸다(실측 420ms/1청크).
  빈 테이블이면 기동 시 자동 생성, 청크가 있으면 버튼(청크 × ~0.3초). `sql/setup/60_hybrid_vector_index.sql` 신설, 50번은 "대체됨" 주석.

### ③ "DB 안에서 임베딩" 을 참으로
- 실측(180청크, 워밍 후): `UPDATE … VECTOR_EMBEDDING` **200ms/행** · `UTL_TO_EMBEDDINGS` 197 · 파이썬 청크별 루프 340. E5_BASE 는 어느 길이든 행당 200ms 가 바닥 → DB 안 UPDATE 가 가장 빠르고 가장 단순.
- 수정: 4단계 = 본문 일괄 INSERT → **20청크씩 `UPDATE doc_chunks SET embedding = VECTOR_EMBEDDING(model USING DBMS_LOB.SUBSTR(chunk_text,4000,1))`**(진행률 SSE 유지) → 성공 카운트는 `COUNT(embedding IS NOT NULL)` 실측. 외부 API 소스는 옛 루프.
- 추출은 앱(pdfplumber)에 남겼다 — **쪽 번호를 청크에 남기기 위해**(`UTL_TO_TEXT` 는 문서 전체 한 덩어리). 라벨·헤더 문구를 그에 맞게 정직하게: "추출만 앱에서, 청킹·임베딩·인덱싱은 DB 안에서".

**검증** — 테스트 4개 추가(`TestVectorIndexPaths`: 계획 before FULL/after HNSW · 의미 검색 SQL 이 APPROX·술어 없음 · hvi 융합 점수 3종 · 키워드가 CONTAINS). 실제 PDF 업로드 2회(인덱스 전/후) → 5단계 SYNC 확인 → hvi 로 새 문서 검색(text_score 54) → 테스트 문서 삭제, 데모 문서 2개 그대로.
`개발노하우.md` 3.2 에 함정 3개 추가(술어가 인덱스를 죽인다 · ORA-29880 · 배치 임베딩 실측). CLAUDE.md 검색 모드 5종·파이프라인·인덱스 구조·Critical Notes 갱신.

## 4-20. Vector 탭 재편 P1+P2 — 서브탭 = 시연 순서, 적재 단계마다 SQL·표본 (2026-09-09, Fable 5.1)

**계기** — 사용자: "헤더 문장은 올리면→청킹→임베딩→인덱싱→검색인데 첫 탭이 검색이다. 결과만이 아니라 어떤 Oracle 함수·메커니즘이 돌아
이게 되는지를 보여줘야 한다." 진단에서 하나 더 잡았다: **서버는 단계별 SQL 을 `done` 이벤트에 실어 보내는데 화면이 버리고 있었다.**
종합 플랜 P1~P7 + 장표(PPT/PDF) 연동 방식 확정(A: PDF→쪽 이미지 사전 변환 + 꼬리표 `VS-12` 앵커, B: PDF iframe 임시 경로,
`docs/slides/` gitignore) — 이견 없음. 4탭 구성·기본 모드 의미 검색 유지 확정.

**P1 골격** — `Vector.vue` 서브탭 **환경 → 적재 → 검색·RAG → 내부**, 기본 진입 환경. 옛 `?sub=docs/store/embedding` 은 `LEGACY` 맵으로 자동 이동.
`VectorDocs.vue → VectorLoad.vue`, `VectorStore.vue → VectorInternals.vue`(소개·HVI 카드를 떼고 `<VectorEmbedding/>` 을 관리 카드로 붙임),
`VectorEnv.vue` 신설(P1 판: 소개 카드 + 「지금 설정」 칩 + HVI 카드 — **P3 에서 상태 스트립 + 사슬로 재구성**).
검색 모드 순서를 학습 순서로: 키워드 → 의미 → 비교 → 수동 하이브리드 → HVI(기본 선택은 의미 유지). 헤더 문구를 ①→③ 순서로.

**P2 적재 메커니즘** — `upload_document` 가 단계 `done` 이벤트에 `sql` + `sample` 을 싣는다:
3단계 `UTL_TO_CHUNKS` 파라미터·DB/파이썬 청킹 쪽 수·앞 3청크 / 4단계 청크 하나의 `VECTOR_DIMS` + 벡터 앞 8개 / 5단계 하이브리드 인덱스 조각 전→후 + SYNC 시간.
화면(`VectorLoad`)은 파이프라인 아래 「단계별 실행 내역」 — 라벨을 누르면 실행된 SQL 과 표본이 펼쳐진다.

**함정 1개 추가** — uvicorn 자동 리로드가 `Waiting for background tasks to complete` 에서 멈춰 8247 이 죽는다(브라우저·캡처·테스트가 한꺼번에 타임아웃).
`launchctl kickstart -k` 로 복구. `개발노하우.md` 3.4.

**검증** — 테스트 +1(기능 지도의 vector 딥링크가 새 id 만 쓴다). 브라우저: 옛 `?sub=store` → 내부 자동 이동 · 환경/내부 카드 분배 ·
모드 순서 · 적재 화면에서 실제 PDF 업로드 후 단계 펼침(SQL·청크 표본·768차원 미리보기·인덱스 조각) · 테스트 문서 삭제.
남은 것: P3 환경 탭(상태 스트립·사슬·테스트 임베딩·`VECTOR_DIMS`) → P4 내부 표본 → P5 장표 기반 → P7. ④ Select AI RAG 는 P1–P4 뒤 논의.

## 4-21. Vector 「환경」 탭 P3 — 보는 사람 기준으로 다시 짓다 + `VECTOR_DIMS` 실측 (2026-09-09, Fable 5.1)

**계기** — P1 화면에 대한 사용자 피드백: 소개 카드 밑의 "정본은 CLAUDE.md …" 줄은 관객에게 불필요 · 「지금 설정」 카드의 목적이 안 보인다 ·
칩 문구들이 나열만 되어 **보는 사람이 무엇을 얻어가는지** 없다. → 이것을 P3 의 설계 원칙으로 삼아 한 번에 지었다(P1 카드를 손본 뒤 다시 뜯지 않음).

**원칙** — 값을 나열하지 않는다. **값마다 뜻**, **카드마다 "이게 있어서: …" 한 줄**(이게 있어서 무엇이 되는가), 가능한 곳엔 **그 자리에서 실제 호출**.
개발자용 문구(정본 위치·카탈로그 원문)는 「내부」로 보낸다.

**구조** (`VectorEnv.vue` 전면 교체)
1. 개요 `VersusBox` — 관객 문장으로("뜻이 비슷하면 찾는다 · 벡터가 테이블 컬럼에 있어 한 SQL"). 정본 안내 줄 삭제.
2. **「검색 준비 완료」 요약** — 3열: 검색 대상(문서·청크·전부 벡터화됨 → "의미 검색이 볼 수 있는 조각의 수") · 텍스트→벡터(모델 · **숫자 768개 (저장된 벡터에서 실측)**) · 빨리 찾는 구조(HNSW ✓ · HVI ✓ → "수백만 개에서도 ms").
3. **사슬 3카드** — ① 벡터를 담는 테이블(컬럼 4개 + 뜻, "이게 있어서: 조인·트랜잭션이 그대로") · ② 텍스트를 벡터로 바꾸는 모델(DB 안, "이게 있어서: 원문이 밖으로 안 나간다") + **「이 문장을 벡터로」** 입력·실행(`onnx-models/test` 재사용 → 숫자 768개·ms·앞부분·SQL) · ③ 인덱스 2종(HNSW = 의미 검색이 타는 길 · Hybrid Vector Index **26ai** = 키워드·HVI 모드가 타는 길, 각각 「만든 문장」 DDL 펼침, 생성/재생성 버튼, "이게 있어서: 문서가 늘어도 검색 시간이 안 는다").
옛 「지금 설정」·「Hybrid Vector Index」 카드는 각각 요약 행과 ③ 으로 흡수.

**⑤ 해소** — `get_index_info` 의 `vector_dimensions: 768` 이 **하드코딩**이었다. 저장된 벡터에서 `VECTOR_DIMS` 로 재고 `dimensions_measured` 를 같이 준다(없으면 설정값 폴백). `hnsw_ddl` 도 응답에(화면의 「만든 문장」). 그 자리의 `except: pass` 를 `logger.warning` 으로.
테스트 +1(`dimensions_measured is True`, `hnsw_ddl` 포함).

**함정** — `lib/vector.ts` 인터페이스를 문자열 슬라이스로 바꾸다 안쪽 `}` 에서 잘라 빌드가 깨졌다(`index?: {…} | null` 의 중괄호). 다음 `export ` 선언 직전까지를 범위로 잡아 복구. 여러 줄 타입은 정규식으로 자르지 말고 파일을 읽고 고칠 것.

## 4-22. 「내부」 탭 P4 — Hybrid Vector Index 안 들여다보기 (2026-09-09, Fable 5.1)

**내용** — 인덱스 하나를 만들면 DB 가 테이블 12개를 만든다는 것을 표본으로 보여준다(P3 와 같은 원칙: 값마다 뜻, "이게 있어서" 한 줄).
`GET /api/vector/hybrid-index/internals` → 내부 테이블 목록 + 행 수 + 역할(확실한 것만: `$I` 토큰 · `$VR` 조각+임베딩 · `$K` docid↔rowid · `$N` 삭제 대기 ·
IVF 중심점/배정; 나머지는 "보조") · 상위 토큰 15(`$I`, TOKEN_COUNT 순) · 조각 표본 5(`$VR`, 본문 100자 + `VECTOR_DIMS`).
카드 안내: 단어가 `카드사는`·`회원이` 처럼 **조사가 붙은 채** 저장되므로 키워드 검색이 `카드%` 로 묻는다 — 「검색」의 실행 SQL 과 이어진다.
"이게 있어서: CONTAINS 는 $I 에서, 벡터 검색은 $VR 에서 — 한 인덱스가 둘을 가져 융합이 DB 안에서 끝난다."

**실측(이 ADB)** — 토큰 3,803개(고유 3,803) · 조각 451 · IVF 중심점 34. 컬럼명은 추측하지 않고 `user_tab_columns` 로 확인:
`$I(TOKEN_TEXT, TOKEN_TYPE, TOKEN_COUNT …)` · `$VR(DOC_DOCID, DOC_ROWID, DOC_CHUNK_ID, DOC_CHUNK_TEXT, DOC_EMBEDDING …)`.

**함정** — SFC 에 `<style>` 을 붙이려고 첫 `</template>` 뒤에 넣었더니 **카드 슬롯의 `</template>`** 뒤(템플릿 안)에 들어갔다. 빌드는 통과한다(HTML 요소로 취급) —
파일 끝에 붙여야 한다. `rstrip().endswith('</template>')` 로 확인하고 붙일 것.

**남은 것** — P5 장표 기반(변환 스크립트 · `/slides` 마운트 · 뷰어 · `?slide=` · 레지스트리 `slides` 필드) → P7 마무리(RAG 출처 배지 등). ④ Select AI RAG 논의.

## 4-23. 장표(PPT/PDF) 연동 기반 P5 (2026-09-29, Fable 5.1)

**목적** — 첫 PDF 가 떨어지는 날 바로 시연이 되게, 문서보다 앱을 먼저 만들었다. 문서는 지금 쓰는 도구로 그대로 만들고 앱이 맞춘다(4-20 확정: A 이미지 사전 변환 정본 + B PDF iframe 임시).

**만든 것**
- `docs/slides/README.md` — 준비 규칙(PDF 내보내기 · 파일명 = 덱 ID · 장표마다 꼬리표 `VS-12` · 변환 명령). `docs/slides/**` 는 **gitignore**, README 와 표본 덱 `src/sample.pdf` 만 추적.
- `scripts/slides_sample_deck.py` — 표본 덱 2쪽(`SM-01/02`, 헤드리스 Chrome print-to-pdf, 텍스트 살아 있음). `scripts/slides_import.py` — pypdfium2 → WebP 1600px + `manifest.json`(제목·쪽·꼬리표→쪽·쪽별 텍스트). 변환 0.1초/쪽.
  덱 코드 판정 함정: 본문이 `VS-12` 를 예로 든 문장 때문에 첫 판은 `VS` 를 덱 코드로 잡았다 → "쪽의 마지막 꼬리표"가 가장 많은 접두어로 고치고 `--code` 로 못 박을 수 있게.
- `app/slides.py` + `GET /api/guide/slides` + `main.py` `/slides` 정적 마운트(`check_dir=False`). `feature_registry.py` 튜플 7번째 자리 `slides`(모든 항목에 `slides: []` 가 생긴다).
- 화면: `SlideViewer`(AppShell 에 하나, `?slide=` 양방향 동기화, ←→/ESC) · `SlideAnchor`(PageHeader 자동 — 이 화면(경로+`?sub=`)의 앵커, 없으면 미렌더) · ⌘K 「장표」 그룹 · 매뉴얼 › **장표** 서브탭(덱 카드·앵커 표·「덱에 없는 꼬리표」).

**검증** — 레지스트리에 임시 앵커(`SM-01/02`, 없는 `VS-99`)를 넣고 브라우저로 끝까지: 헤더 「장표 2」 → 뷰어(1600px 이미지) → → 키로 2쪽 + URL `?slide=SM-02` → ESC 로 쿼리 제거 → 딥링크 `/vector?sub=search&mode=hvi&slide=SM-02` → ⌘K "장표" 2항목 → Enter 로 화면 이동+열림 → 매뉴얼 장표 탭에 덱 1·앵커 3·미해결 `VS-99`. **임시 앵커는 커밋 전 원복**(실제 앵커는 P6 에서 실제 덱과 함께). 테스트 +8(단위 3 · 통합 5). 캡처 `slides_viewer_light` · `manual_slides_light`.
경로 탈출 테스트에서 httpx 가 `..` 을 먼저 접어 `/.env` 로 보내는 것을 배웠다(`개발노하우.md` 3.4) — 인코딩해서 보내야 StaticFiles 검사가 걸린다.

**같은 날 관찰** — `TestSelectAiShorthand` 2건이 httpx ReadTimeout 으로 실패. 서버 밖에서 DB 에 직접 `SELECT AI chat` 을 보내도 90초 call timeout(`DPY-4024`) — DB→Gemini 경로가 이날 응답하지 않았다. P5 는 select_ai 를 건드리지 않았고 다른 62건은 통과. 열린 과제 9.

**남은 것** — **P6** 실제 덱이 오면 레지스트리 `slides` 에 꼬리표만 적고(코드 변경 없음) 시연 대본에 `&slide=` 링크 → **P7** RAG 출처 배지 · 가이드/설계서 최종 · 캡처. ④ Select AI RAG 논의(OCI Object Storage 전제).

## 4-24. 고객사 PoC 확장 — Phase 0 승인 · Phase 1-A 멀티턴 + 이력 기반 (2026-09-29, Fable 5.1)

**요청서** `docs/_private/POC_UPGRADE_PROMPT.md`(고객명 포함 → 비공개, 3730351 로 한 번 GitHub 에 올라갔다가 8cb980f 로 추적 해제 — 이력에는 남아 있음).
**Phase 0** `docs/POC_PHASE0_갭보고.md` §6 에 결정 6건. **실측 시그니처** `docs/verified-signatures.md`(스펙 주석이 읽히는 DB — `ALL_SOURCE` 로 파라미터 의미까지 확인).

**1-A 만든 것**
- `sql/setup/70_poc_ai_tables.sql`(+71 롤백): `AI_QUERY_LOG` · `AI_FEEDBACK_LOG` · `AI_PROMPT_PRESET`. 이 DB 에 적용 완료.
- `app/select_ai.py` **`run_select_ai()`** — 모든 GENERATE 의 단일 통로(프로필 해석 → `params => conversation_id` → 실행 → 로그). `create/drop_conversation`, `profile_model`(캐시), `_insert_query_log`(실패해도 본 호출은 안 깨고 warning). `execute_raw_sql` 의 `SELECT AI` 도 `source=RAWSQL` 로 로그. 옛 `submit_feedback()`(DB 에 없는 시그니처) 삭제.
- `POST /api/conversations` · `DELETE /api/conversations/{id}`. `/api/ask` 가 `conversation_id` 를 받고 `log_id · conversation_id · model · profile_name` 을 돌려준다(실패 500 에도).
- 화면: `Toggle.vue`(신규) · `ChatComposer` `multiline`(textarea, Enter 전송/Shift+Enter 줄바꿈) · `Nl2sqlAsk` 토글 줄(Multi Turn · 이어서 질문하기 · 정상답변시 대화초기화 · 새 대화 · conversation 칩) · `Nl2sqlAnswer` 메타 줄 + 「생성 SQL 보기」「프롬프트 보기」 접기 + 초기화 안내 · 그리팅 메시지. 상태는 `localStorage['db26ai.nl2sql.conv']`.

**실측** — 다른 풀 커넥션에서도 conversation_id 만으로 앞 턴을 이어받는다("그중 1위 제품만 월별로" → 앞 턴의 2000년·제품 조건). chat 액션의 "처음 질문이 뭐였지" 회상은 틀렸다(과장 금지). 브라우저에서 2턴 → runsql 후속(48행) → 접기 → 정상답변시 초기화 → 칩 「대화 없음」까지 확인. 테스트 +8(단위 4 · 통합 4) — 통합 4 중 LLM 을 부르는 2건은 이날 오후 **Gemini 429** 로 ReadTimeout(과제 9). 같은 호출이 curl 로 오후 초에는 6.9초에 성공(log #1)했으니 코드가 아니라 할당량이다. **새 이력 테이블이 첫 진단 도구가 됐다** — 화면에서 안 보이던 `ORA-20429` 가 `AI_QUERY_LOG.error_msg` 에 그대로 남았다.

**남은 Phase 1** — 1-B 피드백(`FEEDBACK` sql_id vs sql_text 실측 · 임베딩 모델 확인 · 환경 배지) → ~~1-C~~ → 1-D 프리셋. 그 다음 Phase 2~4. 보류: Vector P6·P7·④ RAG.

## 4-25. PoC 1-C 「이력」 서브탭 (2026-09-29, Fable 5.1) — 1-B 보다 먼저 한 이유: LLM 할당량(429) 없이 만들 수 있어서

`app/ai_log.py`(읽기 전용) + `GET /api/nl2sql/history`(바인드 필터 7종·OFFSET/FETCH 페이징·최근 피드백 1건 조인·「조회 SQL」 반환) · `/summary`(총·성공률·평균/최대·피드백 비율·프로필별·액션별) · `/{id}`(상세 + 피드백 목록).
화면 `Nl2sqlHistory.vue` + `stores/aiLog.ts` + `lib/aiLog.ts`: Stat 4 → 프로필(모델)별 소요(3-C 절반) → 필터 폼(「조회」 버튼, 자동 재조회 없음) → 표(행 클릭 모달: 질문·KvGrid·생성 SQL·오류 전문·답변 앞부분·피드백 목록 — 편집은 1-B 자리) → Pagination. `?sub=history&run=1`.
테스트 +5(LLM 무관). 1-A 에서 남은 실패 이력이 그대로 첫 데이터가 됐다.

## 4-35. 회사 ADB(kshatp01 / DEMO26AI) 이관 + OCI VM 운영 전환 + ADMIN 하드코딩 제거 (2026-10-11, Fable 5.1)

**바뀐 환경** (이관·VM 구축 자체는 `~/Dev/oci-ksh-infra` 에서 했다 — `docs/03_작업계획서_데이터이관.md`, `02_작업계획서_데모AP서버.md`)
- DB: Free Trial `db26aidemo`(ADMIN) → 회사 ADB **kshatp01**(26ai 23.26.4.1.0, 서울), 앱 전용 스키마 **DEMO26AI**, Data Pump. `.env` 는 `kshatp01_low` · `DEMO26AI` · `Wallet_kshatp01`.
  실측(앱 풀로 접속): SH 8 표(SALES 918,843 · CUSTOMERS 55,500), POC 4(POC_SALES 60,000), DOCUMENTS 2 / DOC_CHUNKS 180, ONNX E5_BASE·SMALL, 프로필 GEMINI_SH·RETAIL_DEMO·GROQ_SH(object_list owner 전부 DEMO26AI), CUSTOMERS_DV·PRODUCTS_DV, DOC_CHUNKS_HNSW_IDX·DOC_CHUNKS_HVI, SALES_GRAPH. ADMIN 스키마의 SH 표는 DEMO26AI 에서 **보이지 않는다**(`all_tables` 0).
  **GEMINI_SH_NATIVE 는 재생성 안 됨** — Agent 탭 「샘플 팀 만들기」가 없으면 만든다(`ensure_native_profile`).
- 운영: Mac launchd → **OCI VM ksh-vm-demo-01**(systemd `db26ai`, Caddy HTTPS+basic_auth, https://193-122-126-219.sslip.io). 배포 = push → `/opt/db26ai/deploy.sh`. `.env` 는 `/opt/db26ai/app/.env`, Wallet `/opt/db26ai/wallet`. `deploy/`·`run.sh` 는 Mac 전용으로 남김.
- 암호 2종은 다른 것: 지갑 암호(다운로드 때 정한 값, 이번엔 ADMIN 암호로 받음) vs DEMO26AI 암호(Terraform 난수 → Vault `ksh-sec-adb-atp-01-demo26ai`, `oci-ksh-infra/sql/_secrets.sql` `app_pw`). 처음에 ADMIN 암호를 넣어 ORA-01017 — 지갑 복호화는 통과했으므로 오류 위치로 구분했다. 암호는 `awk` 파이프로 옮겨 채팅에 안 남겼다.

**ADMIN 하드코딩 제거** (전부 회사 ADB 에서 ORA-00942 로 깨지던 것)
- `app/duality.py`(DDL 2 + 비교 질의 2) · `app/graph.py`(DDL 3 + 비교 질의 10) — `admin.` 접두어 제거. 세 비교 질의 SQL=PGQ 결과 동일 확인, Duality View 2·SALES_GRAPH 를 새 DDL 로 재생성 확인.
- `web/src/lib/annotations.ts` `annotationSetFor` 가 `owner` 를 안 돌려준다 → `stores/nl2sql.ts` 가 `_owner` 를 안 보내고 서버 `apply/remove_annotations` 의 `CURRENT_SCHEMA` 폴백이 쓰인다(원래 있던 폴백).
- `app/profiles.py` `build_attributes(form, default_owner)` + `current_schema(pool)` — 라우터 `/api/profiles/create` 가 접속 스키마를 넘긴다. 'ADMIN' 상수 없음.
- `sql/seed/retail_demo/03_annotations.sql`(`ADMIN.POC_*` 62곳 → 접두어 없음) · `04_profile.sql` · `sql/setup/51`(object_list owner 16곳 + ACL principal 2곳) → `' || USER || '` / `USER`.
- 테스트: `test_units` 가 명시 owner 대문자화 + 비운 owner 는 `default_owner` 를 검사, `test_api_smoke` ETag 검증 질의·위자드 object_list 에서 `admin.` 제거. ruff 통과, 단위 28 + 통합 비-LLM 17 통과(로컬 launchd 를 새 `.env` 로 재기동해 schema=DEMO26AI 확인).
- 남은 'ADMIN' 문자열은 주석·51번 §6 기대 출력 설명뿐. 점검: `grep -rn "admin\.\|'ADMIN'" app web/src sql tests`.

**열린 것**: ~~VM 시크릿을 저장소 밖/Vault 로(과제 11)~~(하지 않는다 — 2026-12-26 사용자 결정) · 보류 3건(Vector P6·P7·Select AI RAG).

## 4-36. Groq 프로바이더 제거 (2026-10-11, Fable 5.1) — 사용자 승인

GROQ_SH_PROFILE 은 2026-09-05 부터 ORA-20404 로 한 번도 동작하지 않았고 Groq 는 임베딩 API 가 없어 FEEDBACK 도 못 쓴다. 사용자 결정으로 제거.
- 소스: `app/llm_client.py` groq 항목(표 구조는 유지 — google·openai·anthropic·xai), `app/config.py` GROQ_*, `app/profiles.py` 힌트·엔드포인트 프리셋, `app/feature_registry.py` 문구, `stores/nl2sql.ts` PREFER, `.env.example`, `sql/setup/51·53`(ACL·크리덴셜·프로필 블록 삭제, teardown principal → USER), 테스트 TestCompareProfiles 는 GEMINI_SH + RETAIL_DEMO 비교로, CLAUDE.md·가이드 01·04.
- DB(kshatp01/DEMO26AI): `DROP_PROFILE GROQ_SH_PROFILE` · `DROP_CREDENTIAL GROQ_CRED` 는 DEMO26AI 로. `api.groq.com` ACE 는 **ADMIN 이 부여한 것이라 DEMO26AI 로는 ORA-01927** → ADMIN 세션으로 `REMOVE_HOST_ACE(privilege 'http', principal DEMO26AI)`. 회사 ADB 의 ACE 는 `connect/resolve` 가 아니라 **`HTTP` 하나**로 부여돼 있다(03g) — Gemini 호출은 그걸로 되고 있다.
- `.env`(Mac·VM) 의 GROQ_API_KEY·GROQ_MODEL 삭제. `/api/llm/providers` 는 google 만. health profile_count 2.
- 눈에 띈 것: `user_credentials` 에 이관용 `MIGRATION_CRED`·`MIG_CRED` 가 남아 있다 — 이관 완료 후 지우는 게 infra 문서(03) 의 교훈. 사용자 판단.

## 4-37. 이관 잔재 정리 — Few-shot·피드백·Agent 복구 + API 키 누출 차단 (2026-11-28, Opus 5.5)

**증상**: 10/11 이관 뒤 Select AI 호출은 10/28 테스트 한 번뿐인데, FEWSHOT 은 `ORA-00955`, RUN_TEAM 은 `ORA-40834` 로 매번 실패했다(성공 0). 10/28~11/28 은 호출 자체가 없었다.
**원인** — Data Pump 가 패키지의 부속 객체만 옮겼다(개발노하우 3.4). 잔재는 전부 `created` 가 10/11 17:35~17:40(이관 시각)이다.
- 피드백: `GEMINI_SH_PROFILE_FEEDBACK_VECINDEX$VECTAB`(0행) + 벡터 인덱스 + IVF 표는 있는데 `user_cloud_vector_indexes` 가 비어 FEEDBACK 이 표를 다시 만들려다 이름 충돌.
- Agent: 스케줄러 프로그램 `DEMO_NL2SQL_TEAM_SEQUENTIAL_PROGRAM`·잡 `DEMO_NL2SQL_TEAM_TASK_0` 때문에 `CREATE_TEAM` 이 ORA-27477 → 속성 없는 팀 행만 남아 RUN_TEAM 이 JSON 파싱 오류. 「샘플 팀 만들기」는 성공처럼 보였다.

**DB 정리**(코드 변경 없음, 같은 DB 라 운영에도 이미 적용): 잡·프로그램 DROP → `DROP_TEAM(force)` → 앱과 같은 PL/SQL(`demo_team_plsql`)로 다시 만들어 팀 속성 `agents`·`process` 저장 확인. 피드백 벡터 인덱스 DROP, 빈 VECTAB 은 지우지 않고 `ORPHAN_20261011_GEMINI_SH_FB_VECTAB` 로 이름만 바꿨다(삭제는 사용자 확인 대기, 과제 15).
재시험: 두 기능 모두 이관 오류는 사라지고 LLM 호출까지 간다 — 거기서 아래 402 로 멈춘다. **피드백이 벡터 인덱스를 새로 만드는 끝 단계는 LLM 이 살아나야 확인된다.**

**새로 드러난 것**
1. **Gemini HTTP 402 — 선불 크레딧 소진**: LLM 기능 전부 정지. 통합 포함 전체 테스트 110 중 101 통과, 실패 9 는 전부 402(LLM 을 부르는 것). 수습은 AI Studio 결제(사용자, 과제 13).
2. **API 키 누출(보안)**: provider=google 오류문의 `?key=<키>` 가 AI_QUERY_LOG(id 102)·Agent 태스크 히스토리·`/api/agent/run` 응답에 평문. 조치 — 로그 행 가림(UPDATE), 히스토리는 `DROP_TEAM(force)` 로 삭제, **`app/redact.py`**(JSON·SSE·text 응답 미들웨어 + `_insert_query_log` + fewshot 경고 로그) + 단위 테스트 3. 실제 402 상태에서 run·history 상세·ask(GEMINI_SH_NATIVE)·이력 응답과 DB 행 모두 `key=***` 확인, Agent 화면 정상 표시. **키가 대화 기록에도 찍혔으므로 교체 권장** — `.env` 의 `GOOGLE_API_KEY` 와 `GEMINI_CRED` 가 같은 키다.

**운영 반영 안 됨**: 코드(`app/redact.py`)는 push 만 됐다 — VM SSH 키가 없어 배포 불가(과제 12).

## 4-38. LLM 을 Gemini → OCI Generative AI 로 전부 대체 (2026-11-28, Opus 5.5) — 사용자 요청

**길**: 같은 DB 의 다른 스키마 SAILAB 이 이미 `provider: oci` + `OCI$RESOURCE_PRINCIPAL` + `ap-osaka-1` 프로필을 쓰고 있었다(OCI 쪽 동적 그룹 · 정책은 이미 있던 것, 구획 ksh_ai_comp). 앱 스키마에 필요한 건 ADMIN 의 한 줄뿐 — `DBMS_CLOUD_ADMIN.ENABLE_RESOURCE_PRINCIPAL(username => 'DEMO26AI')`(사용자 승인, Chrome 의 Database actions 에서 실행). 키·ACL 없음.
**모델 선택(실측, 오사카 온디맨드)**: 한국어 NL2SQL 5문항 생성 SQL 실행 성공/평균 — Llama 3.3 70B 5/5 2.7초 · gpt-oss-120b 5/5 4.2초 · Cohere Command A 4/5 4.7초 · (Gemini 2.5 Flash on OCI 5/5 2.0초 — Google 처리라 제외). 앱 chat: gpt-oss-120b(max_tokens 16000 OK, 34k자 프롬프트 JSON 3.2초) · Llama 4000 OK · Command A 8000 은 HTTP 400.
**DB**: 프로필 `OCI_SH_PROFILE`(Llama, NL2SQL 기본) · `OCI_SH_GPTOSS` · `OCI_SH_COHERE`(프로필 비교용) · `RETAIL_DEMO_PROFILE`(OCI 로 재생성) · `OCI_CHAT_PROFILE`(앱 chat). 기존 Gemini 프로필의 object_list·comments·annotations·constraints·conversation 을 그대로 옮겼다. 피드백 임베딩 cohere.embed-v4.0 — FEEDBACK 이 `OCI_SH_PROFILE_FEEDBACK_VECINDEX` 를 새로 만듦(4.2초). Agent 는 OCI 프로필 그대로 RUN_TEAM 11초 — Gemini 시절의 네이티브 복제(GEMINI_SH_NATIVE)가 필요 없어졌다.
**코드**
- `app/llm_client.py`: 기본 `oci` = `DBMS_CLOUD_AI.GENERATE(action=>'chat')` 를 **풀 밖 단독 커넥션**(`database.connect_standalone`)으로 — AWR 처럼 긴 호출이 풀(max 5)을 붙잡지 않게. 프롬프트는 `createlob` CLOB. google 항목 삭제, `effective_provider()` 가 옛 `LLM_PROVIDER=google` 을 oci 로 읽는다(VM .env 를 안 고쳐도 됨). `/api/llm/providers` 의 model 은 chat 프로필에서. JSON 추출은 `strict=False`(gpt-oss 가 값 안에 날 줄바꿈 → AWR 분석이 통째로 실패하던 것).
- `select_ai.list_profiles`: DBA_ 뷰를 owner 없이 읽어 **SAILAB_* 프로필까지 셀렉트에 뜨던 버그** → USER_ 뷰, chat 전용 프로필 제외. 기본 프로필 해석도 `DEFAULT_PROFILE_PREFER`(OCI_SH 우선) — 알파벳 첫 프로필(OCI_SH_COHERE)이 잡히지 않게.
- 「환경」 탭: 리소스 주체(ADMIN 소유)를 크리덴셜로 인식, OCI 는 「ACL 필요 없음」 — 둘 다 ✗ 로 잘못 보이던 것.
- `agent.py`: `ensure_native_profile` 삭제. 프로필 도우미: OCI 가 기본, 되는 OCI 프로필의 region·구획·크리덴셜로 미리 채움, 리전·모델 목록 갱신.
- SQL: 51(§2 리소스 주체 · §3 크리덴셜 없음 · §4 OCI_SH_PROFILE · §6 검증) · 52 · 53 · 시드 04(구획을 OCI_SH_PROFILE 에서 읽음 — 로더가 파일을 그대로 실행) 를 OCI 로.
**검증**: 로컬 서버(워크트리)로 전체 116 통과 — 멈춰 있던 LLM 테스트 9개(NL2SQL·피드백·Few-shot·정확도 시나리오·프로필 비교·Agent·RAG) 포함. AWR 은 DB 에서 뽑은 실제 보고서(54만 자)로 25초, 분야 점수 7·조치 6. 화면: 환경 탭 ✓, 실제 호출 테스트 0.5초.
**운영**: DB 쪽(프로필)은 이미 운영에도 적용 — 운영 화면에서 `OCI_SH_PROFILE` 을 고르면 NL2SQL 이 된다. 하지만 **운영 VM 은 옛 코드**라 기본 프로필이 GEMINI_SH 이고 RAG·AWR 은 Gemini(402)로 실패한다 → 과제 12(SSH) 뒤 배포. → **같은 날 4-39 에서 배포 완료.**

## 4-39. VM SSH 키 복구(직렬 콘솔) + 운영 배포 (2026-11-28, Opus 5.5) — 사용자와 함께

**복구**: Bastion 은 테넌시 한도, Run Command 는 root 아님 → 직렬 콘솔에서 GRUB 을 잡아 `init=/bin/bash` 로 한 번 부팅해 `/home/opc/.ssh/authorized_keys` 에 새 키(`~/.ssh/ksh_oci_rsa`, 11/02 생성) 추가.
- 막힌 것: 이 OL9 이미지는 GRUB 메뉴를 **숨기고**(직렬 로그에 아무것도 안 찍힘) Esc 로 꺼내도 5초 카운트다운. 브라우저 Cloud Shell 로는 Esc 타이밍이 안 맞았고, Claude in Chrome 의 F5 는 **페이지 새로고침**이 됐다.
- 된 것: Mac 에서 콘솔 연결 SSH(임시 키, `+ssh-rsa` 옵션)를 `scripts/serial_console_driver.py` 로 띄워 Esc 를 0.4초 간격으로 → 펌웨어 부팅 장치 메뉴/GRUB 메뉴가 잡혔다 → 메뉴를 보는 즉시 `e` 자동 → 편집기에서 Ctrl-N·Ctrl-E 로 `init=/bin/bash` 추가 → Ctrl-X → `load_policy -i` · `mount -o remount,rw /` · 키 추가(소유·600·ssh_home_t 유지 확인) · `reboot -f`. 강제 재부팅 6번째에 성공. 절차는 운영 가이드 1-1.
- 콘솔 연결 2개(Cloud Shell 용·로컬)는 지웠다. Mac 의 `~/.ssh/ksh_bastion_tmp` 는 콘솔 연결용 임시 키(이제 안 쓴다).

**배포**: `/opt/db26ai/deploy.sh` — af0929a → 9a39138. VM `.env` 는 그대로(LLM_PROVIDER=google 이 oci 로 읽힌다). 운영 안에서 실측: providers oci/gpt-oss-120b · 프로필 목록에 SAILAB 없음 · NL2SQL 기본 OCI_SH_PROFILE(채널 5) · RAG 3.8초 · 실제 AWR 28.6초(분야 7·조치 7).
**남은 것**: infra `terraform.tfvars` 의 `ssh_public_key` 를 새 키로(먼저 `ignore_changes` 에 `metadata["ssh_authorized_keys"]`) · Gemini 잔재·VM/Mac `.env` 의 `GOOGLE_*` 삭제(과제 16, 사용자 확인) · 키를 Mac 밖에도 백업.

## 4-40. Gemini 잔재 삭제 (2026-11-28, Opus 5.5) — 사용자 요청

**DB(DEMO26AI)**: `DBMS_CLOUD_AI.DROP_PROFILE(force)` 로 `GEMINI_SH_PROFILE`·`GEMINI_SH_NATIVE` — 각 프로필의 SQL 번역 프로필 `AI$GEMINI_*` 도 같이 사라졌다 · `DBMS_CLOUD.DROP_CREDENTIAL('GEMINI_CRED')`(누출된 키가 든 것) · 이관 잔재 빈 표 `ORPHAN_20261011_GEMINI_SH_FB_VECTAB`(0행, 과제 15)는 PURGE 없이 `DROP TABLE` — 휴지통에 있어 `FLASHBACK TABLE … TO BEFORE DROP` 으로 되살릴 수 있다. 지운 뒤 이름에 GEMINI 가 든 객체 0, 크리덴셜은 ADMIN 소유 `OCI$RESOURCE_PRINCIPAL` 뿐.
손대지 않은 것: 이력 `AI_QUERY_LOG` 의 Gemini 행 90건(기록이다) · 프리셋·Agent(Gemini 를 안 쓴다) · `AI_FEEDBACK_LOG`(Gemini 행 없음).
**ADMIN**: OCI 콘솔 → Database actions → SQL(콘솔에 로그인돼 있으면 ADMIN 워크시트가 암호 없이 열린다 — 4-36 Groq 때와 같은 길)에서 `DBMS_NETWORK_ACL_ADMIN.REMOVE_HOST_ACE(host => 'generativelanguage.googleapis.com', ace => xs$ace_type(privilege_list => xs$name_list('http'), principal_name => 'DEMO26AI', principal_type => xs_acl.ptype_db), remove_empty_acl => TRUE)` → DEMO26AI 의 ACE 0건.
**.env**: Mac·VM 둘 다 `GOOGLE_API_KEY`·`GOOGLE_MODEL`(+ `# Google Gemini` 주석) 삭제, `LLM_PROVIDER=google` → `oci`. **VM 은 `EMBEDDING_API_URL`·`EMBEDDING_API_KEY` 에도 Google 값이 있었다**(`EMBEDDING_SOURCE=database` 라 쓰이지는 않았다) — 비웠다. 세 자리(Mac GOOGLE · VM GOOGLE · VM EMBEDDING)는 모두 **같은 키 하나**였다(값은 찍지 않고 sha256 으로만 비교). VM 은 `systemctl restart db26ai`.
**운영 확인**: health ok · `profile_count` 4 · providers oci/gpt-oss-120b · 임베딩 database(외부 API 미설정) · 크리덴셜 표 = OCI$RESOURCE_PRINCIPAL 하나 · showsql(OCI_SH_PROFILE) 2.5초. 화면(SSH 터널로 운영 앱을 로컬에서 열어 봄 — Caddy basic_auth 를 거치지 않는다)의 프로필 셀렉트 = OCI_SH_COHERE · OCI_SH_GPTOSS · **OCI_SH_PROFILE(기본)** · RETAIL_DEMO_PROFILE.
**Mac 기본 체크아웃** `~/Dev/db26ai-demo` 는 af0929a 에 머물러 있었다(이날 커밋은 전부 워크트리에서 `HEAD:main` 으로 push). 그 코드는 `LLM_PROVIDER=oci` 를 모른다(제공자 표에 google 만) → fast-forward 했다.
**남은 것 없음**: 누출된 Google 키는 사용자가 폐기했다(2026-12-26). 앱·DB·`.env` 어디에도 그 키가 없다.

## 4-41. ④ Property Graph 전면 개편 — OCI 환경을 그래프로 (2026-11-28, Fable 5.2) — 사용자 요청

**왜**: 옛 화면은 SH 의 고객→제품 "구매" 한 종류 간선(정점 2종)이라 JOIN 으로도 똑같이 풀렸다 — 그래프가 필요한 데이터가 아니었다. 사용자가 "구색 맞추기" 로 보고 전면 교체를 정했다.
대체 데이터는 oci-ksh-infra 의 요청서(`docs/handoff/db26ai-demo_OCI환경화면_요청.md`, 계약 `sql/07a_ocienv_schema.sql`) — 리소스·관계 10종·점검·변경 이력. 요청서는 "8번째 탭" 을 제안했지만 **④ 탭에 통합**했다(사용자 결정).

**설계 결정**
- **데이터 두 벌, 화면 하나**: 샘플 환경(앱 스키마의 같은 이름 표 — 가상 회사, 공개 저장소라 실제 이름을 쓰지 않는다) + 실제 환경(`ENV_SCHEMA=OCIENV`, 읽기만). 요청서의 "탭 켜고 끄기" = `ENV_SCHEMA` 유무, "시연 모드" = `ENV_MASK`(on/lock/off, 서버에서 가린다).
- **노드 id = OCID 의 SHA1 앞 12자**: 가려도 펼치기가 되고, 수집 때마다 바뀌는 `rel_id`·`finding_id` 에 안 기댄다.
- **3D 탐색**(`3d-force-graph` 1.80.3 · three 0.187.0 고정, 서브탭에서만 지연 로드 gzip 약 400KB): 프로젝트 노드를 구 표면에 고정 → 노드 클릭 = `expand` = SQL/PGQ 한 문장 → 오른쪽 패널에 그 문장과 이웃 표. 영향 범위 = 길이 한정 경로 `->{1,N}` + `COUNT(e.rel_type)` 로 단계.
- 옛 것 삭제: `app/graph.py` · `routers/graph.py`(`/api/graph/*`) · 서브탭 4개 · `SALES_GRAPH`. 옛 `?sub=` 은 새 서브탭으로 매핑.

**실측**(샘플): 펼치기 20~40ms · 영향 범위 3단계 40~50ms · 전체 25ms · 비교 3종 JOIN/PGQ 결과 동일(15·8·1행). 3번 「쓰는데 접속 허용이 없는 연결」 이 심어 둔 `shop-vm-web-01` 한 건만 찾는다(서브넷 허용 배치 VM 제외).
실제 환경 경로는 같은 표를 스키마 이름으로 불러 검증(`ENV_SCHEMA=<앱 스키마>`): 접두어 붙은 질의 · lock 모드에서 `mask=false` 요청이 무시됨.
화면은 브라우저에서 직접: 현황 → [그래프] → 3D 에서 `corp-adb-main` 펼침 → 영향 범위 7개 강조 → 캔버스 노드 클릭(lab-stack) → SQL/PGQ `?run=1` "두 결과가 동일합니다".

**막힌 것과 푼 것**(개발노하우 3.2·3.4): `zoomToFit` 이 카메라를 그래프 안으로 넣음 → 좌표로 직접 계산 · 자동 클릭은 hover 먼저 · `seed_retail_demo` 의 SQL 분할기가 주석 아래 문장을 버림(이 시드는 자체 분할기).

**남은 것**
- **실제 환경**: 같은 날 저녁 사용자 승인으로 07a 를 실행했다 — OCI 콘솔 → Database actions → SQL(ADMIN 워크시트)에 파일을 그대로 넣고(sha256 일치 확인) 「스크립트 실행」 버튼. 오류 0, 표 6·인덱스·그래프 생성, 예시 행 15(회차 0).
  앱 계정으로 확인: `ocienv.env_resource` 15행 · 받은 권한 SELECT 7건 · 현황/목록/펼치기(36ms)/영향 범위/전체/비교 3종 모두 `OCIENV.env_graph` 로 동작. 화면은 로컬 서버에 프로세스 환경변수(`ENV_SCHEMA=OCIENV`, `.claude/launch.json` 의 `db26ai-local-real`)로만 켜서 확인 — 「실제 환경」 버튼, 가림 기본 켜짐.
  **`.env`(Mac·VM)에는 아직 안 넣었다** — `.env` 수정·운영 재기동은 사용자 승인 대기(과제 17). 넣을 값: `ENV_SCHEMA=OCIENV`, 운영은 `ENV_MASK=lock` 권장.
  예시 행에는 `tags`·`details` 가 전부 NULL 이라 목록의 「Purpose 없음」 이 14/15 로 뜬다(첫 수집 뒤 정상화). 실제 `tags` JSON 모양(`defined`/`freeform` 키)은 여전히 추정.
- **실제 데이터 반영**(같은 날 밤, 데이터 쪽 07-2 — 회차 1·2): 리소스 86(28종) · 관계 159(그중 `IN_COMPARTMENT` 85) · 점검 64 · 자동 생성 30 · 변경 0. 예시 행은 지워졌다.
  이 데이터로 고친 것 — ① **가림 누출**: 가림을 켠 응답 전체(리소스 86개를 하나씩 펼친 것 포함)를 훑으니 OCID 가 23건 샜다. 이름에 든 OCID(「IP for NAT gateway: ocid1.natgateway…」)와, Vault·VCN 쪽 OCID 의 고유부 앞 조각(`….ap-seoul-1.<13자>.<고유부>`)이었다 → 이름도 `mask_text`, OCID 는 앞 4조각만 남긴다. 고친 뒤 0건(가림을 끄면 729건이 잡혀 탐지기 자체도 확인).
  ② 「Purpose 없음」 은 화면이 따로 세지 않고 점검 `NO_PURPOSE` 를 따른다(화면 계산 30 대 점검 21 로 어긋났다). ③ 3D 배치: 리소스를 소속 프로젝트 곁에서 시작시키고 힘 계산을 시간(5초)이 아니라 횟수(260회)로 끝낸다 — 느린 화면에서 가운데 한 덩어리로 굳었다. ④ `index.html` 에 `Cache-Control: no-cache`(새 빌드 뒤에도 옛 번들이 뜨던 것).
  실측(실제 86행): 현황 20ms · 전체 펼치기 23ms(54노드·102간선) · VCN 영향 3단계 23개 16ms · 비교 3종 동일(16·8·0행 — 쓰는데 허용이 없는 연결은 지금 0건).
  운영 반영(사용자 승인 "운영 재기동 해줘"): VM `.env` 에 `ENV_SCHEMA=OCIENV` · `ENV_MASK=lock`(항상 가림) → `/opt/db26ai/deploy.sh`. 운영 안에서 확인 — 출처 둘 다 사용 가능 · 기본은 샘플 · 실제 환경은 `mask=false` 를 요청해도 가려짐 · 전 엔드포인트 누출 0 · 비교 3종 동일(2~3ms) · `Cache-Control: no-cache`.
  **Mac `.env` 는 손대지 않았다**(승인받은 것은 운영뿐) — 로컬에서 실제 환경을 보려면 `.claude/launch.json` 의 `db26ai-local-real`(프로세스 환경변수) 또는 `.env` 에 `ENV_SCHEMA=OCIENV`.
  정정: 커밋 `0497808` 메시지의 "테스트 129 → 131" 은 오기다 — 실제는 128 → 129.
- **앱 계정이 사실상 DBA 다**(같은 확인에서 발견. 옛 과제 19 — 줄이지 않는다, 2026-12-26 사용자 결정): DEMO26AI 는 `PDB_DBA`·`DWROLE` 등 역할 69개와 `INSERT/UPDATE/DELETE/DROP ANY TABLE` 을 직접 갖고 있어, 읽기 권한만 받은 `OCIENV` 표에 **INSERT 가 된다**(시험 1행, 롤백 확인). "이 앱은 읽기만" 은 코드의 약속일 뿐 DB 가 막아 주지 않는다.
- 로컬 서버를 띄울 때 `ORA-04036`(PGA 한도) 로 요청 하나가 500 — 기동 때 커넥션 5개가 동시에 ONNX 모델을 올리는 워밍이 운영 인스턴스의 것과 겹친 순간이었다(2 ECPU). 다음 요청부터 정상.
- 요청서 5단계: 변경 이력 화면 · 자연어 질문(ENV 표 전용 Select AI 프로필 — 표에 한국어 COMMENT 가 있다)(과제 18).
- 헤드리스 캡처(`design/captures`)는 아직 안 찍었다 — WebGL 이 헤드리스에서 도는지부터 확인 필요.

## 4-42. ④ 그래프 탐색에 2D 평면 보기 + Mac 실제 환경 (2026-11-30, Fable 5.2) — 사용자 요청

- 사용자 의견: 만들어진 그래프가 어색하다 — 3D 탓인지, 노드 구성이 OCI 리소스에 안 맞아서인지 가리고 싶다. 샘플/실제 환경의 차이가 없다면 그 전환을 3D/2D 비교로 쓰자는 제안.
- 판단: **두 환경은 차이가 있다**(아래) → 데이터 전환은 그대로 두고 **보기 [3D 입체 | 2D 평면]** 을 따로 넣었다. 같은 데이터를 두 보기로 견줘야 원인이 가려진다(샘플=3D·실제=2D 로 묶으면 데이터와 보기가 같이 바뀐다).
- 구현: 새 의존성 없음 — `Graph3D.vue` 에 `dims` prop. `numDimensions(2)`, 프로젝트는 타원(250×165)에 고정, 카메라 정면·회전 끔·왼쪽 끌기 = 이동, 평면용 `fitNow`/`flyTo`, 이름표 1.45배. 부모가 `:key` 로 다시 띄운다. 고른 보기는 `localStorage['db26ai.graph.view']`, 링크는 `&view=2d`.
- 실측으로 본 두 환경의 그래프 모양(기본 필터 = 자동 생성·컴파트먼트 숨김):
  | | 샘플 | 실제 |
  |---|---|---|
  | 리소스 / 관계(relates) | 40 / 56 | 49 / 53 |
  | "기댄다" 류(USES·ACL_ALLOWS·MANAGED_BY·GRANTS_ACCESS) | 21 | 7 |
  | "안에 있다" 류(IN_VCN·IN_SUBNET·IN_VAULT·PROTECTED_BY·ATTACHED_TO) | 35 | 46 |
  | 관계가 하나도 없는 리소스 | 1 | 6 |
  | 이어진 덩어리 | 37 · 2 | 25 · 11 · 7 |
  실제 환경은 관계의 87% 가 포함 관계라 **나무 모양**이다(가장 큰 허브 VCN 16개). 여기에 프로젝트→리소스 소속선(간선의 절반)이 별 모양을 더한다 — 힘 배치로는 3D 든 2D 든 "별 여러 개"로 보인다. 2D 는 겹침·이름표 가독성은 풀지만 이 모양은 그대로다.
- 다음 후보(사용자가 3D/2D 중 하나를 고른 뒤 남는 자리에 넣을 "다른 종류의 그래프"): 계층 배치(VCN → 서브넷 → VM, 같은 라이브러리의 `dagMode`) · 2D 로 정해지면 전용 2D 라이브러리로 바꾸고 three.js 를 뺀다(지연 로드 약 400KB 감소).
- Mac `.env` 에 `ENV_SCHEMA=OCIENV` · `ENV_MASK=on` 추가(사용자 요청, 백업 `.env.bak-20261130`). 이 Mac 에는 지금 launchd 서비스가 등록돼 있지 않아 로컬은 `.claude/launch.json` 의 `db26ai-local` 로 띄운다.
- **배치 결함 수정(같은 날, 사용자 지적 "연관 노드가 한쪽에 몰리고 선만 길다")**: 원인은 라이브러리 기본 `forceCenter` — 고정 안 된 리소스만 화면 가운데로 끌려갔다. `d3Force('center', null)` 로 빼니 누른 프로젝트 둘레로 방사형(소속선 평균 168 → 62). 3D 도 같은 결함이었다(11-28 "뭉침" 의 진짜 원인). 함정은 개발노하우 3.4.
- **대체 라이브러리 조사(사용자 요청, npm 2026-11-30 조회)** — 결정 대기, 새 의존성은 사용자 승인 뒤:
  | 라이브러리 | 버전 · 라이선스 | 크기(min/gzip) | 이 화면에 맞는 점 |
  |---|---|---|---|
  | Cytoscape.js (+fcose·dagre·expand-collapse) | 3.35.0 · MIT | 432 / 136KB | **포함 관계를 상자 안의 상자로**(compound node) — VCN ⊃ 서브넷 ⊃ VM. 배치 알고리즘이 가장 많다. 1순위 |
  | AntV G6 | 5.1.1 · MIT | 1,368 / 390KB | combo(묶음)·접기/펼치기·배치 내장. 무겁고 문서가 중국어 중심 |
  | Vue Flow (+dagre/elk) | 1.48.2 · MIT | 159 / 49KB | 노드가 Vue 컴포넌트(카드·배지). 구성도에 가깝고 배치는 따로 계산 |
  | Sigma.js + graphology | 4.0.6 · MIT | 367 / 95KB | 수천~수만 노드용 WebGL. 86개엔 과하고 묶음이 없다 |
  | vis-network | 10.1.5 · Apache/MIT | 405 / 116KB | 쉬운 계층 배치. 묶음은 클러스터링뿐 |
  | force-graph | 1.52.1 · MIT | 218 / 76KB | 지금 것의 2D 판 — 같은 힘 배치라 모양은 그대로 |
  판단: 실제 데이터의 87% 가 포함 관계라 "선"으로 그리는 한 어느 힘 배치도 별 모양이다. 포함은 상자로, 선은 의존(USES·ACL_ALLOWS…)에만 쓰는 쪽이 맞다.
- **2D 를 Cytoscape.js 구성도로 대체(같은 날, 사용자 결정 "3D 는 그대로, 2D 를 Cytoscape 로 — 이 방향으로 만들기")**. 사용자의 염려: 종류가 다른 리소스를 같은 점으로, 무게가 다른 관계를 같은 선으로 그려 오히려 헷갈린다 · 프로젝트가 왜 첫 노드인가(관리용 분류일 뿐).
  - 그리기 규칙 정본 `web/src/lib/graphMap.ts`: ① 기댄다 = 선(USES·ACL_ALLOWS·GRANTS_ACCESS·MANAGED_BY; A 가 B 를 쓰고 B 가 A 를 허용하면 선 하나 "쓴다 · 접속 허용됨") ② 안에 있다 = 상자(IN_SUBNET > IN_VAULT > IN_VCN) ③ 부속 = 접힘(종류 20개, 단 USES·ACL·GRANTS 의 한쪽이면 내보인다) ④ 프로젝트 = 필터 버튼(기대는 상대와 담는 상자는 점선으로 함께).
  - `GraphMap2D.vue`: cytoscape 3.35.0(고정, MIT, 2D 를 열 때만 내려받음 gzip 143KB). 배치 확장(fcose)은 넣었다가 뺐다 — 자리는 `place()` 가 계산(상자 채우기, 화면 비에 가장 가까운 줄바꿈 폭). `dims=2`(numDimensions) 는 걷어냈다.
  - 실측(로컬, 기본): 실제 — 리소스 19 · 선 4 · 상자에 담긴 것 10 · 접힌 부속 30, 800×570(확대 0.99) / 샘플 — 리소스 26 · 선 18 · 접힌 부속 14. 3D 는 같은 데이터에 노드 55 · 간선 102.
  - 확인: 노드 클릭 → 오른쪽 SQL/PGQ·이웃, 프로젝트 버튼(db26ai-demo → VM 1 + 빌려 쓰는 ADB·서브넷·VCN), 부속 펼치기(49노드), 3D↔2D 전환, 어두운 테마, 상자 겹침 0.
  - **판단은 사용자 몫으로 남았다**: 이 그림이 표보다 읽기 쉬운가. 실제 환경의 "쓴다" 는 2건뿐이라 의존 그래프로는 얇다 — 늘리려면 수집 쪽(사람이 정의하는 관계)에 요청해야 한다.
- 지나가다 본 것(안 고침): 프로젝트 노드 이름표의 건수가 처음엔 전체(32), 펼친 뒤엔 숨김 제외(16)로 바뀐다.

## 4-43. ④ 요청서 5단계 — 변경 이력 · 질문(Select AI → SQL/PGQ) (2026-11-30, Opus 5.5) — 사용자 요청 "확장하기"

- 서브탭 5개로: 현황 → 그래프 탐색 → **변경 이력**(`GraphHistory`) → **질문**(`GraphAsk`) → SQL/PGQ. 요청서 화면 1~5 순서
- **변경 이력** `GET /api/env/changes`: 회차 표(생김·바뀜·지워짐 건수) + 항목(바뀐 항목 전 → 후, 지금 있는 리소스만 [그래프]). 수집기가 `changed_fields` 를 `{항목: {before, after}}`(태그·details 는 `tags.<키>` 로 펼침)로 쓰는 것을 oci-ksh-infra `collector/ocienv_model.py diff()` 에서 확인. 가림은 항목 이름·값까지(IP 목록·서브넷 OCID·CreatedBy 이메일). 실제 환경은 회차 2·변경 0 — 빈 화면 문구 확인
- **질문** `GET /api/env/ask/meta` · `POST /api/env/ask/setup` · `POST /api/env/ask`(정본 `app/envask.py`): Select AI 프로필 4개를 DB 에 만들었다 — `ENV_SAMPLE_PGQ`·`ENV_SAMPLE_SQL`·`ENV_REAL_PGQ`·`ENV_REAL_SQL`(같은 DB 라 VM 도 그대로 쓴다). showsql 로 문장만 받고 앱이 실행(200행)·가림. 이력 AI_QUERY_LOG `source=ENV`(질문만)
- **실측으로 정한 것**(샘플·실제, OCI GenAI):
  - 그래프를 `object_list` 에 넣으면 Select AI 가 SQL/PGQ 를 만든다. 표와 한 프로필에 못 섞는다(ORA-20000) → 그래프용·표용 두 개
  - 안내문 없이 그래프 질문 6개: Llama 3.3 / gpt-oss-120b / Cohere Command A 모두 의미상 정답 0~2 — VM=Instance 모름, 리소스 이름을 프로젝트로 찾음, 관계 방향 거꾸로, 예약어(RESOURCE·LEVEL) 변수 → ORA-40957. 표 프로필은 gpt-oss 5/6
  - 그래프용 `enforce_object_list=true` → 전부 거부(10/10). 표용에만 건다
  - gpt-oss-120b 기본 `max_tokens` 2048 → 여러 단계 질문이 토큰 한도로 실패 → 8192
  - 최종 안내문(값의 뜻·REL_TYPE 별 방향·여러 단계 예·예약어 금지·IN_COMPARTMENT 빼기) + gpt-oss-120b: 그래프 예시 5종 × 샘플/실제 × 2회 = **20회 중 18회 정답** — 실패 1은 거름망(`check_sql`)이 변수 `user_res` 를 사전 뷰로 오인한 것(고침), 1은 생성 실패. 표 예시 4종도 두 출처에서 정답(기한 지남은 안내문이 ENV_FINDING 을 가리켜야 맞혔다)
- 가림 검증: 실제 환경에서 OCID·태그·details 를 대놓고 묻는 질문 4개 — 가림 켬 0건, 끔 OCID 82 · 이메일 84 · IP 10(탐지기 확인). 운영은 lock 이라 항상 가림
- NL2SQL 셀렉트에서 `ENV_*` 프로필을 뺐다(`select_ai.list_profiles`) — 그 탭은 결과를 가리지 않는다
- 남은 것·알아 둘 것: LLM 이라 같은 질문에 다른 문장이 나온다(화면이 문장을 보여 주고 [다시 묻기]). NL2SQL 「SQL 직접 실행」 은 `OCIENV` 표를 가리지 않고 보여 준다(앱 계정 과권한과 같은 뿌리, 과제 19). 변경 이력은 다음 수집(주 1회) 뒤에야 실제 데이터로 확인된다

## 4-44. ④ 에서 「현황」 을 떼어 ⑤ 생산성 › OCI 환경 모니터링으로 (2026-11-30, Opus 5.5) — 사용자 결정

- 사용자 판단: Property Graph 메뉴는 그래프 기능 소개여야 하고, OCI 인프라는 그 **예시** 다. 컴파트먼트 현황(인벤토리·점검·태그)은 운영 화면이라 취지에 어긋난다.
  내 첫 제안(생산성 자리에 별도 메뉴 「OCI 환경」)에서 사용자가 **생산성 메뉴는 그대로 두고 세 번째 서브탭** 으로 바꿨다(이름도 사용자: 「OCI 환경 모니터링」). 변경 이력은 그래프와 무관해 모니터링으로, 질문은 반으로 나눴다(내 의견, 사용자 동의)
- **④ Property Graph**: 그래프 탐색(첫 서브탭, 머리글에 "예시 데이터는 OCI 인프라") → 질문(그래프로만 — `EnvAsk` mode=pgq) → SQL/PGQ. 기본 데이터 샘플
- **⑤ 생산성**: Lock-Free Reservations → Priority Transactions → **OCI 환경 모니터링**(`productivity/OciMonitor.vue`). 안쪽 나눔 `?part=` 현황 · 리소스(옛 현황 아랫부분을 따로) · 변경 이력 · 질문(표로만 — `EnvAsk` mode=sql). 기본 데이터 **실제**, 샘플·시연 모드 스위치는 이 서브탭 안에만. 머리글 설명·「실행 쿼리 확인」(scope=all) 이 서브탭에 따라 바뀐다
- 출처·가림 상태는 `lib/envSource.ts`(`createEnvSource`) 를 두 스토어가 따로 쓴다(`stores/graph.ts` 기본 샘플 · `stores/ocimon.ts` 기본 실제, localStorage 키도 따로). 질문은 컴포넌트(`components/demo/EnvAsk.vue`)가 상태를 갖는다
- [그래프] 연결: 모니터링 → `/graph?sub=explore&source=…&focus=<노드 id>`. 그래프 탐색이 **주소를 감시** 해 출처 바꾸기 → 시작 화면 → 펼치기를 한 흐름으로 처리하고 주소에서 지운다. 넘어온 출처는 기억하지 않는다(④ 의 기본 샘플 유지). 첫 구현은 `onMounted` 에서 처리해 **두 번째부터 안 됐다** — 페이지가 KeepAlive 라 마운트가 한 번뿐(개발노하우 3.4)
- 옛 링크 `/graph?sub=status|history` → 라우터 `beforeEach` 가 `/productivity?sub=oci&part=…` 로. 기능 지도의 ④ 항목 2개를 ⑤ 로 옮기고 모니터링 네 나눔을 넣었다(단위 테스트가 링크를 검사)
- 서버: `GET /api/env/recent-queries?scope=all` 하나만 추가. DB·데이터·나머지 API 는 그대로
- 확인(로컬): 옛 링크 이동 · 실제 환경 기본 · 프로젝트 행 → 리소스(한 프로젝트 7/86) · [그래프] 두 번 연속(캐시된 페이지) · 변경 이력(실제 0건 문구 / 샘플 6) · 질문 예시가 각 화면에 한 방식씩 · ④ 기본값 샘플 유지
- 사용자 결정(남은 것 없음): **운영 가림은 지금처럼 `ENV_MASK=lock`(항상 가림)** — 2026-11-30. **생산성 머리글 제목 「개발생산성 향상」 은 그대로, 고객 시연 때 모니터링을 숨기는 설정은 만들지 않는다** — 2026-12-01. 셋 다 다시 제안하지 않는다

## 4-45. ⑥ 「AWR 분석」 → 「DB성능관리」 0단계 — 이름 · 경로 · 서브탭 7개 뼈대 (2026-12-03, Fable 5.2) — 사용자 요청

- 사용자 요청: AWR 분석 메뉴를 **실제 프로젝트를 지원하는 DB 엔지니어가 현장에서 참고 · 활용하는 DBA 전용 KMS** 로 넓힌다(Exadata 포함). 제안서 v2 를 승인받고 0단계만 했다.
- **요건 · 참고 자료 · 제안서는 이 저장소 밖 `~/Dev/db_tuning`** — `00_요건/`(인계 프롬프트, 제안서 `03_…v2…md` 가 현재 판) · `10_참고자료/`(덱 · 수집 스크립트 · 외장 디스크에서 가져온 자료 164개를 상태별 폴더 4개로, 색인 `T7/00_자료상태.md`) · `20_KMS/`(콘텐츠, 아직 비어 있음) · `30_실험/`(시험 파서 · 데모 DB 표본). 고객 사례와 외부에 못 내보내는 자료가 있어 **공개 저장소에는 코드와 `docs/design/07` 만** 둔다.
- 사용자 결정(2026-12-03): 혼자 쓴다(고객 자료는 로컬 Mac 에서만, 운영 서버는 자료 올리기를 끈다) · Diagnostics Pack 이 있는 사이트만 · 보고서는 md/html(PPT 는 만들지 않는다) · 구축 우선순위 Health Check → 긴급 지원 → SQL 튜닝.
- **바뀐 것(프론트 + 레지스트리만, 서버 API 는 그대로)**: 메뉴 id `awr` → `perf`, 경로 `/perf`, 옛 `/awr` 은 `/perf?sub=analyze` 로 넘김(쿼리 유지). `pages/Perf.vue` + `pages/perf/PerfAnalyze.vue`(옛 `Awr.vue`) · `PerfPlanned.vue` · `pages/perf/awr/`(옛 `pages/awr/`) · `lib/perf.ts`(서브탭 정본 `PERF_TABS`). 기능 레지스트리 탭 키 `extra` → `perf`(화면 메뉴 id 와 같아져 `tabToMenuId` 의 예외가 없어졌다).
- 서브탭: 지원 건 · 수집 · **시스템 분석**(동작 — 옛 AWR HTML 분석 그대로, 아래에 "앞으로 더해질 것" 카드) · SQL 튜닝 · 진단·조치 · 보고서 · 지식. 동작하지 않는 서브탭은 들어올 내용과 구축 단계를 보여 준다. 기본 진입은 `analyze`(「지원 건」 이 생기면 바꾼다).
- 확인: `npm run build` · pytest 139개(단위 + 통합) · ruff 통과. 화면: `/awr` → `/perf?sub=analyze` 이동(쿼리 유지) · 서브탭 7개 · 머리글 설명 전환. AWR 한 바퀴: 데모 DB 자체의 AWR 리포트(`DBMS_WORKLOAD_REPOSITORY.AWR_REPORT_HTML`, 508KB)를 `/api/awr/analyze` 에 올려 38초에 점수 7개 · 액션 5개, 그 응답을 `&load=` 로 새 화면에서 열어 확인. `/api/guide/features` 의 `perf` 묶음 5건. **정정: 첫 커밋(`544f225`) 메시지의 "DB 가 꺼진 시각이라 못 봤다" 는 틀렸다** — 로컬 서버가 안 떠 있었을 뿐이고 DB 는 확인하지 않고 일정표만 믿었다. 실제 ADB 에는 2026-12-03 현재 자동 시작·정지 일정이 없다(OCI 조회: 일정 0건, 태그 `AutoStop=no`). 남은 관찰: 26ai AWR 리포트에서 파서가 23개 섹션 중 11개만 찾았고 메모리 · Host CPU 는 "정보 없음" 으로 채점됐다 — AWR HTML 파서를 최근 버전 리포트로 검증하는 일이 남았다(과제 20). 1280px 폭에서 상단 메뉴가 27px 넘친다(가로 스크롤이 된다 — 라벨이 길어진 만큼, 그 전에도 10px 쯤 넘쳤다).
- 다음: **1단계 = ③ 시스템 분석에 AWR 수집 결과(csv.zip) 올리기 · 8개 화면 · HTML 리포트**. 시험 파서(`~/Dev/db_tuning/30_실험/도구/`)가 데모 DB 표본의 데이터 있는 CSV 179개를 읽었다. Exadata 쪽 CSV 는 머리줄만 확인 — 실제 표본이 오면 맞춘다.

## 4-46. ⑥ DB성능관리 1단계(일부) — AWR 수집 결과(csv.zip) 올리기 · 화면 6개 (2026-12-03, Fable 5.2)

- **된 것**: 「시스템 분석」 에 입력이 둘 — `?input=bundle`(기본, AWR 수집 결과 csv.zip) · `?input=html`(옛 AWR HTML 분석). 묶음을 올리면 화면 6개(개요 · 부하 · 대기 · Top SQL · 메모리 · ASH). LLM · DB 를 쓰지 않는다.
- **구조**: 서버(`app/perf_bundle.py`)가 CSV 를 읽어 **화면 정의 = 패널 목록**(`stats`·`kv`·`table`·`line`·`bar` + 근거 파일 `src` + 고르기용 `tags`)을 만들고 프론트(`pages/perf/bundle/`)는 그리기만 한다. 같은 목록이 뒤에 HTML 리포트가 된다. 서버는 자료를 남기지 않는다. 설계 `docs/design/07` §7.
- **자료 올리기는 기본 꺼짐** — `PERF_UPLOAD=on` 일 때만(없으면 403). 운영 VM `.env` 에는 넣지 않는다. 꺼진 서버는 합성 표본(`app/perf_sample.py`, 지어낸 2노드 RAC `DEMODB`)만 연다. API 3개 `/api/perf/meta` · `/bundle/sample` · `/bundle`.
- **수집 산출물에서 찾은 것**(파서가 바로잡는다, 개발노하우 3.4): 경과 시간 기준 Top SQL 표의 머리줄이 값 순서와 다르다 · 글로벌 캐시 받은/보낸 차트 4개의 파일 이름이 안의 통계와 반대다 · Top 이벤트 차트의 계열 이름은 `Top 1..10` 이라 같은 인스턴스의 표에서 이름을 가져온다.
- **확인**: 단위 테스트 23개(`tests/test_perf_bundle.py`) + 통합 2개. 전체 pytest 164개 — **서버 재기동 직후 첫 실행에서 피드백 · Few-shot 2개가 실패했고**(이번 변경과 무관한 LLM 경유 테스트) 그 둘 단독 재실행과 전체 재실행은 통과. ruff · `npm run build` 통과. 이 데모 DB 에서 받은 실제 묶음(파일 362개, 단일 인스턴스)을 로컬에서 올려 14ms 에 읽고 패널 개요 8 · 부하 29 · 대기 44 · Top SQL 25 · 메모리 15 · ASH 2. zip 이 아닌 파일 400, 올리기 꺼짐 403. 화면 6개를 밝은 · 어두운 테마로 헤드리스 캡처해 봤다.
- **확인 못 한 것**: 여러 인스턴스의 **실제** 자료(합성 표본으로만 봤다) · Exadata 셀 파일(머리줄만 있는 표본뿐 — 화면 없음, 개요의 「받은 것과 빈칸」 에 개수만).
- **남은 1단계**: HTML 분석 리포트(같은 패널 목록 → 혼자 열리는 HTML) · Exadata 화면(실제 Exadata 수집 결과가 온 뒤). 「비교」 와 판정(규칙 · 발견사항)은 2단계.
- 로컬에서 올리기를 쓰려면 Mac `.env` 에 `PERF_UPLOAD=on` 한 줄(미리보기 서버는 `.claude/launch.json` 이 환경변수로 켠다 — gitignore).

## 4-47. ⑥ DB성능관리 재편 — 서브탭 6개 · AWR 리포트 여러 장 읽기 (2026-12-04, Fable 5.2) — 사용자 결정

- **사용자 결정(2026-12-04)**: 하는 일을 둘로 좁힌다 — **정기 점검(Health Check)** 과 **급한 AWR 분석**(SQL 튜닝은 그 뒤, 사이징 · 이관 검증은 뺌). 목표는 "Healthcheck 와 AWR 파일을 입력받으면 분석해서 보고서를 만드는 것". 참고 자료(옛 보고서 · 스크립트)는 **참고만** — 분석 항목 · 판단 기준 · 보고서 구성 · 파일 모양을 가져오고, 옛 보고서를 다시 만드는 것은 목표가 아니다. **분석은 LLM 을 거치지 않는다**(프로그램이 읽고 계산하고 규칙으로 판정, 사람이 확정. LLM 은 선택으로 채택한 진단결과의 글만 다듬는다. 옛 LLM AWR 분석은 시연용으로 남긴다). 길은 둘 — 이 Mac 에서 직접 분석 + 사내 PC 의 분석 프로그램 결과를 가져와 잇기(그 프로그램은 사용자가 확보해 공유할 예정 — 그 전에는 자리만). **서브탭 이름은 사용자가 정한 여섯: 1.수집 · 2.분석 · 3.진단결과 · 4.보고서 · 참고-KMS · SQL튜닝.**
- **된 것 ① 서브탭 재편**: `lib/perf.ts` — id `collect`·`analyze`·`findings`·`report`·`kms`·`sql`. 옛 주소 `?sub=cases|diagnose|knowledge` 는 라우터가 새 자리로. 「2.분석」 의 「자료 넣기」 카드에 입구 셋 — 이 Mac에서 분석(파일 · 폴더 · zip, 여러 개) · 외부 프로그램 결과 가져오기(자리만) · 표본으로 보기(AWR 리포트 47장 / csv.zip). 방식 `?input=bundle`(자료 분석) · `html`(LLM 리포트 분석 — 시연용). `&run=1` = AWR 리포트 표본, `&run=csv` = csv.zip 표본.
- **된 것 ② AWR 리포트 여러 장 읽기**: `app/perf_awrset.py`(읽기 → csv.zip 과 같은 화면 정의, 화면 5개: 개요 · 부하 · 대기 · Top SQL · OS·메모리) · `app/perf_intake.py`(넣은 자료의 종류를 알아본다) · `app/perf_awr_sample.py`(합성 47장). `POST /api/perf/bundle` 이 `files` 여러 개를 받는다(1,000개까지). 설계 `docs/design/07` §8.
- **읽는 법의 요점**: 표는 `<table summary>` 문구로 찾는다 · 리포트 한 장 = (DB, 인스턴스, 시작 스냅샷 시각) 한 자리 · **빠진 자리는 0 이 아니라 빈칸** · 평균 활성 세션 = Load Profile 의 DB Time(s) · 단위 붙은 값(`113.78us`)은 시간 읽기만 받는다 · Top 이벤트/SQL 합계는 상위 목록에 든 구간만.
- **확인**: 단위 테스트 26개(`tests/test_perf_awrset.py`) + 통합 2개, 전체 pytest 192개 통과(서버를 올리기 켠 채 띄워서) · ruff · `npm run build`. **실제 19c 2노드 RAC · Exadata 리포트 한 벌 114장(249MB)** 을 로컬 서버에 올려 1.3초(읽기 1.2초) — 57구간 × 2인스턴스, 걸러 낸 것 0, 첫 장의 평균 활성 세션을 리포트 머리의 DB Time ÷ 경과 시간과 대조. 화면: 표본으로 개요 · 대기 확인, 파일 두 개를 넣어 `files` 요청과 오류 표시 확인, 옛 주소 `?sub=diagnose` → `findings`.
- **확인 못 한 것**: 11g · 12c 리포트 · RAC 전체 리포트(awrgrpt) · 파일 1,000개를 넘는 요청 · **화면에서 실제 리포트를 폴더째 끌어다 놓기**(브라우저 자동화로는 파일을 못 넣어, 실제 114장은 HTTP 요청으로 확인했다 — 폴더 끌어다 놓기 코드는 사용자가 처음 써 볼 때 확인된다).
- **다음(2단계)**: 서버 자원 로그(sar) 읽기 · EXAchk 결과 읽기 → 같은 화면에 「OS 자원」 · 「EXAchk」. 그다음 3단계 진단결과(규칙), 4단계 보고서. ExaWatcher · 11g AWR · alert log 는 표본이 오면.
- 로컬에서 쓰는 법: 미리보기 서버 `api`(`.claude/launch.json` 이 `PERF_UPLOAD=on` 을 준다) 또는 Mac `.env` 에 `PERF_UPLOAD=on`. 운영 VM 은 꺼진 채 — 표본만 열린다.

## 4-48. ⑥ 「1.수집」 · 「SQL 추적」 · 스냅샷 번호 맞추기 · 외부 CSV 입구 준비 (2026-12-04, Fable 5.2) — 사용자 요청

- **계기**: 사용자가 준 설명서(사내 PC 에서 도는 AWR 분석 프로그램 — 리포트 · 자원 로그 · OSWatcher · ExaWatcher 를 읽어 차트 HTML 과 CSV 를 만든다. 판정 · 보고서는 안 한다)를 검토해 넣을 만한 것 넷을 골랐고, 사용자가 "이 4가지는 앱에 넣도록 준비" 하라고 했다. 그 프로그램은 내부용 표시가 있다 — **이름 · 스크립트 · 설명서 내용 · CSV 열 정의는 저장소에 넣지 않는다**(설계 `docs/design/07` §9).
- **① 스냅샷 번호로 시간 자리 맞추기**(`app/perf_awrset.py` `AwrSet.__init__`): 리포트 한 장의 자리를 시작 시각(분)이 아니라 **시작 스냅샷 번호**로 정한다. 자리 이름은 그 번호를 가장 먼저 찍은 인스턴스의 시각. 번호가 없거나 두 번호가 같은 분에 떨어지면 옛 방식(시각)으로. 어긋나 있던 장 수는 개요의 메모에 적는다. 합성 표본의 2번 노드를 55초 늦춰 확인 — 번호가 있으면 24자리(어긋난 23장을 맞춤), 번호를 지우면 47자리로 쪼개진다.
- **② 「SQL 추적」 화면**(`_screen_sqltrack`, 화면 id `sqltrack`): 경과시간 합계가 큰 SQL 12개 중 하나를 골라 구간 전체에서 — 나온 구간 수 · 합계 · 건당, 인스턴스별 경과시간 · 건당 · 실행 횟수 · DB Time 대비 · CPU 시간의 흐름, 구간별 값 표. 고르기 옵션에 `hint`(합계 · SQL 앞머리)가 붙는다.
- **실제 자료에서 찾은 것**: 한 번이 스냅샷 구간을 넘겨 도는 SQL 은 도는 동안의 리포트에 **실행 0회**로 나온다. 처음 만든 「건당 평균」 과 「구간별 최소 ~ 최대」 가 100배쯤 어긋났다(값은 고객 자료라 적지 않는다) → 통계를 `건당(합계 ÷ 실행)` 과 `구간별 건당 최소 ~ 최대` 로 나누고, 실행 0회인 구간 수와 "구간별 건당은 참고만" 을 같이 적는다(개발노하우 3.4).
- **③ 「1.수집」 이 동작한다**(`pages/perf/PerfCollect.vue`, 내용 정본 `lib/perfCollect.ts`, `?kind=hc|awr`): 받을 것(무엇을 · 왜 · 「2.분석」 이 지금 읽는지 표시) · 그대로 복사해 보내는 안내문 · AWR 뽑는 표준 방법(`awrrpti.sql`) · 받은 뒤 확인 넷. 글은 이 저장소에서 쓴 일반 절차다. 수집 스크립트 내려받기 · 받은 것 점검표는 5단계로 남겼다.
- **④ 외부 프로그램 결과 가져오기 — 입구 준비**: `.csv` 를 받고(`routers/perf.py` · 화면의 파일 고르기), `perf_intake` 가 버리지 않고 "외부 분석 프로그램의 결과(CSV)로 보인다 — 아직 읽지 못한다" 고 적는다(CSV 만 넣으면 400 에 같은 말). **읽는 코드는 없다** — 그 프로그램이 뽑은 CSV 폴더 한 벌을 받아야 만든다. 변환기를 공개 저장소에 둘지 밖에 둘지는 산출물을 본 뒤.
- **같이 고친 것**: 표본 묶음 재현성 테스트가 가끔 떨어지던 것 — `zipfile.writestr(이름, …)` 이 **지금 시각**을 zip 항목에 박는다. `ZipInfo(date_time=고정)` 으로(표본 둘 다).
- **확인**: 단위 테스트 +4(`tests/test_perf_awrset.py` 30개), 전체 pytest 196개 통과(올리기를 켠 로컬 서버) · ruff · `npm run build`. 브라우저로 「1.수집」 두 종류와 표본의 「SQL 추적」 을 열어 콘솔 오류 없음. **실제 19c 2노드 RAC 리포트 114장**을 로컬 HTTP 로 다시 올려 1.4초 — 화면 6개(패널 6 · 41 · 18 · 12 · 96 · 11), 어긋난 리포트 0장(이 묶음은 원래 쪼개지지 않았다).
- **확인 못 한 것**: 실제 자료에서 노드끼리 분이 갈리는 경우(합성 표본으로만 확인) · 11g · 12c 리포트 · RAC 전체 리포트 · 화면에서 폴더째 끌어다 놓기 · 외부 프로그램의 CSV(읽는 코드 자체가 없다).
- **사용자가 물은 것 — AWR 리포트를 넣는 자리**: 「2.분석」 › 방식 「자료 분석」 › 「자료 넣기」 카드의 왼쪽 칸 「이 Mac에서 분석」. 운영 사이트에서는 그 칸이 잠겨 있고(안내 문구를 "넣는 칸은 Mac 에서 띄운 앱의 이 자리에 열린다" 로 고쳤다), Mac 에서 `PERF_UPLOAD=on` 으로 띄운 앱에서만 열린다. Mac `.env` 에 그 줄은 아직 없다(넣으려면 사용자 확인).
- **같은 날 뒤이어 — Mac 상시 구동 등록(사용자 승인)**: 사용자가 손으로 띄우다 포트가 겹쳤다(확인용 미리보기 서버가 8247 에 떠 있었다). `deploy/install-launchd.sh` 로 launchd `com.db26ai.server` 를 등록하고 Mac `.env` 에 `PERF_UPLOAD=on` 을 넣었다(운영 VM 은 그대로 꺼짐). 등록 파일이 옛 폴더(`…/db26ai-demo/db26ai-demo`)를 가리켜 고쳤다. 이제 Mac 에서는 로그인하면 8247 이 떠 있고 자료 넣는 칸이 열려 있다 — **미리보기 서버 `api` 를 따로 띄우면 포트가 겹친다**(확인은 떠 있는 8247 로 한다). 용도: 고객 자료가 들어가면 Mac, 아니면 운영.

## 4-49. ⑥ 서브탭 이름 변경 · 「참고-KMS」 먼저 구축 · Mac 상시 구동 (2026-12-04, Fable 5.2) — 사용자 요청

- **서브탭 이름(사용자 결정)**: 「1.수집」 → **「0.수집-가이드」**, 나머지는 번호를 하나씩 당겼다 — **1.분석 · 2.진단결과 · 3.보고서**. 「참고-KMS」 · 「SQL튜닝」 은 그대로. 서브탭 id(`collect`·`analyze`…)와 주소는 안 바뀐다. 코드 · 현행 문서(CLAUDE.md · 설계서 07 · 가이드 · 기능 지도) 93곳을 바꿨고, **이 문서의 앞 절(4-45~4-48)은 그때 이름 그대로 둔다**.
- **「참고-KMS」 를 먼저 만들었다**(계획은 5단계) — 사용자: "내가 보내 준 자료들이 어떻게 참조되는지 확인해 보고 싶다". 화면 셋(`?part=`): **자료 쓰임**(앱의 자리마다 어느 자료에서 무엇을) · **자료 목록**(자료마다 어디에, 안 쓰면 왜) · **지식 문서**. 설계 `docs/design/07` §10. **→ 같은 날 사용자 지적으로 걷어내고 지식 라이브러리로 다시 만들었다(4-50).**
- **콘텐츠는 저장소 밖**: `~/Dev/db_tuning/20_KMS/` — `kms.json`(색인) · `docs/*.md`(지식 문서 6건) · `_만들기.py`(자료 상태표 `10_참고자료/T7/_자료상태.json` + 그 뒤 받은 자료 19건 + 쓰임 22자리 → 색인). 저장소에는 읽는 코드(`app/perf_kms.py`) · 화면(`PerfKms.vue` · `lib/perfKms.ts`) · 지어낸 표본만 있다.
- **처음 채운 결과**: 자료 183건 — 반영됨 11 · 다음 단계 15 · 예정 60 · 미룸 19 · 쓰지 않음 78. 반영된 것이 적은 까닭은 지금 동작하는 자리가 수집 가이드와 AWR 읽기뿐이라서다. 지식 문서 6건은 최근 보고서 3건에서 고객명 없이 정리했고 **전부 미검증**(기준 수치는 공식 문서 대조 전).
- **누구에게 주나**: `KMS_DIR` 이 있는 서버에서, **그 컴퓨터에서 온 요청에만**(프록시를 거친 요청에는 "연결되지 않음"). Mac 은 launchd 등록 파일이 `KMS_DIR` 을 넣는다(`.env` 는 건드리지 않았다). 운영 VM 은 연결되지 않음 + 표본.
- **쓰임의 상태가 바뀌면**(예: sar 읽기를 만들면 `sar` 를 next → done) `_만들기.py` 의 `USES` 를 고치고 다시 돌린다 — 화면은 색인을 그대로 보여 준다. 새 자료를 받으면 `RECENT` 에 한 줄.
- **확인**: 단위 테스트 8개(`tests/test_perf_kms.py`) + 통합 4개, 전체 pytest 208개 통과 · ruff · `npm run build`. 브라우저: 세 화면, 자료 펼치기, 상태 타일로 거르기(쓰지 않음 78건), 찾기, 문서 열기(`&doc=`), 콘솔 오류 없음. 경로 탈출(`%2e%2e%2f`) 404, `X-Forwarded-For` 를 붙이면 연결되지 않음.
- **확인 못 한 것 · 한계**: 외장하드 자료 164건의 쓰임은 옛 꼬리표를 규칙으로 옮긴 것이라 낱낱이 다시 보지 않았다(사용자가 화면에서 보고 틀린 것을 짚어 주면 고친다). Mac 서버는 `APP_HOST=0.0.0.0` 이라 같은 네트워크에서 열린다 — KMS 는 막았지만 자료 넣기 화면은 그대로다(`.env` 수정은 사용자 확인 사항).

## 4-50. ⑥ 「참고-KMS」 를 지식 라이브러리로 다시 만듦 · DB 에 닿지 않아도 바로 뜨는 기동 (2026-12-04, Fable 5.2 · Opus 5.5) — 사용자 지적

- **사용자 지적(요지)**: KMS 는 진단 · 분석 · 튜닝에 쓰는 지식(개념 · 절차 · SQL · 스크립트 · 용어)을 유형별로 정리해 **고객사 현장(네트워크 없음)에서 이 Mac 에 띄워 찾아 쓰는 것**이다. 어느 자료에서 무엇을 가져왔는지 보여 주는 화면은 필요 없다 — 자료가 낡았거나 쓸모없으면 버리고 새것을 달라고 하거나 Claude 의 지식으로 대신한다고 **대화에서** 말할 일. investhub 「지식 라이브러리」 같은 것. → 4-49 의 「자료 쓰임 · 자료 목록 · 지식 문서」 를 전부 걷어냈다.
- **만든 것**: `app/perf_kms.py` 다시 씀(라이브러리 읽기 · 본문까지 찾기 · 항목 한 건 + 같이 볼 항목 + 이 글에 나오는 용어 · 어긋남 · 표본 4건) · 엔드포인트 3(`/api/perf/kms` · `/search` · `/entry/{code}`) · 화면 `PerfKms.vue` + `pages/perf/kms/` + `lib/perfKms.ts`(주제별 · 전체 · 용어집, 유형 6, 주제 트리, `/` 키 찾기, 코드 블록 복사, 「주의」 상자, 최근 본 항목). 상태는 전부 주소. 설계 `docs/design/07` §10.
- **콘텐츠(저장소 밖 `~/Dev/db_tuning/20_KMS/library`)**: 항목 368 · 용어 396 · 맨 아래 주제 55 — 개념 72 · 절차 17 · SQL 184 · 스크립트 37 · 체크리스트 7 · 사전 51. **AWR 섹션별 SQL 102건**은 받은 AWR 수집 스크립트 묶음을 옮긴 것(`_awrsql_옮기기.py`), 나머지 266건과 용어는 Claude 의 지식으로 쓴 것(주제 묶음마다 쓰는 에이전트 — 첫 판은 Fable 사용 한도로 중간에 멈춰 Opus 로 이어 마쳤다). 옛 색인 · 지식 문서 · `_만들기.py` 는 `20_KMS/_보관/` 으로 옮겼다(지우지 않았다). 쓰는 규칙은 `library/_형식.md`.
- **자료 판단(대화에서 말한 것)**: AWR 장표 · 스크립트는 썼다. Exadata 점검 · SQL 튜닝 장표는 해석의 참고로만 보고 19c 기준으로 다시 썼다. 오래된 고객 보고서 · OS 로그 · 외부 프로그램의 스크립트는 쓰지 않았다. 확신이 덜한 값은 글에 "버전에 따라" · "어림값" 으로 적었다.
- **용어 붙이기**: 글에 나오는 순서로 24개까지(파일 순서로 자르면 무엇이 남을지가 우연이다 — 24개를 넘는 항목 6건, 최대 36). 영문 대문자 약어는 대문자 그대로만 — `RDS` 가 AWR 의 "Est %DBtime for Rds" 에 붙었다.
- **현장에서 쓰려면 DB 없이 떠야 한다 — 실측으로 고쳤다**: 실제 접속 설정(재시도 20회 · 3초)에서 호스트만 바꿔 띄워 보니, 이름을 못 찾는 망은 1.1초였지만 **패킷을 버리는 망은 기동이 120초 넘게 무응답**(`init_vector_tables` 를 기다렸다)이었고 30초마다 오는 health · providers 가 풀 acquire 에서 끝나지 않고 쌓였다. → 기동의 DB 일을 백그라운드 태스크로 · `check_connection` 단일 비행 + 8초 · providers 도 연결 확인을 먼저 · 프론트 상태 갱신 단일 비행(`stores/system.ts`). 결과: 두 망 모두 라이브러리 첫 응답 1.1초, health 8초(이름 실패 망 0초). **과제 14 부분 해소**(개발노하우 3.4 에 한 줄). 배포 뒤 확인에서 하나 더: DB 가 있는 곳에서는 기동 뒤 풀 워밍(VM 68초)이 커넥션 5개를 다 쥐어 health 가 "연결 안 됨" 으로 답했다 → 워밍 중(DB 를 만난 뒤에만 켜진다)에는 연결 확인이 "닿음" 으로 보고 세부 조회는 워밍을 기다린다(오늘 전과 같은 동작). 그동안 라이브러리는 0.04초.
- **확인**: 라이브러리 검사 어긋남 0 · SQL 구문 검사(실제 DB, 실행하지 않음) 502블록 중 SELECT · WITH 480 → 통과 475, 실패 5 = `X$` 를 읽는 블록(SYS 전용 — 항목에 적었다) · 고객 식별자 · IP · 이메일 모양 훑기(값은 찍지 않고 건수만) 새로 걸린 것 0 · 전체 pytest 209개 통과(`test_perf_kms` 7 · `test_database` 2 포함) · ruff · `npm run build` · 브라우저(항목 · 용어집 396 · 찾기 · 콘솔 오류 없음).
- **남은 것**: 앱에서 항목 쓰고 고치기(지금은 파일을 고친다) · 본문 안의 용어를 눌러 뜻 보기 · 판정 기준 보기 · 고치기(5단계). Mac 서버는 `APP_HOST=0.0.0.0` 이라 같은 망에서 앱이 열린다 — 라이브러리는 그 Mac 의 브라우저에만 주지만 다른 화면은 열린다(`.env` 수정은 사용자 확인 사항).

## 4-51. ⑥ 참고-KMS 를 앱에서 쓰고 고친다 (2026-12-04, Opus 5.5) — 사용자 요청

- **요청**: 4-50 끝의 제안 "앱 안에서 항목을 바로 쓰고 고치는 기능(investhub 의 빠른 추가 같은 것)" 에 사용자 "네, 만들어 줘".
- **서버**(`app/perf_kms.py` 쓰기 절 · `app/routers/perf.py` 쓰기 7개): 항목 만들기 · 고치기 · 지우기, 용어 더하기 · 고치기 · 지우기, SQL 구문 검사. 코드는 서버가 정한다(주제 대문자-NN, 지운 번호는 다시 안 씀). **같은 형식으로 쓴다** — 실제 라이브러리 368건을 읽어 다시 쓰면 264건이 바이트까지 같고 366건이 값이 같다(2건은 `needs:` 줄이 없을 뿐) → 고치지 않고 저장하면 파일을 안 건드린다. 초안 = `status: 초안`(요약 · 기준 · 본문이 비어도 된다). 동시 고침은 `rev`(글의 해시)로 대조 → 409 · `force`. 고치기 · 지우기 전 글은 `library/_지난판/` 에, 쓰기는 임시 파일 → `os.replace`, 잠금 하나. 지우면 가리키던 `related` · 용어 `see` 도 걷는다. 용어 파일은 **줄 단위로** 고친다 — 실제 파일 하나(`inst-space-rac-ops.json`)에 사람이 넣은 빈 줄 묶음이 있어, 통째로 다시 쓰면 사라지는 것을 읽기 전용 왕복 검사로 먼저 찾았다.
- **누가 쓰나**: `KMS_DIR` + loopback + `X-Forwarded-For` 없음 + **Host · Origin 이 localhost** — 그 Mac 의 다른 탭에 열린 아무 사이트가 localhost 로 쓰는 것(CSRF)과 DNS 재바인딩까지 막는다. 색인이 `editable` 로 알려 주고 화면은 그때만 단추를 보인다. 운영 VM 은 폴더가 없어 늘 403.
- **화면**: `KmsEntryEditor`(`e` · 「새 항목」 — 종류별 틀 · 미리보기 · 같이 볼 항목 고르기 · SQL 구문 검사 · 지우기 확인(가리키는 것 몇 개) · ⌘S · 떠나기 전 확인 · 충돌 상자) · `KmsQuickAdd`(`n` — 붙여 넣고 초안으로, 제목 · 종류 어림, 마지막 주제 기억) · `KmsTermEditor`(용어집 안) · 왼쪽 「초안 N」(`&part=drafts`). 주소 `&edit=<코드>|new`.
- **공용 부품 고친 것(범위를 넘었다 — 되돌리기 쉬운 한 파일)**: `SearchableSelect` 의 찾기 칸이 **2026-09-05 부터 어느 화면에도 안 그려졌다** — `searchable?: boolean` 이 Vue Boolean casting 으로 `false` 가 되어 `searchable !== false` 가 늘 거짓. `withDefaults` 로 기본 true. 그래서 이제 NL2SQL 예시 질문 · Vector 예시 질문 · OCI 리소스 「종류」 · styleguide 셀렉트에도(선택지 7개 이상이면) 찾기 칸이 보인다 — 원래 의도다(안 보일 곳은 전부 `:searchable="false"` 로 적혀 있다). 같이: 열면 찾기 칸에 포커스, Enter = 맨 위, Esc = 닫기, 이름에 든 것을 먼저("Enqueue" 를 치면 설명에 Enqueue 가 든 「Wait Statistics」 가 먼저 골라지던 것), 고르면 여는 단추로 포커스를 돌려준다.
- **찾은 함정**(개발노하우 3.4): 빌드의 `vue-tsc --noEmit` 은 아무것도 검사하지 않는다(tsconfig 가 references 뿐) — 빠진 import 가 빌드를 통과해 화면에서 터졌다. `-p tsconfig.app.json` 으로 보면 이번 것 말고 **기존 오류 6건**(Nl2sqlAnswer · AwrUpload · stores/fewshot ×3 · stores/vector — 처음에 5건으로 잘못 셌다) — 고치지 않았다(과제 23). `autofocus` 는 나중에 그려지는 칸에 안 듣는다.
- **확인**: 단위 13(`tests/test_perf_kms_write.py` — 임시 폴더) · 통합 3(떠 있는 서버엔 **거부되는 경우만** — 프록시 · 다른 사이트 · 틀린 글은 400 이고 건수 그대로 · SQL 검사는 SELECT 만) · 브라우저(라이브러리 **복사본**을 띄운 8249 에서: 빠른 추가 → 초안 → 정리해 저장 · 새 항목(틀 · 같이 볼 항목 · 미리보기) · 떠나기 확인 · 디스크에서 바꾼 뒤 저장 → 충돌 → 내 글로(바뀐 글은 지난판에) · 지우기(연결 걷기) · 용어 더하기 · 이름 바꾸기 · 지우기를 키보드만으로 → 용어 파일이 원본과 바이트까지 같아짐) · SQL 구문 검사(실제 DB 0.16초 — 통과 · ORA-00904 · WITH · ALTER 는 건너뜀) · 실제 라이브러리에는 아무것도 쓰지 않았다(`_지난판` 폴더 없음) · 전체 pytest 226개 통과(2분 15초, 건너뛴 것 0) · ruff 통과.
- **남은 것**: 지난판을 화면에서 보고 되돌리기 · 본문 안의 용어를 눌러 뜻 보기 · 판정 기준(5단계) · 빌드 타입 검사 관문(과제 23).

## 4-52. ⑥ 정기 점검 한 벌 — 서버 자원 로그(sar.sh) · EXAchk 결과 읽기, AWR 과 한 화면에 (2026-12-04~05, Opus 5.5) — 사용자 요청 "sar·EXAchk 부터"

- **요청**: 다음 단계(2.진단결과?)를 묻자 사용자 "sar·EXAchk 부터" — 설계 07 §5 의 2단계 "정기 점검의 세 자료가 한 화면에 모인다". 설계 07 §11.
- **서버**: `app/perf_sar.py`(sar.sh 로그 → DB 서버 · 스토리지 서버 화면. 열은 **머리줄 두 줄을 글자 자리로 맞춰** 정하고 — 디스크와 Flash 는 열 이름이 같아 윗줄 제목으로 가른다 — 옛 판의 KB/s · GB · user % 셀 CPU · InfiniBand · 머리줄 오타까지, 5분 칸 · CPU 1% 분포 · 끊긴 시간 빈칸) · `app/perf_exachk.py`(`upload/` JSON 다섯 가지 → 점검 결과 · 항목별 상세, 점검마다 한 줄 · EXAchk 판정 그대로 · 권고 HTML 을 글로) · `app/perf_intake.py` 다시 씀(내용으로 알아보기 · zip 안의 zip 두 겹 · 큰 zip 은 파일 객체로 필요한 항목만 · 브라우저가 거른 이름 `ignored` · `combine` — 개요 = 자료마다의 숫자 줄 → 먼저 볼 패널 → 나머지 → 걸러 낸 것, 그 뒤 자료마다의 화면) · `perf_awrset.awr_part` · 라우터(meta 에 sar · EXAchk 기준, 표본 다섯 가지를 한 번 만들어 둔다, 모르는 표본 400). 합성 표본 `perf_sar_sample.py`(사흘 · 1분 간격 · 수집 실패 줄과 끊긴 시간 포함) · `perf_exachk_sample.py`(점검 30 · 결과 61 — 점검 이름 · 글은 지어 썼다).
- **화면**: 화면 고르기를 자료별로 묶는다(개요 | AWR … | sar.sh … | EXAchk …) · 고를 값이 12개를 넘으면 찾아 고르는 목록 · `text` 패널(상세 출력 · 조치 전문, 줄 그대로) · 개요의 숫자 줄은 칸 6개 · 표본 단추 [정기 점검 한 벌] · 딥링크 `&run=hc|sar|exachk`, `&screen=host|cell|exachk|exachk_item`. AWR 만 넣으면 예전 화면 그대로다.
- **찾은 것**(개발노하우 3.4): ① 값이 **모두 0 인 줄** · CPU 칸 합이 50 이 안 되는 줄 = 그 순간 그 서버의 수집 실패 — 0 으로 그리면 CPU 100% · I/O 0 이 그럴듯하게 나온다 → 빼고 서버마다 줄 수를 적는다 ② EXAchk 대상 종류 HOST 는 **셀에서도** 돈다 — HOST 결과로 서버를 세면 셀이 DB 서버로 들어간다 → 요약의 Cluster Summary 로 ③ 합계(TOT) 줄은 열마다 합 · 평균이 다르다(셀 줄과 대조하는 테스트) ④ EXAchk 를 zip 과 풀어 둔 `upload` 로 같이 넣으면 두 벌 → 같은 때 돈 것은 말없이 하나로 ⑤ 최대값 설명에 표본 간격("5초")을 박아 두었다가 1분 간격 표본에서 틀렸다 → 로그의 간격으로.
- **눈으로 고친 것**: 개요의 숫자 줄이 줄마다 칸 수가 달라 카드가 어긋남 → 6칸 · EXAchk 막대가 반 폭 → 전체 폭 · CRITICAL 과 FAIL 색이 거의 같음 → CRITICAL 을 `cat-6`.
- **확인**: 단위 64(`test_perf_sar` · `test_perf_exachk` · `test_perf_intake`) + 통합 2(`TestPerfBundle` — 표본 다섯 · 올리기는 설정을 따른다) · 전체 pytest 292개 통과 · ruff · `npm run build` · 화면(정기 점검 개요 다크 · EXAchk 두 화면 · sar 만 · EXAchk 만 · AWR 만) · **실제 정기 점검 한 벌(134파일 486MB)을 실제 올리기 길(HTTP)로** → 200 · 화면 10개 · 걸러 낸 것 0. 실제 자료는 로컬에서만 보고, 저장소에는 모양만 남겼다(숫자 · 이름 없음).
- **느린 까닭 — Mac launchd `ProcessType=Background`**: 위 한 벌이 HTTP 로 22.5초(그중 서버 분석 21.2초). 같은 분석을 셸에서 돌리면 3.0초, `taskpolicy -b`(낮은 우선순위)로 돌리면 20.9초 — 상시 구동 등록 파일(`deploy/com.db26ai.server.plist`)의 `ProcessType=Background` 가 CPU 를 아껴 쓰게 한다(2026-04-19 첫 등록부터, 까닭은 적혀 있지 않다). **사용자 승인으로 Standard(기본)로 바꿨다**(`deploy/install-launchd.sh` 로 다시 등록) — 바꾸기 직전 · 직후 연달아 잰 값: HTTP 18.2초 → 3.4초, 서버 분석 17.0초 → 3.0초(세 번 모두 3.0초대).
- **남은 것**: 2단계의 나머지(AWR 리포트의 Exadata 섹션 · 두 구간 비교) · ExaWatcher(표본 필요) · 자료끼리 잇기(같은 시각의 AWR 부하와 서버 CPU, EXAchk 두 번 비교) · 3단계 「2.진단결과」 · 과제 24(매뉴얼 현실화 — ⑥ 마무리 때).

## 4-53. ⑥ AWR 리포트의 Exadata 구역 → 「Exadata」 화면 (2026-12-05, Opus 5.5) — 사용자 요청 "네, Exadata부터"

- **요청**: 다음 일을 묻는 답(2단계의 나머지 — Exadata 섹션 · 두 구간 비교)에 사용자 "네, Exadata부터". 설계 07 §12.
- **서버**: `app/perf_awrexa.py` 새로(리포트 한 장의 Exadata 값 `read_exa` + 화면 `screen_exadata`) — DB 쪽 `cell …` 통계(인스턴스마다)와 리포트 끝 Exadata 구역(셀 전체 — 시간 자리마다 한 장만). `perf_awrset` 은 리포트마다 `exa` 를 붙이고(Exadata 낌새가 있는 리포트만 읽는다) 개요에 "Exadata — 예" 한 줄, 화면 목록 끝에 `exadata`. meta 에 `exa_verified_note`, `AWR_VERIFIED_NOTE` 에 11.2 에서 본 것. 합성 표본 `perf_awr_sample.py` 에 Exadata 구역 · cell 통계 · 오프로드 SQL 표(이야기는 설계 07 §12).
- **화면**: 「Exadata」 — 숫자 줄 + 보기 6개(스마트 스캔 · 읽기(Flash · PMEM) · 셀 I/O · 대기·SQL · 구성 · 이상치) + 「이 화면의 숫자」. 딥링크 `&screen=exadata`, 기능 지도 한 줄. **차트의 빈칸**: `LineChart` 의 `spanGaps` 가 2026-09-05 부터 ⑥ 의 빈칸을 이어 그리고 있었다 → `gaps`(⑥ 만)로 끊고 홀로 있는 값은 점으로. 업로드 카드의 「읽기 기준과 검증 상태」 에 Exadata 줄, csv.zip 의 Exadata 파일 배지 "화면은 다음 단계" → "아직 읽지 않는다", 「앞으로 더해질 것」 에서 Exadata 를 뺐다.
- **찾은 것**(개발노하우 3.4): ① 칸을 `<td…>…</td>` 로 자르면 `<td/>` 가 다음 칸을 삼킨다 — 줄 수는 같아 안 보인다 → 여는 태그로 자르고 HTML 파서와 칸 하나하나 대조(52만 칸, 다른 곳 0) ② 셀 구역은 인스턴스마다의 리포트에 똑같이 찍힌다 — 더하면 두 배 ③ Smart I/O 표의 머리줄이 값 줄보다 짧다 — 이름으로 찾으면 두 칸 밀린 값을 그럴듯하게 읽는다 → 묶음 안의 자리 + `%` 대조 ④ 스마트 스캔이 돌지 않은 리포트(대상만 세고 돌려받은 것 0)를 비율에 넣으면 '줄인 전송 100%' → 뺀다 ⑤ 인터커넥트 바이트만으로 가리면 비 Exadata 에도 화면이 열린다 → 셀만 세는 통계로 ⑥ 11.2 리포트에는 셀 구역이 없고, 기본 읽기의 표 넷(Top 5 · 대기 클래스 · IO Profile · 파라미터)이 빈다.
- **확인**: 단위 22(`tests/test_perf_awrexa.py`) + 화면 목록을 고친 기존 테스트 3개 · 전체 pytest 208 통과 · 106 건너뜀(DB 에 연결되지 않은 상태 — 통합 테스트는 DB 연결을 본다, ⑥ 엔드포인트는 curl 로 확인) · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로, 새 오류 없음) · 화면(표본 AWR · 정기 점검 한 벌의 Exadata 보기 6개 · sar 차트의 끊긴 시간) · **실제 X9M 리포트 114장**(셸에서 세 번: 읽기 1.8초 — 같은 조건에서 Exadata 를 빼면 1.2초) · **실제 정기 점검 한 벌(134파일)을 올리기 길로** HTTP 200 · 4.1초 · 화면 11개 · 11.2.0.3 리포트 5장(셀 구역 없이 DB 쪽만). 실제 값 · 이름은 로컬에서만 봤고 저장소에는 모양만 남겼다.
- **운영 배포**(같은 날): 맥의 공인 IP 가 인프라의 관리자 작업 위치 목록 밖이라 배포 `ssh` 가 `port 22` 시간 초과였고, 맥 앱도 ADB 에 거부당하고 있었다(`DPY-6000 Listener refused` — 같은 목록이 ADB ACL 이다. 위 「확인」 의 106 건너뜀도 이것). 사용자 요청("넣어주고 계속 진행해줘" → 물음에 "SSH + ADB 둘 다")으로 oci-ksh-infra `terraform.tfvars` 의 `ssh_allowed_cidrs` 에 `mac` 한 줄(PR #6, 사용자 "네가 병합해") → Cloud Shell(Chrome) plan 추가 1 · 변경 1 → apply(ADB 17초) → 다시 plan No changes. 배포 `/opt/db26ai/deploy.sh` exit 0 — VM HEAD 8ff0787, health ok · DB 연결, 표본 awr · hc 에 `exadata` 화면(패널 31). 기록 줄(인프라 작업표 06-1)은 문서만인 PR #7 — 병합은 사용자 몫으로 남았다. 절차는 트러블슈팅 §1, 함정은 개발노하우 3.4. 맥이 DB 에 다시 붙은 뒤 전체 pytest 를 다시 돌렸다: **314 통과 · 0 건너뜀**(4-53 때 건너뛴 통합 테스트 106개 포함).
- **남은 것**: 두 구간 비교(2단계의 마지막) · csv.zip 의 `csv/exa/…`(그 모양의 자료가 없다) · awrgrpt · 11.2 표 셋 · 3단계 「2.진단결과」 · 과제 24(매뉴얼 — ⑥ 마무리 때). 이번에 드러난 모자란 자료는 과제 25 의 표에 적었다.

## 4-54. ⑥ 두 구간 비교 — 정상 구간 대 문제 구간 (2026-12-05, Opus 5.5) — 사용자 요청 "두 구간 비교 진행해줘"

- **요청**: 2단계의 마지막 조각. 급한 AWR 분석에서 문제 구간과 정상 구간을 나란히 — 지표별 증감 · 새로 나타난 SQL · 대기 이벤트 · 바뀐 파라미터. 설계 07 §13.
- **서버**: `app/perf_awrcmp.py` 새로 — 비교 재료 `compare_input`(리포트마다의 숫자만, 화면 정의에 실려 브라우저로 간다) · 기본 구간 `default_ranges`(폴더 둘 → 떨어진 묶음 → 부하가 가장 높았던 자리와 지난주 · 전날 같은 시각) · 화면 `screen_compare`(요약 · 두 구간의 자리 · 시간 구성 · 대기 이벤트 · Top SQL · Load Profile · 인스턴스 · 바뀐 파라미터 · 견주기 전에 볼 것). 값은 모두 초당, 시간은 평균 활성 세션. `POST /api/perf/compare`(표본은 이름만 · 넣은 자료의 재료는 `PERF_UPLOAD=on` 일 때만, 64MB · 모양 검사). `perf_awrset` 은 리포트마다 넣은 경로의 폴더를 적고(`folder`) 포그라운드 wait class 표를 읽고(`fgwclass`) 개요 뒤에 `compare`, `perf_intake` 는 경로째 받고 합친 화면에도 재료를 싣는다. 표본 `urgent`(`build_urgent_reports` — 폴더 둘 8장, 이야기는 설계 07 §13).
- **화면**: 「두 구간 비교」 위에 `BundleCompareBar`(정상 · 문제 구간의 시작 ~ 끝 고르기 · 맞바꾸기 · 처음 구간으로 · 겹침 배지 · 처음 구간의 까닭). 폴더째 넣으면 경로가 간다(`relPath`). 업로드 카드에 표본 단추 「급한 AWR 분석(정상 · 문제 구간)」, 딥링크 `&run=urgent&screen=compare`, 기능 지도 한 줄. 「앞으로 더해질 것」 에서 두 구간 비교를 뺐다. 공통 부품 `components/ui/Stat.vue` 에 `size`(md · lg, 기본 lg — 예전과 같다)와 긴 값 줄바꿈을 더했다(SQL ID 숫자 카드가 넘쳤다) — 다른 화면은 그대로.
- **찾은 것**(개발노하우 3.4): ① 브라우저 FormData 는 파일 이름만 보낸다 — 폴더 경로는 세 번째 인자로 ② AWR 의 'Wait Classes by Total Wait Time' 은 백그라운드 대기까지 들어 class 합이 DB Time 을 넘는다(실제 19c 한 벌) — 포그라운드 표로 더하면 거의 맞고, 남는 몇 % 는 리포트도 적는다(Captured Time). 합성 표본은 두 표를 같은 숫자로 찍고 있어 안 보였다 → 표본에 포그라운드 표를 더하고 급한 표본의 전체 표에만 백그라운드 몫. 11g 는 포그라운드 표만 있어 비교의 시간 구성이 이제 채워진다. 「대기」 화면의 쌓은 차트는 아직 전체 표다(설계 07 §13 「아직 안 하는 것」).
- **확인**: 단위 37(`tests/test_perf_awrcmp.py`) + API 2(`test_api_smoke.py`) + 화면 목록을 고친 기존 테스트 3개 · 전체 pytest **353 통과 · 0 건너뜀** · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면(표본 urgent 의 바꾸기 · 처음 구간으로 · 시작 고르기 · 차트 색 · 정기 점검 한 벌의 AWR 묶음 아래 비교 · 좁은 화면) · 하루치 표본 47장의 값이 HEAD 와 같다(새 표만 더해졌다) · **실제 19c 한 벌**(114장 · 57자리 — 재료 447KB · 다시 계산 6~8ms · JSON 왕복 같은 화면 · 리포트 114장 모두 포그라운드 표) · **11.2.0.3 리포트 5장**(포그라운드 표로 시간 구성). 실제 값 · 이름은 로컬에서만 봤고 저장소에는 모양만 남겼다.
- **운영 배포**(같은 날): `/opt/db26ai/deploy.sh` exit 0 — VM HEAD 6a73e43, health ok · DB 연결. VM 안에서: 표본 urgent · hc 에 `compare` 화면과 재료, 표본으로 다시 계산(구간 [0,0] 대 [3,3]) 200 · 패널 28, 재료(`input`)를 보내면 403(운영은 올리기가 꺼져 있다), HTTPS 401(basic_auth — 살아 있다).
- **남은 것**: 실제 급한 사례의 자료(문제 · 정상 구간 AWR — 과제 25 의 표 R14 · R15)로 확인 · csv.zip 의 두 구간 비교 · ~~「대기」 화면의 wait class 차트(전체 표)~~(4-55 에서 바꿨다) · 3단계 「2.진단결과」 · 과제 24(매뉴얼 — ⑥ 마무리 때).

## 4-55. ⑥ 「대기」 화면의 wait class — 포그라운드 표로 (2026-12-05, Opus 5.5) — 사용자 요청 "네, 바꿔 줘"(4-54 끝의 질문에)

- **까닭**: 「대기」 의 wait class 누적 차트 · 합계가 'Wait Classes by Total Wait Time' 표로 쌓고 있었다 — 그 표는 백그라운드 프로세스의 대기까지 들어 실제 19c 한 벌에서 쌓은 높이가 평균 활성 세션을 눈에 띄게 넘었다(안내문은 "쌓은 높이 = 평균 활성 세션"). 11g 는 그 표가 없어 차트가 비었다. 두 구간 비교(4-54)는 이미 포그라운드 표로 바꾼 뒤였다.
- **서버**: `perf_awrset.wait_classes(r)` — 리포트 한 장의 표를 고르는 규칙 하나(포그라운드 → 없으면 전체 표 → 없으면 없음). 「대기」 와 두 구간 비교(`compare_input`)가 같이 쓴다(전에는 비교 안에만 있었다). 차트 = class 마다 시간 ÷ 리포트 길이를 자리마다 더한 값(전 표의 Avg Active Sessions 열 대신). 합계 표 = 포그라운드 시간 · DB Time 대비 % · 한 구간 최대 % + **「백그라운드 포함(초)」 열**(전체 표의 시간 — 두 열의 차이가 백그라운드 몫, 포그라운드 시간이 0 인 class 도 줄로). 포그라운드 표가 없는 리포트는 전체 표로 쌓고, 둘 다 없으면 빼고, 장수를 안내에 적는다. 출처(`src`)도 쓴 표대로. 「AWR_VERIFIED_NOTE」 의 11.2.0.3 문구를 고쳤다(wait class 는 읽는다).
- **표본**: 하루치 표본(47장)의 전체 표에도 백그라운드 몫(System I/O — 트랜잭션 수를 따라간다, 새벽 배치에 조금 더 · Other)을 더했다 — 그 전까지 두 표가 같은 숫자라 새 열이 같은 값만 보였다. 난수를 쓰지 않아 다른 값은 그대로. 급한 표본은 그대로(고정값).
- **문구 정정**: 4-54 에서 "포그라운드 표로 더하면 몇 % 안" 이라 적었는데, 그것은 전체 합의 이야기였다 — 실제 19c 한 벌을 인스턴스 하나 · 리포트 한 장으로 보면 그보다 크게 어긋난 것도 있었다. 화면 안내(대기 · 두 구간 비교) · 개발노하우 · 설계 07 에서 "몇 %" 를 빼고 리포트의 Captured Time 을 가리키게 고쳤다.
- **확인**: 단위 7개 새로(`tests/test_perf_awrset.py` `TestWaitScreen` — 표 고르기 · 표본의 두 표가 갈린다 · 쌓은 높이 = DB Time ÷ 길이(자리마다, 인스턴스마다) · 백그라운드 포함 열 · 포그라운드 표가 없을 때 · 전체 표가 없을 때(11g 모양) · 둘 다 없을 때) · 전체 pytest **360 통과 · 0 건너뜀** · ruff · 화면(표본 hc 의 「대기」 — 차트 · 표 · 안내) · **실제 19c 한 벌**(쌓은 높이 ÷ 평균 활성 세션이 전체 표로 쌓을 때보다 1 에 가깝다, 인스턴스마다 · 열 · 출처) · **11.2.0.3 리포트 5장**(차트가 생겼다, 열 넷 — 전체 표가 없다). 실제 값은 로컬에서만 봤다.
- **운영 배포**(같은 날): `/opt/db26ai/deploy.sh` exit 0 — VM HEAD ef3a188, health ok · DB 연결. VM 안에서: 표본 hc · awr 의 「대기」 차트 출처가 포그라운드 표 · 합계 표에 「백그라운드 포함(초)」 열, 표본으로 다시 계산(urgent, [0,0] 대 [3,3]) 200 · 패널 28, 재료(`input`)는 403, `/api/perf/meta` 의 11.2.0.3 문구가 바뀌었다, HTTPS 401(살아 있다).
- **남은 것**: 3단계 「2.진단결과」 · 실제 급한 사례의 자료(과제 25 의 R14 · R15) · 과제 24(매뉴얼 — ⑥ 마무리 때).

## 4-56. ⑥ 「2.진단결과」 — 규칙이 판정하고 사람이 정한다 (2026-12-05, Opus 5.5) — 사용자 요청 "네, 시작해"(4-55 끝의 질문에)

- **요청**: 설계 07 §5 의 3단계 — 규칙 · 기준값 · 채택/기각/직접 추가 · EXAchk 항목 고르기. 1.분석에 넣은 자료를 프로그램이 규칙으로 판정하고 사람이 확정한다(LLM 을 거치지 않는다). 설계 07 §14.
- **서버**: `app/perf_rules.py` 새로(~1,000줄). **기준은 데이터**(`CRITERIA` — 규칙마다 잰 것 · 단위 · 선(`Line`: 주의/문제 · 값 · 출처 · 검증 상태) · 기준 버전 · 필요한 자료) — 「검증됨」 은 Oracle 문서의 선 둘(평균 활성 세션 대 CPU · 리두 로그 전환은 20분에 한 번 이하)과 EXAchk 자신의 판정뿐이고 나머지는 일반 지식(미검증). 정기 점검 = `run_rules`(영역 9개 — 맞지 않는 규칙(인스턴스 하나면 RAC, Exadata 가 아니면 셀 · Exadata)은 빼고, 자료가 없으면 「판정하지 못함」 과 까닭). 값은 **가장 바쁜 1시간**(sar 의 5분 칸 · 1시간보다 짧은 AWR 리포트를 시계 시간으로 모아)과 「주의 선을 넘은 시간 n / 전체」. 급한 분석 = `narrow`(두 구간 비교의 재료로 부하와 시간 구성 → 대기 이벤트 → SQL → 바뀐 설정 — 부하가 1.2배 아래면 아래 단계는 「주의」 까지, 늘어난 양이 작으면 나누지 않는다). EXAchk 고르기 = `exachk_picks`(CRITICAL · FAIL · WARNING — 처음 고른 것 · 중요도는 제안). 묶어서 `view.findings`(csv.zip 에는 없다). 같이 바꾼 것: `perf_awrset` 이 Thread Activity Stats(리두 로그 전환)를 읽고 「부하」 에 「로그 전환 — 시간당」 차트(`_WANTED` 17종) · `perf_awrexa` 의 `exa_stat` · `no_smart_scan` 을 화면과 규칙이 같이 쓴다 · `perf_exachk` 가 점검마다의 줄(`checks`)을 넘긴다 · `perf_intake` 의 합친 길은 넣은 자료 전부로 한 번 만든다 · `POST /api/perf/compare` 가 같은 구간의 좁히기(`narrow`)도 돌려준다 · 표본에 Thread Activity 표 · 두 구간의 까닭 문구에서 폴더 이름 뒤 조사를 뺐다.
- **화면**: 서브탭 「2.진단결과」(`/perf?sub=findings`) — `PerfFindings.vue` + `pages/perf/findings/`(`FindingRow` · `FindingAdd` · `ExachkPicks`) · `lib/perfFindings.ts` · `stores/perfFindings.ts`. 1.분석과 같은 자료 탭을 쓴다. 나눔 셋(`&part=rules|narrow|exachk` — 없으면 서버가 고른 것: 두 구간이 폴더 둘 · 떨어진 묶음이면 좁히기). 규칙 전부 = 영역별 묶음 + 거르기(전부 · 문제·주의 · 양호 · 판정하지 못함 · 채택한 것 · 정하지 않은 것), 한 줄 = 판정 · 제목 · 기준 한 줄 · 채택/기각, 펼치면 근거(숫자 · 표) · 권고 · 기준(선마다 출처 · 검증 상태) · 「1.분석에서 보기」. 직접 추가 · 고치기 · 지우기, 정한 것 지우기. 좁히기 = 단계마다 카드(찾은 것이 없는 단계도 "없음"), 구간은 1.분석 › 두 구간 비교에서 바꾼다. EXAchk 고르기 = 고르기 · 중요도(상 · 중 · 하) · 서비스 중 조치. 사람이 정한 것은 이 브라우저(localStorage `db26ai.perf.findings` — 자료의 지문마다 20벌, 좁히기는 구간마다)에만 남는다. 「1.분석에서 보기」 = `perfBundle.show()` 가 그 화면의 고르기(SQL · Exadata 보기 · 점검 항목)를 맞춰 두고 주소를 넘긴다 — `BundleView` 가 `focus` 를 감시한다(KeepAlive). 딥링크 `&run=1|hc|urgent|awr|sar|exachk`, 기능 지도 3줄, `PERF_TABS` 의 findings 를 동작으로.
- **찾은 것**(개발노하우 3.4): ① "늘어난 것 중 몫" 은 분모가 작으면 무엇이든 크다 — 정기 점검 한 벌의 피크 비교(부하 1.10배)에서 대기 · SQL 이 「문제」 로 줄줄이 나왔다 → 부하 판정이 아래 단계를 묶는다 ② 피크 하나로 판정하면 한 번 튄 것과 늘 넘는 것이 같은 「주의」 다 — 실제 한 벌에서 로그온 · 하드 파스가 수집 기간 내내 넘었다 → 넘은 시간 n / 전체를 같이 싣는다 ③ 사람이 지은 이름 뒤의 조사가 틀렸다(「정상구간_1117」 를) → 이름 앞에 꾸밈말을 둔다 ④ 실제 자료 검증 스크립트에서 제너레이터 안의 `with open` 이 넘기기 전에 닫혔다.
- **확인**: 단위 23(`tests/test_perf_rules.py` — 기준 · 모양 · 자료 없음 · 맞지 않는 규칙 · 표본 이야기 · 좁히기 · 시간 묶기) + API(`test_api_smoke.py` — hc 의 findings · compare 의 narrow · urgent 의 suggest · 왕복) + 고친 기존 테스트(두 구간의 까닭 문구) · 전체 pytest **383 통과 · 0 건너뜀** · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면(채택 · 기각이 새로 고침 뒤 돌아온다 · 직접 추가(빈 제목 오류 · ⌘Enter) · 고치기 · 지우기 · 좁히기 4단계와 구간 바꾸기(정한 것은 구간마다) · EXAchk 고르기 · 「1.분석에서 보기」 의 고르기(Exadata 이상치 · EXAchk 두 번째 항목) · 뒤로 가기 · 빈 화면 · csv 안내 · 밝은 테마). 표본: 정기 점검 한 벌 규칙 23개(문제 2 · 주의 6 · 양호 15), 급한 분석 — 부하 1.71배 → User I/O 83% → cell multiblock physical read 78%(정상 구간에 없었다) → 주문 조회 SQL 건당 ×18.7 → 파라미터 1개. **실제 19c 2노드 RAC 정기 점검 한 벌**(2,608파일 4.0초) — 그 한 벌의 결과 보고서가 짚은 것을 규칙이 모두 짚었고 늘 넘는 로그온 · 하드 파스를 더 짚었다, AWR 만 넣으면 1.9초 · sar · EXAchk 쪽 6개가 「판정하지 못함」. 실제 값은 로컬에서만 봤고 저장소에는 모양만 남겼다.
- **운영 배포**(같은 날): `/opt/db26ai/deploy.sh` exit 0 — VM HEAD 29d28d5, health ok · DB 연결. VM 안에서: 표본마다 진단결과가 실린다(hc 규칙 23 — 문제 2 · 주의 6 · 양호 15, 좁히기 4단계 · EXAchk 항목 9 / urgent 는 좁히기를 먼저 연다 / csv 는 없음), 표본으로 다시 계산(urgent, [0,0] 대 [3,3]) 200 · 좁히기 같이, 재료(`input`)는 403(운영은 올리기가 꺼져 있다), 화면 셸 200, HTTPS 401(basic_auth — 살아 있다).
- **남은 것**: 4단계 「3.보고서」(채택한 진단결과 → 보고서) · 5단계(판정 기준 보기 · 고치기 · 권고를 참고-KMS 로) · 다른 사이트 자료로 기준 맞추기 · 판정하지 않는 것(csv.zip · 옛 sar.sh 판의 스왑 · 실사용률 · 모델 대비로만 적힌 셀 I/O · OS Statistics 의 VM_IN/OUT · 세그먼트별 물리 읽기) · 과제 24(매뉴얼 — ⑥ 마무리 때). 모자란 자료는 과제 25 의 표에 적었다.

## 4-57. ⑥ 「3.보고서」 — 보고서 초안 (2026-12-06, Opus 5.5) — 사용자 요청 "네, 시작해"(4-56 끝의 질문에)

- **요청**: 설계 07 §5 의 4단계 — 정기 점검 결과서 · 급한 분석 보고(md · html), 별칭 치환, (선택) 문장 다듬기. 자료 → 보고서 초안이 끝까지 된다. 설계 07 §15.
- **서버**: `app/perf_report.py` 새로(~1,250줄) + `POST /api/perf/report`(`?format=zip`). 화면 정의(+ `findings`)와 사람이 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기 · 보고서 설정)으로 Markdown · HTML 하나(스크립트 없음, 차트는 SVG 글자 그대로) · 차트 SVG. 틀 둘 = 정기 점검 결과서(요약 → 점검 개요 → 시스템 자원 → DB 관점 → EXAchk → 진단결과 정리와 권고 → 부록 A~D) · 급한 분석 보고(요약 → 분석 구간 → 원인 좁히기 4단계 → 그 밖의 진단결과 → 권고 → 부록) — 틀은 받은 결과서 2건 · 진단 보고 1건의 **목차만**(글 · 수치 · 이름은 옮기지 않았다, `TEMPLATE_BASIS` 미검증). 패널은 `key` 로 찾는다 — 읽는 쪽(`perf_bundle` · `perf_sar` · `perf_awrset` · `perf_awrexa` · `perf_awrcmp` · `perf_exachk`)이 패널에 `key` 를, 화면 정의에 `meta.names`(바꿀 이름)를 단다. `perf_intake` 의 `meta.parts` 가 자료마다의 기간을 싣는다(점검 기간 = 합친 것). 차트: 빈칸에서 끊긴 선 · 홀로 있는 값은 점 · 계열 6개 넘으면 접기 · 시간 눈금은 하루를 나누는 간격 · 대기 색 = 토큰 · 같은 이름은 같은 색. 이름 바꾸기(`Aliaser`): 읽는 쪽이 모은 이름은 영문 · 숫자에 붙지 않은 자리만, 사람이 더한 말은 붙어 있어도, FQDN 은 짧은 이름과 같은 별칭, 그 도메인은 「도메인N」, Oracle 이 붙인 +ASM 은 그대로 — 바꾼 뒤 남은 이름을 다시 센다(`leftover`). SQL 글 · 모듈은 기본으로 뺀다. 권고는 화면 낱말을 걷는다. 좁히기가 없는 자료로 급한 분석 보고를 달라면 정기 점검으로.
- **화면**: 서브탭 「3.보고서」(`/perf?sub=report`) — `PerfReport.vue` + `lib/perfReport.ts`, 설정은 `stores/perfFindings` 의 `report`(자료의 지문마다 — 2.진단결과와 같은 자리). 왼쪽 = 종류 · 담을 것(채택한 것만 / 정하지 않은 문제 · 주의도 — 「확인 전」) · 제목 · 작성일 · 메모(급한 분석은 증상) · SQL 글 · 이름 바꾸기(이름표 — 별칭 고치기 · 나온 곳 수, 더 바꿀 말, 남은 이름 경고). 오른쪽 = 미리 보기(`srcdoc` 틀 — sandbox, `<base href="about:srcdoc">` 로 목차 링크가 틀 안에서) · HTML 내려받기 · Markdown + 차트(zip) · Markdown 복사 · 인쇄 · PDF · 다시 만들기. 설정을 바꾸면 잠깐 뒤 다시 만들고(한 번에 하나) 내보내기는 다시 만든 것을 기다린다(`fresh`). 2.진단결과 머리에서 「3.보고서」 로 잇는다. 딥링크 `&run=1|hc|urgent|awr|sar|exachk`, 기능 지도 1줄, `PERF_TABS` 의 report 를 동작으로.
- **찾은 것**(개발노하우 3.4): ① **실제 EXAchk 요약의 서버 목록은 「호스트 : 장비 모델」** — 표본에 `호스트 : 호스트-ilom` 으로 지어 넣어 뒤를 관리 이름으로 모았더니 실제 자료에서 모델(`X8-2` 꼴)이 「관리1」 로 바뀌었고, `STORAGE_CELL` 점검의 노드에 DB 서버 · `Cluster Wide` 가 섞여 와 DB 서버가 「셀4 · 셀5」 가 됐다 → 셀은 요약으로, 모델 꼴은 이름에서 뺀다(`_names`), 표본도 실제 모양으로. 별칭이 이름을 가리기는 했으니 "남은 이름 0" 으로는 안 잡혔다 ② Vue 가 다시 그릴 때 `value` 를 되돌려 `@change` 에서만 담는 칸의 글자가 지워졌다 ③ 설정을 바꾸자마자 내려받으면 옛 보고서가 나갔다 ④ `srcdoc` 틀의 `#` 링크가 앱 주소로 갔다 ⑤ 화면의 「채택 15건」 이 보고서의 8건과 달랐다(정기 점검에서 좁히기까지 셌다) ⑥ 점검 기간이 AWR 의 기간이었다 ⑦ API 명세서 생성기는 docstring 첫 줄만 옮긴다 — 4-56 때 명세서에 손으로 더한 두 줄이 사라져 첫 줄로 옮겼다.
- **확인**: 단위 44(`tests/test_perf_report.py`) + EXAchk 이름 1(`test_perf_exachk.py`) + API 5(`test_api_smoke.py` `TestPerfReport`) · 전체 pytest **433 통과 · 0 건너뜀** · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면 정의를 비튼 2,000가지로 예상 밖 예외 0 · 화면(표본 둘로 미리 보기 · 담을 것 · 건수 · 목차 · 별칭 켜기/끄기/고치기 · 바꿀 말 · SQL 글 · 내려받기 셋 · 인쇄 · 1.분석에서 구간을 바꾸면 따라옴 · 어두운 화면). 실제 인쇄 창 · Safari 클립보드는 못 봤다. **실제 정기 점검 한 벌**(2,609파일 · 화면 정의 3.8초 → 보고서 26ms · HTML 265KB · 차트 12개): 별칭을 켜면 자료에서 따로 모은 이름 13개 중 남은 것 0 · 앱 경고 0 · 도메인 0(끄면 8개가 보인다), 정기 점검 · 급한 분석 × SQL 글 넣기 · 빼기 모두. 실제 값은 로컬에서만 봤고 저장소에는 모양만 남겼다.
- **운영 배포**(같은 날): `/opt/db26ai/deploy.sh` exit 0 — VM HEAD 225e762, health ok · DB 연결. VM 안에서: 표본 보고서 hc 200(진단결과 8 · 차트 12 · EXAchk 4 · 남은 이름 0, HTML 215KB) · urgent 200(진단결과 10 · 차트 2) · zip 200(`application/zip`) · 넣은 자료(`view`)는 403(올리기가 꺼져 있다) · csv 400 · 화면 셸 200 · HTTPS 401(basic_auth). 그 응답에서 **급한 분석 보고의 건수에 「판정하지 못함 6」** 이 실려 화면이 없는 부록을 가리키는 것을 보고 고쳐(9805d97 — 정기 점검 결과서에서만 센다) 다시 배포했다 — VM HEAD 9805d97, urgent 의 na 0.
- **남은 것**: 문장 다듬기(LLM, 선택 — 원칙 3: 채택한 진단결과의 글만, 별칭으로 바꾼 뒤) · 고객사 양식(표지 · 머리글 · 로고) · Word · PowerPoint 로 내기 · 5단계(판정 기준 보기 · 고치기 · 권고를 참고-KMS 로) · 과제 24(매뉴얼 — ⑥ 마무리 때) · 과제 25(모자란 자료 — 이번에 R06 · R14 줄을 고쳤다).

## 4-58. ⑥ 5단계 — 판정 기준을 참고-KMS 에서 보고 고친다 (2026-12-06, Opus 5.5) — 사용자 요청 "네, 시작해"(4-57 끝의 질문에)

- **요청**: 설계 07 §5 의 5단계 — 2.진단결과가 쓰는 판정 기준을 「참고-KMS」 에서 보고 고친다. 받은 자료(보고서 · 장표)에서 온 선은 저장소 밖 콘텐츠 폴더에만 두고 규칙이 그것을 읽는다. 진단결과에서 참고-KMS 항목으로 잇는다. 설계 07 §16.
- **서버**: `app/perf_criteria.py` 새로(~550줄) — 콘텐츠 폴더의 `library/판정기준.json`(rules: 규칙마다 lines · basis · memo · see · advice · report_advice / refs: 적용하지 않은 기준)을 검사하고(한 번에 전부 — 값을 바꾸면 출처도, EXAchk 는 못 바꾼다, see 는 있는 항목만) 코드의 기본에 덮어쓴 **기준 한 벌**(`Criteria`)을 만든다. `perf_rules` 는 `CRITERIA[…]` 를 바로 읽던 26곳을 `crit(규칙)`(요청마다 `use_criteria`)으로 바꾸고, 선마다 어디서 온 기준(`origin`), 항목마다 같이 볼 참고-KMS(`kms` — see + 제목이 이름과 같은 항목)를 싣는다. 선이 코드에 없는 규칙 「스마트 스캔 대기」 를 더했다(참고-KMS 에 선이 있을 때만 낸다). 라우터 `GET /api/perf/criteria` · `PUT …/criteria/rule/{rule}` · `PUT …/criteria/refs`(쓰기는 KMS 쓰기와 같은 조건 · 판 대조 409 · `_지난판/_판정기준`). 판정 · 좁히기 · 보고서는 이 컴퓨터에서 온 요청이면 참고-KMS 의 기준으로(운영 VM 은 늘 코드의 기준), 표본은 (종류, 기준의 판)마다 한 번 만들어 둔다. 보고서는 바꾼 보고서 권고를 쓰고, 부록에 `출처 (어디서 온 기준 · 검증 상태)` · 바꾼 기준의 「＊」, 메모는 싣지 않는다.
- **화면**: 참고-KMS 왼쪽 「판정 기준」(`&part=criteria&crit=<규칙>`) — `KmsCriteria`(영역마다 규칙 · 선 · 출처 · 거르기 · 위 찾기 칸으로 거르기 · 적용하지 않은 기준) · `KmsCriteriaEditor`(이 Mac 에서만 — 선 표 · 기준 버전 · 메모 · 같이 볼 항목 · 권고 둘 · 「코드의 기본으로」 · 409 → 지금 기준 불러오기 / 내 것으로 저장). 라이브러리가 없는 서버(운영)도 코드의 기준을 읽기로 보인다. 2.진단결과의 항목에 같이 볼 참고-KMS · 「판정 기준 보기」 · 바꾼 기준 표시와 메모, 기준이 바뀌면 2.진단결과 · 3.보고서 위에 「판정 기준이 바뀌었습니다 — 같은 자료로 다시 판정」(`CriteriaStale` · `perfBundle.rejudge` — 넣은 자료는 브라우저가 들고 있는 파일을 다시 보낸다, 사람이 정한 것은 그대로). 「0.수집-가이드」 의 수집 스크립트 내려받기는 만들지 않기로 했다(§16). 기능 레지스트리(⌘K · 매뉴얼)에 「참고-KMS — 판정 기준」(`/perf?sub=kms&part=criteria`).
- **콘텐츠**(저장소 밖): 실제 콘텐츠 폴더에 `판정기준.json` 을 처음 만들었다 — 규칙 29개 모두에 같이 볼 항목, 선을 바꾼 규칙 1(스마트 스캔 대기 — 받은 진단 보고서의 선, 미검증), 적용하지 않은 기준 8(까닭과 함께). 형식은 그 폴더의 `_형식.md` 7절. 값은 그 파일에만 있다.
- **찾은 것**(개발노하우 3.4): ① 사람이 지은 이름 뒤에 조사를 박는 문구가 알림 · 확인 창 · 검사 메시지에서 다시 다섯 번 나왔다(「… 대기 의」 · 「CPU 을」 · 「출처을」 · 「메모은」 …) → 이름은 대시 뒤로. ⑥ 전체를 정규식으로 훑자(개발노하우 3.4 의 grep) 진단결과 제목(호스트 · 셀 · SQL ID · 대기 이벤트 뒤의 이 · 가 · 로 — 제목은 보고서까지 간다) · KMS 편집기 알림과 확인 창 · 수집 스크립트 버전 경고에 15곳이 더 있어 같이 고쳤다(5단계 범위 밖 — 따로 커밋). ② `crit = CRITERIA[…]` 를 기계적으로 `crit(…)` 로 바꾸자 `crit = crit(…)` 이 되어 그 함수에서만 `UnboundLocalError` — 함수 이름을 들일 때 같은 이름의 지역 변수부터 찾는다(BSD sed 에 낱말 경계 `\b` 가 없어 perl 로). ③ 같은 ADB 에 앱 서버를 하나 더 띄우면 ONNX 예열이 겹쳐 ORA-04036(PGA 한도) — 두 번째 서버는 예열 일부가 실패한 채 돈다. 그리고 `.py` 를 저장해 8247 이 다시 뜬 직후(예열 43초) 전체 pytest 의 RAG 1건이 떨어졌다(단독 재실행 통과). ④ 「적용하지 않은 기준」 지우기에서 409 가 나면 「내 것으로 저장」 이 지우기가 아니라 빈 저장을 보냈고, 다른 오류는 편집 칸이 닫혀 있어 보이지 않았다 → 마지막에 보낸 것을 들고 있다가 그대로 다시 보낸다(「그래도 지우기」).
- **확인**: `tests/test_perf_criteria.py` 12 + `test_perf_rules.py` 보강 · 전체 pytest **445 통과**(첫 실행은 `.py` 저장 직후라 RAG 1건 실패 → 단독 재실행 통과, 예열이 끝난 뒤 다시 돌린 전체는 445 모두 통과) · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면(라이브러리 복사본을 쓰는 두 번째 서버로 — 실제 라이브러리에는 쓰지 않았다: 목록 · 거르기 · 찾기 · 판정 기준 보기 · 고치기와 400 · 저장 · 다시 판정(문제 → 주의) · 스마트 스캔 대기의 판정과 같이 볼 항목 · 보고서의 ＊ · 적용하지 않은 기준 더하기 · 고치기 · 지우기 · 409 → 내 것으로 저장 · 그래도 지우기 · 코드의 기본으로 · 라이브러리 없는 서버(읽기만 · 쓰기 403)). 실제 콘텐츠 폴더(숫자만): 검사 어긋난 것 0 · 떠 있는 서버로 표본을 판정하면 정기 점검 24 · 좁히기 6 모두에 같이 볼 항목.
- **운영 배포**(2026-12-06): `09c7064`(5단계) · `6623103`(이름 뒤 조사 15곳) 푸시 → VM `deploy.sh` → HEAD 6623103, health 정상. VM 안에서 확인: 판정 기준 = 코드의 기준 읽기만(연결 안 됨 · 쓰기 불가 · 규칙 29 · 적용하지 않은 기준 0 · 어긋난 것 0), 표본 판정의 `findings.criteria` = `{rev: '', kms: false, changed: []}` · 스마트 스캔 대기 항목 없음 · 같이 볼 참고-KMS 없음(라이브러리가 없다), 고친 제목이 나온다, 쓰기 PUT 둘 403(`X-Forwarded-For` 를 붙인 모양도 403), 밖에서 HTTPS 401.
- **남은 것**: 다른 사이트 자료로 기준 맞추기 · 「그 시스템의 평소 값」 을 자료에서 뽑기 · 적용하지 않은 기준을 규칙으로 · 지난판 되돌리기 화면 · 과제 24(매뉴얼 — ⑥ 마무리) · 과제 25(모자란 자료).

## 4-59. ⑥ 사용 설명서 다섯 편 + 매뉴얼 화면 — 과제 24 의 ⑥ 몫 (2026-12-06, Opus 5.5) — 사용자 요청 "매뉴얼을 친절하고 쉽게 잘 만들어줘야 내가 잘 사용할 것 같다 … 시작해줘"

- **요청**: 화면 확인을 지켜본 사용자가 "내가 잘 사용할 수 있을까" — 친절하고 쉬운 매뉴얼. 같이 물은 것: 테스트에 쓴 자료가 지어낸 것인가(답: 표본은 `app/perf_*sample.py` 의 지어낸 자료, 실제 정기 점검 한 벌은 숫자 · 비율만 찍는 스크립트로만 읽었다, 설명서 그림은 캡처 전용 서버의 표본 화면).
- **문서**(`docs/guides/05~09`): 일의 순서대로 — ① 처음 시작(표본으로 10분 한 바퀴) · ② 정기 점검(자료 요청 → 넣기 → 진단결과 → 결과서) · ③ 급한 AWR 분석 · ④ 참고-KMS · 판정 기준 · ⑤ 이럴 땐 · 말 풀이. **그림 31장**(`docs/guides/img/perf/*.webp`, 1.97MB) — 보라색 번호가 글의 번호와 맞는다. 그림은 캡처 전용 서버(8249 — DB 없음 · 라이브러리는 저장소 안 표본 · 판정 기준은 「예시」 로 지어낸 파일)에서 CDP 로 찍었다 — 실제 라이브러리의 글 · 받은 자료에서 온 선이 그림에 없다(찍는 스크립트는 세션 작업 폴더). 글의 사실은 코드로 대조했다(채택 · 기각을 다시 누르면 취소 · 직접 추가는 채택으로 시작 · 넣은 자료는 탭 메모리에만 · 보고서 종류마다 담는 것 — `build_report` 등).
- **화면**: 매뉴얼 뷰어(`DocViewer` · `lib/guideDoc.ts` · `ManualDocs`) — 그림 `/guide-img`(main.py, `docs/guides/img` 그대로) · 누르면 크게(Esc) · 문서끼리 링크는 같은 화면의 다른 문서로(목록의 `file` = 파일 번호) · 제목 앵커(GitHub 규칙, `?doc=key#제목`) · 글 속 `/perf?…` 링크는 그 화면으로(표본까지 열린다). ⑥ 머리의 **「사용 설명서」** — 서브탭(과 kind · screen · part)마다 그 대목(`lib/perf.ts` 의 `PERF_HELP`). 기능 지도에 「사용 설명서 — 그림으로 따라 하기」. 01 사용자 가이드의 ⑥ 절 머리에 다섯 편 안내, 낡은 줄 고침(「판정 기준 고치기는 준비 중」 셋 · 「아직 없는 것: 판정 · 보고서」 · 11.2 의 대기 클래스), 실제 자료의 크기 · 속도 문구를 걷고 메뉴 그림에 AI Agent. 「현재 상태 · 계획」 의 FEATURES 는 「옛 기능 설명서」 로.
- **찾은 것**(개발노하우 3.4): ① CDP `captureBeyondViewport: true` 는 뷰포트를 키워 차트가 다시 그려지는 도중을 찍는다, `clip` 은 문서 좌표 — 스크롤하며 조각으로 찍어 잇는다. ② 크기를 모르는 그림 위의 제목으로 스크롤하면 그림이 늦게 들어오며 제목을 밀어낸다(2,200px) — 서버가 그림 크기를 실어 보내 자리를 미리 잡는다(webp · png 머리만, Pillow 없이 — 31장 모두 PIL 과 같은 값).
- **확인**: `tests/test_guide_docs.py` 13(그림 · 문서 · 제목 · 앱 화면 · ⑥ 단추의 앵커 — 일부러 틀린 링크 6개를 넣은 문서로 6개 다 잡는 것도 봤다) · `test_api_smoke.py` `TestGuideDocs` 3(파일 번호 · 그림 크기 · 서빙 · 경로 탈출 404) · 전체 pytest 458 통과(+ 위 3) · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면(8249: 단추 → 서브탭 넷 + 안쪽 나눔의 그 제목이 화면 맨 위 · 문서 링크 → 다른 문서의 제목 · 앱 링크 → 표본 열림 · 그림 크게 · Esc · 콘솔 오류 없음 — 503 은 DB 없는 서버라). 새 문서에 실제 판정 기준의 값 · 주소 · 실제 이름이 없는 것을 스크립트로 봤다(숫자는 찍지 않고 건수만).
- **운영 배포**(같은 날, ad8853e + 3eb1b1f): `/opt/db26ai/deploy.sh` — VM 커밋 3eb1b1f · health OK · `/guide-img/perf/start-tabs.webp` 200 `image/webp` · `/guide-img/%2e%2e/…` 404 · 설명서 다섯 편(파일 번호 05~09, 모두 있음) · 급한 분석 설명서의 그림 크기 7장 · 바깥 HTTPS 401(basic_auth). 그림은 저장소에 있어 VM 에 따로 옮길 것이 없다(`docs/slides` 와 다르다).
- **남은 것**: 과제 24 의 나머지 — 다른 탭(①~⑤ · ⑦)의 사용자 가이드 절을 지금 화면과 한 줄씩 대조하기(이번에는 날짜 · 탭 수 · 메뉴 이름만 맞췄다 — 2026-12-07 사용자 요청으로 따로 세션에서 진행 → **4-60 에서 끝**). 쓰기 편하게 고칠 것(제안만 — 사용자 판단): ~~자료를 넣은 뒤에도 「자료 넣기」 카드가 위를 차지한다~~(아래 12-07) · 새로 고치면 넣은 자료가 사라진다(정한 것은 남는다 — 브라우저에 자료를 남기면 고객 자료가 브라우저 저장소에 남는다, 사용자 판단) · ~~화면마다 글이 많다~~(아래 12-07 두 번째). 과제 25(모자란 자료).
- **이어서 2026-12-07 — 「자료 넣기」 카드 접기**(사용자 요청 "접는 것 부터 고쳐주고"): 1.분석에 자료가 들어오면 카드가 한 줄(「자료 넣기 · 넣은 자료 n벌 · 다른 자료 넣기」)로 접힌다(`BundleUpload.vue`). 「다른 자료 넣기」 로 펼치면 오른쪽 위에 「접기」, 새 자료가 들어오면 다시 접히고, 탭을 다 닫으면 펼쳐진다. 접힌 줄에도 끌어다 놓을 수 있다(자료 올리기가 켜진 곳만 — 운영에서는 놓아도 받지 않는다). 확인(8247): 표본 → 접힘 · 펼침 → 다른 표본 → 다시 접힘(2벌) · 「접기」(655px → 53px) · 탭을 다 닫으면 펼쳐짐 · 접힌 줄에 지어낸 sar.sh 로그를 합성 끌어 놓기 → 놓는 동안 강조 · 새 탭(git 이 무시하는 `docs/slides/` 에 잠깐 두고 지웠다). 설명서: 05 「화면 읽기」 그림을 접힌 줄부터 다시 찍고(그림 전용 서버 8249) 번호 하나 더함 · 06 2단계에 「다른 자료 넣기」(나중에 받은 것을 더 넣으면 새 탭 — 한 화면에 모으려면 전부 다시) · 09 두 곳. 커밋 01704ef, 같은 날 운영 배포(VM 커밋 01704ef · health OK · 새 번들에 「다른 자료 넣기」 · 자료 올리기 꺼짐 그대로 · 새 그림 200).
- **이어서 2026-12-07 — 화면 글 줄이기**(사용자 요청 "화면 글 줄이는것도 진행해줘"): 쓰는 법 · 까닭 · 주의는 사용 설명서로 옮기고, 화면에는 그 단추가 무엇인지와 믿음 · 안전에 닿는 말(표본 표시 · 자료 올리기 꺼짐 · 기준의 출처와 검증 상태 · 이 브라우저에만 남는다)만 둔다 — 규칙은 CLAUDE.md 의 `PERF_TABS` 줄과 설계 07 머리. 서브탭 머리 설명을 한 줄씩 짧게(`lib/perf.ts`), 만든 서브탭 아래에 붙이던 「앞으로 더해질 것」 을 뺐다(→ 설명서 ⑤ 「앞으로 무엇이 더해지나요」 — `PerfPlanned` 는 아직 없는 서브탭(SQL튜닝)에만). 0.수집-가이드는 받을 것의 까닭을 「까닭 보기」 를 눌렀을 때만(안내문은 그대로), 1.분석의 자료 넣기 카드는 글을 줄이고 「읽기 기준과 검증 상태」 를 접어 둔 한 줄로, 2.진단결과 · 3.보고서 · 판정 기준 · 참고-KMS 는 되풀이하던 안내를 한 줄로(좁히기의 값 계산은 설명서 ③ 4단계로). 서버가 패널에 붙여 보내는 설명은 손대지 않았다.
  - 화면의 설명 글 글자 수(8249 표본 — 20자가 넘는 한글 줄, 표 · 코드 · 단추 · 입력 칸은 빼고 셌다): 수집-가이드 정기 점검 1,333 → 758 · 급한 분석 1,095 → 599 · 2.진단결과 494 → 180 · EXAchk 고르기 629 → 255 · 3.보고서 890 → 433 · 판정 기준 469 → 223 · 참고-KMS 223 → 145 · SQL튜닝 317 → 287 · 1.분석(정기 점검 한 벌) 1,367 → 1,032 — 1.분석에 남은 것은 대부분 서버가 패널에 붙이는 설명이다.
  - 설명서: 그림 12장을 다시 찍고(8249) · 06 1단계에 「까닭 보기」 · 07 4단계에 「값은 초당 · 인스턴스 합」 · 09 에 「앞으로 무엇이 더해지나요」. **별칭 설명을 바로잡았다** — 05 · 06 의 글이 화면 · 설계(기본 켜짐, 끄면 실제 이름 그대로 — 그 고객에게 내는 판)와 어긋나 있었다.
  - 찾은 것: `tests/test_api_smoke.py` 에 `TestGuideDocs` 가 둘 — 4-59 커밋(ad8853e)이 만든 뒤의 것이 2026-09-04 의 화이트리스트 검사(경로 탈출 → 404 다섯)를 덮어 하루 동안 돌지 않았다 → 뒤의 것을 `TestGuideDocViewer` 로(55682a0, 개발노하우 3.4 — 잡는 것은 ruff F811 뿐).
  - 확인: `test_guide_docs.py` + `TestGuideDocs` + `TestGuideDocViewer` 21 통과 · 전체 pytest · ruff · `npm run build` · `vue-tsc -p tsconfig.app.json`(기존 6건 그대로) · 화면(8249 — 서브탭 여섯의 머리 · 「까닭 보기」 열고 닫기 · 자료 올리기가 꺼진 서버의 글 · 「읽기 기준과 검증 상태」 펼치기). 커밋 25b4839, 같은 날 운영 배포(VM 25b4839 · 새 번들에 「까닭 보기」 와 자료 올리기 꺼짐 글 · 「앞으로 더해질 것」 없음 · 다시 찍은 그림 200 · 설명서 ⑤ 에 새 절 · 자료 올리기 꺼짐 그대로).
  - 남은 쓰기 편하게 고칠 것: 새로 고치면 넣은 자료가 사라진다(사용자 판단 — 위).

## 4-60. 사용자 가이드 ①~⑤ · ⑦ 절을 지금 화면과 대조 — 과제 24 끝 (2026-12-07, Opus 5.5) — 사용자 요청(4-59 의 남은 것, 따로 세션에서)

- **한 일**: `docs/guides/01_사용자_가이드.md` 의 ⑥ 을 뺀 탭 절을 8247 화면(④ · ⑤ 는 샘플 데이터로만) · `web/src/pages/<탭>/` · `lib/*.ts` · API 와 한 줄씩 대조해 고쳤다. ⑥ 절은 그대로(HEAD 와 글자 단위로 같은 것을 확인). 기능 지도(`app/feature_registry.py`)의 딥링크는 지금 서브탭 id 와 모두 맞아 고치지 않았다.
- **①**: 서브탭 다섯(옛 글은 「세 서브탭」 · Few-shot 다섯 번째 · 이력 네 번째로 틀려 있었다) · 「스키마 · Annotation」 단계 · 실행 모드 · 프리셋 · 대화 · 도구(프로필 비교 · 정확도 시나리오)가 왼쪽 「실행 설정」 패널에 있다(옛 글은 세그먼트 · 프리셋 줄) · 후속 단추는 답의 모드마다 다르다 · OCI 프로필은 ACL 이 필요 없다(옛 글은 ③ 카드가 ACL 과 대조한다고 했다) · 새 프로필 provider 9종 · `summarize` 는 입력한 글의 요약(결과 표 요약이 아니다) · 「이력」 은 지금 프로필을 따라가지 않는다 · 「응답이 느림」 을 이력 실측으로(`OCI_SH_PROFILE` 765건 평균 2.0초 · 최대 13.9초, 11-28~12-06 — 옛 글 「외부 LLM 2~4초」).
- **②**: 검색 모드 5가지(키워드 · 의미 · 비교 · 수동 하이브리드 · Hybrid Vector Index — 옛 글 4가지에 「하이브리드 (26ai)」 가 수동 가중합이었다) · 인덱스 2종 = HNSW + Hybrid Vector Index(옛 글 Oracle Text) · 임베딩 설정은 「내부」 서브탭 · 후속 단추의 조건 · 성능 표를 오늘 실측으로(Mac 로컬, 문서 2 · 180청크: 키워드 SQL 55ms · 의미 116ms · 비교 0.17초 · 검색 + RAG 5.5~9초(답 1,000자 안팎, gpt-oss-120b) · 짧은 답 약 3초 · 커넥션 첫 질의 8초(ONNX 첫 로드) · RAG 첫 호출 한 번 32초). 옛 표(09-04, 79청크)는 HNSW 를 타기 전(09-08) · Gemini 때 값이다.
- **③**: 서브탭 이름(뷰 관리 · 관계형 vs JSON · 문서 CRUD · ETag 동시성)과 단추 · ETag 시뮬레이션은 끝나면 원본으로 되돌린다.
- **④**: 데이터 선택은 화면마다 기억 · 2D 범례(관리·기타 · 점선 칸) · 노드 카드 · 영향 범위의 방향과 단계(기본 2) · 3D 전용 토글 · 질문의 시간 표시 · SQL/PGQ 의 그래프 생성 · 삭제(샘플만, 정의만).
- **⑤**: 시나리오 숫자(잔액 500 에서 200 · 100 · 300) · Priority 의 LOW/HIGH(VIP 결제) · 모니터링의 상태 거르기(켜져 있음 · 점검에 걸림 · Purpose 없음) · 회차 고르기 · 변경 내역의 [그래프].
- **⑦**: 「1½」 를 ⑥ 뒤 「7. Select AI Agent」 로 옮기고 부록을 8절로(메뉴 순서와 같게 — 01 의 제목 앵커를 가리키는 곳은 저장소에 없었다) · 한 턴 시간(옛 「15~25초」 → 2026-11-28 실측 11초) · 샘플 팀 삭제 · 메타에 exec · log #.
- **확인**: `tests/test_guide_docs.py` 13 통과 · 매뉴얼 뷰어(8247)에서 절 0~8 순서와 고친 표의 행 수(검색 모드 5 · 성능 6 · Agent 3) · 새로 쓴 줄에 사람이 지은 이름 뒤 조사가 없다(프로필 · VM 이름 둘을 고쳐 썼다 — 남은 것은 Oracle API · 뷰 이름 같은 상수).
- **고치지 않고 적어 둔 것**(범위 밖 — **그림을 뺀 나머지는 같은 날 아래 「이어서」 에서 고쳤다**): ③ `DualityCrud.vue` 56줄 안내 글의 `admin.customers.cust_credit_limit`(10-11 이관 전 스키마 이름) · `DualityViews.vue` 38줄 부제 「SH 스키마의」(지금은 앱 스키마로 복사한 표) · ④ `GraphExplore.vue` 238줄 영향 범위 제목의 이름 뒤 「이 기대는」 · ⑦ 「샘플 팀 삭제」 확인 창의 「실행 이력은 뷰에 남습니다」 가 `DROP_TEAM(force)` 는 히스토리를 같이 지운다는 개발노하우 기록과 어긋난다(어느 쪽이 맞는지 확인 필요 — 지워 보지는 않았다) · 02~04 의 낡은 줄: 04 시연 가이드 108 · 109 · 112(79청크 95ms · 전체 3~4초 · 비교 40~70ms · 27쪽 30초), 02 운영 가이드 265 · 03 트러블슈팅 187(「Oracle Text 인덱스」 — 지금은 Hybrid Vector Index 가 CONTAINS 를 맡는다), 03 201(「검색이 3~4초」). 그림이 있으면 좋을 곳(찍지 않음): ① 질문 화면(2단), ② 비교 모드, ④ 2D 구성도, ⑤ 모니터링 현황.
- **운영 배포**(같은 날, d142a91): `/opt/db26ai/deploy.sh` — VM 은 그 뒤에 다른 세션이 올린 55682a0 · 25b4839 까지 받아 25b4839 로 돈다(d142a91 포함 확인) · health OK · 운영 앱의 사용자 가이드에 절 0~8(7. Select AI Agent · 8. 부록)과 「최종 갱신 2026-12-07」 · 바깥 HTTPS 401(basic_auth).
- **이어서 — 적어 둔 것 고침**(같은 날, 사용자 「여기서 고치기」):
  - **③**: 안내 글 `CUSTOMERS 표의 cust_credit_limit 열` · 부제 「SH 샘플 표 CUSTOMERS · PRODUCTS(앱 스키마에 복사해 둔 것)」. 같은 종류라 개발용 `/styleguide` 예시 SQL 의 `admin.sales …` 도 걷었다(`sql/setup` 의 옛 스크립트는 CLAUDE.md 대로 보존).
  - **④**: 영향 범위 줄을 「이것에 · 이것이 기대는 리소스 N개 (n단계까지) — 「이름」」 으로. 오른쪽 SQL 패널 제목(`stores/graph.ts`)도 같은 꼴(이름 뒤 「이 기대는 것」)이라 「영향 범위 「이름」 — 이것이 기대는 것」 으로.
  - **⑦ 실측**: 버리는 팀(`ZZ_VERIFY_*`, OCI_SH_PROFILE)을 만들어 한 번 돌리고 `DROP_TEAM(force)` 만 부르자 팀 · 태스크 · 툴 이력 세 뷰가 모두 0(샘플 팀의 이력은 그대로, 남은 객체 · 스케줄러 잡 0) — **확인 창이 틀렸다(09-30 부터).** 「다시 만들기」(`create_demo_team`)도 같은 DROP 으로 시작하고 전체 pytest 가 그것을 불러, `AI_QUERY_LOG` 의 RUN_TEAM exec_id 64건 중 63건이 이력 뷰에 없다. 확인 창 · 정의 화면 안내 · 가이드 7절(정의 · Agent History) · CLAUDE.md ⑦ API 줄 · 개발노하우 3.4 에 적었다. 질문 · 답은 NL2SQL 「이력」(source RUN_TEAM)에 남는다. 한 턴 시간도 이력으로 고침 — 11-28~12-07 60건 가운데 5.0초 · 4.2~11.4초(거의 다 테스트의 짧은 질문), 옛 「11초」 는 첫 실측 하나였다.
  - **02~04**: 04 자주 나오는 질문(벡터 속도 0.12초 · 답까지 5~9초 · 비교 0.17초 · 문서 크기와 적재 청크당 0.4초) · 02 로그 표(`[keyword]` · `[hybrid]` 폴백 = `DOC_CHUNKS_HVI` 문제) · 03 「키워드 검색이 9초」(확인할 인덱스를 `DOC_CHUNKS_HVI` 로, 복구는 ② 「환경」 의 인덱스 카드 「생성」 또는 60번 — 옛 글대로 50번을 돌리면 ORA-29880) · 03 「검색이 5~9초」.
  - **목록 밖이지만 같은 옛 사실이라 같이 고친 것**: 04 「데이터가 외부로 나가나요?」(외부 API → OCI Generative AI, 오사카 · 키 없음) · 02 셋업 표(50번은 쓰지 않는다, 60번 추가) · 03 「첫 검색」(예열을 15초 → 1분쯤 — 최근 Mac 로그 28~63초) · `/styleguide` · `stores/graph.ts`.
  - **확인**: `npm run build` · vue-tsc(기존 6건 그대로) · `test_guide_docs` 13 · ruff · 8247 화면 — ③ 두 곳(문서는 읽기만), ④ 샘플 `corp-adb-main` 의 두 방향, ⑦ 정의 안내 글 · 확인 창(열어 읽고 취소, 샘플 팀 그대로).
  - **남은 것**: 그림 넷(위 목록 — 캡처 전용 서버에서) · ~~통합 테스트가 시연용 Agent History 를 지우는 것~~(4-61 에서 고침 — 테스트 전용 팀).
  - **운영 배포**(같은 날, 444ed5f): `/opt/db26ai/deploy.sh` · health OK · VM 의 Agent · Duality · Graph 번들에 새 글 · 매뉴얼 API 의 사용자 가이드 7절 · 운영 · 트러블슈팅 · 시연 가이드에 새 줄이 있고 옛 문구(79청크 기준 · 3~4초 · `DOC_CHUNKS_TEXT_IDX` 가 있어야)는 0건 · 바깥 HTTPS 401. 같은 목록을 닫으라고 띄워진 다른 세션에는 이쪽에서 끝냈다고 알려 손을 떼게 했다.
  - **끊긴 문장 고침**(같은 날, 507c26c): 그 세션이 다시 읽다가 04 112줄(「얼마나 큰 문서까지?」)에서 이쪽이 고친 문장이 술어 없이 끊긴 것을 알려 왔다 — 고치고 01 7절 「실행」 줄의 어색한 끝도 다듬어 다시 배포(VM 507c26c · health OK · 새 문장 1 · 옛 조각 0).

## 4-61. 통합 테스트가 운영 화면의 Agent History 를 지우던 것 — 테스트 전용 팀 (2026-12-07, Opus 5.5) — 사용자 요청("반드시 반영해야 할 것" 1번, 4-60 의 남은 것)

- **까닭**: Mac 과 운영 VM 이 같은 DB(스키마 DEMO26AI)를 쓴다. `TestAgent` 가 `POST /api/agent/demo-team` 으로 샘플 팀을 다시 만들었고, 그 첫 단계 `DROP_TEAM(force)` 가 그 팀의 실행 이력을 지워서 전체 pytest 를 돌릴 때마다 운영 화면의 Agent History 가 테스트가 남긴 한 건만 남았다(오늘 `AI_QUERY_LOG` 의 RUN_TEAM 66건 중 이력 뷰에 1건).
- **한 일**: `app/agent.py` — 이름 한 벌을 `team_names(접두어)` 로 만들어 `DEMO`(샘플) · `PYTEST`(테스트 전용) 둘을 두고, 만들기 · 지우기(`create_demo_team` · `drop_demo_team` · `demo_team_plsql`)가 이름 한 벌을 받는다(기본 DEMO — 화면은 그대로). API — `POST /api/agent/demo-team` 에 `test: true`, `DELETE /api/agent/demo-team?test=true`. 테스트(`tests/test_api_smoke.py` `TestAgent`)는 PYTEST 한 벌을 만들고 · 한 번 돌리고 · 지운다(중간에 실패해도 fixture 가 지운다). 마지막 테스트가 PYTEST_ 객체가 하나도 남지 않았는지 · 그 팀의 이력이 0 인지(확인 창이 말하는 동작) · 샘플 팀이 그대로 있고 그 이력이 줄지 않았는지 본다. 클래스 범위 fixture 는 `@classmethod`(pytest 9 가 인스턴스 메서드를 경고한다).
- **확인**: TestAgent 3 통과(pytest 9 의 폐기 예정 경고를 오류로 돌려도 통과) — 전후로 샘플 팀 이력 1 → 1 · 팀 · 에이전트 · 태스크 · 툴이 DEMO 넷 그대로. 전체 pytest 462 통과(2분 39초) — 그 전후로도 샘플 팀 이력 1 → 1, 남은 객체는 DEMO 넷뿐 · ruff. API 명세서는 `scripts/gen_api_doc.py` 로 다시 만들었다(Agent 줄만 바뀜). CLAUDE.md ⑦ API 줄 · 개발노하우 3.4 · 사용자 가이드 7절 Agent History 줄을 고쳤다.
- **되살릴 수 없는 것**: 이미 지워진 샘플 팀의 실행 이력. 질문 · 답 · 걸린 시간은 NL2SQL 「이력」(source RUN_TEAM)에 남아 있다.
- **운영 배포**(같은 날, 5c4dffa): `/opt/db26ai/deploy.sh` · health OK · VM HEAD 5c4dffa · VM 의 Agent 정의 API 에 팀은 샘플 팀 하나 · 바깥 HTTPS 401(basic_auth).

## 4-62. ② Vector — 공개 문서 2건으로 검색 시험 · 이관 뒤 죽어 있던 업로드 복구 (2026-12-09, Fable 5.2) — 사용자 요청 "공개된 투자설명서와 표준 규정을 앱에 넣고 시험해 보자"

- **배경**: 자산운용 업종 시연을 가정한 시험이다. 사내 문서관리(EDMS) 문서를 의미 검색으로 찾는 장면을 두고, 공개 문서 가운데 펀드 법정 문서(투자설명서)와 규정(금융투자협회 「금융투자회사 표준내부통제기준」 2026-10-15 개정본)을 골랐다. **파일 두 개는 사용자가 직접 받았다** — 두 사이트 모두 자동 접근을 막고 있어 스크립트로 받지 않았다. 원본 파일은 저장소에 두지 않는다.
- **HWP → PDF**: 표준내부통제기준은 HWP 5 뿐이다. LibreOffice 는 못 읽어서 표준 라이브러리만으로 글자를 뽑아(구역 2 · 문단 961 · 65,430자 · 제1조~제109조) 머리말에 "글자만 옮긴 시험용 사본, 표 · 서식은 원문과 다를 수 있음" 을 적은 47쪽 PDF 로 만들었다. 글꼴은 AppleGothic(다른 글꼴은 pdfplumber 가 띄어쓰기를 잃는다 — 개발노하우 3.4).
- **찾은 장애**: 첫 업로드가 청크 252개만 넣고 임베딩 0건 — `ORA-04020 … HNSW_SHARED_JOURNAL_CHANGE_LOG`. 10-11 이관 때 넘어온 HNSW 인덱스가 벡터 쓰기를 전부 거부하고 있었다(읽기는 정상). **이관 뒤 두 달간 PDF 업로드는 한 번도 성공하지 않았다.** `DROP INDEX` → `HNSW_DDL` 로 다시 만들어 풀었다(0.6초 + 1.6초, 문서 · 청크는 그대로). 개발노하우 3.2 · 트러블슈팅 4절 · CLAUDE.md 에 적음.
- **적재 결과**: 투자설명서 79쪽 → 252청크 191초, 표준내부통제기준 47쪽 → 188청크 150초. 전부 임베딩됨(620/620), Hybrid Vector Index 조각 1,623. **Mac 과 운영이 같은 DB 라 운영 화면에도 두 문서가 보인다.**
- **검색 시험**(질문 19개 — 투자설명서 10 · 규정 9, 문서에 없는 말로 물음. 정답 조항은 상위 조각을 읽어 정했고, 3위 안에 들면 적중. 답변 생성 없이 검색 함수만 호출, 1회 측정):

  | 방식 | 3위 안 | 투자설명서 | 규정 | 5위 안 |
  |---|---|---|---|---|
  | 의미(vector) | 12/19 | 6/10 | 6/9 | 12 |
  | 키워드 | 10/19 | 4/10 | 6/9 | 11 |
  | 수동 하이브리드(0.7/0.3) | 9/19 | 3/10 | 6/9 | 13 |
  | Hybrid Vector Index | 10/19 | 3/10 | 7/9 | 13 |

  - 의미 검색만 맞힌 것: "가족 이름으로 주식을 사도 되나요" → 「자기의 명의로」(1위) · "부서끼리 정보를 못 보게" → 정보교류차단(1~3위) · "다른 펀드로 갈아탈 수" → 전환 청구(1위) · "펀드가 중간에 없어질 수도" → 투자신탁 해지(1위). 키워드만 맞힌 것: 내부고발(불이익) · 준법감시인 임면(임기) — 문서의 낱말이 질문에 들어 있을 때.
  - **하이브리드가 의미 검색을 못 이겼다**(3위 안 9 대 12): 질문의 '펀드' 가 용어풀이 쪽(p78~79)과 낱말로 맞아 올라오면서 의미 검색이 1위로 찾은 조각을 4~5위로 밀었다.
  - 네 방식 모두 못 찾은 것 3건: 환매 대금이 며칠 뒤 들어오나 · 운용사가 망하면 · 펀드를 굴리는 사람 — 표로 된 내용이거나 용어풀이 쪽에 밀린 것.
  - 답변 생성 3건 확인: 찾은 질문은 근거 조항을 들어 답했고, 못 찾은 질문은 "참고 문서에 없다" 고 답했다(지어내지 않음).
- **드러난 약점**(고치지 않음 — 과제 26): ① 용어풀이 쪽이 '펀드…' 질문마다 상위를 차지 ② 100자 미만 조각이 의미 검색 상위 3개의 6/57(20자짜리가 1위인 질문도) ③ 다른 문서가 섞임 — 의미 검색 상위 3개의 10/57(펀드 질문에 카드 약관) ④ 유사도가 0.80~0.86 에 몰려 "답 없음" 을 가릴 수 없다 ⑤ `UTL_TO_CHUNKS` 가 두 문서 모두 0쪽 처리(전부 Python 청킹으로 넘어감) ⑥ 임베딩이 청크당 약 0.7초(문서의 0.2초는 옛 DB 값) ⑦ 임베딩 배치가 실패해도 진행률 숫자는 올라간다(끝난 뒤의 건수는 맞다).
- **기존 두 문서의 원본 PDF**: 이 Mac(Spotlight · 홈 폴더 6단계) · Google Drive 에 없다. 앱은 원본을 남기지 않는다(청크 글 + 파일 이름만). 관련 파일은 저장소 밖 `~/Dev/db_tuning/10_참고자료/T7/2_활용_최신본오면교체/A_SQL튜닝교육/SQL작성가이드_일반.ppt` 하나.
- **바꾼 것**: 코드 없음. DB — HNSW 인덱스 다시 만듦 · 문서 2건 추가. 문서 — 개발노하우 3.2 · 3.4, 트러블슈팅 4절, CLAUDE.md(이관 뒤 인덱스 · 업로드 속도), 사용자 가이드 업로드 속도. 시험 도구는 세션 임시 폴더에만 있다(저장소에 넣지 않음).

## 4-63. ② Vector — 개선 제안서(청킹 · 임베딩 · 검색 융합). 코드는 바꾸지 않음 (2026-12-09, Fable 5.2) — 사용자 요청 "로직을 정확히 숙지하고 대안을 준비, 업데이트는 제안을 바탕으로 내일. 먼저 제안만"

- **산출물**: `docs/design/08_벡터검색_개선_제안.md` — 지금 로직(코드 줄 번호) · 실측 결함 · 측정 · 청킹 대안(라이브러리 포함) · 임베딩 모델 대안 · 할 순서 · 사용자가 정할 것. **앱 코드 · 표 · 인덱스는 손대지 않았다**(DB 는 읽기만).
- **결론이 하루 안에 한 번 뒤집혔다**: 오전 초안(cff99c9)은 측정이 끝나기 전에 「자작 구조 인식 청커(800자 · 머리말 · 조 단위)」 를 권했다. 오후에 마저 재니 **그 조합이 가장 낮았다(3위 안 12 → 7)**. 권고를 거두고 문서를 고쳐 썼다. 사용자에게도 오전 보고의 권고가 틀렸다고 알렸다.
- **새로 확인한 결함**(전부 실측, 08 의 3절): ① `try_db_chunking` 은 한 번도 돌지 않았다 — 없는 파라미터 이름 + 결과가 `VECTOR_ARRAY_T` 객체인데 문자열로 읽는다 ② Python 청커가 쪽의 마지막 50자를 한 번 더 조각으로 만든다(50자 이하 26개 중 23개가 앞 조각의 끝과 같다) ③ 하이브리드 인덱스가 기본 벡터라이저(단어 100개)로 조각을 다시 잘라 620 → 1,623조각(100자 미만 382) ④ 수동 하이브리드는 두 점수의 눈금이 다르다(유사도의 1위−중앙 차 0.054) ⑤ 하이브리드 인덱스의 RSF 채점은 요청 개수에 따라 적중이 10 · 8 · 9 로 바뀐다 ⑥ E5_BASE 는 한글 약 1,000~1,100자 뒤를 말없이 버린다 ⑦ 임베딩 시간은 길이에 비례(약 1ms/자) ⑧ 표가 칸째 뒤섞인 글로 뽑힌다(투자설명서 79쪽 중 61쪽에 표).
- **측정(19문항 · 3위 안, 메모리에서 정확 코사인 — 지금 조각이 앱과 같은 12 로 재현됨. 1~2문항 차이는 잡음)**:
  - 조각을 다시 자른 변형 10가지(쪽 넘김 · 500/800자 · 머리말 · 조 단위 · 표 풀기) **7~11 — 지금 조각(12)을 넘은 것이 없다.** 500자를 지킨 5가지는 10~11.
  - E5 접두어 10 · 100자 미만 조각 빼기 10 · E5_SMALL 8.
  - **질문을 LLM 으로 문서 말투로 바꿔 쓰기 15 · 상위 10개를 LLM 이 다시 고르기 15 · 둘 다 16(1위 8 → 13)** — 지금 조각 그대로, 다시 올릴 것 없음. LLM 호출 약 2초 · 약 3.5초(각 3회).
  - 하이브리드 인덱스 RSF 8~10 → RRF 11~12 · 문서 고르기 12 → 13(15가지 변형 모두에서 0 ~ +3) · 수동 하이브리드는 순위 융합으로 바꿔도 12(의미 검색과 같다).
  - 끝까지 못 찾은 2문항: 「벌금」(바꿔 쓴 말이 「위약금」 — 키워드 쪽만 찾음) · 「운용사가 망하면」.
- **제안의 뼈대**(08 의 7절): ① 버그(끝 중복 · 죽은 DB 청킹 · RSF → RRF · 답변 프롬프트에 출처 · 진행률) ② 검색에 「질문 다듬기」 · 「재정렬」 스위치 ③ 문서 고르기 ④ (선택) 수동 하이브리드 순위 융합 · 하이브리드 인덱스 다시 만들기 ⑤ 다시 재고 모델을 정한다. **새 청커 · 청킹 라이브러리 · 접두어 · 표 풀기 · 모델 교체는 지금 하지 않는다.** 재지 않은 것은 답변의 질(표가 뒤섞인 조각으로 답을 쓰는 문제)이다.
- **측정이 한 번 끊겼다**: 오전에 이 Mac 이 허용 목록 밖의 망(휴대폰 통신망)으로 옮겨져 ADB 가 접속을 거부했다(`DPY-4011` → `DPY-6005`). 스크립트를 끊긴 데서 이어 돌게 고쳐 두었고 오후에 허용된 망에서 마쳤다(오후에 새로 만든 임베딩 2,750건).
- **자료 조사에서 얻은 것**(08 의 5 · 6절에 출처 구분): `UTL_TO_CHUNKS` 의 올바른 파라미터(`by` · `max` · `overlap` 5~20% · `split` · `language`) · 하이브리드 인덱스의 `VECTORIZER` 지정(DB 안 ONNX 모델만) · `search_scorer` RSF/RRF · DB 안 재정렬 모델은 bge-reranker-base(중 · 영)만 미리 설정 · OCI 의 Cohere embed v3 는 온디맨드 종료, 오사카는 embed-v4.0 · `DBMS_VECTOR` 로 OCI 임베딩을 부르면 `ORA-24247`(네트워크 ACL — Select AI 프로필과 달리 필요하다).
- **시험 자료의 자리**: 측정 스크립트 · 로그 · 질문별 순위표 · 시험 문서 PDF 2건 · 쪽별 추출본 · 임베딩과 LLM 응답 캐시는 메인 체크아웃의 `docs/_private/vector_eval/`(gitignore). 다시 돌리기: `./venv/bin/python docs/_private/vector_eval/exp/run_exp.py docs/_private/vector_eval/exp`(캐시가 있어 수 초).
- **바꾼 것**: 문서만(08 · 이 절 · 과제 26 · `docs/README.md` · CLAUDE.md · 개발노하우). 코드 · DB 없음.

## 4-64. ② Vector — 제안서 1~3단계를 넣었다: 버그 5건 · 질문 다듬기 · 재정렬 · 문서 고르기 (2026-12-09, Fable 5.2) — 사용자 요청 "그럼 시작하자"

- **범위**: `docs/design/08` 7절의 1 · 2 · 3단계. 4(수동 하이브리드를 순위 융합으로) · 5(하이브리드 인덱스 다시 만들기)는 「선택」 이라 하지 않았다. **문서는 다시 올리지 않았다** — 조각 620 · 벡터 620 그대로다(시작 전에 사용자가 물었고 그렇게 답했다).
- **버그 5건**(`fadb6c1`):
  - 조각 끝 중복 — 끝까지 담은 뒤에도 `시작 = 끝 − 겹침` 이 한 번 더 돌았다. 끝에 닿으면 멈추고, 겹침보다 짧은 꼬리는 앞 조각에 붙인다. 쪽의 첫 줄 · 끝 줄이 쪽 번호뿐이면 뺀다. **새로 올리는 문서부터다** — 이미 든 중복 조각 23개는 그대로 있다(지우려면 사용자 승인).
  - DB 청킹 — 올바른 파라미터 · `TABLE(…)` 로 읽기(`db_chunk_text`). 「적재」 에서 「DB 가 자른다」 를 골랐을 때만 돈다(기본은 앱). 쪽마다 헛돌던 DB 왕복이 없어졌다.
  - 하이브리드 인덱스 채점 RSF → RRF · 답변 프롬프트의 조각마다 `[문서 이름 p.쪽]`(답이 출처를 적는다) · 업로드 진행 숫자가 된 것 · 안 된 것을 따로 싣는다.
- **검색에 얹은 것**(스위치 둘 · 기본 끔, 그리고 문서 고르기): 순서는 다듬기 → 검색 → 재정렬 → 답변. 재정렬과 답변은 원래 질문으로 한다. LLM 이 실패하면 원래 질문 · 검색 순서로 넘어가고 까닭이 응답과 화면에 실린다. 화면은 답 위의 「검색 과정」 상자 · 조각 카드의 「검색 4위 → 1위」 · 「다듬은 질문이 찾음」 · 단계별 걸린 시간. 주소 `&rewrite=1&rerank=1&doc=<doc_id>`.
- **제안서와 달라진 한 가지 — 질문 다듬기는 원래 질문과 합쳐 찾는다**(`5bb5d3c`): 제안서는 「다듬은 질문으로만 찾는다(15)」 였다. 앱에 넣고 다시 재니 **12 — 끈 것과 같았다**(넷을 얻고 넷을 잃음). 15 는 LLM 답 한 벌의 값이었다. 같은 프롬프트의 두 답으로 12 · 15, 원래 질문과 한 번씩 찾아 순위를 합치면(RRF) 15 · 14 · 후보 10개 안의 정답 17 · 17(LLM 없이 받아 둔 문장 두 벌로 계산). 합치기로 바꾼 뒤 앱으로 잰 값이 아래 표의 14 다(세 번째 답).
- **앱으로 다시 잰 19문항**(Mac 서버 · OCI gpt-oss-120b · 같은 정답 기준. LLM 이 낀 줄은 한 번 잰 값이라 ±1~2 로 읽는다):

| 설정(앱의 `/api/vector/search`, 5개 요청) | 1위 | 3위 안 /19 | 투자설명서 /10 | 규정 /9 | 응답 가운데 |
|---|---|---|---|---|---|
| 의미 검색(스위치 끔) | 8 | 12 | 6 | 6 | 4.3초 |
| + 질문 다듬기(원래 질문과 합침) | 10 | 14 | 6 | 8 | 5.3초 |
| + 재정렬 | 12 | 15 | 7 | 8 | 7.6초 |
| + 질문 다듬기 + 재정렬 | 11 | **16** | 8 | 8 | 10.0초 |
| + 문서 고르기 | 9 | 13 | 6 | 7 | 3.3초 |
| + 문서 고르기 + 질문 다듬기 + 재정렬 | 12 | 15 | 7 | 8 | 12.3초 |
| 키워드 | 3 | 10 | 4 | 6 | 3.7초 |
| 수동 하이브리드 | 6 | 9 | 3 | 6 | 3.7초 |
| 하이브리드 인덱스(RRF) | 6 | 11 | 6 | 5 | 3.5초 |
| 하이브리드 인덱스 + 질문 다듬기 + 재정렬 | 14 | **16** | 8 | 8 | 10.8초 |

  - 지난 측정(메모리에서 계산)과 맞는다 — 의미 12 · 재정렬 15 · 둘 다 16 · 문서 고르기 13 · 하이브리드 인덱스 RRF 11.
  - 단계 시간(가운데): 다듬기 1.4~1.8초 · 검색 0.1~0.2초 · 재정렬 3.7~4.5초 · 답변 3.2~4.5초. 둘 다 켜면 응답 10~12초(끄면 3~4초).
  - 답에 출처(`p.쪽`)가 적힌 것 14~19/19. 다듬기 · 재정렬 실패 0건(각 76회 중).
  - **어느 설정으로도 못 찾은 2문항**: 「벌금」(다듬으면 「위약금」 — 문서의 말은 환매수수료) · 「운용사가 망하면」. 문서 고르기 + 둘 다는 15 로 문서 고르기 없이(16)보다 낮게 나왔다 — 한 번 잰 값의 흔들림 안이다.
- **화면에서 찾은 내 버그**: 「검색 과정」 상자를 오류 → 비교 → 답변의 `v-if` 사슬 가운데에 넣어, 스위치나 문서 고르기를 켜면 답과 조각이 통째로 안 그려졌다. 빌드 · 타입 검사 · 단위 테스트 · API 응답은 다 멀쩡했다(개발노하우 3.4).
- **범위 밖에서 고친 한 가지 — 「내부」 의 실행계획 카드와 그 테스트**: 전체 pytest 에서 `test_실행계획_술어_유무로_HNSW_사용이_갈린다` 가 떨어졌다. 내 변경 때문이 아니다 — `WHERE embedding IS NOT NULL` 의 계획이 이 DB 에서 `TABLE ACCESS FULL` 이 아니라 `VECTOR INDEX HNSW SCAN PRE-FILTER`(표 전체를 읽어 거른 뒤 인덱스)로 바뀌어 있었다(오늘 아침 인덱스를 다시 만들고 조각이 180 → 620 이 된 뒤. 까닭은 확인하지 못했다). 카드 제목 「술어 하나가 인덱스를 죽인다」 가 거짓이 돼 「계획을 바꾼다」 로, 왼쪽 설명을 계획 모양에 따라 가르고, 테스트는 「술어가 붙은 쪽은 표 전체를 읽고 · 없는 쪽은 인덱스만 탄다」 를 지키게 바꿨다. 문서 고르기(`doc_id`)의 계획은 그대로 TABLE ACCESS FULL(조건 6가지로 재확인).
- **업로드 확인**: 지어낸 글 3쪽짜리 `PYTEST_청킹확인.pdf` 를 앱 청킹 · DB 청킹으로 한 번씩 — 둘 다 8조각 · 임베딩 8/8 · 끝 중복 없음 · 쪽 번호 줄 빠짐 · 하이브리드 인덱스 반영 · 답에 출처. 확인 뒤 지웠다(문서 4 · 청크 620 그대로).
- **테스트**: 단위 — 청킹 · 쪽 번호 · 다듬은 문장 고르기 · 재정렬 번호 읽기 · 실패 때 넘어가기 · 순위 합치기 · 출처. 통합 — 문서 고르기 네 방식 · 스위치 켬/끔 · RRF.
- **하지 않은 것 · 사용자가 정할 것**: ① 이미 든 중복 조각 23개 지우기(되돌릴 수 없다) ② 4 · 5단계(선택) ③ 운영 VM 배포(`/opt/db26ai/deploy.sh`) — main 에는 올렸고 VM 은 아직 옛 코드다(→ 2026-12-19 배포, 4-68 끝) ④ 시험 문서 2건을 둘지 ⑤ 모델 교체 · 답변의 질을 재는 문항.
- **측정 자리**: 메인 체크아웃 `docs/_private/vector_eval/exp/app_eval.py`(앱 API 로 재기 — 끊긴 데서 이어 돈다) · `app_eval.json`(문항별 순위 · 다듬은 문장 · 단계 시간).

## 4-65. ② Vector — 시연 카드 · 근거 따라가기 (2026-12-10, Fable 5.2) — 사용자 요청 "네, 만들자"

사용자 질문: 예시 질문에 옛 문서 것만 있다 · 검색/RAG 메뉴를 더 잘 쓰게 할 UI 가 더 있나. 낸 의견 넷(시연 카드 · 근거 따라가기 · 한 질문 여러 방식 순위표 · 평가 세트 실행) 가운데 **앞의 둘**을 만들었다. 커밋 d0ba1a6 · 그 뒤의 fix · docs.

- **왜**: 예시 10개 중 6개가 지금 DB 에 없는 문서의 질문이었고 새 문서 것은 0개. 시연자가 질문마다 방식 5 · 스위치 2 · 문서를 손으로 맞춰야 효과가 보였다. 답의 출처는 글자(문서 p.쪽)뿐이라 눌러서 근거로 갈 수 없었다.
- **시연 카드**: 표 `VEC_DEMO_CARD`(`sql/setup/61`, **이 DB 에 만들었다**) · `app/vector_cards.py` · API 4개(`/api/vector/cards`) · 화면 `VectorCards`(입력줄 위 접이식 줄, 문서별 묶음) · `VectorCardEditor`(카드 관리). 카드 = 질문 + 「보여 줄 것」 + 볼 곳 + 설정. `doc_pattern`(파일 이름 LIKE)이 올라와 있는 문서와 맞을 때만 보인다 — doc_id 가 아니라 패턴이라 문서를 다시 올려도 듣는다. 누르면 설정을 맞추고 바로 찾는다, `&card=<id>` 딥링크. 코드의 `EXAMPLE_QUESTIONS` 는 지웠다.
- **카드 13장이 DB 에 있다**: 시드(저장소, 61번) 5장 = 카드 약관 3 · SQL 가이드 2. 시험 문서 두 건의 8장은 저장소 밖 `docs/_private/vector_eval/cards_private.py` 로 넣었다(문서 이름 · 질문을 공개 저장소에 적지 않는다). **카드마다 그 설정 그대로 돌려 「보여 줄 것」 이 실제로 보이는지 확인하고 넣었다**(재정렬 · 다듬기 카드는 두 번씩). 못 쓴 후보: 「카드사가 마음대로 한도를 줄일 수 있나요?」 — 그 조항이 3위에 있는데도 답이 「찾지 못했습니다」.
- **근거 따라가기**: 답변 프롬프트의 조각마다 번호(`[1] 문서 p.쪽`)를 달고 답이 문장 끝에 그 번호를 적게 했다. 응답 `cited[]`. 화면(`lib/cite.ts`)이 번호를 「1 · p.6」 단추로 바꾸고(글은 조각의 데이터에서 — LLM 이 적은 문서 이름이 아니다) 누르면 그 조각으로 가서 펼치고 강조한다. 어제 넣은 글 출처 `(문서 이름 p.쪽)` 는 하루 만에 번호로 바꿨다 — 쪽까지만 가리켜 같은 쪽의 조각을 가르지 못한다.
- **넣고 나서 고친 둘**: ① gpt-oss-120b 가 `[1]` 로 적으라는 지시에 `【5】` 로 적었다(다음 호출에서는 `[5]`) → 서버 · 화면 둘 다 두 모양을 읽는다. 첫 호출에서 답에는 번호가 있는데 `cited` 가 비어 있어서 알았다. ② 「없다고만 답하라」 에 답이 「없습니다.」 한 낱말 — "줄일 수 있나요?" 에서는 못 찾았다는 뜻인지 안 된다는 뜻인지 가릴 수 없다 → 못 찾았을 때의 문장을 프롬프트에 적었다.
- **확인**: 단위 · 통합 테스트(카드 CRUD 는 `PYTEST_` 카드만 만들고 지운다, 끝에 목록이 그대로인지) · 8247 화면에서 카드 누르기(설정 · 답 위의 안내 · 근거 단추 2개 · 「답의 근거」 표시) · 단추 누르기(조각 5로 스크롤 · 펼침 · 강조) · 연필(입력줄에만) · 카드 관리(새 카드 미리 채움 · 더하기 · 패턴을 바꾸면 검색 화면에서 빠지고 「문서 없음」 · 지우기 확인 창) · `&card=11`. 화면 확인용 카드 #14 는 지웠다.
- **안 한 것 · 남은 것**: 의견의 나머지 둘(순위표 · 평가 세트 실행)은 만들지 않았다. 원본 PDF 의 그 쪽을 띄우는 것은 앱이 PDF 를 보관하지 않아 안 된다. 근거 번호를 다는 비율은 새 형식으로 다시 재지 않았다(어제 글 출처로 14~19/19). 운영 VM 배포는 사용자가 정한다 — 배포하면 표와 카드는 이미 있다(같은 DB). (→ 2026-12-19 배포, 4-68 끝)

## 4-26. PoC 1-D 저장 질문 프리셋 (2026-09-29, Fable 5.1)

`app/presets.py` + `GET/POST/PUT/DELETE /api/nl2sql/presets` · `sql/setup/72_poc_prompt_preset_seed.sql`(옛 하드코딩 27건 → `%SH%` 14 · `%SSB%` 10 · NULL 3, 표가 비어 있을 때만).
화면: 「예시 질문 고르기」 = 제목 + 질문(sub), 고르면 질문·실행 모드가 입력줄로. 아래 줄에 「저장할 제목」 + 추가/수정/삭제(삭제는 ConfirmModal). 새 프리셋의 범위는 `presetPatternFor(profile)`(SH → `%SH%`).
`EXAMPLE_QUESTIONS` 상수는 폴백으로만 남긴다. 이력 시각은 UTC `Z` 를 붙여 현지로(개발노하우 3.3). 테스트 +3.
**Phase 1 남은 것: 1-B 피드백뿐** — LLM(Gemini) 할당량이 풀려야 FEEDBACK 벡터 인덱스(임베딩)까지 실측할 수 있다.

## 4-27. PoC 1-B 답변 피드백 (2026-09-30, Fable 5.1) — 구현 완료, 끝까지의 자동 검증은 키 할당량에 막힘

**실측으로 푼 것**(`verified-signatures.md` §6): `embedding_model` 없으면 ORA-20048 → `SET_ATTRIBUTE(GEMINI_SH_PROFILE, embedding_model, gemini-embedding-001)`(이 DB 적용, 51번 §4 에도 추가; GROQ 는 임베딩 API 가 없어 제외) → 첫 FEEDBACK 이 `GEMINI_SH_PROFILE_FEEDBACK_VECINDEX` + `$VECTAB` 생성. 피드백은 **`V$MAPPED_SQL` 의 `SELECT AI` 문장**에만 붙는다(GENERATE 는 ORA-20000) → 앱은 저장 시 같은 커넥션에서 `SET_PROFILE` → 매핑 없으면 `SELECT AI showsql <질문>` 1회 → `sql_text` 오버로드. `sql_id`/`sql_text`/다른 커넥션 전부 OK. showprompt 끝에 `examples of previous successful queries … [{user_prompt, sql_query}]` 로 주입 확인(2-C 앵커). 프로브 피드백은 지웠다.
**만든 것**: `app/feedback.py`(status · submit(한 트랜잭션, 기존 있으면 delete 후 add, 실패 rollback) · delete · list) + `GET/POST/DELETE /api/nl2sql/feedback[…]` · `FeedbackBox.vue`(👍/👎 · 사유 · 👎 올바른 SQL 접기 · 저장 → 배지 · 수정/삭제 · 오류엔 환경 탭 링크) — 답변 말풍선(`Nl2sqlAnswer`)과 이력 모달(`Nl2sqlHistory`, source HISTORY) 공용 · 환경 탭 「피드백 N건」 배지 + 프로필 카드 `embedding_model`·`feedback_index`.
**검증 상태**: 같은 날 오후 할당량이 돌아온 창에서 `TestFeedback` 3건 전부 통과(등록 → 👎로 교체(replaced) → 이력 상세에 1건 → 인덱스 행 ≥1 → 삭제 → 0건). **1-B 완료.** 화면 렌더(상자·배지·모달)도 확인.
**모델 실측(09-30)**: 사용자가 Pro 로 바꿔 보자고 해서 시도 — `gemini-2.5-pro` 는 이 키에 **404 "no longer available to new users"**(→ `gemini-3.1-pro-preview` 권고), `gemini-pro-latest`·`gemini-3.1-pro-preview` 는 **무료 등급에서 429(할당량 0)**. `gemini-2.5-flash`·`gemini-flash-latest` 만 응답한다. 이후 사용자 제안으로 **`gemini-3.8-flash`**(모델 목록에 있고 200)로 프로필을 바꿨다 — chat 5.0초 · showsql 13.3초 · `TestFeedback` 3건 통과. 51번 §4·CLAUDE.md·.env.example·config.py 기본값도 `gemini-3.8-flash`. `.env` 의 `GOOGLE_MODEL` 은 사용자가 직접 맞춘다.
**남은 Phase 1**: 없음. (09-30 오후 결제 연결 후 1-B 테스트 통과, 모델 gemini-3.8-flash.)

## 4-28. PoC 2-A Few-shot 일괄 등록 (2026-09-30, Fable 5.1)

`app/fewshot.py`: `parse_file`(CSV BOM/JSON 배열·rows/XLSX 첫 시트, 헤더 느슨 — question/질문/prompt, sql/query/정답SQL, note/설명/comment) · `validate_rows`(`EXPLAIN PLAN SET STATEMENT_ID` 로 문법·객체 검증, SELECT/WITH 만, plan_table 정리) · `register_rows`(행마다 `_ensure_mapped` → FEEDBACK positive(response=SQL, content=설명) → `AI_FEEDBACK_LOG` source FEWSHOT(log_id NULL) + `AI_QUERY_LOG` source FEWSHOT; SSE row/done) · `purge_profile_feedback`(`$VECTAB` 의 질문마다 FEEDBACK delete + 앱 행).
엔드포인트 5(template·parse·validate·register SSE·feedback/purge). 화면 `Nl2sqlFewshot.vue` + `stores/fewshot.ts` + `lib/fewshot.ts`: 드롭존·미리보기(SQL 펼침)·검증/등록/재시도/중단·진행 막대·등록된 피드백 표(개별 삭제·전체 삭제 ConfirmModal). NL2SQL 서브탭 5번째. `openpyxl` 추가(requirements).
검증: 단위 3(파서) + 통합 3(템플릿·파싱+검증 ORA-00942/DML 거부·SSE 등록 1건 → 목록 FEWSHOT → 삭제) 통과. 브라우저: CSV 2행 → 검증 통과 1/실패 1 → 등록 → 목록 → 삭제.
**남은 Phase 2**: ~~2-B·2-C~~ → 4-29.

## 4-29. PoC 2-B·2-C 정확도 개선 시나리오 + showprompt diff (2026-09-30, Fable 5.1)

`app/accuracy.py` `run_scenario`: 원래 `annotations`·`comments` 값을 읽고 → ① false/false showsql+실행 → ② true/true showsql+showprompt+실행 → ③ ②의 `log_id` 로 `submit_feedback(source=SCENARIO, corrected_sql=②SQL)` 후 showsql+showprompt+실행 → `finally` 속성 복원 + (keep 아니면) 피드백 삭제. `same_2_3` 로 "③이 ②를 그대로 돌려줬다" 판정. `POST /api/nl2sql/accuracy-scenario` SSE. 화면: 「질문」 탭 버튼 → 스레드에 `action='scenario'` 메시지 → `AccuracyScenario.vue`(3열 카드 + 배너 + `DiffBlock`(`lib/diff.ts` 줄 LCS, 바뀐 곳 주변만)). **함정**: `push()` 가 돌려준 반응형 프록시가 아니라 원본 객체를 고치면 화면이 안 그려진다(스토어 주석).
검증: 통합 1(3단계 done · ③ 프롬프트에 examples · 속성 복원) 38초 통과. 브라우저 버튼 실행.
**남은 것**: ~~3-B~~ → 4-30 · ~~3-C~~ → 4-31 · ~~3-A~~ → 4-32. Phase 4 Agent.

## 4-32. PoC 3-A OCI 프로바이더 해석 + 프로필 생성 도우미 (2026-09-30, Fable 5.1)

`app/profiles.py`: PROVIDERS 9(패키지 PROVIDER_* 상수 실측) · OCI GenAI 리전 8(한국 없음 → 오사카 첫째) · `build_attributes`(OCI region 필수, Azure 리소스 필수, 빈 값 제외) · `plsql_for` · `credential_kind`(이름·username 으로만 추정 — 키 값은 어떤 뷰에도 없다) · `wizard_meta`(크리덴셜·현재 스키마 테이블(내부 테이블 제외)). 엔드포인트 3(meta · profiles/create(preview_only) · DELETE profiles/{name}).
화면: `lib/nl2sql.ts` `providerInfo`(OCI 는 region 으로 호스트 유도, 추가 속성 노출) · `credentialKind` → 환경 탭 ① 카드에 provider 라벨·region·oci_* 행, ② 카드에 「유형」, ③ 카드에 유도 근거 문구. `ProfileWizard.vue`(폼 + PL/SQL 미리보기 + 실행 → `reloadProfiles(name)`).
검증: 단위 3 + 통합 3(메타 · 미리보기/400 · **OCI 모의 프로필 생성 → env-info 에 provider=oci·region·oci_apiformat → 삭제**) 통과. 실제 OCI 호출은 테넌시에 GenAI 리전 구독이 없어 미실측.
**남은 것**: ~~Phase 4~~ → 4-33.

## 4-34. 사용자 피드백 반영 — 탭 순서 · 질문 탭 2단 레이아웃 · 직접 입력 · 헤더 모델 칩 (2026-10-01, Fable 5.1)

- 서브탭 순서 **환경 → 스키마·Annotation → 질문 → 피드백·Few-shot → 이력**.
- 질문 탭을 **2단**으로: 왼쪽 접이식 「실행 설정」 패널(실행 모드 세로 목록 · 예시/프리셋 관리 · 대화 설정 · 도구=정확도 시나리오/프로필 비교) + 오른쪽 대화·입력줄. 전역 사이드바는 설계서 05 대로 두지 않는다. 접힘은 `localStorage['db26ai.nl2sql.panel']`.
- 시나리오·비교 버튼은 항상 눌리고 입력이 비면 토스트 안내. Few-shot 탭에 「파일 없이 직접 입력」 한 건 폼(`fewshot.addManual`).
- 헤더 모델 칩이 `gemini-2.5-flash` 로 굳어 있던 원인 둘: `llm_client.py` `display_name` 에 모델명이 박혀 있었고(제거), `.env` 변경은 재기동해야 반영(kickstart). `/api/llm/providers` 가 이제 `.env` 의 `GOOGLE_MODEL` 을 그대로 준다.
- `GEMINI_SH_NATIVE` 는 Agent 샘플 팀이 만든 provider=google 프로필 — NL2SQL 프로필 목록에도 보인다(같은 테이블이라 그대로 써도 된다).

## 4-33. Phase 4 Select AI Agent 탭 (2026-09-30, Fable 5.1) — 요청서 Phase 0~4 전부 완료

`app/agent.py` + `routers/agent.py`(5 엔드포인트) + `sql/setup/73`(AI_QUERY_LOG.exec_id). 실측은 `verified-signatures.md` §8 — 핵심 둘: **OpenAI 호환 프로필로는 Agent 의 마지막 호출이 HTTP 400** → 샘플 팀 생성이 provider=google `GEMINI_SH_NATIVE`(같은 크리덴셜·테이블)를 자동으로 만든다 · RUN_TEAM 은 `conversation_id` 필수.
화면: 상단 메뉴 ⑦ 「AI Agent」(`menu.ts`·router, 로고 축약 폭 1500px) → `pages/agent/`(정의 · 실행 · Agent History) + `stores/agent.ts` + `lib/agent.ts`. 실행 탭은 답 아래 Thinking(툴 입력→출력)·단계별 시간(태스크/툴 ms, RUN_TEAM 왕복과 태스크 합 차이 = 스케줄러)·메타·FeedbackBox. 기능 레지스트리 탭 7(테스트 `len(groups) == 7`).
검증: 통합 2(샘플 팀 생성+정의 · RUN_TEAM 1턴 → 히스토리 표·상세·404) 통과, 브라우저 실행·Thinking·단계 시간 확인.

## 4-31. 방향 정정(일반 시연용) + 3-C 프로필 비교 (2026-09-30, Fable 5.1)

**사용자 정정**: 이 앱은 특정 사이트 PoC 가 아니라 **일반 시연용** — 요청서의 고객사 특정 표현은 무시하고 기능 위주로. 3-B 데이터셋은 내용이 이미 일반 유통 합성 데이터라 **이름만 중립화**: `CROWN_LIKE_PROFILE → RETAIL_DEMO_PROFILE`, `sql/seed/crown_like → retail_demo`, `scripts/seed_retail_demo.py`, Annotation 세트 `RETAIL`, 프리셋 패턴 `%RETAIL%`(DB 행도 갱신), 이력의 프로필명 갱신. 빈 잔재 `ADMIN.STORES` 삭제(사용자 승인).
**3-C**: `app/compare_profiles.py`(`accuracy._solve` 재사용, source=COMPARE) + `POST /api/nl2sql/compare-profiles` SSE. 화면: 「질문」 탭 「프로필 비교」 버튼 → 체크박스 팝오버(2~3개, 기본 현재+다음) → 스레드 메시지(action=compare) → `ProfileCompare.vue`(열마다 모델·SQL·결과·생성 소요·「가장 빠름」, object_list 다르면 경고). 이력 탭 프로필별 소요 카드는 1-C 에서 이미. 검증: 통합 2(GEMINI 성공 + GROQ ORA-20404 도 한 열로) 통과, 브라우저 확인.

## 4-30. PoC 3-B 유통 시연용 샘플 데이터셋 (2026-09-30, Fable 5.1)

`sql/seed/retail_demo/`(01 테이블+COMMENT · 02 합성 데이터 · 03 Annotation(ts RETAIL 세트에서 생성) · 04 `RETAIL_DEMO_PROFILE` · 05 프리셋 10 · 09 원복 · README) + `scripts/seed_retail_demo.py`(순서 실행, 건수 출력). 이 DB 적재 완료: 매장 120 · 제품 60 · 진열 3,000(미입력 28.2%) · 매출 60,000. Select AI 실측: "면수별 전시상태별 매출 금액은?" 5.2초에 POC_SALES⋈POC_DISPLAYS GROUP BY 정답 SQL. 앱: 프로필 바꾸면 프리셋 13(RETAIL 10 + 공통 3)·RETAIL Annotation 세트(`annotationSetFor` 가 RETAIL 을 SH 보다 먼저 검사)·`presetPatternFor` `%RETAIL%`.
**사고 3건(개발노하우 3.3·3.4 에 기록)**: ① 처음 `STORES/PRODUCTS/DISPLAYS/SALES` 로 만들었다가 SH 의 `PRODUCTS`·`SALES` 와 겹쳐 Annotation 스크립트가 SH 테이블 설명을 덮어씀 → 즉시 SH 세트 값으로 복구(`제품 마스터 테이블`·`판매 트랜잭션 팩트 테이블`), 이름을 `POC_` 접두어로 ② `CONNECT BY`+`DBMS_RANDOM` 병렬 데드락 ORA-12860 → 세션 병렬 끔 ③ identity 1부터 가정 → ORA-02291 → ROW_NUMBER 매핑.
**남은 정리**: 첫 시도가 만든 빈 테이블 `ADMIN.STORES` 가 남아 있다 — DROP 은 확인 사항이라 사용자에게 물었다.


## 4-66. 「라이브 데모」(문서 영향분석) · Graph 재편 — 설계서 초안과 RDF 기술 확인. 코드는 바꾸지 않음 (2026-12-17, Fable 5.2) — 사용자 요청 "워크샵 시연용 메뉴를 설계부터, 다른 메뉴의 균형도 같이"

**무엇을**: 2027-01-06(잠정) 워크샵에서 쓸 새 메인 메뉴와 그에 딸린 메뉴 재편을 설계했다. 정본은 `docs/design/09_라이브데모_Graph재편_설계서.md`(초안, 사용자 확인 전).

- 옛 「AI Agent」 자리에 **「라이브 데모」** — 누르면 고르는 목록(DB 의 `LIVE_DEMO` 에서 읽는다 — 고객 이름을 저장소에 적지 않으려고): 고객 데모(영향 분석 · 세 방식 비교 · 문서) / AI Agent(지금 화면 그대로).
- 문서 영향분석 = 외부 규범 문서가 바뀌면 영향 받는 내부 조항을 찾고 고칠 방향을 안내. 시연의 중심은 **「자연어 처리만」 · 「벡터 검색 포함」 · 「온톨로지 함께」 세 칸 비교**. 외부 문서는 공개된 실제 문서, 내부 문서는 가상(PDF 만).
- 메인 메뉴 「Property Graph」 → **「Graph」**, 서브 메뉴 [Property Graph | RDF]. RDF = 정의 · 트리플 · 추론 전후 비교 · 2D 그래프(3D 없음). 데이터는 라이브 데모가 만든 문서 온톨로지 + 작은 표본 그래프.
- 라이브 데모가 올린 문서는 ② Vector Search 에도 올린 문서로 보인다(같은 `DOCUMENTS` · `DOC_CHUNKS`).
- ① NL2SQL 예시 질문을 프로필별 묶음으로 보이기(지금도 DB 에서 프로필 패턴으로 걸러 보이지만 묶음이 안 보이고, `%SSB%` 10건은 맞는 프로필이 없다).

**RDF 기술 확인(이 DB 에서 실행, 시험용 네트워크 `ZZT_RDFCHK` 를 만들고 모두 지웠다 — 남은 오브젝트 0)**:

| 항목 | 결과 |
|---|---|
| `SEM_APIS`(= `MDSYS.RDF_APIS` 의 공개 동의어) 네트워크 · 그래프 만들기 | 된다 — 18초 · 2초. 테이블스페이스 `DATA`. 부속 오브젝트 약 140개가 `<네트워크>#…` 로 생긴다 |
| 트리플 넣기 | 뷰 `"<NET>#RDFT_<그래프>"` 에 `SDO_RDF_TRIPLE_S('<그래프>', s, p, o, 소유자, 네트워크)` INSERT — 3,499건 8.7초 |
| 추론 | RDFS · OWLPRIME · OWL2RL 모두 된다. 36건에서 13~22초, 3,535건에서 18~24초(고정 시간이 크다). 원본이 바뀌면 `INVALID`, 같은 이름으로 다시 만든다 |
| **SPARQL 조회 `SEM_MATCH` · 갱신 `UPDATE_RDF_GRAPH` · `SPARQL_TO_SQL`** | **Java 를 켜기 전에는 안 됐다 — `ORA-29538: Java not installed`.** ADB 는 Java 가 기본으로 꺼져 있다. 켜기 = ADMIN 이 `DBMS_CLOUD_ADMIN.ENABLE_FEATURE('JAVAVM')` + 재시작, 한 번 켜면 못 끈다(Oracle 문서). 사용자 결정 사항 |
| Java 없이 읽기 | 원본 `"<NET>#RDFM_<그래프>"` · 추론 `"<NET>#RDFI_<추론>"` 뷰를 `"<NET>#RDF_VALUE$"` 와 조인 — 영향 조항 읽기 38ms, 재귀 SQL(단계 수) 31~53ms |

`SEM_MATCH` 의 SPARQL 문장은 바인드 변수로 못 넘긴다(`ORA-20000 … must be a non-null compile-time constant`) — Java 를 켜더라도 리터럴로 조립해야 한다.

**같은 날 저녁 Java 를 켰다**(사용자 결정 — 한 번 켜면 못 끈다): 앱 계정으로 `DBMS_CLOUD_ADMIN.ENABLE_FEATURE(feature_name => 'JAVAVM')`(바로 끝남) → OCI 콘솔에서 DB 다시 시작(UTC 08:21 에 다시 뜸) → `DBA_REGISTRY` 의 JAVAVM 이 LOADING 이다가 약 2분 30초 뒤 VALID → 그 직후 40초쯤은 `SEM_MATCH` 가 `ORA-29540: class oracle/spatial/rdf/server/SQLEntryPoints does not exist`, 그 뒤 돌았다. 켠 뒤 확인: `SEM_MATCH`(추론 없이 · RDFS · OWLPRIME · 경로 `:basedOn+` · 한글 라벨 FILTER) 새 문장 첫 실행 0.1~3.5초 · 다음부터 7~8ms, `UPDATE_RDF_GRAPH` 250ms, `SPARQL_TO_SQL` 됨. Mac 과 운영 VM 의 앱은 스스로 다시 붙었고 벡터 검색 · Select AI 가 돈다(다시 시작 뒤 첫 벡터 검색 15초 — 모델을 다시 올린다). 시험용 네트워크는 또 지웠다(남은 것 0). Java 패치가 도는 정기 점검 시간에는 Java 호출이 `ORA-29548`(Oracle 문서).

**설계의 결론**: 화면에 보이는 질의는 **SPARQL**(영향 따라가기 · 추론 전후 비교 · Graph › RDF 의 SPARQL 화면), 트리플 표 · 건수 · 이웃 읽기와 SPARQL 이 Java 오류로 실패했을 때는 **뷰를 SQL 로 읽는 길**. 반영은 "원본 그래프를 비우고 테이블(`DI_*`)에서 다시 넣은 뒤 추론을 다시 만든다"(30초 안팎, SSE).

**안 한 것 · 미정**: Select AI 가 RDF 질의를 만드는지, Agent 의 사용자 함수 툴(주 경로가 아니라 미뤘다), 조항 1,000개 규모의 SPARQL 속도. 「자연어 처리만」 의 정의 · 시나리오와 문서 · SSB 예시 질문 10건을 지울지 · 운영 배포 시점은 사용자와 정한다(설계서 12절). 고객과 시나리오에 관한 메모는 `docs/_private/doc_impact_workshop/00_기준서.md`(git 제외) 12절.


## 4-67. 메뉴 뼈대 — 「Graph」 = [Property Graph | RDF] · 「라이브 데모」(데모 목록 · AI Agent 이동) · 옛 주소 넘기기 (2026-12-17, Fable 5.2) — 설계 09 의 1단계

**바뀐 것**(기존 화면의 기능은 그대로, 자리와 주소만):

| 전 | 후 |
|---|---|
| 메뉴 「Property Graph」 `/graph?sub=explore\|ask\|pgq` | 메뉴 **「Graph」** `/graph?sub=pg&part=explore\|ask\|pgq` — 서브탭 [Property Graph \| RDF], 옛 서브탭 셋은 안쪽 나눔(세그먼트). **RDF 는 자리만**(들어올 내용 5가지) |
| 메뉴 「AI Agent」 `/agent?sub=define\|run\|history` | 메뉴 **「라이브 데모」** 를 누르면 목록 → `/live?demo=agent&sub=…`(화면 그대로) |
| 없음 | `/live?demo=docimpact&sub=impact\|compare\|docs` — **문서 영향분석, 자리만**(서브탭마다 들어올 내용 · 구축 단계) |

- 옛 주소는 라우터가 넘긴다(`/agent` redirect · `/graph` 의 `beforeEach` — `run` · `view` · `source` · `focus` 그대로). 생산성 › OCI 환경 모니터링의 [그래프] 는 새 주소로 간다.
- **데모 목록은 DB 의 `LIVE_DEMO`**(`sql/setup/62_live_demo.sql`, 이 DB 에 적용 — 시드는 중립 이름 둘). `GET /api/live/demos` — 표가 없거나 DB 에 닿지 않으면 코드의 기본 목록(`ready: false`). 시연에 쓸 이름은 `label` 만 고친다 — 비공개 스크립트 `docs/_private/doc_impact_workshop/live_demo_private.py`(`--reset` 이면 중립 이름으로)로 넣어 두었다. 주소에는 `demo_key` 만 실린다.
- 상단 메뉴의 펼침 목록(`TopNav.vue`)은 body 에 띄운다 — 메뉴 줄이 `overflow-x-auto` 라 안에 두면 잘린다. Esc · 바깥 누르기 · 화살표 키.
- `PageHeader` 에 `title` · `subtitle` · `icon` 을 줄 수 있다(한 메뉴 아래 화면이 갈리는 곳). `useSubTab` 에 넷째 인자 `path`(개발노하우 3.4 — KeepAlive 로 남은 페이지가 다른 메뉴의 같은 이름 값을 듣던 것).
- 기능 지도: 탭 `graph` 의 라벨 「Graph」, 탭 `agent` → `live`(「라이브 데모」), 딥 링크 8개를 새 주소로 + 「데모 고르기」.

**검증**: 단위 · 문서 테스트, ruff, `npm run build`, 타입 검사(기존 6건 그대로), 전체 pytest(아래), 화면(8247) — 옛 주소 다섯 가지가 새 자리로 · 목록 펼침과 고르기 · 마지막 데모 기억 · Vector 를 다녀와도 `/live…&sub=docs` 가 그대로 · OCI 모니터링 「질문」 을 다녀와도 Graph 의 나눔이 그대로 · [그래프] → 그 리소스가 펼쳐짐 · RDF 를 보고 와도 3D 가 그대로 · 콘솔 오류 0.

**아직**: 운영 VM 배포 안 함(사용자와 시점을 정한다 — 배포 전의 운영 화면은 옛 메뉴 그대로 돌고, 새 표 `LIVE_DEMO` 는 옛 코드가 읽지 않는다). 다음은 설계 09 의 2단계(`app/rdf.py` · 표본 그래프 · Graph › RDF).


## 4-68. Graph › RDF — 표본 그래프 · 정의 · 트리플 · 추론 전후 비교 · SPARQL (2026-12-17, Fable 5.2) — 설계 09 의 2단계

**만든 것**

| | 내용 |
|---|---|
| `app/rdf.py` | RDF 접근 한 곳. 네트워크 `DEMO_RDF` + 그래프 묶음(`sample` = `RDF_SAMPLE`, `pytest` = `PYTEST_RDF`)마다 원본 1 + 추론 2(RDFS · OWLPRIME). 읽는 길 둘(SPARQL = `SEM_MATCH`, SQL = 뷰 조인). `check_sparql`(SELECT · ASK 만) |
| `app/routers/rdf.py` | `/api/rdf/*` 7개 — meta · examples · triples · infer/compare · sparql · sample/create(SSE) · sample/drop |
| 화면 | `pages/graph/GraphRdf.vue` + `pages/graph/rdf/` 넷(`&part=define|triples|infer|sparql`) + `stores/rdf.ts` · `lib/rdf.ts` |
| 표본 | 지어낸 규범 문서 다섯 건, 트리플 54건 — 문서 종류의 계층 · 「근거한다」 의 하위 관계 둘 · 전이 · 정의역 · 주제 계층 |
| DB | **네트워크 `DEMO_RDF` 와 표본 그래프를 이 DB 에 만들었다**(48초: 네트워크 12 · 그래프 1.4 · 트리플 0.25 · RDFS 23 · OWLPRIME 12). 추론 239건(우리 것 39) · 26건 |

**실측**: 트리플 표(SQL) 90~115ms · SPARQL 첫 실행 0.1~2.5초, 다음 0.1~0.3초 · 추론 비교 네 예시의 건수 0→4 · 1→3 · 1→3 · 0→5(테스트가 지킨다).

**검증**: 단위 7 · 통합 5(전용 묶음을 만들고 지운 뒤 표본의 건수가 그대로인지까지), 전체 pytest, ruff, `npm run build`, 타입 검사(기존 6건 그대로), 화면(8247) — 정의의 상태 · 트리플의 술어 단추 · 찾는 말 · 추론 OWLPRIME · 추론 비교의 「추론」 표시 2줄 · SPARQL 예시와 바뀐 SQL · 고치는 문장 거부 · Property Graph ↔ RDF 를 오가도 각자의 나눔이 그대로 · 콘솔 오류 0.

**아직**: 2D 그래프(5단계) · 라이브 데모의 문서 온톨로지 고르기(3단계 뒤) · 운영 VM 배포(사용자와 시점을 정한다 — DB 의 표본 그래프는 이미 있으니 배포하면 바로 보인다). 다음은 3단계(DI 테이블 · 올리기 · 조항 · 관계) — **시나리오와 문서가 정해져야 한다.**

**운영 배포**(2026-12-19, 사용자 지시 「지금 배포」): `/opt/db26ai/deploy.sh` exit 0 — VM HEAD 5c4dffa → 2aacdf9, health ok · DB 연결. VM 이 12-07 판이었으므로 4-64 · 4-65 의 ② Vector 변경(질문 다듬기 · 재정렬 · 문서 고르기 · 시연 카드 · 근거 따라가기)도 이때 같이 올라갔다. VM 안에서 확인: `/api/live/demos` ready · 두 줄(docimpact · agent), `/api/rdf/meta` ready · Java VALID · 원본 54 · RDFS 239 · OWLPRIME 26(모두 VALID), 추론 비교 네 예시 0→4 · 1→3 · 1→3 · 0→5, 고치는 SPARQL 400, 트리플 표 54건 62ms, 시연 카드 13장, 기능 지도에 `/live` · `sub=rdf` 가 있고 옛 `/agent?` 주소 없음, 화면 셸 `/live` · `/graph` 200, 바깥 HTTPS 401(basic_auth). 이어서 사용자 요청으로 운영 화면을 브라우저(이미 로그인된 Chrome)로 열어 봤다: RDF 네 화면(정의 54 · 239 · 26, 트리플, 추론 `run=1` 0건 → 4건, SPARQL `run=1` 5줄), 「라이브 데모」 펼침 목록 두 줄, 문서 영향분석(자리만), 옛 주소 `/agent?sub=history` → `/live?demo=agent&sub=history` · `/graph?sub=explore` → `sub=pg&part=explore`, 검색 · RAG 의 시연 카드, 메뉴를 오간 뒤에도 Graph 가 보던 화면(RDF › 트리플)을 그대로 든다, 콘솔 오류 0.


## 4-69. 문서 변경 영향도 분석 — 온톨로지와 가상 문서 묶음 설계, DB 실측. 코드는 바꾸지 않음 (2026-12-22, Fable 5.2) — 사용자 요청 "가상의 문서와 온톨로지 구성을 별개로, 어렵고 중요한 것부터 정밀하게 설계"

**무엇을**: 사용자가 방향을 정했다 — ① 받을 문서와 관계없이 **우리가 지어 만든 가상 문서와 온톨로지로 하는 데모를 따로** 만든다(「라이브 데모」 목록의 줄 둘: 가상 문서 묶음, 받은 문서 묶음. 엔진과 화면은 같다) ② **핵심은 온톨로지** — 벡터 검색의 답보다 나은, 온톨로지가 있어야만 나오는 답(글에 드러나지 않는 문서 사이의 관계)이 결과에 있어야 한다. 이것이 프로젝트가 끝날 때까지의 기준이다. 기능 이름은 「문서 변경 영향도 분석」.
정본은 **`docs/design/10_문서영향분석_온톨로지_설계서.md`** — 09 의 4.1(관계 종류) · 5절(RDF 온톨로지) · 9.2(영향 분석)를 대신한다. 메뉴 · 화면 뼈대 · Vector Search 연계는 09 그대로.

**설계의 뼈대**

| | 내용 |
|---|---|
| 온톨로지가 있어야만 나오는 답 | 열두 가지(여러 단계 영향 · 정의 의존 · 수치 정합 · 공백 · 범위로 거르기 · 소관과 승인 · 번호 이동 · 내부 불일치 · 고치는 순서 · 시행일 · 준용과 예외 · 해당 없음). 축소판 그래프에서 전부 질의로 확인(설계서 부록 A) |
| 추론 | **OWL2RL 하나, 사용자 규칙 없이, 숨은 한 단계 관계만**(하위 관계 올림 · 속성 사슬). 여러 단계는 SPARQL 경로 `(:directlyDependsOn\|^:partOf)+`. 근거는 `PROOF=T` 로 DB 가 남긴다 |
| 층 | 그래프를 나눈다 — 온톨로지 · 구조 · 관계(규칙) · 관계(LLM)는 추론에 넣고, 속성과 변경 사건은 추론 밖에 두어 그래프 묶음으로 함께 묻는다 → 개정판을 올릴 때 추론을 다시 하지 않는다 |
| 정밀도 | 관계는 가장 잔 단위(항 · 호)에, 구조는 `partOf` 만. 형제 항만 인용한 조문은 영향이 아니다 |
| 등급과 출처 | 반영(내용 · 정의 관계만) / 확인(인용을 거침), 따로 「LLM 이 읽어 낸 관계에 기댐」 표시 |
| 가상 문서 | 실제 외부 규범의 실제 개정 + 지어 만든 자산운용사의 내부 문서 31건(조 약 520개). **정답을 먼저 정하고 글로 푼다**(표시가 든 원고 → 글 + 정답). 실행 그래프는 글에서 뽑은 것, 정답은 정답표에만 |

**DB 실측**(시험 그래프 `ZT…` 를 `DEMO_RDF` 안에 만들고 **모두 지웠다** — 남은 것 0, 표본 그래프 54 · 239 · 26 그대로 `VALID`. 자세한 표는 설계서 3절, 함정은 개발노하우 3.2 의 네 줄)

- 조문 수준 전이 추론(조문 단위 약 6,700 · 트리플 약 27,000): **25분 · 20분 제한 두 번 모두 끝나지 않음** → 한 단계 추론으로 바꿔 177초, 경로 질의 첫 실행 1.5~3.3초 · 다시 23~26ms(앱의 너비 우선 탐색과 결과 같음).
- OWLPRIME 은 속성 사슬을 안 한다(OWL2RL 만). `owl:sameAs` 는 질의에 반영 안 됨. 사용자 규칙이 있으면 `PROOF` 거부.
- 증분 추론(`INC=T`): 36건 더하고 33.5초. 한 건 지우면 `INVALID` → 전체 다시 204초. 낡은 상태에서는 `index_status` 를 줘야 질의가 된다.
- 그래프 묶음(`CREATE_RDF_GRAPH_COLLECTION`)으로 추론 밖 그래프까지 한 이름으로 묻는다. 근거를 잎까지 푸는 데 42~132ms.

**고친 문서**: 설계서 10(새로) · 09 머리에 가리킴 한 줄 · `CLAUDE.md`(RDF 의존성 줄) · `docs/README.md` · 개발노하우 3.2. **코드와 DB 는 그대로다**(시험 그래프는 지웠다).

**다음**(설계서 12절 — 지금 바로 할 수 있는 것은 1 · 2 · 4): ① 어휘를 코드로, 축소판 그래프와 열두 가지 질의를 테스트로 ② 원고 형식과 원고 → 글 · 정답 · PDF 도구 ④ 테이블과 규칙 쪽 뽑기(조문 나누기 · 인용 · 용어 · 숫자). ③ 시나리오의 정답 그래프와 원고는 **외부 문서의 앞뒤 판이 있어야** 한다.
**정할 것**(설계서 13절): 외부 문서 원문을 받는 길 · 가상 문서 원고를 공개 저장소에 둘지 · 받은 문서 묶음에서 LLM 으로 뽑기를 켤지. 실험 스크립트 · 로그 · 조사 원문은 `docs/_private/doc_impact_workshop/`(git 제외)의 `onto_lab/` · `research/` · `10_설계_작업노트.md`.
**작은 것**: 추론 그래프를 지우면 크기 0 의 그림자 표(`DEMO_RDF#RDF_RI_SHAD_n$`)가 휴지통에 남는다(통합 테스트의 `PYTEST_RDF` 도 돌 때마다 둘씩) — 자리를 차지하지 않아 그대로 두었다.


## 4-70. 문서 변경 영향도 분석 — 그래프 층을 코드로, 원고 도구. 규모 추론 23~25분 → 2분 30초 (2026-12-23, Fable 5.2) — 사용자 요청 "읽어 와도 된다" 뒤 설계 10 의 작업 계획 1 · 2

**무엇을**: 설계서 10 의 12절(작업 계획) 가운데 **1(어휘를 코드로, 질의를 테스트로)과 2(원고 형식과 도구)**. 그 앞에 외부 공개 문서의 앞뒤 판을 공개 화면에서 읽어 와(사용자 승인 — 협회 법규정보시스템과 국가법령정보센터의 정해 둔 범위만. 받은 글은 `docs/_private/` 에만 둔다) 개정 시나리오를 원문 대조로 확정했다(설계서 8.2 · 9절, 커밋 `6feec96`). **API 와 화면은 아직 없다.**

| 파일 | 무엇 |
|---|---|
| `app/di_onto.py` | 어휘의 정본 — 종류와 관계의 계층, 속성 사슬 11, 전이 4, 대칭 1, 역 2, 한글 이름표(트리플 239건), 어휘의 판 |
| `app/di_facts.py` | 사실을 층별 트리플로(구조 · 관계(규칙) · 관계(LLM) · 속성 · 변경). 층은 그 사실을 얻은 방법으로 정한다 |
| `app/di_graph.py` | 한 문서 묶음 = 그래프 여섯 + 추론 하나(OWL2RL, `INC=T,PROOF=T`) + 그래프 묶음. 만들기 · 더하기 · 층 바꾸기 · 끊긴 만들기의 마무리 · 상태 · 질의 · 근거 · 한 단계 관계 · 지우기 |
| `app/di_queries.py` | 질의 29개(답 22 + 도움 7)와 질의의 규칙 넷 |
| `app/di_paths.py` · `app/di_scope.py` | 경로 풀기(영향 범위 · 단계 수 · 등급 · 길 — DB 의 경로 질의와 같은 답)와 적용 범위로 거르기 · 「해당 없음」 |
| `app/di_sample.py` | 지어낸 표본 묶음(외부 문서 넷 「…(예시)」 · 내부 문서 일곱 · 개정 셋 · 변경 14개)과 지문 |
| `app/di_manuscript.py` · `scripts/di_make_pdf.py` · `sql/seed/doc_impact_sample/` | **원고 도구** — 표시가 든 원고(한 파일 = 한 문서의 한 판)에서 글 · 정답(층별 사실) · 변경 사건 · 견줄 기록을 낸다. PDF 로 찍고 다시 뽑아 원고와 견준다. 표본 원고 14판이 손으로 적은 표본과 같은 사실을 낸다 |
| `tests/test_di_units.py`(61) · `tests/test_di_manuscript.py`(43) · `tests/test_di_graph.py`(35) | 앞의 둘은 DB 없이. 셋째는 `DI_GRAPH_TEST=1` 일 때만(5분쯤 — 전용 묶음 `PYTEST_DI` 를 만들고 지운다). 어휘 · 질의 · 표본을 고치면 단위 테스트의 지문(`VERIFIED_IN_DB`)이 떨어져 통합 테스트를 다시 돌리라고 알린다 |

**설계에서 바뀐 것**(코드로 옮기며 DB 에서 다시 재서 — 설계서 3.3 의 결정 · 3.4)

- **추론을 둘로 나눈다.** 다 넣고 한 번에 하는 OWL2RL 추론은 트리플 2만 7천 건에서 **1,386 · 1,425 · 1,478초**(세 번)였다. 시간의 92% 이상이 추론 엔진의 문장 하나(하위 관계 규칙 SPO)이고, 그 문장의 `NOT EXISTS` 가 안티 조인으로 풀리지 않아 작업 표(줄 3만, 크기 280MB)를 후보 줄마다 통째로 읽는다. 통계 · 힌트 옵션 · 숨은 파라미터 · `RAW8` · `DOP` 로는 못 고쳤다. **어휘만 넣고 한 번, 사실을 다 넣고 더한 만큼만 한 번**으로 부르면 18 + 139초(코드의 `build` 로 규모 묶음 전체 228초)이고 만드는 것은 같다(추론 29,520건 · 관계 25종의 건수 · 답 38개 · 근거). 앞서 설계서에 적은 「610초」 는 끊긴 실행에서 읽은 값이라 거뒀다.
- **증분 추론의 근거는 그래프 번호가 다르게 적힌다.** 더한 만큼만 한 추론은 새로 넣은 사실을 근거(`EXPLAIN`)에 추론 그래프의 번호로 적는다. 번호로 잎의 층을 정하던 코드는 LLM 에 기대는 관계를 530개가 아니라 482개로 셌다(오류 없이). 잎의 층은 그 사실을 층 그래프에서 찾아 정한다. 통합 테스트의 근거 단언 다섯이 떨어져서 알았다.
- 요건끼리의 「받는다」 는 전이로 닫지 않고 경로로 묻는다(추론 밖의 변경 층에 든 사실이 닫힘에서 빠졌다). 범위는 사슬로 물려받지 않고 앱이 거른다(가까이 적힌 것이 이긴다). 윗단위가 스스로 기대는 것은 아랫단위가 물려받는다(`within` + 사슬 셋).
- 경로 질의는 `ALL_MAX_PP_DEPTH(0)`(없으면 열 걸음에서 말없이 잘린다). 질의의 규칙 넷(술어를 변수로 두지 않는다 · 문서의 종류 조건은 한 곳에서만 · 경로가 든 질의에 다른 조인을 붙이지 않는다 · 힌트를 쓰지 않는다). 추론 밖의 층은 DML 한 트랜잭션으로 바꾼다. 만든 뒤 통계.

**DB**: 시험 묶음(`PYTEST_DI…`, 규모 `PYTEST_DIV…`)을 만들어 쟀고 **모두 지웠다**(`DEMO_RDF#…PYTEST…` 0). 표본 그래프 `RDF_SAMPLE` 54 · 239 · 26 그대로 `VALID`. 앱의 표와 데이터는 그대로다.

**확인**: 통합 테스트 35개 통과(5분) · 그래프 층 단위 61 · 원고 43 · 전체 pytest · ruff. 규모에서 코드의 `build` 로 만든 묶음의 답이 한 번에 추론한 묶음과 같다(표적 19개의 전체와 내용 38개, 다른 것 0), 앱의 경로 풀기 = DB 의 경로 질의(19/19), 근거의 잎을 못 찾은 것 0.

**고친 문서**: 설계서 10(3.2~3.4 · 4.4 · 5.2 · 6.3 · 8.4 · 13 · 14 · 부록 B) · `CLAUDE.md`(모듈 표 · 테스트 명령 · RDF 의존성 줄) · 개발노하우 3.2(열 줄) · 3.4(두 줄).

**다음**(설계서 12절): **3 시나리오의 정답 그래프와 원고**(외부 원문의 앞뒤 판은 읽어 두었다 — 비공개 폴더. 가상 회사의 내부 문서를 정답 먼저 정하고 원고로 쓴다. 실제 규범의 글이 들어가므로 이 원고는 공개 저장소에 두지 않는다) → **4 테이블과 규칙 쪽 뽑기**(조문 나누기 · 인용 · 용어 · 숫자 — 원고의 `records` 가 채점 기준) → 5 그래프 반영 … 문서를 DB 에 올리면 운영 화면의 Vector Search 목록에도 보인다(같은 DB) — 올리기 전에 알린다.
**정할 것**(먼저 꺼내지 않는다 — 설계서 13절): 가상 문서 원고를 공개 저장소에 둘지 · 받은 문서 묶음에서 LLM 으로 뽑기를 켤지.
**재는 동안의 규칙**: 저장소의 `.py` 를 저장하면 개발 서버가 다시 떠 같은 DB 의 CPU 를 쓴다 — DB 시간을 재는 동안과 통합 테스트가 도는 동안에는 `.md` 만 고친다(개발노하우 3.4).


## 4-71. 문서 변경 영향도 분석 — 시나리오 B 의 정답 그래프와 원고. 실제 구조의 묶음에서 다시 재고 그래프 층을 보완 (2026-12-23, Fable 5.2) — 설계 10 의 작업 계획 3

**무엇을**: 설계서 10 의 12절 가운데 **3(시나리오 B 의 정답 그래프와 관련 문서의 원고)**. 외부 문서 둘의 앞뒤 판(실제 글)과 가상 회사의 내부 문서 여덟을 원고 12편으로 쓰고, 기대 답을 먼저 적은 뒤, 원고에서 나온 정답 그래프를 DB 에 만들어(시험 전용 묶음) 정답표를 뽑아 견줬다 — **모두 맞았다**(설계서 9.4). **원고와 정답표는 공개 저장소에 없다**(`docs/_private/doc_impact_workshop/corpus/` · `11_시나리오B_정답설계.md` — 외부 원고에 실제 규범의 글이 들어 있다). 저장소에 들어간 것은 그 과정에서 보완한 그래프 층과 원고 도구다(커밋 `49d4ac0` · `01dda42`). **API 와 화면은 아직 없다.**

**묶음과 답**(설계서 9.4): 원고 12편, 조문 단위 1,282개(내부 문서의 단위 224개), 한 단계 관계 623개, 추론이 만든 것 5,080건, 만들기 160초. 변경 15개(신설 10 · 번호 이동 3 · 개정 2). 새 의무 일곱 가운데 이미 받는 내부 요건이 있는 것 넷과 공백 셋 · 값 변경(3영업일 → 7영업일)의 판정 여섯(고쳐야 함 넷, 맞음 하나, 값을 맡긴 것 하나) · 옛 번호로 인용한 내부 단위 넷 · 새 약칭과 같은 것을 가리키는 내부 용어와 그것을 쓰는 단위 11개 · 신설 항이 예외를 둔 항에 기대던 내부 단위 40개(29개는 다른 규칙으로는 나오지 않는다) · 가장 먼 영향 5단계.

| 보완 | 잰 것(까닭) | 코드 |
|---|---|---|
| 경로의 깊이를 재서 묻는다 | 한도 없는 영향 질의 하나가 21초(다시 실행해도), 그래프에서 잰 깊이 12 로 같은 답이 0.09초. 깊이는 걸음 수라 하나 적게 주면 가장 먼 것이 말없이 빠진다 — 어림한 값은 주지 않는다. 「반영」 경로는 반대였다(한도 없이 0.12초, 잰 깊이로 1.4초) — 가장 느린 경우를 막는 쪽으로 두었다 | `di_paths.path_depth` · `di_graph.select(depth=)` · `Query.path` |
| 개정으로 새로 적힌 관계가 가리킨 것(영향의 다섯째 규칙) | 신설 항이 「제1항에도 불구하고」 라고 적으면 제1항에만 기대던 조문은 새 항과 형제라 넷으로는 영향이 아니다 — 실무에서는 먼저 볼 조문이다. 변경 층의 관계는 추론이 올리지 않아 글에 적는 이름으로 묻는다. 한 층에 개정이 여럿이어도 갈리게 변경 사건이 대상을 가리킨다. 있던 단위를 고치며 새로 적은 인용도 같다 | 어휘 `newlyRefersTo`(트리플 240건) · `added_basis`(변경 층만) · `di_paths.added_bases` · `basis_kind`(제한 · 보충 · 가리킴) · 원고 도구의 `Change.refers` |
| 이미 받는 요건 · 받는 내부 용어 · 같은 종류끼리만 견주기 | 새 의무라고 모두 공백이 아니다(일곱 가운데 넷은 이미 받는 내부 요건이 있다). 새 약칭은 이름이 다른 내부 용어와 같은 것이었다. 기한과 통보 기한처럼 종류가 다른 값은 견주지 않는다 | `covered` · `term_adopters` · `inconsistent` · 원고 표시 `covered` |
| 둘 자리 후보를 앱으로 | 경로에 조인을 붙인 질의가 또 뒤집혔다 — 주제(같은 문장이 0.04초와 3.4~5초), 같은 조(0.3초 아래와 17초, 깊이를 주자 세 번이 10분 안에 끝나지 않았다). 재료만 묻고 앱이 맞춘다(답은 같다 — 두 묶음에서 확인) | `di_paths.same_topic` · `same_article`. 질의는 33개가 됐다가 32개(답 23 + 도움 9) |
| 서로 인용하는 고리 | 서식이 매뉴얼의 절을 근거로 삼고 그 절이 서식을 가리킨다. 고리 위의 단위를 표적으로 주면 DB 의 경로 질의가 표적 자신도 돌려준다(이 묶음에서 64개가 고리 위). 표본에는 고리가 없어 「DB = 앱」 이 늘 맞았다 | `di_paths.without_self` · 통합 테스트에 서로 인용하는 조 둘 |
| 원고 도구 | 실제 규범의 글을 원고로 옮기며 더한 것: 편과 관의 머리, 날짜가 다른 부칙, 따옴표 안의 이름(용어를 쓴 것이 아니다), 있던 단위에 새로 적은 인용, **제어 문자 거부**(받은 글의 깨진 글자 한 자가 그 문서의 PDF 검사를 떨어뜨렸다) | `app/di_manuscript.py` |

**DB**: 시험 묶음(`PYTEST_DIB` — 시나리오 B, `PYTEST_DIS` — 표본 사본, 통합 테스트의 `PYTEST_DI`)을 만들어 쟀고 **모두 지웠다**(이름에 PYTEST 가 든 객체 0). 표본 그래프 `RDF_SAMPLE` 54 · 239 · 26 그대로 `VALID`. **문서는 DB 에 올리지 않았고** 앱의 표와 데이터는 그대로다.

**확인**: 통합 테스트 39개 통과(5분쯤) · 그래프 층 단위 72 · 원고 54 · 전체 pytest · ruff. 시나리오 B 의 묶음에서 — 변경 15개마다 DB 의 경로 질의 = 앱의 경로 풀기(전체 · 「반영」 · 아랫단위), 잰 깊이의 답 = 한도 없는 답, 고리 위의 64개 모두에서 표적 자신을 빼면 같다, 앱이 맞춘 둘 자리 = 옛 질의의 답(56줄). 원고 12편의 PDF(132쪽)에서 다시 뽑은 글이 원고와 맞다.

**남긴 것**(있는 그대로):
- 느린 채 둔 것 — 표적 하나의 아랫단위에 기대는 것(`below_of`, 닿는 것이 111개인 표적에서 3초 안팎), 「반영」 경로의 잰 깊이(1.4초), 같은 문장이 접속에 따라 0.08초와 4.4초. 까닭은 확인하지 못했다. 엔진(계획 8)에서 제한 시간과 앱의 경로 풀기(같은 답)로 받친다 — 설계서 13절 11 · 12.
- 범위로 거르기와 「해당 없음」 은 실제 구조의 묶음에서 보지 못했다. 시나리오 B 의 원고에는 범위 표시가 없다(답의 종류에 범위가 없다). C · A · E 의 원고에서 단다.
- 정답은 원고의 표시에서 나온 것이다. 같은 PDF 에서 규칙과 LLM 이 얼마나 뽑아내는지는 계획 4 · 6 에서 잰다.
- 외부 문서 둘의 표시(인용 · 용어)는 이 시나리오에 닿는 조문까지만 달았다. 그 밖의 조문끼리의 인용은 계획 4 에서 규칙으로 뽑아 채운다(정답표의 줄 수가 늘 수 있다).
- 전체 pytest 는 두 번째 실행의 값이다 — 첫 실행은 도는 중에 `.py`(비공개 폴더의 도구)를 저장해 개발 서버가 다시 떠서 멈췄다. `docs/_private/` 아래의 `.py` 도 감시된다(개발노하우 3.4).

**고친 문서**: 설계서 10(3.4 의 ⑨ · 4.10 · 4.11 · 5.1 · 8.4 · 9.1 · **9.4(새로)** · 12 · 13 · 14 · 부록 A) · `CLAUDE.md`(모듈 표) · 개발노하우 3.2(다섯 줄).

**다음**(설계서 12절): **4 테이블과 규칙 쪽 뽑기**(조문 나누기 · 인용 풀기 · 용어 · 요건의 숫자 — 원고의 `records` 가 채점 기준, PDF 에서 뽑은 글의 제어 문자를 걷어낸다) → 5 그래프 반영 → 6 LLM 쪽 뽑기 → 7 판 견주기(있던 단위에 새로 적힌 관계를 가려 변경 사건에 싣는다) → 8 영향 분석 엔진(묶음마다 깊이를 재서 들고 있기 · 다섯째 규칙을 따로 묶어 싣기 · 고리의 자신 빼기) … **앱의 새 표를 만들거나 문서를 DB 에 올리기 전에 사용자에게 알린다**(올린 문서는 운영 화면의 Vector Search 목록에도 보인다 — 같은 DB).
**정할 것**(먼저 꺼내지 않는다 — 설계서 13절): 가상 문서 원고를 공개 저장소에 둘지 · 받은 문서 묶음에서 LLM 으로 뽑기를 켤지 · 한 묶음에 같은 문서의 개정을 여럿 담을지(11 에서 재 보고).

## 4-72. 문서 변경 영향도 분석 — 올린 글에서 규칙으로 뽑기와 정답과 견주기, 표의 정의 (2026-12-23, Fable 5.2) — 설계 10 의 작업 계획 4 의 앞부분

> 이 절의 「DB 는 건드리지 않았다」 · 「남은 것」 은 그때의 상태다 — 같은 날 표를 만들고 넣었다(4-73).

**무엇을**: 설계서 10 의 12절 가운데 **4(테이블, 조문 나누기, 인용 풀기, 용어, 요건의 숫자 — 규칙 쪽 전부)** 에서 DB 없이 되는 것 전부. PDF 에서 글의 줄을 읽고 → 조문 단위로 나누고 → 인용을 풀어 관계의 종류를 정하고 → 용어와 쓰는 자리 → 요건의 숫자와 규칙이 잇는 이행 → 역할과 범위의 후보까지 뽑고, 원고의 정답과 견줘 품질 표를 낸다. 표의 정의는 파일로 썼다. **DB 는 건드리지 않았다** — 표를 만들고 뽑은 것을 넣는 길(올리기)은 남았다. API 와 화면도 아직 없다.

| 무엇 | 파일 |
|---|---|
| PDF 에서 글의 줄(자리로 「넘어온 줄」 을 가린다) | `app/di_pdftext.py` |
| 줄 → 조문 단위의 나무(너그럽게) | `app/di_split.py` |
| 인용 풀기와 관계의 종류 | `app/di_cite.py` |
| 용어 · 쓰는 자리 · 역할과 범위의 후보 | `app/di_terms.py` |
| 요건의 숫자 · 규칙이 잇는 이행 | `app/di_reqs.py` |
| 묶음 단위로 뽑기 · 정답과 견주기 | `app/di_extract.py` · `scripts/di_extract_check.py` |
| 표의 정의(스무 개)와 원복 — **DB 에 적용 전** | `sql/setup/63_doc_impact_tables.sql` · `64_…_rollback.sql` |
| 단위 테스트(DB 없이, 44개) | `tests/test_di_extract.py` |

**잰 것**(설계서 6.4 의 표 — 원고를 PDF 로 찍고 앱과 같은 길로 다시 읽어 뽑았다. 원고의 글에서 바로 뽑아도 같다): 표본 묶음(판 14)과 시나리오 B 묶음(판 12, 비공개 원고)에서 조문 단위 103 / 103 · 2,382 / 2,382, 인용 22 / 22 · 162 / 162(내부 문서에서 뽑은 것의 정밀 13 / 13 · 87 / 88, 관계의 종류까지 같은 것 18 · 155), 용어 정의 8 / 8 · 6 / 6, 쓰는 자리 9 / 11 · 225 / 225, 요건의 숫자 16 / 16 · 27 / 27, 규칙이 잇는 요건 1 / 1 · 5 / 5. PDF 26편을 읽고 뽑는 데 4초쯤.

**이 숫자를 읽을 때**: 규칙을 **그 두 묶음의 정답을 보며 다듬은 뒤**의 값이다 — 처음 보는 문서의 품질이 아니다. 나머지 원고(11번)와 받은 문서에서는 규칙을 고치기 전에 먼저 재서 남긴다. 외부 문서는 정답의 표시가 일부라 정밀을 재지 못했다(뽑힌 인용 서른 건을 눈으로 본 것이 전부).

**규칙으로 정한 것**(까닭은 설계서 6.1, 함정은 개발노하우 3.4 의 넉 줄).

- 조문 나누기는 너그럽게 — 번호가 건너뛰어도 받고, 넘어온 줄일 수 있는 줄은 번호가 바로 다음일 때만 머리로 본다. 엄격한 것은 원고 도구(`di_manuscript`)다. 둘이 같은 나무를 낸다는 것을 테스트가 지킨다.
- 인용은 묶음의 판 전부를 한꺼번에 받아 글을 쓴 때의 판에서 푼다. 못 푼 것은 버리지 않는다(`outside` · `missing`).
- 관계의 종류 = 앞뒤의 말 + 문서의 위아래. 내부 문서가 윗문서의 조문을 가리키면 근거. 뜻으로만 갈리는 것(같은 문서 안의 「에 따른」)은 LLM 단계가 다시 본다 — 정답과 다른 11건이 모두 이것이다.
- 다른 문서의 용어: 회사 안의 말은 위에서 아래로 문서 전체, 외부 규범의 용어는 그 규범을 가리킨 조 안에서만.
- 요건은 숫자 표현까지. 값이 느슨해도 잇는다(어긋남을 찾는 재료).

**표의 정의에서 설계와 달라진 것**(설계서 6.2 에 적었다): 판마다 한 줄 + 정체성 열, `DI_TERM_REL` · `DI_SCOPE_DISJOINT` · `DI_TOPIC` · `DI_CLAUSE_TAG` 를 따로, 묶음 밖 문서를 가리킨 인용도 `DI_LINK` 에, 사람이 뺀 것은 `active = 0`, `DI_DOC.vec_doc_id` 로 ② Vector Search 의 문서와 잇는다.

**남은 것(4 의 나머지)**: ① 표를 DB 에 만든다(63번) ② 뽑은 것을 표에 넣는 모듈과 그 통합 테스트(전용 묶음을 만들고 지운다) ③ 표본 묶음을 올려 표에서 다시 읽은 것이 뽑은 것과 같은지. 그 뒤가 5(표 → 그래프). **표를 만들거나 문서를 올리기 전에 사용자에게 알린다** — Mac 과 운영이 같은 DB 다.

**검증**: `tests/test_di_extract.py` 44개 통과, `ruff check .` 통과, 전체 pytest 는 커밋 메시지에. `scripts/di_extract_check.py sql/seed/doc_impact_sample` 는 누구나 돌려 볼 수 있다(표본은 지어낸 것).

---

## 4-73. 문서 변경 영향도 분석 — 표 `DI_*` 를 만들고 가상 회사 묶음을 넣었다 (2026-12-23, Opus 5.6) — 설계 10 의 작업 계획 4 끝

**무엇을**: 사용자 승인(「만들어도 된다」) 뒤 `sql/setup/63` 을 DB 에 적용하고(문장 39개 — 표 20 · 인덱스 8 · 설명 11), 넣고 읽는 모듈 `app/di_store.py` 와 스크립트 `scripts/di_load.py` 를 만들어 시나리오 B 의 원고 묶음을 넣었다. 원고의 **정답은 넣지 않았다** — PDF 에서 규칙으로 뽑은 것만. 화면과 API 는 아직 없어 앱에서 보이는 것은 달라지지 않았다. ② Vector Search 의 문서(4건 · 조각 620개)와 표본 그래프(트리플 54건)는 그대로다.

| 묶음 `own`(그래프 머리 `DI_OWN`) | 줄 |
|---|---|
| 문서 판 / 조문의 정체성 / 조문 | 12 / 1,312 / 2,410(「삭제」 자리 28 포함) |
| 인용 | 878(묶음 안 · 묶음 밖 · 못 찾은 번호 모두) |
| 용어 / 용어끼리 / 쓰는 자리 | 104 / 76 / 700 |
| 요건의 숫자 / 규칙이 이은 것 | 146 / 5 |
| 역할 · 범위의 후보 | 401 |

**확인한 것**: 표에서 다시 읽은 것이 뽑은 것과 같다 · 표의 글과 사전으로 다시 뽑아도 같다 · 인용의 자리로 표의 글을 잘라 보면 878줄 모두 인용 문구와 같다 · 다른 묶음의 조문을 가리킨 인용 0 · 매뉴얼의 기한이 그것이 받는 지침의 기한보다 느슨한 한 건이 SQL 한 문장으로 나온다(원고에 일부러 넣어 둔 어긋남).

**정의를 적용하기 전에 고친 것**: 정체성을 가리키는 외래키 둘에 지울 때의 동작(묶음을 지우면 조문이 막았을 자리) · `DI_DOC.aligned`(정체성이 정해졌나) · `DI_CLAUSE.marker` · `DI_LINK.dst_version`. 통합 테스트 `tests/test_di_store.py`(전용 묶음 `pytest_store`, 6초)가 넣기 · 두 번 넣기 · LLM 과 사람이 손댄 것이 남는지 · 같은 판 거부와 갈아 끼우기 · 4만 자 글 · 지우기를 본다.

**다음은 7(판 견주기)이 5(표 → 그래프)보다 먼저다**: 앞뒤 판이 있는 계열 둘의 뒤의 판은 정체성이 비어 있다(`aligned = 0`, 조문 1,098줄). 정답 원고에 정체성이 있으니 견주기의 품질을 그것으로 잰다. 다시 넣으려면 원고를 PDF 로 찍고(`scripts/di_make_pdf.py`) `scripts/di_load.py … --replace` — LLM 과 사람이 넣은 것까지 지워진다(지금은 없다).

## 4-74. 문서 변경 영향도 분석 — 개정판 비교(버전 diff) (2026-12-23, Opus 5.6) — 사용자 요청 "7단계 시작"

**무엇을**: 같은 문서의 앞뒤 버전을 조문 단위로 비교하는 `app/di_diff.py` 를 만들고, 결과를 테이블에 저장했다(`app/di_store.py` 의 `put_diffs` · `read_diffs`). ① 번호가 밀려도 같은 조문을 잇는다(조문 ID) ② 신설 · 개정 · 삭제 · 번호 이동과 개정의 성격 ③ 앞뒤의 값과 이름, 새로 적은 인용의 대상, 시행일. DB · LLM 을 쓰지 않는다. 방식과 까닭은 설계 `docs/design/10` 6.5. API 와 화면은 아직 없다(10단계). 이때부터 새로 쓰는 글은 표준 IT 용어를 쓴다(버전 · 비교 · 추출 · 테이블 · 조문 ID — 사용자 지시). 옛 글의 「판 · 견주기 · 뽑기 · 표 · 정체성」 은 그 부분을 고칠 때 바꾼다.

| 측정 | 결과 |
|---|---|
| 규칙을 만들며 쓴 두 세트(개정 5건) | 조문 ID 1,124개, 변경 사건 29건, 성격 · 값 · 새 인용 모두 정답과 같음(PDF 에서도) |
| **처음 보는 실제 개정 쌍 7개**(변경 90건), 규칙을 고치기 전 | 찾음 86, 더 나온 것 0. 개정의 성격은 30건 가운데 같음 14 · 비워 둠 14 · 틀림 2 |
| 같은 쌍, 고친 뒤 | 찾음 90, 더 나온 것 0. 성격은 같음 26 · 비워 둠 4 · 틀림 0 (처음 보는 문서의 품질이 아니다) |
| 무작위로 고친 변형 450벌 | 이어야 할 조문 102,559 가운데 놓침 51 · 잘못 이음 7, 새 조문 14,618 가운데 옛 것에 잘못 이음 78 |

- 성격의 정답은 개발하면서 바뀐 글을 읽고 정한 것이다(업무 담당자의 확인이 아니다). 첫 측정의 출력은 비공개 폴더 `external/diff_first_run_20261223.txt`, 다시 재는 도구는 `ext_tools/diff_ext.py --score`.
- **DB 에서 바꾼 것**: 새 테이블은 없다. `DI_REVISION` 에 `layer` · `notes`, `DI_CHANGE` 에 `note` 를 더하고 두 열의 길이를 늘리고, 앞 버전을 가리키는 외래키를 `SET NULL` 로 바꿨다(두 테이블이 0건일 때 — 문장은 `sql/setup/63` 의 머리말). 문서 세트 `own` 을 새 규칙으로 다시 저장했다: 문서 10건 · 버전 12개(모두 `aligned = 1`) · 조문 2,410 · 조문 ID 1,322 · 용어 138 · 쓰는 자리 973 · 개정 2 · 변경 사건 15. ② Vector Search 의 문서와 표본 그래프, 운영 VM 은 건드리지 않았다.
- 추출 쪽에서 같이 고친 것: 괄호로 적은 용어 정의, 「ㆍ」 글머리표, 아랫단위까지 모두 삭제된 항, 나열된 보존 기간(「광고물은 5년 이상, 전자 기록은 3년 이상 보존」).
- 다시 확인하기: `./venv/bin/python scripts/di_extract_check.py <원고 폴더> [--pdf <PDF 폴더>]` · `pytest tests/test_di_diff.py`(1초 아래) · `pytest tests/test_di_store.py`(9초, 전용 세트).

**다음은 5 의 나머지**(테이블 → 그래프)였다 — 같은 날 했다(4-75).

## 4-75. 문서 변경 영향도 분석 — 테이블의 사실을 RDF 그래프에 반영한다 (2026-12-23, Opus 5.6) — 설계 10 의 작업 계획 5 끝

**무엇을**: 사용자 승인(「만들어도 된다」 — 새 그래프 `DI_OWN`) 뒤 테이블 `DI_*` 의 문서 세트를 RDF 그래프로 만드는 코드를 쓰고, 가상 회사 세트 `own` 을 실제로 반영했다. 화면과 API 는 아직 없다(10단계).

| 새로 생긴 것 | 하는 일 |
|---|---|
| `app/di_mapping.py` | 테이블의 행 → 층별 트리플(순수 함수). 문서마다 기준 버전 하나 + 그 뒤 개정에서 달라진 것 |
| `app/di_graph.py` 의 `sync` | 그래프에 든 사실과 비교해 가장 싼 방법으로 맞춘다(할 일 없음 · 마무리 · 층만 바꾸기 · 더하기 · 처음부터) |
| `app/di_store.py` 의 `read_snapshot` · `claim_graph` · `save_graph` … | 재료 읽기, 그래프의 상태(없음 · 만드는 중 · 최신 · 낡음 · 실패), 한 단계 관계의 저장 |
| `app/di_sync.py` · `scripts/di_sync.py` | 문서 세트 하나를 처음부터 끝까지. `./venv/bin/python scripts/di_sync.py own [--status \| --drop \| --rebuild]` |

| 그래프 `DI_OWN` | 건수 |
|---|---|
| 어휘 / 구조 / 관계(규칙) / 관계(LLM) / 속성 / 변경 | 240 / 3,685 / 1,593 / 0 / 1,582 / 156 |
| 추론이 만든 것 / 한 단계 관계(`DI_EDGE`) | 9,502 / 1,960 |
| 걸린 시간 | 처음 169초(추론 19초 + 119초), 다시 불러 「같다」 까지 3.5초 |

**규칙만으로 나오는 답**(정답 그래프와 비교 — 설계 6.3 의 표): 영향 받는 내부 조문 157 가운데 44(더 나온 것 1), 번호 이동 4 / 4, 새로 적힌 관계 2 / 2, 소관 · 승인 · 시행일은 모두. 빠진 113건은 모두 정답의 길에 LLM 이 읽어야 할 관계가 있다. **공백과 수치 판정은 비는 것이 아니라 틀린다** — 6단계를 거치기 전에는 결론으로 보이지 않는다.

- **DB 에서 바꾼 것**: 열 둘(`DI_SPACE.graph_started_at` · `DI_DOC.graph_role`), 그래프 여섯 + 추론 + 묶음(`DI_OWN_…`). 표본 그래프 `RDF_SAMPLE`, ② Vector Search 의 문서, 운영 VM 은 건드리지 않았다. 되돌리기는 `scripts/di_sync.py own --drop`(문서와 추출한 사실은 남는다).
- 같이 옮긴 것: 원고 도구와 추출한 문서가 조문의 이름표를 같은 함수(`di_split.unit_label`)로 만든다. 사전 → 트리플은 `di_facts.Facts.space`.
- 고친 것: 시행일 질의(`effective`)가 시행일을 모르는 개정의 변경을 말없이 뺐다 — 지금은 빈칸으로 나온다. 통합 테스트에서 사람이 변경 하나에 시행일을 넣어 보고 알았다.
- 여러 단계가 글에 적힌 인용만으로도 나온다(실제 PDF 에서 추출한 그래프): 협회 규정의 항 하나 → 지침의 항 → 그 조의 서식 → 그 서식을 인용한 매뉴얼의 절까지 3단계.
- 테스트: `tests/test_di_mapping.py`(DB 없이 31개 — 표본 원고의 정답과 비교, 규칙만으로 비는 것을 `WAITING` 표로 고정) · `tests/test_di_store.py`(스냅숏과 상태) · `tests/test_di_graph.py` 의 동기화 · `tests/test_di_sync.py`(전용 세트 `pytest_sync` — 만들기, LLM 층 더하기, 변경 사건 고치기, 실패, 지우기). 뒤의 둘은 `DI_GRAPH_TEST=1`.

**다음은 6(LLM 으로 추출하기)** → 끝났다, 4-76: 적히지 않은 이행, 요건의 뜻과 이행(옮겨 적은 값인지 · 값이 없는 의무), 주제, 역할의 확정. 결과는 LLM 층의 줄로 `DI_*` 에 넣고 `sync_space` 를 다시 부르면 더한 만큼만 추론한다. 품질은 원고의 정답(`di_mapping.compare`)으로 잰다.

## 4-76. 문서 변경 영향도 분석 — LLM 으로 추출하기: 글에 번호로 적히지 않은 관계 (2026-12-23, Opus 5.6) — 설계 10 의 작업 계획 6 끝

**무엇을**: 규칙이 비워 둔 관계(인용 없는 이행, 숫자의 뜻, 새 의무를 이미 받는 조문, 주제, 책임 역할)를 LLM 에게 읽혀 테이블의 LLM 층과 그래프 `DI_OWN` 에 넣었다. 화면과 API 는 아직 없다(10단계).

| 새로 생긴 것 | 하는 일 |
|---|---|
| `app/di_prompts.py` · `app/di_llm.py` | 질문의 글 · 질문을 만들고 답을 검사해 관계로 바꾼다(짝마다 질문 하나, 세 번 물어 과반, 판정은 코드가) |
| `app/llm_client.py` 의 `ChatPool` | 같은 chat 프로필에 많은 질문을 동시에 보낸다(풀 밖 접속) |
| `app/di_store.py` 의 `put_llm` | LLM 층을 통째로 바꿔 넣는다. 사람이 넣거나 고친 줄은 그대로, 사람이 뺀 줄은 다시 읽어도 뺀 채로 |
| `app/di_llm_score.py` · `scripts/di_llm.py` | 원고의 정답과 비교(`--check`) · 저장(`own --from …`). 저장한 뒤 `scripts/di_sync.py own` |

| 그래프 `DI_OWN` 이 내는 답 | 정답 | 규칙만(4-75) | LLM 까지 |
|---|---|---|---|
| 영향 받는 내부 조문(바뀐 조문마다 세어 더한 것) | 157 | 44 | **157**(더 1 — 맞는 관계인데 정답에 없는 것) |
| 새 의무의 공백 | 3 | 1, 틀림 | **3** |
| 바뀐 기한의 판정 | 7 | 1, 틀림 | **7** |
| 새 의무를 이미 받는 내부 요건 | 11 | 1 | **11**(더 1) |
| 내부 불일치 | 9 | 1 | **9** |

- 처음부터 다시 물은 세 회차에서 위의 답이 모두 같았다. **고치기 전 처음 잰 값은 128**(더 16)이고, 공백 2(더 1), 판정 3(더 2)이었다.
- 질문 약 860개를 세 번까지 물어 9~11분. 읽은 것은 비공개 폴더의 JSON 으로도 남겼다(다시 부르지 않고 저장할 수 있다).

- **처음 보는 문서의 품질은 「처음 잰 값」 에 가깝다.** 다듬은 뒤의 값은 질문과 규칙을 이 두 세트의 정답을 보며 고친 것이다. 11단계의 새 원고에서는 고치기 전에 먼저 재서 적는다.
- 고친 것 가운데 가장 컸던 것 셋: ① 짝마다 하나씩 묻기 ② 글의 구조로 아는 것을 규칙으로 거르기(근거를 번호로 적어 둔 항목, 다른 규범을 따르라고만 적은 조문, 문서 전체의 근거) ③ **버린 답을 읽어 보기** — 근거 문구 검사가 맞는 답을 버리고 있었다(27건 가운데 20건). 자세한 것은 설계 6.6, 함정은 개발노하우 3.4.
- 묻지 않기로 한 것 둘: 인용의 종류, 개정의 성격(재 보니 규칙보다 나빴다).
- 원고를 고친 것: 표본 `XS@3` 의 「온라인 매체」 정의, 비공개 원고의 지침 한 항(글이 정답을 분명히 말하지 않았다). 「읽기에 따라 다른 것」 을 적는 표시 `@maybe` 를 원고 형식에 더했다 — 정답에도 오답에도 세지 않는다.
- **DB 에서 바꾼 것**: 문서 세트 `own` 을 고친 원고로 다시 넣고 LLM 층을 채웠다(새 테이블과 열은 없다), 그래프 `DI_OWN` 을 다시 만들었다. 되돌리기는 `scripts/di_load.py … --replace` → `scripts/di_sync.py own`(규칙만의 그래프로 돌아간다). 표본 그래프, ② Vector Search 의 문서, 운영 VM 은 건드리지 않았다.
- 저장하다 찾은 버그 하나: 그래프가 이미 있는 세트에 저장하면 「다시 읽은 것이 다르다」 며 되돌렸다 — 그래프를 만든 쪽이 버전마다 적는 표시(BASE · CHANGE)까지 비교하고 있었다. `di_mapping.differences` 가 그것을 빼고 비교하고, 다르면 어디가 다른지 적는다(통합 테스트도 그래프가 있는 세트로).
- **영향 질의가 느려졌다**: 용어에서 온 관계 1,408개가 경로에 섞여 전체 경로 질의가 7~11초다. 용어를 뺀 경로는 0.1초, 앱의 경로 풀기는 0.05초이고 답은 같다(설계 6.3 · 13절의 11). 8단계가 정한다.
- 남은 한계(8단계에서 다룬다): 새 조문을 둘 자리의 후보가 많다(정답 36조 가운데 28, 더 나온 것 30여 곳 — 순위를 매겨 위 몇 개만), 용어에서 온 관계는 접어 보인다, 거래 상대로 나온 말을 적용 범위로 읽은 것이 두어 곳 있다(「해당 없음」 은 근거 문구와 함께 보인다), LLM 층이 없는 문서 세트에서는 공백과 수치 판정을 결론으로 보이지 않는다.

**다음은 8(영향 분석 엔진)** → 끝났다, 4-77.

## 4-77. 문서 변경 영향도 분석 — 영향 분석 엔진과 개정 검토 의견 (2026-12-23, Opus 5.6) — 사용자 요청 "8단계 진행해줘", 설계 10 의 작업 계획 8 끝

**무엇을**: 외부 규정의 개정판이 들어 있는 문서 세트에서 「어느 내규의 어느 조항을, 왜, 어떻게 고치나」 가 끝까지 나온다. 화면과 API 는 아직 없다(10단계). **새 용어**: 사용자가 「조문」 대신 「조항」, 금융권에서 쓰는 말로 정했다 — 화면과 새 글에 쓰는 말의 표는 설계 5.7.

| 새로 생긴 것 | 하는 일 |
|---|---|
| `app/di_analyze.py` · `app/di_book.py` | 재료 모으기(질의 24개, 한 단계 관계, 조항의 글)와 분석 한 번의 실행. 그래프의 상태가 결과를 믿을 수 있는지까지 말한다 |
| `app/di_impact.py` | 순수 함수 — 조치 구분 여섯(개정 필요, 신설 필요, 개정 검토, 연동 확인, 참고, 유지), 수치 판정, 미반영 의무와 반영 위치 후보, 정비 순서, 내규 간 불일치 |
| `app/di_advice.py` | 개정 검토 의견 — 개정안(신·구조문대비표의 글), 사유, 확인할 사항. 셈으로 정해지는 것은 규칙이, 지어야 하는 글만 LLM 이, 검사는 코드와 LLM 이 |
| `app/di_report.py` · `app/di_impact_score.py` | 화면과 보고서의 모양 · 미리 적어 둔 정비 목록과 개정안의 기준에 비교 |
| `scripts/di_impact.py` | `./venv/bin/python scripts/di_impact.py own [--advice --out <폴더>]`. DB 에 쓰지 않는다 |

| 잰 것(정답과 기준은 돌리기 전에 정했다) | 처음 | 지금 |
|---|---|---|
| 내규 정비 목록 — 조 40개의 조치 | 38, 더 나온 조 2 | 40, 더 0 |
| 꼭 있어야 하는 까닭 20 · 반영 위치 1순위 3 · 내규 간 불일치 3 | 19 · 3 · 3 | 20 · 3 · 3 |
| 개정안의 글 — 시나리오 B 의 조 16개 | 9 | 16 |
| 〃 표본 세트 11개 | 10 · 10(글을 읽으면 9) | 11 · 11 |
| 〃 지어낸 출장 여비 세트 9개(투자광고와 상관없는 업무) | 9 · 9 · 8 | 9 · 9 · 9 |

- **시연에서 보일 만한 답**: 협회의 심사 기한이 3영업일에서 7영업일로 늘면 지침의 신청 기한(5영업일)은 7 이 아니라 **9영업일**이 되어야 한다 — 회사가 검토하는 이틀이 같은 조의 다른 항에 있다. 그 지침을 따르는 매뉴얼과 서식도 9 가 되고, 외부 기준 7 에는 맞던 다른 매뉴얼이 새로 모자라게 된다(파급). 미리 두는 시간, 요건끼리의 이행, 내규의 위아래가 그래프에 있어야 나온다.
- 걸리는 시간: 분석 1~4초(그래프를 막 만들었거나 처음 부르면 10초 안팎), 의견은 조 16개에 41~70초. 시연 중에 기다릴 시간이 아니다 — 미리 써 둔 의견을 보인다. **담을 테이블이 아직 없다**(지금은 파일). 새 테이블은 사용자에게 먼저 묻는다.
- 설계에서 바꾼 것 셋: ① 분석은 DB 의 경로 질의를 쓰지 않는다(7~11초 — 앱의 경로 풀기 0.05초, 같은 답) ② 사유는 LLM 이 아니라 규칙이 쓴다 ③ 벡터 검색은 9 에서 붙인다.
- 테스트: `tests/test_di_impact.py` · `tests/test_di_advice.py`(DB 와 LLM 없이 180개, 1초), `tests/test_di_store.py`(조항의 이름과 글 읽기), `DI_GRAPH_TEST=1` 의 `test_di_graph.py`(파이썬 추론기의 답 = DB 의 답) · `test_di_sync.py`(실제 그래프로 분석 한 번, 그래프의 상태마다 하는 말). 전체 pytest 1,147개 통과(건너뜀 0).
- **DB 에서 바꾼 것: 없다**(읽기와 LLM 호출, 테스트 전용 세트를 만들고 지운 것뿐). 운영 VM 은 건드리지 않았다.
- 남은 한계: 규칙과 질문은 이 세 세트를 보며 만들었다 — **처음 보는 문서의 품질이 아니다**(11단계에서 고치기 전에 먼저 잰다). 정비 목록의 정답은 우리가 정한 것이고 준법감시 실무자가 확인한 것이 아니다. 개정안은 초안이고, 제목 줄이 가끔 어색하다.

**다음은 9(세 방식 비교와 측정 — 여기서 내규의 청킹과 임베딩)**: 「자연어 처리만」, 「벡터 검색 포함」, 「온톨로지 함께」 가 같은 정답표에 견줘 무엇을 찾고 놓치는가(설계 10절). 엔진의 `reach`(변경마다 닿은 조항 전부)가 온톨로지 방식의 답이 된다.

## 4-78. 문서 변경 영향도 분석 — 세 방식 비교와 측정, 조항 단위 청킹 (2026-12-23, Opus 5.6) — 사용자 요청 "9단계 시작", 설계 10 의 작업 계획 9 끝

**무엇을**: 개정된 외부 조항 하나를 「자연어 처리만」, 「벡터 검색 포함」, 「온톨로지 함께」 에 같은 재료로 묻고, 앱에 넣기 전에 글을 읽고 정한 정답표로 센다. 화면과 API 는 아직 없다(10단계).

| 새로 생긴 것 | 하는 일 |
|---|---|
| `app/di_compare.py` | 세 방식. 답의 모양이 같다 — 고칠 조항, 함께 확인할 조항, 까닭, 고칠 내용, 단계마다의 시간, LLM 호출 수. LLM 이 답하지 못한 것은 빈 답이 아니라 오류로 남긴다 |
| `app/di_vector.py` | 조항 단위 청킹, 문서 세트의 내규와 ② 의 문서 연결(`DI_DOC.vec_doc_id`), 그 문서들에서만 검색 |
| `app/di_compare_score.py` | 정답표(TOML)로 세기 — 이어지는 방식별(인용, 인용 없이 같은 일, 다른 내규를 거쳐), 여러 번 돌린 범위 |
| `scripts/di_vector.py` · `scripts/di_compare.py` | 내규를 ② 에 올린다 · 세 방식을 돌리고 센다(DB 에 쓰지 않는다) |
| ② 「적재」 의 청킹 「조항 단위」 | 규정 문서용 셋째 방법(`chunker=clause`) |

| 시나리오 B, 5번씩 | 자연어 처리만 | 벡터 검색 포함 | 온톨로지 함께 |
|---|---|---|---|
| 고칠 조항 16 | 1~7 | 11~12 | 16 |
| 고칠 내용까지 | 0~5 | 9 | 16 |
| 함께 확인할 조항 19 | 2~3 | 7~11 | 19 |
| 잘못 고른 것 | 3~17 | 1~13 | 0 |

- **벡터 방식을 약하게 두지 않았다**: 청킹 셋, 검색 질의, 후보의 수, LLM 질문 방식 여덟 가지를 재고 가장 나은 구성을 넣었다(설계 10.6 의 ②). 내규 전문을 통째로 LLM 에 주어도 더 찾지 못했다.
- **시연에서 보일 만한 차이**: ① 고칠 숫자 — 협회의 통보 기한이 7영업일로 늘면 지침의 신청 기한은 9영업일이어야 한다. 벡터 방식은 그 조를 다섯 번 가운데 네 번 골랐는데 두 번은 7영업일, 한 번은 9영업일로 고치라고 했고 한 번은 확인하라고만 했다. ② 어디서 온 기한인지 적지 않은 판매회사용 매뉴얼의 신청 기한, 표준을 이행하는 상위 규정의 조는 다섯 번 모두 놓쳤다 — 그 글을 LLM 에게 보여 줬는데도(내규 전문을 통째로 준 측정에서도 같다). 하나씩 연 표와 말할 거리는 비공개 `12_온톨로지_설명자료.md` 의 끝 두 절. ③ 돌릴 때마다 답이 다르다(다섯 번 모두 찾은 것 11, 한 번이라도 찾은 것 27).
- **벡터 방식이 잘하는 것도 있다**: 외부 조항을 인용한 조항은 8개 가운데 7~8개, 새 외부 용어와 같은 것을 회사가 다른 말로 부르는 조항도 다섯 번 가운데 네다섯 번 찾는다. 프롬프트의 문장 둘만 달랐던 앞선 측정에서는 반대로 그 조항을 거의 놓치고, 앱에서 놓친 보관 조항을 찾았다. 시연에서 「말이 달라서 못 찾는다」 가 아니라 「프롬프트와 회차에 따라 찾는 조항이 달라진다」 고 말한다.
- **읽는 법(한계)**: 온톨로지 방식의 만점은 이 세트를 보며 다듬은 값이다 — 처음 잰 값은 정비 목록 40조 가운데 38, 영향 조항 157 가운데 128. 처음 보는 문서의 값은 11단계에서 고치기 전에 먼저 잰다. 문서를 올릴 때는 LLM 을 많이 쓴다. 정답표는 우리가 정한 것이고 준법감시 실무자가 확인한 것이 아니다.
- **DB 에서 바꾼 것**: ② 에 문서 8건(63~70, 청크 167개)을 더했고 `DI_DOC.vec_doc_id` 여덟 줄을 채웠다. 외부 규정 2건은 올리지 않았다(찾을 대상이 내규이고, 올리면 기존 시연 카드 넷이 새 문서를 고르게 된다). 시연 카드 13장은 앞뒤로 비교해 제 방식의 상위 10개가 모두 같다. 하이브리드 인덱스의 동기화가 한 번 PGA 한도로 실패했지만 끝난 뒤 빠진 청크가 없는 것을 확인했다. 새 테이블과 열은 없다. 운영 VM 의 코드는 건드리지 않았지만 DB 가 같아서 **운영 화면의 문서 목록에도 이 8건이 보인다**.
- 같이 고친 것: `ChatPool` 이 끊긴 접속을 닫다가 난 오류로 다른 질문의 답까지 버리던 것(측정 15분 치를 잃었다 — 회귀 테스트), 문서를 다시 넣을 때(`di_load.py --replace`) ② 와의 연결이 끊기던 것.
- 테스트: `tests/test_di_compare.py`(DB 와 LLM 없이), `tests/test_units.py` 의 `TestChatPool`, `tests/test_di_store.py`(연결). 전체 pytest 1,181개 통과, 켤 때만 도는 그래프 통합 테스트 42개와 11개도 통과.
- 보이는 흠 하나(고치지 않았다): ② 문서 목록의 올린 시각이 9시간 이르다(UTC 그대로 — 개발노하우 3.4 의 그 함정).

**다음은 10(화면)**: 문서, 영향 분석, 세 방식 비교. 비교 화면은 `di_compare.compare` 의 답 셋을 나란히 놓는다 — 온톨로지의 답이 먼저 나오고 LLM 을 부르는 둘은 조항 하나에 5~35초 걸리므로, 미리 돌려 둔 답을 보이고 다시 돌리기는 단추로 두는 편이 낫다고 보았다(**2026-12-24 에 사용자가 바꿨다** — 질문을 직접 입력하고 하나씩 실행한다, 4-79). 「검토 후보」 는 접어 둔다(LLM 층까지 채운 그래프에서는 그 안에 정답이 없었다). 온톨로지 구조를 설명하는 자리도 10에서 만든다. 분석 결과, 개정 검토 의견, 비교의 답을 담을 테이블이 필요하면 사용자에게 먼저 묻는다.

## 4-79. 문서 변경 영향도 분석 — 시연 화면의 구성: 질문 직접 입력, 하나씩 실행, 과정과 쿼리 보기 (2026-12-24, Opus 5.6) — 사용자와 대화로 정했다, 코드는 아직 그대로

**정한 것** — 10단계(화면)가 지킬 기준이다. 정본은 설계 10 의 11절.

- 발표자가 자연어 질문을 직접 입력하고 세 방식을 하나씩 눌러 그 자리에서 실행한다. 저장해 둔 답은 LLM 이나 네트워크가 멈췄을 때의 예비다.
- 답과 함께 과정을 보인다. LLM 이 적은 까닭과 DB 에 남은 기록(유사도, 관계, 계산)을 섞지 않는다.
- 실행한 쿼리를 보인다: 미리 해 둔 것 → 실행한 쿼리 → 쿼리가 하는 일 → 돌려준 결과 → 그래서. 아래에는 실행한 방식의 줄만 채워지는 비교 표를 둔다. 사용자가 의견을 더 주기로 했다.

**확인한 것** — 읽기만 했다(DB 와 앱의 코드는 그대로).

- 자연어 방식을 Select AI 의 SQL 로 바꾸면 고칠 조항 16 가운데 7~9 를 찾는다(목차만 보는 지금은 1~7). 잘못 고른 것은 1~3(지금은 3~17). 10 에서 바꾼다(설계 10.6 의 ⑥).
- 앞의 두 방식도 쿼리는 고칠 조항을 거의 다 가져온다. 갈리는 것은 그다음이다: 두 방식은 LLM 이 글만 읽고 정하고, 온톨로지는 쿼리가 관계와 값으로 정한다.
- SPARQL 한 문장으로 조항과 현행 값과 개정 후 값이 나온다(현행 5 = 협회 3 + 회사 검토 2 → 개정 후 7 + 2 = 9). 변수 이름을 한글로 써도 된다.

**다음은 10(화면)** — 사용자가 시작하라고 하면 한다. 분석 결과, 개정 검토 의견, 비교의 답을 담을 새 테이블 하나는 그때 승인을 받는다.

## 4-80. 문서 변경 영향도 분석 — 화면 셋과 API, 실행 결과 저장, 화면의 용어 (2026-12-24, Opus 5.6) — 사용자 요청 "이제 10단계를 진행하자", 설계 10 의 작업 계획 10 끝

**무엇을**: 뼈대만 있던 라이브 데모 › 문서 변경 영향도 분석의 서브탭 셋을 실제로 도는 화면으로 만들었다. 정본은 설계 10 의 11절.

| 서브탭 | 되는 일 |
|---|---|
| 영향 분석 | 개정을 고르고 [분석 실행] → 내규 정비 목록(사유, 영향 경로), 변경 내역, 미반영 의무와 반영 위치, 정비 순서, 내규 간 불일치. [개정안 생성] → 신·구조문대비표. 보고서 내려받기 |
| 세 방식 비교 | 자연어 질문을 입력하고 방식을 하나씩 실행한다. 답과 함께 처리 단계, 실행한 SQL · 벡터 SQL · SPARQL, 리턴 결과가 차례로 나타나고, 아래에 결과 비교와 정답 대조. 저장된 실행 이력은 예비로 연다 |
| 문서 | 문서 목록과 조항 상세, 온톨로지 모델의 도식, RDF 그래프의 상태 · 동기화 · 트리플 · SPARQL |

| 새로 생긴 것 | 하는 일 |
|---|---|
| `app/di_live.py` · `di_ask.py` · `di_evidence.py` · `di_docs.py` · `di_runs.py` · `di_scenario.py` · `di_nlsql.py` | 화면이 부르는 서비스, 질의 분석, 온톨로지 방식의 과정, 문서와 그래프 조회, 실행 결과 저장, 예시 질문과 정답표, Select AI 의 SQL 을 검사하고 실행하기 |
| `app/routers/live.py` 의 `/api/live/spaces/<문서 세트>/…` 18개 | 오래 걸리는 셋(비교 실행, 개정안 생성, 그래프 동기화)은 SSE |
| `web/src/pages/live/docimpact/` · `stores/docimpact.ts` · `lib/docimpact.ts` | 화면 부품 26개, 문서 세트마다의 상태, 타입과 호출 |
| `sql/setup/65` · `66`, `scripts/di_scenario.py` | 테이블 `DI_RUN`(사용자 승인), 예시 질문 8개와 정답표 넣기 |

**사용자의 지시와 반영한 것**

- 「앱은 앱이고 문서가 아니다」 — 화면에서 만든 동기, 장점, 쓰는 법을 모두 뺐다. 남긴 것은 이름, 값, 단계마다의 처리 방식 한 줄, 판단에 필요한 표시(LLM 추출, LLM 작성, 그래프 변경됨)다. 쓰는 말은 설계 11.5 의 표 — 새 문구는 그 표를 따른다. **다른 메뉴와 매뉴얼의 용어는 사용자가 따로 하기로 했다**(지금은 라이브 데모만). 라이브 데모 메뉴 안의 **AI Agent 화면**도 같은 기준으로 글만 고쳤다(머리의 설명, 측정 기록 「실측(2026-11-28 ~ 12-07) …」, 「도구를 고르고 SQL 을 돌립니다」 같은 말을 뺐다. 단추는 「생성」 · 「재생성」 · 「삭제」, 동작은 그대로).
- 질문은 직접 입력하고 하나씩 실행한다. 저장한 답은 실행 이력에서 열 때만.
- 답과 함께 과정과 쿼리를 보인다. 온톨로지 방식의 답 글은 LLM 이 쓰지 않는다(분석 결과를 옮겨 적는다).

**만들며 바뀐 것**

- 자연어 방식은 목차 대신 **Select AI 가 만든 SQL** 로 찾는다. 개정 대상을 정한 뒤 그것을 인용하거나 따르는 조항을 찾는 SQL 을 한 번 더 만든다(만들 때 잰 값으로 함께 확인할 조항 19 가운데 0~1 → 4~11, 응답 시간은 는다 — 그래서 첫 판정의 답을 먼저 보인다).
- 질문과 답변 글을 넣은 뒤 다시 재다가 결함을 찾았다: LLM 이 번호 대신 조항 이름을 적은 줄을 앱이 말없이 버리고 있었다(100번에 한 번꼴, 그 답은 개정 대상이 통째로 빈다). 조마다 붙인 번호 A24 를 「제24조」 로 옮겨 적기도 했다. 이름도 읽고, 번호는 어느 글에도 없는 901 부터 붙이고, 읽지 못하면 한 번 더 묻는다(`di_compare.Names`).
- LLM 질문 하나가 60초 제한까지 답이 없어 벡터 방식 한 번이 89초가 됐다(500번에 한 번꼴, 나머지 아홉 번은 22~30초). 화면에서 부르는 자리는 25초(질의 분석과 질의 재작성은 8초) 동안 답이 없으면 같은 질문을 하나 더 보내고 먼저 온 답을 쓴다(`ChatPool` 의 `second_after`).
- LLM 이 만든 SQL 의 검사를 두 번 고쳤다. 처음 것은 `FROM di_clause c, user_source u` 를 통과시켰고, 정규식으로 조인 둘째 것은 독립 검토가 괄호 조인, 따옴표로 묶은 별칭, WITH 의 이름이 통하지 않는 자리로 뚫었다. 지금은 문장을 토큰으로 나눠 FROM 절을 끝까지 따라가고 함수는 허용한 것만 받는다(`di_nlsql.check`). 지금까지 Select AI 가 만든 문장 211개는 모두 통과하고 우회하는 문장은 모두 거부된다.
- 온톨로지 방식의 답이 신설 의무를 조항 수로 세고 있었다(의무 하나를 두 조가 정해 두면 두 번 — 「5건 중 3건 반영」, 맞는 것은 4건 중 2건). 여덟 예시 질문의 답을 하나씩 읽다가 찾았다. 의무 단위로 세고, 숫자가 없는 개정의 답에는 신설 의무와 반영 위치를 적는다(`di_ask.compose`).
- 처리 과정의 「리턴 결과 44건」 아래에 5건만 보이는 곳이 있었다: 질의는 개정 전체를 조회하고 표는 고른 개정 조항의 것만 보인다. 두 수와 거른 기준을 함께 적는다(`di_evidence.queries` 의 `filter`).
- 달라진 것이 없는 동기화도 그래프의 생성 시각을 새로 적어, 저장해 둔 분석과 개정안이 「그래프 변경됨」 이 됐다. 달라진 것이 없으면 생성 시각을 그대로 둔다(`di_store.save_graph` 의 `same`).
- 주소의 `runs=` · `q=` 가 서브탭을 오갈 때마다 다시 적용되어, 저장된 결과로 연 뒤 새로 실행한 것을 다른 서브탭에 다녀오면 옛 결과가 덮었다. 주소의 값은 한 번만 적용한다(`stores/docimpact.ts` 의 `link`).
- PDF 를 올리는 화면은 12(받은 문서)로 옮겼다. 지금은 `scripts/di_load.py` 가 넣는다.

**다시 잰 값**(시나리오 B, 5번씩 — 12-23 의 4-78 표를 대신한다. **같은 날 4-81 에서 구성을 고치고 열 번씩 다시 쟀다**)

| | 자연어 처리만 | 벡터 검색 포함 | 온톨로지 함께 |
|---|---|---|---|
| 개정 대상 16 | 6~12 | 8~10 | 16 |
| 개정 내용까지 | 6~10 | 7~9 | 14~16 |
| 연동 확인 19 | 3~8 | 5~8 | 19 |
| 오검출 | 3~6 | 1~7 | 0 |

- 벡터 방식이 12-23 의 11~12 보다 낮은 것은 구성이 나빠져서가 아니다. 그날의 검색 결과와 프롬프트를 글자 그대로 다시 넣어도 6~12 로 흔들린다 — 앞의 다섯 번이 운이 좋았다. **시연과 문서에는 이 표의 값을 쓰고, 「벡터를 더하면 크게 좋아진다」 고 말하지 않는다.**
- 온톨로지 방식의 만점은 이 세트를 보며 다듬은 값이다(4-78 의 「읽는 법」 그대로). 「개정 내용까지」 가 14~16 인 것은 개정안의 한 줄 제목을 LLM 이 적어 만들 때마다 다르기 때문이다(개정안의 글은 세 벌 모두 기준에 맞는다). **제목이 뭉뚱그려지는 것(「… 항목 추가」)은 11단계에서 고친다** — 새 원고로 먼저 재고 나서.

**DB 에서 바꾼 것**(Mac 과 운영이 같은 DB)

- 테이블 `DI_RUN` 하나. `DI_SCENARIO` · `DI_ANSWER` 에 예시 질문 8개와 정답 60줄. 그래프 `DI_OWN` 을 다시 만들었다(어휘의 정의 글을 화면에 보이는 말로 고쳐서 — 트리플의 수와 답은 같다).
- 시연의 예비로 고정한 실행 다섯: 영향 분석 738, 개정안 78, 세 방식 739(자연어) · 749(벡터) · 750(온톨로지) — **세 방식의 셋은 4-81 에서 925 · 943 · 950 로 바꿨다**. LLM 이 낀 둘은 같은 질문을 다섯 번씩 돌려 개정 대상을 찾은 수가 **가운데인 것**을 골랐다 — 나쁜 회차를 골라 비교하지 않는다. 바로 열기: `/live?demo=docimpact_own&sub=compare&runs=739,749,750&method=ontology`.
- `LIVE_DEMO` 에 「샘플 자산운용사」 한 줄. **운영 화면의 메뉴에도 보이는데, 운영의 코드는 옛것이라 누르면 옛 뼈대가 열린다**(배포는 13단계).

**독립 검토에서 찾아 고친 것**(커밋 전에 읽기 전용 서브에이전트 둘이 백엔드와 화면을 따로 봤다 — 백엔드 11건, 화면 12건)

| 무엇이 틀렸나 | 어떻게 고쳤나 |
|---|---|
| `scripts/di_load.py --replace` 가 문서 세트의 줄을 지워 예시 질문, 정답표, 실행 이력이 연쇄로 사라진다 | 문서만 지우고 다시 넣는다(`di_store.clear_docs`). ② Vector Search 와의 연결도 되살린다 |
| 개정을 하나만 골라 분석한 뒤 만든 개정안이 두 개정을 모두 보고 쓰고, 그 개정안으로 보고서가 나온다 | 개정안, 보고서, 온톨로지 방식은 마지막 분석이 본 개정으로 만들고, 달라졌으면 낡은 것으로 표시한다(`di_live._scope`) |
| 개정안 생성을 두 번 누르면 나중에 끝난 것이 앞의 것을 덮는다 | 세트마다 하나씩 |
| 화면에서 적은 SPARQL 과 LLM 이 만든 SQL 에 제한 시간이 걸리지 않는다 | 60초 제한이 있는 풀 밖 접속으로 |
| 질의 분석에서 LLM 의 답을 읽지 못하면 「관련 개정 없음」 이라고 한다 | 한 번 더 묻고, 그래도 읽지 못하면 오류 |
| 금액 1억이 「1e+08원」 으로 나온다 | 자리마다 쉼표로(`di_impact.num`) |
| 트리플 조회에서 `rdf:type` 이나 `d:<조항>` 으로 찾으면 0건 | 짧은 이름을 IRI 로 펼쳐 찾는다 |
| 화면: 질문에 빈칸이 겹쳐 있으면 실행할 때마다 다시 분석하고 앞 결과를 지운다. 동기화의 오류와 진행이 다른 화면에 다녀오면 사라진다. 저장된 결과와 방금 실행한 결과가 구분되지 않는다. 데모가 둘이 되면 뒤에 있는 데모가 같은 주소에 반응한다. 연동 확인의 수가 카드와 답 글에서 다르다. 외부 조항의 상세에 방식별 결과가 나온다 | `stores/docimpact.ts` 와 부품에서 고쳤다 |

- 남겨 둔 것: `app/database.py` 의 `pool.call_timeout = 120000` 은 효과가 없다 — python-oracledb 의 풀에는 그 속성이 없고 접속에만 있다. 앱 전체의 DB 호출에 제한 시간이 없다는 뜻이다. 고치면 다른 탭의 동작이 바뀌므로 이번에는 새 코드의 자리에만 제한을 뒀다. **따로 볼 일이다**(6절).

**확인한 것**: 전체 테스트 1,450개 통과 — 그래프와 동기화의 통합 테스트 54개는 `DI_GRAPH_TEST=1` 로 켜서 돌렸다. 여럿을 나란히 돌릴 때 둘이 떨어졌는데, 하나는 옆 테스트의 전용 세트를 세던 검사(고쳤다)이고 하나는 RDF 그래프의 DDL 이 겹친 것(혼자 돌리면 통과)이다. `ruff`, 빌드, `vue-tsc`(기존 오류 6건뿐). 화면은 서브탭과 안쪽 나눔 전부를 캡처해 봤고(밝은 테마와 어두운 테마, 1152(1440 화면의 125% 확대) · 1280 · 1440 · 1920 폭), 질문 입력 → 질의 분석 → 세 방식 실행 → 정답 대조, 실행 이력에서 다시 열기, 달라진 것이 없는 동기화(도는 동안 다른 서브탭에 다녀오기까지)를 그대로 해 봤다. 예시 질문 여덟 개의 온톨로지 답과 개정안 17조의 글을 끝까지 읽었다.

**다음은 11(나머지 문서 23건과 다른 시나리오 넷)** — 사용자가 시작하라고 하면 한다. 새 원고에서는 규칙과 질문을 고치기 전에 먼저 잰다.

---

## 4-81. 문서 변경 영향도 분석 — 자유 질문의 질의 분석 보강, 대상 내규로 좁히기, 앞의 두 방식에 같은 재료 주기 (2026-12-24, Opus 5.6) — 10 의 마무리

**왜**: 시연에서는 청중이 부르는 질문을 그 자리에서 입력한다. 4-80 의 화면으로 새 질문을 넣어 보니 어느 개정에 관한 질문인지를 자주 틀렸다(42개 가운데 31~33개). 여기서 틀리면 세 방식이 모두 엉뚱한 조항을 답한다.

**고친 것**

- **질의 분석**(`app/di_ask.py`, 설계 11.2): 개정 조항의 바뀐 글에 앞머리(바뀌지 않은 조의 본문, 윗단위 — `Card.full`)와 **개정 요지**(업무, 개정 전후, 실무 장면 — `gists`, LLM 이 그래프마다 한 번 만들어 프로세스 안에 둔다. 첫 화면이 미리 시작한다)를 붙여 묻고 세 번 물어 과반을 쓴다. 질문의 종류는 그 종류에 있어야 하는 말이 질문에 있을 때만 받는다. 번호로 적은 개정 조항과 외부 규정의 이름은 규칙이 찾는다.
- **대상 내규**: 질문이 내규의 이름을 들면(「투자광고 심의 지침은 어디를 고치나?」) 세 방식의 답과 정답 대조를 똑같이 그 내규로 좁힌다. 화면의 개정 조항 아래에 이름이 보이고 누르면 해제된다. 처리 과정의 마지막에 「대상 내규 필터」 단계가 남는다.
- **자연어와 벡터 방식에도 앞머리와 요지를 준다**(`Card.brief`, 설계 10.6 의 ⑦): 한쪽을 위해 만든 재료라 나머지에도 줘야 공정하다. 벡터 방식은 뚜렷이 나아졌고 자연어 방식은 그대로다. 화면에서는 두 방식의 첫 단계에 「개정 요지」 로 보인다.
- **벡터 방식의 검색 질의를 개정 사항마다 하나씩 쓴다**: 한 조에 개정이 셋이면 문장 하나가 하나만 말해서 나머지에 걸리는 조항이 상위에서 빠졌다.
- 온톨로지 방식의 답은 개정 대상을 묻든 미반영 의무를 묻든 두 가지를 다 적는다(차례만 다르다).
- LLM 이 사유 자리에 조항 이름만 적은 답(열에 하나쯤)은 사유를 비우고, 연관 조항이면 어느 개정 대상에서 이어졌는지를 적는다. 답 모양의 예에서 번호 A0 를 뺐다 — LLM 이 그대로 베껴 A0, A1 이라고 적어 다시 묻는 일이 100번에 두 번쯤 있었다.
- 질의 분석의 LLM 통로에 여유 접속을 늘렸다: 다섯 질문이 한꺼번에 늦으면 하나만 다시 보낼 수 있어 30초가 걸린 일이 있었다.

**질의 분석을 잰 값** — 종류와 개정 조항이 둘 다 맞은 수

| 질문 | 고치기 전 | 고친 뒤 |
|---|---|---|
| 문구를 고를 때 쓴 42개 | 31~33 | 41 |
| 미리 써 둔 30개 | 22~24 | 29 |
| 앱의 규칙을 보지 않은 서브에이전트가 쓴 40개(틀린 것을 보며 규칙을 다듬었다) | 26~28 | 39~40 |
| 같은 서브에이전트의 새 40개 — 다 고친 뒤 처음 열었다 | 32~33 | **38~39** |

- 새 40개에서 틀린 것은 둘이다: 「이번 협회 규정 개정 건, 우리가 조치할 사항만 보고할 것」 에서 한 번은 개정 조항을 하나만 골랐고, 「마케팅 업무 매뉴얼에 그거 나와 있나」 를 미반영 의무가 아니라 개정 대상으로 읽었다(답에는 두 가지가 다 적힌다). 못 알아들으면 화면에서 개정 조항을 직접 고른다.
- 응답 1~2초. 서버를 다시 띄운 뒤의 첫 질문은 요지를 만드느라 10초 안팎.

**세 방식의 값**(열 번씩 — 4-80 의 표를 대신한다, 설계 10.6 의 ①)

| | 자연어 처리만 | 벡터 검색 포함 | 온톨로지 함께 |
|---|---|---|---|
| 개정 대상 16(평균) | 6~13(8.5) | 8~13(10.3) | 16 |
| 개정 내용까지(평균) | 4~9(6.9) | 6~9(7.0) | 14~16 |
| 연동 확인 19(평균) | 2~10(5.1) | 6~12(10.2) | 19 |
| 오검출(평균) | 0~6(3.2) | 0~10(6.0) | 0 |

- **시연에서 할 말**: 벡터 검색을 더하면 연관 조항을 두 배쯤 찾지만 고칠 내용까지 맞는 것은 늘지 않는다. 지침의 신청 기한은 벡터 방식도 9영업일을 낼 때가 있다(열 번 가운데 네 번) — 「다른 방식은 9 를 못 낸다」 가 아니라 「같은 질문에 7 과 9 가 갈리고 어느 쪽이 맞는지 그 답만 보고는 알 수 없다, 온톨로지 방식은 계산과 근거를 보인다」 로 말한다.
- **시연의 대표 질문**(「협회 심사결과 통보 기한이 늘었다는데 우리 내규에서 어디를 고쳐야 해?」 — 개정 대상 4)을 앱에서 열 번씩 돌리면 자연어 1~4(다섯 번은 1), 벡터 2~3(아홉 번은 3), 온톨로지 4 다. 벡터 방식은 지침의 신청 기한을 여덟 번은 7영업일로 고치라고 했다(맞는 값은 9영업일). 어디서 온 기한인지 적지 않은 매뉴얼은 글을 읽고도 고르지 않는다.

**DB 에서 바꾼 것**: 시연의 예비로 고정한 세 방식의 실행을 925(자연어) · 943(벡터) · 950(온톨로지)로 바꿨다(재료가 달라져서 — 같은 질문을 여러 번 돌려 개정 대상을 찾은 수가 가운데인 것). 옛 739 · 749 · 750 은 지웠다(원본은 비공개 폴더 `measure/screen10/`). 738(영향 분석) · 78(개정안)은 그대로다. 바로 열기: `/live?demo=docimpact_own&sub=compare&runs=925,943,950&method=ontology`.

**확인한 것**: 전체 테스트 1,429개 통과 — 그래프와 동기화의 통합 테스트 54개는 켤 때만 돌고, 그 코드는 이번에 바뀌지 않아 4-80 에서 돌린 것으로 둔다. `ruff`, 빌드, `vue-tsc`(기존 오류 6건뿐). 화면은 내규 이름을 든 질문 → 대상 내규 → 세 방식 실행 → 정답 대조, 번호가 밀린 것을 묻는 질문(개정 사항마다의 검색 질의), 고정한 실행 열기를 그대로 해 봤다.

- 질문 네 벌은 이제 모두 본 것이다. **11단계에서는 새 벌로 고치기 전에 먼저 잰다.**

**다음은 11(나머지 문서 23건과 다른 시나리오 넷)** — 사용자가 시작하라고 하면 한다.

---

## 4-82. 라이브 데모 — 사용자와 화면을 보며 고친 것 (2026-12-24, Opus 5.6)

11단계 전에 사용자가 화면을 확인하며 묻고 고칠 것을 말한다. **11단계는 그 뒤에 한다**(사용자 결정). 고친 것을 여기에 이어 적는다.

| 고친 것 | 자리 |
|---|---|
| 서브 메뉴의 이름과 순서: 「영향 분석, 세 방식 비교, 문서」 → **「문서, 영향도 분석, 처리방식 비교」**. 처음 열리는 화면도 문서다. 주소의 `sub=` 값은 그대로 | `web/src/lib/live.ts` 의 `DOCIMPACT_TABS`(순서와 이름의 정본), 기능 지도, 보고서 제목, 화면의 알림, DB 의 `LIVE_DEMO.note` 두 줄 |
| 문서 목록의 열: 문서, 버전, 조항 수, 용어 수, 주요 요건 수, 청크 개수, **추출 관계 수**. 옛 「규칙」 과 「LLM」 두 열을 하나로 합쳤다(청중이 추출 도구까지 알 필요가 없다는 사용자 의견) | `DocList.vue`, `di_docs.documents` |
| 추출 도구의 이름(「LLM 추출」, 「규칙 추출」)을 화면에서 모두 걷었다. **영향 경로와 조항 상세의 관계에만** 뜻으로 구분을 남긴다: 「본문 명시」(글에 적힌 연결)와 「내용 판단」(내용으로 판단한 연결 — 담당자가 확인할 것). 「추론」 과 「조항 계층」 은 그대로다. 개정안의 「LLM 초안」 과 처리방식 비교의 「LLM 작성」, 「LLM 호출」 은 누가 쓴 글인지를 말하는 것이라 남겼다 | `BASIS_LABEL`, `di_onto.LAYER_LABELS`, 온톨로지 모델의 열 |
| **「문서 › RDF 그래프」 를 Graph › RDF 로 옮겼다.** 온톨로지와 RDF 의 소개는 Graph 메뉴에서 하고, 라이브 데모에는 그래프의 기술 정보를 두지 않는다(사용자 결정). Graph › RDF 의 「데이터」 에서 **기본 예제**(옛 「표본 그래프」 — 「샘플 자산운용사」 와 헷갈려 이름을 바꿨다)와 **문서 온톨로지 — <데모 이름>** 을 고른다. 주소 `/graph?sub=rdf&set=sample|<문서 세트>&part=…`, 옛 `/live?…&sub=docs&part=graph` 는 그리로 넘어간다. 라이브 데모의 오른쪽 위 그래프 상태는 최신이 아닐 때만 보인다 | `pages/graph/GraphRdf.vue`, `pages/graph/rdf/Doc*.vue`, `/api/live/demos` 의 `graph` |
| 문서 온톨로지에 **「추론」 나눔을 새로 만들었다** — 같은 SPARQL 을 추론 없이, 추론을 포함해 나란히 실행한다. 가상 회사 세트에서 외부 조항 하나의 개정에서 닿는 영향 조항이 3건 → 10건(더 나온 것 가운데 하나가 처리방식 비교의 대표 질문에 나오는 신청 기한 조항이다), 조항 간 직접 의존 346건 → 1,822건, 내규에 속하는 문서 0건 → 8건, 조항의 책임 부서 0건 → 18건 | `di_docs.infer_examples` · `infer`, `/graph/infer`, `DocInfer.vue` |

| **「영향도 분석」 을 세 열로 다시 구성했다**: 개정된 외부 규정 → 정비 대상 내규 → 개정안(사용자: "이 페이지가 무엇을 하려고 하는것인지 도저히 이해가 안되는데"). 까닭은 셋이었다 — 지난 결과가 이미 떠 있어 [분석 실행] 을 눌러도 그대로로 보였다, 「무엇이 바뀌었나」 가 두 번째 나눔에 있었다, 세는 기준이 다른 숫자(변경, 영향 조항, 정비 대상 …)가 나란히 있었다. 이제 실행 전에는 왼쪽만 있고 실행하면 나머지가 채워진다. 정비 순서와 내규 간 불일치는 아래에 접어 둔다. 숫자 카드와 조치 · 소관의 거르기는 뺐다. **DB 와 분석 엔진은 바꾸지 않았다** — 서버는 변경마다의 한 줄 제목만 더 준다 | `ImpactTab` · `ImpactChanges` · `ImpactItems` · `ImpactDetail` · `ImpactChain`, `di_report.headlines`, `stores/docimpact` 의 `saved`, 설계 10 의 11.1 |

| **조 하나의 [재생성] 이 나머지 개정안을 지우고 틀린 값을 적던 것을 고쳤다.** 개정 하나만 골라 분석한 뒤 한 조를 재생성하면 ① 앞서 만든 개정안이 화면에서 모두 사라졌고(고른 개정이 다르면 이어 쓰지 않았다) ② 그 조는 상위 내규의 개정안을 못 봐 외부의 값을 그대로 적었다(9영업일이어야 할 것이 7영업일) ③ 연동 개정 조를 재생성하면 빈 개정안이 됐다. 이제 까닭이 같은 개정안은 이어 쓰고, 상위 조의 개정안이 없으면 그것부터 만든다. **지워진 데이터는 없다** — `DI_RUN` 에 남아 있던 것을 다시 읽는다. 표에 생성 일시를 보이고 끝나면 알린다(규칙만으로 쓰는 조는 0.3초라 눌러도 바뀐 것을 몰랐다) | `di_advice.usable` · `before` · `without` · `order`, `di_live._drafts` · `advice`, `ImpactDetail` |

| 서브 메뉴의 이름을 다시 바꿨다: 「문서」 → **「문서 정보」**, 「영향도 분석」 → **「문서변경 영향도 (기본)분석」**. 「처리방식 비교」 와 주소의 `sub=` 값은 그대로다. 이 화면의 건수(개정된 외부 규정, 정비 대상, 그 외 영향 조항, 연동 조항, 정비 순서)에 「건」 을 붙였다 | `DOCIMPACT_TABS`, 기능 지도, `Impact*.vue` |

| **「처리방식 비교」 의 질문 상자를 두 칸으로 정리했다**(사용자: "너무 나열식으로 되어 있어서 정리가 안되어 보이는 느낌"). 왼쪽 = 개정 조항(규정별 표, 변경 유형)과 대상 내규, 오른쪽 = 예시 질문(유형별 표). 질의 분석이 끝나거나 개정 조항을 고르면 오른쪽이 「변경 내역」 으로 바뀐다 — 칸의 높이가 그대로라 아래의 세 방식이 밀려나지 않는다. 「실행 이력」 은 입력줄 옆으로 옮겼다 | `AskBar` · `CardChanges`, `di_scenario.questions`(유형은 `DI_SCENARIO.note` 에) |
| **예시 질문 하나를 바꿨다.** 「신청은 며칠 전까지?」 만 묻던 질문이 「관련 개정 없음」 으로 나왔다. 개정 요지는 서버를 띄울 때마다 LLM 이 새로 만드는데, 요지 여섯 벌로 재니 이 질문만 1/6 이었다(나머지 일곱은 6/6). 심사 기간이 늘었다는 말을 넣은 문구로 바꿔 8/8. **남은 것: 자유 질문도 같은 까닭으로 갈릴 수 있다** — 요지를 저장해 두거나 여러 벌을 합치는 것은 재 보고 정한다 | 비공개 `corpus/예시질문_own.txt` |
| **두 화면의 상단 카드에 요약 두 줄을 넣었다**(2026-12-25, 사용자 지시 — 「처리방식 비교」 와의 차이를 보이려는 것). 첫 줄 = 무엇을 보여 주는가, 둘째 줄 = 어떻게 처리하는가. 「문서변경 영향도 (기본)분석」 의 문구는 두 안 가운데 사용자가 골랐고, 「처리방식 비교」 는 같은 틀로 쓴 초안이라 그 화면을 검토하며 바뀔 수 있다. 「화면에 설명을 적지 않는다」 의 예외다 | `lib/live.ts` 의 `DOCIMPACT_SUMMARY`, `TabSummary.vue`, `ImpactTab.vue`, `AskBar.vue`, 설계 11.5 |
| **「처리방식 비교」 를 「문서변경 영향도 (자연어)질의」 로 바꾸고 화면을 다시 구성했다**(2026-12-25, 사용자 승인). 취지: 이 페이지는 26ai 기능을 문서변경 영향도 분석에 쓰면 더 좋다는 것을 보이는 곳이고 비교는 그 수단이다. 방식의 이름 = **Select AI, AI Vector Search, RDF Graph 추론**(옛 「자연어 처리만, 벡터 검색 포함, 온톨로지 함께」). 차례 = 1 자연어 질문 → 2 26ai 기능별 실행 → 3 결과 비교(개정 대상부터, 다른 조항 먼저, 기준 수치와 계산 근거) → 4 처리 과정과 답변(처리 과정이 왼쪽, 답변이 오른쪽 — 같은 날 사용자 지시로 좌우를 바꿈. 첫 단계 「질의 분석 — 세 방식 공통」, LLM 호출 수를 방식별 호출과 나눠 셈). 조심할 말 셋(RDF 는 신기능이 아니다, 「별도 그래프 DB 나 서버 없이」, SPARQL 은 LLM 이 만들지 않는다)은 설계 11.2 와 시연 가이드에. 주소 `sub=compare` 와 방식 키 `nlp·vector·ontology` 는 그대로 | `lib/live.ts` · `lib/docimpact.ts` · `CompareTab` · `CompareTable` · `MethodSteps` · `MethodCard` · `StepHead`(새 부품) · `app/di_compare.py` 의 `METHODS` · `di_ask.Asked.calls` · `di_live.compare` 의 `asked` |
| **처리 과정에서 Select AI 가 드러나게** 했다(2026-12-25, 사용자 승인): 단계 이름 옆에 실행한 기능(Select AI showsql, Select AI chat, VECTOR_DISTANCE, SEM_MATCH), 「LLM 판정」 → 「조항 판정」, 「질의 분석」 은 접어 두고 식별한 개정 조항만. Select AI 의 「SQL 생성」 에 **전달한 프롬프트 전문**(질문은 원문 그대로, 개정 조항의 전후 글과 요지, 테이블 설명을 더한다). 질의 분석 없이 질문만 주면 어떻게 되는지 쟀다 — 표는 설계 11.2(질문만 0/38, 테이블 설명을 더해도 8/38, 개정 요지까지 57/76, 지금 38/38) | `di_compare._query` 의 `prompt` · `lib/docimpact.ts` 의 `STEP_FN` · `MethodSteps` |
| **「문서 정보」 → 「문서 및 테이블 정보」**, 「테이블 모델」 나눔을 새로 만들었다(2026-12-25, 사용자 의견). 관계형 테이블 16개의 도식과 컬럼, 기능마다 읽는 테이블. **DB 의 DI_ 테이블에는 컬럼 주석도 Annotation 도 없다** — 화면의 설명은 `app/di_tables.py` 의 것이다. 주석과 Annotation, Semantic Context 등록은 사용자에게 물어 두었다 | `app/di_tables.py` · `GET /tables` · `TableModel` · `TableDiagram` |
| 대표 질문의 벡터 방식이 2026-12-25 에 일곱 번 모두 개정 대상 4건 가운데 1건이었다(12-24 의 열 번은 2~3건). 개정 요지가 서버를 띄울 때마다 달라지는 탓인지 봤는데, 같은 요지에서도 3건과 1건이 갈렸다 — 원인은 확인하지 못했다. 예비 실행은 5144(Select AI, 프롬프트가 들어 있다) · 943(벡터) · 5145(RDF) | 실행 이력 |
| **Select AI 카드에서 「질의 분석」 을 빼고 재료를 DB 에 등록했다**(2026-12-26, 사용자: "LLM만을 이용하는 것이라 맞지 않다", 등록은 그 지시로 했다). 앱은 질문 원문만 넘기고, 프로필 `RULE_OWN_PROFILE`(테이블 일곱)과 주석 · Annotation · Semantic Context `RULE_OWN_GLOSSARY` 를 DB 가 붙인다. 처리 과정 = 프로필 조회 → SQL 생성 → SQL 실행 → 조항 판정 → 연관 조항 SQL · 조회 · 판정. 예시 질문 여덟 × 두 번에 개정 대상 32/48(앞 방식 한 번 12/24), 연동 확인 34/60(8/30). 대표 질문은 4건 가운데 한두 건 — RDF 의 4건과 차이가 드러난다. NL2SQL 메뉴에서도 이 프로필을 고를 수 있고 예시 질문 7건을 넣었다. 되돌리기 `scripts/di_select_ai.py own --drop`(주석과 Annotation 은 남는다). 예비 실행은 **5153**(Select AI) · 943(벡터) · 5145(RDF) | `app/di_select_ai.py` · `di_compare.nlp` · `di_nlsql` · 설계 10.6 ⑧ |
| **테이블 설계서**를 매뉴얼에 넣었다(2026-12-26, 사용자 지시 — 이름만 보고는 어느 기능의 테이블인지 모른다). 정본 `app/table_catalog.py` = 테이블마다 메뉴와 용도, 같은 글을 DB 의 테이블 주석에도 넣었다(기동 때 맞춘다). 이 앱이 쓰지 않는 테이블 둘(`OHLCV_DAILY`, `DBTOOLS$MCP_LOG`)이 있다 — 삭제하지 않았다. 시연 전 점검에 「Select AI 프로필」 항목 추가 | `docs/guides/11` · `tests/test_table_catalog.py` |

앞 절들(4-69 ~ 4-81)과 설계서 12절의 옛 이름은 그때의 기록이라 그대로 두었다.

## 4-83. 다른 세션에서 메뉴 균형과 매뉴얼을 정비할 때 (2026-12-24, 사용자가 예고한 일)

사용자가 「nl2sql & vectorsearch 등」 세션(워크트리 `app-status-ai-profile-issue-d61ce6`)에서 메뉴 사이의 균형과 매뉴얼을 정비한다. 라이브 데모를 만들던 세션은 그동안 쉬고, 다음 날 「처리방식 비교」 부터 이어 간다.

**시작할 때**
- 그 워크트리는 12-10(`bd69234`)에 멈춰 있고 따로 커밋한 것이 없다 → `git merge --ff-only main` 으로 최신을 받는다. `CLAUDE.md` 와 `docs/개발노하우.md` 도 그 뒤에 많이 바뀌었으니 다시 읽는다.
- 읽을 것: 이 절, 4-82(사용자가 화면을 보며 정한 것), 설계 `docs/design/10` 11절(라이브 데모의 화면, 11.5 = 화면의 글), `docs/design/09`(메뉴 재편).
- `docs/_private/` 는 커밋되지 않아 워크트리에 없다. 기본 폴더 `/Users/seunghyunkim/Dev/db26ai-demo/docs/_private/doc_impact_workshop/` 의 것을 읽는다(`00_기준서.md`, `12_온톨로지_설명자료.md`, `13_시연_진행안.md`).

**사용자가 정한 것 — 바꾸려면 먼저 묻는다**
- 라이브 데모의 서브 메뉴 이름과 순서(4-82 의 마지막 줄), 「문서변경 영향도 (기본)분석」 의 세 열.
- 온톨로지와 RDF 그래프의 소개는 Graph 메뉴에서 하고, 라이브 데모에는 그래프의 기술 정보를 두지 않는다.
- 화면에는 설명과 동기를 적지 않는다(이름과 값, 처리 방식 한 줄까지). 설명은 매뉴얼에 적는다. 쓰는 말은 설계 11.5 의 표.
- (2026-12-25 에 끝남 — 이름이 「문서변경 영향도 (자연어)질의」 로 바뀌었다, 4-82 의 마지막 줄) 「처리방식 비교」 는 질문 상자만 정리했고 나머지는 사용자가 의견을 주기로 했다 — 화면을 고치지 않고, 매뉴얼에 적는다면 바뀔 수 있다고 본다.
- 뒤로 미룬 것: RDF 「기본 예제」 교체(6절 29번), SQL튜닝(6절 20번), 운영 VM 배포(승인 없음).

**매뉴얼에 아직 없는 것**
- `01_사용자_가이드` 와 `04_데모_시연_가이드` 에 **라이브 데모 › 문서 변경 영향도 분석의 절이 없다**(AI Agent 와 Graph › RDF 의 문서 온톨로지는 있다). 시연 차례의 재료는 비공개 `13_시연_진행안.md` 에 있다 — 고객 이름과 비공개 문서 세트의 규정 이름, 조항 번호는 옮기지 않는다.
- 세 방식의 숫자를 적는다면 4-81 의 범위와 날짜로 적는다. 「벡터 검색은 못 찾는다」 고 적지 않는다.

**함께 지킬 것**
- 커밋하기 전에 `scripts/check-secrets.sh` 와 함께 비공개 낱말 검사를 돌린다: `bash /Users/seunghyunkim/Dev/db26ai-demo/docs/_private/doc_impact_workshop/check_words.sh`(스테이징한 뒤, 그 작업 폴더에서).
- 개발 서버 8247 은 기본 폴더의 것이다. 워크트리에서 고친 것은 main 에 합친 뒤에 보인다.
- 두 세션이 같은 DB 를 쓴다. 전체 pytest 와 `DI_GRAPH_TEST=1` 은 한쪽에서만 돌린다. `DI_RUN` 에서 고정한 실행 다섯 건과 문서 세트 `own` 은 시연용이니 지우지 않는다.
- 끝나면 main 에 합치고 push 한 뒤 이 문서에 절을 하나 더한다. 라이브 데모 세션은 그것을 읽고 이어 간다.

---

## 4-84. 메뉴 ①~⑥ 균형 맞추기와 매뉴얼 최신화 (2026-12-25, Fable 5.2) — 사용자 요청 "기준은 더 깊은 것", 라이브 데모는 빼고

**요청**: 여러 달에 걸쳐 만든 탭들의 수준 차이를 한 번 맞춘다 — 드러나지 않는 공통 기능과 시연의 깊이. 끝나면 매뉴얼을 통째로 최신화한다. ⑦ 라이브 데모의 파일은 건드리지 않았다(공용 부품은 그쪽 모양이 변하지 않게).

**방법**: 탭별 · 공통 점검(보고 넷) → 대조표 → 묶음 다섯을 한 워크트리에서 동시에 구현(파일 범위를 겹치지 않게) → 통합 검증 → 구조 문서 · 매뉴얼. 커밋 아홉:

| 커밋 | 내용 |
|---|---|
| `7c1a86c` | 개발 서버가 `.claude/` 아래 다른 세션 워크트리의 `.py` 에 다시 뜨지 않게(`reload_excludes` 는 절대 경로) |
| `c7ad8e8` | **⑤ Lock-Free · Priority Transactions 를 전부 실제 실행으로** — 풀 밖 세션 여러 개, 단계마다 SSE(`app/sse.py`). 그 전에는 Priority 6단계 중 5단계가 실행 없이 적어 둔 문구였다 |
| `c12d241` | `app/sqlsafe.py`(요청에서 온 이름 검사) · 422 응답 모양 통일 · `WARM_POOL=off` |
| `c3b15ae` | 공용 부품: 모달 · 패널의 Esc · 포커스(`useEscClose`), `ErrorBox`, `useRunParam`, 차트 색 토큰, `ResultTable` 잘림 표시. ⑥ LLM 리포트 분석: 후속 답 반응성 결함, 원문 HTML 의 CSP sandbox · uuid 세션, 타이머 연출 제거. **빌드가 실제로 타입을 검사한다**(6절 23번 해소) |
| `88a283f` | ② Vector: 모델 이름 검사, `success:true` + `error` 제거, 업로드 끊김 → 문서 `error`, 삭제 확인 창에 연결 표시(`linked`), 검색 설정 유지, 「질의 재작성」 |
| `d27f701` | **③ Duality 를 깊게**: 중첩 뷰 `ORDERS_DV`(+ `DEMO_DV_ORDERS` · `DEMO_DV_ORDER_ITEMS`), 뷰 구조, 테이블 4개 JOIN 비교, 문서 수정의 변경분, 문서 추가 · 삭제, ETag 시뮬레이션 SSE. 뷰 목록이 처음부터 except 폴백으로 돌던 것(`user_views.json_duality` 없음)을 고침 |
| `ac3fb43` | ① NL2SQL: Annotation DDL 의 이름 검사, 정확도 시나리오 잠금(409)과 속성 복원, 대화 프롬프트 · 실행 쿼리 확인, 후속 단추의 conversation_id, 이력의 삭제된 프로필 접기 |
| `945cb64` | ④ Graph · ⑤ OCI: 생성 SQL 검사를 토큰 검사로(`di_nlsql._Statement` 상속), 60초 풀 밖 접속, 조회 SQL 전부 표시, SQL/PGQ 양쪽 실행계획, RDF 실행 쿼리 확인, 늦은 응답 가드 |
| `f1d8c18` | 매뉴얼(가이드 01~09) · CLAUDE.md · 개발노하우 · 기능 지도 · DB 설계서 · API 명세(158개) · 스모크 테스트 |

**화면 글의 기준이 ①~⑥ 에도 적용됐다**(설계 10 의 11.5 — 이름 · 값 · 처리 방식 한 줄). 화면에서 뺀 설명은 `docs/guides/01` 로 옮겼다. 가이드 01 은 3절(Duality) · 5절(Lock-Free · Priority)을 새로 쓰고 4절을 「Graph」, 7절을 「라이브 데모」(문서 변경 영향도 분석 + AI Agent)로 바꿨다.

**검증**
- 전체 pytest(통합된 코드, 확인용 서버 8251): **1,551 통과 · 54 건너뜀**(건너뜀은 `DI_GRAPH_TEST`). ruff · `vue-tsc -p tsconfig.app.json` · 빌드 통과.
- 실제로 돌려 본 것(끝나면 원상): Annotation 59건 제거 → 적용(전후 94건 글자까지 같음) · 정확도 시나리오 1회(26.5초, 두 번째 요청 409, 속성 복원) · Duality 전 흐름(끝에 주문 30 · 명세 95) · PDF 1건 업로드 후 그 문서만 삭제(문서 12 · 청크 787 그대로) · Lock-Free(예약 컬럼의 B 18ms 대 일반 컬럼 2,042ms) · Priority(대기 목표 미설정 → 「대기 지속」, 수동 롤백).
- **가림**: 반영 뒤 8247 에서 실제 환경(`source=real`, mask=true) 응답 14종 전체에 OCID · IP · 이메일 0건(SQL 문장 안도 0건). 가림을 끈 리소스 응답에서는 OCID 79 · IP 54 건이 잡혔다(이메일은 데이터에 없어 탐지기를 대조하지 못했다).
- 8247 반영 후 스모크 30건 통과. 운영 VM 은 같은 날 사용자 승인("배포하자")을 받고 배포했다 — 아래 「운영 배포와 장애」.

**해 보지 못한 것**: 피드백 저장 뒤의 호출문 표시 · ONNX 모델 적재/삭제의 bind 블록 · 업로드 도중 끊김 · CUSTOMERS_DV/PRODUCTS_DV 의 문서 수정(SH 원본) · Priority Transactions 의 자동 롤백 갈래(이 DB 는 `priority_txns_high_wait_target` 미설정) · 속성이 없던 프로필의 정확도 시나리오 복원.

**사용자에게 물을 것으로 남긴 것**(하지 않았다)
1. `ALTER SYSTEM SET priority_txns_high_wait_target` — 자동 롤백을 실제로 보이려면 필요. 공용 ADB 의 시스템 파라미터다.
2. 풀의 호출 제한 시간(6절 28번) — 다른 탭의 동작이 바뀐다.
3. ② 에서 연결된 문서 · 테이블의 삭제를 **막을지**(지금은 확인 창에 연결을 보이기만 한다).
4. ⑥ 「LLM 리포트 분석(시연용)」 을 둘지 줄일지.
5. `AI_QUERY_LOG` 의 테스트 잔재(없는 프로필 96건 · 지운 Gemini 프로필 83건 — 지금은 이력 요약에서 접어 둔다) 삭제.
6. SQL/PGQ 비교의 질문 직접 입력, 「지우기 · 삭제」 용어 통일.
7. ⑤ OCI 의 「코드 밖」 을 「IaC 미관리」 로 바꿨다 — 되돌릴지.
8. ⑥ 설명서의 그림: `img/perf/hc-collect.webp` 에 옛 단추 이름(「까닭 보기」)이 보인다. `start-intake` · `hc-upload` · `hc-alias` · `start-report` · `urgent-report` · `urgent-bar` · `hc-add` 도 글자가 다를 수 있다 — 다시 찍지 않았다.
9. ~~운영 VM 배포~~ — 2026-12-25 배포함(`2b39c6c`).

**운영 배포와 장애 (2026-12-25, 사용자 승인 "배포하자")**
- VM 은 `2aacdf9`(12-19)에서 45커밋을 건너 `85bc704` 로 올라갔고, **서비스가 기동하지 못해 2분 30초쯤 내려가 있었다**(22:58:38 ~ 23:01:01 GMT, 재시작 10번). 원인은 이번 작업의 `7c1a86c` — `reload_excludes` 에 `.claude` 의 절대 경로를 늘 줬는데, 그 폴더가 없는 VM 에서는 uvicorn 이 `NotImplementedError: Non-relative patterns are unsupported` 로 죽는다. `2b39c6c` 로 고쳐(폴더가 있을 때만) 다시 배포했다.
- 배포 스크립트는 첫 배포에서도 종료 코드 0 이었다 — `/opt/db26ai/deploy.sh` 의 상태 확인이 `curl -sf … && echo " <- health OK"` 라 실패해도 멈추지 않는다. 그 스크립트의 정본은 인프라 저장소(`~/Dev/oci-ksh-infra`)라 고치지 않았다 — **사용자에게 알렸다, 고칠지는 사용자가 정한다.**
- 배포 뒤 VM 에서 확인: health 200 · `NRestarts=0` · Duality 뷰 셋과 구조 · 라이브 데모 목록(`docimpact_own` READY) · ⑥ 표본 200 · 매뉴얼 · HTTPS 는 인증 없이 401. 실제 환경 응답 14종의 OCID · IP · 이메일 0건(VM 은 `ENV_MASK=lock`).
- 라이브 데모의 12-24 변경(4-80 ~ 4-82)도 이 배포로 처음 운영에 올라갔다.

**다음 세션이 알 것**
- 확인용 서버: `.claude/launch.json`(gitignore)의 `balance-test` = 워크트리 코드를 8251 에, 리로드 없이 `WARM_POOL=off`. 테스트는 `DB26AI_TEST_URL=http://localhost:8251`. 개발노하우 2절.
- `pytest -q` 는 요약 줄이 안 나온다(`pyproject.toml` 의 addopts 에 이미 `-q`) — `-q` 를 빼거나 종료 코드로 본다.
- 관찰만 하고 원인을 못 본 것: `/api/env/ask` 다섯 번 가운데 한 번이 SQL 생성 단계에서 `DPY-4011` · 창 너비 1,200px 에서 상단 메뉴 끝(라이브 데모)이 상태칩에 가려진다(가로 스크롤 — 전부터인지 확인하지 않았다).
- ⑥ 화면에 남은 옛 낱말 「견주기 전에 볼 것」 · 「읽으면서 걸러 낸 것」 은 서버가 만드는 패널 제목이라 테스트 · 보고서 · 설명서와 같이 바꿔야 한다 — 두었다.

---

## 4-85. 4-84 의 「물을 것」 을 사용자가 정했다 — 여덟 가지를 진행 (2026-12-25, Fable 5.2)

사용자의 답(2026-12-25): 진행 = 배포 스크립트 수정 · 이력의 테스트 잔재 삭제 · Priority 자동 롤백 파라미터 · 풀의 호출 제한 시간 · 연결된 문서 삭제 차단 · 설명서 그림 다시 찍기 · 「삭제」 로 용어 통일 · SQL/PGQ 질문 직접 입력. 그대로 = 「IaC 미관리」 유지 · ⑥ LLM 리포트 분석 그대로.

| 결정 | 한 일 | 확인 |
|---|---|---|
| 이력의 테스트 잔재 삭제 | `AI_QUERY_LOG` 에서 지금 없는 프로필의 행 **190건** 삭제(없는 프로필 98 · 지운 Gemini 프로필 90 · 지운 GROQ 프로필 2). 1,645 → 1,455건. 백업은 기본 체크아웃의 `docs/_private/ai_query_log_removed_20261225.json`(gitignore) | 딸린 피드백 0건. GROQ 2건은 사용자에게 말한 범위(179건)에 없던 것 — 같은 조건이라 함께 지웠고 그렇게 알렸다 |
| Priority 자동 롤백 | `ALTER SYSTEM SET priority_txns_high_wait_target = 10`(앱 계정의 권한으로 됐다) | 시뮬레이션: HIGH 9,853ms 대기 뒤 진행, LOW 의 COMMIT 은 `ORA-63302`, 대기 이벤트 `enq: TX - row lock (HIGH priority)`, 통계 0 → 1. 되돌리기 = 같은 문장에 2147483647 |
| 배포 스크립트 | VM 의 `/opt/db26ai/deploy.sh` 교체(옛 파일 `deploy.sh.bak-20261225`) — 60초 안에 health 가 없으면 로그 30줄과 종료 코드 1. 인프라 저장소 PR `elegant-kim/oci-ksh-infra#8`(**병합은 사용자**) | 기동 확인 부분만 떼어 정상(0) · 실패(1) 시험, 그 뒤 실제 배포 한 번(「health OK (45초)」) |
| 연결된 문서 삭제 차단 | `6a5d481` — `DELETE /api/vector/documents/{id}` · `POST /api/vector/drop-tables` 가 라이브 데모의 내규와 연결됐거나 연결을 확인하지 못하면 409. 화면은 [삭제] 비활성 | 가짜 접속으로 「거부일 때 삭제 함수가 호출되지 않는다」. **실제 서버에 삭제 요청은 보내지 않았다** — 문서 목록의 연결(8건)과 화면의 비활성 단추만 |
| SQL/PGQ 직접 입력 | `975b880` — `POST /api/env/pgq/compare` 의 `custom{sql, pgq}`, `&part=pgq&input=custom` | 예시 3종을 그대로 넣어 예시 비교와 같은 건수, 거부 400, 실제 환경 가림 0건 |
| 풀의 호출 제한 시간 | `319091a` — `session_callback` 으로 접속마다 `DB_CALL_TIMEOUT_MS`(120초), `database.longer` 로 그 자리만 늘림(6절 28번 해소) | 전체 pytest 통과, 조회 다섯 가지의 요청당 시간은 전과 같다. 8247 의 예열(늘린 제한 300초 아래)도 끝남. **하이브리드 인덱스 생성 · ONNX 적재의 늘린 제한은 돌려 보지 않았다** |
| 「삭제」 용어 · 그림 | `09d54f3` — 화면 35곳 · 설명서 24곳 · 서버 문구, 그림 15장 다시 찍음 | Annotation 「제거」 · 입력 비우기 · KMS 편집기 「빼기」 는 그대로. **참고-KMS 그림 7장은 찍지 않았다**(실제 라이브러리가 보일 수 있다 — 지금 화면과 맞는지 미확인) |
| 문서 | `323c4ca` | 가이드 01~04 · CLAUDE.md · 개발노하우 · API 명세 |

**하다가 찾은 것**
- **가림의 구멍(기존 결함, 운영에도 있었다)**: 글 가림 정규식이 종류에 `-` 가 든 OCID(`ocid1.dns-zone…`)를 못 잡아, 실제 환경의 「질문」 결과에 6건이 원문으로 나왔다. 구조로 가리는 응답(현황 · 리소스 · 그래프)은 괜찮았다. `975b880` 으로 고치고 같은 날 운영에 배포했다(사용자 승인 「지금 배포」). **4-84 에 적은 「가림 0건」 은 점검 정규식이 같은 모양을 못 본 값이었다** — 고친 식으로 8247 · 운영을 다시 훑어 0건(가림을 끈 응답의 대조 85건).
- 지우기 전의 조회가 틀린 값을 줬다: `f.log_id in (select log_id from ai_query_log …)` 의 `log_id` 가 바깥 테이블의 컬럼으로 풀렸다(그 테이블의 키는 `id`). 같은 꼴의 DELETE 였다면 피드백 전부가 지워졌다 — 개발노하우 3.3.
- Vector 삭제 차단을 맡긴 에이전트의 시작이 자동 모드에 막혔다(「실제 DB 에 삭제 요청을 보내 거부되는지 확인하라」 는 지시). 실제 삭제 요청 없이 확인하는 지시로 바꿨다 — 개발노하우 3절 끝.

**운영**: VM 은 `6a5d481`(가림 수정 · 직접 입력 · 삭제 차단까지). 그 뒤의 `319091a` · `09d54f3` · `323c4ca` 와 이 절은 Mac 개발 서버에만 있다 — **운영 배포는 사용자에게 다시 묻는다.**

**남긴 것 · 알 것**
- `app/agent.py` 의 `run_team` 은 풀 접속에 300초를 걸고 되돌리지 않는다(실행 뒤 그 접속은 계속 300초). 라이브 데모 파일이라 고치지 않았다 — `database.longer(conn, 300000)` 으로 바꾸면 된다.
- 운영(`ENV_MASK=lock`)에서도 실제 환경의 직접 입력은 열려 있다(값을 자르거나 바꾸는 구문은 거부). 글 모양으로 가리는 방식이라 조건으로 값을 추측하는 것까지 막지는 못한다 — 운영은 로그인 뒤다. 잠글지는 사용자가 정한다.
- NL2SQL › 환경 화면은 프로필의 `oci_compartment_id`(OCID)를 그대로 보인다(11-28 부터, NL2SQL 은 가리지 않는 탭).
- 전체 pytest 가 이번에는 11분 걸렸다(앞은 4분). 그림을 찍는 헤드리스 Chrome 과 에이전트 둘이 같은 서버 · DB 를 쓰던 때다. 요청당 시간은 같았고, 까닭을 더 따라가지는 않았다.
- 서버 둘(8247 · 확인용 8251)이 같은 때 임베딩 모델을 올리면 PGA 한도에 걸린다(`ORA-04036` · `ORA-51966` — 8247 의 벡터 검색 스모크 1건이 한 번 떨어지고 다시 돌리니 통과). 확인용 서버는 끝나면 바로 끈다.

---

## 4-86. Graph 메뉴 재구성 — 「공통」 페이지, 두 모델을 같은 뼈대로, 메뉴는 Graph 가 Duality 앞 (2026-12-25, Fable 5.2)

**사용자 지시(2026-12-25)**: 상단 메뉴에서 Graph 와 Duality 의 자리를 바꾼다. Property Graph 와 RDF 는 UI 의 일관성이 없고, 무엇인지 · 왜 필요한지 · 어떻게 쓰는지 · 다른 그래프 DB 와 무엇이 다른지에 대한 설명 없이 예제부터 나온다 — 두 버튼 앞에 「공통」 을 두고 거기서 설명한 다음 예제를 보이게 한다. 서브메뉴 구성은 맡긴다.

**한 것** (`05de2de` 코드 · `b5fcdd2` 문서)
- 메뉴 순서: NL2SQL · Vector Search · **Graph · Duality** · 생산성 · DB성능관리 · 라이브 데모. 문서의 탭 번호는 **③ Graph · ④ JSON Relational Duality**(CLAUDE.md · 가이드 01 · 04 · 기능 지도 · 코드 주석까지 맞췄다. 이 문서의 지난 절은 그때의 번호 그대로다).
- Graph 의 위 나눔 `공통 | Property Graph | RDF`(`?sub=common|pg|rdf`, 처음 들어오면 공통).
  - **공통**(`&part=why|models|oracle|tour`): 왜 그래프인가 · Property Graph 와 RDF · Oracle 의 그래프 · 예제 둘러보기. **앱에서 설명을 싣는 유일한 화면**이다(「화면은 설명하는 곳이 아니다」 의 예외 — 12-25 균형 작업에서 Graph 화면의 설명을 걷어 낸 뒤, 그래프는 개념 설명 없이 결과 화면을 읽을 수 없다는 지적을 받았다). 글의 정본 `web/src/lib/graphCommon.ts`, 부품 `pages/graph/common/`.
  - **Property Graph**: `정의 | 그래프 탐색 | 질문 | SQL/PGQ`. 「정의」 를 SQL/PGQ 탭에서 떼어 냈다(`GraphDefine.vue`).
  - **RDF**: `정의 | 그래프 탐색 | 트리플 | 추론 | SPARQL`. 「그래프 탐색」 이 새로 생겼다(`rdf/RdfExplore.vue` · `RdfCanvas.vue`, API `GET /api/rdf/graph`) — 추론을 고르면 추론으로 생긴 간선이 점선으로 더해진다. 기본 예제에서만(문서 온톨로지 세트에는 없다).
- 두 모델의 `part` 값이 겹쳐(`define` · `explore`) `Graph.vue` 는 위 나눔이 `pg` · `rdf` 일 때만 그쪽 `part` 를 듣는다.

**「공통」 의 사실 확인**: Oracle 기능 · 표준 · 버전의 문장은 공식 문서로 확인한 것만 적었다(26건 — 출처 표는 세션 작업 폴더에만 있고 저장소에는 없다). 다른 제품은 이름이 아니라 구성(「전용 그래프 DB 를 따로 두는 구성」)으로만 비교하고 성능 우열은 적지 않았다. 문서로 확인하지 못한 둘은 이 DB(23.26)에서 실행해 실측으로 넣었다:
- 한 SELECT 문장에 `GRAPH_TABLE` + 관계형 JOIN + `JSON_OBJECT` + `VECTOR_DISTANCE` 가 함께 돈다(3건).
- 테이블을 UPDATE 한 트랜잭션 안에서 커밋 전에 `GRAPH_TABLE` 질의가 바뀐 값을 본다(0건 → 1건, ROLLBACK 뒤 0건 — 커밋하지 않았다). Property Graph 에만 해당한다.
- 약한 한 줄: 「RDF 는 10g Release 2 부터」 는 11.1 문서의 문장으로 확인했다(10.2 문서 자체는 읽지 못했다).

**확인**: 확인용 서버에서 전체 pytest 1,622 통과 · 54 건너뜀(떨어진 2건은 옛 메뉴 순서 · 옛 주소 규칙을 박아 둔 검사 — 새 상태로 고쳤다). 화면을 직접 열어: 공통 네 나눔(밝은 · 어두운), PG 정의(노드 57 · 간선 161), 옛 `?sub=manage` 넘기기, JOIN · MATCH 비교 15건 일치, RDF 그래프 탐색(원본 30건 · + OWLPRIME 26건 · 노드 패널 → 「트리플에서 보기」 4건 · rdf:type 토글 · 문서 온톨로지 세트에서는 정의로). Mac 개발 서버(8247)에 반영, 새 API 와 기능 지도 순서 확인.

**확인하지 못한 것**: PG 정의에서 [그래프 삭제] → [그래프 생성] 뒤 그래프 탐색이 다시 읽히는지(단추는 옛 동작 그대로 옮겼고 눌러 보지 않았다) · 공통의 바로 가기 가운데 `&run=1` 로 도착한 RDF 추론 화면에서 실행이 걸리는지 · `/api/rdf/graph` 의 「그래프가 없을 때 400」 · 좁은 화면(1,000px 아래)의 RDF 캔버스.

**사용자에게 물어 둔 것**
- **RDF 기본 예제를 Property Graph 와 같은 가상 회사 OCI 환경으로 바꿀지**(6절 29번 — 「나중에」 로 미뤄 둔 것). 권고는 바꾸는 것이다: 지금은 두 모델의 예제 주제가 달라(OCI 환경 대 규범 문서 54건) 같은 데이터를 두 모델로 나란히 볼 수 없다. 바꾸면 `graphCommon.ts` 의 `RDF_EXAMPLE` 과 「한 가지 사실」 · 추론 그림의 이름을 새 어휘에 맞추고, 노드가 늘어난 그래프 탐색의 배치를 다시 본다.
- **운영 배포**: VM 은 아직 `6a5d481`. 그 뒤의 커밋(풀 제한 시간 · 용어와 그림 · 문서 · 이번 Graph 재구성)은 Mac 개발 서버에만 있다.

**남긴 것**: 두 모델의 단추 낱말이 다르다(PG 「그래프 생성 / 그래프 삭제」, RDF 「기본 예제 만들기 / 다시 만들기 / 기본 예제 삭제」) — 예제 교체 때 함께 맞춘다. 공통의 「쓴다(USES)」 그림의 프로젝트 색이 그래프 탐색의 색과 다를 수 있다. RDF 그래프 탐색은 종류와 추론을 함께 켜면 간선 56개로 붐빈다.

---

## 4-87. Graph 의 대표 예제를 바꿨다 — 공통 = 대학 수강, Property Graph = SNS · 금융(+ OCI 사례), RDF = 가족 관계 (2026-12-25, Fable 5.2)

**사용자의 말(2026-12-25, 4-86 직후)**: 공통 메뉴의 구성과 설명은 좋다. 그런데 공통과 RDF 기본 예제에 OCI 환경을 쓰자는 것이 「그래프를 설명하는 최고의 선택이라서인가, 이미 만들어져 있는 그래프를 활용하기 위함인가? 후자라면 OCI 환경을 그래프를 대표하는 예제로 쓰는 것에는 동의할 수 없다」 — OCI 를 모르는 청중에게 어렵다. **내 답: 후자였다**(재사용 + 「같은 데이터를 두 모델로」 라는 논리). 그리고 OCI 환경은 Property Graph 가 더 맞는 데이터다(테이블에 있는 운영 데이터 · 영향 범위와 단계 수 · 간선의 속성 — RDF 는 분류 계층과 포함의 추론 정도의 보조). 사용자가 제안을 승인했고 새 테이블 생성 · 옛 RDF 기본 예제의 삭제도 승인했다.

**구성** (`795824b` 코드 · `f0a9c41` 문서)

| 자리 | 예제 | DB |
|---|---|---|
| 공통(설명용) | 대학 수강 — 학생 5 · 과목 8 · 수강 12 · 선수과목 8 | `GX_CRS_*` · 그래프 `GX_CRS_GRAPH` |
| Property Graph 기본 | SNS — 사람 30 · 게시글 20, 팔로우 99 · 작성 20 · 좋아요 54 | `GX_SNS_*` · `GX_SNS_GRAPH` |
| Property Graph 금융 | 계좌 이체의 이상거래 탐지 — 계좌 40 · 이체 150 | `GX_BANK_*` · `GX_BANK_GRAPH` |
| Property Graph 사례 | OCI 환경(샘플 · 실제) — 화면 · API 그대로 | `ENV_*`(건드리지 않았다) |
| RDF 기본 | 가족 관계 — 14명 · 4세대, 원본 85건 | `RDF_SAMPLE` + 추론 둘(다시 만들었다) |
| RDF 심화 | 문서 온톨로지 — 그대로 | `DI_*` |

- Property Graph 의 데이터 고르기 `&data=social|bank|oci`(기본 social). 새 예제의 나눔은 정의 · 그래프 탐색 · SQL/PGQ(「질문」 과 직접 입력은 OCI 에만). 그래프 탐색에서 대표 질의를 고르면 결과의 노드 · 간선을 강조한다(`&run=<질의 번호>`). 옛 OCI 주소(`source` · `focus` · `view` · `part=ask`)는 라우터가 `data=oci` 를 붙인다 — **`data` 없이 `?sub=pg` 로 들어오면 SNS 가 열린다.**
- 백엔드 `app/pgx.py`(세트의 정의가 데이터 — 테이블 · 고정 씨앗 시드 · 그래프 · 대표 질의 14개와 기대 건수) + `/api/pgx/*` 9개. 화면 `web/src/pages/graph/pgx/`. 통합 테스트는 `PYTEST_GX_*` 한 벌만 만들고 지운다.
- 대표 질의: SNS = 서로 팔로우 6 · 친구 추천 4 · 영향력 5 · 몇 다리 건너 5 · 같은 글에 좋아요 6 / 금융 = 순환 거래 12(고리 3 · 4 · 5단계) · 자금 추적 7 · 경유 계좌 5 · 깔때기 계좌 2 / 수강 = 1단계 2 · 2단계 2 · 여러 단계 5 · 선수과목을 건너뛴 수강 2 · 한 문장에 넷 5. **전부 SQL/PGQ = JOIN = 시드에서 파이썬으로 계산한 답.**
- RDF 가족 관계: 어머니 · 아버지 ⊂ 부모 ⊂ 조상(전이), 자녀 = 부모의 역, 배우자 · 형제자매 대칭, 남자 · 여자 ⊂ 사람. 원본에는 가장 구체적인 관계만 한쪽 방향으로 적어, 추론 예시 넷이 모두 0건에서 시작한다(사람은 누구 14 · 김서준의 부모 2 = RDFS / 김도윤의 조상 8 · 이순자의 자녀 2 = OWLPRIME). 이름 공간이 바뀌었다.
- 공통: 뼈대(네 나눔 · 결론 → 그림 → 표 → 근거)는 그대로, 예제만 대학 수강. RDF 쪽 표기와 추론 그림은 **도식**이다(수강 예제는 RDF 네트워크에 없다 — 캡션에 적었다). 실측 둘을 이 예제로 다시 쟀다: 한 문장에 넷(5건), 테이블을 고치면 커밋 전에도 그래프에 보인다(0 → 2건 → ROLLBACK 뒤 0, 커밋 없음).

**이 DB(23.26)의 SQL/PGQ 실측**(표 33줄은 세션 작업 폴더에만 — 요지는 CLAUDE.md · 개발노하우 3.2): 같은 변수를 양 끝에 둔 고리 `{3,5}` · 패턴 WHERE 안의 집계(시간 창) · 경로 위 COUNT/SUM/LISTAGG · 한 테이블을 정점이자 간선으로 — 된다. `+` · `*`(ORA-40985) · ANY/ALL SHORTEST(ORA-40987) · ACYCLIC · TRAIL · GRAPH_TABLE 안 서브쿼리(ORA-40988) — 안 된다. **두 방식의 소요 시간은 이 규모에서 같다**(12~35ms) — 화면과 대본은 「그래프가 더 빠르다」 가 아니라 문장의 길이(순환 거래: JOIN 52줄 대 SQL/PGQ 10줄)를 보인다.

**Oracle 의 예제 출처**: Graph Developer's Guide 의 Quick Start = 은행 계좌 · 이체, SQL Property Graph 의 예 = 사람 · 친구 · 대학, RDF 문서 = family 그래프 — 공식 문서 본문에서 확인했다(데이터 · 문장은 옮기지 않았다). 「순환 결제 `{3,5}`」 는 블로그 · 실습으로 보이나 본문을 열지 못했다. 교통망 예제는 찾지 못했다(SNS 를 기본으로 고른 까닭 — 교통망의 대표 질문인 가중치 최단 경로는 이 DB 가 지원하지 않는다).

**확인**: 확인용 서버에서 전체 pytest 1,725 통과 · 54 건너뜀. 화면을 열어: 금융 순환 거래 12건의 강조(고리가 붉은 선과 금액으로) · SNS 친구 추천 4건 · 금융 비교 양쪽 12건(52줄 대 10줄) · 옛 주소 → `data=oci` · RDF 가족 탐색(+ OWLPRIME 97건, 술어 칩) · 공통 네 나눔(밝은 · 어두운). Mac 개발 서버(8247)에 반영, `/api/pgx/meta` 세트 셋 · RDF 85건 · 순환 거래 12건 확인.

**확인하지 못한 것**: 화면에서 [예제 생성 · 다시 생성 · 예제 삭제] 를 실제로 누르는 것(생성은 API 로 했다, SSE 단계 표시는 코드로만) · 캔버스의 노드를 마우스로 누르는 것(노드 목록 단추로는 확인) · 예제가 없는 DB 에서의 공통 카드 · 임베딩 소스가 외부 API 일 때의 「한 문장에 넷」 · 가이드의 RDF 예제 생성 시간 「40초쯤」 은 옛 예제의 값이다(가족 예제는 재지 않았다).

**알 것**
- **운영 VM(옛 코드 `6a5d481`)의 RDF 기본 예제 화면은 지금 0건이다** — DB 의 예제가 가족 관계로 바뀌었고 이름 공간까지 달라졌다. 옛 코드에서 「다시 만들기」 를 누르면 옛 54건으로 되돌아간다. 운영 배포를 사용자에게 묻고 있다(미배포 커밋: 풀 제한 시간 · 용어와 그림 · 4-86 · 이번 것).
- 경로 위 `LISTAGG` 의 차례(순환 거래의 「거친 계좌」)는 문서가 보장하지 않는다. 지금은 경로 차례로 나오고 바뀌면 `TestPgx` 가 떨어진다 — 보장되는 길은 `ONE ROW PER STEP` + 바깥 `LISTAGG`(같은 12건).
- 「한 문장에 넷」 은 `doc_chunks` 와 지금 임베딩 모델에 기댄다(예열 안 된 접속의 첫 실행 8초 — 공통 화면은 들어올 때 실행하지 않는다).
- 사람 · 법인 이름은 지어냈지만 흔한 한국 이름이라 실제 누군가와 겹칠 수 있다(법인에는 「(가상)」, 계좌번호 열은 없다).
- 뒤로 미룬 것(사용자와 합의): 새 예제의 자연어 질문(Select AI — 안내문과 정확도 측정이 필요하다). 6절 29번(RDF 기본 예제 교체)은 해소.

---

## 4-88. Graph 화면 다듬기 · 예제의 「질문」 · 시연 전 점검 · DB 끊김 처리 (2026-12-25, Fable 5.2)

**사용자가 화면을 보고 준 네 가지(4-87 직후)** — ① RDF 의 서브 메뉴 줄 순서를 Property Graph 처럼 ② OCI 환경의 「샘플 | 실제」 줄을 없애고 하나만 ③ OCI 환경에만 있는 「질문」 은 쓸모를 판단해 다른 예제에도 넣거나 삭제 ④ OCI 환경은 2D 만, SNS 는 3D 만, 금융은 그대로. **내 판단**: ② 샘플만 둔다(어디서나 같고 가릴 것이 없다 — 실제 환경은 ⑤ OCI 환경 모니터링이 맡는다) ③ 둔다, SNS · 금융에도 넣는다(자연어 → SQL/PGQ 는 Oracle 의 차별점이고 ① 과 이어진다).

**한 것** (`018a0ba` 코드 · `95dc1e5` 문서)
- RDF: 「데이터」 줄 → 나눔 탭, 이름 「기본 예제(가족 관계)」.
- OCI 환경: 「환경」 줄 · 가림 토글 삭제, 항상 샘플. **예외** — ⑤ 의 [그래프] 단추(`source=real&focus=`)로 넘어오면 실제 그래프가 열리고 항상 가린다(「실제 환경 · OCID · IP 가림」 + [샘플 환경으로]). 그래프 탐색은 2D 구성도만(`&view=` 무시, 탐색의 `&run=1` 동작 없음).
- SNS 그래프 탐색은 3D(세트 정의의 `view` — `/api/pgx/meta`). `Graph3D.vue` 는 예제용으로 일반화했다(OCI 는 더 쓰지 않는다).
- **예제의 「질문」**: `app/pgxask.py` · `/api/pgx/ask/meta` · `setup` · `ask`, 프로필 `GX_SNS_PGQ` · `GX_BANK_PGQ`(DB 에 만들었다, NL2SQL 셀렉트에서 제외), 화면은 OCI 질문과 같은 부품(`components/demo/AskView.vue` — `EnvAsk` 와 `pgx/PgxAsk` 가 같이 쓴다). 나눔 = 정의 · 그래프 탐색 · 질문 · SQL/PGQ. 문장을 만들지 못하면 한 번 더 묻는다.
- **측정**(gpt-oss-120b, 765회, 엄격 — 답의 집합과 줄 수가 모두 같다. 표는 세션 작업 폴더에만): 안내문 없음 SNS 36/50 · 금융 28/55, 있음 107/115 · 102/110. **예시 질문은 세트마다 6개 — 10회씩 물어 9회 이상 정답인 것만**(금융의 순환 거래 · 자금 추적 · 경유 계좌 포함). 금융의 깔때기는 2/10 이라 뺐다. 요지는 개발노하우 3.2(방향은 온전한 문장으로 · 5회 묶음이 5/5 와 1/5 로 갈렸다 · LLM 이 만든 문장이 세션을 죽인 일 1회).

**네트워크가 끊긴 동안 고친 것** (`2d3d352`) — 사용자의 Mac 이 휴대폰 테더링(허용 목록 밖)으로 옮겨져 2시간쯤 DB 에 닿지 않았다. 그때 DB 를 쓰는 화면이 오류 없이 「조회 중」 에 100초 넘게 머무는 것을 보고 고쳤다: `database.unreachable()` · `get_pool()` 이 닿지 않으면 None(라우터의 503 이 바로 답한다) · health 1.5초 · 프론트는 DB 다운 중 503 을 재시도하지 않는다 · NL2SQL 첫 화면이 끊긴 것을 「AI 프로필이 없습니다」 로 그리던 것. 실측 100초+ → 0.002초, 망이 돌아오자 재기동 없이 다시 붙었다.

**시연 전 점검** (`19dc119`) — 사용자가 「의견을 바탕으로 앱 전체 업데이트를 네 계획대로」 를 맡겼고(아래) 그 첫 항목. `GET /api/selfcheck?deep=0|1` · 매뉴얼 › 시연 전 점검(`/manual?sub=check`), 헤더의 DB 칩이 연다. 읽기 전용, 그룹 여덟 · 41건 0.7초, `deep` 은 LLM 세 번(8.8초). **지금 이 DB 의 결과: 문제 0 · 주의 1** — 데모 `docimpact`(받은 문서용 자리)가 메뉴에 보이는데 문서 세트 `default` 가 없다(전부터 그랬다, 고치지 않았다).

**확인**: 확인용 서버에서 전체 pytest 1,774 통과 · 54 건너뜀(선택 테스트), 예시가 들어간 뒤 관련 테스트 320 통과. 화면을 열어: 줄 순서(PG · RDF) · SNS 3D 의 마우스 회전과 노드 클릭 · OCI 2D 와 ⑤ 에서 넘어온 실제 그래프(원문 OCID · IP · 이메일 0건) · 「질문」 실제 호출(SNS 4건, 금융 순환 거래 12건 — 생성 6.4초) · 점검 화면(LLM 포함까지) · DB 에 닿지 않는 화면(없는 접속 별칭으로 띄운 서버). Mac 개발 서버 반영.

**확인하지 못한 것**: 3D 의 WebGL 없는 환경 대체 경로 · 「질문」 의 자유 질문 정확도(예시만 쟀다) · 화면에서 [질문용 프로필 만들기] 를 누르는 것(프로필은 API 로 만들었다) · 예제 삭제 뒤 「프로필 없음」 으로 바뀌는 화면(테스트 세트로만).

**사용자의 새 지시(2026-12-25 오후) — 앱 전체 업데이트를 내 계획과 순서로**
의견 질문 셋(이 앱으로 더 할 수 있는 것 · 처음부터 설계했다면 · 라이브 데모와 기존 메뉴의 연결)에 답한 뒤, 「그 의견을 바탕으로 의미 있고 중요하며 바로 효과를 볼 순서로, 네 계획으로 앱 전체 업데이트를 진행하라」 고 했다. **「빼거나 나눴을 것」 은 제외**(DB성능관리 분리 · 개발생산성 재구성 · 임베딩 모델 전환 삭제 · LLM AWR 분석 삭제 — 대안 구상이 아직 없다).
- 내 차례: ① 시연 전 점검(**완료**) ② 라이브 데모 ↔ 기능 메뉴의 양방향 링크(세 방식의 SQL · 벡터 질의 · SPARQL 을 ① ② ③ 에서 열기, 기능 메뉴에서 라이브 데모로 — 설명 글이 아니라 링크) ③ 고객 데이터로 재 보는 측정 화면(질문 세트 · 정답 → 방식별 정답률 — 새 테이블이 필요하면 먼저 묻는다) ④ 그 뒤: 한 데이터로 잇는 종합 사례 · 응답 모양 통일 · 빠진 26ai 기능(Select AI 내장 RAG · 합성 데이터 생성 · SQL Firewall — 이 DB 에서 먼저 실측).
- 여전히 묻는 것: 새 DB 테이블 · 운영 배포 · 인프라 변경(개발/운영 DB 분리 포함).

**알 것**
- **운영 VM 은 `6a5d481` 그대로다** — 4-85 뒤의 커밋이 전부 미배포이고, 운영의 RDF 기본 예제 화면은 0건이다(4-87). 배포를 사용자에게 물었고 아직 답이 없다.
- `AI_QUERY_LOG` 에 source `PGX` 의 확인 · 테스트 흔적이 여덟 줄쯤 있다(id 2156~2219). `TestPgx` 의 LLM 테스트는 돌릴 때마다 한 줄 남긴다. 지우지 않았다.
- 503 문구가 라우터마다 다르다(「데이터베이스에 연결되지 않았습니다.」 / 「DB 연결 없음」) — 응답 모양 통일 때 같이.
- 주간 사용량: 이 작업 중 가장 큰 모델의 주간 한도가 85% 를 넘었다(2026-12-26 13시 KST 초기화). 새 에이전트는 한 단계 작은 모델로 돌렸다.

---

## 4-89. 앱 전체 업데이트 ② ③ — 라이브 데모 ↔ 기능 메뉴 링크 · NL2SQL 정확도 측정 (2026-12-25, Fable 5.2)

4-88 에 적은 사용자의 지시(「네 계획과 순서로 앱 전체 업데이트」)의 둘째와 셋째. 사용자가 자리를 비운 동안 진행했다.

**② 라이브 데모 ↔ 기능 메뉴 링크** (`8e31716`)
- 라이브 데모 → 메뉴: 처리방식 비교의 방식 카드에 그 방식의 메뉴 링크, 처리 과정의 쿼리 머리에 「NL2SQL에서 열기」 · 「Vector Search에서 열기」 · 「RDF에서 열기」. SQL 은 ① 질문의 SQL 직접 실행에, 검색 질의는 ② 검색 · RAG(`mode=vector`)에, SPARQL 은 ③ RDF › SPARQL(문서 온톨로지)에 **채우기만** 한다. 긴 글은 넘김 저장소(`stores/handoff.ts`, sessionStorage 10건)에 두고 주소에는 `&from=live&h=<키>` 만. 받는 화면 위에 한 줄 표시와 [라이브 데모로 돌아가기].
- 메뉴 → 라이브 데모: ① · ② · ③ RDF 의 머리에 「라이브 데모」 단추(그래프가 있는 docimpact 데모가 있을 때만).
- 라이브 데모 파일에는 링크만 더했다(`MethodSteps` · `MethodCard` · `CompareTab` · `graph/rdf/DocSparql`). 서버는 그대로.
- 확인(저장된 실행으로 — LLM 실행은 누르지 않았다): 넘긴 SQL 58건 = 라이브 데모 58건, SPARQL 7건 = 7건.
- **넣지 못한 것**(→ 같은 날 저녁에 넣었다, 아래): 경로 깊이를 정해 실행한 질의(기본 탭 「영향 범위」 등)의 RDF 링크 — `/graph/sparql` 이 깊이 없이 돌려 60초 제한을 넘긴다(`di_docs.sparql` 이 `depth` 를 받게 하면 된다 — 라이브 데모 서버 수정이라 사용자에게 묻는다). 검색 · RAG 로 넘긴 질의는 ② 의 문서 전체에서 찾는다(응답에 문서 번호가 없다).

**③ NL2SQL 정확도 측정** (`bbfb0ae`) — 「고객 데이터로 재 보는 화면」 의 첫 판. **새 테이블 없이** 만들었다(세트는 파일, 결과는 브라우저 — 서버는 남기지 않는다. 그래서 승인 없이 진행했다).
- `/nl2sql?sub=eval` · `GET /api/nl2sql/eval/meta` · `POST /api/nl2sql/eval/run`(SSE) · `app/nl2sql_eval.py`. 세트 파일은 Few-shot 일괄 등록과 같은 형식. 프로필 1~3개 × 반복 1~5회, 총 호출 300까지.
- 판정은 리턴 결과를 정답 SQL 의 결과와 **열끼리 짝지어** 비교한다(값을 정렬해 비교하면 엇갈린 답이 정답이 된다). 여섯 가지: 정답 · 열 초과 정답 · 오답 · 실행 오류 · 생성 실패 · 비교 불가.
- 실측(표본 7문항 × 1회, 화면): Llama 3.3 70B 6/7 · gpt-oss-120b 7/7 — **한 번 잰 값**. 오답 하나를 읽었다(조건을 '인터넷' 으로 만들어 0행 — 판정이 옳다).
- 알 것: 호출은 `AI_QUERY_LOG` 에 `source = EVAL` 로 남아 이력 요약의 평균에 섞인다(`run_select_ai` 에 끄는 인자가 없다) · 정답 SQL 에 열이 많으면 맞는 답이 오답이 된다 · `TO_CHAR` 나 소수 첫째 자리 반올림은 오답이 될 수 있다 · 300회는 5~30분.
- 남은 것: 벡터 검색(질문 → 기대 문서 · 쪽 · 표현의 순위)과 그래프 질문의 측정은 아직 스크립트뿐이다. 세트 · 결과의 DB 보관은 새 테이블 승인 뒤.

**확인**: 전체 pytest 1,791 통과 · 54 건너뜀. 두 화면 모두 직접 열어 눌러 봤다. Mac 개발 서버 반영.
**확인하지 못한 것**: 측정 결과의 CSV · Markdown 내려받기 · 반복 3회 이상의 긴 측정 · [중지] 를 화면에서 누르는 것(API 로만) · 벡터 방식 링크로 넘어간 뒤의 검색 실행(RAG 가 같이 돈다).

**운영 배포**(같은 날 저녁, 사용자 승인 「배포하자」): VM `6a5d481` → `907c23e`(커밋 18개 — 4-86 ~ 4-89 전부). 의존성 변화 없음. 배포 스크립트 종료 코드 0 · 「health OK (15초)」 · `is-active` · `NRestarts=0` · 로그에 Traceback 0건. 운영에서 확인: 시연 전 점검 문제 0 · 주의 1(문서 세트 `default` 가 빈 데모 — 전부터) · 0.5초, 그래프 예제 셋 있음(SNS 3d · 금융 2d · 수강), RDF 기본 예제 85건 · 그래프 탐색 노드 26 · 간선 47(0건으로 보이던 것이 풀렸다), 정확도 측정 표본 7문항, 금융 「질문」 준비됨, `PERF_UPLOAD` 꺼짐, 외부 주소 401(인증). 화면은 인증 뒤라 열어 보지 않았다 — API 로만 확인.

**「영향 범위」 의 RDF 링크**(같은 날 저녁, 사용자 승인 — 라이브 데모 서버 수정): `POST …/graph/sparql` 이 `depth`(1~60)를 받는다. 화면은 실행한 SQL 의 `ALL_MAX_PP_DEPTH(n)` 에서 깊이를 읽어 넘기고(저장된 옛 실행에도 듣는다), 서버는 지금 그래프에서 잰 깊이보다 얕으면 올린다(`di_live.path_depth` — 모자라면 가장 먼 조항이 오류 없이 빠진다). SPARQL 화면에는 「경로 깊이 n」 이 보이고 ✕ 로 해제한다(예시를 고르면 해제). 확인: 저장된 실행의 영향 범위 질의를 넘겨 실행 — 37건 · 0.98초, 라이브 데모가 받은 37건과 같다(화면의 34건은 내규 조항만 · 중복 제거). 해제한 채 실행하는 것(한도 없음, 60초 제한)은 돌려 보지 않았다. 운영에는 아직 없다(VM `907c23e`).

**사용자에게 남은 질문**: 측정 세트와 결과의 DB 보관(새 테이블) · 「영향 범위」 RDF 링크를 위한 라이브 데모 서버 수정 · 다음 차례(④ 종합 사례 · 응답 모양 통일 · 빠진 26ai 기능 실측) 가운데 무엇부터.

---

## 4-90. 앱 전체 업데이트 ④ — 측정 화면 둘 · 컨버지드 질의 · 합성 데이터 · 워크숍 대본 (2026-12-25 저녁, Fable 5.2)

사용자: 「계속 진행하고, 끝나면 네가 제시한 의견을 앱의 어느 메뉴에서 어떻게 확인하는지 쉽게 요약해 달라」. 구현은 에이전트 여섯(작은 모델)에 파일 범위를 나눠 맡기고 통합 · 화면 확인 · 전체 테스트는 직접 했다.

**사용자가 정한 것**(물어서): 측정 세트 · 결과는 브라우저에만(새 테이블 없음) · SQL Firewall 은 읽기 확인만 · 개발/운영 DB 분리는 이번에 보류 · 이 작업이 끝나면 운영 배포.

**먼저 잰 것**(조사 — 코드 없이, 임시 객체는 전부 삭제): 가상 회사 문서 세트로 관계형 조인 + `SEM_MATCH` + `VECTOR_DISTANCE` + JSON 을 한 SELECT 에 넣어 돈다(조 8개 = 그래프만 센 것, 다시 0.1~1.2초 · 예열 안 된 접속의 첫 실행 9~72초) · `DI_DOC`/`DI_CLAUSE` 에 Duality View 가 된다(`aliases` 열을 넣으면 ORA-44975) · 조각과 조는 조각 첫 줄로 167/167 이어진다(조는 `parent_id` 를 따라 올라가 찾는다 — 접두어로 찾으면 매뉴얼에서 절반이 오류 없이 빠진다) · 합성 데이터 생성이 된다(지시문 없이는 글이 영어, 호출마다 상태 테이블이 남는다) · **Select AI 내장 RAG 는 재지 못했다**(`CREATE_VECTOR_INDEX` 의 `location` — Object Storage 나 DB 디렉터리가 필요) · SQL Firewall 은 있고 `DISABLED`, 앱 계정에 켤 권한이 있다(켜지 않았다 — Mac 과 운영이 같은 계정이라 차단하면 둘 다 막힌다) · Select AI Agent 의 툴 종류는 SQL · RAG · WEBSEARCH · NOTIFICATION + 사용자 PL/SQL 함수.

**만든 것**
- **② Vector Search › 정확도 측정** `/vector?sub=eval` — 세트(question · doc · page · expect) × 검색 방식 1~4 × 스위치. 방식별 1 · 3 · 10위 안 적중과 MRR. 검색은 화면의 `/api/vector/search` 와 같은 함수(대조 48/48). 표본은 시연 카드에서 만들어 **문서 이름만 본다 — 변별력이 거의 없다**(방식 비교에는 page · expect 를 적은 파일이 필요하고, 그런 세트로는 아직 돌려 보지 않았다).
- **③ Property Graph › 질문의 정확도 측정** `&part=ask&eval=1` — 안내문 없이/함께 × 반복. 판정은 NL2SQL 측정의 것. 한 번 잰 값(gpt-oss-120b, 표본 6 × 2회): SNS 9/12 · 11/12, 금융 4/12 · 11/12. 안내문 없는 쪽의 오답에는 이름 대신 번호 · `VERTEX_ID` 로 답한 것이 섞여 있다(값 비교라 오답 — 「관계를 못 찾았다」 는 뜻이 아니다).
- **⑦ 문서 변경 영향도 분석 › 컨버지드 질의** `&sub=converged` — 관계형 · JSON(Duality View `DI_DOC_DV` — 첫 실행 때 앱이 만든다, 정의 `sql/setup/67`) · 그래프 · 벡터 · 한 문장. 한 문장의 조 수와 그래프의 조 수가 같은지 값으로 보인다. LLM 없음.
- **① NL2SQL › 합성 데이터** `/nl2sql?sub=synth` — `GENERATE_SYNTHETIC_DATA`, 데모 테이블 둘을 실행마다 만들고 삭제.
- **워크숍 대본** `docs/guides/10`(매뉴얼 `?doc=workshop`) — 시작 전 · 경로 A(의사결정자) · 경로 B(개발자 · DBA) · 막혔을 때.

**확인**: 전체 pytest 1,850 통과 · 55 건너뜀(첫 실행에서 1건 실패 — Vector 서브탭 목록을 박아 둔 테스트가 새 서브탭을 몰랐다, 목록에 더했다). 화면 넷을 8251 에서 직접 돌렸다 — 컨버지드 질의 첫 실행 9.1초 · 조 8 = 8, 합성 데이터 5행 · 12행 뒤 정리, 벡터 측정 표본 48회(1위 안 11 · 11 · 12 · 10, 오류 0), 금융 질문 측정(함께 × 1회) 6/6.

**운영 배포**(사용자 승인 — 「끝나면 배포한다」): VM `907c23e` → `8b07b2a`. 의존성 변화 없음, 배포 스크립트 종료 코드 0 · 「health OK (40초)」 · `NRestarts=0`. 운영에서 확인(VM 안에서 API 로): 시연 전 점검 문제 0 · 주의 1(전부터), 새 meta API 넷 응답, 컨버지드 질의 실행 조 8 = 8 · 1.1초, 워크숍 대본 200, 외부 주소 401(인증). 화면은 인증 뒤라 열어 보지 않았다. 로그의 Traceback 1건은 재기동 때 옛 프로세스가 내려가며 남긴 것이다(lifespan 종료 — 까닭은 따라가지 않았다).

**알 것 · 남은 것**
- 벡터 측정을 만드는 동안 `ORA-51966`(HNSW memory allocation)과 `ORA-20000`(Oracle Text)이 드물게 났다(화면의 `/api/vector/search` 에서도 한 번). 확인용 서버 여럿이 같은 DB 에 떠 있던 때다 — 그 뒤 재현되지 않았고 원인은 확인하지 못했다.
- 합성 데이터 · 개발생산성 시뮬레이션의 「한 번에 하나」 는 서버 프로세스 안에서만 지켜진다 — Mac 과 운영에서 동시에 돌리면 같은 이름의 데모 테이블을 서로 삭제할 수 있다.
- 그래프 질문 측정은 생성 실패 때 한 번 더 묻는다(화면의 질문과 같게) — LLM 호출이 회차 수보다 많을 수 있다.
- 하지 않은 것: API 응답 모양 통일 · AI Agent 에 벡터/그래프 툴 추가 · Duality 메뉴와 라이브 데모 잇기(컨버지드 질의의 JSON 부분이 그 자리를 일부 대신한다) · Select AI 내장 RAG · SQL Firewall 시연(전용 DB 사용자가 필요) · 개발/운영 DB 분리 · 측정 결과의 DB 보관.

---

## 4-91. 정확도 측정 정리 — 그래프 측정 제거 · 벡터 측정 비활성 · NL2SQL 측정용 프로필 (2026-12-25 밤, Fable 5.2)

사용자가 세 측정 화면의 표본 결과를 보고 정한 것. **4-90 의 「③ Property Graph › 질문의 정확도 측정」 은 이 절에서 제거됐고, 「② Vector Search › 정확도 측정」 은 서브탭 단추가 비활성이다.**

1. **Property Graph 의 정확도 측정 제거**(불필요) — `app/pgx_eval.py` · 화면 · 스토어 · 테스트 삭제, `/api/pgx/eval/*` 없음. `pgxask.generate()` 분리는 남겼다(질문이 쓴다). 옛 주소 `&eval=1` 은 「질문」 을 연다.
2. **Vector Search 의 정확도 측정은 단추만 비활성**(「준비 중」) — 실제 문서와 정답 세트(쪽 · 기대 표현)가 준비되면 다시 연다는 것이 사용자의 결정이다. 코드와 API 셋은 남아 있고 `/vector?sub=eval` 은 「환경」 으로 간다. 다시 여는 법은 `Vector.vue` 의 주석.
3. **NL2SQL 정확도 측정** — 프로필 셋이 모델만 달라 모델 비교로만 읽힌다는 지적. 측정용 프로필 여섯 `EVAL_SH_{GPT,LLAMA}_{BASE,ANNO,FEW}`(`scripts/seed_eval_profiles.py`)을 만들고, 화면이 프로필마다 모델 · Annotation · Few-shot 건수를 보인다. 표본 13문항, Few-shot 예시 8건(측정 세트와 다른 질문). 한 번 잰 값(39): gpt-oss-120b 24 · 36 · 36 / Llama 3.3 24 · 32 · 31. 여섯 프로필이 모두 틀린 문항 하나(「프로모션이 적용된」 — `NO PROMOTION` 을 빼야 한다, 그 값은 Annotation 에 없다).
4. **NL2SQL 을 받쳐 주는 기능 조사**(`scratchpad` 의 research_r8 — 저장소 밖): TAS = Trusted Answer Search(질문을 미리 만든 대상에 맞춰 주는 검색 — SQL 을 새로 만들지 않는다, APEX + ORDS 에 설치, 이 DB 에 미설치) · Select AI 의 Semantic Context(`DBMS_AI_SEM`)가 이 DB 에 있다. 앱에 넣을 것은 제안만 했다.

**찾은 것 — 사용자에게 물었다**(앞의 둘은 4-92 에서 고쳤고, 셋째는 `76874f6` 배포로 풀렸다)
- `FEEDBACK` 의 `positive` 는 넘긴 SQL 을 저장하지 않는다(개발노하우 3.4). 앱의 Few-shot 일괄 등록과 정확도 시나리오 ③ 이 그 방식이다.
- SH `PRODUCTS` · `SALES` 의 테이블 COMMENT 가 유통 표본의 글이고, SH Annotation 의 분기 예시(`2000-Q1`)가 실제 값과 다르다. 바로잡으면 다시 재야 한다.
- 운영(`8b07b2a`)의 헤더 프로필 목록에 `EVAL_*` 여섯이 보인다 — 이 절의 코드가 배포돼야 가려진다.

**확인**: 화면 셋을 8251 에서 직접 봤다(측정용 묶음과 설정 표시 · Vector 의 비활성 단추와 `?sub=eval` → 환경 · 그래프 질문에 측정 없음). 전체 pytest 결과는 커밋 메시지에.

**사용자가 정한 다음 차례**: 「하지 않은 것」(4-90 끝의 목록) 논의 → 라이브 데모 「처리방식 비교」 검토.

---

## 4-92. NL2SQL — 기본 모델 gpt-oss-120b · Few-shot 등록 수정 · SH 설명 정정 · Semantic Context (2026-12-25 밤, Fable 5.2)

사용자: 「운영배포하고, 앱의 기본 사용모델을 gpt-oss-120b 로 바꿔주고, 5번까지 다 진행하자. TAS 설치에 필요한 권한은 부여하겠다」. **운영 VM 은 `76874f6`(4-91)까지 배포됐고 이 절의 코드는 아직 운영에 없다.**

1. **Few-shot 등록 수정** — `FEEDBACK` 의 `positive` 는 넘긴 SQL 이 아니라 LLM 이 그때 만든 SQL 을 저장한다(전용 프로필로 재현). 정답 SQL 을 주는 등록(일괄 등록 · 고친 SQL 피드백 · 정확도 시나리오 ③)을 `negative` + `response` 로 바꾸고, 저장된 문장을 다시 읽어 다르면 실패로 답한다. 기존 프로필에 틀리게 들어가 있던 것은 0건. 남은 것: 「피드백 유지」 로 남긴 시나리오 행은 이력 요약에서 👎 로 센다(`ai_log.py`), 👎 를 사유 · SQL 없이 저장하면 `ORA-20000`(원래 있던 동작).
2. **기본 모델** — NL2SQL 의 기본 프로필 = `OCI_SH_GPTOSS`(화면 `PREFER` · 서버 `DEFAULT_PROFILE_PREFER`), 프로필 생성 도우미의 기본 모델도. **AI Agent 샘플 팀의 기본은 `OCI_SH_PROFILE` 그대로** — 전용 팀으로 재니 gpt-oss 는 11~25초(Llama 8초대)이고 답에 실행하지 않은 SQL(없는 컬럼)을 붙였다. 사용자에게 물었다.
3. **SH 설명 정정**(공용 DB) — `PRODUCTS` · `SALES` 의 테이블 COMMENT 를 SH 원래 글로, 값을 적은 Annotation 14개를 실제 값과 대조해 6개를 고치고 다시 적용(59건). 정본 `web/src/lib/annotations.ts`, `sql/setup/51` §5 는 손으로 같이.
4. **측정용 프로필 열하나** — `SEM`(Semantic Context — `DBMS_AI_SEM` 의 custom source + 용어집 함수) 둘과 속성 하나만 다른 셋(`CASE` · `NOCONS` · `AUTO`)을 더했다. 한 번씩 잰 값(39점): gpt-oss BASE 28 · ANNO 33 · FEW 36 · SEM 37 · CASE 36 · NOCONS 35 · AUTO 32 / Llama 26 · 33 · 35 · 38. **재료가 같은 BASE 가 앞 측정에서는 24 · 24 였다 — 몇 점 차이는 흔들림이다**(개발노하우 3.4). 말할 수 있는 것: Annotation 끔 대 켬, 그리고 여섯 프로필이 모두 틀리던 프로모션 문항이 용어 정의를 준 프로필에서만 풀렸다. 용어집은 문항을 아는 상태에서 썼다. 채점이 애매한 문항 둘(고객 0명 국가 포함 · 분기 `2001-1` 표기)은 고치지 않았다.
5. **TAS**(조사만 — 설치 · 다운로드 없음, 계획서는 저장소 밖): TAS 는 버전 조건이 맞지만(APEX 26.1.6 · ORDS 26.3.2) 설치 절차의 정본이 내려받는 zip 의 README 라 ADMIN 이 줄 권한을 확정하지 못했다 — 사용자가 내려받아(Oracle 계정 · 라이선스 동의) README 를 넘겨 주면 이어 간다. 한글 질문이 안 된다는 글(이전 판, 출처 약함)이 있다.

**확인**: 화면(기본 프로필 · 측정용 묶음의 모델별 줄과 다른 속성 표시 · Annotation 59)을 8251 에서 봤다. 전체 pytest 는 첫 실행에서 4건 실패(`ORA-04036` — DB 의 PGA 한도에 걸려 잠깐 연결 안 됨), 그 4건만 다시 · 전체를 다시 돌려 1,844 통과 · 55 건너뜀.

**사용자가 정한 다음 차례**(그대로): 「하지 않은 것」(4-90 끝의 목록) 논의 → 라이브 데모 「처리방식 비교」 검토.

---

## 4-93. TAS(Trusted Answer Search) 설치와 SH 검색 공간 — 화면은 4-95 에서 만들었다 (2026-12-25 밤, Fable 5.2)

사용자가 TAS 26.3 을 이 ADB 에 설치했다(ADMIN, `--skip-widget`). **앱 코드는 바꾸지 않았다 — NL2SQL 메뉴의 화면은 사용자가 「내일」 하기로 했다. 말하기 전에는 시작하지 않는다.**

**DB 에 생긴 것**(운영과 공용): 스키마 `TRUSTED_SEARCH`(패키지 `DBMS_TRUSTED_SEARCH`, 모델 `MULTILINGUAL_E5_BASE_EXTERNAL`) · `TASADMIN`, APEX 워크스페이스 `TAS` 의 관리 앱(100). 제거는 설치 폴더의 `tas-uninstall.sh`. 사용자가 준 권한: `GRANT EXECUTE ON TRUSTED_SEARCH.DBMS_TRUSTED_SEARCH TO DEMO26AI`(ADMIN) · 검색 공간 `sh_demo` 생성과 그 공간의 관리 권한(TASADMIN). 검색 공간을 새로 만드는 권한은 없다 — **`sh_demo` 를 삭제하지 않는다**(다시 만들 수 없다).

**`sh_demo`**(PRIVATE, 게시 버전 1.1): 값 집합 5(연도 · 채널 · 개수 · 직접/간접 · 분기) + 대상 13(① 정확도 측정의 표본 13문항에 대응하는 검증된 SQL, 5개는 파라미터) + 한글 예시 질문 41. 정의와 등록 · 시험 스크립트는 저장소 밖 `docs/_private/tas/tas_scratch_1225.tar.gz`(gitignore — `sh_demo_defs.py` 가 지금 게시된 내용의 원본, `sh_demo_revise.py <새 버전>` 이 다시 게시, `tas_app.py` 가 앱이 쓸 함수). 화면을 만들 때 정의를 `app/` 로 옮긴다.

**쓰는 법**(이 DB 에서 확인): `trusted_search.dbms_trusted_search.search(p_user_query, p_search_space, p_search_record OUT JSON)` — `search_matches[]{rank, search_target_title, score, original_candidate, target_input_matches{이름: 값}, sql, resolved_target_action(표시용 — 따옴표 없이 값을 끼운 글이라 실행하면 안 된다)}`. `preview_search` 는 기록을 남기지 않는다. LLM 없음. 접속의 첫 호출 1.1~1.3초, 이후 가운데 94ms. 대상 ID 는 버전을 복제하면 바뀐다 — 앱은 제목으로 찾고, **TAS 가 돌려준 SQL 이 아니라 앱의 정의에 있는 문장**을 값 집합에 있는 값만 bind 해 읽기 전용으로 실행한다. SQL 대상의 `target_inputs.name` 은 콜론 없이.

**잰 것**(한 번씩, 31문항 — 결과를 보고 예시 질문을 한 번 고친 뒤의 값이라 낙관적이다): 표본 원문 13/13 · 바꿔 쓴 한글 13/13(고치기 전 11, 값까지 10) · 조사가 붙은 값 12 가운데 11(고치기 전 6).

**화면을 만들 때 지킬 것**
- **TAS 는 「모른다」 고 하지 않는다.** 업무 말투의 없는 질문(「이익이 가장 큰 제품」 · 「직원별 급여」)에 가장 가까운 대상을 정답과 같은 점수(0.0325~0.0328, 순위 융합 값)로 돌려준다. 공간 설정 `TRUSTED_SEARCH_ENABLE_GARBAGE_QUERY_DETECTION`(지금 true)은 날씨 · 인사말 같은 것만 거른다(0건). 「검증된 답」 이라고 단정하지 않고 가장 가까운 등록 질문과 적용된 값을 보인다.
- **값을 못 뽑으면 말없이 기본값이다.** 동의어는 글자 그대로라 조사 꼴마다 등록해야 하고(「2001년을」), 범위 밖의 값(2005년) · 숫자만 적은 값 · 값 둘은 기본값이나 하나로 간다. 응답은 뽑힌 값인지 기본값인지 알려 주지 않는다.
- 영어로 등록한 대상에 한글로 물으면 맞지 않는다(표본 검색 공간에서 3/3 오답) — 예시 질문은 한글로.
- 모델을 접속마다 올리니 풀 접속이 아니라 전용 접속 하나로 부른다(PGA 한도 3GB).
- 시험하지 않은 위험: `tas_ctx_pkg.set_identity` 를 `EXECUTE ANY PROCEDURE` 계정이 부르면 TAS 사용자를 사칭할 수 있어 보인다. 표본 검색 공간 `demo brokerage` 는 PUBLIC 이다.

**DB 밖의 에이전트 제품과의 비교(제안 5번)는 하지 않는다** — 사용자 결정(2026-12-26). 그 제품은 이 앱의 화면 · 문서 · 코드에 적지 않는다.

**사용자의 답을 기다리는 것**: 4-92 이후 코드의 운영 배포(운영은 `76874f6`) · AI Agent 기본 모델(Llama 로 보류 중). 그 뒤 차례는 그대로 — 「하지 않은 것」 논의 → 라이브 데모 「처리방식 비교」 검토.

---

## 4-94. DB 객체의 이름 규칙 — 3자리 기능 코드 (2026-12-26, 사용자 지시, Opus 5.6)

사용자: 테이블 이름에 일관성이 없어 관리가 어렵다 → 계획을 듣고 「코드는 3자리로, 반영하고 운영 배포까지」.

**규칙** `<코드 3자리>_<묶음>_<대상>` — `APP` 앱 공통 · `NLQ` NL2SQL · `VEC` Vector Search · `PGR` Property Graph · `ENV` OCI 환경 · `JDV` JSON Duality · `TXN` 생산성 시뮬레이션 · `DIA` 문서 변경 영향도 분석. 뷰 · 그래프 · 인덱스 · 함수 · 질문용 프로필도 같은 코드로 시작한다. 정본은 `app/table_catalog.py`.

| 묶음 | 바꾼 것 | 커밋 |
|---|---|---|
| 1차 | `AI_*_LOG` · `LIVE_DEMO` → `APP_*`, `POC_*` · `DEMO_SYN_*` → `NLQ_*`, `GX_*` → `PGR_*`, `DEMO_DV_*` · `*_DV` → `JDV_*`, `DEMO_LOCKFREE_*` · `DEMO_PRIORITY_*` → `TXN_*`, `RETAIL_DEMO_PROFILE` → `NLQ_RETAIL_PROFILE` | `18e61a0` |
| 2차 | `DOCUMENTS` → `VEC_DOC`, `DOC_CHUNKS` → `VEC_CHUNK`, 벡터 인덱스 둘은 지우고 새 이름으로 다시 만듦 | `fd5a19a` |
| 3차 | `DI_*` 21개 → `DIA_*`, `DI_DOC_DV` → `DIA_DOC_DV`, `RULE_OWN_*` · `RULE_GLOSSARY` → `DIA_*`(다시 등록), 저장된 실행 결과 24건 안의 이름까지 | `7af8918` |
| 관리 | 이름 규칙 검사 · 옛 이름이 다시 나오는지 · `CREATE TABLE` 에 적지 않은 이름이 있는지(`tests/test_table_catalog.py`), 테이블 설계서의 표를 만드는 `scripts/gen_table_doc.py`, `ONNX_TEMP` → `VEC_ONNX_FILE` | 이 절과 함께 |

**그대로 둔 것**: SH 표본 8개(Oracle 표준 이름)와 `OCI_SH_*` · `EVAL_SH_*` · `OCI_CHAT_PROFILE`, `ENV_*`(이미 3자리 — 인프라 저장소와의 계약), Oracle 이 만드는 저장소(`DEMO_RDF#*` · `DR$*` · `VECTOR$*` …), RDF 네트워크와 그 안의 그래프(`DI_OWN_*` — 테이블이 아니고, 다시 만들면 저장된 분석과 고정한 실행이 낡음이 된다), 파이썬 모듈 이름(`app/di_*.py`), 이 앱의 것이 아닌 둘.

**바꾸기 전과 비교**: 테이블 58개의 행 수(호출 이력만 늘었다) · 그래프 넷과 Duality View 넷의 건수 · 주석 272 · Annotation 171 · 외래키 68 · 인덱스 116 이 같다. 영향 분석의 결과(JSON)가 같다. 시연 카드 13장의 키워드 검색 1위가 같고, 다시 만든 HNSW 의 상위 10개가 정확 검색과 130/130 겹친다.
함정(따라오는 것과 깨지는 것, 차례)은 개발노하우 3.3. 되돌리려면 옛 이름으로 `RENAME` 하고 이 커밋들을 되돌린 뒤 그래프 · 뷰 · 벡터 인덱스 · 프로필을 다시 만든다.

## 4-95. ① NL2SQL › Trusted Answer Search 화면 (2026-12-26, Fable 5.2)

4-93 에서 미뤄 둔 화면. 사용자: 「다음 진행해줘」.

- **화면** `/nl2sql?sub=tas`(서브탭 「정확도 측정」 과 「합성 데이터」 사이): 질문 → 왼쪽 TAS(대상 · 가장 가까운 등록 질문 · 점수 · 적용된 값 · 등록된 SQL · 리턴 결과 · 다음 후보), 오른쪽 Select AI(생성된 SQL · 리턴 결과) → 리턴 결과 일치 · 불일치. 아래 접이식 「등록된 대상」. TAS 쪽이 먼저 그려진다. 딥링크 `&q=<질문>&run=1`.
- **서버** `app/tas.py`(정의의 정본 · 검색 · 답) · `app/routers/tas.py`(`GET /api/nl2sql/tas/meta` · `POST /api/nl2sql/tas/ask` SSE) · `scripts/tas_sh_demo.py`(`--show` · `--check` · `--publish`) · 시연 전 점검 항목 `nl2sql.tas`. 정의는 4-93 의 `sh_demo_defs.py` 를 값이 바뀌지 않게 옮겼고 `--check` 가 「같음 — 값 집합 5 · 대상 13」 이었다(`--publish` 는 돌리지 않았다 — 미검증).
- **한계를 화면에 싣는 방식**: 1위를 「검증된 답」 이라 부르지 않는다. 적용된 값이 기본값과 같고 질문에 그 값(동의어)이 없을 때만 「기본값」 을 붙인다 — 「2000년 인터넷」 처럼 말한 값이 기본값과 같은 경우에 붙지 않게 앱이 질문을 글자 그대로 찾는다(`mentioned`). 일치 종류가 예시 질문이 아니면 칸 이름이 「일치한 대상 설명 / 제목」.
- **확인**(8251, `OCI_SH_GPTOSS`, 한 번씩): 「2001년 온라인에서 가장 잘 팔린 제품 분류는?」 — TAS 는 Internet · 2001 로 3건(검색 1.23초 — 접속의 첫 호출), Select AI 는 「잘 팔린」 을 수량으로 읽어 1건 → 불일치(생성 34초). 「2005년 분기별 매출액」 — TAS 는 2000 「기본값」 으로 4건(검색 79ms), Select AI 는 2005 조건으로 0건. 에이전트가 본 것: 등록된 질문 2건 일치, 업무 말투의 없는 질문은 TAS 가 「매출액 상위 제품」 을 돌려줌, 엉뚱한 질문은 일치 없음.
- **테스트**: DB 없는 단위 테스트와 TAS · 기능 지도 통합 테스트 232 통과. **전체 pytest 는 돌리지 않았다** — 다른 세션이 같은 DB 에서 작업 중이다(4-83 의 규칙).
- 확인하지 못한 것: 「준비 안 됨」 화면, DB 미연결 503, 전용 접속의 재접속, 종료 때 닫기(코드와 단위 테스트까지만). Select AI 의 생성이 30초를 넘긴 적이 두 번 있다 — 시연에서는 TAS 열이 먼저 보인다.
- **운영 배포함**(2026-12-26 낮, 사용자 승인 — 운영 VM `039842f`): 종료 코드 0 · health OK 10초 · 재시작 0 · Traceback 0. 운영에서 본 것: 시연 전 점검 `nl2sql.tas` ok(실패 0), meta 대상 13, 「2001년 분기별 매출액을 알려줘」 → TAS 4건(연도 2001, 검색 1.2초 — 접속의 첫 호출) = Select AI 4건(생성 4.5초), 리턴 결과 일치. 운영 화면은 로그인 뒤라 열어 보지 않았다.

**남은 것**: AI Agent 기본 모델(Llama 로 보류 중, 사용자 답 없음). 그 뒤 차례는 그대로 — 「하지 않은 것」(4-90 끝의 목록) 논의 → 라이브 데모의 (자연어)질의 검토(옛 「처리방식 비교」 — 12-25 밤부터 다른 세션이 다시 만들고 있다).

## 4-96. 문서 변경 영향도 분석 — 나머지 문서와 시나리오, 처음 보는 문서에서 잰 값 (2026-12-26, Opus 5.6) — 사용자 요청 "11단계 진행하자"

설계 10 의 작업 계획 11번. 가상 문서 23건을 새로 쓰고 기존 내규 8건을 실제 분량으로 늘렸다(원고는 비공개 폴더). DB 의 문서 세트 `own` 과 그래프, Vector Store 의 내규, 예시 질문 13개와 정답표를 모두 바꿨다.

| | 전 | 지금 |
|---|---|---|
| 문서(외부 · 내규) · 버전 | 10 (2 · 8) · 12 | 38 (7 · 31) · 47 |
| 내규의 조 · 조항 단위(모든 버전) | 64 · 2,410 | 563 · 6,906 |
| 개정 · 변경 이벤트 · 개정 조항 | 2 · 15 · 5 | 9 · 105 · 28 |
| 트리플(적재 · 추론) · 만들기 | 7,474 · 9,767 · 188초 | 22,961 · 25,892 · 181초 |
| 정비 대상 · 연동 확인 | 16 · 19 | 63 · 85 |

**처음 보는 문서에서 잰 값**(고치기 전 → 고친 뒤. 자세한 것은 설계 6.4 · 6.6 · 5.8 · 10.6 ⑨ · 11.2):

| 단계 | 처음 | 지금 |
|---|---|---|
| 규칙 추출 — 인용 · 기준 수치 | 95.9% · 88.8% | 모두 |
| 정비 대상(고칠 조 54, 연동으로 찾은 것 포함) | 40 | 52 |
| 질의 분석(새 질문 40개 × 2) | 56 / 80 | 61 / 80 |
| 개정안(고칠 조 54) | 42 | 42 |

**세 방식의 비교에서 달라진 이야기**: 개정 대상을 찾는 수는 벡터 방식이 54 가운데 44~48, RDF 가 52 다. 앞의 세트에서 보이던 차이(8~13 대 16)의 상당 부분은 그 세트를 보며 다듬은 몫이었다. 차이가 남는 곳은 이어진 조항(연동 확인), 계산한 기준 수치와 근거, 개정 전체를 묻는 질문, 시간(5초 대 35~51초), 돌릴 때마다 같은 답이다. **시연의 말도 여기에 맞춘다** — 대표 질문을 「협회 심사 기간이 늘면 광고 심사 신청은 며칠 전까지 해야 하나?」 로 바꿨다(시연 가이드).

**문서가 늘어 고친 것**: 이행 관계의 후보 수, 반영 위치의 점수(5.7), 벡터 방식에 보일 조 20 → 30, Select AI 의 판정 묶음 12 → 30, 질의 분석의 임시 번호와 옛 조 번호, 용어 정의를 거친 연동 대조, 개정이 9건인 화면(「전체」 단추, 식별 조항으로 이동, 확인 필요 n건 접이), 추론 전후 비교의 개정 조항(2건 → 11건).
**찾아서 고친 결함**: 정답표에 빈 칸이 있으면 비교 실행이 통째로 실패(예시 질문 둘) · 일본어가 섞인 LLM 답이 화면에 나옴 · `di_make_pdf.py --only` 가 목록을 지움 · 벡터 방식이 접속을 84개까지 열던 것.

**알려진 한계**
- 찾지 못하는 조 둘(이해상충 규정 제14조, 대체투자 지침 제9조), 내규 간 불일치 6건 가운데 1건은 잘못 이어진 것.
- 개정안 하나(「임직원 금융투자상품 매매 지침」 제10조)는 회사 계산의 예외를 임직원의 매매에 넣어 틀렸다. 대조 질문에 한 줄을 더해 봤지만 그 답은 그대로이고 다른 답이 나빠져 되돌렸다.
- LLM 을 많이 쓰는 측정은 GenAI 요청 한도 때문에 하나씩만 돈다.

**다시 만드는 차례**(원고를 고쳤을 때): `di_make_pdf.py` → `di_extract_check.py` → `di_load.py --replace` → `di_llm.py own --cache …` → `di_sync.py own --base …` → `di_vector.py own --pdf … --replace` → `di_scenario.py own` → 화면에서 분석과 개정안. 자료와 명령은 비공개 폴더의 `measure/s11/` 과 `13_시연_진행안.md`.

**운영 배포함**(2026-12-26 오후, 사용자 승인 — 운영 VM `6d0cb0d`): 종료 코드 0 · health OK 10초 · 재시작 0 · Traceback 0. 운영에서 본 것: 시연 전 점검 실패 0(주의 1 — 문서를 넣지 않은 고객사 데모), 개정 9건 · 개정 조항 28 · 내규의 조 563, 저장된 분석과 개정안, 추론 비교 2 → 11건, 대표 질문은 Select AI 7영업일(68초 — 기동 직후) · RDF 9영업일(7.2초), 전에 실패하던 질문의 벡터 · RDF 실행. 운영 화면은 로그인 뒤라 열어 보지 않았다.

### 4-97. ⑥ DB성능관리를 운영 웹에서도 쓰게 했다 (2026-12-26 오후, 사용자 결정)

2026-12-03 의 결정(고객 자료는 로컬에서만, 운영은 올리기를 끈다)을 사용자가 바꿨다 — 다른 메뉴도 문서를 받는데 이 메뉴만 막을 까닭이 없고, 고객사 망에서 막히면 그때 Mac 의 앱을 쓰면 된다.

- **설정 셋**: `PERF_UPLOAD=on` · `KMS_DIR=/opt/db26ai/kms` · **`KMS_SHARE=on`(새로 만든 것)** — 다른 컴퓨터의 브라우저에도 지식 라이브러리와 바꾼 판정 기준을 보여 준다. 없으면 전과 같이 그 컴퓨터에서 온 요청에만. 켠 서버는 복사본이라 어디서 온 요청이든 고치지 못한다(403).
- **`scripts/kms_sync.sh`**: Mac 의 라이브러리를 SSH 로 보내고 해시로 대조한다. 저장소를 거치지 않는다. 접속할 곳은 `KMS_DIR` 옆의 `_운영서버.txt`.
- **화면**: 「이 Mac에서 분석」 → 「받은 자료 분석」, 올리는 동안 「파일 올리는 중… n%」, 제한 시간 10분 → 30분. 설명서 그림 둘을 다시 찍었다.
- **크기 한도는 그대로 4GB**: 줄이자고 했다가 재 보고 거뒀다(설계 07 §7 — 정기 점검 한 벌 762MB 에 메모리 약 400MB · CPU 3.8초, 2.9GB zip 에 212MB). OCPU 를 늘릴 까닭도 없다(앱이 프로세스 하나라 몇 건이든 CPU 하나를 나눠 쓴다).
- **확인한 것**: 운영과 같은 설정의 시험 서버에 프록시를 거친 것 같은 요청으로 — 실제 한 벌(zip 138MB) 200 · 화면 12개 · 바꾼 기준으로 판정 · 라이브러리 368건 읽기 · 고치기 403. 열린 서버 · 닫힌 서버 · Mac 조건 셋에서 ⑥ 의 API 테스트. 느린 회선을 흉내 내 진행률.
- **운영 배포함**(같은 날 저녁, 사용자 승인 — 운영 VM `95c8507`): `scripts/kms_sync.sh`(파일 376개, 해시 같음) → `.env` 세 줄 → `/opt/db26ai/deploy.sh` 종료 코드 0 · health OK 10초 · 재시작 0 · Traceback 0.
  - 라이브러리 368건 · 용어 396개 읽기, 바꾼 판정 기준 적용, 고치기 셋 모두 403. 로그인한 브라우저로 지어낸 정기 점검 한 벌을 올려 분석 → 진단결과 → 보고서 → 참고-KMS 까지 열었다. 프록시(Caddy)를 거친 160MB 업로드 통과.
  - 속도(지어낸 768MB, zip 150MB): 분석 21초 · 메모리 최대 722MB · 그동안 다른 요청 최대 0.03초. 두 건을 동시에 넣으면 각각 40초 · 987MB. 고객 자료는 운영에서 재지 않았다. 측정 자료는 운영에서 지웠다.
  - 네트워크 때문에 건너뛰었던 DB 통합 테스트까지 전체 1,967개 통과(건너뜀 1 — 합성 데이터의 LLM 호출).

## 4-98. 문서 변경 영향도 분석 — 설명서 두 편, 「사용 설명서」 단추, 운영 반영 (2026-12-26 저녁, Opus 5.6) — 설계 10 의 작업 계획 13

사용자: 「12단계는 아직 문서를 주지 않아서 할 수 없다 … 지금은 13단계를 진행하자」. **12는 보류다**(취소될 수도 있다. 사용자가 말할 때까지 먼저 꺼내지 않는다).

**만든 것**

| 무엇 | 어디 |
|---|---|
| 라이브 데모 ① 따라 하기 — 화면 순서대로, 이럴 땐, 말 풀이 | `docs/guides/12_…`, 매뉴얼 `?doc=live-start` |
| 라이브 데모 ② 온톨로지 — 흐름, 사례 하나, 모델, 추론, 조치 규칙, 세 방식, 시연에서 설명하는 차례와 조심할 말 | `docs/guides/13_…`, `?doc=live-onto` |
| 그림 18장(화면 16, 구조 그림 2) | `docs/guides/img/live/` |
| 페이지 머리의 「사용 설명서」 단추 — 서브탭(과 테이블 모델, 온톨로지 모델)에 맞는 제목을 연다 | `web/src/pages/live/LiveHelp.vue`, 짝은 `lib/live.ts` 의 `LIVE_HELP`, 앵커 검사 `tests/test_guide_docs.py` |
| 사용자 가이드 7절을 줄이고 새 설명서로 이었다. 시연 가이드, 워크숍 대본의 링크 | `01` · `04` · `10` |
| 문서 세트를 고쳤을 때 돌리는 차례 | `02_운영_가이드.md` 1-4 |

**그림을 만드는 법 — 다시 찍을 때.** 저장소가 공개라서 그림 속의 규정 이름, 조항 번호, 외부 규정의 본문을 예시로 바꿔 찍는다. DB 와 화면 코드는 건드리지 않고, 헤드리스 Chrome 에서 `JSON.parse` 를 가로채 응답의 글을 이름표로 바꾼다. 찍은 뒤 화면의 글에 옛 이름이 남았는지 확인하고(`leaks()`), 그림은 눈으로 본다(낱말 검사는 그림 속 글을 못 본다).
도구는 비공개 폴더에 있다: `docs/_private/doc_impact_workshop/guide_shots/`(`node all.mjs <이름…>`, `node figs.mjs`). 폭이 좁은 그림은 설명서 화면에서 크게 늘어나므로 양옆에 흰 여백을 넣는다.

**바로잡은 숫자**: 개정안 전체 생성을 「40~70초」 라고 적어 둔 곳이 있었다(시연 가이드, 기능 지도, 설계 11절 — 문서 10건일 때의 값). 지금은 개정 9건, 63조에 501초다 → 8분쯤, 시연 중에는 만들어 둔 것을 쓴다고 고쳤다.

**확인한 것**: 단추 일곱 곳을 눌러 모두 맞는 제목으로 갔고 그림 18장이 열렸다(Mac). 전체 테스트 1,970개 통과, 건너뜀 1. 운영 배포(`8624fde`) 뒤 health OK, 재시작 0, Traceback 0, 두 설명서와 그림이 운영에서도 나온다.

~~**남겨 둔 것**: 테이블 모델 화면의 `DIA_CHANGE` 이름표~~ — 4-99 에서 「변경 이벤트」 로 맞추고 다시 쟀다.

## 4-99. 문서 변경 영향도 분석 — 「변경 이벤트」 로 이름 맞추기, 정답표의 독립 검토, 실무자 검토표 (2026-12-26 밤, Opus 5.6)

사용자: 「보안은 안한다. 남은과제에서도 삭제한다. SQL튜닝과 DB성능관리 남은것은 여전히 남은과제로 남겨두자. 라이브 데모 남은것 지금하자」. 라이브 데모에 남아 있던 두 가지를 했다.

**① 이름** — 코드, 문서, 화면, DB 의 테이블 주석에서 「변경 사건」 을 「변경 이벤트」 로 맞췄다. 동작에 닿는 것은 `app/di_tables.py` 의 `DIA_CHANGE` 이름표 하나다(DB 주석이 되어 Select AI 의 프롬프트에 실린다).
예시 질문 13개로 앞뒤를 쟀다(showsql → 실행 → 정답 조항이 조회 결과에 든 수, 한 번에): 고칠 조항 43.4(다섯 번), 44.7(세 번) → 46.5(네 번), 확인할 조항 36.4, 37.7 → 39.5. **흔들림 안이다 — 이름은 결과에 영향이 없다.**

**② 정답표** — 정답표는 앱을 만든 쪽이 정했다. 정답을 모르는 검토자 셋(LLM 서브에이전트, 내규 31건의 전문과 개정 내용만 줬다)에게 따로 정하게 해서 맞춰 봤다.

| 고칠 조항 54 에 대해 | 수 |
|---|---|
| 검토자도 고칠 것 | 45 |
| 검토자는 확인할 것 | 9 |
| 검토자가 빠뜨린 것 | 0 |
| 검토자만 고칠 것이라 한 것 | 18 — 글을 다시 읽고 **6건은 정답표가 틀려 고쳤고** 12건은 해석이나 넣을 자리의 문제라 실무자에게 묻는다 |

고칠 조항 54 → 59, 확인할 조항 55 → 52. DB 의 정답표(`DIA_ANSWER`)도 바꿨다. 저장해 둔 답을 새 정답표로 다시 셌다(LLM 을 다시 부르지 않았다): **결론은 같다**(벡터 48 · 51 / 59, RDF 56 / 59 — 설계 10.6 의 ⑨). 고정한 비교 결과의 질문은 바뀐 조항과 관계가 없다.

**③ 실무자 검토표** — 사람의 확인은 앱이 대신할 수 없다. 준법감시나 규정 관리를 하는 사람에게 줄 엑셀을 만들었다: 비공개 폴더의 `실무자_검토표.xlsx`(시트 여섯 — 안내, 먼저 볼 것 21, 고칠 조항 50, 함께 확인할 조항 43, 빠진 조항, 외부 규정 개정 전후). 「먼저 볼 것」 만 봐도 된다. 채운 것이 돌아오면 정답표에 반영하고 `measure/review/` 의 스크립트로 다시 센다(LLM 없이 1분).

**확인한 것**: 전체 테스트와 ruff, 테이블 모델 화면(「변경 이벤트」). 운영 배포(`b1d2766`, 사용자 승인) 뒤 health OK, 재시작 0, Traceback 0, 운영의 테이블 모델과 DB 주석도 「변경 이벤트」 다.

## 5. 절대 지켜야 할 규칙 (발췌 — 정본은 `docs/개발노하우.md`)

- **커밋 전 시크릿 게이트 필수.** 저장소가 GitHub 공개다. 한번 push 된 시크릿은
  force-push 해도 회수 불가 — 유일한 수습은 키 로테이션.
- **`except: pass` 금지.** 삼켜야 해도 `logger.warning` 은 남긴다. 성공 카운트는 실제 성공분만.
- **`VECTOR_EMBEDDING` 은 항상 `(SELECT ... FROM dual)` 스칼라 서브쿼리로 감싼다** (100배).
- **프론트를 고치면 `npm run build` + 재기동.** (Vite 해시 파일명이라 캐시버스팅 버전은 없다)
- **검증이 끝난 변경은 묻지 말고 커밋·푸시.** 작게 자주.
- 확인을 구하는 것: 시크릿 수정, `push --force`, `DROP TABLE`/조건 없는 `DELETE`.

## 6. 열린 과제

| # | 내용 | 근거 |
|---|---|---|
| 1 | **런타임 임베딩 전환의 HNSW 차원 함정** — 새 화면(5-6)은 인덱스 모델 ≠ 현재 모델이면 **경고 배너**를 띄우고 소스 전환 때 초기화를 묻는다. 자동 인덱스 재생성은 아직 없다(백엔드) | `개발노하우.md` 3.2 · `stores/vector.ts` `dimensionWarning` |
| ~~2~~ | ~~테스트·린트 없음~~ **해소** — pytest 45개 + ruff (`4fee5ae`) | — |
| 3 | **API 응답 구조 불일치** (D11) — `data`/`chunks`/`sql_data`/`models`. SPA 이식 때 정규화 | `개발노하우.md` 3.4 |
| ~~4~~ | ~~프론트 SPA 이식~~ **해소** — Phase 4·5·6 완료(2026-09-05). 레거시 삭제, 7페이지 새 화면 | `docs/design/05_SPA_이식_설계서.md` |
| ~~5~~ | ~~인앱 매뉴얼 미구현~~ **해소** — Phase 3 완료 (위 4-2) | — |
| ~~7~~ | ~~GROQ_SH_PROFILE 이 ORA-20404 로 실패~~ → **Groq 를 아예 제거하기로 방향 결정(2026-10-11, 과제 10)**. 원문: **GROQ_SH_PROFILE 이 ORA-20404 로 실패** (`Object not found - bearer://api.groq.com/openai/v1/chat/completions`). **2026-09-07 범위 축소: 네트워크 ACL 은 정상**(`dba_host_aces` 에 CONNECT·RESOLVE·HTTP 가 GEMINI 와 동일하게 부여돼 있음) → 남은 원인은 `GROQ_CRED` 의 API 키다. 수습은 키 재발급 후 `DROP_CREDENTIAL` → `CREATE_CREDENTIAL`(51번 §3). 시크릿 영역이라 **사용자 판단**. 그동안 화면 기본 프로필은 GEMINI | 4-9 · 4-14 |
| 8 | AWR 후속 질문이 Gemini 에서 가끔 120초 타임아웃(httpx) 또는 비정상 장문(918k자) — 상한 40k 로 방어했고 타임아웃은 그대로 오류로 보인다 | `routers/awr.py` |
| 9 | **GEMINI 경유 GENERATE 가 수백 초 걸리거나 타임아웃 — 원인은 Gemini `HTTP 429`** (2026-09-29 확정). **09-30 확정: Mac 에서 같은 키로 429 본문을 받았다 — `Quota exceeded for metric: generativelanguage.googleapis.com/generate_content_free_tier_requests, limit: 20, model: gemini-2.5-flash`. 즉 이 API 키의 Google 프로젝트는 무료 티어**(사용자는 종량제라고 알고 있었다 → 결제가 붙은 프로젝트와 키의 프로젝트가 다를 가능성). 하루 20건이라 GENERATE 몇 번이면 바닥난다. 수습: AI Studio 에서 키의 프로젝트에 결제 연결(또는 결제 프로젝트에서 새 키 발급) → `DBMS_CLOUD.UPDATE_CREDENTIAL(GEMINI_CRED, 'password', 새키)`. 사용자 영역. `AI_QUERY_LOG` 에 `ORA-20429: Request failed with status HTTP 429 - bearer://generativelanguage.googleapis.com/…` 이 elapsed 503,815 ms · 509,314 ms 로 남았다 — DBMS_CLOUD_AI 가 `PL/SQL lock timer` 로 재시도하며 버틴 시간. ACL·크리덴셜은 정상. 오전 무응답도 같은 원인으로 본다. **수습은 GEMINI_CRED 의 Google AI Studio 키 할당량(무료 티어 RPM/RPD) — 결제 활성화 또는 다른 키, 또는 GROQ 키 복구(과제 7). 시크릿 영역이라 사용자 판단.** 그동안 LLM 을 부르는 통합 테스트(`TestSelectAiShorthand` · `TestNL2SQL::test_showsql` · `TestConversationAndLog` 2건)는 429 가 걸리면 ReadTimeout 으로 실패한다 | 4-23 · 4-24 |

| ~~10~~ | ~~Groq 프로바이더 제거~~ **해소** — 2026-10-11 승인 후 실행(4-36). 원문: 소스: `app/llm_client.py` groq 항목 · `app/config.py` GROQ_* · `app/profiles.py` 프로바이더 힌트/엔드포인트 표 · `app/feature_registry.py` 문구 · `stores/nl2sql.ts` PREFER · `.env.example` · `sql/setup/51·53` · `tests` TestCompareProfiles · 가이드 01·04. DB: `DROP_PROFILE GROQ_SH_PROFILE` · `DROP_CREDENTIAL GROQ_CRED` · `api.groq.com` ACL | 4-35 |
| ~~12~~ | **해소(4-39, 2026-11-28)** — 직렬 콘솔로 새 키 등록, 배포 재개. 원문: **VM SSH 키 분실 → 운영 배포·재기동·로그 불가** — 옛 Mac 포맷(10/27)과 함께 `ksh_oci_rsa` 개인키가 사라졌고 Cloud Shell 에도 사본이 없다. 11/2 새 키 `~/.ssh/ksh_oci_rsa` 를 만들었으나 Bastion 은 테넌시 한도 초과로 못 만들어 미등록(11/28 에도 `Permission denied`). 복구 길: 직렬 콘솔(Console connection → Launch Cloud Shell connection → 재부팅해 GRUB 에서 `init=/bin/bash` → `load_policy -i` · `mount -o remount,rw /` · `~opc/.ssh/authorized_keys` 에 공개키 추가 → `reboot -f`). 뒤이어 infra `terraform.tfvars` 의 `ssh_public_key` 도 새 키로(먼저 `ignore_changes` 에 `metadata["ssh_authorized_keys"]`) | 4-37 |
| ~~13~~ | ~~Gemini 선불 크레딧 소진(HTTP 402) → LLM 기능 전부 정지~~ **해소** — OCI Generative AI 로 대체(4-38). 누출된 Google 키는 **사용자가 AI Studio 에서 폐기했다(2026-12-26 확인)**. 앱·DB·`.env` 에서는 4-40 에서 전부 지웠다 | 4-38 |
| 14 | **부분 해소(4-50, 2026-12-04)** — health · providers 는 연결 확인 하나(단일 비행)를 같이 기다리고 8초면 "연결 안 됨" 으로 답한다, 프론트 상태 갱신도 단일 비행 → 더는 풀 대기열에 쌓이지 않는다. **남은 것: 풀 TIMEDWAIT + wait_timeout**(다른 API 가 DB 가 꺼진 동안 매달리는 것). 원문: **아침 헬스 적체** — DB 자동 정지(평일 19~09시·주말) 동안 열린 탭의 `/api/health` 가 풀 대기열에 무한정 쌓였다가 09시에 FIFO 로 풀리며 몇 시간 막힌다(11/2 주말치 약 1.7만 건, 평일 밤치 약 3천 건은 1시간 안팎에 풀림 — 10/13·10/20·10/21·10/30·11/2·11/4·11/24). 원인: `app/database.py` 풀이 getmode 기본 WAIT(대기 상한 없음)이고 `pool.call_timeout` 은 AsyncConnectionPool 에 없는 속성이라 효과가 없다. 재발 방지 = 풀 TIMEDWAIT + wait_timeout · health 를 커넥션 하나에 단일 비행 · 프론트는 응답 대기 중이면 폴링 건너뛰고 health 재시도 안 함. 배포는 과제 12 뒤. 그동안은 콘솔 Reboot | 4-37 |
| ~~15~~ | ~~이관 잔재 빈 표 `ORPHAN_20261011_GEMINI_SH_FB_VECTAB`(0행) 삭제~~ **해소(4-40)** — PURGE 없이 DROP(휴지통) | 4-37 |
| ~~16~~ | **해소(4-40, 2026-11-28)** — 프로필 2·크리덴셜·ACE·`.env` 의 Google 키(Mac·VM, VM 은 `EMBEDDING_API_*` 도) 삭제, 운영 기본은 OCI_SH_PROFILE. 원문: **Gemini 잔재 삭제** — 프로필 `GEMINI_SH_PROFILE`·`GEMINI_SH_NATIVE`, 크리덴셜 `GEMINI_CRED`(누출된 키가 들어 있다), ACE `generativelanguage.googleapis.com`(ADMIN), `.env` 의 `GOOGLE_*`(Mac·VM). 운영 VM 이 옛 코드인 동안은 운영의 기본 프로필이 GEMINI_SH 라, 지우면 운영 NL2SQL 기본이 다른 프로필로 바뀐다 — 사용자 확인 대기 | 4-38 |
| ~~17~~ | **해소(4-41, 2026-11-28)** — 스키마 생성 → 실제 데이터 86행 → `.env`(VM `ENV_MASK=lock`, Mac `on`) → 운영 재기동. 원문: **④ 실제 환경(`OCIENV`) 전환**. 그때 확인할 것: 15행 조회 · 그래프 질의 · `tags` JSON 모양 · 컴파트먼트 노드/`IN_COMPARTMENT` 숨김 · 시연 모드 기본값(운영은 `ENV_MASK=lock` 권장) | 4-41 |
| ~~18~~ | **해소(4-43, 2026-11-30)** — 변경 이력·질문 서브탭. 원문: ~~④ 변경 이력 서브탭(`ENV_CHANGE`) · 자연어 질문(ENV 표 전용 Select AI 프로필) — 요청서 5단계. 수집 자동화(데이터 쪽 4단계)로 이력이 쌓인 뒤가 자연스럽다~~ | 4-41 |
| 20 | **⑥ DB성능관리 1~6단계** — 설계 `docs/design/07` §5. **1단계 완료(4-46 · 4-47 · 4-48), 2단계 완료 — sar.sh · EXAchk(4-52) · Exadata(4-53) · 두 구간 비교(4-54), 3단계 완료 — 「2.진단결과」(4-56), 4단계 완료 — 「3.보고서」(4-57), 5단계 완료 — 판정 기준(4-58)** — **남은 것(2026-12-08 정리 — 사용자 확인: 주요 기능으로 남은 것은 SQL튜닝 하나)**: ① **주요 기능 = 6단계 SQL튜닝**(실행계획 분석 · 전후 비교 · 패턴 사전 — 지금은 뼈대, 사용자 결정: 뒤로). ② **자료가 와야 만드는 것** — 외부 프로그램 결과 가져오기(그 프로그램의 CSV 한 벌 — ExaWatcher · OSWatcher 도 이 길, 설계 07 §9) · 다른 사이트 자료로 판정 기준 맞추기(다른 사이트의 정기 점검 한 벌 · 사내 점검 기준표) · 고객사 보고서 양식(양식 파일). 구할 자료 목록은 과제 25. ③ **선택(있으면 좋은 것)** — 받은 것 점검표(0.수집-가이드) · Word · PowerPoint 로 내기 · 보고서 문장 다듬기(LLM) · 11g 리포트의 Top 이벤트 · 파라미터 표(설계 07 §8 — wait class 는 4-55 에서 읽게 됐다) · 참고-KMS 의 지난판 되돌리기 · 용어 눌러 뜻 보기(과제 22). ⑥ 밖의 열린 과제(보안 · 운영 · 다른 탭)는 이 줄에 섞지 않는다 | 4-45 · 4-46 |
| ~~21~~ | **해소(2026-12-03 같은 날)** — AWR 업로드 → 분석 한 바퀴 · `/api/guide/features` · 운영 VM 배포 확인. 원문: 0단계 뒤 미확인분 | 4-45 |
| 22 | **⑥ 참고-KMS 남은 것** — ~~앱에서 항목 쓰고 고치기~~(4-51 완료) · 지난판을 화면에서 보고 되돌리기 · 본문 안의 용어를 눌러 뜻 보기 · ~~판정 기준~~(4-58 완료 — 파일 `판정기준.json`, 형식 `_형식.md` 7절, 검사 `python -m app.perf_criteria`). 파일을 손으로 고쳐도 된다(규칙 `_형식.md`, 고친 뒤 `python -m app.perf_kms` · `_sql검사.py`). 콘텐츠를 늘릴 때 받은 자료는 쓸지 말지를 먼저 판단하고 그 판단은 대화에서 말한다(화면에 출처 · 쓰임을 만들지 않는다) | 4-50 · 4-51 |
| ~~23~~ | **해소(4-84, 2026-12-25)** — 남은 오류를 고치고 빌드 명령을 `vue-tsc --noEmit -p tsconfig.app.json` 으로 바꿨다. 원문: ~~**빌드의 타입 검사가 비어 있다** — `npm run build` 의 `vue-tsc --noEmit` 은 검사 대상 0개(tsconfig references). `vue-tsc --noEmit -p tsconfig.app.json` 의 기존 오류 6건(Nl2sqlAnswer.vue TS2367 · AwrUpload.vue TS2322 · stores/fewshot.ts TS2339×3 · stores/vector.ts TS2783)을 고친 뒤 빌드 스크립트를 `vue-tsc -b` 나 `-p tsconfig.app.json` 으로 바꾼다 | 4-51~~ |
| ~~24~~ | ~~**메인 메뉴 「매뉴얼」 현실화 — ⑥ DB성능관리가 마무리되면**~~ **해소(2026-12-07)** — ⑥ 몫은 4-59, 나머지 탭 절(①~⑤ · ⑦)의 대조는 4-60(남은 작은 것들은 4-60 의 「고치지 않고 적어 둔 것」). (사용자 지시 2026-12-04: 잊을 수 있어 미리 말해 둔다고 했다 — 마무리 때 **먼저 꺼낸다**). **2026-12-06 ⑥ 몫 끝(4-59)** — 설명서 다섯 편 · 그림 31장 · 매뉴얼 뷰어(그림 · 문서 링크 · 앵커) · ⑥ 의 「사용 설명서」 단추. ~~남은 것: 다른 탭 절을 지금 화면과 대조~~(4-60). 화면(`web/src/pages/Manual.vue` · `pages/manual/`)은 2026-09-29 이후 그대로이고, 그 안에 보이는 가이드 문서(`docs/guides/*.md`) · 기능 지도(`app/feature_registry.py`)는 기능을 바꿀 때마다 고쳐 왔다(마지막 2026-12-04). 메뉴 7개의 지금 모습에 맞춰 화면과 문서를 함께 다시 맞춘다 | 사용자 2026-12-04 |
| 25 | **⑥ 자료가 없거나 모자란 것은 사용자에게 알린다** (사용자 지시 2026-12-05 — "없는 자료와 부족한 자료는 나중에 나한테 알려줘야 해"). 목록 정본은 저장소 밖 `~/Dev/db_tuning/10_참고자료/T7/00_자료상태.md` 2-1 장 「아직 없는 것」 표 하나다(줄마다 급한 정도 · 없음/부족 · 없는 동안 앱이 어떻게 하나 — 받는 곳은 같은 폴더의 `최신자료_넣는곳/`). ① 만들다 드러나면 **바로** 그 표에 적는다 — 대화가 끊겨도 남게 ② 단계를 끝낼 때마다 새로 생기거나 바뀐 줄을 대화에서 알린다 ③ ⑥ 이 마무리될 때 표 전체를 다시 알린다(과제 24 와 같이). 화면이 아니라 대화로 — 참고-KMS 에 자료의 쓰임을 만들지 않는 것과 같은 까닭 | 사용자 2026-12-05 |
| 26 | **② Vector 검색 품질**(2026-12-09 시험 → 제안서 `docs/design/08` → **1~3단계 넣음, 4-64**): 끝 중복 · 죽은 DB 청킹 · RSF → RRF · 답변 출처 · 진행률을 고쳤고 「질문 다듬기」 · 「재정렬」 · 문서 고르기를 넣었다(19문항 3위 안 12 → 16). **남은 것 — 사용자가 정하면 한다**: 이미 든 중복 조각 23개 지우기(되돌릴 수 없다) · (선택) 수동 하이브리드를 순위 융합으로 · (선택) 하이브리드 인덱스를 벡터라이저 지정으로 다시 만들기(1,623조각 → 조각 그대로) · 운영 VM 배포 · 시험 문서 2건을 둘지 · 모델 교체와 답변의 질을 재는 문항 · 스위치를 기본으로 켤지. 아직 안 고친 것: 못 찾는 2문항(「벌금」 · 「운용사가 망하면」) · 용어풀이 쪽 · 임베딩 청크당 0.7초. **12-10 시연 카드 · 근거 따라가기를 넣었다(4-65)** — 옛 예시 질문은 지웠다. 낸 의견 중 안 만든 것: 한 질문 · 여러 방식 순위표, 평가 세트 실행 화면(PoC 가 잡히면) | 4-62 · 4-63 · 4-64 · 4-65 |
| 27 | **⑦ 문서 변경 영향도 분석 구현** — **남은 것은 실무자의 확인 하나**(검토표 `실무자_검토표.xlsx` 를 사용자가 전하고, 돌아오면 정답표에 반영해 다시 센다 — 4-99). **1~11(4-96)과 13(4-98) 완료. 12(받은 문서용 메뉴, PDF 를 올리는 화면)는 보류 — 문서가 와야 할 수 있고 취소될 수도 있다. 사용자가 말할 때까지 먼저 꺼내지 않는다(2026-12-26).** 앞의 기록: **1 · 2 · 3 완료(4-70 · 4-71, 2026-12-23 — 그래프 층의 코드와 테스트, 원고 도구, 시나리오 B 의 정답 그래프와 원고), 4 완료(4-72 · 4-73 — 규칙으로 추출하기, 테이블 `DI_*` 와 가상 회사 문서 세트 `own`), 7 완료(4-74 — 개정판 비교), 5 완료(4-75 — 테이블 → 그래프 반영, 그래프 `DI_OWN`), 6 완료(4-76 — LLM 으로 추출하기), 8 완료(4-77 — 영향 분석 엔진과 개정 검토 의견), 9 완료(4-78 — 세 방식 비교와 측정), 10 완료(4-80 · 4-81 — 화면과 API, 실행 결과 저장, 화면의 용어, 자유 질문의 질의 분석). 그다음이 11 이었다.** 설계 `docs/design/10` 12절의 1~13(어휘 코드화와 테스트 → 원고 도구 → 시나리오의 정답과 원고 → 규칙 쪽 뽑기 → 그래프 반영 → LLM 쪽 뽑기 → 판 견주기 → 영향 분석 엔진 → 세 방식 측정 → 화면 → 나머지 원고 → 받은 문서 묶음 → 설명서 · 배포). **끝까지의 기준: 온톨로지가 있어야만 나오는 답이 결과에 있어야 한다.** 정할 것 셋은 같은 설계서 13절. 주변 작업으로 남은 것: ① NL2SQL 예시 질문을 프로필별 묶음으로 · Graph › RDF 의 2D 그래프(설계 09) | 4-69 · 4-70 |
| ~~28~~ | **해소(4-85, 2026-12-25)** — `session_callback` 으로 접속마다 120초, 긴 일은 `database.longer`. 원문: ~~**앱 전체의 DB 호출에 제한 시간이 없다** — `app/database.py` 의 `pool.call_timeout = 120000` 은 효과가 없다(python-oracledb 의 풀에는 그 속성이 없고, 꺼낸 접속의 값은 0 — 2026-12-24 실측). 접속마다 주도록 고치면 지금까지 끝까지 돌던 긴 호출(업로드 · 인덱스 만들기 · LLM 경유)이 120초에 끊길 수 있으니, 탭마다 가장 오래 걸리는 호출을 먼저 재 보고 고친다 | 4-80~~ |
| ~~29~~ | **해소(4-87, 2026-12-25)** — RDF 기본 예제를 가족 관계로 교체. 원문: ~~**④ Graph › RDF 의 「기본 예제」 를 규정 문서가 아닌 것으로 바꾸기 — 사용자가 나중에 하기로 하고 남겨 두었다(2026-12-24)**. 지금 예제(지어낸 규범 문서 다섯 건)가 「문서 온톨로지」 와 너무 비슷하다. 권한 후보는 **전자제품의 분류**: 제품 → 종류 → 상위 종류, 상위가 둘인 종류 하나, 그리고 제품 → 팀 → 본부(여러 단계 추론을 보일 관계). 제품 이름과 수치는 모두 지어낸다. 손댈 자리 — `app/rdf.py` 의 `SETS` · `SAMPLE_TRIPLES` · `INFER_QUERIES` · `SPARQL_EXAMPLES`, 화면 문구(`RdfDefine.vue` · `RdfInfer.vue`), `app/feature_registry.py`, 테스트(`TestRdf` · `TestRdfModule`), 가이드 01 · 04 와 설계 09 의 6절. **`RDF_SAMPLE` 을 덮어쓰지 않는다** — 운영 서버의 옛 코드가 같은 DB 의 그 그래프를 옛 질의로 읽는다. 새 이름으로 따로 만들고(DB 오브젝트라 먼저 알린다) 옛 그래프는 운영에 배포할 때 지운다 | 4-82~~ |

> **보안 항목은 하지 않는다(사용자 결정 2026-12-26)** — 옛 6(OCI API 키 로테이션) · 11(VM 시크릿 위치) · 19(앱 계정의 권한)를 목록에서 뺐다. 다시 꺼내지 않는다. ⑥ 의 남은 것(20 · 22 · 25)은 그대로 둔다.

## 7. 새 세션 첫 단계 권장

1. `CLAUDE.md` + `docs/개발노하우.md`(둘 다 자동 로드) + **이 파일** 훑기
2. `curl -s localhost:8247/api/health` 로 3절 스냅샷과 대조 — `schema` 가 **DEMO26AI** 여야 한다(ADMIN 이면 옛 `.env`). 운영은 https://193-122-126-219.sslip.io/api/health
3. `docs/ROADMAP.md` 의 Phase 진행 상황 확인 후 다음 작업 착수
4. `git log --oneline -10` 으로 직전 아크 확인
