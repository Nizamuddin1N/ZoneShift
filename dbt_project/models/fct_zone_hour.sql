select trip_date, pickup_hour, pickup_zone zone_id, 1 service_id,
inside_pickup, inside_dropoff, count(*) trips, sum(fare_amount) fares,
sum(minutes_taken) minutes_total, count(*) filter(where congestion_fee>0) charged
from {{ ref('int_exposure') }} group by all
