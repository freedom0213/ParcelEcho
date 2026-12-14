<script setup lang="ts">
import { onMounted, ref } from 'vue'
import DeskIcon from './DeskIcon.vue'
import DeskSpinner from './DeskSpinner.vue'
import { readInvestigations, toolLabel, type Overview } from './investigations'
import { useRequest } from './knowledge'
import './prompt-workspace.css'

const overview = ref<Overview>()
const { busy, error, run } = useRequest()
const load = () => run(async () => { overview.value = await readInvestigations() })
onMounted(load)
</script>

<template>
  <article class="config-page model-info">
    <header class="config-header"><h1>模型信息</h1>
      <button class="config-button" :disabled="busy" @click="load"><DeskIcon name="refresh" />刷新配置</button>
    </header>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <DeskSpinner v-if="busy && !overview" />
    <template v-else-if="overview">
      <div class="model-identity">
        <DeskIcon name="model" />
        <div><h2>{{ overview.model || '暂无模型' }}</h2>
          <span class="config-state" :data-state="overview.configured ? '生效中' : '草稿'">
            {{ overview.configured ? '已配置模型凭证' : '待配置模型凭证' }}
          </span>
        </div>
      </div>
      <div class="model-layout">
        <section>
          <h3>执行配置</h3>
          <dl class="model-facts">
            <div><dt>主图步数上限</dt><dd>{{ overview.graph_limit }} 步</dd></div>
            <div><dt>调查分工</dt><dd v-for="agent in overview.agents" :key="agent">{{ agent }}</dd></div>
          </dl>
          <RouterLink class="config-button" to="/manage/assistant">查看调查记录<DeskIcon name="right" /></RouterLink>
        </section>
        <section>
          <h3>工具与节点</h3>
          <ul class="model-tools">
            <li v-for="tool in overview.tools" :key="tool"><strong>{{ toolLabel(tool) }}</strong><code>{{ tool }}</code></li>
          </ul>
        </section>
      </div>
    </template>
  </article>
</template>
