"""Zippto Night Owl Analytics — Streamlit Dashboard (Commit #2: Executive Overview)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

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

# Executive color palette (consistent with report/figures)
NAVY = "#1B365D"
SLATE = "#4A6572"
TEAL = "#0E7C7B"
CORAL = "#C84B31"
AMBER = "#D9822B"
MUTED = "#64748B"

LAUNCH_DATE = pd.Timestamp("2026-08-03")

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle executive styling
st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }
        .verdict-banner {
            background: linear-gradient(90deg, #1B365D 0%, #0E7C7B 100%);
            color: #FFFFFF;
            padding: 0.9rem 1.25rem;
            border-radius: 10px;
            font-size: 1.02rem;
            font-weight: 600;
            letter-spacing: 0.01em;
            margin: 0.4rem 0 1.1rem 0;
            box-shadow: 0 2px 8px rgba(27, 54, 93, 0.12);
        }
        .verdict-label {
            display: inline-block;
            background: rgba(255, 255, 255, 0.18);
            padding: 0.15rem 0.5rem;
            border-radius: 4px;
            font-size: 0.72rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            margin-right: 0.65rem;
            vertical-align: middle;
        }
        .subtle-caption {
            color: #64748B;
            font-size: 0.88rem;
            margin-top: -0.4rem;
            margin-bottom: 0.8rem;
        }
        div[data-testid="stMetric"] {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
            padding: 0.7rem 0.9rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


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


def _render_sidebar() -> tuple[list[str], list[str], tuple[int, int], list[str], bool]:
    st.sidebar.markdown("### Global Filters")
    st.sidebar.caption("Applies dynamically across all dashboard tabs.")

    cities = st.sidebar.multiselect(
        "City",
        options=list(ALL_CITIES),
        default=list(ALL_CITIES),
    )

    hour_bands = st.sidebar.multiselect(
        "Hour Band (IST)",
        options=list(ALL_HOUR_BANDS),
        default=list(ALL_HOUR_BANDS),
    )

    since_launch_only = st.sidebar.toggle(
        "Since Launch Only (W9–16)",
        value=True,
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
            value=(9, 16),
        )

    exp_groups = st.sidebar.multiselect(
        "Experiment Group",
        options=list(ALL_EXP_GROUPS),
        default=list(ALL_EXP_GROUPS),
    )

    st.sidebar.divider()
    st.sidebar.caption(
        "Data source: `data/processed/` (Snappy Parquet & JSON snapshot). "
        "Zero runtime dependency on `data/raw/`."
    )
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

    # 1. Dynamic 6-column KPI Strip
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Delivered Orders", f"{n_orders:,}")
    k2.metric(
        "Net GMV",
        _format_inr_indian(net_gmv_total),
        help=f"Exact Net GMV (after refunds): ₹{net_gmv_total:,.2f}",
    )
    k3.metric("AOV (GMV)", f"₹{aov:,.2f}")
    k4.metric(
        "Net CM / Order",
        f"₹{net_cm_per_order:,.2f}",
        help=(
            f"Var CM/order: ₹{var_cm_per_order:,.2f} | "
            f"Applicable night store fixed cost: ₹{applicable_fixed_cost:,.0f} "
            f"({len(sn_filtered):,} store-nights)"
        ),
    )
    k5.metric("Repeat Rate", f"{repeat_rate_pct:.2f}%")
    k6.metric("On-Time %", f"{on_time_pct:.2f}%")

    # Note when filtering to a single experiment arm with night fixed costs active
    single_arm = len(exp_groups) == 1
    if single_arm and include_night_fixed and applicable_fixed_cost > 0:
        st.caption(
            f"Note: You are viewing only **`{exp_groups[0]}`**. Store fixed costs "
            f"(₹{applicable_fixed_cost:,.0f} across {len(sn_filtered):,} store-nights) are shared across both "
            f"experiment groups, so **Variable CM / Order = ₹{var_cm_per_order:,.2f}** is the cleanest single-arm "
            f"comparison metric (full-store Net CM / Order = ₹{net_cm_per_order:,.2f})."
        )
    elif include_night_fixed and applicable_fixed_cost > 0:
        st.caption(
            f"Fixed night store cost included: **₹{applicable_fixed_cost:,.0f}** "
            f"({len(sn_filtered):,} store-nights × ₹2,300/night). Variable CM / Order: **₹{var_cm_per_order:,.2f}**."
        )

    st.divider()

    # 2. Two Interactive Plotly Charts (side by side)
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("#### Weekly Orders & Net GMV Trend")
        wk_day = (
            filtered_orders[~filtered_orders["is_night"]]
            .groupby("week_num", as_index=False)
            .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
        )
        wk_night = (
            filtered_orders[filtered_orders["is_night"]]
            .groupby("week_num", as_index=False)
            .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"))
        )
        wk_total = (
            filtered_orders.groupby("week_num", as_index=False)
            .agg(net_gmv=("net_gmv", "sum"))
            .sort_values("week_num")
        )

        fig_wk = make_subplots(specs=[[{"secondary_y": True}]])
        if not wk_day.empty:
            fig_wk.add_trace(
                go.Bar(
                    x=wk_day["week_num"],
                    y=wk_day["orders"],
                    name="Day / Late-Eve Orders",
                    marker_color=SLATE,
                    opacity=0.85,
                ),
                secondary_y=False,
            )
        if not wk_night.empty:
            fig_wk.add_trace(
                go.Bar(
                    x=wk_night["week_num"],
                    y=wk_night["orders"],
                    name="Night Orders (00–03 IST)",
                    marker_color=TEAL,
                    opacity=0.9,
                ),
                secondary_y=False,
            )
        fig_wk.add_trace(
            go.Scatter(
                x=wk_total["week_num"],
                y=wk_total["net_gmv"] / 1e5,
                name="Total Net GMV (₹ Lakhs)",
                mode="lines+markers",
                line=dict(color=AMBER, width=2.5),
                marker=dict(size=6),
            ),
            secondary_y=True,
        )

        if week_range[0] < 9 <= week_range[1]:
            fig_wk.add_vline(
                x=8.5,
                line_dash="dash",
                line_color=CORAL,
                line_width=1.8,
                annotation_text="Wk 9: Night Launch (28 Sep 2026)",
                annotation_position="top right",
                annotation_font=dict(size=10, color=CORAL),
            )

        fig_wk.update_layout(
            barmode="stack",
            height=380,
            margin=dict(l=12, r=12, t=24, b=12),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            xaxis=dict(title="Week Number", dtick=1),
            hovermode="x unified",
            template="plotly_white",
        )
        fig_wk.update_yaxes(title_text="Orders", secondary_y=False, tickformat=",")
        fig_wk.update_yaxes(title_text="Net GMV (₹ Lakhs)", secondary_y=True, tickformat=",.1f")
        st.plotly_chart(fig_wk, width="stretch")

    with col_right:
        st.markdown("#### City Performance Comparison")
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
            horizontal_spacing=0.06,
            subplot_titles=("Net GMV (₹ Lakhs)", "Net CM / Order (₹)"),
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
        fig_city.update_layout(
            height=380,
            margin=dict(l=12, r=12, t=34, b=12),
            template="plotly_white",
        )
        fig_city.update_xaxes(tickformat=",.0f", row=1, col=1)
        fig_city.update_xaxes(tickprefix="₹", row=1, col=2)
        st.plotly_chart(fig_city, width="stretch")

    st.divider()

    # 3. City -> Store-Night Drill-Down Section (M5 Requirement)
    st.markdown("### City → Store-Night Drill-Down")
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

    # Aggregate night orders in the selected city matching week_range and exp_groups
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
            line_width=1.8,
            annotation_text="37.1 (₹25 Fee BE)",
            annotation_position="top left",
            annotation_font=dict(size=9.5, color=TEAL),
        )
        fig_store.add_vline(
            x=47.2,
            line_dash="dot",
            line_color=CORAL,
            line_width=1.8,
            annotation_text="47.2 (Blended BE)",
            annotation_position="bottom right",
            annotation_font=dict(size=9.5, color=CORAL),
        )
        max_x = max(55.0, float(chart_df["avg_orders_per_store_night"].max()) * 1.18)
        fig_store.update_layout(
            title=dict(
                text=f"{selected_city}: Avg Orders / Store-Night vs Breakeven",
                font=dict(size=12, color=NAVY),
            ),
            xaxis=dict(title="Orders / Store-Night", range=[0, max_x]),
            height=290,
            margin=dict(l=12, r=12, t=42, b=12),
            template="plotly_white",
            showlegend=False,
        )
        st.plotly_chart(fig_store, width="stretch")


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
                "orders_per_store_night": "Orders / Store-Night",
                "avg_gmv": "Avg GMV",
                "avg_discount": "Avg Discount",
                "avg_delivery_fee": "Avg Delivery Fee",
                "net_revenue": "Net Revenue",
                "rider_cost": "Rider Cost",
                "packaging_cost": "Packaging (₹7)",
                "var_cm": "Variable CM",
                "store_cost_per_order": "Night Store Fixed / Order",
                "cm_per_order": "Net CM / Order",
                "total_night_cm": "Total Night CM (₹)",
            }
        )
        st.dataframe(
            city_ue_disp.style.format(
                {
                    "Orders": "{:,.0f}",
                    "Orders / Store-Night": "{:.2f}",
                    "Avg GMV": "₹{:,.2f}",
                    "Avg Discount": "₹{:,.2f}",
                    "Avg Delivery Fee": "₹{:,.2f}",
                    "Net Revenue": "₹{:,.2f}",
                    "Rider Cost": "₹{:,.2f}",
                    "Packaging (₹7)": "₹{:,.2f}",
                    "Variable CM": "₹{:+,.2f}",
                    "Night Store Fixed / Order": "₹{:,.2f}",
                    "Net CM / Order": "₹{:+,.2f}",
                    "Total Night CM (₹)": "₹{:+,.0f}",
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
            height=400,
            margin=dict(l=12, r=12, t=44, b=16),
            template="plotly_white",
            showlegend=False,
        )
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

    s_left, s_right = st.columns([1.2, 1.0])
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
            title=dict(text="Actual Blended vs Simulated Night CM / Order", font=dict(size=12.5, color=NAVY)),
            yaxis=dict(title="Night CM / Order (₹)", range=[y_min, y_max]),
            height=350,
            margin=dict(l=12, r=12, t=42, b=12),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
            template="plotly_white",
        )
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
            ].style.format(
                {
                    "Stores Open": "{:.0f}",
                    "Simulated Orders": "{:,.0f}",
                    "Store Fixed Cost (₹)": "₹{:,.0f}",
                    "Simulated CM / Order": "₹{:+,.2f}",
                    "Simulated 8-Wk P&L (₹)": "₹{:+,.0f}",
                }
            ),
            width="stretch",
            hide_index=True,
        )


def main() -> None:
    orders_df = load_orders()
    store_nights_df = load_store_nights()
    user_exp_df = load_user_experiment()
    snapshot = load_metrics_snapshot()

    cities, hour_bands, week_range, exp_groups, since_launch_only = _render_sidebar()

    filtered_orders = filter_orders(
        orders_df,
        cities=cities,
        hour_bands=hour_bands,
        week_range=week_range,
        exp_groups=exp_groups,
        since_launch_only=since_launch_only,
    )

    # Header & Verdict Banner
    st.title("Zippto Night Owl Analytics")
    st.markdown(
        '<div class="subtle-caption">'
        "Post-launch performance review · 28 Sep–22 Nov 2026 (Weeks 9–16) · "
        f"{len(orders_df):,} cleaned delivered orders across 16 weeks"
        "</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="verdict-banner">'
        '<span class="verdict-label">Recommendation</span>'
        "Keep Night Delivery · End ₹25 Fee Waiver · Consolidate Gurugram &amp; Hyderabad to 2 Night Stores"
        "</div>",
        unsafe_allow_html=True,
    )

    tab_exec, tab_econ, tab_exp, tab_ask = st.tabs(
        [
            "Executive Overview",
            "Unit Economics & Simulator",
            "Experiment & Forecast",
            "Ask the Data",
        ]
    )

    def _render_placeholder(tab_name: str) -> None:
        st.subheader(tab_name)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Filtered Orders", f"{len(filtered_orders):,}")
        c2.metric("Store-Nights Loaded", f"{len(store_nights_df):,}")
        c3.metric("Assigned Users Loaded", f"{len(user_exp_df):,}")
        c4.metric("Snapshot Sections", f"{len(snapshot):,}")
        st.info(
            f"Placeholder for **{tab_name}**. "
            f"Active filter selection: cities={cities or ['None']}, "
            f"hour_bands={hour_bands or ['None']}, "
            f"weeks={week_range[0]}–{week_range[1]}, "
            f"since_launch_only={since_launch_only}, "
            f"exp_groups={exp_groups or ['None']}."
        )

    with tab_exec:
        _render_executive_overview(
            filtered_orders=filtered_orders,
            store_nights_df=store_nights_df,
            cities=cities,
            hour_bands=hour_bands,
            week_range=week_range,
            exp_groups=exp_groups,
        )
    with tab_econ:
        _render_unit_economics_and_simulator(
            filtered_orders=filtered_orders,
            store_nights_df=store_nights_df,
            snapshot=snapshot,
            cities=cities,
            hour_bands=hour_bands,
            week_range=week_range,
        )
    with tab_exp:
        _render_placeholder("Experiment & Forecast")
    with tab_ask:
        _render_placeholder("Ask the Data")


if __name__ == "__main__":
    main()
