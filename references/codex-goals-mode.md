# Codex Goals 目标模式协议

这个文件用于把 `sku-forecast` Skill 转换成 Codex 可以直接执行的目标。目标模式的核心不是让 Codex “自由探索最优模型”，而是给 Codex 一个可验证、可回滚、可继续迭代的工程目标。

## 1. 使用场景

当用户说以下任何一种意思时，使用本协议：

- 用 Codex Goals / 目标模式完成销量预测模型。
- 让 Codex 自己迭代训练模型。
- 给 Codex 一个完整目标，让它按版本尝试特征、训练、比较、总结。
- 希望 Codex 在项目代码库中持续推进，而不是只要一段建议。

## 2. Codex 目标必须包含的 9 个部分

每个 Codex 目标都必须包含：

1. **Role / 角色**：Codex 是工程执行者和实验记录者，不是只写代码的助手。
2. **Business goal / 业务目标**：SKU D+1 销量预测，不扩展到补货或采购。
3. **Repository and data context / 仓库与数据上下文**：项目路径、数据路径、已知字段、未知字段。
4. **Non-negotiable rules / 强约束**：不可覆盖原始数据、不可随机切分、不可泄漏、不可只换模型。
5. **Stage plan / 阶段计划**：审计、schema、baseline、特征版本、主模型、误差分析、交付。
6. **Implementation contract / 实现契约**：目录、配置、脚本、命令、输入输出。
7. **Experiment loop / 实验闭环**：每个版本必须有假设、指标、分层误差、决策、下一步。
8. **Acceptance criteria / 验收标准**：哪些文件存在、哪些指标对比完成、哪些文档完整。
9. **Stop and ask rules / 停止询问规则**：只有字段语义或 forecast-time availability 不确定时才问人。

## 3. 目标粒度

优先使用一个总目标，让 Codex 在同一个目标中完成端到端闭环。但必须在目标中拆成可执行阶段。

推荐目标名称：

```text
Build reproducible SKU D+1 sales forecasting pipeline with feature-version iteration
```

如果项目很大或已有代码较乱，可以拆成 3 个连续目标：

1. `Goal 1 - Audit data and build schema contract`
2. `Goal 2 - Implement baseline and feature-version training loop`
3. `Goal 3 - Run experiments, select best version, and generate delivery docs`

不要拆成“研究模型 A / 研究模型 B / 研究模型 C”。模型选择不是主线，特征版本和证据闭环才是主线。

## 4. Codex 执行规则

Codex 执行时必须遵守：

- 先读 `README`, `AGENTS.md`, `pyproject.toml`, `requirements.txt`, `configs/`, `src/`, `scripts/`, `docs/`。
- 先审计数据和项目，再训练。
- 先建立 baseline，再运行 MLForecast + CatBoost。
- 每轮只增加一组有理由的必要特征。
- 每轮必须写实验文档，不允许只输出日志。
- 原始数据只读，所有清洗、宽转长、缓存和特征矩阵必须写入派生路径。
- 训练前必须生成数据快照/血缘记录，说明源文件、行列数、日期范围、SKU 数、转换、过滤、聚合和 cutoff。
- 过滤、缺失填补、异常处理、去重、聚合不得静默发生，必须记录数量和影响。
- 所有 join、lag、rolling、target statistics 和编码必须 point-in-time 安全。
- 每轮必须将指标写入 `outputs/metrics/experiment_registry.json`。
- 如果某个特征不可在预测时提前获得，必须排除或标记为 `dynamic_unknown`，不得直接用于训练。
- 如果数据不足以训练，必须输出 `暂不可建模` 或 `有条件建模`，并说明缺口。

## 5. Codex 输出产物

Codex 完成目标后，至少应产生：

```text
configs/data_schema.yaml
configs/model_config.yaml
configs/feature_config.yaml
data/processed/daily_panel.parquet
outputs/audit/data_snapshot_manifest.json
outputs/metrics/experiment_registry.json
outputs/metrics/latest_metrics.json
outputs/predictions/latest_forecast.parquet
docs/iterations/v0_project_inventory.md
docs/iterations/v0_data_profile.md
docs/iterations/v0_schema_mapping.md
docs/iterations/v1_baseline.md
docs/iterations/v2_lag_rolling.md
docs/iterations/next_iteration_plan.md
docs/final_delivery_plan.md
reports/model_research_report.html
```

