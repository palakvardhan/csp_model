# CSP Model — Session Notes
**Last updated:** 26 March 2026

---

## Changes Made This Session

### 1. "View CSPs →" Inline Drill-Down Buttons
**Problem:** Buttons below driver cards weren't navigating anywhere (Streamlit can't switch tabs programmatically).
**Fix:** Changed to inline drill-down table using `st.session_state["card_drill"]` toggle. Clicking a button shows/hides a table below the cards without leaving the page.

Cards affected:
- Fixed Commission → shows top CSPs by fixed payout
- Bonuses → Ix → shows top CSPs by bonus income
- Device Penalty → shows top CSPs by penalty amount

---

### 2. "No Data" Bug for Last 1 / Last 2 Cycles
**Root cause:** Snowflake stores monthly records as first-of-month (e.g. `2026-02-01`). Cycles start on the 16th, so cutoff was `2026-02-16`. Filter `month >= 2026-02-16` excluded the Feb record entirely.
**Fix:** Floor the cutoff to month start: `cutoff.replace(day=1)`.

---

### 3. Removed "Last 1 Cycle" Option
March 2026 Snowflake data doesn't exist yet. Cycle options: `[2, 3, 6]` — default is 3 cycles.

---

### 4. Device Penalty — Per-Device Calculation
**Before:** `total_devices × ₹2/day × 1 day` (flat, not date-aware)
**After:** Per-device using actual `partner_received_at` date from `WIOM_DEVICE_DATA_RAHUL`

```
chargeable_days = max(0, days_since_receipt − grace_period)
device_penalty  = chargeable_days × ₹2
```

`SQL_IDLE_DEVICES` changed from aggregated to per-device rows. `load_idle_devices()` updated with UTC date handling.

---

### 5. Device Return % Cohort Parameter
New sidebar parameter: expected % of devices a CSP returns within the grace period — varies by device count bucket.

| Bucket | Default Return % |
|---|---|
| 0–10 devices | 0% |
| 10–50 devices | 15% |
| 50–150 devices | 30% |
| 150+ devices | 50% |

**Math:** `effective_idle = device_count × (1 − return_pct)` → penalty applied on effective_idle only.
Shown in Device Penalty tab as a cohort breakdown table (CSP count / avg devices / return % / avg & median penalty per bucket).

---

### 6. Inactive CSP Logic — Added Active Customer Check
**Before:** Inactive = zero recharges in selected period
**After:** Inactive = zero recharges AND zero active customers

CSPs with quarterly-plan customers (plan still running) are now correctly classified as active.

**New data source:** `PROD_DB.PUBLIC.ACTIVE_CUST` table → `load_active_customers()`

```python
model["is_active"] = (model["avg_recharges"] > 0) | (model["csp_id"].isin(_csp_with_active_cust))
```

Result: 44 inactive CSPs. 19 have truly zero customers.

---

### 7. Near-Miss CSPs — Moved to Bonus Planner Tab
Removed from "Who qualifies for payout?" metrics row and from Ix Score tab.
Now lives at the bottom of Bonus Planner tab — correct context since this is where bonus decisions are made.

---

### 8. New Computed Model Columns

| Column | Formula | Purpose |
|---|---|---|
| `penalty_pct` | `post_penalty / pre_income` | Penalty as % of income |
| `recharge_trend` | Last month vs prior avg from `df_fixed` | Growing / Stable / Declining / Zombie |
| `risk_score` | `0.4×income_loss + 0.3×Ix_gap + 0.3×penalty_burden` (0–1) | Composite risk index |
| `action_tag` | Rule-based priority segment | Critical / Near Miss / At Risk / Scale Now / Zombie / Deprioritize / Stable |

**`action_tag` priority logic (first match wins):**
- **Zombie** — active customers but 0 recharges in window
- **Critical** — risk_score > 0.7 AND income > median
- **Near Miss** — within 10 Ix points of bonus threshold
- **At Risk** — risk_score > 0.4
- **Scale Now** — low penalty, declining trend, has recharges
- **Deprioritize** — below P25 income + risk_score > 0.5
- **Stable** — everything else

