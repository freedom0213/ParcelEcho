<script setup lang="ts">
import { useRoute } from 'vue-router'
import SupportOrderRecord from './SupportOrderRecord.vue'

defineProps<{ number: string }>()
const route = useRoute()
</script>

<template>
  <article class="support-page">
    <header class="support-page-head">
      <div>
        <RouterLink class="staff-return" :to="{ path: '/manage/orders', query: route.query }">← 返回订单列表</RouterLink>
        <h1>订单 {{ number }}</h1>
      </div>
    </header>
    <div class="support-card support-detail-card">
      <SupportOrderRecord :number="number" />
    </div>
  </article>
</template>
