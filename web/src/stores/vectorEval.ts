import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { getEvalMeta, parseEvalFile, runEval, MODES, type EvalDone, type EvalItem, type EvalLimits, type EvalMode, type EvalOptions, type EvalQuestion, type EvalStep } from '@/lib/vectorEval'

const KEY = 'db26ai.vector.eval'

/** 마지막 측정 1건 — 브라우저에만 남는다. */
interface Run extends EvalOptions { at: string; items: EvalItem[]; total: number; questions: EvalQuestion[]; steps: EvalStep[]; done: EvalDone | null; stopped: boolean }

function loadRun(): Run | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || 'null')
    return v && Array.isArray(v.items) && Array.isArray(v.steps) && Array.isArray(v.modes) ? v : null
  } catch (e) { console.warn('[vector eval] 저장된 결과를 읽지 못함', e); return null }
}

/** 「정확도 측정」 서브탭 상태 — 세트 · 설정 · 진행 · 결과. 서브탭을 오가도 남는다. */
export const useVectorEvalStore = defineStore('vectorEval', () => {
  const run = ref<Run | null>(loadRun())
  const items = ref<EvalItem[]>(run.value?.items ?? [])
  const source = ref(run.value ? '마지막 측정' : '')
  const skipped = ref<string[]>([])
  const modes = ref<EvalMode[]>(run.value?.modes ?? [...MODES])
  const rewrite = ref(run.value?.rewrite ?? false)
  const rerank = ref(run.value?.rerank ?? false)
  const repeatChoice = ref(run.value?.repeats ?? 1)
  const limits = ref<EvalLimits>({ questions: 50, repeats: 3, searches: 400, modes: 4, top_k: 10 })
  const sample = ref<EvalItem[]>([])
  const parsing = ref(false)
  const running = ref(false)
  const elapsedSec = ref(0)
  const error = ref<string | null>(null)
  let timer: number | null = null
  let abort: AbortController | null = null

  const llm = computed(() => rewrite.value || rerank.value)
  const repeats = computed(() => (llm.value ? repeatChoice.value : 1))
  const searches = computed(() => items.value.length * modes.value.length * repeats.value)
  const llmCalls = computed(() => items.value.length * repeats.value * ((rewrite.value ? 1 : 0) + (rerank.value ? modes.value.length : 0)))
  const blocked = computed(() => {
    if (!items.value.length) return '질문 0개'
    if (items.value.length > limits.value.questions) return `질문 한도 ${limits.value.questions}개`
    if (!modes.value.length) return '검색 방식 0개'
    if (searches.value > limits.value.searches) return `검색 한도 ${limits.value.searches}회`
    return ''
  })

  /** 표본은 시연 카드에서 오므로 들어올 때마다 다시 읽는다. */
  async function loadMeta() {
    try { const m = await getEvalMeta(); limits.value = m.limits; sample.value = m.sample } catch (e) { error.value = errorMessage(e) }
  }
  function useSample() { items.value = sample.value.map((x) => ({ ...x })); source.value = '표본 세트'; skipped.value = []; error.value = null }
  async function load(file: File) {
    parsing.value = true; error.value = null
    try {
      const r = await parseEvalFile(file)
      if (!r.success) throw new Error(r.error || '파싱 실패')
      items.value = r.rows.filter((x) => !x.error).map((x) => ({ question: x.question, doc: x.doc, page: x.page, expect: x.expect }))
      skipped.value = r.rows.filter((x) => x.error).map((x) => `${x.row}행: ${x.error}`)
      source.value = r.filename
    } catch (e) { error.value = errorMessage(e) } finally { parsing.value = false }
  }
  function toggleMode(m: EvalMode) {
    modes.value = modes.value.includes(m) ? modes.value.filter((x) => x !== m) : MODES.filter((x) => x === m || modes.value.includes(x))
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(run.value)) } catch (e) { console.warn('[vector eval] 결과를 저장하지 못함', e) }
  }
  async function start() {
    if (running.value || blocked.value) return
    const options: EvalOptions = { modes: [...modes.value], rewrite: rewrite.value, rerank: rerank.value, repeats: repeats.value }
    const previous = run.value
    run.value = { ...options, at: new Date().toISOString(), items: items.value.map((x) => ({ ...x })), total: searches.value, questions: [], steps: [], done: null, stopped: false }
    const live = run.value
    let started = false
    running.value = true; error.value = null
    const t0 = Date.now(); elapsedSec.value = 0
    timer = window.setInterval(() => { elapsedSec.value = Math.round((Date.now() - t0) / 1000) }, 1000)
    abort = new AbortController()
    try {
      await runEval(live.items, options, (type, data) => {
        if (type === 'start') { started = true; live.total = data.total; live.questions = data.questions }
        else if (type === 'step') live.steps.push(data as EvalStep)
        else if (type === 'done') live.done = data as EvalDone
        else if (type === 'error') error.value = data?.message || '측정 중 오류'
      }, abort.signal)
      if (!live.done && !error.value) error.value = '완료 신호 없이 연결이 끝났습니다.'
    } catch (e) {
      if (abort.signal.aborted) live.stopped = true
      else error.value = errorMessage(e)
    } finally {
      running.value = false
      if (timer) { window.clearInterval(timer); timer = null }
      abort = null
      // 시작하지 못한 요청(400 · 409 · 503)은 앞의 결과를 지우지 않는다
      if (!started) run.value = previous
      else save()
    }
  }
  function stop() { abort?.abort() }

  return { run, items, source, skipped, modes, rewrite, rerank, repeatChoice, repeats, llm, limits, sample, parsing, running, elapsedSec, error, searches, llmCalls, blocked,
    loadMeta, useSample, load, toggleMode, start, stop }
})
