<script setup lang="ts">
/**
 * ④ Graph › RDF (2026-12-17, 설계 docs/design/09 6절) — 안쪽 나눔 `&part=define|triples|infer|sparql`.
 * 데이터는 표본 그래프 하나(지어낸 규범 문서 다섯 건). 라이브 데모의 문서 온톨로지는 그쪽의 「문서 › RDF 그래프」 에 있고 여기에는 링크만 둔다. 2D 그래프는 뒤 단계.
 */
import { onMounted } from 'vue'
import { AlertTriangle, ArrowUpRight } from 'lucide-vue-next'
import Segmented from '@/components/demo/Segmented.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import Button from '@/components/ui/Button.vue'
import { fmtNum } from '@/lib/format'
import { RDF_PARTS, type RdfPartId } from '@/lib/rdf'
import { useRdfStore } from '@/stores/rdf'
import { Share2 } from 'lucide-vue-next'
import RdfDefine from './rdf/RdfDefine.vue'
import RdfTriples from './rdf/RdfTriples.vue'
import RdfInfer from './rdf/RdfInfer.vue'
import RdfSparql from './rdf/RdfSparql.vue'

defineProps<{ part: RdfPartId }>()
const emit = defineEmits<{ (e: 'update:part', v: RdfPartId): void }>()
const r = useRdfStore()
onMounted(() => { void r.load() })
</script>

<template>
  <div class="flex flex-col gap-5">
    <Segmented :options="RDF_PARTS.map((t) => ({ value: t.id, label: t.label }))" :model-value="part" @update:model-value="(v: string) => emit('update:part', v as RdfPartId)" />
    <div v-if="r.meta" class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs" style="color: var(--text-muted);">
      <span>데이터</span>
      <span style="color: var(--text-secondary);">{{ r.meta.label }}</span>
      <template v-if="r.meta.ready">
        <span>원본 트리플 {{ fmtNum(r.meta.triples) }}건</span>
        <span v-for="i in r.meta.inferred" :key="i.rulebase">추론 {{ i.rulebase }} {{ i.exists ? `${fmtNum(i.triples)}건` : '없음' }}{{ i.exists && i.status !== 'VALID' ? ` (${i.status})` : '' }}</span>
      </template>
      <span v-else>아직 만들지 않았습니다</span>
      <span v-if="!r.meta.sparql_ready" class="inline-flex items-center gap-1" style="color: var(--accent-warm);">
        <AlertTriangle :size="13" :stroke-width="1.75" /> DB 의 Java 가 꺼져 있어 SPARQL 이 돌지 않습니다
      </span>
      <span class="flex-1"></span>
      <RouterLink to="/live?demo=docimpact_own&sub=docs&part=graph" class="inline-flex items-center gap-1" style="color: var(--accent-primary);">라이브 데모 RDF 그래프 <ArrowUpRight :size="13" :stroke-width="1.75" /></RouterLink>
    </div>

    <div v-if="r.error && !r.meta" class="px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
      {{ r.error }} <Button size="sm" variant="ghost" @click="r.load(true)">다시 읽기</Button>
    </div>
    <LoadingBlock v-else-if="!r.meta" compact label="RDF 그래프의 상태를 읽는 중…" />
    <template v-else>
      <RdfDefine v-if="part === 'define'" />
      <EmptyState v-else-if="!r.meta.ready" :icon="Share2" title="표본 그래프가 아직 없습니다" desc="「정의」 에서 표본 그래프를 만들면 트리플 · 추론 · SPARQL 을 볼 수 있습니다.">
        <Button size="sm" @click="emit('update:part', 'define')">정의로 가기</Button>
      </EmptyState>
      <KeepAlive v-else>
        <RdfTriples v-if="part === 'triples'" />
        <RdfInfer v-else-if="part === 'infer'" />
        <RdfSparql v-else />
      </KeepAlive>
    </template>
  </div>
</template>
