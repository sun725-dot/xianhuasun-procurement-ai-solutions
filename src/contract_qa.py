"""Module 5: contract Q&A (RAG = retrieve the right clause, then answer only from it, with a citation).

  1. Chunk: split each contract into its numbered sections; put the contract header in front of every chunk,
     so a chunk about "notice" still knows it belongs to Selatan's PP contract.
  2. Index: PostgreSQL full-text search (no extra software). Words are reduced to stems: "renews" -> "renew".
  3. Retrieve: rank chunks by how well they match the question's words; keep the top 3.
  4. Guardrail: if the best chunk covers less than 60% of the question's words, answer "Not found in the contracts".
  5. Answer: with an ANTHROPIC_API_KEY, Claude writes the answer from the 3 chunks only; without a key,
     the best sentence of the best chunk is returned. Either way, the answer carries contract + section.
  6. Evaluate: 18 questions with known answers (3 have no answer in any contract).

Ask a question yourself:  python -m src.contract_qa "Can Kinta add a fuel surcharge?"
"""

import os
import re
import sys

import pandas as pd
from sqlalchemy import text

from src.load_raw import eng, PROJECT

DOCS = PROJECT / "data" / "contracts" / "docs"
KEY_FILE = PROJECT / "answer_key" / "rag_questions.csv"
OUT_FILE = PROJECT / "output" / "rag_evaluation.csv"
MIN_COVERAGE = 0.6                 # guardrail: share of question words the best chunk must contain
MODEL = "claude-haiku-5-5"         # small model: the hard work (finding the clause) is done by search


def build_index():
    """Contracts -> one row per section, with a full-text search column and index."""
    rows = []
    for f in sorted(DOCS.glob("*.md")):
        doc = f.read_text()
        contract = f.stem
        header = doc.split("\n## ")[0]
        supplier = re.search(r'and (.+?)(?: \(supplier number| \("the supplier)', header).group(1)
        product = re.search(r"## 2\. Product\n(.+?),", doc).group(1)
        for part in doc.split("\n## ")[1:]:
            title, body = part.split("\n", 1)
            no, name = title.split(". ", 1)
            rows.append({"contract_no": contract, "section_no": int(no), "section": name,
                         "supplier": supplier, "product": product, "body": body.strip(),
                         # what the search sees: contract context + section title + text
                         "context": f"{contract} {supplier} {product}"})
    chunks = pd.DataFrame(rows)
    chunks.to_sql("contract_chunks", eng, schema="core", if_exists="replace", index=False)
    with eng.begin() as c:
        # weights: section title counts most (A), clause text next (B), contract context least (C)
        c.exec_driver_sql("""alter table core.contract_chunks add column tsv tsvector generated always as (
                                 setweight(to_tsvector('english', section), 'A') ||
                                 setweight(to_tsvector('english', body), 'B') ||
                                 setweight(to_tsvector('english', context), 'C')) stored""")
        c.exec_driver_sql("create index on core.contract_chunks using gin (tsv)")
    return len(chunks)


def retrieve(question, k=3):
    """Top-k chunks by full-text rank, using OR between the question's words."""
    sql = text("""
        with q as (select to_tsquery('english',
                     replace(plainto_tsquery('english', :q)::text, '&', '|')) as query,
                   array(select lexeme from unnest(to_tsvector('english', :q))) as words)
        select c.contract_no, c.section_no, c.section, c.supplier, c.body,
               ts_rank(c.tsv, q.query, 1)                  as score,     -- 1 = do not favour long sections
               (select count(*) from unnest(q.words) w
                 where w = any(array(select lexeme from unnest(c.tsv))))::float
                 / greatest(cardinality(q.words), 1)                            as coverage
        from core.contract_chunks c, q
        where c.tsv @@ q.query
        order by score desc, coverage desc
        limit :k""")
    with eng.connect() as c:
        return pd.read_sql(sql, c, params={"q": question, "k": k})


def best_sentence(question, body):
    """Extractive answer: the sentence sharing the most words with the question."""
    qw = set(re.findall(r"[a-z0-9%]+", question.lower()))
    sentences = re.split(r"(?<=[.])\s+", body)
    return max(sentences, key=lambda s: len(qw & set(re.findall(r"[a-z0-9%]+", s.lower()))))


