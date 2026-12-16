select 1 where (select sum(trips) from {{ ref('mart_segments') }}) <> (select count(*) from clean_trips)
or (select sum(trips) from {{ ref('mart_dropoffs') }}) <> (select count(*) from clean_trips)
or exists (select 1 from {{ ref('fct_zone_hour') }} where pickup_hour not between 0 and 23 or trips<1 or fares<0 or minutes_total<=0)