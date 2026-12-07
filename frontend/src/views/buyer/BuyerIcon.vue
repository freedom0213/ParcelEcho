<script setup lang="ts">
defineProps<{ name: string }>()
</script>

<template>
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path v-if="name === 'home'" d="m3 10 9-7 9 7v9a2 2 0 0 1-2 2h-3v-6H8v6H5a2 2 0 0 1-2-2z" />
    <path v-else-if="name === 'box'" d="m12 3 9 5v8l-9 5-9-5V8zM3 8l9 5 9-5m-9 5v8M7.5 5.5l9 5" />
    <path v-else-if="name === 'pin'" d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0ZM12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z" />
    <path v-else-if="name === 'spark'" d="M10 2c1.2 5.5 2.5 6.8 8 8-5.5 1.2-6.8 2.5-8 8-1.2-5.5-2.5-6.8-8-8 5.5-1.2 6.8-2.5 8-8Zm9 12v6m-3-3h6" />
    <path v-else-if="name === 'ticket'" d="M4 5h16a1 1 0 0 1 1 1v3a3 3 0 1 0 0 6v3a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-3a3 3 0 1 0 0-6V6a1 1 0 0 1 1-1Zm11 2v2m0 2v2m0 2v2" />
    <path v-else-if="name === 'bell'" d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Zm-8 12a2 2 0 0 0 4 0" />
    <path v-else-if="name === 'truck'" d="M3 5h12v12H3zM15 9h4l3 4v4h-7M7 17m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0m12 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0" />
    <path v-else-if="name === 'check'" d="M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Zm-14 0 3 3 5-6" />
    <path v-else-if="name === 'alert'" d="M10.3 4.2 2.6 18a1.8 1.8 0 0 0 1.6 2.7h15.6a1.8 1.8 0 0 0 1.6-2.7L13.7 4.2a2 2 0 0 0-3.4 0ZM12 9v4m0 3v.1" />
    <path v-else-if="name === 'arrow'" d="M4 12h15m-6-6 6 6-6 6" />
    <path v-else-if="name === 'search'" d="M15.5 15.5 21 21m-3-10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z" />
    <path v-else-if="name === 'menu'" d="M4 6h16M4 12h16M4 18h16" />
    <path v-else-if="name === 'message'" d="M4 4h16v12H9l-5 4zM8 8h8m-8 4h5" />
    <path v-else-if="name === 'headset'" d="M4 13v-2a8 8 0 0 1 16 0v4a5 5 0 0 1-5 5h-3M4 12h3v5H5a1 1 0 0 1-1-1zm16 0h-3v5h2a1 1 0 0 0 1-1z" />
    <path v-else-if="name === 'clock'" d="M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l3 2" />
    <path v-else-if="name === 'send'" d="M12 19V5m-6 6 6-6 6 6" />
    <path v-else-if="name === 'down'" d="m6 9 6 6 6-6" />
    <path v-else-if="name === 'layers'" d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5" />
  </svg>
</template>
