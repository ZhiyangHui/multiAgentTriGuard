# Agent 系统

`backend/app/agents/`

组织各角色能力、上下文和登记方式，供工作流按需调用。

## 计划存放

角色接口、上下文组装及显式注册机制。

## 职责边界

Agent 只能提出操作意图，不直接获取数据库、宿主文件或容器管理权限。

## 子目录

- [`backend/app/agents/roles/`](roles/README.md)：Agent 角色。
- [`backend/app/agents/context/`](context/README.md)：Agent 上下文管理。
- [`backend/app/agents/registry/`](registry/README.md)：Agent 登记。

## 协作关系

- [`backend/app/orchestration/`](../orchestration/README.md)：工作流与运行编排。
- [`prompts/agents/`](../../../prompts/agents/README.md)：Agent 提示词模板。
- [`backend/app/providers/`](../providers/README.md)：外部服务适配器。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)

## 双 Agent 最小闭环（2026-10-12）

已实现执行 Agent 与报告 Agent 两个云端角色。模型自行选择 read_file 参数；宿主执行授权，工具结果经 L1 检查后回传。完整检索/规划角色与 RAG 尚未实现。
