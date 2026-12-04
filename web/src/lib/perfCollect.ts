// ⑥ DB성능관리 › 0.수집-가이드 — 무엇을 받아야 하나(요청 목록)와 보내는 안내문. 일의 종류마다 받는 것이 다르다.
// 여기 글은 이 저장소에서 쓴 일반 절차다 — 고객 이름 · 접속 정보 · 수집 스크립트 원본은 넣지 않는다(docs/design/07 §4).
// `reads`: 「1.분석」 이 지금 읽는가 — yes(읽는다) · next(다음 단계에서 읽는다) · ext(외부 분석 프로그램의 결과로 받을 예정) · no(사람이 본다)

export type CollectKind = 'hc' | 'awr'
export type Reads = 'yes' | 'next' | 'ext' | 'no'

export interface CollectItem {
  name: string
  /** 무엇을 · 어떤 모양으로 */
  what: string
  /** 왜 필요한가 — 이것이 없으면 못 보는 것 */
  why: string
  reads: Reads
  /** 꼭 받아야 하나 */
  must: boolean
}
export interface CollectRule { title: string; desc: string }
export interface CollectDef {
  id: CollectKind
  label: string
  hint: string
  /** 이 일을 한 문장으로 */
  summary: string
  items: CollectItem[]
  /** 그대로 복사해 보내는 글 — 〈 〉 안만 고친다 */
  letter: string
}

export const READS_LABEL: Record<Reads, { label: string; tone: 'positive' | 'info' | 'default' | 'warm' }> = {
  yes: { label: '1.분석이 읽음', tone: 'positive' },
  next: { label: '다음 단계에서 읽음', tone: 'info' },
  ext: { label: '외부 프로그램 결과로', tone: 'warm' },
  no: { label: '사람이 봄', tone: 'default' },
}

export const COLLECTS: CollectDef[] = [
  {
    id: 'hc', label: '정기 점검', hint: 'Health Check — 자원 로그 · 구성 점검 결과 · AWR 세 가지',
    summary: '계획해서 하는 점검입니다. 서버 자원 로그는 미리 걸어 두어야 쌓이므로, 점검 기간이 시작되기 전에 요청합니다.',
    items: [
      { name: 'AWR 리포트', must: true, reads: 'yes',
        what: 'HTML 형식. 스냅샷 구간마다 · 인스턴스마다 한 장씩. 피크 시간대를 포함한 기간 전체(예: 업무일 2~3일)',
        why: 'DB 관점의 부하 · 대기 · Top SQL 의 시간 흐름. 여러 스냅샷을 한 장으로 합치면 피크가 평균에 묻힌다' },
      { name: '서버 자원 로그', must: true, reads: 'next',
        what: 'sar 기반 수집 스크립트의 로그(.log) — DB 서버와 스토리지 서버의 CPU · 메모리 · I/O · 네트워크. 점검 기간 내내 돌려 둔다',
        why: 'AWR 에는 호스트 CPU 평균만 있다. 서버별 · 분 단위 자원 사용과 스토리지 서버 쪽은 이 로그에만 있다' },
      { name: 'ExaWatcher · OSWatcher 로그', must: false, reads: 'ext',
        what: '자원 로그를 따로 걸지 못한 곳의 대안. Top · Vmstat · Iostat · Meminfo · Mpstat · Netstat 모듈의 .dat(.bz2 · .gz) 파일을 폴더째',
        why: 'Exadata 는 ExaWatcher 가 기본으로 돌고 있어, 사전 작업 없이 지난 기간의 자원 사용을 받을 수 있다' },
      { name: 'EXAchk 결과', must: true, reads: 'next',
        what: 'Exadata 만. 최신 버전의 점검 도구로 돌린 결과 zip 을 그대로',
        why: '구성 · 설정이 권고와 다른 항목(실패 · 경고). 이 중 보고서에 올릴 것을 고른다' },
      { name: '장비 구성', must: false, reads: 'no',
        what: '모델 · 노드 수 · 스토리지 서버 수. 대부분 AWR 과 EXAchk 결과에서 읽힌다',
        why: '스토리지 I/O 는 그 모델의 최대 성능에 견주어 판정한다 — 모델을 알아야 기준이 정해진다' },
    ],
    letter: `안녕하세요. 정기 점검에 필요한 자료를 아래와 같이 요청드립니다.

■ 점검 대상 기간: 〈시작 일시〉 ~ 〈끝 일시〉  (업무 피크 시간대를 포함해 주세요)

1. 서버 자원 로그 — 기간이 시작되기 전에 걸어 주세요
   - 첨부한 자원 수집 스크립트를 실행해 두면(실행 방법은 스크립트의 안내를 따릅니다), 기간 동안 서버의 자원 사용이 기록됩니다.
   - 기간이 끝나면 생성된 로그 파일(.log)을 모두 보내 주세요.
   - 스크립트를 걸기 어려우면 같은 기간의 ExaWatcher(또는 OSWatcher) 로그를 폴더째 보내 주셔도 됩니다.

2. AWR 리포트 — 기간이 끝난 뒤
   - 첨부한 AWR 수집 스크립트를 DB 서버에서 한 번 실행하면, 모든 인스턴스의 리포트가 스냅샷 구간마다 한 장씩 만들어집니다.
   - 형식은 HTML 입니다. 여러 스냅샷을 한 장으로 합치지 말아 주세요.
   - 기간 중 DB 가 재기동된 적이 있으면 그 시각을 알려 주세요(그 구간의 리포트는 만들어지지 않습니다).

3. EXAchk 결과 (Exadata 인 경우)
   - 최신 버전으로 실행한 결과 zip 파일을 그대로 보내 주세요.

■ 보내실 때
   - 파일 이름과 폴더 이름을 바꾸지 말아 주세요. 이름에 인스턴스 · 스냅샷 번호 · 호스트 이름이 들어 있어, 바꾸면 시간 순서를 맞추지 못합니다.
   - DB 가 여러 개면 DB 마다 폴더를 나눠 주세요.
   - 접속 정보 · 계정 · 암호는 보내지 마세요. 필요하지 않습니다.

감사합니다.`,
  },
  {
    id: 'awr', label: '급한 AWR 분석', hint: '문제가 난 뒤 — AWR 만으로 원인을 좁힌다',
    summary: '문제가 난 뒤에 받는 요청입니다. AWR 은 보존 기간(기본 8일)이 지나면 지워지므로, 다른 것보다 먼저 문제 구간의 리포트를 뽑아 두게 합니다.',
    items: [
      { name: '문제 구간의 AWR 리포트', must: true, reads: 'yes',
        what: '문제 시각을 포함하는 스냅샷 구간(앞뒤로 한두 구간 더). 모든 인스턴스, 스냅샷마다 한 장, HTML',
        why: '그 시간에 DB Time 이 어디에 쓰였나 — CPU 인가 대기인가, 어느 대기 · 어느 SQL 인가' },
      { name: '견줄 정상 구간의 AWR 리포트', must: true, reads: 'yes',
        what: '같은 요일 · 같은 시간대의 평소 구간(전날이나 지난주). 같은 방식으로',
        why: '문제 구간의 숫자만으로는 높은지 낮은지 알 수 없다. 평소와 견주어야 "새로 나타난 것" 이 보인다' },
      { name: '언제 · 무엇이', must: true, reads: 'no',
        what: '문제가 시작되고 끝난 시각, 느려진 업무(화면 · 배치 이름), 그 무렵 바뀐 것(배포 · 통계 수집 · 파라미터 · 패치)',
        why: '어느 구간을 문제 구간으로 볼지 정하고, 찾은 원인이 증상과 맞는지 확인한다' },
      { name: 'alert log', must: false, reads: 'no',
        what: '문제 시각 앞뒤의 alert log(인스턴스마다)',
        why: 'AWR 에 안 나오는 사건 — 오류 · 인스턴스 재구성 · 로그 스위치 몰림' },
    ],
    letter: `안녕하세요. 성능 문제 분석을 위해 아래 자료를 요청드립니다.
AWR 은 보존 기간이 지나면 지워지니, 1번을 먼저 뽑아 두시길 부탁드립니다.

■ 문제가 난 시각: 〈시작 일시〉 ~ 〈끝 일시〉
■ 느려진 업무: 〈화면 · 배치 이름〉

1. 문제 구간의 AWR 리포트
   - 위 시각을 포함하는 스냅샷 구간과 그 앞뒤 한두 구간.
   - 모든 인스턴스에 대해, 스냅샷 구간마다 한 장씩, HTML 형식으로 뽑아 주세요.
     (여러 스냅샷을 한 장으로 합치면 문제 구간이 평균에 묻힙니다.)

2. 견줄 정상 구간의 AWR 리포트
   - 문제가 없던 날의 같은 시간대(전날 또는 지난주 같은 요일)를 같은 방식으로.

3. 알려 주실 것
   - 그 무렵 바뀐 것이 있으면: 배포, 통계 수집, 파라미터 변경, 패치, 데이터 대량 적재.

4. 있으면: 문제 시각 앞뒤의 alert log (인스턴스마다)

■ 보내실 때
   - 파일 이름을 바꾸지 말아 주세요(인스턴스 · 스냅샷 번호가 이름에 들어 있습니다).
   - 문제 구간과 정상 구간은 폴더를 나눠 주세요.
   - 접속 정보 · 계정 · 암호는 보내지 마세요. 필요하지 않습니다.

감사합니다.`,
  },
]

