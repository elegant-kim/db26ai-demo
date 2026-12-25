import { postSse } from '@/composables/useSse'
import { api } from './api'
import type { Step } from './types/steps'

export interface SynthMeta { busy: boolean; default_prompt: string; ddl: string[]; limits: { rows: { parent: number; child: number }; prompt: number } }
export type SynthStepKind = 'create' | 'generate' | 'parent' | 'child' | 'check' | 'cleanup'
export type SynthStep = Step & { kind: SynthStepKind }
export interface SynthSummary { parent_rows: number; child_rows: number; orphans: number | null; violations: number | null; gen_ms: number | null; generated: boolean }
export interface SynthRequest { profile_name: string; rows_parent: number; rows_child: number; user_prompt: string }

export async function getSynthMeta(): Promise<SynthMeta> {
  return (await api.get<SynthMeta>('/api/nl2sql/synth/meta')).data
}

/** 생성 실행 — SSE(step · done · error). 화면이 끊겨도 서버는 삭제까지 마친다 */
export function runSynth(req: SynthRequest, on: { step: (s: SynthStep) => void; done: (summary: SynthSummary) => void; error: (message: string) => void }): Promise<void> {
  return postSse('/api/nl2sql/synth/run', { ...req }, (type, data) => {
    if (type === 'step') on.step(data as SynthStep)
    else if (type === 'done') on.done(data.summary as SynthSummary)
    else if (type === 'error') on.error(String(data?.message ?? data?.error ?? '생성 실패'))
  })
}
