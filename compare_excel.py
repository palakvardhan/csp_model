import pandas as pd
import warnings
warnings.filterwarnings('ignore')

xl = pd.read_excel(r'C:\Users\Palak Vardhan\Downloads\query_result_2026-03-24T12_10_27.143522306Z.xlsx')
xl['csp_id'] = xl['PARTNER_ACCOUNT_ID'].astype(str)

for c in ['M0_RECHARGES','M1_RECHARGES','M2_RECHARGES',
          'M0_FIXED_PAYOUT','M1_FIXED_PAYOUT','M2_FIXED_PAYOUT',
          'M0_RATING_BONUS_PAYOUT','M1_RATING_BONUS_PAYOUT','M2_RATING_BONUS_PAYOUT',
          'M0_SERVICE_SLA_BONUS_PAYOUT','M1_SERVICE_SLA_BONUS_PAYOUT','M2_SERVICE_SLA_BONUS_PAYOUT',
          'M0_DEVICE_SLA_BONUS_PAYOUT','M1_DEVICE_SLA_BONUS_PAYOUT','M2_DEVICE_SLA_BONUS_PAYOUT',
          'M0_PX_LOTTERY','M1_PX_LOTTERY','M2_PX_LOTTERY',
          'TOTAL_M0_PAYOUT','TOTAL_M1_PAYOUT','TOTAL_M2_PAYOUT']:
    xl[c] = pd.to_numeric(xl[c], errors='coerce').fillna(0)

xl['total_3m'] = xl['TOTAL_M0_PAYOUT'] + xl['TOTAL_M1_PAYOUT'] + xl['TOTAL_M2_PAYOUT']
xl['recharges_3m'] = xl['M0_RECHARGES'] + xl['M1_RECHARGES'] + xl['M2_RECHARGES']

print('=== EXCEL FILE SUMMARY ===')
print(f'Total rows (all CSPs):          {len(xl)}')
print(f'With any payout in 3m:          {(xl["total_3m"] > 0).sum()}')
print(f'Zero payout all 3 months:       {(xl["total_3m"] == 0).sum()}')

active = xl[xl['total_3m'] > 0]
print(f'\n=== ACTIVE CSPs: {len(active)} ===')
print(f'M0 = March 2026 (partial — only bonuses, no fixed commission yet)')
print(f'M1 = February 2026 (complete)')
print(f'M2 = January 2026 (complete)')

print(f'\n--- MONTHLY TOTALS ---')
print(f'TOTAL_M2 (Jan):   Rs.{xl["TOTAL_M2_PAYOUT"].sum()/100000:.2f}L')
print(f'TOTAL_M1 (Feb):   ₹{xl["TOTAL_M1_PAYOUT"].sum()/100000:.2f}L')
print(f'TOTAL_M0 (Mar):   ₹{xl["TOTAL_M0_PAYOUT"].sum()/100000:.2f}L  ← partial month')
print(f'\nAvg monthly (M1+M2 only, 2 complete months): ₹{(xl["TOTAL_M1_PAYOUT"].sum()+xl["TOTAL_M2_PAYOUT"].sum())/2/100000:.2f}L')
print(f'Avg monthly (M0+M1+M2 / 3):                  ₹{xl["total_3m"].sum()/3/100000:.2f}L')
print(f'\n  ↳ MODEL shows PRE Income = ₹458.9L/month')

print(f'\n--- JANUARY (M2) COMPONENT BREAKDOWN ---')
print(f'Fixed payout:      ₹{xl["M2_FIXED_PAYOUT"].sum()/100000:.2f}L')
print(f'Rating bonus:      ₹{xl["M2_RATING_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'Service SLA bonus: ₹{xl["M2_SERVICE_SLA_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'Device SLA bonus:  ₹{xl["M2_DEVICE_SLA_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'PX Lottery:        ₹{xl["M2_PX_LOTTERY"].sum()/100000:.2f}L')
print(f'TOTAL_M2:          ₹{xl["TOTAL_M2_PAYOUT"].sum()/100000:.2f}L')

print(f'\n--- FEBRUARY (M1) COMPONENT BREAKDOWN ---')
print(f'Fixed payout:      ₹{xl["M1_FIXED_PAYOUT"].sum()/100000:.2f}L')
print(f'Rating bonus:      ₹{xl["M1_RATING_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'Service SLA bonus: ₹{xl["M1_SERVICE_SLA_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'Device SLA bonus:  ₹{xl["M1_DEVICE_SLA_BONUS_PAYOUT"].sum()/100000:.2f}L')
print(f'PX Lottery:        ₹{xl["M1_PX_LOTTERY"].sum()/100000:.2f}L')
print(f'TOTAL_M1:          ₹{xl["TOTAL_M1_PAYOUT"].sum()/100000:.2f}L')

print(f'\n--- RECHARGES ---')
print(f'M2 (Jan): {int(xl["M2_RECHARGES"].sum())}')
print(f'M1 (Feb): {int(xl["M1_RECHARGES"].sum())}')
print(f'M0 (Mar): {int(xl["M0_RECHARGES"].sum())}  ← partial')

print(f'\n--- CSP COUNT COMPARISON ---')
print(f'Excel total CSPs:   {len(xl)}')
print(f'Model active CSPs:  1,204')
print(f'Excel active (any payout): {(xl["total_3m"] > 0).sum()}')
print(f'Model active w/ recharges: 1,184')

# Gap: what is in excel but not model (inactive etc)
print(f'\nExtra CSPs in Excel vs model: {len(xl) - 1204}')
print(f'(likely includes inactive/churned CSPs not in SUPPLY_MODEL active filter)')
