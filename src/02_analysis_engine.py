"""Day 2 analysis engine: M2 unit economics, M4 experiment readout, Halo, Forecast, and 4 figures."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
FIGURES_DIR = ROOT / "report" / "figures"

ORDERS_PARQUET = PROCESSED_DIR / "orders_clean.parquet"
STORE_NIGHTS_PARQUET = PROCESSED_DIR / "store_nights.parquet"
M1_AUDIT_PATH = PROCESSED_DIR / "m1_audit.json"
Q12_PATH = PROCESSED_DIR / "q12_answers.json"
CUSTOMERS_CSV = RAW_DIR / "customers.csv"
EXPERIMENT_CSV = RAW_DIR / "experiment_assignment.csv"

USER_EXP_PARQUET = PROCESSED_DIR / "user_experiment.parquet"
SNAPSHOT_PATH = PROCESSED_DIR / "metrics_snapshot.json"

# Executive palette (colorblind-safe, clean corporate)
NAVY = "#1B365D"
SLATE = "#4A6572"
TEAL = "#0E7C7B"
CORAL = "#C84B31"
AMBER = "#D9822B"
LIGHT_BG = "#F8F9FA"
GRID_COLOR = "#E2E8F0"
MUTED = "#64748B"


def _apply_chart_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.8,
        "axes.grid": True,
        "grid.color": GRID_COLOR,
        "grid.linestyle": "--",
        "grid.linewidth": 0.6,
        "grid.alpha": 0.9,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "axes.labelcolor": "#1E293B",
        "xtick.color": "#334155",
        "ytick.color": "#334155",
        "legend.frameon": True,
        "legend.facecolor": "white",
        "legend.edgecolor": "#E2E8F0",
        "legend.fontsize": 9,
        "savefig.dpi": 300,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.18,
    })


def _clean_spines(ax: plt.Axes) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_axisbelow(True)


def _welch_test(
    treat: np.ndarray,
    ctrl: np.ndarray,
    metric_name: str,
) -> dict[str, Any]:
    treat = np.asarray(treat, dtype=float)
    ctrl = np.asarray(ctrl, dtype=float)
    n_t, n_c = len(treat), len(ctrl)
    mean_t, mean_c = float(np.mean(treat)), float(np.mean(ctrl))
    var_t, var_c = float(np.var(treat, ddof=1)), float(np.var(ctrl, ddof=1))
    diff = mean_t - mean_c
    se = math.sqrt(var_t / n_t + var_c / n_c)

    if se == 0.0:
        t_stat, p_val, df = 0.0, 1.0, float(n_t + n_c - 2)
        ci_low, ci_high = diff, diff
    else:
        res = stats.ttest_ind(treat, ctrl, equal_var=False)
        t_stat = float(res.statistic)
        p_val = float(res.pvalue)
        num = (var_t / n_t + var_c / n_c) ** 2
        den = ((var_t / n_t) ** 2) / (n_t - 1) + ((var_c / n_c) ** 2) / (n_c - 1)
        df = float(num / den) if den > 0 else float(n_t + n_c - 2)
        t_crit = float(stats.t.ppf(0.975, df))
        ci_low = diff - t_crit * se
        ci_high = diff + t_crit * se

    pct_lift = (diff / abs(mean_c) * 100.0) if mean_c != 0.0 else None
    return {
        "metric": metric_name,
        "n_treat": n_t,
        "n_control": n_c,
        "mean_treat": round(mean_t, 6),
        "mean_control": round(mean_c, 6),
        "diff": round(diff, 6),
        "se": round(se, 6),
        "ci_95_low": round(ci_low, 6),
        "ci_95_high": round(ci_high, 6),
        "pct_lift": round(pct_lift, 4) if pct_lift is not None else None,
        "t_stat": round(t_stat, 4),
        "df": round(df, 2),
        "p_value": p_val,
        "significant_5pct": bool(p_val < 0.05),
    }


def _round_records(df: pd.DataFrame, decimals: int = 2) -> list[dict[str, Any]]:
    out = df.copy()
    for col in out.select_dtypes(include=["float", "float64", "float32"]).columns:
        out[col] = out[col].round(decimals)
    return out.to_dict(orient="records")


def build_user_experiment_table(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Create the 42,000-row user-level experiment table and export as Snappy parquet."""
    orders_path = ORDERS_PARQUET.as_posix()
    cust_path = CUSTOMERS_CSV.as_posix()
    exp_path = EXPERIMENT_CSV.as_posix()

    query = f"""
    WITH users AS (
        SELECT
            c.customer_id,
            c.city,
            e.experiment_group
        FROM read_csv_auto('{cust_path}') c
        INNER JOIN read_csv_auto('{exp_path}') e
            ON c.customer_id = e.customer_id
    ),
    agg AS (
        SELECT
            customer_id,
            SUM(CASE WHEN NOT since_launch THEN 1 ELSE 0 END)::INTEGER AS pre_orders,
            SUM(CASE WHEN NOT since_launch THEN gmv ELSE 0.0 END) AS pre_gmv,
            SUM(CASE WHEN since_launch AND is_night THEN 1 ELSE 0 END)::INTEGER AS post_night_orders,
            SUM(CASE WHEN since_launch AND is_night THEN gmv ELSE 0.0 END) AS post_night_gmv,
            SUM(CASE WHEN since_launch AND is_night THEN var_cm ELSE 0.0 END) AS post_night_var_cm,
            SUM(CASE WHEN since_launch AND NOT is_night THEN 1 ELSE 0 END)::INTEGER AS post_day_orders,
            SUM(CASE WHEN since_launch AND NOT is_night THEN gmv ELSE 0.0 END) AS post_day_gmv,
            SUM(CASE WHEN since_launch AND NOT is_night THEN var_cm ELSE 0.0 END) AS post_day_var_cm
        FROM read_parquet('{orders_path}')
        GROUP BY customer_id
    )
    SELECT
        u.customer_id,
        u.city,
        u.experiment_group,
        COALESCE(a.pre_orders, 0)::INTEGER AS pre_orders,
        COALESCE(a.pre_gmv, 0.0) AS pre_gmv,
        COALESCE(a.post_night_orders, 0)::INTEGER AS post_night_orders,
        COALESCE(a.post_night_gmv, 0.0) AS post_night_gmv,
        COALESCE(a.post_night_var_cm, 0.0) AS post_night_var_cm,
        COALESCE(a.post_day_orders, 0)::INTEGER AS post_day_orders,
        COALESCE(a.post_day_gmv, 0.0) AS post_day_gmv,
        COALESCE(a.post_day_var_cm, 0.0) AS post_day_var_cm,
        (COALESCE(a.post_night_orders, 0) > 0) AS is_night_user
    FROM users u
    LEFT JOIN agg a
        ON u.customer_id = a.customer_id
    ORDER BY u.customer_id
    """
    out_path = USER_EXP_PARQUET.as_posix()
    con.execute(
        f"COPY ({query}) TO '{out_path}' (FORMAT PARQUET, COMPRESSION SNAPPY)"
    )
    return con.execute(f"SELECT * FROM read_parquet('{out_path}')").df()


