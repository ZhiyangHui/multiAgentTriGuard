# 数据库模型

`backend/app/persistence/models/`

表达任务、运行、消息、工具调用、审批和实验记录的存储结构。

## 计划存放

表映射、关系、索引约束与字段定义。

## 职责边界

存储模型不直接作为 API 响应；结构变更必须配套迁移；Task 与 Run 分开。

## 协作关系

- [`database/migrations/`](../../../../database/migrations/README.md)：数据库迁移。
- [`backend/app/schemas/`](../../schemas/README.md)：输入输出与事件契约。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
