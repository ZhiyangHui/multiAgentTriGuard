# DeepSeek 云端文本生成

在项目根目录 .env 中配置（不提交密钥）：

```dotenv
DEEPSEEK_API_KEY=填写你自己的密钥
TRIGUARD_PROVIDER_MODE=deepseek
TRIGUARD_MODEL_NAME=deepseek-flash
TRIGUARD_MODEL_MAX_TOKENS=1024
TRIGUARD_MODEL_TIMEOUT=45
```

然后重启 API 和 Celery Worker。仍需按 getting-started.md 启动 PostgreSQL/Redis、运行迁移。
填写 Key 不等于服务已经启动，也不验证余额和权限。

每个通过 L1 的任务发出一次云端请求，可能计费；没有自动重试。不发送完整审计记录或配置。
输入资料会发送给 DeepSeek，使用虚构测试数据。输出经 L1 检查后保存，拒绝被截断或带工具调用的响应。
使用 LangGraph + LangChain Runnable 调用，记录模型、token 使用及请求参数。
本阶段只接入文本生成，不执行模型工具请求；RAG、多 Agent 角色编排及完整防护仍待开发。

接口依据：https://api-docs.deepseek.com/api/create-chat-completion/
验证使用 httpx.MockTransport，不使用真实密钥，不产生 API 费用。
