<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api, type Ticket } from '../../api/client'

const tickets = ref<Ticket[] | null>(null)
const error = ref('')
onMounted(async () => {
  try { tickets.value = await api<Ticket[]>('/support/tickets') }
  catch (e) { error.value = e instanceof Error ? e.message : '读取失败' }
})
</script>
<template><div class="page"><small class="muted">客服管理端</small><h1>工单管理</h1><section class="panel">
  <p v-if="error" role="alert">{{ error }}</p><p v-else-if="!tickets">正在加载…</p>
  <p v-else-if="!tickets.length">暂无工单</p>
  <ul v-else><li v-for="t in tickets" :key="t.id">{{ t.order_number }} · {{ t.status }}</li></ul>
</section></div></template>
