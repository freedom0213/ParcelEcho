<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, ApiError, type Order, type ParcelChoice, type TrackingEvent, type TrackingView } from '../../api/client'
import TrackingTimeline from '../../components/TrackingTimeline.vue'
import BuyerIcon from './BuyerIcon.vue'
import BuyerProduct from './BuyerProduct.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'

import ParcelOverviewMap, { type ParcelPoint } from './ParcelOverviewMap.vue'
import { deliveryStages, shipmentTone } from './shipmentStatus'

const route = useRoute()

const orders = ref<Order[]>([])
const summaries = ref<Record<string, TrackingView>>({})
const orderParcels = ref<Record<string, ParcelChoice[]>>({})
const query = ref('')
const filter = ref('')
const loadingOrders = ref(true)
const listError = ref('')
const detailError = ref('')
const retry = ref(0)
const timelineOpen = ref(true)
const mapPanel = ref<InstanceType<typeof ParcelOverviewMap>>()
const timeline = ref<HTMLDivElement>()
const activeScan = ref<number>()
const selectedNode = ref('')

const requested = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const requestedParcel = computed(() => typeof route.query.parcel === 'string' ? route.query.parcel : '')
const selectionFiltered = computed(() => Boolean(requested.value && orders.value.some(order => order.number === requested.value)
  && (filter.value || query.value.trim()) && !filtered.value.some(row => row.order.number === requested.value
    && (!requestedParcel.value || String(row.parcelId) === requestedParcel.value))))
const selected = computed(() => (!selectionFiltered.value && requested.value) || filtered.value[0]?.order.number || '')
const ownedSelection = computed(() => orders.value.some(order => order.number === selected.value) ? selected.value : '')
const activeChoices = computed(() => orderParcels.value[ownedSelection.value] ?? [])
const selectedParcel = computed(() => requestedParcel.value && !selectionFiltered.value
  ? activeChoices.value.find(parcel => String(parcel.id) === requestedParcel.value)?.id
  : !requested.value || selectionFiltered.value ? filtered.value[0]?.parcelId
  : activeChoices.value.length === 1 ? activeChoices.value[0]?.id : undefined)
const keyFor = (number: string, id?: number) => number + ':' + (id ?? '')
const canLoadTracking = computed(() => Boolean(ownedSelection.value)
  && (selectedParcel.value != null || !requestedParcel.value && activeChoices.value.length === 0))
const current = computed(() => canLoadTracking.value ? summaries.value[keyFor(ownedSelection.value, selectedParcel.value)] : undefined)
const rows = computed(() => orders.value.flatMap<{ order: Order; parcelId?: number; trackingNumber: string; status: string }>(order => {
  const choices = orderParcels.value[order.number] ?? []
  return choices.length ? choices.map(parcel => ({
    order, parcelId: parcel.id, trackingNumber: parcel.tracking_number,
    status: summaries.value[keyFor(order.number, parcel.id)]?.order.status ?? parcel.status,
  })) : [{ order, parcelId: undefined, trackingNumber: '', status: order.status }]
}))
const statuses = computed(() => [...new Set(rows.value.map(row => row.status))])
const presets: Record<string, (status:string) => boolean> = {
  pending: status => !['已签收','已退回'].includes(status), transit: status => shipmentTone(status) === 'blue',
  pickup: status => shipmentTone(status) === 'violet', exception: status => shipmentTone(status) === 'orange',
}
const statusPreset = computed(() => typeof route.query.status === 'string' ? route.query.status : '')
watch(statusPreset, value => { filter.value = Object.hasOwn(presets,value) || value === '已签收' ? value : ''; query.value = '' }, { immediate:true })
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return rows.value.filter(row => (!filter.value || (Object.hasOwn(presets, filter.value) ? presets[filter.value]!(row.status) : row.status === filter.value)) &&
    [row.order.product, row.order.number, row.trackingNumber].some(value => value.toLowerCase().includes(term)))
})
const stages = computed(() => current.value?.delivery_mode === 'station'
  ? deliveryStages : deliveryStages.filter(value => value !== '待取件'))
