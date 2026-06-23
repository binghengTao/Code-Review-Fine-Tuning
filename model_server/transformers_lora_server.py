"""Transformers + PEFT LoRA 推理服务入口。

这是训练完成后的本地/云端 Adapter 服务边界：仓库只保留加载代码和 manifest 示例，
不提交 base model 权重或 LoRA Adapter。服务提供 `/generate` 和 OpenAI-compatible
`/v1/chat/completions`，方便后端后续从 Ollama 切到真实微调模型。
"""

from __future__ import annotations

import argparse
import time
from typing import Any


def build_app(base_model: str, adapter_path: str, device: str, max_new_tokens: int):
    """构建 FastAPI 应用，并在第一次请求时懒加载模型。

    懒加载可以让 `/health` 快速启动，也能在依赖缺失时给出明确错误；真正加载
    Qwen2.5-Coder-1.5B + LoRA Adapter 的成本只在第一次生成时支付。
    """
    try:
        import torch
        import uvicorn
        from fastapi import FastAPI
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception as exc:  # pragma: no cover - optional serving dependencies
        raise SystemExit(
            "模型服务依赖未安装。请先安装 torch、transformers、peft、accelerate、fastapi、uvicorn。"
            f" 原始错误: {exc}"
        ) from exc

    app = FastAPI(title="CodeReview-FT LoRA Model Server")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # state 存在闭包中，避免引入全局单例；一个进程只加载一份 tokenizer/model。
    state: dict[str, Any] = {"tokenizer": None, "model": None, "loaded_at": None}

    class Message(BaseModel):
        role: str
        content: str

    class ChatRequest(BaseModel):
        """OpenAI-compatible chat 请求的最小字段集合。"""
        model: str | None = None
        messages: list[Message]
        max_tokens: int | None = None
        temperature: float = 0.2

    class GenerateRequest(BaseModel):
        """后端内部可直接调用的简单 prompt 生成接口。"""
        prompt: str
        max_tokens: int | None = None
        temperature: float = 0.2

    def ensure_loaded() -> None:
        """首次生成前加载 base model 和 LoRA Adapter。"""
        if state["model"] is not None:
            return
        try:
            tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
            model = AutoModelForCausalLM.from_pretrained(
                base_model,
                device_map=device,
                torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
                trust_remote_code=True,
            )
            model = PeftModel.from_pretrained(model, adapter_path)
            model.eval()
            state.update({"tokenizer": tokenizer, "model": model, "loaded_at": time.time()})
        except Exception as exc:
            raise RuntimeError(
                f"Failed to load base model or LoRA adapter. "
                f"base_model={base_model}, adapter_path={adapter_path}"
            ) from exc

    def generate_text(prompt: str, limit: int | None, temperature: float) -> str:
        """统一生成函数，供 /generate 和 /v1/chat/completions 共用。"""
        ensure_loaded()
        tokenizer = state["tokenizer"]
        model = state["model"]
        inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
        outputs = model.generate(
            **inputs,
            max_new_tokens=limit or max_new_tokens,
            do_sample=temperature > 0,
            temperature=temperature,
            pad_token_id=tokenizer.eos_token_id,
        )
        generated = outputs[0][inputs["input_ids"].shape[-1] :]
        return tokenizer.decode(generated, skip_special_tokens=True).strip()

    @app.get("/health")
    def health():
        """返回服务、GPU 和 Adapter 加载状态。"""
        gpu_available = torch.cuda.is_available()
        gpu_info = None
        if gpu_available:
            gpu_info = {
                "name": torch.cuda.get_device_name(0),
                "memory_total_gb": round(torch.cuda.get_device_properties(0).total_memory / 1024**3, 1),
            }
        return {
            "ok": True,
            "base_model": base_model,
            "adapter_path": adapter_path,
            "loaded": state["model"] is not None,
            "loaded_at": state["loaded_at"],
            "gpu": gpu_info,
            "cuda_available": gpu_available,
        }

    @app.post("/generate")
    def generate(payload: GenerateRequest):
        """简单生成接口，适合后端内部集成或 curl 烟测。"""
        return {"response": generate_text(payload.prompt, payload.max_tokens, payload.temperature)}

    @app.post("/v1/chat/completions")
    def chat_completions(payload: ChatRequest):
        """OpenAI-compatible 响应形状，使用 tokenizer 原生 chat template。"""
        ensure_loaded()
        tokenizer = state["tokenizer"]
        messages = [{"role": m.role, "content": m.content} for m in payload.messages]
        prompt = tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        text = generate_text(prompt, payload.max_tokens, payload.temperature)
        return {
            "id": "codereview-ft-local",
            "object": "chat.completion",
            "model": payload.model or adapter_path,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
        }

    @app.on_event("shutdown")
    def shutdown():
        if state["model"] is not None:
            del state["model"]
            del state["tokenizer"]
            state["model"] = None
            state["tokenizer"] = None
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    return app, uvicorn


def main() -> None:
    """命令行启动入口。"""
    parser = argparse.ArgumentParser(description="Serve Qwen2.5-Coder with a LoRA Adapter.")
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-Coder-1.5B-Instruct")
    parser.add_argument("--adapter-path", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--max-new-tokens", type=int, default=1024)
    args = parser.parse_args()
    app, uvicorn = build_app(args.base_model, args.adapter_path, args.device, args.max_new_tokens)
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
