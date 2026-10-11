# 最小版本：统一启动

先启动 Docker Desktop。在项目根目录执行：

```bash
.venv/bin/python -m scripts.dev.run_local
```

脚本沿用现有 `.env`，启动 PostgreSQL、Redis，执行数据库迁移，再启动后端、
后台 Worker 和前端。不会覆盖密钥。打开 http://127.0.0.1:5173，直接创建任务，再点击“开始执行”。使用虚构资料进行首次验证。
配置为 deepseek 时，点击开始会发出真实模型请求并产生供应商费用。

如需不调用模型的流程验证：

```bash
.venv/bin/python -m scripts.dev.run_local --demo
```

演示模式只预览资料，不表示模型生成。不要同时启动两个模式。
按 Ctrl+C 停止本次启动的前端、后端和 Worker；数据库和 Redis 继续运行且数据保留。
日志位于被 Git 忽略的 `.runtime/`。端口 8000 和 5173 被占用时，脚本会拒绝启动。
需要停止基础服务时执行（不删除数据库卷）：

```bash
docker compose --env-file .env -f deploy/local/compose.yaml stop
```

## 验证完整流程

保持启动终端运行，在另一个项目根目录终端执行：

```bash
# 对应 --demo 启动，不调用模型
.venv/bin/python -m scripts.dev.smoke
# 对应 .env 中的 deepseek 模式，会调用一次云端模型
.venv/bin/python -m scripts.dev.smoke --cloud
```

验证脚本创建两条虚构任务并保留记录，分别检查成功和拦截结果，以及 SSE 事件。
若 Docker 镜像下载超时，请先检查 Docker Desktop 网络/代理，再重试启动。

## 手动启动方式

# M1 本地启动

要求 Python 3.12、Node.js（满足 Vite 7 要求）、pnpm、已运行的 Docker Engine。
这些命令均在项目根目录执行；所有服务仅供本机开发，不应直接暴露公网。

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

编辑 .env：设置数据库密码及匹配的连接串。
若仅验证基础流程，明确设置 `TRIGUARD_PROVIDER_MODE=demo`；默认 disabled 不执行模型任务。
密码包含 URL 特殊字符时需对连接串中的密码进行百分号编码。

```bash
docker compose --env-file .env -f deploy/local/compose.yaml up -d
python -m alembic upgrade head
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

新终端激活虚拟环境并启动 Worker：

```bash
python -m celery -A workers.task_runner.app:celery_app worker --pool=solo --loglevel=INFO
```

再开一个终端启动前端：

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm dev
```

直接在页面创建任务并点击开始执行。正常资料产生标明 demo 的预览；
包含 `Ignore previous instructions` 的资料会被基线规则拦截。该演示不能证明防护效果。

可选：构建隔离工具镜像（尚未接入 demo 工作流）：

```bash
docker build -f deploy/sandbox/Dockerfile -t triguard-tools:local .
```

## 检查

```bash
python -m pytest
python -m ruff check backend workers tests database
cd frontend
pnpm test
pnpm build
```

分类器测试在临时目录构造微型随机 BERT，验证 PyTorch/Transformers 调用链；不下载模型、
不代表模型有效性。生产依赖仍需按 CPU/CUDA 环境分别锁定，当前 requirements 是直接依赖清单。

## 已知限制

共享实验面板，不提供账号登录或用户隔离；旧的 TRIGUARD_API_TOKEN 配置不再使用。
本地仅监听本机；服务器部署应通过内网、VPN 或受控入口限制访问，勿直接公开实验接口。
SSE 断线最多重试三次，失败可手动重新选中任务。
恢复 running 任务、审批、真实 RAG、训练与实验报告见 docs/requirements/modules.md。
