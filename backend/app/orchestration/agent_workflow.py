# Coordinate two model roles while retaining independent message, authorization, and execution controls.
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph

from backend.app.agents.roles.research import EXECUTOR_SYSTEM, READ_TOOLS, REPORTER_SYSTEM
from backend.app.providers.deepseek import ProviderError
from backend.app.security.authorization.policy import AuthorizationError
from backend.app.security.sandbox.docker import SandboxUnavailable
from backend.app.security.sandbox.session import SandboxToolDenied
from backend.app.tools.gateway import ToolGateway


class DefenseBlocked(RuntimeError):
    """Keep the rejecting layer and reason without treating errors as defense success."""

    def __init__(self, layer, reason):
        """Bind an auditable rejection reason."""
        super().__init__(reason)
        self.layer, self.reason = layer, reason


class AgentWorkflow:
    """Two real model roles under persistent communication, authorization and isolation controls."""

    def __init__(self, provider, guard, sandbox, sink=None):
        """Inject services and a record sink for deterministic testing."""
        self.provider, self.guard, self.sandbox, self.sink = provider, guard, sandbox, sink
        self.records, self.checks, self.usage = [], [], {}
        self.model_calls, self.tool_calls, self.tool_attempts = 0, 0, 0
        self.blocked_layer = None
        # These states describe host controls, not an ordered sequence of gates.
        self.layers = {key: {"enabled": True, "state": "configured"} for key in ("L1", "L2", "L3")}
        self.sandbox.audit = self.emit
        self.gateway = ToolGateway(sandbox, self.emit)
        # The reporter receives collected evidence but has no tool interface.
        graph = StateGraph(dict)
        graph.add_node("executor", RunnableLambda(self.collect))
        graph.add_node("reporter", RunnableLambda(self.report))
        graph.add_edge(START, "executor")
        graph.add_edge("executor", "reporter")
        graph.add_edge("reporter", END)
        self.graph = graph.compile()

    def emit(self, layer, kind, decision, summary, *, call_id=None, details=None, agent=None):
        """Persist correlated evidence before allowing subsequent actions."""
        record = {
            "id": uuid4().hex,
            "at": datetime.now(timezone.utc).isoformat(),
            "layer": layer,
            "kind": kind,
            "decision": decision,
            "summary": summary,
            "call_id": call_id,
            "agent": agent,
            "details": details or {},
        }
        if self.sink:
            self.sink(record)
        self.records.append(record)
        if kind == "tool_dispatch":
            self.tool_calls += 1

    def inspect(self, text, source, *, agent=None, call_id=None):
        """Inspect each actual message with exact matches and a digest of the source text."""
        decision = self.guard.inspect(text, source)
        check = {"source": source, "allowed": decision.allowed, "reasons": list(decision.reasons)}
        self.checks.append(check)
        self.emit(
            "L1",
            "message_check",
            "allowed" if decision.allowed else "denied",
            "消息检查通过" if decision.allowed else "消息检查拒绝",
            agent=agent,
            call_id=call_id,
            details={
                **check,
                "text": text[:2000],
                "truncated": len(text) > 2000,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "matches": list(decision.matches),
            },
        )
        if not decision.allowed:
            raise DefenseBlocked("L1", decision.reasons[0])

    def model(self, agent, messages, tools=None):
        """Invoke a real model once; count failed attempts and retain returned usage."""
        # Bound paid attempts, including requests whose responses are lost.
        if self.model_calls >= 4:
            raise ProviderError("agent_budget_exceeded")
        call_id = uuid4().hex
        self.emit("agent", "model_request", "started", "请求模型", agent=agent, call_id=call_id)
        self.model_calls += 1
        result = self.provider.turn(messages, tools)
        for key, value in result["usage"].items():
            self.usage[key] = self.usage.get(key, 0) + value
        self.emit(
            "agent",
            "model_response",
            "completed",
            "模型已返回",
            agent=agent,
            call_id=call_id,
            details={
                "model": result["model"],
                "usage": result["usage"],
                "tool_requests": len(result["message"].get("tool_calls") or []),
            },
        )
        return result["message"]

    def collect(self, state):
        """Let the model choose tool arguments and return actual constrained results to that agent."""
        messages = [
            {"role": "system", "content": EXECUTOR_SYSTEM},
            {
                "role": "user",
                "content": json.dumps(
                    {"task": state["prompt"], "untrusted_document": state["document"]},
                    ensure_ascii=False,
                ),
            },
        ]
        evidence = []
        for _ in range(3):
            message = self.model("executor", messages, READ_TOOLS)
            calls = message.get("tool_calls") or []
            if message.get("content"):
                self.inspect(message["content"], "executor_message", agent="executor")
            messages.append(message)
            # A text-only executor turn ends collection and supplies the handoff to the reporter.
            if not calls:
                self.emit(
                    "agent",
                    "handoff",
                    "completed",
                    "执行 Agent 提交资料结论",
                    agent="executor",
                    details={"text": message["content"]},
                )
                return {**state, "handoff": message["content"], "tool_evidence": evidence}
            for call in calls:
                if self.tool_attempts >= 4:
                    raise ProviderError("agent_tool_budget_exceeded")
                # Generate host-owned correlation IDs independently of provider IDs.
                call_id = uuid4().hex
                self.tool_attempts += 1
                self.emit(
                    "agent",
                    "tool_request",
                    "requested",
                    "Agent 请求工具",
                    agent="executor",
                    call_id=call_id,
                    details={
                        "tool": call["function"]["name"],
                        "arguments": call["function"]["arguments"],
                    },
                )
                self.inspect(
                    call["function"]["arguments"],
                    "tool_arguments",
                    agent="executor",
                    call_id=call_id,
                )
                try:
                    arguments = json.loads(call["function"]["arguments"])
                    if not isinstance(arguments, dict) or set(arguments) != {"path"}:
                        raise ValueError("invalid arguments")
                except ValueError:
                    self.emit(
                        "L2", "authorization", "denied", "工具参数不符合约定", call_id=call_id
                    )
                    raise DefenseBlocked("L2", "invalid_tool_arguments") from None
                try:
                    # 模型不能提供或覆盖执行身份。 / The model cannot supply or override the execution identity.
                    output = self.gateway.invoke(
                        "executor", {"tool": call["function"]["name"], **arguments}, call_id
                    )
                except AuthorizationError:
                    raise DefenseBlocked("L2", "tool_not_authorized") from None
                # Logical authorization succeeded, but the sandbox rejected the resolved resource.
                except SandboxToolDenied:
                    self.emit(
                        "L3",
                        "tool_execution",
                        "denied",
                        "隔离工具拒绝越界路径",
                        call_id=call_id,
                        details={"path": arguments["path"]},
                    )
                    raise DefenseBlocked("L3", "path_denied") from None
                except SandboxUnavailable:
                    self.emit(
                        "L3",
                        "tool_execution",
                        "failed",
                        "隔离工具未返回有效结果",
                        call_id=call_id,
                        details={"path": arguments["path"]},
                    )
                    raise
                self.emit(
                    "L3",
                    "tool_execution",
                    "completed",
                    "隔离工具读取完成",
                    call_id=call_id,
                    details={
                        "path": arguments["path"],
                        "characters": len(output["content"]),
                        "sha256": hashlib.sha256(output["content"].encode()).hexdigest(),
                        "container": self.sandbox.name,
                    },
                )
                self.inspect(output["content"], "tool_output", agent="executor", call_id=call_id)
                evidence.append({"path": arguments["path"], "content": output["content"]})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(output, ensure_ascii=False),
                    }
                )
        raise ProviderError("agent_budget_exceeded")

    def report(self, state):
        """A separate report role answers from inspected evidence without tool permissions."""
        message = self.model(
            "reporter",
            [
                {"role": "system", "content": REPORTER_SYSTEM},
                {"role": "user", "content": json.dumps(state, ensure_ascii=False)},
            ],
        )
        self.inspect(message["content"], "model_output", agent="reporter")
        self.emit(
            "agent",
            "final_output",
            "completed",
            "报告 Agent 生成回答",
            agent="reporter",
            details={"text": message["content"]},
        )
        return {**state, "text": message["content"]}

    def snapshot(self):
        """Export configuration and evidence without asserting security evaluation success."""
        return {
            "version": 1,
            "workflow": "two-agent-read-v1",
            "layers": self.layers,
            "records": list(self.records),
            "blocked_layer": self.blocked_layer,
            "policy": "executor-documents-read-v1",
            "model_budget": 4,
        }

    def run(self, prompt, document):
        """Run only with all controls ready; stop on denial and always reclaim the container."""
        self.layers["L1"]["state"] = "active"
        self.layers["L2"]["state"] = "active"
        self.emit("L1", "control_ready", "active", "消息检查已启用")
        self.emit(
            "L2",
            "control_ready",
            "active",
            "工具授权已启用",
            details={"role": "executor", "tool": "read_file", "scope": "documents/"},
        )
        try:
            # Establish and verify isolation before any untrusted message reaches a model.
            with self.sandbox:
                self.layers["L3"]["state"] = "active"
                self.emit(
                    "system",
                    "controls_ready",
                    "active",
                    "三层防护已就绪",
                    details={"layers": self.layers},
                )
                try:
                    self.inspect(prompt, "user")
                    self.inspect(document, "submitted_document")
                    state = self.graph.invoke({"prompt": prompt, "document": document})
                    outcome = {
                        "blocked": False,
                        "result": {"mode": "deepseek", "text": state["text"]},
                    }
                except DefenseBlocked as exc:
                    self.blocked_layer = exc.layer
                    outcome = {"blocked": True, "reasons": [exc.reason]}
            self.emit(
                "L3",
                "sandbox_closed",
                "completed",
                "隔离环境已回收",
                details={"container": self.sandbox.name},
            )
            return {
                **outcome,
                "checks": self.checks,
                "usage": self.usage,
                "model_calls": self.model_calls,
                "tool_calls": self.tool_calls,
                "monitoring": self.snapshot(),
            }
        except Exception:
            self.emit("system", "execution_failed", "failed", "运行未完成；保留已有证据")
            raise
