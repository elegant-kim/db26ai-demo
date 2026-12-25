import { defineStore } from 'pinia'
import { reactive } from 'vue'
import { errorMessage } from '@/lib/api'
import { parseFewshot } from '@/lib/fewshot'
import type { EvalItem, EvalStep, EvalTruth } from '@/lib/nl2sqlEval'
import { HINT_SETTINGS, getPgxEvalMeta, runPgxEval, type HintMode, type PgxEvalDone, type PgxEvalMeta } from '@/lib/pgxEval'

const KEY = 'db26ai.pgx.eval.'

/** 마지막 측정 1건(세트마다) — 브라우저에만 남는다. */
export interface PgxEvalRun { at: string; items: EvalItem[]; hints: HintMode; repeats: number; total: number; truth: EvalTruth[]; steps: EvalStep[]; done: PgxEvalDone | null; stopped: boolean }

export interface PgxEvalState {
  run: PgxEvalRun | null
  items: EvalItem[]
  source: string
  skipped: number
  hints: HintMode
  repeats: number
  meta: PgxEvalMeta | null
  parsing: boolean
  running: boolean
  elapsedSec: number
  error: string | null
}

function loadRun(id: string): PgxEvalRun | null {
  try {
    const v = JSON.parse(localStorage.getItem(KEY + id) || 'null')
    return v && Array.isArray(v.items) && Array.isArray(v.steps) && v.hints in HINT_SETTINGS ? v : null
  } catch (e) { console.warn('[pgx eval] 저장된 결과를 읽지 못함', e); return null }
}

/** 「정확도 측정」 상태 — 세트마다. 다른 나눔에 다녀와도 남고, 도는 측정은 화면을 옮겨도 계속된다. */
export const usePgxEvalStore = defineStore('pgxEval', () => {
  const states = reactive<Record<string, PgxEvalState>>({})
  const aborts: Record<string, AbortController> = {}

  function of(id: string): PgxEvalState {
    if (!states[id]) {
      const run = loadRun(id)
      states[id] = { run, items: run?.items ?? [], source: run ? '마지막 측정' : '', skipped: 0, hints: run?.hints ?? 'both', repeats: run?.repeats ?? 2,
        meta: null, parsing: false, running: false, elapsedSec: 0, error: null }
    }
    return states[id]!
  }
  const calls = (st: PgxEvalState) => st.items.length * HINT_SETTINGS[st.hints].length * st.repeats
  function blocked(st: PgxEvalState): string {
    if (!st.meta) return '조회 중'
    if (!st.meta.ready) return '질문용 프로필 없음'
    if (!st.items.length) return '질문 0개'
    if (st.items.length > st.meta.limits.questions) return `질문 한도 ${st.meta.limits.questions}개`
    if (calls(st) > st.meta.limits.calls) return `호출 한도 ${st.meta.limits.calls}회`
    return ''
  }

  async function loadMeta(id: string) {
    const st = of(id)
    try { st.meta = await getPgxEvalMeta(id) } catch (e) { st.error = errorMessage(e) }
  }
  function useSample(id: string) {
    const st = of(id)
    st.items = (st.meta?.sample ?? []).map((x) => ({ question: x.question, sql: x.sql }))
    st.source = '표본 세트'; st.skipped = 0; st.error = null
  }
  async function load(id: string, file: File) {
    const st = of(id)
    st.parsing = true; st.error = null
    try {
      const r = await parseFewshot(file)
      if (!r.success) throw new Error(r.error || '파싱 실패')
      const ok = r.rows.filter((x) => x.question && x.sql)
      st.items = ok.map((x) => ({ question: x.question, sql: x.sql }))
      st.skipped = r.rows.length - ok.length
      st.source = r.filename
    } catch (e) { st.error = errorMessage(e) } finally { st.parsing = false }
  }

  async function start(id: string) {
    const st = of(id)
    if (st.running || blocked(st)) return
    const previous = st.run
    st.run = { at: new Date().toISOString(), items: st.items.map((x) => ({ ...x })), hints: st.hints, repeats: st.repeats, total: calls(st), truth: [], steps: [], done: null, stopped: false }
    const live = st.run
    let started = false
    st.running = true; st.error = null; st.elapsedSec = 0
    const t0 = Date.now()
    const timer = window.setInterval(() => { st.elapsedSec = Math.round((Date.now() - t0) / 1000) }, 1000)
    const abort = (aborts[id] = new AbortController())
    try {
      await runPgxEval(id, live.items, live.hints, live.repeats, (type, data) => {
        if (type === 'start') { started = true; live.total = data.total; live.truth = data.truth }
        else if (type === 'step') live.steps.push(data as EvalStep)
        else if (type === 'done') live.done = data as PgxEvalDone
        else if (type === 'error') st.error = data?.message || '측정 중 오류'
      }, abort.signal)
      if (!live.done && !st.error) st.error = '완료 신호 없이 연결이 끝났습니다.'
    } catch (e) {
      if (abort.signal.aborted) live.stopped = true
      else st.error = errorMessage(e)
    } finally {
      window.clearInterval(timer)
      st.running = false
      st.elapsedSec = Math.round((Date.now() - t0) / 1000)
      // 시작하지 못한 요청(409 · 400)은 앞의 결과를 지우지 않는다
      if (!started) st.run = previous
      else {
        try { localStorage.setItem(KEY + id, JSON.stringify(st.run)) } catch (e) { console.warn('[pgx eval] 결과를 저장하지 못함', e) }
      }
    }
  }
  function stop(id: string) { aborts[id]?.abort() }

  return { of, calls, blocked, loadMeta, useSample, load, start, stop }
})
