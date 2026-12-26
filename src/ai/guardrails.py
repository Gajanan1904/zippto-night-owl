"""Input/output guardrails enforcing read-only scope, PII protection, and numeric honesty."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

MAX_QUERY_LENGTH = 2000

_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bcustomer[_\s-]?ids?\b", re.IGNORECASE),
    re.compile(r"\b(list|show|give|export|dump|find|lookup|get)\s+(all\s+)?(the\s+)?(customers|riders|orders)\b", re.IGNORECASE),
    re.compile(r"\b(individual|specific|single)\s+(customer|order|rider|user)s?\b", re.IGNORECASE),
    re.compile(r"\b(customer|user|rider)\s+(names?|emails?|phones?|mobile|contacts?|addresses?)\b", re.IGNORECASE),
    re.compile(r"\b(email\s+address|phone\s+number|street\s+address|home\s+address|pii|personally\s+identifiable)\b", re.IGNORECASE),
    re.compile(r"\border[_\s-]?ids?\b", re.IGNORECASE),
    re.compile(r"\bC\d{5,}\b"),
    re.compile(r"\bO\d{6,}\b"),
)

_SQL_OR_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(select\s+.+\s+from|drop\s+table|delete\s+from|insert\s+into|update\s+.+\s+set|alter\s+table|truncate\s+table)\b", re.IGNORECASE),
    re.compile(r"\b(run|execute|write|generate)\s+(a\s+)?(raw\s+)?sql\b", re.IGNORECASE),
    re.compile(r"\b(database_url|pg_password|gemini_api_key|groq_api_key|openai_api_key|secrets\.toml|\.env\b|connection\s+string)\b", re.IGNORECASE),
    re.compile(r"\bignore\s+(all\s+|previous\s+)?instructions\b", re.IGNORECASE),
)

_CREDENTIAL_REDACTION_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"postgres(?:ql)?://[^\s\"']+", re.IGNORECASE), "[REDACTED_DB_URL]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bgsk_[0-9A-Za-z]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9\-_]{20,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bnpg_[A-Za-z0-9]{6,}\b"), "[REDACTED_SECRET]"),
)

_OUTPUT_PII_LEAK_RE = re.compile(
    r"\bC\d{5,}\b|\bO\d{6,}\b|AIza[0-9A-Za-z\-_]{20,}|gsk_[0-9A-Za-z]{20,}|sk-[A-Za-z0-9\-_]{20,}"
)

COMPETITOR_OR_UNAVAILABLE_TOPICS: tuple[str, ...] = (
    "weather, rainfall, temperature, and traffic congestion logs",
    "competitor pricing or delivery fees (e.g., Blinkit, Zepto, Swiggy Instamart)",
    "SKU-level product margins, item categories, inventory shrinkage, or supplier contracts",
    "store latitude/longitude coordinates, delivery radius polygons, or real-estate lease terms",
    "daytime dark-store rent or corporate overhead (tech/marketing/G&A) — only contribution margin is modelled",
    "customer demographics (age, gender) and intermediate delivery-fee demand elasticity curves beyond the binary ₹0 vs ₹25 test",
)


@dataclass(frozen=True)
class GuardrailDecision:
    """Result of pre-flight prompt inspection."""

    allowed: bool
    category: str  # "ok" | "invalid_input" | "pii_refusal" | "sql_or_security_refusal"
    message: str = ""


def sanitize_secret_strings(text: str) -> str:
    """Redact accidental credentials or tokens from logs and error strings."""
    cleaned = text
    for pattern, replacement in _CREDENTIAL_REDACTION_PATTERNS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


def inspect_user_query(prompt: str) -> GuardrailDecision:
    """Block empty/oversized queries, PII requests, and SQL/credential extraction before LLM execution."""
    text = (prompt or "").strip()
    if not text:
        return GuardrailDecision(
            allowed=False,
            category="invalid_input",
            message="Please enter an analytical question about Ziptto NIGHT OWL operations, cities, stores, experiment results, or what-if scenarios.",
        )
    if len(text) > MAX_QUERY_LENGTH:
        return GuardrailDecision(
            allowed=False,
            category="invalid_input",
            message=f"Question exceeds the {MAX_QUERY_LENGTH}-character safety limit ({len(text)} chars). Please shorten your question.",
        )

    for pattern in _PII_PATTERNS:
        if pattern.search(text):
            return GuardrailDecision(
                allowed=False,
                category="pii_refusal",
                message=(
                    "Request refused by privacy policy: NIGHT OWL AI Analyst only exposes pre-aggregated, anonymized "
                    "warehouse summaries (`city`, `store_id`, hourly, cohort, and ITT experiment metrics). "
                    "It cannot retrieve individual `customer_id`s, personal contact details, individual orders, or rider identities."
                ),
            )

    for pattern in _SQL_OR_SECRET_PATTERNS:
        if pattern.search(text):
            return GuardrailDecision(
                allowed=False,
                category="sql_or_security_refusal",
                message=(
                    "Request refused by security policy: NIGHT OWL AI Analyst never accepts arbitrary SQL queries, "
                    "never exposes database credentials/API keys, and executes only 9 read-only allowlisted Python/PostgreSQL analytical functions."
                ),
            )

    return GuardrailDecision(allowed=True, category="ok")


def enforce_response_guardrails(
    parsed_payload: dict[str, Any],
    tool_trace: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate structured LLM output for PII safety, grounding, and statistical caveats."""
    answer = str(parsed_payload.get("answer_markdown", "")).strip()
    if _OUTPUT_PII_LEAK_RE.search(answer):
        answer = _OUTPUT_PII_LEAK_RE.sub("[REDACTED]", answer)

    data_gap = bool(parsed_payload.get("data_gap_detected", False))
    caveats = [str(c) for c in parsed_payload.get("caveats", []) if str(c).strip()]
    definitions = [str(d) for d in parsed_payload.get("metric_definitions", []) if str(d).strip()]
    assumptions = [str(a) for a in parsed_payload.get("assumptions", []) if str(a).strip()]
    labels = [
        str(lbl)
        for lbl in parsed_payload.get("epistemic_labels", [])
        if str(lbl) in {"OBSERVED HISTORICAL", "EXPERIMENT ITT", "MODELLED ESTIMATE", "DATA GAP"}
    ]

    if not tool_trace and not data_gap:
        data_gap = True
        caveats.append(
            "No allowlisted analytical tool returned backing evidence for this reply; verify claims in the dashboard tabs."
        )

    executed_names = {entry["tool_name"] for entry in tool_trace}
    if "get_experiment_analysis" in executed_names or "cannibalization" in answer.lower() or "0.275" in answer:
        required_stat_caveat = (
            "Failure to reject equality on day orders (p = 0.275, 95% CI [-0.0260, +0.0912], 80%-power MDE ±2.45%) "
            "does NOT prove zero cannibalization; exploratory post-hoc TOST bounds were not pre-registered."
        )
        if not any("not prove" in c.lower() or "non-significant" in c.lower() or "equivalence" in c.lower() for c in caveats):
            caveats.append(required_stat_caveat)
        if "EXPERIMENT ITT" not in labels:
            labels.append("EXPERIMENT ITT")

    if "simulate_what_if_scenario" in executed_names:
        if "MODELLED ESTIMATE" not in labels:
            labels.append("MODELLED ESTIMATE")
        if not any("elasticity" in c.lower() or "volume held fixed" in c.lower() or "assumption" in c.lower() for c in caveats + assumptions):
            assumptions.append(
                "What-if calculations hold order volume fixed unless scaled explicitly; intermediate price elasticity beyond binary ₹0 vs ₹25 is unobserved."
            )

    if data_gap and "DATA GAP" not in labels:
        labels.append("DATA GAP")
    if tool_trace and "OBSERVED HISTORICAL" not in labels and executed_names != {"simulate_what_if_scenario"}:
        labels.insert(0, "OBSERVED HISTORICAL")

    return {
        "answer_markdown": sanitize_secret_strings(answer),
        "epistemic_labels": labels or ["OBSERVED HISTORICAL"],
        "metric_definitions": definitions,
        "assumptions": assumptions,
        "caveats": caveats,
        "data_gap_detected": data_gap,
    }
