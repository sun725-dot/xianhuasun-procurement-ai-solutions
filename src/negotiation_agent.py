"""Module 7: negotiation prep agent for supplier price claims. The agent DRAFTS; a person DECIDES and SENDS.

  1. Sense    (code)   pick up a claim from Module 4 (mart.claim_check)
  2. Decide   (code)   collect the facts: verdict and counter price (Module 4), contract clauses (Module 5),
                       open overcharges by this supplier (Module 3), alternatives and volume (Modules 2 and 6)
  3. Prepare  (writer) negotiation brief + reply email. Writer = template, or a local LLM via Ollama (free,
                       nothing leaves the machine). The LLM only WRITES from the facts; it decides nothing.
  4. Check    (code)   the email must contain the counter price and contract number, and no number that is not
                       in the facts. If an LLM draft fails, the template draft is used instead.
  5. Approve  (person) tier depends on the money at stake; review/agent_approvals.csv waits for Y/N.
  6. Log      (code)   writer, model, tokens, seconds, check result -> output/agent_log.csv

Run for one claim:   python -m src.negotiation_agent CL-02            (uses Ollama if it is running)
                     python -m src.negotiation_agent CL-02 template   (force the template)
Pipeline step 13 drafts all claims with the template, so the pipeline stays fast and repeatable.
"""

import json
import re
import sys
import time
import urllib.request
from datetime import datetime

import pandas as pd

from src.load_raw import eng, PROJECT

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "llama3.2"
OUT_DIR = PROJECT / "output" / "negotiation"
LOG_FILE = PROJECT / "output" / "agent_log.csv"
APPROVALS = PROJECT / "review" / "agent_approvals.csv"
TIERS = [(50_000, "Buyer"), (250_000, "Category manager"), (float("inf"), "Procurement director")]
CLAUSES = {"index": 4, "fixed": 5, "evidence": 3, "renewal": 10}      # which sections to quote


# ---------- 1 + 2: Sense and Decide (code only) ----------
def collect_facts(claim_id):
    c = pd.read_sql(f"select * from mart.claim_check where claim_id = '{claim_id}'", eng).iloc[0]
    k = pd.read_sql(f"select * from core.dim_contract where contract_no = '{c.contract_no}'", eng).iloc[0]
    # contract clauses, quoted word for word (from the Module 5 index)
    if c.verdict == "Needs evidence":
        sections = [CLAUSES["evidence"], CLAUSES["renewal"]]
    elif k.mechanism == "Fixed":
        sections = [CLAUSES["fixed"], CLAUSES["renewal"]]
    else:
        sections = [CLAUSES["index"], CLAUSES["renewal"]]
    cl = pd.read_sql(f"""select section_no, section, body from core.contract_chunks
                         where contract_no = '{c.contract_no}' and section_no in ({','.join(map(str, sections))})
                         order by section_no""", eng)
    # leverage: what this supplier already overcharged (Module 3) and qualified alternatives (Module 6)
    owed = pd.read_sql(f"""select flag_type, count(*) as lines, round(sum(leakage_eur)) as eur
                           from mart.contract_flags where supplier_id = '{k.supplier_id}' and leakage_eur > 0
                           group by 1""", eng)
    cat = pd.read_sql(f"select l3_name from core.dim_material where material_key = '{c.material_key}'", eng).l3_name[0]
    base = pd.read_sql(f"select * from mart.supplier_base where category = '{cat}'", eng)
    unsupported = float(c.unsupported_eur_per_year)
    tier = next(name for limit, name in TIERS if unsupported < limit)
    return {
        "claim_id": claim_id, "supplier": c.supplier, "contract_no": c.contract_no, "material": cat,
        "currency": c.currency, "unit": k.price_per, "current": float(c.current), "claimed": float(c.claimed),
        "claimed_pct": float(c.claimed_pct), "counter": float(c.allowed), "verdict": c.verdict,
        "evidence": c.evidence, "annual_qty": float(c.annual_qty), "unsupported_eur": unsupported,
        "valid_to": pd.Timestamp(k.valid_to).strftime("%d %B %Y"),
        "clauses": [{"ref": f"{c.contract_no} §{r.section_no} {r.section}", "text": r.body} for r in cl.itertuples()],
        "overcharges": [{"type": r.flag_type, "lines": int(r.lines), "eur": int(r.eur)} for r in owed.itertuples()],
        "alternatives": base.qualified_alternatives[0] if len(base) else "-",
        "approver": tier,
    }


def money(x):
    return f"{x:,.0f}" if x >= 100 else f"{x:,.2f}".rstrip("0").rstrip(".")


