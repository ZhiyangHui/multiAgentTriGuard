# multiAgentTriGuard

IEMS5910 多智能体三层协同安全研究项目。围绕通信检查、工具授权和执行隔离，
研究间接提示注入的传播、越权尝试与实际执行结果。

## 当前范围

本次按已确认的目录结构建立文件夹及中文职责说明，包含前后端、数据库、Agent、
三层防护、后台执行、数据集、脚本、测试和文档。每个目录均有 README.md。

**当前已进入 M1 基础原型开发。** 已实现任务 API、数据库迁移、后台任务入口、Vue 页面、
SSE 事件及防护基线。demo 输出是确定性资料预览，不是大模型生成，也不代表完整防护已完成。

- [功能模块与验收计划](docs/requirements/modules.md)
- [本地启动与验证](docs/development/getting-started.md)
- [当前运行架构与限制](docs/architecture/runtime.md)
- [验证记录](docs/development/verification.md)
根目录 workers/ 按本次确认的结构保留；task_runner 复用后端编排，tool_runner 在隔离环境执行。

## 顶层导航

- [`frontend/`](frontend/README.md)：承载任务操作、安全过程可视化、审批和实验结果展示。
- [`backend/`](backend/README.md)：提供 API、业务协调、Agent 编排、防护控制和持久化访问。
- [`workers/`](workers/README.md)：保存后台长任务和受限工具执行程序的运行入口，按本次确认保留为根目录。
- [`database/`](database/README.md)：版本化管理数据库结构变化与开发/测试初始化数据。
- [`contracts/`](contracts/README.md)：存放由后端权威数据契约导出的跨组件描述。
- [`configs/`](configs/README.md)：按应用、Agent、防护和实验组织可版本化配置。
- [`prompts/`](prompts/README.md)：将提示词模板与业务代码分开管理，支持复现和对比。
- [`datasets/`](datasets/README.md)：组织正常任务语料、受控攻击样本及数据集清单，用于可重复比较。
- [`scripts/`](scripts/README.md)：为常见开发、数据管理、质量检查、实验和维护操作提供统一入口。
- [`tests/`](tests/README.md)：集中组织功能、集成、安全、端到端和评估逻辑的验证。
- [`docs/`](docs/README.md)：集中维护需求、架构、技术决策、安全、实验和开发运维说明。
- [`deploy/`](deploy/README.md)：组织本地应用服务和独立工具隔离环境的构建与运行配置。
- [`.github/`](.github/README.md)：保存与仓库托管、自动检查和协作流程有关的配置。

## 完整目录索引

子目录 README 均包含计划内容、职责边界及相关模块链接。

- [`frontend/`](frontend/README.md)：前端应用
  - [`frontend/src/`](frontend/src/README.md)：前端源码
    - [`frontend/src/app/`](frontend/src/app/README.md)：应用入口、路由与布局
    - [`frontend/src/features/`](frontend/src/features/README.md)：业务功能模块
      - [`frontend/src/features/tasks/`](frontend/src/features/tasks/README.md)：任务管理界面
      - [`frontend/src/features/runs/`](frontend/src/features/runs/README.md)：运行详情与过程可视化
      - [`frontend/src/features/approvals/`](frontend/src/features/approvals/README.md)：操作授权与审批界面
      - [`frontend/src/features/experiments/`](frontend/src/features/experiments/README.md)：实验管理与对比界面
      - [`frontend/src/features/settings/`](frontend/src/features/settings/README.md)：项目与模型设置界面
    - [`frontend/src/components/`](frontend/src/components/README.md)：通用界面组件
    - [`frontend/src/api/`](frontend/src/api/README.md)：后端接口与实时事件客户端
    - [`frontend/src/stores/`](frontend/src/stores/README.md)：跨页面状态
    - [`frontend/src/lib/`](frontend/src/lib/README.md)：前端公共工具
    - [`frontend/src/types/`](frontend/src/types/README.md)：前端专用类型
  - [`frontend/public/`](frontend/public/README.md)：公开静态资源
