/**
 * Graph › 공통 — 화면의 글 전부 (2026-12-25).
 *
 * 부품(pages/graph/common/)은 그리기만 한다. 문장을 고칠 때는 이 파일만 고친다.
 * Oracle 의 기능 · 표준 · 버전에 관한 문장은 Oracle 문서 · 표준 문서에서 확인한 것만 적는다.
 * 줄마다의 근거(`basis`): doc = 문서로 확인 · measured = 이 DB 에서 실행해 확인(조건을 문장에 함께 적는다).
 * 설명의 예제는 「대학 수강」 이다(서버의 예제 세트 `course` — 학생 · 과목 · 수강 · 선수과목, 지어낸 데이터). Property Graph · RDF 의
 * 화면에서 고르는 예제와 따로 둔 설명 전용이다. 그림과 글은 정적이고(서버에 예제가 없어도 보인다), SQL 문장만 화면이 서버에서 읽는다
 * (pages/graph/common/commonApi.ts). 그림에 적은 행은 그 세트의 시드에 실제로 있는 값이다.
 * 다른 제품은 이름이 아니라 구성(「전용 그래프 DB 를 따로 두는 구성」)으로 비교하고 성능의 우열을 적지 않는다.
 */

export const COMMON_PARTS = [
  { id: 'why', label: '왜 그래프인가' },
  { id: 'models', label: 'Property Graph 와 RDF' },
  { id: 'oracle', label: 'Oracle 의 그래프' },
  { id: 'tour', label: '예제 둘러보기' },
] as const
export type CommonPartId = (typeof COMMON_PARTS)[number]['id']
export const COMMON_PART_IDS = COMMON_PARTS.map((p) => p.id) as CommonPartId[]

export type Basis = 'doc' | 'measured'
export const BASIS_LABEL: Record<Basis, string> = { doc: '문서', measured: '실측' }

export interface Lead { text: string; sub: string }
export interface Point { title: string; body: string }
/** 비교 표 — 첫 칸은 항목, 나머지는 `columns` 의 순서. 칸의 글에서 `백틱` 으로 싼 곳은 코드 글꼴로 그린다 */
export interface CompareRow { head: string; cells: string[]; basis?: Basis }
export interface CompareTable { columns: string[]; rows: CompareRow[]; foot?: string }
export interface StepDef { key: string; title: string; code: string; body: string }
export interface Note { title: string; body: string; basis: Basis }
/** 작은 표 — 그림 곁에 두는 테이블의 행 */
export interface MiniTable { caption: string; head: string[]; rows: string[][] }

/** `백틱` 으로 싼 곳을 가른다 — 부품이 v-html 없이 그리게 */
export function splitCode(text: string): { code: boolean; text: string }[] {
  return text.split('`').map((t, i) => ({ code: i % 2 === 1, text: t })).filter((s) => s.text !== '')
}

// ── 설명의 예제 — 대학 수강 (서버의 예제 세트 course) ─────────────────────────
export const EXAMPLE = {
  /** `/api/pgx/*` 의 세트 id */
  set: 'course',
  name: '대학 수강 예제',
  /** 종류(레이블)의 색 토큰 — 그림마다 같게 */
  color: { course: '--cat-2', student: '--cat-4' } as Record<string, string>,
  kindLabel: { course: '과목', student: '학생' } as Record<string, string>,
}

// ── RDF 기본 예제에 관한 문장은 여기 한 곳 ───────────────────────────────────
// 기본 예제의 데이터가 바뀌면 이 상수만 고친다. 건수는 화면이 /api/rdf/meta 에서 읽는다.
export const RDF_EXAMPLE = {
  name: 'RDF 기본 예제',
  desc: '가상 가족 관계 — 14명 · 4세대',
  short: '가족 관계의 트리플',
  /** 「한 가지 사실, 두 가지 표기」 그림의 RDF 쪽이 예제 데이터가 아니라는 표시 */
  factNote: 'RDF 쪽은 도식이다 — 대학 수강 예제는 RDF 네트워크에 넣지 않았다. RDF 의 실제 데이터는 가족 관계 예제다.',
  /** 추론 건수에 대한 실측의 조건 */
  measuredWith: '가족 관계 예제 · 원본 85건, 2026-12-25',
}

// ── 그림에 쓰는 행 — 선수과목의 사슬 (시드의 실제 값: 과목 번호 · 선수과목 번호) ──
export interface ChainNode { id: number; name: string; kind: string; category: string }
export const CHAIN_NODES: ChainNode[] = [
  { id: 7, name: '인공지능', kind: 'course', category: '전공선택' },
  { id: 4, name: '알고리즘', kind: 'course', category: '전공필수' },
  { id: 3, name: '자료구조', kind: 'course', category: '전공필수' },
  { id: 1, name: '프로그래밍 기초', kind: 'course', category: '전공기초' },
]
export const CHAIN_EDGES = [
  { id: 5, src: 7, dst: 4, label: 'requires' },
  { id: 3, src: 4, dst: 3, label: 'requires' },
  { id: 1, src: 3, dst: 1, label: 'requires' },
]

