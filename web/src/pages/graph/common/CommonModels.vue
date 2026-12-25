<script setup lang="ts">
/**
 * 공통 › Property Graph 와 RDF — 결론 → 한 가지 사실의 두 표기 → 비교 표 → 추론 → 고르는 기준 → 근거. 글은 MODELS.
 * 예제는 대학 수강(설명 전용). RDF 쪽의 그림은 도식이다 — 실행은 RDF › 추론(가족 관계 예제)에서 한다.
 */
import { ArrowRight, Columns2, GitFork, PenLine, Sparkles } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import { BASIS_LABEL, MODELS, RDF_EXAMPLE } from '@/lib/graphCommon'
import CommonLead from './CommonLead.vue'
import CommonFigure from './CommonFigure.vue'
import CommonPoints from './CommonPoints.vue'
import CommonCompare from './CommonCompare.vue'
import CommonMiniTable from './CommonMiniTable.vue'
import FigFactPg from './FigFactPg.vue'
import FigFactRdf from './FigFactRdf.vue'

const emit = defineEmits<{ go: [Record<string, string>] }>()
const f = MODELS.fact
const inf = MODELS.infer
</script>

<template>
  <div class="flex flex-col gap-5">
    <CommonLead :lead="MODELS.lead" />

    <Card :title="f.title" :subtitle="f.subtitle" :icon="PenLine">
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-5 items-start">
        <div class="min-w-0">
          <div class="gc-model-head"><span class="gc-model-name">{{ f.pgTitle }}</span><span class="gc-model-unit">{{ f.pgUnit }}</span></div>
          <CommonFigure><FigFactPg :label="f.pgAria" /></CommonFigure>
          <CommonMiniTable v-for="t in f.pgRows" :key="t.caption" :table="t" class="gc-fact-table" />
          <p class="gc-caption">{{ f.pgNote }}</p>
        </div>
        <div class="min-w-0">
          <div class="gc-model-head"><span class="gc-model-name">{{ f.rdfTitle }}</span><span class="gc-model-unit">{{ f.rdfUnit }}</span></div>
          <CommonFigure><FigFactRdf :label="f.rdfAria" :vocab-legend="f.vocabLegend" /></CommonFigure>
          <div class="gc-tri-wrap">
            <table class="gc-tri">
              <thead><tr><th v-for="h in f.tripleHead" :key="h" scope="col">{{ h }}</th></tr></thead>
              <tbody>
                <tr v-for="t in f.triples" :key="t.s + t.p" :class="{ 'gc-tri-vocab': t.vocab }"><td>{{ t.s }}</td><td>{{ t.p }}</td><td>{{ t.o }}</td></tr>
              </tbody>
            </table>
          </div>
          <p class="gc-caption">{{ f.vocabNote }}</p>
        </div>
      </div>
      <p class="gc-caption">{{ f.caption }} {{ RDF_EXAMPLE.factNote }}</p>
    </Card>

    <Card :title="MODELS.table.title" :subtitle="MODELS.table.subtitle" :icon="Columns2">
      <CommonCompare :data="MODELS.table.data" />
    </Card>

    <Card :title="inf.title" :subtitle="inf.subtitle" :icon="Sparkles">
      <template #actions>
        <Button variant="secondary" size="sm" @click="emit('go', inf.goQuery)">{{ inf.go }} <ArrowRight :size="14" :stroke-width="1.75" /></Button>
      </template>
      <CommonFigure :caption="inf.caption">
        <div class="gc-inf-list" role="img" :aria-label="inf.aria">
          <div v-for="c in inf.cases" :key="c.key" class="gc-inf">
            <div class="gc-inf-box">
              <div class="gc-inf-label">{{ inf.givenLabel }}</div>
              <div v-for="t in c.given" :key="t.join(' ')" class="gc-inf-triple"><span v-for="(x, i) in t" :key="i">{{ x }}</span></div>
            </div>
            <div class="gc-inf-op" aria-hidden="true">+</div>
            <div class="gc-inf-box gc-inf-rule">
              <div class="gc-inf-label">{{ inf.ruleLabel }} <code class="gc-inf-rb">{{ c.rulebase }}</code></div>
              <div class="gc-inf-ruletext">{{ c.rule }}</div>
            </div>
            <div class="gc-inf-op" aria-hidden="true"><ArrowRight :size="20" :stroke-width="1.75" /></div>
            <div class="gc-inf-box gc-inf-new">
              <div class="gc-inf-label">{{ inf.derivedLabel }}</div>
              <div class="gc-inf-triple"><span v-for="(x, i) in c.derived" :key="i">{{ x }}</span></div>
            </div>
          </div>
        </div>
      </CommonFigure>
      <p class="gc-measured"><Badge tone="warm">{{ BASIS_LABEL.measured }}</Badge><span>{{ inf.measured }}</span></p>
    </Card>

    <Card :title="MODELS.chooseTitle" :icon="GitFork">
      <ul class="gc-choose">
        <li v-for="c in MODELS.choose" :key="c.when">
          <span class="gc-choose-when">{{ c.when }}</span>
          <ArrowRight :size="16" :stroke-width="1.75" class="gc-choose-arrow" aria-hidden="true" />
          <Badge :tone="c.pick === 'RDF' ? 'info' : c.pick === 'Property Graph' ? 'primary' : 'positive'">{{ c.pick }}</Badge>
        </li>
      </ul>
    </Card>

    <CommonPoints :title="MODELS.pointsTitle" :points="MODELS.points" />
  </div>
