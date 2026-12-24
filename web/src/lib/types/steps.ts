import type { Cell } from '../normalize'

/** 시뮬레이션·파이프라인의 한 단계 — 백엔드 steps[] 원소 (productivity·duality ETag 공통) */
export interface Step {
  description: string
  sql?: string | null
  success: boolean
  /** duality ETag 시뮬레이션만 — 단계에서 손에 쥔 ETag */
  etag?: string | null
  /** 실행한 세션(A · B · C · 조회). 없으면 준비 · 정리 단계 */
  session?: string | null
  /** ok · fail · wait(막혀서 기다리는 중). 없으면 success 로 정한다 */
  state?: 'ok' | 'fail' | 'wait' | null
  elapsed_ms?: number | null
  binds?: Record<string, unknown> | null
  /** DB 가 돌려준 오류 원문(거부된 단계) */
  error?: string | null
  /** 그 단계에서 조회한 결과 — 결과 표가 그대로 받는다 */
  result?: { columns: string[]; rows: Record<string, Cell>[]; error?: string } | null
}
