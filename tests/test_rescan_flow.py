"""One-click re-scan: reuses URL + settings and lands on a report with a retest comparison."""
from datetime import datetime, timedelta, timezone

import pytest
from streamlit.testing.v1 import AppTest

import config
from database import report_repository as repo
from frontend import progress
from models.schemas import ScanReport


def mk(sid, score, t, settings=None):
    return ScanReport(scan_id=sid, target_url="https://8.8.8.8/", created_at=t, overall_score=score, verdict="Needs Fixes",
                      performance_metrics={"scan_settings": settings} if settings else {})


def test_rescan_runs_same_settings_and_shows_comparison(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "SUPABASE_URL", ""); monkeypatch.setattr(config, "SUPABASE_KEY", "")
    t0 = datetime.now(timezone.utc) - timedelta(hours=1)
    first = mk("first", 60.0, t0, {"language": "ur", "performance_engine": "pagespeed", "use_ai": False, "ai_model": "m-x"})
    repo.save_report(first)
    seen = {}

    def fake_run_scan(cfg, progress=None):
        seen["cfg"] = cfg
        progress and progress("done", 100, "ok")
        r = mk("second", 82.5, datetime.now(timezone.utc))
        repo.save_report(r)
        return r
    monkeypatch.setattr(progress, "run_scan", fake_run_scan)

    at = AppTest.from_file("/home/claude/shipcheck/app.py", default_timeout=60)
    at.session_state["report"], at.session_state["view"] = first, "report"
    at.run()
    assert not at.exception
    [b for b in at.button if "Re-scan" in b.label][0].click().run()
    assert not at.exception
    cfg = seen["cfg"]
    assert (cfg.target_url, cfg.language, cfg.performance_engine, cfg.use_ai, cfg.ai_model) == ("https://8.8.8.8/", "ur", "pagespeed", False, "m-x")
    assert cfg.authorization_confirmed
    assert any("60" in s.value and "82.5" in s.value and "+22.5" in s.value for s in at.success)
    assert "Retest comparison" in [t.label for t in at.tabs]
    assert at.session_state["report"].scan_id == "second"


def test_rescan_failure_keeps_old_report(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "SUPABASE_URL", ""); monkeypatch.setattr(config, "SUPABASE_KEY", "")
    first = mk("first", 60.0, datetime.now(timezone.utc))
    repo.save_report(first)

    def boom(cfg, progress=None):
        raise ValueError("The hostname could not be resolved (DNS failure).")
    monkeypatch.setattr(progress, "run_scan", boom)
    at = AppTest.from_file("/home/claude/shipcheck/app.py", default_timeout=60)
    at.session_state["report"], at.session_state["view"] = first, "report"
    at.run()
    [b for b in at.button if "Re-scan" in b.label][0].click().run()
    assert any("Re-scan failed" in e.value for e in at.error)
