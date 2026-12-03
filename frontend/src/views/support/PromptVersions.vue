<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { api, ticketTime } from '../../api/client'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import TableCell from '../../components/tailadmin/ui/table/TableCell.vue'
import ResourceTable from './ResourceTable.vue'
import SupportDialog from './SupportDialog.vue'
import { canManage, prompts, useRequest, type Template, type PromptVersion } from './knowledge'

const props = defineProps<{ scene: string }>()
const path = prompts + '/' + encodeURIComponent(props.scene)
const template = ref<Template>()
const mode = ref<'read' | 'write' | 'preview' | 'activate'>()
const selected = ref<PromptVersion>()
const revision = ref(0)
const content = ref('')
const sample = ref('')
const facts = ref('')
const output = ref('')
const notice = ref('')
const { busy, error, run } = useRequest()
const titles = { read: '版本内容', write: '新建草稿', preview: '试跑 Prompt', activate: '启用版本' }
const list = (offset: number, limit: number) => api<PromptVersion[]>(path + '/versions?offset=' + offset + '&limit=' + limit)
function load() {
  return run(async () => {
    template.value = (await api<Template[]>(prompts)).find(item => item.key === props.scene)
    if (!template.value) throw new Error('场景不存在')
    revision.value++
  })
}
onMounted(load)
function open(action: NonNullable<typeof mode.value>, row?: PromptVersion) {
  selected.value = row
  mode.value = action
  content.value = row?.content || ''
  sample.value = ''; facts.value = ''; output.value = ''; error.value = ''; notice.value = ''
}
function close() { if (!busy.value) { mode.value = undefined; error.value = '' } }
function submit() {
  return run(async () => {
    if (mode.value === 'write') {
      const result = await api<{ version: PromptVersion; reused: boolean }>(path + '/versions', { content: content.value.trim() })
      notice.value = (result.reused ? '内容相同，已复用版本 v' : '已保存草稿 v') + result.version.version
    } else if (mode.value === 'preview' && selected.value) {
      const result = await api<{ output: string }>(path + '/preview', { version: selected.value.version, sample: sample.value.trim(), facts: facts.value.trim() })
      output.value = result.output
      return
    } else if (mode.value === 'activate' && selected.value && template.value) {
      template.value = await api<Template>(path + '/activate', { version: selected.value.version, expected_active_version: template.value.active_version })
      notice.value = '版本 v' + template.value.active_version + ' 已生效'
    }
    mode.value = undefined
    revision.value++
  })
}
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><div><h1>{{ template?.label || '场景版本' }}</h1><p v-if="template">当前生效 · v{{ template.active_version }}</p></div>
      <div class="support-actions"><Button :as="RouterLink" to="/manage/prompts" variant="outline">返回场景</Button>
        <Button variant="outline" :disabled="busy" @click="load">刷新</Button><Button v-if="template && canManage" @click="open('write')">新建草稿</Button></div>
    </header>
    <p v-if="error && !mode" class="error" role="alert">{{ error }}</p><p v-if="notice" role="status">{{ notice }}</p>
    <ResourceTable v-if="template" :key="revision" title="版本记录" :columns="['版本', '状态', '创建时间', '操作']" :load="list" :row-key="row => row.version" empty="尚无版本。">
      <template #default="{ row }"><TableCell is-header scope="row">v{{ row.version }}</TableCell>
        <TableCell><span class="ticket-badge" :data-tone="row.version === template.active_version ? 'green' : 'blue'">{{ row.version === template.active_version ? '生效中' : row.published_at ? '历史发布' : '草稿' }}</span></TableCell>
        <TableCell>{{ ticketTime(row.created_at) }}</TableCell><TableCell><div class="support-actions">
          <Button size="xs" variant="outline" @click="open('read', row)">查看内容</Button>
          <template v-if="canManage"><Button size="xs" variant="outline" @click="open('preview', row)">试跑</Button>
            <Button v-if="row.version !== template.active_version" size="xs" variant="outline" @click="open('activate', row)">启用</Button></template>
        </div></TableCell>
      </template>
    </ResourceTable>
    <SupportDialog v-if="mode" :title="titles[mode]" :description="template?.label + (selected ? ' · v' + selected.version : '')" @close="close">
      <p v-if="mode === 'read'" class="resource-text">{{ selected?.content }}</p>
      <form v-else-if="mode === 'write' || mode === 'preview'" id="prompt-form" class="resource-fields" @submit.prevent="submit">
        <label v-if="mode === 'write'">提示词内容<textarea v-model="content" required maxlength="4000" rows="8" /></label>
        <template v-else><label>样例问题<textarea v-model="sample" required maxlength="1200" rows="3" /></label>
          <label>已知事实（选填）<textarea v-model="facts" maxlength="2500" rows="3" /></label>
          <section v-if="output" aria-live="polite"><h3>试跑结果</h3><p class="resource-text">{{ output }}</p></section></template>
      </form>
      <p v-else>将此场景从 v{{ template?.active_version }} 切换为 v{{ selected?.version }}。后续请求会使用这个版本。</p>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <template #actions>
        <Button v-if="mode === 'read' && canManage" @click="open('write', selected)">基于此版新建</Button>
        <Button v-if="mode === 'write' || mode === 'preview'" type="submit" form="prompt-form" :disabled="busy || !(mode === 'write' ? content.trim() : sample.trim())">{{ busy ? '处理中…' : mode === 'write' ? '保存草稿' : '生成预览' }}</Button>
        <Button v-if="mode === 'activate'" :disabled="busy" @click="submit">确认启用</Button>
      </template>
    </SupportDialog>
  </article>
</template>
