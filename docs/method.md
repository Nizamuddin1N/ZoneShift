# Method note

## Question

Did daily yellow taxi pickup demand change in taxi zones classified as inside the MTA Congestion Relief Zone after the 2025-01-05 start, relative to other zones?

## Unit and outcome

The primary unit is taxi zone by pickup date. `trips` counts cleaned trips by pickup zone. The primary estimate uses `log1p(trips)`; an untransformed trips-per-zone-day estimate is included for scale. Fare and journey time regressions use log daily means for 61 zones with positive means on every included day. Journey time uses elapsed seconds divided by 60. The pickup and drop-off models use log(1 + count). Tip, distance and speed remain descriptive. The warehouse duration filter counts minute boundaries, which can include some trips shorter than 60 seconds.

## Treatment and comparison

`config/crz_zone_ids.json` is the explicit treatment crosswalk. A treated trip pickup is counted using its pickup zone. The `touches_crz` quality flag checks either endpoint but does not define the pickup outcome. The 38 configured IDs matched MTA dataset yfdc-w5jh. The panel covers 67 Manhattan zones observed in the study. Trips with both endpoints outside can still pass through the zone. A positive fee flags a possible crossing only. The endpoint table separates within-zone, inbound, outbound and outside trips by peak period and weekday status.

## Timing and estimator

Policy began January 5, 2025. January 2025 is excluded; pre is 2024 and post starts February 2025. Two-way fixed effects regress daily log pickups on treated-by-post with zone and date fixed effects. Standard errors cluster by taxi zone. Daily central-NYC mean temperature, precipitation, snowfall, and US federal-holiday flags enter as treated-zone interactions. Date effects absorb common daily shocks; these interactions allow different treated-zone responses.

The event study uses monthly bins relative to January 2025, omits December 2024 as the reference month, and excludes January 2025. A cluster-robust joint Wald test tests all pre-policy monthly lead coefficients together. Four fake policy dates inside 2024 provide placebo checks.

The primary comparison group is all other Manhattan zones in the data. Sensitivity models use (a) ten upper-Manhattan zones near the southern edge and (b) thirteen northern-Manhattan zones. Divergent signs indicate that conclusions depend on control selection.

## Assumptions and limitations

Interpretation requires parallel trends in the absence of treatment, no important spillovers into control zones, stable reporting and zone classification, and no confounding contemporaneous shock differentially affecting treated zones. Taxi records measure reported trips, not all vehicle traffic. Pickup zone is not a precise road-level measure of entry into the CRZ. The single-point weather series is not spatially differentiated, and federal holidays do not cover all events. Inference with a modest number of treated clusters can be unreliable; report this limitation.

The implementation reports diagnostics rather than treating them as assumption proofs. If the pre-period differs materially or placebos show comparable effects, describe the result as inconclusive.
