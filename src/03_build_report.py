"""Build editorial corporate-finance HTML report and compile PDF via headless Edge."""

from __future__ import annotations

import base64
import html
import json
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT_PATH = ROOT / "data" / "processed" / "metrics_snapshot.json"
SQL_QUESTIONS_PATH = ROOT / "sql" / "02_twelve_questions.sql"
FIGURES_DIR = ROOT / "report" / "figures"
HTML_OUT = ROOT / "report" / "report.html"
PDF_OUT = ROOT / "report" / "Zippto_Night_Owl_Report.pdf"

LIVE_DASHBOARD_URL = "https://zippto-night-owl-analytic.streamlit.app/"

BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def _img_data_uri(filename: str) -> str:
    path = FIGURES_DIR / filename
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def _parse_sql_questions(sql_text: str) -> dict[str, str]:
    pattern = re.compile(r"^--\s*(Q\d+)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    queries: dict[str, str] = {}
    for idx, match in enumerate(matches):
        key = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        query = sql_text[start:end].strip()
        if query:
            queries[key] = query
    return queries


def _fmt_inr_short(val: float) -> str:
    sign = "−" if val < 0 else ""
    a = abs(val)
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.2f} L"
    return f"{sign}₹{a:,.0f}"


def _fmt_signed_inr(val: float, decimals: int = 2) -> str:
    sign = "+" if val >= 0 else "−"
    return f"{sign}₹{abs(val):,.{decimals}f}"


def _fmt_pval(p: float) -> str:
    return f"{p:.2e}" if p < 1e-4 else f"{p:.3f}"


def _format_q12_answers(q12: dict[str, list[dict[str, Any]]]) -> list[tuple[str, str, str]]:
    """Return list of (qid, question_text, formatted_answer) dynamically from snapshot."""
    q2_str = " &nbsp;|&nbsp; ".join(
        f"#{r['gmv_rank']} {r['city']}: {_fmt_inr_short(r['net_gmv'])}"
        for r in q12["Q2"]
    )
    q4_map = {r["daypart"]: r["avg_order_value_gmv"] for r in q12["Q4"]}
    q5_map = {r["daypart"]: r["on_time_pct"] for r in q12["Q5"]}
    q6_map = {r["daypart"]: r["cm_per_order"] for r in q12["Q6"]}
    q7_worst = q12["Q7"][0]
    q8 = q12["Q8"][0]
    q9_map = {r["daypart"]: r["refund_rate_pct"] for r in q12["Q9"]}
    q12_map = {r["experiment_group"]: r for r in q12["Q12"]}
    lift = q12_map["free_delivery"]["lift_pct"]

    return [
        ("Q1", "How many delivered orders are there after cleaning (all 16 weeks)?",
         f"<strong>{q12['Q1'][0]['delivered_orders_all_16_weeks']:,}</strong> cleaned delivered orders."),
        ("Q2", "What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.",
         q2_str),
        ("Q3", "What share of orders since launch are night orders (%)?",
         f"<strong>{q12['Q3'][0]['night_order_share_pct']:.2f}%</strong> ({q12['Q3'][0]['night_orders_since_launch']:,} of {q12['Q3'][0]['total_orders_since_launch']:,} orders)."),
        ("Q4", "What is the average order value (GMV) of night and day orders since launch?",
         f"Night: <strong>₹{q4_map['night']:,.2f}</strong> &middot; Day: <strong>₹{q4_map['day']:,.2f}</strong>."),
        ("Q5", "What is the on-time % (delivered within promised minutes) for night and day?",
         f"Night: <strong>{q5_map['night']:.2f}%</strong> &middot; Day: <strong>{q5_map['day']:.2f}%</strong>."),
        ("Q6", "What is the contribution margin per order for night and day (incl. empty store-nights)?",
         f"Night: <strong class='neg'>{_fmt_signed_inr(q6_map['night'])}</strong> &middot; Day: <strong class='pos'>{_fmt_signed_inr(q6_map['day'])}</strong>."),
        ("Q7", "Which city has the most negative contribution margin per night order?",
         f"<strong>{q7_worst['city']}</strong> (<strong class='neg'>{_fmt_signed_inr(q7_worst['cm_per_night_order'])}/order</strong> across {q7_worst['night_orders']:,} orders)."),
        ("Q8", "What is the night repeat rate (customers with 2+ night orders since launch)?",
         f"<strong>{q8['night_repeat_rate_pct']:.2f}%</strong> ({q8['repeat_night_customers']:,} of {q8['night_customers']:,} night buyers)."),
        ("Q9", "What is the refund rate (refunded GMV as % of GMV) for night and day?",
         f"Night: <strong>{q9_map['night']:.2f}%</strong> &middot; Day: <strong>{q9_map['day']:.2f}%</strong>."),
        ("Q10", "How many duplicate order rows did you remove?",
         f"<strong>{q12['Q10'][0]['duplicate_rows_removed']:,}</strong> duplicate rows removed (deduplicated on <code>order_id</code>)."),
        ("Q11", "How many raw rows have timestamps stamped in UTC?",
         f"<strong>{q12['Q11'][0]['utc_raw_rows']:,}</strong> raw <code>legacy_pos</code> UTC rows converted to IST (+330 min)."),
        ("Q12", "Experiment: night orders/assigned user (free delivery vs control) &amp; % lift?",
         f"Free: <strong>{q12_map['free_delivery']['night_orders_per_user']:.4f}</strong> vs Control: <strong>{q12_map['control']['night_orders_per_user']:.4f}</strong> (<strong class='pos'>+{lift:.2f}%</strong> lift)."),
    ]


