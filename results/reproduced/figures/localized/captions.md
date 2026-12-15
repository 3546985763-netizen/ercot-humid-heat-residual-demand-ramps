## rq2_validation_weather

RQ2 independent measurement validation. NOAA Global Hourly and Open-Meteo ERA5 overlap for 436,943 station-hours. Wet-bulb, temperature and dew-point Pearson correlations are 0.987, 0.976 and 0.982. Wind-speed correlation is 0.724. Wet-bulb P90 event Jaccard is 0.614 against the reported 0.60 check. ERA5 assimilates observations, so this is alternative-measurement validation rather than an independent outcome replication.

## rq3_zone_contributions

RQ3 main analysis. Bars show event minus non-event stress contributions for the eight ERCOT weather zones in the 2,998-record evening panel. NORTH_C contributes +322.952 MW and COAST +144.165 MW, while other zones are smaller or mixed in direction. The displayed Welch p values are zone-wise diagnostics. Event and non-event counts are 33 and 2,965.

## rq3_leave_one_out

RQ3 robustness analysis. Each row removes one weather zone demand-change contribution and recomputes the system stress association. Condition-adjusted date-block estimates range from 2,339.107 to 2,527.167 MW, and every 95% interval remains above zero. This supports a multi-zone contribution rather than single-zone necessity.

## rq4_component_paths

RQ4 main mechanism analysis. Condition-adjusted date-block contrasts compare future demand, wind and solar changes between compound-state and non-event observations. Solar change is positive across the shorter, main and longer windows, with estimates 1,129.191, 2,071.494 and 2,054.717 MW. Demand and wind intervals include zero in every window. The reported decomposition attributes approximately 83% of the adjusted stress contrast to the solar path, 13% to demand and 4% to wind, but these shares are algebraic path contributions rather than causal mediation effects.

## rq5_wind_moderation

RQ5 main mitigation analysis. In the 24,093-record warm-season panel, the high-wet-bulb by spatial-wind interaction is negative for median, mean and lower-quantile wind summaries. HC3 estimates are −350.353, −231.732 and −273.820 MW per SD. Date-clustered intervals are wider, with the median summary remaining below zero while the mean and lower-quantile intervals cross zero.

## rq5_wind_robustness

RQ5 robustness analysis. Date-clustered interaction estimates remain negative for all shorter-window specifications and for the main-window median summary. Longer windows and alternate summaries have wider intervals that cross zero. The pattern supports a protective direction with precision limited by the sparse compound-state setting.

## rq5_noaa_validation

RQ5 independent measurement validation. Replacing the original weather measures with NOAA Global Hourly data gives an HC3 interaction estimate of −407.244 MW per SD with 95% CI [−545.727, −268.760], and a date-clustered interval [−614.103, −200.384]. The residual-stress outcome remains the EIA-derived measure, so this validates measurement replacement rather than a fully independent outcome analysis.
