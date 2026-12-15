# ERCOT 复现检查记录

本轮以 [正文](results/paper/main.tex) 和[补充材料](results/paper/supplementary_material.tex) 为准。两份 TeX 与工作区的对应原件逐字节一致。历史统计输出保留在 `results/archived/`，复算写入 `results/reproduced/`。检查使用 Linux x86-64、Python 3.12.3、`requirements.txt` 中的版本和单线程 BLAS 配置。已在仓库内新建虚拟环境，从 PyPI 安装依赖并通过 `pip check`，再用该环境执行 `python -B code/reproduce.py all`。绘图另核对了固定输入版和使用复算值的版本。

## 状态和路径约定

- **已运行且一致**指所列环节已运行，在论文对应的样本、符号、单位及显示精度下吻合。图形以数值、区间、标签和面板内容为核对对象。
- **已运行但不一致**指有明示差异，均保留原值和复算值。
- **仅整理未重跑**用于训练、方法比较、消融、模型内部对照及早期探索。核对归档内容可追溯到论文时，状态仍为仅整理。
- **因缺少条件未能检查**用于原研究缺少测量、样本或可执行规格等环节。

下表脚本路径相对于 `code/`。除明确列出的原始数据外，系统分析输入为 `data/processed/study_panel.csv` 或重建的 `results/reproduced/prepared/study_panel.csv`。结果表中的分析路径相对于 `results/reproduced/analysis/`，归档副本位于 `results/archived/observational/` 的同名路径。命令列的阶段以 `python -B code/reproduce.py` 执行。运行位置为仓库根目录。

## 数据和数值

