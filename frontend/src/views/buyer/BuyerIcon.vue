<script setup lang="ts">
defineProps<{ name: string }>()
</script>

<template>
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <g v-if="name === 'home'"><path fill="currentColor" stroke="none" d="m12 2 10 8v11h-7v-7H9v7H2V10Z"/></g>
    <g v-else-if="name === 'box'"><path fill="currentColor" stroke="none" d="m12 2 9 4.2-3.5 1.7-9-4.2L12 2ZM6.7 4.6l9 4.2-3.7 1.8-9-4.3 3.7-1.7Zm-4.2 3 8.7 4.2v9.9l-8.1-3.9a1 1 0 0 1-.6-.9V7.6Zm10.3 4.2 8.7-4.2v9.3a1 1 0 0 1-.6.9l-8.1 3.9v-9.9Z"/></g>
    <g v-else-if="name === 'pin'"><path fill="currentColor" stroke="none" d="M12 1a8 8 0 0 0-8 8c0 5 8 13 8 13s8-8 8-13a8 8 0 0 0-8-8Zm0 11a3 3 0 1 1 0-6 3 3 0 0 1 0 6Z"/></g>
    <g v-else-if="name === 'spark'"><path fill="currentColor" stroke="none" fill-rule="evenodd" d="M6.15 2.9h11.7a4.75 4.75 0 0 1 4.75 4.75v5.85a4.75 4.75 0 0 1-4.75 4.75h-6.6l-4.7 3.1a1 1 0 0 1-1.55-.83V18.1a4.75 4.75 0 0 1-3.6-4.6V7.65A4.75 4.75 0 0 1 6.15 2.9Zm1.85 6a1 1 0 0 0-1 1v2a1 1 0 1 0 2 0v-2a1 1 0 0 0-1-1Zm4-2.4a1 1 0 0 0-1 1v6.8a1 1 0 1 0 2 0V7.5a1 1 0 0 0-1-1Zm4 2.4a1 1 0 0 0-1 1v2a1 1 0 1 0 2 0v-2a1 1 0 0 0-1-1Z"/></g>
    <g v-else-if="name === 'ticket'"><path fill="currentColor" stroke="none" d="M9.1 4.1a2.9 2.9 0 0 1 5.8 0H16a.8.8 0 0 1 .8.8v1.4a.9.9 0 0 1-.9.9H8.1a.9.9 0 0 1-.9-.9V4.9a.8.8 0 0 1 .8-.8Z"/><path fill="currentColor" stroke="none" fill-rule="evenodd" d="M6 5H5a2.5 2.5 0 0 0-2.5 2.5v12A2.5 2.5 0 0 0 5 22h14a2.5 2.5 0 0 0 2.5-2.5v-12A2.5 2.5 0 0 0 19 5h-1v1.3a2.1 2.1 0 0 1-2.1 2.1H8.1A2.1 2.1 0 0 1 6 6.3V5Zm1.1 7.8a.8.8 0 0 1 1.13 0l1.3 1.3 2.7-2.7a.8.8 0 0 1 1.13 1.13l-3.26 3.27a.8.8 0 0 1-1.14 0l-1.86-1.87a.8.8 0 0 1 0-1.13Zm7.5.3a.8.8 0 0 1 .8-.8h2.2a.8.8 0 0 1 0 1.6h-2.2a.8.8 0 0 1-.8-.8ZM7.1 18a.8.8 0 0 1 .8-.8h9.7a.8.8 0 0 1 0 1.6H7.9a.8.8 0 0 1-.8-.8Z"/></g>
    <g v-else-if="name === 'truck'"><path fill="currentColor" stroke="none" fill-rule="evenodd" d="M2 4.75h12a1 1 0 0 1 1 1v2.5h3.9a1.5 1.5 0 0 1 1.2.6l2.5 3.3a2 2 0 0 1 .4 1.15v3.7a1 1 0 0 1-1 1h-1.25a2.75 2.75 0 0 1-5.5 0h-6.5a2.75 2.75 0 0 1-5.5 0H2a1 1 0 0 1-1-1V5.75a1 1 0 0 1 1-1Zm13 5v3.3h6.4l-2.5-3.3H15ZM6 16.6a1.4 1.4 0 1 0 0 2.8 1.4 1.4 0 0 0 0-2.8Zm12 0a1.4 1.4 0 1 0 0 2.8 1.4 1.4 0 0 0 0-2.8Z"/></g>
    <g v-else-if="name === 'alert'"><path fill="currentColor" stroke="none" fill-rule="evenodd" d="M10.8 3.4a1.4 1.4 0 0 1 2.4 0l9 15.2A1.55 1.55 0 0 1 20.9 21H3.1a1.55 1.55 0 0 1-1.3-2.4l9-15.2ZM11 8.4a1 1 0 0 1 2 0v4.8a1 1 0 0 1-2 0V8.4Zm1 9.1a1.2 1.2 0 1 0 0-2.4 1.2 1.2 0 0 0 0 2.4Z"/></g>
    <g v-else-if="name === 'receipt'"><path fill="currentColor" stroke="none" fill-rule="evenodd" d="M5 3h14a1 1 0 0 1 1 1v16.3l-2.7-1.6-2.7 1.6-2.6-1.6-2.6 1.6-2.7-1.6L4 20.3V4a1 1 0 0 1 1-1Zm3 4.1a.85.85 0 0 0 0 1.7h8a.85.85 0 1 0 0-1.7H8Zm0 3.6a.85.85 0 0 0 0 1.7h8a.85.85 0 1 0 0-1.7H8Zm0 3.6a.85.85 0 0 0 0 1.7h4a.85.85 0 1 0 0-1.7H8Z"/></g>
    <g v-else-if="name === 'bellFill'"><path fill="currentColor" stroke="none" d="M12 2a6.8 6.8 0 0 0-6.8 6.8v2.8a5.2 5.2 0 0 1-1.9 4.1A1 1 0 0 0 4 17.5h16a1 1 0 0 0 .7-1.8 5.2 5.2 0 0 1-1.9-4.1V8.8A6.8 6.8 0 0 0 12 2Zm-2.7 17a2.75 2.75 0 0 0 5.4 0H9.3Z"/></g>
    <g v-else-if="name === 'sun'"><circle cx="12" cy="12" r="4"/><path d="M12 2v3m0 14v3M2 12h3m14 0h3M5 5l2 2m10 10 2 2M19 5l-2 2M7 17l-2 2"/></g>
    <g v-else-if="name === 'moon'"><path d="M20 15a8 8 0 0 1-11-11 9 9 0 1 0 11 11Z"/></g>
    <g v-else-if="name === 'chevron'"><path d="m9 5 7 7-7 7"/></g>
    <path v-else-if="name === 'bell'" d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Zm-8 12a2 2 0 0 0 4 0" />
    <path v-else-if="name === 'check'" d="M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0Zm-14 0 3 3 5-6" />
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