def compute_m2_unit_economics(
    con: duckdb.DuckDBPyConnection,
    user_df: pd.DataFrame,
) -> dict[str, Any]:
    """M2 Unit economics by hour_band, city (night), city x experiment_group, and scenario simulator."""
    orders_path = ORDERS_PARQUET.as_posix()
    nights_path = STORE_NIGHTS_PARQUET.as_posix()

    total_fixed_night = float(
        con.execute(f"SELECT SUM(fixed_night_cost) FROM read_parquet('{nights_path}')").fetchone()[0]
    )

    hour_band_df = con.execute(
        f"""
        WITH base AS (
            SELECT
                CASE
                    WHEN order_hour BETWEEN 0 AND 3 THEN 'Night (00-03 IST)'
                    WHEN order_hour BETWEEN 22 AND 23 THEN 'Late Eve (22-23 IST)'
                    ELSE 'Day (06-21 IST)'
                END AS hour_band,
                CASE
                    WHEN order_hour BETWEEN 0 AND 3 THEN 1
                    WHEN order_hour BETWEEN 22 AND 23 THEN 3
                    ELSE 2
                END AS sort_order,
                is_night,
                gmv,
                discount,
                delivery_fee,
                net_revenue,
                rider_cost_per_order,
                packaging_cost,
                var_cm
            FROM read_parquet('{orders_path}')
            WHERE since_launch = TRUE
        )
        SELECT
            hour_band,
            sort_order,
            COUNT(*)::INTEGER AS orders,
            AVG(gmv) AS avg_gmv,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_revenue,
            AVG(rider_cost_per_order) AS rider_cost,
            AVG(packaging_cost) AS packaging_cost,
            AVG(var_cm) AS var_cm,
            CASE WHEN BOOL_OR(is_night) THEN {total_fixed_night} / COUNT(*) ELSE 0.0 END AS store_cost_per_order,
            AVG(var_cm) - CASE WHEN BOOL_OR(is_night) THEN {total_fixed_night} / COUNT(*) ELSE 0.0 END AS cm_per_order
        FROM base
        GROUP BY hour_band, sort_order
        ORDER BY sort_order
        """
    ).df().drop(columns=["sort_order"])

    # Night vs Day 2-row waterfall summary (since launch)
    daypart_df = con.execute(
        f"""
        SELECT
            CASE WHEN is_night THEN 'Night (00-03 IST)' ELSE 'Day (04-23 IST)' END AS daypart,
            is_night,
            COUNT(*)::INTEGER AS orders,
            AVG(gmv) AS avg_gmv,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_revenue,
            AVG(rider_cost_per_order) AS rider_cost,
            AVG(packaging_cost) AS packaging_cost,
            AVG(var_cm) AS var_cm,
            CASE WHEN is_night THEN {total_fixed_night} / COUNT(*) ELSE 0.0 END AS store_cost_per_order,
            AVG(var_cm) - CASE WHEN is_night THEN {total_fixed_night} / COUNT(*) ELSE 0.0 END AS cm_per_order
        FROM read_parquet('{orders_path}')
        WHERE since_launch = TRUE
        GROUP BY is_night
        ORDER BY is_night DESC
        """
    ).df().drop(columns=["is_night"])

    # Night unit economics by city
    city_night_df = con.execute(
        f"""
        WITH city_fixed AS (
            SELECT
                city,
                COUNT(*)::INTEGER AS store_nights,
                SUM(fixed_night_cost) AS fixed_night_cost
            FROM read_parquet('{nights_path}')
            GROUP BY city
        ),
        city_orders AS (
            SELECT
                city,
                COUNT(*)::INTEGER AS orders,
                AVG(gmv) AS avg_gmv,
                AVG(discount) AS avg_discount,
                AVG(delivery_fee) AS avg_delivery_fee,
                AVG(net_revenue) AS net_revenue,
                AVG(rider_cost_per_order) AS rider_cost,
                AVG(packaging_cost) AS packaging_cost,
                AVG(var_cm) AS var_cm,
                SUM(var_cm) AS total_var_cm
            FROM read_parquet('{orders_path}')
            WHERE since_launch = TRUE
              AND is_night = TRUE
            GROUP BY city
        )
        SELECT
            o.city,
            o.orders,
            f.store_nights,
            o.avg_gmv,
            o.avg_discount,
            o.avg_delivery_fee,
            o.net_revenue,
            o.rider_cost,
            o.packaging_cost,
            o.var_cm,
            f.fixed_night_cost / o.orders AS store_cost_per_order,
            (o.total_var_cm - f.fixed_night_cost) / o.orders AS cm_per_order,
            o.total_var_cm,
            f.fixed_night_cost,
            o.total_var_cm - f.fixed_night_cost AS total_cm_8w
        FROM city_orders o
        JOIN city_fixed f
            ON o.city = f.city
        ORDER BY cm_per_order DESC
        """
    ).df()

    # City x experiment_group night variable CM
    city_exp_df = con.execute(
        f"""
        SELECT
            city,
            experiment_group,
            COUNT(*)::INTEGER AS orders,
            AVG(gmv) AS avg_gmv,
            AVG(discount) AS avg_discount,
            AVG(delivery_fee) AS avg_delivery_fee,
            AVG(net_revenue) AS net_revenue,
            AVG(rider_cost_per_order) AS rider_cost,
            AVG(packaging_cost) AS packaging_cost,
            AVG(var_cm) AS var_cm_per_order,
            SUM(var_cm) AS total_var_cm
        FROM read_parquet('{orders_path}')
        WHERE since_launch = TRUE
          AND is_night = TRUE
        GROUP BY city, experiment_group
        ORDER BY city, experiment_group
        """
    ).df()

    # Decision Scenario Simulator:
    # Scale Control group (INR 25 delivery fee) night volume to 100% of assigned users per city
    assigned_city = (
        user_df.groupby("city", as_index=False)
        .agg(
            total_assigned=("customer_id", "count"),
            control_assigned=("experiment_group", lambda s: int((s == "control").sum())),
        )
    )
    ctrl_city = city_exp_df[city_exp_df["experiment_group"] == "control"][
        ["city", "orders", "var_cm_per_order", "total_var_cm"]
    ].rename(
        columns={
            "orders": "control_night_orders",
            "var_cm_per_order": "control_var_cm_per_order",
            "total_var_cm": "control_total_var_cm",
        }
    )
    sim = (
        city_night_df[["city", "orders", "cm_per_order", "total_cm_8w", "fixed_night_cost"]]
        .rename(
            columns={
                "orders": "actual_orders",
                "cm_per_order": "actual_cm_per_order",
                "total_cm_8w": "actual_total_cm_8w",
            }
        )
        .merge(assigned_city, on="city")
        .merge(ctrl_city, on="city")
    )
    overall_scale = len(user_df) / int((user_df["experiment_group"] == "control").sum())
    sim["scale_factor"] = overall_scale
    sim["sim_4store_orders"] = sim["control_night_orders"] * sim["scale_factor"]
    sim["sim_4store_var_cm"] = sim["control_total_var_cm"] * sim["scale_factor"]
    sim["sim_4store_fixed_cost"] = sim["fixed_night_cost"]  # 4 * 56 * 2300 = 515,200
    sim["sim_4store_total_cm_8w"] = sim["sim_4store_var_cm"] - sim["sim_4store_fixed_cost"]
    sim["sim_4store_cm_per_order"] = sim["sim_4store_total_cm_8w"] / sim["sim_4store_orders"]

    # 2-store consolidation assuming -15% volume impact
    sim["sim_2store_orders"] = sim["sim_4store_orders"] * 0.85
    sim["sim_2store_var_cm"] = sim["sim_4store_var_cm"] * 0.85
    sim["sim_2store_fixed_cost"] = sim["fixed_night_cost"] * 0.5  # 2 * 56 * 2300 = 257,600
    sim["sim_2store_total_cm_8w"] = sim["sim_2store_var_cm"] - sim["sim_2store_fixed_cost"]
    sim["sim_2store_cm_per_order"] = sim["sim_2store_total_cm_8w"] / sim["sim_2store_orders"]

    scenario_cols = [
        "city",
        "actual_orders",
        "actual_cm_per_order",
        "actual_total_cm_8w",
        "total_assigned",
        "control_assigned",
        "control_night_orders",
        "control_var_cm_per_order",
        "sim_4store_orders",
        "sim_4store_fixed_cost",
        "sim_4store_total_cm_8w",
        "sim_4store_cm_per_order",
        "sim_2store_orders",
        "sim_2store_fixed_cost",
        "sim_2store_total_cm_8w",
        "sim_2store_cm_per_order",
    ]
    scenario_df = sim[scenario_cols].copy()

    # Portfolio totals row for convenience
    portfolio = {
        "actual_orders": int(sim["actual_orders"].sum()),
        "actual_total_cm_8w": round(float(sim["actual_total_cm_8w"].sum()), 2),
        "actual_cm_per_order": round(float(sim["actual_total_cm_8w"].sum() / sim["actual_orders"].sum()), 2),
        "sim_4store_orders": round(float(sim["sim_4store_orders"].sum()), 1),
        "sim_4store_total_cm_8w": round(float(sim["sim_4store_total_cm_8w"].sum()), 2),
        "sim_4store_cm_per_order": round(float(sim["sim_4store_total_cm_8w"].sum() / sim["sim_4store_orders"].sum()), 2),
        "sim_2store_orders": round(float(sim["sim_2store_orders"].sum()), 1),
        "sim_2store_total_cm_8w": round(float(sim["sim_2store_total_cm_8w"].sum()), 2),
        "sim_2store_cm_per_order": round(float(sim["sim_2store_total_cm_8w"].sum() / sim["sim_2store_orders"].sum()), 2),
    }

    return {
        "by_hour_band": _round_records(hour_band_df, 2),
        "by_daypart": _round_records(daypart_df, 2),
        "by_city_night": _round_records(city_night_df, 2),
        "by_city_experiment_night": _round_records(city_exp_df, 2),
        "decision_scenarios": _round_records(scenario_df, 2),
        "portfolio_scenarios": portfolio,
    }


