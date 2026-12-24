<script setup lang="ts">
/**
 * 상단 메뉴. 「라이브 데모」 만 누르면 목록이 펼쳐진다(2026-12-17) — 고객 데모 · AI Agent 중에서 고른다.
 * 목록은 DB 에서 온다(stores/live.ts). 메뉴 줄이 가로로 넘치면 스크롤되므로(overflow-x-auto) 목록은 body 에 띄워 잘리지 않게 한다.
 */
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, ChevronDown } from 'lucide-vue-next'
import { MENUS, type MenuDef } from '@/lib/menu'
import { useLiveStore } from '@/stores/live'

const route = useRoute()
const router = useRouter()
const live = useLiveStore()

const isActive = (m: MenuDef) => route.path.startsWith(m.path)
const hasList = (m: MenuDef) => m.id === 'live'

// ── 라이브 데모 목록 ──
const open = ref(false)
const pos = ref({ top: 0, left: 0 })
const listEl = ref<HTMLElement | null>(null)
let anchor: HTMLElement | null = null
const currentDemo = () => (route.path === '/live' && typeof route.query.demo === 'string' ? route.query.demo : '')

function place() {
  if (!anchor) return
  const r = anchor.getBoundingClientRect()
  pos.value = { top: Math.round(r.bottom + 6), left: Math.round(Math.min(r.left, window.innerWidth - 300)) }
}
function toggle(e: MouseEvent) {
  anchor = e.currentTarget as HTMLElement
  open.value = !open.value
  if (open.value) { void live.load(); place(); void nextTick(() => (listEl.value?.querySelector('button') as HTMLElement | null)?.focus()) }
}
function close(refocus = false) { if (!open.value) return; open.value = false; if (refocus) anchor?.focus() }
function pick(key: string) { close(); void router.push({ path: '/live', query: { demo: key } }) }
function go(m: MenuDef, e: MouseEvent) { if (hasList(m)) toggle(e); else { close(); void router.push(m.path) } }

function onDocDown(e: PointerEvent) {
  const t = e.target as Node
  if (open.value && !listEl.value?.contains(t) && !anchor?.contains(t)) close()
}
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') close(true) }
function moveFocus(e: KeyboardEvent, dir: 1 | -1) {
  const items = Array.from(listEl.value?.querySelectorAll('button') ?? []) as HTMLElement[]
  const i = items.indexOf(document.activeElement as HTMLElement)
  items[(i + dir + items.length) % items.length]?.focus()
  e.preventDefault()
}
onMounted(() => {
  void live.load()
  document.addEventListener('pointerdown', onDocDown)
  document.addEventListener('keydown', onKey)
  window.addEventListener('resize', place)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocDown)
  document.removeEventListener('keydown', onKey)
  window.removeEventListener('resize', place)
})
watch(() => route.fullPath, () => close())
</script>

<template>
  <nav class="flex items-center gap-1" @scroll="close()">
    <button
      v-for="m in MENUS"
      :key="m.id"
      class="relative flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm font-medium transition-colors duration-150 whitespace-nowrap shrink-0"
      :style="{
        color: isActive(m) ? 'var(--text-on-accent)' : 'color-mix(in srgb, var(--text-on-accent) 78%, transparent)',
        background: isActive(m) || (hasList(m) && open) ? 'var(--header-active-bg)' : 'transparent',
      }"
      :title="m.title"
      :aria-haspopup="hasList(m) ? 'menu' : undefined"
      :aria-expanded="hasList(m) ? open : undefined"
      @mouseenter="(e) => { if (!isActive(m)) (e.currentTarget as HTMLElement).style.background = 'color-mix(in srgb, var(--text-on-accent) 8%, transparent)' }"
      @mouseleave="(e) => { if (!isActive(m)) (e.currentTarget as HTMLElement).style.background = hasList(m) && open ? 'var(--header-active-bg)' : 'transparent' }"
      @click="(e) => go(m, e)"
    >
      <span v-if="isActive(m)" class="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r" style="background: var(--header-active-bar);"></span>
      <component :is="m.icon" :size="16" :stroke-width="1.75" />
      <span>{{ m.label }}</span>
      <ChevronDown v-if="hasList(m)" :size="14" :stroke-width="1.75" :style="{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform 150ms' }" />
    </button>

    <Teleport to="body">
      <div
        v-if="open" ref="listEl" role="menu" aria-label="라이브 데모 선택"
        class="live-demo-list fixed z-50 rounded-md overflow-hidden py-1"
        :style="{ top: pos.top + 'px', left: pos.left + 'px', width: '288px', background: 'var(--bg-elevated)', border: '1px solid var(--border-default)', boxShadow: 'var(--shadow-elevated)' }"
        @keydown.down="(e) => moveFocus(e, 1)" @keydown.up="(e) => moveFocus(e, -1)"
      >
        <div class="px-3 pt-1.5 pb-1 text-xs" style="color: var(--text-muted);">데모 선택</div>
        <button
          v-for="d in live.demos" :key="d.key" role="menuitem"
          class="live-demo-item w-full flex items-start gap-2 px-3 py-2 text-left"
          @click="pick(d.key)"
        >
          <Check :size="15" :stroke-width="2" class="mt-0.5 shrink-0" :style="{ color: 'var(--accent-primary)', visibility: currentDemo() === d.key ? 'visible' : 'hidden' }" />
          <span class="min-w-0">
            <span class="block text-sm font-medium" style="color: var(--text-primary);">{{ d.label }}</span>
            <span v-if="d.note" class="block text-xs mt-0.5" style="color: var(--text-muted); line-height: 1.45;">{{ d.note }}</span>
          </span>
        </button>
      </div>
    </Teleport>
  </nav>
</template>

<style scoped>
.live-demo-item { background: transparent; }
.live-demo-item:hover, .live-demo-item:focus-visible { background: var(--accent-primary-soft); outline: none; }
</style>