def build_html(snap: dict[str, Any], queries: dict[str, str]) -> str:
    m1 = snap["m1_audit"]
    q12 = snap["q12_answers"]
    m2 = snap["m2_unit_economics"]
    m4 = snap["m4_experiment"]
    halo = snap["bonus_halo"]
    fc = snap["bonus_forecast"]

    scenarios = {r["city"]: r for r in m2["decision_scenarios"]}
    rec_pnl = (
        scenarios["Bengaluru"]["sim_4store_total_cm_8w"]
        + scenarios["Mumbai"]["sim_4store_total_cm_8w"]
        + scenarios["Gurugram"]["sim_2store_total_cm_8w"]
        + scenarios["Hyderabad"]["sim_2store_total_cm_8w"]
    )
    actual_pnl = m2["portfolio_scenarios"]["actual_total_cm_8w"]
    tier2_loss = scenarios["Gurugram"]["actual_total_cm_8w"] + scenarios["Hyderabad"]["actual_total_cm_8w"]
    tier2_loss_share = (tier2_loss / actual_pnl * 100.0) if actual_pnl != 0 else 0.0
    gur_ops = scenarios["Gurugram"]["actual_orders"] / 224.0
    hyd_ops = scenarios["Hyderabad"]["actual_orders"] / 224.0
    tier2_avg_ops = (gur_ops + hyd_ops) / 2.0

    wk_map = {r["week_num"]: r for r in m4["weekly_novelty"]}
    tests_map = {r["metric"]: r for r in m4["post_launch_tests"]}
    srm = m4["randomisation_checks"]["srm"]
    cb = m4["randomisation_checks"]["city_balance"]
    pre_o = m4["randomisation_checks"]["pre_launch_orders"]
    pre_g = m4["randomisation_checks"]["pre_launch_gmv"]
    rct_halo = halo["causal_rct"]
    did_halo = halo["observational_did"]
    q3_share = q12["Q3"][0]["night_order_share_pct"]
    q5_map = {r["daypart"]: r["on_time_pct"] for r in q12["Q5"]}
    q8_rep = q12["Q8"][0]["night_repeat_rate_pct"]
    q9_map = {r["daypart"]: r["refund_rate_pct"] for r in q12["Q9"]}
    night_cm_order = q12["Q6"][0]["cm_per_order"] if q12["Q6"][0]["daypart"] == "night" else q12["Q6"][1]["cm_per_order"]
    day_cm_order = q12["Q6"][0]["cm_per_order"] if q12["Q6"][0]["daypart"] == "day" else q12["Q6"][1]["cm_per_order"]
    night_var_cm_user = tests_map["Night Var CM / Assigned User"]["diff"]

    fig1 = _img_data_uri("fig1_margin_waterfall.png")
    fig2 = _img_data_uri("fig2_city_breakeven.png")
    fig3 = _img_data_uri("fig3_novelty_decay.png")
    fig4 = _img_data_uri("fig4_demand_forecast.png")

    hb_rows_html = "\n".join(
        f"""
        <tr>
            <td><strong>{html.escape(r['hour_band'])}</strong></td>
            <td class="num">{r['orders']:,}</td>
            <td class="num">₹{r['avg_gmv']:,.2f}</td>
            <td class="num">₹{r['avg_discount']:,.2f}</td>
            <td class="num">₹{r['avg_delivery_fee']:,.2f}</td>
            <td class="num">₹{r['net_revenue']:,.2f}</td>
            <td class="num">₹{r['rider_cost']:,.0f}</td>
            <td class="num">₹{r['packaging_cost']:,.0f}</td>
            <td class="num">₹{r['var_cm']:+.2f}</td>
            <td class="num">₹{r['store_cost_per_order']:,.2f}</td>
            <td class="num {'pos' if r['cm_per_order'] >= 0 else 'neg'}"><strong>{_fmt_signed_inr(r['cm_per_order'])}</strong></td>
        </tr>
        """
        for r in m2["by_hour_band"]
    )

    city_sim_rows_html = "\n".join(
        f"""
        <tr>
            <td><strong>{html.escape(r['city'])}</strong></td>
            <td class="num">{r['actual_orders']:,}</td>
            <td class="num">{r['actual_orders'] / 224.0:.1f}</td>
            <td class="num {'pos' if r['actual_cm_per_order'] >= 0 else 'neg'}">{_fmt_signed_inr(r['actual_cm_per_order'])}</td>
            <td class="num {'pos' if r['actual_total_cm_8w'] >= 0 else 'neg'}">{_fmt_signed_inr(r['actual_total_cm_8w'], 0)}</td>
            <td class="num {'pos' if r['sim_4store_cm_per_order'] >= 0 else 'neg'}"><strong>{_fmt_signed_inr(r['sim_4store_cm_per_order'])}</strong></td>
            <td class="num {'pos' if r['sim_4store_total_cm_8w'] >= 0 else 'neg'}">{_fmt_signed_inr(r['sim_4store_total_cm_8w'], 0)}</td>
            <td class="num {'pos' if r['sim_2store_cm_per_order'] >= 0 else 'neg'}"><strong>{_fmt_signed_inr(r['sim_2store_cm_per_order'])}</strong></td>
            <td class="num {'pos' if r['sim_2store_total_cm_8w'] >= 0 else 'neg'}">{_fmt_signed_inr(r['sim_2store_total_cm_8w'], 0)}</td>
        </tr>
        """
        for r in m2["decision_scenarios"]
    )

    q12_items = _format_q12_answers(q12)
    q12_html = "\n".join(
        f"""
        <div class="q-block">
            <div class="q-head"><strong>{qid}.</strong> {q_text}</div>
            <div class="q-ans">{q_ans}</div>
            <pre class="sql-code">{html.escape(queries.get(qid, ''))}</pre>
        </div>
        """
        for qid, q_text, q_ans in q12_items
    )

    m4_rows_html = []
    for r in m4["post_launch_tests"]:
        name = r["metric"]
        if "Conversion" in name:
            t_str = f"{r['mean_treat'] * 100:.2f}%"
            c_str = f"{r['mean_control'] * 100:.2f}%"
            d_str = f"{r['diff'] * 100:+.2f} pp"
            ci_str = f"[{r['ci_95_low'] * 100:+.2f}, {r['ci_95_high'] * 100:+.2f}] pp"
        elif "AOV" in name or "CM" in name:
            t_str = f"₹{r['mean_treat']:,.2f}"
            c_str = f"₹{r['mean_control']:,.2f}"
            d_str = _fmt_signed_inr(r["diff"])
            ci_str = f"[₹{r['ci_95_low']:+.2f}, ₹{r['ci_95_high']:+.2f}]"
        else:
            t_str = f"{r['mean_treat']:.4f}"
            c_str = f"{r['mean_control']:.4f}"
            d_str = f"{r['diff']:+.4f}"
            ci_str = f"[{r['ci_95_low']:+.4f}, {r['ci_95_high']:+.4f}]"
        lift_cls = "pos" if (r["significant_5pct"] and r["diff"] > 0) else ("neg" if (r["significant_5pct"] and r["diff"] < 0) else "muted")
        m4_rows_html.append(
            f"""
            <tr>
                <td><strong>{html.escape(name)}</strong></td>
                <td class="num">{t_str}</td>
                <td class="num">{c_str}</td>
                <td class="num {lift_cls}">{d_str}</td>
                <td class="num {lift_cls}"><strong>{r['pct_lift']:+.2f}%</strong></td>
                <td class="num small">{ci_str}</td>
                <td class="num small">{_fmt_pval(r['p_value'])}</td>
            </tr>
            """
        )
    m4_table_rows = "\n".join(m4_rows_html)

    wk_rows_html = "\n".join(
        f"""
        <tr>
            <td><strong>Week {int(r['week_num'])}</strong></td>
            <td class="num">{int(r['control_orders']):,}</td>
            <td class="num">{int(r['free_orders']):,}</td>
            <td class="num">{r['control_orders_per_user']:.4f}</td>
            <td class="num">{r['free_orders_per_user']:.4f}</td>
            <td class="num {'pos' if r['lift_pct'] >= 5 else ('neg' if r['lift_pct'] < 0 else 'muted')}"><strong>{r['lift_pct']:+.2f}%</strong></td>
        </tr>
        """
        for r in m4["weekly_novelty"]
    )

    fc_rows_html = "\n".join(
        f"""
        <tr>
            <td><strong>Week {int(r['week_num'])}</strong></td>
            <td class="num"><strong>{r['forecast_orders']:,.1f}</strong></td>
            <td class="num">{r['pi_95_low']:,.1f}</td>
            <td class="num">{r['pi_95_high']:,.1f}</td>
        </tr>
        """
        for r in fc["forecast_weeks_17_20"]
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Zippto Night Owl — Analytics Report &amp; CFO Memo</title>
<style>
  @page {{
    size: A4;
    margin: 15mm 15mm 16mm 15mm;
    @bottom-left {{
      content: "Zippto Night Owl Analytics";
      font-family: 'Inter', 'Segoe UI', sans-serif;
      font-size: 7.5pt;
      color: #64748B;
    }}
    @bottom-right {{
      content: "Page " counter(page) " of " counter(pages);
      font-family: 'Inter', 'Segoe UI', sans-serif;
      font-size: 7.5pt;
      color: #64748B;
    }}
  }}
  * {{
    box-sizing: border-box;
  }}
  body {{
    font-family: 'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #1E293B;
    font-size: 9.2pt;
    line-height: 1.48;
    margin: 0;
    padding: 0;
    background: #FFFFFF;
  }}
  .page-break {{
    page-break-after: always;
    break-after: page;
  }}
  .avoid-break {{
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  a {{
    color: #1E3A5F;
    text-decoration: none;
  }}
  a:hover {{
    text-decoration: underline;
  }}

  /* Page 1: Editorial Memo Header */
  .memo-header {{
    border-bottom: 2px solid #0F172A;
    padding-bottom: 10px;
    margin-bottom: 14px;
  }}
  .memo-eyebrow {{
    font-size: 8pt;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: #475569;
    font-weight: 600;
    margin-bottom: 4px;
  }}
  .memo-title {{
    font-size: 19pt;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.02em;
    margin: 0;
    line-height: 1.2;
  }}
  .memo-meta {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 5px 22px;
    border-bottom: 1px solid #CBD5E1;
    padding: 2px 0 11px 0;
    font-size: 8.6pt;
    color: #334155;
    margin-bottom: 14px;
  }}
  .memo-meta strong {{
    color: #0F172A;
    font-weight: 600;
    display: inline-block;
    width: 64px;
  }}
  .memo-link-row {{
    grid-column: 1 / -1;
    font-size: 8.4pt;
    color: #475569;
    margin-top: 2px;
  }}

  .decision-callout {{
    background: #F8FAFC;
    border-left: 3.5px solid #1E3A5F;
    padding: 12px 16px;
    margin-bottom: 15px;
  }}
  .decision-label {{
    font-size: 7.5pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #1E3A5F;
    margin-bottom: 4px;
  }}
  .decision-body {{
    font-size: 10.6pt;
    font-weight: 600;
    color: #0F172A;
    margin: 0;
    line-height: 1.4;
  }}

  .kpi-strip {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 10px;
    margin-bottom: 16px;
  }}
  .kpi-cell {{
    border: 1px solid #CBD5E1;
    padding: 9px 11px;
    background: #FFFFFF;
    text-align: left;
  }}
  .kpi-label {{
    font-size: 7pt;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: #64748B;
    font-weight: 600;
    margin-bottom: 3px;
  }}
  .kpi-value {{
    font-size: 13.5pt;
    font-weight: 700;
    color: #0F172A;
    font-variant-numeric: tabular-nums;
    line-height: 1.15;
  }}
  .kpi-sub {{
    font-size: 7.3pt;
    color: #475569;
    margin-top: 2px;
  }}

  .memo-section-title {{
    font-size: 10pt;
    font-weight: 700;
    color: #1E3A5F;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 3px;
    margin: 12px 0 8px 0;
  }}
  .pillar {{
    margin-bottom: 9px;
    padding-left: 2px;
  }}
  .pillar-head {{
    font-size: 9.2pt;
    font-weight: 700;
    color: #0F172A;
    margin-bottom: 2px;
  }}
  .pillar p {{
    margin: 0;
    font-size: 8.8pt;
    color: #334155;
  }}
  .risk-list {{
    margin: 4px 0 0 0;
    padding-left: 16px;
    font-size: 8.6pt;
    color: #334155;
  }}
  .risk-list li {{
    margin-bottom: 5px;
  }}
  .memo-footnote {{
    margin-top: 14px;
    padding-top: 8px;
    border-top: 1px solid #E2E8F0;
    font-size: 8pt;
    color: #475569;
  }}

  /* Body Sections */
  h2.sec-title {{
    font-size: 13pt;
    font-weight: 700;
    color: #0F172A;
    border-bottom: 1.5px solid #1E3A5F;
    padding-bottom: 4px;
    margin: 16px 0 9px 0;
    page-break-after: avoid;
  }}
  h3.sub-title {{
    font-size: 9.6pt;
    font-weight: 700;
    color: #1E3A5F;
    margin: 11px 0 4px 0;
    page-break-after: avoid;
  }}
  p {{
    margin: 0 0 7px 0;
  }}

  /* Editorial Tables: horizontal rules only, subtle tint header, tabular-nums */
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 8pt;
    margin: 6px 0 11px 0;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  thead th {{
    background: #F8FAFC;
    color: #0F172A;
    font-weight: 700;
    text-align: left;
    padding: 6px 7px;
    border-top: 1.5px solid #1E3A5F;
    border-bottom: 1px solid #94A3B8;
  }}
  th.num, td.num {{
    text-align: right;
    font-variant-numeric: tabular-nums;
  }}
  tbody td {{
    padding: 5px 7px;
    border-bottom: 1px solid #E2E8F0;
    vertical-align: top;
    color: #1E293B;
  }}
  tbody tr:last-child td {{
    border-bottom: 1px solid #94A3B8;
  }}
  .pos {{ color: #047857; }}
  .neg {{ color: #B91C1C; }}
  .muted {{ color: #64748B; }}
  .small {{ font-size: 7.4pt; }}

  .note-box {{
    background: #F8FAFC;
    border-left: 3px solid #1E3A5F;
    padding: 8px 12px;
    font-size: 8.3pt;
    color: #334155;
    margin: 7px 0 11px 0;
    break-inside: avoid;
  }}

  .fig-card {{
    border: 1px solid #E2E8F0;
    padding: 8px 10px;
    margin: 9px 0 12px 0;
    background: #FFFFFF;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .fig-card img {{
    width: 100%;
    max-width: 100%;
    height: auto;
    display: block;
  }}
  .fig-cap {{
    font-size: 7.7pt;
    color: #475569;
    margin-top: 5px;
    line-height: 1.35;
  }}

  /* M3 SQL Blocks */
  .q-block {{
    border-top: 1px solid #CBD5E1;
    padding: 7px 0 6px 0;
    margin-bottom: 4px;
    break-inside: avoid;
    page-break-inside: avoid;
  }}
  .q-head {{
    font-size: 8.4pt;
    color: #0F172A;
    margin-bottom: 2px;
  }}
  .q-ans {{
    font-size: 8.3pt;
    color: #1E293B;
    margin-bottom: 4px;
  }}
  pre.sql-code {{
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    padding: 5px 8px;
    margin: 0;
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 7pt;
    line-height: 1.32;
    color: #334155;
    white-space: pre-wrap;
    word-break: break-word;
  }}

  .audit-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    margin: 6px 0 10px 0;
  }}
  .audit-item {{
    border: 1px solid #CBD5E1;
    border-top: 2px solid #047857;
    padding: 7px 10px;
    font-size: 8pt;
    color: #1E293B;
  }}
  .audit-item strong {{
    color: #0F172A;
  }}
  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 14px;
    margin-bottom: 4px;
  }}
  .m7-list {{
    margin: 4px 0 8px 0;
    padding-left: 18px;
    font-size: 8.6pt;
    color: #1E293B;
  }}
  .m7-list li {{
    margin-bottom: 4px;
  }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
    font-size: 7.7pt;
    color: #1E3A5F;
    background: #F1F5F9;
    padding: 0 3px;
  }}
</style>
</head>
<body>

<!-- ==================== PAGE 1: STANDALONE 1-PAGE CFO MEMO ==================== -->
<div class="page-break">
  <div class="memo-header">
    <div class="memo-eyebrow">Memorandum &middot; Zippto Analytics</div>
    <h1 class="memo-title">Night Owl (00:00&ndash;04:00 IST) Turnaround Decision</h1>
  </div>

  <div class="memo-meta">
    <span><strong>TO:</strong> Chief Financial Officer, Zippto</span>
    <span><strong>DATE:</strong> 25 December 2026</span>
    <span><strong>FROM:</strong> Data Analytics</span>
    <span><strong>SUBJECT:</strong> Night Owl Unit Economics &amp; Free-Delivery Decision</span>
    <span class="memo-link-row"><strong>Dashboard:</strong> <a href="{LIVE_DASHBOARD_URL}">{LIVE_DASHBOARD_URL}</a></span>
  </div>

  <div class="decision-callout">
    <div class="decision-label">Executive Recommendation</div>
    <p class="decision-body">
      Keep midnight delivery running, end the ₹25 free-delivery waiver immediately, and consolidate Gurugram &amp;
      Hyderabad from 4 night stores to 2 (retaining 4 each in Bengaluru and Mumbai). On an 8-week basis, this shifts
      Night Owl P&amp;L from <span class="neg">{_fmt_inr_short(actual_pnl)}</span> to
      <span class="pos">~{_fmt_inr_short(rec_pnl)} profit</span> (+{_fmt_inr_short(rec_pnl - actual_pnl)} swing).
    </p>
  </div>

  <div class="kpi-strip">
    <div class="kpi-cell">
      <div class="kpi-label">Night Order Share</div>
      <div class="kpi-value">{q3_share:.2f}%</div>
      <div class="kpi-sub">{m1['night_orders_since_launch']:,} of {m1['since_launch_delivered_rows']:,} orders</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-label">Night CM / Order</div>
      <div class="kpi-value neg">{_fmt_signed_inr(night_cm_order)}</div>
      <div class="kpi-sub">vs {_fmt_signed_inr(day_cm_order)} daytime</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-label">Week 16 Lift</div>
      <div class="kpi-value neg">{wk_map[16]['lift_pct']:+.2f}%</div>
      <div class="kpi-sub">from {wk_map[9]['lift_pct']:+.2f}% in Week 9</div>
    </div>
    <div class="kpi-cell">
      <div class="kpi-label">Repeat / On-Time</div>
      <div class="kpi-value pos">{q8_rep:.1f}% / {q5_map['night']:.1f}%</div>
      <div class="kpi-sub">vs {q5_map['day']:.1f}% day on-time</div>
    </div>
  </div>

  <div class="memo-section-title">Supporting Evidence</div>

  <div class="pillar">
    <div class="pillar-head">1. Free delivery destroys variable margin and its volume lift has disappeared</div>
    <p>
      In the 42,000-user randomised experiment (SRM <em>p</em> = {srm['p_value']:.3f}), the free-delivery order lift declined
      from <strong>{wk_map[9]['lift_pct']:+.2f}% in Week 9</strong> to <strong>{wk_map[16]['lift_pct']:+.2f}% by Week 16</strong>.
      Over 8 weeks, waiving ₹25 per order reduced night variable margin by
      <strong class="neg">₹{night_var_cm_user:+.2f} per assigned user</strong>
      (<em>p</em> = {_fmt_pval(tests_map['Night Var CM / Assigned User']['p_value'])}), costing roughly ₹44k/week for no incremental orders at steady state.
    </p>
  </div>

  <div class="pillar">
    <div class="pillar-head">2. Metro stores work at ₹25 fee; Gurugram and Hyderabad drive {abs(tier2_loss_share):.0f}% of losses</div>
    <p>
      Restoring the ₹25 night fee across all customers turns <strong>Bengaluru profitable ({_fmt_signed_inr(scenarios['Bengaluru']['sim_4store_cm_per_order'])}/order)</strong>
      and brings <strong>Mumbai close to breakeven ({_fmt_signed_inr(scenarios['Mumbai']['sim_4store_cm_per_order'])}/order)</strong>.
      Gurugram ({gur_ops:.1f} orders/store-night) and Hyderabad ({hyd_ops:.1f} orders/store-night) average just
      <strong>{tier2_avg_ops:.1f} orders/store-night</strong> versus <strong>37.1 needed to break even</strong> at ₹25 fee, accounting for
      <strong>{abs(tier2_loss_share):.0f}%</strong> ({_fmt_inr_short(tier2_loss)}) of total night losses.
    </p>
  </div>

  <div class="pillar">
    <div class="pillar-head">3. There is no daytime halo, but night customer retention is strong</div>
    <p>
      Free night delivery produced no statistically significant daytime ordering lift:
      RCT estimate <strong>{rct_halo['pct_lift']:+.2f}%</strong> (<em>p</em> = {rct_halo['p_value']:.3f}) and observational Diff-in-Diff
      <strong>Δ = {did_halo['did_delta']:+.3f}</strong> (<em>p</em> = {did_halo['p_value']:.3f}).
      Nevertheless, discontinuing night delivery entirely would forfeit sticky demand: <strong>{q8_rep:.1f}%</strong> repeat rate
      and <strong>{q5_map['night']:.1f}%</strong> on-time delivery (compared with <strong>{q5_map['day']:.1f}%</strong> during the day).
    </p>
  </div>

  <div class="memo-section-title">Key Risks &amp; Mitigations</div>
  <ul class="risk-list">
    <li><strong>SLA pressure on wider 2-store delivery radii:</strong> Pilot consolidation in <strong>Hyderabad for 2 weeks</strong> before expanding to Gurugram; hold rollback guardrails of <strong>on-time % &ge; 75%</strong> and <strong>refund rate &le; 3.0%</strong>.</li>
    <li><strong>Churn from removing the fee waiver:</strong> Replace the blanket ₹25 waiver with a <strong>₹599+ free-delivery threshold</strong> to protect higher-AOV baskets without subsidising small orders.</li>
    <li><strong>Elevated night refund rate:</strong> Night refunds average <strong>{q9_map['night']:.2f}%</strong> versus <strong>{q9_map['day']:.2f}%</strong> daytime; review overnight picking accuracy and stockout replenishment alongside the pilot.</li>
  </ul>

  <div class="memo-footnote">
    <strong>Scope &amp; Data Basis:</strong> Findings cover <strong>{m1['final_cleaned_delivered_rows']:,}</strong> cleaned delivered orders
    (from {m1['raw_rows']:,} raw records; 16 weeks starting 3 August 2026), including {m1['duplicate_rows_removed']:,} duplicates removed,
    {m1['utc_raw_rows']:,} UTC&rarr;IST timestamp conversions, {m1['refunds_linked']:,}/{m1['unique_refunds']:,} refunds linked,
    and {m1['store_nights_count']:,} explicit night store-nights (₹2,300/store-night).
  </div>
</div>

<!-- ==================== SECTION M1: DATA QUALITY AUDIT ==================== -->
<h2 class="sec-title">M1. Data Quality Audit &amp; Cleaning Order</h2>

<table>
  <thead>
    <tr>
      <th>Data Quality Issue</th>
      <th class="num">Raw / Before</th>
      <th>Resolution (DuckDB SQL)</th>
      <th class="num">After / Impact</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>Mixed UTC &amp; IST Timestamps</strong></td>
      <td class="num">{m1['utc_raw_rows']:,} UTC rows</td>
      <td><code>legacy_pos</code> UTC timestamps converted via <code>+ INTERVAL 330 MINUTE</code>; <code>app</code> already naive IST</td>
      <td class="num">100% IST ({m1['raw_rows']:,})</td>
    </tr>
    <tr>
      <td><strong>Inconsistent City Spellings</strong></td>
      <td class="num">{m1['raw_city_variants']} raw variants</td>
      <td>Trim, lowercase, map all variants to <code>Bengaluru, Mumbai, Gurugram, Hyderabad</code></td>
      <td class="num">{m1['city_spelling_fixes']:,} fixes &middot; 0 mismatches</td>
    </tr>
    <tr>
      <td><strong>Exact &amp; Cross-System Duplicates</strong></td>
      <td class="num">{m1['duplicate_rows_removed']:,} extra rows</td>
      <td>Deduplicated on <code>order_id</code> (<code>ROW_NUMBER()</code>) <em>after</em> timestamp and city standardisation</td>
      <td class="num">{m1['exact_full_row_duplicates_removed']:,} exact + {m1['cross_system_duplicates_removed']:,} cross-sys</td>
    </tr>
    <tr>
      <td><strong>Internal QA / Test Orders</strong></td>
      <td class="num">{m1['test_orders_removed']:,} deduped</td>
      <td>Excluded <code>is_test = TRUE</code> (<code>C_TEST_QA</code> / <code>T</code>-prefixed orders)</td>
      <td class="num">{m1['test_delivered_removed']:,} del / {m1['test_cancelled_removed']:,} can</td>
    </tr>
    <tr>
      <td><strong>Separate <code>-R</code> Refund Rows</strong></td>
      <td class="num">{m1['unique_refunds']:,} unique</td>
      <td>Stripped <code>-R</code>, summed negative <code>gmv</code> per parent <code>order_id</code>, LEFT JOINed <em>before</em> date/hour filters</td>
      <td class="num">{m1['refunds_linked']:,} / {m1['unique_refunds']:,} linked</td>
    </tr>
    <tr>
      <td><strong>Cancelled Orders &amp; Store-Nights</strong></td>
      <td class="num">{m1['cancelled_excluded']:,} cancelled</td>
      <td>Filtered to <code>status = 'DELIVERED'</code>; cross-joined 16 night stores &times; 56 nights = {m1['store_nights_count']:,} grid</td>
      <td class="num"><strong>{m1['final_cleaned_delivered_rows']:,}</strong> delivered</td>
    </tr>
  </tbody>
</table>

<div class="note-box">
  <strong>Why Cleaning Order Matters:</strong> Running full-row <code>drop_duplicates()</code> before standardising timestamps and city casing
  catches only <strong>{m1['exact_full_row_duplicates_removed']:,}</strong> exact duplicates and misses <strong>{m1['cross_system_duplicates_removed']:,}</strong>
  cross-system duplicates. Filtering <code>REFUNDED</code> rows by their own timestamps misclassifies night/day and launch-boundary refunds.
  Enforcing <em>Standardise &rarr; Deduplicate on <code>order_id</code> &rarr; Link Refunds &rarr; Filter Windows</em> avoids both errors.
</div>

<!-- ==================== SECTION M2: UNIT ECONOMICS ==================== -->
<h2 class="sec-title">M2. Unit Economics Build-Up &amp; Scenario Analysis</h2>

<p class="small" style="color:#475569;">
  <strong>Formula (since launch, W9&ndash;W16):</strong>
  <code>Net Revenue = 22% &times; (GMV &minus; Discount) + Delivery Fee</code> &middot;
  <code>Variable CM = Net Revenue &minus; Rider Cost &minus; ₹7 Packaging</code> &middot;
  <code>Fixed Night Store Cost = ₹2,300 &times; 896 store-nights = ₹20,60,800</code>.
</p>

<table>
  <thead>
    <tr>
      <th>Hour Band</th>
      <th class="num">Orders</th>
      <th class="num">Avg GMV</th>
      <th class="num">Disc.</th>
      <th class="num">Del. Fee</th>
      <th class="num">Net Rev</th>
      <th class="num">Rider</th>
      <th class="num">Pack.</th>
      <th class="num">Var CM</th>
      <th class="num">Fixed/Ord</th>
      <th class="num">Net CM/Ord</th>
    </tr>
  </thead>
  <tbody>
    {hb_rows_html}
  </tbody>
</table>

<div class="fig-card">
  <img src="{fig1}" alt="Night vs Day Unit Economics Waterfall">
  <div class="fig-cap">Figure 1. Per-order contribution margin waterfall comparing Night (00&ndash;04 IST) and Day (04&ndash;23 IST). Fixed night store cost (₹70.23/order) pushes variable CM (+₹48.71) to −₹21.52 net.</div>
</div>

<h3 class="sub-title">Night Economics by City &amp; Fee/Consolidation Scenarios (8-Week Basis)</h3>
<table>
  <thead>
    <tr>
      <th>City</th>
      <th class="num">Orders</th>
      <th class="num">Ord/Night</th>
      <th class="num">Actual CM/Ord</th>
      <th class="num">Actual 8-Wk</th>
      <th class="num">₹25 Fee 4-St</th>
      <th class="num">4-St 8-Wk</th>
      <th class="num">₹25 Fee 2-St</th>
      <th class="num">2-St 8-Wk</th>
    </tr>
  </thead>
  <tbody>
    {city_sim_rows_html}
  </tbody>
</table>
<p class="small" style="color:#64748B;margin-top:-6px;">
  Simulated ₹25-fee scenarios scale Control-group night volume globally to 100% of assigned users (<code>42,000 / 20,902 = 2.0094&times;</code>);
  2-store consolidation assumes a conservative 15% volume retention loss.
</p>

<div class="fig-card">
  <img src="{fig2}" alt="City Night CM per Order Scenarios">
  <div class="fig-cap">Figure 2. Night CM per order by city under Actual Blended pricing, restored ₹25 fee (4 stores), and consolidated ₹25 fee (2 stores, −15% volume).</div>
</div>

<!-- ==================== SECTION M3: 12 BUSINESS QUESTIONS ==================== -->
<div style="page-break-before:always;break-before:page;"></div>
<h2 class="sec-title">M3. The 12 Business Questions (Answers &amp; DuckDB SQL)</h2>
{q12_html}

<!-- ==================== SECTION M4: EXPERIMENT READOUT ==================== -->
<div style="page-break-before:always;break-before:page;"></div>
<h2 class="sec-title">M4. Free-Delivery A/B Experiment Readout</h2>

<div class="audit-grid">
  <div class="audit-item"><strong>Sample Ratio (SRM) &mdash; Passed</strong><br>{srm['n_free_delivery']:,} Free vs {srm['n_control']:,} Ctrl (<em>p</em> = {srm['p_value']:.3f})</div>
  <div class="audit-item"><strong>City Balance &mdash; Passed</strong><br>&chi;&sup2; = {cb['chi2']:.2f}, df = {cb['dof']} (<em>p</em> = {cb['p_value']:.3f})</div>
  <div class="audit-item"><strong>Pre-Launch Parity (W1&ndash;W8) &mdash; Passed</strong><br>Orders <em>p</em> = {pre_o['p_value']:.3f} &middot; GMV <em>p</em> = {pre_g['p_value']:.3f}</div>
</div>

<h3 class="sub-title">Post-Launch Treatment Effects (Welch&rsquo;s <em>t</em>-tests, 95% CI)</h3>
<table>
  <thead>
    <tr>
      <th>Metric</th>
      <th class="num">Free Del.</th>
      <th class="num">Control</th>
      <th class="num">Abs Diff</th>
      <th class="num">% Lift</th>
      <th class="num">95% CI</th>
      <th class="num"><em>p</em>-value</th>
    </tr>
  </thead>
  <tbody>
    {m4_table_rows}
  </tbody>
</table>

<h3 class="sub-title">Weekly Novelty Decay (Weeks 9&ndash;16)</h3>
<table>
  <thead>
    <tr>
      <th>Week</th>
      <th class="num">Control Orders</th>
      <th class="num">Free Del. Orders</th>
      <th class="num">Control Ord/User</th>
      <th class="num">Free Del. Ord/User</th>
      <th class="num">Weekly Lift %</th>
    </tr>
  </thead>
  <tbody>
    {wk_rows_html}
  </tbody>
</table>

<div class="fig-card">
  <img src="{fig3}" alt="Weekly Novelty Decay">
  <div class="fig-cap">Figure 3. Weekly free-delivery lift spiked at {wk_map[9]['lift_pct']:+.2f}% in Week 9 and decayed monotonically to {wk_map[16]['lift_pct']:+.2f}% by Week 16.</div>
</div>

<!-- ==================== BONUS ANALYSES ==================== -->
<h2 class="sec-title">Additional Analyses: Daytime Halo &amp; 4-Week Demand Forecast</h2>

<div class="two-col">
  <div class="avoid-break">
    <h3 class="sub-title" style="margin-top:2px;">Daytime Halo Effect</h3>
    <table>
      <thead>
        <tr>
          <th>Method</th>
          <th class="num">Estimate</th>
          <th class="num"><em>p</em>-value</th>
          <th>Result</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td><strong>Causal RCT</strong><br><span class="small muted">Day orders/user</span></td>
          <td class="num">{rct_halo['pct_lift']:+.2f}%</td>
          <td class="num">{rct_halo['p_value']:.3f}</td>
          <td class="muted">Not sig.</td>
        </tr>
        <tr>
          <td><strong>Obs. Diff-in-Diff</strong><br><span class="small muted">Adopters vs non</span></td>
          <td class="num">&Delta; {did_halo['did_delta']:+.3f}</td>
          <td class="num">{did_halo['p_value']:.3f}</td>
          <td class="muted">Not sig.</td>
        </tr>
      </tbody>
    </table>
    <p class="small" style="color:#475569;">No causal daytime ordering lift; night delivery cannot rely on daytime payback.</p>
  </div>

  <div class="avoid-break">
    <h3 class="sub-title" style="margin-top:2px;">4-Week Forecast (Weeks 17&ndash;20)</h3>
    <table>
      <thead>
        <tr>
          <th>Week</th>
          <th class="num">Forecast Orders</th>
          <th class="num">95% PI Low</th>
          <th class="num">95% PI High</th>
        </tr>
      </thead>
      <tbody>
        {fc_rows_html}
      </tbody>
    </table>
    <p class="small" style="color:#475569;">OLS on Control night orders (W9&ndash;W16) scaled to 100% users ({fc['slope_orders_per_week']:+.1f} ord/wk, R&sup2; = {fc['r_squared']:.3f}).</p>
  </div>
</div>

<div class="fig-card">
  <img src="{fig4}" alt="4-Week Night Demand Forecast">
  <div class="fig-cap">Figure 4. Post-novelty ₹25-fee steady-state night demand forecast (Weeks 17&ndash;20) with 95% prediction interval.</div>
</div>

<div class="note-box">
  <strong>Interactive Dashboard &amp; Tooling:</strong> All tables, charts, the fee/store scenario simulator, and a read-only DuckDB query assistant
  are available at <a href="{LIVE_DASHBOARD_URL}">{LIVE_DASHBOARD_URL}</a>. The hosted application reads exclusively from pre-processed Parquet and JSON snapshots with no runtime dependency on raw CSV files.
</div>

<!-- ==================== SECTION M7: AI JUDGMENT & VERIFICATION ==================== -->
<h2 class="sec-title">M7. AI Usage &amp; Verification</h2>

<h3 class="sub-title">Where AI Accelerated Work</h3>
<ul class="m7-list">
  <li>Drafted initial DuckDB SQL views (<code>sql/01_cleaning_views.sql</code>) and standalone queries for Q1&ndash;Q12 (<code>sql/02_twelve_questions.sql</code>).</li>
  <li>Assisted with Plotly/Streamlit layout code, print-CSS formatting for this PDF, and the read-only Text-to-SQL dashboard assistant.</li>
</ul>

<h3 class="sub-title">How Outputs Were Verified</h3>
<ul class="m7-list">
  <li>Executed <strong>16 automated <code>pytest</code> checks</strong> across three suites (<code>test_day1_parity.py</code>, <code>test_day2_analysis.py</code>, and <code>test_report_parity.py</code>), asserting raw counts (<strong>{m1['raw_rows']:,}</strong>), deduplication (<strong>{m1['duplicate_rows_removed']:,}</strong>), cleaned delivered orders (<strong>{m1['final_cleaned_delivered_rows']:,}</strong>), 0 city mismatches against <code>stores.csv</code>, 0 pre-launch night orders, and <strong>{m1['refunds_linked']:,}/{m1['unique_refunds']:,}</strong> refund linkage.</li>
  <li>Verified PDF text parity directly against <code>data/processed/metrics_snapshot.json</code> so figures stay consistent across SQL, notebook, dashboard, and report.</li>
</ul>

<h3 class="sub-title">Issues Caught &amp; Corrected</h3>
<ul class="m7-list">
  <li><strong>Naive full-row deduplication:</strong> Initial pandas <code>drop_duplicates()</code> removed only <strong>{m1['exact_full_row_duplicates_removed']:,}</strong> exact duplicates and missed <strong>{m1['cross_system_duplicates_removed']:,}</strong> cross-system <code>app</code>/<code>legacy_pos</code> duplicates with mismatched UTC/IST timestamps and city casing. Fixed by standardising first and deduplicating on <code>order_id</code>.</li>
  <li><strong>Refund window misclassification:</strong> Filtering <code>REFUNDED</code> rows by their own timestamps misclassified <strong>4,303</strong> night/day refunds and <strong>33</strong> launch-boundary refunds. Fixed by stripping <code>-R</code> and LEFT JOINing aggregated refunds onto parent <code>DELIVERED</code> orders prior to date/hour filtering.</li>
</ul>

</body>
</html>
"""


def _find_browser() -> str:
    for path in BROWSER_CANDIDATES:
        if Path(path).exists():
            return path
    raise FileNotFoundError("Neither Microsoft Edge nor Google Chrome was found for PDF compilation.")


def compile_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = _find_browser()
    cmd = [
        browser,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        html_path.as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"PDF export failed (code {proc.returncode}): {proc.stderr}")


def main() -> None:
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    queries = _parse_sql_questions(SQL_QUESTIONS_PATH.read_text(encoding="utf-8"))

    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    html_content = build_html(snap, queries)
    HTML_OUT.write_text(html_content, encoding="utf-8")

    compile_pdf(HTML_OUT, PDF_OUT)

    print(f"HTML written : {HTML_OUT} ({HTML_OUT.stat().st_size:,} bytes)")
    print(f"PDF written  : {PDF_OUT} ({PDF_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
