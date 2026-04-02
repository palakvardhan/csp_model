import json, urllib.request

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def run(sql):
    body = json.dumps({
        'database': 113, 'type': 'native', 'native': {'query': sql},
        'constraints': {'max-results': 1048576}
    }).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type', 'application/json')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    if 'error' in d: raise RuntimeError(d['error'])
    cols = [c['name'].lower() for c in d['data']['cols']]
    for row in d['data']['rows']:
        print(dict(zip(cols, row)))

# Active customer base by plan — using latest active connections in TRUM
# Customers who recharged in last 30 days by plan (= currently active base)
run("""
SELECT
    CASE
        WHEN trum.charges = 500 THEN '50 Mbps (Rs.500)'
        WHEN trum.charges = 575 THEN '100 Mbps (Rs.575)'
        ELSE 'Other'
    END AS plan,
    COUNT(DISTINCT trum.MOBILE) AS active_customers
FROM PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
JOIN PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t ON trum.TRANSACTION_ID = t.TRANSACTION_ID
WHERE trum.charges IN (500, 575)
  AND t.ADDED_TIME >= DATEADD('day', -30, CURRENT_DATE)
GROUP BY 1
ORDER BY 2 DESC
""")
