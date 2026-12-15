# 深入研究结果：湿热 × 低风复合状态下 residual-ramp stress 的形成与缓解机制

**完成日期：** 2026-11-30  
**研究范围：** ERCOT（EIA-930 系统/八子区负荷、EIA WND/SUN、Open-Meteo/ERA5 八代表站天气），2019-06-01–2025-08-27，小时级。  
**结论性质：** 主结果和机制结果都是观察性、条件关联；文中的“支持”是统计路径或条件缓解支持，不是未经识别设计的因果干预结论。

## 1. 已有 RQ1 与本轮机制类型判断

### 1.1 RQ1 和主结果

已确认的 RQ1 是：在 ERCOT 夏季（5–9 月）当地 18:00–20:00，训练期月×小时湿球温度 P90 且同月×小时风电 P20 的复合状态，是否对应未来 residual demand ramp 的异常压力？残余需求代理为

\[
R_t=D_t-W_t-S_t,\qquad \mathrm{stress}_{t,h}=-(R_{t+h}-R_t).
\]

主规格（P90/P20，h=3）有 2,998 个完整晚间小时，其中 33 个事件、2,965 个非事件。事件 stress 均值 5,052.3 MW，非事件 3,517.6 MW，原始差异 **+1,534.7 MW**（Welch p=.0438）。月×小时固定效应 HC3 事件系数 **+2,520.3 MW**（SE 647.8，95% CI [1,250.7, 3,790.0]，p<.001）；预先保留的未经调整日期块 bootstrap 失败（+1,534.7，CI [−367.5, 3,252.8]，p=.114），而与固定效应估计对应的 cell-adjusted 日期块 bootstrap 为 **+2,499.5 MW**（CI [694.3, 4,061.9]，p=.008）。因此主结果依照原计划以固定效应/调整块推断通过，但不作因果解释。

符号很重要：注册目标是 signed ramp `R(t+3)-R(t)`，晚间太阳轨迹通常使它为负；本文把其相反数 stress 作为运行风险展示，正值代表更大的 residual 向下移动，不是把负的 signed ramp 偷换成正向上爬坡。

### 1.2 为什么两类机制都做

这是一个需要缓解的运行风险，而不是有益现象。形成机制回答“湿热×低风为何在晚间形成更大的 residual stress”，缓解机制回答“哪些可观测的风储备/灵活性条件会削弱它”。两类有独立意义，按要求先做形成、再做缓解。形成候选中没有得到支持的理论路径继续做了有意义效应上界或等效性反证；缓解候选中未获支持者保留测量和识别边界，不以普通不显著冒充反证。

## 2. 共同数据、方法和文献检索

### 2.1 数据和新测量

主面板为 `data/processed/study_panel.csv`（54,689 行×61 列）。所有机制变量都由同一 UTC 排序面板严格计算 h=1、3、4 的前向差分；断点设为缺失，不插值、不填零。新增派生量、连接键、覆盖和局限已写入 [`data_inventory.md`](data_inventory.md)。关键结果文件和代码如下：

- 形成分解、风等效性、暖季调节：[`analysis/deepening/mechanism_analysis.py`](analysis/deepening/mechanism_analysis.py)；机器结果在 `analysis/results/deepening/`。
- 年份固定效应/日期聚类边界：[`mechanism_sensitivity.py`](analysis/deepening/mechanism_sensitivity.py)、[`mechanism_sensitivity.json`](analysis/deepening/mechanism_sensitivity.json)。
- 净风光和空间代理追加检验：[`mitigation_followup.py`](analysis/deepening/mitigation_followup.py)、[`mitigation_followup.json`](analysis/deepening/mitigation_followup.json)。
- 区域集中 leave-one-zone-out 反证：[`zone_followup.py`](analysis/deepening/zone_followup.py)、[`zone_followup.json`](analysis/deepening/zone_followup.json)。
- 风缓解的日期聚类：[`moderation_cluster.py`](analysis/deepening/moderation_cluster.py)、[`moderation_cluster.json`](analysis/deepening/moderation_cluster.json)。
- 路径系数衰减：[`path_attenuation.py`](analysis/deepening/path_attenuation.py)、[`path_attenuation.json`](analysis/deepening/path_attenuation.json)。
- NOAA 湿球重测的 F3 独立测量检查：[`mechanism_noaa_validation.py`](analysis/deepening/mechanism_noaa_validation.py)、[`mechanism_noaa_validation.json`](analysis/deepening/mechanism_noaa_validation.json)。
- NOAA 风速/湿球重测的 B1 独立测量检查：[`moderation_noaa_validation.py`](analysis/deepening/moderation_noaa_validation.py)、[`moderation_noaa_validation.json`](analysis/deepening/moderation_noaa_validation.json)。
- 事前计划和全部轮次：[`research_plan.md`](analysis/deepening/research_plan.md)、[`exploration_log.md`](analysis/deepening/exploration_log.md)。