// ═══ 1. 왜 그래프인가 ════════════════════════════════════════════════════════
export const WHY = {
  lead: {
    text: '관계를 묻는 질문은 JOIN 을 이어 붙이는 대신, 관계를 따라가는 그래프로 적는다.',
    sub: '데이터는 그대로다. 같은 행을 「노드와 간선」 으로 읽는 관점이 하나 더 생긴다.',
  } as Lead,
  questionsTitle: '그래프가 맞는 질문',
  questions: [
    { kind: '의존', text: '자료구조를 들으려면 바로 앞에 무엇을 들어야 하는가' },
    { kind: '여러 단계', text: '인공지능을 들으려면 먼저 들어야 하는 과목은 전부 무엇인가' },
    { kind: '단계 수', text: '인공지능에서 프로그래밍 기초까지 몇 단계인가' },
    { kind: '패턴', text: '선수과목을 듣지 않고 수강한 학생이 있는가' },
  ],
  views: {
    title: '같은 데이터, 두 가지 관점',
    subtitle: '테이블의 행 · 노드와 간선',
    tableSide: '테이블로 보면',
    graphSide: '그래프로 보면',
    tables: [
      { caption: 'PGR_CRS_COURSE — 과목', head: ['course_id', 'title', 'category'], rows: CHAIN_NODES.map((n) => [String(n.id), n.name, n.category]) },
      { caption: 'PGR_CRS_PREREQ — 선수과목', head: ['prereq_id', 'course_id', 'needs_id'], rows: CHAIN_EDGES.map((e) => [String(e.id), String(e.src), String(e.dst)]) },
    ] as MiniTable[],
    caption: '대학 수강 예제(지어낸 데이터)의 과목 8건 중 4건, 선수과목 8건 중 3건. 왼쪽은 테이블의 행, 오른쪽은 같은 행을 노드와 간선으로 그린 것이다.',
    columnNote: '원 안의 숫자는 course_id 다. 화살표는 「이 과목을 들으려면 저 과목을 먼저」 의 방향이다.',
    mapTitle: '행과 그래프의 대응',
    map: [
      { from: 'PGR_CRS_COURSE 의 행 4건', to: '노드 4개' },
      { from: 'PGR_CRS_PREREQ 의 행 3건', to: '간선 3개' },
      { from: '컬럼 — title · category', to: '속성' },
    ],
    aria: '과목 인공지능에서 알고리즘으로, 알고리즘에서 자료구조로, 자료구조에서 프로그래밍 기초로 선수과목 화살표가 이어지는 사슬',
  },
  vocab: {
    title: '그래프의 용어',
    subtitle: '노드 · 간선 · 레이블 · 속성 · 경로',
    caption: '용어 다섯 개가 그림의 어디인지 — 번호는 아래 목록과 같다. 학생 이도윤이 알고리즘을 수강했고, 알고리즘의 선수과목이 자료구조다.',
    aria: '학생 이도윤에서 과목 알고리즘으로 수강 간선, 알고리즘에서 자료구조로 선수과목 간선이 이어지고 노드, 간선, 레이블, 속성, 경로의 자리를 번호로 표시한 그림',
    /** 그림의 요소 — 시드의 실제 값(수강 7번 · 선수과목 3번) */
    fig: {
      nodes: [
        { name: '이도윤', kind: 'student', label: 'student' },
        { name: '알고리즘', kind: 'course', label: 'course' },
        { name: '자료구조', kind: 'course', label: 'course' },
      ],
      edges: [
        { label: 'enrolled', props: ["term: '2025-2'", 'score: 87'] },
        { label: 'requires', props: [] as string[] },
      ],
      nodeProp: "category: '전공필수'",
      path: '경로 — 2단계',
    },
    terms: [
      { term: '노드', en: 'vertex', body: '대상 하나. 테이블의 행 하나다.', example: '이도윤 · 알고리즘' },
      { term: '간선', en: 'edge', body: '두 노드를 잇는 관계 하나. 방향이 있다.', example: '이도윤 → 알고리즘' },
      { term: '레이블', en: 'label', body: '노드 · 간선의 종류 이름. 패턴에서 IS 로 고른다.', example: 'student · course · enrolled · requires' },
      { term: '속성', en: 'property', body: '노드 · 간선에 붙는 값. 테이블의 컬럼이다.', example: "term = '2025-2' · score = 87" },
      { term: '경로', en: 'path', body: '간선을 이어 따라간 길. 간선의 수가 단계 수다.', example: '이도윤 → 알고리즘 → 자료구조 = 2단계' },
    ],
  },
  hops: {
    title: '단계가 늘 때',
    subtitle: '테이블 JOIN · 그래프 패턴',
    table: {
      columns: ['테이블 JOIN', '그래프 패턴'],
      rows: [
        { head: '1단계 — 바로 앞 과목', cells: ['선수과목 테이블 1 + 과목 테이블 2, JOIN 2개', '화살표 1개 `(c) -[IS requires]-> (p)`'] },
        { head: '2단계 — 앞 과목의 앞 과목', cells: ['선수과목 테이블 2 + 과목 테이블 3, JOIN 4개', '화살표 2개 `(c) -[IS requires]-> (m) -[IS requires]-> (p)`'] },
        { head: '1~3단계 — 먼저 들어야 하는 과목 전부', cells: ['단계 수마다 문장을 쓰고 `UNION ALL` — JOIN 2 + 3 + 4개. 또는 재귀 `WITH`', '수량자 하나 `-[e IS requires]->{1,3}`'] },
      ],
      foot: '테이블 · JOIN 수는 아래 문장에서 센 것이다. 셋째 줄 — Oracle 문서: 길이가 정해지지 않은 패턴은 관계형으로 옮기면 조인 수가 변하는 재귀가 된다.',
    } as CompareTable,
    liveTitle: '실제 문장',
    liveNote: '대학 수강 예제의 문장 — 두 문장의 리턴 결과는 같다.',
    /** 고르는 질의 — /api/pgx/queries?set=course 의 key */
    picks: [
      { key: 'prereq_1', label: '1단계' },
      { key: 'prereq_2', label: '2단계' },
      { key: 'prereq_all', label: '여러 단계' },
    ],
    pickDefault: 'prereq_all',
    pickAria: '문장을 볼 질문',
    sqlLabel: '테이블 JOIN',
    pgqLabel: 'SQL/PGQ — MATCH',
    linesUnit: '줄',
    resultLabel: '리턴 결과',
    liveFail: '대학 수강 예제의 문장을 불러오지 못했습니다.',
    go: 'SNS 예제에서 실행',
    goQuery: { sub: 'pg', data: 'social', part: 'pgq', run: '1' } as Record<string, string>,
  },
  pointsTitle: '그래프로 적으면 달라지는 것',
  points: [
    { title: '질문의 모양이 문장의 모양', body: '「인공지능 → 알고리즘 → 자료구조」 를 화살표 그대로 적는다. 중간 테이블의 별칭을 세지 않는다.' },
    { title: '단계가 늘어도 구조가 같다', body: '화살표를 하나 더 그리거나 {1,3} 으로 범위를 적는다.' },
    { title: '관계의 종류와 방향이 조건', body: '「수강(enrolled)」 과 「선수과목(requires)」 을 레이블로 가르고, 화살표의 방향으로 어느 쪽이 먼저인지 적는다.' },
    { title: '관계를 따라가지 않는 질문은 그대로 SQL', body: '합계 · 단건 조회는 바꾸지 않는다. 그래프는 관점 하나를 더하는 것이다.' },
  ] as Point[],
}

