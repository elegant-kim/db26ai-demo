<script setup lang="ts">
/** 컨버지드 질의의 부분 하나 — 처리 방식, 실행 쿼리, 리턴 결과(표 또는 JSON), 건수, 소요 시간. */
import { computed } from 'vue'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ResultTable from '@/components/demo/ResultTable.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import type { ConvergedPart, ConvergedSpec } from '@/lib/docimpact'

const props = defineProps<{ no: number; spec: ConvergedSpec; part?: ConvergedPart; busy?: boolean; since?: number }>()
const binds = computed(() => Object.entries(props.part?.binds ?? {}))
const json = computed(() => (props.part?.json == null ? '' : JSON.stringify(props.part.json, null, 2)))
</script>

<template>
  <Card>
    <header class="flex flex-wrap items-center gap-2">
      <h3>{{ no }}. {{ spec.title }}</h3>
      <span class="flex-1"></span>
      <template v-if="part && !part.error">
        <Badge v-for="x in part.summary ?? []" :key="x.label">{{ x.label }} {{ fmtNum(x.value) }}</Badge>
        <Badge v-if="part.count != null">리턴 결과 {{ fmtNum(part.count) }}건</Badge>
      </template>
      <Badge v-if="part" tone="code" title="소요 시간">{{ fmtMs(part.elapsed_ms) }}</Badge>
    </header>
    <p class="how">{{ spec.how }}</p>

    <LoadingBlock v-if="!part && busy" compact label="실행 중" :since="since" :slow-after="30" />
    <p v-else-if="!part" class="m-0 py-3 text-center text-sm" style="color: var(--text-muted);">미실행</p>
    <div v-else class="flex flex-col gap-2.5 min-w-0">
      <ErrorBox :message="part.error" title="오류" mono />
      <SqlBlock v-if="part.ddl" :code="part.ddl" label="뷰 생성 DDL" max-height="220px" />
      <SqlBlock v-if="part.sql" :code="part.sql" label="실행 쿼리" max-height="260px" />
      <div v-if="binds.length" class="binds"><span v-for="[k, v] in binds" :key="k"><b>:{{ k }}</b>{{ v }}</span></div>
      <template v-if="!part.error">
        <ResultTable v-if="part.columns.length" :rows="{ columns: part.columns, rows: part.rows }" max-height="320px" empty-text="리턴 결과 없음" />
        <SqlBlock v-else-if="json" :code="json" lang="json" label="리턴 결과 — JSON" max-height="340px" />
        <p v-else class="m-0 text-sm" style="color: var(--text-muted);">리턴 결과 없음</p>
      </template>
    </div>
  </Card>
</template>

<style scoped>
h3 { margin: 0; font-size: 14.5px; font-weight: 600; color: var(--text-primary); }
.how { margin: 4px 0 10px; font-size: 13px; line-height: 1.6; color: var(--text-secondary); }
.binds { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-secondary); }
.binds span { min-width: 0; word-break: break-all; }
.binds b { margin-right: 6px; font-family: var(--font-mono); font-weight: 600; color: var(--text-muted); }
</style>
