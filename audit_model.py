"""
Model audit: break down PRE vs POST components in aggregate
to understand the -101.81L gap.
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
    print(f'\n=== {name} ===')
    for r in rows:
        print(' ', dict(zip(cols, r)))

# 1. PRE fixed commission (last 3 months) — total and per-CSP avg
run('pre_fixed_aggregate', """
SELECT
    COUNT(DISTINCT s.partner_account_id) AS active_csps,
    SUM(t.BALANCE - t.OLD_BALANCE) AS total_fixed_3m,
    SUM(t.BALANCE - t.OLD_BALANCE) / 3.0 AS avg_monthly_fixed,
    SUM(t.BALANCE - t.OLD_BALANCE) / COUNT(DISTINCT s.partner_account_id) / 3.0 AS avg_per_csp_per_month,
    SUM(recharge_count) AS total_recharges_3m,
    SUM(recharge_count) / 3.0 AS avg_monthly_recharges,
    AVG(avg_commission) AS avg_commission_per_recharge
FROM (
    SELECT
        s.partner_account_id,
        DATE_TRUNC('month', t.ADDED_TIME::date) AS month,
        COUNT(*) AS recharge_count,
        SUM(t.BALANCE - t.OLD_BALANCE) AS total_payout,
        SUM(t.BALANCE - t.OLD_BALANCE) / COUNT(*) AS avg_commission
    FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
    WHERE t.ACTION = 'COMMISSION_ADDED'
      AND (t.BALANCE - t.OLD_BALANCE) > 10
      AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
      AND s.partner_status = 'ACTIVE'
    GROUP BY 1, 2
) sub
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON sub.partner_account_id = s.partner_account_id
""")

# 2. PRE bonuses (last 3 months)
run('pre_bonuses_aggregate', """
SELECT
    COUNT(DISTINCT s.partner_account_id) AS csps_with_bonus,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'RATING_INCENTIVE'  THEN t.AMOUNT ELSE 0 END) / 3.0 AS rating_bonus_monthly,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'DEVICE_INCENTIVE'  THEN t.AMOUNT ELSE 0 END) / 3.0 AS device_sla_monthly,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'WORK_INCENTIVE'    THEN t.AMOUNT ELSE 0 END) / 3.0 AS service_sla_monthly,
    SUM(t.AMOUNT) / 3.0 AS total_bonus_monthly
FROM PROD_DB.DYNAMODB.T_TRANSACTIONS t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.TRANSACTION_TYPE IN ('RATING_INCENTIVE', 'DEVICE_INCENTIVE', 'WORK_INCENTIVE')
  AND t.CREATED >= DATEADD('month', -3, CURRENT_TIMESTAMP)
  AND s.partner_status = 'ACTIVE'
""")

# 3. Idle devices: how many are at partner offices?
run('idle_devices_at_partner', """
SELECT
    COUNT(*) AS total_partner_devices,
    SUM(CASE WHEN d.device_id ILIKE 'GX%' OR d.device_id ILIKE 'SY%' THEN 1 ELSE 0 END) AS ont_count,
    SUM(CASE WHEN d.device_id NOT ILIKE 'GX%' AND d.device_id NOT ILIKE 'SY%' THEN 1 ELSE 0 END) AS router_count,
    COUNT(DISTINCT d.PARTNER_Id) AS csps_with_idle_devices,
    ROUND(COUNT(*) * 2 * 30 / 100000.0, 2) AS total_penalty_lakhs
FROM PROD_DB.PUBLIC.WIOM_DEVICE_DATA_RAHUL d
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON d.PARTNER_Id = s.partner_account_id
WHERE d.LOCATION = 'partner'
  AND (d.is_retired = 0 OR d.is_retired IS NULL)
  AND (d.is_traded = 0 OR d.is_traded IS NULL)
  AND (d.is_partner_settled = 0 OR d.is_partner_settled IS NULL)
  AND d.wiom_flag = 'WIOM'
  AND s.partner_status = 'ACTIVE'
