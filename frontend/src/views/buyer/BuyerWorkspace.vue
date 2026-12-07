<script setup lang="ts">
defineProps<{ title: string; description: string; width?: 'wide' | 'compact' }>()
</script>

<template>
  <section class="buyer-workspace" :data-width="width">
    <header class="buyer-workspace-heading">
      <div><h1>{{ title }}</h1><p>{{ description }}</p></div>
      <div v-if="$slots.actions" class="buyer-workspace-actions"><slot name="actions" /></div>
    </header>
    <div class="buyer-workspace-main"><slot /></div>
  </section>
</template>

<style scoped>
.buyer-workspace { --workspace-max:1360px; width:min(100%,var(--workspace-max)); margin-inline:auto; padding:24px clamp(16px,2.3vw,36px) 30px; color:#162039; }
.buyer-workspace[data-width=wide] { --workspace-max:1540px; }
.buyer-workspace[data-width=compact] { --workspace-max:1140px; }
.buyer-workspace-heading { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:16px; }
.buyer-workspace-heading h1 { margin:0 0 4px; font-size:1.75rem; font-weight:800; line-height:1.24; overflow-wrap:anywhere; }
.buyer-workspace-heading p { margin:0; color:#52617d; font-size:13px; }
.buyer-workspace-actions { display:flex; gap:8px; flex-wrap:wrap; }
.buyer-workspace-main { min-width:0; container-type:inline-size; }
</style>
