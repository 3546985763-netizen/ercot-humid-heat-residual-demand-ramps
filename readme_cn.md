# 湿热与低风电出力条件下的 ERCOT 晚间残余需求爬坡

[English](readme.md) · [复现检查记录](reproduction_report.md)

## 1. 研究与交付内容

本研究将 ERCOT 电力记录与八个代表站点的天气资料配对，研究扣除风电和太阳能出力后三小时内的需求变化，重点考察暖季晚间湿热和低风电出力共现的时段。研究包括 WSGRS 回顾性预测比较（RQ1）、系统观测关联（RQ2）、各天气区需求贡献（RQ3）、供需变化分解（RQ4），以及风速和其他缓解候选的交互（RQ5）。

仓库提供固定的数据快照、分析与绘图代码、两份论文源文件、原图及本轮复现检查产物。主观测样本有 2,998 个窗口，其中复合事件 33 小时。条件调整后的下降压力差为 2,499.452 MW，当地日期区块 95% 区间为 [694.324, 4,061.856] MW。未调整的日期区块区间跨零。合并年份时，太阳能出力变化是最大组成项。加入年份调整后，其区间跨零。暖季中位风速的交互为 −350.353 MW/SD，当地日期聚类区间为 [−637.292, −63.414]。归档保留了事件稀疏、方向不一致及未获支持的规格。

## 2. 仓库目录

```text
.
├── readme.md
├── readme_cn.md
├── requirements.txt
├── reproduction_report.md
├── data/
│   ├── raw/                          来源快照及 ERCOT 核验样本
│   ├── processed/                    固定的数据提取文件、研究面板及配对测量
│   ├── data_dictionary.md
│   ├── sources.md
│   └── snapshot_sha256.txt
├── code/
│   ├── reproduce.py                  分阶段运行入口
│   ├── repo_paths.py                 仓库路径
│   ├── download_*.py                 数据提取与可选下载
│   ├── build_study_panel.py          UTC 连接和湿球温度计算
│   ├── main_effect_robustness.py      系统估计和分区描述统计
│   ├── independent_validation_*.py    测量核查和预测审计
│   ├── method_experiment.py          WSGRS 与六种经典方法
│   ├── run_ablation.py                WSGRS 正式消融
│   ├── rerun_gate_diagnostic.py        可选的 WSGRS 门控替换
│   ├── deepening/                    逐区移除、分解和交互
│   ├── solar_timing_check.py          S5 之后时点错位说明的核查
│   ├── paper_tables.py               论文表格导出及显示精度核查
│   ├── compile_manuscripts.py         可选 XeLaTeX 编译
│   └── figures/                      可编辑绘图代码、数据映射和绘图规格
└── results/
    ├── archived/
    │   ├── method/                   历史评分、预测和时间外审计
    │   ├── observational/            原有最终统计结果
    │   ├── exploratory/              早期诊断及对应输出
    │   └── research_records/          研究记录
    ├── paper/
    │   ├── main.tex
    │   ├── supplementary_material.tex
    │   ├── figure_inputs/             七份本地化图形的 CSV
    │   └── figures/                   论文引用的十二份原始 PDF
    └── reproduced/
        ├── prepared/                  重建的数据提取、研究面板
        ├── analysis/                  复算的观测结果与测量配对
        ├── audit/                     用已有预测复算的误差
        ├── figure_inputs/             重建的本地化绘图输入
        ├── figures/                   重绘结果
        ├── tables/                    归档和复算数值表及差异
        └── manuscripts/               可选编译论文 PDF
```

历史版本见[归档来源说明](results/archived/INDEX.md)，连接键、单位、样本规则和随机种子见[数据字典](data/data_dictionary.md)。

## 3. 运行环境与安装

