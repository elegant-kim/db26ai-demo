/**
 * Graph › 공통 — 화면의 글 전부 (2026-12-25).
 *
 * 부품(pages/graph/common/)은 그리기만 한다. 문장을 고칠 때는 이 파일만 고친다.
 * Oracle 의 기능 · 표준 · 버전에 관한 문장은 Oracle 문서 · 표준 문서에서 확인한 것만 적는다.
 * 줄마다의 근거(`basis`): doc = 문서로 확인 · measured = 이 DB 에서 실행해 확인(조건을 문장에 함께 적는다).
 * 예는 샘플 환경(가상 회사)의 이름만 쓴다. 다른 제품은 이름이 아니라 구성(「전용 그래프 DB 를 따로 두는 구성」)으로 견주고 성능의 우열을 적지 않는다.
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

/** `백틱` 으로 싼 곳을 가른다 — 부품이 v-html 없이 그리게 */
export function splitCode(text: string): { code: boolean; text: string }[] {
  return text.split('`').map((t, i) => ({ code: i % 2 === 1, text: t })).filter((s) => s.text !== '')
}

// ── RDF 기본 예제에 관한 문장은 여기 한 곳 ───────────────────────────────────
// 기본 예제의 데이터가 바뀌면 이 상수만 고친다. 건수는 화면이 /api/rdf/meta 에서 읽는다.
export const RDF_EXAMPLE = {
  name: 'RDF 기본 예제',
  desc: '지어낸 규범 문서 다섯 건 — 문서 종류의 계층 · 조항 · 근거 관계',
  short: '규범 문서의 트리플',
  /** 「한 가지 사실, 두 가지 표기」 그림의 RDF 쪽이 예제 데이터가 아니라는 표시 */
  factNote: 'RDF 쪽은 같은 사실을 트리플로 옮겨 적은 표기 예시다(RDF 기본 예제의 데이터는 따로 있다).',
  /** 추론 건수에 대한 실측의 조건 */
  measuredWith: '2026-12-17, 트리플 54건의 기본 예제',
}

// ── 그림에 쓰는 샘플 환경의 행 (scripts/seed_env_sample.py 의 가상 회사) ────────
export interface ChainNode { name: string; type: string; typeLabel: string; short: string }
export const CHAIN_NODES: ChainNode[] = [
  { name: 'shop-lb-01', type: 'LoadBalancer', typeLabel: '로드밸런서', short: 'LB' },
  { name: 'shop-vm-web-01', type: 'Instance', typeLabel: 'VM', short: 'VM' },
  { name: 'corp-adb-main', type: 'AutonomousDatabase', typeLabel: 'Autonomous DB', short: 'DB' },
  { name: 'corp-key-main', type: 'Key', typeLabel: '암호화 키', short: 'Key' },
]
export const CHAIN_EDGES = [
  { src: 'shop-lb-01', rel: 'USES', dst: 'shop-vm-web-01' },
  { src: 'shop-vm-web-01', rel: 'USES', dst: 'corp-adb-main' },
  { src: 'corp-adb-main', rel: 'USES', dst: 'corp-key-main' },
]

