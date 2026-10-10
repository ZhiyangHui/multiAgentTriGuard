# M1 本地启动

要求 Python 3.12、Node.js（满足 Vite 7 要求）、pnpm、已运行的 Docker Engine。
这些命令均在项目根目录执行；所有服务仅供本机开发，不应直接暴露公网。

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

编辑 .env：设置数据库密码及匹配的连接串，生成至少 24 字符随机访问令牌。
可用 `python -c "import secrets; print(secrets.token_urlsafe(32))"` 生成令牌。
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

在页面输入 .env 中的开发令牌，创建任务并点击开始执行。正常资料产生标明 demo 的预览；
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

单用户 Bearer 令牌鉴权；没有多用户登录/细粒度项目权限。
UI 令牌仅驻留内存，刷新需重新输入。SSE 断线最多重试三次，失败可手动重新选中任务。
恢复 running 任务、审批、真实 RAG、训练与实验报告见 docs/requirements/modules.md。
