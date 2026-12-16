{{ config(materialized='view') }}
select trip_date, hour(pickup_at) pickup_hour, pickup_zone, dropoff_zone,
fare_amount, epoch(dropoff_at-pickup_at)/60.0 minutes_taken, congestion_fee, touches_crz
from clean_trips
