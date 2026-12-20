import os
from pathlib import Path

import pandas as pd
import streamlit as st

from frontend import charts
from frontend.format import fmt_dt
from frontend.issue_cards import render_issue_list
from frontend.performance import render_performance_tab
from models.enums import CATEGORY_LABELS, Severity
from models.schemas import ScanReport
from reporting.pdf_report import build_pdf

VERDICT_ICON = {"Ship It!": "🟢", "Almost Ready": "🟡", "Needs Fixes": "🔴", "Incomplete": "⚪"}


@st.cache_data(show_spinner="Preparing PDF...", max_entries=8)
def _pdf_bytes(report_json: str) -> bytes:
    return build_pdf(ScanReport.model_validate_json(report_json))


def _filename(report) -> str:
    from frontend.format import short_url, to_local
    host = "".join(ch if ch.isalnum() else "-" for ch in short_url(report.target_url, 40)).strip("-")
    return f"shipcheck-{host}-{to_local(report.created_at):%Y%m%d-%H%M}.pdf"


def render_dashboard(report, on_rescan=None):
    charts.inject_css()
    head, b1, b2 = st.columns([5, 1.3, 1.6])
    with head:
        st.subheader(f"Report for {report.target_url}")
        st.caption(f"Scanned on {fmt_dt(report.created_at)} · scan {report.scan_id} · status: {report.scan_status}")
    if on_rescan:
        b1.button("🔄 Re-scan", on_click=on_rescan, type="primary", width="stretch",
                  help="Apply the suggested fixes, then click to scan this URL again with the same settings and compare results")
    try:
        b2.download_button("⬇️ Download PDF", data=_pdf_bytes(report.model_dump_json()), file_name=_filename(report),
                           mime="application/pdf", width="stretch")
    except Exception as e:  # PDF problems must never break the dashboard
        b2.warning(f"PDF unavailable: {str(e)[:80]}")

    if report.issues:
        st.caption("💡 Applied the fixes? Click **Re-scan** to test this URL again with the same settings; a Retest comparison tab will show what was resolved.")
    crit = [i for i in report.issues if i.severity == Severity.CRITICAL]
    if crit:
        st.error(f"🟣 {len(crit)} critical issue(s) found — fix these regardless of the overall score: "
                 + "; ".join(i.title for i in crit))
    if report.scan_status != "completed":
        st.warning("This is a partial report. Some engines failed, so untested areas are not scored. See Test coverage.")

    c1, c2 = st.columns([1, 2])
    with c1:
        score = "—" if report.overall_score is None else f"{report.overall_score:g}/100"
        st.metric("Readiness score", score)
        st.markdown(f"### {VERDICT_ICON.get(report.verdict, '')} {report.verdict}")
        st.caption(f"Based on {report.tested_weight_percent:g}% of the scoring weight actually tested.")
    with c2:
        counts = {s: sum(1 for i in report.issues if i.severity == s) for s in Severity}
        cols = st.columns(4)
        for col, s in zip(cols, (Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW)):
            col.metric(s.value.title(), counts[s])

    t_issues, t_shots, t_perf, t_cov = st.tabs(["Issues", "Screenshots", "Performance Metrics", "Test coverage"])
    with t_issues:
        st.markdown("**Score breakdown** — points earned out of the points each area is worth")
        cols = st.columns(6)
        cols[0].markdown(charts.score_donut(report.overall_score, 100, "Overall", report.verdict, size=124), unsafe_allow_html=True)
        for col, cs in zip(cols[1:], report.category_scores):
            sub = f"{cs.issues_count} issue(s)" + (" · partial" if cs.coverage_status == "partial" else "")
            col.markdown(charts.score_donut(cs.score, cs.weight, CATEGORY_LABELS[cs.category], sub, size=124), unsafe_allow_html=True)
        st.caption("Each of the 5 areas is worth 20 points. Green = earned, red = points lost to issues. "
                   "Areas that could not be tested are excluded from the overall score.")
        st.divider()
        render_issue_list(report.issues, "main")
    with t_shots:
        cols = st.columns(max(len(report.screenshots), 1))
        for col, (vp, path) in zip(cols, report.screenshots.items()):
            if path.startswith("http") or os.path.exists(path):
                col.image(path, caption=vp.title(), width="stretch")
        if not report.screenshots:
            st.info("No screenshots were captured.")
    with t_perf:
        render_performance_tab(report)
    with t_cov:
        cols = ["Engine", "Status", "Checks", "Failed", "Error"]
        st.table(pd.DataFrame([[c.engine_name, c.execution_status, c.completed_checks, c.failed_checks, c.error_message or ""]
                               for c in report.coverage], columns=cols).set_index("Engine"))
        ai = report.performance_metrics.get("ai", {})
        if ai:
            who = ai.get("provider")
            st.caption(f"AI provider: {(who + ' · ' + str(ai.get('model'))) if who else 'none (deterministic fallback text)'}"
                       f" · explained by AI: {ai.get('ai_explained', 0)} · retrieval mode: {ai.get('rag_mode', 'n/a')}")
        if report.performance_metrics.get("storage_error"):
            st.warning("Report could not be saved: " + report.performance_metrics["storage_error"])
        st.caption("Automated accessibility results are not a WCAG certification.")
