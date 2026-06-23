<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import CodeDiff from '../components/CodeDiff.vue'
import { api } from '../api/client'
import type { DiffResult, ReviewIssue } from '../types'

const props = defineProps<{ issue: ReviewIssue | null; code: string }>()
const result = ref<DiffResult | null>(null)
const loading = ref(false)

async function generate() {
  if (!props.issue) {
    ElMessage.warning('请先从审核页选择一个问题')
    return
  }
  loading.value = true
  try {
    // 修复接口只做高置信度模板补丁；不支持时会返回中文 message 而不是空白失败。
    result.value = await api.fixIssue(props.issue, props.code)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '生成diff失败')
  } finally {
    loading.value = false
  }
}

watch(
  () => props.issue,
  () => {
    // 切换 issue 时清空旧 diff，防止用户误以为补丁仍对应当前问题。
    result.value = null
  },
)
</script>

<template>
  <section class="content-card">
    <div class="review-header">
      <div>
        <h2>自动修复与diff补丁</h2>
        <p v-if="issue">当前问题：{{ issue.file }}:{{ issue.line }} · {{ issue.title }}</p>
        <p v-else>从“智能审核”页面选择一个问题后生成标准 unified diff。</p>
      </div>
      <el-button type="primary" :loading="loading" :disabled="!issue" @click="generate">生成diff</el-button>
    </div>
    <CodeDiff :diff="result?.diff_patch || issue?.diff_patch" :fixed="result?.fixed_code" :message="result?.message" />
  </section>
</template>
