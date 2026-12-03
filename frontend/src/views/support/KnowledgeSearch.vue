<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { audienceName, chunkLink, useRequest, type Audience, type Source } from './knowledge'
interface Results { items: (Source & { snippet: string })[]; query: string; audience: Audience; strategy: string }
const query = ref('')
const audience = ref<Audience>('support_internal')
const results = ref<Results>()
const { busy, error, run } = useRequest()
function search() {
  return run(async () => {
    results.value = undefined
    results.value = await api<Results>('/support/knowledge/search', { query: query.value.trim(), audience: audience.value })
  })
}
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><div><h1>检索测试</h1><p>使用 SQLite 全文检索，按客服或买家的可见范围查找已发布片段。</p></div></header>
    <section class="support-card"><form class="resource-search" @submit.prevent="search">
      <label>检索词<input v-model="query" type="search" placeholder="例如：驿站代收" required minlength="2" maxlength="160"></label>
      <label>检索范围<select v-model="audience"><option value="support_internal">全部客服可见资料</option><option value="buyer_public">仅买家公开资料</option></select></label>
      <Button type="submit" :disabled="busy || query.trim().length < 2">{{ busy ? '正在检索…' : '检索' }}</Button>
    </form>
    <p v-if="error" class="support-message error" role="alert">{{ error }}</p>
    <template v-if="results"><h2 class="support-card-head">“{{ results.query }}” · {{ results.items.length }} 条结果</h2>
      <p v-if="!results.items.length" class="support-message">没有匹配片段。可以换一个关键词，或检查文档是否已发布。</p>
      <section v-for="hit in results.items" :key="hit.chunk_id" class="resource-entry">
        <small>{{ audienceName(hit.audience) }} · v{{ hit.version }} · 片段 {{ hit.position }}</small>
        <h3>{{ hit.title }}</h3><p v-if="hit.section_path.length" class="muted">{{ hit.section_path.join(' / ') }}</p>
        <p class="resource-text">{{ hit.snippet }}</p><Button :as="RouterLink" :to="chunkLink(hit)" variant="outline" size="xs">查看原文</Button>
      </section>
    </template></section>
  </article>
</template>
