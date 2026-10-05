# 可复现实验配置

`configs/experiments/`

描述数据集、防护组合、重复次数、种子与运行预算。

## 计划存放

八种防护组合定义、配对运行参数和实验清单。

## 职责边界

关闭被测防护时仍保留最外层实验隔离；不把消融配置当普通任务默认配置。

## 协作关系

- [`scripts/experiments/`](../../scripts/experiments/README.md)：实验启动与结果处理脚本。
- [`datasets/manifests/`](../../datasets/manifests/README.md)：数据集版本与划分清单。
- [`docs/evaluation/`](../../docs/evaluation/README.md)：研究实验与指标。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
