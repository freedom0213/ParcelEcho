<script setup lang="ts">
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { account, api, ticketTime } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import ResourceTable from './ResourceTable.vue'
import SupportDialog from './SupportDialog.vue'
import { audienceName, documents, library, useRequest, type DocVersion, type KnowledgeDoc } from './knowledge'
const props = defineProps<{ id: string }>()
const path = documents + '/' + props.id
const doc = ref<KnowledgeDoc>()
const confirmArchive = ref(false)
const { busy, error, run } = useRequest()
const list = (offset: number, limit: number) => api<DocVersion[]>(path + '/versions?offset=' + offset + '&limit=' + limit)
const load = () => run(async () => { doc.value = await api<KnowledgeDoc>(path) })
onMounted(load)
async function archive() {
  await run(async () => { doc.value = await api<KnowledgeDoc>(path + '/archive', {}); confirmArchive.value = false })
}
</script>
<template>
  <article class="support-page">
    <KnowledgeBreadcrumbs current="版本与切分" />
    <header class="support-page-head"><div><h1>{{ doc?.title || '文档版本' }}</h1><p v-if="doc">{{ audienceName(doc.audience) }} · {{ doc.archived_at ? '已下架' : doc.active_version ? '生效版本 v' + doc.active_version : '尚未发布' }}</p></div>
      <div class="support-actions">
        <template v-if="account?.can_manage_configuration && doc && !doc.archived_at"><Button variant="outline" @click="confirmArchive = true">下架文档</Button><Button :as="RouterLink" :to="library + '/' + id + '/import'">导入新版本</Button></template>
      </div>
    </header>
    <p v-if="error && !confirmArchive" class="error" role="alert">{{ error }} <Button variant="outline" @click="load">刷新</Button></p>
    <ResourceTable v-if="doc" title="版本记录" :columns="['版本', '源文件', '片段数', '导入时间', '操作']" :load="list" :row-key="row => row.version" empty="暂无版本。">
      <template #default="{ row }"><TableCell is-header scope="row">v{{ row.version }} · {{ doc.active_version === row.version ? '生效中' : row.published_at ? '历史发布' : '草稿' }}</TableCell>
        <TableCell>{{ row.filename }}</TableCell><TableCell>{{ row.chunk_count }}</TableCell><TableCell>{{ ticketTime(row.created_at) }}</TableCell>
        <TableCell><Button :as="RouterLink" variant="outline" size="xs" :to="library + '/' + id + '/versions/' + row.version">预览切分</Button></TableCell>
      </template>
    </ResourceTable>
    <SupportDialog v-if="confirmArchive" title="下架文档" @close="confirmArchive = false">
      <p>下架《{{ doc?.title }}》后，助手将停止检索这份文档。所有版本仍可查看。</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <template #actions><Button :disabled="busy" @click="archive">确认下架</Button></template>
    </SupportDialog>
  </article>
</template>
