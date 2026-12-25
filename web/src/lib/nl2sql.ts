import { api } from './api'
import { fromColumnsData, type Rows } from './normalize'

export type Action = 'runsql' | 'showsql' | 'narrate' | 'explainsql' | 'showprompt' | 'summarize' | 'chat'
export type FollowAction = Action | 'chart' | 'explainplan'

/**
 * 실행 모드 7종 — 순서는 데모 동선(먼저 SQL 을 보고 → 실행 → 설명…).
 * 정본은 app/routers/nl2sql.py 의 VALID_ACTIONS.
 *
 * 라벨은 `영문(한글)` 형태다. 영문이 곧 DBMS_CLOUD_AI.GENERATE 의 action 값이고
 * SQL 에서 `SELECT AI <영문> <질문>` 으로 그대로 쓰는 이름이라, 화면이 그 이름을 가르쳐야 한다.
 */
export const ACTIONS: { value: Action; label: string; hint: string }[] = [
  { value: 'showsql', label: 'showsql(SQL 보기)', hint: '자연어 → SQL 만 생성' },
  { value: 'runsql', label: 'runsql(실행)', hint: 'SQL 을 만들어 실행하고 표로' },
  { value: 'narrate', label: 'narrate(설명)', hint: '결과를 자연어로 서술' },
  { value: 'explainsql', label: 'explainsql(SQL 해설)', hint: '생성된 SQL 을 한국어로 해설' },
  { value: 'showprompt', label: 'showprompt(프롬프트)', hint: 'LLM 에 보낸 프롬프트 원문' },
  { value: 'summarize', label: 'summarize(요약)', hint: '주어진 텍스트를 요약' },
  { value: 'chat', label: 'chat(대화)', hint: 'DB 없이 LLM 과 대화' },
]

/**
 * 「환경」 서브탭 — Select AI 가 돌려면 세 가지가 맞아야 한다(2026-09-07 재설계, 사용자 지시).
 * 프로필 → (credential_name) → 크리덴셜, 프로필 → (provider_endpoint 의 호스트) → ACL 로 이어지는
 * 사슬을 한 화면에 놓는다. 조회 SQL 의 정본은 app/select_ai.py 의 ENV_QUERIES.
 */
export type EnvKind = 'profile' | 'acl' | 'credential'

/** provider_endpoint URL 에서 ACL 이 보는 호스트명만 뽑는다. 못 뽑으면 null. */
export function hostFromEndpoint(url: string | null | undefined): string | null {
  if (!url) return null
  try { return new URL(url).hostname || null } catch { return null }
}