湿球、风速和降水来自八个代表站；完整 NOAA 独立测量核验覆盖 436,943 个站点—小时重叠，湿球 MAE 0.917°C、相关系数 .987，P90 事件 Jaccard=.614。该验证支持测量可用性，但不把 ERA5 代表站当作面积加权风场。EIA 子区与 ERCOT 官方天气区样本也已独立核验（24 个 cell，最大绝对差 .49 MWh，r=.999999998）。

### 2.2 推断与反证规则

主机制估计同时报告原始 Welch、月×小时 HC3 和 cell-adjusted 日期块 bootstrap。事件阈值只在前 60% 日期训练并冻结。事前把“有意义的形成路径”定为主 stress 差异的 20%，即 306.94 MW；低风恢复候选的等效性界限定为 ±500 MW/h。等效性/上界只用于排除具有研究意义的路径，不用于宣称效应为零。多候选、多窗口和失败规格全部保留。

### 2.3 相似文献和理论来源

检索覆盖湿度—冷负荷、Texas/ERCOT residual/duck curve、风电持续性/地理平滑、需求响应/储能与复合极端事件。优先使用同行评审论文或官方技术报告；本次没有独立核验每篇论文在某一年度的 JCR/SJR 分区，因此不硬性声称 Q1/Q2。主要理论依据包括：

