<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { api } from '../../api/client'
import { loadAmap, type Amap, type MapInstance, type Overlay } from '../../api/amap'
import BuyerIcon from './BuyerIcon.vue'
import truckIcon from './parcel-truck.svg'
import { clusterPoints, directions, partitionPoints } from './mapViewport'

export interface ParcelPoint {
  id: string
  label: string
  location: string
  coordinates: [number, number]
  tone: string
  status?: string
  kind?: 'origin' | 'history' | 'latest' | 'destination' | 'future'
  offset?: boolean
  terminal?: boolean
}

type Coordinate = [number, number]
const props = defineProps<{ points: ParcelPoint[]; selected: string; trail?: Coordinate[]; remaining?: Coordinate[]; tracking?: boolean }>()
const emit = defineEmits<{ select: [id: string] }>()
const canvas = ref<HTMLDivElement>()
const live = ref(false)
const showSchematic = ref(false)
const useLiveMap = computed(() => live.value && !showSchematic.value)
const loading = ref(true)
const zoomLevel = ref(11)
const mapError = ref('')
const overlayError = ref(false)
const size = ref({ width:0, height:0 })
const projected = ref<(ParcelPoint & { x: number; y: number })[]>([])
const chooser = ref<{ label: string; ids: string[] }>()
const offlineFocus = ref('')
const bounds = computed(() => {
  const coordinates = [...props.points.map(point => point.coordinates), ...(props.trail ?? []), ...(props.remaining ?? [])]
  if (!coordinates.length) return { west:120.07, east:120.27, south:30.16, north:30.32 }
  const lng = coordinates.map(point => point[0])
  const lat = coordinates.map(point => point[1])
  return { west:Math.min(...lng) - .025, east:Math.max(...lng) + .025,
    south:Math.min(...lat) - .02, north:Math.max(...lat) + .02 }
})
const selectedPoint = computed(() => props.points.find(point => point.id === props.selected))
// Project the local demo extent into the schematic, with room for edge markers.
function project([longitude, latitude]: [number, number]) {
  const { west, east, south, north } = bounds.value
  return {
    x: 14 + 72 * (longitude - west) / (east - west),
    y: 12 + 72 * (north - latitude) / (north - south),
  }
}
const schematic = computed(() => props.points.map(point => ({ ...point, ...project(point.coordinates) })))
const schematicTrail = computed(() => (props.trail ?? []).map(project))
const schematicRemaining = computed(() => (props.remaining ?? []).map(project))
const overviewPoints = computed(() => {
  if (useLiveMap.value) return projected.value
  const { width, height } = size.value
  const focus = schematic.value.find(point => point.id === offlineFocus.value)
  return schematic.value.map(point => ({
    ...point,
    x: width * (point.x + (focus ? 50 - focus.x : 0)) / 100,
    y: height * (point.y + (focus ? 50 - focus.y : 0)) / 100,
  }))
})
const viewport = computed(() => partitionPoints(overviewPoints.value, size.value.width, size.value.height))
const groups = computed(() => clusterPoints(viewport.value.visible).map(points => ({
  points, anchor: points.find(point => point.id === props.selected) ?? points[0],
})))
const chooserPoints = computed(() => (chooser.value?.ids ?? []).flatMap(id =>
  props.points.filter(point => point.id === id)))
let sdk: Amap | undefined
let map: MapInstance | undefined
let overlays: Overlay[] = []
let buttons = new Map<string, HTMLButtonElement>()
let timeout: number | undefined
let mounted = true
let frame = 0
let observer: ResizeObserver | undefined
let initialHomeCenter = false

