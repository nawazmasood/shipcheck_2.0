from datetime import datetime, timezone

import pytest

import config
from ai.psi_summarizer import deterministic_summary
from engine import scan_controller as sc
from engine.browser_audit import BrowserResult
from models.enums import Category, Severity
from models.schemas import ScanConfig, ScanReport, TestCoverage, make_issue
from reporting.pdf_report import _clean, build_pdf
from scoring.normalizer import normalize
from scoring.scoring_engine import calculate_scores, verdict

ENGINES = ["browser", "links", "seo", "html", "security", "accessibility", "lighthouse"]


def sample(lang="en", with_perf=True, with_issue=True):
    iss = normalize([make_issue(title="Broken \u2192 image <b>", description="d \u2705 \u0627\u0631\u062f\u0648", category=Category.SECURITY_LINKS,
                                severity=Severity.HIGH, rule_id="images.broken", source="t", key="a", recommendation="fix & retest")]) if with_issue else []
    for i in iss:
        i.fix_prompt = "line1\nline2 <script>"
    cov = [TestCoverage(engine_name=e, execution_status="completed") for e in ENGINES]
    cats, overall, pct = calculate_scores(iss, cov)
    m = {}
    if with_perf:
        m = {"lh_performance_score": 80, "lcp_ms": 3000.0, "performance_source": "PageSpeed Insights"}
    return ScanReport(scan_id="s1", target_url="https://x.com/", created_at=datetime.now(timezone.utc), language=lang, overall_score=overall,
                      verdict=verdict(overall), tested_weight_percent=pct, category_scores=cats, issues=iss, coverage=cov, performance_metrics=m)


@pytest.mark.parametrize("lang,perf,issue", [("en", True, True), ("ur", True, True), ("en", False, False), ("en", True, False)])
def test_pdf_builds_for_all_shapes(lang, perf, issue):
    out = build_pdf(sample(lang, perf, issue))
    assert out[:5] == b"%PDF-" and len(out) > 3000


def test_pdf_handles_partial_report_and_text_cleaning():
    r = sample()
    r.category_scores[1].score = None
    r.scan_status = "partial"
    assert build_pdf(r)[:5] == b"%PDF-"
    assert "<b>" not in _clean("<b>x</b>") and "?" in _clean("arrow \u2192")


def test_pdf_embeds_text():
    import io
    import pypdf
    txt = "".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(build_pdf(sample()))).pages)
    assert "ShipCheck Report" in txt and "Google PageSpeed Insights" in txt and "Broken" in txt


def test_controller_stores_psi_summary_and_model(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "SUPABASE_URL", ""); monkeypatch.setattr(config, "SUPABASE_KEY", "")
    monkeypatch.setattr(config, "LLM_PROVIDER", "none")
    br = BrowserResult(final_url="https://8.8.8.8/", html="<html><head><title>Hello there world</title></head><body><h1>x</h1></body></html>",
                       status=200, checks_completed=2)
    monkeypatch.setattr(sc, "run_browser_audit", lambda *a: br)
    monkeypatch.setattr(sc, "run_link_audit", lambda *a: ([], 1, 0))
    monkeypatch.setattr(sc, "run_accessibility_audit", lambda u: [])
    monkeypatch.setattr(sc, "lighthouse_available", lambda: False)
    monkeypatch.setattr(sc, "run_pagespeed_audit", lambda u: ({"lh_performance_score": 70, "lcp_ms": 3000.0}, []))
    r = sc.run_scan(ScanConfig(target_url="https://8.8.8.8/", authorization_confirmed=True, ai_model="some-model"))
    s = r.performance_metrics["psi_summary"]
    assert len(s["lines"]) == 5 and s["by"] == "automatic summary"
    assert r.performance_metrics["scan_settings"]["ai_model"] == "some-model"
    from database import store
    assert store.get_report(r.scan_id).performance_metrics["psi_summary"]["lines"] == s["lines"]   # persisted
