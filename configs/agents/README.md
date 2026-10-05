# Agent 角色配置

`configs/agents/`

声明角色、模型参数、提示词引用及可申请的能力。

## 计划存放

角色配置、上下文限制、提示词版本引用。

## 职责边界

可申请能力不等于已授权；不允许模型修改自身角色和资源范围。

## 协作关系

- [`backend/app/agents/registry/`](../../backend/app/agents/registry/README.md)：Agent 登记。
- [`prompts/agents/`](../../prompts/agents/README.md)：Agent 提示词模板。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
