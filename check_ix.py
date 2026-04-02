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

# How many CSPs have uptime data at all?
run('csps_with_uptime', """
SELECT COUNT(DISTINCT PARTNER_ID) as cnt
FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_HEALTH_VW
WHERE DATE_IST >= '2026-03-02'
""")

# How many CSPs have speed data?
run('csps_with_speed', """
WITH events AS (
    SELECT ACCOUNT_ID,
        LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
        EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
    FROM PROD_DB.PUBLIC.TASK_LOGS
    WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
      AND ADDED_TIME >= DATEADD('month',-3,CURRENT_TIMESTAMP)
)
SELECT COUNT(DISTINCT ACCOUNT_ID) as cnt
FROM events
WHERE EVENT_NAME='OTP_VERIFIED' AND prev_event='SPEED_TEST'
  AND TRY_PARSE_JSON(prev_extra):speed::float > 0
""")

# Ix score distribution (uptime weight 50%, speed 50%)
run('ix_score_tiers', """
WITH uptime AS (
    SELECT PARTNER_ID AS csp_id,
        ROUND(SUM(TOTAL_PINGS_RECEIVED)*100.0/NULLIF(SUM(TOTAL_PINGS_RECEIVED+TOTAL_PINGS_MISSED),0),2) AS uptime_pct
    FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_HEALTH_VW
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON PARTNER_ID = s.partner_account_id
    WHERE DATE_IST >= '2026-03-02' AND s.partner_status = 'ACTIVE'
    GROUP BY 1
),
speed AS (
    WITH ev AS (
        SELECT ACCOUNT_ID,
            LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
            EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
        FROM PROD_DB.PUBLIC.TASK_LOGS
        WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
          AND ADDED_TIME >= DATEADD('month',-3,CURRENT_TIMESTAMP)
    )
    SELECT ACCOUNT_ID AS csp_id,
        ROUND(AVG(TRY_PARSE_JSON(prev_extra):speed::float / 100.0)*100, 2) AS speed_pct
    FROM ev
    WHERE EVENT_NAME='OTP_VERIFIED' AND prev_event='SPEED_TEST'
      AND TRY_PARSE_JSON(prev_extra):speed::float > 0
    GROUP BY 1
),
ix AS (
    SELECT COALESCE(u.csp_id, sp.csp_id) AS csp_id,
        COALESCE(u.uptime_pct,0)*0.5 + COALESCE(sp.speed_pct,0)*0.5 AS ix_score
    FROM uptime u FULL OUTER JOIN speed sp ON u.csp_id = sp.csp_id
)
SELECT
    COUNT(*) AS csps_with_any_data,
    SUM(CASE WHEN ix_score >= 90 THEN 1 ELSE 0 END) AS tier_very_good,
    SUM(CASE WHEN ix_score >= 80 AND ix_score < 90 THEN 1 ELSE 0 END) AS tier_good,
    SUM(CASE WHEN ix_score >= 70 AND ix_score < 80 THEN 1 ELSE 0 END) AS tier_ok,
    SUM(CASE WHEN ix_score < 70 THEN 1 ELSE 0 END) AS below_threshold
FROM ix
""")
