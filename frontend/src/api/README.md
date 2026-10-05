# 后端接口与实时事件客户端

`frontend/src/api/`

统一封装类型化请求、鉴权会话、错误处理和事件订阅。

## 计划存放

HTTP 客户端、事件连接、断线重连及按游标补取。

## 职责边界

非幂等操作不盲目自动重试；接口类型优先从后端契约生成。

## 协作关系

- [`contracts/generated/`](../../../contracts/generated/README.md)：生成的接口描述。
- [`backend/app/api/`](../../../backend/app/api/README.md)：API 接口层。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
