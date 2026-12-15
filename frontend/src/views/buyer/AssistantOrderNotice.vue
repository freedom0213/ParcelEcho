<script setup lang="ts">
import { computed } from 'vue'
import { orderMismatch, type AssistantReply } from '../../api/assistantBusiness'
import BuyerIcon from './BuyerIcon.vue'

const props = defineProps<{ reply: AssistantReply }>()
const mismatch = computed(() => orderMismatch(props.reply))
</script>

<template>
  <aside v-if="mismatch" class="order-notice" aria-label="订单关联提醒">
    <BuyerIcon name="alert" />
    <div>
      <strong>订单关联提醒</strong>
      <p><b>默认关联</b> {{ mismatch.linked.product }} · {{ mismatch.linked.number }}</p>
      <p><b>本轮查询</b> {{ mismatch.queried.map(order => [order.product, order.number].filter(Boolean).join(' · ')).join('、') }}</p>
      <small v-if="mismatch.includesDefault">本轮同时查询了默认订单和其他订单。可从下方卡片分别查看。</small>
      <small v-else>默认订单未包含在本轮查询中。若想查默认订单，可直接询问「查默认关联订单」。</small>
    </div>
  </aside>
</template>

<style scoped>
.order-notice { display:flex; align-items:flex-start; gap:8px; margin:10px 0 6px; padding:9px 11px; border:1px solid var(--edge); border-radius:10px; background:var(--soft); color:var(--subtle); font-size:12px; overflow-wrap:anywhere; }
.order-notice svg { width:17px; flex:none; margin-top:2px; }
.order-notice p { margin:3px 0; }
.order-notice b { margin-right:4px; }
.order-notice small { color:var(--orange); }
</style>
