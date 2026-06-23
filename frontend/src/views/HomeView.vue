<script setup lang="ts">
import MetricCard from '../components/MetricCard.vue'
import type { HealthPayload, Project } from '../types'

// 首页是演示仪表盘，只消费上层传入的健康状态和当前项目，不直接发请求。
defineProps<{ health: HealthPayload | null; project?: Project }>()
</script>

<template>
  <section class="hero-card">
    <div>
      <p class="eyebrow">V1 → V2 → V3</p>
      <h2>从项目源码上传，到RAG理解、智能审核、diff修复和微调评测闭环。</h2>
      <p class="hero-copy">
        当前实现优先保证可演示链路：上传zip项目、解析目录、构建代码知识库、基于检索片段问答、输出结构化审核结果，并为QLoRA/DPO训练保留完整工程入口。
      </p>
    </div>
    <div class="orbit-card">
      <span>Qwen2.5-Coder-1.5B</span>
      <strong>主线模型</strong>
      <small>本地 qwen3:4b 作为临时推理/对照模型</small>
    </div>
  </section>

  <section class="metric-grid">
    <MetricCard label="MySQL" value="必选" detail="项目、文件、任务、评测数据" />
    <MetricCard label="Redis" :value="health?.redis.ok ? 'OK' : '待启动'" detail="任务队列与状态缓存" />
    <MetricCard label="Ollama" :value="health?.ollama_models.length || 0" detail="本地可用模型数量" />
    <MetricCard label="当前项目" :value="project?.name || '暂无'" detail="上传zip后自动切换" />
  </section>

  <section class="timeline-card">
    <div class="timeline-step done">V1 基础可演示：上传、解析、RAG、审核</div>
    <div class="timeline-step">V2 简历增强：QLoRA、diff、评测图表</div>
    <div class="timeline-step">V3 高阶加分：DPO、模型服务、Docker部署</div>
  </section>
</template>