function updateViewport() {
  frame = 0
  const element = canvas.value
  if (!element) return
  size.value = { width:element.clientWidth, height:element.clientHeight }
  if (!map || !live.value) return
  const positions = props.points.map(point => {
    const pixel = map!.lngLatToContainer(point.coordinates)
    return { ...point, x:pixel.getX(), y:pixel.getY() }
  })
  if (!props.tracking) {
    projected.value = positions
    return
  }
  const { width, height } = size.value
  const rectangles: { left:number; right:number; top:number; bottom:number }[] = []
  const priority = ['latest', 'origin', 'destination', 'history', 'future']
  positions.sort((a, b) => priority.indexOf(a.kind ?? '') - priority.indexOf(b.kind ?? ''))
  for (const point of positions) {
    const labelWidth = Math.min(156, point.location.length * 12 + 14)
    const label = { left:point.x - labelWidth / 2, right:point.x + labelWidth / 2, top:point.y + 20, bottom:point.y + 43 }
    const primary = point.kind === 'latest' || point.kind === 'origin' || point.kind === 'destination'
    const show = (primary || (point.kind === 'history' && map.getZoom() >= 7))
      && label.left > 10 && label.right < width - 10 && label.top > 50 && label.bottom < height - 42
      && !rectangles.some(other => label.left < other.right + 7 && label.right + 7 > other.left
        && label.top < other.bottom + 5 && label.bottom + 5 > other.top)
    buttons.get(point.id)?.classList.toggle('named-pin', show)
    if (show) rectangles.push(label)
  }
}

function queueViewport() {
  if (!frame) frame = window.requestAnimationFrame(updateViewport)
}

function focusParcel(id: string) {
  chooser.value = undefined
  const point = props.points.find(item => item.id === id)
  if (!point) return
  offlineFocus.value = id
  if (map && live.value) map.panTo(point.coordinates, 350)
  queueViewport()
}

function selectParcel(id: string) {
  emit('select', id)
  focusParcel(id)
}

function openGroup(items: ParcelPoint[], label: string) {
  if (items.length === 1) return selectParcel(items[0].id)
  const ids = items.map(item => item.id)
  chooser.value = chooser.value?.ids.join() === ids.join() && chooser.value.label === label
    ? undefined : { label, ids }
}

function zoomBy(delta: number) {
  if (!map) return
  const next = Math.max(4, Math.min(19, Math.round(map.getZoom() + delta)))
  map.setZoom(next)
}

function showAll() {
  chooser.value = undefined
  offlineFocus.value = ''
  if (!map || !sdk || !live.value || !props.points.length) return
  const first = props.points[0].coordinates
  if (props.points.every(point => point.coordinates[0] === first[0] && point.coordinates[1] === first[1])) {
    map.panTo(first, 350)
    return
  }
  const { west, south, east, north } = bounds.value
  const padding = canvas.value ? Number.parseInt(window.getComputedStyle(canvas.value).getPropertyValue('--edge-left'), 10) || 34 : 34
  map.setBounds(new sdk.Bounds([west, south], [east, north]), false, [48, 48, 42, padding])
}

function updateSelection() {
  for (const [id, button] of buttons) {
    button.setAttribute('aria-pressed', String(id === props.selected))
  }
}

function drawPoints() {
  try {
    renderOverlays()
    overlayError.value = false
  } catch {
    overlayError.value = true
  }
}

