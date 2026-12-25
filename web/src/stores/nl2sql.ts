import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { errorMessage } from '@/lib/api'
import { annotationSetFor } from '@/lib/annotations'
import {
  ACTION_BUTTONS, LOADING_TEXT, ask, applyAnnotations, executeSql, exampleQuestionsFor, explainPlan, getProfiles, getSchemaInfo,
  removeAnnotations, type AnnotationResult, getEnvInfo, aclHostMatches, providerInfo, credentialKind, ENV_TEST_PROMPT, createConversation, GREETING,
  getPresets, createPreset, updatePreset, deletePreset, presetPatternFor, getFeedbackStatus, type FeedbackInfo, type FeedbackStatus, type Preset, type PresetInput, type Action, type FollowAction, type Profile, type SchemaTable,
} from '@/lib/nl2sql'
import { fromColumnsData, type Rows } from '@/lib/normalize'
import type { ChatMessage } from '@/lib/types/chat'
import { postSse } from '@/composables/useSse'
import { useSystemStore } from './system'

export type ChartType = 'bar' | 'line' | 'pie'
/** 정확도 개선 시나리오(2-B) 한 번의 상태 — 어시스턴트 메시지에 매달린다 */
export interface ScenarioStep { n: number; status: 'running' | 'done'; note?: string; sql?: string | null; prompt?: string | null; rows?: Rows | null; row_count?: number | null; elapsed_ms?: number; error?: string; run_error?: string | null; feedback_id?: number | null }
/** 프로필 비교(3-C) 한 번의 상태 */
export interface CompareMeta { profile: string; model: string | null; provider: string | null; object_list: unknown }
export interface CompareState { question: string; profiles: CompareMeta[]; steps: Record<string, ScenarioStep & { profile: string; generate_ms?: number }>; done: { elapsed_ms: number; all_same_sql: boolean; fastest: string | null } | null; error: string | null }
export interface ScenarioState { question: string; meta: { n: number; title: string; desc: string }[]; steps: Record<number, ScenarioStep>; done: { restored: Record<string, string>; feedback_id: number | null; feedback_kept: boolean; elapsed_ms: number; same_2_3: boolean } | null; error: string | null }
export interface Nl2sqlMessage extends ChatMessage {
  id: number
  timestamp: string
  // 사용자
  isSql?: boolean
  prevPrompt?: string | null
  // 어시스턴트
  action?: Action | 'rawsql' | 'explainplan' | 'greeting' | 'scenario' | 'compare'
  prompt?: string
  profileName?: string
  loadingText?: string
  sql?: string | null
  table?: Rows | null
  textResult?: string | null
  errorText?: string | null
  elapsedMs?: number | null
  showChart?: boolean
  chartType?: ChartType
  explainPlan?: string | null
  cached?: Record<string, unknown>
  actionLoading?: boolean
  actionLoadingText?: string
  sqlResult?: Rows | null
  /** 직접 실행창에 친 `SELECT AI …` — 결과는 자연어 답변과 같은 블록(생성된 SQL·표·서술)으로 그린다 */
  aiDirect?: boolean
  // 멀티턴·이력 메타 (2026-09-29, PoC 1-A) — 답변 아래 작은 글씨 한 줄
  conversationId?: string
  multiTurn?: boolean
  model?: string
  logId?: number | null
  /** 「정상답변시 대화초기화」 가 이 답변 뒤에 대화를 리셋했다 — 안내 문구를 붙인다 */
  resetNote?: boolean
  /** 이 답변에 등록한 피드백 (1-B) */
  feedback?: FeedbackInfo | null
  /** 정확도 개선 시나리오 (2-B) */
  scenario?: ScenarioState
  /** 프로필 비교 (3-C) */
  compare?: CompareState
}

const SSE_CUT = '완료 신호 없이 연결이 끝났습니다.'
const now = () => new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' })

/**
 * NL2SQL 탭 — 앱의 첫 화면. 서브탭 3: 환경(프로필·크리덴셜·ACL 사슬) · 질문(대화) · 스키마·Annotation.
 * 프로필은 페이지 공통이라 세 서브탭이 같은 것을 본다 (2026-09-07 재설계).
 * 질문 쪽은 레거시 app.js 의 sendQuestion/executeAction/processResult 를 그대로 옮기되, 결과는 Rows 로 정규화한다.
 */
