<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import InvestigationDialog from './InvestigationDialog.vue'
import { readInvestigations, type Overview, type Run } from './investigations'

const overview = ref<Overview>()
const route = useRoute()
const number = ref(typeof route.query.number === 'string' ? route.query.number : '')
const loading = ref(false)
const error = ref('')
const activeRun = ref<Run>()
async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    overview.value = await readInvestigations(number.value)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '读取失败'
  } finally { loading.value = false }
}
onMounted(load)

const timeFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit',
})
</script>

<template>
  <div class="support-page">
    <header class="support-page-head"><h1>调查记录</h1></header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section class="support-card" aria-labelledby="runs-heading">
      <header class="support-table-tools runs-heading">
        <div>
          <h2 id="runs-heading">调查记录</h2>
          <p v-if="!number && overview && !loading" class="run-hint">最近 {{ overview.runs.length }} 次调查</p>
        </div>
        <form class="support-search" @submit.prevent="load">
          <input v-model="number" type="search" maxlength="32" aria-label="订单号或调查编号" placeholder="订单号或调查编号">
          <Button type="submit" variant="outline" :disabled="loading">{{ loading ? '查询中…' : '查询' }}</Button>
        </form>
      </header>
      <p v-if="loading" class="support-message" role="status">正在读取调查记录…</p>
      <p v-else-if="overview && !overview.runs.length" class="support-message">没有匹配的调查记录。</p>
      <div v-if="overview?.runs.length" class="max-w-full overflow-x-auto">
        <Table class="support-data-table run-table" aria-label="调查记录">
          <TableHeader class="border-y border-gray-100">
            <TableRow>
              <TableCell v-for="column in ['关联订单', '开始时间', '状态', '耗时', '操作']" :key="column" is-header scope="col">
                {{ column }}
              </TableCell>
            </TableRow>
          </TableHeader>
          <TableBody class="divide-y divide-gray-100">
            <TableRow v-for="run in overview.runs" :key="run.number">
              <TableCell is-header scope="row">{{ run.order_number || '通用咨询' }}</TableCell>
              <TableCell><time :datetime="run.started_at">{{ timeFormat.format(new Date(run.started_at)) }}</time></TableCell>
              <TableCell><span class="ticket-badge" :data-tone="run.status === '完成' ? 'green' : 'amber'">{{ run.status }}</span></TableCell>
              <TableCell>{{ run.elapsed_ms }} ms</TableCell>
              <TableCell><Button variant="outline" size="xs" @click="activeRun = run">查看历史</Button></TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </section>
    <InvestigationDialog v-if="activeRun" :record="activeRun" @close="activeRun = undefined" />
  </div>
</template>

<style scoped>
.runs-heading { justify-content:space-between; }
.runs-heading h2 { font-size: 18px; font-weight: 600; }
.run-hint { font-size: 12px; color: var(--muted); margin: 3px 0 0; }
.run-table { font-variant-numeric: tabular-nums; }
</style>
