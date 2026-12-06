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
  /** 페이지 머리글 아래 한 줄 */
  desc: string
  /** 만드는 단계(설계서 07 §5). 0 = 이미 쓸 수 있다 */
  phase: number
  /** 이 서브탭에 들어올 것 — 아직 없는 서브탭은 이 목록을 화면에 그대로 보여 준다 */
  items: PerfPlanItem[]
}

export const PERF_TABS: PerfTabDef[] = [
  {
    id: 'collect', label: '0.수집-가이드', icon: PackageOpen, phase: 0,
    desc: '무엇을 받아야 하는지 — 정기 점검과 급한 AWR 분석은 받는 것이 다릅니다. 요청 목록과 그대로 보낼 안내문이 있습니다.',
    items: [
      { name: '받은 것 점검표', desc: '「1.분석」 에 넣은 자료를 요청 목록과 맞춰 본다 — 무엇이 왔고 무엇이 빠졌나' },
    ],
  },
  {
    id: 'analyze', label: '1.분석', icon: Activity, phase: 0,
    desc: '받은 자료를 넣으면 시간 흐름으로 풀어 봅니다 — AWR 리포트 여러 장(Exadata 면 스마트 스캔 · 셀까지) · 서버 자원 로그(sar.sh) · EXAchk 결과를 같이 넣으면 정기 점검 한 벌이 한 화면에 모입니다(AWR 수집 결과 csv.zip 은 따로). 급한 AWR 분석은 문제 구간과 정상 구간을 「두 구간 비교」 로 나란히 봅니다. 종류는 알아서 구분하고, LLM 을 거치지 않습니다.',
    items: [
      { name: '외부 프로그램 결과 가져오기', desc: '사내 PC 에서 도는 분석 프로그램이 뽑은 CSV 를 받아 같은 화면 · 같은 진단결과 · 같은 보고서로 잇는다. 그 프로그램이 읽는 옛 버전 AWR · Statspack · ExaWatcher · OSWatcher 까지 받게 된다 — CSV 한 벌을 보고 만든다' },
    ],
  },
  {
    id: 'findings', label: '2.진단결과', icon: Stethoscope, phase: 0,
    desc: '1.분석에 넣은 자료를 규칙이 판정한 것입니다 — 근거와 기준(출처 · 검증 상태)을 보고 채택 · 기각을 정하고, 규칙이 못 본 것은 직접 더합니다. 판단은 사람이 합니다. 기준은 「참고-KMS › 판정 기준」 에서 보고 고칩니다.',
    items: [
      { name: '다른 사이트 자료로 기준 맞추기', desc: '지금 기준은 Oracle 문서와 일반 지식에 한 사이트의 자료를 맞춰 본 것이다 — 다른 사이트의 정기 점검 한 벌을 받으면 다시 맞춘다' },
    ],
  },
  {
    id: 'report', label: '3.보고서', icon: FileText, phase: 0,
    desc: '2.진단결과에서 채택한 것과 절마다 정해 둔 차트로 보고서 초안을 만듭니다 — 정기 점검 결과서 · 급한 분석 보고. HTML(인쇄하면 PDF) · Markdown 으로 내고, DB · 서버 이름은 별칭으로 바꿉니다. LLM 을 거치지 않습니다.',
    items: [
      { name: '문장 다듬기(선택)', desc: 'LLM 에는 채택한 진단결과의 글만, 별칭으로 바꾼 뒤 보낸다 — 숫자 · 판정 · 고객 파일 원문은 보내지 않는다' },
      { name: '고객사 양식', desc: '표지 · 머리글 · 로고를 고객사 양식에 맞춘다 — 지금은 틀이 하나다' },
      { name: 'Word · PowerPoint 로 내기', desc: '지금은 HTML 을 인쇄해 PDF 로, 고쳐 쓸 것은 Markdown(+ 차트 SVG)으로 낸다' },
      { name: '외부 프로그램 결과로 만든 보고서', desc: '사내 분석 프로그램의 CSV 를 1.분석에서 받게 되면 같은 틀 · 같은 진단결과로 보고서를 만든다' },
    ],
  },
  {
    id: 'kms', label: '참고-KMS', icon: Library, phase: 0,
    desc: '진단 · 분석 · 튜닝에 쓰는 지식 라이브러리입니다. 개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어를 주제별로 찾아 쓰고, 2.진단결과가 쓰는 판정 기준도 여기 있습니다. 네트워크와 DB 없이도 열립니다.',
    items: [
      { name: '주제별 항목', desc: '진단 방법 · AWR · 대기 이벤트 · SQL 튜닝 · 인스턴스 · 저장 공간 · RAC · Exadata · OS · 운영 점검' },
      { name: '찾기', desc: '이벤트 이름 · 뷰 · ORA 번호 · 낱말로 본문까지' },
      { name: '용어집', desc: '용어의 뜻과 자세한 항목으로 가는 길. 항목을 읽을 때 그 글에 나오는 용어의 뜻이 아래에 붙는다' },
      { name: '쓰고 고치기', desc: '이 Mac 에서 연 라이브러리는 앱에서 항목 · 용어를 쓰고 고친다 — 빠른 추가(붙여 넣고 초안으로) · 미리보기 · SQL 구문 검사. 고치기 전의 글은 지난판으로 남는다' },
      { name: '판정 기준', desc: '2.진단결과의 규칙이 쓰는 선 — 규칙마다 선 · 출처 · 어디서 온 기준 · 검증 상태. 받은 자료에서 온 선과 같이 볼 항목 · 권고를 이 Mac 에서 고치면 코드의 기본 대신 그것으로 판정한다' },
    ],
  },
  {
    id: 'sql', label: 'SQL튜닝', icon: ScanSearch, phase: 6,
    desc: '느린 SQL 한 건을 받아 원인을 찾고, 고친 뒤 전후를 근거로 남깁니다. 정기 점검과 AWR 분석이 끝난 뒤 만듭니다.',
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
