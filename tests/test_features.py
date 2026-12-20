"""Tests for PSI metric logic, 5-line summary, Groq model selection, date formatting and PDF export."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

import config
from ai import groq_client, llm
from ai.psi_summarizer import deterministic_summary, summarize_pagespeed
from frontend import charts
from frontend.format import fmt_dt, group_scans, short_url
from models.schemas import ScanConfig
from scoring import psi_metrics as pm

M = {"lh_performance_score": 62, "lh_accessibility_score": 91, "lh_best_practices_score": 78, "lh_seo_score": 100,
     "fcp_ms": 2100.0, "lcp_ms": 4300.0, "tbt_ms": 120.0, "cls": 0.31, "speed_index_ms": 3900.0}


def resp(status, data):
    return httpx.Response(status, json=data, request=httpx.Request("POST", "https://x"))


# ---------------- metric ratings ----------------
@pytest.mark.parametrize("key,val,rating", [("lcp_ms", 2500, "good"), ("lcp_ms", 2501, "needs_improvement"), ("lcp_ms", 4001, "poor"),
                                            ("cls", 0.1, "good"), ("cls", 0.26, "poor"), ("tbt_ms", 0, "good"), ("fcp_ms", None, None)])
def test_metric_ratings(key, val, rating):
    assert pm.rate_metric(key, val) == rating


def test_score_ratings_and_formatting():
    assert [pm.rate_score(x) for x in (95, 90, 89, 50, 49, None)] == ["good", "good", "needs_improvement", "needs_improvement", "poor", None]
    assert pm.fmt_value("lcp_ms", 4300) == "4.3 s" and pm.fmt_value("tbt_ms", 120) == "120 ms"
    assert pm.fmt_value("cls", 0.31) == "0.31" and pm.fmt_value("cls", 0) == "0" and pm.fmt_value("cls", None) == "n/a"


def test_metric_rows_have_explanations():
    rows = pm.metric_rows(M)
    assert len(rows) == 5 and all(r["measures"] and r["result_meaning"] for r in rows)
    assert pm.metric_rows({})[0]["result_meaning"] == "Not measured."


def test_charts_render_html():
    t = charts.metrics_table(M)
    assert "Largest Contentful Paint" in t and "Poor" in t and "sc-mark" in t
    d = charts.score_donut(70, 20, "SEO")
    assert "14/20" in d and "<svg" in d
    assert "n/a" in charts.score_donut(None, 20, "SEO")


# ---------------- 5-line summary ----------------
def test_deterministic_summary_is_five_lines_and_handles_missing():
    lines = deterministic_summary(M)
    assert len(lines) == 5 and "Largest Contentful Paint" in lines[4]
    assert len(deterministic_summary({})) == 5
    good = {**M, "lh_performance_score": 99, "lcp_ms": 1000, "fcp_ms": 800, "tbt_ms": 10, "cls": 0, "speed_index_ms": 1200}
    assert "good range" in deterministic_summary(good)[4]


def test_summary_uses_ai_when_valid_else_fallback():
    ok = llm.Provider("groq", lambda s, u: {"lines": ["a", "b", "c", "d", "e"]}, None, "llama-x")
    out = summarize_pagespeed(M, "en", ok)
    assert out["lines"] == list("abcde") and "llama-x" in out["by"]
    bad = llm.Provider("groq", lambda s, u: {"lines": ["only", "two"]})
    assert summarize_pagespeed(M, "en", bad)["by"] == "automatic summary"
    assert len(summarize_pagespeed(M, "en", None)["lines"]) == 5


# ---------------- Groq model selection ----------------
def test_groq_uses_selected_model_and_retries_without_json_mode(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "k")
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(json)
        if "response_format" in json:
            return resp(400, {"error": "json mode unsupported"})
        return resp(200, {"choices": [{"message": {"content": '<think>hmm</think> here: {"a": 1}'}}]})
    monkeypatch.setattr(httpx, "post", fake_post)
    assert groq_client.chat_json("s", "u", model="openai/gpt-oss-20b") == {"a": 1}
    assert [c["model"] for c in calls] == ["openai/gpt-oss-20b"] * 2 and "response_format" not in calls[1]


def test_list_models_filters_non_chat(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "k")
    data = {"data": [{"id": "llama-3.3-70b-versatile"}, {"id": "whisper-large-v3"}, {"id": "meta-llama/llama-guard-4-12b"},
                     {"id": "openai/gpt-oss-20b"}, {"id": "old-model", "active": False}]}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: httpx.Response(200, json=data, request=httpx.Request("GET", "https://x")))
    assert groq_client.list_models() == ["llama-3.3-70b-versatile", "openai/gpt-oss-20b"]
    monkeypatch.setattr(httpx, "get", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert groq_client.list_models() == groq_client.FALLBACK_MODELS


def test_provider_passes_chosen_model(monkeypatch):
    monkeypatch.setattr(config, "GROQ_API_KEY", "k"); monkeypatch.setattr(config, "LLM_PROVIDER", "groq")
    seen = {}
    monkeypatch.setattr(groq_client, "chat_json", lambda s, u, model=None: seen.setdefault("model", model) and {"ok": 1})
    p = llm.get_provider(True, "llama-3.3-70b-versatile")
    assert p.model == "llama-3.3-70b-versatile" and p.chat_json("s", "u") == {"ok": 1} and seen["model"] == "llama-3.3-70b-versatile"
    assert llm.get_provider(True, None).model == config.GROQ_MODEL
    assert ScanConfig(target_url="https://x.com", ai_model="m").ai_model == "m"


# ---------------- dates / history grouping ----------------
def test_date_format_uses_local_timezone():
    assert fmt_dt("2026-12-18T13:15:49+00:00", "Asia/Karachi") == "18 Dec 2026, 6:15 PM"
    assert fmt_dt(datetime(2026, 1, 5, 0, 5, tzinfo=timezone.utc), "UTC") == "5 Jan 2026, 12:05 AM"
    assert fmt_dt("2026-12-18T13:15:49", "UTC") == "18 Dec 2026, 1:15 PM"      # naive treated as UTC


def test_group_scans_like_chat_history():
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    mk = lambda d: {"created_at": (now - timedelta(days=d)).isoformat(), "scan_id": str(d)}
    groups = dict(group_scans([mk(0), mk(1), mk(3), mk(30)], "UTC", now))
    assert list(groups) == ["Today", "Yesterday", "Previous 7 days", "Older"] and groups["Older"][0]["scan_id"] == "30"
    assert group_scans([], "UTC", now) == []


def test_short_url():
    assert short_url("https://www.books.toscrape.com/") == "books.toscrape.com"
    assert short_url("https://example.com/a/very/long/path/that/goes/on", 20).endswith("…")


def test_chart_grid_spaces_cards():
    g = charts.grid([charts.score_donut(80, 20, "A"), charts.score_donut(50, 20, "B")])
    assert g.startswith('<div class="sc-grid">') and g.count('class="sc-card"') == 2
    assert "gap:16px" in charts.CSS and "auto-fit" in charts.CSS and "max-width:100%" in charts.CSS
