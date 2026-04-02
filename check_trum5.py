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

# 1. Charges distribution for monthly recharges (device_limit=10)
run('charges_distribution', """
SELECT ROUND(charges, 0) AS charge_amount, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
WHERE device_limit = 10
  AND created_on >= DATEADD('month', -3, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
LIMIT 20
""")

# 2. T_PLAN_CONFIGURATION: see if it has speed/bandwidth info
run('plan_config_sample', """
SELECT *
FROM PROD_DB.PUBLIC.T_PLAN_CONFIGURATION
LIMIT 5
""")

# 3. plan_config columns
run('plan_config_cols', """
SELECT COLUMN_NAME, DATA_TYPE
FROM PROD_DB.INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = 'PUBLIC'
  AND TABLE_NAME = 'T_PLAN_CONFIGURATION'
ORDER BY ORDINAL_POSITION
""")

# 4. Plan IDs with their charges in TRUM (to map plan_id -> speed)
run('plan_id_to_charges', """
SELECT selected_plan_id, ROUND(charges, 0) AS charge_amount, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING
WHERE device_limit = 10
  AND created_on >= DATEADD('month', -3, CURRENT_DATE)
GROUP BY 1, 2
ORDER BY 3 DESC
LIMIT 20
""")