/** 프로바이더별 해석 (PoC 3-A) — OCI 는 provider_endpoint 대신 region 으로 호스트가 정해진다. 환경 탭 ①③ 카드가 쓴다 */
export interface ProviderInfo { provider: string; label: string; endpointHost: string | null; endpointNote: string; extra: Record<string, string> }
export const PROVIDER_LABELS: Record<string, string> = { openai: 'OpenAI 호환', oci: 'OCI Generative AI', google: 'Google', anthropic: 'Anthropic', cohere: 'Cohere', azure: 'Azure OpenAI', aws: 'AWS Bedrock', huggingface: 'Hugging Face', vertexai: 'Vertex AI' }
export function providerInfo(a: Record<string, string>): ProviderInfo {
  const provider = (a.provider || '').toLowerCase()
  const extra: Record<string, string> = {}
  if (provider === 'oci') {
    for (const k of ['region', 'oci_compartment_id', 'oci_apiformat', 'oci_endpoint_id', 'oci_runtimetype']) if (a[k]) extra[k] = a[k]
    const host = a.provider_endpoint ? hostFromEndpoint(a.provider_endpoint) : a.region ? `inference.generativeai.${a.region}.oci.oraclecloud.com` : null
    return { provider, label: PROVIDER_LABELS.oci, endpointHost: host, endpointNote: a.provider_endpoint ? 'provider_endpoint' : a.region ? `region ${a.region} 에서 유도` : 'region 없음', extra }
  }
  if (provider === 'azure') { for (const k of ['azure_resource_name', 'azure_deployment_name']) if (a[k]) extra[k] = a[k] }
  if (provider === 'aws') { for (const k of ['region', 'aws_apiformat']) if (a[k]) extra[k] = a[k] }
  const host = hostFromEndpoint(a.provider_endpoint)
  const defaults: Record<string, string> = { openai: 'api.openai.com', google: 'generativelanguage.googleapis.com', anthropic: 'api.anthropic.com', cohere: 'api.cohere.ai', huggingface: 'api-inference.huggingface.co' }
  return { provider, label: PROVIDER_LABELS[provider] ?? provider, endpointHost: host ?? defaults[provider] ?? null, endpointNote: host ? 'provider_endpoint' : defaults[provider] ? '기본 엔드포인트(추정)' : '', extra }
}
/** 크리덴셜 유형 — 값(키)은 어떤 뷰에도 안 나오므로 이름·username 으로만 추정 (app/profiles.py credential_kind 와 같은 규칙) */
export function credentialKind(name: string, username: string | null | undefined): { kind: 'resource_principal' | 'oci_api_key' | 'api_key'; label: string } {
  const n = (name || '').toUpperCase(), u = username || ''
  if (n === 'OCI$RESOURCE_PRINCIPAL' || n.includes('RESOURCE_PRINCIPAL')) return { kind: 'resource_principal', label: 'OCI Resource Principal (키 없음, ADB 자체 신원)' }
  if (u.startsWith('ocid1.user.')) return { kind: 'oci_api_key', label: 'OCI API Key (user_ocid · tenancy_ocid · fingerprint · private_key)' }
  return { kind: 'api_key', label: 'API 키 (bearer — password 자리에 키)' }
}

/** ACE 의 host 가 이 호스트를 덮는가 — 정확히 같거나, '*' 이거나, '*.example.com' 꼴의 접미 일치 */
export function aclHostMatches(aceHost: string, target: string): boolean {
  const a = aceHost.toLowerCase(), t = target.toLowerCase()
  if (a === '*' || a === t) return true
  return a.startsWith('*.') && t.endsWith(a.slice(1))
}

/** 환경 탭 「실제 호출 테스트」가 보내는 프롬프트 — 테이블을 읽지 않는 chat 이라 크리덴셜·ACL·LLM 경로만 탄다 */
export const ENV_TEST_PROMPT = '안녕하세요. 준비됐으면 한 문장으로 답해 주세요.'

export const LOADING_TEXT: Record<Action, string> = {
  showsql: 'AI 가 SQL 을 생성하고 있습니다',
  runsql: 'AI 가 SQL 을 생성하고 실행하고 있습니다',
  narrate: 'AI 가 자연어 설명을 생성하고 있습니다',
  explainsql: 'AI 가 SQL 해설을 작성하고 있습니다',
  showprompt: 'AI 프롬프트를 조회하고 있습니다',
  summarize: 'AI 가 요약을 생성하고 있습니다',
  chat: 'AI 가 응답을 생성하고 있습니다',
}

/**
 * 답변 아래 후속 버튼 — 레거시 actionButtonRules 그대로.
 * 영문 라벨 = DBMS_CLOUD_AI 의 action 값. `차트`·`실행계획` 만 한글인데, 그 둘은
 * Select AI 액션이 아니라 앱이 붙인 기능이라서다(구분이 그대로 힌트가 된다).
 */
