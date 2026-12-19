"""Google PageSpeed Insights (PSI) API - ShipCheck's only performance engine.

Google fetches the page itself, so only publicly reachable URLs can be tested.
PSI returns a Lighthouse report; parse_lighthouse() turns it into metrics and issues."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

import httpx

import config
from engine.url_validator import is_private_host
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

# metric -> (audit id, unit, medium threshold, high threshold, label)
METRICS = {
    "lcp_ms": ("largest-contentful-paint", 2500, 4000, "Largest Contentful Paint"),
    "cls": ("cumulative-layout-shift", 0.1, 0.25, "Cumulative Layout Shift"),
    "tbt_ms": ("total-blocking-time", 200, 600, "Total Blocking Time"),
    "fcp_ms": ("first-contentful-paint", 1800, 3000, "First Contentful Paint"),
    "speed_index_ms": ("speed-index", 3400, 5800, "Speed Index"),
}


def parse_lighthouse(lhr: Dict[str, Any], page_url: str) -> Tuple[Dict[str, Any], List[Issue]]:
    cats = lhr.get("categories", {})
    audits = lhr.get("audits", {})
    metrics: Dict[str, Any] = {}
    for k in ("performance", "accessibility", "best-practices", "seo"):
        s = cats.get(k, {}).get("score")
        metrics[f"lh_{k.replace('-', '_')}_score"] = None if s is None else round(s * 100)
    for key, (audit_id, _m, _h, _label) in METRICS.items():
        metrics[key] = audits.get(audit_id, {}).get("numericValue")

    issues: List[Issue] = []
    perf = metrics.get("lh_performance_score")
    if perf is not None and perf < 90:
        issues.append(make_issue(
            title=f"PageSpeed performance score is {perf}/100",
            description="Google PageSpeed Insights rates the page's loading performance below the 'good' threshold of 90.",
            category=Category.PERFORMANCE, severity=Severity.HIGH if perf < 50 else Severity.MEDIUM,
            rule_id="performance.lh_score", source="pagespeed", key="score", page_url=page_url,
            observed=f"{perf}/100", expected=">= 90",
            recommendation="Work through PageSpeed Insights' opportunities: compress images, defer JavaScript, reduce render-blocking resources."))
    for key, (audit_id, med, high, label) in METRICS.items():
        v = metrics.get(key)
        if v is None:
            continue
        sev = Severity.HIGH if v > high else Severity.MEDIUM if v > med else None
        if key in ("fcp_ms", "speed_index_ms") and sev == Severity.HIGH:
            sev = Severity.MEDIUM
        if sev is None:
            continue
        unit = "" if key == "cls" else " ms"
        issues.append(make_issue(
            title=f"Poor {label}", description=f"{label} is {v:.2f}{unit}; target is under {med}{unit}.",
            category=Category.PERFORMANCE, severity=sev, rule_id=f"performance.{key}", source="pagespeed", key=key,
            page_url=page_url, observed=f"{v:.2f}{unit}", expected=f"< {med}{unit}",
            details=audits.get(audit_id, {}).get("description", "")[:300],
            recommendation=f"Improve {label}: optimise images and fonts, reduce JavaScript and avoid layout shifts."))
    return metrics, issues


def run_pagespeed_audit(url: str) -> Tuple[Dict[str, Any], List[Issue]]:
    host = urlparse(url).hostname or ""
    if is_private_host(host):
        raise RuntimeError("PageSpeed Insights can only test publicly reachable URLs (not localhost/private addresses).")
    params = [("url", url), ("strategy", "mobile")] + [("category", c) for c in ("performance", "accessibility", "best-practices", "seo")]
    if config.PAGESPEED_API_KEY:
        params.append(("key", config.PAGESPEED_API_KEY))
    r = httpx.get(PSI_ENDPOINT, params=params, timeout=config.PSI_TIMEOUT_S)
    if r.status_code == 429:
        raise RuntimeError("PageSpeed Insights quota exceeded. Set PAGESPEED_API_KEY (free) to get a higher quota.")
    if r.status_code != 200:
        try:
            msg = r.json().get("error", {}).get("message", "")
        except Exception:
            msg = r.text
        raise RuntimeError(f"PageSpeed Insights error {r.status_code}: {msg[:200]}")
    lhr = r.json().get("lighthouseResult")
    if not lhr:
        raise RuntimeError("PageSpeed Insights returned no Lighthouse result.")
    return parse_lighthouse(lhr, url)