使用 Python 3.12。本轮检查的环境为 Linux x86-64、Python 3.12.3 及 `requirements.txt` 中的依赖版本。检查使用 CPU。绘图代码使用 Matplotlib 的 Agg 后端。中文图形使用 AR PL SungtiL GB，Debian 和 Ubuntu 对应的包为 `fonts-arphic-gbsn00lp`。DejaVu Sans 由 Matplotlib 提供。可选的论文编译使用 XeLaTeX 和 TeX Live 中文语言组件，Debian 和 Ubuntu 上通常对应 `texlive-xetex` 和 `texlive-lang-chinese`。数据约占 1.7 GiB，重跑还需数百 MB 磁盘空间。WSGRS 使用 scikit-learn 在 CPU 上训练，输入为研究面板。无需外部模型权重。

在兼容 Bash 的终端中，从仓库根目录执行。

```bash
mkdir -p .cache/tmp
export TMPDIR="$PWD/.cache/tmp"
export PIP_CACHE_DIR="$PWD/.cache/pip"
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --index-url https://pypi.org/simple -r requirements.txt
python -m pip check
```

## 4. 数据来源与准备

| 来源 | 已交付输入 | 覆盖范围和用途 |
|---|---|---|
| EIA Form EIA-930 平衡及子区文件 | `data/raw/eia/` | 2019–2025 年半年文件，筛选 ERCO。提取后有 58,343 个系统小时和 466,744 个区–小时。[EIA-930](https://www.eia.gov/electricity/930-content/about.html) |
| EIA Form EIA-930 分燃料 API | `data/raw/eia_api/` | 2019 年 1 月至 2025 年 8 月的 ERCO 小时 WND 和 SUN。小时 MWh 与该一小时内的平均 MW 数值相同。[EIA Open Data](https://www.eia.gov/opendata/) |
| Open-Meteo Historical Weather API | `data/raw/openmeteo/` | 八个站点，2019 年 6 月至 2025 年 8 月，共 437,760 个站点–小时。历史接口采用默认再分析产品。使用 2 米气温和露点、10 米风速及降水。[Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) |
| NOAA NCEI Global Surface Hourly | `data/raw/noaa/` | 八站各七个年度请求，覆盖 2019–2025 年。与 Open-Meteo 重叠 436,943 个站点–小时，其中湿球有效配对 436,674 个。[NCEI C00532](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc%3AC00532) |
| ERCOT Actual Loads of Weather Zones Display | `data/raw/ercot_official_20241231_sample.csv` | 2024-12-31 的三个 CST 小时结束记录，对应八区 EIA UTC 07:00–09:00。[ERCOT 日表](https://www.ercot.com/content/cdr/html/20241231_actual_loads_of_weather_zones.html) |

EIA 系统需求和风光出力保留 UTC 小时结束标签，按 America/Chicago 确定当地日期和小时。2019 年初分区需求存在缺口，因此共同面板从 6 月开始。连接五类主数据并剔除不完整小时后，得到覆盖 2019-06-01 至 2025-08-27 UTC 的 54,689 行、61 列面板。关键字段包括 `timestamp_utc`、`demand_mw`、`wind_mw`、`solar_mw`、`R_mw`、`wetbulb_c`、八区需求及八站天气字段。残余需求为 `R = D - W - S`，有符号爬坡为 `R(t+h) - R(t)`，下降压力取反号。每个前向窗口须为连续小时。观测阈值使用前 60% 当地日期拟合。主暴露限定在当地 5–9 月 18:00–20:00，且湿球温度达到拟合期暖季晚间 P90（约 24.25 °C）、风电出力不高于拟合期同月同小时 P20。

已交付快照足以离线运行。用 `sha256sum -c data/snapshot_sha256.txt` 验证完整性。原始文件缺失时可按需执行下列下载。实时请求 EIA 分燃料或子区 API 时，在环境中设置 `EIA_API_KEY`。前三个脚本读取已有快照，若缺文件则下载至相应的 `data/raw/` 子目录。最后一条命令使用随仓库交付的 ERCOT 样本，从实时子区接口读取 EIA 数据。默认核查读取随仓库交付的 EIA 文件提取结果。准确文件名、日期、引文及数据使用条件见[来源和获取说明](data/sources.md)。

```bash
python -B code/download_and_build_data.py --download
python -B code/download_fuel_api.py --download
python -B code/download_openmeteo_panel.py --download
python -B code/independent_validation_ercot.py --live-eia
```

## 5. 复现命令

完整观测流程读取原始快照、重建面板、复算 RQ2–RQ5、对已有方法预测重新评分，并导出论文图和数值表。

```bash
python -B code/reproduce.py all
```

分步运行时采用以下顺序。省略 `--rebuilt` 运行 `analyze` 和 `audit`，即可用已交付的处理数据并跳过 `prepare`。`figures` 和 `tables` 未指定 `--rerun-results` 时读取历史绘图输入和统计结果。可选的 `compile` 使用重绘后的图形。

```bash
python -B code/reproduce.py prepare
python -B code/reproduce.py analyze --rebuilt
python -B code/reproduce.py audit --rebuilt
python -B code/reproduce.py figures --rerun-results
python -B code/reproduce.py tables --rerun-results
python -B code/reproduce.py compile
```

| 阶段 | 读取 | 写入 `results/reproduced/` 下的路径 |
|---|---|---|
| `prepare` | `data/raw/` | `prepared/`，包括 EIA 和 NOAA 提取、Open-Meteo 站点 CSV、研究面板及摘要 |
| `analyze` | `prepared/` 或 `data/processed/` | `analysis/`，包括系统关联、测量核验、区级/机制/缓解结果及重新生成的 NOAA 配对表 |
| `audit` | 研究面板、`results/archived/method/method_predictions.csv` | `audit/`，包括共同样本评分、按 UTC 日期配对的误差和逐小时误差差值 |
| `figures` | 固定绘图 CSV 和 JSON 或复算的观测估计，以及归档的 S1 审计 | 使用复算结果时生成 `figure_inputs/`。十二份 PDF 和本地化 SVG/PNG 输出到 `figures/{localized,supplementary}/` |
| `tables` | 论文 LaTeX、方法归档，以及归档或复算统计估计 | `tables/{archived,rerun}/`，含 T1–T5、S1–S8 的 CSV 和 `differences.csv` |
| `compile` | 论文源文件和重绘后的 PDF | `manuscripts/main.pdf`、`manuscripts/supplementary_material.pdf` |

## 6. 定位论文结果

下表中的统计文件名相对于 `results/archived/observational/`，明确给出其他路径的除外。复算结果位于 `results/reproduced/analysis/` 的同名路径。两份 LaTeX 文件保留了论文源表格和表题。数据、脚本、命令及核对状态的详细对应关系见[复现检查记录](reproduction_report.md)。

| 论文位置 | 统计来源 | 论文图或底层数据 |
|---|---|---|
| 正文表 1–2，RQ1 | `results/archived/method/{method_comparison,ablation_comparison}.json` | 同目录分别保留方法比较和消融预测 |
| 表 S1 A、图 S1 | `results/archived/method/independent_validation_temporal.json` | `sup_temporal_audit.pdf` 及逐小时误差差值 |
| 表 S1 B–C | 方法比较及消融 JSON，加上 `main_effects/main_effects.json` → `main.wsgrs_gate_off_test` | 已有模型指标及门控结果 |
| 正文表 3、表 S2、图 S2 | `main_effects/main_effects.json`、`robustness/robustness.json` | `sup_system_robustness.pdf` |
| 表 S3、图 S3 | `independent_validation_weather_panel.json`、`independent_validation_ercot.json` | `rq2_validation_weather.pdf`、`rq2_validation.csv` 及两份配对测量 CSV |
| 正文图 1、表 S4、图 S4 | `main_effects/zone_contributions.csv`、`deepening/zone_followup.json` | `rq3_zone_contributions.pdf`、`rq3_leave_one_out.pdf`、`rq3_main.csv`、`rq3_robustness.csv` |
| 正文表 4 和图 2、表 S5–S6 和图 S5–S6 | `deepening/{mechanism_results,mechanism_sensitivity,mechanism_noaa_validation,path_attenuation,zone_followup}.json` | `rq4_component_paths.pdf`、`rq4_main.csv`、`sup_formation_bounds.pdf`、`sup_solar_sensitivity.pdf` |
| 正文表 5 和图 3、表 S7 和图 S7–S8 | `deepening/{moderation_cluster,moderation_noaa_validation,mechanism_results,mechanism_sensitivity,mitigation_followup}.json` | `rq5_wind_moderation.pdf`、`rq5_wind_robustness.pdf`、`rq5_noaa_validation.pdf`、`rq5_{main,robustness,validation}.csv` |
| 表 S8、图 S9 | `deepening/mitigation_followup.json` | `sup_mitigation_candidates.pdf` |

图形 PDF 位于 `results/paper/figures/{localized,supplementary}/`。七份 CSV 位于 `results/paper/figure_inputs/`。在 `code/figures/` 中可根据统计结果和可编辑绘图规格重绘 PDF。

## 7. WSGRS 与保留的方法结果

输入为 `data/processed/study_panel.csv`。预测实验保留 54,598 个连续三小时目标，按 UTC 日期排序并以 60/20/20 划分，共同样本有 10,919 个验证小时及 10,759 个测试小时。测试从 2024-05-29 UTC 开始。验证和测试分别有 4 个和 3 个评价复合小时。29 个特征、阈值、划分元数据和评分位于 `results/archived/method/method_comparison.json`。`code/method_experiment.py` 定义了六个基线及岭回归加双残差模型。WSGRS 使用随机种子 42，第二个专家使用 43，复合训练样本下限为 30 小时，逻辑门控系数为 1.2、0.00015 和 0.8。正式训练的 26 个复合小时触发两个模型的全样本回退。正式消融使用 `--max-iter 220`，有独立结果文件。仓库保留已有预测、评分、门控和低风诊断输出。原脚本将训练好的估计器保留在内存中，工作区未找到序列化检查点。

本轮沿用 WSGRS、经典基线、消融及模型内部对照的已有结果。审计阶段读取归档预测复算误差与配对区间，全程无需重训。下列是单独的可选训练入口，本轮未执行。

```bash
python -B code/reproduce.py benchmark
python -B code/reproduce.py ablation
python -B code/reproduce.py gate
```

这些命令写入 `results/reproduced/method/`。归档特征 `ramp_lag1` 包含 `R(t+2)`，且少量目标窗口跨越 UTC 切分边界。实现对面板按 168 行移位来取上一周特征，因此遇到数据缺口时，实际时间间隔可超过 168 小时。这些预测指标用于回顾性评估。正文关联和分解采用观测需求与出力。

## 8. 检查结果与限制

六份主数据提取与面板 CSV 的重建文件逐字节一致。观测结果按论文显示精度核对。S5 D 加入全部组成项时，事件系数处在浮点精度的零附近，数值残差和相应的 p 值有差异。归档值和复算值均保留。S5 表后关于太阳能暴露错位一小时的结果，在研究记录中未找到对应的可执行规格。按已有两种事件时移规则重算得到不同估计，两项核查和原文均保留。图中的数值和不确定性区间来自归档或复算统计记录，本地重绘的版式和 PDF 序列化可存在差异。模型训练、基线比较、正式消融及门控替换仅整理。储能、需求响应和辅助服务缺少对齐的运行记录，原研究未估计。

引用论文和数据原始提供方时，请遵循[数据来源和使用说明](data/sources.md)。项目代码的发布许可需由权利人确定。
