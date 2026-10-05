# Agent 登记

`backend/app/agents/registry/`

将受支持的角色标识映射到经过配置和审核的实现。

## 计划存放

显式注册表、角色元数据和能力声明。

## 职责边界

能力声明不是授权；不根据模型或文档指定的字符串动态导入任意模块。

## 协作关系

- [`backend/app/agents/roles/`](../roles/README.md)：Agent 角色。
- [`configs/agents/`](../../../../configs/agents/README.md)：Agent 角色配置。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