// ═══ 2. Property Graph 와 RDF ═══════════════════════════════════════════════
export const MODELS = {
  lead: {
    text: 'Property Graph 는 이미 있는 테이블의 관계를 따라가고, RDF 는 뜻과 규칙까지 데이터로 두어 적지 않은 사실을 추론한다.',
    sub: '둘 다 「노드와 간선」 이지만 데이터를 적는 단위와 질의 언어가 다르다.',
  } as Lead,
  fact: {
    title: '한 가지 사실, 두 가지 표기',
    subtitle: '「인공지능의 선수과목은 알고리즘이다」',
    pgTitle: 'Property Graph',
    pgUnit: '노드 2 + 간선 1 — 값은 속성으로 붙는다',
    rdfTitle: 'RDF',
    rdfUnit: '트리플 5줄 — 주어 · 술어 · 목적어',
    caption: 'Property Graph 쪽은 대학 수강 예제의 실제 행이다.',
    pgAria: '레이블 course 인 노드 인공지능과 알고리즘을 레이블 requires 인 간선이 잇는 그림',
    rdfAria: '주어 인공지능에서 술어 requires 로 알고리즘, 술어 rdf:type 으로 ElectiveCourse 를 가리키고, 알고리즘은 rdf:type 으로 RequiredCourse 를 가리키며, 두 종류가 rdfs:subClassOf 로 Course 를 가리키는 트리플 그림',
    pgNodes: [
      { name: '인공지능', label: 'course', props: ["category: '전공선택'"] },
      { name: '알고리즘', label: 'course', props: ["category: '전공필수'"] },
    ],
    pgEdge: { label: 'requires', props: [] as string[] },
    pgRows: [
      { caption: 'PGR_CRS_COURSE — 노드가 되는 행 2건', head: ['course_id', 'title', 'category'], rows: [['7', '인공지능', '전공선택'], ['4', '알고리즘', '전공필수']] },
      { caption: 'PGR_CRS_PREREQ — 간선이 되는 행 1건', head: ['prereq_id', 'course_id', 'needs_id'], rows: [['5', '7', '4']] },
    ] as MiniTable[],
    pgNote: '이미 있는 테이블의 행 3건이다 — 그래프를 위해 새로 적는 것은 없다.',
    /** 그림은 이 순서에 기댄다: 0 사실 · 1 주어의 종류 · 2 목적어의 종류 · 3, 4 종류의 계층(어휘) */
    triples: [
      { s: ':인공지능', p: ':requires', o: ':알고리즘', vocab: false },
      { s: ':인공지능', p: 'rdf:type', o: ':ElectiveCourse', vocab: false },
      { s: ':알고리즘', p: 'rdf:type', o: ':RequiredCourse', vocab: false },
      { s: ':ElectiveCourse', p: 'rdfs:subClassOf', o: ':Course', vocab: true },
      { s: ':RequiredCourse', p: 'rdfs:subClassOf', o: ':Course', vocab: true },
    ],
    tripleHead: ['주어', '술어', '목적어'],
    vocabNote: '아래 두 줄은 데이터가 아니라 어휘다(전공선택 과목 · 전공필수 과목은 과목의 하위 종류) — 같은 트리플 모양으로 적는다. Property Graph 에서 속성 값이던 구분이 RDF 에서는 종류가 된다.',
    vocabLegend: '점선 = 어휘(종류)',
  },
  table: {
    title: '두 모델 비교',
    subtitle: '단위 · 스키마 · 질의 언어 · 잘하는 일',
    data: {
      columns: ['Property Graph', 'RDF'],
      rows: [
        { head: '데이터의 단위', cells: ['노드 · 간선. 각각 속성(이름: 값)을 갖는다', '트리플(주어 · 술어 · 목적어). 값도 관계도 트리플 한 줄'] },
        { head: '이름', cells: ['테이블의 키', 'IRI — 출처가 달라도 같은 이름'] },
        { head: '스키마', cells: ['테이블의 컬럼 + 그래프 정의(레이블 · 속성)', '어휘 · 온톨로지. 종류의 계층과 관계의 성질도 트리플'] },
        { head: '질의 언어', cells: ['SQL/PGQ — SQL 안의 `GRAPH_TABLE … MATCH` (ISO SQL:2023)', 'SPARQL (W3C) — Oracle 에서는 `SEM_MATCH` 로 SQL 안에서'] },
        { head: '잘하는 일', cells: ['운영 데이터의 경로 · 패턴 탐색 — 몇 단계, 어느 방향', '뜻 · 종류의 계층 · 추론, 표준 어휘로 여러 출처의 데이터 통합'] },
        { head: '적지 않은 사실', cells: ['적힌 관계만 따라간다 — 여러 단계는 경로 `{1,3}` 로', '규칙(RDFS · OWL)으로 새 트리플을 만든다 — 추론'] },
        { head: '전형적인 쓰임', cells: ['추천 · 영향 범위 · 의존 관계 · 거래 흐름 추적', '용어 체계 · 규정과 문서의 관계 · 지식 그래프 · 메타데이터 통합'] },
      ],
    } as CompareTable,
  },
  infer: {
    title: '추론 — RDF 가 하는 일',
    subtitle: '적힌 트리플 + 규칙 → 새 트리플',
    givenLabel: '적힌 트리플',
    ruleLabel: '규칙',
    derivedLabel: '추론으로 생긴 트리플',
    cases: [
      {
        key: 'subclass',
        given: [
          [':인공지능', 'rdf:type', ':ElectiveCourse'],
          [':ElectiveCourse', 'rdfs:subClassOf', ':Course'],
        ],
        rulebase: 'RDFS',
        rule: '하위 종류에 속하면 상위 종류에도 속한다',
        derived: [':인공지능', 'rdf:type', ':Course'],
      },
      {
        key: 'transitive',
        given: [
          [':인공지능', ':requires', ':알고리즘'],
          [':알고리즘', ':requires', ':자료구조'],
          [':requires', 'rdf:type', 'owl:TransitiveProperty'],
        ],
        rulebase: 'OWLPRIME',
        rule: '전이 관계 — A 의 선수과목 B, B 의 선수과목 C 이면 A 의 선수과목 C',
        derived: [':인공지능', ':requires', ':자료구조'],
      },
    ],
    caption: '도식이다(대학 수강 예제는 RDF 네트워크에 넣지 않았다). 질의 문장은 바꾸지 않고 규칙 묶음만 붙인다.',
    measured: '같은 두 규칙을 RDF 기본 예제(가족 관계)에서 실행하면 — 「사람은 누구」 0건 → 14건(RDFS · 하위 종류), 「김도윤의 조상」 0건 → 8건(OWLPRIME · 전이). 이 DB(23.26)에서 하위 종류 · 하위 관계는 RDFS, 전이 · 역 · 대칭 관계는 OWLPRIME 규칙 묶음에서 답이 나왔다 (2026-12-25).',
    aria: '적힌 트리플에 RDFS 의 하위 종류 규칙을 적용해 인공지능이 Course 종류라는 트리플이 생기고, OWL 의 전이 규칙을 적용해 인공지능의 선수과목에 자료구조가 더해지는 그림',
    go: 'RDF › 추론에서 실행',
    goQuery: { sub: 'rdf', set: 'sample', part: 'infer', run: '1' } as Record<string, string>,
  },
  chooseTitle: '언제 어느 쪽인가',
  choose: [
    { when: '이미 테이블에 있는 데이터에서, 몇 단계 건너 이어진 것을 찾는다', pick: 'Property Graph' },
    { when: '종류의 상하 관계나 관계의 성질(전이 · 역)을 규칙으로 두고, 적지 않은 사실까지 답에 넣는다', pick: 'RDF' },
    { when: '여러 시스템의 데이터를 공통 어휘 하나로 묶는다', pick: 'RDF' },
    { when: '둘 다 필요하다', pick: '한 DB 에 둘 다' },
  ],
  pointsTitle: '핵심 차이',
  points: [
    { title: '적는 단위', body: 'Property Graph 는 행 하나가 노드 · 간선 하나이고 값은 속성이다. RDF 는 모든 것이 트리플 한 줄이다.' },
    { title: '스키마의 자리', body: 'Property Graph 는 테이블과 그래프 정의에, RDF 는 데이터와 같은 트리플에 둔다.' },
    { title: '추론', body: '규칙이 새 트리플을 만드는 것은 RDF 의 일이다. 질의 문장은 그대로이고 규칙 묶음만 붙인다.' },
    { title: '한 DB 에 둘 다', body: `이 앱에서 Property Graph 의 예제는 SNS · 계좌 이체 · OCI 환경의 테이블 위에 있고, RDF 의 예제는 ${RDF_EXAMPLE.short} · 문서 온톨로지다.` },
  ] as Point[],
}

