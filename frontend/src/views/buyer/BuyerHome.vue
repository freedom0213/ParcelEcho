<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { api, type Order, type ParcelChoice, type TrackingView } from '../../api/client'
import BuyerWorkspace from './BuyerWorkspace.vue'
import BuyerIcon from './BuyerIcon.vue'
import BuyerProduct from './BuyerProduct.vue'
import ParcelOverviewMap from './ParcelOverviewMap.vue'
import { shipmentTone } from './shipmentStatus'

const route = useRoute(), router = useRouter()
const question = ref('')
const orders = ref<Order[]>([])
const shipments = ref<{ key: string; parcel?: number; view: TrackingView }[]>([])
const selected = ref('')
const overviewMap = ref<InstanceType<typeof ParcelOverviewMap>>()
const loading = ref(true), partial = ref(false)
const error = ref('')
const tone = (status: string) => shipmentTone(status) === 'violet' ? 'pickup' : shipmentTone(status)
const current = computed(() => shipments.value.find(item => item.key === selected.value))
const metrics = computed(() => {
  const statuses = shipments.value.map(({ view }) => view.order.status)
  const count = (type: string) => statuses.filter(s => tone(s) === type).length
  return [
    { label: '待收货', value: statuses.filter(s => !['已签收','已退回'].includes(s)).length, icon: 'box', color: 'neutral', status: 'pending' },
    { label: '运输中', value: count('blue'), icon: 'truck', color: 'blue', status: 'transit' },
    { label: '待取件', value: count('pickup'), icon: 'pin', color: 'pickup', status: 'pickup' },
    { label: '物流异常', value: count('orange'), icon: 'alert', color: 'orange', status: 'exception' },
  ]
})
const points = computed(() => shipments.value.flatMap(({ key, view }) => {
  const event = view.events[0]
  return event?.coordinates ? [{ id: key, label: view.order.product, location: event.location, coordinates: event.coordinates,
    tone: shipmentTone(view.order.status), status: view.order.status }] : []
}))
const recent = computed(() => [...orders.value].sort((a,b) => b.ordered_on.localeCompare(a.ordered_on)).slice(0,4))
const updates = computed(() => shipments.value.flatMap(s => s.view.events[0] ? [{ shipment: s, event: s.view.events[0] }] : [])
  .sort((a,b) => b.event.occurred_at.localeCompare(a.event.occurred_at)).slice(0,4))
function track(number?: string, parcel?: number): RouteLocationRaw {
  return { path: '/buyer/tracking', query: { order: number, parcel } }
}
function selectParcel(id: string) {
  selected.value = id
  overviewMap.value?.focusParcel(id)
}
async function ask() {
  const message = question.value.trim()
  if (!message) return
  const failure = await router.push({ path: '/buyer/assistant', state: { parcelQuestion: message } })
  if (!failure) question.value = ''
}
function scrollToSection() {
  if (['#parcel-overview','#service-tickets'].includes(route.hash)) {
    void nextTick(() => document.getElementById(route.hash.slice(1))?.scrollIntoView())
  }
}
async function load() {
  loading.value = true
  error.value = ''
  partial.value = false
  try {
    orders.value = await api<Order[]>('/orders')
    const groups = await Promise.allSettled(orders.value.map(async order => {
      const prefix = '/orders/' + encodeURIComponent(order.number)
      const choices = await api<ParcelChoice[]>(prefix + '/parcels')
      const ids = choices.length ? choices.map(p => p.id) : [undefined]
      return Promise.allSettled(ids.map(async parcel => ({
        key: order.number + ':' + (parcel ?? ''), parcel,
        view: await api<TrackingView>(prefix + '/tracking' + (parcel ? '?parcel_id=' + parcel : '')),
      })))
    }))
    shipments.value = groups.flatMap(group => group.status === 'fulfilled' ? group.value.flatMap(s => s.status === 'fulfilled' ? [s.value] : []) : [])
    partial.value = groups.some(group => group.status === 'rejected' || group.value.some(s => s.status === 'rejected'))
    if (!shipments.value.some(s => s.key === selected.value)) selected.value = shipments.value[0]?.key ?? ''
  } catch (cause) { error.value = cause instanceof Error ? cause.message : '读取订单失败' }
  finally { loading.value = false }
}
watch(() => route.hash, scrollToSection)
onMounted(() => { scrollToSection(); void load() })
</script>

