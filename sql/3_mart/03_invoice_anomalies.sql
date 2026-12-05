-- Module 3: invoice anomalies (rules + robust statistics, no machine learning)
create or replace view mart.invoice_anomalies as
with
lines as (
    select f.*, p.amount_local, p.supplier_ref
    from core.fact_spend f
    join stg.purchase_lines p using (row_key)
    where f.doc_type = 'INVOICE'
),
-- A1: same supplier, same amount, same reference number (ignoring letters), within 7 days
dup as (
    select b.*, a.doc_no as first_doc_no, b.doc_date - a.doc_date as days_apart
    from lines a
    join lines b
      on b.supplier_id   = a.supplier_id
     and b.amount_local  = a.amount_local
     and b.doc_no        <> a.doc_no
     and b.doc_date - a.doc_date between 0 and 7
     and regexp_replace(a.supplier_ref, '[^0-9]', '', 'g')
       = regexp_replace(b.supplier_ref, '[^0-9]', '', 'g')
     and (b.doc_date, b.doc_no) > (a.doc_date, a.doc_no)        -- flag the later copy only
),
-- A2: unit price far from the median of the same material (robust score, MAD)
stats as (
    select material_key,
           percentile_cont(0.5) within group (order by unit_price_eur) as med
    from lines where unit_price_eur is not null group by material_key
),
mad as (
    select l.material_key, s.med,
           percentile_cont(0.5) within group (order by abs(l.unit_price_eur - s.med)) as mad
    from lines l join stats s using (material_key)
    where l.unit_price_eur is not null
    group by l.material_key, s.med
),
scored as (
    select l.*, m.med, 0.6745 * (l.unit_price_eur - m.med) / nullif(m.mad, 0) as robust_score
    from lines l join mad m using (material_key)
)
select 'Anomaly' as check_group, 'Possible duplicate invoice' as flag_type,
       row_key, source_system, plant, doc_no, po_ref, doc_date, supplier_id, material_key,
       amount_eur as amount_at_risk_eur,
       format('Same amount and reference as %s, %s days earlier', first_doc_no, days_apart) as evidence
from dup
union all
select 'Anomaly', 'Price outlier',
       row_key, source_system, plant, doc_no, po_ref, doc_date, supplier_id, material_key,
       round(((unit_price_eur - med) * qty_base)::numeric, 2),
       format('Unit price EUR %s vs usual %s (%s%%, robust score %s)',
              round(unit_price_eur, 2), round(med::numeric, 2),
              round(((unit_price_eur / med - 1) * 100)::numeric), round(robust_score::numeric, 1))
from scored
where abs(robust_score) > 3.5                                -- statistically unusual
  and abs(unit_price_eur / med - 1) > 0.5;                    -- and material: more than 50% off the usual price
