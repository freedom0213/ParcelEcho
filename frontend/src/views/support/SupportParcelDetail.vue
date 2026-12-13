<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ticketTime, type TrackingEvent, type SupportParcelDetail } from '../../api/client'
import ScanRoute from './ScanRoute.vue'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import RelatedTickets from './RelatedTickets.vue'
import ShippingDot from './ShippingDot.vue'
import { useTicketResource } from './ticketQueue'
import { useDeskRefresh } from './useDeskRefresh'
import './record.css'

const props = defineProps<{ id: string }>()
const route = useRoute()
const path = computed(() => '/support/parcels/' + encodeURIComponent(props.id))
const { data: result, responseFor, loading, error, load } = useTicketResource<SupportParcelDetail>(
  () => path.value, '物流详情读取失败。',
)
const data = computed(() => responseFor.value === path.value ? result.value : undefined)
const { refreshing, refresh } = useDeskRefresh(load, () => loading.value)
const mapOpen = ref(false)
const selected = ref<number>()
watch(path, () => {
  selected.value = undefined
  mapOpen.value = false
})
const points = computed(() => [...(data.value?.events ?? [])].reverse().filter(
  (event): event is TrackingEvent & { coordinates: [number, number] } => event.coordinates != null,
))
const active = computed(() => points.value.find(item => item.sequence === selected.value) ?? points.value.at(-1))
const materialKinds: Record<string, string> = {
  station_intake: '驿站入库', station_outbound: '驿站出库', pickup: '取件登记', delivery_proof: '签收凭证',
}
function locate(sequence: number) {
  selected.value = sequence
  document.getElementById('parcel-map')?.scrollIntoView({block: 'nearest'})
}
function showScan(id: number) {
  selected.value = id
  document.getElementById('scan-' + id)?.scrollIntoView({block: 'nearest'})
}
</script>

<template>
  <article class="lookup-record" :aria-busy="loading">
    <header class="record-path">
      <RouterLink :to="{ path: '/manage/parcels', query: route.query }">物流</RouterLink>
      <DeskIcon name="right" />运单详情
      <button class="square" title="刷新物流" :disabled="loading || refreshing" @click="refresh"><DeskIcon name="refresh" /></button>
    </header>
    <DeskSpinner v-if="refreshing || (loading && !data)" />
    <p v-else-if="error" class="error" role="alert">{{ error }} <button @click="load">重新读取</button></p>
    <template v-else-if="data">
      <header class="record-summary">
        <div>
          <div class="record-title">
            <h1>{{ data.tracking_number }}</h1>
            <span class="record-state"><ShippingDot :status="data.status" />{{ data.status }}</span>
          </div>
          <p>
            <span>{{ data.carrier || '暂无承运商' }}</span>
            <RouterLink :to="'/manage/orders/' + encodeURIComponent(data.order_number)">
              <DeskIcon name="orders" />{{ data.order_number }}<DeskIcon name="right" />
            </RouterLink>
            <span>买家 {{ data.buyer_label }}</span>
          </p>
        </div>
        <button v-if="points.length" class="map-switch" :aria-expanded="mapOpen" aria-controls="parcel-map" @click="mapOpen = !mapOpen">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" aria-hidden="true">
            <path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15m6-12v15"/>
          </svg>{{ mapOpen ? '收起路线图' : '展开路线图' }}
        </button>
      </header>
      <p v-if="data.alerts.length" class="record-warning">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9" /><path d="M12 7v6m0 4h.01"/>
        </svg>{{ data.alerts.join(' · ') }}
      </p>
      <div class="record-columns parcel-columns">
        <ScanRoute v-if="mapOpen && active" :scans="points" :selected="active.sequence" @select="showScan" @step="selected = $event" />
        <section class="record-group scan-history">
          <h2>物流轨迹 <small>{{ data.events.length }} 条</small></h2>
          <p v-if="data.last_scan_at" class="record-note">最近扫描 {{ ticketTime(data.last_scan_at) }}</p>
          <p v-if="!data.events.length" class="record-note">暂无物流扫描</p>
          <p v-else-if="!points.length" class="record-note">暂无可定位的扫描节点</p>
          <ol>
            <li v-for="event in data.events" :id="'scan-' + event.sequence" :key="event.sequence"
              :class="{ located: mapOpen && active?.sequence === event.sequence }">
              <time :datetime="event.occurred_at">{{ ticketTime(event.occurred_at) }}</time>
              <div>
                <h3>{{ event.status }} <span>{{ event.location }}</span></h3>
                <p>{{ event.description }}</p>
                <small>扫描 #{{ event.sequence }} · {{ event.source }}</small>
                <button v-if="mapOpen && event.coordinates" class="scan-locate" :aria-label="'在路线图上定位扫描 ' + event.sequence"
                  :aria-pressed="active?.sequence === event.sequence" @click="locate(event.sequence)">路线定位</button>
              </div>
            </li>
          </ol>
        </section>
        <aside class="parcel-context">
          <section class="record-group">
            <h2>原始凭证 <small>{{ data.evidence.length }} 份</small></h2>
            <p v-if="!data.evidence.length" class="record-note">当前运单暂无可查看的凭证</p>
            <div v-for="item in data.evidence" :key="item.scan_sequence + ':' + item.kind + ':' + item.id" class="scan-proof">
              <h3>{{ materialKinds[item.kind] ?? item.kind }} <small>{{ item.id }}</small></h3>
              <p>{{ item.summary }}</p>
              <small v-if="item.location">{{ item.location }}</small>
              <small>{{ item.source }} · 扫描 #{{ item.scan_sequence }} · {{ ticketTime(item.scan_at) }}</small>
            </div>
          </section>
          <RelatedTickets :tickets="data.tickets" />
        </aside>
      </div>
    </template>
  </article>
</template>
