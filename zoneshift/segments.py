import json
from pathlib import Path
import duckdb
import pandas as pd
from zoneshift.analysis import prepare_panel, estimate_did, zone_effects


def export(root):
    out = root/'output'
    ids = json.loads((root/'config/crz_zone_ids.json').read_text())['zone_ids']
    lookup = pd.read_csv(root/'data/taxi_zone_lookup.csv')
    weather = pd.read_csv(root/'data/weather_daily.csv')
    with duckdb.connect(str(root/'data/zoneshift.duckdb'),read_only=True) as db:
        db.sql("""
          with daily as (
            select trip_date, inside_pickup, inside_dropoff, weekend, period_name,
                   sum(trips) n, sum(fares) fare, sum(minutes_total) mins, sum(charged) fees
            from mart_segments where strftime(trip_date,'%Y-%m') <> '2025-01'
            group by all
          )
          select year(trip_date) study_year,
            case when inside_pickup and inside_dropoff then 'Within'
                 when inside_pickup then 'Outbound' when inside_dropoff then 'Inbound'
                 else 'Both outside' end endpoints,
            if(weekend,'Weekend','Weekday') day_type, period_name,
            sum(n)::bigint trips, sum(n)/count(distinct trip_date) daily_trips,
            sum(fare)/sum(n) mean_fare_usd, sum(mins)/sum(n) mean_minutes,
            sum(fees)::bigint fee_positive
          from daily group by all order by all
        """).df().to_csv(out/'segments.csv',index=False)
        drops = db.sql("""select d.* from mart_dropoffs d join dim_zone using(zone_id)
                         where Borough='Manhattan'""").df()
        daily = db.sql("""select trip_date,zone_id, sum(fares)/sum(trips) fare,
                          sum(minutes_total)/sum(trips) as "minutes"
                          from mart_segments group by all""").df()
    panel = prepare_panel(drops,ids,weather)
    zone_effects(panel,lookup,ids).to_csv(out/'dropoffs.csv',index=False)
    results = []
    def add(label,p):
        e = estimate_did(p.reset_index(drop=True),True)
        results.append([label,e['percent_change'],*e['ci95_percent'],e['n_zones']])
    add('Drop-offs',panel)
    pickups = pd.read_csv(out/'zone_day_panel.csv', parse_dates=['trip_date'])
    holiday_weeks = pickups.trip_date.dt.to_period('W')
    add('Pickups excluding holiday weeks',pickups[~holiday_weeks.isin(holiday_weeks[pickups.is_holiday==1])])
    data = pickups.merge(daily,on=['trip_date','zone_id'],how='left')
    # Conditional outcomes require observed trips. Use the same complete zones on every day.
    import numpy as np
    for col,label in [('fare','Metered fare'),('minutes','Journey time')]:
        valid = data[col].gt(0).groupby(data.zone_id).transform('all')
        p = data[valid].copy()
        p['log_trips'] = np.log(p[col])
        add(label,p)
    frame = pd.DataFrame(results,columns=['Outcome','Change (%)','Lower','Upper','Zones'])
    frame.to_csv(out/'sensitivity.csv',index=False)
    print(frame.to_string(index=False))


if __name__ == '__main__':
    export(Path('.'))
