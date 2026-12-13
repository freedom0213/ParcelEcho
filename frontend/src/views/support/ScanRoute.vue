<script setup lang="ts">
import { computed } from 'vue'
import type { TrackingEvent } from '../../api/client'
import DeskIcon from './DeskIcon.vue'

const props = defineProps<{ scans: (TrackingEvent & { coordinates: [number, number] })[]; selected: number }>()
defineEmits<{ select: [sequence: number]; step: [sequence: number] }>()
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
</script>

<template>
  <section id="parcel-map" aria-label="扫描路线示意图">
    <div class="route-plot">
      <svg viewBox="0 0 160 100" aria-hidden="true">
        <polyline :points="points.map(p => p.x + ',' + p.y).join(' ')" vector-effect="non-scaling-stroke" />
      </svg>
      <button v-for="{ scan, x, y } in points" :key="scan.sequence" type="button" class="scan-pin"
        :style="{ left: x / 1.6 + '%', top: y + '%' }" :aria-pressed="scan.sequence === selected"
        :title="'扫描 #' + scan.sequence + ' · ' + scan.location" @click="$emit('select', scan.sequence)" />
      <span>扫描路线示意图 · {{ index + 1 }} / {{ scans.length }}</span>
    </div>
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
.route-plot {
  position: relative; aspect-ratio: 1.6; background: radial-gradient(var(--edge) 1px, transparent 1.1px) 0 0 / 15px 15px var(--soft);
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
.route-selection { margin-top: 8px; display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; text-align: center; font-size: 13px; }
.desk .route-selection button { display: grid; place-items: center; min-height: 0; padding: 0; border: 0; background: none; border-radius: 6px; }
.desk .route-selection button:hover:not(:disabled) { background: var(--hover); }
.desk .route-selection button:disabled { opacity: .35; }
</style>
