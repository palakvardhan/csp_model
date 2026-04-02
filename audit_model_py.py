"""
Replicate app.py model exactly and count CSPs with avg_recharges = 0
to find the root cause of 0 Est. Recharges.
"""
import json, urllib.request
import pandas as pd
import numpy as np

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def mb(sql):
    body = json.dumps({'database':113,'type':'native','native':{'query':sql}}).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type','application/json')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    if 'error' in d:
        raise RuntimeError(d['error'])
    cols = [c['name'].lower() for c in d['data']['cols']]
    return pd.DataFrame(d['data']['rows'], columns=cols)

print("Loading data (same queries as app.py)...")

# Load fixed payout (last 6 months)
df_fixed = mb("""
SELECT
    CAST(s.partner_account_id AS VARCHAR) AS csp_id,
    DATE_TRUNC('month', t.ADDED_TIME::date) AS month,
    COUNT(*) AS recharge_count,
    SUM(t.BALANCE - t.OLD_BALANCE) AS total_fixed_payout
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1, 2
""")
df_fixed["csp_id"] = df_fixed["csp_id"].astype(str)
df_fixed["month"] = pd.to_datetime(df_fixed["month"], utc=True).dt.tz_convert(None)
df_fixed["total_fixed_payout"] = pd.to_numeric(df_fixed["total_fixed_payout"], errors="coerce")
df_fixed["recharge_count"] = pd.to_numeric(df_fixed["recharge_count"], errors="coerce")
print(f"df_fixed: {len(df_fixed)} rows, {df_fixed['csp_id'].nunique()} unique CSPs")
print(f"df_fixed month range: {df_fixed['month'].min()} to {df_fixed['month'].max()}")
print(f"Sample months: {sorted(df_fixed['month'].unique())[:5]}")

# Load master
df_master = mb("""
SELECT CAST(partner_account_id AS VARCHAR) AS csp_id,
    partner_name AS csp_name, zone, city, partner_status
FROM PROD_DB.PUBLIC.SUPPLY_MODEL WHERE partner_status = 'ACTIVE'
""")
df_master["csp_id"] = df_master["csp_id"].astype(str)
print(f"\ndf_master: {len(df_master)} CSPs")

# Replicate app.py PRE aggregation for pre_months = 3
pre_months = 3
cutoff = pd.Timestamp.now().normalize() - pd.DateOffset(months=pre_months)
print(f"\ncutoff = {cutoff}")

fp = df_fixed[df_fixed["month"] >= cutoff].copy()
print(f"fp (filtered): {len(fp)} rows, {fp['csp_id'].nunique()} unique CSPs")
print(f"Months in fp: {sorted(fp['month'].unique())}")

fp_agg = fp.groupby("csp_id", as_index=False).agg(
    pre_recharges=("recharge_count", "sum"),
    pre_fixed=("total_fixed_payout", "sum"),
    months_n=("month", "nunique"),
)

pre = df_master[["csp_id","csp_name","zone","city"]].drop_duplicates("csp_id").copy()
pre = pre.merge(fp_agg, on="csp_id", how="left")
for c in ["pre_recharges","pre_fixed","months_n"]:
    pre[c] = pd.to_numeric(pre[c], errors="coerce").fillna(0)
pre["avg_recharges"] = pre["pre_recharges"] / pre["months_n"].clip(lower=1)

zero_rcg = pre[pre["avg_recharges"] == 0]
nonzero_rcg = pre[pre["avg_recharges"] > 0]

print(f"\n=== RESULT ===")
print(f"Total CSPs in model: {len(pre)}")
print(f"CSPs with avg_recharges > 0: {len(nonzero_rcg)}")
print(f"CSPs with avg_recharges = 0: {len(zero_rcg)}")
print(f"\nZero-recharge CSPs:")
print(zero_rcg[["csp_id","csp_name","zone","months_n","pre_recharges"]].to_string())

# Check csp_id format sample from both dataframes
print(f"\ndf_master csp_id sample: {list(df_master['csp_id'].head(5))}")
print(f"fp_agg csp_id sample: {list(fp_agg['csp_id'].head(5))}")
print(f"\ndf_master csp_id dtype: {df_master['csp_id'].dtype}")
print(f"fp_agg csp_id dtype: {fp_agg['csp_id'].dtype}")

# Check if there are any format mismatches (e.g., "123.0" vs "123")
master_ids = set(df_master['csp_id'].tolist())
fixed_ids = set(fp_agg['csp_id'].tolist())
in_master_not_fixed = master_ids - fixed_ids
in_fixed_not_master = fixed_ids - master_ids
print(f"\nCSP IDs in master but not in commission data: {len(in_master_not_fixed)}")
print(f"CSP IDs in commission data but not in master: {len(in_fixed_not_master)}")
if in_fixed_not_master:
    print(f"Sample of IDs in commission but not master: {list(in_fixed_not_master)[:5]}")
