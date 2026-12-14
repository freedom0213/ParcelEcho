<script setup lang="ts">
defineProps<{ name: string }>()
const paths: Record<string,string> = {
  home:'M3 10.5 10.6 4a2.2 2.2 0 0 1 2.8 0l7.6 6.5V19a2 2 0 0 1-2 2h-4.5v-7h-5v7H5a2 2 0 0 1-2-2z',
  tickets:'M3 13 6.2 5.4A2 2 0 0 1 8 4.2h8a2 2 0 0 1 1.8 1.2L21 13v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M3 13h5.2l1.6 3h4.4l1.6-3H21',
  orders:'M12 2 21 7v10l-9 5-9-5V7z M3.5 7.3 12 12l8.5-4.7M12 12v9M7.5 4.5l9 5',
  parcels:'M2.5 16V6q0-1 1-1H14v11.5H9M14 9h4l3.5 4v3.5H20m-4 0h-2 M9 17a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 1 1 4.6 0 M20 17a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 1 1 4.6 0',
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
  calendar:'M6 4v4m12-4v4M3 10h18M5 6h14q2 0 2 2v11q0 2-2 2H5q-2 0-2-2V8q0-2 2-2z',
  message:'M4 4h16v12H9l-5 4z',
  follow:'M12 22s7-7 7-13a7 7 0 1 0-14 0c0 6 7 13 7 13zm0-10a3 3 0 1 1 0-6 3 3 0 1 1 0 6z',
  bolt:'m14 2-9 12h6l-1 8 9-12h-6z',
  check:'m4 12 5 5L20 6',
}
</script>

<template>
  <svg class="desk-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path :d="paths[name]" /></svg>
</template>