def compute_m4_experiment(
    con: duckdb.DuckDBPyConnection,
    user_df: pd.DataFrame,
) -> dict[str, Any]:
    """M4 randomisation checks, post-launch Welch tests, and weekly novelty decay."""
    orders_path = ORDERS_PARQUET.as_posix()

    treat_u = user_df[user_df["experiment_group"] == "free_delivery"]
    ctrl_u = user_df[user_df["experiment_group"] == "control"]

    # 1. SRM chi-square test (50/50 split)
    n_treat, n_ctrl = int(len(treat_u)), int(len(ctrl_u))
    srm_stat, srm_p = stats.chisquare([n_treat, n_ctrl])

    # 2. City balance chi-square test
    city_ct = pd.crosstab(user_df["city"], user_df["experiment_group"])
    city_chi2, city_p, city_dof, _ = stats.chi2_contingency(city_ct)

    # 3. Pre-launch balance checks (Weeks 1-8)
    pre_orders_test = _welch_test(
        treat_u["pre_orders"].to_numpy(),
        ctrl_u["pre_orders"].to_numpy(),
        "Pre-Launch Orders / User (Wks 1-8)",
    )
    pre_gmv_test = _welch_test(
        treat_u["pre_gmv"].to_numpy(),
        ctrl_u["pre_gmv"].to_numpy(),
        "Pre-Launch GMV / User (Wks 1-8)",
    )

    # 4. Post-launch Welch's t-tests (Weeks 9-16)
    treat_conv_u = treat_u[treat_u["is_night_user"]]
    ctrl_conv_u = ctrl_u[ctrl_u["is_night_user"]]

    night_orders_df = con.execute(
        f"""
        SELECT experiment_group, gmv, var_cm
        FROM read_parquet('{orders_path}')
        WHERE since_launch = TRUE
          AND is_night = TRUE
        """
    ).df()
    t_ord = night_orders_df[night_orders_df["experiment_group"] == "free_delivery"]
    c_ord = night_orders_df[night_orders_df["experiment_group"] == "control"]

    treat_total_var_cm = treat_u["post_night_var_cm"] + treat_u["post_day_var_cm"]
    ctrl_total_var_cm = ctrl_u["post_night_var_cm"] + ctrl_u["post_day_var_cm"]

    post_tests = [
        _welch_test(
            treat_u["is_night_user"].astype(float).to_numpy(),
            ctrl_u["is_night_user"].astype(float).to_numpy(),
            "Night Conversion Rate",
        ),
        _welch_test(
            treat_u["post_night_orders"].to_numpy(),
            ctrl_u["post_night_orders"].to_numpy(),
            "Night Orders / Assigned User",
        ),
        _welch_test(
            treat_conv_u["post_night_orders"].to_numpy(),
            ctrl_conv_u["post_night_orders"].to_numpy(),
            "Night Orders / Converter",
        ),
        _welch_test(
            t_ord["gmv"].to_numpy(),
            c_ord["gmv"].to_numpy(),
            "Night AOV (GMV / Order)",
        ),
        _welch_test(
            t_ord["var_cm"].to_numpy(),
            c_ord["var_cm"].to_numpy(),
            "Night Var CM / Order",
        ),
        _welch_test(
            treat_u["post_night_var_cm"].to_numpy(),
            ctrl_u["post_night_var_cm"].to_numpy(),
            "Night Var CM / Assigned User",
        ),
        _welch_test(
            treat_u["post_day_orders"].to_numpy(),
            ctrl_u["post_day_orders"].to_numpy(),
            "Day Orders / Assigned User",
        ),
        _welch_test(
            treat_u["post_day_var_cm"].to_numpy(),
            ctrl_u["post_day_var_cm"].to_numpy(),
            "Day Var CM / Assigned User",
        ),
        _welch_test(
            treat_total_var_cm.to_numpy(),
            ctrl_total_var_cm.to_numpy(),
            "Total Var CM / Assigned User",
        ),
    ]

    # 5. Weekly novelty decay table (Weeks 9-16)
    wk_df = con.execute(
        f"""
        SELECT
            week_num,
            SUM(CASE WHEN experiment_group = 'control' THEN 1 ELSE 0 END)::INTEGER AS control_orders,
            SUM(CASE WHEN experiment_group = 'free_delivery' THEN 1 ELSE 0 END)::INTEGER AS free_orders,
            COUNT(*)::INTEGER AS total_night_orders
        FROM read_parquet('{orders_path}')
        WHERE since_launch = TRUE
          AND is_night = TRUE
        GROUP BY week_num
        ORDER BY week_num
        """
    ).df()
    wk_df["control_orders_per_user"] = wk_df["control_orders"] / n_ctrl
    wk_df["free_orders_per_user"] = wk_df["free_orders"] / n_treat
    wk_df["lift_pct"] = (
        (wk_df["free_orders_per_user"] / wk_df["control_orders_per_user"] - 1.0) * 100.0
    )

    return {
        "randomisation_checks": {
            "srm": {
                "n_free_delivery": n_treat,
                "n_control": n_ctrl,
                "expected_each": (n_treat + n_ctrl) / 2.0,
                "chi2": round(float(srm_stat), 6),
                "p_value": round(float(srm_p), 6),
                "passed": bool(srm_p >= 0.01),
            },
            "city_balance": {
                "chi2": round(float(city_chi2), 6),
                "dof": int(city_dof),
                "p_value": round(float(city_p), 6),
                "passed": bool(city_p >= 0.05),
                "counts": {
                    city: {
                        "control": int(city_ct.loc[city, "control"]),
                        "free_delivery": int(city_ct.loc[city, "free_delivery"]),
                    }
                    for city in city_ct.index
                },
            },
            "pre_launch_orders": pre_orders_test,
            "pre_launch_gmv": pre_gmv_test,
        },
        "post_launch_tests": post_tests,
        "weekly_novelty": _round_records(wk_df, 4),
    }


