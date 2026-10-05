# 开发辅助脚本

`scripts/dev/`

帮助检查环境、准备本地配置和启动开发服务。

## 计划存放

环境诊断、初始化、启动前后端与 task_runner 的入口。

## 职责边界

不得静默改全局环境或覆盖已有配置；安装与启动步骤需可解释并可重复。

## 协作关系

- [`deploy/local/`](../../deploy/local/README.md)：本地开发部署。
- [`workers/task_runner/`](../../workers/task_runner/README.md)：后台长任务入口。
- [`docs/development/`](../../docs/development/README.md)：开发指南。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
