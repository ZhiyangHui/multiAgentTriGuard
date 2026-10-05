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

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