export const ACTION_BUTTONS: Record<string, { action: FollowAction; label: string }[]> = {
  runsql: [
    { action: 'showsql', label: 'showsql' }, { action: 'chart', label: '차트' }, { action: 'narrate', label: 'narrate' },
    { action: 'explainsql', label: 'explainsql' }, { action: 'explainplan', label: '실행계획' }, { action: 'showprompt', label: 'showprompt' }, { action: 'summarize', label: 'summarize' },
  ],
  showsql: [
    { action: 'runsql', label: 'runsql' }, { action: 'narrate', label: 'narrate' }, { action: 'explainsql', label: 'explainsql' },
    { action: 'explainplan', label: '실행계획' }, { action: 'showprompt', label: 'showprompt' },
  ],
  narrate: [{ action: 'showsql', label: 'showsql' }, { action: 'runsql', label: 'runsql' }, { action: 'showprompt', label: 'showprompt' }],
  explainsql: [{ action: 'showsql', label: 'showsql' }, { action: 'runsql', label: 'runsql' }, { action: 'showprompt', label: 'showprompt' }],
  showprompt: [{ action: 'showsql', label: 'showsql' }, { action: 'runsql', label: 'runsql' }],
  summarize: [{ action: 'showsql', label: 'showsql' }, { action: 'runsql', label: 'runsql' }, { action: 'chart', label: '차트' }, { action: 'showprompt', label: 'showprompt' }],
  explainplan: [{ action: 'showsql', label: 'showsql' }, { action: 'runsql', label: 'runsql' }, { action: 'narrate', label: 'narrate' }],
  chat: [],
}

/** 2026-09-29 부터 정본은 DB 의 AI_PROMPT_PRESET(sql/setup/72 시드) — 이 상수는 API 가 실패했을 때의 폴백이다 */
export const EXAMPLE_QUESTIONS: Record<'SH' | 'SSB' | 'DEFAULT', string[]> = {
  SH: [
    '매출 상위 5개 제품을 알려주세요', '월별 매출 추이를 알려주세요', '국가별 고객 수를 알려주세요', '연도별 총 매출액을 알려주세요', '채널별 주문 건수를 알려주세요',
    '2000년 인터넷 채널에서 가장 많이 판매된 제품 카테고리 상위 3개와 매출액을 알려줘',
    '미국 고객 중 연간 구매금액이 가장 높은 상위 10명의 이름과 총 구매금액은?',
    '프로모션 유형별 평균 할인율과 그에 따른 매출 변화를 분석해줘',
    '분기별 매출 성장률을 전년 동기 대비로 보여줘',
    '고객 연령대별 선호 제품 카테고리와 평균 구매단가를 알려줘',
    '유효한 고객 수를 알려줘', '유효하지 않은 고객 중 신용한도가 가장 높은 5명은?', '소득구간별 고객 수와 평균 신용한도를 보여줘', '인터넷 채널과 직접판매 채널의 매출 비교',
  ],
  SSB: [
    '총 매출액이 가장 높은 공급업체 5곳을 알려줘', '연도별 총 주문금액 추이를 보여줘', '지역별 고객 수와 평균 주문금액을 알려줘', '제품 브랜드별 판매수량 순위를 알려줘',
    '월별 주문건수와 평균 할인율을 보여줘', '1997년에 아시아 지역 고객이 주문한 제품 중 매출 상위 5개 브랜드는?', '공급업체 국가별 평균 공급비용과 총 매출을 비교해줘',
    '할인율 20% 이상 적용된 주문의 연도별 매출 비중을 분석해줘', '제품 카테고리별 수익성(매출-공급비용)이 가장 높은 상위 5개 제품은?', '분기별 주문량 추이와 전분기 대비 증감률을 보여줘',
  ],
  DEFAULT: ['테이블 목록을 보여줘', '전체 레코드 수를 알려줘', '최근 데이터 10건을 보여줘'],
}
export function exampleQuestionsFor(profile: string): string[] {
  const p = (profile || '').toUpperCase()
  return p.includes('SSB') ? EXAMPLE_QUESTIONS.SSB : p.includes('SH') ? EXAMPLE_QUESTIONS.SH : EXAMPLE_QUESTIONS.DEFAULT
}

