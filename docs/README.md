# db26ai-demo 문서 인덱스

> 최종 갱신: 2026-09-04 · **`docs/`는 사람이 읽는 문서 전용.**
> 앱이 쓰는 SQL 스크립트는 `sql/setup/`, 자격증명이 든 원본은 `sql/setup/_private/`(gitignore).

---

## 어디부터 읽나

| 상황 | 읽을 것 |
|---|---|
| **오랜만에 열었다 / 새 대화창을 시작했다** | **[SESSION_HANDOFF.md](SESSION_HANDOFF.md)** ← 여기부터 |
| 이 앱이 무엇인지 알고 싶다 | [../CLAUDE.md](../CLAUDE.md) (구조·API·Oracle 사용법 정본) |
| 어떻게 작업하는지 알고 싶다 | [개발노하우.md](개발노하우.md) (작업 규율·검증·반복 함정) |
| 앞으로 무엇을 할지 알고 싶다 | [ROADMAP.md](ROADMAP.md) (업데이트/수정 계획서) |
| 구조·API·DB 를 자세히 알고 싶다 | [design/](design/) — 개요·아키텍처·API 명세·DB 설계 |
| 기능이 어디 있고 언제 쓰나 | **[guides/01_사용자_가이드.md](guides/01_사용자_가이드.md)** (앱 「매뉴얼」 탭에서도 열림) |
| DB성능관리를 처음 쓴다 | **[guides/05_DB성능관리_처음시작.md](guides/05_DB성능관리_처음시작.md)** — 표본으로 10분, 이어서 06~09 (그 화면의 「사용 설명서」 단추로도 열림) |

## 문서 체계 (4층)

| 층 | 파일 | 독자 | 로드 방식 |
|---|---|---|---|
| **L1** | `../CLAUDE.md` | Claude + 사람 | 매 세션 자동 |
| **L2** | `개발노하우.md` | Claude | `@import` 자동 |
| **L3** | `SESSION_HANDOFF.md` | Claude + 사람 | 세션 시작 시 수동 |
| **L4** | `guides/*.md` | **사람** | 앱 「매뉴얼」 탭 (`/manual?sub=guide&doc=<key>` — key 는 `app/routes.py` 의 화이트리스트) |

**원칙**: 정본은 한 곳에만 둔다. 순서·목록의 정본은 코드의 정의이고, 문서는 "정본 참조"라고만 쓴다.

## 폴더 구조

