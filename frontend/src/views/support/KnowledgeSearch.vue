<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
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
const { busy, error, run } = useRequest()
function search() {
  return run(async () => {
    results.value = undefined
    results.value = await api<Results>('/support/knowledge/search', { query: query.value.trim(), audience: audience.value, mode: mode.value })
  })
}
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><div><h1>检索测试</h1><p>比较同一问题在全文、向量和混合检索下的命中片段。</p></div></header>
    <section class="support-card"><form class="resource-search" @submit.prevent="search">
      <label>检索词<input v-model="query" type="search" placeholder="例如：驿站代收" required minlength="2" maxlength="160"></label>
      <StaffSelect v-model="audience" label="检索范围" :options="audienceOptions" />
      <StaffSelect v-model="mode" label="检索方式" :options="modeOptions" />
      <Button type="submit" :disabled="busy || query.trim().length < 2">{{ busy ? '正在检索…' : '检索' }}</Button>
    </form>
    <p v-if="error" class="support-message error" role="alert">{{ error }}</p>
    <template v-if="results"><h2 class="support-card-head">“{{ results.query }}” · {{ results.items.length }} 条结果</h2>
      <p class="support-message" role="status">
        {{ strategyNames[results.strategy] }}<template v-if="results.vector_status === 'disabled'"> · 尚未启用向量检索</template><template v-if="results.vector_status === 'unavailable'"> · 向量检索暂不可用</template>
      </p>
      <p v-if="!results.items.length" class="support-message">没有匹配片段。可以换一个问题，或检查文档是否已发布并建立索引。</p>
      <section v-for="hit in results.items" :key="hit.chunk_id" class="resource-entry">
        <small>{{ audienceName(hit.audience) }} · v{{ hit.version }} · 片段 {{ hit.position }}</small>
        <h3>{{ hit.title }}</h3><p v-if="hit.section_path.length" class="muted">{{ hit.section_path.join(' / ') }}</p>
        <p class="resource-text">{{ hit.snippet }}</p><Button :as="RouterLink" :to="chunkLink(hit)" variant="outline" size="xs">查看原文</Button>
      </section>
    </template></section>
  </article>
</template>
