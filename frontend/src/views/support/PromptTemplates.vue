<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { api, ticketTime } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import ResourceTable from './ResourceTable.vue'
import { prompts, type Template } from './knowledge'
const list = () => api<Template[]>(prompts)
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><div><h1>Prompt 配置</h1><p>分别维护工单回复与买家物流问答的提示词。</p></div></header>
    <ResourceTable title="使用场景" :columns="['场景', '生效版本', '生效时间', '操作']" :load="list" :row-key="row => row.key" empty="暂无可配置场景。">
      <template #default="{ row }"><TableCell is-header scope="row">{{ row.label }}</TableCell>
        <TableCell>v{{ row.active_version }}</TableCell><TableCell>{{ ticketTime(row.activated_at) }}</TableCell>
        <TableCell><Button :as="RouterLink" variant="outline" size="xs" :to="'/manage/prompts/' + row.key">查看版本</Button></TableCell>
      </template>
    </ResourceTable>
  </article>
</template>
