/**
 * ④ 2D 구성도의 그리기 규칙 (2026-11-30) — 수집된 리소스·관계를 "무엇을 선으로, 무엇을 상자로, 무엇을 접을지" 로 나눈다.
 *
 * 관계에는 무게가 있다. 전부 같은 선으로 그리면 밀접한 관계 7건이 포함 관계 46건에 묻힌다(실제 환경 실측).
 *   ① 기댄다(선)        USES · ACL_ALLOWS · GRANTS_ACCESS · MANAGED_BY — 끊기면 동작이 안 되거나, 누가 만들었는지
 *   ② 안에 있다(상자)   IN_SUBNET · IN_VAULT · IN_VCN — 선이 아니라 상자 안의 상자
 *   ③ 부속(접힘)        라우트 테이블·게이트웨이·보안 목록·공인 IP… — 있지만 보통 묻지 않는다. 기본은 "부속 N개" 한 칸
 *   ④ 관리용 분류       프로젝트·컴파트먼트 — 그래프의 선이 아니다. 프로젝트는 필터 버튼
 * 이 분류는 화면의 판단이다. 데이터(관계 종류)의 정본은 수집 쪽 계약이고, 여기는 그것을 어떻게 보일지만 정한다.
 */
import type { EnvEdge, EnvNode } from './graph'

export type Family = 'compute' | 'data' | 'network' | 'security' | 'storage' | 'etc'
export const FAMILIES: { key: Family; label: string; colorVar: string }[] = [
  { key: 'compute', label: '컴퓨트', colorVar: '--cat-5' },
  { key: 'data', label: '데이터', colorVar: '--cat-1' },
  { key: 'network', label: '네트워크', colorVar: '--cat-2' },
  { key: 'security', label: '보안', colorVar: '--cat-4' },
  { key: 'storage', label: '저장소', colorVar: '--cat-3' },
  { key: 'etc', label: '관리·기타', colorVar: '--cat-7' },
]
export const FAMILY_COLOR = Object.fromEntries(FAMILIES.map((f) => [f.key, f.colorVar])) as Record<Family, string>

const FAMILY_OF: Record<string, Family> = {
  Instance: 'compute',
  AutonomousDatabase: 'data', DbSystem: 'data',
  Vcn: 'network', Subnet: 'network', LoadBalancer: 'network', Drg: 'network', InternetGateway: 'network', NatGateway: 'network', ServiceGateway: 'network',
  RouteTable: 'network', SecurityList: 'network', NetworkSecurityGroup: 'network', DHCPOptions: 'network', PublicIp: 'network', PrivateIp: 'network', Vnic: 'network',
  DnsResolver: 'network', DnsView: 'network', CustomerDnsZone: 'network',
  Vault: 'security', VaultSecret: 'security', Key: 'security', Policy: 'security', DynamicGroup: 'security',
  Bucket: 'storage', Volume: 'storage', BootVolume: 'storage',
}
export const familyOf = (type?: string | null): Family => FAMILY_OF[type ?? ''] ?? 'etc'

export const TYPE_LABEL: Record<string, string> = {
  Instance: 'VM', AutonomousDatabase: 'Autonomous DB', DbSystem: 'DB 시스템', Vcn: 'VCN', Subnet: '서브넷', LoadBalancer: '로드밸런서', Drg: 'DRG',
  InternetGateway: '인터넷 게이트웨이', NatGateway: 'NAT 게이트웨이', ServiceGateway: '서비스 게이트웨이', RouteTable: '라우트 테이블', SecurityList: '보안 목록',
  NetworkSecurityGroup: 'NSG', DHCPOptions: 'DHCP 옵션', PublicIp: '공인 IP', PrivateIp: '사설 IP', Vnic: 'VNIC', DnsResolver: 'DNS 리졸버', DnsView: 'DNS 뷰',
  CustomerDnsZone: 'DNS 존', Vault: 'Vault', VaultSecret: '시크릿', Key: '암호화 키', Policy: '정책', DynamicGroup: '동적 그룹', Bucket: '버킷',
  Volume: '블록 볼륨', BootVolume: '부트 볼륨', OrmStack: 'RM 스택', LogGroup: '로그 그룹', TagNamespace: '태그 네임스페이스', TagDefault: '태그 기본값',
}
export const typeLabel = (type?: string | null) => TYPE_LABEL[type ?? ''] ?? type ?? ''

