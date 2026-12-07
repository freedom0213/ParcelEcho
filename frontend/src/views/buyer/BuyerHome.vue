<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type Order, type TrackingView } from '../../api/client'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerIcon from './BuyerIcon.vue'
import ParcelOverviewMap from './ParcelOverviewMap.vue'
import { shipmentTone } from './shipmentStatus'

const route = useRoute()
const router = useRouter()
const question = ref('')
const orders = ref<Order[]>([])
const shipments = ref<TrackingView[]>([])
const selectedOrder = ref('')
const overviewMap = ref<InstanceType<typeof ParcelOverviewMap>>()
const loading = ref(true)
const error = ref('')
const partial = ref(false)
const prompts = ['我的包裹到哪了？', '显示签收，但我没收到', '驿站代收是什么意思？']

const current = computed(() => shipments.value.find(item => item.order.number === selectedOrder.value))
const counts = computed(() => {
  const statuses = shipments.value.map(({ order }) => order.status)
  return {
    transit: statuses.filter(status => shipmentTone(status) === 'blue').length,
    delivered: statuses.filter(status => status === '已签收').length,
    exception: statuses.filter(status => shipmentTone(status) === 'orange').length,
    pickup: statuses.filter(status => shipmentTone(status) === 'violet').length,
  }
})
const metrics = computed(() => [
  { label: '我的订单', value: orders.value.length, unit: '笔', note: '当前账号下的订单', icon: 'box', tone: 'violet' },
  { label: '运输中', value: counts.value.transit, unit: '件', note: '含揽收与派送阶段', icon: 'truck', tone: 'blue' },
  { label: '待取件', value: counts.value.pickup, unit: '件', note: '已代收待本人取件', icon: 'pin', tone: 'violet' },
  { label: '已签收', value: counts.value.delivered, unit: '件', note: '已有签收完成记录', icon: 'check', tone: 'green' },
  { label: '异常包裹', value: counts.value.exception, unit: '件', note: '按物流异常状态统计', icon: 'alert', tone: 'orange' },
])
const points = computed(() => shipments.value.flatMap(({ order, events }) => {
  const event = events[0]
  if (!event?.coordinates) return []
  return [{ id: order.number, label: order.product, location: event.location, coordinates: event.coordinates,
    tone: shipmentTone(order.status), status: order.status }]
}))

function selectQuickParcel(id: string) {
  selectedOrder.value = id
  overviewMap.value?.focusParcel(id)
}

function ask() {
  const message = question.value.trim()
  if (message) void router.push({ path: '/buyer/assistant', state: { parcelQuestion: message } })
}

function scrollToSection() {
  const hash = route.hash
  if (hash === '#parcel-overview' || hash === '#service-tickets') {
    void nextTick(() => document.getElementById(hash.slice(1))?.scrollIntoView())
  } else if (!hash) {
    window.scrollTo({ top: 0 })
  }
}

