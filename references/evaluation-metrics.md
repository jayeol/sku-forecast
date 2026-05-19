# 验证与评估指标

## 时间切分

销量预测必须使用时间序列验证。

禁止：

- 随机切分。
- 打乱时间顺序。
- 让未来信息泄漏到过去。

D+1 预测应使用最近时间窗口验证。数据足够时使用 rolling backtest。

## 指标

主指标：

- WAPE：整体销售量误差，适合电商销量预测。

辅助指标：

- MAE：平均绝对误差。
- RMSE：惩罚大误差。
- sMAPE：相对误差，降低普通 MAPE 在低销量 SKU 上的失真。
- Bias：判断系统性高估或低估。

## 分层评估

不能只看整体分数。至少输出：

- 全量 SKU 整体指标。
- SKU 级误差。
- 高销量 / 中销量 / 长尾 SKU。
- 间歇性销量 SKU。
- 类目、店铺、平台等业务维度，如果字段可用。
- 高估 / 低估 Bias。

## 交付判断

模型选择不能只依据一个总分。必须说明：

- 当前方案相对 baseline 是否提升。
- 哪些 SKU 或分层改善。
- 哪些 SKU 或分层恶化。
- 是否存在泄漏风险。
- 是否稳定复现。
- 是否可以被最终文档解释清楚。

## Single-metric decision ban

A version cannot be selected only because one overall metric improved. Selection must consider overall metrics, segment metrics, bias, leakage review, and reproducibility. If an overall or important segment metric worsens, the experiment document must state keep, rollback, or partial-keep reasoning.
