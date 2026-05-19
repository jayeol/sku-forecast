# 环境和依赖说明

这个 Skill 自带的脚本主要用于轻量审计、schema 识别、Codex 目标生成和输出校验。完整训练逻辑应放在用户项目中，并由项目自身管理依赖。

## 1. 审计脚本依赖

最低依赖：

```text
pandas
pyyaml
```

按文件格式增加：

```text
pyarrow      # parquet
fastparquet  # parquet alternative
openpyxl     # xlsx
xlrd         # old xls
```

## 2. 建模项目推荐依赖

```text
pandas
numpy
scikit-learn
mlforecast
catboost
pyarrow
pyyaml
matplotlib
jinja2
```

可选：

```text
statsforecast
holidays
optuna
plotly
```

## 3. 依赖问题处理

如果读取 parquet 失败，优先安装 `pyarrow`。

如果读取 xlsx 失败，优先安装 `openpyxl`。

如果 CatBoost 安装困难，不要阻塞 v1 baseline 和 v2 特征验证；先完成数据审计、baseline 和简单模型，再回到依赖修复。

## 4. 环境记录

最终交付文档必须记录：

- Python 版本。
- 操作系统。
- 关键依赖版本。
- 训练命令。
- 预测命令。
- 产物路径。
