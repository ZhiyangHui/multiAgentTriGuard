# 实验启动与结果处理脚本

`scripts/experiments/`

按配置启动实验、汇总结果并导出可分析数据。

## 计划存放

实验入口、清单校验、结果汇总和报告导出。

## 职责边界

调用统一实验服务和评估逻辑；保留失败与不可判定项，不覆盖已有运行记录。

## 协作关系

- [`configs/experiments/`](../../configs/experiments/README.md)：可复现实验配置。
- [`tests/evaluation/`](../../tests/evaluation/README.md)：评估逻辑正确性测试。
- [`docs/evaluation/`](../../docs/evaluation/README.md)：研究实验与指标。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)

## Offline evaluation implemented

Run `python -m scripts.experiments.summarize input.json output.json` with a JSON list of JudgedRun records. Output files must not already exist. This computes explicit outcome judgments; it does not launch experiments or infer safety from task status.
