# 真实双 Agent 与三层监测

## 运行方式

1. Docker Desktop 保持运行，.env 已配置 DeepSeek；无需登录或访问令牌。
2. 启动：`.venv/bin/python -m scripts.dev.run_local`。非 demo 模式会构建只读工具镜像。
3. 在实验准备页下载并导入 `frontend/public/example-agent-task.json`，点击执行任务。
4. 在实验结果查看 Agent 工具请求、证据交接与最终报告；在分层防护查看各层关联记录。
5. 自动验收：`.venv/bin/python -m scripts.dev.smoke --cloud`。一个正常任务最多 4 次付费请求，另一个注入样例在模型调用前拒绝；不自动重试。

## 已实现

- 执行 Agent 通过原生 function calling 自行选择 read_file 参数；实际内容来自容器文件。
- 执行 Agent 接收工具结果后交接，报告 Agent 在独立模型上下文中回答。模型没有宿主或 Docker 权限。
- L1：任务、资料、Agent 消息、工具参数、工具结果和最终回答均经消息检查。规则匹配保留编号、位置及片段。
- L2：宿主固定 executor 身份，只允许 read_file 访问 documents/，模型不能修改权限。
- L3：从运行开始驻留的无网络、只读、非特权容器；核对实际配置，实测写入、网络、路径边界，随后在同一容器执行工具。
- 三层共同生效，不是依次启动的三个关卡。具体工具操作仍必须获得授权才能执行。
- 每条监测记录有时间、所属层、动作、结果和关联调用 ID，实时写入 PostgreSQL，经 SSE 展示；终态保存配置快照。

## 边界

目前工具只读取镜像内虚构资料，不读取宿主文件，也尚未接入 RAG、任意上传文件挂载或写入工具。L1 默认规则检测，未配置训练好的检测模型。

启动边界探测属于宿主自检，不能计为 Agent 攻击或拦截率。工具调用次数统计授权后提交隔离执行的次数，成功/拒绝/失败在明细中分别展示。网络中断时已请求模型可能计费，Token 缺失不代表零用量。取消在后续动作边界检查，已发出的模型请求和已开始的只读工具不会被瞬间撤销。

真实 Docker 测试：`TRIGUARD_TEST_DOCKER=1 .venv/bin/python -m pytest tests/security/test_docker_session.py -q`。

模型工具接口依据：[DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)。
