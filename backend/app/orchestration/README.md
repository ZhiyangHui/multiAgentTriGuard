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

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
