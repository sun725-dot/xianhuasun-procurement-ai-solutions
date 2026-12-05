-- Module 3: the allowed contract price per base unit, for every contract and quarter
create or replace view core.contract_price as
with
quarters as (                                            -- every quarter a contract is valid
    select c.*, q::date as quarter
    from core.dim_contract c,
         generate_series(date_trunc('quarter', c.valid_from), c.valid_to, interval '3 months') q
),
idx as (                                                 -- average index per quarter
    select index_code,
           date_trunc('quarter', (month || '-01')::date)::date as quarter,
           avg(value::numeric)                                  as avg_value
    from raw.market_index_monthly
    group by 1, 2
),
formula as (                                             -- index clause, applied with last quarter's index
    select q.*,
           i.avg_value / q.index_base - 1                       as index_change,
           round(q.price * (1 + q.rm_share * (i.avg_value / q.index_base - 1)) / q.rounding)
                 * q.rounding                                    as formula_price
    from quarters q
    left join idx i
           on i.index_code = q.index_code
          and i.quarter    = (q.quarter - interval '3 months')::date
),
eligible as (                                            -- one-way clause: only increases above the threshold
    select f.*,
           case when f.mechanism = 'Fixed' then f.price
                when f.direction = 'Increase only'
                     then case when f.index_change > f.threshold then f.formula_price else f.price end
                else f.formula_price
           end as eligible_price
    from formula f
)
select contract_no, supplier_id, material_key, plants, quarter, currency,
       index_change, formula_price,
       -- one-way: the price never goes back down
       case when direction = 'Increase only'
            then max(eligible_price) over (partition by contract_no order by quarter)
            else eligible_price
       end / case when price_per like '1,000%' then 1000 else 1 end   as allowed_price_per_unit,
       surcharge_pct, surcharge_below_qty, valid_from, valid_to
from eligible;
