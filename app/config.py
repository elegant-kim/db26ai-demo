import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    ORACLE_DSN: str = os.getenv("ORACLE_DSN", "")
    ORACLE_USER: str = os.getenv("ORACLE_USER", "")
    ORACLE_PASSWORD: str = os.getenv("ORACLE_PASSWORD", "")
    ORACLE_WALLET_DIR: str = os.getenv("ORACLE_WALLET_DIR", "")
    ORACLE_WALLET_PASSWORD: str = os.getenv("ORACLE_WALLET_PASSWORD", "")
    # 풀 접속의 호출(DB 왕복) 하나의 제한 시간, 밀리초. 0 = 제한 없음. 더 걸리는 일은 그 자리에서만 늘린다(database.longer)
    DB_CALL_TIMEOUT_MS: int = max(0, int(os.getenv("DB_CALL_TIMEOUT_MS") or 120_000))

    SELECT_AI_PROFILE: str = os.getenv("SELECT_AI_PROFILE", "")  # 빈 값이면 DB에서 동적 결정

    APP_HOST: str = os.getenv("APP_HOST", "0.0.0.0")
    APP_PORT: int = int(os.getenv("APP_PORT", "8247"))

    # Vector Embedding 설정
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "MULTI_MINILM_L12_V2")
    EMBEDDING_SOURCE: str = os.getenv("EMBEDDING_SOURCE", "database")  # "database" or "external"
    EMBEDDING_API_URL: str = os.getenv("EMBEDDING_API_URL", "")
    EMBEDDING_API_KEY: str = os.getenv("EMBEDDING_API_KEY", "")
    EMBEDDING_DIM: int = int(os.getenv("EMBEDDING_DIM", "768"))  # 벡터 차원 (외부 API: 768, ONNX 384 등)

    # LLM 채팅 설정 (AWR 분석, RAG 답변 생성용)
    # 기본 oci = DB 의 Select AI chat 프로필(provider=oci, 리소스 주체)을 거친다 — 앱에 LLM 키가 없다.
    # Gemini 는 2026-11-28 제거(선불 크레딧 소진 HTTP 402 + 오류문 키 누출). 옛 .env 의 LLM_PROVIDER=google 은 oci 로 읽힌다(llm_client.effective_provider)
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "oci")
    OCI_CHAT_PROFILE: str = os.getenv("OCI_CHAT_PROFILE", "OCI_CHAT_PROFILE")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o")
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    XAI_API_KEY: str = os.getenv("XAI_API_KEY", "")
    XAI_MODEL: str = os.getenv("XAI_MODEL", "grok-3")

    # ③ Property Graph — OCI 환경 화면 (2026-11-28). 샘플 환경(앱 스키마의 ENV_* 표)은 항상 있다.
    # ENV_SCHEMA: 실제 환경 표가 있는 스키마(예: OCIENV). 비우면 실제 환경이 꺼진다 — 고객 시연용 서버는 비워 둔다.
    # ENV_MASK:   실제 환경의 OCID·IP·이메일 가림 — on(기본 가림, 화면에서 풀 수 있다) · lock(항상 가림) · off
    ENV_SCHEMA: str = os.getenv("ENV_SCHEMA", "")
    ENV_MASK: str = os.getenv("ENV_MASK", "on")

    # ⑥ DB성능관리 — 받은 자료(AWR · sar.sh · EXAchk · csv.zip) 올리기 (2026-12-03). 설정이 없으면 꺼짐 — 꺼진 서버는 합성 표본만 보여 준다.
    # Mac 과 운영 VM 의 .env 에서 켠다(운영은 2026-12-26 부터 — 로그인 뒤에 있고, 서버는 올린 파일을 남기지 않는다. 설계서 07 §1).
    PERF_UPLOAD: str = os.getenv("PERF_UPLOAD", "off")
    # ⑥ 참고-KMS = 지식 라이브러리 폴더(저장소 밖 — 그 아래 library/). 비우면 "연결되지 않았다" 와 일반 지식 표본만 보인다(2026-12-04).
    # Mac 은 launchd 등록 파일이 넣고, 운영 VM 은 .env 에 넣는다(폴더는 scripts/kms_sync.sh 가 복사한다).
    KMS_DIR: str = os.getenv("KMS_DIR", "")
    # 지식 라이브러리를 다른 컴퓨터의 브라우저에도 보여 주나 (2026-12-26). 설정이 없으면 이 컴퓨터에서 연 화면에만.
    # on 은 로그인 뒤에 있는 운영 VM 에만 — 그 서버의 라이브러리는 복사본이라 읽기만 된다(고치는 곳은 Mac 하나).
    KMS_SHARE: str = os.getenv("KMS_SHARE", "off")


settings = Settings()
