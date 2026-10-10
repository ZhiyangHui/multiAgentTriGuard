# 前端源码

`frontend/src/`

组织界面、交互、接口访问和前端状态，按业务功能与公共能力分层。

## 计划存放

应用入口、业务功能模块、公共组件及类型。

## 职责边界

业务专用代码优先放入对应 feature；仅确有复用需求时提取到公共目录。

## 子目录

- [`frontend/src/app/`](app/README.md)：应用入口、路由与布局。
- [`frontend/src/features/`](features/README.md)：业务功能模块。
- [`frontend/src/components/`](components/README.md)：通用界面组件。
- [`frontend/src/api/`](api/README.md)：后端接口与实时事件客户端。
- [`frontend/src/stores/`](stores/README.md)：跨页面状态。
- [`frontend/src/lib/`](lib/README.md)：前端公共工具。
- [`frontend/src/types/`](types/README.md)：前端专用类型。

## 协作关系

- [`frontend/public/`](../public/README.md)：公开静态资源。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
