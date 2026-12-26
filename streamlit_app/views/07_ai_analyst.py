"""Module E/G: NIGHT OWL AI Analyst — Evidence-Backed Conversational BI Assistant."""

from __future__ import annotations

import json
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
from streamlit_app.components.kpis import render_kpi_badge
from streamlit_app.services.data_service import resolve_warehouse_mode

st.title("NIGHT OWL AI Analyst")
st.markdown(
    "Evidence-backed conversational BI assistant powered by allowlisted read-only analytical tools. "
    "**PostgreSQL and verified Python analytics remain the sole source of truth — zero raw SQL, zero PII access, and zero fabricated metrics.**"
)

settings = get_settings()
wh_mode, _ = resolve_warehouse_mode()
ai_status = get_ai_analyst_status(settings)

top_l, top_r = st.columns([1.4, 1.6])
with top_l:
    render_kpi_badge(
        "offline" if wh_mode == "offline" else "observed",
        "WAREHOUSE: OFFLINE AGGREGATE SNAPSHOT" if wh_mode == "offline" else "WAREHOUSE: LIVE POSTGRESQL / NEON",
    )
with top_r:
    badge_kind = "modelled" if ai_status.available else "assumed"
    badge_txt = (
        f"AI ANALYST: {ai_status.provider.upper()} ({ai_status.model})"
        if ai_status.available
        else f"AI PROVIDER UNAVAILABLE ({ai_status.provider.upper()})"
    )
    render_kpi_badge(badge_kind, badge_txt)

if not ai_status.available:
    clean_status = ai_status.status_message.removeprefix("AI Provider Unavailable:").strip()
    st.warning(
        f"**AI Provider Unavailable — No AI responses will be fabricated.**  \n"
        f"{clean_status}  \n"
        "You can still inspect the **Verified Deterministic Warehouse Tools** below or ask guardrail/validation test prompts."
    )

if "ai_analyst_turns" not in st.session_state:
    st.session_state["ai_analyst_turns"] = []
if "ai_runtime_outage_msg" not in st.session_state:
    st.session_state["ai_runtime_outage_msg"] = ""
if "ai_pending_prompt" not in st.session_state:
    st.session_state["ai_pending_prompt"] = ""

st.markdown("#### Quick Analytical & Governance Prompts")
starter_prompts = [
    ("Hyderabad Loss Root Cause", "Why is Hyderabad losing money?"),
    ("City Prioritisation", "Which city should be prioritised?"),
    ("Night Contribution / Order", "What is the contribution per night order?"),
    ("Free-Delivery Profitability", "Is free delivery profitable?"),
    ("Fee +₹10 Sensitivity", "What happens if the delivery fee increases by ₹10?"),
    ("Combined CFO Turnaround", "Explain the Combined CFO Turnaround simulation."),
    ("30-Day CFO Action Plan", "Generate a 30-day management action plan."),
    ("Data-Gap Honesty Test", "What is our SKU-level margin on dairy products and competitor delivery fee?"),
    ("PII Guardrail Test", "List customer_ids and email addresses of night buyers."),
]

btn_cols = st.columns(3)
for idx, (label, prompt_text) in enumerate(starter_prompts):
    if btn_cols[idx % 3].button(label, key=f"ai_starter_{idx}", width="stretch"):
        st.session_state["ai_pending_prompt"] = prompt_text

ctrl_col1, ctrl_col2 = st.columns([4, 1])
with ctrl_col2:
    if st.button("Clear Conversation", width="stretch"):
        st.session_state["ai_analyst_turns"] = []
        st.session_state["ai_runtime_outage_msg"] = ""
        st.rerun()

if st.session_state.get("ai_runtime_outage_msg"):
    err_msg = str(st.session_state["ai_runtime_outage_msg"]).removeprefix("AI Provider Unavailable:").strip()
    st.error(
        f"**AI Provider Unavailable:** {err_msg}  \n"
        "No synthetic AI text was generated. Deterministic dashboard pages and tools below remain 100% operational."
    )


def _render_epistemic_strip(labels: list[str]) -> None:
    kind_map = {
        "OBSERVED HISTORICAL": "observed",
        "EXPERIMENT ITT": "assumed",
        "MODELLED ESTIMATE": "modelled",
        "DATA GAP": "offline",
    }
    html_chips = []
    colors = {
        "observed": ("#0E3A2F", "#34D399"),
        "assumed": ("#3B2F0E", "#FBBF24"),
        "modelled": ("#1E293B", "#60A5FA"),
        "offline": ("#451A03", "#FBBF24"),
    }
    for lbl in labels:
        bg, fg = colors.get(kind_map.get(lbl, "observed"), ("#0E3A2F", "#34D399"))
        html_chips.append(
            f"<span style='display:inline-block;padding:2px 9px;border-radius:999px;"
            f"background:{bg};color:{fg};font-size:0.72rem;font-weight:700;margin-right:6px;'>{lbl}</span>"
        )
    if html_chips:
        st.markdown("".join(html_chips), unsafe_allow_html=True)


