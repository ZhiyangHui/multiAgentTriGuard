# 后台长任务入口

`workers/task_runner/`

领取任务并驱动后端编排，使长任务不依赖浏览器连接或 HTTP 请求生命周期。

## 计划存放

任务领取、租约/心跳、取消、失败处理、进程启动与关闭。

## 职责边界

复用 services 和 orchestration；对重复领取、崩溃恢复和重试建立明确语义。

## 协作关系

- [`backend/app/orchestration/`](../../backend/app/orchestration/README.md)：工作流与运行编排。
- [`backend/app/persistence/repositories/`](../../backend/app/persistence/repositories/README.md)：数据访问。
- [`scripts/dev/`](../../scripts/dev/README.md)：开发辅助脚本。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
