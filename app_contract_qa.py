"""Buyer page with two tabs, so buyers work in the browser, not in a terminal.

  Tab 1  Contract Q&A       (Module 5)  ask a question, get an answer that cites contract and section
  Tab 2  Negotiation agent  (Module 7)  pick a price claim -> agent drafts brief + reply -> a person approves

Run:   python -m streamlit run app_contract_qa.py
Opens: http://localhost:8501
"""

import pandas as pd
import streamlit as st

from src.contract_qa import ask, retrieve
from src.load_raw import eng
from src import negotiation_agent as agent

EXAMPLES = [
    "Can Kinta Logistics add a peak-season surcharge to sea freight?",
    "What must Siam Additives provide to change the AO-1010 price at renewal?",
    "How many days notice to stop the Pacific Resin contract renewing?",
    "What is the penalty for late delivery of PP homopolymer?",
    "What is the warranty period for pump seals?",
]

st.set_page_config(page_title="Kemora buyer tools", page_icon="📄", layout="wide")
st.title("Kemora buyer tools")
tab_qa, tab_agent = st.tabs(["📄 Contract Q&A", "🤝 Negotiation agent"])


# ---------------- Tab 1: Contract Q&A (Module 5) ----------------
with tab_qa:
    st.caption("Ask a question about Kemora's 12 supply contracts. Every answer cites its contract and section; "
               "if no clause answers the question, the tool says so instead of guessing.")
    st.write("**Try an example:**")
    for i, ex in enumerate(EXAMPLES):
        if st.button(ex, key=f"ex{i}"):
            st.session_state["q"] = ex

    question = st.text_input("Your question", key="q",
                             placeholder="e.g. What are the payment terms for butyl acetate?")
    if question:
        result = ask(question)
        if result["contract_no"] == "NOT_FOUND":
            st.warning("**Not found in the contracts.** No clause matches this question well enough "
                       f"(best match covers {result['coverage']:.0%} of the question's words; 60% needed). "
                       "Please check with the category buyer.")
        else:
            st.success(result["answer"])
            st.caption(f"Match: {result['coverage']:.0%} of the question's words found in the cited section.")
        hits = retrieve(question)
        if not hits.empty:
            label = ("**Closest sections** (not good enough to answer):" if result["contract_no"] == "NOT_FOUND"
                     else "**Sections the search found** (the answer may only use these):")
            st.write(label)
            for h in hits.itertuples():
                with st.expander(f"{h.contract_no} §{h.section_no} {h.section} · {h.supplier} · match {h.coverage:.0%}"):
                    st.write(h.body)

    with st.expander("Contracts in scope"):
        con = pd.read_sql("select contract_no, supplier_name, material_key, valid_to::date as valid_to "
                          "from core.dim_contract order by contract_no", eng)
        st.dataframe(con, hide_index=True)
        st.caption("Search: PostgreSQL full-text. Tested on 18 questions: right clause 16/18.")


# ---------------- Tab 2: Negotiation agent (Module 7) ----------------
with tab_agent:
    st.caption("Sense → Decide → Prepare → Check → Approve → Log. The agent drafts; a person decides. "
               "Nothing is sent automatically.")

    claims = pd.read_sql("""select claim_id, supplier, contract_no, verdict,
                                   round(unsupported_eur_per_year) as eur_per_year
                            from mart.claim_check order by claim_id""", eng)
    claims["approval"] = [{"Y": "approved", "N": "rejected"}.get(agent.get_decision(c), "waiting")
                          for c in claims.claim_id]
    st.write("**1. Sense: open price claims from suppliers** (verdicts from Module 4)")
    claims["eur_per_year"] = claims.eur_per_year.map(lambda x: f"{x:,.0f}")
    st.dataframe(claims.rename(columns={"eur_per_year": "unsupported EUR / year"}),
                 hide_index=True)

    left, right = st.columns([2, 1])
    claim_id = left.selectbox("Pick a claim", claims.claim_id,
                              format_func=lambda c: f"{c} · {claims.set_index('claim_id').supplier[c]}")
    llm_on = agent.ollama_available()
    writer = right.radio("Writer", ["template", "ollama"],
                         format_func=lambda w: "Template" if w == "template" else "Local LLM (Llama 3.2)",
                         index=1 if llm_on else 0, horizontal=True, disabled=not llm_on)
    if not llm_on:
        right.caption("Ollama is not running, so the template writer is used.")

    if st.button("▶ Run agent", type="primary"):
        with st.spinner("Collecting facts and drafting…"):
            try:
                f, used, problems, status = agent.run(claim_id, writer=writer, quiet=True)
            except Exception as e:                                        # e.g. Ollama stopped mid-run
                st.warning(f"Local LLM failed ({e}); using the template writer.")
                f, used, problems, status = agent.run(claim_id, writer="template", quiet=True)
        st.session_state["agent"] = {"claim_id": claim_id, "facts": f, "writer": used, "problems": problems}

    res = st.session_state.get("agent")
    if res and res["claim_id"] == claim_id:
        f = res["facts"]
        brief_md = agent.brief(f)
        email = (agent.OUT_DIR / f"{claim_id}_email.md").read_text()
        rejected = agent.OUT_DIR / f"{claim_id}_email_llm_rejected.md"

        st.write("**2. Decide: the facts the agent collected**")
        a, b, c, d = st.columns(4)
        a.metric("Verdict", f["verdict"])
        b.metric("Requested", f"{agent.money(f['claimed'])} {f['currency']}", f"{f['claimed_pct']:+.1%}",
                 delta_color="inverse")
        c.metric("Our position", f"{agent.money(f['counter'])} {f['currency']}")
        d.metric("Unsupported / year", f"EUR {f['unsupported_eur']:,.0f}")

        col1, col2 = st.columns(2)
        with col1:
            st.write("**3. Prepare: negotiation brief**")
            with st.container(border=True):
                st.markdown(brief_md.replace("# ", "#### ", 1))
        with col2:
            st.write(f"**3. Prepare: reply draft** (writer: {res['writer']})")
            st.text_area("Draft email", email, height=330, label_visibility="collapsed")
            if res["writer"] == "template" and writer == "ollama" and rejected.exists():
                st.info("The LLM draft failed the check, so the template draft is shown. "
                        "The rejected draft is saved for review.")

        st.write("**4. Check**")
        if res["problems"]:
            st.error("Check failed: " + "; ".join(res["problems"]))
        else:
            st.success("Pass: the draft states our position price and contract number, "
                       "and contains no number that is not in the facts.")

        st.write(f"**5. Approve** — needed from: **{f['approver']}** (tier by money at stake)")
        decision = agent.get_decision(claim_id)
        if decision == "Y":
            st.success(f"Approved by {f['approver']}: ready for the buyer to send.")
        elif decision == "N":
            st.error(f"Rejected by {f['approver']}: the buyer revises the draft.")
        else:
            st.info(f"Waiting for {f['approver']}.")
        x, y, _ = st.columns([1, 1, 4])
        if x.button("✅ Approve", disabled=decision == "Y" or bool(res["problems"])):
            agent.set_decision(claim_id, "Y")
            st.rerun()
        if y.button("❌ Reject", disabled=decision == "N"):
            agent.set_decision(claim_id, "N")
            st.rerun()

        st.write("**6. Log** (output/agent_log.csv, latest 5 entries for this claim)")
        log = pd.read_csv(agent.LOG_FILE)
        st.dataframe(log[log.claim_id == claim_id].tail(5), hide_index=True)
