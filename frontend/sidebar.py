"""Chat-style scan history in the sidebar."""
import streamlit as st

from frontend import theme

from frontend.format import fmt_time, group_scans, score_badge, short_url, to_local


def render_sidebar(rows, active_id, on_new, on_open, backend: str):
    sb = st.sidebar
    sb.markdown("## 🚢 ShipCheck")
    theme.render_toggle(sb)
    sb.button("＋  New scan", on_click=on_new, type="primary", width="stretch", key="btn_new")
    sb.markdown("##### History")
    if not rows:
        sb.caption("Your scans will appear here.")
    for label, items in group_scans(rows):
        sb.caption(label)
        for r in items:
            score = r.get("overall_score")
            text = f"{score_badge(score)} {short_url(r['target_url'], 24)}  ·  {'—' if score is None else f'{score:g}'}"
            sb.button(text, key=f"h_{r['scan_id']}", on_click=on_open, args=(r["scan_id"],),
                      type="secondary" if r["scan_id"] == active_id else "tertiary", width="stretch",
                      help=f"{r['target_url']}\n{to_local(r['created_at']):%d %b %Y}, {fmt_time(to_local(r['created_at']))}")
    sb.divider()
    sb.caption("Storage: Supabase" if backend == "supabase" else "Storage: local SQLite (resets on cloud restarts)")