export interface Profile { profile_name: string }
export interface SchemaInfo { success: boolean; tables: SchemaTable[]; queries?: string[]; notice?: string; error?: string }
export interface AnnotationResult { success: boolean; applied_count?: number; removed_count?: number; error_count?: number; errors?: string[]; statements?: string[]; error?: string }
export interface ConversationPrompt { PROMPT_ACTION: string | null; PROFILE_NAME: string | null; PROMPT: string | null; RESPONSE: string | null; CREATED: string | null }
export const getConversationPrompts = (id: string) =>
  api.get<{ success: boolean; count: number; prompts: ConversationPrompt[]; sql_executed: string; error?: string }>(`/api/conversations/${encodeURIComponent(id)}/prompts`).then((r) => r.data)
export interface SchemaColumn { column_name: string; data_type: string; nullable?: string; annotation?: string | null }
export interface SchemaTable { owner: string; table_name: string; columns: SchemaColumn[]; column_count: number; num_rows: number | null; annotation?: string | null; error?: string }

export const getProfiles = () => api.get<{ success: boolean; profiles: Profile[] }>('/api/profiles').then((r) => r.data.profiles ?? [])
export const setProfile = (profile_name: string) =>
  api.post<{ success: boolean; profile_name?: string; error?: string; attributes?: any }>('/api/set-profile', { profile_name }).then((r) => r.data)
export interface AskResponse {
  success: boolean; result?: unknown; error?: string; action?: string
  elapsed_ms?: number; log_id?: number | null; conversation_id?: string; model?: string; profile_name?: string
}
/** conversation_id 를 주면 서버가 GENERATE(params => conversation_id) 로 앞 질문을 이어받는다 (2026-09-29 실측, 풀 커넥션 무관) */
export const ask = (prompt: string, action: Action, profile_name: string, conversation_id = '') =>
  api.post<AskResponse>('/api/ask', { prompt, action, profile_name, conversation_id }).then((r) => r.data)
export const createConversation = (title = '') =>
  api.post<{ success: boolean; conversation_id?: string; error?: string }>('/api/conversations', { title }).then((r) => r.data)
export const dropConversation = (id: string) => api.delete<{ success: boolean; error?: string }>(`/api/conversations/${encodeURIComponent(id)}`).then((r) => r.data)

export const GREETING = 'Oracle Select AI — 프로필 · 실행 모드 선택 후 질문'
export const RESET_NOTE = '정상 답변으로 대화가 초기화되었습니다 — 다음 질문은 새 conversation 으로 시작합니다'
/** 36자 GUID 를 화면용으로 — 앞 8자 */
export const shortConv = (id: string | null | undefined) => (id ? `${id.slice(0, 8)}…` : '')
export const executeSql = (sql: string, profile_name: string) =>
  api.post('/api/execute-sql', { sql, profile_name }).then((r) => ({ ...r.data, rows: fromColumnsData(r.data) as Rows }))
export const explainPlan = (sql: string) => api.post<{ success: boolean; plan?: string; sql_used?: string; error?: string }>('/api/explain-plan', { sql }).then((r) => r.data)
export const getEnvInfo = (kind: EnvKind, profile_name: string) =>
  api.post<{ success: boolean; kind: EnvKind; result: any }>('/api/env-info', { kind, profile_name }).then((r) => r.data)
export const getSchemaInfo = (profile_name: string) => api.post<SchemaInfo>('/api/schema-info', { profile_name }).then((r) => r.data)
export const applyAnnotations = (annotation_set: Record<string, Record<string, string>>) =>
  api.post<AnnotationResult>('/api/apply-annotations', { annotation_set }).then((r) => r.data)
export const removeAnnotations = (table_names: string[], owner?: string) =>  // owner 생략 = 서버가 CURRENT_SCHEMA
  api.post<AnnotationResult>('/api/remove-annotations', { table_names, owner }).then((r) => r.data)

