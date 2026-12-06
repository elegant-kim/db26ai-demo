// 매뉴얼 › 사용 설명서 — 문서를 앱 안에서 읽히게 고친다(2026-12-06, ⑥ DB성능관리 설명서와 함께).
// 문서는 GitHub 에서도 그대로 읽히게 쓴다 — 그림은 `img/…` 상대 경로, 문서끼리는 파일 이름(`06_….md#제목`), 앵커는 GitHub 의 규칙.
// 앱에서는 그 셋을 바꾼다: 그림 → /guide-img/…(main.py), 문서 링크 → 같은 화면의 다른 문서, 제목 → 앵커(data-slug).
// 앱 화면으로 가는 링크(`/perf?sub=…`)는 그대로 두고 뷰어가 router 로 연다. 검사: tests/test_guide_docs.py
import { renderMarkdown } from './markdown'
import type { DocMeta } from './guide'

/** docs/guides/img 를 서버가 내보내는 주소 — main.py 의 /guide-img */
export const GUIDE_IMG = '/guide-img/'

/** GitHub 이 제목에 다는 앵커와 같게 — 소문자로, 글자 · 숫자 · 밑줄 · 공백 · 하이픈만 남기고 공백을 하이픈으로.
 *  「4. 따라 하기 2 — 진단결과 보기」 → 「4-따라-하기-2--진단결과-보기」. tests/test_guide_docs.py 의 slug() 가 같은 규칙으로 링크를 검사한다 */
export function slugify(text: string): string {
  return text.trim().toLowerCase().normalize('NFC').replace(/[^\p{L}\p{M}\p{N}\p{Pc} -]/gu, '').replace(/ /g, '-')
}

export function decodePart(s: string): string {
  try { return decodeURIComponent(s).normalize('NFC') } catch { return s.normalize('NFC') }
}

/** 문서 이름(`06_DB성능관리_정기점검.md`) → 목록의 문서. 파일 번호로 찾는다(서버의 화이트리스트가 정본) */
function docOf(name: string, docs: DocMeta[]): DocMeta | undefined {
  const n = decodePart(name)
  return docs.find((d) => d.file && (n === `${d.file}.md` || n.startsWith(`${d.file}_`)))
}

/**
 * 마크다운 → 화면에 넣을 HTML. renderMarkdown(DOMPurify)을 거친 뒤에 고친다 — 붙이는 것은 data-* 와 주소뿐이다.
 * 링크마다 data-app(앱 화면) · data-doc(다른 문서) · data-anchor(제목)를 달고, 클릭은 DocViewer 가 받는다.
 * href 는 새 탭으로 열 때를 위해 앱 주소로 바꿔 둔다(docHref).
 */
export function renderGuideDoc(md: string, docs: DocMeta[], docHref: (key: string, anchor: string) => string,
  sizes: Record<string, [number, number]> = {}): string {
  const tpl = document.createElement('template')
  tpl.innerHTML = renderMarkdown(md)
  const root = tpl.content

  // 제목 → 앵커. 같은 제목이 또 나오면 -1, -2 …(GitHub 과 같다)
  const seen = new Map<string, number>()
  root.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach((h) => {
    const base = slugify(h.textContent ?? '')
    const n = seen.get(base) ?? 0
    seen.set(base, n + 1)
    h.setAttribute('data-slug', n ? `${base}-${n}` : base)
  })

  // 그림 — 주소를 바꾸고, 크기를 알면 자리를 미리 잡는다(늦게 들어온 그림이 본문을 밀어 앵커로 연 제목이 화면 밖으로 가지 않게).
  // 한 줄에 그림 하나면 대체 글을 그림 밑에 적는다(누르면 크게)
  root.querySelectorAll('img').forEach((img) => {
    const src = img.getAttribute('src') ?? ''
    const size = sizes[src]
    if (src.startsWith('img/')) img.setAttribute('src', GUIDE_IMG + src.slice(4))
    if (size) { img.setAttribute('width', String(size[0])); img.setAttribute('height', String(size[1])) }
    img.setAttribute('loading', 'lazy')
    const p = img.parentElement
    if (p && p.tagName === 'P' && p.childNodes.length === 1) {
      const fig = document.createElement('figure')
      fig.appendChild(img)
      const alt = img.getAttribute('alt')
      if (alt) {
        const cap = document.createElement('figcaption')
        cap.textContent = alt
        fig.appendChild(cap)
      }
      p.replaceWith(fig)
    }
  })

  // 링크
  root.querySelectorAll('a[href]').forEach((a) => {
    const href = a.getAttribute('href') ?? ''
    if (/^[a-z][a-z0-9+.-]*:/i.test(href) || href.startsWith('//')) {   // 바깥 주소 — 새 탭
      a.setAttribute('target', '_blank')
      a.setAttribute('rel', 'noopener noreferrer')
      return
    }
    if (href.startsWith('#')) { a.setAttribute('data-anchor', decodePart(href.slice(1))); return }
    if (href.startsWith('/')) { a.setAttribute('data-app', href); return }
    const m = /^(?:\.\/)?([^/?#]+\.md)(?:#(.*))?$/.exec(href)
    const doc = m ? docOf(m[1], docs) : undefined
    if (m && doc) {
      const anchor = m[2] ? decodePart(m[2]) : ''
      a.setAttribute('data-doc', doc.key)
      if (anchor) a.setAttribute('data-anchor', anchor)
      a.setAttribute('href', docHref(doc.key, anchor))
    }
  })
  return tpl.innerHTML
}
