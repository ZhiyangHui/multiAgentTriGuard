# 项目文档

`docs/`

集中维护需求、架构、技术决策、安全、实验和开发运维说明。

## 计划存放

按主题分类的文档及其状态、适用版本和交叉引用。

## 职责边界

一个事实尽量只有一个权威维护位置；明确区分已实现、待实现和已验证。

## 子目录

- [`docs/requirements/`](requirements/README.md)：需求与范围。
- [`docs/architecture/`](architecture/README.md)：系统架构。
- [`docs/adr/`](adr/README.md)：架构决策记录。
- [`docs/api/`](api/README.md)：接口使用文档。
- [`docs/security/`](security/README.md)：安全设计与验证文档。
- [`docs/evaluation/`](evaluation/README.md)：研究实验与指标。
- [`docs/development/`](development/README.md)：开发指南。
- [`docs/operations/`](operations/README.md)：部署与运维指南。

## 协作关系

- [`backend/app/`](../backend/app/README.md)：后端业务源码。
- [`scripts/`](../scripts/README.md)：开发与维护脚本。
- [`tests/`](../tests/README.md)：测试与验证。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
