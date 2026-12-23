"""Stripe / Vercel / Linear inspired design system for Zippto Night Owl Dashboard."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

# Palette tokens
CANVAS = "#F8FAFC"
CARD_BG = "#FFFFFF"
BORDER = "#E2E8F0"
GRID = "#F1F5F9"
INK = "#0F172A"
INK_MUTED = "#475569"
INK_SUBTLE = "#64748B"

POS_TEXT = "#059669"
POS_BG = "#ECFDF5"
POS_BORDER = "#A7F3D0"

NEG_TEXT = "#DC2626"
NEG_BG = "#FEF2F2"
NEG_BORDER = "#FECACA"

INFO_TEXT = "#0369A1"
INFO_BG = "#F0F9FF"
INFO_BORDER = "#BAE6FD"

WARN_TEXT = "#B45309"
WARN_BG = "#FFFBEB"
WARN_BORDER = "#FDE68A"

NEU_TEXT = "#475569"
NEU_BG = "#F1F5F9"
NEU_BORDER = "#E2E8F0"


def inject_global_css() -> None:
    """Inject crisp light-mode executive CSS with hard-locked contrast colors."""
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

            html, body, .stApp {
                background-color: #F8FAFC !important;
                color: #0F172A !important;
                font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            }

            /* Keep sidebar toggle visible while removing chrome clutter */
            #MainMenu { visibility: hidden; }
            footer { visibility: hidden; }
            [data-testid="stFooter"] { display: none; }
            [data-testid="stDecoration"] { display: none; }
            header[data-testid="stHeader"] {
                background: transparent !important;
            }
            [data-testid="stDeployButton"] { display: none; }

            /* Tighten top padding */
            .block-container {
                padding-top: 1.15rem !important;
                padding-bottom: 2.25rem !important;
                max-width: 1320px;
            }

            /* Sidebar polish */
            section[data-testid="stSidebar"] {
                background-color: #FFFFFF !important;
                border-right: 1px solid #E2E8F0 !important;
            }
            section[data-testid="stSidebar"] p,
            section[data-testid="stSidebar"] label,
            section[data-testid="stSidebar"] h3,
            section[data-testid="stSidebar"] span {
                color: #0F172A !important;
            }

            /* Bordered Streamlit containers -> crisp cards */
            div[data-testid="stVerticalBlockBorderWrapper"] {
                background-color: #FFFFFF !important;
                border: 1px solid #E2E8F0 !important;
                border-radius: 12px !important;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
                padding: 16px 18px !important;
            }

            /* Hard-lock native st.metric legibility (Tabs 2 & 3) */
            div[data-testid="stMetric"] {
                background-color: #FFFFFF !important;
                border: 1px solid #E2E8F0 !important;
                border-radius: 12px !important;
                padding: 16px 18px !important;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04) !important;
            }
            div[data-testid="stMetricLabel"] p,
            div[data-testid="stMetricLabel"] {
                color: #475569 !important;
                font-size: 0.78rem !important;
                font-weight: 600 !important;
                letter-spacing: 0.03em;
                text-transform: uppercase;
            }
            div[data-testid="stMetricValue"] div,
            div[data-testid="stMetricValue"] {
                color: #0F172A !important;
                font-variant-numeric: tabular-nums !important;
                font-weight: 700 !important;
            }

            /* Sleek tabs */
            button[data-baseweb="tab"] {
                color: #475569 !important;
                font-weight: 600 !important;
                font-size: 0.9rem !important;
                padding: 0.55rem 1rem !important;
            }
            button[data-baseweb="tab"][aria-selected="true"] {
                color: #0F172A !important;
            }

            /* Allow long button text (Tab 4 starter chips) to wrap cleanly */
            div.stButton > button {
                white-space: normal !important;
                height: auto !important;
                min-height: 2.5rem !important;
                line-height: 1.3 !important;
                padding: 0.45rem 0.75rem !important;
                text-align: left !important;
                justify-content: flex-start !important;
                border-radius: 9px !important;
            }
            div.stButton > button p {
                white-space: normal !important;
                font-size: 0.84rem !important;
                margin: 0 !important;
            }

            /* Segmented nav polish */
            div[data-testid="stSegmentedControl"] button {
                font-weight: 600 !important;
                font-size: 0.88rem !important;
                padding: 0.48rem 0.95rem !important;
            }

            /* AI Spotlight Card */
            .zo-ai-spotlight {
                background: linear-gradient(135deg, #EFF6FF 0%, #FFFFFF 68%);
                border: 1.5px solid #2563EB;
                border-radius: 12px;
                padding: 16px 20px 12px 20px;
                box-shadow: 0 2px 8px rgba(37, 99, 235, 0.08);
                margin-bottom: 0.95rem;
            }
            .zo-ai-badge {
                display: inline-flex;
                align-items: center;
                gap: 0.35rem;
                background: #DBEAFE;
                color: #1D4ED8 !important;
                border: 1px solid #93C5FD;
                font-size: 10.5px;
                font-weight: 700;
                letter-spacing: 0.06em;
                text-transform: uppercase;
                padding: 0.22rem 0.6rem;
                border-radius: 999px;
                margin-bottom: 0.45rem;
            }
            .zo-ai-prompt {
                color: #0F172A !important;
                font-size: 14.5px;
                font-weight: 600;
                margin: 0 0 0.25rem 0;
                line-height: 1.35;
            }
            .zo-ai-sub {
                color: #475569 !important;
                font-size: 12px;
                margin: 0;
            }
            .zo-schema-item {
                background: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
                padding: 8px 10px;
                margin-bottom: 6px;
                font-size: 12px;
                color: #0F172A !important;
            }
            .zo-schema-name {
                font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
                font-weight: 700;
                color: #1D4ED8 !important;
                font-size: 12px;
            }
            .zo-schema-desc {
                color: #64748B !important;
                font-size: 11px;
                margin-top: 2px;
            }
            .zo-topic-label {
                font-size: 10.5px;
                font-weight: 700;
                letter-spacing: 0.06em;
                text-transform: uppercase;
                color: #64748B !important;
                margin: 10px 0 4px 0;
            }

            /* Header card */
            .zo-header-card {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
                padding: 18px 22px;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
                margin-bottom: 1rem;
            }
            .zo-header-top {
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                justify-content: space-between;
                gap: 0.75rem;
                margin-bottom: 0.65rem;
            }
            .zo-title {
                color: #0F172A !important;
                font-size: 1.5rem;
                font-weight: 700;
                letter-spacing: -0.02em;
                margin: 0;
                line-height: 1.25;
            }
            .zo-live-badge {
                display: inline-flex;
                align-items: center;
                gap: 0.4rem;
                background: #F1F5F9;
                border: 1px solid #E2E8F0;
                color: #334155 !important;
                font-size: 0.76rem;
                font-weight: 600;
                padding: 0.3rem 0.65rem;
                border-radius: 999px;
                white-space: nowrap;
            }
            .zo-live-dot {
                width: 7px;
                height: 7px;
                border-radius: 999px;
                background: #059669;
                display: inline-block;
            }
            .zo-verdict-row {
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 0.5rem;
            }
            .zo-verdict-prefix {
                font-size: 0.72rem;
                font-weight: 700;
                text-transform: uppercase;
                letter-spacing: 0.06em;
                color: #64748B !important;
                margin-right: 0.25rem;
            }
            .zo-pill {
                display: inline-flex;
                align-items: center;
                padding: 0.24rem 0.65rem;
                border-radius: 999px;
                font-size: 0.78rem;
                font-weight: 600;
                line-height: 1.2;
                white-space: nowrap;
            }
            .zo-pill-pos {
                background: #ECFDF5;
                color: #059669 !important;
                border: 1px solid #A7F3D0;
            }
            .zo-pill-neg {
                background: #FEF2F2;
                color: #DC2626 !important;
                border: 1px solid #FECACA;
            }
            .zo-pill-info {
                background: #F0F9FF;
                color: #0369A1 !important;
                border: 1px solid #BAE6FD;
            }
            .zo-pill-warn {
                background: #FFFBEB;
                color: #B45309 !important;
                border: 1px solid #FDE68A;
            }
            .zo-pill-neu {
                background: #F1F5F9;
                color: #475569 !important;
                border: 1px solid #E2E8F0;
            }

            /* Custom HTML KPI card */
            .zo-kpi-card {
                background: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 12px;
                padding: 18px 20px;
                box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
                height: 100%;
                box-sizing: border-box;
                margin-bottom: 0.75rem;
            }
            .zo-kpi-label {
                color: #64748B !important;
                font-size: 11px;
                font-weight: 600;
                letter-spacing: 0.06em;
                text-transform: uppercase;
                margin-bottom: 0.45rem;
                line-height: 1.2;
            }
            .zo-kpi-value {
                color: #0F172A !important;
                font-size: 28px;
                font-weight: 700;
                font-variant-numeric: tabular-nums;
                letter-spacing: -0.02em;
                line-height: 1.15;
                margin-bottom: 0.55rem;
                white-space: nowrap;
            }
            .zo-kpi-footer {
                display: flex;
                flex-wrap: wrap;
                align-items: center;
                gap: 0.45rem;
                min-height: 22px;
            }
            .zo-kpi-sub {
                color: #475569 !important;
                font-size: 12px;
                font-weight: 500;
                font-variant-numeric: tabular-nums;
                line-height: 1.3;
            }

            /* Chart card typography */
            .zo-card-title {
                color: #0F172A !important;
                font-size: 15px;
                font-weight: 700;
                margin: 0 0 0.25rem 0;
                letter-spacing: -0.01em;
            }
            .zo-card-insight {
                color: #475569 !important;
                font-size: 12.5px;
                font-weight: 400;
                margin: 0.35rem 0 0 0;
                line-height: 1.4;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_header(total_orders: int) -> None:
    """Render the clean white executive header card with live badge and 3-pill verdict strip."""
    st.markdown(
        f"""
        <div class="zo-header-card">
            <div class="zo-header-top">
                <h1 class="zo-title">Zippto Night Owl — Executive Analytics</h1>
                <span class="zo-live-badge">
                    <span class="zo-live-dot"></span>
                    {total_orders:,} Cleaned Orders &middot; 16 Weeks
                </span>
            </div>
            <div class="zo-verdict-row">
                <span class="zo-verdict-prefix">Verdict</span>
                <span class="zo-pill zo-pill-pos">Keep Night Delivery</span>
                <span class="zo-pill zo-pill-neg">End ₹25 Fee Waiver</span>
                <span class="zo-pill zo-pill-info">Consolidate Gurugram &amp; Hyderabad to 2 Stores</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    pill_text: str = "",
    pill_tone: str = "neu",
) -> None:
    """Render a crisp Stripe/Linear-style KPI card with hard-locked contrast."""
    tone_cls = {
        "pos": "zo-pill-pos",
        "neg": "zo-pill-neg",
        "info": "zo-pill-info",
        "warn": "zo-pill-warn",
        "neu": "zo-pill-neu",
    }.get(pill_tone, "zo-pill-neu")

    pill_html = f'<span class="zo-pill {tone_cls}">{pill_text}</span>' if pill_text else ""
    sub_html = f'<span class="zo-kpi-sub">{subtext}</span>' if subtext else ""

    st.markdown(
        f"""
        <div class="zo-kpi-card">
            <div class="zo-kpi-label">{label}</div>
            <div class="zo-kpi-value">{value}</div>
            <div class="zo-kpi-footer">{pill_html}{sub_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_fig(
    fig: go.Figure,
    *,
    height: int | None = None,
    margin: dict | None = None,
    hovermode: str | None = None,
) -> go.Figure:
    """Apply consistent Stripe/Vercel-grade light styling to any Plotly figure."""
    layout_kwargs: dict = {
        "template": "plotly_white",
        "paper_bgcolor": CARD_BG,
        "plot_bgcolor": CARD_BG,
        "font": dict(family="Inter, sans-serif", color=INK, size=12),
    }
    if height is not None:
        layout_kwargs["height"] = height
    if margin is not None:
        layout_kwargs["margin"] = margin
    if hovermode is not None:
        layout_kwargs["hovermode"] = hovermode

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        gridcolor=GRID,
        linecolor=BORDER,
        tickfont=dict(color=INK_MUTED, size=11),
        title_font=dict(color=INK_MUTED, size=11.5),
    )
    fig.update_yaxes(
        gridcolor=GRID,
        linecolor=BORDER,
        tickfont=dict(color=INK_MUTED, size=11),
        title_font=dict(color=INK_MUTED, size=11.5),
    )
    return fig
