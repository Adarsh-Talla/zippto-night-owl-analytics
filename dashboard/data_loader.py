"""Cached, column-pruned data loaders and aggregation helpers for Zippto Night Owl."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

import numpy as np
import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

ORDERS_PATH = PROCESSED_DIR / "orders_clean.parquet"
STORE_NIGHTS_PATH = PROCESSED_DIR / "store_nights.parquet"
USER_EXPERIMENT_PATH = PROCESSED_DIR / "user_experiment.parquet"
METRICS_SNAPSHOT_PATH = PROCESSED_DIR / "metrics_snapshot.json"

ALL_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
ALL_HOUR_BANDS = ("00-04 Night", "06-22 Day", "22-24 Late Evening")
ALL_EXP_GROUPS = ("free_delivery", "control")

LAUNCH_DATE = pd.Timestamp("2026-08-03")

ORDERS_COLUMNS = [
    "order_id",
    "customer_id",
    "store_id",
    "city",
    "order_hour",
    "week_num",
    "is_night",
    "since_launch",
    "is_on_time",
    "night_enabled",
    "experiment_group",
    "gmv",
    "discount",
    "delivery_fee",
    "net_gmv",
    "net_revenue",
    "rider_cost_per_order",
    "packaging_cost",
    "var_cm",
]


def _assign_hour_band(order_hour: pd.Series) -> pd.Series:
    """Map integer IST hour (0-23) to the 3 dashboard hour bands as category."""
    return pd.cut(
        order_hour,
        bins=[-1, 3, 21, 23],
        labels=["00-04 Night", "06-22 Day", "22-24 Late Evening"],
    )


@st.cache_data(show_spinner=False)
def load_orders() -> pd.DataFrame:
    """Load column-pruned, downcasted orders_clean.parquet."""
    df = pd.read_parquet(ORDERS_PATH, columns=ORDERS_COLUMNS)
    df["hour_band"] = _assign_hour_band(df["order_hour"])

    for col in ("city", "experiment_group", "store_id"):
        df[col] = df[col].astype("category")

    df["order_hour"] = df["order_hour"].astype("int16")
    df["week_num"] = df["week_num"].astype("int16")

    for col in (
        "gmv",
        "discount",
        "delivery_fee",
        "net_gmv",
        "net_revenue",
        "rider_cost_per_order",
        "packaging_cost",
        "var_cm",
    ):
        df[col] = df[col].astype("float32")

    return df


@st.cache_data(show_spinner=False)
def load_store_nights() -> pd.DataFrame:
    """Load store_nights.parquet (896 store-nights) with downcasted dtypes."""
    df = pd.read_parquet(STORE_NIGHTS_PATH)
    df["city"] = df["city"].astype("category")
    df["store_id"] = df["store_id"].astype("category")
    night_dt = pd.to_datetime(df["night_date"])
    df["week_num"] = (((night_dt - LAUNCH_DATE).dt.days // 7) + 1).astype("int16")
    df["order_count"] = df["order_count"].astype("int16")
    for col in ("packaging_cost", "fixed_night_cost", "var_cm", "gmv", "net_gmv", "net_cm"):
        if col in df.columns:
            df[col] = df[col].astype("float32")
    return df


@st.cache_data(show_spinner=False)
def load_user_experiment() -> pd.DataFrame:
    """Load user_experiment.parquet (42,000 assigned users) with downcasted dtypes."""
    df = pd.read_parquet(USER_EXPERIMENT_PATH)
    df["city"] = df["city"].astype("category")
    df["experiment_group"] = df["experiment_group"].astype("category")
    for col in ("pre_orders", "post_night_orders", "post_day_orders"):
        df[col] = df[col].astype("int16")
    for col in ("pre_gmv", "post_night_gmv", "post_night_var_cm", "post_day_gmv", "post_day_var_cm"):
        df[col] = df[col].astype("float32")
    return df


@st.cache_data(show_spinner=False)
def load_metrics_snapshot() -> dict[str, Any]:
    """Load precomputed metrics_snapshot.json single source of truth."""
    return json.loads(METRICS_SNAPSHOT_PATH.read_text(encoding="utf-8"))


def filter_orders(
    df: pd.DataFrame,
    cities: Sequence[str],
    hour_bands: Sequence[str],
    week_range: tuple[int, int],
    exp_groups: Sequence[str],
    since_launch_only: bool = True,
) -> pd.DataFrame:
    """Return a filtered view of orders matching the 4 global sidebar controls."""
    mask = (
        df["city"].isin(cities)
        & df["hour_band"].isin(hour_bands)
        & df["week_num"].between(week_range[0], week_range[1], inclusive="both")
        & df["experiment_group"].isin(exp_groups)
    )
    if since_launch_only:
        mask &= df["since_launch"].astype(bool)
    return df.loc[mask]


def filter_store_nights(
    store_nights_df: pd.DataFrame,
    cities: Sequence[str],
    week_range: tuple[int, int],
) -> pd.DataFrame:
    """Filter store_nights grid by city and week_num (>= 9)."""
    w_lo = max(9, week_range[0])
    w_hi = week_range[1]
    if w_hi < 9 or not cities:
        return store_nights_df.iloc[0:0]
    mask = store_nights_df["city"].isin(cities) & store_nights_df["week_num"].between(
        w_lo, w_hi, inclusive="both"
    )
    return store_nights_df.loc[mask]


@st.cache_data(show_spinner=False)
def get_exec_kpis(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> dict[str, Any]:
    """Cached KPI summary for Tab 1 (Executive Overview)."""
    df = filter_orders(load_orders(), cities, hour_bands, week_range, exp_groups, since_launch_only)
    if df.empty:
        return {"empty": True}

    include_night_fixed = "00-04 Night" in hour_bands
    sn = filter_store_nights(load_store_nights(), cities, week_range)
    applicable_fixed_cost = float(sn["fixed_night_cost"].sum()) if include_night_fixed else 0.0

    n_orders = int(len(df))
    night_orders = int(df["is_night"].sum())
    net_gmv_total = float(df["net_gmv"].sum())
    aov = float(df["gmv"].mean())
    total_var_cm = float(df["var_cm"].sum())
    var_cm_per_order = total_var_cm / n_orders
    net_cm_total = total_var_cm - applicable_fixed_cost
    net_cm_per_order = net_cm_total / n_orders

    orders_per_customer = df.groupby("customer_id", observed=True)["order_id"].count()
    n_customers = int(len(orders_per_customer))
    repeat_rate_pct = 100.0 * float((orders_per_customer >= 2).mean()) if n_customers > 0 else 0.0
    on_time_pct = 100.0 * float(df["is_on_time"].mean())

    return {
        "empty": False,
        "include_night_fixed": include_night_fixed,
        "store_nights_count": int(len(sn)),
        "applicable_fixed_cost": applicable_fixed_cost,
        "n_orders": n_orders,
        "night_orders": night_orders,
        "night_share_pct": 100.0 * night_orders / n_orders,
        "net_gmv_total": net_gmv_total,
        "aov": aov,
        "var_cm_per_order": var_cm_per_order,
        "net_cm_total": net_cm_total,
        "net_cm_per_order": net_cm_per_order,
        "n_customers": n_customers,
        "repeat_rate_pct": repeat_rate_pct,
        "on_time_pct": on_time_pct,
    }


@st.cache_data(show_spinner=False)
def get_weekly_trends(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cached weekly day/night trend frames for Tab 1."""
    df = filter_orders(load_orders(), cities, hour_bands, week_range, exp_groups, since_launch_only)
    wk_day = (
        df.loc[~df["is_night"]]
        .groupby("week_num", as_index=False, observed=True)
        .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
    )
    wk_night = (
        df.loc[df["is_night"]]
        .groupby("week_num", as_index=False, observed=True)
        .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
    )
    include_night_fixed = "00-04 Night" in hour_bands
    sn = filter_store_nights(load_store_nights(), cities, week_range)
    if include_night_fixed and not sn.empty and not wk_night.empty:
        sn_wk = sn.groupby("week_num", as_index=False, observed=True)["fixed_night_cost"].sum()
        wk_night = wk_night.merge(sn_wk, on="week_num", how="left")
        wk_night["fixed_night_cost"] = wk_night["fixed_night_cost"].fillna(0.0)
        wk_night["net_cm"] = wk_night["var_cm"] - wk_night["fixed_night_cost"]
    else:
        wk_night["net_cm"] = wk_night["var_cm"]
    return wk_day, wk_night


