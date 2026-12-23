"""Cached data loaders and global filtering helpers for Zippto Night Owl dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence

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


def _assign_hour_band(order_hour: pd.Series) -> pd.Series:
    """Map integer IST hour (0-23) to the 3 dashboard hour bands."""
    return pd.Series(
        pd.cut(
            order_hour,
            bins=[-1, 3, 21, 23],
            labels=["00-04 Night", "06-22 Day", "22-24 Late Evening"],
        ).astype(str),
        index=order_hour.index,
    )


@st.cache_data(show_spinner="Loading cleaned orders...")
def load_orders() -> pd.DataFrame:
    """Load Snappy-compressed orders_clean.parquet with derived hour_band."""
    df = pd.read_parquet(ORDERS_PATH)
    df["hour_band"] = _assign_hour_band(df["order_hour"])
    df["packaging_cost"] = df["packaging_cost"].astype(float)
    return df


@st.cache_data(show_spinner="Loading store-nights grid...")
def load_store_nights() -> pd.DataFrame:
    """Load Snappy-compressed store_nights.parquet (896 store-nights)."""
    df = pd.read_parquet(STORE_NIGHTS_PATH)
    for col in ("packaging_cost", "fixed_night_cost"):
        df[col] = df[col].astype(float)
    return df


@st.cache_data(show_spinner="Loading experiment table...")
def load_user_experiment() -> pd.DataFrame:
    """Load Snappy-compressed user_experiment.parquet (42,000 assigned users)."""
    return pd.read_parquet(USER_EXPERIMENT_PATH)


@st.cache_data(show_spinner="Loading metrics snapshot...")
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
    """Filter orders dataframe according to the 4 global sidebar controls."""
    mask = (
        df["city"].isin(cities)
        & df["hour_band"].isin(hour_bands)
        & df["week_num"].between(week_range[0], week_range[1], inclusive="both")
        & df["experiment_group"].isin(exp_groups)
    )
    if since_launch_only:
        mask &= df["since_launch"].astype(bool)
    return df.loc[mask].copy()