| 论文位置 | 数据和脚本 | 实际命令阶段 | 结果和状态 | 核对依据或差异 |
|---|---|---|---|---|
| 正文 §3.1、摘要，数据覆盖与样本 | `data/raw/{eia,eia_api,openmeteo,noaa}/`；`download_and_build_data.py`、`download_fuel_api.py`、`download_openmeteo_panel.py`、`build_study_panel.py` | `prepare` | `results/reproduced/prepared/`。**已运行且一致** | 六份提取和面板 CSV 逐字节一致。平衡区 58,343 小时，分区 466,744 条，天气 437,760 条。连接 54,720 小时，筛选后为 54,689 × 61。归档摘要沿用旧称 ERA5，原请求未固定模型，重建摘要标明 Open-Meteo 默认历史再分析。 |
| 正文 §3.3、§4.1 表 1，`tab:prediction-comparison` | 面板；`method_experiment.py` | `benchmark`（本轮未执行）；`tables` 读取归档 | `results/archived/method/method_comparison.json`、`method_predictions.csv`。**仅整理未重跑** | 七模型验证/测试 MAE、RMSE、R² 逐项定位。WSGRS 测试 MAE 1,274.505 MW、RMSE 1,886.520 MW，相对 Ridge 低 18.1% 和 16.7%。预测样本跨切分的目标窗口和含未来信息的 `ramp_lag1` 保留在历史实现中。上一周爬坡用 `shift(168)` 取早 168 行。在连续三小时目标与移位目标均有效的共同样本中，对比起点 UTC 时间戳，验证 508/10,919 和测试 3,237/10,759 小时的实际滞后超过 168 小时。此项检查只核对面板日期与取样代码。 |
| 正文 §4.1 表 2，`tab:prediction-ablation` | 面板；`run_ablation.py` | `ablation`（本轮未执行）；`tables` 读取归档 | `results/archived/method/ablation_comparison.json`、`ablation_predictions.csv`。**仅整理未重跑** | 正式消融 `--max-iter 220`，完整模型测试 MAE 1,274.590 MW。增量由全精度 MAE 相减，移除残差和移除滞后分别为 288.133 和 3,028.326 MW。 |
| 正文 §4.1、表 S1 A，`stab:temporal` | 面板、`results/archived/method/method_predictions.csv`；`independent_validation_temporal.py`、`common_sample_audit.py` | `audit --rebuilt`、`tables --rerun-results` | `results/reproduced/audit/`。**已运行且一致** | 逐条核对保存的有符号目标；逐时误差 CSV 逐字节一致。2024-05-29 至 2025-08-27 UTC，456 个测试日期，10,759 共同小时。Ridge 的逐日差 283.179 [265.147, 300.580] MW，置换 p=0.000833。移除交互的区间跨零。该审计使用比较实验所存的消融预测。 |
| 表 S1 B–C，`stab:temporal` | 面板；`method_experiment.py`、`run_ablation.py`、`rerun_gate_diagnostic.py` | 可选训练入口本轮未执行；`tables` 读取归档 | 方法目录两份评分 JSON；`results/archived/observational/main_effects/main_effects.json` 的 `main.wsgrs_gate_off_test`。**仅整理未重跑** | 验证 4、测试 3 个复合评价小时，两版本各自保留误差。门控替换 3/718 小时，144.734 [133.080, 164.131] MW，862 次有效重复。早期记录中有 164.132 等尾数，论文和最终归档采用 164.131。 |
| 正文 §4.2 表 3、表 S2 A1–B2，`tab:system-main` / `stab:system` | 面板；`main_effect_robustness.py` | `analyze --rebuilt`、`tables --rerun-results` | `main_effects/main_effects.json`、`robustness/robustness.json`。**已运行且一致** | 33/2,965 小时。事件/对照均值 5,052.303/3,517.598 MW，HC3 2,520.330 MW，条件区块 2,499.452 [694.324, 4,061.856] MW、p=0.0080。两种符号、九规格、两套区块及未通过项均保留。P95 与后一小时各 16 个事件，只扣风电及主规格未调整区块跨零。前/后一小时按原脚本行移位，本轮核查进入事件的三小时完整样本均对应实际相邻小时。 |
| 正文 §3.1、§4.2、表 S3 A，`stab:measurement` | `data/processed/{noaa_representative_stations,openmeteo_weather}.csv` 或重建同名文件；`independent_validation_weather_panel.py` | `analyze --rebuilt`、`tables --rerun-results` | `independent_validation_weather_panel.json` 及同名 CSV。**已运行且一致** | 配对 CSV 逐字节一致。436,943 站点小时重叠，湿球 436,674 有效对；湿球 MAE 0.917 °C、r=0.987、Jaccard 0.614，干球 r=0.976。八区各变量的有效配对数和异质结果均对应表 S3。 |
| 正文 §3.1、§4.3、表 S3 B，`stab:measurement` | `data/raw/ercot_official_20241231_sample.csv`、`eia_erco_subregion.csv`；`independent_validation_ercot.py` | `analyze --rebuilt`、`tables --rerun-results` | `independent_validation_ercot.json` 及同名 CSV。**已运行且一致** | 24 项配对 CSV 逐字节一致，最大差 0.49 MWh、平均差 0.2325 MWh、r=0.999999998。历史结果的 EIA 值来自子区 API，离线复算使用同项目的半年文件提取。实时接口模式本轮未请求。 |
| 正文 §4.3、表 S4 A–B，`stab:zones` | 面板八区需求；`main_effect_robustness.py`、`deepening/zone_followup.py` | `analyze --rebuilt`、`tables --rerun-results` | `main_effects/zone_contributions.csv`、`deepening/zone_followup.json`。**已运行且一致** | 北中部 322.952 MW（p=0.0581）、沿海 144.165 MW（p=0.1327）。负贡献亦保留。八种移除估计的条件区块范围 2,339.107–2,527.167 MW，各下界大于零。 |
| 正文 §4.4 表 4、表 S5 A–C，`tab:formation-summary` / `stab:formation` | 面板和重新配对 NOAA 湿球；`deepening/{mechanism_analysis,mechanism_sensitivity,mechanism_noaa_validation,zone_followup}.py` | `analyze --rebuilt`、`tables --rerun-results` | `deepening/{mechanism_results,mechanism_sensitivity,mechanism_noaa_validation,zone_followup}.json`。**已运行且一致** | 三小时需求/风电/太阳能 HC3 为 −322.515/109.019/2,088.797 MW。合并年份太阳能占 HC3 压力差约 83%，条件区块 2,071.494 [109.423, 3,663.788] MW。加年份后太阳能为 −32.087 MW，聚类区间跨零；NOAA 重测区块 p=0.0753。S5 A 使用 3,000 次分解重抽样，S2 用 1,000 次，因此同一点值可有不同区间。 |
| 正文 §4.4、表 S5 D，`stab:formation` | 面板；`deepening/path_attenuation.py` | `analyze --rebuilt`、`tables --rerun-results` | `deepening/path_attenuation.json`。前两模型**已运行且一致**，全控制行**已运行但不一致** | 2,520.330 → 2,233.643 MW。全控制行的事件系数和推断差异见下文。 |
| 表 S5 后的太阳能暴露错位说明 | 面板；`solar_timing_check.py`；`results/archived/research_records/{RQ_result,deep_research_result}.md` | `analyze --rebuilt` | `deepening/solar_timing_check.json`。同口径两种时移核查**已运行但不一致**；历史规格**因缺少条件未能检查** | 原文约 2,095.9 [1,154.5, 3,169.7] MW。按现存 S2 时移规则，提前一小时为 2,223.311 [695.596, 3,661.585] MW（60 事件）；后一小时为 3,991.553 [3,188.793, 4,721.454] MW（16 事件）。两项复算保留原点月–小时和三小时太阳能结果，使用 3,000 次、种子 103。原讨论材料的时移描述不完全一致，未找到可确认原规格和种子的执行记录。 |
| 表 S6 A–B，`stab:bounds` | 面板；`deepening/mechanism_analysis.py` | `analyze --rebuilt`、`tables --rerun-results` | `deepening/mechanism_results.json` → `demand_persistence_refutation`、`wind_equivalence`。**已运行且一致** | 主需求上界 242.224 MW 小于 306.94 MW，P80 与稀疏 P95 超过判据。主风电速率估计 24.282 [−208.011, 321.872] MW/h，五组区间均在 ±500 MW/h 内。 |
| 正文 §4.5 表 5、表 S7 A–B，`tab:mitigation-summary` / `stab:moderation` | 面板和重新配对 NOAA 湿球/风速；`deepening/{moderation_cluster,moderation_noaa_validation,mechanism_analysis,mechanism_sensitivity,mitigation_followup}.py` | `analyze --rebuilt`、`tables --rerun-results` | `deepening/{moderation_cluster,moderation_noaa_validation,mechanism_results,mechanism_sensitivity,mitigation_followup}.json`。**已运行且一致** | 24,093 小时、1,893 高湿球、1,007 日期。主交互 −350.353 [−637.292, −63.414] MW/SD；NOAA −407.244 [−614.103, −200.384] MW/SD；长窗口及严格晚间区间跨零。表 S7 完整保留 27 个暖季规格及 5 个补充规格。 |
| 表 S8 A–C，`stab:buffers`，正文 §4.5 对应候选 | 面板；`deepening/mitigation_followup.py` | `analyze --rebuilt`、`tables --rerun-results` | `deepening/mitigation_followup.json`。**已运行且一致** | 主规格合计风光正增量交互 +306.203 MW/GW，风电正增量 −1,223.147 MW/GW，风速标准差/IQR 交互 −130.384/−696.178 MW/(m/s)。24 个规格保留了跨零和方向不一致的结果。 |
| 正文表 5 与表 S8 注，储能、需求响应与辅助服务 | 与暴露时点配对的运行记录缺失 | 无对应估计命令 | **因缺少条件未能检查** | 原研究未估计这些候选。 |
| 前期探索和其他模型内部对照 | `core_idea_analysis.py`、`explore_event_thresholds.py`、`independent_validation_counterfactual.py`、`independent_validation_openmeteo.py` | 默认流程未执行这些入口 | `results/archived/exploratory/`。**仅整理未重跑** | 保留初期系统和阈值结果、48 小时休斯敦测量对照、模型低风状态扰动及先前草图。 |