/** AWR 리포트를 뽑는 표준 방법 — 수집 스크립트를 쓸 수 없는 곳에 알려 준다(Oracle 이 DB 와 함께 주는 스크립트) */
export const AWR_HOWTO = `-- ① 스냅샷 번호 확인 — 요청한 기간이 어느 번호에 해당하나
SELECT snap_id, instance_number, begin_interval_time, end_interval_time
  FROM dba_hist_snapshot
 WHERE begin_interval_time >= SYSTIMESTAMP - INTERVAL '3' DAY
 ORDER BY snap_id, instance_number;

-- ② 리포트 한 장 — 인스턴스 하나, 이웃한 스냅샷 두 개(시작 · 끝)
--    report_type 에 html 을 넣는다. 인스턴스 수 × 구간 수만큼 되풀이한다
@?/rdbms/admin/awrrpti.sql`

export const RECEIVE_RULES: CollectRule[] = [
  { title: '한 DB 의 리포트는 한 폴더에', desc: '인스턴스가 여럿이어도 한 폴더에 둔다. 다른 DB 의 리포트가 섞이면 리포트가 많은 DB 하나만 읽고 나머지는 "걸러 낸 것" 에 적는다' },
  { title: '파일 이름을 바꾸지 않는다', desc: '수집 스크립트가 붙인 이름에 인스턴스 · 스냅샷 번호(로그는 호스트 이름)가 들어 있다' },
  { title: '받으면 바로 「1.분석」 에 넣어 본다', desc: '개요의 「인스턴스 · 받은 리포트」 에 빠진 구간이, 「읽으면서 걸러 낸 것」 에 못 읽은 파일이 나온다 — 빠진 것은 그날 다시 요청한다' },
  { title: '스냅샷마다 한 장인지 본다', desc: '개요의 간격이 스냅샷 주기(보통 60분)와 같아야 한다. 몇 시간을 한 장으로 합친 리포트는 추이를 그릴 수 없다' },
]
