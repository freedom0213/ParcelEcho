<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../../api/client'
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import './library-tools.css'
import StaffSelect from './StaffSelect.vue'
import { audienceName, documents, library, useRequest, type Audience, type KnowledgeDoc, type ImportResult } from './knowledge'

const props = defineProps<{ id?: string }>()
const router = useRouter()
const title = ref('')
const audience = ref<Audience>('support_internal')
const audienceOptions = [
  { value: 'support_internal', label: '客服内部' },
  { value: 'buyer_public', label: '买家公开' },
] as const
const file = ref<File>()
const preview = ref('')
const picker = ref<HTMLInputElement>()
const dragging = ref(false)
const doc = ref<KnowledgeDoc>()
const { busy, error, run } = useRequest()
let previousName = ''
function choose(files?: FileList | null) {
  dragging.value = false
  if (!files?.length || busy.value) return
  const selected = files[0]
  const multiple = files.length > 1
  if (picker.value) picker.value.value = ''
  return run(async () => {
    file.value = undefined
    preview.value = ''
    if (multiple) throw new Error('每次只能导入一份文档')
    if (!/\.(md|txt)$/i.test(selected.name)) throw new Error('请选择 Markdown 或 TXT 文件')
    if (selected.size > 1024 * 1024) throw new Error('文件大小不能超过 1 MiB')
    let text: string
    try { text = new TextDecoder('utf-8', { fatal: true }).decode(await selected.arrayBuffer()) }
    catch { throw new Error('无法读取文件，请检查文件是否为 UTF-8 编码') }
    if (!text.trim()) throw new Error('文件内容为空')
    preview.value = text.slice(0, 2000) + (text.length > 2000 ? '…' : '')
    file.value = selected
    const name = selected.name.replace(/\.(md|txt)$/i, '').slice(0, 160)
    if (!title.value || title.value === previousName) title.value = name
    previousName = name
  })
}
function load() { return run(async () => { doc.value = await api<KnowledgeDoc>(documents + '/' + props.id) }) }
onMounted(() => { if (props.id) void load() })
function submit() {
  return run(async () => {
    if (!file.value) return
    const data = new FormData()
    data.set('file', file.value)
    if (!props.id) { data.set('title', title.value.trim()); data.set('audience', audience.value) }
    const result = await api<ImportResult>(props.id ? documents + '/' + props.id + '/versions' : documents, data)
    await router.push({ path: library + '/' + result.document.id + '/versions/' + result.version.version,
      state: { importNote: result.reused ? '文件内容相同，已打开已有版本。' : '已导入草稿，请核对片段。' } })
  })
}
</script>

<template>
  <article class="kb kb-import">
    <KnowledgeBreadcrumbs :current="id ? '导入新版本' : '导入文档'" :document-id="id" />
    <header class="kb-head"><h1>{{ doc?.title || '导入知识文档' }}</h1></header>
    <p v-if="doc?.archived_at">这份文档已下架。</p>
    <form v-else-if="!id || doc" class="kb-upload" @submit.prevent="submit">
      <div class="kb-fields">
        <input ref="picker" type="file" hidden accept=".md,.txt" aria-label="源文件" @change="choose(picker?.files)">
        <button type="button" class="kb-drop" :class="{ dragging }" :disabled="busy" @click="picker?.click()"
          @dragover.prevent="dragging = true" @dragleave="dragging = false" @drop.prevent="choose($event.dataTransfer?.files)">
          <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M12 15V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5" />
          </svg>
          <strong>{{ file?.name || '拖放文件到这里，或点击选择' }}</strong>
          <small>{{ file ? file.size.toLocaleString() + ' 字节 · 点击更换文件' : 'UTF-8 · Markdown 或 TXT · 最大 1 MiB' }}</small>
        </button>
        <template v-if="!id">
          <label>文档名称<input v-model="title" required maxlength="160" placeholder="默认使用文件名" :disabled="busy"></label>
          <StaffSelect v-model="audience" label="可见范围" :options="audienceOptions" :disabled="busy" />
        </template>
        <p v-else-if="doc">可见范围 · {{ audienceName(doc.audience) }}</p>
        <p class="kb-note">{{ (doc?.audience ?? audience) === 'buyer_public' ? '发布后买家助手也能检索，请确认内容可以公开。' : '仅供客服使用，买家助手无法检索。' }}</p>
        <div class="kb-meta">
          <button type="submit" class="kb-action" :disabled="busy || !file || (!id && !title.trim())">{{ busy ? '正在处理…' : '导入并预览切分' }}</button>
          <RouterLink :to="id ? library + '/' + id : library">取消</RouterLink>
        </div>
        <p v-if="error" role="alert" class="error">{{ error }}</p>
      </div>
      <section class="kb-sample">
        <h2>{{ file ? '源文件预览' : '发布前核对' }}</h2>
        <p v-if="file" class="kb-text">{{ preview }}</p>
        <template v-else>
          <p>选择文件后，可在这里预览开头的文本。Markdown 文件会按标题分节。</p>
          <p>导入后先核对文档片段。{{ id ? '发布新版本前，当前生效内容保持不变。' : '发布后，助手才能检索到这份资料。' }}</p>
        </template>
      </section>
    </form>
    <p v-else-if="busy" role="status">正在读取文档…</p>
    <p v-else-if="error" role="alert" class="error">{{ error }} <button @click="load">重试</button></p>
  </article>
</template>
