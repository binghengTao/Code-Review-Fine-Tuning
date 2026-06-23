export type Risk = 'high' | 'medium' | 'low'

// 这些 TypeScript 类型镜像 backend/app/schemas/api.py，是前后端契约的前端版本。
// 当后端响应字段变化时优先同步这里，避免页面运行到一半才暴露字段名错误。
export interface Project {
  id: string
  name: string
  language?: string | null
  status: string
  file_count: number
  line_count: number
  language_stats?: Record<string, number> | null
  created_at: string
}

export interface TreeNode {
  name: string
  path: string
  type: 'directory' | 'file'
  language?: string | null
  line_count: number
  children: TreeNode[]
}

export interface RagContext {
  file_path: string
  start_line: number
  end_line: number
  score: number
  content: string
}

export interface RagAnswer {
  answer: string
  contexts: RagContext[]
  model: string
}

export interface RagBuildResult {
  // warnings 用于展示 Chroma 降级到 JSONL fallback 等非致命问题。
  project_id: string
  chunk_count: number
  vector_store: string
  message: string
  warnings: string[]
}

export interface ReviewIssue {
  // 审核、自动修复和评测共用同一个 issue 结构，字段要保持稳定。
  id?: string | null
  file: string
  line: number
  risk: Risk
  type: string
  title: string
  description: string
  suggestion: string
  diff_patch?: string | null
}

export interface ReviewResult {
  summary: string
  issues: ReviewIssue[]
  task_id?: string | null
  model: string
}

export interface DiffResult {
  file_path: string
  diff_patch: string
  fixed_code: string
  message?: string | null
}

export type EvalMetricValue = number | string | boolean | null

export interface EvalResult {
  // metrics 保持 Record，是为了容纳后续新增的微调指标而不频繁修改表格结构。
  id: string
  model_version: string
  dataset_name: string
  metrics: Record<string, EvalMetricValue>
  created_at: string
}

export type EvalCompareRow = Record<string, EvalMetricValue> & {
  model_version: string
  dataset_name: string
  created_at?: string
}

export interface HealthPayload {
  // 首页只做状态展示，不在前端绕过 Redis/模型/RAG 的后端依赖判断。
  app: string
  env: string
  redis: { ok: boolean; url: string; error?: string }
  ollama: { ok: boolean; base_url: string; models: string[]; error?: string }
  ollama_models: string[]
  rag: {
    chroma_available: boolean
    chroma_dir: string
    fallback_dir: string
    message: string
  }
}
