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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)

实验面板采用共享空间，无登录和前端访问令牌。访问范围由本机监听或部署入口限制；Agent 工具授权保持独立。
