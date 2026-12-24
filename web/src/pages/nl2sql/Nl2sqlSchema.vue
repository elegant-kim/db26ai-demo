<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Table2, ChevronRight, ChevronDown, Tags, Eraser, FlaskConical } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Button from '@/components/ui/Button.vue'
import Badge from '@/components/ui/Badge.vue'
import ConfirmModal from '@/components/ui/ConfirmModal.vue'
import LoadingBlock from '@/components/ui/LoadingBlock.vue'
import EmptyState from '@/components/demo/EmptyState.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { fmtNum } from '@/lib/format'
import { useNl2sqlStore } from '@/stores/nl2sql'

const s = useNl2sqlStore()
const route = useRoute()
const router = useRouter()
const confirmRemove = ref(false)
const showSql = ref(false)
onMounted(() => { void s.init().then(() => { if (!s.schema && !s.schemaLoading && s.profile) void s.loadSchema() }) })
const result = computed(() => (s.annoResult && s.annoResult.profile === s.profile ? s.annoResult : null))
const ddl = computed(() => (result.value?.statements ?? []).map((x) => `${x};`).join('\n'))
const querySql = computed(() => s.schemaQueries.map((x) => `${x};`).join('\n\n'))
function remove() { confirmRemove.value = false; void s.annotate('remove') }
const toScenario = () => router.replace({ query: { ...route.query, sub: 'ask', run: undefined } })
</script>

<template>
  <div class="flex flex-col gap-4">
    <Card title="참조 테이블 · Display Annotation" :subtitle="`object_list — ${s.profile || '—'}`" :icon="Table2">
      <template #actions>
        <Button v-if="s.hasAnnotationSet" size="sm" :busy="s.annoBusy === 'apply'" :disabled="s.annoBusy !== '' && s.annoBusy !== 'apply'" @click="s.annotate('apply')"><Tags :size="14" :stroke-width="1.75" /> Annotation 적용</Button>
        <Button v-if="s.hasAnnotationSet" size="sm" variant="secondary" :busy="s.annoBusy === 'remove'" :disabled="s.annoBusy !== '' && s.annoBusy !== 'remove'" @click="confirmRemove = true"><Eraser :size="14" :stroke-width="1.75" /> 제거</Button>
        <Button size="sm" variant="secondary" title="질문 탭의 정확도 개선 시나리오 — Annotation 없이 · 적용 후의 SQL 과 프롬프트 비교" @click="toScenario"><FlaskConical :size="14" :stroke-width="1.75" /> 적용 전후 비교</Button>
        <Button size="sm" variant="ghost" :busy="s.schemaLoading" @click="s.loadSchema()">새로고침</Button>
      </template>
      <LoadingBlock v-if="s.schemaLoading" compact label="스키마를 읽는 중…" />
      <ErrorBox v-else-if="s.schemaError" :message="s.schemaError" title="스키마 조회 실패" mono />
      <EmptyState v-else-if="!s.schema || !s.schema.length" :icon="Table2" title="참조 테이블이 없습니다" :desc="s.schemaNotice || '프로필이 선택되지 않았거나 object_list 가 비어 있습니다.'" compact />
      <div v-else class="flex flex-col gap-1.5">
        <div v-for="t in s.schema" :key="t.table_name" class="rounded-md overflow-hidden" style="border: 1px solid var(--border-default);">
          <button class="w-full flex items-center gap-2 px-3 py-2 text-left" style="background: var(--bg-surface);" :aria-expanded="!!s.expanded[t.table_name]" @click="s.toggleTable(t.table_name)">
            <component :is="s.expanded[t.table_name] ? ChevronDown : ChevronRight" :size="14" :stroke-width="2" style="color: var(--text-muted);" />
            <span class="font-mono text-sm font-semibold" style="color: var(--text-primary);">{{ t.owner }}.{{ t.table_name }}</span>
            <span class="text-xs" style="color: var(--text-muted);">컬럼 {{ t.column_count }}<template v-if="t.num_rows != null"> · {{ fmtNum(t.num_rows) }}건</template></span>
            <Badge v-if="t.annotation" tone="info" class="ml-1 truncate max-w-[50%]">{{ t.annotation }}</Badge>
            <span v-if="t.error" class="text-xs ml-auto" style="color: var(--accent-negative);">{{ t.error }}</span>
          </button>
          <div v-if="s.expanded[t.table_name]" class="px-3 py-2 grid grid-cols-1 lg:grid-cols-2 gap-x-6" style="background: var(--bg-elevated);">
            <div v-for="c in t.columns" :key="c.column_name" class="col flex items-baseline gap-2 py-1 text-xs">
              <span class="font-mono w-44 shrink-0 truncate" style="color: var(--text-primary);">{{ c.column_name }}</span>
              <span class="font-mono w-28 shrink-0" style="color: var(--text-muted);">{{ c.data_type }}</span>
              <span class="min-w-0 truncate" :style="{ color: c.annotation ? 'var(--accent-info)' : 'var(--text-muted)' }">{{ c.annotation || '—' }}</span>
            </div>
          </div>
        </div>
      </div>
      <button v-if="querySql" type="button" class="mt-2 inline-flex items-center gap-1 text-xs" style="color: var(--text-secondary);" :aria-expanded="showSql" @click="showSql = !showSql"><component :is="showSql ? ChevronDown : ChevronRight" :size="13" :stroke-width="2" /> 조회 SQL</button>
      <SqlBlock v-if="showSql && querySql" :code="querySql" label="ALL_TAB_COLUMNS · ALL_ANNOTATIONS_USAGE" max-height="240px" class="mt-2" />
    </Card>

    <Card v-if="result" compact :title="result.kind === 'apply' ? 'Annotation 적용 DDL' : 'Annotation 제거 DDL'" :subtitle="`성공 ${result.statements.length}건 · 실패 ${result.errors.length}건`">
      <ErrorBox v-if="result.errors.length" :message="result.errors.join('\n')" title="실패" mono class="mb-2" />
      <SqlBlock v-if="ddl" :code="ddl" label="실행한 DDL" max-height="260px" />
      <div v-else class="text-sm" style="color: var(--text-muted);">실행에 성공한 DDL 없음</div>
    </Card>

    <ConfirmModal :open="confirmRemove" title="Annotation 제거" confirm-label="제거" danger @confirm="remove" @cancel="confirmRemove = false">
      프로필 <b>{{ s.profile }}</b> 의 Annotation 세트에 든 테이블에서 DISPLAY Annotation 을 모두 제거합니다.
    </ConfirmModal>
  </div>
</template>

<style scoped>
.col + .col { border-top: 1px dashed var(--border-default); }
</style>
