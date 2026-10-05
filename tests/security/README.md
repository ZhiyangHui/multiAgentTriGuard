# 安全测试

`tests/security/`

验证来源传播、权限边界、审批绑定和工具实际隔离效果。

## 计划存放

注入、越权、路径穿越、链接绕过、重放、网络限制及超时清理用例。

## 职责边界

区分策略单元测试和真实隔离验收；依据实际副作用取证，不只检查拒绝文字。

## 协作关系

- [`backend/app/security/`](../../backend/app/security/README.md)：三层防护控制。
- [`workers/tool_runner/`](../../workers/tool_runner/README.md)：隔离工具执行程序。
- [`docs/security/`](../../docs/security/README.md)：安全设计与验证文档。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../README.md)
