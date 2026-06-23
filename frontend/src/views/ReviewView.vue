<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'
import type { ReviewIssue, ReviewResult } from '../types'

const props = defineProps<{ projectId: string }>()
const emit = defineEmits<{ sendToFix: [issue: ReviewIssue, code: string] }>()

const sampleCode = ref("def divide(a, b):\n    return a / b\n\npassword = 'demo-secret'\n")
const result = ref<ReviewResult | null>(null)
const loading = ref(false)
// 后端保留 high/medium/low 英文字段，前端负责中文化展示，避免破坏 API 契约。
const riskLabels: Record<string, string> = {
  high: '高风险',
  medium: '中风险',
  low: '低风险',
}

async function reviewSnippet() {
  // 示例代码用于无项目时也能演示结构化审核、风险中文展示和 diff 入口。
  loading.value = true
  try {
    result.value = await api.reviewFile(sampleCode.value)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '审核失败')
  } finally {
    loading.value = false
  }
}

async function reviewProject() {
  if (!props.projectId) {
    ElMessage.warning('请先选择项目')
    return
  }
  loading.value = true
  try {
    // 项目审核后端会自动确保 RAG 索引存在，所以前端只需要传项目 id。
    result.value = await api.reviewProject(props.projectId)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '项目审核失败')
  } finally {
    loading.value = false
  }
}

function riskClass(risk: string) {
  // 风险等级映射到 CSS class，样式和业务枚举保持松耦合。
  return `risk-${risk}`
}
</script>

<template>
  <section class="content-card">
    <div class="review-header">
      <div>
        <h2>智能代码审核</h2>
        <p>返回固定JSON结构：问题、风险等级、原因、建议和可选diff补丁。</p>
      </div>
      <div class="button-row">
        <el-button :loading="loading" @click="reviewSnippet">审核示例代码</el-button>
        <el-button type="primary" :loading="loading" :disabled="!projectId" @click="reviewProject">审核当前项目</el-button>
      </div>
    </div>

    <el-input v-model="sampleCode" type="textarea" :rows="8" class="code-input" />

    <section v-if="result" class="review-result">
      <div class="result-summary">
        <strong>{{ result.summary }}</strong>
        <span>{{ result.model }}</span>
      </div>
      <el-table :data="result.issues" stripe>
        <el-table-column label="风险" width="90">
          <template #default="{ row }">
            <span :class="['risk-badge', riskClass(row.risk)]">{{ riskLabels[row.risk] || row.risk }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="file" label="文件" min-width="160" />
        <el-table-column prop="line" label="行" width="70" />
        <el-table-column prop="title" label="问题" min-width="180" />
        <el-table-column prop="suggestion" label="建议" min-width="220" />
        <el-table-column label="修复" width="110">
          <template #default="{ row }">
            <el-button size="small" @click="emit('sendToFix', row, sampleCode)">生成diff</el-button>
          </template>
        </el-table-column>
      </el-table>
    </section>
  </section>
</template>
