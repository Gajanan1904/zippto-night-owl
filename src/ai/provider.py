"""Zero-dependency stdlib HTTPS clients for Gemini Helium (default) and OpenAI (optional)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

from src.ai.guardrails import sanitize_secret_strings
from src.ai.tools import (
    ToolValidationError,
    execute_allowlisted_tool,
    get_gemini_function_declarations,
    get_openai_tools_schema,
)

TransportFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]

_CORE_SYSTEM_INSTRUCTION = """You are NIGHT OWL AI Analyst, a senior grocery delivery analytics engineer and CFO advisor for Ziptto.

MANDATORY ACCURACY & GOVERNANCE RULES:
1. Ground EVERY quantitative answer in verified NIGHT OWL tool outputs. Minimize latency & token bloat by calling ONLY the 1-3 minimal sufficient tools needed (at most 4 for explicit multi-domain synthesis), and NEVER repeat identical tool+args calls:
   - Single-city diagnosis (e.g. Hyderabad): `get_city_performance(city=..., include_weekly_summary=True)` + `get_store_breakeven_utilization(city=...)` (add `get_hourly_operations(city=..., night_only=True)` only if hourly metrics are asked).
   - City ranking / priority: `get_city_performance()` (+ `get_store_breakeven_utilization()` only if store breakdown is asked).
   - Night contribution headline: `get_executive_summary(include_waterfall=True)`.
   - Experiment ROI / free delivery: `get_experiment_analysis(include_city_breakdown=True)`.
   - Scenarios / fee / turnaround: `simulate_what_if_scenario(...)` once per requested scenario (never run speculative variations unless asked).
   - Management plan: `get_management_recommendations(include_audit_log=False)`.
2. NEVER invent financial metrics, percentages, p-values, confidence intervals, store counts, or external benchmarks.
3. NEVER propose or execute raw SQL, and NEVER mention or fabricate individual customer IDs, order IDs, emails, or PII.
4. Explicitly distinguish epistemic categories:
   - OBSERVED HISTORICAL: Weeks 1-16 / post-launch Weeks 9-16 metrics (2026-09-28 onward, Night = [00:00, 04:00) IST, DELIVERED non-test orders).
   - EXPERIMENT ITT: Randomized 42,000-user free-delivery Intention-to-Treat evaluation. Note explicitly that p = 0.2752 on day orders (+0.0326, Welch 95% CI [-0.0260, +0.0912], 80%-power MDE ±0.0838 or ±2.45%) is failure to reject equal day rates — NOT proof of zero cannibalization — and post-hoc TOST bounds are exploratory (not pre-registered).
   - MODELLED ESTIMATE: Scenario Simulator calculations using explicit assumptions (order volume held fixed unless explicitly scaled; intermediate fee elasticity unobserved).
   - DATA GAP: Explicitly state when metrics do not exist in the dataset (e.g., SKUs, weather, competitor pricing, store lat/long, corporate overhead).
5. CONCISE CFO BRIEF FORMAT (preserve 100% of verified numbers & caveats, cut prose bloat):
   - Lead with a 1-sentence verdict citing primary INR (₹) impact (leading minus `-₹`).
   - Show figures in ONE compact Markdown table (key rows/cols only; omit redundant narrative repeating table values) + 2-3 tight bullets (~120-230 words single-topic; <= 400 words multi-domain).
   - Keep `metric_definitions`, `assumptions`, and `caveats` to 1-3 crisp single-line strings (~12-22 words each) while keeping exact CIs, p-values, MDE, non-equivalence caveat, and data-gap disclaimers."""

SYSTEM_INSTRUCTION = (
    _CORE_SYSTEM_INSTRUCTION
    + """
