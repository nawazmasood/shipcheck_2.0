"""Dependency-free SVG/HTML visuals. Colours work in both light and dark Streamlit themes."""
from __future__ import annotations

import html
import math
from typing import List, Optional, Sequence, Tuple

import streamlit as st

from scoring import psi_metrics as pm

TRACK = "rgba(128,128,128,0.22)"
CSS = """
<style>
.sc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:16px;margin:8px 0 14px}
.sc-card{text-align:center;padding:14px 8px 10px;border:1px solid rgba(128,128,128,.28);border-radius:12px;min-width:0}
.sc-card svg{max-width:100%;height:auto}
.sc-card .sc-label{font-weight:600;font-size:.9rem;margin-top:2px}
.sc-card .sc-sub{font-size:.75rem;opacity:.65}
.sc-summary{border-left:4px solid #2563eb;padding:10px 14px;border-radius:6px;background:rgba(37,99,235,.08);margin:6px 0 14px}
.sc-summary ol{margin:0;padding-left:20px}.sc-summary li{margin:3px 0}
.sc-table-wrap{overflow-x:auto}
table.sc-table{width:100%;border-collapse:collapse;font-size:.88rem}
table.sc-table th{text-align:left;padding:8px 10px;border-bottom:2px solid rgba(128,128,128,.35);font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;opacity:.75}
table.sc-table td{padding:10px;border-bottom:1px solid rgba(128,128,128,.2);vertical-align:top}
.sc-chip{display:inline-block;padding:2px 10px;border-radius:999px;font-size:.75rem;font-weight:600;color:#fff;white-space:nowrap}
.sc-val{font-size:1.05rem;font-weight:700;white-space:nowrap}
.sc-muted{opacity:.65;font-size:.78rem}
.sc-bar{position:relative;height:8px;border-radius:4px;overflow:hidden;display:flex;margin-top:6px;min-width:110px}
.sc-bar span{display:block;height:100%}
.sc-mark{position:absolute;top:-3px;width:3px;height:14px;background:currentColor;border-radius:2px}
.sc-bar-wrap{position:relative}
section[data-testid="stSidebar"] .stButton button{justify-content:flex-start;text-align:left}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def donut(segments: Sequence[Tuple[float, str]], center: str, label: str = "", sub: str = "", size: int = 120, thickness: int = 14) -> str:
    total = sum(v for v, _ in segments) or 1
    r = (size - thickness) / 2
    c = 2 * math.pi * r
    cx = size / 2
    parts = [f'<circle cx="{cx}" cy="{cx}" r="{r}" fill="none" stroke="{TRACK}" stroke-width="{thickness}"/>']
    offset = 0.0
    for value, color in segments:
        if value <= 0:
            continue
        length = c * value / total
        parts.append(f'<circle cx="{cx}" cy="{cx}" r="{r}" fill="none" stroke="{color}" stroke-width="{thickness}" '
                     f'stroke-dasharray="{length:.2f} {c - length:.2f}" stroke-dashoffset="{-offset:.2f}" '
                     f'transform="rotate(-90 {cx} {cx})"/>')
        offset += length
    parts.append(f'<text x="{cx}" y="{cx + 2}" text-anchor="middle" dominant-baseline="middle" fill="currentColor" '
                 f'font-size="{size * (0.22 if len(center) <= 5 else 0.15):.0f}" font-weight="700">{html.escape(center)}</text>')
    svg = f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">{"".join(parts)}</svg>'
    return (f'<div class="sc-card">{svg}<div class="sc-label">{html.escape(label)}</div>'
            f'<div class="sc-sub">{html.escape(sub)}</div></div>')


def grid(cards: Sequence[str]) -> str:
    """Lays chart cards out in a responsive grid with even gaps (wraps on narrow screens)."""
    return f'<div class="sc-grid">{"".join(cards)}</div>'


def score_color(score: Optional[float]) -> str:
    r = pm.rate_score(score)
    return pm.RATING_COLOR.get(r, "#9ca3af")


def score_donut(score: Optional[float], total: float, label: str, sub: str = "", size: int = 120) -> str:
    """Pie showing earned points out of `total` (score is 0-100)."""
    if score is None:
        return donut([(1, TRACK)], "n/a", label, "not tested", size)
    earned = round(score / 100 * total, 1)
    return donut([(earned, score_color(score)), (total - earned, "rgba(239,68,68,0.28)")],
                 f"{earned:g}/{total:g}", label, sub or f"score {score:g}/100", size)


def metric_bar(key: str, value: Optional[float]) -> str:
    g, n, p = pm.zone_scale(key)
    pos = pm.marker_pct(key, value)
    return (f'<div class="sc-bar-wrap"><div class="sc-bar"><span style="width:{g:.1f}%;background:{pm.RATING_COLOR[pm.GOOD]}"></span>'
            f'<span style="width:{n:.1f}%;background:{pm.RATING_COLOR[pm.NEEDS]}"></span>'
            f'<span style="width:{p:.1f}%;background:{pm.RATING_COLOR[pm.POOR]}"></span></div>'
            f'<div class="sc-mark" style="left:calc({pos:.1f}% - 1px)"></div></div>')


def chip(rating: Optional[str]) -> str:
    if not rating:
        return '<span class="sc-chip" style="background:#9ca3af">n/a</span>'
    return f'<span class="sc-chip" style="background:{pm.RATING_COLOR[rating]}">{pm.RATING_LABEL[rating]}</span>'


def metrics_table(metrics: dict) -> str:
    rows = []
    for r in pm.metric_rows(metrics):
        bar = metric_bar(r["key"], r["value"]) if r["value"] is not None else ""
        rows.append(
            f'<tr><td><b>{html.escape(r["label"])}</b> <span class="sc-muted">({r["short"]})</span>'
            f'<div class="sc-muted">{html.escape(r["measures"])}</div></td>'
            f'<td><div class="sc-val">{html.escape(r["display"])}</div>{bar}</td>'
            f'<td>{chip(r["rating"])}</td><td>{html.escape(r["result_meaning"])}</td></tr>')
    head = "<tr><th>Metric</th><th>Your result</th><th>Rating</th><th>What your score means</th></tr>"
    return f'<div class="sc-table-wrap"><table class="sc-table">{head}{"".join(rows)}</table></div>'


def legend() -> str:
    return ('<div class="sc-muted" style="margin-top:6px">Scale bars: '
            f'<span style="color:{pm.RATING_COLOR[pm.GOOD]}">■</span> good &nbsp;'
            f'<span style="color:{pm.RATING_COLOR[pm.NEEDS]}">■</span> needs improvement &nbsp;'
            f'<span style="color:{pm.RATING_COLOR[pm.POOR]}">■</span> poor &nbsp;· the dark marker shows where this page falls. '
            "Thresholds are Google's Core Web Vitals guidance.</div>")
