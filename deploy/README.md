# 部署配置

`deploy/`

组织本地应用服务和独立工具隔离环境的构建与运行配置。

## 计划存放

本地服务组合、隔离镜像定义和运行参数模板。

## 职责边界

不把开发配置直接当生产配置；秘密由运行环境注入，镜像不内置凭据。

## 子目录

- [`deploy/local/`](local/README.md)：本地开发部署。
- [`deploy/sandbox/`](sandbox/README.md)：隔离执行部署。

## 协作关系

- [`docs/operations/`](../docs/operations/README.md)：部署与运维指南。
- [`scripts/dev/`](../scripts/dev/README.md)：开发辅助脚本。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
