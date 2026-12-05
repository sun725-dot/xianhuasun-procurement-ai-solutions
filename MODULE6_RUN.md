# Module 6 – Supplier base → packaging tender → award optimiser

## Files in this package
| File | Where it goes | What it does |
|---|---|---|
| data/tender/packaging_bids_2027.csv | new | 7 bids for FIBC bulk bags and pallets (mixed currencies, units, incoterms) |
| src/supplier_base.py | new | Concentration per category, qualified alternatives, lever per category |
| src/award_optimiser.py | new | Bid normalisation to landed EUR, linear-program award, scenarios, brute-force check |
| run_pipeline.py | replaces old | Adds steps 11/12 and 12/12 |
| README.md | replaces old | Module 6 added |

Install after Module 4 and Module 5.

## Run
    python run_pipeline.py

## Expected result
Step 11/12: 4 categories to tender (FIBC, additives, road freight, pallets), 4 single-source risks, 1 dual-source chance (PP).
Step 12/12: saving EUR 117,842 per year (8.6%); the 70% rule costs EUR 2,193; a new bidder could add EUR 70,229 once qualified; brute-force check: same optimum.

## Talking points
- The optimiser does the arithmetic; the buyer sets the rules (70% cap, qualified suppliers only) and makes the award.
- The 70% supply-security rule costs only EUR 2,193 a year: cheap insurance, and the number makes the trade-off visible.
- The cheapest bidder is not qualified yet. Qualification is worth EUR 70k a year, so it is worth the samples and audit.
- I do not trust a solver blindly: a brute-force search over all splits finds the same optimum.
