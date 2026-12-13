<script setup lang="ts">
import SupportOrderRecord from './SupportOrderRecord.vue'

defineProps<{ number: string }>()
</script>

<template>
  <article class="lookup-record">
    <SupportOrderRecord :key="number" :number="number" />
  </article>
</template>