const stage = computed(() => {
  if (!current.value) return -1
  const { order, events } = current.value
  const currentIndex = stages.value.findIndex(value => value === order.status)
  if (currentIndex >= 0) return currentIndex
  return Math.max(-1, ...events.map(event => stages.value.findIndex(value =>
    value === (event.status === '驿站代收' ? '待取件' : event.status))))
})
const scans = computed(() => [...(current.value?.events ?? [])].reverse().flatMap(event =>
  event.coordinates ? [{ ...event, coordinates: event.coordinates }] : []))
const latestScan = computed(() => scans.value[scans.value.length - 1])
const points = computed<ParcelPoint[]>(() => {
  const view = current.value
  if (!view) return []
  const latest = latestScan.value
  const destination = view.delivery?.destination_coordinates ?? (view.order.status === '已签收' ? latest?.coordinates : undefined)
  const reachedDestination = Boolean(destination && latest?.coordinates.join(',') === destination.join(','))
  const seen = new Set<string>()
  const scanned = [...scans.value].reverse().flatMap(event => {
    const key = event.coordinates.join(',')
    if (seen.has(key)) return []
    seen.add(key)
    const kind = event === latest ? 'latest' : event === scans.value[0] ? 'origin' : 'history'
    return [{ id: String(event.sequence), label: kind === 'latest' ? (reachedDestination ? '终点 · 最近扫描' : '最近扫描') : event.status,
      location: event.location, coordinates: event.coordinates, kind, terminal: kind === 'latest' && reachedDestination,
      tone: shipmentTone(event.status) } as ParcelPoint]
  }).reverse()
  const origin = scans.value[0]
  if (origin && origin === latest) {
    scanned.unshift({ id:'origin', label:'发货起点', location:origin.location,
      coordinates:origin.coordinates, kind:'origin', tone:'blue', offset:true })
  }
  const pending = view.remaining_nodes ?? []
  const future: ParcelPoint[] = pending.map((node, index) => ({ ...node, id:'future-' + index,
    label:index === pending.length - 1 ? '配送终点' : '计划节点',
    kind:index === pending.length - 1 ? 'destination' : 'future', tone:'blue' }))
  if (!pending.length && destination && !reachedDestination) {
    future.push({ id:'destination', label:'配送终点', location:view.delivery?.destination ?? latest?.location ?? '',
      coordinates:destination, kind:'destination', tone:'green' })
  }
  return [...scanned, ...future]
})
const trail = computed(() => scans.value.map(event => event.coordinates))
const remaining = computed(() => {
  const nodes = current.value?.remaining_nodes?.map(node => node.coordinates) ?? []
  return latestScan.value && nodes.length ? [latestScan.value.coordinates, ...nodes] : nodes
})

function selectScan(event: TrackingEvent) {
  activeScan.value = event.sequence
  selectedNode.value = points.value.find(point => point.id === String(event.sequence))?.id
    ?? points.value.find(point => point.coordinates.join(',') === event.coordinates?.join(','))?.id ?? ''
  if (event.coordinates) mapPanel.value?.focusNode(event.coordinates)
}

async function selectNode(id: string) {
  selectedNode.value = id
  const point = points.value.find(node => node.id === id)
  if (!point) return
  const event = scans.value.find(scan => String(scan.sequence) === id)
    ?? [...scans.value].reverse().find(scan => scan.coordinates.join(',') === point.coordinates.join(','))
  activeScan.value = event?.sequence
  if (!event) return
  timelineOpen.value = true
  await nextTick()
  const panel = timeline.value
  const entry = panel?.querySelector('[data-scan="' + event.sequence + '"]')
  if (panel && entry) {
    panel.scrollTop += entry.getBoundingClientRect().top - panel.getBoundingClientRect().top
  }
}

function fetchParcel(number: string, parcelId?: number) {
  return api<TrackingView>('/orders/' + encodeURIComponent(number) + '/tracking' + (parcelId ? '?parcel_id=' + parcelId : ''))
}

