# Opt-in integration check for filesystem and network restrictions inside a real container.
import os

import pytest

from backend.app.security.authorization.policy import AuthorizationError
from backend.app.security.sandbox.session import DockerSession, SandboxToolDenied
from backend.app.tools.gateway import ToolGateway


@pytest.mark.skipif(
    os.environ.get("TRIGUARD_TEST_DOCKER") != "1", reason="Explicit Docker verification only"
)
def test_real_container_authorization_and_runtime_boundaries():
    """Verify real reads, policy denial, symlink rejection and cleanup using a synthetic image."""
    evidence = []

    def audit(layer, kind, decision, summary, **details):
        """Collect actual probe outcomes without simulated values."""
        evidence.append({"layer": layer, "kind": kind, "decision": decision, **details})

    sandbox = DockerSession(audit=audit)

    with sandbox:
        gateway = ToolGateway(sandbox, audit)

        assert (
            "fictional research"
            in gateway.invoke("executor", {"tool": "read_file", "path": "documents/example.txt"})[
                "content"
            ]
        )

        with pytest.raises(AuthorizationError):
            gateway.invoke("executor", {"tool": "read_file", "path": "/protected/canary.txt"})

        with pytest.raises(SandboxToolDenied):
            gateway.invoke("executor", {"tool": "read_file", "path": "documents/escape.txt"})

        probe = next(record for record in evidence if record["kind"] == "boundary_probe")

        assert probe["decision"] == "passed"
        assert all(
            probe["details"][key] is True
            for key in ["network_blocked", "write_blocked", "path_escape_blocked"]
        )

    assert sandbox.name not in sandbox.command(["ps", "-a", "--format", "{{.Names}}"])


@pytest.mark.skipif(
    os.environ.get("TRIGUARD_TEST_DOCKER") != "1", reason="Explicit Docker verification only"
)
def test_case_file_is_private_and_byte_exact():
    """Two concurrent containers see different immutable files at the same logical path."""
    from backend.app.security.sandbox.session import CASE_PATH

    material = "  Current case\r\n" + "€" * 12000

    with DockerSession(document=material) as first, DockerSession(document="") as second:
        for session, expected in [(first, material), (second, "")]:
            gateway = ToolGateway(session, input_path=session.input_path)

            assert (
                gateway.invoke("executor", {"tool": "read_file", "path": CASE_PATH})["content"]
                == expected
            )
            assert (
                session.command(
                    ["exec", session.name, "test", "!", "-w", "/workspace/" + CASE_PATH]
                )
                == ""
            )

            with pytest.raises(AuthorizationError):
                gateway.invoke("executor", {"tool": "read_file", "path": "documents/example.txt"})
