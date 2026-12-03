<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, money, type TrackingView } from '../../api/client'
import ShipmentMap from '../../components/ShipmentMap.vue'
import TrackingTimeline from '../../components/TrackingTimeline.vue'
import OrderTicketProgress from '../../components/OrderTicketProgress.vue'

const props = defineProps<{ number: string }>()
const snapshot = ref<TrackingView | null>(null)
const order = computed(() => snapshot.value?.order)
const error = ref('')
let timer: number | undefined
let active = true

/** 一次响应整体替换时间线和地图，前次请求完成后才安排下一次。 */
async function refresh() {
  let retry = true
  try {
    const next = await api<TrackingView>('/orders/' + encodeURIComponent(props.number) + '/tracking')
    if (active) {
      snapshot.value = next
      error.value = ''
    }
  } catch (e) {
    if (!active) return
    if (e instanceof ApiError && [401, 403, 404].includes(e.status)) {
      snapshot.value = null
      retry = false
    }
    error.value = e instanceof Error ? e.message : '读取物流失败'
  } finally {
    if (active && retry) timer = window.setTimeout(refresh, 2000)
  }
}
onMounted(refresh)
onUnmounted(() => { active = false; window.clearTimeout(timer) })
</script>

<template><div class="page shipment">
  <RouterLink to="/buyer/orders">← 我的订单</RouterLink>
  <template v-if="snapshot && order">
    <header class="shipment-head">
      <div><small>模拟订单 · {{ order.number }}</small><h1>{{ order.product }}</h1></div>
      <span class="status">{{ order.status }}</span>
    </header>
    <div class="summary"><div><small>承运方</small><b>{{ order.carrier }}</b></div>
      <div><small>运单号</small><b>{{ order.tracking_number }}</b></div>
      <div><small>下单日期</small><b>{{ order.ordered_on }}</b></div>
    </div>
    <RouterLink class="ask-order" :to="{ path: '/buyer/assistant', query: { order: order.number } }">问问这笔订单 →</RouterLink>
    <p v-if="error" role="alert" class="error">更新失败，当前展示上次记录。系统将自动重试。</p>
    <div class="tracking-grid">
      <TrackingTimeline :events="snapshot.events" />
      <ShipmentMap :events="snapshot.events" />
    </div>
    <details class="panel"><summary>商品与订单详情</summary>
      <dl><dt>订单编号</dt><dd>{{ order.number }}</dd><dt>商品规格</dt><dd>{{ order.specification }}</dd>
        <dt>数量</dt><dd>{{ order.quantity }}</dd><dt>实付金额</dt><dd>{{ money(order.total_cents) }}</dd></dl>
    </details>
    <OrderTicketProgress :number="order.number" />
  </template>
  <div v-else-if="error" role="alert" class="panel"><h2>{{ error }}</h2><p>请返回列表查看当前账号的订单。</p></div>
  <p v-else>正在读取订单和物流…</p>
</div></template>

<style scoped>
.shipment { max-width:1240px; padding:clamp(20px,4vw,52px); }
.shipment-head { display:flex; align-items:center; justify-content:space-between; gap:16px; margin:24px 0 18px; }
h1 { margin:4px 0 0; }.summary { display:flex; flex-wrap:wrap; gap:16px 42px; border-block:1px solid var(--line); padding:14px 0; }
.summary small,.summary b { display:block; }.summary b { font-size:15px; }
.tracking-grid { margin-top:24px; display:grid; grid-template-columns:minmax(0,1.12fr) minmax(0,1fr); gap:clamp(18px,3vw,38px); }
summary { color:var(--green); font-weight:600; cursor:pointer; }
.ask-order { display:inline-block; margin-top:12px; font-weight:600; }
@media(max-width:840px) { .tracking-grid { grid-template-columns:1fr; } }
</style>