/** ① 기댄다 — 선으로 그리는 관계와 그 짧은 이름 */
export const DEPEND_LABEL: Record<string, string> = { USES: '쓴다', ACL_ALLOWS: '접속 허용', GRANTS_ACCESS: '권한 부여', MANAGED_BY: '관리' }
/** 부속이라도 이 관계의 한쪽이면 접지 않고 내보인다(MANAGED_BY 는 "누가 만들었나" 라 부속을 끌어내지 않는다) */
const PROMOTE = new Set(['USES', 'ACL_ALLOWS', 'GRANTS_ACCESS'])
/** ② 안에 있다 — 앞에 있을수록 가까운 상자 */
const CONTAIN_ORDER = ['IN_SUBNET', 'IN_VAULT', 'IN_VCN']
/** ③ 부속 — 기본으로 접는 종류 */
const PART_TYPES = new Set([
  'RouteTable', 'SecurityList', 'DHCPOptions', 'InternetGateway', 'NatGateway', 'ServiceGateway', 'NetworkSecurityGroup', 'Drg',
  'PublicIp', 'PrivateIp', 'Vnic', 'BootVolume', 'Volume', 'VaultSecret', 'Key', 'DnsResolver', 'DnsView', 'CustomerDnsZone', 'TagNamespace', 'TagDefault',
])
/** 부속을 펼쳤을 때 흐린 선으로 보이는 관계 */
const FAINT = new Set(['ATTACHED_TO', 'PROTECTED_BY'])

export interface MapNode {
  id: string; kind: 'leaf' | 'box' | 'summary'; label: string; family: Family; parent?: string
  running: boolean; borrowed: boolean; w: number; h: number
  x: number; y: number      // 가운데 좌표 — 상자는 Cytoscape 가 안의 것들로부터 스스로 잡는다
}
export interface MapEdge { id: string; source: string; target: string; rel: string; label: string; faint: boolean; ancestor: boolean }
export interface MapModel {
  key: string; nodes: MapNode[]; edges: MapEdge[]
  stats: { shown: number; folded: number; depend: number; boxed: number; borrowed: number }
}

const clip = (s: string, n = 30) => (s.length > n ? `${s.slice(0, n - 1)}…` : s)
/** 글자 폭 어림(11px 기준) — 한글·한자는 영문의 두 배쯤 */
const textWidth = (s: string) => [...s].reduce((w, ch) => w + (ch.charCodeAt(0) > 255 ? 11 : 6.4), 0)
const boxWidth = (label: string) => Math.max(76, Math.ceil(Math.max(...label.split('\n').map(textWidth))) + 22)

