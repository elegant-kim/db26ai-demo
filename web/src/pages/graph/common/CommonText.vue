<script setup lang="ts">
/** 글 한 줄 — `백틱` 으로 싼 곳만 코드 글꼴로 (v-html 없이). */
import { computed } from 'vue'
import { splitCode } from '@/lib/graphCommon'

const props = defineProps<{ text: string }>()
const parts = computed(() => splitCode(props.text))
</script>

<template>
  <span><template v-for="(p, i) in parts" :key="i"><code v-if="p.code" class="gc-inline">{{ p.text }}</code><template v-else>{{ p.text }}</template></template></span>
</template>

<style scoped>
.gc-inline {
  font-family: var(--font-mono); font-size: 0.9em; padding: 1px 5px; border-radius: 4px;
  background: var(--bg-surface); border: 1px solid var(--border-strong); color: var(--text-primary);
}
</style>
