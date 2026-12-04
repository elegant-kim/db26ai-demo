<script setup lang="ts">
/**
 * 지식 라이브러리 — 항목 한 건. 본문은 글 · 코드 블록(복사) · 「주의」 상자로 나눠 그린다(lib/perfKms.ts splitBody).
 * 아래에 같이 볼 항목과 이 글에 나오는 용어의 뜻을 붙인다 — 용어를 다시 찾으러 나가지 않게.
 * editable 이면 [고치기](이 Mac 에서 연 실제 라이브러리), preview 면 편집기의 미리보기 — 돌아가기 · 고치기 단추가 없다.
 */
import { computed } from 'vue'
import { ArrowLeft, ChevronRight, Pencil, TriangleAlert } from 'lucide-vue-next'
import Badge from '@/components/ui/Badge.vue'
import Button from '@/components/ui/Button.vue'
import SqlBlock from '@/components/demo/SqlBlock.vue'
import { renderMarkdown } from '@/lib/markdown'
import { codeLabel, KIND_TONE, splitBody, type KmsEntry } from '@/lib/perfKms'

const props = defineProps<{ entry: KmsEntry; editable?: boolean; preview?: boolean }>()
const emit = defineEmits<{ back: []; open: [code: string]; topic: [code: string]; edit: [] }>()
const segs = computed(() => splitBody(props.entry.body))
</script>

<template>
  <article class="flex flex-col gap-4">
    <header class="flex flex-col gap-2">
      <div class="flex items-center gap-2 flex-wrap text-xs" style="color: var(--text-muted);">
        <Button v-if="!preview" variant="ghost" size="sm" @click="emit('back')"><ArrowLeft :size="14" class="mr-1 inline" />목록</Button>
        <button type="button" class="crumb" @click="emit('topic', entry.group)">{{ entry.group_name }}</button>
        <template v-if="entry.topic !== entry.group"><ChevronRight :size="12" /><button type="button" class="crumb" @click="emit('topic', entry.topic)">{{ entry.topic_name }}</button></template>
        <span class="grow" />
        <Button v-if="editable && !preview" variant="secondary" size="sm" title="고치기 (e)" @click="emit('edit')"><Pencil :size="13" />고치기</Button>
      </div>
      <h2 class="m-0 flex items-center gap-2 flex-wrap text-lg font-semibold" style="color: var(--text-primary); line-height: 1.4;">
        <span class="kcode">{{ entry.code }}</span>{{ entry.title }}
      </h2>
      <div class="flex items-center gap-1.5 flex-wrap">
        <Badge v-if="entry.draft" tone="warm">초안 — 정리 전</Badge>
        <Badge :tone="KIND_TONE[entry.kind]">{{ entry.kind }}</Badge>
        <Badge v-if="entry.basis" tone="default">기준 {{ entry.basis }}</Badge>
        <Badge v-if="entry.needs" tone="warm">필요 · {{ entry.needs }}</Badge>
        <span v-if="entry.updated" class="text-xs" style="color: var(--text-muted);">고친 날 {{ entry.updated }}</span>
      </div>
      <p v-if="entry.summary" class="m-0 text-sm lead">{{ entry.summary }}</p>
    </header>

    <template v-for="(s, i) in segs" :key="i">
      <div v-if="s.type === 'md'" class="md-body text-sm" style="color: var(--text-secondary);" v-html="renderMarkdown(s.text)"></div>
      <SqlBlock v-else-if="s.type === 'code'" :code="s.text" :lang="s.lang === 'sql' || s.lang === 'plsql' ? 'sql' : 'text'" :label="codeLabel(s.lang)" max-height="520px" />
      <div v-else class="warn">
        <div class="flex items-center gap-1.5 text-sm font-semibold mb-1" style="color: var(--text-primary);"><TriangleAlert :size="15" style="color: var(--accent-warm);" />주의</div>
        <div class="md-body text-sm" style="color: var(--text-primary);" v-html="renderMarkdown(s.text)"></div>
      </div>
    </template>

    <section v-if="entry.related.length" class="foot">
      <h3 class="foot-h">같이 볼 항목</h3>
      <ul class="m-0 p-0 list-none flex flex-col gap-1">
        <li v-for="r in entry.related" :key="r.code">
          <button type="button" class="rel" @click="emit('open', r.code)"><span class="kcode">{{ r.code }}</span><span>{{ r.title }}</span><Badge :tone="KIND_TONE[r.kind]">{{ r.kind }}</Badge></button>
        </li>
      </ul>
    </section>

    <section v-if="entry.terms.length" class="foot">
      <h3 class="foot-h">이 글에 나오는 용어</h3>
      <dl class="m-0 grid gap-x-4 gap-y-1.5 terms">
        <template v-for="t in entry.terms" :key="t.term">
          <dt class="text-sm font-medium" style="color: var(--text-primary);">{{ t.term }}</dt>
          <dd class="m-0 text-sm" style="color: var(--text-secondary); line-height: 1.55;">{{ t.def }}</dd>
        </template>
      </dl>
    </section>
  </article>
</template>

<style scoped>
.kcode { font-family: var(--font-mono, ui-monospace, SFMono-Regular, Menlo, monospace); font-size: 11px; font-weight: 500; padding: 2px 6px; border-radius: 4px; background: var(--accent-primary-soft); color: var(--accent-primary); white-space: nowrap; }
.crumb { color: var(--text-secondary); padding: 2px 4px; border-radius: 4px; }
.crumb:hover { background: var(--bg-surface); color: var(--accent-primary); }
.lead { color: var(--text-primary); line-height: 1.65; padding: 10px 14px; border-left: 3px solid var(--accent-primary); background: var(--bg-surface); border-radius: 0 6px 6px 0; }
.warn { padding: 12px 16px; border-radius: 8px; background: var(--accent-warm-soft); border: 1px solid color-mix(in srgb, var(--accent-warm) 35%, transparent); }
.foot { padding-top: 14px; border-top: 1px solid var(--border-default); }
.foot-h { margin: 0 0 8px; font-size: 12px; font-weight: 600; color: var(--text-muted); letter-spacing: 0.02em; }
.rel { display: inline-flex; align-items: center; gap: 8px; text-align: left; font-size: 14px; color: var(--text-primary); padding: 4px 6px; border-radius: 6px; }
.rel:hover { background: var(--bg-surface); color: var(--accent-primary); }
.terms { grid-template-columns: minmax(8rem, max-content) 1fr; }
@media (max-width: 640px) { .terms { grid-template-columns: 1fr; } .terms dd { margin-bottom: 6px; } }
</style>
