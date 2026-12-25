<script setup lang="ts">
/**
 * 컨버지드 질의 — 같은 문서 세트를 관계형 · JSON · 그래프 · 벡터로 한 번씩, 그리고 SELECT 한 문장으로 조회한다. LLM 호출 없음.
 * 주소: `&q=<질문>` 은 입력줄에 넣고 `&run=1` 이면 실행한다.
 */
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Play } from 'lucide-vue-next'
import Card from '@/components/ui/Card.vue'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import ErrorBox from '@/components/demo/ErrorBox.vue'
import { useRunParam } from '@/composables/useRunParam'
import { fmtMs, fmtNum } from '@/lib/format'
import { useConverged } from '@/stores/converged'
import type { DocImpactStore } from '@/stores/docimpact'
import PartCard from './converged/PartCard.vue'

const props = defineProps<{ store: DocImpactStore; demo: string }>()
const s = useConverged(props.store.space)
const route = useRoute()
const mine = () => route.query.demo === props.demo && route.query.sub === 'converged'
const examples = computed(() => props.store.info?.questions ?? [])
const nextKey = computed(() => (s.running ? s.meta?.parts.find((p) => !s.parts[p.key])?.key : undefined))
const blocked = computed(() => s.running || !s.question.trim() || (!!s.meta && !s.meta.ready))

onMounted(() => { void s.load() })
// 아래 useRunParam 보다 먼저 등록한다 — 실행하기 전에 질문이 들어가 있어야 한다
watch(() => [route.path, route.query.demo, route.query.sub, route.query.q] as const, ([path, , , q]) => {
  if (path !== '/live' || !mine() || typeof q !== 'string' || !q || q === s.link) return
  s.link = q
  s.question = q
}, { immediate: true })
useRunParam('/live', () => {
  const key = JSON.stringify([route.query.q, route.query.run])
  if (key === s.ranLink) return                   // 주소의 값은 한 번만 — 다녀온 사이의 결과를 덮지 않는다
  s.ranLink = key
  void s.run(s.question.trim() || examples.value[0]?.text || '')
}, mine)
</script>

<template>
  <div class="flex flex-col gap-5">
    <Card>
      <form class="flex items-stretch gap-2" @submit.prevent="s.run()">
        <input v-model="s.question" class="ask" type="text" maxlength="300" placeholder="개정 내용에 대한 질문" aria-label="질문"
          @keydown.meta.enter.prevent="s.run()" @keydown.ctrl.enter.prevent="s.run()" />
        <Button type="submit" :busy="s.running" :disabled="blocked"><Play v-if="!s.running" :size="15" :stroke-width="1.75" /> 실행</Button>
      </form>
      <div v-if="examples.length" class="flex flex-wrap gap-1.5 mt-2.5">
        <button v-for="q in examples" :key="q.text" type="button" class="q" :class="{ on: s.question === q.text }" :disabled="s.running" @click="s.question = q.text">{{ q.text }}</button>
      </div>
      <div v-if="s.meta" class="flex flex-wrap items-center gap-2 mt-3">
        <Badge tone="code">{{ s.meta.model }}</Badge>
        <Badge :tone="s.meta.view.exists ? 'default' : 'warm'">{{ s.meta.view.name }} — {{ s.meta.view.exists ? '생성됨' : '미생성 · 실행 시 생성' }}</Badge>
        <span class="flex-1"></span>
        <template v-if="s.check">
          <Badge :tone="s.check.same === null ? 'default' : s.check.same ? 'positive' : 'negative'">
            조 수 — 한 문장 {{ s.check.articles_one === null ? '—' : fmtNum(s.check.articles_one) }} · 그래프 {{ s.check.articles_graph === null ? '—' : fmtNum(s.check.articles_graph) }}<template v-if="s.check.same !== null"> · {{ s.check.same ? '일치' : '불일치' }}</template>
          </Badge>
          <Badge v-if="s.elapsed != null" tone="code" title="응답 시간">{{ fmtMs(s.elapsed) }}</Badge>
        </template>
      </div>
    </Card>

    <ErrorBox :message="s.metaError"><Button size="sm" variant="secondary" @click="s.load(true)">다시 조회</Button></ErrorBox>
    <ErrorBox :message="s.meta && !s.meta.ready ? s.meta.reason : ''"><Button size="sm" variant="secondary" @click="s.load(true)">다시 조회</Button></ErrorBox>
    <ErrorBox :message="s.error" mono />

    <PartCard v-for="(p, i) in s.meta?.parts ?? []" :key="p.key" :no="i + 1" :spec="p" :part="s.parts[p.key]" :busy="nextKey === p.key" :since="s.partStarted" />
  </div>
</template>

<style scoped>
.ask { flex: 1; min-width: 0; height: 42px; padding: 0 12px; border: 1px solid var(--border-strong); border-radius: var(--radius-control); background: var(--bg-elevated); color: var(--text-primary); font-size: 15px; outline: none; }
.ask:focus { border-color: var(--accent-primary); }
.q { padding: 4px 10px; border: 1px solid var(--border-default); border-radius: var(--radius-pill); background: var(--bg-elevated); color: var(--text-secondary); font-size: 12.5px; text-align: left; }
.q:hover { background: var(--bg-hover); color: var(--text-primary); }
.q.on { border-color: var(--accent-primary); background: var(--accent-primary-soft); color: var(--accent-primary); }
</style>
