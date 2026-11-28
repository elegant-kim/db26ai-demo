# OCI 환경 화면의 「샘플 환경」

④ Property Graph 탭이 보는 표 6개(`ENV_RUN` · `ENV_PROJECT` · `ENV_RESOURCE` · `ENV_RELATION` · `ENV_CHANGE` · `ENV_FINDING`)와
그래프 `ENV_GRAPH` 를 **앱 스키마**에 만든다. 가상의 회사 환경이다 — OCID 는 `ex.` 으로 시작하는 가짜, IP 는 문서 예시용 대역.

```bash
./venv/bin/python scripts/seed_env_sample.py            # 표 → 데이터 → 그래프 (다시 돌려도 된다)
./venv/bin/python scripts/seed_env_sample.py teardown   # 그래프와 표 삭제
```

| 파일 | 내용 |
|---|---|
| `01_tables.sql` | 표 6개 + 한국어 COMMENT. **정본은 oci-ksh-infra 의 `sql/07a_ocienv_schema.sql`(스키마 OCIENV)** — 거기서 접두어만 뗀 것 |
| `scripts/seed_env_sample.py` | 데이터의 정본(리소스 51 · 관계 110 · 점검 16 · 변경 6) |
| `03_graph.sql` | `CREATE PROPERTY GRAPH env_graph` — 화면 「SQL/PGQ」 의 [그래프 생성] 이 이 파일을 읽어 실행한다 |
| `09_teardown.sql` | 원복 |

**심어 둔 이야기** — `shop-vm-web-01` 은 `corp-adb-main` 을 쓰는데(USES) ADB 의 접속 허용 목록(ACL_ALLOWS)에는 그 VM 도, 서브넷도, VCN 도 없다.
비교 질문 3번 「쓰는데 접속 허용이 없는 연결」 이 정확히 이 한 건을 찾는다(서브넷 단위로 허용된 배치 VM 은 안 나온다).

**실제 환경으로 전환** — 표·그래프 이름이 같으므로 `.env` 에 `ENV_SCHEMA=OCIENV` 한 줄이면 화면에 「실제 환경」 이 생긴다(읽기 권한 필요).
계약(컬럼·관계 종류)이 바뀌면 07a 를 다시 읽어 `01_tables.sql`·`03_graph.sql` 을 맞춘다. 실제 스키마에는 쓰지 않는다.
