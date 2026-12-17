<script setup lang="ts">
/**
 * RDF › 정의 — RDF 가 무엇인지(Property Graph 와 견줘) + 지금 그래프의 상태 + 만드는 문장 + 표본 그래프 만들기 · 지우기.
 * 만들기는 수십 초(추론 그래프 하나에 10~20초) — 단계마다 서버가 알려 준다(SSE).
 */
import { computed, ref } from 'vue'
import { Share2, Hammer, CheckCircle2, AlertTriangle, Loader2, MinusCircle, XCircle } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import Stat from '@/components/ui/Stat.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import VersusBox from '@/components/demo/VersusBox.vue'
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
    <Card title="RDF Graph — 사실은 한 줄씩, 적지 않은 사실은 규칙이 만든다" :icon="Share2">
      <VersusBox left-title="Property Graph (SQL/PGQ)" left-desc="이미 있는 표 위에 「어느 표가 점이고 어느 표가 선인가」 를 정의합니다. 표에 있는 관계를 MATCH 로 따라갑니다 — 적힌 것만 나옵니다."
        right-title="RDF Graph (SPARQL · 추론)">
        모든 사실을 <strong style="color: var(--text-primary);">주어 · 술어 · 목적어</strong> 한 줄(트리플)로 담습니다. 표의 모양을 미리 정하지 않아도 되고,
        「내부 지침은 내부 규범의 하위 종류」 · 「근거한다는 전이 관계」 같은 <strong style="color: var(--text-primary);">규칙도 트리플</strong>로 같이 넣습니다.
        <template #right><strong>적지 않은 사실까지.</strong> DB 가 규칙을 풀어 추론 그래프를 만들어 두고, 질의(SPARQL)는 SQL 안에서 <span class="font-mono">SEM_MATCH</span> 로 실행합니다.</template>
      </VersusBox>
    </Card>

    <Card title="지금 그래프" :subtitle="m ? `${m.label} — ${m.desc}` : undefined" :icon="Hammer">
      <template #actions>
        <Badge v-if="m" :tone="m.ready ? 'positive' : 'warm'">{{ m.ready ? `${m.graph_name} 있음` : '그래프 없음' }}</Badge>
      </template>
      <div v-if="m" class="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="원본 트리플" :value="m.graph ? fmtNum(m.triples) : '—'" hint="넣은 사실" />
        <Stat label="추론 — RDFS" :value="inf('RDFS')?.exists ? fmtNum(inf('RDFS')!.triples) : '—'" :tone="inf('RDFS')?.exists && inf('RDFS')?.status !== 'VALID' ? 'warm' : 'default'"
          :hint="inf('RDFS')?.exists ? (inf('RDFS')!.status === 'VALID' ? '규칙이 만든 사실 (어휘 줄 포함)' : `상태 ${inf('RDFS')!.status} — 다시 만들어야 합니다`) : '없음'" />
        <Stat label="추론 — OWLPRIME" :value="inf('OWLPRIME')?.exists ? fmtNum(inf('OWLPRIME')!.triples) : '—'" :tone="inf('OWLPRIME')?.exists && inf('OWLPRIME')?.status !== 'VALID' ? 'warm' : 'default'"
          :hint="inf('OWLPRIME')?.exists ? (inf('OWLPRIME')!.status === 'VALID' ? '전이 관계까지 푼 것' : `상태 ${inf('OWLPRIME')!.status} — 다시 만들어야 합니다`) : '없음'" />
        <Stat label="SPARQL" :value="m.sparql_ready ? '실행 가능' : '꺼짐'" :tone="m.sparql_ready ? 'default' : 'warm'" :hint="m.sparql_ready ? 'DB 의 Java 가 켜져 있습니다' : `DB 의 Java 상태: ${m.java ?? '모름'}`" />
      </div>

      <div class="mt-4 flex flex-wrap items-center gap-2">
        <Button v-if="m && !m.ready" :busy="r.busy === 'create'" :disabled="!!r.busy && r.busy !== 'create'" @click="r.create()">표본 그래프 만들기</Button>
        <template v-else-if="m">
          <Button size="sm" variant="secondary" :busy="r.busy === 'create'" :disabled="!!r.busy && r.busy !== 'create'" @click="confirm = 'recreate'">다시 만들기</Button>
          <Button size="sm" variant="danger" :busy="r.busy === 'drop'" :disabled="!!r.busy && r.busy !== 'drop'" @click="confirm = 'drop'">표본 그래프 지우기</Button>
        </template>
        <span class="text-xs" style="color: var(--text-muted);">
          지어낸 규범 문서 다섯 건(트리플 {{ m?.sample_triples ?? '—' }}건)입니다. 만드는 데 40초쯤 걸립니다 — 추론 그래프 하나에 10~20초.
        </span>
      </div>

      <div v-if="r.createError" class="mt-3 flex items-start gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-negative-soft); border-left: 3px solid var(--accent-negative); color: var(--text-primary);">
        <AlertTriangle :size="16" :stroke-width="1.75" class="shrink-0 mt-0.5" style="color: var(--accent-negative);" /><span class="break-all">{{ r.createError }}</span>
      </div>
      <div v-else-if="r.message" class="mt-3 flex items-center gap-2 px-3 py-2.5 rounded-md text-sm" style="background: var(--accent-positive-soft); border-left: 3px solid var(--accent-positive); color: var(--text-primary);">
        <CheckCircle2 :size="16" :stroke-width="1.75" style="color: var(--accent-positive);" />{{ r.message }}
      </div>

      <ul v-if="r.steps.length" class="mt-3 m-0 p-0 list-none flex flex-col gap-1.5">
        <li v-for="s in r.steps" :key="s.label" class="flex items-center gap-2 text-sm">
          <component :is="stepIcon[s.status]" :size="15" :stroke-width="1.75" :class="{ spin: s.status === 'running' }" :style="{ color: stepColor[s.status] }" />
          <span style="color: var(--text-primary);">{{ s.label }}</span>
          <span v-if="s.status === 'running'" class="text-xs" style="color: var(--text-muted);">실행 중…</span>
          <span v-else-if="s.status === 'skipped'" class="text-xs" style="color: var(--text-muted);">{{ s.note }}</span>
          <Badge v-else-if="s.elapsed_ms != null" tone="code">{{ fmtMs(s.elapsed_ms) }}</Badge>
          <span v-if="s.error" class="text-xs font-mono break-all" style="color: var(--accent-negative);">{{ s.error }}</span>
        </li>
      </ul>
    </Card>

    <Card v-if="m" title="만드는 문장" subtitle="패키지 SEM_APIS 로 네트워크 → 그래프 → (트리플 넣기) → 추론 그래프 순서입니다" :icon="Hammer">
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

    <ConfirmModal :open="confirm !== ''" :title="confirm === 'drop' ? '표본 그래프를 지울까요?' : '표본 그래프를 다시 만들까요?'" :danger="confirm === 'drop'"
      :confirm-label="confirm === 'drop' ? '지우기' : '다시 만들기'" @confirm="go(confirm as 'recreate' | 'drop')" @cancel="confirm = ''">
      <template v-if="confirm === 'drop'">그래프와 추론 그래프 둘을 지웁니다. RDF 네트워크는 남습니다. 지운 동안 「트리플」 · 「추론」 · 「SPARQL」 이 비어 있습니다 — [표본 그래프 만들기] 로 다시 만듭니다.</template>
      <template v-else>지금 그래프를 지우고 같은 내용으로 다시 만듭니다. 40초쯤 걸리고 그동안 다른 RDF 화면이 실패합니다.</template>
    </ConfirmModal>
  </div>
</template>

<style scoped>
.spin { animation: rdfspin 1s linear infinite; }
@keyframes rdfspin { to { transform: rotate(360deg); } }
</style>
