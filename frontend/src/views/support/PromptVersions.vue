<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { api, ticketTime } from '../../api/client'
import DeskSpinner from './DeskSpinner.vue'
import SupportDialog from './SupportDialog.vue'
import { prompts, useRequest, type Template, type PromptVersion } from './knowledge'
import './prompt-workspace.css'

const props = defineProps<{ scene?: string }>()
const templates = ref<Template[]>([])
const template = computed(() => props.scene
  ? templates.value.find(item => item.key === props.scene)
  : templates.value[0])
const versions = ref<PromptVersion[]>([])
const selected = ref<PromptVersion>()
const activeVersion = ref<PromptVersion>()
const more = ref(false)
const offset = ref(0)
const pageSize = 12
const editing = ref(false)
const content = ref('')
const dirty = computed(() => editing.value && content.value !== (selected.value?.content ?? ''))
const notice = ref('')
const dialog = ref<'preview' | 'activate'>()
const expected = ref<number>()
const sample = ref('')
const facts = ref('')
const output = ref<{ output: string; model: string }>()
const { busy, error, run } = useRequest()
const path = computed(() => prompts + '/' + encodeURIComponent(template.value?.key ?? ''))

function state(row: PromptVersion) {
  return row.version === template.value?.active_version ? '生效中' : row.published_at ? '历史发布' : '草稿'
}
function batch(start: number) {
  return api<PromptVersion[]>(path.value + '/versions?offset=' + start + '&limit=' + (pageSize + 1))
}
async function readVersions(preferred?: PromptVersion) {
  let rows = await batch(0)
  versions.value = rows.slice(0, pageSize)
  more.value = rows.length > pageSize
  offset.value = versions.value.length
  activeVersion.value = undefined
  // The active version may be older than the first page of drafts.
  while (template.value && !activeVersion.value) {
    activeVersion.value = rows.find(row => row.version === template.value?.active_version)
    if (activeVersion.value || rows.length <= pageSize) break
    rows = await batch(offset.value)
    versions.value.push(...rows.slice(0, pageSize))
    more.value = rows.length > pageSize
    offset.value = versions.value.length
  }
  if (preferred && !versions.value.some(row => row.version === preferred.version)) {
    versions.value.push(preferred)
    versions.value.sort((a,b) => b.version - a.version)
  }
  selected.value = versions.value.find(row => row.version === preferred?.version) ?? activeVersion.value ?? versions.value[0]
}
function load() {
  return run(async () => {
    const preferred = selected.value
    templates.value = await api<Template[]>(prompts)
    if (props.scene && !template.value) throw new Error('Prompt 场景不存在')
    if (template.value) await readVersions(preferred)
  })
}
function loadMore() {
  return run(async () => {
    const rows = await batch(offset.value)
    const page = rows.slice(0, pageSize)
    versions.value = [...versions.value, ...page.filter(row => !versions.value.some(item => item.version === row.version))]
      .sort((a,b) => b.version - a.version)
    offset.value += page.length
    more.value = rows.length > pageSize
  })
}
watch(() => props.scene, () => {
  selected.value = undefined
  versions.value = []
  editing.value = false
  dialog.value = undefined
  notice.value = ''
  void load()
}, { immediate: true })

const confirmDiscard = ref(false)
let resolveDiscard: ((allow: boolean) => void) | undefined
function mayNavigate() {
  if (busy.value || confirmDiscard.value) return false
  if (!dirty.value) return true
  confirmDiscard.value = true
  return new Promise<boolean>(resolve => { resolveDiscard = resolve })
}
function finishDiscard(allow: boolean) {
  confirmDiscard.value = false
  resolveDiscard?.(allow)
  resolveDiscard = undefined
}
onBeforeRouteUpdate(mayNavigate)
onBeforeRouteLeave(mayNavigate)
function edit() {
  content.value = selected.value?.content ?? ''
  notice.value = ''
  error.value = ''
  editing.value = true
}
async function discard() {
  if (!await mayNavigate()) return
  editing.value = false
  error.value = ''
}
async function select(row: PromptVersion) {
  if (!await mayNavigate()) return
  editing.value = false
  selected.value = row
  error.value = ''
}
function saveDraft() {
  return run(async () => {
    const result = await api<{ version: PromptVersion; reused: boolean }>(path.value + '/versions', { content: content.value.trim() })
    selected.value = result.version
    if (!versions.value.some(item => item.version === result.version.version)) {
      if (!result.reused) offset.value++
      versions.value = [...versions.value, result.version].sort((a,b) => b.version - a.version)
    }
    notice.value = (result.reused ? '内容相同，已打开版本 v' : '已保存草稿 v') + result.version.version
    editing.value = false
  })
}
function open(action: 'preview' | 'activate') {
  error.value = ''
  sample.value = ''
  facts.value = ''
  output.value = undefined
  expected.value = template.value?.active_version
  dialog.value = action
}
function close() {
  if (busy.value) return
  dialog.value = undefined
  error.value = ''
}
function submit() {
  return run(async () => {
    const row = selected.value
    if (!row) return
    if (dialog.value === 'preview') {
      output.value = undefined
      output.value = await api<{ output: string; model: string }>(path.value + '/preview',
        { version: row.version, sample: sample.value.trim(), facts: facts.value.trim() })
    } else if (dialog.value === 'activate' && expected.value !== undefined) {
      const updated = await api<Template>(path.value + '/activate', { version: row.version, expected_active_version: expected.value })
      const published = { ...row, published_at: row.published_at ?? updated.activated_at }
      templates.value = templates.value.map(item => item.key === updated.key ? updated : item)
      versions.value = versions.value.map(item => item.version === row.version ? published : item)
      selected.value = published
      activeVersion.value = published
      notice.value = '版本 v' + updated.active_version + ' 已生效'
      dialog.value = undefined
    }
  })
}
</script>

