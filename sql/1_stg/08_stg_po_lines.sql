-- Module 3: purchase order lines from both SAP systems, in one shape
-- (Penang's local ERP has no purchase orders)
create or replace view stg.po_lines as
select
    'SAP_MY'                                          as source_system,
    p."Purchasing Doc."                               as po_ref,
    p."Item"                                          as po_item,
    p."Document Date"::date                           as po_date,
    p."Plant"                                         as plant,
    p."Vendor"                                        as vendor_id,
    p."Material"                                      as material_id,
    p."PO Quantity"::numeric                          as po_qty,
    p."Net Price"::numeric / p."Price Unit"::numeric  as po_unit_price_local,   -- price per 1 unit
    p."Currency"                                      as currency,
    nullif(p."Outline Agreement", '')                 as contract_ref
from raw.sap_my_po_lines p
union all
-- Thailand: one row per invoice, so keep one row per PO line
select * from (
select distinct on (t."EBELN", t."EBELP")
    'SAP_TH', t."EBELN", t."EBELP",
    to_date(t."BEDAT", 'DD.MM.YYYY'), t."WERKS", t."LIFNR", t."MATNR",
    null::numeric,                                    -- the export has invoiced quantities only
    replace(t."NETPR", ',', '')::numeric / t."PEINH"::numeric,
    t."WAERS",
    nullif(t."KONNR", '')
from raw.sap_th_po_history t
order by t."EBELN", t."EBELP"
) th;
