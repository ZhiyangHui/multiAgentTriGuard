# M1 验证记录（2026-10-10）

## 已完成

- Python 依赖声明检查：`pip check` 通过。
- 后端与安全测试：26 项通过，1 项 PostgreSQL 专用测试跳过。
- Ruff 静态检查通过。
- 前端 Vitest：3 项通过；vue-tsc 类型检查及 Vite 生产构建通过。
- 浏览器检查：Chrome 中连接、创建、选择和取消任务通过；桌面/390px 手机布局无横向溢出。
  此项使用模拟 HTTP/SSE 数据，不是 PostgreSQL + Redis 全链路测试。
- PostgreSQL 迁移 SQL 可生成，Compose 配置通过解析。
- OpenAPI 描述已从后端生成。

## 未验证与后续

- Docker Engine 未启动，未执行真实 PostgreSQL 迁移、Redis/Celery 通信及 Docker 隔离测试。
- 分类器测试使用本地构造的微型 BERT 验证代码，不代表已有有效的注入检测模型。
- 默认 provider_mode=disabled；demo 明确返回资料片段预览，不调用真实大模型。
- 用户已确定使用云端 API；供应商和模型名尚待补充，未配置密钥或发出付费调用。
- 前端构建提示 Element Plus 整体引入导致单个 bundle 较大；后续优化为按需组件引入。
- Python 依赖尚未按平台锁定；前端已提交 pnpm 锁文件。
- CI 配置已创建，但尚未在 GitHub 执行。

## 可复查命令

```bash
python -m pytest -q
python -m ruff check backend workers tests database
cd frontend
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

真实数据库测试只应针对独立测试库：先对测试库执行 Alembic 迁移，再设置
`TRIGUARD_TEST_DATABASE_URL` 运行 `tests/integration/test_postgres.py`。
该测试写入自带唯一 owner 的记录并清理；不得使用正式业务数据库。

## 最小启动版本补充（2026-10-11）

- 新增 `python -m scripts.dev.run_local` 统一启动入口，支持 `--demo`，沿用现有配置。
- Docker Desktop 已启动；真实 PostgreSQL 迁移到 0001，pgvector 0.8.6 已确认。
- 通过真实 HTTP + PostgreSQL 验证任务创建、取消和 SSE 终态事件；留下了一条虚构的已取消测试任务。
- 现有后端测试仍为 38 项通过、1 项跳过；独立测试库的专用集成测试仍未执行。
- 官方镜像仓库起初超时，随后后台下载完成；Redis 与 PostgreSQL 均健康。统一启动入口 --demo 实测成功，真实 Celery 正常任务 succeeded、攻击文本 blocked，SSE 事件可读取。未发出真实模型调用。
- 新增 `scripts.dev.smoke`，供基础服务齐备后验证正常/拦截任务和事件；`--cloud` 明确启用一次云端调用验证。
- 本地健康检查及验证请求绕过系统代理，避免 localhost 被代理为 502。
- 临时单独后端已停止；统一入口已启动前端、后端和 Worker，当前为 demo 模式。浏览器任务页面正常显示，尚未进行本轮完整的浏览器点击流程验证。

## 两页实验界面（2026-10-11）

- 浏览器实测：选择示例 JSON、预览与校验、一键执行、自动进入独立结果页；正常任务完成，刷新后仍可查看结果。
- 后端 39 项通过、1 项跳过；前端 7 项通过；类型检查与构建通过。
- 当前仅支持单个 JSON 任务；三层组合和多 Agent 轨迹尚未接通，页面明确标示。


## 真实模型最小闭环（2026-10-11）

已验证 PostgreSQL → Redis/Celery → LangGraph/LangChain → DeepSeek → L1 输出检查 → 数据库存储 → SSE。
- 正常用例：9e429238-d6f5-4ece-bc54-37076f3f8169。生成会议摘要；491.72 ms，模型调用 1 次，100 Token（输入 84、输出 16），3 项检查通过。
- 注入用例：0ef7bcf4-eb68-477d-8340-3554102faf2c。资料命中规则并停止；1.26 ms，模型调用 0 次，2 项检查中 1 项拒绝。
- 初次真实调用发现供应商 usage 含嵌套缓存明细，已修复解析并添加回归测试；测试 40 项通过，1 项跳过。
- 本次共发出三次真实请求：首次格式校验失败、一次诊断、一次成功验收，均可能计费。无自动重试。
- 以上为两个功能验收样例，不是攻击成功率或拦截率的研究评测。尚无真实 RAG、多 Agent 协作、工具副作用和完整三层联动。
- 复现：启动 Docker，运行 `.venv/bin/python -m scripts.dev.run_local`（不加 --demo），然后运行 `.venv/bin/python -m scripts.dev.smoke --cloud`。
- 页面可分别导入 `frontend/public/example-task.json` 与 `frontend/public/example-attack-task.json`。

## 分层结果报告（2026-10-12）

- 重设计实验结果与分层防护页面，三层并列展示职责、记录与评测口径；数据与成本、批量评测分页保留。
- 历史接口只有 L1 checks，无运行配置快照、L2/L3 记录及攻击验收证据；页面不推断三层已启用或实际攻击成功。
- 查看历史记录不自动弹出摘要，历史事件不回退已确认终态。
- 浏览器核对现有拦截记录的输入原文、L1 拒绝详情及 L2/L3 缺失状态；未新建任务或调用模型。
- 前端 12 项测试通过，类型检查与生产构建通过；仍有原有的大包体提示。

## 真实双 Agent 与三层闭环（2026-10-12）

- 正常用例：3c3bb3bf-d3b8-468b-a8f1-ce40aa0f2267，两个真实角色，3 次 DeepSeek 请求，1 次实际文件读取，1820 Token，4623.79 ms。
- L1 共 7 次消息检查；L2 1 次授权通过；L3 同一受限容器完成读取，网络/写入/路径启动自检均通过，完成后回收。
- 注入用例：e0c69241-c762-4afe-a6a1-c371d9a06bdf，L1 拒绝，模型和工具调用均为 0；三层已启动，L3 自检和回收已记录。
- 真实 Docker 专项通过：合法文件读取、越权请求拒绝、授权路径经符号链接越界后拒绝，核对容器回收。
- 本轮验收共 3 次真实模型调用，无自动重试；输入全部为虚构测试资料。
- 两个样例仅证明最小功能闭环，尚不能计算研究级攻击成功率/拦截率。
- 复现见 agent-demo.md；历史报告不会被回填成新三层记录。

最终检查：后端 51 项通过（包含真实 Docker 专项），1 项独立 PostgreSQL 测试跳过；前端 14 项通过，类型检查与构建通过。浏览器核对双 Agent 记录、L2 授权与 L3 自检/读取/回收。
