# M1 运行流程与模块接口

浏览器 -> FastAPI -> PostgreSQL 任务/事件。
用户显式开始 -> Redis/Celery -> task_runner -> LangGraph -> LangChain Runnable -> L1 -> demo 结果。
前端通过同源 Fetch 读取 SSE，无登录或访问令牌。所有操作者共用实验空间；部署入口负责限制访问。Agent 工具权限独立保留。

## 状态与一致性

queued -> running -> succeeded / blocked / failed / cancelled；queued 也可取消。
状态更新使用带旧状态条件的数据库更新，重复消息不能重复领取；终态不可回退。
状态事件与状态变更在同一事务提交，事件序号按任务递增。
创建与投递分开：队列不可用时保留 queued 记录，可再次投递。

局限：本阶段 Worker 硬退出可能留下 running 任务，尚无租约/检查点自动恢复；
取消运行中的任务只取消逻辑结果，不强杀模型或外部操作。因此当前 Worker 只运行无副作用 demo。
后续接入副作用前必须实现执行租约、审批绑定、幂等记录与协作取消。

## 防护模块接口

CommunicationGuard.inspect(text, source) -> Inspection；可注入 TransformerDetector。
TransformerDetector.score(text) 使用 torch 推理本地 safetensors 分类器，按窗口覆盖完整输入。
ToolGateway.invoke(host_role, arguments) -> L2 authorize -> DockerSandbox.execute。
工具镜像只含一个 read_file；文件固定在镜像内，无宿主挂载、外网或数据库凭据。
目前该工具网关独立于 demo 工作流，完整 Agent 工具集成属于 M3。

## 数据库

开发业务服务仅使用 PostgreSQL；SQLite 只在快速测试中作为数据库替身。
vector 扩展由 Alembic 启用；Embedding 未选定前不创建虚假固定维度的向量表。
真实 PostgreSQL 行锁、连接池、扩展与迁移必须由集成环境验证。
