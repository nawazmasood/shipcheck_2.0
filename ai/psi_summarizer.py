"""5-line plain-language explanation of PageSpeed results. AI when available, deterministic otherwise."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from ai.llm import Provider
from scoring import psi_metrics as pm


def _rating_word(r: Optional[str]) -> str:
    return {pm.GOOD: "good", pm.NEEDS: "needs improvement", pm.POOR: "poor"}.get(r or "", "not measured")


def deterministic_summary(m: Dict[str, Any]) -> List[str]:
    perf, acc, bp, seo = (m.get(k) for k in ("lh_performance_score", "lh_accessibility_score", "lh_best_practices_score", "lh_seo_score"))
    lines: List[str] = []
    if perf is not None:
        extra = ", ".join(f"{n} {v}" for n, v in (("accessibility", acc), ("best practices", bp), ("SEO", seo)) if v is not None)
        lines.append(f"Overall, the page scores {perf}/100 for performance, which is {_rating_word(pm.rate_score(perf))}"
                     + (f"; other Lighthouse scores: {extra}." if extra else "."))
    else:
        lines.append("A performance score was not available for this scan.")

    fcp, lcp = m.get("fcp_ms"), m.get("lcp_ms")
    if fcp is not None or lcp is not None:
        bits = []
        if fcp is not None:
            bits.append(f"first content appears after {pm.fmt_value('fcp_ms', fcp)} ({_rating_word(pm.rate_metric('fcp_ms', fcp))})")
        if lcp is not None:
            bits.append(f"the main content is ready after {pm.fmt_value('lcp_ms', lcp)} ({_rating_word(pm.rate_metric('lcp_ms', lcp))})")
        lines.append("Loading: " + " and ".join(bits) + ".")
    else:
        lines.append("Loading-time metrics (FCP and LCP) were not available.")

    tbt = m.get("tbt_ms")
    if tbt is not None:
        r = pm.rate_metric("tbt_ms", tbt)
        lines.append(f"Interactivity: Total Blocking Time is {pm.fmt_value('tbt_ms', tbt)} ({_rating_word(r)}), so "
                     + pm.BY_KEY["tbt_ms"]["meaning"][r][0].lower() + pm.BY_KEY["tbt_ms"]["meaning"][r][1:])
    else:
        lines.append("Interactivity (Total Blocking Time) was not measured.")

    cls, si = m.get("cls"), m.get("speed_index_ms")
    bits = []
    if cls is not None:
        bits.append(f"layout shift is {pm.fmt_value('cls', cls)} ({_rating_word(pm.rate_metric('cls', cls))})")
    if si is not None:
        bits.append(f"Speed Index is {pm.fmt_value('speed_index_ms', si)} ({_rating_word(pm.rate_metric('speed_index_ms', si))})")
    lines.append(("Visual stability: " + " and ".join(bits) + ".") if bits else "Visual stability metrics were not available.")

    worst = None
    for row in pm.metric_rows(m):
        if row["rating"] in (pm.POOR, pm.NEEDS):
            rank = 2 if row["rating"] == pm.POOR else 1
            if worst is None or rank > worst[0]:
                worst = (rank, row)
    if worst:
        row = worst[1]
        lines.append(f"Top priority: improve {row['label']} ({row['short']}) - {row['tip']}.")
    elif perf is not None:
        lines.append("Top priority: every measured metric is in Google's good range, so keep re-testing after each change.")
    else:
        lines.append("Top priority: re-run the scan with a performance engine enabled to get actionable numbers.")
    return lines[:5]


def summarize_pagespeed(m: Dict[str, Any], language: str, provider: Optional[Provider]) -> Dict[str, Any]:
    fallback = {"lines": deterministic_summary(m), "by": "automatic summary", "language": "en"}
    if provider is None:
        return fallback
    lang = "Urdu (use Urdu script)" if language == "ur" else "English"
    data = {k: m.get(k) for k in ("lh_performance_score", "lh_accessibility_score", "lh_best_practices_score", "lh_seo_score",
                                  "fcp_ms", "lcp_ms", "tbt_ms", "cls", "speed_index_ms")}
    system = ("You are ShipCheck's page-speed analyst writing for a beginner. The numbers inside <metrics> are measured results "
              "(times in milliseconds, CLS unitless, scores 0-100). Write EXACTLY 5 short lines, each under 30 words: "
              "1) overall result, 2) loading speed, 3) interactivity, 4) visual stability, 5) the single most important thing to fix. "
              "Use only the given numbers; do not invent data. Reply with JSON only: {\"lines\": [five strings]}. "
              f"Write in {lang}.")
    out = provider.chat_json(system, "<metrics>" + json.dumps(data) + "</metrics>")
    lines = out.get("lines") if isinstance(out, dict) else None
    if isinstance(lines, list) and len(lines) >= 5 and all(isinstance(x, str) and x.strip() for x in lines[:5]):
        label = provider.name + (f" ({provider.model})" if provider.model else "")
        return {"lines": [x.strip()[:300] for x in lines[:5]], "by": label, "language": language}
    return fallback
