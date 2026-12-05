"""Module 6a: supplier base. For every category: how concentrated is the spend, is there a qualified
alternative, and which lever fits?

  Single source, no alternative  -> risk: qualify a second supplier
  Single source, alternative ready -> dual-source part of the volume
  Fragmented (3+ suppliers, or no supplier above 75%) with spend > EUR 100k -> consolidate through a tender
Writes mart.supplier_base.
"""

import pandas as pd

from src.load_raw import eng

MIN_SPEND = 100_000          # categories smaller than this are not worth a project


def main():
    spend = pd.read_sql("""select category_l3, material_key, supplier_name, sum(amount_eur) as eur
                           from mart.spend_cube where doc_type = 'INVOICE' group by 1, 2, 3""", eng)
    qual = pd.read_sql("""select material_key, supplier_name, qualification_status
                          from raw.master_supplier_qualification""", eng)
    qual["key"] = qual.supplier_name.str.lower()                         # spend and master spell names differently

    rows = []
    for cat, g in spend.groupby("category_l3"):
        by_sup = g.groupby("supplier_name").eur.sum().sort_values(ascending=False)
        total, top = by_sup.sum(), by_sup.iloc[0] / by_sup.sum()
        hhi = ((by_sup / total) ** 2).sum()                              # 1 = one supplier, lower = spread out
        q = qual[qual.material_key.isin(g.material_key) & (qual.qualification_status == "Qualified")]
        alternatives = sorted(set(q.loc[q.key != by_sup.index[0].lower(), "supplier_name"]))  # qualified, not the main one

        if total < MIN_SPEND:
            lever = "Keep (small spend)"
        elif top >= 0.9 and not alternatives:
            lever = "Risk: qualify a second supplier"
        elif top >= 0.9:
            lever = "Dual-source part of the volume"
        elif len(by_sup) >= 3 or top < 0.75:
            lever = "Consolidate through a tender"
        else:
            lever = "Keep"
        rows.append({"category": cat, "spend_eur": round(total), "suppliers": len(by_sup),
                     "top_supplier": by_sup.index[0], "top_share": round(top, 2), "hhi": round(hhi, 2),
                     "qualified_alternatives": ", ".join(alternatives) or "-", "lever": lever})

    out = pd.DataFrame(rows).sort_values("spend_eur", ascending=False)
    out.to_sql("supplier_base", eng, schema="mart", if_exists="replace", index=False)
    show = out[out.lever != "Keep (small spend)"].copy()
    show["top_share"] = show.top_share.map("{:.0%}".format)
    print(show[["category", "spend_eur", "suppliers", "top_share", "qualified_alternatives", "lever"]]
          .to_string(index=False))


if __name__ == "__main__":
    main()
