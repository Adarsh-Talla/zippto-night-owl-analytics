"""Automated PDF parity verification for Zippto Night Owl executive report."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent
PDF_PATH = ROOT / "report" / "Zippto_Night_Owl_Report.pdf"
SNAPSHOT_PATH = ROOT / "data" / "processed" / "metrics_snapshot.json"


@pytest.fixture(scope="module")
def pdf_pages() -> list[str]:
    assert PDF_PATH.exists(), f"Missing {PDF_PATH}; run src/03_build_report.py first."
    reader = PdfReader(str(PDF_PATH))
    return [(page.extract_text() or "") for page in reader.pages]


@pytest.fixture(scope="module")
def snapshot() -> dict:
    assert SNAPSHOT_PATH.exists(), f"Missing {SNAPSHOT_PATH}."
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


def test_pdf_exists_and_page_count(pdf_pages: list[str]) -> None:
    assert 8 <= len(pdf_pages) <= 12, f"Expected 8-12 pages, got {len(pdf_pages)}"


def test_page1_cfo_memo(pdf_pages: list[str]) -> None:
    page1 = pdf_pages[0]
    assert "Chief Financial Officer" in page1
    for term in ("Keep", "25", "Hyderabad", "Gurugram"):
        assert term in page1, f"Missing '{term}' on Page 1 CFO Memo"


def test_benchmark_numbers_present(pdf_pages: list[str], snapshot: dict) -> None:
    full_text = "\n".join(pdf_pages)
    required_tokens = [
        # Scale & night share
        f"{snapshot['m1_audit']['final_cleaned_delivered_rows']:,}",  # 316,981
        f"{snapshot['m1_audit']['since_launch_delivered_rows']:,}",   # 173,726
        f"{snapshot['m1_audit']['night_orders_since_launch']:,}",     # 29,343
        "16.89%",
        # AOV & on-time
        "475.08",
        "575.30",
        "80.31%",
        "66.58%",
        # Unit economics, repeat & refund
        "21.52",
        "97.17",
        "52.14",
        "85.72%",
        "2.72%",
        "1.81%",
        # Data cleaning & experiment
        f"{snapshot['m1_audit']['duplicate_rows_removed']:,}",        # 3,702
        f"{snapshot['m1_audit']['utc_raw_rows']:,}",                  # 102,224
        "14.85%",
        "36.57%",
        "0.03%",
    ]
    missing = [tok for tok in required_tokens if tok not in full_text]
    assert not missing, f"Missing benchmark numbers in PDF: {missing}"


def test_q1_to_q12_and_m7_present(pdf_pages: list[str]) -> None:
    full_text = "\n".join(pdf_pages)
    for i in range(1, 13):
        assert f"Q{i}" in full_text, f"Missing Q{i} in PDF"
    assert ("AI Usage" in full_text) or ("AI Judgment" in full_text)
    assert "M7" in full_text
