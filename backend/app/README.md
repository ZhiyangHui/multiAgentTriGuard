# 后端业务源码

`backend/app/`

按接口、业务、领域、安全和外部适配划分后端职责。

## 计划存放

下级模块的实现与应用装配入口。

## 职责边界

API 不直接操作底层工具；领域规则不依赖具体 Web、模型或数据库框架。

## 子目录

- [`backend/app/api/`](api/README.md)：API 接口层。
- [`backend/app/services/`](services/README.md)：业务服务。
- [`backend/app/domain/`](domain/README.md)：核心领域规则。
- [`backend/app/schemas/`](schemas/README.md)：输入输出与事件契约。
- [`backend/app/agents/`](agents/README.md)：Agent 系统。
- [`backend/app/orchestration/`](orchestration/README.md)：工作流与运行编排。
- [`backend/app/security/`](security/README.md)：三层防护控制。
- [`backend/app/tools/`](tools/README.md)：工具定义与唯一调用网关。
- [`backend/app/retrieval/`](retrieval/README.md)：文档接入与检索。
- [`backend/app/providers/`](providers/README.md)：外部服务适配器。
- [`backend/app/persistence/`](persistence/README.md)：持久化模块。
- [`backend/app/observability/`](observability/README.md)：日志、审计与指标。
- [`backend/app/core/`](core/README.md)：应用公共基础设施。

## 协作关系

- [`backend/app/domain/`](domain/README.md)：核心领域规则。
- [`backend/app/core/`](core/README.md)：应用公共基础设施。

## 当前状态

已实现 FastAPI 入口及任务接口；真实模型与完整研究流程尚未实现。

实现范围与限制见根目录 docs/requirements/modules.md；验证状态见 docs/development/verification.md。

[返回项目说明](../../README.md)
