"""Module 2: map 33 raw supplier records to real suppliers.

Order of methods (simplest first):
  1. Rule: same tax number           -> same legal entity        (certain)
  2. Rule: same clean name           -> same group               (unless the tax numbers differ)
  3. Fuzzy matching on clean names   -> score 88+ merges automatically, 65-87 goes to review
  4. A person reviews the uncertain pairs in review/supplier_review.csv (Y / N)
  5. Display name: contract register name, else the main SAP name, else the LLM (fallback only)
Writes core.supplier_map and core.dim_supplier, then checks the result against the answer key.
"""

import os
import re
from itertools import combinations
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

from src.load_raw import eng, PROJECT

REVIEW_FILE = PROJECT / "review" / "supplier_review.csv"
KEY_FILE = PROJECT / "answer_key" / "supplier_mapping_key.csv"
AUTO, REVIEW = 88, 65                       # fuzzy thresholds


# ---------- groups: "union-find" keeps track of which records belong together ----------
class Groups:
    def __init__(self, n):
        self.parent = list(range(n))
    def find(self, i):                       # the group a record belongs to
        while self.parent[i] != i:
            i = self.parent[i]
        return i
    def join(self, i, j):                    # put two records (and their groups) together
        self.parent[self.find(i)] = self.find(j)
    def same(self, i, j):
        return self.find(i) == self.find(j)


def tax_conflict(a, b):
    """Both records have a tax number and they differ -> different legal entities."""
    return bool(a.tax_no) and bool(b.tax_no) and a.tax_no != b.tax_no


def is_latin(text):
    return bool(re.search(r"[A-Za-z]", text or ""))


def llm_english_name(name):
    """Fallback only: ask Claude for the English name of a non-Latin company name."""
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model="claude-haiku-5-5", max_tokens=50,
        messages=[{"role": "user", "content":
                   f"Give the English company name for: {name}\nAnswer with the name only."}])
    return msg.content[0].text.strip()


