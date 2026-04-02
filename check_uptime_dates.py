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

# Min and max date in the table
run('date_range', """
SELECT MIN(DATE_IST) AS earliest, MAX(DATE_IST) AS latest, COUNT(*) AS total_rows
FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_HEALTH_VW
""")

# Row count before 2nd March
run('rows_before_2mar', """
SELECT COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_HEALTH_VW
WHERE DATE_IST < '2026-03-02'
""")

# Row count per day around the start date
run('daily_counts_around_start', """
SELECT DATE_IST, COUNT(*) AS row_count, COUNT(DISTINCT PARTNER_ID) AS csps
FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_HEALTH_VW
WHERE DATE_IST >= '2026-01-01'
GROUP BY DATE_IST
ORDER BY DATE_IST
""")
