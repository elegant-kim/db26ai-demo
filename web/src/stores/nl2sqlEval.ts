import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { parseFewshot } from '@/lib/fewshot'
import { getEvalMeta, runEval, type EvalDone, type EvalItem, type EvalLimits, type EvalProfile, type EvalStep, type EvalTruth } from '@/lib/nl2sqlEval'

const KEY = 'db26ai.nl2sql.eval'

/** 마지막 측정 1건 — 브라우저에만 남는다. */
interface Run { at: string; items: EvalItem[]; profiles: string[]; repeats: number; total: number; truth: EvalTruth[]; steps: EvalStep[]; done: EvalDone | null; stopped: boolean; settings?: EvalProfile[] }

function loadRun(): Run | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || 'null')
    return v && Array.isArray(v.items) && Array.isArray(v.steps) ? v : null
  } catch (e) { console.warn('[eval] 저장된 결과를 읽지 못함', e); return null }
}

/** 「정확도 측정」 서브탭 상태 — 세트 · 설정 · 진행 · 결과. 서브탭을 오가도 남는다. */
export const useNl2sqlEvalStore = defineStore('nl2sqlEval', () => {
  const run = ref<Run | null>(loadRun())
  const items = ref<EvalItem[]>(run.value?.items ?? [])
  const source = ref(run.value ? '마지막 측정' : '')
  const skipped = ref(0)
  const profiles = ref<string[]>(run.value?.profiles ?? [])
  const repeats = ref(run.value?.repeats ?? 3)
  const limits = ref<EvalLimits>({ questions: 50, repeats: 5, profiles: 3, calls: 300, rows: 5000 })
  const sample = ref<EvalItem[]>([])
  const options = ref<EvalProfile[] | null>(null)
  const parsing = ref(false)
  const running = ref(false)
  const startedAt = ref(0)
  const elapsedSec = ref(0)
  const error = ref<string | null>(null)
  let timer: number | null = null
  let abort: AbortController | null = null

  const calls = computed(() => items.value.length * profiles.value.length * repeats.value)
  const blocked = computed(() => {
    if (!items.value.length) return '질문 0개'
    if (items.value.length > limits.value.questions) return `질문 한도 ${limits.value.questions}개`
    if (!profiles.value.length) return '프로필 0개'
    if (calls.value > limits.value.calls) return `호출 한도 ${limits.value.calls}회`
    return ''
  })

  // Few-shot 건수와 프로필은 바뀔 수 있어 들어올 때마다 다시 읽는다
  async function loadMeta() {
    try {
      const m = await getEvalMeta()
      limits.value = m.limits; sample.value = m.sample
      if (m.profiles) {
        options.value = m.profiles
        if (!running.value) profiles.value = profiles.value.filter((p) => m.profiles!.some((x) => x.name === p))
      }
    } catch (e) { error.value = errorMessage(e) }
  }
  function useSample() { items.value = sample.value.map((x) => ({ ...x })); source.value = '표본 세트'; skipped.value = 0; error.value = null }
  async function load(file: File) {
    parsing.value = true; error.value = null
    try {
      const r = await parseFewshot(file)
      if (!r.success) throw new Error(r.error || '파싱 실패')
      const ok = r.rows.filter((x) => x.question && x.sql)
      items.value = ok.map((x) => ({ question: x.question, sql: x.sql }))
      skipped.value = r.rows.length - ok.length
      source.value = r.filename
    } catch (e) { error.value = errorMessage(e) } finally { parsing.value = false }
  }
  function toggleProfile(name: string) {
    if (profiles.value.includes(name)) profiles.value = profiles.value.filter((p) => p !== name)
    else if (profiles.value.length < limits.value.profiles) profiles.value = [...profiles.value, name]
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(run.value)) } catch (e) { console.warn('[eval] 결과를 저장하지 못함', e) }
  }
  async function start() {
    if (running.value || blocked.value) return
    const next: Run = { at: new Date().toISOString(), items: items.value.map((x) => ({ ...x })), profiles: [...profiles.value], repeats: repeats.value, total: calls.value, truth: [], steps: [], done: null, stopped: false, settings: (options.value ?? []).filter((p) => profiles.value.includes(p.name)).map((p) => ({ ...p })) }
    const previous = run.value
    run.value = next
    const live = run.value
    let started = false
    running.value = true; error.value = null
    startedAt.value = Date.now(); elapsedSec.value = 0
    timer = window.setInterval(() => { elapsedSec.value = Math.round((Date.now() - startedAt.value) / 1000) }, 1000)
    abort = new AbortController()
    try {
      await runEval(live.items, live.profiles, live.repeats, (type, data) => {
        if (type === 'start') { started = true; live.total = data.total; live.truth = data.truth }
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
      elapsedSec.value = Math.round((Date.now() - startedAt.value) / 1000)
      if (timer) { window.clearInterval(timer); timer = null }
      abort = null
      // 시작하지 못한 요청(409 · 400)은 앞의 결과를 지우지 않는다
      if (!started) run.value = previous
      else save()
    }
  }
  function stop() { abort?.abort() }

  return { run, items, source, skipped, profiles, repeats, limits, sample, parsing, running, elapsedSec, error, calls, blocked, options,
    loadMeta, useSample, load, toggleProfile, start, stop }
})
