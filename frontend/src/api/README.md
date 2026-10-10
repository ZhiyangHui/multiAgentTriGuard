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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
