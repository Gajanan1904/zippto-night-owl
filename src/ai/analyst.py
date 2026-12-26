"""Orchestrator for NIGHT OWL AI Analyst combining guardrails, allowlisted tools, and providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from config.settings import Settings, get_settings
from src.ai.guardrails import enforce_response_guardrails, inspect_user_query
from src.ai.provider import (
    AIProviderUnavailableError,
    TransportFn,
    run_gemini_analyst,
    run_groq_analyst,
    run_openai_analyst,
)
from src.ai.tools import execute_allowlisted_tool
from streamlit_app.services.data_service import resolve_warehouse_mode


@dataclass(frozen=True)
class AIAnalystStatus:
    """Runtime readiness of the AI Analyst (provider & warehouse independent health)."""

    enabled: bool
    provider: str
    model: str
    available: bool
    status_message: str


@dataclass(frozen=True)
class AIAnalystTurnResult:
    """Structured verified output for a single user prompt in NIGHT OWL AI Analyst."""

    answer_markdown: str
    epistemic_labels: list[str]
    metric_definitions: list[str]
    assumptions: list[str]
    caveats: list[str]
    data_gap_detected: bool
    tool_trace: list[dict[str, Any]]
    provider_used: str
    model_used: str
    warehouse_mode: str
    guardrail_blocked: bool = False
    refusal_category: str = ""
    fallback_suggestions: list[str] = field(default_factory=list)
    token_usage: dict[str, int] = field(default_factory=dict)
    latency_breakdown: dict[str, float] = field(default_factory=dict)


def get_ai_analyst_status(settings: Settings | None = None) -> AIAnalystStatus:
    """Check whether an AI provider is enabled and configured without revealing any key."""
    cfg = settings or get_settings()
    provider = (cfg.ai_provider or "gemini").lower()
    if provider == "gemini":
        model = cfg.gemini_model
    elif provider == "groq":
        model = cfg.groq_model
    else:
        model = cfg.openai_model

    if not cfg.enable_ai_analyst:
        return AIAnalystStatus(
            enabled=False,
            provider=provider,
            model=model,
            available=False,
            status_message="AI Analyst is disabled (`ENABLE_AI_ANALYST=false`). Deterministic analytical modules remain active.",
        )

    if provider == "gemini":
        if not cfg.gemini_api_key:
            return AIAnalystStatus(
                enabled=True,
                provider="gemini",
                model=cfg.gemini_model,
                available=False,
                status_message=(
                    f"AI Provider Unavailable: `GEMINI_API_KEY` is not set for `{cfg.gemini_model}`. "
                    "Add it via local `.env` or Streamlit Cloud Secrets (never fabricated)."
                ),
            )
        return AIAnalystStatus(
            enabled=True,
            provider="gemini",
            model=cfg.gemini_model,
            available=True,
            status_message=f"Connected to Google Gemini (`{cfg.gemini_model}` via `GEMINI_API_KEY`).",
        )

    if provider == "groq":
        if not cfg.groq_api_key:
            return AIAnalystStatus(
                enabled=True,
                provider="groq",
                model=cfg.groq_model,
                available=False,
                status_message=(
                    f"AI Provider Unavailable: `GROQ_API_KEY` is not set for `{cfg.groq_model}`. "
                    "Add it via local `.env` or Streamlit Cloud Secrets (never fabricated)."
                ),
            )
        return AIAnalystStatus(
            enabled=True,
            provider="groq",
            model=cfg.groq_model,
            available=True,
            status_message=f"Connected to Groq (`{cfg.groq_model}` via `GROQ_API_KEY`).",
        )

    if provider == "openai":
        if not cfg.openai_api_key:
            return AIAnalystStatus(
                enabled=True,
                provider="openai",
                model=cfg.openai_model,
                available=False,
                status_message=(
                    f"AI Provider Unavailable: `OPENAI_API_KEY` is not set for `{cfg.openai_model}`."
                ),
            )
        return AIAnalystStatus(
            enabled=True,
            provider="openai",
            model=cfg.openai_model,
            available=True,
            status_message=f"Connected to OpenAI (`{cfg.openai_model}` via `OPENAI_API_KEY`).",
        )

    return AIAnalystStatus(
        enabled=True,
        provider=provider,
        model=model,
        available=False,
        status_message=f"AI Provider Unavailable: unsupported `AI_PROVIDER='{provider}'`. Use `gemini`, `groq`, or `openai`.",
    )


class NightOwlAIAnalyst:
    """Grounded conversational BI assistant enforcing allowlisted analytics and provider safety."""

    def __init__(
        self,
        settings: Settings | None = None,
        transport: TransportFn | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    def ask(
        self,
        prompt: str,
        history: list[dict[str, str]] | None = None,
    ) -> AIAnalystTurnResult:
        """Process one natural-language business query with strict guardrails and real tool calls."""
        wh_mode, _ = resolve_warehouse_mode()

        # 1. Pre-flight guardrails (empty/oversized, PII, raw SQL, credential extraction)
        decision = inspect_user_query(prompt)
        if not decision.allowed:
            return AIAnalystTurnResult(
                answer_markdown=decision.message,
                epistemic_labels=["DATA GAP"],
                metric_definitions=[],
                assumptions=[],
                caveats=["Refused pre-flight by NIGHT OWL privacy and read-only governance guardrails."],
                data_gap_detected=True,
                tool_trace=[],
                provider_used="guardrail",
                model_used="policy_filter",
                warehouse_mode=wh_mode,
                guardrail_blocked=True,
                refusal_category=decision.category,
            )

        # 2. Validate AI provider availability (never fabricate answers when unavailable)
        status = get_ai_analyst_status(self.settings)
        if not status.available:
            raise AIProviderUnavailableError(
                "provider_unavailable",
                status.provider,
                status.model,
                status.status_message,
            )

        # 3. Execute grounded multi-step tool loop strictly on configured provider (no silent switching)
        if status.provider == "gemini":
            exec_res = run_gemini_analyst(
                prompt=prompt,
                api_key=self.settings.gemini_api_key,
                model=self.settings.gemini_model,
                history=history,
                transport=self.transport,
            )
        elif status.provider == "groq":
            exec_res = run_groq_analyst(
                prompt=prompt,
                api_key=self.settings.groq_api_key,
                model=self.settings.groq_model,
                history=history,
                transport=self.transport,
                timeout_seconds=self.settings.groq_timeout_seconds,
            )
        elif status.provider == "openai":
            exec_res = run_openai_analyst(
                prompt=prompt,
                api_key=self.settings.openai_api_key,
                model=self.settings.openai_model,
                history=history,
                transport=self.transport,
            )
        else:
            raise AIProviderUnavailableError(
                "unsupported_provider",
                status.provider,
                status.model,
                status.status_message,
            )

        # 4. Post-generation guardrail enforcement (PII scrub, grounding trace check, stat caveats)
        checked = enforce_response_guardrails(exec_res.structured_payload, exec_res.tool_trace)
        return AIAnalystTurnResult(
            answer_markdown=checked["answer_markdown"],
            epistemic_labels=checked["epistemic_labels"],
            metric_definitions=checked["metric_definitions"],
            assumptions=checked["assumptions"],
            caveats=checked["caveats"],
            data_gap_detected=checked["data_gap_detected"],
            tool_trace=exec_res.tool_trace,
            provider_used=exec_res.provider,
            model_used=exec_res.model,
            warehouse_mode=wh_mode,
            token_usage=exec_res.token_usage,
            latency_breakdown=exec_res.latency_breakdown,
        )


def run_deterministic_tool_preview(tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """Allow direct user inspection of allowlisted warehouse tools even while LLM is unavailable."""
    return execute_allowlisted_tool(tool_name, args or {})
