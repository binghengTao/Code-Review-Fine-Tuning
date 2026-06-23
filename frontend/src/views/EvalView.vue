<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { api } from '../api/client'
import type { EvalCompareRow } from '../types'

// 微调主线的阶段顺序固定在这里，表格和图表都按这个顺序展示，便于答辩讲故事。
const MODEL_FLOW = [
  { key: 'base', label: '原始 Qwen' },
  { key: 'rag', label: 'Qwen + RAG' },
  { key: 'pt', label: 'PT' },
  { key: 'sft', label: 'SFT' },
  { key: 'sft_rag', label: 'SFT + RAG' },
  { key: 'dpo_rag', label: 'DPO + RAG' },
  { key: 'orpo_rag', label: 'ORPO + RAG' },
  { key: 'kto_rag', label: 'KTO + RAG' },
]

const rows = ref<EvalCompareRow[]>([])
const chartEl = ref<HTMLDivElement | null>(null)
const loading = ref(false)
let chart: echarts.ECharts | null = null

const orderedRows = computed(() => {
  // 后端结果按时间返回；前端重新排序，避免多次评测后阶段顺序跳来跳去。
  const order = new Map(MODEL_FLOW.map((item, index) => [item.key, index]))
  return [...rows.value].sort(
    (left, right) => (order.get(left.model_version) ?? 99) - (order.get(right.model_version) ?? 99),
  )
})

function metric(row: EvalCompareRow, key: string) {
  // 指标可能是字符串、布尔值或 null，图表只消费数值，其他情况按 0 处理。
  const value = row[key]
  return typeof value === 'number' ? value : 0
}

function labelOf(key: string) {
  return MODEL_FLOW.find((item) => item.key === key)?.label || key
}

async function refresh() {
  rows.value = await api.compareEval()
  await nextTick()
  // 等表格和 chart 容器完成 DOM 更新后再绘图，避免容器尺寸为 0。
  drawChart()
}

async function runSuite() {
  loading.value = true
  try {
    await api.runEvalSuite(MODEL_FLOW.map((item) => item.key), 10)
    await refresh()
    ElMessage.success('微调链路评测完成')
  } catch (error) {
    ElMessage.error(error instanceof Error ? error.message : '评测失败')
  } finally {
    loading.value = false
  }
}

function drawChart() {
  if (!chartEl.value) return
  // ECharts 实例绑定 DOM，需要先销毁旧实例，防止重复 refresh 后内存泄漏。
  chart?.dispose()
  chart = echarts.init(chartEl.value)
  if (!orderedRows.value.length) {
    // 空状态也使用图表渲染，保证布局高度稳定，不会让表格突然上跳。
    chart.setOption({
      title: { text: '暂无评测结果', left: 'center', top: 'middle', textStyle: { color: '#6b7280' } },
    })
    return
  }
  const labels = orderedRows.value.map((item) => labelOf(item.model_version))
  chart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    grid: { left: 42, right: 20, top: 54, bottom: 42 },
    xAxis: { type: 'category', data: labels, axisLabel: { interval: 0, rotate: 25 } },
    yAxis: { type: 'value', min: 0, max: 1 },
    series: [
      {
        name: '类型命中率',
        type: 'bar',
        data: orderedRows.value.map((item) => metric(item, 'matched_type_rate')),
        itemStyle: { color: '#c2410c' },
      },
      {
        name: '风险匹配率',
        type: 'bar',
        data: orderedRows.value.map((item) => metric(item, 'risk_match_rate')),
        itemStyle: { color: '#15803d' },
      },
      {
        name: 'diff 合规率',
        type: 'bar',
        data: orderedRows.value.map((item) => metric(item, 'diff_format_rate')),
        itemStyle: { color: '#0e7490' },
      },
    ],
  })
}

onMounted(refresh)
onBeforeUnmount(() => {
  // 页面切换时释放 canvas 和监听器，避免 SPA 长时间使用后图表实例堆积。
  chart?.dispose()
  chart = null
})
</script>

<template>
  <section class="content-card">
    <div class="review-header">
      <div>
        <p class="eyebrow">PT → SFT → DPO / ORPO / KTO</p>
        <h2>微调效果评测面板</h2>
        <p class="empty-hint">
          这里用于证明微调的作用：同一批代码审核样本，比较原始模型、RAG、领域增量预训练、SFT 和多种偏好优化。
          如果 Adapter 尚未注册，表格会明确显示“未注册”，不会伪造提升。
        </p>
      </div>
      <el-button type="primary" :loading="loading" @click="runSuite">运行微调链路评测</el-button>
    </div>

    <div class="eval-flow">
      <span v-for="item in MODEL_FLOW" :key="item.key">{{ item.label }}</span>
    </div>

    <div ref="chartEl" class="chart"></div>

    <el-table :data="orderedRows" stripe>
      <el-table-column label="模型阶段" min-width="150">
        <template #default="{ row }">{{ labelOf(row.model_version) }}</template>
      </el-table-column>
      <el-table-column label="类型命中率" width="120">
        <template #default="{ row }">{{ row.matched_type_rate ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="风险匹配率" width="120">
        <template #default="{ row }">{{ row.risk_match_rate ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="diff 合规率" width="120">
        <template #default="{ row }">{{ row.diff_format_rate ?? '-' }}</template>
      </el-table-column>
      <el-table-column label="漏报/误报" width="120">
        <template #default="{ row }">{{ row.miss_count ?? 0 }} / {{ row.false_positive_count ?? 0 }}</template>
      </el-table-column>
      <el-table-column label="Adapter" min-width="130">
        <template #default="{ row }">{{ row.adapter_registered ? '已注册' : '未注册' }}</template>
      </el-table-column>
      <el-table-column label="实际运行模型" min-width="220">
        <template #default="{ row }">{{ row.runtime_model || row.target_runtime_model || '-' }}</template>
      </el-table-column>
    </el-table>
  </section>
</template>
