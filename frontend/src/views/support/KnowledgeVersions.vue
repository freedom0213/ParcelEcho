<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, api, ticketTime } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import SupportDialog from './SupportDialog.vue'
import { audienceName, documents, library, pageSize, useRequest, type DocVersion, type KnowledgeDoc } from './knowledge'

const props = defineProps<{ id: string }>()
const path = computed(() => documents + '/' + props.id)
const doc = ref<KnowledgeDoc>()
const versions = ref<DocVersion[]>([])
const route = useRoute()
const router = useRouter()
const confirmArchive = computed(() => route.query.action === 'archive'
  && account.value?.can_manage_configuration && doc.value && !doc.value.archived_at)
function setArchiveOpen(open: boolean) {
  void router.replace({ query: { ...route.query, action: open ? 'archive' : undefined } })
}
const page = ref(1)
const more = ref(false)
const { busy, error, run } = useRequest()
function load(next = 1) {
  return run(async () => {
    const [metadata, batch] = await Promise.all([
      api<KnowledgeDoc>(path.value),
      api<DocVersion[]>(path.value + '/versions?offset=' + (next - 1) * pageSize + '&limit=' + (pageSize + 1)),
    ])
    doc.value = metadata
    versions.value = batch.slice(0, pageSize)
    more.value = batch.length > pageSize
    page.value = next
  })
}
watch(path, () => { doc.value = undefined; void load() }, { immediate: true })
function archive() {
  return run(async () => {
    doc.value = await api<KnowledgeDoc>(path.value + '/archive', {})
    setArchiveOpen(false)
  })
}
</script>

<template>
  <article class="kb kb-history">
    <KnowledgeBreadcrumbs current="版本记录" />
    <p v-if="busy && !doc" role="status">正在读取版本…</p>
    <p v-if="error && !confirmArchive" class="error" role="alert">{{ error }} <button @click="load(page)">重试</button></p>
    <template v-if="doc">
      <header class="kb-head">
        <h1>{{ doc.title }}</h1>
        <template v-if="account?.can_manage_configuration && !doc.archived_at">
          <button class="kb-quiet" @click="setArchiveOpen(true)">下架文档</button>
          <RouterLink class="kb-action" :to="library + '/' + id + '/import'">导入新版本</RouterLink>
        </template>
      </header>
      <div class="kb-meta">{{ audienceName(doc.audience) }}
        <span v-if="doc.archived_at">已于 {{ ticketTime(doc.archived_at) }} 下架</span>
        <RouterLink v-else-if="doc.active_version" :to="library + '/' + id + '/versions/' + doc.active_version">阅读生效版本 v{{ doc.active_version }}<DeskIcon name="right" /></RouterLink>
        <span v-else>尚未发布</span>
      </div>
      <ol class="kb-log" aria-label="版本记录" :aria-busy="busy">
        <li v-for="item in versions" :key="item.version">
          <RouterLink :to="library + '/' + id + '/versions/' + item.version">
            <div><strong>v{{ item.version }}</strong>
              <span class="kb-state" :data-state="doc.active_version === item.version ? 'live' : item.published_at ? 'off' : 'draft'">
                {{ doc.active_version === item.version ? '生效中' : item.published_at ? '历史发布' : '草稿' }}
              </span>
            </div>
            <div><strong>{{ item.filename }}</strong><small>{{ item.chunk_count }} 个片段</small></div>
            <div><small>导入于 {{ ticketTime(item.created_at) }}</small>
              <small v-if="item.published_at">发布于 {{ ticketTime(item.published_at) }}</small>
            </div>
            <DeskIcon name="right" />
          </RouterLink>
        </li>
      </ol>
      <p v-if="!versions.length">暂无版本</p>
      <footer v-if="more || page > 1" class="kb-pager">
        <button :disabled="busy || page === 1" @click="load(page - 1)">上一页</button>
        第 {{ page }} 页 <button :disabled="busy || !more" @click="load(page + 1)">下一页</button>
      </footer>
      <SupportDialog v-if="confirmArchive" title="下架文档" @close="!busy && setArchiveOpen(false)">
        <p>下架《{{ doc.title }}》后，助手将停止检索这份文档。管理员仍可查阅所有版本。</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <template #actions><button class="kb-confirm danger" :disabled="busy" @click="archive">{{ busy ? '下架中…' : '确认下架' }}</button></template>
      </SupportDialog>
    </template>
  </article>
</template>
