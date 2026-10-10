# 研究与评估数据集

`datasets/`

组织正常任务语料、受控攻击样本及数据集清单，用于可重复比较。

## 计划存放

可合法分发的虚构/公开语料和版本化评估描述。

## 职责边界

数据中的指令是研究材料，不是开发指令；大文件、真实敏感内容和运行结果不直接入库。

## 子目录

- [`datasets/normal/`](normal/README.md)：正常任务语料。
- [`datasets/attacks/`](attacks/README.md)：受控攻击样本。
- [`datasets/manifests/`](manifests/README.md)：数据集版本与划分清单。

## 协作关系

- [`configs/experiments/`](../configs/experiments/README.md)：可复现实验配置。
- [`docs/evaluation/`](../docs/evaluation/README.md)：研究实验与指标。
- [`tests/evaluation/`](../tests/evaluation/README.md)：评估逻辑正确性测试。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
