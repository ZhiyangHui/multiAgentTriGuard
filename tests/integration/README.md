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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
