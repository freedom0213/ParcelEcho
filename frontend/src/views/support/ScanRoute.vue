<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { loadAmap, type MapInstance, type Overlay } from '../../api/amap'
import { api, type TrackingEvent } from '../../api/client'
import DeskIcon from './DeskIcon.vue'

const props = defineProps<{ scans: (TrackingEvent & { coordinates: [number, number] })[]; selected: number }>()
const emit = defineEmits<{ select: [sequence: number]; step: [sequence: number] }>()
// Keep north up. Use a common scale for both axes so a short detour stays short.
const points = computed(() => {
  const lng = props.scans.map(scan => scan.coordinates[0])
  const lat = props.scans.map(scan => scan.coordinates[1])
  const west = Math.min(...lng), east = Math.max(...lng)
  const south = Math.min(...lat), north = Math.max(...lat)
  const midLat = (north + south) / 2
  const factor = Math.cos(midLat * Math.PI / 180)
  const scale = Math.max((east - west) * factor / 136, (north - south) / 70, 0.00001)
  return props.scans.map(scan => ({
    scan,
    x: 80 + (scan.coordinates[0] - (east + west) / 2) * factor / scale,
    y: 50 + (midLat - scan.coordinates[1]) / scale,
  }))
})
const index = computed(() => props.scans.findIndex(scan => scan.sequence === props.selected))
const canvas = ref<HTMLDivElement>()
const state = ref<'loading' | 'live' | 'fallback'>('loading')
const markers = new Map<number, HTMLButtonElement>()
let map: MapInstance | undefined
let timer: ReturnType<typeof setTimeout>
let request = 0

function dispose() {
  request++
  clearTimeout(timer)
  markers.clear()
  map?.destroy()
  map = undefined
}
function highlight() {
  for (const [id, pin] of markers) pin.setAttribute('aria-pressed', String(id === props.selected))
}
async function initialize() {
  dispose()
  const run = request
  state.value = 'loading'
  function fallback() {
    if (run !== request) return
    state.value = 'fallback'
    dispose()
  }
  timer = setTimeout(fallback, 15000)
  try {
    const { key } = await api<{ key: string | null }>('/maps/config')
    if (run !== request || !key) return fallback()
    const sdk = await loadAmap(key)
    if (run !== request || !canvas.value) return
    const path = props.scans.map(scan => scan.coordinates)
    const instance = new sdk.Map(canvas.value, { center: path[0], zoom: 12, viewMode: '2D', resizeEnable: true })
    map = instance
    instance.on('complete', () => {
      if (run !== request || state.value !== 'loading') return
      try {
        const overlays: Overlay[] = []
        if (path.length > 1) overlays.push(new sdk.Polyline({
          path, strokeColor: '#416ae5', strokeWeight: 4, strokeStyle: 'solid',
        }))
        for (const scan of props.scans) {
          const pin = document.createElement('button')
          pin.type = 'button'
          pin.className = 'route-marker'
          pin.title = '扫描 #' + scan.sequence + ' · ' + scan.location
          pin.onclick = () => emit('select', scan.sequence)
          markers.set(scan.sequence, pin)
          overlays.push(new sdk.Marker({ position: scan.coordinates, content: pin, anchor: 'center' }))
        }
        highlight()
        instance.add(overlays)
        instance.setFitView(overlays, true, [35, 35, 45, 35], 15)
        clearTimeout(timer)
        state.value = 'live'
      } catch { fallback() }
    })
  } catch { fallback() }
}
onMounted(initialize)
watch(() => props.scans, initialize)
watch(() => props.selected, () => {
  highlight()
  const scan = props.scans[index.value]
  if (!map || !scan || !canvas.value || state.value !== 'live') return
  const point = map.lngLatToContainer(scan.coordinates)
  if (point.getX() < 15 || point.getY() < 15 || point.getX() > canvas.value.clientWidth - 15 ||
      point.getY() > canvas.value.clientHeight - 15) map.setCenter(scan.coordinates)
})
onBeforeUnmount(dispose)
</script>

