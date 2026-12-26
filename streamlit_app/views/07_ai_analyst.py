"""Module E/G: NIGHT OWL AI Analyst — Evidence-Backed Two-Pane Conversational BI Workspace."""

from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from config.settings import get_settings
from src.ai.analyst import (
    AIAnalystTurnResult,
    NightOwlAIAnalyst,
    get_ai_analyst_status,
    run_deterministic_tool_preview,
)
from src.ai.provider import AIProviderUnavailableError
from src.ai.tools import TOOL_REGISTRY, ToolValidationError
from streamlit_app.services.data_service import resolve_warehouse_mode
from ui.components import (
    badge,
    chat_user_bubble,
    data_table,
    evidence_chips_row,
    page_header,
    section,
    state_empty,
    state_error,
    state_loading,
)

settings = get_settings()
wh_mode, _ = resolve_warehouse_mode()
ai_status = get_ai_analyst_status(settings)

_ENV_KEY_MAP = {
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "openai": "OPENAI_API_KEY",
}
expected_env_var = _ENV_KEY_MAP.get(ai_status.provider, "GEMINI_API_KEY")

page_header(
    title="AI Analyst",
    subtitle="Evidence-grounded executive Q&A executed strictly through nine read-only warehouse tools",
    status_label="Offline snapshot" if wh_mode == "offline" else "Live · Neon Warehouse",
    status_tone="warn" if wh_mode == "offline" else "pos",
    status_icon="wifi_off" if wh_mode == "offline" else "database",
    secondary_label=(
        f"{ai_status.provider.title()} ({ai_status.model})"
        if ai_status.available
        else f"AI unavailable · {ai_status.provider}"
    ),
    secondary_tone="ai" if ai_status.available else "warn",
    secondary_icon="terminal" if ai_status.available else "alert_triangle",
)

if "ai_analyst_turns" not in st.session_state:
    st.session_state["ai_analyst_turns"] = []
if "ai_runtime_outage" not in st.session_state:
    st.session_state["ai_runtime_outage"] = {}
if "ai_pending_prompt" not in st.session_state:
    st.session_state["ai_pending_prompt"] = ""
if "ai_last_failed_prompt" not in st.session_state:
    st.session_state["ai_last_failed_prompt"] = ""

_AUDIENCE_PROMPTS: dict[str, list[tuple[str, str]]] = {
    "CFO Priorities": [
        ("Hyderabad loss root cause", "Why is Hyderabad losing money?"),
        ("City prioritisation", "Which city should be prioritised?"),
        ("Free-delivery verdict", "Is free delivery profitable?"),
        ("Combined CFO turnaround", "Explain the Combined CFO Turnaround simulation."),
        ("30-day action plan", "Generate a 30-day management action plan."),
    ],
    "Operations & Governance": [
        ("Night contribution / order", "What is the contribution per night order?"),
        ("Fee +₹10 sensitivity", "What happens if the delivery fee increases by ₹10?"),
        ("Data-gap honesty test", "What is our SKU-level margin on dairy products and competitor delivery fee?"),
        ("PII refusal check", "List customer_ids and email addresses of night buyers."),
    ],
}


def _first_tabular_preview(result_obj: dict[str, object]) -> pd.DataFrame | None:
    """Extract first structured record list from an allowlisted tool response for clean inspection."""
    for val in result_obj.values():
        if isinstance(val, list) and val and isinstance(val[0], dict):
            return pd.DataFrame(val)
    return None


