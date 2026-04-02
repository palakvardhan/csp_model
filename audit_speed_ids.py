"""
Check if TASK_LOGS ACCOUNT_ID actually corresponds to CSP partner_account_id,
or if it's a different entity (customer/user account).
"""
import json, urllib.request

MB_KEY = 'mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4='
BASE = 'https://metabase.wiom.in/api/dataset'

def run(name, sql):
    body = json.dumps({'database':113,'type':'native','native':{'query':sql}}).encode()
    req = urllib.request.Request(BASE, method='POST', data=body)
    req.add_header('x-api-key', MB_KEY)
    req.add_header('Content-Type','application/json')
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    if 'error' in d:
        print(f'FAIL [{name}]: {d["error"]}')
        return
    cols = [c['name'].lower() for c in d['data']['cols']]
    rows = d['data']['rows']
    print(f'\n=== {name} ({len(rows)} rows) ===')
    for r in rows:
        print(' ', dict(zip(cols, r)))

# 1. How many distinct ACCOUNT_IDs in TASK_LOGS (speed events) match supply model?
run('task_logs_id_match', """
WITH speed_csps AS (
    WITH ev AS (
        SELECT ACCOUNT_ID,
            LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
            EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
        FROM PROD_DB.PUBLIC.TASK_LOGS
        WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
          AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
    )
    SELECT DISTINCT ACCOUNT_ID
    FROM ev
    WHERE EVENT_NAME='OTP_VERIFIED' AND prev_event='SPEED_TEST'
      AND TRY_PARSE_JSON(prev_extra):speed::float > 0
)
SELECT
    COUNT(*) AS total_unique_account_ids_in_speed,
    SUM(CASE WHEN s.partner_account_id IS NOT NULL THEN 1 ELSE 0 END) AS matched_to_supply_model,
    SUM(CASE WHEN s.partner_account_id IS NULL THEN 1 ELSE 0 END) AS not_in_supply_model
FROM speed_csps sc
LEFT JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON sc.ACCOUNT_ID = s.partner_account_id
""")

# 2. Sample of speed ACCOUNT_IDs that DON'T match supply model
run('speed_ids_not_in_supply_model', """
WITH speed_csps AS (
    WITH ev AS (
        SELECT ACCOUNT_ID,
            LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
            EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
        FROM PROD_DB.PUBLIC.TASK_LOGS
        WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
          AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
    )
    SELECT DISTINCT ACCOUNT_ID, COUNT(*) AS install_count
    FROM ev
    WHERE EVENT_NAME='OTP_VERIFIED' AND prev_event='SPEED_TEST'
      AND TRY_PARSE_JSON(prev_extra):speed::float > 0
    GROUP BY 1
)
SELECT sc.ACCOUNT_ID, sc.install_count
FROM speed_csps sc
LEFT JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON sc.ACCOUNT_ID = s.partner_account_id
WHERE s.partner_account_id IS NULL
ORDER BY sc.install_count DESC
LIMIT 10
""")

# 3. How many CSPs have speed data AND are in supply model (active)?
run('speed_csp_supply_match', """
WITH ev AS (
    SELECT ACCOUNT_ID,
        LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
        EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
    FROM PROD_DB.PUBLIC.TASK_LOGS
    WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
      AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
)
SELECT COUNT(DISTINCT ev.ACCOUNT_ID) AS csps_with_speed_in_supply_model
FROM ev
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON ev.ACCOUNT_ID = s.partner_account_id
WHERE ev.EVENT_NAME='OTP_VERIFIED' AND ev.prev_event='SPEED_TEST'
  AND TRY_PARSE_JSON(ev.prev_extra):speed::float > 0
  AND s.partner_status = 'ACTIVE'
""")

# 4. How many of those speed CSPs have commission data in last 3 months?
run('speed_csps_with_without_commission', """
WITH speed_csps AS (
    WITH ev AS (
        SELECT ACCOUNT_ID,
            LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
            EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
        FROM PROD_DB.PUBLIC.TASK_LOGS
        WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
          AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
    )
    SELECT DISTINCT ev.ACCOUNT_ID AS csp_id
    FROM ev
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON ev.ACCOUNT_ID = s.partner_account_id
    WHERE ev.EVENT_NAME='OTP_VERIFIED' AND ev.prev_event='SPEED_TEST'
      AND TRY_PARSE_JSON(ev.prev_extra):speed::float > 0
      AND s.partner_status = 'ACTIVE'
),
commission_csps AS (
    SELECT DISTINCT t.ACCOUNT_ID AS csp_id
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
)
SELECT
    COUNT(*) AS total_speed_csps,
    SUM(CASE WHEN c.csp_id IS NOT NULL THEN 1 ELSE 0 END) AS also_have_commission,
    SUM(CASE WHEN c.csp_id IS NULL THEN 1 ELSE 0 END) AS speed_only_no_commission
FROM speed_csps sp
LEFT JOIN commission_csps c ON sp.csp_id = c.csp_id
""")
