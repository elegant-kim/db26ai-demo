import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { analyzeAwr, awrFollowup, loadAwrJson, AWR_MAX_BYTES, type AnalyzeResult, type AwrAnalysis, type ParseInfo } from '@/lib/awr'
import { fmtMs } from '@/lib/format'
import type { ChatMessage } from '@/lib/types/chat'
import { useSystemStore } from './system'

export interface AwrSession {
  id: number
  sessionId: string          // 백엔드 캐시 키 — 후속 질문·원문 보기에 쓴다 (서버 재기동이면 사라진다)
  filename: string
  provider: string
  timestamp: string
  analysis: AwrAnalysis
  parseInfo: ParseInfo
  elapsedMs: number
  messages: ChatMessage[]
  imported?: boolean         // ?load= 로 연 결과 — 후속 질문 불가(서버 캐시 없음)
}

/** AWR 탭 상태. 분석 응답은 한 번에 온다(30~120초) — 진행 표시는 경과 시간만. */
export const useAwrStore = defineStore('awr', () => {
  const system = useSystemStore()
  const sessions = ref<AwrSession[]>([])
  const active = ref(0)
  const provider = ref('')                      // '' = 서버 기본(.env LLM_PROVIDER)
  const loading = ref(false)
  const startedAt = ref(0)                      // 분석을 시작한 시각 — 경과 시간 표시
  const error = ref<string | null>(null)
  const asking = ref(false)
  let seq = 0

  const current = computed(() => sessions.value[active.value] ?? null)
  const providerLabel = computed(() => {
    const id = provider.value || system.health?.llm_provider || ''
    const p = system.providers.find((x) => x.id === id || x.provider === id)
    return p?.name || id || '기본'
  })

  function push(r: AnalyzeResult, providerName: string, imported = false) {
    sessions.value.push({
      id: ++seq, sessionId: r.session_id, filename: r.filename, provider: providerName,
      timestamp: new Date().toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }),
      analysis: r.analysis, parseInfo: r.parse_info, elapsedMs: r.elapsed_ms, messages: [], imported,
    })
    active.value = sessions.value.length - 1
  }

  async function analyze(file: File) {
    if (!/\.(html?|htm)$/i.test(file.name)) { error.value = 'HTML 파일만 업로드할 수 있습니다.'; return }
    if (file.size > AWR_MAX_BYTES) { error.value = '파일 크기가 20MB 를 초과합니다.'; return }
    loading.value = true; error.value = null; startedAt.value = Date.now()
    try {
      const r = await analyzeAwr(file, provider.value || undefined)
      if (!r.success) throw new Error(r.error || '분석에 실패했습니다.')
      if (!r.analysis || (!r.analysis.categoryScores && !r.analysis.section1_system_overview)) throw new Error('LLM 응답에서 유효한 분석 결과를 추출하지 못했습니다. 다시 시도해 주세요.')
      push(r, providerLabel.value)
      system.toast(`AWR 분석 완료 (응답 시간 ${fmtMs(r.elapsed_ms)})`, 'success')
    } catch (e: any) {
      error.value = e?.code === 'ECONNABORTED' ? '분석 시간이 초과되었습니다 (3분).' : errorMessage(e)
    } finally {
      loading.value = false
    }
  }

  async function loadFromUrl(url: string) {
    error.value = null
    try {
      const r = await loadAwrJson(url)
      if (!r?.analysis) throw new Error('분석 결과 JSON 이 아닙니다.')
      push(r, '가져온 결과', true)
    } catch (e) { error.value = errorMessage(e) }
  }

  async function ask(question: string) {
    const s = current.value
    const q = question.trim()
    if (!s || !q || asking.value) return
    s.messages.push({ role: 'user', content: q })
    s.messages.push({ role: 'assistant', content: '', loading: true })
    const reply = s.messages[s.messages.length - 1]   // 배열 안의 반응형 객체를 고친다 — 넣기 전의 원본을 고치면 화면이 안 바뀐다
    asking.value = true
    const t0 = Date.now()
    try {
      const r = await awrFollowup(s.sessionId, q, provider.value)
      reply.content = r.success ? (r.answer || '') : `오류: ${r.error || '응답 생성에 실패했습니다.'}`
      reply.error = !r.success
      reply.elapsedMs = r.elapsed_ms ?? Date.now() - t0
    } catch (e) { reply.content = `오류: ${errorMessage(e)}`; reply.error = true }
    finally { reply.loading = false; asking.value = false }
  }

  function select(i: number) { if (i >= 0 && i < sessions.value.length) active.value = i }
  function remove(i: number) {
    sessions.value.splice(i, 1)
    if (active.value >= sessions.value.length) active.value = Math.max(0, sessions.value.length - 1)
  }

  return { sessions, active, current, provider, providerLabel, loading, startedAt, error, asking, analyze, loadFromUrl, ask, select, remove }
})