// ── 저장 질문 프리셋 (PoC 1-D) — 정본 app/presets.py ──
export interface Preset { ID: number; PROFILE_NAME: string | null; TITLE: string; QUESTION: string; ACTION: Action | null; SORT_ORDER: number; CREATED_AT: string }
export interface PresetInput { title: string; question: string; action: Action; profile_name: string | null }
export const getPresets = (profile: string) => api.get<{ success: boolean; presets: Preset[]; error?: string }>('/api/nl2sql/presets', { params: { profile } }).then((r) => r.data)
export const createPreset = (p: PresetInput) => api.post<{ success: boolean; id?: number; error?: string }>('/api/nl2sql/presets', p).then((r) => r.data)
export const updatePreset = (id: number, p: PresetInput) => api.put<{ success: boolean; error?: string }>(`/api/nl2sql/presets/${id}`, p).then((r) => r.data)
export const deletePreset = (id: number) => api.delete<{ success: boolean; error?: string }>(`/api/nl2sql/presets/${id}`).then((r) => r.data)
/** 프로필 이름 → 시드가 쓰는 LIKE 패턴 (SH → '%SH%'). 새 프리셋의 기본 범위 */
export const presetPatternFor = (profile: string): string | null => { const p = (profile || '').toUpperCase(); return p.includes('RETAIL') ? '%RETAIL%' : p.startsWith('RULE') ? 'RULE%' : p.includes('SSB') ? '%SSB%' : p.includes('SH') ? '%SH%' : null }

// ── 답변 피드백 (PoC 1-B) — 정본 app/feedback.py ──
export type FeedbackType = 'positive' | 'negative'
export interface FeedbackInfo { id: number; type: FeedbackType; content: string; correctedSql: string }
export interface FeedbackStatus { success: boolean; profile_name: string; embedding_model: string | null; index_name: string | null; index_status: string | null; index_rows: number | null; app_rows: number; ready: boolean; error?: string }
export const getFeedbackStatus = (profile: string) => api.get<FeedbackStatus>('/api/nl2sql/feedback/status', { params: { profile } }).then((r) => r.data)
export const submitFeedback = (b: { log_id: number; feedback_type: FeedbackType; feedback_content: string; corrected_sql: string; source: 'INLINE' | 'HISTORY' }) =>
  api.post<{ success: boolean; feedback_id?: number; replaced?: boolean; elapsed_ms?: number; statement?: string; error?: string; call?: string }>('/api/nl2sql/feedback', b).then((r) => r.data)
export const deleteFeedback = (id: number) => api.delete<{ success: boolean; error?: string }>(`/api/nl2sql/feedback/${id}`).then((r) => r.data)

// ── 프로필 생성 도우미 (PoC 3-A) — 정본 app/profiles.py ──
export interface WizardMeta {
  success: boolean; providers: { id: string; label: string; endpoint: boolean; hint: string }[]; oci_regions: { id: string; label: string }[]; oci_models: string[]
  endpoint_presets: { label: string; url: string }[]; credentials: { credential_name: string; username: string | null; enabled: string; kind: string }[]
  tables: { owner: string; name: string; num_rows: number | null; comment: string | null }[]
  /** 이미 되는 OCI 프로필의 region·oci_compartment_id·credential_name — 새 OCI 프로필의 기본값 */
  oci_defaults?: Partial<Record<'region' | 'oci_compartment_id' | 'credential_name', string>>
}
export interface ProfileForm { provider: string; credential_name: string; model: string; provider_endpoint: string; region: string; oci_compartment_id: string; oci_apiformat: string; oci_endpoint_id: string; azure_resource_name: string; azure_deployment_name: string; object_list: { owner: string; name: string }[]; annotations: boolean; comments: boolean; constraints: boolean; conversation: boolean; embedding_model: string }
export const getWizardMeta = () => api.get<WizardMeta>('/api/nl2sql/profile-wizard/meta').then((r) => r.data)
export const createProfile = (profile_name: string, form: ProfileForm, description: string, preview_only: boolean) =>
  api.post<{ success: boolean; preview?: boolean; plsql?: string; attributes?: Record<string, unknown>; error?: string; errors?: string[]; profile_name?: string }>('/api/profiles/create', { profile_name, form, description, preview_only }).then((r) => r.data)
export const dropProfile = (name: string) => api.delete<{ success: boolean; error?: string }>(`/api/profiles/${encodeURIComponent(name)}`).then((r) => r.data)

