"""Buyer-facing page for the contract Q&A (Module 5). Buyers type a question in the browser, not in a terminal.

Run:   python -m streamlit run app_contract_qa.py
Opens: http://localhost:8501
"""

import pandas as pd
import streamlit as st

from src.contract_qa import ask, retrieve
from src.load_raw import eng

EXAMPLES = [
    "Can Kinta Logistics add a peak-season surcharge to sea freight?",
    "What must Siam Additives provide to change the AO-1010 price at renewal?",
    "How many days notice to stop the Pacific Resin contract renewing?",
    "What is the penalty for late delivery of PP homopolymer?",
    "What is the warranty period for pump seals?",
]

st.set_page_config(page_title="Kemora contract Q&A", page_icon="📄", layout="centered")
st.title("Contract Q&A")
st.caption("Ask a question about Kemora's 12 supply contracts. Every answer cites its contract and section; "
           "if no clause answers the question, the tool says so instead of guessing.")

# example questions as buttons: a click fills the question box
st.write("**Try an example:**")
for i, ex in enumerate(EXAMPLES):
    if st.button(ex, key=f"ex{i}"):
        st.session_state["q"] = ex

question = st.text_input("Your question", key="q", placeholder="e.g. What are the payment terms for butyl acetate?")

if question:
    result = ask(question)
    if result["contract_no"] == "NOT_FOUND":
        st.warning("**Not found in the contracts.** No clause matches this question well enough "
                   f"(best match covers {result['coverage']:.0%} of the question's words; 60% needed). "
                   "Please check with the category buyer.")
    else:
        st.success(result["answer"])
        st.caption(f"Match: {result['coverage']:.0%} of the question's words found in the cited section.")

    # show the evidence: the 3 sections the search found, so the buyer can check the answer
    hits = retrieve(question)
    if not hits.empty:
        label = ("**Closest sections** (not good enough to answer):" if result["contract_no"] == "NOT_FOUND"
                 else "**Sections the search found** (the answer may only use these):")
        st.write(label)
        for h in hits.itertuples():
            with st.expander(f"{h.contract_no} §{h.section_no} {h.section} · {h.supplier} · match {h.coverage:.0%}"):
                st.write(h.body)

with st.sidebar:
    st.header("Contracts in scope")
    con = pd.read_sql("select contract_no, supplier_name, material_key, valid_to::date as valid_to "
                      "from core.dim_contract order by contract_no", eng)
    st.dataframe(con, hide_index=True, use_container_width=True)
    st.caption("Search: PostgreSQL full-text. Tested on 18 questions: right clause 16/18.")
