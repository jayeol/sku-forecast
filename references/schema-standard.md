# 标准 Schema 与字段映射

## 核心建模接口

标准建模接口是 long format，核心字段固定为：

| 字段 | 含义 | 要求 |
|---|---|---|
| `unique_id` | 预测实体，默认 SKU | 不为空；必要时由店铺、平台、仓库与 SKU 组合生成 |
| `ds` | 日期 | 可解析为日期；默认日粒度；不能为空 |
| `y` | 销量目标 | 数值型；非负；不能全空；不能全为 0，除非明确做零销量分析 |

物理存储不强制是 long format。宽表可保留为原始输入，在训练阶段转换为 `unique_id, ds, y`。原始数据必须只读，转换后的训练面板必须是可重建的派生产物。

## 字段类型

### 静态特征

- sku_id
- spu_id
- product_name
- brand
- category
- sub_category
- shop
- platform
- supplier
- lifecycle_stage

### 动态特征

- price
- discount
- original_price
- stock
- in_stock
- promo_flag
- promo_type
- ad_spend
- impressions
- clicks
- conversion_rate
- rating
- review_count

动态特征必须检查预测时是否可用，并写入 forecast-time availability 分类。

### 日期特征

- day_of_week
- week
- month
- quarter
- is_weekend
- is_holiday
- is_promo_day
- days_to_event
- days_after_event

### 派生时间序列特征

- lag_1
- lag_7
- lag_14
- lag_28
- rolling_mean_7
- rolling_mean_14
- rolling_mean_28
- rolling_std_7
- rolling_max_28
- rolling_min_28

派生特征只能使用预测日前已知的历史数据。

## 宽表识别

宽表通常具有：

- 一行代表一个 SKU 或商品。
- 商品静态字段在前。
- 多个日期列代表销量、库存、价格或销售额。
- 日期可能出现在列名中，例如 `2025-07-01`、`01.07.2025 销量`、`20250701_qty`。

审计阶段必须说明：

- 哪些列被识别为静态字段。
- 哪些列被识别为日期指标列。
- 日期解析成功率。
- 哪些指标可能是销量。
- 哪些指标是动态特征或辅助字段。
- 转换为 long format 的规则。

不要求审计阶段强制落地 long format 文件。

## 字段映射输出

字段映射报告必须包含：

| 原始字段/列模式 | 标准字段 | 类型 | 是否进入建模 | 预测时可用性 | 处理规则 | 说明 |
|---|---|---|---|---|---|---|

如果无法确认映射，标记为 `待人工确认`，不要编造。


## 数据血缘与处理规则

`configs/data_schema.yaml` 或相邻文档必须记录：

- 原始文件或表路径。
- 是否为宽表或长表。
- `unique_id` 的生成方式，尤其是组合键。
- `ds` 的来源、日期解析格式、时区/业务日期规则。
- `y` 的业务语义和单位。
- 宽转长规则和未解析列。
- 重复 `unique_id + ds` 的处理规则。
- 缺失、负值、异常、零销量、短历史 SKU 的处理规则。
- 每个动态特征的 forecast-time availability。
- 派生面板路径和生成脚本/命令。

推荐额外生成：

```text
outputs/audit/data_snapshot_manifest.json
```

用于记录文件大小、修改时间、行列数、日期范围、SKU 数、过滤数量、聚合数量、cutoff 和派生输出。

## WB graph-array 月度数据识别

部分 WB/ecommerce 导出不是普通 long table 或日期宽表，而是一行代表一个 SKU 在某个月的多条日序列：

| 原始字段 | 标准含义 | 处理规则 |
|---|---|---|
| `id` | `unique_id` 候选 | 默认作为 SKU/商品实体；如存在平台/店铺/仓库维度，应评估是否需要组合键 |
| `month` | 月度日期锚点 | 解析为该月第一天 |
| `days_in_month` | 序列期望长度 | 用于校验 graph 数组长度，不作为日期字段 |
| `sales_graph` | `y` 序列候选 | `y = sales_graph[day_index]` |
| `stocks_graph` | 动态库存候选 | 只能在确认预测时可用后进入特征；未来真实库存默认高风险 |
| `price_graph` | 动态价格候选 | 计划价格可用时可进入特征；事后成交价默认高风险 |
| `queries_graph` | 流量/搜索候选 | 通常是未来观测值，默认不能用于 D+1 预测特征 |
| `revenue_graph` | 销售额/GMV 候选 | 不作为默认销量目标；通常也不作为安全特征 |

转换规则默认是：

```text
unique_id = str(id)
ds = first_day(month) + zero_based_day_index
y = sales_graph[zero_based_day_index]
```

审计时必须记录：

- graph 字段的序列长度、中位长度、长度一致率、非空率、负值率、零值率。
- `sales_graph` 是否存在全空、短序列、长度与 `days_in_month` 不一致。
- `month` 是否可解析，是否跨多个月。
- 单个 `unique_id + ds` 是否重复。
- 缺失 `y` 的处理策略：保留缺失、训练前过滤，或按业务规则补零。不得静默处理。
- 动态 graph 字段是否为预测日前已知。默认把 `stocks_graph`、`price_graph`、`queries_graph`、`revenue_graph` 标为需要确认或高风险，不能直接当作未来可用特征。

推荐派生输出：

```bash
python scripts/build_daily_panel_from_graph.py <data_path> \
  --id-col id \
  --month-col month \
  --target-graph-col sales_graph \
  --graph-feature-cols stocks_graph price_graph queries_graph \
  --out data/processed/daily_panel.parquet \
  --manifest outputs/audit/data_snapshot_manifest.json
```

该脚本只生成派生文件，不修改原始文件。
