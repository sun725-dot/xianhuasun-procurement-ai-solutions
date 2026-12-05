"""Module 6b + 6c: packaging tender 2027 (FIBC bulk bags + pallets).

  6b Tender assistant: build the tender baseline (demand and price paid in the last 12 months), then make the bids
     comparable: different currencies, "per 1,000 pc" vs "per pc", FCA + freight vs DAP -> one landed EUR price per unit.
  6c Award optimiser: a linear program chooses how many units each supplier gets, at the lowest total cost, with rules:
       - demand of each lot is met
       - no supplier above its capacity
       - only qualified suppliers
       - supply security: no supplier above 70% of a lot
     Scenarios: price paid today / optimiser / optimiser if the cheapest new bidder were qualified.
  Check: a brute-force search over all splits in 1% steps must find the same cost (the solver is not trusted blindly).
Writes mart.tender_bids, mart.tender_award and output/tender_award.csv.
"""

import itertools

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from src.load_raw import eng, PROJECT

MAX_SHARE = 0.70                     # supply-security rule
OUT_FILE = PROJECT / "output" / "tender_award.csv"


def baseline():
    """Last 12 months: units bought and average landed price paid, per lot."""
    return pd.read_sql("""
        select material_key as lot, round(sum(qty_base)) as demand, sum(amount_eur) / sum(qty_base) as paid_eur
        from mart.spend_cube
        where doc_type = 'INVOICE' and material_key in ('FIBC', 'PALLET')
          and doc_date > (select max(doc_date) from mart.spend_cube) - 365
        group by 1""", eng).set_index("lot")


def normalise_bids():
    bids = pd.read_sql("select * from raw.tender_packaging_bids_2027", eng)
    fx = pd.read_sql("""select currency, rate_to_eur::numeric as r from raw.master_fx_rates_monthly
                        where month = (select max(month) from raw.master_fx_rates_monthly)""", eng)
    fx = dict(zip(fx.currency, fx.r.astype(float)))
    qual = pd.read_sql("""select lower(supplier_name) as s, material_key as lot from raw.master_supplier_qualification
                          where qualification_status = 'Qualified'""", eng)
    qualified = set(zip(qual.s, qual.lot))

    per = bids.price_per.map({"pc": 1, "1,000 pc": 1000})                      # units the price refers to
    unit_local = bids.price.astype(float) / per                                # price for one unit
    freight_myr = bids.freight_per_unit.astype(float)                          # freight quoted in MYR
    bids["landed_eur"] = (unit_local * bids.currency.map(fx) + freight_myr * fx["MYR"]).round(3)
    bids["capacity"] = bids.capacity_per_year.astype(float)
    bids["qualified"] = [(s.lower(), l) in qualified for s, l in zip(bids.supplier, bids.lot)]
    return bids


def optimise(bids, demand, max_share=MAX_SHARE):
    """Linear program: minimise sum(price x units) subject to demand, capacity and the share cap."""
    b = bids.reset_index(drop=True)
    cost = b.landed_eur.to_numpy()
    upper = np.minimum(b.capacity, max_share * b.lot.map(demand)).to_numpy()  # capacity and share cap
    lots = list(demand.index)
    a_eq = np.array([(b.lot == lot).astype(float) for lot in lots])              # each lot: units add up to demand
    res = linprog(cost, A_eq=a_eq, b_eq=demand[lots].to_numpy(), bounds=list(zip([0] * len(b), upper)),
                  method="highs")
    if not res.success:
        raise SystemExit(f"Optimiser found no feasible award: {res.message}")
    return b.assign(units=np.round(res.x), cost_eur=np.round(res.x * cost))


def brute_force(bids, demand, max_share=MAX_SHARE):
    """Independent check: try every split in 1% steps and keep the cheapest that meets all rules."""
    best = 0.0
    for lot, d in demand.items():
        g = bids[bids.lot == lot]
        cheapest = None
        for split in itertools.product(range(101), repeat=len(g) - 1):
            last = 100 - sum(split)
            if last < 0:
                continue
            shares = np.array(split + (last,)) / 100
            units = shares * d
            if (shares > max_share + 1e-9).any() or (units > g.capacity.to_numpy() + 1e-6).any():
                continue
            c = (units * g.landed_eur.to_numpy()).sum()
            cheapest = c if cheapest is None else min(cheapest, c)
        best += cheapest
    return best


def main():
    base = baseline()
    demand = base.demand
    bids = normalise_bids()
    bids.to_sql("tender_bids", eng, schema="mart", if_exists="replace", index=False)
    print(bids[["bid_id", "supplier", "lot", "price", "currency", "price_per", "landed_eur", "capacity", "qualified"]]
          .to_string(index=False))

    today = (base.demand * base.paid_eur).sum()
    award = optimise(bids[bids.qualified], demand)
    no_cap = optimise(bids[bids.qualified], demand, max_share=1.0)
    with_new = optimise(bids, demand)                                          # if every bidder were qualified
    check = brute_force(bids[bids.qualified], demand)

    award = award[award.units > 0]
    award["share"] = (award.units / award.lot.map(demand)).round(2)
    award.to_sql("tender_award", eng, schema="mart", if_exists="replace", index=False)
    OUT_FILE.parent.mkdir(exist_ok=True)
    award.to_csv(OUT_FILE, index=False)

    print("\n   Award (qualified suppliers, max 70% each):")
    print(award[["lot", "supplier", "landed_eur", "units", "share", "cost_eur"]].to_string(index=False))
    print(f"\n   Cost per year: today EUR {today:,.0f} -> award EUR {award.cost_eur.sum():,.0f}"
          f"  = saving EUR {today - award.cost_eur.sum():,.0f} ({1 - award.cost_eur.sum() / today:.1%})")
    print(f"   Price of the 70% supply-security rule: EUR {award.cost_eur.sum() - no_cap.cost_eur.sum():,.0f} per year")
    print(f"   Extra saving if the new bidders pass qualification: "
          f"EUR {award.cost_eur.sum() - with_new.cost_eur.sum():,.0f} per year")
    ok = abs(check - award.cost_eur.sum()) / check < 0.001
    print(f"   Brute-force check (1% steps): EUR {check:,.0f} -> {'same optimum' if ok else 'DIFFERENT'}")
    print("   saved", OUT_FILE.relative_to(PROJECT))


if __name__ == "__main__":
    main()