@st.cache_data(show_spinner=False)
def get_city_summary(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> pd.DataFrame:
    """Cached city performance summary for Tab 1."""
    df = filter_orders(load_orders(), cities, hour_bands, week_range, exp_groups, since_launch_only)
    city_ord = (
        df.groupby("city", as_index=False, observed=True)
        .agg(orders=("order_id", "count"), net_gmv=("net_gmv", "sum"), var_cm=("var_cm", "sum"))
    )
    include_night_fixed = "00-04 Night" in hour_bands
    sn = filter_store_nights(load_store_nights(), cities, week_range)
    if include_night_fixed and not sn.empty:
        city_fixed = sn.groupby("city", as_index=False, observed=True)["fixed_night_cost"].sum()
        city_ord = city_ord.merge(city_fixed, on="city", how="left")
        city_ord["fixed_night_cost"] = city_ord["fixed_night_cost"].fillna(0.0)
    else:
        city_ord["fixed_night_cost"] = 0.0
    city_ord["net_cm"] = city_ord["var_cm"] - city_ord["fixed_night_cost"]
    city_ord["net_cm_per_order"] = city_ord["net_cm"] / city_ord["orders"]
    return city_ord.sort_values("net_cm_per_order", ascending=True)


@st.cache_data(show_spinner=False)
def get_store_drilldown(
    selected_city: str,
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> pd.DataFrame:
    """Cached store-night drill-down for a single city."""
    sn_city = filter_store_nights(load_store_nights(), (selected_city,), week_range)
    if sn_city.empty:
        return pd.DataFrame()

    df = filter_orders(load_orders(), (selected_city,), hour_bands, week_range, exp_groups, since_launch_only)
    night_ord_city = df.loc[df["is_night"] & df["night_enabled"]]

    store_grid = (
        sn_city.groupby("store_id", as_index=False, observed=True)
        .agg(store_nights=("night_date", "count"), fixed_night_cost=("fixed_night_cost", "sum"))
        .sort_values("store_id")
    )
    if not night_ord_city.empty:
        store_ord = night_ord_city.groupby("store_id", as_index=False, observed=True).agg(
            night_orders=("order_id", "count"),
            avg_gmv=("gmv", "mean"),
            total_var_cm=("var_cm", "sum"),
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
    return store_summary


@st.cache_data(show_spinner=False)
def get_unit_economics_tables(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Cached hour-band and night-by-city unit economics build-up tables for Tab 2."""
    df = filter_orders(load_orders(), cities, hour_bands, week_range, exp_groups, since_launch_only)
    if df.empty:
        return pd.DataFrame(), pd.DataFrame()

    sn = filter_store_nights(load_store_nights(), cities, week_range)
    total_fixed_night = float(sn["fixed_night_cost"].sum()) if "00-04 Night" in hour_bands else 0.0

    band_order = {band: idx for idx, band in enumerate(ALL_HOUR_BANDS)}
    hb = df.groupby("hour_band", as_index=False, observed=True).agg(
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
    hb["store_cost_per_order"] = np.where(
        hb["hour_band"].astype(str) == "00-04 Night",
        total_fixed_night / hb["orders"],
        0.0,
    )
    hb["cm_per_order"] = hb["var_cm"] - hb["store_cost_per_order"]
    hb["_sort"] = hb["hour_band"].astype(str).map(band_order)
    hb = hb.sort_values("_sort").drop(columns=["_sort", "total_var_cm"])

    night_ord = df.loc[df["is_night"]]
    if night_ord.empty:
        return hb, pd.DataFrame()

    city_sn = sn.groupby("city", as_index=False, observed=True).agg(
        store_nights=("night_date", "count"),
        fixed_night_cost=("fixed_night_cost", "sum"),
    )
    city_ue = (
        night_ord.groupby("city", as_index=False, observed=True)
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
    return hb, city_ue


@st.cache_data(show_spinner=False)
def get_novelty_decay_by_cities(cities: tuple[str, ...]) -> pd.DataFrame:
    """Cached weekly novelty decay recomputation filtered by selected cities."""
    if not cities:
        return pd.DataFrame()
    u_sub = load_user_experiment()
    u_sub = u_sub.loc[u_sub["city"].isin(cities)]
    n_ctrl_c = int((u_sub["experiment_group"] == "control").sum())
    n_free_c = int((u_sub["experiment_group"] == "free_delivery").sum())

    o_sub = load_orders()
    o_sub = o_sub.loc[o_sub["since_launch"] & o_sub["is_night"] & o_sub["city"].isin(cities)]
    wk_nov = (
        o_sub.groupby("week_num", as_index=False, observed=True)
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
    return wk_nov


@st.cache_data(show_spinner=False)
def get_filtered_csv_bytes(
    cities: tuple[str, ...],
    hour_bands: tuple[str, ...],
    week_range: tuple[int, int],
    exp_groups: tuple[str, ...],
    since_launch_only: bool,
) -> tuple[int, bytes]:
    """Cached CSV serialization so reruns never re-encode 173k rows on every click."""
    df = filter_orders(load_orders(), cities, hour_bands, week_range, exp_groups, since_launch_only)
    return int(len(df)), df.to_csv(index=False).encode("utf-8")