- [`backend/`](backend/README.md)：后端应用
  - [`backend/app/`](backend/app/README.md)：后端业务源码
    - [`backend/app/api/`](backend/app/api/README.md)：API 接口层
      - [`backend/app/api/routes/`](backend/app/api/routes/README.md)：HTTP 路由
      - [`backend/app/api/events/`](backend/app/api/events/README.md)：运行事件接口
    - [`backend/app/services/`](backend/app/services/README.md)：业务服务
    - [`backend/app/domain/`](backend/app/domain/README.md)：核心领域规则
    - [`backend/app/schemas/`](backend/app/schemas/README.md)：输入输出与事件契约
    - [`backend/app/agents/`](backend/app/agents/README.md)：Agent 系统
      - [`backend/app/agents/roles/`](backend/app/agents/roles/README.md)：Agent 角色
      - [`backend/app/agents/context/`](backend/app/agents/context/README.md)：Agent 上下文管理
      - [`backend/app/agents/registry/`](backend/app/agents/registry/README.md)：Agent 登记
    - [`backend/app/orchestration/`](backend/app/orchestration/README.md)：工作流与运行编排
    - [`backend/app/security/`](backend/app/security/README.md)：三层防护控制
      - [`backend/app/security/communication/`](backend/app/security/communication/README.md)：L1 通信检查与来源追踪
      - [`backend/app/security/authorization/`](backend/app/security/authorization/README.md)：L2 工具与资源授权
      - [`backend/app/security/sandbox/`](backend/app/security/sandbox/README.md)：L3 隔离环境管理
    - [`backend/app/tools/`](backend/app/tools/README.md)：工具定义与唯一调用网关
    - [`backend/app/retrieval/`](backend/app/retrieval/README.md)：文档接入与检索
    - [`backend/app/providers/`](backend/app/providers/README.md)：外部服务适配器
    - [`backend/app/persistence/`](backend/app/persistence/README.md)：持久化模块
      - [`backend/app/persistence/models/`](backend/app/persistence/models/README.md)：数据库模型
      - [`backend/app/persistence/repositories/`](backend/app/persistence/repositories/README.md)：数据访问
    - [`backend/app/observability/`](backend/app/observability/README.md)：日志、审计与指标
    - [`backend/app/core/`](backend/app/core/README.md)：应用公共基础设施
- [`workers/`](workers/README.md)：后台与隔离执行程序
  - [`workers/task_runner/`](workers/task_runner/README.md)：后台长任务入口
  - [`workers/tool_runner/`](workers/tool_runner/README.md)：隔离工具执行程序
    - [`workers/tool_runner/tools/`](workers/tool_runner/tools/README.md)：工具实际实现
    - [`workers/tool_runner/runtime/`](workers/tool_runner/runtime/README.md)：工具执行协议与生命周期
- [`database/`](database/README.md)：数据库结构与初始化资源
  - [`database/migrations/`](database/migrations/README.md)：数据库迁移
  - [`database/seeds/`](database/seeds/README.md)：开发和测试种子数据
- [`contracts/`](contracts/README.md)：共享接口契约
  - [`contracts/generated/`](contracts/generated/README.md)：生成的接口描述
- [`configs/`](configs/README.md)：非敏感配置
  - [`configs/app/`](configs/app/README.md)：应用配置
  - [`configs/agents/`](configs/agents/README.md)：Agent 角色配置
  - [`configs/security/`](configs/security/README.md)：三层防护配置
  - [`configs/experiments/`](configs/experiments/README.md)：可复现实验配置
- [`prompts/`](prompts/README.md)：版本化提示词
  - [`prompts/agents/`](prompts/agents/README.md)：Agent 提示词模板
  - [`prompts/detectors/`](prompts/detectors/README.md)：检测器提示词模板
- [`datasets/`](datasets/README.md)：研究与评估数据集
  - [`datasets/normal/`](datasets/normal/README.md)：正常任务语料
  - [`datasets/attacks/`](datasets/attacks/README.md)：受控攻击样本
  - [`datasets/manifests/`](datasets/manifests/README.md)：数据集版本与划分清单
