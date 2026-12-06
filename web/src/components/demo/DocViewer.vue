<script setup lang="ts">
/**
 * 문서 뷰어 — 왼쪽 목록 + 오른쪽 md-body 본문. 매뉴얼 탭의 「사용 설명서」·「현재 상태·계획」 공용.
 * 2026-12-06: 그림(/guide-img, 누르면 크게) · 문서끼리의 링크(같은 화면에서 다른 문서로) · 제목 앵커(anchor) · 앱 화면으로 가는 링크(router) — lib/guideDoc.ts
 */
import { computed, nextTick, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { FileText } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import { errorMessage } from '@/lib/api'
import { getGuideDoc, type DocMeta, type GuideDoc } from '@/lib/guide'
import { renderGuideDoc } from '@/lib/guideDoc'

const props = defineProps<{ docs: DocMeta[]; modelValue: string; anchor?: string }>()
const emit = defineEmits<{ 'update:modelValue': [string]; 'update:anchor': [string] }>()
const route = useRoute()
const router = useRouter()
const doc = ref<GuideDoc | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)
const cache = new Map<string, GuideDoc>()
const body = ref<HTMLElement | null>(null)
const zoom = ref<{ src: string; alt: string } | null>(null)
/** 문서가 그려진 뒤 갈 제목(slug). '' = 문서 맨 위 */
const pending = ref<string | null>(null)

async function load(key: string) {
  if (!key) { doc.value = null; return }
  if (cache.has(key)) { doc.value = cache.get(key)!; return }
  loading.value = true; error.value = null
  try { const d = await getGuideDoc(key); if (!d.success) throw new Error(d.error || '문서를 찾을 수 없습니다.'); cache.set(key, d); doc.value = d }
  catch (e) { error.value = errorMessage(e); doc.value = null } finally { loading.value = false }
}
watch(() => props.modelValue, (k, old) => {
  if (old !== undefined && pending.value === null) pending.value = ''   // 다른 문서로 — 맨 위부터
  void load(k)
}, { immediate: true })

/** 새 탭으로 열 때의 주소 — 지금 화면(매뉴얼의 같은 서브탭)에 doc · 앵커만 바꿔서 */
function docHref(key: string, anchor: string): string {
  return router.resolve({ path: route.path, query: { ...route.query, doc: key }, hash: anchor ? `#${anchor}` : '' }).href
}
const html = computed(() => (doc.value ? renderGuideDoc(doc.value.content, props.docs, docHref, doc.value.images) : ''))

/** 기다리던 자리로 — 제목이면 그 제목을, ''(다른 문서) 이면 본문 맨 위를 화면 위쪽에 */
async function flush() {
  if (pending.value === null || loading.value || !doc.value) return
  const want = pending.value
  pending.value = null
  await nextTick()
  const root = body.value
  if (!root) return
  if (!want) {
    const top = root.getBoundingClientRect().top
    if (top < 0) window.scrollBy({ top: top - 72 })
    return
  }
  const el = Array.from(root.querySelectorAll<HTMLElement>('[data-slug]')).find((h) => h.dataset.slug === want)
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  el.classList.remove('flash')
  void el.offsetWidth   // 같은 제목을 다시 누르면 다시 깜빡이게
  el.classList.add('flash')
}
watch(html, () => { void flush() })
watch(() => props.anchor, (a) => {
  if (!a) return
  pending.value = a
  emit('update:anchor', '')
  void flush()
}, { immediate: true })

