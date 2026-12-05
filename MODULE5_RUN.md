# Module 5 – Contract Q&A (RAG)

## Files in this package
| File | Where it goes | What it does |
|---|---|---|
| data/contracts/docs/C-101.md … C-112.md | new | The 12 contract texts (as extracted from the signed PDFs) |
| src/contract_qa.py | new | Chunk → index (PostgreSQL full-text search) → retrieve → guardrail → answer with citation → evaluate |
| answer_key/rag_questions.csv | new | 18 test questions with the right contract, section and fact (3 have no answer) |
| run_pipeline.py | replaces old | Adds step 10/10 |
| README.md | replaces old | Module 5 added |

## Run
    python run_pipeline.py

Expected (step 10/10): right clause 16/18; answer contains the fact 13/15; 'not found' 2/3.

## Ask your own question
    python -m src.contract_qa "How many days notice to stop the Pacific Resin contract renewing?"

## Optional: let Claude write the answers
Without a key the answer is the best matching sentence (extractive). With a key, Claude Haiku answers from the 3 retrieved clauses only:
    python -m pip install anthropic
    add a line to .env:  ANTHROPIC_API_KEY=sk-ant-...

## The two failures, and what they teach
| Question | What happened | Why | Fix in production |
|---|---|---|---|
| When does the Pacific Resin contract end? | Found §11 Termination instead of §10 Validity | Keyword search knows "end", not that "valid to" means the same | Hybrid search: add embeddings (pgvector) for meaning |
| What is the price of ethyl acetate? | Answered with the butyl acetate contract | "acetate" matched; the guardrail only counts words | Check that the product or supplier named in the question exists in the clause |
