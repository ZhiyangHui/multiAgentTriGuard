# 测试与验证

`tests/`

集中组织功能、集成、安全、端到端和评估逻辑的验证。

## 计划存放

按验证层级划分的测试，以及小型固定样例和测试替身。

## 职责边界

默认测试无需真实秘密、外部收件人或付费模型；真实后端测试显式启用。

## 子目录

- [`tests/unit/`](unit/README.md)：单元测试。
- [`tests/integration/`](integration/README.md)：集成测试。
- [`tests/security/`](security/README.md)：安全测试。
- [`tests/e2e/`](e2e/README.md)：端到端测试。
- [`tests/evaluation/`](evaluation/README.md)：评估逻辑正确性测试。
- [`tests/fixtures/`](fixtures/README.md)：固定测试样例与替身。

## 协作关系

- [`scripts/quality/`](../scripts/quality/README.md)：质量检查入口。
- [`docs/development/`](../docs/development/README.md)：开发指南。
- [`docs/security/`](../docs/security/README.md)：安全设计与验证文档。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
