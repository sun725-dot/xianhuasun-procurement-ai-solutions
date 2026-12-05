-- Module 2: the spend cube: one wide, readable view for Power BI
create or replace view mart.spend_cube as
select
    f.row_key,
    f.doc_date,
    f.month,
    extract(year from f.doc_date)::int     as year,
    f.plant,
    pl."plant_name"                        as plant_name,
    pl."country"                           as plant_country,
    f.source_system,
    f.supplier_id,
    s.supplier_name,
    f.material_key,
    d.material_name,
    d.l1_name                              as category_l1,
    d.l2_name                              as category_l2,
    d.l3_name                              as category_l3,
    f.doc_type,
    f.contract_ref,
    f.qty_base,
    f.base_unit,
    f.unit_price_eur,
    f.amount_eur
from core.fact_spend f
join core.dim_supplier s  on s.supplier_id  = f.supplier_id
join core.dim_material d  on d.material_key = f.material_key
join raw.master_plants pl on pl.plant_code  = f.plant;