""")

# 4. POST fixed at ₹300/recharge vs PRE fixed — apples-to-apples comparison
# Using same recharge counts
run('pre_vs_post_fixed_comparison', """
SELECT
    SUM(t.BALANCE - t.OLD_BALANCE) / 3.0 AS pre_fixed_monthly,
    COUNT(*) / 3.0 AS avg_monthly_recharges,
    COUNT(*) / 3.0 * 300 AS post_fixed_at_300_monthly,
    (COUNT(*) / 3.0 * 300) - (SUM(t.BALANCE - t.OLD_BALANCE) / 3.0) AS fixed_delta_monthly,
    ROUND((COUNT(*) / 3.0 * 300 - SUM(t.BALANCE - t.OLD_BALANCE) / 3.0) / 100000.0, 2) AS fixed_delta_lakhs
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
""")

# 5. How many CSPs get each Ix bonus tier?
# Using uptime from HOURLY_DEVICE_PING_INFLUX + speed from TASK_LOGS
run('ix_score_distribution', """
WITH uptime AS (
    SELECT CAST(h.PARTNER_ID AS VARCHAR) AS csp_id,
        ROUND(SUM(h.TOTAL_PINGS_RECEIVED)*100.0/NULLIF(SUM(h.TOTAL_PINGS_RECEIVED+h.TOTAL_PINGS_MISSED),0),2) AS uptime_pct
    FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
    JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON h.PARTNER_ID = s.partner_account_id
    WHERE s.partner_status = 'ACTIVE'
    GROUP BY 1
),
speed AS (
    WITH ev AS (
        SELECT ACCOUNT_ID,
            LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra,
            EVENT_NAME, LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_event
        FROM PROD_DB.PUBLIC.TASK_LOGS
        WHERE EVENT_NAME IN ('SPEED_TEST','OTP_VERIFIED')
          AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
    )
    SELECT CAST(ACCOUNT_ID AS VARCHAR) AS csp_id,
        LEAST(ROUND(AVG(TRY_PARSE_JSON(prev_extra):speed::float / 100.0)*100, 2), 100) AS speed_pct
    FROM ev
    WHERE EVENT_NAME='OTP_VERIFIED' AND prev_event='SPEED_TEST'
      AND TRY_PARSE_JSON(prev_extra):speed::float > 0
    GROUP BY 1
),
ix AS (
    SELECT COALESCE(u.csp_id, sp.csp_id) AS csp_id,
        COALESCE(u.uptime_pct, 0)*0.5 + COALESCE(sp.speed_pct, 0)*0.5 AS ix_score
    FROM uptime u FULL OUTER JOIN speed sp ON u.csp_id = sp.csp_id
)
SELECT
    SUM(CASE WHEN ix_score >= 90 THEN 1 ELSE 0 END) AS very_good_ge90,
    SUM(CASE WHEN ix_score >= 80 AND ix_score < 90 THEN 1 ELSE 0 END) AS good_80_90,
    SUM(CASE WHEN ix_score >= 70 AND ix_score < 80 THEN 1 ELSE 0 END) AS ok_70_80,
    SUM(CASE WHEN ix_score > 0  AND ix_score < 70 THEN 1 ELSE 0 END) AS below_threshold,
    SUM(CASE WHEN ix_score = 0 THEN 1 ELSE 0 END) AS no_data,
    COUNT(*) AS total_with_any_data,
    ROUND(AVG(ix_score), 1) AS avg_ix_score
FROM ix
""")

# 6. What is the avg PRE commission per recharge? (to verify 264.60 / 296 assumption)
run('avg_commission_by_plan', """
SELECT
    ROUND(trum.charges, 0) AS plan_price,
    COUNT(*) AS recharges,
    ROUND(AVG(t.BALANCE - t.OLD_BALANCE), 2) AS avg_commission,
    ROUND(AVG(t.BALANCE - t.OLD_BALANCE) / trum.charges * 100, 1) AS commission_pct
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND trum.device_limit = 10
  AND trum.charges IN (500, 575)
  AND t.ADDED_TIME >= DATEADD('month', -3, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1
ORDER BY 1
""")
