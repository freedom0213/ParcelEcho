<script setup lang="ts">
import { api } from '../../api/client'
import SupportDialog from './SupportDialog.vue'
import { documents, useRequest, type KnowledgeDoc } from './knowledge'

const props = defineProps<{ doc: KnowledgeDoc }>()
const emit = defineEmits<{ close: []; archived: [doc: KnowledgeDoc] }>()
const { busy, error, run } = useRequest()
function archive() {
  return run(async () => {
    const doc = await api<KnowledgeDoc>(documents + '/' + props.doc.id + '/archive', {})
    emit('archived', doc)
  })
}
</script>

<template>
  <SupportDialog title="下架文档" @close="!busy && emit('close')">
    <p>下架《{{ doc.title }}》后，助手将停止检索这份文档。管理员仍可查阅所有版本。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <template #actions>
      <button class="kb-confirm danger" :disabled="busy" @click="archive">{{ busy ? '下架中…' : '确认下架' }}</button>
    </template>
  </SupportDialog>
</template>