function renderOverlays() {
  if (!sdk || !map) return
  if (!props.tracking) {
    if (!initialHomeCenter && props.points.length) {
      initialHomeCenter = true
      map.setCenter((selectedPoint.value ?? props.points[0]).coordinates)
    }
    queueViewport()
    return
  }
  const { Marker } = sdk
  if (overlays.length) map.remove(overlays)
  buttons = new Map()
  overlays = props.points.map(point => {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = ['overview-live-pin', point.tone, point.kind, point.offset && 'offset-pin', point.terminal && 'terminal-pin'].filter(Boolean).join(' ')
    button.setAttribute('aria-label', point.label + ' · ' + point.location)
    const truck = usesTruck(point)
    const dot = truck ? document.createElement('img') : document.createElement('span')
    dot.className = truck ? 'truck-pin' : 'pin-dot map-floating-surface'
    dot.setAttribute('aria-hidden', 'true')
    if (dot instanceof HTMLImageElement) { dot.src = truckIcon; dot.alt = '' }
    else dot.textContent = pinGlyph(point)
    const label = document.createElement('span')
    label.className = 'pin-label map-floating-surface'
    label.setAttribute('aria-hidden', 'true')
    label.textContent = point.location
    button.append(dot, label)
    button.addEventListener('click', () => emit('select', point.id))
    buttons.set(point.id, button)
    return new Marker({ position: point.coordinates, content: button, anchor: truck ? 'bottom-center' : 'center' })
  })
  if (props.trail && props.trail.length > 1) {
    overlays.unshift(new sdk.Polyline({ path: props.trail, strokeColor: '#3154dc', strokeWeight: 4, strokeStyle: 'solid' }))
  }
  if (props.remaining && props.remaining.length > 1) {
    overlays.unshift(new sdk.Polyline({ path: props.remaining, strokeColor: '#91a6ee', strokeWeight: 4, strokeStyle: 'dashed' }))
  }
  if (overlays.length) map.add(overlays)
  if (overlays.length > 1 || (props.trail?.length ?? 0) > 1) {
    const leftPadding = !props.tracking && (canvas.value?.clientWidth ?? 0) > 720 ? 260 : 45
    map.setFitView(overlays, true, [80, 65, 75, leftPadding], 13)
  } else if (props.points[0]) {
    map.setCenter(props.points[0].coordinates)
  }
  updateSelection()
  queueViewport()
}

function usesTruck(point: ParcelPoint) { return point.kind === 'latest' && point.tone === 'blue' }

function pinGlyph(point: ParcelPoint) {
  if (point.kind === 'origin') return '起'
  if (point.kind === 'destination') return '终'
  if (point.kind !== 'latest') return '•'
  return ({ violet:'站', green:'✓', orange:'!' } as Record<string, string>)[point.tone] ?? '•'
}

defineExpose({ focusParcel, focusNode(coordinates: Coordinate) { map?.panTo(coordinates, 300) } })

async function initialize() {
  loading.value = true
  mapError.value = ''
  window.clearTimeout(timeout)
  map?.destroy()
  map = undefined
  overlays = []
  initialHomeCenter = false
  try {
    const { key } = await api<{ key: string | null }>('/maps/config')
    if (!mounted) return
    if (!key) {
      mapError.value = '高德地图凭证未配置'
      return
    }
    sdk = await loadAmap(key)
    if (!mounted || !canvas.value) return
    map = new sdk.Map(canvas.value, {
      zoom: 11,
      center: props.points[0]?.coordinates ?? [120.165, 30.215],
      viewMode: '2D',
    })
    const instance = map
    for (const event of ['mapmove', 'moveend', 'zoomchange', 'zoomend'] as const) {
      instance.on(event, queueViewport)
    }
    instance.on('zoomchange', () => { if (map === instance) zoomLevel.value = instance.getZoom() })
    instance.on('click', () => { chooser.value = undefined })
    timeout = window.setTimeout(() => {
      loading.value = false
      mapError.value = '高德底图加载较慢'
    }, 15000)
    instance.on('complete', () => {
      if (!mounted || map !== instance) return
      window.clearTimeout(timeout)
      live.value = true
      loading.value = false
      mapError.value = ''
      drawPoints()
    })
  } catch {
    if (mounted) {
      live.value = false
      loading.value = false
      mapError.value = sdk ? '高德地图初始化失败' : '高德 SDK 加载失败'
    }
  } finally {
    if (!map && mounted) loading.value = false
  }
}

// Polling returns fresh arrays. Only rebuild overlays when their values change.
watch(() => JSON.stringify([props.points, props.trail, props.remaining]), drawPoints)
watch(() => props.selected, updateSelection)
watch(showSchematic, () => { chooser.value = undefined; queueViewport() })
onMounted(() => {
  observer = new ResizeObserver(queueViewport)
  if (canvas.value) observer.observe(canvas.value)
  queueViewport()
  void initialize()
})
onUnmounted(() => {
  mounted = false
  window.clearTimeout(timeout)
  window.cancelAnimationFrame(frame)
  observer?.disconnect()
  map?.destroy()
})
</script>

