# Module 3 – Contract monitoring + invoice anomalies

## Files in this package
| File | Where it goes | What it does |
|---|---|---|
| sql/1_stg/08_stg_po_lines.sql | new | PO lines from SAP MY + SAP TH in one shape (PO date, contract ref) |
| sql/2_core/03_dim_contract.sql | new | One row per contract, linked to supplier_id and material_key |
| sql/2_core/04_contract_price.sql | new | Allowed price per contract and quarter (index formula, one-way clause, rounding) |
| sql/3_mart/02_contract_checks.sql | new | mart.contract_flags: above contract, expired contract, index not applied, off-contract, invoice without PO, PO after invoice |
| sql/3_mart/03_invoice_anomalies.sql | new | mart.invoice_anomalies: duplicate invoices, price outliers (robust score + 50% materiality) |
| src/check_contracts.py | new | Summary table, answer-key check, export to output/contract_findings.csv |
| answer_key/contract_findings_key.csv | new | 70 planted findings (synthetic data only) |
| run_pipeline.py | replaces old | Adds step 7/7 and drops mart views before reload |

## Run
    python run_pipeline.py

## Expected result (step 7/7)
- Price leakage EUR 68,810
- Answer key: 70/70 planted issues found, 0 flags not in the key

## Traps that must NOT be flagged
- 11 small PP orders below 20 t with the legitimate +5% surcharge (C-101)
- 3 butyl acetate lines at 6,920 vs 6,900 (+0.29%, inside the 0.5% tolerance)

## Known limits (say these in the interview)
- Checks run on invoices (money actually paid). One ProFlex PO dated 30 Nov 2026 has no invoice yet, so it is not flagged.
- Penang has no PO system, so "invoice without PO" is only checked for SAP MY and SAP TH.
- Off-contract buying is flagged only when the other supplier was more expensive.
