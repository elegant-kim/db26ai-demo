<script setup lang="ts">
/**
 * ⑦ 라이브 데모 (2026-12-17, 옛 「AI Agent」 자리 — 설계 docs/design/09 3절).
 * 주소의 `?demo=<키>` 가 어느 데모인지 정하고, 그 데모의 `kind` 가 화면을 정한다:
 *   docimpact = 문서 영향분석(`live/DocImpact`) · agent = Select AI Agent(`Agent.vue` — 옛 화면 그대로).
 * 데모 목록은 DB 의 LIVE_DEMO(stores/live.ts) — 상단 메뉴의 펼침 목록과 페이지 머리의 선택 상자가 같은 것을 쓴다.
 * `demo` 가 없으면 마지막에 고른 것(없으면 목록의 첫 줄)으로 주소를 채운다. 페이지가 KeepAlive 라 주소를 감시한다.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useLiveStore } from '@/stores/live'
import Agent from './Agent.vue'
import DocImpact from './live/DocImpact.vue'

const route = useRoute()
const router = useRouter()
const live = useLiveStore()
const demoKey = ref('')
onMounted(() => { void live.load() })

watch(() => [route.path, route.query.demo, live.loaded] as const, ([path, q]) => {
  if (path !== '/live') return
  const key = typeof q === 'string' ? q : ''
  if (key && live.byKey(key)) { demoKey.value = key; live.remember(key); return }
  if (key && !live.loaded) return                      // 목록을 읽은 뒤에 다시 본다(DB 에만 있는 데모일 수 있다)
  // 데모가 없거나 모르는 키 — 기본 데모로. 모르는 키였으면 그 데모의 서브탭 값도 버린다
  const rest = key ? {} : route.query
  void router.replace({ path: '/live', query: { ...rest, demo: live.defaultKey } })
}, { immediate: true })

const demo = computed(() => live.byKey(demoKey.value))
</script>

<template>
  <KeepAlive>
    <Agent v-if="demo?.kind === 'agent'" />
    <DocImpact v-else-if="demo?.kind === 'docimpact'" :key="demo.key" :demo="demo" />
  </KeepAlive>
</template>
