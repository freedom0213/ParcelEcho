<script setup lang="ts">
import type { TrackingEvent } from '../api/client'
defineProps<{ events: TrackingEvent[]; interactive?: boolean; selected?: number }>()
defineEmits<{ select: [event: TrackingEvent] }>()
</script>
<template><section aria-labelledby="timeline-title">
  <header><h2 id="timeline-title">物流时间线</h2><small>{{ events.length }} 条记录</small></header>
  <ol v-if="events.length">
    <li v-for="(event, i) in events" :key="event.sequence" :data-scan="event.sequence"
      :class="{ latest: i === 0, selected: selected === event.sequence }">
      <span class="dot" aria-hidden="true"></span><div class="entry" :class="{ locatable: interactive && event.coordinates }"
        @click="interactive && event.coordinates && $emit('select', event)">
        <time :datetime="event.occurred_at">{{ event.occurred_at.slice(5,16).replace('T',' ') }}</time>
        <h3>{{ event.status }} · {{ event.location }}</h3>
        <p>{{ event.description }}</p><small>{{ event.source }}</small>
        <button v-if="interactive && event.coordinates" type="button" class="locate"
          :aria-label="'在地图上定位：' + event.status + ' · ' + event.location"
          :aria-pressed="selected === event.sequence" @click.stop="$emit('select', event)">地图定位</button>
      </div>
    </li>
  </ol><p v-else>该订单暂无物流记录。</p>
</section></template>
<style scoped>
header { display:flex; align-items:baseline; justify-content:space-between; margin-bottom:14px; }
ol { padding:0; margin:0; list-style:none; }
li { position:relative; padding:0 0 12px 25px; }
li:not(:last-child)::before { content:''; width:2px; background:#cfdacb; position:absolute; top:24px; left:6px; bottom:-18px; }
.dot { position:absolute; z-index:1; left:1px; top:18px; width:12px; height:12px; border:2px solid #819787; background:#f6f7f1; border-radius:50%; }
.latest .dot { background:var(--green); border-color:var(--green); }
.entry { padding:12px 15px; border:1px solid var(--line); border-radius:10px; background:#fffefa; }
.locate { position:relative; display:inline-flex; margin-left:6px; padding:1px 5px; border-radius:5px; color:#284bdd; font-size:11px; }
.locatable { cursor:pointer; }
.latest .entry { border-color:#81a58b; background:#eff5ec; }
time { font-variant-numeric:tabular-nums; color:var(--muted); font-size:13px; } h3 { margin:3px 0; }
p { margin:5px 0; font-size:14px; } small { font-size:12px; }
</style>
