"""Day 2 analysis engine parity assertions for Zippto Night Owl."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
FIGURES_DIR = ROOT / "report" / "figures"

SNAPSHOT_PATH = PROCESSED_DIR / "metrics_snapshot.json"
USER_EXP_PARQUET = PROCESSED_DIR / "user_experiment.parquet"


@pytest.fixture(scope="module")
def snapshot() -> dict:
    assert SNAPSHOT_PATH.exists(), f"Missing {SNAPSHOT_PATH}; run src/02_analysis_engine.py first."
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_randomisation_and_srm(snapshot: dict) -> None:
    checks = snapshot["m4_experiment"]["randomisation_checks"]
    assert checks["srm"]["p_value"] == pytest.approx(0.3389, abs=0.005)
    assert checks["srm"]["passed"] is True
    assert checks["pre_launch_orders"]["p_value"] > 0.05


def test_weekly_novelty_decay(snapshot: dict) -> None:
    wk = {row["week_num"]: row["lift_pct"] for row in snapshot["m4_experiment"]["weekly_novelty"]}
    assert wk[9] == pytest.approx(36.57, abs=0.05)
    assert wk[16] == pytest.approx(-0.03, abs=0.05)


def test_key_post_launch_effects(snapshot: dict) -> None:
    tests = {row["metric"]: row for row in snapshot["m4_experiment"]["post_launch_tests"]}
    night_cm = tests["Night Var CM / Assigned User"]
    assert night_cm["diff"] == pytest.approx(-12.48, abs=0.05)
    assert night_cm["p_value"] < 1e-40

    day_halo = tests["Day Orders / Assigned User"]
    assert day_halo["p_value"] == pytest.approx(0.275, abs=0.01)
    assert day_halo["significant_5pct"] is False


def test_simulated_4store_cm_per_order(snapshot: dict) -> None:
    sims = {row["city"]: row for row in snapshot["m2_unit_economics"]["decision_scenarios"]}
    assert sims["Bengaluru"]["sim_4store_cm_per_order"] == pytest.approx(7.64, abs=0.05)
    assert sims["Mumbai"]["sim_4store_cm_per_order"] == pytest.approx(-1.11, abs=0.05)
    assert sims["Gurugram"]["sim_4store_cm_per_order"] == pytest.approx(-46.43, abs=0.05)
    assert sims["Hyderabad"]["sim_4store_cm_per_order"] == pytest.approx(-43.29, abs=0.05)


def test_bonus_diff_in_diff(snapshot: dict) -> None:
    did = snapshot["bonus_halo"]["observational_did"]
    assert did["did_delta"] == pytest.approx(-0.0530, abs=0.002)


def test_user_experiment_parquet_and_figures() -> None:
    assert USER_EXP_PARQUET.exists()
    con = duckdb.connect()
    row_count = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{USER_EXP_PARQUET.as_posix()}')"
    ).fetchone()[0]
    assert row_count == 42_000

    for name in (
        "fig1_margin_waterfall.png",
        "fig2_city_breakeven.png",
        "fig3_novelty_decay.png",
        "fig4_demand_forecast.png",
    ):
        fig_path = FIGURES_DIR / name
        assert fig_path.exists(), f"Missing figure {fig_path}"
        assert fig_path.stat().st_size > 10_000, f"Figure too small/empty: {fig_path}"
