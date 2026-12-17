<script setup lang="ts">
/** 페이지 h1 블록 — 아이콘 + 제목 + 괄호 부제 + 한 줄 설명 (06 문서 §4.1, investhub Invest.vue 패턴). */
import { menuById, type MenuId } from '@/lib/menu'
import { computed } from 'vue'
import type { LucideIcon } from 'lucide-vue-next'
import SlideAnchor from './SlideAnchor.vue'

// title · subtitle · icon 을 주면 메뉴의 것 대신 쓴다 — 한 메뉴 아래 화면이 갈리는 곳(Graph 의 Property Graph · RDF, 라이브 데모의 데모마다)
const props = defineProps<{ menu: MenuId; desc?: string; title?: string; subtitle?: string; icon?: LucideIcon }>()
const m = computed(() => { const d = menuById(props.menu); return { icon: props.icon ?? d.icon, title: props.title || d.title, subtitle: props.subtitle || d.subtitle } })
</script>

<template>
  <div class="flex items-start justify-between gap-3 flex-wrap">
    <div>
      <h1 class="text-2xl font-semibold m-0 flex items-center gap-2" style="color: var(--text-primary);">
        <component :is="m.icon" :size="24" :stroke-width="1.75" />
        {{ m.title }}
        <span class="text-base font-normal" style="color: var(--text-muted);">({{ m.subtitle }})</span>
      </h1>
      <p v-if="desc" class="text-sm mt-1 m-0" style="color: var(--text-muted);">{{ desc }}</p>
    </div>
    <!-- 우상단: 페이지 보조 버튼 + 「장표」(이 화면에 연결된 장표가 있을 때만 나타난다 — P5) -->
    <div class="shrink-0 flex items-center gap-2"><slot name="actions" /><SlideAnchor /></div>
  </div>
</template>
