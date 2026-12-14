<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, ApiError, type Order, type ParcelChoice, type TrackingEvent, type TrackingView } from '../../api/client'
import TrackingTimeline from '../../components/TrackingTimeline.vue'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import TicketCreateDialog from './TicketCreateDialog.vue'
import ParcelOverviewMap, { type ParcelPoint } from './ParcelOverviewMap.vue'
import { deliveryStages, shipmentTone } from './shipmentStatus'

const route = useRoute()
const ticketOrder = ref('')
const orders = ref<Order[]>([])
const summaries = ref<Record<string, TrackingView>>({})
const orderParcels = ref<Record<string, ParcelChoice[]>>({})
const query = ref('')
const filter = ref('')
const loadingOrders = ref(true)
const listError = ref('')
const detailError = ref('')
const retry = ref(0)
const timelineOpen = ref(false)
const mapPanel = ref<InstanceType<typeof ParcelOverviewMap>>()
const timeline = ref<HTMLDivElement>()
const activeScan = ref<number>()
const selectedNode = ref('')

const requested = computed(() => typeof route.query.order === 'string' ? route.query.order : '')
const requestedParcel = computed(() => typeof route.query.parcel === 'string' ? route.query.parcel : '')
const selected = computed(() => requested.value || orders.value[0]?.number || '')
const ownedSelection = computed(() => orders.value.some(order => order.number === selected.value) ? selected.value : '')
const activeChoices = computed(() => orderParcels.value[ownedSelection.value] ?? [])
const selectedParcel = computed(() => requestedParcel.value
  ? activeChoices.value.find(parcel => String(parcel.id) === requestedParcel.value)?.id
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
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return rows.value.filter(row => (!filter.value || row.status === filter.value) &&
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
watch([ownedSelection, selectedParcel], () => { timelineOpen.value = false; activeScan.value = undefined; selectedNode.value = '' })
void load()
</script>

<template>
  <BuyerWorkspace title="物流追踪" description="查看包裹配送阶段、地图节点和扫描记录。" width="wide">
    <template #actions>
      <RouterLink to="/buyer/orders" class="orders-link"><BuyerIcon name="box" /> 我的订单</RouterLink>
    </template>
    <div class="tracking-workspace">
      <aside class="package-list" aria-labelledby="packages-title">
        <header><h2 id="packages-title">我的包裹</h2><small v-if="!loadingOrders && !listError">{{ rows.length }} 件</small></header>
        <input v-model="query" type="search" aria-label="搜索包裹" placeholder="商品名称或单号">
        <select v-model="filter" aria-label="按物流状态筛选">
          <option value="">全部状态</option>
          <option v-for="status in statuses" :key="status">{{ status }}</option>
        </select>
        <p v-if="loadingOrders && !orders.length" role="status">正在读取包裹…</p>
        <p v-else-if="listError" role="alert">{{ listError }} <button @click="load">重试</button></p>
        <p v-else-if="!orders.length">当前账号暂无包裹。</p>
        <p v-else-if="!filtered.length">没有符合条件的包裹。</p>
        <nav v-else class="package-nav" aria-label="选择包裹">
          <RouterLink v-for="row in filtered" :key="keyFor(row.order.number, row.parcelId)"
            v-slot="{ href, navigate }" :to="{ path: '/buyer/tracking', query: { order: row.order.number, parcel: row.parcelId } }" custom>
            <a :href="href" :class="[shipmentTone(row.status), { active: selected === row.order.number && selectedParcel === row.parcelId }]"
              :aria-current="selected === row.order.number && selectedParcel === row.parcelId ? 'true' : undefined" @click="navigate">
              <span class="package-icon"><BuyerIcon name="box" /></span>
              <span class="package-info"><strong>{{ row.order.product }}</strong><small>{{ row.trackingNumber || row.order.number }}</small><span>{{ row.status }}</span></span>
            </a>
          </RouterLink>
        </nav>
      </aside>
      <div v-if="current" class="tracking-detail">
        <section class="shipment-info" aria-labelledby="shipment-heading">
          <div class="shipment-heading">
            <div><h2 id="shipment-heading">{{ current.order.product }}</h2><p>{{ current.order.carrier }} · {{ current.order.tracking_number }}</p></div>
            <RouterLink v-if="activeChoices.length <= 1" :to="{ path: '/buyer/assistant', query: { order: current.order.number } }" class="consult-link">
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
          <ParcelOverviewMap ref="mapPanel" tracking :points="points" :selected="selectedNode || String(latestScan?.sequence ?? '')"
            :trail="trail" :remaining="remaining" @select="selectNode" />
          <div class="scan-summary map-floating-surface" :class="shipmentTone(current.order.status)">
            <span class="current-status">{{ current.order.status }}</span>
            <template v-if="current.events[0]">
              <strong>{{ current.events[0].location }}</strong>
              <small>最近扫描 · {{ current.events[0].occurred_at.slice(5,16).replace('T',' ') }}</small>
              <p v-if="current.order.status === '待取件'">快递已记录驿站代收，暂无本人取件记录。</p>
            </template>
            <p v-else>该运单暂无扫描记录。</p>
          </div>
          <div class="timeline-panel map-floating-surface">
            <button type="button" :aria-expanded="timelineOpen" aria-controls="shipment-scans" @click="timelineOpen = !timelineOpen">
              物流时间线 <span>{{ current.events.length }} 条</span><BuyerIcon name="down" />
            </button>
            <div v-show="timelineOpen" id="shipment-scans" ref="timeline" class="timeline-scroll">
              <TrackingTimeline :events="current.events" interactive :selected="activeScan" @select="selectScan" />
            </div>
          </div>
        </section>
        <div class="ticket-actions">
          <button type="button" class="ticket-link" @click="ticketOrder = current.order.number"><BuyerIcon name="ticket" /> 创建工单</button>
          <RouterLink :to="{ path: '/buyer/tickets', query: { order: current.order.number } }" class="ticket-link">
            <BuyerIcon name="ticket" /> 查看人工核实工单 <BuyerIcon name="arrow" />
          </RouterLink>
        </div>
      </div>

      <div v-else class="tracking-state" role="status">
        <p v-if="listError">包裹列表暂不可用。</p>
        <p v-else-if="detailError">{{ detailError }} <button @click="retry++">重试</button></p>
        <p v-else-if="!loadingOrders && ownedSelection && !canLoadTracking">请从左侧选择要查看的运单。</p>
        <p v-else-if="loadingOrders || ownedSelection">正在读取物流…</p>
        <p v-else-if="requested">当前账号无法查看这个包裹，请从左侧选择。</p>
        <p v-else>有可追踪的包裹后，会在这里显示物流节点。</p>
      </div>
    </div>
  </BuyerWorkspace>
  <TicketCreateDialog v-if="ticketOrder" :order-number="ticketOrder" :parcel-id="selectedParcel" @close="ticketOrder = ''" />
</template>

<style scoped>
.tracking-workspace,.package-list { --text:#162039; --sub:#52607a; --line:#e2e8f1; --blue:#284bdd; color:var(--text); }
.shipment-heading { display:flex; align-items:center; justify-content:space-between; gap:12px; }
.shipment-heading p { margin:0; color:var(--sub); font-size:13px; }
.orders-link,.consult-link,.ticket-link { display:inline-flex; align-items:center; gap:6px; padding:6px 9px; border:1px solid var(--line); border-radius:8px; background:#fff; color:var(--sub); text-decoration:none; font-size:12px; white-space:nowrap; }
.orders-link svg,.consult-link svg,.ticket-link svg { width:15px; }
.consult-link { color:#6945bd; background:#f4efff; border-color:#e8ddfd; font-weight:700; }
.orders-link:hover,.consult-link:hover,.ticket-link:hover { color:var(--blue); border-color:#aebdf8; }
.tracking-workspace { display:grid; grid-template-columns:minmax(170px,220px) minmax(0,1fr); gap:12px; align-items:start; }
.package-list,.shipment-info,.tracking-state { min-width:0; padding:14px; border:1px solid var(--line); border-radius:13px; background:#fff; }
.package-list { position:sticky; top:80px; max-height:calc(100dvh - 96px); overflow:auto; }
@container(max-width:760px) {
  .tracking-workspace { grid-template-columns:minmax(0,1fr); }
  .package-list { position:static; max-height:245px; }
}
.package-list header { display:flex; align-items:center; justify-content:space-between; gap:6px; }
.package-list h2 { font-size:15px; }
.package-list small,.package-list p { color:var(--sub); font-size:12px; }
.package-list input,.package-list select { width:100%; margin:8px 0 0; padding:7px 8px; border:1px solid var(--line); border-radius:7px; background:white; color:var(--text); font:inherit; font-size:12px; }
.package-list input::placeholder { color:var(--sub); }
.package-nav { display:grid; gap:6px; margin-top:10px; }
.tracking-workspace { --tone:#53627c; --tint:#edf1f7; }
.blue { --tone:#2e54d7; --tint:#eaf0ff; }
.green { --tone:#147653; --tint:#e5f6ee; }
.violet { --tone:#6945bd; --tint:#f0eaff; }
.orange { --tone:#ac531c; --tint:#fff0e3; }
.package-nav a { display:flex; gap:8px; align-items:flex-start; padding:8px; border:1px solid var(--line); border-radius:8px; color:var(--text); background:white; text-decoration:none; }
.package-nav a:hover,.package-nav a.active { border-color:#a2b4f4; background:#f0f4ff; }
.package-icon { display:grid; place-items:center; flex:none; width:32px; height:32px; border-radius:7px; color:var(--tone); background:var(--tint); }
.package-icon svg { width:17px; }
.package-info { display:grid; gap:2px; min-width:0; }
.package-info strong { font-size:13px; overflow-wrap:anywhere; }
.package-info > span { width:fit-content; padding:1px 5px; border-radius:4px; color:var(--tone); background:var(--tint); font-size:11px; font-weight:700; }
.shipment-heading h2 { font-size:19px; }
.delivery-address { margin:12px 0 0; color:var(--sub); font-size:13px; }
.delivery-address strong { color:var(--text); margin-right:5px; }
.delivery-address small { display:block; margin-top:2px; }
.stage-line { position:relative; display:grid; grid-template-columns:repeat(var(--stage-count),minmax(0,1fr)); margin:14px 0 0; padding:10px 0 0; border-top:1px solid var(--line); list-style:none; }
.stage-line li { position:relative; display:grid; justify-items:center; gap:4px; color:var(--sub); text-align:center; font-size:12px; }
.stage-line li:not(:first-child)::before { position:absolute; top:7px; right:50%; left:-50%; height:2px; background:#d7e0ed; content:''; }
.stage-line li.reached:not(:first-child)::before { background:#3458de; }
.stage-dot { position:relative; display:grid; place-items:center; width:16px; height:16px; border:2px solid #d7e0ed; border-radius:50%; background:#fff; }
.stage-dot svg { width:12px; }
.stage-line .reached .stage-dot { border-color:#3458de; background:#3458de; color:white; }
.stage-line .latest { color:#284bdd; font-weight:750; }
.stage-line .latest .stage-dot { outline:3px solid #dfe8ff; }
.tracking-map-panel { position:relative; margin-top:10px; overflow:hidden; border:1px solid var(--line); border-radius:13px; background:#edf2f6; }
.scan-summary,.timeline-panel { position:absolute; bottom:12px; z-index:1; padding:10px 12px; border-radius:9px; }
.scan-summary { bottom:32px; left:12px; display:grid; justify-items:start; gap:3px; max-width:46%; }
.scan-summary strong { font-size:14px; }
.current-status { padding:2px 6px; border-radius:5px; color:var(--tone); background:color-mix(in srgb,var(--tint) 72%,transparent); font-size:11px; font-weight:750; }
.scan-summary small,.scan-summary p { margin:0; color:var(--sub); font-size:12px; }
.timeline-panel { right:12px; width:min(42%,300px); padding:0; }
.timeline-panel > button { display:flex; align-items:center; gap:6px; width:100%; padding:9px 10px; border:0; border-radius:inherit; color:var(--text); background:transparent; text-align:left; font-size:13px; font-weight:700; }
.timeline-panel > button:hover { background:rgb(230 239 255 / 58%); }
.timeline-panel > button > span { margin-left:auto; color:var(--sub); font-size:11px; }
.timeline-panel > button svg { width:15px; }
.timeline-panel > button[aria-expanded='true'] svg { transform:rotate(180deg); }
.timeline-scroll { max-height:310px; overflow:auto; padding:0 9px 9px; --green:#3154dc; --muted:#52607a; }
.timeline-scroll :deep(header) { display:none; }
.timeline-scroll :deep(.entry) { padding:7px 9px; background:rgb(255 255 255 / 27%); }
.timeline-scroll :deep(.latest .entry) { border-color:#afc0f8; background:rgb(228 237 255 / 43%); }
.timeline-scroll :deep(.selected .entry) { border-color:#3656d9; background:#e5edff; }
.timeline-scroll :deep(h3),.timeline-scroll :deep(p) { font-size:12px; }
.detail-warning { margin:8px 0 0; color:#8a4419; font-size:13px; }
.ticket-actions { display:flex; flex-wrap:wrap; gap:8px; margin-top:9px; }
button.ticket-link { cursor:pointer; font-family:inherit; }
.tracking-state p { margin:0; color:var(--sub); font-size:14px; }
@media(max-width:760px) {
  .package-nav { display:flex; overflow:auto; padding:2px; }
  .package-nav a { flex:0 0 auto; }
}
@media(max-width:520px) {
  .shipment-heading { align-items:flex-start; flex-wrap:wrap; }
  .scan-summary,.timeline-panel { position:relative; inset:auto; width:auto; max-width:none; margin:6px; --map-glass-shadow:none; }
}
</style>
