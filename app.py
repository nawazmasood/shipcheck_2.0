"""ShipCheck - Streamlit entry point.  Run:  streamlit run app.py"""
import streamlit as st

from database import store as repo
from frontend import charts
from frontend.comparison import render_comparison
from frontend.dashboard import render_dashboard
from frontend.home import render_home
from frontend.progress import run_with_progress
from frontend.sidebar import render_sidebar
from models.schemas import ScanConfig

st.set_page_config(page_title="ShipCheck", page_icon="🚢", layout="wide")
charts.inject_css()
ss = st.session_state
ss.setdefault("view", "new")
ss.setdefault("report", None)
ss.setdefault("prefill", "")


@st.cache_data(ttl=20, show_spinner=False)
def recent_scans():
    return repo.list_recent(30)


def new_scan(prefill: str = ""):
    ss["view"], ss["prefill"] = "new", prefill


def open_report(scan_id: str):
    r = repo.get_report(scan_id)
    if r:
        ss["report"], ss["view"] = r, "report"


def rescan():
    """One-click re-scan: same URL and settings as the report being viewed (permission was confirmed for the first scan)."""
    r = ss.get("report")
    if not r:
        return
    st_ = r.performance_metrics.get("scan_settings", {})
    ss["pending"] = ScanConfig(target_url=r.target_url, language=st_.get("language", r.language),
                               performance_engine=st_.get("performance_engine", "auto"), use_ai=st_.get("use_ai", True),
                               ai_model=st_.get("ai_model"), authorization_confirmed=True)
    ss["before_score"] = r.overall_score


try:
    rows = recent_scans()
except Exception as e:
    rows = []
    st.sidebar.warning(f"History unavailable: {str(e)[:80]}")
render_sidebar(rows, ss["report"].scan_id if ss["view"] == "report" and ss["report"] else None, new_scan, open_report, repo.backend())

if ss.get("pending"):
    cfg = ss.pop("pending")
    st.title("🔄 Re-scanning")
    st.caption(f"Testing {cfg.target_url} again with the same settings...")
    result, error = run_with_progress(cfg)
    if error:
        st.error(f"Re-scan failed: {error}")
    else:
        recent_scans.clear()
        before, after = ss.pop("before_score", None), result.overall_score
        if before is not None and after is not None:
            d = round(after - before, 1)
            ss["flash"] = (f"Re-scan complete: score {before:g} → {after:g} ({d:+g}). See the **Retest comparison** tab for resolved, "
                           "persisting and new issues.")
        else:
            ss["flash"] = "Re-scan complete. See the Retest comparison tab."
        ss["report"], ss["view"] = result, "report"
        st.rerun()

if ss["view"] == "report" and ss["report"]:
    report = ss["report"]
    if ss.get("flash"):
        st.success(ss.pop("flash"))
    prev = repo.get_previous_report(report.target_url, report.created_at)
    tabs = st.tabs(["Results"] + (["Retest comparison"] if prev else []))
    with tabs[0]:
        render_dashboard(report, on_rescan=rescan)
    if prev:
        with tabs[1]:
            render_comparison(prev, report)
else:
    form = render_home(default_url=ss.get("prefill", ""))
    if form["go"]:
        cfg = ScanConfig(target_url=form["url"], language=form["language"], performance_engine=form["performance"],
                         use_ai=form["use_ai"], ai_model=form["ai_model"], authorization_confirmed=form["auth"])
        result, error = run_with_progress(cfg)
        if error:
            st.error(f"Scan could not start: {error}")
        else:
            recent_scans.clear()
            ss["report"], ss["view"] = result, "report"
            st.rerun()
