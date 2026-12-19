"""Complete PDF export of a ScanReport (reportlab; Latin text only - Urdu explanations stay in the app)."""
from __future__ import annotations

import html
import io
import re
from typing import List, Optional

import httpx
from reportlab.graphics.charts.piecharts import Pie
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

from ai.issue_interpreter import WHY
from ai.psi_summarizer import deterministic_summary
from frontend.format import fmt_dt, short_url
from models.enums import CATEGORY_LABELS, SEVERITY_ORDER, Severity
from models.schemas import ScanReport
from scoring import psi_metrics as pm

SEV_COLOR = {Severity.CRITICAL: "#7c3aed", Severity.HIGH: "#dc2626", Severity.MEDIUM: "#ea580c",
             Severity.LOW: "#ca8a04", Severity.INFO: "#2563eb"}
GOOD, AMBER, RED, GREY = colors.HexColor("#0cce6b"), colors.HexColor("#ffa400"), colors.HexColor("#ff4e42"), colors.HexColor("#d1d5db")
LOST = colors.HexColor("#fca5a5")


def _clean(text: Optional[str]) -> str:
    """Escape for reportlab paragraphs and drop characters the built-in fonts cannot draw."""
    t = re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(text or ""))
    t = t.encode("cp1252", "replace").decode("cp1252")
    return html.escape(t)


def _styles():
    ss = getSampleStyleSheet()
    wrap = dict(wordWrap="CJK")
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], fontSize=22, spaceAfter=4, alignment=0),
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontSize=15, spaceBefore=12, spaceAfter=6, textColor=colors.HexColor("#1e3a8a")),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11.5, spaceBefore=8, spaceAfter=3, **wrap),
        "body": ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12, **wrap),
        "big": ParagraphStyle("big", parent=ss["BodyText"], fontSize=9, leading=26, **wrap),
        "small": ParagraphStyle("s", parent=ss["BodyText"], fontSize=7.8, leading=10, textColor=colors.HexColor("#4b5563"), **wrap),
        "cell": ParagraphStyle("c", parent=ss["BodyText"], fontSize=8.2, leading=10.5, **wrap),
        "mono": ParagraphStyle("m", parent=ss["Code"], fontName="Courier", fontSize=6.8, leading=8.4, backColor=colors.HexColor("#f3f4f6"),
                               borderPadding=4, spaceBefore=6, **wrap),
    }


def _pie(earned: float, total: float, label: str, tested: bool = True) -> Drawing:
    d = Drawing(96, 104)
    pie = Pie()
    pie.x, pie.y, pie.width, pie.height = 10, 22, 76, 76
    if tested:
        pct = earned / total * 100 if total else 0
        pie.data = [max(earned, 0.001), max(total - earned, 0.001)]
        pie.slices[0].fillColor = GOOD if pct >= 90 else AMBER if pct >= 50 else RED
        pie.slices[1].fillColor = LOST
        txt = f"{earned:g}/{total:g}"
    else:
        pie.data = [1]
        pie.slices[0].fillColor = GREY
        txt = "n/a"
    pie.slices.strokeWidth = 0.5
    pie.slices.strokeColor = colors.white
    pie.sideLabels = 0
    d.add(pie)
    d.add(String(48, 11, txt, textAnchor="middle", fontSize=8.5, fontName="Helvetica-Bold"))
    d.add(String(48, 1, label, textAnchor="middle", fontSize=6.5, fontName="Helvetica"))
    return d


def _image(path: str, width: float) -> Optional[Image]:
    try:
        if path.startswith("http"):
            data = httpx.get(path, timeout=10).content
            src = io.BytesIO(data)
        else:
            src = path
        img = Image(src)
        ratio = img.imageHeight / img.imageWidth
        img.drawWidth, img.drawHeight = width, width * ratio
        return img
    except Exception:
        return None


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.drawString(1.8 * cm, 1.0 * cm, "ShipCheck - Test. Understand. Fix. Ship.  |  Automated results; not a WCAG certification.")
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.0 * cm, f"Page {doc.page}")
    canvas.restoreState()


def _table(data, widths, header=True, extra=None):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e5edff"))]
    t.setStyle(TableStyle(style + (extra or [])))
    return t


