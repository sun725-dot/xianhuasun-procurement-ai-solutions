-- Module 3: one row per contract, linked to the supplier and material keys of Module 2
create or replace view core.dim_contract as
select
    c."Contract No"                                   as contract_no,
    s.supplier_id,
    c."Supplier"                                      as supplier_name,
    -- the register's material text -> the same material keys as the spend cube
    case
        when c."Material" ilike '%homopolymer%'   then 'PP-H200'
        when c."Material" ilike '%copolymer%'     then 'PP-C300'
        when c."Material" ilike '%resin r-40%'    then 'R40'
        when c."Material" ilike '%butyl acetate%' then 'BUAC'
        when c."Material" ilike '%fibc%'          then 'FIBC'
        when c."Material" ilike '%1010%'          then 'AO1010'
        when c."Material" ilike '%sea freight%'   then 'SEAFRT'
        when c."Material" ilike '%steel drum%'    then 'DRUM'
        when c."Material" ilike '%glove%'         then 'GLOVES'
        when c."Material" ilike '%770%'           then 'UV770'
        when c."Material" ilike '%trucking%'      then 'TRUCK'
    end                                               as material_key,
    string_to_array(replace(c."Plant", ' ', ''), ',') as plants,          -- 'MY01, MY02' -> {MY01,MY02}
    c."Price"::numeric                                as price,
    c."Currency"                                      as currency,
    c."Price per"                                     as price_per,
    -- price per ONE base unit: '1,000 pc' -> divide by 1,000
    c."Price"::numeric / case when c."Price per" like '1,000%' then 1000 else 1 end
                                                      as price_per_unit,
    c."Valid From"::date                              as valid_from,
    c."Valid To"::date                                as valid_to,
    c."Price Mechanism"                               as mechanism,
    nullif(c."Index", '')                             as index_code,
    nullif(c."Index Base Value", '')::numeric         as index_base,
    nullif(c."Raw-Material Share", '')::numeric       as rm_share,
    nullif(c."Adjustment Threshold", '')::numeric     as threshold,
    nullif(c."Adjustment Direction", '')              as direction,
    -- '+5% for orders below 20 t' -> 5 and 20
    substring(c."Surcharges" from '\+([0-9.]+)%')::numeric         as surcharge_pct,
    substring(c."Surcharges" from 'below ([0-9.]+)')::numeric      as surcharge_below_qty,
    coalesce(substring(c."Adjustment Rule" from 'rounded to ([0-9]+)')::numeric, 1) as rounding,
    c."Notice Period (days)"::int                     as notice_days,
    c."Auto-Renewal"                                  as auto_renewal,
    c."Payment Terms"                                 as payment_terms
from raw.contracts_contract_register c
left join core.dim_supplier s on s.supplier_name = c."Supplier";
