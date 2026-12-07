<script setup lang="ts">
/**
 * 「0.수집-가이드」 — 무엇을 받아야 하나. 일의 종류(`?kind=hc|awr`)마다 요청 목록 · 보내는 안내문이 다르다(2026-12-04).
 * 내용 정본은 lib/perfCollect.ts. 수집 스크립트 원본은 저장소에 없다 — 안내문은 "첨부한 스크립트" 라고만 부른다.
 * 받을 것마다의 까닭(`why`)은 「까닭 보기」 를 눌렀을 때만 보인다(2026-12-07 화면 글 줄이기).
 */
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ClipboardList, Mail, Terminal, PackageCheck, ArrowRight, ChevronDown, ChevronUp } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import Segmented from '@/components/demo/Segmented.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { useSubTab } from '@/composables/useSubTab'
import { AWR_HOWTO, COLLECTS, READS_LABEL, RECEIVE_RULES, type CollectKind } from '@/lib/perfCollect'

const { sub: kind, set: setKind } = useSubTab<CollectKind>(['hc', 'awr'], 'hc', 'kind')
const def = computed(() => COLLECTS.find((c) => c.id === kind.value)!)
const options = COLLECTS.map((c) => ({ value: c.id, label: c.label, hint: c.hint }))
const router = useRouter()
const toAnalyze = () => router.push({ path: '/perf', query: { sub: 'analyze' } })
const why = ref(false)
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center gap-2 flex-wrap">
      <span class="text-xs shrink-0" style="color: var(--text-muted);">일의 종류</span>
      <Segmented :options="options" :model-value="kind" @update:model-value="(v: string) => setKind(v as CollectKind)" />
      <span class="text-sm" style="color: var(--text-secondary);">{{ def.summary }}</span>
    </div>

    <Card title="받을 것" :icon="ClipboardList">
      <template #actions>
        <Button variant="ghost" size="sm" :aria-expanded="why" @click="why = !why">
          <component :is="why ? ChevronUp : ChevronDown" :size="14" />{{ why ? '까닭 접기' : '까닭 보기' }}
        </Button>
      </template>
      <ul class="m-0 p-0 list-none flex flex-col">
        <li v-for="(it, i) in def.items" :key="it.name" class="py-3 grid gap-x-4 gap-y-1 grid-cols-1 md:grid-cols-[11rem_1fr_auto]"
          :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
          <div class="flex items-center gap-2 md:items-start md:flex-col md:gap-1">
            <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ it.name }}</span>
            <Badge :tone="it.must ? 'primary' : 'default'">{{ it.must ? '꼭' : '있으면' }}</Badge>
          </div>
          <div class="flex flex-col gap-1">
            <span class="text-sm" style="color: var(--text-primary); line-height: 1.55;">{{ it.what }}</span>
            <span v-if="why" class="text-sm" style="color: var(--text-muted); line-height: 1.55;">{{ it.why }}</span>
          </div>
          <div><Badge :tone="READS_LABEL[it.reads].tone">{{ READS_LABEL[it.reads].label }}</Badge></div>
        </li>
      </ul>
    </Card>

    <Card title="보내는 안내문" :icon="Mail" subtitle="〈 〉 안만 고쳐 보냅니다 — 수집 스크립트는 따로 첨부합니다.">
      <SqlBlock :code="def.letter" lang="text" label="안내문" max-height="420px" />
    </Card>

    <Card title="AWR 리포트 뽑는 법 — 수집 스크립트를 못 쓰는 곳" :icon="Terminal" subtitle="표준 스크립트로 한 번에 한 장 — 구간이 많으면 수집 스크립트가 낫습니다.">
      <SqlBlock :code="AWR_HOWTO" label="SQL*Plus" max-height="260px" />
    </Card>

    <Card title="받은 뒤 확인" :icon="PackageCheck">
      <template #actions><Button variant="secondary" size="sm" @click="toAnalyze">1.분석에 넣기<ArrowRight :size="14" class="ml-1 inline" /></Button></template>
      <ul class="m-0 p-0 list-none flex flex-col">
        <li v-for="(r, i) in RECEIVE_RULES" :key="r.title" class="py-2.5 flex flex-col sm:flex-row sm:items-baseline gap-1 sm:gap-4"
          :style="{ borderTop: i ? '1px solid var(--border-default)' : 'none' }">
          <span class="text-sm font-medium shrink-0 sm:w-64" style="color: var(--text-primary);">{{ r.title }}</span>
          <span class="text-sm" style="color: var(--text-secondary); line-height: 1.55;">{{ r.desc }}</span>
        </li>
      </ul>
    </Card>

  </div>
</template>