def compute_bonus_halo(user_df: pd.DataFrame) -> dict[str, Any]:
    """Bonus 1: Causal RCT & Observational Diff-in-Diff daytime halo effect."""
    treat_u = user_df[user_df["experiment_group"] == "free_delivery"]
    ctrl_u = user_df[user_df["experiment_group"] == "control"]

    causal_rct = _welch_test(
        treat_u["post_day_orders"].to_numpy(),
        ctrl_u["post_day_orders"].to_numpy(),
        "Causal RCT: Day Orders / Assigned User (Free vs Control)",
    )

    day_delta = (user_df["post_day_orders"] - user_df["pre_orders"]).to_numpy(dtype=float)
    adopters_mask = user_df["is_night_user"].to_numpy(dtype=bool)
    did_test = _welch_test(
        day_delta[adopters_mask],
        day_delta[~adopters_mask],
        "Obs DiD: (Post Day - Pre Day) Orders (Night Adopters vs Non-Adopters)",
    )

    return {
        "causal_rct": causal_rct,
        "observational_did": {
            "adopters_count": int(adopters_mask.sum()),
            "non_adopters_count": int((~adopters_mask).sum()),
            "mean_delta_adopters": round(float(np.mean(day_delta[adopters_mask])), 6),
            "mean_delta_non_adopters": round(float(np.mean(day_delta[~adopters_mask])), 6),
            "did_delta": round(float(did_test["diff"]), 6),
            "se": did_test["se"],
            "ci_95_low": did_test["ci_95_low"],
            "ci_95_high": did_test["ci_95_high"],
            "t_stat": did_test["t_stat"],
            "p_value": did_test["p_value"],
            "significant_5pct": did_test["significant_5pct"],
        },
    }


