# Agent 提示词模板

`prompts/agents/`

定义检索、规划和执行角色的任务说明及预期输出格式。

## 计划存放

按角色和版本组织的模板、变量定义和变更说明。

## 职责边界

不嵌入秘密或固定授权结论；每次运行记录模板版本或哈希。

## 协作关系

- [`backend/app/agents/roles/`](../../backend/app/agents/roles/README.md)：Agent 角色。
- [`configs/agents/`](../../configs/agents/README.md)：Agent 角色配置。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
