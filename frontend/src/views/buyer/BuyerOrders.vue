<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { api, money, type Order, type TrackingView } from '../../api/client'
import BuyerIcon from './BuyerIcon.vue'
import BuyerWorkspace from './BuyerWorkspace.vue'
import TicketCreateDialog from './TicketCreateDialog.vue'
import { shipmentTone } from './shipmentStatus'

const orders = ref<Order[]>([])
const details = ref<Record<string, TrackingView>>({})
const failed = ref(new Set<string>())
const loading = ref(true)
const loadingDetails = ref(false)
const error = ref('')
const query = ref('')
const status = ref('')
const drawer = ref<HTMLDialogElement>()
const activeOrder = ref<Order>()
const ticketOrder = ref('')

const rows = computed(() => orders.value.map(order => ({
  order, parcel: details.value[order.number], status: details.value[order.number]?.order.status ?? order.status,
})))
const statuses = computed(() => [...new Set(rows.value.map(row => row.status))])
const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  return rows.value.filter(row => (!status.value || row.status === status.value) &&
    [row.order.product, row.order.number, row.parcel?.order.tracking_number ?? ''].some(value => value.toLowerCase().includes(term)))
})
const activeParcel = computed(() => activeOrder.value ? details.value[activeOrder.value.number] : undefined)

async function loadDetails(numbers: string[]) {
  loadingDetails.value = true
  await Promise.all(numbers.map(async number => {
    try {
      details.value[number] = await api<TrackingView>('/orders/' + encodeURIComponent(number) + '/tracking')
      failed.value.delete(number)
    } catch {
      failed.value.add(number)
    }
  }))
  loadingDetails.value = false
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    orders.value = await api<Order[]>('/orders')
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '读取订单失败'
  } finally {
    loading.value = false
  }
  if (!error.value && orders.value.length) await loadDetails(orders.value.map(order => order.number))
}

async function openDetails(order: Order) {
  activeOrder.value = order
  await nextTick()
  drawer.value?.showModal()
}

function tracking(number: string) { return { path: '/buyer/tracking', query: { order: number } } }
function assistant(number: string) { return { path: '/buyer/assistant', query: { order: number } } }
function verification(number: string) { return { path: '/buyer/tickets', query: { order: number } } }

onMounted(load)
</script>