6. When finished calling tools, output ONLY a single valid JSON object (no ``` fences or extra text outside `{...}`):
   {"answer_markdown":"...","epistemic_labels":["OBSERVED HISTORICAL"],"metric_definitions":["..."],"assumptions":["..."],"caveats":["..."],"data_gap_detected":false}
"""
)

SYSTEM_INSTRUCTION_TOOL_PHASE = (
    _CORE_SYSTEM_INSTRUCTION
    + """
6. In this tool-calling step, call ONLY allowlisted functions listed in `tools`, then write a concise Markdown answer citing verified numbers, definitions, assumptions, and statistical caveats. NEVER attempt to invoke a tool named `json` — structured JSON formatting runs in a separate final step when tools finish.
"""
)

GEMINI_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "answer_markdown": {"type": "STRING"},
        "epistemic_labels": {"type": "ARRAY", "items": {"type": "STRING"}},
        "metric_definitions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "assumptions": {"type": "ARRAY", "items": {"type": "STRING"}},
        "caveats": {"type": "ARRAY", "items": {"type": "STRING"}},
        "data_gap_detected": {"type": "BOOLEAN"},
    },
    "required": [
        "answer_markdown",
        "epistemic_labels",
        "metric_definitions",
        "assumptions",
        "caveats",
        "data_gap_detected",
    ],
}

OPENAI_RESPONSE_SCHEMA: dict[str, Any] = {
    "name": "night_owl_analyst_response",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "answer_markdown": {"type": "string"},
            "epistemic_labels": {"type": "array", "items": {"type": "string"}},
            "metric_definitions": {"type": "array", "items": {"type": "string"}},
            "assumptions": {"type": "array", "items": {"type": "string"}},
            "caveats": {"type": "array", "items": {"type": "string"}},
            "data_gap_detected": {"type": "boolean"},
        },
        "required": [
            "answer_markdown",
            "epistemic_labels",
            "metric_definitions",
            "assumptions",
            "caveats",
            "data_gap_detected",
        ],
        "additionalProperties": False,
    },
}


class AIProviderUnavailableError(RuntimeError):
    """Raised cleanly whenever the LLM provider is disabled, unconfigured, rate-limited, or unreachable."""

    def __init__(self, reason_code: str, provider: str, model: str, user_message: str) -> None:
        self.reason_code = reason_code
        self.provider = provider
        self.model = model
        self.user_message = sanitize_secret_strings(user_message)
        super().__init__(self.user_message)


def default_http_post_json(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: int = 180,
) -> dict[str, Any]:
    """Send HTTPS JSON POST request via Python stdlib with distinct error handling and zero TimeoutError retry."""
    req_headers = dict(headers)
    req_headers.setdefault("User-Agent", "NightOwl-Analytics/1.0")
    req_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    transient_codes = {502, 503, 504}
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=req_bytes,
            headers=req_headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            body_snippet = ""
            try:
                body_snippet = exc.read().decode("utf-8", errors="ignore")[:300]
            except Exception:  # noqa: BLE001
                pass
            code = int(exc.code)
            if code in transient_codes and attempt < 2:
                time.sleep(2.0 * (2**attempt))
                continue
            if code in transient_codes:
                raise AIProviderUnavailableError(
                    "server_unavailable",
                    "http",
                    "",
                    f"AI provider temporary server outage (HTTP {code}). Please retry later. {sanitize_secret_strings(body_snippet)}".strip(),
                ) from exc
            if code == 429:
                raise AIProviderUnavailableError(
                    "quota_exhausted",
                    "http",
                    "",
                    f"AI provider rate limit or quota exhausted (HTTP 429). Verify RPM/TPM/RPD limits and retry later. {sanitize_secret_strings(body_snippet)}".strip(),
                ) from exc
            if code == 413:
                raise AIProviderUnavailableError(
                    "payload_too_large",
                    "http",
                    "",
                    f"AI provider rejected request payload as exceeding token/TPM size limit (HTTP 413). Ask a narrower or single-city question. {sanitize_secret_strings(body_snippet)}".strip(),
                ) from exc
            if code in (401, 403):
                raise AIProviderUnavailableError(
                    "auth_failed",
                    "http",
                    "",
                    "AI provider rejected authentication credentials or model access permissions (HTTP 401/403). Check local .env, Streamlit Cloud Secrets, and organization model settings.",
                ) from exc
            if code == 404:
                raise AIProviderUnavailableError(
                    "model_not_found",
                    "http",
                    "",
                    f"Configured AI model endpoint returned HTTP 404. {sanitize_secret_strings(body_snippet)}".strip(),
                ) from exc
            raise AIProviderUnavailableError(
                "http_error",
                "http",
                "",
                f"AI provider returned HTTP {code}. {sanitize_secret_strings(body_snippet)}".strip(),
            ) from exc
        except (TimeoutError, socket.timeout) as exc:
            raise AIProviderUnavailableError(
                "timeout",
                "http",
                "",
                f"AI provider request timed out after {timeout}s (not retried). Please retry or narrow question scope.",
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(getattr(exc, "reason", None), (TimeoutError, socket.timeout)):
                raise AIProviderUnavailableError(
                    "timeout",
                    "http",
                    "",
                    f"AI provider request timed out after {timeout}s (not retried). Please retry or narrow question scope.",
                ) from exc
            raise AIProviderUnavailableError(
                "network_unavailable",
                "http",
                "",
                f"Unable to reach AI provider ({type(exc).__name__}). Verify internet connectivity and retry.",
            ) from exc
        except json.JSONDecodeError as exc:
            raise AIProviderUnavailableError(
                "invalid_response",
                "http",
                "",
                "AI provider returned non-JSON HTTP response.",
            ) from exc

    raise AIProviderUnavailableError(
        "server_unavailable",
        "http",
        "",
        "AI provider remained unavailable after transient retries.",
    )


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Parse strict JSON text, stripping thinking tags and markdown fences if emitted."""
    text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL | re.IGNORECASE).strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        obj = json.loads(text, strict=False)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(text[start : end + 1], strict=False)
            except json.JSONDecodeError:
                return None
        else:
            return None
    if isinstance(obj, dict) and "answer_markdown" in obj:
        return obj
    return None


@dataclass
class ProviderExecutionResult:
    """Structured raw payload plus full trace of executed allowlisted tools."""

    structured_payload: dict[str, Any]
    tool_trace: list[dict[str, Any]]
    provider: str
    model: str
    token_usage: dict[str, int] = field(default_factory=dict)
    latency_breakdown: dict[str, float] = field(default_factory=dict)


def _gemini_generation_config(
    model: str,
    temperature: float,
    response_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build Gemini generationConfig, bounding Helium reasoning depth cleanly for interactive latency."""
    cfg: dict[str, Any] = {"temperature": temperature}
    if "helium" in (model or "").lower():
        cfg["thinkingConfig"] = {"thinkingLevel": "LOW"}
    if response_schema is not None:
        cfg["responseMimeType"] = "application/json"
        cfg["responseSchema"] = response_schema
    return cfg


def _compact_history_text(text: str, max_chars: int) -> str:
    """Clean markdown table separator bloat and cap oversized turns safely without an LLM call."""
    cleaned = re.sub(r"(?m)^\s*\|(?:\s*:?-+:?\s*\|)+\s*$\n?", "", text.strip())
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[: max(40, max_chars - 56)].rstrip() + "\n...[compacted; query tools for full breakdown]"


def _compact_conversation_history(
    history: list[dict[str, str]] | None,
    max_messages: int = 4,
    max_total_chars: int = 1500,
    max_user_chars: int = 320,
    max_latest_assistant_chars: int = 550,
    max_older_assistant_chars: int = 220,
) -> list[dict[str, str]]:
    """Trim conversation history to the latest 2 turns while keeping recent conclusions compact."""
    if not history:
        return []
    recent = [
        {"role": ("assistant" if m.get("role") == "assistant" else "user"), "content": str(m.get("content", "")).strip()}
        for m in history[-max_messages:]
        if str(m.get("content", "")).strip()
    ]
    if not recent:
        return []

    last_assistant_idx = max((i for i, m in enumerate(recent) if m["role"] == "assistant"), default=-1)
    compacted: list[dict[str, str]] = []
    for idx, m in enumerate(recent):
        limit = (
            max_user_chars
            if m["role"] == "user"
            else (max_latest_assistant_chars if idx == last_assistant_idx else max_older_assistant_chars)
        )
        compacted.append({"role": m["role"], "content": _compact_history_text(m["content"], limit)})

    # Drop oldest messages cleanly if total character budget is still exceeded
    total = sum(len(m["content"]) for m in compacted)
    while len(compacted) > 1 and total > max_total_chars:
        removed = compacted.pop(0)
        total -= len(removed["content"])
    return compacted


def _compact_json_value(val: Any) -> Any:
    """Trim float representation noise while preserving tiny p-values and integer/string precision."""
    if isinstance(val, bool) or val is None:
        return val
    if isinstance(val, float):
        if abs(val) >= 0.01:
            return round(val, 4)
        return val
    if isinstance(val, list):
        return [_compact_json_value(v) for v in val]
    if isinstance(val, dict):
        out: dict[str, Any] = {}
        for k, v in val.items():
            cleaned = _compact_json_value(v)
            if cleaned is None or cleaned == [] or cleaned == {}:
                continue
            out[k] = cleaned
        return out
    return val


def _compact_tool_payload_for_llm(payload: dict[str, Any], seen_notes: set[str]) -> dict[str, Any]:
    """Create a wire-compact tool view for LLM context without mutating raw tool_trace records."""
    compacted = _compact_json_value(payload)
    if not isinstance(compacted, dict):
        return payload
    for note_key in ("metric_definitions", "assumptions", "limitations"):
        notes = compacted.get(note_key)
        if isinstance(notes, list):
            unique_notes: list[str] = []
            for item in notes:
                s = str(item).strip()
                if s and s not in seen_notes:
                    seen_notes.add(s)
                    unique_notes.append(s)
            if unique_notes:
                compacted[note_key] = unique_notes
            else:
                compacted.pop(note_key, None)
    return compacted


def _run_one_tool_uncached(tool_name: str, args: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        result = execute_allowlisted_tool(tool_name, args)
        trace_entry = {
            "tool_name": tool_name,
            "args": args,
            "status": "ok",
            "data_source_mode": result.get("data_source_mode", "unknown"),
            "epistemic_label": result.get("epistemic_label", "OBSERVED HISTORICAL"),
            "result": result,
        }
        return trace_entry, result
    except ToolValidationError as exc:
        err_payload = {"error": str(exc)}
        trace_entry = {
            "tool_name": tool_name,
            "args": args,
            "status": "validation_error",
            "data_source_mode": "validation_guardrail",
            "epistemic_label": "DATA GAP",
            "result": err_payload,
        }
        return trace_entry, err_payload


def _execute_tool_batch(
    calls: list[tuple[str, dict[str, Any]]],
    tool_trace: list[dict[str, Any]],
    seen_in_turn: dict[tuple[str, str], dict[str, Any]],
) -> tuple[list[dict[str, Any]], float]:
    """Deduplicate identical tool+args within a round and run distinct multi-tool calls concurrently."""
    t0 = time.perf_counter()
    unique_order: list[tuple[tuple[str, str], str, dict[str, Any]]] = []
    queued_keys: set[tuple[str, str]] = set()
    req_keys: list[tuple[str, str]] = []

    for fname, fargs in calls:
        ckey = (fname, json.dumps(fargs, sort_keys=True, default=str))
        req_keys.append(ckey)
        if ckey not in seen_in_turn and ckey not in queued_keys:
            queued_keys.add(ckey)
            unique_order.append((ckey, fname, fargs))

    if len(unique_order) > 1:
        with ThreadPoolExecutor(max_workers=min(4, len(unique_order))) as pool:
            exec_results = list(pool.map(lambda item: _run_one_tool_uncached(item[1], item[2]), unique_order))
    elif len(unique_order) == 1:
        exec_results = [_run_one_tool_uncached(unique_order[0][1], unique_order[0][2])]
    else:
        exec_results = []

    for (ckey, _fn, _fa), (trace_entry, out) in zip(unique_order, exec_results):
        tool_trace.append(trace_entry)
        seen_in_turn[ckey] = out

    outputs = [seen_in_turn[ckey] for ckey in req_keys]
    return outputs, round(time.perf_counter() - t0, 4)


def run_gemini_analyst(
    prompt: str,
    api_key: str,
    model: str = "gemini-helium",
    history: list[dict[str, str]] | None = None,
    transport: TransportFn | None = None,
    max_tool_rounds: int = 4,
) -> ProviderExecutionResult:
    """Execute Gemini REST v1beta generateContent with functionDeclarations & structured synthesis."""
    if not api_key or not api_key.strip():
        raise AIProviderUnavailableError(
            "missing_api_key",
            "gemini",
            model,
            "GEMINI_API_KEY is not configured. Add GEMINI_API_KEY in local .env or Streamlit Cloud Secrets to use Gemini Helium.",
        )

    t_total0 = time.perf_counter()
    post_fn = transport or default_http_post_json
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key.strip(),
    }

    contents: list[dict[str, Any]] = []
    for msg in _compact_conversation_history(history):
        role = "model" if msg["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    tools_block = [{"functionDeclarations": get_gemini_function_declarations()}]
    tool_trace: list[dict[str, Any]] = []
    seen_in_turn: dict[tuple[str, str], dict[str, Any]] = {}
    seen_notes: set[str] = set()
    token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
    api_inference_sec = 0.0
    tool_exec_sec = 0.0
    final_synthesis_sec = 0.0
    final_text = ""

    def _accum_gemini_usage(r: dict[str, Any]) -> None:
        um = r.get("usageMetadata") or {}
        if isinstance(um, dict):
            token_usage["prompt_tokens"] += int(um.get("promptTokenCount") or 0)
            token_usage["completion_tokens"] += int(um.get("candidatesTokenCount") or 0)
            token_usage["total_tokens"] += int(um.get("totalTokenCount") or 0)
        token_usage["api_calls"] += 1

    for _round in range(max_tool_rounds):
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": contents,
            "tools": tools_block,
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": _gemini_generation_config(model, temperature=0.1),
        }
        t_api0 = time.perf_counter()
        try:
            resp = post_fn(endpoint, headers, payload, 180)
            api_inference_sec += time.perf_counter() - t_api0
            _accum_gemini_usage(resp)
        except AIProviderUnavailableError as exc:
            raise AIProviderUnavailableError(exc.reason_code, "gemini", model, exc.user_message) from exc

        candidates = resp.get("candidates") or []
        if not candidates:
            raise AIProviderUnavailableError(
                "empty_response",
                "gemini",
                model,
                "Gemini API returned no candidate responses.",
            )
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []
        function_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and "functionCall" in p]

        if function_calls:
            # Preserve full candidate content (including any thinking signature parts) cleanly
            contents.append(content)
            batch_calls = [
                (str(fc.get("name", "")), fc.get("args") if isinstance(fc.get("args"), dict) else {})
                for fc in function_calls
            ]
            batch_outputs, batch_sec = _execute_tool_batch(batch_calls, tool_trace, seen_in_turn)
            tool_exec_sec += batch_sec

            fn_response_parts: list[dict[str, Any]] = []
            for fc, (fname, _), raw_out in zip(function_calls, batch_calls, batch_outputs):
                fn_resp_payload: dict[str, Any] = {
                    "name": fname,
                    "response": _compact_tool_payload_for_llm(raw_out, seen_notes),
                }
                if fc.get("id"):
                    fn_resp_payload["id"] = str(fc["id"])
                fn_response_parts.append({"functionResponse": fn_resp_payload})
            contents.append({"role": "user", "parts": fn_response_parts})
            continue

        text_parts = [
            str(p.get("text", ""))
            for p in parts
            if isinstance(p, dict) and "text" in p and not p.get("thought")
        ]
        final_text = "\n".join(text_parts).strip()
        break

    parsed = _extract_json_object(final_text) if final_text else None
    if parsed is None:
        # Fallback structured schema synthesis pass ONLY when direct response was not valid JSON.
        # Keep any already-drafted final_text so grounded prose is reformatted rather than discarded.
        if final_text:
            contents.append({"role": "model", "parts": [{"text": final_text}]})
        contents.append(
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Return ONLY the structured JSON response summarizing verified tool findings above "
                            "according to responseSchema."
                        )
                    }
                ],
            }
        )
        synth_payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": contents,
            "generationConfig": _gemini_generation_config(
                model, temperature=0.0, response_schema=GEMINI_RESPONSE_SCHEMA
            ),
        }
        t_syn0 = time.perf_counter()
        try:
            synth_resp = post_fn(endpoint, headers, synth_payload, 180)
            final_synthesis_sec += time.perf_counter() - t_syn0
            _accum_gemini_usage(synth_resp)
        except AIProviderUnavailableError as exc:
            raise AIProviderUnavailableError(exc.reason_code, "gemini", model, exc.user_message) from exc
        s_parts = ((synth_resp.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
        s_text = "\n".join(
            str(p.get("text", ""))
            for p in s_parts
            if isinstance(p, dict) and "text" in p and not p.get("thought")
        ).strip()
        parsed = _extract_json_object(s_text)
        if parsed is None:
            raise AIProviderUnavailableError(
                "schema_parse_error",
                "gemini",
                model,
                "Gemini response did not match the required structured analytical JSON schema.",
            )

    return ProviderExecutionResult(
        structured_payload=parsed,
        tool_trace=tool_trace,
        provider="gemini",
        model=model,
        token_usage=token_usage,
        latency_breakdown={
            "total_sec": round(time.perf_counter() - t_total0, 3),
            "api_inference_sec": round(api_inference_sec, 3),
            "tool_exec_sec": round(tool_exec_sec, 3),
            "final_synthesis_sec": round(final_synthesis_sec, 3),
        },
    )


def _accum_openai_usage(token_usage: dict[str, int], resp: dict[str, Any]) -> None:
    usage = resp.get("usage") or {}
    if isinstance(usage, dict):
        token_usage["prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        token_usage["completion_tokens"] += int(usage.get("completion_tokens") or 0)
        token_usage["total_tokens"] += int(usage.get("total_tokens") or 0)
    token_usage["api_calls"] += 1


def _run_openai_compatible_analyst(
    *,
    provider_name: str,
    endpoint: str,
    api_key: str,
    missing_key_message: str,
    model: str,
    prompt: str,
    history: list[dict[str, str]] | None = None,
    transport: TransportFn | None = None,
    max_tool_rounds: int = 4,
    timeout_seconds: int = 60,
    two_phase_structured: bool = False,
) -> ProviderExecutionResult:
    """Shared OpenAI Chat Completions loop supporting optional single-phase (OpenAI) or two-phase (Groq) schemas."""
    if not api_key or not api_key.strip():
        raise AIProviderUnavailableError("missing_api_key", provider_name, model, missing_key_message)

    t_total0 = time.perf_counter()
    post_fn = transport or default_http_post_json
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key.strip()}",
        "User-Agent": "NightOwl-Analytics/1.0",
    }

    sys_prompt = SYSTEM_INSTRUCTION_TOOL_PHASE if two_phase_structured else SYSTEM_INSTRUCTION
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
    for msg in _compact_conversation_history(history):
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": prompt})

    tools = get_openai_tools_schema()
    tool_trace: list[dict[str, Any]] = []
    seen_in_turn: dict[tuple[str, str], dict[str, Any]] = {}
    seen_notes: set[str] = set()
    token_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "api_calls": 0}
    api_inference_sec = 0.0
    tool_exec_sec = 0.0
    final_synthesis_sec = 0.0
    final_content = ""

    for _round in range(max_tool_rounds):
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.1,
            "messages": messages,
            "tools": tools,
            "tool_choice": "auto",
        }
        if not two_phase_structured:
            payload["response_format"] = {"type": "json_schema", "json_schema": OPENAI_RESPONSE_SCHEMA}

        t_api0 = time.perf_counter()
        try:
            resp = post_fn(endpoint, headers, payload, timeout_seconds)
            api_inference_sec += time.perf_counter() - t_api0
            _accum_openai_usage(token_usage, resp)
        except AIProviderUnavailableError as exc:
            raise AIProviderUnavailableError(exc.reason_code, provider_name, model, exc.user_message) from exc

        choices = resp.get("choices") or []
        if not choices:
            raise AIProviderUnavailableError(
                "empty_response",
                provider_name,
                model,
                f"{provider_name.title()} returned no choices.",
            )
        message = choices[0].get("message") or {}
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            # Strip provider-specific extras (e.g. Groq parsed reasoning field) before echoing turn back
            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            batch_calls: list[tuple[str, dict[str, Any]]] = []
            for tc in tool_calls:
                fn = tc.get("function") or {}
                fname = str(fn.get("name", ""))
                try:
                    fargs = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    fargs = {}
                batch_calls.append((fname, fargs if isinstance(fargs, dict) else {}))

            batch_outputs, batch_sec = _execute_tool_batch(batch_calls, tool_trace, seen_in_turn)
            tool_exec_sec += batch_sec

            for tc, (fname, _), raw_out in zip(tool_calls, batch_calls, batch_outputs):
                compact_out = _compact_tool_payload_for_llm(raw_out, seen_notes)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id", fname)),
                        "content": json.dumps(compact_out, separators=(",", ":"), ensure_ascii=False),
                    }
                )
            continue

        final_content = str(message.get("content") or "").strip()
        break

    parsed = _extract_json_object(final_content) if final_content else None
    if parsed is None and two_phase_structured:
        # Phase 2 synthesis ONLY when Phase 1 did not yield valid structured JSON.
        # Switch system instruction to JSON schema mode, omit tools, and never re-execute tools.
        messages[0] = {"role": "system", "content": SYSTEM_INSTRUCTION}
        if final_content:
            messages.append({"role": "assistant", "content": final_content})
        messages.append(
            {
                "role": "user",
                "content": (
                    "Return ONLY a single valid JSON object matching the required NIGHT OWL analytical "
                    "schema based strictly on the verified tool outputs above. Do NOT call any tools."
                ),
            }
        )
        synth_payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.0,
            "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": OPENAI_RESPONSE_SCHEMA},
        }
        t_syn0 = time.perf_counter()
        try:
            synth_resp = post_fn(endpoint, headers, synth_payload, timeout_seconds)
            final_synthesis_sec += time.perf_counter() - t_syn0
            _accum_openai_usage(token_usage, synth_resp)
        except AIProviderUnavailableError as exc:
            raise AIProviderUnavailableError(exc.reason_code, provider_name, model, exc.user_message) from exc

        s_choices = synth_resp.get("choices") or []
        if not s_choices:
            raise AIProviderUnavailableError(
                "empty_response",
                provider_name,
                model,
                f"{provider_name.title()} synthesis returned no choices.",
            )
        s_content = str((s_choices[0].get("message") or {}).get("content") or "").strip()
        parsed = _extract_json_object(s_content) if s_content else None

    if parsed is None:
        raise AIProviderUnavailableError(
            "schema_parse_error",
            provider_name,
            model,
            f"{provider_name.title()} response did not match the required structured analytical JSON schema.",
        )

    return ProviderExecutionResult(
        structured_payload=parsed,
        tool_trace=tool_trace,
        provider=provider_name,
        model=model,
        token_usage=token_usage,
        latency_breakdown={
            "total_sec": round(time.perf_counter() - t_total0, 3),
            "api_inference_sec": round(api_inference_sec, 3),
            "tool_exec_sec": round(tool_exec_sec, 3),
            "final_synthesis_sec": round(final_synthesis_sec, 3),
        },
    )


def run_groq_analyst(
    prompt: str,
    api_key: str,
    model: str = "openai/gpt-oss-120b",
    history: list[dict[str, str]] | None = None,
    transport: TransportFn | None = None,
    max_tool_rounds: int = 4,
    timeout_seconds: int = 60,
) -> ProviderExecutionResult:
    """Groq OpenAI-compatible client enforcing two-phase tools -> synthesis separation."""
    return _run_openai_compatible_analyst(
        provider_name="groq",
        endpoint="https://api.groq.com/openai/v1/chat/completions",
        api_key=api_key,
        missing_key_message="GROQ_API_KEY is not configured. Configure GROQ_API_KEY in local .env or Streamlit Cloud Secrets.",
        model=model,
        prompt=prompt,
        history=history,
        transport=transport,
        max_tool_rounds=max_tool_rounds,
        timeout_seconds=timeout_seconds,
        two_phase_structured=True,
    )


def run_openai_analyst(
    prompt: str,
    api_key: str,
    model: str = "gpt-4o-mini",
    history: list[dict[str, str]] | None = None,
    transport: TransportFn | None = None,
    max_tool_rounds: int = 4,
    timeout_seconds: int = 180,
) -> ProviderExecutionResult:
    """Optional secondary OpenAI Chat Completions client reusing the identical tool registry."""
    return _run_openai_compatible_analyst(
        provider_name="openai",
        endpoint="https://api.openai.com/v1/chat/completions",
        api_key=api_key,
        missing_key_message="OPENAI_API_KEY is not configured. Configure OPENAI_API_KEY or switch AI_PROVIDER.",
        model=model,
        prompt=prompt,
        history=history,
        transport=transport,
        max_tool_rounds=max_tool_rounds,
        timeout_seconds=timeout_seconds,
        two_phase_structured=False,
    )
