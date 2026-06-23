# CodeReview-FT

基于 Qwen2.5-Coder 的多阶段代码审查微调工程，包含完整管线：数据生成 → QLoRA 训练（PT/SFT/DPO/ORPO/KTO）→ RAG 检索 → 自动修复 → 消融评测。

## 技术栈

| 层 | 技术 |
|------|------|
| 后端 | Python 3.11 / FastAPI / SQLAlchemy / Redis / ChromaDB |
| 前端 | Vue 3 / TypeScript / Element Plus / ECharts / Monaco Editor |
| 训练 | LLaMA-Factory / QLoRA / PT / SFT / DPO / ORPO / KTO |
| 模型 | Qwen2.5-Coder-1.5B-Instruct |
| 部署 | Docker Compose (MySQL 8.4 / Redis 7.4) |

## 功能模块

- **项目管理** — ZIP 上传、安全解压、语言检测、目录树
- **RAG 检索** — 代码分块、向量索引、语义搜索
- **代码审查** — 规则引擎（7条规则）+ LLM 审查，输出结构化 JSON
- **自动修复** — 确定性修复模板 + Unified Diff 格式
- **评估面板** — 多阶段消融对比（类型命中率、风险匹配率、误报/漏报）
- **实验记录** — 训练前后评测自动对比，超参数归档

## 微调管线

```
原始规则模板 → 生成训练数据 (420条PT + 420条SFT + 偏好数据)
     ↓
PT（预训练）→ 让模型熟悉代码审查语境
     ↓
SFT（监督微调）→ 输出结构化中文审查 JSON
     ↓
DPO / ORPO / KTO（偏好优化）→ 偏向高质量、可修复的审查结果
     ↓
注册 Adapter → 评测面板对比各阶段效果
```

## ⚠️ 重要说明

**代码框架已完整，但 QLoRA 微调训练尚未执行。** 目前状态：

| 项 | 状态 |
|------|:--:|
| 前端/后端/RAG/评测 | ✅ 可运行 |
| 训练数据 | ✅ 已生成 |
| LLaMA-Factory 配置 | ✅ 已适配 1.5B |
| QLoRA 微调训练 | ❌ 未执行（需 RTX 3060 6GB+） |
| LoRA Adapter | ❌ 未生成 |
| 评测对比 | ⚠️ 规则引擎模式可用 |

## 快速开始

```bash
# 安装依赖
conda env create -n codereview-ft python=3.11
conda activate codereview-ft
pip install -r backend/requirements.txt
pip install -r finetune/requirements.txt

# 启动服务
docker-compose up -d mysql redis
cd backend && uvicorn app.main:app --reload --port 8000
cd frontend && npm install && npm run dev

# 生成训练数据
python finetune/scripts/generate_training_corpus.py

# 验证数据
python finetune/scripts/validate_dataset.py
```

## 目录结构

```
CodeReview-FT/
├── backend/           # FastAPI 后端
├── frontend/          # Vue 3 前端
├── finetune/          # 训练配置、数据集、脚本
│   ├── configs/       # YAML 训练配置 (PT/SFT/DPO/ORPO/KTO)
│   ├── data/          # 训练数据 (raw + processed)
│   └── scripts/       # 数据生成/验证/训练/注册脚本
├── model_server/      # LoRA 推理服务器
├── eval/              # 评测用例和脚本
├── experiments/       # 实验记录输出
├── notebooks/         # Jupyter 数据分析
└── docs/              # 项目文档
```

## License

MIT
