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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