// ═══ 1. 왜 그래프인가 ════════════════════════════════════════════════════════
export const WHY = {
  lead: {
    text: '관계를 묻는 질문은 JOIN 을 이어 붙이는 대신, 관계를 따라가는 그래프로 적는다.',
    sub: '데이터는 그대로다. 같은 행을 「노드와 간선」 으로 읽는 관점이 하나 더 생긴다.',
  } as Lead,
  questionsTitle: '그래프가 맞는 질문',
  questions: [
    { kind: '영향 범위', text: '이 DB 를 내리면 어디까지 영향이 가는가' },
    { kind: '의존', text: '이 VM 은 무엇에 기대는가' },
    { kind: '경로', text: 'A 에서 B 까지 몇 단계로 이어지는가' },
    { kind: '패턴', text: '쓰는데 접속 허용이 없는 연결은 어느 것인가' },
  ],
  views: {
    title: '같은 데이터, 두 가지 관점',
    subtitle: '테이블의 행 · 노드와 간선',
    tableSide: '테이블로 보면',
    graphSide: '그래프로 보면',
    resourceTable: 'ENV_RESOURCE — 리소스',
    relationTable: 'ENV_RELATION — 관계',
    caption: '샘플 환경(가상 회사)의 리소스 4건과 관계 3건. 왼쪽은 테이블의 행, 오른쪽은 같은 행을 노드와 간선으로 그린 것이다.',
    columnNote: '관계 테이블의 실제 컬럼은 src_ocid · dst_ocid 다. 그림에서는 이름으로 적었다.',
    mapTitle: '행과 그래프의 대응',
    map: [
      { from: 'ENV_RESOURCE 의 행 4건', to: '노드 4개' },
      { from: 'ENV_RELATION 의 행 3건', to: '간선 3개' },
      { from: '컬럼 — resource_type · rel_type', to: '속성' },
    ],
    aria: '로드밸런서 shop-lb-01 이 VM shop-vm-web-01 을 쓰고, 그 VM 이 Autonomous DB corp-adb-main 을 쓰고, 그 DB 가 암호화 키 corp-key-main 을 쓰는 사슬',
  },
  vocab: {
    title: '그래프의 용어',
    subtitle: '노드 · 간선 · 레이블 · 속성 · 경로',
    caption: '용어 다섯 개가 그림의 어디인지 — 번호는 아래 목록과 같다.',
    aria: '노드 두 개와 그 사이의 간선 하나에 노드, 간선, 레이블, 속성, 경로의 자리를 번호로 표시한 그림',
    terms: [
      { term: '노드', en: 'vertex', body: '대상 하나. 테이블의 행 하나다.', example: 'shop-vm-web-01' },
      { term: '간선', en: 'edge', body: '두 노드를 잇는 관계 하나. 방향이 있다.', example: 'shop-vm-web-01 → corp-adb-main' },
      { term: '레이블', en: 'label', body: '노드 · 간선의 종류 이름. 패턴에서 IS 로 고른다.', example: 'oci_resource · relates' },
      { term: '속성', en: 'property', body: '노드 · 간선에 붙는 값. 테이블의 컬럼이다.', example: "rel_type = 'USES'" },
      { term: '경로', en: 'path', body: '간선을 이어 따라간 길. 간선의 수가 단계 수다.', example: 'LB → VM → DB = 2단계' },
    ],
  },
  hops: {
    title: '단계가 늘 때',
    subtitle: '테이블 JOIN · 그래프 패턴',
    table: {
      columns: ['테이블 JOIN', '그래프 패턴'],
      rows: [
        { head: '1단계 — 직접 이어진 것', cells: ['관계 테이블 1 + 리소스 테이블 2, JOIN 2개', '화살표 1개 `(a) -[e]-> (b)`'] },
        { head: '2단계 — 하나 건너 이어진 것', cells: ['관계 테이블 2 + 리소스 테이블 3, JOIN 4개', '화살표 2개 `(x) -[e1]-> (m) -[e2]-> (d)`'] },
        { head: '1~3단계 — 단계 수를 모른다', cells: ['단계 수마다 문장을 쓰고 `UNION ALL`, 또는 재귀 `WITH`', '수량자 하나 `-[e]->{1,3}`'] },
      ],
      foot: '위 두 줄의 테이블 · JOIN 수는 아래 문장에서 센 것이다. 셋째 줄 — Oracle 문서: 길이가 정해지지 않은 패턴은 관계형으로 옮기면 조인 수가 변하는 재귀가 된다.',
    } as CompareTable,
    liveTitle: '2단계 질문의 실제 문장',
    liveNote: '이 앱의 SQL/PGQ 비교 예시 — 리턴 결과는 같다.',
    sqlLabel: '테이블 JOIN',
    pgqLabel: 'SQL/PGQ — MATCH',
    liveFail: '문장을 불러오지 못했습니다. Property Graph › SQL/PGQ 에서 확인할 수 있습니다.',
    /** /api/env/pgq/queries 의 몇 번째 예시인가 — 2단계 질문 */
    liveIndex: 1,
    go: 'SQL/PGQ 에서 실행',
  },
  pointsTitle: '그래프로 적으면 달라지는 것',
  points: [
    { title: '질문의 모양이 문장의 모양', body: '「LB → VM → DB」 를 화살표 그대로 적는다. 중간 테이블의 별칭을 세지 않는다.' },
    { title: '단계가 늘어도 구조가 같다', body: '화살표를 하나 더 그리거나 {1,3} 으로 범위를 적는다.' },
    { title: '관계의 방향과 종류가 조건', body: '「쓴다(USES)」 와 「안에 있다(IN_VCN)」 를 간선의 속성으로 가른다.' },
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
    subtitle: '「shop-vm-web-01 이 corp-adb-main 을 쓴다」',
    pgTitle: 'Property Graph',
    pgUnit: '노드 2 + 간선 1 — 값은 속성으로 붙는다',
    rdfTitle: 'RDF',
    rdfUnit: '트리플 4줄 — 주어 · 술어 · 목적어',
    caption: 'Property Graph 쪽은 샘플 환경의 실제 행이다.',
    pgAria: '레이블 oci_resource 인 노드 shop-vm-web-01 과 corp-adb-main 을 레이블 relates, 속성 rel_type USES 인 간선이 잇는 그림',
    rdfAria: '주어 shop-vm-web-01 에서 술어 uses 로 corp-adb-main, 술어 rdf:type 으로 Instance 를 가리키고, Instance 는 rdfs:subClassOf 로 Compute 를 가리키는 트리플 그림',
    pgNodes: [
      { name: 'shop-vm-web-01', label: 'oci_resource', props: ["resource_type: 'Instance'"] },
      { name: 'corp-adb-main', label: 'oci_resource', props: ["resource_type: 'AutonomousDatabase'"] },
    ],
    pgEdge: { label: 'relates', props: ["rel_type: 'USES'"] },
    pgRows: [
      { caption: 'ENV_RESOURCE — 노드가 되는 행 2건', head: ['display_name', 'resource_type'], rows: [['shop-vm-web-01', 'Instance'], ['corp-adb-main', 'AutonomousDatabase']] },
      { caption: 'ENV_RELATION — 간선이 되는 행 1건', head: ['src', 'rel_type', 'dst'], rows: [['shop-vm-web-01', 'USES', 'corp-adb-main']] },
    ],
    pgNote: '이미 있는 테이블의 행 3건이다 — 그래프를 위해 새로 적는 것은 없다.',
    triples: [
      { s: ':shop-vm-web-01', p: ':uses', o: ':corp-adb-main', vocab: false },
      { s: ':shop-vm-web-01', p: 'rdf:type', o: ':Instance', vocab: false },
      { s: ':corp-adb-main', p: 'rdf:type', o: ':AutonomousDatabase', vocab: false },
      { s: ':Instance', p: 'rdfs:subClassOf', o: ':Compute', vocab: true },
    ],
    tripleHead: ['주어', '술어', '목적어'],
    vocabNote: '마지막 줄은 데이터가 아니라 어휘다 — 같은 트리플 모양으로 적는다.',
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
        { head: '적지 않은 사실', cells: ['적힌 관계만 따라간다', '규칙(RDFS · OWL)으로 새 트리플을 만든다 — 추론'] },
        { head: '전형적인 쓰임', cells: ['영향 범위 · 의존 관계 · 거래 흐름 추적 · 추천', '용어 체계 · 규정과 문서의 관계 · 지식 그래프 · 메타데이터 통합'] },
      ],
    } as CompareTable,
  },
  infer: {
    title: '추론 — RDF 가 하는 일',
    subtitle: '적힌 트리플 + 규칙 → 새 트리플',
    givenLabel: '적힌 트리플',
    ruleLabel: '규칙',
    derivedLabel: '추론으로 생긴 트리플',
    given: [
      [':shop-vm-web-01', 'rdf:type', ':Instance'],
      [':Instance', 'rdfs:subClassOf', ':Compute'],
    ],
    rule: 'RDFS — 하위 종류에 속하면 상위 종류에도 속한다',
    derived: [':shop-vm-web-01', 'rdf:type', ':Compute'],
    caption: '「컴퓨트 자원은 무엇인가」 라는 같은 질의에, 규칙을 붙이면 shop-vm-web-01 이 답에 들어온다. 질의 문장은 바꾸지 않는다.',
    aria: '적힌 트리플 두 줄에 RDFS 규칙을 적용해 shop-vm-web-01 이 Compute 종류라는 새 트리플이 생기는 그림',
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
    { title: '한 DB 에 둘 다', body: `이 앱에서 Property Graph 의 데이터는 OCI 환경의 테이블, RDF 의 데이터는 ${RDF_EXAMPLE.short}.` },
  ] as Point[],
}

