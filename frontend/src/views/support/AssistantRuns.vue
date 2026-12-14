<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import AssistantRunDetail from './AssistantRunDetail.vue'
import { readInvestigations, runScene, type Run } from './investigations'
import './assistant-runs.css'

const route = useRoute()
const router = useRouter()
const number = computed(() => typeof route.query.number === 'string' ? route.query.number : '')
const selected = computed(() => typeof route.query.run === 'string' ? route.query.run : '')
const input = ref(number.value)
const records = ref<Run[]>([])
const loading = ref(true)
const error = ref('')
const active = computed(() => records.value.find(run => run.number === selected.value) ?? records.value[0])
let request = 0
async function load() {
  const token = ++request
  loading.value = true
  error.value = ''
  try {
    const result = await readInvestigations(number.value)
    if (token === request) records.value = result.runs
  } catch (cause) {
    if (token === request) error.value = cause instanceof Error ? cause.message : '读取调查记录失败'
  } finally {
    if (token === request) loading.value = false
  }
}
function search(value: string) {
  value = value.trim()
  if (value === number.value) {
    input.value = value
    void load()
  } else void router.push({ query: { number: value || undefined } })
}
const back = ref<HTMLButtonElement>()
const index = ref<HTMLElement>()
function pick(run?: Run) {
  void router.push({ query: { ...route.query, run: run?.number } })
}
watch(selected, value => {
  if (!matchMedia('(max-width: 960px)').matches) return
  requestAnimationFrame(() => {
    if (selected.value !== value) return
    const target = value ? back.value : index.value
    target?.scrollIntoView({ block: 'start' })
    target?.focus({ preventScroll: true })
  })
}, { flush: 'post' })
watch(number, value => { input.value = value; void load() }, { immediate: true })
const date = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})
</script>

<template>
  <article class="run-workspace" :class="{ 'run-reading': selected && active }">
    <header class="run-heading"><h1>调查记录</h1>
      <button class="run-icon" title="刷新调查记录" :disabled="loading" @click="load"><DeskIcon name="refresh" /></button>
    </header>
    <div class="run-layout">
      <aside ref="index" class="run-index" tabindex="-1" aria-label="运行列表">
        <form class="desk-search" @submit.prevent="search(input)">
          <button title="查询记录"><DeskIcon name="search" /></button>
          <input v-model="input" type="search" maxlength="32" aria-label="订单号或调查编号" placeholder="订单号或调查编号">
        </form>
        <div class="run-index-caption">
          <span>{{ number ? '查询结果' : '最近记录' }}</span>
          <button v-if="number" @click="search('')">清除查询</button>
        </div>
        <p v-if="!loading && !error && !records.length" class="run-empty">
          {{ number ? '没有匹配的调查记录。' : '暂无已保存的调查记录。' }}
        </p>
        <div v-if="!loading && !error" class="run-index-list">
          <button v-for="run in records" :key="run.number" class="run-list-item"
            :aria-current="active?.number === run.number ? 'true' : undefined" @click="pick(run)">
            <span class="run-list-main">
              <strong>{{ run.order_number || '通用咨询' }}</strong>
              <small>{{ runScene(run) }} · {{ run.number.slice(0,8) }}</small>
            </span>
            <span class="run-list-meta">
              <span class="run-status" :data-status="run.status">{{ run.status }}</span>
              <time :datetime="run.started_at">{{ date.format(new Date(run.started_at)) }}</time>
            </span>
          </button>
        </div>
      </aside>
      <div class="run-main" :class="{ 'run-feedback': loading || error }">
        <DeskSpinner v-if="loading" />
        <div v-else-if="error" role="alert" class="run-empty">
          <p>{{ error }}</p><button class="run-action" @click="load">重试</button>
        </div>
        <template v-else-if="active">
          <button ref="back" class="run-back" @click="pick()"><DeskIcon name="left" />返回运行列表</button>
          <p v-if="selected && active.number !== selected" class="run-empty" role="status">所选记录不在当前查询结果中，已显示最近一条。</p>
          <AssistantRunDetail :key="active.number" :run="active" />
        </template>
      </div>
    </div>
  </article>
</template>
