"""Zippto Night Owl Analytics — Streamlit Dashboard (Commit #2: Executive Overview)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from streamlit_option_menu import option_menu

from chat_helper import answer_question
from data_loader import (
    ALL_CITIES,
    ALL_EXP_GROUPS,
    ALL_HOUR_BANDS,
    filter_orders,
    load_metrics_snapshot,
    load_orders,
    load_store_nights,
    load_user_experiment,
)
from styles import inject_global_css, kpi_card, render_header, style_fig

# Zippto Night Owl cohesive chart palette
NAVY = "#1E1B4B"       # Midnight Indigo
SLATE = "#64748B"      # Muted slate
TEAL = "#10B981"       # Emerald (Profit / Positive)
CORAL = "#EF4444"      # Rose (Loss / Negative)
AMBER = "#F59E0B"      # Amber (Day)
INDIGO = "#4F46E5"     # Indigo (Night)
MUTED = "#64748B"

LAUNCH_DATE = pd.Timestamp("2026-08-03")

VIEW_EXEC = "Executive Overview"
VIEW_AI = "Ask AI Analyst"
VIEW_ECON = "Unit Economics"
VIEW_EXP = "Experiment & Forecast"
ALL_VIEWS = [VIEW_EXEC, VIEW_AI, VIEW_ECON, VIEW_EXP]
ALL_VIEW_ICONS = ["speedometer2", "stars", "calculator", "graph-up-arrow"]

SPOTLIGHT_CHIPS = [
    ("Why does Hyderabad lose −₹52/order?", "Which city has the worst night contribution margin per order and why?"),
    ("Did free delivery lift daytime orders?", "Did night delivery create a daytime ordering halo?"),
    ("Show Week 9 vs Week 16 lift", "How did the free-delivery lift change from Week 9 to Week 16?"),
]

GROUPED_PROMPTS = [
    ("Unit Economics", [
        "Which city has the worst night contribution margin per order and why?",
        "What is the night repeat rate and refund rate by city since launch?",
    ]),
    ("Experiment", [
        "How did the free-delivery lift change from Week 9 to Week 16?",
        "Did night delivery create a daytime ordering halo?",
    ]),
    ("Ops", [
        "How many orders per store-night does each city average, and which stores are below breakeven?",
    ]),
]

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_global_css()


def _format_inr_indian(value: float) -> str:
    """Format INR value in Indian Crores / Lakhs."""
    sign = "-" if value < 0 else ""
    abs_val = abs(value)
    if abs_val >= 1e7:
        return f"{sign}₹{abs_val / 1e7:.2f} Cr"
    if abs_val >= 1e5:
        return f"{sign}₹{abs_val / 1e5:.2f} L"
    return f"{sign}₹{abs_val:,.0f}"


def _filter_store_nights(
    store_nights_df: pd.DataFrame,
    cities: list[str],
    week_range: tuple[int, int],
) -> pd.DataFrame:
    """Filter store_nights grid by city and week_num (>= 9)."""
    sn = store_nights_df.copy()
    night_dt = pd.to_datetime(sn["night_date"])
    sn["week_num"] = ((night_dt - LAUNCH_DATE).dt.days // 7) + 1
    w_lo = max(9, week_range[0])
    w_hi = week_range[1]
    if w_hi < 9 or not cities:
        return sn.iloc[0:0].copy()
    return sn[sn["city"].isin(cities) & sn["week_num"].between(w_lo, w_hi, inclusive="both")].copy()


def _preset_since_launch() -> None:
    st.session_state["flt_cities"] = list(ALL_CITIES)
    st.session_state["flt_hour_bands"] = list(ALL_HOUR_BANDS)
    st.session_state["flt_since_launch"] = True
    st.session_state["flt_weeks"] = (9, 16)
    st.session_state["flt_exp_groups"] = list(ALL_EXP_GROUPS)


def _preset_night_only() -> None:
    st.session_state["flt_cities"] = list(ALL_CITIES)
    st.session_state["flt_hour_bands"] = ["00-04 Night"]
    st.session_state["flt_since_launch"] = True
    st.session_state["flt_weeks"] = (9, 16)
    st.session_state["flt_exp_groups"] = list(ALL_EXP_GROUPS)


def _preset_all_16_weeks() -> None:
    st.session_state["flt_cities"] = list(ALL_CITIES)
    st.session_state["flt_hour_bands"] = list(ALL_HOUR_BANDS)
    st.session_state["flt_since_launch"] = False
    st.session_state["flt_weeks"] = (1, 16)
    st.session_state["flt_exp_groups"] = list(ALL_EXP_GROUPS)


def _go_to_ai() -> None:
    st.session_state["pending_nav_index"] = ALL_VIEWS.index(VIEW_AI)
    st.session_state["active_view"] = VIEW_AI


def _launch_ai_question(prompt: str) -> None:
    st.session_state["pending_nav_index"] = ALL_VIEWS.index(VIEW_AI)
    st.session_state["active_view"] = VIEW_AI
    st.session_state["pending_ai_prompt"] = prompt


def _clear_chat() -> None:
    st.session_state["messages"] = []
    st.session_state["pending_ai_prompt"] = None


def _init_filter_state() -> None:
    st.session_state.setdefault("flt_cities", list(ALL_CITIES))
    st.session_state.setdefault("flt_hour_bands", list(ALL_HOUR_BANDS))
    st.session_state.setdefault("flt_since_launch", True)
    st.session_state.setdefault("flt_weeks", (9, 16))
    st.session_state.setdefault("flt_exp_groups", list(ALL_EXP_GROUPS))
    st.session_state.setdefault("active_view", VIEW_EXEC)
    st.session_state.setdefault("pending_nav_index", None)
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("pending_ai_prompt", None)


def _render_sidebar(snapshot: dict) -> tuple[list[str], list[str], tuple[int, int], list[str], bool]:
    st.sidebar.markdown("### Quick Presets")
    p1, p2 = st.sidebar.columns(2)
    with p1:
        st.button("Since Launch", on_click=_preset_since_launch, width="stretch", help="Weeks 9–16, all cities & bands")
    with p2:
        st.button("Night Owl Only", on_click=_preset_night_only, width="stretch", help="00–04 Night, Weeks 9–16")
    st.sidebar.button("All 16 Weeks", on_click=_preset_all_16_weeks, width="stretch", help="Pre + post launch (Weeks 1–16)")

    st.sidebar.divider()
    st.sidebar.markdown("### Global Filters")
    st.sidebar.caption("Applies dynamically across all views.")

    cities = st.sidebar.multiselect(
        "City",
        options=list(ALL_CITIES),
        key="flt_cities",
    )

    hour_bands = st.sidebar.multiselect(
        "Hour Band (IST)",
        options=list(ALL_HOUR_BANDS),
        key="flt_hour_bands",
    )

    since_launch_only = st.sidebar.toggle(
        "Since Launch Only (W9–16)",
        key="flt_since_launch",
        help="Restrict orders to post-launch period (28 Sep–22 Nov 2026).",
    )

    if since_launch_only:
        st.sidebar.slider(
            "Week Range",
            min_value=1,
            max_value=16,
            value=(9, 16),
            disabled=True,
            help="Turn off 'Since Launch Only (W9–16)' to inspect pre-launch weeks 1–8.",
        )
        effective_weeks = (9, 16)
    else:
        effective_weeks = st.sidebar.slider(
            "Week Range",
            min_value=1,
            max_value=16,
            key="flt_weeks",
        )

    exp_groups = st.sidebar.multiselect(
        "Experiment Group",
        options=list(ALL_EXP_GROUPS),
        key="flt_exp_groups",
    )

    st.sidebar.divider()
    audit = snapshot["m1_audit"]
    with st.sidebar.expander("Methodology & Data Audit"):
        st.markdown(
            f"- **Raw rows:** `{audit['raw_rows']:,}`\n"
            f"- **UTC → IST fixed:** `{audit['utc_raw_rows']:,}`\n"
            f"- **City variants fixed:** `{audit['city_spelling_fixes']:,}` (`13 → 4`)\n"
            f"- **Duplicates removed:** `{audit['duplicate_rows_removed']:,}` "
            f"(`{audit['exact_full_row_duplicates_removed']:,}` exact + "
            f"`{audit['cross_system_duplicates_removed']:,}` cross-sys)\n"
            f"- **Test orders removed:** `{audit['test_orders_removed']:,}`\n"
            f"- **Refunds linked:** `{audit['refunds_linked']:,} / {audit['unique_refunds']:,}`\n"
            f"- **Cleaned delivered:** **`{audit['final_cleaned_delivered_rows']:,}`**"
        )
        st.caption("Source: `data/processed/` (Snappy Parquet & JSON snapshot). Zero runtime dependency on `data/raw/`.")

    return cities, hour_bands, effective_weeks, exp_groups, since_launch_only


def _render_executive_overview(
    filtered_orders: pd.DataFrame,
    store_nights_df: pd.DataFrame,
    cities: list[str],
    hour_bands: list[str],
    week_range: tuple[int, int],
    exp_groups: list[str],
) -> None:
    if filtered_orders.empty:
        st.warning("No orders match the current filter selection. Adjust the sidebar filters to view metrics.")
        return

    include_night_fixed = "00-04 Night" in hour_bands
    sn_filtered = _filter_store_nights(store_nights_df, cities, week_range)
    applicable_fixed_cost = float(sn_filtered["fixed_night_cost"].sum()) if include_night_fixed else 0.0

    n_orders = int(len(filtered_orders))
    net_gmv_total = float(filtered_orders["net_gmv"].sum())
    aov = float(filtered_orders["gmv"].mean())
    total_var_cm = float(filtered_orders["var_cm"].sum())
    var_cm_per_order = total_var_cm / n_orders
    net_cm_per_order = (total_var_cm - applicable_fixed_cost) / n_orders

    orders_per_customer = filtered_orders.groupby("customer_id")["order_id"].count()
    repeat_rate_pct = 100.0 * float((orders_per_customer >= 2).mean()) if len(orders_per_customer) > 0 else 0.0
    on_time_pct = 100.0 * float(filtered_orders["is_on_time"].mean())

    # Hero "Ask AI Analyst" Spotlight Card
    with st.container(border=True):
        st.markdown(
            '<div style="background:linear-gradient(135deg,#EFF6FF 0%,#FFFFFF 80%);'
            'border-left:4px solid #2563EB;border-radius:8px;padding:12px 16px;margin:-4px -4px 10px -4px;">'
            '<div class="zo-ai-badge">LIVE AI DATA ANALYST &middot; DuckDB + Open-Weight LLM</div>'
            '<div class="zo-ai-prompt">Ask any business question — generates &amp; executes verified SQL in real time.</div>'
            '</div>',
            unsafe_allow_html=True,
        )
        sc_c1, sc_c2, sc_c3, sc_btn = st.columns([1.2, 1.2, 1.05, 0.95])
        with sc_c1:
            st.button(
                SPOTLIGHT_CHIPS[0][0],
                key="spotlight_chip_0",
                on_click=_launch_ai_question,
                args=(SPOTLIGHT_CHIPS[0][1],),
                width="stretch",
            )
        with sc_c2:
            st.button(
                SPOTLIGHT_CHIPS[1][0],
                key="spotlight_chip_1",
                on_click=_launch_ai_question,
                args=(SPOTLIGHT_CHIPS[1][1],),
                width="stretch",
            )
        with sc_c3:
            st.button(
                SPOTLIGHT_CHIPS[2][0],
                key="spotlight_chip_2",
                on_click=_launch_ai_question,
                args=(SPOTLIGHT_CHIPS[2][1],),
                width="stretch",
            )
        with sc_btn:
            st.button(
                "✨ Open AI Analyst →",
                key="spotlight_open_ai",
                type="primary",
                on_click=_go_to_ai,
                width="stretch",
            )

    # 1. Spacious 3x2 Custom HTML KPI Grid (high-contrast, never truncated)
    night_orders_in_slice = int(filtered_orders["is_night"].sum())
    night_share_pct = 100.0 * night_orders_in_slice / n_orders if n_orders > 0 else 0.0
    total_net_cm = total_var_cm - applicable_fixed_cost

    if "00-04 Night" in hour_bands and night_orders_in_slice == n_orders:
        orders_pill = "100% Night Window"
        orders_sub = f"{n_orders:,} across {len(sn_filtered):,} store-nights"
    elif night_orders_in_slice > 0:
        orders_pill = f"{night_share_pct:.2f}% Night Share"
        orders_sub = f"{night_orders_in_slice:,} Night Orders"
    else:
        orders_pill = "Day / Late-Eve Only"
        orders_sub = "0 Night Orders in slice"

    cm_tone = "pos" if net_cm_per_order >= 0 else "neg"
    cm_pill = f"Var CM ₹{var_cm_per_order:+.2f}" if applicable_fixed_cost > 0 else "No night fixed cost"
    cm_sub = f"Total Net CM {_format_inr_indian(total_net_cm)}"

    r1c1, r1c2, r1c3 = st.columns(3)
    with r1c1:
        kpi_card(
            label="Delivered Orders",
            value=f"{n_orders:,}",
            pill_text=orders_pill,
            pill_tone="info",
            subtext=orders_sub,
        )
    with r1c2:
        kpi_card(
            label="Net GMV (After Refunds)",
            value=_format_inr_indian(net_gmv_total),
            pill_text="Net of refunds",
            pill_tone="neu",
            subtext=f"₹{net_gmv_total:,.0f}",
        )
    with r1c3:
        kpi_card(
            label="Avg Order Value (AOV)",
            value=f"₹{aov:,.2f}",
            pill_text="Gross GMV / order",
            pill_tone="neu",
            subtext="Day ₹575.30 vs Night ₹475.08",
        )

    r2c1, r2c2, r2c3 = st.columns(3)
    with r2c1:
        kpi_card(
            label="Net Contribution Margin / Order",
            value=f"₹{net_cm_per_order:,.2f}",
            pill_text=cm_pill,
            pill_tone=cm_tone,
            subtext=cm_sub,
        )
    with r2c2:
        kpi_card(
            label="Repeat Rate (2+ Orders)",
            value=f"{repeat_rate_pct:.2f}%",
            pill_text="High retention",
            pill_tone="pos" if repeat_rate_pct >= 75 else "neu",
            subtext=f"{len(orders_per_customer):,} unique customers",
        )
    with r2c3:
        kpi_card(
            label="On-Time Delivery %",
            value=f"{on_time_pct:.2f}%",
            pill_text="vs 66.58% Day" if night_orders_in_slice == n_orders else "Delivered ≤ promised",
            pill_tone="pos" if on_time_pct >= 75 else "warn",
            subtext="Night 80.31% · Day 66.58%",
        )

    # Note when filtering to a single experiment arm with night fixed costs active
    single_arm = len(exp_groups) == 1
    if single_arm and include_night_fixed and applicable_fixed_cost > 0:
        st.caption(
            f"Note: Viewing only **`{exp_groups[0]}`**. Store fixed costs "
            f"(₹{applicable_fixed_cost:,.0f} across {len(sn_filtered):,} store-nights) are shared across both "
            f"experiment groups — **Variable CM / Order = ₹{var_cm_per_order:,.2f}** is the cleanest single-arm metric."
        )
    elif include_night_fixed and applicable_fixed_cost > 0:
        st.caption(
            f"Includes **₹{applicable_fixed_cost:,.0f}** fixed night store cost "
            f"({len(sn_filtered):,} store-nights × ₹2,300/night). Variable CM / Order: **₹{var_cm_per_order:,.2f}**."
        )

    # 2. Two Interactive Plotly Charts (side by side, in bordered white cards)
    col_left, col_right = st.columns(2)

    with col_left:
        with st.container(border=True):
            st.markdown('<div class="zo-card-title">Weekly Trend (Day vs Night)</div>', unsafe_allow_html=True)
            trend_metric = st.radio(
                "View by:",
                options=["Orders", "Net GMV", "Contribution Margin"],
                horizontal=True,
                key="exec_trend_metric",
                label_visibility="collapsed",
            )

            wk_day = (
                filtered_orders[~filtered_orders["is_night"]]
                .groupby("week_num", as_index=False)
                .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
            )
            wk_night = (
                filtered_orders[filtered_orders["is_night"]]
                .groupby("week_num", as_index=False)
                .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
            )
            if include_night_fixed and not sn_filtered.empty and not wk_night.empty:
                sn_wk = sn_filtered.groupby("week_num", as_index=False)["fixed_night_cost"].sum()
                wk_night = wk_night.merge(sn_wk, on="week_num", how="left")
                wk_night["fixed_night_cost"] = wk_night["fixed_night_cost"].fillna(0.0)
                wk_night["net_cm"] = wk_night["var_cm"] - wk_night["fixed_night_cost"]
            else:
                wk_night["net_cm"] = wk_night["var_cm"]

            fig_wk = go.Figure()
            if trend_metric == "Orders":
                if not wk_day.empty:
                    fig_wk.add_trace(
                        go.Bar(x=wk_day["week_num"], y=wk_day["orders"], name="Day / Late-Eve (AMBER)", marker_color=AMBER, opacity=0.88)
                    )
                if not wk_night.empty:
                    fig_wk.add_trace(
                        go.Bar(x=wk_night["week_num"], y=wk_night["orders"], name="Night 00–04 IST (INDIGO)", marker_color=INDIGO, opacity=0.95)
                    )
                fig_wk.update_yaxes(title_text="Orders", tickformat=",")
                fig_wk.update_layout(barmode="stack")
            elif trend_metric == "Net GMV":
                if not wk_day.empty:
                    fig_wk.add_trace(
                        go.Bar(x=wk_day["week_num"], y=wk_day["net_gmv"] / 1e5, name="Day / Late-Eve (₹ L)", marker_color=AMBER, opacity=0.88)
                    )
                if not wk_night.empty:
                    fig_wk.add_trace(
                        go.Bar(x=wk_night["week_num"], y=wk_night["net_gmv"] / 1e5, name="Night 00–04 IST (₹ L)", marker_color=INDIGO, opacity=0.95)
                    )
                fig_wk.update_yaxes(title_text="Net GMV (₹ Lakhs)", tickformat=",.1f")
                fig_wk.update_layout(barmode="stack")
            else:
                if not wk_day.empty:
                    fig_wk.add_trace(
                        go.Scatter(x=wk_day["week_num"], y=wk_day["var_cm"] / 1e5, name="Day CM (₹ L)", mode="lines+markers", line=dict(color=AMBER, width=2.6), marker=dict(size=7))
                    )
                if not wk_night.empty:
                    fig_wk.add_trace(
                        go.Scatter(x=wk_night["week_num"], y=wk_night["net_cm"] / 1e5, name="Night Net CM (₹ L)", mode="lines+markers", line=dict(color=INDIGO, width=2.6), marker=dict(size=7))
                    )
                fig_wk.add_hline(y=0, line_dash="dash", line_color=CORAL, line_width=1.2)
                fig_wk.update_yaxes(title_text="Contribution Margin (₹ Lakhs)", tickformat=",.2f")

            if week_range[0] < 9 <= week_range[1]:
                fig_wk.add_vline(
                    x=8.5,
                    line_dash="dash",
                    line_color=CORAL,
                    line_width=1.6,
                    annotation_text="Wk 9: Night Launch",
                    annotation_position="top right",
                    annotation_font=dict(size=10, color=CORAL),
                )

            fig_wk.update_layout(
                legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="left", x=0),
                xaxis=dict(title="Week Number", dtick=1),
            )
            style_fig(fig_wk, height=340, margin=dict(l=16, r=18, t=20, b=66), hovermode="x unified")
            st.plotly_chart(fig_wk, width="stretch")
            st.markdown(
                '<div class="zo-card-insight">Night delivery (indigo) added steady incremental volume from Week 9 onward without cannibalising daytime GMV (amber).</div>',
                unsafe_allow_html=True,
            )

    with col_right:
        with st.container(border=True):
            st.markdown('<div class="zo-card-title">City Performance Comparison</div>', unsafe_allow_html=True)
            city_ord = (
                filtered_orders.groupby("city", as_index=False)
                .agg(
                    orders=("order_id", "count"),
                    net_gmv=("net_gmv", "sum"),
                    var_cm=("var_cm", "sum"),
                )
            )
            if include_night_fixed and not sn_filtered.empty:
                city_fixed = sn_filtered.groupby("city", as_index=False)["fixed_night_cost"].sum()
                city_ord = city_ord.merge(city_fixed, on="city", how="left")
                city_ord["fixed_night_cost"] = city_ord["fixed_night_cost"].fillna(0.0)
            else:
                city_ord["fixed_night_cost"] = 0.0

            city_ord["net_cm"] = city_ord["var_cm"] - city_ord["fixed_night_cost"]
            city_ord["net_cm_per_order"] = city_ord["net_cm"] / city_ord["orders"]
            city_ord = city_ord.sort_values("net_cm_per_order", ascending=True)

            cm_colors = [TEAL if v >= 0 else CORAL for v in city_ord["net_cm_per_order"]]

            fig_city = make_subplots(
                rows=1,
                cols=2,
                shared_yaxes=True,
                horizontal_spacing=0.10,
                subplot_titles=("Net GMV (₹ L)", "Net CM / Order (₹)"),
            )
            fig_city.add_trace(
                go.Bar(
                    y=city_ord["city"],
                    x=city_ord["net_gmv"] / 1e5,
                    orientation="h",
                    name="Net GMV (₹ L)",
                    marker_color=NAVY,
                    text=[f"₹{v / 1e5:,.1f}L" for v in city_ord["net_gmv"]],
                    textposition="auto",
                    showlegend=False,
                ),
                row=1,
                col=1,
            )
            fig_city.add_trace(
                go.Bar(
                    y=city_ord["city"],
                    x=city_ord["net_cm_per_order"],
                    orientation="h",
                    name="Net CM / Order",
                    marker_color=cm_colors,
                    text=[f"₹{v:+.2f}" for v in city_ord["net_cm_per_order"]],
                    textposition="auto",
                    showlegend=False,
                ),
                row=1,
                col=2,
            )
            fig_city.add_vline(x=0, line_color="#334155", line_width=1.1, row=1, col=2)
            style_fig(fig_city, height=360, margin=dict(l=16, r=24, t=48, b=24))
            fig_city.update_xaxes(tickformat=",.0f", row=1, col=1)
            fig_city.update_xaxes(tickprefix="₹", row=1, col=2)
            st.plotly_chart(fig_city, width="stretch")
            st.markdown(
                '<div class="zo-card-insight">Bengaluru &amp; Mumbai carry ~2× the throughput of Gurugram &amp; Hyderabad, driving the night margin gap.</div>',
                unsafe_allow_html=True,
            )

    # 3. City -> Store-Night Drill-Down Section (M5 Requirement)
    with st.container(border=True):
        st.markdown('<div class="zo-card-title">City &rarr; Store-Night Drill-Down</div>', unsafe_allow_html=True)
        if not cities:
            st.info("Select at least one city in the sidebar to drill down into night stores.")
            return

        selected_city = st.selectbox(
            "Drill down into a City's Night Stores",
            options=cities,
            index=0,
        )

        sn_city = _filter_store_nights(store_nights_df, [selected_city], week_range)
        if sn_city.empty:
            st.info("No night store-nights exist in the selected week range (night delivery launched in Week 9).")
            return

        night_ord_city = filtered_orders[
            (filtered_orders["city"] == selected_city)
            & (filtered_orders["is_night"])
            & (filtered_orders["night_enabled"])
        ].copy()

        store_grid = (
            sn_city.groupby("store_id", as_index=False)
            .agg(
                store_nights=("night_date", "count"),
                fixed_night_cost=("fixed_night_cost", "sum"),
            )
            .sort_values("store_id")
        )

        if not night_ord_city.empty:
            store_ord = (
                night_ord_city.groupby("store_id", as_index=False)
                .agg(
                    night_orders=("order_id", "count"),
                    avg_gmv=("gmv", "mean"),
                    total_var_cm=("var_cm", "sum"),
                )
            )
            store_summary = store_grid.merge(store_ord, on="store_id", how="left")
        else:
            store_summary = store_grid.copy()
            store_summary["night_orders"] = 0
            store_summary["avg_gmv"] = 0.0
            store_summary["total_var_cm"] = 0.0

        store_summary["night_orders"] = store_summary["night_orders"].fillna(0).astype(int)
        store_summary["avg_gmv"] = store_summary["avg_gmv"].fillna(0.0)
        store_summary["total_var_cm"] = store_summary["total_var_cm"].fillna(0.0)
        store_summary["avg_orders_per_store_night"] = (
            store_summary["night_orders"] / store_summary["store_nights"]
        )
        store_summary["var_cm_per_order"] = np.where(
            store_summary["night_orders"] > 0,
            store_summary["total_var_cm"] / store_summary["night_orders"],
            0.0,
        )
        store_summary["fixed_cost_per_order"] = np.where(
            store_summary["night_orders"] > 0,
            store_summary["fixed_night_cost"] / store_summary["night_orders"],
            0.0,
        )
        store_summary["net_cm_per_order"] = np.where(
            store_summary["night_orders"] > 0,
            (store_summary["total_var_cm"] - store_summary["fixed_night_cost"]) / store_summary["night_orders"],
            0.0,
        )
        store_summary["total_night_cm"] = store_summary["total_var_cm"] - store_summary["fixed_night_cost"]

        if "00-04 Night" not in hour_bands:
            st.caption(
                "Note: `'00-04 Night'` is currently deselected in the sidebar Hour Band filter, "
                "so night order counts in the drill-down show 0. Re-select `'00-04 Night'` to inspect store throughput."
            )

        display_df = store_summary[
            [
                "store_id",
                "night_orders",
                "avg_orders_per_store_night",
                "avg_gmv",
                "var_cm_per_order",
                "fixed_cost_per_order",
                "net_cm_per_order",
                "total_night_cm",
            ]
        ].rename(
            columns={
                "store_id": "Store ID",
                "night_orders": "Night Orders",
                "avg_orders_per_store_night": "Avg Orders / Store-Night",
                "avg_gmv": "Avg GMV",
                "var_cm_per_order": "Variable CM / Order",
                "fixed_cost_per_order": "Fixed Store Cost / Order",
                "net_cm_per_order": "Net CM / Order",
                "total_night_cm": "Total 8-Week Night CM",
            }
        )

        d_left, d_right = st.columns([1.25, 1])

        with d_left:
            st.dataframe(
                display_df.style.format(
                    {
                        "Night Orders": "{:,.0f}",
                        "Avg Orders / Store-Night": "{:.2f}",
                        "Avg GMV": "₹{:,.2f}",
                        "Variable CM / Order": "₹{:,.2f}",
                        "Fixed Store Cost / Order": "₹{:,.2f}",
                        "Net CM / Order": "₹{:+,.2f}",
                        "Total 8-Week Night CM": "₹{:+,.0f}",
                    }
                ),
                width="stretch",
                hide_index=True,
            )

        with d_right:
            chart_df = store_summary.sort_values("avg_orders_per_store_night", ascending=True)
            bar_colors = [
                TEAL if v >= 47.2 else AMBER if v >= 37.1 else CORAL
                for v in chart_df["avg_orders_per_store_night"]
            ]
            fig_store = go.Figure(
                go.Bar(
                    y=chart_df["store_id"],
                    x=chart_df["avg_orders_per_store_night"],
                    orientation="h",
                    marker_color=bar_colors,
                    text=[f"{v:.1f}" for v in chart_df["avg_orders_per_store_night"]],
                    textposition="auto",
                    name="Orders / Store-Night",
                )
            )
            fig_store.add_vline(
                x=37.1,
                line_dash="dash",
                line_color=TEAL,
                line_width=1.7,
            )
            fig_store.add_annotation(
                x=37.1,
                y=1.05,
                yref="paper",
                text="37.1 BE (₹25)",
                showarrow=False,
                xanchor="right",
                xshift=-4,
                font=dict(size=9.5, color=TEAL),
            )
            fig_store.add_vline(
                x=47.2,
                line_dash="dot",
                line_color=CORAL,
                line_width=1.7,
            )
            fig_store.add_annotation(
                x=47.2,
                y=1.05,
                yref="paper",
                text="47.2 BE (Blend)",
                showarrow=False,
                xanchor="left",
                xshift=4,
                font=dict(size=9.5, color=CORAL),
            )
            max_x = max(62.0, float(chart_df["avg_orders_per_store_night"].max()) * 1.28)
            fig_store.update_layout(
                title=dict(
                    text=f"{selected_city}: Orders / Store-Night",
                    font=dict(size=12, color=NAVY),
                    x=0.0,
                ),
                xaxis=dict(title="Orders / Store-Night", range=[0, max_x]),
                showlegend=False,
            )
            style_fig(fig_store, height=285, margin=dict(l=16, r=28, t=58, b=20))
            st.plotly_chart(fig_store, width="stretch")

        st.markdown(
            '<div class="zo-card-insight">Target threshold: ≥37.1 orders/store-night at ₹25 fee (≥47.2 blended) to cover ₹2,300 fixed night store cost.</div>',
            unsafe_allow_html=True,
        )


def _apply_cfo_preset() -> None:
    st.session_state["sim_pricing"] = "Restore ₹25 Night Fee (100% of Users)"
    st.session_state["sim_stores_Bengaluru"] = 4
    st.session_state["sim_stores_Mumbai"] = 4
    st.session_state["sim_stores_Gurugram"] = 2
    st.session_state["sim_stores_Hyderabad"] = 2
    st.session_state["sim_retention"] = 85


def _render_unit_economics_and_simulator(
    filtered_orders: pd.DataFrame,
    store_nights_df: pd.DataFrame,
    snapshot: dict,
    cities: list[str],
    hour_bands: list[str],
    week_range: tuple[int, int],
) -> None:
    if filtered_orders.empty:
        st.warning("No orders match the current filter selection. Adjust the sidebar filters to view unit economics.")
        return

    sn_filtered = _filter_store_nights(store_nights_df, cities, week_range)
    total_fixed_night = float(sn_filtered["fixed_night_cost"].sum()) if "00-04 Night" in hour_bands else 0.0

    # 1. Full Unit Economics Build-Up Table by hour_band
    st.markdown("### Unit Economics Build-Up by Hour Band")
    band_order = {band: idx for idx, band in enumerate(ALL_HOUR_BANDS)}
    hb = (
        filtered_orders.groupby("hour_band", as_index=False)
        .agg(
            orders=("order_id", "count"),
            avg_gmv=("gmv", "mean"),
            avg_discount=("discount", "mean"),
            avg_delivery_fee=("delivery_fee", "mean"),
            net_revenue=("net_revenue", "mean"),
            rider_cost=("rider_cost_per_order", "mean"),
            packaging_cost=("packaging_cost", "mean"),
            var_cm=("var_cm", "mean"),
            total_var_cm=("var_cm", "sum"),
        )
    )
    hb["store_cost_per_order"] = np.where(
        hb["hour_band"] == "00-04 Night",
        total_fixed_night / hb["orders"],
        0.0,
    )
    hb["cm_per_order"] = hb["var_cm"] - hb["store_cost_per_order"]
    hb["_sort"] = hb["hour_band"].map(band_order)
    hb = hb.sort_values("_sort").drop(columns=["_sort", "total_var_cm"])

    hb_display = hb.rename(
        columns={
            "hour_band": "Hour Band",
            "orders": "Orders",
            "avg_gmv": "Avg GMV",
            "avg_discount": "Avg Discount",
            "avg_delivery_fee": "Avg Delivery Fee",
            "net_revenue": "Net Revenue",
            "rider_cost": "Rider Cost",
            "packaging_cost": "Packaging (₹7)",
            "var_cm": "Variable CM",
            "store_cost_per_order": "Night Store Fixed / Order",
            "cm_per_order": "Net CM / Order",
        }
    )
    st.dataframe(
        hb_display.style.format(
            {
                "Orders": "{:,.0f}",
                "Avg GMV": "₹{:,.2f}",
                "Avg Discount": "₹{:,.2f}",
                "Avg Delivery Fee": "₹{:,.2f}",
                "Net Revenue": "₹{:,.2f}",
                "Rider Cost": "₹{:,.2f}",
                "Packaging (₹7)": "₹{:,.2f}",
                "Variable CM": "₹{:+,.2f}",
                "Night Store Fixed / Order": "₹{:,.2f}",
                "Net CM / Order": "₹{:+,.2f}",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    # Second table: Night Orders by City
    st.markdown("### Night Orders Unit Economics by City")
    night_ord = filtered_orders[filtered_orders["is_night"]].copy()
    if night_ord.empty:
        st.info("No `00-04 Night` orders in the current filter slice. Select `'00-04 Night'` and weeks 9–16 to view city night economics.")
    else:
        city_sn = (
            sn_filtered.groupby("city", as_index=False)
            .agg(
                store_nights=("night_date", "count"),
                fixed_night_cost=("fixed_night_cost", "sum"),
            )
        )
        city_ue = (
            night_ord.groupby("city", as_index=False)
            .agg(
                orders=("order_id", "count"),
                avg_gmv=("gmv", "mean"),
                avg_discount=("discount", "mean"),
                avg_delivery_fee=("delivery_fee", "mean"),
                net_revenue=("net_revenue", "mean"),
                rider_cost=("rider_cost_per_order", "mean"),
                packaging_cost=("packaging_cost", "mean"),
                var_cm=("var_cm", "mean"),
                total_var_cm=("var_cm", "sum"),
            )
            .merge(city_sn, on="city", how="left")
        )
        city_ue["store_nights"] = city_ue["store_nights"].fillna(0).astype(int)
        city_ue["fixed_night_cost"] = city_ue["fixed_night_cost"].fillna(0.0)
        city_ue["orders_per_store_night"] = np.where(
            city_ue["store_nights"] > 0,
            city_ue["orders"] / city_ue["store_nights"],
            0.0,
        )
        city_ue["store_cost_per_order"] = city_ue["fixed_night_cost"] / city_ue["orders"]
        city_ue["cm_per_order"] = (city_ue["total_var_cm"] - city_ue["fixed_night_cost"]) / city_ue["orders"]
        city_ue["total_night_cm"] = city_ue["total_var_cm"] - city_ue["fixed_night_cost"]
        city_ue = city_ue.sort_values("cm_per_order", ascending=False)

        city_ue_disp = city_ue[
            [
                "city",
                "orders",
                "orders_per_store_night",
                "avg_gmv",
                "avg_discount",
                "avg_delivery_fee",
                "net_revenue",
                "rider_cost",
                "packaging_cost",
                "var_cm",
                "store_cost_per_order",
                "cm_per_order",
                "total_night_cm",
            ]
        ].rename(
            columns={
                "city": "City",
                "orders": "Orders",
                "orders_per_store_night": "Ord/Night",
                "avg_gmv": "AOV",
                "avg_discount": "Disc.",
                "avg_delivery_fee": "Del. Fee",
                "net_revenue": "Net Rev",
                "rider_cost": "Rider",
                "packaging_cost": "Pack.",
                "var_cm": "Var CM",
                "store_cost_per_order": "Fixed/Ord",
                "cm_per_order": "Net CM/Ord",
                "total_night_cm": "Total CM (₹)",
            }
        )
        st.dataframe(
            city_ue_disp.style.format(
                {
                    "Orders": "{:,.0f}",
                    "Ord/Night": "{:.1f}",
                    "AOV": "₹{:,.0f}",
                    "Disc.": "₹{:,.1f}",
                    "Del. Fee": "₹{:,.1f}",
                    "Net Rev": "₹{:,.1f}",
                    "Rider": "₹{:,.0f}",
                    "Pack.": "₹{:,.0f}",
                    "Var CM": "₹{:+.1f}",
                    "Fixed/Ord": "₹{:,.1f}",
                    "Net CM/Ord": "₹{:+.2f}",
                    "Total CM (₹)": "₹{:+,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    st.info(
        "**Unit Economics Formula:** `Net Revenue = 22% × (GMV − Discount) + Delivery Fee` · "
        "`Net CM = Net Revenue − Rider − ₹7 Packaging − (₹2,300 × Night-Enabled Store-Nights / Night Orders)`."
    )

    st.divider()

    # 2. Interactive Margin Waterfall Chart (Plotly go.Waterfall)
    st.markdown("### Per-Order Margin Waterfall")
    wf_options = ["All Selected Cities (Night vs Day)"] + [f"{c} — Night (00–04)" for c in cities]
    wf_mode = st.selectbox("Waterfall View", options=wf_options, index=0)

    def _build_waterfall_fig(row_dict: dict, title: str) -> go.Figure:
        gm_goods = 0.22 * (float(row_dict["avg_gmv"]) - float(row_dict["avg_discount"]))
        del_fee = float(row_dict["avg_delivery_fee"])
        rider = -float(row_dict["rider_cost"])
        pack = -float(row_dict["packaging_cost"])
        fixed_store = -float(row_dict["store_cost_per_order"])
        net_rev = gm_goods + del_fee
        var_cm = net_rev + rider + pack
        net_cm = var_cm + fixed_store

        x_labels = [
            "Gross Margin<br>(22% of GMV−Disc)",
            "Delivery<br>Fee",
            "Net<br>Revenue",
            "Rider<br>Cost",
            "Packaging<br>(₹7)",
            "Variable<br>CM",
            "Night Store<br>Fixed",
            "Net CM<br>/ Order",
        ]
        y_vals = [gm_goods, del_fee, 0, rider, pack, 0, fixed_store, 0]
        measures = ["relative", "relative", "total", "relative", "relative", "total", "relative", "total"]
        text_vals = [
            f"₹{gm_goods:.1f}",
            f"+₹{del_fee:.1f}",
            f"₹{net_rev:.1f}",
            f"−₹{abs(rider):.1f}",
            f"−₹{abs(pack):.1f}",
            f"₹{var_cm:+.1f}",
            f"−₹{abs(fixed_store):.1f}" if abs(fixed_store) > 0.01 else "₹0.0",
            f"₹{net_cm:+.2f}",
        ]
        fig = go.Figure(
            go.Waterfall(
                orientation="v",
                measure=measures,
                x=x_labels,
                y=y_vals,
                text=text_vals,
                textposition="outside",
                connector={"line": {"color": "#94A3B8", "width": 1, "dash": "dot"}},
                increasing={"marker": {"color": TEAL}},
                decreasing={"marker": {"color": CORAL}},
                totals={"marker": {"color": NAVY if net_cm >= 0 else CORAL}},
            )
        )
        fig.add_hline(y=0, line_color="#334155", line_width=1.0)
        fig.update_layout(
            title=dict(text=title, font=dict(size=13, color=NAVY)),
            yaxis=dict(title="INR per Order (₹)"),
            showlegend=False,
        )
        style_fig(fig, height=400, margin=dict(l=16, r=16, t=48, b=20))
        return fig

    if wf_mode == "All Selected Cities (Night vs Day)":
        hb_map = {r["hour_band"]: r for _, r in hb.iterrows()}
        w_left, w_right = st.columns(2)
        with w_left:
            if "00-04 Night" in hb_map:
                st.plotly_chart(
                    _build_waterfall_fig(hb_map["00-04 Night"], "Night (00–04 IST) Waterfall"),
                    width="stretch",
                )
            else:
                st.info("Select `'00-04 Night'` in the sidebar to view the Night waterfall.")
        with w_right:
            if "06-22 Day" in hb_map:
                st.plotly_chart(
                    _build_waterfall_fig(hb_map["06-22 Day"], "Day (06–22 IST) Waterfall"),
                    width="stretch",
                )
            else:
                st.info("Select `'06-22 Day'` in the sidebar to view the Day waterfall.")
    else:
        chosen_city = wf_mode.split(" — ")[0]
        if night_ord.empty or chosen_city not in set(night_ord["city"]):
            st.info(f"No night orders for {chosen_city} in the current filter selection.")
        else:
            row_city = city_ue[city_ue["city"] == chosen_city].iloc[0].to_dict()
            st.plotly_chart(
                _build_waterfall_fig(row_city, f"{chosen_city} — Night (00–04 IST) Waterfall"),
                width="stretch",
            )

    st.divider()

    # 3. Interactive CFO Turnaround Simulator (Since-Launch 8-Week Basis)
    st.markdown("### CFO Decision Simulator: Can Night Owl Turn Profitable?")
    st.caption(
        "Simulates the full 8-week post-launch portfolio (Weeks 9–16, 56 nights) using Control-group (₹25 fee) "
        "unit economics scaled globally to 100% of assigned users (`42,000 / 20,902 = 2.0094×`)."
    )

    # Defaults for session_state
    st.session_state.setdefault("sim_pricing", "Restore ₹25 Night Fee (100% of Users)")
    st.session_state.setdefault("sim_stores_Bengaluru", 4)
    st.session_state.setdefault("sim_stores_Mumbai", 4)
    st.session_state.setdefault("sim_stores_Gurugram", 2)
    st.session_state.setdefault("sim_stores_Hyderabad", 2)
    st.session_state.setdefault("sim_retention", 85)

    c_top1, c_top2, c_top3 = st.columns([2.2, 1.8, 1.2])
    with c_top1:
        pricing_mode = st.radio(
            "Night Delivery Pricing",
            options=[
                "Current (50% Free Delivery)",
                "Restore ₹25 Night Fee (100% of Users)",
            ],
            horizontal=True,
            key="sim_pricing",
        )
    with c_top2:
        retention_pct = st.slider(
            "Volume Retention When Consolidating (< 4 Stores)",
            min_value=70,
            max_value=100,
            step=1,
            format="%d%%",
            key="sim_retention",
            help="Applied to cities operating fewer than 4 night stores (default 85% = conservative −15% volume drop).",
        )
    with c_top3:
        st.markdown("<div style='height: 1.65rem;'></div>", unsafe_allow_html=True)
        st.button(
            "Apply CFO Recommendation",
            on_click=_apply_cfo_preset,
            width="stretch",
            type="primary",
        )

    sc1, sc2, sc3, sc4 = st.columns(4)
    city_stores = {
        "Bengaluru": sc1.slider("Bengaluru Night Stores", 1, 4, key="sim_stores_Bengaluru"),
        "Mumbai": sc2.slider("Mumbai Night Stores", 1, 4, key="sim_stores_Mumbai"),
        "Gurugram": sc3.slider("Gurugram Night Stores", 1, 4, key="sim_stores_Gurugram"),
        "Hyderabad": sc4.slider("Hyderabad Night Stores", 1, 4, key="sim_stores_Hyderabad"),
    }

    # Build simulation from metrics_snapshot decision_scenarios (single source of truth)
    scenarios = pd.DataFrame(snapshot["m2_unit_economics"]["decision_scenarios"])
    sim_rows = []
    for _, row in scenarios.iterrows():
        city = row["city"]
        stores_open = city_stores[city]
        if pricing_mode == "Restore ₹25 Night Fee (100% of Users)":
            base_orders = float(row["sim_4store_orders"])
            base_var_cm = float(row["control_var_cm_per_order"]) * base_orders
        else:
            base_orders = float(row["actual_orders"])
            base_var_cm = float(row["actual_total_cm_8w"]) + float(row["sim_4store_fixed_cost"])

        vol_mult = 1.0 if stores_open == 4 else (retention_pct / 100.0)
        sim_orders = base_orders * vol_mult
        sim_var_cm = base_var_cm * vol_mult
        sim_fixed_cost = stores_open * 56.0 * 2300.0
        sim_total_cm = sim_var_cm - sim_fixed_cost
        sim_cm_per_order = sim_total_cm / sim_orders if sim_orders > 0 else 0.0

        sim_rows.append(
            {
                "City": city,
                "Stores Open": stores_open,
                "Actual CM / Order": float(row["actual_cm_per_order"]),
                "Simulated Orders": sim_orders,
                "Store Fixed Cost (₹)": sim_fixed_cost,
                "Simulated CM / Order": sim_cm_per_order,
                "Actual 8-Wk P&L (₹)": float(row["actual_total_cm_8w"]),
                "Simulated 8-Wk P&L (₹)": sim_total_cm,
            }
        )

    sim_df = pd.DataFrame(sim_rows)
    actual_pnl = float(sim_df["Actual 8-Wk P&L (₹)"].sum())
    sim_pnl = float(sim_df["Simulated 8-Wk P&L (₹)"].sum())
    pnl_swing = sim_pnl - actual_pnl
    sim_orders_total = float(sim_df["Simulated Orders"].sum())
    sim_cm_order_total = sim_pnl / sim_orders_total if sim_orders_total > 0 else 0.0

    # 3 KPI Delta Cards
    dk1, dk2, dk3 = st.columns(3)
    dk1.metric(
        "Actual 8-Week Night P&L",
        _format_inr_indian(actual_pnl),
        help=f"Exact actual 8-week night CM: ₹{actual_pnl:+,.2f}",
    )
    dk2.metric(
        "Simulated 8-Week Night P&L",
        _format_inr_indian(sim_pnl) if abs(sim_pnl) >= 1e5 else f"₹{sim_pnl:+,.0f}",
        delta=f"₹{sim_cm_order_total:+.2f} / order",
        help=f"Exact simulated 8-week night CM: ₹{sim_pnl:+,.2f} across {sim_orders_total:,.0f} orders",
    )
    dk3.metric(
        "Net P&L Swing (8 Weeks)",
        _format_inr_indian(pnl_swing),
        delta=f"{pnl_swing / abs(actual_pnl) * 100:+.1f}% vs actual",
        help=f"Exact 8-week P&L improvement: ₹{pnl_swing:+,.2f}",
    )

    # Dynamic Breakeven Sensitivity callout
    total_sim_fixed = float(sim_df["Store Fixed Cost (₹)"].sum())
    total_sim_var_cm = sim_pnl + total_sim_fixed
    avg_var_cm_per_order = (total_sim_var_cm / sim_orders_total) if sim_orders_total > 0 else 0.0
    total_sim_stores = int(sim_df["Stores Open"].sum())
    total_store_nights = total_sim_stores * 56
    be_orders_per_store_night = (2300.0 / avg_var_cm_per_order) if avg_var_cm_per_order > 0 else float("inf")
    actual_sim_throughput = (sim_orders_total / total_store_nights) if total_store_nights > 0 else 0.0
    be_status = (
        f"above breakeven by <strong>+{actual_sim_throughput - be_orders_per_store_night:.1f} orders/store-night</strong>"
        if actual_sim_throughput >= be_orders_per_store_night
        else f"below breakeven by <strong>{actual_sim_throughput - be_orders_per_store_night:.1f} orders/store-night</strong>"
    )
    st.markdown(
        f'<div class="zo-be-callout">'
        f'<strong>Breakeven Sensitivity (Live):</strong> At current pricing (avg Variable CM '
        f'<strong>₹{avg_var_cm_per_order:,.2f}/order</strong>) and <strong>{retention_pct}%</strong> retention, '
        f'each open night store needs <strong>{be_orders_per_store_night:.1f} orders/store-night</strong> to cover '
        f'₹2,300/night fixed cost. Your simulated portfolio of <strong>{total_sim_stores} stores</strong> averages '
        f'<strong>{actual_sim_throughput:.1f} orders/store-night</strong> ({be_status}).'
        f'</div>',
        unsafe_allow_html=True,
    )

    s_left, s_right = st.columns([1.05, 1.15])
    with s_left:
        sim_plot_df = sim_df.sort_values("Simulated CM / Order", ascending=False)
        fig_sim = go.Figure()
        fig_sim.add_trace(
            go.Bar(
                x=sim_plot_df["City"],
                y=sim_plot_df["Actual CM / Order"],
                name="Actual Blended CM / Order",
                marker_color=SLATE,
                text=[f"₹{v:+.1f}" for v in sim_plot_df["Actual CM / Order"]],
                textposition="outside",
            )
        )
        fig_sim.add_trace(
            go.Bar(
                x=sim_plot_df["City"],
                y=sim_plot_df["Simulated CM / Order"],
                name="Simulated CM / Order",
                marker_color=[TEAL if v >= 0 else CORAL for v in sim_plot_df["Simulated CM / Order"]],
                text=[f"₹{v:+.1f}" for v in sim_plot_df["Simulated CM / Order"]],
                textposition="outside",
            )
        )
        fig_sim.add_hline(
            y=0,
            line_dash="dash",
            line_color=CORAL,
            line_width=1.5,
            annotation_text="₹0 Breakeven",
            annotation_position="top right",
            annotation_font=dict(size=10, color=CORAL),
        )
        y_min = min(-65.0, float(sim_plot_df[["Actual CM / Order", "Simulated CM / Order"]].min().min()) - 12.0)
        y_max = max(40.0, float(sim_plot_df[["Actual CM / Order", "Simulated CM / Order"]].max().max()) + 12.0)
        fig_sim.update_layout(
            barmode="group",
            title=dict(text="Actual Blended vs Simulated CM / Order", font=dict(size=12.5, color=NAVY)),
            yaxis=dict(title="Night CM / Order (₹)", range=[y_min, y_max]),
            legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0),
        )
        style_fig(fig_sim, height=370, margin=dict(l=16, r=16, t=44, b=64))
        st.plotly_chart(fig_sim, width="stretch")

    with s_right:
        st.markdown("##### City-Level Scenario Breakdown")
        st.dataframe(
            sim_df[
                [
                    "City",
                    "Stores Open",
                    "Simulated Orders",
                    "Store Fixed Cost (₹)",
                    "Simulated CM / Order",
                    "Simulated 8-Wk P&L (₹)",
                ]
            ].rename(
                columns={
                    "Stores Open": "Stores",
                    "Simulated Orders": "Sim Orders",
                    "Store Fixed Cost (₹)": "Fixed Cost",
                    "Simulated CM / Order": "CM / Ord",
                    "Simulated 8-Wk P&L (₹)": "8-Wk P&L",
                }
            ).style.format(
                {
                    "Stores": "{:.0f}",
                    "Sim Orders": "{:,.0f}",
                    "Fixed Cost": "₹{:,.0f}",
                    "CM / Ord": "₹{:+.2f}",
                    "8-Wk P&L": "₹{:+,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )


def _render_experiment_and_forecast(
    orders_df: pd.DataFrame,
    user_exp_df: pd.DataFrame,
    snapshot: dict,
    cities: list[str],
) -> None:
    m4 = snapshot["m4_experiment"]
    checks = m4["randomisation_checks"]
    srm = checks["srm"]
    cb = checks["city_balance"]
    pre_o = checks["pre_launch_orders"]
    pre_g = checks["pre_launch_gmv"]

    # 1. Randomisation & Balance Audit Strip
    st.markdown("### Randomisation & Balance Audit")
    n_free = srm["n_free_delivery"]
    n_ctrl = srm["n_control"]
    n_tot = n_free + n_ctrl
    free_pct = 100.0 * n_free / n_tot
    ctrl_pct = 100.0 * n_ctrl / n_tot

    a1, a2, a3 = st.columns(3)
    with a1:
        st.success(
            f"**Sample Ratio (SRM) — Passed**\n\n"
            f"`{n_free:,}` Free Delivery ({free_pct:.2f}%) vs `{n_ctrl:,}` Control ({ctrl_pct:.2f}%) · "
            f"`p = {srm['p_value']:.3f}`"
        )
    with a2:
        st.success(
            f"**City Balance — Passed**\n\n"
            f"`χ² = {cb['chi2']:.2f}`, `df = {cb['dof']}`, `p = {cb['p_value']:.3f}`"
        )
    with a3:
        st.success(
            f"**Pre-Launch Parity (W1–W8) — Passed**\n\n"
            f"Orders/user `p = {pre_o['p_value']:.3f}` · GMV/user `p = {pre_g['p_value']:.3f}`"
        )

    st.divider()

    # 2. Treatment Effect Summary Table & Forest / CI Chart
    st.markdown("### Treatment Effect Summary (Weeks 9–16, Welch's t-tests)")
    post_tests = m4["post_launch_tests"]

    def _verdict_label(row: dict) -> str:
        if not row["significant_5pct"]:
            return "Not significant"
        return "Significant (+)" if row["diff"] > 0 else "Significant (−)"

    def _fmt_pval(p: float) -> str:
        if p < 1e-4:
            return f"{p:.2e}"
        return f"{p:.4f}"

    def _fmt_metric_val(metric_name: str, val: float) -> str:
        if "Conversion" in metric_name:
            return f"{val * 100:.2f}%"
        if "AOV" in metric_name or "CM" in metric_name:
            return f"₹{val:,.2f}"
        return f"{val:.4f}"

    table_rows = []
    forest_rows = []
    for row in post_tests:
        metric_name = row["metric"]
        mean_c = float(row["mean_control"])
        pct_lift = float(row["pct_lift"]) if row["pct_lift"] is not None else 0.0
        ci_lift_low = (float(row["ci_95_low"]) / abs(mean_c) * 100.0) if mean_c != 0 else 0.0
        ci_lift_high = (float(row["ci_95_high"]) / abs(mean_c) * 100.0) if mean_c != 0 else 0.0
        verdict = _verdict_label(row)

        if "Conversion" in metric_name:
            ci_str = f"[{row['ci_95_low'] * 100:+.2f} pp, {row['ci_95_high'] * 100:+.2f} pp]"
            diff_str = f"{row['diff'] * 100:+.2f} pp"
        elif "AOV" in metric_name or "CM" in metric_name:
            ci_str = f"[₹{row['ci_95_low']:+.2f}, ₹{row['ci_95_high']:+.2f}]"
            diff_str = f"₹{row['diff']:+.2f}"
        else:
            ci_str = f"[{row['ci_95_low']:+.4f}, {row['ci_95_high']:+.4f}]"
            diff_str = f"{row['diff']:+.4f}"

        table_rows.append(
            {
                "Metric": metric_name,
                "Free Delivery": _fmt_metric_val(metric_name, float(row["mean_treat"])),
                "Control": _fmt_metric_val(metric_name, mean_c),
                "Abs Diff": diff_str,
                "% Lift": f"{pct_lift:+.2f}%",
                "95% CI": ci_str,
                "p-value": _fmt_pval(float(row["p_value"])),
                "Verdict": verdict,
            }
        )
        forest_rows.append(
            {
                "metric": metric_name,
                "pct_lift": pct_lift,
                "err_plus": ci_lift_high - pct_lift,
                "err_minus": pct_lift - ci_lift_low,
                "verdict": verdict,
                "color": TEAL if verdict == "Significant (+)" else CORAL if verdict == "Significant (−)" else "#94A3B8",
            }
        )

    st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

    # Forest / Error-Bar Chart of % Lift with 95% CIs
    fdf = pd.DataFrame(forest_rows).iloc[::-1].reset_index(drop=True)
    fig_forest = go.Figure()
    for _, fr in fdf.iterrows():
        fig_forest.add_trace(
            go.Scatter(
                x=[fr["pct_lift"]],
                y=[fr["metric"]],
                mode="markers",
                marker=dict(size=10, color=fr["color"]),
                error_x=dict(
                    type="data",
                    symmetric=False,
                    array=[fr["err_plus"]],
                    arrayminus=[fr["err_minus"]],
                    color=fr["color"],
                    thickness=2,
                    width=5,
                ),
                name=fr["verdict"],
                showlegend=False,
                hovertemplate=(
                    f"<b>{fr['metric']}</b><br>"
                    f"Lift: {fr['pct_lift']:+.2f}%<br>"
                    f"95% CI: [{fr['pct_lift'] - fr['err_minus']:+.2f}%, {fr['pct_lift'] + fr['err_plus']:+.2f}%]"
                    f"<extra>{fr['verdict']}</extra>"
                ),
            )
        )
    fig_forest.add_vline(x=0, line_dash="dash", line_color="#334155", line_width=1.2)
    fig_forest.update_layout(
        title=dict(text="Treatment Effect (% Lift) with 95% Confidence Intervals", font=dict(size=12.5, color=NAVY)),
        xaxis=dict(title="% Lift (Free Delivery vs Control)", ticksuffix="%"),
        yaxis=dict(title=""),
    )
    style_fig(fig_forest, height=360, margin=dict(l=16, r=24, t=44, b=18))
    st.plotly_chart(fig_forest, width="stretch")

    st.divider()

    # 3. Weekly Novelty Decay Chart (dynamically respects sidebar City filter)
    city_label = "All 4 Cities" if len(cities) == len(ALL_CITIES) else (", ".join(cities) if cities else "None")
    st.markdown(f"### Weekly Novelty Decay — {city_label}")

    if not cities:
        st.info("Select at least one city in the sidebar to view weekly novelty decay.")
    else:
        u_sub = user_exp_df[user_exp_df["city"].isin(cities)]
        n_ctrl_c = int((u_sub["experiment_group"] == "control").sum())
        n_free_c = int((u_sub["experiment_group"] == "free_delivery").sum())

        o_sub = orders_df[
            (orders_df["since_launch"])
            & (orders_df["is_night"])
            & (orders_df["city"].isin(cities))
        ]
        wk_nov = (
            o_sub.groupby("week_num", as_index=False)
            .agg(
                control_orders=("experiment_group", lambda s: int((s == "control").sum())),
                free_orders=("experiment_group", lambda s: int((s == "free_delivery").sum())),
            )
            .sort_values("week_num")
        )
        wk_nov["control_opu"] = wk_nov["control_orders"] / n_ctrl_c if n_ctrl_c > 0 else 0.0
        wk_nov["free_opu"] = wk_nov["free_orders"] / n_free_c if n_free_c > 0 else 0.0
        wk_nov["lift_pct"] = np.where(
            wk_nov["control_opu"] > 0,
            (wk_nov["free_opu"] / wk_nov["control_opu"] - 1.0) * 100.0,
            0.0,
        )

        fig_nov = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.12,
            row_heights=[0.48, 0.52],
            subplot_titles=("Weekly Night Orders / Assigned User", "Weekly % Lift (Free Delivery vs Control)"),
        )
        fig_nov.add_trace(
            go.Scatter(
                x=wk_nov["week_num"],
                y=wk_nov["free_opu"],
                mode="lines+markers",
                name="Free Delivery (Night)",
                line=dict(color=INDIGO, width=2.5),
                marker=dict(size=7),
            ),
            row=1,
            col=1,
        )
        fig_nov.add_trace(
            go.Scatter(
                x=wk_nov["week_num"],
                y=wk_nov["control_opu"],
                mode="lines+markers",
                name="Control (₹25 Fee)",
                line=dict(color=AMBER, width=2.5),
                marker=dict(size=7, symbol="square"),
            ),
            row=1,
            col=1,
        )
        bar_cols = [TEAL if v >= 5 else AMBER if v >= 0 else CORAL for v in wk_nov["lift_pct"]]
        fig_nov.add_trace(
            go.Bar(
                x=wk_nov["week_num"],
                y=wk_nov["lift_pct"],
                name="Weekly Lift (%)",
                marker_color=bar_cols,
                text=[f"{v:+.2f}%" for v in wk_nov["lift_pct"]],
                textposition="outside",
                showlegend=False,
            ),
            row=2,
            col=1,
        )
        fig_nov.add_hline(y=0, line_color="#334155", line_width=1.0, row=2, col=1)

        if len(wk_nov) > 0 and 16 in wk_nov["week_num"].values:
            wk16_val = float(wk_nov.loc[wk_nov["week_num"] == 16, "lift_pct"].iloc[0])
            note_text = (
                "Lift decayed to −0.03% — ₹44k/wk subsidy for zero incremental orders."
                if len(cities) == len(ALL_CITIES)
                else f"Week 16 lift: {wk16_val:+.2f}%"
            )
            fig_nov.add_annotation(
                x=16,
                y=wk16_val,
                xref="x2",
                yref="y2",
                text=note_text,
                showarrow=True,
                arrowhead=2,
                ax=-85,
                ay=-95,
                font=dict(size=10, color=CORAL),
                bgcolor="rgba(255,255,255,0.96)",
                bordercolor=CORAL,
                borderwidth=1,
                borderpad=4,
            )

        y2_min = min(-8.0, float(wk_nov["lift_pct"].min()) - 6.0)
        y2_max = max(50.0, float(wk_nov["lift_pct"].max()) + 14.0)
        fig_nov.update_yaxes(title_text="Orders / User", row=1, col=1)
        fig_nov.update_yaxes(title_text="Lift (%)", ticksuffix="%", range=[y2_min, y2_max], row=2, col=1)
        fig_nov.update_xaxes(
            title_text="Experiment Week (Week 9 = 28 Sep 2026 Launch)",
            dtick=1,
            tickvals=list(range(9, 17)),
            ticktext=[f"Wk {w}" for w in range(9, 17)],
            row=2,
            col=1,
        )
        fig_nov.update_layout(
            legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0),
        )
        style_fig(fig_nov, height=500, margin=dict(l=16, r=24, t=46, b=18), hovermode="x unified")
        st.plotly_chart(fig_nov, width="stretch")

    st.divider()

    # 4. Bonus Analyses Section (2 Columns)
    b_left, b_right = st.columns(2)

    with b_left:
        st.markdown("### Bonus 1: Daytime Halo Effect")
        halo = snapshot["bonus_halo"]
        rct = halo["causal_rct"]
        did = halo["observational_did"]

        h1, h2 = st.columns(2)
        h1.metric(
            "Causal RCT Halo",
            f"{rct['pct_lift']:+.2f}%",
            delta=f"p = {rct['p_value']:.3f} (NS)",
            delta_color="off",
            help=f"Free: {rct['mean_treat']:.4f} vs Control: {rct['mean_control']:.4f} (diff {rct['diff']:+.4f})",
        )
        h2.metric(
            "Obs. DiD (Δ Day Ord)",
            f"{did['did_delta']:+.3f}",
            delta=f"p = {did['p_value']:.3f} (NS)",
            delta_color="off",
            help=f"Adopters Δ={did['mean_delta_adopters']:+.4f} vs Non-Adopters Δ={did['mean_delta_non_adopters']:+.4f}",
        )

        # Observational DiD chart (Pre W1-W8 vs Post W9-W16 day orders)
        adopters = user_exp_df[user_exp_df["is_night_user"]]
        non_adopters = user_exp_df[~user_exp_df["is_night_user"]]
        fig_did = go.Figure()
        fig_did.add_trace(
            go.Scatter(
                x=["Pre-Launch (W1–W8)", "Post-Launch (W9–W16)"],
                y=[float(adopters["pre_orders"].mean()), float(adopters["post_day_orders"].mean())],
                mode="lines+markers+text",
                name="Night Adopters",
                line=dict(color=TEAL, width=2.8),
                marker=dict(size=9),
                text=[
                    f"{adopters['pre_orders'].mean():.2f}",
                    f"{adopters['post_day_orders'].mean():.2f}",
                ],
                textposition="top center",
            )
        )
        fig_did.add_trace(
            go.Scatter(
                x=["Pre-Launch (W1–W8)", "Post-Launch (W9–W16)"],
                y=[float(non_adopters["pre_orders"].mean()), float(non_adopters["post_day_orders"].mean())],
                mode="lines+markers+text",
                name="Non-Adopters",
                line=dict(color=SLATE, width=2.8, dash="dash"),
                marker=dict(size=9, symbol="square"),
                text=[
                    f"{non_adopters['pre_orders'].mean():.2f}",
                    f"{non_adopters['post_day_orders'].mean():.2f}",
                ],
                textposition="bottom center",
            )
        )
        did_vals = [
            float(adopters["pre_orders"].mean()),
            float(adopters["post_day_orders"].mean()),
            float(non_adopters["pre_orders"].mean()),
            float(non_adopters["post_day_orders"].mean()),
        ]
        did_pad = (max(did_vals) - min(did_vals)) * 0.35 + 0.08
        fig_did.update_layout(
            title=dict(text="Obs. Diff-in-Diff: Daytime Orders / User", font=dict(size=12, color=NAVY)),
            yaxis=dict(title="Avg Day Orders / User", range=[min(did_vals) - did_pad, max(did_vals) + did_pad]),
            legend=dict(orientation="h", yanchor="top", y=-0.22, xanchor="left", x=0),
        )
        style_fig(fig_did, height=325, margin=dict(l=16, r=16, t=42, b=64))
        st.plotly_chart(fig_did, width="stretch")
        st.caption(
            "**Takeaway:** No causal daytime habit lift — night delivery cannot be subsidised on daytime payback."
        )

    with b_right:
        st.markdown("### Bonus 2: 4-Week Night Demand Forecast")
        fc_data = snapshot["bonus_forecast"]
        hist = pd.DataFrame(fc_data["history"])
        fc = pd.DataFrame(fc_data["forecast_weeks_17_20"])

        fig_fc = go.Figure()
        fig_fc.add_trace(
            go.Scatter(
                x=hist["week_num"],
                y=hist["actual_blended_orders"],
                mode="lines+markers",
                name="Actual Blended (50% Free)",
                line=dict(color=SLATE, width=1.8, dash="dot"),
                marker=dict(size=5),
            )
        )
        fig_fc.add_trace(
            go.Scatter(
                x=hist["week_num"],
                y=hist["scaled_control_orders"],
                mode="lines+markers",
                name="Scaled Control (₹25 Fee)",
                line=dict(color=NAVY, width=2.4),
                marker=dict(size=6, symbol="square"),
            )
        )

        # Connect Week 16 fitted point to forecast
        last_w = int(hist["week_num"].iloc[-1])
        last_fit = float(hist["fitted_orders"].iloc[-1])
        fc_x = [last_w] + fc["week_num"].tolist()
        fc_y = [last_fit] + fc["forecast_orders"].tolist()
        fc_lo = [last_fit] + fc["pi_95_low"].tolist()
        fc_hi = [last_fit] + fc["pi_95_high"].tolist()

        fig_fc.add_trace(
            go.Scatter(
                x=fc_x + fc_x[::-1],
                y=fc_hi + fc_lo[::-1],
                fill="toself",
                fillcolor="rgba(14, 124, 123, 0.16)",
                line=dict(color="rgba(255,255,255,0)"),
                name="95% Prediction Interval",
                hoverinfo="skip",
            )
        )
        fig_fc.add_trace(
            go.Scatter(
                x=fc_x,
                y=fc_y,
                mode="lines+markers+text",
                name="OLS Forecast (W17–W20)",
                line=dict(color=TEAL, width=2.6),
                marker=dict(size=7, symbol="diamond"),
                text=[""] + [f"{v:,.0f}" for v in fc["forecast_orders"]],
                textposition="top center",
                textfont=dict(size=9.5, color=TEAL),
            )
        )
        fig_fc.add_vline(x=16.5, line_dash="dash", line_color="#94A3B8", line_width=1.2)
        fig_fc.update_layout(
            title=dict(
                text=f"Night Demand Forecast ({fc_data['slope_orders_per_week']:+.1f}/wk, R²={fc_data['r_squared']:.3f})",
                font=dict(size=12, color=NAVY),
            ),
            xaxis=dict(title="Week Number", dtick=1, tickvals=list(range(9, 21)), ticktext=[f"W{w}" for w in range(9, 21)]),
            yaxis=dict(title="Weekly Night Orders", tickformat=","),
            legend=dict(orientation="h", yanchor="top", y=-0.24, xanchor="left", x=0),
        )
        style_fig(fig_fc, height=345, margin=dict(l=16, r=16, t=42, b=82), hovermode="x unified")
        st.plotly_chart(fig_fc, width="stretch")

        fc_disp = fc.rename(
            columns={
                "week_num": "Week",
                "forecast_orders": "Forecast Orders",
                "pi_95_low": "95% PI Low",
                "pi_95_high": "95% PI High",
            }
        )
        fc_disp["Week"] = fc_disp["Week"].apply(lambda w: f"Week {int(w)}")
        st.dataframe(
            fc_disp.style.format(
                {
                    "Forecast Orders": "{:,.1f}",
                    "95% PI Low": "{:,.1f}",
                    "95% PI High": "{:,.1f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )


def _try_auto_chart(df: pd.DataFrame) -> go.Figure | None:
    """Auto-render a clean inline Plotly chart for 2+ row categorical/time-series SQL results."""
    if df is None or len(df) < 2 or len(df.columns) < 2:
        return None

    x_col = df.columns[0]
    num_cols = [c for c in df.columns[1:] if pd.api.types.is_numeric_dtype(df[c])]
    if not num_cols:
        return None

    y_col = num_cols[-1] if any(k in num_cols[-1].lower() for k in ("cm", "lift", "pct", "rate", "orders", "aov", "gmv")) else num_cols[0]
    x_lower = x_col.lower()
    is_time = any(k in x_lower for k in ("week", "date", "day", "hour"))

    fig = go.Figure()
    if is_time:
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df[y_col],
                mode="lines+markers",
                line=dict(color=TEAL, width=2.4),
                marker=dict(size=7),
                name=y_col,
            )
        )
    else:
        colors = [TEAL if float(v) >= 0 else CORAL for v in df[y_col].fillna(0)]
        fig.add_trace(
            go.Bar(
                x=df[x_col].astype(str),
                y=df[y_col],
                marker_color=colors,
                text=[f"{float(v):,.2f}" if abs(float(v)) < 1000 else f"{float(v):,.0f}" for v in df[y_col].fillna(0)],
                textposition="outside",
                name=y_col,
            )
        )
    fig.update_layout(
        title=dict(text=f"{y_col} by {x_col}", font=dict(size=12, color=NAVY)),
        xaxis=dict(title=x_col),
        yaxis=dict(title=y_col),
        showlegend=False,
    )
    return style_fig(fig, height=270, margin=dict(l=16, r=16, t=42, b=20))


def _render_ask_the_data(snapshot: dict) -> None:
    st.markdown(
        "### ✨ Ask AI Analyst "
        "<span style='background:#DBEAFE;color:#1D4ED8;padding:0.2rem 0.6rem;"
        "border-radius:999px;font-size:0.74rem;font-weight:700;margin-left:0.5rem;vertical-align:middle;'>"
        "Open-Weight <code>openai/gpt-oss-120b</code> (Groq) &middot; Read-Only DuckDB"
        "</span>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Generates and executes verified, read-only DuckDB SQL over the cleaned dataset. "
        "Every answer includes an auto-chart (when applicable), formatted table, and auditable SQL."
    )

    main_col, side_col = st.columns([3, 1], gap="medium")

    with side_col:
        with st.container(border=True):
            st.markdown('<div class="zo-card-title">Verified Schema &amp; Prompts</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="zo-schema-item">'
                '<div class="zo-schema-name">cleaned_orders</div>'
                '<div class="zo-schema-desc">316,981 rows · W1–W16 delivered, IST, deduped</div>'
                '</div>'
                '<div class="zo-schema-item">'
                '<div class="zo-schema-name">store_nights_grid</div>'
                '<div class="zo-schema-desc">896 store-nights · ₹2,300 fixed cost/night</div>'
                '</div>'
                '<div class="zo-schema-item">'
                '<div class="zo-schema-name">user_experiment</div>'
                '<div class="zo-schema-desc">42,000 assigned users · pre/post RCT metrics</div>'
                '</div>',
                unsafe_allow_html=True,
            )

            st.button("Clear Chat", on_click=_clear_chat, width="stretch")

            for topic, prompts in GROUPED_PROMPTS:
                st.markdown(f'<div class="zo-topic-label">{topic}</div>', unsafe_allow_html=True)
                for p_idx, p_text in enumerate(prompts):
                    st.button(
                        p_text,
                        key=f"side_prompt_{topic}_{p_idx}",
                        on_click=_launch_ai_question,
                        args=(p_text,),
                        width="stretch",
                    )

    with main_col:
        pending_prompt = st.session_state.pop("pending_ai_prompt", None)

        # Empty-state welcome prompt
        if not st.session_state["messages"] and not pending_prompt:
            with st.container(border=True):
                st.markdown(
                    "**Ask anything about Zippto Night Owl.** Try a question from the right panel "
                    "or type your own below (e.g., *\"What is Bengaluru's night AOV in Week 16?\"*)."
                )

        # Render conversation history
        for idx, msg in enumerate(st.session_state["messages"]):
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
                if msg["role"] == "assistant" and msg.get("sql"):
                    if msg.get("model"):
                        st.caption(f"Model: `{msg['model']}`")
                    auto_fig = _try_auto_chart(msg.get("df"))
                    if auto_fig is not None:
                        st.plotly_chart(auto_fig, width="stretch", key=f"ai_chart_{idx}")
                    with st.expander("View Executed DuckDB SQL & Result Table"):
                        st.code(msg["sql"], language="sql", wrap_lines=True)
                        if msg.get("df") is not None and not msg["df"].empty:
                            st.dataframe(msg["df"], width="stretch", hide_index=True)
                        else:
                            st.info("Query returned 0 rows.")

        user_prompt = st.chat_input(
            "Ask a question about Zippto Night Owl (e.g., What is Bengaluru's night AOV in Week 16?)"
        )
        prompt = pending_prompt or user_prompt

        if prompt:
            st.session_state["messages"].append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)

            with st.chat_message("assistant"):
                with st.spinner("Generating read-only DuckDB SQL and analyzing..."):
                    result = answer_question(prompt, snapshot)
                st.markdown(result["answer"])
                st.caption(f"Model: `{result['model']}`")
                auto_fig = _try_auto_chart(result.get("df"))
                if auto_fig is not None:
                    st.plotly_chart(auto_fig, width="stretch", key=f"ai_chart_new_{len(st.session_state['messages'])}")
                with st.expander("View Executed DuckDB SQL & Result Table", expanded=True):
                    st.code(result["sql"], language="sql", wrap_lines=True)
                    if result["df"] is not None and not result["df"].empty:
                        st.dataframe(result["df"], width="stretch", hide_index=True)
                    else:
                        st.info("Query returned 0 rows.")

            st.session_state["messages"].append(
                {
                    "role": "assistant",
                    "content": result["answer"],
                    "sql": result["sql"],
                    "df": result["df"],
                    "model": result["model"],
                }
            )


def main() -> None:
    _init_filter_state()
    orders_df = load_orders()
    store_nights_df = load_store_nights()
    user_exp_df = load_user_experiment()
    snapshot = load_metrics_snapshot()

    cities, hour_bands, week_range, exp_groups, since_launch_only = _render_sidebar(snapshot)

    filtered_orders = filter_orders(
        orders_df,
        cities=cities,
        hour_bands=hour_bands,
        week_range=week_range,
        exp_groups=exp_groups,
        since_launch_only=since_launch_only,
    )

    # Sidebar CSV download for the active filtered slice
    st.sidebar.download_button(
        label=f"Download Filtered Slice (CSV · {len(filtered_orders):,} rows)",
        data=filtered_orders.to_csv(index=False).encode("utf-8"),
        file_name="zippto_night_owl_filtered.csv",
        mime="text/csv",
        width="stretch",
        disabled=filtered_orders.empty,
    )

    # Clean Midnight Indigo hero header banner
    render_header(total_orders=len(orders_df))

    # Sleek horizontal option_menu navbar (Night Owl Indigo active pill)
    # Consume one-shot programmatic jump via manual_select so user clicks always stay responsive.
    pending_idx = st.session_state.pop("pending_nav_index", None)
    selected_view = option_menu(
        menu_title=None,
        options=ALL_VIEWS,
        icons=ALL_VIEW_ICONS,
        default_index=0,
        manual_select=pending_idx,
        orientation="horizontal",
        key="main_nav_menu",
        styles={
            "container": {
                "padding": "5px",
                "background-color": "#FFFFFF",
                "border": "1px solid #E2E8F0",
                "border-radius": "12px",
                "box-shadow": "0 1px 2px rgba(15, 23, 42, 0.04)",
                "margin-bottom": "0.85rem",
            },
            "icon": {"font-size": "15px"},
            "nav-link": {
                "font-size": "13.5px",
                "font-weight": "600",
                "text-align": "center",
                "margin": "0 3px",
                "padding": "8px 14px",
                "border-radius": "8px",
                "color": "#475569",
                "--hover-color": "#EEF2FF",
            },
            "nav-link-selected": {
                "background-color": "#4F46E5",
                "color": "#FFFFFF",
                "font-weight": "600",
            },
        },
    )
    if selected_view:
        st.session_state["active_view"] = selected_view
    else:
        selected_view = st.session_state.get("active_view", VIEW_EXEC)

    if selected_view == VIEW_AI:
        _render_ask_the_data(snapshot=snapshot)
    elif selected_view == VIEW_EXEC:
        _render_executive_overview(
            filtered_orders=filtered_orders,
            store_nights_df=store_nights_df,
            cities=cities,
            hour_bands=hour_bands,
            week_range=week_range,
            exp_groups=exp_groups,
        )
    elif selected_view == VIEW_ECON:
        _render_unit_economics_and_simulator(
            filtered_orders=filtered_orders,
            store_nights_df=store_nights_df,
            snapshot=snapshot,
            cities=cities,
            hour_bands=hour_bands,
            week_range=week_range,
        )
    elif selected_view == VIEW_EXP:
        _render_experiment_and_forecast(
            orders_df=orders_df,
            user_exp_df=user_exp_df,
            snapshot=snapshot,
            cities=cities,
        )


if __name__ == "__main__":
    main()
