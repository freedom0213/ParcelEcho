<script setup lang="ts">
defineProps<{ label: string }>()
</script>

<template>
  <div class="staff-loading" role="status">
    <span>{{ label }}</span>
    <div class="staff-skeleton" aria-hidden="true"><i></i><i></i><i></i></div>
  </div>
</template>
