<script setup lang="ts">
/** 근거 3~5줄 — 번호 · 제목 · 한 줄. */
import type { Point } from '@/lib/graphCommon'

defineProps<{ title: string; points: Point[] }>()
</script>

<template>
  <section>
    <h3 class="gc-points-title">{{ title }}</h3>
    <ol class="gc-points">
      <li v-for="(p, i) in points" :key="p.title" class="gc-point">
        <span class="gc-point-no" aria-hidden="true">{{ i + 1 }}</span>
        <div class="min-w-0">
          <div class="gc-point-title">{{ p.title }}</div>
          <div class="gc-point-body">{{ p.body }}</div>
        </div>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.gc-points-title { margin: 0 0 10px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-points { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 10px; }
.gc-point {
  display: flex; gap: 10px; align-items: flex-start; padding: 12px 14px;
  background: var(--bg-elevated); border: 1px solid var(--border-default); border-radius: var(--radius-card);
}
.gc-point-no {
  flex: none; width: 22px; height: 22px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600; background: var(--accent-primary-soft); color: var(--accent-primary);
}
.gc-point-title { font-size: 14px; font-weight: 600; color: var(--text-primary); line-height: 1.5; }
.gc-point-body { margin-top: 2px; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
</style>