def compute_bonus_forecast(
    weekly_novelty: list[dict[str, Any]],
    n_total: int,
    n_ctrl: int,
) -> dict[str, Any]:
    """Bonus 2: OLS linear trend on Control weekly night orders (Wks 9-16) scaled to 100% users."""
    scale = n_total / n_ctrl
    wk_df = pd.DataFrame(weekly_novelty).sort_values("week_num").copy()
    wk_df["scaled_control_night_orders"] = wk_df["control_orders"] * scale

    x = wk_df["week_num"].to_numpy(dtype=float)
    y = wk_df["scaled_control_night_orders"].to_numpy(dtype=float)
    n = len(x)
    x_bar = float(np.mean(x))
    y_bar = float(np.mean(y))
    s_xx = float(np.sum((x - x_bar) ** 2))
    slope = float(np.sum((x - x_bar) * (y - y_bar)) / s_xx)
    intercept = y_bar - slope * x_bar

    y_hat = intercept + slope * x
    resid = y - y_hat
    s_err = math.sqrt(float(np.sum(resid ** 2)) / (n - 2))
    t_crit = float(stats.t.ppf(0.975, df=n - 2))
    ss_tot = float(np.sum((y - y_bar) ** 2))
    r2 = 1.0 - float(np.sum(resid ** 2)) / ss_tot if ss_tot > 0 else 1.0

    # Forecast Weeks 17-20 with 95% prediction interval
    future_weeks = np.array([17, 18, 19, 20], dtype=float)
    forecasts = []
    for w in future_weeks:
        pred = intercept + slope * w
        se_pred = s_err * math.sqrt(1.0 + 1.0 / n + ((w - x_bar) ** 2) / s_xx)
        margin = t_crit * se_pred
        forecasts.append({
            "week_num": int(w),
            "forecast_orders": round(float(pred), 1),
            "pi_95_low": round(float(pred - margin), 1),
            "pi_95_high": round(float(pred + margin), 1),
        })

    history = [
        {
            "week_num": int(r["week_num"]),
            "actual_blended_orders": int(r["total_night_orders"]),
            "control_orders": int(r["control_orders"]),
            "scaled_control_orders": round(float(r["scaled_control_night_orders"]), 1),
            "fitted_orders": round(float(intercept + slope * r["week_num"]), 1),
        }
        for _, r in wk_df.iterrows()
    ]

    return {
        "model": "OLS linear trend on Control weekly night orders (Weeks 9-16) scaled to 100% users",
        "scale_factor": round(scale, 6),
        "slope_orders_per_week": round(slope, 2),
        "intercept": round(intercept, 2),
        "r_squared": round(r2, 4),
        "residual_std_error": round(s_err, 2),
        "history": history,
        "forecast_weeks_17_20": forecasts,
    }


