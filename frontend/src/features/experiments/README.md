# 实验管理与对比界面

`frontend/src/features/experiments/`

配置数据集、防护组合和重复运行，并比较实验结果。

## 计划存放

实验配置表单、运行列表、指标对比、证据定位和结果导出。

## 职责边界

展示样本数及不可判定结果；不能通过前端开关取消外层实验隔离。

## 协作关系

- [`configs/experiments/`](../../../../configs/experiments/README.md)：可复现实验配置。
- [`tests/evaluation/`](../../../../tests/evaluation/README.md)：评估逻辑正确性测试。
- [`datasets/`](../../../../datasets/README.md)：研究与评估数据集。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
