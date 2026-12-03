<!-- Adapted from TailAdmin Vue MetricCard.vue (MIT). -->
<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'

defineProps<{ title: string; value: number; to: RouteLocationRaw }>()
</script>

<template>
  <RouterLink :to="to" class="support-card support-metric">
    <span class="support-metric-icon" aria-hidden="true"><slot name="icon" /></span>
    <div class="support-metric-value"><span>{{ title }}</span><strong>{{ value }}</strong></div>
    <span class="support-metric-arrow" aria-hidden="true">↗</span>
  </RouterLink>
</template>
