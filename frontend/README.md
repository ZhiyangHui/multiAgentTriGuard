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

实验面板采用共享空间，无登录和前端访问令牌。访问范围由本机监听或部署入口限制；Agent 工具授权保持独立。

实验准备位于 `/tasks`：导入单个 JSON（title、prompt、可选 document），预览并一键执行。
结果位于 `/runs/:id`：真实事件、当前防护边界、结果与已采集的用量；支持刷新、取消和补投。
示例文件为 `public/example-task.json`，页面提供下载。防护组合尚不可切换，不伪造多 Agent 轨迹或研究指标。

结果报告包含实验结果、分层防护、数据与成本、批量评测指标四个分区。三层并列展示，缺少配置或执行证据时明确标为未记录。研究指标目前显示待评测及计算口径；后端尚无批量标注与违规证据汇总接口，不从任务状态推算比例。

## File notes

- [package.json](package.json) — Declares frontend dependencies and the dev, test, and production build commands.
- [tsconfig.json](tsconfig.json) — Defines the TypeScript settings used by Vue type checking.
- [pnpm-lock.yaml](pnpm-lock.yaml) — Generated dependency resolutions used by frozen installs. Update through pnpm.
