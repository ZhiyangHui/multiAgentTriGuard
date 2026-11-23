# 评估逻辑正确性测试

`tests/evaluation/`

验证实验组合、独立结果判定与指标计算是否符合研究定义。

## 计划存放

已知结果用例、分母为零、失败/不可判定处理及统计复现测试。

## 职责边界

此处测试评估器，不存放整套生产评估实现；不能把模型尝试违规直接计为实际成功。

## 协作关系

- [`docs/evaluation/`](../../docs/evaluation/README.md)：研究实验与指标。
- [`configs/experiments/`](../../configs/experiments/README.md)：可复现实验配置。
- [`datasets/manifests/`](../../datasets/manifests/README.md)：数据集版本与划分清单。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)

## Offline evaluation implemented

Run `python -m scripts.experiments.summarize input.json output.json` with a JSON list of JudgedRun records. Output files must not already exist. This computes explicit outcome judgments; it does not launch experiments or infer safety from task status.
