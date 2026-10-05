# 持续集成工作流

`.github/workflows/`

在后续实现后自动运行格式、类型、测试与构建检查。

## 计划存放

经审查的工作流配置、最小权限与有界运行时间。

## 职责边界

不默认执行付费模型调用或发布部署；不向不可信变更提供秘密。README 不会触发工作流。

## 协作关系

- [`scripts/quality/`](../../scripts/quality/README.md)：质量检查入口。
- [`tests/`](../../tests/README.md)：测试与验证。
- [`docs/development/`](../../docs/development/README.md)：开发指南。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
