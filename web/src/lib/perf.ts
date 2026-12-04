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
      { name: '수집 스크립트 내려받기', desc: '안내문에 첨부하는 스크립트(AWR · 자원 로그)를 여기서 받는다 — 스크립트는 저장소 밖 콘텐츠 폴더에 두고 「참고-KMS」 와 같이 연결한다' },
      { name: '받은 것 점검표', desc: '「1.분석」 에 넣은 자료를 요청 목록과 맞춰 본다 — 무엇이 왔고 무엇이 빠졌나(자원 로그 · EXAchk 읽기가 붙은 뒤)' },
    ],
  },
  {
    id: 'analyze', label: '1.분석', icon: Activity, phase: 0,
    desc: '받은 자료를 넣으면 시간 흐름으로 풀어 봅니다 — AWR 리포트 여러 장(스냅샷마다 한 장) 또는 AWR 수집 결과(csv.zip). 종류는 알아서 구분하고, LLM 을 거치지 않습니다.',
    items: [
      { name: '서버 자원 로그 · EXAchk 결과 읽기', desc: 'AWR 과 같이 넣으면 같은 화면에 「OS 자원」 · 「EXAchk」 가 붙는다 — 정기 점검의 나머지 두 기둥' },
      { name: 'Exadata', desc: 'AWR 리포트의 Exadata 섹션 — 셀 · 디스크 I/O, 스마트 스캔 · 스토리지 인덱스 · 플래시 캐시 활용' },
      { name: '두 구간 비교', desc: '문제 구간 대 정상 구간 — 지표별 증감과 새로 나타난 SQL · 대기 이벤트(급한 AWR 분석의 핵심)' },
      { name: '외부 프로그램 결과 가져오기', desc: '사내 PC 에서 도는 분석 프로그램이 뽑은 CSV 를 받아 같은 화면 · 같은 진단결과 · 같은 보고서로 잇는다. 그 프로그램이 읽는 옛 버전 AWR · Statspack · ExaWatcher · OSWatcher 까지 받게 된다 — CSV 한 벌을 보고 만든다' },
    ],
  },
  {
    id: 'findings', label: '2.진단결과', icon: Stethoscope, phase: 3,
    desc: '규칙이 찾은 것을 보고 채택 · 기각을 정합니다. 판단은 사람이 합니다.',
    items: [
      { name: '규칙이 찾은 것', desc: '항목마다 무엇이 · 얼마나 · 어느 구간에서(근거) + 기준값과 그 출처 · 기준 버전 · 검증 상태. 채택 · 기각 · 직접 추가' },
      { name: '정기 점검은 전부, 급한 분석은 좁혀서', desc: '정기 점검은 모든 규칙을 돌려 양호 · 주의 · 문제를 다 보여 주고, 급한 분석은 시간 구성 → 대기 → Top SQL 순으로 원인을 좁힌다' },
      { name: 'EXAchk 항목 고르기', desc: '실패 · 경고 항목 중 보고서에 올릴 것을 고르고 중요도와 "서비스 중에 조치할 수 있나" 를 붙인다' },
      { name: '자료가 없으면 판정하지 않는다', desc: '규칙마다 필요한 자료를 적어 둔다 — 없으면 "자료가 없어 판정하지 못함" 으로 남긴다(양호로 치지 않는다)' },
    ],
  },
  {
    id: 'report', label: '3.보고서', icon: FileText, phase: 4,
    desc: '채택한 진단결과와 관련 차트로 보고서 초안을 만듭니다.',
    items: [
      { name: '정기 점검 결과서', desc: '점검 개요 → 시스템 자원 사용 현황 → DB 관점 사용 현황 → 구성 점검(EXAchk) → 진단결과 정리와 권고' },
      { name: '급한 분석 보고', desc: '요약 → 자원 → 그 시간대 Top SQL · 대기 → 원인 → 권고' },
      { name: '내보내기', desc: 'HTML(표 · 차트가 든 파일 하나)과 Markdown(고쳐 쓰는 원본). 호스트 · DB 이름을 별칭으로 바꾸는 설정' },
      { name: '문장 다듬기(선택)', desc: 'LLM 에는 채택한 진단결과의 글만 보낸다 — 고객 파일 원문과 수치 표는 보내지 않는다' },
    ],
  },
  {
    id: 'kms', label: '참고-KMS', icon: Library, phase: 0,
    desc: '진단 · 분석 · 튜닝에 쓰는 지식 라이브러리입니다. 개념 · 절차 · SQL · 스크립트 · 체크리스트 · 사전 · 용어를 주제별로 찾아 씁니다. 네트워크와 DB 없이도 열립니다.',
    items: [
      { name: '주제별 항목', desc: '진단 방법 · AWR · 대기 이벤트 · SQL 튜닝 · 인스턴스 · 저장 공간 · RAC · Exadata · OS · 운영 점검' },
      { name: '찾기', desc: '이벤트 이름 · 뷰 · ORA 번호 · 낱말로 본문까지' },
      { name: '용어집', desc: '용어의 뜻과 자세한 항목으로 가는 길. 항목을 읽을 때 그 글에 나오는 용어의 뜻이 아래에 붙는다' },
      { name: '쓰고 고치기', desc: '이 Mac 에서 연 라이브러리는 앱에서 항목 · 용어를 쓰고 고친다 — 빠른 추가(붙여 넣고 초안으로) · 미리보기 · SQL 구문 검사. 고치기 전의 글은 지난판으로 남는다' },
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

/** 옛 서브탭 주소(2026-12-03 의 7개) → 새 서브탭 */
export const PERF_OLD_TABS: Record<string, PerfTabId> = { cases: 'collect', diagnose: 'findings', knowledge: 'kms' }
