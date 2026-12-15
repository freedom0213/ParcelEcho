<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BuyerWorkspace from './BuyerWorkspace.vue'
import TicketCreateDialog from './TicketCreateDialog.vue'
const route = useRoute(), router = useRouter()
const order = computed(() => typeof route.query.order === 'string' ? route.query.order : undefined)
const parcel = computed(() => typeof route.query.parcel === 'string' && /^[1-9]\d*$/.test(route.query.parcel) ? Number(route.query.parcel) : undefined)
const back = computed(() => ({ path: '/buyer/tickets', query: { order: order.value } }))
</script>
<template>
  <BuyerWorkspace title="创建工单" description="关联订单、描述问题，确认后提交给客服。" eyebrow="售后服务" width="form">
    <template #before><RouterLink class="buyer-back buyer-text-link" :to="back">‹ 返回服务工单</RouterLink></template>
    <TicketCreateDialog embedded :order-number="order" :parcel-id="parcel" @close="router.push(back)" @created="ticket => router.replace('/buyer/tickets/' + ticket.id)" />
  </BuyerWorkspace>
</template>
