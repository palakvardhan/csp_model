"""
data_loader.py — One-time Snowflake data pull via Metabase API
All queries are cached with @st.cache_data so they only run once per session.
"""
import json
import os
import urllib.request

import pandas as pd
import streamlit as st

MB_KEY = os.environ.get("MB_KEY", "mb_1dsbxsJfyROPsVyNpifJ8hTTlIDG85+qNKRo91KDnb4=")
MB_URL = "https://metabase.wiom.in/api/dataset"
DB_ID = 113


def _mb_query(sql: str) -> pd.DataFrame:
    body = json.dumps({
        "database": DB_ID,
        "type": "native",
        "native": {"query": sql},
        "constraints": {"max-results": 1048576, "max-results-bare-rows": 1048576},
    }).encode()
    req = urllib.request.Request(MB_URL, method="POST", data=body)
    req.add_header("x-api-key", MB_KEY)
    req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    if "error" in d:
        raise RuntimeError(d["error"])
    cols = [c["name"].lower() for c in d["data"]["cols"]]
    rows = d["data"]["rows"]
    return pd.DataFrame(rows, columns=cols)


# ---------------------------------------------------------------------------
# Q1: PRE fixed payout per CSP per month
# Only months where join is reliable: use T_ACCOUNT_BALANCE_SHEET1 directly
# ---------------------------------------------------------------------------
SQL_FIXED_PAYOUT = """
SELECT
    CAST(s.partner_account_id AS VARCHAR)           AS csp_id,
    s.partner_name                                  AS csp_name,
    DATE_TRUNC('month', t.ADDED_TIME::date)         AS month,
    COUNT(*)                                        AS recharge_count,
    SUM(t.BALANCE - t.OLD_BALANCE)                  AS total_fixed_payout
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1, 2, 3
ORDER BY 1, 3
"""

# ---------------------------------------------------------------------------
# Q2: PRE bonuses per CSP per month (rating, device SLA, service SLA)
# ---------------------------------------------------------------------------
SQL_BONUSES = """
SELECT
    CAST(s.partner_account_id AS VARCHAR)           AS csp_id,
    DATE_TRUNC('month', t.CREATED::date)            AS month,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'RATING_INCENTIVE'  THEN t.AMOUNT ELSE 0 END) AS rating_bonus,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'DEVICE_INCENTIVE'  THEN t.AMOUNT ELSE 0 END) AS device_sla_bonus,
    SUM(CASE WHEN t.TRANSACTION_TYPE = 'WORK_INCENTIVE'    THEN t.AMOUNT ELSE 0 END) AS service_sla_bonus,
    SUM(t.AMOUNT)                                   AS total_bonus
FROM PROD_DB.DYNAMODB.T_TRANSACTIONS t
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.TRANSACTION_TYPE IN ('RATING_INCENTIVE', 'DEVICE_INCENTIVE', 'WORK_INCENTIVE')
  AND t.CREATED >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1, 2
ORDER BY 1, 2
"""

# ---------------------------------------------------------------------------
# Q3: 50 Mbps vs 100 Mbps customer split per CSP
# device_limit=10 = monthly plans; charges=500 = 50 Mbps, charges=575 = 100 Mbps
# ---------------------------------------------------------------------------
SQL_PLAN_SPLIT = """
SELECT
    CAST(t.ACCOUNT_ID AS VARCHAR)                   AS csp_id,
    SUM(CASE WHEN trum.charges = 500 THEN 1 ELSE 0 END) AS recharges_50mbps,
    SUM(CASE WHEN trum.charges = 575 THEN 1 ELSE 0 END) AS recharges_100mbps,
    COUNT(*)                                        AS total_recharges,
    ROUND(
        SUM(CASE WHEN trum.charges = 500 THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0),
    1)                                              AS pct_50mbps
FROM PROD_DB.PUBLIC.T_ACCOUNT_BALANCE_SHEET1 t
JOIN PROD_DB.PUBLIC.T_ROUTER_USER_MAPPING trum
    ON t.TRANSACTION_ID = trum.TRANSACTION_ID
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON t.ACCOUNT_ID = s.partner_account_id
WHERE t.ACTION = 'COMMISSION_ADDED'
  AND (t.BALANCE - t.OLD_BALANCE) > 10
  AND trum.device_limit = 10
  AND t.ADDED_TIME >= DATEADD('month', -6, CURRENT_DATE)
  AND s.partner_status = 'ACTIVE'
GROUP BY 1
"""

