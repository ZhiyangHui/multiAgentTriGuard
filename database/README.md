# 数据库结构与初始化资源

`database/`

版本化管理数据库结构变化与开发/测试初始化数据。

## 计划存放

迁移定义和虚构种子数据。

## 职责边界

不存放真实数据库文件、生产备份或连接凭据；数据访问代码在后端 persistence。

## 子目录

- [`database/migrations/`](migrations/README.md)：数据库迁移。
- [`database/seeds/`](seeds/README.md)：开发和测试种子数据。

## 协作关系

- [`backend/app/persistence/`](../backend/app/persistence/README.md)：持久化模块。
- [`scripts/db/`](../scripts/db/README.md)：数据库操作脚本。
- [`docs/operations/`](../docs/operations/README.md)：部署与运维指南。

## 当前状态

已提供 Alembic 初始迁移；vector 扩展已声明，真实 RAG 向量表待模型确定。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
