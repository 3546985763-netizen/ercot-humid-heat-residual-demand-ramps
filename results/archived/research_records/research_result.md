# 湿热—低风电复合状态下 ERCOT 八天气区对晚间残余需求爬坡的贡献异质性

## 结论摘要

本轮把核心 Idea 落地为一个可复核的小时面板，并在预先固定的暖季（5--9 月）、当地 18:00--20:00 起始小时、训练期月×小时风电 P20 和湿球 P90 规则下，研究复合状态与残余需求代理变化的条件关联。残余需求代理定义为

\[
R_t=D_t-W_t-S_t,
\qquad \mathrm{signed\ ramp}_{t,h}=R_{t+h}-R_t,
\qquad \mathrm{stress}_{t,h}=-\mathrm{signed\ ramp}_{t,h}.
\]

在主规格的 2,998 个晚间观测（复合事件 33 个）中，签名爬坡的事件—非事件差为 −1,534.7 MW（事件均值 −5,052.3、非事件均值 −3,517.6）；负号表示残余需求下降得更快，而不是把结果反向改写成“上升爬坡”。因此同时报告运营上直观的 stress：事件比非事件高 +1,534.7 MW。Welch 检验 p=.0438，月×小时固定效应 HC3 系数 +2,520.3 MW（95% CI [1,250.7, 3,790.0]，p<.001）。未经调整的日期块 bootstrap 很保守（95% CI [−367.5, 3,252.8]，p=.114）；预先定义、与月×小时固定效应对应的 cell-adjusted 日期块 bootstrap 为 +2,499.5 MW（95% CI [694.3, 4,061.9]，p=.008），主结论只采用后者作为主要稳健推断，并保留前者作为失败诊断。

八区需求侧差异显示贡献集中在 NORTH_C（+323.0 MW，p=.058）和 COAST（+144.2 MW，p=.133），其余区域较小或方向相反；这些是需求贡献，不是把系统风电分配到各区。WSGRS（Weather-State-Gated Residual Stacking）在同一时间切分上优于六种经典预测器；独立时间外审计也复核了该优势。结论限定为“在给定时间、滞后和观测供需条件下的关联”，不宣称天气的确定因果效应。

## 1. 数据、来源和 A--F 类型

| 类型 | 本轮实际使用与判断 |
|---|---|
| A 非结构化提取 | 不使用。核心变量均来自可下载的结构化官方小时数据，未把新闻、公告或文本标签冒充暴露。 |
| B 多源融合 | 使用。EIA-930 系统/子区、EIA 燃料 API、Open-Meteo/ERA5 八站天气、NOAA Global Hourly 和 ERCOT 官方天气区 HTML 通过 UTC 时间、区代码和代表站连接；NOAA/ERCOT 数据用于独立核验。 |
| C 间接代理测量 | 使用。`D-W-S` 明确称为 EIA 计量边界下的“残余需求代理”，不是全物理 ERCOT 净负荷；固定站湿球是天气区暴露的可复核代表测量。 |
| D 复合指标 | 不构造加权指数。复合暴露只是两个预注册条件（高湿球×低风）与晚间窗口的交集，避免人为权重。 |
| E 算术衍生变量 | 使用。Stull 湿球、`R=D-W-S`、1/3/4 小时差分、`stress=-signed ramp`、月×小时分位状态、八区需求差分均可由原始字段重算。 |
| F 直接已有数据 | 使用。EIA、NOAA、ERCOT 官方公开数据和 Open-Meteo/ERA5 存档均保留 URL、字段和检索记录。 |

### 数据获取和处理

