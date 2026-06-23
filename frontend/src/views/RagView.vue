<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'
import type { RagAnswer } from '../types'

const props = defineProps<{ projectId: string }>()
const question = ref('这个项目里最可能的安全风险在哪里？')
const loading = ref(false)
const result = ref<RagAnswer | null>(null)
// 没选项目或问题为空时禁用按钮，避免发出后端必然失败的请求。
const canAsk = computed(() => Boolean(props.projectId) && question.value.trim().length > 0)

async function ask() {
  if (!props.projectId) {
    ElMessage.warning('请先选择项目')
    return
  }
  loading.value = true
  try {
    // 后端会基于项目索引检索片段；如果 Chroma 不可用，会自动走 JSONL fallback。
    result.value = await api.queryRag(props.projectId, question.value.trim())
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '问答失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="content-card">
    <h2>项目级RAG问答</h2>
    <div class="query-row">
      <el-input v-model="question" size="large" placeholder="输入关于项目代码的问题" @keyup.enter="ask" />
      <el-button type="primary" size="large" :loading="loading" :disabled="!canAsk" @click="ask">提问</el-button>
    </div>
    <p v-if="!projectId" class="empty-hint">请先上传或选择项目，系统会自动确保 RAG 索引可用。</p>
    <div v-if="result" class="rag-result">
      <article class="answer-card">
        <p class="eyebrow">Model · {{ result.model }}</p>
        <pre>{{ result.answer }}</pre>
      </article>
      <article class="context-list">
        <h3>检索片段</h3>
        <p v-if="!result.contexts.length" class="empty-hint">没有检索到相关片段，请先确认项目中包含可识别代码文件。</p>
        <div v-for="ctx in result.contexts" :key="`${ctx.file_path}-${ctx.start_line}`" class="context-item">
          <strong>{{ ctx.file_path }}:{{ ctx.start_line }}-{{ ctx.end_line }}</strong>
          <span>score {{ ctx.score.toFixed(3) }}</span>
          <pre>{{ ctx.content }}</pre>
        </div>
      </article>
    </div>
  </section>
</template>