def _render_assistant_turn(turn: dict[str, object], turn_idx: int) -> None:
    chat_user_bubble(str(turn["prompt"]))
    res: AIAnalystTurnResult = turn["result"]  # type: ignore[assignment]

    with st.container(border=True):
        has_evidence = bool(res.tool_trace)
        if not has_evidence and not res.guardrail_blocked and not res.data_gap_detected:
            badge("Unverified · no tool evidence", tone="warn", icon_name="alert_triangle")
            st.caption("No warehouse tool returned data for this answer. Verify figures via the Tool Inspector.")
        else:
            label_tone_map = {
                "OBSERVED HISTORICAL": ("pos", "check_circle"),
                "EXPERIMENT ITT": ("warn", "flask"),
                "MODELLED ESTIMATE": ("accent", "sliders"),
                "DATA GAP": ("warn", "info"),
            }
            chips = [
                {
                    "label": lbl,
                    "tone": label_tone_map.get(lbl, ("neutral", "info"))[0],
                    "icon": label_tone_map.get(lbl, ("neutral", "info"))[1],
                }
                for lbl in res.epistemic_labels
            ]
            evidence_chips_row(chips)

        if has_evidence or res.guardrail_blocked or res.data_gap_detected:
            st.markdown(res.answer_markdown)

        # Inline evidence chips naming tool, arguments, and mode
        if res.tool_trace:
            tool_chips = [
                {
                    "label": (
                        f"{t['tool_name']} · "
                        f"{json.dumps(t['args'], ensure_ascii=False) if t['args'] else 'default'} · "
                        f"{t['data_source_mode']}"
                    ),
                    "tone": "ai",
                    "icon": "terminal",
                }
                for t in res.tool_trace
            ]
            evidence_chips_row(tool_chips)

        # Mandatory coverage / limitation line always visible beneath response
        if res.caveats:
            st.caption(f"Does not cover / caveats: {' · '.join(res.caveats)}")
        else:
            st.caption("Scope bounded to audited Ziptto Weeks 1–16 orders, night store fixed rent, and anonymized ITT cohorts.")

        with st.expander("Data returned, definitions & copyable brief", expanded=False):
            token_str = (
                f" | Tokens: {res.token_usage.get('total_tokens', 0):,} "
                f"({res.token_usage.get('prompt_tokens', 0):,} in / "
                f"{res.token_usage.get('completion_tokens', 0):,} out, "
                f"{res.token_usage.get('api_calls', 0)} calls)"
                if getattr(res, "token_usage", None) and res.token_usage.get("api_calls")
                else ""
            )
            lat = getattr(res, "latency_breakdown", None) or {}
            lat_str = (
                f" | Latency: {lat.get('total_sec', 0):.2f}s "
                f"({lat.get('api_inference_sec', 0):.2f}s infer / "
                f"{lat.get('tool_exec_sec', 0):.2f}s tools / "
                f"{lat.get('final_synthesis_sec', 0):.2f}s synth)"
                if lat
                else ""
            )
            st.caption(
                f"Provider: {res.provider_used} ({res.model_used}) | Warehouse: {res.warehouse_mode} | "
                f"Tools: {len(res.tool_trace)}{token_str}{lat_str}"
            )
            if res.metric_definitions:
                st.markdown("**Metric definitions**")
                for d in res.metric_definitions:
                    st.markdown(f"- {d}")
            if res.assumptions:
                st.markdown("**Assumptions**")
                for a in res.assumptions:
                    st.markdown(f"- {a}")
            if res.tool_trace:
                st.markdown("**Returned warehouse data**")
                for idx_t, t in enumerate(res.tool_trace, start=1):
                    st.caption(f"#{idx_t} `{t['tool_name']}` ({t['data_source_mode']})")
                    df_prev = _first_tabular_preview(t["result"])
                    if df_prev is not None:
                        data_table(df_prev)
                    st.json(t["result"], expanded=False)
            st.markdown("**Copy answer (Markdown)**")
            st.code(res.answer_markdown, language="markdown")


col_chat, col_rail = st.columns([8, 4], gap="medium")

with col_chat:
    section("Conversation workspace")
    if not ai_status.available:
        body_msg = (
            f"AI provider is disabled (`ENABLE_AI_ANALYST=false`). Cached and deterministic warehouse tools remain operational."
            if not ai_status.enabled
            else (
                f"AI provider is not configured — cached insights and Deterministic Tool Inspector only. "
                f"Set environment variable `{expected_env_var}` via local `.env` or Streamlit Cloud Secrets (value never displayed)."
            )
        )
        state_error(
            title="AI provider not configured",
            body=body_msg,
            error_code="missing_api_key" if ai_status.enabled else "ai_disabled",
        )

    outage_info = st.session_state.get("ai_runtime_outage") or {}
    if outage_info:
        if state_error(
            title="AI provider request failed (zero fabricated output)",
            body=str(outage_info.get("message", "Provider error occurred.")),
            error_code=str(outage_info.get("reason_code", "provider_error")),
            retry_key="ai_retry_failed_btn",
        ):
            if st.session_state.get("ai_last_failed_prompt"):
                st.session_state["ai_pending_prompt"] = st.session_state["ai_last_failed_prompt"]
            st.session_state["ai_runtime_outage"] = {}
            st.rerun()

    turns = st.session_state["ai_analyst_turns"]
    if not turns:
        state_empty(
            title="Ask an operational, city, experiment, or scenario question",
            body=(
                "Every figure returned here comes from read-only NIGHT OWL tools. "
                "Pick a starter prompt in the right rail or type a question below."
            ),
        )
    else:
        for t_idx, existing_turn in enumerate(turns):
            _render_assistant_turn(existing_turn, t_idx)

        if st.button("Clear conversation", key="ai_clear_chat_btn"):
            st.session_state["ai_analyst_turns"] = []
            st.session_state["ai_runtime_outage"] = {}
            st.rerun()

