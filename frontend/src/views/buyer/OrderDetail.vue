<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, money, type TrackingView, type ParcelChoice } from '../../api/client'
import ShipmentMap from '../../components/ShipmentMap.vue'
import TrackingTimeline from '../../components/TrackingTimeline.vue'
import OrderTicketProgress from '../../components/OrderTicketProgress.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerProduct from './BuyerProduct.vue'
import BuyerIcon from './BuyerIcon.vue'
import { shipmentTone } from './shipmentStatus'

const props = defineProps<{ number: string }>()
const snapshot = ref<TrackingView | null>(null)
const order = computed(() => snapshot.value?.order)
const error = ref('')
const parcels = ref<ParcelChoice[]>([])
const parcelError = ref('')
async function loadParcels() {
  parcelError.value = ''
  try { parcels.value = await api<ParcelChoice[]>('/orders/' + encodeURIComponent(props.number) + '/parcels') }
  catch { parcelError.value = '暂时无法读取关联包裹' }
}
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
onMounted(() => { void refresh(); void loadParcels() })
onUnmounted(() => { active = false; window.clearTimeout(timer) })
</script>


<template>
  <BuyerWorkspace :title="order?.product || '订单详情'" :description="order ? order.number + ' · 下单于 ' + order.ordered_on : '查看商品、运单和配送记录。'" eyebrow="订单详情">
    <template #before><RouterLink class="buyer-back buyer-text-link" to="/buyer/orders">‹ 返回订单管理</RouterLink></template>
    <template #actions><RouterLink v-if="order" class="buyer-button primary" :to="{ path: '/buyer/tracking', query: { order: order.number } }">查看物流 <BuyerIcon name="arrow" /></RouterLink></template>
    <template v-if="snapshot && order">
      <p v-if="error" role="alert" class="buyer-state">更新失败，当前展示上次记录。系统将自动重试。</p>
      <div class="buyer-record-split">
        <section><h2>订单商品</h2><div class="buyer-product-detail"><BuyerProduct :product="order.product" /><div><b>{{ order.product }}</b><p>{{ order.specification }} · 数量 {{ order.quantity }}</p></div><strong>{{ money(order.total_cents) }}</strong></div>
          <h2 class="buyer-subheading">关联包裹</h2>
          <p v-if="parcelError" class="buyer-state" role="status">{{ parcelError }} <button class="buyer-button" @click="loadParcels">重试</button></p>
          <RouterLink v-for="parcel in parcels" :key="parcel.id" class="buyer-record-link" :to="{ path: '/buyer/tracking', query: { order: order.number, parcel: parcel.id } }">
            <BuyerIcon name="box"/><span><b>{{ parcel.tracking_number }}</b><small>{{ parcel.carrier }}</small></span><span class="buyer-status" :class="shipmentTone(parcel.status)">{{ parcel.status }}</span><BuyerIcon name="chevron"/>
          </RouterLink>
          <RouterLink v-if="!parcels.length && !parcelError && order.tracking_number" class="buyer-record-link" :to="{ path: '/buyer/tracking', query: { order: order.number } }"><BuyerIcon name="box"/><span>{{ order.tracking_number }}</span><span class="buyer-status" :class="shipmentTone(order.status)">{{ order.status }}</span></RouterLink>
        </section>
        <section class="buyer-record-side"><h2>订单信息</h2><dl><dt>订单编号</dt><dd>{{ order.number }}</dd><dt>下单日期</dt><dd>{{ order.ordered_on }}</dd><dt>实付金额</dt><dd>{{ money(order.total_cents) }}</dd><dt v-if="snapshot.delivery">收货地址</dt><dd v-if="snapshot.delivery">{{ snapshot.delivery.destination }}</dd></dl>
          <div class="buyer-record-actions"><RouterLink class="buyer-button" :to="{ path: '/buyer/assistant', query: { order: order.number } }"><BuyerIcon name="spark"/> 咨询此订单</RouterLink>
          <RouterLink class="buyer-button" :to="{ path: '/buyer/tickets/new', query: { order: order.number } }">申请售后</RouterLink></div>
        </section>
      </div>
      <details v-if="parcels.length <= 1" class="buyer-order-scans"><summary>查看订单物流记录</summary><div class="buyer-record-split"><ShipmentMap :events="snapshot.events" /><TrackingTimeline :events="snapshot.events" /></div></details>
      <div class="buyer-order-scans"><OrderTicketProgress :number="order.number" /></div>
    </template>
    <div v-else-if="error" role="alert" class="buyer-state">{{ error }}。请返回列表查看当前账号的订单。</div>
    <p v-else class="buyer-state">正在读取订单和物流…</p>
  </BuyerWorkspace>
</template>
