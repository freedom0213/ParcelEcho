<script setup lang="ts">
defineProps<{ status: string }>()
const tones: Record<string, string> = {
  待核实: 'waiting', 核实中: 'working', 待买家确认: 'action', 待买家补充: 'action', 已解决: 'resolved',
}
const labels: Record<string, string> = {
  待核实: '待受理', 核实中: '处理中', 待买家确认: '待我确认', 待买家补充: '待我补充', 已解决: '已完成',
}
</script>

<template><span class="ticket-badge" :class="tones[status]">{{ labels[status] || status }}</span></template>

<style scoped>
.ticket-badge { display:inline-flex; align-items:center; gap:5px; width:max-content; padding:3px 8px; border-radius:6px; color:var(--subtle); background:var(--soft); font-size:12px; font-weight:700; white-space:nowrap; }
.ticket-badge::before { content:''; width:6px; height:6px; border-radius:50%; background:currentColor; }
.waiting { color:var(--purple); background:var(--soft); }
.working { color:var(--blue); background:var(--soft); }
.action { color:var(--orange); background:var(--soft); }
.resolved { color:var(--green); background:var(--soft); }
</style>
