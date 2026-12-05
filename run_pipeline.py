"""Kemora pipeline: load raw, staging + data quality, supplier matching, core model, spend cube, contract checks, price outlook, claim defence, contract Q&A, supplier base, award optimiser, negotiation prep agent."""

from pathlib import Path
import pandas as pd

from src.load_raw import main as load_raw, eng
from src.match_suppliers import main as match_suppliers
from src.check_contracts import main as check_contracts
from src.price_outlook import main as price_outlook
from src.check_claims import main as check_claims
from src.contract_qa import main as contract_qa
from src.supplier_base import main as supplier_base
from src.award_optimiser import main as award_optimiser
from src.negotiation_agent import main as negotiation_agent

PROJECT = Path(__file__).resolve().parent
SQL_DIR = PROJECT / "sql"


def reset_views():
    """Drop all views (they hold no data), so raw tables can be replaced."""
    with eng.begin() as c:
        c.exec_driver_sql("drop schema if exists stg cascade")   # also drops dq, core and mart views on top
        c.exec_driver_sql("create schema stg")
        c.exec_driver_sql("drop schema if exists mart cascade")  # Module 3 views
        c.exec_driver_sql("create schema mart")
        c.exec_driver_sql("drop view if exists core.dim_contract cascade")  # sits on raw + core, not stg


def run_sql_files(folder):
    """Run every .sql file in one folder, in name order (01_, 02_, ...)."""
    for f in sorted((SQL_DIR / folder).glob("*.sql")):
        conn = eng.raw_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(f.read_text())
            conn.commit()
        finally:
            conn.close()
        print("   ran", f.relative_to(PROJECT))


def reconcile():
    """Module 1: nothing lost in staging. Module 2: every clean line reaches the spend cube."""
    r = pd.read_sql("""
        select (select count(*) from stg.purchase_lines_all)            as all_rows,
               (select count(*) from stg.purchase_lines)                as clean,
               (select count(*) from stg.quarantine)                    as quarantine,
               (select count(*) from dq.issues where action = 'remove') as removed,
               (select round(sum(amount_eur)) from stg.purchase_lines)  as clean_eur,
               (select count(*) from mart.spend_cube)                   as cube_rows,
               (select round(sum(amount_eur)) from mart.spend_cube)     as cube_eur,
               (select count(*) from core.material_map
                 where material_key = 'UNCLASSIFIED')                   as unclassified
    """, eng).iloc[0].astype(float).astype(int)

    ok1 = r.all_rows == r.clean + r.quarantine + r.removed
    ok2 = r.cube_rows == r.clean and r.cube_eur == r.clean_eur
    print(f"   Staging: {r.all_rows:,} = {r.clean:,} clean + {r.quarantine} quarantine "
          f"+ {r.removed} removed -> {'OK' if ok1 else 'FAILED'}")
    print(f"   Spend cube: {r.cube_rows:,} rows, EUR {r.cube_eur:,} vs clean EUR {r.clean_eur:,} "
          f"-> {'OK' if ok2 else 'FAILED'}")
    print(f"   Unclassified material texts: {r.unclassified}")
    if not (ok1 and ok2):
        raise SystemExit("Reconciliation FAILED")


def export_cube():
    """Save the spend cube as a CSV, ready for Power BI or Excel."""
    out = PROJECT / "output" / "spend_cube.csv"
    out.parent.mkdir(exist_ok=True)
    pd.read_sql("select * from mart.spend_cube order by doc_date", eng).to_csv(out, index=False)
    print("   saved", out.relative_to(PROJECT))


def main():
    print("1/13 Drop views");                          reset_views()
    print("2/13 Load raw files");                      load_raw()
    print("3/13 Staging + data-quality rules");        run_sql_files("1_stg")
    print("4/13 Supplier matching");                   match_suppliers()
    print("5/13 Core model, cube, contract checks"); run_sql_files("2_core"); run_sql_files("3_mart")
    print("6/13 Reconcile + export");                  reconcile(); export_cube()
    print("7/13 Contract monitoring findings");        check_contracts()
    print("8/13 Price outlook: index forecast + backtest"); price_outlook()
    print("9/13 Price-claim defence");                 check_claims()
    print("10/13 Contract Q&A: index + test questions"); contract_qa()
    print("11/13 Supplier base: concentration and levers"); supplier_base()
    print("12/13 Packaging tender: bids + award optimiser"); award_optimiser()
    print("13/13 Negotiation prep agent: drafts for approval"); negotiation_agent()
    print("Pipeline finished.")


if __name__ == "__main__":
    main()
