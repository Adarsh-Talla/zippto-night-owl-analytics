"""Zippto Night Owl Analytics — Streamlit Dashboard (Commit #1 Scaffold)."""

from __future__ import annotations

import streamlit as st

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
    </style>
    """,
    unsafe_allow_html=True,
)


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
        week_range = st.sidebar.slider(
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
        c4.metric(
            "Snapshot Sections",
            f"{len(snapshot):,}",
        )
        st.info(
            f"Placeholder for **{tab_name}**. "
            f"Active filter selection: cities={cities or ['None']}, "
            f"hour_bands={hour_bands or ['None']}, "
            f"weeks={week_range[0]}–{week_range[1]}, "
            f"since_launch_only={since_launch_only}, "
            f"exp_groups={exp_groups or ['None']}."
        )

    with tab_exec:
        _render_placeholder("Executive Overview")
    with tab_econ:
        _render_placeholder("Unit Economics & Simulator")
    with tab_exp:
        _render_placeholder("Experiment & Forecast")
    with tab_ask:
        _render_placeholder("Ask the Data")


if __name__ == "__main__":
    main()
