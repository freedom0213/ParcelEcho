<script setup lang="ts">
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import { nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { account, api } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { documents, pageSize, useRequest, type Chunk, type KnowledgeDoc } from './knowledge'
const props = defineProps<{ id: string; version: string }>()
const route = useRoute()
const path = documents + '/' + props.id
const versionPath = path + '/versions/' + props.version
const doc = ref<KnowledgeDoc>()
const chunks = ref<Chunk[]>([])
const page = ref(1)
const total = ref(0)
const notice = ref('')
const { busy, error, run } = useRequest()
function load(next: number) {
  return run(async () => {
    const [metadata, batch] = await Promise.all([api<KnowledgeDoc>(path), api<{ total: number; items: Chunk[] }>(versionPath + '/chunks?limit=' + pageSize + '&offset=' + (next - 1) * pageSize)])
    doc.value = metadata; chunks.value = batch.items; total.value = batch.total; page.value = next
    await nextTick()
    if (route.hash) document.getElementById(route.hash.slice(1))?.scrollIntoView({ block: 'center' })
  })
}
onMounted(() => load(Math.max(1, Number.parseInt(String(route.query.page)) || 1)))
function publish() {
  return run(async () => {
    if (!doc.value) return
    doc.value = await api<KnowledgeDoc>(versionPath + '/publish', { expected_active_version: doc.value.active_version })
    notice.value = '版本 v' + props.version + ' 已发布。'
  })
}
</script>
<template>
  <article class="support-page">
    <KnowledgeBreadcrumbs current="预览切分" :document-id="id" />
    <header class="support-page-head"><div><h1>预览切分</h1><p v-if="doc">{{ doc.title }} · v{{ version }} · 共 {{ total }} 个片段</p></div>
      <div class="support-actions">
        <Button v-if="account?.can_manage_configuration && doc && !doc.archived_at" :disabled="busy || doc.active_version === Number(version)" @click="publish">{{ doc.active_version === Number(version) ? '当前生效版本' : '发布此版本' }}</Button>
      </div>
    </header>
    <p v-if="error" role="alert" class="error">{{ error }} <Button variant="outline" @click="load(page)">刷新预览</Button></p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <section class="support-card"><h2 class="support-card-head">文档片段</h2>
      <p v-if="!chunks.length && !error" class="support-message">{{ busy ? '正在读取片段…' : '本页没有片段。' }}</p>
      <section v-for="chunk in chunks" :id="'chunk-' + chunk.id" :key="chunk.id" class="resource-entry">
        <small>片段 {{ chunk.position }}</small><h3 v-if="chunk.section_path.length">{{ chunk.section_path.join(' / ') }}</h3><p class="resource-text">{{ chunk.text }}</p>
      </section>
      <footer v-if="page > 1 || total > pageSize" class="resource-pager"><Button variant="outline" size="sm" :disabled="busy || page === 1" @click="load(page - 1)">上一页</Button>
        第 {{ page }} 页 <Button variant="outline" size="sm" :disabled="busy || page * pageSize >= total" @click="load(page + 1)">下一页</Button></footer>
    </section>
  </article>
</template>