- EIA-930 六个月官方文件保存在 `data/raw/eia/`（2019--2025，系统 BALANCE 和八区 SUBREGION），筛选 `Balancing Authority=ERCO` 后得到 `data/processed/eia_erco_balance.csv`（58,343 行）和 `eia_erco_subregion.csv`（466,744 行，8 区×58,343 小时）。2019-01--05 的八区 `Demand (MW)` 缺失，未填零或插值，因此完整八区面板从 2019-06-01 开始。
- EIA fuel-type API 的 `WND`/`SUN` 原始 JSON 在 `data/raw/eia_api/`，处理为 `eia_erco_fuel.csv`（116,684 行）。EIA 文件采用 `UTC Time at End of Hour`；API 与平衡文件的同标签 WND/SUN 逐小时 MAE=0、相关系数=1，故不人为平移，并在报告中保留 hour-ending 约定。
- 八站 Open-Meteo/ERA5 小时天气原始 JSON 在 `data/raw/openmeteo/`，处理为 `openmeteo_weather.csv`（437,760 行，54,720 小时×8 区）。每站先按温度和露点用 Stull 近似计算湿球，再按小时取八站简单均值；站点是空间锚点，不声称面积加权天气区平均。
- `analysis/build_study_panel.py` 连接需求、风光、八区需求和天气，得到 `data/processed/study_panel.csv`（54,689 行×61 列，2019-06-01--2025-08-27 UTC）；因必需字段缺失删除 31 小时，不做模型插补。连续 3 小时目标进一步保留 54,598 行。
- 所有暴露阈值只用按日期前 60% 的训练集拟合；风电低分位按 `(local_month, local_hour)` 分组，避免季节性风电周期混入事件定义。`analysis/exploration_log.md` 保留了初始 local-hour 口径失败、月×小时修正、阈值探索和未通过规格。

## 2. 方法创新：WSGRS

核心困难是：普通负荷惯性模型会把夜间太阳下坡、日历周期和低风复合状态混在一起；单一非线性模型又难以在少量复合事件上稳定校准。WSGRS 保留一个 Ridge 负荷惯性基线（当前供需、日历、残余需求和爬坡滞后），再在基线残差上训练普通状态和复合状态两个 HistGradientBoosting 专家，并以湿球异常、月×小时低风缺口和晚间指示构成平滑门控。湿球×低风交互项只在注册的复合状态中开放，避免普通时段交互项吸收季节周期。

实现入口为 `analysis/method_experiment.py`；同一特征、同一日期切分（60% train / 20% validation / 20% test）和同一 MAE、RMSE、R² 指标比较。WSGRS 实际用于主 Idea 的状态标记、测试期模型预测和低风状态反事实；主分析使用 `analysis/main_effect_robustness.py` 的嵌套结果。

### 六种经典方法比较

下表来自 `analysis/results/method_comparison.json`；六种经典方法为 SeasonalNaive、Ridge、RandomForest、ExtraTrees、HistGradientBoosting、KNN。所有模型使用相同的有限评价行（验证 10,919、测试 10,759；规则为目标值与同小时上一周 ramp 均非缺失）。复合子集只有 3--4 个测试小时，因此总体测试 MAE/RMSE 是主要预测指标，复合子集只作诊断。

| 方法 | 验证 MAE | 验证 RMSE | 测试 MAE | 测试 RMSE | 测试 R² |
|---|---:|---:|---:|---:|---:|
| WSGRS | **861.0** | **1,228.1** | **1,274.5** | **1,886.5** | **.9284** |
| SeasonalNaive | 3,280.5 | 4,316.0 | 4,005.5 | 5,387.2 | .4159 |
| Ridge | 1,143.9 | 1,625.8 | 1,556.2 | 2,264.3 | .8968 |
| RandomForest | 1,393.7 | 1,958.0 | 2,160.5 | 3,091.8 | .8076 |
| ExtraTrees | 1,360.4 | 1,904.5 | 2,120.9 | 3,036.4 | .8144 |
| HistGradientBoosting | 1,234.5 | 1,700.5 | 1,882.2 | 2,672.4 | .8563 |
| KNN | 2,168.1 | 2,875.6 | 2,800.7 | 3,792.5 | .7105 |

WSGRS 相对测试集最强经典 Ridge 的 MAE 下降约 18.1%，RMSE 下降约 16.7%；验证集和测试集方向一致。独立重算的逐日配对区块 bootstrap 也显示相对 Ridge 的 MAE 改善 +283.2 MW（95% CI [265.1, 300.6]，双侧置换 p=.00083）。