- 湿度是冷负荷的重要维度，单用干球温度会低估 Texas 等高耗能州的极端冷负荷：Maia-Silva, Kumar and Nateghi (2020), *Nature Communications*, DOI [10.1038/s41467-020-15393-8](https://doi.org/10.1038/s41467-020-15393-8)。
- 长期热暴露/湿度可能造成负荷路径依赖：Wang and Bielicki (2018), *Energy*, DOI [10.1016/j.energy.2017.10.037](https://doi.org/10.1016/j.energy.2017.10.037)。
- Texas 小时太阳与负荷的净负荷/灵活性错配、太阳出力轨迹和不可用 PV：Denholm and Margolis (2007), *Energy Policy*, DOI [10.1016/j.enpol.2006.10.014](https://doi.org/10.1016/j.enpol.2006.10.014)；官方研究记录也明确其使用 Texas 2000 年小时太阳和负荷数据及传统机组灵活性约束。[NLR bibliographic record](https://research-hub.nlr.gov/en/publications/evaluating-the-limits-of-solar-photovoltaics-pv-in-traditional-el-2/)
- 风电空间聚合在 Texas 20 个风场可显著降低小于约 24 小时尺度的变异，但存在递减回报：Katzenstein, Fertig and Apt (2010), *Energy Policy*, DOI [10.1016/j.enpol.2010.03.069](https://doi.org/10.1016/j.enpol.2010.03.069)；原文报告四场互联在 1 小时尺度可减少约 87% 的单场变异，同时进一步扩展的边际收益很小。
- 温敏可移负荷/热储能可以压平日内波动，但这是反事实潜力而非本面板观测到的 DR：Roberts et al. (2022), *iScience*, DOI [10.1016/j.isci.2022.104940](https://doi.org/10.1016/j.isci.2022.104940)，开放全文 [PMC9450160](https://pmc.ncbi.nlm.nih.gov/articles/PMC9450160/)。该文在包含 ERCOT 的 31 个区域中估计，移时一半温敏负荷可使日内标准差平均下降约 76.9%。
- 储能/需求响应提供爬坡、调节和能量移时服务，但受功率、SOC、持续时间和扩容反馈约束：Denholm and Margolis (2007) 的储能扩展 DOI [10.1016/j.enpol.2007.03.004](https://doi.org/10.1016/j.enpol.2007.03.004)；NREL 官方报告 [Denholm et al. (2016)](https://research-hub.nlr.gov/en/publications/demand-response-and-energy-storage-integration-study/)。

## 3. 现象形成机制识别

### 3.1 研究目标和候选清单

目标是把 RQ1 的事件—stress 关系拆成需求、风电和太阳三个有时间顺序的路径，并检查区域集中是否提供竞争解释。候选和事前预测如下：

| 编号 | 理论路径和核心预测 | 变量/判定 | 第一轮状态 |
|---|---|---|---|
| F1 | 湿热→空调/热惯性→未来需求下降较慢或上升；应有正的事件—`ΔD` 差异，至少贡献 306.94 MW | `ΔD_h`，HC3/块区间及上界等效性 | **稳健反证（仅限“有意义的正向路径”）** |
| F2 | 低风状态后风电恢复，`ΔW_h` 为正且成为主要 stress 路径 | `ΔW_h` 转 MW/h；±500 MW/h 等效界限 | **稳健反证（主要恢复路径）** |
| F3 | 傍晚太阳可用性/过渡改变 residual ramp；`ΔS` 的事件差为正且占据实质比例 | `ΔS_h`、`stress` 恒等式、h/阈值/天气时点稳健性 | **稳健支持** |
| F4 | 湿热冲击由单一大区集中并主导系统差异（可反证的窄命题） | 八区需求 stress、区域 leave-one-out | **稳健反证“单一区域主导”版本；未能识别细粒度区域路径** |

### 3.2 第一轮主分析：D-W-S 精确分解

P90/P20、h=3 的原始 event−control 差异（MW）为：

| 路径 | 原始差异 | stress 恒等式贡献 | 月×小时 HC3 系数（95% CI） | cell/date bootstrap（95% CI） |
|---|---:|---:|---:|---:|
| `ΔD` | −475.4 | `−ΔD` 贡献 +475.4 | −322.5 [−729.8, 84.7] | −319.8 [−858.8, 250.4] |
| `ΔW` | +35.1 | +35.1 | +109.0 [−501.4, 719.4] | +108.1 [−659.5, 951.8] |
| `ΔS` | +1,024.1 | +1,024.1 | **+2,088.8 [719.7, 3,457.9]** | **+2,071.5 [109.4, 3,663.8]** |
| `ΔR` / stress | −1,534.7 / +1,534.7 | 合计 +1,534.7 | stress +2,520.3 [1,250.7, 3,790.0] | stress +2,499.5 [758.1, 4,109.2]（机制脚本） |

原始分解和固定效应分解不同，是因为事件在小时 cell 中并不均衡；报告两者而不挑选有利比例。固定效应分解中太阳路径约占调整 stress 的 83%，需求约 13%，风约 4%。`path_attenuation.json` 显示仅控制 `ΔD` 时事件系数从 2,520.3 降到 2,233.6 MW，控制全部三个分量后归零，符合恒等式而不是额外的因果中介证明。

### 3.3 F1：热负荷持续的反证与边界

主结果的 `ΔD` 是负的，表示事件小时之后需求下降得更快而非“持续抬高”。为避免把普通不显著当反证，事前将至少 +306.94 MW 的正向需求路径作为研究意义门槛，并用固定效应 HC3 与 cell/date 区间检查：

| 规格 | 事件数 | HC3 95% CI | cell/date 95% CI | 上界是否低于 +306.94 |
|---|---:|---|---|---|
| P90/P20, h=1 | 33 | [−313.7, 121.6] | [−365.9, 182.1] | 是/是 |
| P90/P20, h=3 | 33 | [−729.8, 84.7] | [−850.5, 242.2] | 是/是 |
| P90/P20, h=4 | 33 | [−980.4, 37.5] | [−1,134.3, 254.0] | 是/是 |
| P90/P30, h=3 | 52 | [−484.5, 162.5] | [−600.6, 302.9] | 是/是 |

P80/P20 h=3 的 block 上界 355.4 MW、P95/P20 只有 16 个事件且上界 531.6 MW，均作为精度限制保留。加入 calendar-year FE 后 h=3 `ΔD` 为 −555.8（HC3 CI [−977.0, −134.7]；日期聚类 [−1,107.5, −4.2]）。

**判断：** 在本研究对象、18–20 时段和 residual-down-ramp 结果下，数据稳健排除了“热负荷持续解释至少 20% 正向 stress”的命题；不能据此否定湿度对负荷水平、其他时段或建筑热惯性的普遍理论。理论贡献是适用边界/有限挑战：湿热—空调理论在本风险窗口并未转化成所预测的正向 future-demand-ramp 通道。

### 3.4 F2：低风恢复的反证

主 h=3 `ΔW` 的 HC3 CI [−501.4, 719.4] 很宽，因此追加了跨 h 的 MW/h 聚合并预先固定 ±500 MW/h 的等效范围。P90/P20 的 HC3 估计 +24.5 MW/h（CI [−172.3, 221.3]），cell/date CI [−208.0, 321.9]；P80/P20、P90/P30、P90/P10 和 P95/P20 的 cell/date CI 分别为 [−215.0,237.2]、[−80.7,380.0]、[−273.7,336.2] 和 [−227.3,480.7]，全部落在 ±500 MW/h 内。

**判断：** 稳健反证“低风后大幅恢复是主要形成路径”；不是证明风电变化为零。F2 的理论边界是：低风持续/风电天气型理论可能在更长时间尺度、不同风区或风场级数据上成立，但在本复合事件的 1–4 小时 residual stress 中没有达到有意义的主路径。

### 3.5 F3：太阳可用性/傍晚过渡的支持与年份边界

主结果已给出 h=3 的正向 `ΔS` 路径。这里的符号解释是：事件组的太阳 ramp 相对控制组**较不负**，因此 residual demand 的晚间下降/压力差异更大；不是说太阳出力增加会造成压力。支持检验如下：

| 稳健性 | `ΔS` HC3 估计（95% CI） | cell/date 估计（95% CI） |
|---|---|---|
| h=1 | +1,138.6 [586.1, 1,691.2] | +1,129.2 [406.8, 1,786.9] |
| h=4 | +2,071.9 [677.9, 3,466.0] | +2,054.7 [112.8, 3,659.2] |
| P80/P20, h=3 | +3,119.0 [2,222.8, 4,015.1] | +3,067.6 [1,796.0, 4,112.5] |
| P90/P30, h=3 | +2,432.9 [1,305.0, 3,560.9] | +2,403.0 [808.8, 3,853.3] |
| 天气状态 t+1、结果仍 t→t+3 | — | +2,095.9 [1,154.5, 3,169.7] |

P95/P20（16 个事件）仍为 +2,501.7 MW、HC3 CI [804.1,4,199.3]，但只作为稀疏性补充，不能替代主样本。作为重要边界，加入 calendar-year FE 后 h=3 `ΔS` 为 −32.1（HC3 CI [−716.1,651.9]；日期聚类 [−742.1,677.9]），stress 为 +706.1（HC3 CI [−153.8,1,566.0]）。这说明 pooled month×hour 证据与太阳装机/年份组成变化部分共线。

独立测量检查把 NOAA Global Hourly 八站湿球按 UTC 小时聚合，重新估计事件（25 个事件、2,998 个小时；太阳和负荷仍是同一 EIA 序列）。F3 的 `ΔS` HC3 为 +2,452.0 MW（95% CI [595.0,4,308.9]，p=.0097）；由于事件日期稀疏，cell/date CI [−219.1,4,789.7] 跨零。它支持湿球测量替换后的方向，但不被当作独立结果复制或替代主稳健性。

**判断：** F3 在事前注册的月×小时设计、h=1/3/4、替代阈值及天气时点下获得稳健支持，是本轮形成机制的好结果；其理论贡献是把既有 Texas duck-curve/太阳过渡理论扩展到“湿热×低风条件下的复合 residual stress”，同时识别“不能与年份/资源组合趋势完全分离”的边界。不能把它写成无条件因果太阳干预。

### 3.6 F4：区域集中竞争解释

八区直接贡献没有形成一致的单区路径：NCEN 原始 stress +323.0 MW（Welch p=.058；cell/date +251.6，CI [−66.8,690.6]），COAS +144.2（cell/date −12.7，CI [−202.2,168.0]），其余区域多为小幅或跨零。为继续反证“某一大区主导”，`zone_followup.py` 从系统需求中逐一移除每个区的需求变化，再重算 P90/P20、h=3 的月×小时 stress：8 个 leave-one-zone-out HC3 系数均为 +2,358.6 至 +2,548.3 MW，cell/date 95% CI 下界为 +635.4 至 +877.8 MW，均保持正向。事件日期可形成对比的数量仅 12 个，故不能识别更细的区域传导路径；但可以稳健反证“单一区域是必要/主导来源”。F4 的理论贡献是空间集中假设的边界，而不是对所有空间传导理论的否定。

## 4. 现象缓解机制识别

### 4.1 研究目标和候选清单

缓解分析寻找在高湿热状态下能够减小未来 stress 的保护性条件。候选如下：

| 编号 | 保护路径和核心预测 | 测量 | 状态 |
|---|---|---|---|
| B1 | t 时点更高的空间风储备/可用风速削弱高湿热→stress 传导 | 高湿球×8站风速 median/mean/p10；未来 h stress | **稳健支持** |
| B2 | 风光净增量或太阳下降可作为缓冲 | event×`max(ΔW+ΔS,0)`、替代 h/阈值 | 未获支持，结果不稳定 |
| B3 | 空间多样性/地理平滑降低事件 stress | 8站风速 SD/IQR 代理 | 未获支持，代理精度不足 |
| B4 | 电池 SOC、DR、辅助服务直接缓解 | 需要调度/价格/SOC | 暂不可检验 |

### 4.2 B1 主分析：高湿热 × 风储备调节

主模型使用暖季所有小时（不是只用 33 个稀疏复合小时），month×hour FE，结果为未来 h 小时 stress，调节变量在 t 时点测量，避免把未来风变化当作已发生的缓解。P90 高湿球指示与八站风速 median 的交互为 **−350.4 MW/风速 SD**（HC3 SE 79.4，95% CI [−505.9,−194.8]，p=1.0×10⁻⁵；n=24,093，1,893 个高湿球小时）。负号符合保护性预测。

适合的稳健性如下：

1. **时间窗口替换：** h=1 −145.4（HC3 CI [−203.5,−87.3]；日期聚类 CI [−232.8,−58.0]），h=4 −382.9（HC3 [−580.6,−185.3]；日期聚类 [−767.6,1.7]）。h=4 的日期聚类跨零已如实保留；h=1 和主 h=3 日期聚类仍排除零（主 h=3 [−637.3,−63.4]）。
2. **替代测量：** 用八站 mean，h=1/3/4 交互 −104.6/−231.7/−236.1，HC3 区间均低于零；用 p10 代理，h=1/3/4 为 −131.1/−273.8/−261.4，区间也均低于零。
3. **替代结果口径和聚类：** 去掉太阳形成 `R_dw=D−W`，median 风交互 h=1/3/4 为 −183.1/−471.2/−550.4，95% 区间均低于零；按 local date 聚类而非 HC3，h=3 为 −350.4 [−637.3,−63.4]。严格限定当地 18–20 的 h=3 方向仍负但 CI [−1,061.8,176.2] 宽，表明事件稀疏是边界。

独立测量验证进一步把 t 时点湿球和风速换成 NOAA 八站中位数（24,078 个暖季小时、3,470 个高湿球小时），B1 交互为 −407.2 MW/SD，HC3 CI [−545.7,−268.8]、p<.001；日期聚类 CI [−614.1,−200.4]。结果仍使用 EIA residual stress 作为 outcome，因此是关键天气测量的独立重测验证，不是完全独立的 outcome 复制。

另一个直接但更机械的补充是 event×`max(ΔW,0)`：P90/P20 h=3 交互 −1,223 MW/GW（HC3 CI [−2,111,−335]；日期聚类 [−2,292,−154]），h=4 −1,016 MW/GW（日期聚类 [−1,761,−270]），P80/P20 h=3 HC3 −559 MW/GW（日期聚类区间跨零）。由于该变量也是 stress 恒等式的一部分，这只作为路径一致性证据，不替代 t 时点风速调节主分析。

**判断：** B1 得到主分析、时间窗口、替代测量、去太阳结果和日期聚类的稳健条件支持。理论贡献是把既有风电空间平滑/灵活爬坡理论扩展到 ERCOT 湿热复合风险，并识别其边界：严格傍晚小样本和 4h 日期聚类不够精确，8站风速是可验证代理而非可调度储备，不能宣称观测到因果储能或风电采购效果。

### 4.3 B2：净风光/太阳缓冲的追加反证尝试

为区分“太阳形成路径”和“太阳/风光缓解路径”，执行了 event×`max(ΔW+ΔS,0)` 的 h=1/3/4、P90/P20、P80/P20 和日期聚类检查。主 P90/P20 h=3 交互 +306.2 MW/GW，HC3 CI [−585.1,1,197.5]、日期聚类 [−616.0,1,228.4]；h=1、h=4 也跨零。P80/P20 h=4 虽为负且区间 [−721.8,−95.2]，但其余窗口/阈值不一致。太阳下降、净 VRE 增量与事件高度共线，面板没有储能 SOC 或实际充放电，因此目前只能标记“未获支持/代理不足”，不能用普通不显著写成稳健反证。

### 4.4 B3：空间多样性竞争机制

用 8 站风速横截面 SD 和 IQR 测量空间分散，h=3 P90/P20 交互分别 −130.4（HC3 CI [−1,903.1,1,642.3]）和 −696.2（[−2,725.2,1,332.8]）；日期聚类同样跨零，P80/P20 也不稳定。站点不是风场功率，且缺少距离加权和实际风场位置，无法通过继续换 SD/IQR 解决识别缺陷。B3 未获支持，但不构成对地理平滑理论的反证。

### 4.5 B4：储能/需求响应

NREL 与需求响应文献给出明确理论机制，但本面板缺少电池 SOC、功率/持续时间、DR 激活、价格和辅助服务记录。下载和字段检查没有找到可连接的真实干预数据；因此 B4 **暂不可检验**。不把“如果提高风到 P20”的数学反事实或外部仿真当作 ERCOT 已发生的储能效果。

## 5. 综合判断与理论贡献

| 机制 | 现象解释类型 | 证据结论 | 理论贡献分类 | 证据边界 |
|---|---|---|---|---|
| F3 太阳可用性/傍晚过渡 | 形成 | 稳健支持 | 既有理论扩展 + 理论边界识别 | 年份 FE 吸收部分路径；非因果 |
| F1 热负荷持续 | 形成 | 稳健反证“≥20% 正向路径” | 理论边界/有限挑战 | 不否定湿度对其他负荷对象的影响 |
| F2 低风恢复主路径 | 形成 | 稳健等效性反证“≥500 MW/h 主路径” | 理论边界识别 | 不否定小效应或更长时间尺度 |
| F4 区域集中 | 形成竞争解释 | 稳健反证“单一区域主导”；细粒度区域路径未获支持 | 理论边界识别 | 事件日期和区域代理精度不足 |
| B1 风储备调节 | 缓解 | 稳健条件支持 | 既有理论扩展 + 条件边界识别 | 观察性调节，站点代理；严格晚间/4h边界 |
| B2 净风光缓冲 | 缓解竞争解释 | 未获支持 | 暂无明确理论贡献 | 与太阳形成路径共线、无 SOC |
| B3 空间多样性 | 缓解竞争解释 | 未获支持/暂不足 | 暂无明确理论贡献 | 站点 SD/IQR 不是风场聚合 |
| B4 储能/DR 激活 | 缓解 | 暂不可检验 | 暂无明确理论贡献 | 缺少真实干预变量 |

因此，形成机制和缓解机制两类均满足本轮完成条件：形成类型有 F3 的主分析+多项稳健支持，并对 F1/F2 做了具有信息量的反证；缓解类型有 B1 的主分析+时间、测量、结果口径和日期聚类稳健支持。结果没有把主结果的“显著”误写成因果，也没有把年份敏感性或普通不显著藏起来。

## 6. 仍未解决的问题

1. 年份固定效应吸收太阳路径，说明需要更长的风光装机、云量/辐照和风场级数据，才能把天气条件与 fleet composition 分离。
2. 复合事件只有 33 个主小时、12 个可形成事件—控制对比的日期；严格晚间交互的区间因此宽，不能外推到所有热浪。
3. 没有 ERCOT 电池 SOC、DR 激活和价格/辅助服务数据；B4 必须在后续数据可得时重新检验。
4. 8 站天气是可审计代理，不等于风场功率；B1 的“风储备”应被理解为条件预测，而非已实现的调度资源。

## 7. 复现路径

从工作区根目录运行：

```bash
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/mechanism_analysis.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/mechanism_sensitivity.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/moderation_cluster.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/mitigation_followup.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/path_attenuation.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/zone_followup.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/mechanism_noaa_validation.py
/home/sys4/extreme_weather_power_system_codex56_20261129_234715/.venv_analysis/bin/python analysis/deepening/moderation_noaa_validation.py
```

原始主分析、方法比较和独立验证仍分别位于 `analysis/results/main_effects/`、`analysis/results/method_comparison.json`、`analysis/results/ablation_comparison.json` 和 `analysis/results/independent_validation_*.json`。

## 参考文献

以下按正文 Harvard 作者—年份列出；链接为 DOI、开放全文或官方记录。期刊分区未在本轮逐年独立核验，故不作硬性 Q 等级断言。

- Denholm, P. and Margolis, R.M. (2007) ‘Evaluating the limits of solar photovoltaics (PV) in traditional electric power systems’, *Energy Policy*, 35(5), pp. 2852–2861. DOI: [10.1016/j.enpol.2006.10.014](https://doi.org/10.1016/j.enpol.2006.10.014). Official record: [NLR](https://research-hub.nlr.gov/en/publications/evaluating-the-limits-of-solar-photovoltaics-pv-in-traditional-el-2/).
- Denholm, P. and Margolis, R.M. (2007) ‘Evaluating the limits of solar photovoltaics in electric power systems utilizing energy storage and other enabling technologies’, *Energy Policy*, 35(9), pp. 4424–4433. DOI: [10.1016/j.enpol.2007.03.004](https://doi.org/10.1016/j.enpol.2007.03.004).
- Katzenstein, W., Fertig, E. and Apt, J. (2010) ‘The variability of interconnected wind plants’, *Energy Policy*, 38, pp. 4400–4410. DOI: [10.1016/j.enpol.2010.03.069](https://doi.org/10.1016/j.enpol.2010.03.069).
- Maia-Silva, D., Kumar, R. and Nateghi, R. (2020) ‘The critical role of humidity in modeling summer electricity demand across the United States’, *Nature Communications*, 11, 1686. DOI: [10.1038/s41467-020-15393-8](https://doi.org/10.1038/s41467-020-15393-8).
- Roberts, M.J., Zhang, S., Yuan, J., Jones, C. and Fripp, M. (2022) ‘Using temperature sensitivity to estimate shiftable electricity demand’, *iScience*, 25, 104940. DOI: [10.1016/j.isci.2022.104940](https://doi.org/10.1016/j.isci.2022.104940); open text [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC9450160/).
- Wang, J. and Bielicki, J.M. (2018) ‘Acclimation and the response of residential electricity demand to temperature’, *Energy*, 142, pp. 473–485. DOI: [10.1016/j.energy.2017.10.037](https://doi.org/10.1016/j.energy.2017.10.037).
- Weber, J. et al. (2019) ‘Low-frequency variability and persistence of wind power’, *Scientific Reports*, 9, 19971. DOI: [10.1038/s41598-019-56286-1](https://doi.org/10.1038/s41598-019-56286-1).
- Craig, M.T. et al. (2020) ‘Effects of wind and solar on the operation of the Texas power system’, *Environmental Research Letters*, 15, 024002. DOI: [10.1088/1748-9326/ab6615](https://doi.org/10.1088/1748-9326/ab6615).
- Cui, M. et al. (2017) ‘Operational flexibility of power systems with high penetration of renewable energy’, *Renewable Energy*, 111, pp. 227–244. DOI: [10.1016/j.renene.2017.04.005](https://doi.org/10.1016/j.renene.2017.04.005).
- Denholm, P. et al. (2016) *Demand response and energy storage integration study*. NREL/DOE. DOI: [10.2172/1326329](https://doi.org/10.2172/1326329); official record [NREL](https://research-hub.nlr.gov/en/publications/demand-response-and-energy-storage-integration-study/).
- Gillingham, K. et al. (2021) ‘Field experimental evidence on the effect of pricing on residential electricity conservation’, *Management Science*. DOI: [10.1287/mnsc.2020.02074](https://doi.org/10.1287/mnsc.2020.02074).

