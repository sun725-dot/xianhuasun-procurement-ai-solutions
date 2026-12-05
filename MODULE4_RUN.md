# Module 4 – Price outlook (forecast + backtest) and price-claim defence

## Files in this package
| File | Where it goes | What it does |
|---|---|---|
| data/claims/price_claims.csv | new | 6 supplier price-increase claims received in Nov 2026 |
| src/price_outlook.py | new | 5 simple forecast models, rolling backtest, 6-month forecast with 80% range |
| src/check_claims.py | new | Checks each claim against contract + market; verdict and unsupported € per year |
| answer_key/claims_key.csv | new | Expected verdict for each claim |
| run_pipeline.py | replaces old | Adds steps 8/9 and 9/9 |
| README.md | replaces old | Module 4 added |

## Run
    python run_pipeline.py

## Expected result
Step 8/9: naive is best for propylene and freight; small gains for resin (+2%) and butyl acetate (+4%).
Step 9/9: unsupported increases EUR 1,180,379 per year; answer key 6/6 verdicts match.

## Talking points
- A model must beat the naive forecast in a backtest before we trust it. For propylene, it did not, so I use naive with an honest range.
- Claims are judged on the contract first (does the supplier have a right?), the market second (does the index support it?).
- The Q4 2026 average uses one forecast month (Dec 2026); it is flagged in the output.
