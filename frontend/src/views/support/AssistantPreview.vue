<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import DeskIcon from './DeskIcon.vue'

const props = defineProps<{ items: { label?: string; text: string }[]; lines: number }>()
const body = ref<HTMLElement>()
const expanded = ref(false)
const clipped = ref(false)
let observer: ResizeObserver | undefined

function measure() {
  if (expanded.value || !body.value?.clientWidth) return
  clipped.value = Array.from(body.value.querySelectorAll('.preview-text'))
    .some(el => el.scrollHeight > el.clientHeight + 1)
}

onMounted(() => {
  observer = new ResizeObserver(measure)
  observer.observe(body.value!)
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.items.map(item => item.text), (next, previous) => {
  if (next.some((text, i) => text !== previous[i])) expanded.value = false
}, { flush: 'pre' })
watch([expanded, () => props.items], measure, { flush: 'post' })
</script>

<template>
  <div class="assistant-preview">
    <div ref="body" :class="{ collapsed: !expanded }" :style="{ '--lines': lines }">
      <div v-for="item in items" :key="item.label" class="preview-row">
        <strong v-if="item.label">{{ item.label }}</strong>
        <p class="preview-text">{{ item.text }}</p>
      </div>
    </div>
    <button v-if="expanded || clipped" type="button" :aria-expanded="expanded" @click="expanded = !expanded">
      {{ expanded ? '收起全文' : '展开全文' }}<DeskIcon name="down" />
    </button>
  </div>
</template>

<style scoped>
.assistant-preview { margin: 10px 0 14px; }
.preview-row + .preview-row { margin-top: 10px; }
.preview-row strong { color: var(--muted); font-size: 13px; }
.preview-row .preview-text { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; line-height: 1.65; }
.collapsed .preview-text { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: var(--lines); overflow: hidden; }
.desk .assistant-preview button {
  display: inline-flex; align-items: center; gap: 4px; min-height: 0; margin-top: 6px; padding: 4px 0;
  background: transparent; border: 0; color: var(--staff-ai); font-size: 13px;
}
.assistant-preview button:hover { text-decoration: underline; text-underline-offset: 3px; }
.desk .assistant-preview .desk-icon { width: 14px; height: 14px; }
button[aria-expanded=true] .desk-icon { transform: rotate(180deg); }
</style>
