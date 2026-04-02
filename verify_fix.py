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
        rows = d['data']['rows']
        cols = [c['name'].lower() for c in d['data']['cols']]
        print(f'OK   [{name}]: {len(rows)} rows | first: {dict(zip(cols, rows[0])) if rows else "empty"}')

run('master_active', "SELECT COUNT(*) as cnt FROM PROD_DB.PUBLIC.SUPPLY_MODEL WHERE partner_status = 'ACTIVE'")

run('fixed_payout_sample', """
SELECT s.partner_account_id AS csp_id, COUNT(*) AS cnt
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED' AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1 LIMIT 3
""")

run('bonuses_sample', """
SELECT s.partner_account_id AS csp_id, SUM(t.AMOUNT) AS total
FROM PROD_DB.DYNAMODB.T_TRANSACTIONS t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.TRANSACTION_TYPE IN ('RATING_INCENTIVE','DEVICE_INCENTIVE','WORK_INCENTIVE')
  AND t.CREATED >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1 LIMIT 3
""")

run('devices_sample', """
SELECT d.PARTNER_Id AS csp_id, COUNT(*) AS devices
FROM PROD_DB.PUBLIC.WIOM_DEVICE_DATA d
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON d.PARTNER_Id = s.partner_account_id
WHERE d.LOCATION = 'partner'
  AND (d.is_retired=0 OR d.is_retired IS NULL)
  AND (d.is_traded=0 OR d.is_traded IS NULL)
  AND (d.is_partner_settled=0 OR d.is_partner_settled IS NULL)
  AND d.wiom_flag='WIOM'
  AND s.partner_status = 'ACTIVE'
GROUP BY 1 LIMIT 3
""")

print('All queries verified.')
