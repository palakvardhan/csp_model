"""
CSP Income Volatility Model  — WIOM Internal Tool
Run: python -m streamlit run app.py
"""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as _components

from data_loader import (
    load_bonuses, load_csp_master, load_fixed_payout,
    load_idle_devices, load_plan_split, load_speed, load_uptime,
    load_active_customers, load_reset_risk,
)

# ── Brand colours (WIOM Design System) ──────────────────────────────────────
C_BRAND   = "#D9008D"
C_SEC     = "#443152"
C_POS     = "#008043"
C_NEG     = "#E01E00"
C_WARN    = "#FF8000"
C_GREY    = "#665E75"
C_BG      = "#F1EDF7"
C_WHITE   = "#FAF9FC"
C_BORDER  = "#D7D3E0"
COMP_CLR  = {"Compliant": C_POS, "At Risk": C_WARN, "Non-Compliant": C_NEG}

st.set_page_config(page_title="CSP Income Volatility Model", page_icon="📊", layout="wide")

st.markdown(f"""
<style>
html, body, [data-testid="stAppViewContainer"] {{ background: {C_BG}; }}
[data-testid="stSidebar"] {{ background: {C_WHITE}; border-right: 1px solid {C_BORDER}; }}
h1, h2, h3 {{ color: {C_SEC}; }}
.metric-card {{ background:{C_WHITE}; border:1px solid {C_BORDER}; border-radius:12px;
               padding:16px 20px; margin-bottom:8px; }}
.metric-label {{ font-size:11px; font-weight:700; text-transform:uppercase;
                 letter-spacing:.08em; color:{C_GREY}; margin-bottom:4px; }}
.metric-value {{ font-size:1.8rem; font-weight:800; color:{C_SEC}; }}
.metric-sub   {{ font-size:12px; color:{C_GREY}; margin-top:2px; }}
.info-box {{ background:{C_WHITE}; border-left:4px solid {C_BRAND};
             border-radius:0 8px 8px 0; padding:10px 14px; margin:8px 0; font-size:13px; }}
.section-head {{ font-size:1rem; font-weight:700; color:{C_SEC};
                 border-bottom:2px solid {C_BRAND}; padding-bottom:4px; margin:16px 0 10px; }}
[data-testid="stMetricValue"] {{ font-size:1.5rem; }}
</style>
""", unsafe_allow_html=True)

# ── Page header ─────────────────────────────────────────────────────────────
st.markdown(f"<h1 style='color:{C_BRAND};margin-bottom:2px'>CSP Income Model</h1>", unsafe_allow_html=True)
st.caption("Adjust parameters in the sidebar to see how income changes under the new payout structure.")

# ── Load data ────────────────────────────────────────────────────────────────
@st.cache_data(show_spinner=False)
def load_all():
    return (load_fixed_payout(), load_bonuses(), load_plan_split(),
            load_csp_master(), load_idle_devices(), load_uptime(), load_speed(),
            load_active_customers(), load_reset_risk())

with st.spinner("Loading data…"):
    df_fixed, df_bonuses, df_split, df_master, df_devices, df_uptime, df_speed, df_active_cust, df_reset_risk = load_all()

# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(f"<div style='color:{C_BRAND};font-size:1.1rem;font-weight:800;margin-bottom:8px'>⚙️ Assumptions</div>",
                unsafe_allow_html=True)

    _today = pd.Timestamp.now().normalize()

    def _last_completed_cycle():
        if _today.day <= 15:
            last_end   = _today.replace(day=1) - pd.DateOffset(days=1)
            last_start = last_end.replace(day=16)
        else:
            last_start = _today.replace(day=1)
            last_end   = _today.replace(day=15)
        return last_start, last_end

    def _cycle_cutoff(n):
        last_start, _ = _last_completed_cycle()
        date = last_start
        for _ in range(n - 1):
            if date.day == 1:
                date = (date - pd.DateOffset(months=1)).replace(day=16)
            else:
                date = date.replace(day=1)
        return date

    def _cycle_label(n):
        start         = _cycle_cutoff(n)
        _, last_end   = _last_completed_cycle()
        return (f"Last {n} cycles  ({start.strftime('%d %b')} – {last_end.strftime('%d %b %Y')})")

    pre_cycles = st.selectbox("PRE period", [2, 3, 6], index=1, format_func=_cycle_label)
    pre_months = pre_cycles

    # ── Device Policy ─────────────────────────────────────────────────────────
    st.markdown('<div class="section-head">📦 Device Policy</div>', unsafe_allow_html=True)
    _dp1, _dp2 = st.columns(2)
    penalty_per_dev = _dp1.number_input("₹/device/day", value=2,  min_value=0, step=1)
    penalty_grace   = _dp2.number_input("Grace (days)",  value=30, min_value=0, max_value=365)
    st.caption("% devices returned within grace period:")
    _rc1, _rc2, _rc3, _rc4 = st.columns(4)
    ret_pct_0_10   = _rc1.number_input("0–10",   min_value=0, max_value=100, value=0,  step=5, key="ret1") / 100
    ret_pct_10_50  = _rc2.number_input("10–50",  min_value=0, max_value=100, value=15, step=5, key="ret2") / 100
    ret_pct_50_150 = _rc3.number_input("50–150", min_value=0, max_value=100, value=30, step=5, key="ret3") / 100
    ret_pct_150p   = _rc4.number_input("150+",   min_value=0, max_value=100, value=50, step=5, key="ret4") / 100

    # ── Demand Shift ──────────────────────────────────────────────────────────
    st.markdown('<div class="section-head">📈 Demand Shift</div>', unsafe_allow_html=True)
    post_fixed = st.number_input("POST fixed ₹/recharge", value=300, min_value=0, step=10)
    churn_50   = st.slider("50 Mbps churn %", 0, 100, 0,
                           help="% of 50 Mbps customers who churn instead of migrating to 100 Mbps")
    st.caption(f"{churn_50}% churn · {100-churn_50}% migrate to 100 Mbps")

    # ── IX Bonus ──────────────────────────────────────────────────────────────
    st.markdown('<div class="section-head">⭐ IX Bonus</div>', unsafe_allow_html=True)
    _ib1, _ib2, _ib3 = st.columns(3)
    ix_ok    = _ib1.number_input("OK ₹",    value=80,  min_value=0, step=5)
    ix_good  = _ib2.number_input("Good ₹",  value=100, min_value=0, step=5)
    ix_vgood = _ib3.number_input("VGood ₹", value=120, min_value=0, step=5)
    st.caption("Thresholds (min score for each tier):")
    _t1, _t2, _t3 = st.columns(3)
    thr_vgood = _t1.number_input("VGood≥", value=80, min_value=2, max_value=100, step=1)
    _good_max = thr_vgood - 1
    thr_good  = _t2.number_input("Good≥",  value=min(70, _good_max), min_value=1, max_value=_good_max, step=1)
    _ok_max   = thr_good - 1
    thr_ok    = _t3.number_input("OK≥",    value=min(60, _ok_max),   min_value=0, max_value=_ok_max,   step=1)
    uptime_w  = st.slider("Uptime weight %", 0, 100, 50, 5)
    speed_w   = 100 - uptime_w
    st.caption(f"IX = {uptime_w}% Uptime + {speed_w}% Speed Compliance")

    # ── Compliance ────────────────────────────────────────────────────────────
    st.markdown('<div class="section-head">🏷️ Compliance</div>', unsafe_allow_html=True)
    all_csp_names = sorted(df_master["csp_name"].dropna().unique().tolist())

    # CSV upload — expects columns: csp_name, status ("At Risk" / "Non-Compliant")
    _comp_csv = st.file_uploader("Upload compliance CSV", type="csv", key="comp_csv",
                                  help='CSV with columns: csp_name, status ("At Risk" or "Non-Compliant")')
    _csv_ar, _csv_nc = [], []
    if _comp_csv is not None:
        try:
            _cdf = pd.read_csv(_comp_csv)
            _cdf.columns = _cdf.columns.str.strip().str.lower()
            if "csp_name" in _cdf.columns and "status" in _cdf.columns:
                _cdf["status"] = _cdf["status"].str.strip()
                _csv_ar = [n for n in _cdf.loc[_cdf["status"] == "At Risk", "csp_name"].tolist()
                           if n in all_csp_names]
                _csv_nc = [n for n in _cdf.loc[_cdf["status"] == "Non-Compliant", "csp_name"].tolist()
                           if n in all_csp_names]
            else:
                st.warning("CSV must have columns: csp_name, status")
        except Exception as _e:
            st.error(f"Could not parse CSV: {_e}")

    at_risk_names = st.multiselect("⚠️ At Risk",       options=all_csp_names, default=_csv_ar, key="at_risk_sel")
    nc_names      = st.multiselect("❌ Non-Compliant", options=all_csp_names, default=_csv_nc, key="nc_sel")
    _nc_set     = set(nc_names)
    _ar_set     = set(at_risk_names) - _nc_set
    _comp_count = len(all_csp_names) - len(_nc_set) - len(_ar_set)
    st.caption(f"✅ {_comp_count}  ⚠️ {len(_ar_set)}  ❌ {len(_nc_set)}")

