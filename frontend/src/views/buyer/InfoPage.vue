<script setup lang="ts">
import { account } from '../../api/client'
defineProps<{ page: 'me' | 'about' }>()
</script>
<template><div class="page">
  <template v-if="page === 'me'"><h1>我的</h1><dl class="panel"><dt>买家</dt><dd>{{ account?.display_name }}</dd><dt>登录账号</dt><dd>{{ account?.username }}</dd></dl></template>
  <template v-else><h1>关于件有回音</h1><p class="panel">ParcelEcho 使用本地模拟订单和物流记录。可在订单详情查看运输时间线，地图标记表示最近一次物流扫描的地点。</p></template>
</div></template>
