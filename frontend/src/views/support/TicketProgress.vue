<script setup lang="ts">
import { computed } from 'vue'
import { ticketTime, type TicketEvent, type ReplyPublication } from '../../api/client'

const props = defineProps<{ events: TicketEvent[]; publications?: ReplyPublication[] }>()
const messageTypes = {
  buyer_message: { role: 'buyer', label: '买家留言' },
  reopen_requested: { role: 'buyer', label: '买家 · 申请重新开启' },
  reply: { role: 'support', label: '客服回复' },
  reopened: { role: 'support', label: '客服 · 批准重新开启' },
  reopen_rejected: { role: 'support', label: '客服 · 拒绝重新开启' },
} satisfies Record<string, { role: string; label: string }>
const publicationsByEvent = computed(() => new Map(props.publications?.map(entry => [entry.event_id, entry])))
const progress = computed(() => props.events.map(event => ({
  event,
  publication: publicationsByEvent.value.get(event.id),
  ...(messageTypes[event.kind as keyof typeof messageTypes] ?? { role: 'system', label: '系统事件' }),
})))
</script>

<template>
  <ol v-if="progress.length" class="public-progress" role="list">
    <li v-for="{ event, role, label, publication } in progress" :key="event.id"
      :id="'ticket-event-' + event.id" class="public-progress-item" :data-role="role" tabindex="-1">
      <span class="public-progress-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
          <path v-if="role === 'buyer'" d="M4 5h16v11H9l-5 4zm4 4h8m-8 3h5" />
          <path v-else-if="role === 'support'" d="M4 13v-2a8 8 0 0 1 16 0v4a5 5 0 0 1-5 5h-3M4 12h3v5H5a1 1 0 0 1-1-1zm16 0h-3v5h2a1 1 0 0 0 1-1z" />
          <path v-else d="M7 4h10v16H7zM10 8h4m-4 4h4m-4 4h3" />
        </svg>
      </span>
      <div class="public-progress-content">
        <div class="public-progress-header">
          <strong>{{ label }}<template v-if="publication"> · {{ publication.published_by.display_name }}</template></strong>
          <time :datetime="event.occurred_at">{{ ticketTime(event.occurred_at) }}</time>
        </div>
        <p>{{ event.text }}</p>
      </div>
    </li>
  </ol>
  <p v-else class="muted">暂无公开处理进度。</p>
</template>

<style scoped>
.public-progress {
  display: grid; gap: 10px; margin: 13px 0 0; padding: 0; list-style: none;
}
.public-progress-item {
  --event-bg: #eef1f5; --event-icon: #e3e8ef; --event-accent: #4e5c71; --event-line: #dfe5ed;
  position: relative; display: grid; grid-template-columns: 30px minmax(0, 1fr); gap: 10px; align-items: start;
}
.public-progress-item[data-role='buyer'] {
  --event-bg: #faf1e8; --event-icon: #f4e5d7; --event-accent: #83512d; --event-line: #ede2d7;
}
.public-progress-item[data-role='support'] {
  --event-bg: #edf3fb; --event-icon: #dfeafb; --event-accent: #335785; --event-line: #dde7f4;
}
.public-progress-item:not(:last-child)::after {
  content: ''; position: absolute; inset: 31px auto -9px 14px; width: 1px; background: #d4deeb;
}
.public-progress-icon {
  display: grid; place-items: center; width: 30px; height: 30px; margin-top: 6px;
  border-radius: 8px; background: var(--event-icon); color: var(--event-accent); z-index: 1;
}
.public-progress-icon svg { width: 17px; height: 17px; }
.public-progress-content {
  min-width: 0; padding: 9px 12px; border: 1px solid var(--event-line); border-radius: 9px; background: var(--event-bg);
}
.public-progress-header { display: flex; align-items: baseline; flex-wrap: wrap; gap: 3px 12px; }
.public-progress-header strong { color: var(--event-accent); font-size: 13px; font-weight: 650; }
.public-progress-header time { color: var(--staff-muted); font-size: 12px; font-variant-numeric: tabular-nums; }
.public-progress-content p { margin: 3px 0 0; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
