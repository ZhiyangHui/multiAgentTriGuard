# 工作流与运行编排

`backend/app/orchestration/`

协调 Agent 节点、消息传递、工具请求、暂停审批和最终结束。

## 计划存放

图/状态机、节点路由、任务预算、检查点和恢复规则。

## 职责边界

来源检查与工具网关不可绕过；检查点恢复不等于副作用安全重试，需独立幂等记录。

## 协作关系

- [`workers/task_runner/`](../../../workers/task_runner/README.md)：后台长任务入口。
- [`backend/app/tools/`](../tools/README.md)：工具定义与唯一调用网关。
- [`backend/app/security/`](../security/README.md)：三层防护控制。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)

## 双 Agent 最小闭环（2026-10-12）

agent_workflow.py 使用 LangGraph 与 LangChain Runnable 编排双 Agent。三层从启动共同启用；每次运行至多 4 次模型请求、4 次工具申请。运行中逐项保存关联证据，失败也保留记录。