<template>
  <div class="overview-map" :class="{ 'tracking-map': tracking }" aria-label="包裹最近记录地点">
    <div ref="canvas" class="live-map" :class="{ ready: useLiveMap }" :aria-hidden="!useLiveMap" :inert="!useLiveMap"></div>
    <template v-if="!useLiveMap">
      <svg class="map-art" viewBox="0 0 1120 370" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <pattern id="parcel-streets" width="122" height="82" patternUnits="userSpaceOnUse" patternTransform="rotate(-15)">
            <path d="M0 1h122M0 41h122M1 0v82M63 0v82M91 0v40M30 41v41" fill="none" stroke="var(--buyer-map-road,#fff)" stroke-width="2"/>
            <path d="M10 9h42v23H10zM39 50h18v23H39zM72 48h39v25H72z" fill="var(--buyer-map-block,#e9eef0)" stroke="var(--buyer-map-paper,#ecf0f2)"/>
          </pattern>
        </defs>
        <path d="M0 0H1120V370H0z" fill="var(--buyer-map-paper,#edf2f4)"/>
        <path d="M0 0H1120V370H0z" fill="url(#parcel-streets)"/>
        <path d="M95 247q57-44 106-27l59 37-41 51-88 18-45-41zM567 34l58-21 73 27-11 44-69 17-62-26zM932 280l61-60 50 4 22 42-23 54-75 15zM335 124l43-36 60 8 15 46-36 26-62-5z" fill="var(--buyer-map-park,#dfece5)"/>
        <path d="M-15 98C138 107 234 90 350 53S596 59 728 111s218 39 417-4M-60 338C195 229 254 213 473 232s421 96 679-18M224-30c-9 76 26 141 63 204s36 131 16 232M834-25c-27 111-111 156-177 207S573 269 546 403M1051-24c-101 98-100 174-94 229s-29 116-88 173" fill="none" stroke="var(--buyer-map-block,#dce4e8)" stroke-width="8"/>
        <path d="M-15 98C138 107 234 90 350 53S596 59 728 111s218 39 417-4M-60 338C195 229 254 213 473 232s421 96 679-18M224-30c-9 76 26 141 63 204s36 131 16 232M834-25c-27 111-111 156-177 207S573 269 546 403M1051-24c-101 98-100 174-94 229s-29 116-88 173" fill="none" stroke="var(--buyer-map-road,#fff)" stroke-width="5"/>
        <path d="M437-29c73 23 111 49 114 80 4 47-151 58-177 105-23 42 47 81 132 90 106 14 217-34 290-19 54 11 66 71 116 101 54 32 131 20 221-12" fill="none" stroke="var(--buyer-map-river,#d5e8fa)" stroke-width="28"/>
        <path d="M437-29c73 23 111 49 114 80 4 47-151 58-177 105-23 42 47 81 132 90 106 14 217-34 290-19 54 11 66 71 116 101 54 32 131 20 221-12" fill="none" stroke="var(--buyer-map-river,#dcecfb)" stroke-width="19"/>
      </svg>
      <svg v-if="tracking" class="map-art" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <polyline :points="schematicRemaining.map(({ x, y }) => x + ',' + y).join(' ')" fill="none" stroke="#91a6ee" stroke-width="3" stroke-dasharray="6 5" vector-effect="non-scaling-stroke" />
        <polyline :points="schematicTrail.map(({ x, y }) => x + ',' + y).join(' ')" fill="none" stroke="var(--blue,#3154dc)" stroke-width="3" vector-effect="non-scaling-stroke" />
      </svg>
      <button v-for="point in tracking ? schematic : []" :key="point.id" class="schematic-pin"
        :class="[point.tone, point.kind, { 'offset-pin': point.offset, 'terminal-pin': point.terminal,
          'truck-schematic': usesTruck(point), 'named-schematic': point.kind !== 'history' && point.kind !== 'future' }]"
        type="button" :style="{ left: point.x + '%', top: point.y + '%' }"
        :aria-pressed="point.id === selected" :aria-label="point.label + ' · ' + point.location"
        @click="emit('select', point.id)">
        <img v-if="usesTruck(point)" class="truck-pin" :src="truckIcon" alt="">
        <span v-else class="pin-dot map-floating-surface">
          <BuyerIcon v-if="!point.kind" name="box" />
          <template v-else>{{ pinGlyph(point) }}</template>
        </span>
        <span class="pin-label map-floating-surface" aria-hidden="true">{{ point.location }}</span>
      </button>
    </template>
    <template v-if="!tracking && size.width">
      <button v-for="{ points: group, anchor } in groups" :key="group.map(point => point.id).join(',')" type="button"
        class="home-pin" :class="[group.length > 1 ? 'clustered' : anchor.tone]"
        :style="{ left: anchor.x + 'px', top: anchor.y + 'px' }"
        :aria-label="group.length > 1 ? '查看同区域的 ' + group.length + ' 个包裹' : anchor.label + ' · ' + anchor.location"
        :aria-pressed="anchor.id === selected"
        @click="openGroup(group, '同一区域的包裹')">
        <b v-if="group.length > 1">{{ group.length }}</b>
        <span v-else class="pin-label map-floating-surface" aria-hidden="true">{{ anchor.label }}</span>
      </button>
      <div class="edge-controls" aria-label="视野外包裹">
        <button v-for="[direction, items] in viewport.outside" :key="direction"
          class="edge-chip map-floating-surface" :class="'edge-' + direction" type="button"
          :aria-label="directions[direction][1] + '有 ' + items.length + ' 个包裹'"
          @click="openGroup(items, directions[direction][1] + '的包裹')">
          <b aria-hidden="true">{{ directions[direction][0] }}</b>
          <span class="edge-label">{{ directions[direction][1] }}</span><span>{{ items.length }} 件</span>
        </button>
      </div>
      <button v-if="points.length" type="button" class="map-all map-floating-surface" @click="showAll">
        <BuyerIcon name="layers" /> 查看全部包裹
      </button>
      <div v-if="!tracking" class="map-zoom" aria-label="地图缩放">
        <button type="button" aria-label="放大地图" title="放大" :disabled="zoomLevel >= 19" @click="zoomBy(1)"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg></button>
        <button type="button" aria-label="缩小地图" title="缩小" :disabled="zoomLevel <= 4" @click="zoomBy(-1)"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14" /></svg></button>
      </div>
      <section v-if="chooser && chooserPoints.length" class="parcel-chooser map-floating-surface" :aria-label="chooser.label"
        @keydown.esc.stop="chooser = undefined">
        <header><strong>{{ chooser.label }} · {{ chooserPoints.length }} 件</strong>
          <button type="button" aria-label="关闭包裹列表" @click="chooser = undefined">×</button>
        </header>
        <button v-for="point in chooserPoints" :key="point.id" type="button" @click="selectParcel(point.id)">
          <strong>{{ point.label }}</strong><small>{{ point.status }} · {{ point.location }}</small>
        </button>
      </section>
    </template>
    <span class="map-source map-floating-surface">{{ useLiveMap ? '高德地图' : loading ? '节点示意图 · 正在加载底图' : '节点示意图' }}<template v-if="tracking"> · 实线已扫描<template v-if="(remaining?.length ?? 0) > 1"> · 虚线待运输</template></template></span>
    <div v-if="!live && mapError" class="map-feedback map-floating-surface" role="status">
      <span>{{ mapError }}</span><button type="button" @click="initialize">重试高德地图</button>
    </div>
    <div v-else-if="live && overlayError" class="map-feedback map-floating-surface" role="status">
      <span>包裹标记或线路绘制失败</span><button type="button" @click="drawPoints">重试绘制</button>
    </div>
    <button v-if="live" type="button" class="map-mode" :aria-pressed="showSchematic" @click="showSchematic = !showSchematic">{{ showSchematic ? '高德底图' : '节点示意图' }}</button>
    <p v-if="!points.length && !loading" class="no-points map-floating-surface">暂无可显示的包裹位置</p>
    <span v-if="useLiveMap && selectedPoint" class="live-location map-floating-surface"><BuyerIcon name="pin" />{{ selectedPoint.location }}</span>
  </div>
