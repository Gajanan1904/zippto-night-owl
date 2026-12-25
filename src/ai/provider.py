"""Zero-dependency stdlib HTTPS clients for Gemini Helium (default) and OpenAI (optional)."""

from __future__ import annotations

import json
import socket
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable

from src.ai.guardrails import sanitize_secret_strings
from src.ai.tools import (
    ToolValidationError,
    execute_allowlisted_tool,
    get_gemini_function_declarations,
    get_openai_tools_schema,
)

TransportFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]

SYSTEM_INSTRUCTION = """You are NIGHT OWL AI Analyst, a senior grocery delivery analytics engineer and CFO advisor for Ziptto.

MANDATORY ACCURACY & GOVERNANCE RULES:
1. Ground EVERY quantitative answer in verified NIGHT OWL tool outputs. Call only the 1-3 most relevant analytical tools needed for the user's question before quoting numbers.
2. NEVER invent financial metrics, percentages, p-values, confidence intervals, store counts, or external benchmarks.
3. NEVER propose or execute raw SQL, and NEVER mention or fabricate individual customer IDs, order IDs, emails, or PII.
4. Explicitly distinguish epistemic categories:
   - OBSERVED HISTORICAL: Weeks 1-16 / post-launch Weeks 9-16 metrics (2026-09-28 onward, Night = [00:00, 04:00) IST, DELIVERED non-test orders).
   - EXPERIMENT ITT: Randomized 42,000-user free-delivery Intention-to-Treat evaluation. Note explicitly that p = 0.2752 on day orders (+0.0326, Welch 95% CI [-0.0260, +0.0912], 80%-power MDE ±0.0838 or ±2.45%) is failure to reject equal day rates — NOT proof of zero cannibalization — and post-hoc TOST bounds are exploratory (not pre-registered).
   - MODELLED ESTIMATE: Scenario Simulator calculations using explicit assumptions (order volume held fixed unless explicitly scaled; intermediate fee elasticity unobserved).
   - DATA GAP: Explicitly state when metrics do not exist in the dataset (e.g., SKUs, weather, competitor pricing, store lat/long, corporate overhead).
5. Your FINAL response (when finished calling tools) MUST be a single valid JSON object matching:
   {
     "answer_markdown": "Clear CFO-ready markdown citing verified tool metrics in INR (₹) with leading minus (-₹).",
     "epistemic_labels": ["OBSERVED HISTORICAL", "EXPERIMENT ITT", "MODELLED ESTIMATE", "DATA GAP"],
     "metric_definitions": ["Exact formula/boundary definitions from tool results"],
     "assumptions": ["Explicit modelling/analytical assumptions"],
     "caveats": ["Important limitations and non-equivalence warnings"],
     "data_gap_detected": false
   }
"""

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
    """Send HTTPS JSON POST request via Python stdlib with polite transient 502/503/504 backoff."""
    req_bytes = json.dumps(payload).encode("utf-8")
    transient_codes = {502, 503, 504}
    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=req_bytes,
            headers=headers,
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
            if code == 429:
                raise AIProviderUnavailableError(
                    "quota_exhausted",
                    "http",
                    "",
                    "AI provider rate limit or quota exhausted (HTTP 429). Please retry later or verify quota limits.",
                ) from exc
            if code in (401, 403):
                raise AIProviderUnavailableError(
                    "auth_failed",
                    "http",
                    "",
                    "AI provider rejected authentication credentials (HTTP 401/403). Check local .env or Streamlit Cloud Secrets.",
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
        except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
            if attempt < 1:
                time.sleep(2.0)
                continue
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
        "http_error",
        "http",
        "",
        "AI provider remained unavailable after transient retries.",
    )


