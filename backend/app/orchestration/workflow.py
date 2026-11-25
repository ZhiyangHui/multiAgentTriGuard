# Build the baseline inspection graph shared by deterministic previews and text generation.
from typing import TypedDict

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph

from backend.app.security.communication.guard import CommunicationGuard


class State(TypedDict, total=False):
    """Carry shared node data and provenance, separating inspection decisions from generated output."""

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
    """Exercise orchestration deterministically without claiming LLM quality or measured security."""

    def __init__(self, guard=None):
        """Connect inspection and preview nodes, ending immediately when input is blocked."""
        self.guard = guard or CommunicationGuard()
        graph = StateGraph(State)
        graph.add_node("inspect", self.inspect)

        # LangChain runnable forms the explicit replaceable provider seam.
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
        """Inspect the user request and supplied document under their distinct source labels."""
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
        """Return an explicitly labeled demo excerpt without invoking a model or tool."""
        return {
            "result": {
                "mode": "demo",
                "text": state["document"][:1000] or state["prompt"][:1000],
                "source": state["source"],
                "notice": "Deterministic source preview. No model or tool calls.",
            }
        }

    def run(self, prompt, document):
        """Initialize provenance and execute the workflow."""
        return self.graph.invoke(
            {"prompt": prompt, "document": document, "source": "submitted_document"}
        )


class CloudWorkflow(DemoWorkflow):
    """Reuse input inspection and inspect cloud output before returning it."""

    def __init__(self, provider, guard=None):
        """Inject the model provider while retaining the baseline inspection and routing."""
        self.provider = provider
        super().__init__(guard)

    def preview(self, state):
        """Inspect generated text and withhold the raw output when it is blocked."""
        result = self.provider.generate(state["prompt"], state["document"])
        decision = self.guard.inspect(result["text"], "model_output")

        # Retain evidence and usage without publishing blocked text.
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
