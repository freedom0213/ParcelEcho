<script setup lang="ts">
import { computed } from 'vue'
import type { TrackingEvent } from '../api/client'

const props = defineProps<{ events: TrackingEvent[] }>()
const latest = computed(() => props.events[0])
// 同一站点可以有多次扫描。底图画一次节点，当前状态始终取最新事件。
const located = computed(() => [...props.events].reverse().filter(
  e => e.map_x !== null && e.map_y !== null,
))
const path = computed(() => located.value.map(e => e.map_x + ',' + e.map_y).join(' '))
</script>
<template>
  <section class="map-card" aria-labelledby="shipment-map-title">
    <div class="map-head"><h2 id="shipment-map-title">运输路线</h2><small>本地示意图</small></div>
    <svg viewBox="0 0 400 260" role="img" :aria-label="'模拟物流路线，最新记录：' + (latest?.location ?? '暂无记录')">
      <defs>
        <pattern id="blocks" width="70" height="49" patternUnits="userSpaceOnUse" patternTransform="rotate(-16 200 130)">
          <rect x="3" y="3" width="38" height="20" rx="2" fill="#e0dfd3"/>
          <rect x="44" y="3" width="22" height="42" rx="2" fill="#dfdfd2"/>
          <rect x="3" y="26" width="38" height="19" rx="2" fill="#e6e4d8"/>
        </pattern>
      </defs>
      <rect width="400" height="260" fill="#f4f2e7"/>
      <rect width="400" height="260" fill="url(#blocks)"/>
      <path d="M-10 24 Q60 63 92 48 T185 8 L170 -8 H-10Z M295 187 Q323 162 361 175 L402 191 V259 H339Z" fill="#c7d9bd"/>
      <path d="M76 -12 C200 64 143 126 221 174 S302 212 321 276" fill="none" stroke="#b7d5d5" stroke-width="23"/>
      <g fill="none" stroke="#faf9ef" stroke-width="9"><path d="M-20 200 L103 170 L167 175 L251 105 L420 72"/><path d="M45 -10 L90 90 L86 157 L155 270"/><path d="M-10 84 L150 66 L264 28 L409 30"/></g>
      <polyline v-if="located.length" :points="path" fill="none" stroke="#fffefa" stroke-width="7" stroke-linejoin="round"/>
      <polyline :points="path" fill="none" stroke="#277252" stroke-width="3.5" stroke-linejoin="round"/>
      <circle v-for="e in located" :key="e.sequence" :cx="e.map_x!" :cy="e.map_y!" r="4.5" fill="#fffdf5" stroke="#277252" stroke-width="2"/>
      <g v-if="latest && latest.map_x !== null && latest.map_y !== null" :transform="'translate(' + latest.map_x + ',' + latest.map_y + ')'" data-current-marker>
        <circle r="14" fill="#176748" opacity=".18"/><circle r="7.5" fill="#176748" stroke="#fff" stroke-width="3"/>
        <g :transform="'translate(' + (latest.map_x > 280 ? -90 : 10) + ',-28)'">
          <rect width="83" height="22" rx="5" fill="#1d4e3b"/>
          <text x="41.5" y="15" text-anchor="middle" font-size="11" fill="#fff">{{ latest.location }}</text>
        </g>
      </g>
    </svg>
    <div class="map-caption" v-if="latest"><small>最后记录地点</small><strong>{{ latest.location }}</strong>
      <time :datetime="latest.occurred_at">{{ latest.occurred_at.slice(0,16).replace('T',' ') }}（北京时间）</time>
      <small v-if="latest.map_x === null || latest.map_y === null">此地点暂无地图坐标</small>
    </div>
    <p v-else class="map-caption">暂无位置记录</p>
  </section>
</template>
<style scoped>
.map-card { min-width:0; overflow:hidden; background:#fffefa; border:1px solid var(--line); border-radius:14px; align-self:start; }
.map-head,.map-caption { padding:16px 18px; }
.map-head { display:flex; align-items:center; justify-content:space-between; gap:8px; }
svg { display:block; width:100%; height:auto; border-block:1px solid var(--line); }
.map-caption { display:grid; gap:3px; } .map-caption strong { font-size:19px; }
.map-caption time { color:var(--muted); font-size:13px; }
</style>