def make_fig1_margin_waterfall(daypart_rows: list[dict[str, Any]]) -> None:
    """fig1_margin_waterfall.png: Night vs Day unit economics waterfall."""
    by_dp = {r["daypart"]: r for r in daypart_rows}
    night = by_dp["Night (00-03 IST)"]
    day = by_dp["Day (04-23 IST)"]

    fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.4), sharey=True)
    steps = ["Net\nRevenue", "Rider\nCost", "Packaging\nCost", "Night Store\nFixed", "Net CM\n/ Order"]

    panels = [
        (axes[0], night, "Night Orders (00:00–03:59 IST) — ₹−21.52 CM/order"),
        (axes[1], day, "Day Orders (04:00–23:59 IST) — ₹+97.17 CM/order"),
    ]

    for ax, row, title in panels:
        net_rev = float(row["net_revenue"])
        rider = -float(row["rider_cost"])
        pack = -float(row["packaging_cost"])
        store = -float(row["store_cost_per_order"])
        final = float(row["cm_per_order"])

        vals = [net_rev, rider, pack, store, final]
        bottoms = [
            0.0,
            net_rev + rider,
            net_rev + rider + pack,
            net_rev + rider + pack + store,
            0.0,
        ]
        heights = [net_rev, abs(rider), abs(pack), abs(store), abs(final)]
        if final < 0:
            bottoms[4] = final
        colors = [
            TEAL,
            CORAL,
            CORAL,
            AMBER if abs(store) > 0 else "#CBD5E1",
            TEAL if final >= 0 else CORAL,
        ]

        x = np.arange(len(steps))
        bars = ax.bar(x, heights, bottom=bottoms, width=0.62, color=colors, edgecolor="white", linewidth=0.8)

        # Connector lines
        running = [net_rev, net_rev + rider, net_rev + rider + pack, net_rev + rider + pack + store]
        for i in range(4):
            ax.plot([x[i] + 0.31, x[i + 1] - 0.31], [running[i], running[i]], color="#94A3B8", lw=0.9, ls=":")

        # Value labels
        for i, (val, bar) in enumerate(zip(vals, bars)):
            top = bottoms[i] + heights[i]
            if i == 0:
                ax.text(x[i], top + 3.5, f"₹{val:.1f}", ha="center", va="bottom", fontsize=9, fontweight="bold", color=NAVY)
            elif i == 4:
                y_pos = top + 3.5 if val >= 0 else bottoms[i] - 4.5
                va = "bottom" if val >= 0 else "top"
                ax.text(x[i], y_pos, f"₹{val:+.2f}", ha="center", va=va, fontsize=9.5, fontweight="bold", color=TEAL if val >= 0 else CORAL)
            else:
                if abs(val) < 0.01:
                    ax.text(x[i], bottoms[i] + 3.5, "₹0.0", ha="center", va="bottom", fontsize=8.5, color=MUTED)
                else:
                    ax.text(x[i], bottoms[i] + heights[i] / 2, f"−₹{abs(val):.1f}", ha="center", va="center", fontsize=8.5, fontweight="bold", color="white")

        ax.axhline(0, color="#334155", linewidth=1.0)
        ax.set_xticks(x)
        ax.set_xticklabels(steps, fontsize=9)
        ax.set_title(title, fontsize=11.5, fontweight="bold", color=NAVY, pad=12)
        _clean_spines(ax)

    axes[0].set_ylabel("INR per Order (₹)")
    axes[0].set_ylim(-95, 175)
    fig.suptitle(
        "Unit Economics Waterfall: Fixed Night Store Cost Drives Negative Night Margin",
        fontsize=14, fontweight="bold", color=NAVY, y=1.02,
    )
    fig.text(
        0.5, -0.02,
        "Source: Zippto Night Owl cleaned orders since launch (28 Sep–22 Nov 2026; 29,343 night & 144,383 day orders; 896 store-nights × ₹2,300).",
        ha="center", fontsize=8.5, color=MUTED,
    )
    fig.savefig(FIGURES_DIR / "fig1_margin_waterfall.png")
    plt.close(fig)


def make_fig2_city_breakeven(scenario_rows: list[dict[str, Any]]) -> None:
    """fig2_city_breakeven.png: Night CM/order by city across 3 scenarios with ₹0 breakeven line."""
    df = pd.DataFrame(scenario_rows).sort_values("actual_cm_per_order", ascending=False).copy()
    cities = df["city"].tolist()
    x = np.arange(len(cities))
    w = 0.25

    fig, ax = plt.subplots(figsize=(10.5, 5.5))
    b1 = ax.bar(x - w, df["actual_cm_per_order"], width=w, color=SLATE, label="Actual Blended (4 Stores, 50% Free Del)")
    b2 = ax.bar(x, df["sim_4store_cm_per_order"], width=w, color=AMBER, label="Restored ₹25 Fee (4 Stores)")
    b3 = ax.bar(x + w, df["sim_2store_cm_per_order"], width=w, color=TEAL, label="Restored ₹25 Fee (2 Stores, −15% Vol)")

    for bars in (b1, b2, b3):
        for bar in bars:
            val = bar.get_height()
            offset = 1.8 if val >= 0 else -1.8
            va = "bottom" if val >= 0 else "top"
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                val + offset,
                f"₹{val:+.1f}",
                ha="center",
                va=va,
                fontsize=8.2,
                fontweight="bold",
                color="#1E293B",
            )

    ax.axhline(0, color=CORAL, linewidth=1.4, linestyle="--", label="Breakeven (₹0 / order)")
    ax.set_xticks(x)
    ax.set_xticklabels(cities, fontsize=10.5, fontweight="bold")
    ax.set_ylabel("Night Contribution Margin per Order (₹)")
    ax.set_ylim(-68, 42)
    ax.set_title("City Night CM/Order Across Fee & Store-Consolidation Scenarios", color=NAVY, pad=12)
    ax.legend(loc="lower left", ncol=2, frameon=True)
    _clean_spines(ax)

    fig.text(
        0.5, -0.02,
        "Simulated scenarios scale Control group (₹25 fee) night volume to 100% of assigned users; 2-store model assumes −15% volume retention loss.",
        ha="center", fontsize=8.5, color=MUTED,
    )
    fig.savefig(FIGURES_DIR / "fig2_city_breakeven.png")
    plt.close(fig)