**Important:** `active_model` must be refreshed after `action_tag` is computed (it's a slice of `model` taken earlier):
```python
model["action_tag"] = model.apply(_action_tag, axis=1)
active_model = model[model["is_active"]]  # refresh here
```

---

### 9. Command View (above tabs)
5 dynamic action bullets always visible above tabs:
- 🔴 N Critical CSPs — combined PRE income at risk
- 🟢 ₹X upside if near-miss CSPs cross Ix threshold
- 🔴 N CSPs where penalty > 20% of income
- 🟡 N CSPs with declining recharge trend
- ⚠️ Revenue concentration: Top 10 = X% of total

---

### 10. Focus List (top 20 CSPs to act on)
Expandable panel above tabs. Ranked by `risk_score × pre_income`.
Columns: CSP / Zone / Tag / Issue / ₹ at Stake/cycle / Ix Score / Risk Score / Trend / Action
Color coded by action_tag.

---

### 11. Expanded Severity Metrics (8 total, 2 rows)
Added to existing "How severe is the impact?" section:
- **Earning 0 Ix bonus** — X% (N CSPs) — scoring below threshold, fixed ₹300 only
- **Penalty > 20% of income** — N CSPs — penalty eating earnings
- **Recharge trend declining** — N CSPs (X%)
- **Revenue concentration** — Top 10 = X% of total

---

### 12. Income Trend Charts (tab1, top)
Two side-by-side line charts added at the top of Overview tab:
- Avg recharges/CSP per month (last 6 months)
- Active CSP count per month

Answers: "Is the network growing or declining?"

---

### 13. Bonus Planner Before/After Summary (tab6)
4 always-visible metrics above the segment sliders:
- Flat ₹300 total payout/cycle (baseline)
- CSPs better off at flat ₹300
- CSPs worse off at flat ₹300
- Avg income drop per losing CSP

Anchors the "before" so slider changes feel meaningful.

---

### 14. CSP Impact Table (tab3) Upgraded
- New filter: Action Tag dropdown
- New columns: Action / Trend / Risk Score / Penalty % of Income
- Sorted by Risk Score descending (highest risk first)
- Color coded by action_tag

---

### 15. Bug Fixes This Session (25 Mar)
| Bug | Cause | Fix |
|---|---|---|
| `KeyError: 'action_tag'` | `active_model` sliced before `action_tag` column existed | Refresh `active_model` after `model["action_tag"]` computed |
| `TypeError: tz-naive and tz-aware` | `partner_received_at` came tz-aware from Snowflake | `pd.to_datetime(..., utc=True).dt.tz_convert(None)` in loader |
| `KeyError: 'ont_count'` | `df_devices` changed to per-row, no longer aggregated | Reference `model["ont_count"]` not `df_devices["ont_count"]` |
| Removed table names from UI | Internal Snowflake names exposed in UI text | Stripped all mentions |

---

## Session 26 March 2026 — Part 4 (Bug Fixes + Device Filter)

### 33. StreamlitValueAboveMaxError on Ix threshold inputs
**Cause:** `value=70` was hard-coded on the OK threshold, but `max_value=thr_good-1` could fall below 70 when the user lowered Good threshold.
**Fix:** Both `thr_good` and `thr_ok` now use `min(default, max_value)` so the value is always within bounds.

### 34. Ix threshold defaults changed to 80/70/60
Per product requirement: V.Good ≥ **80**, Good ≥ **70**, OK ≥ **60**.

### 35. Clear button not working
**Cause:** Clear button popped `grid_inc`/`grid_dev` but the selectboxes have separate widget-state keys (`inc_band_sel`, `dev_band_sel`) that persisted independently.
**Fix:** Both clear buttons (grid Clear + "✕ Clear filter" at master table) now also pop `inc_band_sel` and `dev_band_sel`.

### 36. 1203 → 1204 CSP count
**Cause:** `model["is_active"]` filtered out 1 CSP with 0 recharges and 0 active customers. But that CSP is ACTIVE in SUPPLY_MODEL and should be counted.
**Fix:** `model["is_active"] = True` — all 1204 SUPPLY_MODEL ACTIVE CSPs are always in the model. The 0-recharge/0-customer expander now filters directly by those conditions (not `~is_active`).

### 37. Device filter — customer-returned devices only
**Change:** Added `AND d.partner_received_from = 'customer'` to `SQL_IDLE_DEVICES`.
**Why:** Only devices returned from customers (churned installs) should be penalised. WIOM-dispatched stock (new inventory sent directly to partner) excluded.
**Impact:** Filtered from ~57k total → ~40k customer-returned devices.

### 38. Top 30 CSPs by idle devices — bar chart restored
Added horizontal bar chart in Device Penalty tab showing top 30 CSPs by total idle device count.
Each bar shows device count + penalty/cycle as text. Placed between metric cards and cohort table.

### 39. Revenue % toggle brought back
Grid "Cell shows" toggle: `# CSPs | Revenue %`. High-revenue cells marked with `●` (>12% of total PRE revenue).
Caption added: `● = cell accounts for > 12% of total PRE revenue`.

---

## Session 26 March 2026 — Part 3 (Cohort-First Full Rewrite)

### 18. Full Dashboard Redesign
Replaced action-tag-driven prescriptive layout with a 3-layer exploration model:
- **Neutral tags:** Low Activity / High Loss / Near Threshold / High Penalty / High Efficiency / Stable (removed Critical, At Risk, Scale Now, Zombie, Deprioritize)
- **Layer 1:** 4 clickable `st.dataframe(on_select="rerun")` tables — Income Change / Penalty % / Ix Score / Income per Device — each row filters the master table
- **Layer 2:** PRE→POST Movement table, Driver Breakdown table (Median/CSP + Avg/CSP columns), Plan Mix table — all clickable
- **Heatmap:** Device × Income grid — count only in cells, full stats (median income, Ix, penalty) in hover tooltip via `customdata`
- **Master table:** reads `st.session_state["drill_ids"]` AFTER all selection handlers, so first click filters correctly
- **KPI strip:** all 4 metrics show median headline + `Avg X` in grey below via `delta=f"Avg X", delta_color="off"`
- **Tabs reduced to 4:** CSP Lookup / Device Penalty / Ix Score / Payout Planner

---

### Pending Issues (identified 26 Mar, not yet fixed)

#### P1 — "Who qualifies for payout?" section missing
This compliance breakdown was removed during the redesign but needs to be added back.
**What it showed:**
- Compliant CSPs / At Risk / Non-Compliant / Active CSPs (N / 1,204)
- Expandable: "Who are the N truly inactive CSPs? (0 recharges + 0 active customers)"
**Where to put it:** Below the KPI strip / parameter impact row, before Layer 1 distributions.

#### P2 — Ix Score distribution table labels wrong
"80" appears under the "< 70" band — the band label and value don't match.
**Likely cause:** The `_ix_bands` list rows and the `_ix_df` DataFrame row order got misaligned, OR the column "Avg"/"Median" values are pulling from the wrong sub-group.
**Fix needed:** Verify each `_ic_df` row maps to the correct `_ix_bands[i]` entry.

#### P3 — Auto-scroll to master table on row click
When a row is clicked in any Layer 1/2 table, page should auto-scroll down to the master CSP table so the user sees the filtered result without manually scrolling.
**Approach:** `st.components.v1.html('<script>document.getElementById("master-table").scrollIntoView()</script>')` after selection handler, or use an `st.empty()` anchor with a JS injection.

#### P4 — All amounts must be per cycle, not per month
Any figure displayed as "₹X/month" or based on monthly amounts should be divided by `PERIOD_DIV = 2` to show the per-cycle figure.
**Audit needed:** PRE Income/month, POST Income/month labels in CSP Lookup tab metrics and column headers.

#### P5 — Remove "Set top-up bonus per group" sliders from Payout Planner (do later)
The 4-group bonus sliders (High Impact / Medium Impact / Low Impact / Gainers, each with ₹/rcg and +/− buttons) are not useful since payout cannot be changed externally.
**What to remove:** The entire "CSPs auto-grouped by how hard they're hit" section with group sliders, group CSP counts, and scenario cost display.
**What to keep:** Near-miss CSP table, baseline before/after metrics.

### 19. Ix threshold slider labels fixed (sidebar)
Replaced 3 stacked full-width sliders with 3 compact number_inputs in a single row.
Labels now show only the threshold value (not the bonus amount in the label) — avoids "80 under ₹100" confusion.
A summary caption below shows: `OK ≥ 70 · Good ≥ 80 · V.Good ≥ 90`

### 20. penalty_pct formula changed
**Before:** `post_penalty / pre_income`
**After:** `post_penalty / (post_fixed + post_ix)` — penalty as % of POST earnings before penalty.
Label changed everywhere to "Penalty % of earnings".

### 21. Grid as centerpiece
- Multi-metric cells: primary (# CSPs or Revenue %) + secondary (income change / penalty / Ix) side by side
- Mode toggle: Income Change % | Penalty % of earnings | Ix Score (controls cell colour and secondary value)
- View toggle: # CSPs | Revenue % (controls primary value)
- Cell colour: red→yellow→green for change/Ix; green→yellow→red for penalty
- Click via `on_select="rerun"` on plotly chart + guaranteed-working income band + device bucket dropdowns below grid

### 22. Within-cohort distribution table (P10/Median/P90)
Shows after a cohort is selected — 4 metrics × 3 percentiles.
Right side shows top 10 CSPs in cohort sorted by |Chg %|.

### 23. Removed
- Layer 2 tables (PRE→POST Movement, Driver Breakdown, Plan Mix)
- Bonus group sliders and all Payout Planner bonus controls
- Scatter plot, waterfall chart

### 24. Break-even view added
Simple table: 50 Mbps Mix % vs Median/Avg Change %, Median PRE income, Median Penalty %.

### 25. All amounts per cycle
Every ₹ display in dashboard, tabs, and CSP Lookup now uses `/PERIOD_DIV = 2`.
Labels changed from `/month` to `/cycle` throughout.

### 26. Compliance strip re-added (P1 from pending)
`Who qualifies for payout?` section restored below System Summary Strip.
4 metrics + inactive CSP expander.

### 27. Ix Score distribution bands now dynamic
Bands computed from actual threshold values (`thr_ok`, `thr_good`, `thr_vgood`) so labels are always accurate.

### 29. Distribution table UX fixes
- Layout changed from 4 narrow equal columns → 2 rows of 2 wide columns
- "Avg" column dropped from all tables (kept only Band + CSPs + Median)
- "Band" column renamed to the metric name in each table (e.g. "PRE → POST Change", "Penalty % of Earnings", "Ix Score Band")
- Brief explanation line added above each table (not narrative — one sentence describing what the metric means)

### 30. "Income / Device" removed, replaced with "Recharge Trend"
**Income / Device** (PRE income ÷ idle devices) was confusing and not actionable.
**Recharge Trend** (Growing / Stable / Declining / Zombie) replaces it — shows month-over-month volume direction with median income change per group.

### 31. Revenue % removed from grid
Grid now always shows # CSPs as the primary cell metric. The mode toggle (Income Change / Penalty / Ix Score) controls cell colour and the secondary value shown.

### 32. Device Penalty tab metric row fixed
Changed from 6 narrow columns (truncated labels) to 2 rows of 3 columns.
Each metric now has full label + help tooltip.

### 28. Auto-scroll to master table
`st.components.v1.html` JS snippet scrolls to `<a name="master-table">` anchor when drill filter is active.

---

## Session 26 March 2026 — Part 2 (Bug Fixes)

### 16. Bug Fix — `NameError: name 'active_model' is not defined` at line 325
**Root cause:** Two separate ordering problems collapsed into one:
1. `_am = model[model["is_active"]]` was placed at line 325 to compute `n_comp / n_ar / n_nc`.
2. But `model["is_active"]` wasn't set until line 337 (after the active customer merge).
3. So `_am` exploded with a `KeyError: 'is_active'` masquerading as a NameError in some runs.

**Fix:** Moved the entire active customer block (active customer set, `model["active_customers"]`, `model["is_active"]`, zombie override) to **before** the Summary Cards block. Order in `app.py` is now:

```
risk_score computed
↓
active customer block  ← moved up
  model["active_customers"]
  model["is_active"]
  n_active
  zombie override on recharge_trend
↓
summary cards (_am, n_comp, n_ar, n_nc, n_better, n_worse)
↓
active_model first slice (line 346)  ← used for early stats only
↓
... near_miss, action_tag ...
↓
active_model refresh (line 441)  ← definitive, includes all columns
```

### 17. Error message cleanup
Removed date references and "Snowflake" mention from the no-data error message:
- Before: `"Snowflake data for {month} may not be available yet (ETL runs at month-end)..."`
- After: `"Data for the most recent period may not be available yet..."`

---

## Data Sources

| Query | Table | Purpose |
|---|---|---|
| Fixed payout history | `T_ACCOUNT_BALANCE_SHEET1` | PRE fixed commission per month |
| Bonus history | `T_TRANSACTIONS` (DynamoDB) | PRE rating/device/service bonuses |
| Plan split | `T_ROUTER_USER_MAPPING` | % customers on 50 vs 100 Mbps |
| CSP master | `SUPPLY_MODEL` | Name, zone, city, status |
| Idle devices | `WIOM_DEVICE_DATA_RAHUL` | Per-device rows with `partner_received_at` |
| Uptime | `HOURLY_DEVICE_PING_INFLUX` | Ping health per CSP |
| Speed compliance | `TASK_LOGS` | Speed at install (LAG on OTP_VERIFIED) |
| Active customers | `ACTIVE_CUST` | Current active base incl. quarterly plans |

---

## Key Business Rules

| Rule | Value |
|---|---|
| Fixed payout (POST) | ₹300/recharge (Compliant only) |
| Ix bonus — OK | ₹80/recharge (Ix ≥ 70%) |
| Ix bonus — Good | ₹100/recharge (Ix ≥ 80%) |
| Ix bonus — Very Good | ₹120/recharge (Ix ≥ 90%) |
| Device penalty | ₹2/device/chargeable day (post grace period) |
| PERIOD_DIV | 2 (1 month = 2 cycles; all display figures ÷2) |
| New payout live | 1 April 2026 |

---

## Dashboard Structure (current)

```
Sidebar
  └── Cycle selector (2 / 3 / 6 cycles)
  └── Compliance mode + thresholds
  └── Ix Score weights + tier thresholds
  └── Churn assumption (50 Mbps)
  └── Device penalty params + return % cohorts

Above tabs (always visible)
  └── Headline KPI banner
  └── Driver cards (Fixed / Bonus→Ix / Penalty) + drill-down buttons
  └── Severity metrics (8 stats across 2 rows)
  └── Compliance breakdown (4 metrics)
  └── Inactive CSP expander
  └── Command View (5 action bullets)
  └── Focus List (top 20 CSPs — expandable)

Tabs
  ├── Overview Charts    — income trend, bracket migration, scatter, waterfall, top5
  ├── CSP Lookup         — individual CSP deep-dive
  ├── CSP Impact Table   — all CSPs, filterable by zone/compliance/action_tag, sorted by risk
  ├── Device Penalty     — cohort table, bar chart, full penalty table
  ├── Ix Score           — distribution, full score table
  └── Payout Planner     — before/after baseline, group bonus sliders, scenario cost, near-miss table
```
