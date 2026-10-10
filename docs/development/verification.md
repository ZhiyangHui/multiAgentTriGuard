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