async function load() {
  loadingOrders.value = true
  listError.value = ''
  try {
    const loaded = await api<Order[]>('/orders')
    const parcelLists = await Promise.all(loaded.map(async order => [
      order.number, await api<ParcelChoice[]>('/orders/' + encodeURIComponent(order.number) + '/parcels'),
    ] as const))
    orderParcels.value = Object.fromEntries(parcelLists)
    orders.value = loaded
  } catch (cause) {
    listError.value = cause instanceof Error ? cause.message : '读取包裹失败'
  } finally {
    loadingOrders.value = false
  }
}

watch([ownedSelection, selectedParcel, canLoadTracking, retry], ([number, parcelId, allowed], _previous, onCleanup) => {
  detailError.value = ''
  let active = true
  let timer: number | undefined
  onCleanup(() => { active = false; window.clearTimeout(timer) })
  if (!number || !allowed) return
  const key = keyFor(number, parcelId)

  async function refresh() {
    let poll = true
    try {
      const result = await fetchParcel(number, parcelId)
      if (active) {
        summaries.value[key] = result
        detailError.value = ''
      }
    } catch (cause) {
      if (!active) return
      if (cause instanceof ApiError && [401, 403, 404].includes(cause.status)) {
        delete summaries.value[key]
        poll = false
      }
      detailError.value = cause instanceof Error ? cause.message : '读取物流失败'
    } finally {
      if (active && poll) timer = window.setTimeout(refresh, 2000)
    }
  }
  void refresh()
})
watch([ownedSelection, selectedParcel], () => { timelineOpen.value = true; activeScan.value = undefined; selectedNode.value = '' })
void load()
</script>

