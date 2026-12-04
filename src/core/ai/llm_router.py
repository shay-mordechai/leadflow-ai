import logging
from enum import Enum
from typing import Any, Protocol

from fastapi.concurrency import run_in_threadpool
from google.genai import types

logger = logging.getLogger(__name__)


class TaskComplexity(str, Enum):
    """Defines task complexity tiers for cost-optimized model routing."""

    LOW = "low"  # Simple classification, formatting, basic FAQ -> gemini-flash-lite-latest
    STANDARD = "std"  # Active WhatsApp lead conversation -> gemini-flash-latest
    HIGH = "high"  # Complex sales negotiation -> gemini-flash-latest (with fallback)


GEMINI_REQUEST_TIMEOUT_MS = 7_000


class TenantBudgetExceededError(Exception):
    """Raised when a tenant exceeds their allocated monthly token quota."""


class GeminiClientProtocol(Protocol):
    """Protocol interface for the underlying Gemini engine."""

    async def generate(self, model: str, prompt: str, **kwargs: Any) -> str: ...


class GeminiTieredRouter:
    """
    Routes AI requests across Gemini model tiers (Flash-Lite vs. Flash)
    based on task complexity, enforces per-tenant token budgets,
    and provides automatic fallback for high availability.
    """

    MODEL_LITE = "gemini-flash-lite-latest"
    MODEL_FLASH = "gemini-flash-latest"

    def __init__(self, gemini_client: GeminiClientProtocol, redis_client: Any = None) -> None:
        self.gemini = gemini_client
        self.redis = redis_client
        # In-memory fallback counter if Redis is not active in local/test environments
        self._local_usage: dict[str, int] = {}

    def select_models(self, complexity: TaskComplexity) -> tuple[str, str]:
        """Select the lowest-latency model that can safely handle the task."""
        if complexity == TaskComplexity.HIGH:
            return (self.MODEL_FLASH, self.MODEL_LITE)
        return (self.MODEL_LITE, self.MODEL_LITE)

    async def verify_and_record_budget(
        self,
        tenant_id: str,
        estimated_tokens: int,
        max_monthly_tokens: int = 500_000,
    ) -> None:
        """Enforces per-tenant token limits to prevent cost spikes."""
        key = f"tenant:{tenant_id}:monthly_tokens"

        if self.redis is not None:
            current_usage = await self.redis.incrby(key, estimated_tokens)
            if current_usage > max_monthly_tokens:
                await self.redis.decrby(key, estimated_tokens)
                self._emit_quota_exceeded(
                    tenant_id, current_usage - estimated_tokens, max_monthly_tokens
                )
                raise TenantBudgetExceededError(f"Tenant {tenant_id} exceeded monthly token quota.")
        else:
            current_usage = self._local_usage.get(key, 0) + estimated_tokens
            if current_usage > max_monthly_tokens:
                self._emit_quota_exceeded(
                    tenant_id, self._local_usage.get(key, 0), max_monthly_tokens
                )
                raise TenantBudgetExceededError(f"Tenant {tenant_id} exceeded monthly token quota.")
            self._local_usage[key] = current_usage

    async def route_and_generate(
        self,
        tenant_id: str,
        prompt: str,
        complexity: TaskComplexity = TaskComplexity.STANDARD,
        max_monthly_tokens: int = 500_000,
        response_schema: Any | None = None,
        tools: list[Any] | None = None,
        system_instruction: str | None = None,
        chat_history: list[Any] | None = None,
        **kwargs: Any,
    ) -> Any:
        """
        Validates tenant budget, selects the cost-optimal Gemini model,
        and executes with automatic failover and quota rollback on failure.
        """
        # Rough token estimation (~4 characters per token)
        estimated_tokens = max(len(prompt) // 4, 50)
        await self.verify_and_record_budget(tenant_id, estimated_tokens, max_monthly_tokens)

        primary_model, fallback_model = self.select_models(complexity)

        generation_config_args: dict[str, Any] = {
            "max_output_tokens": kwargs.pop("max_output_tokens", 1024),
            "temperature": kwargs.pop("temperature", 0.2),
        }
        if response_schema is not None:
            generation_config_args["response_mime_type"] = "application/json"
            generation_config_args["response_schema"] = response_schema
        if system_instruction is not None:
            generation_config_args["system_instruction"] = system_instruction
        if tools:
            generation_config_args["tools"] = tools

        config = types.GenerateContentConfig(**generation_config_args)
        contents = chat_history if chat_history is not None else prompt

        try:
            logger.info(
                "Routing AI request",
                extra={
                    "tenant_id": tenant_id,
                    "model": primary_model,
                    "complexity": complexity.value,
                },
            )
            response = await run_in_threadpool(
                self.gemini.models.generate_content,
                model=primary_model,
                contents=contents,
                config=config,
            )
            await self._reconcile_actual_tokens(tenant_id, estimated_tokens, response)
            return response
        except Exception as primary_err:
            logger.warning(
                f"Primary model {primary_model} failed ({primary_err}). Failing over to {fallback_model}."
            )
            try:
                return await run_in_threadpool(
                    self.gemini.models.generate_content,
                    model=fallback_model,
                    contents=contents,
                    config=config,
                )
            except Exception as fallback_err:
                # Quota Rollback on total failure
                logger.error(f"Both models failed. Releasing reserved budget for {tenant_id}.")
                await self.release_budget(tenant_id, estimated_tokens)
                raise fallback_err

    async def release_budget(self, tenant_id: str, estimated_tokens: int) -> None:
        """Rolls back token reservation in Redis or local tracking on failure."""
        key = f"tenant:{tenant_id}:monthly_tokens"
        if self.redis is not None:
            try:
                await self.redis.decrby(key, estimated_tokens)
            except Exception as e:
                logger.warning(f"Failed to release budget in Redis: {e}")
        else:
            current = self._local_usage.get(key, 0)
            self._local_usage[key] = max(0, current - estimated_tokens)

    def _emit_quota_exceeded(
        self, tenant_id: str, current_usage: int, max_monthly_tokens: int
    ) -> None:
        """Emit a high-priority FinOps alert when a tenant hits their monthly token cap."""
        try:
            from src.core.monitoring.telemetry import emit_event

            emit_event(
                actor_id=str(tenant_id),
                tenant_id=str(tenant_id),
                action="llm.quota_exceeded",
                severity="HIGH",
                details={
                    "current_usage": current_usage,
                    "max_monthly_tokens": max_monthly_tokens,
                },
                forward_webhook=True,
            )
        except Exception as exc:
            logger.debug("Quota exceeded telemetry skipped: %s", exc)

    async def _reconcile_actual_tokens(
        self, tenant_id: str, estimated_tokens: int, response: Any
    ) -> None:
        """Adjust reserved token counter using actual usage_metadata returned by Gemini."""
        usage_meta = getattr(response, "usage_metadata", None)
        if not usage_meta:
            return
        actual_total = getattr(usage_meta, "total_token_count", 0) or 0
        if actual_total <= 0:
            p_tok = getattr(usage_meta, "prompt_token_count", 0) or 0
            c_tok = getattr(usage_meta, "candidates_token_count", 0) or 0
            actual_total = p_tok + c_tok
        if actual_total <= 0:
            return

        delta = int(actual_total) - int(estimated_tokens)
        key = f"tenant:{tenant_id}:monthly_tokens"
        if self.redis is not None:
            try:
                if delta > 0:
                    await self.redis.incrby(key, delta)
                elif delta < 0:
                    await self.redis.decrby(key, abs(delta))
            except Exception as exc:
                logger.debug("Failed to reconcile actual tokens in Redis: %s", exc)
        else:
            current = self._local_usage.get(key, 0)
            self._local_usage[key] = max(0, current + delta)
