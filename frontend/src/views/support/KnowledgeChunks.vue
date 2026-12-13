<script setup lang="ts">
import { ref, watch } from 'vue'
import { account, api } from '../../api/client'
import KnowledgeBreadcrumbs from './KnowledgeBreadcrumbs.vue'
import KnowledgeReader from './KnowledgeReader.vue'
import SupportDialog from './SupportDialog.vue'
import { audienceName, documents, useRequest, type KnowledgeDoc } from './knowledge'

const props = defineProps<{ id: string; version: string }>()
const doc = ref<KnowledgeDoc>()
const confirming = ref(false)
const notice = ref<string>(history.state?.importNote ?? '')
if (notice.value) history.replaceState({ ...history.state, importNote: null }, '')
const { busy, error, run } = useRequest()
function load() {
  return run(async () => { doc.value = await api<KnowledgeDoc>(documents + '/' + props.id) })
}
watch(() => props.id, () => { doc.value = undefined; void load() }, { immediate: true })
watch(() => props.version, () => { notice.value = ''; confirming.value = false })
function publish() {
  return run(async () => {
    if (!doc.value) return
    doc.value = await api<KnowledgeDoc>(documents + '/' + props.id + '/versions/' + props.version + '/publish',
      { expected_active_version: doc.value.active_version })
    confirming.value = false
    notice.value = '已发布 v' + props.version
  })
}
</script>

<template>
  <article class="kb kb-focus">
    <KnowledgeBreadcrumbs :current="'v' + version" :document-id="id" />
    <template v-if="doc">
      <header class="kb-head">
        <h1>{{ doc.title }}</h1>
        <button v-if="account?.can_manage_configuration && !doc.archived_at && doc.active_version !== Number(version)"
          class="kb-action" @click="confirming = true">发布此版本</button>
      </header>
      <div class="kb-meta">{{ audienceName(doc.audience) }} · v{{ version }}
        <span v-if="doc.archived_at">已下架</span>
        <span v-else-if="doc.active_version === Number(version)" class="kb-state" data-state="live">当前生效版本</span>
        <span v-else>未生效</span>
        <span role="status">{{ notice }}</span>
      </div>
      <KnowledgeReader :id="id" :version="version" full />
      <SupportDialog v-if="confirming" title="发布此版本" @close="!busy && (confirming = false)">
        <p>将《{{ doc.title }}》v{{ version }} 发布为{{ audienceName(doc.audience) }}资料。<template v-if="doc.active_version">此操作会替换当前的 v{{ doc.active_version }}。</template></p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <template #actions><button class="kb-confirm" :disabled="busy" @click="publish">{{ busy ? '发布中…' : '确认发布' }}</button></template>
      </SupportDialog>
    </template>
    <p v-else-if="busy" role="status">正在读取文档…</p>
    <p v-if="error && !confirming" role="alert" class="error">{{ error }} <button @click="load">重新读取</button></p>
  </article>
</template>