<template>
  <article class="config-page">
    <header class="config-header"><h1>Prompt 配置</h1>
      <button v-if="!editing" class="config-button" :disabled="busy" @click="load">刷新配置</button>
    </header>
    <nav v-if="templates.length" class="config-scenes" aria-label="Prompt 使用场景">
      <RouterLink v-for="item in templates" :key="item.key" :to="'/manage/prompts/' + item.key"
        :aria-current="template?.key === item.key ? 'page' : undefined">{{ item.label }}</RouterLink>
    </nav>
    <p v-if="error && !dialog" role="alert" class="error">{{ error }}</p>
    <DeskSpinner v-if="busy && !selected" />
    <p v-else-if="!template && !error">暂无可配置场景。</p>
    <div v-if="template && selected" class="config-layout">
      <section class="config-document" aria-label="Prompt 正文">
        <div class="config-document-head">
          <div><h2>{{ editing ? '编辑新草稿' : '版本 v' + selected.version }}</h2>
            <p v-if="editing">基于 v{{ selected.version }} · 保存后生成独立版本</p>
            <p v-else><span class="config-state" :data-state="state(selected)">{{ state(selected) }}</span>
              <template v-if="selected.version === template.active_version"> · 生效于 {{ ticketTime(template.activated_at) }}</template>
              <template v-else> · 创建于 {{ ticketTime(selected.created_at) }}</template>
            </p>
          </div>
          <div v-if="!editing" class="config-actions">
            <button class="config-button" :disabled="busy" @click="open('preview')">试跑</button>
            <button class="config-button" :disabled="busy" @click="edit">基于此版编辑</button>
            <button v-if="selected.version !== template.active_version" class="config-primary" :disabled="busy" @click="open('activate')">发布此版本</button>
          </div>
        </div>
        <form v-if="editing" @submit.prevent="saveDraft">
          <label class="config-field">提示词正文
            <textarea v-model="content" required maxlength="4000" rows="12" :disabled="busy" />
          </label>
          <div class="config-form-footer"><small>{{ content.length }} / 4000</small>
            <button class="config-button" type="button" :disabled="busy" @click="discard">取消编辑</button>
            <button class="config-primary" :disabled="busy || !content.trim()" type="submit">{{ busy ? '保存中…' : '保存草稿' }}</button>
          </div>
        </form>
        <p v-else class="config-content">{{ selected.content }}</p>
        <div v-if="!editing && activeVersion && selected.version !== activeVersion.version" class="config-active-link">
          当前生效 v{{ activeVersion.version }}
          <button class="config-button" @click="select(activeVersion)">查看生效内容</button>
        </div>
        <p v-if="notice" class="config-notice" role="status">{{ notice }}</p>
      </section>
      <aside class="config-history" aria-labelledby="prompt-history">
        <h2 id="prompt-history">版本记录</h2>
        <button v-for="row in versions" :key="row.version" class="config-version" :disabled="busy"
          :aria-current="row.version === selected.version ? 'true' : undefined" @click="select(row)">
          <strong>v{{ row.version }}</strong>
          <span class="config-state" :data-state="state(row)">{{ state(row) }}</span>
          <time :datetime="row.created_at">{{ ticketTime(row.created_at) }}</time>
        </button>
        <button v-if="more" class="config-button" :disabled="busy" @click="loadMore">加载更早版本</button>
      </aside>
    </div>
    <SupportDialog v-if="confirmDiscard" title="放弃未保存的草稿？" close-label="继续编辑" @close="finishDiscard(false)">
      <p>离开后，这次编辑的内容将丢失。</p>
      <template #actions><button class="config-primary" @click="finishDiscard(true)">放弃更改</button></template>
    </SupportDialog>
    <SupportDialog v-if="dialog && selected && template" :title="dialog === 'preview' ? '试跑 Prompt' : '发布此版本'"
      :description="template.label + ' · v' + selected.version" :wide="dialog === 'preview'" @close="close">
      <form v-if="dialog === 'preview'" id="prompt-preview-form" class="config-dialog-fields" @submit.prevent="submit">
        <label class="config-field">样例问题<textarea v-model="sample" required maxlength="1200" rows="3" :disabled="busy" /></label>
        <label class="config-field">已知事实（选填）<textarea v-model="facts" maxlength="2500" rows="3" :disabled="busy" /></label>
        <section v-if="output" aria-live="polite" class="config-preview-output">
          <h3>试跑结果 <small>{{ output.model }}</small></h3><p class="config-content">{{ output.output }}</p>
        </section>
      </form>
      <p v-else>将「{{ template.label }}」的生效版本从 v{{ expected }} 切换到 v{{ selected.version }}，后续请求将使用此版本。</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <template #actions>
        <button v-if="dialog === 'preview'" class="config-primary" type="submit" form="prompt-preview-form"
          :disabled="busy || !sample.trim()">{{ busy ? '试跑中…' : '生成预览' }}</button>
        <button v-else class="config-primary" :disabled="busy" @click="submit">{{ busy ? '发布中…' : '确认发布' }}</button>
      </template>
    </SupportDialog>
  </article>
</template>
