<script setup lang="ts">
/**
 * RDF › 정의 — 지금 그래프의 상태 + 만드는 문장 + 기본 예제 만들기 · 지우기.
 * 만들기는 수십 초(추론 그래프 하나에 10~20초) — 단계마다 서버가 알려 준다(SSE).
 */
import { computed, ref } from 'vue'
import { Hammer, CheckCircle2, Loader2, MinusCircle, XCircle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { fmtMs, fmtNum } from '@/lib/format'
import { useRdfStore } from '@/stores/rdf'

const r = useRdfStore()
const confirm = ref<'' | 'recreate' | 'drop'>('')
const m = computed(() => r.meta)
const inf = (rb: string) => m.value?.inferred.find((i) => i.rulebase === rb)
const stepIcon = { running: Loader2, done: CheckCircle2, failed: XCircle, skipped: MinusCircle } as const
const stepColor = { running: 'var(--accent-info)', done: 'var(--accent-positive)', failed: 'var(--accent-negative)', skipped: 'var(--text-muted)' } as const
function go(kind: 'recreate' | 'drop') {
  confirm.value = ''
  void (kind === 'drop' ? r.drop() : r.create())
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card title="그래프 상태" :subtitle="m ? `${m.label} — ${m.desc}` : undefined" :icon="Hammer">
      <template #actions>
        <Badge v-if="m" :tone="m.ready ? 'positive' : 'warm'">{{ m.ready ? `${m.graph_name} 있음` : '그래프 없음' }}</Badge>
      </template>
      <div v-if="m" class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="원본 트리플" :value="m.graph ? fmtNum(m.triples) : '—'" hint="입력 트리플" />
        <Stat label="추론 — RDFS" :value="inf('RDFS')?.exists ? fmtNum(inf('RDFS')!.triples) : '—'" :tone="inf('RDFS')?.exists && inf('RDFS')?.status !== 'VALID' ? 'warm' : 'default'"
          :hint="inf('RDFS')?.exists ? (inf('RDFS')!.status === 'VALID' ? '추론 트리플(어휘 포함)' : `상태 ${inf('RDFS')!.status} — 다시 생성 필요`) : '없음'" />
        <Stat label="추론 — OWLPRIME" :value="inf('OWLPRIME')?.exists ? fmtNum(inf('OWLPRIME')!.triples) : '—'" :tone="inf('OWLPRIME')?.exists && inf('OWLPRIME')?.status !== 'VALID' ? 'warm' : 'default'"
          :hint="inf('OWLPRIME')?.exists ? (inf('OWLPRIME')!.status === 'VALID' ? '전이 관계 포함' : `상태 ${inf('OWLPRIME')!.status} — 다시 생성 필요`) : '없음'" />
        <Stat label="SPARQL" :value="m.sparql_ready ? '실행 가능' : '꺼짐'" :tone="m.sparql_ready ? 'default' : 'warm'" :hint="m.sparql_ready ? 'DB Java 활성' : `DB Java 상태: ${m.java ?? '확인 불가'}`" />
      </div>

      <div class="mt-4 flex flex-wrap items-center gap-2">
        <Button v-if="m && !m.ready" :busy="r.busy === 'create'" :disabled="!!r.busy && r.busy !== 'create'" @click="r.create()">기본 예제 만들기</Button>
        <template v-else-if="m">
          <Button size="sm" variant="secondary" :busy="r.busy === 'create'" :disabled="!!r.busy && r.busy !== 'create'" @click="confirm = 'recreate'">다시 만들기</Button>
          <Button size="sm" variant="danger" :busy="r.busy === 'drop'" :disabled="!!r.busy && r.busy !== 'drop'" @click="confirm = 'drop'">기본 예제 삭제</Button>
        </template>
        <span class="text-xs" style="color: var(--text-muted);">
          가상 규범 문서 5건 · 트리플 {{ m?.sample_triples ?? '—' }}건 · 생성 약 40초
        </span>
      </div>

      <ErrorBox class="mt-3" :message="r.createError" />
      <div v-if="r.message && !r.createError" class="mt-3 flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
        <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ r.message }}
      </div>

      <ul v-if="r.steps.length" class="mt-3 m-0 p-0 list-none flex flex-col gap-1.5">
        <li v-for="s in r.steps" :key="s.label" class="flex items-center gap-2 text-sm">
          <component :is="stepIcon[s.status]" :size="15" :stroke-width="1.75" :class="{ spin: s.status === 'running' }" :style="{ color: stepColor[s.status] }" />
          <span style="color: var(--text-primary);">{{ s.label }}</span>
          <span v-if="s.status === 'running'" class="text-xs" style="color: var(--text-muted);">실행 중</span>
          <span v-else-if="s.status === 'skipped'" class="text-xs" style="color: var(--text-muted);">{{ s.note }}</span>
          <Badge v-else-if="s.elapsed_ms != null" tone="code">{{ fmtMs(s.elapsed_ms) }}</Badge>
          <span v-if="s.error" class="text-xs font-mono break-all" style="color: var(--accent-negative);">{{ s.error }}</span>
        </li>
      </ul>
    </Card>

    <Card v-if="m" title="생성 SQL" subtitle="SEM_APIS — 네트워크 → 그래프 → 트리플 → 추론 그래프" :icon="Hammer">
      <div class="flex flex-col gap-4">
        <div v-for="(s, i) in m.statements" :key="s.key">
          <div class="flex flex-wrap items-baseline gap-x-2 mb-1.5">
            <span class="text-sm font-semibold" style="color: var(--text-primary);">{{ i + 1 }}. {{ s.label }}</span>
            <span class="text-xs" style="color: var(--text-secondary);">{{ s.note }}</span>
          </div>
          <SqlBlock :code="s.sql" :label="s.key === 'insert' ? 'SQL' : 'PL/SQL'" max-height="160px" />
        </div>
      </div>
    </Card>

    <ConfirmModal :open="confirm !== ''" :title="confirm === 'drop' ? '기본 예제를 삭제할까요?' : '기본 예제를 다시 만들까요?'" :danger="confirm === 'drop'"
      :confirm-label="confirm === 'drop' ? '삭제' : '다시 만들기'" @confirm="go(confirm as 'recreate' | 'drop')" @cancel="confirm = ''">
      <template v-if="confirm === 'drop'">그래프 · 추론 그래프 2건 삭제(RDF 네트워크 유지). 삭제한 동안 「트리플」 · 「추론」 · 「SPARQL」 은 빈 화면. 복구: [기본 예제 만들기].</template>
      <template v-else>기존 그래프 삭제 후 재생성(약 40초). 그동안 다른 RDF 화면은 실패합니다.</template>
    </ConfirmModal>
  </div>
</template>

<style scoped>
.spin { animation: rdfspin 1s linear infinite; }
@keyframes rdfspin { to { transform: rotate(360deg); } }
</style>
