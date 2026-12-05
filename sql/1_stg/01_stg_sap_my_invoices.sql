-- Staging view for SAP Malaysia invoices
-- One row = one invoice line. Raw text becomes clean names, types and EUR.
create or replace view stg.sap_my_invoices as
select
    'SAP_MY'                                   as source_system,
    'MY01'                                     as plant,

    -- A negative quantity means a credit note (a return), not an invoice
    case when i."Quantity" like '-%' then 'CREDIT'
         else 'INVOICE' end                    as doc_type,

    i."Invoice Doc."                           as doc_no,
    i."Reference"                              as supplier_ref,   -- supplier's own invoice number
    i."Posting Date"::date                     as doc_date,       -- text -> date

    i."Vendor"                                 as vendor_id,
    i."Vendor Name"                            as vendor_name_raw, -- names stay raw until Module 2

    nullif(i."Purchasing Doc.", '')            as po_ref,         -- empty = direct invoice, no PO
    nullif(i."Material", '')                   as material_id,
    i."Item Text"                              as material_text_raw,

    nullif(i."Quantity", '')::numeric          as qty,            -- empty for direct invoices
    nullif(i."Unit", '')                       as uom,

    i."Amount"::numeric                        as amount_local,   -- in MYR
    i."Currency"                               as currency_orig,
    fx.rate_to_eur::numeric                    as fx_rate,        -- 1 MYR = x EUR, that month
    round(i."Amount"::numeric * fx.rate_to_eur::numeric, 2) as amount_eur,

    -- lineage: carried over from raw, so every row can be traced back
    i._source_file,
    i._row_no
from raw.sap_my_invoices i
left join raw.master_fx_rates_monthly fx
       on fx.month    = left(i."Posting Date", 7)   -- '2025-10-14' -> '2025-10'
      and fx.currency = i."Currency";