</template>

<style scoped>
.overview-map {
  position: relative; isolation: isolate;
  min-height: clamp(312px, 29vw, 400px);
  overflow: hidden; background: #eaf0f6;
  --map-surface: #ffffff; --map-ink: #171b22; --map-muted: #5c6879; --map-line: #e3e7ee;
  --map-pin-ink: #ffffff; --map-glass-rgb: 255 255 255;
}
.tracking-map { min-height: clamp(390px, 44vw, 590px); }
:global(.buyer-ui[data-buyer-theme='dark']) .overview-map {
  --map-surface: #15171a; --map-ink: #e7ecf4; --map-muted: #97a2b2; --map-line: #2b3038;
  --map-pin-ink: #0b0d10; --map-glass-rgb: 21 23 26; background: #111316;
}
.map-art { pointer-events: none; }
.map-art, .live-map { position: absolute; inset: 0; width: 100%; height: 100%; }
.live-map { opacity: 0; pointer-events: none; }
.live-map.ready { opacity: 1; pointer-events: auto; }

/* 白底细边浮层。原先该类没有样式定义，浮层透明、追踪节点呈白点 */
.overview-map :deep(.map-floating-surface) {
  background: rgb(var(--map-glass-rgb) / 94%);
  color: var(--map-ink);
  border: 1px solid var(--map-line);
  border-radius: 8px;
  box-shadow: 0 3px 12px rgb(15 23 42 / 13%);
}