# ── PRE aggregation ───────────────────────────────────────────────────────────
PERIOD_DIV = 2   # 1 month = 2 cycles
cutoff             = _cycle_cutoff(pre_cycles)
_, _cycle_end_date = _last_completed_cycle()
_cutoff_month      = cutoff.replace(day=1)

fp = df_fixed[(df_fixed["month"] >= _cutoff_month) & (df_fixed["month"] <= _cycle_end_date)].copy()
bn = df_bonuses[(df_bonuses["month"] >= _cutoff_month) & (df_bonuses["month"] <= _cycle_end_date)].copy()

fp_agg = fp.groupby("csp_id", as_index=False).agg(
    pre_recharges=("recharge_count", "sum"),
    pre_fixed=("total_fixed_payout", "sum"),
    months_n=("month", "nunique"),
)
bn_agg = bn.groupby("csp_id", as_index=False).agg(
    pre_rating=("rating_bonus", "sum"),
    pre_bonus=("total_bonus", "sum"),
    bn_months_n=("month", "nunique"),   # months with bonus activity
)

pre = df_master[["csp_id","csp_name","zone","city"]].drop_duplicates("csp_id").copy()
pre = pre.merge(fp_agg, on="csp_id", how="left").merge(bn_agg, on="csp_id", how="left")
for c in ["pre_recharges","pre_fixed","months_n","pre_rating","pre_bonus","bn_months_n"]:
    pre[c] = pd.to_numeric(pre[c], errors="coerce").fillna(0)

# Use the wider month window for averaging (avoids inflating avg_bonus when
# a CSP received bonuses in months with no recharges)
pre["_months_fixed"] = pre["months_n"].clip(lower=1)
pre["_months_bonus"] = pre[["months_n","bn_months_n"]].max(axis=1).clip(lower=1)

pre["avg_recharges"] = pre["pre_recharges"] / pre["_months_fixed"]
pre["avg_fixed"]     = pre["pre_fixed"]     / pre["_months_fixed"]
pre["avg_bonus"]     = pre["pre_bonus"]     / pre["_months_bonus"]
pre["pre_income"]    = pre["avg_fixed"] + pre["avg_bonus"]

# ── Ix Score ──────────────────────────────────────────────────────────────────
ix = df_uptime[["csp_id","uptime_pct"]].merge(
    df_speed[["csp_id","speed_compliance_pct"]], on="csp_id", how="outer")
ix["uptime_pct"]           = pd.to_numeric(ix["uptime_pct"],           errors="coerce").fillna(0)
ix["speed_compliance_pct"] = pd.to_numeric(ix["speed_compliance_pct"], errors="coerce").fillna(0)
ix["ix_score"] = ix["uptime_pct"]*(uptime_w/100) + ix["speed_compliance_pct"]*(speed_w/100)

# ── Build model ───────────────────────────────────────────────────────────────
model = pre.copy()
model = model.merge(ix[["csp_id","ix_score","uptime_pct","speed_compliance_pct"]], on="csp_id", how="left")
model["ix_score"]             = model["ix_score"].fillna(0)
model["uptime_pct"]           = model["uptime_pct"].fillna(0)
model["speed_compliance_pct"] = model["speed_compliance_pct"].fillna(0)

_today_ts = pd.Timestamp.now().normalize()
_dev = df_devices.copy()
_dev["days_at_office"]  = (_today_ts - _dev["partner_received_at"]).dt.days.clip(lower=0)
_dev["chargeable_days"] = (_dev["days_at_office"] - int(penalty_grace)).clip(lower=0)
_dev["device_penalty"]  = _dev["chargeable_days"] * penalty_per_dev

dev_agg = _dev.groupby("csp_id", as_index=False).agg(
    total_idle_devices=("device_id",      "count"),
    ont_count         =("device_category", lambda x: (x == "ONT").sum()),
    router_count      =("device_category", lambda x: (x == "Router").sum()),
    post_penalty      =("device_penalty",  "sum"),
)

def _ret_pct(n):
    if n <= 10:    return ret_pct_0_10
    elif n <= 50:  return ret_pct_10_50
    elif n <= 150: return ret_pct_50_150
    else:          return ret_pct_150p

dev_agg["return_pct"]  = dev_agg["total_idle_devices"].apply(_ret_pct)
dev_agg["post_penalty"] = dev_agg["post_penalty"] * (1 - dev_agg["return_pct"])

model = model.merge(dev_agg[["csp_id","total_idle_devices","ont_count","router_count","post_penalty","return_pct"]],
                    on="csp_id", how="left")
model["total_idle_devices"] = model["total_idle_devices"].fillna(0).astype(int)
model["ont_count"]          = model["ont_count"].fillna(0).astype(int)
model["router_count"]       = model["router_count"].fillna(0).astype(int)
model["post_penalty"]       = model["post_penalty"].fillna(0)
model["return_pct"]         = model["return_pct"].fillna(0)

model["compliance"] = "Compliant"
model.loc[model["csp_name"].isin(at_risk_names), "compliance"] = "At Risk"
model.loc[model["csp_name"].isin(nc_names),      "compliance"] = "Non-Compliant"

split = df_split[["csp_id","recharges_50mbps","recharges_100mbps","total_recharges"]].copy()
for c in ["recharges_50mbps","recharges_100mbps","total_recharges"]:
    split[c] = pd.to_numeric(split[c], errors="coerce").fillna(0)
split["frac_50"] = (split["recharges_50mbps"] / split["total_recharges"].replace(0, np.nan)).fillna(0)
model = model.merge(split[["csp_id","frac_50"]], on="csp_id", how="left")
model["frac_50"] = model["frac_50"].fillna(0)

model["post_recharges"] = model["avg_recharges"] * (
    (1 - model["frac_50"]) + model["frac_50"] * (1 - churn_50/100))

def _ix_bonus(row):
    if row["compliance"] != "Compliant": return 0
    s = row["ix_score"]
    if s >= thr_vgood: return ix_vgood
    if s >= thr_good:  return ix_good
    if s >= thr_ok:    return ix_ok
    return 0
model["ix_bonus_per_rcg"] = model.apply(_ix_bonus, axis=1)

model["post_fixed"]  = np.where(model["compliance"]=="Compliant", model["post_recharges"]*post_fixed, 0)
model["post_ix"]     = model["post_recharges"] * model["ix_bonus_per_rcg"]
model["post_income"] = model["post_fixed"] + model["post_ix"] - model["post_penalty"]
model["delta"]       = model["post_income"] - model["pre_income"]
model["delta_pct"]   = (model["delta"] / model["pre_income"].replace(0, np.nan) * 100).fillna(0).round(1)

# penalty as % of POST earnings before penalty (fixed + Ix bonus)
model["post_earnings"] = model["post_fixed"] + model["post_ix"]
model["penalty_pct"]   = (model["post_penalty"] / model["post_earnings"].replace(0, np.nan)).fillna(0).clip(0, 1)

# recharge trend
_ts = df_fixed.sort_values(["csp_id", "month"])
_last_mo   = _ts.groupby("csp_id")["month"].max().reset_index().rename(columns={"month": "last_month"})
_ts        = _ts.merge(_last_mo, on="csp_id")
_last_rcg  = _ts[_ts["month"] == _ts["last_month"]].groupby("csp_id")["recharge_count"].sum().reset_index().rename(columns={"recharge_count": "last_rcg"})
_prior_rcg = _ts[_ts["month"] <  _ts["last_month"]].groupby("csp_id")["recharge_count"].mean().reset_index().rename(columns={"recharge_count": "prior_avg_rcg"})
_tdf = _last_rcg.merge(_prior_rcg, on="csp_id", how="left")
_tdf["prior_avg_rcg"] = _tdf["prior_avg_rcg"].fillna(_tdf["last_rcg"])

def _trend_label(row):
    if row["prior_avg_rcg"] <= 0: return "Stable"
    r = row["last_rcg"] / row["prior_avg_rcg"]
    if r > 1.10: return "Growing"
    if r < 0.90: return "Declining"
    return "Stable"

_tdf["recharge_trend"] = _tdf.apply(_trend_label, axis=1)
model = model.merge(_tdf[["csp_id", "recharge_trend"]], on="csp_id", how="left")
model["recharge_trend"] = model["recharge_trend"].fillna("Stable")

# ── Active CSP logic ──────────────────────────────────────────────────────────
_csp_with_active_cust = set(df_active_cust[df_active_cust["active_customers"] > 0]["csp_id"].tolist())
model["active_customers"] = model["csp_id"].map(
    df_active_cust.set_index("csp_id")["active_customers"]).fillna(0).astype(int)
model["is_active"] = True   # all SUPPLY_MODEL ACTIVE CSPs count
n_active = model["is_active"].sum()
model.loc[(model["avg_recharges"] == 0) & (model["active_customers"] > 0), "recharge_trend"] = "Zombie"