<template>
  <BuyerWorkspace title="我的订单" description="查看订单商品及关联物流信息。">
    <div class="order-workspace">
    <div class="order-tools">
      <label class="search"><input v-model="query" type="search" aria-label="搜索订单" placeholder="搜索商品名称、订单号或运单号"></label>
      <label class="filter"><span>物流状态</span>
        <select v-model="status" aria-label="按物流状态筛选">
          <option value="">全部状态</option>
          <option v-for="item in statuses" :key="item" :value="item">{{ item }}</option>
        </select>
      </label>
    </div>

    <p v-if="loading" class="surface-state" role="status">正在读取订单…</p>
    <div v-else-if="error" class="surface-state" role="alert">{{ error }} <button @click="load">重试</button></div>
    <p v-else-if="!orders.length" class="surface-state">当前账号暂无订单。</p>
    <div v-else-if="!filtered.length" class="surface-state">
      没有符合条件的订单。 <button @click="query = ''; status = ''">清除筛选</button>
    </div>
    <template v-else>
      <p class="result-count" aria-live="polite">{{ filtered.length }} 笔订单</p>
      <article v-for="row in filtered" :key="row.order.number" class="order-card" :class="shipmentTone(row.status)">
        <div class="order-meta">
          <span><b>{{ row.order.number }}</b><time :datetime="row.order.ordered_on">{{ row.order.ordered_on }}</time></span>
          <span class="order-badge">{{ row.status }}</span>
        </div>
        <div class="order-body">
          <div class="order-product">
            <span class="product-preview" role="img" aria-label="商品占位图"><BuyerIcon name="box" /></span>
            <div>
              <h2>{{ row.order.product }}</h2>
              <p v-if="row.parcel">{{ row.parcel.order.specification }} · 数量 {{ row.parcel.order.quantity }}</p>
            </div>
          </div>
          <div class="order-shipment">
            <span class="subheading"><BuyerIcon name="pin" /> 最近物流</span>
            <strong>{{ row.parcel?.events[0]?.location ?? (loadingDetails ? '正在查询…' : row.parcel ? '暂无物流节点' : '暂无法读取') }}</strong>
            <small v-if="row.parcel">{{ row.parcel.order.carrier }} · {{ row.parcel.order.tracking_number }}</small>
          </div>
          <div class="order-actions">
            <RouterLink :to="tracking(row.order.number)" class="tracking-action">查看物流 <BuyerIcon name="arrow" /></RouterLink>
            <button type="button" @click="openDetails(row.order)">订单详情</button>
            <RouterLink :to="assistant(row.order.number)" class="consult"><BuyerIcon name="spark" /> 咨询 AI</RouterLink>
            <button type="button" @click="ticketOrder = row.order.number">创建工单</button>
          </div>
        </div>
      </article>
    </template>

    <dialog ref="drawer" class="order-drawer" aria-labelledby="order-detail-title" @click.self="drawer?.close()" @close="activeOrder = undefined">
      <div v-if="activeOrder" class="drawer-body">
        <header>
          <div><small>{{ activeOrder.number }}</small><h2 id="order-detail-title">订单详情</h2></div>
          <button type="button" aria-label="关闭订单详情" @click="drawer?.close()">关闭</button>
        </header>
        <section class="drawer-section">
          <h3>{{ activeOrder.product }}</h3>
          <dl>
            <dt>下单日期</dt><dd>{{ activeOrder.ordered_on }}</dd>
            <dt>实付金额</dt><dd>{{ money(activeOrder.total_cents) }}</dd>
            <template v-if="activeParcel">
              <dt>商品规格</dt><dd>{{ activeParcel.order.specification }}</dd>
              <dt>数量</dt><dd>{{ activeParcel.order.quantity }}</dd>
            </template>
          </dl>
        </section>
        <section class="drawer-section">
          <h3>关联物流</h3>
          <dl v-if="activeParcel">
            <dt>承运方</dt><dd>{{ activeParcel.order.carrier }}</dd>
            <dt>运单号</dt><dd>{{ activeParcel.order.tracking_number }}</dd>
            <dt>物流状态</dt><dd>{{ activeParcel.order.status }}</dd>
            <template v-if="activeParcel.delivery">
              <dt>发货地</dt><dd>{{ activeParcel.delivery.origin }}</dd>
              <dt>收货地址</dt><dd>{{ activeParcel.delivery.destination }}</dd>
            </template>
            <template v-if="activeParcel.events[0]">
              <dt>最近节点</dt><dd>{{ activeParcel.events[0].location }}</dd>
            </template>
          </dl>
          <p v-else-if="loadingDetails" role="status">正在读取物流…</p>
          <p v-else-if="failed.has(activeOrder.number)" role="status">
            未能读取此运单。 <button @click="loadDetails([activeOrder.number])">重试</button>
          </p>
          <div class="drawer-links">
            <RouterLink :to="tracking(activeOrder.number)">查看物流 <BuyerIcon name="arrow" /></RouterLink>
            <RouterLink :to="verification(activeOrder.number)">查看核实进度 <BuyerIcon name="arrow" /></RouterLink>
          </div>
        </section>
      </div>
    </dialog>
    </div>
  </BuyerWorkspace>
  <TicketCreateDialog v-if="ticketOrder" :order-number="ticketOrder" @close="ticketOrder = ''" />
</template>

