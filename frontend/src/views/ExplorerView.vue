<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ProjectTree from '../components/ProjectTree.vue'
import MetricCard from '../components/MetricCard.vue'
import { api } from '../api/client'
import type { Project, TreeNode } from '../types'

const props = defineProps<{ project?: Project }>()
const tree = ref<TreeNode[]>([])
const loading = ref(false)

// 语言统计直接来自后端解析结果；前端只负责转成表格行。
const languageRows = computed(() =>
  Object.entries(props.project?.language_stats || {}).map(([language, count]) => ({ language, count })),
)

watch(
  () => props.project?.id,
  async (id) => {
    if (!id) return
    loading.value = true
    try {
      // 目录树按需加载，避免首页切换项目时一次拉取所有文件内容。
      tree.value = await api.getTree(id)
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)
</script>

<template>
  <section v-if="!project" class="empty-state">还没有选择项目。先去“项目上传”上传一个zip包。</section>
  <template v-else>
    <section class="metric-grid">
      <MetricCard label="项目名" :value="project.name" :detail="project.status" />
      <MetricCard label="代码文件" :value="project.file_count" detail="过滤后有效文件" />
      <MetricCard label="总代码行" :value="project.line_count" detail="用于审核和RAG" />
      <MetricCard label="主语言" :value="project.language || '-'" detail="按文件数量统计" />
    </section>

    <section class="content-card two-column">
      <div>
        <h2>项目目录树</h2>
        <ProjectTree v-loading="loading" :nodes="tree" />
      </div>
      <div>
        <h2>语言占比</h2>
        <el-table :data="languageRows" stripe>
          <el-table-column prop="language" label="语言" />
          <el-table-column prop="count" label="文件数" />
        </el-table>
      </div>
    </section>
  </template>
</template>
