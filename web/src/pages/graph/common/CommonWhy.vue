<script setup lang="ts">
/** 공통 › 왜 그래프인가 — 결론 한 문장 → 같은 데이터의 두 관점 → 용어 → 단계가 늘 때 → 근거. 글은 lib/graphCommon.ts 의 WHY. */
import { onMounted, ref } from 'vue'
import { ArrowRight, BookA, Rows3, TrendingUp } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { getPgqQueries, type PgqQueryDef } from '@/lib/graph'
import { CHAIN_EDGES, CHAIN_NODES, WHY } from '@/lib/graphCommon'
import CommonLead from './CommonLead.vue'
import CommonFigure from './CommonFigure.vue'
import CommonPoints from './CommonPoints.vue'
import CommonCompare from './CommonCompare.vue'
import FigChain from './FigChain.vue'
import FigVocab from './FigVocab.vue'

const emit = defineEmits<{ go: [Record<string, string>] }>()

// 2단계 질문의 두 문장 — 정본은 서버의 비교 예시(app/envgraph.py). 여기에 옮겨 적지 않고 읽어 온다
const sample = ref<PgqQueryDef | null>(null)
const failed = ref(false)
onMounted(async () => {
  try {
    const list = await getPgqQueries()
    sample.value = list.find((q) => q.index === WHY.hops.liveIndex) ?? null
    failed.value = !sample.value
  } catch { failed.value = true }
})
</script>

