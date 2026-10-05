# 数据库操作脚本

`scripts/db/`

调用迁移与种子机制，便于开发和测试管理数据库。

## 计划存放

迁移入口、状态查看、测试数据初始化与受限重置。

## 职责边界

显式区分环境；清库或破坏性操作必须明确目标，禁止默认指向生产数据。

## 协作关系

- [`database/migrations/`](../../database/migrations/README.md)：数据库迁移。
- [`database/seeds/`](../../database/seeds/README.md)：开发和测试种子数据。
- [`docs/operations/`](../../docs/operations/README.md)：部署与运维指南。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
