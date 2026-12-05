-- Clean purchase lines: everything EXCEPT rows that a rule says to remove or quarantine
create or replace view stg.purchase_lines as
select a.*
from stg.purchase_lines_all a
where not exists (
    select 1
    from dq.issues i
    where i.row_key = a.row_key                    -- same row
      and i.action in ('remove', 'quarantine')     -- 'info' rows (credit notes) stay in
);

-- Quarantine: the rows a rule set aside, with the rule and the reason
create or replace view stg.quarantine as
select i.rule,
       i.description,
       a.*
from dq.issues i
join stg.purchase_lines_all a on a.row_key = i.row_key
where i.action = 'quarantine';