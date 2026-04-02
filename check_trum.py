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

# 1. Sample columns in TRUM to understand the table
run('trum_sample', """
SELECT *
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
LIMIT 3
""")

# 2. Date range in TRUM
run('trum_date_range', """
SELECT MIN(CREATED_AT) AS earliest, MAX(CREATED_AT) AS latest, COUNT(*) AS total_rows
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
""")

# 3. CSPs with recharges in TRUM (last 3 months) vs T_ACCOUNT_BALANCE_SHEET1
run('trum_csp_count_3m', """
SELECT COUNT(DISTINCT t.ACCOUNT_ID) AS csps_with_recharges
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
JOIN PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    ON trum.TRANSACTION_ID = t.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
""")

# 4. Can TRUM give us recharge counts directly per CSP for last 3 months?
# Try joining TRUM to get partner_account_id without going through balance sheet
run('trum_direct_csp_count', """
SELECT COUNT(DISTINCT trum.PARTNER_ID) AS csps_with_recharges
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON trum.PARTNER_ID = s.partner_account_id
WHERE trum.CREATED_AT >= DATEADD('month', -3, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
""")

# 5. Recharge count per CSP from TRUM directly (top 10)
run('trum_top_csps_direct', """
SELECT
    CAST(trum.PARTNER_ID AS VARCHAR) AS csp_id,
    s.partner_name AS csp_name,
    COUNT(*) AS recharges_in_trum,
    SUM(CASE WHEN trum.device_limit = 50  THEN 1 ELSE 0 END) AS cnt_50mbps,
    SUM(CASE WHEN trum.device_limit = 100 THEN 1 ELSE 0 END) AS cnt_100mbps
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON trum.PARTNER_ID = s.partner_account_id
WHERE trum.CREATED_AT >= DATEADD('month', -3, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1, 2
ORDER BY 3 DESC
LIMIT 10
""")
