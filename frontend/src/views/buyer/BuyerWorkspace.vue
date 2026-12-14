<script setup lang="ts">
defineProps<{ title: string; description: string; width?: 'wide' | 'compact' | 'form'; eyebrow?: string }>()
</script>
<template>
  <section class="buyer-workspace" :data-width="width">
    <slot name="before" />
    <header class="buyer-workspace-heading">
      <div><p v-if="eyebrow" class="buyer-eyebrow">{{ eyebrow }}</p><h1>{{ title }}</h1><p>{{ description }}</p></div>
      <div v-if="$slots.actions" class="buyer-workspace-actions"><slot name="actions" /></div>
    </header>
    <div class="buyer-workspace-main"><slot /></div>
  </section>
</template>
