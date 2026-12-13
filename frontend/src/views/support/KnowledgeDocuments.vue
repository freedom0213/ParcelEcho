<script setup lang="ts">
import { DropdownMenuRoot, DropdownMenuTrigger, DropdownMenuPortal, DropdownMenuContent, DropdownMenuItem } from 'reka-ui'
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { account, api, ticketTime } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import KnowledgeArchiveDialog from './KnowledgeArchiveDialog.vue'
import KnowledgeReader from './KnowledgeReader.vue'
import StaffSelect from './StaffSelect.vue'
import { audienceName, documents, library, pageSize, useRequest, type KnowledgeDoc } from './knowledge'
import './library.css'

const route = useRoute()
const router = useRouter()
const admin = computed(() => account.value?.can_manage_configuration)
const { busy, error, run } = useRequest()
const docs = ref<KnowledgeDoc[]>([])
const archiveTarget = ref<KnowledgeDoc>()
function archived(updated: KnowledgeDoc) {
  docs.value = docs.value.map(doc => doc.id === updated.id ? updated : doc)
  archiveTarget.value = undefined
}
const term = ref('')
const scope = ref('all')
const options = [
  { value: 'all', label: '全部范围' }, { value: 'support_internal', label: '客服内部' },
  { value: 'buyer_public', label: '买家公开' },
]
const filtered = computed(() => docs.value.filter(doc =>
  (scope.value === 'all' || doc.audience === scope.value) && doc.title.toLowerCase().includes(term.value.trim().toLowerCase())))
const page = ref(1)
const pages = computed(() => Math.ceil(filtered.value.length / pageSize))
const batch = computed(() => filtered.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const current = computed(() => batch.value.find(item => item.id === Number(route.query.doc)) ?? batch.value[0])

function load() {
  return run(async () => {
    // The API lists metadata in batches and has no title filter. Never download document bodies for search.
    const all: KnowledgeDoc[] = []
    for (let offset = 0; ; offset += 100) {
      const rows = await api<KnowledgeDoc[]>(documents + '?offset=' + offset + '&limit=100')
      all.push(...rows)
      if (rows.length < 100) break
    }
    docs.value = all
    page.value = Math.max(1, Math.floor(filtered.value.findIndex(doc => doc.id === Number(route.query.doc)) / pageSize) + 1)
  })
}
function select(id?: number) {
  void router.replace({ query: id ? { doc: id } : {} })
}
onMounted(load)
</script>

<template>
  <article class="kb kb-catalog" :class="{ 'kb-reading': route.query.doc && current }">
    <header class="kb-head">
      <h1>知识文档</h1>
      <button class="kb-icon" title="刷新知识文档" :disabled="busy" @click="load"><DeskIcon name="refresh" /></button>
      <RouterLink v-if="admin" class="kb-action" to="/manage/knowledge/import">导入文档</RouterLink>
    </header>
    <DeskSpinner v-if="busy" />
    <p v-else-if="error" class="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <div v-else-if="!docs.length" class="kb-empty">
      <DeskIcon name="documents" />
      <h2>{{ admin ? '还没有知识文档' : '暂无已发布的文档' }}</h2>
      <p>{{ admin ? '可导入 Markdown 或 TXT 文件，核对片段后发布。' : '管理员发布后，你可以在这里查阅客服内部和买家公开资料。' }}</p>
      <RouterLink v-if="admin" class="kb-action" to="/manage/knowledge/import">导入第一份文档</RouterLink>
    </div>
    <div v-else class="kb-split">
      <aside class="kb-index">
        <label class="desk-search"><DeskIcon name="search" />
          <input v-model="term" type="search" aria-label="搜索文档名称" placeholder="搜索文档名称" @input="page = 1; select()">
        </label>
        <div class="kb-controls">
          <StaffSelect v-model="scope" label="可见范围" :options="options" @update:model-value="page = 1; select()" />
          <small aria-live="polite">{{ filtered.length }} 份文档</small>
        </div>
        <nav aria-label="文档目录">
          <div v-for="doc in batch" :key="doc.id" class="kb-index-row">
            <button class="kb-doc-select" :aria-current="current?.id === doc.id ? 'true' : undefined" @click="select(doc.id)">
              <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" aria-hidden="true">
                <path d="M14 3H5v18h14V8zM14 3v6h5M8 12h8m-8 4h6" />
              </svg>
              <span>{{ doc.title }}<small>{{ audienceName(doc.audience) }} · {{ doc.archived_at ? '已下架' : doc.active_version ? 'v' + doc.active_version : '待发布' }}</small></span>
            </button>
            <DropdownMenuRoot v-if="admin">
              <DropdownMenuTrigger class="kb-more" :aria-label="'管理文档 ' + doc.title"><span aria-hidden="true">···</span></DropdownMenuTrigger>
              <DropdownMenuPortal to=".support-shell">
                <DropdownMenuContent class="kb-doc-menu" align="end" :side-offset="6" :collision-padding="10">
                  <DropdownMenuItem v-if="!doc.archived_at" as-child>
                    <RouterLink :to="library + '/' + doc.id + '/import'">导入新版本</RouterLink>
                  </DropdownMenuItem>
                  <DropdownMenuItem as-child>
                    <RouterLink :to="library + '/' + doc.id">版本记录</RouterLink>
                  </DropdownMenuItem>
                  <DropdownMenuItem v-if="!doc.archived_at" class="kb-menu-danger" @select="archiveTarget = doc">
                    下架文档
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenuPortal>
            </DropdownMenuRoot>
          </div>
        </nav>
        <footer v-if="pages > 1" class="kb-pager">
          <button :disabled="page <= 1" @click="page--; select()">上一页</button>{{ page }} / {{ pages }}
          <button :disabled="page >= pages" @click="page++; select()">下一页</button>
        </footer>
        <p v-if="!current" class="kb-note">没有匹配的文档 <button @click="scope = 'all'; term = ''; page = 1">清除筛选</button></p>
      </aside>
      <section v-if="current" :key="current.id" class="kb-preview">
        <button class="kb-back" @click="select()"><DeskIcon name="left" />文档目录</button>
        <div class="kb-controls">
          <span class="kb-state" :data-state="current.archived_at ? 'off' : current.active_version ? 'live' : 'draft'">
            {{ current.archived_at ? '已下架' : current.active_version ? '生效中 · v' + current.active_version : '待发布' }}
          </span>
          <RouterLink :to="library + '/' + current.id">版本记录<DeskIcon name="right" /></RouterLink>
        </div>
        <h2>{{ current.title }}</h2>
        <p class="kb-note">{{ audienceName(current.audience) }} · 创建于 {{ ticketTime(current.created_at).split(' ')[0] }}</p>
        <KnowledgeReader v-if="current.active_version" :id="String(current.id)" :version="String(current.active_version)" />
        <div v-else class="kb-unpublished">
          <p>{{ current.archived_at ? '此文档已停止检索，可在版本记录中查阅历史内容。' : '尚无生效版本。请在版本记录中选择草稿，核对切分结果后发布。' }}</p>
          <RouterLink class="kb-outline" :to="library + '/' + current.id">查看版本</RouterLink>
        </div>
      </section>
    </div>
    <KnowledgeArchiveDialog v-if="archiveTarget" :doc="archiveTarget" @close="archiveTarget = undefined" @archived="archived" />
  </article>
</template>