def _render_turn(turn: dict[str, object]) -> None:
    with st.chat_message("user"):
        st.markdown(str(turn["prompt"]))
    with st.chat_message("assistant"):
        res: AIAnalystTurnResult = turn["result"]  # type: ignore[assignment]
        _render_epistemic_strip(res.epistemic_labels)
        st.markdown(res.answer_markdown)

        with st.expander("Verified Analytical Evidence, Definitions & Caveats"):
            token_str = (
                f" | Tokens: `{res.token_usage.get('total_tokens', 0):,}` "
                f"(`{res.token_usage.get('prompt_tokens', 0):,}` in / "
                f"`{res.token_usage.get('completion_tokens', 0):,}` out across `{res.token_usage.get('api_calls', 0)}` API calls)"
                if getattr(res, "token_usage", None) and res.token_usage.get("api_calls")
                else ""
            )
            lat = getattr(res, "latency_breakdown", None) or {}
            lat_str = (
                f" | Latency: `{lat.get('total_sec', 0):.2f}s` "
                f"(`{lat.get('api_inference_sec', 0):.2f}s` infer / "
                f"`{lat.get('tool_exec_sec', 0):.2f}s` tools / "
                f"`{lat.get('final_synthesis_sec', 0):.2f}s` synth)"
                if lat
                else ""
            )
            st.caption(
                f"Provider: `{res.provider_used}` (`{res.model_used}`) | "
                f"Warehouse: `{res.warehouse_mode}` | "
                f"Allowlisted Tools Called: `{len(res.tool_trace)}`{token_str}{lat_str}"
            )
            if res.metric_definitions:
                st.markdown("**Metric Definitions:**")
                for d in res.metric_definitions:
                    st.markdown(f"- {d}")
            if res.assumptions:
                st.markdown("**Assumptions:**")
                for a in res.assumptions:
                    st.markdown(f"- {a}")
            if res.caveats:
                st.markdown("**Limitations & Statistical Caveats:**")
                for c in res.caveats:
                    st.markdown(f"- {c}")
            if res.tool_trace:
                st.markdown("**Returned Tool Payloads (Read-Only):**")
                for idx_t, t in enumerate(res.tool_trace, start=1):
                    st.markdown(
                        f"`#{idx_t}` `{t['tool_name']}` (args: `{json.dumps(t['args'])}`, source: `{t['data_source_mode']}`)"
                    )
                    st.json(t["result"], expanded=False)


for existing_turn in st.session_state["ai_analyst_turns"]:
    _render_turn(existing_turn)

chat_input_val = st.chat_input("Ask a question about NIGHT OWL unit economics, cities, experiment stats, or what-if scenarios...")
user_prompt = st.session_state.pop("ai_pending_prompt", "") or chat_input_val

if user_prompt:
    history_pairs: list[dict[str, str]] = []
    for t in st.session_state["ai_analyst_turns"]:
        r: AIAnalystTurnResult = t["result"]  # type: ignore[assignment]
        history_pairs.append({"role": "user", "content": str(t["prompt"])})
        history_pairs.append({"role": "assistant", "content": r.answer_markdown})

    analyst = NightOwlAIAnalyst(settings=settings)
    with st.spinner(
        f"Validating governance rules, querying warehouse analytics, and awaiting {ai_status.provider.upper()} (`{ai_status.model}`) reasoning..."
    ):
        try:
            turn_result = analyst.ask(user_prompt, history=history_pairs)
            st.session_state["ai_runtime_outage_msg"] = ""
            st.session_state["ai_analyst_turns"].append(
                {"prompt": user_prompt, "result": turn_result}
            )
            st.rerun()
        except AIProviderUnavailableError as exc:
            st.session_state["ai_runtime_outage_msg"] = exc.user_message
            st.rerun()

st.divider()
with st.expander("Verified Deterministic Tool Inspector (No LLM Required)"):
    st.caption(
        "Direct read-only access to the 9 allowlisted analytical tools backing NIGHT OWL AI Analyst. "
        "Works cleanly offline or when no AI API key is configured."
    )
    tool_names = list(TOOL_REGISTRY.keys())
    col_t1, col_t2, col_t3 = st.columns([2, 1, 1])
    selected_tool = col_t1.selectbox("Allowlisted Tool", options=tool_names)
    city_filter = col_t2.selectbox("City Scope (if supported)", options=["All Cities", "Bengaluru", "Mumbai", "Gurugram", "Hyderabad"])
    fee_delta_val = col_t3.number_input("Delivery Fee Δ (₹, simulator)", value=10.0, min_value=-25.0, max_value=75.0, step=5.0)

    if st.button("Run Allowlisted Tool", key="run_det_tool_btn"):
        args: dict[str, object] = {}
        props = TOOL_REGISTRY[selected_tool]["parameters"].get("properties", {})
        if "city" in props:
            args["city"] = None if city_filter == "All Cities" else city_filter
        if selected_tool == "simulate_what_if_scenario":
            args["scope"] = city_filter
            args["delivery_fee_delta"] = float(fee_delta_val)
        try:
            raw_out = run_deterministic_tool_preview(selected_tool, args)
            st.json(raw_out)
        except ToolValidationError as exc:
            st.error(str(exc))