def main():
    rec = pd.read_sql("select * from stg.vendor_records order by eur desc", eng)
    rec["vendor_id"] = rec["vendor_id"].fillna("")
    rec["tax_no"] = rec["tax_no"].fillna("")
    g = Groups(len(rec))
    method = {i: "single" for i in rec.index}           # how each record got linked
    candidates = []                                       # pairs for a person to review

    # 1. same tax number -> same legal entity
    for i, j in combinations(rec.index, 2):
        a, b = rec.loc[i], rec.loc[j]
        if a.tax_no and a.tax_no == b.tax_no:
            g.join(i, j); method[i] = method[j] = "rule: tax number"

    # 2. same clean name -> same group, unless the tax numbers say "different entities"
    for i, j in combinations(rec.index, 2):
        a, b = rec.loc[i], rec.loc[j]
        if a.name_clean == b.name_clean and not g.same(i, j):
            if tax_conflict(a, b):
                candidates.append((i, j, 100, "same clean name, different tax numbers: same group?"))
            else:
                g.join(i, j)
                for k in (i, j):
                    if method[k] == "single": method[k] = "rule: clean name"

    # 3. fuzzy matching on the clean names
    for i, j in combinations(rec.index, 2):
        if g.same(i, j):
            continue
        a, b = rec.loc[i], rec.loc[j]
        score = fuzz.WRatio(a.name_clean, b.name_clean)
        if score >= AUTO and not tax_conflict(a, b):
            g.join(i, j)
            for k in (i, j):
                if method[k] == "single": method[k] = f"fuzzy ({score:.0f})"
        elif score >= REVIEW or (score >= AUTO and tax_conflict(a, b)):
            if tax_conflict(a, b) and score >= AUTO:
                reason = "similar names, different tax numbers: branch or subsidiary?"
            elif tax_conflict(a, b):
                reason = "medium similarity, different tax numbers: probably different"
            else:
                reason = "medium similarity: same company?"
            candidates.append((i, j, score, reason))

    # 4. human review: one line per pair of groups that are still separate
    rows, seen = [], set()
    for i, j, score, reason in sorted(candidates, key=lambda c: -c[2]):
        gi, gj = sorted((g.find(i), g.find(j)))
        if gi == gj or (gi, gj) in seen:
            continue
        seen.add((gi, gj))
        a, b = rec.loc[i], rec.loc[j]
        rows.append({"pair": f"{a.source_system}|{a.vendor_name_raw} <> {b.source_system}|{b.vendor_name_raw}",
                     "name_a": a.vendor_name_raw, "system_a": a.source_system, "tax_a": a.tax_no,
                     "name_b": b.vendor_name_raw, "system_b": b.source_system, "tax_b": b.tax_no,
                     "score": round(score), "reason": reason, "decision": "",
                     "_i": i, "_j": j})
    review = pd.DataFrame(rows)

    # keep decisions already typed in an earlier run
    if REVIEW_FILE.exists():
        old = pd.read_csv(REVIEW_FILE, dtype=str, keep_default_na=False)[["pair", "decision"]]
        review = review.drop(columns="decision").merge(old, on="pair", how="left")
        review["decision"] = review["decision"].fillna("")
    REVIEW_FILE.parent.mkdir(exist_ok=True)
    review.drop(columns=["_i", "_j"]).to_csv(REVIEW_FILE, index=False)

    open_rows = review[~review["decision"].str.upper().isin(["Y", "N"])]
    if len(open_rows):
        print(f"   {len(open_rows)} pairs need a decision. Open {REVIEW_FILE.relative_to(PROJECT)},")
        print("   type Y (same supplier) or N (different) in the 'decision' column, save, run again.")
        raise SystemExit("Supplier review not finished")

    for _, r in review[review["decision"].str.upper() == "Y"].iterrows():
        g.join(r["_i"], r["_j"])
        for k in (r["_i"], r["_j"]):
            if method[k] == "single": method[k] = "review: confirmed by buyer"

    # 5. one display name per group
    register = pd.read_sql('select "Vendor No" as vendor_id, "Supplier" as name '
                           'from raw.contracts_contract_register', eng)
    reg_name = dict(zip(register.vendor_id, register.name))
    rec["group"] = [g.find(i) for i in rec.index]

    names = {}
    for grp, part in rec.groupby("group"):
        from_register = [reg_name[v] for v in part.vendor_id if v in reg_name]
        latin_sap = part[(part.source_system != "ERP_PEN") & part.vendor_name_raw.map(is_latin)]
        latin_any = part[part.vendor_name_raw.map(is_latin)]
        if from_register:
            names[grp] = from_register[0]
        elif len(latin_sap):
            names[grp] = latin_sap.sort_values("eur").iloc[-1].name_clean.title()
        elif len(latin_any):
            names[grp] = latin_any.sort_values("eur").iloc[-1].name_clean.title()
        else:
            names[grp] = llm_english_name(part.iloc[0].vendor_name_raw) or part.iloc[0].vendor_name_raw

    # supplier IDs by spend: S001 = biggest supplier
    spend = rec.groupby("group")["eur"].sum().sort_values(ascending=False)
    sid = {grp: f"S{n:03d}" for n, grp in enumerate(spend.index, start=1)}

    supplier_map = pd.DataFrame({
        "source_system": rec.source_system, "vendor_id": rec.vendor_id,
        "vendor_name_raw": rec.vendor_name_raw, "tax_no": rec.tax_no,
        "supplier_id": rec.group.map(sid), "supplier_name": rec.group.map(names),
        "match_method": rec.index.map(method)})
    supplier_map.to_sql("supplier_map", eng, schema="core", if_exists="replace", index=False)

    dim = (supplier_map.groupby(["supplier_id", "supplier_name"])
           .agg(records=("vendor_name_raw", "size"),
                raw_names=("vendor_name_raw", lambda s: " | ".join(s)))
           .reset_index())
    dim.to_sql("dim_supplier", eng, schema="core", if_exists="replace", index=False)

    print(f"   {len(rec)} records -> {dim.shape[0]} suppliers")
    counts = supplier_map.match_method.str.split(" \\(").str[0].value_counts()
    for how, n in counts.items():
        print(f"   {n:>3} records linked by {how}")

    # 6. check against the answer key: is each record grouped with exactly the right records?
    if KEY_FILE.exists():
        key = pd.read_csv(KEY_FILE, dtype=str, keep_default_na=False)
        m = supplier_map.merge(key[["source_system", "raw_name", "supplier_id"]].rename(
            columns={"raw_name": "vendor_name_raw", "supplier_id": "key_id"}),
            on=["source_system", "vendor_name_raw"], how="left")
        mine = m.groupby("supplier_id").vendor_name_raw.apply(frozenset)
        theirs = m.groupby("key_id").vendor_name_raw.apply(frozenset)
        ok = m.apply(lambda r: mine[r.supplier_id] == theirs[r.key_id], axis=1)
        print(f"   Answer key: {ok.sum()} of {len(m)} records grouped correctly ({ok.mean():.0%})")
        if not ok.all():
            print(m.loc[~ok, ["source_system", "vendor_name_raw", "supplier_name"]].to_string(index=False))


if __name__ == "__main__":
    main()
