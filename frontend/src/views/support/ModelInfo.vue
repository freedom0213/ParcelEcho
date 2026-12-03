<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Button from '../../components/tailadmin/ui/button/Button.vue'
import { readInvestigations, toolLabel, type Overview } from './investigations'
import { useRequest } from './knowledge'
const overview = ref<Overview>()
const { busy, error, run } = useRequest()
const load = () => run(async () => { overview.value = await readInvestigations() })
onMounted(load)
</script>
<template>
  <article class="support-page">
    <header class="support-page-head"><div><h1>模型信息</h1><p>当前服务端的模型与调查工具配置。</p></div><Button variant="outline" :disabled="busy" @click="load">刷新</Button></header>
    <section class="support-card resource-form"><p v-if="error" role="alert" class="error">{{ error }}</p>
      <template v-if="overview"><h2>{{ overview.model || '暂无模型' }} <span class="ticket-badge" :data-tone="overview.configured ? 'green' : 'amber'">{{ overview.configured ? '已配置' : '待配置' }}</span></h2>
        <dl><dt>调查分工</dt><dd>{{ overview.agents.join('、') }}</dd><dt>主图步数上限</dt><dd>{{ overview.graph_limit }}</dd>
          <dt>工具与节点</dt><dd>{{ overview.tools.map(toolLabel).join('、') }}</dd></dl>
      </template><p v-else-if="busy">正在读取配置…</p>
    </section>
  </article>
</template>
