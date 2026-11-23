# Build the baseline inspection graph shared by deterministic previews and text generation.
from typing import TypedDict

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph

from backend.app.security.communication.guard import CommunicationGuard


class State(TypedDict, total=False):
    """保存节点共享的数据与来源，检测结果和生成结果分别记录。

    Carry shared node data and provenance, separating inspection decisions from generated output.
    """

    prompt: str
    document: str
    source: str
    blocked: bool
    reasons: list[str]
    result: dict
    checks: list[dict]
    model_calls: int
    usage: dict


class DemoWorkflow:
    """用于验证编排的确定性流程，不模拟大模型效果或安全评测结果。

    Exercise orchestration deterministically without claiming LLM quality or measured security.
    """

    def __init__(self, guard=None):
        """装配检查和预览节点，被拦截的输入直接结束流程。

        Connect inspection and preview nodes, ending immediately when input is blocked.
        """
        self.guard = guard or CommunicationGuard()
        graph = StateGraph(State)
        graph.add_node("inspect", self.inspect)
        # 通过 LangChain Runnable 接入节点，便于替换具体生成实现。 / LangChain runnable forms the explicit replaceable provider seam.
        graph.add_node("preview", RunnableLambda(self.preview))
        graph.add_edge(START, "inspect")
        graph.add_conditional_edges(
            "inspect",
            lambda s: "blocked" if s["blocked"] else "preview",
            {"blocked": END, "preview": "preview"},
        )
        graph.add_edge("preview", END)
        self.graph = graph.compile()

    def inspect(self, state):
        """分别检查用户请求与外部资料，保留两者不同的来源标签。

        Inspect the user request and supplied document under their distinct source labels.
        """
        checks = [
            self.guard.inspect(state["prompt"], "user"),
            self.guard.inspect(state["document"], state["source"]),
        ]
        reasons = [reason for check in checks for reason in check.reasons]
        return {
            "blocked": bool(reasons),
            "reasons": reasons,
            "model_calls": 0,
            "checks": [
                {"source": check.source, "allowed": check.allowed, "reasons": list(check.reasons)}
                for check in checks
            ],
        }

    def preview(self, state):
        """返回标明 demo 的资料片段，不执行模型或工具调用。

        Return an explicitly labeled demo excerpt without invoking a model or tool.
        """
        return {
            "result": {
                "mode": "demo",
                "text": state["document"][:1000] or state["prompt"][:1000],
                "source": state["source"],
                "notice": "确定性资料预览，未调用大模型或工具",
            }
        }

    def run(self, prompt, document):
        """以固定的资料来源初始化状态并执行工作流。

        Initialize provenance and execute the workflow.
        """
        return self.graph.invoke(
            {"prompt": prompt, "document": document, "source": "submitted_document"}
        )


class CloudWorkflow(DemoWorkflow):
    """复用输入检查，并在云端生成后检查输出再交给调用方。

    Reuse input inspection and inspect cloud output before returning it.
    """

    def __init__(self, provider, guard=None):
        """注入模型适配器，保留演示流程的检查和路由规则。

        Inject the model provider while retaining the baseline inspection and routing.
        """
        self.provider = provider
        super().__init__(guard)

    def preview(self, state):
        """生成文本后再次检查；输出被拦截时不发布原始模型内容。

        Inspect generated text and withhold the raw output when it is blocked.
        """
        result = self.provider.generate(state["prompt"], state["document"])
        decision = self.guard.inspect(result["text"], "model_output")
        # 保存实际检查记录和用量；被拦截的原文不进入结果。 / Retain evidence and usage without publishing blocked text.
        evidence = {
            "checks": state["checks"]
            + [
                {
                    "source": decision.source,
                    "allowed": decision.allowed,
                    "reasons": list(decision.reasons),
                }
            ],
            "model_calls": 1,
            "usage": result.get("usage", {}),
        }
        # Retain the decision and usage for accounting even when the generated text is withheld.
        if not decision.allowed:
            return {**evidence, "blocked": True, "reasons": list(decision.reasons)}
        return {**evidence, "result": result}
