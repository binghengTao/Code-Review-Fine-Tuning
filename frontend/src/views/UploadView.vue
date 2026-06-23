<script setup lang="ts">
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api/client'
import type { Project } from '../types'

const emit = defineEmits<{ created: [project: Project] }>()
const uploading = ref(false)
const selectedFile = ref<File | null>(null)

function beforeUpload(file: File) {
  // Element Plus 的 beforeUpload 返回 false 表示拦截自动上传，改由 submit 串联上传和建索引。
  selectedFile.value = file
  return false
}

async function submit() {
  if (!selectedFile.value) {
    ElMessage.warning('请先选择一个zip项目包')
    return
  }
  uploading.value = true
  try {
    // 上传成功后立即构建 RAG，保证用户进入问答/审核页时已有索引可用。
    const project = await api.uploadProject(selectedFile.value)
    const rag = await api.buildRag(project.id)
    const suffix = rag.warnings.length ? `，提示：${rag.warnings[0]}` : ''
    ElMessage.success(`上传完成，已构建 ${rag.chunk_count} 个代码片段（${rag.vector_store}）${suffix}`)
    emit('created', project)
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '上传失败')
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <section class="content-card split-card">
    <div>
      <p class="eyebrow">Upload</p>
      <h2>上传一个zip源码项目</h2>
      <p>系统会安全解压、过滤无关目录，识别代码文件并写入MySQL，然后立即构建项目级RAG索引。</p>
      <el-upload drag accept=".zip" :auto-upload="false" :before-upload="beforeUpload" :limit="1">
        <div class="upload-icon">ZIP</div>
        <div class="el-upload__text">拖入zip文件，或点击选择</div>
      </el-upload>
      <el-button type="primary" size="large" :loading="uploading" @click="submit">上传并构建RAG</el-button>
    </div>
    <div class="checklist">
      <strong>解析规则</strong>
      <span>过滤 .git、node_modules、dist、build、__pycache__</span>
      <span>支持 Python、Java、JS/TS、Vue、Go、C/C++、SQL 等</span>
      <span>保存文件内容、语言、行数和目录树元信息</span>
      <span>切块后写入 Chroma；不可用时自动降级为本地JSONL索引</span>
    </div>
  </section>
</template>
