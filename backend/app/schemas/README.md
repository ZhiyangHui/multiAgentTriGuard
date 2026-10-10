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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../../README.md)
