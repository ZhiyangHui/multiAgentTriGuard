# 后端应用

`backend/`

提供 API、业务协调、Agent 编排、防护控制和持久化访问。

## 计划存放

应用源码，以及后续选定框架后的依赖与启动配置。

## 职责边界

保持模块化单体的清晰边界；真正的工具副作用放到受控执行环境。

## 子目录

- [`backend/app/`](app/README.md)：后端业务源码。

## 协作关系

- [`workers/`](../workers/README.md)：后台与隔离执行程序。
- [`database/`](../database/README.md)：数据库结构与初始化资源。
- [`tests/integration/`](../tests/integration/README.md)：集成测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
