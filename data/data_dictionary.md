# Data dictionary

Paths are relative to the repository root. Empty CSV fields represent unavailable values. Numeric values in the EIA hourly fuel series are MWh per one-hour interval and therefore have the same numerical value in MW of interval-average power. The ERCOT audit reports paired one-hour values in MWh.

## Processed snapshots

| File in `data/processed/` | Grain and keys | Main fields |
|---|---|---|
| `eia_erco_balance.csv` | 58,343 ERCO hours, `timestamp_utc` | UTC hour-ending timestamp, EIA operating `data_date`, `hour_number`, system demand, generation and interchange in MW, optional generation by fuel, `source_file`. Study demand uses `demand_mw`. |
| `eia_erco_fuel.csv` | 116,684 records, `period,respondent,fueltype` | `value` and `value-units` from the API. `WND` and `SUN` supply the primary wind and solar series for the entire panel. |
| `eia_erco_subregion.csv` | 466,744 zone-hours, `timestamp_utc,subba` | Weather-zone `demand_mw`, source file and zone code. Early 2019 has major gaps. The extract retains 28,055 missing demand cells. |
| `openmeteo_weather.csv` | 437,760 rows, `timestamp_utc,zone` | Station identifier, `temperature_c`, `dewpoint_c`, `wind_speed_ms` and `precipitation_mm`. |
| `noaa_representative_stations.csv` | 677,488 station reports, multiple reports per site-hour | `timestamp_utc,zone,station`, composite strings `tmp_raw,dew_raw,wind_raw,precip_raw`, `report_type,quality_control`. Temperature and wind scaling and missing/quality code handling are in `code/independent_validation_weather_panel.py`. |
| `independent_validation_weather_panel.csv` | 436,943 overlapping site-hours, `zone,timestamp_utc` | Paired dry-bulb, dew point, wet bulb (°C) and wind (m/s), prefixed `noaa_` and `era_`. The legacy `era_` prefix denotes Open-Meteo's default historical product. Each metric uses its own finite paired count. |
| `independent_validation_ercot.csv` | 24 zone-hour pairs | `oper_day,hour_ending,utc_period,subba,ercot_zone`, official ERCOT and EIA values, and signed EIA-minus-ERCOT difference in MWh. |
| `eia_summary.json`, `study_panel_summary.json` | Summary metadata | Row counts, coverage, missingness and required fields in the original extracts. The legacy study summary says ERA5. The archived Open-Meteo URL parameters and manuscript specify the default product selection. |

## Study panel columns

`study_panel.csv` contains 54,689 rows and 61 columns. The range is 2019-06-01 00:00 through 2025-08-27 23:00 UTC. The join produced 54,720 hourly rows before the complete-case filter. The analysis keeps the UTC hour-ending label from EIA and obtains the local timestamp in America/Chicago, including daylight saving time.

| Column or pattern | Unit | Definition |
|---|---|---|
| `timestamp_utc` | UTC | Unique hourly record key. |
| `demand_mw,wind_mw,solar_mw` | MW | System load from the balance snapshot and generation from the fuel API. |
| `zone_{code}_demand_mw` | MW | EIA demand for each of the eight weather zones. |
| `temperature_c_{code},dewpoint_c_{code},wetbulb_c_{code}` | °C | Site temperature, dew point and computed wet-bulb temperature. Relative humidity from temperature and dew point is clipped to 1–100% before Stull's calculation. |
| `precipitation_mm_{code},wind_speed_ms_{code}` | mm, m/s | Site precipitation and 10 m wind speed. |
| `tmp_c,dew_c,wetbulb_c,wind_speed_mps,precip_mm` | °C, °C, °C, m/s, mm | Arithmetic means across available site values at each hour. Wet bulb is calculated at each site before aggregation. |
| `R_mw` | MW | Residual demand proxy `demand_mw - wind_mw - solar_mw`. |
| `local_timestamp,local_hour,local_date` | America/Chicago | Local timestamp, integer hour 0–23 and local calendar date. Local month and year are derived from that timezone. |

Complete-case selection requires system demand, wind, solar, system wet bulb and all eight zone demands. Forward changes `delta_*` use elapsed UTC time and require consecutive hourly rows across each 1-, 3- or 4-hour window. `stress` or downward pressure is the negative signed residual ramp, including when that number is negative. `stress_dw` subtracts only wind and `demand_stress` is negative demand change. Lower and upper bounds are 95% intervals. Block p-values use valid repetitions only, so a reported zero is attainable with finite resampling.

## Analysis keys and parameter provenance

- Observation sample frequency is one row per system hour. Observational thresholds are fit using the first 60% of sorted local dates, before 2023-02-27. The warm-season evening definitions are local May–September, 18:00–20:00 inclusive, wet bulb at or above the warm-evening training P90 (~24.251624 °C), wind output at or below training month-by-hour P20 (whole-training P20 fallback). Main contrasts use all eligible dates and 2,998 three-hour windows, 33 event and 2,965 comparison. Median, mean and P10 station winds are computed across stations at the origin. Within-specification z-scores use `ddof=0`. Station wind dispersion uses the sample cross-sectional SD and IQR in m/s. Positive renewable gain is measured over the outcome window and scaled to GW.
- The figure and table JSON keys `hc3` / `hc3_month_hour` and `date_cluster` refer to covariance choices in month-by-hour fixed-effect models. Year effects are stated in the model key. Conditional local-date blocks center outcomes within each original month-by-hour group before resampling. Group means and the FE coefficient have distinct formulas. Original and conditionally adjusted intervals remain available. System requests 1,000 local-date draws (seed 42; robustness specification index offsets from 43; adjusted draws add 17). Zone removals use 3,000 draws with seeds 1700–1707 in `zone_followup.py`. Component, bound and NOAA replacement draws use 3,000 with the seeds in the corresponding scripts. Timing diagnostics disclose parameters in their own output.
- Prediction rows use `timestamp_utc,model,y,prediction,compound`, where target and prediction are MW, and `compound` is the threshold-state indicator. The benchmark constructs the previous-week ramp and other lag features by panel-row shifts. Near missing hours, 168 rows can span more than 168 UTC hours. The 29-feature list, exact wind thresholds and UTC split are in `results/archived/method/method_comparison.json`. `ablation_comparison.json` contains the formal ablation configuration and scores. The paired date audit uses seed 42 and 1,200 UTC-date draws and sign permutations, with equal weight for each UTC date. Its CSV gives row-wise absolute-error differences, positive when the comparator's error is larger.
