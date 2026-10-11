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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)

`run_local.py`：统一启动本地服务，`--demo` 可验证无模型调用的最小流程；退出时清理本次应用进程，保留数据库。
