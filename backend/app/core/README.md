# 应用公共基础设施

`backend/app/core/`

管理配置加载、统一错误类型和启动/关闭资源生命周期。

## 计划存放

配置校验、依赖装配、错误映射、资源初始化与释放。

## 职责边界

不成为业务杂物目录；未实现的后端不能悄悄启用或降级到不受限执行。

## 协作关系

- [`configs/app/`](../../../configs/app/README.md)：应用配置。
- [`backend/app/services/`](../services/README.md)：业务服务。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
