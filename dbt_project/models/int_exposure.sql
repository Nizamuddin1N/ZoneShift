{{ config(materialized='view') }}
select t.*, p.treated inside_pickup, d.treated inside_dropoff
from {{ ref('stg_yellow') }} t
join {{ ref('dim_zone') }} p on t.pickup_zone=p.zone_id
join {{ ref('dim_zone') }} d on t.dropoff_zone=d.zone_id
