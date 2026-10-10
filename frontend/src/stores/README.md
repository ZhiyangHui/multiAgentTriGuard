# 跨页面状态

`frontend/src/stores/`

管理确实需要跨页面共享的客户端状态。

## 计划存放

当前项目、界面偏好、跨页面选择与连接状态。

## 职责边界

不复制一套后端权威状态；页面局部状态留在 feature，秘密不得长期缓存。

## 协作关系

- [`frontend/src/features/`](../features/README.md)：业务功能模块。
- [`frontend/src/api/`](../api/README.md)：后端接口与实时事件客户端。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