# ---------- 3: Prepare (template writer) ----------
def template_email(f):
    cur, unit = f["currency"], f["unit"]
    clause = f["clauses"][0]["ref"]
    if f["verdict"] == "Needs evidence":
        ask = (f"Before we can consider any change, please send a cost breakdown showing the raw material, energy "
               f"and labour changes behind the requested {money(f['claimed'])} {cur} per {unit}, as {clause} requires. "
               f"Until then the price stays at {money(f['current'])} {cur} per {unit}.")
    elif f["verdict"] == "Counter at formula":
        ask = (f"Contract {f['contract_no']} ends on {f['valid_to']}. For the renewal we propose "
               f"{money(f['counter'])} {cur} per {unit}, which is what the existing price formula ({clause}) gives "
               f"with the latest index data. The requested {money(f['claimed'])} {cur} is not supported by the market.")
    else:
        ask = (f"We cannot accept the increase to {money(f['claimed'])} {cur} per {unit}. Our check against the contract "
               f"and the market index: {f['evidence']} "
               f"The price therefore remains {money(f['counter'])} {cur} per {unit} ({clause}).")
    owed = ""
    if f["overcharges"]:
        total = sum(o["eur"] for o in f["overcharges"])
        owed = (f"\n\nSeparately, our invoice review found {sum(o['lines'] for o in f['overcharges'])} invoice lines "
                f"charged above the agreed price (EUR {total:,} in total). We will send the details and ask for a credit note.")
    return (f"Subject: Your price request {f['claim_id']} – contract {f['contract_no']}\n\n"
            f"Dear {f['supplier']} team,\n\nThank you for your letter. {ask}{owed}\n\n"
            f"We value the partnership and are happy to discuss this in a call.\n\nKind regards,\n[Buyer name]\nKemora Chemicals")


def brief(f):
    lines = [f"# Negotiation brief {f['claim_id']}: {f['supplier']}", "",
             f"**Verdict:** {f['verdict']}  |  **Approval needed from:** {f['approver']}", "",
             "| Fact | Value |", "|---|---|",
             f"| Contract | {f['contract_no']}, valid to {f['valid_to']} |",
             f"| Current price | {money(f['current'])} {f['currency']} per {f['unit']} |",
             f"| Requested | {money(f['claimed'])} {f['currency']} ({f['claimed_pct']:+.1%}) |",
             f"| Our position | {money(f['counter'])} {f['currency']} per {f['unit']} |",
             f"| Volume, last 12 months | {money(f['annual_qty'])} {f['unit']} |",
             f"| Unsupported increase | EUR {f['unsupported_eur']:,.0f} per year |",
             f"| Qualified alternatives | {f['alternatives']} |", "",
             f"**Why:** {f['evidence']}", "", "**Contract clauses:**"]
    lines += [f"- [{c['ref']}] {c['text']}" for c in f["clauses"]]
    if f["overcharges"]:
        lines += ["", "**Leverage, open overcharges found in Module 3:**"]
        lines += [f"- {o['type']}: {o['lines']} lines, EUR {o['eur']:,}" for o in f["overcharges"]]
    return "\n".join(lines)


# ---------- 3: Prepare (local LLM writer) ----------
def ollama_available():
    try:
        urllib.request.urlopen(OLLAMA_URL.replace("/api/chat", "/api/tags"), timeout=2)
        return True
    except Exception:
        return False


def ollama_email(f):
    facts = {k: f[k] for k in ["claim_id", "supplier", "contract_no", "currency", "unit", "current", "claimed",
                               "counter", "verdict", "evidence", "valid_to", "clauses", "overcharges"]}
    prompt = ("You write emails for a procurement buyer at Kemora Chemicals. The SUPPLIER asked the BUYER for a higher "
              "price. Write the buyer's reply (under 150 words) using ONLY the facts below. State our position price "
              "('counter') exactly, cite the contract clause in square brackets like [C-101 §4 Price adjustment], and "
              "do not add any number that is not in the facts. Start with 'Subject:'.\n\nFACTS:\n"
              + json.dumps(facts, indent=1))
    body = json.dumps({"model": OLLAMA_MODEL, "stream": False, "options": {"temperature": 0.2},
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=180).read())
    return r["message"]["content"].strip(), r.get("prompt_eval_count", 0), r.get("eval_count", 0)


