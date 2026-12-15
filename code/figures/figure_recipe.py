"""Publication-ready single-axis recipes for the ERCOT weather-state study.
All plotted values are copied from registered result tables. No model is refit here.
"""
from io import BytesIO
from pathlib import Path
import csv

COLORS = {
    "ink": "#172936",
    "muted": "#657782",
    "grid": "#DCE5E8",
    "teal": "#126B72",
    "blue": "#345995",
    "orange": "#D27B2C",
    "purple": "#76519A",
    "rose": "#B65D65",
    "light": "#B9C8CC",
    "gray": "#9AA9AD",
    "amber": "#C18A2C",
}

ZONE_LABELS = {
    "COAST": "沿海", "EAST": "东部", "FAR_WEST": "远西部", "NORTH": "北部",
    "NORTH_C": "北中部", "SOUTH_C": "南中部", "SOUTHERN": "南部", "WEST": "西部",
}
ZONE_LABELS_EN = {
    "COAST": "Coast", "EAST": "East", "FAR_WEST": "Far West", "NORTH": "North",
    "NORTH_C": "North Central", "SOUTH_C": "South Central", "SOUTHERN": "Southern", "WEST": "West",
}
WINDOW_LABELS = {"Short": "1 小时", "Main": "3 小时", "Long": "4 小时"}
WINDOW_LABELS_EN = {"Short": "1 hour", "Main": "3 hours", "Long": "4 hours"}
COMPONENT_LABELS = {
    "Demand change": "需求变化", "Wind change": "风电变化", "Solar change": "太阳能变化",
}
COMPONENT_LABELS_EN = {
    "Demand change": "Demand change",
    "Wind change": "Wind power change",
    "Solar change": "Solar power change",
}
WIND_LABELS = {"Median": "风速中位数", "Mean": "风速均值", "Lower quantile": "P10 风速"}
WIND_LABELS_EN = {
    "Median": "Median wind speed",
    "Mean": "Mean wind speed",
    "Lower quantile": "10th-percentile wind speed",
}
DATE_CLUSTER_LABEL = {"Date-clustered": "日期聚类"}

FIGURE_LABELS_ZH = {
    "rq2_validation_weather": {
        "Wet-bulb Pearson r": "湿球温度 Pearson r",
        "Temperature Pearson r": "干球气温 Pearson r",
        "Dew-point Pearson r": "露点 Pearson r",
        "Wind-speed Pearson r": "风速 Pearson r",
        "Wet-bulb P90 Jaccard": "湿球 P90\nJaccard 重叠率",
        "Agreement metric": "测量一致性指标",
    },
    "rq3_zone_contributions": {
        **ZONE_LABELS,
        "Event − non-event stress contribution (MW)": "需求贡献差（事件减对照，MW）",
    },
    "rq3_leave_one_out": {
        **{f"Remove {zone}": f"移除{label}" for zone, label in ZONE_LABELS.items()},
        "Conditioned block stress estimate (MW)": "下降压力差的条件调整日期区块估计（MW）",
    },
    "rq4_component_paths": {
        **COMPONENT_LABELS,
        **{
            f"{window} · {component}": f"{window_label} · {component_label}"
            for window, window_label in WINDOW_LABELS.items()
            for component, component_label in COMPONENT_LABELS.items()
        },
        "Conditioned block path contrast (MW)": "各组成项变化差的条件调整日期区块估计（MW）",
    },
    "rq5_wind_moderation": {
        "Median wind speed": WIND_LABELS["Median"],
        "Mean wind speed": WIND_LABELS["Mean"],
        "Lower-quantile wind speed": WIND_LABELS["Lower quantile"],
        **DATE_CLUSTER_LABEL,
        "High-wet-bulb × wind-speed interaction (MW per SD)": "高湿球状态与时点风速的交互系数（MW/SD）",
    },
    "rq5_wind_robustness": {
        **{f"{window} window": f"{label}窗口" for window, label in WINDOW_LABELS.items()},
        **{
            f"{window} · {summary}": f"{window_label} · {summary_label}"
            for window, window_label in WINDOW_LABELS.items()
            for summary, summary_label in WIND_LABELS.items()
        },
        "Date-clustered interaction (MW per SD)": "交互系数（日期聚类，MW/SD）",
    },
    "rq5_noaa_validation": {
        **DATE_CLUSTER_LABEL,
        "NOAA remeasurement interaction (MW per SD)": "NOAA 重测的交互系数（MW/SD）",
    },
}


