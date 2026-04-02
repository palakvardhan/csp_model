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

# 1. What are the actual values of device_limit in TRUM?
run('trum_device_limit_values', """
SELECT device_limit, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
WHERE created_on >= DATEADD('month', -3, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
LIMIT 15
""")

# 2. What is the actual date column name?
run('trum_date_cols', """
SELECT column_name, data_type
FROM PROD_DB.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'PUBLIC'
  AND TABLE_NAME = 'T_ROUTER_USER_MAPPING'
ORDER BY ordinal_position
""")

# 3. Can we get CSP recharge counts via router_nas_id?
# Check if there's a table linking router_nas_id to partner
run('tables_with_router_nas', """
SELECT TABLE_SCHEMA, TABLE_NAME
FROM PROD_DB.INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME ILIKE '%ROUTER%' OR TABLE_NAME ILIKE '%NAS%' OR TABLE_NAME ILIKE '%DEVICE%MAP%'
ORDER BY TABLE_SCHEMA, TABLE_NAME
LIMIT 20
""")

# 4. Count recharges via TRUM (device_limit 50 or 100) per CSP, last 3 months via balance sheet join
run('recharge_count_via_trum_join', """
SELECT COUNT(DISTINCT t.ACCOUNT_ID) AS csps_with_50_100_recharges
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
  AND trum.device_limit IN (50, 100)
  AND s.partner_status = 'ACTIVE'
""")
