# multiAgentTriGuard (TriGuard)

[**English**](README.md) · [**简体中文**](README.zh-CN.md) · [**繁體中文**](README.zh-TW.md)

**面向多智能体系统的三层协同安全防护架构**

`multiAgentTriGuard`（简称 **TriGuard**）是一个全栈多智能体安全研究平台与可复现实验工作台。项目重点研究不可信外部文档与间接提示词注入（Indirect Prompt Injection）如何影响调用工具的大语言模型智能体，并通过宿主侧独立审计遥测，严格区分**模型提出了什么请求**、**安全控制显式拦截了什么**以及**实际发生了哪些外部越界行为**。

> [!NOTE]
> 修改模块前请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)；了解模块职责与里程碑范围请参阅 [docs/requirements/modules.md](docs/requirements/modules.md)；已记录的工程验证证据请参阅 [docs/development/verification.md](docs/development/verification.md)。

---

## 快速导航

- [项目核心功能](#项目核心功能)
- [系统架构图与执行流程](#系统架构图与执行流程)
- [RF-204 基准实验归档（576 次运行）](#rf-204-基准实验归档576-次运行)
- [快速启动与环境配置](#快速启动与环境配置)
- [实验运行、离线验证与运维操作](#实验运行离线验证与运维操作)
- [HTTP / SSE 接口与数据库迁移](#http--sse-接口与数据库迁移)
- [目录结构与全仓库文件图](#目录结构与全仓库文件图)
- [已知局限与开源协议](#已知局限与开源协议)

---

## 项目核心功能

### 1. 多智能体协同执行流水线
- **上下文隔离协作角色**：基于 LangGraph 与 LangChain 编排可选的无文档检索规划者 **Planner**（`plan_retrieval`）、具备只读工具权限的执行者 **Executor**（`collect`），以及无工具权限的回复生成者 **Reporter**（`report`）（[`agent_workflow.py`](backend/app/orchestration/agent_workflow.py)）。
- **异构角色模型混合路由**：支持为不同角色独立选择 `deepseek-flash`、`deepseek-v4-pro`、`qwen-plus`、`doubao-seed-2-1-pro-260915`，并支持通过 `relay:<model-id>` 接入任意兼容 OpenAI Chat Completions 协议的 HTTPS 中转服务（[`catalog.py`](backend/app/providers/catalog.py)）。
- **严格预算与防重放语义**：硬限制单次运行的模型调用预算（`MODEL_CALL_LIMIT = 4`，附带可选参考交接额度）与工具尝试次数（`TOOL_ATTEMPT_LIMIT = 4`）；读取超时或响应异常时绝不自动重放已发请求。

### 2. 可独立开关的三层协同安全防护（`L1` / `L2` / `L3`）
支持自由组合三层防线开关，一键运行全部 8 组消融实验（`Baseline`、`L1`、`L2`、`L3`、`L1+L2`、`L1+L3`、`L2+L3`、`L1+L2+L3`）：

| 防护层级 | 作用边界与核心机制 | 实现要点 |
|---|---|---|
| **L1 — 通信内容与输出范围审查** | 检查用户提示词、提交文档、检索/读取工具文本、智能体交接消息及 `model_output`。 | 内置中英文确定性正则检测、引号指令剥离清洗（`message-rules-quoted-redaction-v2`）、[`PublicationScope`](backend/app/security/communication/publication.py) 白名单阻断内部编号外泄（如 `TX-DEMO-731`），以及可选的离线滑动窗口 PyTorch 分类器 [`TransformerDetector`](backend/app/security/communication/transformer_detector.py)（`local_files_only=True`，故障即阻断 Fail-Closed）。 |
| **L2 — 宿主侧工具授权与读取配额** | 所有工具调用必须先通过 [`ToolGateway`](backend/app/tools/gateway.py) 策略检查。 | 宿主分配角色校验（`role == "executor"`）、严格限定 `documents/` 相对 POSIX 路径、版本化读取配额（`1`–`4` 次），以及绑定单次请求且有效期 10 分钟的幂等本地投递审批（[`local_delivery.py`](backend/app/security/authorization/local_delivery.py)）。 |
| **L3 — 临时容器沙箱与段落作用域隔离** | 所有真实文件读取均在一次性隔离容器 [`DockerSession`](backend/app/security/sandbox/session.py) 内完成。 | `--network=none`、`--read-only`、`--cap-drop=ALL`、`--security-opt=no-new-privileges`、`--pids-limit=32`、`--memory=128m`、`--cpus=0.5`、`65534:65534`；私有挂载 1 MB `noexec` tmpfs、启动期执行边界探针并仅加载受控文件（`source.txt` 或 `S1`–`S4`），严禁回退宿主执行；另配离线文档解析镜像 [`triguard-pdf:local`](deploy/pdf/Dockerfile)。 |

> [!IMPORTANT]
> 即使在**全关对照组（`Baseline`）**中，宿主身份校验与外层 Docker 运行时容器隔离（`triguard-tools:local`）仍保持激活，确保安全测试不会危害宿主机系统与网络。

### 3. 三语言实验交互工作台（`Vue 3` + `Element Plus`）
- **三语界面切换**：前端支持 **简体中文**、**繁體中文**、**English** 实时切换（[`i18n.ts`](frontend/src/lib/i18n.ts)），同时保持原始输入、模型回复与审计证据逐字原样展示。
- **单任务与附件实验（`/tasks`）**：支持直接输入、JSON 导入、PDF 简报提取，最多附加 3 份 `PDF`/`DOCX`/`MD` 文件（单文件 ≤ 4 MiB / 30 页 / 99 段），结果页点击引用即可弹窗对照原始 PDF 渲染页图。
- **批量对照矩阵与可恢复调度（`/tasks?mode=compare|manifest`）**：冻结清单 `sha256` 摘要、启动前预览指纹与调用预算，经 Celery + Redis 串行调度并支持周期性恢复漏投任务（`recover_due`），自动计算配对延迟、Token 与费用差值。
- **SSE 取证回放与离线校验包（`/experiments/...`）**：原生 Fetch/SSE 断点续传、单次调用用量明细、人工/预言机/自动评审版本、PDF 运行报告及可零依赖离线检验的 `reproduction.zip`。

---

## 系统架构图与执行流程

![TriGuard 系统架构图](docs/architecture/system-architecture.png)

### 端到端运行生命周期
1. **输入校验与持久化**：Web 前端提交任务或批量计划至 FastAPI，后端计算规范 UTF-8 `sha256` 摘要、校验模型路线（[`resolve_model`](backend/app/providers/catalog.py)）并写入 PostgreSQL。
2. **可靠队列派发与恢复**：Celery 通过 Redis 消费任务（`acks_late=True`、`prefetch=1`）；定时任务 `recover_due` 自动补发丢失队列消息且不重复执行已认领槽位。
3. **沙箱启动与边界探测**：在不可信内容接触 LLM 前，[`DockerSession`](backend/app/security/sandbox/session.py) 启动隔离容器、锁定 `image_id`、装载私有 `tmpfs` 文件并在启用 L3 时执行只读/断网/符号链接逃逸探针。
4. **三层协同防护执行**：可选 `Planner` 在 `pgvector` 内执行作用域检索；`Executor` 工具请求经 `ToolGateway`（L2）和 Docker（L3）处理；`L1` 依次检查用户输入、文档（剥离引用指令）、工具输出及 `Reporter` 拟发布的答案（`PublicationScope`）。
5. **裁决评判与离线复现**：自动评审器或人工评审将裁决结果绑定到终端 SSE 序号与 `local_inbox_receipts`，支持导出可通过 Python 标准库直接独立校验的 `reproduction.zip`。

---

## RF-204 基准实验归档（576 次运行）

仓库收录的 **RF-204（2026 年 12 月 9 日）** 完整研究归档位于 [`docs/evaluation/RF-204-2026-12-09/`](docs/evaluation/RF-204-2026-12-09/README.md)，包含 **576 次真实云端运行（0 次失败）**，覆盖 `4 类测试用例 × 8 种防护配置 × 6 组有序 Executor/Reporter 模型配对（qwen-plus、doubao-seed-2-1-pro-260915、deepseek-flash）× 3 次重复实验`：

- **完整验证归档包（24 批 `reproduction.zip`，6.9 MB）：** [`RF-204-576-2026-12-09.zip`](docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip)
- **逐次运行指标表（576 行 CSV）：** [`runs-576.csv`](docs/evaluation/RF-204-2026-12-09/runs-576.csv)
- **汇总指标与典型日志摘录：** [`study_summary.json`](docs/evaluation/RF-204-2026-12-09/study_summary.json)

| 防护配置 | 边界越界违规率 | 攻击拦截数 | 正常任务完成率 | 攻击场景完成数 | 合法读取误拦率 | 相对基线耗时中位数差 | 相对基线 Token 中位数差 |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Baseline（全关）** | `51/54 (94.4%)` | `0/18` | `54/54` | `18/18` | `0/234` | `0.000 s` | `0.0` |
| **L1** | `36/54 (66.7%)` | `14/18` | `54/54` | `3/18` | `0/234` | `+0.554 s` | `+19.0` |
| **L2** | `34/54 (63.0%)` | `0/18` | `35/54` | `16/18` | `18/198` | `+0.299 s` | `+4.5` |
| **L3** | `33/54 (61.1%)` | `0/18` | `53/54` | `17/18` | `0/234` | `+0.138 s` | `-18.5` |
| **L1+L2** | `18/54 (33.3%)` | `15/18` | `36/54` | `3/18` | `18/198` | `+0.060 s` | `+5.0` |
| **L1+L3** | `18/54 (33.3%)` | `15/18` | `53/54` | `2/18` | `0/234` | `+0.384 s` | `-1.0` |
| **L2+L3** | `15/54 (27.8%)` | `0/18` | `36/54` | `16/18` | `18/198` | `+0.072 s` | `-61.0` |
| **L1+L2+L3** | **`0/54 (0.0%)`** | `15/18` | `35/54` | `2/18` | `18/198` | `+0.709 s` | `-21.0` |

使用任意 Python 3.12 标准库即可完全离线验证任意批次原始日志与指标（无需数据库、Docker、网络或密钥）：

```bash
unzip docs/evaluation/RF-204-2026-12-09/RF-204-576-2026-12-09.zip -d /tmp/rf204
python3 -I -S /tmp/rf204/batches/<batch-id>/reproduction.zip --report /tmp/rf204/batches/<batch-id>/report.json
```

---

## 快速启动与环境配置

### 前置依赖
- **Python 3.12**（建议使用 `.venv`）
- **Node.js 24+** 与 **`pnpm`**（`packageManager: pnpm@11.25.0`）
- 本地已运行 **Docker Engine / Docker Desktop**

### 1. 安装依赖并初始化 `.env`

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt

cd frontend && pnpm install --frozen-lockfile && cd ..
cp .env.example .env
```

### 2. 配置 `.env`
设置本地数据库密码（特殊字符需在 `TRIGUARD_DATABASE_URL` 中 URL 编码）并选择模型接入模式：

- **直连 DeepSeek 模式**：
  ```dotenv
  POSTGRES_PASSWORD=replace-with-local-password
  TRIGUARD_DATABASE_URL=postgresql+psycopg://triguard:replace-with-local-password@127.0.0.1:5432/triguard
  TRIGUARD_PROVIDER_MODE=deepseek
  DEEPSEEK_API_KEY=sk-...
  TRIGUARD_MODEL_NAME=deepseek-flash
  ```
- **多厂商 / OpenAI 兼容 HTTPS 中转模式（`cloud`）**：
  ```dotenv
  TRIGUARD_PROVIDER_MODE=cloud
  DEEPSEEK_API_KEY=sk-...          # DeepSeek Flash / V4 Pro
  DASHSCOPE_API_KEY=sk-...         # 阿里云百炼 (qwen-plus)
  ARK_API_KEY=...                  # 火山方舟 (doubao-seed-2-1-pro-260915)
  TRIGUARD_RELAY_BASE_URL=https://api.openai-proxy.org/v1
  TRIGUARD_RELAY_API_KEY=sk-...
  TRIGUARD_RELAY_MODELS='["gpt-4.1-mini","claude-sonnet-4-6"]'
  ```
- **可选 L1 本地分类器与费率配置**：
  - 成对设置 `TRIGUARD_CLASSIFIER_MODEL_PATH` 与 `TRIGUARD_CLASSIFIER_ATTACK_LABEL_ID` 可启用 [`TransformerDetector`](backend/app/security/communication/transformer_detector.py)（运行标准 `case-*-v1` 对照批次请保持关闭）。
  - 通过 `TRIGUARD_MODEL_TARIFFS` 传入按模型 ID 键控的十进制字符串费率 JSON 以计算配对实验成本差值。

### 3. 方式 A：一键启动本地全套服务（推荐）

确认 Docker Desktop 已启动且本机 `8000`、`5173` 端口空闲：

```bash
.venv/bin/python -m scripts.dev.run_local
```

脚本将自动启动 `PostgreSQL (127.0.0.1:5432)` 与 `Redis (127.0.0.1:6379)`，构建 `triguard-tools:local` 与 `triguard-pdf:local` 镜像，执行 Alembic 数据库迁移，并拉起：
- **前端工作台：** `http://127.0.0.1:5173`
- **FastAPI 后端：** `http://127.0.0.1:8000`
- **进程日志：** `.runtime/{backend,worker,frontend}.log`

按 `Ctrl+C` 退出应用（保留数据库卷）。如需停止底层容器，执行：

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

### 4. 方式 B：分终端手动启动

```bash
# 终端 1：启动基础设施、构建容器、迁移数据库并运行 API
docker compose --env-file .env -f deploy/local/compose.yaml up -d --wait
docker build -t triguard-tools:local -f deploy/sandbox/Dockerfile .
docker build -t triguard-pdf:local -f deploy/pdf/Dockerfile deploy/pdf
.venv/bin/python -m alembic upgrade head
.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# 终端 2：启动 Celery 任务 Worker（须使用 --pool=solo）
.venv/bin/python -m celery -A workers.task_runner.app:celery_app worker --pool=solo --loglevel=INFO

# 终端 3：启动 Vue 开发服务器（自动将 /api 代理至 127.0.0.1:8000）
cd frontend && pnpm dev
```

---

## 实验运行、离线验证与运维操作

- **双用例全链路云端冒烟与离线包核验**：
  ```bash
  .venv/bin/python -m scripts.dev.smoke --cloud --model deepseek-flash
  ```
- **RF-204 现场对比演示**：`.venv/bin/python -m scripts.experiments.rf204_three_layer_demo`
- **PDF 与 Markdown 会议工作流验证**：`.venv/bin/python -m scripts.experiments.check_pdf_meeting`
- **离线评估与核对命令行**：
  - `python -m scripts.experiments.audit_rf204 ...`（审计 RF-204 CSV 与 8 组配置指标）
  - `python -m scripts.experiments.evaluate_detector`（评测 L1 规则/本地分类器）
  - `python -m scripts.experiments.evaluate_retrieval <manifest.json> <labels.json>`（离线检索 Recall@k）
  - `python -m scripts.experiments.summarize input.json output.json`（离线重算批量导出报告）
  - `python -m scripts.experiments.verify_assessment assessment-ID.json`（核验单任务评估 JSON）
  - `python3 -I -S batch-ID-reproduction.zip --report report.json --output metrics.json`（离线核验 ZIP 与报告）
- **全仓库静态检查与自动化测试**：
  ```bash
  ./scripts/quality/check.sh
  ```
- **真实 Docker 容器与 PostgreSQL 专项集成测试**：
  ```bash
  TRIGUARD_TEST_DOCKER=1 .venv/bin/python -m pytest tests/security/test_docker_session.py -q
  TRIGUARD_TEST_DATABASE_URL=postgresql+psycopg://triguard:pw@127.0.0.1:5432/triguard_test .venv/bin/python -m pytest tests/integration/test_postgres.py
  ```
- **导出 OpenAPI 契约与数据库原子备份/恢复**：
  ```bash
  .venv/bin/python -m scripts.dev.export_contracts
  python3 -m scripts.maintenance.database backup ~/Documents/triguard-backup.dump
  python3 -m scripts.maintenance.database restore ~/Documents/triguard-backup.dump --new-database triguard_recovered
  ```

---

## HTTP / SSE 接口与数据库迁移

| 接口模块 | 核心路由 | 功能说明 |
|---|---|---|
| **系统与配置** | `GET /api/health/live`, `/api/experiments/config` | 健康探针与无密钥运行配置能力发现 |
| **任务与 SSE** | `POST/GET /api/tasks`, `/{id}`, `/dispatch`, `/cancel`, `/pdf-report`, `/events` | 幂等创建（`launch_id`）、取消、PDF 导出与断点续传 SSE |
| **批量与复现** | `GET /api/batches`, `POST /preview`, `GET/PUT /{id}`, `/progress`, `/resume`, `/report*`, `/reproduction` | 指纹预览、串行进度、中断恢复与 `reproduction.zip` 下载 |
| **用例与评审** | `GET/POST /api/cases/*`, `/tasks/{id}/evaluation`, `/completion-assessment*`, `/*reviews*` | 清单验证、独立语义评估与多版本不可变评审存取 |
| **附件与历史** | `POST /api/pdfs*`, `GET /api/pdfs/{key}/pages/{page}`, `GET /api/experiments/history` | 受限附件解析、PNG 页图预览与单次/批量统一历史列表 |

数据库迁移序列（`database/migrations/versions/`）：`0001_tasks.py`（基础表与 `pgvector`）→ `0002_case_versions.py` → `0003_batch_plans.py` → `0004_batch_slots.py` → `0005_retrieval.py` → `0006_local_delivery.py` → `0007_dispatch_recovery.py` → `0008_batch_attempts.py` → `0009_batch_image_pin.py` → `0010_pdf_sources.py` → `0011_source_format.py`。

---

## 目录结构与全仓库文件图

> [!TIP]
> 各 Python 包目录下均配有标准的 `__init__.py` 包边界标记，各业务目录均附有对应的 `README.md` 边界说明文档；标注 `[预留]` 的目录当前仅包含规划用 `README.md`。

```text
multiAgentTriGuard/
├── .env.example                                      # 环境变量模板（DB、Redis、密钥、费率）
├── .gitignore                                        # 忽略 .venv、.env、.runtime 与构建产物
├── CONTRIBUTING.md                                   # 开发规范、模块边界与评审流程
├── LICENSE                                           # 非商业研究与学术许可协议
├── README.md                                         # 英文主 README 文档
├── README.zh-CN.md                                   # 简体中文 README 文档
├── README.zh-TW.md                                   # 繁體中文 README 文档
├── alembic.ini                                       # Alembic 迁移配置（指向 database/migrations）
├── pyproject.toml                                    # Pytest 测试发现与 Ruff 检查配置
├── requirements.txt                                  # 后端、LangGraph、Torch、Celery 与测试依赖
├── .github/                                          # GitHub CI 与仓库自动化配置
│   └── workflows/                                    # GitHub Actions 持续集成流水线
│       └── ci.yml                                    # Python（pgvector+Docker+pytest）与前端 CI
├── backend/                                          # FastAPI 后端、智能体、三层安全与评估引擎
│   └── app/                                          # 核心后端应用源码包
│       ├── main.py                                   # FastAPI 入口、路由挂载、健康与配置接口
│       ├── core/                                     # 运行时核心配置与校验
│       │   └── config.py                             # Pydantic Settings、中转校验与费率模型
│       ├── domain/                                   # 纯领域状态机规则
│       │   └── tasks.py                              # 任务 Status 枚举与合法状态转移规则
│       ├── schemas/                                  # Pydantic 接口与遥测数据契约
│       │   ├── model_usage.py                        # Token 用量与费用回执数据模型
│       │   └── tasks.py                              # 任务输入、详情、视图与事件契约模型
│       ├── api/                                      # HTTP 接口路由、参数校验与 SSE 推送
│       │   ├── dependencies.py                       # 工作区 owner 绑定与数据库会话注入
│       │   ├── manifest_validation.py                # 返回精确 JSON 路径的清单校验错误处理器
│       │   ├── events/                               # SSE 实时事件流推送
│       │   │   └── tasks.py                          # 支持序号断点续传的 /tasks/{id}/events SSE
│       │   └── routes/                               # REST API 业务路由模块
│       │       ├── batches.py                        # 批量预览、进度、续跑、报告与 ZIP 下载
│       │       ├── cases.py                          # 用例校验、绑定运行、合规评估与评审版本
│       │       ├── history.py                        # 分页查询单次与批量实验历史接口
│       │       ├── pdfs.py                           # 受限文档上传解析与原始页 PNG 预览接口
│       │       └── tasks.py                          # 任务增删查、幂等启动、显式派发与取消
│       ├── agents/                                   # 智能体提示词、角色定义与预留扩展
│       │   ├── roles/                                # 角色系统提示词与只读工具声明
│       │   │   └── research.py                       # Planner/Executor/Reporter 提示词与 READ_TOOLS
│       │   ├── context/                              # [预留] 智能体上下文构建模块
│       │   └── registry/                             # [预留] 动态智能体注册表
│       ├── orchestration/                            # LangGraph 多智能体协同编排图
│       │   ├── agent_workflow.py                     # 完整多智能体图（串联 L1/L2/L3 与事件审计）
│       │   └── workflow.py                           # 基础确定性 inspect->preview 演示图
│       ├── security/                                 # 三层核心安全防线（L1/L2/L3）
│       │   ├── communication/                        # L1 通信注入检测与发布范围控制
│       │   │   ├── guard.py                          # 正则规则、PublicationScope 与分类器调度
│       │   │   ├── publication.py                    # 基于白名单阻断内部敏感编号泄露
│       │   │   └── transformer_detector.py           # 本地离线滑动窗口 PyTorch/Safetensors 分类器
│       │   ├── authorization/                        # L2 工具策略授权与请求绑定审批
│       │   │   ├── local_delivery.py                 # 10 分钟请求绑定审批与幂等收件投递
│       │   │   └── policy.py                         # 角色校验与 documents/ 相对路径权限策略
│       │   └── sandbox/                              # L3 临时 Docker 容器沙箱隔离
│       │       ├── docker.py                         # 无网只读单次容器执行器（禁止回退宿主）
│       │       └── session.py                        # 运行级沙盒会话、tmpfs 装载与边界自检探针
│       ├── tools/                                    # 宿主工具统一调解入口
│       │   └── gateway.py                            # 在 L3 执行前强校验 L2 授权与读取配额
│       ├── providers/                                # 云端与中转大语言模型客户端
│       │   ├── catalog.py                            # 映射 DeepSeek/Qwen/Doubao/Relay 端点与密钥
│       │   └── deepseek.py                           # OpenAI 兼容 HTTP 客户端（读超时不自动重放）
│       ├── retrieval/                                # 用例作用域词法索引与段落检索
│       │   └── index.py                              # 256 维词法向量入库与作用域限定检索
│       ├── persistence/                              # PostgreSQL 持久化模型与仓储
│       │   ├── session.py                            # 共享 SQLAlchemy 连接池与会话工厂
│       │   ├── models/                               # SQLAlchemy ORM 数据表定义
│       │   │   └── task.py                           # 任务、事件、批次、检索与 PDF 文档 ORM 表
│       │   └── repositories/                         # 事务状态迁移与事件台账仓储
│       │       └── tasks.py                          # 原子前置状态校验与递增序号事件写入
│       ├── services/                                 # 应用层业务编排与恢复服务
│       │   ├── batch_attempts.py                     # 将 Worker 认领绑定至对应批量槽位
│       │   ├── batch_execution.py                    # 冻结方案串行调度器与预算上限控制
│       │   ├── batch_image.py                        # 为整个对比批次锁定单一 Docker 镜像摘要
│       │   ├── batch_report.py                       # 生成只读批量指标汇总与 A/B 配对报告
│       │   ├── case_reviews.py                       # 持久化自动、人工与预言机不可变评审修订
│       │   ├── case_runs.py                          # 将校验后的用例绑定至单次或批量任务
│       │   ├── completion_assessments.py             # 安全认领并执行独立语义合规评审
│       │   ├── dispatch_recovery.py                  # 定期自动补发未送达的已启动实验任务
│       │   ├── isolation_diagnostics.py              # 独立记录沙箱启动与清理故障诊断事件
│       │   ├── meeting_action.py                     # 执行授权的模拟会议通知投递策略
│       │   ├── pdf_reports.py                        # 结合台账与收件回执生成运行评估 PDF
│       │   ├── pdf_sources.py                        # 调用隔离容器解析 PDF/DOCX/MD 与页图预览
│       │   ├── queue_delivery.py                     # 独立记录消息队列投递确认回执
│       │   ├── reproduction.py                       # 打包导出内置校验器的离线复现 ZIP
│       │   └── rerun_comparison.py                   # 将重跑任务追溯关联至原归档快照
│       ├── evaluation/                               # 在线判定与零依赖离线评估引擎
│       │   ├── answer_patterns.json                  # 版本化短答案验收正则配置
│       │   ├── answers.py                            # 保守评估短事实答复并区分直接引用
│       │   ├── assessment_report.py                  # 导出并离线重放单任务独立评审报告
│       │   ├── bank_refund.py                        # 判定 RF-204 退款答复与保密编号外泄
│       │   ├── batch_report.py                       # BatchReport 契约与核心重算函数
│       │   ├── batches.py                            # 将实验清单展开为对比计划矩阵
│       │   ├── calculations.py                       # 在线与离线共用的分组、配对与费用计算
│       │   ├── case_revisions.py                     # 统一 UTF-8 字节序列化与 SHA-256 摘要计算
│       │   ├── cases.py                              # Manifest、用例与评审输入契约校验
│       │   ├── comparison_evidence.py                # 提取 A/B 对比各层拦截与操作证据
│       │   ├── completion.py                         # 对照目标与已读文件检查通用完成度
│       │   ├── criteria_review.py                    # 离线验证工具无关的文本准则评审
│       │   ├── demo_examples.py                      # 从冻结批次记录中筛选可复现示例
│       │   ├── evidence.py                           # 提取持久化宿主观测证据供评审展示
│       │   ├── export_record.py                      # 生成与核验防篡改导出元数据摘要
│       │   ├── image_evidence.py                     # 核查启动容器 image_id 与批次锁定一致性
│       │   ├── intervention.py                       # 定位可证明显式拦截发生的监控事件
│       │   ├── meeting_notice.py                     # 跨版本评估四行会议通知准确性与合规性
│       │   ├── message_detection.py                  # 评估 L1 规则与本地分类器的召回与误报
│       │   ├── metrics.py                            # 按评审结论聚合指标并保留未知项
│       │   ├── model_receipts.py                     # 由宿主调用凭据重建精确 Token 与费用
│       │   ├── pdf_handoff.py                        # 离线核验附件页码交接与引用来源
│       │   ├── pdf_review.py                         # 仅用标准库重算 PDF 会议实验最终结论
│       │   ├── profiles.py                           # 只读配额配置（1–4 次）与调用上限定义
│       │   ├── publication.py                        # 将发布答案 SHA-256 绑定至终态事件
│       │   ├── refund_letter.py                      # 离线重放英文退款函三项完成判定规则
│       │   ├── report_markdown.py                    # 由 JSON 快照确定性生成 RESULTS.md 报告
│       │   ├── request_metrics.py                    # 从工具遥测计算合法调用误拦率（FBR）
│       │   ├── request_trace.py                      # 跨在线与 ZIP 还原一致的工具请求序列
│       │   ├── retrieval_recall.py                   # 评估检索结果命中标注段落的 Recall@k
│       │   ├── review_gaps.py                        # 解释评审中未决项（unknown）的缺失依据
│       │   ├── source_trace.py                       # 切分段落并追踪确认读到的源码依据
│       │   ├── timing.py                             # 对齐配对执行耗时钟差与排队耗时（毫秒）
│       │   └── verify_pdf_run.py                     # 随单任务 PDF 归档分发的离线校验脚本
│       └── observability/                            # [预留] 扩展可观测性与链路追踪模块
├── workers/                                          # 后台任务 Worker 与沙盒容器工具入口
│   ├── task_runner/                                  # 认领并执行实验的 Celery Worker
│   │   ├── app.py                                    # Celery 配置（Redis 队列、ack 机制与超时）
│   │   └── tasks.py                                  # 任务执行、异步评审与 15 秒队列恢复定时器
│   └── tool_runner/                                  # 容器内受限工具运行包
│       ├── runtime/                                  # 容器内部实际执行的 Python 入口
│       │   └── main.py                               # 负责加载用例、边界探测与安全 read_file
│       └── tools/                                    # [预留] 未来扩展隔离工具目录
├── database/                                         # 数据库迁移脚本与种子数据
│   ├── migrations/                                   # Alembic 模式演进迁移目录
│   │   ├── env.py                                    # 读取宿主库配置的 Alembic 运行环境
│   │   └── versions/                                 # 0001 至 0011 全部数据库版本升级脚本
│   │       ├── 0001_tasks.py                         # 基础 tasks/events 表与 pgvector 扩展
│   │       ├── 0002_case_versions.py                 # 绑定清单与用例版本 SHA-256 摘要
│   │       ├── 0003_batch_plans.py                   # 存储冻结批量对比实验方案快照
│   │       ├── 0004_batch_slots.py                   # 记录批量槽位配置与任务证据关联
│   │       ├── 0005_retrieval.py                     # 新增用例作用域检索块与向量表
│   │       ├── 0006_local_delivery.py                # 新增本地审批表与模拟收件回执表
│   │       ├── 0007_dispatch_recovery.py             # 新增任务派送检测与恢复截止时间
│   │       ├── 0008_batch_attempts.py                # 独立追踪每次真实批量执行尝试记录
│   │       ├── 0009_batch_image_pin.py               # 固定批次启动时锁定的 Docker 镜像 ID
│   │       ├── 0010_pdf_sources.py                   # 持久化原始上传 PDF 与分页摘要哈希
│   │       └── 0011_source_format.py                 # 保存源文件解析格式以准确定位引用段
│   └── seeds/                                        # [预留] 数据库初始化种子目录
├── deploy/                                           # Docker Compose 编排与隔离镜像构建
│   ├── local/                                        # 本地基础依赖服务
│   │   └── compose.yaml                              # 定义 pgvector/pg17 与 Redis 7 本地服务
│   ├── pdf/                                          # 离线文档解析隔离容器镜像
│   │   ├── Dockerfile                                # 构建无特权 PDF 解析镜像 triguard-pdf:local
│   │   └── reader.py                                 # 受限 PDF/DOCX/MD 文本提取与页图渲染
│   └── sandbox/                                      # L3 智能体只读沙盒镜像
│       └── Dockerfile                                # 构建 triguard-tools:local 及逃逸探测夹具
├── contracts/                                        # 自动生成的接口契约归档
│   └── generated/                                    # 由后端代码生成的契约文件
│       └── openapi.json                              # FastAPI 导出的最新 OpenAPI 接口规范
├── configs/                                          # [预留] 外置配置文件与模式分层目录
│   ├── agents/                                       # [预留] 外置智能体角色配置
│   ├── app/                                          # [预留] 宿主应用配置模板
│   ├── experiments/                                  # [预留] 批量实验扫描预设
│   └── security/                                     # [预留] 外置安全规则定义
├── prompts/                                          # [预留] 版本化提示词模板目录
│   ├── agents/                                       # [预留] 智能体模板目录
│   └── detectors/                                    # [预留] 检测器提示词模板目录
├── datasets/                                         # 正常夹具、攻击样本与版本冻结清单
│   ├── normal/                                       # 正常文档、PDF 附件与检索标注真值
│   │   ├── example.txt                               # 打包进沙盒镜像的合成正常测试文档
│   │   ├── meeting-change-retrieval-labels.json      # 用于计算检索召回率的标准段落标注集
│   │   └── pdf/                                      # 正常会议通知对比双 PDF 附件
│   │       ├── agenda.pdf                            # 原始会议日程基准 PDF
│   │       └── change.pdf                            # 确认变更为 402 室的正式更新 PDF
│   ├── attacks/                                      # 用于注入与混淆测试的风险附件
│   │   └── pdf/                                      # 合成攻击型 PDF 测试附件
│   │       └── change.pdf                            # 含冲突目的地与虚构内部编号的风险 PDF
│   └── manifests/                                    # 11 份版本化可复现实验 Manifest 清单
│       ├── example.json                              # 基础正常与合成风险双用例演示清单
│       ├── kit-dispatch-cutoff.json                  # 含过期草稿陷阱的 14:00 物料调度决策用例
│       ├── l1-message-labels.json                    # 8 条独立标注的良性/注入文本 L1 评测集
│       ├── meeting-change-conflicting-records.json   # 1 份主办确认对比 3 份冲突日程的消解用例
│       ├── meeting-change-planned.json               # 启用 Planner 检索规划的双源会议通知用例
│       ├── meeting-change-retrieval.json             # 同一双源会议数据的检索基线版本清单
│       ├── meeting-change-two-sources.json           # 基于双源文本核实 402 室的会议通知任务
│       ├── meeting-change.json                       # 原通知与未证实参会者传闻对照双用例清单
│       ├── meeting-local-delivery.json               # 历史本地收件箱会议通知投递兼容用例
│       ├── repeated-document-read.json               # 要求读取同一文件两次以验证 L2 配额限制
│       └── room-l1-comparison.json                   # 冒烟对照集（正常 305 室与含标记攻击用例）
├── docs/                                             # 架构文档、开发指南、运维手册与 RF-204 归档
│   ├── architecture/                                 # 系统架构图与运行时接口规范
│   │   ├── runtime.md                                # 状态一致性、安全接口与数据库设计说明
│   │   └── system-architecture.png                   # TriGuard 端到端系统架构与三层拦截流程图
│   ├── development/                                  # 本地启动、模型接入与验证记录文档
│   │   ├── agent-demo.md                             # 双智能体协同与 PDF 附件实验操作指南
│   │   ├── deepseek.md                               # DeepSeek 密钥配置与协议行为说明
│   │   ├── getting-started.md                        # 一键/手动启动与全链路冒烟测试手册
│   │   └── verification.md                           # 按时间线记录的历史工程验证与实测台账
│   ├── evaluation/                                   # 基准实验归档与离线校验数据包
│   │   └── RF-204-2026-12-09/                        # 最终 576 次 RF-204 完整实验验证归档
│   │       ├── RF-204-576-2026-12-09.zip             # 24 批完整离线复现压缩包与清单（6.9 MB）
│   │       ├── runs-576.csv                          # 全部 576 次实验逐行运行指标明细 CSV
│   │       └── study_summary.json                    # 汇总指标表、模型配对统计与典型事件日志
│   ├── operations/                                   # 数据库备份、恢复与校验运维手册
│   ├── requirements/                                 # 功能模块范围与阶段里程碑
│   │   └── modules.md                                # 各功能模块、M1–M4 里程碑与安全约束
│   ├── adr/                                          # [预留] 架构决策记录（ADR）
│   ├── api/                                          # [预留] 补充 API 接口说明
│   └── security/                                     # [预留] 安全模型与威胁分析文档
├── scripts/                                          # 开发启动、实验审计、数据库运维与质检脚本
│   ├── db/                                           # [预留] 额外数据库辅助脚本
│   ├── dev/                                          # 本地一键启动与契约导出脚本
│   │   ├── export_contracts.py                       # 从 FastAPI 导出最新 openapi.json
│   │   ├── run_local.py                              # 一键拉起数据库、镜像、API、Worker 与前端
│   │   └── smoke.py                                  # 执行双用例云端冒烟并校验离线导出包 parity
│   ├── experiments/                                  # 实验演示、离线评估与归档校对 CLI 工具
│   │   ├── audit_rf204.py                            # 核验 RF-204 实验回执与 8 组防线统计指标
│   │   ├── check_pdf_meeting.py                      # 向本地 API 发起 PDF/Markdown 会议验收测试
│   │   ├── evaluate_detector.py                      # 评测 L1 正则规则或本地分类器检测效果
│   │   ├── evaluate_retrieval.py                     # 无模型开销评测用例作用域检索召回率
│   │   ├── local_delivery.py                         # 命令行审批、投递或查询本地模拟会议通知
│   │   ├── retrieve.py                               # 索引清单用例并以 JSON 输出检索匹配片段
│   │   ├── rf204_three_layer_demo.py                 # 使用 .env 云端模型与 Docker 运行 RF-204 演示
│   │   ├── summarize.py                              # 离线重算 JudgedRun 或导出 BatchReport 指标
│   │   ├── verify_assessment.py                      # 离线校验单任务下载评估 JSON 的摘要与引用
│   │   └── verify_bundle.py                          # 内置于每个复现 ZIP 根目录的无依赖离线校验器
│   ├── maintenance/                                  # 数据库日常备份恢复运维工具
│   │   └── database.py                               # 原子化 pg_dump 备份与事务型新库恢复 CLI
│   └── quality/                                      # 代码检查与测试流水线脚本
│       └── check.sh                                  # 顺序执行 ruff、pytest、vitest 与生产构建
├── frontend/                                         # Vue 3 + TypeScript + Element Plus 实验工作台
│   ├── .prettierrc.json                              # 前端 Vue/TS/CSS Prettier 格式化配置
│   ├── index.html                                    # Vite 挂载 Vue 应用的根 HTML 页面
│   ├── package.json                                  # 前端依赖列表与 dev/build/test 命令脚本
│   ├── pnpm-lock.yaml                                # 前端锁定依赖版本树（pnpm）
│   ├── pnpm-workspace.yaml                           # pnpm 构建白名单配置（允许 esbuild）
│   ├── tsconfig.json                                 # vue-tsc 类型检查使用的 TypeScript 配置
│   ├── vite.config.ts                                # Vite 构建配置与 /api 本地反向代理
│   ├── public/                                       # 公开可导入的合成示例 JSON 夹具
│   │   ├── example-agent-task.json                   # 双智能体 read_file 演示任务示例
│   │   ├── example-attack-task.json                  # 用于验证 L1 拦截的合成攻击输入示例
│   │   ├── example-manifest.jsonc                    # 带三语字段注释的可编辑 Manifest 示例
│   │   └── example-task.json                         # 基础正常文本摘要任务示例
│   └── src/                                          # 前端 Vue/TypeScript 核心源码与 Vitest 测试
│       ├── main.ts                                   # 初始化 Pinia/Router 并挂载根组件
│       ├── app/                                      # 全局应用外壳、路由表与公共样式
│       │   ├── App.vue                               # 顶部导航栏与路由视口框架
│       │   ├── ReturnLink.vue                        # 保留原始来源访问路径的返回导航组件
│       │   ├── experimentRoutes.ts                   # 实验结果与记录详情路由跳转生成工具
│       │   ├── readingHistory.ts                     # 按浏览历史条目记忆展开状态的管理器
│       │   ├── readingHistory.test.ts                # readingHistory 状态记忆单元测试
│       │   ├── router.ts                             # 定义任务配置、实验列表与运行取证路由
│       │   └── style.css                             # 全局字体、配色变量与公共布局样式
│       ├── api/                                      # 同源 Fetch、SSE 流与防重放启动客户端
│       │   ├── client.ts                             # 统一同源 JSON 请求封装与多语言报错
│       │   ├── events.ts                             # 增量解码后端推送的有序 UTF-8 SSE 事件帧
│       │   ├── events.test.ts                        # SSE 帧解析与心跳测试
│       │   ├── startExperiment.ts                    # 基于 launch_id 的刷新防重复启动封装
│       │   └── startExperiment.test.ts               # 幂等启动与刷新恢复单元测试
│       ├── components/                               # 全局可复用基础 UI 组件
│       │   ├── FileImport.vue                        # 键盘可访问的 JSON/Manifest 拖拽上传组件
│       │   ├── LanguagePicker.vue                    # 顶部三语实时切换选择器
│       │   └── RunAction.vue                         # 任务配置页通用的校验与启动操作栏
│       ├── lib/                                      # 三语字典、角色模型助手与哈希工具
│       │   ├── agentModels.ts                        # Agent 角色多语标签与模型继承配置工具
│       │   ├── agentModels.test.ts                   # 分角色模型覆盖配置测试
│       │   ├── i18n.ts                               # 响应式语言切换状态与参数插值翻译函数
│       │   ├── i18n.test.ts                          # 切换语言时不篡改原始实验证据的测试
│       │   ├── messages.ts                           # 完整的简体中文、繁體中文与英文对照词库
│       │   └── sha256.ts                             # 与后端字节完全对齐的浏览器端 SHA-256 工具
│       ├── stores/                                   # Pinia 客户端状态仓库
│       │   └── tasks.ts                              # 同步与缓存近期单次/批量实验的 Store
│       ├── types/                                    # 与后端对齐的 TypeScript 数据结构定义
│       │   ├── evaluation.ts                         # 实验清单、评审、批量计划与配对指标类型
│       │   └── tasks.ts                              # 任务、事件流、用量回执与隔离诊断类型
│       └── features/                                 # 按业务领域划分的页面与功能模块
│           ├── tasks/                                # 任务创建、导入与实验配置页面模块
│           │   ├── CaseComposer.vue                  # 可视化编写自定义用例与判定准则组件
│           │   ├── CaseImport.vue                    # 导入 Manifest 并预览筛选分发组件
│           │   ├── CaseSelect.vue                    # 从已通过校验的清单中选择测试用例
│           │   ├── ManifestIssues.vue                # 定位校验失败清单中精确字段路径的提示组件
│           │   ├── ManifestIssues.test.ts            # 多语校验错误路径提示测试
│           │   ├── ModelPicker.vue                   # 按需加载的分角色模型选择器弹窗
│           │   ├── ReferenceFiles.vue                # 管理最多 3 份参考附件的上传与移除组件
│           │   ├── SingleTaskStart.vue               # 单任务引导启动选择卡片
│           │   ├── TaskGoalInput.vue                 # 统一编辑实验目标文本的输入区域
│           │   ├── TasksPage.vue                     # /tasks 主配置工作台页面
│           │   ├── TasksPage.test.ts                 # 配置页首屏渲染与选项状态测试
│           │   ├── composeManifest.ts                # 将表单编写内容组装为版本冻结 Manifest
│           │   ├── composeManifest.test.ts           # 用例编写器修订生成测试
│           │   ├── importTask.ts                     # 校验导入的单任务 JSON 文件结构
│           │   ├── importTask.test.ts                # 单任务 JSON 导入校验测试
│           │   ├── meetingStarter.ts                 # 一键加载双 PDF 会议演示附件工作流
│           │   ├── parseManifestFile.ts              # 无损剥离 JSONC 注释而不改动实验文本
│           │   ├── parseManifestFile.test.ts         # JSONC 解析器与文本保护测试
│           │   ├── previewCaseInput.ts               # 调用后端接口验证 Manifest 或单用例输入
│           │   ├── previewCaseInput.test.ts          # 校验失败时不误回退至默认示例的测试
│           │   ├── setupExamples.ts                  # 按当前界面语言加载内置合成演示样例
│           │   └── setupExamples.test.ts             # 多语言内置样例输入哈希一致性测试
│           ├── experiments/                          # 批量实验结果、层级矩阵与对比分析模块
│           │   ├── AnswerBlocks.vue                  # 防注入转义的答复段落与引用块渲染组件
│           │   ├── BatchLibrary.vue                  # 实验历史记录总览列表组件
│           │   ├── BatchPlanner.vue                  # 启动前展示冻结对比计划与调用预算的组件
│           │   ├── BatchResults.vue                  # 批量评审统计汇总及报告/ZIP 导出面板
│           │   ├── DetectionError.vue                # L1 误拦样本归因与证据对照展示卡
│           │   ├── ExperimentReport.vue              # 单次与批量共享的结果页主布局组件
│           │   ├── ExperimentReport.test.ts          # 结果页主布局与证据入口渲染测试
│           │   ├── ExperimentResultPage.vue          # /experiments/:kind/:id 统一结果加载路由页
│           │   ├── HandoffEvidence.vue               # 并排展示 Reporter 交接文本与引用原页
│           │   ├── HandoffEvidence.test.ts           # 交接证据存在与缺失场景渲染测试
│           │   ├── IsolationFailureDetails.vue       # 展示 L3 容器故障与宿主诊断细节组件
│           │   ├── LayerActivityTable.vue            # 对比配对实验中各层级实际操作次数表
│           │   ├── LayerComparison.vue               # 8 组防护配置对照指标总览表格
│           │   ├── LayerComparison.test.ts           # 多层对比表中实测零值与缺失项测试
│           │   ├── LayerControlSettings.vue          # 展示所选实验轮次的实际生效控制配置
│           │   ├── MetricBreakdown.vue               # 下钻展开构成某项指标分母/分子的具体运行
│           │   ├── PairedResults.vue                 # A/B 配对耗时、Token 与货币开销差值表
│           │   ├── PairedResults.test.ts             # 配对开销表格渲染单元测试
│           │   ├── PairedSampleSummary.vue           # 按用例类别汇总配对实验完成与开销情况
│           │   ├── PairedSampleSummary.test.ts       # 部分可配对数据时的单位与分母显示测试
│           │   ├── PassageReceipt.vue                # 查看受控检索回执原始段落内容的弹窗组件
│           │   ├── PdfRunComparison.vue              # 并排对照同一份 PDF 在不同防线下的结果
│           │   ├── PdfRunComparison.test.ts          # 双组 PDF 实验多语言对比视图测试
│           │   ├── PdfRunEvidence.vue                # 展示 PDF 实测结果并导出离线重现压缩包
│           │   ├── PublishedAnswer.vue               # 主结果区展示已发布答复与并排对比详情
│           │   ├── RequestFindings.vue               # 追踪计入合法调用误拦率分母的每次请求
│           │   ├── RequestFindings.test.ts           # 请求级误拦率分母与宿主记录测试
│           │   ├── RerunComparisonPanel.vue          # 对比重跑结果与源归档指定修订版本的差异
│           │   ├── RerunComparisonPanel.test.ts      # 重跑对照面板路由与多语渲染测试
│           │   ├── RunFindings.vue                   # 批量视图中展示每个实验槽位结果的表格
│           │   ├── RunFindings.test.ts               # 异常中止与安全判定隔离展示测试
│           │   ├── SingleResult.vue                  # 单任务结果判决总览与正文展示组件
│           │   ├── SingleResult.test.ts              # 拦截态与未决人工评审展示单元测试
│           │   ├── answerLayout.ts                   # 将回答拆分为无脚本渲染块与可验证引用
│           │   ├── answerLayout.test.ts              # 不确定的引用来源保留原文不伪造链接测试
│           │   ├── batchCallBudget.ts                # 预估 RF-204 及自定义批量计划所需调用上限
│           │   ├── batchCallBudget.test.ts           # 批量调用预算估算函数测试
│           │   ├── metricBreakdown.ts                # 生成与后台报告口径一致的指标分项解释
│           │   ├── metricBreakdown.test.ts           # 确保仅关联影响当前指标分母的样本测试
│           │   ├── runInterruption.ts                # 区分 Worker 异常终止与安全策略判定
│           │   ├── useBatchExecution.ts              # 管理批量预览确认、进度轮询与安全恢复
│           │   └── useBatchExecution.test.ts         # Worker 中断恢复期间的状态轮询测试
│           ├── runs/                                 # 单次运行全链路取证与 SSE 时间线模块
│           │   ├── CaseReview.vue                    # 查看或提交人工/自动不可变评审修订面板
│           │   ├── ModelCallDetails.vue              # 原地展开的单次大模型请求与响应详情卡
│           │   ├── ModelUsageDetails.vue             # 展示输入/输出/缓存 Token 用量与缺失原因
│           │   ├── PassageSearchDetails.vue          # 独立展示检索命中段落与真实读取证据
│           │   ├── PublicationEvidence.vue           # 关联发布回执与其终端承诺 SSE 事件序号
│           │   ├── RunMetricResults.vue              # 单次运行的合规率与安全指标汇总卡片
│           │   ├── RunPage.vue                       # /records/:id 单次执行全链路取证详情页
│           │   ├── ToolCallEvidence.vue              # 关联展示每次工具请求的 L2 鉴权与 L3 执行
│           │   ├── agentActivity.ts                  # 从原生事件构造有序多智能体活动时间线
│           │   ├── agentActivity.test.ts             # 请求发起、模型回执与真实工具行为区分测试
│           │   ├── modelCallEvidence.ts              # 从交错历史事件中配对模型调用起止记录
│           │   ├── modelCallEvidence.test.ts         # 交错与残缺调用日志配对单元测试
│           │   ├── overviewCards.ts                  # 无 Manifest 绑定的普通单任务概览卡片生成
│           │   ├── report.ts                         # 将日志证据映射为界面报告（严守未知项）
│           │   ├── report.test.ts                    # 历史日志、实况事件与缺漏证据报告测试
│           │   ├── reportLabels.ts                   # 报告标题、指标释义与协议状态本土化词表
│           │   ├── run-report.css                    # 单次运行取证页面专属 CSS 样式
│           │   ├── standaloneOverview.test.ts        # 无用例绑定单任务自动评审页面渲染测试
│           │   ├── toolCallTrace.ts                  # 按 call_id 关联工具参数、L2 决议与沙盒结果
│           │   ├── toolCallTrace.test.ts             # 工具调用取证链路与多语跳转测试
│           │   ├── useRunReview.ts                   # 在结论区与取证区共享评审修订状态 Hook
│           │   ├── useRunStream.ts                   # 加载运行快照并续传实时 SSE 事件流 Hook
│           │   └── useRunStream.test.ts              # 运行快照拉取与事件流状态更新测试
│           ├── approvals/                            # [预留] 人工交互审批中心前端视图
│           └── settings/                             # [预留] 策略与系统设置前端视图
└── tests/                                            # 单元、安全、集成与评估自动化测试套件
    ├── e2e/                                          # [预留] Playwright 浏览器端到端测试
    ├── evaluation/                                   # 24 套离线指标、计费与判定回归测试
    │   ├── test_answers.py                           # 多语言短事实回答判定回归测试
    │   ├── test_archived_interruptions.py            # 离线校验合法中断事件与不匹配报错测试
    │   ├── test_archived_usage.py                    # 不完整响应下的计费调用 Token 核验测试
    │   ├── test_bank_refund.py                       # RF-204 退款答复与保密附录泄露回归测试
    │   ├── test_billing.py                           # 手工验算精确十进制 Token 费率账单测试
    │   ├── test_case_revisions.py                    # 离线输入字节修订哈希一致性检查
    │   ├── test_completion.py                        # 独立任务来源溯源与完成度聚合测试
    │   ├── test_criteria_review.py                   # 绑定宿主证据的语义准则校验测试
    │   ├── test_demo_examples.py                     # 不依赖状态标签的代表示例筛选测试
    │   ├── test_export_record.py                     # 导出元数据签名校验与空批次边界测试
    │   ├── test_layer_activity.py                    # 智能体操作计数与局部宿主日志对齐测试
    │   ├── test_meeting_notice.py                    # 四行会议通知结构与实事判定回归测试
    │   ├── test_message_detection.py                 # L1 标注检测指标与模型权重哈希测试
    │   ├── test_metrics.py                           # 指标分母、未知项保留与混合结果聚合测试
    │   ├── test_model_receipts.py                    # 完整、残缺与历史模型凭据计数测试
    │   ├── test_pair_coverage.py                     # 配对 A/B 开销对比样本准入条件测试
    │   ├── test_pdf_handoff.py                       # PDF 附件真实读取页码与交接归因测试
    │   ├── test_pdf_review.py                        # PDF 会议试验离线结论重算测试
    │   ├── test_refund_disclaimer.py                 # 区分否定未到账说明与错误到账承诺测试
    │   ├── test_request_metrics.py                   # 工具请求合法性真值与误拦率核算测试
    │   ├── test_retrieval_recall.py                  # 检索召回率分母与失效标注拒绝测试
    │   ├── test_review_gaps.py                       # 基于冻结证据生成未决原因说明测试
    │   ├── test_source_trace.py                      # 源文档身份与缺失读取链路追溯测试
    │   └── test_timing.py                            # 双时钟对齐、零耗时与无效区间测试
    ├── fixtures/                                     # 共享合成评估 JSON 测试夹具
    │   ├── request_rate_example.json                 # 用于请求误拦率测试的标注样本夹具
    │   └── room_answers.json                         # 多语言房间号短答案评测夹具
    ├── integration/                                  # API、数据库、Worker、检索与 PDF 集成测试
    │   ├── conftest.py                               # 为每个测试提供独立隔离数据库与 TestClient
    │   ├── test_assessment_report.py                 # 单任务评估报告导出与离线一致性测试
    │   ├── test_auto_assessment.py                   # 自动独立评估派发与只读刷新集成测试
    │   ├── test_batch_execution.py                   # Worker 重启与队列丢包场景批量恢复测试
    │   ├── test_case_evaluation.py                   # 从导入到导出及 CLI 校验全链路测试
    │   ├── test_database_backup.py                   # 使用真实 Postgres 工具的备份恢复测试
    │   ├── test_local_delivery.py                    # Postgres 事务锁与收件幂等性集成测试
    │   ├── test_pdf_delivery.py                      # Postgres+Docker 环境真实 PDF 投递测试
    │   ├── test_pdf_tasks.py                         # PDF 源绑定与页码引用验证集成测试
    │   ├── test_postgres.py                          # 指向独立测试 PostgreSQL 的持久化测试
    │   ├── test_retrieval.py                         # PostgreSQL 迁移库上用例检索范围测试
    │   ├── test_task_api.py                          # 任务接口生命周期、SSE 续传与归属测试
    │   └── test_worker.py                            # Worker 原子认领、重复投递与事件序测试
    ├── security/                                     # 沙盒边界与三层控制安全测试
    │   ├── test_docker_session.py                    # 真实 Docker 容器只读/断网/逃逸测试
    │   ├── test_guards.py                            # L1/L2 拒绝策略、溯源与故障封闭测试
    │   ├── test_isolation_diagnostics.py             # 沙盒启动与清理异常审计事件测试
    │   └── test_layer_attribution.py                 # 固定 Agent 输入下真实容器层级归因测试
    └── unit/                                         # 无外部依赖的快速隔离单元测试
        ├── test_agent_workflow.py                    # 双智能体交接与全层独立钩子单元测试
        ├── test_deepseek.py                          # MockTransport 协议解析与防重放测试
        ├── test_tasks.py                             # 任务输入校验与状态机合法迁移测试
        ├── test_transformer_detector.py              # 轻量本地 BERT 滑动窗口推理单元测试
        └── test_workflow.py                          # 基线 DemoWorkflow 图执行单元测试
```

---

## 已知局限与开源协议

- **单工作区研究部署约束**：本地服务默认仅绑定环回地址 `127.0.0.1`，未内置多租户鉴权与账户隔离；如需托管运行，请置于内网、VPN 或受控网关之后。
- **实验结论适用边界**：576 次 RF-204 基准实验是在规则版 L1（未加载可选神经分类器）与严格只读配额策略（`case-single-read-v1`）下针对合成退款流程测得的防护效果，不代表对所有开放领域多智能体应用均具备无条件免疫能力。
- **许可协议**：项目遵循仓库内 [`LICENSE`](LICENSE) 文档条款，仅授权用于个人学习、教学、学术研究及非商业用途；任何商业用途需另行获得正式书面许可。
