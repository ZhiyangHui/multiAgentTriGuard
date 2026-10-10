# 后台与隔离执行程序

`workers/`

保存后台长任务和受限工具执行程序的运行入口，按本次确认保留为根目录。

## 计划存放

task_runner 与 tool_runner 两类执行程序。

## 职责边界

后台任务复用后端业务；工具工作进程使用更小的权限和依赖，不复制整个后端应用。

## 子目录

- [`workers/task_runner/`](task_runner/README.md)：后台长任务入口。
- [`workers/tool_runner/`](tool_runner/README.md)：隔离工具执行程序。

## 协作关系

- [`backend/app/orchestration/`](../backend/app/orchestration/README.md)：工作流与运行编排。
- [`scripts/dev/`](../scripts/dev/README.md)：开发辅助脚本。
- [`deploy/`](../deploy/README.md)：部署配置。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
