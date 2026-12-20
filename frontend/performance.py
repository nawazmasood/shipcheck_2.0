"""'Performance Metrics' tab: Google PageSpeed Insights results."""
import html

import streamlit as st

from ai.psi_summarizer import deterministic_summary
from frontend import charts
from scoring import psi_metrics as pm


def render_performance_tab(report):
    m = report.performance_metrics
    st.header("Google PageSpeed Insights")
    if m.get("lh_performance_score") is None and not any(m.get(x["key"]) is not None for x in pm.METRICS):
        st.info("No performance data for this scan. Google PageSpeed Insights could not test this URL (see Test coverage for the reason), e.g. it cannot reach localhost or private sites.")
        return
    source = m.get("performance_source", "PageSpeed Insights")
    st.caption(f"Data source for this scan: {source}. These results are shown for reference and are kept separate from the ShipCheck readiness score.")

    summ = m.get("psi_summary") or {"lines": deterministic_summary(m), "by": "automatic summary"}
    items = "".join(f"<li>{html.escape(x)}</li>" for x in summ["lines"][:5])
    st.markdown("**Summary of your page speed results**")
    st.markdown(f'<div class="sc-summary"><ol>{items}</ol></div>', unsafe_allow_html=True)
    st.caption(f"Written by: {summ.get('by', 'automatic summary')}")

    st.markdown("**PageSpeed category scores**")
    cats = pm.category_rows(m)
    cards = []
    for c in cats:
        v = c["value"]
        cards.append(charts.donut([(v or 0, charts.score_color(v)), (100 - (v or 0), "rgba(128,128,128,0.0)")],
                                  "n/a" if v is None else str(v), c["label"], c["result_meaning"]))
    st.markdown(charts.grid(cards), unsafe_allow_html=True)

    st.markdown("**Metric breakdown**")
    st.markdown(charts.metrics_table(m), unsafe_allow_html=True)
    st.markdown(charts.legend(), unsafe_allow_html=True)