### 消融实验

完整模型与各消融使用相同切分和训练设置；结果来自 `analysis/results/method_comparison.json`（完整复核输出另存于 `analysis/results/ablation_comparison.json`）。

| 版本 | 关闭/移除模块 | 测试 MAE | 测试 RMSE | 相对完整 MAE 增量 |
|---|---|---:|---:|---:|
| WSGRS | 完整模型 | **1,274.5** | **1,886.5** | 0 |
| WSGRS_no_gate | 单一残差专家、无平滑门控 | 1,275.2 | 1,887.9 | +0.7 |
| WSGRS_no_interaction | 去除湿球×低风交互 | 1,275.0 | 1,887.5 | +0.5 |
| WSGRS_no_residual | 只保留 Ridge 基线 | 1,562.7 | 2,268.0 | +288.2 |
| WSGRS_no_lag | 去除残余需求/爬坡滞后 | 4,302.7 | 5,564.8 | +3,028.2 |
| WSGRS_hard_gate | 硬事件标签替代平滑门控 | 1,275.2 | 1,887.9 | +0.7 |

滞后项和残差专家是主要贡献；门控与交互在总体 MAE 上是小幅但一致的改善，复合子集因样本极少不稳定。早期 max-iter 筛选曾出现去交互略优，已在探索日志保留并用正式迭代复核，未选择性删除。

## 3. 主分析与八区异质性

主分析只引用 `analysis/results/main_effects/main_effects.json` 和同目录 CSV/图。训练期阈值为湿球 P90=24.2516°C，风电按月×小时 P20（全局默认切点约 5,038 MW）；样本限定 5--9 月、当地 18--20 时，3 小时窗口，`D-W-S` 口径，共 2,998 行、33 个复合事件和 2,965 个非事件。

### 系统效应（签名 ramp 与 stress）

| 结果变量 | 事件均值 | 非事件均值 | 差值（事件−非事件） | Welch p | 月×小时 HC3（95% CI） | cell-adjusted block bootstrap（95% CI；p） |
|---|---:|---:|---:|---:|---:|---:|
| signed ramp `R(t+3)-R(t)` | −5,052.3 | −3,517.6 | **−1,534.7** | .0438 | −2,520.3 [−3,790.0, −1,250.7], p<.001 | −2,499.5 [−4,061.9, −694.3]; .008 |
| stress `−[R(t+3)-R(t)]` | 5,052.3 | 3,517.6 | **+1,534.7** | .0438 | +2,520.3 [1,250.7, 3,790.0], p<.001 | **+2,499.5 [694.3, 4,061.9]; .008** |

未调整日期块 bootstrap 的 stress CI 为 [−367.5, 3,252.8]、p=.114，未通过预设显著性；这项失败诊断保留在 JSON。由于事件按月×小时定义，cell-adjusted block bootstrap 与 HC3 的条件对象一致，作为主稳健推断。图 `analysis/results/main_effects/stress_event_contrast.png` 和 `zone_stress_contributions.png` 可视化该结果。

### 八区需求贡献

下表来自 `analysis/results/main_effects/zone_contributions.csv`。它只分解八区需求变化，不分配八区风电；p 值为区内事件—非事件 Welch 诊断，不能替代多重比较校正后的区际因果检验。

| 区 | 事件 stress 均值 | 非事件 stress 均值 | 差值 MW | Welch p | 差值占八区差值和 |
|---|---:|---:|---:|---:|---:|
| COAS | 1,804.6 | 1,660.5 | +144.2 | .133 | 29.7% |
| EAST | 277.1 | 276.0 | +1.1 | .944 | 0.2% |
| FWES | 39.5 | 83.8 | −44.4 | .097 | −9.1% |
| NCEN | 2,739.5 | 2,416.6 | **+323.0** | .058 | **66.5%** |
| NRTH | 196.5 | 181.8 | +14.7 | .305 | 3.0% |
| SCEN | 1,250.1 | 1,184.9 | +65.2 | .379 | 13.4% |
| SOUT | 517.8 | 525.1 | −7.4 | .700 | −1.5% |
| WEST | 172.3 | 183.2 | −10.9 | .447 | −2.2% |