</template>

<style scoped>
.gc-model-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin-bottom: 8px; }
.gc-model-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.gc-model-unit { font-size: 12px; color: var(--text-muted); }
.gc-caption { margin: 10px 0 0; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
.gc-fact-table { margin-top: 10px; }
.gc-tri-wrap { margin-top: 10px; overflow-x: auto; border: 1px solid var(--border-default); border-radius: var(--radius-control); }
.gc-tri { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 12px; }
.gc-tri th, .gc-tri td { padding: 5px 10px; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--border-default); }
.gc-tri th { font-family: inherit; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); }
.gc-tri td { color: var(--text-primary); }
.gc-tri tbody tr:last-child td { border-bottom: 0; }
.gc-tri-vocab td { color: var(--text-secondary); font-style: italic; }

.gc-inf-list { display: flex; flex-direction: column; gap: 14px; }
.gc-inf { display: flex; flex-wrap: wrap; align-items: stretch; justify-content: center; gap: 10px; }
.gc-inf-box { flex: 1 1 230px; max-width: 380px; padding: 10px 14px; border-radius: var(--radius-control); background: var(--bg-elevated); border: 1px solid var(--border-strong); min-width: 0; }
.gc-inf-rule { flex: 0 1 240px; border-style: dashed; }
.gc-inf-new { border-color: var(--accent-positive); background: var(--accent-positive-soft); }
.gc-inf-label { margin-bottom: 6px; font-size: 11.5px; font-weight: 600; color: var(--text-muted); }
.gc-inf-new .gc-inf-label { color: var(--accent-positive); }
.gc-inf-triple { display: flex; flex-wrap: wrap; gap: 2px 12px; font-family: var(--font-mono); font-size: 12px; line-height: 1.8; color: var(--text-primary); }
.gc-inf-ruletext { font-size: 13px; line-height: 1.55; color: var(--text-secondary); }
.gc-inf-rb { margin-left: 6px; font-family: var(--font-mono); font-size: 11px; font-weight: 600; padding: 1px 6px; border-radius: 4px; background: var(--accent-info-soft); color: var(--accent-info); }
.gc-measured { margin: 10px 0 0; display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; line-height: 1.6; color: var(--text-secondary); }
.gc-inf-op { flex: none; display: flex; align-items: center; font-size: 18px; font-weight: 600; color: var(--text-muted); }

.gc-choose { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.gc-choose li { display: flex; align-items: center; gap: 12px; padding: 10px 2px; border-bottom: 1px solid var(--border-default); }
.gc-choose li:last-child { border-bottom: 0; }
.gc-choose-when { flex: 0 1 660px; font-size: 14px; line-height: 1.55; color: var(--text-primary); }
.gc-choose-arrow { flex: none; color: var(--text-muted); }
</style>
