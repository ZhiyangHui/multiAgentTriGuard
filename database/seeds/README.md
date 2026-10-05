# 开发和测试种子数据

`database/seeds/`

提供可重复初始化的虚构项目、任务和配置数据。

## 计划存放

固定数据定义、版本及幂等插入规则。

## 职责边界

不写入真实密钥或默认生产账号；研究语料归 datasets，单元测试小样本归 fixtures。

## 协作关系

- [`scripts/db/`](../../scripts/db/README.md)：数据库操作脚本。
- [`datasets/`](../../datasets/README.md)：研究与评估数据集。
- [`tests/fixtures/`](../../tests/fixtures/README.md)：固定测试样例与替身。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
