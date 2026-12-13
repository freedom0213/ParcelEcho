<script setup lang="ts">
import DeskIcon from './DeskIcon.vue'
import { library } from './knowledge'
import './library.css'

defineProps<{ current: string; documentId?: string }>()
</script>

<template>
  <nav aria-label="文档层级" class="kb-path">
    <RouterLink :to="library">知识文档</RouterLink>
    <template v-if="documentId">
      <DeskIcon name="right" />
      <RouterLink :to="library + '/' + documentId">版本记录</RouterLink>
    </template>
    <DeskIcon name="right" /><span aria-current="page">{{ current }}</span>
  </nav>
</template>
