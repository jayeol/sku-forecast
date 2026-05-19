# 特征版本迭代规范

每轮实验必须以特征版本为核心，不是只替换模型。

## 默认版本

| 版本 | 目标 |
|---|---|
| `v0_data_audit` | 数据审计、字段识别、销量可用性判断 |
| `v1_baseline` | baseline 和可预测性验证 |
| `v2_lag_rolling` | lag / rolling 历史销量特征 |
| `v3_calendar` | 星期、月份、节假日、活动日历 |
| `v4_product_static` | 商品、类目、品牌、店铺、平台等静态特征 |
| `v5_price_stock` | 价格、折扣、库存、断货等动态特征 |
| `v6_promo_ads` | 活动、广告、曝光、点击、转化等营销特征 |
| `v7_long_tail` | 长尾和间歇需求 SKU 分支 |

## 每轮必须记录

- 版本编号。
- 本轮假设。
- 新增特征。
- 删除特征。
- 数据修正。
- 模型组合。
- 验证集切分。
- 指标变化。
- 误差变化。
- 改善的 SKU / 类目 / 销量层级。
- 恶化的 SKU / 类目 / 销量层级。
- 泄漏风险检查。
- 结论：保留、回退、部分保留、进入下一轮、返回数据审计。

## 停止条件

可以进入最终交付的条件：

- 可靠识别 `unique_id, ds, y`。
- 至少完成 baseline 和一个主模型实验。
- 主模型或最终方案相对 baseline 有清楚的收益或取舍解释。
- D+1 验证无明显泄漏。
- 预测输出可生成。
- 误差分析可解释。
- 最终 markdown 和 HTML 报告可完成。

如果无法满足，输出 `有条件可交付` 或 `暂不可交付`，并说明原因。

## 必要特征原则

不要为了提高复杂度而堆特征。新增特征必须满足：

1. 预测时可用，或只由预测日前历史数据派生。
2. 能解释当前误差模式或业务驱动。
3. 能通过时间切分验证。
4. 有明确的保留、回退或部分保留决策。

## 标准实验登记表

建议维护 `outputs/metrics/experiment_registry.json`：

```json
{
  "experiments": [
    {
      "version": "v2_lag_rolling",
      "hypothesis": "lag/rolling 特征捕捉 SKU 短期销量惯性",
      "features_added": ["lag_1", "lag_7", "rolling_mean_7"],
      "model": "MLForecast+CatBoost",
      "validation": "rolling_time_split",
      "metrics": {"wape": 0.32, "mae": 1.4, "rmse": 4.2, "smape": 0.51, "bias": -0.03},
      "leakage_check": "pass",
      "decision": "keep",
      "next_action": "try v3_calendar"
    }
  ]
}
```

## 下一轮选择

优先级：

1. 修复 schema、数据质量、泄漏问题。
2. 完成 baseline。
3. 根据误差模式增加必要特征。
4. 与上一版本和 baseline 比较。
5. 输出下一轮计划或最终交付结论。

下一轮计划应由 Codex 基于已有审计、profile、schema、metrics 和误差分析在项目文档中直接写出；Skill 只负责检查计划是否遵守单一特征族、可回滚、无泄漏。

## Hard experiment discipline addendum

Every feature version must isolate one main feature-family change. Examples:

- Allowed: v3 adds calendar features while keeping model, validation, and other feature families stable.
- Not allowed: v3 adds calendar + static product + price features at the same time.

Before starting vX, confirm vX-1 artifacts remain reproducible. If vX is worse on any important overall or segment metric, decide keep, rollback, or partial keep before planning vX+1. Historical experiment docs are append-only; supersede instead of deleting. Final model selection must use overall metrics, segment metrics, bias, leakage status, and reproducibility, not a single overall metric.
