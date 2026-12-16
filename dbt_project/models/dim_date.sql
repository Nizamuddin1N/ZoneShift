select trip_date, isodow(trip_date)>5 weekend, trip_date >= date '2025-01-05' post from {{ ref('dim_weather') }}
