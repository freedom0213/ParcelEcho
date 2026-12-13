<script setup lang="ts">
import { ticketTone } from './ticketQueue'

defineProps<{ field: string; value: string }>()
</script>

<template>
  <span v-if="field === 'status' && value !== 'all_values'" class="status-dot"
    :data-tone="ticketTone(value)" aria-hidden="true" />
  <span v-else-if="field === 'priority' && value !== 'all_values'" class="priority-bars"
    :data-level="value" aria-hidden="true"><i></i><i></i><i></i></span>
</template>

<style scoped>
.status-dot,.priority-bars { flex: none; }
.status-dot {
  display: inline-block; width: 8px; height: 8px; border-radius: 50%;
  background: var(--dot,var(--muted));
}
[data-tone=amber] { --dot: #eb941d; }
[data-tone=blue] { --dot: #5586f6; }
[data-tone=green] { --dot: #13ae8b; }
[data-tone=violet] { --dot: #a17be9; }
.priority-bars { display: inline-flex; align-items: end; gap: 2px; color: #e3a334; }
.priority-bars i { background: currentColor; width: 3px; height: 5px; }
.priority-bars i:nth-child(2) { height: 9px; }
.priority-bars i:last-child { height: 13px; }
[data-level=高] { color: #f16140; }
[data-level=低] { color: var(--muted); }
[data-level=低] i + i,[data-level=普通] i:last-child { background: var(--edge); }
</style>
