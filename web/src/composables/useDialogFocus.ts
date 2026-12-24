import { nextTick, onBeforeUnmount, watch, type Ref } from 'vue'

/** 옆 창이 열리면 창으로 포커스를 옮기고, 닫히면 열기 전의 자리로 돌려준다 — 뒤에 있는 화면에서 Tab 이 돌지 않게. */
export function useDialogFocus(open: () => boolean, panel: Ref<HTMLElement | null>): void {
  let before: Element | null = null
  const back = () => { if (before instanceof HTMLElement && before.isConnected) before.focus(); before = null }
  watch(open, (on, was) => {
    if (on && !was) { before = document.activeElement; void nextTick(() => panel.value?.focus()) } else if (!on && was) back()
  }, { immediate: true })
  onBeforeUnmount(back)
}
