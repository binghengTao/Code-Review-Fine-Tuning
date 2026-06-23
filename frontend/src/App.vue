<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import HomeView from './views/HomeView.vue'
import UploadView from './views/UploadView.vue'
import ExplorerView from './views/ExplorerView.vue'
import RagView from './views/RagView.vue'
import ReviewView from './views/ReviewView.vue'
import FixView from './views/FixView.vue'
import EvalView from './views/EvalView.vue'
import { api } from './api/client'
import type { HealthPayload, Project, ReviewIssue } from './types'

type TabKey = 'home' | 'upload' | 'explorer' | 'rag' | 'review' | 'fix' | 'eval'

// App 作为轻量状态容器：只保存全局项目选择、健康状态和“审核 -> 修复”的交接数据。
const active = ref<TabKey>('home')
const projects = ref<Project[]>([])
const selectedProjectId = ref('')
const health = ref<HealthPayload | null>(null)
const latestIssue = ref<ReviewIssue | null>(null)
const latestCode = ref('def divide(a, b):\n    return a / b\n')

const selectedProject = computed(() => projects.value.find((item) => item.id === selectedProjectId.value))

// 导航定义集中维护，避免模板里重复 label/hint，也方便后续增加 V3 页面。
const navItems: { key: TabKey; label: string; hint: string }[] = [
  { key: 'home', label: '首页', hint: '项目能力与运行状态' },
  { key: 'upload', label: '项目上传', hint: 'zip解析与索引入口' },
  { key: 'explorer', label: '代码解析', hint: '目录树与语言统计' },
  { key: 'rag', label: '项目问答', hint: '基于代码片段回答' },
  { key: 'review', label: '智能审核', hint: '风险列表与补丁建议' },
  { key: 'fix', label: '自动修复', hint: '标准diff对比' },
  { key: 'eval', label: '评测面板', hint: '模型消融与指标' },
]

async function refreshProjects() {
  try {
    projects.value = await api.listProjects()
    // 首次进入或上传后自动选中第一个项目，减少演示时的手动步骤。
    if (!selectedProjectId.value && projects.value.length) {
      selectedProjectId.value = projects.value[0].id
    }
  } catch {
    projects.value = []
  }
}

async function refreshHealth() {
  try {
    health.value = await api.health()
  } catch {
    // 健康检查失败不阻断页面加载；顶部状态会自然显示为待启动/未连接。
    health.value = null
  }
}

function handleProjectCreated(project: Project) {
  // 上传成功后切到目录树页，让用户立即看到解析结果和语言统计。
  selectedProjectId.value = project.id
  refreshProjects()
  active.value = 'explorer'
}

function handleIssue(issue: ReviewIssue, code: string) {
  // 审核页只负责发现问题；修复页需要 issue + 原始代码来生成 diff。
  latestIssue.value = issue
  latestCode.value = code
  active.value = 'fix'
}

onMounted(async () => {
  await refreshHealth()
  await refreshProjects()
})
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">CR</div>
        <div>
          <strong>CodeReview-FT</strong>
          <span>Qwen微调代码审核平台</span>
        </div>
      </div>

      <nav class="nav-list">
        <button
          v-for="item in navItems"
          :key="item.key"
          class="nav-item"
          :class="{ active: active === item.key }"
          @click="active = item.key"
        >
          <span>{{ item.label }}</span>
          <small>{{ item.hint }}</small>
        </button>
      </nav>

      <div class="project-picker">
        <label>当前项目</label>
        <el-select v-model="selectedProjectId" placeholder="暂无项目" filterable>
          <el-option v-for="project in projects" :key="project.id" :label="project.name" :value="project.id" />
        </el-select>
      </div>
    </aside>

    <main class="main-panel">
      <header class="topbar">
        <div>
          <p class="eyebrow">Project-level RAG · QLoRA · DPO · Diff Patch</p>
          <h1>{{ navItems.find((item) => item.key === active)?.label }}</h1>
        </div>
        <div class="status-pills">
          <span :class="['pill', health?.redis.ok ? 'ok' : 'warn']">Redis {{ health?.redis.ok ? 'OK' : '待启动' }}</span>
          <span :class="['pill', health?.ollama_models.length ? 'ok' : 'warn']">
            Ollama {{ health?.ollama_models.length ? health?.ollama_models.join(', ') : '未连接' }}
          </span>
        </div>
      </header>

      <HomeView v-if="active === 'home'" :health="health" :project="selectedProject" />
      <UploadView v-else-if="active === 'upload'" @created="handleProjectCreated" />
      <ExplorerView v-else-if="active === 'explorer'" :project="selectedProject" />
      <RagView v-else-if="active === 'rag'" :project-id="selectedProjectId" />
      <ReviewView
        v-else-if="active === 'review'"
        :project-id="selectedProjectId"
        @send-to-fix="handleIssue"
      />
      <FixView v-else-if="active === 'fix'" :issue="latestIssue" :code="latestCode" />
      <EvalView v-else-if="active === 'eval'" />
    </main>
  </div>
</template>
