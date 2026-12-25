import { defineStore } from 'pinia'

/** 화면 사이의 넘김 — 긴 쿼리를 주소에 싣지 않는다. `put` 이 돌려준 키를 주소(`&from=live&h=<키>`)에 싣고, 받는 화면이 `take` 로 한 번 꺼낸다. */
export type HandoffKind = 'sql' | 'question' | 'sparql'
export interface Handoff { text: string; back: string; depth?: number }
type Entry = Handoff & { h: string; kind: HandoffKind }

const KEY = 'db26ai.handoff'
const KEEP = 10

export const useHandoffStore = defineStore('handoff', () => {
  let entries: Entry[] = []
  try { entries = JSON.parse(sessionStorage.getItem(KEY) ?? '[]') } catch { /* 저장소를 못 쓰거나 깨진 값 */ }
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(entries)) } catch { /* 저장소를 못 쓰면 메모리에만 */ } }

  function put(kind: HandoffKind, payload: Handoff): string {
    const h = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`
    entries = [...entries, { h, kind, ...payload }].slice(-KEEP)
    save()
    return h
  }
  function take(h: string, kind: HandoffKind): Handoff | null {
    const hit = entries.find((e) => e.h === h && e.kind === kind)
    if (!hit) return null
    entries = entries.filter((e) => e !== hit)
    save()
    return { text: hit.text, back: hit.back, depth: hit.depth }
  }
  return { put, take }
})
