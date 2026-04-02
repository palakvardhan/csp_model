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
        print(f'OK   [{name}]: {len(rows)} rows')
        for r in rows[:10]:
            print('  ', dict(zip(cols, r)))

# How many active CSPs total (no zone filter)
run('master_no_zone_filter', """
SELECT COUNT(*) as cnt FROM PROD_DB.PUBLIC.SUPPLY_MODEL
WHERE partner_status != 'Delisted'
""")

# How many with current zone filter
run('master_with_zone_filter', """
SELECT COUNT(*) as cnt FROM PROD_DB.PUBLIC.SUPPLY_MODEL
WHERE partner_status != 'Delisted'
AND zone NOT IN ('NA','PSM_Ravi Kant','V2','PSM_Yogesh','PSM_Fahim')
""")

# What are all the distinct zone values?
run('zones', """
SELECT zone, COUNT(*) as cnt FROM PROD_DB.PUBLIC.SUPPLY_MODEL
WHERE partner_status != 'Delisted'
GROUP BY zone ORDER BY cnt DESC
""")

# What are all distinct partner_status values?
run('statuses', """
SELECT partner_status, COUNT(*) as cnt FROM PROD_DB.PUBLIC.SUPPLY_MODEL
GROUP BY partner_status ORDER BY cnt DESC
""")

# How many CSPs in fixed payout last 6 months
run('fp_csp_count', """
SELECT COUNT(DISTINCT t.ACCOUNT_ID) as cnt
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
WHERE t.ACTION = 'COMMISSION_ADDED'
AND (t.BALANCE - t.OLD_BALANCE) > 10
AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
""")
