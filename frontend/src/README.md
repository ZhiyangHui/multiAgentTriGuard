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

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
