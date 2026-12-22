# Zippto Night Owl — Project Rules

## Non-Negotiable Data Definitions
1. **Timezone:** `source_system = 'legacy_pos'` timestamps are UTC (`...Z`). Convert to naive IST by adding `INTERVAL 330 MINUTE` (IST is permanently UTC+05:30). `source_system = 'app'` timestamps are already naive IST.
2. **City Standardisation:** Trim whitespace, lowercase, and map all 13 raw variants (`bangalore`, `blr`, `bengaluru`, `bombay`, `mumbai`, `gurgaon`, `gurugram`, `hyd`, `hyderabad`) to `Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`.
3. **Deduplication:** ALWAYS deduplicate on `order_id` (`ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY source_system ASC) = 1`) AFTER standardising timestamps/cities. Never use naive full-row `drop_duplicates()` (misses 2,569 cross-system duplicates).
4. **Test Orders:** Exclude `is_test = TRUE` (`C_TEST_QA` / `T`-prefixed orders).
5. **Refund Linkage:** Separate `status = 'REFUNDED'` rows, strip `-R` from `order_id`, sum negative `gmv` per parent `order_id`, and LEFT JOIN onto `status = 'DELIVERED'` BEFORE applying any date/hour filters.
6. **Time Windows:**
   - `is_night`: `EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3` (00:00–03:59 IST).
   - `since_launch`: `created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'`.
   - `week_num`: `FLOOR(DATEDIFF('day', DATE '2026-08-03', CAST(created_at_ist AS DATE)) / 7)::INTEGER + 1` (Weeks 1–16).
7. **Unit Economics:**
   - `net_revenue = 0.22 * (gmv - discount) + delivery_fee`
   - `var_cm = net_revenue - rider_cost_per_order - 7.0`
   - Fixed night store cost = `₹2,300` per night-enabled store per night across all 16 night-enabled stores × 56 nights (28 Sep–22 Nov 2026) = 896 store-nights (₹20,60,800), structurally including 0-order store-nights via a cross-joined grid.
8. **Single Source of Truth:** Never hardcode KPI numbers in the dashboard or report; read from `data/processed/`.
