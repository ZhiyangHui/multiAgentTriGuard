# 数据库迁移

`database/migrations/`

以有序、可追踪的方式演进数据库结构。

## 计划存放

结构变更、必要的数据迁移、前置条件和回滚/恢复说明。

## 职责边界

已应用迁移不随意改写；破坏性变更先评估备份、兼容性和恢复能力。

## 协作关系

- [`backend/app/persistence/models/`](../../backend/app/persistence/models/README.md)：数据库模型。
- [`scripts/db/`](../../scripts/db/README.md)：数据库操作脚本。
- [`tests/integration/`](../../tests/integration/README.md)：集成测试。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
