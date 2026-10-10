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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../../README.md)
