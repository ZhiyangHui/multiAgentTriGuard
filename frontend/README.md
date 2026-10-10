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

已实现 Vue 3 / Pinia / Router / Element Plus 任务工作台与 SSE 客户端。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../README.md)
