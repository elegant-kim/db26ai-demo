import { defineStore } from 'pinia'
import { ref } from 'vue'
import { emptyBook, type Decision, type ExachkChoice, type FindingBook, type ManualFinding } from '@/lib/perfFindings'
import type { ReportPrefs } from '@/lib/perfReport'

const KEY = 'db26ai.perf.findings'
const KEEP = 20          // 자료 몇 벌까지 기억하나 — 오래된 것부터 버린다

/**
 * 2.진단결과에서 사람이 정한 것(채택 · 기각 · 직접 추가 · EXAchk 고르기) — 자료 한 벌의 지문(lib/perfFindings fingerprint)마다.
 * 자료(화면 정의)는 1.분석의 스토어가 메모리에만 들고 새로 고치면 사라진다. 사람이 정한 것은 이 브라우저(localStorage)에 남겨
 * 같은 자료를 다시 넣으면 돌아오게 한다 — 남는 것은 지문(해시)과 항목 id · 사람이 쓴 글뿐이고 서버에는 아무것도 가지 않는다.
 */
export const usePerfFindingsStore = defineStore('perfFindings', () => {
  const books = ref<Record<string, FindingBook>>(load())

  function load(): Record<string, FindingBook> {
    try {
      const v = JSON.parse(localStorage.getItem(KEY) || '{}')
      return v && typeof v === 'object' ? v : {}
    } catch { return {} }
  }
  function save() {
    const keep = Object.entries(books.value).sort((a, b) => b[1].at - a[1].at).slice(0, KEEP)
    books.value = Object.fromEntries(keep)
    try { localStorage.setItem(KEY, JSON.stringify(books.value)) } catch { /* 가득 찼으면 이번 화면에서만 */ }
  }
  function book(fp: string): FindingBook {
    return books.value[fp] ?? emptyBook()
  }
  function edit(fp: string, fn: (b: FindingBook) => void) {
    const b = books.value[fp] ?? emptyBook()
    fn(b)
    b.at = Date.now()
    books.value = { ...books.value, [fp]: b }
    save()
  }

  /** 같은 것을 다시 누르면 정하지 않은 것으로 돌린다 */
  function decide(fp: string, id: string, d: Decision) {
    edit(fp, (b) => { if (b.decisions[id] === d) delete b.decisions[id]; else b.decisions[id] = d })
  }
  function addManual(fp: string, f: Omit<ManualFinding, 'id'>) {
    edit(fp, (b) => {
      const n = b.manual.reduce((m, x) => Math.max(m, Number(x.id.split(':')[1]) || 0), 0) + 1
      const id = `manual:${n}`
      b.manual.push({ ...f, id })
      b.decisions[id] = 'adopt'          // 직접 쓴 것은 채택한 것으로 시작한다
    })
  }
  function updateManual(fp: string, f: ManualFinding) {
    edit(fp, (b) => { const i = b.manual.findIndex((x) => x.id === f.id); if (i >= 0) b.manual[i] = { ...f } })
  }
  function removeManual(fp: string, id: string) {
    edit(fp, (b) => { b.manual = b.manual.filter((x) => x.id !== id); delete b.decisions[id] })
  }
  function chooseExachk(fp: string, id: string, c: ExachkChoice) {
    edit(fp, (b) => { b.exachk[id] = { ...c } })
  }
  /** 3.보고서의 설정 — 바꾼 것만 덮어쓴다(undefined 는 지운다) */
  function setReport(fp: string, patch: Partial<ReportPrefs>) {
    edit(fp, (b) => {
      const r: Record<string, unknown> = { ...(b.report ?? {}) }
      for (const [k, v] of Object.entries(patch)) { if (v === undefined) delete r[k]; else r[k] = v }
      b.report = r as ReportPrefs
    })
  }
  /** 이 자료에 대해 정한 것을 모두 지운다 — 3.보고서의 설정(제목 · 메모 · 별칭 …)은 남긴다 */
  function reset(fp: string) {
    const keep = books.value[fp]?.report
    const next = { ...books.value }
    delete next[fp]
    if (keep) next[fp] = { ...emptyBook(), report: keep }
    books.value = next
    save()
  }

  return { books, book, decide, addManual, updateManual, removeManual, chooseExachk, setReport, reset }
})
