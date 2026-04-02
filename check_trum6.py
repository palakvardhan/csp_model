import json, urllib.request

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def run(name, sql):
    body = json.dumps({'database':113,'type':'native','native':{'query':sql}}).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type','application/json')
    with urllib.request.urlopen(req, timeout=120) as r:
        d = json.loads(r.read())
    if 'error' in d:
        print(f'FAIL [{name}]: {d["error"]}')
    else:
        cols = [c['name'].lower() for c in d['data']['cols']]
        rows = d['data']['rows']
        print(f'\n=== {name} ===')
        for r in rows:
            print(' ', dict(zip(cols, r)))

# 1. Plan config for the most common plan IDs
run('plan_config_top_ids', """
SELECT id, name, price, speed_limit_mbps, concurrent_devices, time_limit, data_limit
FROM PROD_DB.PUBLIC.T_PLAN_CONFIGURATION
WHERE id IN (14733, 14737, 14739, 15562, 15593, 15561, 15563, 15373)
""")

# 2. Verify: plan split using charges-based approach (last 6 months)
run('plan_split_charges_based', """
SELECT
    CAST(t.ACCOUNT_ID AS VARCHAR) AS csp_id,
    SUM(CASE WHEN trum.charges = 500 THEN 1 ELSE 0 END) AS recharges_50mbps,
    SUM(CASE WHEN trum.charges = 575 THEN 1 ELSE 0 END) AS recharges_100mbps,
    COUNT(*) AS total_recharges,
    ROUND(SUM(CASE WHEN trum.charges = 500 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 1) AS pct_50mbps
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND trum.device_limit = 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1
ORDER BY total_recharges DESC
LIMIT 10
""")

# 3. How many CSPs have plan split data using charges-based approach?
run('plan_split_coverage', """
SELECT COUNT(DISTINCT t.ACCOUNT_ID) AS csps_with_plan_split
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND trum.device_limit = 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
""")
