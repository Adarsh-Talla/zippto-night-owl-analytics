<div align="center">

# Zippto Night Owl (00:00–04:00 IST) — Unit Economics & A/B Experiment Analytics

*Settling the CFO vs. Growth debate across **340,249 raw order records** (16 weeks, 4 cities) with DuckDB, statistical testing, and a live AI Data Analyst.*

<br/>

[![Launch Live Dashboard](https://img.shields.io/badge/🚀_Launch_Live_Dashboard-4F46E5?style=for-the-badge)](https://zippto-night-owl-analytic.streamlit.app/)
[![Executive Report & CFO Memo (PDF)](https://img.shields.io/badge/📄_Executive_Report_%26_CFO_Memo_(PDF)-0F172A?style=for-the-badge)](./report/Zippto_Night_Owl_Report.pdf)

<br/>

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-SQL_Engine-FFF000?style=flat-square&logo=duckdb&logoColor=black)
![Streamlit](https://img.shields.io/badge/Streamlit-Interactive_App-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-Charts-3F4F75?style=flat-square&logo=plotly&logoColor=white)
![Open-Weight LLM](https://img.shields.io/badge/Open--Weight_LLM-Groq_gpt--oss--120b-10B981?style=flat-square)

</div>

---

## Executive Recommendation

> **Headline Decision:** **Keep midnight delivery running, stop giving away free delivery, and cut Gurugram & Hyderabad from 4 night stores to 2.**

1. **Customers already love midnight delivery:** **85.7%** of night buyers come back to order again, and **80.3%** of orders arrive on time (beating daytime's **66.6%**). Shutting it down throws away **16.9%** of total order volume.
2. **Free delivery stopped working and burns cash:** The order boost faded from **+36.6%** in launch week (W9) to **−0.03%** by Week 16. We are giving away ₹25/order (~₹44k/week) for zero extra orders—and it did **not** make users order more during the day (*p* = 0.275).
3. **Fix the two under-utilised cities to turn profitable:** Once everyone pays the standard ₹25 night fee, **Bengaluru** turns profitable (**+₹7.64/order**) and **Mumbai** breaks even (**−₹1.11/order**). Gurugram and Hyderabad only average **~23 orders/store-night** (needing **37.1** to break even)—halving them from 4 stores to 2 flips Night Owl from a **−₹6.32 lakh loss** to **~₹57k profit** every 8 weeks.

**Next Step / Guardrail:** Pilot the 2-store consolidation in **Hyderabad** for 2 weeks while monitoring **on-time % ≥ 75%** and **refund rate ≤ 3.0%**.

---

## Live Dashboard Highlights

**Open the app:** [https://zippto-night-owl-analytic.streamlit.app/](https://zippto-night-owl-analytic.streamlit.app/)

- **✨ Ask AI Analyst (Signature Feature — DuckDB + Open-Weight LLM):** Ask any plain-English business question and watch **`openai/gpt-oss-120b`** (Groq, with automatic `gpt-oss-20b` fallback) generate and execute a **read-only DuckDB SQL query** in real time—complete with an auto-rendered inline Plotly chart, formatted result table, and expandable SQL audit drawer.
- **📊 Executive Overview:** Board-ready recommendation summary, 3×2 KPI grid (Orders, Net GMV, AOV, Net CM/Order, Repeat Rate, On-Time %), interactive Day vs. Night weekly trend toggle (`Orders | Net GMV | Contribution Margin`), and City → Store-Night drill-down with breakeven thresholds (**37.1** ₹25-fee BE / **47.2** blended BE).
- **💰 Unit Economics & CFO Turnaround Simulator:** Full per-order build-up tables, Night vs. Day `go.Waterfall` charts, pricing/store/retention sliders, 1-click **Apply CFO Recommendation** preset, and live **Breakeven Sensitivity** callout.
- **🧪 Experiment & Forecast:** Randomisation checks (SRM, city balance, pre-launch parity), 9-metric Welch's *t*-test table & 95% CI forest plot, city-filterable Week 9–16 **novelty decay** chart, **Bonus 1** Daytime Halo (Causal RCT + Obs. DiD), and **Bonus 2** 4-week OLS demand forecast (Weeks 17–20).

---

## Verified Metrics Snapshot

All metrics below are generated reproducibly from `data/processed/metrics_snapshot.json` (single source of truth).

| Category | Metric | Verified Value |
| --- | --- | --- |
| **Scale & Coverage** | Raw → Cleaned Delivered Orders | **340,249 → 316,981** (173,726 since launch; **29,343** night orders / **16.89%**) |
| **Data Quality Fixes** | UTC → IST timestamps converted | **102,224** `legacy_pos` rows (`+330 min`) |
| | Duplicates removed (`order_id` dedup) | **3,702** (`1,133` exact + `2,569` cross-system/non-exact) |
| | City spellings standardised | **102,359** rows (`13 raw variants → 4 canonical cities`) |
| | Test orders removed | **900** deduped (`870` delivered / `30` cancelled) |
| | `-R` refund linkage | **10,005 / 10,005** linked to delivered orders |
| **Unit Economics (W9–16)** | Night Contribution Margin / Order | **−₹21.52** (Var CM **+₹48.71** − **₹70.23** store fixed) |
| | Day Contribution Margin / Order | **+₹97.17** |
| | Worst City (Night CM / Order) | **Hyderabad (−₹52.14)**; 4-store total Night P&L = **−₹6.32 L** |
| | CFO Recommendation (8-Week P&L) | **+₹57,130** profit (**+₹6.89 L** swing; 4/4/2/2 stores at ₹25 fee, −15% vol) |
| **A/B Experiment (M4)** | Randomisation / SRM | **21,098** Free vs. **20,902** Control (`χ² = 0.9147`, *p* = **0.3389** — Passed) |
| | Overall Night Orders / User Lift | **+14.85%** (Q12 rounded; Welch's *t*-test **+14.86%**, *p* = 1.66e-10) |
| | Novelty Decay (W9 → W16) | **+36.57%** (Week 9) → **−0.03%** (Week 16) |
| | Night Var CM / Assigned User | **−₹12.48** (**−30.96%**, *p* = 5.50e-48) |
| | Daytime Halo (Causal RCT) | **+0.95%** day orders/user (*p* = **0.275**, not significant) |
| | Daytime Halo (Obs. Diff-in-Diff) | **Δ = −0.053** (*p* = **0.089**, not significant) |
| **Demand Forecast** | Steady-State Night Orders (W17–W20) | **3,501 → 3,521 → 3,541 → 3,560** orders/week (OLS on scaled Control) |

---

## Repository Structure

```text
zippto-night-owl-analytics/
├── .streamlit/
│   ├── config.toml                   # Light-mode Streamlit theme config
│   └── secrets.toml                  # Local GROQ_API_KEY (git-ignored)
├── dashboard/
│   ├── app.py                        # Multi-view Streamlit app (option_menu + 4 views)
│   ├── chat_helper.py                # Groq Text-to-SQL + cached read-only DuckDB
│   ├── data_loader.py                # Column-pruned, downcasted & cached loaders/aggs
│   └── styles.py                     # Night Owl Indigo design system & KPI cards
├── data/
│   ├── processed/
│   │   ├── orders_clean.parquet      # 316,981 cleaned delivered orders (Snappy)
│   │   ├── store_nights.parquet      # 896 store-nights grid (16 stores × 56 nights)
│   │   ├── user_experiment.parquet   # 42,000 assigned users pre/post RCT table
│   │   ├── m1_audit.json             # Before/after cleaning & parity audit
│   │   ├── q12_answers.json          # Exact answers to all 12 business questions
│   │   └── metrics_snapshot.json     # Single source of truth for dashboard & report
│   └── raw/                          # Source CSV/JSON inputs (git-ignored)
├── report/
│   └── figures/                      # 300 DPI publication-ready charts (fig1–fig4)
├── sql/
│   ├── 01_cleaning_views.sql         # 10 DuckDB views enforcing AGENTS.md rules
│   └── 02_twelve_questions.sql       # Standalone SQL queries (-- Q1 through -- Q12)
├── src/
│   ├── 01_clean_and_audit.py         # Day 1 pipeline: clean, audit, Q1–Q12, export
│   └── 02_analysis_engine.py         # Day 2 engine: M2, M4, Halo, Forecast, figures
├── tests/
│   ├── test_day1_parity.py           # Raw, dedup, refund & Q6/Q7/Q12 parity tests
│   └── test_day2_analysis.py         # SRM, novelty, scenario & figure assertions
├── AGENTS.md                         # Non-negotiable data & unit economics rules
├── requirements.txt                  # Lean runtime deps for Streamlit Cloud
└── requirements-dev.txt              # Pipeline & test deps (scipy, matplotlib, pytest)
```

---

## Reproduce Locally

```powershell
# 1. Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Run the Day 1 cleaning & audit pipeline
.\.venv\Scripts\python.exe src/01_clean_and_audit.py

# 3. Run the Day 2 statistical & scenario engine (+ 4 charts)
.\.venv\Scripts\python.exe src/02_analysis_engine.py

# 4. Run the full parity test suite (12/12 assertions)
.\.venv\Scripts\python.exe -m pytest -v

# 5. Launch the interactive dashboard
.\.venv\Scripts\python.exe -m streamlit run dashboard/app.py
```

> **Optional AI Chat Key:** Add `GROQ_API_KEY = "gsk_..."` to `.streamlit/secrets.toml` (or Streamlit Community Cloud **Settings → Secrets**) to enable live `openai/gpt-oss-120b` Text-to-SQL synthesis. Without a key, starter questions fall back seamlessly to deterministic DuckDB SQL.
