<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../../api/client'
import DeskIcon from './DeskIcon.vue'
import './library.css'
import './library-tools.css'
import StaffSelect from './StaffSelect.vue'
import { audienceName, chunkLink, useRequest, type Audience, type Source } from './knowledge'
const strategyNames = { fts5: 'SQLite 全文检索', substring: 'SQLite 短词匹配', vector: 'Milvus 向量检索', hybrid: 'SQLite + Milvus 混合检索' }
interface Results {
  items: (Source & { snippet: string })[]; query: string; strategy: keyof typeof strategyNames
  vector_status: 'ready' | 'disabled' | 'unavailable' | 'skipped'
}
const query = ref('')
const audience = ref<Audience>('support_internal')
const mode = ref('hybrid')
const audienceOptions = [
  { value: 'support_internal', label: '全部客服可见资料' },
  { value: 'buyer_public', label: '仅买家公开资料' },
] as const
const modeOptions = [
  { value: 'hybrid', label: '混合检索' },
  { value: 'keyword', label: '全文检索' },
  { value: 'vector', label: '向量检索' },
]
const results = ref<Results>()
const lastScope = ref('')
const lastMode = ref('')
const { busy, error, run } = useRequest()
function search() {
  return run(async () => {
    results.value = undefined
    lastScope.value = audienceOptions.find(option => option.value === audience.value)?.label ?? ''
    lastMode.value = modeOptions.find(option => option.value === mode.value)?.label ?? ''
    results.value = await api<Results>('/support/knowledge/search', { query: query.value.trim(), audience: audience.value, mode: mode.value })
  })
}
</script>

<template>
  <article class="kb kb-history kb-search">
    <header class="kb-head">
      <h1>检索测试</h1>
      <RouterLink class="kb-outline" to="/manage/knowledge/documents"><DeskIcon name="documents" />知识文档</RouterLink>
    </header>
    <form @submit.prevent="search">
      <div class="kb-query">
        <label class="desk-search">
          <DeskIcon name="search" />
          <input v-model="query" type="search" aria-label="检索词" placeholder="输入问题或关键词，例如驿站代收" required minlength="2" maxlength="160">
        </label>
        <button class="kb-action" type="submit" :disabled="busy || query.trim().length < 2">{{ busy ? '检索中…' : '检索' }}</button>
      </div>
      <div class="kb-criteria">
        <StaffSelect v-model="audience" label="检索范围" :options="audienceOptions" />
        <StaffSelect v-model="mode" label="检索方式" :options="modeOptions" />
      </div>
    </form>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="busy" role="status">正在检索已发布的文档…</p>
    <section v-else-if="results">
      <h2>“{{ results.query }}” · {{ results.items.length }} 条结果</h2>
      <p class="kb-meta" role="status">{{ lastScope }} · {{ lastMode }} · 实际使用 {{ strategyNames[results.strategy] }}
        <span v-if="results.vector_status === 'disabled'">尚未启用向量检索</span>
        <span v-else-if="results.vector_status === 'unavailable'">向量检索暂不可用</span>
        <span v-else-if="results.vector_status === 'ready'">向量检索可用</span>
      </p>
      <p v-if="!results.items.length" class="kb-note">没有匹配片段。试试其他关键词，或检查文档是否已发布。</p>
      <ol class="kb-hits">
        <li v-for="(hit,index) in results.items" :key="hit.chunk_id">
          <small>{{ String(index + 1).padStart(2,'0') }}</small>
          <div>
            <RouterLink :to="chunkLink(hit)">{{ hit.title }}<DeskIcon name="right" /></RouterLink>
            <small>{{ audienceName(hit.audience) }} · v{{ hit.version }} · 片段 {{ hit.position }}</small>
            <p v-if="hit.section_path.length" class="kb-note">{{ hit.section_path.join(' / ') }}</p>
            <p class="kb-text"><template v-for="(part,i) in hit.snippet.split(results.query)" :key="i"><mark v-if="i">{{ results.query }}</mark>{{ part }}</template></p>
          </div>
        </li>
      </ol>
    </section>
    <p v-else class="kb-note">仅检索已发布的资料。切换到买家公开范围，可核对买家助手能引用的片段。</p>
  </article>
</template>