def llm_answer(question, hits):
    """Answer with Claude from the retrieved clauses only. Returns answer text and token use."""
    import anthropic
    sources = "\n\n".join(f"[{h.contract_no} §{h.section_no}] {h.body}" for h in hits.itertuples())
    msg = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=200,
        system=("Answer the buyer's question using ONLY the contract clauses given. "
                "Quote the key words and cite like [C-101 §10]. If the clauses do not answer it, "
                "reply exactly: Not found in the contracts."),
        messages=[{"role": "user", "content": f"Clauses:\n{sources}\n\nQuestion: {question}"}])
    return msg.content[0].text.strip(), msg.usage.input_tokens, msg.usage.output_tokens


def ask(question, use_llm=None):
    key = os.getenv("ANTHROPIC_API_KEY", "")
    use_llm = (key.startswith("sk-ant-") and "..." not in key) if use_llm is None else use_llm   # a real key only
    hits = retrieve(question)
    if hits.empty or hits.coverage.iloc[0] < MIN_COVERAGE:
        return {"answer": "Not found in the contracts.", "contract_no": "NOT_FOUND", "section_no": None,
                "coverage": 0 if hits.empty else hits.coverage.iloc[0], "tokens_in": 0, "tokens_out": 0}
    top = hits.iloc[0]
    if use_llm:
        try:
            answer, t_in, t_out = llm_answer(question, hits)
        except Exception as e:                       # no package, bad key, no internet: fall back, never crash
            print(f"   LLM not used ({type(e).__name__}); extractive answer instead")
            answer, t_in, t_out = best_sentence(question, top.body), 0, 0
    else:
        answer, t_in, t_out = best_sentence(question, top.body), 0, 0
    return {"answer": f"{answer} [{top.contract_no} §{top.section_no} {top.section}]",
            "contract_no": top.contract_no, "section_no": int(top.section_no),
            "coverage": round(top.coverage, 2), "tokens_in": t_in, "tokens_out": t_out,
            "top3": " | ".join(f"{h.contract_no} §{h.section_no}" for h in hits.itertuples())}


def evaluate():
    key = pd.read_csv(KEY_FILE, dtype=str, keep_default_na=False)
    rows = []
    for q in key.itertuples():
        r = ask(q.question, use_llm=False)          # the pipeline test is always extractive, so it is repeatable
        sections = q.expected_section.split("|") if q.expected_section else [""]
        texts = q.expected_text.split("|") if q.expected_text else []
        if q.expected_contract == "NOT_FOUND":
            right_clause = r["contract_no"] == "NOT_FOUND"
            right_text = right_clause
        else:
            right_clause = r["contract_no"] == q.expected_contract and str(r["section_no"]) in sections
            right_text = any(t.lower() in r["answer"].lower() for t in texts)
        rows.append({"question": q.question, "expected": f"{q.expected_contract} §{q.expected_section}",
                     "got": f"{r['contract_no']} §{r['section_no']}", "coverage": r["coverage"],
                     "right_clause": right_clause, "answer_has_fact": right_text, "answer": r["answer"],
                     "tokens_in": r["tokens_in"], "tokens_out": r["tokens_out"]})
    ev = pd.DataFrame(rows)
    OUT_FILE.parent.mkdir(exist_ok=True)
    ev.to_csv(OUT_FILE, index=False)
    ans = ev[~ev.expected.str.startswith("NOT_FOUND")]
    nf = ev[ev.expected.str.startswith("NOT_FOUND")]
    print(f"   {len(ev)} test questions: right clause {ev.right_clause.sum()}/{len(ev)}; "
          f"answer contains the fact {ans.answer_has_fact.sum()}/{len(ans)}; "
          f"'not found' when nothing to find {nf.right_clause.sum()}/{len(nf)}")
    if not ev.right_clause.all():
        print(ev.loc[~ev.right_clause, ["question", "expected", "got", "coverage"]].to_string(index=False))
    mode = "extractive (retrieval only; LLM answers are optional and not part of this test)"
    print(f"   Answer mode: {mode}; tokens used: {ev.tokens_in.sum():,} in, {ev.tokens_out.sum():,} out")
    print("   saved", OUT_FILE.relative_to(PROJECT))


def main():
    n = build_index()
    print(f"   indexed {n} contract sections from {len(list(DOCS.glob('*.md')))} contracts")
    evaluate()


if __name__ == "__main__":
    if len(sys.argv) > 1:                                  # ask one question from the terminal
        r = ask(" ".join(sys.argv[1:]))
        print(r["answer"])
        print(f"(match coverage {r['coverage']:.0%}; top 3: {r.get('top3', '-')})")
    else:
        main()