# ── Pre-compute stats needed throughout display ────────────────────────────────
_am = model[model["is_active"]]
n_comp = (_am["compliance"]=="Compliant").sum()
n_ar   = (_am["compliance"]=="At Risk").sum()
n_nc   = (_am["compliance"]=="Non-Compliant").sum()

has_pen      = model[model["post_penalty"] > 0]
pen_avg      = has_pen["post_penalty"].mean()             if len(has_pen) > 0 else 0
pen_med      = has_pen["post_penalty"].median()           if len(has_pen) > 0 else 0
pen_p80      = has_pen["post_penalty"].quantile(0.80)     if len(has_pen) > 0 else 0
pct_zero_pen = (model["post_penalty"] == 0).mean() * 100

near_miss = model[
    (model["ix_score"] > 0) &
    (model["ix_score"] < thr_ok) &
    (model["ix_score"] >= thr_ok - 10) &
    (model["avg_recharges"] > 0)
]
_near_miss_ids = set(near_miss["csp_id"])

# ── Neutral tags ──────────────────────────────────────────────────────────────
TAG_CLR = {
    "Low Activity":    "#F5D0F5",
    "High Loss":       "#FFD6D1",
    "Near Threshold":  "#FFF3CD",
    "High Penalty":    "#FFE6CC",
    "High Efficiency": "#D6EAF8",
    "Stable":          "#E1FAED",
}

def _action_tag(row):
    if row["avg_recharges"] == 0 and row["active_customers"] > 0:
        return "Low Activity"
    if row["delta_pct"] < -30 and row["avg_recharges"] > 0:
        return "High Loss"
    if row["csp_id"] in _near_miss_ids:
        return "Near Threshold"
    if row["penalty_pct"] > 0.20 and row["avg_recharges"] > 0:
        return "High Penalty"
    if row["recharge_trend"] == "Growing" and row["penalty_pct"] < 0.05 and row["avg_recharges"] > 0:
        return "High Efficiency"
    return "Stable"

model["action_tag"] = model.apply(_action_tag, axis=1)

# ── Merge partner reset risk bucket (HH/HL/LH/LL) ────────────────────────────
if len(df_reset_risk) > 0:
    model = model.merge(df_reset_risk[["csp_id","final_bucket"]], on="csp_id", how="left")
else:
    model["final_bucket"] = "Unknown"
model["final_bucket"] = model["final_bucket"].fillna("Unknown")

active_model = model[model["is_active"]]

if len(active_model) == 0:
    st.error(
        "⚠️ No CSP data found for the selected cycle range. "
        "Data for the most recent period may not be available yet. "
        "Try **Last 2 or Last 3 cycles** instead."
    )
    st.stop()

# ══════════════════════════════════════════════════════════════════════════════
# DISPLAY SECTION — narrative flow: What → Why → Where → Who
# ══════════════════════════════════════════════════════════════════════════════

# Read widget states early (needed for computation before widgets render)
_FW_OPTIONS  = ["Combined", "Ratecard", "Netbox"]
_SEG_OPTIONS = ["Earnings (P20/P50/P75)", "Devices (P20/P50/P75)", "Trend (HH/HL/LH/LL)", "Compliance", "IX Score"]
framework   = st.session_state.get("framework",  "Combined")
segment_by  = st.session_state.get("seg_by",     "Earnings (P20/P50/P75)")
if framework  not in _FW_OPTIONS:  framework  = "Combined"
if segment_by not in _SEG_OPTIONS: segment_by = "Earnings (P20/P50/P75)"

# ── Framework-adjusted data ────────────────────────────────────────────────────
_am = active_model.copy()
if framework == "Ratecard":
    _am["fw_delta"] = _am["post_fixed"] + _am["post_ix"] - _am["pre_income"]
    _am["fw_post"]  = _am["post_fixed"] + _am["post_ix"]
elif framework == "Netbox":
    _am["fw_delta"] = -_am["post_penalty"]
    _am["fw_post"]  = _am["pre_income"] - _am["post_penalty"]
else:  # Combined
    _am["fw_delta"] = _am["delta"]
    _am["fw_post"]  = _am["post_income"]

# ── Percentile buckets (P20/P50/P75, fixed from active_model) ─────────────────
_inc_pos = active_model[active_model["pre_income"] > 0]["pre_income"]
_ip20, _ip50, _ip75 = (float(_inc_pos.quantile(q)) for q in [0.20, 0.50, 0.75])
_dev_vals = active_model["total_idle_devices"]
_dp20, _dp50, _dp75 = (float(_dev_vals.quantile(q)) for q in [0.20, 0.50, 0.75])

_INC_LABELS = [
    f"Bottom 20%  (≤P20 · ≤ ₹{_ip20/PERIOD_DIV:,.0f}/cycle)",
    f"Low–Mid  (P20–P50 · ₹{_ip20/PERIOD_DIV:,.0f}–₹{_ip50/PERIOD_DIV:,.0f})",
    f"Mid–High  (P50–P75 · ₹{_ip50/PERIOD_DIV:,.0f}–₹{_ip75/PERIOD_DIV:,.0f})",
    f"Top 25%  (above P75 · ₹{_ip75/PERIOD_DIV:,.0f}+)",
]
_DEV_LABELS = [
    f"Very few  (0–{int(_dp20)} devices)",
    f"Few  ({int(_dp20)}–{int(_dp50)} devices)",
    f"Medium  ({int(_dp50)}–{int(_dp75)} devices)",
    f"Many  ({int(_dp75)}+ devices)",
]

def _inc_bkt(v):
    if v <= _ip20: return _INC_LABELS[0]
    if v <= _ip50: return _INC_LABELS[1]
    if v <= _ip75: return _INC_LABELS[2]
    return _INC_LABELS[3]

def _dev_bkt(n):
    if n <= _dp20: return _DEV_LABELS[0]
    if n <= _dp50: return _DEV_LABELS[1]
    if n <= _dp75: return _DEV_LABELS[2]
    return _DEV_LABELS[3]

_am["_inc_bkt"] = _am["pre_income"].apply(_inc_bkt)
_am["_dev_bkt"] = _am["total_idle_devices"].apply(_dev_bkt)

# Trend — use final_bucket from PARTNER_RESET_RISK if loaded, else compute from medians
_valid_buckets = {"HH", "HL", "LH", "LL"}
_has_real_buckets = _am["final_bucket"].isin(_valid_buckets).any()

if _has_real_buckets:
    _am["_seg_trend"] = _am["final_bucket"].apply(
        lambda v: v if v in _valid_buckets else "Unknown"
    )
else:
    # Fallback: median split on income × devices until table name is confirmed
    _med_inc_split = float(_am[_am["pre_income"] > 0]["pre_income"].median())
    _med_dev_split = float(_am["total_idle_devices"].median())
    def _compute_bucket(row):
        hi = row["pre_income"]         > _med_inc_split
        hd = row["total_idle_devices"] > _med_dev_split
        if hi and hd: return "HH"
        if hi:        return "HL"
        if hd:        return "LH"
        return               "LL"
    _am["_seg_trend"] = _am.apply(_compute_bucket, axis=1)

_trend_order = [k for k in ["HH", "HL", "LH", "LL"] if k in _am["_seg_trend"].values]

def _ix_bkt(score):
    if score >= thr_vgood: return "Excellent"
    if score >= thr_good:  return "Very Good"
    if score >= thr_ok:    return "Good"
    return "Below threshold"
_am["_ix_bkt"] = _am["ix_score"].apply(_ix_bkt)

if segment_by == "Earnings (P20/P50/P75)":
    _am["_seg"] = _am["_inc_bkt"];   _seg_order = _INC_LABELS
elif segment_by == "Devices (P20/P50/P75)":
    _am["_seg"] = _am["_dev_bkt"];   _seg_order = _DEV_LABELS
elif segment_by == "Trend (HH/HL/LH/LL)":
    _am["_seg"] = _am["_seg_trend"]; _seg_order = _trend_order
elif segment_by == "Compliance":
    _am["_seg"] = _am["compliance"]; _seg_order = ["Compliant", "At Risk", "Non-Compliant"]
else:  # IX Score
    _am["_seg"] = _am["_ix_bkt"];    _seg_order = ["Excellent", "Very Good", "Good", "Below threshold"]

# ── Aggregate totals used across sections ──────────────────────────────────────
_total_pre      = _am["pre_income"].sum()  / PERIOD_DIV
_total_post     = _am["fw_post"].sum()     / PERIOD_DIV
_total_change   = _total_post - _total_pre
_pct_losing     = (_am["fw_delta"] < 0).mean() * 100
_med_chg_rs     = float(_am["fw_delta"].median()) / PERIOD_DIV
_fixed_chg_tot  = (_am["post_fixed"] - _am["avg_fixed"]).sum() / PERIOD_DIV
_bonus_chg_tot  = (_am["post_ix"]    - _am["avg_bonus"]).sum()  / PERIOD_DIV
_penalty_tot    = -_am["post_penalty"].sum() / PERIOD_DIV

