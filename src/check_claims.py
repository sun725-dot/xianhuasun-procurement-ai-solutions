"""Module 4b: price-claim defence. For each supplier price-increase claim, answer three questions:
  1. Does the contract give the supplier a right to this price on the effective date?
  2. What does the market (index, actual + forecast) say?
  3. What do we answer, and how much money is unsupported per year?
Verdicts: Reject / Counter at formula / Counter at market / Needs evidence / Accept.
Writes mart.claim_check and output/claim_check.csv, then checks the verdicts against the answer key.
"""

import pandas as pd

from src.load_raw import eng, PROJECT

KEY_FILE = PROJECT / "answer_key" / "claims_key.csv"
OUT_FILE = PROJECT / "output" / "claim_check.csv"
MATERIAL_INDEX = {"PP-H200": "PROP_CFR_SEA", "R40": "RESIN_FS_IDX",       # which market index drives which material
                  "BUAC": "BUAC_CFR_ASIA", "SEAFRT": "FRT_IA_40FT"}


def monthly_index():
    """Actual index values, completed with the forecast where the month has no actual yet."""
    act = pd.read_sql("select month, index_code, value::numeric as value from raw.market_index_monthly", eng)
    fc = pd.read_sql("select month, index_code, forecast as value from core.index_forecast", eng)
    act["source"], fc["source"] = "actual", "forecast"
    m = (pd.concat([act, fc], ignore_index=True)                       # one table, fresh row numbers
           .drop_duplicates(["index_code", "month"], keep="first"))            # actual wins over forecast
    m["value"] = m["value"].astype(float)
    m["quarter"] = pd.PeriodIndex(m["month"], freq="M").asfreq("Q")
    return m


def quarter_avg(m, code, quarter):
    q = m[(m.index_code == code) & (m.quarter == quarter)]
    return q.value.mean(), (q.source == "forecast").sum()               # average, months taken from forecast


def main():
    claims = pd.read_sql("select * from raw.claims_price_claims", eng)
    con = pd.read_sql("select * from core.dim_contract", eng)
    m = monthly_index()
    fx = pd.read_sql("""select currency, rate_to_eur::numeric as rate from raw.master_fx_rates_monthly
                        where month = (select max(month) from raw.master_fx_rates_monthly)""", eng)
    fx = dict(zip(fx.currency, fx.rate.astype(float)))
    # annual volume = invoiced quantity in the last 12 months, per supplier and material
    vol = pd.read_sql("""select supplier_id, material_key, sum(qty_base) as qty from core.fact_spend
                         where doc_type = 'INVOICE' and doc_date > (select max(doc_date) from core.fact_spend) - 365
                         group by 1, 2""", eng)

    rows = []
    for _, c in claims.iterrows():
        k = con[con.contract_no == c.contract_no].iloc[0]
        cur, claimed = float(c.current_price), float(c.claimed_price)
        eff = pd.Timestamp(c.effective_from)
        q_eff = pd.Period(eff, "Q")
        code = MATERIAL_INDEX.get(k.material_key)
        valid = eff <= pd.Timestamp(k.valid_to)                         # is the contract still running then?
        note, market_chg, fc_months = "", None, 0

        if code:                                                        # market view: last quarter vs base quarter
            now, fc_months = quarter_avg(m, code, q_eff - 1)
            base_q = pd.Period(k.valid_from, "Q") - 1                         # quarter before the price was set
            base = float(k.index_base) if pd.notna(k.index_base) else quarter_avg(m, code, base_q)[0]
            market_chg = now / base - 1

        if valid and k.mechanism == "Fixed":
            verdict, allowed = "Reject", cur
            note = f"Fixed price valid until {k.valid_to:%d %b %Y}; no surcharge clause."
        elif pd.notna(k.index_code):                                    # replay the contract formula
            raw = float(k.price) * (1 + float(k.rm_share) * market_chg)
            formula = round(raw / float(k.rounding)) * float(k.rounding)
            if k.direction == "Increase only":
                formula = cur if market_chg <= float(k.threshold) else max(cur, formula)
            allowed = formula
            if valid:
                verdict = "Reject" if claimed > allowed else "Accept"
                note = f"Formula allows {allowed:,.0f} (index {market_chg:+.1%} vs base)."
            else:
                verdict = "Counter at formula" if claimed > allowed else "Accept"
                note = f"Contract ends {k.valid_to:%d %b %Y}; same formula would give {allowed:,.0f} (index {market_chg:+.1%})."
        elif code:                                                      # fixed contract ending, market index exists
            allowed = cur * (1 + max(market_chg, 0))
            verdict = "Reject" if market_chg <= 0 else ("Counter at market" if claimed > allowed else "Accept")
            note = f"Market index {market_chg:+.1%} since the price was set."
        else:                                                           # no contract formula, no index
            verdict, allowed = "Needs evidence", cur
            note = "No market index for this material: ask for a cost breakdown before any change."

        q = vol[(vol.supplier_id == k.supplier_id) & (vol.material_key == k.material_key)].qty
        qty = float(q.iloc[0]) if len(q) else 0.0
        unsupported_eur = max(claimed - allowed, 0) * qty * fx[c.currency]
        rows.append({"claim_id": c.claim_id, "supplier": k.supplier_name, "contract_no": c.contract_no,
                     "material_key": k.material_key, "currency": c.currency, "current": cur, "claimed": claimed,
                     "claimed_pct": claimed / cur - 1, "allowed": round(allowed, 2),
                     "market_change": market_chg, "forecast_months_used": fc_months,
                     "annual_qty": round(qty, 1), "unsupported_eur_per_year": round(unsupported_eur),
                     "verdict": verdict, "evidence": note})

    out = pd.DataFrame(rows)
    out.to_sql("claim_check", eng, schema="mart", if_exists="replace", index=False)
    OUT_FILE.parent.mkdir(exist_ok=True)
    out.to_csv(OUT_FILE, index=False)

    show = out[["claim_id", "supplier", "claimed_pct", "allowed", "verdict", "unsupported_eur_per_year"]].copy()
    show["claimed_pct"] = show.claimed_pct.map("{:+.1%}".format)
    print(show.to_string(index=False))
    print(f"   Unsupported increases pushed back: EUR {out.unsupported_eur_per_year.sum():,.0f} per year")
    if out.forecast_months_used.max():
        print(f"   Note: Q4 2026 index averages use {out.forecast_months_used.max()} forecast month (Dec 2026)")

    if KEY_FILE.exists():
        key = pd.read_csv(KEY_FILE)
        chk = key.merge(out[["claim_id", "verdict"]], on="claim_id", how="left")
        ok = chk.expected_verdict == chk.verdict
        print(f"   Answer key: {ok.sum()}/{len(chk)} verdicts match")
        if not ok.all():
            print(chk[~ok].to_string(index=False))
    print("   saved", OUT_FILE.relative_to(PROJECT))


if __name__ == "__main__":
    main()