# ---------------------------------------------------------------------------
# Q4: CSP master info
# ---------------------------------------------------------------------------
SQL_CSP_MASTER = """
SELECT
    CAST(partner_account_id AS VARCHAR)  AS csp_id,
    partner_name        AS csp_name,
    zone,
    city,
    partner_status
FROM PROD_DB.PUBLIC.SUPPLY_MODEL
WHERE partner_status = 'ACTIVE'
"""

# ---------------------------------------------------------------------------
# Q5: Idle devices per CSP (at CSP office)
# ---------------------------------------------------------------------------
SQL_IDLE_DEVICES = """
SELECT
    CAST(d.PARTNER_Id AS VARCHAR)                   AS csp_id,
    d.device_id,
    CASE WHEN d.device_id ILIKE 'GX%%' OR d.device_id ILIKE 'SY%%'
         THEN 'ONT' ELSE 'Router' END               AS device_category,
    d.partner_received_at::date                     AS partner_received_at
FROM PROD_DB.PUBLIC.WIOM_DEVICE_DATA_RAHUL d
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON d.PARTNER_Id = s.partner_account_id
WHERE d.LOCATION = 'partner'
  AND (d.is_retired = 0 OR d.is_retired IS NULL)
  AND (d.is_traded = 0 OR d.is_traded IS NULL)
  AND (d.is_partner_settled = 0 OR d.is_partner_settled IS NULL)
  AND d.wiom_flag = 'WIOM'
  AND d.partner_received_from = 'customer'
  AND s.partner_status = 'ACTIVE'
  AND d.partner_received_at IS NOT NULL
"""

# ---------------------------------------------------------------------------
# Q6: Uptime per CSP post 2nd March 2026 (from HOURLY_DEVICE_PING_HEALTH_VW)
# ---------------------------------------------------------------------------
SQL_UPTIME = """
SELECT
    CAST(h.PARTNER_ID AS VARCHAR)                   AS csp_id,
    SUM(h.TOTAL_PINGS_RECEIVED)                     AS pings_received,
    SUM(h.TOTAL_PINGS_RECEIVED + h.TOTAL_PINGS_MISSED) AS pings_total,
    ROUND(
        SUM(h.TOTAL_PINGS_RECEIVED) * 100.0 /
        NULLIF(SUM(h.TOTAL_PINGS_RECEIVED + h.TOTAL_PINGS_MISSED), 0),
    2)                                              AS uptime_pct
FROM PROD_DB.PUBLIC.HOURLY_DEVICE_PING_INFLUX h
JOIN PROD_DB.PUBLIC.SUPPLY_MODEL s
    ON h.PARTNER_ID = s.partner_account_id
WHERE s.partner_status = 'ACTIVE'
GROUP BY 1
"""

# ---------------------------------------------------------------------------
# Q7: Speed compliance per CSP — speed at installation from TASK_LOGS
# Uses LAG to find the SPEED_TEST event just before OTP_VERIFIED
# ---------------------------------------------------------------------------
SQL_SPEED = """
WITH events AS (
    SELECT
        ACCOUNT_ID,
        EVENT_NAME,
        ADDED_TIME,
        LAG(EVENT_NAME) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME)                         AS prev_event,
        LAG(TRY_PARSE_JSON(DATA):extraData::string) OVER (PARTITION BY MOBILE ORDER BY ADDED_TIME) AS prev_extra
    FROM PROD_DB.PUBLIC.TASK_LOGS
    WHERE EVENT_NAME IN ('SPEED_TEST', 'OTP_VERIFIED')
      AND ADDED_TIME >= DATEADD('month', -3, CURRENT_TIMESTAMP)
)
SELECT
    CAST(ACCOUNT_ID AS VARCHAR)                     AS csp_id,
    COUNT(*)                                        AS installs_with_speed,
    ROUND(AVG(TRY_PARSE_JSON(prev_extra):speed::float), 1)                  AS avg_install_speed_mbps,
    LEAST(ROUND(AVG(TRY_PARSE_JSON(prev_extra):speed::float / 100.0) * 100, 2), 100) AS speed_compliance_pct
FROM events
WHERE EVENT_NAME = 'OTP_VERIFIED'
  AND prev_event = 'SPEED_TEST'
  AND TRY_PARSE_JSON(prev_extra):speed::float > 0
GROUP BY 1
"""


