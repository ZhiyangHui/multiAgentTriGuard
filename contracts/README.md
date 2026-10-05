# 共享接口契约

`contracts/`

存放由后端权威数据契约导出的跨组件描述。

## 计划存放

API、事件和必要内部协议的共享产物及其生成约定。

## 职责边界

权威定义在 backend/app/schemas，不手工维护另一套冲突的接口事实。

## 子目录

- [`contracts/generated/`](generated/README.md)：生成的接口描述。

## 协作关系

- [`backend/app/schemas/`](../backend/app/schemas/README.md)：输入输出与事件契约。
- [`frontend/src/api/`](../frontend/src/api/README.md)：后端接口与实时事件客户端。
- [`docs/api/`](../docs/api/README.md)：接口使用文档。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
