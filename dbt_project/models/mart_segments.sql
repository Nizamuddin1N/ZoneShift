select f.trip_date, zone_id, inside_pickup, inside_dropoff, weekend,
case when pickup_hour between 7 and 9 then 'AM peak' when pickup_hour between 16 and 18 then 'PM peak' else 'Other hours' end period_name,
sum(trips)::bigint trips,sum(fares) fares,sum(minutes_total) minutes_total,sum(charged)::bigint charged
from {{ ref('fct_zone_hour') }} f join {{ ref('dim_date') }} using(trip_date) group by all
