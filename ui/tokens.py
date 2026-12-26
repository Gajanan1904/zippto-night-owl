"""Canonical dark-first design tokens and WCAG 2.1 contrast verification for NIGHT OWL."""

from __future__ import annotations

COLORS: dict[str, str] = {
    "bg_canvas": "#0A0E14",
    "bg_sidebar": "#0D1219",
    "bg_surface": "#111721",
    "bg_surface_2": "#161E2A",
    "border_subtle": "#1F2937",
    "border_strong": "#2A3547",
    "text_primary": "#E6EDF6",
    "text_secondary": "#9AA7B8",
    "text_muted": "#7C8BA1",
    "pos": "#10B981",
    "pos_soft": "#34D399",
    "neg": "#EF4444",
    "neg_soft": "#F87171",
    "warn": "#F59E0B",
    "ai": "#8B5CF6",
    "ai_soft": "#A78BFA",
    "neutral_data": "#64748B",
    "accent": "#3B82F6",
    "bar_muted": "#243044",
    "grid_horiz": "#1A2230",
}

SPACING: dict[str, int] = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 16,
    "card_pad": 20,
    "page_pad": 24,
    "xl": 32,
    "xxl": 48,
    "max_width": 1440,
}

RADII: dict[str, str] = {
    "card": "8px",
    "control": "6px",
    "chip": "4px",
    "pill": "999px",
}

TYPOGRAPHY: dict[str, object] = {
    "font_family": "'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif",
    "weights": (400, 500, 600),
    "scale_px": (12, 13, 14, 16, 20, 24, 32),
    "body_line_height": 1.5,
    "data_line_height": 1.35,
}

# Text-bearing badges & KPI deltas use soft accessible hues where needed (>= 4.5:1 on surfaces)
SEMANTIC_TONES: dict[str, dict[str, str]] = {
    "pos": {
        "text": COLORS["pos_soft"],
        "graphic": COLORS["pos"],
        "tint": "rgba(16, 185, 129, 0.06)",
        "border": "rgba(16, 185, 129, 0.35)",
        "icon": "trending_up",
    },
    "neg": {
        "text": COLORS["neg_soft"],
        "graphic": COLORS["neg"],
        "tint": "rgba(239, 68, 68, 0.06)",
        "border": "rgba(239, 68, 68, 0.38)",
        "icon": "trending_down",
    },
    "warn": {
        "text": COLORS["warn"],
        "graphic": COLORS["warn"],
        "tint": "rgba(245, 158, 11, 0.06)",
        "border": "rgba(245, 158, 11, 0.38)",
        "icon": "alert_triangle",
    },
    "ai": {
        "text": COLORS["ai_soft"],
        "graphic": COLORS["ai"],
        "tint": "rgba(139, 92, 246, 0.07)",
        "border": "rgba(139, 92, 246, 0.40)",
        "icon": "terminal",
    },
    "accent": {
        "text": COLORS["text_primary"],
        "graphic": COLORS["accent"],
        "tint": "rgba(59, 130, 246, 0.07)",
        "border": "rgba(59, 130, 246, 0.40)",
        "icon": "activity",
    },
    "neutral": {
        "text": COLORS["text_secondary"],
        "graphic": COLORS["neutral_data"],
        "tint": COLORS["bg_surface_2"],
        "border": COLORS["border_subtle"],
        "icon": "info",
    },
}


def relative_luminance(hex_color: str) -> float:
    """Compute WCAG 2.1 relative luminance for a 6-digit hex color."""
    cleaned = hex_color.lstrip("#")
    rgb = [int(cleaned[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """Compute exact WCAG 2.1 contrast ratio between foreground and background hex colors."""
    l1, l2 = relative_luminance(fg_hex), relative_luminance(bg_hex)
    return round((max(l1, l2) + 0.05) / (min(l1, l2) + 0.05), 2)


def verify_palette_contrast() -> list[dict[str, object]]:
    """Audit text-surface (>=4.5) and chart-graphic (>=3.0) WCAG 2.1 ratios cleanly."""
    surfaces = ("bg_canvas", "bg_sidebar", "bg_surface", "bg_surface_2")
    text_checks = (
        ("text_primary", 4.5),
        ("text_secondary", 4.5),
        ("text_muted", 4.5),
        ("pos_soft", 4.5),
        ("pos", 4.5),
        ("neg_soft", 4.5),
        ("warn", 4.5),
        ("ai_soft", 4.5),
        ("accent", 4.5),
    )
    graphic_checks = (
        ("neg", 3.0),
        ("ai", 3.0),
        ("neutral_data", 3.0),
    )
    results: list[dict[str, object]] = []
    for token_name, min_req in text_checks + graphic_checks:
        fg = COLORS[token_name]
        for bg_name in surfaces:
            ratio = contrast_ratio(fg, COLORS[bg_name])
            results.append(
                {
                    "fg_token": token_name,
                    "bg_token": bg_name,
                    "ratio": ratio,
                    "required": min_req,
                    "pass": ratio >= min_req,
                }
            )
    return results
