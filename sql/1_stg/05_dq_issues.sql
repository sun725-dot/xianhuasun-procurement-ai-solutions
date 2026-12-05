-- Data-quality rules: each block lists the rows one rule catches
create or replace view dq.issues as
with
-- For DQ01: number identical rows 1, 2, 3...; every copy after the first is a duplicate
dup as (
    select row_key, source_system, doc_no,
           row_number() over (
               partition by source_system, doc_no, supplier_ref, doc_date, vendor_id,
                            po_ref, material_id, qty, amount_local
               order by _row_no
           ) as copy_no
    from stg.purchase_lines_all
),
-- For DQ05: unit price on each Malaysian PO line (net price / price unit)
po as (
    select concat_ws('|', _source_file, _sheet, _row_no)       as row_key,
           "Purchasing Doc."                                   as doc_no,
           "Material"                                          as material_id,
           "Net Price"::numeric / "Price Unit"::numeric         as unit_price
    from raw.sap_my_po_lines
),
-- For DQ05: the usual (median) price per material
med as (
    select material_id,
           percentile_cont(0.5) within group (order by unit_price) as median_price
    from po
    group by material_id
)

-- DQ01: exact duplicates
select 'DQ01' as rule, 'Row exported twice' as description, 'remove' as action,
       row_key, source_system, doc_no, null::text as value
from dup
where copy_no > 1

union all
-- DQ02: no vendor ID and no vendor name
select 'DQ02', 'Missing vendor', 'quarantine',
       row_key, source_system, doc_no, null
from stg.purchase_lines_all
where coalesce(vendor_id, '') = '' and coalesce(vendor_name_raw, '') = ''

union all
-- DQ03: a unit was given, but the quantity could not be read as a number
select 'DQ03', 'Quantity is not a number', 'quarantine',
       row_key, source_system, doc_no, uom_orig
from stg.purchase_lines_all
where qty is null and uom_orig is not null

union all
-- DQ04: dated after the extract was made
select 'DQ04', 'Date after the extract date', 'quarantine',
       row_key, source_system, doc_no, doc_date::text
from stg.purchase_lines_all
where doc_date > date '2026-11-30'

union all
-- DQ05: PO unit price far away from the usual price of the same material
select 'DQ05', 'PO unit price over 10x or under 0.1x the median: check the price unit', 'quarantine',
       po.row_key, 'SAP_MY', po.doc_no, round(po.unit_price, 2)::text
from po
join med using (material_id)
where po.unit_price > 10 * med.median_price
   or po.unit_price < 0.1 * med.median_price

union all
-- DQ06: credit notes are real returns: keep them, just label them
select 'DQ06', 'Credit note (negative quantity)', 'info',
       row_key, source_system, doc_no, qty::text
from stg.purchase_lines_all
where doc_type = 'CREDIT';