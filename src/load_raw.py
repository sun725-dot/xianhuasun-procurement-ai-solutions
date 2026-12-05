"""Load every source file into the raw schema and write the check table dq.load_log."""

import os
from pathlib import Path
from datetime import datetime

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine, text

# --- Paths -------------------------------------------------------------
# __file__ = this script's own location (kemora_project/src/load_raw.py)
# .parent.parent = go up two levels to kemora_project
# This way the script finds the data folder no matter where you run it from
PROJECT = Path(__file__).resolve().parent.parent
DATA = PROJECT / "data"

# --- Database connection ----------------------------------------------
load_dotenv(PROJECT / ".env")                 # read PG_URL from the .env file
eng = create_engine(os.getenv("PG_URL"))      # connection to the kemora database


# --- Step 2.2: read any source file ----------------------------------
def read_source(path):
    """Return a list of (sheet name, table). CSV = one table, Excel = one per sheet."""
    if path.suffix == ".csv":
        if path.parent.name == "sap_th":      # Thailand files: semicolon + Thai letters
            df = pd.read_csv(path, sep=";", encoding="utf-8-sig",
                             dtype=str, keep_default_na=False)
        else:                                 # all other CSV files: comma
            df = pd.read_csv(path, dtype=str, keep_default_na=False)
        return [(None, df)]
    if path.suffix == ".xlsx":                # Excel: read every sheet
        sheets = pd.read_excel(path, sheet_name=None, dtype=str)
        return [(name, df.fillna("")) for name, df in sheets.items()]
    return []                                 # not a data file: skip


# --- Step 2.3: add lineage columns -----------------------------------
def add_lineage(df, path, sheet, loaded_at):
    """Stamp every row with where it came from and when it was loaded."""
    df = df.copy()
    df["_source_file"] = path.relative_to(DATA).as_posix()   # e.g. sap_th/po_history.csv
    df["_sheet"] = sheet if sheet else ""                    # sheet name, or empty for CSV
    df["_row_no"] = range(1, len(df) + 1)                    # 1, 2, 3 ...
    df["_loaded_at"] = loaded_at                             # same timestamp for the whole run
    return df


# --- Step 2.4: save one file to the raw schema -----------------------
def table_name(path):
    """Folder + file name: sap_th/po_history.csv -> sap_th_po_history"""
    return f"{path.parent.name}_{path.stem}"


def load_file(path, loaded_at):
    """Read, stamp and save one file. Returns the table name and the stamped parts."""
    parts = [add_lineage(df, path, sheet, loaded_at) for sheet, df in read_source(path)]
    if not parts:
        return None, []
    full = pd.concat(parts, ignore_index=True)               # Penang: 2025 + 2026 in one table
    name = table_name(path)
    full.to_sql(name, eng, schema="raw", if_exists="replace", index=False)
    return name, parts


# --- Step 2.5: load everything and write the load log ----------------
def main():
    loaded_at = datetime.now().replace(microsecond=0)        # one stamp for this run
    log = []

    for path in sorted(DATA.rglob("*")):
        if not path.is_file():                               # skip folders
            continue
        name, parts = load_file(path, loaded_at)
        if name is None:                                     # skip README.md, .DS_Store
            continue
        for p in parts:                                      # one check per sheet
            sheet = p["_sheet"].iloc[0]
            with eng.connect() as c:
                n_db = c.execute(
                    text(f"select count(*) from raw.{name} where _sheet = :s"),
                    {"s": sheet},
                ).scalar()
            log.append({
                "source_file": p["_source_file"].iloc[0],
                "sheet": sheet,
                "raw_table": f"raw.{name}",
                "rows_in_file": len(p),
                "rows_in_table": n_db,
                "match": len(p) == n_db,
                "loaded_at": loaded_at,
            })

    load_log = pd.DataFrame(log)
    load_log.to_sql("load_log", eng, schema="dq", if_exists="replace", index=False)

    # Short summary in the terminal
    print(f"Run at {loaded_at}: {len(load_log)} checks, "
          f"{load_log['rows_in_file'].sum():,} rows, "
          f"all match: {load_log['match'].all()}")

    # If any file did not arrive complete, stop with an error,
    # so later pipeline steps never run on incomplete data
    if not load_log["match"].all():
        raise SystemExit("Load check FAILED: see dq.load_log")


# Run main() only when this file is started directly (python src/load_raw.py),
# not when another script imports its functions
if __name__ == "__main__":
    main()