.map-source, .live-location, .no-points { position: absolute; padding: 4px 7px; font-size: 11px; font-weight: 600; }
.map-source { top: 11px; right: 11px; pointer-events: none; }
.live-location { top: 40px; right: 11px; display: flex; align-items: center; gap: 4px; }
.live-location svg { width: 13px; }
.map-feedback { position: absolute; top: 72px; right: 11px; display: flex; align-items: center; gap: 8px; padding: 4px 7px; font-size: 11px; }
.map-feedback button { padding: 3px 5px; color: var(--blue); background: transparent; font-size: inherit; }
.no-points { top: 50%; left: 62%; margin: 0; transform: translate(-50%, -50%); white-space: nowrap; }

/* ---------- 追踪页节点：状态色实心圆，放大 ---------- */
.schematic-pin { position: absolute; display: grid; justify-items: center; padding: 0; border: 0; background: none; transform: translate(-50%, -50%); }
.overview-map :deep(.overview-live-pin) { position: relative; display: grid; place-items: center; padding: 0; border: 0; border-radius: 50%; background: none; line-height: 1; }
.schematic-pin.blue, .overview-map :deep(.overview-live-pin.blue) { --pin-rgb: 59 80 204; }
.schematic-pin.violet, .overview-map :deep(.overview-live-pin.violet) { --pin-rgb: 106 73 172; }
.schematic-pin.green, .overview-map :deep(.overview-live-pin.green) { --pin-rgb: 20 112 69; }
.schematic-pin.orange, .overview-map :deep(.overview-live-pin.orange) { --pin-rgb: 170 66 31; }
.schematic-pin.neutral, .overview-map :deep(.overview-live-pin.neutral) { --pin-rgb: 92 104 121; }
.overview-map :deep(.pin-dot) {
  position: relative; display: grid; place-items: center; width: 34px; height: 34px; border-radius: 50%;
  color: var(--map-pin-ink); background: rgb(var(--pin-rgb));
  border: 2.5px solid var(--map-surface); box-shadow: 0 3px 10px rgb(20 30 55 / 26%);
  font-size: 12px; font-weight: 760;
}
.overview-map :deep(.history .pin-dot), .overview-map :deep(.future .pin-dot) { width: 22px; height: 22px; }
.overview-map :deep(.origin .pin-dot), .overview-map :deep(.destination .pin-dot) { font-size: 12px; font-weight: 800; }
.overview-map :deep(.destination .pin-dot) { border-radius: 10px; }
.overview-map :deep(.latest .pin-dot) { width: 42px; height: 42px; font-size: 15px; }
.overview-map :deep(.truck-pin) { display: block; width: 57px; height: 48px; filter: drop-shadow(0 3px 5px rgb(35 61 186 / 30%)); }
.overview-map :deep(.offset-pin .pin-dot) { translate: 23px 9px; }
.schematic-pin.latest { z-index: 2; }
.schematic-pin.truck-schematic { transform: translate(-50%, -94%); }
.overview-map :deep(.terminal-pin .pin-dot) { border-radius: 11px; }
.overview-map :deep(.pin-dot svg) { width: 17px; }
.schematic-pin[aria-pressed='true'] { z-index: 1; }
.overview-map :deep([aria-pressed='true'] > .pin-dot) { outline: 3px solid rgb(var(--pin-rgb) / 32%); }