```
docs/
├── README.md              ← 이 파일
├── SESSION_HANDOFF.md     L3 — 현재 상태 스냅샷 · 직전 세션 · 열린 과제
├── 개발노하우.md            L2 — 작업 규율 · 검증 사이클 · 반복 함정 (@import)
├── ROADMAP.md             업데이트/수정 계획서 (Phase 0~6, 작업별 권고 모델·공수)
├── FEATURES.md            6탭 기능 설명서 (2026-04 작성 — guides/01 의 모태)
│
├── 📘 design/             설계 명세
│   ├── 01_프로젝트_개요.md      무엇을 왜 만드나 · 6탭 · 기술스택 · 규모
│   ├── 02_아키텍처_설계서.md    레이어 규칙 · 기동 시퀀스 · 데이터 흐름 · 성능 규칙
│   ├── 03_API_명세서.md         전체 엔드포인트 (scripts/gen_api_doc.py 가 라우터의 docstring 에서 만든다)
│   ├── 04_DB_설계서.md          테이블 · 인덱스 · Duality · Graph · Oracle 제약
│   ├── 05_SPA_이식_설계서.md    결정 10건 · IA 매핑 · 레이어 · 공존/롤백 · 탭별 분해 (Phase 4-1)
│   ├── 06_디자인_시스템.md      토큰·타이포·레이아웃·컴포넌트 스펙 · 편차 분류 (Phase 4-2)
│   ├── 07_DB성능관리_설계서.md  ⑥ 「DB성능관리」 — 서브탭 6개 · 원칙 · 저장소 밖 콘텐츠와의 경계 · 구축 순서 · 1.분석(AWR · sar.sh · EXAchk) · 참고-KMS (2026-12-03~05)
│   ├── 08_벡터검색_개선_제안.md  ② AI Vector Search — 지금 로직 · 실측 결함 · 청킹/임베딩 모델 대안 · 할 순서 · 넣은 결과(11절) (2026-12-09, 1~3단계 넣음)
│   ├── 09_라이브데모_Graph재편_설계서.md  「라이브 데모」(문서 영향분석 — 세 방식 비교) · 「Graph」 = Property Graph + RDF · Vector Search 연계 · RDF 기술 확인 결과(11절) (2026-12-17 — 메뉴와 Graph › RDF 는 구현, 문서 변경 영향도 분석의 상세는 10)
│   ├── 10_문서영향분석_온톨로지_설계서.md  「라이브 데모」 문서 변경 영향도 분석 — 온톨로지 명세 · 영향을 찾는 법 · 글에서 그래프 뽑기 · 가상 문서 묶음 · 개정 시나리오 · 세 방식의 측정(10.6) · 화면(11절) · DB 실측(3절) (2026-12-22 설계, 12-24 작업 계획 1~10 구현)
│   └── captures/               investhub 실제 화면 기준선 5장 + db26ai 현재 1장
│
├── 🎞 slides/             장표(PPT/PDF) — README(준비 규칙)·src/sample.pdf 만 추적, 나머지 gitignore (2026-09-29)
│   ├── src/<deck>.pdf         PPT/Keynote 에서 내보낸 원본 (파일명 = 덱 ID, 장표마다 꼬리표 VS-12)
│   └── out/<deck>/            scripts/slides_import.py 생성물 — 001.webp… · thumb.webp · manifest.json
│
├── 📗 guides/             인앱 매뉴얼 원본 — 앱 「매뉴얼」 탭에서 열린다
│   ├── 01_사용자_가이드.md      ✅ 7탭 사용법 · 성능 기준값 · 용어
│   ├── 02_운영_가이드.md        ✅ 구동 구조 · 배포 절차 · ADB keepalive · 백업 · 시크릿
│   ├── 03_트러블슈팅.md         ✅ 증상 → 원인 → 조치 (실제 겪은 것 위주)
│   ├── 04_데모_시연_가이드.md    ✅ 체크리스트 · 15분 시나리오 · 예상질문 · 함정
│   ├── 05_DB성능관리_처음시작.md    ✅ ⑥ 사용 설명서 ① — 표본으로 10분 따라 하기 (2026-12-06)
│   ├── 06_DB성능관리_정기점검.md    ✅ ② 자료 요청 → 넣기 → 진단결과 → 결과서
│   ├── 07_DB성능관리_급한AWR분석.md ✅ ③ 정상 구간과 문제 구간 견주기
│   ├── 08_DB성능관리_참고KMS.md     ✅ ④ 지식 라이브러리 · 판정 기준
│   ├── 09_DB성능관리_이럴땐.md      ✅ ⑤ 막혔을 때 · 말 풀이
│   ├── 10_워크숍_대본.md            ✅ 링크를 차례로 누르는 워크숍 진행 — 의사결정자 30분 · 개발자 · DBA 2~3시간 (2026-12-25)
│   ├── 11_테이블_설계서.md          ✅ 스키마의 테이블마다 메뉴와 용도, Select AI 에 등록된 것 (2026-12-26, 정본 app/table_catalog.py)
│   └── img/perf/                  설명서 그림(표본 화면 — 지어낸 자료) · 앱은 /guide-img 로 내보낸다
│
└── 📋 roadmap/
    └── changelog/         세션별 변경 기록
```

> `guides/` 문서는 화이트리스트 API(`/api/guide/docs`)를 통해 앱 「매뉴얼」 탭에서 열린다
> (Phase 3). 새 문서를 만들면 **화이트리스트에도 등록해야 화면에 뜬다.**

## 관련 위치

| 경로 | 내용 |
|---|---|
| `sql/setup/*.sql` | 일회성 셋업·마이그레이션 SQL (시크릿은 자리표시자) |
| `sql/setup/_private/` | 위의 원본(자격증명 포함) — **gitignore** |
| `scripts/check-secrets.sh` | 커밋 전 시크릿 게이트 |
| `scripts/deploy.sh` | 배포 한 방 (pytest → ruff → npm build → 재기동 → 스모크) |
| `web/` | 새 화면 SPA (Vue 3 + TS + Vite). 구조 `design/05`, 시각 `design/06` |
| `deploy/` | macOS launchd 상시 구동 정의 — **로컬 개발용**. 운영(OCI VM, systemd+Caddy)은 `~/Dev/oci-ksh-infra` 가 정본 (`guides/02` §1) |
