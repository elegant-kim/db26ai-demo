<script setup lang="ts">
/**
 * 사용 순서 — 왼쪽에 단계(번호 · 이름 · 호출 · 한 줄), 오른쪽에 고른 단계의 실제 문장.
 * 문장은 부르는 쪽이 준다(API 에서 읽은 것). 없으면 `fail` 한 줄.
 */
import { computed, ref } from 'vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import type { StepDef } from '@/lib/graphCommon'

export interface StepCode { code: string; label: string; lang?: 'sql' | 'sparql' | 'text' }
const props = withDefaults(defineProps<{ title: string; steps: StepDef[]; codes: Record<string, StepCode | undefined>; loading?: boolean; fail: string }>(), { loading: false })

const picked = ref(props.steps[0]?.key ?? '')
const current = computed(() => props.codes[picked.value])
</script>

<template>
  <section class="gc-sc">
    <h4 class="gc-sc-title">{{ title }}</h4>
    <div class="gc-sc-body">
      <ol class="gc-sc-steps">
        <li v-for="(s, i) in steps" :key="s.key">
          <button type="button" class="gc-sc-step" :class="{ 'gc-sc-on': picked === s.key }" :aria-pressed="picked === s.key" @click="picked = s.key">
            <span class="gc-sc-no" aria-hidden="true">{{ i + 1 }}</span>
            <span class="min-w-0">
              <span class="gc-sc-name">{{ s.title }}</span>
              <code class="gc-sc-code">{{ s.code }}</code>
              <span class="gc-sc-text">{{ s.body }}</span>
            </span>
          </button>
        </li>
      </ol>
      <div class="gc-sc-pane">
        <LoadingBlock v-if="loading && !current" />
        <SqlBlock v-else-if="current" :code="current.code" :label="current.label" :lang="current.lang ?? 'sql'" max-height="300px" />
        <p v-else class="gc-sc-fail">{{ fail }}</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.gc-sc-title { margin: 0 0 10px; font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-sc-body { display: grid; grid-template-columns: minmax(0, 5fr) minmax(0, 7fr); gap: 16px; align-items: start; }
@media (max-width: 900px) { .gc-sc-body { grid-template-columns: minmax(0, 1fr); } }
.gc-sc-steps { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; }
.gc-sc-step {
  width: 100%; display: flex; gap: 10px; align-items: flex-start; text-align: left; padding: 9px 12px; cursor: pointer;
  background: var(--bg-elevated); border: 1px solid var(--border-default); border-radius: var(--radius-control); color: inherit;
  transition: border-color 150ms, background 150ms;
}
.gc-sc-step:hover { border-color: var(--border-strong); }
.gc-sc-step:focus-visible { outline: 2px solid var(--accent-primary); outline-offset: 1px; }
.gc-sc-on { border-color: var(--accent-primary); background: var(--accent-primary-soft); }
.gc-sc-on:hover { border-color: var(--accent-primary); }
.gc-sc-no {
  flex: none; width: 22px; height: 22px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 12px; font-weight: 600; background: var(--bg-surface); color: var(--text-secondary); border: 1px solid var(--border-strong);
}
.gc-sc-on .gc-sc-no { background: var(--accent-primary); color: var(--text-on-accent); border-color: var(--accent-primary); }
.gc-sc-name { font-size: 14px; font-weight: 600; color: var(--text-primary); margin-right: 8px; }
.gc-sc-code { font-family: var(--font-mono); font-size: 11.5px; color: var(--text-secondary); overflow-wrap: anywhere; }
.gc-sc-text { display: block; margin-top: 2px; font-size: 13px; line-height: 1.55; color: var(--text-secondary); }
.gc-sc-pane { min-width: 0; }
.gc-sc-fail { margin: 0; padding: 14px; font-size: 13px; color: var(--text-muted); border: 1px dashed var(--border-strong); border-radius: var(--radius-control); }
</style>
