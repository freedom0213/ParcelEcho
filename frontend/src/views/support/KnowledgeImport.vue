<script setup lang="ts">
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import StaffSelect from './StaffSelect.vue'
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { api } from '../../api/client'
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
const doc = ref<KnowledgeDoc>()
const { busy, error, run } = useRequest()
function choose(event: Event) {
  file.value = (event.target as HTMLInputElement).files?.[0]
  if (!title.value && file.value) title.value = file.value.name.replace(/\.(md|txt)$/i, '').slice(0, 160)
}
function load() { return run(async () => { doc.value = await api<KnowledgeDoc>(documents + '/' + props.id) }) }
onMounted(() => { if (props.id) void load() })
function submit() {
  return run(async () => {
    if (!file.value) return
    if (file.value.size > 1024 * 1024) throw new Error('文件大小不能超过 1 MiB')
    const data = new FormData()
    data.set('file', file.value)
    if (!props.id) { data.set('title', title.value.trim()); data.set('audience', audience.value) }
    const result = await api<ImportResult>(props.id ? documents + '/' + props.id + '/versions' : documents, data)
    await router.push(library + '/' + result.document.id + '/versions/' + result.version.version)
  })
}
</script>
<template>
  <article class="support-page">
    <KnowledgeBreadcrumbs :current="id ? '导入新版本' : '导入文档'" :document-id="id" />
    <header class="support-page-head"><h1>{{ id ? '导入新版本' : '导入文档' }}</h1></header>
    <section class="support-card resource-form">
      <p v-if="doc?.archived_at">这份文档已下架。</p>
      <form v-else-if="!id || doc" @submit.prevent="submit">
        <h2>{{ doc?.title || '文档资料' }}</h2>
        <p class="muted">导入后先预览切分结果，发布后助手即可检索。</p>
        <label>源文件<input type="file" accept=".md,.txt" required @change="choose"><small>UTF-8 编码的 Markdown 或 TXT，最大 1 MiB。</small></label>
        <template v-if="!id">
          <label>文档名称<input v-model="title" required maxlength="160"></label>
          <StaffSelect v-model="audience" label="可见范围" :options="audienceOptions" />
        </template>
        <p v-else-if="doc">可见范围 · {{ audienceName(doc.audience) }}</p>
        <Button type="submit" :disabled="busy || !file || (!id && !title.trim())">{{ busy ? '正在导入…' : '导入并预览切分' }}</Button>
      </form>
      <p v-else-if="busy" role="status">正在读取文档…</p>
      <p v-if="error" role="alert" class="error">{{ error }} <Button v-if="id && !doc" variant="outline" @click="load">重试</Button></p>
    </section>
  </article>
</template>
