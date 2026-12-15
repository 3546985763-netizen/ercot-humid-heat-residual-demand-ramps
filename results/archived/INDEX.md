# Result provenance

The original result snapshots preserve the values and any old path strings as recorded. Those strings document the historical environment. Repository scripts compute their actual input and output paths from the delivered files.

## Results used in the manuscript

| Directory | Provenance and scope |
|---|---|
| `method/` | `method_comparison.json` and `method_predictions.csv` are the common-sample benchmark and saved test predictions, including five benchmark-run ablations. Main Table 1 uses the six classics and WSGRS from this run. `ablation_comparison.json` and `ablation_predictions.csv` are a separate formal ablation with max iteration argument 220, used for Main Table 2. The complete-model test MAEs are 1,274.505 and 1,274.590 MW respectively. Table S1 B takes each subgroup from its own run. S1 A and the temporal CSV use the benchmark predictions, including its ablation variants. The original temporal audit's comparison strings say “WSGRS minus”; the underlying statistic is comparator absolute error minus WSGRS absolute error. |
| `observational/main_effects/` | Final RQ2 point estimates and bootstrap intervals and RQ3 direct zone comparisons. The original gate-replacement result remains inside `main_effects.json` at `main.wsgrs_gate_off_test`. It used 3 compound and 718 comparison hours, 862 valid draws and an event-minus-comparison predicted pressure difference of 144.734 MW. |
| `observational/robustness/` | Final system robustness results, with both signs and both block methods in JSON. The CSV is a narrower summary. The historical key `weather_lag_plus1` uses `shift(1)` to read the previous panel row; `weather_lag_minus1` reads the next row. |
| `observational/deepening/` | Manuscript decompositions, leave-one-zone-out, year sensitivity, wind equivalence, moderation and candidate results. `mechanism_results.json` is the full output, including specifications absent from the condensed CSV. |
| `observational/independent_validation_*.json` | Weather agreement and ERCOT checks. The original ERCOT comparison retrieved EIA data via the subregion API. The offline rerun checks the same fixture against the shipped EIA flat-file extract. |
| `research_records/` | Research records used to trace the manuscript and plotting specification. They preserve historical naming and provisional interpretations. Use the two TeX sources and the reproduction report for the final paper mapping. |

The stored prediction CSVs, feature/threshold JSON, model diagnostic outputs and estimator code are the available model artifacts. The working forecast code writes predictions and metrics. No fitted estimator checkpoint was located.

## Exploratory and earlier versions

The root-level historical `main_effects.json/csv`, `zone_contributions.csv` and `figures/` in `exploratory/` come from `code/core_idea_analysis.py`. That workflow uses a different threshold-fitting and analysis scope and also refits a model. The final RQ2/RQ3 analyses use `code/main_effect_robustness.py` and `code/deepening/zone_followup.py`.

`threshold_exploration.*` comes from `code/explore_event_thresholds.py`. `independent_validation_openmeteo.*` is the two-day Houston weather comparison from `code/independent_validation_openmeteo.py`. `independent_validation_counterfactual.*` and `wsgrs_counterfactual_predictions.csv` preserve the separate low-wind feature perturbation and the initial model-control predictions from `code/independent_validation_counterfactual.py` and `code/core_idea_analysis.py`. `mechanism_key_effects.csv` is an earlier condensed table. `early_plots/` and `early_figure_inputs/` preserve earlier RQ2/RQ3 presentations. The final RQ2 Figure S2 plots the conditionally adjusted point estimate and interval from the JSON. This includes the previous- and next-hour labels associated with the implemented row shifts.

These exploration files can inform provenance and sensitivity. The default reproduction workflow uses the manuscript sources in `results/paper/` and the specified final analysis outputs.
