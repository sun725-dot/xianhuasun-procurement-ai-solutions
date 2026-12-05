-- Module 2: every material text -> one material key and one category (rules, first match wins)
create or replace view core.material_map as
with texts as (
    select distinct material_text_raw from stg.purchase_lines
)
select
    t.material_text_raw,
    coalesce(m.material_key,  'UNCLASSIFIED') as material_key,
    coalesce(m.material_name, 'Unclassified') as material_name,
    coalesce(m.base_unit,     'ea')           as base_unit,
    coalesce(m.l3_code,       'I-OT-UNC')     as l3_code      -- no rule matched: stays visible
from texts t
left join lateral (
    select * from (values
        -- order matters: specific rules before general ones
        (1,  '%homopolymer%',        'PP-H200',    'PP homopolymer H200',      't',   'D-RM-POL'),
        (2,  '%copo%',               'PP-C300',    'PP copolymer C300',        't',   'D-RM-POL'),
        (3,  '%resin r-40%',         'R40',        'Resin R-40',               't',   'D-RM-RES'),
        (4,  '%resin r-55%',         'R55',        'Resin R-55',               't',   'D-RM-RES'),
        (5,  '%butyl acetate%',      'BUAC',       'Butyl acetate',            't',   'D-RM-SOL'),
        (6,  '%ethyl acetate%',      'ETAC',       'Ethyl acetate',            't',   'D-RM-SOL'),
        (7,  '%1010%',               'AO1010',     'Antioxidant AO-1010',      'kg',  'D-RM-ADD'),
        (8,  '%770%',                'UV770',      'UV stabiliser UV-770',     'kg',  'D-RM-ADD'),
        (9,  '%fibc%',               'FIBC',       'FIBC bulk bag 1,000 kg',   'pcs', 'D-PK-BAG'),
        (10, '%jumbo bag%',          'FIBC',       'FIBC bulk bag 1,000 kg',   'pcs', 'D-PK-BAG'),
        (11, '%pallet%',             'PALLET',     'Wooden pallet 1200x1000',  'pcs', 'D-PK-PAL'),
        (12, '%stretch film%',       'FILM',       'Stretch film',             'kg',  'D-PK-FLM'),
        (13, '%steel drum%',         'DRUM',       'Steel drum 200 L',         'pcs', 'D-PK-DRM'),
        (14, '%ibc%',                'IBC',        'IBC 1,000 L',              'pcs', 'D-PK-DRM'),
        (15, '%sea freight%',        'SEAFRT',     'Sea freight 40ft',         'ea',  'I-LG-SEA'),
        (16, '%trucking%',           'TRUCK',      'Road freight (trip)',      'ea',  'I-LG-RD'),
        (17, '%transport%',          'TRUCK',      'Road freight (trip)',      'ea',  'I-LG-RD'),
        (18, '%safety%',             'PPE',        'Safety supplies',          'ea',  'I-SF-PPE'),
        (19, '%glove%',              'GLOVES',     'Nitrile gloves, box of 100','box','I-LB-CON'),
        (20, '%reagent%',            'REAGENT',    'Lab reagent kit',          'ea',  'I-LB-REA'),
        (21, '%lab %',               'LAB-MISC',   'Lab consumables (misc.)',  'ea',  'I-LB-CON'),
        (22, '%repair%',             'MRO-SERVICE','Maintenance service',      'ea',  'I-MR-SRV'),
        (23, '%overhaul%',           'MRO-SERVICE','Maintenance service',      'ea',  'I-MR-SRV'),
        (24, '%seal%',               'SEAL',       'Pump mechanical seal',     'ea',  'I-MR-SPR'),
        (25, '%valve%',              'VALVE',      'Ball valve DN50',          'ea',  'I-MR-VLV'),
        (26, '%mro misc%',           'MRO-MISC',   'General MRO supplies',     'ea',  'I-MR-GEN')
    ) as r(priority, pattern, material_key, material_name, base_unit, l3_code)
    where t.material_text_raw ilike r.pattern
    order by priority
    limit 1
) m on true;

-- One row per material, with its 3 category levels
create or replace view core.dim_material as
select distinct m.material_key, m.material_name, m.base_unit,
       c.l1_name, c.l2_name, c.l3_name, m.l3_code
from core.material_map m
left join raw.master_category_taxonomy c on c.l3_code = m.l3_code;