async function load() {
  loading.value = true
  error.value = ''
  partial.value = false
  try {
    const owned = await api<Order[]>('/orders')
    orders.value = owned
    const results = await Promise.allSettled(owned.map(order =>
      api<TrackingView>('/orders/' + encodeURIComponent(order.number) + '/tracking'),
    ))
    shipments.value = results.flatMap(result => result.status === 'fulfilled' ? [result.value] : [])
    partial.value = results.some(result => result.status === 'rejected')
    if (!shipments.value.some(item => item.order.number === selectedOrder.value)) {
      selectedOrder.value = shipments.value[0]?.order.number ?? ''
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '读取订单失败'
  } finally {
    loading.value = false
  }
}

watch(() => route.hash, scrollToSection)
onMounted(() => { scrollToSection(); void load() })
</script>

<template>
  <BuyerWorkspace title="首页" description="查看订单、包裹和物流服务概况。" width="wide">
    <template #actions>
      <RouterLink to="/buyer/orders" class="quiet-link"><BuyerIcon name="box" /> 我的订单 <BuyerIcon name="arrow" /></RouterLink>
    </template>
    <div class="buyer-home">
    <section class="ask-panel" aria-labelledby="ask-title">
      <div class="ask-header">
        <span class="ask-icon"><BuyerIcon name="spark" /></span>
        <div><h2 id="ask-title">问回音助手</h2><p>查物流进度、了解驿站代收，或核对签收记录。</p></div>
      </div>
      <form class="ask-form" @submit.prevent="ask">
        <input id="home-query" v-model="question" aria-label="向回音助手提问" maxlength="1200" placeholder="输入你想咨询的订单或物流问题">
        <button type="submit" :disabled="!question.trim()" aria-label="发送问题"><BuyerIcon name="send" /></button>
      </form>
      <div class="prompts">
        <span>试试问</span>
        <button v-for="prompt in prompts" :key="prompt" type="button" @click="question = prompt; ask()">{{ prompt }} <BuyerIcon name="arrow" /></button>
      </div>
    </section>

    <section class="metric-grid" aria-label="订单与包裹统计" :aria-busy="loading">
      <article v-for="metric in metrics" :key="metric.label" class="metric" :class="metric.tone">
        <div class="metric-top"><span class="metric-icon"><BuyerIcon :name="metric.icon" /></span><h2>{{ metric.label }}</h2></div>
        <div class="metric-amount"><strong>{{ loading || error ? '—' : metric.value }}</strong><span>{{ metric.unit }}</span></div>
        <p>{{ metric.note }}</p>
      </article>
    </section>

    <div v-if="error || partial" class="load-warning" role="status">
      <span>{{ error || '部分运单读取失败，包裹数量和地图仅统计已读取的记录。' }}</span>
      <button type="button" @click="load">重试</button>
    </div>

    <section id="parcel-overview" class="overview" aria-labelledby="overview-title" :aria-busy="loading">
      <header class="overview-heading">
        <div><h2 id="overview-title">物流总览</h2><p>查看包裹最近一次有记录的位置</p></div>
        <span class="map-tag"><BuyerIcon name="layers" /> 演示物流</span>
      </header>
      <div class="map-region">
        <ParcelOverviewMap ref="overviewMap" :points="points" :selected="selectedOrder" @select="selectedOrder = $event" />
        <aside class="map-summary map-floating-surface" aria-label="包裹概况">
          <div class="summary-title"><span class="summary-icon"><BuyerIcon name="pin" /></span><h3>包裹概况</h3></div>
          <p v-if="loading" class="map-status" role="status">正在读取运单…</p>
          <p v-else-if="!current" class="map-status">{{ error || (partial ? '暂未读取到运单。' : '当前账号暂无运单。') }}</p>
          <template v-else>
            <div class="summary-counts">
              <span><i class="blue"></i>运输中 <b>{{ counts.transit }}</b></span>
              <span><i class="violet"></i>待取件 <b>{{ counts.pickup }}</b></span>
              <span><i class="green"></i>已签收 <b>{{ counts.delivered }}</b></span>
              <span><i class="orange"></i>异常 <b>{{ counts.exception }}</b></span>
            </div>
            <div class="selected-parcel">
              <small>{{ current.order.tracking_number }}</small>
              <strong>{{ current.order.product }}</strong>
              <p>{{ current.order.status }}<template v-if="current.events[0]"> · {{ current.events[0].location }}</template></p>
              <small v-if="!current.events[0]?.coordinates">该包裹暂无可定位的扫描坐标</small>
            </div>
            <RouterLink :to="{ path: '/buyer/tracking', query: { order: current.order.number } }" class="detail-link">查看物流 <BuyerIcon name="arrow" /></RouterLink>
          </template>
        </aside>
      </div>
      <div v-if="shipments.length" class="parcels" aria-label="选择包裹">
        <button v-for="item in shipments" :key="item.order.number" type="button" :class="{ selected: selectedOrder === item.order.number }"
          :aria-pressed="selectedOrder === item.order.number" @click="selectQuickParcel(item.order.number)">
          <span class="parcel-icon" :class="shipmentTone(item.order.status)"><BuyerIcon name="box" /></span>
          <span class="parcel-text"><strong>{{ item.order.product }}</strong><small>{{ item.order.tracking_number }} · {{ item.order.status }}</small></span>
        </button>
      </div>
    </section>

    <section id="service-tickets" class="ticket-entry" aria-labelledby="ticket-title">
      <div>
        <h2 id="ticket-title">服务工单</h2>
        <p>从对应订单查看已有的人工核实进度。</p>
      </div>
      <RouterLink :to="{ path: '/buyer/tickets', query: { order: current?.order.number } }" class="quiet-link">查看人工核实工单 <BuyerIcon name="arrow" /></RouterLink>
    </section>
    </div>
  </BuyerWorkspace>
</template>

<style scoped>
.buyer-home { --ink:#162039; --sub:#4e5d76; --border:#e3e9f2; --blue:#284bdd; }
.ask-header p,.overview-heading p,.ticket-entry p { margin:0; color:var(--sub); font-size:13px; }
.quiet-link { display:inline-flex; align-items:center; gap:8px; padding:8px 12px; border:1px solid var(--border); border-radius:8px; background:white; color:#33425e; text-decoration:none; font-size:13px; font-weight:700; white-space:nowrap; }
.quiet-link:hover { color:var(--blue); border-color:#b0c0fc; }
.quiet-link svg,.map-tag svg { width:15px; }
.ask-panel { padding:16px 18px 14px; border:1px solid #dce5fc; border-radius:15px; background:#eef3ff; }
.ask-header { display:flex; align-items:center; gap:11px; }
.ask-icon { display:grid; place-items:center; flex:none; width:37px; height:37px; border-radius:10px; color:#fff; background:#3455df; }
.ask-icon svg { width:21px; }
.ask-header h2,.overview-heading h2 { font-size:19px; font-weight:800; line-height:1.25; }
.ask-header p { margin-top:3px; color:#435783; }
.ask-form { display:flex; align-items:center; gap:8px; margin:12px 0 9px; padding:4px 5px 4px 12px; border:1px solid #d4def4; border-radius:10px; background:white; }
.ask-form:focus-within { border-color:#6c85eb; outline:2px solid #d8e2ff; }
.ask-form input { min-width:0; padding:5px 0; margin:0; border:0; outline:0; font-size:14px; }
.ask-form input::placeholder { color:#5c6981; }
.ask-form button { display:grid; place-items:center; flex:none; width:32px; height:32px; padding:0; border:0; border-radius:7px; color:white; background:#2b4cdb; }
.ask-form button svg { width:16px; }
.ask-form button:disabled { background:#e8edff; color:#536bac; }
.ask-form button:not(:disabled):hover { background:#203eba; }
.prompts { display:flex; flex-wrap:wrap; align-items:center; gap:6px; color:#465b8b; font-size:12px; }
.prompts > span { margin-right:3px; }
.prompts button { display:inline-flex; align-items:center; gap:5px; padding:3px 8px; border:1px solid #dbe4fc; border-radius:6px; color:#354d83; background:#f9fbff; font-size:12px; }
.prompts button:hover { border-color:#a6bafb; color:var(--blue); }
.prompts svg { width:12px; }
.metric-grid { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:12px; margin:14px 0 22px; }
.metric { min-width:0; padding:12px 14px; border:1px solid var(--border); border-radius:12px; background:#fff; }
.violet { --tone:#6945bd; --tint:#f0eaff; }
.blue { --tone:#2e54d7; --tint:#eaf0ff; }
.green { --tone:#147653; --tint:#e5f6ee; }
.orange { --tone:#ac531c; --tint:#fff0e3; }
.neutral { --tone:#50607b; --tint:#edf0f6; }
.metric-top { display:flex; align-items:center; gap:8px; }
.metric-icon,.parcel-icon { display:grid; place-items:center; flex:none; width:30px; height:30px; border-radius:8px; color:var(--tone); background:var(--tint); }
.metric-icon svg,.parcel-icon svg { width:17px; }
.metric h2 { font-size:13px; font-weight:750; }
.metric-amount { display:flex; align-items:baseline; gap:5px; margin:3px 0 0; color:var(--ink); }
.metric-amount strong { font-size:29px; line-height:1.25; font-variant-numeric:tabular-nums; }
.metric-amount span,.metric p { color:var(--sub); font-size:12px; }
.metric p { margin:2px 0 0; }
.load-warning { display:flex; align-items:center; gap:12px; margin:-8px 0 10px; color:#854014; font-size:13px; }
.load-warning button { padding:3px 9px; color:#854014; }
.overview,.ticket-entry { scroll-margin-top:80px; }
.overview-heading { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:10px; }
.overview-heading p { margin-top:4px; }
.map-tag { display:inline-flex; align-items:center; gap:6px; padding:4px 8px; border:1px solid var(--border); border-radius:6px; background:white; color:var(--sub); font-size:12px; white-space:nowrap; }
.map-region { position:relative; display:grid; overflow:hidden; isolation:isolate; border:1px solid #dce6ec; border-radius:15px; background:#edf2f6; }
@media(min-width:821px) { .map-region { --edge-left:244px; } }
.map-summary { position:absolute; left:14px; top:14px; width:218px; padding:13px; border-radius:12px; }
.summary-title { display:flex; align-items:center; gap:7px; }
.summary-title h3 { margin:0; font-size:14px; }
.summary-icon { display:grid; place-items:center; width:25px; height:25px; color:var(--blue); background:#edf2ff; border-radius:7px; }
.summary-icon svg { width:15px; }
.summary-counts { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:5px 8px; margin:10px 0; }
.summary-counts span { display:grid; grid-template-columns:7px minmax(0,1fr) auto; align-items:center; gap:6px; color:var(--sub); font-size:12px; }
.summary-counts i { width:6px; height:6px; border-radius:50%; background:var(--tone); }
.summary-counts b { color:var(--ink); font-variant-numeric:tabular-nums; }
.selected-parcel { display:grid; gap:1px; padding:8px; border-radius:6px; background:rgb(228 237 250 / 42%); }
.selected-parcel strong { font-size:13px; overflow-wrap:anywhere; }
.selected-parcel small,.selected-parcel p,.map-status { margin:0; color:var(--sub); font-size:11px; overflow-wrap:anywhere; }
.map-status { margin-top:9px; }
.detail-link { display:flex; align-items:center; justify-content:space-between; margin-top:9px; padding:6px 8px; border-radius:7px; color:#fff; background:#2b4cdb; text-decoration:none; font-size:12px; font-weight:700; }
.detail-link:hover { background:#203eba; }
.detail-link svg { width:14px; }
.parcels { display:flex; gap:8px; margin-top:8px; overflow:auto; padding:2px; }
.parcels button { display:flex; flex:0 0 auto; align-items:center; gap:8px; padding:6px 10px 6px 6px; text-align:left; border:1px solid var(--border); border-radius:8px; color:var(--ink); background:#fff; }
.parcels button:hover,.parcels button.selected { border-color:#99aff7; background:#f1f5ff; }
.parcel-text { display:grid; gap:0; }
.parcel-text strong { font-size:12px; }
.parcel-text small { font-size:11px; color:var(--sub); }
.ticket-entry { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:14px 16px; margin-top:19px; border:1px solid var(--border); border-radius:12px; background:#fff; }
.ticket-entry h2 { font-size:15px; }
@media(max-width:820px) {
  .map-summary { position:relative; top:auto; left:auto; width:auto; margin:0 10px 10px; --map-glass-shadow:none; }
  .summary-counts { grid-template-columns:repeat(4,minmax(0,1fr)); gap:6px; }
}
@media(max-width:650px) {
  .buyer-home { padding-top:19px; }
  .metric-grid { grid-template-columns:repeat(3,minmax(0,1fr)); gap:7px; }
  .metric { padding:9px; }
  .metric p { display:none; }
  .ticket-entry { align-items:flex-start; flex-direction:column; }
}
</style>
