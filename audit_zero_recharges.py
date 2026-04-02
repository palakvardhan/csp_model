"""
Find CSPs with uptime/speed data (active) but 0 commission records.
These are the CSPs showing Est. Recharges = 0 despite having Ix scores.
"""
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

# 1. Count: CSPs with uptime data vs CSPs with commission data
run('coverage_comparison', """
SELECT
    (SELECT COUNT(DISTINCT CAST(PARTNER_ID AS VARCHAR))
     FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
     JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON h.PARTNER_ID = s.partner_account_id
     WHERE s.partner_status = 'ACTIVE') AS csps_with_uptime,

    (SELECT COUNT(DISTINCT CAST(t.ACCOUNT_ID AS VARCHAR))
     FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
     JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
     WHERE t.ACTION = 'COMMISSION_ADDED'
       AND (t.BALANCE - t.OLD_BALANCE) > 10
       AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
       AND s.partner_status = 'ACTIVE') AS csps_with_commission_3m
""")

# 2. CSPs WITH uptime data but WITHOUT commission in last 3 months — sample
run('uptime_but_no_commission_sample', """
WITH uptime_csps AS (
    SELECT DISTINCT CAST(h.PARTNER_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON h.PARTNER_ID = s.partner_account_id
    WHERE s.partner_status = 'ACTIVE'
),
commission_csps AS (
    SELECT DISTINCT CAST(t.ACCOUNT_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
)
SELECT u.csp_id, s.partner_name, s.zone, s.city
FROM uptime_csps u
LEFT JOIN commission_csps c ON u.csp_id = c.csp_id
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON u.csp_id = CAST(s.partner_account_id AS VARCHAR)
WHERE c.csp_id IS NULL
ORDER BY s.partner_name
LIMIT 20
""")

# 3. Count total: uptime with no commission
run('uptime_no_commission_count', """
WITH uptime_csps AS (
    SELECT DISTINCT CAST(h.PARTNER_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON h.PARTNER_ID = s.partner_account_id
    WHERE s.partner_status = 'ACTIVE'
),
commission_csps AS (
    SELECT DISTINCT CAST(t.ACCOUNT_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
)
SELECT COUNT(*) AS csps_with_uptime_but_no_commission_3m
FROM uptime_csps u
LEFT JOIN commission_csps c ON u.csp_id = c.csp_id
WHERE c.csp_id IS NULL
""")

# 4. Do those "uptime but no commission" CSPs have ANY balance sheet activity at all?
run('any_balance_activity_for_zero_recharge_csps', """
WITH uptime_csps AS (
    SELECT DISTINCT CAST(h.PARTNER_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON h.PARTNER_ID = s.partner_account_id
    WHERE s.partner_status = 'ACTIVE'
),
commission_csps_3m AS (
    SELECT DISTINCT CAST(t.ACCOUNT_ID AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
),
zero_commission_csps AS (
    SELECT u.csp_id
    FROM uptime_csps u
    LEFT JOIN commission_csps_3m c ON u.csp_id = c.csp_id
    WHERE c.csp_id IS NULL
)
SELECT
    t.ACTION,
    COUNT(*) AS record_count,
    COUNT(DISTINCT t.ACCOUNT_ID) AS distinct_csps,
    MAX(t.ADDED_TIME::date) AS most_recent,
    MIN(t.ADDED_TIME::date) AS earliest
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
WHERE CAST(t.ACCOUNT_ID AS VARCHAR) IN (SELECT csp_id FROM zero_commission_csps)
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10
""")

# 5. Check if SUPPLY_MODEL has a different ID field that might be used
run('supply_model_id_fields', """
SELECT COLUMN_NAME, DATA_TYPE
FROM PROD_DB.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'PUBLIC' AND TABLE_NAME = 'SUPPLY_MODEL'
ORDER BY ORDINAL_POSITION
LIMIT 20
""")
