"""Model execution helpers for Ollama, LoRA, and offline fallback."""

from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ModelExecutionTarget:
    """Describe which runtime should handle a generation request."""

    requested_name: str
    runtime_model: str
    base_model: str
    adapter_path: str | None = None
    use_lora: bool = False


@dataclass(frozen=True)
class ModelExecutionResult:
    """Carry model output plus execution metadata for callers and evals."""

    text: str
    model: str
    execution_backend: str
    adapter_service_ready: bool | None = None
    adapter_status_message: str | None = None


class ModelService:
    """Encapsulate model availability checks and truthful runtime routing."""

    async def available_ollama_models(self) -> list[str]:
        status = await self.ollama_status()
        return status["models"]

    async def ollama_status(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{settings.ollama_base_url}/api/tags")
                response.raise_for_status()
                data = response.json()
                models = [item.get("name", "") for item in data.get("models", []) if item.get("name")]
                return {"ok": True, "base_url": settings.ollama_base_url, "models": models}
        except Exception as exc:
            logger.warning("Ollama health check failed: %s", exc)
            return {"ok": False, "base_url": settings.ollama_base_url, "models": [], "error": str(exc)}

    async def lora_status(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(f"{settings.lora_base_url}/health")
                response.raise_for_status()
                data = response.json()
                return {**data, "ok": True, "base_url": settings.lora_base_url}
        except Exception as exc:
            logger.warning("LoRA health check failed: %s", exc)
            return {"ok": False, "base_url": settings.lora_base_url, "error": str(exc)}

    async def select_runtime_model(self, requested: str | None = None) -> str:
        available = await self.available_ollama_models()
        candidates = [
            requested,
            "qwen2.5-coder:3b",
            "qwen2.5-coder:3b-instruct",
            settings.ollama_fallback_model,
        ]
        for candidate in candidates:
            if candidate and candidate in available:
                return candidate
        return settings.ollama_fallback_model

    async def generate_via_lora(
        self, prompt: str, target: ModelExecutionTarget, max_tokens: int = 2048
    ) -> ModelExecutionResult:
        try:
            async with httpx.AsyncClient(timeout=settings.model_timeout_seconds) as client:
                response = await client.post(
                    f"{settings.lora_base_url}/v1/chat/completions",
                    json={
                        "model": target.runtime_model,
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": max_tokens,
                        "temperature": 0.1,
                    },
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"].strip()
                return ModelExecutionResult(
                    text=content,
                    model=target.runtime_model,
                    execution_backend="lora",
                    adapter_service_ready=True,
                    adapter_status_message="LoRA adapter ready.",
                )
        except Exception as exc:
            logger.warning("LoRA generation failed: %s", exc)
            return ModelExecutionResult(
                text=self._adapter_unavailable_response(target, f"LoRA generation failed: {exc}"),
                model=f"adapter-error:{target.runtime_model}",
                execution_backend="adapter-error",
                adapter_service_ready=False,
                adapter_status_message=str(exc),
            )

    async def generate(
        self, prompt: str, requested_model: str | ModelExecutionTarget | None = None
    ) -> ModelExecutionResult:
        target = self._coerce_target(requested_model)
        if target.use_lora:
            status = await self.lora_status()
            ready, message = self._lora_target_ready(target, status)
            if not ready:
                return ModelExecutionResult(
                    text=self._adapter_unavailable_response(target, message),
                    model=f"adapter-unavailable:{target.runtime_model}",
                    execution_backend="adapter-unavailable",
                    adapter_service_ready=False,
                    adapter_status_message=message,
                )
            return await self.generate_via_lora(prompt, target)

        model = await self.select_runtime_model(target.runtime_model)
        try:
            async with httpx.AsyncClient(timeout=settings.model_timeout_seconds) as client:
                response = await client.post(
                    f"{settings.ollama_base_url}/api/generate",
                    json={"model": model, "prompt": prompt, "stream": False},
                )
                response.raise_for_status()
                data = response.json()
                return ModelExecutionResult(
                    text=data.get("response", "").strip(),
                    model=model,
                    execution_backend="ollama",
                )
        except Exception as exc:
            logger.warning("Model generation failed, using offline fallback: %s", exc)
            return ModelExecutionResult(
                text=self._offline_response(str(exc)),
                model="offline-rule-engine",
                execution_backend="offline",
            )

    def _coerce_target(
        self, requested_model: str | ModelExecutionTarget | None
    ) -> ModelExecutionTarget:
        if isinstance(requested_model, ModelExecutionTarget):
            return requested_model
        if isinstance(requested_model, str) and not requested_model.strip():
            logger.warning("_coerce_target received empty model name, falling back to primary model")
        requested_name = (requested_model or settings.primary_model).strip() or settings.primary_model
        return ModelExecutionTarget(
            requested_name=requested_name,
            runtime_model=requested_name,
            base_model=settings.primary_model,
        )

    def _lora_target_ready(self, target: ModelExecutionTarget, status: dict) -> tuple[bool, str]:
        if not status.get("ok"):
            return False, f"LoRA service unavailable: {status.get('error', 'unknown error')}"
        if not target.adapter_path:
            return False, "No registered adapter path is available for this target."
        if not status.get("loaded"):
            return False, "LoRA service is running but has not loaded an adapter yet."
        loaded_adapter = status.get("adapter_path")
        if self._normalize_adapter_path(loaded_adapter) != self._normalize_adapter_path(
            target.adapter_path
        ):
            return False, "Loaded LoRA adapter does not match the requested adapter target."
        return True, "LoRA adapter ready."

    def _normalize_adapter_path(self, adapter_path: str | None) -> str | None:
        if not adapter_path:
            return None
        candidate = Path(adapter_path)
        if not candidate.is_absolute():
            candidate = REPO_ROOT / candidate
        return candidate.resolve(strict=False).as_posix().lower()

    def _offline_response(self, error: str) -> str:
        logger.error("Model generation failed: %s", error)
        return (
            "Current model service is unavailable, so the system fell back to offline rule-only guidance.\n\n"
            "Review findings may still come from deterministic rules, but this run should not be treated as "
            "real model inference."
        )

    def _adapter_unavailable_response(self, target: ModelExecutionTarget, message: str) -> str:
        logger.warning(
            "Adapter unavailable for target %s (adapter_path=%s): %s",
            target.runtime_model, target.adapter_path, message,
        )
        return (
            "This request targets a fine-tuned adapter, but the LoRA runtime is not ready for it.\n\n"
            "Deterministic rule findings may still be returned, but this run must not be treated as a real "
            "adapter-backed review or evaluation."
        )


model_service = ModelService()