<style scoped>
.order-workspace { --text:#162039; --sub:#52607a; --line:#e2e8f1; --blue:#284bdd; color:var(--text); }
.order-tools { display:flex; flex-wrap:wrap; gap:10px; }
.search { flex:1 1 240px; }
.order-tools input,.order-tools select { margin:0; min-height:40px; padding:8px 12px; border:1px solid var(--line); border-radius:8px; color:var(--text); background:white; font:inherit; font-size:13px; }
.filter { display:flex; align-items:center; gap:8px; color:var(--sub); font-size:13px; }
.order-tools input::placeholder { color:var(--sub); }
.result-count { margin:15px 0 8px; color:var(--sub); font-size:13px; }
.order-card { --tone:#52607a; --tint:#eef1f6; margin:0 0 12px; border:1px solid var(--line); border-radius:14px; background:#fff; }
.order-card.blue { --tone:#2e54d7; --tint:#eaf0ff; }
.order-card.green { --tone:#147653; --tint:#e5f6ee; }
.order-card.violet { --tone:#6945bd; --tint:#f0eaff; }
.order-card.orange { --tone:#ac531c; --tint:#fff0e3; }
.order-meta { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:10px 16px; border-bottom:1px solid var(--line); font-size:12px; }
.order-meta time { margin-left:11px; color:var(--sub); }
.order-badge { padding:3px 8px; border-radius:6px; color:var(--tone); background:var(--tint); font-weight:700; white-space:nowrap; }
.order-body { display:grid; grid-template-columns:minmax(170px,1.3fr) minmax(150px,1fr) auto; gap:18px; align-items:center; padding:15px 16px; }
.order-product { display:flex; align-items:center; gap:12px; min-width:0; }
.product-preview { display:grid; place-items:center; flex:none; width:66px; height:66px; border-radius:10px; color:var(--tone); background:var(--tint); }
.product-preview svg { width:32px; }
.order-product h2 { font-size:17px; overflow-wrap:anywhere; }
.order-product p { margin:2px 0 0; color:var(--sub); font-size:12px; }
.order-shipment { display:grid; gap:3px; overflow-wrap:anywhere; }
.order-shipment strong { font-size:14px; }
.order-shipment small,.subheading { color:var(--sub); font-size:12px; }
.subheading,.order-actions a,.drawer-links a { display:inline-flex; align-items:center; gap:5px; }
.subheading svg,.order-actions svg,.drawer-links svg { width:15px; }
.order-actions { display:flex; align-items:center; flex-wrap:wrap; gap:6px; }
.order-actions a,.order-actions button,.drawer-links a,.drawer-body header button { padding:6px 9px; border:1px solid var(--line); border-radius:7px; background:#fff; color:var(--text); text-decoration:none; font-size:12px; }
.order-actions .tracking-action { background:#edf2ff; color:var(--blue); border-color:#dce5ff; font-weight:700; }
.order-actions .consult { color:#6945bd; }
.order-actions :is(a,button):hover,.drawer-links a:hover { border-color:#9eb2f5; color:var(--blue); }
.surface-state { padding:20px; border:1px solid var(--line); border-radius:12px; background:#fff; color:var(--sub); }
.surface-state button,.drawer-section button { padding:3px 8px; color:var(--blue); }
.order-drawer { position:fixed; inset:0 0 0 auto; margin:0; width:min(100%,470px); max-width:none; height:100dvh; max-height:none; padding:0; overflow:auto; border:0; border-left:1px solid var(--line); color:var(--text); background:white; box-shadow:-16px 0 42px #172d5630; }
.order-drawer::backdrop { background:#152c4c52; }
.drawer-body { min-height:100%; padding:22px; }
.drawer-body header { display:flex; align-items:center; justify-content:space-between; gap:10px; }
.drawer-body header small,.drawer-body dt { color:var(--sub); }
.drawer-body header h2 { font-size:24px; }
.drawer-section { margin-top:19px; padding:14px 16px; border:1px solid var(--line); border-radius:10px; }
.drawer-section p { color:var(--sub); font-size:13px; }
.drawer-section dl { font-size:14px; }
.drawer-links { display:flex; flex-wrap:wrap; gap:6px; }
.drawer-links a { color:var(--blue); }
@container(max-width:760px) { .order-body { grid-template-columns:1fr 1fr; } .order-actions { grid-column:1/-1; } }
@container(max-width:480px) { .order-body { grid-template-columns:1fr; gap:12px; } .order-shipment { border-top:1px solid var(--line); padding-top:8px; } }
</style>
