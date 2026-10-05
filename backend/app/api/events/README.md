# 运行事件接口

`backend/app/api/events/`

让客户端订阅任务进度并在断线后补取事件。

## 计划存放

事件序号、游标、订阅授权、心跳和重连语义。

## 职责边界

按任务归属过滤事件；避免公开原始秘密、完整凭据或他人运行数据。

## 协作关系

- [`backend/app/observability/`](../../observability/README.md)：日志、审计与指标。
- [`frontend/src/api/`](../../../../frontend/src/api/README.md)：后端接口与实时事件客户端。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
