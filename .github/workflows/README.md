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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
