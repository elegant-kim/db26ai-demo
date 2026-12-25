import { defineStore } from 'pinia'
import { ref } from 'vue'
import { postSse } from '@/composables/useSse'
import { errorMessage } from '@/lib/api'
import { getConverged, spaceUrl, type ConvergedCheck, type ConvergedMeta, type ConvergedPart } from '@/lib/docimpact'

/** 컨버지드 질의 — 문서 세트마다 하나. 실행 상태를 여기 둬서 다른 서브탭에 다녀와도 남는다 */
function create(space: string) {
  return defineStore(`converged:${space}`, () => {
    const meta = ref<ConvergedMeta | null>(null)
    const metaError = ref('')
    let inflight: Promise<void> | null = null
    function load(force = false): Promise<void> {
      if (meta.value && !force) return Promise.resolve()
      if (inflight) return inflight
      inflight = getConverged(space)
        .then((d) => { meta.value = d; metaError.value = '' })
        .catch((e) => { metaError.value = errorMessage(e, '컨버지드 질의의 상태를 조회하지 못했습니다.') })
        .finally(() => { inflight = null })
      return inflight
    }

    const question = ref('')
    const link = ref('')                                  // 마지막으로 적용한 주소의 q
    const ranLink = ref('')                               // 마지막으로 실행한 주소의 q · run — 다른 서브탭에 다녀오면 부품이 다시 만들어진다
    const parts = ref<Record<string, ConvergedPart>>({})
    const check = ref<ConvergedCheck | null>(null)
    const running = ref(false)
    const error = ref('')
    const started = ref(0)                                // 실행 시작 — 지금 도는 부분의 경과 시간
    const partStarted = ref(0)
    const elapsed = ref<number | null>(null)
    const asked = ref('')                                 // 화면의 결과를 낸 질문

    async function run(text = question.value) {
      const q = text.trim()
      if (!q || running.value) return
      question.value = q; asked.value = q
      running.value = true; error.value = ''; parts.value = {}; check.value = null; elapsed.value = null
      started.value = partStarted.value = Date.now()
      let done = false
      try {
        await load()
        if (meta.value && !meta.value.ready) { error.value = meta.value.reason; return }
        await postSse(spaceUrl(space, '/converged'), { question: q }, (type, d) => {
          if (type === 'step') { parts.value[d.key] = d; partStarted.value = Date.now() }
          else if (type === 'done') { done = true; check.value = d.check; elapsed.value = d.elapsed_ms; for (const p of d.parts as ConvergedPart[]) parts.value[p.key] = p }
          else if (type === 'error') { done = true; error.value = d.message || '실행하지 못했습니다.' }
        })
        if (!done) error.value = '응답이 중단되었습니다.'
        else if (meta.value && parts.value.json && !parts.value.json.error) meta.value.view.exists = true
      } catch (e) {
        error.value = errorMessage(e, '실행하지 못했습니다.')
      } finally {
        running.value = false
      }
    }
    return { space, meta, metaError, load, question, link, ranLink, parts, check, running, error, started, partStarted, elapsed, asked, run }
  })
}

const stores = new Map<string, ReturnType<typeof create>>()
export function useConverged(space: string) {
  let use = stores.get(space)
  if (!use) stores.set(space, (use = create(space)))
  return use()
}
export type ConvergedStore = ReturnType<typeof useConverged>