<template>
  <BuyerWorkspace title="物流追踪" description="查看包裹配送阶段、地图节点和扫描记录。" width="wide">
    <template #actions>
      <RouterLink to="/buyer/orders" class="buyer-button"><BuyerIcon name="receipt" /> 订单管理</RouterLink>
    </template>
    <div class="tracking-workspace">
      <section class="package-list" aria-labelledby="packages-title">
        <header><h2 id="packages-title">包裹列表 <small v-if="!loadingOrders && !listError">{{ filtered.length }} 件</small></h2><label class="buyer-search"><BuyerIcon name="search" /><input v-model="query" type="search" aria-label="搜索包裹" placeholder="商品名称或单号"></label></header>
        <div class="buyer-tabs" aria-label="按物流状态筛选">
          <button type="button" :aria-pressed="!filter" @click="filter = ''">全部</button>
          <button type="button" :aria-pressed="filter === 'pending'" @click="filter = 'pending'">待收货</button>
          <button type="button" :aria-pressed="filter === 'transit'" @click="filter = 'transit'">运输中</button>
          <button type="button" :aria-pressed="filter === 'pickup'" @click="filter = 'pickup'">待取件</button>
          <button type="button" :aria-pressed="filter === 'exception'" @click="filter = 'exception'">物流异常</button>
          <button v-if="statuses.includes('已签收')" type="button" :aria-pressed="filter === '已签收'" @click="filter = '已签收'">已签收</button>
        </div>
        <p v-if="loadingOrders && !orders.length" role="status">正在读取包裹…</p>
        <p v-else-if="listError" role="alert">{{ listError }} <button @click="load">重试</button></p>
        <p v-else-if="!orders.length">当前账号暂无包裹。</p>
        <p v-else-if="!filtered.length">没有符合条件的包裹。</p>
        <nav v-else class="package-nav" aria-label="选择包裹">
          <RouterLink v-for="row in filtered" :key="keyFor(row.order.number, row.parcelId)"
            v-slot="{ href, navigate }" :to="{ path: '/buyer/tracking', query: { order: row.order.number, parcel: row.parcelId, status: filter || undefined } }" custom>
            <a :href="href" :class="[shipmentTone(row.status), { active: selected === row.order.number && selectedParcel === row.parcelId }]"
              :aria-current="selected === row.order.number && selectedParcel === row.parcelId ? 'true' : undefined" @click="navigate">
              <BuyerProduct :product="row.order.product" />
              <span class="package-info"><strong>{{ row.order.product }}</strong><small>{{ row.trackingNumber || row.order.number }}</small><span class="buyer-status" :class="shipmentTone(row.status)">{{ row.status }}</span></span><BuyerIcon name="chevron" />
            </a>
          </RouterLink>
        </nav>
      </section>
      <div v-if="current" class="tracking-detail">
        <section class="shipment-info" aria-labelledby="shipment-heading">
          <div class="shipment-heading">
            <div><h2 id="shipment-heading">{{ current.order.product }}</h2><p>{{ current.order.carrier }} · {{ current.order.tracking_number }}</p></div>
            <RouterLink v-if="activeChoices.length <= 1" :to="{ path: '/buyer/assistant', query: { order: current.order.number } }" class="buyer-button">
              <BuyerIcon name="spark" /> 咨询这个包裹
            </RouterLink>
          </div>
          <ol class="stage-line" aria-label="运输阶段" :style="{ '--stage-count': stages.length }">
            <li v-for="(label, index) in stages" :key="label"
              :class="{ reached: index <= stage, latest: index === stage }" :aria-current="index === stage ? 'step' : undefined">
              <span class="stage-dot"><BuyerIcon v-if="index < stage" name="check" /></span><span>{{ label }}</span>
            </li>
          </ol>
          <p v-if="current.delivery" class="delivery-address">
            <strong>收货地址</strong> {{ current.delivery.destination }}
            <small v-if="current.delivery.destination_is_approximate">地图终点使用校区点位</small>
          </p>
        </section>
        <p v-if="detailError" class="detail-warning" role="status">更新失败，正在显示上一次的物流记录。</p>
        <section class="tracking-map-panel" aria-label="物流地图和扫描记录">
          <div class="tracking-map-body"><ParcelOverviewMap ref="mapPanel" tracking :points="points" :selected="selectedNode || String(latestScan?.sequence ?? '')"
            :trail="trail" :remaining="remaining" @select="selectNode" />
          <div class="scan-summary" :class="shipmentTone(current.order.status)">
            <span class="current-status">{{ current.order.status }}</span>
            <template v-if="current.events[0]">
              <strong>{{ current.events[0].location }}</strong>
              <small>最近扫描 · {{ current.events[0].occurred_at.slice(5,16).replace('T',' ') }}</small>
              <p v-if="current.order.status === '待取件'">快递已记录驿站代收，暂无本人取件记录。</p>
            </template>
            <p v-else>该运单暂无扫描记录。</p>
          </div>
          </div><div class="timeline-panel">
            <button type="button" :aria-expanded="timelineOpen" aria-controls="shipment-scans" @click="timelineOpen = !timelineOpen">
              物流时间线 <span>{{ current.events.length }} 条</span><BuyerIcon name="down" />
            </button>
            <div v-show="timelineOpen" id="shipment-scans" ref="timeline" class="timeline-scroll">
              <TrackingTimeline :events="current.events" interactive :selected="activeScan" @select="selectScan" />
            </div>
          </div>
        </section>
        <div class="ticket-actions">
          <RouterLink :to="{ path: '/buyer/tickets/new', query: { order: current.order.number, parcel: selectedParcel } }" class="buyer-button"><BuyerIcon name="ticket" /> 创建工单</RouterLink>
          <RouterLink :to="{ path: '/buyer/tickets', query: { order: current.order.number } }" class="buyer-button">
            <BuyerIcon name="ticket" /> 查看人工核实工单 <BuyerIcon name="arrow" />
          </RouterLink>
        </div>
      </div>

      <div v-else class="tracking-state" role="status">
        <p v-if="listError">包裹列表暂不可用。</p>
        <p v-else-if="detailError">{{ detailError }} <button @click="retry++">重试</button></p>
        <p v-else-if="!loadingOrders && ownedSelection && !canLoadTracking">请从上方选择要查看的运单。</p>
        <p v-else-if="loadingOrders || ownedSelection">正在读取物流…</p>
        <p v-else-if="requested">当前账号无法查看这个包裹，请从上方选择。</p>
        <p v-else>有可追踪的包裹后，会在这里显示物流节点。</p>
      </div>
    </div>
  </BuyerWorkspace>

</template>
