<script setup lang="ts" generic="T">
import { onMounted, ref, shallowRef } from 'vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import Table from '../../components/tailadmin/ui/table/Table.vue'
import TableHeader from '../../components/tailadmin/ui/table/TableHeader.vue'
import TableBody from '../../components/tailadmin/ui/table/TableBody.vue'
import TableRow from '../../components/tailadmin/ui/table/TableRow.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import { pageSize, useRequest } from './knowledge'

const props = defineProps<{ columns: string[]; title: string; empty: string; load: (offset: number, limit: number) => Promise<T[]>; rowKey: (row: T) => string | number }>()
const rows = shallowRef<T[]>([])
const page = ref(1)
const more = ref(false)
const { busy, error, run } = useRequest()
function loadPage(next: number) {
  return run(async () => {
    const batch = await props.load((next - 1) * pageSize, pageSize + 1)
    rows.value = batch.slice(0, pageSize)
    more.value = batch.length > pageSize
    page.value = next
  })
}
onMounted(() => loadPage(1))
</script>

<template>
  <section class="support-card" :aria-label="title" :aria-busy="busy">
    <header class="support-card-head"><h2>{{ title }}</h2><slot name="actions" /></header>
    <div v-if="error" class="support-message" role="alert">{{ error }} <Button variant="outline" size="xs" @click="loadPage(page)">重试</Button></div>
    <div v-if="rows.length" class="overflow-x-auto">
      <Table class="support-data-table" :aria-label="title">
        <TableHeader class="border-y border-gray-100"><TableRow>
          <TableCell v-for="column in columns" :key="column" is-header scope="col">{{ column }}</TableCell>
        </TableRow></TableHeader>
        <TableBody class="divide-y divide-gray-100"><TableRow v-for="row in rows" :key="rowKey(row)">
          <slot :row="row" />
        </TableRow></TableBody>
      </Table>
    </div>
    <p v-else-if="!error" class="support-message" role="status">{{ busy ? '正在读取…' : empty }}</p>
    <footer v-if="page > 1 || more" class="resource-pager">
      <Button variant="outline" size="sm" :disabled="busy || page === 1" @click="loadPage(page - 1)">上一页</Button>
      第 {{ page }} 页
      <Button variant="outline" size="sm" :disabled="busy || !more" @click="loadPage(page + 1)">下一页</Button>
    </footer>
  </section>
</template>