# ---------------------------------------------------------------------------
# Cached loaders — each runs only once per Streamlit session
# ---------------------------------------------------------------------------

@st.cache_data(show_spinner="Loading fixed payout history...")
def load_fixed_payout() -> pd.DataFrame:
    df = _mb_query(SQL_FIXED_PAYOUT)
    df["csp_id"] = df["csp_id"].astype(str)
    df["month"] = pd.to_datetime(df["month"], utc=True).dt.tz_convert(None)
    df["total_fixed_payout"] = pd.to_numeric(df["total_fixed_payout"], errors="coerce")
    df["recharge_count"] = pd.to_numeric(df["recharge_count"], errors="coerce")
    return df


@st.cache_data(show_spinner="Loading bonus history...")
def load_bonuses() -> pd.DataFrame:
    df = _mb_query(SQL_BONUSES)
    df["csp_id"] = df["csp_id"].astype(str)
    df["month"] = pd.to_datetime(df["month"], utc=True).dt.tz_convert(None)
    for col in ["rating_bonus", "device_sla_bonus", "service_sla_bonus", "total_bonus"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner="Loading plan split (50/100 Mbps)...")
def load_plan_split() -> pd.DataFrame:
    df = _mb_query(SQL_PLAN_SPLIT)
    df["csp_id"] = df["csp_id"].astype(str)
    for col in ["recharges_50mbps", "recharges_100mbps", "total_recharges", "pct_50mbps"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner="Loading CSP master list...")
def load_csp_master() -> pd.DataFrame:
    df = _mb_query(SQL_CSP_MASTER)
    df["csp_id"] = df["csp_id"].astype(str)
    return df


@st.cache_data(show_spinner="Loading idle device inventory...")
def load_idle_devices() -> pd.DataFrame:
    df = _mb_query(SQL_IDLE_DEVICES)
    df["csp_id"] = df["csp_id"].astype(str)
    df["partner_received_at"] = pd.to_datetime(df["partner_received_at"], errors="coerce", utc=True).dt.tz_convert(None)
    return df


@st.cache_data(show_spinner="Loading uptime data...")
def load_uptime() -> pd.DataFrame:
    df = _mb_query(SQL_UPTIME)
    df["csp_id"] = df["csp_id"].astype(str)
    df["uptime_pct"] = pd.to_numeric(df["uptime_pct"], errors="coerce").fillna(0)
    return df


@st.cache_data(show_spinner="Loading installation speed data...")
def load_speed() -> pd.DataFrame:
    df = _mb_query(SQL_SPEED)
    df["csp_id"] = df["csp_id"].astype(str)
    df["speed_compliance_pct"] = pd.to_numeric(df["speed_compliance_pct"], errors="coerce").fillna(0)
    df["avg_install_speed_mbps"] = pd.to_numeric(df["avg_install_speed_mbps"], errors="coerce").fillna(0)
    return df


