import { defineStore } from 'pinia'
import { ref } from 'vue'
import { errorMessage } from '@/lib/api'
import { runSimulation, type LockFreeParams, type LockFreeSummary, type PriorityParams, type PrioritySummary, type Sim, type Step } from '@/lib/productivity'

export type { Sim }

const KEY = 'db26ai.productivity.params'
const DEFAULTS = { lockfree: { balance: 500, a: 200, b: 100, c: 300 } as LockFreeParams, priority: { hold_s: 3 } as PriorityParams }

function loadParams(): typeof DEFAULTS {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || '{}')
    return { lockfree: { ...DEFAULTS.lockfree, ...saved.lockfree }, priority: { ...DEFAULTS.priority, ...saved.priority } }
  } catch {
    return { lockfree: { ...DEFAULTS.lockfree }, priority: { ...DEFAULTS.priority } }   // 저장된 값이 깨졌으면 기본값
  }
}

/**
 * 개발생산성 탭 상태. 시뮬레이션은 SSE 다 — 단계는 DB 에서 끝나는 대로 온다(2026-12-25, 그 전에는 한 번에 받아 타이머로 한 단계씩 드러냈다).
 * 서버가 시뮬레이션을 한 번에 하나만 돌리므로(데모 테이블 이름이 고정) 화면도 하나가 도는 동안 다른 쪽 단추를 잠근다.
 */
export const useProductivityStore = defineStore('productivity', () => {
  const steps = ref<Record<Sim, Step[] | null>>({ lockfree: null, priority: null })
  const error = ref<Record<Sim, string | null>>({ lockfree: null, priority: null })
  const lockfreeSummary = ref<LockFreeSummary | null>(null)
  const prioritySummary = ref<PrioritySummary | null>(null)
  const params = ref(loadParams())
  const busy = ref<'' | Sim>('')

  function resetParams(sim: Sim) {
    if (sim === 'lockfree') params.value.lockfree = { ...DEFAULTS.lockfree }
    else params.value.priority = { ...DEFAULTS.priority }
  }

  async function run(sim: Sim) {
    if (busy.value) return
    busy.value = sim
    error.value[sim] = null
    steps.value[sim] = []
    if (sim === 'lockfree') lockfreeSummary.value = null
    else prioritySummary.value = null
    localStorage.setItem(KEY, JSON.stringify(params.value))
    try {
      await runSimulation(sim, sim === 'lockfree' ? params.value.lockfree : params.value.priority, {
        step: (s) => { steps.value[sim]?.push(s) },
        done: (summary) => {
          if (sim === 'lockfree') lockfreeSummary.value = summary as unknown as LockFreeSummary
          else prioritySummary.value = summary as unknown as PrioritySummary
        },
        error: (message) => { error.value[sim] = message },
      })
    } catch (e) {
      error.value[sim] = errorMessage(e)
    } finally {
      busy.value = ''
      if (!steps.value[sim]?.length) steps.value[sim] = null   // 한 단계도 못 갔으면 빈 상태로
    }
  }

  return { steps, error, lockfreeSummary, prioritySummary, params, busy, run, resetParams }
})