// ═══ 3. Oracle 의 그래프 ═════════════════════════════════════════════════════
/** 주 담당 세션이 2026-12-25 에 이 DB(23.26)에서 실행해 3건을 받은 문장 — 글자 그대로 */
export const ONE_STATEMENT_SQL = `SELECT g.src, g.rel_type, g.dst, p.name AS project_name,
       JSON_OBJECT('src' VALUE g.src, 'dst' VALUE g.dst) AS as_json,
       (SELECT c.chunk_id FROM doc_chunks c
         ORDER BY VECTOR_DISTANCE(c.embedding,
                  (SELECT VECTOR_EMBEDDING(MULTILINGUAL_E5_BASE USING g.dst AS data) FROM dual), COSINE)
         FETCH FIRST 1 ROWS ONLY) AS nearest_chunk
FROM GRAPH_TABLE (env_graph
       MATCH (a IS oci_resource) -[e IS relates]-> (b IS oci_resource)
       WHERE e.rel_type = 'USES'
       COLUMNS (a.display_name AS src, a.project_key AS src_project, e.rel_type AS rel_type, b.display_name AS dst)) g
JOIN env_project p ON p.project_key = g.src_project
FETCH FIRST 3 ROWS ONLY`

/** SEM_MATCH 를 부르는 모양 — 자리표시(app/rdf.py 의 match_sql 과 같은 인자 순서) */
export const SEM_MATCH_SHAPE = `SELECT *
FROM TABLE(SEM_MATCH(
  '<SPARQL 문장>',                    -- 리터럴로 적는다
  SEM_MODELS('<그래프>'),
  SEM_RULEBASES('<규칙 묶음>'),        -- NULL 이면 추론 없이
  NULL, NULL, NULL, NULL, NULL, NULL,
  '<네트워크 소유자>', '<네트워크>'))`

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
    pgLiveLabel: '샘플 그래프의 정의',
    pgQueryLabel: '질의 — 1단계 예시',
    rdfLiveLabel: 'RDF 기본 예제를 만든 문장',
    matchLabel: 'SEM_MATCH 의 모양',
    caption: '문장은 이 앱의 샘플 그래프 · RDF 기본 예제의 것을 그대로 불러온 것이다.',
    liveFail: '문장을 불러오지 못했습니다. 각 모델의 「정의」 에서 확인할 수 있습니다.',
    showStatements: '문장 보기',
    hideStatements: '문장 접기',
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
    note: '이 DB(23.26)에서 실행해 확인 — 리턴 결과 3건 (2026-12-25)',
    parts: [
      { tag: 'GRAPH_TABLE', label: '그래프 패턴', body: '「쓴다(USES)」 관계의 양 끝 리소스' },
      { tag: 'JOIN', label: '관계형 조인', body: '프로젝트 테이블에서 프로젝트 이름' },
      { tag: 'JSON_OBJECT', label: 'JSON 생성', body: '양 끝의 이름을 JSON 한 건으로' },
      { tag: 'VECTOR_DISTANCE', label: '벡터 검색', body: '대상의 이름과 가장 가까운 문서 조각' },
    ],
    sqlLabel: '실행한 문장',
    resultLabel: '리턴 결과의 한 건',
    result: [
      ['SRC → DST', 'shop-vm-web-01 —USES→ corp-adb-main'],
      ['PROJECT_NAME', '쇼핑몰 앱'],
      ['AS_JSON', '{"src":"shop-vm-web-01","dst":"corp-adb-main"}'],
      ['NEAREST_CHUNK', '가장 가까운 문서 조각의 번호'],
    ],
  },
  tx: {
    title: '테이블을 고치면 그래프에 바로 보인다',
    subtitle: '같은 트랜잭션 — 복사 · 동기화 단계 없음',
    note: '이 DB(23.26)에서 실행해 확인 (2026-12-25) — SQL Property Graph',
    steps: [
      { label: 'UPDATE 전', value: '0건', body: '새 이름을 GRAPH_TABLE 로 조회' },
      { label: 'UPDATE 후 · 커밋 전', value: '1건', body: '같은 접속에서 같은 조회' },
      { label: 'ROLLBACK 후', value: '0건', body: '되돌리면 그래프에서도 없다' },
    ],
    caption: '테이블 ENV_RESOURCE 의 이름 하나를 고치고, 커밋하기 전에 같은 접속에서 GRAPH_TABLE 로 그 이름을 조회한 건수.',
    aria: '이름을 고치기 전 0건, 고친 뒤 커밋 전 1건, 롤백한 뒤 0건으로 바뀌는 세 단계',
  },
  selectAi: {
    title: '자연어로 묻기',
    body: 'Select AI 는 프로필의 대상에 Property Graph 를 넣으면 자연어 질문에서 SQL/PGQ 문장을 만든다(Autonomous Database).',
    go: 'Property Graph › 질문',
  },
  notes: {
    title: '알아 둘 것',
    subtitle: '문서에 적힌 제한 · 이 DB 에서의 실측',
    pgTitle: 'Property Graph',
    rdfTitle: 'RDF',
    pg: [
      { title: '경로는 길이 한정만', body: '{1,3} 처럼 상한을 적는다. 최단 경로 같은 경로 탐색 목표와 경로 변수는 지원하지 않는다.', basis: 'doc' },
      { title: 'COLUMNS 안의 행 전체 집계는 ORA-49011', body: 'COUNT · SUM 은 바깥 SELECT 에서 한다. 길이 한정 경로 위의 COUNT(e.col) — 단계 수 — 는 된다 (23.26).', basis: 'measured' },
      { title: '모든 것을 잇는 관계는 경로에서 뺀다', body: '모든 리소스가 맺는 관계(컴파트먼트 소속)를 경로에 넣으면 2단계 만에 전부 이어진다. 요소 안 WHERE 로 거른다.', basis: 'measured' },
      { title: '그래프 정의는 고칠 수 없다', body: 'CREATE OR REPLACE 로 다시 정의한다. 메타데이터뿐이라 데이터는 그대로다.', basis: 'doc' },
      { title: 'Select AI 에는 안내문이 필요하다', body: '안내문 없이 6문항 중 정답 0~2개(모델 3종), 안내문을 붙이면 20회 중 19회(gpt-oss-120b, 2026-11-30). 그래프와 테이블을 한 프로필에 넣으면 오류다.', basis: 'measured' },
    ] as Note[],
    rdf: [
      { title: 'Autonomous Database 의 SPARQL 은 Java 가 켜져 있어야 한다', body: 'SEM_MATCH 는 Oracle JVM 이 있어야 실행된다. 켜면 끌 수 없다. 이 DB 는 2026-12-17 에 켰다.', basis: 'doc' },
      { title: '추론 그래프를 만드는 데는 고정 시간이 든다', body: '트리플 36건에서 13~22초(RDFS · OWLPRIME, 23.26). 원본이 바뀌면 INVALID 가 되어 다시 만든다.', basis: 'measured' },
      { title: 'SPARQL 문장은 bind 변수로 넘기지 못한다', body: 'SEM_MATCH 의 문장은 리터럴이어야 한다(ORA-20000).', basis: 'measured' },
      { title: '큰 그래프에서 전이 관계를 끝까지 추론하지 않는다', body: '트리플 약 27,000건에서 25분 안에 끝나지 않았다. 한 단계 관계만 추론하고 여러 단계는 SPARQL 경로로 따라가면 추론 177초, 질의 재실행 23~26ms (2026-12-22).', basis: 'measured' },
      { title: '추론 건수에는 어휘 자체의 트리플이 든다', body: `RDFS 추론 239건 중 예제 이름 공간의 주어는 39건이었다 (${RDF_EXAMPLE.measuredWith}).`, basis: 'measured' },
    ] as Note[],
    foot: '이 데모가 다루지 않는 것 — DB 안의 그래프 알고리즘 패키지(DBMS_OGA, 23ai).',
  },
}

