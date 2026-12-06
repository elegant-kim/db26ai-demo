<script setup lang="ts">
/**
 * 사용 설명서(guides) / 현재 상태·계획(docs) — 같은 DocViewer, 목록만 다르다. `?doc=key` 로 딥링크, `#제목` 이면 그 제목으로.
 * 페이지가 KeepAlive 라 마운트는 한 번뿐이다 — 다른 화면(⑥ 의 「사용 설명서」 단추)이 넘기는 doc · 앵커는 주소를 감시해 받는다(2026-12-06).
 * 보이는 동안(active)만 주소를 읽는다 — 안 보이는 다른 목록이 모르는 doc 을 제 것으로 바꿔 주소를 덮어쓰지 않게.
 */
import { computed, onActivated, onDeactivated, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DocViewer from '@/components/demo/DocViewer.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import { decodePart } from '@/lib/guideDoc'
import { menuById } from '@/lib/menu'
import { useGuideStore } from '@/stores/guide'

const props = defineProps<{ kind: 'guides' | 'docs' }>()
const guide = useGuideStore()
const route = useRoute()
const router = useRouter()
const list = computed(() => (props.kind === 'guides' ? guide.guides : guide.docs))
const key = ref('')
const anchor = ref('')
let active = false

function apply() {
  if (!active || !guide.loaded || route.path !== menuById('manual').path) return
  const want = typeof route.query.doc === 'string' ? route.query.doc : ''
  const ok = (k: string) => list.value.some((d) => d.key === k && d.available)
  if (want && ok(want)) key.value = want
  else if (!ok(key.value)) key.value = list.value.find((d) => d.available)?.key ?? ''
  const h = route.hash ? decodePart(route.hash.slice(1)) : ''
  if (h && (!want || want === key.value)) anchor.value = h
}
onActivated(() => { active = true; void guide.load().then(apply) })
onDeactivated(() => { active = false })
watch(() => [route.path, route.query.doc, route.hash], apply)
watch(key, (k) => { if (active && k && route.query.doc !== k) void router.replace({ query: { ...route.query, doc: k } }) })
</script>

<template>
  <LoadingBlock v-if="!guide.loaded" compact label="문서 목록을 읽는 중…" />
  <DocViewer v-else v-model="key" v-model:anchor="anchor" :docs="list" />
</template>
