select LocationID zone_id, Zone zone_name, Borough,
list_contains((select zone_ids from read_json_auto('config/crz_zone_ids.json')),LocationID) treated
from read_csv_auto('data/taxi_zone_lookup.csv') where LocationID between 1 and 263