`paper_tables.py` 逐个提取两份 TeX 的表内统计数值，按表的行和面板连接到指定结果源。13 份 CSV 共对应 2,332 个数值位置，数字阈值形如 `<0.000001` 按不等式核对。样本标签里的规格和图表注释中的主要数字按上表另行定位。归档导出的 2,332 个位置全部匹配论文显示精度。重跑导出中，历史方法结果沿用归档，复算中共有 5 个数值位置与印刷精度不符，集中于 S5 D 最后一行。查看 [归档表导出](results/reproduced/tables/archived/) 和[复算差异 CSV](results/reproduced/tables/rerun/differences.csv)。

### S5 D 数值精度差异

| 量 | 论文 | 复算 |
|---|---:|---:|
| 全控制事件系数（MW） | 8.19 × 10⁻¹² | 8.3018 × 10⁻¹² |
| HC3 SE（MW） | 3.25 × 10⁻¹² | 2.7824 × 10⁻¹² |
| HC3 CI 下界（MW） | 1.83 × 10⁻¹² | 2.8484 × 10⁻¹² |
| HC3 CI 上界（MW） | 14.55 × 10⁻¹² | 13.7552 × 10⁻¹² |
| p | 0.0116 | 0.002848 |

压力由加进模型的需求、风电和太阳能变化代数确定。事件系数及残差同处浮点误差量级，HC3 标准误也极小。p 值对这一数值残差敏感。原论文及原结果保留原数值。

## 图形与底层结果

所有原图见 `results/paper/figures/{localized,supplementary}/`。重绘见 `results/reproduced/figures/{localized,supplementary}/`。同名 PDF 是归档和重绘之间的定位键。局部标签、图例或字体布局可能因 Matplotlib 版本和重绘代码略有变化。七份本地化 CSV 重建使用全精度数值，源图 CSV 的个别区间端点在最后一位有截尾差（小于 0.001，对应约 1 kW 的 MW 尺度），区级百分比保留两位显示精度。NOAA 的 `p_text` 原图 CSV 为 `<0.001`，重建输入记录 `0.000114`，绘图展示估计及区间。五张补图的可编辑中文图形由现有补图程序与原图中文标签恢复。补图 S6、S9 的图例位置与原图略有不同，绘图使用同一统计定义。