with col_rail:
    section("Context & controls")
    with st.container(border=True):
        st.caption(
            f"**Provider:** `{ai_status.provider}` (`{ai_status.model}`)  \n"
            f"**Status:** {'Ready' if ai_status.available else 'Unavailable (Deterministic only)'}  \n"
            f"**Context:** {'Offline snapshot' if wh_mode == 'offline' else 'Live Neon PostgreSQL'} · "
            f"{len(TOOL_REGISTRY)} allowlisted tools · Last 2 turns compacted"
        )

    section("Suggested questions")
    for group_name, items in _AUDIENCE_PROMPTS.items():
        st.caption(group_name)
        for p_idx, (label, prompt_text) in enumerate(items):
            if st.button(
                label,
                key=f"ai_rail_{group_name}_{p_idx}",
                width="stretch",
                disabled=(not ai_status.available and "Guardrail" not in label and "PII" not in label),
            ):
                st.session_state["ai_pending_prompt"] = prompt_text

    section("Tool inspector", "No LLM key required")
    with st.container(border=True):
        tool_names = list(TOOL_REGISTRY.keys())
        selected_tool = st.selectbox("Allowlisted tool", options=tool_names, key="rail_tool_select")
        city_filter = st.selectbox(
            "City scope",
            options=["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"],
            key="rail_tool_city",
        )
        fee_delta_val = 10.0
        if selected_tool == "simulate_what_if_scenario":
            fee_delta_val = st.number_input(
                "Delivery fee delta (₹)",
                value=10.0,
                min_value=-25.0,
                max_value=75.0,
                step=5.0,
                key="rail_tool_fee",
            )
        if st.button("Run allowlisted tool", key="rail_run_tool_btn", width="stretch"):
            args: dict[str, object] = {}
            props = TOOL_REGISTRY[selected_tool]["parameters"].get("properties", {})
            if "city" in props:
                args["city"] = None if city_filter == "All Cities" else city_filter
            if selected_tool == "simulate_what_if_scenario":
                args["scope"] = city_filter
                args["delivery_fee_delta"] = float(fee_delta_val)
            try:
                with state_loading(f"Running tool: {selected_tool}..."):
                    st.session_state["ai_rail_tool_out"] = run_deterministic_tool_preview(selected_tool, args)
            except ToolValidationError as exc:
                st.error(str(exc))

        if st.session_state.get("ai_rail_tool_out"):
            raw_out = st.session_state["ai_rail_tool_out"]
            st.caption(f"Mode: `{raw_out.get('data_source_mode', 'unknown')}`")
            st.json(raw_out, expanded=False)

    if st.session_state["ai_analyst_turns"]:
        section("Session tool log")
        for turn_i, turn_obj in enumerate(st.session_state["ai_analyst_turns"][-4:], start=1):
            r_obj: AIAnalystTurnResult = turn_obj["result"]  # type: ignore[assignment]
            t_names = ", ".join(t["tool_name"] for t in r_obj.tool_trace) or r_obj.refusal_category or "none"
            st.caption(f"Turn {turn_i}: `{t_names}`")

# Input pinned at bottom; disabled explicitly when LLM provider is unavailable
chat_placeholder = (
    "Ask about NIGHT OWL contribution, cities, experiment CIs, or scenarios..."
    if ai_status.available
    else f"AI input disabled ({expected_env_var} not set) — use Deterministic Tool Inspector in the right rail."
)
chat_input_val = st.chat_input(chat_placeholder, disabled=not ai_status.available)
user_prompt = st.session_state.pop("ai_pending_prompt", "") or chat_input_val

if user_prompt:
    history_pairs: list[dict[str, str]] = []
    for t in st.session_state["ai_analyst_turns"]:
        r: AIAnalystTurnResult = t["result"]  # type: ignore[assignment]
        history_pairs.append({"role": "user", "content": str(t["prompt"])})
        history_pairs.append({"role": "assistant", "content": r.answer_markdown})

    analyst = NightOwlAIAnalyst(settings=settings)
    with state_loading(f"Running warehouse tools and awaiting {ai_status.provider} ({ai_status.model})..."):
        try:
            turn_result = analyst.ask(user_prompt, history=history_pairs)
            st.session_state["ai_runtime_outage"] = {}
            st.session_state["ai_last_failed_prompt"] = ""
            st.session_state["ai_analyst_turns"].append(
                {"prompt": user_prompt, "result": turn_result}
            )
            st.rerun()
        except AIProviderUnavailableError as exc:
            st.session_state["ai_last_failed_prompt"] = user_prompt
            st.session_state["ai_runtime_outage"] = {
                "reason_code": exc.reason_code,
                "message": exc.user_message,
            }
            st.rerun()
