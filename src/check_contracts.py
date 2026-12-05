"""Module 3: summarise contract and invoice findings, check them against the answer key, export."""

from pathlib import Path
import pandas as pd

from src.load_raw import eng, PROJECT

KEY_FILE = PROJECT / "answer_key" / "contract_findings_key.csv"   # planted findings (synthetic data only)
OUT_FILE = PROJECT / "output" / "contract_findings.csv"


def load_findings():
    """All flags in one table: contract checks, process checks, anomalies."""
    return pd.read_sql("""
        select check_group, flag_type, source_system, plant, doc_no, po_ref, doc_date,
               supplier_id, material_key, contract_no,
               leakage_eur, outside_process_eur, null::numeric as amount_at_risk_eur, evidence
        from mart.contract_flags
        union all
        select check_group, flag_type, source_system, plant, doc_no, po_ref, doc_date,
               supplier_id, material_key, null,
               null, null, amount_at_risk_eur, evidence
        from mart.invoice_anomalies
    """, eng)


def summary(f):
    """One line per finding type: how many invoice lines, POs and how much money."""
    s = (f.groupby(["check_group", "flag_type"])
           .agg(lines=("doc_no", "size"),
                pos=("po_ref", "nunique"),
                leakage_eur=("leakage_eur", "sum"),
                outside_process_eur=("outside_process_eur", "sum"),
                at_risk_eur=("amount_at_risk_eur", "sum"))
           .round(0).astype(int).reset_index())
    print(s.to_string(index=False))
    print(f"   Price leakage (money paid above contract): EUR {s.leakage_eur.sum():,}")


def check_answer_key(f):
    """Did we find every planted issue (recall), and nothing else (precision)?"""
    key = pd.read_csv(KEY_FILE, dtype=str)
    f = f.assign(ref=f.po_ref.fillna(f.doc_no))
    # a planted issue counts as found if its PO or invoice number carries the expected flag
    found = key.apply(lambda r: ((f.flag_type == r.expected_flag) &
                                 ((f.ref == r.ref) | (f.doc_no == r.ref))).any(), axis=1)
    extra = f[~(f.ref.isin(key.ref) | f.doc_no.isin(key.ref))]
    print(f"   Answer key: {found.sum()}/{len(key)} planted issues found, {len(extra)} flags not in the key")
    if (~found).any():
        print("   Missed:"); print(key[~found].to_string(index=False))
    if len(extra):
        print("   Not in key:"); print(extra[["flag_type", "doc_no", "evidence"]].to_string(index=False))


def main():
    f = load_findings()
    summary(f)
    if KEY_FILE.exists():
        check_answer_key(f)
    OUT_FILE.parent.mkdir(exist_ok=True)
    f.sort_values(["check_group", "flag_type", "doc_date"]).to_csv(OUT_FILE, index=False)
    print("   saved", OUT_FILE.relative_to(PROJECT))


if __name__ == "__main__":
    main()
