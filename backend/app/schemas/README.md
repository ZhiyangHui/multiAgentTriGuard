# 输入输出与事件契约

`backend/app/schemas/`

定义 API、Agent 消息、工具请求和运行事件的可验证数据结构。

## 计划存放

版本化请求/响应、消息来源字段、工具参数与序列化规则。

## 职责边界

拒绝未知或不合法字段；数据格式正确不代表具有权限。共享描述从这里生成。

## 协作关系

- [`contracts/generated/`](../../../contracts/generated/README.md)：生成的接口描述。
- [`backend/app/domain/`](../domain/README.md)：核心领域规则。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
