# 数据访问

`backend/app/persistence/repositories/`

向业务服务提供有明确输入输出的查询和持久化能力。

## 计划存放

按业务对象组织的查询、保存、事务协作与任务领取操作。

## 职责边界

查询必须遵守项目/任务归属；并发领取和副作用去重应依靠可验证的数据库约束。

## 协作关系

- [`backend/app/persistence/models/`](../models/README.md)：数据库模型。
- [`backend/app/services/`](../../services/README.md)：业务服务。
- [`tests/integration/`](../../../../tests/integration/README.md)：集成测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
