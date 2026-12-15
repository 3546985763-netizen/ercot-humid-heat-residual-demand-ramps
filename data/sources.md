# Data sources and access

The local snapshots come from the research workspace. The data inventory records acquisition on 2026-11-30 in Asia/Shanghai. Source response dates, when recorded, remain in the JSON files. From the repository root, `sha256sum -c data/snapshot_sha256.txt` verifies all bundled raw and processed files. Later server releases can revise historical records.

| Provider and citation | Delivered files | Fields, coverage and access |
|---|---|---|
| U.S. Energy Information Administration, *Hourly Electric Grid Monitor (Form EIA-930)* | `raw/eia/EIA930_BALANCE_{year}_{half}.csv` and `raw/eia/EIA930_SUBREGION_{year}_{half}.csv` | 28 public half-year CSVs for 2019–2025, including the latter half of 2025. `half` is `Jan_Jun` or `Jul_Dec`. Retain `ERCO`, official UTC hour-ending labels and the relevant demand fields. The extracts are filtered to ERCOT operating dates 2019-01-01 through 2025-08-27. [EIA-930 documentation](https://www.eia.gov/electricity/930-content/about.html), [file list](https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_File_List_Meta.csv), [reuse and acknowledgment](https://www.eia.gov/about/copyrights_reuse.php) |
| U.S. Energy Information Administration, Form EIA-930 hourly generation by fuel | `raw/eia_api/fuel_{WND,SUN}_{YYYYMMDD}_{YYYYMMDD}.json` | 28 captures for `ERCO`, half-year chunks from 2019-01-01 to 2025-08-27 UTC. Use `period`, `respondent`, `fueltype`, `value` and `value-units`. Use a registered `EIA_API_KEY` to replace missing responses via the API. [EIA Open Data](https://www.eia.gov/opendata/), [fuel endpoint](https://api.eia.gov/v2/electricity/rto/fuel-type-data/data/) |
| Open-Meteo, *Historical Weather API* | `raw/openmeteo/{zone}_{station}_2019-06-01_2025-08-27.json` | Eight fixed sites, hourly UTC, 2 m dry-bulb and dew point in °C, 10 m wind in m/s, precipitation in mm. Requests used the default historical product selection. Source output is attributed to Open-Meteo under CC BY 4.0. The research converted response arrays to CSV, computed wet-bulb temperature and aggregated the sites. The free API service has noncommercial use and rate conditions. [Historical Weather API and upstream providers](https://open-meteo.com/en/docs/historical-weather-api), [Open-Meteo terms](https://open-meteo.com/en/terms), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| NOAA National Centers for Environmental Information (2001), *Global Surface Hourly*, C00532, subset of eight ERCOT representative stations, 2019–2025, accessed 2026-11-30 (Asia/Shanghai) | `raw/noaa/{zone}_{station}_{year}.json` | 56 Global Hourly responses, nominal request range 2019-01-01 to 2025-08-27, with multiple reports within some hours. Retain `DATE`, `TMP`, `DEW`, `WND`, `AA1`, `REPORT_TYPE` and `QUALITY_CONTROL`. The study reduces the relevant observations to site-hour medians. [NCEI catalog and use constraints](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc%3AC00532), [data service](https://www.ncei.noaa.gov/access/services/data/v1) |
| Electric Reliability Council of Texas (2024), *Actual Loads of Weather Zones Display*, operating date 2024-12-31 | `raw/ercot_official_20241231_sample.csv` | Study transcription of the 01:00, 02:00 and 03:00 CST hour-ending values. This three-row fixture includes the source URL. The public HTML can be used to place the same three rows under the same header and filename if the fixture is missing. Preserve the source's notices and terms when redistributing ERCOT website material. [ERCOT daily display](https://www.ercot.com/content/cdr/html/20241231_actual_loads_of_weather_zones.html), [website terms](https://www.ercot.com/help/terms) |

`raw/noaa_houston_20240701_02.json` and `raw/openmeteo_houston_20240701_02.json` support the exploratory two-day comparison. The final manuscript's weather comparison uses the eight-site snapshots.

## Representative sites and weather-zone codes

| EIA | ERCOT display | NOAA station | Requested latitude | Requested longitude |
|---|---|---|---:|---:|
| COAS | COAST | 72243012960 | 29.98438 | −95.36072 |
| EAST | EAST | 72244813972 | 32.359 | −95.404 |
| FWES | FAR_WEST | 72270023044 | 31.812 | −106.377 |
| NRTH | NORTH | 72259003927 | 32.897 | −97.022 |
| NCEN | NORTH_C | 72256013959 | 31.618 | −97.228 |
| SCEN | SOUTH_C | 72254013904 | 30.183 | −97.680 |
| SOUT | SOUTHERN | 72251012924 | 27.773 | −97.513 |
| WEST | WEST | 72263023034 | 31.352 | −100.495 |

These are fixed point samples. The API may assign a nearby reanalysis grid cell, whose coordinates appear in the response. The manuscript credits Open-Meteo, EIA, NOAA NCEI and ERCOT in its bibliography. The wet-bulb calculation follows Stull (2011), DOI 10.1175/JAMC-D-11-0143.1. [Stull (2011)](https://doi.org/10.1175/JAMC-D-11-0143.1)

To prepare the ERCOT fixture manually, write the CSV header below, keep the three 2024-12-31 records labeled `0100`, `0200` and `0300` with their original zone values, and set `source_url` to the daily display. Preserve the operating date as ISO `2024-12-31`.

```csv
oper_day,hour_ending,COAST,EAST,FAR_WEST,NORTH,NORTH_C,SOUTHERN,SOUTH_C,WEST,TOTAL,source_url
```