因此支持的空间结论是“压力差主要由 NORTH_C、其次 COAST 承担，其他区异质且不一致”，而不是声称八区全部显著或存在区级风电效应。WSGRS 测试期 gate-off 模型对照（同目录 `main_effects.json`）在 3 个事件小时上的 stress 差为 +144.7 MW，日期块 CI [133.1, 164.1]；事件日期很少，故只作模型方向核验。

作为补充的全期 WSGRS 机制审计，`analysis/results/main_effects.json` 还把物理状态保持不变、仅关闭 compound gate 的预测差记为 signed ramp +240.5 MW（配对 p=.002；17 个事件日期的块 CI [116.1, 432.4]）；若把观测风电提高到月×小时 P20，模型给出的 signed change 为 −1,093.5 MW，即 stress 增加约 1.09 GW。这两个量分别回答“门控模块是否识别了预期方向”和“低风物理状态的模型对照”，均是模型关联诊断，不是因果干预。

## 4. 稳健性分析：成功与失败

所有稳健性只引用 `analysis/results/robustness/robustness.json` 和 `robustness.csv`；阈值仍在训练期拟合，stress 为正表示更大的残余需求下降幅度。

### 支持主方向的预先规格

| 规格 | 事件数 | stress 差值 MW | Welch p | 调整后 block-bootstrap 95% CI | 结论 |
|---|---:|---:|---:|---:|---|
| P80×P20，3 h | 62 | +2,411.6 | <.001 | [2,140.9, 4,383.9]，p<.001 | 通过 |
| P90×P20，1 h | 33 | +1,229.5 | <.001 | [425.0, 1,921.1]，p=.008 | 通过 |
| P90×P20，4 h | 33 | +1,638.3 | .047 | [1,058.2, 4,226.2]，p=.006 | 通过 |
| 天气滞后 +1 h | 60 | +1,999.0 | <.001 | [1,618.0, 4,113.2]，p<.001 | 通过 |
| 剔除日降水 P99 日期 | 33 | +1,462.3 | .054 | [799.2, 4,123.0]，p=.004 | 通过 |

这些结果覆盖替代湿球阈值、1/4 小时结果窗口、天气滞后和异常降水日期剔除，均保持 stress 正向；因此最终支持结论不依赖单一 3 小时设置。

### 未通过规格（保留而不纳入支持性结论）

- P95×P20：只有 16 个事件，未达到预设事件数下限 20；未调整 block CI [−18.1, 4,497.1]，p=.054。调整后 CI 虽为正，但不以稀疏事件规格替代主规格。
- `D-W`（不扣太阳能）：stress 差 +510.6 MW，Welch p=.104，HC3 p=.184，调整后 CI [−341.5, 1,319.8]，p=.288，方向不够稳定。
- 天气滞后 −1 h：stress 差 +2,129.9 MW，但事件数 16，按预设事件数规则失败。
- 主规格未经 cell 调整的日期块 bootstrap 也不通过（p=.114）；该结果没有被删除，而是与预先对应的月×小时条件推断并列报告。

## 5. 独立验证

### (1) ERCOT 官方 HTML 与 EIA 子区 API

`analysis/independent_validation_ercot.py` 对 2024-12-31 官方天气区 HTML 的 3 个 CST 小时×8 区与 EIA API 做 UTC 07:00--09:00 对齐：24 格点最大绝对差 0.49 MWh、平均绝对差 0.233 MWh、Pearson r=.999999998，预设 PASS。原始和结果在 `data/raw/ercot_official_20241231_sample.csv`、`data/processed/independent_validation_ercot.csv` 和 `analysis/results/independent_validation_ercot.json`。