def localize_text(spec, fig, ax):
    from matplotlib.offsetbox import TextArea

    if spec.get("visual", {}).get("language") == "en":
        return
    labels = FIGURE_LABELS_ZH.get(spec["id"])
    if not labels:
        return

    # Resolve the original layout in the same export order as the harness.
    for output_format in ("svg", "pdf"):
        with BytesIO() as layout_probe:
            fig.savefig(layout_probe, format=output_format)
    position = ax.get_position().frozen()
    fig.set_layout_engine("none")
    ax.set_position(position)

    tick_labels = [tick.get_text() for tick in ax.get_yticklabels()]
    ticks = ax.set_yticks(ax.get_yticks(), [labels.get(text, text) for text in tick_labels])
    localized = [tick.label1 for tick, text in zip(ticks, tick_labels) if text in labels]
    other_text = [ax.xaxis.label]
    if legend := ax.get_legend():
        other_text.extend(legend.get_texts())
        legend_labels = {artist.get_text(): artist for artist in legend.get_texts()}
        for area in legend.findobj(TextArea):
            text = area.get_text()
            if text in legend_labels and text in labels:
                # Keep the original symbol positions when label widths change.
                spacer = TextArea(text, textprops={"fontproperties": legend_labels[text].get_fontproperties().copy()})
                spacer.set_figure(fig)
                area.get_bbox = spacer.get_bbox
    for artist in other_text:
        if artist.get_text() in labels:
            artist.set_text(labels[artist.get_text()])
            localized.append(artist)
    for artist in localized:
        artist._research_font_family = "AR PL SungtiL GB"
        artist.set_fontfamily(artist._research_font_family)


def _rows(load_data, root, dataset_id, project):
    ds = next(d for d in project["datasets"] if d["id"] == dataset_id)
    return load_data(ds, root)