| 论文图及标签 | 绘图输入 | 代码与运行命令 | 结果及状态 |
|---|---|---|---|
| 正文图 1，`fig:zone-contributions` | `results/paper/figure_inputs/rq3_main.csv`、主样本区级 Welch 输出 | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq3_zone_contributions.pdf`。**已运行且一致**。条形和 Welch p 值取附表 S4 A。 |
| 正文图 2，`fig:component-paths` | `rq4_main.csv`、`deepening/mechanism_results.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq4_component_paths.pdf`。**已运行且一致**。1/3/4 小时需求按原符号显示。 |
| 正文图 3，`fig:wind-moderation` | `rq5_main.csv`、`deepening/moderation_cluster.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq5_wind_moderation.pdf`。**已运行且一致**。三种风速的 HC3 和聚类区间。 |
| 图 S1，`sfig:temporal` | `results/archived/method/independent_validation_temporal.json`，与复跑审计核对 | `figures/render_supplementary_figures.py`；`figures --rerun-results` | `supplementary/sup_temporal_audit.pdf`。绘图**已运行且一致**。底层预测训练**仅整理未重跑**。跨零的去交互标为空心。 |
| 图 S2，`sfig:system` | `main_effects/main_effects.json`、`robustness/robustness.json` | `figures/render_supplementary_figures.py`；`figures --rerun-results` | `supplementary/sup_system_robustness.pdf`。**已运行且一致**。九规格用条件区块点估计，前/后一小时的标签同 S2 表。 |
| 图 S3，`sfig:weather` | `rq2_validation.csv`、`independent_validation_weather_panel.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq2_validation_weather.pdf`。**已运行且一致**。四个 Pearson r 和一个 Jaccard。 |
| 图 S4，`sfig:zones` | `rq3_robustness.csv`、`deepening/zone_followup.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq3_leave_one_out.pdf`。**已运行且一致**。保留八个移除规格。 |
| 图 S5，`sfig:bounds` | `deepening/mechanism_results.json` 的需求上界与风电等效项 | `figures/render_supplementary_figures.py`；`figures --rerun-results` | `supplementary/sup_formation_bounds.pdf`。**已运行且一致**。+306.94 MW 和 ±500 MW/h 判据分别标出。 |
| 图 S6，`sfig:solar` | `deepening/{mechanism_results,mechanism_sensitivity,mechanism_noaa_validation}.json` | `figures/render_supplementary_figures.py`；`figures --rerun-results` | `supplementary/sup_solar_sensitivity.pdf`。**已运行且一致**。原图包含阈值、年份调整和 NOAA 重测，未绘制表 S5 后的历史时移说明。 |
| 图 S7，`sfig:wind-robust` | `rq5_robustness.csv`、`deepening/moderation_cluster.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq5_wind_robustness.pdf`。**已运行且一致**。三种风速 × 三个窗口的日期聚类区间。 |
| 图 S8，`sfig:noaa-wind` | `rq5_validation.csv`、`deepening/moderation_noaa_validation.json` | `figures/{figure_recipe,figure_inputs}.py`；`figures --rerun-results` | `localized/rq5_noaa_validation.pdf`。**已运行且一致**。同一 NOAA 交互系数的 HC3 和日期聚类区间。 |
| 图 S9，`sfig:buffers` | `deepening/mitigation_followup.json` | `figures/render_supplementary_figures.py`；`figures --rerun-results` | `supplementary/sup_mitigation_candidates.pdf`。**已运行且一致**。图为净风光正增量和站点离散度，风电正增量见表 S8 B。 |

## 交付检查

- 两份 README 的章节、路径、代码块、图表定位和结论逐项核对。原始及处理数据快照的 SHA-256 清单见 `data/snapshot_sha256.txt`。仓库所有交付研究文件均为本地文件。
- `python -B code/reproduce.py compile` 使用 XeLaTeX，将未改动的 TeX 副本和重绘图编译成 `results/reproduced/manuscripts/` 下的两份 PDF。编译缓存和临时文件位于仓库内。
- 默认流程通过分阶段入口限定读写范围。用 SHA-256 复核任务开始时已有的原 `analysis/`、`data/`、`paper/` 研究文件，数据、分析代码、统计产物和论文原件内容保持不变。原工作区的并行流程在此期间新增方法示意图物料并更新其独立控制记录。未重训 WSGRS、经典模型或消融，也未执行模型门控替换。仓库中保留已有评分、测试预测和诊断产物。研究工作区未保存序列化模型参数。
- 本次完成本地整理和核查，实时数据重下载及公开发布不在本轮检查范围。
