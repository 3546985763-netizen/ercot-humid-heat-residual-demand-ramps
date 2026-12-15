# ERCOT evening residual-demand ramps under humid heat and low wind output

[中文说明](readme_cn.md) · [Reproduction report](reproduction_report.md)

## 1. Study and deliverables

This study pairs ERCOT electricity records with weather at eight representative sites. It examines the three-hour change in demand after subtracting wind and solar generation, with a focus on warm-season evenings that are both humid-hot and low in wind output. It includes the retrospective WSGRS forecasting benchmark (RQ1), the observed system contrast (RQ2), weather-zone contributions (RQ3), supply and demand decomposition (RQ4), and interactions with wind and other mitigation candidates (RQ5).

The repository provides the fixed research snapshots, analysis and plotting code, the two manuscript sources, their original figures, and the outputs of the reproduction check. The main observational sample has 2,998 windows, including 33 compound hours. The conditionally adjusted downward pressure difference is 2,499.452 MW, with a 95% local-date block interval of [694.324, 4,061.856] MW. The unadjusted date-block interval spans zero. Solar generation change is the largest component with years pooled. Its interval spans zero after year adjustment. The warm-season median wind interaction is −350.353 MW per SD, with a local-date clustered interval of [−637.292, −63.414]. The archive includes sparse, directionally mixed and unsupported specifications.

## 2. Repository layout

```text
.
├── readme.md
├── readme_cn.md
├── requirements.txt
├── reproduction_report.md
├── data/
│   ├── raw/                          Provider snapshots and ERCOT fixture
│   ├── processed/                    Frozen extracts, study panel and paired measurements
│   ├── data_dictionary.md
│   ├── sources.md
│   └── snapshot_sha256.txt
├── code/
│   ├── reproduce.py                  Stage runner
│   ├── repo_paths.py                 Repository paths
│   ├── download_*.py                 Source extractors and optional downloads
│   ├── build_study_panel.py          UTC joins and wet-bulb calculations
│   ├── main_effect_robustness.py      System and descriptive zone estimates
│   ├── independent_validation_*.py    Measurement and prediction audits
│   ├── method_experiment.py          WSGRS and six classical methods
│   ├── run_ablation.py                Formal WSGRS ablation
│   ├── rerun_gate_diagnostic.py        Optional WSGRS gate replacement
│   ├── deepening/                    Leave-one-out, decomposition and interactions
│   ├── solar_timing_check.py          Follow-up on the S5 timing note
│   ├── paper_tables.py               Table exports and printed-precision checks
│   ├── compile_manuscripts.py         Optional XeLaTeX build
│   └── figures/                      Editable recipes, input mapping and plot specification
└── results/
    ├── archived/
    │   ├── method/                   Historical scores, predictions and temporal audit
    │   ├── observational/            Original final statistical outputs
    │   ├── exploratory/              Earlier diagnostics and outputs
    │   └── research_records/          Supporting study notes
    ├── paper/
    │   ├── main.tex
    │   ├── supplementary_material.tex
    │   ├── figure_inputs/             Seven localized figure CSVs
    │   └── figures/                   Twelve cited source PDFs
    └── reproduced/
        ├── prepared/                  Regenerated data extracts and panel
        ├── analysis/                  Regenerated observational results and measurement pairs
        ├── audit/                     Recomputed metrics using saved predictions
        ├── figure_inputs/             Regenerated localized figure inputs
        ├── figures/                   Regenerated figures
        ├── tables/                    Archived and rerun numeric tables and differences
        └── manuscripts/               Optional compiled manuscript PDFs
```

See [archive provenance](results/archived/INDEX.md) for historical versions and [data dictionary](data/data_dictionary.md) for keys, units, sample rules and seeds.

## 3. Environment and installation

Use Python 3.12. The check used Python 3.12.3 on Linux x86-64 and the dependency versions in `requirements.txt`. It ran on a CPU. The plotting code uses Matplotlib's Agg backend. Provide the AR PL SungtiL GB font for Chinese figures, available as `fonts-arphic-gbsn00lp` on Debian and Ubuntu. Matplotlib supplies DejaVu Sans. Optional manuscript compilation uses XeLaTeX with the Chinese TeX Live language bundle, commonly `texlive-xetex` and `texlive-lang-chinese` on Debian and Ubuntu. The rerun uses several hundred MB of additional disk space on top of approximately 1.7 GiB of data. WSGRS training uses scikit-learn on the CPU and requires the study panel. There are no external model weights.

Run from the repository root in a Bash-compatible shell.

```bash
mkdir -p .cache/tmp
export TMPDIR="$PWD/.cache/tmp"
export PIP_CACHE_DIR="$PWD/.cache/pip"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://pypi.org/simple -r requirements.txt
python -m pip check
```

## 4. Data sources and preparation

