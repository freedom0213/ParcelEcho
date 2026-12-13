<script setup lang="ts">
defineProps<{ status: string }>()
const colors: Record<string, string> = {
  待发货: 'var(--staff-muted)', 已揽收: '#35a5ae', 运输中: '#5586f6', 派送中: '#9675e5',
  待取件: '#e99c21', 已签收: '#13ae8b', 运输异常: '#ed643e', 各包裹状态不同: '#7885aa',
}
</script>

<template>
  <span v-if="colors[status]" class="shipping-dot" :data-shipping="status" aria-hidden="true" :style="{ background: colors[status] }" />
</template>

<style scoped>
.shipping-dot { display: inline-block; flex: none; width: 8px; height: 8px; border-radius: 50%; }
</style>
