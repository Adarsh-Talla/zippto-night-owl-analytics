"""Day 1 pipeline: run DuckDB cleaning views, M1 audit, 12 questions, and export artifacts."""

from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

ROOT = Path(__file__).resolve().parent.parent
SQL_VIEWS_PATH = ROOT / "sql" / "01_cleaning_views.sql"
SQL_QUESTIONS_PATH = ROOT / "sql" / "02_twelve_questions.sql"
PROCESSED_DIR = ROOT / "data" / "processed"


def _json_safe(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def parse_numbered_queries(sql_text: str) -> dict[str, str]:
    """Split a SQL file into standalone queries keyed by Q1..Q12."""
    pattern = re.compile(r"^--\s*(Q\d+)\s*$", re.MULTILINE)
    matches = list(pattern.finditer(sql_text))
    queries: dict[str, str] = {}
    for idx, match in enumerate(matches):
        key = match.group(1)
        start = match.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(sql_text)
        query = sql_text[start:end].strip().rstrip(";").strip()
        if query:
            queries[key] = query
    return queries


def compute_m1_audit(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Compute M1 before/after cleaning audit metrics."""
    raw_rows = con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]
    utc_raw_rows = con.execute(
        "SELECT COUNT(*) FROM raw_orders WHERE source_system = 'legacy_pos'"
    ).fetchone()[0]
    app_raw_rows = con.execute(
        "SELECT COUNT(*) FROM raw_orders WHERE source_system = 'app'"
    ).fetchone()[0]

    raw_city_variants = con.execute(
        "SELECT COUNT(DISTINCT raw_city) FROM orders_standardized"
    ).fetchone()[0]
    canonical_cities = con.execute(
        "SELECT COUNT(DISTINCT city) FROM orders_standardized"
    ).fetchone()[0]
    city_spelling_fixes = con.execute(
        "SELECT COUNT(*) FROM orders_standardized WHERE raw_city <> city"
    ).fetchone()[0]

    dedup_rows = con.execute("SELECT COUNT(*) FROM orders_dedup").fetchone()[0]
    total_duplicate_rows_removed = raw_rows - dedup_rows

    distinct_full_rows = con.execute(
        "SELECT COUNT(*) FROM (SELECT DISTINCT * FROM raw_orders)"
    ).fetchone()[0]
    exact_full_row_dupes_removed = raw_rows - distinct_full_rows
    cross_system_or_variant_dupes_removed = (
        total_duplicate_rows_removed - exact_full_row_dupes_removed
    )

    test_orders_removed = con.execute(
        "SELECT COUNT(*) FROM orders_dedup WHERE is_test = TRUE"
    ).fetchone()[0]
    test_delivered_removed = con.execute(
        "SELECT COUNT(*) FROM orders_dedup WHERE is_test = TRUE AND status = 'DELIVERED'"
    ).fetchone()[0]
    test_cancelled_removed = con.execute(
        "SELECT COUNT(*) FROM orders_dedup WHERE is_test = TRUE AND status = 'CANCELLED'"
    ).fetchone()[0]

    unique_refunds = con.execute(
        "SELECT COUNT(*) FROM refunds_by_order"
    ).fetchone()[0]
    refunds_linked = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE has_refund = TRUE"
    ).fetchone()[0]
    refund_rows_dedup = con.execute(
        "SELECT COUNT(*) FROM orders_dedup WHERE status = 'REFUNDED'"
    ).fetchone()[0]

    cancelled_excluded = con.execute(
        "SELECT COUNT(*) FROM orders_dedup WHERE status = 'CANCELLED' AND is_test = FALSE"
    ).fetchone()[0]

    final_cleaned_delivered_rows = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders"
    ).fetchone()[0]
    since_launch_delivered_rows = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE since_launch = TRUE"
    ).fetchone()[0]
    night_orders_since_launch = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE since_launch = TRUE AND is_night = TRUE"
    ).fetchone()[0]

    city_mismatches = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE city <> store_city"
    ).fetchone()[0]
    pre_launch_night_orders = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE is_night = TRUE AND since_launch = FALSE"
    ).fetchone()[0]
    non_night_store_night_orders = con.execute(
        "SELECT COUNT(*) FROM cleaned_orders WHERE is_night = TRUE AND night_enabled = FALSE"
    ).fetchone()[0]

    store_nights_count, zero_order_store_nights, total_fixed_night_cost = con.execute(
        """
        SELECT
            COUNT(*)::INTEGER,
            SUM(CASE WHEN order_count = 0 THEN 1 ELSE 0 END)::INTEGER,
            SUM(fixed_night_cost)
        FROM store_nights_grid
        """
    ).fetchone()

    return {
        "raw_rows": int(raw_rows),
        "utc_raw_rows": int(utc_raw_rows),
        "app_raw_rows": int(app_raw_rows),
        "raw_city_variants": int(raw_city_variants),
        "canonical_cities": int(canonical_cities),
        "city_spelling_fixes": int(city_spelling_fixes),
        "dedup_rows": int(dedup_rows),
        "duplicate_rows_removed": int(total_duplicate_rows_removed),
        "exact_full_row_duplicates_removed": int(exact_full_row_dupes_removed),
        "cross_system_duplicates_removed": int(cross_system_or_variant_dupes_removed),
        "test_orders_removed": int(test_orders_removed),
        "test_delivered_removed": int(test_delivered_removed),
        "test_cancelled_removed": int(test_cancelled_removed),
        "refund_rows_dedup": int(refund_rows_dedup),
        "unique_refunds": int(unique_refunds),
        "refunds_linked": int(refunds_linked),
        "cancelled_excluded": int(cancelled_excluded),
        "final_cleaned_delivered_rows": int(final_cleaned_delivered_rows),
        "since_launch_delivered_rows": int(since_launch_delivered_rows),
        "night_orders_since_launch": int(night_orders_since_launch),
        "city_mismatches_with_stores": int(city_mismatches),
        "pre_launch_night_orders": int(pre_launch_night_orders),
        "non_night_store_night_orders": int(non_night_store_night_orders),
        "store_nights_count": int(store_nights_count),
        "zero_order_store_nights": int(zero_order_store_nights),
        "total_fixed_night_cost": float(total_fixed_night_cost),
    }


def run_twelve_questions(con: duckdb.DuckDBPyConnection) -> dict[str, list[dict[str, Any]]]:
    """Execute Q1..Q12 standalone SQL queries and return JSON-serializable dict."""
    sql_text = SQL_QUESTIONS_PATH.read_text(encoding="utf-8")
    queries = parse_numbered_queries(sql_text)
    results: dict[str, list[dict[str, Any]]] = {}
    for key in sorted(queries.keys(), key=lambda k: int(k[1:])):
        cur = con.execute(queries[key])
        cols = [desc[0] for desc in cur.description]
        rows = cur.fetchall()
        results[key] = [
            {col: _json_safe(val) for col, val in zip(cols, row)}
            for row in rows
        ]
    return results


def export_artifacts(con: duckdb.DuckDBPyConnection) -> None:
    """Export Snappy-compressed Parquet tables."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    orders_out = (PROCESSED_DIR / "orders_clean.parquet").as_posix()
    nights_out = (PROCESSED_DIR / "store_nights.parquet").as_posix()

    con.execute(
        f"COPY (SELECT * FROM cleaned_orders) TO '{orders_out}' (FORMAT PARQUET, COMPRESSION SNAPPY)"
    )
    con.execute(
        f"COPY (SELECT * FROM store_nights_grid) TO '{nights_out}' (FORMAT PARQUET, COMPRESSION SNAPPY)"
    )


def print_summary(audit: dict[str, Any], q12: dict[str, list[dict[str, Any]]]) -> None:
    """Print a clean M1 audit and Q1-Q12 summary table."""
    print("\n" + "=" * 68)
    print("ZIPPTO NIGHT OWL — M1 CLEANING & PARITY AUDIT")
    print("=" * 68)
    rows = [
        ("Raw order rows", f"{audit['raw_rows']:,}"),
        ("UTC raw rows (legacy_pos)", f"{audit['utc_raw_rows']:,}"),
        ("City spelling fixes (raw -> canonical)", f"{audit['city_spelling_fixes']:,} ({audit['raw_city_variants']} -> {audit['canonical_cities']} variants)"),
        ("Duplicates removed (total)", f"{audit['duplicate_rows_removed']:,}"),
        ("  - Exact full-row duplicates", f"{audit['exact_full_row_duplicates_removed']:,}"),
        ("  - Cross-system / non-exact duplicates", f"{audit['cross_system_duplicates_removed']:,}"),
        ("Test orders removed (dedup)", f"{audit['test_orders_removed']:,} ({audit['test_delivered_removed']:,} del / {audit['test_cancelled_removed']:,} can)"),
        ("Refund rows linked to delivered", f"{audit['refunds_linked']:,} / {audit['unique_refunds']:,}"),
        ("Cancelled orders excluded (non-test)", f"{audit['cancelled_excluded']:,}"),
        ("Final cleaned delivered rows (16 wks)", f"{audit['final_cleaned_delivered_rows']:,}"),
        ("Since-launch delivered rows (wk 9-16)", f"{audit['since_launch_delivered_rows']:,}"),
        ("Night orders since launch (00-03 IST)", f"{audit['night_orders_since_launch']:,}"),
        ("City mismatches with stores.csv", f"{audit['city_mismatches_with_stores']:,}"),
        ("Pre-launch night orders", f"{audit['pre_launch_night_orders']:,}"),
        ("Night orders at non-night stores", f"{audit['non_night_store_night_orders']:,}"),
        ("Store-nights grid (0-order nights)", f"{audit['store_nights_count']:,} ({audit['zero_order_store_nights']:,} zero-order)"),
        ("Total fixed night store cost (INR)", f"{audit['total_fixed_night_cost']:,.2f}"),
    ]
    for label, val in rows:
        print(f"{label:<42} {val:>24}")

    print("\n" + "=" * 68)
    print("THE 12 BUSINESS QUESTIONS (Q1 - Q12)")
    print("=" * 68)
    for key, data in q12.items():
        print(f"\n[{key}]")
        for record in data:
            formatted = ", ".join(f"{k}={v}" for k, v in record.items())
            print(f"  {formatted}")
    print("\n" + "=" * 68)
    print("Exports written to data/processed/:")
    print("  - orders_clean.parquet")
    print("  - store_nights.parquet")
    print("  - m1_audit.json")
    print("  - q12_answers.json")
    print("=" * 68 + "\n")


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(database=":memory:")
    con.execute(SQL_VIEWS_PATH.read_text(encoding="utf-8"))

    audit = compute_m1_audit(con)
    q12 = run_twelve_questions(con)
    export_artifacts(con)

    (PROCESSED_DIR / "m1_audit.json").write_text(
        json.dumps(audit, indent=2), encoding="utf-8"
    )
    (PROCESSED_DIR / "q12_answers.json").write_text(
        json.dumps(q12, indent=2), encoding="utf-8"
    )

    print_summary(audit, q12)


if __name__ == "__main__":
    main()
