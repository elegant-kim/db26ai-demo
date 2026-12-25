/** 매뉴얼 › 시연 전 점검 — `/api/selfcheck` 의 타입과 호출. 항목 · 판정의 정본은 서버(app/selfcheck.py). */
import { api } from '@/lib/api'

export type CheckStatus = 'ok' | 'warn' | 'fail' | 'skip'
export interface CheckItem { id: string; label: string; status: CheckStatus; value: string; detail: string; link: string; elapsed_ms: number }
export interface CheckGroup { id: string; label: string; items: CheckItem[] }
export interface SelfCheck {
  success: boolean
  deep: boolean
  checked_at: string
  elapsed_ms: number
  summary: Record<CheckStatus, number>
  groups: CheckGroup[]
}

export const STATUS_LABEL: Record<CheckStatus, string> = { fail: '문제', warn: '주의', ok: '정상', skip: '건너뜀' }
export const STATUS_COLOR: Record<CheckStatus, string> = {
  fail: 'var(--accent-negative)', warn: 'var(--accent-warm)', ok: 'var(--accent-positive)', skip: 'var(--text-muted)',
}

export async function fetchSelfCheck(deep: boolean): Promise<SelfCheck> {
  const r = await api.get<SelfCheck>('/api/selfcheck', { params: { deep: deep ? 1 : 0 } })
  return r.data
}
