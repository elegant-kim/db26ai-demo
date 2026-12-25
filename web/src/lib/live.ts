import { api } from './api'

/** ⑦ 라이브 데모 — 메뉴에서 고르는 데모 목록. 정본 app/live.py (2026-12-17, 설계 docs/design/09 3절). */
export type LiveKind = 'docimpact' | 'agent'
export interface LiveDemo { key: string; label: string; kind: LiveKind; space: string | null; note: string | null; sort_order: number; graph?: string }      // graph = 문서 세트의 RDF 그래프 상태(없으면 빈 글)
export interface LiveDemos { success: boolean; demos: LiveDemo[]; ready: boolean; reason?: string }

export const getLiveDemos = () => api.get<LiveDemos>('/api/live/demos', { timeout: 15_000 }).then((r) => r.data)

/** 목록을 읽기 전 · 읽지 못했을 때 — 서버의 기본 목록(app/live.py DEFAULT_DEMOS)과 같은 세 줄. 이름은 DB 에서 온 것으로 바뀐다 */
export const LIVE_FALLBACK: LiveDemo[] = [
  { key: 'docimpact', label: '문서 변경 영향도 분석', kind: 'docimpact', space: 'default', note: '외부 규정 개정에 따른 내규 영향도 분석', sort_order: 10 },
  { key: 'docimpact_own', label: '샘플 자산운용사', kind: 'docimpact', space: 'own', note: '외부 규정 개정에 따른 내규 영향도 분석 — 가상 내규', sort_order: 20 },
  { key: 'agent', label: 'AI Agent', kind: 'agent', space: null, note: 'Select AI Agent — 툴 · 에이전트 · 팀 · RUN_TEAM', sort_order: 90 },
]

/** 문서 변경 영향도 분석의 서브탭 — 순서 · 라벨의 정본. 화면은 pages/live/docimpact */
export const DOCIMPACT_TABS = [
  { id: 'docs', label: '문서 및 테이블 정보' },
  { id: 'impact', label: '문서변경 영향도 (기본)분석' },
  { id: 'compare', label: '문서변경 영향도 (자연어)질의' },
  { id: 'converged', label: '컨버지드 질의' },
] as const
export type DocImpactTabId = (typeof DOCIMPACT_TABS)[number]['id']

/** 화면 맨 위의 요약 두 줄 — 무엇을 보여 주는가, 어떻게 처리하는가. 두 화면의 차이가 드러나게 같은 틀로 적는다(문구는 사용자가 정했다) */
export const DOCIMPACT_SUMMARY = {
  impact: ['외부 규정의 개정 내용을 기준으로 영향을 받는 내규 조항을 찾아, 정비 대상과 조항별 개정안을 제시합니다.',
    '정비 대상은 문서 간 관계를 구성한 RDF 그래프의 추론으로 찾고, 개정안은 그 결과를 바탕으로 규칙과 LLM이 작성합니다.'],
  compare: ['개정 내용에 대한 자연어 질문 하나를 Oracle AI Database 26ai의 세 가지 기능으로 각각 처리해, 찾은 내규 조항과 처리 과정을 비교합니다.',
    'Select AI는 질문을 SQL로 변환해, AI Vector Search는 의미가 가까운 조항을 검색해, RDF Graph는 조항 간 관계를 추론해 관련 조항을 찾습니다.'],
} as const
