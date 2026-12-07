<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { library } from './knowledge'

defineProps<{ current: string; documentId?: string }>()
</script>

<template>
  <nav aria-label="文档层级" class="knowledge-breadcrumbs">
    <ol>
      <li><RouterLink :to="library">知识文档</RouterLink></li>
      <li v-if="documentId"><RouterLink :to="library + '/' + documentId">版本与切分</RouterLink></li>
      <li><span aria-current="page">{{ current }}</span></li>
    </ol>
  </nav>
</template>

<style scoped>
.knowledge-breadcrumbs { display: block; margin-bottom: 12px; }
.knowledge-breadcrumbs ol { display: flex; flex-wrap: wrap; align-items: center; gap: 4px; list-style: none; margin: 0; padding: 0; }
.knowledge-breadcrumbs li { display: flex; align-items: center; gap: 6px; font-size: 13px; color: #475467; }
.knowledge-breadcrumbs li + li::before { content: ''; width: 5px; height: 5px; margin-inline: 3px; border: solid #98a2b3; border-width: 1px 1px 0 0; transform: rotate(45deg); }
.knowledge-breadcrumbs a { padding: 4px 9px; border: 1px solid var(--line); border-radius: 6px; background: white; color: #344054; }
.knowledge-breadcrumbs a:hover { background: var(--support-brand-light); }
</style>