def _base(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(COLORS["muted"])
    ax.spines["bottom"].set_color(COLORS["muted"])
    ax.tick_params(colors=COLORS["ink"], length=3, width=0.7)
    ax.grid(axis="x", color=COLORS["grid"], linewidth=0.7)
    ax.set_axisbelow(True)


def _zero(ax):
    line = ax.axvline(0, color=COLORS["ink"], linewidth=0.9, zorder=1)
    return line


def _note(ax, x, y, text):
    t = ax.text(x, y, text, transform=ax.transAxes, ha="left", va="top", color=COLORS["muted"])
    t._research_role = "note"
    return t


def _bind_errorbar(ax, bind, x, y, xerr, color, sid, marker="o", filled=True, zorder=3):
    mfc = color if filled else "white"
    container = ax.errorbar(
        x, y, xerr=xerr, fmt=marker, markersize=5.2, markerfacecolor=mfc,
        markeredgecolor=color, markeredgewidth=1.1, ecolor=color, elinewidth=1.4,
        capsize=3.2, capthick=1.2, linestyle="none", zorder=zorder,
    )
    bind(container.lines[0], sid)
    for i, cap in enumerate(container[1]):
        bind(cap, sid + f":cap{i}")
    for i, bar in enumerate(container[2]):
        bind(bar, sid + f":bar{i}")
    return container


def _legend(ax, handles, labels, loc="lower right"):
    leg = ax.legend(handles, labels, frameon=False, loc=loc, handlelength=1.5, borderaxespad=0.2)
    for txt in leg.get_texts():
        txt._research_role = "legend"
    return leg


def render_figure(spec, project, root, fig, ax, bind, load_data):
    import matplotlib.lines as mlines
    import numpy as np

    fid = spec["id"]
    dsid = spec["dataset_id"]
    rows = _rows(load_data, root, dsid, project)
    _base(ax)

    if fid == "rq2_main_stress":
        row = rows[0]
        ys = [2, 1, 0]
        labels = ["Raw mean contrast", "Month–hour HC3", "Conditioned date blocks"]
        ax.set_yticks(ys, labels)
        ax.set_xlabel("Event − non-event stress difference (MW)")
        ax.set_xlim(-700, 4400)
        _zero(ax)
        raw = ax.scatter([row["raw_difference"]], [ys[0]], s=52, facecolor="white", edgecolor=COLORS["teal"], linewidth=1.5, zorder=4)
        bind(raw, fid + ":raw-contrast")
        _bind_errorbar(ax, bind, row["hc3_estimate"], ys[1], [[row["hc3_estimate"] - row["hc3_low"]], [row["hc3_high"] - row["hc3_estimate"]]], COLORS["teal"], fid + ":hc3")
        _bind_errorbar(ax, bind, row["block_estimate"], ys[2], [[row["block_estimate"] - row["block_low"]], [row["block_high"] - row["block_estimate"]]], COLORS["orange"], fid + ":block", marker="s")
        ax.set_ylim(-0.7, 2.65)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq2_robustness":
        status_colors = {"passed": COLORS["teal"], "event_sparse": COLORS["amber"], "not_supported": COLORS["gray"]}
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        labels = [f"{r['label']}  (n={int(r['event_n'])})" for r in rows]
        ax.set_yticks(ys, labels)
        ax.set_xlabel("Stress difference estimate (MW)")
        ax.set_xlim(-700, 5000)
        _zero(ax)
        for y, r in zip(ys, rows):
            c = status_colors[r["status"]]
            _bind_errorbar(ax, bind, r["estimate"], y, [[r["estimate"]-r["ci_low"]], [r["ci_high"]-r["estimate"]]], c, fid + ":" + r["row_id"])
        handles = [mlines.Line2D([], [], color=COLORS["teal"], marker="o", linestyle="none", label="Prespecified pass"),
                   mlines.Line2D([], [], color=COLORS["amber"], marker="o", linestyle="none", label="Sparse event set"),
                   mlines.Line2D([], [], color=COLORS["gray"], marker="o", linestyle="none", label="Not supported")]
        _legend(ax, handles, [h.get_label() for h in handles], loc="lower right")
        ax.set_ylim(-0.7, len(rows)-0.3)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq2_validation_weather":
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        if spec["visual"].get("language") == "en":
            labels = {
                "Wet-bulb Pearson r": "Wet-bulb temperature (Pearson r)",
                "Temperature Pearson r": "Air temperature (Pearson r)",
                "Dew-point Pearson r": "Dew point (Pearson r)",
                "Wind-speed Pearson r": "Wind speed (Pearson r)",
                "Wet-bulb P90 Jaccard": "Wet-bulb P90 (Jaccard index)",
            }
            ax.set_yticks(ys, [labels[r["metric"]] for r in rows])
            ax.set_xlabel("Measurement agreement")
            ax.set_xticks(np.arange(0, 1.01, 0.2))
            ax.set_xlim(0, 1.17)
        else:
            ax.set_yticks(ys, [r["metric"] for r in rows])
            ax.set_xlabel("Agreement metric")
            ax.set_xlim(0, 1.04)
        ax.set_ylim(-0.7, len(rows)-0.3)
        for y, r in zip(ys, rows):
            if r["threshold"] is not None:
                thr = ax.plot([0, r["threshold"]], [y, y], color=COLORS["grid"], linewidth=4, solid_capstyle="round", zorder=1)[0]
                bind(thr, fid + ":threshold:" + r["row_id"])
            dot = ax.scatter([r["value"]], [y], s=44, color=COLORS["teal"], zorder=3)
            bind(dot, fid + ":value:" + r["row_id"])
            t = ax.text(r["value"] + 0.025, y, f"{r['value']:.3f}", va="center", color=COLORS["ink"])
            t._research_role = "note"
        ax.tick_params(axis="y", length=0)

    elif fid == "rq3_zone_contributions":
        rows = sorted(rows, key=lambda r: r["difference"])
        ys = np.arange(len(rows))
        if spec["visual"].get("language") == "en":
            ax.set_yticks(ys, [ZONE_LABELS_EN[r["zone"]] for r in rows])
            ax.set_xlabel("Difference in demand contribution (event minus comparison, MW)")
            ax.set_xticks(np.arange(-100, 401, 100))
            ax.set_xlim(-100, 450)
        else:
            ax.set_yticks(ys, [r["zone"] for r in rows])
            ax.set_xlabel("Event − non-event stress contribution (MW)")
            ax.set_xlim(-100, 390)
        _zero(ax)
        for y, r in zip(ys, rows):
            color = COLORS["orange"] if r["zone"] in {"NORTH_C", "COAST"} else COLORS["light"]
            bar = ax.barh(y, r["difference"], color=color, height=0.56, edgecolor="none", zorder=2)[0]
            bind(bar, fid + ":bar:" + r["row_id"])
            t = ax.text(0.98, y, f"{r['difference']:+.0f} MW  ·  p={r['welch_p']:.3f}", transform=ax.get_yaxis_transform(), ha="right", va="center", color=COLORS["muted"])
            t._research_role = "note"
        ax.set_ylim(-0.7, len(rows)-0.3)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq3_leave_one_out":
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        if spec["visual"].get("language") == "en":
            ax.set_yticks(ys, ["Exclude " + ZONE_LABELS_EN[r["removed_zone"]] for r in rows])
            ax.set_xlabel("Downward pressure difference (MW)\nConditionally adjusted date-block estimate")
            ax.set_xticks(np.arange(0, 4500, 1000))
        else:
            ax.set_yticks(ys, ["Remove " + r["removed_zone"] for r in rows])
            ax.set_xlabel("Conditioned block stress estimate (MW)")
        ax.set_xlim(0, 4600)
        _zero(ax)
        for y, r in zip(ys, rows):
            color = COLORS["orange"] if r["removed_zone"] == "NORTH_C" else COLORS["teal"]
            _bind_errorbar(ax, bind, r["estimate"], y, [[r["estimate"]-r["ci_low"]], [r["ci_high"]-r["estimate"]]], color, fid + ":" + r["row_id"])
        ax.set_ylim(-0.7, len(rows)-0.3)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq4_component_paths":
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        colors = {"Demand change": COLORS["blue"], "Wind change": COLORS["purple"], "Solar change": COLORS["orange"]}
        if spec["visual"].get("language") == "en":
            ax.set_yticks(ys, [
                f"{WINDOW_LABELS_EN[r['window']]} · {COMPONENT_LABELS_EN[r['path']]}"
                for r in rows
            ])
            ax.set_xlabel("Conditionally adjusted date-block estimate (MW)")
            legend_labels = COMPONENT_LABELS_EN
        else:
            ax.set_yticks(ys, [f"{r['window']} · {r['path']}" for r in rows])
            ax.set_xlabel("Conditioned block path contrast (MW)")
            legend_labels = {component: component for component in colors}
        ax.set_xlim(-1500, 4000)
        _zero(ax)
        for y, r in zip(ys, rows):
            c = colors[r["path"]]
            _bind_errorbar(ax, bind, r["estimate"], y, [[r["estimate"]-r["ci_low"]], [r["ci_high"]-r["estimate"]]], c, fid + ":" + r["row_id"])
        handles = [
            mlines.Line2D([], [], color=colors[component], marker="o",
                          linestyle="none", label=legend_labels[component])
            for component in ("Solar change", "Demand change", "Wind change")
        ]
        _legend(ax, handles, [h.get_label() for h in handles], loc="upper right")
        ax.set_ylim(-0.7, len(rows)-0.3)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq5_wind_moderation":
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        if spec["visual"].get("language") == "en":
            ax.set_yticks(ys, [
                "10th-percentile wind speed" if r["wind_summary"] == "Lower-quantile wind speed"
                else r["wind_summary"] for r in rows
            ])
            ax.set_xlabel("High wet-bulb temperature × wind speed interaction (MW/SD)")
            ax.set_xticks(np.arange(-700, 101, 100))
            clustered_label = "Clustered by local date"
        else:
            ax.set_yticks(ys, [r["wind_summary"] for r in rows])
            ax.set_xlabel("High-wet-bulb × wind-speed interaction (MW per SD)")
            clustered_label = "Date-clustered"
        ax.set_xlim(-760, 120)
        _zero(ax)
        for y, r in zip(ys, rows):
            _bind_errorbar(ax, bind, r["hc3_estimate"], y + 0.11, [[r["hc3_estimate"]-r["hc3_low"]], [r["hc3_high"]-r["hc3_estimate"]]], COLORS["teal"], fid + ":hc3:" + r["row_id"])
            _bind_errorbar(ax, bind, r["hc3_estimate"], y - 0.11, [[r["hc3_estimate"]-r["cluster_low"]], [r["cluster_high"]-r["hc3_estimate"]]], COLORS["orange"], fid + ":cluster:" + r["row_id"], marker="s", filled=False)
        handles = [mlines.Line2D([], [], color=COLORS["teal"], marker="o", linestyle="none", label="HC3"),
                   mlines.Line2D([], [], color=COLORS["orange"], marker="s", linestyle="none", label=clustered_label)]
        _legend(ax, handles, [h.get_label() for h in handles], loc="lower right")
        ax.set_ylim(-0.6, len(rows)-0.4)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq5_wind_robustness":
        rows = list(rows)
        rows.reverse()
        ys = np.arange(len(rows))
        win_colors = {"Short": COLORS["blue"], "Main": COLORS["teal"], "Long": COLORS["purple"]}
        if spec["visual"].get("language") == "en":
            window_labels = {"Short": "1-hour", "Main": "3-hour", "Long": "4-hour"}
            ax.set_yticks(ys, [
                f"{window_labels[r['window']]} · {WIND_LABELS_EN[r['wind_summary']]}" for r in rows
            ])
            ax.set_xlabel("Interaction coefficient (MW/SD), clustered by local date")
            ax.set_xticks(np.arange(-800, 201, 200))
        else:
            window_labels = {window: window for window in win_colors}
            ax.set_yticks(ys, [f"{r['window']} · {r['wind_summary']}" for r in rows])
            ax.set_xlabel("Date-clustered interaction (MW per SD)")
        ax.set_xlim(-850, 250)
        _zero(ax)
        for y, r in zip(ys, rows):
            c = win_colors[r["window"]]
            _bind_errorbar(ax, bind, r["estimate"], y, [[r["estimate"]-r["ci_low"]], [r["ci_high"]-r["estimate"]]], c, fid + ":" + r["row_id"])
        handles = [
            mlines.Line2D([], [], color=color, marker="o", linestyle="none",
                          label=f"{window_labels[window]} window")
            for window, color in win_colors.items()
        ]
        _legend(ax, handles, [h.get_label() for h in handles], loc="upper right")
        ax.set_ylim(-0.7, len(rows)-0.3)
        ax.tick_params(axis="y", length=0)

    elif fid == "rq5_noaa_validation":
        row = rows[0]
        if spec["visual"].get("language") == "en":
            ax.set_yticks([1, 0], ["HC3", "Clustered by local date"])
            ax.set_xlabel("Interaction coefficient with NOAA measurements (MW/SD)")
            ax.set_xticks(np.arange(-700, 101, 100))
        else:
            ax.set_yticks([1, 0], ["HC3", "Date-clustered"])
            ax.set_xlabel("NOAA remeasurement interaction (MW per SD)")
        ax.set_xlim(-720, 120)
        _zero(ax)
        _bind_errorbar(ax, bind, row["estimate"], 1, [[row["estimate"]-row["ci_low"]], [row["ci_high"]-row["estimate"]]], COLORS["teal"], fid + ":hc3")
        _bind_errorbar(ax, bind, row["estimate"], 0, [[row["estimate"]-row["cluster_low"]], [row["cluster_high"]-row["estimate"]]], COLORS["orange"], fid + ":cluster", marker="s")
        ax.set_ylim(-0.65, 1.65)
        ax.tick_params(axis="y", length=0)

    else:
        raise ValueError(f"Unknown recipe figure {fid}")

    # Consistent publication margins. The harness owns the output formats.
    ax.margins(x=0.02)