/* 最新节点呼吸环 */
.overview-map :deep(.latest .pin-dot)::after {
  content: ""; position: absolute; inset: -4px; border-radius: 50%;
  border: 2px solid rgb(var(--pin-rgb)); opacity: 0; pointer-events: none;
  animation: buyer-pin-ring 2.6s cubic-bezier(.25, .6, .35, 1) infinite;
}

/* 节点标签：黑底白字胶囊，与 demo1 一致 */
.overview-map :deep(.pin-label), .home-pin .pin-label {
  visibility: hidden; pointer-events: none; position: absolute; left: 50%; top: calc(100% + 7px);
  transform: translateX(-50%); padding: 3px 8px; border-radius: 6px;
  background: #1b1e24; color: #fff; border-color: transparent; box-shadow: 0 2px 8px rgb(10 16 28 / 22%);
  white-space: nowrap; font-size: 11px; font-weight: 650; line-height: 1.45;
  max-width: 176px; overflow: hidden; text-overflow: ellipsis;
}
.schematic-pin:is(:hover, :focus-visible, [aria-pressed='true'], .named-schematic) .pin-label,
.overview-map :deep(.overview-live-pin:is(:hover, :focus-visible, .named-pin) .pin-label),
.home-pin:is(:hover, :focus-visible, [aria-pressed='true']) .pin-label { visibility: visible; }

