# 前端应用

`frontend/`

承载任务操作、安全过程可视化、审批和实验结果展示。

## 计划存放

前端源码、静态资源，以及后续确定技术栈后的构建配置。

## 职责边界

权限和任务状态以后端为准；不向浏览器暴露模型密钥、数据库凭据或容器管理能力。

## 子目录

- [`frontend/src/`](src/README.md)：前端源码。
- [`frontend/public/`](public/README.md)：公开静态资源。

## 协作关系

- [`backend/app/api/`](../backend/app/api/README.md)：API 接口层。
- [`contracts/generated/`](../contracts/generated/README.md)：生成的接口描述。
- [`tests/e2e/`](../tests/e2e/README.md)：端到端测试。

## 当前状态

当前仅建立目录与职责说明。以上内容是后续实现约定，不表示相关功能或安全措施已经实现。

[返回项目说明](../README.md)
