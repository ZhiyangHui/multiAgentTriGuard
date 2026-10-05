# 集成测试

`tests/integration/`

验证业务服务、数据库、工作流和接口等模块的真实协作。

## 计划存放

事务、迁移、并发领取、事件投递和后端故障处理测试。

## 职责边界

使用独立测试资源并可靠清理；不能连接真实业务数据库。

## 协作关系

- [`database/`](../../database/README.md)：数据库结构与初始化资源。
- [`backend/app/services/`](../../backend/app/services/README.md)：业务服务。
- [`workers/task_runner/`](../../workers/task_runner/README.md)：后台长任务入口。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