def build_pdf(report: ScanReport) -> bytes:
    S = _styles()
    P = lambda text, style="body": Paragraph(text, S[style])  # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.6 * cm, bottomMargin=1.7 * cm,
                            title=f"ShipCheck report - {report.target_url}", author="ShipCheck")
    W = A4[0] - 3.6 * cm
    el: List = []

    # --- 1. header + summary ---------------------------------------------------------
    el += [P("ShipCheck Report", "title"), P(f"<b>{_clean(report.target_url)}</b>"),
           P(f"Scanned on {_clean(fmt_dt(report.created_at))} &nbsp;|&nbsp; Scan ID {_clean(report.scan_id)} &nbsp;|&nbsp; Status: {_clean(report.scan_status)}", "small"),
           Spacer(1, 8)]
    score = "n/a" if report.overall_score is None else f"{report.overall_score:g}/100"
    counts = {s: sum(1 for i in report.issues if i.severity == s) for s in SEVERITY_ORDER}
    el.append(_table([[[P(f"<font size=20><b>{score}</b></font>", "big"), P("Readiness score", "small")],
                       [P(f"<font size=15><b>{_clean(report.verdict)}</b></font>", "big"), P("Verdict", "small")],
                       [P(f"<font size=15><b>{report.tested_weight_percent:g}%</b></font>", "big"), P("of scoring weight tested", "small")],
                       [P(f"<font size=15><b>{len(report.issues)}</b></font>", "big"), P("issues found", "small")]]],
                     [W * 0.28, W * 0.26, W * 0.26, W * 0.20], header=False))
    crit = [i for i in report.issues if i.severity == Severity.CRITICAL]
    if crit:
        el += [Spacer(1, 6), P(f"<font color='#7c3aed'><b>{len(crit)} critical issue(s):</b></font> " + _clean("; ".join(i.title for i in crit)))]
    if report.scan_status != "completed":
        el += [Spacer(1, 4), P("<b>Partial report:</b> some engines failed, so untested areas are not scored (see Test coverage).")]
    sev_row = [[s.value.title() for s in SEVERITY_ORDER], [str(counts[s]) for s in SEVERITY_ORDER]]
    el += [Spacer(1, 6), _table(sev_row, [W / 5] * 5, extra=[("ALIGN", (0, 0), (-1, -1), "CENTER")])]

    # --- 2. score breakdown ----------------------------------------------------------
    el.append(P("Score breakdown", "h1"))
    pies = [[_pie(report.overall_score or 0, 100, "Overall", report.overall_score is not None)] +
            [_pie((cs.score or 0) / 100 * cs.weight, cs.weight, CATEGORY_LABELS[cs.category], cs.score is not None) for cs in report.category_scores]]
    el.append(Table(pies, colWidths=[W / 6] * 6))
    rows = [["Area", "Score", "Points", "Coverage", "Issues"]]
    for cs in report.category_scores:
        pts = "n/a" if cs.score is None else f"{cs.score / 100 * cs.weight:g} / {cs.weight:g}"
        rows.append([CATEGORY_LABELS[cs.category], "n/a" if cs.score is None else f"{cs.score:g}/100", pts,
                     cs.coverage_status.replace("_", " "), str(cs.issues_count)])
    el += [Spacer(1, 4), _table(rows, [W * 0.3, W * 0.17, W * 0.17, W * 0.2, W * 0.16]),
           P("Each of the five areas is worth 20 points. Deductions: critical 10, high 5, medium 2, low 0.5. "
             "Areas that could not be tested are excluded from the overall score.", "small")]

    # --- 3. performance --------------------------------------------------------------
    m = report.performance_metrics
    el.append(P("Performance - Google PageSpeed Insights", "h1"))
    if m.get("lh_performance_score") is None and not any(m.get(x["key"]) is not None for x in pm.METRICS):
        el.append(P("No performance data was collected for this scan."))
    else:
        summ = m.get("psi_summary") or {"lines": deterministic_summary(m), "by": "automatic summary", "language": "en"}
        el.append(P(f"Data source: {_clean(m.get('performance_source', 'PageSpeed Insights'))}. Summary written by: {_clean(summ.get('by'))}.", "small"))
        if summ.get("language", "en") == "en":
            for n, line in enumerate(summ["lines"][:5], 1):
                el.append(P(f"{n}. {_clean(line)}"))
        else:
            for n, line in enumerate(deterministic_summary(m), 1):
                el.append(P(f"{n}. {_clean(line)}"))
        el.append(Spacer(1, 6))
        crow = [["PageSpeed category", "Score", "Rating", "Meaning"]]
        cex = []
        for n, c in enumerate(pm.category_rows(m), 1):
            crow.append([c["label"], "n/a" if c["value"] is None else str(c["value"]), pm.RATING_LABEL.get(c["rating"], "n/a"), P(_clean(c["measures"] + " " + c["result_meaning"]), "cell")])
            if c["rating"]:
                cex.append(("TEXTCOLOR", (2, n), (2, n), colors.HexColor(pm.RATING_COLOR[c["rating"]])))
        el.append(_table(crow, [W * 0.24, W * 0.1, W * 0.2, W * 0.46], extra=cex))
        el.append(Spacer(1, 8))
        mrow = [["Metric", "Result", "Rating", "What it measures / what your score means"]]
        mex = []
        for n, r in enumerate(pm.metric_rows(m), 1):
            mrow.append([P(f"<b>{_clean(r['label'])}</b> ({r['short']})", "cell"), r["display"], pm.RATING_LABEL.get(r["rating"], "n/a"),
                         P(_clean(r["measures"]) + "<br/><b>" + _clean(r["result_meaning"]) + "</b>", "cell")])
            if r["rating"]:
                mex.append(("TEXTCOLOR", (2, n), (2, n), colors.HexColor(pm.RATING_COLOR[r["rating"]])))
        el.append(_table(mrow, [W * 0.26, W * 0.12, W * 0.16, W * 0.46], extra=mex))

    # --- 4. screenshots --------------------------------------------------------------
    shots = [(vp, _image(p, 5.6 * cm if vp == "mobile" else 10.2 * cm)) for vp, p in report.screenshots.items()]
    shots = [(vp, img) for vp, img in shots if img is not None]
    if shots:
        el += [PageBreak(), P("Screenshots", "h1")]
        el.append(Table([[img for _, img in shots], [P(f"<b>{vp.title()}</b>", "small") for vp, _ in shots]],
                        colWidths=[5.8 * cm if vp == "mobile" else 10.4 * cm for vp, _ in shots], hAlign="LEFT"))

    # --- 5. issues -------------------------------------------------------------------
    el += [PageBreak(), P(f"Issues ({len(report.issues)})", "h1")]
    if report.language == "ur":
        el.append(P("Urdu explanations are shown in the ShipCheck app; this PDF uses English text.", "small"))
    if not report.issues:
        el.append(P("No issues were found."))
    for i in report.issues:
        ex = i.explanation if (i.explanation and i.explanation.language == "en") else None
        why = ex.why_it_matters if ex else WHY["en"][i.category]
        fix = ex.recommended_fix if ex else i.recommendation
        what = ex.explanation if ex else i.description
        block: List = [Paragraph(f"<font color='{SEV_COLOR[i.severity]}'><b>[{i.severity.value.upper()}]</b></font> {_clean(i.title)}", S["h2"]),
                       P(f"{_clean(i.issue_id)} &nbsp;|&nbsp; {_clean(CATEGORY_LABELS[i.category])} &nbsp;|&nbsp; {_clean(i.rule_id)}", "small"),
                       P(f"<b>What's wrong:</b> {_clean(what)}"), P(f"<b>Why it matters:</b> {_clean(why)}"),
                       P(f"<b>Recommended fix:</b> {_clean(fix)}")]
        for e in i.evidence[:2]:
            bits = [f"{k}: {v}" for k, v in (("selector", e.selector), ("viewport", e.viewport), ("observed", e.observed_value), ("expected", e.expected_value)) if v]
            if bits:
                block.append(P("<b>Evidence:</b> " + _clean(" | ".join(bits)), "small"))
        if i.documentation_sources:
            block.append(P("<b>Guidance sources:</b> " + _clean("; ".join(i.documentation_sources)), "small"))
        el.append(KeepTogether(block))
        if i.fix_prompt:
            el += [Spacer(1, 2), P("<b>Fix prompt for Cursor / Claude Code:</b>", "small"),
                   Paragraph(_clean(i.fix_prompt).replace("\n", "<br/>"), S["mono"])]
        el.append(Spacer(1, 6))

    # --- 6. coverage -----------------------------------------------------------------
    el.append(P("Test coverage", "h1"))
    cov = [["Engine", "Status", "Checks", "Failed", "Error"]] + [[c.engine_name, c.execution_status, str(c.completed_checks), str(c.failed_checks),
                                                                   P(_clean(c.error_message or ""), "cell")] for c in report.coverage]
    el.append(_table(cov, [W * 0.18, W * 0.14, W * 0.1, W * 0.1, W * 0.48]))
    ai = m.get("ai") or {}
    if ai.get("provider"):
        el.append(P(f"AI provider: {_clean(ai['provider'])} ({_clean(ai.get('model'))}); explained by AI: {ai.get('ai_explained', 0)}.", "small"))
    doc.build(el, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
