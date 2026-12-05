-- Module 3: contract monitoring. One row per invoice line that breaks a rule.
create or replace view mart.contract_flags as
with
lines as (                                    -- clean invoice lines + local amounts + PO details
    select f.*, p.amount_local, p.currency_orig, p.fx_rate, p.vendor_name_raw,
           po.po_date,
           coalesce(po.contract_ref, f.contract_ref)        as po_contract_ref,
           coalesce(po.po_date, f.doc_date)                 as eff_date,   -- contract valid on the PO date
           p.amount_local / nullif(f.qty_base, 0)           as paid_price_per_unit
    from core.fact_spend f
    join stg.purchase_lines p using (row_key)
    left join (select distinct on (source_system, po_ref) * from stg.po_lines
               order by source_system, po_ref, po_item) po
           on po.source_system = f.source_system and po.po_ref = f.po_ref
    where f.doc_type = 'INVOICE'
),
matched as (                                  -- the contract valid for this material, plant and date
    select l.*, c.contract_no, c.supplier_id as contract_supplier,
           c.allowed_price_per_unit
             * case when l.qty_base < c.surcharge_below_qty then 1 + c.surcharge_pct / 100 else 1 end
                                                            as allowed_price,
           c.currency                                       as contract_currency
    from lines l
    left join lateral (
        select cp.* from core.contract_price cp
        where cp.material_key = l.material_key
          and l.plant = any(cp.plants)
          and l.eff_date between cp.valid_from and cp.valid_to
          and cp.quarter = date_trunc('quarter', l.eff_date)::date
        order by (cp.supplier_id = l.supplier_id) desc       -- the supplier's own contract first
        limit 1
    ) c on true
),
flags as (
    select m.*,
        case
            when contract_no is null                         then null
            when contract_supplier <> supplier_id
                 and paid_price_per_unit > allowed_price     then 'Off-contract buying'
            when contract_supplier = supplier_id
                 and paid_price_per_unit > allowed_price * 1.005 then
                case when po_contract_ref is not null
                          and po_contract_ref <> contract_no then 'Expired contract price still paid'
                     when material_key in (select material_key from core.dim_contract
                                           where contract_no = m.contract_no and index_code is not null)
                                                             then 'Index price not applied'
                     else 'Paid above contract price' end
        end as flag_type
    from matched m
)
select
    'Contract'                                                    as check_group,
    flag_type,
    row_key, source_system, plant, doc_no, doc_date, po_ref, po_date,
    supplier_id, material_key, contract_no, contract_currency     as currency,
    round(qty_base, 3)                                            as qty_base,
    base_unit,
    round(paid_price_per_unit, 4)                                 as paid_price,
    round(allowed_price, 4)                                       as allowed_price,
    round((paid_price_per_unit - allowed_price) * qty_base, 2)    as leakage_local,
    round((paid_price_per_unit - allowed_price) * qty_base * fx_rate, 2) as leakage_eur,
    null::numeric                                                 as outside_process_eur,
    format('Paid %s vs contract %s %s per %s (%s)',
           round(paid_price_per_unit, 2), round(allowed_price, 2), contract_currency,
           base_unit, contract_no)
      || case when po_contract_ref is not null and po_contract_ref <> contract_no
              then ', PO still points to ' || po_contract_ref else '' end as evidence
from flags
where flag_type is not null

union all
-- Maverick buying: SAP invoice without any PO (Penang has no PO system, so it is excluded)
select 'Process', 'Invoice without PO',
       row_key, source_system, plant, doc_no, doc_date, po_ref, po_date,
       supplier_id, material_key, null, currency_orig, qty_base, base_unit,
       null, null, null, null, amount_eur,
       'No purchase order: ' || vendor_name_raw
from lines
where source_system in ('SAP_MY', 'SAP_TH') and po_ref is null

union all
-- Maverick buying: the PO was raised after the invoice arrived
select 'Process', 'PO raised after invoice',
       row_key, source_system, plant, doc_no, doc_date, po_ref, po_date,
       supplier_id, material_key, null, currency_orig, qty_base, base_unit,
       null, null, null, null, amount_eur,
       format('PO dated %s, invoice dated %s', po_date, doc_date)
from lines
where po_date > doc_date;
