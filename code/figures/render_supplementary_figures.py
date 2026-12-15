"""Render the five custom supplementary Chinese supplementary figures from their statistical inputs."""

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator

from visual_qa import audit_layout


blue, orange, purple, gray = '#0072B2', '#C45B12', '#76528C', '#626972'
width = 158 / 25.4

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def canvas(height, ratios=None):
    if ratios is None:
        figure, axis = plt.subplots(figsize=(width, height), layout='constrained')
        return figure, [axis]
    figure, axes = plt.subplots(2, 1, figsize=(width, height), layout='constrained', height_ratios=ratios)
    return figure, axes

def forest(ax, xlabel, rows, xlim=None, marks=(), band=None, caption=None):
    if band:
        ax.axvspan(*band, color='#EDF1F4', zorder=0)
    ax.axvline(0, color='#3F4549', lw=.85, zorder=1)
    for boundary in marks:
        ax.axvline(boundary, color='#8E4E23', lw=.9, ls=(0,(4,2)), zorder=1)
    ax.set_yticks(range(len(rows)), [label for label, _ in rows])
    ax.tick_params(axis='y', length=0, pad=6)
    ax.tick_params(axis='x', length=3, pad=3)
    for index, (_, entries) in enumerate(rows):
        if index % 2 == 1 and not band:
            ax.axhspan(index-.5, index+.5, color='#F5F6F7', zorder=0)
        for estimate, lo, hi, color, shape, filled, offset in entries:
            assert lo <= hi
            y = index + offset
            ax.hlines(y, lo, hi, color=color, lw=1.05, zorder=2)
            ax.plot(estimate, y, marker=shape, color=color, markeredgewidth=1.0,
                    markerfacecolor=color if filled else '#FFFFFF', ms=4.6, ls='none', zorder=3)
    ax.set_ylim(len(rows)-.45, -.55)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=7))
    ax.set_xlabel(xlabel)
    if xlim:
        ax.set_xlim(*xlim)
        ax.set_xticks([tick for tick in ax.get_xticks() if xlim[0] <= tick <= xlim[1]])
    if caption:
        ax.set_title(caption, loc='left', pad=7, fontweight='normal')

def point(row, field='estimate', color=blue, shape='o', filled=True, offset=0):
    return row[field], row['ci_low'], row['ci_high'], color, shape, filled, offset

def finish(fig, output, name):
    fig.set_constrained_layout_pads(w_pad=.08, h_pad=.12, hspace=.085)
    fig.canvas.draw()
    issues = audit_layout(fig)
    if issues:
        raise RuntimeError((name, issues))
    fig.savefig(output / f'{name}.pdf')
    plt.close(fig)