### (2) NOAA Global Hourly 与 Open-Meteo/ERA5 八站替代测量

56 个年度 NOAA 文件已实际保存在 `data/raw/noaa/`，整理后与 Open-Meteo 八站共同覆盖 436,943 个站点小时；湿球有效 436,674，湿球 MAE=.917°C、r=.987，温度 r=.976，湿球 P90 Jaccard=.614，预设 PASS。脚本和结果为 `analysis/independent_validation_weather_panel.py`、`analysis/results/independent_validation_weather_panel.json`。ERA5 吸收观测，这项验证是替代测量一致性，不是完全独立因果证据。

### (3) 时间外预测审计

`analysis/independent_validation_temporal.py` 独立重算日期切分和 3 小时目标，在 2024-05-29--2025-08-27 的 456 个测试日期、10,759 个共同评价预测上复核 WSGRS MAE=1,274.5、RMSE=1,886.5、R²=.928；相对 Ridge 的逐日块配对改善 +283.2 MW（95% CI [265.1, 300.6]，p=.00083），相对另外五个经典模型亦为正。该验证检验时间外预测区分度，不把模型性能写成因果效应。

补充的 `analysis/independent_validation_counterfactual.py` 在测试期仅有 2 个复合事件日期，低风状态置零的模型对照方向为 +604.5 MW、bootstrap CI [512.3, 696.6]，但符号置换 p=.51；因此只作为方向性补充，不用它替代上述三项独立验证。

## 6. 局限、解释边界和可复现命令

1. `D-W-S` 是 EIA 平衡区计量口径的残余需求代理，不等于全物理 ERCOT 净负荷；风电出力还可能包含限电、检修、输电约束或调度选择。结果是条件关联，不是确定因果。
2. 八个固定代表站不是天气区面积加权平均；NOAA–ERA5 一致性只能证明替代测量大体稳定，不能消除空间代表性偏差。
3. 复合事件稀少（主规格 33 小时，测试 gate-off 3 小时/2 个日期）；区级 p 值未经全面多重比较校正，空间排序应视为探索性贡献分解。
4. 2019-01--05 八区需求缺失导致八区完整案例从 2019-06 开始；没有填补。异常降水、阈值和天气滞后失败规格已保留。
5. WSGRS 的反事实是模型对照；它保持滞后和观测变量固定，并不等于实际改变风电的政策/物理干预。

从原始数据重建并复核本报告的主要命令（正式运行统一使用 `.venv_analysis/bin/python`）：

```bash
.venv_analysis/bin/python analysis/download_and_build_data.py --eia-only
.venv_analysis/bin/python analysis/download_fuel_api.py
.venv_analysis/bin/python analysis/download_openmeteo_panel.py
.venv_analysis/bin/python analysis/download_and_build_data.py --noaa-only
.venv_analysis/bin/python analysis/build_study_panel.py
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2 \
  .venv_analysis/bin/python analysis/method_experiment.py --panel data/processed/study_panel.csv
.venv_analysis/bin/python analysis/run_ablation.py --panel data/processed/study_panel.csv --max-iter 220
.venv_analysis/bin/python analysis/main_effect_robustness.py --panel data/processed/study_panel.csv --n-boot 1000
.venv_analysis/bin/python analysis/independent_validation_ercot.py
.venv_analysis/bin/python analysis/independent_validation_openmeteo.py
.venv_analysis/bin/python analysis/independent_validation_weather_panel.py
.venv_analysis/bin/python analysis/independent_validation_temporal.py
.venv_analysis/bin/python analysis/independent_validation_counterfactual.py
```

主要可复核产物包括 `data_inventory.md`、`analysis/exploration_log.md`、`analysis/results/method_comparison.json`、`analysis/results/ablation_comparison.json`、嵌套的 `analysis/results/main_effects/` 和 `analysis/results/robustness/`，以及上述三个独立验证 JSON/CSV。所有结论均以这些真实下载、处理和输出为依据；未把失败规格或 ERA5 替代测量夸大为完全独立的因果证据。
