-- Module 2: one row per clean invoice line, linked to one supplier and one material
create or replace view core.fact_spend as
select
    p.row_key,
    p.source_system,
    p.plant,
    p.doc_type,
    p.doc_no,
    p.doc_date,
    date_trunc('month', p.doc_date)::date              as month,
    s.supplier_id,
    m.material_key,
    p.po_ref,
    p.contract_ref,
    p.qty,
    p.uom,
    -- quantity in the material's base unit: Penang buys PP in kg, SAP in tonnes
    case when p.uom = 'kg' and m.base_unit = 't' then p.qty / 1000
         else p.qty end                                as qty_base,
    m.base_unit,
    p.amount_eur,
    round(p.amount_eur / nullif(case when p.uom = 'kg' and m.base_unit = 't'
                                     then p.qty / 1000 else p.qty end, 0), 2) as unit_price_eur
from stg.purchase_lines p
join core.supplier_map s
  on s.source_system = p.source_system
 and s.vendor_id     = coalesce(p.vendor_id, '')
 and s.vendor_name_raw = p.vendor_name_raw
join core.material_map m
  on m.material_text_raw = p.material_text_raw;