export const useNl2sqlStore = defineStore('nl2sql', () => {
  const system = useSystemStore()
  const profiles = ref<Profile[]>([])
  const profile = ref('')
  const profilesLoaded = ref(false)
  const action = ref<Action>('showsql')
  const messages = ref<Nl2sqlMessage[]>([])
  const input = ref('')
  const sqlInput = ref('')
  const sending = ref(false)
  const sqlRunning = ref(false)
  const schema = ref<SchemaTable[] | null>(null)
  const schemaLoading = ref(false)
  const schemaError = ref<string | null>(null)
  const schemaNotice = ref<string | null>(null)
  const schemaQueries = ref<string[]>([])
  /** 마지막 Annotation 적용 · 제거 — 실행한 DDL 과 실패 건 */
  const annoResult = ref<{ kind: 'apply' | 'remove'; profile: string; statements: string[]; errors: string[] } | null>(null)
  const expanded = ref<Record<string, boolean>>({})
  const annoBusy = ref<'' | 'apply' | 'remove'>('')
  const lastError = ref<string | null>(null)

  // ── 멀티턴 (PoC 1-A) — 서버는 무상태, 브라우저가 conversation_id 와 토글을 들고 매 요청 보낸다(Phase 0 결정 ②) ──
  const multiTurn = ref(true)          // Multi Turn 토글 (기본 ON)
  const chain = ref(true)              // 이어서 질문하기 — OFF 면 이번 질문만 대화 없이 독립 실행
  const resetOnSuccess = ref(false)    // 정상답변시 대화초기화
  const conversationId = ref('')
  const convTurns = ref(0)
  const convProfile = ref('')          // 대화를 만든 프로필 — 다른 프로필로 바꾸면 새 대화
  const CONV_KEY = 'db26ai.nl2sql.conv'
  function saveConv() { try { localStorage.setItem(CONV_KEY, JSON.stringify({ multiTurn: multiTurn.value, chain: chain.value, resetOnSuccess: resetOnSuccess.value, conversationId: conversationId.value, convTurns: convTurns.value, convProfile: convProfile.value })) } catch { /* noop */ } }
  function loadConv() {
    try { const raw = localStorage.getItem(CONV_KEY); if (!raw) return; const v = JSON.parse(raw)
      multiTurn.value = v.multiTurn ?? true; chain.value = v.chain ?? true; resetOnSuccess.value = v.resetOnSuccess ?? false; conversationId.value = v.conversationId ?? ''; convTurns.value = v.convTurns ?? 0; convProfile.value = v.convProfile ?? '' } catch { /* noop */ }
  }
  loadConv()
  watch([multiTurn, chain, resetOnSuccess, conversationId, convTurns, convProfile], saveConv)
  /** 대화가 없으면 발급받는다 (DBMS_CLOUD_AI.CREATE_CONVERSATION). 실패하면 빈 문자열 — 질문은 대화 없이 나간다 */
  async function ensureConversation(): Promise<string> {
    if (conversationId.value) return conversationId.value
    try {
      const r = await createConversation(`db26ai-demo · ${profile.value}`)
      if (r.success && r.conversation_id) { conversationId.value = r.conversation_id; convProfile.value = profile.value; convTurns.value = 0; return r.conversation_id }
      system.toast(`대화를 만들지 못했습니다: ${r.error || ''} — 이번 질문은 대화 없이 보냅니다`, 'warn')
    } catch (e) { system.toast(`대화를 만들지 못했습니다: ${errorMessage(e)}`, 'warn') }
    return ''
  }
  /** 「새 대화」 — ID 만 버린다. DROP 은 하지 않는다(이력 뷰 USER_CLOUD_AI_CONVERSATION_PROMPTS 에 남기려고; retention_days 7 로 DB 가 정리) */
  function newConversation(silent = false) {
    conversationId.value = ''; convTurns.value = 0; convProfile.value = ''
    if (!silent) system.toast('새 대화 — 다음 질문은 새 conversation 으로 시작합니다', 'success')
  }
  /** 프로필을 만들거나 지운 뒤 목록을 다시 읽고 선택한다 (3-A) */
  async function reloadProfiles(select?: string) {
    try { profiles.value = await getProfiles(); profilesLoaded.value = true; presetsLoadedFor.value = ''; envLoadedFor.value = ''
      const want = select && known(select) ? select : (known(profile.value) ? profile.value : profiles.value[0]?.profile_name)
      if (want) { profile.value = ''; await selectProfile(want) } }
    catch (e) { lastError.value = errorMessage(e) }
  }
  function pushGreeting() { push({ role: 'assistant', content: '', action: 'greeting', textResult: GREETING }) }
  let seq = 0

  // 예시 질문 = DB 프리셋(PoC 1-D). API 가 실패하면 옛 하드코딩으로 폴백
  const presets = ref<Preset[]>([])
  const presetsLoadedFor = ref('')
  const presetBusy = ref(false)
  let presetTurn = 0
  const examples = computed(() => (presets.value.length ? presets.value.map((p) => p.QUESTION) : exampleQuestionsFor(profile.value)))
  async function loadPresets(force = false) {
    if (!profile.value || (!force && presetsLoadedFor.value === profile.value)) return
    const my = ++presetTurn
    const name = profile.value
    try { const r = await getPresets(name); if (my !== presetTurn) return; presets.value = r.presets ?? []; presetsLoadedFor.value = name }
    catch (e) { if (my !== presetTurn) return; presets.value = []; system.toast(`프리셋을 못 읽어 내장 예시로 대신합니다: ${errorMessage(e)}`, 'warn') }
  }
  async function savePreset(input: Omit<PresetInput, 'profile_name'> & { profile_name?: string | null }, id?: number): Promise<boolean> {
    presetBusy.value = true
    try {
      const body: PresetInput = { ...input, profile_name: input.profile_name === undefined ? presetPatternFor(profile.value) : input.profile_name }
      const r = id ? await updatePreset(id, body) : await createPreset(body)
      if (!r.success) { system.toast(r.error || '저장 실패', 'error'); return false }
      system.toast(id ? '프리셋을 수정했습니다' : '프리셋을 추가했습니다', 'success'); await loadPresets(true); return true
    } catch (e) { system.toast(errorMessage(e), 'error'); return false } finally { presetBusy.value = false }
  }
  async function removePreset(id: number): Promise<boolean> {
    presetBusy.value = true
    try { const r = await deletePreset(id); if (!r.success) { system.toast(r.error || '삭제 실패', 'error'); return false }
      system.toast('프리셋을 삭제했습니다', 'success'); await loadPresets(true); return true }
    catch (e) { system.toast(errorMessage(e), 'error'); return false } finally { presetBusy.value = false }
  }
  const profileOptions = computed(() => profiles.value.map((p) => ({ value: p.profile_name, label: p.profile_name })))
  const hasAnnotationSet = computed(() => annotationSetFor(profile.value) !== null)
  const asked = computed(() => messages.value.some((m) => m.role === 'user'))

  // ── 「환경」 서브탭 ────────────────────────────────────────────────────────
  // 프로필 → credential_name → 크리덴셜 / 프로필 → provider_endpoint 호스트 → ACL 사슬.
  // 세 조회는 독립이라 병렬로 부르고, 프로필이 바뀌면 다시 읽는다. 결과 형태는 /api/env-info 의 result 그대로.
  const env = ref<{ profile: any | null; credential: any | null; acl: any | null }>({ profile: null, credential: null, acl: null })
  const envLoading = ref(false)
  const envLoadedFor = ref('')
  const envTest = ref<{ busy: boolean; response: string | null; elapsedMs: number | null; error: string | null }>({ busy: false, response: null, elapsedMs: null, error: null })
  const feedbackStatus = ref<FeedbackStatus | null>(null)   // 1-B: embedding_model · _FEEDBACK_VECINDEX · 건수
  let statusTurn = 0
  async function loadFeedbackStatus() {
    if (!profile.value) return
    const my = ++statusTurn
    try { const r = await getFeedbackStatus(profile.value); if (my === statusTurn) feedbackStatus.value = r }
    catch (e) { if (my === statusTurn) { feedbackStatus.value = null; lastError.value = errorMessage(e) } }
  }

  const profileAttrs = computed<Record<string, string>>(() => {
    const out: Record<string, string> = {}
    for (const r of env.value.profile?.data ?? []) out[String(r.ATTRIBUTE_NAME)] = r.ATTRIBUTE_VALUE == null ? '' : String(r.ATTRIBUTE_VALUE)
    return out
  })
  const objectList = computed<{ owner: string; name: string }[]>(() => {
    try { const v = JSON.parse(profileAttrs.value.object_list || '[]'); return Array.isArray(v) ? v : [] } catch { return [] }
  })
  const provider = computed(() => providerInfo(profileAttrs.value))        // 3-A: OCI 는 region 으로 호스트 유도
  const endpointHost = computed(() => provider.value.endpointHost)
  const credentialName = computed(() => profileAttrs.value.credential_name || '')
  const credentialRow = computed<Record<string, any> | null>(() => (env.value.credential?.data ?? []).find((r: any) => String(r.CREDENTIAL_NAME) === credentialName.value) ?? null)
  const credOk = computed(() => !!credentialRow.value && String(credentialRow.value.ENABLED).toUpperCase() === 'TRUE')
  const credKind = computed(() => (credentialRow.value ? credentialKind(String(credentialRow.value.CREDENTIAL_NAME ?? ''), credentialRow.value.USERNAME as string | null) : null))
  const aclAll = computed<Rows | null>(() => (env.value.acl?.columns?.length ? fromColumnsData(env.value.acl) : null))
  const aclForHost = computed<Record<string, any>[]>(() => {
    const h = endpointHost.value
    return h ? (env.value.acl?.data ?? []).filter((r: any) => aclHostMatches(String(r.HOST ?? ''), h)) : []
  })
  // 앱이 붙은 계정(접속 사용자)에 준 권한만 센다 — 다른 principal 의 ACE 는 이 앱에 도움이 안 된다.
  // USER_ 뷰 폴백에는 PRINCIPAL 열이 없으므로 그때는 거르지 않는다.
  const currentUser = computed(() => (system.health?.schema || '').toUpperCase())
  const aclPrivs = computed(() => new Set(
    aclForHost.value
      .filter((r) => r.PRINCIPAL == null || !currentUser.value || String(r.PRINCIPAL).toUpperCase() === currentUser.value)
      .map((r) => String(r.PRIVILEGE ?? '').toUpperCase()),
  ))
  // OCI Generative AI 는 네트워크 ACL 이 필요 없다(Oracle 문서 "Network ACL privileges are not required for OCI Generative AI") — 2026-11-28
  const aclRequired = computed(() => provider.value.provider !== 'oci')
  const aclOk = computed(() => !aclRequired.value || aclPrivs.value.has('CONNECT'))
  const annotationCount = computed(() => {
    let n = 0
    for (const t of schema.value ?? []) { if (t.annotation) n++; for (const c of t.columns) if (c.annotation) n++ }
    return n
  })

  let envTurn = 0
  async function loadEnv(force = false) {
    if (!profile.value) return
    if (!force && envLoadedFor.value === profile.value) return
    const my = ++envTurn
    const name = profile.value
    envLoading.value = true
    try {
      const [p, c, a] = await Promise.all([getEnvInfo('profile', name), getEnvInfo('credential', name), getEnvInfo('acl', name)])
      if (my !== envTurn) return
      env.value = { profile: p.result ?? null, credential: c.result ?? null, acl: a.result ?? null }
      envLoadedFor.value = name
      void loadFeedbackStatus()
      const err = [p, c, a].map((r) => r.result?.error).find(Boolean)
      if (err) lastError.value = err
    } catch (e) { if (my === envTurn) lastError.value = errorMessage(e) }
    finally { if (my === envTurn) envLoading.value = false }
  }

  /** 세 카드가 전부 ✓ 여도 키가 만료됐으면 실패한다 — 그걸 이 자리에서 드러내는 것이 목적. chat 이라 테이블은 안 읽는다. */
  async function testCall() {
    if (envTest.value.busy || !profile.value) return
    envTest.value = { busy: true, response: null, elapsedMs: null, error: null }
    const name = profile.value
    try {
      const r = await ask(ENV_TEST_PROMPT, 'chat', name)
      if (name !== profile.value) return   // 그 사이 프로필이 바뀌면 옛 프로필의 결과는 버린다
      if (r.success) envTest.value = { busy: false, response: typeof r.result === 'string' ? r.result : JSON.stringify(r.result), elapsedMs: r.elapsed_ms ?? null, error: null }
      else envTest.value = { busy: false, response: null, elapsedMs: r.elapsed_ms ?? null, error: r.error || '알 수 없는 오류가 발생했습니다.' }
    } catch (e: any) {
      if (name !== profile.value) return
      envTest.value = { busy: false, response: null, elapsedMs: null, error: e?.code === 'ECONNABORTED' ? '요청 시간이 초과되었습니다 (120초).' : errorMessage(e) }
    }
  }

  function push(m: Omit<Nl2sqlMessage, 'id' | 'timestamp'>): Nl2sqlMessage {
    const msg: Nl2sqlMessage = { id: ++seq, timestamp: now(), ...m }
    messages.value.push(msg)
    return messages.value[messages.value.length - 1]
  }

  let inflight: Promise<void> | null = null
  const known = (name: string) => !!name && profiles.value.some((p) => p.profile_name === name)
  /**
   * 프로필 목록을 한 번만 읽고 기본 프로필을 고른다. `preferred` 는 `?profile=` 딥링크 —
   * 페이지와 서브탭이 같은 값으로 부르므로 첫 호출이 이긴다. 이미 로드된 뒤에 다른 값이 오면 그때 바꾼다.
   */
  function init(preferred?: unknown): Promise<void> {
    const want = typeof preferred === 'string' ? preferred : ''
    if (!profilesLoaded.value && !inflight) {
      inflight = (async () => {
        lastError.value = null   // 다시 조회 — 앞 시도의 오류(DB 연결 없음 등)를 남기지 않는다
        try {
          profiles.value = await getProfiles()
          profilesLoaded.value = true
          if (!profiles.value.length) { lastError.value = 'DB 에 등록된 AI 프로필이 없습니다.'; return }
          // 기본 프로필 우선순위 — 2026-11-28 Gemini 를 OCI Generative AI 로 대체(Groq 는 2026-10-11 제거).
          const PREFER = [want, 'OCI_SH_PROFILE']
          const def = PREFER.map((n) => profiles.value.find((p) => p.profile_name === n)).find(Boolean) ?? profiles.value[0]
          await selectProfile(def.profile_name)
          if (!messages.value.length) pushGreeting()
        } catch (e) { lastError.value = errorMessage(e) } finally { inflight = null }
      })()
      return inflight
    }
    return (inflight ?? Promise.resolve()).then(async () => { if (want && want !== profile.value && known(want)) await selectProfile(want) })
  }

  /**
   * 프로필 선택 — 페이지 공통. 환경 3종과 스키마를 다시 읽는다.
   * DBMS_CLOUD_AI.SET_PROFILE 은 부르지 않는다: 세션 단위라 풀 커넥션에선 의미가 없고(ORA-20046 교훈),
   * /api/ask 는 매 호출 프로필명을 명시한다. 옛 화면이 대화창에 밀어 넣던 속성 표는 「환경」 탭이 대신한다.
   */
  async function selectProfile(name: string) {
    if (!name || !known(name)) return
    const changed = profile.value !== '' && profile.value !== name
    if (name === profile.value && envLoadedFor.value === name) return
    if (conversationId.value && (changed || (convProfile.value && convProfile.value !== name))) newConversation(true)
    profile.value = name
    annoResult.value = null
    envTest.value = { busy: false, response: null, elapsedMs: null, error: null }
    lastError.value = null
    if (changed) system.toast(`프로필 선택 — ${name}`, 'success')
    await Promise.all([loadEnv(true), loadSchema(), loadPresets(true)])
  }

  let schemaTurn = 0
  async function loadSchema() {
    const my = ++schemaTurn
    schemaLoading.value = true; schema.value = null; expanded.value = {}; schemaError.value = null; schemaNotice.value = null
    try {
      const r = await getSchemaInfo(profile.value)
      if (my !== schemaTurn) return
      schema.value = r.tables ?? []; schemaNotice.value = r.notice ?? null; schemaQueries.value = r.queries ?? []
    } catch (e) { if (my === schemaTurn) schemaError.value = errorMessage(e) }
    finally { if (my === schemaTurn) schemaLoading.value = false }
  }
  function toggleTable(name: string) { expanded.value[name] = !expanded.value[name] }

  function processResult(msg: Nl2sqlMessage, act: Action, result: unknown) {
    if (act === 'runsql') {
      let data: unknown = result
      if (typeof result === 'string') { try { data = JSON.parse(result) } catch { data = result } }
      if (Array.isArray(data) && data.length && typeof data[0] === 'object') {
        msg.table = { columns: Object.keys(data[0] as object), rows: data as Rows['rows'] }
      } else if (Array.isArray(data) && data.length === 0) {
        msg.table = { columns: [], rows: [] }
      } else {
        msg.textResult = typeof data === 'string' ? data : JSON.stringify(data, null, 2)
      }
    } else if (act === 'showsql') {
      msg.sql = typeof result === 'string' ? result : JSON.stringify(result, null, 2)
    } else {
      msg.textResult = typeof result === 'string' ? result : JSON.stringify(result, null, 2)
    }
  }

  async function send(promptText: string) {
    const prompt = promptText.trim()
    if (!prompt || sending.value) return
    const act = action.value
    const prev = [...messages.value].reverse().find((m) => m.role === 'user' && !m.isSql)?.content ?? null
    push({ role: 'user', content: prompt, prevPrompt: prev })
    input.value = ''
    const base = LOADING_TEXT[act]
    sending.value = true
    // 멀티턴 ON + 이어서 질문하기 ON 이면 대화 ID 를 붙인다. OFF 면 이번 질문만 독립(대화는 그대로 보관)
    const cid = multiTurn.value && chain.value ? await ensureConversation() : ''
    const msg = push({ role: 'assistant', content: '', action: act, prompt, profileName: profile.value, loading: true, loadingText: `${base}… (0초)`, chartType: 'bar', cached: {}, conversationId: cid, multiTurn: multiTurn.value })
    const t0 = Date.now()
    const timer = window.setInterval(() => { msg.loadingText = `${base}… (${Math.round((Date.now() - t0) / 1000)}초)` }, 1000)
    try {
      const r = await ask(prompt, act, profile.value, cid)
      msg.model = r.model; msg.logId = r.log_id ?? null
      if (r.success) {
        msg.elapsedMs = r.elapsed_ms; processResult(msg, act, r.result); msg.cached![act] = r.result
        if (cid) { convTurns.value++; if (resetOnSuccess.value) { newConversation(true); msg.resetNote = true } }
      } else msg.errorText = r.error || '알 수 없는 오류가 발생했습니다.'
    } catch (e: any) {
      const d = e?.response?.data; if (d) { msg.model = d.model; msg.logId = d.log_id ?? null }
      msg.errorText = e?.code === 'ECONNABORTED' ? '요청 시간이 초과되었습니다 (120초). 질문을 단순화하거나 다시 시도해 주세요.' : errorMessage(e)
    } finally { window.clearInterval(timer); msg.loading = false; sending.value = false }
  }

  async function runSql(sqlText: string) {
    const sql = sqlText.trim()
    if (!sql || sqlRunning.value) return
    push({ role: 'user', content: sql, isSql: true })
    sqlInput.value = ''
    const msg = push({ role: 'assistant', content: '', action: 'rawsql', loading: true, loadingText: 'SQL 실행 중…' })
    sqlRunning.value = true
    try {
      const r = await executeSql(sql, profile.value)
      msg.elapsedMs = r.elapsed_ms ?? null
      msg.sqlResult = r.rows
      if (r.select_ai) {
        // `SELECT AI [액션] 질문` 은 자연어 질문과 같은 것이다 — 같은 블록으로 그리고 같은 후속 버튼을 단다.
        // 친 문장은 위의 「직접 실행한 SQL」 블록(배지: 프로필)에 남고, RESPONSE 한 칸짜리 표는 숨긴다.
        const act = (r.select_ai_action || 'runsql') as Action
        msg.aiDirect = true
        msg.action = act
        msg.prompt = r.select_ai_prompt || ''
        msg.profileName = r.profile_name || profile.value
        msg.cached = {}
        msg.chartType = 'bar'
        if (r.success) {
          const payload: unknown = act === 'runsql' ? r.rows.rows : r.rows.rows[0]?.[r.rows.columns[0]] ?? ''
          msg.cached[act] = payload
          processResult(msg, act, payload)
        } else msg.errorText = r.error || 'SQL 실행에 실패했습니다.'
      } else if (!r.success && !r.rows?.error) {
        // 오류는 표 자리(ResultTable 의 error 행)에 한 번만 — 상단 배너까지 겹치면 같은 문장이 두 번 보인다
        msg.errorText = r.error || 'SQL 실행에 실패했습니다.'
      }
    } catch (e) { msg.errorText = errorMessage(e) }
    finally { msg.loading = false; sqlRunning.value = false }
  }

  async function runAction(msg: Nl2sqlMessage, follow: FollowAction) {
    if (msg.actionLoading) return
    if (follow === 'chart') { msg.showChart = !msg.showChart; return }
    if (follow === 'explainplan') {
      const sqlText = msg.sql ?? (msg.cached?.showsql as string | undefined)
      if (!sqlText) { system.toast('SQL 을 먼저 확인해 주세요 ([SQL 보기])', 'warn'); return }
      if (msg.cached?.explainplan) { msg.explainPlan = msg.cached.explainplan as string; msg.action = 'explainplan'; return }
      msg.actionLoading = true; msg.actionLoadingText = '실행계획을 조회하고 있습니다…'
      try {
        const r = await explainPlan(sqlText)
        if (r.success && r.plan) { msg.explainPlan = r.plan; msg.cached!.explainplan = r.plan; msg.action = 'explainplan' }
        else system.toast(r.error || '실행계획 조회 실패', 'error')
      } catch (e) { system.toast(errorMessage(e), 'error') }
      finally { msg.actionLoading = false; msg.actionLoadingText = '' }
      return
    }
    const act = follow as Action
    if (msg.cached?.[act] !== undefined) { processResult(msg, act, msg.cached[act]); msg.action = act; return }
    const base = LOADING_TEXT[act]
    msg.actionLoading = true; msg.actionLoadingText = `${base}… (0초)`
    const t0 = Date.now()
    const timer = window.setInterval(() => { msg.actionLoadingText = `${base}… (${Math.round((Date.now() - t0) / 1000)}초)` }, 1000)
    try {
      // 멀티턴 답변의 후속 단추는 같은 대화에서 묻는다 — 빠지면 앞 질문 없이 다시 생성한다
      const cid = msg.multiTurn && msg.conversationId ? msg.conversationId : ''
      const r = await ask(msg.prompt ?? '', act, msg.profileName ?? profile.value, cid)
      if (r.success) { if (cid && cid === conversationId.value) convTurns.value++; msg.cached![act] = r.result; processResult(msg, act, r.result); msg.action = act; if (r.elapsed_ms) msg.elapsedMs = r.elapsed_ms }
      else system.toast(r.error || '오류가 발생했습니다.', 'error')
    } catch (e) { system.toast(errorMessage(e), 'error') }
    finally { window.clearInterval(timer); msg.actionLoading = false; msg.actionLoadingText = '' }
  }
  const buttonsFor = (msg: Nl2sqlMessage) => (ACTION_BUTTONS[msg.action ?? ''] ?? []).filter((b) => b.action !== 'chart' || (msg.table && msg.table.rows.length > 0))

  async function annotate(kind: 'apply' | 'remove') {
    const info = annotationSetFor(profile.value)
    if (!info) { system.toast('현재 프로필에 해당하는 Annotation 세트가 없습니다.', 'warn'); return }
    const name = profile.value
    const keep = (r: AnnotationResult | undefined) => {
      if (name === profile.value) annoResult.value = { kind, profile: name, statements: r?.statements ?? [], errors: r?.errors ?? (r?.error ? [r.error] : []) }
    }
    const label = kind === 'apply' ? '적용' : '제거'
    annoBusy.value = kind
    annoResult.value = null
    try {
      let r: AnnotationResult
      if (kind === 'apply') {
        const set: Record<string, Record<string, string>> = {}
        for (const [tbl, cols] of Object.entries(info.tables)) set[tbl] = { ...cols }
        r = await applyAnnotations(set)
      } else r = await removeAnnotations(Object.keys(info.tables))
      keep(r)
      const n = (kind === 'apply' ? r.applied_count : r.removed_count) ?? 0
      if (n > 0) system.toast(`Annotation ${label} 완료 (${n}건${r.error_count ? `, 실패 ${r.error_count}건` : ''})`, r.error_count ? 'warn' : 'success')
      else system.toast(`${label}한 Annotation 이 없습니다.`, 'warn')
    } catch (e) {
      keep((e as { response?: { data?: AnnotationResult } }).response?.data ?? { success: false, error: errorMessage(e) })
      system.toast(`Annotation ${label} 실패 — ${errorMessage(e)}`, 'error')
    } finally {
      annoBusy.value = ''
      if (name === profile.value) await loadSchema()
    }
  }

  const scenarioRunning = ref(false)
  /** 정확도 개선 시나리오 — 질문 하나를 ①②③ 으로 (SSE). 결과는 스레드의 어시스턴트 메시지 한 개에 쌓인다 */
  async function runScenario(question: string, keepFeedback = false) {
    const q = question.trim()
    if (!q || scenarioRunning.value || !profile.value) return
    scenarioRunning.value = true
    push({ role: 'user', content: q, prevPrompt: '정확도 개선 시나리오 ①②③' })
    input.value = ''
    const msg = push({ role: 'assistant', content: '', action: 'scenario', prompt: q, profileName: profile.value, scenario: { question: q, meta: [], steps: {}, done: null, error: null } })
    const sc = msg.scenario!   // push 가 돌려준 반응형 프록시를 고쳐야 화면이 따라온다 — 원본 객체를 고치면 안 그려진다
    const t0 = Date.now()
    try {
      await postSse('/api/nl2sql/accuracy-scenario', { question: q, profile_name: profile.value, keep_feedback: keepFeedback }, (type, data) => {
        if (type === 'start') sc.meta = data.steps ?? []
        else if (type === 'step') sc.steps[data.n] = { ...(sc.steps[data.n] ?? {}), ...data }
        else if (type === 'done') sc.done = data
        else if (type === 'error') sc.error = data?.message || '시나리오 오류'
      })
      msg.elapsedMs = Date.now() - t0
      if (!sc.done && !sc.error) sc.error = SSE_CUT
    } catch (e) { sc.error = errorMessage(e) } finally { scenarioRunning.value = false }
  }

  const compareRunning = ref(false)
  const compareTargets = ref<string[]>([])   // 「프로필 비교」 체크박스 — 기본은 현재 프로필 + 다음 하나
  /** 프로필(모델) 비교 — 같은 질문을 2~3 프로필로 순차 (SSE) */
  async function runCompare(question: string, targets: string[]) {
    const q = question.trim()
    const list = [...new Set(targets.filter(Boolean))].slice(0, 3)
    if (!q || compareRunning.value || list.length < 2) { if (list.length < 2) system.toast('비교할 프로필을 2개 이상 고르세요', 'warn'); return }
    compareRunning.value = true
    push({ role: 'user', content: q, prevPrompt: `프로필 비교: ${list.join(' · ')}` })
    input.value = ''
    const msg = push({ role: 'assistant', content: '', action: 'compare', prompt: q, profileName: profile.value, compare: { question: q, profiles: list.map((p) => ({ profile: p, model: null, provider: null, object_list: null })), steps: {}, done: null, error: null } })
    const cp = msg.compare!
    const t0 = Date.now()
    try {
      await postSse('/api/nl2sql/compare-profiles', { question: q, profiles: list }, (type, data) => {
        if (type === 'start') cp.profiles = data.profiles ?? cp.profiles
        else if (type === 'step') cp.steps[data.profile] = { ...(cp.steps[data.profile] ?? {}), ...data }
        else if (type === 'done') cp.done = data
        else if (type === 'error') cp.error = data?.message || '비교 오류'
      })
      msg.elapsedMs = Date.now() - t0
      if (!cp.done && !cp.error) cp.error = SSE_CUT
    } catch (e) { cp.error = errorMessage(e) } finally { compareRunning.value = false }
  }

  function clear() { messages.value = []; pushGreeting() }

  return {
    profiles, profile, profilesLoaded, action, messages, input, sqlInput, sending, sqlRunning, schema, schemaLoading, expanded, annoBusy, lastError,
    schemaError, schemaNotice, schemaQueries, annoResult,
    examples, profileOptions, hasAnnotationSet, asked,
    env, envLoading, envTest, feedbackStatus, loadFeedbackStatus, profileAttrs, provider, credKind, reloadProfiles, objectList, endpointHost, credentialName, credentialRow, credOk, aclAll, aclForHost, aclPrivs, aclRequired, aclOk, annotationCount,
    multiTurn, chain, resetOnSuccess, conversationId, convTurns, ensureConversation, newConversation,
    presets, presetBusy, loadPresets, savePreset, removePreset, scenarioRunning, runScenario, compareRunning, compareTargets, runCompare,
    init, selectProfile, loadEnv, testCall, loadSchema, toggleTable, send, runSql, runAction, buttonsFor, annotate, clear,
  }
})
