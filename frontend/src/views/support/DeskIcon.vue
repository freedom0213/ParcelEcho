<script setup lang="ts">
defineProps<{ name: string }>()
const paths: Record<string,string> = {
  home:'M3 4h7v9H3z M14 4h7v5h-7z M3 17h7v4H3z M14 13h7v8h-7z',
  tickets:'M3 5h18v4a3 3 0 0 0 0 6v4H3v-4a3 3 0 0 0 0-6z M15 5v2m0 4v2m0 4v2',
  orders:'M5 3h14v18l-3-2-4 2-4-2-3 2z M9 8h6m-6 5h4',
  parcels:'M2 6h12v11H8m-4 0H2V6m12 3h4l4 5v3h-2m-4 0h-2 M8 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0 M20 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
  documents:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0m-2 5 6 6',
  assistant:'M3 12h4l3-8 4 16 3-8h4',
  prompts:'m4 6 6 6-6 6m9 0h7',
  model:'M4 7l8-4 8 4-8 4z M4 12l8 4 8-4 M4 17l8 4 8-4',
  guide:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4 3q-1 .5-1 2m0 3h.01',
  panel:'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2 M9 4v16',
  moon:'M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  system:'M3 4h18v13H3z M12 17v4m-4 0h8',
  right:'m9 6 6 6-6 6', left:'m15 6-6 6 6 6', down:'m6 9 6 6 6-6',
  close:'M6 6l12 12M6 18 18 6', refresh:'M20 10a8 8 0 1 0-1 7M20 4v6h-6',
  filter:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  sort:'M3 6h12M3 12h9m-9 6h6m9-11v13m-4-4 4 4 4-4',
  user:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21a8 6 0 0 1 16 0',
  check:'m4 12 5 5L20 6',
}
</script>

<template>
  <svg class="desk-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]" /></svg>
</template>
