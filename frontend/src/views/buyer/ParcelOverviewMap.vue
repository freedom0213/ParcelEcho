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
const loading = ref(true)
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
  if (live.value) return projected.value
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
    <div ref="canvas" class="live-map" :class="{ ready: live }" :aria-hidden="!live" :inert="!live"></div>
    <template v-if="!live">
      <svg class="map-art" viewBox="0 0 1120 370" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <pattern id="parcel-streets" width="122" height="82" patternUnits="userSpaceOnUse" patternTransform="rotate(-15)">
            <path d="M0 1h122M0 41h122M1 0v82M63 0v82M91 0v40M30 41v41" fill="none" stroke="#fff" stroke-width="2"/>
            <path d="M10 9h42v23H10zM39 50h18v23H39zM72 48h39v25H72z" fill="#e9eef0" stroke="#ecf0f2"/>
          </pattern>
        </defs>
        <path d="M0 0H1120V370H0z" fill="#edf2f4"/>
        <path d="M0 0H1120V370H0z" fill="url(#parcel-streets)"/>
        <path d="M95 247q57-44 106-27l59 37-41 51-88 18-45-41zM567 34l58-21 73 27-11 44-69 17-62-26zM932 280l61-60 50 4 22 42-23 54-75 15zM335 124l43-36 60 8 15 46-36 26-62-5z" fill="#dfece5"/>
        <path d="M-15 98C138 107 234 90 350 53S596 59 728 111s218 39 417-4M-60 338C195 229 254 213 473 232s421 96 679-18M224-30c-9 76 26 141 63 204s36 131 16 232M834-25c-27 111-111 156-177 207S573 269 546 403M1051-24c-101 98-100 174-94 229s-29 116-88 173" fill="none" stroke="#dce4e8" stroke-width="8"/>
        <path d="M-15 98C138 107 234 90 350 53S596 59 728 111s218 39 417-4M-60 338C195 229 254 213 473 232s421 96 679-18M224-30c-9 76 26 141 63 204s36 131 16 232M834-25c-27 111-111 156-177 207S573 269 546 403M1051-24c-101 98-100 174-94 229s-29 116-88 173" fill="none" stroke="#fff" stroke-width="5"/>
        <path d="M437-29c73 23 111 49 114 80 4 47-151 58-177 105-23 42 47 81 132 90 106 14 217-34 290-19 54 11 66 71 116 101 54 32 131 20 221-12" fill="none" stroke="#d5e8fa" stroke-width="28"/>
        <path d="M437-29c73 23 111 49 114 80 4 47-151 58-177 105-23 42 47 81 132 90 106 14 217-34 290-19 54 11 66 71 116 101 54 32 131 20 221-12" fill="none" stroke="#dcecfb" stroke-width="19"/>
      </svg>
      <svg v-if="tracking" class="map-art" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <polyline :points="schematicRemaining.map(({ x, y }) => x + ',' + y).join(' ')" fill="none" stroke="#91a6ee" stroke-width="3" stroke-dasharray="6 5" vector-effect="non-scaling-stroke" />
        <polyline :points="schematicTrail.map(({ x, y }) => x + ',' + y).join(' ')" fill="none" stroke="#3154dc" stroke-width="3" vector-effect="non-scaling-stroke" />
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
        class="home-pin" :class="[anchor.tone, { clustered: group.length > 1 }]"
        :style="{ left: anchor.x + 'px', top: anchor.y + 'px' }"
        :aria-label="group.length > 1 ? '查看同区域的 ' + group.length + ' 个包裹' : anchor.label + ' · ' + anchor.location"
        :aria-pressed="anchor.id === selected"
        @click="openGroup(group, '同一区域的包裹')">
        <b v-if="group.length > 1">{{ group.length }}</b>
        <img v-else :src="truckIcon" alt="">
        <span v-if="group.length === 1" class="pin-label map-floating-surface" aria-hidden="true">{{ anchor.location }}</span>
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
    <span class="map-source map-floating-surface">{{ live ? '高德地图' : loading ? '节点示意图 · 正在加载底图' : '节点示意图' }}<template v-if="tracking"> · 实线已扫描<template v-if="(remaining?.length ?? 0) > 1"> · 虚线待运输</template></template></span>
    <div v-if="!live && mapError" class="map-feedback map-floating-surface" role="status">
      <span>{{ mapError }}</span><button type="button" @click="initialize">重试高德地图</button>
    </div>
    <div v-else-if="live && overlayError" class="map-feedback map-floating-surface" role="status">
      <span>包裹标记或线路绘制失败</span><button type="button" @click="drawPoints">重试绘制</button>
    </div>
    <p v-if="!points.length && !loading" class="no-points map-floating-surface">暂无可显示的包裹位置</p>
    <span v-if="live && selectedPoint" class="live-location map-floating-surface"><BuyerIcon name="pin" />{{ selectedPoint.location }}</span>
  </div>