// ═══ 4. 예제 둘러보기 ════════════════════════════════════════════════════════
export interface TourStep { label: string; body: string; query: Record<string, string> }
export const TOUR = {
  lead: {
    text: '예제는 가상 회사의 OCI 환경이다 — 리소스가 노드이고, 리소스 사이의 관계가 간선이다.',
    sub: '이름 · OCID · IP 는 모두 지어낸 것이다. 건수는 지금 DB 의 샘플 환경에서 읽는다.',
  } as Lead,
  env: {
    title: '샘플 환경',
    subtitle: '가상 회사의 OCI 리소스와 관계',
    stats: { resources: '리소스', relations: '관계', projects: '프로젝트', types: '리소스 종류' },
    hints: { resources: '노드 — ENV_RESOURCE 의 행', relations: '간선 — ENV_RELATION 의 행', projects: '소속을 가르는 묶음', types: 'VM · DB · 서브넷 …' },
    projectsTitle: '프로젝트별 리소스',
    relationsTitle: '관계 종류별 건수',
    fail: '샘플 환경의 건수를 읽지 못했습니다.',
  },
  map: {
    title: '「쓴다(USES)」 관계만 그리면',
    subtitle: '샘플 환경의 일부 — 색은 프로젝트',
    caption: '왼쪽이 쓰는 쪽, 오른쪽이 쓰이는 쪽이다. 전체 관계는 Property Graph › 그래프 탐색에서 본다.',
    aria: '샘플 환경에서 사용 관계로 이어진 리소스를 왼쪽에서 오른쪽으로 놓은 그림',
    fail: '샘플 그래프를 읽지 못했습니다.',
    rel: 'USES',
  },
  rdf: {
    title: RDF_EXAMPLE.name,
    stats: { triples: '트리플', rdfs: 'RDFS 추론', owl: 'OWLPRIME 추론' },
    missing: '아직 만들지 않았다 — RDF › 정의에서 만든다.',
    fail: 'RDF 기본 예제의 상태를 읽지 못했습니다.',
    more: '문서 온톨로지(라이브 데모의 문서 세트로 만든 그래프)는 RDF 의 데이터 고르기에서 연다.',
  },
  orderTitle: '보는 순서',
  orderSubtitle: '정의 → 그래프 → 질의',
  open: '열기',
  pgTitle: 'Property Graph',
  pgNote: 'OCI 환경의 테이블 위에 정의한 그래프',
  pg: [
    { label: '정의', body: '그래프를 만든 문장(CREATE PROPERTY GRAPH)과 그래프의 상태.', query: { sub: 'pg', part: 'define' } },
    { label: '그래프 탐색', body: '노드를 누르면 이웃을 펼치고, 그때 실행한 SQL/PGQ 문장을 옆에 보인다. 영향 범위는 1~3단계.', query: { sub: 'pg', part: 'explore' } },
    { label: '질문', body: '자연어 질문 → Select AI 가 만든 SQL/PGQ → 리턴 결과.', query: { sub: 'pg', part: 'ask' } },
    { label: 'SQL/PGQ', body: '같은 질문의 JOIN 문장과 MATCH 문장을 나란히 — 리턴 결과 · 소요 시간 · 실행계획.', query: { sub: 'pg', part: 'pgq', run: '1' } },
  ] as TourStep[],
  rdfTitle: 'RDF',
  rdfSteps: [
    { label: '정의', body: '네트워크 · 그래프 · 추론 그래프의 상태와 만든 문장.', query: { sub: 'rdf', part: 'define' } },
    { label: '그래프 탐색', body: '트리플을 노드와 간선으로. 추론이 더한 간선은 점선이다.', query: { sub: 'rdf', part: 'explore' } },
    { label: '트리플', body: '원본 트리플과 추론으로 생긴 트리플을 따로 본다.', query: { sub: 'rdf', part: 'triples' } },
    { label: '추론', body: '같은 SPARQL 을 규칙 없이 · 규칙과 함께 실행해 리턴 결과를 비교한다.', query: { sub: 'rdf', part: 'infer', run: '1' } },
    { label: 'SPARQL', body: 'SPARQL 을 적어 실행하고, DB 가 바꾼 SQL 까지 본다.', query: { sub: 'rdf', part: 'sparql' } },
  ] as TourStep[],
}

/** 안쪽 나눔 아래의 「이전 · 다음」 */
export const NAV = { prev: '이전', next: '다음', aria: '공통의 앞뒤 나눔' }
