import { api } from './api'
import { postSse } from '@/composables/useSse'
import { fromDualityRelational, type Rows } from './normalize'
import type { Step } from './types/steps'

export const ORDER_VIEW = 'JDV_ORDER_DV'

export type DualityDoc = Record<string, unknown>
export interface OrderItem { itemId: number; lineNo: number; quantity: number; unitPrice: number; product?: { productId: number; name?: string; category?: string } }
export interface OrderDoc {
  _id: number
  orderDate?: string
  status?: string
  customer?: { customerId: number; firstName?: string; lastName?: string; city?: string }
  items?: OrderItem[]
  _metadata?: { etag?: string; asof?: string }
}

export interface DualityView { name: string; status: string }
export interface ActionResult { success: boolean; message?: string; error?: string; sql_executed?: string; views?: DualityView[] }

export interface StructTable {
  table_name: string; table_number: number; parent_table_number: number | null; root_table: boolean; relationship: string | null
  allow_insert: boolean; allow_update: boolean; allow_delete: boolean; read_only: boolean
}
export interface StructLink { parent_table_name: string; child_table_name: string; from_column: string; to_column: string; join_type: string; key_name: string | null }
export interface StructColumn {
  table_name: string; table_number: number; column_name: string; data_type: string; json_key_name: string | null
  allow_update: boolean; read_only: boolean; primary_key: boolean; etag: boolean
}
export interface Structure {
  view_name: string; tables: StructTable[]; links: StructLink[]; columns: StructColumn[]
  json_schema: string | null; json_schema_error: string | null; ddl: string; sql_executed: string
}

export interface CompareResult {
  relational: Rows
  relationalTables: number
  jsonSql?: string
  jsonDocs: DualityDoc[] | null
  jsonElapsed: number | null
  jsonError?: string
}

export interface DocSummary { id: string; summary: string }
export interface DocResult { success: boolean; document: DualityDoc; document_text: string; etag?: string | null; sql_executed?: string }
export interface Change { table: string; pk: number; kind: 'updated' | 'inserted' | 'deleted'; column: string | null; before: unknown; after: unknown }
export interface WriteResult {
  success: boolean; message?: string; error?: string; sql_executed?: string
  changes?: Change[]; document?: DualityDoc | null; new_etag?: string | null
}

export const getDualityViews = () => api.get<ActionResult>('/api/duality/views').then((r) => r.data)
export const manageDuality = (kind: 'create-views' | 'drop-views' | 'reseed') => api.post<ActionResult>(`/api/duality/${kind}`).then((r) => r.data)
export const getStructure = (view_name: string) => api.get<Structure>('/api/duality/structure', { params: { view_name } }).then((r) => r.data)

export async function compareDuality(view_name: string, limit: number): Promise<CompareResult> {
  const { data } = await api.post('/api/duality/compare', { view_name, limit })
  return {
    relational: fromDualityRelational(data),
    relationalTables: data.relational_tables ?? 1,
    jsonSql: data.json_sql,
    jsonDocs: Array.isArray(data.json_data) ? data.json_data : null,
    jsonElapsed: data.json_elapsed ?? null,
    jsonError: data.json_error,
  }
}

export const listDualityDocs = (view_name: string) =>
  api.post<{ success: boolean; docs: DocSummary[]; sql_executed?: string }>('/api/duality/docs', { view_name }).then((r) => r.data)
export const fetchDualityDoc = (view_name: string, doc_id: string) =>
  api.post<DocResult>('/api/duality/doc', { view_name, doc_id }).then((r) => r.data)
export const writeDualityDoc = (kind: 'update' | 'insert', view_name: string, doc_json: DualityDoc) =>
  api.post<WriteResult>(`/api/duality/doc/${kind}`, { view_name, doc_json }).then((r) => r.data)
export const deleteDualityDoc = (view_name: string, doc_id: string) =>
  api.post<WriteResult>('/api/duality/doc/delete', { view_name, doc_id }).then((r) => r.data)

/** ETag 시뮬레이션 — SSE(step · done · error). 단계는 DB 에서 끝나는 대로 온다 */
export function runEtagSimulation(view_name: string, on: { step: (s: Step) => void; done: () => void; error: (message: string) => void }): Promise<void> {
  return postSse('/api/duality/etag-simulation', { view_name }, (type, data) => {
    if (type === 'step') on.step(data as Step)
    else if (type === 'done') on.done()
    else if (type === 'error') on.error(String(data?.message ?? data?.error ?? '시뮬레이션 실패'))
  })
}

// === 빠른 수정 (편집 칸의 JSON 을 고친다 — 저장은 사용자가) ===

export type QuickEdit = 'qty' | 'add' | 'remove' | 'city'
export const QUICK_EDITS: { id: QuickEdit; label: string }[] = [
  { id: 'qty', label: '첫 품목 수량 +1' },
  { id: 'add', label: '품목 추가' },
  { id: 'remove', label: '첫 품목 삭제' },
  { id: 'city', label: 'customer.city 수정(읽기 전용)' },
]
const PRODUCT_IDS = [13, 14, 15, 16, 17, 18, 19, 20]

/** 주문 문서를 고친 새 문서. 할 수 없으면 Error. */
export function quickEdit(doc: OrderDoc, kind: QuickEdit): OrderDoc {
  const next = JSON.parse(JSON.stringify(doc)) as OrderDoc
  const items = next.items ?? []
  if (kind === 'city') {
    if (!next.customer) throw new Error('문서에 customer 가 없습니다.')
    next.customer.city = next.customer.city === 'Seoul' ? 'Busan' : 'Seoul'
    return next
  }
  if (kind === 'add') {
    const line = Math.max(0, ...items.map((i) => i.lineNo ?? 0)) + 1
    const used = new Set(items.map((i) => i.product?.productId))
    const productId = PRODUCT_IDS.find((p) => !used.has(p)) ?? PRODUCT_IDS[0]
    next.items = [...items, { itemId: Number(next._id) * 1000 + line, lineNo: line, quantity: 1, unitPrice: 10, product: { productId } }]
    return next
  }
  if (!items.length) throw new Error('품목이 없습니다.')
  if (kind === 'qty') items[0].quantity = Number(items[0].quantity ?? 0) + 1
  else items.shift()
  next.items = items
  return next
}

/** 새 주문 문서의 초안 — _id 900 은 시드(1~30) 밖 */
export const NEW_ORDER: OrderDoc = {
  _id: 900, orderDate: '2026-01-05T00:00:00', status: 'NEW', customer: { customerId: 3 },
  items: [{ itemId: 900001, lineNo: 1, quantity: 2, unitPrice: 5, product: { productId: 14 } }],
}
