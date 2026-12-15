<script setup lang="ts">
import { computed } from 'vue'
import BuyerIcon from './BuyerIcon.vue'
const props = defineProps<{ product: string }>()
const art = computed(() => /咖啡|壶|杯/.test(props.product) ? 'cup' : /包|收纳/.test(props.product) ? 'bag' : /耳机|数码/.test(props.product) ? 'audio' : /书|笔记|手帐|手账/.test(props.product) ? 'book' : 'parcel')
</script>
<template>
  <span class="buyer-product-art" :data-art="art" aria-hidden="true">
    <svg v-if="art !== 'parcel'" viewBox="0 0 32 32" fill="currentColor">
      <path v-if="art === 'cup'" d="M9 10h14v3h2a4 4 0 0 1 0 8h-3a6 6 0 0 1-5 3h-2a6 6 0 0 1-6-6v-8Zm14 6v2h2a1 1 0 0 0 0-2h-2ZM7 26h19v2H7zM13 5h2v3h-2zm5 0h2v3h-2z"/>
      <path v-else-if="art === 'bag'" fill-rule="evenodd" d="M12 7a4 4 0 0 1 8 0v1h3a2 2 0 0 1 2 2l2 15a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2l2-15a2 2 0 0 1 2-2h3V7Zm2 1h4V7a2 2 0 1 0-4 0v1Zm-3 10h10v2H11z"/>
      <path v-else-if="art === 'audio'" d="M16 6a10 10 0 0 0-10 10v7a3 3 0 0 0 3 3h3V15H9a7 7 0 0 1 14 0h-3v11h3a3 3 0 0 0 3-3v-7A10 10 0 0 0 16 6Z"/>
      <path v-else fill-rule="evenodd" d="M7 5h18v21H9a3 3 0 0 1-3-3V7a2 2 0 0 1 1-2Zm4 6h10v2H11zm0 5h8v2h-8z"/>
    </svg>
    <BuyerIcon v-else name="box" />
  </span>
</template>