# ---------------------------------------------------------------------------
# Q8: Partner reset risk bucket (HH / HL / LH / LL)
# SLA_Bucket  = H if resolution_rate >= P50 else L   (service ticket close rate)
# O_R_Bucket  = H if open_rate >= P50 within size band else L  (app engagement)
# final_bucket = LEFT(SLA_Bucket,1) || LEFT(O_R_Bucket,1)
# Covers all active partners via SUPPLY_MODEL join (no hardcoded ID list)
# ---------------------------------------------------------------------------
SQL_RESET_RISK = """
WITH active_partners AS (
    SELECT CAST(partner_account_id AS VARCHAR) AS csp_id
    FROM PROD_DB.PUBLIC.SUPPLY_MODEL
    WHERE partner_status = 'ACTIVE'
),

-- App open-to-notification ratio per partner
app_engagement AS (
    SELECT
        CAST(partner_id AS VARCHAR) AS csp_id,
        COALESCE(SUM(app_open_count), 0)        AS total_opens,
        COALESCE(SUM(notification_count), 0)    AS total_notifications,
        CASE
            WHEN COALESCE(SUM(notification_count), 0) = 0 THEN 0
            ELSE SUM(app_open_count) * 1.0 / SUM(notification_count)
        END AS open_rate
    FROM PROD_DB.PUBLIC.CT_PARTNER_APP_LAUNCH
    GROUP BY 1
),

-- Active customer count per partner (size band)
cust_size AS (
    SELECT
        CAST(partner_id AS VARCHAR) AS csp_id,
        COUNT(*) AS active_customers
    FROM PROD_DB.PUBLIC.ACTIVE_CUST
    GROUP BY 1
),

-- Service ticket resolution rate per partner
sla_perf AS (
    SELECT
        CAST(partner_account_id AS VARCHAR) AS csp_id,
        COALESCE(SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END), 0)  AS closed_tickets,
        COUNT(*)                                                           AS total_tickets,
        CASE
            WHEN COUNT(*) = 0 THEN 0
            ELSE SUM(CASE WHEN status = 'CLOSED' THEN 1 ELSE 0 END) * 1.0 / COUNT(*)
        END AS resolution_rate
    FROM PROD_DB.PUBLIC.SERVICE_TICKET_MODEL
    GROUP BY 1
),

-- P50 thresholds
p50_sla AS (
    SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY resolution_rate) AS p50_resolution
    FROM sla_perf
    WHERE total_tickets > 0
),

-- P50 open_rate by size band (quartile buckets on active_customers)
size_bands AS (
    SELECT
        ap.csp_id,
        ae.open_rate,
        NTILE(4) OVER (ORDER BY cs.active_customers) AS size_band
    FROM active_partners ap
    LEFT JOIN app_engagement ae ON ap.csp_id = ae.csp_id
    LEFT JOIN cust_size cs ON ap.csp_id = cs.csp_id
),

p50_engagement_by_band AS (
    SELECT
        size_band,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY open_rate) AS p50_open_rate
    FROM size_bands
    WHERE open_rate IS NOT NULL
    GROUP BY 1
),

-- Assign buckets
bucketed AS (
    SELECT
        ap.csp_id,
        CASE
            WHEN sp.resolution_rate >= p50.p50_resolution THEN 'High_SLA'
            ELSE 'Low_SLA'
        END AS SLA_Bucket,
        CASE
            WHEN ae.open_rate >= COALESCE(pb.p50_open_rate, 0) THEN 'High_OR'
            ELSE 'Low_OR'
        END AS O_R_Bucket
    FROM active_partners ap
    LEFT JOIN sla_perf sp ON ap.csp_id = sp.csp_id
    LEFT JOIN app_engagement ae ON ap.csp_id = ae.csp_id
    LEFT JOIN size_bands sb ON ap.csp_id = sb.csp_id
    LEFT JOIN p50_engagement_by_band pb ON sb.size_band = pb.size_band
    CROSS JOIN p50_sla p50
)

SELECT
    csp_id,
    LEFT(SLA_Bucket, 1) || LEFT(O_R_Bucket, 1) AS final_bucket
FROM bucketed
"""


@st.cache_data(show_spinner="Loading partner risk buckets...")
def load_reset_risk() -> pd.DataFrame:
    try:
        df = _mb_query(SQL_RESET_RISK)
        df["csp_id"]       = df["csp_id"].astype(str)
        df["final_bucket"] = df["final_bucket"].astype(str).str.upper().str.strip()
        return df
    except Exception:
        # Table name not yet confirmed — returns empty; all partners get bucket "Unknown"
        return pd.DataFrame(columns=["csp_id", "final_bucket"])


@st.cache_data(show_spinner="Loading active customer base...")
def load_active_customers() -> pd.DataFrame:
    """Active customers per CSP from ACTIVE_CUST — includes quarterly-plan customers."""
    df = _mb_query("""
SELECT
    CAST(partner_id AS VARCHAR)  AS csp_id,
    COUNT(*)                     AS active_customers
FROM PROD_DB.PUBLIC.ACTIVE_CUST
GROUP BY 1
""")
    df["csp_id"] = df["csp_id"].astype(str)
    df["active_customers"] = pd.to_numeric(df["active_customers"], errors="coerce").fillna(0).astype(int)
    return df
