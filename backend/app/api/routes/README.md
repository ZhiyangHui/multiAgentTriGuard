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

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
