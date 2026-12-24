import { onActivated, onBeforeUnmount, onDeactivated, watch } from 'vue'

/**
 * Esc 로 닫기 (2026-12-25) — 창이 여럿 떠 있으면 맨 나중에 열린 것 하나만 닫는다.
 * window 의 capture 단계에서 받고 전파를 멈춘다 — 뒤에 있는 편집기 · 장표 뷰어가 같은 Esc 로 함께 닫히지 않게.
 * KeepAlive 로 남은 페이지의 창은 그 화면을 떠난 동안 Esc 를 가로채지 않는다.
 */
const stack: (() => void)[] = []

function onKey(e: KeyboardEvent) {
  if (e.key !== 'Escape' || e.isComposing || !stack.length) return
  e.preventDefault()
  e.stopImmediatePropagation()
  stack[stack.length - 1]()
}

export function useEscClose(open: () => boolean, close: () => void): void {
  const handler = () => close()
  const add = () => {
    if (stack.includes(handler)) return
    if (!stack.length) window.addEventListener('keydown', onKey, true)
    stack.push(handler)
  }
  const drop = () => {
    const i = stack.indexOf(handler)
    if (i >= 0) stack.splice(i, 1)
    if (!stack.length) window.removeEventListener('keydown', onKey, true)
  }
  let away = false
  watch(open, (on) => { if (on && !away) add(); else drop() }, { immediate: true })
  onActivated(() => { away = false; if (open()) add() })
  onDeactivated(() => { away = true; drop() })
  onBeforeUnmount(drop)
}