// ═══ 3. Oracle 의 그래프 ═════════════════════════════════════════════════════
/** SEM_MATCH 를 부르는 모양 — 자리표시(app/rdf.py 의 match_sql 과 같은 인자 순서) */
export const SEM_MATCH_SHAPE = `SELECT *
FROM TABLE(SEM_MATCH(
  '<SPARQL 문장>',                    -- 리터럴로 적는다
  SEM_MODELS('<그래프>'),
  SEM_RULEBASES('<규칙 묶음>'),        -- NULL 이면 추론 없이
  NULL, NULL, NULL, NULL, NULL, NULL,
  '<네트워크 소유자>', '<네트워크>'))`

/** 「테이블을 고치면 그래프에 바로 보인다」 의 실측에 쓴 문장 (2026-12-25, 풀 밖 접속 하나 · 커밋 없음) */
export const TX_PROBE_SQL = `UPDATE pgr_crs_course SET title = :n WHERE course_id = :i;
-- :n = '자료구조론', :i = 3 (자료구조). 커밋하지 않는다

SELECT COUNT(*)
FROM GRAPH_TABLE (pgr_crs_graph
    MATCH (c IS course) -[IS requires]-> (p IS course)
    WHERE p.title = :n
    COLUMNS (c.title AS title));

ROLLBACK;`

