-- Staging view for the Penang local ERP (Excel, 2 sheets in one raw table)
-- No vendor or material IDs, no PO numbers: only free text
create or replace view stg.local_erp_penang as
select
    'ERP_PEN'                                  as source_system,
    'MY02'                                     as plant,          -- Penang site
    'INVOICE'                                  as doc_type,       -- no credit notes in this file

    p."Ref No"                                 as doc_no,
    p."Ref No"                                 as supplier_ref,

    -- Excel date number -> real date: day 0 is 30 Dec 1899
    date '1899-12-30' + p."Date"::int          as doc_date,

    null::text                                 as vendor_id,      -- this system has no vendor IDs
    p."Supplier"                               as vendor_name_raw,
    null::text                                 as po_ref,         -- and no purchase orders
    null::text                                 as material_id,
    p."Item Description"                       as material_text_raw,

    -- Safe conversion: 'approx 500' is not a number -> leave it empty for step 4
    case when p."Qty" ~ '^-?[0-9]+(\.[0-9]+)?$'
         then p."Qty"::numeric end             as qty,
    p."UOM"                                    as uom,            -- kg, pcs, box, trip, lot

    p."Amount (MYR)"::numeric                  as amount_local,
    'MYR'                                      as currency_orig,  -- not in the file; the plant's currency
    fx.rate_to_eur::numeric                    as fx_rate,
    round(p."Amount (MYR)"::numeric * fx.rate_to_eur::numeric, 2) as amount_eur,

    null::text                                 as contract_ref,

    p._source_file,
    p._sheet,                                  -- which Excel sheet: 2025 or 2026
    p._row_no
from raw.local_erp_penang_purchases p
left join raw.master_fx_rates_monthly fx
       on fx.month    = to_char(date '1899-12-30' + p."Date"::int, 'YYYY-MM')
      and fx.currency = 'MYR';