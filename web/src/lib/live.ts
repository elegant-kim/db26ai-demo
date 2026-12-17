import { api } from './api'

/** ⑦ 라이브 데모 — 메뉴에서 고르는 데모 목록. 정본 app/live.py (2026-12-17, 설계 docs/design/09 3절). */
export type LiveKind = 'docimpact' | 'agent'
export interface LiveDemo { key: string; label: string; kind: LiveKind; space: string | null; note: string | null; sort_order: number }
export interface LiveDemos { success: boolean; demos: LiveDemo[]; ready: boolean; reason?: string }

export const getLiveDemos = () => api.get<LiveDemos>('/api/live/demos', { timeout: 15_000 }).then((r) => r.data)

/** 목록을 읽기 전 · 읽지 못했을 때 — 서버의 기본 목록(app/live.py DEFAULT_DEMOS)과 같은 두 줄. 이름은 DB 에서 온 것으로 바뀐다 */
export const LIVE_FALLBACK: LiveDemo[] = [
  { key: 'docimpact', label: '문서 영향분석', kind: 'docimpact', space: 'default', note: '외부 규범이 바뀌면 영향 받는 내부 조항을 찾고 고칠 방향을 안내한다', sort_order: 10 },
  { key: 'agent', label: 'AI Agent', kind: 'agent', space: null, note: 'Select AI Agent — 툴 · 에이전트 · 팀 · RUN_TEAM', sort_order: 90 },
]

/** 문서 영향분석의 서브탭 — 순서 · 라벨 · 들어올 내용의 정본(만들기 전의 자리 표시에도 쓴다) */
export const DOCIMPACT_TABS = [
  { id: 'impact', label: '영향 분석', phase: 4,
    items: [
      { name: '바뀐 조항', desc: '외부 문서의 앞 판과 뒤 판을 조항 단위로 견줘 신설 · 변경 · 삭제를 가른다' },
      { name: '영향 받는 내부 조항', desc: '바뀐 조항에 직접 · 간접으로 근거한 내부 조항을 문서별로 묶어, 이어진 경로와 근거 문장과 함께 보인다' },
      { name: '개정 안내', desc: '영향 조항마다 현행 · 개정안 · 사유 · 근거가 된 외부 조항. 사람이 확인할 초안이다' },
    ] },
  { id: 'compare', label: '세 방식 비교', phase: 4,
    items: [
      { name: '자연어 처리만', desc: 'LLM 에게 바뀐 조항과 내부 문서의 목차만 주고 영향 받을 곳을 고르게 한다 (Select AI)' },
      { name: '벡터 검색 포함', desc: '바뀐 조항과 글이 비슷한 내부 조항을 찾아 LLM 에게 근거로 준다 (AI Vector Search)' },
      { name: '온톨로지 함께', desc: 'RDF 에서 관계를 따라가 직접 · 간접으로 이어진 조항을 찾고, 벡터 검색 결과와 합친다 (RDF Graph 추론)' },
      { name: '같이 보이는 것', desc: '칸마다 찾은 조항 · 근거 · 걸린 시간 · 실행한 문장, 정답표가 있으면 맞힌 것 · 놓친 것' },
    ] },
  { id: 'docs', label: '문서', phase: 3,
    items: [
      { name: '문서 목록 · 올리기', desc: '외부 · 내부 문서의 종류 · 판 · 조항 수. PDF 를 올리면 조항으로 나누고 관계를 뽑는다. 올린 문서는 Vector Search 에도 보인다' },
      { name: '조항과 관계', desc: '문서 하나의 조항과 뽑힌 관계 — 근거 문장 · 신뢰도 · 끄기' },
      { name: 'RDF 반영', desc: '조항과 관계를 RDF 그래프에 넣고 추론을 다시 만든다. Graph › RDF 에서 따로 볼 수 있다' },
    ] },
] as const
export type DocImpactTabId = (typeof DOCIMPACT_TABS)[number]['id']
