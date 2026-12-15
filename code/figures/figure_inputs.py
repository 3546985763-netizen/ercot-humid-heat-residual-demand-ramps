"""Map observational output to the seven localized manuscript plot datasets."""
import csv
import json

from repo_paths import ROOT

TEMPLATE = ROOT / "results" / "paper" / "figure_inputs"
ZONES = dict(zip(
    ("COAST", "EAST", "FAR_WEST", "NORTH", "NORTH_C", "SOUTH_C", "SOUTHERN", "WEST"),
    ("COAS", "EAST", "FWES", "NRTH", "NCEN", "SCEN", "SOUT", "WEST"),
))
WINDOWS = {"Short": 1, "Main": 3, "Long": 4}
COMPONENTS = {"Demand change": "delta_demand", "Wind change": "delta_wind", "Solar change": "delta_solar"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def interval(result, estimate_key="estimate"):
    return {"estimate": result[estimate_key], "ci_low": result["ci_low"], "ci_high": result["ci_high"]}


def rebuild(analysis, output):
    deep = analysis / "deepening"
    measures = read(analysis / "independent_validation_weather_panel.json")["aggregate"]
    zones = {row["zone"]: row for row in read(analysis / "main_effects/main_effects.json")["zone_contributions"]}
    removed = {row["zone_removed"]: row["cell_date_block"] for row in read(deep / "zone_followup.json")["rows"]}
    main_components = {r["horizon_hours"]: r for r in read(deep / "mechanism_results.json")["component_contrasts"]
                       if r["spec"] == "P90_P20_main"}
    winds = {(r["horizon"], r["moderator"]): r for r in read(deep / "moderation_cluster.json")["rows"]
             if r["outcome"] == "stress"}
    noaa = read(deep / "moderation_noaa_validation.json")
    weather = {"wetbulb_r": measures["wetbulb_c"]["pearson_r"],
               "temperature_r": measures["temperature_c"]["pearson_r"],
               "dewpoint_r": measures["dewpoint_c"]["pearson_r"],
               "wind_r": measures["wind_speed_ms"]["pearson_r"],
               "wetbulb_jaccard": measures["wetbulb_p90_jaccard"]}

    def direct_zone(row):
        result = zones[ZONES[row["zone"]]]
        return {"difference": result["stress_difference_mw"], "welch_p": result["p_welch"],
                "share": 100 * result["share_of_sum_zone_difference"]}

    def components(row):
        result = main_components[WINDOWS[row["window"]]][COMPONENTS[row["path"]]]["cell_adjusted_date_bootstrap"]
        return {**interval(result), "p_text": f"{result['p_two_sided']:.4f}"}

    def wind_result(row, window):
        label = row["wind_summary"].lower().split()[0].split("-")[0]
        return winds[window, f"wind_speed_{'p10' if label == 'lower' else label}_8station"]

    def main_wind(row):
        result = wind_result(row, 3)
        hc, cluster = result["HC3"], result["date_cluster"]
        return {"hc3_estimate": hc["coef_mw_per_sd"], "hc3_low": hc["ci_low"], "hc3_high": hc["ci_high"],
                "hc3_p": "<0.001" if hc["p"] < .001 else f"{hc['p']:.4f}",
                "cluster_low": cluster["ci_low"], "cluster_high": cluster["ci_high"], "cluster_p": f"{cluster['p']:.4f}"}

    transforms = {
        "rq2_validation.csv": lambda r: {"value": weather[r["row_id"]]},
        "rq3_main.csv": direct_zone,
        "rq3_robustness.csv": lambda r: {**interval(removed[ZONES[r["removed_zone"]]]),
                                         "p_text": f"{removed[ZONES[r['removed_zone']]]['p_two_sided']:.4f}"},
        "rq4_main.csv": components,
        "rq5_main.csv": main_wind,
        "rq5_robustness.csv": lambda r: interval(wind_result(r, WINDOWS[r["window"]])["date_cluster"], "coef_mw_per_sd"),
        "rq5_validation.csv": lambda _: {**interval(noaa["HC3"], "coef_mw_per_sd"),
                                         "cluster_low": noaa["date_cluster"]["ci_low"],
                                         "cluster_high": noaa["date_cluster"]["ci_high"],
                                         "p_text": f"{noaa['date_cluster']['p']:.6f}"},
    }
    paths = {}
    output.mkdir(parents=True, exist_ok=True)
    for name, transform in transforms.items():
        path = output / name
        with (TEMPLATE / name).open(newline="", encoding="utf-8") as source, path.open("w", newline="", encoding="utf-8") as dest:
            reader = csv.DictReader(source)
            writer = csv.DictWriter(dest, fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows({**row, **transform(row)} for row in reader)
        paths[name] = path
    return paths