<template>
  <BuyerWorkspace title="我的包裹" description="从发货到收件，查看每一件包裹的进展。" width="wide" eyebrow="包裹总览">
    <template #actions>
      <form class="buyer-quick-ask" @submit.prevent="ask">
        <label for="home-query"><BuyerIcon name="spark" /> 问回音助手</label>
        <div><input id="home-query" v-model="question" maxlength="1200" placeholder="例如：驿站显示代收，我该去哪里取？"><button type="submit" class="buyer-button primary" :disabled="!question.trim()">发送 <BuyerIcon name="arrow" /></button></div>
      </form>
    </template>

    <section class="home-metrics" aria-label="包裹统计" :aria-busy="loading">
      <RouterLink v-for="metric in metrics" :key="metric.status" :class="metric.color" :to="{ path: '/buyer/tracking', query: { status: metric.status } }">
        <span><BuyerIcon :name="metric.icon" /> {{ metric.label }}</span>
        <b>{{ loading || error ? '—' : metric.value }} <small>件</small></b><BuyerIcon name="arrow" class="metric-arrow" />
      </RouterLink>
    </section>
    <p v-if="error || partial" class="buyer-state" role="status">{{ error || '部分运单读取失败，以下只显示已读取的记录。' }} <button class="buyer-button" @click="load">重试</button></p>

    <section id="parcel-overview" class="home-overview" aria-labelledby="overview-title" :aria-busy="loading">
      <header class="buyer-section-head"><div><p class="buyer-eyebrow">位置与路线</p><h2 id="overview-title">包裹在哪里</h2></div><RouterLink class="buyer-text-link" to="/buyer/tracking">全部包裹 <BuyerIcon name="arrow" /></RouterLink></header>
      <div class="home-map-grid">
        <ParcelOverviewMap ref="overviewMap" :points="points" :selected="selected" @select="selected = $event" />
        <section class="home-parcel-focus" aria-label="当前包裹">
          <p class="buyer-eyebrow">当前关注</p>
          <p v-if="loading" role="status">正在读取运单…</p>
          <p v-else-if="!current">{{ partial ? '暂未读取到运单。' : '当前账号暂无运单。' }}</p>
          <template v-else>
            <div class="home-focus-product"><BuyerProduct :product="current.view.order.product" /><div><h3>{{ current.view.order.product }}</h3><small>{{ current.view.order.carrier }} · {{ current.view.order.tracking_number }}</small></div></div>
            <strong class="focus-status buyer-status" :class="tone(current.view.order.status)">{{ current.view.order.status }}</strong>
            <p>{{ current.view.events[0]?.location || '暂无物流节点' }}</p>
            <small v-if="current.view.events[0]">{{ current.view.events[0].description }}</small>
            <RouterLink :to="track(current.view.order.number,current.parcel)" class="buyer-button primary">查看物流详情 <BuyerIcon name="arrow" /></RouterLink>
          </template>
        </section>
      </div>
      <div v-if="shipments.some(s => !s.view.events[0]?.coordinates)" class="home-map-missing">
        <small>暂无定位坐标的包裹</small>
        <button v-for="item in shipments.filter(s => !s.view.events[0]?.coordinates)" :key="item.key" type="button" class="buyer-button" :aria-pressed="item.key === selected" @click="selectParcel(item.key)">{{ item.view.order.product }} · {{ item.view.order.tracking_number }}</button>
      </div>
    </section>

    <div class="home-recent">
      <section><header class="buyer-section-head"><h2>最近订单</h2><RouterLink class="buyer-text-link" to="/buyer/orders">查看全部 <BuyerIcon name="arrow" /></RouterLink></header>
        <RouterLink v-for="item in recent" :key="item.number" class="buyer-feed-row" :to="'/buyer/orders/' + encodeURIComponent(item.number)">
          <BuyerProduct :product="item.product" /><span><b>{{ item.product }}</b><small>{{ item.number }} · {{ item.ordered_on }}</small></span><span :class="tone(item.status)" class="buyer-status">{{ item.status }}</span><BuyerIcon name="chevron" />
        </RouterLink><p v-if="!loading && !recent.length" class="buyer-state">暂无订单。</p>
      </section>
      <section><header class="buyer-section-head"><h2>物流动态</h2><RouterLink class="buyer-text-link" to="/buyer/messages">更多消息 <BuyerIcon name="arrow" /></RouterLink></header>
        <RouterLink v-for="{ shipment, event } in updates" :key="shipment.key" class="buyer-feed-row" :to="track(shipment.view.order.number,shipment.parcel)">
          <span class="feed-dot" :class="tone(event.status)"></span><span><b>{{ event.description || event.location }}</b><small>{{ event.occurred_at.slice(5,16).replace('T',' ') }} · {{ shipment.view.order.number }}</small></span><BuyerIcon name="chevron" />
        </RouterLink><p v-if="!loading && !updates.length" class="buyer-state">暂无物流动态。</p>
      </section>
    </div>
    <section id="service-tickets" class="home-service"><span>包裹异常或未收到？</span><RouterLink class="buyer-text-link" :to="{ path: '/buyer/tickets', query: { order: current?.view.order.number } }">查看服务工单 <BuyerIcon name="arrow" /></RouterLink></section>
  </BuyerWorkspace>
</template>