# ---------- 4: Check (code) ----------
def numbers(text):
    return {n.replace(",", "").rstrip(".").lstrip("0") or "0" for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def check(email, f):
    allowed = numbers(json.dumps(f) + brief(f) + template_email(f))
    problems = []
    if money(f["counter"]).replace(",", "") not in numbers(email):
        problems.append("position price missing")
    if f["contract_no"] not in email:
        problems.append("contract number missing")
    invented = numbers(email) - allowed
    if invented:
        problems.append("numbers not in the facts: " + ", ".join(sorted(invented)))
    return problems


# ---------- 5 + 6: Approve and Log ----------
def queue_for_approval(f, writer):
    APPROVALS.parent.mkdir(exist_ok=True)
    q = pd.read_csv(APPROVALS, dtype=str, keep_default_na=False) if APPROVALS.exists() else pd.DataFrame(
        columns=["claim_id", "supplier", "approver", "draft", "writer", "decision"])
    old = q.loc[q.claim_id == f["claim_id"], "decision"]
    keep = old.iloc[0] if len(old) else ""                                         # never overwrite a decision
    q = q[q.claim_id != f["claim_id"]]
    row = {"claim_id": f["claim_id"], "supplier": f["supplier"], "approver": f["approver"],
           "draft": f"output/negotiation/{f['claim_id']}_email.md", "writer": writer, "decision": keep}
    pd.concat([q, pd.DataFrame([row])]).sort_values("claim_id").to_csv(APPROVALS, index=False)
    return keep


def set_decision(claim_id, decision):
    """Step 5 from the buyer page: record Y (approve) or N (reject). The agent itself never sets this."""
    q = pd.read_csv(APPROVALS, dtype=str, keep_default_na=False)
    q.loc[q.claim_id == claim_id, "decision"] = decision
    q.to_csv(APPROVALS, index=False)
    log({"run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "claim_id": claim_id, "writer": "-",
         "tokens_in": 0, "tokens_out": 0, "seconds": 0, "check": "-", "note": "decision set on buyer page",
         "status": {"Y": "approved", "N": "rejected"}[decision]})


def get_decision(claim_id):
    if not APPROVALS.exists():
        return ""
    q = pd.read_csv(APPROVALS, dtype=str, keep_default_na=False)
    d = q.loc[q.claim_id == claim_id, "decision"]
    return d.iloc[0].upper() if len(d) else ""


def log(entry):
    df = pd.DataFrame([entry])
    df.to_csv(LOG_FILE, mode="a", header=not LOG_FILE.exists(), index=False)


def run(claim_id, writer="auto", quiet=False):
    f = collect_facts(claim_id)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{claim_id}_brief.md").write_text(brief(f))

    use_llm = writer == "ollama" or (writer == "auto" and ollama_available())
    start, t_in, t_out, used, note = time.time(), 0, 0, "template", ""
    email = template_email(f)
    if use_llm:
        draft, t_in, t_out = ollama_email(f)
        problems = check(draft, f)
        if problems:                                                               # LLM draft rejected
            note = "LLM draft rejected: " + "; ".join(problems)
            (OUT_DIR / f"{claim_id}_email_llm_rejected.md").write_text(draft)
        else:
            email, used = draft, f"ollama {OLLAMA_MODEL}"
    problems = check(email, f)
    (OUT_DIR / f"{claim_id}_email.md").write_text(email)
    decision = queue_for_approval(f, used)
    status = {"Y": "approved by " + f["approver"] + ": ready for the buyer to send",
              "N": "rejected by " + f["approver"]}.get(decision.upper(), "waiting for approval: " + f["approver"])
    log({"run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "claim_id": claim_id, "writer": used,
         "tokens_in": t_in, "tokens_out": t_out, "seconds": round(time.time() - start, 1),
         "check": "pass" if not problems else "; ".join(problems), "note": note, "status": status})
    if not quiet:
        print(brief(f), "\n\n---- DRAFT EMAIL (" + used + ") ----\n" + email)
        if note:
            print("\n" + note + " -> template draft used; LLM draft saved for review")
        print(f"\nCheck: {'pass' if not problems else problems} | tokens {t_in} in, {t_out} out | {status}")
    return f, used, problems, status


def main():
    """Pipeline step: draft all claims with the template (fast, repeatable)."""
    claims = pd.read_sql("select claim_id from mart.claim_check order by claim_id", eng).claim_id
    rows = []
    for cid in claims:
        f, used, problems, status = run(cid, writer="template", quiet=True)
        rows.append({"claim": cid, "supplier": f["supplier"], "verdict": f["verdict"],
                     "EUR/yr": f"{f['unsupported_eur']:,.0f}", "approver": f["approver"],
                     "check": "pass" if not problems else "FAIL", "status": status.split(":")[0]})
    print(pd.DataFrame(rows).to_string(index=False))
    print(f"   drafts in output/negotiation/; decisions in {APPROVALS.relative_to(PROJECT)}; nothing is sent automatically")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(sys.argv[1], writer=sys.argv[2] if len(sys.argv) > 2 else "auto")
    else:
        main()
