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

本目录已有 M1 基础实现或配置；未实现能力仍按上方规划推进。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