export function buildMap(all: EnvNode[], allEdges: EnvEdge[], opt: { project: string; showParts: boolean; aspect?: number }): MapModel {
  const res = new Map<string, EnvNode>()
  for (const n of all) if (n.kind === 'resource' && n.type !== 'Compartment') res.set(n.id, n)
  const rel = allEdges.filter((e) => e.kind === 'relates' && e.type !== 'IN_COMPARTMENT' && e.source !== e.target && res.has(e.source) && res.has(e.target))

  const parentOf = new Map<string, string>()
  for (const t of CONTAIN_ORDER) for (const e of rel) if (e.type === t && !parentOf.has(e.source)) parentOf.set(e.source, e.target)
  const hostOf = new Map<string, string>()
  for (const e of rel) if (e.type === 'ATTACHED_TO' && !hostOf.has(e.source)) hostOf.set(e.source, e.target)
  const promoted = new Set<string>()
  for (const e of rel) if (PROMOTE.has(e.type)) { promoted.add(e.source); promoted.add(e.target) }

  const isPart = (n: EnvNode) => PART_TYPES.has(n.type ?? '') && !promoted.has(n.id)
  const inScope = (n: EnvNode) => !opt.project || n.project === opt.project
  const ancestors = (id: string): string[] => {
    const out: string[] = []; const seen = new Set([id])
    for (let cur = parentOf.get(id); cur && !seen.has(cur); cur = parentOf.get(cur)) { out.push(cur); seen.add(cur) }
    return out
  }

  // 1) 고른 프로젝트의 주요 리소스  2) 그것이 기대거나 그것에 기대는 다른 프로젝트 리소스  3) 그 모두를 담은 상자들
  const visible = new Set<string>()
  for (const n of res.values()) if (inScope(n) && !isPart(n)) visible.add(n.id)
  if (opt.project) {
    for (const e of rel) {
      if (!(e.type in DEPEND_LABEL)) continue
      const s = res.get(e.source)!, t = res.get(e.target)!
      if (inScope(s) && !isPart(s) && !isPart(t)) visible.add(t.id)
      if (inScope(t) && !isPart(t) && !isPart(s)) visible.add(s.id)
    }
  }

  // 부속: 펼치면 제 상자(없으면 붙은 리소스의 상자) 안에 작은 노드로, 접으면 상자마다 "부속 N개" 한 칸
  const partParent = new Map<string, string | undefined>()
  const summary = new Map<string, number>()      // 상자 id('' = 바깥) → 접힌 부속 수
  const attached = new Map<string, number>()     // 주요 리소스 id → 붙어 있는 접힌 부속 수
  let folded = 0
  for (const n of res.values()) {
    if (!inScope(n) || !isPart(n)) continue
    const host = hostOf.get(n.id)
    const hostNode = host ? res.get(host) : undefined
    const home = parentOf.get(n.id) ?? (host ? parentOf.get(host) : undefined)
    if (opt.showParts) { visible.add(n.id); partParent.set(n.id, home); continue }
    folded++
    if (!parentOf.has(n.id) && hostNode && !isPart(hostNode) && visible.has(hostNode.id)) attached.set(hostNode.id, (attached.get(hostNode.id) ?? 0) + 1)
    else summary.set(home ?? '', (summary.get(home ?? '') ?? 0) + 1)
  }
  for (const id of [...visible]) for (const a of ancestors(id)) visible.add(a)
  for (const [box] of summary) if (box) { visible.add(box); for (const a of ancestors(box)) visible.add(a) }
  for (const p of partParent.values()) if (p) { visible.add(p); for (const a of ancestors(p)) visible.add(a) }

  const parentFor = (id: string) => (partParent.has(id) ? partParent.get(id) : parentOf.get(id))
  const boxes = new Set<string>()
  for (const id of visible) { const p = parentFor(id); if (p && visible.has(p)) boxes.add(p) }
  for (const [box] of summary) if (box) boxes.add(box)

  const nodes: MapNode[] = []
  let borrowed = 0, boxed = 0
  for (const id of visible) {
    const n = res.get(id)!
    const isBox = boxes.has(id)
    const p = parentFor(id)
    const lent = !!opt.project && n.project !== opt.project
    if (lent) borrowed++
    if (p && visible.has(p)) boxed++
    const extra = attached.get(id)
    const label = isBox
      ? `${clip(n.name, 34)}  ·  ${typeLabel(n.type)}`
      : `${clip(n.name)}\n${typeLabel(n.type)}${n.running ? ' · 켜짐' : ''}${extra ? ` · 부속 ${extra}` : ''}`
    nodes.push({
      id, kind: isBox ? 'box' : 'leaf', label, family: familyOf(n.type), parent: p && visible.has(p) ? p : undefined,
      running: !!n.running, borrowed: lent, w: boxWidth(label), h: 42, x: 0, y: 0,
    })
  }
  for (const [box, count] of summary) {
    const label = box ? `부속 ${count}개` : `그 밖의 부속 ${count}개`
    nodes.push({ id: `sum:${box}`, kind: 'summary', label, family: 'etc', parent: box || undefined, running: false, borrowed: false, w: boxWidth(label) + 8, h: 28, x: 0, y: 0 })
  }

  const edges: MapEdge[] = []
  const seen = new Set<string>()
  // "A 가 B 를 쓴다" 와 "B 가 A 의 접속을 허용한다" 는 한 쌍의 이야기다 — 선 두 개가 겹쳐 글자가 가려지므로 하나로 그린다
  const uses = new Set(rel.filter((e) => e.type === 'USES').map((e) => `${e.source}|${e.target}`))
  const allows = new Set(rel.filter((e) => e.type === 'ACL_ALLOWS').map((e) => `${e.target}|${e.source}`))
  for (const e of rel) {
    if (e.type === 'ACL_ALLOWS' && uses.has(`${e.target}|${e.source}`)) continue
    const depend = e.type in DEPEND_LABEL
    if (!depend && !(opt.showParts && FAINT.has(e.type))) continue
    if (!visible.has(e.source) || !visible.has(e.target)) continue
    const id = `${e.source}|${e.target}|${e.type}`
    if (seen.has(id)) continue
    seen.add(id)
    const nested = ancestors(e.source).includes(e.target) || ancestors(e.target).includes(e.source)
    const both = e.type === 'USES' && allows.has(`${e.source}|${e.target}`)
    edges.push({ id, source: e.source, target: e.target, rel: e.type, label: both ? '쓴다 · 접속 허용됨' : (depend ? DEPEND_LABEL[e.type] : ''), faint: !depend, ancestor: nested })
  }

  place(nodes, opt.aspect ?? 1.5)
  return {
    key: `${opt.project}|${opt.showParts}|${nodes.map((n) => n.id).sort().join(',')}|${edges.length}`,
    nodes, edges,
    stats: { shown: nodes.filter((n) => n.kind !== 'summary').length, folded, depend: edges.filter((e) => !e.faint).length, boxed, borrowed },
  }
}

// ── 배치: 힘으로 밀고 당기지 않고 **상자 채우기**로 자리를 정한다 ──
// 구성도는 같은 데이터면 늘 같은 자리에 있어야 읽힌다. 힘 배치(fcose)는 23개 노드에 1,150×990 을 써서 화면의 절반이 비었다(2026-11-30 실측).
// 규칙: 상자 안은 왼쪽 위부터 줄을 채우고(큰 상자 먼저, 그다음 종류 순), 상자가 아닌 것들은 한 덩어리로 모아 상자 옆에 둔다.
const PAD = 16, GAP = 14, LABEL_H = 22
interface Sz { w: number; h: number }
interface Pt { x: number; y: number }

