<script setup lang="ts">
/** 화면의 구역 제목 — 차례 번호와 이름, 옆에 값 하나 */
defineProps<{ no: number; title: string }>()
</script>

<template>
  <h3 class="step"><span>{{ no }}</span>{{ title }}<slot /></h3>
</template>

<style scoped>
.step { display: flex; align-items: center; gap: 8px; margin: 0; font-size: 15px; font-weight: 600; color: var(--text-primary); }
.step > span:first-child { display: inline-flex; align-items: center; justify-content: center; width: 22px; height: 22px; border-radius: 50%; background: var(--accent-primary-soft); color: var(--accent-primary); font-size: 12.5px; }
</style>
