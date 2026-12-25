/**
 * Graph › 공통이 읽는 Property Graph 예제 API — 읽기 둘뿐이다(세트의 정의와 건수 · 대표 질의의 문장).
 * 예제를 만들거나 지우거나 실행하는 호출은 여기에 없다. 서버에 이 API 가 없거나 실패하면 부르는 쪽이 한 줄로 알린다.
 */
import { api } from '@/lib/api'

export interface CxKind { kind: string; label: string; n: number; src?: string; dst?: string }
export interface CxSet {
  id: string; label: string; desc: string; exists: boolean; graph_name: string
  counts: { nodes: number; edges: number }
  kinds: { nodes: CxKind[]; edges: CxKind[] }
  ddl: string
}
export interface CxQuery { index: number; key: string; title: string; question: string; expect: number; pgq: string; sql: string }

/** 세트의 정의와 건수 — 건수는 바뀔 수 있어 부를 때마다 읽는다 */
export const getSets = () => api.get<{ sets?: CxSet[] }>('/api/pgx/meta').then((r) => r.data.sets ?? [])

// 대표 질의의 문장은 서버의 코드에 있어 화면이 떠 있는 동안 바뀌지 않는다 — 세트마다 한 번만 읽는다(실패한 것은 남기지 않는다)
const queryCache = new Map<string, Promise<CxQuery[]>>()
export function getQueries(set: string): Promise<CxQuery[]> {
  let hit = queryCache.get(set)
  if (!hit) {
    hit = api.get<{ queries?: CxQuery[] }>('/api/pgx/queries', { params: { set } }).then((r) => r.data.queries ?? [])
    hit.catch(() => { queryCache.delete(set) })
    queryCache.set(set, hit)
  }
  return hit
}

/** 문장의 줄 수 */
export const lineCount = (code: string) => code.trim().split('\n').length
