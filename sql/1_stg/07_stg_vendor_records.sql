create or replace view stg.vendor_records as
with
tx as (
    select source_system, vendor_id, vendor_name_raw, count(*) as lines, round(sum(amount_eur), 2) as eur
    from stg.purchase_lines group by source_system, vendor_id, vendor_name_raw
),
masters as (
    select 'SAP_MY' as source_system, "Vendor" as vendor_id, "Tax Number" as tax_no, "Country" as country
    from raw.sap_my_vendor_master
    union all
    select 'SAP_TH', "LIFNR", "STCD1", "LAND1" from raw.sap_th_lfa1_vendor
)
select
    tx.source_system, tx.vendor_id, tx.vendor_name_raw, m.tax_no, m.country,
    trim(regexp_replace(
        replace(replace(
            regexp_replace(
                regexp_replace(
                    regexp_replace(lower(tx.vendor_name_raw), '\(.*?\)', ' ', 'g'),
                    '[.,&()/-]', ' ', 'g'),
                '\m(sdn|bhd|pte|ltd|co|gmbh|plc|inc)\M', ' ', 'g'),
            'บริษัท', ' '), 'จำกัด', ' '),
        '\s+', ' ', 'g')) as name_clean,
    tx.lines, tx.eur
from tx
left join masters m on m.source_system = tx.source_system and m.vendor_id = tx.vendor_id;