export const ORACLE = {
  lead: {
    text: '그래프 DB 를 따로 두지 않는다 — 같은 DB 안에서 정의하고, SQL 문장 안에서 질의한다.',
    sub: 'Property Graph 는 기존 테이블 위의 정의(메타데이터)이고, RDF 는 같은 DB 안의 RDF 네트워크에 트리플을 둔다.',
  } as Lead,
  facts: [
    { label: 'SQL Property Graph · SQL/PGQ', value: '23ai 부터', note: 'ISO/IEC 9075-16:2023 — SQL:2023 의 일부' },
    { label: 'RDF Graph', value: '10g Release 2 부터', note: 'W3C RDF · SPARQL, OWL 의 부분집합' },
    { label: '라이선스', value: '추가 비용 없음', note: 'Free · SE2 · EE 에 포함 — Licensing Information 26ai' },
    { label: 'Select AI → SQL/PGQ', value: 'Autonomous Database', note: '자연어 → GRAPH_TABLE 문장, 2026-03 릴리스 노트' },
  ],
  factsNote: '둘 다 26ai 에서 새로 생긴 기능이 아니다. 이 페이지가 보이는 것은 그래프가 DB 의 다른 기능(관계형 · JSON · 벡터 · Select AI)과 같은 자리에 있다는 점이다.',
  use: {
    title: '사용 순서',
    subtitle: 'Property Graph 2단계 · RDF 5단계',
    pgTitle: 'Property Graph',
    rdfTitle: 'RDF',
    pg: [
      { key: 'ddl', title: '정의', code: 'CREATE PROPERTY GRAPH', body: '어느 테이블이 노드이고 어느 테이블이 간선인지 적는다. 메타데이터만 저장한다 — 데이터 복사 없음.' },
      { key: 'query', title: '질의', code: 'GRAPH_TABLE ( … MATCH … COLUMNS … )', body: 'FROM 절에 쓴다. 리턴 결과는 행이다 — 바깥에서 WHERE · JOIN · GROUP BY.' },
    ] as StepDef[],
    rdf: [
      { key: 'network', title: '네트워크', code: 'SEM_APIS.CREATE_RDF_NETWORK', body: '트리플을 담는 자리. 한 번 만든다.' },
      { key: 'graph', title: '그래프', code: 'SEM_APIS.CREATE_RDF_GRAPH', body: '네트워크 안의 그래프 하나.' },
      { key: 'insert', title: '트리플', code: 'INSERT … SDO_RDF_TRIPLE_S', body: '데이터도 어휘(종류 · 규칙)도 같은 모양으로 넣는다.' },
      { key: 'rdfs', title: '추론 그래프', code: 'SEM_APIS.CREATE_INFERRED_GRAPH', body: '규칙 묶음(RDFS · OWLPRIME · OWL2RL)을 적용해 생긴 트리플을 따로 둔다.' },
      { key: 'match', title: '질의', code: "SEM_MATCH ( 'SPARQL' … )", body: 'SPARQL 을 SQL 의 FROM 절에서 실행한다. 규칙 묶음을 붙이면 추론까지 읽는다.' },
    ] as StepDef[],
    pgLiveLabel: '대학 수강 예제의 그래프 정의',
    pgQueryLabel: '질의 — 1단계 예시',
    /** 질의 단계에 보일 문장 — /api/pgx/queries?set=course 의 key */
    pgQueryKey: 'prereq_1',
    rdfLiveLabel: 'RDF 기본 예제(가족 관계)를 만든 문장',
    matchLabel: 'SEM_MATCH 의 모양',
    caption: '문장은 이 앱의 대학 수강 예제 · RDF 기본 예제(가족 관계)의 것을 그대로 불러온 것이다.',
    pgFail: '대학 수강 예제의 문장을 불러오지 못했습니다.',
    rdfFail: '문장을 불러오지 못했습니다. RDF › 정의에서 확인할 수 있습니다.',
  },
  diff: {
    title: '무엇이 다른가',
    subtitle: '전용 그래프 DB 를 따로 두는 구성 · Oracle 안에서',
    table: {
      columns: ['전용 그래프 DB 를 따로 두는 구성', 'Oracle 안에서'],
      rows: [
        { head: '데이터의 자리', cells: ['운영 DB 와 별도 저장소 — 추출 · 적재 · 동기화', '기존 테이블 그대로. 그래프 정의는 메타데이터이고 질의는 테이블의 현재 데이터를 읽는다'], basis: 'doc' },
        { head: '변경의 반영', cells: ['동기화가 끝나야 보인다', '테이블을 고치면 커밋 전에도 같은 트랜잭션의 그래프 질의에 보인다 (Property Graph)'], basis: 'measured' },
        { head: '질의', cells: ['그래프 전용 질의 언어 — 예: Cypher · Gremlin · GQL', 'SQL 문장 안의 `GRAPH_TABLE` · `SEM_MATCH`. 리턴 결과는 행'], basis: 'doc' },
        { head: '다른 데이터와 함께', cells: ['애플리케이션이 두 시스템의 결과를 합친다', '한 SELECT 문장에 그래프 패턴 + 관계형 조인 + JSON + 벡터 검색'], basis: 'measured' },
        { head: '보안 · 운영', cells: ['계정 · 권한 · 백업 · 모니터링을 한 벌 더', 'DB 의 관리 · 보안 기능이 그대로 적용된다. 권한은 `GRANT SELECT ON PROPERTY GRAPH`'], basis: 'doc' },
        { head: '표준', cells: ['GQL (ISO/IEC 39075:2024) · openCypher · Gremlin (Apache TinkerPop)', 'SQL/PGQ (ISO/IEC 9075-16:2023) · W3C RDF · SPARQL · OWL'], basis: 'doc' },
      ],
      foot: '구성의 차이만 적었다 — 성능의 우열은 말하지 않는다. 「실측」 은 이 DB(23.26)에서 2026-12-25 에 실행해 확인한 것이고 아래에 그 내용이 있다. RDF 는 트리플을 RDF 네트워크에 넣는 구조라 「변경의 반영」 줄은 Property Graph 에 한한다.',
    } as CompareTable,
  },
  one: {
    title: '한 문장에 넷',
    subtitle: '그래프 패턴 + 관계형 조인 + JSON + 벡터 검색',
    /** /api/pgx/queries?set=course 의 key — 문장은 서버에서 읽는다 */
    key: 'one_statement',
    question: '이도윤 학생이 인공지능을 들으려면 무엇이 남았고, 과목마다 가까운 문서는 무엇인가',
    note: '이 DB(23.26)에서 실행해 확인 — 리턴 결과 5건 (2026-12-25). 들어올 때 실행하지 않는다 — 아래는 그때 받은 결과다.',
    parts: [
      { tag: 'GRAPH_TABLE', label: '그래프 패턴', body: '인공지능의 선수과목을 1~3단계까지' },
      { tag: 'JOIN', label: '관계형 조인', body: '학생 · 수강 테이블에서 이도윤의 수강 학기와 성적' },
      { tag: 'JSON_OBJECT', label: 'JSON 생성', body: '과목 · 선수과목 · 단계를 JSON 한 건으로' },
      { tag: 'VECTOR_DISTANCE', label: '벡터 검색', body: '선수과목의 이름과 가장 가까운 문서 조각' },
    ],
    sqlLabel: '실행한 문장',
    resultLabel: '리턴 결과 5건',
    resultHead: ['선수과목', '단계', '수강 학기', '성적'],
    result: [
      ['알고리즘', '1', '2025-2', '87'],
      ['확률과 통계', '1', '', ''],
      ['자료구조', '2', '2025-1', '90'],
      ['이산수학', '3', '2024-2', '79'],
      ['프로그래밍 기초', '3', '2024-1', '85'],
    ],
    empty: '없음',
    resultNote: '수강 학기와 성적이 없는 줄이 아직 듣지 않은 과목이다. 줄마다 JSON 한 건(`{"course":"인공지능","needs":"알고리즘","steps":1}`)과 가장 가까운 문서 조각의 번호가 더 있다.',
    fail: '대학 수강 예제의 문장을 불러오지 못했습니다.',
  },
  tx: {
    title: '테이블을 고치면 그래프에 바로 보인다',
    subtitle: '같은 트랜잭션 — 복사 · 동기화 단계 없음',
    note: '이 DB(23.26)에서 실행해 확인 (2026-12-25) — SQL Property Graph. 커밋하지 않고 ROLLBACK 했고, 다른 접속에서 원래 이름을 확인했다.',
    steps: [
      { label: 'UPDATE 전', value: '0건', body: '「자료구조론」 을 선수과목으로 둔 과목' },
      { label: 'UPDATE 후 · 커밋 전', value: '2건', body: '같은 접속에서 같은 조회' },
      { label: 'ROLLBACK 후', value: '0건', body: '되돌리면 그래프에서도 없다' },
    ],
    caption: '테이블 PGR_CRS_COURSE 에서 과목 이름 「자료구조」 를 「자료구조론」 으로 고치고, 커밋하기 전에 같은 접속에서 GRAPH_TABLE 패턴으로 조회한 건수. 새 이름의 노드만 찾는 조회는 0건 → 1건 → 0건이었다.',
    sqlLabel: '실행한 문장',
    aria: '과목 이름을 고치기 전 0건, 고친 뒤 커밋 전 2건, 롤백한 뒤 0건으로 바뀌는 세 단계',
  },
  selectAi: {
    title: '자연어로 묻기',
    body: 'Select AI 는 프로필의 대상에 Property Graph 를 넣으면 자연어 질문에서 SQL/PGQ 문장을 만든다(Autonomous Database). 이 앱에서는 OCI 환경 사례에 있다.',
    go: 'OCI 환경 › 질문',
    goQuery: { sub: 'pg', data: 'oci', part: 'ask' } as Record<string, string>,
  },
  notes: {
    title: '알아 둘 것',
    subtitle: '문서에 적힌 제한 · 이 DB 에서의 실측',
    pgTitle: 'Property Graph',
    rdfTitle: 'RDF',
    pg: [
      { title: '길이를 정하지 않은 경로 · 최단 경로 키워드는 지원하지 않는다', body: '수량자 `+` · `*` 는 ORA-40985, `ANY SHORTEST` · `ALL SHORTEST` 는 ORA-40987 (23.26). `{1,3}` 처럼 상한을 적고, 가장 짧은 단계 수는 경로의 COUNT 를 바깥에서 MIN 으로 구한다.', basis: 'measured' },
      { title: 'COLUMNS 안의 집계는 경로 위의 것만', body: '길이 한정 경로의 간선에 대한 COUNT · SUM · LISTAGG 는 된다(COUNT 가 단계 수). 그 밖의 집계는 ORA-49011 — 바깥 SELECT 에서 한다. GRAPH_TABLE 안의 서브쿼리는 ORA-40988 (23.26).', basis: 'measured' },
      { title: '이 예제 규모에서 두 방식의 소요 시간은 같다', body: '대표 질의 13개에서 SQL/PGQ 12~30ms · JOIN 12~35ms (수십~수백 행, 6회 실행 중 첫 회 제외, 2026-12-25). 예제가 보이는 것은 속도가 아니라 문장의 길이다.', basis: 'measured' },
      { title: '모든 노드가 맺는 관계는 경로에서 뺀다', body: 'OCI 환경 사례에서 컴파트먼트 소속을 경로에 넣으면 2단계 만에 전부 이어졌다. 요소 안 WHERE 로 거른다.', basis: 'measured' },
      { title: '그래프 정의는 고칠 수 없다', body: '`CREATE OR REPLACE` 로 다시 정의한다. 메타데이터뿐이라 데이터는 그대로다.', basis: 'doc' },
      { title: 'Select AI 에는 안내문이 필요하다', body: 'OCI 환경 사례 — 안내문 없이 6문항 중 정답 0~2개(모델 3종), 안내문을 붙이면 20회 중 19회(gpt-oss-120b, 2026-11-30). 그래프와 테이블을 한 프로필에 넣으면 오류다.', basis: 'measured' },
    ] as Note[],
    rdf: [
      { title: 'Autonomous Database 의 SPARQL 은 Java 가 켜져 있어야 한다', body: '`SEM_MATCH` 는 Oracle JVM 이 있어야 실행된다. 켜면 끌 수 없다. 이 DB 는 2026-12-17 에 켰다.', basis: 'doc' },
      { title: '추론 그래프를 만드는 데는 고정 시간이 든다', body: '트리플 36건에서 13~22초(RDFS · OWLPRIME, 23.26). 원본이 바뀌면 INVALID 가 되어 다시 만든다.', basis: 'measured' },
      { title: 'SPARQL 문장은 bind 변수로 넘기지 못한다', body: '`SEM_MATCH` 의 문장은 리터럴이어야 한다(ORA-20000).', basis: 'measured' },
      { title: '큰 그래프에서 전이 관계를 끝까지 추론하지 않는다', body: '트리플 약 27,000건에서 25분 안에 끝나지 않았다. 한 단계 관계만 추론하고 여러 단계는 SPARQL 경로로 따라가면 추론 177초, 질의 재실행 23~26ms (2026-12-22).', basis: 'measured' },
      { title: '추론 건수에는 어휘 자체의 트리플이 든다', body: `RDFS 추론 248건 중 예제 이름 공간의 주어는 58건이다. OWLPRIME 은 97건 모두 예제의 것이다 (${RDF_EXAMPLE.measuredWith}).`, basis: 'measured' },
    ] as Note[],
    foot: '이 데모가 다루지 않는 것 — DB 안의 그래프 알고리즘 패키지(DBMS_OGA, 23ai).',
  },
}

