# 三层防护控制

`backend/app/security/`

分别实现信息检查、工具授权和实际隔离环境管理。

## 计划存放

三层模块接口、检查结果和策略版本的统一关联。

## 职责边界

一层放行不能替代下一层；未知状态、组件异常和未实现后端默认不执行。

## 子目录

- [`backend/app/security/communication/`](communication/README.md)：L1 通信检查与来源追踪。
- [`backend/app/security/authorization/`](authorization/README.md)：L2 工具与资源授权。
- [`backend/app/security/sandbox/`](sandbox/README.md)：L3 隔离环境管理。

## 协作关系

- [`docs/security/`](../../../docs/security/README.md)：安全设计与验证文档。
- [`tests/security/`](../../../tests/security/README.md)：安全测试。
- [`configs/security/`](../../../configs/security/README.md)：三层防护配置。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
