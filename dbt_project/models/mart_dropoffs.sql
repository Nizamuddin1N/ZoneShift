select trip_date,dropoff_zone zone_id,count(*) trips from {{ ref('stg_yellow') }} group by all