# ──────────────────────────────────────────────────────────────────────────────
# HEADLINE — raw dominant text, no card, no box
# ──────────────────────────────────────────────────────────────────────────────
_chg_dir   = "down" if _total_change < 0 else "up"
_chg_color = C_NEG  if _total_change < 0 else C_POS
_chg_abs   = abs(_total_change)
_n_losing  = int((_am["fw_delta"] < 0).sum())

# Primary driver name (human-readable)
_drivers = {
    "Fixed payout": abs(_fixed_chg_tot),
    "IX bonus":     abs(_bonus_chg_tot),
    "Device penalty": abs(_penalty_tot),
}
_main_driver = max(_drivers, key=_drivers.get)

# Segment with worst median impact (income bands always computed)
_worst_seg_label, _worst_seg_val = _INC_LABELS[0], 0.0
for _sl in _INC_LABELS:
    _gg = _am[_am["_inc_bkt"] == _sl]
    if len(_gg) > 0:
        _mm = float(_gg["fw_delta"].median() / PERIOD_DIV)
        if _mm < _worst_seg_val:
            _worst_seg_val, _worst_seg_label = _mm, _sl
_worst_seg_short = _worst_seg_label.split("(")[0].strip()   # "Top 25%" etc.

st.markdown(
    f"""
    <div style='padding:28px 0 18px 0;border-bottom:1px solid #EBEBEB;margin-bottom:22px'>
      <div style='font-size:2.1rem;font-weight:900;color:#1E1B4B;line-height:1.15;margin-bottom:14px'>
        Income <span style='color:{_chg_color}'>{_chg_dir} ₹{_chg_abs/1e5:.1f}L</span> this cycle
      </div>
      <div style='font-size:14px;color:#4B5563;line-height:1'>
        <span style='margin-right:28px'>
          <strong style='color:#111827'>{_pct_losing:.0f}%</strong> CSPs earning less
          &nbsp;·&nbsp;
          Median impact:&nbsp;<strong style='color:{_chg_color}'>₹{_med_chg_rs:+,.0f}</strong>
        </span>
      </div>
      <div style='font-size:13px;color:#6B7280;margin-top:12px;display:flex;gap:32px;flex-wrap:wrap'>
        <span>Driven by&nbsp;&nbsp;<strong style='color:#1E1B4B'>{_main_driver}</strong></span>
        <span>Impact highest among&nbsp;&nbsp;<strong style='color:#1E1B4B'>{_worst_seg_short}</strong></span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── SECTION 2 — WHY IT HAPPENED ───────────────────────────────────────────────
st.markdown(
    f"<p style='font-size:11px;font-weight:700;text-transform:uppercase;"
    f"letter-spacing:.1em;color:{C_GREY};margin-bottom:8px'>WHY IT HAPPENED</p>",
    unsafe_allow_html=True,
)

# 3 driver rows — plain horizontal bars, one per component
_drv_data = [
    ("Fixed payout change", _fixed_chg_tot),
    ("Bonus change",        _bonus_chg_tot),
    ("Device penalty",      _penalty_tot),
]
_drv_fig = go.Figure()
for _lbl, _val in _drv_data:
    _col = C_POS if _val >= 0 else C_NEG
    _drv_fig.add_trace(go.Bar(
        name=_lbl,
        x=[_val / 1e5],
        y=[_lbl],
        orientation="h",
        marker_color=_col,
        text=f"₹{_val/1e5:+.1f}L",
        textposition="outside",
        hovertemplate=f"{_lbl}: ₹{{x:.1f}}L<extra></extra>",
    ))
_drv_fig.update_layout(
    height=160,
    margin=dict(t=4, b=4, l=170, r=80),
    plot_bgcolor=C_WHITE, paper_bgcolor=C_BG,
    showlegend=False,
    xaxis=dict(
        title="₹ Lakh", zeroline=True, zerolinecolor=C_GREY, zerolinewidth=2,
        gridcolor=C_BORDER,
    ),
    yaxis=dict(tickfont=dict(size=12, color=C_SEC), automargin=True),
    bargap=0.35,
)
st.plotly_chart(_drv_fig, width="stretch")
st.caption("These three components add up to the total income change shown above.")

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 3 — WHERE IT IS HAPPENING
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
_s3_label, _s3_ctrl = st.columns([3, 1])
with _s3_label:
    st.markdown(
        f"<p style='font-size:11px;font-weight:700;text-transform:uppercase;"
        f"letter-spacing:.1em;color:{C_GREY};margin-bottom:0'>"
        f"WHERE IT IS HAPPENING</p>",
        unsafe_allow_html=True,
    )
with _s3_ctrl:
    segment_by = st.selectbox(
        "View by",
        _SEG_OPTIONS,
        index=_SEG_OPTIONS.index(segment_by),
        key="seg_by",
        label_visibility="collapsed",
    )
    # Recompute segment after widget renders (handles first-load correctly)
    if segment_by == "Earnings (P20/P50/P75)":
        _am["_seg"] = _am["_inc_bkt"];   _seg_order = _INC_LABELS
    elif segment_by == "Devices (P20/P50/P75)":
        _am["_seg"] = _am["_dev_bkt"];   _seg_order = _DEV_LABELS
    elif segment_by == "Trend (HH/HL/LH/LL)":
        _am["_seg"] = _am["_seg_trend"];  _seg_order = _trend_order
    elif segment_by == "Compliance":
        _am["_seg"] = _am["compliance"];  _seg_order = ["Compliant", "At Risk", "Non-Compliant"]
    else:
        _am["_seg"] = _am["_ix_bkt"];     _seg_order = ["Excellent", "Very Good", "Good", "Below threshold"]

_seg_rows = []
for _s in _seg_order:
    _g = _am[_am["_seg"] == _s]
    if len(_g) == 0:
        continue
    _tot_cx  = _g["active_customers"].sum()
    _tot_inc = _g["fw_post"].sum() / PERIOD_DIV
    _seg_rows.append({
        "Segment":          _s,
        "# CSPs":           len(_g),
        "Median change ₹":  int(round(_g["fw_delta"].median() / PERIOD_DIV)),
        "Avg change ₹":     int(round(_g["fw_delta"].mean()   / PERIOD_DIV)),
        "Per cx earnings ₹": int(round(_tot_inc / _tot_cx)) if _tot_cx > 0 else 0,
    })
_seg_df = pd.DataFrame(_seg_rows)

# ── Segment badge colours ──────────────────────────────────────────────────────
_SEG_BADGE = {
    "HH": ("#15803D","#DCFCE7"), "HL": ("#92400E","#FEF3C7"),
    "LH": ("#B45309","#FFEDD5"), "LL": ("#991B1B","#FEE2E2"),
    "Unknown": ("#4B5563","#F3F4F6"),
}
def _seg_dot(seg):
    """Coloured dot + label — no repeated text, compact."""
    fg, _ = _SEG_BADGE.get(seg, ("#2D1B69", "#EDE9FE"))
    return (f'<span style="display:inline-flex;align-items:center;gap:7px">'
            f'<span style="display:inline-block;width:9px;height:9px;border-radius:50%;'
            f'background:{fg};flex-shrink:0"></span>'
            f'<span style="font-weight:600;color:#1E1B4B;font-size:12.5px;white-space:nowrap">{seg}</span>'
            f'</span>')

def _impact_color(v):
    if v < -5000: return "#7F1D1D"
    if v < -2000: return "#B91C1C"
    if v < -500:  return "#DC2626"
    if v < 0:     return "#EF4444"
    if v == 0:    return "#6B7280"
    return "#15803D"

def _bar_html(pct):
    pct = float(pct)
    col = "#15803D" if pct < 40 else ("#D97706" if pct < 65 else "#DC2626")
    return (f'<div style="display:flex;align-items:center;gap:7px">'
            f'<div style="flex:1;background:#EBEBEB;border-radius:99px;height:6px;overflow:hidden">'
            f'<div style="width:{pct:.0f}%;height:100%;background:{col};border-radius:99px"></div></div>'
            f'<span style="font-size:11.5px;font-weight:700;color:{col};min-width:30px;text-align:right">{pct:.0f}%</span>'
            f'</div>')

_st_html = """
<style>
.st-card{border-radius:12px;overflow:hidden;box-shadow:0 4px 20px rgba(45,27,105,.11);margin:4px 0 2px 0;}
.st-tbl{width:100%;border-collapse:collapse;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;}
.st-tbl thead tr{background:#2D1B69;}
.st-tbl thead th{padding:9px 14px;font-size:10px;font-weight:700;text-transform:uppercase;
                 letter-spacing:.09em;color:#C4B5F5;text-align:left;white-space:nowrap;}
.st-tbl thead th:not(:first-child){text-align:right;}
.st-tbl tbody tr{border-bottom:1px solid #F0EDF8;transition:background .12s;}
.st-tbl tbody tr:last-child{border-bottom:none;}
.st-tbl tbody tr:hover{background:#F5F0FF;}
.st-tbl tbody td{padding:8px 14px;font-size:13px;color:#1F2937;vertical-align:middle;}
.st-tbl tbody td:not(:first-child){text-align:right;}
</style>
<div class="st-card"><table class="st-tbl"><thead><tr>
  <th>Segment</th><th># CSPs</th><th>Median change ₹</th><th>Avg change ₹</th><th>Per cx earnings ₹</th>
</tr></thead><tbody>
"""
for _sr in _seg_rows:
    _s   = _sr["Segment"]
    _n   = _sr["# CSPs"]
    _med = _sr["Median change ₹"]
    _avg = _sr["Avg change ₹"]
    _pcx = _sr["Per cx earnings ₹"]
    _ic  = _impact_color(_med)
    _sgn  = "+" if _med >= 0 else ""
    _sgn2 = "+" if _avg >= 0 else ""
    _st_html += (
        f'<tr>'
        f'<td>{_seg_dot(_s)}</td>'
        f'<td style="font-weight:700;color:#374151">{_n:,}</td>'
        f'<td style="font-weight:800;font-size:14px;color:{_ic}">₹{_sgn}{_med:,}</td>'
        f'<td style="font-size:12px;color:#6B7280">₹{_sgn2}{_avg:,}</td>'
        f'<td style="font-weight:700;color:#374151">₹{_pcx:,}</td>'
        f'</tr>'
    )
_st_html += "</tbody></table></div>"
st.markdown(_st_html, unsafe_allow_html=True)

# ── AUTO-GENERATED INSIGHTS ────────────────────────────────────────────────────
_ins_lines = []

# Insight 1 — primary driver
_drv_map  = {"fixed payout": _fixed_chg_tot, "IX bonus": _bonus_chg_tot, "device penalty": _penalty_tot}
_top_drv  = max(_drv_map, key=lambda k: abs(_drv_map[k]))
_top_val  = _drv_map[_top_drv]
_drv_dir  = "reducing income" if _top_val < 0 else "boosting income"
_ins_lines.append(
    f"<strong>{_top_drv.title()}</strong> is the biggest driver, "
    f"{_drv_dir} by <strong>₹{abs(_top_val)/1e5:.1f}L</strong> across all CSPs."
)

# Insight 2 — device efficiency gap (only if penalty is meaningful)
_dev_csps = _am[_am["total_idle_devices"] > 0].copy()
if len(_dev_csps) > 0:
    _dev_csps["_ipd"] = _dev_csps["fw_post"] / _dev_csps["total_idle_devices"] / PERIOD_DIV
    _high_dev_csps = _dev_csps[_dev_csps["total_idle_devices"] >= float(_dp75)]
    _low_dev_csps  = _dev_csps[_dev_csps["total_idle_devices"] <  float(_dp75)]
    _hd_ipd = _high_dev_csps["_ipd"].mean() if len(_high_dev_csps) > 0 else 0
    _ld_ipd = _low_dev_csps["_ipd"].mean()  if len(_low_dev_csps)  > 0 else 0
    if _hd_ipd < _ld_ipd and _ld_ipd != 0:
        _ins_lines.append(
            f"CSPs with many idle devices earn <strong>₹{_hd_ipd:,.0f}</strong> per device vs "
            f"<strong>₹{_ld_ipd:,.0f}</strong> for smaller CSPs — "
            f"more devices means lower income efficiency."
        )
    elif _am["post_penalty"].sum() > 0:
        _pen_pct = (_am["post_penalty"] > 0).mean() * 100
        _ins_lines.append(
            f"<strong>{_pen_pct:.0f}%</strong> of CSPs incur idle device penalties. "
            f"Returning devices before the grace period would eliminate this cost entirely."
        )

if _ins_lines:
    _ins_html = (
        f"<div style='background:#FFF9F0;border-left:4px solid #D97706;"
        f"border-radius:0 10px 10px 0;padding:12px 18px;margin:12px 0 4px 0'>"
        f"<div style='font-size:10px;font-weight:700;text-transform:uppercase;"
        f"letter-spacing:.08em;color:#92400E;margin-bottom:6px'>KEY INSIGHT</div>"
    )
    for _il in _ins_lines:
        _ins_html += f"<div style='font-size:13px;color:#1F2937;line-height:1.6;margin-bottom:4px'>● {_il}</div>"
    _ins_html += "</div>"
    st.markdown(_ins_html, unsafe_allow_html=True)

# Selectbox to filter WHO section (replaces row-click)
_seg_filter_opts = ["All segments"] + [r["Segment"] for r in _seg_rows]
_sel_seg_filter  = st.selectbox(
    "Filter partners below by segment:",
    options=_seg_filter_opts,
    index=0,
    key="seg_filter",
    label_visibility="collapsed",
)
# Dummy reference so downstream code using _seg_ev still works
class _SegEvStub:
    class selection:
        rows = []
_seg_ev = _SegEvStub()

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 4 — CONTROL PANEL
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
st.markdown(
    f"<p style='font-size:11px;font-weight:700;text-transform:uppercase;"
    f"letter-spacing:.1em;color:{C_GREY};margin-bottom:6px'>"
    f"CHANGE WHAT YOU ARE MEASURING</p>",
    unsafe_allow_html=True,
)
_fw_desc = {
    "Combined": "Full picture — new payout, bonus, and device penalty vs the old system.",
    "Ratecard": "New fixed payout + IX bonus vs old system. Device penalty excluded.",
    "Netbox":   "Device idle penalty only. Use this to isolate that single cost.",
}
_fw_col, _fw_info = st.columns([2, 3])
with _fw_col:
    framework = st.radio(
        "Framework",
        _FW_OPTIONS,
        index=_FW_OPTIONS.index(framework),
        key="framework",
    )
with _fw_info:
    st.markdown(
        f"<div class='info-box' style='margin-top:28px'>{_fw_desc[framework]}</div>",
        unsafe_allow_html=True,
    )
st.caption("Changing this updates all numbers above and below.")

# ──────────────────────────────────────────────────────────────────────────────
# INCOME CHANGE DISTRIBUTION — most important chart
# ──────────────────────────────────────────────────────────────────────────────
st.markdown("<br>", unsafe_allow_html=True)
st.markdown(
    f"<p style='font-size:11px;font-weight:700;text-transform:uppercase;"
    f"letter-spacing:.1em;color:{C_GREY};margin-bottom:4px'>INCOME CHANGE DISTRIBUTION</p>",
    unsafe_allow_html=True,
)

_chg_vals = (_am["fw_delta"] / PERIOD_DIV).dropna()
_p10_chg  = float(_chg_vals.quantile(0.10))
_p90_chg  = float(_chg_vals.quantile(0.90))
_med_chg2 = float(_chg_vals.median())

# Auto-summary sentence
_bulk_lo = int(_chg_vals.quantile(0.25))
_bulk_hi = int(_chg_vals.quantile(0.75))
_n_extreme = int((_chg_vals < _p10_chg).sum())
_extreme_med = int(_chg_vals[_chg_vals < _p10_chg].median()) if _n_extreme > 0 else 0
st.markdown(
    f"<p style='font-size:13px;color:#374151;margin-bottom:8px'>"
    f"Most CSPs are losing between "
    f"<strong>₹{abs(_bulk_lo):,}–₹{abs(_bulk_hi):,}</strong> per cycle. "
    f"<strong>{_n_extreme}</strong> CSPs are seeing extreme drops "
    f"(median <strong>₹{_extreme_med:,}</strong>).</p>",
    unsafe_allow_html=True,
)

_dist_colors = [C_POS if v >= 0 else C_NEG for v in _chg_vals]
_dist_fig = go.Figure()

# Negative losses (red bars)
_neg_vals = _chg_vals[_chg_vals < 0]
_pos_vals = _chg_vals[_chg_vals >= 0]
if len(_neg_vals) > 0:
    _dist_fig.add_trace(go.Histogram(
        x=_neg_vals, nbinsx=40, name="Losing income",
        marker_color=C_NEG, opacity=0.85,
        hovertemplate="Change: ₹%{x:,.0f}<br>CSPs: %{y}<extra></extra>",
    ))
if len(_pos_vals) > 0:
    _dist_fig.add_trace(go.Histogram(
        x=_pos_vals, nbinsx=20, name="Gaining income",
        marker_color=C_POS, opacity=0.85,
        hovertemplate="Change: ₹%{x:,.0f}<br>CSPs: %{y}<extra></extra>",
    ))

# Zero line + median line
_dist_fig.add_vline(x=0, line_width=2, line_color=C_GREY, opacity=0.6)
_dist_fig.add_vline(
    x=_med_chg2, line_width=1.5, line_dash="dash", line_color=C_SEC,
    annotation_text=f"Median ₹{_med_chg2:+,.0f}",
    annotation_position="top right",
    annotation_font_size=11, annotation_font_color=C_SEC,
)

_dist_fig.update_layout(
    height=240,
    barmode="overlay",
    margin=dict(t=10, b=30, l=50, r=20),
    plot_bgcolor=C_WHITE, paper_bgcolor=C_BG,
    showlegend=True,
    legend=dict(orientation="h", y=1.08, x=1, xanchor="right", font_size=11),
    xaxis=dict(
        title="Income change per cycle (₹)", tickprefix="₹", tickformat=",",
        zeroline=False, gridcolor=C_BORDER,
    ),
    yaxis=dict(title="# CSPs", gridcolor=C_BORDER),
    bargap=0.02,
)
st.plotly_chart(_dist_fig, width="stretch")

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 5 — WHO IS AFFECTED
# ──────────────────────────────────────────────────────────────────────────────
if _sel_seg_filter != "All segments":
    _drill_df  = _am[_am["_seg"] == _sel_seg_filter].copy()
    _who_label = f"WHO IS AFFECTED  —  {_sel_seg_filter}  ({len(_drill_df):,} partners)"
else:
    _drill_df  = _am.copy()
    _who_label = f"WHO IS AFFECTED  —  All {len(_am):,} partners"

st.markdown(
    f"<p style='font-size:11px;font-weight:700;text-transform:uppercase;"
    f"letter-spacing:.1em;color:{C_GREY};margin-bottom:6px'>"
    f"{_who_label}</p>",
    unsafe_allow_html=True,
)

_d = _drill_df[[
    "csp_name","pre_income","fw_post","fw_delta",
    "total_idle_devices","active_customers",
    "avg_fixed","post_fixed","avg_bonus","post_ix","post_penalty",
]].copy()
for _col in ["pre_income","fw_post","fw_delta","avg_fixed","post_fixed","avg_bonus","post_ix","post_penalty"]:
    _d[_col] /= PERIOD_DIV
_d["fixed_change"] = _d["post_fixed"] - _d["avg_fixed"]
_d["bonus_change"] = _d["post_ix"]    - _d["avg_bonus"]
_d["per_cx"]       = _d.apply(
    lambda r: r["fw_post"] / r["active_customers"] if r["active_customers"] > 0 else 0, axis=1
)
_d = _d[[
    "csp_name","fw_delta","pre_income","fw_post",
    "active_customers","per_cx",
    "total_idle_devices",
    "fixed_change","bonus_change","post_penalty",
]].rename(columns={
    "csp_name":          "CSP Name",
    "fw_delta":          "Change ₹",
    "pre_income":        "PRE ₹",
    "fw_post":           "POST ₹",
    "active_customers":  "Active Cx",
    "per_cx":            "Per Cx ₹",
    "total_idle_devices":"Devices",
    "fixed_change":      "Fixed ₹",
    "bonus_change":      "Bonus ₹",
    "post_penalty":      "Penalty ₹",
}).sort_values("Change ₹").reset_index(drop=True)

_p10_threshold = float(_d["Change ₹"].quantile(0.10))

def _row_style(row):
    if row["Change ₹"] <= _p10_threshold:
        return ["background-color:#FFE9E5"] * len(row)
    return [""] * len(row)

_tbl_expand = st.toggle("Show full table", value=False, key="tbl_expand")
_tbl_height = 600 if _tbl_expand else 280

st.dataframe(
    _d.style
      .apply(_row_style, axis=1)
      .format({
          "Change ₹":  "₹{:+,.0f}",
          "PRE ₹":     "₹{:,.0f}",
          "POST ₹":    "₹{:,.0f}",
          "Active Cx": "{:,}",
          "Per Cx ₹":  "₹{:,.0f}",
          "Devices":   "{:,}",
          "Fixed ₹":   "₹{:+,.0f}",
          "Bonus ₹":   "₹{:+,.0f}",
          "Penalty ₹": "−₹{:,.0f}",
      })
      .background_gradient(subset=["Change ₹"], cmap="RdYlGn", vmin=-30000, vmax=15000),
    hide_index=True,
    width="stretch",
    height=_tbl_height,
)
st.caption("Sorted worst first · Red = bottom 10% · Penalty is deducted from POST income")

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 6 — DRILL DOWN
# ──────────────────────────────────────────────────────────────────────────────
_inc_pos2 = active_model[active_model["pre_income"] > 0]["pre_income"]
_ip25g, _ip50g, _ip75g = (float(_inc_pos2.quantile(q)) for q in [0.25, 0.50, 0.75])
_dev_v2 = active_model["total_idle_devices"]
_dp25g, _dp50g, _dp75g = (float(_dev_v2.quantile(q)) for q in [0.25, 0.50, 0.75])
_INC_G = [
    f"Low  (≤P25 · ≤₹{_ip25g/PERIOD_DIV:,.0f})",
    f"Mid  (P25–P50 · ₹{_ip25g/PERIOD_DIV:,.0f}–₹{_ip50g/PERIOD_DIV:,.0f})",
    f"High (P50–P75 · ₹{_ip50g/PERIOD_DIV:,.0f}–₹{_ip75g/PERIOD_DIV:,.0f})",
    f"Top  (above P75 · ₹{_ip75g/PERIOD_DIV:,.0f}+)",
]
_DEV_G = [
    f"Low    (≤P25 · 0–{int(_dp25g)} dev)",
    f"Medium (P25–P50 · {int(_dp25g)}–{int(_dp50g)} dev)",
    f"High   (P50–P75 · {int(_dp50g)}–{int(_dp75g)} dev)",
    f"V.High (above P75 · {int(_dp75g)}+ dev)",
]
def _ig(v):
    if v <= _ip25g: return _INC_G[0]
    if v <= _ip50g: return _INC_G[1]
    if v <= _ip75g: return _INC_G[2]
    return _INC_G[3]
def _dg(n):
    if n <= _dp25g: return _DEV_G[0]
    if n <= _dp50g: return _DEV_G[1]
    if n <= _dp75g: return _DEV_G[2]
    return _DEV_G[3]

with st.expander("Detailed breakdown — Income × Device grid"):
    _cg = _am.copy()
    _cg["_ib"] = _cg["pre_income"].apply(_ig)
    _cg["_db"] = _cg["total_idle_devices"].apply(_dg)
    _cg_grp = _cg.groupby(["_ib","_db"]).agg(
        CSPs=("csp_id","count"), med_chg=("fw_delta","median")
    ).reset_index()

    # Collect all values for normalisation (drives background intensity)
    _grid_vals = []
    for _ilbl in _INC_G:
        for _dlbl in _DEV_G:
            _c = _cg_grp[(_cg_grp["_ib"]==_ilbl) & (_cg_grp["_db"]==_dlbl)]
            if len(_c) > 0 and _c.iloc[0]["CSPs"] > 0:
                _grid_vals.append(int(round(_c.iloc[0]["med_chg"] / PERIOD_DIV)))
    _vabs = max(abs(min(_grid_vals, default=-1)), abs(max(_grid_vals, default=1)), 1)

    def _cell_bg(val):
        t = max(-1.0, min(1.0, val / _vabs))
        if t < 0:
            intensity = abs(t)
            return f"rgba(220,38,38,{intensity*0.22:.2f})"   # red tint
        return f"rgba(22,163,74,{t*0.20:.2f})"               # green tint

    # Build HTML table
    _g_html = """
<style>
.ig-wrap{margin:6px 0 12px 0;border-radius:14px;overflow:hidden;
         box-shadow:0 6px 32px rgba(45,27,105,.14);}
.ig-tbl{width:100%;border-collapse:collapse;
        font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;}
.ig-tbl th{padding:13px 18px;font-size:11px;font-weight:700;
           letter-spacing:.08em;text-transform:uppercase;text-align:center;}
.ig-th-c{background:#1a0f40;color:#7B6BB0;text-align:left;min-width:160px;}
.ig-th-d{background:#2D1B69;color:#DDD6FF;border-left:1px solid #3D2880;}
.ig-td-r{background:#F3EEFF;color:#3D2880;font-size:12px;font-weight:700;
          padding:14px 18px;border-top:1px solid #E2DAF7;
          border-right:2px solid #C4B5F5;white-space:nowrap;}
.ig-td-c{padding:14px 16px;text-align:center;border:1px solid #EDEDF0;
          vertical-align:middle;transition:filter .15s;}
.ig-td-c:hover{filter:brightness(.94);cursor:default;}
.ig-cnt{font-size:10.5px;color:#999;margin-bottom:4px;font-weight:500;
        letter-spacing:.02em;}
.ig-neg{font-size:17px;font-weight:800;color:#B91C1C;letter-spacing:-.01em;}
.ig-pos{font-size:17px;font-weight:800;color:#15803D;letter-spacing:-.01em;}
.ig-zer{font-size:17px;font-weight:800;color:#555;}
.ig-mmt{font-size:20px;color:#DDD;}
</style>
<div class="ig-wrap"><table class="ig-tbl">
<thead><tr><th class="ig-th-c">Income&nbsp;↓ &nbsp;/&nbsp; Devices&nbsp;→</th>"""
    for _dlbl in _DEV_G:
        _g_html += f'<th class="ig-th-d">{_dlbl}</th>'
    _g_html += "</tr></thead><tbody>"

    for _ilbl in _INC_G:
        _g_html += f'<tr><td class="ig-td-r">{_ilbl}</td>'
        for _dlbl in _DEV_G:
            _c = _cg_grp[(_cg_grp["_ib"]==_ilbl) & (_cg_grp["_db"]==_dlbl)]
            if len(_c) == 0 or _c.iloc[0]["CSPs"] == 0:
                _g_html += '<td class="ig-td-c"><span class="ig-mmt">—</span></td>'
            else:
                _n   = int(_c.iloc[0]["CSPs"])
                _chg = int(round(_c.iloc[0]["med_chg"] / PERIOD_DIV))
                _bg  = _cell_bg(_chg)
                _cls = "ig-neg" if _chg < 0 else ("ig-pos" if _chg > 0 else "ig-zer")
                _sgn = "+" if _chg >= 0 else ""
                _g_html += (
                    f'<td class="ig-td-c" style="background:{_bg}">'
                    f'<div class="ig-cnt">{_n} partners</div>'
                    f'<div class="{_cls}">₹{_sgn}{_chg:,}</div>'
                    f'</td>'
                )
        _g_html += "</tr>"
    _g_html += "</tbody></table></div>"

    st.caption("Each cell — number of partners in that income × device band, and their **median income change per cycle**. Darker red = bigger loss.")
    st.markdown(_g_html, unsafe_allow_html=True)

# ── Excel export ───────────────────────────────────────────────────────────────
import io as _io, datetime as _dt
_buf   = _io.BytesIO()
_fname = f"CSP_Income_Impact_{_dt.date.today().strftime('%Y%m%d')}.xlsx"
_exp_seg = _seg_df.copy()
_exp_csp = _am[[
    "csp_id","csp_name","zone","city","compliance",
    "pre_income","fw_post","fw_delta","total_idle_devices","post_penalty",
    "avg_recharges","recharge_trend",
]].copy()
for _ec in ["pre_income","fw_post","fw_delta","post_penalty"]:
    _exp_csp[_ec] /= PERIOD_DIV
_exp_csp.rename(columns={
    "csp_id":"Partner ID","csp_name":"Partner Name","zone":"Zone","city":"City",
    "compliance":"Compliance",
    "pre_income":"Previous income/cycle","fw_post":"New income/cycle","fw_delta":"Change/cycle",
    "total_idle_devices":"Idle Devices","post_penalty":"Penalty/cycle",
    "avg_recharges":"Avg Recharges/month","recharge_trend":"Trend",
}, inplace=True)
_exp_params = pd.DataFrame([
    {"Parameter":"Framework",             "Value": framework},
    {"Parameter":"View by",               "Value": segment_by},
    {"Parameter":"PRE Cycles",            "Value": pre_cycles},
    {"Parameter":"POST Fixed ₹/recharge", "Value": post_fixed},
    {"Parameter":"50 Mbps Churn %",       "Value": churn_50},
    {"Parameter":"IX OK ₹/recharge",      "Value": ix_ok},
    {"Parameter":"IX Good ₹/recharge",    "Value": ix_good},
    {"Parameter":"IX V.Good ₹/recharge",  "Value": ix_vgood},
    {"Parameter":"IX OK threshold",       "Value": thr_ok},
    {"Parameter":"IX Good threshold",     "Value": thr_good},
    {"Parameter":"IX V.Good threshold",   "Value": thr_vgood},
    {"Parameter":"Uptime weight %",       "Value": uptime_w},
    {"Parameter":"Penalty ₹/device/day",  "Value": penalty_per_dev},
    {"Parameter":"Penalty grace days",    "Value": penalty_grace},
    {"Parameter":"Return % 0–10 dev",     "Value": int(ret_pct_0_10*100)},
    {"Parameter":"Return % 10–50 dev",    "Value": int(ret_pct_10_50*100)},
    {"Parameter":"Return % 50–150 dev",   "Value": int(ret_pct_50_150*100)},
    {"Parameter":"Return % 150+ dev",     "Value": int(ret_pct_150p*100)},
    {"Parameter":"Export Date",           "Value": str(_dt.date.today())},
])
with pd.ExcelWriter(_buf, engine="openpyxl") as _writer:
    _exp_seg.to_excel(_writer,    sheet_name="Segment Summary", index=False)
    _exp_csp.to_excel(_writer,    sheet_name="Partner Data",    index=False)
    _exp_params.to_excel(_writer, sheet_name="Parameters",      index=False)
_buf.seek(0)
st.download_button(
    label="⬇ Download Excel",
    data=_buf, file_name=_fname,
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

# ── Secondary tabs ─────────────────────────────────────────────────────────────
st.markdown("---")
tab1, tab2, tab3, tab4 = st.tabs([
    "🔍 CSP Lookup", "📦 Device Penalty", "🔢 IX Score", "🎯 Payout Planner"
])

# ── Tab 1: CSP Lookup ──────────────────────────────────────────────────────────
with tab1:
    st.markdown("<div class='section-head'>CSP Lookup</div>", unsafe_allow_html=True)
    _all_names = sorted(active_model["csp_name"].dropna().unique().tolist())
    _sel_name  = st.selectbox("Select CSP", _all_names, key="lookup_csp")
    if _sel_name:
        sel_row = active_model[active_model["csp_name"] == _sel_name].iloc[0]
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("PRE Income/cycle",  f"₹{sel_row['pre_income']/PERIOD_DIV:,.0f}")
        a2.metric("POST Income/cycle", f"₹{sel_row['post_income']/PERIOD_DIV:,.0f}",
                  delta=f"{sel_row['delta_pct']:+.1f}%")
        a3.metric("IX Score",          f"{sel_row['ix_score']:.1f}")
        a4.metric("Idle Devices",      f"{int(sel_row['total_idle_devices']):,}")
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Compliance",        sel_row["compliance"])
        b2.metric("Fixed Payout/cycle",f"₹{sel_row['post_fixed']/PERIOD_DIV:,.0f}")
        b3.metric("IX Bonus/cycle",    f"₹{sel_row['post_ix']/PERIOD_DIV:,.0f}")
        b4.metric("Device Penalty/cycle",f"−₹{sel_row['post_penalty']/PERIOD_DIV:,.0f}")

# ── Tab 2: Device Penalty ──────────────────────────────────────────────────────
with tab2:
    st.markdown("<div class='section-head'>Device Idle Penalty</div>", unsafe_allow_html=True)
    n_with_penalty = int((model["post_penalty"] > 0).sum())
    total_dev  = int(model["total_idle_devices"].sum())
    dev_ont    = int(model["ont_count"].sum())
    dev_rtr    = int(model["router_count"].sum())
    n_zero_pen = int((model["post_penalty"] == 0).sum())

    td1, td2, td3 = st.columns(3)
    td1.metric("CSPs with zero penalty",  f"{n_zero_pen:,}")
    td2.metric("CSPs paying a penalty",   f"{n_with_penalty:,}")
    td3.metric("Total idle devices",      f"{total_dev:,}",
               help=f"{dev_ont:,} ONTs + {dev_rtr:,} Routers")
    td4, td5, td6 = st.columns(3)
    td4.metric("Avg penalty/CSP/cycle",    f"₹{pen_avg/PERIOD_DIV:,.0f}")
    td5.metric("Median penalty/CSP/cycle", f"₹{pen_med/PERIOD_DIV:,.0f}")
    td6.metric("P80 penalty/cycle",        f"₹{pen_p80/PERIOD_DIV:,.0f}")

    st.markdown("---")
    st.markdown("<div class='section-head'>Top 30 CSPs by Idle Devices</div>", unsafe_allow_html=True)
    _top30 = (model[model["total_idle_devices"] > 0]
              .nlargest(30, "total_idle_devices")
              [["csp_name","total_idle_devices","post_penalty"]].copy())
    _top30["penalty_cycle"] = _top30["post_penalty"] / PERIOD_DIV
    _top30 = _top30.sort_values("total_idle_devices", ascending=True)
    fig_dev_bar = go.Figure(go.Bar(
        x=_top30["total_idle_devices"], y=_top30["csp_name"], orientation="h",
        marker_color=C_BRAND,
        text=_top30["total_idle_devices"].astype(str) + " dev  ·  ₹" +
             _top30["penalty_cycle"].apply(lambda v: f"{v:,.0f}") + "/cycle",
        textposition="outside",
        hoverinfo="skip",
    ))
    fig_dev_bar.update_layout(
        height=max(300, 22*len(_top30)),
        margin=dict(t=10, b=10, l=200, r=160),
        plot_bgcolor=C_WHITE, paper_bgcolor=C_BG,
        xaxis_title="Idle Devices",
        yaxis=dict(tickfont=dict(size=11)),
    )
    st.plotly_chart(fig_dev_bar, width="stretch")

    st.markdown("---")
    st.markdown("<div class='section-head'>Device Count Cohorts — Return % Assumptions</div>",
                unsafe_allow_html=True)
    _coh_bins   = [0, 10, 50, 150, float("inf")]
    _coh_labels = ["0–10","10–50","50–150","150+"]
    _coh_ret    = [ret_pct_0_10, ret_pct_10_50, ret_pct_50_150, ret_pct_150p]
    _m_dev      = model[model["total_idle_devices"] > 0].copy()
    _m_dev["cohort"] = pd.cut(_m_dev["total_idle_devices"],
                               bins=_coh_bins, labels=_coh_labels, right=True)
    _coh_rows = []
    for _lbl, _rp in zip(_coh_labels, _coh_ret):
        _grp = _m_dev[_m_dev["cohort"] == _lbl]
        _coh_rows.append({
            "Device Bucket":        _lbl,
            "CSPs":                 len(_grp),
            "Avg Devices/CSP":      round(_grp["total_idle_devices"].mean(), 1) if len(_grp) else 0,
            "Return % Assumed":     f"{int(_rp*100)}%",
            "Avg Penalty/CSP/cycle":round(_grp["post_penalty"].mean()/PERIOD_DIV, 0) if len(_grp) else 0,
            "Total Penalty/cycle":  round(_grp["post_penalty"].sum()/PERIOD_DIV, 0),
        })
    st.dataframe(
        pd.DataFrame(_coh_rows).style.format({
            "Avg Devices/CSP":        "{:.1f}",
            "Avg Penalty/CSP/cycle":  "₹{:,.0f}",
            "Total Penalty/cycle":    "₹{:,.0f}",
        }),
        hide_index=True, width="stretch",
    )

    st.markdown("---")
    dev_tbl = (
        model[model["total_idle_devices"] > 0][[
            "csp_name","zone","compliance","total_idle_devices",
            "post_penalty","pre_income","post_income","delta",
        ]].rename(columns={
            "csp_name":"CSP","zone":"Zone","compliance":"Compliance",
            "total_idle_devices":"Idle Devices",
            "post_penalty":"Penalty/cycle (₹)",
            "pre_income":"PRE ₹/cycle","post_income":"POST ₹/cycle","delta":"Chg/cycle (₹)",
        }).assign(**{
            "Penalty/cycle (₹)": lambda df: df["Penalty/cycle (₹)"]/PERIOD_DIV,
            "PRE ₹/cycle":       lambda df: df["PRE ₹/cycle"]/PERIOD_DIV,
            "POST ₹/cycle":      lambda df: df["POST ₹/cycle"]/PERIOD_DIV,
            "Chg/cycle (₹)":     lambda df: df["Chg/cycle (₹)"]/PERIOD_DIV,
        }).sort_values("Idle Devices", ascending=False).reset_index(drop=True)
    )
    def _rc_pen(row):
        c = {"Compliant":"#E1FAED","At Risk":"#FFE6CC","Non-Compliant":"#FFE9E5"}
        return [f"background-color:{c.get(row['Compliance'],'')}"] * len(row)
    st.dataframe(
        dev_tbl.style.apply(_rc_pen, axis=1).format({
            "Idle Devices":       "{:,}",
            "Penalty/cycle (₹)":  "₹{:,.0f}",
            "PRE ₹/cycle":        "₹{:,.0f}",
            "POST ₹/cycle":       "₹{:,.0f}",
            "Chg/cycle (₹)":      "₹{:+,.0f}",
        }),
        width="stretch", height=420,
    )

# ── Tab 3: IX Score ────────────────────────────────────────────────────────────
with tab3:
    st.markdown("<div class='section-head'>IX Score</div>", unsafe_allow_html=True)
    ix_tbl = model[[
        "csp_name","zone","compliance","ix_score","uptime_pct","speed_compliance_pct",
        "ix_bonus_per_rcg","post_recharges","post_ix",
    ]].copy()
    ix_tbl["post_recharges"] /= PERIOD_DIV
    ix_tbl["post_ix"]        /= PERIOD_DIV
    ix_tbl = ix_tbl.rename(columns={
        "csp_name":"CSP","zone":"Zone","compliance":"Compliance",
        "ix_score":"IX Score","uptime_pct":"Uptime %","speed_compliance_pct":"Speed %",
        "ix_bonus_per_rcg":"IX Bonus/rcg (₹)",
        "post_recharges":"Est. Recharges/cycle",
        "post_ix":"Est. IX Bonus/cycle (₹)",
    }).sort_values("IX Score", ascending=False).reset_index(drop=True)

    fig_ix = px.histogram(model[model["ix_score"] > 0], x="ix_score", nbins=20,
        color="compliance", color_discrete_map=COMP_CLR,
        labels={"ix_score":"IX Score"}, title="IX Score Distribution")
    fig_ix.update_layout(plot_bgcolor=C_WHITE, paper_bgcolor=C_BG, legend_title="")
    st.plotly_chart(fig_ix, width="stretch")

    def _rc2(row):
        c = {"Compliant":"#E1FAED","At Risk":"#FFE6CC","Non-Compliant":"#FFE9E5"}
        return [f"background-color:{c.get(row['Compliance'],'')}"] * len(row)
    st.dataframe(
        ix_tbl.style.apply(_rc2, axis=1).format({
            "IX Score":"{:.1f}","Uptime %":"{:.1f}","Speed %":"{:.1f}",
            "IX Bonus/rcg (₹)":"₹{:.0f}",
            "Est. Recharges/cycle":"{:,.1f}",
            "Est. IX Bonus/cycle (₹)":"₹{:,.0f}",
        }),
        width="stretch", height=500,
    )

# ── Tab 4: Payout Planner ──────────────────────────────────────────────────────
with tab4:
    st.markdown("<div class='section-head'>Payout Planner</div>", unsafe_allow_html=True)
    _baseline_cost  = active_model["post_income"].sum() / PERIOD_DIV
    _csps_better    = int((active_model["post_income"] >= active_model["pre_income"]).sum())
    _csps_worse     = int(n_active - _csps_better)
    _losing         = active_model[active_model["post_income"] < active_model["pre_income"]]
    _avg_drop       = abs(_losing["delta"].mean() / PERIOD_DIV) if len(_losing) else 0

    _ba1, _ba2, _ba3, _ba4 = st.columns(4)
    _ba1.metric("Total payout/cycle",     f"₹{_baseline_cost/1e5:.1f}L")
    _ba2.metric("CSPs better off",         f"{_csps_better:,}")
    _ba3.metric("CSPs worse off",          f"{_csps_worse:,}")
    _ba4.metric("Avg drop/losing CSP/cycle",f"₹{_avg_drop:,.0f}")

    st.markdown("---")
    st.markdown(
        f"<div class='section-head'>Near-Miss — {len(near_miss)} CSPs just below IX bonus threshold</div>",
        unsafe_allow_html=True,
    )
    st.caption(
        f"IX Score {thr_ok-10}–{thr_ok}.  Get ₹{post_fixed}/rcg but ₹0 IX bonus.  "
        f"Smallest improvement unlocks +₹{ix_ok}/recharge."
    )
    if len(near_miss) > 0:
        _nm = near_miss[[
            "csp_name","zone","ix_score","uptime_pct","speed_compliance_pct",
            "avg_recharges","pre_income","post_income","delta",
        ]].copy()
        _nm["ix_gap"] = thr_ok - _nm["ix_score"]
        for _c in ["pre_income","post_income","delta","avg_recharges"]:
            _nm[_c] /= PERIOD_DIV
        # compute AFTER dividing avg_recharges so it's per-cycle
        _nm["bonus_if_qualified"] = _nm["avg_recharges"] * ix_ok
        _nm = _nm.sort_values("ix_gap").rename(columns={
            "csp_name":"CSP","zone":"Zone",
            "ix_score":"IX Score","uptime_pct":"Uptime %","speed_compliance_pct":"Speed %",
            "avg_recharges":"Recharges/cycle",
            "pre_income":"PRE ₹/cycle","post_income":"POST ₹/cycle","delta":"Drop ₹/cycle",
            "ix_gap":"Pts Short","bonus_if_qualified":"Bonus if Qualified ₹/cycle",
        }).reset_index(drop=True)
        st.dataframe(
            _nm.style.format({
                "IX Score":"{:.1f}","Uptime %":"{:.1f}","Speed %":"{:.1f}",
                "Recharges/cycle":"{:,.0f}",
                "PRE ₹/cycle":"₹{:,.0f}","POST ₹/cycle":"₹{:,.0f}",
                "Drop ₹/cycle":"₹{:+,.0f}","Pts Short":"{:.1f}",
                "Bonus if Qualified ₹/cycle":"₹{:,.0f}",
            }),
            width="stretch", height=380,
        )
    else:
        st.info("No CSPs within 10 points of the OK threshold.")