如果因为数据限制无法生成某些产物，必须用同路径的 `.md` 说明替代，例如：

```text
docs/iterations/v2_lag_rolling_blocked.md
```

说明阻塞原因、证据、需要的人类确认或数据补充。

## 6. 目标内置验收标准

Codex 目标必须内置以下验收标准：

- `unique_id`, `ds`, `y` 已确认并写入 `configs/data_schema.yaml`。
- 宽表到长表的转换规则可追溯。
- `data/processed/daily_panel.parquet` 可被训练脚本读取。
- `outputs/audit/data_snapshot_manifest.json` 或等价文档记录了数据快照、转换、过滤、聚合、cutoff 和派生输出。
- 原始数据未被修改，所有训练输入均来自可重建的派生数据。
- 至少完成 `v1_baseline`。
- 数据允许时，至少完成 `v2_lag_rolling` 的 MLForecast + CatBoost 训练。
- 所有验证使用时间切分，禁止随机切分。
- 指标包含 WAPE, MAE, RMSE, sMAPE, Bias。
- 指标按 SKU 销量层级或长尾层级分层。
- 所有特征通过 forecast-time availability 检查。
- 预测输出通过 `scripts/validate_forecast_outputs.py` 或等价校验。
- 最终结论必须是 `可交付`, `有条件可交付`, 或 `暂不可交付`。

## 7. 停止询问规则

Codex 应优先自己探索代码库和数据。只有以下情况可以暂停并向用户询问：

- 无法确认哪个字段是 SKU / 日期 / 销量。
- 某个字段是否在预测日前可获得无法从代码或文档判断。
- 数据路径不存在或权限不可读。
- 业务目标与 D+1 SKU 销量预测冲突。
- 运行训练需要用户明确允许安装大型依赖或移动大文件。

询问时必须一次只问最小必要问题，不要把多个可探索的问题丢给用户。

## 8. 禁止的 Codex 目标写法

不要使用：

```text
帮我训练一个最优销量预测模型。
```

不要使用：

```text
尝试各种模型，哪个效果好用哪个。
```

不要使用：

```text
直接用 CatBoost 做预测。
```

应该使用完整、可验收的目标，明确阶段、产物和停止条件。


## 9. 数据使用规则补充

Codex 目标必须明确以下数据使用约束：

- Treat user-provided data, external data folders, and `data/raw/` as read-only raw sources.
- Write all cleaned data, converted panels, caches, feature matrices, and samples to derived directories only.
- Generate a data snapshot/lineage manifest before training.
- Confirm `unique_id`, `ds`, and `y` semantics before training; do not confuse sales quantity with revenue, GMV, stock, price, clicks, impressions, or cumulative metrics.
- Use time-based cutoffs for all training, validation, feature engineering, encoders, target statistics, and joins.
- Classify every feature by forecast-time availability and exclude features known only after the forecast date.
- Document every filter, imputation, aggregation, duplicate-key rule, outlier rule, and zero-sales handling decision.
- Do not paste large raw data samples into docs or logs; use aggregate stats and small anonymized examples.

Use `references/data-usage-contract.md` as the source of truth.

## 10. Hard experiment discipline addendum

Codex must treat the following rules as acceptance-critical:

- Change at most one major feature family per round. Bug fixes and leakage removals are allowed, but the main experimental variable must stay singular.
- Preserve the previous reproducible result before the next round. Keep metrics, predictions, models, configs, feature configs, and experiment docs under versioned paths.
- If an overall metric or important segment metric gets worse, document keep, rollback, or partial-keep reasoning before continuing.
- Never delete historical experiment documents. Supersede them with a new versioned document when needed.
- Never decide from a single overall metric. Compare overall metrics, segment metrics, bias, leakage status, and reproducibility.

The experiment registry should include `single_feature_family_changed`, `previous_artifacts_preserved`, `previous_version_delta`, `segment_summary`, and `rollback_reason` for every version after baseline.