- [`scripts/`](scripts/README.md)：开发与维护脚本
  - [`scripts/dev/`](scripts/dev/README.md)：开发辅助脚本
  - [`scripts/db/`](scripts/db/README.md)：数据库操作脚本
  - [`scripts/quality/`](scripts/quality/README.md)：质量检查入口
  - [`scripts/experiments/`](scripts/experiments/README.md)：实验启动与结果处理脚本
  - [`scripts/maintenance/`](scripts/maintenance/README.md)：维护与诊断脚本
- [`tests/`](tests/README.md)：测试与验证
  - [`tests/unit/`](tests/unit/README.md)：单元测试
  - [`tests/integration/`](tests/integration/README.md)：集成测试
  - [`tests/security/`](tests/security/README.md)：安全测试
  - [`tests/e2e/`](tests/e2e/README.md)：端到端测试
  - [`tests/evaluation/`](tests/evaluation/README.md)：评估逻辑正确性测试
  - [`tests/fixtures/`](tests/fixtures/README.md)：固定测试样例与替身
- [`docs/`](docs/README.md)：项目文档
  - [`docs/requirements/`](docs/requirements/README.md)：需求与范围
  - [`docs/architecture/`](docs/architecture/README.md)：系统架构
  - [`docs/adr/`](docs/adr/README.md)：架构决策记录
  - [`docs/api/`](docs/api/README.md)：接口使用文档
  - [`docs/security/`](docs/security/README.md)：安全设计与验证文档
  - [`docs/evaluation/`](docs/evaluation/README.md)：研究实验与指标
  - [`docs/development/`](docs/development/README.md)：开发指南
  - [`docs/operations/`](docs/operations/README.md)：部署与运维指南
- [`deploy/`](deploy/README.md)：部署配置
  - [`deploy/local/`](deploy/local/README.md)：本地开发部署
  - [`deploy/sandbox/`](deploy/sandbox/README.md)：隔离执行部署
- [`.github/`](.github/README.md)：GitHub 仓库协作配置
  - [`.github/workflows/`](.github/workflows/README.md)：持续集成工作流

## 模块协作约定

1. 前端提交任务意图，后端验证身份、资源范围和输入并登记任务。
2. task_runner 领取长任务并复用后端业务及 Agent 编排；模型不决定自己的权限。
3. 外部资料与 Agent 消息经 L1 检查并保留来源；摘要和转述不转化为用户授权。
4. 工具请求统一经过后端 tools 网关和 L2 授权，再由 L3 管理的 tool_runner 执行。
5. 数据库保存状态与索引，审计关联消息、防护决定和执行结果；评估器独立判定实际违规。
6. scripts 提供辅助入口，不复制 worker、权限判断或业务逻辑。

## 维护与开发

- 先讨论并确认技术选型，再添加依赖与实现；目录说明不会自动授权部署或发布。
- 代码实现后同步更新所属目录说明，清楚区分计划、实现和验证状态。
- 输入输出契约在后端定义，生成共享产物，避免前后端各自维护冲突版本。
- 采用明确接口扩展模型、Agent、检测器、工具和沙箱；新增工具同时定义授权与测试。
- 配置错误、未知身份、未知工具或隔离后端不可用时默认不执行。
- 测试和实验仅使用授权、虚构或可合法使用的数据；真实凭据不进入仓库。
- 工具执行的真实隔离依靠运行环境落实，文件夹名称或接口定义不能证明安全。
- 数据库文件、备份、运行产物和本地环境不属于这份源码目录规划。

详细协作约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。
环境变量的预留说明见 [.env.example](.env.example)。

## 许可证

本项目适用现有 [LICENSE](LICENSE)。本次目录整理未修改许可证。
第三方依赖和素材应分别遵守其适用条款。

## File notes

- [LICENSE](LICENSE) — Authoritative terms governing use of the repository.
