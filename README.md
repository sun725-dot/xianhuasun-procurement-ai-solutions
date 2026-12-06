# Kemora Procurement AI: from raw ERP data to contract leakage

A procurement-analytics pipeline built with Python and PostgreSQL on a synthetic chemical company, "Kemora Chemicals" (Malaysia and Thailand, three ERP systems). It turns messy purchase data into a trusted spend cube, then checks every invoice against its contract.

Every step has a check. Where issues were planted in the synthetic data, the check is an answer key.

## Review it in 2 minutes, no install needed

1. **Results and validation:** the table below, and the [Validation](#validation) section.
2. **AI agent output:** open [`output/negotiation/CL-02_brief.md`](output/negotiation/CL-02_brief.md) (negotiation brief) and [`output/negotiation/CL-02_email.md`](output/negotiation/CL-02_email.md) (reply draft), written by the agent for one supplier price claim.
3. **Buyer page:** screenshots of the [Contract Q&A](docs/contract_qa_app.png) and [Negotiation agent](docs/negotiation_agent_app.png) tabs.
4. **Result files:** [`output/contract_findings.csv`](output/contract_findings.csv) (invoices paid above contract) and [`output/claim_check.csv`](output/claim_check.csv) (verdicts on supplier price claims).

| Result | Value |
|---|---|
| Source files → rows loaded | 16 files (17 sheets) → 2,717 rows |
| Staging reconciliation | 1,540 lines = 1,510 clean + 5 quarantined + 25 duplicates removed |
| Supplier matching | 33 vendor records → 15 real suppliers, 33/33 correct |
| Spend cube | 1,510 lines, €35,964,388, equal to clean staging |
| Contract monitoring | €68,810 paid above contract; 70/70 planted issues found, 0 false alarms |
| Price outlook | 4 market indices forecast 6 months ahead; models must beat the naive forecast in a rolling backtest |
| Price-claim defence | 6 supplier claims checked; €1.18m per year of increases not supported by contract or market (rejected, countered, or on hold until evidence); 6/6 verdicts match |
| Contract Q&A (RAG) | 12 contracts, 144 sections; right clause for 16 of 18 test questions, with a citation |
| Supplier base | 9 categories above €100k: 4 to tender, 4 single-source risks, 1 dual-source chance |
| Packaging tender + award optimiser | €117,842 per year estimated saving (8.6%) with a 70% supply-security cap; checked by brute force |
| Negotiation prep agent | Brief + reply draft for each of the 6 claims; every draft checked for invented numbers; approval tier by € at stake |

## Architecture

```
data/ (CSV, Excel)  →  raw  →  stg  →  core  →  mart  →  output/*.csv (Power BI)
                     Python   SQL     SQL+Py   SQL
```

| Layer | Contents | Built by |
|---|---|---|
| `raw` | Exact text copies of the 16 source files, with source file, sheet, row number and load time | `src/load_raw.py` |
| `stg` | One shape for three ERPs: dates, numbers, units, MYR/THB → EUR | `sql/1_stg/` |
| `dq` | Data-quality issues (remove, quarantine, info) and the load log | `sql/1_stg/05_dq_issues.sql` |
| `core` | Suppliers, materials, contracts, allowed contract prices, fact table | `src/match_suppliers.py`, `sql/2_core/` |
| `mart` | Spend cube, contract flags, invoice anomalies, forecast backtest, claim check | `sql/3_mart/`, `src/` |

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
| 8 Price outlook | Forecast + rolling backtest for 4 indices → `core.index_forecast` | — |
| 9 Price-claim defence | Contract right + market evidence per claim → `output/claim_check.csv` | — |
| 10 Contract Q&A | Index the 12 contracts; answer 18 test questions → `output/rag_evaluation.csv` | — |
| 11 Supplier base | Concentration, qualified alternatives and lever per category → `mart.supplier_base` | — |
| 12 Packaging tender | Normalise bids, optimise the award → `output/tender_award.csv` | The solver finds no feasible award |
| 13 Negotiation prep agent | Draft brief + email per claim → `output/negotiation/`, approval queue | — |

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

**Price outlook (Module 4a).** Five simple models (naive, seasonal naive, 3-month average, 12-month drift, damped trend) are compared in a rolling-origin backtest: from January 2024, each month the models forecast the next 1–6 months using only the data known then. The model with the lowest error (MAPE) is used, and only if it beats the naive forecast. For propylene and freight, nothing beat naive, so the forecast is naive with an 80% range from past errors.

| Index | Best model | Backtest error (MAPE, 1–6 months) | Naive error |
|---|---|---|---|
| Propylene CFR SEA | Naive | 3.0% | 3.0% |
| Resin feedstock | Damped trend | 1.5% | 1.5% |
| Butyl acetate CFR Asia | 3-month average | 1.9% | 2.0% |
| Sea freight intra-Asia | Naive | 12.2% | 12.2% |

**Price-claim defence (Module 4b).** Each claim is judged on the contract first, the market second: a fixed price still running → reject; an index formula → replay it with actual index values plus the forecast for missing months; an expiring contract with a market index → compare the market change since the price was set; no index → ask for a cost breakdown.

| Claim | Supplier | Asked | Verdict | Unsupported €/year |
|---|---|---|---|---|
| CL-01 | Pacific Resin (R-40) | +7.0% | Reject: resin index below base, one-way formula gives no increase | 425,846 |
| CL-02 | Selatan Polymers (PP) | +6.0% | Counter at formula: 5,585 MYR/t | 564,549 |
| CL-03 | Orient Solvents (butyl acetate) | +6.5% | Reject: market −1.6% since the price was set | 129,626 |
| CL-04 | Kinta Logistics (sea freight) | +12.0% | Reject: fixed price until 31 Mar 2027 | 21,315 |
| CL-05 | Siam Additives (AO-1010) | +3.9% | Needs evidence: no index; already over-invoiced since Apr 2026 | 9,264 |
| CL-06 | Bangkok Drum & Pack (drums) | +3.8% | Needs evidence: no steel index | 29,779 |

**Contract Q&A (Module 5).** Retrieval-augmented generation: find the right clause first, then answer only from it, with a citation. Each contract is split into its 12 numbered sections; every section carries its contract, supplier and product, so a clause about "notice" still knows which contract it belongs to. PostgreSQL full-text search ranks the sections (section title weighted highest). A guardrail answers "Not found in the contracts" when the best section covers less than 60% of the question's words. With an Anthropic API key, Claude Haiku writes the answer from the top 3 sections; without one, the best matching sentence is returned.

```bash
python -m src.contract_qa "How many days notice to stop the Pacific Resin contract renewing?"
# The contract renews automatically for 12 months unless either party gives written notice
# at least 120 days before the end date. [C-103 §10 Validity, renewal and notice]
```

Buyers use it in the browser, not the terminal: `python -m streamlit run app_contract_qa.py` opens a page with two tabs. **Contract Q&A** shows example questions, the cited answer and the clauses behind it. **Negotiation agent** lets the buyer pick a supplier claim, run the agent, read the brief and reply draft, and approve or reject it (Module 7).

![Contract Q&A page](docs/contract_qa_app.png)

| Test (18 questions, `answer_key/rag_questions.csv`) | Result |
|---|---|
| Right contract and section | 16 / 18 |
| Answer contains the expected fact (15 answerable) | 13 / 15 |
| "Not found" when no contract answers it (3) | 2 / 3 |

The two misses show the limits of keyword search: "end" did not match "valid to" (synonym), and "ethyl acetate" matched the butyl acetate contract (partial name). Next step: hybrid search with embeddings (pgvector), and a check that the product or supplier in the question appears in the retrieved clause.

**Supplier base, tender and award optimiser (Module 6).** For each category: number of suppliers, top-supplier share, qualified alternatives, and a lever — qualify a second supplier (single source, no alternative), dual-source (alternative already qualified), or consolidate through a tender (fragmented).

| Category | Spend € | Suppliers | Top share | Lever |
|---|---|---|---|---|
| Polymers – PP | 12.4m | 1 | 100% | Dual-source part of the volume (Nordwerk qualified) |
| Resins | 11.8m | 1 | 100% | Risk: qualify a second supplier |
| Solvents | 5.2m | 2 | 98% | Risk: qualify a second supplier |
| Bulk bags (FIBC) | 2.2m | 2 | 72% | Consolidate through a tender |
| Pallets | 0.34m | 3 | 59% | Consolidate through a tender |

The packaging tender (FIBC + pallets, 7 bids) is made comparable first: MYR and THB, "per 1,000 pc" and "per pc", FCA plus freight and DAP all become one landed € price per unit. A linear program (scipy `linprog`) then picks the award with the lowest cost, meeting demand, capacity, qualification and a 70% maximum share per supplier.

| Scenario | Cost per year € | vs today |
|---|---|---|
| Today (last 12 months at prices paid) | 1,367,861 | — |
| Award: qualified suppliers, max 70% each | 1,250,019 | −117,842 (−8.6%) |
| Same, without the 70% rule | 1,247,826 | the rule costs 2,193 |
| If the cheapest new bidder passes qualification | 1,179,790 | a further −70,229 |

**Negotiation prep agent (Module 7).** The agent drafts; a person decides and sends. Code collects the facts from Modules 3–6 (position price, volume, contract clauses quoted word for word, open overcharges by the same supplier, qualified alternatives). A writer turns them into a negotiation brief and a reply email: a template, or a local LLM through Ollama (llama3.2; free, and no contract data leaves the machine). A check rejects any draft that misses the position price or the contract number, or contains a number that is not in the facts; a rejected LLM draft falls back to the template. Each draft waits in `review/agent_approvals.csv` for the right approver, by money at stake: buyer below €50k a year, category manager up to €250k, procurement director above. On the buyer page the approver clicks Approve or Reject; nothing is sent automatically. Every run is logged with writer, tokens, seconds and check result.

```bash
python -m src.negotiation_agent CL-02     # Selatan: counter at the formula price 5,585 MYR/t; asks for a credit note for €12,315 overcharged
```

Why the LLM only writes: asked "what is a supplier price increase claim?", llama3.2 answered that the buyer asks the supplier for a reduction, which is backwards. The model is useful for wording, not for facts or decisions.

## Validation

| Test | Result |
|---|---|
| Supplier groups vs `answer_key/supplier_mapping_key.csv` | 33/33 |
| Contract and invoice findings vs `answer_key/contract_findings_key.csv` | 70/70 found (recall), 0 flags outside the key (precision) |
| Claim verdicts vs `answer_key/claims_key.csv` | 6/6 |
| Contract Q&A: right clause / fact in answer / correct "not found" | 16/18, 13/15, 2/3 |
| Award optimiser vs brute-force search over all splits (1% steps) | Same optimum (difference < 0.1%) |
| Agent drafts: position price, contract number, no invented numbers | 6/6 template drafts pass; an LLM draft with an invented price is rejected |
| Forecast models vs naive benchmark (rolling backtest, Jan 2024 – Nov 2026) | Best model per index never worse than naive |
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
| 4 | Price-claim defence and price outlook (forecast with backtest) | Done |
| 5 | Contract Q&A (RAG: full-text retrieval, guardrail, citations) | Done; next: hybrid search with pgvector |
| 6 | Supplier base → tender bid normalisation → award optimiser | Done |
| 7 | Negotiation prep agent: drafts, checks, approval tiers, token log | Done (drafting only; no autonomous sending) |

## Data

All companies, people and figures are fictional and generated for this project. No client data is used.