/* ---------- 首页标记：纯色状态圆 + 白边 + 呼吸环 ---------- */
.home-pin {
  --pin-color: #6b7787;
  position: absolute; z-index: 1; display: grid; place-items: center;
  width: 30px; height: 30px; padding: 0; transform: translate(-50%, -50%);
  border: 2.5px solid #fff; border-radius: 50%;
  color: var(--map-pin-ink); background: var(--pin-color);
  box-shadow: 0 2px 8px rgb(15 30 60 / 28%);
  cursor: pointer;
}
.home-pin.blue { --pin-color: var(--blue); }
.home-pin.violet { --pin-color: var(--purple); }
.home-pin.green { --pin-color: var(--green-base); }
.home-pin.orange { --pin-color: var(--orange); }
.home-pin.neutral { --pin-color: #6b7787; }
.home-pin.clustered { --pin-color: #5f6b7d; color: #fff; }
.home-pin b { font-size: 13px; font-weight: 760; }
.home-pin::after {
  content: ""; position: absolute; inset: -3px; border-radius: 50%;
  border: 2px solid var(--pin-color); opacity: 0; pointer-events: none;
  animation: buyer-pin-ring 2.8s cubic-bezier(.25, .6, .35, 1) infinite;
}
.home-pin[aria-pressed='true'] { z-index: 2; }
.home-pin[aria-pressed='true']::after { animation-duration: 1.9s; border-width: 2.5px; }
.home-pin:focus-visible { outline: 2px solid var(--map-ink); outline-offset: 3px; }
@keyframes buyer-pin-ring {
  0% { transform: scale(.9); opacity: .55; }
  68% { transform: scale(1.65); opacity: 0; }
  100% { transform: scale(1.65); opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .home-pin::after, .overview-map :deep(.latest .pin-dot)::after { animation: none; opacity: 0; }
}

/* ---------- 地图控件：白底细边，与 demo1 一致 ---------- */
.map-all, .edge-chip { z-index: 3; position: absolute; display: inline-flex; align-items: center; justify-content: center; gap: 5px; border-radius: 999px; font-size: 11px; font-weight: 650; white-space: nowrap; cursor: pointer; }
.map-all { right: 11px; bottom: 12px; min-height: 32px; padding: 0 10px; }
.map-zoom { position: absolute; right: 11px; bottom: 52px; z-index: 3; display: grid; border: 1px solid var(--map-line); border-radius: 8px; overflow: hidden; background: rgb(var(--map-glass-rgb) / 94%); box-shadow: 0 3px 12px rgb(15 23 42 / 13%); }
.map-zoom button { display: grid; place-items: center; width: 31px; height: 31px; padding: 0; border: 0; border-bottom: 1px solid var(--map-line); background: none; color: var(--map-ink); cursor: pointer; }
.map-zoom button:last-child { border-bottom: 0; }
.map-zoom button:hover:not(:disabled) { background: var(--field); }
.map-zoom button:disabled { opacity: 0.38; cursor: default; }
.map-zoom svg { width: 15px; height: 15px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; }
.map-all svg { width: 14px; }
.map-all:hover { background: var(--field); }
.edge-controls { position: absolute; inset: 64px 10px 50px var(--edge-left, 10px); pointer-events: none; z-index: 3; }
.edge-chip { pointer-events: auto; min-height: 27px; padding: 0 10px; font-weight: 650; }
.overview-map .edge-chip:hover { background: var(--field); color: var(--map-ink); }
.overview-map .edge-chip:active { background: var(--selected, var(--field)); }
.edge-chip b { font-size: 12px; }
.edge-nw, .edge-n, .edge-ne { top: 0; }
.edge-sw, .edge-s, .edge-se { bottom: 0; }
.edge-w, .edge-e { top: 50%; transform: translateY(-50%); }
.edge-n, .edge-s { left: 50%; transform: translateX(-50%); }
.edge-nw, .edge-w, .edge-sw { left: 0; }
.edge-ne, .edge-e, .edge-se { right: 0; }

.parcel-chooser { position: absolute; right: 11px; bottom: 52px; z-index: 4; width: min(236px, 75%); max-height: calc(100% - 105px); overflow: auto; padding: 8px; font-size: 12px; }
.parcel-chooser header { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 2px 4px 6px; }
.parcel-chooser header strong { font-weight: 700; }
.parcel-chooser header button { border: 0; background: none; color: var(--map-muted); padding: 0 2px; font-size: 15px; cursor: pointer; }
.parcel-chooser > button { display: grid; justify-items: start; gap: 2px; width: 100%; padding: 7px 6px; border: 0; border-top: 1px solid var(--map-line); background: none; text-align: left; cursor: pointer; color: inherit; }
.parcel-chooser > button:hover { background: var(--field); }
.parcel-chooser > button strong { font-size: 12px; font-weight: 680; }
.parcel-chooser small { color: var(--map-muted); font-size: 11px; }

:global(.buyer-ui) .overview-map .map-mode { white-space: nowrap; line-height: 1.4; min-height: 0; height: auto; border-radius: 999px; }

@container (max-width: 560px) { .edge-label { display: none; } }
.overview-map { container-type: inline-size; }
@media (max-width: 820px) { .overview-map { min-height: 260px; } .tracking-map { min-height: 310px; } .no-points { left: 50%; } }
</style>
