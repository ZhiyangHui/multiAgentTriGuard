# 持久化模块

`backend/app/persistence/`

组织数据库映射、查询和事务边界。

## 计划存放

数据模型、数据访问实现及数据库生命周期辅助代码。

## 职责边界

不在 Agent 代码或接口中散落数据访问；数据库产品及 ORM 尚未在本次确定。

## 子目录

- [`backend/app/persistence/models/`](models/README.md)：数据库模型。
- [`backend/app/persistence/repositories/`](repositories/README.md)：数据访问。

## 协作关系

- [`database/`](../../../database/README.md)：数据库结构与初始化资源。
- [`backend/app/services/`](../services/README.md)：业务服务。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
