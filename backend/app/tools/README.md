# 工具定义与唯一调用网关

`backend/app/tools/`

登记工具描述和参数契约，将所有工具请求统一送入授权及隔离执行流程。

## 计划存放

显式工具注册表、参数校验、请求标识、调用网关与结果封装。

## 职责边界

不在 Agent 可直接调用的函数中执行文件或网络副作用；实际实现位于隔离 tool_runner。

## 协作关系

- [`workers/tool_runner/tools/`](../../../workers/tool_runner/tools/README.md)：工具实际实现。
- [`backend/app/security/authorization/`](../security/authorization/README.md)：L2 工具与资源授权。
- [`backend/app/security/sandbox/`](../security/sandbox/README.md)：L3 隔离环境管理。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)

## 双 Agent 最小闭环（2026-10-12）

gateway.py 校验参数、按宿主角色授权并记录 L2 决定；授权通过后提交受限工具执行。拒绝调用不触达工具，隔离失败无宿主回退。