function onClick(e: MouseEvent) {
  const t = e.target as HTMLElement | null
  if (!t) return
  const img = t.closest('img')
  if (img) { zoom.value = { src: img.currentSrc || img.src, alt: img.getAttribute('alt') ?? '' }; return }
  const a = t.closest('a')
  if (!a || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return   // 새 탭 · 창으로 열기는 브라우저에 맡긴다
  const { app, doc: key, anchor } = a.dataset
  if (app) { e.preventDefault(); void router.push(app); return }
  if (key) {
    e.preventDefault()
    pending.value = anchor ?? ''
    if (key === props.modelValue) void flush()
    else emit('update:modelValue', key)
    return
  }
  if (anchor !== undefined) { e.preventDefault(); pending.value = anchor; void flush() }
}

function onKey(e: KeyboardEvent) { if (e.key === 'Escape') zoom.value = null }
watch(zoom, (z) => {
  if (z) window.addEventListener('keydown', onKey)
  else window.removeEventListener('keydown', onKey)
})
onDeactivated(() => { zoom.value = null })
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <div class="grid grid-cols-1 lg:grid-cols-[250px_minmax(0,1fr)] gap-4 items-start">
    <div class="rounded-md overflow-hidden lg:sticky lg:top-4" style="border: 1px solid var(--border-default);">
      <button v-for="d in docs" :key="d.key" class="item w-full text-left px-3 py-2.5" :disabled="!d.available"
        :style="{ background: d.key === modelValue ? 'var(--accent-primary-soft)' : 'var(--bg-elevated)', opacity: d.available ? 1 : 0.5 }" @click="emit('update:modelValue', d.key)">
        <div class="text-sm font-medium" :style="{ color: d.key === modelValue ? 'var(--accent-primary)' : 'var(--text-primary)' }">{{ d.title }}<span v-if="!d.available" class="text-xs ml-1" style="color: var(--text-muted);">(미작성)</span></div>
        <div class="text-xs mt-0.5" style="color: var(--text-muted);">{{ d.subtitle }}</div>
      </button>
    </div>
    <Card :title="doc?.title" :subtitle="doc?.subtitle" :icon="FileText">
      <LoadingBlock v-if="loading" compact label="문서를 읽는 중…" />
      <div v-else-if="error" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">{{ error }}</div>
      <div v-else-if="doc" ref="body" class="md-body text-sm doc-body" style="color: var(--text-primary);" v-html="html" @click="onClick" />
      <EmptyState v-else :icon="FileText" title="왼쪽에서 문서를 고르세요" compact />
    </Card>
  </div>

  <!-- 그림 크게 보기 — 누르거나 Esc 로 닫는다 -->
  <Teleport to="body">
    <div v-if="zoom" class="zoom" role="dialog" aria-modal="true" :aria-label="zoom.alt || '그림 크게 보기'" @click="zoom = null">
      <figure class="m-0 flex flex-col items-center gap-2">
        <img :src="zoom.src" :alt="zoom.alt" />
        <figcaption class="text-sm">{{ zoom.alt }}<span class="opacity-70"> · 누르거나 Esc 로 닫습니다</span></figcaption>
      </figure>
    </div>
  </Teleport>
</template>

<style scoped>
.item + .item { border-top: 1px solid var(--border-default); }
.item:hover:not(:disabled) { background: var(--bg-surface) !important; }
.doc-body :deep(h1) { font-size: 1.35em; padding-bottom: 0.3em; border-bottom: 1px solid var(--border-default); }
.doc-body :deep([data-slug]) { scroll-margin-top: 16px; border-radius: 4px; }
.doc-body :deep(.flash) { animation: flash 1.8s ease-out; }
@keyframes flash { from { background: var(--accent-primary-soft); } to { background: transparent; } }
.doc-body :deep(figure) { margin: 0.9em 0 1.2em; }
.doc-body :deep(img) { display: block; max-width: 100%; height: auto; border: 1px solid var(--border-default); border-radius: 8px; cursor: zoom-in; }
.doc-body :deep(figcaption) { margin-top: 0.4em; font-size: 0.85em; color: var(--text-muted); }
.zoom {
  position: fixed; inset: 0; z-index: 70; display: flex; align-items: center; justify-content: center; padding: 24px;
  background: rgba(0, 0, 0, 0.72); cursor: zoom-out;
}
.zoom img { max-width: 96vw; max-height: calc(100vh - 90px); border-radius: 8px; background: var(--bg-elevated); box-shadow: var(--shadow-card); }
.zoom figcaption { color: var(--header-text); }
</style>
