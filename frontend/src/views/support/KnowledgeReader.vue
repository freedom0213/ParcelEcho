<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../../api/client'
import { documents, library, pageSize, type Chunk } from './knowledge'
import DeskIcon from './DeskIcon.vue'

const props = defineProps<{ id: string; version: string; full?: boolean }>()
const route = useRoute()
const router = useRouter()
const chunks = ref<Chunk[]>([])
const total = ref(0)
const error = ref('')
const busy = ref(false)
const showingIds = ref(!!props.full)
const page = computed(() => Math.max(1, Number.parseInt(String(route.query.page)) || 1))
const pages = computed(() => Math.ceil(total.value / pageSize))
const root = ref<HTMLElement>()
const path = computed(() => '/' + props.id + '/versions/' + props.version)
function move(next: number) {
  void router.push({ query: { ...route.query, doc: props.full ? undefined : props.id, page: next } })
}
function locate() {
  const target = chunks.value.find(chunk => route.hash === '#chunk-' + chunk.id)
  if (target) document.getElementById('chunk-' + target.id)?.scrollIntoView({ block: 'center' })
}
let request = 0
async function load() {
  const token = ++request
  busy.value = true
  error.value = ''
  try {
    const result = await api<{ items: Chunk[]; total: number }>(documents + path.value +
      '/chunks?limit=' + pageSize + '&offset=' + (page.value - 1) * pageSize)
    if (token !== request) return
    chunks.value = result.items
    total.value = result.total
  } catch (e) {
    if (token === request) error.value = e instanceof Error ? e.message : '无法读取片段'
  } finally {
    if (token === request) {
      busy.value = false
      await nextTick()
      if (route.hash) locate()
      else if (token > 1) root.value?.scrollIntoView({ block: 'start' })
    }
  }
}
watch([page, path], load, { immediate: true })
watch(() => route.hash, locate, { flush: 'post' })
</script>

<template>
  <section ref="root" class="kb-reader" :aria-busy="busy">
    <p v-if="busy" role="status">正在读取内容…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <template v-else>
      <header class="kb-controls">
        <button :aria-pressed="showingIds" @click="showingIds = !showingIds">
          <DeskIcon name="panel" />{{ showingIds ? '隐藏片段编号' : '显示片段编号' }} · {{ total }}
        </button>
        <RouterLink v-if="!full" :to="{ path: library + path, query: { page } }">独立阅读<DeskIcon name="right" /></RouterLink>
      </header>
      <p v-if="!chunks.length" class="kb-note">本页暂无片段</p>
      <section v-for="(chunk, i) in chunks" :id="'chunk-' + chunk.id" :key="chunk.id"
        :class="['kb-chunk',{ numbered: showingIds, targeted: route.hash === '#chunk-' + chunk.id }]">
        <small v-if="showingIds">片段 {{ chunk.position }}</small>
        <h3 v-if="chunk.section_path.length && (showingIds || chunk.section_path.join('/') !== chunks[i-1]?.section_path.join('/'))">
          <small v-if="chunk.section_path.length > 1">{{ chunk.section_path.slice(0,-1).join(' / ') }} / </small>{{ chunk.section_path.at(-1) }}
        </h3>
        <p>{{ chunk.text }}</p>
      </section>
      <footer v-if="pages > 1 || page > 1" class="kb-pager">
        <button :disabled="page <= 1" @click="move(Math.min(page - 1, pages || 1))">上一页</button>
        {{ page }} / {{ pages }} <button :disabled="page >= pages" @click="move(page + 1)">下一页</button>
      </footer>
    </template>
  </section>
</template>