def render(results, temporal, output):
    """Use the analysis JSON files that supplied the original figures."""
    deep = results / "deepening"
    output.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "font.family": "AR PL SungtiL GB",
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.linewidth": 0.55,
        "pdf.fonttype": 42,
        "axes.unicode_minus": False,
    })

    paired = read(temporal)['paired_block_bootstrap']
    comparisons = {row['comparison'].removeprefix('WSGRS minus ').removesuffix(' absolute error'): row for row in paired}
    model_names = ['SeasonalNaive', 'KNN', 'RandomForest', 'ExtraTrees', 'HistGradientBoosting', 'Ridge',
                   'WSGRS_no_lag', 'WSGRS_no_residual', 'WSGRS_no_gate', 'WSGRS_hard_gate', 'WSGRS_no_interaction']
    local_names = ['季节朴素法', 'KNN', '随机森林', '极端随机树', '直方图梯度提升', '岭回归',
                   '移除滞后项', '仅保留岭回归', '单一残差模型', '硬门控', '移除湿球与低风交互']
    fig, axes = canvas(5.25, [8, 3.5])
    def audit_rows(models, names):
        return [(name, [point(comparisons[model], color=blue if comparisons[model]['pass'] else gray,
                             shape='o' if comparisons[model]['pass'] else 'D', filled=comparisons[model]['pass'])])
                for model, name in zip(models,names)]
    forest(axes[0], '配对绝对误差差（MW）', audit_rows(model_names[:8],local_names[:8]), (-155,3400), caption='(a) 经典比较及滞后、残差校正消融')
    forest(axes[1], '配对绝对误差差（MW）', audit_rows(model_names[8:],local_names[8:]), (-1.65,2.75), caption='(b) 门控及交互消融')
    finish(fig, output, 'sup_temporal_audit')

    main = read(results / 'main_effects/main_effects.json')['main']
    robust = read(results / 'robustness/robustness.json')['rows']
    names = {'P90_P20_3h_DWS':'主规格（3 小时）','P80_P20':'湿球 P80','P95_P20':'湿球 P95',
             'horizon_1h':'1 小时窗口','horizon_4h':'4 小时窗口','D_minus_W':'仅扣除风电',
             'weather_lag_minus1':'后一小时测量','weather_lag_plus1':'前一小时测量',
             'exclude_p99_precip_dates':'剔除极端降水日'}
    keys = ['P90_P20_3h_DWS','P80_P20','P95_P20','horizon_1h','horizon_4h','weather_lag_plus1','weather_lag_minus1','D_minus_W','exclude_p99_precip_dates']
    system = {r['name']:r for r in [main,*robust]}
    styles = [(blue,'o',True),(orange,'s',False),(gray,'D',True)]
    rows = []
    for key in keys:
        row = system[key]
        status = 0 if row['pass'] else (1 if row['n_event']<20 else 2)
        color, shape, filled = styles[status]
        rows.append((f"{names[key]}（{row['n_event']}）",
                     [point(row['stress']['cell_adjusted_date_block_bootstrap'],color=color,shape=shape,filled=filled)]))
    fig, (ax,) = canvas(3.75)
    forest(ax,'条件调整后的下降压力差（MW）',rows,(-650,5300))
    handles = [Line2D([],[], ls='none', marker=shape, color=color, markerfacecolor=color if filled else 'white',
                      label=label, markersize=4.6)
               for (color, shape, filled), label in zip(styles,['通过预设判据','事件不足','区间跨零'])]
    ax.legend(handles=handles, loc='lower right', frameon=False, bbox_to_anchor=(1, 1.025), ncol=3, fontsize=8)
    finish(fig, output,'sup_system_robustness')

    mechanism = read(deep/'mechanism_results.json')
    heat = mechanism['demand_persistence_refutation']
    wind = mechanism['wind_equivalence']
    thresh = lambda r: f"P{r['wb_quantile']*100:.0f} / P{r['wind_quantile']*100:.0f}"
    fig, axes = canvas(5.75,[6,5])
    rows = [(f"{thresh(r)}，{r['horizon_hours']} 小时（{r['event_n']}）",
             [point(r['cell_adjusted_date_block'],color=blue if r['upper_below_meaningful_threshold_block'] else orange,
                    shape='o' if r['upper_below_meaningful_threshold_block'] else 's',filled=r['event_n']>=20)])
            for r in heat]
    forest(axes[0],'需求变化差（MW）',rows,(-1290,680),(306.94,),caption='(a) 热负荷持续')
    rows = [(f"{thresh(r)}（{r['n_event']}）", [point(r['cell_adjusted_date_bootstrap'],filled=r['n_event']>=20)]) for r in wind]
    forest(axes[1],'风电变化速率差（MW/h）',rows,(-575,575),(-500,500),band=(-500,500),caption='(b) 低风电出力后的恢复')
    finish(fig, output,'sup_formation_bounds')

    conditioned, hc3, clustered = (blue,'o',True), (orange,'s',False), (purple,'^',True)
    sensitivity = read(deep/'mechanism_sensitivity.json')
    solar_year = next(r for r in sensitivity['components'] if r['horizon']==3 and r['path']=='delta_solar')
    solar_noaa = read(deep/'mechanism_noaa_validation.json')
    rows = [(f"{thresh(r)}（{r['event_n']}）",
             [point(r['delta_solar']['cell_adjusted_date_bootstrap'],'estimate',*conditioned,offset=-.14),
              point(r['delta_solar']['hc3_month_hour'],'coefficient',*hc3,offset=.14)])
            for r in mechanism['component_contrasts'] if r['horizon_hours']==3]
    fig, axes = canvas(4.45, [4, 3])
    forest(axes[0],'太阳能变化差（MW）',rows,(-1200,5250),caption='(a) 主规格及替代阈值')
    rows = [('年份固定效应（33）',[point(solar_year['hc3_year_fe'],'coef',*hc3,offset=-.14),
                                     point(solar_year['date_cluster_year_fe'],'coef',*clustered,offset=.14)]),
            ('NOAA 湿球重测（25）',[point(solar_noaa['cell_date_block'],'estimate',*conditioned,offset=-.14),
                                  point(solar_noaa['hc3'],'coefficient',*hc3,offset=.14)])]
    forest(axes[1],'太阳能变化差（MW）',rows,(-1200,5250),caption='(b) 年份与测量敏感性')
    handles = [Line2D([],[],ls='none',marker=shape,color=color,markerfacecolor=color if filled else 'white',
                      label=label,markersize=4.6) for (color,shape,filled),label in
               zip([conditioned,hc3,clustered],['条件日期区块','HC3','日期聚类'])]
    axes[0].legend(handles=handles, loc='lower right', bbox_to_anchor=(1,1.18), ncol=3, frameon=False, fontsize=7.5)
    finish(fig, output,'sup_solar_sensitivity')

    mitigation = read(deep/'mitigation_followup.json')['rows']
    def mit_points(rows):
        threshold_order = ['P90_P20','P80_P20','P95_P20']
        lookup = {r['threshold']:r for r in rows}
        return [point(lookup[k]['date_cluster'],'coef_per_1000',color,shape,filled,offset)
                for k, (color,shape,filled), offset in zip(threshold_order,[(blue,'o',True),(orange,'s',True),(gray,'D',False)],[-.23,0,.23])]
    fig, axes = canvas(4.55,[3,2.2])
    rows = [(f'{h} 小时',mit_points([r for r in mitigation if r['buffer']==f'net_vre_gain_{h}'])) for h in (1,3,4)]
    forest(axes[0],'交互系数（MW/GW）',rows,(-1550,1450),caption='(a) 未来风光净增量')
    rows = [(label,mit_points([r for r in mitigation if r['buffer']==col])) for col,label in
            [('station_wind_sd','风速标准差'),('station_wind_iqr','风速四分位距')]]
    forest(axes[1],'交互系数（MW 每 1 m/s）',rows,(-3650,1880),caption='(b) 风速的空间离散程度')
    handles = [Line2D([],[],ls='none',marker=s,color=c,markerfacecolor=c if f else 'white',label=label,markersize=4.6)
               for (c,s,f),label in zip([(blue,'o',True),(orange,'s',True),(gray,'D',False)],['湿球 P90','湿球 P80','湿球 P95（稀疏）'])]
    axes[0].legend(handles=handles,loc='lower right',bbox_to_anchor=(1,1.15),ncol=3,frameon=False,fontsize=8)
    finish(fig, output,'sup_mitigation_candidates')
