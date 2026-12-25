import { defineStore } from 'pinia'
import { reactive, ref } from 'vue'
import { postSse } from '@/composables/useSse'
import { errorMessage } from '@/lib/api'
import { askPgx, dropPgxSet, getPgxAskMeta, getPgxGraph, getPgxMeta, getPgxQueries, setupPgxAsk, type PgxAskMeta, type PgxAskSetup, type PgxGraph, type PgxMeta, type PgxQuery, type PgxStep } from '@/lib/pgx'
import type { AskItem } from '@/lib/ask'

export interface PgxAskState {
  meta: PgxAskMeta | null
  answers: AskItem[]              // 최근 것이 위
  setupResult: PgxAskSetup | null
  useHint: boolean
  showHint: boolean
  text: string
  busy: '' | 'meta' | 'setup' | 'ask'
  error: string | null
}

/** ③ Graph › Property Graph 의 예제 세트 — 상태(meta)와 세트마다의 그래프 · 대표 질의. 고른 질의 · 노드는 화면이 갖는다. */
export const usePgxStore = defineStore('pgx', () => {
  const meta = ref<PgxMeta | null>(null)
  const error = ref('')
  let metaSeq = 0
  let metaInflight: Promise<void> | null = null

  function loadMeta(force = false): Promise<void> {
    if (meta.value && !force) return Promise.resolve()
    if (metaInflight && !force) return metaInflight
    const my = ++metaSeq
    metaInflight = getPgxMeta()
      .then((m) => { if (my === metaSeq) { meta.value = m; error.value = '' } })
      .catch((e) => { if (my === metaSeq) error.value = errorMessage(e, '예제 상태 조회 실패') })
      .finally(() => { if (my === metaSeq) metaInflight = null })
    return metaInflight
  }
  const setOf = (id: string) => meta.value?.sets.find((s) => s.id === id) ?? null

  // ── 세트마다 — 그래프 · 질의. rev 는 생성 · 삭제 때마다 올라 화면이 다시 읽는다 ──
  const graphs = reactive<Record<string, PgxGraph>>({})
  const graphErrors = reactive<Record<string, string>>({})
  const queries = reactive<Record<string, PgxQuery[]>>({})
  const queryErrors = reactive<Record<string, string>>({})
  const rev = reactive<Record<string, number>>({})
  const seq: Record<string, number> = {}

  async function loadGraph(id: string, force = false) {
    if (graphs[id] && !force) return
    const my = (seq[id] = (seq[id] ?? 0) + 1)
    try {
      const g = await getPgxGraph(id)
      if (my === seq[id]) { graphs[id] = g; graphErrors[id] = '' }
    } catch (e) {
      if (my === seq[id]) { delete graphs[id]; graphErrors[id] = errorMessage(e, '그래프 조회 실패') }
    }
  }
  async function loadQueries(id: string) {
    if (queries[id]) return
    try { queries[id] = await getPgxQueries(id); queryErrors[id] = '' } catch (e) { queryErrors[id] = errorMessage(e, '대표 질의 조회 실패') }
  }

  // ── 생성 · 삭제 (세트 하나씩) ──
  const busy = ref<'' | 'setup' | 'drop'>('')
  const busySet = ref('')
  const steps = reactive<Record<string, PgxStep[]>>({})
  const messages = reactive<Record<string, string>>({})
  const failures = reactive<Record<string, string>>({})

  // ── 질문 — 세트마다. 다른 나눔에 다녀와도 남는다. 예제를 생성 · 삭제하면 프로필 · 결과를 다시 읽는다 ──
  const asks = reactive<Record<string, PgxAskState>>({})
  const askSeq: Record<string, number> = {}
  const askLoading: Record<string, Promise<void>> = {}
  function askOf(id: string): PgxAskState {
    return (asks[id] ??= { meta: null, answers: [], setupResult: null, useHint: true, showHint: false, text: '', busy: '', error: null })
  }
  function loadAskMeta(id: string): Promise<void> {
    const st = askOf(id)
    const my = askSeq[id] ?? 0
    if (!st.busy) st.busy = 'meta'
    askLoading[id] = getPgxAskMeta(id)
      .then((m) => { if (my === (askSeq[id] ?? 0)) { st.meta = m; st.error = null } })
      .catch((e) => { if (my === (askSeq[id] ?? 0)) st.error = errorMessage(e) })
      .finally(() => { if (my === (askSeq[id] ?? 0) && st.busy === 'meta') st.busy = '' })
    return askLoading[id]
  }
  const askReady = (id: string) => askLoading[id] ?? loadAskMeta(id)

  async function setupAsk(id: string) {
    const st = askOf(id)
    const my = askSeq[id] ?? 0
    st.busy = 'setup'
    try {
      const r = await setupPgxAsk(id)
      const m = await getPgxAskMeta(id)
      if (my !== (askSeq[id] ?? 0)) return
      st.setupResult = r; st.meta = m; st.error = null
    } catch (e) { if (my === (askSeq[id] ?? 0)) st.error = errorMessage(e) } finally { if (my === (askSeq[id] ?? 0)) st.busy = '' }
  }
  async function submitAsk(id: string, q?: string) {
    const st = askOf(id)
    const v = (q ?? st.text).trim()
    if (!v || st.busy === 'ask') return
    st.text = v
    const my = askSeq[id] ?? 0
    st.busy = 'ask'
    try {
      const a = await askPgx(id, v, st.useHint)
      if (my !== (askSeq[id] ?? 0)) return
      st.answers = [{ ...a, at: Date.now() }, ...st.answers].slice(0, 12)
      st.error = null
    } catch (e) { if (my === (askSeq[id] ?? 0)) st.error = errorMessage(e) } finally { if (my === (askSeq[id] ?? 0)) st.busy = '' }
  }
  function resetAsk(id: string) {
    const st = asks[id]
    if (!st) return
    askSeq[id] = (askSeq[id] ?? 0) + 1
    delete askLoading[id]
    Object.assign(st, { meta: null, answers: [], setupResult: null, busy: '', error: null })
  }

  function changed(id: string) {
    resetAsk(id)
    seq[id] = (seq[id] ?? 0) + 1
    delete graphs[id]
    graphErrors[id] = ''
    rev[id] = (rev[id] ?? 0) + 1
    return loadMeta(true)
  }

  async function setup(id: string) {
    if (busy.value) return
    busy.value = 'setup'; busySet.value = id
    steps[id] = []; failures[id] = ''; messages[id] = ''
    try {
      await postSse('/api/pgx/setup', { set: id }, (type, d) => {
        if (type === 'step') {
          const i = steps[id].findIndex((s) => s.label === d.label)
          if (i >= 0) steps[id][i] = d
          else steps[id].push(d)
        } else if (type === 'error') failures[id] = d.message || '생성 실패'
        else if (type === 'done') messages[id] = `예제 생성 완료 — ${(d.elapsed_ms / 1000).toFixed(1)}초`
      })
    } catch (e) { failures[id] = errorMessage(e, '생성 중 연결 끊김') }
    busy.value = ''; busySet.value = ''
    await changed(id)
  }

  async function drop(id: string) {
    if (busy.value) return
    busy.value = 'drop'; busySet.value = id
    steps[id] = []; failures[id] = ''; messages[id] = ''
    try { messages[id] = (await dropPgxSet(id)).message } catch (e) { failures[id] = errorMessage(e, '삭제 실패') }
    busy.value = ''; busySet.value = ''
    await changed(id)
  }

  return { meta, error, loadMeta, setOf, graphs, graphErrors, queries, queryErrors, rev, loadGraph, loadQueries, busy, busySet, steps, messages, failures, setup, drop, askOf, loadAskMeta, askReady, setupAsk, submitAsk }
})
