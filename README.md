# Kemora Procurement AI: from raw ERP data to contract leakage

A procurement-analytics pipeline built with Python and PostgreSQL on a synthetic chemical company, "Kemora Chemicals" (Malaysia and Thailand, three ERP systems). It turns messy purchase data into a trusted spend cube, then checks every invoice against its contract.

Every step is tested against an answer key, because the data is synthetic and the planted issues are known.

| Result | Value |
|---|---|
| Source files → rows loaded | 18 files → 2,704 rows |
| Staging reconciliation | 1,540 lines = 1,510 clean + 5 quarantined + 25 duplicates removed |
| Supplier matching | 33 vendor records → 15 real suppliers, 33/33 correct |
| Spend cube | 1,510 lines, €35,964,388, equal to clean staging |
| Contract monitoring | €68,810 paid above contract; 70/70 planted issues found, 0 false alarms |

## Architecture

```
data/ (CSV, Excel)  →  raw  →  stg  →  core  →  mart  →  output/*.csv (Power BI)
                     Python   SQL     SQL+Py   SQL
```

| Layer | Contents | Built by |
|---|---|---|
| `raw` | Exact text copies of the 18 files, with source file, sheet, row number and load time | `src/load_raw.py` |
| `stg` | One shape for three ERPs: dates, numbers, units, MYR/THB → EUR | `sql/1_stg/` |
| `dq` | Data-quality issues (remove, quarantine, info) and the load log | `sql/1_stg/05_dq_issues.sql` |
| `core` | Suppliers, materials, contracts, allowed contract prices, fact table | `src/match_suppliers.py`, `sql/2_core/` |
| `mart` | Spend cube, contract flags, invoice anomalies | `sql/3_mart/` |

All SQL objects are views, rebuilt on every run in file-name order, so a run is idempotent.

## The pipeline: `python run_pipeline.py`

| Step | What it does | Stops the run if |
|---|---|---|
| 1 Drop views | Clears views so raw tables can be reloaded | — |
| 2 Load raw | Full reload of every file into `raw` | File rows ≠ database rows |
| 3 Staging + data quality | Cleans and unifies; 6 quality rules | — |
| 4 Supplier matching | Tax number → clean name → fuzzy (rapidfuzz) → buyer review | Any uncertain pair has no Y/N decision |
| 5 Core + mart | Material map, spend cube, contract prices, contract checks, anomalies | — |
| 6 Reconcile + export | Staging and cube totals; `output/spend_cube.csv` | Rows or euros differ |
| 7 Contract findings | Summary, answer-key check, `output/contract_findings.csv` | — |

## Methods

**Supplier matching (Module 2).** Cheapest safe method first: same tax number, then same cleaned name, then fuzzy similarity (88+ merges automatically, 65–87 goes to a buyer). Uncertain pairs are written to `review/supplier_review.csv`; the pipeline stops until each has a Y/N decision. An LLM is available only as a fallback for names with no Latin letters and was needed 0 times.

**Contract monitoring (Module 3).** Each invoice is compared with the contract valid on its PO date, for the same material and plant. Index-linked contracts are replayed quarter by quarter: formula, rounding, one-way clauses ("increase only, never decreases") and small-order surcharges.

| Check | Rule |
|---|---|
| Paid above contract price | Paid > allowed price × 1.005 |
| Index price not applied | The same, on an index-linked contract |
| Expired contract price still paid | The PO still points to an expired contract |
| Off-contract buying | A valid contract exists with another supplier, and the price paid was higher |
| Invoice without PO, PO after invoice | Maverick buying (SAP systems only) |
| Duplicate invoice | Same supplier and amount within 7 days, same reference once letters are removed |
| Price outlier | Robust score (median / MAD) > 3.5 and more than 50% off the usual price |

## Validation

| Test | Result |
|---|---|
| Supplier groups vs `answer_key/supplier_mapping_key.csv` | 33/33 |
| Contract and invoice findings vs `answer_key/contract_findings_key.csv` | 70/70 found (recall), 0 flags outside the key (precision) |
| Traps that must not be flagged | 11 small orders with a legitimate +5% surcharge, 3 lines inside the 0.5% tolerance: none flagged |

One lesson from testing: the robust price score on its own flagged 25 lines, because fixed contract prices barely vary. Adding a 50% materiality rule kept both real outliers and removed all false alarms.

## Known limits

- Full reload on every run, which is right for this data size. At scale: incremental loads with a watermark and an upsert key, plus a periodic full reload to reconcile.
- Checks run on invoices, so an open PO is flagged only once it is invoiced.
- The Penang ERP has no purchase orders, so maverick-buying checks cover the SAP systems only.

## Run it

Requirements: Python 3.10+, PostgreSQL 14+.

```bash
python -m pip install -r requirements.txt
```

Create a database `kemora` with five schemas:

```sql
create schema raw; create schema stg; create schema dq; create schema core; create schema mart;
```

Copy `.env.example` to `.env` and set your connection string, then run:

```bash
python run_pipeline.py
```

The first run stops at supplier review: fill the `decision` column in `review/supplier_review.csv` with Y or N, save, and run again.

## Roadmap

| Module | Topic | Status |
|---|---|---|
| 1 | Data foundation, data-quality rules | Done |
| 2 | Spend baseline: supplier and material harmonisation, spend cube | Done |
| 3 | Contract monitoring, maverick buying, invoice anomalies | Done |
| 4 | Price-claim defence and price outlook (forecast with backtest) | Next |
| 5 | Contract Q&A (RAG with pgvector) | Planned |
| 6 | Supplier fragmentation → tender assistant → award optimiser | Planned |
| 7 | Negotiation agent with buyer approval and token-cost control | Planned |

## Data

All companies, people and figures are fictional and generated for this project. No client data is used.
