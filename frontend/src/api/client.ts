import type {
  DiffResult,
  EvalResult,
  EvalCompareRow,
  HealthPayload,
  Project,
  RagAnswer,
  RagBuildResult,
  ReviewIssue,
  ReviewResult,
  TreeNode,
} from '../types'

// 所有后端接口统一从这里发出，避免页面里散落 URL 和错误处理逻辑。
// VITE_API_BASE_URL 允许部署时切换网关地址；本地演示默认连接 FastAPI 8000。
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  // FormData 由浏览器自动补 multipart boundary，手动写 Content-Type 反而会破坏上传。
  const response = await fetch(`${API_BASE}${path}`, {
    headers: init?.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) {
    // 后端大部分错误是中文 detail；这里保留原始文本，让页面能直接提示真实原因。
    const detail = await response.text()
    throw new Error(detail || `Request failed: ${response.status}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  // 项目上传完成后立即构建 RAG，页面可以形成“上传 -> 问答/审核”的闭环。
  health: () => request<HealthPayload>('/health'),
  listProjects: () => request<Project[]>('/projects'),
  uploadProject: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return request<Project>('/projects/upload', { method: 'POST', body })
  },
  getTree: (projectId: string) => request<TreeNode[]>(`/projects/${projectId}/tree`),
  buildRag: (projectId: string) =>
    request<RagBuildResult>(`/rag/build/${projectId}`, {
      method: 'POST',
    }),
  queryRag: (projectId: string, question: string, topK = 5) =>
    request<RagAnswer>('/rag/query', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, question, top_k: topK }),
    }),
  reviewProject: (projectId: string) =>
    request<ReviewResult>('/review/project', {
      method: 'POST',
      body: JSON.stringify({ project_id: projectId, use_rag: true }),
    }),
  reviewFile: (content: string, language = 'python', filePath = 'snippet.py') =>
    request<ReviewResult>('/review/file', {
      method: 'POST',
      body: JSON.stringify({ file_path: filePath, language, content }),
    }),
  fixIssue: (issue: ReviewIssue, originalCode: string) =>
    request<DiffResult>('/fix/issue', {
      method: 'POST',
      body: JSON.stringify({ issue, original_code: originalCode }),
    }),
  runEval: (modelVersion = 'base', limit = 10) =>
    request<EvalResult>('/eval/run', {
      method: 'POST',
      body: JSON.stringify({ model_version: modelVersion, dataset_name: 'code_review_eval', limit }),
    }),
  runEvalSuite: (
    // 默认阶段与后端 EvalSuiteRunIn 保持一致，用于展示微调主线的消融对比。
    modelVersions = ['base', 'rag', 'pt', 'sft', 'sft_rag', 'dpo_rag', 'orpo_rag', 'kto_rag'],
    limit = 10,
  ) =>
    request<EvalResult[]>('/eval/run-suite', {
      method: 'POST',
      body: JSON.stringify({ model_versions: modelVersions, dataset_name: 'code_review_eval', limit }),
    }),
  evalResults: () => request<EvalResult[]>('/eval/results'),
  compareEval: () => request<EvalCompareRow[]>('/eval/compare'),
}
