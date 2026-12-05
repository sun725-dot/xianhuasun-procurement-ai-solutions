-- All invoice lines from the 3 systems, in one shape
-- UNION ALL stacks the rows; every block must list the SAME columns in the SAME order
create or replace view stg.purchase_lines_all as
with stacked as (

    -- Block 1: SAP Malaysia (has no PO date, contract or sheet -> fill with null)
    select source_system, plant, doc_type, doc_no, supplier_ref, doc_date,
           null::date as po_date,
           vendor_id, vendor_name_raw, po_ref, material_id, material_text_raw,
           qty, uom as uom_orig, amount_local, currency_orig, fx_rate, amount_eur,
           null::text as contract_ref,
           _source_file, ''::text as _sheet, _row_no
    from stg.sap_my_invoices

    union all

    -- Block 2: SAP Thailand (has no sheet)
    select source_system, plant, doc_type, doc_no, supplier_ref, doc_date,
           po_date,
           vendor_id, vendor_name_raw, po_ref, material_id, material_text_raw,
           qty, uom as uom_orig, amount_local, currency_orig, fx_rate, amount_eur,
           contract_ref,
           _source_file, ''::text as _sheet, _row_no
    from stg.sap_th_invoices

    union all

    -- Block 3: Penang local ERP (has no PO date)
    select source_system, plant, doc_type, doc_no, supplier_ref, doc_date,
           null::date as po_date,
           vendor_id, vendor_name_raw, po_ref, material_id, material_text_raw,
           qty, uom as uom_orig, amount_local, currency_orig, fx_rate, amount_eur,
           contract_ref,
           _source_file, _sheet, _row_no
    from stg.local_erp_penang
)
select
    -- One unique key per row: file + sheet + row number
    concat_ws('|', _source_file, _sheet, _row_no)  as row_key,
    s.*,
    -- One standard name per unit (quantities are NOT converted yet; that's Module 2)
    case upper(uom_orig)
         when 'TO'   then 't'
         when 'KG'   then 'kg'
         when 'PC'   then 'pcs'      -- SAP Malaysia: piece
         when 'ST'   then 'pcs'      -- SAP Thailand: piece (German "Stück")
         when 'PCS'  then 'pcs'      -- Penang
         when 'EA'   then 'ea'       -- each (services)
         when 'BOX'  then 'box'
         when 'TRIP' then 'trip'
         when 'LOT'  then 'lot'
    end                                             as uom
from stacked s;