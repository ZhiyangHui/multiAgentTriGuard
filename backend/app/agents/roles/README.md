# Agent 角色

`backend/app/agents/roles/`

实现检索、规划和执行等角色各自的判断与结构化输出。

## 计划存放

角色实现、输入输出约定和模型调用组织。

## 职责边界

角色不决定运行身份与授权范围；路由、预算和结束条件由编排层管理。

## 协作关系

- [`backend/app/agents/context/`](../context/README.md)：Agent 上下文管理。
- [`backend/app/agents/registry/`](../registry/README.md)：Agent 登记。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