</template>

<style scoped>
.overview-map { position:relative; isolation:isolate; min-height:clamp(312px,29vw,400px); overflow:hidden; background:#edf2f4; }
.tracking-map { min-height:clamp(390px,44vw,590px); }
.map-art { pointer-events:none; }
.map-art,.live-map { position:absolute; inset:0; width:100%; height:100%; }
.live-map { opacity:0; pointer-events:none; }
.live-map.ready { opacity:1; pointer-events:auto; }
.map-source,.live-location,.no-points { position:absolute; padding:4px 7px; border-radius:5px; color:#263650; font-size:11px; --map-glass-shadow:0 2px 9px #263d5d1a; }
.map-source { top:11px; right:11px; }
.live-location { top:38px; right:11px; display:flex; align-items:center; gap:4px; }
.live-location svg { width:14px; }
.map-feedback { position:absolute; top:72px; right:11px; display:flex; align-items:center; gap:8px; padding:4px 7px; border-radius:6px; color:#263650; font-size:11px; }
.map-feedback button { padding:3px 5px; color:#284bdd; background:transparent; font-size:inherit; }
.no-points { top:50%; left:62%; margin:0; transform:translate(-50%,-50%); white-space:nowrap; }
.schematic-pin { position:absolute; display:grid; justify-items:center; padding:0; border:0; background:none; transform:translate(-50%,-50%); }
:deep(.overview-live-pin) { position:relative; display:grid; place-items:center; padding:0; border:0; border-radius:50%; background:none; line-height:1; }
.schematic-pin.blue,:deep(.overview-live-pin.blue) { --pin-rgb:49 84 220; }
.schematic-pin.violet,:deep(.overview-live-pin.violet) { --pin-rgb:112 73 188; }
.schematic-pin.green,:deep(.overview-live-pin.green) { --pin-rgb:25 129 95; }
.schematic-pin.orange,:deep(.overview-live-pin.orange) { --pin-rgb:186 92 35; }
.schematic-pin.neutral,:deep(.overview-live-pin.neutral) { --pin-rgb:82 99 128; }
:deep(.pin-dot) { display:grid; place-items:center; width:31px; height:31px; border-radius:50%; color:white; --map-glass-rgb:var(--pin-rgb); --map-glass-alpha:75%; --map-glass-shadow:0 3px 8px #283d6742; }
:deep(.history .pin-dot),:deep(.future .pin-dot) { width:17px; height:17px; line-height:1; }
:deep(.future .pin-dot) { --map-glass-rgb:75 99 181; }
:deep(.origin .pin-dot),:deep(.destination .pin-dot) { font-size:11px; font-weight:800; }
:deep(.destination .pin-dot) { border-radius:8px; }
:deep(.truck-pin) { display:block; width:57px; height:48px; filter:drop-shadow(0 3px 5px #233dba50); }
:deep(.latest[aria-pressed='true'] .truck-pin) { filter:drop-shadow(0 0 5px #567affa0); }
:deep(.offset-pin .pin-dot) { translate:23px 9px; }
.schematic-pin.latest { z-index:2; }
.schematic-pin.truck-schematic { transform:translate(-50%,-94%); }
:deep(.latest .pin-dot) { width:38px; height:38px; font-size:15px; font-weight:800; }
:deep(.terminal-pin .pin-dot) { border-radius:11px; }
.pin-dot svg { width:17px; }
.schematic-pin[aria-pressed='true'] { z-index:1; }
:deep([aria-pressed='true'] > .pin-dot) { outline:3px solid rgb(var(--pin-rgb) / 32%); }
:deep(.pin-label) { visibility:hidden; pointer-events:none; position:absolute; left:50%; top:calc(100% + 5px); transform:translateX(-50%); padding:3px 6px; border-radius:5px; color:#263650; white-space:nowrap; font-size:11px; font-weight:700; line-height:1.4; --map-glass-shadow:0 3px 8px #273b6020; }
.schematic-pin:is(:hover,:focus-visible,[aria-pressed='true'],.named-schematic) .pin-label,
:deep(.overview-live-pin:is(:hover,:focus-visible,.named-pin) .pin-label),
.home-pin:is(:hover,:focus-visible,[aria-pressed='true']) .pin-label { visibility:visible; }
:deep(.pin-label) { max-width:156px; overflow:hidden; text-overflow:ellipsis; }
.home-pin { position:absolute; z-index:1; display:grid; place-items:center; width:34px; height:34px; padding:0; transform:translate(-50%,-50%); border:2px solid white; border-radius:50%; color:#2949b9; background:#e9efff; box-shadow:0 3px 8px #18305b38; }
.home-pin.violet { background:#e9dbff; color:#673dac; }
.home-pin.green { background:#d0f2e3; color:#126e4d; }
.home-pin.orange { background:#ffe4c7; color:#9b4714; }
.home-pin img { width:29px; height:25px; }
.home-pin.clustered b { font-size:13px; }
.home-pin[aria-pressed='true'],.home-pin:hover { z-index:2; outline:2px solid #3959dd; outline-offset:2px; }
.map-all,.edge-chip { z-index:3; position:absolute; display:flex; align-items:center; justify-content:center; gap:5px; padding:4px 8px; color:#1e365f; border-radius:8px; font-size:11px; font-weight:700; white-space:nowrap; --map-glass-alpha:78%; }
.map-all { right:11px; bottom:12px; min-height:31px; }
.map-all svg { width:14px; }
.edge-controls { position:absolute; inset:70px 9px 48px var(--edge-left, 9px); pointer-events:none; z-index:3; }
.edge-chip { pointer-events:auto; }
.edge-nw,.edge-n,.edge-ne { top:0; }
.edge-sw,.edge-s,.edge-se { bottom:0; }
.edge-w,.edge-e { top:50%; transform:translateY(-50%); }
.edge-n,.edge-s { left:50%; transform:translateX(-50%); }
.edge-nw,.edge-w,.edge-sw { left:0; }
.edge-ne,.edge-e,.edge-se { right:0; }
.parcel-chooser { position:absolute; right:11px; bottom:50px; z-index:4; width:min(230px,75%); max-height:calc(100% - 105px); overflow:auto; padding:8px; border-radius:12px; color:#1e365f; font-size:12px; --map-glass-alpha:94%; }
.parcel-chooser header { display:flex; align-items:center; justify-content:space-between; gap:5px; }
.parcel-chooser button { color:#2245bd; padding:4px 7px; }
.parcel-chooser > button { display:grid; justify-items:start; width:100%; margin-top:5px; text-align:left; }
.parcel-chooser small { color:#52607a; }
@container (max-width: 560px) { .edge-label { display:none; } }
.overview-map { container-type:inline-size; }
@media(max-width:820px) { .overview-map { min-height:260px; } .tracking-map { min-height:310px; } .no-points { left:50%; } }
</style>
