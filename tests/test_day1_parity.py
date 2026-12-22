"""Day 1 parity and data-quality assertions for Zippto Night Owl pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"
AUDIT_PATH = PROCESSED_DIR / "m1_audit.json"
Q12_PATH = PROCESSED_DIR / "q12_answers.json"
ORDERS_PARQUET = PROCESSED_DIR / "orders_clean.parquet"
STORE_NIGHTS_PARQUET = PROCESSED_DIR / "store_nights.parquet"


@pytest.fixture(scope="module")
def audit() -> dict:
    assert AUDIT_PATH.exists(), f"Missing {AUDIT_PATH}; run src/01_clean_and_audit.py first."
    return json.loads(AUDIT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def q12() -> dict:
    assert Q12_PATH.exists(), f"Missing {Q12_PATH}; run src/01_clean_and_audit.py first."
    return json.loads(Q12_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def con() -> duckdb.DuckDBPyConnection:
    assert ORDERS_PARQUET.exists(), f"Missing {ORDERS_PARQUET}"
    assert STORE_NIGHTS_PARQUET.exists(), f"Missing {STORE_NIGHTS_PARQUET}"
    return duckdb.connect(database=":memory:")


def test_raw_and_dedup_counts(audit: dict) -> None:
    assert audit["raw_rows"] == 340_249
    assert audit["utc_raw_rows"] == 102_224
    assert audit["duplicate_rows_removed"] == 3_702


def test_cleaned_order_counts(audit: dict, con: duckdb.DuckDBPyConnection) -> None:
    assert audit["final_cleaned_delivered_rows"] == 316_981
    assert audit["since_launch_delivered_rows"] == 173_726
    assert audit["night_orders_since_launch"] == 29_343

    orders_path = ORDERS_PARQUET.as_posix()
    total, since_launch, night = con.execute(
        f"""
        SELECT
            COUNT(*),
            SUM(CASE WHEN since_launch THEN 1 ELSE 0 END),
            SUM(CASE WHEN since_launch AND is_night THEN 1 ELSE 0 END)
        FROM read_parquet('{orders_path}')
        """
    ).fetchone()
    assert total == 316_981
    assert since_launch == 173_726
    assert night == 29_343


def test_integrity_constraints(audit: dict, con: duckdb.DuckDBPyConnection) -> None:
    assert audit["city_mismatches_with_stores"] == 0
    assert audit["pre_launch_night_orders"] == 0
    assert audit["non_night_store_night_orders"] == 0

    orders_path = ORDERS_PARQUET.as_posix()
    mismatches, pre_launch_night, non_night_store = con.execute(
        f"""
        SELECT
            SUM(CASE WHEN city <> store_city THEN 1 ELSE 0 END),
            SUM(CASE WHEN is_night AND NOT since_launch THEN 1 ELSE 0 END),
            SUM(CASE WHEN is_night AND NOT night_enabled THEN 1 ELSE 0 END)
        FROM read_parquet('{orders_path}')
        """
    ).fetchone()
    assert mismatches == 0
    assert pre_launch_night == 0
    assert non_night_store == 0


def test_refund_linkage(audit: dict, con: duckdb.DuckDBPyConnection) -> None:
    assert audit["unique_refunds"] == 10_005
    assert audit["refunds_linked"] == 10_005

    orders_path = ORDERS_PARQUET.as_posix()
    linked = con.execute(
        f"SELECT COUNT(*) FROM read_parquet('{orders_path}') WHERE has_refund = TRUE"
    ).fetchone()[0]
    assert linked == 10_005


def test_store_nights_grid(con: duckdb.DuckDBPyConnection) -> None:
    nights_path = STORE_NIGHTS_PARQUET.as_posix()
    row_count, total_fixed = con.execute(
        f"SELECT COUNT(*), SUM(fixed_night_cost) FROM read_parquet('{nights_path}')"
    ).fetchone()
    assert row_count == 896
    assert total_fixed == pytest.approx(2_060_800.0, abs=0.01)


def test_q6_q7_q12_parity(q12: dict) -> None:
    q6 = {row["daypart"]: row["cm_per_order"] for row in q12["Q6"]}
    assert q6["night"] == pytest.approx(-21.52, abs=0.01)
    assert q6["day"] == pytest.approx(97.17, abs=0.01)

    q7_worst = q12["Q7"][0]
    assert q7_worst["city"] == "Hyderabad"
    assert q7_worst["cm_per_night_order"] == pytest.approx(-52.14, abs=0.01)

    q12_lifts = {row["lift_pct"] for row in q12["Q12"]}
    assert len(q12_lifts) == 1
    assert next(iter(q12_lifts)) == pytest.approx(14.85, abs=0.01)
