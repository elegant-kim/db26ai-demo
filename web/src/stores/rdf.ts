import { defineStore } from 'pinia'
import { ref } from 'vue'
import { postSse } from '@/composables/useSse'
import { errorMessage } from '@/lib/api'
import { dropRdfSample, getRdfExamples, getRdfMeta, type RdfExamples, type RdfMeta, type RdfStep } from '@/lib/rdf'

/** ④ Graph › RDF — 그래프의 상태(네트워크 · 그래프 · 추론)와 예시. 안쪽 화면 넷이 같이 본다. */
export const useRdfStore = defineStore('rdf', () => {
  const meta = ref<RdfMeta | null>(null)
  const examples = ref<RdfExamples | null>(null)
  const error = ref('')
  const busy = ref<'' | 'load' | 'create' | 'drop'>('')
  const steps = ref<RdfStep[]>([])          // 만들기의 단계 — 끝난 뒤에도 남겨 둔다(걸린 시간을 보인다)
  const createError = ref('')
  const message = ref('')
  const rev = ref(0)                        // 그래프가 바뀔 때마다 — 안쪽 화면이 다시 읽는다
  let inflight: Promise<void> | null = null

  function load(force = false): Promise<void> {
    if (meta.value && !force) return Promise.resolve()
    if (inflight) return inflight
    busy.value = busy.value || 'load'
    inflight = Promise.all([getRdfMeta(), examples.value ? Promise.resolve(examples.value) : getRdfExamples()])
      .then(([m, e]) => { meta.value = m; examples.value = e; error.value = '' })
      .catch((e) => { error.value = errorMessage(e, 'RDF 그래프의 상태를 읽지 못했습니다.') })
      .finally(() => { if (busy.value === 'load') busy.value = ''; inflight = null })
    return inflight
  }

  async function create() {
    if (busy.value) return
    busy.value = 'create'; steps.value = []; createError.value = ''; message.value = ''
    try {
      await postSse('/api/rdf/sample/create', { set: 'sample' }, (type, d) => {
        if (type === 'step') {
          const i = steps.value.findIndex((s) => s.label === d.label)
          if (i >= 0) steps.value[i] = d
          else steps.value.push(d)
        } else if (type === 'error') createError.value = d.message || '만들지 못했습니다.'
        else if (type === 'done') message.value = `표본 그래프를 만들었습니다 — 트리플 ${d.triples}건 (${(d.elapsed_ms / 1000).toFixed(1)}초)`
      })
    } catch (e) { createError.value = errorMessage(e, '만드는 중에 연결이 끊겼습니다.') }
    busy.value = ''
    await load(true)
    rev.value++
  }

  async function drop() {
    if (busy.value) return
    busy.value = 'drop'; createError.value = ''; message.value = ''; steps.value = []
    try { message.value = (await dropRdfSample()).message } catch (e) { createError.value = errorMessage(e, '지우지 못했습니다.') }
    busy.value = ''
    await load(true)
    rev.value++
  }

  return { meta, examples, error, busy, steps, createError, message, rev, load, create, drop }
})
