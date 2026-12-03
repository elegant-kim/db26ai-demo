// ⑥ DB성능관리 — 서브탭 정본(순서 · 라벨 · 무엇이 들어오나 · 언제 만드나).
// 2026-12-03 0단계: 옛 「AWR 분석」 을 DBA 가 현장에서 쓰는 지식 · 도구 묶음으로 넓힌다. 설계는 docs/design/07.
// 서브탭 순서 = 지원 한 건의 시간 순서(접수 → 수집 → 분석 → 조치 → 보고), 「지식」 은 그 모두가 가리키는 곳.
import {
  ClipboardList, PackageOpen, Activity, ScanSearch, Stethoscope, FileText, Library, type LucideIcon,
} from 'lucide-vue-next'

export type PerfTabId = 'cases' | 'collect' | 'analyze' | 'sql' | 'diagnose' | 'report' | 'knowledge'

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
    id: 'cases', label: '지원 건', icon: ClipboardList, phase: 3,
    desc: '지원 한 건을 열어 두면 올린 자료 · 발견사항 · 기록이 그 건에 쌓입니다.',
    items: [
      { name: '건 목록 · 새 건', desc: '유형(긴급 지원 · Health Check · 사이징 · 이관 검증 · SQL 튜닝 의뢰)이 체크리스트와 보고서 양식을 정한다' },
      { name: '사이트 프로파일', desc: 'DB 버전 · RAC · Exadata 모델 · 라이선스 · 업무 유형 — 다른 서브탭이 이 값으로 내용을 거른다' },
      { name: '진행 기록', desc: '접수 → 체크리스트 → 한 일과 판단 → 보고서. 고객사 이름과 접속 정보는 받지 않고 별칭만 쓴다' },
    ],
  },
  {
    id: 'collect', label: '수집', icon: PackageOpen, phase: 3,
    desc: '무엇을 받아야 하는지 정하고, 받은 것과 아직 없는 것을 한눈에 봅니다.',
    items: [
      { name: '증거 보존 요청문', desc: '도착 전에 고객이 해 둘 일(스냅샷 생성 · AWR 보존 기간 확인 · 재기동 보류)을 복사해 보낼 글로' },
      { name: '수집 키트', desc: '프로파일에 맞춘 수집 스크립트 묶음과 실행 안내 — AWR 수집(csv.zip) · AWR 리포트 · 실행계획' },
      { name: '자료 올리기', desc: '파일을 놓으면 종류를 알아본다(AWR 수집 zip · AWR HTML · 실행계획 텍스트)' },
      { name: '자료 색인', desc: '이 건에서 받은 것과 빈칸 — "Top SQL 은 있는데 계획이 없다" 가 다음 요청이 된다' },
    ],
  },
  {
    id: 'analyze', label: '시스템 분석', icon: Activity, phase: 0,
    desc: 'AWR 로 시스템 전체를 봅니다 — 지금은 AWR HTML 리포트 한 건을 LLM 이 읽어 8개 보고서 · 카테고리 점수 · 액션아이템으로 정리합니다.',
    items: [
      { name: '개요 · 부하 · 대기', desc: '구간 · 인스턴스 · 파라미터, Load Profile 시계열과 AAS 대 코어 수, 대기 클래스와 Top 이벤트의 흐름' },
      { name: 'Top SQL · 메모리 · ASH', desc: '기준별 Top SQL 과 추이, SGA · PGA Advisory, 시간대별 대기 클래스와 SQL × 이벤트' },
      { name: 'Exadata', desc: '셀 CPU · 디스크 · 지연, Smart I/O(스토리지 인덱스 · 플래시 캐시 · 오프로드), 셀 간 편차' },
      { name: '비교', desc: '두 구간(장애 대 평시, 이관 전 대 후)의 지표별 증감과 새로 나타난 SQL · 이벤트' },
      { name: '판정은 규칙, 설명은 LLM', desc: '기준값을 데이터로 둔 규칙이 발견사항을 만들고, 발견사항마다 지표 사전 · 진단 플로우 · 보고서로 이어진다' },
    ],
  },
  {
    id: 'sql', label: 'SQL 튜닝', icon: ScanSearch, phase: 5,
    desc: '느린 SQL 한 건을 받아 원인을 찾고, 고친 뒤 전후를 근거로 남깁니다.',
    items: [
      { name: '대상 찾기', desc: 'Top SQL 여러 기준에 겹쳐 나오는 SQL, 건당 수행시간이 긴 SQL, 실행 횟수가 과한 SQL 을 구분' },
      { name: '실행계획 분석', desc: 'DISPLAY_CURSOR(ALLSTATS LAST) 출력을 붙여 넣으면 트리로 다시 그리고, 시간을 가장 많이 쓴 줄과 예상 · 실제 건수가 어긋난 줄을 표시' },
      { name: '전후 비교', desc: '고치기 전과 후의 계획을 나란히 — 수행시간 · 버퍼 · 줄별 변화' },
      { name: '패턴 사전', desc: '접근 경로 · 조인 방식 · SQL 작성 패턴 · 통계 · 바인드 · 병렬 · 파티션. 예제는 데모 DB 에서 바로 실행해 계획을 본다' },
      { name: '튜닝 기록', desc: 'SQL 한 건마다 원본 · 원인 · 조치 · 전후 수치 — 보고서와 사례의 재료' },
    ],
  },
  {
    id: 'diagnose', label: '진단·조치', icon: Stethoscope, phase: 4,
    desc: '증상에서 출발해 무엇을 확인하고 어떻게 조치할지 따라갑니다.',
    items: [
      { name: '증상별 진단 플로우', desc: '확인할 것 → 쿼리 → 결과 해석 → 다음 갈래. 프로파일로 갈래를 거른다(RAC 가 아니면 gc 갈래를 숨김)' },
      { name: '스크립트 라이브러리', desc: 'AWR 영역별 조회 스크립트에 버전 · 라이선스 · 권한 · 실행 안전도 · 검증 여부를 붙여서' },
      { name: '긴급 조치 Runbook', desc: '목적 · 전제 · 명령 · 위험도 · 원복 · 고객 승인. 완화와 원인 조사를 구분한다' },
    ],
  },
  {
    id: 'report', label: '보고서', icon: FileText, phase: 3,
    desc: '분석에서 담아 둔 발견사항을 권고 표와 보고서로 묶습니다.',
    items: [
      { name: '발견사항 모음 → 권고 표', desc: '구분 · 내용 · 중요도 · 영향도' },
      { name: '유형별 초안', desc: '긴급 중간 보고 · 최종 보고 · Health Check 결과서 · SQL 튜닝 결과서' },
      { name: '출력', desc: '마크다운(고쳐 쓰는 원본)과 HTML(표 · 차트가 든 파일 하나). 나가는 문서에서는 호스트 · DB · 스키마 이름을 별칭으로 바꾼다' },
    ],
  },
  {
    id: 'knowledge', label: '지식', icon: Library, phase: 2,
    desc: '분석 화면의 지표 · 이벤트 · 파라미터가 가리키는 설명과 근거입니다. DB 가 꺼져 있어도 읽을 수 있게 파일에서 읽습니다.',
    items: [
      { name: '지표 사전', desc: 'AWR 항목마다 뜻 · 계산식 · 출처 뷰 · 판단 기준 · 조회 쿼리, 그리고 데모 DB 에서 바로 실행' },
      { name: '대기 이벤트 · 파라미터 · 버전', desc: '일반 · RAC · Exadata 대기 이벤트, 옵티마이저와 스마트 스캔에 영향을 주는 파라미터, 버전별 변경' },
      { name: '사례', desc: '비식별한 지원 사례 — 증상 · 수집한 것 · 원인 · 조치' },
      { name: '지식에 묻기', desc: '지식 문서 · Runbook · 사례를 색인해 답하고 근거 문서를 같이 보여 준다' },
    ],
  },
]

export const PERF_TAB_IDS = PERF_TABS.map((t) => t.id)
/** 지금 쓸 수 있는 서브탭이 「시스템 분석」 하나라 기본으로 연다 — 「지원 건」 이 생기면(3단계) 그쪽으로 바꾼다 */
export const PERF_DEFAULT_TAB: PerfTabId = 'analyze'
export const perfTab = (id: PerfTabId): PerfTabDef => PERF_TABS.find((t) => t.id === id)!
