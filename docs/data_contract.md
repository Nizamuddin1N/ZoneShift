# TLC yellow taxi source contract

Required fields: `tpep_pickup_datetime`, `tpep_dropoff_datetime`, `PULocationID`, `DOLocationID`, `fare_amount`, `trip_distance`. Optional descriptive fields: `tip_amount`; `cbd_congestion_fee` expected in 2025+ schema. Missing pre-2025 fee values are normal.

The warehouse excludes null timestamps, negative durations, implausible durations over 24 hours, invalid zone IDs, negative or >250 mile distances, and fares outside $0-$1,000. These are transparent coarse validity rules, not claims that all retained records are correct. Source counts and retained counts are output. Review the data dictionary before changing this contract.
