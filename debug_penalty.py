"""
debug_penalty.py — Full idle device penalty breakdown for a single CSP
Run: python debug_penalty.py
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import pandas as pd
from data_loader import load_idle_devices, load_csp_master

PARTNER_NAME   = "Aditya Digital Cable Network"
PENALTY_RATE   = 2        # ₹/device/day
GRACE_DAYS     = 30       # days before penalty starts
RETURN_PCT     = 0.30     # 30% assumed returned within grace
PERIOD_DIV     = 2        # display ÷2 (one 15-day cycle)

TODAY = pd.Timestamp.now().normalize()

# ── Load data ──────────────────────────────────────────────────────────────────
print("Loading data…")
df_master  = load_csp_master()
df_devices = load_idle_devices()

# Find CSP ID
match = df_master[df_master["csp_name"].str.lower() == PARTNER_NAME.lower()]
if match.empty:
    # fuzzy match
    match = df_master[df_master["csp_name"].str.lower().str.contains(PARTNER_NAME.lower())]
if match.empty:
    print(f"ERROR: Could not find partner '{PARTNER_NAME}'")
    sys.exit(1)

csp_id   = match.iloc[0]["csp_id"]
csp_name = match.iloc[0]["csp_name"]
print(f"\nPartner : {csp_name}  (ID: {csp_id})")
print(f"Today   : {TODAY.date()}")
print(f"Rate    : ₹{PENALTY_RATE}/device/day")
print(f"Grace   : {GRACE_DAYS} days")
print(f"Return% : {int(RETURN_PCT*100)}% assumed returned")
print("=" * 72)

# ── Per-device breakdown ───────────────────────────────────────────────────────
devs = df_devices[df_devices["csp_id"] == csp_id].copy()
devs["days_at_office"]  = (TODAY - devs["partner_received_at"]).dt.days.clip(lower=0)
devs["chargeable_days"] = (devs["days_at_office"] - GRACE_DAYS).clip(lower=0)
devs["raw_penalty"]     = devs["chargeable_days"] * PENALTY_RATE

print(f"\n{'Device ID':<20} {'Category':<10} {'Arrived':<14} {'Days held':>10} {'Chargeable':>11} {'Raw penalty ₹':>14}")
print("-" * 72)
for _, r in devs.sort_values("days_at_office", ascending=False).iterrows():
    print(f"{r['device_id']:<20} {r['device_category']:<10} "
          f"{str(r['partner_received_at'].date()) if pd.notna(r['partner_received_at']) else 'N/A':<14} "
          f"{int(r['days_at_office']):>10,} "
          f"{int(r['chargeable_days']):>11,} "
          f"₹{r['raw_penalty']:>12,.0f}")

# ── Summary ────────────────────────────────────────────────────────────────────
total_devices   = len(devs)
in_grace        = (devs["chargeable_days"] == 0).sum()
charged         = (devs["chargeable_days"] > 0).sum()
raw_total       = devs["raw_penalty"].sum()
after_return    = raw_total * (1 - RETURN_PCT)
per_cycle       = after_return / PERIOD_DIV

print("=" * 72)
print(f"\nTotal idle devices      : {total_devices}")
print(f"  Still in grace period : {in_grace}  (≤{GRACE_DAYS} days, no charge)")
print(f"  Being charged         : {charged}")
print()
print(f"Step 1 — Raw penalty (before return discount)")
print(f"  Σ (chargeable_days × ₹{PENALTY_RATE}) across {charged} devices")
print(f"  = ₹{raw_total:,.0f}")
print()
print(f"Step 2 — Apply {int(RETURN_PCT*100)}% return discount")
print(f"  ₹{raw_total:,.0f} × (1 − {RETURN_PCT}) = ₹{after_return:,.0f}")
print()
print(f"Step 3 — Divide by {PERIOD_DIV} for per-cycle display")
print(f"  ₹{after_return:,.0f} ÷ {PERIOD_DIV} = ₹{per_cycle:,.0f} / cycle")
print()
print(f"  → Shown in dashboard as  −₹{per_cycle:,.0f}")
