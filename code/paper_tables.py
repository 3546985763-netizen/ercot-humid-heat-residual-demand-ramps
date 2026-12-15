"""Export the values for all thirteen manuscript tables and check printed precision."""
import argparse
import csv
import json
import math
import re

from repo_paths import ANALYSIS, ARCHIVED, REPRODUCED, ROOT

PAPER = ROOT / "results" / "paper"
MODELS = ["WSGRS", "SeasonalNaive", "Ridge", "RandomForest", "ExtraTrees", "HistGradientBoosting", "KNN"]
ABLATIONS = ["WSGRS", "WSGRS_no_gate", "WSGRS_no_interaction", "WSGRS_no_residual", "WSGRS_no_lag", "WSGRS_hard_gate"]
ZONES = ["COAS", "EAST", "FWES", "NCEN", "NRTH", "SCEN", "SOUT", "WEST"]
NUMBER = re.compile(r"(?<![\w])(?:<\s*)?[-+]?\d[\d,]*(?:\.\d+)?(?:\\times\s*10\^\{[-+]?\d+\})?")
HEADERS = {"模型", "消融设定", "统计量", "候选路径", "候选条件", "比较对象", "对照", "规格",
           "区", "天气区", "移除区", "窗口", "测量", "结果口径和窗口", "代理量"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def values(record, keys):
    return [record[k] for k in keys.split()]


def hc(record):
    return values(record, "coefficient se_hc3 ci_low ci_high p_two_sided")


def block(record):
    return values(record, "estimate p_two_sided ci_low ci_high")


def regression(record, coef):
    return values(record, f"{coef} se ci_low ci_high p")


def welch(record):
    return values(record, "difference_event_minus_nonevent p_two_sided")


def contrast(row, outcome, section):
    n = values(row, "n_event n_nonevent")
    result = row[outcome]
    if section == "regression":
        return n + welch(result["descriptive_welch"]) + hc(result["hc3_month_hour"])
    return n + block(result["date_block_bootstrap"]) + block(result["cell_adjusted_date_block_bootstrap"])


def benchmark(metrics, names, subgroup=False):
    lookup = {(row["model"], row["split"]): row for row in metrics}
    for model in names:
        val, test = (lookup[model, split] for split in ("validation", "test"))
        if subgroup:
            yield values(val, "compound_MAE") + values(test, "compound_MAE") + values(val, "compound_RMSE") + values(test, "compound_RMSE")
        else:
            yield values(val, "MAE RMSE R2") + values(test, "MAE RMSE R2")


def table_values(observed, temporal):
    method = ARCHIVED / "method"
    saved_main = read(ARCHIVED / "observational/main_effects/main_effects.json")
    main_file = read(observed / "main_effects/main_effects.json")
    main = main_file["main"]
    deep = observed / "deepening"
    main_windows = read(deep / "mechanism_results.json")
    components = main_windows["component_contrasts"]
    demand_bounds = main_windows["demand_persistence_refutation"]
    wind_bounds = main_windows["wind_equivalence"]
    zone_leave = read(deep / "zone_followup.json")["rows"]
    year = read(deep / "mechanism_sensitivity.json")
    solar_noaa = read(deep / "mechanism_noaa_validation.json")
    wind_obs = read(deep / "moderation_cluster.json")["rows"]
    wind_year = year["moderation"][0]
    wind_noaa = read(deep / "moderation_noaa_validation.json")
    mitigation = read(deep / "mitigation_followup.json")["rows"]
    comparison = read(method / "method_comparison.json")["metrics"]
    ablation = read(method / "ablation_comparison.json")["metrics"]
    ablation_rows = list(benchmark(ablation, ABLATIONS))
    paired = {r["comparison"].split(" minus ")[1].removesuffix(" absolute error"): r
              for r in read(temporal)["paired_block_bootstrap"]}
    gate = saved_main["main"]["wsgrs_gate_off_test"]["delta_stress"]
    gate_block = gate["date_block_bootstrap"]
    lead = components[1]
    main_wind = next(r for r in wind_obs if r["outcome"] == "stress" and r["horizon"] == 3)
    primary_mitigation = {r["buffer"]: r["date_cluster"] for r in mitigation if r["threshold"] == "P90_P20" and r["horizon"] == 3}

    signed = [main[k] for k in ("stress", "signed_ramp")]
    d = [r["descriptive_welch"] for r in signed]
    h = [r["hc3_month_hour"] for r in signed]
    b = [r["cell_adjusted_date_block_bootstrap"] for r in signed]
    sys_main = [[r[k] for r in d] for k in ("event_mean", "nonevent_mean", "difference_event_minus_nonevent", "p_two_sided")]
    sys_main += [[value for r in h for value in values(r, keys)]
                 for keys in ("coefficient se_hc3", "ci_low ci_high", "p_two_sided")]
    sys_main += [[value for r in b for value in values(r, keys)]
                 for keys in ("estimate", "ci_low ci_high", "p_two_sided")]
    system = [main, *read(observed / "robustness/robustness.json")["rows"]]

    weather = read(observed / "independent_validation_weather_panel.json")
    weather_zones = {r["zone"]: r for r in weather["by_zone"]}
    met = [values(r[field], "n mae pearson_r") + ([r["wetbulb_p90_jaccard"]] if field == "wetbulb_c" else [])
           for r in [weather["aggregate"], *(weather_zones[z] for z in ZONES)]
           for field in ("wetbulb_c", "temperature_c", "dewpoint_c", "wind_speed_ms")]
    ercot = read(observed / "independent_validation_ercot.json")["sample"]
    zone_direct = {row["zone"]: row for row in main_file["zone_contributions"]}
    direct = [values(zone_direct[z], "stress_event_mean_mw stress_nonevent_mean_mw stress_difference_mw")
              + [100 * zone_direct[z]["share_of_sum_zone_difference"], zone_direct[z]["p_welch"]] for z in ZONES]
    leave = [values(r, "n n_event") + hc(r["hc3"]) + block(r["cell_date_block"]) +
             values(r["cell_date_block"], "n_boot") for r in zone_leave]
    path_a = [[r["event_n"], r["event_n"] + r["nonevent_n"]] + welch(r[k]["welch"]) +
              hc(r[k]["hc3_month_hour"]) + block(r[k]["cell_adjusted_date_bootstrap"])
              for r in components for k in ("delta_demand", "delta_wind", "delta_solar", "signed_residual_ramp", "stress")]
    path_b = [values(r["hc3_year_fe"], "n n_dates") + regression(r["hc3_year_fe"], "coef") +
              regression(r["date_cluster_year_fe"], "coef") for r in year["components"]]
    attenuation = read(deep / "path_attenuation.json")
    path_d = [[r["event_coef_mw"], attenuation["n"], attenuation["n_event"], *values(r, "se ci_low ci_high p")]
              for r in attenuation["models"]]
    bounds = [[r["event_n"], r["hc3"]["n"]] + hc(r["hc3"]) + block(r["cell_adjusted_date_block"]) for r in demand_bounds]
    bounds += [[r["n_event"], r["n_event"] + r["n_nonevent"]] + hc(r["hc3_month_hour"]) +
               block(r["cell_adjusted_date_bootstrap"]) for r in wind_bounds]
    wind_specs = [values(r, "n n_high_wetbulb n_dates") + regression(r["HC3"], "coef_mw_per_sd") +
                  regression(r["date_cluster"], "coef_mw_per_sd") for r in wind_obs]
    wind_specs += [values(r, "n n_high_wetbulb interaction_coefficient_mw_per_sd se_hc3 ci_low ci_high p_two_sided")
                   for r in main_windows["moderation"] if r["role"] == "evening_boundary"]
    wind_specs.append(values(wind_year["hc3_year_fe"], "n n_high_wetbulb n_dates") +
                      regression(wind_year["hc3_year_fe"], "interaction_coef_mw_per_sd") +
                      regression(wind_year["date_cluster_year_fe"], "interaction_coef_mw_per_sd"))
    wind_specs.append(values(wind_noaa, "n n_high_wetbulb") + regression(wind_noaa["HC3"], "coef_mw_per_sd") +
                      regression(wind_noaa["date_cluster"], "coef_mw_per_sd"))
    mitigation_order = ("net_vre_gain", "wind_gain", "station_wind_sd", "station_wind_iqr")
    def buffer_order(row):
        proxy = row["buffer"].rsplit("_", 1)[0] if row["buffer"][-1].isdigit() else row["buffer"]
        group = min(mitigation_order.index(proxy), 2)
        threshold = ("P90_P20", "P80_P20", "P95_P20").index(row["threshold"])
        return group, threshold, mitigation_order.index(proxy), row["horizon"]
    buffers = [[r["horizon"], r["n"], r["n_event"]] + regression(r["HC3"], "coef_per_1000") +
               regression(r["date_cluster"], "coef_per_1000") for r in sorted(mitigation, key=buffer_order)]
    north_c = next(r["cell_date_block"] for r in zone_leave if r["zone_removed"] == "NCEN")
    return {
        "T1": ("tab:prediction-comparison", list(benchmark(comparison, MODELS))),
        "T2": ("tab:prediction-ablation", [row + [row[3] - ablation_rows[0][3]] for row in ablation_rows]),
        "T3": ("tab:system-main", sys_main),
        "T4": ("tab:formation-summary", [hc(lead[k]["hc3_month_hour"]) for k in ("delta_demand", "delta_wind", "delta_solar")]
               + [values(north_c, "estimate ci_low ci_high p_two_sided")]),
        "T5": ("tab:mitigation-summary", [regression(main_wind["date_cluster"], "coef_mw_per_sd"),
               regression(primary_mitigation["net_vre_gain_3"], "coef_per_1000"),
               [v for k in ("station_wind_sd", "station_wind_iqr") for v in values(primary_mitigation[k], "coef_per_1000 se p")], []]),
        "S1": ("stab:temporal", [values(paired[k], "n_rows n_dates estimate ci_low ci_high p_two_sided")
              for k in MODELS[1:] + ABLATIONS[1:]] + list(benchmark(comparison, MODELS, True))
              + list(benchmark(ablation, ABLATIONS, True)) + [values(gate, "event_n nonevent_n difference_event_minus_nonevent")
                                                             + values(gate_block, "ci_low ci_high n_boot")]),
        "S2": ("stab:system", [contrast(r, o, s) for o in ("stress", "signed_ramp")
                               for s in ("regression", "block") for r in system]),
        "S3": ("stab:measurement", met + [values(r, "ercot_official_mwh eia_value_mwh difference_mwh") for r in ercot]),
        "S4": ("stab:zones", direct + leave),
        "S5": ("stab:formation", path_a + path_b + [values(solar_noaa, "n_rows n_event") + hc(solar_noaa["hc3"])
                                                    + block(solar_noaa["cell_date_block"])] + path_d),
        "S6": ("stab:bounds", bounds),
        "S7": ("stab:moderation", wind_specs),
        "S8": ("stab:buffers", buffers),
    }


def number_tokens(text):
    text = re.sub(r"\{\$?(<\d+\.\d+)\$?\}", r"\1", text)
    text = re.sub(r"\[([-+]?\d+\.\d+),\s*([-+]?\d+\.\d+)\](\\times10\^\{[-+]?\d+\})",
                  lambda m: f"[{m[1]}{m[3]}, {m[2]}{m[3]}]", text)
    return [m.group() for m in NUMBER.finditer(text.replace("−", "-"))]


def manuscript_rows(source, label):
    text = source.split("\\label{" + label + "}", 1)[1]
    text = re.split(r"\\end\{(?:tabular|longtable)\}", text, maxsplit=1)[0]
    panel = ""
    for line in text.splitlines():
        if "\\multicolumn" in line and (m := re.search(r"textbf\{([A-D][12]?)\.", line)):
            panel = m.group(1)
        cells = [c.strip() for c in line.split(" & ")]
        if len(cells) < 2 or not cells[0] or cells[0] in HEADERS:
            continue
        if label in ("tab:formation-summary", "tab:mitigation-summary"):
            relevant = cells[1:2]
        elif (label, panel) in {("stab:temporal", "B"), ("stab:measurement", "A"), ("stab:formation", "A"),
                                 ("stab:formation", "B"), ("stab:formation", "C"), ("stab:moderation", "A"),
                                 ("stab:moderation", "B"), ("stab:buffers", "A"), ("stab:buffers", "B"),
                                 ("stab:buffers", "C")}:
            relevant = cells[2:]
        elif (label, panel) == ("stab:measurement", "B"):
            relevant = cells[3:]
        else:
            relevant = cells[1:]
        yield panel, " | ".join(cells[:len(cells)-len(relevant)]), relevant


def matches(token, actual):
    token = token.replace(",", "").replace(" ", "")
    if token.startswith("<"):
        return 0 <= actual < float(token[1:])
    if "\\times" in token:
        mantissa, exponent = token.split("\\times")
        exponent = int(exponent.removeprefix("10^{").removesuffix("}"))
    else:
        mantissa, exponent = token, 0
    places = len(mantissa.partition(".")[2])
    expected = float(mantissa) * 10 ** exponent
    return math.isclose(expected, actual, abs_tol=(0.50000001 * 10 ** (exponent - places) if places or exponent else 0), rel_tol=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rerun-results", action="store_true")
    args = parser.parse_args()
    mode = "rerun" if args.rerun_results else "archived"
    out = REPRODUCED / "tables" / mode
    out.mkdir(parents=True, exist_ok=True)
    observed = ANALYSIS if args.rerun_results else ARCHIVED / "observational"
    temporal = (REPRODUCED / "audit" if args.rerun_results else ARCHIVED / "method") / "independent_validation_temporal.json"
    sources = [(PAPER / name).read_text(encoding="utf-8") for name in ("main.tex", "supplementary_material.tex")]
    differences = []
    for table, (label, rows) in table_values(observed, temporal).items():
        source = sources[table.startswith("S")]
        manuscript = list(manuscript_rows(source, label))
        if len(manuscript) != len(rows):
            raise ValueError(f"{table}: {len(manuscript)} manuscript rows for {len(rows)} result rows")
        with (out / f"{table}.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["panel", "row_label_as_printed", "numeric_position", "reported_value", "source_value", "matches_printed_precision"])
            for (panel, name, cells), actual in zip(manuscript, rows):
                tokens = number_tokens(" ".join(cells))
                if len(tokens) != len(actual):
                    raise ValueError(f"{table} {panel} {name}: numbers {tokens} versus {actual}")
                for index, (token, number) in enumerate(zip(tokens, actual), 1):
                    matched = matches(token, number)
                    writer.writerow([panel, name, index, token, number, matched])
                    if not matched:
                        differences.append([table, panel, name, index, token, number])
    with (out / "differences.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["table", "panel", "row_label_as_printed", "numeric_position", "reported_value", "source_value"])
        writer.writerows(differences)
    print(f"Exported 13 tables in {out.relative_to(ROOT)}; {len(differences)} values differ at the printed precision")


if __name__ == "__main__":
    main()