<template>
  <div class="flex flex-col gap-5">
    <CommonLead :lead="WHY.lead" />

    <ul class="gc-q" :aria-label="WHY.questionsTitle">
      <li class="gc-q-title">{{ WHY.questionsTitle }}</li>
      <li v-for="q in WHY.questions" :key="q.kind" class="gc-q-item"><Badge tone="primary">{{ q.kind }}</Badge><span>{{ q.text }}</span></li>
    </ul>

    <Card :title="WHY.views.title" :subtitle="WHY.views.subtitle" :icon="Rows3">
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        <div class="min-w-0">
          <div class="gc-side-title">{{ WHY.views.tableSide }}</div>
          <div class="flex flex-col gap-3">
            <div class="gc-mini-wrap">
              <table class="gc-mini">
                <caption>{{ WHY.views.resourceTable }}</caption>
                <thead><tr><th scope="col">display_name</th><th scope="col">resource_type</th></tr></thead>
                <tbody><tr v-for="n in CHAIN_NODES" :key="n.name"><td>{{ n.name }}</td><td>{{ n.type }}</td></tr></tbody>
              </table>
            </div>
            <div class="gc-mini-wrap">
              <table class="gc-mini">
                <caption>{{ WHY.views.relationTable }}</caption>
                <thead><tr><th scope="col">src</th><th scope="col">rel_type</th><th scope="col">dst</th></tr></thead>
                <tbody><tr v-for="e in CHAIN_EDGES" :key="e.src"><td>{{ e.src }}</td><td>{{ e.rel }}</td><td>{{ e.dst }}</td></tr></tbody>
              </table>
            </div>
          </div>
        </div>
        <div class="min-w-0">
          <div class="gc-side-title">{{ WHY.views.graphSide }}</div>
          <CommonFigure><FigChain :label="WHY.views.aria" /></CommonFigure>
          <div class="gc-side-title" style="margin-top: 14px;">{{ WHY.views.mapTitle }}</div>
          <ul class="gc-map">
            <li v-for="m in WHY.views.map" :key="m.from"><span class="gc-map-from">{{ m.from }}</span><ArrowRight :size="14" :stroke-width="1.75" aria-hidden="true" /><span class="gc-map-to">{{ m.to }}</span></li>
          </ul>
        </div>
      </div>
      <p class="gc-caption">{{ WHY.views.caption }} {{ WHY.views.columnNote }}</p>
    </Card>

    <Card :title="WHY.vocab.title" :subtitle="WHY.vocab.subtitle" :icon="BookA">
      <CommonFigure :caption="WHY.vocab.caption"><FigVocab :label="WHY.vocab.aria" /></CommonFigure>
      <ol class="gc-terms">
        <li v-for="(t, i) in WHY.vocab.terms" :key="t.term" class="gc-term">
          <div class="gc-term-head"><span class="gc-term-no" aria-hidden="true">{{ i + 1 }}</span><span class="gc-term-name">{{ t.term }}</span><span class="gc-term-en">{{ t.en }}</span></div>
          <div class="gc-term-body">{{ t.body }}</div>
          <code class="gc-term-ex">{{ t.example }}</code>
        </li>
      </ol>
    </Card>

    <Card :title="WHY.hops.title" :subtitle="WHY.hops.subtitle" :icon="TrendingUp">
      <CommonCompare :data="WHY.hops.table" :accent="1" />
      <div class="mt-5">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
          <div>
            <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ WHY.hops.liveTitle }}</span>
            <span class="text-xs ml-2" style="color: var(--text-muted);">{{ sample ? sample.label : '' }} · {{ WHY.hops.liveNote }}</span>
          </div>
          <Button variant="secondary" size="sm" @click="emit('go', { sub: 'pg', part: 'pgq', run: '1' })">{{ WHY.hops.go }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
        </div>
        <div v-if="sample" class="grid grid-cols-1 xl:grid-cols-2 gap-3">
          <SqlBlock :code="sample.sql" :label="WHY.hops.sqlLabel" max-height="300px" />
          <SqlBlock :code="sample.pgq" :label="WHY.hops.pgqLabel" max-height="300px" />
        </div>
        <p v-if="failed" class="gc-caption">{{ WHY.hops.liveFail }}</p>
      </div>
    </Card>

    <CommonPoints :title="WHY.pointsTitle" :points="WHY.points" />
  </div>
</template>

<style scoped>
.gc-q { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; align-items: center; gap: 8px 18px; font-size: 13px; color: var(--text-secondary); }
.gc-q-title { font-weight: 600; color: var(--text-primary); }
.gc-q-item { display: inline-flex; align-items: center; gap: 6px; }
.gc-side-title { margin-bottom: 8px; font-size: 13px; font-weight: 600; color: var(--text-secondary); }
.gc-caption { margin: 10px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
.gc-mini-wrap { overflow-x: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
.gc-mini { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 12px; }
.gc-mini caption { caption-side: top; text-align: left; padding: 6px 10px; font-family: inherit; font-size: 11.5px; color: var(--text-muted); background: var(--bg-surface); border-bottom: 1px solid var(--border-default); }
.gc-mini th, .gc-mini td { padding: 5px 10px; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--border-default); }
.gc-mini th { font-weight: 600; color: var(--text-secondary); }
.gc-mini td { color: var(--text-primary); }
.gc-mini tbody tr:last-child td { border-bottom: 0; }
.gc-map { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
.gc-map li { display: flex; align-items: center; gap: 10px; padding: 7px 12px; font-size: 13px; color: var(--text-muted); border-bottom: 1px solid var(--border-default); }
.gc-map li:last-child { border-bottom: 0; }
.gc-map-from { flex: 0 1 240px; font-family: var(--font-mono); font-size: 12px; color: var(--text-secondary); }
.gc-map-to { font-weight: 600; color: var(--text-primary); }
.gc-terms { list-style: none; margin: 14px 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 10px; }
.gc-term { padding: 10px 12px; border: 1px solid var(--border-default); border-radius: var(--radius-control); background: var(--bg-surface); min-width: 0; }
.gc-term-head { display: flex; align-items: baseline; gap: 6px; }
.gc-term-no {
  align-self: center; flex: none; width: 18px; height: 18px; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center;
  font-size: 11px; font-weight: 700; background: var(--accent-primary); color: var(--text-on-accent);
}
.gc-term-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-term-en { font-size: 12px; color: var(--text-muted); }
.gc-term-body { margin-top: 4px; font-size: 13px; line-height: 1.55; color: var(--text-secondary); }
.gc-term-ex { display: block; margin-top: 6px; font-family: var(--font-mono); font-size: 11.5px; color: var(--text-secondary); overflow-wrap: anywhere; }
</style>
