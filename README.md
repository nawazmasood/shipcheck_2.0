# 🚢 ShipCheck — Test. Understand. Fix. Ship.

AI-powered website launch-readiness auditor (hackathon MVP built from PRD v2.0).
Scans one page on mobile + desktop, scores it deterministically, explains problems (English/Urdu) and writes copy-ready fix prompts for Cursor / Claude Code. Re-scan to see resolved / persisting / regressed issues.

## Setup (once)
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-local.txt
python -m playwright install chromium
cp .env.example .env
# Optional local AI (app works without it, using deterministic fallbacks):
ollama pull llama3.2:3b && ollama pull nomic-embed-text
```

Node.js is **not** needed. Performance is measured only by the Google PageSpeed Insights API, which can test **public URLs only** (not localhost).

## Run the demo
```bash
# terminal 1: defective demo site
python demo/serve.py                                    # http://localhost:8000
# terminal 2: ShipCheck (localhost is blocked unless you opt in for the demo)
SHIPCHECK_ALLOW_PRIVATE=1 streamlit run app.py          # PowerShell: $env:SHIPCHECK_ALLOW_PRIVATE=1
```
1. Scan `http://localhost:8000` → low score, 20+ issues (the Performance area shows "not tested" because Google cannot reach localhost; deploy `demo/sample_website/broken` to a public static host to see performance results).
2. Open `http://localhost:8000/__fix` (switches the demo to the repaired site).
3. Scan the same URL again → **Retest comparison** tab shows resolved issues and the score change.

Run tests: `python -m pytest -q`

## How it maps to the PRD
| Area | Where |
|---|---|
| SSRF-safe URL validation (FR-01) | `engine/url_validator.py`, `engine/http_utils.py` |
| Playwright mobile/desktop, overflow, console errors, screenshots (FR-02) | `engine/browser_audit.py` |
| Links & images (FR-03) | `engine/link_audit.py` |
| Performance via Google PageSpeed Insights (FR-04) / axe-core (FR-05) | `engine/pagespeed_audit.py`, `engine/accessibility_audit.py` (axe is vendored in `vendor/`) |
| Passive security + masked credential scan (FR-06) | `engine/security_audit.py` |
| SEO / HTML + content (FR-07/08) | `engine/seo_audit.py`, `engine/html_audit.py` |
| Normalise + deterministic score (FR-09/10) | `scoring/` |
| RAG (ChromaDB, keyword fallback) (FR-12) | `rag/` |
| AI explanations, fix prompts, retest analyst (FR-11/13/16) | `ai/` |
| SQLite (FR-15) | `database/` |
| Streamlit UI (FR-14) | `app.py`, `frontend/` |

## Using the app
- **Sidebar history:** every scan is listed (Today / Yesterday / Previous 7 days / Older); click one to reopen it, or use **New scan**.
- **Report tabs:** Issues (score pies per area), Screenshots, Performance Metrics (Google PageSpeed Insights with a 5-line summary, category gauges and a metric table), Test coverage.
- **Download PDF:** button at the top of every report (English text; Urdu explanations stay in the app).
- **AI model:** with a `GROQ_API_KEY`, pick any Groq chat model on the scan form (the list is fetched live) or type a custom model id.
- **Dark/Light mode:** toggle at the top of the sidebar; the choice is kept in the URL (`?theme=dark`) so it survives a reload.
- **Back to top:** a round arrow button sits in the bottom-left corner (it hides while you are at the top of the page).
- Dates are shown in `SHIPCHECK_TIMEZONE` (default Asia/Karachi); stored timestamps stay in UTC.

## Optional hosted services
Set via `.env` locally or Streamlit secrets in the cloud (see `.env.example`, `DEPLOY.md`):
`GROQ_API_KEY` (hosted LLM), `PAGESPEED_API_KEY` (Google PageSpeed Insights, the performance engine; strongly recommended), `SUPABASE_URL` + `SUPABASE_KEY` (persistent reports; run `database/supabase_schema.sql` once).

## Design notes / deviations from the PRD
- **Failed engines:** a category with no completed engine is "not tested" (excluded from the overall score, coverage % shown); a category with a failed engine is capped at 89.
- **AI never changes scores.** Credential findings go to the LLM with no evidence values; secrets are masked at detection.
- **AI is optional** (Groq or Ollama). If neither is available, explanations use deterministic fallbacks and RAG uses keyword retrieval. Only the top `MAX_AI_ISSUES` (default 6) issues get an LLM explanation to keep scans fast. The Urdu fallback translates "why it matters"; the description and fix stay in English unless Ollama is running.
- **axe-core** runs through Python Playwright using `axe.min.js` from `node_modules`, instead of a separate Node script.
- The frontend is split into a few modules (`home`, `progress`, `dashboard`, `issue_cards`, `comparison`).

## Before deploying publicly
Keep `SHIPCHECK_ALLOW_PRIVATE=0`, run the scanner in an isolated container with network egress restrictions (app-level DNS checks cannot fully stop DNS rebinding), and add rate limits.
