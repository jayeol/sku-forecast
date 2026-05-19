# 标准运行闭环

这个文件定义调用 `sku-forecast` Skill 后应执行的标准闭环。目标是让 ChatGPT 或 Codex 不是零散回答，而是持续把项目推进到可复现的 SKU D+1 销量预测流程。

## 1. 总原则

每一步都必须产生证据、判断和下一个动作。不要只说“可以尝试某模型”或“建议增加特征”。

标准输出结构：

1. 当前阶段。
2. 已确认事实。
3. 风险或阻塞点。
4. 本轮要做什么。
5. 运行命令或 Codex 目标。
6. 预期产物路径。
7. 验收标准。

## 2. 阶段顺序

| 阶段 | 目标 | 关键产物 | 是否允许跳过 |
|---|---|---|---|
| `v0_project_inventory` | 识别项目结构和已有代码 | `docs/iterations/v0_project_inventory.md` | 不建议跳过 |
| `v0_data_profile` | 识别数据文件、字段、类型、质量 | `docs/iterations/v0_data_profile.md` | 不允许跳过 |
| `v0_schema_candidates` | 识别 `unique_id/ds/y` | `docs/iterations/v0_schema_candidates.md` | 不允许跳过 |
| `v0_data_audit` | 建模可行性判断 | `docs/iterations/v0_data_audit.md` | 不允许跳过 |
| `v1_baseline` | 判断销量序列是否可预测 | `outputs/metrics/v1_baseline_metrics.json` | 不允许跳过 |
| `v2+` | 按特征版本训练迭代 | `docs/iterations/vX_*.md` | 可按数据可用性跳过 |
| final | 交付文档和研究报告 | `docs/final_delivery_plan.md`, `reports/model_research_report.html` | 未完成实验不得交付 |

## 3. 每轮迭代模板

每个特征版本必须写清楚：

```text
版本：vX_name
假设：为什么这个特征可能改善预测？
新增：新增哪些字段或派生特征？
删除：删除哪些泄漏/无效/重复特征？
模型：baseline / MLForecast+CatBoost / long-tail branch
验证：使用哪个时间切分？
指标：WAPE, MAE, RMSE, sMAPE, Bias
分层：SKU、销量层级、类目/店铺/平台、长尾
泄漏检查：通过/失败/待确认
结论：保留/回退/部分保留/继续下一轮/返回审计
下一步：下一轮做什么，为什么？
```

## 4. Codex 执行模式

当用户希望 Codex 完成工程实现时，给 Codex 的目标必须包含：

- 项目背景和预测目标。
- 输入数据路径。
- 标准 schema。
- 目录结构。
- 必须实现的脚本或模块。
- 每个版本的训练/评估/文档产物。
- 禁止事项：随机切分、泄漏特征、覆盖原始数据、只换模型不解释。
- 验收标准。

不要给 Codex 一个开放式要求，例如“帮我训练一个最优模型”。要给可执行、可验证、可迭代的任务。

## 5. 什么时候停止

可以停止并进入 final delivery 的条件：

- `unique_id/ds/y` 已确认。
- 已完成 baseline。
- 至少完成一个 MLForecast + CatBoost 或明确说明为何不能训练。
- 特征版本对比有真实指标。
- 泄漏检查通过或风险已明确隔离。
- 预测结果可生成。
- 误差分析可以解释。

否则只能输出 `有条件可交付` 或 `暂不可交付`。

## 6. Hard experiment discipline

Each feature-version iteration must obey these rules:

1. Change at most one major feature family per round.
2. Preserve the previous reproducible result before starting the next round.
3. If overall or important segment metrics decline, document keep/rollback/partial-keep reasoning.
4. Do not delete historical experiment documents.
5. Do not judge model quality from a single overall metric.

Each experiment document should explicitly contain: `main_feature_family_changed`, `previous_artifacts_preserved`, `overall_metric_delta`, `segment_metric_delta`, `leakage_check`, `decision`, and `rollback_reason`.
