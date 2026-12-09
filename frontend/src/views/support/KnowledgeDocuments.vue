<script setup lang="ts">
import { RouterLink } from 'vue-router'
import { account, api } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import ResourceTable from './ResourceTable.vue'
import { audienceName, documents, library, type KnowledgeDoc } from './knowledge'
const list = (offset: number, limit: number) => api<KnowledgeDoc[]>(documents + '?offset=' + offset + '&limit=' + limit)
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><h1>知识文档</h1>
      <Button v-if="account?.can_manage_configuration" :as="RouterLink" to="/manage/knowledge/import">导入文档</Button>
    </header>
    <ResourceTable title="文档目录" :columns="['文档名称', '可见范围', '发布状态', '操作']" :load="list"
      :row-key="row => row.id" :empty="account?.can_manage_configuration ? '还没有知识文档。可导入 Markdown 或 TXT 文件。' : '暂无已发布的知识文档。'">
      <template #default="{ row }">
        <TableCell is-header scope="row">{{ row.title }}</TableCell>
        <TableCell>{{ audienceName(row.audience) }}</TableCell>
        <TableCell><span class="ticket-badge" :data-tone="row.active_version ? 'green' : 'amber'">{{ row.archived_at ? '已下架' : row.active_version ? '生效中 · v' + row.active_version : '待发布' }}</span></TableCell>
        <TableCell><Button :as="RouterLink" :to="library + '/' + row.id" size="xs" variant="outline">版本与切分</Button></TableCell>
      </template>
    </ResourceTable>
  </article>
</template>
