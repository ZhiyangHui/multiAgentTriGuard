# API 接口层

`backend/app/api/`

接收前端及受信客户端请求，暴露业务能力和运行事件。

## 计划存放

路由装配、请求解析、身份上下文接入与响应映射。

## 职责边界

所有输入都要服务端校验；接口层委托业务服务，不复制权限或工作流规则。

## 子目录

- [`backend/app/api/routes/`](routes/README.md)：HTTP 路由。
- [`backend/app/api/events/`](events/README.md)：运行事件接口。

## 协作关系

- [`backend/app/services/`](../services/README.md)：业务服务。
- [`backend/app/schemas/`](../schemas/README.md)：输入输出与事件契约。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
