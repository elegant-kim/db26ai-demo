<script setup lang="ts">
/** 그림 틀 — 그래프 배경 위에 그림, 아래에 설명 한 줄. `plain` 이면 배경 없이 설명만 붙인다. */
withDefaults(defineProps<{ caption?: string; plain?: boolean }>(), { caption: '', plain: false })
</script>

<template>
  <figure class="gc-figure">
    <div :class="plain ? 'gc-figure-plain' : 'gc-figure-frame'"><slot /></div>
    <figcaption v-if="caption || $slots.caption" class="gc-figure-caption"><slot name="caption">{{ caption }}</slot></figcaption>
  </figure>
</template>

<style scoped>
.gc-figure { margin: 0; min-width: 0; }
.gc-figure-frame {
  background: var(--graph-bg); border: 1px solid var(--border-default); border-radius: var(--radius-card);
  padding: 12px; overflow-x: auto;
}
.gc-figure-plain { min-width: 0; }
.gc-figure-caption { margin-top: 8px; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
</style>
