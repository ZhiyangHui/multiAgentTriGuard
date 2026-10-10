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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
