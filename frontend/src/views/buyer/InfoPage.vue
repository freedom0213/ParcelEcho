<script setup lang="ts">
import { account } from '../../api/client'
import BuyerWorkspace from './BuyerWorkspace.vue'
defineProps<{ page: 'me' | 'about' }>()
</script>
<template>
  <BuyerWorkspace :title="page === 'me' ? '个人信息' : '关于件有回音'" :description="page === 'me' ? '查看当前登录的买家账号。' : '了解订单和物流数据的来源。'" width="compact">
    <dl v-if="page === 'me'" class="info-panel"><dt>买家</dt><dd>{{ account?.display_name }}</dd><dt>登录账号</dt><dd>{{ account?.username }}</dd></dl>
    <p v-else class="info-panel">ParcelEcho 使用本地模拟订单和物流记录。可在订单详情查看运输时间线，地图标记表示最近一次物流扫描的地点。</p>
  </BuyerWorkspace>
</template>

<style scoped>
.info-panel { margin:0; padding:18px; border:1px solid #dfe6f2; border-radius:14px; background:#fff; }
</style>
