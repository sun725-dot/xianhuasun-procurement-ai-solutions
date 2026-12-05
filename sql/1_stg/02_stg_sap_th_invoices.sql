-- Staging view for SAP Thailand (one row = one invoice for a PO line)
-- Harder formats: dd.mm.yyyy dates, "1,234.50" numbers, SAP field names
create or replace view stg.sap_th_invoices as
select
    'SAP_TH'                                   as source_system,
    t."WERKS"                                  as plant,          -- TH01
    'INVOICE'                                  as doc_type,       -- no credit notes in this file

    t."BELNR"                                  as doc_no,
    null::text                                 as supplier_ref,   -- this export has no supplier reference
    to_date(t."BUDAT", 'DD.MM.YYYY')           as doc_date,       -- invoice date: '14.08.2026' -> 2026-08-14
    to_date(t."BEDAT", 'DD.MM.YYYY')           as po_date,        -- PO date, needed in Module 3

    nullif(t."LIFNR", '')                      as vendor_id,      -- keeps leading zeros, e.g. 0000100118
    nullif(t."NAME1", '')                      as vendor_name_raw,

    t."EBELN"                                  as po_ref,
    t."MATNR"                                  as material_id,
    t."TXZ01"                                  as material_text_raw,

    -- Remove the thousands separator, then convert.
    -- Only convert if what's left is a clean number; otherwise leave it empty,
    -- so one bad value ('1,O90.000' with a letter O) can't break the whole view.
    case when replace(t."MENGE", ',', '') ~ '^-?[0-9]+(\.[0-9]+)?$'
         then replace(t."MENGE", ',', '')::numeric end      as qty,
    t."MEINS"                                  as uom,            -- TO, KG, ST, EA (unified in 3.4)

    replace(t."DMBTR", ',', '')::numeric       as amount_local,   -- in THB
    t."WAERS"                                  as currency_orig,
    fx.rate_to_eur::numeric                    as fx_rate,
    round(replace(t."DMBTR", ',', '')::numeric * fx.rate_to_eur::numeric, 2) as amount_eur,

    nullif(t."KONNR", '')                      as contract_ref,   -- contract number, when there is one

    t._source_file,
    t._row_no
from raw.sap_th_po_history t
left join raw.master_fx_rates_monthly fx
       on fx.month    = to_char(to_date(t."BUDAT", 'DD.MM.YYYY'), 'YYYY-MM')
      and fx.currency = t."WAERS";