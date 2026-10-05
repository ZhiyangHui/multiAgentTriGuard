# 数据集版本与划分清单

`datasets/manifests/`

记录样本身份、来源、许可、哈希、数据集版本及开发/测试划分。

## 计划存放

数据清单、任务关联、样本统计和评估器专用标签引用。

## 职责边界

评估标签不进入 Agent 上下文；划分避免近重复样本泄漏；不能用测试集反复调阈值。

## 协作关系

- [`docs/evaluation/`](../../docs/evaluation/README.md)：研究实验与指标。
- [`configs/experiments/`](../../configs/experiments/README.md)：可复现实验配置。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