function flow(items: { id: string; w: number; h: number }[], ratio: number): { size: Sz; at: Map<string, Pt> } {
  const at = new Map<string, Pt>()
  if (!items.length) return { size: { w: 0, h: 0 }, at }
  const area = items.reduce((a, i) => a + (i.w + GAP) * (i.h + GAP), 0)
  const target = Math.max(...items.map((i) => i.w), Math.sqrt(area * ratio))
  let x = 0, y = 0, rowH = 0, W = 0
  for (const i of items) {
    if (x > 0 && x + i.w > target) { x = 0; y += rowH + GAP; rowH = 0 }
    at.set(i.id, { x, y })
    x += i.w + GAP; rowH = Math.max(rowH, i.h); W = Math.max(W, x - GAP)
  }
  return { size: { w: W, h: y + rowH }, at }
}

/** 줄바꿈 폭을 몇 가지로 해 보고, 결과의 가로세로 비가 원하는 값에 가장 가까운 것을 고른다 */
function fitFlow(items: { id: string; w: number; h: number }[], aspect: number) {
  let best = flow(items, aspect)
  let gap = Infinity
  for (const r of [0.5, 0.8, 1.2, 1.7, 2.4, 3.4, 5, 8]) {
    const f = flow(items, r)
    const d = Math.abs(Math.log(f.size.w / Math.max(1, f.size.h) / aspect))
    if (d < gap) { gap = d; best = f }
  }
  return best
}

function place(nodes: MapNode[], aspect: number) {
  const kids = new Map<string, MapNode[]>()
  for (const n of nodes) { const k = n.parent ?? ''; if (!kids.has(k)) kids.set(k, []); kids.get(k)!.push(n) }
  const famRank = (n: MapNode) => (n.kind === 'summary' ? 99 : FAMILIES.findIndex((f) => f.key === n.family))
  const size = new Map<string, Sz>()
  const inner = new Map<string, number>()      // 상자 안 내용의 폭 — 이름표가 더 길면 내용을 가운데에 둔다(Cytoscape 가 그렇게 그린다)
  const rel = new Map<string, Pt>()      // 부모의 내용 영역 왼쪽 위 기준

  function pack(parent: string, ratio: number): Sz {
    const all = kids.get(parent) ?? []
    const boxes = all.filter((n) => n.kind === 'box')
    const loose = all.filter((n) => n.kind !== 'box').sort((a, b) => famRank(a) - famRank(b) || a.label.localeCompare(b.label))
    for (const b of boxes) {
      const c = pack(b.id, 1.7)
      const w = Math.max(c.w + 2 * PAD, boxWidth(b.label))
      size.set(b.id, { w, h: c.h + 2 * PAD + LABEL_H }); inner.set(b.id, c.w)
      b.w = w - 2 * PAD      // Cytoscape 의 min-width 는 안쪽 폭이다
    }
    for (const n of loose) size.set(n.id, { w: n.w, h: n.h })
    boxes.sort((a, b) => size.get(b.id)!.w * size.get(b.id)!.h - size.get(a.id)!.w * size.get(a.id)!.h)
    const item = (n: MapNode) => ({ id: n.id, ...size.get(n.id)! })
    if (!boxes.length) { const f = fitFlow(loose.map(item), ratio); for (const [id, p] of f.at) rel.set(id, p); return f.size }
    // 상자가 아닌 것들은 한 덩어리로 — 큰 상자 옆에 한 줄로 늘어서면 줄 높이만 낭비한다
    const block = fitFlow(loose.map(item), 1)
    const top = fitFlow([...boxes.map(item), ...(loose.length ? [{ id: '\u0000loose', ...block.size }] : [])], ratio)
    for (const b of boxes) rel.set(b.id, top.at.get(b.id)!)
    const o = top.at.get('\u0000loose')
    if (o) for (const [id, p] of block.at) rel.set(id, { x: o.x + p.x, y: o.y + p.y })
    return top.size
  }
  function assign(parent: string, ox: number, oy: number) {
    for (const n of kids.get(parent) ?? []) {
      const r = rel.get(n.id), s = size.get(n.id)
      if (!r || !s) continue
      if (n.kind === 'box') assign(n.id, ox + r.x + (s.w - (inner.get(n.id) ?? 0)) / 2, oy + r.y + LABEL_H + PAD)
      else { n.x = ox + r.x + s.w / 2; n.y = oy + r.y + s.h / 2 }
    }
  }
  pack('', aspect)
  assign('', 0, 0)
}
