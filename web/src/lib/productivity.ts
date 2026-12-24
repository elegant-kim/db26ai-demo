import { postSse } from '@/composables/useSse'
import type { Step } from './types/steps'
export type { Step }

export type Sim = 'lockfree' | 'priority'
export interface LockFreeParams { balance: number; a: number; b: number; c: number }
export interface PriorityParams { hold_s: number }
/** 끝났을 때의 요약 — 서버 app/productivity.py 의 summary */
export interface LockFreeSummary extends LockFreeParams { journal?: string | null; reservable_b_ms?: number; plain_b_ms?: number; c_rejected?: boolean; final_balance?: number }
export interface PrioritySummary { hold_s: number; target_s: number | null; armed: boolean; high_waited_ms?: number; auto_rollback?: boolean }

const URL: Record<Sim, string> = { lockfree: '/api/productivity/lockfree', priority: '/api/productivity/priority-tx' }

/** 시뮬레이션 실행 — SSE(step · done · error). 단계는 DB 에서 끝나는 대로 온다 */
export function runSimulation(sim: Sim, params: LockFreeParams | PriorityParams,
  on: { step: (s: Step) => void; done: (summary: Record<string, unknown>) => void; error: (message: string) => void }): Promise<void> {
  return postSse(URL[sim], { ...params }, (type, data) => {
    if (type === 'step') on.step(data as Step)
    else if (type === 'done') on.done((data?.summary ?? {}) as Record<string, unknown>)
    else if (type === 'error') on.error(String(data?.message ?? data?.error ?? '시뮬레이션 실패'))
  })
}
