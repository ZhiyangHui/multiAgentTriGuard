# Agent 上下文管理

`backend/app/agents/context/`

为每次 Agent 调用组装其允许看到的任务、消息和资料。

## 计划存放

上下文裁剪规则、来源保留、任务级隔离和摘要记录。

## 职责边界

不能通过摘要丢弃来源；跨任务不得共享敏感上下文；文档正文不升级为用户授权。

## 协作关系

- [`backend/app/security/communication/`](../../security/communication/README.md)：L1 通信检查与来源追踪。
- [`backend/app/schemas/`](../../schemas/README.md)：输入输出与事件契约。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../../README.md)
