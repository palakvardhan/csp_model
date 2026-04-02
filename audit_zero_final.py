import json, urllib.request

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def run(name, sql):
    body = json.dumps({'database':113,'type':'native','native':{'query':sql}}).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type','application/json')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    if 'error' in d:
        print(f'FAIL [{name}]: {d["error"]}')
        return
    cols = [c['name'].lower() for c in d['data']['cols']]
    rows = d['data']['rows']
    print(f'\n=== {name} ({len(rows)} rows) ===')
    for r in rows:
        print(' ', dict(zip(cols, r)))

# Python's 3-month filter uses: month >= (today - 3months) = Dec 24, 2025
# Since month is DATE_TRUNC('month'), Dec data = Dec 1 which is < Dec 24 → EXCLUDED
# So Python effectively only sees Jan, Feb, Mar 2026 data.
# Check how many CSPs have commission in Jan/Feb/Mar vs Dec/Nov/Oct

run('commission_by_month', """
SELECT
    DATE_TRUNC('month', t.ADDED_TIME::date) AS month,
    COUNT(DISTINCT t.ACCOUNT_ID) AS unique_csps,
    COUNT(*) AS total_records,
    SUM(t.BALANCE - t.OLD_BALANCE) AS total_commission
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1
ORDER BY 1
""")

# How many CSPs have commission in JAN/FEB/MAR only (Python's 3-month window)?
run('csps_jan_mar_only', """
SELECT COUNT(DISTINCT t.ACCOUNT_ID) AS csps_in_python_3m_window
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND DATE_TRUNC('month', t.ADDED_TIME::date) >= '2026-01-01'
  AND s.partner_status = 'ACTIVE'
""")

# How many active CSPs in supply model total?
run('total_active_csps', """
SELECT COUNT(*) AS total_active FROM PROD_DB.PUBLIC.SUPPLY_MODEL WHERE partner_status = 'ACTIVE'
""")

# CSPs with recharges only BEFORE Jan 2026 (Dec or older) but not in Jan-Mar
# These show 0 recharges in Python's 3-month view
run('csps_pre_jan_not_in_jan_mar', """
WITH jan_mar_csps AS (
    SELECT DISTINCT ACCOUNT_ID
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND DATE_TRUNC('month', t.ADDED_TIME::date) >= '2026-01-01'
      AND s.partner_status = 'ACTIVE'
),
all_6m_csps AS (
    SELECT DISTINCT ACCOUNT_ID
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
)
SELECT COUNT(*) AS csps_active_before_jan_but_not_since
FROM all_6m_csps a
LEFT JOIN jan_mar_csps j ON a.ACCOUNT_ID = j.ACCOUNT_ID
WHERE j.ACCOUNT_ID IS NULL
""")
