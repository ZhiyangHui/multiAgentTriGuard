# 业务服务

`backend/app/services/`

实现创建任务、处理审批、启动实验和管理运行等应用用例。

## 计划存放

事务协调、状态迁移调用、资源范围绑定与业务错误处理。

## 职责边界

通过领域规则和数据访问模块协作；不在这里实现提示词检测或容器底层操作。

## 协作关系

- [`backend/app/domain/`](../domain/README.md)：核心领域规则。
- [`backend/app/persistence/repositories/`](../persistence/repositories/README.md)：数据访问。
- [`workers/task_runner/`](../../../workers/task_runner/README.md)：后台长任务入口。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
