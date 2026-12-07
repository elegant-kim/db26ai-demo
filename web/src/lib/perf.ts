// ⑥ DB성능관리 — 서브탭 정본(순서 · 라벨 · 무엇이 들어오나 · 언제 만드나). 설계는 docs/design/07.
// 2026-12-04 재편: 하는 일은 둘이다 — **정기 점검(Health Check)** 과 **급한 AWR 분석**. (SQL 튜닝은 그 뒤.)
// 서브탭 번호 = 일의 순서: 0.수집-가이드 → 1.분석 → 2.진단결과 → 3.보고서. 「참고-KMS」 는 그 모두가 가리키는 기준 · 지식.
// 옛 7개(지원 건 · 수집 · 시스템 분석 · SQL 튜닝 · 진단·조치 · 보고서 · 지식)의 주소는 라우터가 새 서브탭으로 넘긴다.
import {
  PackageOpen, Activity, ScanSearch, Stethoscope, FileText, Library, type LucideIcon,
} from 'lucide-vue-next'

export type PerfTabId = 'collect' | 'analyze' | 'findings' | 'report' | 'kms' | 'sql'

export interface PerfPlanItem { name: string; desc: string }
export interface PerfTabDef {
  id: PerfTabId
  label: string
  icon: LucideIcon
  /** 페이지 머리글 아래 한 줄 — 짧게(2026-12-07: 설명은 사용 설명서로) */
  desc: string
  /** 만드는 단계(설계서 07 §5). 0 = 이미 쓸 수 있다 */
  phase: number
  /** 아직 없는 서브탭에 들어올 것 — 그 서브탭 자리에 그대로 보여 준다(만든 서브탭의 다음 일은 설계서 07 과 사용 설명서 ⑤ 「앞으로 무엇이 더해지나요」) */
  items?: PerfPlanItem[]
}

export const PERF_TABS: PerfTabDef[] = [
  {
    id: 'collect', label: '0.수집-가이드', icon: PackageOpen, phase: 0,
    desc: '고객에게 받을 자료 목록과 그대로 보낼 안내문 — 일의 종류마다 다릅니다.',
  },
  {
    id: 'analyze', label: '1.분석', icon: Activity, phase: 0,
    desc: '받은 자료를 넣어 시간 흐름으로 봅니다. LLM 을 거치지 않습니다.',
  },
  {
    id: 'findings', label: '2.진단결과', icon: Stethoscope, phase: 0,
    desc: '규칙이 판정한 것을 보고 보고서에 넣을 것을 고릅니다 — 판단은 사람이 합니다.',
  },
  {
    id: 'report', label: '3.보고서', icon: FileText, phase: 0,
    desc: '채택한 진단결과로 보고서 초안을 만듭니다 — HTML · Markdown, 이름은 별칭으로.',
  },
  {
    id: 'kms', label: '참고-KMS', icon: Library, phase: 0,
    desc: '진단 · 분석 · 튜닝에 쓰는 지식 라이브러리와 판정 기준 — 네트워크 없이도 열립니다.',
  },
  {
    id: 'sql', label: 'SQL튜닝', icon: ScanSearch, phase: 6,
    desc: '느린 SQL 한 건의 원인을 찾고 고친 전후를 남깁니다 — 아직 준비 중입니다.',
    items: [
      { name: '실행계획 분석', desc: 'DISPLAY_CURSOR(ALLSTATS LAST) 출력을 붙여 넣으면 트리로 다시 그리고, 시간을 가장 많이 쓴 줄과 예상 · 실제 건수가 어긋난 줄을 표시' },
      { name: '전후 비교', desc: '고치기 전과 후의 계획을 나란히 — 수행시간 · 버퍼 · 줄별 변화' },
      { name: '패턴 사전', desc: '접근 경로 · 조인 방식 · SQL 작성 패턴 · 통계 · 바인드 · 병렬 · 파티션' },
    ],
  },
]

export const PERF_TAB_IDS = PERF_TABS.map((t) => t.id)
/** 지금 쓸 수 있는 서브탭이 「1.분석」 이라 기본으로 연다 */
export const PERF_DEFAULT_TAB: PerfTabId = 'analyze'
export const perfTab = (id: PerfTabId): PerfTabDef => PERF_TABS.find((t) => t.id === id)!

/**
 * 페이지 머리의 「사용 설명서」 단추가 여는 곳(2026-12-06) — `문서 key#제목 앵커`. 문서 key 는 app/routes.py 의 _GUIDE_WHITELIST,
 * 앵커는 그 문서의 제목(lib/guideDoc.ts 의 slugify — GitHub 과 같은 규칙). `서브탭/값` 은 그 화면의 안쪽 나눔(kind · screen · part)이 그 값일 때.
 * tests/test_guide_docs.py 가 문서와 제목이 있는지 본다 — 설명서의 제목을 고치면 여기도.
 */
export const PERF_HELP: Record<string, string> = {
  collect: 'perf-hc#1단계--자료-요청하기',
  'collect/awr': 'perf-urgent#1단계--자료-요청하기',
  analyze: 'perf-start',
  'analyze/compare': 'perf-urgent#2단계--넣고-두-구간-비교-보기',
  findings: 'perf-hc#4단계--진단결과-정하기',
  'findings/narrow': 'perf-urgent#4단계--두-구간-좁히기',
  report: 'perf-hc#5단계--결과서-만들기',
  kms: 'perf-kms',
  'kms/criteria': 'perf-kms#4-판정-기준--진단결과의-선',
  sql: 'perf-faq#sql튜닝-은-언제-되나요',
}
const HELP_BY: Partial<Record<PerfTabId, string>> = { collect: 'kind', analyze: 'screen', findings: 'part', kms: 'part' }
export function perfHelp(sub: PerfTabId, query: Record<string, unknown>): { doc: string; anchor: string } {
  const by = HELP_BY[sub]
  const v = by ? query[by] : undefined
  const hit = (typeof v === 'string' && PERF_HELP[`${sub}/${v}`]) || PERF_HELP[sub] || 'perf-start'
  const [doc, anchor = ''] = hit.split('#')
  return { doc, anchor }
}

/** 옛 서브탭 주소(2026-12-03 의 7개) → 새 서브탭 */
export const PERF_OLD_TABS: Record<string, PerfTabId> = { cases: 'collect', diagnose: 'findings', knowledge: 'kms' }