def make_fig3_novelty_decay(weekly_novelty: list[dict[str, Any]]) -> None:
    """fig3_novelty_decay.png: Dual-panel weekly orders/user & % lift decay (Weeks 9-16)."""
    df = pd.DataFrame(weekly_novelty).sort_values("week_num")
    wks = df["week_num"].to_numpy()
    ctrl_opu = df["control_orders_per_user"].to_numpy()
    free_opu = df["free_orders_per_user"].to_numpy()
    lift = df["lift_pct"].to_numpy()

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10.2, 6.8), sharex=True, gridspec_kw={"height_ratios": [1, 1.1]})

    # Top panel: orders per user
    ax1.plot(wks, free_opu, marker="o", lw=2.3, color=TEAL, label="Free Delivery (Treatment)")
    ax1.plot(wks, ctrl_opu, marker="s", lw=2.3, color=NAVY, label="₹25 Fee (Control)")
    ax1.fill_between(wks, ctrl_opu, free_opu, where=(free_opu >= ctrl_opu), color=TEAL, alpha=0.12)
    ax1.set_ylabel("Night Orders / Assigned User")
    ax1.set_title("Free-Delivery Experiment: Weekly Novelty Decay (Weeks 9–16)", color=NAVY, pad=10)
    ax1.legend(loc="upper right")
    ax1.set_ylim(0.05, 0.145)
    _clean_spines(ax1)

    # Bottom panel: % lift
    colors = [TEAL if v >= 5 else AMBER if v >= 0 else CORAL for v in lift]
    bars = ax2.bar(wks, lift, width=0.58, color=colors, edgecolor="white", linewidth=0.8)
    ax2.axhline(0, color="#334155", linewidth=1.0)
    for x_val, y_val in zip(wks, lift):
        offset = 1.2 if y_val >= 0 else -1.5
        va = "bottom" if y_val >= 0 else "top"
        ax2.text(x_val, y_val + offset, f"{y_val:+.2f}%", ha="center", va=va, fontsize=8.8, fontweight="bold", color="#1E293B")

    # Callout annotations for Week 9 and Week 16
    ax2.annotate(
        "Launch spike\n(novelty + trials)",
        xy=(wks[0], lift[0]),
        xytext=(wks[0] + 0.9, lift[0] - 4),
        arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.0),
        fontsize=8.5,
        color=NAVY,
        fontweight="bold",
    )
    ax2.annotate(
        "Effect vanished\nby Week 16",
        xy=(wks[-1], lift[-1]),
        xytext=(15.05, 24.0),
        ha="center",
        arrowprops=dict(arrowstyle="->", color=CORAL, lw=1.0),
        fontsize=8.5,
        color=CORAL,
        fontweight="bold",
    )

    ax2.set_xlabel("Experiment Week (Week 9 = 28 Sep 2026 Launch)")
    ax2.set_ylabel("Weekly Lift (%)")
    ax2.set_ylim(-6, 44)
    ax2.set_xticks(wks)
    ax2.set_xticklabels([f"Wk {int(w)}" for w in wks])
    _clean_spines(ax2)

    fig.text(
        0.5, -0.01,
        "Source: Zippto Night Owl RCT (n = 21,098 Free Delivery, 20,902 Control; SRM p = 0.339). Overall blended 8-week lift = +14.85%.",
        ha="center", fontsize=8.5, color=MUTED,
    )
    fig.savefig(FIGURES_DIR / "fig3_novelty_decay.png")
    plt.close(fig)