// ═══ 4. 예제 둘러보기 ════════════════════════════════════════════════════════
export interface TourStep { label: string; body: string; query: Record<string, string> }
/** 카드의 단추. `runKey` 가 있으면 그 대표 질의의 번호를 `run` 에 실어 보낸다(번호는 화면이 /api/pgx/queries 에서 찾는다) */
export interface TourLink { label: string; query: Record<string, string>; runKey?: string; primary?: boolean }
export interface TourCard {
  id: 'social' | 'bank' | 'oci' | 'family' | 'doc'
  model: 'pg' | 'rdf'
  role: string
  name: string
  what: string
  nodes: string
  edges: string
  /** 대표 질문 — /api/pgx/queries 의 key (서버에서 읽는다) */
  questionKeys?: string[]
  /** 대표 질문 — 정적인 것. 서버에서 읽지 못했을 때도 이것을 보인다 */
  questions: string[]
  links: TourLink[]
}
export const TOUR = {
  lead: {
    text: '예제는 다섯이다 — Property Graph 셋(SNS · 계좌 이체 · OCI 환경), RDF 둘(가족 관계 · 문서 온톨로지).',
    sub: 'Property Graph 의 예제와 RDF 기본 예제의 데이터는 모두 지어낸 것이다. 건수는 지금 DB 에서 읽는다.',
  } as Lead,
  pgTitle: 'Property Graph',
  pgNote: '테이블 위에 정의한 그래프 — SQL/PGQ',
  rdfTitle: 'RDF',
  rdfNote: 'RDF 네트워크의 트리플 — SPARQL · 추론',
  labels: {
    what: '무엇의 그래프인가', nodes: '노드', edges: '간선', questions: '대표 질문',
    count: { nodes: '노드', edges: '간선', triples: '트리플', rdfs: 'RDFS 추론(어휘 포함)', owl: 'OWLPRIME 추론', resources: '리소스', relations: '관계', state: '그래프 상태' },
    unit: '건',
    missing: '예제 없음 — 「정의」 에서 생성',
    rdfMissing: '예제 없음 — RDF › 정의에서 생성',
    docMissing: '그래프가 있는 문서 세트가 없다',
    fail: '건수를 읽지 못했습니다.',
  },
  cards: [
    {
      id: 'social', model: 'pg', role: '기본 예제', name: 'SNS',
      what: '누가 누구를 팔로우하고, 어느 글을 쓰고 좋아했는가',
      nodes: '사람 · 게시글', edges: '팔로우 · 작성 · 좋아요',
      questionKeys: ['recommend', 'hops'],
      questions: ['한이솔 님에게 누구를 추천할까', '한이솔 님에게서 세 다리 안에 닿는 다른 도시 사람은 누구인가'],
      links: [
        { label: '그래프 탐색', query: { sub: 'pg', data: 'social', part: 'explore' }, primary: true },
        { label: '친구 추천 실행', query: { sub: 'pg', data: 'social', part: 'explore' }, runKey: 'recommend' },
      ],
    },
    {
      id: 'bank', model: 'pg', role: '금융', name: '계좌 이체',
      what: '계좌 사이의 이체 — 이상거래 탐지(FDS · AML)에서 찾는 패턴',
      nodes: '계좌', edges: '이체 — 금액 · 시각 · 채널',
      questionKeys: ['cycle', 'trace'],
      questions: ['돈이 몇 단계를 돌아 처음 계좌로 돌아오는 거래가 있는가', '신고된 계좌(나윤성)에서 나간 돈은 어디까지 갔는가'],
      links: [
        { label: '그래프 탐색', query: { sub: 'pg', data: 'bank', part: 'explore' }, primary: true },
        { label: '순환 거래 실행', query: { sub: 'pg', data: 'bank', part: 'explore' }, runKey: 'cycle' },
      ],
    },
    {
      id: 'oci', model: 'pg', role: '사례', name: 'OCI 환경',
      what: '클라우드(OCI) 리소스와 리소스 사이의 관계 — 샘플은 가상 회사',
      nodes: '리소스 — VM · DB · 서브넷 …', edges: '사용 · 소속 · 접속 허용 …',
      questions: ['이 DB 를 내리면 어디까지 영향이 가는가', '이 VM 은 무엇에 기대는가'],
      links: [
        { label: '그래프 탐색', query: { sub: 'pg', data: 'oci', part: 'explore' }, primary: true },
        { label: '질문', query: { sub: 'pg', data: 'oci', part: 'ask' } },
      ],
    },
    {
      id: 'family', model: 'rdf', role: '기본 예제', name: '가족 관계',
      what: '4세대 가족 — 적힌 관계는 어머니 · 아버지 · 배우자 · 형제자매이고, 부모 · 조상 · 자녀는 추론이 만든다',
      nodes: '사람 — 남자 · 여자', edges: '어머니 · 아버지 · 배우자 · 형제자매',
      questions: ['김도윤의 조상은?', '이순자의 자녀는?'],
      links: [
        { label: '그래프 탐색', query: { sub: 'rdf', set: 'sample', part: 'explore' }, primary: true },
        { label: '추론 실행', query: { sub: 'rdf', set: 'sample', part: 'infer', run: '1' } },
      ],
    },
    {
      id: 'doc', model: 'rdf', role: '심화', name: '문서 온톨로지',
      what: '라이브 데모의 문서 세트로 만든 그래프 — 규정 문서의 조항과 조항 사이의 관계',
      nodes: '규정 문서 · 조항 · 용어 · 요건', edges: '근거 · 인용 · 이행 · 용어 사용',
      questions: ['개정된 조항에 의존하는 내규 조항은 무엇인가'],
      links: [
        { label: '정의', query: { sub: 'rdf', part: 'define' }, primary: true },
        { label: '추론', query: { sub: 'rdf', part: 'infer' } },
      ],
    },
  ] as TourCard[],
  /** 가족 관계 카드의 대표 질문 — /api/rdf/examples 의 infer 번호 */
  familyQuestions: [2, 3],
  courseNote: '이 「공통」 의 설명에 쓴 대학 수강 예제는 설명 전용이다 — 위 다섯과 따로 있고, 데이터 고르기에는 나오지 않는다.',
  sourceNote: 'Oracle 문서의 예제도 같은 소재다 — SQL Property Graph 의 Quick Start 는 은행 계좌와 이체, SQL 그래프 질의 예제는 사람과 친구, RDF 의 SEM_MATCH 예제는 family 그래프 (2026-12-25 에 확인). 이 앱의 테이블 · 데이터 · 문장은 새로 지은 것이다.',
  orderTitle: '화면 구성',
  orderSubtitle: '정의 → 그래프 탐색 → 질의',
  open: '열기',
  pgOrderNote: '기본 예제(SNS)로 연다',
  pg: [
    { label: '정의', body: '테이블과 그래프를 만든 문장, 예제 생성 · 삭제.', query: { sub: 'pg', data: 'social', part: 'define' } },
    { label: '그래프 탐색', body: '대표 질의를 고르면 결과의 노드와 간선을 강조한다. 노드를 누르면 이웃과 그때 실행한 SQL/PGQ.', query: { sub: 'pg', data: 'social', part: 'explore' } },
    { label: 'SQL/PGQ', body: '같은 질문의 JOIN 문장과 MATCH 문장을 나란히 — 리턴 결과 · 소요 시간 · 실행계획.', query: { sub: 'pg', data: 'social', part: 'pgq', run: '1' } },
    { label: '질문', body: '자연어 질문 → Select AI 가 만든 SQL/PGQ → 리턴 결과. OCI 환경에만 있다.', query: { sub: 'pg', data: 'oci', part: 'ask' } },
  ] as TourStep[],
  rdfOrderNote: '기본 예제(가족 관계)로 연다',
  rdfSteps: [
    { label: '정의', body: '네트워크 · 그래프 · 추론 그래프의 상태와 만든 문장.', query: { sub: 'rdf', set: 'sample', part: 'define' } },
    { label: '그래프 탐색', body: '트리플을 노드와 간선으로. 추론이 더한 간선은 점선이다.', query: { sub: 'rdf', set: 'sample', part: 'explore' } },
    { label: '트리플', body: '원본 트리플과 추론으로 생긴 트리플을 따로 본다.', query: { sub: 'rdf', set: 'sample', part: 'triples' } },
    { label: '추론', body: '같은 SPARQL 을 규칙 없이 · 규칙과 함께 실행해 리턴 결과를 비교한다.', query: { sub: 'rdf', set: 'sample', part: 'infer', run: '1' } },
    { label: 'SPARQL', body: 'SPARQL 을 적어 실행하고, DB 가 바꾼 SQL 까지 본다.', query: { sub: 'rdf', set: 'sample', part: 'sparql' } },
  ] as TourStep[],
}

/** 안쪽 나눔 아래의 「이전 · 다음」 */
export const NAV = { prev: '이전', next: '다음', aria: '공통의 앞뒤 나눔' }
