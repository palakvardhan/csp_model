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

# 1. Monthly recharges (device_limit=10): what are data_plan values?
run('data_plan_values', """
SELECT data_plan, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
WHERE device_limit = 10
  AND created_on >= DATEADD('month', -3, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10
""")

# 2. Top selected_plan_id values for monthly recharges
run('selected_plan_ids', """
SELECT selected_plan_id, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
WHERE device_limit = 10
  AND created_on >= DATEADD('month', -3, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
LIMIT 20
""")

# 3. Check if there's a plan table linking plan_id to speed/description
run('plan_tables', """
SELECT TABLE_SCHEMA, TABLE_NAME
FROM PROD_DB.INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME ILIKE '%PLAN%'
ORDER BY TABLE_SCHEMA, TABLE_NAME
LIMIT 20
""")

# 4. Does T_ACCOUNT_BALANCE_SHEET1 have any plan-related column?
run('balance_sheet_columns', """
SELECT COLUMN_NAME, DATA_TYPE
FROM PROD_DB.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'PUBLIC'
  AND TABLE_NAME = 'T_ACCOUNT_BALANCE_SHEET1'
ORDER BY ORDINAL_POSITION
""")

# 5. Sample balance sheet rows with commission added, joined to TRUM
run('balance_trum_sample', """
SELECT
    t.TRANSACTION_ID,
    t.ACCOUNT_ID,
    t.BALANCE - t.OLD_BALANCE AS commission,
    trum.device_limit,
    trum.data_plan,
    trum.selected_plan_id,
    trum.charges,
    trum.time_plan
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND trum.device_limit = 10
  AND t.ADDED_TIME >= DATEADD('month', -1, CURRENT_DATE)
ORDER BY commission DESC
LIMIT 10
""")