| Provider | Delivered inputs | Coverage and use |
|---|---|---|
| EIA Form EIA-930 balance and subregion flat files | `data/raw/eia/` | 2019–2025 six-month files, reduced to ERCO. The extracts contain 58,343 system hours and 466,744 zone-hours. [EIA-930](https://www.eia.gov/electricity/930-content/about.html) |
| EIA Form EIA-930 fuel-type API | `data/raw/eia_api/` | ERCO hourly WND and SUN, January 2019 to August 2025. Hourly MWh values represent the same numerical interval-average MW. [EIA Open Data](https://www.eia.gov/opendata/) |
| Open-Meteo Historical Weather API | `data/raw/openmeteo/` | Eight sites, June 2019 through August 2025, 437,760 station-hours. The historical API selected its default reanalysis product. Use 2 m temperature and dew point, 10 m wind, and precipitation. [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) |
| NOAA NCEI Global Surface Hourly | `data/raw/noaa/` | Eight stations and seven annual requests per station, 2019–2025. NOAA–Open-Meteo overlap is 436,943 site-hours and 436,674 valid wet-bulb pairs. [NCEI C00532](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc%3AC00532) |
| ERCOT Actual Loads of Weather Zones Display | `data/raw/ercot_official_20241231_sample.csv` | Three CST hour-ending rows for 2024-12-31, paired to EIA UTC 07:00–09:00 across eight zones. [ERCOT daily display](https://www.ercot.com/content/cdr/html/20241231_actual_loads_of_weather_zones.html) |

The UTC hour-ending labels align EIA load and generation with local dates and hours in America/Chicago. Early 2019 zone-demand gaps motivate the June start. Joining the five primary series and removing incomplete hours leaves 54,689 rows and 61 columns, from 2019-06-01 to 2025-08-27 UTC. The key fields are `timestamp_utc`, `demand_mw`, `wind_mw`, `solar_mw`, `R_mw`, `wetbulb_c`, eight zone demand fields and eight sets of weather fields. `R = D - W - S`, the signed ramp is `R(t+h) - R(t)`, and downward pressure is its negative. Each forward window must contain consecutive hours. Observational thresholds use the first 60% of local dates. The main exposure is May–September at 18:00–20:00 local time, wet bulb ≥ training warm-evening P90 (~24.25 °C) and wind output ≤ training month-by-hour P20.

The delivered snapshots suffice for the offline workflow. Run `sha256sum -c data/snapshot_sha256.txt` to check their integrity. For missing source files only, use the following opt-in downloads. Set `EIA_API_KEY` in the shell for a live fuel or subregion API request. The first three scripts read any existing captures and place missing downloads in their respective `data/raw/` subdirectories. The last command uses the shipped ERCOT fixture and retrieves the EIA side through the live subregion API. The default audit uses the shipped EIA flat-file extract. See the [source and access notes](data/sources.md) for exact names, dates, citation and reuse conditions.

```bash
python -B code/download_and_build_data.py --download
python -B code/download_fuel_api.py --download
python -B code/download_openmeteo_panel.py --download
python -B code/independent_validation_ercot.py --live-eia
```

## 5. Reproduction commands

The complete observational workflow reads the raw snapshots, rebuilds the panel, reruns RQ2–RQ5, re-scores saved method predictions, and generates the paper's plots and numeric table exports.

```bash
python -B code/reproduce.py all
```

For a staged run, use the following sequence. Omit `--rebuilt` from `analyze` and `audit` to use the shipped processed snapshots and skip `prepare`. `figures` and `tables` without `--rerun-results` read the historical paper inputs and statistical outputs. Optional `compile` uses the regenerated figures.

```bash
python -B code/reproduce.py prepare
python -B code/reproduce.py analyze --rebuilt
python -B code/reproduce.py audit --rebuilt
python -B code/reproduce.py figures --rerun-results
python -B code/reproduce.py tables --rerun-results
python -B code/reproduce.py compile
```

| Stage | Reads | Writes under `results/reproduced/` |
|---|---|---|
| `prepare` | `data/raw/` | `prepared/` with EIA and NOAA extracts, Open-Meteo station CSV, study panel and summary |
| `analyze` | `prepared/` or `data/processed/` | `analysis/` with system, validation, and zone/mechanism/mitigation outputs, including the newly paired NOAA table |
| `audit` | Study panel and `results/archived/method/method_predictions.csv` | `audit/` with common-sample scores, UTC-date paired errors and row-level error differences |
| `figures` | Frozen plot CSVs and JSON or rerun observational estimates, plus the archived S1 audit | `figure_inputs/` when using rerun estimates and `figures/{localized,supplementary}/` with twelve PDFs and localized SVG/PNG exports |
| `tables` | Manuscript LaTeX, archived method outputs, and archived or rerun statistical estimates | `tables/{archived,rerun}/` with T1–T5 and S1–S8 as CSV, plus `differences.csv` |
| `compile` | Manuscripts and regenerated PDFs | `manuscripts/main.pdf` and `manuscripts/supplementary_material.pdf` |

## 6. Find the paper's results

In the table below, statistical filenames are relative to `results/archived/observational/` unless a different path is given. Rerun versions have the same names under `results/reproduced/analysis/`. The two LaTeX files preserve the paper tables and their captions. A full mapping of inputs, scripts, commands and check outcomes is in the [reproduction report](reproduction_report.md).

| Paper location | Statistical source | Paper figure or supporting data |
|---|---|---|
| Main Tables 1–2, RQ1 | `results/archived/method/{method_comparison,ablation_comparison}.json` | Separate benchmark and ablation predictions in the same directory |
| Table S1 A, Figure S1 | `results/archived/method/independent_validation_temporal.json` | `sup_temporal_audit.pdf` and per-hour error differences |
| Table S1 B–C | Benchmark and ablation JSON, plus `main_effects/main_effects.json` → `main.wsgrs_gate_off_test` | Retained model and gate results |
| Main Table 3, Table S2, Figure S2 | `main_effects/main_effects.json`, `robustness/robustness.json` | `sup_system_robustness.pdf` |
| Table S3 and Figure S3 | `independent_validation_weather_panel.json`, `independent_validation_ercot.json` | `rq2_validation_weather.pdf`, `rq2_validation.csv` and the two paired CSVs |
| Main Figure 1, Table S4 and Figure S4 | `main_effects/zone_contributions.csv`, `deepening/zone_followup.json` | `rq3_zone_contributions.pdf`, `rq3_leave_one_out.pdf`, `rq3_main.csv`, `rq3_robustness.csv` |
| Main Table 4 and Figure 2, Tables S5–S6 and Figures S5–S6 | `deepening/{mechanism_results,mechanism_sensitivity,mechanism_noaa_validation,path_attenuation,zone_followup}.json` | `rq4_component_paths.pdf`, `rq4_main.csv`, `sup_formation_bounds.pdf`, `sup_solar_sensitivity.pdf` |
| Main Table 5 and Figure 3, Table S7 and Figures S7–S8 | `deepening/{moderation_cluster,moderation_noaa_validation,mechanism_results,mechanism_sensitivity,mitigation_followup}.json` | `rq5_wind_moderation.pdf`, `rq5_wind_robustness.pdf`, `rq5_noaa_validation.pdf`, `rq5_{main,robustness,validation}.csv` |
| Table S8, Figure S9 | `deepening/mitigation_followup.json` | `sup_mitigation_candidates.pdf` |

Figure PDFs are under `results/paper/figures/{localized,supplementary}/`. The seven CSVs are in `results/paper/figure_inputs/`. Code in `code/figures/` redraws the PDF plots from statistical values and editable specifications.

## 7. WSGRS and retained method outputs

The data input is `data/processed/study_panel.csv`. The forecast study retains 54,598 rows with continuous three-hour targets, uses a 60/20/20 split by sorted UTC dates, and reports 10,919 validation and 10,759 test hours on the common sample. The test starts on 2024-05-29 UTC. There are four and three compound evaluation hours. The 29 features, thresholds, split metadata and scores are in `results/archived/method/method_comparison.json`. `code/method_experiment.py` specifies the six baselines and the ridge-plus-two-residual-model design. WSGRS uses seed 42, seed 43 for its second expert, a 30-hour event minimum, and a logistic gate with coefficients 1.2, 0.00015 and 0.8. The 26 compound training hours triggered full-sample fitting of both residual models. The formal ablation uses `--max-iter 220` and its separate result files. Saved predictions, scores, and gate and low-wind diagnostic outputs are retained. The original scripts leave fitted estimators in memory, and the workspace contained no serialized checkpoints.

This check reused the archived WSGRS, baseline, ablation and model-control outputs. The audit stage recomputes scores and paired uncertainty from saved predictions without refitting. The following are separate, optional training entry points. They were not run during this check.

```bash
python -B code/reproduce.py benchmark
python -B code/reproduce.py ablation
python -B code/reproduce.py gate
```

These commands write under `results/reproduced/method/`. The archived feature `ramp_lag1` includes `R(t+2)`, and some target windows cross UTC split boundaries. The implementation obtains the previous-week feature by shifting 168 panel rows, so data gaps can make the elapsed time longer than 168 hours. These scores describe retrospective evaluation. The manuscript's association and decomposition results come from observed demand and generation.

## 8. Check outcomes and limits

The six primary extracts and panel CSVs rebuilt byte-for-byte. The observed results were checked at manuscript precision. S5 D's all-components regression yields a coefficient at floating-point zero, with small platform-dependent residuals and a different associated p-value. Both archived and rerun numbers are retained. The S5 prose claim about a one-hour solar exposure shift lacks a matching executable specification in the research records. Running the two documented event-shift conventions gives different estimates. Both diagnostics and the original text are retained. Figure values and uncertainty intervals come from the archived or rerun statistical records. Localized figure exports can differ in layout and PDF serialization. The main model training, benchmark, formal ablation and gate replacement were archived only. Storage, demand response and ancillary services lack aligned operational records and were unestimated.

Cite the manuscript and the original data providers, following [data source and reuse notes](data/sources.md). Project code licensing remains to be specified by the rights holder before public release.