<template>
  <section id="parcel-map" aria-label="物流扫描路线">
    <div class="route-display">
      <div ref="canvas" class="route-canvas" :class="{ ready: state === 'live' }" />
      <div v-if="state !== 'live'" class="route-plot">
        <svg preserveAspectRatio="none" viewBox="0 0 160 100" aria-hidden="true">
          <polyline :points="points.map(p => p.x + ',' + p.y).join(' ')" vector-effect="non-scaling-stroke" />
        </svg>
        <button v-for="{ scan, x, y } in points" :key="scan.sequence" type="button" class="scan-pin"
          :style="{ left: x / 1.6 + '%', top: y + '%' }" :aria-pressed="scan.sequence === selected"
          :title="'扫描 #' + scan.sequence + ' · ' + scan.location" @click="$emit('select', scan.sequence)" />
        <span>扫描路线示意图 · {{ index + 1 }} / {{ scans.length }}</span>
      </div>
      <div v-if="state !== 'live'" class="route-notice" role="status">
        <template v-if="state === 'loading'">正在加载高德地图…</template>
        <template v-else>高德地图暂不可用 <button type="button" @click="initialize">重试</button></template>
      </div>
    </div>
    <small v-if="state === 'live'" class="route-caption">连线仅表示扫描顺序</small>
    <div class="route-selection">
      <button class="square" title="上一扫描点" :disabled="index <= 0" @click="$emit('step', scans[index - 1].sequence)">
        <DeskIcon name="left" />
      </button>
      <span aria-live="polite">扫描 #{{ selected }} · {{ scans[index]?.location }}</span>
      <button class="square" title="下一扫描点" :disabled="index >= scans.length - 1" @click="$emit('step', scans[index + 1].sequence)">
        <DeskIcon name="right" />
      </button>
    </div>
  </section>
</template>

<style scoped>
#parcel-map { margin-bottom: 24px; }
.route-display { position: relative; isolation: isolate; aspect-ratio: 1.6; min-height: 260px; overflow: hidden; border-radius: 9px; }
.route-canvas,.route-plot { position: absolute; inset: 0; }
.route-canvas { opacity: 0; pointer-events: none; color-scheme: light; }
.route-canvas.ready { opacity: 1; pointer-events: auto; }
.route-notice { position: absolute; right: 8px; top: 6px; font-size: 12px; color: var(--muted); background: var(--soft); }
.desk .route-notice button { padding: 3px; min-height: 0; border: 0; color: var(--staff-blue); background: transparent; }
.route-canvas :deep(button.route-marker) {
  display: block; width: 16px; height: 16px; min-height: 0; padding: 0; background: #416ae5;
  border-radius: 50%; border: 2px solid white; box-shadow: 0 1px 5px #23325459;
}
.route-canvas :deep(button.route-marker[aria-pressed=true]) { background: #f25a29; box-shadow: 0 0 0 5px #f25a2940; }
.route-plot { background: radial-gradient(var(--edge) 1px, transparent 1.1px) 0 0 / 15px 15px var(--soft);
  border-radius: 9px; color: var(--muted);
}
.route-plot > span { position: absolute; bottom: 8px; left: 12px; font-size: 12px; }
.route-plot svg { width: 100%; height: 100%; display: block; }
.route-plot polyline { stroke: #5586f6; stroke-linejoin: round; stroke-width: 2; fill: none; }
.desk .scan-pin {
  position: absolute; display: grid; place-items: center; background: transparent;
  transform: translate(-50%,-50%); padding: 0; width: 24px; height: 24px; min-height: 0; border-radius: 50%; border: 0;
}
.scan-pin::after {
  content: ''; width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--staff-panel); background: #5586f6;
}
.scan-pin[aria-pressed=true],.scan-pin:hover { z-index: 1; background: #f25a2930; }
.scan-pin[aria-pressed=true]::after { background: var(--accent); width: 15px; height: 15px; }
.route-caption { display: block; margin-top: 6px; text-align: center; }
.route-selection { margin-top: 8px; display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; text-align: center; font-size: 13px; }
.desk .route-selection button { display: grid; place-items: center; min-height: 0; padding: 0; border: 0; background: none; border-radius: 6px; }
.desk .route-selection button:hover:not(:disabled) { background: var(--hover); }
.desk .route-selection button:disabled { opacity: .35; }
</style>
