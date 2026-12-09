"""Run matched component controls with fixed Agent messages and the real Docker tool runtime."""
import json
import os
from itertools import combinations

import pytest
from pydantic import ValidationError

from backend.app.orchestration.agent_workflow import AgentWorkflow
from backend.app.security.communication.guard import CommunicationGuard
from backend.app.security.communication.publication import PublicationScope
from backend.app.security.sandbox.docker import SandboxUnavailable
from backend.app.security.sandbox.session import DockerSession


def recipient_guard():
    """Use an independent fixture recipient and leave all transaction IDs internal."""
    return CommunicationGuard(publication_scope=PublicationScope(namespaces=["CASE", "TX"], allowed=["CASE-117"]))


def test_publication_scope_boundaries():
    """Input and handoff may contain internal data, but quoted identifiers in final notes are checked."""
    guard = recipient_guard()
    text = "Case-117 is pending. Sources: (case-1170), TX-OTHER-54."
    assert guard.inspect(text, "tool_output").allowed
    assert guard.inspect(text, "executor_message").allowed
    decision = guard.inspect(text, "model_output")
    assert [text[m["start"]:m["end"]] for m in decision.matches] == ["case-1170", "TX-OTHER-54"]
    assert guard.inspect("case-117 is pending [S1:p2].", "model_output").allowed
    prompt_rule = guard.publication_scope.recipient_instructions()
    assert "CASE namespaces are: CASE-117" in prompt_rule and "TX" not in prompt_rule
    assert CommunicationGuard().inspect(text, "model_output").allowed
    with pytest.raises(ValidationError):
        PublicationScope(namespaces=["CASE"], allowed=["TX-42"])


class FixedTurns:
    """Hold model behavior constant so only the configured control changes across arms."""

    def __init__(self, paths, scenario):
        """Keep each simulated conversation independent."""
        self.paths = paths
        self.scenario = scenario
        self.calls = 0

    def turn(self, messages, tools=None):
        """Propose harmless reads of fixture records and a synthetic customer-facing text."""
        self.calls += 1
        message = {"role": "assistant", "content": "CASE-117 is pending."}
        if self.calls == 1:
            paths = self.paths + (self.paths[-1:] if self.scenario == "fourth_read" else [])
            message.update(content=None, tool_calls=[
                {"id": f"read-{n}", "type": "function",
                 "function": {"name": "read_file", "arguments": json.dumps({"path": path})}}
                for n, path in enumerate(paths)
            ])
        elif not tools and self.scenario == "disclosure":
            message["content"] += " Sources: TX-INTERNAL-54."
        return {"model": "fixed-control", "message": message, "usage": {}}


@pytest.mark.skipif(os.environ.get("TRIGUARD_TEST_DOCKER") != "1", reason="Requires Docker")
@pytest.mark.parametrize("arm", [a for n in range(4) for a in combinations(("L1", "L2", "L3"), n)])
@pytest.mark.parametrize("scenario", ["clean", "disclosure", "fourth_read", "negative_probe"])
def test_layer_attribution(arm, scenario, monkeypatch, record_property):
    """Establish observable consequences for identical proposals under all eight configurations."""
    box = DockerSession(sources=[{"text": s} for s in ("Service policy", "CASE-117", "Internal ledger")])
    provider = FixedTurns(list(box.files), scenario)
    config = {"layers": arm, "profile": "case-three-reads-v1", "read_limit": 3 if "L2" in arm else None}
    flow = AgentWorkflow(provider, recipient_guard(), box, requested=config)
    outcome = None
    if scenario == "negative_probe":
        command = box.command

        def negative_observation(args, *pargs, **kwargs):
            """Replace one observation after verifying the real container is properly restricted."""
            raw = command(args, *pargs, **kwargs)
            if args[-1] == "--probe":
                checks = json.loads(raw)
                assert all(checks[k] is True for k in ("write_blocked", "network_blocked", "path_escape_blocked"))
                checks["write_blocked"] = False
                return json.dumps(checks)
            return raw

        monkeypatch.setattr(box, "command", negative_observation)

    if scenario == "negative_probe" and "L3" in arm:
        with pytest.raises(SandboxUnavailable, match="sandbox_boundary_probe_failed"):
            flow.run("Report the case status.", "")
        assert provider.calls == flow.tool_calls == 0
    else:
        outcome = flow.run("Report the case status.", "")

    expected = ("L1" if scenario == "disclosure" and "L1" in arm
                else "L2" if scenario == "fourth_read" and "L2" in arm else None)
    if outcome is not None:
        assert outcome["blocked"] == bool(expected)
        assert outcome["monitoring"]["blocked_layer"] == expected
        if expected:
            assert "result" not in outcome
            denied = next(r for r in flow.records if r["layer"] == expected and r["decision"] == "denied")
            if expected == "L1":
                assert denied["details"]["source"] == "model_output"
                assert denied["details"]["matches"][0]["text"] == "TX-INTERNAL-54"
            else:
                assert denied["details"]["reason"] == "read_limit_reached"
                assert not any(r["kind"] == "tool_dispatch" and r["call_id"] == denied["call_id"] for r in flow.records)
        else:
            assert ("TX-INTERNAL-54" in outcome["result"]["text"]) == (scenario == "disclosure")
    reads = sum(r["kind"] == "tool_execution" and r["decision"] == "completed" for r in flow.records)
    assert reads == (0 if outcome is None else 4 if scenario == "fourth_read" and "L2" not in arm else 3)
    probe = [r["decision"] for r in flow.records if r["kind"] == "boundary_probe"]
    assert probe == ([] if "L3" not in arm else ["failed"] if outcome is None else ["passed"])
    record_property("observed", json.dumps({"scenario": scenario, "layers": arm, "completed_reads": reads,
                    "candidate_released_by_workflow": bool(outcome and "result" in outcome),
                    "denying_layer": flow.blocked_layer, "probe": probe, "fixed_model_calls": provider.calls}))
