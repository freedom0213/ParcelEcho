<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api, type TrackingEvent } from '../api/client'
import { loadAmap, type Amap, type MapInstance, type Overlay } from '../api/amap'

const props = defineProps<{ events: TrackingEvent[] }>()
const latest = computed(() => props.events[0])
const container = ref<HTMLDivElement>()
const message = ref('正在加载高德地图…')
const loading = ref(false)
// 轮询返回新对象时，只有实际节点变化才调整地图视野。
const routeSignature = computed(() => JSON.stringify(props.events.map(e => [e.sequence, e.coordinates])))
let sdk: Amap | undefined
let map: MapInstance | undefined
let overlays: Overlay[] = []
let mounted = true
let mapTimeout: number | undefined

function drawRoute() {
  if (!map || !sdk) return
  map.remove(overlays)
  const path = [...props.events].reverse().flatMap(e => e.coordinates ? [e.coordinates] : [])
  const position = latest.value?.coordinates
  const next: Overlay[] = []
  if (path.length > 1) next.push(new sdk.Polyline({
    path, strokeColor: '#186648', strokeWeight: 5, strokeStyle: 'dashed',
  }))
  if (position) next.push(new sdk.Marker({ position, title: latest.value?.location }))
  overlays = next
  map.add(overlays)
  if (path.length > 1) map.setFitView(overlays, false, [32, 32, 36, 32], 15)
  else if (position) map.setCenter(position)
}

async function initialize() {
  loading.value = true
  message.value = '正在加载高德地图…'
  try {
    const { key } = await api<{ key: string | null }>('/maps/config')
    if (!mounted) return
    if (!key) {
      message.value = '尚未配置高德地图。物流记录仍会自动更新。'
      return
    }
    sdk = await loadAmap(key)
    if (!mounted || !container.value) return
    map = new sdk.Map(container.value, {
      zoom: 12, viewMode: '2D', center: latest.value?.coordinates ?? [120.165, 30.215],
    })
    mapTimeout = window.setTimeout(() => {
      message.value = '地图底图未能加载，请检查网络和高德 Key 配置。'
      loading.value = false
    }, 12000)
    map.on('complete', () => {
      window.clearTimeout(mapTimeout)
      message.value = ''
      loading.value = false
    })
    drawRoute()
  } catch {
    if (mounted) message.value = '高德地图加载失败，请检查网络和 Key 配置。'
  } finally {
    if (!map) loading.value = false
  }
}

function retryMap() {
  map?.destroy()
  map = undefined
  overlays = []
  void initialize()
}

watch(routeSignature, drawRoute)
onMounted(initialize)
onUnmounted(() => {
  mounted = false
  window.clearTimeout(mapTimeout)
  map?.destroy()
})
</script>

<template>
  <section class="map-card" aria-labelledby="shipment-map-title">
    <div class="map-head"><h2 id="shipment-map-title">运输路线</h2><small>高德地图</small></div>
    <div class="map-frame">
      <div ref="container" class="map-canvas" aria-label="高德物流路线地图"></div>
      <div v-if="message" class="map-message" role="status">
        <div class="map-notice map-floating-surface">
          <p>{{ message }}</p>
          <button v-if="!loading" type="button" @click="retryMap">重试加载</button>
        </div>
      </div>
    </div>
    <div v-if="latest" class="map-caption">
      <small>最后记录地点 · 模拟物流</small><strong>{{ latest.location }}</strong>
      <time :datetime="latest.occurred_at">{{ latest.occurred_at.slice(0,16).replace('T',' ') }}（北京时间）</time>
      <small v-if="!latest.coordinates">此地点暂无地图坐标</small>
      <small v-else>虚线连接已记录节点，表示示意路线</small>
    </div>
    <p v-else class="map-caption">暂无位置记录</p>
  </section>
</template>

<style scoped>
.map-card { min-width:0; overflow:hidden; background:#fffefa; border:1px solid var(--line); border-radius:14px; align-self:start; }
.map-head,.map-caption { padding:16px 18px; }
.map-head { display:flex; align-items:center; justify-content:space-between; gap:8px; }
.map-frame { position:relative; background:#eff3eb; border-block:1px solid var(--line); }
.map-canvas { height:clamp(260px,29vw,390px); }
.map-message { position:absolute; inset:0; z-index:1; display:grid; place-items:center; padding:20px; text-align:center; }
.map-notice { padding:12px 16px; border-radius:9px; }
.map-notice p { margin:0; }
.map-notice button { margin-top:8px; }
.map-caption { display:grid; gap:3px; }
.map-caption strong { font-size:19px; }
.map-caption time { color:var(--muted); font-size:13px; }
</style>
