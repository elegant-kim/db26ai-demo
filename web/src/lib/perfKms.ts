// ⑥ DB성능관리 › 참고-KMS — 받은 자료가 앱의 어디에 쓰이는지(쓰임 ↔ 자료)와 지식 문서.
// 콘텐츠는 저장소 밖 폴더에 있고 서버(app/perf_kms.py)가 읽어 준다 — 연결되지 않은 서버는 지어낸 표본만 보여 준다.
import { api } from './api'
import type { PerfTabId } from './perf'

export type KmsState = 'done' | 'next' | 'plan' | 'later' | 'none'
export type KmsPart = 'use' | 'materials' | 'docs'

export interface KmsUse {
  id: string
  area: PerfTabId
  name: string
  state: Exclude<KmsState, 'none'>
  state_label: string
  /** 그 자료에서 무엇을 가져왔나 */
  how: string
  /** 앱 안의 그 자리로 가는 주소 — 동작하는 것만 */
  link: string
  basis: string
  verified: string
  materials: { id: string; what: string }[]
  docs: string[]
}
export interface KmsMaterial {
  id: string
  name: string
  group: string
  where: string
  /** 자료 자체의 상태 — 바로 씀 · 옛 판 · 최근 자료 … */
  status: string
  basis: string
  note: string
  marks: string[]
  uses: { use: string; what: string }[]
  /** 쓰임이 없는 까닭 */
  unused: string
  state: KmsState
  state_label: string
}
export interface KmsDocMeta { id: string; title: string; kind: string; summary: string; sources: string[]; basis: string; verified: string }
export interface KmsDoc extends KmsDocMeta { success: boolean; content: string; error?: string }
export interface KmsIndex {
  success: boolean
  connected: boolean
  sample: boolean
  reason?: string
  error?: string
  generated?: string
  note?: string
  summary?: {
    materials: number; uses: number; docs: number
    by_state: Record<KmsState, number>
    uses_by_state: Record<string, number>
    groups: Record<string, number>
  }
  uses?: KmsUse[]
  materials?: KmsMaterial[]
  docs?: KmsDocMeta[]
  problems?: string[]
}

export const getKms = (sample: boolean) => api.get<KmsIndex>('/api/perf/kms', { params: sample ? { sample: 1 } : {} }).then((r) => r.data)
export const getKmsDoc = (id: string, sample: boolean) =>
  api.get<KmsDoc>(`/api/perf/kms/doc/${encodeURIComponent(id)}`, { params: sample ? { sample: 1 } : {} }).then((r) => r.data)

type Tone = 'default' | 'primary' | 'positive' | 'negative' | 'warm' | 'info'
export const STATE_TONE: Record<KmsState, Tone> = { done: 'positive', next: 'info', plan: 'primary', later: 'warm', none: 'default' }
export const STATE_ORDER: KmsState[] = ['done', 'next', 'plan', 'later', 'none']
export const STATE_HINT: Record<KmsState, string> = {
  done: '그 쓰임이 앱에서 지금 동작한다',
  next: '구축 다음 단계에서 만든다',
  plan: '그 뒤 단계에서 만든다',
  later: '뒤로 미뤘다(사용자 결정)',
  none: '쓰지 않는다 — 까닭이 적혀 있다',
}
export const verifiedTone = (v: string): Tone => (v === '검증됨' ? 'positive' : v === '옛 자료 기준' ? 'warm' : 'default')
