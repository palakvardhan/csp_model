import json, urllib.request

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def run(name, sql):
    body = json.dumps({'database':113,'type':'native','native':{'query':sql}}).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type','application/json')
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    if 'error' in d:
        print(f'FAIL [{name}]: {d["error"]}')
    else:
        cols = [c['name'].lower() for c in d['data']['cols']]
        rows = d['data']['rows']
        print(f'\n=== {name} ===')
        for r in rows:
            print(' ', dict(zip(cols, r)))

# Find all tables/views related to ping, uptime, device health
run('tables_with_ping_uptime', """
SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE
FROM PROD_DB.INFORMATION_SCHEMA.TABLES
WHERE TABLE_NAME ILIKE '%PING%'
   OR TABLE_NAME ILIKE '%UPTIME%'
   OR TABLE_NAME ILIKE '%HEALTH%'
   OR TABLE_NAME ILIKE '%DEVICE%STATUS%'
   OR TABLE_NAME ILIKE '%ONLINE%'
ORDER BY TABLE_SCHEMA, TABLE_NAME
""")

# Also check DynamoDB schema for any device tables
run('dynamodb_device_tables', """
SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE
FROM PROD_DB.INFORMATION_SCHEMA.TABLES
WHERE TABLE_SCHEMA = 'DYNAMODB'
  AND (TABLE_NAME ILIKE '%DEVICE%' OR TABLE_NAME ILIKE '%PING%' OR TABLE_NAME ILIKE '%HEALTH%')
ORDER BY TABLE_NAME
""")
