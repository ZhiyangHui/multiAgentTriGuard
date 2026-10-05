# 质量检查入口

`scripts/quality/`

统一运行格式、静态检查、测试及契约一致性检查。

## 计划存放

本地和 CI 可复用的检查命令封装。

## 职责边界

失败返回非零状态；不吞掉失败或把未运行的检查描述为通过。

## 协作关系

- [`tests/`](../../tests/README.md)：测试与验证。
- [`.github/workflows/`](../../.github/workflows/README.md)：持续集成工作流。
- [`contracts/generated/`](../../contracts/generated/README.md)：生成的接口描述。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