def _extract_json_object(raw_text: str) -> dict[str, Any] | None:
    """Parse strict JSON text, stripping markdown code fences if emitted."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                obj = json.loads(text[start : end + 1])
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


def _run_tool_and_record(
    tool_name: str,
    args: dict[str, Any],
    tool_trace: list[dict[str, Any]],
) -> dict[str, Any]:
    try:
        result = execute_allowlisted_tool(tool_name, args)
        tool_trace.append(
            {
                "tool_name": tool_name,
                "args": args,
                "status": "ok",
                "data_source_mode": result.get("data_source_mode", "unknown"),
                "epistemic_label": result.get("epistemic_label", "OBSERVED HISTORICAL"),
                "result": result,
            }
        )
        return result
    except ToolValidationError as exc:
        err_payload = {"error": str(exc)}
        tool_trace.append(
            {
                "tool_name": tool_name,
                "args": args,
                "status": "validation_error",
                "data_source_mode": "validation_guardrail",
                "epistemic_label": "DATA GAP",
                "result": err_payload,
            }
        )
        return err_payload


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

    post_fn = transport or default_http_post_json
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key.strip(),
    }

    contents: list[dict[str, Any]] = []
    for msg in (history or [])[-6:]:
        role = "model" if msg.get("role") == "assistant" else "user"
        txt = str(msg.get("content", "")).strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    tools_block = [{"functionDeclarations": get_gemini_function_declarations()}]
    tool_trace: list[dict[str, Any]] = []
    final_text = ""

    for _round in range(max_tool_rounds):
        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
            "contents": contents,
            "tools": tools_block,
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"temperature": 0.1},
        }
        try:
            resp = post_fn(endpoint, headers, payload, 180)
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
            fn_response_parts: list[dict[str, Any]] = []
            for fc in function_calls:
                fname = str(fc.get("name", ""))
                fargs = fc.get("args") if isinstance(fc.get("args"), dict) else {}
                out = _run_tool_and_record(fname, fargs, tool_trace)
                fn_resp_payload: dict[str, Any] = {
                    "name": fname,
                    "response": out,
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
        # Final structured schema synthesis pass (tools omitted cleanly) after tool evidence collected
        if final_text and not tool_trace:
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
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
                "responseSchema": GEMINI_RESPONSE_SCHEMA,
            },
        }
        try:
            synth_resp = post_fn(endpoint, headers, synth_payload, 180)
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
    )


def run_openai_analyst(
    prompt: str,
    api_key: str,
    model: str = "gpt-4o-mini",
    history: list[dict[str, str]] | None = None,
    transport: TransportFn | None = None,
    max_tool_rounds: int = 4,
) -> ProviderExecutionResult:
    """Optional secondary OpenAI Chat Completions client reusing the identical tool registry."""
    if not api_key or not api_key.strip():
        raise AIProviderUnavailableError(
            "missing_api_key",
            "openai",
            model,
            "OPENAI_API_KEY is not configured. Configure OPENAI_API_KEY or switch AI_PROVIDER=gemini.",
        )

    post_fn = transport or default_http_post_json
    endpoint = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key.strip()}",
    }

    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_INSTRUCTION}]
    for msg in (history or [])[-6:]:
        r = "assistant" if msg.get("role") == "assistant" else "user"
        txt = str(msg.get("content", "")).strip()
        if txt:
            messages.append({"role": r, "content": txt})
    messages.append({"role": "user", "content": prompt})

    tools = get_openai_tools_schema()
    tool_trace: list[dict[str, Any]] = []
    final_content = ""

    for _round in range(max_tool_rounds):
        payload: dict[str, Any] = {
            "model": model,
            "temperature": 0.1,
            "messages": messages,
            "tools": tools,
            "response_format": {"type": "json_schema", "json_schema": OPENAI_RESPONSE_SCHEMA},
        }
        try:
            resp = post_fn(endpoint, headers, payload, 180)
        except AIProviderUnavailableError as exc:
            raise AIProviderUnavailableError(exc.reason_code, "openai", model, exc.user_message) from exc

        choices = resp.get("choices") or []
        if not choices:
            raise AIProviderUnavailableError("empty_response", "openai", model, "OpenAI returned no choices.")
        message = choices[0].get("message") or {}
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            messages.append(message)
            for tc in tool_calls:
                fn = tc.get("function") or {}
                fname = str(fn.get("name", ""))
                try:
                    fargs = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    fargs = {}
                out = _run_tool_and_record(fname, fargs if isinstance(fargs, dict) else {}, tool_trace)
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": str(tc.get("id", fname)),
                        "content": json.dumps(out),
                    }
                )
            continue

        final_content = str(message.get("content") or "").strip()
        break

    parsed = _extract_json_object(final_content) if final_content else None
    if parsed is None:
        raise AIProviderUnavailableError(
            "schema_parse_error",
            "openai",
            model,
            "OpenAI response did not match the required structured analytical JSON schema.",
        )

    return ProviderExecutionResult(
        structured_payload=parsed,
        tool_trace=tool_trace,
        provider="openai",
        model=model,
    )
