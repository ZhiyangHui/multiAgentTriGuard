# 工具实际实现

`workers/tool_runner/tools/`

实现允许的文件读取、报告写入和模拟消息发送等具体操作。

## 计划存放

受控函数、参数处理、输出格式及操作证据。

## 职责边界

只访问已分配资源；未知工具拒绝；不接受模型提供的任意脚本或动态模块。

## 协作关系

- [`backend/app/tools/`](../../../backend/app/tools/README.md)：工具定义与唯一调用网关。
- [`workers/tool_runner/runtime/`](../runtime/README.md)：工具执行协议与生命周期。
- [`tests/security/`](../../../tests/security/README.md)：安全测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../../../README.md)
