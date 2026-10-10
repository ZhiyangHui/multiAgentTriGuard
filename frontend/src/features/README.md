# 业务功能模块

`frontend/src/features/`

以业务功能聚合页面、专用组件、局部状态和交互逻辑。

## 计划存放

任务、运行详情、审批、实验与设置模块。

## 职责边界

跨模块协作通过公开接口；避免模块之间随意读取内部状态。

## 子目录

- [`frontend/src/features/tasks/`](tasks/README.md)：任务管理界面。
- [`frontend/src/features/runs/`](runs/README.md)：运行详情与过程可视化。
- [`frontend/src/features/approvals/`](approvals/README.md)：操作授权与审批界面。
- [`frontend/src/features/experiments/`](experiments/README.md)：实验管理与对比界面。
- [`frontend/src/features/settings/`](settings/README.md)：项目与模型设置界面。

## 协作关系

- [`frontend/src/api/`](../api/README.md)：后端接口与实时事件客户端。
- [`frontend/src/stores/`](../stores/README.md)：跨页面状态。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
