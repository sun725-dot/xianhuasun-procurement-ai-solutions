# Module 7 – Negotiation prep agent (drafts only; a person approves and sends)

## Files in this package
| File | Where it goes | What it does |
|---|---|---|
| src/negotiation_agent.py | new | Sense → Decide → Prepare → Check → Approve → Log |
| run_pipeline.py | replaces old | Adds step 13/13 (template drafts for all 6 claims) |
| README.md | replaces old | Module 7 added |

Install after Modules 4, 5 and 6.

## Run
    python run_pipeline.py                              # step 13/13: 6 drafts, all "waiting for approval"
    python -m src.negotiation_agent CL-02               # one claim; uses Ollama if the llama icon is running
    python -m src.negotiation_agent CL-02 template      # force the template writer

## What you get
- output/negotiation/CL-02_brief.md     facts, clauses quoted word for word, leverage, approver
- output/negotiation/CL-02_email.md     the reply draft that passed the check
- output/negotiation/CL-02_email_llm_rejected.md   only if the LLM draft failed the check
- review/agent_approvals.csv            type Y or N in "decision"; rerun to see the status change
- output/agent_log.csv                  writer, tokens, seconds, check result, status per run

## Approval tiers (money at stake per year)
| Unsupported increase | Approver |
|---|---|
| below EUR 50,000 | Buyer |
| EUR 50,000 – 250,000 | Category manager |
| above EUR 250,000 | Procurement director |

## Tested on my side
- Template writer: all 6 claims, check pass, pipeline identical on two runs.
- LLM path with a stand-in server: a correct draft passes; a draft with an invented price (5,700) is rejected and the template is used.
- Not tested on my side: the real llama3.2 model (you run it first).
