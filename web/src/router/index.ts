import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { LIVE_FALLBACK } from '@/lib/live'
import { MENUS, homePath } from '@/lib/menu'
import { PERF_OLD_TABS } from '@/lib/perf'

// 페이지는 lazy — 탭별 chunk.
const routes: RouteRecordRaw[] = [
  { path: '/', redirect: () => homePath() },
  { path: '/nl2sql', component: () => import('@/pages/Nl2sql.vue'), meta: { menu: 'nl2sql' } },
  { path: '/vector', component: () => import('@/pages/Vector.vue'), meta: { menu: 'vector' } },
  { path: '/duality', component: () => import('@/pages/Duality.vue'), meta: { menu: 'duality' } },
  { path: '/graph', component: () => import('@/pages/Graph.vue'), meta: { menu: 'graph' } },
  { path: '/productivity', component: () => import('@/pages/Productivity.vue'), meta: { menu: 'productivity' } },
  { path: '/perf', component: () => import('@/pages/Perf.vue'), meta: { menu: 'perf' } },
  // 2026-12-03: 「AWR 분석」 → 「DB성능관리」. 옛 주소(북마크 · 문서 · `?load=`)는 「1.분석」 의 LLM 리포트 분석으로 보낸다
  { path: '/awr', redirect: (to) => ({ path: '/perf', query: { ...to.query, sub: 'analyze', input: 'html' } }) },
  { path: '/live', component: () => import('@/pages/Live.vue'), meta: { menu: 'live' } },
  // 2026-12-17: 「AI Agent」 는 「라이브 데모」 의 한 항목이 됐다 — 옛 주소(북마크 · 문서 · `?sub=run`)를 그쪽으로 보낸다
  { path: '/agent', redirect: (to) => ({ path: '/live', query: { ...to.query, demo: 'agent' } }) },
  { path: '/manual', component: () => import('@/pages/Manual.vue'), meta: { menu: 'manual' } },
  // 디자인 토대 검증 화면 (5-0). 메뉴에는 없다 — URL 로만 진입.
  { path: '/styleguide', component: () => import('@/pages/Styleguide.vue') },
  { path: '/:pathMatch(.*)*', redirect: () => homePath() },
]

const router = createRouter({ history: createWebHistory(), routes })

// 2026-11-30: Property Graph 의 「현황」·「변경 이력」 은 생산성 › OCI 환경 모니터링으로 옮겼다 — 옛 링크(기능 지도·문서·북마크)를 그쪽으로 보낸다
// 2026-12-17: 「Property Graph」 → 「Graph」 = [Property Graph | RDF]. 옛 서브탭은 Property Graph 의 안쪽 나눔(part)이 됐다 —
// 옛 주소(`?sub=explore|ask|pgq`, 더 옛 `manage|compare|pattern|viz`)를 새 자리로. `&run=1` · `&view=` · `&source=` · `&focus=` 는 그대로 넘긴다
const GRAPH_OLD_SUBS: Record<string, string> = { explore: 'explore', ask: 'ask', pgq: 'pgq', manage: 'define', compare: 'pgq', pattern: 'explore', viz: 'explore' }

router.beforeEach((to) => {
  const sub = to.query.sub
  if (to.path === '/graph' && (sub === 'status' || sub === 'history')) {
    const { sub: _old, ...rest } = to.query
    return { path: '/productivity', query: { ...rest, sub: 'oci', part: sub } }
  }
  if (to.path === '/graph' && typeof sub === 'string' && GRAPH_OLD_SUBS[sub]) return { path: '/graph', query: { ...to.query, sub: 'pg', data: 'oci', part: GRAPH_OLD_SUBS[sub] } }
  // 2026-12-25: Property Graph 의 기본 데이터는 예제(SNS)다 — OCI 환경에만 있는 값(출처 · 노드 · 보기 · 질문)을 든 주소는 그쪽으로
  if (to.path === '/graph' && sub === 'pg' && !to.query.data && (to.query.source || to.query.focus || to.query.view || to.query.part === 'ask'))
    return { path: '/graph', query: { ...to.query, data: 'oci' } }
  // 2026-12-24: 라이브 데모의 「문서 › RDF 그래프」 는 Graph › RDF 의 「문서 온톨로지」 가 됐다
  if (to.path === '/live' && sub === 'docs' && to.query.part === 'graph')
    return { path: '/graph', query: { sub: 'rdf', part: 'define', set: LIVE_FALLBACK.find((d) => d.key === to.query.demo)?.space ?? 'own' } }
  // 2026-12-04: DB성능관리 서브탭을 6개로 재편 — 옛 서브탭 주소(지원 건 · 진단·조치 · 지식)를 새 자리로
  if (to.path === '/perf' && typeof sub === 'string' && PERF_OLD_TABS[sub]) return { path: '/perf', query: { ...to.query, sub: PERF_OLD_TABS[sub] } }
})

router.afterEach((to) => {
  const m = MENUS.find((x) => x.id === to.meta.menu)
  document.title = m ? `${m.title} · Oracle AI Database 26ai 데모` : 'Oracle AI Database 26ai 데모'
})

export default router
