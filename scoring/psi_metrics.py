"""PageSpeed/Lighthouse metric thresholds, ratings and plain-language explanations (shared by UI, PDF and AI summary)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

GOOD, NEEDS, POOR = "good", "needs_improvement", "poor"
RATING_LABEL = {GOOD: "Good", NEEDS: "Needs improvement", POOR: "Poor"}
RATING_COLOR = {GOOD: "#0cce6b", NEEDS: "#ffa400", POOR: "#ff4e42"}
RATING_ICON = {GOOD: "🟢", NEEDS: "🟡", POOR: "🔴"}

# key, label, unit, good_max, poor_min, what it measures, per-rating meaning, fix tip
METRICS: List[Dict[str, Any]] = [
    {"key": "fcp_ms", "label": "First Contentful Paint", "short": "FCP", "unit": "ms", "good": 1800, "poor": 3000,
     "measures": "Time until the first text or image appears.",
     "meaning": {GOOD: "Visitors see something almost immediately.", NEEDS: "A noticeable wait before anything shows.",
                 POOR: "Visitors stare at a blank screen for too long."},
     "tip": "remove render-blocking CSS/JS and use a fast host or CDN"},
    {"key": "lcp_ms", "label": "Largest Contentful Paint", "short": "LCP", "unit": "ms", "good": 2500, "poor": 4000,
     "measures": "Time until the biggest element (usually the hero image or heading) is visible.",
     "meaning": {GOOD: "Main content loads quickly.", NEEDS: "Main content is slightly slow to appear.",
                 POOR: "Main content takes too long; visitors may leave."},
     "tip": "compress and properly size the hero image, preload it and serve modern formats like WebP"},
    {"key": "tbt_ms", "label": "Total Blocking Time", "short": "TBT", "unit": "ms", "good": 200, "poor": 600,
     "measures": "How long JavaScript freezes the page so it cannot react to taps and clicks.",
     "meaning": {GOOD: "The page reacts to input smoothly.", NEEDS: "Short freezes may make taps feel laggy.",
                 POOR: "Heavy scripts freeze the page; it feels unresponsive."},
     "tip": "split large JavaScript bundles, defer non-critical scripts and remove unused libraries"},
    {"key": "cls", "label": "Cumulative Layout Shift", "short": "CLS", "unit": "", "good": 0.1, "poor": 0.25,
     "measures": "How much content jumps around while the page loads.",
     "meaning": {GOOD: "Layout is stable; nothing jumps.", NEEDS: "Some content shifts and may cause mis-clicks.",
                 POOR: "Content jumps a lot, which is frustrating."},
     "tip": "set width/height on images and embeds and reserve space for late-loading content"},
    {"key": "speed_index_ms", "label": "Speed Index", "short": "SI", "unit": "ms", "good": 3400, "poor": 5800,
     "measures": "How quickly the visible part of the page fills in.",
     "meaning": {GOOD: "The page looks complete quickly.", NEEDS: "The page fills in a bit slowly.",
                 POOR: "The page fills in very slowly."},
     "tip": "optimise images, fonts and above-the-fold content"},
]
BY_KEY = {m["key"]: m for m in METRICS}

CATEGORIES: List[Dict[str, str]] = [
    {"key": "lh_performance_score", "label": "Performance", "measures": "Overall loading speed and responsiveness."},
    {"key": "lh_accessibility_score", "label": "Accessibility", "measures": "How usable the page is for people with disabilities."},
    {"key": "lh_best_practices_score", "label": "Best Practices", "measures": "Modern, safe web development practices."},
    {"key": "lh_seo_score", "label": "SEO", "measures": "How easily search engines can understand the page."},
]
CATEGORY_MEANING = {GOOD: "Strong result.", NEEDS: "Room for improvement.", POOR: "Needs urgent attention."}


def rate_metric(key: str, value: Optional[float]) -> Optional[str]:
    if value is None:
        return None
    m = BY_KEY[key]
    return GOOD if value <= m["good"] else NEEDS if value <= m["poor"] else POOR


def rate_score(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    return GOOD if score >= 90 else NEEDS if score >= 50 else POOR


def fmt_value(key: str, value: Optional[float]) -> str:
    if value is None:
        return "n/a"
    if key == "cls":
        return f"{value:.3f}".rstrip("0").rstrip(".") if value else "0"
    return f"{value / 1000:.1f} s" if value >= 1000 else f"{value:.0f} ms"


def metric_rows(metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for m in METRICS:
        v = metrics.get(m["key"])
        r = rate_metric(m["key"], v)
        rows.append({**m, "value": v, "rating": r, "display": fmt_value(m["key"], v),
                     "result_meaning": m["meaning"][r] if r else "Not measured."})
    return rows


def category_rows(metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for c in CATEGORIES:
        v = metrics.get(c["key"])
        r = rate_score(v)
        out.append({**c, "value": v, "rating": r, "result_meaning": CATEGORY_MEANING.get(r, "Not measured.")})
    return out


def zone_scale(key: str) -> Tuple[float, float, float]:
    """Returns (good_pct, needs_pct, poor_pct) widths for the scale bar and the max value of the axis."""
    m = BY_KEY[key]
    axis_max = m["poor"] * 1.6
    g = m["good"] / axis_max * 100
    n = (m["poor"] - m["good"]) / axis_max * 100
    return g, n, 100 - g - n


def marker_pct(key: str, value: Optional[float]) -> float:
    if value is None:
        return 0.0
    return max(1.0, min(value / (BY_KEY[key]["poor"] * 1.6), 1.0) * 100)
