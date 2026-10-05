# 本地开发部署

`deploy/local/`

描述前端、后端、数据库与后台任务执行程序如何在本地协作。

## 计划存放

选型后的服务编排、健康检查、开发端口与数据卷说明。

## 职责边界

默认只暴露必要的本地接口；测试资源与个人真实数据分开。

## 协作关系

- [`scripts/dev/`](../../scripts/dev/README.md)：开发辅助脚本。
- [`configs/app/`](../../configs/app/README.md)：应用配置。
- [`workers/task_runner/`](../../workers/task_runner/README.md)：后台长任务入口。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
