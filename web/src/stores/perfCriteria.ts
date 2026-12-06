import { defineStore } from 'pinia'
import { ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { getCriteria, type CriteriaView } from '@/lib/perfCriteria'

/**
 * 참고-KMS › 판정 기준의 지금 상태 — 「판정 기준」 화면이 고치면 다시 읽고, 2.진단결과 · 3.보고서는 그 판(rev)으로
 * 열려 있는 진단결과가 옛 기준으로 판정한 것인지 본다. 판정 기준 자체는 서버(app/perf_criteria.py)가 갖고 있다.
 */
export const usePerfCriteriaStore = defineStore('perfCriteria', () => {
  const view = ref<CriteriaView | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  let inflight: Promise<void> | null = null

  /** 읽는다 — 이미 읽는 중이면 그것을 기다린다(한 번에 하나) */
  function load(): Promise<void> {
    if (inflight) return inflight
    loading.value = true
    inflight = (async () => {
      try {
        const d = await getCriteria()
        if (d.success === false) throw new Error(d.error || '판정 기준을 읽지 못했습니다.')
        view.value = d; error.value = null
      } catch (e) { error.value = errorMessage(e, '판정 기준을 읽지 못했습니다.') } finally { loading.value = false; inflight = null }
    })()
    return inflight
  }

  return { view, loading, error, load }
})