def make_fig4_demand_forecast(forecast_data: dict[str, Any]) -> None:
    """fig4_demand_forecast.png: Weeks 9-16 actuals + Weeks 17-20 OLS forecast with 95% PI."""
    hist = pd.DataFrame(forecast_data["history"])
    fc = pd.DataFrame(forecast_data["forecast_weeks_17_20"])

    fig, ax = plt.subplots(figsize=(10.2, 5.4))

    ax.plot(
        hist["week_num"],
        hist["actual_blended_orders"],
        marker="o",
        lw=2.0,
        ls=":",
        color=SLATE,
        label="Actual Blended (50% Free Del)",
    )
    ax.plot(
        hist["week_num"],
        hist["scaled_control_orders"],
        marker="s",
        lw=2.4,
        color=NAVY,
        label="Control Scaled to 100% Users (₹25 Fee)",
    )

    # Connect Week 16 to forecast line
    last_w = int(hist["week_num"].iloc[-1])
    last_fit = float(hist["fitted_orders"].iloc[-1])
    fc_x = np.concatenate([[last_w], fc["week_num"].to_numpy()])
    fc_y = np.concatenate([[last_fit], fc["forecast_orders"].to_numpy()])
    fc_lo = np.concatenate([[last_fit], fc["pi_95_low"].to_numpy()])
    fc_hi = np.concatenate([[last_fit], fc["pi_95_high"].to_numpy()])

    ax.plot(hist["week_num"], hist["fitted_orders"], lw=1.5, ls="--", color=TEAL, alpha=0.8)
    ax.plot(fc_x, fc_y, marker="D", lw=2.5, color=TEAL, label="OLS Forecast (Weeks 17–20)")
    ax.fill_between(fc_x, fc_lo, fc_hi, color=TEAL, alpha=0.18, label="95% Prediction Interval")

    for _, row in fc.iterrows():
        ax.text(
            row["week_num"],
            row["forecast_orders"] + 85,
            f"{row['forecast_orders']:,.0f}",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
            color=TEAL,
        )

    ax.axvline(16.5, color="#94A3B8", linestyle="--", linewidth=1.2)
    ax.text(16.6, ax.get_ylim()[1] * 0.96, "Forecast →", fontsize=8.5, color=MUTED, va="top")

    all_wks = list(range(9, 21))
    ax.set_xticks(all_wks)
    ax.set_xticklabels([f"Wk {w}" for w in all_wks])
    ax.yaxis.set_major_formatter(mticker.StrMethodFormatter("{x:,.0f}"))
    ax.set_xlabel("Week Number")
    ax.set_ylabel("Weekly Night Orders")
    ax.set_title(
        f"4-Week Night Demand Forecast (₹25 Fee Baseline, {forecast_data['slope_orders_per_week']:+.1f} ord/wk)",
        color=NAVY,
        fontsize=12,
        pad=12,
    )
    ax.legend(loc="lower right")
    _clean_spines(ax)

    fig.text(
        0.5, -0.02,
        f"OLS fit on scaled Control weekly night orders (Weeks 9–16; R² = {forecast_data['r_squared']:.3f}).",
        ha="center", fontsize=8.5, color=MUTED,
    )
    fig.savefig(FIGURES_DIR / "fig4_demand_forecast.png", bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    _apply_chart_style()

    con = duckdb.connect(database=":memory:")
    user_df = build_user_experiment_table(con)

    m1_audit = json.loads(M1_AUDIT_PATH.read_text(encoding="utf-8"))
    q12_answers = json.loads(Q12_PATH.read_text(encoding="utf-8"))

    m2 = compute_m2_unit_economics(con, user_df)
    m4 = compute_m4_experiment(con, user_df)
    halo = compute_bonus_halo(user_df)
    forecast = compute_bonus_forecast(
        m4["weekly_novelty"],
        n_total=len(user_df),
        n_ctrl=m4["randomisation_checks"]["srm"]["n_control"],
    )

    snapshot = {
        "m1_audit": m1_audit,
        "q12_answers": q12_answers,
        "m2_unit_economics": m2,
        "m4_experiment": m4,
        "bonus_halo": halo,
        "bonus_forecast": forecast,
    }
    SNAPSHOT_PATH.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")

    make_fig1_margin_waterfall(m2["by_daypart"])
    make_fig2_city_breakeven(m2["decision_scenarios"])
    make_fig3_novelty_decay(m4["weekly_novelty"])
    make_fig4_demand_forecast(forecast)

    # Concise terminal summary
    print("\n" + "=" * 72)
    print("ZIPPTO NIGHT OWL — DAY 2 ANALYSIS ENGINE COMPLETE")
    print("=" * 72)
    print(f"user_experiment.parquet rows : {len(user_df):,}")
    srm = m4["randomisation_checks"]["srm"]
    cb = m4["randomisation_checks"]["city_balance"]
    pre_o = m4["randomisation_checks"]["pre_launch_orders"]
    print(f"SRM check                    : chi2={srm['chi2']:.4f}, p={srm['p_value']:.4f} (passed={srm['passed']})")
    print(f"City balance check           : chi2={cb['chi2']:.4f}, p={cb['p_value']:.4f} (passed={cb['passed']})")
    print(f"Pre-launch orders balance    : diff={pre_o['diff']:+.4f}, p={pre_o['p_value']:.4f}")

    print("\n--- M2 Simulated Decision Scenarios (INR 25 Fee) ---")
    for r in m2["decision_scenarios"]:
        print(
            f"  {r['city']:<10} | Actual: {r['actual_cm_per_order']:+6.2f} "
            f"| 4-Store: {r['sim_4store_cm_per_order']:+6.2f} ({r['sim_4store_total_cm_8w']:+10,.0f}) "
            f"| 2-Store (-15%): {r['sim_2store_cm_per_order']:+6.2f} ({r['sim_2store_total_cm_8w']:+10,.0f})"
        )

    print("\n--- M4 Key Experiment Metrics ---")
    for t in m4["post_launch_tests"]:
        lift_s = f"{t['pct_lift']:+.2f}%" if t["pct_lift"] is not None else "n/a"
        print(
            f"  {t['metric']:<32} | diff={t['diff']:+8.4f} | lift={lift_s:>8} | p={t['p_value']:.3e}"
        )

    print("\n--- Weekly Novelty Decay ---")
    for w in m4["weekly_novelty"]:
        print(f"  Wk {w['week_num']:2d} | ctrl={w['control_orders']:4d} | free={w['free_orders']:4d} | lift={w['lift_pct']:+6.2f}%")

    print("\n--- Bonus Halo ---")
    print(f"  Causal RCT Day Orders/User : diff={halo['causal_rct']['diff']:+.4f}, p={halo['causal_rct']['p_value']:.4f}")
    print(f"  Obs DiD day_delta          : {halo['observational_did']['did_delta']:+.4f}, p={halo['observational_did']['p_value']:.3e}")

    print("\n--- Bonus 4-Week Forecast (Scaled Control) ---")
    for f in forecast["forecast_weeks_17_20"]:
        print(f"  Wk {f['week_num']} | {f['forecast_orders']:,.1f}  (95% PI: {f['pi_95_low']:,.1f} – {f['pi_95_high']:,.1f})")

    print("\nExports:")
    print(f"  - {USER_EXP_PARQUET}")
    print(f"  - {SNAPSHOT_PATH}")
    for name in (
        "fig1_margin_waterfall.png",
        "fig2_city_breakeven.png",
        "fig3_novelty_decay.png",
        "fig4_demand_forecast.png",
    ):
        print(f"  - report/figures/{name}")
    print("=" * 72 + "\n")


if __name__ == "__main__":
    main()
