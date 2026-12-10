/**
 * 근거 따라가기(2026-12-10) — 답 속의 근거 번호 `[1]` · `[1][3]` · `[1, 3]` · `【1】` 을 누를 수 있는 단추로 바꾼다.
 * 번호는 응답 `chunks` 의 순서(1부터)다 — 서버가 프롬프트의 조각마다 같은 번호를 달아 LLM 에게 준다(`rag_context`).
 * 단추의 글(문서 · 쪽)은 LLM 이 적은 것이 아니라 조각의 데이터에서 만든다. 조각 수를 넘는 번호는 글 그대로 둔다.
 */
export interface CiteTarget { source_file: string; page_num: number }

// 【1】 · 【1†L3-L5】 도 읽는다 — gpt-oss-120b 는 [1] 처럼 적으라고 해도 【1】 로 적는다(2026-12-10 실측). 서버의 _CITE_RE 와 같은 식
const RE = /[[【](\d{1,2}(?:\s*[,·]\s*\d{1,2})*)(?:†[^\]】]*)?[\]】]/g

/** 파일 이름 → 단추에 들어갈 짧은 이름(확장자를 떼고 12자까지) */
export function shortDoc(name: string): string {
  const base = (name || '문서').replace(/\.[A-Za-z0-9]{2,5}$/, '')
  return base.length > 12 ? `${base.slice(0, 12)}…` : base
}

export function linkCitations(html: string, chunks: CiteTarget[]): string {
  if (!html || !chunks.length || typeof document === 'undefined') return html
  const tpl = document.createElement('template')
  tpl.innerHTML = html
  const multiDoc = new Set(chunks.map((c) => c.source_file)).size > 1
  const walker = document.createTreeWalker(tpl.content, NodeFilter.SHOW_TEXT)
  const nodes: Text[] = []
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    if (!(n as Text).parentElement?.closest('code, pre, a, button')) nodes.push(n as Text)
  }
  for (const node of nodes) {
    const text = node.data
    RE.lastIndex = 0
    if (!RE.test(text)) continue
    RE.lastIndex = 0
    const frag = document.createDocumentFragment()
    let last = 0
    for (let m = RE.exec(text); m; m = RE.exec(text)) {
      const nums = m[1].split(/[,·]/).map((x) => Number(x.trim()))
      if (!nums.every((k) => k >= 1 && k <= chunks.length)) continue   // 근거 번호가 아니다([2024] 같은 것) — 글 그대로
      frag.append(text.slice(last, m.index))
      for (const k of nums) {
        const c = chunks[k - 1]
        const b = document.createElement('button')
        b.type = 'button'
        b.className = 'cite-chip'
        b.dataset.cite = String(k)
        b.title = `${c.source_file} p.${c.page_num} — 누르면 아래의 그 조각으로 간다`
        b.textContent = `${k} · ${multiDoc ? `${shortDoc(c.source_file)} ` : ''}p.${c.page_num}`
        frag.append(b)
      }
      last = m.index + m[0].length
    }
    frag.append(text.slice(last))
    node.replaceWith(frag)
  }
  return tpl.innerHTML
}
