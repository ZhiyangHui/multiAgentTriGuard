# HTTP 路由

`backend/app/api/routes/`

定义任务、运行、审批、实验和设置等请求入口。

## 计划存放

端点、输入校验、状态码与稳定错误响应。

## 职责边界

长任务返回可追踪的任务标识；不得占用请求处理流程等待整场实验完成。

## 协作关系

- [`backend/app/services/`](../../services/README.md)：业务服务。
- [`backend/app/schemas/`](../../schemas/README.md)：输入输出与事件契约。

## 当前状态

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
