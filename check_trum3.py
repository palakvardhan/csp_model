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

# 1. device_limit values in TRUM during the Oct-Jan window used in SQL_PLAN_SPLIT
run('trum_device_limit_oct_jan', """
SELECT trum.device_limit, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= '2025-10-01'
  AND t.ADDED_TIME < '2026-02-01'
GROUP BY 1
ORDER BY 2 DESC
""")

# 2. How many recharges actually join in the Oct-Jan window?
run('trum_oct_jan_join_count', """
SELECT COUNT(*) AS total_joined,
    SUM(CASE WHEN trum.device_limit = 50  THEN 1 ELSE 0 END) AS d50,
    SUM(CASE WHEN trum.device_limit = 100 THEN 1 ELSE 0 END) AS d100,
    COUNT(DISTINCT t.ACCOUNT_ID) AS csps
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= '2025-10-01'
  AND t.ADDED_TIME < '2026-02-01'
  AND s.partner_status = 'ACTIVE'
""")

# 3. Check what SQL_PLAN_SPLIT actually returns (top 10 CSPs)
run('plan_split_results', """
SELECT
    CAST(t.ACCOUNT_ID AS VARCHAR)                   AS csp_id,
    SUM(CASE WHEN trum.device_limit = 50  THEN 1 ELSE 0 END) AS recharges_50mbps,
    SUM(CASE WHEN trum.device_limit = 100 THEN 1 ELSE 0 END) AS recharges_100mbps,
    COUNT(*)                                        AS total_recharges,
    ROUND(
        SUM(CASE WHEN trum.device_limit = 50  THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0),
    1)                                              AS pct_50mbps
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= '2025-10-01'
  AND t.ADDED_TIME < '2026-02-01'
  AND s.partner_status = 'ACTIVE'
GROUP BY 1
HAVING total_recharges > 0
ORDER BY total_recharges DESC
LIMIT 10
""")
