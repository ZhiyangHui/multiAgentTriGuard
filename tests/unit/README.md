# 单元测试

`tests/unit/`

验证单一模块的状态规则、参数校验、来源传递和纯计算行为。

## 计划存放

独立快速用例、边界值与不变量性质测试。

## 职责边界

默认不依赖真实数据库、网络或容器；避免只复述实现而不验证行为。

## 协作关系

- [`backend/app/domain/`](../../backend/app/domain/README.md)：核心领域规则。
- [`tests/fixtures/`](../fixtures/README.md)：固定测试样例与替身。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
